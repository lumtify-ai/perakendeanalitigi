"""Hakem: gizli gerçeğin eğilimi ve kahin eğrisi (spec §0.2 F1/F2/F6, K2, K4, §3.3).

Ölçüm tarafındadır: dünyanın gizli alanlarını (`w.lam`, `w.gizli_talep`) bilerek okur. Karar modülleri
(`egri`, `maruziyet`) bunu içe aktaramaz (`tests/test_sizinti.py`). Kahin bu modülden gelir: doğruluk
referansı (tavan) ve para kolunun enjekte edilen eğrisi (E3) aynı tablodan çıkar.

**Yöntem** (`kiriklik-transferi/tahmin-tani.md` §1): dünya bir kez yüklenir, test sezonunun her
hücresi ve günü için motorun kendi `lam.gun(d)` değeri alınır (fiyatsız λ0) ve motorun çarpanlarına
ayrılır. Ayrıştırma **çarpımsal ve tamdır**, artık terim yoktur:

    lam0 = gun × statik × yasam × suruklenme × mevsim × magaza_gun × kanibalizasyon × takvim_gunu

Bir (hücre, lansmandan hafta) satırında günlerin çarpanları ayrı ayrı çarpılıp toplanır
(`s_k = Σ_gün p_1···p_k`) ve bileşen **koşullu ortalama** olarak tanımlanır: `statik = s_1 ÷ gun`,
sonraki her bileşen `s_k ÷ s_(k-1)`. Bu bir teleskoptur: çarpım `s_7`'ye eşittir, `s_7` motorun
`lam.gun(d)` toplamıdır. Sıra `statik, yasam, suruklenme, mevsim, magaza_gun, kanibalizasyon,
takvim_gunu`dur; her bileşen kendinden öncekilerle ağırlıklanmış ortalamadır (ortalamaların çarpımı
değil), bu yüzden hücreler üstünde `s_k` toplanıp aynı oranlarla yeniden bileşen çıkarmak da tamdır:
`s_k = gun × Π_(j≤k) bilesen_j` (`lam0_egilim = s_6`).

Bileşenler motorun `Lambda.gun`ındaki çarpanlardır (`perakende_veri/v4/talep.py`):
`statik` = `statik_sezon[sezon_gun[d]]` (hücre ölçeği), `yasam` = `yasam_egrisi`, `suruklenme` =
sürüklenme × option sürprizi, `mevsim` = mevsim tablosu (iklim × alt kategori/line), `magaza_gun` =
mağaza-gün çarpanı **hafta günü ve özel gün çarpanı çıkarıldıktan sonra** (yıl büyümesi, turistik
sezon, açılış olgunlaşması, tadilat/kapanış kayması kalır), `kanibalizasyon`, `takvim_gunu` = hafta günü
× (Black Friday | tatil) çarpanı (ONL için hafta günü ortalaması × Black Friday).

**Eğilim, K4.** markdown'ın öğrendiği eğri satışı karaktere (hafta günü × özel gün × fiyat) böler ve
tahmin karakteri ayrıca geri çarpar (`markdown/tahmin.py`); yani eğrinin taşıması gereken büyüklük,
karakterin DIŞINDA kalan bütün zaman eğilimidir: yaşam × mevsim × takvim (yıl büyümesi, turistik sezon,
olgunlaşma) × sürüklenme × kanibalizasyon. Mağaza-gün ve kanibalizasyon hariç tutulmaz; hariç tutulan
yalnız `takvim_gunu`dur (sütun `lam0_egilim = lam0 ÷ takvim_gunu`). Karakter eğriye de girseydi E3
Black Friday ve tatil haftalarını iki kez sayar, tavan yanlış olurdu. Tüm `lam0` (karakter dahil) tabloda
durur; `gercek_egri(sutun="lam0")` onu da kullanabilir.

**Tanımsız hücre-gün** (spec §6): kapalı mağaza günü (`magaza_gun = 0`: açılış öncesi, kapanış sonrası,
tadilat) ve lansman öncesi gün ölçümden düşer; sayıları `Egilim.bilgi`dedir. Lansman öncesi, sezonun
en erken lansmanından option'ın kendi lansmanına kadar olan hücre-gündür.

**Dalga** (F3): gerçekte τ alt kategori başına bir kez çekilir, dalga boyutu yoktur; dalga yalnız
lansman günü ve takvim hizasını değiştirir. `gercek_egri` dalgaları λ0 ağırlıklı toplar.

**Dünya bir kez, yoldan bağımsız:** λ yolun müşteri akışına bağlı değildir (markdown `Yol.kahin_girdisi`
ile aynı kabul); bu yüzden `egilim` önbelleği yola göre ayrılmaz, beş yol aynı dosyayı paylaşır.
Önbellek `ortam.cikti/hakem/` altında; anahtar kod özetini, sezonu ve ölçeği taşır.
"""

import hashlib
import inspect
import json
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from allocation import motor
from markdown import kaynak, oyun, sabitler
from markdown import hakem as markdown_hakem
from markdown.ogrenme import YASAM_DUZEYLERI
from perakende_veri.v4 import sabitler as v4_sabitler
from perakende_veri.v4 import talep

from yasam_egrisi import ortam as ortam_modulu
from yasam_egrisi import sabitler as vaka_sabitleri

# Teleskop sırası (modül notu); çarpım `gun × Π bilesen` = lam0
BILESENLER = ("statik", "yasam", "suruklenme", "mevsim", "magaza_gun", "kanibalizasyon", "takvim_gunu")
# Eğilim = karakter (son bileşen) dışındaki bütün bileşenler
EGILIM_BILESENLERI = BILESENLER[:-1]
KIMLIK_SUTUNLARI = ["hucre", "magaza_id", "urun_id", "option_id", "dalga", "alt_kategori", "ust_kategori",
                    "hafta", "gun"]
SUTUNLAR = KIMLIK_SUTUNLARI + ["lam0", "lam0_egilim", *BILESENLER]
YASAM_SUTUNLARI = ["sezon_tipi", "duzey", "grup", "dalga", "hafta", "carpan", "kaynak"]

# `Lambda.gun(d)`'in kendi çarpanlarından hesaplanan değerle ayrışması için göreli hata sınırı
UYUM_RTOL = 1e-9


@dataclass(frozen=True, eq=False)
class Egilim:
    """Bir test sezonunun gerçek eğilimi (Ruling B4). `tablo`: hücre × lansmandan hafta (modül notu);
    `bilgi`: sayaçlar, bunların arasında ölçümden düşen tanımsız hücre-günler:
    `kapali_hucre_gun`, `lansman_oncesi_hucre_gun`, `dusen_hucre_gun` (toplamları), `olculen_hucre_gun`."""

    tablo: pd.DataFrame
    bilgi: dict


def _gun_karakteri(takvim: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Günün karakter çarpanı `[N_GUN]`: (fiziksel, ONL) — `magaza_gun_carpani`nın hafta günü × özel gün
    kısmı. Yıl büyümesi, turistik sezon ve olgunlaşma burada değildir (onlar eğilimin parçasıdır)."""
    hafta_gunu = np.asarray(v4_sabitler.HAFTA_GUNU_CARPANI, dtype=float)[pd.DatetimeIndex(takvim["tarih"]).weekday]
    bf = takvim["black_friday_mi"].to_numpy(dtype=bool)
    tatil = takvim["tatil_mi"].to_numpy(dtype=bool)
    fiziksel = hafta_gunu * np.where(bf, v4_sabitler.BLACK_FRIDAY_CARPANI,
                                     np.where(tatil, v4_sabitler.TATIL_CARPANI, 1.0))
    online = float(np.mean(v4_sabitler.HAFTA_GUNU_CARPANI)) * np.where(bf, v4_sabitler.BLACK_FRIDAY_CARPANI, 1.0)
    return fiziksel, online


def _bol(pay: np.ndarray, payda: np.ndarray) -> np.ndarray:
    """`pay ÷ payda`; payda 0 ise 1 (öncesinde sıfırlanan satırın çarpımı yine sıfırdır)."""
    return np.divide(pay, payda, out=np.ones_like(pay, dtype=float), where=payda > 0)


def hesapla(w, sezon: str) -> Egilim:
    """`sezon`un test option'ları için gerçek eğilim (modül notu). `w` dünyadır (`Dunya` ya da aynı
    alanlara sahip nesne); ağırdır, çağıran önbelleğe alır (`egilim`)."""
    opt, lam = w.optionlar, w.lam
    idx = kaynak.test_optionlari(opt, sezon)
    if idx.size == 0:
        raise ValueError(f"{sezon!r} sezonunda Collection option'ı yok")
    hucre = markdown_hakem.kahin_hucreleri(w, idx)
    ho = np.asarray(w.hucre_option, dtype=np.int64)[hucre]
    hm = np.asarray(w.hucre_magaza, dtype=np.int64)[hucre]
    hs = np.asarray(w.hucre_sku, dtype=np.int64)[hucre]
    n_gun = lam.gun_sayisi
    lansman = opt["lansman_gun"].to_numpy(dtype=np.int64)[ho]
    cikis = opt["cikis_gun"].to_numpy(dtype=np.int64)[ho]
    if cikis.max() > n_gun:
        raise ValueError(f"{sezon}: çıkış dünyanın gün aralığı dışında ({int(cikis.max())} > {n_gun})")
    n = len(hucre)
    hafta_sayisi = int((cikis - lansman).max() + 6) // 7

    gt = w.gizli_talep
    yasam_gun = talep.yasam_egrisi(opt, gt["tau_oynama"], n_gun=n_gun)             # [N_GUN, O]
    suruk_gun = np.asarray(gt["suruklenme"], dtype=float) * np.asarray(gt["surpriz"], dtype=float)[None, :]
    karakter_fiz, karakter_onl = _gun_karakteri(w.takvim)
    onl = (w.magazalar["tip"].astype(str).to_numpy() == "Online")[hm]
    iklim = np.asarray(lam.magaza_iklim, dtype=np.int64)[hm]
    opt_mevsim = np.asarray(lam.option_mevsim, dtype=np.int64)[ho]

    gun_say = np.zeros((n, hafta_sayisi), dtype=np.int32)
    toplam = np.zeros((7, n, hafta_sayisi))     # s_1..s_7 (teleskop kısmi toplamları)
    motor_lam0 = np.zeros((n, hafta_sayisi))
    kapali = oncesi = 0

    for d in range(int(lansman.min()), int(cikis.max())):
        basladi = d >= lansman
        oncesi += int((~basladi).sum())
        aktif = basladi & (d < cikis)
        mg = np.asarray(lam.magaza_gun[d], dtype=float)[hm]
        acik = mg > 0
        kapali += int((aktif & ~acik).sum())
        i = np.flatnonzero(aktif & acik)
        if i.size == 0:
            continue
        karakter = np.where(onl, karakter_onl[d], karakter_fiz[d])
        p = np.asarray(lam.statik_sezon[lam.sezon_gun[d]], dtype=float)[hucre]           # statik
        carpanlar = (yasam_gun[d][ho],                                                       # yasam
                     suruk_gun[d][ho],                                                       # suruklenme
                     np.asarray(lam.mevsim_tablosu[d], dtype=float)[iklim, opt_mevsim],
                     mg / karakter,                                                          # magaza_gun
                     np.asarray(lam.kanib(d), dtype=float)[hucre],                           # kanibalizasyon
                     karakter)                                                               # takvim_gunu
        kismi = [p]
        for c in carpanlar:
            kismi.append(kismi[-1] * c)
        motor_gun = np.asarray(lam.gun(d), dtype=float)[hucre]
        if not np.allclose(kismi[-1][i], motor_gun[i], rtol=UYUM_RTOL, atol=1e-12):
            k = i[np.argmax(np.abs(kismi[-1][i] - motor_gun[i]))]
            raise RuntimeError(f"ayrıştırma motorun λ'sını tutmuyor: gün {d}, hücre {int(hucre[k])}: "
                               f"bileşenler {kismi[-1][k]!r}, motor {motor_gun[k]!r}")
        hf = (d - lansman[i]) // 7
        gun_say[i, hf] += 1
        motor_lam0[i, hf] += motor_gun[i]
        for k, s in enumerate(kismi):
            toplam[k, i, hf] += s[i]

    h, k = np.nonzero(gun_say > 0)               # satır = (hücre, hafta), hücre sırasıyla
    gun = gun_say[h, k].astype(np.int64)
    s = toplam[:, h, k]
    bilesen = [s[0] / gun] + [_bol(s[j], s[j - 1]) for j in range(1, 7)]
    u = w.urunler
    tablo = pd.DataFrame({
        "hucre": hucre[h],
        "magaza_id": pd.Categorical(w.magazalar["magaza_id"].astype(str).to_numpy()[hm[h]]),
        "urun_id": pd.Categorical(u["urun_id"].astype(str).to_numpy()[hs[h]]),
        "option_id": pd.Categorical(opt["option_id"].astype(str).to_numpy()[ho[h]]),
        "dalga": opt["dalga"].to_numpy(dtype=np.int64)[ho[h]],
        "alt_kategori": pd.Categorical(opt["alt_kategori"].astype(str).to_numpy()[ho[h]]),
        "ust_kategori": pd.Categorical(opt["ust_kategori"].astype(str).to_numpy()[ho[h]]),
        "hafta": k.astype(np.int64),
        "gun": gun,
        "lam0": motor_lam0[h, k],
        "lam0_egilim": s[5],
        **dict(zip(BILESENLER, bilesen)),
    })[SUTUNLAR]
    bilgi = {"sezon": sezon, "hucre": int(n), "hucre_hafta": int(len(tablo)),
             "olculen_hucre_gun": int(gun.sum()), "kapali_hucre_gun": int(kapali),
             "lansman_oncesi_hucre_gun": int(oncesi), "dusen_hucre_gun": int(kapali + oncesi)}
    return Egilim(tablo, bilgi)


# ---------------------------------------------------------------------------
# Önbellek
# ---------------------------------------------------------------------------


def _anahtar(ortam: oyun.Ortam, sezon: str) -> str:
    """Önbellek anahtarı: dünya + ortak kodun özeti (`motor.kod_ozeti`), bu modül, test option kümesini
    ve hücre kümesini belirleyen markdown işlevleri, sezon ve ölçek. Yol anahtarda yoktur (modül notu)."""
    ozet = hashlib.sha256()
    for parca in (motor.kod_ozeti(), Path(__file__).read_text(encoding="utf-8").replace("\r\n", "\n"),
                  inspect.getsource(markdown_hakem.kahin_hucreleri), inspect.getsource(kaynak.test_optionlari),
                  sezon, ortam.olcek):
        ozet.update(parca.encode("utf-8") + b"\0")
    return ozet.hexdigest()[:16]


def _yaz(e: Egilim, dizin: Path, ad: str) -> None:
    """Önce geçici dosyaya, sonra yer değiştirerek (yarım dosya önbellekte kalmaz)."""
    dizin.mkdir(parents=True, exist_ok=True)
    gecici = dizin / f".{ad}.{os.getpid()}.yaziliyor"
    e.tablo.to_parquet(gecici.with_suffix(".parquet"), index=False)
    gecici.with_suffix(".json").write_text(json.dumps(e.bilgi, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    os.replace(gecici.with_suffix(".json"), dizin / f"{ad}.json")
    os.replace(gecici.with_suffix(".parquet"), dizin / f"{ad}.parquet")


def _oku(dizin: Path, ad: str) -> Egilim | None:
    yol_p, yol_j = dizin / f"{ad}.parquet", dizin / f"{ad}.json"
    if not (yol_p.exists() and yol_j.exists()):
        return None
    try:
        return Egilim(pd.read_parquet(yol_p), json.loads(yol_j.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None          # bozuk ya da yarım dosya: yeniden hesaplanır


def egilim(yol: int, sezon: str, ortam: oyun.Ortam | None = None) -> Egilim:
    """`sezon` test sezonunun gerçek eğilimi (hücre × lansmandan hafta, modül notu); önbellekli.

    Dünya yolun dünyasıdır (`oyun.Yol(yol, ortam).w`); yoldan bağımsızdır (modül notu). İlk çağrı dünyayı
    yükler (TAM: ~25 sn) ve günleri gezer; sonrakiler `ortam.cikti/hakem/` altından okur."""
    if int(yol) not in vaka_sabitleri.YOLLAR:
        raise ValueError(f"yol {vaka_sabitleri.YOLLAR}'den biri olmalı: {yol!r}")
    if sezon not in sabitler.TEST_SEZONLARI:
        raise ValueError(f"sezon {sezon!r} ölçülen test sezonlarından değil: {sabitler.TEST_SEZONLARI}")
    ortam = ortam or ortam_modulu.kur()
    dizin = Path(ortam.cikti) / "hakem"
    ad = f"egilim_{sezon}_{_anahtar(ortam, sezon)}"
    e = _oku(dizin, ad)
    if e is None:
        e = hesapla(oyun.Yol(yol, ortam).w, sezon)
        _yaz(e, dizin, ad)
    return e


# ---------------------------------------------------------------------------
# Kahin eğrisi
# ---------------------------------------------------------------------------


def gercek_egri(e: Egilim, sezon_tipi: str, sutun: str = "lam0_egilim") -> pd.DataFrame:
    """`Ogrenilen.yasam` şemasında gerçek eğri: `sezon_tipi, duzey, grup, dalga, hafta, carpan, kaynak`.

    Markdown'ın zinciriyle aynı yapı: `carpan(0) = 1`, `carpan(h+1) = carpan(h) × bag(h)`, `bag(h)` iki
    ardışık haftada da tanımlı hücrelerde günlük oranların (`sutun ÷ gun`) toplamlarının oranıdır,
    hücre ağırlığı `min(gun_h, gun_h+1)`. Oranların toplanması λ0 ağırlıklamasıdır. `sutun` varsayılanı
    eğilimdir (K4, modül notu); `"lam0"` karakter dahil tüm λ0'dır (kısmi haftalarda hafta günü karışımı
    oranı kaydırır).

    Dalga toplanır (F2/F3): bir grubun bağı bütün dalgaların hücrelerinden tek kez hesaplanır ve grubun
    her dalgasına aynı eğri yazılır (tüketici `(grup, dalga)` ister). Düzeyler `YASAM_DUZEYLERI`'dir;
    `kaynak` eğrinin kendi düzeyidir (yedek zinciri gerekmez). Eğri, bağı kurulabilen son haftada biter."""
    t = e.tablo
    akim = pd.DataFrame({"hucre": t["hucre"].to_numpy(), "hafta": t["hafta"].to_numpy(),
                         "dalga": t["dalga"].to_numpy(),
                         "alt_kategori": t["alt_kategori"].astype(str).to_numpy(),
                         "ust_kategori": t["ust_kategori"].astype(str).to_numpy(), "line": sabitler.LINE,
                         "oran": (t[sutun] / t["gun"]).to_numpy(), "gun": t["gun"].to_numpy()})
    onceki = akim.rename(columns={"oran": "oran_0", "gun": "gun_0"})
    sonraki = (akim[["hucre", "hafta", "oran", "gun"]].assign(hafta=lambda x: x["hafta"] - 1)
               .rename(columns={"oran": "oran_1", "gun": "gun_1"}))
    bag = onceki.merge(sonraki, on=["hucre", "hafta"], how="inner")
    m = np.minimum(bag["gun_0"].to_numpy(), bag["gun_1"].to_numpy())
    bag["pay"], bag["payda"] = m * bag["oran_1"].to_numpy(), m * bag["oran_0"].to_numpy()

    satirlar = []
    for duzey in YASAM_DUZEYLERI:
        toplam = bag.groupby([duzey, "hafta"])[["pay", "payda"]].sum()
        ok = (toplam["pay"] > 0) & (toplam["payda"] > 0)
        bagi = (toplam["pay"] / toplam["payda"])[ok].to_dict()          # (grup, hafta) -> bağ
        for grup, dalgalar in akim.groupby(duzey)["dalga"].unique().items():
            deger, egri = 1.0, [(0, 1.0)]
            while (grup, len(egri) - 1) in bagi:
                deger *= bagi[(grup, len(egri) - 1)]
                egri.append((len(egri), deger))
            for dl in sorted(int(x) for x in dalgalar):
                satirlar += [(sezon_tipi, duzey, str(grup), dl, h, v, duzey) for h, v in egri]
    y = pd.DataFrame(satirlar, columns=YASAM_SUTUNLARI)
    y["dalga"] = y["dalga"].astype(np.int64)
    y["hafta"] = y["hafta"].astype(np.int64)
    return y


def e3_kahin(yol: int, sezon: str, ortam: oyun.Ortam | None = None) -> pd.DataFrame:
    """E3: kahin eğrisi, `Ogrenilen.yasam` yerine enjekte edilecek tablo (`gercek_egri(egilim(...))`)."""
    return gercek_egri(egilim(yol, sezon, ortam), sezon[:2])

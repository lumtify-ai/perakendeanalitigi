"""Ölçüm: bir pencerenin tabloları, katmanın toplama ölçümü ve geç koşulu.

Pencere doğal toplama gününe göre kesilir (`girdi`): tablolarda ve ölçülen günlerde yalnız pencerenin
işi vardır, `gunler` her zaman pencerenin bütün günleridir (R1). Pencerenin dışına itilen iş motorda
`ValueError` verir.

`olc`, katmanın özetine üç sayı ekler. Motor beklemeyi saate katmaz ve turları geciktirmek aynı anda
süren turu, dolayısıyla sıkışıklığı ve saati düşürür (R5); saatteki farkın ne kadarının daha az iş, ne
kadarının daha az sıkışıklık olduğu bunlarla ayrılır:

- `bekleme_saat`: toplayıcının boş kaldığı an (vardiya başı ya da önceki turunun bitişi) ile sıradaki
  turunun başlangıcı arasındaki süreler. Son turdan sonraki boşluk sayılmaz (R2);
- `ortalama_aktif`: turların başladığı anda süren tur sayısının tur ortalaması;
- `sikisiksiz_saat`: Σ tur süresi × sıkışıklık çarpanı. Aynı turlar aynı kişilerle, sıkışıklık hiç
  olmasa kaç saat sürerdi.

`ayrintili` aynı ölçümün tur ve emir tablosunu ve **kırılımını** verir. Kırılım yalnız toplanabilir
sayılardır: günler bağımsız ölçüldüğünden parçaların (`parca`) kırılımları `topla` ile toplanınca
bütün pencereninki çıkar. Sıkışıksız süre üç parçadır (yürüme, arama + alma, ayırma) ve parçalar
süreden çıkarılarak değil gizli gerçekten yeniden hesaplanır; toplamı tutması ölçümün denetimidir.
"""

from __future__ import annotations

import json
import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from perakende_veri.lojistik.gizli import gizli_gercek
from perakende_veri.lojistik.olc import LojistikVeri, toplama_olc
from perakende_veri.lojistik.sabitler import ADET_ALMA_SN, CIKTI_DIZINI, PENCERE, YURUME_HIZI
from perakende_veri.lojistik.tablolar import KATMAN_SURUMU
from perakende_veri.lojistik.toplama import vardiya_kadrosu

from .girdi import GUN, ONLINE, gun_dizini, pencere_kes, son_vardiya_bitisi
from .plan import EPS, bas_isareti
from .sabitler import GEC_DK_SINIRLARI, OKUNAN_TABLOLAR, YOLLAR


@dataclass
class PencereVerisi(LojistikVeri):
    """Bir pencerenin `LojistikVeri`'si ve ölçülecek günleri."""
    gunler: pd.DatetimeIndex | None = None


# ---------------------------------------------------------------------------
# Okuma ve pencere
# ---------------------------------------------------------------------------


def pencere_oku(bas, bit, dizin: Path = CIKTI_DIZINI) -> LojistikVeri:
    """Yayımlanan katmandan yalnız `OKUNAN_TABLOLAR`; emir ve satırlar `[bas − 1 gün, bit]` tarihli
    emirlerinki. Bütün katmanı okumadan `kol_girdisi` ve `pencere_verisi`'ne yeter. Satırın metin
    sütunları kategoriktir. Satır dosyasında tarih yoktur: `emir_id` türün içinde tarihle arttığından
    önce tür başına `emir_id` aralığı okunur, sonra emirlere göre süzülür."""
    gunler = gun_dizini(bas, bit)
    meta = json.loads((Path(dizin) / "meta.json").read_text(encoding="utf-8"))
    if meta.get("katman_surumu") != KATMAN_SURUMU:
        raise ValueError(f"katman sürümü {meta.get('katman_surumu')}, beklenen {KATMAN_SURUMU}")
    p = Path(dizin) / "parquet"
    tb = {ad: pd.read_parquet(p / f"{ad}.parquet") for ad in OKUNAN_TABLOLAR
          if ad not in ("toplama_emri", "toplama_satiri")}
    e = pd.read_parquet(p / "toplama_emri.parquet", filters=[
        ("tarih", ">=", gunler[0] - GUN), ("tarih", "<=", gunler[-1])])
    if not len(e):
        raise ValueError(f"katmanda emir yok: {gunler[0].date()} … {gunler[-1].date()}")
    aralik = e.groupby("tip").emir_id.agg(["min", "max"])
    st = pq.read_table(p / "toplama_satiri.parquet",
                       filters=[[("emir_id", ">=", a), ("emir_id", "<=", b)]
                                for a, b in aralik.itertuples(index=False)])
    # süzdükten sonra kodlanır: dosyadan sözlükle okumak süzülen satırların da kimliklerini taşırdı
    st = st.to_pandas(strings_to_categorical=True)
    ic = pd.Index(e.emir_id).get_indexer(st.emir_id) >= 0
    tb |= {"toplama_emri": e, "toplama_satiri": st if ic.all() else st[ic].reset_index(drop=True)}
    return LojistikVeri(tb, int(meta["tohum"]))


def pencere_verisi(veri: LojistikVeri, bas, bit, ayirma_sn: float) -> PencereVerisi:
    """Yalnız pencerenin emirleri ve satırları (yayımlanan sütunlarla), öbür tablolar olduğu gibi ve
    ayırma süresi (`toplama_ayar`). `veri` değişmez."""
    gunler = gun_dizini(bas, bit)
    e, st, _ = pencere_kes(veri, gunler)
    return PencereVerisi({**veri.tablolar, "toplama_emri": e.drop(columns="is_gunu"), "toplama_satiri": st,
                          "toplama_ayar": pd.DataFrame({"ayirma_sn": [float(ayirma_sn)]})},
                         veri.tohum, gunler)


# ---------------------------------------------------------------------------
# Ölçüm
# ---------------------------------------------------------------------------


def bekleme_saat(tur: pd.DataFrame, vardiya: pd.DataFrame, toplayici: pd.DataFrame) -> float:
    """Tur tablosundan (`tarih, toplayici_id, bas_dk, bit_dk`) toplam bekleme, saat (modül belgesi)."""
    kadro = vardiya_kadrosu(vardiya, toplayici)
    t = pd.DataFrame({"tarih": tur.tarih, "haftanin_gunu": tur.tarih.dt.dayofweek,
                      "toplayici_id": tur.toplayici_id, "bas": tur.bas_dk, "bit": tur.bit_dk})
    t = t.merge(kadro[["haftanin_gunu", "toplayici_id", "bas_dk"]], how="left", validate="m:1",
                on=["haftanin_gunu", "toplayici_id"])
    t = t.sort_values(["tarih", "toplayici_id", "bas"], kind="stable")
    bosalma = t.groupby(["tarih", "toplayici_id"], sort=False).bit.shift().fillna(t.bas_dk)
    return float((t.bas - bosalma).sum(skipna=False) / 60)


def olc(plan: pd.DataFrame, pveri: PencereVerisi, yol: int) -> dict:
    """Planı pencerenin bütün günlerinde, `yol`'da ölçer: `toplama_olc`'un özeti ve `bekleme_saat`,
    `ortalama_aktif`, `sikisiksiz_saat` (modül belgesi)."""
    o = toplama_olc(plan, pveri, yol, gunler=pveri.gunler)
    aktif = o.tur.aktif_toplayici.to_numpy()
    carpan = gizli_gercek(yol, pveri.tohum).sikisiklik_carpani(aktif)
    sure = (o.tur.bit_dk - o.tur.bas_dk).to_numpy()
    return {**o.ozet,
            "bekleme_saat": bekleme_saat(o.tur, pveri.tablolar["vardiya"], pveri.tablolar["toplayici"]),
            "ortalama_aktif": float(np.mean(aktif)),
            "sikisiksiz_saat": float((sure * carpan).sum() / 60)}


@dataclass(frozen=True, eq=False)
class Ayrinti:
    """`tur`: motorun tur tablosu ve `siparis` (turdaki emir sayısı), `magaza`, `carpan` (sıkışıklık), sıkışıksız
    saniyeler `yurume_sn`, `arama_alma_sn`, `ayirma_sn`. `emir`: motorun emir tablosu, `bas_dk` (ilk turunun
    başlangıcı, emrin tarihine göre) ve `tek` (turunda başka emir yok). `kirilim`: toplanabilir sayılar."""
    tur: pd.DataFrame
    emir: pd.DataFrame
    kirilim: dict


def _yer(anahtar, deger: pd.Series) -> np.ndarray:
    """`deger`'in `anahtar`'daki yerleri; kategorik sütunda yalnız kategoriler aranır."""
    if isinstance(deger.dtype, pd.CategoricalDtype):
        return pd.Index(anahtar).get_indexer(deger.cat.categories)[deger.cat.codes.to_numpy()]
    return pd.Index(anahtar).get_indexer(deger)


def ayrintili(plan: pd.DataFrame, pveri: PencereVerisi, yol: int) -> Ayrinti:
    """Planı `olc` gibi ölçer. Plan (`tarih`, `tur_no`, `sira`) sırasında olmalıdır (`ValueError`)."""
    o, tb = toplama_olc(plan, pveri, yol, gunler=pveri.gunler), pveri.tablolar
    t, gz = o.tur, gizli_gercek(yol, pveri.tohum)
    satir_tarih, tur_no, sira = (plan[c].to_numpy() for c in ("tarih", "tur_no", "sira"))
    yeni = bas_isareti(satir_tarih, tur_no)
    ti, ilk = np.cumsum(yeni) - 1, np.flatnonzero(yeni)
    if (len(ilk) != len(t) or (tur_no[ilk] != t.tur_no.to_numpy()).any()
            or (satir_tarih[ilk] != t.tarih.to_numpy()).any() or (np.diff(sira)[~yeni[1:]] <= 0).any()):
        raise ValueError("plan tur ve sıra düzeninde değil")

    # tur başına parçalar
    e, lok, kisi = tb["toplama_emri"], tb["depo_lokasyon"], tb["toplayici"]
    satir_emir, goz = _yer(e.emir_id, plan.emir_id), _yer(lok.lokasyon_id, plan.lokasyon_id)
    gun = ((t.tarih.to_numpy() - PENCERE[0].to_datetime64()) // GUN).astype(np.int64)
    hafta = t.tarih.dt.dayofweek.to_numpy()
    kadro = vardiya_kadrosu(tb["vardiya"], kisi)
    vardiya_bas = np.full((7, int(kisi.toplayici_no.max()) + 1), np.nan)
    vardiya_bas[kadro.haftanin_gunu, kadro.toplayici_no] = kadro.bas_dk
    no = kisi.toplayici_no.to_numpy()[_yer(kisi.toplayici_id, t.toplayici_id)]
    hiz = gz.toplayici_hizi(gun, no, np.floor(t.bas_dk.to_numpy() - vardiya_bas[hafta, no]))
    arama = gz.arama_sn(lok.seviye.to_numpy()[goz], gun[ti], lok.lokasyon_no.to_numpy()[goz])
    tekil = np.unique(ti * np.int64(len(e)) + satir_emir)  # (tur, emir) çiftleri
    cift_tur, cift_emir = tekil // len(e), tekil % len(e)
    siparis = np.bincount(cift_tur)
    ayirma = tb["toplama_ayar"].ayirma_sn.iloc[0] * t.satir.to_numpy() * (siparis > 1)
    tur = t.assign(siparis=siparis, magaza=~(e.tip == ONLINE).to_numpy()[satir_emir[ilk]],
                   carpan=gz.sikisiklik_carpani(t.aktif_toplayici.to_numpy()),
                   yurume_sn=t.yurume_m / YURUME_HIZI / hiz,
                   arama_alma_sn=np.bincount(ti, weights=arama) + t.adet * ADET_ALMA_SN / hiz, ayirma_sn=ayirma / hiz)

    # emrin ilk turu: çiftler tur sırasında, tersten yazınca ilki kalır
    ilk_tur = np.full(len(e), -1)
    ilk_tur[cift_emir[::-1]] = cift_tur[::-1]
    ilk_tur = ilk_tur[_yer(e.emir_id, o.emir.emir_id)]
    kayma = (t.tarih.to_numpy()[ilk_tur] - o.emir.tarih.to_numpy()) // GUN
    emir = o.emir.assign(bas_dk=t.bas_dk.to_numpy()[ilk_tur] + 1440 * kayma, tek=siparis[ilk_tur] == 1)
    return Ayrinti(tur, emir, _kirilim(tur, emir, satir_emir, ti, o.ozet, tb))


def _kirilim(tur: pd.DataFrame, emir: pd.DataFrame, satir_emir: np.ndarray, ti: np.ndarray, ozet: dict, tb: Mapping) -> dict:
    saat = (tur.bit_dk - tur.bas_dk).to_numpy() / 60
    magaza, hafta = tur.magaza.to_numpy(), tur.tarih.dt.dayofweek.to_numpy()
    gece = tur.bas_dk.to_numpy() >= son_vardiya_bitisi(tb["vardiya"])[hafta]
    online = emir[emir.tip == ONLINE]
    gec = online[online.kesimi_kacirdi]
    kalan = (gec.kesim_dk - gec.dusme_dk).to_numpy()
    e = tb["toplama_emri"]
    e_online = (e.tip == ONLINE).to_numpy()
    e_satir = np.bincount(satir_emir, minlength=len(e))
    ilk_satir = np.empty(len(e), np.int64)  # emrin herhangi bir satırı: toplandığı gün için
    ilk_satir[satir_emir] = ti
    e_hafta = hafta[ilk_satir]

    def haftalik(gun, agirlik=None):
        return np.bincount(gun, weights=agirlik, minlength=7).tolist()

    return {
        **{ad: ozet[ad] for ad in ("gun", "tur", "tur_online", "tur_magaza", "satir", "adet", "emir", "emir_online",
                                   "emir_magaza", "toplayici_saat", "kesimi_kacan_magaza", "kesimi_kacan_online",
                                   "mesai_disi_tur", "yurume_m")},
        "satir_online": int(e_satir[e_online].sum()),
        "tek_satir_online": int((e_satir[e_online] == 1).sum()),
        "tek_siparisli_tur": int((~magaza & (tur.siparis.to_numpy() == 1)).sum()),
        "saat_magaza": float(saat[magaza].sum()), "saat_online": float(saat[~magaza].sum()),
        "saat_1_5": float(saat[tur.satir.to_numpy() <= 5].sum()),
        "yurume_m_online": float(tur.yurume_m.to_numpy()[~magaza].sum()),
        "sikisiksiz_saat": float((saat * tur.carpan.to_numpy()).sum()),
        "yurume_saat": float(tur.yurume_sn.sum() / 3600), "arama_alma_saat": float(tur.arama_alma_sn.sum() / 3600),
        "ayirma_saat": float(tur.ayirma_sn.sum() / 3600),
        "bekleme_saat": bekleme_saat(tur, tb["vardiya"], tb["toplayici"]),
        "aktif_toplam": int(tur.aktif_toplayici.sum()),
        "mesai_sonrasi_tur": int(gece.sum()), "mesai_sonrasi_saat": float(saat[gece].sum()),
        # daha erken başlanamazdı: tek başına, düştüğü dakikada başladı, yine de geç kaldı
        "yapisal_gec": int((gec.tek & (gec.bas_dk - gec.dusme_dk < 1e-6)).sum()),
        "gec_kalan_dk": np.bincount(np.searchsorted(GEC_DK_SINIRLARI, kalan), minlength=len(GEC_DK_SINIRLARI) + 1).tolist(),
        "saat_online_siparis": np.bincount(online.dusme_dk.to_numpy() // 60, minlength=24).tolist(),
        "hafta_gun": haftalik(pd.DatetimeIndex(tur.tarih.unique()).dayofweek), "hafta_saat": haftalik(hafta, saat),
        "hafta_tur": haftalik(hafta), "hafta_online": haftalik(e_hafta[e_online]), "hafta_magaza": haftalik(e_hafta[~e_online]),
    }


def topla(kirilimlar: Sequence[Mapping]) -> dict:
    """Ayrı günlerin kırılımlarının toplamı. Listeler eleman eleman; anahtarlar aynı olmalıdır."""
    if not kirilimlar or any(k.keys() != kirilimlar[0].keys() for k in kirilimlar):
        raise ValueError("toplanacak kırılım yok ya da anahtarları farklı")

    def t(x):
        if isinstance(x[0], list):
            return [t(y) for y in zip(*x, strict=True)]
        return math.fsum(x) if any(isinstance(y, float) for y in x) else sum(x)

    return {ad: t([k[ad] for k in kirilimlar]) for ad in kirilimlar[0]}


def yayimlanan_ozet(k0: pd.DataFrame, pveri: PencereVerisi, dizin: Path = CIKTI_DIZINI) -> dict:
    """Yayımlanan `toplama_gerceklesen`'den, ölçüm motoru koşmadan: pencerenin tur sayısı, saati, yürümesi ve
    K0 planının (`tarih`, `tur_no`) turlarının bitişinden geç emirler."""
    y = pd.read_parquet(Path(dizin) / "parquet" / "toplama_gerceklesen.parquet",
                        columns=["tarih", "tur_no", "bas_dk", "bit_dk", "yurume_m"],
                        filters=[("tarih", ">=", pveri.gunler[0]), ("tarih", "<=", pveri.gunler[-1])])
    e = pveri.tablolar["toplama_emri"]
    satir = k0[["tarih", "tur_no"]].merge(y, how="left", on=["tarih", "tur_no"], validate="m:1")
    i = _yer(e.emir_id, k0.emir_id)
    bitis = np.full(len(e), -np.inf)
    np.maximum.at(bitis, i, satir.bit_dk.to_numpy() + 1440 * ((satir.tarih.to_numpy() - e.tarih.to_numpy()[i]) // GUN))
    if np.isnan(bitis).any():
        raise ValueError("yayımlanan tabloda olmayan K0 turu")
    gec, online = bitis > e.kesim_dk.to_numpy() + EPS, (e.tip == ONLINE).to_numpy()
    return {"tur": len(y), "toplayici_saat": float((y.bit_dk - y.bas_dk).sum() / 60), "yurume_m": float(y.yurume_m.sum()),
            "kesimi_kacan_magaza": int((gec & ~online).sum()), "kesimi_kacan_online": int((gec & online).sum())}


# ---------------------------------------------------------------------------
# Koşul
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Kosul:
    gecti: bool                   # her yolda iki geç sayısı da Lumoda'nınkini aşmadı
    tutan_yol: int                # ikisinin birden aşmadığı yol sayısı
    asim_magaza: dict[int, int]   # aşan yol -> Lumoda'yı kaç geç mağaza emriyle aştı
    asim_online: dict[int, int]   # aşan yol -> kaç geç online emirle


def kosul(kol: pd.DataFrame, lumoda: pd.DataFrame, yollar: Sequence[int] = YOLLAR) -> Kosul:
    """Geç koşulu. `kol` ve `lumoda` yol başına `olc` özetidir (indeks yol; `kesimi_kacan_magaza`,
    `kesimi_kacan_online`). Mağaza ve online ayrı sınanır: birinin fazlası öbürünün azıyla kapanmaz.
    İki özetin de yolları tam `yollar` olmalı, geç sayısı eksik (NaN) olmamalıdır (`ValueError`)."""
    beklenen = sorted(yollar)
    for ad, d in (("kol", kol), ("Lumoda", lumoda)):
        if not beklenen or sorted(d.index) != beklenen:
            raise ValueError(f"{ad} yolları {list(d.index)}, beklenen {beklenen}")
        if d[["kesimi_kacan_magaza", "kesimi_kacan_online"]].isna().any(axis=None):
            raise ValueError(f"eksik geç sayısı: {ad}")

    def asim(sutun: str) -> dict[int, int]:
        fark = (kol[sutun] - lumoda[sutun].reindex(kol.index)).sort_index()
        return {int(y): int(f) for y, f in fark.items() if f > 0}

    m, o = asim("kesimi_kacan_magaza"), asim("kesimi_kacan_online")
    asan = m.keys() | o.keys()
    return Kosul(gecti=not asan, tutan_yol=len(kol) - len(asan), asim_magaza=m, asim_online=o)


# ---------------------------------------------------------------------------
# Manşet
# ---------------------------------------------------------------------------

Yollarda = Mapping[int, Mapping]  # yol -> kırılım


def kosul_yollar(kol: Yollarda, lumoda: Yollarda) -> Kosul:
    return kosul(pd.DataFrame(dict(kol)).T, pd.DataFrame(dict(lumoda)).T)


def medyan(o: Yollarda, alan: str = "toplayici_saat") -> float:
    return statistics.median(x[alan] for x in o.values())


def manset_kolu(ozetler: Mapping[str, Yollarda]) -> tuple[str | None, list[str]]:
    """Koşulu beş yolda da geçen kollar (Lumoda hariç) medyan saat sırasında, ve ilki; geçen yoksa `None`."""
    gecen = [ad for ad, o in ozetler.items() if ad != "K0" and kosul_yollar(o, ozetler["K0"]).gecti]
    gecen.sort(key=lambda ad: (medyan(ozetler[ad]), ad))
    return (gecen[0] if gecen else None), gecen

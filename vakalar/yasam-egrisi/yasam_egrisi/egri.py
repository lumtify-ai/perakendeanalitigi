"""Dört eğri kolu: aynı kayıt tablosundan, yalnız yayımlanan veriden (spec §0.2 K3, §3.2).

    e0_ham(k)                 -> naif yol: ham haftalık satış
    e1_bugunku(k)             -> sitenin bugünkü yöntemi (`markdown.ogrenme.yasam_egrileri`)
    e2a_katmanli(k, mar)      -> E1'in bağları, yalnız en alt maruziyet diliminden
    e2b_regresyon(k, mar)     -> dilim başına bağ, maruziyet 0'a doğrusal uzatma
    e2b_fark(k, mar)          -> ablasyon: eşleşmiş bağın farkı (`ABLASYONLAR`)
    e2b_duzey(k, mar)         -> ablasyon: düzey regresyonu (`ABLASYONLAR`)
    uret(ad, k, mar=None)     -> kol adından dağıtım (`E3` burada değil: `hakem`)

Dördü de `Ogrenilen.yasam` ile **aynı şemayı** döner (`SUTUNLAR`) ki öğrenilene doğrudan enjekte
edilebilsin; E1 referans şemadır (markdown'ı çağırır, yeniden türetmez).

**Neden dört kol.** E0 sansürü (stoksuz gün) ve karakteri (hafta günü × özel gün × fiyat) hiç
görmez: taban çizgisidir, bozulması beklenir. E1 ikisini de doğru ele alır ve yine yanlıdır:
ikame akışı (kardeşler tükenince talebin stoklu option'a kayması) alıcı hücrenin normal satışı
gibi yayımlanır, zincirin her bağı onu taşır ve yanlılık **birikir** (spec F4). E2a ve E2b o
akışı yayımlanan izinden (`maruziyet`) arındırmanın iki adayıdır; hangisinin işe yaradığı
ölçümün sorusudur, bu modülün cevabı değil.

**E2a (katmanlı bağ).** Bağ yalnız iki haftasında da maruziyeti **en alt dilimde** olan eşleşmiş
hücre-haftalardan kurulur (`maruziyet.dilim == 0`): akışın en az olduğu kesitte zincir temizdir.
Örneklem eşiğin altına düşerse E1'in yedek düzeylerine (üst kategori → line) inilir; orada da
yetmezse **E1'in kısıtsız bağına** düşülür. `kaynak` sütunu hangisini söyler:
`alt_kategori`/`ust_kategori`/`line` katmanlı bağ, `e1_*` E1 yedeği, `yok` bağsız (1). Dilim
sayısı ve eşik ablasyon parametresidir (öntanımlı spec değerleri; `e2a_katmanli`).

**E2b (dilimli bağ, maruziyet 0'a uzatma).** Aynı eşleşmiş bağ, dilim süzgeci yerine sürekli
kullanım: her maruziyet diliminde bağ `Σ M·r(w+1) ÷ Σ M·r(w)`, sonra (grup, dalga, hafta) başına
dilim bağlarına `M` ağırlıklı doğru uydurulup **maruziyet 0'a** uzatılır. Hücre başına **log
alınmaz**: bağ E1'in ve E2a'nın toplamların-oranı yapısında kalır. E2a'dan farkı tek cümle: E2a en
alt dilimi alır, E2b bütün dilimlerden sıfıra uzatır (E2a'nın attığı bağlar bilgi verir, maruziyet
doysa bile düzeltme durmaz). Bağ **gözlenen dilim bağlarının aralığına kırpılır**: zincir
toplamların-oranı aralığının dışına çıkmaz, pozitiflik yapısaldır ve hiçbir bağ "aşırı düzeltti
diye" düşürülmez. Yedeğe düşmenin üç sebebi ayrı sayılır (iki dilimden az, eşik altı, dar yayılım).
**Uzattığı şey:** dilim bağlarının *çiftin ortalama maruziyetine* göre eğilimi; yani "maruziyeti
sıfır olan bir çiftin bağı ne olurdu" sorusunun doğrusal cevabı. Akış maruziyette doğrusal
değilse (dışbükey/içbükey) uzatma kavisi görmez.

**Bırakılan iki regresyon biçimi** (`ABLASYONLAR`, ana kol değil; yazı "apaçık regresyon neden
zincirden kötü" sayısını onlardan alacağı için koşulabilir kalıyorlar). İkisinin de kök sebebi
**hücre başına log almak**: `E2b_duzey` (`log r = β(hafta) + γ·maruziyet`) hücre sabit etkisi
olmadığı için bileşim kaymasını geçirir (oyuncak sansür dünyasında eğri %29 aşağı); `E2b_fark`
(`Δlog r = δ(hafta) + γ·Δmaruziyet`) bileşim kaymasına dayanır ama çiftin iki haftasında da satış
pozitif olmak zorunda olduğundan sonucun kendisine göre seçer (gerçek AW24'te çiftlerin %51'i,
düzey biçiminde satırların %41,6'sı dışarıda) ve akışın yalnız değişimini görür.

**Ölçülemeyen maruziyet.** `dilim == −1` (maruziyet NaN: hafta satırı bitişe ya da sonrasına
düşüyor) satırlar iki E2 kolundan da **düşer**; sayısı `attrs["dislanan_olculemeyen"]`'dedir
(yol 0 / AW24'te 0 ölçüldü, ama yol kapalı değil).

**Raporlanan sayılar** (`DataFrame.attrs`): `kendi_bagi` (kolun kendi kestiriminden gelen bağ
sayısı), `e1_yedegi`, `bagsiz`; E2'de `dislanan_olculemeyen` (maruziyeti ölçülemeyen satır) ve
`kirilan_cift` (o satırlar yüzünden kırılan eşleşmiş çift); E2a ve E2b'de `dilim_sayisi` ve
`katmanli_esik`; E2b'de `dislanan_cift` (dilimi hiç satmadığı için düşen çift), `kirpilan_bag`,
yedeğin üç ayrı sebebi (`yedek_az_dilim`, `yedek_esik`, `yedek_dar_yayilim`) ve
`maruziyet_katsayisi` ((düzey, grup, dalga, hafta) → uzatma eğimi); iki log ablasyonunda
`dislanan_sifir_satis` ve `maruziyet_katsayisi` ((düzey, grup, dalga) → γ). İki ad altında iki
anahtar biçimi olması bilinçli sapmadır ve rapor görevine devredildi.

Karar modülüdür: `markdown.oyun`, `perakende_veri` ve ölçüm tarafı (`hakem`, `olcutler`, `oyun`)
içe aktarılmaz; gizli gerçeğe ait hiçbir şey okunmaz (`tests/test_sizinti.py` hem AST'yi hem taze
bir yorumlayıcıda içe aktarma grafiğini sınar).
"""

import logging

import numpy as np
import pandas as pd
from markdown import ogrenme
from markdown import sabitler as markdown_sabitler

from yasam_egrisi import maruziyet as maruziyet_modulu
from yasam_egrisi import sabitler
from yasam_egrisi.tipler import Kayit

GUNLUK = logging.getLogger(__name__)

# `Ogrenilen.yasam`ın şeması (markdown `ogrenme.yasam_egrileri` ile birebir)
SUTUNLAR = ["sezon_tipi", "duzey", "grup", "dalga", "hafta", "carpan", "kaynak"]
DUZEYLER = ogrenme.YASAM_DUZEYLERI          # alt_kategori -> ust_kategori -> line
LINE = markdown_sabitler.LINE
E1_ONEK = "e1_"                             # `kaynak`ta E1 yedeğinin öneki
# Ana kol olmayan, yalnız doğruluk ızgarasından çağrılan biçimler (`sabitler.KOLLAR`'a girmezler):
# E2b'nin denenip bırakılan iki regresyon biçimi (yazı ikisinin sayısını kullanacak)
ABLASYONLAR = ("E2b_fark", "E2b_duzey")
# E2b'nin uzatması ancak dilimler kayda değer bir aralığa yayıldıysa tanımlı: yayılım (ağırlıklı
# standart sapma) uzatma mesafesinin (ortalama maruziyet) en az bu katı olmalı
YAYILIM_ORANI = 0.1

# Maruziyet tablosunun (E2'nin girdisi) taşıması gereken sütunlar
_MARUZIYET_SUTUNLARI = ("hucre", "hafta", "A", "N", "dalga", "alt_kategori", "ust_kategori",
                        "maruziyet")


# ---------------------------------------------------------------------------
# Eğriyi bağlardan kurmak (markdown'ın zinciriyle aynı yedek mantığı)
# ---------------------------------------------------------------------------


def _egri_kur(kayit: pd.DataFrame, sezon_tipi: str, katmanlar) -> pd.DataFrame:
    """Bağ sözlüklerinden `Ogrenilen.yasam` şemasında eğri tablosu.

    `katmanlar`: `((etiket, baglar), ...)`; sırayla denenir, her katmanın içinde düzey zinciri
    (alt kategori → üst kategori → line) yürür. `baglar[duzey][(grup, dalga, hafta)] = bağ`.
    Kurulum `ogrenme.yasam_egrileri`'nin (satır ~380) aynası: tek fark bağların dışarıdan
    gelmesi ve birden çok katman denenmesi; I(0) = 1, I(w+1) = I(w) · bağ(w), öğrenilen son
    haftadan sonrası `yasam_orani`'nın işi. Eğri boyu bütün katmanların line bağlarının en son
    haftasından gelir, böylece kollar aynı ızgarayı döner."""
    if kayit.empty:
        return pd.DataFrame(columns=SUTUNLAR)
    ust_of = (kayit.groupby("alt_kategori")["ust_kategori"].agg(lambda s: s.value_counts().index[0])
              .to_dict())
    boy = {}
    for _etiket, baglar in katmanlar:
        for (_grup, dl, w) in baglar.get("line", {}):
            boy[int(dl)] = max(boy.get(int(dl), 0), int(w) + 1)
    gruplar = {duzey: sorted(kayit[[duzey, "dalga"]].drop_duplicates().itertuples(index=False,
                                                                                 name=None))
               for duzey in ("alt_kategori", "ust_kategori")}
    gruplar["line"] = sorted({(LINE, int(dl)) for dl in kayit["dalga"].unique()})
    satirlar = []
    for duzey in DUZEYLER:
        for grup, dl in gruplar[duzey]:
            dl = int(dl)
            zincir = [(duzey, grup)]
            if duzey == "alt_kategori":
                zincir += [("ust_kategori", ust_of.get(grup)), ("line", LINE)]
            elif duzey == "ust_kategori":
                zincir += [("line", LINE)]
            deger, I = 1.0, [(0, 1.0, duzey)]
            for w in range(boy.get(dl, 0)):
                bag_w, kaynak_w = _bag_bul(katmanlar, zincir, dl, w)
                deger *= bag_w
                I.append((w + 1, deger, kaynak_w))
            satirlar += [(sezon_tipi, duzey, str(grup), dl, h, v, kz) for h, v, kz in I]
    y = pd.DataFrame(satirlar, columns=SUTUNLAR)
    y["dalga"] = y["dalga"].astype(np.int64)
    y["hafta"] = y["hafta"].astype(np.int64)
    return y


def _bag_bul(katmanlar, zincir, dalga: int, hafta: int) -> tuple[float, str]:
    """İlk katmanın ilk dolu düzeyinden bağ; hiçbiri yoksa (1, "yok")."""
    for etiket, baglar in katmanlar:
        for duzey, grup in zincir:
            v = baglar.get(duzey, {}).get((grup, dalga, hafta))
            if v is not None:
                return float(v), etiket + duzey
    return 1.0, "yok"


def _bag_sayilari(y: pd.DataFrame, kol: str = "") -> dict:
    """Raporlanacak bağ sayıları: kolun kendi kestirimi, E1 yedeği, bağsız hafta.

    Kolun kendi kestiriminden **hiç** bağ çıkmadıysa (ve yedek kullanıldıysa) uyarır: o koşuda
    E2 eğrisi E1'inkiyle aynıdır ve sessiz kalırsa sonuç "düzeltme fark etmedi" gibi okunur."""
    k = y.loc[y["hafta"] > 0, "kaynak"]
    s = {"kendi_bagi": int(k.isin(DUZEYLER).sum()),
         "e1_yedegi": int(k.str.startswith(E1_ONEK).sum()),
         "bagsiz": int((k == "yok").sum())}
    if kol and s["e1_yedegi"] and not s["kendi_bagi"]:
        GUNLUK.warning("%s hiç bağ kuramadı (%d hafta E1 yedeğinden): eğri E1'in eğrisiyle aynı",
                       kol, s["e1_yedegi"])
    return s


# ---------------------------------------------------------------------------
# Bağ kestirimleri
# ---------------------------------------------------------------------------


def _ciftler(kayit: pd.DataFrame, secim=None) -> pd.DataFrame:
    """Eşleşmiş hücre çiftleri (w → w+1): bağ kolu da fark regresyonu da aynı çiftleri kullanır.

    `ogrenme.yasam_egrileri`'nin (satır ~350) eşleşme kuralının aynası: sıralı tabloda ardışık iki
    satır aynı hücrenin ardışık iki haftasıysa çifttir, ağırlık `M` = iki haftanın stoklu gününün
    küçüğü. `secim` verilirse (kayıt satırlarıyla aynı sıradaki boole dizisi) yalnız **iki haftası
    da** seçili çiftler sayılır. `maruziyet` sütunu varsa çift başına `dlog` (hızın log farkı; bir
    haftanın satışı 0'sa NaN) ve `dmaruziyet` de eklenir."""
    sutunlar = ["hucre", "hafta", "A", "N", "dalga", "alt_kategori", "ust_kategori"]
    maruz = "maruziyet" in kayit.columns
    k = kayit[sutunlar + (["maruziyet"] if maruz else [])].copy()
    k["_secili"] = True if secim is None else np.asarray(secim, dtype=bool)
    k = k.sort_values(["hucre", "hafta"]).reset_index(drop=True)
    hucre, hafta = k["hucre"].to_numpy(), k["hafta"].to_numpy()
    ayni = (hucre[1:] == hucre[:-1]) & (hafta[1:] == hafta[:-1] + 1)
    if secim is not None:
        s = k["_secili"].to_numpy(bool)
        ayni = ayni & s[1:] & s[:-1]
    i = np.flatnonzero(ayni)
    N, A = k["N"].to_numpy(float), k["A"].to_numpy(float)
    m = np.minimum(N[i], N[i + 1])
    c = pd.DataFrame({
        "hafta": hafta[i], "dalga": k["dalga"].to_numpy()[i],
        "alt_kategori": k["alt_kategori"].to_numpy()[i],
        "ust_kategori": k["ust_kategori"].to_numpy()[i], "line": LINE, "M": m,
        "pay": m * A[i + 1] / N[i + 1], "payda": m * A[i] / N[i],
    })
    if maruz:
        r0, r1 = A[i] / N[i], A[i + 1] / N[i + 1]
        c["dlog"] = np.log(np.where(r1 > 0, r1, np.nan)) - np.log(np.where(r0 > 0, r0, np.nan))
        mr = k["maruziyet"].to_numpy(float)
        c["maruziyet"] = (mr[i] + mr[i + 1]) / 2       # bağın maruziyeti: iki haftanın ortalaması
        c["dmaruziyet"] = mr[i + 1] - mr[i]
    return c


def _eslesmis_baglar(kayit: pd.DataFrame, secim=None, esik: int = ogrenme.YASAM_ESIGI) -> dict:
    """Eşleşmiş hücre zincirinin bağları: `duzey -> {(grup, dalga, hafta): bağ}`.

    `Σ M·r(w+1) ÷ Σ M·r(w)`, markdown'ın bağ hesabının aynası (orada bağlar eğriyle birlikte
    kurulduğu için ayrıca alınamıyor);
    `tests/test_egri.py::test_eslesmis_bag_aynasi_e1i_yeniden_uretir` kısıtsız hâlin E1'in
    çıktısını birebir yeniden ürettiğini sınar."""
    bag = _ciftler(kayit, secim)
    baglar = {}
    for duzey in DUZEYLER:
        t = bag.groupby([duzey, "dalga", "hafta"])[["M", "pay", "payda"]].sum()
        ok = (t["M"] >= esik) & (t["pay"] > 0) & (t["payda"] > 0)
        baglar[duzey] = (t["pay"] / t["payda"])[ok].to_dict()
    return baglar


def _havuz_baglar(ham: pd.DataFrame, esik: int = ogrenme.YASAM_ESIGI) -> dict:
    """E0'ın bağları: havuzlanmış günlük hızın oranı, eşleşme yok.

    Grup-haftanın bütün hücreleri toplanır (`Σ A ÷ Σ N`) ve bağ ardışık iki haftanın oranıdır.
    Hücre bileşimi haftalar arasında değiştiğinde (hızlı satan tükenip tablodan düşünce ya da ham
    tabloda satışı sıfıra inince) bağ kayar: E0'ın bozulması buradan gelir."""
    t = ham[["dalga", "alt_kategori", "ust_kategori", "hafta", "A", "N"]].copy()
    t["line"] = LINE
    baglar = {}
    for duzey in DUZEYLER:
        g = t.groupby([duzey, "dalga", "hafta"], sort=True)[["A", "N"]].sum().reset_index()
        g = g.sort_values([duzey, "dalga", "hafta"]).reset_index(drop=True)
        g["r"] = g["A"] / g["N"].where(g["N"] > 0)
        ileri = g.shift(-1)
        ok = ((g[duzey] == ileri[duzey]) & (g["dalga"] == ileri["dalga"])
              & (ileri["hafta"] == g["hafta"] + 1)
              & (g["N"] >= esik) & (ileri["N"] >= esik) & (g["r"] > 0) & (ileri["r"] > 0))
        s = g[ok]
        baglar[duzey] = {(gr, int(dl), int(w)): float(v) for gr, dl, w, v
                         in zip(s[duzey], s["dalga"], s["hafta"],
                                ileri["r"][ok].to_numpy() / s["r"].to_numpy())}
    return baglar


def _kukla_regresyon(hafta, agirlik, y, x, esik: float) -> tuple[dict, float]:
    """Ağırlıklı `y = etki(hafta) + γ · x` çözümü: (hafta etkileri sözlüğü, γ).

    Tasarım hafta kuklaları + tek sürekli sütun olduğu için normal denklemler kapalı biçimde
    çözülür (Frisch–Waugh): γ hafta içinde demeanlanmış ağırlıklı kovaryans ÷ varyans,
    etki(w) = (Σ_w a·y − γ · Σ_w a·x) ÷ Σ_w a. Haftanın ağırlığı `esik`in altındaysa o hafta hiç
    kullanılmaz. Hafta içinde `x` oynamıyorsa (varyans ~0) γ = 0: kuklalarla eşdoğrusaldır,
    ayrıştırılamaz."""
    a = np.asarray(agirlik, float)
    g = pd.DataFrame({"hafta": np.asarray(hafta), "n": a, "b": a * np.asarray(y, float),
                      "s": a * np.asarray(x, float)})
    g["sx2"] = g["s"] * np.asarray(x, float)
    g["sxy"] = g["s"] * np.asarray(y, float)
    h = g.groupby("hafta")[["n", "b", "s", "sx2", "sxy"]].sum()
    h = h[h["n"] >= esik]
    if h.empty:
        return {}, 0.0
    kov = float(h["sxy"].sum() - (h["s"] * h["b"] / h["n"]).sum())
    var = float(h["sx2"].sum() - (h["s"] ** 2 / h["n"]).sum())
    gama = kov / var if var > 1e-9 * max(float(h["sx2"].sum()), 1.0) else 0.0
    etki = (h["b"] - gama * h["s"]) / h["n"]
    return {int(w): float(v) for w, v in etki.items()}, float(gama)


def _binli_baglar(mar: pd.DataFrame, dilim_sayisi: int = sabitler.MARUZIYET_DILIM,
                  esik: int = sabitler.MARUZIYET_ESIGI,
                  kirp: bool = True) -> tuple[dict, dict, dict]:
    """E2b'nin bağları: **dilim başına eşleşmiş bağ** ve maruziyet 0'a doğrusal uzatma.

    Hücre başına log **alınmaz** — iki regresyon ablasyonunu bozan şey oydu (`E2b_duzey`'de bileşim
    kayması, `E2b_fark`'ta sıfır satışlı çiftlerin düşmesi, yani sonucun kendisine göre seçme).
    Burada bağ E1'in ve E2a'nın yapısında kalır: her dilimde `Σ M·r(w+1) ÷ Σ M·r(w)` (toplamların
    oranı, hücre düzeyinde bölme yok), sonra (grup, dalga, hafta) başına dilim bağları arasına `M`
    ağırlıklı doğru uydurulur ve **maruziyet 0'a** uzatılır. E2a ile farkı temiz: E2a en alt dilimi
    alır, E2b bütün dilimlerden sıfıra uzatır — böylece E2a'nın attığı bağlar da bilgi verir ve
    maruziyetin doyduğu haftalarda düzeltme durmaz.

    Dilim, **çiftin** maruziyetine göre (iki haftanın ortalaması) eşit kütleli kesilir. Bir
    (grup, dalga, hafta) bağı üç koşulu geçmek zorunda, geçmezse E1 yedeğinden gelir ve hangi koşulda
    düştüğü ayrı ayrı sayılır (`attrs`):

    - `yedek_az_dilim`: iki dilimden az (doğru uydurulamaz),
    - `yedek_esik`: toplam eşleşmiş hücre-gün `esik`in altında,
    - `yedek_dar_yayilim`: dilimlerin `M` ağırlıklı maruziyet yayılımı (standart sapma) uzatma
      mesafesinin (`x̄`) `YAYILIM_ORANI` katından az. Yayılım küçülürken eğim ve dolayısıyla
      kesişim sınırsız büyür; uzatma ancak dilimler kayda değer bir aralığa yayıldıysa tanımlıdır.

    **Kırpma** (`kirp`, öntanımlı açık; kontrolcü kararı): kesişim gözlenen dilim bağlarının en
    küçüğü ile en büyüğü arasına kırpılır. Böylece bağ hep gözlenmiş toplamlar-oranlarının
    aralığında kalır (çarpımsal zincirde sınırsız bağ birikemez) ve pozitifliği yapısaldır — bağ
    "pozitif değil diye düşürülmez", yani sonucun kendisine göre seçme olmaz. Kaç bağın kırpıldığı
    `kirpilan_bag`'de. `kirp=False` yalnız kırpmanın bedelini ölçmek içindir (ablasyon değil, kol
    değil): o yolda pozitif olmayan kesişim düşürülür (`yedek_pozitif_degil`), çünkü çarpan > 0
    olmak zorunda.

    Döner: (bağlar, (düzey, grup, dalga, hafta) → eğim, sayılar sözlüğü)."""
    c = _ciftler(mar)
    bilgi = {"dislanan_cift": 0, "kirpilan_bag": 0, "yedek_az_dilim": 0, "yedek_esik": 0,
             "yedek_dar_yayilim": 0}
    if not kirp:
        bilgi["yedek_pozitif_degil"] = 0
    baglar, egimler = {duzey: {} for duzey in DUZEYLER}, {}
    if c.empty:
        return baglar, egimler, bilgi
    c = c.assign(dilim=maruziyet_modulu.dilim(c["maruziyet"], dilim_sayisi).to_numpy(),
                 Mx=c["M"] * c["maruziyet"], cift=1)
    for duzey in DUZEYLER:
        b = c.groupby([duzey, "dalga", "hafta", "dilim"])[["M", "Mx", "pay", "payda", "cift"]].sum()
        gecerli = (b["pay"] > 0) & (b["payda"] > 0) & (b["M"] > 0)
        # dilimi düşen çift bağa hiç giremez (hepsi aynı hafta hiç satmamış demektir)
        bilgi["dislanan_cift"] += int(b.loc[~gecerli, "cift"].sum())
        b = b[gecerli]
        if b.empty:
            continue
        x, y = b["Mx"] / b["M"], b["pay"] / b["payda"]
        g = pd.DataFrame({"n": 1.0, "S": b["M"], "Sx": b["M"] * x, "Sxx": b["M"] * x * x,
                          "Sy": b["M"] * y, "Sxy": b["M"] * x * y, "y": y})
        t = g.groupby(level=[0, 1, 2]).agg(n=("n", "sum"), S=("S", "sum"), Sx=("Sx", "sum"),
                                           Sxx=("Sxx", "sum"), Sy=("Sy", "sum"),
                                           Sxy=("Sxy", "sum"), alt=("y", "min"), ust=("y", "max"))
        ortx = t["Sx"] / t["S"]
        yayilim = np.sqrt(np.maximum(t["Sxx"] / t["S"] - ortx ** 2, 0.0))
        payda = t["S"] * t["Sxx"] - t["Sx"] ** 2
        egim = np.where(payda > 0, (t["S"] * t["Sxy"] - t["Sx"] * t["Sy"]) / payda.where(payda > 0),
                        0.0)
        kesisim = (t["Sy"] - egim * t["Sx"]) / t["S"]
        az, esikalti = t["n"] < 2, t["S"] < esik
        dar = yayilim < YAYILIM_ORANI * ortx
        bilgi["yedek_az_dilim"] += int(az.sum())
        bilgi["yedek_esik"] += int((~az & esikalti).sum())
        bilgi["yedek_dar_yayilim"] += int((~az & ~esikalti & dar).sum())
        uygun = ~(az | esikalti | dar)
        if kirp:
            bag = np.clip(kesisim, t["alt"], t["ust"])
            bilgi["kirpilan_bag"] += int((uygun & (bag != kesisim)).sum())
        else:
            bag = kesisim
            bilgi["yedek_pozitif_degil"] += int((uygun & (bag <= 0)).sum())
            uygun = uygun & (bag > 0)
        for (grup, dalga, hafta), v, e in zip(t.index[uygun], bag[uygun], egim[uygun]):
            baglar[duzey][(grup, int(dalga), int(hafta))] = float(v)
            egimler[(duzey, str(grup), int(dalga), int(hafta))] = float(e)
    return baglar, egimler, bilgi


def _fark_baglar(mar: pd.DataFrame, esik: int = ogrenme.YASAM_ESIGI) -> tuple[dict, dict, dict]:
    """E2b'nin bağları: **eşleşmiş bağın farkı** üstünde regresyon (Ruling: fark biçimi).

    Çift başına `Δlog r = δ(hafta) + γ · Δmaruziyet`, ağırlık `M` (iki haftanın stoklu gününün
    küçüğü, E1'in bağ ağırlığının aynısı); bağ `exp(δ(w))`, yani maruziyet farkı 0'a sabitlenmiş
    bağ. Hücre, farkla birlikte gider: düzey biçiminin (`_duzey_baglar`, ablasyon) bileşim
    kaymasına açık olan yeri budur. Aynı zamanda E2a'nın attığı bağları da kullanır — maruziyeti
    yüksek çiftler **sürekli eşdeğişken** olarak girer, dilim süzgeciyle atılmaz.

    Döner: (bağlar, (düzey, grup, dalga) → γ, {"dislanan_sifir_satis": log alınamayan çift})."""
    c = _ciftler(mar)
    olcul = c["dlog"].notna() & c["dmaruziyet"].notna()
    baglar, katsayi = {duzey: {} for duzey in DUZEYLER}, {}
    dislanan = {"dislanan_sifir_satis": int((~olcul).sum())}
    c = c[olcul]
    if c.empty:
        return baglar, katsayi, dislanan
    for duzey in DUZEYLER:
        for (grup, dalga), p in c.groupby([duzey, "dalga"], sort=True):
            delta, gama = _kukla_regresyon(p["hafta"], p["M"], p["dlog"], p["dmaruziyet"], esik)
            katsayi[(duzey, str(grup), int(dalga))] = gama
            for w, v in delta.items():
                baglar[duzey][(grup, int(dalga), w)] = float(np.exp(v))
    return baglar, katsayi, dislanan


def _duzey_baglar(mar: pd.DataFrame, esik: int = ogrenme.YASAM_ESIGI) -> tuple[dict, dict, dict]:
    """`E2b_duzey` ablasyonunun bağları: düzey regresyonu (`log r` ~ hafta etkisi + maruziyet).

    Spec §3.2'nin ilk yazımı; ana kol **değil** (hücre sabit etkisi yok, bileşim kayması geçer —
    `tests/test_egri.py::test_e2b_duzey_ablasyonu_bilesim_kaymasina_dayanmaz`). Beşinci yazının
    "apaçık regresyon zincirden kötü, sebebi şu" sayısı buradan gelir, bu yüzden koşulabilir
    kalıyor. Bağ `exp(β(w+1) − β(w))`."""
    t = mar[["dalga", "alt_kategori", "ust_kategori", "hafta", "A", "N", "maruziyet"]].copy()
    t["line"] = LINE
    t["_logr"] = np.log(t["A"].where(t["A"] > 0) / t["N"].where(t["N"] > 0))
    olcul = t["_logr"].notna() & t["maruziyet"].notna()
    baglar, katsayi = {duzey: {} for duzey in DUZEYLER}, {}
    dislanan = {"dislanan_sifir_satis": int((~olcul).sum())}
    t = t[olcul]
    if t.empty:
        return baglar, katsayi, dislanan
    for duzey in DUZEYLER:
        for (grup, dalga), p in t.groupby([duzey, "dalga"], sort=True):
            beta, gama = _kukla_regresyon(p["hafta"], p["N"], p["_logr"], p["maruziyet"], esik)
            katsayi[(duzey, str(grup), int(dalga))] = gama
            for w, b in beta.items():
                if w + 1 in beta:
                    baglar[duzey][(grup, int(dalga), w)] = float(np.exp(beta[w + 1] - b))
    return baglar, katsayi, dislanan


# ---------------------------------------------------------------------------
# Kollar
# ---------------------------------------------------------------------------


def e0_ham(k: Kayit) -> pd.DataFrame:
    """E0 — naif yol: ham haftalık satış (stoklu/stoksuz ayrımı yok, karakter bölmesi yok)."""
    y = _egri_kur(k.ham, k.sezon[:2], (("", _havuz_baglar(k.ham)),))
    y.attrs.update(_bag_sayilari(y))
    return y


def e1_bugunku(k: Kayit) -> pd.DataFrame:
    """E1 — sitenin bugünkü yöntemi: `markdown.ogrenme.yasam_egrileri` olduğu gibi.

    Yeniden türetilmez; kol "sitenin bugünkü hâli"ni temsil ettiği için markdown'ın kendi kodu
    çağrılır (yeniden yazım karşılaştırmayı anlamsız kılardı)."""
    y = ogrenme.yasam_egrileri(k.kayit, k.sezon[:2])
    y.attrs.update(_bag_sayilari(y))
    return y


def e2a_katmanli(k: Kayit, mar: pd.DataFrame, dilim_sayisi: int = sabitler.MARUZIYET_DILIM,
                 esik: int = sabitler.MARUZIYET_ESIGI) -> pd.DataFrame:
    """E2a — bağlar yalnız en alt maruziyet diliminden; eşik altında E1'in yedeklerine iner.

    `dilim_sayisi` ve `esik` **ablasyon parametresidir** (Ruling: ölç, ayarlama): öntanımlıları
    spec'in değerleridir (`MARUZIYET_DILIM = 4`, `MARUZIYET_ESIGI = 200`), manşet kol onlarla
    koşar; doğruluk ızgarası {2, 4} × {200, 50} ızgarasını yan yana raporlar. Kullanılan değerler
    `attrs`'te durur ki rapor satırını etiketleyebilsin."""
    _maruziyet_denetle(k, mar)
    d = maruziyet_modulu.dilim(mar["maruziyet"], dilim_sayisi)
    katmanlar = (("", _eslesmis_baglar(mar, d.to_numpy() == 0, esik)),
                 (E1_ONEK, _eslesmis_baglar(k.kayit)))
    y = _egri_kur(k.kayit, k.sezon[:2], katmanlar)
    y.attrs.update(_bag_sayilari(y, "E2a"), dislanan_olculemeyen=int((d < 0).sum()),
                   dilim_sayisi=int(dilim_sayisi), katmanli_esik=int(esik))
    return y


def e2b_regresyon(k: Kayit, mar: pd.DataFrame, dilim_sayisi: int = sabitler.MARUZIYET_DILIM,
                  esik: int = sabitler.MARUZIYET_ESIGI, kirp: bool = True) -> pd.DataFrame:
    """E2b — dilim başına eşleşmiş bağ, maruziyet 0'a doğrusal uzatma (`_binli_baglar`).

    `dilim_sayisi` ve `esik` E2a'nınkiyle aynı ablasyon parametreleridir, aynı öntanımlılarla;
    `kirp` kırpmayı kapatır (yalnız kırpmanın bedelini ölçmek için, `_binli_baglar`)."""
    return _maruziyet_kolu(k, mar, lambda t: _binli_baglar(t, dilim_sayisi, esik, kirp), "E2b",
                           dilim_sayisi=int(dilim_sayisi), katmanli_esik=int(esik))


def e2b_fark(k: Kayit, mar: pd.DataFrame) -> pd.DataFrame:
    """`E2b_fark` **ablasyonu** — eşleşmiş bağın farkı: `Δlog r` ~ hafta etkisi + `Δmaruziyet`.

    Bileşim kaymasına dayanır (hücre farkla gider) ama çiftin iki haftasının da satışı pozitif
    olmak zorunda olduğu için **sonucun kendisine göre seçer**: geç haftalarda satışı sıfıra inen
    hücreler düşer, kalan çiftler iyi satanlardır, eğri olduğundan yavaş söner (gerçek AW24'te
    çiftlerin %51'i düştü). Ayrıca akışın yalnız **değişimini** görür, düzeyini göremez."""
    return _maruziyet_kolu(k, mar, _fark_baglar, "E2b_fark")


def e2b_duzey(k: Kayit, mar: pd.DataFrame) -> pd.DataFrame:
    """`E2b_duzey` **ablasyonu** — düzey regresyonu: `log r` ~ hafta etkisi + maruziyet.

    Spec §3.2'nin ilk yazımı; hücre sabit etkisi olmadığı için bileşim kayması geçer."""
    return _maruziyet_kolu(k, mar, _duzey_baglar, "E2b_duzey")


def _maruziyet_kolu(k: Kayit, mar: pd.DataFrame, kestirim, kol: str, **etiket) -> pd.DataFrame:
    """E2b biçimlerinin ortak gövdesi: ölçülemeyen maruziyeti dışla, bağları kur, E1'e yedek.

    `kestirim` (bağlar, katsayı, bilgi) döner; `bilgi` kola özgü sayılar (`attrs`'e girer).
    `kirilan_cift`: ölçülemeyen maruziyetli satır düştüğü için **kırılan** eşleşmiş çift sayısı
    (satır düşmesinin bağ tarafındaki bedeli; ölçülemeyen satır yoksa 0 ve hesaplanmaz)."""
    _maruziyet_denetle(k, mar)
    d = maruziyet_modulu.dilim(mar["maruziyet"])
    olculemeyen = int((d < 0).sum())
    olculen = mar[d.to_numpy() >= 0]
    kirilan = len(_ciftler(mar)) - len(_ciftler(olculen)) if olculemeyen else 0
    baglar, katsayi, bilgi = kestirim(olculen)
    katmanlar = (("", baglar), (E1_ONEK, _eslesmis_baglar(k.kayit)))
    y = _egri_kur(k.kayit, k.sezon[:2], katmanlar)
    y.attrs.update(_bag_sayilari(y, kol), dislanan_olculemeyen=olculemeyen,
                   kirilan_cift=int(kirilan), maruziyet_katsayisi=katsayi, **bilgi, **etiket)
    return y


def uret(ad: str, k: Kayit, mar: pd.DataFrame | None = None, **secenek) -> pd.DataFrame:
    """Kol adından eğri tablosu (`sabitler.KOLLAR` + `ABLASYONLAR`; `E3` kahin eğrisi `hakem`'de).

    `secenek` kolun üreticisine geçer (E2a'nın `dilim_sayisi`, `esik` ablasyon parametreleri);
    parametresi olmayan bir kola seçenek verilirse `TypeError` gelir."""
    if ad == "E0":
        return e0_ham(k, **secenek)
    if ad == "E1":
        return e1_bugunku(k, **secenek)
    if ad in ("E2a", "E2b", *ABLASYONLAR):
        if mar is None:
            raise ValueError(f"{ad} maruziyet tablosunu ister (`maruziyet.maruziyet_tablosu`)")
        uretici = {"E2a": e2a_katmanli, "E2b": e2b_regresyon, "E2b_fark": e2b_fark,
                   "E2b_duzey": e2b_duzey}[ad]
        return uretici(k, mar, **secenek)
    if ad == "E3":
        raise ValueError("E3 kahin eğrisi `hakem.e3_kahin`'de üretilir; `egri` yalnız yayımlanan "
                         "veriden eğri kurar")
    raise ValueError(f"bilinmeyen kol {ad!r}; `egri`nin kolları: E0, E1, E2a, E2b "
                     f"(ablasyon: {', '.join(ABLASYONLAR)})")


def _maruziyet_denetle(k: Kayit, mar: pd.DataFrame) -> None:
    """E2 kolları maruziyet tablosunun kayıt satırlarıyla **birebir** olmasına dayanır."""
    eksik = [s for s in _MARUZIYET_SUTUNLARI if s not in mar.columns]
    if eksik:
        raise ValueError(f"maruziyet tablosunda eksik sütun: {eksik}")
    if len(mar) != len(k.kayit):
        raise ValueError(f"maruziyet tablosu kayıtla aynı satırlarda değil: "
                         f"{len(mar)} ≠ {len(k.kayit)}")
    # E2a'nın dilim süzgeci konum üstünden çalışır: sıra kaymışsa sessizce yanlış bağ kurulur
    for s in ("hucre", "hafta"):
        if not np.array_equal(mar[s].to_numpy(), k.kayit[s].to_numpy()):
            raise ValueError(f"maruziyet tablosunun {s} sırası kayıtla aynı değil")

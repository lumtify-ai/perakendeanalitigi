"""Hakem: ölçüm penceresi ve gizli gerçekten gelen kâhin girdileri (yalnız ölçüm; spec §4, §5; Ruling R-PF2, R15).

    bas, bit = pencere(k, sezon)      # sezon + outlet akışı penceresi [bas, bit): vakanın tek pencere tanımı
    gercek_talep(lum, sezon)          # option_id → pencerede toplam talep (adet), yolun Lumoda koşusundan
    gercek_pay()                      # motorun IKAME_PAYI'si, `gecis.gecis_payi` şemasında (kaynak "gercek")
    moq_fazlasi(lum, sezon, w)        # option_id → Lumoda'nın ilk alımında MOQ tabanının eklediği adet

Bu modül ölçüm tarafındadır (`tests/test_sizinti.py` `OLCUM_MODULLERI`; `simulasyon.KOSU_DISI`). Karar modülleri
bunu içe aktarmaz; kâhin kolları (Görev 7) gizli girdiyi buradan alıp `model.girdi_kur`'a **argüman** olarak verir.

**Pencere** (`pencere`). Oyun sezonunun (`sabitler.OYUN_SEZONLARI`) Collection option'larının en erken lansmanından
en geç çıkışından `OUTLET_AKISI_GUN` (84) gün sonrasına: `[min lansman, max çıkış + 84)`. Çıkıştan sonraki 84 gün
v4'ün outlet akışı penceresidir (`perakende_veri.v4.cesit`); İndirim Takvimi'nin `yan_etki` penceresiyle aynı.
AW24 [2024-08-19, 2025-05-19), SS25 [2025-02-10, 2025-11-17); `bit` bir pazartesidir (mağaza stok fotoğrafı günü).
Tarihler koşunun kendi `urun` tablosundan okunur. `olcutler` ve `gercek_talep` bu pencereyi kullanır; başka yerde
pencere tanımlanmaz.

**Gerçek talep** (`gercek_talep`; R-PF2, R15). Oyun sezonunun her Collection option'ı için pencerede `gercek.talep`
toplamı (bütün mağazalar ve ONL; karşılanan + karşılanmayan, SKU → option), **verilen Lumoda koşusundan**: yolun
müşteri akışı ve Lumoda'nın fiyat yolundaki (markdown dahil) talep, liste fiyatındaki λ değil. Bu yüzden yoldan
yola değişir; `model`'in kendi kestirimiyle aynı niceliktir. Talep satırı olmayan option 0. Kesen koşu verilirse
`ValueError` (`meta`'da çarpan ya da kesilen var).

**Gerçek pay** (`gercek_pay`). `perakende_veri.v4.sabitler.IKAME_PAYI` (motorun `satis.ikame` adımının okuduğu
sözlük), `alt_kategori, pay, olay_sayisi, kaynak` sütunlarıyla: `olay_sayisi` 0, `kaynak` "gercek"; `alt_kategori`
sırasıyla. `kahin_pay` kolunun ve `olcutler.gecis_hatasi`'nın girdisi.

**MOQ fazlası** (`moq_fazlasi`). Lumoda'nın ilk alımı `max(MOQ, 10'a yukarı(tahmin))`, sonra tedarikçi
kapasitesiyle kırpılır (`perakende_veri.v4.plan.ilk_alim`). `tahmin` Lumoda'nın plan λ'sından ön-MOQ talep tahmini
(`plan.talep_tahmini(w.plan_ozeti, w.optionlar)`; yayımlanmaz). Option başına fazla = `max(0, ilk sipariş adedi −
10'a yukarı(tahmin))`: MOQ bağlamıyorsa 0, kapasite kırptıysa 0, MOQ bağlıyorsa MOQ − yuvarlanmış tahmin. İlk sipariş
adedi `lum`'un `siparis` tablosundan (tip `ilk`). `w` Lumoda dünyası (kollar arasında plan aynıdır).
"""

import numpy as np
import pandas as pd
from perakende_veri.v4 import sabitler as v4_sabitler
from perakende_veri.v4.cesit import OUTLET_AKISI_GUN
from perakende_veri.v4.plan import moq_yuvarla, talep_tahmini

from rasyonalizasyon import sabitler
from rasyonalizasyon.gecis import SUTUNLAR as PAY_SUTUNLARI

LINE = "Collection"
URUN = ["urun_id", "option_id", "line", "sezon_kodu", "alt_kategori", "fiyat_segmenti", "alis_fiyati",
        "lansman_tarihi", "cikis_tarihi"]


# ---------------------------------------------------------------------------
# Kapsam ve pencere
# ---------------------------------------------------------------------------


def oyun_sezonu(sezon: str) -> str:
    if sezon not in sabitler.OYUN_SEZONLARI:
        raise ValueError(f"sezon {sabitler.OYUN_SEZONLARI}'den biri olmalı: {sezon!r}")
    return sezon


def urun_tablosu(k) -> pd.DataFrame:
    """Koşunun `urun` tablosu (`URUN` sütunları; kimlikler ve kategoriler str)."""
    u = k.tablo("urun", URUN)
    for c in ("urun_id", "option_id", "line", "sezon_kodu", "alt_kategori", "fiyat_segmenti"):
        u[c] = u[c].astype(str)
    return u


def kapsam(urun: pd.DataFrame, sezon: str) -> pd.DataFrame:
    """Oyun sezonunun Collection SKU'ları (`urun_tablosu` satırları)."""
    oyun_sezonu(sezon)
    u = urun[(urun["line"] == LINE) & (urun["sezon_kodu"] == sezon)]
    if u.empty:
        raise ValueError(f"koşunun urun tablosunda {sezon} Collection option'ı yok")
    return u


def pencere(k, sezon: str, urun: pd.DataFrame | None = None) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Sezon + outlet akışı penceresi `[bas, bit)` (modül notu). `urun`: koşunun `urun_tablosu`'su (yeniden
    okunmaz)."""
    u = kapsam(urun_tablosu(k) if urun is None else urun, sezon)
    bas = pd.Timestamp(u["lansman_tarihi"].min()).normalize()
    bit = pd.Timestamp(u["cikis_tarihi"].max()).normalize() + pd.Timedelta(days=OUTLET_AKISI_GUN)
    if bit.dayofweek != 0:
        raise ValueError(f"pencere sonu pazartesi değil (mağaza stok fotoğrafı yok): {bit.date()}")
    return bas, bit


def pencerede(tarih: pd.Series, bas: pd.Timestamp, bit: pd.Timestamp) -> np.ndarray:
    t = pd.to_datetime(tarih)
    return ((t >= bas) & (t < bit)).to_numpy()


# ---------------------------------------------------------------------------
# Kâhin girdileri
# ---------------------------------------------------------------------------


def lumoda_mi(k) -> bool:
    return k.meta.get("ilk_alim_carpani") is None and not k.meta.get("kesilen")


def gercek_talep(lum, sezon: str) -> pd.Series:
    """option_id → pencerede toplam talep, adet (modül notu); `option_id` sırasıyla, ad "talep"."""
    if not lumoda_mi(lum):
        raise ValueError("gercek_talep yolun Lumoda koşusundan okunur (çarpansız, kesmesiz koşu verilmeli)")
    u = urun_tablosu(lum)
    kap = kapsam(u, sezon)
    bas, bit = pencere(lum, sezon, u)
    g = lum.tablo("gercek", ["tarih", "urun_id", "talep"], urunler=kap["urun_id"])
    g = g[pencerede(g["tarih"], bas, bit)]
    sku_opt = kap.set_index("urun_id")["option_id"]
    t = g["talep"].astype(np.int64).groupby(g["urun_id"].astype(str).map(sku_opt)).sum()
    optionlar = pd.Index(sorted(kap["option_id"].unique()), name="option_id")
    return t.reindex(optionlar, fill_value=0).astype(np.int64).rename("talep")


def gercek_pay() -> pd.DataFrame:
    """Motorun `IKAME_PAYI`'si `gecis_payi` şemasında (modül notu)."""
    p = v4_sabitler.IKAME_PAYI
    alt = sorted(p)
    return pd.DataFrame({"alt_kategori": alt, "pay": [float(p[a]) for a in alt],
                         "olay_sayisi": np.zeros(len(alt), dtype=np.int64), "kaynak": "gercek"})[PAY_SUTUNLARI]


def ilk_alim(k, sezon: str | None = None) -> pd.Series:
    """option_id → koşunun `siparis` tablosundaki ilk sipariş adedi (tip `ilk`, SKU'lar toplamı); `sezon`
    verilirse yalnız onun Collection option'ları (siparişi olmayan 0)."""
    sp = k.tablo("siparis", ["tip", "option_id", "adet"])
    sp = sp[sp["tip"].astype(str) == "ilk"]
    a = sp["adet"].astype(np.int64).groupby(sp["option_id"].astype(str)).sum()
    if sezon is None:
        return a.rename("adet")
    opt = pd.Index(sorted(kapsam(urun_tablosu(k), sezon)["option_id"].unique()), name="option_id")
    return a.reindex(opt, fill_value=0).astype(np.int64).rename("adet")


def moq_fazlasi(lum, sezon: str, w) -> pd.Series:
    """option_id → Lumoda'nın ilk alımında MOQ tabanının eklediği adet (modül notu)."""
    adet = ilk_alim(lum, sezon)
    opt = w.optionlar
    tahmin = pd.Series(talep_tahmini(w.plan_ozeti, opt), index=opt["option_id"].astype(str).to_numpy())
    yuvarlanmis = moq_yuvarla(tahmin.reindex(adet.index).to_numpy(dtype=float), 0)
    return pd.Series(np.maximum(adet.to_numpy() - yuvarlanmis, 0).astype(np.int64), index=adet.index,
                     name="moq_fazlasi")

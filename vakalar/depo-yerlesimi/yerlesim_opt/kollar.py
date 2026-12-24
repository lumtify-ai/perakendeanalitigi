"""Kollar: her biri bir pencerenin yerleşim tablosunu kurar (spec §4.1).

- **Y0** Lumoda'nın yayımlanan yerleşimi: alt kategori, sonra ürün kodu; her sezon başında hepsi yeniden.
- **Y1** en çok satır beklenen ürün sevk alanına en yakın göze. **Y2** aynı ürün bedeli en düşük göze (`bedel`).
- **Y3** Y2'nin bedeli, ama kalan ürün yalnız kazancı taşımasını geçerse yer değiştirir (`degeni`). **Y4** Y3, ayrıca
  sezon içinde `p` haftada bir pazartesi geçerli aynı kural. **Y5** Y4, ayrıca her karar gecesinin sonunda birlikte
  istenen ürünler aynı seviyede yan yana (`birlikte`).

Karşılaştırma kolları, manşet adayı değildir:

- **tasimasiz** kalan ürün yerinde durur, yeni ürün Lumoda'nın sırasıyla boş gözlere girer;
- **yalniz_seviye** her ürün Lumoda'nın o dönemdeki koridor ve rafında kalır, rafın sekiz gözü beklenen satıra göre en
  hızlı seviyeden dolar;
- **bilen** Y2'nin, beklenen yerine dönemin gerçek satırını okuyan hali. Geleceği gören tek koldur.

**Karar geceleri** pencerenin ilk günü ve penceredeki sezon sınırlarıdır (sezon başı); ufuk, pencere daha önce bitse de
dönemin sonuna kadardır. Yalnız Y4 ve Y5'in sezon içi geceleri de vardır, onların ufku en çok `h` gündür. Dönemin
ürün listesi yayımlanan `yerlesim`'dendir, bütün kollarda aynıdır.

**Geleceği görmeme.** Kollar talebi yalnız `Baglam.beklenen` ve `Baglam.gecmis_turlar`'dan alır; ikisi de karar
gününden önceki günleri keser.
`Baglam.gercek` yalnız `bilen` içindir.

Her tablo pencereden önceki günü Lumoda'nın o günkü yerleşiminin **tamamıyla** taşır (`tablo`): ilk gecenin taşıması
ondan sayılır, eksik ürünün taşıması bedava kalırdı.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
import pandas as pd

from .arama import Kestirim
from .bedel import goz_bedeli, ucuzdan
from .beklenen import beklenen
from .birlikte import cift_agirligi, yan_yana
from .degeni import iyilestir, uzakliklar
from .dizilis import BIR_GUN, SUTUNLAR, _ornek, lumoda
from .gecmis import Gunluk, Turlar, gunluk_satir, turlar as turlari_kur, urunler
from .sabitler import BIRLIKTE_EN_COK, GECMIS, YONTEMLER
from .tasima import _gunun, malli


@dataclass(frozen=True)
class YerlesimAyari:
    """`alfa`: gidip dönmenin satıra düşen payı (Y2'den başlayarak). `p`: sezon içinde kaç haftada bir taşınır, `h`: o
    gecelerin ufku (gün, 0 dönem sonuna kadar); ikisini de yalnız sezon içinde taşıyan kollar okur."""
    alfa: float = 1.0
    p: int = 0
    h: int = 0

    def __post_init__(self):
        object.__setattr__(self, "alfa", float(self.alfa))  # 1 ve 1.0 aynı kimlik
        if not (math.isfinite(self.alfa) and min(self.alfa, self.p, self.h) >= 0):
            raise ValueError(f"eksi ya da sonsuz ayar: {self}")

    @property
    def kimlik(self) -> str:
        return f"a{self.alfa!r}-p{self.p}-h{self.h}"


@dataclass(frozen=True, eq=False)
class Baglam:
    """Bir pencerede kolların gördüğü her şey (`baglam`). `araliklar[i]`: karar gecesinin günü ve dönemin son günü,
    `listeler[i]`: o dönemin ürünleri, kod sırasında."""
    pencere: tuple[pd.Timestamp, pd.Timestamp]
    araliklar: tuple[tuple[pd.Timestamp, pd.Timestamp], ...]
    listeler: tuple[pd.Index, ...]
    gunluk: Gunluk
    urun: pd.DataFrame      # `gecmis.urunler`
    lokasyon: pd.DataFrame  # yalnız toplama gözleri, `lokasyon_no` sırasında
    lumoda: pd.DataFrame    # `dizilis.lumoda`
    onceki: pd.Series       # pencereden önceki günün yerleşimi, ürün -> göz
    kestirim: Kestirim
    w: int
    yontem: str             # "T" ya da "D"; `turlar`'ın yöntemi
    son_okunan: pd.Timestamp  # okunan son emir tarihi; `gunluk`'te bundan sonra yalnız o gecenin siparişleri olabilir
    turlar: Turlar | None = None  # Lumoda yerleşimindeki turlar; yalnız Y5 ister

    def beklenen(self, gun, son_gun, liste) -> pd.Series:
        """Ürünlerin `[gun, son_gun]`'de beklenen satırı; yalnız `gun`'den önceki satırlardan."""
        return beklenen(self.gunluk.once(gun), self.urun, liste, gun, son_gun, self.w)

    def gecmis_turlar(self, gun) -> Turlar:
        """`gun`'den önceki `w` haftanın turları (veri daha geç başlıyorsa olan günler)."""
        if self.turlar is None:
            raise ValueError("bağlamda turlar yok: `baglam(…, turlar=True)`")
        return self.turlar.arasi(max(gun - 7 * self.w * BIR_GUN, self.gunluk.gunler[0]), gun - BIR_GUN)

    def gercek(self, gun, son_gun, liste) -> pd.Series:
        """Ürünlerin `[gun, son_gun]`'deki gerçek satırı: **geleceği okur**, yalnız `bilen` içindir. `son_gun` okunan son
        günü aşarsa `ValueError`: kırpılan toplam sessizce eksik kalırdı."""
        gun, son_gun = map(pd.Timestamp, (gun, son_gun))
        if son_gun < gun:
            raise ValueError(f"ters ufuk: {gun.date()} … {son_gun.date()}")
        if son_gun > self.son_okunan:
            raise ValueError(f"gerçek satırlar okunmamış: {self.son_okunan.date()} gününden sonrası, istenen {son_gun.date()}")
        a, b = self.gunluk.gunler.searchsorted([gun, son_gun + BIR_GUN])
        return pd.Series(self.gunluk.satir[self.gunluk.yer(liste), a:b].sum(axis=1), index=pd.Index(liste), name="gercek")


def baglam(veri, pencere, kestirim: Kestirim, w: int, yontem: str, veri_bas=GECMIS[0], turlar: bool = False) -> Baglam:
    """`veri`: verinin başından (`veri_bas`) en az pencerenin son gününden önceki güne kadar okunmuş `toplama_emri` ve
    `toplama_satiri`, depo tabloları, yayımlanan `yerlesim` ve `urun` (`gecmis.urun_oku`). Kısa okunan tablo `ValueError`
    verir: ürünler sessizce 0 satır alırdı. `bilen` için tablolar dönem sonuna kadar okunmalıdır. `turlar`: Y5'in okuduğu
    turlar da kurulsun; öbür kollara gerekmez, uzun pencerede dakika sürebilir."""
    if yontem not in YONTEMLER:
        raise ValueError(f"bilinmeyen toplama yöntemi: {yontem!r}")
    bas, bit = map(pd.Timestamp, pencere)
    gunluk = gunluk_satir(veri)
    if gunluk.gunler[0] != pd.Timestamp(veri_bas):
        raise ValueError(f"günlük satırlar verinin başında ({pd.Timestamp(veri_bas).date()}) başlamıyor: {gunluk.gunler[0].date()}")
    # okunan son tarihten sonraki toplama gününde yalnız o gecenin siparişleri vardır: karar ondan önceki güne dayanamaz
    if (son := veri.tablolar["toplama_emri"].tarih.max()) < bit - BIR_GUN:
        raise ValueError(f"günlük satırlar {(bit - BIR_GUN).date()} gününe kadar okunmamış, sonrası eksik: {son.date()}")

    lum = lumoda(veri, pencere)
    onceki = _gunun(lum, bas - BIR_GUN)
    if onceki.empty:
        raise ValueError(f"yayımlanan yerleşimde pencereden önceki gün yok: {(bas - BIR_GUN).date()}")
    donem = lum[lum.gecerli_bit >= bas][["gecerli_bas", "gecerli_bit"]].drop_duplicates().sort_values("gecerli_bas")
    araliklar = tuple((max(a, bas), b) for a, b in donem.itertuples(index=False))
    lok = veri.tablolar["depo_lokasyon"]
    return Baglam(pencere=(bas, bit), araliklar=araliklar, listeler=tuple(_gunun(lum, a).index for a, _ in araliklar),
                  gunluk=gunluk, urun=urunler(veri),
                  lokasyon=lok[lok.bolge == "toplama"].sort_values("lokasyon_no", ignore_index=True),
                  lumoda=lum, onceki=onceki, kestirim=kestirim, w=w, yontem=yontem, son_okunan=son,
                  turlar=turlari_kur(yontem, (max(bas - 7 * w * BIR_GUN, gunluk.gunler[0]), bit - BIR_GUN), veri) if turlar else None)


# ---------------------------------------------------------------------------
# Ortak parçalar
# ---------------------------------------------------------------------------


def tablo(b: Baglam, dizilisler: Sequence[tuple[pd.Timestamp, pd.Series]]) -> pd.DataFrame:
    """Yerleşim tablosu: önceki gün Lumoda'nın tamamı, sonra her (gün, ürün -> göz) dizilişi bir sonrakine kadar;
    sonuncusu dönemin sonuna kadar. Günler artan sıradadır, ilki pencerenin ilk günüdür."""
    gunler = [gun for gun, _ in dizilisler]
    bitisler = [*(gun - BIR_GUN for gun in gunler[1:]), b.araliklar[-1][1]]
    onceki_gun = b.pencere[0] - BIR_GUN
    satirlar = [(onceki_gun, onceki_gun, b.onceki), *((g, bit, y) for (g, y), bit in zip(dizilisler, bitisler, strict=True))]
    return pd.concat([pd.DataFrame({"urun_id": y.index.to_numpy(object), "gecerli_bas": g, "gecerli_bit": bit,
                                    "lokasyon_id": y.to_numpy(object)}) for g, bit, y in satirlar], ignore_index=True)[SUTUNLAR]


def coktan(satir: pd.Series) -> pd.Index:
    """Ürünler, satırı çok olandan başlayarak; eşitlikte ürün kodu."""
    satir = satir.sort_index()
    return satir.index[np.argsort(-satir.to_numpy(float), kind="stable")]


def yerlestir(sirali, gozler: np.ndarray) -> pd.Series:
    """Sıradaki ürün sıradaki göze; ürün -> göz. Göz yetmezse `ValueError`."""
    if len(sirali) > len(gozler):
        raise ValueError(f"göz yetmiyor: {len(sirali)} ürün, {len(gozler)} göz")
    return pd.Series(gozler[:len(sirali)], index=pd.Index(sirali, dtype=object), dtype=object)


def bos(gozler: np.ndarray, dolu: pd.Series) -> np.ndarray:
    """`gozler`'den, `dolu`'nun (ürün -> göz) tutmadıkları; sıra korunur."""
    return gozler[~pd.Index(gozler).isin(dolu)]


def lumoda_sirasi(urun: pd.DataFrame, liste) -> pd.Index:
    """Lumoda'nın dizme sırası: alt kategori, sonra ürün kodu. Ürün tablosunda olmayan ürün `ValueError`."""
    liste = pd.Index(liste)
    if len(eksik := liste[~liste.isin(urun.urun_id)]):
        raise ValueError(f"ürün tablosunda olmayan ürün: {_ornek(eksik)}")
    u = urun[urun.urun_id.isin(liste)]
    return pd.Index(u.sort_values(["alt_kategori", "urun_id"]).urun_id.to_numpy(object))


# ---------------------------------------------------------------------------
# Kollar
# ---------------------------------------------------------------------------


def _bastan(b: Baglam, bedel: np.ndarray, satir: Callable[..., pd.Series]) -> pd.DataFrame:
    """Her karar gecesi hepsi yeniden: satırı çok olan ürün ucuz göze. Ürün başına bir göz varken Σ satır × bedeli en aza
    indiren diziliş budur."""
    gozler = ucuzdan(b.lokasyon, bedel)
    return tablo(b, [(gun, yerlestir(coktan(satir(gun, son, liste)), gozler))
                     for (gun, son), liste in zip(b.araliklar, b.listeler, strict=True)])


def _y0(b: Baglam, ayar: YerlesimAyari) -> pd.DataFrame:
    return b.lumoda.copy()


def _y1(b: Baglam, ayar: YerlesimAyari) -> pd.DataFrame:
    return _bastan(b, goz_bedeli(b.lokasyon, b.kestirim, 1.0, arama=False), b.beklenen)


def _y2(b: Baglam, ayar: YerlesimAyari) -> pd.DataFrame:
    return _bastan(b, goz_bedeli(b.lokasyon, b.kestirim, ayar.alfa), b.beklenen)


def _bilen(b: Baglam, ayar: YerlesimAyari) -> pd.DataFrame:
    return _bastan(b, goz_bedeli(b.lokasyon, b.kestirim, ayar.alfa), b.gercek)


def _tasimasiz(b: Baglam, ayar: YerlesimAyari) -> pd.DataFrame:
    yer, dizilisler = b.onceki, []
    for (gun, _), liste in zip(b.araliklar, b.listeler, strict=True):
        kalan = yer[yer.index.isin(liste)]
        yeni = lumoda_sirasi(b.urun, liste.difference(kalan.index))
        yer = pd.concat([kalan, yerlestir(yeni, bos(b.lokasyon.lokasyon_id.to_numpy(object), kalan))])
        dizilisler.append((gun, yer))
    return tablo(b, dizilisler)


def _yalniz_seviye(b: Baglam, ayar: YerlesimAyari) -> pd.DataFrame:
    raf = pd.Series(list(zip(b.lokasyon.koridor, b.lokasyon.raf)), index=b.lokasyon.lokasyon_id)
    # rafın sıradaki en hızlı gözü, rafın sıradaki en çok satan ürününe
    goz = pd.DataFrame({"lokasyon_id": ucuzdan(b.lokasyon, goz_bedeli(b.lokasyon, b.kestirim, 0.0))})
    goz["raf"] = raf.loc[goz.lokasyon_id].to_numpy()
    goz["sira"] = goz.groupby("raf").cumcount()
    dizilisler = []
    for (gun, son), liste in zip(b.araliklar, b.listeler, strict=True):
        u = pd.DataFrame({"urun_id": coktan(b.beklenen(gun, son, liste))})
        u["raf"] = raf.loc[_gunun(b.lumoda, gun).loc[u.urun_id]].to_numpy()
        u["sira"] = u.groupby("raf").cumcount()
        u = u.merge(goz, how="left", on=["raf", "sira"], validate="1:1")
        dizilisler.append((gun, u.set_index("urun_id").lokasyon_id))
    return tablo(b, dizilisler)


def sezon_ici(bas: pd.Timestamp, son: pd.Timestamp, p: int) -> pd.DatetimeIndex:
    """`bas`'ta başlayan dönemin sezon içi karar günleri, `son` dahil: `p` haftada bir pazartesi, ilki `bas`'tan en az
    `p` hafta sonra."""
    return pd.date_range(bas + 7 * p * BIR_GUN, son, freq="W-MON")[::p]


class Karar(NamedTuple):
    """Bir karar gecesinin kendi hesabında saydığı taşıma. Ölçülenin üst sınırıdır: ölçüm yalnız gecenin net değişimini
    görür (`degeni`)."""
    tarih: pd.Timestamp
    hareket: int       # `iyilestir`
    hareket_sn: float
    takas: int         # `yan_yana`, yalnız Y5
    takas_sn: float


def _degeni(b: Baglam, ayar: YerlesimAyari, arada: bool, en_cok_takas: int = 0, kayit: list[Karar] | None = None) -> pd.DataFrame:
    """Y3, Y4 ve Y5. Sezon başında kalan ürün yerindedir, yeni ürün ucuz boş göze girer; her karar gecesi `iyilestir`,
    Y5'te ardından en çok `en_cok_takas` takasla `yan_yana`. `kayit` verilirse her karar gecesi ona bir `Karar` ekler;
    yerleşim aynıdır."""
    if arada and ayar.p < 1:
        raise ValueError(f"sezon içinde taşıyan kol en az 1 hafta ister (p): {ayar}")
    bedel = goz_bedeli(b.lokasyon, b.kestirim, ayar.alfa)
    ucuz, uzaklik = ucuzdan(b.lokasyon, bedel), uzakliklar(b.lokasyon)
    kimlik, seviye = b.lokasyon.lokasyon_id.to_numpy(object), b.lokasyon.seviye.to_numpy()
    lansman = b.urun.set_index("urun_id").lansman

    def gece(gun: pd.Timestamp, son: pd.Timestamp, onceki: pd.Series, liste: pd.Index) -> pd.Series:
        satir = b.beklenen(gun, son, liste)
        kalan = onceki[onceki.index.isin(liste)]
        yeni = coktan(satir[~liste.isin(kalan.index)])
        yer = pd.concat([kalan, yerlestir(yeni, bos(ucuz, kalan))]).loc[liste]
        # yeni ürünün ilk yerleşmesi, malı gelmiş olsa da, taşıma değildir (spec §3): gözü bu gece fiziksel olarak boştur
        tasinir = liste.isin(malli(gun, b.gunluk.once(gun).satir_ilk_gun, lansman)) & liste.isin(kalan.index)
        hareket, takas = [], []
        i = iyilestir(pd.Index(kimlik).get_indexer(yer), satir.to_numpy(), bedel, tasinir, uzaklik, kayit=hareket)
        if en_cok_takas:
            t = b.gecmis_turlar(gun)
            # son `w` haftanın çiftleri, gecenin ufkuna ölçekli; metre başına saniyeyle
            sn_m = b.kestirim.yurume_sn_m * ((son - gun).days + 1) / len(t.gunler)
            i = yan_yana(i, satir.to_numpy(), bedel, tasinir, sn_m * cift_agirligi(t, b.gunluk.yer(liste)), uzaklik, seviye,
                         en_cok=en_cok_takas, kayit=takas)
        if kayit is not None:
            kayit.append(Karar(gun, len(hareket), math.fsum(h.sure for h in hareket), len(takas), math.fsum(t.sure for t in takas)))
        return pd.Series(kimlik[i], index=liste)

    yer, dizilisler = b.onceki, []
    for (bas, son), liste in zip(b.araliklar, b.listeler, strict=True):
        yer = gece(bas, son, yer, liste)
        dizilisler.append((bas, yer))
        for gun in sezon_ici(bas, min(son, b.pencere[1]), ayar.p) if arada else ():
            yeni = gece(gun, min(son, gun + (ayar.h - 1) * BIR_GUN) if ayar.h else son, yer, liste)
            if not yeni.equals(yer):
                dizilisler.append((gun, yer := yeni))
    return tablo(b, dizilisler)


def _y3(b: Baglam, ayar: YerlesimAyari, kayit: list[Karar] | None = None) -> pd.DataFrame:
    return _degeni(b, ayar, arada=False, kayit=kayit)


def _y4(b: Baglam, ayar: YerlesimAyari, kayit: list[Karar] | None = None) -> pd.DataFrame:
    return _degeni(b, ayar, arada=True, kayit=kayit)


def _y5(b: Baglam, ayar: YerlesimAyari, kayit: list[Karar] | None = None) -> pd.DataFrame:
    return _degeni(b, ayar, arada=True, en_cok_takas=BIRLIKTE_EN_COK, kayit=kayit)


def _y5_sinirsiz(b: Baglam, ayar: YerlesimAyari, kayit: list[Karar] | None = None) -> pd.DataFrame:
    return _degeni(b, ayar, arada=True, en_cok_takas=sys.maxsize, kayit=kayit)


@dataclass(frozen=True)
class Kol:
    """`kur(baglam, ayar)`; taşımayı fiyatlayan kollar (`TASIYAN`) üçüncü olarak bir `Karar` listesi de alır."""
    ad: str
    kur: Callable[..., pd.DataFrame]


KOLLAR = {k.ad: k for k in (Kol("Y0", _y0), Kol("Y1", _y1), Kol("Y2", _y2), Kol("Y3", _y3), Kol("Y4", _y4), Kol("Y5", _y5),
                            Kol("tasimasiz", _tasimasiz), Kol("yalniz_seviye", _yalniz_seviye), Kol("bilen", _bilen))}
# Merdivende ve karşılaştırmada yoktur: Y5'in takas sınırının (`BIRLIKTE_EN_COK`) sonucu gizleyip gizlemediğini ölçer
Y5_SINIRSIZ = Kol("Y5_sinirsiz", _y5_sinirsiz)
TASIYAN = ("Y3", "Y4", "Y5", Y5_SINIRSIZ.ad)

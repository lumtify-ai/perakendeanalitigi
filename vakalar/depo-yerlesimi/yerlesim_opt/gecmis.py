"""Kolların talep için gördüğü her şey: ürün × gün toplama satırı ve hacmi, turların ürünleri, ürün tablosu.

`Gunluk`, mağaza ve online satırları birlikte, emrin **doğal toplama gününe** (`toplama_opt.girdi.is_gunu`) yazar;
toplama yönteminden bağımsızdır. Kol yalnız `once(gun)`'ü alır: karar gününden önceki günler. Tek istisna, dönemin
gerçek satırlarını bilerek okuyan karşılaştırma koludur. Ürün listesi `urun_fizik`'indir, satırlardan kurulmaz: hangi
ürünün ileride satılacağı listeden okunamaz.

`satir_ilk_gun` ve `gunluk_hacim`, `tasima` ile `yan`'ın beklediği biçimdedir. İlk gün, okunan tabloların ilk gününden
sayılır; doğru olması için `gunluk_satir` verinin **başından** (2 Ocak 2023) okunmuş tablolarla çağrılmalıdır.

`Turlar`, bir toplama yönteminin **Lumoda yerleşimindeki** turlarını verir (mağaza ve online). Kolun kendi turları
değildir: araba dolduran satırlar gözlerin sırasına bağlıdır, çift sıklığı bütün kollarda aynı kalsın diye tek tablodur.
Bir günün turları yalnız o gün toplanan emirlere bağlıdır (iki yöntem de işi ertesi güne bırakmaz): `arasi`, istenen
günlerden sonrasını taşımaz.

**Devamlı ürün**, yayımlanan v4 ürün tablosunda sezon kodu `DEVAMLI` olandır (Basic ve NOS çizgileri): lansmanı
verinin başından öncedir, çıkış tarihi yoktur, her dönemde yerleşimdedir. Öbür ürünler bir sezonun lansman
dalgasındandır. Çıkış tarihi ürünün son satış günüdür, o gün de satırı olabilir. Lansman ve çıkış takvimi önceden
bilinir, gelecek bilgisi sayılmaz.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI

from toplama_opt.ayar import Ayar
from toplama_opt.gelis import gelis_gruplari
from toplama_opt.girdi import is_gunu, kol_girdisi
from toplama_opt.kollar import k0_lumoda
from toplama_opt.oncelik import KURALLAR
from toplama_opt.plan import bas_isareti

from .dizilis import BIR_GUN, _gun_no, _ornek, _yer
from .sabitler import D_AYAR

URUN_YOLU = CIKTI_DIZINI.parent / "v4" / "parquet" / "urun.parquet"
URUN_SUTUNLARI = ["urun_id", "alt_kategori", "cinsiyet", "beden", "lansman", "cikis", "devamli"]
DEVAMLI = "DEVAMLI"
TUR_BLOK_GUN = 30  # turların planı bu kadar günlük bloklarla kurulur (bellek); günler bağımsızdır, sonuç bloğa bakmaz


@dataclass(frozen=True, eq=False)
class Gunluk:
    """`satir[i, k]` ve `hacim[i, k]`: `urun[i]`'nin `gunler[k]`'daki toplama satırı ve hacmi (dm³). Günler
    bitişiktir. `ilk[i]`: ilk satırın gün numarası, satırı yoksa −1."""
    urun: pd.Index
    gunler: pd.DatetimeIndex
    satir: np.ndarray
    hacim: np.ndarray
    ilk: np.ndarray | None = None

    def __post_init__(self):
        if self.ilk is None:
            var = self.satir > 0
            object.__setattr__(self, "ilk", np.where(var.any(axis=1), var.argmax(axis=1), -1))

    def once(self, gun) -> Gunluk:
        """Yalnız `gun`'den önceki günler (`gun` dahil değil); dizinin görünümüdür, kopya değildir."""
        k = int(self.gunler.searchsorted(pd.Timestamp(gun)))
        return Gunluk(self.urun, self.gunler[:k], self.satir[:, :k], self.hacim[:, :k], np.where(self.ilk < k, self.ilk, -1))

    def yer(self, urunler) -> np.ndarray:
        """Ürünlerin satır numaraları; tabloda olmayan `ValueError`."""
        i = self.urun.get_indexer(urunler)
        if (i < 0).any():
            raise ValueError(f"bilinmeyen ürün: {_ornek(np.asarray(urunler, dtype=object)[i < 0])}")
        return i

    @property
    def satir_ilk_gun(self) -> pd.Series:
        """Ürün -> ilk satırının günü; satırı görülmemiş ürün yoktur (`tasima.malli`)."""
        var = self.ilk >= 0
        return pd.Series(self.gunler[self.ilk[var]], index=self.urun[var])

    def gunluk_hacim(self) -> pd.DataFrame:
        """Satırı olan ürün-günler: `urun_id, tarih, hacim_dm3` (`yan.dolum`)."""
        i, k = np.nonzero(self.satir)
        return pd.DataFrame({"urun_id": self.urun.to_numpy(object)[i], "tarih": self.gunler[k], "hacim_dm3": self.hacim[i, k]})


def gunluk_satir(veri) -> Gunluk:
    """`veri`'nin bütün satırları; günler ilk emrin gününden son toplama gününe (son gece ertesi güne düşebilir)."""
    tb = veri.tablolar
    e, st, fizik = tb["toplama_emri"], tb["toplama_satiri"], tb["urun_fizik"]
    urun = pd.Index(fizik.urun_id.to_numpy(object))
    ei, ui = _yer(e.emir_id, st.emir_id), _yer(urun, st.urun_id)
    if (ei < 0).any() or (ui < 0).any():
        raise ValueError(f"tablolarda olmayan emir ya da ürün: {_ornek(st.emir_id[ei < 0])} {_ornek(st.urun_id[ui < 0])}")
    gun = _gun_no(is_gunu(e, tb["vardiya"]))
    bas = gun.min()
    gunler = pd.date_range(np.datetime64(int(bas), "D"), np.datetime64(int(gun.max()), "D"))
    yer, boy = ui * len(gunler) + (gun - bas)[ei], len(urun) * len(gunler)
    hacim = st.adet.to_numpy() * fizik.hacim_dm3.to_numpy(float)[ui]
    sekil = len(urun), len(gunler)
    return Gunluk(urun, gunler, np.bincount(yer, minlength=boy).reshape(sekil).astype(np.int32),
                  np.bincount(yer, weights=hacim, minlength=boy).reshape(sekil))


@dataclass(frozen=True, eq=False)
class Turlar:
    """Turların satırları, gün sırasında: `gunler[k]`'nınkiler `[kes[k], kes[k + 1])`. `tur` tablo boyunca artan tur
    numarası, `urun_no` ürünün `Gunluk.urun`'daki yeri. Aynı ürün bir turda birden çok satırda olabilir."""
    gunler: pd.DatetimeIndex
    kes: np.ndarray
    tur: np.ndarray
    urun_no: np.ndarray

    def arasi(self, bas, son) -> Turlar:
        """`[bas, son]` günlerinin turları; dizilerin görünümüdür. Tablonun kapsamadığı gün `ValueError`."""
        bas, son = map(pd.Timestamp, (bas, son))
        if son < bas or bas < self.gunler[0] or son > self.gunler[-1]:
            raise ValueError(f"tur tablosu {self.gunler[0].date()} … {self.gunler[-1].date()}, istenen {bas.date()} … {son.date()}")
        a, b = self.gunler.searchsorted([bas, son + BIR_GUN])
        p, q = self.kes[a], self.kes[b]
        return Turlar(self.gunler[a:b], self.kes[a:b + 1] - p, self.tur[p:q], self.urun_no[p:q])


def _plan(yontem: str, g) -> pd.DataFrame:
    """Yöntemin planı: `parca.yontem_kolu`'nunkiyle aynı. O modül ve `toplama_opt.birlesim` motoru yükler, sızıntı kilidi
    içe aktarmaya izin vermez; D burada aynı parçalardan kurulur (`tests/test_birlikte.py` eşler)."""
    if yontem == "T":
        return k0_lumoda(g, Ayar())
    if yontem == "D":
        return KURALLAR["yalin_kesim"].planla(g, D_AYAR, gelis_gruplari)
    raise ValueError(f"bilinmeyen toplama yöntemi: {yontem!r}")


def turlar(yontem: str, p, veri) -> Turlar:
    """`p` = (ilk gün, son gün) toplama günlerinde `yontem`'in yayımlanan yerleşimle kurduğu turlar. `veri`'nin tabloları
    bu günlerin bütün emirlerini taşımalıdır; emri olmayan blok `ValueError`."""
    tb = veri.tablolar
    e, st, gunler = tb["toplama_emri"], tb["toplama_satiri"], pd.date_range(*p)
    gun = is_gunu(e, tb["vardiya"]).to_numpy()
    satir_gun = gun[_yer(e.emir_id, st.emir_id)]
    sayi, tur, urun, onceki = np.zeros(len(gunler), np.int64), [], [], 0
    tip = np.min_scalar_type(-len(tb["urun_fizik"]))
    for a in range(0, len(gunler), TUR_BLOK_GUN):
        blok = gunler[a:a + TUR_BLOK_GUN]
        ic, satir_ic = ((x >= blok[0].to_datetime64()) & (x <= blok[-1].to_datetime64()) for x in (gun, satir_gun))
        s = st[satir_ic]
        if isinstance(s.emir_id.dtype, pd.CategoricalDtype):  # bütün pencerenin kimlikleri her blokta aranmasın
            s = s.assign(emir_id=s.emir_id.cat.remove_unused_categories())
        plan = _plan(yontem, kol_girdisi(SimpleNamespace(tablolar={**tb, "toplama_emri": e[ic], "toplama_satiri": s}), blok[0], blok[-1]))
        no = np.cumsum(bas_isareti(plan.tarih.to_numpy(), plan.tur_no.to_numpy())) + onceki - 1
        onceki = int(no[-1]) + 1
        sayi += np.bincount(gunler.get_indexer(plan.tarih), minlength=len(gunler))
        tur.append(no.astype(np.int32))
        urun.append(_yer(tb["urun_fizik"].urun_id, plan.urun_id).astype(tip))
    return Turlar(gunler, np.append(0, np.cumsum(sayi)), np.concatenate(tur), np.concatenate(urun))


def urun_oku(yol: Path = URUN_YOLU) -> pd.DataFrame:
    """Yayımlanan v4 ürün tablosundan `urunler`'in okuduğu sütunlar."""
    return pd.read_parquet(yol, columns=["urun_id", "alt_kategori", "cinsiyet", "beden", "sezon_kodu", "lansman_tarihi", "cikis_tarihi"])


def urunler(veri) -> pd.DataFrame:
    """`veri.tablolar["urun"]`'dan (`urun_oku`) `URUN_SUTUNLARI`. Devamlı ürünün `cikis`'ı boştur (`NaT`)."""
    u = veri.tablolar["urun"]
    return u.assign(devamli=u.sezon_kodu == DEVAMLI).rename(
        columns={"lansman_tarihi": "lansman", "cikis_tarihi": "cikis"})[URUN_SUTUNLARI].reset_index(drop=True)

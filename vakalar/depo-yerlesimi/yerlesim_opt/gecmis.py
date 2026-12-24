"""Kolların talep için gördüğü her şey: ürün × gün toplama satırı ve hacmi, ürün tablosu.

`Gunluk`, mağaza ve online satırları birlikte, emrin **doğal toplama gününe** (`toplama_opt.girdi.is_gunu`) yazar;
toplama yönteminden bağımsızdır. Kol yalnız `once(gun)`'ü alır: karar gününden önceki günler. Tek istisna, dönemin
gerçek satırlarını bilerek okuyan karşılaştırma koludur. Ürün listesi `urun_fizik`'indir, satırlardan kurulmaz: hangi
ürünün ileride satılacağı listeden okunamaz.

`satir_ilk_gun` ve `gunluk_hacim`, `tasima` ile `yan`'ın beklediği biçimdedir. İlk gün, okunan tabloların ilk gününden
sayılır; doğru olması için `gunluk_satir` verinin **başından** (2 Ocak 2023) okunmuş tablolarla çağrılmalıdır.

**Devamlı ürün**, yayımlanan v4 ürün tablosunda sezon kodu `DEVAMLI` olandır (Basic ve NOS çizgileri): lansmanı
verinin başından öncedir, çıkış tarihi yoktur, her dönemde yerleşimdedir. Öbür ürünler bir sezonun lansman
dalgasındandır. Çıkış tarihi ürünün son satış günüdür, o gün de satırı olabilir. Lansman ve çıkış takvimi önceden
bilinir, gelecek bilgisi sayılmaz.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI

from toplama_opt.girdi import is_gunu

from .dizilis import _gun_no, _ornek, _yer

URUN_YOLU = CIKTI_DIZINI.parent / "v4" / "parquet" / "urun.parquet"
URUN_SUTUNLARI = ["urun_id", "alt_kategori", "cinsiyet", "beden", "lansman", "cikis", "devamli"]
DEVAMLI = "DEVAMLI"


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


def urun_oku(yol: Path = URUN_YOLU) -> pd.DataFrame:
    """Yayımlanan v4 ürün tablosundan `urunler`'in okuduğu sütunlar."""
    return pd.read_parquet(yol, columns=["urun_id", "alt_kategori", "cinsiyet", "beden", "sezon_kodu", "lansman_tarihi", "cikis_tarihi"])


def urunler(veri) -> pd.DataFrame:
    """`veri.tablolar["urun"]`'dan (`urun_oku`) `URUN_SUTUNLARI`. Devamlı ürünün `cikis`'ı boştur (`NaT`)."""
    u = veri.tablolar["urun"]
    return u.assign(devamli=u.sezon_kodu == DEVAMLI).rename(
        columns={"lansman_tarihi": "lansman", "cikis_tarihi": "cikis"})[URUN_SUTUNLARI].reset_index(drop=True)

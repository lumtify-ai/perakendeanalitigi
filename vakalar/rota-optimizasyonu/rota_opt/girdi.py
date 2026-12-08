"""Ölçülen günler ve kolların gördüğü girdi.

Kapsam yalnız pazartesi teslimatlarıdır. `pazartesiler` en az bir teslimatı olan pazartesileri
verir; `gun_bol` onları kalibrasyon (2023) ve manşet (2024–2025) günlerine böler.

`KolGirdisi` kolların okuyabildiği her şeydir (spec §4.3): rota ölçüm çekirdeğinin sekiz tablosu
ve Lumoda'nın planı (`lumoda_rota`). `teslimat` ve `lumoda_rota` yalnız `gunler`'in satırlarıdır;
öbür tablolar bütündür. Tablolar kopyadır: bir kol girdisini değiştirse de ölçümün okuduğu
yayımlanan tablolar değişmez.

`veri` ördek tipidir (`veri.tablolar` sözlüğü olan her şey); ölçüm motoru içe aktarılmaz.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, fields

import pandas as pd

from . import sabitler as s


def _gun_dizini(gunler) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(sorted(set(pd.DatetimeIndex(gunler).normalize())), name="tarih")


def pazartesiler(veri) -> pd.DatetimeIndex:
    """En az bir teslimatı olan pazartesiler, sıralı."""
    tarih = pd.to_datetime(veri.tablolar["teslimat"].tarih).dt.normalize()
    return _gun_dizini(tarih[tarih.dt.dayofweek == s.PAZARTESI])


def gun_bol(gunler) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """(kalibrasyon, manşet). Pazartesi dışı gün ya da kapsam dışı yıl `ValueError`."""
    g = _gun_dizini(gunler)
    disi = g[g.dayofweek != s.PAZARTESI]
    if len(disi):
        raise ValueError(f"pazartesi olmayan gün: {[str(d.date()) for d in disi[:5]]}")
    yillar = (s.KAL_YILI, *s.MANSET_YILLARI)
    kapsam_disi = g[~g.year.isin(yillar)]
    if len(kapsam_disi):
        raise ValueError(f"kapsam dışı yıl (izinli {yillar}): {[str(d.date()) for d in kapsam_disi[:5]]}")
    return g[g.year == s.KAL_YILI], g[g.year.isin(s.MANSET_YILLARI)]


@dataclass(frozen=True, eq=False)
class KolGirdisi:
    gunler: pd.DatetimeIndex
    teslimat: pd.DataFrame
    mesafe: pd.DataFrame
    arac_tipi: pd.DataFrame
    filo: pd.DataFrame
    magaza_teslim: pd.DataFrame
    surucu_kurali: pd.DataFrame
    parsiyel_tarife: pd.DataFrame
    dugum: pd.DataFrame
    lumoda_rota: pd.DataFrame

    def tablolar(self) -> dict[str, pd.DataFrame]:
        """Rota ölçüm çekirdeğinin sekiz tablosu (plan çizelgesi ve testler için)."""
        return {ad: getattr(self, ad) for ad in s.ROTA_TABLOLARI}

    def alt(self, teslimat_idleri: Iterable[str]) -> KolGirdisi:
        """Yalnız verilen teslimatların girdisi: `teslimat` ve `lumoda_rota` onların satırları,
        `gunler` onların günleri. Bilinmeyen `teslimat_id` ya da boş küme `ValueError`."""
        ids = set(teslimat_idleri)
        if not ids:
            raise ValueError("boş teslimat kümesi")
        bilinmeyen = ids - set(self.teslimat.teslimat_id)
        if bilinmeyen:
            raise ValueError(f"girdide olmayan teslimat_id: {sorted(bilinmeyen)[:5]}")
        t = self.teslimat[self.teslimat.teslimat_id.isin(ids)].reset_index(drop=True)
        lr = self.lumoda_rota[self.lumoda_rota.teslimat_id.isin(ids)].reset_index(drop=True)
        diger = {f.name: getattr(self, f.name).copy() for f in fields(self)
                 if f.name not in ("gunler", "teslimat", "lumoda_rota")}
        return KolGirdisi(gunler=_gun_dizini(t.tarih), teslimat=t.copy(), lumoda_rota=lr.copy(), **diger)


def kol_girdisi(veri, gunler) -> KolGirdisi:
    """`gunler`'in kol girdisi. Boş gün listesi ya da teslimatı olmayan gün `ValueError`."""
    g = _gun_dizini(gunler)
    if not len(g):
        raise ValueError("boş gün listesi")
    tb = veri.tablolar
    t = tb["teslimat"]
    tarih = pd.to_datetime(t.tarih).dt.normalize()
    bos = g.difference(pd.DatetimeIndex(tarih.unique()))
    if len(bos):
        raise ValueError(f"teslimatı olmayan gün: {[str(d.date()) for d in bos[:5]]}")
    lr = tb["lumoda_rota"]
    gunun = {
        "teslimat": t[tarih.isin(g)].reset_index(drop=True).copy(),
        "lumoda_rota": lr[pd.to_datetime(lr.tarih).dt.normalize().isin(g)].reset_index(drop=True).copy(),
    }
    butun = {ad: tb[ad].copy() for ad in s.OKUNAN_TABLOLAR if ad not in gunun}
    return KolGirdisi(gunler=g, **gunun, **butun)

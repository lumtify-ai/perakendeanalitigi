"""Kolların gördüğü girdi: istenen günlerin iadeleri, ürünlerinin o günkü gözü ve fiziği.

`Girdi.iade` geliş sırasındadır (`tarih, parti, iade_id`; `parti` kargonun gün içindeki dakikası, `gelis_dk`).
`hacim` (dm³) ve `kg` **adet başınadır**. `goz` ürünün o gün geçerli yerleşimdeki toplama gözü, `x, y` onun yeri,
`koridor` toplama koridorunun numarasıdır (1'den).

`veri` ördek tipidir (`veri.tablolar` sözlüğü olan her şey); ölçüm motoru içe aktarılmaz. Yalnız yayımlanan
`iade_gelis`, `urun_fizik`, `koli_tipi`, `depo_lokasyon` ve `yerlesim` okunur.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from perakende_veri.lojistik.depo import lokasyon_ata

SUTUNLAR = ["iade_id", "tarih", "parti", "urun_id", "adet", "hacim", "kg", "goz", "x", "y", "koridor"]


@dataclass(frozen=True, eq=False)
class Girdi:
    iade: pd.DataFrame
    koli_tipi: pd.DataFrame
    lokasyon: pd.DataFrame
    yerlesim: pd.DataFrame

    def dolu_koridor(self, gun) -> np.ndarray:
        """O gün yerleşimde ürünü olan toplama koridorları, artan. İadelere değil yerleşime bakar."""
        y, gun = self.yerlesim, pd.Timestamp(gun)
        goz = y.lokasyon_id[(y.gecerli_bas <= gun) & (gun <= y.gecerli_bit)]
        lok = self.lokasyon
        return np.unique(lok.koridor[(lok.bolge == "toplama") & lok.lokasyon_id.isin(goz)].to_numpy())


def _ornek(x) -> str:
    return ", ".join(sorted(set(map(str, x)))[:5])


def hazirla(veri, gunler: pd.DatetimeIndex, yerlesim: pd.DataFrame | None = None) -> Girdi:
    """`gunler`'de gelen iadeler. `yerlesim` verilirse Lumoda'nınkinin (yayımlanan tablo) yerine geçer. O gün toplama gözü
    olmayan ürün `ValueError`."""
    if not isinstance(gunler, pd.DatetimeIndex):  # pencerenin (ilk, son) ikilisi sessizce iki gün sayılırdı
        raise TypeError("gunler, günlerin DatetimeIndex'i olmalı (pd.date_range)")
    t = veri.tablolar
    yerlesim = t["yerlesim"] if yerlesim is None else yerlesim
    lok, gelis = t["depo_lokasyon"].reset_index(drop=True), t["iade_gelis"]
    d = (gelis[gelis.tarih.isin(gunler)].rename(columns={"gelis_dk": "parti"})
         .sort_values(["tarih", "parti", "iade_id"], kind="stable", ignore_index=True))
    if d.empty:
        raise ValueError("istenen günlerde iade yok")

    goz = lokasyon_ata(yerlesim, d.urun_id.to_numpy(object), d.tarih.to_numpy("datetime64[ns]"))
    yok = pd.isna(goz)
    if yok.any():
        raise ValueError(f"yerleşimde o gün gözü olmayan ürün: {_ornek(d.urun_id[yok])}")
    i = pd.Index(lok.lokasyon_id).get_indexer(goz)
    disari = (i < 0) | (lok.bolge.to_numpy()[i] != "toplama")
    if disari.any():
        raise ValueError(f"toplama gözü olmayan yer: {_ornek(goz[disari])}")
    fizik = t["urun_fizik"].set_index("urun_id")
    d = d.assign(hacim=d.urun_id.map(fizik.hacim_dm3).astype(float), kg=d.urun_id.map(fizik.agirlik_kg).astype(float),
                 goz=goz, **{c: lok[c].to_numpy()[i] for c in ("x", "y", "koridor")})
    if d[["hacim", "kg"]].isna().any(axis=None):
        raise ValueError(f"fiziği olmayan ürün: {_ornek(d.urun_id[d.hacim.isna() | d.kg.isna()])}")
    return Girdi(d[SUTUNLAR], t["koli_tipi"], lok, yerlesim)

"""Hakem: üretecin gizli talebi. Yalnız ölçü ve kâhin kolları okur; tahmin modülleri içe aktarmaz."""

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

CIKTI = Path(__file__).resolve().parents[1] / "cikti"


@lru_cache(maxsize=1)
def gercek_talep() -> pd.DataFrame:
    """Option başına tam fiyat döneminde gerçek beklenen talep.

    `gercek`: o günün kampanya fiyatıyla (satışla karşılaştırılan budur); `liste`: hep etiket fiyatından satılsaydı; `plan`: Lumoda'nın planındaki."""
    yer = CIKTI / "gizli_talep_kampanyali.parquet"
    if not yer.exists():
        from perakende_veri.v4.dunya import dunya_kur
        from perakende_veri.v4.kampanya import fiyat_carpani
        w = dunya_kur()
        o = w.optionlar
        ho, hm, eps = w.hucre_option, w.hucre_magaza, np.asarray(w.esneklik_hucre, float)
        lan, ind, sez = (o[k].to_numpy() for k in ("lansman_gun", "indirim_gun", "sezonluk"))
        liste, gercek = np.zeros(len(o)), np.zeros(len(o))
        # Veri sonunda kesilir: AW25 penceresinin son günü (2026-01-01) sayılmaz, hükme girmeyen sezonda ~0,3 puan
        for g in range(max(0, int(lan[sez.astype(bool)].min())), w.gun_sayisi):
            a = (lan <= g) & (g < ind) & sez.astype(bool)
            if not a.any():
                continue
            i = np.flatnonzero(a[ho])
            lam, k = np.asarray(w.lam.gun(g)[i], float), w.kampanya_takvimi(g)[hm[i], ho[i]]
            liste += np.bincount(ho[i], lam, len(o))
            gercek += np.bincount(ho[i], lam * np.where(k > 0, fiyat_carpani(k, eps[i]), 1.0), len(o))
        po = w.plan_ozeti.gunluk.sum(axis=1)
        pk = np.vstack([np.zeros(len(o)), po.cumsum(axis=0)])
        son, i = len(pk) - 1, np.arange(len(o))
        plan = pk[np.clip(ind, 0, son).astype(int), i] - pk[np.clip(lan, 0, son).astype(int), i]
        d = pd.DataFrame({"option_id": o["option_id"], "sezon": o["sezon_kodu"], "alt": o["alt_kategori"], "gercek": gercek, "liste": liste, "plan": plan})
        yer.parent.mkdir(parents=True, exist_ok=True)
        d[sez.astype(bool)].to_parquet(yer, index=False)
    return pd.read_parquet(yer)


def kategori(sezon: str, sutun: str = "gercek") -> pd.Series:
    d = gercek_talep()
    return d[d["sezon"] == sezon].groupby("alt")[sutun].sum()

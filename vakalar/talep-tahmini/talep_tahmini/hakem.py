"""Hakem: üretecin gizli talebi. Yalnız ölçü ve kâhin kolları okur; tahmin modülleri içe aktarmaz."""

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

CIKTI = Path(__file__).resolve().parents[1] / "cikti"


@lru_cache(maxsize=1)
def gercek_talep() -> pd.DataFrame:
    """Option başına tam fiyat döneminde etiket fiyatından gerçek beklenen talep ve Lumoda'nın planındaki talep."""
    yer = CIKTI / "gizli_talep.parquet"
    if not yer.exists():
        from perakende_veri.v4.dunya import dunya_kur
        from perakende_veri.v4.plan import lambda_ozeti
        w = dunya_kur()
        o = w.optionlar
        i = np.arange(len(o))
        def topla(g):
            k = np.vstack([np.zeros(len(o)), g.sum(axis=1).cumsum(axis=0)])
            son = len(k) - 1
            return k[np.clip(o["indirim_gun"], 0, son).astype(int), i] - k[np.clip(o["lansman_gun"], 0, son).astype(int), i]
        d = pd.DataFrame({"option_id": o["option_id"], "sezon": o["sezon_kodu"], "alt": o["alt_kategori"],
                          "gercek": topla(lambda_ozeti(w.lam, w.magazalar, o).gunluk), "plan": topla(w.plan_ozeti.gunluk)})
        yer.parent.mkdir(parents=True, exist_ok=True)
        d[o["sezonluk"].to_numpy(bool)].to_parquet(yer, index=False)
    return pd.read_parquet(yer)


def kategori(sezon: str, sutun: str = "gercek") -> pd.Series:
    d = gercek_talep()
    return d[d["sezon"] == sezon].groupby("alt")[sutun].sum()

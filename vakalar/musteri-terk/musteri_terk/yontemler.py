"""Beş yöntem: karar gününde müşteriye "gitmiş olma" puanı verir (spec §3). Hakemi okumaz."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import pareto
from .veri import OZELLIK

SADE = ("ziyaret", "sessizlik", "satis", "online", "iade_sayisi", "ilk_son", "kidem")
YONTEMLER = ("sessizlik", "ritim", "olasilik", "lojistik", "agac")


def ritim(d: pd.DataFrame, medyan: float) -> np.ndarray:
    """Sessizlik ÷ müşterinin kendi ortalama aralığı; tek ziyaretlide zincirin medyan aralığı. Aralık en az 7 gün."""
    n = d.ziyaret.to_numpy(float)
    aralik = np.where(n > 1, d.ilk_son.to_numpy(float) / np.maximum(n - 1, 1), medyan)
    return d.sessizlik.to_numpy(float) / np.maximum(aralik, 7.0)


def uclu(d: pd.DataFrame):
    return (d.ziyaret.to_numpy(float) - 1, d.ilk_son.to_numpy(float) / pareto.AY, d.ilk.to_numpy(float) / pareto.AY)


def _log(d: pd.DataFrame, sutun) -> pd.DataFrame:
    x = d[list(sutun)].astype(float)
    for s in sutun:
        if s != "online":
            x[s] = np.log1p(x[s].clip(lower=0))
    return x


def puanla(ogr: pd.DataFrame, olc: pd.DataFrame, medyan: float, ufuk: int, tohum: int = 0) -> tuple[pd.DataFrame, dict]:
    """`ogr`'nin sonucuyla öğrenir, `olc`'a puan verir. `olasilik`, `lojistik` ve `agac` olasılıktır, ötekiler sıra."""
    p = pd.DataFrame({"sessizlik": olc.sessizlik.to_numpy(float), "ritim": ritim(olc, medyan)}, index=olc.index)
    par = pareto.ogren(*uclu(ogr), tohum=tohum)
    p["olasilik"], p["sag"] = pareto.gelmeme(par, *uclu(olc), ufuk / pareto.AY)
    lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(_log(ogr, SADE), ogr.gelmedi)
    p["lojistik"] = lr.predict_proba(_log(olc, SADE))[:, 1]
    ag = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.06, random_state=tohum, early_stopping=False)
    ag.fit(_log(ogr, OZELLIK), ogr.gelmedi)
    p["agac"] = ag.predict_proba(_log(olc, OZELLIK))[:, 1]
    return p, {"pareto": np.exp(par).tolist()}

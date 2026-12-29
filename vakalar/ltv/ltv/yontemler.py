"""Yeni gelenleri sıralayan yöntemler (spec §3). Hakemi görmez; her biri öğrenme tablosuna ve ölçüm tablosunun ÖZELLİKLERİNE bakar."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from .sabitler import PAY, TOHUM
from .veri import DAVRANIS, SEPET

HUCRE = ["segment", "indirimli"]


def hucre_degeri(ogr: pd.DataFrame, d: pd.DataFrame, hucre: list[str] = HUCRE) -> np.ndarray:
    """Hücrenin öğrenme dönemindeki ortalama kalan değeri; görülmemiş hücrede genel ortalama."""
    ort = ogr.groupby(hucre, observed=True).kalan.mean().rename("deger").reset_index()
    return d[hucre].merge(ort, how="left", on=hucre).deger.fillna(ogr.kalan.mean()).to_numpy(float)


def _sayisal(ogr: pd.DataFrame, d: pd.DataFrame, sutun: list[str]):
    x, y = ogr[sutun].copy(), d[sutun].copy()
    for k in sutun:
        if not pd.api.types.is_numeric_dtype(x[k]):
            tip = pd.CategoricalDtype(sorted(x[k].astype(str).unique()))
            x[k], y[k] = (v[k].astype(str).astype(tip).cat.codes.astype(float).replace(-1, np.nan) for v in (x, y))
    return x.to_numpy(float), y.to_numpy(float)


def agac(ogr: pd.DataFrame, d: pd.DataFrame, sutun: list[str]) -> np.ndarray:
    x, y = _sayisal(ogr, d, sutun)
    m = HistGradientBoostingRegressor(max_iter=250, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=200, random_state=TOHUM)
    return m.fit(x, ogr.kalan.to_numpy(float)).predict(y)


def puanlar(ogr: pd.DataFrame, d: pd.DataFrame, n: int = 0, agacli: bool = True) -> dict[str, np.ndarray]:
    """Yöntem adı → puan (büyük = önce). n = 0: ilk günün akşamı."""
    r = np.random.default_rng(TOHUM)
    p = {"zar": r.random(len(d))}
    if n == 0:
        p |= {"sepet": d.tutar.to_numpy(), "sepet_katki": d.katki.to_numpy(), "parca": d.parca + d.tutar.to_numpy() * 1e-7, "pahali": d.pahali.round(2) + d.tutar.to_numpy() * 1e-7,
              "premium": (d.segment == "premium") + d.tutar.to_numpy() * 1e-7,        # tek soru; ilk koşudan sonra eklendi (spec §9)
              "tablo": hucre_degeri(ogr, d) + d.tutar.to_numpy() * 1e-7}
        sutun = list(SEPET)
    else:
        o, e = (v.assign(geldi=v.ziyaret_n > 0) for v in (ogr, d))
        p |= {"sepet": d.tutar.to_numpy(), "harcama": d.satis_n.to_numpy(), "tablo": hucre_degeri(ogr, d) + d.tutar.to_numpy() * 1e-7,
              "tablo_geldi": hucre_degeri(o, e, [*HUCRE, "geldi"]) + d.satis_n.to_numpy() * 1e-7}
        sutun = [*SEPET, *DAVRANIS]
    if agacli:
        p["agac"] = agac(ogr, d, sutun)
    return {k: np.asarray(v, float) for k, v in p.items()}


def sec(puan: np.ndarray, hafta: pd.Series, pay: float = PAY) -> np.ndarray:
    """Her haftanın yeni gelenlerinin en yüksek puanlı `pay` kadarı (aşağı yuvarlanır); eşitlikte satır sırası."""
    s = pd.DataFrame({"h": hafta.to_numpy(), "p": -np.asarray(puan, float)}).sort_values(["h", "p"], kind="stable")
    sira = s.groupby("h").cumcount()
    boy = s.groupby("h").p.transform("size")
    return (sira < np.floor(boy * pay)).sort_index().to_numpy()

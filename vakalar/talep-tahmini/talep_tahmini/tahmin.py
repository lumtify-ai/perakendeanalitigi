"""Kollar: bir sezonun kategori başına ilk alımı. Yalnız karar gününden önceki yayımlanan kayıtlar (kâhin kolları dışında).

    alim(kol, bilgi) -> alt kategori başına adet;  carpan = alim ÷ Lumoda'nın ilk alımı
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from talep_tahmini import aylik, talep, veri
from talep_tahmini import sabitler as sb

# x150 ve kahin_x120 ilk akışın sonuçları görüldükten sonra eklendi: eğrinin tepesi nerede, pay büyürken iyi tahmin hâlâ işe yarıyor mu?
DUZ = {"x090": 0.90, "x110": 1.10, "x120": 1.20, "x130": 1.30, "x150": 1.50}
YONTEMLER = ("gecen_satis", "gecen_buyume", "temiz", "agac", "sapma", "sapma_kategori")
KAHINLER = ("kahin_toplam", "kahin", "kahin_x120")
KOLLAR = ("lumoda", *YONTEMLER, *DUZ, *KAHINLER)


@dataclass
class Bilgi:
    """Karar gününde masada olanlar."""
    sezon: str
    T: str
    gecmis: pd.DataFrame      # kapanmış sezonların option'ları: satis, iade, talep, ilk
    ilk: pd.Series            # Lumoda'nın bu sezon için önerdiği ilk alım, alt kategori başına
    optionlar: pd.DataFrame   # geçmiş + bu sezonun option özellikleri
    buyume: float
    olculdu: bool


def geri_kurulan(con, T: str) -> pd.DataFrame:
    """Karar gününden önce kapanan sezonların option başına satışı, iadesi, geri kurulan talebi ve Lumoda'nın ilk alımı."""
    sez = veri.kapanan_sezonlar(con, T)
    m = veri.magazalar(con, T).set_index("magaza")
    ac, ka = m["acilis"], m["kapanis"].fillna(pd.Timestamp("2100-01-01"))
    r = talep.geri_kur(veri.pencere_hucreleri(con, sez, T),
                       lambda mg, h: (h >= ac.reindex(mg).to_numpy()) & (h < ka.reindex(mg).to_numpy()))
    return r.merge(veri.ilk_alim(con, sez)[["option_id", "ilk"]], on="option_id")


def ogren(con, sezon: str, T: str | None = None) -> Bilgi:
    T = T or sb.KARAR[sezon]
    g = geri_kurulan(con, T)
    b = aylik.Butce(con, sezon, T)
    return Bilgi(sezon, T, g, veri.ilk_alim(con, [sezon]).groupby("alt")["ilk"].sum(),
                 veri.option_bilgisi(con, [*g["sezon"].unique(), sezon]), b.buyume, b.olculdu)


def _sapma(g: pd.DataFrame) -> float:
    """Kapanmış sezonlarda: geri kurulan talep ÷ planın ima ettiği talep (ilk alım ÷ 0,93)."""
    return float(g["talep"].sum() / (g["ilk"].sum() / sb.ALIM_ORANI))


def _agac(b: Bilgi) -> pd.Series:
    """Option başına log talep, option özelliklerinden; geçmiş sezonlar büyümeyle bugüne taşınır."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    o = b.optionlar.copy()
    o["yaz"] = o["sezon"].str.startswith("SS").astype(int)
    kat = ["alt", "line", "segment", "renk", "kumas", "kalip", "desen", "cinsiyet"]
    for k in kat:
        o[k] = o[k].astype("category").cat.codes
    X = [*kat, "dalga", "yaz", "fiyat", "pencere"]
    e = o.merge(b.gecmis[["option_id", "talep"]], on="option_id")
    yil = int(b.sezon[2:]) - e["sezon"].str[2:].astype(int)
    y = np.log(np.maximum(e["talep"], 1.0) * b.buyume ** yil)
    mod = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=8, min_samples_leaf=10, l2_regularization=1.0,
                                        categorical_features=[X.index(k) for k in kat], random_state=0)
    mod.fit(e[X].to_numpy(float), y)
    yayma = np.exp(y).sum() / np.exp(mod.predict(e[X].to_numpy(float))).sum()      # log'dan adede dönerken toplam korunur
    h = b.optionlar[b.optionlar["sezon"] == b.sezon]
    t = np.exp(mod.predict(o.loc[h.index, X].to_numpy(float))) * yayma
    return pd.Series(t, index=h["alt"].to_numpy()).groupby(level=0).sum()


def tahmin(kol: str, b: Bilgi) -> pd.Series:
    """Kategori başına beklenen talep (`gecen_*` kollarında satışın kendisi)."""
    onceki = b.gecmis[b.gecmis["sezon"] == sb.ONCEKI[b.sezon]].groupby("alt")[["satis", "iade", "talep", "ilk"]].sum()
    plan = b.ilk / sb.ALIM_ORANI
    if kol == "lumoda":
        t = plan
    elif kol in ("gecen_satis", "gecen_buyume"):
        t = (onceki["satis"] - onceki["iade"]) * (b.buyume if kol == "gecen_buyume" else 1.0)
    elif kol == "temiz":
        t = onceki["talep"] * b.buyume
    elif kol == "agac":
        t = _agac(b)
    elif kol == "sapma":
        t = plan * _sapma(b.gecmis)
    elif kol == "sapma_kategori":
        t = plan * b.gecmis.groupby("alt")[["talep", "ilk"]].apply(_sapma)
    elif kol in DUZ:
        t = plan * DUZ[kol]
    else:
        raise ValueError(kol)
    return t.reindex(b.ilk.index).astype(float)


def alim(kol: str, b: Bilgi, gercek: pd.Series | None = None) -> pd.Series:
    """Kategori başına ilk alım. `gercek`: hakemin gizli talebi, yalnız kâhin kollarında."""
    if kol in ("kahin", "kahin_x120"):
        return sb.ALIM_ORANI * (1.2 if kol == "kahin_x120" else 1.0) * gercek.reindex(b.ilk.index)
    if kol == "kahin_toplam":
        return b.ilk * (sb.ALIM_ORANI * gercek.sum() / b.ilk.sum())
    t = tahmin(kol, b)
    return t if kol.startswith("gecen_") else sb.ALIM_ORANI * t

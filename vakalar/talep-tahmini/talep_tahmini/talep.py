"""Satıştan talebi geri kurma.

    satış = ürünün o haftaki hızı × mağazanın gücü × bedenin payı × rafta olduğu gün

Üç çarpan sırayla uydurulur (çarpımsal modelin en çok olabilirlik adımları). Talep, hız × ürünün taşındığı bütün mağaza ve bedenler o
hafta rafta olsaydı. Mal taşındığı yerlerin %10'undan azında kaldıysa hız okunmaz; ürünün düzeyi × sezonun ortak eğrisi kullanılır.
"""

import numpy as np
import pandas as pd

from talep_tahmini import sabitler as sb


def _kod(*s):
    k = pd.MultiIndex.from_arrays(s) if len(s) > 1 else pd.Index(s[0])
    return pd.factorize(k)


def _oran(a, b):
    return np.divide(a, b, out=np.zeros(np.shape(a), float), where=b > 0)


def carpanlar(d: pd.DataFrame, tur: int = sb.TUR) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(hafta kodu, hafta hızı, satırın ağırlığı = mağaza gücü × beden payı, rafta hafta kesri)."""
    ow, owi = _kod(d["option_id"], d["yas"])
    mk, mki = _kod(d["magaza"], d["ust"])
    bk, bki = _kod(d["sezon"], d["alt"], d["beden"])
    s = d["satis"].to_numpy(float)
    e = np.maximum(d["gun"].to_numpy(float), s > 0) / 7      # satış varsa en az bir gün raftaydı
    fm, fb = np.ones(len(mki)), np.ones(len(bki))
    for _ in range(tur):
        r = _oran(np.bincount(ow, s), np.bincount(ow, e * fm[mk] * fb[bk]))
        fm = _oran(np.bincount(mk, s, len(mki)), np.bincount(mk, r[ow] * e * fb[bk], len(mki)))
        fb = _oran(np.bincount(bk, s, len(bki)), np.bincount(bk, r[ow] * e * fm[mk], len(bki)))
    f = fm[mk] * fb[bk]
    return ow, _oran(np.bincount(ow, s), np.bincount(ow, e * f)), f, e


def geri_kur(d: pd.DataFrame, acik=None) -> pd.DataFrame:
    """Option başına `satis`, `iade`, `talep` (hepsi tam fiyat döneminde adet). `acik(magaza, hafta) -> bool dizi`: kapalı haftada talep yazılmaz."""
    d = d[(d["gun"] > 0) | (d["satis"] > 0)].reset_index(drop=True)
    ow, hiz, f, e = carpanlar(d)
    d = d.assign(f=f, e=e, h=hiz[ow])
    meta = d.groupby("option_id").agg(sezon=("sezon", "first"), alt=("alt", "first"), lansman=("lansman", "first"), indirim=("indirim", "first"),
                                      satis=("satis", "sum"), iade=("iade", "sum"))
    # Tam raf: ürünün dönemde en az bir kez göründüğü mağaza × beden hücreleri, açık oldukları haftalarda
    huc = d.drop_duplicates(["option_id", "magaza", "beden"]).groupby(["option_id", "magaza"], as_index=False)["f"].sum()
    gun = (pd.to_datetime(meta["indirim"]) - pd.to_datetime(meta["lansman"])).dt.days
    iz = pd.DataFrame({"option_id": np.repeat(meta.index, -(-gun // 7)), "yas": np.concatenate([np.arange(-(-g // 7)) for g in gun])})
    iz["kesir"] = np.minimum(1.0, gun.loc[iz["option_id"]].to_numpy() / 7 - iz["yas"])
    if acik is None:
        iz["tam"] = iz["option_id"].map(huc.groupby("option_id")["f"].sum())
    else:
        x = iz.merge(huc, on="option_id")
        hafta = pd.to_datetime(meta["lansman"]).loc[x["option_id"]].to_numpy() + pd.to_timedelta(7 * x["yas"].to_numpy(), unit="D")
        x["f"] = np.where(acik(x["magaza"].to_numpy(), hafta), x["f"], 0.0)
        iz = iz.merge(x.groupby(["option_id", "yas"], as_index=False)["f"].sum().rename(columns={"f": "tam"}), on=["option_id", "yas"])
    iz["tam"] *= iz.pop("kesir")
    h = d.assign(ef=d["e"] * d["f"]).groupby(["option_id", "yas"], as_index=False).agg(s=("satis", "sum"), ef=("ef", "sum"))
    iz = iz.merge(h, on=["option_id", "yas"], how="left").fillna({"s": 0.0, "ef": 0.0})
    iz["sezon"] = iz["option_id"].map(meta["sezon"])
    okunur = iz["ef"] >= sb.EN_AZ_PAY * iz["tam"]
    # Ortak eğri: sezon × yaş; option düzeyi eğriye göre
    o = iz[okunur].copy()
    duz = _oran_s(o.groupby("option_id")["s"].sum(), o.groupby("option_id")["ef"].sum())
    o["b"] = o["ef"] * o["option_id"].map(duz)
    egri = _oran_s(o.groupby(["sezon", "yas"])["s"].sum(), o.groupby(["sezon", "yas"])["b"].sum())
    iz["egri"] = egri.reindex(pd.MultiIndex.from_frame(iz[["sezon", "yas"]])).fillna(1.0).to_numpy()
    o = iz[okunur]
    duz = _oran_s(o.groupby("option_id")["s"].sum(), (o["ef"] * o["egri"]).groupby(o["option_id"]).sum())
    iz["hiz"] = np.where(okunur, _oran(iz["s"].to_numpy(), iz["ef"].to_numpy()), iz["egri"] * iz["option_id"].map(duz).fillna(0.0))
    # Geri kurulan talep haftanın satışından az olamaz
    iz["talep"] = np.maximum(iz["hiz"] * iz["tam"], iz["s"])
    meta["talep"] = iz.groupby("option_id")["talep"].sum()
    meta["raf_payi"] = _oran_s(iz.groupby("option_id")["ef"].sum(), iz.groupby("option_id")["tam"].sum())
    return meta.reset_index()


def _oran_s(a: pd.Series, b: pd.Series) -> pd.Series:
    return (a / b.where(b > 0)).fillna(0.0)

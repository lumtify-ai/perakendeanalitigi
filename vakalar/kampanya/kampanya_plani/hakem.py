"""Hakem: ölçülen esnekliği üretecin gizli esnekliğiyle karşılaştırır. Kararı veren modüller bu dosyayı içe aktarmaz."""

import numpy as np
import pandas as pd


def sira(a, b) -> float:
    """Sıra korelasyonu (Spearman): sıraların Pearson korelasyonu."""
    a, b = pd.Series(np.asarray(a, dtype=float)), pd.Series(np.asarray(b, dtype=float))
    return float(a.rank().corr(b.rank()))


def hata(tahmin, gercek) -> float:
    """Ortalama mutlak göreli hata."""
    return float(np.mean(np.abs(np.asarray(tahmin, dtype=float) / np.asarray(gercek, dtype=float) - 1.0)))


def karsilastir(olcum, gercek: pd.DataFrame, gelir: pd.Series | None = None) -> dict:
    """Ölçüm dört düzeyde gerçeğe karşı: havuz, kategori, mağaza çarpanı, mağaza × kategori hücresi.

    `gercek`: [magaza_id, ust_kategori, eps] (aday mağazaların hepsi). `gelir`: magaza_id → gizli gelir düzeyi (yalnız özet için).
    Gerçek kategori düzeyi, ölçüme giren mağazaların ortalamasıdır; gerçek mağaza çarpanı mağazanın esnekliğinin o düzeye oranıdır.
    """
    g = gercek.pivot(index="magaza_id", columns="ust_kategori", values="eps")
    olculen = [m for m in olcum.carpan.index if m in g.index]
    kat_gercek = g.loc[olculen].mean()
    kategoriler = list(olcum.kategori.index)
    carpan_gercek = (g.loc[olculen] / kat_gercek).mean(axis=1)
    h = olcum.hucre(list(g.index), list(g.columns)).merge(gercek.rename(columns={"eps": "gercek"}), on=["magaza_id", "ust_kategori"], validate="one_to_one")
    h["kategori"] = h["ust_kategori"].map(lambda k: float(olcum.kategori.get(k, olcum.havuz)))
    r = {
        "magaza": {"aday": int(len(g)), "olculen": int(len(olculen)), "kampanya_en_az": int(olcum.kampanya_sayisi[olculen].min()),   # yalnız aday mağazalar: kapanmış mağaza sayılmaz
                   "kampanya_ortanca": float(olcum.kampanya_sayisi[olculen].median()), "kampanya_en_cok": int(olcum.kampanya_sayisi[olculen].max())},
        "havuz": {"olculen": float(olcum.havuz), "gercek": float(g.loc[olculen, kategoriler].to_numpy().mean())},
        "kategori": {k: {"olculen": float(olcum.kategori[k]), "gercek": float(kat_gercek[k])} for k in kategoriler},
        "olculmeyen_kategori": {k: {"olculen": float(olcum.havuz), "gercek": float(kat_gercek[k])} for k in g.columns if k not in kategoriler},
        "carpan": {
            "ham": {"sira": sira(olcum.ham_carpan[olculen], carpan_gercek), "hata": hata(olcum.ham_carpan[olculen], carpan_gercek),
                    "en_kucuk": float(olcum.ham_carpan[olculen].min()), "en_buyuk": float(olcum.ham_carpan[olculen].max())},
            "cekilmis": {"sira": sira(olcum.carpan[olculen], carpan_gercek), "hata": hata(olcum.carpan[olculen], carpan_gercek),
                         "en_kucuk": float(olcum.carpan[olculen].min()), "en_buyuk": float(olcum.carpan[olculen].max())},
            "gercek": {"en_kucuk": float(carpan_gercek.min()), "en_buyuk": float(carpan_gercek.max())},
        },
        "hucre": {
            "sayi": int(len(h)),
            "tek_sayi": {"hata": hata(np.full(len(h), olcum.havuz), h["gercek"])},
            "kategori": {"hata": hata(h["kategori"], h["gercek"]), "sira": sira(h["kategori"], h["gercek"])},
            "magaza": {"hata": hata(h["eps"], h["gercek"]), "sira": sira(h["eps"], h["gercek"]),
                       "yuzde10_icinde": float((np.abs(h["eps"] / h["gercek"] - 1.0) <= 0.10).mean()),
                       "en_buyuk_hata": float(np.abs(h["eps"] / h["gercek"] - 1.0).max())},
        },
    }
    r["havuz"]["hata"] = r["havuz"]["olculen"] / r["havuz"]["gercek"] - 1.0
    for d in (*r["kategori"].values(), *r["olculmeyen_kategori"].values()):
        d["hata"] = d["olculen"] / d["gercek"] - 1.0
    r["kategori_hata"] = float(np.mean([abs(d["hata"]) for d in r["kategori"].values()]))
    if gelir is not None:
        gl = gelir.reindex(olculen)
        r["gelir"] = {str(k): {"magaza": int((gl == k).sum()), "ham": float(olcum.ham_carpan[olculen][gl == k].mean()),
                               "cekilmis": float(olcum.carpan[olculen][gl == k].mean()), "gercek": float(carpan_gercek[gl == k].mean())}
                      for k in sorted(gl.dropna().unique())}
    return r

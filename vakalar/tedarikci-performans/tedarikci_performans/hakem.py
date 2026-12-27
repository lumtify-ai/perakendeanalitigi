"""Hakem: üretecin gizli tedarikçi profili. Yalnız ölçü ve kâhin kolları okur; karne ve seçim modülleri içe aktarmaz."""

import numpy as np
from perakende_veri.v4 import sabitler as v4s

from tedarikci_performans import sabitler as sb
from tedarikci_performans.karne import uzman
from tedarikci_performans.simulasyon import sapma


def gercek(w, opt) -> dict:
    """Kâhin kollarının bildiği: çarpan [n, S], hatalı oranı [n, S], lansmanı aşan beklenen gün [S]."""
    g, ted = w.gizli_tedarikci, w.tedarikciler
    u = uzman(ted, opt["alt_kategori"])
    S = len(ted)
    olasilik = np.tile((np.arange(4000) + 0.5) / 4000, (S, 1))
    asim = np.maximum(sapma(g, np.arange(S), olasilik) - sb.TESLIM_PAYI, 0).mean(axis=1)
    return {"carpan": g["maliyet_carpani"].to_numpy()[None, :] * np.where(u, v4s.UZMANLIK_MALIYET_CARPANI, 1.0),
            "hatali": g["hatali_orani"].to_numpy()[None, :] * np.where(u, v4s.UZMANLIK_HATALI_CARPANI, 1.0), "asim": asim}

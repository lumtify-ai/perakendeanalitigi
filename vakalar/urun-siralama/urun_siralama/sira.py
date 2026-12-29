"""Sıranın etkisi: aynı ürün aynı gün iki listede farklı sıralarda durur; fark ürünün değil sıranındır."""

from __future__ import annotations

import numpy as np
import pandas as pd

UZUN = 48


def ham_egri(k: pd.DataFrame) -> np.ndarray:
    """Sıra başına tıklama ÷ gösterim, 1. sıra = 1 (ürün farkı da içinde)."""
    g = k.groupby("sira")[["tiklama", "gosterim"]].sum().reindex(range(1, UZUN + 1))
    e = (g.tiklama / g.gosterim).to_numpy()
    return e / e[0]


def egri(k: pd.DataFrame, tur: int = 200) -> np.ndarray:
    """tıklama = gösterim × ürünün o günkü ilgisi × sıranın payı; ikisi sırayla uydurulur."""
    k = k[k.listede]
    urun = pd.factorize(k.gun.to_numpy() * 100_000 + pd.factorize(k.option_id)[0])[0]
    s = k.sira.to_numpy() - 1
    t, g = k.tiklama.to_numpy(float), k.gosterim.to_numpy(float)
    b = np.ones(UZUN)
    for _ in range(tur):
        ilgi = np.bincount(urun, t) / np.maximum(np.bincount(urun, g * b[s]), 1e-12)
        b = np.bincount(s, t, UZUN) / np.maximum(np.bincount(s, g * ilgi[urun], UZUN), 1e-12)
        b = b / b[0]
    return b

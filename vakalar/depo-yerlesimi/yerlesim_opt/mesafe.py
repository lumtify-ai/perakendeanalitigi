"""Depoda yürüyüş mesafesi (metre): sevk alanından göze gidip dönme ve iki göz arası.

Ölçüler katmanın yayımlanan sabitleridir (`lojistik.sabitler`), metrik motorunkiyle aynıdır (`tests/test_mesafe.py`
eşler). Koridorlar y yönünde uzar, iki uçta (y = 0 ve y = koridor boyu) ara geçit vardır. Aynı koridorda yürüyüş |Δy|'dir;
başka koridora ön ya da arka geçitten, hangisi kısaysa ondan geçilir. Sevk alanı ön geçidin önündedir.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import DEPO_KORIDOR_BOYU_M, DEPO_NOKTALARI

AYNI_KORIDOR_M = 1e-9  # x farkı bunun altındaysa aynı koridor


def goz_arasi_m(x1, y1, x2, y2) -> np.ndarray:
    """(x1, y1) gözünden (x2, y2) gözüne tek yön yürüyüş; diziler birbirine yayınlanır."""
    x1, y1, x2, y2 = map(np.asarray, (x1, y1, x2, y2))
    dx, y = np.abs(x1 - x2), y1 + y2
    return np.where(dx < AYNI_KORIDOR_M, np.abs(y1 - y2), dx + np.minimum(y, 2 * DEPO_KORIDOR_BOYU_M - y))


def gidis_donus_m(lokasyon: pd.DataFrame) -> np.ndarray:
    """P-SEVK'ten her göze gidip dönme, `lokasyon`'un satır sırasında."""
    sx, sy = DEPO_NOKTALARI["P-SEVK"]
    y = lokasyon.y.to_numpy()
    kol = np.minimum(*(np.abs(y - gecit) + abs(sy - gecit) for gecit in (0.0, DEPO_KORIDOR_BOYU_M)))
    return 2 * (np.abs(lokasyon.x.to_numpy() - sx) + kol)

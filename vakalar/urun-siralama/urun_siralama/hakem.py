"""Hakem: gizli ilgiyi bilen kusursuz sıra (tavan). Yöntemler bu modülü görmez."""

from __future__ import annotations

import numpy as np

from .motor import Dunya
from .yontemler import Yontem


class Kahin(Yontem):
    ad = "kahin"

    def __init__(self, dn: Dunya, dolu: np.ndarray | None = None):
        self.dn, self.dolu = dn, dolu
        if dolu is not None:
            self.ad = "kahin_bedenli"

    def puan(self, d, g, k):
        ilgi = self.dn.lumoda(d).ilgi
        return ilgi if self.dolu is None else ilgi * self.dolu[d]

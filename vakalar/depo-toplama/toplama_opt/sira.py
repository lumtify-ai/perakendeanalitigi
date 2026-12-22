"""K1 Sıra: turlar Lumoda'nınki, tur içinde gözler en kısa yürüyüşle gezilir.

Hangi satırın hangi turda olduğu, kuyruk ve `zincir` değişmez; yalnız `sira` değişir. Tur içi sıra
`yurume.en_kisa`'nındır, bu yüzden hiçbir turun yürüyüşü Lumoda'nınkinden uzun olamaz.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .ayar import Ayar
from .girdi import KolGirdisi
from .plan import lumoda_turlari, plan_kur
from .yurume import en_kisa


def en_kisa_dizilis(g: KolGirdisi, dizilis: np.ndarray, yeni_tur: np.ndarray) -> np.ndarray:
    """Aynı turların, her tur en kısa yürüyüş sırasında olan dizilişi (`yeni_tur` aynen geçerlidir)."""
    tur = np.cumsum(yeni_tur) - 1
    bas = np.flatnonzero(yeni_tur)
    _, sira = en_kisa(tur, g.satir.x.to_numpy()[dizilis], g.satir.y.to_numpy()[dizilis], len(bas))
    sonuc = np.empty_like(dizilis)
    sonuc[bas[tur] + sira - 1] = dizilis
    return sonuc


def k1_sira(g: KolGirdisi, ayar: Ayar | None = None) -> pd.DataFrame:
    """K1: K0'ın turları, en kısa yürüyüş sırasıyla. Ayar kullanılmaz."""
    dizilis, yeni_tur = lumoda_turlari(g)
    return plan_kur(g, en_kisa_dizilis(g, dizilis, yeni_tur), yeni_tur)

"""Ayrıştırma kolu: K5'in dalgaları, takvimi ve kuyruk önceliği; dalganın içi yakınlığa bakmadan bölünür.

Dalgadaki siparişler geliş sırasıyla arabaya konur. Araba `ayar.en_cok` sipariş alınca ya da sıradaki sipariş
sığmayınca kapanır, o sipariş yeni arabayı açar. Yakınlık hiç kullanılmaz: K5 ile bu kolun farkı yakınlığın ve
yerel aramanın, Lumoda ile farkı dolu arabanın, tur içi en kısa yürüyüşün ve kesim takviminin payıdır.

Ayarı seçilmedi (K5'inki), manşet adayı değildir. Modül uzun koşudan sonra yazıldı ve kol anahtarına girmez.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from .ayar import Ayar
from .girdi import KolGirdisi
from .kesim import k4_kesim
from .kollar import FonksiyonKol
from .plan import ARABA_UST
from .yakinlik import Gruplayan, Havuz


def gelis_gruplari(havuzlar: Sequence[Havuz], ayar: Ayar) -> list[np.ndarray]:
    """Havuz başına sipariş -> araba. `emir_no` geliş sırasıdır (`girdi`)."""
    sonuc = []
    for h in havuzlar:
        grup = np.empty(len(h), np.int64)
        araba, sayi, dolu = 0, 0, 0.0
        for i in np.argsort(h.emir_no, kind="stable").tolist():
            v = float(h.hacim[i])
            if sayi and (sayi == ayar.en_cok or dolu + v > ARABA_UST):
                araba, sayi, dolu = araba + 1, 0, 0.0
            grup[i] = araba
            sayi, dolu = sayi + 1, dolu + v
        sonuc.append(grup)
    return sonuc


def _planla(g: KolGirdisi, ayar: Ayar, gruplayan: Gruplayan | None = None) -> pd.DataFrame:
    return k4_kesim(g, ayar, gruplayan or gelis_gruplari)


DOLU_ARABA = FonksiyonKol("dolu_araba", _planla)

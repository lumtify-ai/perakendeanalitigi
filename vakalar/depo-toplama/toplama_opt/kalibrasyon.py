"""Kalibrasyonun seçim kuralı (sonuçtan önce yazıldı, spec §3).

Bir kolun ızgarasında, kalibrasyon penceresinde ve yalnız yol 0'da: geç mağaza ve geç online emir sayıları
ayrı ayrı Lumoda'nınkinin en çok `GEC_PAYI` katı olan ayarlardan saati en az olan. Böyle ayar yoksa iki
oranın büyüğünü en aza indiren ayar (eşitlikte az saatli) seçilir ve "pay tutmadı" diye işaretlenir.

Bu modül yalnız verilen sayılara bakar: ölçümü ve yolu alan hiçbir şeyi içe aktarmaz. Sayıların yalnız
kalibrasyon penceresinden geldiğini `kosucu.blok_kalibre` sağlar (test sınar).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

from .ayar import Ayar
from .sabitler import GEC_PAYI


def _oran(kol: int, lumoda: int) -> float:
    """Lumoda'nın hiç geçi yoksa geçsiz kol 0, geçi olan sonsuzdur."""
    if lumoda:
        return kol / lumoda
    return np.inf if kol else 0.0


def tablo(olcumler: Sequence[tuple[Ayar, Mapping]], lumoda: Mapping) -> pd.DataFrame:
    """Ayar başına bir satır: ayarın alanları, kimliği, saati, iki geç sayısı ve Lumoda'nınkine oranları."""
    return pd.DataFrame([{
        **dataclasses.asdict(a), "kimlik": a.kimlik, "saat": o["toplayici_saat"],
        "gec_magaza": o["kesimi_kacan_magaza"], "gec_online": o["kesimi_kacan_online"],
        "oran_magaza": _oran(o["kesimi_kacan_magaza"], lumoda["kesimi_kacan_magaza"]),
        "oran_online": _oran(o["kesimi_kacan_online"], lumoda["kesimi_kacan_online"])} for a, o in olcumler])


def secim(t: pd.DataFrame) -> tuple[int, bool]:
    """Seçilen ayarın tablodaki konumu ve payın tutup tutmadığı (modül belgesi)."""
    buyuk = np.maximum(t.oran_magaza.to_numpy(), t.oran_online.to_numpy())
    tutan = buyuk <= GEC_PAYI
    aday = tutan if tutan.any() else buyuk == buyuk.min()
    return int(np.argmin(np.where(aday, t.saat.to_numpy(), np.inf))), bool(tutan.any())

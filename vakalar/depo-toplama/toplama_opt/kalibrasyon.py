"""Kalibrasyonun seçim kuralı (manşet sonucundan önce yazıldı, spec §3 ve R18).

Bir kolun ızgarasında, kalibrasyon penceresinde ve yalnız yol 0'da: geç mağaza ve geç online emir sayıları
ayrı ayrı Lumoda'nınkinin en çok `GEC_PAYI` katı olan ayarlardan bedeli en az olan. Böyle ayar yoksa iki
oranın büyüğünü en aza indiren ayar (eşitlikte az bedelli) seçilir ve "pay tutmadı" diye işaretlenir.

**Bedel** saattir; son vardiya bittikten sonra başlayan turların saati `MESAI_KATI` sayılır. Ham saat mesaiyi
normal saat gibi sayar ve binde birlik bir kazanç için işi vardiya sonrasına iterdi. Bedel yalnız geç kuralının
eşit saydığı ayarlar arasında karar verir, gecikmenin önüne geçmez.

Bu modül yalnız verilen sayılara bakar: ölçümü ve yolu alan hiçbir şeyi içe aktarmaz. Sayıların yalnız
kalibrasyon penceresinden geldiğini `kosucu.blok_kalibre` sağlar (test sınar).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

from .ayar import Ayar
from .sabitler import GEC_PAYI, MESAI_KATI


def _oran(kol: int, lumoda: int) -> float:
    """Lumoda'nın hiç geçi yoksa geçsiz kol 0, geçi olan sonsuzdur."""
    if lumoda:
        return kol / lumoda
    return np.inf if kol else 0.0


def tablo(olcumler: Sequence[tuple[Ayar, Mapping]], lumoda: Mapping) -> pd.DataFrame:
    """Ayar başına bir satır: ayarın alanları, kimliği, saati, mesai dışı saati, bedeli, iki geç sayısı ve oranları."""
    return pd.DataFrame([{
        **dataclasses.asdict(a), "kimlik": a.kimlik, "saat": o["toplayici_saat"],
        "mesai_saat": o["mesai_sonrasi_saat"], "bedel": o["toplayici_saat"] + (MESAI_KATI - 1) * o["mesai_sonrasi_saat"],
        "gec_magaza": o["kesimi_kacan_magaza"], "gec_online": o["kesimi_kacan_online"],
        "oran_magaza": _oran(o["kesimi_kacan_magaza"], lumoda["kesimi_kacan_magaza"]),
        "oran_online": _oran(o["kesimi_kacan_online"], lumoda["kesimi_kacan_online"])} for a, o in olcumler])


def secim(t: pd.DataFrame) -> tuple[int, bool]:
    """Seçilen ayarın tablodaki konumu ve payın tutup tutmadığı (modül belgesi)."""
    buyuk = np.maximum(t.oran_magaza.to_numpy(), t.oran_online.to_numpy())
    tutan = buyuk <= GEC_PAYI
    aday = tutan if tutan.any() else buyuk == buyuk.min()
    return int(np.argmin(np.where(aday, t.bedel.to_numpy(), np.inf))), bool(tutan.any())

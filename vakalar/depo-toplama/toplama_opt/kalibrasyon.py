"""Kalibrasyonun seçim kuralı (manşet sonucundan önce yazıldı, spec §3 ve R16).

Bir kolun ızgarasında, kalibrasyon penceresinde ve yalnız yol 0'da:

1. **Mesai süzgeci.** Son vardiya bittikten sonra başlayan turların saati Lumoda'nınkini aşmayan ayarlar aday
   olur. Hiç yoksa bütün ayarlar adaydır ve seçim "mesai Lumoda'yı aşıyor" diye işaretlenir. Saat ölçüsü mesaiyi
   normal saat gibi sayar; süzgeç olmasa az bir kazanç için iş vardiya sonrasına itilirdi.
2. **Pay.** Geç mağaza ve geç online emir sayıları ayrı ayrı Lumoda'nınkinin en çok `GEC_PAYI` katı olan
   adaylardan saati en az olan. Böyle aday yoksa iki oranın büyüğünü en aza indiren aday (eşitlikte az saatli)
   seçilir ve "pay tutmadı" diye işaretlenir.

Bu modül yalnız verilen sayılara bakar: ölçümü ve yolu alan hiçbir şeyi içe aktarmaz. Sayıların yalnız
kalibrasyon penceresinden geldiğini `kosucu.blok_kalibre` sağlar (test sınar).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from typing import NamedTuple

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
    """Ayar başına bir satır: ayarın alanları, kimliği, saati, mesai dışı saati, iki geç sayısı ve oranları."""
    return pd.DataFrame([{
        **dataclasses.asdict(a), "kimlik": a.kimlik, "saat": o["toplayici_saat"],
        "mesai_saat": o["mesai_sonrasi_saat"], "mesai_asiyor": o["mesai_sonrasi_saat"] > lumoda["mesai_sonrasi_saat"],
        "gec_magaza": o["kesimi_kacan_magaza"], "gec_online": o["kesimi_kacan_online"],
        "oran_magaza": _oran(o["kesimi_kacan_magaza"], lumoda["kesimi_kacan_magaza"]),
        "oran_online": _oran(o["kesimi_kacan_online"], lumoda["kesimi_kacan_online"])} for a, o in olcumler])


class Secim(NamedTuple):
    konum: int          # seçilen ayarın tablodaki yeri
    pay_tuttu: bool     # iki geç sayısı da Lumoda'nınkinin en çok GEC_PAYI katı
    mesai_asiyor: bool  # ızgarada mesaisi Lumoda'nınkini aşmayan ayar yoktu


def secim(t: pd.DataFrame) -> Secim:
    """Modül belgesindeki kural."""
    mesaide = ~t.mesai_asiyor.to_numpy(bool)
    aday = mesaide if mesaide.any() else np.ones(len(t), bool)
    buyuk = np.where(aday, np.maximum(t.oran_magaza.to_numpy(), t.oran_online.to_numpy()), np.inf)
    tutan = buyuk <= GEC_PAYI
    aday &= tutan if tutan.any() else buyuk == buyuk[aday].min()
    return Secim(int(np.argmin(np.where(aday, t.saat.to_numpy(), np.inf))), bool(tutan.any()), not mesaide.any())

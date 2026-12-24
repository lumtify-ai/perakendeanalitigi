"""Kalibrasyonun seçim kuralı (spec §3; ilk kalibrasyon koşusundan önce yazıldı).

Bir ızgaranın ayarlarından, iki geç sayısı da Y0'ınkini aşmayanların toplam saati (toplama + taşıma) en az olanı seçilir.
Öyle ayar yoksa iki oranın büyüğü en az olan seçilir ve "koşul tutmadı" diye işaretlenir. İki yolda da eşitlikte ızgarada
önce gelen kazanır.

Bu modül yalnız verilen sayılara bakar: ölçümü, yolu ve pencereyi bilen hiçbir şeyi içe aktarmaz. Sayıların yalnız
kalibrasyon penceresinden geldiğini `kosucu.blok_kalibre` sağlar (`tests/test_kalibrasyon.py` sınar).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

from toplama_opt.kalibrasyon import _oran

from .kollar import YerlesimAyari


def tablo(olcumler: Sequence[tuple[YerlesimAyari, Mapping]], y0: Mapping) -> pd.DataFrame:
    """Ayar başına bir satır: ayarın alanları ve kimliği, `toplama_saat`, `tasima_saat`, `saat` (toplamı), iki geç sayısı,
    Y0'ınkilere oranları ve `gecti`. Ölçümlerin ve `y0`'ın alanları: `toplama_saat, tasima_saat, gec_magaza, gec_online`."""
    t = pd.DataFrame([{**dataclasses.asdict(a), "kimlik": a.kimlik, **o, "saat": o["toplama_saat"] + o["tasima_saat"],
                       "oran_magaza": _oran(o["gec_magaza"], y0["gec_magaza"]),
                       "oran_online": _oran(o["gec_online"], y0["gec_online"])} for a, o in olcumler])
    return t.assign(gecti=(t.gec_magaza <= y0["gec_magaza"]) & (t.gec_online <= y0["gec_online"]))


def secim(t: pd.DataFrame) -> tuple[int, bool]:
    """Seçilen ayarın tablodaki konumu ve koşulun tutup tutmadığı (modül belgesi)."""
    gecti = t.gecti.to_numpy(bool)
    if gecti.any():
        return int(np.argmin(np.where(gecti, t.saat.to_numpy(float), np.inf))), True
    return int(np.argmin(np.maximum(t.oran_magaza.to_numpy(float), t.oran_online.to_numpy(float)))), False


def kenarda(deger, izgara: Sequence) -> bool:
    """Seçilen değer ızgaranın ucunda mı: daha iyisi ızgaranın dışında olabilir. Izgara yine de genişletilmez."""
    return deger in (izgara[0], izgara[-1])

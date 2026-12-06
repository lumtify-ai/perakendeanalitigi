"""Lojistik katmaninin sabitleri (girdi yollari, tohum, pencere, olcek)."""

from pathlib import Path
from typing import Literal

import pandas as pd

from perakende_veri.v4 import sabitler as a_sabitler

LOJ_TOHUM = 2027  # v4 2026, CRM 4242 ile karismaz
YOLLAR = (0, 1, 2, 3, 4)  # yol 0 yayimlanan dunyadir
PENCERE = (pd.Timestamp("2023-01-02"), pd.Timestamp("2025-12-29"))  # iki uc dahil
KUCUK_SEHIRLER = ("İstanbul", "Ankara", "Erzurum")

CIKTI_DIZINI = a_sabitler.CIKTI_DIZINI.parent / "v4_lojistik"
DUCKDB_ADI = "lumoda-v4-lojistik.duckdb"

GIRDI_V4 = a_sabitler.CIKTI_DIZINI / "perakende.duckdb"
GIRDI_CRM = a_sabitler.CIKTI_DIZINI.parent / "v4_crm" / "lumoda-v4-crm.duckdb"

# Katmanin asla degistirmeyecegi yayimlanmis dosyalar (parmak izi testi).
YAYIMLANAN_DOSYALAR: tuple[Path, ...] = (
    GIRDI_V4,
    GIRDI_CRM,
    a_sabitler.CIKTI_DIZINI.parent / "lumoda-v4.duckdb",
)

Olcek = Literal["tam", "kucuk"]

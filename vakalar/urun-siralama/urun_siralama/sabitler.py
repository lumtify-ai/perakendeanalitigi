"""Vakanın sabitleri: yollar, pencereler."""

from __future__ import annotations

import os
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
CIKTI = Path(os.environ.get("SIRALAMA_CIKTI", KOK / "cikti"))
CRM = Path(os.environ.get("PERAKENDE_CRM", KOK.parents[1] / "veri" / "cikti" / "v4_crm" / "parquet"))
CEKIRDEK = Path(os.environ.get("PERAKENDE_V4_PARQUET", KOK.parents[1] / "veri" / "cikti" / "v4" / "parquet"))

#: Gün 0 = üretecin ısınma başlangıcı.
GUN0 = "2022-07-04"

#: Ortak geçmiş (yayımlanan kayıt) ve ölçüm penceresi (spec §4).
GECMIS_BAS = "2023-01-01"
BAS = "2024-01-01"
SON = "2025-12-31"

#: Tıklama akışı sayısı; akış 0 yayımlanan verinin tohumudur.
AKISLAR = 5

KOLLAR = ["lumoda", "rastgele", "tiklama", "oran", "duzeltilmis", "kesif", "agac", "yer_ayir", "lumoda_bedenli",
          "duzeltilmis_bedenli", "fermuar", "fermuar_tiklama", "fermuar_bedenli", "carpim", "kahin", "kahin_bedenli"]
TABAN, MANSET = "lumoda", "duzeltilmis"

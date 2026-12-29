"""Vakanın sabitleri: yollar, ölçüm pencereleri, liste payı (spec §2–§4)."""

from __future__ import annotations

import os
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
CIKTI = KOK / "cikti"
VERI = Path(os.environ.get("PERAKENDE_CRM", KOK.parents[1] / "veri" / "cikti" / "v4_crm" / "parquet"))
CEKIRDEK = Path(os.environ.get("PERAKENDE_V4_PARQUET", KOK.parents[1] / "veri" / "cikti" / "v4" / "parquet"))
#: Gizli kaydı Müşteri Terk vakası çıkarır (`musteri_terk.hakem_uret`); bu vaka yalnız okur.
HAKEM = Path(os.environ.get("PERAKENDE_HAKEM", KOK.parent / "musteri-terk" / "cikti" / "hakem"))

#: Gün 0 = üretecin ısınma başlangıcı (hakemin günleri bununla tarihe çevrilir).
GUN0 = "2022-07-04"

OGRENME = ("2023-01-01", "2023-06-30")
OLCUM = ("2024-07-01", "2024-12-31")
IKI_YIL = ("2023-01-01", "2023-12-31")
CEYREKLER = {"1": ("2024-04-01", "2024-06-30"), "2": ("2024-07-01", "2024-09-30"), "3": ("2024-10-01", "2024-12-31")}

#: Son gün: ilk alışverişten sonraki 364. gün. İlk gün 0; ikisi birlikte 365 gün.
UFUK = 364
#: Ece her hafta yeni gelenlerin bu kadarını seçer.
PAY = 0.20
#: Sepet, indirimsiz tutarının bu payından çok indirim taşıyorsa indirimlidir.
INDIRIM_ESIK = 0.05
BEKLE = (0, 7, 30, 60, 90)

SEGMENTLER = ("giris", "orta", "premium")
BEDELLER = (1_500, 2_000, 2_500, 3_000, 3_500, 4_000)      # varsayım: müşteri başına ödenen
HEDIYELER = (100, 200, 300)                                 # varsayım: hediye bedeli
TOHUM = 20261229

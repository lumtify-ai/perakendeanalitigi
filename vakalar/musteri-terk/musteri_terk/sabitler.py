"""Vakanın sabitleri: yollar, ölçüm tarihleri, eşikler (spec §3 ve §4)."""

from __future__ import annotations

import os
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
CIKTI = KOK / "cikti"
HAKEM = CIKTI / "hakem"
VERI = Path(os.environ.get("PERAKENDE_CRM", KOK.parents[1] / "veri" / "cikti" / "v4_crm" / "parquet"))
CEKIRDEK = Path(os.environ.get("PERAKENDE_V4_PARQUET", KOK.parents[1] / "veri" / "cikti" / "v4" / "parquet"))

#: Gün 0 = üretecin ısınma başlangıcı (`perakende_veri` sabiti; hakemin günleri bununla tarihe çevrilir).
GUN0 = "2022-07-04"

#: Öğrenme bir yıl öncesinin sonunda, ölçüm bir yıl sonrasının başında: ikisi de geçmiş 365 güne bakar, 365 gün bekler.
OGRENME = "2023-12-31"
OLCUM = "2024-12-31"
GECMIS = 365
UFUK = 365

#: Yaygın kural: bu kadar gün gelmeyen gitmiş sayılır. Veride Lumoda'nın bir terk kuralı yok; bunu biz koyuyoruz.
KURAL_GUN = 180

#: Arama listesinin boyu (müşteri).
LISTE = 50_000
LISTELER = (10_000, 20_000, 50_000, 100_000)

TOHUM = 20261227

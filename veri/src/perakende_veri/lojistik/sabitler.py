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

# --- Urun fizigi, koli ve palet (fizik.py) ---------------------------------
# alt kategori -> (taban hacim dm3, taban agirlik kg, katlanabilir, askili).
# Taban, orta bedenin KATLANMIS / paketlenmis halidir (poset ici, kutusuz).
# Gerekce: katlanmis bir tisort ~30x25x2 cm = 1,5 dm3; kazak ve sweatshirt
# kalin orguyle 2-3 kati; mont, trenckot ve canta katlansa da hacimlidir.
# Askili (ceket, elbise, trenckot, mont) giysi kolide yatik tasinir ama
# kirisikligi onlemek icin hacim payi yuksektir. Katlanamayanlar (canta,
# kemer) sert/yuvarlak oldugu icin sikistirilamaz.
# Depo cikisli ortalama adet hacmi 1,5-4,5 dm3 bandinda kalmali (sevkiyat
# agirligi tisort, jean, kazak, gomlek gibi hacimli olmayan gruplarda toplanir).
ALT_KATEGORI_FIZIK: dict[str, tuple[float, float, bool, bool]] = {
    "Bluz": (1.4, 0.18, True, False),
    "Ceket": (5.0, 0.80, True, True),
    "Elbise": (2.4, 0.35, True, True),
    "Etek": (1.5, 0.25, True, False),
    "Gömlek": (1.8, 0.25, True, False),
    "Jean": (3.2, 0.65, True, False),
    "Kazak": (3.0, 0.45, True, False),
    "Kemer": (0.5, 0.15, False, False),
    "Mont": (9.0, 1.10, True, True),
    "Pantolon": (2.6, 0.45, True, False),
    "Sweatshirt": (3.6, 0.55, True, False),
    "Tişört": (1.3, 0.18, True, False),
    "Trençkot": (6.5, 0.90, True, True),
    "Tulum": (3.0, 0.50, True, False),
    "Çanta": (6.0, 0.70, False, False),
    "Şal": (0.9, 0.12, True, False),
    "Şort": (1.2, 0.22, True, False),
}
# Orta beden 1,0; her beden_sira basamagi hacim ve agirliga +%6 (XS..XL arasi ~%48).
BEDEN_CARPANI_ADIM = 0.06
FIZIK_GURULTU = 0.10  # option basina tek cekilis, +-%10 (kumas/kalip farki)

# koli tipi -> (en cm, boy cm, yukseklik cm, max kg, birim TL). Perakende
# kolilerinin yaygin olculeri; birim fiyat bos koli maliyeti (2025 TL).
KOLI_TIPLERI: dict[str, tuple[float, float, float, float, float]] = {
    "Küçük": (40, 30, 25, 10, 14.0),
    "Orta": (50, 40, 30, 15, 22.0),
    "Büyük": (60, 40, 40, 20, 31.0),
    "Çok Büyük": (80, 50, 40, 25, 48.0),
}
LUMODA_KOLI = "Büyük"  # Lumoda'nin orta-buyuk kolisi (spec §5)
LUMODA_KOLI_DOLULUK = 0.80  # eli ile doldurulan kolide kullanilabilir hacim payi

# (tip, taban en cm, taban boy cm, yuk yuksekligi cm, max kg): EUR palet.
PALET = ("EUR", 120, 80, 180, 1000)


def _palet_basina_koli() -> int:
    """Kurucu olcuden: tabana sigan koli x kat sayisi, agirlik sinirina da bakar."""
    _, pen, pboy, pyuk, pkg = PALET
    en, boy, yuk, kg, _ = KOLI_TIPLERI[LUMODA_KOLI]
    taban = max((pen // en) * (pboy // boy), (pen // boy) * (pboy // en))
    hacimce = int(taban * (pyuk // yuk))
    return int(min(hacimce, pkg // kg))


PALET_BASINA_KOLI = _palet_basina_koli()

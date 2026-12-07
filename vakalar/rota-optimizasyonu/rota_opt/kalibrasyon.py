"""Kalibrasyon: bir kolun ayarı yalnız kalibrasyon pazartesilerinde (2023), yalnız yol 0'da seçilir.

`kalibre` ızgaranın (`kol.izgara()`) her ayarıyla planı kurar, plan denetiminden geçirir ve ortamın
ölçücüsüyle (`KalibrasyonOrtami.olc0`) ölçer. Adaylar `kapasite_ihlali = surucu_ihlali = 0` ve geç
sayısı Lumoda'nınkini (`lumoda_gec0`) aşmayan ayarlardır; en düşük TL'li seçilir, TL eşitliğinde
(`EPS` içinde) büyük güvenlik payı. Aday yoksa geçi en az olan (eşitlikte düşük TL, sonra büyük pay)
`gecti = False` ile döner; rapor bunu yazar.

Kalibrasyon manşeti göremez (Review Focus 2): ortamın girdisi yalnız kalibrasyon günleridir, ölçücü
argümandır ve yol 0'a bağlıdır (`kosucu.kalibrasyon_ortami`). Bu modül ölçüm motorunu, gizli gerçeği
ve yol alan hiçbir fonksiyonu içe aktarmaz (test sınar).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pandas as pd

from . import denetim
from .ayar import Ayar
from .girdi import KolGirdisi
from .kollar import Kol
from .sabitler import EPS

TABLO_SUTUNLARI = ("kimlik", "guvenlik_dk", "surus_payi", "tasarruf_lambda", "tl", "tl_rota", "tl_parsiyel",
                   "rota", "kiralik_rota", "gec", "gec_rotali", "itilen", "kapasite_ihlali", "surucu_ihlali",
                   "aday")


@dataclass(frozen=True, eq=False)
class KalibrasyonOrtami:
    girdi: KolGirdisi                  # yalnız kalibrasyon günleri
    olc0: Callable[[pd.DataFrame], Any]  # plan -> yol 0'da ölçüm (`ozet`'inde `gec`)
    lumoda_gec0: int                   # Lumoda'nın (K0) aynı ölçücüyle geç sayısı


@dataclass(frozen=True, eq=False)
class KalibrasyonSonucu:
    ayar: Ayar
    tablo: pd.DataFrame  # ayar başına bir satır, `TABLO_SUTUNLARI`, ızgara sırasıyla
    gecti: bool          # en az bir aday vardı


def secim(tablo: pd.DataFrame) -> tuple[int, bool]:
    """Seçilen satırın konumu ve `gecti` (modül belgesinin kuralı)."""
    aday = tablo[tablo.aday]
    if len(aday):
        ucuz = aday[aday.tl <= aday.tl.min() + EPS]
        return int(ucuz.guvenlik_dk.idxmax()), True
    az = tablo[tablo.gec == tablo.gec.min()]
    az = az[az.tl <= az.tl.min() + EPS]
    return int(az.guvenlik_dk.idxmax()), False


def kalibre(kol: Kol, ortam: KalibrasyonOrtami) -> KalibrasyonSonucu:
    """Kolun ızgarasından kalibrasyon ayarı (modül belgesi)."""
    ayarlar = list(kol.izgara())
    if not ayarlar:
        raise ValueError(f"{kol.ad}: boş ızgara")
    satir = []
    for a in ayarlar:
        plan = kol.planla(ortam.girdi, a)
        denetim.plan_denetle(plan, ortam.girdi)
        oz = ortam.olc0(plan).ozet
        aday = (oz["kapasite_ihlali"] == 0 and oz["surucu_ihlali"] == 0 and oz["gec"] <= ortam.lumoda_gec0)
        satir.append((a.kimlik, a.guvenlik_dk, a.surus_payi, a.tasarruf_lambda, float(oz["tl"]),
                      float(oz["tl_rota"]), float(oz["tl_parsiyel"]), int(oz["rota"]), int(oz["kiralik_rota"]),
                      int(oz["gec"]), int(oz["gec_rotali"]), int(oz["itilen"]), int(oz["kapasite_ihlali"]),
                      int(oz["surucu_ihlali"]), bool(aday)))
    tablo = pd.DataFrame(satir, columns=list(TABLO_SUTUNLARI))
    i, gecti = secim(tablo)
    return KalibrasyonSonucu(ayar=ayarlar[i], tablo=tablo, gecti=gecti)

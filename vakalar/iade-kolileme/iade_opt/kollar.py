"""Kollar: hangi iade hangi koliye girer (`plan`) ve koliler rafa nasıl gider (`turlar`).

Bir kol altı karardır: koli tipi; masadaki ayırma (yok, eşit koridorlu bölge, yoğunluğa göre bölge, bütün partiyi göz
sırasına dizme); açık kolinin ne zaman kapandığı (gün ya da parti sonu); kolinin rezerve uğrayıp uğramadığı; arabayla mı
tek tek mi gittiği; arabadaki kolilerin birlikte mi (`acik`: her gözde hepsinden aranır) koli koli mi boşaltıldığı.
`KOLLAR`'ın ilk beşi merdivendir, öbürleri kontroldür.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import groupby
from typing import NamedTuple

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import ARABA_HACMI_DM3

from . import bolge
from .doldur import doldur, grup_kodu
from .girdi import Girdi
from .sabitler import EPS
from .yuruyus import Goz, Mesafe, s_sirasi


@dataclass(frozen=True)
class Kol:
    ad: str
    koli: str = "Orta"
    ayirma: str = "yok"  # yok, koridor, yogunluk, sirali
    kapanis: str = "parti"  # gun, parti
    rezerv: bool = False
    araba: bool = True
    acik: bool = False

    @property
    def bolgeli(self) -> bool:
        """Masada K açık koliye ayırır mı?"""
        return self.ayirma in ("koridor", "yogunluk")


KOLLAR = {k.ad: k for k in (
    Kol("I0", kapanis="gun", rezerv=True, araba=False),
    Kol("I1", kapanis="gun", rezerv=True),
    Kol("I2"),
    Kol("I3", acik=True),
    Kol("I4", ayirma="koridor"),
    Kol("I2_gun", kapanis="gun"),
    Kol("I4_gun", ayirma="koridor", kapanis="gun"),
    Kol("I2_arabasiz", araba=False),
    Kol("I4_arabasiz", ayirma="koridor", araba=False),
    Kol("I0_buyuk", koli="Büyük", kapanis="gun", rezerv=True, araba=False),
    Kol("I1_buyuk", koli="Büyük", kapanis="gun", rezerv=True),
    Kol("I2_buyuk", koli="Büyük"),
    Kol("I3_buyuk", koli="Büyük", acik=True),
    Kol("I4_buyuk", koli="Büyük", ayirma="koridor"),
    Kol("I0_cok_buyuk", koli="Çok Büyük", kapanis="gun", rezerv=True, araba=False),
    Kol("ikisi", ayirma="koridor", acik=True),
    Kol("yogunluk", ayirma="yogunluk"),
    Kol("sirali", ayirma="sirali"),
)}


class Koli(NamedTuple):
    """Arabaya binen koli. `no` gün içindeki `koli_no`, `parti` kapandığı parti, `hedef` rezerv gözü (yalnız rezervli kolda
    anlamlıdır), `gozler` ürünlerinin gözleri (plan satırı başına bir, tekrarlı)."""
    no: int
    bolge: int
    parti: int
    adet: int
    hedef: Goz
    gozler: tuple[Goz, ...]


class TurKaydi(NamedTuple):
    """Bir gidiş; `koliler` boşaltma sırasındadır. `parti` arabanın çıkabildiği partidir: son kolisinin kapandığı."""
    gun: pd.Timestamp
    parti: int
    koliler: tuple[Koli, ...]


def _bolgeler(kol: Kol, g: Girdi, K: int) -> np.ndarray:
    if kol.ayirma == "yogunluk":
        return bolge.yogunluk(g.iade, g.dolu_koridor, K)
    return np.concatenate([bolge.koridor(x, g.dolu_koridor(gun), K) for gun, x in g.iade.groupby("tarih")])


def _goz_sirasi(g: Girdi) -> np.ndarray:
    """`g.iade`'nin satır numaraları, her partinin kendi içinde gözlerin S sırasıyla; aynı gözde geliş sırası."""
    d, mesafe = g.iade, Mesafe(g.lokasyon)
    yer = np.empty(len(d), np.int64)
    for i in d.groupby(["tarih", "parti"]).indices.values():
        goz = d.goz.to_numpy(object)[i]
        sira = {z.lokasyon_id: k for k, z in enumerate(s_sirasi(map(mesafe.goz, goz)))}
        yer[i] = [sira[z] for z in goz]
    return np.lexsort((yer, d.parti, d.tarih))  # kararlı: eşitlikte satır sırası


def plan(kol: Kol, g: Girdi, K: int | None = None) -> pd.DataFrame:
    """Kolun `g`'deki bütün günler için koli planı (`doldur`'un tablosu). `K` yalnız masada bölgeye ayıran kollarda
    kullanılır; açılan bölge sayısı dolu koridora bağlıdır, K'dan az olabilir.

    Rezerve giden kolda `g` verinin ilk gününden başlamalıdır (rezerv imleci günler boyunca sürer), yoğunluk kolunda
    ölçülen ilk günden önceki 28 günü taşımalıdır; `olcu.olc` ikisini de denetler."""
    n = len(g.iade)
    bolge_ = np.zeros(n, np.int64)
    if kol.bolgeli:
        if K is None or K < 1:
            raise ValueError(f"{kol.ad} bölge sayısı K ister: {K}")
        bolge_ = _bolgeler(kol, g, K)
    sira = _goz_sirasi(g) if kol.ayirma == "sirali" else np.arange(n)
    grup = bolge_ if kol.kapanis == "gun" else grup_kodu(g.iade.parti, bolge_)
    return doldur(g.iade, sira, grup, kol.koli, g)


def araba_kapasitesi(koli_tipi: str, g: Girdi) -> int:
    """Arabaya binen koli sayısı, kolinin dış hacmiyle."""
    return int((ARABA_HACMI_DM3 + EPS) // float(g.koli_tipi.set_index("koli_tipi").hacim_dm3[koli_tipi]))


def turlar(kol: Kol, plan: pd.DataFrame, g: Girdi) -> list[TurKaydi]:
    """Kolilerin gidişleri, gün sırasında. Araba bölge, sonra kapanış sırasıyla dolar; `gun` kapanışında günü, `parti`'de
    partiyi aşmaz, sonuncusu dolu olmasa da çıkar. Arabasız kolda her koli ayrı gidiştir. İadesi olmayan partinin turu
    yoktur."""
    mesafe = Mesafe(g.lokasyon)
    satir = pd.Index(g.iade.iade_id).get_indexer(plan.iade_id)
    if (satir < 0).any():
        raise ValueError("planda girdide olmayan iade_id")
    # bir grubun aynı anda tek açık kolisi vardır: `koli_no` (açılış) sırası, bölgenin içinde kapanış sırasıdır
    p = (plan.assign(goz=g.iade.goz.to_numpy(object)[satir], kapsam=plan.parti if kol.kapanis == "parti" else 0)
         .sort_values(["tarih", "kapsam", "bolge", "koli_no", "iade_id"], kind="stable"))
    bas = np.flatnonzero(~p.duplicated(["tarih", "koli_no"]).to_numpy())
    gozler = [mesafe.goz(z) for z in p.goz]
    b = p.iloc[bas]
    koliler = [((gun, kapsam), Koli(no, bolge_, parti, adet, mesafe.goz(hedef), tuple(gozler[i:j])))
               for gun, kapsam, no, bolge_, parti, adet, hedef, i, j in zip(
                   b.tarih, b.kapsam.tolist(), b.koli_no.tolist(), b.bolge.tolist(), b.parti.tolist(),
                   np.add.reduceat(p.adet.to_numpy(), bas).tolist(), b.hedef_lokasyon_id, bas, [*bas[1:], len(p)])]
    kap = araba_kapasitesi(kol.koli, g) if kol.araba else 1
    sonuc = []
    for (gun, _), x in groupby(koliler, key=lambda z: z[0]):
        x = [k for _, k in x]
        for i in range(0, len(x), kap):
            yuk = tuple(x[i:i + kap])
            sonuc.append(TurKaydi(gun, max(k.parti for k in yuk), yuk))
    return sonuc

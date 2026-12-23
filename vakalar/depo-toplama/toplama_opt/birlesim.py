"""Önerilen birleşim: dolu araba kolunun turları, kuyruk önceliği yalın kesim. Ayar ya da manşet seçmez.

`ayristir` bloğunun ikinci yarısıdır. Turlar `gelis.DOLU_ARABA`'nınkilerle aynıdır (K5'in ayarı ve dalgaları, dalga içi
geliş sırasıyla); yalnız boşalan toplayıcının kuralı `oncelik.KURALLAR["yalin_kesim"]`'dir. İkisi de manşet
görüldükten sonra denendi. Aynı ölçümler: 2023'te yol 0, manşet penceresinde yollar 0–4, yıllar ayrı.

Ayrı modül ve ayrı anahtar: `ayristir`'ın saklanan ölçümleri bu eklemeyle eskimez. Ölçümler
`cikti/ayristir/<birleşim anahtarı>/`, sonuç `cikti/birlesim.json`.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pandas as pd

from . import ayristir, parca
from . import sabitler as s
from .ayar import Ayar
from .gelis import gelis_gruplari
from .girdi import KolGirdisi
from .kollar import FonksiyonKol, Kol
from .oncelik import KURALLAR
from .yakinlik import Gruplayan

if TYPE_CHECKING:
    from .kosucu import Kosucu


def _planla(g: KolGirdisi, ayar: Ayar, gruplayan: Gruplayan | None = None) -> pd.DataFrame:
    return KURALLAR["yalin_kesim"].planla(g, ayar, gruplayan or gelis_gruplari)


DOLU_YALIN = FonksiyonKol("dolu_yalin", _planla)
AD = DOLU_YALIN.ad


@dataclass(frozen=True)
class Is(ayristir.Is):
    @property
    def planlayan(self) -> Kol:
        return DOLU_YALIN


def blok(k: Kosucu) -> None:
    ayristir.blok(k)
    kendi = copy.copy(k)
    kendi.ayristir_anahtari = k.birlesim_anahtari
    k5, yillar = k.ayarlar()["K5"], sorted({p.bas.year for p in k.parcalar["manset"]})
    kal, man = (ayristir._Olcumler(kendi, pencere, [Is(AD, AD, k5, yollar)]) for pencere, yollar in (("kal", (0,)), ("manset", tuple(s.YOLLAR))))
    parca.yaz_json({
        "anahtar": k._json_anahtari("birlesim"),
        "olcum": {"kal": kal.kirilim(AD), "yillar": {yil: man.kirilim(AD, yil) for yil in yillar}},
        "calisma": {"kal": kal.calisma(AD), "yillar": {yil: man.calisma(AD, yil) for yil in yillar}},
        "planlar": {"kal": kal.planlar(), "manset": man.planlar()},
    }, k.dizin / "birlesim.json")

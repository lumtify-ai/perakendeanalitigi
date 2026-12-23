"""Kollar: `KolGirdisi`'nden bir toplama planı kuran saf fonksiyonların kaydı.

Kol gizli gerçeği görmez, plan yola bağlı değildir. Planın biçimi ve yapı taşları `plan.py`'dedir.

K0 Lumoda'nın bugünkü kuralıdır, motordaki kuralın vaka içindeki yazımı: emir emir, S-şekli yürüyüş,
araba dolunca yeni tur, geliş sırasıyla kuyruk. Öbür kolların her biri kendi modülündedir ve
`KOLLAR`'a buradan kaydolur.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import product
from typing import Protocol, runtime_checkable

import pandas as pd

from .ayar import Ayar
from .girdi import KolGirdisi
from .gruplama import k2_gruplama
from .kesim import k4_kesim
from .plan import lumoda_turlari, plan_kur
from .sabitler import (
    AKSAM_IZGARA,
    DALGA_IZGARA_K3,
    DALGA_IZGARA_K4,
    ERTELE_IZGARA,
    N_IZGARA,
    SON_IZGARA,
    YEREL_TUR,
)
from .sira import k1_sira
from .yakinlik import Gruplayan, k3_yakinlik
from .yerel import k5_birlesik


@runtime_checkable
class Kol(Protocol):
    ad: str

    def izgara(self) -> list[Ayar]: ...

    def planla(self, g: KolGirdisi, ayar: Ayar, gruplayan: Gruplayan | None = None) -> pd.DataFrame: ...


@dataclass(frozen=True)
class FonksiyonKol:
    """Bir plan fonksiyonunu ve ayar ızgarasını `Kol` olarak saran kayıt."""
    ad: str
    fonksiyon: Callable[..., pd.DataFrame]
    ayarlar: tuple[Ayar, ...] = field(default=(Ayar(),))

    def izgara(self) -> list[Ayar]:
        return list(self.ayarlar)

    def planla(self, g: KolGirdisi, ayar: Ayar, gruplayan: Gruplayan | None = None) -> pd.DataFrame:
        """`gruplayan` yalnız K3–K5'te: dalgaları bölen fonksiyonun yerine geçer (koşucunun önbelleği)."""
        return self.fonksiyon(g, ayar) if gruplayan is None else self.fonksiyon(g, ayar, gruplayan)


def k0_lumoda(g: KolGirdisi, ayar: Ayar | None = None) -> pd.DataFrame:
    """K0: Lumoda'nın bugünkü planı. Emirler geliş sırasıyla (`emir_no`), her emir kendi turlarında ve
    tek toplayıcıda. Ayar kullanılmaz."""
    return plan_kur(g, *lumoda_turlari(g))


KOLLAR: dict[str, Kol] = {
    "K0": FonksiyonKol("K0", k0_lumoda),
    "K1": FonksiyonKol("K1", k1_sira),
    "K2": FonksiyonKol("K2", k2_gruplama, tuple(Ayar(n=n) for n in N_IZGARA)),
    "K3": FonksiyonKol("K3", k3_yakinlik, tuple(Ayar(dalga_dk=d) for d in DALGA_IZGARA_K3)),
    "K4": FonksiyonKol("K4", k4_kesim, tuple(
        Ayar(dalga_dk=d, son_dk=son, aksam_dalga_dk=a, aksam_ertele=e)
        for d, son, a, e in product(DALGA_IZGARA_K4, SON_IZGARA, AKSAM_IZGARA, ERTELE_IZGARA))),
    "K5": FonksiyonKol("K5", k5_birlesik, (Ayar(yerel_tur=YEREL_TUR),)),
}

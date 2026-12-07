"""Kollar: `KolGirdisi`'nden bir rota planı kuran saf fonksiyonlar.

Plan `perakende_veri.lojistik.rota`'nın belgelediği biçimdedir (`PLAN_SUTUNLARI`). Kol gizli
gerçeği görmez, plan yola bağlı değildir. K0 Lumoda'nın bugünkü planıdır (yayımlanan
`lumoda_rota`); K1 (`sira`) ve K2 (`pencere`) Görev 3'te, K3 (`birlestirme`) Görev 4'te, K4
(`arac`) Görev 5'te, K5 (`yerel`) Görev 6'da `KOLLAR`'a kaydolur. `sira` bu modülün adlarını işlev içinde
içe aktarır.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import pandas as pd

from . import arac, birlestirme, pencere, sira, yerel
from . import sabitler as s
from .ayar import Ayar
from .girdi import KolGirdisi

PLAN_SUTUNLARI = ("tarih", "rota_no", "kaynak", "arac_tipi", "cikis_dk", "sira", "teslimat_id", "pay")
PLAN_SIRASI = ["tarih", "rota_no", "sira", "teslimat_id"]


@runtime_checkable
class Kol(Protocol):
    ad: str
    kalibre_edilir: bool

    def izgara(self) -> list[Ayar]: ...

    def planla(self, g: KolGirdisi, ayar: Ayar) -> pd.DataFrame: ...


@dataclass(frozen=True)
class FonksiyonKol:
    """Bir plan fonksiyonunu ve ayar ızgarasını `Kol` olarak saran kayıt."""
    ad: str
    kalibre_edilir: bool
    fonksiyon: Callable[[KolGirdisi, Ayar], pd.DataFrame]
    ayarlar: tuple[Ayar, ...] = field(default=(Ayar(),))

    def izgara(self) -> list[Ayar]:
        return list(self.ayarlar)

    def planla(self, g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
        return self.fonksiyon(g, ayar)


def k0_lumoda(g: KolGirdisi, ayar: Ayar | None = None) -> pd.DataFrame:
    """K0: Lumoda'nın yayımlanan planı, (tarih, rota_no, sira, teslimat_id) sırasıyla kopya.
    Ayar kullanılmaz (K0 kalibre edilmez)."""
    return g.lumoda_rota.loc[:, list(PLAN_SUTUNLARI)].sort_values(
        PLAN_SIRASI, kind="stable").reset_index(drop=True).copy()


def izgara() -> tuple[Ayar, ...]:
    """Kalibre edilen kolların ızgarası: güvenlik payı × sürüş payı × tasarruf λ (Ruling R30: son
    ikisi tek değer), güvenlik payı sırasıyla."""
    return tuple(Ayar(guvenlik_dk=x, surus_payi=sp, tasarruf_lambda=lam)
                 for x, sp, lam in itertools.product(s.IZGARA_GUVENLIK_DK, s.IZGARA_SURUS_PAYI,
                                                     s.IZGARA_TASARRUF_LAMBDA))


KOLLAR: dict[str, Kol] = {
    "K0": FonksiyonKol("K0", kalibre_edilir=False, fonksiyon=k0_lumoda),
    "K1": FonksiyonKol("K1", kalibre_edilir=False, fonksiyon=sira.k1_sira),
    "K2": FonksiyonKol("K2", kalibre_edilir=True, fonksiyon=pencere.k2_pencere, ayarlar=izgara()),
    "K3": FonksiyonKol("K3", kalibre_edilir=True, fonksiyon=birlestirme.k3_birlestirme, ayarlar=izgara()),
    "K4": FonksiyonKol("K4", kalibre_edilir=True, fonksiyon=arac.k4_arac, ayarlar=izgara()),
    "K5": FonksiyonKol("K5", kalibre_edilir=True, fonksiyon=yerel.k5_birlesik, ayarlar=izgara()),
}

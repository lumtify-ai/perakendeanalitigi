"""Kollar: `KolGirdisi`'nden bir rota planı kuran saf fonksiyonlar.

Plan `perakende_veri.lojistik.rota`'nın belgelediği biçimdedir (`PLAN_SUTUNLARI`). Kol gizli
gerçeği görmez, plan yola bağlı değildir. K0 Lumoda'nın bugünkü planıdır (yayımlanan
`lumoda_rota`); K1–K5 Görev 3–6'da `KOLLAR`'a kaydolur.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import pandas as pd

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


KOLLAR: dict[str, Kol] = {
    "K0": FonksiyonKol("K0", kalibre_edilir=False, fonksiyon=k0_lumoda),
}

"""Satış koşusunun işi. Bir koşu üç dakikaya yakın sürer: anahtarı ayrıdır, ağ ölçümünün kodu değişince eskimez."""

from __future__ import annotations

import functools
import gc
import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from perakende_veri.v4.dunya import Dunya, dunya_kur
from perakende_veri.v4.magaza import Olcek

from . import satis
from .altyapi import yaz_json


@dataclass(frozen=True)
class Vektor:
    """Mağaza başına teslim günü ve habersiz gecikme. `satis.Senaryo`'nun dünya kurulmadan bilinen hali: aynı günler aynı
    `kimlik`, tek koşu. Koşulamayacak günlerle kurulmaz (`satis.denetle`)."""

    gun: tuple[tuple[str, int], ...]
    gecikme: tuple[tuple[str, int], ...] = ()

    @classmethod
    def kur(cls, gun: Mapping[str, int], gecikme: Mapping[str, int] | None = None) -> Vektor:
        satis.denetle(gun.values(), (gecikme or {}).values())
        return cls(tuple(sorted((m, int(g)) for m, g in gun.items())), tuple(sorted((m, int(g)) for m, g in (gecikme or {}).items() if g)))

    @property
    def kimlik(self) -> str:
        return hashlib.sha256(repr((self.gun, self.gecikme)).encode()).hexdigest()[:12]


@functools.lru_cache(maxsize=1)
def _dunya(olcek: Olcek) -> Dunya:
    """İşçi yaşadıkça bellekte kalır: kurulumu 40 saniyeye yakındır."""
    return dunya_kur(olcek)


def tam_kos(v: Vektor, son_gun: str, yol: int, olcek: Olcek = Olcek.TAM) -> dict:
    dunya = _dunya(olcek)
    return satis.kos(satis.senaryo(v.kimlik, dunya, dict(v.gun), dict(v.gecikme)), dunya, son_gun, yol)


def satis_isi(kos: Callable[[Vektor, str, int], dict], v: Vektor, son_gun: str, yol: int, hedef: Path) -> None:
    yaz_json(kos(v, son_gun, yol), hedef)
    gc.collect()

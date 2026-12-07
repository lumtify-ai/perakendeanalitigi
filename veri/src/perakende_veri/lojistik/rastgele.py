"""Lojistik sayac ureteclari (CRM'in `crm_uretici` kalibi).

`SeedSequence(tohum, spawn_key=(kod, ...anahtar))`: anahtar sabitken ureteç,
baska akislarda ne kadar tuketildiginden bagimsizdir. Anahtar her zaman
tamsayidir (tarih -> `(tarih - PENCERE[0]).days`, dugum -> `dugum_no`).

Iki ayri `AMACLAR` sozlugu vardir: yayimlanan akislar (kod 1..) ve gizli
gercek akislari (kod 100..). Gizli akislar `yol` anahtarini da tasir, yani
her yol ayri bir dunyadir: `spawn_key = (kod, yol, *anahtar)`.
"""

import numpy as np

from .sabitler import LOJ_TOHUM

AMACLAR: dict[str, int] = {
    "fizik": 1,
    "arac": 2,
    "mesafe": 3,
    "depo": 4,
    "yerlesim": 5,
    "toplama": 6,
    "iade": 7,
    "ag": 8,
    "teslim": 9,
    "gelis": 10,  # iade kargosunun depoya gelis saati (gun basina)
}

GIZLI_AMACLAR: dict[str, int] = {
    "trafik": 100,
    "bosaltma": 101,
    "toplama_hizi": 102,
    "iade_hizi": 103,
    "kisi": 104,  # kalici kisi etkileri (gunden bagimsiz)
    "arama": 105,
}


def lojistik_uretici(amac: str, *anahtar: int, tohum: int = LOJ_TOHUM) -> np.random.Generator:
    """Yayimlanan akis: `spawn_key = (AMACLAR[amac], *anahtar)`."""
    return np.random.default_rng(
        np.random.SeedSequence(tohum, spawn_key=(AMACLAR[amac], *(int(a) for a in anahtar)))
    )


def gizli_uretici(amac: str, yol: int, *anahtar: int, tohum: int = LOJ_TOHUM) -> np.random.Generator:
    """Gizli gercek akisi: `spawn_key = (GIZLI_AMACLAR[amac], yol, *anahtar)`."""
    return np.random.default_rng(
        np.random.SeedSequence(
            tohum, spawn_key=(GIZLI_AMACLAR[amac], int(yol), *(int(a) for a in anahtar))
        )
    )

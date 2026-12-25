"""Ortak fikstürler: oyuncak depo (hızlı) ve yayımlanan TAM katman (`-m veri`)."""

import pytest

from iade_opt import girdi
from oyuncak import GUNLER, oyuncak_veri


@pytest.fixture(scope="session")
def oyuncak():
    return oyuncak_veri()


@pytest.fixture(scope="session")
def g(oyuncak):
    return girdi.hazirla(oyuncak, GUNLER)


@pytest.fixture(scope="session")
def tam():
    """Yayımlanan katman. Yalnız `veri` işaretli testler ister."""
    from perakende_veri.lojistik.olc import LojistikVeri
    return LojistikVeri.oku()

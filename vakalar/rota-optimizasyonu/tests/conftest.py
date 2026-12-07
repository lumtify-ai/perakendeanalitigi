"""Ortak fikstürler: oyuncak katman (hızlı) ve yayımlanan TAM lojistik katmanı (`-m veri`)."""

import pytest

from oyuncak import oyuncak_veri


@pytest.fixture(scope="session")
def oyuncak():
    return oyuncak_veri()


@pytest.fixture(scope="session")
def veri():
    """Yayımlanan katman (`cikti/v4_lojistik`, tohum 2027). Yalnız `veri` işaretli testler ister."""
    from perakende_veri.lojistik.olc import LojistikVeri
    v = LojistikVeri.oku()
    assert v.tohum == 2027
    return v

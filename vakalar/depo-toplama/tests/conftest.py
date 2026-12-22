"""Ortak fikstürler: oyuncak depo (hızlı) ve yayımlanan TAM katmandan iki hafta (`-m veri`)."""

import pytest

from oyuncak import oyuncak_veri

IKI_HAFTA = ("2024-05-06", "2024-05-19")


@pytest.fixture(scope="session")
def oyuncak():
    return oyuncak_veri()


@pytest.fixture(scope="session")
def iki_hafta():
    """Yayımlanan katmanın (`cikti/v4_lojistik`, tohum 2027) toplama tabloları, 6–19 Mayıs 2024 ve
    önündeki gün. Yalnız `veri` işaretli testler ister."""
    from toplama_opt.olcu import pencere_oku
    v = pencere_oku(*IKI_HAFTA)
    assert v.tohum == 2027
    return v

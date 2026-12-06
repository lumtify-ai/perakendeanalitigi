"""Oturum fixture'lari. Sonraki gorevler KUCUK ara sonuclarini buraya ekler."""

import pytest

from perakende_veri.lojistik.girdi import girdi_oku


@pytest.fixture(scope="session")
def girdi_kucuk():
    return girdi_oku("kucuk")


@pytest.fixture(scope="session")
def girdi_tam():
    return girdi_oku("tam")


@pytest.fixture(scope="session")
def fizik_kucuk(girdi_kucuk):
    from perakende_veri.lojistik.fizik import urun_fizik_uret

    return urun_fizik_uret(girdi_kucuk.urun)


@pytest.fixture(scope="session")
def fizik_tam(girdi_tam):
    from perakende_veri.lojistik.fizik import urun_fizik_uret

    return urun_fizik_uret(girdi_tam.urun)

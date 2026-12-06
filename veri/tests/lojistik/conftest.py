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


@pytest.fixture(scope="session")
def dugum_kucuk(girdi_kucuk):
    from perakende_veri.lojistik.tasima import dugum_tablosu

    return dugum_tablosu(girdi_kucuk.magaza)


@pytest.fixture(scope="session")
def mesafe_kucuk(dugum_kucuk):
    from perakende_veri.lojistik.tasima import mesafe_uret

    return mesafe_uret(dugum_kucuk)


@pytest.fixture(scope="session")
def magaza_teslim_kucuk(girdi_kucuk):
    from perakende_veri.lojistik.tasima import magaza_teslim_uret

    return magaza_teslim_uret(girdi_kucuk.magaza)


@pytest.fixture(scope="session")
def teslimat_ciftleri_kucuk(girdi_kucuk, fizik_kucuk, mesafe_kucuk):
    from perakende_veri.lojistik.teslimat import teslimat_uret

    return teslimat_uret(girdi_kucuk, fizik_kucuk, mesafe_kucuk)


@pytest.fixture(scope="session")
def teslimat_kucuk(teslimat_ciftleri_kucuk):
    return teslimat_ciftleri_kucuk[0]


@pytest.fixture(scope="session")
def teslimat_satiri_kucuk(teslimat_ciftleri_kucuk):
    return teslimat_ciftleri_kucuk[1]


@pytest.fixture(scope="session")
def magaza_akisi_kucuk(girdi_kucuk, fizik_kucuk, mesafe_kucuk):
    from perakende_veri.lojistik.teslimat import magaza_akisi_uret

    return magaza_akisi_uret(girdi_kucuk, fizik_kucuk, mesafe_kucuk)

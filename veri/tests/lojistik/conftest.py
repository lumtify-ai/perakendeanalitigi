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


# --- Rota (Gorev 6) ---------------------------------------------------------
@pytest.fixture(scope="session")
def tablolar_rota_kucuk(teslimat_kucuk, dugum_kucuk, mesafe_kucuk, magaza_teslim_kucuk):
    """`rota_olc_cekirdek`'in okudugu yayimlanan tablolar (gelecekteki yayim adlariyla)."""
    from perakende_veri.lojistik import tasima

    return {
        "teslimat": teslimat_kucuk,
        "dugum": dugum_kucuk,
        "mesafe": mesafe_kucuk,
        "magaza_teslim": magaza_teslim_kucuk,
        "arac_tipi": tasima.arac_tipi_tablosu(),
        "filo": tasima.filo_tablosu(),
        "surucu_kurali": tasima.surucu_kurali_tablosu(),
        "parsiyel_tarife": tasima.parsiyel_tarife_tablosu(),
    }


@pytest.fixture(scope="session")
def plan_lumoda_kucuk(teslimat_kucuk, girdi_kucuk, mesafe_kucuk, magaza_teslim_kucuk):
    from perakende_veri.lojistik.rota import lumoda_rota_plani

    return lumoda_rota_plani(teslimat_kucuk, girdi_kucuk.magaza, mesafe_kucuk, magaza_teslim_kucuk)


@pytest.fixture(scope="session")
def olcum_lumoda_yol0_kucuk(plan_lumoda_kucuk, tablolar_rota_kucuk):
    from perakende_veri.lojistik.gizli import gizli_gercek
    from perakende_veri.lojistik.rota import rota_olc_cekirdek

    return rota_olc_cekirdek(plan_lumoda_kucuk, tablolar_rota_kucuk, gizli_gercek(0))

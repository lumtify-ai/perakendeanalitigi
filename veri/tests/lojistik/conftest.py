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


# --- Depo (Gorev 7) ---------------------------------------------------------
@pytest.fixture(scope="session")
def lokasyon():
    from perakende_veri.lojistik.depo import depo_lokasyon_uret

    return depo_lokasyon_uret()


@pytest.fixture(scope="session")
def araliklar_kucuk(girdi_kucuk):
    from perakende_veri.lojistik.depo import yerlesim_araliklari

    return yerlesim_araliklari(girdi_kucuk.sezon)


@pytest.fixture(scope="session")
def aktif_kucuk(teslimat_satiri_kucuk, teslimat_kucuk, girdi_kucuk, araliklar_kucuk):
    from perakende_veri.lojistik.depo import aktif_urunler

    return aktif_urunler(teslimat_satiri_kucuk, teslimat_kucuk, girdi_kucuk.online_satis,
                         girdi_kucuk.online_iade, araliklar_kucuk)


@pytest.fixture(scope="session")
def yerlesim_kucuk(girdi_kucuk, aktif_kucuk, lokasyon):
    from perakende_veri.lojistik.depo import lumoda_yerlesim

    return lumoda_yerlesim(girdi_kucuk.urun, girdi_kucuk.sezon, aktif_kucuk, lokasyon)


@pytest.fixture(scope="session")
def teslimat_ciftleri_tam(girdi_tam, fizik_tam):
    from perakende_veri.lojistik.tasima import dugum_tablosu, mesafe_uret
    from perakende_veri.lojistik.teslimat import teslimat_uret

    return teslimat_uret(girdi_tam, fizik_tam, mesafe_uret(dugum_tablosu(girdi_tam.magaza)))


@pytest.fixture(scope="session")
def teslimat_tam(teslimat_ciftleri_tam):
    return teslimat_ciftleri_tam[0]


@pytest.fixture(scope="session")
def teslimat_satiri_tam(teslimat_ciftleri_tam):
    return teslimat_ciftleri_tam[1]


# --- Toplama (Gorev 8) ------------------------------------------------------
@pytest.fixture(scope="session")
def toplama_emri_kucuk(teslimat_kucuk, girdi_kucuk):
    from perakende_veri.lojistik.toplama import toplama_emri_uret

    return toplama_emri_uret(teslimat_kucuk, girdi_kucuk.online_satis)


@pytest.fixture(scope="session")
def toplama_satiri_kucuk(toplama_emri_kucuk, teslimat_satiri_kucuk, girdi_kucuk, yerlesim_kucuk):
    from perakende_veri.lojistik.toplama import toplama_satiri_uret

    return toplama_satiri_uret(toplama_emri_kucuk, teslimat_satiri_kucuk,
                               girdi_kucuk.online_satis, yerlesim_kucuk)


@pytest.fixture(scope="session")
def tablolar_toplama_kucuk(toplama_emri_kucuk, toplama_satiri_kucuk, lokasyon, fizik_kucuk,
                           yerlesim_kucuk):
    """`toplama_olc_cekirdek`'in okudugu yayimlanan tablolar (gelecekteki yayim adlariyla).
    `yerlesim` goz dogrulamasinin aralik istisnasi icindir (R31)."""
    from perakende_veri.lojistik import toplama

    return {
        "toplama_emri": toplama_emri_kucuk,
        "toplama_satiri": toplama_satiri_kucuk,
        "depo_lokasyon": lokasyon,
        "urun_fizik": fizik_kucuk,
        "toplayici": toplama.toplayici_tablosu(),
        "vardiya": toplama.vardiya_tablosu(),
        "yerlesim": yerlesim_kucuk,
    }


@pytest.fixture(scope="session")
def toplama_plani_kucuk(toplama_emri_kucuk, toplama_satiri_kucuk, lokasyon, fizik_kucuk):
    """Iki haftanin (2024-03-04 .. 03-17) emirleri ve 03-03 (pazar) emirleri icin Lumoda
    plani: 03-03 aksami son vardiyadan sonra dusen online emirler 03-04'un isidir. Son gun
    aksamina dusenler 03-18'e tasinir; olcum `gunler` ile iki haftayla sinirlanir."""
    from perakende_veri.lojistik.toplama import lumoda_toplama_plani

    e = toplama_emri_kucuk
    e = e[e.tarih.between("2024-03-03", "2024-03-17")]
    st = toplama_satiri_kucuk[toplama_satiri_kucuk.emir_id.isin(e.emir_id)]
    return lumoda_toplama_plani(e, st, lokasyon, fizik_kucuk)


@pytest.fixture(scope="session")
def olcum_toplama_kucuk(toplama_plani_kucuk, tablolar_toplama_kucuk):
    import pandas as pd

    from perakende_veri.lojistik.gizli import gizli_gercek
    from perakende_veri.lojistik.toplama import toplama_olc_cekirdek

    return toplama_olc_cekirdek(toplama_plani_kucuk, tablolar_toplama_kucuk, gizli_gercek(0),
                                gunler=pd.date_range("2024-03-04", "2024-03-17"))


# --- Iade (Gorev 9) ---------------------------------------------------------
@pytest.fixture(scope="session")
def iade_gelis_kucuk(girdi_kucuk):
    from perakende_veri.lojistik.iade import iade_gelis_uret

    return iade_gelis_uret(girdi_kucuk)


@pytest.fixture(scope="session")
def tablolar_iade_kucuk(iade_gelis_kucuk, fizik_kucuk, lokasyon, yerlesim_kucuk):
    """`iade_olc_cekirdek`'in okudugu yayimlanan tablolar (gelecekteki yayim adlariyla)."""
    from perakende_veri.lojistik.fizik import koli_tipi_tablosu

    return {
        "iade_gelis": iade_gelis_kucuk,
        "urun_fizik": fizik_kucuk,
        "koli_tipi": koli_tipi_tablosu(),
        "depo_lokasyon": lokasyon,
        "yerlesim": yerlesim_kucuk,
    }


@pytest.fixture(scope="session")
def iade_plani_kucuk(iade_gelis_kucuk, fizik_kucuk, lokasyon):
    from perakende_veri.lojistik.iade import lumoda_iade_plani

    return lumoda_iade_plani(iade_gelis_kucuk, fizik_kucuk, lokasyon)


@pytest.fixture(scope="session")
def iade_olcum_kucuk(iade_plani_kucuk, tablolar_iade_kucuk):
    from perakende_veri.lojistik.gizli import gizli_gercek
    from perakende_veri.lojistik.iade import iade_olc_cekirdek

    return iade_olc_cekirdek(iade_plani_kucuk, tablolar_iade_kucuk, gizli_gercek(0))


# --- Ag (Gorev 10) ----------------------------------------------------------
@pytest.fixture(scope="session")
def dugum_ag_kucuk(girdi_kucuk):
    from perakende_veri.lojistik.ag import aday_tesis_tablosu
    from perakende_veri.lojistik.tasima import dugum_tablosu

    return dugum_tablosu(girdi_kucuk.magaza, aday_tesis_tablosu())


@pytest.fixture(scope="session")
def mesafe_ag_kucuk(dugum_ag_kucuk):
    from perakende_veri.lojistik.tasima import mesafe_uret

    return mesafe_uret(dugum_ag_kucuk)


@pytest.fixture(scope="session")
def tablolar_ag_kucuk(tablolar_rota_kucuk, dugum_ag_kucuk, mesafe_ag_kucuk):
    """`ag_olc_cekirdek`'in okudugu yayimlanan tablolar: rota tablolari (dugum ve mesafe
    aday tesislerle) + `aday_tesis`, `ana_hat_tarifesi`."""
    from perakende_veri.lojistik.ag import aday_tesis_tablosu, ana_hat_tarifesi_uret

    aday = aday_tesis_tablosu()
    return {
        **tablolar_rota_kucuk,
        "dugum": dugum_ag_kucuk,
        "mesafe": mesafe_ag_kucuk,
        "aday_tesis": aday,
        "ana_hat_tarifesi": ana_hat_tarifesi_uret(mesafe_ag_kucuk, tablolar_rota_kucuk["arac_tipi"],
                                                  aday),
    }


# --- Katman (Gorev 11) ------------------------------------------------------
@pytest.fixture(scope="session")
def parmak_izi_once():
    """Katman kurulmadan once yayimlanan dosyalarin parmak izi."""
    from perakende_veri.lojistik.girdi import yayimlanan_parmak_izi

    return yayimlanan_parmak_izi()


@pytest.fixture(scope="session")
def katman_kucuk(parmak_izi_once):
    """`katmani_kur("kucuk")`: yayima giden tablolar (bellekte, yazilmadan once)."""
    from perakende_veri.lojistik.tablolar import katmani_kur

    return katmani_kur("kucuk")


@pytest.fixture(scope="session")
def katman_kucuk_dizin(katman_kucuk, tmp_path_factory):
    """KUCUK katman `yaz` ile gecici dizine yazilir (asla `veri/cikti/` altina degil)."""
    from perakende_veri.lojistik.uret import yaz

    dizin = tmp_path_factory.mktemp("lojistik_kucuk")
    yaz(katman_kucuk, dizin)
    return dizin


@pytest.fixture(scope="session")
def veri_kucuk(katman_kucuk_dizin):
    """Yazilan KUCUK katman `LojistikVeri.oku` ile geri okunur: seriler bunu gorur."""
    from perakende_veri.lojistik.olc import LojistikVeri

    return LojistikVeri.oku(katman_kucuk_dizin)


@pytest.fixture(scope="session")
def tablolar_kucuk(veri_kucuk):
    return veri_kucuk.tablolar


@pytest.fixture(scope="session")
def lumoda_planlari_kucuk(veri_kucuk):
    from perakende_veri.lojistik.olc import lumoda_planlari

    return lumoda_planlari(veri_kucuk)

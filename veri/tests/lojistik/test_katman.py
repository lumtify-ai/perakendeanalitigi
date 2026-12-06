"""Gorev 11: katman montaji, yayimlanan tablolar (beyaz liste) ve yazma."""

import duckdb
import pandas as pd
import pytest

from perakende_veri.lojistik.girdi import yayimlanan_parmak_izi
from perakende_veri.lojistik.gizli import GIZLI_ADLAR
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI, DUCKDB_ADI, GIRDI_CRM, GIRDI_V4
from perakende_veri.lojistik.tablolar import SUTUNLAR, TABLOLAR, katmani_kur
from perakende_veri.lojistik.uret import YALNIZ_PARQUET, main, yasak_hedef, yaz

BRIEF_TABLOLAR = (
    "urun_fizik", "koli_tipi", "palet_tipi", "teslimat", "magaza_akisi", "depo_bolge",
    "depo_lokasyon", "yerlesim", "toplama_emri", "toplama_satiri", "toplayici", "vardiya",
    "toplama_gerceklesen", "arac_tipi", "parsiyel_tarife", "filo", "surucu_kurali",
    "magaza_teslim", "dugum", "mesafe", "lumoda_rota", "lumoda_rota_durak",
    "lumoda_rota_maliyet", "aday_tesis", "ana_hat_tarifesi", "iade_gelis",
    "iade_isleme_gerceklesen",
)


# --- Veri gerektirmeyenler ---------------------------------------------------
def test_tablo_listesi():
    assert TABLOLAR == BRIEF_TABLOLAR
    assert tuple(SUTUNLAR) == TABLOLAR
    for ad, sut in SUTUNLAR.items():
        assert len(sut) == len(set(sut)), ad
        assert not (set(sut) & GIZLI_ADLAR), ad


def test_gerceklesen_carpan_yok():
    """Gerceklesen tablolar yalniz sonuc tasir (dakika, metre, TL, sayi); gizli carpan ya da
    carpani yayimlanan sabitlere tek bolmeyle veren alt kalem yok (rapor: R-sizinti)."""
    for ad in ("lumoda_rota_durak", "lumoda_rota_maliyet", "toplama_gerceklesen",
               "iade_isleme_gerceklesen"):
        for c in SUTUNLAR[ad]:
            assert not any(k in c for k in ("carpan", "hiz", "arama", "gurultu", "etki")), (ad, c)
    assert "bosaltma_dk" not in SUTUNLAR["lumoda_rota_durak"]
    for c in ("bosaltma_dk", "surus_dk", "mola_dk", "dinlenme_dk"):
        assert c not in SUTUNLAR["lumoda_rota_maliyet"]


def test_yasak_hedef_reddedilir(tmp_path):
    yasak = [GIRDI_V4.parent, GIRDI_CRM.parent, GIRDI_V4.parent / "alt", GIRDI_CRM.parent / "a" / "b",
             CIKTI_DIZINI.parent, GIRDI_V4]
    for h in yasak:
        assert yasak_hedef(h), h
        with pytest.raises(SystemExit):
            main(["--hedef", str(h)])
        with pytest.raises(ValueError):
            yaz({}, h)
    assert yasak_hedef(CIKTI_DIZINI) is None
    assert yasak_hedef(tmp_path) is None


# --- KUCUK katman -------------------------------------------------------------
@pytest.mark.veri
def test_sizinti_yok(tablolar_kucuk):
    assert tuple(tablolar_kucuk) == TABLOLAR
    for ad, df in tablolar_kucuk.items():
        assert tuple(df.columns) == SUTUNLAR[ad], ad
        assert not (set(df.columns) & GIZLI_ADLAR), ad
        assert len(df) > 0, ad


@pytest.mark.veri
def test_bellek_ve_dosya_ayni(katman_kucuk, tablolar_kucuk):
    """Parquet gidis-donusu tipleri korur: okunan tablo bellekteki tablonun aynisi."""
    for ad in TABLOLAR:
        pd.testing.assert_frame_equal(tablolar_kucuk[ad], katman_kucuk[ad], obj=ad)


@pytest.mark.veri
def test_onceki_gorevlerle_ayni(tablolar_kucuk, teslimat_kucuk, dugum_kucuk, dugum_ag_kucuk,
                                olcum_lumoda_yol0_kucuk, plan_lumoda_kucuk):
    """Yayimlanan `dugum` aday tesisleri de tasir; var olan dugum_no'lar degismez, bu yuzden
    Lumoda'nin rota olcumu aday dugumsuz tablolarla yapilan olcumun aynisidir."""
    t = tablolar_kucuk
    pd.testing.assert_frame_equal(t["teslimat"], teslimat_kucuk)
    pd.testing.assert_frame_equal(t["dugum"], dugum_ag_kucuk)
    n = len(dugum_kucuk)
    pd.testing.assert_frame_equal(t["dugum"].iloc[:n], dugum_kucuk)
    assert (t["dugum"].tip.iloc[n:] == "aday").all() and len(t["dugum"]) > n
    pd.testing.assert_frame_equal(t["lumoda_rota"], plan_lumoda_kucuk)
    o = olcum_lumoda_yol0_kucuk
    pd.testing.assert_frame_equal(t["lumoda_rota_maliyet"],
                                  o.sefer[list(SUTUNLAR["lumoda_rota_maliyet"])])
    pd.testing.assert_frame_equal(t["lumoda_rota_durak"],
                                  o.durak[list(SUTUNLAR["lumoda_rota_durak"])])
    # yol 0: Lumoda'nin her durağı yayimlanan varis gunune duser (spec §6)
    assert not t["lumoda_rota_durak"].gun_kaymasi.any()
    # sefer basina pencere ihlali, duraklarinkinin toplami
    d = t["lumoda_rota_durak"].groupby(["tarih", "rota_no"]).pencere_ihlali.sum()
    m = t["lumoda_rota_maliyet"].set_index(["tarih", "rota_no"]).pencere_ihlali_durak
    assert (d.reindex(m.index).to_numpy() == m.to_numpy()).all() and m.sum() > 0


@pytest.mark.veri
def test_duckdb_tablolari(katman_kucuk_dizin, tablolar_kucuk):
    con = duckdb.connect(str(katman_kucuk_dizin / DUCKDB_ADI), read_only=True)
    try:
        adlar = [r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables ORDER BY table_name").fetchall()]
        assert adlar == sorted(TABLOLAR)
        for ad in TABLOLAR:
            n = con.execute(f"SELECT count(*) FROM {ad}").fetchone()[0]
            assert n == len(tablolar_kucuk[ad]), ad
            tipler = dict(con.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_name = ? ORDER BY ordinal_position", [ad]).fetchall())
            assert tuple(tipler) == SUTUNLAR[ad], ad
            for c in tablolar_kucuk[ad].columns:
                if pd.api.types.is_datetime64_any_dtype(tablolar_kucuk[ad][c]):
                    assert tipler[c] == "DATE", (ad, c)
    finally:
        con.close()
    for ad in TABLOLAR:
        assert (katman_kucuk_dizin / "parquet" / f"{ad}.parquet").exists()
        assert (katman_kucuk_dizin / "csv" / f"{ad}.csv").exists() == (ad not in YALNIZ_PARQUET)


@pytest.fixture(scope="module")
def ikinci_kurulum(tmp_path_factory):
    """Bagimsiz ikinci `katmani_kur("kucuk")` + `yaz`; oncesi ve sonrasi parmak izi."""
    once = yayimlanan_parmak_izi()
    dizin = tmp_path_factory.mktemp("lojistik_kucuk_2")
    yaz(katmani_kur("kucuk"), dizin)
    return dizin, once, yayimlanan_parmak_izi()


@pytest.mark.veri
def test_belirlenimci_bayt(katman_kucuk_dizin, ikinci_kurulum):
    dizin, _, _ = ikinci_kurulum
    for ad in TABLOLAR:
        a = (katman_kucuk_dizin / "parquet" / f"{ad}.parquet").read_bytes()
        b = (dizin / "parquet" / f"{ad}.parquet").read_bytes()
        assert a == b, ad


@pytest.mark.veri
def test_yazma_yayimlanana_dokunmaz(ikinci_kurulum):
    _, once, sonra = ikinci_kurulum
    assert sonra == once

import numpy as np
import pytest

from perakende_veri.lojistik.fizik import (
    koli_tipi_tablosu,
    lumoda_kolile,
    palet_tipi_tablosu,
    urun_fizik_uret,
)
from perakende_veri.lojistik.sabitler import (
    ALT_KATEGORI_FIZIK,
    KOLI_TIPLERI,
    LUMODA_KOLI,
    PALET_BASINA_KOLI,
)

pytestmark = pytest.mark.veri


def test_kalin_urun_buyuk(girdi_tam, fizik_tam):
    m = (fizik_tam.merge(girdi_tam.urun[["urun_id", "alt_kategori"]])
         .groupby("alt_kategori").hacim_dm3.median())
    assert m["Mont"] > m["Kazak"] > m["Tişört"]
    assert m["Trençkot"] > m["Gömlek"]


def test_butun_alt_kategoriler(girdi_tam):
    assert set(girdi_tam.urun.alt_kategori) == set(ALT_KATEGORI_FIZIK)
    assert len(ALT_KATEGORI_FIZIK) == 17


def test_beden_buyudukce_artar(girdi_tam, fizik_tam):
    d = fizik_tam.merge(girdi_tam.urun[["urun_id", "option_id", "beden_sira"]])
    d = d.sort_values(["option_id", "beden_sira"])
    for sutun in ("hacim_dm3", "agirlik_kg"):
        fark = d.groupby("option_id")[sutun].diff()
        sira = d.groupby("option_id")["beden_sira"].diff()
        assert (fark[sira > 0] > 0).all()
    # orta beden carpani 1,0: STD tek bedenli option'da carpan yok
    assert len(fizik_tam) == len(girdi_tam.urun)
    assert fizik_tam.urun_id.is_unique


def test_beden_carpani_option_icinde_ortak(girdi_kucuk, fizik_kucuk):
    d = fizik_kucuk.merge(girdi_kucuk.urun[["urun_id", "option_id", "alt_kategori", "beden_sira"]])
    d["taban"] = d.alt_kategori.map(lambda a: ALT_KATEGORI_FIZIK[a][0])
    d["oran"] = d.hacim_dm3 / d.taban
    # ayni option'da agirlik/hacim orani sabit (ayni gurultu ve carpan)
    d["ag_oran"] = d.agirlik_kg / d.alt_kategori.map(lambda a: ALT_KATEGORI_FIZIK[a][1])
    assert np.allclose(d.oran, d.ag_oran, atol=0.01)  # 3 hane yuvarlama
    std = d[d.groupby("option_id").beden_sira.transform("nunique") == 1]
    assert std.oran.between(0.9 - 1e-3, 1.1 + 1e-3).all()


def test_belirlenimci(girdi_kucuk):
    u = girdi_kucuk.urun
    assert urun_fizik_uret(u).equals(urun_fizik_uret(u))
    # satir sirasindan bagimsiz
    assert urun_fizik_uret(u).equals(urun_fizik_uret(u.sample(frac=1, random_state=0)))


def test_tohum_degisir(girdi_kucuk):
    u = girdi_kucuk.urun
    assert not urun_fizik_uret(u, 1).equals(urun_fizik_uret(u, 2))


def test_tablolar():
    k = koli_tipi_tablosu()
    assert len(k) == 4 and LUMODA_KOLI in set(k.koli_tipi)
    assert (k.hacim_dm3 == k.en_cm * k.boy_cm * k.yukseklik_cm / 1000).all()
    assert len(palet_tipi_tablosu()) == 1
    assert PALET_BASINA_KOLI == 16


def test_lumoda_kolile():
    en, boy, yuk, max_kg, _ = KOLI_TIPLERI[LUMODA_KOLI]
    V = en * boy * yuk / 1000
    k, p = lumoda_kolile(np.array([0.0, V * 0.8, V * 0.8 + 0.1]), np.array([0.0, 1.0, 1.0]))
    assert list(k) == [0, 1, 2]
    assert list(p) == [0, 1, 1]
    k, _ = lumoda_kolile(np.array([1.0]), np.array([max_kg * 2.5]))
    assert k[0] == 3
    k, p = lumoda_kolile(np.array([V * 0.8 * (PALET_BASINA_KOLI + 1)]), np.array([1.0]))
    assert k[0] == PALET_BASINA_KOLI + 1 and p[0] == 2


def test_ortalama_adet_hacmi(girdi_kucuk, fizik_kucuk):
    # Depo cikisli sevkiyat agirlikli ortalama hacim/adet 1,5-4,5 dm3: katlanmis
    # giysi hacimleri (sabitler.py yorumu), tisort 1,3 / jean 3,2 / mont 9 dm3.
    s = girdi_kucuk.sevkiyat
    s = s[s.kaynak == "DEPO"].groupby("urun_id").adet.sum().rename("adet").reset_index()
    d = s.merge(fizik_kucuk, on="urun_id")
    ort = (d.hacim_dm3 * d.adet).sum() / d.adet.sum()
    assert 1.5 <= ort <= 4.5, ort

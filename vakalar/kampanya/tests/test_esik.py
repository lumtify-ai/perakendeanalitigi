import numpy as np
import pytest

from kampanya_plani import esik


def test_esikte_kagit_farki_sifirdir():
    for r, m in [(0.1, 0.36), (0.2, 0.37), (0.3, 0.39), (0.4, 0.4)]:
        e = esik.kar_esigi(r, m)
        assert esik.kagit_farki(1000.0, e, r, m) == pytest.approx(0.0, abs=1e-9)
        assert esik.kagit_farki(1000.0, e + 0.2, r, m) > 0
        assert esik.kagit_farki(1000.0, e - 0.2, r, m) < 0


def test_esik_elle():
    # ln(0,63 ÷ 0,43) ÷ −ln(0,8) = 0,3819 ÷ 0,2231
    assert esik.kar_esigi(0.2, 0.37) == pytest.approx(1.71, abs=0.01)


def test_esik_oranla_ve_maliyet_payiyla_artar():
    assert esik.kar_esigi(0.1, 0.37) < esik.kar_esigi(0.2, 0.37) < esik.kar_esigi(0.4, 0.37)
    assert esik.kar_esigi(0.2, 0.30) < esik.kar_esigi(0.2, 0.40)
    assert esik.kar_esigi(0.6, 0.40) == np.inf   # indirimli fiyat maliyete eşit: hiçbir esneklik kurtarmaz


def test_esneklik_birken_ciro_degismez():
    for r in (0.1, 0.3):
        assert esik.kat(r, esik.ciro_esigi()) * (1 - r) == pytest.approx(1.0)


def test_dizi_girdisi():
    e = esik.kar_esigi(0.2, np.array([0.3, 0.4]))
    assert e.shape == (2,) and e[0] < e[1]

"""Duyarlılık kuralı: tekrar sipariş, tedarikçinin sezonda artan kapasitesinden yer; beklenen yük atamada kapasiteye uyar."""

from types import SimpleNamespace

import numpy as np

from tedarikci_performans.kapasite import KapasiteliRPT, ata_yuklu


def kural(kalan, istek, moq=300):
    k = object.__new__(KapasiteliRPT)
    k.ic, k.karar = (lambda g: istek), np.array([True, True, True, False])
    k.ted, k.sezon, k.moq = np.array([0, 0, 1, 0]), np.zeros(4, dtype=int), np.array([moq, moq])
    k.kalan = np.array([kalan])
    return k


def test_kalan_kapasite_kadar_verilir_karar_disi_etkilenmez():
    k = kural([1505, 5000], {0: 1000, 1: 1000, 2: 1000, 3: 9999})
    assert k(SimpleNamespace()) == {0: 1000, 1: 500, 2: 1000, 3: 9999}
    assert k.kalan.tolist() == [[5, 4000]]


def test_en_az_siparisin_altinda_kalan_verilmez():
    assert kural([1200, 0], {0: 1000, 1: 1000, 2: 1000})(None) == {0: 1000}


def test_atama_beklenen_yuku_sigdirir():
    # Ucuz tedarikçi 1 iki ürünün ilk siparişini alır, ama tekrar siparişle yükü iki katıdır: yalnız biri sığar.
    c, bir = np.array([[1.0, 0.5], [1.0, 0.8]]), np.ones(2)
    kap, lum, z = np.array([10.0, 2.0]), np.zeros(2, dtype=int), np.zeros(2)
    assert ata_yuklu(c, bir, np.array([[1.0, 1.0], [1.0, 1.0]]), z, kap, lum).tolist() == [1, 1]
    assert ata_yuklu(c, bir, np.array([[1.0, 2.0], [1.0, 2.0]]), z, kap, lum).tolist() == [1, 0]

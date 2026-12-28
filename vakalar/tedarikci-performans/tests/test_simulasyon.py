"""Ortak şans, sabit etiket (KÜÇÜK dünya; motor koşmaz)."""

import numpy as np
import pytest
from perakende_veri.v4.tedarik import teslim_sapmasi
from tedarikci_performans import simulasyon as sim


@pytest.fixture(scope="module")
def lum():
    return sim.dunya(None, 1, "kucuk")


def _ilk(w):
    return {x["option"]: (x["gerceklesen_gun"], x["adetler"].tolist(), np.asarray(x["hatali"]).tolist()) for x in w.ilk_siparisler}


def test_tek_option_otekileri_oynatmaz(lum):
    k = np.flatnonzero(sim.karar_optionlari(lum))
    a = lum.tedarikci_idx.copy()
    o = k[0]
    a[o] = (a[o] + 7) % 18
    w = sim.dunya(a, 1, "kucuk")
    x, y = _ilk(lum), _ilk(w)
    # Aynı sezonda kapasiteyi paylaşanların adedi değişebilir; teslim günü hiç değişmez.
    assert all(x[i][0] == y[i][0] for i in x if i != o)
    h = np.arange(len(a)) != o
    assert (w.sapma_rpt[h] == lum.sapma_rpt[h]).all() and (w.sapma_surekli == lum.sapma_surekli).all()
    assert (w.optionlar["liste_fiyati"] == lum.optionlar["liste_fiyati"]).all()
    assert w.optionlar["alis_fiyati"][o] != lum.optionlar["alis_fiyati"][o]


def test_karar_disi_degisemez(lum):
    a = lum.tedarikci_idx.copy()
    o = np.flatnonzero(~sim.karar_optionlari(lum))[0]
    a[o] = (a[o] + 1) % 18
    with pytest.raises(ValueError):
        sim.dunya(a, 0, "kucuk")


def test_sapma_dagilimi_uretecinki(lum):
    r, n = np.random.default_rng(5), 40_000
    for t in (0, 3, 10, 14, 16):
        a = sim.sapma(lum.gizli_tedarikci, np.array([t]), r.random((1, n)))[0]
        b = teslim_sapmasi(r, lum.gizli_tedarikci, np.array([t]), n)[0]
        g = np.arange(-3, 22)
        assert np.abs((a[:, None] == g).mean(0) - (b[:, None] == g).mean(0)).max() < 0.012


def test_yollar_farkli_kollar_ayni(lum):
    y = _ilk(sim.dunya(None, 2, "kucuk"))
    k = np.flatnonzero(sim.karar_optionlari(lum))
    assert any(y[o][0] != _ilk(lum)[o][0] for o in k)

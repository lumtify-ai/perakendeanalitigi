import numpy as np
import pytest
from acma_kapama import acilis, tahmin
from acma_kapama import sabitler as sb
from acma_kapama import simulasyon as sim
from perakende_veri.v4.politika import lumoda_replenishment
from yardimci import gorunum


@pytest.fixture(scope="module")
def an(w):
    return gorunum(w, "M037")


def test_acgozlu():
    """1. satır (30 + 40 = 70) başlar; kalan ihtiyaç [30, 5]: 2. satır 30 + 2 = 32, 0. satır 30 verebilir."""
    fazla = np.array([[60, 0], [30, 40], [55, 2]])
    ihtiyac = np.array([60, 45])
    np.testing.assert_array_equal(acilis.acgozlu(fazla, ihtiyac, 50), [[0, 0], [30, 40], [0, 0]])
    np.testing.assert_array_equal(acilis.acgozlu(fazla, ihtiyac, 25), [[0, 0], [30, 40], [30, 2]])
    assert acilis.acgozlu(fazla, ihtiyac, 1000).sum() == 0


@pytest.mark.parametrize("politika", [acilis.BenzerDepo(), acilis.Kural(rota_esigi=5), acilis.Opt()])
def test_kaynaklar_yeter_hedef_yeni_magaza(an, politika):
    g, m = an
    w = g.dunya
    t = politika(g, m)
    assert len(t.adet) and (t.hedef == m).all() and (t.adet > 0).all()
    for v in np.unique(t.kaynak):
        k = t.kaynak == v
        verilen = np.bincount(t.sku[k], weights=t.adet[k], minlength=len(w.urunler))
        if v < 0:
            assert (verilen <= g.depo).all()
        else:
            c = np.flatnonzero((w.hucre_magaza == v) & ~w.hucre_outlet_akisi)
            stok = np.bincount(w.hucre_sku[c], weights=g.magaza_stok[c], minlength=len(w.urunler))
            assert (verilen <= stok).all()
            assert w.optionlar["sezonluk"].to_numpy()[w.sku_option[t.sku[k]]].all()


def test_kural_vericiyi_korur_ve_ihtiyaci_asmaz(an):
    g, m = an
    w = g.dunya
    t = acilis.Kural(rota_esigi=5)(g, m)
    c = tahmin.acilis_hucreleri(w, m)
    a = tahmin.acilis_gunu(w, m)
    gelen = np.bincount(t.sku, weights=t.adet, minlength=len(w.urunler))[w.hucre_sku[c]]
    gerek = np.rint(tahmin.ihtiyac(g, m, c, a, a + sb.UFUK))
    s = acilis.sezonluk_hucre(w, c)
    assert (gelen[s] <= gerek[s]).all()
    vericiler = np.unique(t.kaynak[t.kaynak >= 0])
    assert vericiler.size
    for v in vericiler:
        k = t.kaynak == v
        assert t.adet[k].sum() >= 5
        cv = np.flatnonzero((w.hucre_magaza == v) & ~w.hucre_outlet_akisi)
        kalan = g.magaza_stok[cv] - np.bincount(t.sku[k], weights=t.adet[k], minlength=len(w.urunler))[w.hucre_sku[cv]]
        verdi = np.isin(w.hucre_sku[cv], t.sku[k])
        assert (kalan[verdi] + 1e-6 >= tahmin.ileri(g, cv, g.gun, g.gun + sb.UFUK)[verdi]).all()


def test_rezerv_depo_payini_kapatir(w):
    m = sim.magaza_indisi(w, "M037")
    a = tahmin.acilis_gunu(w, m)
    karar = sim.karar_gunu(w, sb.OLAYLAR["M037"])
    pzt = a - 12
    pzt -= (w.takvim["tarih"].iloc[pzt]).dayofweek
    g, _ = gorunum(w, "M037", gun=int(pzt))
    r = acilis.Rezerv(m, karar)
    pay = r.pay(g)
    assert pay.sum() > 0 and (pay <= g.depo).all()
    istek, lum = r.replenishment(g), lumoda_replenishment(g)
    assert (istek <= lum).all() and (istek < lum).any()
    toplam = np.bincount(w.hucre_sku, weights=istek, minlength=len(w.urunler))
    assert (toplam <= g.depo - pay).all()
    np.testing.assert_array_equal(acilis.Rezerv(m, g.gun + 7).replenishment(g), lum)

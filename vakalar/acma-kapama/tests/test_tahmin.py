import numpy as np
import pytest
from acma_kapama import tahmin
from yardimci import degistir, gorunum


@pytest.fixture(scope="module")
def an(w):
    return gorunum(w, "M037")


def _dolu_option(g, m):
    """En az iki bedeni olan, hızı bilinen bir option'ın hücreleri (mağaza `m`)."""
    w = g.dunya
    c = np.flatnonzero((w.hucre_magaza == m) & ~w.hucre_outlet_akisi)
    v, bilinir = tahmin.hiz(g, c)
    o = next(o for o in np.flatnonzero(bilinir & (v > 0)) if (w.hucre_option[c] == o).sum() >= 2)
    return c, o, c[w.hucre_option[c] == o]


def test_hiz_stoksuz_gunu_saymaz(an):
    """Bütün bedenler 14 gün rafta, 14 gün yok; 14 adet satış → günde 1 (0,5 değil). Yarısı eksik bedende de aynı."""
    g, m = an
    c, o, ho = _dolu_option(g, tahmin.benzer(g, m))
    stoklu, satis = g.stoklu_gecmisi.copy(), g.satis_28.copy()
    stoklu[g.gun - 28:g.gun, ho] = False
    stoklu[g.gun - 14:g.gun, ho] = True
    satis[ho] = 0
    satis[ho[0]] = 14
    v, bilinir = tahmin.hiz(degistir(g, stoklu_gecmisi=stoklu, satis_28=satis), c)
    assert bilinir[o] and v[o] == pytest.approx(1.0)
    stoklu[g.gun - 28:g.gun, ho] = False
    v, bilinir = tahmin.hiz(degistir(g, stoklu_gecmisi=stoklu, satis_28=satis), c)
    assert not bilinir[o] and v[o] == 0


def test_ileri_hiz_carpi_plan_buyumesi(an):
    g, m = an
    w = g.dunya
    b = tahmin.benzer(g, m)
    c, o, ho = _dolu_option(g, b)
    v, _ = tahmin.hiz(g, c)
    gel = w.ileri_plan(g.gun, 56)[ho].sum()
    gec = w.ileri_plan(g.gun - 28, 28)[ho].sum()
    t = tahmin.ileri(g, c, g.gun, g.gun + 56)[np.isin(c, ho)]
    assert t.sum() == pytest.approx(v[o] * 28 * gel / gec)
    np.testing.assert_allclose(t / t.sum(), w.sku_beden_payi[w.hucre_sku[ho]], atol=1e-9)
    assert tahmin.ileri(g, c, g.gun, g.gun).sum() == 0


def test_benzer_ayni_tipte_acik_ve_kendisi_degil(an):
    g, m = an
    b = tahmin.benzer(g, m)
    mag = g.dunya.magazalar
    assert b != m and mag["tip"].iloc[b] == mag["tip"].iloc[m] and g.acik_magaza[b] and not g.kapanacak[b]


def test_ihtiyac_yeni_magazanin_hucreleri(an):
    g, m = an
    w = g.dunya
    c = tahmin.acilis_hucreleri(w, m)
    a = tahmin.acilis_gunu(w, m)
    t = tahmin.ihtiyac(g, m, c, a, a + 28)
    assert (w.hucre_magaza[c] == m).all() and (t >= 0).all() and t.sum() > 0
    assert tahmin.ihtiyac(g, m, c, a, a + 56).sum() > t.sum()

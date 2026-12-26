import numpy as np
import pytest
from acma_kapama import kapanis, tahmin
from acma_kapama import sabitler as sb
from acma_kapama import simulasyon as sim
from perakende_veri.v4.politika import lumoda_replenishment
from yardimci import gorunum


def _sku_topla(w, t, maske):
    return np.bincount(t.sku[maske], weights=t.adet[maske], minlength=len(w.urunler))


@pytest.fixture(scope="module", params=["M077", "M006", "M005"])
def an(w, request):
    return gorunum(w, request.param)


@pytest.mark.parametrize("politika", [kapanis.Dagit(rota_esigi=5), kapanis.DagitOpt()])
def test_her_adet_bir_hedefe(an, politika):
    g, m = an
    w = g.dunya
    t = politika(g, m)
    c = np.flatnonzero(w.hucre_magaza == m)
    raf = np.bincount(w.hucre_sku[c], weights=g.magaza_stok[c], minlength=len(w.urunler))
    assert (t.kaynak == m).all() and (t.hedef != m).all()
    np.testing.assert_array_equal(_sku_topla(w, t, np.ones(len(t.sku), bool)), raf)
    devamli = ~w.optionlar["sezonluk"].to_numpy(dtype=bool)[w.sku_option[t.sku]]
    assert (t.hedef[devamli] == -1).all()
    acik = np.append(np.asarray(g.acik_magaza) & ~np.asarray(g.kapanacak), True)
    assert acik[t.hedef].all()


def test_kural_alicinin_ihtiyacini_asmaz_tekleme_kurali(an):
    g, m = an
    w = g.dunya
    t = kapanis.Dagit(rota_esigi=5)(g, m)
    tip = w.magazalar["tip"].to_numpy()
    kalan_gun = w.optionlar["cikis_gun"].to_numpy()[w.sku_option[t.sku]] - g.gun
    for r in np.unique(t.hedef[t.hedef >= 0]):
        v = t.hedef == r
        if tip[r] == "Outlet":
            assert (kalan_gun[v] <= sb.TEKLEME_OUTLET_GUN).all()
            continue
        assert t.adet[v].sum() >= 5
        c = np.flatnonzero((w.hucre_magaza == r) & ~w.hucre_outlet_akisi)
        sonra = (g.magaza_stok + g.yolda)[c] + _sku_topla(w, t, v)[w.hucre_sku[c]]
        aldi = np.isin(w.hucre_sku[c], t.sku[v])
        assert (sonra[aldi] <= tahmin.ileri(g, c, g.gun, g.gun + sb.UFUK)[aldi] + 1e-6).all()


def test_replenishment_kipleri(w):
    olay = sb.OLAYLAR["M006"]
    m = sim.magaza_indisi(w, "M006")
    gun = tahmin.kapanis_gunu(w, m) - 14
    gun -= w.takvim["tarih"].iloc[gun].dayofweek
    g, _ = gorunum(w, "M006", gun=int(gun))
    lum = lumoda_replenishment(g)
    kes = kapanis.Replenishment("kes", m)(g)
    azalt = kapanis.Replenishment("azalt", m)(g)
    benim = w.hucre_magaza == m
    assert lum[benim].sum() > 0 and kes[benim].sum() == 0
    assert (azalt[benim] <= lum[benim]).all() and azalt[benim].sum() < lum[benim].sum()
    np.testing.assert_array_equal(kes[~benim], lum[~benim])
    np.testing.assert_array_equal(azalt[~benim], lum[~benim])
    karar = sim.karar_gunu(w, olay)
    once, _ = gorunum(w, "M006", gun=int(karar - 1 - w.takvim["tarih"].iloc[karar - 1].dayofweek))
    np.testing.assert_array_equal(kapanis.Replenishment("kes", m)(once), lumoda_replenishment(once))

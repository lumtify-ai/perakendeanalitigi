"""Gizli gercek: ortak rastgele sayi, yol farki, belirlenimcilik, makul araliklar."""

import numpy as np
import pytest

from perakende_veri.lojistik import gizli
from perakende_veri.lojistik.gizli import GIZLI_ADLAR, gizli_gercek
from perakende_veri.lojistik.sabitler import KIVRIM


def _b(n, ad="Marmara"):
    return np.array([ad] * n, dtype=object)


def test_ortak_rastgele_sayi():  # Review Focus 3
    g = gizli_gercek(1)
    a = g.trafik_carpani(np.array([10, 10]), np.array([300, 300]), np.array([0, 0]),
                         np.array([5, 5]), _b(2))
    b2 = g.trafik_carpani(np.array([10]), np.array([300]), np.array([0]), np.array([5]), _b(1))
    assert a[0] == a[1] == b2[0]
    # baska kesimlerle karisik cagri da ayni degeri verir
    c = g.trafik_carpani(np.array([3, 10, 7]), np.array([300, 300, 60]), np.array([2, 0, 1]),
                         np.array([9, 5, 4]), _b(3))
    assert c[1] == b2[0]
    # kesim yonlu (R17): ters yon ayri cekilistir, ama o da kararli (plandan bagimsiz)
    r = g.trafik_carpani(np.array([10]), np.array([300]), np.array([5]), np.array([0]), _b(1))
    r2 = g.trafik_carpani(np.array([10, 4]), np.array([300, 90]), np.array([5, 1]),
                          np.array([0, 2]), _b(2))
    assert r[0] != b2[0] and r2[0] == r[0]
    m = g.bosaltma_carpani(np.array([4, 4, 9]), np.array([7, 7, 3]))
    m1 = g.bosaltma_carpani(np.array([4]), np.array([7]))
    assert m[0] == m[1] == m1[0]
    t = g.toplayici_hizi(np.array([5, 5]), np.array([3, 3]), np.array([100, 100]))
    t1 = g.toplayici_hizi(np.array([5]), np.array([3]), np.array([100]))
    assert t[0] == t[1] == t1[0]
    s1 = g.arama_sn(np.array([2, 2]), np.array([5, 5]), np.array([77, 77]))
    s2 = g.arama_sn(np.array([2]), np.array([5]), np.array([77]))
    assert s1[0] == s1[1] == s2[0]


def test_yollar_farkli():
    g0, g1 = gizli_gercek(0), gizli_gercek(1)
    gun = np.arange(40)
    args = (gun, np.full(40, 480), np.zeros(40, int), np.full(40, 5), _b(40))
    a, b = g0.trafik_carpani(*args), g1.trafik_carpani(*args)
    assert not np.allclose(a, b)
    # yuzey ayni: gurultu ortalamasi cikarilinca ortak yapi (hafta gunu deseni) korunur
    la, lb = np.log(a), np.log(b)
    assert abs(la.mean() - lb.mean()) < 0.05
    assert not np.allclose(g0.bosaltma_carpani(gun, np.full(40, 3)),
                           g1.bosaltma_carpani(gun, np.full(40, 3)))
    assert not np.allclose(g0.toplayici_hizi(gun, np.full(40, 3), np.full(40, 60)),
                           g1.toplayici_hizi(gun, np.full(40, 3), np.full(40, 60)))
    assert g0.yuzey_imzasi() == g1.yuzey_imzasi()


def test_belirlenimci():
    a, b = gizli_gercek(2), gizli_gercek(2)
    assert a is b
    gun = np.arange(20)
    x = a.trafik_carpani(gun, np.full(20, 500), gun % 5, gun % 7 + 6, _b(20, "Ege"))
    gizli_gercek.cache_clear()
    y = gizli_gercek(2).trafik_carpani(gun, np.full(20, 500), gun % 5, gun % 7 + 6, _b(20, "Ege"))
    assert np.array_equal(x, y)
    with pytest.raises(Exception):
        a.yol = 3  # frozen


def test_makul_araliklar():
    g = gizli_gercek(0)
    n = 2000
    rng = np.random.default_rng(1)
    gun = rng.integers(0, 1090, n)
    for bolge in KIVRIM:
        k = g.trafik_carpani(gun, rng.integers(0, 1440, n), rng.integers(0, 30, n),
                             rng.integers(30, 90, n), _b(n, bolge))
        assert k.min() >= 0.8 and k.max() <= 2.0
    # Istanbul: sabah zirvesi (07-09) gece yarisindan buyuk (ayni gun/kesimler)
    ks = rng.integers(0, 30, n)
    hs = rng.integers(30, 90, n)
    gece = g.trafik_carpani(gun, np.full(n, 0), ks, hs, _b(n)).mean()
    sabah = g.trafik_carpani(gun, np.full(n, 8 * 60), ks, hs, _b(n)).mean()
    assert sabah > gece * 1.2
    # toplayici hizi
    tn = np.arange(256)
    h = g.toplayici_hizi(np.full(256, 400), tn, np.full(256, 240))
    assert 0.9 <= h.mean() <= 1.1
    assert h.min() >= 0.65 and h.max() <= 1.30
    # bosaltma
    b = g.bosaltma_carpani(gun, rng.integers(1, 90, n))
    assert 0.9 < b.mean() < 1.15 and b.min() > 0.5 and b.max() < 2.0
    # arama: seviyeye gore artar, birkac sn ~ 20 sn
    lok = rng.integers(0, 32768, n)
    ort = [g.arama_sn(np.full(n, s), gun, lok).mean() for s in (1, 2, 3, 4, 5)]
    assert all(x < y for x, y in zip(ort, ort[1:]))
    assert 2 <= ort[0] and ort[-1] <= 25
    # sikisiklik: bir kisi 1, kalabalik azalir
    s = g.sikisiklik_carpani(np.array([1, 5, 20, 60]))
    assert s[0] == 1.0 and np.all(np.diff(s) < 0) and s[-1] >= 0.4
    # iade
    ay, ko = g.iade_hizi(gun[:64], np.arange(64))
    assert 15 <= ay.mean() <= 45 and 3 <= ko.mean() <= 12 and ay.min() > 0 and ko.min() > 0


def test_yorgunluk_ve_ogrenme():
    g = gizli_gercek(0)
    gun = np.full(3, 900)
    h = g.toplayici_hizi(gun, np.full(3, 5), np.array([0, 240, 480]))
    assert h[0] > h[1] > h[2]


def test_gecersiz_anahtar_hata():
    g = gizli_gercek(0)
    with pytest.raises(ValueError):
        g.bosaltma_carpani(np.array([1]), np.array([gizli.MAX_DUGUM]))
    with pytest.raises(ValueError):
        g.trafik_carpani(np.array([1]), np.array([0]), np.array([0]), np.array([1]), _b(1, "Mars"))
    with pytest.raises(ValueError):
        g.toplayici_hizi(np.array([1]), np.array([gizli.MAX_TOPLAYICI]), np.array([0]))
    with pytest.raises(ValueError):
        g.arama_sn(np.array([1]), np.array([1]), np.array([gizli.MAX_LOKASYON]))
    with pytest.raises(ValueError):
        g.iade_hizi(np.array([1]), np.array([gizli.MAX_ISCI]))
    with pytest.raises(ValueError):
        g.trafik_carpani(np.array([-1]), np.array([0]), np.array([0]), np.array([1]), _b(1))


def test_gizli_adlar():
    assert isinstance(GIZLI_ADLAR, frozenset)
    for ad in ("trafik_carpani", "bosaltma_carpani", "toplayici_hizi", "arama_sn",
               "sikisiklik_carpani", "ayiklama_sn", "koliye_koyma_sn"):
        assert ad in GIZLI_ADLAR


# --- R4: gunluk gruplama (her gunun satirlari bir kez gezilir) ---------------
def _gunluk_ara_eski(onbellekli, yol, tohum, gun, tasiyici):
    """Eski (gun basina tum girdiyi maskeleyen) uygulama; denklik testi icin."""
    for g in np.unique(gun):
        tasiyici(int(g), gun == g, onbellekli(yol, tohum, int(g)))


def _hepsi(g, n=3000, tohum=11):
    rng = np.random.default_rng(tohum)
    gun = rng.integers(0, 60, n)
    bolge = np.array(list(KIVRIM), dtype=object)[rng.integers(0, len(KIVRIM), n)]
    return (
        g.trafik_carpani(gun, rng.integers(0, 3000, n), rng.integers(0, 40, n),
                         rng.integers(40, 128, n), bolge),
        g.bosaltma_carpani(gun, rng.integers(0, 128, n)),
        g.toplayici_hizi(gun, rng.integers(0, 256, n), rng.integers(0, 600, n)),
        g.arama_sn(rng.integers(1, 5, n), gun, rng.integers(0, 32768, n)),
        *g.iade_hizi(gun, rng.integers(0, 64, n)),
    )


def test_gunluk_gruplama_eskiyle_ayni(monkeypatch):
    g = gizli_gercek(3)
    yeni = _hepsi(g)
    monkeypatch.setattr(gizli, "_gunluk_ara", _gunluk_ara_eski)
    eski = _hepsi(g)
    for a, b in zip(yeni, eski):
        assert np.array_equal(a, b)


def test_gunluk_gruplama_gun_basina_bir_kez():
    gun = np.array([5, 2, 5, 9, 2, 2, 5])
    cagri = []
    gizli._gunluk_ara(lambda y, t, g: g, 0, 0, gun,
                      lambda g, m, dz: cagri.append((g, np.flatnonzero(_maske(m, len(gun))))))
    assert [c[0] for c in cagri] == [2, 5, 9]
    assert [list(c[1]) for c in cagri] == [[1, 4, 5], [0, 2, 6], [3]]


def _maske(m, n):
    x = np.zeros(n, bool)
    x[m] = True
    return x


def test_onbellek_salt_okunur():
    g = gizli_gercek(0)
    g.arama_sn(np.array([1]), np.array([7]), np.array([3]))  # onbellegi doldurur
    for f in (gizli._trafik_z, gizli._bosaltma_z, gizli._arama_z, gizli._toplayici_gunluk,
              gizli._iade_gunluk):
        assert not f(0, g.tohum, 7).flags.writeable
    for x in (*gizli._toplayici_kalici(0, g.tohum), gizli._isci_kalici(0, g.tohum)):
        assert not x.flags.writeable

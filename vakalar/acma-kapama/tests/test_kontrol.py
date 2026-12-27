import numpy as np
from acma_kapama import doluluk, eniyi, kontrol
from test_eniyi import _amac


def _ornek(rng):
    kazanc = -np.sort(-rng.uniform(0, 100, (3, 4, 3)), axis=2)
    kayip = np.sort(rng.uniform(0, 60, (3, 4, 3)), axis=2)
    kayip[1, 0, 1:] = np.inf
    return kazanc, kayip, rng.uniform(0, 10, 4)


def test_rota_bedavaysa_siralama_en_iyidir():
    rng = np.random.default_rng(5)
    for _ in range(20):
        kazanc, kayip, birim = _ornek(rng)
        rota = np.zeros((3, 3))
        a, b = (f(kazanc, kayip, rota, birim) for f in (kontrol.yayarak, eniyi.coz))
        assert abs(_amac(a, kazanc, kayip, rota, birim) - _amac(b, kazanc, kayip, rota, birim)) < 1e-6


def test_rota_pahaliyken_gecerli_ve_programi_gecemez():
    rng = np.random.default_rng(6)
    for _ in range(20):
        kazanc, kayip, birim = _ornek(rng)
        rota = rng.uniform(20, 120, (3, 3))
        x = kontrol.yayarak(kazanc, kayip, rota, birim)
        assert x.sum(axis=(0, 1)).max() <= 9 and x.sum(axis=0).max() <= 3 and x[1, :, 0].sum() <= 1
        a, b = (_amac(y, kazanc, kayip, rota, birim) for y in (x, eniyi.coz(kazanc, kayip, rota, birim)))
        assert -1e-9 <= a <= b + 1e-2


def test_doluluk_siniri_tutar_ve_genisken_siralamayla_aynidir():
    rng = np.random.default_rng(7)
    for _ in range(20):
        kazanc, kayip, birim = _ornek(rng)
        kazanc, rota = kazanc[:1], rng.uniform(5, 60, (3, 1))
        assert doluluk.sinirli(4)(kazanc, kayip, rota, birim).sum() <= 4
        x = doluluk.sinirli(10**6)(kazanc, kayip, rota, birim)
        np.testing.assert_array_equal(x, kontrol.yayarak(kazanc, kayip, rota, birim))

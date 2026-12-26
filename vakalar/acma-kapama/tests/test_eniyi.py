import itertools

import numpy as np
from acma_kapama import eniyi


def test_deger_azalir_ve_sinirlari():
    v = eniyi.deger([100.0, 100.0], [2.0, 0.0], [1.0, 3.0], [0, 0], 6)
    assert (np.diff(v, axis=1) <= 1e-12).all()
    assert (v[1] <= 70.0 + 1e-9).all()          # indirimden önce talep yoksa en çok %70'i
    np.testing.assert_allclose(eniyi.deger([100.0], [2.0], [1.0], [2], 4)[0], v[0, 2:6])


def _amac(x, kazanc, kayip, rota, birim):
    V, R, S = x.shape
    t = -(x.sum(axis=(0, 1)) * birim).sum() - (rota * (x.sum(axis=2) > 0)).sum()
    for r in range(R):
        for s in range(S):
            t += kazanc[r, s, :x[:, r, s].sum()].sum()
    for v in range(V):
        for s in range(S):
            t -= kayip[v, s, :x[v, :, s].sum()].sum()
    return t


def test_kaba_kuvvetle_ayni():
    """2 verici × 2 alıcı × 2 SKU, SKU başına en çok 2 adet: bütün dağıtımlar sayılır."""
    rng = np.random.default_rng(3)
    for _ in range(8):
        kazanc = -np.sort(-rng.uniform(0, 100, (2, 2, 2)), axis=2)
        kayip = np.sort(rng.uniform(0, 60, (2, 2, 2)), axis=2)
        kayip[1, 0, 1] = np.inf
        rota, birim = rng.uniform(0, 60, (2, 2)), rng.uniform(0, 10, 2)
        en_iyi = 0.0
        for t in itertools.product(range(3), repeat=8):
            x = np.array(t).reshape(2, 2, 2)
            if x.sum(axis=0).max() <= 2 and x.sum(axis=1).max() <= 2:
                en_iyi = max(en_iyi, _amac(x, kazanc, kayip, rota, birim))
        x = eniyi.coz(kazanc, kayip, rota, birim)
        assert abs(_amac(x, kazanc, kayip, rota, birim) - en_iyi) < 1e-6


def test_rota_pahaliysa_bos():
    assert eniyi.coz(np.full((1, 1, 1), 50.0), np.zeros((1, 1, 1)), np.array([[60.0]]), np.zeros(1)).sum() == 0

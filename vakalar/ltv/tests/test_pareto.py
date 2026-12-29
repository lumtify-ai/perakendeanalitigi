"""Klasik model: bilinen parametreyle üretilen müşteride kalibrasyon, sayısal integralle eşitlik."""

import numpy as np
import pytest
from scipy.integrate import dblquad
from scipy.stats import gamma

from ltv import pareto

PAR = np.log([1.2, 4.0, 0.9, 12.0])


def uret(n, ufuk, tohum=3):
    r = np.random.default_rng(tohum)
    lam, mu = r.gamma(1.2, 1 / 4.0, n), r.gamma(.9, 1 / 12.0, n)
    omur, sure = r.exponential(1 / mu), r.uniform(1, 12, n)
    x, son, gel = np.zeros(n), np.zeros(n), np.zeros(n, bool)
    for i in range(n):
        t = 0.0
        while True:
            t += r.exponential(1 / lam[i])
            if t > min(omur[i], sure[i] + ufuk):
                break
            if t <= sure[i]:
                x[i] += 1
                son[i] = t
            else:
                gel[i] = True
    return x, son, sure, ~gel, omur > sure


def test_olasilik_sayisal_integralle_ayni():
    x, son, sure, H = 3, 5.0, 9.0, 12.0
    on = lambda m, l: gamma.pdf(l, 1.2, scale=1 / 4) * gamma.pdf(m, .9, scale=1 / 12) * l ** x
    sag = lambda m, l: on(m, l) * l / (l + m) * np.exp(-(l + m) * sure) + on(m, l) * m / (l + m) * np.exp(-(l + m) * sure)
    olu = lambda m, l: on(m, l) * m / (l + m) * (np.exp(-(l + m) * son) - np.exp(-(l + m) * sure))
    hic = lambda m, l: sag(m, l) * (m / (l + m) + l / (l + m) * np.exp(-(l + m) * H))
    S, O, Y = (dblquad(f, 0, 6, 0, 3, epsabs=1e-9)[0] for f in (sag, olu, hic))
    yok, hayatta = pareto.gelmeme(PAR, [x], [son], [sure], H)
    assert hayatta[0] == pytest.approx(S / (S + O), abs=.01)
    assert yok[0] == pytest.approx((O + Y) / (S + O), abs=.01)


def test_bilinen_parametrede_kalibre():
    x, son, sure, gelmedi, sag = uret(20_000, 12.0)
    par = pareto.ogren(x, son, sure)
    p, h = pareto.gelmeme(par, x, son, sure, 12.0)
    assert p.mean() == pytest.approx(gelmedi.mean(), abs=.015)
    assert h.mean() == pytest.approx(sag.mean(), abs=.03)
    for k in range(5):
        i = (p >= np.quantile(p, k / 5)) & (p <= np.quantile(p, (k + 1) / 5))
        assert p[i].mean() == pytest.approx(gelmedi[i].mean(), abs=.035)


def test_sik_gelenin_sessizligi_daha_agir():
    """Aynı sessizlik: sık gelende bırakmış olma olasılığı daha yüksek."""
    _, h = pareto.gelmeme(PAR, [10, 1], [5.5, 5.5], [12, 12], 12.0)
    assert h[0] < h[1]


def test_ziyaret_beklentisi_benzetimle_ayni():
    r = np.random.default_rng(5)
    n = 40_000
    lam, mu = r.gamma(1.2, 1 / 4.0, n), r.gamma(.9, 1 / 12.0, n)
    omur = r.exponential(1 / mu)
    x, sonra = np.zeros(n), np.zeros(n)
    son = np.zeros(n)
    for i in range(n):
        t = 0.0
        while (t := t + r.exponential(1 / lam[i])) <= min(omur[i], 24.0):
            if t <= 12:
                x[i], son[i] = x[i] + 1, t
            else:
                sonra[i] += 1
    b = pareto.ziyaret_beklentisi(PAR, x, son, np.full(n, 12.0), 12.0)
    assert b.mean() == pytest.approx(sonra.mean(), rel=.03)
    for a in (x == 0, (x > 0) & (x <= 3), x > 3):
        assert b[a].mean() == pytest.approx(sonra[a].mean(), rel=.06)

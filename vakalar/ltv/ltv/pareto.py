"""Klasik müşteri modeli (Pareto/NBD), ızgara üstünde tam Bayes.

Her müşterinin gizli bir ziyaret hızı λ ve bırakma hızı μ var; müşteri bırakana kadar λ hızıyla gelir. Zincirde ikisi de gamma
dağılır. Müşterinin geçmişinden üç sayı yeter: ilk ziyaretten sonraki ziyaret sayısı x, ilk ile son ziyaret arası `son`, ilk
ziyaretten karar gününe geçen `sure` (hepsi ay). Olabilirlik (λ, μ sabitken):

    bırakmamış:  λ^x · e^{−(λ+μ)·sure}
    bırakmış:    λ^x · μ/(λ+μ) · ( e^{−(λ+μ)·son} − e^{−(λ+μ)·sure} )

Kapalı biçim hipergeometrik fonksiyon ister; burada λ ve μ gamma dağılımının eşit olasılıklı dilimleriyle toplanır.
Dosya Müşteri Terk vakasından gelir (`vakalar/musteri-terk`); bu vaka `ziyaret_beklentisi`ni ekler.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import minimize
from scipy.stats import gamma

AY = 365 / 12
DILIM = 48


def _izgara(par, dilim: int = DILIM):
    """par = log(r, alfa, s, beta): λ ~ Gamma(r, alfa), μ ~ Gamma(s, beta) (hız parametreli). Dilimlerin orta noktaları."""
    r, a, s, b = np.exp(par)
    q = (np.arange(dilim) + 0.5) / dilim
    lam = np.maximum(gamma.ppf(q, r) / a, 1e-9)
    mu = np.maximum(gamma.ppf(q, s) / b, 1e-9)
    L, M = np.meshgrid(lam, mu, indexing="ij")
    return L.ravel(), M.ravel()


def _parcalar(par, x, son, sure, dilim=DILIM):
    """(ölü, sağ) log-ağırlıkları [müşteri, ızgara]."""
    L, M = _izgara(par, dilim)
    t = L + M
    ortak = np.outer(x, np.log(L))
    bosluk = np.maximum(sure - son, 0)                      # son ziyaretten karar gününe
    with np.errstate(divide="ignore"):                       # bugün gelen müşteri bırakmış olamaz: log 0
        olu = ortak + np.log(M / t) - np.outer(son, t) + np.log(-np.expm1(-np.outer(bosluk, t)))
    return olu, ortak - np.outer(sure, t), L, M


def _grupla(x, son, sure):
    a = np.column_stack([np.asarray(x, float), np.asarray(son, float), np.asarray(sure, float)])
    u, ters, adet = np.unique(a, axis=0, return_inverse=True, return_counts=True)
    return u, ters.ravel(), adet


def ogren(x, son, sure, ornek: int = 60_000, tohum: int = 0) -> np.ndarray:
    """En çok olabilirlikle dört parametre (log). Büyük kümede sabit tohumlu örnek yeter."""
    x, son, sure = (np.asarray(v, float) for v in (x, son, sure))
    if len(x) > ornek:
        i = np.random.default_rng(tohum).choice(len(x), ornek, replace=False)
        x, son, sure = x[i], son[i], sure[i]
    # haftalık yuvarlama yalnız öğrenmede: aynı üçlüler birleşir
    h = AY / 7
    u, _, adet = _grupla(x, np.round(son * h) / h, np.round(sure * h) / h)

    def kayip(p):
        if np.abs(p).max() > 8:
            return 1e9
        o, s, _, _ = _parcalar(p, u[:, 0], u[:, 1], u[:, 2], 24)
        lo = np.logaddexp(o, s)
        m = lo.max(1)
        return -(adet * (m + np.log(np.exp(lo - m[:, None]).mean(1)))).sum() / adet.sum()

    en = min((minimize(kayip, b, method="Nelder-Mead", options=dict(maxiter=600, xatol=1e-3, fatol=1e-7))
              for b in ([0.0, 1.0, 0.0, 2.0], [0.5, 0.5, -0.5, 1.0])), key=lambda s: s.fun)
    return en.x


def gelmeme(par, x, son, sure, ufuk: float, parca: int = 4_000) -> tuple[np.ndarray, np.ndarray]:
    """(ufukta hiç gelmeme olasılığı, karar gününde bırakmamış olma olasılığı)."""
    u, ters, _ = _grupla(x, son, sure)
    yok, sag = np.empty(len(u)), np.empty(len(u))
    for i in range(0, len(u), parca):
        v = u[i:i + parca]
        o, s, L, M = _parcalar(par, v[:, 0], v[:, 1], v[:, 2])
        m = np.maximum(o.max(1), s.max(1))[:, None]
        o, s = np.exp(o - m), np.exp(s - m)
        top = o.sum(1) + s.sum(1)
        t = L + M
        hic = M / t + L / t * np.exp(-t * ufuk)          # sağ müşterinin ufukta hiç gelmemesi
        sag[i:i + parca] = s.sum(1) / top
        yok[i:i + parca] = (o.sum(1) + (s * hic).sum(1)) / top
    return yok[ters], sag[ters]


def ziyaret_beklentisi(par, x, son, sure, ufuk: float, parca: int = 4_000) -> np.ndarray:
    """Ufukta beklenen ziyaret sayısı: müşteri bırakmamışsa λ · (1 − e^{−μ·ufuk}) / μ, bırakmışsa 0."""
    u, ters, _ = _grupla(x, son, sure)
    b = np.empty(len(u))
    for i in range(0, len(u), parca):
        v = u[i:i + parca]
        o, s, L, M = _parcalar(par, v[:, 0], v[:, 1], v[:, 2])
        m = np.maximum(o.max(1), s.max(1))[:, None]
        o, s = np.exp(o - m), np.exp(s - m)
        b[i:i + parca] = (s * (L * -np.expm1(-M * ufuk) / M)).sum(1) / (o.sum(1) + s.sum(1))
    return b[ters]

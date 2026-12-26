"""Transferin tamsayılı programı: hangi mağaza çiftinden kaç adet?

Her SKU'da n'inci adedin değeri azalır (`deger`), her kullanılan mağaza çifti bir kargo bedeli öder. Karar:

    en büyük  Σ alıcıların kazancı − Σ vericilerin kaybı − rota bedeli · (kullanılan rota) − birim bedel · adet

Değişkenler: verici adımı (v, s, n), alıcı adımı (r, s, n), akış (v, r, s) ve rota (v, r) ∈ {0, 1}. Rotalar sabitken
kalan sorun taşıma problemidir ve tamsayılı çözümü vardır; yine de akışlar tamsayı istenir.
"""

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_array
from scipy.stats import poisson

from acma_kapama import sabitler as sb

GORELI_ACIK = 1e-4


def deger(fiyat, d1, d2, bas, n: int, ikinci: float = 1.0 - sb.INDIRIM_ORANI) -> np.ndarray:
    """[k, n] eldeki `bas` adedin üstüne konan 1..n'inci adedin beklenen geliri: indirimden önce (Poisson `d1`)
    satılırsa liste fiyatı, sonra (`d1 + d2`) satılırsa `ikinci` × liste."""
    fiyat, d1, d2, bas = (np.asarray(x, dtype=float)[:, None] for x in (fiyat, d1, d2, bas))
    j = bas + np.arange(1, n + 1)[None, :]
    once = poisson.sf(j - 1, d1)
    hepsi = poisson.sf(j - 1, d1 + d2)
    return fiyat * (once + ikinci * (hepsi - once))


def coz(kazanc: np.ndarray, kayip: np.ndarray, rota_tl: np.ndarray, birim_tl: np.ndarray) -> np.ndarray:
    """`kazanc` [R, S, n] alıcıların n'inci adet değeri (artmayan), `kayip` [V, S, n] vericinin verdiği n'inci
    adedin bedeli (azalmayan; veremeyeceği adım inf), `rota_tl` [V, R], `birim_tl` [S]. Dönüş [V, R, S] adet."""
    R, S, _ = kazanc.shape
    V = kayip.shape[0]
    # Aday akışlar: ilk adım bile kârlı değilse (v, r, s) hiç kurulmaz
    v, r, s = np.nonzero(kazanc[None, :, :, 0] - kayip[:, None, :, 0] - birim_tl[None, None, :] > 0)
    sonuc = np.zeros((V, R, S), dtype=np.int64)
    if v.size == 0:
        return sonuc
    vs = np.unique(v * S + s)
    rs = np.unique(r * S + s)
    vr = np.unique(v * R + r)
    ka = [(i, k) for i, x in enumerate(vs) for k in np.flatnonzero(np.isfinite(kayip[x // S, x % S]))]
    al = [(i, k) for i, x in enumerate(rs) for k in np.flatnonzero(kazanc[x // S, x % S] > 0)]
    F, K, A, Y = v.size, len(ka), len(al), vr.size
    ka_i, ka_k = np.array(ka).T
    al_i, al_k = np.array(al).T
    amac = np.concatenate([birim_tl[s], kayip[vs[ka_i] // S, vs[ka_i] % S, ka_k],
                           -kazanc[rs[al_i] // S, rs[al_i] % S, al_k], rota_tl[vr // R, vr % R]]).astype(float)
    f = np.arange(F)
    fv, fr, fy = np.searchsorted(vs, v * S + s), np.searchsorted(rs, r * S + s), np.searchsorted(vr, v * R + r)
    ver_ust = np.bincount(ka_i, minlength=vs.size)
    al_ust = np.bincount(al_i, minlength=rs.size)
    ust = np.minimum(ver_ust[fv], al_ust[fr])
    b1, b2 = vs.size, vs.size + rs.size
    satir = np.concatenate([fv, ka_i, b1 + fr, b1 + al_i, b2 + f, b2 + f])
    sutun = np.concatenate([f, F + np.arange(K), f, F + K + np.arange(A), f, F + K + A + fy])
    veri = np.concatenate([np.ones(F), -np.ones(K), np.ones(F), -np.ones(A), np.ones(F), -ust.astype(float)])
    M = coo_array((veri, (satir, sutun)), shape=(b2 + F, amac.size)).tocsr()
    alt = np.concatenate([np.zeros(b2), np.full(F, -np.inf)])
    c = milp(amac, constraints=LinearConstraint(M, alt, np.zeros(b2 + F)),
             bounds=Bounds(0, np.concatenate([ust, np.ones(K + A + Y)])),
             integrality=np.concatenate([np.ones(F), np.zeros(K + A), np.ones(Y)]),
             options={"mip_rel_gap": GORELI_ACIK})
    if c.x is None:
        raise RuntimeError(f"program çözülemedi: {c.message}")
    sonuc[v, r, s] = np.rint(c.x[:F]).astype(np.int64)
    return sonuc

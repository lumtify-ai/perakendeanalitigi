"""Kampanyanın kâr eşiği ve kâğıt hesabı. Saf fonksiyonlar; veri okumaz.

Talep indirime (1 − r)^(−ε) katıyla tepki verir. r indirim oranı, m alış ÷ liste fiyatı, ε esneklik.
"""

import numpy as np


def kat(r, eps):
    """Kampanyada satılan adedin kampanyasız adede oranı."""
    return np.power(1.0 - np.asarray(r, dtype=float), -np.asarray(eps, dtype=float))


def ciro_esigi() -> float:
    """Esneklik bunun üstündeyse indirim ciroyu artırır."""
    return 1.0


def kar_esigi(r, m):
    """Esneklik bunun üstündeyse indirim brüt kârı artırır: ln[(1 − m) ÷ (1 − r − m)] ÷ −ln(1 − r). İndirimli fiyat maliyetin altındaysa sonsuz."""
    r, m = np.asarray(r, dtype=float), np.asarray(m, dtype=float)
    kalan = 1.0 - r - m
    with np.errstate(divide="ignore", invalid="ignore"):
        e = np.log((1.0 - m) / np.where(kalan > 0, kalan, np.nan)) / -np.log(1.0 - r)
    e = np.where(kalan > 0, e, np.inf)
    return float(e) if e.ndim == 0 else e


def kagit_farki(liste_ciro, eps, r, m):
    """Stok sınırsızken kampanyanın brüt kâra beklenen katkısı: liste cirosu × [kat · (1 − r − m) − (1 − m)]."""
    liste_ciro, m = np.asarray(liste_ciro, dtype=float), np.asarray(m, dtype=float)
    return liste_ciro * (kat(r, eps) * (1.0 - r - m) - (1.0 - m))

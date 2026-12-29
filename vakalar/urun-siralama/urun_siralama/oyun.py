"""Bir yöntemi gün gün oynatır: sabah kendi kaydına bakıp sıralar, akşam tıklamalar kayda düşer."""

from __future__ import annotations

import numpy as np
from perakende_veri.v4.crm.online import lumoda_siralama, tiklama_olasiligi

from .motor import Dunya, Kayit, Sonuc


def olc(dn: Dunya, d: int, hc, taban, dolu: np.ndarray, s: Sonuc) -> None:
    """Hakem: beklenen tıklama, gizli ilgiyle ve Lumoda'nın o günkü liste trafiğiyle (rastlantısız)."""
    m = dn.olculen[hc.h_l]
    l, op = hc.h_l[m], hc.h_o[m]
    p = tiklama_olasiligi(hc.h_s[m], hc.ilgi[op], dn.sabit)
    L = len(dn.listeler)
    s.beklenen[d] = np.bincount(l, p, L)
    s.bedenli[d] = np.bincount(l, p * dolu[d, op], L)
    s.agirlik[d] = np.where(dn.olculen, taban.w_l * taban.V_top, 0)
    np.add.at(s.tik_option[d], op, p * s.agirlik[d, l])
    satis = dn.hz.satin[d]
    k = dn.hz.liste_turu[hc.h_l] == 0
    for i, yer in enumerate((5, 10, 24)):
        t = k & (hc.h_s <= yer)
        s.satis_sira[d, :, i] = np.bincount(hc.h_l[t], satis[hc.h_o[t]], L)
    s.satis_sira[d, :, 3] = np.bincount(dn.hz.kat_liste, satis, L)


def oyna(dn: Dunya, yontem, bas: int, son: int, kayit: Kayit, dolu: np.ndarray, tohum: int, sira_tut: bool = False) -> Sonuc:
    """`yontem.puan(d, gorunum, kayit)` → [option] puan; `yontem.sirala` verilirse sırayı o kurar. `kayit` bas'tan önceki ortak geçmişi taşır."""
    D, O, L = dn.son + 1, dn.hz.O, len(dn.listeler)
    s = Sonuc(np.zeros((D, L)), np.zeros((D, L)), np.zeros((D, L)), np.zeros((D, O)), np.zeros(D), np.zeros((D, L, 4)))

    def siralama(g):
        yontem_sirasi = lumoda_siralama(g)
        if yontem is None:
            return yontem_sirasi
        puan = yontem.puan(g.gun, g, kayit)
        for l, dizi in yontem_sirasi.items():
            if dn.olculen[dn.listeler.index(l)]:
                yontem_sirasi[l] = yontem.diz(g, l, dizi, puan)
        return yontem_sirasi

    for d in range(bas, son + 1):
        taban = dn.lumoda(d)
        hc = taban if yontem is None else dn.hucreler(d, siralama)
        olc(dn, d, hc, taban, dolu, s)
        g = dn.gun(d, hc, tohum)
        kayit.ekle(d, g, dn.olculen)
        s.gerceklesen[d] = g.tiklama[dn.olculen[g.liste]].sum()
        if sira_tut:
            s.sira[d] = (hc.h_l.astype(np.int16), hc.h_s.astype(np.int16), hc.h_o.astype(np.int32))
    return s

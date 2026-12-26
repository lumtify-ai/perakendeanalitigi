"""Dolulukla sınırlı açılış: `DegerliAcilis`, ama yeni mağaza zincirin ortanca mağazasından daha dolu açılamaz.

Doluluk = raf + yoldaki bütün mal ÷ mağaza kartındaki kapasite. Motor kapasiteyi zorlamaz (mağazaların çoğu 1'in
üstünde çalışır); sınır karar anında görünen ortancadır. Önce deponun payı girer, kalan yere mağazalardan en değerli
adetler. `depo_ufku` 28 ise depo Lumoda'daki gibi dört haftalık gönderir (gerisi haftalık replenishment'la gelir) ve
mağazalardan gelecek mala yer kalır. Modülün özeti kolun parametrelerine girer (`kontrol`daki gibi).
"""

import hashlib
import heapq
from pathlib import Path
from unittest import mock

import numpy as np

from acma_kapama import eniyi, kontrol, tahmin
from acma_kapama.acilis import Opt

OZET = hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]


def doluluk(g) -> tuple[np.ndarray, float]:
    """([M] stok ÷ kapasite, açık AVM ve caddelerin ortancası)."""
    w = g.dunya
    stok = np.bincount(w.hucre_magaza, weights=g.magaza_stok + g.yolda, minlength=len(w.magazalar))
    d = stok / np.maximum(w.magazalar["kapasite"].to_numpy(dtype=float), 1.0)
    return d, float(np.median(d[tahmin.aday_magaza(g)]))


def _sirala(kazanc, kayip, birim, izin, yer: int) -> tuple[np.ndarray, np.ndarray]:
    """Tek alıcı, bütün SKU'lar tek kuyrukta: en değerli adetten başla, `yer` bitince dur."""
    S, n = kazanc.shape
    V = kayip.shape[0]
    adet, deger = np.zeros((V, S), dtype=np.int64), np.zeros(V)
    alinan = np.zeros(S, dtype=np.int64)
    ilk = kazanc[None, :, 0] - kayip[:, :, 0] - birim[None, :]
    kuyruk = [(-ilk[v, s], int(v), int(s), 0, 0) for v, s in zip(*np.nonzero((ilk > 0) & izin[:, None]))]
    heapq.heapify(kuyruk)
    while kuyruk and yer > 0:
        eksi, v, s, i, j = heapq.heappop(kuyruk)
        if (i, j) != (adet[v, s], alinan[s]):
            i, j = int(adet[v, s]), int(alinan[s])
        else:
            adet[v, s] += 1
            alinan[s] += 1
            deger[v] -= eksi
            yer -= 1
            i, j = i + 1, j + 1
        if i < n and j < n:
            k = kazanc[s, j] - kayip[v, s, i] - birim[s]
            if k > 0:
                heapq.heappush(kuyruk, (-k, v, s, i, j))
    return adet, deger


def sinirli(yer: int):
    """`eniyi.coz`un imzasıyla, tek alıcılı ve en çok `yer` adetlik `kontrol.yayarak`."""
    def coz(kazanc, kayip, rota_tl, birim_tl):
        rota, birim = rota_tl[:, 0], np.asarray(birim_tl, dtype=float)
        _, deger = _sirala(kazanc[0], kayip, birim, np.ones(kayip.shape[0], dtype=bool), yer)
        adet, deger = _sirala(kazanc[0], kayip, birim, deger > rota, yer)
        adet[deger <= rota] = 0
        return adet[:, None, :]
    return coz


class DoluluklaSinirli(Opt):
    def __init__(self, depo_ufku: int):
        self.ufuk = int(depo_ufku)          # Opt ufku yalnız deponun payında kullanır; adet değerleri sezon sonuna kadardır

    def parametreler(self) -> dict:
        return {"kontrol": kontrol.OZET, "doluluk": OZET, "depo_ufku": self.ufuk}

    def __call__(self, g, m: int):
        w = g.dunya
        _, ortanca = doluluk(g)
        _, _, depodan = self._depo(g, m, self.ufuk)
        c = w.hucre_magaza == m
        yer = ortanca * float(w.magazalar["kapasite"].iloc[m]) - (g.magaza_stok[c] + g.yolda[c]).sum() - depodan.sum()
        with mock.patch.object(eniyi, "coz", sinirli(max(int(yer), 0))):
            return super().__call__(g, m)

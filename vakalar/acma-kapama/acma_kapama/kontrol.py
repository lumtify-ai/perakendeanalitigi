"""Kontrol kolları: programın kazancı nereden geliyor?

`Opt` ile `Kural` üç yerde ayrılır: program sezon sonuna bakar (kural 56 güne), her adedin değerini ayrı hesaplar
(kural ortalama ihtiyacı yuvarlar) ve seçimi çözücüye bırakır. Kollar bunları teker teker ekler:

    SezonlukKural     Kural + sezon sonuna bakmak
    DegerliAcilis     Opt'un adet değerleri, çözücü yerine sıralama (`yayarak`)
    DegerliDagit      DagitOpt'un adet değerleri, çözücü yerine sıralama

Modül `simulasyon.KOD`'da değildir; kendi özeti kolların parametrelerine, oradan koşu anahtarına girer.
"""

import hashlib
import heapq
from pathlib import Path
from unittest import mock

import numpy as np

from acma_kapama import eniyi, tahmin
from acma_kapama import sabitler as sb
from acma_kapama.acilis import Kural, Opt, acgozlu, birlestir, omurluk_talep, sezonluk_hucre
from acma_kapama.kapanis import DagitOpt

OZET = hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]


def _sirala(kazanc, kayip, birim, izin) -> tuple[np.ndarray, np.ndarray]:
    """SKU SKU: en ucuz vericiden en çok kazanan alıcıya bir adet, kazanç gideri geçtikçe. → (adet, rota değeri)."""
    R, S, n = kazanc.shape
    V = kayip.shape[0]
    adet, deger = np.zeros((V, R, S), dtype=np.int64), np.zeros((V, R))
    for s in range(S):
        verilen, alinan = np.zeros(V, dtype=np.int64), np.zeros(R, dtype=np.int64)
        kuyruk = [(-(kazanc[r, s, 0] - kayip[v, s, 0] - birim[s]), int(v), int(r), 0, 0)
                  for v, r in zip(*np.nonzero(izin)) if kazanc[r, s, 0] - kayip[v, s, 0] - birim[s] > 0]
        heapq.heapify(kuyruk)
        while kuyruk:
            eksi, v, r, i, j = heapq.heappop(kuyruk)
            if (i, j) != (verilen[v], alinan[r]):            # bayat: iki taraftan biri ilerledi, yeniden değerle
                i, j = int(verilen[v]), int(alinan[r])
            else:
                adet[v, r, s] += 1
                deger[v, r] -= eksi
                verilen[v] += 1
                alinan[r] += 1
                i, j = i + 1, j + 1
            if i < n and j < n:
                k = kazanc[r, s, j] - kayip[v, s, i] - birim[s]
                if k > 0:
                    heapq.heappush(kuyruk, (-k, v, r, i, j))
    return adet, deger


def yayarak(kazanc: np.ndarray, kayip: np.ndarray, rota_tl: np.ndarray, birim_tl: np.ndarray) -> np.ndarray:
    """`eniyi.coz`un imzası, çözücüsüz: sırala, kargosunu çıkarmayan rotaları at, kalanlarla bir kez daha sırala."""
    birim = np.asarray(birim_tl, dtype=float)
    izin = np.ones((kayip.shape[0], kazanc.shape[0]), dtype=bool)
    _, deger = _sirala(kazanc, kayip, birim, izin)
    adet, deger = _sirala(kazanc, kayip, birim, (deger > rota_tl) | (rota_tl == 0))
    adet[deger <= rota_tl] = 0
    return adet


class SezonlukKural(Kural):
    """Depo payı `Kural`daki gibi. Mağazalardan istenen ve mağazaların kendine ayırdığı, sezon sonuna kadarki
    beklenen satıştır."""

    def parametreler(self) -> dict:
        return {"kontrol": OZET}

    def __call__(self, g, m: int):
        w, d = g.dunya, g.gun
        c, _, depodan = self._depo(g, m, self.ufuk)
        sku = w.hucre_sku[c]
        parcalar = [(-1, m, sku, depodan)]
        e = np.flatnonzero(sezonluk_hucre(w, c))
        ce, se = c[e], sku[e]
        a = tahmin.acilis_gunu(w, m)
        gerek = np.rint(sum(omurluk_talep(g, ce, a, lambda i, k: tahmin.ihtiyac(g, m, ce, i, k)))).astype(np.int64)
        eksik = np.maximum(gerek - g.magaza_stok[ce] - g.yolda[ce] - depodan[e], 0)
        aday = tahmin.aday_magaza(g)
        aday[m] = False
        vs = np.flatnonzero(aday)
        fazla = np.zeros((vs.size, se.size), dtype=np.int64)
        for i, v in enumerate(vs):
            h = np.flatnonzero((w.hucre_magaza == v) & ~w.hucre_outlet_akisi)
            konum = np.full(len(w.urunler), -1, dtype=np.int64)
            konum[w.hucre_sku[h]] = np.arange(h.size)
            j = konum[se]
            var = j >= 0
            kendi = np.ceil(sum(omurluk_talep(g, h, d, lambda x, y: tahmin.ileri(g, h, x, y))) - 1e-9)
            fazla[i, var] = np.maximum(g.magaza_stok[h] - kendi.astype(np.int64), 0)[j[var]]
        adet = acgozlu(fazla, eksik, sb.ROTA_ESIGI)
        parcalar += [(int(v), m, se, adet[i]) for i, v in enumerate(vs)]
        return birlestir(parcalar)


class DegerliAcilis(Opt):
    def parametreler(self) -> dict:
        return {"kontrol": OZET}

    def __call__(self, g, m: int):
        with mock.patch.object(eniyi, "coz", yayarak):
            return super().__call__(g, m)


class DegerliDagit(DagitOpt):
    def parametreler(self) -> dict:
        return {"kontrol": OZET}

    def __call__(self, g, m: int):
        with mock.patch.object(eniyi, "coz", yayarak):
            return super().__call__(g, m)

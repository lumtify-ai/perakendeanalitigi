"""Masadaki ayırmanın bölgeleri: ürünün gözüne göre, yan yana koridor grupları.

`koridor` dolu koridorları eşit sayıda böler; `yogunluk` sınırları iade hacmine göre çizer.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import DEPO_KORIDOR_BOYU_M

from .sabitler import YOGUNLUK_GUN


def koridor(iade_gun: pd.DataFrame, dolu_koridor: np.ndarray, K: int) -> np.ndarray:
    """Satır başına bölge (0'dan, aralıksız). `iade_gun` bir günün iadeleri, `dolu_koridor` o gün yerleşimde ürünü olan
    toplama koridorları (`Girdi.dolu_koridor`).

    Dolu koridorlar K bitişik gruba olabildiğince eşit bölünür. K daha çoksa koridorlar ortadan ikiye bölünür ve yarılar
    (koridorun önü, arkası, sonrakinin önü …) gruplanır. Bir koridor ikiden çoğa bölünmez, yani en çok dolu koridorun
    iki katı bölge açılır."""
    dolu = np.unique(dolu_koridor)
    kor = iade_gun.koridor.to_numpy()
    i = np.searchsorted(dolu, kor)
    if (i == len(dolu)).any() or (dolu[i] != kor).any():
        raise ValueError("iadenin gözü dolu koridorlarda değil")
    n = len(dolu)
    if K > n:
        i, n = 2 * i + (iade_gun.y.to_numpy() > DEPO_KORIDOR_BOYU_M / 2), 2 * n
    return i * min(K, n) // n


def yogunluk(iade: pd.DataFrame, dolu_koridor: Callable[[pd.Timestamp], np.ndarray], K: int) -> np.ndarray:
    """Satır başına bölge; `iade` birden çok günü taşır, `dolu_koridor` bir günün dolu koridorlarını verir
    (`Girdi.dolu_koridor`). Bir günün K−1 sınırı, önceki `YOGUNLUK_GUN` günün iade hacmini gözlerin yürüyüş sırasında
    eşit böler: o günün ilk dolu koridoru önden arkaya, yön her dolu koridorda döner. Göz bölünmez: bölgesi, hacminin
    ortasının düştüğü K'da birdir.

    Yalnız o günden önceki iadelere bakar, bu yüzden `iade` ölçülen ilk günden önceki günleri de taşımalıdır; öncesinde
    iade bulunmayan gün tek bölgedir. Geçmiş iade, geldiği günkü gözünde sayılır: yerleşim yeni kurulduğunda sınırlar bir
    süre eski dizilişin yoğunluğunu taşır."""
    gun = iade.tarih.to_numpy("datetime64[D]").astype(np.int64)
    if (np.diff(gun) < 0).any():
        raise ValueError("iade tarih sırasında olmalı")
    kor, y = iade.koridor.to_numpy(np.int64), iade.y.to_numpy(float)
    hacim = iade.adet.to_numpy() * iade.hacim.to_numpy(float)
    sonuc = np.zeros(len(iade), np.int64)
    for d in np.unique(gun).tolist():
        eski, bas, son = np.searchsorted(gun, [d - YOGUNLUK_GUN, d, d + 1])
        if eski == bas:
            continue
        ters = np.searchsorted(np.unique(dolu_koridor(pd.Timestamp(d, unit="D"))), kor[eski:son]) % 2 == 1
        yer = kor[eski:son] * 2 * DEPO_KORIDOR_BOYU_M + np.where(ters, DEPO_KORIDOR_BOYU_M - y[eski:son], y[eski:son])
        goz, no = np.unique(yer[:bas - eski], return_inverse=True)
        birikim = np.append(0.0, np.cumsum(np.bincount(no, weights=hacim[eski:bas])))
        # geçmişte iadesi olmayan gözün hacmi 0'dır: iki sıra eşit, orta birikimin kendisi
        orta = sum(birikim[np.searchsorted(goz, yer[bas - eski:], yan)] for yan in ("left", "right")) / 2
        sonuc[bas:son] = np.minimum(orta * K / birikim[-1], K - 1).astype(np.int64)
    return sonuc

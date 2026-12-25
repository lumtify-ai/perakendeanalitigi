"""Kolilerin rafa yürüyüşü: motorun mesafesi, S sırası ve araba turu.

Koridorlar y yönünde uzar, iki uçta (y = 0 ve y = koridor boyu) ara geçit vardır. Aynı koridorda yürüyüş |Δy|'dir; başka
koridora ön ya da arka geçitten, hangisi kısaysa ondan geçilir. Masa (`P-IADE`) ön geçidin önündedir.

Tur, arabadaki kolilerin birlikte yaptığı yoldur. Masadan doğrudan rafa giden araba masadan çıkıp masaya döner. Rezervli
turda iki yürüyüş vardır: araba kolileri masadan rezerv gözlerine bırakıp döner; sonra aynı koliler, S sırasındaki ilk
rezerv gözünden başlayarak toplanır, boşaltılır ve o göze dönülür. Arabada tek koli olunca bu, motorun `yerlestirme_m` +
`dagitim_m` toplamıdır (`tests/test_yuruyus.py`, `tests/test_capa.py`).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from itertools import groupby
from typing import NamedTuple

import pandas as pd
from perakende_veri.lojistik.sabitler import DEPO_KORIDOR_BOYU_M, DEPO_NOKTALARI

from .sabitler import IADE_NOKTASI

ESIT_M = 1e-9  # bundan küçük fark eşitliktir (metre)


class Goz(NamedTuple):
    """Yürünen yer. `no` = `lokasyon_no`; aynı raftaki gözleri sıralar. Masa ve sevk alanında −1'dir."""
    lokasyon_id: str
    x: float
    y: float
    no: int


class Tur(NamedTuple):
    """`m` yürünen metre; `durak` ürün bırakılan göz sayısı (rezerv gözleri sayılmaz, koli koli boşaltırken aynı göz her
    koli için ayrı duraktır); `yol` uğranan yerler, masa dahil, sırasıyla. Rezervli turda `yol` iki yürüyüşü art arda
    taşır; ikincisi ikinci masadan sonra başlar ve aradaki atlama `m`'ye girmez."""
    m: float
    durak: int
    yol: list[Goz]


_NOKTA = {k: Goz(k, float(x), float(y), -1) for k, (x, y) in DEPO_NOKTALARI.items()}
MASA = _NOKTA[IADE_NOKTASI]


def _m(a: Goz, b: Goz) -> float:
    """Motorun `yurume_m`'si, tek çift."""
    ida, xa, ya, na = a
    idb, xb, yb, nb = b
    if ida == idb:
        return 0.0
    dx = abs(xa - xb)
    if na < 0 or nb < 0:
        boy = DEPO_KORIDOR_BOYU_M
        return dx + min(abs(ya) + abs(yb), abs(ya - boy) + abs(yb - boy))
    if dx < ESIT_M:
        return abs(ya - yb)
    return dx + min(ya + yb, 2 * DEPO_KORIDOR_BOYU_M - ya - yb)


class Mesafe:
    """Deponun yerleri ve aralarındaki yürüyüş. `tur` ve `s_sirasi`, `goz`'ün verdiği yerlerle çalışır."""

    def __init__(self, lokasyon: pd.DataFrame):
        sutun = (lokasyon[c].tolist() for c in ("lokasyon_id", "x", "y", "lokasyon_no"))
        self._goz = _NOKTA | {k: Goz(k, x, y, no) for k, x, y, no in zip(*sutun)}

    def goz(self, lokasyon_id: str) -> Goz:
        return self._goz[lokasyon_id]

    def m(self, a: str, b: str) -> float:
        """İki `lokasyon_id` arasındaki yürüyüş (metre)."""
        return _m(self._goz[a], self._goz[b])


def s_sirasi(gozler: Iterable[Goz]) -> list[Goz]:
    """Tekil gözler motorun S sırasında: koridor artan, ilk koridor önden arkaya, yön uğranan her koridorda döner."""
    sirali = sorted(set(gozler), key=lambda z: (z.x, z.y, z.no))
    sonuc = []
    for j, (_, kor) in enumerate(groupby(sirali, key=lambda z: z.x)):
        kor = list(kor)
        sonuc += kor[::-1] if j % 2 else kor
    return sonuc


def _uzunluk(yol: Sequence[Goz]) -> float:
    return sum(map(_m, yol, yol[1:]))


def tur(koliler: Sequence[tuple[Goz, Iterable[Goz]]], *, rezerv: bool, acik: bool) -> Tur:
    """Bir arabanın turu; `koliler` boşaltma sırasında `(rezerv gözü, ürünlerinin gözleri)`. Rezerv gözü yalnız `rezerv`
    turunda kullanılır.

    `acik` değilse koliler tek tek boşaltılır: kolinin gözleri S sırasıyla ya da tersinden, işçinin durduğu yere hangi uç
    yakınsa oradan (eşitlikte S). `acik` ise bütün kolilerin gözleri tek S sırasıyla gezilir, her göze bir kez uğranır."""
    icler = [s_sirasi(gozler) for _, gozler in koliler]
    if not icler or not all(icler):
        raise ValueError("boş tur ya da boş koli")
    if acik:
        icler = [s_sirasi(z for ic in icler for z in ic)]
    if rezerv:
        raflar = s_sirasi(h for h, _ in koliler)
        ilk, yol = [MASA, *raflar, MASA], list(raflar)
    else:
        ilk, yol = [], [MASA]
    bas = yol[0]
    for ic in icler:
        if not acik and _m(yol[-1], ic[-1]) < _m(yol[-1], ic[0]) - ESIT_M:
            ic = ic[::-1]
        yol += ic
    yol.append(bas)
    return Tur(_uzunluk(ilk) + _uzunluk(yol), sum(map(len, icler)), ilk + yol)

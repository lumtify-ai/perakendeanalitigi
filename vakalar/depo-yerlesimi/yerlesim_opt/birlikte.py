"""Birlikte istenenler: aynı turda toplanan ürünleri, aynı seviyede takaslarla birbirine yaklaştırır (spec §4.6).

**Çift ağırlığı.** `n` farklı ürünlü tur, ürünler arasında `n − 1` geçiş yapar; hangi ikisinin art arda alındığı
yerleşime bağlıdır. Geçişler bütün çiftlere eşit bölünür: her çift `2 / n` alır, turun toplamı `n − 1` olur.

**Amaç bir vekildir**, tur süresi değildir: Σ çiftler ağırlık × iki göz arası yürüyüş. Tur gözleri kısa yoldan gezer,
rastgele sırayla değil; vekildeki düşüş gerçek yürüyüştekinden büyüktür. Gerçek etkiyi motor ölçer.
Takasın kazancı (sn), vekildeki düşüş ile `degeni`'nin aynı takas için yazdığı kazancın toplamıdır: beklenen satır ×
bedel farkı − taşıma süresi; malsız ürünün kuralı da onunkidir. Her adımda aynı seviyedeki iki ürünün en kazançlı
takası yapılır, kazançlar yenilenir; kazandıran takas kalmayınca ya da `en_cok` takasta durulur. Kazançlar `bedel.HANE`
haneye yuvarlanır, eşitlikte ürün numaraları küçük olan çift seçilir. Boş göze taşıma aday değildir.

**Taşıma süresi**, aramanın başladığı ve her takasla değişen dizilişten sayılır, dün gecekinden değil: `degeni` aynı
gece ürünü zaten oynattıysa ikinci hareketi burada yeniden ödenir. Saate yazılan taşıma bu değildir, gecenin eski ve yeni
yerleşiminin farkıdır (`tasima`).

**Hız.** Seviyeler birbirine karışmadığından yalnız aynı seviyedeki çiftlerin kazancı tutulur. Matris çarpımı baştan bir
kez alınır; bir takas öbür çiftlerin kazancını iki dizinin farklarıyla, takas edilenlerinkini baştan değiştirir
(`_Seviye`). Sonuç, her adımda baştan hesaplamakla aynıdır.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import NamedTuple

import numpy as np

from .bedel import HANE
from .degeni import TASIMA_SN, _kazanc, _sure, _yer_denetle
from .sabitler import BIRLIKTE_EN_COK

BLOK_SATIR = 32  # kazanç matrisi önbelleğe sığan bloklarla yenilenir
# Ağırlık bunun katına yuvarlanır (hata 5e-10): toplamlar kayan noktada tam çıkar, turların sırası tek biti değiştirmez
AGIRLIK_ADIMI = 2.0 ** -30


class Takas(NamedTuple):
    urun: int  # küçük numaralı ürün
    oteki: int
    kazanc: float  # sn
    sure: float  # kazançtan düşülen taşıma, sn


def cift_agirligi(turlar, urunler) -> np.ndarray:
    """`urunler`'in (ürün numaraları) çift ağırlıkları, o sırada: simetrik, köşegeni 0.

    `turlar`: satır başına `tur` ve `urun_no` (`gecmis.Turlar`). Bir ürün bir turda bir kez sayılır. Listede olmayan ürün
    turun `n`'ine girer, çifti yoktur."""
    urunler, urun_no = np.asarray(urunler, np.int64), np.asarray(turlar.urun_no, np.int64)
    c = np.zeros((len(urunler),) * 2)
    if not len(urunler) or not len(urun_no):
        return c
    boy = int(max(urunler.max(), urun_no.max())) + 1
    tur, u = np.divmod(np.unique(np.asarray(turlar.tur, np.int64) * boy + urun_no), boy)
    _, tur, n = np.unique(tur, return_inverse=True, return_counts=True)
    sutun = np.full(boy, -1)
    sutun[urunler] = np.arange(len(urunler))
    ic = sutun[u] >= 0
    sut, tur, agirlik = sutun[u[ic]], tur[ic], (np.rint(2 / n / AGIRLIK_ADIMI) * AGIRLIK_ADIMI)[tur[ic]]
    # her satır, turunun kendinden sonraki satırlarıyla eşlenir
    kalan = np.searchsorted(tur, tur, side="right") - 1 - np.arange(len(tur))
    ilk = np.repeat(np.arange(len(tur)), kalan)
    ikinci = ilk + 1 + np.arange(len(ilk)) - np.repeat(np.cumsum(kalan) - kalan, kalan)
    c = np.bincount(sut[ilk] * len(c) + sut[ikinci], weights=agirlik[ilk], minlength=c.size).reshape(c.shape)
    return c + c.T


class _Seviye:
    """Bir seviyenin ürünleri ve aralarındaki takasların (yuvarlanmamış) kazancı `k`. `urun`: ürün numaraları, artan;
    `sutun`: bütün ürünler içindeki yerleri; `cift` ve `mesafe`: seviyenin ürünleri × bütün ürünler.

    m[a, b] = Σ s cift[a, s] × mesafe[b, s] olsun. a ile b yer değiştirince vekil m[a, b] + m[b, a] − m[a, a] − m[b, b]
    + 2 × cift[a, b] × mesafe[a, b] artar; ikisinin kendi mesafesi değişmez. m'nin yalnız köşegeni saklanır. `k`
    simetriktir: köşegen bloklarının altında kalan yarısı güncel tutulmaz ve okunmaz."""

    def __init__(self, urun: np.ndarray, sutun: slice, cift: np.ndarray, mesafe: np.ndarray, degeni: np.ndarray):
        self.urun, self.sutun, self.cift, self.mesafe = urun, sutun, cift, mesafe
        m = cift @ mesafe.T
        self.kosegen = np.diag(m).copy()
        self.k = degeni - 2 * cift[:, sutun] * mesafe[:, sutun] + ((self.kosegen[:, None] + self.kosegen) - (m + m.T))

    def _bloklar(self) -> list[tuple[slice, slice]]:
        n = len(self.urun)
        return [(slice(a, a + BLOK_SATIR), slice(a, n)) for a in range(0, n, BLOK_SATIR)]

    def ekle(self, c: np.ndarray, d: np.ndarray) -> None:
        """Başka iki ürünün takası: m[a, b]'ye c[a] × d[b], dolayısıyla k[a, b]'ye (c[a] − c[b]) × (d[a] − d[b]) eklenir."""
        self.kosegen += c * d
        for a, b in self._bloklar():
            ek = c[a, None] - c[b]
            ek *= d[a, None] - d[b]
            self.k[a, b] += ek

    def yenile(self, a: int, cift_a: np.ndarray, mesafe_a: np.ndarray, degeni: np.ndarray) -> None:
        """Gözü değişen `a`'nın takasları baştan; `cift_a`, `mesafe_a`: a × bütün ürünler. Köşegen günceldir."""
        k = (degeni - 2 * cift_a[self.sutun] * mesafe_a[self.sutun]
             + ((self.kosegen + self.kosegen[a]) - (self.mesafe @ cift_a + self.cift @ mesafe_a)))
        self.k[a], self.k[:, a] = k, k

    def en_iyi(self) -> tuple[float, int, int]:
        """(−kazanç, küçük ürün, büyük ürün); küçüğü iyidir, kazandıran takas yoksa ilki 0'dır. Yuvarlanınca en büyük
        olabilecek her satıra bakılır."""
        en = np.concatenate([self.k[a, b].max(axis=1) for a, b in self._bloklar()])
        sonuc = 0.0, -1, -1
        for a in np.flatnonzero(en >= en.max() - 2 * 10.0 ** -HANE):
            k = np.round(self.k[a, a + 1:], HANE)
            if len(k) and -k.max() < sonuc[0]:
                b = int(k.argmax())
                sonuc = -float(k[b]), int(self.urun[a]), int(self.urun[a + 1 + b])
        return sonuc


def takaslar(yer: np.ndarray, satir: np.ndarray, bedel: np.ndarray, malli: np.ndarray, cift: np.ndarray, uzaklik: np.ndarray,
             seviye: np.ndarray, tasima_sn: float = TASIMA_SN, en_cok: int = BIRLIKTE_EN_COK) -> Iterator[Takas]:
    """`yan_yana`'nın takasları, yapıldıkları sırayla."""
    yer, bedel, seviye = np.asarray(yer, np.int64), np.asarray(bedel, float), np.asarray(seviye)
    _yer_denetle(yer, len(bedel))
    if not len(yer):
        return
    # içeride ürünler seviye seviye, seviyede numara sırasındadır: bir seviyenin satırları bitişiktir
    urun = np.argsort(seviye[yer], kind="stable")
    ic = np.argsort(urun)
    yer, satir, malli = yer[urun], np.asarray(satir, float)[urun], np.asarray(malli, bool).astype(float)[urun]
    cift, mesafe = cift[np.ix_(urun, urun)], uzaklik[np.ix_(yer, yer)]

    def degeni(a, b) -> np.ndarray:
        """a ile b'nin takasında `degeni`'nin kazancı."""
        return _kazanc(satir[a], bedel[yer[a]], malli[a], satir[b], bedel[yer[b]], malli[b], mesafe[a, b], tasima_sn)

    hepsi, kes = np.arange(len(yer)), np.append(0, np.cumsum(np.unique(seviye[yer], return_counts=True)[1]))
    # `cift[s]` ve `mesafe[s]` görünümdür: `mesafe` takasta yerinde değişir, seviyeler yenisini görür
    seviyeler = [_Seviye(urun[s], s, cift[s], mesafe[s], degeni(hepsi[s, None], hepsi[s])) for s in map(slice, kes, kes[1:])]
    for _ in range(en_cok):
        eksi, i, j = min(s.en_iyi() for s in seviyeler)
        if eksi >= 0:
            return
        a, b = ic[i], ic[j]
        yield Takas(i, j, -eksi, float(_sure(malli[a], malli[b], mesafe[a, b], tasima_sn)))
        i, j = a, b
        c, d = cift[i] - cift[j], mesafe[j] - mesafe[i]
        yer[[i, j]] = yer[[j, i]]
        mesafe[[i, j]] = mesafe[[j, i]]
        mesafe[:, [i, j]] = mesafe[:, [j, i]]
        for s in seviyeler:
            s.ekle(c[s.sutun], d[s.sutun])
            if s.sutun.start <= i < s.sutun.stop:
                a, b = i - s.sutun.start, j - s.sutun.start
                s.kosegen[a], s.kosegen[b] = cift[i] @ mesafe[i], cift[j] @ mesafe[j]
                s.yenile(a, cift[i], mesafe[i], degeni(i, hepsi[s.sutun]))
                s.yenile(b, cift[j], mesafe[j], degeni(j, hepsi[s.sutun]))


def yan_yana(yer: np.ndarray, satir: np.ndarray, bedel: np.ndarray, malli: np.ndarray, cift: np.ndarray, uzaklik: np.ndarray,
             seviye: np.ndarray, tasima_sn: float = TASIMA_SN, en_cok: int = BIRLIKTE_EN_COK, kayit: list | None = None) -> np.ndarray:
    """Takaslar bitince ürün -> göz numarası; `yer` değişmez, ürünler seviyelerinde kalır. `kayit` verilirse takaslar
    sırayla ona eklenir.

    Girdiler `degeni.iyilestir`'inkilerdir; ayrıca ürün × ürün `cift` (iki göz arası metre başına sn, bütün ufukta;
    `cift_agirligi`'nden ölçeklenir) ve göz başına `seviye`."""
    sonuc = np.array(yer, np.int64)
    for t in takaslar(yer, satir, bedel, malli, cift, uzaklik, seviye, tasima_sn, en_cok):
        sonuc[[t.urun, t.oteki]] = sonuc[[t.oteki, t.urun]]
        if kayit is not None:
            kayit.append(t)
    return sonuc

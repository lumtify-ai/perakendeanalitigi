"""Değeni taşı: bir yerleşimi, kazancı taşımasını geçen hareketlerle iyileştirir (spec §4.5).

Hareket, bir ürünü boş göze taşımak ya da iki ürünü takas etmektir:

    kazanç (sn) = Σ beklenen satır × gözün bedelindeki düşüş − hareketin süresi

Süre **tek bir hareket için** ölçümünkidir (`tasima.gece`, `saat`): taşınan her ürün `tasima_sn` ve iki göz arası yürüyüş;
iki ürünün takası bir kapalı zincirdir, bir `tasima_sn` daha ister. Bir gecenin hareketlerinin toplamı ise ölçülenin üst
sınırıdır: ölçüm gecenin yalnız net değişimini görür, iki kez oynayan ürünü bir kez, birleşen takasları bir zincir sayar.
**Malsız** ürünün hareketi bedavadır ve gözü fiziksel olarak boştur: mallı ürünle takası, mallı olanın tek taşımasıdır.

Her adımda en kazançlı hareket yapılır, kazançlar yeniden hesaplanır, kazandıran hareket kalmayınca durulur. Kazançlar
`bedel.HANE` haneye yuvarlanır; eşitlikte ürün numarası, sonra göz numarası küçük olan seçilir. Takas, numarası küçük
ürününün hareketi sayılır.

**Hız.** Boş göz, satırı olmayan malsız bir ürünle doludur diye yazılınca iki hareketin formülü birdir. Ürün × göz
kazanç matrisi ve her ürünün en iyi hareketi saklanır. Bir hareket yalnız iki gözün sahibini ve o ürünlerin yerini
değiştirir: matriste iki satır ve iki sütun yenilenir. En iyi hareketi kötüleşen ürünün eski kazancı üst sınır olarak
durur, satırına ancak sıra ona gelirse yeniden bakılır. Sonuç, bütün hareketlere her adımda bakmakla aynıdır.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import NamedTuple

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import YURUME_HIZI

from .bedel import HANE
from .mesafe import goz_arasi_m
from .sabitler import TASIMA_DK

TASIMA_SN = 60 * TASIMA_DK


class Hareket(NamedTuple):
    urun: int
    goz: int  # doluysa oradaki ürün `urun`'ün eski gözüne geçer
    kazanc: float  # sn
    sure: float  # kazançtan düşülen taşıma, sn


def uzakliklar(lokasyon: pd.DataFrame) -> np.ndarray:
    """Göz × göz tek yön yürüyüş (m), `lokasyon`'un satır sırasında; simetriktir."""
    x, y = lokasyon.x.to_numpy(float), lokasyon.y.to_numpy(float)
    u = np.empty((len(x), len(x)))
    for i in range(len(x)):  # satır satır: ara diziler matris boyunda olmasın
        u[i] = goz_arasi_m(x[i], y[i], x, y)
    return u


def _sure(malli, goz_malli, uzaklik, tasima_sn) -> np.ndarray:
    """Hareketin süresi: mallı ürün başına taşıma ve yürüyüş, iki mallının takasında bir taşıma daha."""
    tasinan = malli + goz_malli
    return (tasinan + malli * goz_malli) * tasima_sn + tasinan * uzaklik / YURUME_HIZI


def _kazanc(satir, bedel, malli, goz_satir, goz_bedel, goz_malli, uzaklik, tasima_sn) -> np.ndarray:
    """Ürünün (ilk üçü) göze (sonraki üçü: sahibinin satırı ve malı, gözün bedeli) geçmesi. İki yönden bit bit aynıdır."""
    return np.round((satir - goz_satir) * (bedel - goz_bedel) - _sure(malli, goz_malli, uzaklik, tasima_sn), HANE)


def _yer_denetle(yer: np.ndarray, goz_sayisi: int) -> None:
    if ((yer < 0) | (yer >= goz_sayisi)).any():
        raise ValueError("olmayan göz")
    if len(np.unique(yer)) != len(yer):
        raise ValueError("bir gözde iki ürün")


def _yurut(yer: np.ndarray, satir, bedel, malli, uzaklik, tasima_sn) -> Iterator[Hareket]:
    """Hareketleri `yer`'e yazarak yürütür."""
    satir, bedel = np.asarray(satir, float), np.asarray(bedel, float)
    n, m = len(yer), len(bedel)
    _yer_denetle(yer, m)
    if not n:
        return
    malli = np.asarray(malli, bool).astype(float)
    sahip = np.full(m, -1)
    goz_satir, goz_malli = np.zeros(m), np.zeros(m)  # boş göz: satırı olmayan malsız ürün
    sahip[yer], goz_satir[yer], goz_malli[yer] = np.arange(n), satir, malli

    kazanc = np.empty((n, m))
    # ürünün en iyi hareketi; `eski` ise `en` yalnız üst sınırdır
    en, en_goz, eski = np.zeros(n), np.zeros(n, np.int64), np.zeros(n, bool)

    def bak(i: int) -> None:
        en_goz[i] = kazanc[i].argmax()
        en[i], eski[i] = kazanc[i, en_goz[i]], False

    def yenile(i: int) -> None:
        kazanc[i] = _kazanc(satir[i], bedel[yer[i]], malli[i], goz_satir, bedel, goz_malli, uzaklik[yer[i]], tasima_sn)
        bak(i)

    for i in range(n):
        yenile(i)
    while en[i := int(en.argmax())] > 0:  # argmax eşitlikte ilkini, küçük numarayı verir
        if eski[i]:
            bak(i)
            continue
        a, g = int(yer[i]), int(en_goz[i])
        j = int(sahip[g])
        yield Hareket(i, g, float(en[i]), float(_sure(malli[i], goz_malli[g], uzaklik[a, g], tasima_sn)))
        yer[i], sahip[g], sahip[a] = g, i, j
        if j >= 0:
            yer[j] = a
        for dizi in (goz_satir, goz_malli):
            dizi[a], dizi[g] = dizi[g], dizi[a]
        urun_bedel = bedel[yer]
        for s in (a, g):
            k = _kazanc(satir, urun_bedel, malli, goz_satir[s], bedel[s], goz_malli[s], uzaklik[s][yer], tasima_sn)
            kazanc[:, s] = k
            iyi = (k > en) | ((k == en) & (s < en_goz) & ~eski)
            eski |= (en_goz == s) & (k < en)
            eski[k > en] = False  # üst sınırı geçen kazanç kesindir
            en[iyi], en_goz[iyi] = k[iyi], s
        yenile(i)
        if j >= 0:
            yenile(j)


def hareketler(yer: np.ndarray, satir: np.ndarray, bedel: np.ndarray, malli: np.ndarray, uzaklik: np.ndarray,
               tasima_sn: float = TASIMA_SN) -> Iterator[Hareket]:
    """`iyilestir`'in hareketleri, yapıldıkları sırayla."""
    return _yurut(np.array(yer, np.int64), satir, bedel, malli, uzaklik, tasima_sn)


def iyilestir(yer: np.ndarray, satir: np.ndarray, bedel: np.ndarray, malli: np.ndarray, uzaklik: np.ndarray,
              tasima_sn: float = TASIMA_SN, kayit: list | None = None) -> np.ndarray:
    """Hareketler bitince ürün -> göz numarası; `yer` değişmez. `kayit` verilirse hareketler sırayla ona eklenir.

    Ürün başına `yer`, beklenen `satir` ve `malli`; göz başına `bedel` (sn/satır); göz × göz `uzaklik` (m, simetrik)."""
    sonuc = np.array(yer, np.int64)
    for h in _yurut(sonuc, satir, bedel, malli, uzaklik, tasima_sn):
        if kayit is not None:
            kayit.append(h)
    return sonuc

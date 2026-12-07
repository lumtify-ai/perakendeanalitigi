"""K2 Pencere: seferler K1'inkiler; her seferde sıra ve kalkış teslim penceresine göre seçilir.

Aday sıralar K1'in sırası ve onun "öne alma" dizisidir: bir adayın planlanan çizelgesinde
(`ayar.guvenlik_dk` ile) ilk ihlalli durak (teslimi `pencere_bit − guvenlik_dk`'yı aşan ya da güne
kayan) bir öne alınır ve yeni aday olur; ihlalli durak yoksa, ilk duraksa ya da sıra daha önce
görüldüyse dizi biter, en çok n² adım.

Bir sıranın kalkışı basamaklıdır (Ruling R7; büyük pay bir seferi küçük paydan riskli yapmaz):
1. `ayar.guvenlik_dk` payında ihlalsiz kalkış varsa onların en geçi (`zaman.en_gec_kalkis`).
2. Yoksa `IZGARA_GUVENLIK_DK`'nın daha küçük paylarından ihlalsiz kalkışı olan en büyüğünün en geç
   ihlalsiz kalkışı.
3. Hiçbir payda (0 dahil) yoksa `kalkis_adaylari` arasında pay 0'da ihlali en az olan; eşitlikte
   TL'si düşük, sonra erken olan. Aynı sıra ve araçta TL süreyle artar; süre karşılaştırılır.

Sıralar arasında seçim sözlük sırasıyla en küçük (tutturulan pay büyükten küçüğe — 3. basamak
hepsinden sonra —, pay 0'daki ihlal, planlanan TL); TL eşitliği `EPS` içinde, eşitlikte önceki
aday. Pay 0'daki ihlal yalnız 3. basamakta sıfırdan büyüktür.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from typing import NamedTuple

import pandas as pd
from perakende_veri.lojistik.sabitler import DEPO_HAZIR_DK

from . import sira, zaman
from .ayar import Ayar
from .girdi import KolGirdisi
from .sabitler import EPS, IZGARA_GUVENLIK_DK


class Kalkis(NamedTuple):
    cikis_dk: float
    pay_dk: int | None  # ihlalsiz tutturulan güvenlik payı; None: hiçbir payda ihlalsiz değil
    ihlal0: int         # pay 0 ile planlanan ihlal (pay tutturulduysa 0)


def kalkis_adaylari(duraklar: Sequence[str], arac_tipi: str, g: KolGirdisi, ayar: Ayar) -> list[float]:
    """3. basamağın kalkışları, geçten erkene, tekrarsız: ızgara, `DEPO_HAZIR_DK` ve sıranın Lumoda
    kuralıyla kalkışı (K1'in kalkışı; böylece K1'in sırası K1'den fazla ihlal vermez)."""
    k = [*zaman.kalkis_izgarasi(duraklar, arac_tipi, g, ayar), float(DEPO_HAZIR_DK),
         zaman.lumoda_kalkisi(duraklar[0], arac_tipi, g)]
    return sorted(set(k), reverse=True)


def paylar_basamagi(guvenlik_dk: int) -> list[int]:
    """1. ve 2. basamağın denediği paylar, büyükten küçüğe: kendi payı ve ızgaranın küçükleri."""
    return [guvenlik_dk, *sorted((x for x in IZGARA_GUVENLIK_DK if x < guvenlik_dk), reverse=True)]


def kalkis(duraklar: Sequence[str], paylar: Sequence[float], arac_tipi: str, g: KolGirdisi,
           ayar: Ayar) -> Kalkis:
    """Sıranın kalkışı, modül belgesindeki üç basamakla."""
    for pay in paylar_basamagi(ayar.guvenlik_dk):
        k = zaman.en_gec_kalkis(duraklar, paylar, arac_tipi, g, dataclasses.replace(ayar, guvenlik_dk=pay))
        if k is not None:
            return Kalkis(k, pay, 0)
    en_iyi = None
    for k in kalkis_adaylari(duraklar, arac_tipi, g, ayar):
        c = zaman.cizelge(duraklar, paylar, arac_tipi, k, g)
        if (en_iyi is None or c.ihlal < en_iyi[0]
                or (c.ihlal == en_iyi[0] and c.sure_dk < en_iyi[1] - EPS)
                or (c.ihlal == en_iyi[0] and abs(c.sure_dk - en_iyi[1]) <= EPS and k < en_iyi[2])):
            en_iyi = (c.ihlal, c.sure_dk, k)
    return Kalkis(en_iyi[2], None, en_iyi[0])


def ilk_ihlal(duraklar: Sequence[str], paylar: Sequence[float], arac_tipi: str, cikis_dk: float,
              g: KolGirdisi, guvenlik_dk: int) -> int | None:
    """Planlanan ilk ihlalli durağın sırası (0'dan); yoksa `None`. Bir durağın çizelgesi
    ondan sonrakilere bağlı olmadığından ön ekin ihlali o durağa kadar olanlarınkidir."""
    if zaman.cizelge(duraklar, paylar, arac_tipi, cikis_dk, g, guvenlik_dk=guvenlik_dk).ihlal == 0:
        return None
    for j in range(len(duraklar)):
        if zaman.cizelge(duraklar[:j + 1], paylar[:j + 1], arac_tipi, cikis_dk, g,
                         guvenlik_dk=guvenlik_dk).ihlal > 0:
            return j
    raise AssertionError("ön eklerde ihlal bulunamadı")  # pragma: no cover


def sefer_tl(tarih, rota_no, kaynak, tip, cikis_dk, duraklar, paylar, g) -> float:
    """Seferin planlanan TL'si (kiralık primi sefer kümesine bağlı; adaylar arasında sabittir)."""
    p = sira.plan_kur([(tarih, rota_no, kaynak, tip, cikis_dk, duraklar, paylar)], pd.DataFrame())
    return float(zaman.plan_seferleri(p, g).tl.iloc[0])


def sira_anahtari(k: Kalkis) -> tuple[int, int]:
    """Sıralar arasında seçimin TL'den önceki kısmı: tutturulan pay büyükten küçüğe, sonra
    pay 0'daki ihlal (3. basamak bütün paylardan sonra gelir)."""
    return (-k.pay_dk if k.pay_dk is not None else 1, k.ihlal0)


def sefer_sec(tarih, rota_no, kaynak, tip, duraklar: list[str], paylar: list[float],
              g: KolGirdisi, ayar: Ayar):
    """K1 sırasıyla verilen seferin K2 sırası ve kalkışı: `(duraklar, paylar, cikis_dk)`."""
    n = len(duraklar)
    en_iyi = None
    gorulen = set()
    r, p = list(duraklar), list(paylar)
    for _ in range(n * n + 1):
        gorulen.add(tuple(r))
        k = kalkis(r, p, tip, g, ayar)
        anahtar = sira_anahtari(k)
        tl = sefer_tl(tarih, rota_no, kaynak, tip, k.cikis_dk, r, p, g)
        if (en_iyi is None or anahtar < en_iyi[0]
                or (anahtar == en_iyi[0] and tl < en_iyi[1] - EPS)):
            en_iyi = (anahtar, tl, list(r), list(p), k.cikis_dk)
        j = ilk_ihlal(r, p, tip, k.cikis_dk, g, ayar.guvenlik_dk)
        if j is None or j == 0:
            break
        r[j - 1], r[j] = r[j], r[j - 1]
        p[j - 1], p[j] = p[j], p[j - 1]
        if tuple(r) in gorulen:
            break
    return en_iyi[2], en_iyi[3], en_iyi[4]


def k2_pencere(g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
    """K2: K1'in seferleri; sıra öne alma adaylarından, kalkış basamaklı (R7)."""
    k1 = sira.k1_sira(g, ayar)
    rotalar = []
    for tarih, rota_no, kaynak, tip, duraklar, paylar in sira.seferler(k1):
        r, p, k = sefer_sec(tarih, rota_no, kaynak, tip, duraklar, paylar, g, ayar)
        rotalar.append((tarih, rota_no, kaynak, tip, k, r, p))
    _, parsiyel = sira.lumoda(g)
    return sira.plan_kur(rotalar, parsiyel)

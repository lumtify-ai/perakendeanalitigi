"""K2 Pencere: seferler K1'inkiler; her seferde sıra ve kalkış teslim penceresine göre seçilir.

Aday sıralar K1'in sırası ve onun "öne alma" dizisidir: bir adayın planlanan çizelgesinde ilk
ihlalli durak (teslimi `pencere_bit − guvenlik_dk`'yı aşan ya da güne kayan) bir öne alınır ve
yeni aday olur; ihlalli durak yoksa, ilk duraksa ya da sıra daha önce görüldüyse dizi biter,
en çok n² adım.

Adayın kalkışı `zaman.en_gec_kalkis`'tir (ihlalsiz en geç kalkış). O yoksa ihlali en aza indiren
kalkışların en geçi: adaylar `zaman.kalkis_izgarasi`, `DEPO_HAZIR_DK` ve sıranın Lumoda kuralıyla
kalkışı (K1'in kalkışı; böylece K1'in sırası K1'den fazla ihlal vermez). Seçim sözlük sırasıyla
en küçük (planlanan `ihlal`, planlanan TL); TL eşitliği `EPS` içinde, eşitlikte önceki aday.
`ihlal` ve kalkış `ayar.guvenlik_dk` ile planlanır.
"""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd
from perakende_veri.lojistik.sabitler import DEPO_HAZIR_DK

from . import sira, zaman
from .ayar import Ayar
from .girdi import KolGirdisi
from .sabitler import EPS


def kalkis_adaylari(duraklar: Sequence[str], arac_tipi: str, g: KolGirdisi, ayar: Ayar) -> list[float]:
    """İhlalsiz kalkış yoksa bakılan kalkışlar, geçten erkene, tekrarsız."""
    k = [*zaman.kalkis_izgarasi(duraklar, arac_tipi, g, ayar), float(DEPO_HAZIR_DK),
         zaman.lumoda_kalkisi(duraklar[0], arac_tipi, g)]
    return sorted(set(k), reverse=True)


def kalkis(duraklar: Sequence[str], paylar: Sequence[float], arac_tipi: str, g: KolGirdisi,
           ayar: Ayar) -> float:
    """Sıranın kalkışı: ihlalsiz en geç kalkış; o yoksa ihlali en aza indirenlerin en geçi."""
    k = zaman.en_gec_kalkis(duraklar, paylar, arac_tipi, g, ayar)
    if k is not None:
        return k
    en_iyi = None
    for k in kalkis_adaylari(duraklar, arac_tipi, g, ayar):  # geçten erkene: ilk en az, en geçtir
        ihlal = zaman.cizelge(duraklar, paylar, arac_tipi, k, g, guvenlik_dk=ayar.guvenlik_dk).ihlal
        if en_iyi is None or ihlal < en_iyi[0]:
            en_iyi = (ihlal, k)
    return en_iyi[1]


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


def _tl(tarih, rota_no, kaynak, tip, cikis_dk, duraklar, paylar, g) -> float:
    """Seferin planlanan TL'si (kiralık primi sefer kümesine bağlı; adaylar arasında sabittir)."""
    p = sira.plan_kur([(tarih, rota_no, kaynak, tip, cikis_dk, duraklar, paylar)], pd.DataFrame())
    return float(zaman.plan_seferleri(p, g).tl.iloc[0])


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
        ihlal = zaman.cizelge(r, p, tip, k, g, guvenlik_dk=ayar.guvenlik_dk).ihlal
        tl = _tl(tarih, rota_no, kaynak, tip, k, r, p, g)
        if (en_iyi is None or ihlal < en_iyi[0]
                or (ihlal == en_iyi[0] and tl < en_iyi[1] - EPS)):
            en_iyi = (ihlal, tl, list(r), list(p), k)
        j = ilk_ihlal(r, p, tip, k, g, ayar.guvenlik_dk)
        if j is None or j == 0:
            break
        r[j - 1], r[j] = r[j], r[j - 1]
        p[j - 1], p[j] = p[j], p[j - 1]
        if tuple(r) in gorulen:
            break
    return en_iyi[2], en_iyi[3], en_iyi[4]


def k2_pencere(g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
    """K2: K1'in seferleri; sıra öne alma adaylarından, kalkış en geç ihlalsiz."""
    k1 = sira.k1_sira(g, ayar)
    rotalar = []
    for tarih, rota_no, kaynak, tip, duraklar, paylar in sira.seferler(k1):
        r, p, k = sefer_sec(tarih, rota_no, kaynak, tip, duraklar, paylar, g, ayar)
        rotalar.append((tarih, rota_no, kaynak, tip, k, r, p))
    _, parsiyel = sira.lumoda(g)
    return sira.plan_kur(rotalar, parsiyel)

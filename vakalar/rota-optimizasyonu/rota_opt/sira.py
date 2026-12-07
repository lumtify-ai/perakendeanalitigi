"""K1 Sıra: Lumoda'nın seferleri aynı kalır (üyeler, `rota_no`, araç tipi, `pay`); her seferin
içinde durak sırası gidiş-dönüş km'sini (`mesafe.km`, `DEPO` → duraklar → `DEPO`) en aza indirir.

- Durak sayısı `ayar.tam_sayim_esigi`'ni aşmıyorsa bütün sıralar sayılır; eşit km'de (`EPS` içinde)
  `teslimat_id` dizisi sözlük sırasıyla en küçük olan seçilir.
- Daha büyük seferde Lumoda'nın sırasından başlayan ilk iyileştirmeli 2-opt: (i, j) çiftleri
  sözlük sırasıyla taranır, km'yi `EPS`'ten fazla düşüren ilk ters çevirme uygulanır ve tarama
  baştan başlar; iyileşme kalmayınca durulur.

Kalkış yeni ilk durağın Lumoda kuralıyla kalkışıdır (`zaman.lumoda_kalkisi`). Parsiyel satırlar
olduğu gibi kalır.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from itertools import permutations

import numpy as np
import pandas as pd

from . import zaman
from .ayar import Ayar
from .girdi import KolGirdisi
from .sabitler import EPS, PARSIYEL


def _dugumler(duraklar: Sequence[str], b: zaman.Baglam) -> list[int]:
    try:
        return [b.teslimat[t].hedef_no for t in duraklar]
    except KeyError as e:
        raise ValueError(f"girdide olmayan teslimat_id: {e.args[0]}") from None


def _km(dugumler: Sequence[int], b: zaman.Baglam) -> float:
    yol = [b.depo, *dugumler, b.depo]
    return float(sum(b.km[a][c] for a, c in zip(yol, yol[1:])))


def tur_km(duraklar: Sequence[str], g: KolGirdisi) -> float:
    """`DEPO` → `duraklar` (teslimat_id, sırayla) → `DEPO` km'si."""
    b = zaman.baglam(g)
    return _km(_dugumler(duraklar, b), b)


@lru_cache(maxsize=None)
def _permutasyonlar(n: int) -> np.ndarray:
    """0..n-1'in bütün permütasyonları, sözlük sırasıyla (satır başına bir sıra)."""
    return np.array(list(permutations(range(n))), dtype=np.int16).reshape(-1, n)


def tam_sayim(duraklar: Sequence[str], g: KolGirdisi) -> list[str]:
    """Bütün sıralar arasında km'si en küçük olan; eşitlikte sözlük sırasıyla ilk."""
    b = zaman.baglam(g)
    ids = sorted(duraklar)
    n = len(ids)
    yer = [b.depo, *_dugumler(ids, b)]  # 0: depo, 1..n: duraklar (sıralı kimlik)
    m = np.array([[b.km[a][c] for c in yer] for a in yer])
    p = _permutasyonlar(n) + 1
    km = m[0, p[:, 0]] + m[p[:, -1], 0]
    for k in range(n - 1):
        km = km + m[p[:, k], p[:, k + 1]]
    i = int(np.flatnonzero(km <= km.min() + EPS)[0])
    return [ids[j - 1] for j in p[i]]


def iki_opt(duraklar: Sequence[str], g: KolGirdisi) -> list[str]:
    """Verilen sıradan ilk iyileştirmeli 2-opt; hiçbir ters çevirme km'yi `EPS`'ten fazla
    düşürmeyene dek."""
    b = zaman.baglam(g)
    r = list(duraklar)
    d = _dugumler(r, b)
    n = len(r)
    simdi = _km(d, b)
    iyilesti = True
    while iyilesti:
        iyilesti = False
        for i in range(n - 1):
            for j in range(i + 1, n):
                aday = d[:i] + d[i:j + 1][::-1] + d[j + 1:]
                km = _km(aday, b)
                if km < simdi - EPS:
                    r = r[:i] + r[i:j + 1][::-1] + r[j + 1:]
                    d, simdi, iyilesti = aday, km, True
                    break
            if iyilesti:
                break
    return r


def sirala(duraklar: Sequence[str], g: KolGirdisi, tam_sayim_esigi: int) -> list[str]:
    """Seferin K1 sırası: eşiğe kadar tam sayım, üstünde 2-opt."""
    if len(duraklar) <= tam_sayim_esigi:
        return tam_sayim(duraklar, g)
    return iki_opt(duraklar, g)


def seferler(plan: pd.DataFrame):
    """Planın rotalı seferleri, (tarih, rota_no) sırasıyla:
    `(tarih, rota_no, kaynak, arac_tipi, duraklar, paylar)`; duraklar `sira`'yla."""
    r = plan[plan.arac_tipi != PARSIYEL].sort_values(["tarih", "rota_no", "sira", "teslimat_id"],
                                                    kind="stable")
    for (tarih, rota_no), d in r.groupby(["tarih", "rota_no"], sort=True):
        yield (tarih, int(rota_no), d.kaynak.iloc[0], d.arac_tipi.iloc[0],
               list(d.teslimat_id), [float(x) for x in d.pay])


# Planın sütun tipleri (K0'ınkiyle aynı); boş parçalar birleştirmeye girmez, tipler sabit kalır.
_TIPLER = {"tarih": "datetime64[ns]", "rota_no": "int64", "kaynak": "object", "arac_tipi": "object",
           "cikis_dk": "float64", "sira": "int64", "teslimat_id": "object", "pay": "float64"}


def plan_kur(rotalar, parsiyel: pd.DataFrame) -> pd.DataFrame:
    """`(tarih, rota_no, kaynak, arac_tipi, cikis_dk, duraklar, paylar)` seferlerinden ve
    parsiyel satırlardan plan. Kalkış ilk durağın satırında, `sira` 1'den; satırlar
    (tarih, rota_no, sira, teslimat_id) sırasıyla."""
    from .kollar import PLAN_SIRASI, PLAN_SUTUNLARI  # kollar bu modülü kayıt için içe aktarır

    satir = [(tarih, rota_no, kaynak, tip, cikis if j == 0 else np.nan, j + 1, t, pay)
             for tarih, rota_no, kaynak, tip, cikis, duraklar, paylar in rotalar
             for j, (t, pay) in enumerate(zip(duraklar, paylar))]
    parcalar = [x.loc[:, list(PLAN_SUTUNLARI)].astype(_TIPLER)
                for x in (parsiyel, pd.DataFrame(satir, columns=list(PLAN_SUTUNLARI))) if len(x)]
    if not parcalar:  # ne rotalı sefer ne parsiyel: boş ama tipli plan
        return pd.DataFrame(columns=list(PLAN_SUTUNLARI)).astype(_TIPLER)
    p = pd.concat(parcalar, ignore_index=True) if len(parcalar) > 1 else parcalar[0]
    return p.sort_values(PLAN_SIRASI, kind="stable").reset_index(drop=True)


def lumoda(g: KolGirdisi) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lumoda'nın planı (K0) ve onun parsiyel satırları."""
    from .kollar import k0_lumoda  # kollar bu modülü kayıt için içe aktarır

    k0 = k0_lumoda(g)
    return k0, k0[k0.arac_tipi == PARSIYEL]


def k1_sira(g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
    """K1: Lumoda'nın seferleri, sefer içinde km'yi en aza indiren sıra, Lumoda kuralıyla kalkış."""
    k0, parsiyel = lumoda(g)
    rotalar = []
    for tarih, rota_no, kaynak, tip, duraklar, paylar in seferler(k0):
        pay = dict(zip(duraklar, paylar))
        yeni = sirala(duraklar, g, ayar.tam_sayim_esigi)
        rotalar.append((tarih, rota_no, kaynak, tip, zaman.lumoda_kalkisi(yeni[0], tip, g),
                        yeni, [pay[t] for t in yeni]))
    return plan_kur(rotalar, parsiyel)

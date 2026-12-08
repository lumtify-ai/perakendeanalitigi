"""Ölçüm: katmanın rota ölçümü, üstüne geç sayısı ve geç koşulu (Global Constraints, spec §4.2).

Geç sayısı iki kümenin birleşiminin büyüklüğüdür:
- rotalı teslimatlarda `pencere_ihlali` ya da `gun_kaymasi` olanlar (bir payı ihlalliyse teslimat
  ihlallidir);
- Lumoda'nın rotalı gönderdiği (`lumoda_olcum.durak`) ama kolun herhangi bir payını parsiyele
  ittiği teslimatlar. Parsiyelin zaman modeli yoktur: itilen teslimat sayılmasaydı zamanında pay
  paydayı küçülterek yükselirdi (Review Focus 3).
Lumoda'nın parsiyel gönderdiğini rotalı taşımak serbesttir; o teslimat geç olursa ilk kümeye girer.

Koşul: kol, her yolda geç sayısı aynı yoldaki Lumoda'nınkini aşmıyorsa geçer.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import pandas as pd
from perakende_veri.lojistik.olc import rota_olc, yollarda_olc
from perakende_veri.lojistik.rota import RotaOlcumu

from .sabitler import YOLLAR


def gec_kumeleri(olcum: RotaOlcumu, lumoda_olcum: RotaOlcumu) -> tuple[set, set]:
    """Rotalı geç teslimatlar (pencere ihlali ya da gün kayması) ve Lumoda'nın rotalısından parsiyele itilenler."""
    d = olcum.durak
    gec = set(d.teslimat_id[d.pencere_ihlali | d.gun_kaymasi])
    itilen = set(lumoda_olcum.durak.teslimat_id) & set(olcum.parsiyel.teslimat_id)
    return gec, itilen


def gec_sayisi(olcum: RotaOlcumu, lumoda_olcum: RotaOlcumu) -> int:
    """Rotalı geç teslimatlar ∪ Lumoda'nın rotalısından parsiyele itilenler; birleşim bir kez sayar."""
    gec, itilen = gec_kumeleri(olcum, lumoda_olcum)
    return len(gec | itilen)


def olc_gec(plan: pd.DataFrame, veri, yol: int, lumoda_olcum: RotaOlcumu) -> RotaOlcumu:
    """`rota_olc` ve `ozet`'e `gec` (birleşim), `gec_rotali` ve `itilen`. `lumoda_olcum` aynı
    yolda, aynı günlerde Lumoda'nın (K0) ölçümüdür."""
    o = rota_olc(plan, veri, yol)
    gec, itilen = gec_kumeleri(o, lumoda_olcum)
    o.ozet.update(gec=len(gec | itilen), gec_rotali=len(gec), itilen=len(itilen))
    return o


def yollarda(plan: pd.DataFrame, veri, lumoda_olcumleri: Mapping[int, RotaOlcumu],
             yollar: Sequence[int] = YOLLAR) -> pd.DataFrame:
    """Planı her yolda `olc_gec` ile ölçer; her yolda o yolun Lumoda ölçümüyle. Yol başına özet
    (indeks `yol`). Lumoda ölçümü eksik yol `ValueError`."""
    eksik = [y for y in yollar if y not in lumoda_olcumleri]
    if eksik:
        raise ValueError(f"Lumoda ölçümü olmayan yol: {eksik}")
    return yollarda_olc(lambda p, v, y: olc_gec(p, v, y, lumoda_olcumleri[y]), plan, veri, yollar)


@dataclass(frozen=True)
class Kosul:
    tutan_yol: int        # geç sayısı Lumoda'nınkini aşmayan yol sayısı
    gecti: bool           # her yolda tuttu
    asim: dict[int, int]  # tutmayan yol -> Lumoda'yı kaç geçle aştı


def kosul(kol: pd.DataFrame, lumoda: pd.DataFrame) -> Kosul:
    """`kol` ve `lumoda` `yollarda` çıktısıdır (indeks `yol`, sütun `gec`). Yol kümeleri aynı olmalı."""
    if len(kol) == 0 or set(kol.index) != set(lumoda.index):
        raise ValueError(f"yollar farklı ya da boş: kol {sorted(kol.index)}, Lumoda {sorted(lumoda.index)}")
    fark = kol.gec - lumoda.gec.reindex(kol.index)
    asim = {int(y): int(f) for y, f in fark.sort_index().items() if f > 0}
    return Kosul(tutan_yol=int(len(fark) - len(asim)), gecti=not asim, asim=asim)

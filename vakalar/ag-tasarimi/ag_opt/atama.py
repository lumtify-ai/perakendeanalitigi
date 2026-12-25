"""Hangi mağaza hangi tesisten beslenir: en erken varan (`hiz`) ya da en ucuz (`maliyet`). İkisi de mağaza -> tesis döner."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd
from perakende_veri.lojistik import ag

from . import tasima
from .tasima import Kural


def hiz(acik: Sequence[str], veri) -> dict[str, str]:
    """Motorun varsayılanı: en erken varan tesis, eşitlikte yolu kısa olan."""
    t = veri.tablolar
    return ag.varsayilan_atama(acik, t["dugum"], t["mesafe"], t["aday_tesis"]).to_dict()


def maliyet(acik: Sequence[str], veri, kural: Kural, gunler) -> dict[str, str]:
    """Şehir, `gunler`'deki malını en ucuza götüren tesise bağlanır; şehir bölünmez (spec §4.2).

    Her tesis için bütün mağazalar ona bağlıymış gibi plan kurulur; şehrin bedeli planlanan son ayak + ana hattın palet
    payı + elden geçirmedir. Ana hat bütün mağazaların paletine bölünür, yani dolu sayılır (tesisin lehine). Eşitlikte ve o
    günlerde teslimatı olmayan şehirde Gebze."""
    t = veri.tablolar
    magaza = t["dugum"].loc[t["dugum"].tip == "magaza", ["dugum_id", "sehir"]].rename(columns={"dugum_id": "magaza_id"})
    teslimat = t["teslimat"][t["teslimat"].tarih.isin(pd.DatetimeIndex(gunler))]
    sehir = magaza.set_index("magaza_id").sehir
    bedel = {}
    for x in (ag.GEBZE, *(x for x in acik if x != ag.GEBZE)):
        kaynak = ag.tesis_dugumu(x)
        plan = kural(teslimat, magaza, t["mesafe"], t["magaza_teslim"], kaynak=kaynak)
        tl = teslimat.teslimat_id.map(tasima.teslimat_bedeli(plan, teslimat, t, kaynak))
        bedel[x] = (tl + teslimat.palet * _palet_bedeli(x, teslimat, t)).groupby(teslimat.hedef.map(sehir)).sum()
    secim = pd.DataFrame(bedel).idxmin(axis=1)  # eşitlikte ilk sütun: Gebze
    return sehir.map(secim).fillna(ag.GEBZE).to_dict()


def _palet_bedeli(tesis: str, teslimat: pd.DataFrame, tablolar) -> float:
    """Malı tesisten geçirmenin palet başına bedeli: ana hat (aktarmaya her gün, depoya haftada bir, tam tırlarla) ve elden
    geçirme. Gebze'de 0."""
    if tesis == ag.GEBZE:
        return 0.0
    a = tablolar["aday_tesis"].set_index("tesis_id").loc[tesis]
    tarih = teslimat.tarih
    donem = tarih if a.tur == ag.AKTARMA else tarih - pd.to_timedelta(tarih.dt.weekday, unit="D")
    tir_palet = tablolar["arac_tipi"].set_index("arac_tipi").palet[ag.ANA_HAT_ARACI]
    tir = np.ceil(teslimat.palet.groupby(donem).sum() / tir_palet).sum()
    tir_tl = tablolar["ana_hat_tarifesi"].set_index("tesis_id").tir_sefer_tl[tesis]
    return float(tir * tir_tl / teslimat.palet.sum() + a.el_degistirme_tl_palet)

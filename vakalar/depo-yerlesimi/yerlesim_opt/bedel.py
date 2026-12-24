"""Gözün satır başına bedeli ve gözlerin ucuzdan pahalıya sırası (spec §4.3).

    bedel(göz) = alfa × (sevk alanından göze gidip dönme süresi) + arama(seviye)

`alfa`, turun kaç göze bölündüğünü özetler: tek satırlı tur gidip dönmenin tamamını öder (1), dolu arabada bir satır onun
küçük bir parçasını. Süreler deponun kayıtlarından kestirilmiştir (`arama.Kestirim`).

Eşit bedelli gözlerin sırası sabit, karışık bir sıradır. Bir rafın sekiz gözü sevk alanına eşit uzaktır; eşitlik göz
numarasıyla bozulsaydı en alttaki öne geçer, yalnız mesafeye bakan kol yükseklikten de kazanırdı.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .arama import SEVIYELER, Kestirim
from .mesafe import gidis_donus_m

KARISIK_TOHUM = 20261224
HANE = 6  # sn; bunun altındaki fark kayan nokta gürültüsüdür, bedeller eşittir


def goz_bedeli(lokasyon: pd.DataFrame, kestirim: Kestirim, alfa: float, arama: bool = True) -> np.ndarray:
    """Göz başına sn/satır, `lokasyon`'un satır sırasında. `arama=False`: yalnız mesafe."""
    bedel = alfa * gidis_donus_m(lokasyon) * kestirim.yurume_sn_m
    if arama:
        bedel = bedel + np.asarray(kestirim.seviye_sn)[lokasyon.seviye.to_numpy() - SEVIYELER[0]]
    return bedel


def karisik_sira(lokasyon: pd.DataFrame) -> np.ndarray:
    """Göz başına karışık sıradaki yeri (0 … n − 1). Yalnız `lokasyon_no`'dan çekilir: seviyeye ve satır sırasına bakmaz."""
    sira = np.empty(len(lokasyon), np.int64)
    sira[np.argsort(lokasyon.lokasyon_no.to_numpy())] = np.random.default_rng(KARISIK_TOHUM).permutation(len(lokasyon))
    return sira


def ucuzdan(lokasyon: pd.DataFrame, bedel: np.ndarray) -> np.ndarray:
    """Göz kimlikleri, bedeli küçük olandan başlayarak; eşitlikte karışık sıra."""
    return lokasyon.lokasyon_id.to_numpy(object)[np.lexsort((karisik_sira(lokasyon), np.round(bedel, HANE)))]

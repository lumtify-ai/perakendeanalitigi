"""Başka yerleşim (spec §4.5): Depo Yerleşimi'nin sezon başında dizen önerisi, Y2.

Diziliş yan vakanın kendi işlevleriyle (`yerlesim_opt`, değiştirilmeden) baştan kurulur; onun `cikti/`'si okunmaz. Ayarı
yan vakanın dolu araba için seçtiğidir: hız penceresi 2 hafta, α 0,2.
"""

from __future__ import annotations

import pandas as pd
from yerlesim_opt import arama, dizilis, kollar
from yerlesim_opt.kosucu import butun_oku
from yerlesim_opt.sabitler import GECMIS

W = 2
ALFA = 0.2
YONTEM = "D"  # dolu araba


def kur(pencere) -> tuple[pd.DataFrame, dict]:
    """Y2'nin tablosu ve künyesi. Tablo pencereden önceki günü de Lumoda'nın yerleşimiyle taşır (`kollar.tablo`)."""
    kestirim = arama.kestir(butun_oku(*GECMIS), GECMIS)
    b = kollar.baglam(butun_oku(GECMIS[0], pencere[1]), pencere, kestirim, W, YONTEM)
    d = kollar.KOLLAR["Y2"].kur(b, kollar.YerlesimAyari(ALFA))
    dizilis.denetle(d, b.lokasyon)
    return d, {"w": W, "alfa": ALFA, "yontem": YONTEM, "ozet": dizilis.ozet(d), "kestirim": kestirim._asdict()}


def uzat(lumoda: pd.DataFrame, d: pd.DataFrame) -> pd.DataFrame:
    """`d`, ilk gününden önceki günler yayımlanan yerleşimle doldurulmuş: rezerve giden kollar verinin başından planlanır."""
    ilk = d.gecerli_bas.min()
    once = lumoda.loc[lumoda.gecerli_bas < ilk, dizilis.SUTUNLAR]
    once = once.assign(gecerli_bit=once.gecerli_bit.clip(upper=ilk - dizilis.BIR_GUN))
    return pd.concat([once, d[dizilis.SUTUNLAR]], ignore_index=True)

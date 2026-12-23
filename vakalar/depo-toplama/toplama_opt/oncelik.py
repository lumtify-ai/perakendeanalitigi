"""K5'in kuyruk önceliği için üç kural. Turlar üçünde de aynıdır, yalnız planın `oncelik` sütunu değişir.

Boşalan toplayıcı hazır zincirlerden önceliği en küçük olanı alır. Kural neyin önce geldiğini söyler:

- **`bugunku`**: en erken kesim − zincirin planlanan süresi (`kesim.oncelikli`): en geç başlama anı. K4 ve K5'in
  kuralıdır; bu adla kurulan plan K5'in planının kendisidir.
- **`gece_once`**: gece havuzu, yani günün ilk vardiyası açıldığında serbest olan online turlar, o günün bütün
  öbür işlerinin önündedir. İki öbeğin kendi içindeki sıra bugünküdür.
- **`yalin_kesim`**: turdaki en erken kesimin kendisi (spec §4.5'in ilk hali). Online işin kesimi 16:00, mağaza
  emrininki 18:00'dir: aynı gün kesimi olan online iş mağazadan öncedir, akşam düşeninki ertesi gün olduğundan
  sonradır. Eşit kesimlerde sıra planın tur numarasıdır (serbest kalma sırası).

Kural yalnız kendi turuna ve vardiya takvimine bakar; sonradan düşen sipariş başka turun önceliğini değiştirmez.

Bu modül uzun koşudan sonra yazıldı ve kol anahtarına girmez (`kosucu.anahtarlar`); K4 ve K5 onu kullanmaz.
"""

from __future__ import annotations

from functools import partial

import numpy as np
import pandas as pd

from .ayar import Ayar
from .girdi import KolGirdisi
from .gruplama import planla_gruplar
from .kesim import Dalgalar, kesim_dalgalari, oncelikli
from .kollar import FonksiyonKol
from .yakinlik import Gruplayan, dalga_gruplari, gun_uclari
from .yerel import grupla_ve_iyilestir

# Öncelikler dakikadır, en büyüğü birkaç gündür; bu kadar geri çekilen tur kesin öndedir.
ONE_AL_DK = 1e6


def _bugunku(g: KolGirdisi, liste: pd.DataFrame, d: Dalgalar) -> np.ndarray:
    return liste.oncelik.to_numpy()


def _gece_once(g: KolGirdisi, liste: pd.DataFrame, d: Dalgalar) -> np.ndarray:
    uclar = gun_uclari(g.vardiya)
    acilis = pd.DatetimeIndex(liste.is_gunu).dayofweek.map({gun: bas for gun, (bas, _) in uclar.items()}).to_numpy()
    online = g.emir.online.to_numpy()[pd.Index(g.emir.emir_id).get_indexer(liste.emir_id)]
    return liste.oncelik.to_numpy() - ONE_AL_DK * (online & (liste.serbest_dk.to_numpy() <= acilis))


def _yalin_kesim(g: KolGirdisi, liste: pd.DataFrame, d: Dalgalar) -> np.ndarray:
    kesim = pd.Series(d.kesim[pd.Index(g.emir.emir_id).get_indexer(liste.emir_id)], index=liste.index)
    return kesim.groupby(liste.grup).transform("min").to_numpy(np.float64)


def _planla(kural, g: KolGirdisi, ayar: Ayar, gruplayan: Gruplayan | None = None) -> pd.DataFrame:
    d = kesim_dalgalari(g, ayar)
    liste = oncelikli(g, dalga_gruplari(g, d.serbest, d.tek, ayar, d.gun, gruplayan or grupla_ve_iyilestir), d, ayar)
    return planla_gruplar(g, liste.assign(oncelik=kural(g, liste, d)))


KURALLAR = {ad: FonksiyonKol(ad, partial(_planla, kural))
            for ad, kural in (("bugunku", _bugunku), ("gece_once", _gece_once), ("yalin_kesim", _yalin_kesim))}

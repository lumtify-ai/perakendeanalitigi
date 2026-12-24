"""Taşıma sayımı: ardışık iki yerleşimin farkından taşınan ürün, kapalı zincir, yürüyüş ve saat.

Bir ürünü bir gözden öbürüne taşımak sabit bir süre (`TASIMA_DK`, varsayım) ile iki göz arası yürüyüştür. **Taşınan
ürün** eski ve yeni yerleşimde de olan, gözü değişen, malı depoda (`malli`) üründür. Dönemin yeni ürününün ilk
yerleşmesi ve malı gelmemiş ürünün ayrılmış gözünün değişmesi taşıma değildir.

**Kapalı zincir** (iki ürünün takası, üç ürünün dönmesi) bir ek taşıma ister: ilk ürün önce boş göze konur. Eki yalnız
sabit süredir, yürüyüşü yoktur; ürün yolunun üstündeki boş gözde bekler. Malı olmayan ya da dönemden çıkan ürünün gözü
fiziksel olarak boştur, zinciri kapatmaz.

Taşıma gece yapılır, gün başlamadan biter: G gününün gecesi, G'nin yerleşimini bir önceki gününkinden kuran gecedir.
Dakika sonradan verilir (`saat`); duyarlılık aynı geceleri başka dakikayla yeniden fiyatlar.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import YURUME_HIZI

from .dizilis import BIR_GUN
from .mesafe import goz_arasi_m
from .sabitler import TASIMA_DK

# Mağazaların ilk dağıtımı lansmandan 3 gün önce toplanır: ürünün malı o gün depodadır
MAL_ONCE = 3 * BIR_GUN


class Gece(NamedTuple):
    urun: int  # taşınan ürün
    zincir: int  # kapalı zincir (her biri bir ek taşıma)
    yurume_m: float


def malli(gun, satir_ilk_gun: pd.Series, lansman: pd.Series) -> np.ndarray:
    """`gun`'ün gecesinde malı depoda olan ürünler: satırı `gun`'den önce görülmüş ya da lansmanı ≤ `gun` + 3 gün.

    `satir_ilk_gun` (ürün -> ilk satırının iş günü) verinin başından hesaplanır, pencerenin başından değil. `gun` ve
    sonrasının satırları sonucu değiştirmez."""
    gun = pd.Timestamp(gun)
    return satir_ilk_gun.index[satir_ilk_gun < gun].union(lansman.index[lansman <= gun + MAL_ONCE]).to_numpy(object)


def _kapali_zincir(eski: np.ndarray, yeni: np.ndarray) -> int:
    """`eski[i]` -> `yeni[i]` taşımalarının kapalı döngü sayısı. Bir gözden en çok bir ürün çıkar, bir göze en çok bir
    ürün girer; yol ya başladığı göze döner ya da boş gözde biter."""
    sonraki, n = dict(zip(eski.tolist(), yeni.tolist())), 0
    while sonraki:
        bas, goz = sonraki.popitem()
        while goz in sonraki:
            goz = sonraki.pop(goz)
        n += goz == bas
    return n


def gece(eski: pd.Series, yeni: pd.Series, malli: set | np.ndarray, lokasyon: pd.DataFrame) -> Gece:
    """Bir gecenin taşımaları; `eski` ve `yeni`: `urun_id -> lokasyon_id`, denetlenmiş (`dizilis.denetle`)."""
    ortak = eski.index.intersection(yeni.index)
    ortak = ortak[ortak.isin(list(malli))]
    a, b = (y.astype(object).reindex(ortak).to_numpy(object) for y in (eski, yeni))
    tasinan = a != b
    gozler = pd.Index(lokasyon.lokasyon_id)
    a, b = gozler.get_indexer(a[tasinan]), gozler.get_indexer(b[tasinan])
    if (a < 0).any() or (b < 0).any():
        raise ValueError("lokasyon tablosunda olmayan göz")
    x, y = lokasyon.x.to_numpy(), lokasyon.y.to_numpy()
    return Gece(len(a), _kapali_zincir(a, b), float(goz_arasi_m(x[a], y[a], x[b], y[b]).sum()))


def _gunun(d: pd.DataFrame, gun: pd.Timestamp) -> pd.Series:
    g = d[(d.gecerli_bas <= gun) & (d.gecerli_bit >= gun)]
    return pd.Series(g.lokasyon_id.to_numpy(object), index=g.urun_id.to_numpy(object)).sort_index()


def geceler(d: pd.DataFrame, pencere, satir_ilk_gun: pd.Series, lansman: pd.Series, lokasyon: pd.DataFrame) -> pd.DataFrame:
    """Penceredeki her değişim gecesi: `tarih, urun, zincir, yurume_m, gecis`.

    `tarih`, yeni yerleşimin geçerli olduğu ilk gündür. Bir önceki yerleşim tablonun kendisinden okunur; pencerenin ilk
    gecesi için bu, tablonun kapsadığı önceki günün Lumoda yerleşimidir (yoksa `ValueError`). `gecis` pencerenin ilk
    günüdür, o gün sezon sınırı olsa da. Hiçbir ürünün gözü değişmeyen gün satır vermez."""
    bas, bit = map(pd.Timestamp, pencere)
    if _gunun(d, bas - BIR_GUN).empty:
        raise ValueError(f"yerleşim pencereden önceki günü kapsamıyor: {(bas - BIR_GUN).date()}")
    satirlar = []
    for gun in sorted(d.gecerli_bas[(d.gecerli_bas >= bas) & (d.gecerli_bas <= bit)].unique()):
        gun = pd.Timestamp(gun)
        eski, yeni = _gunun(d, gun - BIR_GUN), _gunun(d, gun)
        if not eski.equals(yeni):
            satirlar.append((gun, *gece(eski, yeni, malli(gun, satir_ilk_gun, lansman), lokasyon), gun == bas))
    return pd.DataFrame(satirlar, columns=["tarih", *Gece._fields, "gecis"]).astype(
        {"tarih": "datetime64[ns]", "urun": "int64", "zincir": "int64", "yurume_m": "float64", "gecis": bool})


def saat(geceler: pd.DataFrame | Gece, dk: float = TASIMA_DK) -> float:
    """Taşıma saati: her ürün ve her kapalı zincir `dk` dakika, artı yürüyüş."""
    return float(np.sum((geceler.urun + geceler.zincir) * dk / 60 + geceler.yurume_m / YURUME_HIZI / 3600))

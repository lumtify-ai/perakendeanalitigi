"""Raf seviyesine göre arama süresi, deponun kendi tur kayıtlarından kestirilir (spec §4.2).

Kayıt turun süresini, yürüyüşünü ve adedini verir, satırlarını vermez. Turun satırları Lumoda'nın bugünkü kuralından
(`toplama_opt.kollar.k0_lumoda`) bulunur: aynı emirlerden kurulan planın (`tarih`, `tur_no`) turu kayıttakidir; satır ve
adet sayıları tutmayan tek tur bile `ValueError`'dır.

    süre (sn) = yürüyüş (m) × a + adet × b + Σ seviye s'deki satır × c_s

En küçük kareler, sabit terim yok. Yalnız en çok `AKTIF_UST` kişinin çalıştığı anda başlayan turlar alınır:
kalabalıkta herkes yavaşlar ve bu yavaşlık katsayılara karışırdı. Az kişide de sıfır değildir, katsayılar onu da taşır.

Bu modül `toplama_gerceklesen`'i okuyan tek yerleşim modülüdür ve yalnız geçmiş penceresini okur
(`sabitler.GECMIS`; ötesi `ValueError`). Katsayılar motorun sabitleriyle karşılaştırılmaz, düzeltilmez.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI

from toplama_opt.girdi import kol_girdisi
from toplama_opt.kollar import k0_lumoda
from toplama_opt.plan import bas_isareti

from .sabitler import GECMIS

TABLO = "toplama_gerceklesen"
AKTIF_UST = 4
SEVIYELER = (1, 2, 3, 4)
SUTUNLAR = ["tarih", "tur_no", "bas_dk", "bit_dk", "satir", "adet", "yurume_m", "aktif_toplayici"]


class Kestirim(NamedTuple):
    seviye_sn: tuple[float, ...]  # seviye 1–4'te satır başına arama
    yurume_sn_m: float            # metre başına yürüyüş
    adet_sn: float                # adet başına alma
    tur: int                      # kestirimde kullanılan tur
    r2: float                     # 1 − artık kareler / ortalamadan sapma kareleri


def _gecmiste(pencere) -> tuple[pd.Timestamp, pd.Timestamp]:
    bas, bit = map(pd.Timestamp, pencere)
    if bas < pd.Timestamp(GECMIS[0]) or bit > pd.Timestamp(GECMIS[1]):
        raise ValueError(f"geçmiş penceresinin dışı okunamaz: {bas.date()} … {bit.date()}")
    return bas, bit


def turlari_oku(pencere=GECMIS, dizin: Path = CIKTI_DIZINI) -> pd.DataFrame:
    """Yayımlanan turlardan yalnız pencerenin günleri."""
    bas, bit = _gecmiste(pencere)
    return pd.read_parquet(Path(dizin) / "parquet" / f"{TABLO}.parquet", columns=SUTUNLAR,
                           filters=[("tarih", ">=", bas), ("tarih", "<=", bit)])


def _plan_turlari(veri, bas, bit) -> pd.DataFrame:
    """Lumoda'nın planının turları: `tarih, tur_no, satir_p, adet_p` ve seviye başına satır (`s1` … `s4`)."""
    g = kol_girdisi(veri, bas, bit)
    p = k0_lumoda(g)
    yeni = bas_isareti(p.tarih.to_numpy(), p.tur_no.to_numpy())
    tur, n = np.cumsum(yeni) - 1, int(yeni.sum())
    seviye = g.lokasyon.seviye.to_numpy()[p.lokasyon_id.cat.codes.to_numpy()]
    return p.loc[yeni, ["tarih", "tur_no"]].reset_index(drop=True).assign(
        satir_p=np.bincount(tur), adet_p=np.bincount(tur, weights=p.adet).astype(np.int64),
        **{f"s{s}": np.bincount(tur[seviye == s], minlength=n) for s in SEVIYELER})


def kestir(veri, pencere=GECMIS) -> Kestirim:
    """`veri`: Lumoda'nın yayımlanan tabloları ve `TABLO` (`turlari_oku`). Pencere dışındaki turlar okunmaz."""
    bas, bit = _gecmiste(pencere)
    t = veri.tablolar[TABLO]
    t = t.loc[(t.tarih >= bas) & (t.tarih <= bit), SUTUNLAR]
    x = t.merge(_plan_turlari(veri, bas, bit), how="outer", on=["tarih", "tur_no"], validate="1:1")
    if (tutmayan := (x.satir != x.satir_p) | (x.adet != x.adet_p)).any():
        ornek = x.loc[tutmayan, ["tarih", "tur_no", "satir", "satir_p", "adet", "adet_p"]].head(3).to_dict("records")
        raise ValueError(f"planla tutmayan {int(tutmayan.sum())} tur: {ornek}")

    x = x[x.aktif_toplayici <= AKTIF_UST]
    a = x[["yurume_m", "adet", *(f"s{s}" for s in SEVIYELER)]].to_numpy(float)
    sure = (x.bit_dk - x.bas_dk).to_numpy(float) * 60
    k, _, rank, _ = np.linalg.lstsq(a, sure, rcond=None)
    if rank < a.shape[1]:
        raise ValueError(f"{len(x)} tur altı katsayıyı ayırmaya yetmiyor")
    r2 = 1 - ((sure - a @ k) ** 2).sum() / ((sure - sure.mean()) ** 2).sum()
    return Kestirim(tuple(map(float, k[2:])), float(k[0]), float(k[1]), len(x), float(r2))

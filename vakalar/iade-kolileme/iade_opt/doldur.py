"""İadeleri kolilere doldurma: Lumoda'nın kuralı, her açık koli için ayrı ayrı.

Bir grubun aynı anda tek açık kolisi vardır. Grubun sıradaki iadesi (hacimce ya da ağırlıkça) sığmazsa koli kapanır,
yenisi açılır; tek koliye sığmayan iade bölünür: açık koli kapanır, iade koliye sığan en çok adetlik parçalara ayrılır,
son parçanın kolisi açık kalır. Kural ve sınırlar motorunkidir (`lojistik/iade.py`; testler iki planla eşler). Bir
iadenin kolisi yalnız grubunda ondan önce gelenlere bağlıdır.

Grup, `grup_kodu(parti, bolge)`'dir. Kodunda parti olan grup o partiyle biter: açık koli partinin sonunda kapanır.
Partisiz kod (yalnız bölge; tek açık kolide 0) gün boyunca sürer: açık koli günün son partisinde kapanır. Hiçbir grup
günü aşmaz.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import KOLI_KULLANILABILIR_PAY

from .girdi import Girdi
from .sabitler import EPS, PLAN_SUTUNLARI

PARTI_KATI = 1000  # bölge numarası bundan küçüktür


def grup_kodu(parti, bolge) -> np.ndarray:
    """Parti sonunda kapanan grubun kodu; sırası önce parti, sonra bölgedir."""
    return np.asarray(parti) * PARTI_KATI + np.asarray(bolge)


def _rezerv(lokasyon: pd.DataFrame) -> np.ndarray:
    return lokasyon[lokasyon.bolge == "rezerv"].sort_values("lokasyon_no").lokasyon_id.to_numpy(object)


def doldur(iade: pd.DataFrame, sira: np.ndarray, grup: np.ndarray, koli_tipi: str, g: Girdi) -> pd.DataFrame:
    """Koli planı: motorun `PLAN_SUTUNLARI`'sı, `parti` ve `bolge`. Bir satır, bir iadenin (bir kısmının) bir koliye
    konmasıdır.

    `iade`: `g.iade` ya da satırlarının bir bölümü. `sira`: `iade`'nin satır numaraları, doldurma sırasında. `grup`:
    `iade`'nin satırları başına grup kodu. `koli_no` gün içinde grup, sonra açılış sırasındadır. `parti`, kolinin
    **kapandığı** partidir: sığmayıp onu kapatan iadeninki, yoksa grubun bittiği parti.

    `hedef_lokasyon_id` Lumoda'nın rezerv döngüsüdür; imleç planın ilk gününden başlar ve günler boyunca sürer, bu yüzden
    rezerve giden kolun planı bütün veri penceresinde kurulup kesilmelidir. Masadan doğrudan rafa giden kollarda yalnız
    motorun kapısı için yer tutar."""
    n = len(iade)
    sira, grup = np.asarray(sira), np.asarray(grup)
    if len(sira) != n or not np.array_equal(np.sort(sira), np.arange(n)):
        raise ValueError("sira, iade satırlarının bir dizilişi olmalı")
    tip = g.koli_tipi.set_index("koli_tipi").loc[koli_tipi]
    kap, kg = float(tip.hacim_dm3) * KOLI_KULLANILABILIR_PAY + EPS, float(tip.max_kg) + EPS

    tarih = iade.tarih.to_numpy("datetime64[ns]")
    gun = tarih.astype("datetime64[D]").astype(np.int64)
    parti = iade.parti.to_numpy(np.int64)
    gun_sonu = iade.parti.groupby(gun).transform("max").to_numpy(np.int64)
    partili = grup >= PARTI_KATI
    if (grup[partili] // PARTI_KATI != parti[partili]).any():
        raise ValueError("grup kodundaki parti, iadenin partisi değil")
    if np.isin(grup[~partili], parti).any():  # ham kargo saati: bölge kodu sanılır, koli gün boyu açık kalırdı
        raise ValueError("grup kargo partisinin kendisi olamaz: `grup_kodu(parti, bolge)`")
    grup_sonu = np.where(partili, grup // PARTI_KATI, gun_sonu)
    yer = np.empty(n, np.int64)
    yer[sira] = np.arange(n)
    o = np.lexsort((yer, grup, gun))  # grupların açık kolileri bağımsızdır: gruplar art arda doldurulur

    satir, adet, koli_ = [], [], []       # plan satırı başına
    koli_gun, koli_grup, kapanis = [], [], []  # koli başına
    acik, dolu, agir, onceki = False, 0.0, 0.0, None
    sutun = (gun, grup, parti, grup_sonu, iade.adet.to_numpy(np.int64), iade.hacim.to_numpy(float), iade.kg.to_numpy(float))
    for i, d, gr, p, son, a, v, w in zip(o.tolist(), *(x[o].tolist() for x in sutun)):
        if (d, gr) != onceki:
            acik, onceki = False, (d, gr)
        h, m = a * v, a * w
        sigar = h <= kap and m <= kg
        if acik and not (sigar and dolu + h <= kap and agir + m <= kg):
            acik, kapanis[-1] = False, p
        # yeni koli gerekiyorsa açılacakların adetleri; tek koliye sığan iadede bir tanedir
        en_cok = a if sigar else int(min(kap / v, kg / w))
        if en_cok < 1:
            raise ValueError(f"tek adedi {koli_tipi} koliye sığmayan ürün: iade {iade.iade_id.iloc[i]}")
        if acik:
            dolu, agir = dolu + h, agir + m
            satir.append(i), adet.append(a), koli_.append(len(kapanis) - 1)
            continue
        while a > 0:
            k = min(a, en_cok)
            a -= k
            satir.append(i), adet.append(k), koli_.append(len(kapanis))
            koli_gun.append(d), koli_grup.append(gr), kapanis.append(p if a else son)
            dolu, agir = k * v, k * w
        acik = True

    satir, koli_, koli_gun = (np.asarray(x, np.int64) for x in (satir, koli_, koli_gun))
    rez = _rezerv(g.lokasyon)
    plan = pd.DataFrame({
        "tarih": tarih[satir],
        "koli_no": koli_ - np.searchsorted(koli_gun, koli_gun)[koli_],
        "koli_tipi": koli_tipi,
        "iade_id": iade.iade_id.to_numpy(object)[satir],
        "adet": np.asarray(adet, np.int64),
        "hedef_lokasyon_id": rez[koli_ % len(rez)],
        "parti": np.asarray(kapanis, np.int64)[koli_],
        "bolge": np.asarray(koli_grup, np.int64)[koli_] % PARTI_KATI,
    })
    return plan[[*PLAN_SUTUNLARI, "parti", "bolge"]]

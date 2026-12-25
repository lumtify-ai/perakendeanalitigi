"""Oyuncak depo: hızlı testler TAM katmanı okumadan çalışsın.

Gözler katmanın kendi deposudur (`depo_lokasyon_uret`). Günler 2023-08-16 çarşamba … 2023-08-25 cuma; yerleşim `SINIR`'da
yeniden kurulur ve bütün ürünler göz değiştirir. Lumoda'daki gibi yalnız ilk 12 toplama koridoru doludur; bir koridorda
birkaç göz aynı raftadır (seviyeleri ayrı). `BOS_GUN`'de hiç iade yoktur, `EKSIK_GUN`'ün son kargo partisi gelmemiştir.

Kimlikler rastgele sıradadır: parti içindeki geliş sırası (`iade_id`) ürünle ya da adetle ilgisizdir. Her gün bir iade
tek koliye sığmaz (`BUYUK_ADET` adet). Her sekizinci ürün 6 kg'dır: bazı koliler hacimden önce ağırlıktan dolar.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.depo import depo_lokasyon_uret
from perakende_veri.lojistik.fizik import koli_tipi_tablosu
from perakende_veri.lojistik.olc import LojistikVeri

GUNLER = pd.date_range("2023-08-16", "2023-08-25")
SINIR = pd.Timestamp("2023-08-21")
BOS_GUN, EKSIK_GUN = pd.Timestamp("2023-08-19"), pd.Timestamp("2023-08-23")
DOLU_KORIDOR = 12
BUYUK_ADET = 40
URUN = [f"MDL{i:04d}-SYH-M" for i in range(150)]


def oyuncak_veri(tohum: int = 7) -> LojistikVeri:
    r = np.random.default_rng(tohum)
    lok = depo_lokasyon_uret()
    dolu = lok.lokasyon_id[(lok.bolge == "toplama") & (lok.koridor <= DOLU_KORIDOR)].to_numpy(object)
    yerlesim = pd.concat([pd.DataFrame({
        "urun_id": URUN, "gecerli_bas": pd.Timestamp(bas), "gecerli_bit": pd.Timestamp(bit),
        "lokasyon_id": r.choice(dolu, len(URUN), replace=False),
    }) for bas, bit in (("2023-01-02", "2023-08-20"), (SINIR, "2024-02-11"))], ignore_index=True)

    satir = []
    for gun in GUNLER.drop(BOS_GUN):
        for parti, n in zip(ls.IADE_KARGO_SAATLERI, (60, 40, 25)):
            if gun == EKSIK_GUN and parti == ls.IADE_KARGO_SAATLERI[-1]:
                continue
            urun = r.choice(URUN, n)
            adet = r.choice([1, 2, 3], n, p=[0.8, 0.15, 0.05])
            if parti == ls.IADE_KARGO_SAATLERI[1]:
                adet[n // 2] = BUYUK_ADET
            satir += [(gun, parti, u, int(a)) for u, a in zip(urun, adet)]
    g = pd.DataFrame(satir, columns=["tarih", "gelis_dk", "urun_id", "adet"])
    g.insert(0, "iade_id", [f"O-{k:06d}" for k in r.choice(10**6, len(g), replace=False)])
    g["tarih"] = g.tarih.astype("datetime64[ns]")
    fizik = pd.DataFrame({"urun_id": URUN, "hacim_dm3": np.round(r.uniform(1.2, 9, len(URUN)), 3),
                          "agirlik_kg": np.where(np.arange(len(URUN)) % 8, np.round(r.uniform(0.1, 1, len(URUN)), 3), 6.0)})
    return LojistikVeri({
        "iade_gelis": g.sample(frac=1, random_state=3).reset_index(drop=True).assign(kaynak="online"),
        "urun_fizik": fizik, "koli_tipi": koli_tipi_tablosu(), "depo_lokasyon": lok, "yerlesim": yerlesim,
    }, ls.LOJ_TOHUM)

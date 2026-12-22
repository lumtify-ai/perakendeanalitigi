"""Oyuncak depo: hızlı testler TAM katmanı okumadan çalışsın.

Gözler katmanın kendi deposudur (`depo_lokasyon_uret`: 16 toplama koridoru, 26 raf, 4 kat), 160 ürün
rastgele gözlerdedir ve yerleşim günler boyunca aynıdır. Tablolar yayımlanan şemadadır (sütun, tür,
`emir_id` sırası); vaka yalnız `sabitler.OKUNAN_TABLOLAR`'daki altısını kullanır.

Günler: 2023-03-03 cuma … 2023-03-08 çarşamba (yerleşim aralığı değişmez). Testlerin penceresi
`PENCERE` (cumartesi … salı, pazartesi dahil): önünde ve arkasında birer gün kalır, böylece cumanın
gece siparişi pencereye girer, salınınki girmez.

Her günün emirleri:
- 45 rastgele online sipariş (dakika 0–1439, yarısı tek satır);
- `OZEL_DK` anlarında birer sipariş: gece yarısı, kesim öncesi (15:50, 15:59), kesim (16:00), son
  vardiya bitişinin iki yanı (21:59, 22:00) ve gece (23:30). 21:59'da iki sipariş vardır (eşit an);
- mağaza emri: pazartesi 3, öbür günler 1; her biri birkaç araba;
- pazar günü `BUYUK`: tek satırı 480 dm³'ü aşan online sipariş.
`emir_id` düşme anıyla sıralı değildir: eşit andaki sıra gerçekten `emir_id`'den gelir.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.depo import depo_lokasyon_uret
from perakende_veri.lojistik.olc import LojistikVeri
from perakende_veri.lojistik.toplama import toplayici_tablosu

GUNLER = pd.date_range("2023-03-03", "2023-03-08")
PENCERE = ("2023-03-04", "2023-03-07")
PAZARTESI = pd.Timestamp("2023-03-06")
OZEL_DK = (0, 950, 959, 960, 1319, 1319, 1320, 1410)
BUYUK = "O-F99999999"
BUYUK_URUN, BUYUK_ADET, BUYUK_DM3 = "BUYUK-STD", 20, 30.0  # 600 dm³

# haftanin_gunu -> (sabah, akşam) kişi
_KISI = {0: (4, 3), 1: (2, 2), 2: (2, 2), 3: (2, 2), 4: (2, 2), 5: (2, 2), 6: (2, 2)}


def _vardiya() -> pd.DataFrame:
    return pd.DataFrame([(g, ad, bas, bit, k) for g, (s, a) in _KISI.items()
                         for ad, bas, bit, k in (("sabah", 360, 840, s), ("aksam", 840, 1320, a))],
                        columns=["haftanin_gunu", "vardiya", "bas_dk", "bit_dk", "kisi"])


def oyuncak_veri(tohum: int = 11) -> LojistikVeri:
    """Oyuncak katman: `LojistikVeri` ile aynı biçim (`tablolar`, `tohum`)."""
    r = np.random.default_rng(tohum)
    lok = depo_lokasyon_uret()
    urun = [f"MDL{i:04d}-SYH-M" for i in range(159)] + [BUYUK_URUN]
    goz = r.choice(lok.lokasyon_id[lok.bolge == "toplama"].to_numpy(object), len(urun), replace=False)
    fizik = pd.DataFrame({"urun_id": urun, "hacim_dm3": np.append(np.round(r.uniform(0.5, 6, 159), 3), BUYUK_DM3),
                          "agirlik_kg": 0.3, "katlanabilir": True, "askili": False})

    emir, satir = [], []

    def ekle(emir_id, tip, hedef, gun, dusme, urunler, adetler):
        kesim = ls.DEPO_HAZIR_DK if tip == "magaza" else (
            ls.ONLINE_KESIM_DK + 1440 * (dusme >= ls.ONLINE_KESIM_DK))
        emir.append((emir_id, tip, hedef, gun, int(dusme), int(kesim)))
        satir.extend((emir_id, urun[u], int(a), goz[u]) for u, a in zip(urunler, adetler))

    fis = iter(r.permutation(10_000).tolist())
    m = 0
    for gun in GUNLER:
        for magaza in range(3 if gun == PAZARTESI else 1):
            n = int(r.integers(60, 100))
            ekle(f"M-T{m:06d}", "magaza", f"M{magaza + 1:03d}", gun, ls.MAGAZA_EMIR_DUSME_DK,
                 r.choice(159, n, replace=False), r.integers(2, 9, n))
            m += 1
        for dusme in (*OZEL_DK, *r.integers(0, 1440, 45).tolist()):
            n = 1 if r.random() < 0.5 else int(r.integers(2, 6))
            ekle(f"O-F{next(fis):08d}", "online", "ONL", gun, dusme, r.choice(159, n, replace=False),
                 r.integers(1, 3, n))
    ekle(BUYUK, "online", "ONL", pd.Timestamp("2023-03-05"), 600, [159], [BUYUK_ADET])

    e = pd.DataFrame(emir, columns=["emir_id", "tip", "hedef", "tarih", "dusme_dk", "kesim_dk"])
    e["tarih"] = e.tarih.astype("datetime64[ns]")
    s = pd.DataFrame(satir, columns=["emir_id", "urun_id", "adet", "lokasyon_id"])
    vardiya = _vardiya()
    return LojistikVeri({
        "toplama_emri": e.sort_values("emir_id", kind="stable").reset_index(drop=True),
        "toplama_satiri": s.sort_values("emir_id", kind="stable").reset_index(drop=True),
        "depo_lokasyon": lok, "urun_fizik": fizik, "vardiya": vardiya,
        "toplayici": toplayici_tablosu(vardiya),
    }, ls.LOJ_TOHUM)

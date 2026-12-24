"""Oyuncak depo: hızlı testler TAM katmanı okumadan çalışsın.

Gözler katmanın kendi deposudur (`depo_lokasyon_uret`). Günler 2023-08-17 perşembe … 2023-08-24 perşembe; Lumoda'nın
sezon sınırı (`SINIR`, 21 Ağustos pazartesi) ortadadır. 40 ürün iki dönemde de vardır ve sınırda göz değiştirir, 8'i
sınırda çıkar (`CIKAN`), 8'i sınırda girer (`GIREN`). Tablolar yayımlanan şemadadır; `toplama_satiri.lokasyon_id`,
yayımlanan katmandaki gibi, ürünün emrin tarihindeki gözüdür.

Her günün emirleri: 30 rastgele online sipariş, bir mağaza emri ve iki elle yazılmış gece siparişi (22:30):
son vardiya 22:00'de bittiğinden doğal toplama günleri ertesi gündür. Biri (`gece_emri`) yalnız `ORTAK`'ı, öbürü (`O-H…`)
dönemin son ürününü de taşır: sınırdan önceki gece o, ertesi sabah gözü olmayan, çıkan bir üründür.

Ürün tablosu v4'ünkinin okunan sütunlarıdır: `KALAN`'ın ilk 28'i devamlı, 12'si 14 Ağustos'ta lansman görmüştür (yeni
ürün profilini onlar verir); `CIKAN` Şubat'ın, `GIREN` sınırın lansmanıdır.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.depo import depo_lokasyon_uret
from perakende_veri.lojistik.olc import LojistikVeri
from perakende_veri.lojistik.toplama import toplayici_tablosu

GUNLER = pd.date_range("2023-08-17", "2023-08-24")
PENCERE = ("2023-08-18", "2023-08-23")
SINIR = pd.Timestamp("2023-08-21")
GECE_DK = 1350
KALAN = [f"MDL{i:04d}-SYH-M" for i in range(40)]
CIKAN = [f"MDL{i:04d}-SYH-M" for i in range(40, 48)]
GIREN = [f"MDL{i:04d}-SYH-M" for i in range(48, 56)]
ORTAK = KALAN[0]
# (gecerli_bas, gecerli_bit, ürünler)
DONEMLER = ((pd.Timestamp("2023-02-13"), pd.Timestamp("2023-08-20"), KALAN + CIKAN),
            (SINIR, pd.Timestamp("2024-02-11"), KALAN + GIREN))


def gece_emri(gun) -> str:
    """`gun`'ün 22:30'unda düşen, yalnız `ORTAK` taşıyan sipariş."""
    return f"O-G{pd.Timestamp(gun):%Y%m%d}"


def _vardiya() -> pd.DataFrame:
    return pd.DataFrame([(g, ad, bas, bit, 2) for g in range(7)
                         for ad, bas, bit in (("sabah", 360, 840), ("aksam", 840, 1320))],
                        columns=["haftanin_gunu", "vardiya", "bas_dk", "bit_dk", "kisi"])


def _urun() -> pd.DataFrame:
    """Alt kategoriler ürün koduyla aynı sırada değildir."""
    kume = [(u, "DEVAMLI", "2022-07-04", None) for u in KALAN[:28]] + [(u, "AW23", "2023-08-14", "2024-02-26") for u in KALAN[28:]]
    kume += [(u, "SS23", "2023-02-13", "2023-08-28") for u in CIKAN] + [(u, "AW23", "2023-08-21", "2024-02-26") for u in GIREN]
    u = pd.DataFrame(kume, columns=["urun_id", "sezon_kodu", "lansman_tarihi", "cikis_tarihi"])
    return u.assign(alt_kategori=[("Tişört", "Bluz", "Jean")[i % 3] for i in range(len(u))], cinsiyet="Kadın", beden="M",
                    lansman_tarihi=pd.to_datetime(u.lansman_tarihi), cikis_tarihi=pd.to_datetime(u.cikis_tarihi))


def oyuncak_veri(tohum: int = 11, gunler: pd.DatetimeIndex = GUNLER) -> LojistikVeri:
    r = np.random.default_rng(tohum)
    lok = depo_lokasyon_uret()
    toplama = lok.lokasyon_id[lok.bolge == "toplama"].to_numpy(object)
    yerlesim = pd.concat([pd.DataFrame({
        "urun_id": u, "gecerli_bas": bas, "gecerli_bit": bit, "lokasyon_id": r.choice(toplama, len(u), replace=False),
    }) for bas, bit, u in DONEMLER], ignore_index=True)

    emir, satir = [], []

    def ekle(emir_id, tip, hedef, gun, dusme, urunler, goz):
        kesim = ls.DEPO_HAZIR_DK if tip == "magaza" else (
            ls.ONLINE_KESIM_DK + 1440 * (dusme >= ls.ONLINE_KESIM_DK))
        emir.append((emir_id, tip, hedef, gun, int(dusme), int(kesim)))
        satir.extend((emir_id, u, int(r.integers(1, 4)), goz[u]) for u in urunler)

    fis = iter(r.permutation(10_000).tolist())
    for gun in gunler:
        bas, _, urunler = DONEMLER[gun >= SINIR]
        goz = yerlesim[yerlesim.gecerli_bas == bas].set_index("urun_id").lokasyon_id
        ekle(f"M-T{gun:%Y%m%d}", "magaza", "M001", gun, ls.MAGAZA_EMIR_DUSME_DK, r.choice(urunler, 25, replace=False), goz)
        for dusme in r.integers(0, 1440, 30).tolist():
            ekle(f"O-F{next(fis):08d}", "online", "ONL", gun, dusme, r.choice(urunler, int(r.integers(1, 5)), replace=False), goz)
        ekle(gece_emri(gun), "online", "ONL", gun, GECE_DK, [ORTAK], goz)
        ekle(f"O-H{gun:%Y%m%d}", "online", "ONL", gun, GECE_DK, [KALAN[1], KALAN[2], urunler[-1]], goz)

    e = pd.DataFrame(emir, columns=["emir_id", "tip", "hedef", "tarih", "dusme_dk", "kesim_dk"])
    e["tarih"] = e.tarih.astype("datetime64[ns]")
    s = pd.DataFrame(satir, columns=["emir_id", "urun_id", "adet", "lokasyon_id"])
    vardiya = _vardiya()
    fizik = pd.DataFrame({"urun_id": KALAN + CIKAN + GIREN, "hacim_dm3": np.round(r.uniform(0.5, 6, 56), 3),
                          "agirlik_kg": 0.3, "katlanabilir": True, "askili": False})
    return LojistikVeri({
        "toplama_emri": e.sort_values("emir_id", kind="stable").reset_index(drop=True),
        "toplama_satiri": s.sort_values("emir_id", kind="stable").reset_index(drop=True),
        "depo_lokasyon": lok, "yerlesim": yerlesim, "urun_fizik": fizik, "urun": _urun(), "vardiya": vardiya,
        "toplayici": toplayici_tablosu(vardiya),
    }, ls.LOJ_TOHUM)

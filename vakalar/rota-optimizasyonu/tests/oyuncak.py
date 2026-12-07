"""Oyuncak lojistik dünyası: hızlı testler TAM katmanı okumadan çalışsın.

Depo (Gebze) + 6 mağaza: İstanbul'da 3, Ankara'da 2, Erzurum'da 1 (Gebze'den `PARSIYEL_ESIK_KM`'nin
ötesinde: Lumoda onu parsiyel taşır). Düğüm, mesafe, araç, filo, sürücü kuralı ve tarife katmanın
kendi kurucularıyla kurulur; `lumoda_rota` katmanın Lumoda kuralıyla (`rota.lumoda_rota_plani`).
Böylece oyuncak katmanla aynı biçimdedir ve ölçüm çekirdeği onu kabul eder.

Günler: üç pazartesi (2023-01-02 kalibrasyon, 2024-01-01 ve 2025-12-29 manşet) ve bir salı
(2023-01-03; pazartesi dışı, kapsam dışı). 2023-01-09 pazartesisinde teslimat yoktur.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from perakende_veri.lojistik import rota, tasima
from perakende_veri.lojistik.olc import LojistikVeri
from perakende_veri.lojistik.sabitler import LOJ_TOHUM

PAZARTESILER = pd.DatetimeIndex(["2023-01-02", "2024-01-01", "2025-12-29"])
SALI = pd.Timestamp("2023-01-03")
BOS_PAZARTESI = pd.Timestamp("2023-01-09")

MAGAZA = pd.DataFrame({
    "magaza_id": ["M001", "M002", "M003", "M004", "M005", "M006"],
    "sehir": ["İstanbul", "İstanbul", "İstanbul", "Ankara", "Ankara", "Erzurum"],
    "bolge": ["Marmara", "Marmara", "Marmara", "İç Anadolu", "İç Anadolu", "Doğu Anadolu"],
    "enlem": [41.016, 41.043, 40.990, 39.925, 39.890, 39.905],
    "boylam": [28.980, 29.010, 29.120, 32.855, 32.800, 41.265],
})

# pencere_bas_dk, pencere_bit_dk, bosaltma_sabit_dk, bosaltma_palet_dk, rampa, max_arac_tipi
_TESLIM = {
    "M001": (405, 765, 21, 6.8, True, "kamyon"),
    "M002": (420, 810, 22, 7.6, True, "tir"),
    "M003": (390, 720, 22, 7.5, False, "kamyonet"),
    "M004": (420, 780, 20, 7.0, True, "tir"),
    "M005": (450, 840, 25, 8.0, True, "kamyon"),
    "M006": (420, 780, 20, 7.0, True, "tir"),
}

# gün -> mağaza -> palet (hacim ve ağırlık palete orantılı)
_YUK = {
    PAZARTESILER[0]: {"M001": 2, "M002": 3, "M003": 1, "M004": 5, "M005": 2, "M006": 2},
    SALI: {"M001": 1, "M004": 2},
    PAZARTESILER[1]: {"M001": 3, "M002": 2, "M004": 4, "M005": 3, "M006": 1},
    PAZARTESILER[2]: {"M002": 1, "M003": 2, "M005": 1, "M006": 3},
}


def _magaza_teslim() -> pd.DataFrame:
    return pd.DataFrame(
        [(m, *v) for m, v in _TESLIM.items()],
        columns=["magaza_id", "pencere_bas_dk", "pencere_bit_dk", "bosaltma_sabit_dk",
                 "bosaltma_palet_dk", "rampa", "max_arac_tipi"])


def _teslimat() -> pd.DataFrame:
    satir = []
    for gun, yuk in _YUK.items():
        for m, palet in yuk.items():
            adet = 40 * palet
            satir.append({
                "teslimat_id": f"T{len(satir):06d}", "tarih": gun,
                "varis_tarihi": gun + np.timedelta64(1, "D"), "varis_yayimli": True, "hedef": m,
                "adet_replenishment": adet, "adet_ilk_dagitim": 0, "adet_acilis_transferi": 0,
                "adet_outlet_akisi": 0, "adet": adet, "satir": 3 * palet,
                "hacim_dm3": 900.0 * palet, "agirlik_kg": 150.0 * palet, "koli": 8 * palet,
                "palet": palet,
            })
    t = pd.DataFrame(satir)
    t["tarih"] = t.tarih.astype("datetime64[ns]")
    t["varis_tarihi"] = t.varis_tarihi.astype("datetime64[ns]")
    return t


def oyuncak_veri() -> LojistikVeri:
    """Oyuncak katman: `LojistikVeri` ile aynı biçim (`tablolar`, `tohum`)."""
    dugum = tasima.dugum_tablosu(MAGAZA)
    mesafe = tasima.mesafe_uret(dugum)
    mt = _magaza_teslim()
    teslimat = _teslimat()
    magaza = dugum.loc[dugum.tip == "magaza", ["dugum_id", "sehir"]].rename(
        columns={"dugum_id": "magaza_id"})
    lumoda = rota.lumoda_rota_plani(teslimat, magaza, mesafe, mt)
    tablolar = {
        "teslimat": teslimat, "dugum": dugum, "mesafe": mesafe, "magaza_teslim": mt,
        "arac_tipi": tasima.arac_tipi_tablosu(), "filo": tasima.filo_tablosu(),
        "surucu_kurali": tasima.surucu_kurali_tablosu(),
        "parsiyel_tarife": tasima.parsiyel_tarife_tablosu(), "lumoda_rota": lumoda,
        # kolların okumadığı, girdiye girmemesi gereken bir tablo
        "lumoda_rota_durak": pd.DataFrame({"teslimat_id": teslimat.teslimat_id}),
    }
    return LojistikVeri(tablolar, tohum=LOJ_TOHUM)


# ---------------------------------------------------------------------------
# Tek seferlik oyuncak (K1, K2): bir şehirde n mağaza, Lumoda'nın tek seferi verilen sırayla
# ---------------------------------------------------------------------------

TEK_GUN = PAZARTESILER[0]


def tek_sefer_girdisi(n: int, tohum: int = 0, pencere: list[tuple[int, int]] | None = None,
                      konum: list[tuple[float, float]] | None = None, sira: list[int] | None = None,
                      arac_tipi: str = "tir"):
    """Gebze'den İstanbul'a tek sefer: `n` mağaza (`M101`…), her birine 1 paletlik teslimat
    (`T000000`… mağaza sırasıyla). Konumlar verilmezse tohumla İstanbul kutusundan çekilir.
    Lumoda'nın seferi `sira` (mağaza indeksleri; verilmezse tohumla karışık) sırasıyla, kalkışı
    ilk durağın Lumoda kalkışı. Dönen `KolGirdisi` yalnız `TEK_GUN`'ü taşır."""
    from rota_opt import girdi, zaman  # oyuncak modülü pytest'ten önce de içe aktarılabilsin

    rng = np.random.default_rng(tohum)
    if konum is None:
        konum = list(zip(rng.uniform(40.95, 41.12, n), rng.uniform(28.75, 29.25, n)))
    if pencere is None:
        pencere = [(360, 840)] * n
    if sira is None:
        sira = [int(x) for x in rng.permutation(n)]
    ids = [f"M{101 + i}" for i in range(n)]
    magaza = pd.DataFrame({"magaza_id": ids, "sehir": "İstanbul", "bolge": "Marmara",
                           "enlem": [k[0] for k in konum], "boylam": [k[1] for k in konum]})
    dugum = tasima.dugum_tablosu(magaza)
    mt = pd.DataFrame({"magaza_id": ids, "pencere_bas_dk": [p[0] for p in pencere],
                       "pencere_bit_dk": [p[1] for p in pencere], "bosaltma_sabit_dk": 20,
                       "bosaltma_palet_dk": 7.0, "rampa": True, "max_arac_tipi": "tir"})
    t = pd.DataFrame({
        "teslimat_id": [f"T{i:06d}" for i in range(n)], "tarih": TEK_GUN,
        "varis_tarihi": TEK_GUN + np.timedelta64(1, "D"), "varis_yayimli": True, "hedef": ids,
        "adet_replenishment": 40, "adet_ilk_dagitim": 0, "adet_acilis_transferi": 0,
        "adet_outlet_akisi": 0, "adet": 40, "satir": 3, "hacim_dm3": 900.0, "agirlik_kg": 150.0,
        "koli": 8, "palet": 1})
    t["tarih"] = t.tarih.astype("datetime64[ns]")
    t["varis_tarihi"] = t.varis_tarihi.astype("datetime64[ns]")
    lumoda = pd.DataFrame({"tarih": TEK_GUN, "rota_no": 0, "kaynak": "DEPO", "arac_tipi": arac_tipi,
                           "cikis_dk": np.nan, "sira": range(1, n + 1),
                           "teslimat_id": [f"T{i:06d}" for i in sira], "pay": 1.0})
    lumoda["tarih"] = lumoda.tarih.astype("datetime64[ns]")
    tablolar = {
        "teslimat": t, "dugum": dugum, "mesafe": tasima.mesafe_uret(dugum), "magaza_teslim": mt,
        "arac_tipi": tasima.arac_tipi_tablosu(), "filo": tasima.filo_tablosu(),
        "surucu_kurali": tasima.surucu_kurali_tablosu(),
        "parsiyel_tarife": tasima.parsiyel_tarife_tablosu(), "lumoda_rota": lumoda,
    }
    g = girdi.kol_girdisi(LojistikVeri(tablolar, tohum=LOJ_TOHUM), [TEK_GUN])
    g.lumoda_rota.loc[0, "cikis_dk"] = zaman.lumoda_kalkisi(g.lumoda_rota.teslimat_id[0], arac_tipi, g)
    return g


# ---------------------------------------------------------------------------
# Şehirler oyuncağı (K3–K5): her mağazaya bir teslimat, Lumoda'nın planı katmanın kuralıyla
# ---------------------------------------------------------------------------

# Gebze'nin doğusundaki koridor (İzmit → Adapazarı) ve batısı (İstanbul).
IZMIT = ("Kocaeli", "Marmara", 40.766, 29.917)
ADAPAZARI = ("Sakarya", "Marmara", 40.781, 30.403)
ISTANBUL = ("İstanbul", "Marmara", 41.016, 28.980)


def sehir_girdisi(magazalar: list[dict]):
    """`TEK_GUN`'de mağaza başına bir teslimat (`M201`…, `T000000`… mağaza sırasıyla). Mağaza
    sözlüğü: `yer` (şehir, bölge, enlem, boylam), isteğe bağlı `pencere` (360, 840), `palet` 1,
    `max_arac_tipi` "tir", `varis_gun` 1 (varış teslimat gününden bu kadar gün sonra). Hacim ve
    ağırlık palete orantılı (oyuncakla aynı).
    `lumoda_rota` katmanın Lumoda kuralıyla (`rota.lumoda_rota_plani`: şehirler birleşmez)."""
    from rota_opt import girdi  # oyuncak modülü pytest'ten önce de içe aktarılabilsin

    ids = [f"M{201 + i}" for i in range(len(magazalar))]
    magaza = pd.DataFrame({"magaza_id": ids, "sehir": [m["yer"][0] for m in magazalar],
                           "bolge": [m["yer"][1] for m in magazalar],
                           "enlem": [m["yer"][2] for m in magazalar],
                           "boylam": [m["yer"][3] for m in magazalar]})
    dugum = tasima.dugum_tablosu(magaza)
    mesafe = tasima.mesafe_uret(dugum)
    mt = pd.DataFrame({"magaza_id": ids,
                       "pencere_bas_dk": [m.get("pencere", (360, 840))[0] for m in magazalar],
                       "pencere_bit_dk": [m.get("pencere", (360, 840))[1] for m in magazalar],
                       "bosaltma_sabit_dk": 20, "bosaltma_palet_dk": 7.0, "rampa": True,
                       "max_arac_tipi": [m.get("max_arac_tipi", "tir") for m in magazalar]})
    palet = [int(m.get("palet", 1)) for m in magazalar]
    t = pd.DataFrame({
        "teslimat_id": [f"T{i:06d}" for i in range(len(ids))], "tarih": TEK_GUN,
        "varis_tarihi": [TEK_GUN + np.timedelta64(int(m.get("varis_gun", 1)), "D") for m in magazalar],
        "varis_yayimli": True, "hedef": ids, "adet_replenishment": [40 * p for p in palet], "adet_ilk_dagitim": 0,
        "adet_acilis_transferi": 0, "adet_outlet_akisi": 0, "adet": [40 * p for p in palet],
        "satir": [3 * p for p in palet], "hacim_dm3": [900.0 * p for p in palet],
        "agirlik_kg": [150.0 * p for p in palet], "koli": [8 * p for p in palet], "palet": palet})
    t["tarih"] = t.tarih.astype("datetime64[ns]")
    t["varis_tarihi"] = t.varis_tarihi.astype("datetime64[ns]")
    lumoda = rota.lumoda_rota_plani(t, magaza[["magaza_id", "sehir"]], mesafe, mt)
    tablolar = {
        "teslimat": t, "dugum": dugum, "mesafe": mesafe, "magaza_teslim": mt,
        "arac_tipi": tasima.arac_tipi_tablosu(), "filo": tasima.filo_tablosu(),
        "surucu_kurali": tasima.surucu_kurali_tablosu(),
        "parsiyel_tarife": tasima.parsiyel_tarife_tablosu(), "lumoda_rota": lumoda,
    }
    return girdi.kol_girdisi(LojistikVeri(tablolar, tohum=LOJ_TOHUM), [TEK_GUN])


# ---------------------------------------------------------------------------
# Girdi dönüşümleri (bütün kol testleri)
# ---------------------------------------------------------------------------


def karistir(g, tohum):
    """Bütün tabloların satırları karışık, aynı içerik (belirlenimcilik testleri)."""
    rng = np.random.default_rng(tohum)
    return dataclasses.replace(g, **{
        f.name: getattr(g, f.name).sample(frac=1.0, random_state=rng).reset_index(drop=True)
        for f in dataclasses.fields(g) if f.name != "gunler"})


def yalniz_parsiyel(g):
    """Bütün teslimatları parsiyel giden girdi (oyuncağın Erzurum teslimatları)."""
    from rota_opt import kollar, sabitler  # oyuncak modülü pytest'ten önce de içe aktarılabilsin

    k0 = kollar.k0_lumoda(g)
    return g.alt(k0.teslimat_id[k0.arac_tipi == sabitler.PARSIYEL])

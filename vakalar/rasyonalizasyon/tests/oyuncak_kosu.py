"""Ölçütler için oyuncak koşu kayıtları (`allocation.motor.Kosu`; tablolar koşunun şemasıyla, yalnız ölçütlerin
okuduğu sütunlar).

Oyun sezonu AW24; pencere [2024-08-19, 2025-05-19) (en erken lansman → çıkış 2025-02-24 + 84 gün).

    option  sezon    line        alt kategori  segment  alış  SKU'lar
    C1      AW24     Collection  Mont          orta     100   C1-S, C1-M
    C2      AW24     Collection  Mont          orta      80   C2-M
    C3      AW24     Collection  Kazak         orta      50   C3-M
    O1      AW24     Outlet      Mont          alt       30   O1-M
    X1      SS24     Collection  Gömlek        orta      40   X1-M
    B1      DEVAMLI  Basic       Mont          alt       20   B1-M

Mağazalar: M001 (AVM), OUT1 (Outlet), ONL (Online). `lumoda()` taban çizgisi; `kes_c1()` C1'i kesen kol
(C1'in hiçbir satırı yok, talebi ikame ve kalıcı kayba gider; fiyatı listede: `fiyat` satırlarının oranı 0,
Ruling R16). Değerler `test_katki_formulu`'nda elle
hesaplanır (modül sonundaki BEKLENEN).
"""

import pandas as pd
from allocation import motor

T = pd.Timestamp
BAS, BIT = T("2024-08-19"), T("2025-05-19")

# option -> (sezon, line, alt_kategori, segment, alis, liste, lansman, cikis, skular)
OPTIONLAR = {
    "C1": ("AW24", "Collection", "Mont", "orta", 100.0, 250.0, "2024-08-19", "2025-02-24", ("S", "M")),
    "C2": ("AW24", "Collection", "Mont", "orta", 80.0, 200.0, "2024-09-23", "2025-02-24", ("M",)),
    "C3": ("AW24", "Collection", "Kazak", "orta", 50.0, 150.0, "2024-10-28", "2025-02-24", ("M",)),
    "O1": ("AW24", "Outlet", "Mont", "alt", 30.0, 60.0, "2024-08-19", "2025-02-24", ("M",)),
    "X1": ("SS24", "Collection", "Gömlek", "orta", 40.0, 100.0, "2024-02-12", "2024-08-26", ("M",)),
    "B1": ("DEVAMLI", "Basic", "Mont", "alt", 20.0, 50.0, "2022-07-04", None, ("M",)),
}


def urun() -> pd.DataFrame:
    satir = []
    for o, (sz, line, ak, seg, alis, liste, lan, cik, bedenler) in OPTIONLAR.items():
        for b in bedenler:
            satir.append((f"{o}-{b}", o, line, sz, ak, seg, alis, liste, T(lan), T(cik) if cik else pd.NaT,
                          "T01"))
    return pd.DataFrame(satir, columns=["urun_id", "option_id", "line", "sezon_kodu", "alt_kategori",
                                        "fiyat_segmenti", "alis_fiyati", "liste_fiyati", "lansman_tarihi",
                                        "cikis_tarihi", "tedarikci_id"])


def magaza() -> pd.DataFrame:
    return pd.DataFrame({"magaza_id": ["M001", "OUT1", "ONL"], "tip": ["AVM", "Outlet", "Online"]})


def _df(satir, sutunlar, tarihler=("tarih",)) -> pd.DataFrame:
    df = pd.DataFrame(satir, columns=sutunlar)
    for c in tarihler:
        df[c] = pd.to_datetime(df[c])
    return df


SATIS = ["tarih", "magaza_id", "urun_id", "adet", "tutar", "indirim_tutari", "kampanya_id"]
SATIS_SATIRLARI = [
    ("2024-08-18", "M001", "C1-S", 5, 1250.0),     # pencereden önce
    ("2024-09-01", "M001", "C1-S", 10, 2500.0),
    ("2024-09-02", "M001", "C1-M", 4, 1000.0),
    ("2024-10-01", "M001", "C1-S", -1, -250.0),    # iade
    ("2025-03-10", "OUT1", "C2-M", 6, 600.0),      # outlet akışı
    ("2025-05-19", "OUT1", "C2-M", 3, 300.0),      # pencere sonu: dışarıda
    ("2024-12-01", "ONL", "C3-M", 2, 300.0),
    ("2024-08-20", "M001", "X1-M", 5, 400.0),
    ("2025-01-05", "M001", "B1-M", 20, 1000.0),
    ("2025-04-01", "OUT1", "O1-M", 4, 200.0),
]


def satis(satirlar=SATIS_SATIRLARI) -> pd.DataFrame:
    return _df([(*s, 0.0, None) for s in satirlar], SATIS)


STOK = ["tarih", "magaza_id", "urun_id", "adet", "stoklu_gun"]
STOK_SATIRLARI = [
    ("2025-05-19", "M001", "C1-S", 2),
    ("2025-05-19", "OUT1", "C2-M", 5),
    ("2025-05-12", "M001", "C1-M", 9),             # önceki fotoğraf
    ("2025-05-19", "M001", "B1-M", 50),
]
DEPO_SATIRLARI = [
    ("2025-05-19", "C1-S", 50),
    ("2025-05-19", "C1-M", 27),
    ("2025-05-19", "C2-M", 201),
    ("2025-05-19", "C3-M", 50),
    ("2025-05-18", "C3-M", 99),                    # önceki gün
    ("2025-05-19", "B1-M", 500),
]
SEVK = ["tarih", "varis_tarihi", "kaynak", "hedef", "urun_id", "adet", "tip", "paket_id"]
SEVK_SATIRLARI = [
    ("2025-05-16", "2025-05-20", "M001", "OUT1", "C2-M", 4, "outlet_akisi"),   # yolda
    ("2025-05-10", "2025-05-15", "DEPO", "M001", "C1-S", 8, "replenishment"),  # varmış
    ("2025-05-19", "2025-05-21", "DEPO", "M001", "C3-M", 3, "replenishment"),  # bit'te çıkar: depoda sayılır
    ("2025-05-15", "2025-05-19", "DEPO", "M001", "C3-M", 2, "replenishment"),  # bit'te varır (fotoğraftan sonra): yolda
    ("2025-05-18", None, "DEPO", "M001", "C1-M", 1, "replenishment"),           # varışı veri sonrası: yolda
    ("2024-09-30", "2024-10-02", "DEPO", "M001", "C2-M", 10, "ilk_dagitim"),
    ("2025-05-19", "2025-05-22", "OUT1", "DEPO", "C2-M", 20, "stok_devri"),    # outlet hücresi bit'te kapanır
    ("2025-05-16", "2025-05-19", "M001", "OUT1", "C2-M", 3, "elle_transfer"),  # bit'te varır, devirde: yolda değil
]
FIYAT = ["hafta_baslangic", "option_id", "hat", "indirim_orani"]
# Haftalık fiyat satırları: C1 ve C2 liste fiyatında (oran 0; kesilen C1'in satırları kesen kolda da durur, R16),
# C3 ve O1 indirimde
FIYAT_SATIRLARI = [
    ("2024-11-04", "C1", "normal", 0.0), ("2024-11-04", "C1", "online", 0.0),
    ("2024-11-04", "C2", "normal", 0.0), ("2024-11-04", "C2", "online", 0.0),
    ("2024-12-02", "C3", "normal", 0.3), ("2024-12-02", "C3", "online", 0.3),
    ("2025-03-03", "O1", "normal", 0.5),
]
KALITE = [("S1", 2), ("S2", 4), ("S3", 1), ("S4", 0), ("S5", 1), ("S6", 0), ("S7", 3)]
SIPARIS = ["siparis_id", "tip", "option_id", "urun_id", "tedarikci_id", "siparis_tarihi", "planlanan_teslim",
           "gerceklesen_teslim", "adet"]
SIPARIS_SATIRLARI = [
    ("S1", "ilk", "C1", "C1-S", "T01", "2024-01-15", "2024-08-12", "2024-08-12", 60),
    ("S1", "ilk", "C1", "C1-M", "T01", "2024-01-15", "2024-08-12", "2024-08-12", 40),
    ("S2", "ilk", "C2", "C2-M", "T01", "2024-02-05", "2024-09-16", "2024-09-16", 200),
    ("S3", "ilk", "C3", "C3-M", "T01", "2024-03-04", "2024-10-21", "2024-10-21", 55),
    ("S4", "ilk", "O1", "O1-M", "T01", "2024-01-15", "2024-08-12", "2024-08-12", 30),
    ("S5", "ilk", "X1", "X1-M", "T01", "2023-07-10", "2024-02-05", "2024-02-05", 70),
    ("S6", "rpt", "C2", "C2-M", "T01", "2024-10-07", "2024-11-04", "2024-11-06", 40),
    ("S7", "surekli", "B1", "B1-M", "T01", "2024-12-02", "2024-12-30", "2024-12-30", 300),
]
GERCEK = ["tarih", "magaza_id", "urun_id", "talep", "kendi_satis", "karsilanmayan", "ikameye_giden",
          "kalici_kayip"]
# (tarih, mağaza, ürün, talep, kendi_satış, ikameye_giden) → karşılanmayan = talep − kendi; kalıcı = kalanı
GERCEK_SATIRLARI = [
    ("2024-08-18", "M001", "C1-S", 6, 5, 0),       # pencereden önce
    ("2024-09-01", "M001", "C1-S", 12, 10, 1),
    ("2024-09-02", "M001", "C1-M", 4, 4, 0),
    ("2024-09-03", "M001", "C1-M", 3, 0, 1),       # stoksuz gün
    ("2025-05-19", "OUT1", "C2-M", 3, 3, 0),       # pencere sonu: dışarıda
    ("2025-03-10", "OUT1", "C2-M", 7, 6, 0),
    ("2024-12-01", "ONL", "C3-M", 2, 2, 0),
    ("2025-01-05", "M001", "B1-M", 21, 20, 0),
]


def _gercek(satirlar) -> pd.DataFrame:
    s = [(t, m, u, d, k, d - k, i, d - k - i) for t, m, u, d, k, i in satirlar]
    return _df(s, GERCEK)


def kosu(*, satis_=None, stok_=None, depo_=None, sevk_=None, siparis_=None, gercek_=None, fiyat_=None,
         meta=None) -> motor.Kosu:
    """Oyuncak koşu; verilmeyen tablo Lumoda'nınki."""
    t = {
        "urun": urun(),
        "magaza": magaza(),
        "satis": satis(SATIS_SATIRLARI if satis_ is None else satis_),
        "stok": _df([(*s, 7) for s in (STOK_SATIRLARI if stok_ is None else stok_)], STOK),
        "depo_stok": _df(DEPO_SATIRLARI if depo_ is None else depo_, ["tarih", "urun_id", "adet"]),
        "sevkiyat": _df([(*s, None) for s in (SEVK_SATIRLARI if sevk_ is None else sevk_)], SEVK,
                        ("tarih", "varis_tarihi")),
        "siparis": _df(SIPARIS_SATIRLARI if siparis_ is None else siparis_, SIPARIS,
                       ("siparis_tarihi", "planlanan_teslim", "gerceklesen_teslim")),
        "kalite_kontrol": pd.DataFrame(KALITE, columns=["siparis_id", "hatali"]),
        "fiyat": _df(FIYAT_SATIRLARI if fiyat_ is None else fiyat_, FIYAT, ("hafta_baslangic",)),
    }
    m = {"anahtar": "oyuncak", "olcek": "kucuk", "ilk_alim_carpani": None, "kesilen": [], "carpan": None,
         "tablolar": sorted(t), "kayitlar": []}
    return motor.Kosu(tablolar=t, gercek=_gercek(GERCEK_SATIRLARI if gercek_ is None else gercek_),
                      meta={**m, **(meta or {})})


def lumoda() -> motor.Kosu:
    return kosu()


def _c1_degil(satirlar, sutun=2):
    return [s for s in satirlar if not str(s[sutun]).startswith("C1")]


# Kesen kolda C1'in talebi: ikameye giden + kalıcı kayıp (kendi satışı yok)
C1_KESIK_GERCEK = [
    ("2024-09-01", "M001", "C1-S", 12, 0, 4),
    ("2024-09-02", "M001", "C1-M", 4, 0, 1),
    ("2024-09-03", "M001", "C1-M", 3, 0, 0),
]


def kes_c1(**degisiklik) -> motor.Kosu:
    """C1'i kesen kol: C1'in satış, stok, sevkiyat ve sipariş satırı yok; talebi ikame ve kalıcı kayıp."""
    t = dict(
        satis_=_c1_degil(SATIS_SATIRLARI),
        stok_=_c1_degil(STOK_SATIRLARI),
        depo_=_c1_degil(DEPO_SATIRLARI, 1),
        sevk_=_c1_degil(SEVK_SATIRLARI, 4),
        siparis_=_c1_degil(SIPARIS_SATIRLARI, 2),
        gercek_=_c1_degil(GERCEK_SATIRLARI) + C1_KESIK_GERCEK,
        meta={"ilk_alim_carpani": "oyuncak", "kesilen": ["C1"], "carpan": {"C1": 0.0}},
    )
    t.update(degisiklik)
    return kosu(**t)


# Elle hesap (test_katki_formulu). Oyun sezonu (C1, C2, C3), pencere içi satış:
#   ciro 2500 + 1000 − 250 + 600 + 300 = 4150; adet C1 13, C2 6, C3 2 → alış 1300 + 480 + 100 = 1880
#   kalan (bit sabahı):
#     C1  2 (M001 fotoğrafı) + 1 (yolda, varışı veri sonrası) + 77 (depo) = 80 → 8.000
#     C2  5 (fotoğraf) + 4 (yolda) + 20 (OUT1 devri) + 201 (depo) = 230 → 18.400 (bit'te varan 3 devirde)
#     C3  50 (depo) + 2 (bit'te varan, devirsiz hücreye) = 52 → 2.600
#   katkı 4150 − 1880 − 29000 = −26730
# Korunum (kalan_dengesi): bit'ten önce teslim C1 100 + C2 240 + C3 55 = 395, kalite reddi (S1, S2, S3, S6) 7,
#   bit'ten önce net satış C1 18 (pencere öncesi 5 dahil) + C2 6 + C3 2 = 26 → 395 − 7 − 26 = 362 = 80 + 230 + 52
# Öteki: ciro 400 + 1000 + 200 = 1600; alış X1 5 × 40 + B1 20 × 20 + O1 4 × 30 = 720; katkı 880
BEKLENEN = {
    "katki": -25850.0, "ciro": 5750.0, "satilan_alis": 2600.0, "kalan_alis": 29000.0,
    "oyun_sezonu": {"ciro": 4150.0, "satilan_alis": 1880.0, "kalan_alis": 29000.0, "katki": -26730.0,
                    "satilan_adet": 21.0, "kalan_adet": 362.0},
    "oteki": {"ciro": 1600.0, "satilan_alis": 720.0, "katki": 880.0, "satilan_adet": 29.0},
}

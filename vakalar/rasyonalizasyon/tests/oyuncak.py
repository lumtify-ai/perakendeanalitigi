"""Karar anı kapısı için oyuncak v4 dünyası (bellekte DuckDB; şema gerçek v4'ünki).

Şema ve yardımcılar `vakalar/ortak/tests/conftest.py`'den dosya yoluyla yüklenir (aynı adlı
`conftest` modülleriyle çakışmasın diye ayrı adla).

    karar anı        T = 2024-01-15 (pazartesi)
    mağazalar        M001, M002, ONL
    AW23 (kapanmış)  Collection A1, A2 (A1 ve A2 aynı alt kategori ve segmentte), lansman 2023-09-25,
                     çıkış 2024-01-08 < T; Outlet OA1 (kapsam dışı)
    SS24 (açık)      Collection B1, B2, lansman 2024-01-01 < T, çıkış 2024-08-26
    AW24 (oynanan)   Collection C1, C2, C3, lansman 2024-08-19; ilk siparişler 2024-01-15 ve sonrası
    Günlük satış ve pazartesi fotoğrafları 2023-12-04 .. 2024-03-04, T'nin iki yanında.
"""

import importlib.util
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

_YOL = Path(__file__).resolve().parents[2] / "ortak" / "tests" / "conftest.py"
_spec = importlib.util.spec_from_file_location("ortak_conftest", _YOL)
_ortak = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_ortak)
bos, doldur, SEMA = _ortak.bos, _ortak.doldur, _ortak._SEMA

T = pd.Timestamp("2024-01-15")
BAS = pd.Timestamp("2023-12-04")     # pazartesi
SON = pd.Timestamp("2024-03-04")     # pazartesi
BEDENLER = ("S", "M")

# option -> (sezon, line, alt_kategori, segment, alis, liste, lansman, cikis)
OPTIONLAR = {
    "A1": ("AW23", "Collection", "Kazak", "orta", 100.0, 250.0, "2023-09-25", "2024-01-08"),
    "A2": ("AW23", "Collection", "Kazak", "orta", 110.0, 260.0, "2023-09-25", "2024-01-08"),
    "OA1": ("AW23", "Outlet", "Kazak", "orta", 50.0, 120.0, "2023-09-25", "2024-01-08"),
    "B1": ("SS24", "Collection", "Gömlek", "alt", 60.0, 150.0, "2024-01-01", "2024-08-26"),
    "B2": ("SS24", "Collection", "Gömlek", "alt", 70.0, 170.0, "2024-01-01", "2024-08-26"),
    "C1": ("AW24", "Collection", "Mont", "ust", 300.0, 700.0, "2024-08-19", "2025-02-24"),
    "C2": ("AW24", "Collection", "Mont", "orta", 200.0, 500.0, "2024-08-19", "2025-02-24"),
    "C3": ("AW24", "Collection", "Kazak", "orta", 120.0, 300.0, "2024-09-23", "2025-02-24"),
}
# option -> [(SKU başına ilk sipariş adedi, sipariş tarihi)]; AW24 kayıtları T'de ve sonrasında
SIPARIS = {
    "A1": [(40, "2023-02-01")], "A2": [(30, "2023-02-01")], "OA1": [(10, "2023-02-01")],
    "B1": [(50, "2023-07-10")], "B2": [(20, "2023-07-10")],
    "C1": [(25, "2024-01-15")], "C2": [(35, "2024-02-05")], "C3": [(15, "2024-08-12")],
}


def tablolar(tohum: int = 5) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(tohum)
    t = {ad: bos(ad) for ad in SEMA}
    t["magaza"] = doldur("magaza", [
        ("M001", "A", "İstanbul", "Marmara", 41.0, 29.0, "AVM", 400, 1, 5000, "2015-01-01", None),
        ("M002", "B", "İzmir", "Ege", 38.4, 27.1, "Cadde", 300, 1, 4000, "2016-01-01", None),
        ("ONL", "Online", "İstanbul", "Marmara", 41.0, 29.0, "Online", 0, 0, 0, "2012-01-01", None)])
    urun, siparis, satis, stok, sevk = [], [], [], [], []
    gunler = pd.date_range(BAS, SON, freq="D")
    pzt = [g for g in gunler if g.weekday() == 0]
    for o, (sz, line, alt, seg, alis, liste, lans, cik) in OPTIONLAR.items():
        for b in BEDENLER:
            u = f"{o}-{b}"
            urun.append((u, o, o[:1], "Model", "Ad", "Lumoda", "Kadın", "Giyim", alt, line, sz, 1,
                         "Siyah", "SYH", "Harf", b, 1, "k", "k", "d", "d", "d", seg, alis, liste,
                         lans, cik, "T01"))
    for o, kayitlar in SIPARIS.items():
        for adet, tarih in kayitlar:
            for b in BEDENLER:
                siparis.append((f"SP-{o}-{b}", "ilk", o, f"{o}-{b}", "T01", tarih, tarih, tarih,
                                adet))
    # satış ve stok yalnız T'nin iki yanında yaşayan option'larda (AW23, SS24, A1/A2'nin grubundaki Outlet
    # OA1) ve ayrıca bir AW24 SKU'sunda (T'den sonraki satış: aday kapısı bunu da görmemeli)
    for o in ("A1", "A2", "OA1", "B1", "B2", "C1"):
        lans = pd.Timestamp(OPTIONLAR[o][6])
        for b in BEDENLER:
            u = f"{o}-{b}"
            for m in ("M001", "M002", "ONL"):
                if m != "ONL":
                    sevk.append((BAS - pd.Timedelta(days=30), BAS - pd.Timedelta(days=28),
                                 "DEPO", m, u, 30, "ilk_dagitim", "P1"))
                for g in gunler:
                    if g < lans and o != "C1":
                        continue
                    n = int(rng.poisson(1.2))
                    if n:
                        satis.append((g, m, u, n, n * OPTIONLAR[o][5], 0.0, None))
                if m == "ONL":
                    continue
                for p in pzt:
                    stok.append((p, m, u, int(rng.integers(0, 6)), 7))
    t["urun"] = doldur("urun", urun)
    t["siparis"] = doldur("siparis", siparis)
    t["satis"] = doldur("satis", satis)
    t["stok"] = doldur("stok", stok)
    t["sevkiyat"] = doldur("sevkiyat", sevk)
    return t


def baglan(tablolar_: dict[str, pd.DataFrame]) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    for ad, df in tablolar_.items():
        con.register("_g", df)
        con.execute(f"create table {ad} as select * from _g")
        con.unregister("_g")
    return con

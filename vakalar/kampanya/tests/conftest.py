"""Ortak test araçları: elle kurulmuş küçük bir zincir (bellekte DuckDB)."""

import duckdb
import numpy as np
import pandas as pd
import pytest

GUNLER = pd.date_range("2023-01-01", "2023-12-31")
MAGAZALAR = [("A1", "A", "AVM"), ("A2", "A", "Cadde"), ("B1", "B", "AVM"), ("B2", "B", "Cadde"), ("C1", "C", "AVM"), ("OUT", "A", "Outlet"), ("ONL", "A", "Online")]
URUNLER = [("U1-S", "U1", "Üst Giyim", "Collection", 40.0, 100.0), ("U2-S", "U2", "Üst Giyim", "Basic", 40.0, 100.0),
           ("D1-S", "D1", "Dış Giyim", "Collection", 80.0, 200.0), ("E1-S", "E1", "Elbise & Tulum", "Collection", 60.0, 150.0)]
KAMPANYALAR = [
    ("K1", "kategori", "2023-03-06", "2023-03-12", "Üst Giyim", "", "A", 0.2),
    ("K2", "kategori", "2023-05-01", "2023-05-07", "Dış Giyim", "", "A,B", 0.3),
    ("K3", "kategori", "2023-07-03", "2023-07-09", "Üst Giyim", "", "B", 0.3),
    ("K4", "kategori", "2023-09-04", "2023-09-10", "Üst Giyim", "", "A", 0.4),     # IK1 ile çakışır: ölçüme girmez
    ("IK1", "ikinci_urun", "2023-09-06", "2023-09-15", "", "", "", 0.25),
]
EPS = {"Üst Giyim": 2.0, "Dış Giyim": 1.5, "Elbise & Tulum": 1.8}
TABAN = 2000


def zincir(carpan: dict[str, float] | None = None) -> duckdb.DuckDBPyConnection:
    """Gürültüsüz satış: her mağaza her üründen günde TABAN adet satar; kampanyada (1 − r)^(−ε · mağaza çarpanı) katı."""
    carpan = carpan or {}
    con = duckdb.connect()
    mag = pd.DataFrame(MAGAZALAR, columns=["magaza_id", "bolge", "tip"]).assign(acilis_tarihi=pd.Timestamp("2020-01-01"), kapanis_tarihi=pd.NaT)
    urun = pd.DataFrame(URUNLER, columns=["urun_id", "option_id", "ust_kategori", "line", "alis_fiyati", "liste_fiyati"]).assign(
        lansman_tarihi=pd.Timestamp("2022-07-04"), cikis_tarihi=pd.NaT)
    kamp = pd.DataFrame(KAMPANYALAR, columns=["kampanya_id", "tip", "baslangic", "bitis", "kapsam_ust_kategori", "kapsam_line", "kapsam_bolge", "oran"])
    kamp["baslangic"], kamp["bitis"] = pd.to_datetime(kamp["baslangic"]), pd.to_datetime(kamp["bitis"])
    satirlar = []
    for m, bolge, tip in MAGAZALAR:
        for uid, _, kat, _, _, liste in URUNLER:
            adet = np.full(len(GUNLER), TABAN, dtype=np.int64)
            oran = np.zeros(len(GUNLER))
            kid = np.full(len(GUNLER), None, dtype=object)
            for k in kamp.itertuples():
                icinde = (not k.kapsam_ust_kategori or k.kapsam_ust_kategori == kat) and (not k.kapsam_bolge or (bolge in k.kapsam_bolge.split(",") and tip != "Online"))
                if icinde:
                    g = (GUNLER >= k.baslangic) & (GUNLER <= k.bitis) & (oran < k.oran)
                    oran[g], kid[g] = k.oran, k.kampanya_id
            adet = np.rint(adet * np.power(1 - oran, -EPS[kat] * carpan.get(m, 1.0))).astype(np.int64)
            satirlar.append(pd.DataFrame({"tarih": GUNLER, "magaza_id": m, "urun_id": uid, "adet": adet, "tutar": adet * liste * (1 - oran),
                                          "indirim_tutari": adet * liste * oran, "kampanya_id": kid}))
    satis = pd.concat(satirlar, ignore_index=True)
    fiyat = pd.DataFrame({"hafta_baslangic": pd.to_datetime([]), "option_id": pd.Series([], dtype=str), "hat": pd.Series([], dtype=str), "indirim_orani": pd.Series([], dtype=float)})
    olay = pd.DataFrame({"magaza_id": pd.Series([], dtype=str), "olay": pd.Series([], dtype=str), "olay_tarihi": pd.to_datetime([]), "bitis_tarihi": pd.to_datetime([])})
    haftalar = pd.date_range("2023-01-02", "2023-12-25", freq="7D")
    stok = pd.DataFrame([(h, m, u[0], 7 * TABAN * (3 if u[2] == "Dış Giyim" else 1)) for h in haftalar for m, _, _ in MAGAZALAR for u in URUNLER], columns=["tarih", "magaza_id", "urun_id", "adet"])
    depo = pd.DataFrame([(h, u[0], 0) for h in haftalar for u in URUNLER], columns=["tarih", "urun_id", "adet"])
    for ad, df in (("magaza", mag), ("urun", urun), ("kampanya", kamp), ("satis", satis), ("fiyat", fiyat), ("magaza_olay", olay), ("stok", stok), ("depo_stok", depo)):
        con.register("_" + ad, df)
        con.execute(f"CREATE TABLE {ad} AS SELECT * FROM _{ad}")
        con.unregister("_" + ad)
    return con


@pytest.fixture(scope="session")
def duz():
    return zincir()

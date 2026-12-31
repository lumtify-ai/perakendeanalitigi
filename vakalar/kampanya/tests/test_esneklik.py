import numpy as np
import pytest
from conftest import zincir

from kampanya_plani import esneklik, sabitler as sb


def test_gurultusuz_zincirde_esneklik_geri_okunur(duz):
    o = esneklik.olc(esneklik.gozlemler(duz, "2023-12-31"))
    assert o.kategori["Üst Giyim"] == pytest.approx(2.0, abs=0.01)
    assert o.kategori["Dış Giyim"] == pytest.approx(1.5, abs=0.01)
    assert 1.5 < o.havuz < 2.0
    assert o.carpan.to_numpy() == pytest.approx(1.0, abs=0.01)


def test_iki_kat_esnek_magazanin_ham_carpani_iki_kat():
    o = esneklik.olc(esneklik.gozlemler(zincir({"A1": 2.0}), "2023-12-31"))
    assert o.ham_carpan["A1"] / o.ham_carpan["A2"] == pytest.approx(2.0, abs=0.02)
    assert o.carpan["A1"] < o.ham_carpan["A1"]   # çekme 1'e doğru
    assert o.carpan["A1"] == pytest.approx(esneklik.cek(o.ham_carpan["A1"], o.kampanya_sayisi["A1"]))


def test_cekme_elle():
    assert sb.CEKME == 2.0
    assert esneklik.cek(1.6, 2) == pytest.approx(1.3)
    assert esneklik.cek(1.6, 0) == pytest.approx(1.0)


def test_olculmemis_magaza_bir_olculmemis_kategori_havuzu_alir(duz):
    o = esneklik.olc(esneklik.gozlemler(duz, "2023-12-31"))
    h = o.hucre(["A1", "C1", "OUT"], ["Üst Giyim", "Elbise & Tulum"]).set_index(["magaza_id", "ust_kategori"])["eps"]
    assert "C1" not in o.carpan.index and "OUT" not in o.carpan.index   # C bölgesi hiç kampanya görmedi; outlet ölçülmez
    assert h["C1", "Üst Giyim"] == pytest.approx(o.kategori["Üst Giyim"])
    assert "Elbise & Tulum" not in o.kategori.index
    assert h["A1", "Elbise & Tulum"] == pytest.approx(o.havuz * o.carpan["A1"])


def test_suzgec(duz):
    g = esneklik.gozlemler(duz, "2023-12-31")
    assert sorted(g["kampanya_id"].unique()) == ["K1", "K2", "K3"]          # K4 ikinci ürün kampanyasına değiyor
    assert not g["magaza_id"].isin(["OUT", "ONL"]).any()
    assert sorted(esneklik.gozlemler(duz, "2023-06-30")["kampanya_id"].unique()) == ["K1", "K2"]   # son'dan sonra biten girmez
    k1 = g[g["kampanya_id"] == "K1"]
    assert set(k1.loc[k1["kapsam"], "magaza_id"]) == {"A1", "A2"} and set(k1.loc[~k1["kapsam"], "magaza_id"]) == {"B1", "B2", "C1"}


def test_did_elle():
    import pandas as pd
    g = pd.DataFrame([("K", "Üst Giyim", 0.2, "M1", True, False, 100), ("K", "Üst Giyim", 0.2, "M1", True, True, 200),
                      ("K", "Üst Giyim", 0.2, "M2", False, False, 100), ("K", "Üst Giyim", 0.2, "M2", False, True, 125)], columns=esneklik.SUTUNLAR)
    d = esneklik.did(g, [])
    assert d["y"].iat[0] == pytest.approx(np.log(2.0) - np.log(1.25))
    assert d["x"].iat[0] == pytest.approx(-np.log(0.8))
    assert d["w"].iat[0] == pytest.approx(1 / (1 / 200 + 1 / 100 + 1 / 125 + 1 / 100))

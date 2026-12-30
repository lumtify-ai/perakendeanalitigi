import numpy as np
import pandas as pd
import pytest

from kampanya_plani import iz, sabitler as sb, simulasyon


def kampanya_tablosu(satirlar):
    k = pd.DataFrame(satirlar, columns=["kampanya_id", "tip", "baslangic", "bitis", "kapsam_ust_kategori"])
    k["baslangic"], k["bitis"] = pd.to_datetime(k["baslangic"]), pd.to_datetime(k["bitis"])
    return k


def test_sec_elle():
    k = kampanya_tablosu([
        ("A", "kategori", "2025-02-01", "2025-02-07", "Üst Giyim"),      # 30 gün sonra B aynı kategoride: elenir
        ("B", "kategori", "2025-03-09", "2025-03-15", "Üst Giyim"),
        ("C", "kategori", "2025-03-01", "2025-03-07", "Dış Giyim"),
        ("D", "ikinci_urun", "2025-04-01", "2025-04-10", ""),
        ("E", "kategori", "2024-06-01", "2024-06-07", "Aksesuar"),       # karar döneminden önce
    ])
    ciro = pd.Series({"A": 900.0, "B": 100.0, "C": 300.0, "D": 5000.0, "E": 9000.0})
    assert iz._sec(k, ciro) == "C"
    assert iz._sec(k, ciro.drop("C")) == "B"
    with pytest.raises(ValueError):
        iz._sec(k[k["tip"] != "kategori"], ciro)


def test_hafta_no():
    assert iz.hafta_no([86, 92, 93, 99, 100, 106, 107, 113, 114], 100, 106).tolist() == [-2, -2, -1, -1, 0, 0, 1, 1, 2]


@pytest.mark.motor
def test_ciftin_kollari_kampanyadan_once_ayni_ve_bolumler_zinciri_toplar():
    from perakende_veri.v4.dunya import dunya_kur
    from perakende_veri.v4.magaza import Olcek
    from perakende_veri.v4.motor import simule_et
    from perakende_veri.v4.politika import Politikalar
    from perakende_veri.v4.takvim import gun_indisi
    w = dunya_kur(Olcek.KUCUK)
    kid = "KAT2025_06"
    r = w.kampanya[w.kampanya["kampanya_id"] == kid].iloc[0]
    g_bas, g_bit = gun_indisi(r.baslangic), gun_indisi(r.bitis)
    maske = iz.lumoda_maskesi(w, kid)
    assert maske.any() and not maske[(w.magazalar["tip"] == "Online").to_numpy()].any()
    t = iz.izle(simulasyon.takvimle(w), simulasyon.takvimle(w, cikar=frozenset({kid})), maske, g_bas, g_bit)
    assert set(t["bolum"]) == set(iz.BOLUMLER) and sorted(t["hafta"].unique()) == list(range(-sb.IZ_HAFTA_ONCE, sb.IZ_HAFTA_SONRA + 1))
    a, b = (t[t["kol"] == k].set_index(["bolum", "hafta"])[list(iz.OLCULER)] for k in ("kampanyali", "kampanyasiz"))
    once = a.index.get_level_values("hafta") < 0
    pd.testing.assert_frame_equal(a[once], b[once])
    kamp = ("kampanya_hucreleri", 0)
    assert a.loc[kamp, "adet"] > 1.2 * b.loc[kamp, "adet"]
    ham = simule_et(w, Politikalar())["satis"]
    for h, (lo, hi) in {0: (g_bas, g_bit), -1: (g_bas - 7, g_bas - 1), 2: (g_bit + 8, g_bit + 14)}.items():
        zincir = ham[(ham["gun"] >= lo) & (ham["gun"] <= hi)]
        assert a.xs(h, level="hafta")["adet"].sum() == zincir["adet"].sum()
        assert a.xs(h, level="hafta")["ciro"].sum() == pytest.approx(zincir["tutar"].sum())

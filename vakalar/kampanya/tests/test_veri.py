import numpy as np
import pandas as pd
import pytest

from kampanya_plani import esneklik, sabitler as sb, veri


def test_taban_liste_cirosu_bir_yil_onceyi_okur(duz):
    # 2024-03-06..12 sorulur; 2023'ün aynı günleri ± 14 gün okunur. A bölgesinde Üst Giyim o günlerde kampanyalı (K1):
    # kampanyalı günler atılır, kalan günlerin ortalaması alınır; A1 kampanyasız B1 ile aynı tabana iner.
    t = veri.taban_liste_cirosu(duz, "2024-03-06", "2024-03-12").set_index(["magaza_id", "ust_kategori"])["liste_ciro"]
    assert t["B1", "Üst Giyim"] == pytest.approx(2 * 7 * 2000 * 100.0)
    assert t["A1", "Üst Giyim"] == pytest.approx(t["B1", "Üst Giyim"])
    assert t["A1", "Dış Giyim"] == pytest.approx(7 * 2000 * 200.0)
    basic = veri.taban_liste_cirosu(duz, "2024-03-06", "2024-03-12", "Basic,NOS").set_index(["magaza_id", "ust_kategori"])["liste_ciro"]
    assert basic["B1", "Üst Giyim"] == pytest.approx(7 * 2000 * 100.0) and ("B1", "Dış Giyim") not in basic.index
    dar = veri.taban_liste_cirosu(duz, "2024-03-06", "2024-03-12", pencere=0).set_index(["magaza_id", "ust_kategori"])["liste_ciro"]
    assert ("A1", "Üst Giyim") not in dar.index      # pencere yokken bütün günler kampanyalı: taban kurulamaz


def test_marj_ve_cover(duz):
    m = veri.marj(duz, "2023-12-31")
    assert m["Üst Giyim"] == pytest.approx(0.4) and m["Dış Giyim"] == pytest.approx(0.4)
    c = veri.cover(duz, "2024-06-12")   # 2023-06-12 pazartesi
    assert c["Dış Giyim"] == pytest.approx(3.0 * c["Elbise & Tulum"])
    assert c.idxmax() == "Dış Giyim"


@pytest.mark.veri
def test_yayimlanan_veride_on_kategori_kampanyasi_ve_marj():
    con = veri.baglan()
    k = veri.kampanyalar(con)
    karar = k[(k["tip"] == "kategori") & (k["baslangic"] >= pd.Timestamp(sb.KARAR_BAS))]
    assert len(karar) == 10
    m = veri.marj(con, sb.OGRENME_SON)
    assert set(m.index) == set(sb.KATEGORILER) and m.between(0.3, 0.45).all()


@pytest.mark.veri
def test_karar_donemi_kaydi_olcumu_ve_tabani_degistirmez():
    """Karar döneminin satışı on katına çıkar; ölçüm, marj, taban ciro ve cover bit bit aynı kalır."""
    con = veri.baglan()
    k = veri.kampanyalar(con)
    slot = k[(k["tip"] == "kategori") & (k["baslangic"] >= pd.Timestamp(sb.KARAR_BAS))].iloc[0]
    def hepsi():
        o = esneklik.olc(esneklik.gozlemler(con))
        return o, veri.marj(con, sb.OGRENME_SON), veri.taban_liste_cirosu(con, slot.baslangic, slot.bitis), veri.cover(con, slot.baslangic)
    o1, m1, t1, c1 = hepsi()
    assert 1.5 < o1.havuz < 2.0
    con.execute(f"CREATE TEMP TABLE satis AS SELECT * REPLACE (CASE WHEN tarih >= DATE '{sb.KARAR_BAS}' THEN adet * 10 ELSE adet END AS adet) FROM satis")
    con.execute(f"CREATE TEMP TABLE stok AS SELECT * REPLACE (CASE WHEN tarih >= DATE '{sb.KARAR_BAS}' THEN 0 ELSE adet END AS adet) FROM stok")
    o2, m2, t2, c2 = hepsi()
    assert con.execute(f"SELECT MAX(adet) FROM satis WHERE tarih >= DATE '{sb.KARAR_BAS}'").fetchone()[0] >= 10
    assert o1.havuz == o2.havuz and o1.kategori.equals(o2.kategori) and o1.carpan.equals(o2.carpan)
    # Ondalıklı toplamlar DuckDB'de iş parçacığı sırasına göre son basamakta oynar; adet toplamları (ölçüm) bit bit aynıdır.
    assert np.allclose(m1, m2, rtol=1e-12) and np.allclose(c1, c2, rtol=1e-12)
    assert t1[["magaza_id", "ust_kategori"]].equals(t2[["magaza_id", "ust_kategori"]]) and np.allclose(t1["liste_ciro"], t2["liste_ciro"], rtol=1e-12)

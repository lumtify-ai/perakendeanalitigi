"""`rasyonalizasyon.kaynak`: karar anı, adaylar, geçmiş, stoksuzluk olayları (oyuncak dünya) ve
yayımlanan v4'te beklenen karar günleri ve aday sayıları (`veri`)."""

import pandas as pd
import pytest
from oyuncak import T, baglan, tablolar

from rasyonalizasyon import kaynak


@pytest.fixture(scope="module")
def con():
    c = baglan(tablolar())
    yield c
    c.close()


# ------------------------------------------------------------------ karar anı, adaylar


def test_baska_sezon_reddedilir(con):
    for f in (kaynak.karar_ani, kaynak.adaylar):
        with pytest.raises(ValueError, match="SS23"):
            f(con, "SS23")


def test_karar_ani_oyuncak(con):
    assert kaynak.karar_ani(con, "AW24") == T.date()


def test_adaylar_oyuncak(con):
    a = kaynak.adaylar(con, "AW24")
    assert list(a.columns) == ["option_id", "alt_kategori", "fiyat_segmenti", "ust_kategori",
                               "alis_fiyati", "liste_fiyati", "plan_adet"]
    assert list(a["option_id"]) == ["C1", "C2", "C3"]
    # plan_adet: SKU'ların ilk sipariş toplamı (iki beden), tarihten bağımsız
    assert list(a["plan_adet"]) == [50, 70, 30]
    assert a["plan_adet"].dtype.kind == "i"
    c1 = a.set_index("option_id").loc["C1"]
    assert (c1["alt_kategori"], c1["fiyat_segmenti"], c1["alis_fiyati"], c1["liste_fiyati"]) == (
        "Mont", "ust", 300.0, 700.0)
    assert "OA1" not in set(a["option_id"])        # yalnız Collection, yalnız o sezon


# ------------------------------------------------------------------ geçmiş


def test_gecmis_kapsami(con):
    g = kaynak.gecmis(con, T)
    assert list(g.columns) == ["option_id", "sezon_kodu", "alt_kategori", "fiyat_segmenti", "alis_fiyati",
                               "liste_fiyati", "plan_adet", "satis_adet_t", "ciro_t", "gun_t", "kapandi"]
    # t'den önce lansmanı olan Collection option'ları: AW23 ve SS24 (AW24 sonradan, Outlet kapsam dışı)
    assert sorted(g["option_id"]) == ["A1", "A2", "B1", "B2"]
    g = g.set_index("option_id")
    assert g["kapandi"].to_dict() == {"A1": True, "A2": True, "B1": False, "B2": False}
    assert g["plan_adet"].to_dict() == {"A1": 80, "A2": 60, "B1": 100, "B2": 40}
    # gün sayısı: lansmandan min(t, çıkış)'a
    assert g.loc["A1", "gun_t"] == (pd.Timestamp("2024-01-08") - pd.Timestamp("2023-09-25")).days
    assert g.loc["B1", "gun_t"] == 14


def test_acik_sezon_t_ye_kadar(con):
    """`kapandi=False` satırlarının satışı `< t`: toplam elle hesaplanan `tarih < t` toplamıdır."""
    g = kaynak.gecmis(con, T).set_index("option_id")
    for o in ("B1", "B2"):
        elle = con.execute(
            "select coalesce(sum(s.adet), 0), coalesce(sum(s.tutar), 0) from satis s "
            "join urun u using(urun_id) where u.option_id = ? and s.tarih < ?", [o, T]).fetchone()
        assert not g.loc[o, "kapandi"]
        assert g.loc[o, "satis_adet_t"] == elle[0] and g.loc[o, "ciro_t"] == pytest.approx(elle[1])
        assert elle[0] > 0
    tum = con.execute("select sum(s.adet) from satis s join urun u using(urun_id) "
                      "where u.option_id = 'B1'").fetchone()[0]
    assert g.loc["B1", "satis_adet_t"] < tum


def test_gecmis_mukerrer_satis_tek_sayilir():
    t = tablolar()
    satir = t["satis"][t["satis"]["urun_id"].eq("A1-S") & t["satis"]["tarih"].lt(T)].iloc[[0]]
    c0 = baglan(t)
    onceki = kaynak.gecmis(c0, T).set_index("option_id")["satis_adet_t"]
    c0.close()
    t["satis"] = pd.concat([t["satis"], satir], ignore_index=True)
    c1 = baglan(t)
    sonra = kaynak.gecmis(c1, T).set_index("option_id")["satis_adet_t"]
    c1.close()
    assert sonra.equals(onceki)


# ------------------------------------------------------------------ stoksuzluk olayları


def test_stoksuzluk_olaylari_bicim(con):
    e = kaynak.stoksuzluk_olaylari(con, T)
    assert list(e.columns) == ["magaza_id", "option_id", "alt_kategori", "fiyat_segmenti", "gun",
                               "durum"]
    assert len(e) > 0
    assert set(e["durum"]) <= {"stoklu", "tukenen", "bos"}
    assert e["gun"].max() < T                          # t'den önce
    assert set(e["option_id"]) <= {"A1", "A2", "B1", "B2"}   # Collection, lansmanı t'den önce
    assert not e.duplicated(["magaza_id", "option_id", "gun"]).any()
    assert "ONL" not in set(e["magaza_id"])


def test_stoksuzluk_option_gunu_en_iyi_beden_durumudur(con):
    """Option-mağaza-gün durumu: herhangi bir beden stoklu ise stoklu, değilse herhangi biri
    tükenen ise tükenen, değilse boş."""
    from perakende_analitik import stok
    e = kaynak.stoksuzluk_olaylari(con, T)
    g = stok.gunluk_magaza(con, e["gun"].min(), T - pd.Timedelta(days=1))
    g = g[g["option_id"].astype(str).isin(["A1", "A2", "B1", "B2"])]
    g = g[g["tarih"] < T]
    # kapı yalnız t'den önceki satır/fotoğrafları görür; ham hesap t sonrasını da görür, bu yüzden
    # yalnız kapının döndürdüğü hücre-günlerde karşılaştırılır
    sira = {"stoklu": 0, "tukenen": 1, "bos": 2}
    g["k"] = g["durum"].astype(str).map(sira)
    ref = (g.groupby([g["magaza_id"].astype(str), g["option_id"].astype(str), "tarih"],
                     observed=True)["k"].min().rename("k").reset_index())
    m = e.assign(magaza_id=e["magaza_id"].astype(str), option_id=e["option_id"].astype(str)).merge(
        ref, left_on=["magaza_id", "option_id", "gun"], right_on=["magaza_id", "option_id", "tarih"])
    assert len(m) > 0
    assert (m["durum"].map(sira) == m["k"]).all()


def test_grup_durumlari_butun_line_lar(con):
    """`grup_durumlari` = `stoksuzluk_olaylari` + öbür line'lar (aynı kural, `line` sütunu): Collection satırları
    birebir aynı, Outlet OA1 de görünür (A1/A2'nin grubunda eş)."""
    d = kaynak.grup_durumlari(con, T)
    assert list(d.columns) == ["magaza_id", "option_id", "line", "alt_kategori", "fiyat_segmenti", "gun",
                               "durum"]
    assert d["gun"].max() < T and "ONL" not in set(d["magaza_id"])
    assert not d.duplicated(["magaza_id", "option_id", "gun"]).any()
    assert set(d["line"]) == {"Collection", "Outlet"} and "OA1" in set(d["option_id"])
    oa1 = d[d["option_id"] == "OA1"].iloc[0]
    assert (oa1["line"], oa1["alt_kategori"], oa1["fiyat_segmenti"]) == ("Outlet", "Kazak", "orta")
    col = d[d["line"] == "Collection"].drop(columns="line").reset_index(drop=True)
    pd.testing.assert_frame_equal(col, kaynak.stoksuzluk_olaylari(con, T))


# ------------------------------------------------------------------ günlük satış


def test_gunluk_satis_bicim_ve_toplam(con):
    """Mağaza × option × gün brüt satış (iadeler hariç), bütün line'lar, `ONL` yok, yalnız `t`'den önceki
    `gun` gün; toplam elle hesaplananla aynı."""
    s = kaynak.gunluk_satis(con, T)
    assert list(s.columns) == ["magaza_id", "option_id", "alt_kategori", "fiyat_segmenti", "gun", "adet"]
    assert len(s) > 0 and s["gun"].max() < T
    assert "ONL" not in set(s["magaza_id"])
    assert not s.duplicated(["magaza_id", "option_id", "gun"]).any()
    assert (s["adet"] > 0).all() and s["adet"].dtype.kind == "i"
    assert s.equals(s.sort_values(["gun", "magaza_id", "option_id"]).reset_index(drop=True))
    elle = con.execute("""
        select u.option_id, sum(a.adet) from (select distinct * from satis) a join urun u using (urun_id)
        where a.tarih < ? and a.magaza_id::varchar <> 'ONL' and a.adet > 0 group by 1""", [T]).fetchall()
    assert s.groupby("option_id")["adet"].sum().to_dict() == {o: n for o, n in elle}
    a1 = s[s["option_id"] == "A1"].iloc[0]
    assert (a1["alt_kategori"], a1["fiyat_segmenti"]) == ("Kazak", "orta")
    kisa = kaynak.gunluk_satis(con, T, gun=7)
    assert kisa["gun"].min() >= T - pd.Timedelta(days=7) and kisa["gun"].max() < T


def test_gunluk_satis_iade_ve_mukerrer():
    """İade satırı (negatif adet) sayılmaz; mükerrer satış satırı tek sayılır."""
    t = tablolar()
    c0 = baglan(t)
    once = kaynak.gunluk_satis(c0, T)
    c0.close()
    satir = t["satis"][t["satis"]["urun_id"].eq("B1-S") & t["satis"]["tarih"].lt(T)].iloc[[0]]
    iade = satir.assign(adet=-1, tutar=-150.0, tarih=satir["tarih"] + pd.Timedelta(days=1))
    t["satis"] = pd.concat([t["satis"], satir, iade], ignore_index=True)
    c1 = baglan(t)
    sonra = kaynak.gunluk_satis(c1, T)
    c1.close()
    pd.testing.assert_frame_equal(once, sonra)


# ------------------------------------------------------------------ yayımlanan v4


@pytest.fixture(scope="module")
def v4():
    from perakende_analitik import kaynak as ok
    if not ok.VARSAYILAN_YOL.exists():
        pytest.skip("v4 verisi yok")
    c = ok.baglan()
    yield c
    c.close()


@pytest.mark.veri
def test_karar_ani_aw24_ss25(v4):
    assert kaynak.karar_ani(v4, "AW24") == pd.Timestamp("2024-01-15").date()
    assert kaynak.karar_ani(v4, "SS25") == pd.Timestamp("2024-07-08").date()


@pytest.mark.veri
@pytest.mark.parametrize("sezon", ["AW24", "SS25"])
def test_adaylar_210(v4, sezon):
    a = kaynak.adaylar(v4, sezon)
    assert len(a) == 210 and a["option_id"].is_unique
    assert (a["plan_adet"] > 0).all()
    assert not a.isna().any().any()

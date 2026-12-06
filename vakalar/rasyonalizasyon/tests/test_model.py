"""`rasyonalizasyon.model`: iki dünyanın karşılaştırılması (taşırsam / kesersem), kesilenin talebinin kalanlara
dağıtılması ve karar anı verisinden `Girdi` kurulması. Oyuncak girdiler elle yazılır; `girdi_kur` oyuncak
v4 dünyasında (`oyuncak.py`) koşar."""

import dataclasses

import numpy as np
import pandas as pd
import pytest
from oyuncak import T, baglan, tablolar

from rasyonalizasyon import kaynak, kural, model, simulasyon
from rasyonalizasyon.sabitler import TALEP_ORANI_EN_AZ

ALIS = 100.0
MARJ = 80.0


def _adaylar(satirlar) -> pd.DataFrame:
    """satirlar: (option_id, alt_kategori, fiyat_segmenti, plan_adet[, alis])."""
    rows = [(o, a, s, a, (r[0] if r else ALIS), 2.5 * (r[0] if r else ALIS), q) for o, a, s, q, *r in satirlar]
    return pd.DataFrame(rows, columns=["option_id", "alt_kategori", "fiyat_segmenti", "ust_kategori",
                                       "alis_fiyati", "liste_fiyati", "plan_adet"])


def _gecmis(satirlar) -> pd.DataFrame:
    """satirlar: (option_id, alt_kategori, fiyat_segmenti, plan_adet | None, satis_adet_t, kapandi[, ciro])."""
    rows = []
    for o, a, s, q, n, k, *c in satirlar:
        ciro = c[0] if c else n * (ALIS + MARJ)
        rows.append((o, "SS23", a, s, ALIS, 2.5 * ALIS, q, n, ciro, 120, k))
    g = pd.DataFrame(rows, columns=["option_id", "sezon_kodu", "alt_kategori", "fiyat_segmenti", "alis_fiyati",
                                    "liste_fiyati", "plan_adet", "satis_adet_t", "ciro_t", "gun_t", "kapandi"])
    return g.astype({"plan_adet": "Int64", "satis_adet_t": "int64"})


def _pay(paylar: dict[str, float]) -> pd.DataFrame:
    return pd.DataFrame({"alt_kategori": list(paylar), "pay": list(paylar.values()),
                         "olay_sayisi": 500, "kaynak": "alt_kategori"})


def _marj(gruplar, deger: float = MARJ) -> pd.Series:
    idx = pd.MultiIndex.from_tuples(gruplar, names=["alt_kategori", "fiyat_segmenti"])
    return pd.Series(deger, index=idx, name="marj")


def _girdi(adaylar, talep=None, pay=0.30, gecmis=None) -> model.Girdi:
    gruplar = sorted(set(zip(adaylar["alt_kategori"], adaylar["fiyat_segmenti"])))
    altlar = sorted({a for a, _ in gruplar})
    if gecmis is None:     # her alt kategoride ~tam satan geçmiş (oran 1)
        gecmis = _gecmis([(f"H{a}{i}", a, "orta", 100, 100, True) for a in altlar
                          for i in range(TALEP_ORANI_EN_AZ)])
    return model.Girdi(adaylar=adaylar, gecmis=gecmis, pay=_pay({a: pay for a in altlar}),
                       talep=None if talep is None else pd.Series(talep, dtype="float64"),
                       marj=_marj(gruplar))


# ---------------------------------------------------------------------------
# degerle
# ---------------------------------------------------------------------------


def test_net_negatifse_keser():
    """Plan adedinin büyük kısmı satılmayacak option (Z: 1.000 alınır, talep 100) kesilir; talebi planını
    aşan (G) taşınır. Değerler elle: taşırsam = satılan × (alış + marj) − alış × plan; kesersem = pay ×
    satılan × marj (R14: planın karşılayamadığı talep iki dünyada da geçer)."""
    a = _adaylar([("Z", "Kazak", "orta", 1000), ("G", "Kazak", "orta", 500)])
    d = model.degerle(_girdi(a, talep={"Z": 100.0, "G": 800.0}, pay=0.30)).set_index("option_id")
    assert list(model.degerle(_girdi(a, talep={"Z": 100.0, "G": 800.0})).columns) == [
        "option_id", "beklenen_tasi", "beklenen_kes", "net", "kes"]
    assert d.loc["Z", "beklenen_tasi"] == pytest.approx(100 * (ALIS + MARJ) - ALIS * 1000)     # −82.000
    assert d.loc["Z", "beklenen_kes"] == pytest.approx(0.30 * 100 * MARJ)                     # 2.400
    assert d.loc["G", "beklenen_tasi"] == pytest.approx(500 * (ALIS + MARJ) - ALIS * 500)     # 40.000
    assert d.loc["G", "beklenen_kes"] == pytest.approx(0.30 * 500 * MARJ)                     # min(800, 500)
    assert d["net"].to_dict() == pytest.approx((d["beklenen_tasi"] - d["beklenen_kes"]).to_dict())
    assert d["kes"].to_dict() == {"Z": True, "G": False}
    assert d["kes"].dtype == bool


def test_talep_verilmezse_gecmis_oranindan():
    """`talep=None`: beklenen talep plan × alt kategorinin gerçekleşen ÷ plan ortalaması, beklenen satış
    plan × ortalama min(oran, 1). Kazak geçmişi planın dörtte birini satmış → Kazak option'ı kesilir; Gömlek
    planı aşmış (oran 1,5; satış plana kırpılır) → taşınır. Açık sezon ve planı bilinmeyen (pencere öncesi)
    satırlar sayılmaz: sayılsalardı Kazak'ın oranı 1'e çıkardı."""
    n = TALEP_ORANI_EN_AZ
    g = _gecmis([(f"K{i}", "Kazak", "orta", 400, 100, True) for i in range(n)]
                + [(f"G{i}", "Gömlek", "alt", 100, 150, True) for i in range(n)]
                + [(f"KA{i}", "Kazak", "orta", 100, 100, False) for i in range(3 * n)]     # açık sezon
                + [(f"KN{i}", "Kazak", "orta", None, 5000, True) for i in range(3 * n)])  # AW22 gibi: plan NA
    a = _adaylar([("Z", "Kazak", "orta", 1000), ("G", "Gömlek", "alt", 200)])
    b = model.beklenen(_girdi(a, gecmis=g)).set_index("option_id")
    assert b.loc["Z", "beklenen_talep"] == pytest.approx(250.0)
    assert b.loc["Z", "beklenen_satis"] == pytest.approx(250.0)
    assert b.loc["G", "beklenen_talep"] == pytest.approx(300.0)
    assert b.loc["G", "beklenen_satis"] == pytest.approx(200.0)
    d = model.degerle(_girdi(a, gecmis=g)).set_index("option_id")
    assert d["kes"].to_dict() == {"Z": True, "G": False}


def test_az_satirli_alt_kategori_zincir_oranina_duser():
    """Kapanmış satırı `TALEP_ORANI_EN_AZ`'dan az alt kategori zincirin bütün kapanmış satırlarının oranını
    alır; dağılım satırların kendisidir (ortalama min(oran, 1) ≠ min(ortalama oran, 1))."""
    n = TALEP_ORANI_EN_AZ
    g = _gecmis([(f"K{i}", "Kazak", "orta", 100, (50 if i % 2 else 150), True) for i in range(n)]
                + [(f"M{i}", "Mont", "ust", 100, 20, True) for i in range(n - 1)])
    o = model.oran_tablosu(g, ["Kazak", "Mont", "Şal"]).set_index("alt_kategori")
    assert o.loc["Kazak", "kaynak"] == "alt_kategori" and o.loc["Kazak", "n"] == n
    assert o.loc["Kazak", "talep_orani"] == pytest.approx(1.0)
    assert o.loc["Kazak", "satis_orani"] == pytest.approx(0.75)        # (0,5 + 1) ÷ 2
    zincir = np.r_[np.where(np.arange(n) % 2, 0.5, 1.5), np.full(n - 1, 0.2)]
    for ak in ("Mont", "Şal"):                                         # az satır ve hiç satır yok
        assert o.loc[ak, "kaynak"] == "zincir" and o.loc[ak, "n"] == 2 * n - 1
        assert o.loc[ak, "talep_orani"] == pytest.approx(zincir.mean())
        assert o.loc[ak, "satis_orani"] == pytest.approx(np.minimum(zincir, 1).mean())


def test_yuksek_payda_kesmek_ucuz():
    """Aynı option, pay 0,40 ve 0,20: 0,40'ta talebin daha çoğu gruptaki öbür option'lara geçer, kesmenin
    getirisi (`beklenen_kes`) iki katı, net küçük; taşımanın değeri paydan bağımsız."""
    a = _adaylar([("Z", "Tişört", "giris", 600), ("Y", "Tişört", "giris", 600)])
    talep = {"Z": 300.0, "Y": 900.0}
    d40 = model.degerle(_girdi(a, talep=talep, pay=0.40)).set_index("option_id")
    d20 = model.degerle(_girdi(a, talep=talep, pay=0.20)).set_index("option_id")
    assert d40.loc["Z", "beklenen_kes"] > d20.loc["Z", "beklenen_kes"]
    assert d40.loc["Z", "beklenen_kes"] == pytest.approx(2 * d20.loc["Z", "beklenen_kes"])
    assert d40.loc["Z", "beklenen_tasi"] == pytest.approx(d20.loc["Z", "beklenen_tasi"])
    assert d40.loc["Z", "net"] < d20.loc["Z", "net"]


def test_pay_alt_kategoriden_okunur():
    """Pay `alt_kategori`'ye göre aranır (Ruling R11: `gecis_payi` çıktısı olduğu gibi); eksik alt kategori
    ve eksik talep hata verir."""
    a = _adaylar([("Z", "Tişört", "giris", 600), ("M", "Mont", "ust", 100)])
    g = dataclasses.replace(_girdi(a, talep={"Z": 300.0, "M": 100.0}),
                            pay=_pay({"Tişört": 0.40, "Mont": 0.10}).assign(kaynak=["alt_kategori", "zincir"]))
    b = model.beklenen(g).set_index("option_id")
    assert b.loc["Z", "pay"] == 0.40 and b.loc["M", "pay"] == 0.10
    with pytest.raises(ValueError, match="Mont"):
        model.degerle(dataclasses.replace(g, pay=_pay({"Tişört": 0.4})))
    with pytest.raises(ValueError, match="M"):
        model.degerle(dataclasses.replace(g, talep=pd.Series({"Z": 300.0})))
    with pytest.raises(ValueError, match="marj"):
        model.degerle(dataclasses.replace(g, marj=_marj([("Tişört", "giris")])))
    for kotu in (np.nan, -0.1, 1.2):                    # NaN pay net'i NaN, kes'i sessizce False yapardı
        with pytest.raises(ValueError, match="Mont"):
            model.degerle(dataclasses.replace(g, pay=_pay({"Tişört": 0.4, "Mont": kotu})))


def test_plan_adedi_sifir_reddedilir():
    """Plan adedi 0 olan aday: kesmek de taşımak da bir şey değiştirmez; model ve kural hata verir."""
    a = _adaylar([("Z", "Kazak", "orta", 0), ("G", "Kazak", "orta", 500)])
    with pytest.raises(ValueError, match="plan adedi 0"):
        model.degerle(_girdi(a, talep={"Z": 10.0, "G": 600.0}))
    with pytest.raises(ValueError, match="plan adedi 0"):
        model.degerle(_girdi(a))
    with pytest.raises(ValueError, match="plan adedi 0"):
        kural.kes(a)


# ---------------------------------------------------------------------------
# carpan
# ---------------------------------------------------------------------------


def test_carpan_kesilenin_talebini_dagitir():
    """Kesilene 0; aynı (alt kategori, fiyat segmenti) grubunda kalanlara plan payıyla Σ pay × kesilen talebi
    kadar ek adet; kesmeyen grup haritada yok; bütünü kesilen grupta talebin gideceği yer yok (yalnız 0)."""
    a = _adaylar([("Z", "Kazak", "orta", 1000), ("G1", "Kazak", "orta", 500), ("G2", "Kazak", "orta", 1500),
                  ("M1", "Mont", "ust", 300), ("M2", "Mont", "ust", 300),
                  ("T1", "Tişört", "giris", 900), ("T2", "Tişört", "giris", 900)])
    talep = {"Z": 100.0, "G1": 900.0, "G2": 2000.0, "M1": 400.0, "M2": 500.0, "T1": 50.0, "T2": 60.0}
    g = _girdi(a, talep=talep, pay=0.30)
    d = model.degerle(g)
    assert set(d.loc[d["kes"], "option_id"]) == {"Z", "T1", "T2"}
    c = model.carpan(g, d)
    assert set(c) == {"Z", "G1", "G2", "T1", "T2"}
    assert c["Z"] == c["T1"] == c["T2"] == 0.0
    plan = a.set_index("option_id")["plan_adet"]
    ek = sum((c[o] - 1) * plan[o] for o in ("G1", "G2"))
    s_z = model.beklenen(g).set_index("option_id").loc["Z", "beklenen_satis"]
    assert s_z == min(talep["Z"], plan["Z"])
    assert ek == pytest.approx(0.30 * s_z)                                 # Σ (c − 1) × q_kalan = Σ p × S
    assert c["G1"] == pytest.approx(c["G2"]) and c["G1"] > 1               # plan payıyla: oran aynı
    assert all(isinstance(k, str) and isinstance(v, float) for k, v in c.items())


def test_carpan_talep_verilmezse_kestirilen_talep():
    """`talep=None`: dağıtılan talep `beklenen` ile aynı kestirimdir (plan × ortalama oran)."""
    n = TALEP_ORANI_EN_AZ
    g_ = _gecmis([(f"K{i}", "Kazak", "orta", 400, 100, True) for i in range(n)])
    a = _adaylar([("Z", "Kazak", "orta", 1000, 300.0), ("G", "Kazak", "orta", 500, 10.0)])
    g = _girdi(a, gecmis=g_, pay=0.20)
    d = model.degerle(g)
    assert d.set_index("option_id")["kes"].to_dict() == {"Z": True, "G": False}
    c = model.carpan(g, d)
    assert (c["G"] - 1) * 500 == pytest.approx(0.20 * 1000 * 0.25)          # p × S, S = plan × ort min(R, 1)


def test_kahin_noktasi_cok_satani_kesmez():
    """R14: nokta talep (kâhin) planın çok üstündeyse (D ≫ q) planı aşan talep iki dünyada da geçer; çok satan
    kesilmez (eski `p × D` sayımı D > q ÷ p'de keserdi), planın çok altında kalan (D ≪ q) kesilir. Çarpan
    kesilenin `p × min(D, q)`'sunu dağıtır."""
    a = _adaylar([("Y", "Kazak", "orta", 100), ("F", "Kazak", "orta", 1000), ("K", "Kazak", "orta", 400)])
    talep = {"Y": 10_000.0, "F": 50.0, "K": 400.0}
    g = _girdi(a, talep=talep, pay=0.40)
    d = model.degerle(g).set_index("option_id")
    assert d["kes"].to_dict() == {"Y": False, "F": True, "K": False}
    assert d.loc["Y", "beklenen_kes"] == pytest.approx(0.40 * 100 * MARJ)
    assert d.loc["Y", "net"] == pytest.approx(100 * MARJ * (1 - 0.40))
    c = model.carpan(g, d.reset_index())
    assert c["F"] == 0.0
    assert (c["Y"] - 1) * 100 + (c["K"] - 1) * 400 == pytest.approx(0.40 * 50)


def test_hic_kesmeyen_kol_lumoda():
    """Review Focus: model hiçbir option'ı kesmezse çarpan boş haritadır ve simülasyon anahtarı Lumoda'nınkiyle
    (`carpan=None`) aynıdır: kol Lumoda'yla aynı dünyayı kurar, fark 0."""
    a = _adaylar([("A", "Kazak", "orta", 500), ("B", "Kazak", "orta", 400), ("C", "Mont", "ust", 300)])
    g = _girdi(a, talep={"A": 600.0, "B": 450.0, "C": 280.0})
    d = model.degerle(g)
    assert not d["kes"].any()
    c = model.carpan(g, d)
    assert c == {}
    kol = simulasyon.hazirla("model", yol=0, carpan=c, parametreler={}, olcek="kucuk")
    lumoda = simulasyon.hazirla("model", yol=0, carpan=None, parametreler={}, olcek="kucuk")
    assert kol.anahtar == lumoda.anahtar and kol.carpan is None and kol.kesilen == ()


def test_carpan_degerle_ile_eslesmeli():
    a = _adaylar([("A", "Kazak", "orta", 500), ("B", "Kazak", "orta", 400)])
    g = _girdi(a, talep={"A": 600.0, "B": 450.0})
    d = model.degerle(g)
    with pytest.raises(ValueError):
        model.carpan(g, d.iloc[:1])


# ---------------------------------------------------------------------------
# marj ve girdi_kur
# ---------------------------------------------------------------------------


def test_marj_tablosu_gecmisten_ve_zincirden():
    """Grubun planı bilinen (lansmanından beri görülen) satırları yetiyorsa marj = Σ(ciro − satış × alış) ÷
    Σ satış; yetmiyorsa zincirin fiyat gerçekleşme oranı × grubun adaylarının ortalama liste fiyatı − ortalama
    alış. Planı bilinmeyen satırlar (pencere öncesi sezonun yalnız kuyruğu görünür) sayılmaz; açık sezon
    o güne kadarki hâliyle sayılır."""
    g = _gecmis([("K1", "Kazak", "orta", 100, 100, True, 100 * 200.0),
                 ("K2", "Kazak", "orta", 100, 300, False, 300 * 160.0),
                 ("K3", "Kazak", "orta", 100, 100, True, 100 * 200.0),
                 ("KN", "Kazak", "orta", None, 1000, True, 1000 * 50.0)])     # sayılmaz
    a = _adaylar([("C1", "Kazak", "orta", 100), ("C2", "Mont", "ust", 100, 400.0),
                  ("C3", "Mont", "ust", 100, 200.0)])
    m = model.marj_tablosu(g, a).set_index(["alt_kategori", "fiyat_segmenti"])
    assert m.loc[("Kazak", "orta"), "marj"] == pytest.approx((20000 + 48000 + 20000) / 500 - ALIS)
    assert m.loc[("Kazak", "orta"), "kaynak"] == "gecmis" and m.loc[("Kazak", "orta"), "n"] == 3
    rho = (20000 + 48000 + 20000) / (500 * 2.5 * ALIS)                       # zincirin fiyat gerçekleşmesi
    assert m.loc[("Mont", "ust"), "marj"] == pytest.approx(rho * 2.5 * 300.0 - 300.0)
    assert m.loc[("Mont", "ust"), "kaynak"] == "zincir" and m.loc[("Mont", "ust"), "n"] == 0


@pytest.fixture(scope="module")
def con():
    c = baglan(tablolar())
    yield c
    c.close()


def test_gecmis_fiyat_sutunlari(con):
    """`kaynak.gecmis` marj ve oran için alt kategori, fiyat segmenti, alış ve liste fiyatını taşır."""
    g = kaynak.gecmis(con, T).set_index("option_id")
    assert (g.loc["A1", "alt_kategori"], g.loc["A1", "fiyat_segmenti"], g.loc["A1", "alis_fiyati"],
            g.loc["A1", "liste_fiyati"]) == ("Kazak", "orta", 100.0, 250.0)
    assert g.loc["B2", "alis_fiyati"] == 70.0


def test_girdi_kur_oyuncak(con):
    pay = _pay({"Kazak": 0.25, "Mont": 0.20})
    g = model.girdi_kur(con, "AW24", pay=pay)
    assert list(g.adaylar["option_id"]) == ["C1", "C2", "C3"]
    pd.testing.assert_frame_equal(g.gecmis, kaynak.gecmis(con, T))
    assert g.pay is pay and g.talep is None
    assert set(g.marj.index) == {("Mont", "ust"), ("Mont", "orta"), ("Kazak", "orta")}
    assert g.marj.index.names == ["alt_kategori", "fiyat_segmenti"] and (g.marj > 0).all()
    d = model.degerle(g)
    assert list(d["option_id"]) == ["C1", "C2", "C3"]
    talep = pd.Series({"C1": 10.0, "C2": 70.0, "C3": 30.0})
    assert model.girdi_kur(con, "AW24", pay=pay, talep=talep).talep is talep
    with pytest.raises(ValueError):
        model.girdi_kur(con, "SS23", pay=pay)

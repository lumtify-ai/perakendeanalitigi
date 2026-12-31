from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from kampanya_plani import plan as pl, sabitler as sb, simulasyon

motor = pytest.mark.motor


def test_ozet_elle():
    """İki option, üç hücre; karar döneminde iki satış ve bir iade, dönemden önce bir satış."""
    from perakende_veri.v4.takvim import gun_indisi
    g0, g1 = gun_indisi(sb.KARAR_BAS), gun_indisi(sb.KARAR_SON)
    w = SimpleNamespace(optionlar=pd.DataFrame({"alis_fiyati": [40.0, 80.0], "ust_kategori": ["Üst Giyim", "Dış Giyim"]}),
                        hucre_option=np.array([0, 0, 1]), sku_option=np.array([0, 1]))
    ham = {
        "satis": pd.DataFrame({"gun": [g0 - 1, g0, g0 + 5, g1], "hucre": [0, 0, 2, 1], "adet": [9, 3, 2, -1], "tutar": [900.0, 270.0, 400.0, -100.0],
                               "indirim_tutari": [0.0, 30.0, 0.0, 0.0], "kampanya_id": [-1, 0, -1, -1]}),
        "gizli_kayip": pd.DataFrame({"gun": [g0 + 1, g1 + 1], "hucre": [0, 0], "adet": [4, 7]}),
        "kalite": pd.DataFrame({"gun": [g0 + 2, g0 - 3], "option": [1, 0], "adet": [10, 50], "tip": ["rpt", "ilk"]}),
        "stok": pd.DataFrame({"gun": [g1 - 6, g1 - 6, g1 - 13], "hucre": [0, 2, 0], "adet": [5, 1, 99]}),
        "depo_stok": pd.DataFrame({"gun": [g1, g1, g1 - 1], "sku": [0, 1, 0], "adet": [2, 3, 99]}),
    }
    r = simulasyon.ozet(w, ham)
    assert r["ciro"] == 570.0 and r["indirim"] == 30.0 and r["adet"] == 4
    assert r["satilan_maliyet"] == 3 * 40 + 2 * 80 - 1 * 40 and r["brut"] == r["ciro"] - r["satilan_maliyet"] == 330.0
    assert r["alim"] == 800.0 and r["kacan_adet"] == 4
    assert r["son_stok_adet"] == 5 + 1 + 2 + 3 and r["son_stok_maliyet"] == 5 * 40 + 1 * 80 + 2 * 40 + 3 * 80
    assert r["kategori"]["Üst Giyim"] == {"ciro": 170.0, "brut": 170.0 - 80.0, "adet": 2}
    assert r["kategori"]["Dış Giyim"]["brut"] == 400.0 - 160.0 and r["kategori"]["Aksesuar"]["adet"] == 0


def test_anahtar_plana_baglidir():
    p = pd.DataFrame([("S", pd.Timestamp("2025-03-01"), pd.Timestamp("2025-03-07"), "M004", "Üst Giyim", "", 0.3)], columns=pl.SUTUNLAR)
    a = simulasyon.anahtar(p, ("kategori",), 0)
    assert a == simulasyon.anahtar(p.copy(), ("kategori",), 0)
    assert a != simulasyon.anahtar(p.assign(oran=0.2), ("kategori",), 0)
    assert a != simulasyon.anahtar(p, ("kategori",), 1) and a != simulasyon.anahtar(p, (), 0) and a != simulasyon.anahtar(None, ("kategori",), 0)


# --- küçük ölçekte motor (20 mağaza) ---

@pytest.fixture(scope="module")
def kucuk():
    from perakende_veri.v4.dunya import dunya_kur
    from perakende_veri.v4.magaza import Olcek
    return dunya_kur(Olcek.KUCUK)


def kosu(w):
    from perakende_veri.v4.motor import simule_et
    from perakende_veri.v4.politika import Politikalar
    return simule_et(w, Politikalar())


@pytest.fixture(scope="module")
def lumoda(kucuk):
    return kosu(kucuk)


@pytest.fixture(scope="module")
def kategorisiz(kucuk):
    w = simulasyon.takvimle(kucuk, None, frozenset({"kategori"}))
    return w, kosu(w)


SLOT = ("KAT2025_06", pd.Timestamp("2025-03-31"), pd.Timestamp("2025-04-11"))
PLAN_MAGAZA = ["M004", "M021", "M077"]


@pytest.fixture(scope="module")
def planli(kucuk):
    p = pd.DataFrame([(SLOT[0], SLOT[1], SLOT[2], m, "Üst Giyim", "", 0.3) for m in PLAN_MAGAZA], columns=pl.SUTUNLAR)
    w = simulasyon.takvimle(kucuk, p, frozenset({"kategori"}))
    return w, kosu(w)


@motor
def test_dokunulmamis_takvim_lumodayi_bit_bit_verir(kucuk, lumoda):
    ham = kosu(simulasyon.takvimle(kucuk))
    for ad in ("satis", "gizli_kayip", "stok", "depo_stok", "kalite"):
        pd.testing.assert_frame_equal(ham[ad].reset_index(drop=True), lumoda[ad].reset_index(drop=True))


@motor
def test_karar_doneminden_once_butun_kollar_ayni(kucuk, lumoda, kategorisiz, planli):
    from perakende_veri.v4.takvim import gun_indisi
    g0 = gun_indisi(sb.KARAR_BAS)
    once = lambda ham: ham["satis"][ham["satis"]["gun"] < g0].drop(columns="kampanya_id").reset_index(drop=True)
    pd.testing.assert_frame_equal(once(kategorisiz[1]), once(lumoda))
    pd.testing.assert_frame_equal(once(planli[1]), once(lumoda))
    # plan kampanyası başlayana kadar plan kolu kontrol koluyla aynıdır
    gb = gun_indisi(SLOT[1])
    erken = lambda ham: ham["satis"][ham["satis"]["gun"] < gb].reset_index(drop=True)
    pd.testing.assert_frame_equal(erken(planli[1]), erken(kategorisiz[1]))


@motor
def test_kategorisiz_kolda_kategori_kampanyasi_yok_black_friday_var(kucuk, lumoda, kategorisiz):
    from perakende_veri.v4.takvim import gun_indisi
    w, ham = kategorisiz
    karar = w.kampanya[w.kampanya["baslangic"] >= pd.Timestamp(sb.KARAR_BAS)]
    assert "kategori" not in set(karar["tip"]) and {"ikinci_urun", "black_friday"} <= set(karar["tip"])
    assert len(w.kampanya) == len(kucuk.kampanya) - 10
    g0 = gun_indisi(sb.KARAR_BAS)
    def tipler(dunya, h):
        s = h["satis"]; s = s[(s["gun"] >= g0) & (s["kampanya_id"] >= 0) & (s["adet"] > 0)]
        tip, bas = dunya.kampanya["tip"].to_numpy()[s["kampanya_id"].to_numpy()], dunya.kampanya["baslangic"].to_numpy()[s["kampanya_id"].to_numpy()]
        return set(tip[bas >= np.datetime64(sb.KARAR_BAS)])
    assert tipler(kucuk, lumoda) == {"kategori", "ikinci_urun", "black_friday"}
    assert tipler(w, ham) == {"ikinci_urun", "black_friday"}
    assert simulasyon.ozet(w, ham)["indirim"] < simulasyon.ozet(kucuk, lumoda)["indirim"]


@motor
def test_plan_hucrelerinde_kampanya_gunlerinde_indirim_var(kucuk, kategorisiz, planli):
    from perakende_veri.v4.takvim import gun_indisi
    w, ham = planli
    gb, gs = gun_indisi(SLOT[1]), gun_indisi(SLOT[2])
    hm, ho = np.asarray(w.hucre_magaza), np.asarray(w.hucre_option)
    mid, ust = w.magazalar["magaza_id"].astype(str).to_numpy(), w.optionlar["ust_kategori"].to_numpy()
    def parca(h):
        s = h["satis"]; s = s[(s["gun"] >= gb) & (s["gun"] <= gs) & (s["adet"] > 0)]
        c = s["hucre"].to_numpy()
        return s.assign(plan=np.isin(mid[hm[c]], PLAN_MAGAZA) & (ust[ho[c]] == "Üst Giyim"), pay=s["indirim_tutari"] / (s["tutar"] + s["indirim_tutari"]))
    p, k = parca(ham), parca(kategorisiz[1])
    assert p["plan"].sum() > 50
    assert (p.loc[p["plan"], "pay"] >= 0.3 - 1e-3).all()                     # plan hücresinde oran en az %30 (kuruş yuvarlamasıyla; markdown daha yüksekse o)
    assert (k.loc[k["plan"], "pay"] < 0.3 - 1e-3).mean() > 0.5               # kontrol kolunda aynı hücreler çoğunlukla indirimsiz
    assert p.loc[p["plan"], "adet"].sum() > 1.3 * k.loc[k["plan"], "adet"].sum()   # kampanya satışı artırır
    # ilk kampanya gününde plan dışı hücrelerin fiyatı kontrol koluyla aynı
    ilk = lambda t: t[(t["gun"] == gb) & ~t["plan"]].groupby("hucre")["pay"].mean()
    ortak = ilk(p).index.intersection(ilk(k).index)
    assert len(ortak) > 100 and np.allclose(ilk(p)[ortak], ilk(k)[ortak], atol=1e-3)


@motor
def test_plan_matrisi_kategori_ve_line_kapsami(kucuk):
    p = pd.DataFrame([("S", SLOT[1], SLOT[2], "M004", "Üst Giyim", "Basic,NOS", 0.3), ("S", SLOT[1], SLOT[2], "M021", "Dış Giyim", "", 0.2)], columns=pl.SUTUNLAR)
    (g0, g1, a), = simulasyon.plan_matrisleri(kucuk, p)
    op, mi = kucuk.optionlar, list(kucuk.magazalar["magaza_id"].astype(str))
    ust, line = op["ust_kategori"].to_numpy(), op["line"].to_numpy()
    assert (a[mi.index("M004")] > 0).tolist() == ((ust == "Üst Giyim") & np.isin(line, ["Basic", "NOS"])).tolist()
    assert (a[mi.index("M021")] == 0.2).tolist() == (ust == "Dış Giyim").tolist()
    assert a.sum(axis=1)[[i for i, m in enumerate(mi) if m not in ("M004", "M021")]].sum() == 0
    with pytest.raises(ValueError):
        simulasyon.plan_matrisleri(kucuk, p.assign(magaza_id="M999"))

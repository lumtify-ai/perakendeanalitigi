import inspect

import numpy as np
import pandas as pd
import pytest

from kampanya_plani import esik, plan, sabitler as sb, veri

S1 = plan.Slot("S1", pd.Timestamp("2024-06-10"), pd.Timestamp("2024-06-16"), 0.2, "", ("A",), 2)
MARJ = pd.Series({k: 0.4 for k in sb.KATEGORILER})


def eps_tablosu(con, deger=None, **ozel):
    """Bütün hücrelerde `deger` (varsayılan 1,5); `ozel` = {"A1|Üst Giyim": 3.0} gibi."""
    ad = plan.adaylar(con)["magaza_id"]
    t = pd.MultiIndex.from_product([ad, list(sb.KATEGORILER)], names=["magaza_id", "ust_kategori"]).to_frame(index=False)
    t["eps"] = 1.5 if deger is None else deger
    for anahtar, v in ozel.items():
        m, k = anahtar.split("|")
        t.loc[(t["magaza_id"] == m) & (t["ust_kategori"] == k), "eps"] = v
    return t


def test_adaylar_online_haric(duz):
    assert list(plan.adaylar(duz)["magaza_id"]) == ["A1", "A2", "B1", "B2", "C1", "OUT"]


def test_kagit_tek_kategori_ve_tam_magaza_sayisi(duz):
    e = eps_tablosu(duz, **{"B1|Dış Giyim": 3.0, "C1|Dış Giyim": 3.2, "A1|Dış Giyim": 2.9})
    p = plan.kagit(duz, [S1], e, MARJ)
    assert list(p.columns) == plan.SUTUNLAR
    assert p["ust_kategori"].unique().tolist() == ["Dış Giyim"]
    assert sorted(p["magaza_id"]) == ["B1", "C1"]            # en yüksek iki kâğıt farkı; bölge sınırı yok
    assert (p["oran"] == 0.2).all() and (p["line"] == "").all()


def test_ters_en_kucuk_toplami_secer(duz):
    e = eps_tablosu(duz, **{"B1|Dış Giyim": 3.0, "C1|Dış Giyim": 3.2})
    t = plan.kagit_tablosu(duz, S1, e, MARJ)
    p = plan.kagit(duz, [S1], e, MARJ, en_kotu=True)
    secilen = t.merge(p[["magaza_id", "ust_kategori"]])["fark"].sum()
    en_kucuk = min(t[t["ust_kategori"] == k].nsmallest(2, "fark")["fark"].sum() for k in sb.KATEGORILER)
    assert len(p) == 2 and secilen == pytest.approx(en_kucuk) and secilen < 0


def test_kagit_tablosu_elle(duz):
    t = plan.kagit_tablosu(duz, S1, eps_tablosu(duz, 2.0), MARJ).set_index(["magaza_id", "ust_kategori"])
    assert t.loc[("A1", "Dış Giyim"), "liste_ciro"] == 7 * 2000 * 200.0
    assert t.loc[("A1", "Aksesuar"), "liste_ciro"] == 0.0     # zincirde aksesuar yok
    beklenen = 7 * 2000 * 200.0 * (0.8 ** -2.0 * (1 - 0.2 - 0.4) - (1 - 0.4))
    assert t.loc[("A1", "Dış Giyim"), "fark"] == pytest.approx(beklenen)


def test_esik_yalniz_gecen_hucreler(duz):
    sinir = esik.kar_esigi(sb.ESIK_ORAN, 0.4) + sb.ESIK_PAYI
    e = eps_tablosu(duz, sinir - 0.01, **{"A1|Üst Giyim": sinir + 0.01, "B2|Dış Giyim": sinir + 1.0})
    p = plan.esik(duz, [S1], e, MARJ)
    assert sorted(zip(p["magaza_id"], p["ust_kategori"])) == [("A1", "Üst Giyim"), ("B2", "Dış Giyim")]
    assert (p["oran"] == sb.ESIK_ORAN).all() and (p["line"] == "").all()
    genis = plan.esik(duz, [S1], eps_tablosu(duz, sinir - 0.01), MARJ, pay=sb.ESIK_PAYI_GENIS)
    assert len(genis) == 6 * len(sb.KATEGORILER)      # pay daralınca bütün hücreler geçer
    bos = plan.esik(duz, [S1], eps_tablosu(duz, sinir - 0.01), MARJ)
    assert bos.empty and list(bos.columns) == plan.SUTUNLAR and plan.ozet(bos) == []


def test_kural_esneklik_istemez_ve_bolgeyi_korur(duz):
    assert "eps" not in inspect.signature(plan.kural).parameters
    p = plan.kural(duz, [S1])
    assert sorted(p["magaza_id"]) == ["A1", "A2", "OUT"]      # A bölgesinin online olmayan mağazaları
    assert p["ust_kategori"].unique().tolist() == ["Dış Giyim"]   # stoğu en çok haftalık olan


def test_planlar_deterministik(duz):
    e = eps_tablosu(duz, **{"B1|Dış Giyim": 3.0})
    assert plan.kagit(duz, [S1], e, MARJ).equals(plan.kagit(duz, [S1], e, MARJ))
    assert plan.kural(duz, [S1]).equals(plan.kural(duz, [S1]))


def test_kahin_kolu_esneklik_verilmeden_kurulmaz(duz):
    with pytest.raises(ValueError):
        plan.kur("kagit_kahin", duz)
    assert plan.kur("lumoda", duz) is None and plan.kur("kategorisiz", duz) is None


@pytest.mark.veri
def test_yayimlanan_veride_slotlar_ve_planlar():
    con = veri.baglan()
    sl = plan.slotlar(con)
    assert len(sl) == 10 and all(s.magaza_sayisi > 0 for s in sl)
    for kol in ("kural", "kagit", "esik", "esik_genis"):
        p = plan.kur(kol, con)
        assert p.equals(plan.kur(kol, con)), kol
        assert not p.duplicated(["slot", "magaza_id", "ust_kategori"]).any()
    kg = plan.kur("kagit", con)
    for s in sl:
        q = kg[kg["slot"] == s.kimlik]
        assert q["magaza_id"].nunique() == s.magaza_sayisi and q["ust_kategori"].nunique() == 1 and (q["oran"] == s.oran).all()

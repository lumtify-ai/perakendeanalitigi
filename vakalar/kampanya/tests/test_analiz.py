import numpy as np
import pandas as pd
import pytest

from kampanya_plani import analiz, esneklik, hakem


def test_hukum():
    assert [analiz.hukum(n) for n in (5, 4, 3, 2, 1, 0)] == ["geçiyor", "geçiyor", "ayırt edilemiyor", "ayırt edilemiyor", "geçemiyor", "geçemiyor"]


def test_farklar_elle():
    kontrol = [100.0, 110.0, 90.0, 105.0, 95.0]
    a = [103.0, 108.0, 95.0, 106.0, 99.0]          # farklar +3, −2, +5, +1, +4 → ortanca +3, dört akışta geçer
    b = [90.0, 111.0, 80.0, 100.0, 85.0]           # farklar −10, +1, −10, −5, −10 → ortanca −10, bir akışta geçer
    k = pd.DataFrame([{"kol": kol, "yol": y, "brut": v, "ciro": 2 * v} for kol, d in (("kategorisiz", kontrol), ("a", a), ("b", b)) for y, v in enumerate(d)])
    f = analiz.farklar(k, olculer=("brut", "ciro")).set_index(["kol", "olcu"])
    assert set(f.index.get_level_values("kol")) == {"a", "b"}
    assert f.loc[("a", "brut")].tolist() == [3.0, -2.0, 5.0, 4]
    assert f.loc[("b", "brut")].tolist() == [-10.0, -10.0, 1.0, 1]
    assert f.loc[("a", "ciro"), "ortanca"] == 6.0
    assert analiz.hukum(f.loc[("a", "brut"), "gecen_akis"]) == "geçiyor" and analiz.hukum(f.loc[("b", "brut"), "gecen_akis"]) == "geçemiyor"
    # eşleme akışa göredir: satır sırası karışsa da sonuç aynı
    pd.testing.assert_frame_equal(analiz.farklar(k.sample(frac=1.0, random_state=3).sort_values("kol", kind="stable"), olculer=("brut", "ciro")).set_index(["kol", "olcu"]).loc[f.index], f)
    # başka kontrol
    assert analiz.farklar(k, kontrol="a", olculer=("brut",)).set_index("kol").loc["kategorisiz", "ortanca"] == -3.0


def test_hakem_elle():
    olcum = esneklik.Olcum(havuz=1.5, kategori=pd.Series({"Üst Giyim": 2.0}), carpan=pd.Series({"A": 1.1, "B": 0.9}), ham_carpan=pd.Series({"A": 1.3, "B": 0.7}),
                           kampanya_sayisi=pd.Series({"A": 2.0, "B": 4.0}))
    gercek = pd.DataFrame([(m, k, e) for m, (u, d) in {"A": (2.4, 1.2), "B": (1.6, 0.8), "C": (2.0, 1.0)}.items() for k, e in (("Üst Giyim", u), ("Dış Giyim", d))],
                          columns=["magaza_id", "ust_kategori", "eps"])
    h = hakem.karsilastir(olcum, gercek, pd.Series({"A": "dusuk", "B": "yuksek", "C": "orta"}))
    assert h["magaza"] == {"aday": 3, "olculen": 2, "kampanya_en_az": 2, "kampanya_ortanca": 3.0, "kampanya_en_cok": 4}
    assert h["havuz"]["gercek"] == pytest.approx(2.0) and h["havuz"]["hata"] == pytest.approx(-0.25)
    assert h["kategori"]["Üst Giyim"]["hata"] == pytest.approx(0.0) and h["olculmeyen_kategori"]["Dış Giyim"]["hata"] == pytest.approx(0.5)
    # gerçek çarpanlar A 1,2 ve B 0,8: ham 1,3 / 0,7 → hata (0,0833 + 0,125) / 2; çekilmiş 1,1 / 0,9 → aynı büyüklük
    assert h["carpan"]["ham"]["hata"] == pytest.approx((0.1 / 1.2 + 0.1 / 0.8) / 2) and h["carpan"]["ham"]["sira"] == pytest.approx(1.0)
    assert h["gelir"]["dusuk"] == {"magaza": 1, "ham": pytest.approx(1.3), "cekilmis": pytest.approx(1.1), "gercek": pytest.approx(1.2)}
    assert h["hucre"]["sayi"] == 6
    # hücre ölçümü: A Üst 2,2 (gerçek 2,4), B Üst 1,8 (1,6), C Üst 2,0 (2,0); Dış Giyim havuz 1,5 × çarpan
    beklenen = np.mean([abs(2.2 / 2.4 - 1), abs(1.8 / 1.6 - 1), 0.0, abs(1.65 / 1.2 - 1), abs(1.35 / 0.8 - 1), abs(1.5 / 1.0 - 1)])
    assert h["hucre"]["magaza"]["hata"] == pytest.approx(beklenen)
    assert hakem.sira([1, 2, 3, 4], [10, 30, 20, 40]) == pytest.approx(0.8)


def test_yuvarla():
    assert analiz.yuvarla({"a": [1.23456789, np.float64(2.0), np.int64(3), float("nan")], "b": "x"}) == {"a": [1.2346, 2.0, 3, None], "b": "x"}


def test_kagit_beklentisi_plan_tablosuyla_tutarli(duz):
    """Analizin kâğıt hesabı, planı kuran tablonun seçilen satırlarıyla aynı sayıyı verir; eşik sütunu kâr eşiğidir."""
    from kampanya_plani import esik, plan, sabitler as sb
    from test_plan import MARJ, S1, eps_tablosu
    e = eps_tablosu(duz, **{"B1|Dış Giyim": 3.0, "C1|Dış Giyim": 3.2, "A1|Dış Giyim": 2.9})
    p = plan.kagit(duz, [S1], e, MARJ)
    b = analiz.kagit_beklentisi(duz, p, e, MARJ)
    t = plan.kagit_tablosu(duz, S1, e, MARJ).merge(p[["magaza_id", "ust_kategori"]])
    assert len(b) == len(p) == 2
    assert b["fark"].sum() == pytest.approx(t["fark"].sum()) and b["fark"].sum() > 0
    assert np.allclose(b["esik"], esik.kar_esigi(S1.oran, 0.4))
    o = analiz.plan_ozeti(duz, p, e, eps_tablosu(duz, 1.0), MARJ)
    assert o["satir"] == 2 and o["magaza"] == 2 and o["hucre"] == 2 and o["kategoriler"] == ["Dış Giyim"] and o["oranlar"] == [0.2]
    assert o["kagit_kendi"] == pytest.approx(t["fark"].sum()) and o["kagit_gercek"] < 0      # esneklik 1 iken indirim brüt kârı düşürür
    assert o["esik_ustu_kendi"] == 1.0 and o["esik_ustu_gercek"] == 0.0

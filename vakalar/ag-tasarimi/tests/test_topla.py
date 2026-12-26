"""Toplama: yıllık dilimler, dağılım, net, karşılaştırma."""

import numpy as np
import pandas as pd
import pytest

from ag_opt import olcu, tasima, topla
from ag_opt import sabitler as s
from oyuncak import GUNLER


def test_yillar():
    assert topla.yillar(s.MANSET) == [("2024-01-01", "2024-12-29"), ("2024-12-30", "2025-12-28")]
    assert topla.yillar(s.KAL) == [s.KAL]


def test_dagilim():
    d = topla.dagilim({0: 1.0, 1: -2.0, 2: 5.0, 3: 0.0})
    assert (d["medyan"], d["en_az"], d["en_cok"], d["arti"], d["eksi"]) == (0.5, -2.0, 5.0, 2, 1)


def test_yil_maliyeti(oyuncak):
    """Tek dilimde dilimin maliyeti ölçümün yıllığıdır; 52 haftalık iki dilimin ortalaması da öyle olur."""
    o = olcu.olc(olcu.Kol("x", ("GEBZE", "ANKARA"), tasima.yuke_gore(oyuncak.tablolar)), oyuncak, 0, GUNLER)
    t = topla.maliyet_tablosu({0: o}, ("2023-01-02", "2023-01-15"))
    assert t["yillar"] == [{0: pytest.approx(o.ozet["yillik_tl"])}] and t["medyan"]["yillik_tl"] == o.ozet["yillik_tl"]
    haftalar = [topla._dilim_tl(o, d) for d in (("2023-01-02", "2023-01-08"), ("2023-01-09", "2023-01-15"))]
    assert np.mean(haftalar) == pytest.approx(o.ozet["yillik_tl"])


def _olcum(tl, gun, sabit=0.0, haftalik=pd.DataFrame()):
    z = {"yillik_tl": tl, "yillik_son_ayak_tl": tl - sabit, "yillik_ana_hat_tl": 0.0, "yillik_el_degistirme_tl": 0.0,
         "yillik_sabit_tl": sabit, "yillik_acilis_tl": 0.0, "repl_gun": gun}
    return olcu.Olcum("x", 0, z, pd.DataFrame(), pd.DataFrame(), haftalik)


def _satis(fark, oran=1.0, yillar=()):
    return {"brut_kar_farki": topla.dagilim(fark), "yil_brut_kar_farki": [topla.dagilim(x) for x in yillar], "sevk_orani": dict.fromkeys(fark, oran)}


def test_karsilastir_elle():
    """Tesis 8 pahalı, 2 brüt kâr getiriyor, 0,25 gün kazandırıyor. Net 6: bedeli 10 olan tesis 4'e inse eşitlenirdi."""
    olcum = {"A2": {y: _olcum(100.0 + y, 2.0) for y in range(3)}, "A4_hiz": {y: _olcum(108.0 + y, 1.75, sabit=10.0) for y in range(3)}}
    satislar = {"A2": _satis({0: 0.0, 1: 0.0, 2: 0.0}), "A4_hiz": _satis({0: 1.0, 1: 2.0, 2: 3.0})}
    net = {ad: topla.netler(olcum[ad], satislar[ad]) for ad in olcum}
    x = topla.karsilastir("A4_hiz", "A2", olcum, net, satislar, {"A2": [2.0], "A4_hiz": [1.75]}, s.KAL)
    assert x["maliyet_farki"]["medyan"] == 8 and x["net_farki"]["yollar"] == {0: 7.0, 1: 6.0, 2: 5.0}
    assert x["berabere"] is False and x["satis_yolu"] == 3 and x["yillar"] == [] and x["gun_fiyati"] == {"gun": 0.25, "fiyat": 32.0, "getiri": 8.0} and x["tesis_en_cok"] == 4
    c = topla.ciftler(("A2", "A4_hiz"), net, 101.0)
    assert c == {"A2|A4_hiz": {"net_farki": -6.0, "berabere": False, "nedenler": []}}


def test_tek_yol_satisli_kol():
    """Satışı yalnız yol 0'da koşan kolun maliyeti bütün yollarda, neti yol 0'da; sevk %1'i aşarsa maliyet ölçeklenir."""
    o = {y: _olcum(110.0, 2.0, sabit=10.0) for y in range(3)}
    n = topla.netler(o, _satis({0: 5.0}, oran=1.05))
    assert n["olcekli"] and n["maliyet"] == {y: pytest.approx(115.0) for y in range(3)} and n["net"] == {0: pytest.approx(110.0)}


def test_tek_yoldan_hukum_verilmez():
    """Satışı bütün yollarda koşmayan kolda fark ne kadar büyük olursa olsun hüküm yoktur; yol sayısı yazılır."""
    olcum = {"A0": {y: _olcum(100.0, 2.0) for y in range(3)}, "A2": {y: _olcum(100.0, 2.0) for y in range(3)},
             "A3x_maliyet": {y: _olcum(50.0, 2.2) for y in range(3)}}
    satislar = {"A0": _satis(dict.fromkeys(range(3), 0.0)), "A3x_maliyet": _satis({0: -1.0})}
    net = {ad: topla.netler(olcum[ad], x) for ad, x in satislar.items()}
    x = topla.karsilastir("A3x_maliyet", "A0", olcum, net, satislar, {"A0": [2.0], "A3x_maliyet": [2.2]}, s.KAL)
    assert (x["berabere"], x["nedenler"], x["satis_yolu"]) == (None, [topla.TEK_YOL], 1)
    assert x["net_farki"]["medyan"] == -49 and len(x["maliyet_farki"]["yollar"]) == 3
    assert topla.ciftler(("A0", "A3x_maliyet"), net, 100.0)["A0|A3x_maliyet"]["berabere"] is None
    satislar["A3x_maliyet"] = _satis({0: -1.0, 1: -1.0})
    net["A3x_maliyet"] = topla.netler(olcum["A3x_maliyet"], satislar["A3x_maliyet"])
    assert topla.hukum(net["A3x_maliyet"], net["A0"], 100.0) == (None, ["satış 2 yolda koştu"])


def test_yil_yil_gun_fiyati():
    """2024 ve 2025 ayrı: aynı para, farklı kazanılan gün. Haftalık 1.000 ve 3.000 TL'lik ek maliyet, 52 hafta 364 gün."""
    hafta = pd.date_range(s.MANSET[0], periods=104, freq="7D")
    def h(ilk, ikinci):
        return pd.DataFrame({"hafta": hafta.strftime("%Y-%m-%d"), "son_ayak_tl": np.repeat([ilk, ikinci], 52), "ana_hat_tl": 0.0, "el_degistirme_tl": 0.0})
    olcum = {"A2": {y: _olcum(0.0, 2.0, haftalik=h(0.0, 0.0)) for y in range(3)}, "A4_hiz": {y: _olcum(100.0, 1.7, haftalik=h(1000.0, 3000.0)) for y in range(3)}}
    sifir = dict.fromkeys(range(3), 0.0)
    satislar = {"A2": _satis(sifir, yillar=[sifir, sifir]), "A4_hiz": _satis({0: 1.0, 1: 2.0, 2: 3.0}, yillar=[{0: 4.0, 1: 5.0, 2: 9.0}, {0: 1.0, 1: 1.0, 2: 1.0}])}
    net = {ad: topla.netler(olcum[ad], satislar[ad]) for ad in olcum}
    x = topla.karsilastir("A4_hiz", "A2", olcum, net, satislar, {"A2": [2.0, 2.0], "A4_hiz": [1.75, 1.5]}, s.MANSET)
    a, b = x["yillar"]
    assert a["dilim"] == ("2024-01-01", "2024-12-29") and (a["kazanilan_gun"], b["kazanilan_gun"]) == (0.25, 0.5)
    assert a["gun_fiyati"] == {"gun": 0.25, "fiyat": pytest.approx(1000 * 52 * 365 / 364 * 4), "getiri": 20.0}
    assert b["gun_fiyati"] == {"gun": 0.5, "fiyat": pytest.approx(3000 * 52 * 365 / 364 * 2), "getiri": 2.0}
    g = topla.gun_degeri(satislar["A4_hiz"], 1.0, [0.5, 0.0])
    assert (g["getiri"], g["satis_yolu"], [y["getiri"] for y in g["yillar"]]) == (2.0, 3, [10.0, None])


def test_yil_gunleri(oyuncak, monkeypatch):
    """Dilimlerin hedef günü motorun günüdür; adetle ağırlıklı ortalamaları pencerenin `repl_gun`'ü."""
    pencere = ("2023-01-02", "2023-01-15")
    haftalar = [("2023-01-02", "2023-01-08"), ("2023-01-09", "2023-01-15")]
    monkeypatch.setattr(topla, "yillar", lambda p: haftalar)
    t = oyuncak.tablolar["teslimat"]
    t = t[t.tarih.between(*pencere)]
    kol = olcu.Kol("x", ("GEBZE", "ANKARA"), tasima.lumoda)
    o = olcu.olc(kol, oyuncak, 0, pd.date_range(*pencere))
    g = topla.yil_gunleri(o, t, pencere)
    assert g == [pytest.approx(olcu.olc(kol, oyuncak, 0, pd.date_range(*h)).ozet["repl_gun"]) for h in haftalar]
    o.magaza["hedef_gun"] += 1
    with pytest.raises(RuntimeError, match="hedef günü"):
        topla.yil_gunleri(o, t, pencere)


def test_basabas_on_yolun_medyanindan():
    """Başabaş, yazılan kazancı (medyan) sıfırlar; yol 0'ın kazancı ve kamyonu başkadır."""
    def o(tl, kamyon):
        return olcu.Olcum("x", 0, {"yillik_tl": tl, "donem_kamyon_tl": kamyon, "gun_sayisi": 365}, *(pd.DataFrame() for _ in range(3)))
    olcum = {"A0": {0: o(100.0, 90.0), 1: o(110.0, 95.0), 2: o(120.0, 100.0)}, "A2": {0: o(95.0, 50.0), 1: o(90.0, 45.0), 2: o(90.0, 40.0)}}
    k = dict(sefer_hafta=1.0, arac_gun_hafta=1.0, kiralik_sefer_hafta=1.0)
    p = topla.parsiyel_kazanci(olcum, {"brut_kar_farki": topla.dagilim({0: -1.0, 1: -4.0, 2: -5.0})},
                               {"yeni_parsiyel": {"yeni": {"a2_tl": 40.0}}, "kamyon": {"A0": k, "A2": k}})
    assert (p["kazanc"]["medyan"], p["gecikince_kazanc"]["medyan"], p["kamyon_once_tl"], p["kamyon_sonra_tl"]) == (20, 16, 95, 45)
    assert p["basabas"] == {"tarife_carpani": 1.5, "bosalan_pay": 0.4, "kamyon_pay": pytest.approx(65 / 95)}
    assert p["gecikince_basabas"]["tarife_carpani"] == pytest.approx(1.4)


def test_demo_kollari():
    k = topla.demo_kollari()
    assert len(k) == 18 == len({ad for *_, ad in k}) and ("Gebze", "lumoda", None, "A0") in k and ("Adana", "yuk", "maliyet", "A6_maliyet") in k

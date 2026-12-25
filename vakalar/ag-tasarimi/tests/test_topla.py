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


def _olcum(tl, gun, sabit=0.0):
    z = {"yillik_tl": tl, "yillik_son_ayak_tl": tl - sabit, "yillik_ana_hat_tl": 0.0, "yillik_el_degistirme_tl": 0.0,
         "yillik_sabit_tl": sabit, "yillik_acilis_tl": 0.0, "repl_gun": gun}
    return olcu.Olcum("x", 0, z, *(pd.DataFrame() for _ in range(3)))


def _satis(fark, oran=1.0):
    return {"brut_kar_farki": topla.dagilim(fark), "sevk_orani": dict.fromkeys(fark, oran)}


def test_karsilastir_elle():
    """Tesis 8 pahalı, 2 brüt kâr getiriyor, 0,25 gün kazandırıyor. Net 6: bedeli 10 olan tesis 4'e inse eşitlenirdi."""
    olcum = {"A2": {y: _olcum(100.0 + y, 2.0) for y in range(3)}, "A4_hiz": {y: _olcum(108.0 + y, 1.75, sabit=10.0) for y in range(3)}}
    satislar = {"A2": _satis({0: 0.0, 1: 0.0, 2: 0.0}), "A4_hiz": _satis({0: 1.0, 1: 2.0, 2: 3.0})}
    net = {ad: topla.netler(olcum[ad], satislar[ad]) for ad in olcum}
    x = topla.karsilastir("A4_hiz", "A2", olcum, net, satislar)
    assert x["maliyet_farki"]["medyan"] == 8 and x["net_farki"]["yollar"] == {0: 7.0, 1: 6.0, 2: 5.0}
    assert not x["berabere"] and x["gun_fiyati"] == {"gun": 0.25, "fiyat": 32.0, "getiri": 8.0} and x["tesis_en_cok"] == 4
    c = topla.ciftler(("A2", "A4_hiz"), net, 101.0)
    assert c == {"A2|A4_hiz": {"net_farki": -6.0, "berabere": False, "nedenler": []}}


def test_tek_yol_satisli_kol():
    """Satışı yalnız yol 0'da koşan kolun maliyeti bütün yollarda, neti yol 0'da; sevk %1'i aşarsa maliyet ölçeklenir."""
    o = {y: _olcum(110.0, 2.0, sabit=10.0) for y in range(3)}
    n = topla.netler(o, _satis({0: 5.0}, oran=1.05))
    assert n["olcekli"] and n["maliyet"] == {y: pytest.approx(115.0) for y in range(3)} and n["net"] == {0: pytest.approx(110.0)}


def test_demo_kollari():
    k = topla.demo_kollari()
    assert len(k) == 18 == len({ad for *_, ad in k}) and ("Gebze", "lumoda", None, "A0") in k and ("Adana", "yuk", "maliyet", "A6_maliyet") in k

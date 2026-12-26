"""Aynı mal koşucusu: sıra, sürdürme, tazelik, net. Oyuncak veri, uydurma koşu, süreç havuzsuz."""

import numpy as np
import pandas as pd
import pytest

from ag_opt import altyapi, ayni_mal_kosucu as ak, kosucu, topla
from ag_opt.ayni_mal import GRUPLAR
from test_kosucu import KISA, YOLLAR, _degistir, _kalibre, kalibreli, kur  # noqa: F401  (fikstürler)


def uydurma_is(v, son_gun, yol, dilimler, hedef, a0=None, esit=False, kayitli=None):
    """Her mağaza-gün 100 TL kaybettirir (devamlı 75, sezonluk 25); motorun kuralıyla devamlıda 1.000 TL daha oynar."""
    if a0 is not None:
        altyapi.oku_json(a0)
    gec = sum(g for _, g in v.gun) + 2 * sum(g for _, g in v.gecikme)
    tarih = pd.date_range("2023-01-01", son_gun).strftime("%Y-%m-%d")
    n, motor = len(tarih), 1000.0 * (yol - 1) * (a0 is None and v.gun[0][1] == 1 and len({g for _, g in v.gun}) == 1)
    altyapi.yaz_json({"imza": v.kimlik, "yol": yol, "gunluk": {
        "tarih": np.repeat(tarih, 2).tolist(), "grup": list(GRUPLAR) * n, "tutar": [9000.0 - 75 * gec + motor, 1000.0 - 25 * gec] * n,
        "adet": [90, 10] * n, "maliyet": [3000.0, 300.0] * n, "kayip_adet": [gec, 0] * n, "sevk_adet": [500, 100] * n},
        "devamli_option": {"option_id": ["X", "Y"], "brut_kar_0": [motor * 7, -75.0 * gec * 7]},
        "siparis": [{"adetler": [2, 3]}]}, hedef)


@pytest.fixture
def hazir(kalibreli, kur, tmp_path):  # noqa: F811
    """`manset`'i bitmiş, `kosu.json`'u olan koşucu; `kosu.json`'da yalnız okunan alanlar."""
    k = kur()
    kosucu.blok_manset(k)
    secilen = k.kalibrasyon()["secilen"]
    liste = kosucu._manset_isleri(secilen)
    o = kosucu._grupla(liste, k.oku_olcum("manset", [i for *_, i in liste]))
    k.yaz("kosu", {"kollar": {ad: {"maliyet": {"ozet": {y: z.ozet for y, z in x.items()}}} for ad, x in o.items()}})
    return k, ak.Kapsam("manset", KISA["manset"], YOLLAR, tmp_path), o


def test_sira_ve_girdiler(hazir):
    """Her yolda A0 önce, siparişini okuyanlar sonra; motorun "hepsi 1 gün"ü en sonda. Denetimler doğru koşulara bağlı."""
    k, kapsam, _ = hazir
    liste = ak.isleri(k, kapsam)
    sira = list(liste)
    assert len(liste) == 3 * 8 + 1 and sira[:3] == [("A0", 0), ("A0_kendi", 0), ("A4_hiz", 0)]
    assert sira[-3:] == [("bir_gun_motor", y) for y in YOLLAR]
    for (ad, yol), x in liste.items():
        motor = ad in ("A0", "bir_gun_motor")
        assert ("a0" not in x) == motor == (x.get("kayitli") is not None) and x.get("esit", False) == (ad == "A0_kendi"), ad
        if not motor:
            assert x["a0"] == liste["A0", yol]["hedef"] and sira.index(("A0", yol)) < sira.index((ad, yol))
    assert len({x["hedef"] for x in liste.values()}) == len(liste)
    assert len(ak.TAM.yollar) * 8 + 1 == 81 and ak.DENEME.pencere[1] < "2024" and ak.DENEME.dizin != ak.TAM.dizin


def test_uctan_uca(hazir):
    """Fark ve net elle: her kazanılan mağaza-gün yılda 36.500 TL. Taşıma maliyeti `kosu.json`'unki, beraberlik manşetin kuralı."""
    k, kapsam, o = hazir
    once = (k.dizin / "kosu.json").read_bytes()
    satirlar = []
    ak.kos(k, kapsam, satirlar.append, uydurma_is, 0)
    d = altyapi.oku_json(k.dizin / "ayni_mal.json")
    assert "25 koşu geçerli, 25 eksik" in satirlar[0] and (k.dizin / "kosu.json").read_bytes() == once
    v = ak.vektorler(k)
    gun = {ad: sum(g for _, g in x.gun) for ad, x in v.items()}
    kazanc = (gun["A0"] - gun["A4_hiz"]) * 36_500
    assert kazanc > 0
    for ad in ("A4_hiz", "A5_hiz"):
        t = d["satis"][ad]
        assert t["toplam"]["brut_kar_farki"]["yollar"] == {str(y): pytest.approx(kazanc) for y in YOLLAR}
        assert t["devamli"]["brut_kar_farki"]["medyan"] == pytest.approx(kazanc * 0.75) and t["sezonluk"]["brut_kar_farki"]["medyan"] == pytest.approx(kazanc * 0.25)
        assert (t["toplam"]["brut_kar_farki"]["arti"], t["toplam"]["kayip_adet_farki"]["eksi"], t["toplam"]["sevk_adet_farki"]["medyan"]) == (3, 3, 0)
        x = d["karsilastirma"][ad]
        for y in YOLLAR:
            assert x["net_farki"]["yollar"][str(y)] == pytest.approx(o[ad][y].ozet["yillik_tl"] - o["A2"][y].ozet["yillik_tl"] - kazanc)
        assert x["karsi"] == "A2" and x["satis_yolu"] == 3
    net = {ad: topla.netler(o[ad], {"brut_kar_farki": {"yollar": f}, "sevk_orani": dict.fromkeys(YOLLAR, 1.0)})
           for ad, f in (("A2", dict.fromkeys(YOLLAR, 0.0)), ("A4_hiz", dict.fromkeys(YOLLAR, kazanc)))}
    taban = float(np.median([z.ozet["yillik_tl"] for z in o["A2"].values()]))
    assert d["karsilastirma"]["A4_hiz"]["berabere"] == topla.hukum(net["A4_hiz"], net["A2"], taban)[0]
    # motorun kuralı: yol 0'da −1.000, yol 2'de +1.000 TL/gün, yalnız devamlıda ve X option'ında
    fark = {y: d["satis"]["bir_gun_motor"]["devamli"]["brut_kar_farki"]["yollar"][y] - d["satis"]["bir_gun"]["devamli"]["brut_kar_farki"]["yollar"][y] for y in "012"}
    assert fark == {"0": pytest.approx(-365_000), "1": pytest.approx(0), "2": pytest.approx(365_000)}
    assert d["devamli_option_farki"]["bir_gun_motor"]["X"] == {"0": [-7000], "1": [0], "2": [7000]}
    assert d["devamli_option_farki"]["bir_gun"]["X"] == {"0": [0], "1": [0], "2": [0]}
    assert d["denetim"]["kendi_siparisiyle_ayni"] == [0] and len(d["denetim"]["satis_kaydiyla_ayni"]) == 6
    assert d["surekli_siparis"]["1"] == {"siparis": 1, "adet": 5}


def test_surer_ve_tazelik(hazir, kur, monkeypatch):  # noqa: F811
    k, kapsam, _ = hazir
    kosulan = []

    def olen(**x):
        if len(kosulan) == 4:
            raise KeyboardInterrupt
        kosulan.append(x["hedef"].name)
        uydurma_is(**x)

    with pytest.raises(KeyboardInterrupt):
        ak.kos(k, kapsam, lambda m: None, olen, 0)
    assert not (k.dizin / "ayni_mal.json").exists()
    satirlar = []
    ak.kos(k, kapsam, satirlar.append, uydurma_is, 0)
    assert "21 eksik" in satirlar[0]
    # koşucunun toplama kodu değişince koşular durur, `ayni_mal` değişince yeniden koşulur; ikisi de manşetin anahtarında yoktur
    asil, koşu = kosucu.anahtarlar("x"), ak.anahtar(k)
    with monkeypatch.context() as m:
        _degistir(m, "ag_opt.ayni_mal_kosucu")
        assert ak.anahtar(k) == koşu and ak.sonuc_anahtari(k) != altyapi.oku_json(k.dizin / "ayni_mal.json")["anahtar"]
        assert kosucu.anahtarlar("x") == asil
    with monkeypatch.context() as m:
        _degistir(m, "ag_opt.ayni_mal")
        assert ak.anahtar(k) != koşu and kosucu.anahtarlar("x") == asil
    with pytest.raises(ValueError, match="olc.*yeniden"):
        ak.kos(kur(veri_kimligi="başka"), kapsam, lambda m: None, uydurma_is, 0)
    with pytest.raises(ValueError, match="sırayla"):
        ak.olc(k, kapsam, lambda m: None, uydurma_is, 2)


def test_eksik_kayit_kosmadan_durur(hazir):
    """Karşılaştırılacak satış kaydı ya da maliyeti olmayan koşu hiç başlamaz."""
    k, kapsam, _ = hazir
    k._satis_yolu("manset", ak.vektorler(k)["bir_gun"], 2).unlink()
    with pytest.raises(FileNotFoundError):
        ak.kos(k, kapsam, lambda m: None, uydurma_is, 0)
    assert not (k.dizin / "ayni_mal").exists()

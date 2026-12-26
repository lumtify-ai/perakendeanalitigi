"""Hikâyenin sahnesi: şehri kural seçer, sayıları koşudan gelir."""

import dataclasses
import json

import pandas as pd
import pytest

from ag_opt import altyapi, ayrinti, hikaye, kollar, kosucu, olcu, tasima
from oyuncak import _YUK, GUNLER, teslimat_tablosu
from perakende_veri.lojistik.olc import ag_olc


def _sehir(ad, tl, palet=4):
    return {"sehir": ad, "magaza": 1, "km": 450.0, "palet": 200.0, "a0_tl": tl, "a2_tl": tl / 2, "hep_kamyon_tl": tl, "sefer": 50.0,
            "a2_parsiyel_palet_pay": 0.9, "palet_doluluk": 0.3,
            "ortanca_sefer": {"tarih": "2024-05-06", "durak": 1, "palet": palet, "km": 900.0, "arac_tipi": "kamyon", "kiralik": False,
                              "sure_dk": 1000, "kamyon_tl": 20_000.0, "parsiyel_tl": 8_800.0}}


def _sahne(sehirler, **gecen):
    """Sahne; adı verilmeyen şehrin seferlerinin %90'ı geçmiştir."""
    depo = {"tesis": ["ANKARA"], "gun": [1], "gun_a0": [2], "palet": 200.0, "son_ayak_tl": 300.0, "ana_hat_tl": 160.0, "el_degistirme_tl": 80.0}
    adlar = [x["sehir"] for x in sehirler]
    return hikaye.sahne(sehirler, {"gecen_sefer_pay": dict.fromkeys(adlar, 0.9) | gecen, "ankara_depo": dict.fromkeys(adlar, depo)})


def test_sahne_kurali():
    """Seferlerinin çoğu parsiyele geçen şehirlerden, yıllık kamyon bedeli onların medyanına en yakın olanı."""
    s = [_sehir("Uşak", 100.0), _sehir("Bolu", 210.0), _sehir("Muş", 900.0), _sehir("Yakın", 200.0), _sehir("Rize", 190.0)]
    x = _sahne(s, Yakın=0.5, Rize=0.51)
    # adaylar 100, 190, 210, 900: medyan 200; Bolu ile Rize eşit uzaklıkta, alfabede önce gelen Bolu. Tam yarısı geçen Yakın aday değildir
    assert (x["sehir"], x["medyan_tl"], x["aday"]) == ("Bolu", 200.0, ["Bolu", "Muş", "Rize", "Uşak"])
    assert (x["palet"], x["km"], x["doluluk"], x["kamyon_tl"], x["parsiyel_tl"]) == (4, 900.0, pytest.approx(4 / 18), 20_000.0, 8_800.0)
    assert (x["a0_tl"], x["a2_tl"], x["a5_tl"], x["gun_a0"], x["gun_a5"], x["tesis"]) == (210.0, 105.0, 540.0, [2], [1], ["ANKARA"])


def test_esitlikte_turkce_alfabe():
    x = _sahne([_sehir("Iğdır", 100.0), _sehir("İzmir", 100.0), _sehir("Çorum", 100.0), _sehir("Denizli", 100.0)])
    assert x["sehir"] == "Çorum" and x["aday"] == ["Çorum", "Denizli", "Iğdır", "İzmir"]


def test_aday_yoksa_sahne_yok():
    """Hiçbir şehir kurala uymuyorsa kural değiştirilmez."""
    assert _sahne([_sehir("Bolu", 100.0)], Bolu=0.2) is None


# --- Ölçü -----------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def d(oyuncak):
    return hikaye.olc(oyuncak, GUNLER)


def test_gecen_sefer(d, oyuncak):
    """Uzak şehir baştan parsiyeldi, geçmiş sayılmaz. Kayseri'nin üç günü, günde tek mağazası ve tek seferi vardır."""
    with tasima.uygula(tasima.yuke_gore(oyuncak.tablolar)):
        p = ag_olc(["GEBZE"], oyuncak, 0, None, GUNLER).rota.parsiyel.hedef
    pay, kayseri = d["gecen_sefer_pay"], int((p == "M006").sum())
    assert pay["Erzurum"] == pay["Adana"] == 0 and 0 < pay["Kayseri"] == kayseri / 3
    assert d["yeni_teslimat"]["M006"] == kayseri and not {"M007", "M008"} & set(d["yeni_teslimat"])
    with tasima.uygula(tasima.yuke_gore(oyuncak.tablolar)):
        g = olcu.gecler(ag_olc(["GEBZE"], oyuncak, 0, None, GUNLER).rota, oyuncak)
    assert sum(d["yeni_teslimat"].values()) == g["gec_rota"] - g["gec"]  # parsiyel geç sayılmaz, kesişmezler


def test_ankara_deposunun_sehirleri(d, oyuncak):
    """Şehirlerin payları A5'in son ayağı, ana hattı ve elden geçirmesidir; gün hedef gündür."""
    o = olcu.olc(olcu.Kol("A5_hiz", ("GEBZE", "ANKARA"), tasima.yuke_gore(oyuncak.tablolar)), oyuncak, 0, GUNLER)
    x = pd.DataFrame(d["ankara_depo"].values(), index=list(d["ankara_depo"]))
    for ad in ("son_ayak_tl", "ana_hat_tl", "el_degistirme_tl"):
        assert x[ad].sum() == pytest.approx(o.ozet[f"yillik_{ad}"]), ad
    a, i = d["ankara_depo"]["Ankara"], d["ankara_depo"]["İstanbul"]
    assert (a["tesis"], a["gun"], a["gun_a0"]) == (["ANKARA"], [1], [2])
    assert i["tesis"] == ["GEBZE"] and i["ana_hat_tl"] == i["el_degistirme_tl"] == 0


def az_arac(tablolar):
    """Her tipten tek öz araç."""
    return tablolar["filo"].drop_duplicates("arac_tipi")


CARSAMBA = {pd.Timestamp("2023-01-04"): {"M001": 1, "M002": 4}}  # bir paletlik sefer parsiyele geçer, dört paletlik kalır


def test_yolu_degismeyen(oyuncak):
    """Öz araç azken A2'de öndeki sefer parsiyele geçer, arkadaki kiralıktan öz araca kayar: yolu değişmeyen malın bedeli de değişir.
    Değişen ile değişmeyenin farkı birlikte A0 − A2'dir; değişen tek başına değildir."""
    t = oyuncak.tablolar | {"teslimat": teslimat_tablosu(_YUK | CARSAMBA, oyuncak.tablolar["mesafe"])}
    az, cok = (dataclasses.replace(oyuncak, tablolar=t | {"filo": f}) for f in (az_arac(t), t["filo"]))
    x, y = hikaye.olc(az, GUNLER)["degismeyen"], hikaye.olc(cok, GUNLER)["degismeyen"]
    toplam = [olcu.olc(olcu.Kol(ad, ("GEBZE",), k), az, 0, GUNLER).ozet["yillik_tl"] for ad, k in (("A0", tasima.lumoda), ("A2", tasima.yuke_gore(az.tablolar)))]
    degisen = sum(z["a0_tl"] - z["a2_tl"] for ad, z in ayrinti.kur(az, GUNLER)["yeni_parsiyel"].items() if ad != "esik_km")
    assert x["oynayan"] > 0 and x["tl"] > 100 and (y["oynayan"], y["tl"]) == (0, 0)
    assert degisen + x["tl"] == pytest.approx(toplam[0] - toplam[1], rel=1e-9) != pytest.approx(degisen, rel=1e-9)


ATAMA = {ad: dict.fromkeys(["M004", "M005"], t.tesis[1]) for ad, t in kollar.KOLLAR.items() if t.atama == kollar.MALIYET}


def test_prim(oyuncak):
    """Primi gören kural ikinci tesisten daha az mal kamyonla gönderir; Gebze'nin kararı aynıdır."""
    x = hikaye.prim(oyuncak, GUNLER, ATAMA)
    assert set(x) == {ad for ad in kollar.ADAYLAR if ad != "A2"}
    # yalnız tesisli ağın ikinci tesisinde karar değişebilir: yolu değişmeyen ağda fark sıfırdır
    assert all(z["teslimat"] >= 0 and (z["teslimat"] or z["tl"] == 0) for z in x.values())
    plan = {}
    for ad, kural in (("asil", tasima.yuke_gore(oyuncak.tablolar)), ("prim", hikaye.primi_goren(oyuncak.tablolar))):
        with tasima.uygula(kural):
            plan[ad] = ag_olc(["GEBZE"], oyuncak, 0, None, GUNLER).rota.parsiyel.teslimat_id.tolist()
    assert plan["asil"] == plan["prim"]
    # prim çok yüksekse ikinci tesisin bütün malı parsiyele geçer
    with pytest.MonkeyPatch.context() as m:
        m.setattr(hikaye.ls, "KIRALIK_PRIM", 1000.0)
        assert hikaye.prim(oyuncak, GUNLER, ATAMA)["A5_hiz"]["teslimat"] > 0


def test_yaz(d, oyuncak, tmp_path):
    p = {"kal": ("2023-01-02", "2023-01-08"), "manset": ("2023-01-02", "2023-01-15")}
    with pytest.raises(FileNotFoundError, match="kalibre"):
        hikaye.yaz(lambda: oyuncak, p, tmp_path, "x")
    altyapi.yaz_json({"anahtar": kosucu.anahtarlar("x")["kalibrasyon"], "secilen": {"atama": ATAMA}}, tmp_path / "kalibrasyon.json")
    satis = tmp_path / "satis" / kosucu.anahtarlar("x")["satis"] / p["manset"][1]
    for kimlik, tutar in (("aa", 10.0), ("bb", 12.0)):  # kalibrasyondan sonraki gün sayılmaz
        altyapi.yaz_json({"gunluk": {"tarih": [f"2023-01-0{g}" for g in range(1, 10)], "kanal": ["mağaza"] * 9, "tutar": [tutar] * 8 + [99.0], "maliyet": [4.0] * 9}}, satis / f"{kimlik}_y3.json")
    hikaye.yaz(lambda: oyuncak, p, tmp_path, "x")
    x = json.loads((tmp_path / "hikaye.json").read_text(encoding="utf-8"))
    assert x["anahtar"] == hikaye.anahtar("x") != hikaye.anahtar("y") and x["manset"] == json.loads(json.dumps(d, default=int))
    assert sum(x["kal"]["yeni_teslimat"].values()) < sum(x["manset"]["yeni_teslimat"].values())
    assert x["magaza"]["M009"] == "İzmir" and len(x["magaza"]) == 10
    assert x["kal_brut_kar"] == {"aa": {"3": pytest.approx(6 * 365)}, "bb": {"3": pytest.approx(8 * 365)}}
    assert "hikaye" not in kosucu.anahtarlar("x")

"""Koşucu: anahtarlar, eski koşunun reddi, sürdürme, kalibrasyonun gördüğü günler, paylaşılan satış koşusu, uçtan uca küçük
koşu. Oyuncak veri, uydurma satış, süreç havuzsuz."""

import dataclasses
import json
import shutil

import numpy as np
import pandas as pd
import pytest

from ag_opt import altyapi, isler, kollar, kosucu, olcu, pazartesi, satis, satis_isi, secim
from ag_opt import sabitler as s
from ag_opt.satis_isi import Vektor
from perakende_veri.v4.magaza import Olcek

KISA = {"kal": ("2023-01-02", "2023-01-15"), "manset": ("2023-03-06", "2023-03-12")}
YOLLAR = (0, 1, 2)


def uydurma_satis(v: Vektor, son: str, yol: int) -> dict:
    """Geç varan her mağaza-gün 100 TL kaybettirir; iki kanalın toplamı günde 10 bin TL çevresindedir."""
    gec = sum(g for _, g in v.gun) + 2 * sum(g for _, g in v.gecikme)
    tarih = pd.date_range("2023-01-01", son).strftime("%Y-%m-%d")
    n = len(tarih)
    return {"imza": "i" + v.kimlik, "yol": yol,
            "gunluk": {"tarih": np.repeat(tarih, 2).tolist(), "kanal": ["mağaza", "online"] * n, "tutar": [9000.0 - 100 * gec + 10 * yol, 1000.0] * n,
                       "adet": [100, 10] * n, "maliyet": [3000.0, 300.0] * n, "kayip_adet": [gec, 0] * n, "sevk_adet": [500, 0] * n},
            "magaza": {"magaza_id": [m for m, _ in v.gun], "yil": [2023] * len(v.gun), "gun": [n] * len(v.gun),
                       "brut_kar": [-100.0 * g for _, g in v.gun]}}


@pytest.fixture
def kur(oyuncak, tmp_path, monkeypatch):
    monkeypatch.setattr(s, "YOLLAR", YOLLAR)

    def yeni(veri=oyuncak, dizin=tmp_path, **ek):
        return kosucu.Kosucu(dizin, **dict(isci=0, oku=lambda: veri, satis_kos=uydurma_satis, yayim=None, veri_kimligi="x", pencereler=KISA) | ek)
    return yeni


@pytest.fixture(scope="module")
def _kalibre(oyuncak, tmp_path_factory):
    dizin = tmp_path_factory.mktemp("kalibre")
    kosucu.blok_kalibre(kosucu.Kosucu(dizin, 0, lambda: oyuncak, uydurma_satis, None, "x", KISA))
    return dizin


@pytest.fixture
def kalibreli(_kalibre, kur, tmp_path):
    """`kalibre`'si bitmiş koşucu, kendi kopyasında."""
    shutil.copytree(_kalibre, tmp_path, dirs_exist_ok=True)
    return kur()


def _dosyalar(k):
    return {y.relative_to(k.dizin).as_posix(): y.stat().st_mtime_ns for y in k.dizin.rglob("*.json")}


def _degistir(monkeypatch, ad, ek="\nEK = 1\n"):
    """`ad` modülünün kaynağı değişmiş gibi."""
    asil = altyapi.kaynak
    monkeypatch.setattr(altyapi, "kaynak", lambda m: asil(m) + (ek if m.__name__ == ad else ""))


# --- Anahtarlar ----------------------------------------------------------------------------------
def test_anahtar_kodla_degisir(monkeypatch):
    """Kol, ölçü, motor ya da veri değişince ölçümler eskir; satış koşuları yalnız kendi kodlarıyla eskir."""
    a = kosucu.anahtarlar("x")
    assert kosucu.anahtarlar("x") == a and {ad for ad, v in kosucu.anahtarlar("y").items() if v == a[ad]} == {"satis"}

    def degisen(ad, ek="\nEK = 1\n"):
        with monkeypatch.context() as m:
            _degistir(m, ad, ek)
            return {k for k, v in kosucu.anahtarlar("x").items() if v != a[k]}

    son, blok = {"kalibrasyon", "kosu"}, {"pazartesi", "pazartesi_blok"}
    for m in ("atama", "kollar"):
        assert degisen(f"ag_opt.{m}") == {"olcum", "ayrinti", *son}, m
    assert degisen("ag_opt.sabitler") == {"olcum", "ayrinti", "pazartesi_blok", *son}
    assert degisen("ag_opt.olcu") == {"olcum", "ayrinti", *blok, *son}
    for m in ("girdi", "tasima", "isler"):
        assert degisen(f"ag_opt.{m}") == {"olcum", "ayrinti", "rota", *blok, *son}, m
    for m in ("ag", "rota", "gizli", "sabitler"):
        assert degisen(f"perakende_veri.lojistik.{m}") == {"olcum", "ayrinti", "rota", *blok, *son}, m
    for m in ("ag_opt.satis", "ag_opt.gecikme", "ag_opt.satis_isi", "perakende_veri.v4.motor.dongu", "perakende_veri.v4.talep", "perakende_veri.v4.dunya"):
        assert degisen(m) == {"satis", *son}, m
    for m in ("ag_opt.pazartesi", "rota_opt.yerel", "rota_opt.arac"):
        assert degisen(m) == {"rota", *blok, "kosu"}, m
    # sınırı seçen kod `pazartesi.json`'u eskitir, ölçümlerini değil
    for m in ("secim", "kosucu"):
        assert degisen(f"ag_opt.{m}") == {"pazartesi_blok", *son}, m
    assert degisen("ag_opt.topla") == son
    assert degisen("ag_opt.ayrinti") == {"ayrinti", "kosu"}
    # yorum kod değildir; yazım düzeltmesi saatlik koşuyu eskitmez
    assert degisen("ag_opt.satis", "\n# yorum\n") == degisen("perakende_veri.v4.uret") == degisen("ag_opt.altyapi") == set()
    monkeypatch.setattr(s, "TALEP_TOHUM_TABANI", 1)
    assert kosucu.anahtarlar("x")["satis"] != a["satis"]


def test_belge_dizgesi_kod_sayilmaz():
    kod = altyapi._kod
    assert kod('"""a"""\ndef f():\n    """b"""\n    return 1\n') == kod('def f():\n    return 1  # c\n')
    assert kod("def f():\n    return 1\n") != kod("def f():\n    return 2\n")
    assert kod('x = "a"\n') != kod('x = "b"\n')


def test_eski_kosu_reddedilir(kalibreli, kur, tmp_path, monkeypatch):
    with pytest.raises(FileNotFoundError, match="kalibre"):
        kosucu.blok_manset(kur(dizin=tmp_path / "bos"))
    with pytest.raises(FileNotFoundError, match="pazartesi"):
        kosucu.blok_olc(kur())
    with pytest.raises(ValueError, match="kalibre.*yeniden"):
        kosucu.blok_manset(kur(veri_kimligi="başka veri"))
    _degistir(monkeypatch, "ag_opt.secim")
    with pytest.raises(ValueError, match="kalibre.*yeniden"):
        kosucu.blok_manset(kur())


def test_eski_pazartesi_reddedilir(kalibreli, kur, monkeypatch):
    """Sınırı seçen kod değişince `pazartesi.json` okunmaz; blok ölçümlerini önbellekten okuyup dosyayı yeniler."""
    kosucu.blok_pazartesi(kalibreli)
    once = _dosyalar(kalibreli)
    _degistir(monkeypatch, "ag_opt.secim")
    k = kur()
    with pytest.raises(ValueError, match="pazartesi.*yeniden"):
        k.oku_blok("pazartesi", "pazartesi", "pazartesi_blok")
    kosucu.blok_pazartesi(k)
    sonra = _dosyalar(k)
    assert {y for y in sonra if sonra[y] != once.get(y)} == {"pazartesi.json"}


def test_eski_olcum_okunmaz(kalibreli, kur, monkeypatch):
    """Kol kodu değişince ağ ölçümleri yeniden yapılır; satış koşuları durur."""
    once = _dosyalar(kalibreli)
    _degistir(monkeypatch, "ag_opt.atama")
    kosucu.blok_kalibre(k := kur())
    yeni = set(_dosyalar(k)) - set(once)
    assert yeni and not any(y.startswith("satis/") for y in yeni)
    assert {y.split("/")[0] for y in yeni} == {"olcum", "atama"}


def test_kosu_surerken_kod_degisirse_durur(kur, monkeypatch):
    k = kur()
    _degistir(monkeypatch, "ag_opt.kollar")
    with pytest.raises(RuntimeError, match="değişti"):
        kosucu.blok_kalibre(k)
    assert not (k.dizin / "olcum").exists()


# --- Saklama --------------------------------------------------------------------------------------
def test_yarida_kalan_surer(kur, monkeypatch):
    """Öldürülen koşu bitenleri saklar; aynı komut yalnız eksikleri koşar, sonuç aynıdır."""
    asil, olculen, sinir = olcu.olc, [], [5]

    def sayan(kol, veri, yol, gunler):
        if len(olculen) == sinir[0]:
            raise KeyboardInterrupt
        olculen.append(kol.ad)
        return asil(kol, veri, yol, gunler)

    monkeypatch.setattr(olcu, "olc", sayan)
    with pytest.raises(KeyboardInterrupt):
        kosucu.blok_kalibre(k := kur())
    ilk = _dosyalar(k)
    assert len(ilk) == 5 and not (k.dizin / "kalibrasyon.json").exists()
    (k.dizin / "olcum" / "yarim.json.123.tmp").write_text("{")
    sinir[0] = None
    kosucu.blok_kalibre(k := kur())
    # A1'in seçilen sınırı ızgarada ölçülmüştür, bir daha ölçülmez
    assert len(olculen) == len(s.SINIR_IZGARA) + len(kollar.KOLLAR) - 1
    assert {y: z for y, z in _dosyalar(k).items() if y in ilk} == ilk
    onceki = (k.dizin / "kalibrasyon.json").read_bytes()
    olculen.clear()
    kosucu.blok_kalibre(kur())
    assert not olculen and (k.dizin / "kalibrasyon.json").read_bytes() == onceki


def test_ayni_imza_bir_kez(kur):
    """Aynı günleri veren kollar tek satış koşusunu paylaşır; imza vektörle bire bir değilse durur."""
    kosulan = []

    def sayan(v, son, yol):
        kosulan.append((v.kimlik, yol))
        return uydurma_satis(v, son, yol)

    a, b = Vektor.kur({"M2": 1, "M1": np.int64(2)}), Vektor.kur({"M1": 2, "M2": 1}, {"M1": 0})
    c = Vektor.kur({"M1": 2, "M2": 1}, {"M1": 1})
    assert a == b and a.kimlik == b.kimlik != c.kimlik
    k = kur(satis_kos=sayan)
    o = k.satis("x", "kal", {"A0": (a, (0, 1)), "A2": (b, (0, 1)), "A3_hiz": (b, (0,)), "geciken": (c, (0, 1))})
    assert sorted(kosulan) == sorted((v.kimlik, y) for v in (a, c) for y in (0, 1)) and [y for _, y in kosulan] == [0, 0, 1, 1]
    assert o["A0"] == o["A2"] and set(o["A3_hiz"]) == {0} and o["geciken"][0] != o["A0"][0]
    with pytest.raises(RuntimeError, match="imza"):
        kur(dizin=k.dizin / "b", satis_kos=lambda v, son, yol: uydurma_satis(v, son, yol) | {"imza": "tek"}).satis("x", "kal", {"A": (a, (0,)), "B": (c, (0,))})


def test_satis_istekleri(kalibreli):
    """Ana vektörler bütün yollarda; aynı vektörlü kontrol de onlarda okunur, başka vektörlüler yol 0'da."""
    k = kalibreli
    sec = k.kalibrasyon()["secilen"]
    gunler = kosucu.gun_vektorleri(k, sec)
    # ölçmeden kurulan günler, ölçülenlerdir
    assert gunler == {ad: kosucu._vektor(x) for ad, x in zip(kollar.KOLLAR, k.oku_olcum("kal", [kosucu.ag_isi(ad, 0, sec) for ad in kollar.KOLLAR]))}
    i = kosucu.satis_istekleri(gunler, ["M004"])
    assert all(i[ad][1] == YOLLAR for ad in (*kollar.MERDIVEN, "bir_gun", "geciken", "geriye", "A6x_hiz")) and i["uc_gun"][1] == i["hepsi_gec"][1] == (0,)
    assert i["A0"][0] == i["A1"][0] == i["A2"][0] == i["geriye"][0] == i["A3_hiz"][0]
    assert dict(i["geciken"][0].gecikme) == {"M004": 1} and i["geciken"][0].gun == i["A0"][0].gun
    assert set(dict(i["uc_gun"][0].gun).values()) == {3} and len(i["hepsi_gec"][0].gecikme) == 10


# --- Pencereler --------------------------------------------------------------------------------------
def test_kalibrasyon_manseti_goremez(kur, oyuncak, tmp_path, monkeypatch):
    """Manşet döneminin malı değişse ya da hiç olmasa kalibrasyon ve seçilen sınırlar aynıdır; ölçüme o günler verilmez, satış
    simülasyonu KAL'ın son günü biter."""
    t = oyuncak.tablolar["teslimat"]
    son, gorulen, biten, asil = pd.Timestamp(KISA["kal"][1]), [], [], olcu.olc

    def bakan(kol, veri, yol, gunler):
        gorulen.append(max(veri.tablolar["teslimat"].tarih.max(), gunler.max()))
        return asil(kol, veri, yol, gunler)

    def satis_kos(v, bitis, yol):
        biten.append(bitis)
        return uydurma_satis(v, bitis, yol)

    monkeypatch.setattr(olcu, "olc", bakan)
    degisik = t.assign(palet=np.where(t.tarih > son, 1, t.palet))
    cikti = []
    for i, x in enumerate((t, degisik, t[t.tarih <= son])):
        k = kur(dataclasses.replace(oyuncak, tablolar=oyuncak.tablolar | {"teslimat": x}), tmp_path / str(i), satis_kos=satis_kos)
        kosucu.blok_kalibre(k)
        cikti.append((k.dizin / "kalibrasyon.json").read_bytes())
    assert cikti[0] == cikti[1] == cikti[2]
    assert max(gorulen) == son and set(biten) == {KISA["kal"][1]}
    assert not list(tmp_path.glob("*/olcum/*/manset"))
    assert kosucu.PENCERELER == {"kal": ("2023-01-02", "2023-12-31"), "manset": ("2024-01-01", "2025-12-28")}
    assert [len(isler.pazartesiler(p)) for p in kosucu.PENCERELER.values()] == [52, 104]


def test_kosulamayan_senaryo_olcumden_once_durur(kalibreli, kur, monkeypatch):
    """Bütün senaryolar ölçümden önce kurulur: tek bozuk gün hiçbir şey ölçülmeden durdurur. Dört günlük teslim geçerlidir."""
    asil, gun, satirlar = kosucu.gun_vektoru, [6], []
    monkeypatch.setattr(kosucu, "gun_vektoru", lambda kol, veri: asil(kol, veri).where(lambda x: (kol.ad != "coklu_uc") | (x.index != "M001"), gun[0]))
    with pytest.raises(ValueError, match="teslim günü"):
        kosucu.blok_manset(kur())
    assert not list(kalibreli.dizin.glob("olcum/*/manset")) and not list(kalibreli.dizin.glob("satis/*/" + KISA["manset"][1]))
    gun[0] = 4
    with pytest.raises(RuntimeError, match="aynı değil.*coklu_uc"):  # ölçülen günler başka: satış koşusuna geçilmez
        kosucu.blok_manset(kur(gunluk=satirlar.append))
    assert "satış senaryosu geçerli" in satirlar[0] and "4 gün" in satirlar[0] and f"{len(kollar.KOLLAR) + 4} satış" in satirlar[0]
    assert not list(kalibreli.dizin.glob("satis/*/" + KISA["manset"][1]))


def test_capa_tutmazsa_durur(kalibreli, kur):
    with pytest.raises(RuntimeError, match="yayımlanan"):
        kosucu.blok_manset(kur(yayim=lambda p: {"kamyon": 1.0, "parsiyel": 0.0}))
    assert [y.stem for y in kalibreli.dizin.glob("olcum/*/manset/*.json")] == ["A0_y0"]  # öteki kollar ölçülmez


def test_satis_iscisi():
    assert [kosucu.satis_iscisi(gb) for gb in (2, 12, 25.7, 25.8, 60)] == [1, 1, 1, 2, 3]
    assert altyapi.bos_bellek_gb() > 0 and altyapi.tepe_bellek_gb() > 0


# --- Uçtan uca ------------------------------------------------------------------------------------------
def test_kucuk_kosu(kalibreli, kur, oyuncak):
    z = olcu.olc(olcu.Kol("A0", ("GEBZE",), kollar.tasima.lumoda), oyuncak, 0, pd.date_range(*KISA["manset"])).ozet
    yayim = {"kamyon": z["donem_kamyon_tl"], "parsiyel": z["donem_parsiyel_tl"]}
    k = kur(yayim=lambda p: yayim)
    for blok in kosucu.BLOKLAR.values():
        blok(k)
    metin = (k.dizin / "kosu.json").read_text(encoding="utf-8")
    d = json.loads(metin, parse_constant=lambda x: pytest.fail(f"JSON'da {x}"))
    assert d["capa"] == {"olculen": yayim, "yayimlanan": yayim}
    sec = d["kalibrasyon"]["secilen"]
    assert sec["sinir"] == secim.sinir_sec({int(km): tl for km, tl in d["kalibrasyon"]["sinir_tl"].items()})
    assert sec["ag"] == secim.ag_sec({ad: x["net"] for ad, x in d["kalibrasyon"]["adaylar"].items()})
    assert set(d["kollar"]) == set(kollar.KOLLAR) and all(set(x["maliyet"]["ozet"]) == {"0", "1", "2"} for x in d["kollar"].values())
    assert d["kollar"]["A3_hiz"]["maliyet"]["tesis"][0]["kapasite_palet_hafta"] is None  # Gebze'nin sonsuz kapasitesi

    # saklanan ölçüm doğrudan ölçümle aynı
    veri, gunler = isler.pencere_verisi(k.oku, KISA["manset"]), pd.date_range(*KISA["manset"])
    asil = olcu.olc(kollar.kur(kollar.KOLLAR["A5_hiz"], veri, 1, gunler), veri, 1, gunler).ozet
    assert d["kollar"]["A5_hiz"]["maliyet"]["ozet"]["1"] == altyapi.temiz(asil)

    # satışı uydurma: her kazanılan mağaza-gün yılda 36.500 TL
    gun = {ad: sum(x["magaza"]["gun"]) for x in d["demo"] for ad in [x["kol"]]}
    for x in d["demo"]:
        assert x["brut_kar_farki"] == pytest.approx((gun["A0"] - gun[x["kol"]]) * 36_500)
    a4 = d["karsilastirma"]["A4_hiz"]
    assert a4["karsi"] == "A2" and d["karsilastirma"]["A4x_hiz"]["karsi"] == "A0" and d["karsilastirma"]["A2"]["karsi"] == "A0"
    assert a4["net_farki"]["yollar"]["1"] == pytest.approx(a4["maliyet_farki"]["yollar"]["1"] - a4["brut_kar_farki"]["yollar"]["1"])
    assert d["karsilastirma"]["A3_hiz"]["gun_fiyati"] is None and d["karsilastirma"]["A3_hiz"]["kazanilan_gun"] == 0
    assert d["karsilastirma"]["geriye"]["maliyet_farki"]["en_cok"] <= 1e-6

    p = d["parsiyel"]
    assert p["gecikince_kazanc"]["yollar"]["0"] == pytest.approx(p["kazanc"]["yollar"]["0"] - 200 * 365 * len(sec["geciken"]))
    b = p["basabas"]
    if b["tarife_carpani"] is not None:
        assert (b["tarife_carpani"] - 1) * p["yeni_parsiyel_tl"] == pytest.approx(p["kazanc"]["medyan"])
    assert p["kamyon_once_tl"] == pytest.approx(np.median([x["donem_kamyon_tl"] for x in d["kollar"]["A0"]["maliyet"]["ozet"].values()]) * 365 / 7)
    # her mağaza 1 gün: kazanılan mağaza-gün başına yılda 36.500 TL
    g = d["gun_degeri"]["bir_gun"]
    assert g["satis_yolu"] == 3 and d["gun_degeri"]["uc_gun"]["satis_yolu"] == 1 and d["gun_degeri"]["uc_gun"]["gun"] < 0
    assert g["getiri"] * g["gun"] == pytest.approx(g["brut_kar_farki"]["medyan"]) and g["gun"] == d["kollar"]["A0"]["maliyet"]["ozet"]["0"]["repl_gun"] - 1
    for ad, x in d["karsilastirma"].items():
        assert (x["berabere"] is None) == (x["satis_yolu"] < 3) and x["satis_yolu"] == len(x["net_farki"]["yollar"]), ad
    assert set(d["duyarlilik"]["tarife"]) == {"1", "1.25", "1.5", "1.75", "2", "2.5", "3"} and set(d["duyarlilik"]["hacim"]) == {"1", "2", "3", "5"}
    assert d["duyarlilik"]["hacim"]["1"]["A2"]["yillik_tl"] == d["kollar"]["A2"]["maliyet"]["ozet"]["0"]["yillik_tl"]

    z = d["pazartesi"]
    assert set(z["manset"]) == {"A0", "A2", "K3", "K5", "K5_yuk"} and all(set(x["yollar"]) == {"0", "1", "2"} for x in z["manset"].values())
    assert {f"{kol}_830" for kol in ("A0", "A2", "K3", "K5", "K5_yuk")} <= set(z["kal"])
    for kol, t in z["sinir_tl"].items():
        assert z["sinir"][kol] == secim.pazartesi_siniri({int(km): tl for km, tl in t.items()}) == z["manset"][kol]["sinir"]
        assert {"gec", "gec_rota", "yillik_tl", "donem_tl"} <= set(z["kal"][f"{kol}_350"]["yollar"]["0"])
    assert z["kal"]["K5_350"]["donemeyen"]["teslimat"] == 2
    gunler = isler.pazartesiler(KISA["kal"])
    plan = pd.concat([pazartesi.plan("K5_yuk", oyuncak, g, 350) for g in gunler], ignore_index=True)
    assert z["kal"]["K5_yuk_350"]["yollar"]["0"] == pazartesi.olc(plan, oyuncak, 0, gunler)


@pytest.mark.parametrize("gec", [None, {"M001": 1}])
def test_tam_kos(tmp_path, gec):
    """İşin yazdığı kayıt, vektörün senaryosunun doğrudan koşusudur (KÜÇÜK dünya)."""
    v = Vektor.kur({"M001": 1, "M077": 2}, gec)
    satis_isi.satis_isi(lambda *x: satis_isi.tam_kos(*x, olcek=Olcek.KUCUK), v, "2023-01-31", 1, tmp_path / "x.json")
    dunya = satis_isi._dunya(Olcek.KUCUK)
    beklenen = satis.kos(satis.senaryo("x", dunya, dict(v.gun), gec), dunya, "2023-01-31", 1)
    assert altyapi.oku_json(tmp_path / "x.json") == beklenen


def test_havuz(tmp_path):
    """Gerçek süreç havuzu: işler dosyalarını yazar, hata yukarı çıkar."""
    satirlar = []
    altyapi.havuzda("x", [(str(i), altyapi.yaz_json, ({"i": i}, tmp_path / f"{i}.json")) for i in range(3)], 2, satirlar.append)
    assert [altyapi.oku_json(tmp_path / f"{i}.json")["i"] for i in range(3)] == [0, 1, 2] and "3/3" in satirlar[-1]
    with pytest.raises(FileNotFoundError):
        altyapi.havuzda("x", [("a", altyapi.oku_json, (tmp_path / "yok.json",))], 1, satirlar.append)


def test_temiz_json(tmp_path):
    altyapi.yaz_json({1: np.float64("nan"), "b": (float("inf"), np.int64(3), np.bool_(True))}, tmp_path / "a" / "x.json")
    assert altyapi.oku_json(tmp_path / "a" / "x.json") == {"1": None, "b": [None, 3, True]}
    assert [y.name for y in (tmp_path / "a").iterdir()] == ["x.json"]

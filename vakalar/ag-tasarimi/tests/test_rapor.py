"""Rapor (`rapor.py`): oyuncak ağda koşulan bütün blokların üstünde biçim, tazelik, koşullu kazanç cümleleri ve hükümler. Testler
koşunun sayılarını elle değiştirir; `kur` türeyen alanları koşucunun kurallarıyla yeniden kurar."""

import copy
import dataclasses
import json
import re
import shutil
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from perakende_analitik.sayi_denetimi import GECERLI, SAYI

import rapor
import sayi_denetimi
import gun_cizgisi
from ag_opt import altyapi, ayni_mal_kosucu, hikaye, kosucu, olcu, tasima, topla
from ag_opt import sabitler as s
from ag_opt.ayni_mal import GRUPLAR
from ag_opt.kollar import ADAYLAR, KOLLAR
from oyuncak import _YUK, SONRA, teslimat_tablosu
from test_hikaye import CARSAMBA, az_arac
from test_kosucu import uydurma_satis

BOLUMLER = ["KEŞİF", "LUMODA", "VARSAYIMLAR", "KALİBRASYON", "ANA TABLO", "SATIŞ", "AYNI MAL", "NET", "BİR GÜN KAÇA", "YOLLAR", "YILLAR", "HAFTALAR", "ZAYIF TABAN", "ÇOKLU TESİS",
            "GERİYE BAKINCA", "GEÇ KALMA", "TARİFE", "HACİM", "KISILAMAYAN KAMYON", "TESİSİN EN ÇOK BEDELİ", "PAZARTESİ", "SAHNE", "DEMO", "SINIRLAR", "KORUNUM"]
PENCERE = {"kal": ("2023-01-02", "2023-01-15"), "manset": ("2023-03-06", "2025-03-02")}  # manşet iki 52 haftadır
YOLLAR = (0, 1, 2)


def _veri(oyuncak):
    """Oyuncak ağ; manşetin iki yılında da iki haftalık mal. Her tipten tek öz araç: A2'de kiralıktan öz araca kayan sefer olur."""
    yuk = {g: x for g, x in _YUK.items() if g < SONRA} | CARSAMBA
    for bas in (SONRA, SONRA + pd.Timedelta(364, "D")):
        for g, x in sorted(yuk.items())[:5]:
            yuk[bas + (g - pd.Timestamp("2023-01-02"))] = x | {"M009": 5}
    t = oyuncak.tablolar
    return dataclasses.replace(oyuncak, tablolar=t | {"teslimat": teslimat_tablosu(yuk, t["mesafe"]), "filo": az_arac(t)})


def uydurma_is(v, son_gun, yol, dilimler, hedef, a0=None, esit=False, kayitli=None):
    """Aynı mal koşusu: motorun kuralıyla `uydurma_satis`'ın satışı, sürekli siparişler verilince devamlının kaybı üçte ikisi."""
    gec, tarih = sum(g for _, g in v.gun) + 2 * sum(g for _, g in v.gecikme), pd.date_range("2023-01-01", son_gun)
    n, d = len(tarih), 9000.0 - (75 if a0 is None else 50) * gec + 10 * yol + (0 if a0 is None else _A0_FARKI)
    option = {f"brut_kar_{i}": [(d - 3000) * pay * ((pd.Timestamp(b) - pd.Timestamp(a)).days + 1) for pay in (0.75, 0.25)] for i, (a, b) in enumerate(dilimler)}
    altyapi.yaz_json({"imza": v.kimlik, "yol": yol, "gunluk": {
        "tarih": np.repeat(tarih.strftime("%Y-%m-%d"), 2).tolist(), "grup": list(GRUPLAR) * n, "tutar": [d, 1000.0 - 25 * gec] * n, "adet": [100, 10] * n,
        "maliyet": [3000.0, 300.0] * n, "kayip_adet": [gec, 0] * n, "sevk_adet": [500, 100] * n},
        "devamli_option": {"option_id": ["X", "Y"], **option}, "siparis": [{"gerceklesen_gun": 5, "adetler": [2, 3 + yol]}]}, hedef)


_A0_FARKI = 0.0  # A0'ın iki kural altındaki kaybının farkı; `kosulmus` ağdan hesaplar


@pytest.fixture(scope="module")
def kosulmus(oyuncak, tmp_path_factory):
    """Bütün blokları koşmuş dizin (yalnız okunur)."""
    m = pytest.MonkeyPatch()
    m.setattr(s, "YOLLAR", YOLLAR)
    veri, gunler = _veri(oyuncak), pd.date_range(*PENCERE["manset"])
    z = olcu.olc(olcu.Kol("A0", ("GEBZE",), tasima.lumoda), veri, 0, gunler).ozet
    yayim = {"kamyon": z["donem_kamyon_tl"], "parsiyel": z["donem_parsiyel_tl"]}
    k = kosucu.Kosucu(tmp_path_factory.mktemp("kosulmus"), isci=0, oku=lambda: veri, satis_kos=uydurma_satis, yayim=lambda p: yayim, veri_kimligi="x", pencereler=PENCERE)
    for blok in kosucu.BLOKLAR.values():
        blok(k)
    hikaye.yaz(lambda: veri, PENCERE, k.dizin, "x")
    m.setitem(globals(), "_A0_FARKI", -25.0 * sum(g for _, g in ayni_mal_kosucu.vektorler(k)["A0"].gun))
    ayni_mal_kosucu.kos(k, ayni_mal_kosucu.Kapsam("manset", PENCERE["manset"], YOLLAR, k.dizin), lambda x: None, uydurma_is, 0)
    m.undo()
    return k.dizin


@pytest.fixture
def kosu(kosulmus, monkeypatch):
    """`kosu.json`'un değiştirilebilir kopyası; anahtarlar oyuncak koşununkidir."""
    asil = kosucu.anahtarlar
    monkeypatch.setattr(kosucu, "anahtarlar", lambda veri_kimligi=None: asil("x"))
    return copy.deepcopy(json.loads((kosulmus / "kosu.json").read_text(encoding="utf-8")))


@pytest.fixture
def am(kosulmus):
    """`ayni_mal.json`'un değiştirilebilir kopyası."""
    return json.loads((kosulmus / "ayni_mal.json").read_text(encoding="utf-8"))


def _int(d):
    return {int(y): x for y, x in d.items()}


def kur(k):
    """Türeyen alanlar (`net`, `karsilastirma`, `gun_degeri`, `aday_ciftleri`, `parsiyel`) değişen sayılardan yeniden."""
    o = {ad: {y: SimpleNamespace(ozet=z, yil=[x[str(y)] for x in d["maliyet"]["yillar"]]) for y, z in _int(d["maliyet"]["ozet"]).items()} for ad, d in k["kollar"].items()}
    sat = {ad: x | {"sevk_orani": _int(x["sevk_orani"]), "brut_kar_farki": topla.dagilim(_int(x["brut_kar_farki"]["yollar"])),
                    "yil_brut_kar_farki": [topla.dagilim(_int(y["yollar"])) for y in x["yil_brut_kar_farki"]]} for ad, x in k["satis"].items()}
    k["satis"] = sat
    net = k["net"] = {ad: topla.netler(o[ad], sat[ad]) for ad in o}
    dilim = topla.yillar(PENCERE["manset"])
    asil, topla._dilim_tl = topla._dilim_tl, lambda x, d: x.yil[dilim.index(d)]
    try:
        for ad, x in k["karsilastirma"].items():
            yeni = topla.karsilastir(ad, x["karsi"], o, net, sat, dict.fromkeys(o, [0.0, 0.0]), PENCERE["manset"])  # günler değişmez, eskisinden
            for a, b in zip(yeni["yillar"], x["yillar"]):
                a["kazanilan_gun"] = b["kazanilan_gun"]
            k["karsilastirma"][ad] = yeni
    finally:
        topla._dilim_tl = asil
    a2 = topla.dagilim({y: x.ozet["yillik_tl"] for y, x in o["A2"].items()})["medyan"]
    k["aday_ciftleri"] = topla.ciftler(ADAYLAR, net, a2)
    k["parsiyel"] = topla.parsiyel_kazanci(o, sat["geciken"], k["ayrinti"])
    for ad, g in k["gun_degeri"].items():
        g["brut_kar_farki"] = sat[ad]["brut_kar_farki"]
    return k


def _pencerede(veri, bas, bit):
    t = veri.tablolar["teslimat"]
    return dataclasses.replace(veri, tablolar=veri.tablolar | {"teslimat": t[t.tarih.between(bas, bit)]})


@pytest.fixture
def kos(kosulmus, oyuncak, tmp_path, capsys, monkeypatch):
    """`kosu`'yu yazıp raporu koşar. `korunum=False`: elle bozulan toplamlar sorulmaz. `am` yoksa aynı mal ölçümü bekliyordur."""
    monkeypatch.setattr(gun_cizgisi, "oku", lambda bas, bit: _pencerede(_veri(oyuncak), bas, bit))

    def _kos(k, h=None, korunum=True, am=None):
        h = h or json.loads((kosulmus / "hikaye.json").read_text(encoding="utf-8"))
        (tmp_path / "kosu.json").write_text(json.dumps(k), encoding="utf-8")
        (tmp_path / "hikaye.json").write_text(json.dumps(h), encoding="utf-8")
        (tmp_path / "ayni_mal.json").unlink(missing_ok=True)
        if not (tmp_path / "olcum").exists():
            shutil.copytree(kosulmus / "olcum", tmp_path / "olcum")
        if am is not None:
            (tmp_path / "ayni_mal.json").write_text(json.dumps(am), encoding="utf-8")
            shutil.copytree(kosulmus / "ayni_mal", tmp_path / "ayni_mal", dirs_exist_ok=True)
        with monkeypatch.context() as m:
            if not korunum:
                m.setattr(rapor, "denetimler", lambda v: [])
            kod = rapor.main(["--kosu", str(tmp_path / "kosu.json")])
        c = capsys.readouterr()
        return kod, c.out, c.err
    return _kos


def _bolum(metin, ad):
    m = re.search(rf"=== {ad} ===\n(.*?)(?=\n=== |\Z)", metin, re.S)
    assert m, ad
    return m.group(1)


def _tl(k, ad, *yollar):
    """Kolun yıllık maliyeti, milyon TL: yol başına bir sayı ya da hepsine tek sayı."""
    x = k["kollar"][ad]["maliyet"]
    for i, (y, z) in enumerate(x["ozet"].items()):
        yeni = 1e6 * (yollar[i] if len(yollar) > 1 else yollar[0])
        for d in x["yillar"]:
            d[y] += yeni - z["yillik_tl"]
        z["yillik_tl"] = yeni


def _kar(k, ad, *yollar):
    """Kolun brüt kâr farkı, milyon TL; iki yılda da aynı."""
    x = k["satis"][ad]
    d = dict(zip(x["brut_kar_farki"]["yollar"], [1e6 * z for z in yollar]))
    assert len(d) == len(x["brut_kar_farki"]["yollar"])
    x["brut_kar_farki"]["yollar"] = d
    for y in x["yil_brut_kar_farki"]:
        y["yollar"] = dict(d)


def _beklenen(k):
    """Dizinin beklediği sonuç: kural kazandırır, tesis hız satar, hız parasını çıkarmaz. A5 bir günün bir kısmını kazandırır."""
    for ad in KOLLAR:
        _tl(k, ad, 40.0, 40.2, 40.4)
    _tl(k, "A0", 50.0, 50.2, 50.4), _tl(k, "A1", 42.0, 42.2, 42.4), _tl(k, "A2", 30.0, 30.2, 30.4), _tl(k, "geriye", 29.5, 29.7, 29.9)
    for ad in ("A5_hiz", "A4_hiz"):
        _kar(k, ad, 1.0, 2.0, 1.4)
    return kur(k)


def _tablolar(metin):
    """Raporun tabloları: (başlık hücreleri, satırların hücreleri)."""
    sonuc, satirlar = [], [re.split(r"\s{2,}", a.strip()) if a.strip() else [] for a in metin.splitlines()]
    for i, a in enumerate(satirlar):
        if len(a) > 2 and any("göre" in h for h in a) and not any(re.match(r"[+−%\d]", h) for h in a):
            govde = []
            for b in satirlar[i + 1:]:
                if len(b) < 2:
                    break
                govde.append(b)
            sonuc.append((a, govde))
    return sonuc


# --- Bütün rapor ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("var", [False, True])
def test_butun_bolumler(kosu, kos, am, var):
    kod, out, err = kos(kosu, am=am if var else None)
    assert kod == 0, err
    assert ("bekliyor" in _bolum(out, "AYNI MAL")) != var and out.count("tuttu: aynı mal") == 5 * var
    assert re.findall(r"^=== (.*) ===$", out, re.M) == BOLUMLER
    assert not re.search(r"\bnan\b|None|\{|\}|inf\b|_hiz|_maliyet|coklu_", out)


def test_eski_kosu_reddedilir(kosu, kosulmus, kos, tmp_path, capsys):
    """Yok, başka kodla ya da veriyle yazılmış ya da eksik girdide stdout boş, çıkış 1."""
    assert rapor.main(["--kosu", str(tmp_path / "yok.json")]) == 1
    c = capsys.readouterr()
    assert not c.out and "yok" in c.err
    for boz in (lambda k: k["anahtarlar"].update(olcum="eski"), lambda k: k["anahtarlar"].pop("satis"), lambda k: k.update(anahtar="eski"), lambda k: k["kalibrasyon"].update(anahtar="eski"),
                lambda k: k.pop("anahtar"), lambda k: k["kollar"].pop("A5_hiz"), lambda k: k["pazartesi"].pop("sinir"), lambda k: k["ayrinti"]["sehir"].clear()):
        k = copy.deepcopy(kosu)
        boz(k)
        kod, out, err = kos(k)
        assert kod == 1 and not out and err
    h = json.loads((kosulmus / "hikaye.json").read_text(encoding="utf-8"))
    kod, out, err = kos(kosu, h | {"anahtar": "eski"})
    assert kod == 1 and not out and "hikaye" in err
    assert kos(kosu)[0] == 0


# --- Kazanç cümleleri ------------------------------------------------------------------------------------
@pytest.mark.parametrize("var", [False, True])
def test_kosul_soylenmeden_kazanc_yok(kosu, kos, am, var):
    """A0'a göre fark ya da parsiyel kazancı yazan her cümle parsiyelin gününü ve tarifesini koşul olarak söyler (biri o cümlede
    değişiyorsa ötekini); böyle bir sütunu olan tablonun başlığından önceki satırlar söyler. Depoların satış etkisi "üst sınır"dır."""
    kod, out, err = kos(_beklenen(kosu), korunum=False, am=am if var else None)
    assert kod == 0, err
    kosul = re.compile(r"söz verdiği gün var|tarife(si)? bugünkü kalırsa|hep bir gün geç gelirse .*tarifesi: ")
    duz = [x for x in out.splitlines() if x.startswith("  ") and not re.search(r"\S {2,}\S", x.strip())]
    cumle = [x for x in duz if re.search(r"A0'a göre [+−]\d|yılda [\d,]+ milyon TL kazandırıyor|kazancın bittiği|ucuz görünüyor|en iyisi [\d,]+ milyon", x)]
    assert len(cumle) >= 15
    assert not [x for x in cumle if not kosul.search(x)]
    for ad in ("ANA TABLO", "NET", "YOLLAR", "YILLAR", "ÇOKLU TESİS", "PAZARTESİ"):
        assert rapor.KOSUL in _bolum(out, ad), ad
    depo = [x for x in duz if re.match(r"  (A5|A6|Ankara depo|Adana depo).*brüt kâr", x)]
    assert depo and not [x for x in depo if "üst sınır" not in x and "brüt kâr farkı 0 (" not in x]
    assert [x for x in duz if re.match(r"  A5 .*brüt kâr farkı \+.*\(üst sınır; ", x)] and [x for x in duz if re.match(r"  A4 .*brüt kâr farkı \+", x)] and not [x for x in out.splitlines() if re.match(r"  A[34] ", x) and "üst sınır" in x]
    for x in _bolum(out, "PAZARTESİ").split("\n--- ")[1:]:
        assert "Lumoda'ya göre" not in x or rapor.KOSUL in x.split("yöntem  ")[0], x[:200]
    for bas, govde in _tablolar(out):
        i = [j for j, h in enumerate(bas) if h == "brüt kâr farkı"]
        for b in govde:
            if i and re.match(r"A[56]", b[0]) and len(b) == len(bas):
                assert "üst sınır" in b[i[0]] or b[i[0]] == "0,00", b


def test_satis_farki_yayilimiyla_yazilir(kosu, kos):
    """Cümlede brüt kâr farkı medyanıyla yazılıyorsa en azı, en çoğu ve işaret sayısı yanındadır; tek yolda koşan öyle söyler."""
    kod, out, err = kos(_beklenen(kosu), korunum=False)
    assert kod == 0, err
    cumle = [x for x in out.splitlines() if re.search(r"brüt kâr farkı [+−]\d", x)]
    assert len(cumle) >= 6
    assert not [x for x in cumle if not ("yolun" in x and "arasında" in x or "yalnız yol 0" in x)]
    assert any("+1,4 milyon TL (medyan; yollarda +1,0 ile +2,0 arasında, 3 yolun 3 tanesinde artı, 0 tanesinde eksi)" in x for x in cumle)


def test_iki_taban_yan_yana(kosu, kos):
    """A0'a göre fark sütunu olan her tabloda A2'ye göre olanı da vardır; ağların cümleleri iki tabanı birlikte yazar."""
    kod, out, err = kos(_beklenen(kosu), korunum=False)
    assert kod == 0, err
    tablolar = _tablolar(out)
    assert len(tablolar) >= 6
    for bas, _ in tablolar:
        assert not any("A0'a göre" in h for h in bas) or any("A2'ye göre" in h or "yüke göre" in h for h in bas), bas
    m = _bolum(out, "ANA TABLO")
    satir = [x for x in m.splitlines() if re.match(r"  A[3-6] .*: yılda", x)]
    assert len(satir) == 8 and all("A0'a göre −10,0 milyon TL" in x and "A2'ye göre +10,0 milyon TL" in x for x in satir)


def test_berabere_cumlesi(kosu, kos):
    """Fark %2'den azsa ya da işaret yollarda dönüyorsa berabere ve nedeni; değilse yönü. Satışı tek yolda koşan ağın hükmü yoktur."""
    k = _beklenen(kosu)
    _tl(k, "A3_hiz", 30.3, 30.5, 30.7), _tl(k, "A6_hiz", 28.0, 29.0, 33.0), _tl(k, "A3_maliyet", 25.0, 25.2, 25.4)
    kod, out, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    m = _bolum(out, "NET")
    def satir(ad):
        return next(x for x in m.splitlines() if x.startswith(f"  {rapor.ad_(ad)}  "))
    assert "BERABERE (fark A2 maliyetinin %2'sinden az)" in satir("A3_hiz")
    assert "yolların hepsinde aynı işaret değil" in satir("A6_hiz")
    assert "A2'ye göre pahalı" in satir("A4_maliyet") and "A2'ye göre ucuz" in satir("A3_maliyet")
    z = _bolum(out, "ZAYIF TABAN")
    tek = [ad for ad in rapor.ZAYIF if len(k["satis"][ad]["brut_kar_farki"]["yollar"]) == 1]
    assert tek
    for ad in tek:
        x = next(x for x in z.splitlines() if x.startswith(f"  {rapor.ad_(ad)}  "))
        assert "hüküm yok (satışı yalnız yol 0'da koştu)" in x and "BERABERE" not in x and "göre pahalı" not in x


def test_sonuc_donerse_cumle_doner(kosu, kos):
    """Hız parasını çıkarıyorsa rapor onu yazar; parsiyel kazandırmıyorsa "kazandırıyor" demez."""
    k = _beklenen(kosu)
    a = kos(k, korunum=False)[1]
    assert "milyon TL bile bunu hiçbir yolda karşılamıyor" in a
    assert re.search(r"A5 .*Getirisi fiyatını hiçbir yolda karşılamıyor", a) and "milyon TL kazandırıyor" in a
    _kar(k, "A5_hiz", 30.0, 31.0, 32.0), _tl(k, "A2", 60.0, 60.2, 60.4)
    kod, b, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    assert re.search(r"A5 .*Getirisi fiyatını her yolda karşılıyor", b) and "milyon TL kazandırıyor" not in b
    assert "maliyeti A0'a göre +10,0 milyon TL, her yolda pahalı" in b


def _cumle(metin, bolum, soz):
    [x] = [x for x in _bolum(metin, bolum).splitlines() if soz in x and not re.search(r"\S {2,}\S", x.strip())]
    return x


@pytest.mark.parametrize("tl, bas, var, yok", [
    ((48.0, 48.2, 48.4), "tuzak: ", ["3 yolun hepsinde ucuz görünüyor (medyan −2,0 milyon TL)", "(A2) göre +18,0 milyon TL, her yolda pahalı"], ["eşiğinin altında", "işaret"]),
    ((48.0, 51.0, 49.0), "tuzak: ", ["3 yolun 2 tanesinde ucuz görünüyor, yoldan yola işaret değişiyor (medyan −1,4 milyon TL)"], ["hepsinde"]),
    ((49.7, 49.9, 50.1), "tuzak: ", ["3 yolun hepsinde ucuz görünüyor (medyan −0,30 milyon TL; fark, 0,60 milyon TL'lik berabere eşiğinin altında)"], []),
    ((25.0, 25.2, 25.4), "bugünkü kuralla ucuz görünen: ", ["(A2) göre −5,0 milyon TL, her yolda ucuz"], ["tuzak"]),
    ((29.0, 30.7, 30.5), "bugünkü kuralla ucuz görünen: ", ["yoldan yola işaret değişiyor [parsiyel"], ["tuzak"])])
def test_zayif_taban(kosu, kos, tl, bas, var, yok):
    """Bugünkü kuralla A0'dan ucuz görünen tesis: kaç yolda, eşiğin altında mı, düzeltilmiş tek depodan da ucuz mu. Satışı tek yoldadır,
    hükmü yoktur."""
    k = _beklenen(kosu)
    _tl(k, "A0", 50.0, 50.2, 50.4), _tl(k, "A3x_maliyet", *tl)
    for ad in rapor.ZAYIF:
        if ad != "A3x_maliyet":
            _tl(k, ad, 60.0)
    kod, out, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    x = _cumle(out, "ZAYIF TABAN", "A3 İzmir aktarma, ucuz, bugünkü kural. ")
    assert x.strip().startswith(bas) and "yalnız yol 0" in x and all(y in x for y in var) and not any(y in x for y in yok), x
    assert "hiçbir tesisin maliyeti" not in out and "kamyondan parsiyele geçip geciken şehirler: Kayseri 2 günden 3 güne" in out


def _sayi(x):
    return float(x.replace("−", "-").replace("+", "").replace(",", ".")) if x else 0.0


def test_farkin_sehirlere_dagilimi(kosu, kos, tmp_path):
    """Bugünkü kuralla ucuz görünen ağın farkı şehirlere, Gebze'de kalanlara ve tesisin giderine bölünür; satırlar toplamı verir. Mağaza
    tablosu ölçümü tutmuyorsa rapor basılmaz, yoksa eksiktir."""
    k = _beklenen(kosu)
    _tl(k, "A3x_maliyet", 48.0, 48.2, 48.4)
    m = _bolum(kos(kur(k), korunum=False)[1], "ZAYIF TABAN").split("A3 İzmir aktarma, ucuz, bugünkü kural. ")[1]
    govde = m.split("tesisten geçen malın paletine bölündü")[1].splitlines()[2:]
    n = next(i for i, x in enumerate(govde) if x.startswith("  toplam: "))
    net = [_sayi(re.split(r"\s{2,}", x.strip())[-1]) for x in govde[:n + 1]]
    assert n >= 3 and abs(sum(net[:-1]) - net[-1]) < 0.01 * n and any(x.startswith("  Kayseri ") for x in govde[:n])
    x = next(x for x in m.splitlines() if x.startswith("    kamyondan parsiyele geçen Kayseri"))
    assert "3 yolun medyanı: son ayak " in x and "tesisin gideri +4,48" in x and rapor.KOSUL in x
    assert "bugünkü gibi Gebze'den kamyonla gitseydi" in m and "ayrıca koşulmadı" in m
    y = next((tmp_path / "olcum").rglob("manset/A3x_maliyet_y1_a????????.json"))
    asil = json.loads(y.read_text(encoding="utf-8"))
    i = next(i for i, t in enumerate(asil["magaza"]["son_ayak_tl"]) if t)
    asil["magaza"]["son_ayak_tl"][i] += 1000
    y.write_text(json.dumps(asil), encoding="utf-8")
    kod, out, err = kos(kosu)
    assert kod == 1 and not out and "zayıf tabanda şehirlerin payı" in err
    y.unlink()
    kod, out, err = kos(kosu)
    assert kod == 1 and not out and y.name in err


def test_bagli_magazalar(kosu, kos):
    """Bağlı mağazalar tesisin ölçülen mağazalarıdır; hızlı atama kurala bakmaz."""
    m = _bolum(kos(kosu)[1], "ANA TABLO").split("bağlı ---")[1]
    x = {b[0]: b[1:] for b in (re.split(r"\s{2,}", a.strip()) for a in m.splitlines()) if len(b) == 5}
    for ad in rapor.TESISLI:
        t = {y["tesis_id"]: y["magaza"] for y in kosu["kollar"][ad]["maliyet"]["tesis"]}
        satir = x[f"{rapor.ad_(ad)}, yüke göre kural"]
        assert satir[0] == f"{sum(t.values()) - t['GEBZE']} / {sum(t.values())}" and int(satir[2]) == (len(re.split(", | ve ", satir[3])) if satir[3] != "yok" else 0)
        if ad.endswith("_hiz"):
            assert satir == x[f"{rapor.ad_(ad)}, bugünkü kural"]


def test_bedava_fatura(kosu, kos):
    """Tesisin gideri çıkınca fatura, satışsız: hiçbir yolda inmiyorsa öyle yazılır, inerse yazılmaz; eşik altı berabere sayılır."""
    k = _beklenen(kosu)

    def fatura(ad, *fark):
        z = k["kollar"][ad]["maliyet"]["ozet"]["0"]
        _tl(k, ad, *(a + b + (z["yillik_sabit_tl"] + z["yillik_acilis_tl"]) / 1e6 for a, b in zip((30.0, 30.2, 30.4), fark)))

    def bolum():
        return _bolum(kos(kur(k), korunum=False)[1], "TESİSİN EN ÇOK BEDELİ").split("(satış sayılmadan) ---")[1].split("\n---")[0]
    for ad in rapor.TESISLI:
        fatura(ad, 3.0, 3.1, 3.2)
    fatura("A3_maliyet", 0.3, 0.2, 0.4)
    _kar(k, "A5_hiz", 9.0, 9.0, 9.0)  # satış bu tabloya girmez
    m = bolum()
    assert "da 8 ağın hiçbirinin faturası, 3 yolun hiçbirinde A2'ninkinin altına inmiyor. Medyan fark +0,30 … +3,10 milyon TL. A2'den pahalı 7 ağ; berabere, yani ayırt edilemeyen 1 ağ: A3 İzmir aktarma, ucuz" in m
    fatura("A6_hiz", 3.0, -0.1, 3.2), fatura("A6_maliyet", -3.0, -3.1, -3.2)
    m = bolum()
    assert "hiçbirinde" not in m and "2 ağın faturası en az bir yolda A2'ninkinden yüksek değil: A6 Adana depo, hızlı; A6 Adana depo, ucuz" in m and "A2'den pahalı 5 ağ, ucuz 1 ağ; berabere, yani ayırt edilemeyen 2 ağ" in m


def test_zayif_taban_yok_demez(kosu, kos):
    """Medyanda pahalı ama bir yolda ucuz ağ gizlenmez."""
    k = _beklenen(kosu)
    for ad in rapor.ZAYIF:
        _tl(k, ad, 60.0)
    _tl(k, "A6x_hiz", 49.0, 60.0, 61.0)
    kod, out, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    assert "medyanda A0'ınkinden düşük değil" in out
    assert "medyanda pahalı ama yoldan yola işaret değişiyor: A6 Adana depo, hızlı, bugünkü kural (3 yolun 2 tanesinde artı, 1 tanesinde eksi)" in out


def test_bedava_tesis(kosu, kos):
    """Bedava tesisli ağa hüküm berabere kuralıyla verilir: işaret yollarda dönüyorsa ya da fark %2'den azsa "pahalı" yazılmaz."""
    k = _beklenen(kosu)
    def gider(ad):
        z = k["kollar"][ad]["maliyet"]["ozet"]["0"]
        return (z["yillik_sabit_tl"] + z["yillik_acilis_tl"]) / 1e6
    # A2: 30,0 30,2 30,4
    for ad, fark in (("A3_hiz", (2.0, -1.0, 1.5)), ("A3_maliyet", (0.3, 0.2, 0.4)), ("A4_maliyet", (3.0, 3.1, 3.2)), ("A5_hiz", (3.0, 3.1, 3.2)), ("A6_maliyet", (-3.0, -3.1, -3.2))):
        _tl(k, ad, *(a + b + gider(ad) for a, b in zip((30.0, 30.2, 30.4), fark)))
    _kar(k, "A5_hiz", 0.5, 0.5, 0.5), _kar(k, "A6_maliyet", 0.0, 0.0, 0.0)
    kod, out, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    x = {ad: next(y for y in _bolum(out, "TESİSİN EN ÇOK BEDELİ").splitlines() if y.startswith(f"  {rapor.ad_(ad)}: tesis bugün")) for ad in rapor.TESISLI}
    assert "BERABERE: medyan +1,5 milyon TL (yollarda −1,0 … +2,0); yolların hepsinde aynı işaret değil" in x["A3_hiz"] and "pahalı" not in x["A3_hiz"]
    assert "BERABERE" in x["A3_maliyet"] and "%2'sinden az" in x["A3_maliyet"]
    assert "bedava olsa da A2'den 3,1 milyon TL pahalı (yollarda +3,0 … +3,2)" in x["A4_maliyet"]
    assert "bedava olsa da, satış etkisi üst sınırından sayılırken A2'den 2,6 milyon TL pahalı" in x["A5_hiz"]
    assert "başa baş gelmesi için" in x["A6_maliyet"] and "3,1 milyon TL (üst sınır) olmalıydı" in x["A6_maliyet"]


def test_bir_gun_siniri_yalniz_olumsuz(kosu, kos):
    """Bütün mağazalara 1 gün, az gün kazandıran ağın lehine kanıt değildir; tek yolda bile geçilse hüküm yazılmaz."""
    k = _beklenen(kosu)
    _kar(k, "bir_gun", 1.0, 11.0, 1.0)
    kod, out, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    m = _bolum(out, "BİR GÜN KAÇA")
    x = [x for x in m.splitlines() if "ulaşmanın brüt kâr farkı" in x]
    assert x and all("3 yolun 1 tanesinde bu paradan büyük. Bu, ağın lehine kanıt değildir" in y and "ağın kendisi ortalama 0," in y and "gün kazandırıyor, brüt kâr farkı" in y for y in x)
    assert "karşılardı" not in out and "hiçbir yolda karşılamıyor" not in "".join(x)


def test_karisik_isaretten_oran_cikmaz(kosu, kos):
    """Brüt kâr farkı yoldan yola işaret değiştiriyorsa medyanından ne oran ne "kaç katı" hesaplanır; değiştirmiyorsa hesaplanır."""
    k = _beklenen(kosu)
    a = kos(k, korunum=False)[1]
    _kar(k, "A5_hiz", 1.0, -2.0, 1.4)
    kod, b, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    def x(metin, bolum, bas):
        return next(y for y in _bolum(metin, bolum).splitlines() if y.startswith(f"  {rapor.ad_('A5_hiz')}{bas}"))
    a, b = ([x(m, "BİR GÜN KAÇA", "  "), x(m, "TESİSİN EN ÇOK BEDELİ", ": maliyet farkını"), x(m, "SATIŞ", ": ")] for m in (a, b))
    assert "yazılmaz" not in a[0] and "katı olmalıydı" in a[1] and "kadarı" in a[2]
    assert "3 yolun 2 tanesinde artı, 1 tanesinde eksi  yazılmaz: işaret değişiyor" in b[0]
    assert "kaç katı gerektiği söylenemez" in b[1] and "katı olmalıydı" not in b[1] and "medyanın kendisinden büyük" in b[2]


@pytest.mark.parametrize("yil, soz", [(((-9, 1, 9), (-20, 2, 20)), "3 koşunun hepsinde"), (((-0.1, 0, 0.1), (-20, 2, 20)), "3 koşunun 0 tanesinde")])
def test_yillarda_salinim(kosu, kosulmus, kos, yil, soz):
    """Aralık 2023'ten sonra büyüyorsa rapor öyle der, bir yıl bile dar kalıyorsa demez; neden yazılmaz."""
    k, h = _beklenen(kosu), json.loads((kosulmus / "hikaye.json").read_text(encoding="utf-8"))
    a0 = k["satis"]["A0"]["kimlik"]
    h["kal_brut_kar"] = {kimlik: {str(y): x["0"] + 1e6 * (y if kimlik != a0 else 0) for y in YOLLAR} for kimlik, x in h["kal_brut_kar"].items()}
    cok = {x["kimlik"] for x in k["satis"].values() if len(x["brut_kar_farki"]["yollar"]) == 3} - {a0}
    for x in k["satis"].values():
        if x["kimlik"] in cok:
            for d, z in zip(x["yil_brut_kar_farki"], yil):
                d["yollar"] = dict(zip(d["yollar"], [1e6 * t for t in z]))
    kod, out, err = kos(kur(k), h, korunum=False)
    assert kod == 0, err
    x = _cumle(out, "SATIŞ", "arasındaki aralık")
    assert re.sub(r"\d+ koşunun", "3 koşunun", x).startswith(f"  yolların en düşüğü ile en yükseği arasındaki aralık ayrı {soz} 2023'ten sonraki her yılda 2023'tekinden geniş"), x
    assert "2023 2,0" in x and "2. yıl (2025) 40,0" in x and "nedeni bu raporda ölçülmedi" in x


def test_gecikince_basabas_yolu(kosu, kos):
    """Gecikince kazanç bazı yollarda kalmıyorsa medyanın başabaşı tek başına yazılmaz."""
    k = _beklenen(kosu)
    _kar(k, "geciken", -1.0, -2.0, -3.0)
    a = kos(kur(k), korunum=False)[1]
    _kar(k, "geciken", -1.0, -2.0, -30.0)
    kod, b, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    soz = "KARARSIZ, tek başına yazılmaz: gecikme 3 yolun 0 tanesinde kârı artırıyor, 3 tanesinde azaltıyor; kazanç 1 yolda hiç kalmıyor"
    assert "KARARSIZ" not in a and "gelirse medyandan " in a and "diye okunmaz: işaret" not in a and _bolum(b, "TARİFE").count(soz) == 1 and _bolum(b, "KISILAMAYAN KAMYON").count(soz) == 2
    _kar(k, "geciken", -1.0, 2.0, -3.0)  # kazanç her yolda kalır ama gecikmenin işareti döner
    c = kos(kur(k), korunum=False)[1]
    assert c.count("KARARSIZ") == 3 and "2 tanesinde azaltıyor; kazanç her yolda kalıyor" in c and "3 yolun 1 tanesinde gecikme brüt kârı artırıyor görünüyor" in c


def test_gecikince_baska_olcumle(kosu, kos, kosulmus):
    """Kalan kazanç ve başabaşlar verilen satış ölçümünden, koşucunun formülleriyle."""
    k = kur(_beklenen(kosu))
    v = rapor.Veri(json.loads(json.dumps(k)), json.loads((kosulmus / "hikaye.json").read_text(encoding="utf-8")))
    assert rapor.gecikince(v, v.kar["geciken"])[1] == pytest.approx(k["parsiyel"]["gecikince_basabas"])
    kalan, b = rapor.gecikince(v, {0: -1e6, 1: -2e6, 2: -3e6})
    assert (kalan["medyan"], kalan["en_az"], kalan["en_cok"]) == pytest.approx((18e6, 17e6, 19e6))
    assert b["tarife_carpani"] == pytest.approx(1 + 18e6 / k["parsiyel"]["yeni_parsiyel_tl"])


@pytest.mark.parametrize("sapma, soz", [((1.0, 1.0, 1.03), "medyanında en çok %0,00 ayrılıyor, %1 eşiğinin altında; tek yolda en çok %3,00 (A5 Ankara depo, hızlı)"),
                                        ((1.03, 1.02, 0.94), "medyanında en çok %2,00 ayrılıyor, %1 eşiğinin üstünde; tek yolda en çok %6,00 (A5 Ankara depo, hızlı)")])
def test_sevk_medyan_ve_tek_yol(kosu, kos, sapma, soz):
    """Medyanı eşiğin altında kalan ağın tek yoldaki sapması gizlenmez."""
    k = _beklenen(kosu)
    for ad in KOLLAR:
        k["satis"][ad]["sevk_orani"] = {y: 1.0 for y in k["satis"][ad]["sevk_orani"]}
    k["satis"]["A5_hiz"]["sevk_orani"] = dict(zip(k["satis"]["A5_hiz"]["sevk_orani"], sapma))
    kod, out, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    assert soz in _bolum(out, "ANA TABLO")


def test_maliyette_kac_aday_pahali(kosu, kos):
    k = _beklenen(kosu)
    assert "yalnız maliyette, ikinci tesisli 8 adayın hepsi 3 yolun hepsinde A2'den pahalı; fark yollarda +10,00 … +10,00 milyon TL" in kos(k, korunum=False)[1]
    _tl(k, "A6_hiz", 40.0, 30.1, 40.4)
    assert "8 adayın 7 tanesi 3 yolun hepsinde A2'den pahalı; fark yollarda −0,10 … " in kos(kur(k), korunum=False)[1]


def test_kazanc_tesisten_mi(kosu, kos):
    """Cümle yalnız A0'dan net olarak ucuz çıkan ağları sayar; berabere kalan ağ onlara katılmaz. Yılın içinde dönen işaret sayılır."""
    k = _beklenen(kosu)
    assert "kararlılık demek değildir" not in kos(k, korunum=False)[1]
    _kar(k, "A6_hiz", 15.0, -15.0, 1.0)
    kod, out, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    x = _cumle(out, "NET", "tesisten değil")
    assert x.startswith("  net olarak A0'dan ucuz çıkan 7 ağın (") and "A6 Adana depo, hızlı" not in x and "Berabere kalan ağlar için bu net üstünden söylenemez" in x
    assert "yoldan yola işaret değiştiren ağ sayısı 1. yıl 1 ağ, 2. yıl 1 ağ (10 ağdan)" in out


def test_tarifede_donen_kazanc(kosu, kos):
    """Kazanç yeniden büyür ve A2 kamyona A0'dan çok harcarsa rapor ikisini aynı kazanç saymaz; hep küçülüyorsa bunu yazmaz."""
    k = _beklenen(kosu)
    t = k["duyarlilik"]["tarife"]
    for (c, x), fark in zip(t.items(), (10, 8, 6, 4, 5, 7, 9)):
        x["A0"] |= {"yillik_tl": 100e6, "kamyon_tl": 30e6}
        x["A2"] |= {"yillik_tl": (100 - fark) * 1e6, "kamyon_tl": 40e6 if c == "3" else 10e6}
    kod, a, err = kos(k, korunum=False)
    assert kod == 0, err
    assert "bu aynı kazanç değildir: × 1,75 tarifeye kadar 4,0 milyon TL'ye iniyor, sonra yeniden büyüyor. × 3 tarifede A2 kamyona 40,0 milyon TL harcıyor, A0 30,0" in a
    for x, fark in zip(t.values(), (10, 8, 6, 4, 3, 2, 1)):
        x["A2"]["yillik_tl"] = (100 - fark) * 1e6
    b = kos(k, korunum=False)[1]
    assert "aynı kazanç değildir" not in b and "(× 3) A0'dan hâlâ ucuz" in b


def test_hacimde_berabere_gizlenmez(kosu, kos):
    """Hiçbir hacimde ucuz olmayan ama eşiğin altına inen tesis yazılır; açık farkla ucuz olan ayrı yazılır."""
    k = _beklenen(kosu)
    h = k["duyarlilik"]["hacim"]
    for x in h.values():
        for ad, z in x.items():
            z["yillik_tl"] = 100e6 if ad in ("A0", "A2") else 110e6
    for c, a, b in zip(h, (105, 104, 103, 101), (103, 101, 99, 95)):
        h[c]["A3_hiz"]["yillik_tl"], h[c]["A3x_hiz"]["yillik_tl"] = a * 1e6, b * 1e6
    kod, out, err = kos(k, korunum=False)
    assert kod == 0, err
    x, y, z = (_cumle(out, "HACİM", s) for s in ("yüke göre kuralla, A3 ", "  A3 İzmir aktarma, hızlı, bugünkü kural: ", "yüke göre kuralla, A6 "))
    assert "hacimle azalıyor. Ölçülen hiçbir hacimde A2'den açık farkla ucuz değil; ilk berabere sayıldığı hacim 5 kat (+1,0 milyon TL" in x
    assert "A0'dan açık farkla ilk ucuz olduğu hacim 5 kat; ilk berabere sayıldığı hacim 2 kat" in y
    assert "berabere" not in z and "azalıyor" not in z


def test_kamyonu_ucuz_sehirler(capsys):
    """Dilim ortalamasında parsiyel ucuzken kamyonu ucuz kalan şehir adıyla yazılır; yoksa öyle denir."""
    dilim = [{"km_alt": 0, "km_ust": 150, "palet": 100, "kamyon_tl_palet": 600, "parsiyel_tl_palet": 900}, {"km_alt": 150, "km_ust": None, "palet": 200, "kamyon_tl_palet": 4000, "parsiyel_tl_palet": 2200}]
    sehir = [{"sehir": ad, "km": km, "palet": 50, "hep_kamyon_tl": 50 * tl} for ad, km, tl in (("İzmir", 400, 2100), ("Konya", 500, 6000), ("Bursa", 100, 950))]
    rapor._kamyonu_ucuz(sehir, dilim)
    x = capsys.readouterr().out
    assert "ucuz olan şehirler: İzmir\n" in x and "150 km'den uzak diliminin ortalaması İzmir" in x and "2.100 TL, tarife 2.200 TL. Dilimin paletinin %25,0 kadarı" in x
    rapor._kamyonu_ucuz(sehir[1:], dilim)
    assert "hiçbir şehirde ucuz değil" in capsys.readouterr().out


def test_tek_yol_farki_esigiyle(kosu, kos):
    """Tarifede öne geçen ağın farkı berabere eşiğinin altındaysa öyle yazılır."""
    k = _beklenen(kosu)
    t = k["duyarlilik"]["tarife"]
    for x in t.values():
        for ad, z in x.items():
            z["yillik_tl"] = {"A2": 100e6}.get(ad, 110e6)
    t["2.5"]["A4_hiz"]["yillik_tl"], t["3"]["A4_hiz"]["yillik_tl"] = 99e6, 90e6
    kod, out, err = kos(k, korunum=False)
    assert kod == 0, err
    m = _bolum(out, "TARİFE")
    assert re.search(r"× 2,5 tarifede A4 .*−1,0 milyon TL; fark %2'sinden az, berabere sayılır", m) and re.search(r"× 3 tarifede A4 .*−10,0 milyon TL; fark %2'sinden büyük", m)


def test_olcek_notu_kendi_tablosunda(kosu, kos):
    """Yalnız bir kontrol ağının adedi eşiği aşarsa ANA TABLO "üstünde" demez; not kontrolün kendi bölümündedir."""
    k = _beklenen(kosu)
    k["satis"]["A3x_maliyet"]["sevk_orani"]["0"] = 1.05
    kod, out, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    assert "eşiğinin altında" in _bolum(out, "ANA TABLO") and "orantılı düzeltildi" not in _bolum(out, "ANA TABLO")
    assert "orantılı düzeltildi (kalemleri düzeltilmemiştir): A3 İzmir aktarma, ucuz, bugünkü kural" in _bolum(out, "ZAYIF TABAN")
    for y in k["satis"]["A5_hiz"]["sevk_orani"]:
        k["satis"]["A5_hiz"]["sevk_orani"][y] = 0.95
    m = _bolum(kos(kur(k), korunum=False)[1], "ANA TABLO")
    assert "medyanında en çok %5,00 ayrılıyor, %1 eşiğinin üstünde" in m and "düzeltilmemiştir): A5 Ankara depo, hızlı" in m


def test_olculmemis_iddia_yok(kosu, kosulmus, kos):
    """Kiralık primin etkisi ölçümden yazılır; gürültünün nedeni ve deponun bütünüyle en iyi hali iddia edilmez."""
    h = json.loads((kosulmus / "hikaye.json").read_text(encoding="utf-8"))
    for i, x in enumerate(h["prim"].values()):
        x["tl"] = -12_000.0 * i
    kod, out, err = kos(kosu, h)
    assert kod == 0, err
    assert "ikinci tesisli 8 aday ağın yıllık maliyeti −84 ile 0 bin TL arasında değişirdi" in out and "0,04 milyon" not in _bolum(out, "VARSAYIMLAR")
    assert "kaymasından gelir" not in out and "satış etkisi bakımından en iyi halidir" in out


def test_kalan_sozu():
    d = topla.dagilim
    a, arti, eksi, karisik = (d(dict(enumerate(x))) for x in ((10, 11), (1, 2), (-1, -2), (-1, 2)))
    assert "hiçbirinde bitmiyor" in rapor._kalan(a, eksi, d({0: 9, 1: 9})) and "küçültmüyor" in rapor._kalan(a, arti, d({0: 11, 1: 13}))
    assert "işaret değiştiriyor" in rapor._kalan(a, karisik, d({0: 9, 1: 13})) and "bazı yollarda bitiyor" in rapor._kalan(a, eksi, karisik)
    assert rapor._kalan(a, eksi, eksi) == "kazanç bitiyor" and "önce de" in rapor._kalan(karisik, eksi, eksi)


def test_basabas_sozleri():
    """Kazanç kalmamışsa ya da hiç bitmiyorsa anlamsız sayı basılmaz."""
    assert [rapor._biter(x) for x in (0.622, -0.8, 1.3)] == ["%62,2", "kazanç kalmadığından sınır yok", "hepsi ödense de kazanç bitmez"]
    assert [rapor._biter(x, True) for x in (2.64, 0.4, None)] == ["× 2,64", *["kazanç kalmadığından sınır yok"] * 2]


def test_gun_kazandirmayan_ag(kosu, kos):
    kod, out, err = kos(_beklenen(kosu), korunum=False)
    assert kod == 0, err
    m = _bolum(out, "BİR GÜN KAÇA")
    assert re.search(r"  A3 İzmir aktarma, hızlı +0,00 .*gün kazandırmıyor", m) and f"A3 İzmir aktarma, hızlı: {rapor.GUN_KURALI} gün kazandırmıyor" in m


def test_gun_cizgisi_hesabi(oyuncak):
    """Tesisin sayılan günü değişince aktarmanın günleri değişir, deponunki değişmez; yol ve mağazalara uzaklık aynıdır."""
    v = _pencerede(_veri(oyuncak), *PENCERE["manset"])
    t = gun_cizgisi.tesisler(v)
    assert {x: (y["gun"], y["cizgi"], y["uzaklik"] > 0) for x, y in t.items()} == {"ANKARA": (1, 300, False), "IZMIR": (2, 300, True), "ADANA": (2, 800, False)}
    o = {(kol, gun): gun_cizgisi.ozet(gun_cizgisi.gunler(v, kol, gun)) for kol in ("A3_hiz", "A4_hiz", "A5_hiz", "A6_hiz") for gun in (None, 1, 2, 3)}
    assert o["A4_hiz", None] == o["A4_hiz", 1] and o["A4_hiz", 1]["erken"] > 0 == o["A4_hiz", 2]["erken"] == o["A4_hiz", 2]["kazanc"]
    assert o["A3_hiz", None] == o["A3_hiz", 2] and o["A3_hiz", 1]["erken"] > 0 == o["A3_hiz", 2]["erken"]
    assert all(o[kol, None] == o[kol, gun] for kol in ("A5_hiz", "A6_hiz") for gun in (1, 2, 3))
    # koşudaki bağlama tutulursa Ankara aktarmasından geçen mal geç kalabilir; hızlı atama hiçbir mağazayı geciktirmez
    a = gun_cizgisi.gunler(v, "A4_hiz")
    assert gun_cizgisi.ozet(gun_cizgisi.gunler(v, "A4_hiz", 3, a.tesis_id))["gec"] == o["A4_hiz", None]["bagli"] and not any(x["gec"] for x in o.values())
    x = a.gun_a0 - a.gun
    assert o["A4_hiz", None]["kazanc"] == pytest.approx(sum(x * a.repl) / sum(a.repl))


def test_gun_cizgisi_bolumu(kosu, kos, monkeypatch):
    """İzmir'in "gün kazandırmıyor" sözü her yerde veri setinin gün kuralıyla söylenir; öteki günle net hüküm yoktur, fiyat faturadan çıkar.
    Hesap koşuyu tutmuyorsa rapor basılmaz."""
    kod, out, err = kos(kosu)
    assert kod == 0, err
    m = _bolum(out, "BİR GÜN KAÇA").split("--- Gün çizgisi")[1]
    x = next(x for x in m.splitlines() if x.startswith("  A3 İzmir aktarma, hızlı, İzmir 1 gün sayılsa"))
    tl = topla.dagilim({y: z["yillik_tl"] - kosu["kollar"]["A2"]["maliyet"]["ozet"][y]["yillik_tl"] for y, z in kosu["kollar"]["A3_hiz"]["maliyet"]["ozet"].items()})["medyan"]
    assert f"A2'ye göre {rapor.im(tl)} milyon TL kalır" in x and "Satışı ölçülmedi: bu durumda İzmir için net hüküm yok" in x and "bir günün fiyatı" in x
    assert "depoları etkilemez: " in m and "arada 300 km çizgisi var" in m and "Koşu değildir" in m
    assert "çizgi kuş uçuşu 300 km'dir. Ankara tesisi 281 km ile 1 gün, İzmir tesisi 314 km ile 2 gün sayılır" in _bolum(out, "SINIRLAR")
    assert not [x for x in out.splitlines() if re.match(r"  A3 .*gün kazandırmıyor", x) and rapor.GUN_KURALI not in x]
    assert f"net hükmü {rapor.GUN_KURALI} geçerlidir" in _bolum(out, "NET")
    asil = gun_cizgisi.gunler
    monkeypatch.setattr(gun_cizgisi, "gunler", lambda *a: asil(*a).assign(gun=lambda y: y.gun + 1))
    kod, out, err = kos(kosu)
    assert kod == 1 and not out and "gün çizgisi hesabı" in err


def test_ankara_aktarma_varsayim_diye_yazilir(kosu, kos):
    kod, out, err = kos(kosu)
    assert kod == 0, err
    yer = [x.start() for x in re.finditer("Ankara aktarma", out)]
    assert len(yer) > 20 and all(out[i:].startswith("Ankara aktarma (bizim varsayımımız)") or "bizim varsayımımız" in out[out.rfind("\n", 0, i):out.find("\n", i)] for i in yer)


def test_demo_bolumu(kosu, kos):
    """Demonun her sonucu bir satırdır; satışı tek yolda koşanın hükmü yoktur, depoların kârı "en çok"tur."""
    k = _beklenen(kosu)
    kod, out, err = kos(k, korunum=False)
    assert kod == 0, err
    m = _bolum(out, "DEMO")
    satir = {tuple(x[:3]): x for x in (re.split(r"\s{2,}", y.strip()) for y in m.splitlines()) if len(x) == 18 and x[0] != "ağ"}
    assert len(satir) == 18 and rapor.KOSUL in m
    a2 = satir["yalnız Gebze", "yüke göre", "—"]
    assert a2[3:9] == ["30,2", "−20,0", rapor.s(k["demo"][0]["ort_gun"], 2), "0,0", "−20,0", "ucuz"]
    assert satir["Ankara depo", "yüke göre", "en hızlı"][6] == "en çok +1,4" and satir["Ankara aktarma (bizim varsayımımız)", "yüke göre", "en hızlı"][6] == "+1,4"
    tek = [x for x in satir.values() if x[11] == "yalnız yol 0"]
    assert tek and all(x[8] == x[10] == "yok" for x in tek) and all(x[8] != "yok" for x in satir.values() if x not in tek)
    for x in satir.values():  # her mağaza bir hanede
        assert sum(map(int, x[12:17])) == 10
        assert (x[17] == "—") == (x[0] == "yalnız Gebze")


# --- Sayılar -------------------------------------------------------------------------------------------------
def test_turkce_bicim(kosu, kos, am):
    assert [rapor.s(x, o) for x, o in ((1234567, 0), (0.545, 2), (-3.25, 1), (-0.001, 2), (None, 1), (float("nan"), 0))] == ["1.234.567", "0,55", "−3,3", "0,00", "—", "—"]
    assert [rapor.yd(0.01234), rapor.iyd(0.05), rapor.yd(-0.032), rapor.im(3.24e6), rapor.im(-240_000), rapor.im2(1e3)] == ["%1,2", "+%5,0", "−%3,2", "+3,2", "−0,24", "0,00"]
    kod, out, err = kos(kosu, am=am)
    assert kod == 0, err
    out = re.sub(r"\d{4}-\d\d-\d\d", "", out)
    assert not re.search(r"\d\.\d(?!\d\d)|-\d|\d%", out)
    assert all(GECERLI.fullmatch(x) for x in SAYI.findall(out))


def test_kalemler_toplami(kosu, kos):
    """Beş kalem toplamı vermezse, bir kol mal kaybederse, bir şehir düşerse ya da çapa tutmazsa rapor basılmaz."""
    def kalem(k):
        k["kollar"]["A5_hiz"]["maliyet"]["ozet"]["1"]["yillik_ana_hat_tl"] += 1000

    def mal(k):
        k["kollar"]["A4_hiz"]["maliyet"]["tesis"][1]["adet"] += 1

    def sehir(k):
        k["ayrinti"]["sehir"].pop()

    def capa(k):
        k["capa"]["yayimlanan"]["kamyon"] += 1

    def hukum(k):
        k["karsilastirma"]["A5_hiz"]["berabere"] = not k["karsilastirma"]["A5_hiz"]["berabere"]
    def tarife(k):
        k["duyarlilik"]["tarife"]["2"]["A0"]["yillik_tl"] += 1000

    def basabas(k):
        k["parsiyel"]["basabas"]["tarife_carpani"] += 0.01

    def yil(k):
        k["kalibrasyon"]["adaylar"]["A5_hiz"]["brut_kar_farki"] += 1000
    for boz, soz in ((yil, "kalibrasyonun kendi koşusunun"), (tarife, "tarifeye bakmaz"), (basabas, "başabaşlar"), (kalem, "beş kalem"), (mal, "aynı teslimatı"), (sehir, "şehir"), (capa, "yayımlanan"), (hukum, "hükümler")):
        k = copy.deepcopy(kosu)
        boz(k)
        kod, out, err = kos(k)
        assert kod == 1 and not out and soz in err, soz


def test_kiraliktan_oz_araca_kayan(kosu, kosulmus, kos):
    """A2'de yolu değişmeyen teslimatın bedeli de oynar; şehir toplamı ancak onunla tutar ve rapor onu yazar."""
    h = json.loads((kosulmus / "hikaye.json").read_text(encoding="utf-8"))
    assert h["manset"]["degismeyen"]["oynayan"] > 0
    kod, out, err = kos(kosu, h)
    assert kod == 0 and "yolu değişmeyen malın bedeli de biraz oynuyor" in out, err
    h["manset"]["degismeyen"]["tl"] = 0
    kod, out, err = kos(kosu, h)
    assert kod == 1 and not out and "yolu değişmeyenin" in err


def test_basabaslar(kosu, kos):
    """İki tarife başabaşı ayrı planlarla, iki kısılamayan kamyon payı ayrı tabanlarla anlatılır."""
    kod, out, err = kos(kosu)
    assert kod == 0, err
    t, k = _bolum(out, "TARİFE"), _bolum(out, "KISILAMAYAN KAMYON")
    assert "her tarifede yeniden karar verir" in t and "yeniden karar vermez" in t
    assert "BOŞALAN giderin payı" in k and "BUGÜNKÜ kamyon giderinin payı" in k


# --- Aynı mal --------------------------------------------------------------------------------------------
def _am_kar(am, ad, *yollar, devamli=0.8):
    """Aynı mal koşusunun farkı, milyon TL; iki yılda da aynı, `devamli` kadarı devamlı üründe."""
    for g, pay in (("toplam", 1.0), ("devamli", devamli), ("sezonluk", 1 - devamli)):
        d = topla.dagilim({str(y): 1e6 * x * pay for y, x in zip(YOLLAR, yollar, strict=True)})
        am["satis"][ad][g] |= {"brut_kar_farki": d, "yil_brut_kar_farki": [d, d]}


def _kal_kar(k, h, ad, *yollar):
    """Motorun kuralında 2023'ün farkı, milyon TL."""
    a0, kimlik = (h["kal_brut_kar"][k["satis"][x]["kimlik"]] for x in ("A0", ad))
    kimlik.update({str(y): a0[str(y)] + 1e6 * x for y, x in zip(YOLLAR, yollar, strict=True)})


@pytest.fixture
def h(kosulmus):
    h = json.loads((kosulmus / "hikaye.json").read_text(encoding="utf-8"))
    for x in h["kal_brut_kar"].values():
        x.update({str(y): x["0"] for y in YOLLAR})  # her koşuda bütün yollar
    return h


def _uc(kosu, h, am, ad, onceden, kal, ayni):
    k = _beklenen(kosu)
    _kar(k, ad, *onceden)
    _kal_kar(k, h, ad, *kal)
    _am_kar(am, ad, *ayni)
    return kur(k)


def test_ayni_mal_eski_ya_da_eksik(kosu, kos, am, tmp_path):
    """Başka kodla yazılmış ya da kaydı silinmiş ölçümle rapor basılmaz; dosya hiç yoksa bölüm bekler."""
    kod, out, err = kos(kosu, am=am | {"anahtar": "eski"})
    assert kod == 1 and not out and "ayni_mal.json eski" in err
    assert kos(kosu, am=am)[0] == 0
    kayit = next((tmp_path / "ayni_mal").rglob("bir_gun_motor_*_y2.json"))
    kayit.unlink()
    assert rapor.main(["--kosu", str(tmp_path / "kosu.json")]) == 1


def test_ayni_mal_bolumu(kosu, kos, am, h):
    """Sonradan eklendiği, nedeni, eşit tutulan ve iki yönlü sınırı yazılıdır; depo etkisi yalnız motorun kuralıyla ölçülen sütunlarda üst sınırdır."""
    kod, out, err = kos(_beklenen(kosu), h, korunum=False, am=am)
    assert kod == 0, err
    m = _bolum(out, "AYNI MAL")
    for soz in ("manşet koşusundan SONRA eklendi", "eklenme nedeni", "eşit tutulan: devamlı ürünlerin depo siparişleri", "sapma A2'nin lehinedir", "gecikmede sınırı: sapmanın yönü bilinmez", "\"hızlı teslim kârı düşürür\" diye OKUNMAZ", "2023 kalibrasyon yılıdır", "taşıma maliyeti o yılın değil", "daha doğru yapmaz", "Toplamının yönü bilinmez",
                "satış farkı üç ölçümde de sıfırdır, burada koşulmadılar: A1 Sınır; A3 İzmir", "motorun kuralı, 2023", "bütün dönemin toplamı ("):
        assert soz in m, soz
    tablo = {b[0]: b for bas, govde in _tablolar(re.sub("yazılmış ölçüm, ", "yazılmış A0'a göre, ", m)) if len(bas) == 5 for b in govde}
    for ad in ("A4_hiz", "A5_hiz", "A6_hiz"):  # üst sınır iki motor sütununda durur, aynı malda yazılmaz; aktarmada hiç yoktur
        assert [("üst sınır" in x) for x in tablo[rapor.ad_(ad)][1:]] == [ad != "A4_hiz"] * 2 + [False] * 2, ad
    satir = [x for x in m.splitlines() if x.startswith("  bütün mağazalara 1 günde") and re.search(r"\d  +(hepsi|devamlı|sezonluk)  |günde  +(hepsi|devamlı|sezonluk)  ", x)]
    assert len(satir) == 3


@pytest.mark.parametrize("onceden, kal, ayni, soz", [
    ((1, 2, 1.4), (1, 1, 1), (1, 1, 1), "üç ölçümün üçü de pahalı diyor"),
    ((1, 2, 1.4), (1, 1, 1), (12, 13, 14), ". önceden yazılmış ölçüm, 2023–2025: pahalı; motorun kuralı, 2023: pahalı; aynı mal, 2023–2025: ucuz. Üçü birlikte yazılır"),
    ((-1, 30, 1), (1, 1, 1), (1, 1, 1), "önceden yazılmış ölçüm, 2023–2025: berabere; motorun kuralı, 2023: pahalı; aynı mal, 2023–2025: pahalı"),
    ((-1, 30, 1), (5, 10, 15), (9, 10, 11), "üç ölçümün üçü de berabere diyor")])
def test_uc_olcumun_hukmu(kosu, kos, am, h, onceden, kal, ayni, soz):
    """Hüküm ancak üç ölçüm birleşince ortak yazılır; ayrılırsa üçü yan yana gelir."""
    k = _uc(kosu, h, am, "A5_hiz", onceden, kal, ayni)  # A5 A2'den 10 milyon TL pahalı
    kod, out, err = kos(k, h, korunum=False, am=am)
    assert kod == 0, err
    x = [x for x in _bolum(out, "AYNI MAL").splitlines() if soz in x]
    assert x and "A5 Ankara depo, hızlı" in x[0]
    ucuz = "ucuz" in soz
    assert ("ikinci tesisli 6 ağın hiçbiri, üç ölçümün hiçbirinde A2'den ucuz değil" in out) != ucuz and ("en az bir ölçümde A2'den ucuz çıkan ağ: A5 Ankara depo, hızlı (aynı mal" in out) == ucuz
    assert f"farklı 6 ağın {6 if 'üçü de pahalı' in soz else 5} tanesinde" in _bolum(out, "NET")  # A4 hızlı ile A5 hızlının 2023'ü tek koşudur


def test_gecikince_uc_olcum(kosu, kos, am, h):
    """Kararsız başabaşın yanına kararlı ölçümlerinki gelir; aynı mal zararı az gösterdiğinden tek başına yetmez."""
    k = _uc(kosu, h, am, "geciken", (-1, 2, -3), (-2, -3, -4), (-1, -1, -1))
    kod, a, err = kos(k, h, korunum=False, am=am)
    assert kod == 0, err
    m, t = _bolum(a, "AYNI MAL"), _bolum(a, "TARİFE")
    yeni = k["parsiyel"]["yeni_parsiyel_tl"]
    beklenen = [f"× {rapor.s(1 + x * 1e6 / yeni, 2)} ({ad})" for x, ad in ((17, "motorun kuralı, 2023"), (19, "aynı mal, 2023–2025"))]
    assert f"kazancın bittiği yer, yeni parsiyele geçen malın tarifesi: {', '.join(beklenen)}" in m and "başabaşı kararlı olan ölçüm 2 / 3" in m
    assert "KARARSIZ" in t and f"AYNI MAL bölümünde kararlı olan ölçümlerden {', '.join(beklenen)}" in t
    assert "medyanda 17,00 milyon TL, 3 yolun 3 tanesinde kazanç kalıyor" in m and "Üçünde de her yolda kazanç kalıyor" in m and "hayır, 3 yolun 1 tanesinde artı" in m
    assert "onun başabaşı iyimser olabilir; aynı malınkinde sapmanın yönü bilinmez" in m and m.count("hep bir gün geç gelirse kazancın bittiği yer") == 3 and m.count(" [tarife bugünkü kalırsa]\n") == 2 and "o yılın zararı sonrakilerden küçük olabilir" in t
    _kal_kar(k, h, "geciken", -2, 3, -4)
    b = _bolum(kos(k, h, korunum=False, am=am)[1], "AYNI MAL")
    assert "başabaş YAZILMAZ: yalnız aynı mal ölçümünde kararlı" in b
    _am_kar(am, "geciken", -1, -30, -1)
    c = kos(k, h, korunum=False, am=am)[1]
    assert "başabaş YAZILMAZ: hiçbir ölçümde kararlı değil" in c and "3 yolun 2 tanesinde kazanç kalıyor [tarife bugünkü kalırsa]. Medyan üçünde de artıdır, ama her yolda" in c and "üç ölçümden de yazılacak bir değer çıkmıyor" in _bolum(c, "TARİFE")


def test_uc_olcum_ozeti(kosu, kos, am, h):
    """Bütün ağlar önceden yazılmış ölçümde berabere, sonraki ikisinde pahalıysa özet öyle der ve berabereyi eşit saymaz."""
    k = _beklenen(kosu)
    aglar = [ad for ad in am["karsilastirma"] if ad != "A2"]
    for ad in aglar:
        _kar(k, ad, -1, 30, 1), _kal_kar(k, h, ad, 1, 1, 1), _am_kar(am, ad, -1, -1, -1)
    kod, out, err = kos(kur(k), h, korunum=False, am=am)
    assert kod == 0, err
    m = _bolum(out, "AYNI MAL")
    assert "Önceden yazılmış ölçümde 6 ağın hepsi berabere. Sonradan eklenen iki okumada: motorun kuralı, 2023: 6 ağın hepsi pahalı; aynı mal, 2023–2025: 6 ağın hepsi pahalı. Berabere \"eşit\" değil" in m
    assert m.count("AYNI ŞEYİ SÖYLEMİYOR") == 1 and "A3 İzmir aktarma, hızlı pahalı" in m and "her ağda 1 yolda; motorun kuralı, 2023: hiçbir ağda, hiçbir yolda" in m
    assert m.count("depolarda (A5, A6) tek havuz sayılan stok ters yöne iter") == 2 and m.count("aktarmalarda (A4) sonradan") == 2 and "satış yoldan yola oynuyor" in m and "o iki okumanın kendi hükmüdür" in m
    for ad in aglar:
        _kar(k, ad, 1, 1, 1)
    m = _bolum(kos(kur(k), h, korunum=False, am=am)[1], "AYNI MAL")
    assert "satış yoldan yola oynuyor" not in m and "kendi hükmüdür" not in m and "ayırt edilemedi" not in m
    assert "hiçbirinde AYNI MAL bölümündeki üç satış ölçümü aynı hükmü vermiyor" in _bolum(out, "NET")


def test_bugunku_kuralla_uc_olcum(kosu, kos, am, h):
    """Bugünkü kuralla kurulan hızlı ağ üç ölçümde de hüküm alır, satışı yüke göre kurulanınkidir; tek yolda koşanın hükmü yoktur,
    aynı malla koşulmayanın sayısı yazılmaz. Üst sınır yalnız iki motor sütunundadır."""
    k = _beklenen(kosu)  # A2: 30,0 30,2 30,4; ötekiler 40,0 40,2 40,4
    for ad in ("A4_hiz", "A5_hiz", "A4x_hiz", "A5x_hiz"):
        _kar(k, ad, -1, 30, 1), _kal_kar(k, h, ad, 2, 1, 3)
        if ad in am["satis"]:
            _am_kar(am, ad, -1, -2, -3)
    kod, out, err = kos(kur(k), h, korunum=False, am=am)
    assert kod == 0, err
    m = _bolum(out, "AYNI MAL").split("Bugünkü kuralla kurulan ağlar, üç ölçüm yan yana ---")[1].split("\n---")[0]
    x = {b[0]: b[1:] for b in (re.split(r"\s{2,}", a.strip()) for a in m.splitlines()) if len(b) > 6}
    for ad, ek in (("A4x_hiz", ""), ("A5x_hiz", "üst sınır; ")):
        assert x[rapor.ad_(ad)] == ["+10,00", f"+1,00 ({ek}−1,00 … +30,00; 2 artı, 1 eksi)", "+9,00 (−20,00 … +11,00; 2 artı, 1 eksi)", "berabere",
                                    f"+2,00 ({ek}+1,00 … +3,00; 3 artı, 0 eksi)", "+8,00 (+7,00 … +9,00; 3 artı, 0 eksi)", "pahalı",
                                    "−2,00 (−3,00 … −1,00; 0 artı, 3 eksi)", "+12,00 (+11,00 … +13,00; 3 artı, 0 eksi)", "pahalı"], ad
    tek = [ad for ad in rapor.ZAYIF if len(k["satis"][ad]["brut_kar_farki"]["yollar"]) == 1]
    assert tek and all(x[rapor.ad_(ad)].count("tek yol, hüküm yok") == 2 and x[rapor.ad_(ad)][-1] == "koşulmadı" for ad in tek)
    assert "berabere; motorun kuralı, 2023: pahalı; aynı mal, 2023–2025: pahalı" in m


def test_aynı_malda_eksi_farkin_nedeni(kosu, kos, am, monkeypatch):
    """Kayıt ne gösteriyorsa o: açık yolların çoğunda 2023'ün kazancını aşıyorsa stokla açıklanmaz ve olası neden ölçülmemiş diye yazılır; giren mal kayıttan hesaplanır."""
    def bolum():
        kod, out, err = kos(kosu, korunum=False, am=am)
        assert kod == 0, err
        return _bolum(out, "AYNI MAL").split("devamlı üründe ne oluyor")[1].split("\n---")[0]
    a = bolum()
    assert "ÖLÇÜLMEDİ" not in a and "açıklanmıyor" not in a and "okunamaz" not in a
    asil, satilan = rapor._kayitlar, -4e3  # yılda; bütün dönem 2,2 yıl

    def eksi(*x):
        k = asil(*x)
        for y in k["giren"]["A0"]:
            k["giren"]["bir_gun_motor"][y] = k["giren"]["A0"][y] + 2e4 * (y - 0.5)
            for g in ("toplam", "devamli", "sezonluk"):
                k["adet"]["bir_gun"]["kal"][g][y] = k["adet"]["A0"]["kal"][g][y] + 1e4 * y  # 2023'ün kazancı: 0, 10, 20 bin
        for ad, olcu, fark in (("bir_gun", "adet", satilan), ("bir_gun", "kayip", 1e4), ("bir_gun_motor", "kayip", -5e4)):
            for grup, z in k[olcu][ad]["hepsi"].items():
                for y in z:
                    z[y] = k[olcu]["A0"]["hepsi"][grup][y] + fark * (1 if grup == "devamli" else -1)
        return k
    monkeypatch.setattr(rapor, "_kayitlar", eksi)
    b = bolum()
    assert "açıklanmıyor" not in b and "ÖLÇÜLMEDİ" not in b  # açık yalnız bir yolda 2023'ün kazancını aşıyor
    assert b.count("hızın tek başına sonucu diye okunamaz") == 2 and "siparişi oynatılmayan sezonluk ürün ise her yolda daha çok" in b
    assert "depoya giren devamlı mal da değişiyor: A0'a göre +10,0 bin adet (medyan; 3 yolun 2 tanesinde artı, 1 tanesinde eksi); yollarda −10,0 … +30,0" in b
    satilan = -7e3
    c = bolum()
    assert "3 yolun 2 tanesinde bu miktar" in c and "öteki 1 yolda stoktan yeme dışlanamaz" in c and "önceki 181 günde" in c and "Bu ÖLÇÜLMEDİ" in c


def _motor(am, ayni, motor, devamli, option):
    _am_kar(am, "bir_gun", *ayni)
    _am_kar(am, "bir_gun_motor", *motor, devamli=devamli)
    am["devamli_option_farki"]["bir_gun_motor"] = {o: {str(y): [1e6 * x, 1e6 * x] for y, x in zip(YOLLAR, d)} for o, d in option.items()}


def test_oynamanin_nedeni_olcudugu_kadar(kosu, kos, am, h):
    """Neden, devamlının payı ve eşitlenince kalan sapma kadar yazılır; tek option sözü yolların çoğunda yarıyı bulursa."""
    k = _beklenen(kosu)

    def bolum(*a):
        _motor(am, *a)
        kod, out, err = kos(k, h, korunum=False, am=am)
        assert kod == 0, err
        return _bolum(out, "AYNI MAL").split("oynama nereden geliyor")[1]
    a = bolum((9, 10, 11), (-10, 10, 30), 0.9, {"X": (8, 8, 8), "Y": (1, -1, 7), "Z": (1, 1, 2)})
    assert "oynamanın %90,0 kadarı devamlı, %10,0 kadarı sezonluk" in a and "20,0 milyon TL'den 1,0 milyon TL'ye iniyor: öncekinin %5,0 kadarı" in a
    assert "oynamanın çoğu, teslim günü" in a and "son 56 günün satışıyla" in a and "tek option 3 yolun 2 tanesinde yarıyı buluyor. Fark çoğu yolda tek option'da toplanıyor" in a
    assert re.search(r"yol 0 +−10,00 +−9,00 +−1,00 +\+9,00 +\+8,02 +\+1,00 +%80,0 +%100,0", a)
    b = bolum((-3, 10, 23), (-10, 10, 30), 0.9, {"X": (8, 1, 1), "Y": (1, 1, 1), "Z": (1, 1, 1)})
    assert "oynamanın bir kısmı" in b and "kalanının nedeni ölçülmedi" in b and "genel olarak söylenemez, yalnız o yolda böyledir" in b
    for c in (bolum((9, 10, 11), (-10, 10, 30), 0.3, {"X": (0, 0, 0)}), bolum((-20, 10, 40), (-10, 10, 30), 0.9, {"X": (0, 0, 0)})):
        assert "GÖSTERMİYOR; nedeni yazılmaz" in c and "günün satışıyla düzeltir" not in c and "genel olarak söylenemez" in c
    assert "çıkıyor: öncekinin %150,0 kadarı" in c
    assert "aranacak neden yok" in bolum((9, 10, 11), (5, 5, 5), 0.9, {"X": (1, 1, 1)})


def test_ayni_mal_korunumu(kosu, kos, am):
    """Manşetin satışını vermeyen, grupları toplamayan, maliyeti ya da kaydı tutmayan ölçümle rapor basılmaz."""
    def motor(x):
        x["satis"]["bir_gun_motor"]["toplam"]["brut_kar"]["1"] += 1000

    def grup(x):
        x["satis"]["A4_hiz"]["devamli"]["yil_brut_kar_farki"][0]["yollar"]["1"] += 1000

    def option(x):
        x["devamli_option_farki"]["bir_gun_motor"]["X"]["2"][0] += 1000

    def maliyet(x):
        x["karsilastirma"]["A6_hiz"]["maliyet_farki"]["yollar"]["0"] += 1000

    def hukum(x):
        x["karsilastirma"]["A6_hiz"]["berabere"] = not x["karsilastirma"]["A6_hiz"]["berabere"]

    def kayit(x):
        x["satis"]["geciken"]["sezonluk"]["brut_kar"]["0"] += 1000

    def imza(x):
        x["satis"]["A6_maliyet"]["toplam"]["imza"] = "baska"

    def denetim(x):
        x["denetim"]["satis_kaydiyla_ayni"].pop()

    def siparis(x):
        x["surekli_siparis"]["1"]["adet"] += 1

    def es(x):
        x["satis"]["A5_hiz"]["toplam"]["brut_kar_farki"]["yollar"]["1"] += 1000
    for boz, soz in ((motor, "motorun kuralıyla"), (grup, "sezonluk toplamı verir"), (option, "option'lar devamlıyı verir"), (maliyet, "maliyet farkları"), (hukum, "hükümler yeniden"),
                     (kayit, "kayıtlar manşet penceresinde"), (imza, "istenen yolun"), (denetim, "saklanan satış kaydıyla"), (siparis, "istenen yolun"), (es, "bugünkü kuralla kurulan ağlar")):
        x = copy.deepcopy(am)
        boz(x)
        kod, out, err = kos(kosu, am=x)
        assert kod == 1 and not out and soz in err, soz


def test_pazartesi(kosu, kos):
    kod, out, err = kos(kosu)
    assert kod == 0, err
    m = _bolum(out, "PAZARTESİ")
    assert "K5 birleşik yöntem" in m and "Rota tanımıyla geç" in m and "baştan kapanmıştı" in m and "105 pazartesi" in m
    alinti = '"birleştirmeden sonra araçta ve parsiyelde aranacak büyük bir para kalmıyor, en azından bu tarifeyle"'
    assert f"{alinti}. Bu seçenek o dizide denenmemişti" in m and "bu ölçümle çelişiyor" in m and "sınırı aynı yılın pazartesilerinde seçilmiş" in m
    x = kosu["pazartesi"]["kal"]["K5_830"]["yollar"]["0"]
    x["donem_tl"] = 1.01 * min(y["yollar"]["0"]["donem_tl"] for ad, y in kosu["pazartesi"]["kal"].items() if ad.startswith("K5"))
    kod, out, err = kos(kosu)
    assert kod == 0, err
    m = _bolum(out, "PAZARTESİ")
    assert f"{alinti}. Bulunan fark %2'den az, cümle bu ölçümle çelişmiyor" in m and "çelişiyor" not in m


def test_sayi_denetimi(kosu, kos, tmp_path, capsys, monkeypatch):
    """Raporda olmayan sayı yakalanır; yazı dizini henüz yoksa denetim uyarıp 0 döner."""
    assert sayi_denetimi.YAZI_DIZINI.as_posix().endswith("site/src/content/yazi/depo-lojistik/ag-tasarimi")
    kod, out, err = kos(kosu)
    assert kod == 0, err
    yazi, metin = tmp_path / "yazi", tmp_path / "rapor.txt"
    yazi.mkdir()
    metin.write_text(out, encoding="utf-8")
    argv = ["--yazi", str(yazi), "--rapor", str(metin)]
    (yazi / "a.mdx").write_text("Şehirler 830 km'nin içinde.\n", encoding="utf-8")
    assert sayi_denetimi.main(argv) == 0
    (yazi / "a.mdx").write_text("Şehirler 987.654 km'nin içinde.\n", encoding="utf-8")
    assert sayi_denetimi.main(argv) == 1
    capsys.readouterr()
    monkeypatch.setattr(sayi_denetimi, "YAZI_DIZINI", tmp_path / "yok")
    assert sayi_denetimi.main([]) == 0 and "yazı yok" in capsys.readouterr().err

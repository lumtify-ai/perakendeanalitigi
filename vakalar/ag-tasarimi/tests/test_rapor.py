"""Rapor (`rapor.py`): oyuncak ağda koşulan bütün blokların üstünde biçim, tazelik, koşullu kazanç cümleleri ve hükümler. Testler
koşunun sayılarını elle değiştirir; `kur` türeyen alanları koşucunun kurallarıyla yeniden kurar."""

import copy
import dataclasses
import json
import re
from types import SimpleNamespace

import pandas as pd
import pytest
from perakende_analitik.sayi_denetimi import GECERLI, SAYI

import rapor
import sayi_denetimi
from ag_opt import hikaye, kosucu, olcu, tasima, topla
from ag_opt import sabitler as s
from ag_opt.kollar import ADAYLAR, KOLLAR
from oyuncak import _YUK, SONRA, teslimat_tablosu
from test_kosucu import uydurma_satis

BOLUMLER = ["KEŞİF", "LUMODA", "VARSAYIMLAR", "KALİBRASYON", "ANA TABLO", "SATIŞ", "NET", "BİR GÜN KAÇA", "YOLLAR", "YILLAR", "HAFTALAR", "ZAYIF TABAN", "ÇOKLU TESİS",
            "GERİYE BAKINCA", "GEÇ KALMA", "TARİFE", "HACİM", "KISILAMAYAN KAMYON", "TESİSİN EN ÇOK BEDELİ", "PAZARTESİ", "SAHNE", "DEMO", "SINIRLAR", "KORUNUM"]
PENCERE = {"kal": ("2023-01-02", "2023-01-15"), "manset": ("2023-03-06", "2025-03-02")}  # manşet iki 52 haftadır
YOLLAR = (0, 1, 2)


def _veri(oyuncak):
    """Oyuncak ağ; manşetin iki yılında da iki haftalık mal."""
    yuk = {g: x for g, x in _YUK.items() if g < SONRA}
    for bas in (SONRA, SONRA + pd.Timedelta(364, "D")):
        for g, x in list(yuk.items())[:4]:
            yuk[bas + (g - pd.Timestamp("2023-01-02"))] = x | {"M009": 5}
    t = oyuncak.tablolar
    return dataclasses.replace(oyuncak, tablolar=t | {"teslimat": teslimat_tablosu(yuk, t["mesafe"])})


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
    m.undo()
    return k.dizin


@pytest.fixture
def kosu(kosulmus, monkeypatch):
    """`kosu.json`'un değiştirilebilir kopyası; anahtarlar oyuncak koşununkidir."""
    asil = kosucu.anahtarlar
    monkeypatch.setattr(kosucu, "anahtarlar", lambda veri_kimligi=None: asil("x"))
    return copy.deepcopy(json.loads((kosulmus / "kosu.json").read_text(encoding="utf-8")))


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


@pytest.fixture
def kos(kosulmus, tmp_path, capsys, monkeypatch):
    """`kosu`'yu yazıp raporu koşar. `korunum=False`: elle bozulan toplamlar sorulmaz."""
    def _kos(k, h=None, korunum=True):
        h = h or json.loads((kosulmus / "hikaye.json").read_text(encoding="utf-8"))
        (tmp_path / "kosu.json").write_text(json.dumps(k), encoding="utf-8")
        (tmp_path / "hikaye.json").write_text(json.dumps(h), encoding="utf-8")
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
def test_butun_bolumler(kosu, kos):
    kod, out, err = kos(kosu)
    assert kod == 0, err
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
def test_kosul_soylenmeden_kazanc_yok(kosu, kos):
    """A0'a göre fark ya da parsiyel kazancı yazan her cümle parsiyelin gününü ve tarifesini koşul olarak söyler (biri o cümlede
    değişiyorsa ötekini); böyle bir sütunu olan tablonun başlığından önceki satırlar söyler. Depoların satış etkisi "en çok"tur."""
    kod, out, err = kos(_beklenen(kosu), korunum=False)
    assert kod == 0, err
    kosul = re.compile(r"söz verdiği gün var|tarife(si)? bugünkü kalırsa")
    duz = [x for x in out.splitlines() if x.startswith("  ") and not re.search(r"\S {2,}\S", x.strip())]
    cumle = [x for x in duz if re.search(r"A0'a göre [+−]\d|yılda [\d,]+ milyon TL kazandırıyor|tarifede biter|kazancı? biter|ucuz görünüyor", x)]
    assert len(cumle) >= 15
    assert not [x for x in cumle if not kosul.search(x)]
    for ad in ("ANA TABLO", "NET", "YOLLAR", "YILLAR", "ÇOKLU TESİS"):
        assert rapor.KOSUL in _bolum(out, ad), ad
    depo = [x for x in duz if re.match(r"  (A5|A6|Ankara depo|Adana depo).*brüt kâr", x)]
    assert depo and not [x for x in depo if "en çok" not in x and "brüt kâr farkı 0 (" not in x]
    assert [x for x in duz if re.match(r"  A5 .*brüt kâr farkı en çok \+", x)] and [x for x in duz if re.match(r"  A4 .*brüt kâr farkı \+", x)]
    for bas, govde in _tablolar(out):
        i = [j for j, h in enumerate(bas) if h == "brüt kâr farkı"]
        for b in govde:
            if i and re.match(r"A[56]", b[0]) and len(b) == len(bas):
                assert "en çok" in b[i[0]] or b[i[0]] == "0,00", b


def test_satis_farki_yayilimiyla_yazilir(kosu, kos):
    """Cümlede brüt kâr farkı medyanıyla yazılıyorsa en azı, en çoğu ve işaret sayısı yanındadır; tek yolda koşan öyle söyler."""
    kod, out, err = kos(_beklenen(kosu), korunum=False)
    assert kod == 0, err
    cumle = [x for x in out.splitlines() if re.search(r"brüt kâr farkı (en çok )?[+−]\d", x)]
    assert len(cumle) >= 6
    assert not [x for x in cumle if not ("yolun" in x and "arasında" in x or "yalnız yol 0" in x)]
    assert any("+1,4 milyon TL (medyan; yollarda +1,0 ile +2,0 arasında, 3 yolun 3 tanesinde artı)" in x for x in cumle)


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
    assert "BERABERE (fark yalnız Gebze'nin %2'sinden az)" in satir("A3_hiz")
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
    assert "bile karşılamıyor" in a or "karşılardı" in a
    assert re.search(r"A5 .*getirisi fiyatını hiçbir yolda karşılamıyor", a) and "milyon TL kazandırıyor" in a
    _kar(k, "A5_hiz", 30.0, 31.0, 32.0), _tl(k, "A2", 60.0, 60.2, 60.4)
    kod, b, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    assert re.search(r"A5 .*getirisi fiyatını her yolda karşılıyor", b) and "milyon TL kazandırıyor" not in b


def test_zayif_taban_tuzagi(kosu, kos):
    """Bugünkü kuralla A0'dan ucuz görünen tesis, düzeltilmiş tek depoyla da karşılaştırılır; malının yolu ve günü değişen şehirler
    adıyla yazılır. Satışı tek yoldadır, hükmü yoktur."""
    k = _beklenen(kosu)
    _tl(k, "A3x_maliyet", 48.0, 48.2, 48.4)
    kod, out, err = kos(kur(k), korunum=False)
    assert kod == 0, err
    [x] = [x for x in _bolum(out, "ZAYIF TABAN").splitlines() if "tuzak: A3 İzmir aktarma, ucuz, bugünkü kural" in x]
    assert "3 yolun hepsinde ucuz görünüyor (−2,0 milyon TL)" in x and "(A2) göre +18,0 milyon TL" in x and "yalnız yol 0" in x
    assert "Kayseri 2 günden 3 güne" in out and "bugünkü kuralla hiçbir tesis" not in out


def test_basabas_sozleri():
    """Kazanç kalmamışsa ya da hiç bitmiyorsa anlamsız sayı basılmaz."""
    assert [rapor._biter(x) for x in (0.622, -0.8, 1.3)] == ["%62,2", "kazanç kalmadığından sınır yok", "hepsi ödense de kazanç bitmez"]
    assert [rapor._biter(x, True) for x in (2.64, 0.4, None)] == ["× 2,64", *["kazanç kalmadığından sınır yok"] * 2]


def test_gun_kazandirmayan_ag(kosu, kos):
    kod, out, err = kos(_beklenen(kosu), korunum=False)
    assert kod == 0, err
    m = _bolum(out, "BİR GÜN KAÇA")
    assert re.search(r"  A3 İzmir aktarma, hızlı +0,00 .*gün kazandırmıyor", m) and re.search(r"A3 İzmir aktarma, hızlı: gün kazandırmıyor", m)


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
def test_turkce_bicim(kosu, kos):
    assert [rapor.s(x, o) for x, o in ((1234567, 0), (0.545, 2), (-3.25, 1), (-0.001, 2), (None, 1), (float("nan"), 0))] == ["1.234.567", "0,55", "−3,3", "0,00", "—", "—"]
    assert [rapor.yd(0.01234), rapor.iyd(0.05), rapor.yd(-0.032), rapor.im(3.24e6), rapor.im(-240_000), rapor.im2(1e3)] == ["%1,2", "+%5,0", "−%3,2", "+3,2", "−0,24", "0,00"]
    kod, out, err = kos(kosu)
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
    for boz, soz in ((kalem, "beş kalem"), (mal, "aynı teslimatı"), (sehir, "şehir"), (capa, "yayımlanan"), (hukum, "hükümler")):
        k = copy.deepcopy(kosu)
        boz(k)
        kod, out, err = kos(k)
        assert kod == 1 and not out and soz in err, soz


def test_basabaslar(kosu, kos):
    """İki tarife başabaşı ayrı planlarla, iki kısılamayan kamyon payı ayrı tabanlarla anlatılır."""
    kod, out, err = kos(kosu)
    assert kod == 0, err
    t, k = _bolum(out, "TARİFE"), _bolum(out, "KISILAMAYAN KAMYON")
    assert "her tarifede yeniden karar verir" in t and "yeniden karar vermez" in t
    assert "BOŞALAN giderin payı" in k and "BUGÜNKÜ kamyon giderinin payı" in k


def test_pazartesi(kosu, kos):
    kod, out, err = kos(kosu)
    assert kod == 0, err
    m = _bolum(out, "PAZARTESİ")
    assert "K5 birleşik yöntem" in m and "Rota tanımıyla geç" in m and "baştan kapanmıştı" in m and "105 pazartesi" in m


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

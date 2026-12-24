"""Rapor (`rapor.py`): oyuncak depoda koşulan bütün blokların üstünde biçim, tazelik, kazanç satırları ve seçim kuralları.
Testler koşunun sayılarını elle değiştirir; `_yaz` türeyen alanları (yıl, manşet) yeniden kurar."""

import copy
import json
import re
import statistics

import pytest
from perakende_analitik.sayi_denetimi import GECERLI, SAYI
from sahte_kosu import kosulmus, uzun_veri  # noqa: F401  (fikstürler)

import rapor
import sayi_denetimi
from yerlesim_opt import kosucu, olcu
from yerlesim_opt import sabitler as sb

BOLUMLER = ["KEŞİF", "LUMODA", "BİR GÖZÜN BEDELİ", "PARAMETRELER", "KALİBRASYON", "ANA TABLO", "YOLLAR", "MANŞET", "YILLAR", "Y1–Y5", "MESAFE Mİ YÜKSEKLİK Mİ",
            "KARŞILAŞTIRMA KOLLARI", "TAŞIMA DUYARLILIĞI", "TAŞIMA GECELERİ", "KORİDOR", "DOLUM", "VARDİYA SONRASI ÇALIŞMA", "HANGİSİ ÖNCE", "SAHNE", "DEMO", "SINIRLAR", "KORUNUM"]
GEC = "kesimi_kacan_magaza"


@pytest.fixture
def kosu(kosulmus, monkeypatch):  # noqa: F811
    """`kosu.json`'un değiştirilebilir kopyası; anahtarlar ve yayımlanan saatler oyuncak koşununkidir."""
    asil = kosucu.anahtarlar
    monkeypatch.setattr(kosucu, "anahtarlar", lambda veri_kimligi=None: asil("x"))
    k = json.loads((kosulmus / "kosu.json").read_text(encoding="utf-8"))
    monkeypatch.setattr(sb, "YAYIMLANAN_SAAT", {y: round(statistics.median(x["toplayici_saat"] for x in k["kollar"][y]["Y0"]["kirilim"].values())) for y in sb.YONTEMLER})
    return copy.deepcopy(k)


@pytest.fixture
def kos(kosulmus, tmp_path, capsys):  # noqa: F811
    def _kos(k, demo=None):
        for y, kollar in k["kollar"].items():
            for x in kollar.values():
                for yil in x["yillar"].values():  # oyuncak pencere tek yıldadır
                    yil["kirilim"] = x["kirilim"]
            kol, gecen = olcu.manset_kolu({ad: rapor.Olcum(x).sonuc for ad, x in kollar.items()})
            k["manset"][y] |= {"kol": kol, "gecen": gecen}
        (tmp_path / "kosu.json").write_text(json.dumps(k), encoding="utf-8")
        (tmp_path / "demo.json").write_text(json.dumps(demo) if demo else (kosulmus / "demo.json").read_text(encoding="utf-8"), encoding="utf-8")
        kod = rapor.main(["--kosu", str(tmp_path / "kosu.json")])
        c = capsys.readouterr()
        return kod, c.out, c.err
    return _kos


def _bolum(metin, ad):
    m = re.search(rf"=== {ad} ===\n(.*?)(?=\n=== |\Z)", metin, re.S)
    assert m, ad
    return m.group(1)


def _gec(k, y, ad, fark):
    """Kolun her yoldaki geç mağaza sayısını Lumoda'nınkinden `fark` kadar uzağa koyar."""
    for yol, x in k["kollar"][y][ad]["kirilim"].items():
        x[GEC] = k["kollar"][y]["Y0"]["kirilim"][yol][GEC] + fark
        x["kesimi_kacan_online"] = k["kollar"][y]["Y0"]["kirilim"][yol]["kesimi_kacan_online"]


def test_butun_bolumler(kosu, kos):
    kod, out, err = kos(kosu)
    assert kod == 0, err
    assert re.findall(r"^=== (.*) ===$", out, re.M) == BOLUMLER
    assert not re.search(r"\bnan\b|None|\{|\}", out)


def test_gecen_kol_yoksa_rapor(kosu, kos):
    """Bir yöntemde koşulu geçen kol yoksa bölüm bunu söyler, paylar Y4'ü anlatır; öbür yöntem etkilenmez."""
    for ad in sb.KOL_SIRASI[1:]:
        _gec(kosu, "T", ad, 1)
        _gec(kosu, "D", ad, 0)
    kod, out, err = kos(kosu)
    assert kod == 0, err
    t, d = _bolum(out, "MANŞET").split("--- D, dolu araba ---")
    assert "bu koşulla kazanç yok" in t and "manşet kolu:" not in t and "manşet farkı" not in t
    assert "bu koşulla kazanç yok" not in d and "D manşet kolu:" in d
    assert "koşul 0/5 yolda tutuyor; geç mağaza aşımı yol 0'da +1, yol 1'de +1, yol 2'de +1, yol 3'te +1, yol 4'te +1" in out
    assert "T, Y4 Arada da taşı − Lumoda" in _bolum(out, "TAŞIMA DUYARLILIĞI")


def test_manset_en_az_saatli_gecen(kosu, kos):
    """En az saatli kol geç kaldığı için giremez; sıra toplam saatledir, karşılaştırma kolu aday değildir."""
    kollar = kosu["kollar"]["T"]
    for ad, eksi in (("Y1", 5), ("Y2", 9), ("Y3", 7), ("Y4", 6), ("Y5", 4), ("bilen", 20), ("tasimasiz", 0), ("yalniz_seviye", 0)):
        _gec(kosu, "T", ad, int(ad == "Y2"))
        for yol, x in kollar[ad]["kirilim"].items():
            hedef = kollar["Y0"]["kirilim"][yol]["toplayici_saat"] + kollar["Y0"]["tasima_saat"] - kollar[ad]["tasima_saat"] - eksi
            f = hedef - x["toplayici_saat"]
            for alan in ("toplayici_saat", "sikisiksiz_saat", "yurume_saat", "saat_online"):
                x[alan] += f
    kod, out, err = kos(kosu)
    assert kod == 0, err
    m = _bolum(out, "MANŞET")
    assert "T manşet kolu: Y3 Değeni taşı" in m and "T manşet farkı: −7 saat" in m
    assert "az olandan: Y3 Değeni taşı, Y4 Arada da taşı, Y1 Yakın, Y5 Birlikte" in m


FARK = re.compile(r"[+−]?[\d.]+ saat \([+−]?%|tabana göre [+−]?%")


def test_tasimasiz_kazanc_yazilmaz(kosu, kos):
    """Yüzdesiyle yazılan her saat farkının satırında, fark sütunu olan her tabloda taşıma da vardır."""
    kod, out, err = kos(kosu)
    assert kod == 0, err
    satirlar = [x for x in out.splitlines() if FARK.search(x)]
    assert len(satirlar) > 60 and all("taşıma " in x for x in satirlar)
    basliklar = [x for x in (re.split(r"\s{2,}", x.strip()) for x in out.splitlines())
                 if len(x) > 3 and any(a.startswith(("fark saat", "toplam fark", "Lumoda'nın yüzdesi")) for a in x)]
    assert len(basliklar) > 20 and all(any("taşıma" in a for a in x) for x in basliklar), basliklar


def test_t_ve_d_toplanmaz(kosu, kos):
    """İki yöntemin kazancı hiçbir satırda toplanmaz: T'nin ve D'nin manşet farklarının toplamı raporda yoktur, ve iki yöntemi
    birlikte anan kazanç satırı yalnız aynı tabandan ölçülen HANGİSİ ÖNCE'dedir."""
    for y, f in (("T", 1234.0), ("D", 777.0)):
        for ad in sb.KOL_SIRASI[1:]:
            _gec(kosu, y, ad, 0)
            for x in kosu["kollar"][y][ad]["kirilim"].values():
                for alan in ("toplayici_saat", "sikisiksiz_saat", "yurume_saat", "saat_online"):
                    x[alan] -= f
    kod, out, err = kos(kosu)
    assert kod == 0, err
    v = rapor.Veri(kosu, {})
    farklar = {y: rapor.saat_farki(v.o[y][v.kol[y]], v.o[y]["Y0"]) for y in sb.YONTEMLER}
    toplam = statistics.median(farklar["T"][i] + farklar["D"][i] for i in sb.YOLLAR)
    assert rapor.isaretli(rapor.orta(farklar["T"])) in out and rapor.isaretli(rapor.orta(farklar["D"])) in out
    for x in (toplam, sum(map(rapor.orta, farklar.values()))):
        assert not re.search(rf"(?<![\d.]){re.escape(rapor.s(abs(x)))}(?![\d.,])", out)
    disi = out.replace(_bolum(out, "HANGİSİ ÖNCE"), "")
    assert not [x for x in disi.splitlines() if FARK.search(x) and "tek tek" in x and "dolu araba" in x]
    assert "birbirine eklenmez" in _bolum(out, "HANGİSİ ÖNCE")


def test_fark_yol_basina_eslenir(kosu, kos):
    """Fark önce yol içinde alınır, sonra medyanı: medyanların farkı değildir."""
    for yol, ek in zip("01234", (0.0, 100.0, 200.0, 300.0, 400.0)):
        for ad, x in kosu["kollar"]["D"].items():
            e = ek + (0 if ad == "Y0" else {"0": -900.0, "1": -10.0, "2": -20.0, "3": -30.0, "4": -40.0}[yol])
            for alan in ("toplayici_saat", "sikisiksiz_saat", "yurume_saat", "saat_online"):
                x["kirilim"][yol][alan] += 5000 + e
    kosu["demo"]["saatler_toplami"] += 5000
    sb.YAYIMLANAN_SAAT["D"] = round(statistics.median(x["toplayici_saat"] for x in kosu["kollar"]["D"]["Y0"]["kirilim"].values()))
    kod, out, err = kos(kosu)
    assert kod == 0, err
    v = rapor.Veri(kosu, {})
    o, y0 = v.o["D"]["Y1"], v.o["D"]["Y0"]
    f = rapor.saat_farki(o, y0)
    assert abs(rapor.orta(f) - (rapor.orta(o.toplam()) - rapor.orta(y0.toplam()))) > 5
    assert f"D, Y1 Yakın: Lumoda'dan fark {rapor.isaretli(rapor.orta(f))} saat" in _bolum(out, "ANA TABLO")


def test_eski_kosu_reddedilir(kosu, kos, kosulmus, tmp_path, capsys):  # noqa: F811
    """Yok, başka kodla ya da veriyle yazılmış girdide stdout boş, çıkış 1."""
    assert rapor.main(["--kosu", str(tmp_path / "yok.json")]) == 1
    c = capsys.readouterr()
    assert not c.out and "yok" in c.err
    for boz in (lambda k: k["anahtarlar"].update(olcum="eski"), lambda k: k["anahtarlar"].update(veri="eski"), lambda k: k.update(anahtar="eski"),
                lambda k: k["arama"].update(anahtar="eski"), lambda k: k["kalibrasyon"].update(anahtar="eski"), lambda k: k["sahne"].pop("gun"), lambda k: k.pop("anahtar")):
        k = copy.deepcopy(kosu)
        boz(k)
        kod, out, err = kos(k)
        assert kod == 1 and not out and err
    assert kos(kosu)[0] == 0
    # demo.json da koşunun anahtarını taşır
    demo = json.loads((kosulmus / "demo.json").read_text(encoding="utf-8"))
    for eski in (demo | {"anahtar": "eski"}, {a: x for a, x in demo.items() if a != "anahtar"}):
        kod, out, err = kos(kosu, eski)
        assert kod == 1 and not out and "demo" in err


def test_korunum_dusunce_rapor_yok(kosu, kos, kosulmus):  # noqa: F811
    """Her korunum gerçekten ısırır: sayı bozulunca stdout boş, mesaj hangi korunumun düştüğünü söyler."""
    def bozuk(ad, boz, demo=None):
        k = copy.deepcopy(kosu)
        boz(k)
        kod, out, err = kos(k, demo)
        assert kod == 1 and not out and "korunum bozuldu" in err and ad in err, (ad, err)
    bozuk("yayımlanan sayılarıdır", lambda k: [x.update(toplayici_saat=x["toplayici_saat"] + 2) for x in k["kollar"]["T"]["Y0"]["kirilim"].values()])
    bozuk("satırları toplandı", lambda k: k["kollar"]["D"]["Y3"]["kirilim"]["2"].update(satir=1))
    bozuk("sıkışıksız saate", lambda k: k["kollar"]["D"]["Y3"]["kirilim"]["2"].update(yurume_saat=1.0))
    bozuk("taşıma saati gecelerin", lambda k: k["kollar"]["D"]["Y3"].update(tasima_saat=1.0))
    bozuk("kuralla yeniden bulunur", lambda k: k["kalibrasyon"]["secilen"]["T"].update(alfa=0.77))
    bozuk("saydığı taşıma", lambda k: k["kollar"]["T"]["Y4"].update(karar_saat=0.0))
    bozuk("dolum sayısı", lambda k: k["kollar"]["T"]["Y4"]["dolum"].update(dolum=-1))
    bozuk("geçiş gecesinde taşınan", lambda k: k["kollar"]["T"]["Y4"]["gecis"].update(tasinan=-1))
    bozuk("göz sayısı", lambda k: k["depo"].update(seviyede_goz=1))
    bozuk("gün gün saatler", lambda k: k["demo"].update(saatler_toplami=1.0))
    demo = json.loads((kosulmus / "demo.json").read_text(encoding="utf-8"))
    demo["kollar"]["T"]["Y1"]["turlar"].pop()
    bozuk("demo dosyasındaki", lambda k: None, demo)


def test_turkce_bicim(kosu, kos):
    assert [rapor.s(x, o) for x, o in ((1234567, 0), (0.55, 2), (-3.25, 1), (-0.04, 1), (2.5, 0), (None, 0), (float("nan"), 1))] == ["1.234.567", "0,55", "−3,3", "0,0", "3", "—", "—"]
    assert (rapor.yd(1.234), rapor.yd(-3.2), rapor.iyd(3.2), rapor.iyd(0.0), rapor.isaretli(5), rapor.isaretli(-5), rapor.isaretli(0)) == ("%1,2", "−%3,2", "+%3,2", "%0,0", "+5", "−5", "0")
    assert rapor.tarih("20250210") == "2025-02-10"
    kod, out, err = kos(kosu)
    assert kod == 0, err
    gecersiz = [m.group() for x in out.splitlines() for m in SAYI.finditer(re.sub(r"\d{4}-\d\d-\d\d|T\d\d-\d\d-\d-\d", "", x)) if not GECERLI.fullmatch(m.group())]
    assert not gecersiz
    assert not re.search(r"\d,\d{3},|(?<!\d)-\d", re.sub(r"\d{4}-\d\d-\d\d|T\d\d-\d\d-\d-\d|MDL\S+", "", out))


def test_basabas_ve_yon(kosu, kos):
    """Fark ızgaranın içinde sıfırı geçiyorsa başabaş dakikası, geçmiyorsa yönü yazılır."""
    kod, out, err = kos(kosu)
    assert kod == 0, err
    b = _bolum(out, "TAŞIMA DUYARLILIĞI")
    v = rapor.Veri(kosu, {})
    for y in sb.YONTEMLER:
        x = v.o[y]
        bb = olcu.basabas({d: rapor.orta(rapor.saat_farki(x["Y4"], x["Y3"], d)) for d in sb.TASIMA_IZGARA})
        satir = next(a for a in b.splitlines() if a.startswith(f"  {y}, Y4 − Y3 (sezon içinde taşımak):"))
        assert (f"başabaş, ürün başına {rapor.s(bb, 1)} dakika" in satir) if bb is not None else ("sıfır geçişi yok" in satir)


def test_sahne_ve_demo_satirlari(kosu, kos):
    """Tişört bulunamadıysa rapor bunu söyler; ürün adı, sırası ve demo toplamları kayıttandır."""
    kod, out, err = kos(kosu)
    assert kod == 0, err
    d, b = kosu["sahne"], _bolum(out, "SAHNE")
    assert "kategori Tişört" in b and "tişört yok" not in b and f"arasında satır sayısında {d['sira']}. sırada" in b and d["lumoda"]["goz"] in b
    for y, x in kosu["demo"]["kollar"].items():
        for z in x.values():
            assert rapor.s(z["metre"], 1) in _bolum(out, "DEMO")
    kosu["sahne"]["tisort"] = False
    assert "en üst seviyede duran tişört yok" in kos(kosu)[1]


def test_manset_sonrasi_basamagin_payi_yok(kosu, kos):
    """Manşet kolundan sonra gelen basamak onun kazancının parçası değildir: payı yazılmaz."""
    for ad, eksi in (("Y1", 5), ("Y2", 6), ("Y3", 9), ("Y4", 8), ("Y5", 7)):
        _gec(kosu, "D", ad, 0)
        k = kosu["kollar"]["D"]
        for yol, x in k[ad]["kirilim"].items():
            f = k["Y0"]["kirilim"][yol]["toplayici_saat"] + k["Y0"]["tasima_saat"] - k[ad]["tasima_saat"] - eksi - x["toplayici_saat"]
            for alan in ("toplayici_saat", "sikisiksiz_saat", "yurume_saat", "saat_online"):
                x[alan] += f
    kod, out, err = kos(kosu)
    assert kod == 0, err
    b = _bolum(out, "Y1–Y5").split("--- D, dolu araba ---")[1].splitlines()
    sutun = re.split(r"\s{2,}", b[1].strip()).index("Y3 kazancındaki payı")
    pay = {x[0]: x[sutun] for x in (re.split(r"\s{2,}", a.strip()) for a in b[2:7])}
    assert pay["Y4 − Y3"] == pay["Y5 − Y4"] == "—" and pay["Y3 − Y2"] == "%33,3"


def test_hangisi_once_paydalari(kosu, kos):
    """Kalan iki kazanç hem ortak tabana hem kendi tabanına oranla, paydasıyla birlikte yazılır."""
    kod, out, err = kos(kosu)
    assert kod == 0, err
    v, b = rapor.Veri(kosu, {}), _bolum(out, "HANGİSİ ÖNCE")
    t0, d0, t, d = v.o["T"]["Y0"], v.o["D"]["Y0"], v.o["T"][v.anlatilan["T"]], v.o["D"][v.anlatilan["D"]]
    for taban in (d0, t):
        f = rapor.saat_farki(d, taban)
        ortak, kendi = rapor.iyd(rapor.oran(f, t0.toplam())), rapor.iyd(rapor.oran(f, taban.toplam()))
        assert any(f"ortak tabana göre {ortak}" in x and f"kendi başlangıcına göre {kendi}" in x for x in b.splitlines())


def test_alfa_agirliktir_olculen_ayri(kosu, kos):
    """Alfa formülün ağırlığı diye yazılır; ölçülen pay satır başına yürünen metreden gelir."""
    kod, out, err = kos(kosu)
    assert kod == 0, err
    b, x = _bolum(out, "BİR GÖZÜN BEDELİ"), kosu["kollar"]["D"]["Y0"]
    assert "kadarını öder" not in b and "ölçüm değil" in b
    olculen = statistics.median(k["yurume_m"] / k["satir"] for k in x["kirilim"].values()) / x["dagilim"]["gidis_donus_m"]
    satir = next(a for a in b.split("ölçülen pay")[-1].splitlines() if re.match(r"  D\s+Y0 Lumoda", a))
    assert satir.endswith(rapor.yd(100 * olculen))


def _donemler(k, gun, satirsiz, pay):
    """Oyuncak pencere tek dönemdir; dönem listesi elle kurulur."""
    asil = k["depo"]["donemler"][0]
    k["depo"]["donemler"] = [asil | {"gun": g} for g in gun]
    k["sahne"]["ilk_pay"] |= {"satirsiz": satirsiz, "donemler": pay}


@pytest.mark.parametrize("gun, satirsiz, pay, kisa, buyutur", [
    ([42, 189, 175], [9, 0, 3], [0.85, 0.77, 0.80], True, True),
    ([190, 189, 175], [9, 0, 3], [0.85, 0.77, 0.80], False, True),  # ilk dönem kısa değil
    ([42, 189, 175], [9, 0, 3], [0.75, 0.77, 0.80], True, False),  # ilk pay en büyük değil
    ([42, 189, 175], [0, 0, 3], [0.85, 0.77, 0.80], True, False),  # satırı olmayan ürün yok
    ([42], [9], [0.85], False, False),  # karşılaştırılacak dönem yok
])
def test_ilk_donem_cumlesi_sayilardan(kosu, kos, gun, satirsiz, pay, kisa, buyutur):
    """"Kısa dönem" ve "payı büyütür" sonuçtur: ancak dönem günleri, satırı olmayan ürün ve paylar gösteriyorsa yazılır."""
    _donemler(kosu, gun, satirsiz, pay)
    kod, out, err = kos(kosu)
    assert kod == 0, err
    b = _bolum(out, "LUMODA")
    assert ("kısa bir dönemden" in b) == kisa
    assert ("payı büyütür" in b) == buyutur
    assert f"{gun[0]} gün; listesindeki" in b and "Satırı olmayan ürün, dönem sırasıyla: " + ", ".join(map(str, satirsiz)) in b


@pytest.mark.parametrize("seviye, tek, gostermez", [
    ([30, 20, 26, 24], [25, 20, 21, 20], True),
    ([25, 25, 25, 25], [20, 20, 20, 20], True),  # tam eşit pay da göstermez
    ([20, 20, 20, 40], [20, 20, 20, 10], False),  # bütün günlerde en üst raf önde
    ([30, 20, 26, 24], [10, 10, 10, 20], False),  # tek birincisi olan günlerde en üst raf önde
    ([30, 20, 26, 24], [0, 0, 0, 0], True),  # tek birincisi olan gün yok
])
def test_en_ust_raf_cumlesi_sayilardan(kosu, kos, seviye, tek, gostermez):
    """"Göstermez" sonucu ancak en üst seviyenin payı eşit dağılımın payını aşmıyorsa yazılır; aşıyorsa yalnız paylar basılır."""
    kosu["sahne"]["gunun_birincisi"] |= {"gun": sum(seviye), "seviye": seviye, "tek": tek, "esit": sum(seviye) - sum(tek)}
    kod, out, err = kos(kosu)
    assert kod == 0, err
    b = _bolum(out, "SAHNE")
    assert ("en üst rafa koyduğunu göstermez" in b) == gostermez
    assert ("en üst seviyenin payı bundan büyük" in b) == (not gostermez)
    assert "eşit dağılsa her seviyeye %25 düşerdi" in b and "kuralı satışa da seviyeye de bakmaz" in b


def test_sayi_denetimi_yazi_yoksa(tmp_path, monkeypatch, capsys):
    """Denetim bu dizinin yazılarına bakar; yazı yokken uyarır, çıkış 0."""
    assert sayi_denetimi.YAZI_DIZINI.parts[-2:] == ("depo-lojistik", "depo-yerlesimi") and sayi_denetimi.RAPOR.parent == rapor.KOSU.parent
    monkeypatch.setattr(sayi_denetimi, "YAZI_DIZINI", tmp_path / "yok")
    assert sayi_denetimi.main([]) == 0 and "yazı yok" in capsys.readouterr().err

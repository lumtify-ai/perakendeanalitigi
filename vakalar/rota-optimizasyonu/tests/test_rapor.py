"""Rapor (`rapor.py`): sahte `kosu.json` (tests/sahte_kosu.py) üstünde manşet kuralı, geçersiz kol,
eşleşik fark, Türkçe biçim ve tazelik."""

import re

import pytest

import rapor
import sahte_kosu
from perakende_analitik.sayi_denetimi import GECERLI, SAYI


def _kos(tmp_path, capsys, k):
    y = sahte_kosu.yaz(tmp_path, k)
    kod = rapor.main(["--kosu", str(y)])
    c = capsys.readouterr()
    return kod, c.out, c.err


def _bolum(metin: str, ad: str) -> str:
    m = re.search(rf"=== {ad} ===\n(.*?)(?=\n=== |\Z)", metin, re.S)
    assert m, ad
    return m.group(1)


def _manset_kolu(metin: str) -> str:
    return re.search(r"manşet kolu: (K\d)", metin).group(1)


def test_sahte_kosu_tam_rapor(tmp_path, capsys):
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    for b in ("KEŞİF", "LUMODA", "MALİYET", "PARAMETRELER", "KALİBRASYON", "ANA TABLO", "YOLLAR", "MANŞET", "YILLAR", "KALEMLER", "K1", "K2",
              "K3", "K4", "K5", "BAĞLAYICI BOYUT", "EĞRİ", "OPTİMUMA UZAKLIK", "SAHNE", "DEMO", "157 GÜN", "SINIRLAR", "KORUNUM"):
        assert f"=== {b} ===" in out
    uz = _bolum(out, "OPTİMUMA UZAKLIK")
    assert "güvenlik payı 0'da" in uz and "yol 0" in uz and "6–12" in uz and "tohum" in uz


def test_manset_gecen_en_ucuz(tmp_path, capsys):
    """Manşet koşulu geçen en ucuz kol; koşulu tutmayan kol (K1 yol 2'de aşar) en ucuz olsa da girmez."""
    kod, out, _ = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0 and _manset_kolu(out) == "K5"
    k = sahte_kosu.kosu()
    for y in range(5):
        k["manset"]["K1"][str(y)]["tl"] -= 5_000_000  # K1 en ucuz ama yol 2'de geç fazla
    k["yillar"] = sahte_kosu.yillar(k)
    kod, out, _ = _kos(tmp_path, capsys, k)
    assert kod == 0 and _manset_kolu(out) == "K5"
    assert "K1 Sıra" not in _bolum(out, "MANŞET").split("koşulu geçen geçerli kollar")[1].split("\n")[0]


def test_k5_gecemezse_yol_asimi_yazilir(tmp_path, capsys):
    k = sahte_kosu.kosu()
    k["manset"]["K5"]["1"]["gec"] = sahte_kosu.LUMODA_GEC[1] + 7
    k["egri"][str(sahte_kosu.GUVENLIK["K5"])] = k["manset"]["K5"]
    k["yillar"] = sahte_kosu.yillar(k)
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    m = _bolum(out, "MANŞET")
    assert _manset_kolu(out) == "K4"
    assert "K5 geç koşulunu geçemedi: yol 1'de 7 geçle aştı (4/5 yolda tuttu)" in m
    k["manset"]["K5"]["3"]["gec"] = sahte_kosu.LUMODA_GEC[3] + 2
    k["egri"][str(sahte_kosu.GUVENLIK["K5"])] = k["manset"]["K5"]
    k["yillar"] = sahte_kosu.yillar(k)
    kod, out, err = _kos(tmp_path, capsys, k)
    assert "yol 1'de 7 geçle aştı; yol 3'te 2 geçle aştı (3/5 yolda tuttu)" in _bolum(out, "MANŞET")


def test_gecersiz_kol_mansete_girmez(tmp_path, capsys):
    """Review Focus 1: K5'in yol 3'te sürücü ihlali 1 → GEÇERSİZ satırı, manşet başka kol; korunum
    yalnız geçersiz kolda ihlale izin verir."""
    k = sahte_kosu.kosu()
    k["manset"]["K5"]["3"]["surucu_ihlali"] = 1
    k["egri"][str(sahte_kosu.GUVENLIK["K5"])] = k["manset"]["K5"]
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    m = _bolum(out, "MANŞET")
    assert "GEÇERSİZ: K5 Birleşik — yol 3: kapasite ihlali 0, sürücü ihlali 1" in m
    assert _manset_kolu(out) == "K4"
    assert "sürücü ihlali üretmedi" not in _bolum(out, "KORUNUM")  # Review Minor 2: ihlal varken söylenmez
    # geçersiz olmayan bir kolda ihlal korunumu düşürür
    k = sahte_kosu.kosu()
    k["tum157"]["K2"]["0"]["kapasite_ihlali"] = 1
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 1 and out == "" and "ihlalli ölçüm" in err


def test_fark_yol_basina_eslesik(tmp_path, capsys):
    """Fark yol başına eşleşik farkların medyanıdır, medyanların farkı değil."""
    k = sahte_kosu.kosu()
    lum = [100e6, 200e6, 300e6, 400e6, 500e6]
    kol = [100e6 - 1e6, 200e6 - 2e6, 500e6 - 5e6, 300e6 - 3e6, 400e6 - 4e6]  # yol 2 ↔ 4 yer değişmiş
    for y in range(5):
        k["manset"]["K0"][str(y)]["tl"] = lum[y]
        k["manset"]["K5"][str(y)]["tl"] = kol[y]
        for ad in ("K1", "K2", "K3", "K4"):
            k["manset"][ad][str(y)]["tl"] = lum[y]
    k["egri"][str(sahte_kosu.GUVENLIK["K5"])] = k["manset"]["K5"]
    k["yillar"] = sahte_kosu.yillar(k)
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    m = _bolum(out, "MANŞET")
    # eşleşik farklar: −1, −2, +195, −97, −96 M → medyan −2 M; medyanların farkı 297 − 300 = −3 M olurdu
    assert "TL farkı, yol medyanı: −2,00 M TL (−2,0) = −2.000.000 TL" in m
    assert "yol 2 +195,00 M TL" in m


def test_turkce_bicim(tmp_path, capsys):
    assert rapor.s(1234567.891, 2) == "1.234.567,89"
    assert rapor.s(-0.004, 2) == "0,00" and rapor.s(-3.25, 1) == "−3,3"
    assert rapor.yd(-3.2) == "−%3,20" and rapor.yd(65.102) == "%65,10"
    assert rapor.isaretli(1500) == "+1.500" and rapor.mtl_fark(-1_234_567) == "−1,23 M TL (−1,2)"
    assert rapor.s(float("nan")) == "—"
    kod, out, _ = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0
    for sayi in SAYI.findall(out):
        assert GECERLI.fullmatch(sayi), sayi


def test_eski_kosu_reddedilir(tmp_path, capsys):
    """Anahtarı bugünkünden farklı (kol kodu, ölçüm kodu, koşucu kodu ya da veri) ya da olmayan koşu: stdout
    boş, çıkış 1."""
    for ad in ("kol_kod", "olcum_kod", "kosu_kod", "kal_kod", "veri"):
        k = sahte_kosu.kosu()
        k["anahtarlar"][ad] = "eski"
        kod, out, err = _kos(tmp_path, capsys, k)
        assert kod == 1 and out == "" and "eski" in err and ad in err
    kod = rapor.main(["--kosu", str(tmp_path / "yok.json")])
    c = capsys.readouterr()
    assert kod == 1 and c.out == "" and "yok" in c.err


@pytest.mark.parametrize("bozuk", ["demo__sira", "korunum__k0_yol0_yayimlanan"])
def test_korunum_duserse_bos(tmp_path, capsys, bozuk):
    k = sahte_kosu.kosu(**{bozuk: 0 if bozuk.endswith("sira") else False})
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 1 and out == "" and "korunum bozuldu" in err


def test_korunum_kalibrasyon_secimi_kal_yol0(tmp_path, capsys):
    """Son inceleme Minor 2: kalibrasyon tablosunda seçilen satırın geçi, koşunun aynı ayarla yeniden ölçtüğü
    `kal_yol0` geçine eşit; değilse (eski ölçümle seçilmiş ayar) rapor boş."""
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    assert "kalibrasyonun seçtiği satırın geçi kal_yol0'ın geçi" in _bolum(out, "KORUNUM")
    k = sahte_kosu.kosu()
    k["kal_yol0"]["K3"]["gec"] += 1
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 1 and out == "" and "korunum bozuldu" in err


def test_suruculu_satir_yalniz_ihlalsizken(tmp_path, capsys):
    """Review Minor 2: "haftalık sürüş sınırı sürücü ihlali üretmedi" yalnız hiç ihlal yokken."""
    kod, out, _ = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0 and "haftalık sürüş sınırı sürücü ihlali üretmedi" in _bolum(out, "KORUNUM")


def test_yillar_bolumu(tmp_path, capsys):
    """R35: yıl başına Lumoda, manşet kolu ve K5; yol 0 ve yol medyanı; 2023 kalibrasyon günü diye etiketli."""
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    y = _bolum(out, "YILLAR")
    assert "2023 (kalibrasyon)" in y and "2024 (manşet)" in y and "2025 (manşet)" in y
    assert "Lumoda" in y and "K5" in y and "yol 0" in y and "yol medyanı" in y
    k = sahte_kosu.kosu()
    lum = k["yillar"]["2024"]["kollar"]["K0"]["0"]
    satir = [x for x in y.splitlines() if "2024 (manşet)" in x][0]
    assert f" {rapor.s(lum['gec'])} " in f" {satir} "


def test_yillar_k3_de_basilir(tmp_path, capsys):
    """Yazı 4'ün sözü (yazı 6, I3): birleştirmenin (K3) payının yıl yıl tutup tutmadığı da YILLAR'da; yol 0 geçi
    Lumoda'ya göre farkıyla, yol medyanında koşul sütunuyla."""
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    y = _bolum(out, "YILLAR")
    assert "K3 TL" in y and "K3 geç" in y and "K3 koşul" in y
    assert "Lumoda, manşet kolu, K3 ve K5" in y
    k = sahte_kosu.kosu()
    lum, k3 = k["yillar"]["2024"]["kollar"]["K0"]["0"], k["yillar"]["2024"]["kollar"]["K3"]["0"]
    satir = [x for x in y.split("--- yol medyanı ---")[0].splitlines() if "2024 (manşet)" in x][0]
    assert f"{rapor.s(k3['gec'])} ({rapor.isaretli(k3['gec'] - lum['gec'], 0)})" in satir


@pytest.mark.parametrize("alan", ["tl", "gec"])
def test_yillar_toplanmazsa_bos(tmp_path, capsys, alan):
    """Korunum: 2024 + 2025 manşete, 2023 yol 0 kalibrasyon ölçümüne toplanır; bozulursa rapor boş."""
    k = sahte_kosu.kosu()
    k["yillar"]["2024"]["kollar"]["K5"]["3"][alan] += 1
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 1 and out == "" and "korunum bozuldu" in err and "yıllar" in err


def test_demo_bolumu(tmp_path, capsys):
    """R36: DEMO bölümü demonun üç kolunu (K0, K2, K5) basar; demonun taşıma kartı (bin TL, bir ondalık)
    satırda durur; K2 ve K5 için Lumoda'ya göre fark satırı."""
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    d = _bolum(out, "DEMO")
    satirlar = {ad: [x for x in d.splitlines() if x.strip().startswith(rapor.ADLAR[ad] + " ")] for ad in ("K0", "K2", "K5")}
    assert all(len(x) == 1 for x in satirlar.values()), satirlar
    assert "bin TL" in d and "palet dol." in d
    assert " %55,8 " in satirlar["K0"][0] and " %79,4 " in satirlar["K5"][0]  # R37: palet doluluğu sütunu
    assert " 723,9 " in satirlar["K0"][0] and " 718,4 " in satirlar["K2"][0] and " 639,5 " in satirlar["K5"][0]
    assert "K2 Pencere: fark: −5.532 TL" in d and "K5 Birleşik: fark: −84.469 TL" in d


def test_sahne_r42_olgulari(tmp_path, capsys):
    """R42 (Görev 10 düzeltme turu): hikâyenin dayandığı Lumoda olguları SAHNE'de basılır: pazartesi başına
    sefer, ertesi gün kalkış, çok şehirli sefer, kiralık ve filo, sürücü dinlenmesi, uzak şehrin sürüşü,
    parsiyel tarifesi, km sınırı ve sınırdaki şehirlerin sefer tablosu (saatler SS:DD)."""
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    b = _bolum(out, "SAHNE")
    for parca in ("sefer 2.600 / 105 pazartesi = pazartesi başına 24,8",
                  "kalkış (pazartesinin 00:00'ından dakika): 1.582–2.846",
                  "ertesi gün (salı) kalkan sefer 2.600 / 2.600", "18–24 1.000",
                  "birden çok şehre uğrayan sefer 0 / 2.600",
                  "kümesi 120, bunlardan kendi filonun o tipteki bütün araçlarının seferde olduğu 120",
                  "günlük dinlenme 660 dk",
                  "Erzurum: planlanan sürüş 1.000 dk (16,7 saat; günlük sürüş sınırının 1,9 katı); "
                  "Lumoda'da rotalı teslimat 0",
                  "0–800 km 1.000 TL; 800+ km 3.000 TL",
                  "DEPO'ya en yakını 840 km; rotalı gönderdiklerinin en uzağı 820 km"):
        assert parca in b, parca
    satir = next(x for x in b.splitlines() if x.strip().startswith("Antalya") and "09:00" in x)
    for parca in ("300", "90", "30", "kamyon 290, tır 10", "09:00 (300)", "çarşamba (400)", "05:45–06:15",
                  "09:30–10:00"):
        assert parca in satir, parca


def test_maliyet_bolumu(tmp_path, capsys):
    """Yazı 2 (R42): tarife ve kendi filo, kiralık primi, Lumoda'nın kalemleri (yol 0 payıyla, yol medyanı ve
    pazartesi başına), yollar arasında değişen tek kalem, sürücü saatinin kalemleri, kuralın ölçülen hâli ve
    pencereler."""
    k = sahte_kosu.kosu()
    for o in k["manset"]["K0"].values():  # yayımlanan dünyadaki gibi: yalnız sürücü saati yoldan yola değişir
        o.update(tl_sefer_bedeli=1_516_535.0, tl_km=26_583_689.0, tl_parsiyel=29_214_200.0)
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    b = _bolum(out, "MALİYET")
    tarife = next(x for x in b.splitlines() if x.strip().startswith("kamyon "))
    for parca in ("18", "700", "17,0", "300", "12"):
        assert f" {parca} " in f"{tarife} ", parca
    lum = k["manset"]["K0"]["0"]
    for parca in ("kiralık araçta sefer bedeli × 1,35",
                  "sürücü saati: kalkıştan depoya dönüşe; yayımlanan veride (yol 0) 76.820 saat: sürüş 35.952 (%46,8), "
                  "mola 2.721 (%3,5), dinlenme 29.865 (%38,9), bekleme 3.284 (%4,3), boşaltma 4.998 (%6,5); "
                  "dinlenmeli sefer 1.611 / 2.625",
                  "mağaza numarası sırasıyla 2.625 / 2.625 sefer",
                  "ilk durağa planlanan varış hedef günün 06:00'ı (kalkış aşağı yuvarlanır, en çok 1 dk erken) 2.625 / 2.625",
                  "planlanan çizelgede (bütün çarpanlar 1) penceresini kaçıran teslimat 240 (195 sefer)",
                  "parsiyel eşiği 830 km",
                  "84 mağaza; açılış 05:30–09:00; kapanış 09:15–18:30; uzunluk en kısa 210 dk, medyan 255 dk, en uzun 600 dk",
                  "yollar arasında (Lumoda): sefer bedeli, km ve parsiyel her yolda aynı; değişen: sürücü saati",
                  "geç 610–655", "pencere açılmadan varan araç pencere açılana kadar bekler",
                  "trafiğin ve boşaltmanın şansı beş kez çekilir (yol 0–4); yol 0 yayımlanan dünyadır"):
        assert parca in b, parca
    satir = next(x for x in b.splitlines() if x.strip().startswith("km "))
    assert rapor.mtl(lum["tl_km"]) in satir and rapor.yd(lum["tl_km"] / lum["tl"] * 100, 1) in satir
    toplam = next(x for x in b.splitlines() if x.strip().startswith("toplam "))
    assert rapor.s(lum["tl"] / 105, 0) in toplam


def test_k2_bolumu(tmp_path, capsys):
    """Yazı 3 (R42, R41'in düzeltmesi): K2'nin seferleri Lumoda'nınkiler (araç, kiralık, mağaza), sırası değişen
    ve kalkışı kayan seferler, süre kalemleri, tutturulan güvenlik payı ve sınırdaki şehirlerin geçi (yol medyanı,
    yol 0), en sık kalkış saatleri."""
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    b = _bolum(out, "K2")
    for parca in ("aynı araç tipi 2.625, aynı kiralık bayrağı 2.625, aynı teslimat kümesi (aynı mağazalar) 2.625 / 2.625 sefer",
                  "durak sırası değişen 939 / 1.644 (2+ duraklı)",
                  "kalkış Lumoda'dan geç 2.255, erken 370, aynı 0 sefer; kalkış farkının medyanı +60 dk",
                  "sürücü saati 76.820 → 71.619 saat (−5.201); mağaza önünde bekleme 3.284 → 571 saat (−2.713); "
                  "dinlenme 29.865 → 28.248 saat (−1.617)",
                  "güvenlik payı 60 dk (kalibrasyondan)",
                  "60 dk: 2.000 sefer; 30 dk: 600 sefer; hiçbir payda tutmayan (planda geç durağı olan): 25 sefer",
                  "penceresi güvenlik payından kısa mağaza 47 / 84"):
        assert parca in b, parca
    antalya = next(x for x in b.splitlines() if x.strip().startswith("Antalya"))
    for parca in (" 122 ", " 134 ", " 120 ", " 130 ", " +12 ", "09:00–09:59 (121)", "09:00–09:59 (119)"):
        assert parca in f"{antalya} ", parca
    konya = next(x for x in b.splitlines() if x.strip().startswith("Konya"))
    assert " −12 " in f"{konya} " and "—" in konya
    # ikinci tablo: kalkışın medyanı (gün ve saat), eşleşik kayma, plan payı ve planda geç
    antalya2 = [x for x in b.splitlines() if x.strip().startswith("Antalya")][1]
    for parca in ("salı 09:02", "salı 09:31", " +30 ", " 163 ", " 122 ", " 48 ", " 0 "):
        assert parca in f"{antalya2} ", parca
    konya2 = [x for x in b.splitlines() if x.strip().startswith("Konya")][1]
    assert "salı 21:34" in konya2 and " 240 " in f"{konya2} " and "—" in konya2


def test_yontem_satirlari_kodu_adlandirir(tmp_path, capsys):
    """Elle yazılmış yöntem satırları anlattıkları kodu adlandırır; adların her biri içe aktarılabilir
    (kod yeniden adlandırılınca test kırılır, satır gözden geçirilir)."""
    import importlib
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    adlar = set(re.findall(r"\b((?:perakende_veri\.lojistik\.)?(?:rota|olc|sira|zaman|pencere|olcu|hikaye|birlestirme|arac|yerel)"
                           r"\.[a-z_][a-z0-9_]*)\b", out))
    beklenen = {"sira.sirala", "zaman.lumoda_kalkisi", "perakende_veri.lojistik.rota.rota_olc_cekirdek",
                "olcu.gec_kumeleri", "perakende_veri.lojistik.olc.yollarda_olc", "olcu.yollarda", "pencere.k2_pencere",
                "pencere.kalkis", "pencere.one_alma_dizisi", "zaman.en_gec_kalkis", "hikaye.pencere",
                "birlestirme.k3_birlestirme", "birlestirme.baslangic", "birlestirme.tasarruflar", "birlestirme.birlestir",
                "pencere.surus_siniri_icinde", "pencere.sefer_sec", "hikaye.birlestirme", "arac.k4_arac",
                "arac.uzak_adaylar", "arac.kendi_araci_izinli", "arac.tip_secenekleri", "arac.filo_sec",
                "zaman.uygun_tipler", "hikaye.arac", "yerel.k5_birlesik", "yerel.gun_ara"}
    assert beklenen <= adlar, beklenen - adlar
    for ad in adlar:
        modul, _, nesne = ad.rpartition(".")
        modul = modul if modul.startswith("perakende_veri") else f"rota_opt.{modul}"
        assert callable(getattr(importlib.import_module(modul), nesne)), ad


def test_k3_bolumu(tmp_path, capsys):
    """Yazı 4 (R42): K3'ün yöntem satırı, seferleri Lumoda'nınkilerle, çok şehirli seferler ve onlardaki geç,
    sınırdaki şehirler (geç, çok şehirli payı, en sık ortak şehir) ve şehir çifti."""
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    b = _bolum(out, "K3")
    for parca in ("güvenlik payı 180 dk (kalibrasyondan); haftalık sürüş sınırı 3.360 dk (56 saat)",
                  "sefer K3 1.900, Lumoda 1.900",
                  "sefer başına durak K3 3,14, Lumoda 3,14",
                  "birden çok şehre uğrayan sefer K3 605 / 1.913 (%31,6), Lumoda 0",
                  "çok şehirli seferde payı olan teslimat 2.249 / 5.931 (%37,9)",
                  "geç (yol medyanı) 652, bunun çok şehirli seferlerde olanı 372; yol başına çok şehirli payının medyanı %57,1",
                  "şehir çifti Antalya ve Kemer",
                  "DEPO → Antalya 702 km, Kemer → DEPO 742 km, Antalya ↔ Kemer 44 km; tasarruf 1.400 km (basılan km'lerle, λ = 1,0; mesafe tablosu simetrik: a → b = b → a)",
                  "palet, pazartesi başına medyan: Antalya 16, Kemer 3; ikisinin mağazalarının kabul ettiği en büyük araç 18 palet",
                  "ikisinin de teslimat aldığı pazartesi 105, yükleri bir araca sığan 36",
                  "K3'te ikisine aynı seferde uğrayan sefer 8 (8 pazartesi); bu pazartesilerden yükleri bir araca "
                  "sığan 0, yalnız Antalya yükü aracı aşan 8; bu pazartesilerde Antalya'nın bölünen teslimatı 1, "
                  "Antalya'nın teslimatlarını taşıyan sefer pazartesi başına 1–3 (medyan 2)",
                  "planda (bütün çarpanlar 1) penceresini kaçıran teslimat K3 3",
                  "kiralık araç tutulan pazartesi (planlanan ölçüm) Lumoda 101 / 105, K3 29 / 105",
                  "tek şehirli seferde 281 / 3.690 (%7,6); çok şehirli seferde 1. şehir 77 / 1.140 (%6,8), "
                  "2. şehir 250 / 1.040 (%24,0), 3. ve sonraki şehir 30 / 60 (%50,0)",
                  "Antalya: Antalya 170 teslimat, 72 geç; Antalya→Fethiye 181 teslimat, 55 geç"):
        assert parca in b, parca
    assert "Kocaeli→Antalya" not in b and "Konya:" not in b
    antalya = next(x for x in b.splitlines() if x.strip().startswith("Antalya "))
    for parca in (" 122 ", " 144 ", " +22 ", " 408 ", " 230 ", "Fethiye 56 (önce 55)"):
        assert parca in f"{antalya} ", parca
    konya = next(x for x in b.splitlines() if x.strip().startswith("Konya"))
    assert " −2 " in f"{konya} " and "—" in konya
    k = sahte_kosu.kosu()
    k["k3"]["cift"]["mesafe_simetrik"] = False
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    assert "mesafe tablosu simetrik değil" in _bolum(out, "K3")


def test_k4_bolumu(tmp_path, capsys):
    """Yazı 5 (R42): K4'ün yöntem satırı, uzak teslimatın tek başına seçeneği, kendi araca geçenler, tip seçimi
    ve K4 − K3 farkı (ölçülen, eşleşik; planlanan)."""
    k = sahte_kosu.kosu()
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    b = _bolum(out, "K4")
    for parca in ("Lumoda'nın parsiyel teslimatı 2.221; tek başına kendi araç seferine aday 2.217",
                  "kendi araç TL'si ÷ parsiyel TL, medyan 3,82",
                  "tek başına parsiyelden ucuz 1; ucuzken planda geç kaldığı için parsiyel kalan (R18) 0",
                  "kendi araca geçen teslimat 79 (Gaziantep 29, Malatya 27, Mersin 19, Adana 4)",
                  "taşıyan sefer 66, yalnız böyle teslimat taşıyan 10; bu teslimatlarda geç (yol medyanı) 13",
                  "yükü taşıyan en küçük uygun tipten (zaman.uygun_tipler) büyük tiple giden sefer 0 / 1.932",
                  "planlanan (çarpanlar 1, yoldan bağımsız): toplam −0,15 M TL (−0,2) = −154.327 TL, rotalı +1,69 M TL (+1,7), "
                  "parsiyel −1,85 M TL (−1,8)"):
        assert parca in b, parca
    # ölçülen K4 − K3: sahte dünyada yol başına −50.000, −60.000, −20.000, −55.000, −55.000 → medyan −55.000
    assert "K4 − K3, yol başına eşleşik farkların medyanı: toplam −0,06 M TL (−0,1)" in b


def test_k5_bolumu(tmp_path, capsys):
    """Yazı 6 (R42, R43): K5'in yöntem satırı (yerel aramanın hamleleri, kabul koşulları, tur sınırı) ve
    yerel aramanın K4'e eklediği (ölçülen K5 − K4, yol başına eşleşik)."""
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    assert out.index("=== K4 ===") < out.index("=== K5 ===") < out.index("=== BAĞLAYICI BOYUT ===")
    b = _bolum(out, "K5")
    for parca in ("K5: K4'ün günü üstünde gün başına yerel arama",
                  "taşı", "değiştir", "sefer içi 2-opt", "yeni sefer açılmaz",
                  "Lumoda'nın parsiyel teslimatı parsiyele de, parsiyelden bir sefere de taşınabilir",
                  "Lumoda'nın rotalı teslimatı parsiyele itilmez",
                  "günün planlanan TL'sini düşüren ilk hamle uygulanır ve yeni tur başlar",
                  "en çok 20 tur (YEREL_TUR)",
                  "güvenlik payı 120 dk (kalibrasyondan)"):
        assert parca in b, parca
    # sahte dünyada K5 − K4 yol başına −350.000, −270.000, −320.000, −370.000, −335.000 → medyan −335.000;
    # rotalı payı 0,67, parsiyel 0,33
    assert ("K5 − K4, yol başına eşleşik farkların medyanı: toplam −0,34 M TL (−0,3), rotalı −0,22 M TL (−0,2), "
            "parsiyel −0,11 M TL (−0,1)") in b

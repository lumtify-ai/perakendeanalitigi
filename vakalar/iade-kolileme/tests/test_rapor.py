"""Rapor (`rapor.py`): oyuncak depoda koşulan bütün blokların üstünde biçim, tazelik, kazanç cümleleri ve hükümler. Testler
koşunun sayılarını elle değiştirir; `kos` türeyen alanları (toplam, berabere, başabaş) koşucunun kuralıyla yeniden kurar."""

import copy
import json
import re

import pandas as pd
import pytest
from perakende_analitik.sayi_denetimi import GECERLI, SAYI

import rapor
import sayi_denetimi
from iade_opt import hikaye, kosucu, olcu, secim
from iade_opt import sabitler as sb
from oyuncak import URUN, oyuncak_veri
from test_kosucu import KISA, _karistir

BOLUMLER = ["KEŞİF", "LUMODA", "VARSAYIMLAR", "KALİBRASYON", "ANA TABLO", "MANŞET", "YOLLAR", "YILLAR", "HAFTALAR", "BASAMAKLAR", "KONTROLLER", "BÖLGE SAYISI", "KOLİ BOYU", "İKİ SANİYE",
            "DUYARLILIK", "YERLEŞİM", "SAHNE", "DEMO", "SINIRLAR", "KORUNUM"]
HAFTA = "2023-08-21"


@pytest.fixture(scope="module")
def kosulmus(tmp_path_factory):
    """Bütün blokları koşmuş dizin (yalnız okunur)."""
    veri = oyuncak_veri()
    k = kosucu.Kosucu(tmp_path_factory.mktemp("kosulmus"), isci=0, oku=lambda: veri, y2=_karistir, yayim=None, veri_kimligi="x", pencereler=KISA,
                      adlar=lambda: pd.DataFrame({"alt_kategori": "Tişört"}, index=URUN))
    for blok in kosucu.BLOKLAR.values():
        blok(k)
    return k.dizin


@pytest.fixture
def kosu(kosulmus, monkeypatch):
    """`kosu.json`'un değiştirilebilir kopyası; anahtarlar oyuncak koşununkidir."""
    asil = kosucu.anahtarlar
    monkeypatch.setattr(kosucu, "anahtarlar", lambda veri_kimligi=None: asil("x"))
    return copy.deepcopy(json.loads((kosulmus / "kosu.json").read_text(encoding="utf-8")))


@pytest.fixture
def kos(tmp_path, capsys):
    def _kos(k, kur=True):
        if kur:
            o = {ad: olcu.Olcum(**x) for ad, x in k["kollar"].items()}
            k["toplam"] = {ad: olcu.toplam(x) for ad, x in o.items() if x.ayirma_adet is not None}
            k["berabere"] = dict(zip(("berabere", "nedenler"), secim.berabere(o)))
            k["duyarliliklar"] = secim.duyarliliklar({ad: o[ad] for ad in kosucu.MERDIVEN})
            k["bulma_basabas"] |= {"manset": kosucu._bulma(o), "y2": kosucu._bulma({ad: olcu.Olcum(**x) for ad, x in k["y2"]["kollar"].items()})}
        (tmp_path / "kosu.json").write_text(json.dumps(k), encoding="utf-8")
        kod = rapor.main(["--kosu", str(tmp_path / "kosu.json")])
        c = capsys.readouterr()
        return kod, c.out, c.err
    return _kos


def _bolum(metin, ad):
    m = re.search(rf"=== {ad} ===\n(.*?)(?=\n=== |\Z)", metin, re.S)
    assert m, ad
    return m.group(1)


def _saat(k, ad, saat, nerede="kollar"):
    """Kolun 10 ve 10 saniyedeki toplamını `saat` yapar; fark yürüyüşe yazılır, dönemler de."""
    x = k[nerede][ad] if nerede == "kollar" else k["y2"]["kollar"][ad]
    f = saat - olcu.toplam(olcu.Olcum(**x))
    for y in (x, x["yillik"]["2023"], x["haftalik"][HAFTA]):
        y["yurume_saat"] += f
    if ad == "I4" and nerede == "kollar":
        k["K"][str(k["kalibrasyon"]["secilen"]["K"])] = copy.deepcopy(x)


def _hepsi(k, saat):
    for ad, x in k["kollar"].items():
        if x["ayirma_adet"] is not None:
            _saat(k, ad, saat)


def _tablolar(metin):
    """Raporun tabloları: (başlık hücreleri, satırların hücreleri)."""
    sonuc, satirlar = [], [re.split(r"\s{2,}", a.strip()) if a.strip() else [] for a in metin.splitlines()]
    for i, a in enumerate(satirlar):
        if len(a) > 3 and any("göre" in h or h == "toplam" for h in a) and not any(re.match(r"[+−%\d]", h) for h in a):
            govde = []
            for b in satirlar[i + 1:]:
                if len(b) < 3:
                    break
                govde.append(b)
            sonuc.append((a, govde))
    return sonuc


def test_butun_bolumler(kosu, kos):
    kod, out, err = kos(kosu, kur=False)
    assert kod == 0, err
    assert re.findall(r"^=== (.*) ===$", out, re.M) == BOLUMLER
    assert not re.search(r"\bnan\b|None|\{|\}|\bI\d", out)


def test_eski_kosu_reddedilir(kosu, kos, tmp_path, capsys):
    """Yok, başka kodla ya da veriyle yazılmış ya da eksik girdide stdout boş, çıkış 1."""
    assert rapor.main(["--kosu", str(tmp_path / "yok.json")]) == 1
    c = capsys.readouterr()
    assert not c.out and "yok" in c.err
    for boz in (lambda k: k["anahtarlar"].update(olcum="eski"), lambda k: k["anahtarlar"].update(hikaye="eski"), lambda k: k.update(anahtar="eski"), lambda k: k["kalibrasyon"].update(anahtar="eski"),
                lambda k: k.pop("anahtar"), lambda k: k["hikaye"]["sahne"].pop("goz"), lambda k: k["kollar"].pop("I2_buyuk"), lambda k: k["y2"]["K"].clear()):
        k = copy.deepcopy(kosu)
        boz(k)
        kod, out, err = kos(k, kur=False)
        assert kod == 1 and not out and err
    assert kos(kosu, kur=False)[0] == 0


KAZANC = re.compile(r"[+−][\d.]+ saat \(|göre [+−]%|göre [+−][\d.]+ saat|\d saat az\b|karşısında \d|manşet kolundan \(\S+\) [+−]|arasındaki fark \d")
EK_KOL = re.compile(r"İ3|İ4|ayır ve ara")


def test_ek_sure_soylenmeden_kazanc_yok(kosu, kos):
    """İ3'ün, İ4'ün ya da ikisinin kazancını yazan her cümle ek süreyi söyler; onların satırı ve fark sütunu olan her
    tabloda iki ek sürenin sütunu vardır (ya da başlık ayırmanın sayılmadığını söyler)."""
    _hepsi(kosu, 1000.0), _saat(kosu, "I3", 950.0), _saat(kosu, "I4", 900.0)
    kod, out, err = kos(kosu)
    assert kod == 0, err
    cumle = [x for x in out.splitlines() if KAZANC.search(x) and EK_KOL.search(x) and not re.search(r"\S {2,}\S", x.strip())]
    assert len(cumle) >= 5, cumle
    assert not [x for x in cumle if not re.search(r"ek \d+ sn|ek \d+'ar sn|ek \d+'ar saniye|\(arama \d+ sn\)|ek \d+ saniye|ayırma süresi sayılmadan|saniyede eşit|sabit \d+ saniye", x)]
    n = 0
    for bas, govde in _tablolar(out):
        if any(EK_KOL.search(b[0]) for b in govde) and any("göre" in h or h.startswith("fark") for h in bas):
            n += 1
            assert any("ayırma" in h for h in bas) and (any("arama" in h for h in bas) or any("hariç" in h for h in bas)), bas
    assert n >= 6


def test_buyuk_koli_kosulsuz_yazilmaz(kosu, kos):
    """Büyük kolinin kazancını yazan her cümle, kolide ürünü bulmanın uzamasının sayılmadığını ya da sınırını söyler."""
    _hepsi(kosu, 1000.0), _saat(kosu, "I2_buyuk", 900.0)
    kod, out, err = kos(kosu)
    assert kod == 0, err
    x = [a for a in out.splitlines() if KAZANC.search(a) and "Büyük koli" in a and not re.search(r"\S {2,}\S", a.strip())]
    assert len(x) >= 2 and all("uzama" in a or "sınırı" in a or "saniye uzarsa" in a for a in x), x
    assert any("manşet kolundan (" in a for a in x)
    # Manşet kolu ayıran bir kolsa aynı köşeli ayraç onun ek süresini de söyler.
    assert "ek 10 sn" in rapor.iki_kosul("I2_buyuk", "I4") and "uzama" in rapor.iki_kosul("I2_buyuk", "I4")


def test_kolide_bulma_satirlari(kosu, kos):
    """İki yanı da büyük kolili olan İ4 Büyük koli bu listede yoktur: onunki ayrılmış ile ayrılmamış kolide bulmanın farkıdır, üç
    ölçümüyle kendi cümlesindedir. İ3 ile İ4'ün saniyesi ek 10 saniye varsayımını söyler."""
    for i, yer in enumerate(("kal", "manset", "y2")):
        kosu["bulma_basabas"][yer] = {ad: 1.5 + i + j for j, ad in enumerate(kosu["bulma_basabas"][yer])}
    monkey = rapor.denetimler
    try:
        rapor.denetimler = lambda v: []
        kod, out, err = kos(kosu, kur=False)
    finally:
        rapor.denetimler = monkey
    assert kod == 0, err
    satir = [x for x in out.splitlines() if "saniye uzarsa İ2 Büyük koli'nin üstünlüğü biter" in x]
    assert len(satir) >= 5
    for x in satir:
        assert "İ4 Büyük koli" not in x and "Orta kolidekine göre" in x
        assert re.search(r"İ2 karşısında \d,\d; ayırma ya da arama adet başına ek 10 saniye sayılırken İ3 karşısında", x), x
    [x] = [x for x in out.splitlines() if "ayrılmamış büyük kolidekinden" in x]
    son = [kosu["bulma_basabas"][yer]["I4_buyuk"] for yer in ("kal", "manset", "y2")]
    assert re.findall(r"(\d,\d)(?= saniye|, )", x) == [rapor.s(y, 1) for y in son] and "kısaysa" in x


def test_iki_taban_yan_yana(kosu, kos):
    """İ0'a göre kazanç yazan her cümle ve tablo İ1'e göre olanı da yazar (İ1'in kendisi ve yalnız Lumoda'yı anlatanlar dışında)."""
    kod, out, err = kos(kosu)
    assert kod == 0, err
    for bas, _ in _tablolar(out):
        assert any("İ0'a göre" in h for h in bas) == any("İ1'e göre" in h for h in bas), bas
    m = _bolum(out, "MANŞET")
    assert all("İ1'e göre" in x for x in m.splitlines() if "İ0'a göre" in x)
    assert all("İ1'e göre" in x for x in _bolum(out, "ANA TABLO").splitlines() if re.match(r"  İ[234] .*İ0'a göre", x))


def test_manset_sayilari(kosu, kos):
    """Beş yolun medyan yüzdesi yolların ayıklama saatinden yeniden hesaplanır; saat farkı yol 0'ınkidir."""
    kod, out, err = kos(kosu)
    assert kod == 0, err
    m, kol = _bolum(out, "MANŞET"), kosu["kalibrasyon"]["secilen"]["kol"]
    o = {ad: olcu.Olcum(**x) for ad, x in kosu["kollar"].items()}
    def p(b):
        return sorted(100 * (olcu.toplam(o[kol], isleme=i) / olcu.toplam(o[b], isleme=i) - 1) for i in kosu["isleme_yollar"].values())[2]
    satir = next(x for x in m.splitlines() if "beş yolun medyanı:" in x)
    assert f"İ0'a göre {rapor.iyd(p('I0'))}" in satir and (kol == "I1" or f"İ1'e göre {rapor.iyd(p('I1'))}" in satir)


def test_berabere_cumlesi(kosu, kos):
    """En iyi ikinin farkı %2'nin altındaysa berabere ve nedeni; açık arada ve sıra bozulmuyorsa kazanan adıyla."""
    _saat(kosu, "I2", 1000.0), _saat(kosu, "I3", 906.0), _saat(kosu, "I4", 900.0)
    kod, out, err = kos(kosu)
    assert kod == 0, err
    m = _bolum(out, "MANŞET")
    assert "BU SANİYELERDE BERABERE: İ4 ile İ3 arasındaki fark 6 saat, İ4 toplamının %0,7 kadarı" in m and "%2 eşiğinin altında" in m and "Kazanan ilan edilmez" in m
    _saat(kosu, "I3", 950.0)
    m = _bolum(kos(kosu)[1], "MANŞET")
    assert "BERABERE" not in m and "berabere değil: en az saatli İ4 Masada ayır" in m
    # büyük farkta sırayı bozan duyarlılık adıyla söylenir
    for x in (kosu["kollar"]["I4"], kosu["K"][str(kosu["kalibrasyon"]["secilen"]["K"])]):
        for y in (x, x["yillik"]["2023"], x["haftalik"][HAFTA]):
            y["durak"] += 360_000
    m = _bolum(kos(kosu)[1], "MANŞET")
    assert "BERABERE" in m and "sırayı bozuyor: göz durağı 10 sn" in m and "eşiğinin altında" not in m


def test_listede_olmayan_iyi_duzen(kosu, kos):
    """En az saatli kontrol koluysa rapor aday olmadığını ve adını söyler; Çok Büyük koli kilosuyla ayrılır, sıradaki
    kalibrasyon sırasıyla anılır. En iyi aday ise bu cümle yoktur."""
    _hepsi(kosu, 1000.0)
    for ad, x in (("I0_cok_buyuk", 500.0), ("I2_buyuk", 550.0), ("I4", 900.0)):
        _saat(kosu, ad, x)
    kod, out, err = kos(kosu)
    assert kod == 0, err
    m = _bolum(out, "MANŞET")
    assert "aday listemizde değildi: İ0 Çok Büyük koli, 500 saat" in m and "(Orta, Büyük) toplam saati en az olan İ2 Büyük koli: 550 saat" in m
    kal = {ad: olcu.toplam(olcu.Olcum(**x)) for ad, x in (kosu["kalibrasyon"]["kollar"] | {"I4": kosu["kalibrasyon"]["K"][str(kosu["kalibrasyon"]["secilen"]["K"])]}
                                                         | kosu["kalibrasyon"]["kontrol"]).items()}
    assert f"ölçülen 10 kolun {sorted(kal, key=kal.get).index('I2_buyuk') + 1}. sırasında. O ölçüm manşet sonucu görüldükten sonra yapıldı" in m
    _saat(kosu, "I4", 100.0)
    assert "aday listemizde değildi" not in _bolum(kos(kosu)[1], "MANŞET")


def test_yogunluk_cumlesi_sayilardan(kosu, kos):
    for saat, soz in ((901.0, "eşit koridordan kötü"), (899.0, "eşit koridordan iyi")):
        _saat(kosu, "I4", 900.0), _saat(kosu, "yogunluk", saat)
        assert soz in _bolum(kos(kosu)[1], "BÖLGE SAYISI")


def test_yerlesimde_sira_cumlesi(kosu, kos):
    """Orada İ3 ve İ4'ün arabanın gerisinde ya da önünde kaldığı sayılardan yazılır."""
    for ad, x in (("I0", 1200.0), ("I1", 1000.0), ("I2", 990.0), ("I3", 1010.0), ("I4", 980.0)):
        _saat(kosu, ad, x, "y2")
    b = _bolum(kos(kosu)[1], "YERLEŞİM")
    assert "İ3 Rafta ara orada yalnız arabadan (İ1) +10 saat (+%1,0)" in b and "arabanın gerisinde" in b and "arabanın önünde" in b
    assert "toplam saati az olandan: İ4 Masada ayır 980, İ2 Doğrudan rafa 990, İ1 Araba 1.000, İ3 Rafta ara 1.010" in b


def test_haftalar(kosu, kos):
    """Oyuncak pencerede tam hafta yoktur; olduğunda kazanılan hafta sayılır."""
    assert "tam hafta yok" in _bolum(kos(kosu)[1], "HAFTALAR")


def test_haftalar_sayar(kosu, kos, monkeypatch):
    monkeypatch.setattr(kosucu, "tam_haftalar", lambda pencere: [HAFTA])
    kosu["pencere"]["tam_haftalar"] = [HAFTA]
    _saat(kosu, "I1", 1000.0), _saat(kosu, "I2", 900.0)
    b = _bolum(kos(kosu)[1], "HAFTALAR")
    assert "İ2, İ1'den az saatli: 1 haftanın 1 tanesinde; haftalık fark medyan −%10,0" in b


def test_harita_koseleri(kosu, kos):
    """Haritanın dört köşesi toplamlardan yeniden hesaplanır: iki süre de sıfırken ve otuzken."""
    kod, out, err = kos(kosu)
    assert kod == 0, err
    o = {ad: olcu.Olcum(**x) for ad, x in kosu["kollar"].items()}
    t = rapor.harita_tablosu(o, rapor.HARITA_SN)
    b = _bolum(out, "İKİ SANİYE")
    for i, a in ((0, 0), (-1, 30)):
        for j, r in ((1, 0), (-1, 30)):
            x = {ad: olcu.toplam(o[ad], ayirma_sn=a, arama_sn=r) for ad in ("I2", "I3", "I4")}
            ilk = min(x, key=x.get)
            iki = sorted(x, key=x.get)[1]
            ad = f"berabere {ilk.replace('I', 'İ')}, {iki.replace('I', 'İ')}" if x[iki] - x[ilk] < 0.02 * x[ilk] else ilk.replace("I", "İ")
            hucre = f"{ad} {rapor.iyd(100 * (x[ilk] / olcu.toplam(o['I0']) - 1))} / {rapor.iyd(100 * (x[ilk] / olcu.toplam(o['I1']) - 1))}"
            assert t[i][j] == hucre and hucre in b
    assert t[-1][-1].startswith("İ2")  # iki süre de uzunsa ayırmayan az saatlidir


def test_haritada_berabere_ve_buyuk_koli(kosu, kos):
    """%2'nin altındaki hücre berabere der ve iki kolu adıyla yazar; İ2 Büyük koli'nin kaç hücrede daha az saatli olduğu sayılır."""
    _hepsi(kosu, 1000.0)
    for ad, x in (("I2", 2000.0), ("I3", 1019.0), ("I4", 1000.0), ("I2_buyuk", 0.0)):
        _saat(kosu, ad, x)
    kod, out, err = kos(kosu)
    assert kod == 0, err
    b, d = _bolum(out, "İKİ SANİYE"), _bolum(out, "DEMO")
    assert "berabere İ4, İ3 " in b and "kazanan" not in b + d and "en az saatli (üçünden)" in b and "en az saatli (üçünden)" in d
    assert "49 hücrenin 49 tanesinde" in b and "Orta kolili 16 satırın 16 tanesinde" in d
    assert all("bulmanın uzaması sayılmadan" in x for x in out.splitlines() if "hücrenin" in x or "satırın " in x)
    _saat(kosu, "I2_buyuk", 9000.0), _saat(kosu, "I3", 1021.0)
    out = kos(kosu)[1]
    assert "49 hücrenin 0 tanesinde" in out and "Orta kolili 16 satırın 0 tanesinde" in out
    satir = next(x for x in _bolum(out, "İKİ SANİYE").splitlines() if x.startswith("  ayırma (ek) 10 sn"))
    assert re.split(r" {2,}", satir.strip())[3].startswith("İ4 ")  # %2'yi aşınca tek ad

def test_basabas_cumleleri(kosu, kos):
    """Başabaş cümlesi iki yanı da söyler ve sayısı ölçününküdür; öne geçemeyen kol öyle yazılır."""
    o = {ad: olcu.Olcum(**x) for ad, x in kosu["kollar"].items()}
    b = _bolum(kos(kosu)[1], "İKİ SANİYE")
    x = olcu.basabas(o["I4"], o["I2"], "ayirma_sn")
    assert f"masada ayırma, İ4 ile İ2: adet başına ek {rapor.s(x, 1)} saniyede eşit; ondan kısaysa İ4, uzunsa İ2 az saatli" in b
    _saat(kosu, "I2", 0.0)
    assert "İ4 ek süre sıfırken de geride" in _bolum(kos(kosu)[1], "İKİ SANİYE")


def _alt(metin, ad):
    m = re.search(rf"--- {re.escape(ad)} ---\n(.*?)(?=\n\n--- |\n\n=== |\Z)", metin, re.S)
    assert m, ad
    return m.group(1)


def test_ayirma_sinirlari_tablosu(kosu, kos):
    """Her satır iki yerleşimde ve iki koli boyunda ölçüden yeniden hesaplanır: adet başına kısalan yürüyüş, artan kapama, başabaş."""
    for nerede in ("kollar", "y2"):
        _saat(kosu, "I2", 1000.0, nerede), _saat(kosu, "I2_buyuk", 900.0, nerede)
    kod, out, err = kos(kosu)
    assert kod == 0, err
    satirlar = [re.split(r"\s{2,}", x.strip()) for x in _alt(out, "Ayırmanın sınırı ve kısalttığı yürüyüş").splitlines()]
    n = 0
    for yer, kollar in (("Lumoda yerleşimi", kosu["kollar"]), ("Depo Yerleşimi'nin dizilişi", kosu["y2"]["kollar"])):
        o = {ad: olcu.Olcum(**x) for ad, x in kollar.items()}
        for koli, ek in (("Orta", ""), ("Büyük", "_buyuk")):
            for ad, soz, deg in (("I4", "masada ayırma", "ayirma_sn"), ("I3", "rafta arama", "arama_sn")):
                x, b = o[ad + ek], o["I2" + ek]
                [satir] = [y for y in satirlar if y[:3] == [yer, koli, soz]]
                assert satir[3:] == [rapor.s((b.yurume_saat - x.yurume_saat) * 3600 / x.adet, 1), rapor.isaretli(x.kapama_saat - b.kapama_saat), rapor.s(olcu.basabas(x, b, deg), 1)]
                n += 1
    assert n == 8


def test_bolge_sayisina_gore_sinir(kosu, kos):
    """Her K'nın başabaşı kendi ölçüsünden, ayırmadan doğrudan rafa gidene (Orta koli) karşı."""
    _saat(kosu, "I2", 1000.0)
    kod, out, err = kos(kosu)
    assert kod == 0, err
    i2 = olcu.Olcum(**kosu["kollar"]["I2"])
    [x] = [x for x in _bolum(out, "BÖLGE SAYISI").splitlines() if "bölge sayısına göre sınır" in x]
    for K, y in kosu["K"].items():
        assert f"K = {K}: {rapor.s(olcu.basabas(olcu.Olcum(**y), i2, 'ayirma_sn'), 1)}" in x


def test_araba_ciftleri(kosu, kos):
    """Yalnız arabası farklı olan bütün kol çiftleri yazılır; "hepsinde kazandırıyor" yalnız hepsi eksiyse."""
    assert rapor.ARABA_CIFTLERI == (("I1", "I0"), ("I2", "I2_arabasiz"), ("I4", "I4_arabasiz"), ("I1_buyuk", "I0_buyuk"))
    for a, b in rapor.ARABA_CIFTLERI:
        for nerede in ("kollar", "y2"):
            if b in (kosu["kollar"] if nerede == "kollar" else kosu["y2"]["kollar"]):
                _saat(kosu, a, 900.0, nerede), _saat(kosu, b, 1000.0, nerede)
    b = _alt(kos(kosu)[1], "Araba yokken")
    assert "arabalı ve arabasız ölçülen 6 çiftin 6 tanesinde araba kazandırıyor" in b and "İ4 −100" in b
    _saat(kosu, "I2_arabasiz", 800.0)
    assert "arabalı ve arabasız ölçülen 6 çiftin 5 tanesinde araba kazandırıyor" in _alt(kos(kosu)[1], "Araba yokken")


def test_arabasiz_ayirmanin_siniri(kosu, kos):
    _saat(kosu, "I1", 1000.0)
    x = olcu.basabas(olcu.Olcum(**kosu["kollar"]["I4_arabasiz"]), olcu.Olcum(**kosu["kollar"]["I1"]), "ayirma_sn")
    assert f"masada ayırma, İ4 arabasız ile İ1: adet başına ek {rapor.s(x, 1)} saniyede eşit" in _alt(kos(kosu)[1], "Araba yokken")
    _saat(kosu, "I1", 0.0)
    assert "İ4 arabasız ek süre sıfırken de geride" in _alt(kos(kosu)[1], "Araba yokken")


def test_olculen_kol_sayisi(kosu, kos):
    assert f"ölçülen düzen: {len(kosu['kollar'])}, Lumoda'nın bugünkü yolu (İ0) içinde" in _bolum(kos(kosu)[1], "VARSAYIMLAR")


def test_sahne(kosu, kos):
    kod, out, err = kos(kosu)
    assert kod == 0, err
    d, b = kosu["hikaye"]["sahne"], _bolum(out, "SAHNE")
    assert f"{rapor.s(d['goz'])} ayrı göz, {rapor.s(d['koridor'])} koridor" in b and rapor.s(d["dagitim_m"], 1) in b and f"{d['adet']} Tişört" in b
    for x in d["kollar"].values():
        assert rapor.s(x["m"], 1) in b
    # sahnenin dönemdeki yeri: her ölçünün kendisi, dönemdeki karşılığı ve ona eşit ya da küçük olanların payı
    for x in d["yer"].values():
        assert any(rapor.s(x["deger"], h) in y and rapor.s(x["donem"], h) in y and rapor.yd(100 * x["pay"]) in y for y in b.splitlines() for h in (0, 1)), x
    assert f"kapanan {d['parti_i0']['koli']} koli {rapor.s(d['parti_i0']['adet'])} adet taşıyor" in b and "Dakika yalnız yürüyüştür" not in b and "gidiş gidiş yazılan dakikalar" in b


def test_sahne_gunu_sakin_mi(kosu, kos):
    """"Sakin" ve "temsil etmez" yalnız gün en sakin onda birdeyse; değilse sahnenin sırası tek başına yazılır."""
    y = kosu["hikaye"]["sahne"]["yer"]["gun_adet"]
    for pay, sakin in ((0.007, True), (0.10, True), (0.101, False), (0.6, False)):
        y["pay"] = pay
        b = _bolum(kos(kosu)[1], "SAHNE")
        assert ("sakin bir gün" in b, "dönemi temsil etmez" in b, "en sakin %10" in b) == (sakin,) * 3
        assert f"günlerinin {rapor.yd(100 * pay)} kadarında iade bu kadar ya da daha az" in b


def test_gozsuz_iade(kosu, kos):
    x = kosu["hikaye"]["kesif"]["gozlu"]
    assert f"{rapor.s(x['gelen_satir'])} iade satırının hepsinin ({rapor.s(x['adet'])} adet)" in _bolum(kos(kosu)[1], "KEŞİF")
    x["satir"] -= 3
    b = _bolum(kos(kosu)[1], "KEŞİF")
    assert "3 iade satırının ürünü geldiği gün toplama gözünde değildi" in b and "hepsinin" not in b


def test_kucuk_depo_siniri(kosu, kos):
    """Sıranın bu depoya bağlı olduğu, dolu koridor sayısı ve koli başına koridorla SINIRLAR'da yazar."""
    kosu["hikaye"]["kesif"]["dolu_koridor"] = {"11": 134, "12": 406, "13": 189}
    kosu["hikaye"]["ozet"]["I2"]["koli"]["koridor"]["ortalama"] = 8.4
    b = _bolum(kos(kosu)[1], "SINIRLAR")
    assert "729 günün 406 tanesinde mal 12 koridorda" in b and "en az 11, en çok 13" in b and "ortalama 8,4 koridora" in b and "ölçülmedi" in b


def test_cok_buyuk_ve_sinirlar(kosu, kos):
    """İ0 Çok Büyük koli'nin üstünlüğü bulma süresi sayılmadan ve bittiği saniyeyle; İ0 ile İ1'in sayılmayan yürüyüşü SINIRLAR'da."""
    _hepsi(kosu, 1000.0), _saat(kosu, "I0_cok_buyuk", 500.0), _saat(kosu, "I2_buyuk", 550.0)
    kod, out, err = kos(kosu)
    assert kod == 0, err
    o = {ad: olcu.Olcum(**x) for ad, x in kosu["kollar"].items()}
    [x] = [x for x in _bolum(out, "MANŞET").splitlines() if x.startswith("  İ0 Çok Büyük koli Lumoda'nın kuralıdır")]
    assert f"adet başına {rapor.s(olcu.bulma_basabas(o['I0_cok_buyuk'], o['I2_buyuk']), 1)} saniye uzarsa" in x and "sayılmadan" in x
    assert "masadan rezervdeki göze gidip dönmesi sayılmaz" in _bolum(out, "SINIRLAR")
    assert "en çok ne kazandırırdı" not in out and "--- İadeler göz sırasına dizilirse ---" in out


def _demo_satiri(out, *bas):
    return next(x for x in (re.split(r"\s{2,}", a.strip()) for a in _bolum(out, "DEMO").splitlines()) if x[:len(bas)] == list(bas))


def test_demo_tablosu(kosu, kos):
    """Koli boyu ve iki ek sürenin 32 bileşimi; satır toplamlardan yeniden hesaplanır, farklar İ0'a ve Orta kolili İ1'e göredir."""
    kod, out, err = kos(kosu)
    assert kod == 0, err
    o = {ad: olcu.Olcum(**x) for ad, x in kosu["kollar"].items()}
    satirlar = [x for x in (re.split(r"\s{2,}", a.strip()) for a in _bolum(out, "DEMO").splitlines()) if x[0] in ("Orta", "Büyük") and x[1].isdigit()]
    assert [tuple(x[:3]) for x in satirlar if len(x) == 11] == [(b, str(a), str(r)) for b in ("Orta", "Büyük") for a in (0, 5, 10, 15) for r in (0, 5, 10, 15)]
    for koli, ek in (("Orta", ""), ("Büyük", "_buyuk")):
        x = _demo_satiri(out, koli, "5", "15")
        t = {ad: olcu.toplam(o[ad + ek], ayirma_sn=5, arama_sn=15) for ad in ("I2", "I3", "I4")}
        ilk, iki, _ = sorted(t, key=t.get)
        assert x[3:7] == [*(rapor.s(y) for y in t.values()), ilk.replace("I", "İ")]
        assert x[7] == rapor.s(t[iki] - t[ilk])
        assert x[9:] == [rapor.isaretli(t[ilk] - olcu.toplam(o[b])) for b in ("I0", "I1")]


def test_demo_berabere_payi(kosu, kos):
    """İlk ikinin farkı %2'nin altındaysa satır berabere der; %2 ve üstünde demez."""
    for fark, soz in ((19.0, "berabere"), (21.0, "—")):
        for ek in ("", "_buyuk"):
            _saat(kosu, "I2" + ek, 2000.0), _saat(kosu, "I3" + ek, 1000.0 + fark), _saat(kosu, "I4" + ek, 1000.0)
        out = kos(kosu)[1]
        assert _demo_satiri(out, "Orta", "10", "10")[8] == _demo_satiri(out, "Büyük", "10", "10")[8] == soz


def test_demo_ornek_partisi(kosu, kos):
    kod, out, err = kos(kosu)
    assert kod == 0, err
    d, b = kosu["hikaye"]["demo"], _bolum(out, "DEMO")
    assert "kural, düzenlerin sonucu karşılaştırılmadan" in b and f"medyanı {rapor.s(d['medyan_m'], 1)} metre" in b and d["tarih"] in b and f"{rapor.s(d['adet'])} adet" in b
    for ad, x in d["kollar"].items():
        satir = _demo_satiri(out, rapor.ADLAR[ad])
        assert satir[1:] == [*(rapor.s(x["ilk"][a]) for a in ("koli", "adet", "goz")), rapor.s(x["ilk"]["m"], 1), rapor.s(x["ilk"]["dk"], 1), rapor.s(x["parti"]["tur"]), rapor.s(x["parti"]["m"], 1),
                             rapor.s(x["parti"]["dk"], 1)]


def test_korunum_dusunce_rapor_yok(kosu, kos):
    """Her korunum gerçekten ısırır: sayı bozulunca stdout boş, mesaj hangi korunumun düştüğünü söyler."""
    def bozuk(ad, boz):
        k = copy.deepcopy(kosu)
        boz(k)
        kod, out, err = kos(k, kur=False)
        assert kod == 1 and not out and "korunum bozuldu" in err and ad in err, (ad, err)
    bozuk("yayımlanan kaydınkidir", lambda k: k.update(yayimlanan={"saat": 1.0, "yayimlanan": 1.0}))
    bozuk("aynı iadeler", lambda k: k["y2"]["kollar"]["I3"].update(adet=1))
    bozuk("toplamları bileşenlerden", lambda k: k["toplam"].update(I3=1.0))
    bozuk("yıllar ve haftalar", lambda k: k["kollar"]["I3"]["haftalik"][HAFTA].update(km=1.0))
    bozuk("tam haftalar", lambda k: k["pencere"].update(tam_haftalar=[HAFTA]))
    bozuk("K ve manşet kolu", lambda k: k["kalibrasyon"]["secilen"].update(kol="I1"))
    bozuk("seçilen K'sıdır", lambda k: k["K"][str(k["kalibrasyon"]["secilen"]["K"])].update(koli_tl=1.0))
    bozuk("hiçbir partiyi beklemez", lambda k: k["kollar"]["I2"].update(bekleyen_adet=1))
    bozuk("berabere hükmü", lambda k: k["berabere"].update(nedenler=["uydurma"]))
    bozuk("başabaş saniyeleri", lambda k: k["bulma_basabas"]["y2"].update(I1=99.0))
    bozuk("koli ve gidiş özetleri", lambda k: k["hikaye"]["ozet"]["I1"].update(km=1.0))
    bozuk("sahnedeki partinin", lambda k: k["hikaye"]["sahne"]["kollar"]["I2"].update(adet=1))


def test_turkce_bicim(kosu, kos):
    assert [rapor.s(x, o) for x, o in ((1234567, 0), (0.55, 2), (-3.25, 1), (-0.04, 1), (2.5, 0), (None, 0), (float("nan"), 1))] == ["1.234.567", "0,55", "−3,3", "0,0", "3", "—", "—"]
    assert (rapor.yd(1.234), rapor.yd(-3.2), rapor.iyd(3.2), rapor.iyd(0.0), rapor.isaretli(5), rapor.isaretli(-5), rapor.isaretli(0)) == ("%1,2", "−%3,2", "+%3,2", "%0,0", "+5", "−5", "0")
    kod, out, err = kos(kosu)
    assert kod == 0, err
    temiz = re.sub(r"\d{4}-\d\d-\d\d|[RT]\d\d-\d\d-\d-\d|\d\d:\d\d", "", out)
    assert not [m.group() for m in SAYI.finditer(temiz) if not GECERLI.fullmatch(m.group())]
    assert not re.search(r"\d,\d{3},|(?<!\d)-\d|\d\.\d(?!\d\d)", temiz)


def test_sayi_denetimi_yazi_yoksa(tmp_path, monkeypatch, capsys):
    """Denetim bu dizinin yazılarına bakar; yazı yokken uyarır, çıkış 0."""
    assert sayi_denetimi.YAZI_DIZINI.parts[-2:] == ("depo-lojistik", "iade-kolileme") and sayi_denetimi.RAPOR.parent == rapor.KOSU.parent
    monkeypatch.setattr(sayi_denetimi, "YAZI_DIZINI", tmp_path / "yok")
    assert sayi_denetimi.main([]) == 0 and "yazı yok" in capsys.readouterr().err


def test_ozet_kollari_olculen_kollardir():
    from iade_opt.kollar import KOLLAR
    assert set(hikaye.OZET_KOLLARI) <= set(KOLLAR) and set(hikaye.SAHNE_KOLLARI) <= set(hikaye.OZET_KOLLARI) and sb.K_Y2 in sb.K_IZGARA

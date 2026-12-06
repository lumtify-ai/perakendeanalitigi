"""rapor.py: Türkçe biçim, tampon + korunum (bozulunca stdout boş, çıkış 1), eksik ya da eski girdi, bölüm sırası,
manşetin basılan değerlerden farkı, hiç kesmeyen kolun satırı (Ruling R13, R20), kâhin mekanizması, hikâyesiz taslak
(Ruling R-PF3), yıl basmama. Gerçek veri yok (`tests/sahte_rapor`); uçtan uca koşu el ile (`rapor.py >
cikti/rapor.txt`)."""

import re
import statistics
from decimal import Decimal

import pytest

import rapor
import sayi_denetimi
from tests import sahte_rapor


def _metin(tmp_path, g=None, **ek) -> str:
    v = rapor.hazirla(**sahte_rapor.yaz(tmp_path, g), **ek)
    kod, metin = rapor.tamponla(lambda: rapor.govde(v))
    assert kod == 0, metin
    return metin


def _bolum(metin: str, ad: str) -> str:
    bas = metin.index(f"=== {ad} ===")
    son = metin.find("\n=== ", bas + 1)
    return metin[bas:] if son < 0 else metin[bas:son]


def _sayi(metin: str) -> Decimal:
    return Decimal(metin.replace("−", "-").replace("+", "").replace(".", "").replace(",", "."))


_HAZIRLA = rapor.hazirla


def _main(monkeypatch, k: dict, argv: list[str]) -> int:
    monkeypatch.setattr(rapor, "hazirla", lambda kucuk=False, taslak=False: _HAZIRLA(**k, taslak=taslak))
    return rapor.main(argv)


# --------------------------------------------------------------------------- biçim


def test_turkce_bicim():
    assert rapor.s(1234567.891, 2) == "1.234.567,89" and rapor.s(824165) == "824.165"
    assert rapor.s(-3.2, 1) == "−3,2" and rapor.s(-0.0004, 3) == "0,000" and rapor.s(None) == "—"
    assert rapor.s(-632654.98) == "−632.655" and rapor.s(0.11228, 3) == "0,112"
    assert rapor.yd(68.97698) == "%68,98" and rapor.yd(-4.56, 1) == "−%4,6"
    assert rapor.isaretli(1.234, 2) == "+1,23" and rapor.isaretli(-0.001, 2) == "0,00"
    assert rapor.mtl_metni(rapor.fark(2983.25, 2975.56, 2)) == "−7,69 M TL (−7,7)"
    assert rapor.mtl_metni(0.73) == "+0,73 M TL (+0,7)" and rapor.mtl_metni(0.0) == "0,00 M TL (0,0)"
    assert rapor.fark1(37.4949, 38.0251) == 0.5 and rapor.tek_ondalik(-0.05) == -0.1
    assert rapor.yillar("hafta 2025 ve 1999; a2019b; SS25; AW24; 12.024; 20261021") == ["2025", "1999"]


# --------------------------------------------------------------------------- tam rapor


def test_korunumlar_gecer(tmp_path):
    """Sahte oyun.json'un bütün koşuları geçerli: bütün bölümler sırasıyla, korunum tutar, taslak imi yok."""
    m = _metin(tmp_path)
    adlar = [ad for ad, _ in rapor.BOLUMLER]
    assert adlar == ["KEŞİF", "GEÇİŞ", "KESME", "MANŞET", "KÂHİNLER", "TEŞHİS", "DERİNLİK", "SAHNE", "DEMO", "SINIRLAR",
                     "KORUNUM"]
    sira = [m.index(f"=== {ad} ===") for ad in adlar]
    assert sira == sorted(sira)
    assert "denetim tuttu" in _bolum(m, "KORUNUM") and rapor.TASLAK_IMI not in m and "[eksik" not in m
    assert len(rapor.izgara()) == 65
    # yıl ve tarih basılmaz (girdilerde ISO tarihler var), sezonlar alıntılanabilir adlarla
    assert rapor.yillar(m) == [] and "kış sezonu" in m and "yaz sezonu" in m
    assert "karar anı: ilk lansmandan 217 gün önce" in _bolum(m, "KEŞİF")


def test_eski_kosu_reddedilir(tmp_path, capsys, monkeypatch):
    k = sahte_rapor.yaz(tmp_path / "a")
    with pytest.raises(rapor.Eksik, match="ölçüm koduyla"):
        rapor.hazirla(**{**k, "olcum_kodu": "baska"})
    with pytest.raises(rapor.Eksik, match="karar koduyla"):
        rapor.hazirla(**{**k, "karar_kodu": "baska"})
    with pytest.raises(rapor.Eksik, match="analiz.json bugünkü kodla"):
        rapor.hazirla(**{**k, "analiz_kodu": "baska"})
    # bugünkü kodun anahtarı başka (kod, veri ya da sürüm değişti): koşu eski
    eski = lambda ks, c: "x" * 64 if ks.ad == "y2_kural_SS25" else sahte_rapor.beklenen(ks, c)  # noqa: E731
    with pytest.raises(rapor.Eksik, match="y2_kural_SS25: anahtarı bugünkü kodun"):
        rapor.hazirla(**{**k, "anahtar": eski})
    eski_lum = lambda ks, c: "x" * 64 if ks.ad == "y4_lumoda" else sahte_rapor.beklenen(ks, c)  # noqa: E731
    with pytest.raises(rapor.Eksik, match="y4_lumoda: anahtarı bugünkü kodun"):
        rapor.hazirla(**{**k, "anahtar": eski_lum})
    # önbellekte yok
    k2 = sahte_rapor.yaz(tmp_path / "b", onbellek_disi=("kural_d20_AW24",))
    with pytest.raises(rapor.Eksik, match="kural_d20_AW24: .*önbellekte yok"):
        rapor.hazirla(**k2)
    # kesin kipte stdout boş, çıkış 1
    assert _main(monkeypatch, {**k, "olcum_kodu": "baska"}, []) == 1
    yakalanan = capsys.readouterr()
    assert yakalanan.out == "" and "ölçüm koduyla" in yakalanan.err


@pytest.mark.parametrize("boz,mesaj", [
    (lambda g: g["oyun"]["kosular"].__setitem__("y5_kural_AW24", dict(g["oyun"]["kosular"]["kural_AW24"])),
     "y5_kural_AW24 bugünkü ızgarada yok"),
    (lambda g: g["oyun"]["kosular"].pop("y3_model_SS25"), "y3_model_SS25 yok"),
    (lambda g: [g["oyun"]["kosular"].pop(a) for a in list(g["oyun"]["kosular"]) if a.startswith("y4_")], "y4_lumoda yok"),
    (lambda g: g["oyun"]["kosular"]["y1_kural_AW24"].__setitem__("gecerli", False), "y1_kural_AW24: .*gecerli False"),
    (lambda g: g["oyun"]["kosular"]["kahin_talep_AW24"]["korunum"].__setitem__("kesilen_bos", False),
     "kahin_talep_AW24: korunum düştü .*kesilen_bos"),
    (lambda g: g["oyun"]["kosular"]["y2_lumoda"]["sezonlar"]["SS25"]["korunum"].__setitem__("kalan_dengesi", False),
     "y2_lumoda: korunum düştü \\(SS25\\): kalan_dengesi"),
    (lambda g: g["oyun"]["kosular"]["y1_kural_SS25"].__setitem__("lumoda_anahtar", "baska"), "Lumoda koşusuyla"),
    (lambda g: g["kararlar"]["kural_SS25"].__setitem__("anahtar", "baska"), "karar kaydı oyun.json'dakiyle"),
    (lambda g: g["oyun"].__setitem__("durdur", ["kural_AW24: hiç option kesmedi"]), "durdur"),
    (lambda g: g["oyun"]["yollar"].pop("3"), "yollar\\[3\\] yok"),
    (lambda g: g["oyun"]["yollar"]["1"]["gecis_hatasi"].pop("AW24"), "yollar\\[1\\] geçiş hatası yok: AW24"),
    (lambda g: g["analiz"]["lumoda_anahtar"].__setitem__("2", "baska"), "analiz.json yol 2"),
    (lambda g: g["analiz"]["karar_anahtar"].__setitem__("kahin_talep_AW24", "baska"), "analiz.json kahin_talep_AW24"),
], ids=["izgara_disi", "eksik_kosu", "eksik_yol", "gecersiz", "kol_korunum", "lumoda_korunum", "lumoda_anahtar",
        "karar_kaydi", "durdur", "yol_kaydi", "gecis_hatasi", "analiz_lumoda", "analiz_karar"])
def test_eski_ya_da_eksik_girdi_eksik(tmp_path, boz, mesaj):
    g = sahte_rapor.girdiler()
    boz(g)
    with pytest.raises(rapor.Eksik, match=mesaj):
        rapor.hazirla(**sahte_rapor.yaz(tmp_path, g))


@pytest.mark.parametrize("boz", [
    lambda g: g["oyun"]["kosular"]["kural_AW24"]["teshis"].__setitem__("ikameyle_gecen", 1),
    lambda g: g["oyun"]["kosular"]["y2_kural_SS25"]["katki"]["oyun_sezonu"].__setitem__("katki", 1.0),
    lambda g: g["oyun"]["kosular"]["lumoda"]["sezonlar"]["AW24"]["katki"]["oteki"].__setitem__("katki", 1.0),
    lambda g: g["oyun"]["kosular"]["y3_kural_d05_AW24"].__setitem__("katki_fark", -1.0),
    lambda g: g["oyun"]["bedel"]["kural"]["SS25"]["farklar"].__setitem__("4", 5.0),
    lambda g: g["oyun"]["bedel"]["kural"]["toplam"].__setitem__("medyan", -1.0),
    lambda g: g["oyun"]["bedel"]["kahin_talep"]["AW24"].__setitem__("onde_yol", 3),
    lambda g: g["oyun"]["kosular"]["kural_SS25"].__setitem__("kesilen", ["MDL1"]),
    lambda g: g["oyun"]["kosular"]["y1_model_AW24"]["degerle_ozeti"].__setitem__("kes", 2),
    lambda g: g["oyun"]["kosular"]["y1_kahin_pay_SS25"].__setitem__("katki_fark", -1.0),
    lambda g: g["analiz"]["kahinler"]["0"]["AW24"]["kahin_talep"].__setitem__("kes", 0),
    lambda g: g["analiz"]["kahinler"]["2"]["SS25"]["kahin_talep"].__setitem__("kesilen_d_kucuk_q", False),
    lambda g: g["analiz"]["gecis"]["SS25"].__setitem__("zincir", 0.2),
    lambda g: g["oyun"]["yollar"]["0"]["gecis_hatasi"]["AW24"][3].__setitem__("fark", 0.5),
    lambda g: g["analiz"]["kesif"]["SS25"].__setitem__("ilk_alim_ayni", False),
    lambda g: g["analiz"]["kesif"]["AW24"].__setitem__("aday", 209),
    lambda g: g["oyun"]["kosular"]["kahin_talep_AW24"]["artis"].__setitem__("verilen_ek_adet", 480),
    lambda g: g["oyun"]["kosular"]["y2_model_SS25"]["degerle_ozeti"].__setitem__("n", 209),
], ids=["teshis_toplami", "katki_parcalari", "lumoda_parcalari", "katki_fark", "bedel_farki", "bedel_medyani",
        "bedel_onde", "kesilen_listesi", "degerle_kes", "ayni_kosu_fark", "analiz_kahin", "kahin_d_kucuk_q",
        "zincir_payi", "gecis_farki", "ilk_alim", "aday", "artis", "degerle_aday"])
def test_bozulan_toplam_yakalanir(tmp_path, capsys, boz):
    g = sahte_rapor.girdiler()
    boz(g)
    v = rapor.hazirla(**sahte_rapor.yaz(tmp_path, g))
    assert rapor.tamponla(lambda: rapor.govde(v)) == (1, "")
    yakalanan = capsys.readouterr()
    assert yakalanan.out == "" and "korunum bozuldu" in yakalanan.err


def test_main_yil_basarsa_cikis_1(tmp_path, capsys, monkeypatch):
    g = sahte_rapor.girdiler()
    g["hikaye"]["sahne"]["gecen"]["ad"] = "Kazak 2025"
    g["hikaye"]["adaylar"]["AW24"]["satirlar"][0]["ad"] = "Kazak 2025"
    assert _main(monkeypatch, sahte_rapor.yaz(tmp_path, g), []) == 1
    yakalanan = capsys.readouterr()
    assert yakalanan.out == "" and "yıl basıyor (2025)" in yakalanan.err


# --------------------------------------------------------------------------- hikâyesiz taslak (R-PF3)


def test_hikaye_yoksa_kesin_kip_eksik_taslak_cikis_2(tmp_path, capsys, monkeypatch):
    """hikaye.json yokken kesin kip `Eksik` (stdout boş, çıkış 1); `--taslak` SAHNE ve DEMO'yu atlar, öbür bölümler
    tam, sonda TASLAK listesi; çıkış 2 (Ruling R-PF3)."""
    k = sahte_rapor.yaz(tmp_path, hikaye=False)
    with pytest.raises(rapor.Eksik, match="hikaye.json yok"):
        rapor.hazirla(**k)
    assert _main(monkeypatch, k, []) == 1
    assert capsys.readouterr().out == ""
    assert _main(monkeypatch, k, ["--taslak"]) == 2
    m = capsys.readouterr().out
    for ad in ("SAHNE", "DEMO"):
        assert "[eksik: hikaye.json" in _bolum(m, ad)
    for ad in ("KEŞİF", "GEÇİŞ", "KESME", "MANŞET", "KÂHİNLER", "TEŞHİS", "DERİNLİK", "SINIRLAR"):
        assert "[eksik" not in _bolum(m, ad), ad
    assert f"{rapor.TASLAK_IMI}: 1 eksik ya da eski girdi, 2 bölüm atlandı (SAHNE, DEMO" in m
    assert "denetim tuttu" in _bolum(m, "KORUNUM")


def test_taslak_eski_kayitlari_kullanir(tmp_path, capsys, monkeypatch):
    """Taslak eski (bugünkü karar koduyla kurulmamış) kayıtlarla bölümleri basar, eskileri listeler."""
    k = {**sahte_rapor.yaz(tmp_path), "karar_kodu": "baska"}
    assert _main(monkeypatch, k, ["--taslak"]) == 2
    m = capsys.readouterr().out
    assert "MANŞET · kural − Lumoda · kış sezonu" in m and "bugünkü karar koduyla kurulmamış" in m


# --------------------------------------------------------------------------- manşet


_YOL_SATIRI = re.compile(r"^    yol (\d): Lumoda ([\d.,]+) · (\S+(?: %\d+)?) ([\d.,]+) → ([+−]?[\d.,]+) M TL \(([+−]?[\d.,]+)\)$")
_TOPLAM_SATIRI = re.compile(r"^    yol (\d): kış sezonu ([+−]?[\d.,]+) \+ yaz sezonu ([+−]?[\d.,]+) = ([+−]?[\d.,]+) M TL")
_MEDYAN = re.compile(r"^  (?:MANŞET|DERİNLİK) · (.+) − Lumoda · (.+): yol medyanı ([+−]?[\d.,]+) M TL \(([+−]?[\d.,]+)\); "
                     r"(\d+)/(\d+) yolda önde$")


def test_fark_basilan_degerlerden(tmp_path):
    """Manşet farkı basılan iki katkının farkıdır; tek ondalık iki ondalıklının bir kez yuvarlanmışı; medyan ve önde
    yol basılan yol farklarından; toplamın yol farkı basılan iki sezon farkının toplamı."""
    m = _bolum(_metin(tmp_path), "MANŞET") + _bolum(_metin(tmp_path / "b"), "DERİNLİK")
    blok, n_yol, n_toplam, n_medyan = [], 0, 0, 0
    for satir in m.splitlines():
        if y := _YOL_SATIRI.match(satir):
            lu, ko, f, f1 = (_sayi(y.group(i)) for i in (2, 4, 5, 6))
            assert f == ko - lu and Decimal(str(rapor.tek_ondalik(float(f)))) == f1
            blok.append(f)
            n_yol += 1
        elif t := _TOPLAM_SATIRI.match(satir):
            assert _sayi(t.group(2)) + _sayi(t.group(3)) == _sayi(t.group(4))
            blok.append(_sayi(t.group(4)))
            n_toplam += 1
        elif md := _MEDYAN.match(satir):
            assert len(blok) == int(md.group(6)) == 5
            assert _sayi(md.group(3)) == Decimal(str(rapor.yuv(float(statistics.median(blok)), 2)))
            assert int(md.group(5)) == sum(x > 0 for x in blok)
            blok = []
            n_medyan += 1
    assert n_yol == (4 + 3) * 2 * 5 and n_toplam == (4 + 3) * 5 and n_medyan == (4 + 3) * 3


def test_manset_satirlari(tmp_path):
    """Spec §5'in manşeti (model − lumoda) yol medyanıyla basılır, yanında modelin hiç kesmediği satırı (R13, R20);
    kural, kahin_talep, kahin_pay − lumoda aynı biçimde. Yol 0 manşet değildir."""
    m = _bolum(_metin(tmp_path), "MANŞET")
    for kol in rapor.KOLLAR:
        for z in ("kış sezonu", "yaz sezonu", "iki sezon"):
            assert len(re.findall(rf"^  MANŞET · {kol} − Lumoda · {z}: yol medyanı ", m, re.M)) == 1, (kol, z)
    for kol in ("model", "kahin_pay"):
        assert (f"MANŞET · {kol} iki sezonda ve 5 yolun hepsinde 210 option'dan 0'ını kesti: kol Lumoda'nın kendisi "
                f"(koşu anahtarı Lumoda'nınkiyle aynı), {kol} − Lumoda = 0 tanım gereği.") in m
    assert "MANŞET · model − Lumoda · iki sezon: yol medyanı 0,00 M TL (0,0); 0/5 yolda önde" in m
    assert "kahin_talep · kış sezonu: kesilen option (yol 0 · 1 · 2 · 3 · 4) 1 · 0 · 0 · 0 · 0" in m
    assert "MANŞET · kahin_talep − Lumoda · kış sezonu: yol medyanı 0,00 M TL (0,0); 1/5 yolda önde" in m
    # kural: yol 0 −7,69; yol medyanı yol 2'nin farkı (−7,69 + 2 × 0,15 = −7,38), yol 0 değil
    assert "    yol 0: Lumoda 2.983,25 · kural 2.975,56 → −7,69 M TL (−7,7)" in m
    assert "MANŞET · kural − Lumoda · kış sezonu: yol medyanı −7,38 M TL (−7,4); 0/5 yolda önde" in m


def test_kahinler_mekanizmasi(tmp_path):
    k = _bolum(_metin(tmp_path), "KÂHİNLER")
    assert "net = m·S − a·(q − S) − p·m·S" in k and "yalnız D < q olan option kesilebilir" in k
    assert ("KÂHİN · kış sezonu: gerçek talebi planı aşan (D > q) option yol 0: 175/210, ΣD 2.650.000 ÷ Σq 1.532.340 "
            "= 1,73") in k
    assert "KÂHİN · yaz sezonu: gerçek talebi planı aşan (D > q) option yol 0: 182/210" in k
    assert "yol medyanı 173/210" in k
    assert "kahin_talep'in en düşük neti, yol 0: −632.655 TL (1 option'da net < 0, 1 option kesti)" in k


def test_gecis_teshis_kesif(tmp_path):
    m = _metin(tmp_path)
    g = _bolum(m, "GEÇİŞ")
    assert "Gömlek" in g and "zincir payı (bütün olayların havuzu, 5.209 olay) 0,112" in g
    assert "gerçek payın karşılanmayan talep ağırlıklı ortalaması 0,298" in g and "plasebo" in g
    assert "−0,002" in g and "+0,006" in g
    t = _bolum(m, "TEŞHİS")
    assert "ek ilk alım (Ruling R3): 8 option'a istenen 470 adet, verilen 470" in t
    assert "kural · kış sezonu · yol 0: 21 option kesildi" in t
    k = _bolum(m, "KEŞİF")
    assert "MOQ'nun bağladığı option 0" in k and "onlardaki option 46/210" in k
    s = _bolum(m, "SINIRLAR")
    for parca in ("Ruling R17", "Ruling R16", "planın üstündeki satış", "kalan riski yok sayılır", "karmaşıklık maliyeti",
                  "kestirimi düşük"):
        assert parca in s


# --------------------------------------------------------------------------- sayı denetimi


def test_sayi_denetimi_bagli(tmp_path):
    assert sayi_denetimi.YAZI_DIZINI.parts[-3:] == ("yazi", "koleksiyon", "sku-rasyonalizasyonu")
    assert sayi_denetimi.RAPOR == rapor.KOK / "cikti" / "rapor.txt"
    taslak = tmp_path / "rapor.txt"
    taslak.write_text("TASLAK: 1 eksik", encoding="utf-8")
    assert sayi_denetimi.main(["--rapor", str(taslak)]) == 2
    assert sayi_denetimi.main([f"--rapor={taslak}"]) == 2


def test_taslak_analizsiz_oyun_json_bolumlerini_basar(tmp_path, capsys, monkeypatch):
    """analiz.json yokken taslak oyun.json'a dayanan satırları basar (GEÇİŞ tablosu, kâhinlerin kesimleri ve
    netleri), analize dayananları "[eksik: …]" diye geçer."""
    g = sahte_rapor.girdiler()
    g["analiz"] = None
    assert _main(monkeypatch, sahte_rapor.yaz(tmp_path, g), ["--taslak"]) == 2
    m = capsys.readouterr().out
    assert "[eksik: analiz.json" in _bolum(m, "KEŞİF")
    gc = _bolum(m, "GEÇİŞ")
    assert "Gömlek" in gc and "[eksik: analiz.json gecis kış sezonu" not in gc and "[eksik: analiz.json gecis AW24]" in gc
    k = _bolum(m, "KÂHİNLER")
    assert "−632.655" in k and "[eksik: analiz.json kahinler AW24]" in k
    assert "denetim tuttu" in _bolum(m, "KORUNUM")


# --------------------------------------------------------------------------- inceleme 1 düzeltmeleri


_KAHIN_SATIRI = re.compile(r"^  (\d)\s+(\d+)/210\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d,]+)\s", re.M)


def test_kahinler_isleneni_basar(tmp_path):
    """ΣD ve Σq basılır; oran basılan iki tamsayıdan (Inceleme 1, Important 1)."""
    k = _bolum(_metin(tmp_path), "KÂHİNLER")
    satirlar = _KAHIN_SATIRI.findall(k)
    assert len(satirlar) == 2 * 5
    for _, _, _, td, tq, oran in satirlar:
        assert Decimal(str(rapor.yuv(rapor.bolum(int(_sayi(td)), int(_sayi(tq))), 2))) == _sayi(oran)
    assert "  0    175/210  34     2.650.000  1.532.340  1,73" in k


def test_gecis_iddiasi_olcume_bagli(tmp_path, capsys, monkeypatch):
    """SINIRLAR'ın "kestirim düşük" satırı dayanağıyla basılır; ölçüm tutmazsa kesin kip `Eksik`, taslak satırı basmaz
    (Inceleme 1, Important 2)."""
    m = _metin(tmp_path)
    assert "kestirim düşük mü (SINIRLAR'ın dayanağı): evet" in _bolum(m, "GEÇİŞ")
    s = _bolum(m, "SINIRLAR")
    assert "kestirimi düşük çıkıyor" in s and "Ölçüm: kış sezonu: ölçülen 5 yolun en düşüğü yol" in s
    assert "yol 0'da ağırlıklı ortalama kestirim 0,110 ve zincir payı 0,112, gerçeğin ağırlıklı ortalaması 0,298" in s

    def ters(g):                                   # yol 3'ün yaz sezonunda kestirim gerçeğin üstünde
        for r in g["oyun"]["yollar"]["3"]["gecis_hatasi"]["SS25"]:
            r["kestirim"] = r["gercek"] + 0.05
            r["fark"] = 0.05
        return g

    for i, boz in enumerate([ters, lambda g: g["analiz"]["gecis"]["AW24"].__setitem__("kestirim", 0.4) or g]):
        k = sahte_rapor.yaz(tmp_path / f"t{i}", boz(sahte_rapor.girdiler()))
        assert _main(monkeypatch, k, []) == 1
        y = capsys.readouterr()
        assert y.out == "" and "kestirim düşük' iddiası ölçümle tutmuyor" in y.err
        assert _main(monkeypatch, k, ["--taslak"]) == 2
        m = capsys.readouterr().out
        assert "kestirimi düşük çıkıyor" not in _bolum(m, "SINIRLAR")
        assert "iddiası ölçümle tutmuyor, basılmadı" in _bolum(m, "SINIRLAR")
        assert "dayanağı): HAYIR" in _bolum(m, "GEÇİŞ")


def test_basilan_sabitler_koddan(tmp_path, monkeypatch):
    """GEÇİŞ'in pencere günü ve olay eşiği, KEŞİF'in doluluk eşiği sabitlerden basılır (Inceleme 1, M1)."""
    monkeypatch.setattr(rapor.kaynak, "GECMIS_GUN", 400)
    monkeypatch.setattr(rapor.sabitler, "GECIS_EN_AZ_OLAY", 250)
    monkeypatch.setattr(rapor.analiz, "DOLU_ESIGI", 0.98)
    m = _metin(tmp_path)
    assert "karar anından önceki 400 günün" in m and "(≥ 250 olay)" in m and "kullanımı ≥ %98 olan" in m


def test_onde_sayisi_ham_farkla_ayni(tmp_path, capsys, monkeypatch):
    """Ham farkı (0, 5.000 TL) olan yol basılı 0,00'da "önde" sayılmaz: basılan önde sayısı ham farklardan
    sayılandan ayrılırsa kesin kip `Eksik`, taslak uyarı basar (Inceleme 1, M2)."""
    g = sahte_rapor.girdiler()
    ks = g["oyun"]["kosular"]
    e = ks["y4_kural_SS25"]
    lk = ks["y4_lumoda"]["sezonlar"]["SS25"]["katki"]["katki"]
    e["katki"] = sahte_rapor._katki(lk + 3_000.0)
    e["katki_fark"] = e["katki"]["katki"] - lk
    e["teshis"]["kalan_alis"] = e["katki"]["kalan_alis"]
    g["oyun"]["bedel"] = rapor.oyun.bedel_tablosu(ks)
    k = sahte_rapor.yaz(tmp_path, g)
    assert _main(monkeypatch, k, []) == 1
    y = capsys.readouterr()
    assert y.out == "" and "basılan önde yol sayısı 0 ≠ ham farklardan 1" in y.err
    assert _main(monkeypatch, k, ["--taslak"]) == 2
    assert "[uyarı: MANŞET kural SS25: basılan önde yol sayısı 0 ≠ ham farklardan 1" in capsys.readouterr().out


def test_artis_yoksa_kesin_kip_eksik(tmp_path, capsys, monkeypatch):
    """Kesen koşunun `artis`'i yoksa kesin kip `Eksik`; taslak "—" basar (Inceleme 1, M3)."""
    g = sahte_rapor.girdiler()
    g["oyun"]["kosular"]["kural_AW24"].pop("artis")
    k = sahte_rapor.yaz(tmp_path, g)
    assert _main(monkeypatch, k, []) == 1
    y = capsys.readouterr()
    assert y.out == "" and "kural_AW24 artis yok" in y.err
    assert _main(monkeypatch, k, ["--taslak"]) == 2
    assert "ek ilk alım (Ruling R3): — option'a istenen — adet" in _bolum(capsys.readouterr().out, "TEŞHİS")


def test_kesin_kipte_eksik_alan_eksik_mesaji(tmp_path, capsys, monkeypatch):
    """Kesin kipte bir bölümün KeyError/TypeError'u traceback değil `Eksik` (stdout boş, çıkış 1; Inceleme 1, M5)."""
    g = sahte_rapor.girdiler()
    g["oyun"]["kosular"]["kural_AW24"]["teshis"].pop("moq_fazlasi")
    assert _main(monkeypatch, sahte_rapor.yaz(tmp_path, g), []) == 1
    y = capsys.readouterr()
    assert y.out == "" and "Eksik" in y.err and ("KESME" in y.err or "TEŞHİS" in y.err)
    assert "moq_fazlasi" in y.err


def test_hikaye_lumoda_anahtari_zorunlu(tmp_path):
    """hikaye.json `lumoda_anahtar` taşımalı ve yol 0 Lumoda'nınki olmalı (Ruling R21)."""
    for i, (deger, mesaj) in enumerate(((None, "hikaye.json lumoda_anahtar yok"),
                                          ("baska", "yol 0 Lumoda koşusundan değil"))):
        g = sahte_rapor.girdiler()
        if deger is None:
            g["hikaye"].pop("lumoda_anahtar")
        else:
            g["hikaye"]["lumoda_anahtar"] = deger
        with pytest.raises(rapor.Eksik, match=mesaj):
            rapor.hazirla(**sahte_rapor.yaz(tmp_path / str(i), g))

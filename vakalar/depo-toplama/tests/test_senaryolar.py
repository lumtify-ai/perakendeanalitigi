"""senaryolar.py: demo dosyasının şeması, kartların raporun DEMO satırlarından gelmesi, planda çizilen yolların
ölçülen metreyi vermesi, koşul cümlesi ve eksik alanın açık hatası. Küçük, elle hesaplanan bir demo üstünde; gerçek
dosyalar varsa onlar da sınanır."""

import copy
import json
import re

import pytest
import sahte_kosu

import rapor
import senaryolar
from toplama_opt import hikaye

DEPO = {"koridor_x": [1.5 + 3 * i for i in range(16)], "raf_y": [round(0.7 + 1.4 * j, 1) for j in range(26)], "sevk": [24.0, -7.0], "boy": 36.4}
# Elle: göz 44 = 2. koridor (x 4,5), 19. raf (y 25,9); göz 242 = 10. koridor (x 28,5), 9. raf (y 11,9). Sevkten 44'e
# 7 + 19,5 + 25,9 = 52,4; 44'ten 242'ye arkadan 24 + 10,5 + 24,5 = 59 (önden 61,8); 242'den sevke 23,4.
UZAK = {"g": [44, 242], "m": 134.8, "dk": 3.15, "n": 1, "b": 660.5}
TEK = {"g": [44], "m": 104.8, "dk": 2.5, "n": 1, "b": 661.0}
YAKIN = {"g": [242, 245], "m": 55.2, "dk": 1.25, "n": 1, "b": 662.0}   # aynı koridor: 23,4 + 4,2 + 27,6
SUTUN = {"tur_sayisi": "tur", "toplanan_siparis": "sipariş", "yurunen_metre": "yürüyüş m", "toplama_dakika": "süre dk",
         "siparis_basina_metre": "sipariş başına m", "siparis_basina_dakika": "sipariş başına dk", "gec_siparis": "geç"}
ONDALIK = {"yurunen_metre": 1, "toplama_dakika": 1, "siparis_basina_metre": 1, "siparis_basina_dakika": 2}


def ornek_demo(ucuncu="K5", gecti=True):
    return {"saat": 11, "depo": copy.deepcopy(DEPO), "kollar": {
        "K0": {"turlar": [dict(UZAK), dict(TEK), dict(YAKIN)], "gec": 1, "manset_gec": {"magaza": 20, "online": 3100}, "gecti": True},
        "K2": {"turlar": [UZAK | {"n": 2}], "gec": 0, "manset_gec": {"magaza": 12, "online": 4012}, "gecti": False},
        ucuncu: {"turlar": [UZAK | {"n": 4}], "gec": 0, "manset_gec": {"magaza": 0, "online": 3000}, "gecti": gecti}}}


def _rapor_metni(tmp_path, capsys, demo) -> str:
    k = sahte_kosu.kosu()
    k["demo"]["kollar"] = {ad: hikaye.demo_toplam(x["turlar"]) | {"gec": x["gec"]} for ad, x in demo["kollar"].items()}
    kod = rapor.main(["--kosu", str(sahte_kosu.yaz(tmp_path, k, demo))])
    c = capsys.readouterr()
    assert kod == 0, c.err
    return c.out


def rapordan_eksik(icerik: dict, kollar: dict, metin: str) -> list[str]:
    """Raporun DEMO tablosunda kendi sütununda (`SUTUN`) durmayan her kart değeri; boş liste = hepsi raporda."""
    satirlar = re.search(r"=== DEMO ===\n(.*?)(?=\n=== |\Z)", metin, re.S).group(1).splitlines()
    [baslik] = [re.split(r"\s{2,}", x.strip()) for x in satirlar if x.strip().startswith("kol  ")]
    eksik = []
    for anahtar, ad in kollar.items():
        [hucre] = [re.split(r"\s{2,}", x.strip()) for x in satirlar if x.strip().startswith(rapor.ADLAR[ad] + "  ")]
        satir = dict(zip(baslik, hucre, strict=True))
        eksik += [f"{anahtar}: {kart} = {b}" for kart, x in icerik["sonuclar"][anahtar]["ozet"].items()
                  if satir[SUTUN[kart]] != (b := rapor.s(x, ONDALIK.get(kart, 0)))]
    return eksik


def manset_gec_eksik(demo: dict, metin: str) -> list[str]:
    """Demonun `manset_gec`'inden raporun YOLLAR bölümünde kolun yol 0 satırında durmayanlar (ANA TABLO yol medyanıdır)."""
    bolum = re.search(r"=== YOLLAR ===\n(.*?)(?=\n=== |\Z)", metin, re.S).group(1)
    eksik = []
    for ad, kol in demo["kollar"].items():
        satirlar = re.search(rf"--- {rapor.ADLAR[ad]} ---\n(.*?)(?=\n--- |\Z)", bolum, re.S).group(1).splitlines()
        baslik, yol0 = (re.split(r"\s{2,}", x.strip()) for x in satirlar[:2])
        satir = dict(zip(baslik, yol0, strict=True))
        assert satir["yol"] == "0"
        eksik += [f"{ad}: {t} = {rapor.s(n)}" for t, n in kol["manset_gec"].items()
                  if satir[{"magaza": "geç mağaza", "online": "geç online"}[t]] != rapor.s(n)]
    return eksik


def test_sema_ve_boyut(tmp_path):
    d = senaryolar.uret(ornek_demo(), surum="abc1234")
    assert set(d) == {"surum", "parametreler", "aciklama", "sonuclar"} and d["surum"] == "abc1234"
    [p] = d["parametreler"]
    assert p["ad"] == "yontem" and list(d["sonuclar"]) == p["degerler"] == list(p["deger_etiketleri"]) and len(p["degerler"]) == 3
    for r in d["sonuclar"].values():
        assert set(r) == {"ozet", "satirlar", "plan"} and r["satirlar"] == [] and list(r["ozet"]) == list(SUTUN)
        assert set(r["plan"]) == {"yontem", "kosul", "koridorlar", "raflar", "boy", "sevk", "turlar", "ornek"}
    assert senaryolar.uret(ornek_demo(), surum="abc1234") == d
    yol = senaryolar.yaz(d, tmp_path / "demo.json")
    assert yol.stat().st_size < senaryolar.BUTCE and json.loads(yol.read_text(encoding="utf-8")) == d
    assert not re.search(r"\b(?:19|20)\d{2}\b|K\d", senaryolar.metin(d))   # tarih ve kol kodu sayfaya gitmez


@pytest.mark.parametrize("kol", ["K1", "K3", "K4", "K5"])
def test_ucuncu_kol_veriden(kol):
    """Üçüncü sonuç, demo dosyasındaki üçüncü koldur; adı ve anlatımı onunkidir."""
    d = senaryolar.uret(ornek_demo(kol), surum="x")
    p = d["parametreler"][0]
    ad, yontem = senaryolar.YONTEMLER[kol]
    son = p["degerler"][2]
    assert p["deger_etiketleri"][son] == ad and d["sonuclar"][son]["plan"]["yontem"] == yontem
    assert len(set(p["deger_etiketleri"].values())) == 3


def test_kartlar_rapordan(tmp_path, capsys):
    demo = ornek_demo()
    metin = _rapor_metni(tmp_path, capsys, demo)
    d = senaryolar.uret(demo, surum="x")
    kollar = dict(zip(d["sonuclar"], demo["kollar"]))
    assert rapordan_eksik(d, kollar, metin) == []
    tek = next(iter(d["sonuclar"]))
    assert list(d["sonuclar"][tek]["ozet"].values()) == [3, 3, 294.8, 6.9, 98.3, 2.3, 1]
    d["sonuclar"][tek]["ozet"]["gec_siparis"] = 3
    assert rapordan_eksik(d, kollar, metin) == [f"{tek}: gec_siparis = 3"]


def test_manset_gec_rapordan(tmp_path, capsys):
    demo, k = ornek_demo(), sahte_kosu.kosu()
    for ad, kol in demo["kollar"].items():
        kol["manset_gec"] = {t: k["manset"][ad][0][f"kesimi_kacan_{t}"] for t in ("magaza", "online")}
    metin = _rapor_metni(tmp_path, capsys, demo)
    assert manset_gec_eksik(demo, metin) == []
    demo["kollar"]["K2"]["manset_gec"]["online"] += 1
    [eksik] = manset_gec_eksik(demo, metin)
    assert eksik.startswith("K2: online")


def _boy(yol):
    return sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(yol, yol[1:]))


def test_yollar_olculen_metre():
    """Çizilen yol sevkten çıkıp döner, koridor ve ara koridor dışına çıkmaz, boyu ölçülen metredir."""
    demo = ornek_demo()
    d = senaryolar.uret(demo, surum="x")
    for r, x in zip(d["sonuclar"].values(), demo["kollar"].values()):
        p = r["plan"]
        assert len(p["turlar"]) == r["ozet"]["tur_sayisi"]
        for t, kaynak in zip(p["turlar"], x["turlar"], strict=True):
            assert t["yol"][0] == t["yol"][-1] == [24.0, -7.0] and _boy(t["yol"]) == pytest.approx(kaynak["m"], abs=.01)
            assert t["gozler"] == [[DEPO["koridor_x"][g // 26], DEPO["raf_y"][g % 26]] for g in kaynak["g"]]
            for a, b in zip(t["yol"], t["yol"][1:]):
                dikey = a[0] == b[0] and (a[0] in DEPO["koridor_x"] or a[0] == 24.0 and max(a[1], b[1]) <= 0)
                assert dikey or a[1] == b[1] and a[1] in (0, 36.4), (a, b)
    t = d["sonuclar"][next(iter(d["sonuclar"]))]["plan"]["turlar"][0]["yol"]
    assert [4.5, 36.4] in t and [28.5, 36.4] in t                     # arkadan dolaşır: orası daha kısa
    demo["kollar"]["K2"]["turlar"][0]["m"] = 140.0
    with pytest.raises(RuntimeError, match="K2.*140"):
        senaryolar.uret(demo, surum="x")


def test_ornek_tur_ortadaki():
    """Örnek tur, metresi ortada olandır (elle seçilmez)."""
    d = senaryolar.uret(ornek_demo(), surum="x")
    p = next(iter(d["sonuclar"].values()))["plan"]
    assert p["turlar"][p["ornek"]]["gozler"] == [[4.5, 25.9]]         # 55,2 < 104,8 < 134,8


def test_kosul_cumlesi():
    """Koşulu tutmayan yöntemin geç sayısı Lumoda'nınkiyle yanında yazar; yayımlanan dünyada aşmıyorsa o da söylenir."""
    tek, sira, son = (r["plan"]["kosul"] for r in senaryolar.uret(ornek_demo(), surum="x")["sonuclar"].values())
    assert tek is None and "tutmadı" in sira and "4.012 online sipariş ve 12 mağaza emri" in sira and "3.100 ve 20" in sira
    assert "kartlardaki saatin değil, ölçülen dönemin tamamının" in sira and senaryolar.BASKA_DUNYADA not in sira
    assert "tuttu" in son and not re.search(r"\d", son)
    son = list(senaryolar.uret(ornek_demo(gecti=False), surum="x")["sonuclar"].values())[2]["plan"]["kosul"]
    assert "tutmadı" in son and "3.000 online sipariş ve 0 mağaza emri" in son and senaryolar.BASKA_DUNYADA in son
    # `gecti` tek ölçümdeki aşımla da düşer: cümle dördünde birden aşıldığını söylemez
    assert "öbür dört ölçümün en az birinde" in senaryolar.BASKA_DUNYADA


def test_aciklama_saati_ve_siparis_farkini_soyler():
    """Üç sonucun siparişleri, sayıları eşit çıksa da aynı değildir; ölçü sipariş başına süredir (ayırma dahil)."""
    demo = ornek_demo()
    demo["kollar"]["K2"]["turlar"][0]["n"] = demo["kollar"]["K5"]["turlar"][0]["n"] = 3
    for d in (senaryolar.uret(ornek_demo(), surum="x"), senaryolar.uret(demo, surum="x")):
        saat, siparis, doluluk = d["aciklama"]
        assert "üçerlidir" in doluluk and "yirmiye kadar" in doluluk and "yakınlıktan değil" in doluluk
        assert "11:00 ile 12:00 arasında" in saat
        assert "tam aynı siparişleri göstermez" in siparis and "sipariş başına süreye" in siparis and "ayırma" in siparis


def test_doluluk_notu_kosuya_uyar():
    """Notun üç ve yirmisi kodun değerleridir; not yalnız ayrıştırmanın ölçtüğü düzende (K5) basılır."""
    kal = json.loads((senaryolar.CIKTI / "kalibrasyon.json").read_text(encoding="utf-8")) if (senaryolar.CIKTI / "kalibrasyon.json").exists() else None
    assert kal is None or kal["kollar"]["K2"]["ayar"]["n"] == 3
    assert senaryolar.rapor.sb.EN_COK_SIPARIS == 20
    assert senaryolar.DOLULUK_NOTU not in senaryolar.uret(ornek_demo("K4"), surum="x")["aciklama"]


@pytest.mark.parametrize("alan", ["gec", "manset_gec", "gecti"])
def test_eksik_alan(alan):
    demo = ornek_demo()
    del demo["kollar"]["K5"][alan]
    with pytest.raises(rapor.Eksik, match=rf"K5.*{alan}.*kosucu olc"):
        senaryolar.uret(demo, surum="x")


def test_bos_ya_da_yanlis_kollar():
    demo = ornek_demo()
    demo["kollar"]["K5"]["turlar"] = []
    with pytest.raises(rapor.Eksik, match="K5.*tur yok"):
        senaryolar.uret(demo, surum="x")
    demo = ornek_demo()
    del demo["kollar"]["K2"]
    with pytest.raises(rapor.Eksik, match="K0, K2"):
        senaryolar.uret(demo, surum="x")


def test_main_kosudan(tmp_path, monkeypatch, capsys):
    """Tek komut: koşudan yazar; koşu eksikse dosyaya dokunmaz, çıkış 1."""
    k, demo = sahte_kosu.kosu(), ornek_demo()
    hedef = tmp_path / "site.json"
    monkeypatch.setattr(senaryolar, "HEDEF", hedef)
    monkeypatch.setattr(rapor, "KOSU", sahte_kosu.yaz(tmp_path, k, demo))
    assert senaryolar.main() == 0
    yazilan = json.loads(hedef.read_text(encoding="utf-8"))
    assert yazilan == senaryolar.uret(demo, surum=yazilan["surum"])
    del demo["kollar"]["K2"]["gec"]
    sahte_kosu.yaz(tmp_path, k, demo)
    hedef.unlink()
    capsys.readouterr()
    assert senaryolar.main() == 1 and not hedef.exists() and "K2" in capsys.readouterr().err


def test_butce(monkeypatch):
    monkeypatch.setattr(senaryolar, "BUTCE", 100)
    with pytest.raises(ValueError, match="bütçeyi aşıyor"):
        senaryolar.metin(senaryolar.uret(ornek_demo(), surum="x"))


# Gerçek dosyalar (git dışı cikti/ varsa): sitedeki demo dosyası koşudan üretilenle aynı, kartları rapor.txt'de.
@pytest.mark.skipif(not all((senaryolar.CIKTI / ad).exists() for ad in ("demo.json", "rapor.txt")), reason="koşu çıktısı yok")
def test_site_dosyasi_kosudan_ve_rapordan():
    site = json.loads(senaryolar.HEDEF.read_text(encoding="utf-8"))
    demo = json.loads((senaryolar.CIKTI / "demo.json").read_text(encoding="utf-8"))
    assert site == senaryolar.uret(demo, surum=site["surum"]), "site demo dosyası eski: python senaryolar.py"
    metin = (senaryolar.CIKTI / "rapor.txt").read_text(encoding="utf-8")
    assert rapordan_eksik(site, dict(zip(site["sonuclar"], demo["kollar"])), metin) == [] == manset_gec_eksik(demo, metin)

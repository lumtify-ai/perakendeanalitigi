"""senaryolar.py: demo dosyasının şeması, kartların raporun DEMO satırlarından gelmesi, harita (sefer başına bir
çizgi) ve boyut bütçesi. Sahte koşu (tests/sahte_kosu.py) üstünde; gerçek dosyalar varsa onlar da sınanır."""

import json
import re

import pytest

import rapor
import sahte_kosu
import senaryolar

# Kartın raporda basılış biçimi (rapor.demo): adetler tam sayı, taşıma bin TL bir ondalık, doluluk yüzde bir ondalık
BICIM = {"sefer_sayisi": rapor.s, "kiralik_sefer": rapor.s, "tasima_bin_tl": lambda x: rapor.s(x, 1),
         "hacim_doluluk_yuzde": lambda x: rapor.yd(x, 1), "parsiyel_teslimat": rapor.s, "gec_teslimat": rapor.s}


def _rapor_metni(tmp_path, capsys, k) -> str:
    kod = rapor.main(["--kosu", str(sahte_kosu.yaz(tmp_path, k))])
    c = capsys.readouterr()
    assert kod == 0, c.err
    return c.out


def demo_satirlari(metin: str) -> dict[str, list[str]]:
    """Raporun DEMO bölümünde kol başına tablo satırının hücreleri (iki ya da daha çok boşlukla ayrılır)."""
    m = re.search(r"=== DEMO ===\n(.*?)(?=\n=== |\Z)", metin, re.S)
    assert m, "raporda DEMO bölümü yok"
    satirlar = {}
    for ad in senaryolar.KOLLAR.values():
        bulunan = [x for x in m.group(1).splitlines() if x.strip().startswith(rapor.ADLAR[ad] + "  ")]
        assert len(bulunan) == 1, (ad, bulunan)
        satirlar[ad] = re.split(r"\s{2,}", bulunan[0].strip())
    return satirlar


def rapordan_eksik(icerik: dict, metin: str) -> list[str]:
    """Raporun DEMO satırında bulunmayan her kart değeri (`kol: kart = değer`); boş liste = hepsi raporda."""
    satirlar = demo_satirlari(metin)
    eksik = []
    for kol, ad in senaryolar.KOLLAR.items():
        for kart, deger in icerik["sonuclar"][kol]["ozet"].items():
            if BICIM[kart](deger) not in satirlar[ad]:
                eksik.append(f"{kol}: {kart} = {BICIM[kart](deger)}")
    return eksik


def test_demo_sema_ve_boyut(tmp_path):
    k = sahte_kosu.kosu()
    d = senaryolar.uret(k["demo"], surum="abc1234")
    assert set(d) == {"surum", "parametreler", "sonuclar"} and d["surum"] == "abc1234"
    assert [p["ad"] for p in d["parametreler"]] == ["kol"]
    p = d["parametreler"][0]
    assert p["degerler"] == ["lumoda", "k2", "k5"] and set(p["deger_etiketleri"]) == set(p["degerler"])
    assert list(d["sonuclar"]) == p["degerler"]
    for kol, r in d["sonuclar"].items():
        assert set(r) == {"ozet", "satirlar", "harita"} and r["satirlar"] == []
        assert list(r["ozet"]) == list(senaryolar.KARTLAR), kol
        assert set(r["harita"]) == {"depo", "magazalar", "seferler", "parsiyel"}
    assert senaryolar.uret(k["demo"], surum="abc1234") == d                       # belirlenimci
    yol = senaryolar.yaz(d, tmp_path / "demo.json")
    assert yol.stat().st_size < senaryolar.BUTCE and json.loads(yol.read_text(encoding="utf-8")) == d


def test_demo_degerleri_rapordan(tmp_path, capsys):
    """Her kart değeri raporun DEMO bölümünde o kolun satırında, raporun bastığı biçimle durur."""
    k = sahte_kosu.kosu()
    metin = _rapor_metni(tmp_path, capsys, k)
    d = senaryolar.uret(k["demo"], surum="x")
    assert rapordan_eksik(d, metin) == []
    oz = d["sonuclar"]["k5"]["ozet"]
    assert (oz["sefer_sayisi"], oz["kiralik_sefer"], oz["tasima_bin_tl"], oz["hacim_doluluk_yuzde"],
            oz["parsiyel_teslimat"], oz["gec_teslimat"]) == (2, 0, 639.5, 30.6, 4, 11)
    # bozulan bir değer yakalanır (rapor başka bir sayı basıyor)
    d["sonuclar"]["k2"]["ozet"]["tasima_bin_tl"] = 718.5
    assert rapordan_eksik(d, metin) == ["k2: tasima_bin_tl = 718,5"]


def test_harita_sefer_sayisi():
    """Sefer başına tam bir çizgi (depodan, mağazaları sırasıyla gezerek); kiralık bayrağı ve parsiyel
    mağazaların konumu koşudan; mağazalar bütün mağazalar."""
    k = sahte_kosu.kosu()
    d = senaryolar.uret(k["demo"], surum="x")
    konum = sahte_kosu.KONUM
    for kol, ad in senaryolar.KOLLAR.items():
        r, kaynak = d["sonuclar"][kol], k["demo"]["kollar"][ad]
        h = r["harita"]
        assert len(h["seferler"]) == r["ozet"]["sefer_sayisi"] == len(kaynak["seferler"])
        assert sum(sf["kiralik"] for sf in h["seferler"]) == r["ozet"]["kiralik_sefer"]
        assert h["depo"] == konum["depo"]
        assert h["magazalar"] == [konum["magazalar"][m] for m in sorted(konum["magazalar"])]
        for sf, ks in zip(h["seferler"], kaynak["seferler"]):
            assert sf["noktalar"] == [konum["depo"], *(konum["magazalar"][m] for m in ks["magazalar"])]
            assert sf["tip"] == ks["arac_tipi"] and sf["kiralik"] == ks["kiralik"]
        assert h["parsiyel"] == [konum["magazalar"]["M004"]]
    # sefer listesi ölçümle tutmazsa üretim durur
    k["demo"]["kollar"]["K2"]["seferler"].pop()
    with pytest.raises(RuntimeError, match="K2"):
        senaryolar.uret(k["demo"], surum="x")


def test_demo_butce(monkeypatch):
    monkeypatch.setattr(senaryolar, "BUTCE", 100)
    with pytest.raises(ValueError, match="bütçeyi aşıyor"):
        senaryolar.metin(senaryolar.uret(sahte_kosu.kosu()["demo"], surum="x"))


# Gerçek dosyalar (git dışı cikti/ varsa): sitedeki demo dosyası koşudan üretilen içerikle aynı, kartları
# rapor.txt'nin DEMO satırlarında.
_GERCEK = pytest.mark.skipif(not (senaryolar.CIKTI / "kosu.json").exists()
                             or not (senaryolar.CIKTI / "rapor.txt").exists() or not senaryolar.HEDEF.exists(),
                             reason="cikti/kosu.json, cikti/rapor.txt ya da site demo dosyası yok")


@_GERCEK
def test_site_dosyasi_kosudan_ve_rapordan():
    site = json.loads(senaryolar.HEDEF.read_text(encoding="utf-8"))
    kosu = json.loads((senaryolar.CIKTI / "kosu.json").read_text(encoding="utf-8"))
    beklenen = senaryolar.uret(kosu["demo"], surum=site["surum"])
    assert site == beklenen, "site demo dosyası eski: python senaryolar.py"
    assert rapordan_eksik(site, (senaryolar.CIKTI / "rapor.txt").read_text(encoding="utf-8")) == []

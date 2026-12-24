"""senaryolar.py: demo dosyasının şeması, kartların raporun DEMO satırlarından gelmesi, planda çizilen yolların ölçülen
metreyi vermesi, gözlerin boya sınıfları ve sayfaya tarih geçmemesi. Küçük, elle hesaplanan bir demo üstünde; gerçek
dosyalar varsa onlar da sınanır."""

import copy
import json
import re

import pytest

import rapor
import senaryolar

DEPO = {"koridor_x": [1.5 + 3 * i for i in range(16)], "raf_y": [round(0.7 + 1.4 * j, 1) for j in range(26)], "sevk": [24.0, -7.0], "boy": 36.4,
        "goz_duzeni": [16, 26, 4, 2]}
# Elle: durak 44 = 2. koridor (x 4,5), 19. raf (y 25,9); durak 242 = 10. koridor (x 28,5), 9. raf (y 11,9). Sevkten 44'e
# 7 + 19,5 + 25,9 = 52,4; 44'ten 242'ye arkadan 24 + 10,5 + 24,5 = 59 (önden 61,8); 242'den sevke 23,4.
UZAK = {"g": [44, 242], "s": [[4], [1, 4]], "m": 134.8, "dk": 3.15, "n": 1, "b": 840.5}
TEK = {"g": [44], "s": [[2]], "m": 104.8, "dk": 2.5, "n": 1, "b": 841.0}
YAKIN = {"g": [242, 245], "s": [[1], [3]], "m": 55.2, "dk": 1.25, "n": 1, "b": 842.0}   # aynı koridor: 23,4 + 4,2 + 27,6
SUTUN = {"tur_sayisi": "tur", "toplanan_siparis": "sipariş", "yurunen_metre": "yürüyüş m", "toplama_dakika": "süre dk",
         "siparis_basina_dakika": "sipariş başına dk", "gec_siparis": "geç"}
ONDALIK = {"yurunen_metre": 1, "toplama_dakika": 1, "siparis_basina_dakika": 2}
ANAHTARLAR = [f"{y}|{d}" for y in ("tek-tek", "dolu-araba") for d in ("lumoda", "yakin", "yakin-alcak")]


def satirlar(**dolu):
    """3.328 gözün satırı; `dolu`: göz sırası -> satır."""
    x = [0] * 3328
    for i, n in dolu.items():
        x[int(i[1:])] = n
    return x


def _kol(turlar, gecti=True):
    return {"turlar": copy.deepcopy(turlar), "gec": 0, "manset_gec": {"magaza": 1, "online": 2}, "gecti": gecti,
            "satir": satirlar(g0=1, g1=49, g2=50, g7=199, g8=200, g3327=604)}


def ornek_demo():
    araba = [UZAK | {"n": 4}]
    return {"gun": "20250706", "saat": 14, "hafta": 2, "depo": copy.deepcopy(DEPO), "kollar": {
        "T": {"Y0": _kol([UZAK, TEK, YAKIN]), "Y1": _kol([YAKIN]), "Y2": _kol([TEK | {"dk": 1.2}])},
        "D": {"Y0": _kol(araba), "Y1": _kol([TEK | {"n": 4}]), "Y2": _kol([YAKIN | {"n": 4}])}}}


def _bolum(metin: str, ad: str) -> list[str]:
    demo = re.search(r"=== DEMO ===\n(.*?)(?=\n=== |\Z)", metin, re.S).group(1)
    return re.search(rf"--- {ad}: o saatin turları ---\n(.*?)(?=\n--- |\Z)", demo, re.S).group(1).splitlines()


def rapordan_eksik(icerik: dict, metin: str) -> list[str]:
    """Raporun DEMO tablolarında kendi sütununda durmayan her kart ve kat sayısı; boş liste = hepsi raporda."""
    eksik = []
    for anahtar, r in icerik["sonuclar"].items():
        yontem, yerlesim = anahtar.split("|")
        tablo = [re.split(r"\s{2,}", x.strip()) for x in _bolum(metin, rapor.YONTEM[senaryolar.YONTEMLER[yontem][0]])]
        [hucre] = [x for x in tablo if x[0] == rapor.ADLAR[senaryolar.YERLESIMLER[yerlesim][0]]]
        satir = dict(zip(tablo[0], hucre, strict=True))
        beklenen = {SUTUN[kart]: rapor.s(x, ONDALIK.get(kart, 0)) for kart, x in r["ozet"].items()}
        beklenen |= {f"{i}. seviye satır": rapor.s(k["satir"]) for i, k in enumerate(r["plan"]["katlar"], 1)}
        eksik += [f"{anahtar}: {ad} = {b}" for ad, b in beklenen.items() if satir[ad] != b]
    return eksik


def _metinler(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    return [m for y in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else []) for m in _metinler(y)]


def test_sema_ve_boyut(tmp_path):
    d = senaryolar.uret(ornek_demo(), surum="abc1234")
    assert set(d) == {"surum", "parametreler", "aciklama", "sonuclar"} and d["surum"] == "abc1234"
    assert [p["ad"] for p in d["parametreler"]] == ["yontem", "yerlesim"] and list(d["sonuclar"]) == ANAHTARLAR
    for p in d["parametreler"]:
        assert list(p["deger_etiketleri"]) == p["degerler"]
    for r in d["sonuclar"].values():
        assert set(r) == {"ozet", "satirlar", "plan"} and r["satirlar"] == [] and list(r["ozet"]) == list(SUTUN)
        assert set(r["plan"]) == {"yontem", "kosul", "koridorlar", "raflar", "boy", "sevk", "turlar", "ornek", "katlar", "boya"}
    assert senaryolar.uret(ornek_demo(), surum="abc1234") == d
    yol = senaryolar.yaz(d, tmp_path / "demo.json")
    assert yol.stat().st_size < senaryolar.BUTCE and json.loads(yol.read_text(encoding="utf-8")) == d


def test_tarih_ve_kol_kodu_sayfaya_gitmez():
    d = senaryolar.uret(ornek_demo(), surum="x")
    assert '"gun"' not in senaryolar.metin(d) and "20250706" not in senaryolar.metin(d)
    for m in _metinler([d["parametreler"], d["aciklama"], [(r["plan"]["yontem"], r["plan"]["kosul"] or "") for r in d["sonuclar"].values()]]):
        assert not re.search(r"\b(?:19|20)\d{2}\b|\bY\d|\b[TD]\b", m), m


def test_katlar_sinif_ve_satir():
    """Göz sırası koridor, raf, kat, göz: ilk sekiz göz ilk koridorun ilk rafıdır; kat başına koridor × raf × 2 göz."""
    p = senaryolar.uret(ornek_demo(), surum="x")["sonuclar"]["tek-tek|lumoda"]["plan"]
    assert p["boya"] == {"hafta": 2, "esikler": [1, 50, 200]}
    assert [len(k["siniflar"]) for k in p["katlar"]] == [832] * 4
    assert [k["siniflar"][:4] for k in p["katlar"]] == ["1130", "2000", "0000", "0200"]   # 1, 49 | 50 | – | 199; ikinci raf 200
    assert p["katlar"][3]["siniflar"][-1] == "3"
    assert [k["satir"] for k in p["katlar"]] == [2, 1, 1, 2]          # turların `s`'inden


def test_goz_duzeni_baskaysa_durur():
    demo = ornek_demo()
    demo["depo"]["goz_duzeni"] = [16, 26, 2, 4]
    with pytest.raises(rapor.Eksik, match="goz_duzeni"):
        senaryolar.uret(demo, surum="x")


def _boy(yol):
    return sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(yol, yol[1:]))


def test_yollar_olculen_metre():
    """Çizilen yol sevkten çıkıp döner, boyu ölçülen metredir; vermezse üretim durur."""
    demo = ornek_demo()
    d = senaryolar.uret(demo, surum="x")
    kaynaklar = [kol for x in demo["kollar"].values() for kol in x.values()]
    for r, x in zip(d["sonuclar"].values(), kaynaklar, strict=True):
        for t, kaynak in zip(r["plan"]["turlar"], x["turlar"], strict=True):
            assert t["yol"][0] == t["yol"][-1] == [24.0, -7.0] and _boy(t["yol"]) == pytest.approx(kaynak["m"], abs=.01)
            assert t["gozler"] == [[DEPO["koridor_x"][g // 26], DEPO["raf_y"][g % 26]] for g in kaynak["g"]]
    ilk = d["sonuclar"]["tek-tek|lumoda"]["plan"]
    assert [4.5, 36.4] in ilk["turlar"][0]["yol"]                     # arkadan dolaşır: orası daha kısa
    assert ilk["turlar"][ilk["ornek"]]["gozler"] == [[4.5, 25.9]]     # metresi ortadaki: 55,2 < 104,8 < 134,8
    demo["kollar"]["D"]["Y1"]["turlar"][0]["m"] = 140.0
    with pytest.raises(RuntimeError, match=r"dolu-araba\|yakin.*140"):
        senaryolar.uret(demo, surum="x")


def test_cok_yuruyup_az_suren_soylenir():
    """Yakın ve alçak, yakından çok yürüyüp kısa sürüyorsa iki sayı çifti kartların altında yazar; öyle değilse yazmaz."""
    s = {a: r["plan"]["yontem"] for a, r in senaryolar.uret(ornek_demo(), surum="x")["sonuclar"].items()}
    m = s["tek-tek|yakin-alcak"]
    assert "daha çok yürünüyor (104,8 metre; orada 55,2)" in m and "daha kısa sürüyor (1,2 dakika; orada 1,3)" in m
    assert [a for a, x in s.items() if "daha çok yürünüyor" in x] == ["tek-tek|yakin-alcak"]


def test_araba_siniri_kodunki():
    assert rapor.EN_COK_SIPARIS == 20 and "yirmiye kadar" in senaryolar.YONTEMLER["dolu-araba"][2]


def test_kosul_cumlesi():
    demo = ornek_demo()
    k = {a: r["plan"]["kosul"] for a, r in senaryolar.uret(demo, surum="x")["sonuclar"].items()}
    assert k["tek-tek|lumoda"] is k["dolu-araba|lumoda"] is None
    assert all("koşulunu tuttu" in x for x in k.values() if x)
    demo["kollar"]["D"]["Y2"]["gecti"] = False
    k = {a: r["plan"]["kosul"] for a, r in senaryolar.uret(demo, surum="x")["sonuclar"].items()}
    assert [a for a, x in k.items() if x and "koşulunu tutmadı" in x] == ["dolu-araba|yakin-alcak"]


def test_aciklama_bir_saatin_ornegi():
    metin = " ".join(senaryolar.uret(ornek_demo(), surum="x")["aciklama"])
    assert "Bir pazar günü öğleden sonra, saat 14:00 ile 15:00 arasında" in metin
    assert "tek bir saatin örneğidir" in metin and "taşımanın süresi burada yok" in metin and "kazanç" in metin
    assert "aynı yöntemin içinde karşılaştırın" in metin and "İki yöntemin siparişleri ise aynı değildir" in metin
    assert "önceki iki haftada" in metin


@pytest.mark.parametrize("alan", senaryolar.ALANLAR)
def test_eksik_alan(alan):
    demo = ornek_demo()
    del demo["kollar"]["D"]["Y1"][alan]
    with pytest.raises(rapor.Eksik, match=rf"D Y1.*{alan}.*kosucu olc"):
        senaryolar.uret(demo, surum="x")


def test_kol_ya_da_tur_yoksa():
    demo = ornek_demo()
    demo["kollar"]["T"]["Y2"]["turlar"] = []
    with pytest.raises(rapor.Eksik, match="T Y2.*tur yok"):
        senaryolar.uret(demo, surum="x")
    del demo["kollar"]["T"]["Y2"]
    with pytest.raises(rapor.Eksik, match="Y0, Y1, Y2"):
        senaryolar.uret(demo, surum="x")


def test_main_kosu_eksikse_yazmaz(tmp_path, monkeypatch, capsys):
    hedef = tmp_path / "site.json"
    monkeypatch.setattr(senaryolar, "HEDEF", hedef)
    monkeypatch.setattr(rapor, "KOSU", tmp_path / "yok" / "kosu.json")
    assert senaryolar.main() == 1 and not hedef.exists() and "Eksik" in capsys.readouterr().err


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
    assert rapordan_eksik(site, metin) == []
    site["sonuclar"]["dolu-araba|yakin"]["ozet"]["gec_siparis"] += 3
    site["sonuclar"]["tek-tek|yakin"]["plan"]["katlar"][0]["satir"] += 1
    assert len(rapordan_eksik(site, metin)) == 2                      # denetim boş geçmiyor

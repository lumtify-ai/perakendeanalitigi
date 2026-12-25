"""senaryolar.py: demo dosyasının şeması, kartların ve cümlelerin raporun DEMO satırlarından gelmesi, çizilen yolların ölçülen
metreyi vermesi, sayfaya tarih ve kol kodu geçmemesi. Oyuncak koşu üstünde; gerçek dosyalar varsa onlar da sınanır."""

import json
import re

import pytest

import rapor
import senaryolar
from iade_opt.olcu import toplam
from test_rapor import _bolum, _saat, kos, kosu, kosulmus  # noqa: F401  (fikstürler)

ANAHTARLAR = [f"{a}|{r}|{k}" for a in (0, 5, 10, 15) for r in (0, 5, 10, 15) for k in ("orta", "buyuk")]
KARTLAR = ["ayirmadan_saat", "rafta_ara_saat", "masada_ayir_saat", "lumoda_fark_saat", "araba_fark_saat"]
ADLAR = {"İ2": "ayırmadan taşımak", "İ3": "rafta aramak", "İ4": "masada ayırmak"}


@pytest.fixture
def v(kosu):  # noqa: F811
    return rapor.Veri(kosu)


def _metinler(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    return [m for y in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else []) for m in _metinler(y)]


def rapordan_eksik(icerik: dict, metin: str) -> list[str]:
    """Raporun DEMO bölümünde kendi hücresinde ya da satırında durmayan her sayı; boş liste = hepsi raporda."""
    demo, eksik = _bolum(metin, "DEMO"), []
    satirlar = [re.split(r"\s{2,}", x.strip()) for x in demo.splitlines()]
    boy = {"orta": "Orta", "buyuk": "Büyük"}
    for anahtar, r in icerik["sonuclar"].items():
        a, ara, koli = anahtar.split("|")
        [satir] = [x for x in satirlar if x[:3] == [boy[koli], a, ara] and len(x) == 11]
        o = r["ozet"]
        beklenen = [*(rapor.s(o[k]) for k in KARTLAR[:3]), *(rapor.isaretli(o[k]) for k in KARTLAR[3:])]
        eksik += [f"{anahtar}: {b}" for b, h in zip(beklenen, [*satir[3:6], *satir[9:]], strict=True) if b != h]
        h, berabere = r["hukum"], satir[8] == "berabere"
        if not h["ad"].startswith(ADLAR[satir[6]]) or f" {satir[7]} saat {'var' if berabere else 'geride'}" not in h["not"] or (h["soz"] == "Berabere") != berabere:
            eksik.append(f"{anahtar}: hüküm {h}")
        [tur] = [x for x in satirlar if x[0].startswith(satir[6]) and x[0].endswith("Büyük koli") == (koli == "buyuk") and len(x) == 9 and not x[0].startswith("ilk")]
        sayilar = re.findall(r"\d[\d.]*(?:,\d+)?", r["plan"]["kosul"])
        if sayilar != [tur[1], tur[2], tur[4], tur[5], tur[6], tur[7], tur[8]]:
            eksik.append(f"{anahtar}: tur {sayilar}")
    for x in icerik["aciklama"]:
        eksik += [f"açıklama: {n}" for n in re.findall(r"\d[\d.:]*(?:,\d+)?", x) if not re.search(rf"(?<![\d.,]){re.escape(n.rstrip('.:'))}(?![\d]|[.,]\d)", metin)]
    return eksik


def test_sema(v, tmp_path):
    d = senaryolar.uret(v, surum="abc1234")
    assert set(d) == {"surum", "parametreler", "aciklama", "sonuclar"} and d["surum"] == "abc1234"
    assert [p["ad"] for p in d["parametreler"]] == ["ayirma", "arama", "koli"] and list(d["sonuclar"]) == ANAHTARLAR
    for p in d["parametreler"]:
        assert list(p["deger_etiketleri"]) == [str(x) for x in p["degerler"]] and p["baslangic"] in p["degerler"]
    assert [p["baslangic"] for p in d["parametreler"]] == [10, 10, "orta"]
    for p in d["parametreler"][:2]:  # iki süre de EK süredir; neye göre olduğu etikette yazar
        assert "ek süre" in p["etiket"] and "tek açık koli" in p["etiket"] and "ürün başına" in p["etiket"]
    for r in d["sonuclar"].values():
        assert set(r) == {"ozet", "satirlar", "hukum", "plan"} and r["satirlar"] == [] and list(r["ozet"]) == KARTLAR
    assert senaryolar.uret(v, surum="abc1234") == d
    yol = senaryolar.yaz(d, tmp_path / "demo.json")
    assert yol.stat().st_size < senaryolar.BUTCE and json.loads(yol.read_text(encoding="utf-8")) == d


def test_sayilar_raporda(kosu, kos):  # noqa: F811
    _, out, err = kos(kosu)
    assert out, err
    d = senaryolar.uret(rapor.Veri(kosu), surum="x")
    assert rapordan_eksik(d, out) == []
    d["sonuclar"]["5|10|buyuk"]["ozet"]["rafta_ara_saat"] += 3
    d["aciklama"].append("99.999 adet")
    assert len(rapordan_eksik(d, out)) == 2  # denetim boş geçmiyor


def test_tarih_ve_kol_kodu_sayfaya_gitmez(v, kosu):  # noqa: F811
    d = senaryolar.uret(v, surum="x")
    m = senaryolar.metin(d)
    assert kosu["hikaye"]["demo"]["tarih"] not in m and '"tarih"' not in m
    for x in _metinler([d["parametreler"], d["aciklama"], [(r["hukum"], r["plan"]["yontem"], r["plan"]["kosul"], r["plan"]["baslik"]) for r in d["sonuclar"].values()]]):
        assert not re.search(r"\b(?:19|20)\d{2}\b|[Iİ]\d|\bK\b|adet başına", x), x


def _boy(yol):
    return sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(yol, yol[1:]))


def test_yollar_olculen_metre(kosu):  # noqa: F811
    """Parçalar uç uca eklenir, masadan çıkıp masaya döner, yalnız koridor boyunca ya da ara geçitte yürür; boyları ölçülen
    metredir. Vermezse üretim durur."""
    d = senaryolar.uret(rapor.Veri(kosu), surum="x")
    kaynak = kosu["hikaye"]["demo"]["kollar"]
    kol = {"Ayırmadan taşımak": "I2", "Rafta aramak": "I3", "Masada ayırmak": "I4"}
    for anahtar, r in d["sonuclar"].items():
        x, turlar = kaynak[kol[r["plan"]["yontem"].split(":")[0]] + ("_buyuk" if anahtar.endswith("buyuk") else "")]["ilk"], r["plan"]["turlar"]
        assert turlar[0]["yol"][0] == turlar[-1]["yol"][-1] == [57.0, -7.0]
        assert all(a["yol"][-1] == b["yol"][0] for a, b in zip(turlar, turlar[1:]))
        assert all(p[0] == q[0] or (p[1] == q[1] and p[1] in (0.0, 36.4)) for t in turlar for p, q in zip(t["yol"], t["yol"][1:]))
        assert sum(_boy(t["yol"]) for t in turlar) == pytest.approx(x["m"], abs=1e-6)
        assert sum(len(t["gozler"]) for t in turlar) <= x["durak"] and len(turlar) == len(x["yuruyus"])
        for t, z in zip(turlar, x["yuruyus"], strict=True):  # aynı raftaki gözler bir kez çizilir
            assert {tuple(p) for p in t["gozler"]} == {tuple(p) for p in z}
            assert all(any(p[0] == a[0] == b[0] and min(a[1], b[1]) <= p[1] <= max(a[1], b[1]) for a, b in zip(t["yol"], t["yol"][1:])) for p in t["gozler"])
    for x in kaynak.values():
        x["ilk"]["m"] += 1
    with pytest.raises(RuntimeError, match="çizilen yol"):
        senaryolar.uret(rapor.Veri(kosu), surum="x")


def test_yol_koseleri():
    """Elle: (4,5; 30) → (10,5; 33) arkadan, (10,5; 5) önden döner; aynı yöndeki ara durak köşe değildir, geri dönüş köşedir."""
    depo = {"boy": 36.4, "masa": [57.0, -7.0]}
    [a, b] = senaryolar.yollar(depo, [[[4.5, 10.0], [4.5, 30.0]], [[10.5, 33.0], [10.5, 5.0]]])
    assert a == [[57.0, -7.0], [57.0, 0.0], [4.5, 0.0], [4.5, 30.0]]
    assert b == [[4.5, 30.0], [4.5, 36.4], [10.5, 36.4], [10.5, 0.0], [57.0, 0.0], [57.0, -7.0]]
    assert senaryolar.yollar(depo, [[[57.0, 5.0]]]) == [[[57.0, -7.0], [57.0, 5.0], [57.0, -7.0]]]


def test_berabere_iki_duzeni_yazar(kosu):  # noqa: F811
    """İlk ikinin farkı %2'nin altındaysa hüküm ikisini de adıyla ve arasıyla yazar, kazanan demez; plan az saatlininkidir ve bunu
    söyler."""
    def h(fark):
        _saat(kosu, "I2", 2000.0), _saat(kosu, "I3", 1000.0 + fark), _saat(kosu, "I4", 1000.0)
        r = senaryolar.uret(rapor.Veri(kosu), surum="x")["sonuclar"]["10|10|orta"]
        assert r["plan"]["yontem"].startswith("Masada ayırmak:")
        return r["hukum"]
    x = h(19.0)
    assert (x["soz"], x["ad"]) == ("Berabere", "masada ayırmak ile rafta aramak")
    assert "Aralarında 19 saat var" in x["not"] and "yüzde 2'sinden az" in x["not"] and "saati az olan masada ayırmayı gösterir" in x["not"]
    assert h(21.0) == {"soz": "En az saatli düzen", "ad": "masada ayırmak", "not": "İkinci sıradaki rafta aramak 21 saat geride."}


def test_buyuk_koli_siniri_soylenir(v, kosu):  # noqa: F811
    x = [p for p in senaryolar.uret(v, surum="x")["aciklama"] if "Büyük koli" in p and "sayılmaz" in p]
    b = kosu["bulma_basabas"]["manset"]
    assert len(x) == 1 and all(f"{rapor.s(b[ad], 1)} saniye" in x[0] for ad in ("I2", "I4"))


def test_buyuk_koli_sonucta_soylenir(v):
    """Büyük seçiliyken hükmün kendisi bulma süresinin sayılmadığını söyler; Orta'da söylemez."""
    for a, r in senaryolar.uret(v, surum="x")["sonuclar"].items():
        assert r["hukum"]["not"].endswith("Büyük kolide bir ürünü bulmanın uzaması bu saatlere katılmadı.") == a.endswith("buyuk"), a


def test_koliler_ve_farkin_tabani_anlatilir(v, kosu):  # noqa: F811
    a = " ".join(senaryolar.uret(v, surum="x")["aciklama"])
    assert "Dolu araba, aynı kolileri arabayla taşımaktır: " in a and "yalnız araba" not in a.lower()
    for soz in ("50×40×30 santimetre, dış hacmi 60 litre", "60×40×40 santimetre, dış hacmi 96 litre", "İki fark kartı da her zaman Orta kolili düzenlere göredir"):
        assert soz in a
    assert f"Orta'da {rapor.s(v.o['I2'].kg_medyan, 1)}, Büyük'te {rapor.s(v.o['I2_buyuk'].kg_medyan, 1)} kilogram" in a
    assert f"tek başına {rapor.isaretli(toplam(v.o['I1_buyuk']) - toplam(v.o['I1']))} saat" in a


def test_buyuk_koli_daha_azsa_soylenir(kosu):  # noqa: F811
    """Orta kolinin sonuçlarında başka düzen anılmaz; açıklamada tek cümle Büyük'ü seçtirir, ancak doğruysa."""
    for saat, var in ((900.0, True), (3000.0, False)):
        for ad, x in (("I2", 2000.0), ("I3", 1500.0), ("I4", 1000.0), ("I2_buyuk", saat)):
            _saat(kosu, ad, x)
        d = senaryolar.uret(rapor.Veri(kosu), surum="x")
        assert sum("Büyük'ü seçin" in p and "900 saat" in p for p in d["aciklama"]) == var
        assert not any("üyük" in m for a, r in d["sonuclar"].items() if a.endswith("orta") for m in _metinler(r))


def test_main_kosu_eksikse_yazmaz(tmp_path, monkeypatch, capsys):
    hedef = tmp_path / "site.json"
    monkeypatch.setattr(senaryolar, "HEDEF", hedef)
    monkeypatch.setattr(rapor, "KOSU", tmp_path / "yok" / "kosu.json")
    assert senaryolar.main() == 1 and not hedef.exists() and "Eksik" in capsys.readouterr().err


def test_butce(v, monkeypatch):
    monkeypatch.setattr(senaryolar, "BUTCE", 100)
    with pytest.raises(ValueError, match="bütçeyi aşıyor"):
        senaryolar.metin(senaryolar.uret(v, surum="x"))


# Gerçek dosyalar (git dışı cikti/ varsa): sitedeki demo dosyası koşudan üretilenle aynı, sayıları rapor.txt'de.
@pytest.mark.skipif(not all((rapor.KOSU.parent / ad).exists() for ad in ("kosu.json", "rapor.txt")), reason="koşu çıktısı yok")
def test_site_dosyasi_kosudan_ve_rapordan():
    site = json.loads(senaryolar.HEDEF.read_text(encoding="utf-8"))
    v = rapor.Veri(json.loads(rapor.KOSU.read_text(encoding="utf-8")))
    assert site == senaryolar.uret(v, surum=site["surum"]), "site demo dosyası eski: python senaryolar.py"
    assert rapordan_eksik(site, (rapor.KOSU.parent / "rapor.txt").read_text(encoding="utf-8")) == []

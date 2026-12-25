"""senaryolar.py: demo dosyasının şeması, kartların ve cümlelerin raporun DEMO satırlarından gelmesi, tek yolda koşan satışın öyle
işaretlenmesi, sayfaya tarih ve kol kodu geçmemesi. Oyuncak koşu üstünde; gerçek dosyalar varsa onlar da sınanır."""

import json
import re

import pytest

import rapor
import senaryolar
from ag_opt.kollar import KOLLAR
from test_rapor import _beklenen, _bolum, _kar, _tl, kos, kosu, kosulmus, kur  # noqa: F401  (fikstürler)

AGLAR = ["gebze", "izmir", "ankara_aktarma", "ankara_depo", "adana"]
ANAHTARLAR = [f"{a}|{k}|{m}" for a in AGLAR for k in ("bugunku", "yuk") for m in ("hiz", "maliyet")]
KARTLAR = ["yillik_maliyet_mtl", "maliyet_farki_mtl", "ort_teslim_gunu", "brut_kar_farki_mtl", "ag_net_fark_mtl"]
AG_ADI = dict(zip(AGLAR, ("yalnız Gebze", "İzmir aktarma", "Ankara aktarma (bizim varsayımımız)", "Ankara depo", "Adana depo")))


@pytest.fixture
def h(kosulmus):  # noqa: F811
    return json.loads((kosulmus / "hikaye.json").read_text(encoding="utf-8"))


@pytest.fixture
def uret(h, oyuncak):
    return lambda k: senaryolar.uret(rapor.Veri(k, h), oyuncak.tablolar["dugum"], surum="x")


def _metinler(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    return [m for y in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else []) for m in _metinler(y)]


def _satirlar(metin: str) -> dict[tuple, list[str]]:
    hucre = (re.split(r"\s{2,}", x.strip()) for x in _bolum(metin, "DEMO").splitlines())
    return {tuple(x[:3]): x for x in hucre if len(x) == 18 and x[0] != "ağ"}


def _satir(satirlar: dict, anahtar: str) -> list[str]:
    ag, kural, a = anahtar.split("|")
    return satirlar[AG_ADI[ag], {"yuk": "yüke göre", "bugunku": "bugünkü"}[kural], "—" if ag == "gebze" else {"hiz": "en hızlı", "maliyet": "en ucuz"}[a]]


def rapordan_eksik(icerik: dict, metin: str) -> list[str]:
    """Raporun DEMO bölümünde kendi satırında durmayan her sayı ve hüküm; boş liste = hepsi raporda."""
    satirlar, eksik = _satirlar(metin), []
    hafta = re.search(r"kapasite: (\d+) haftanın", _bolum(metin, "DEMO"))[1]
    for anahtar, r in icerik["sonuclar"].items():
        x, o = _satir(satirlar, anahtar), r["ozet"]
        kart = [rapor.s(o[KARTLAR[0]], 1), rapor.isaretli(o[KARTLAR[1]], 1), rapor.s(o[KARTLAR[2]], 2), rapor.isaretli(o[KARTLAR[3]], 1), rapor.isaretli(o[KARTLAR[4]], 1)]
        eksik += [f"{anahtar}: {b}" for b, z in zip(kart, x[3:8], strict=True) if b != z.removeprefix("en çok ")]
        if (KARTLAR[3] in r.get("notlar", {})) != (x[11] == "yalnız yol 0" or x[6].startswith("en çok ")):
            eksik.append(f"{anahtar}: not {r.get('notlar')}")
        soz = {"ucuz": "daha iyi", "pahalı": "daha kötü", "berabere": "berabere", "yok": "hüküm yok", "—": "buna göre ölçülür"}[x[8]]
        if soz not in r["hukum"]["ad"]:
            eksik.append(f"{anahtar}: hüküm {r['hukum']}")
        izinli = {y.lstrip("+−") for y in (x[7], x[9])} | ({x[17], hafta} if x[17] not in ("0", "—") else set())
        eksik += [f"{anahtar}: {n}" for n in re.findall(r"\d+(?:,\d+)?", r["hukum"]["ad"] + r["hukum"]["not"]) if n not in izinli]
        d = r["dagitim"]["magaza"]
        if [d.count(c) for c in "kpKP-"] != list(map(int, x[12:17])):
            eksik.append(f"{anahtar}: harita {d}")
    for x in icerik["aciklama"]:
        eksik += [f"açıklama: {n}" for n in re.findall(r"\d[\d.]*(?:,\d+)?", x) if not re.search(rf"(?<![\d.,]){re.escape(n.rstrip('.'))}(?!\d|[.,]\d)", _bolum(metin, "DEMO"))]
    return eksik


def test_sema(kosu, uret, tmp_path):  # noqa: F811
    d = uret(kosu)
    assert set(d) == {"surum", "parametreler", "aciklama", "ag", "sonuclar"} and list(d["sonuclar"]) == ANAHTARLAR
    assert [p["ad"] for p in d["parametreler"]] == ["ag", "kural", "atama"] and [p["baslangic"] for p in d["parametreler"]] == ["gebze", "bugunku", "hiz"]
    for p in d["parametreler"]:
        assert list(p["deger_etiketleri"]) == p["degerler"] and p["baslangic"] in p["degerler"]
    assert "varsayım" in d["parametreler"][0]["deger_etiketleri"]["ankara_aktarma"]
    for r in d["sonuclar"].values():
        assert set(r) - {"notlar"} == {"ozet", "satirlar", "hukum", "dagitim"} and r["satirlar"] == [] and list(r["ozet"]) == KARTLAR
        assert len(r["dagitim"]["magaza"]) == len(d["ag"]["magazalar"]) == 10
    yol = senaryolar.yaz(d, tmp_path / "demo.json")
    assert yol.stat().st_size < senaryolar.BUTCE and json.loads(yol.read_text(encoding="utf-8")) == d


def test_sayilar_raporda(kosu, kos, uret):  # noqa: F811
    k = _beklenen(kosu)
    kod, out, err = kos(k, korunum=False)
    assert kod == 0, err
    d = uret(k)
    assert rapordan_eksik(d, out) == []
    d["sonuclar"]["adana|yuk|hiz"]["ozet"]["yillik_maliyet_mtl"] += 3
    d["aciklama"].append("99.999 adet")
    assert len(rapordan_eksik(d, out)) == 2  # denetim boş geçmiyor


def test_harita_kosudan(kosu, uret):  # noqa: F811
    """Mağazanın tesisi ve yolu koşununkidir; konumlar düğüm tablosundan, mağaza sırasıyla."""
    d = uret(kosu)
    assert set(d["ag"]["tesisler"]) == {"GEBZE", "IZMIR", "ANKARA", "ADANA"} and d["ag"]["magazalar"][3] == [32.855, 39.925]
    x = {y["kol"]: y["magaza"] for y in kosu["demo"]}
    for anahtar, kol, tesis in (("adana|yuk|maliyet", "A6_maliyet", "ADANA"), ("ankara_aktarma|bugunku|hiz", "A4x_hiz", "ANKARA"), ("gebze|yuk|maliyet", "A2", None)):
        r = d["sonuclar"][anahtar]["dagitim"]
        assert r.get("tesis") == tesis
        for c, t, p in zip(r["magaza"], x[kol]["tesis_id"], x[kol]["parsiyel"], strict=True):
            assert c == "-" if p is None else (c.isupper() == (t != "GEBZE") and c.lower() == ("p" if p else "k"))


def test_gebzede_atama_etkisiz(kosu, uret):  # noqa: F811
    d = uret(kosu)
    for kural in ("bugunku", "yuk"):
        a, b = (d["sonuclar"][f"gebze|{kural}|{m}"] for m in ("hiz", "maliyet"))
        assert a == b and "bir şey değiştirmez" in a["hukum"]["not"]
    assert any("Yalnız Gebze" in x and "bir şey değiştirmez" in x for x in d["aciklama"])


def test_tek_yol_isaretli_hukumsuz(kosu, uret):  # noqa: F811
    """Satışı tek yolda koşan sonuç kartta öyle yazılır ve hiçbir yerde ucuz, pahalı, berabere demez."""
    d = uret(_beklenen(kosu))
    tek = [a for a, r in d["sonuclar"].items() if "tek yol" in r.get("notlar", {}).get("brut_kar_farki_mtl", "")]
    beklenen = {x["kol"] for x in kosu["demo"] if x["medyan"]["yol"] == 1}
    assert tek and len(tek) == len(beklenen)
    for a in tek:
        r = d["sonuclar"][a]
        assert "tek yol" in r["notlar"]["ag_net_fark_mtl"] and "hüküm yok" in r["hukum"]["ad"]
        assert not re.search(r"daha iyi|daha kötü|berabere", r["hukum"]["ad"] + r["hukum"]["not"])
    assert not any("hüküm yok" in r["hukum"]["ad"] for a, r in d["sonuclar"].items() if a not in tek)


def test_kosul_ve_ust_sinir(kosu, uret):  # noqa: F811
    """Parsiyelin koşulu bugünküyle karşılaştıran her hükümde; depoların kârı "en çok"."""
    d = uret(_beklenen(kosu))
    for a, r in d["sonuclar"].items():
        ag, kural, _ = a.split("|")
        assert ("söz verdiği gün" in r["hukum"]["not"] and "tarifesi" in r["hukum"]["not"]) == (a.split("|")[:2] != ["gebze", "bugunku"]), a
        if ag in ("gebze", "izmir", "ankara_aktarma"):
            assert "en çok" not in r.get("notlar", {}).get("brut_kar_farki_mtl", ""), a
    x = d["sonuclar"]["ankara_depo|yuk|hiz"]
    assert "en çok" in x["notlar"]["brut_kar_farki_mtl"] and "üst sınır" in x["hukum"]["not"]


def test_hukum_sonuca_gore_doner(kosu, uret):  # noqa: F811
    """Bugünkü ağdan ucuz görünen tesis, tesissiz yüke göre kuralla da karşılaştırılır; fark dönerse söz de döner."""
    k = _beklenen(kosu)
    n = uret(k)["sonuclar"]["ankara_depo|yuk|hiz"]["hukum"]
    assert n["ad"] == "net sonuç yılda 11,4 milyon TL daha iyi" and "Tesis açmadan yalnız kuralı değiştirmeye göre ise net sonuç yılda 8,6 milyon TL daha kötü" in n["not"]
    _tl(k, "A5_hiz", 20.0, 20.2, 20.4), _tl(k, "A2", 60.0, 60.2, 60.4)
    d = uret(kur(k))["sonuclar"]
    assert "daha iyi" in d["ankara_depo|yuk|hiz"]["hukum"]["not"] and "daha kötü" in d["gebze|yuk|hiz"]["hukum"]["ad"]
    _tl(k, "A2", 50.1, 50.3, 50.5)
    r = uret(kur(k))["sonuclar"]["gebze|yuk|hiz"]["hukum"]
    assert r["ad"] == "berabere" and "daha" not in r["ad"]


def test_kapasite_asimi_soylenir(kosu, kos, uret):  # noqa: F811
    """Kapasitesini aşan tesisin hükmü kaç hafta aştığını söyler; aşmayan ve tesisi olmayan söylemez."""
    k = _beklenen(kosu)
    for ad in KOLLAR:
        for t in k["kollar"][ad]["maliyet"]["tesis"]:
            t["kapasite_ihlali_hafta"] = 13 if ad == "A6_hiz" and t["tesis_id"] == "ADANA" else 0
    d = uret(k)
    asan = [a for a, r in d["sonuclar"].items() if "kapasite" in r["hukum"]["not"]]
    assert asan == ["adana|yuk|hiz"]
    assert "Tesis 104 haftanın 13 tanesinde kapasitesini aşıyor; aşan malın ek gideri hesapta yok." in d["sonuclar"][asan[0]]["hukum"]["not"]
    kod, out, err = kos(k, korunum=False)
    assert kod == 0, err
    assert rapordan_eksik(d, out) == [] and _satir(_satirlar(out), asan[0])[17] == "13"


def test_secimlerin_kollari(kosu, h):  # noqa: F811
    """Yirmi seçimin her biri kendi koluna bağlıdır; kol, adıyla değil tanımıyla da o ağdır."""
    kol = {a: x["kol"] for a, x in senaryolar.satirlar(rapor.Veri(kosu, h)).items()}
    beklenen = {f"gebze|{k}|{m}": ad for k, ad in (("bugunku", "A0"), ("yuk", "A2")) for m in ("hiz", "maliyet")}
    for ag, no in (("izmir", 3), ("ankara_aktarma", 4), ("ankara_depo", 5), ("adana", 6)):
        beklenen |= {f"{ag}|{k}|{m}": f"A{no}{ek}_{m}" for k, ek in (("bugunku", "x"), ("yuk", "")) for m in ("hiz", "maliyet")}
    assert kol == beklenen and len(kol) == 20
    tesis = {"gebze": (), "izmir": ("IZMIR",), "ankara_aktarma": ("ANKARA",), "ankara_depo": ("ANKARA",), "adana": ("ADANA",)}
    for a, ad in kol.items():
        (ag, kural, atama), t = a.split("|"), KOLLAR[ad]
        assert (t.tesis, t.aktarma, t.kural, t.atama) == (("GEBZE", *tesis[ag]), ag == "ankara_aktarma", {"bugunku": "lumoda", "yuk": "yuk"}[kural], atama if tesis[ag] else None), a


def test_tarih_ve_kol_kodu_sayfaya_gitmez(kosu, uret):  # noqa: F811
    d = uret(kosu)
    for x in _metinler([d["parametreler"], d["aciklama"], [(r["hukum"], r.get("notlar", {})) for r in d["sonuclar"].values()]]):
        assert not re.search(r"\b(?:19|20)\d{2}\b|\bA\d|A0|yol 0|\bM\d{3}", x), x
    m = senaryolar.metin(d)
    assert not any(f'"{kol}"' in m for kol in KOLLAR) and "magaza_id" not in m


def test_main_kosu_eksikse_yazmaz(tmp_path, monkeypatch, capsys):
    hedef = tmp_path / "site.json"
    monkeypatch.setattr(senaryolar, "HEDEF", hedef)
    monkeypatch.setattr(rapor, "KOSU", tmp_path / "yok" / "kosu.json")
    assert senaryolar.main() == 1 and not hedef.exists() and "Eksik" in capsys.readouterr().err


def test_butce(kosu, uret, monkeypatch):  # noqa: F811
    d = uret(kosu)
    monkeypatch.setattr(senaryolar, "BUTCE", 100)
    with pytest.raises(ValueError, match="bütçeyi aşıyor"):
        senaryolar.metin(d)


# Gerçek dosyalar (git dışı cikti/ varsa): sitedeki demo dosyası koşudan üretilenle aynı, sayıları rapor.txt'de.
@pytest.mark.skipif(not (senaryolar.HEDEF.exists() and all((rapor.KOSU.parent / ad).exists() for ad in ("kosu.json", "hikaye.json", "rapor.txt"))), reason="koşu çıktısı ya da demo dosyası yok")
def test_site_dosyasi_kosudan_ve_rapordan():
    site = json.loads(senaryolar.HEDEF.read_text(encoding="utf-8"))
    v = rapor.Veri(*(json.loads((rapor.KOSU.parent / ad).read_text(encoding="utf-8")) for ad in ("kosu.json", "hikaye.json")))
    assert site == senaryolar.uret(v, senaryolar.dugumler(), surum=site["surum"]), "site demo dosyası eski: python senaryolar.py"
    assert rapordan_eksik(site, (rapor.KOSU.parent / "rapor.txt").read_text(encoding="utf-8")) == []

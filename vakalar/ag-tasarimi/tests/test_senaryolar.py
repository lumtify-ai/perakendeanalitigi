"""senaryolar.py: demo dosyasının şeması, her sayının ve hükmün raporun kendi satırından gelmesi, satışın üç ölçümle yazılması, tek
yolda koşan satışın öyle işaretlenmesi, sayfaya tarih ve kol kodu geçmemesi. Oyuncak koşu üstünde; gerçek dosyalar varsa onlar da sınanır."""

import json
import re

import pytest

import rapor
import senaryolar
from ag_opt.kollar import KOLLAR
from test_rapor import _beklenen, _bolum, _kal_kar, _kar, _tl, _am_kar, am, h, kos, kosu, kosulmus, kur  # noqa: F401  (fikstürler)

AGLAR = ["gebze", "izmir", "ankara_aktarma", "ankara_depo", "adana"]
ANAHTARLAR = [f"{a}|{k}|{m}" for a in AGLAR for k in ("bugunku", "yuk") for m in ("hiz", "maliyet")]
KARTLAR = ["yillik_fatura_mtl", "bugunku_farki_mtl", "duzeltilmis_farki_mtl", "ort_teslim_gunu"]
AG_ADI = dict(zip(AGLAR, ("yalnız Gebze", "İzmir aktarma", "Ankara aktarma (bizim varsayımımız)", "Ankara depo", "Adana depo")))


SAYI = r"[+−]?\d[\d.]*(?:,\d+)?"


@pytest.fixture
def uret(h, am, oyuncak):  # noqa: F811
    """Demo dosyası; `var` değilse aynı mal ölçümü yoktur. `h2`, `am2`: değiştirilmiş ölçümler."""
    def _uret(k, var=True, h2=None, am2=None):
        v = rapor.Veri(k, h2 or h)
        if var:
            v.ayni_mal_ekle(am2 or am)
        return senaryolar.uret(v, oyuncak.tablolar["dugum"], surum="x")
    return _uret


@pytest.fixture
def uc(kosu, h, am):  # noqa: F811
    """Dizinin sonucu: altı ağ ilk ölçümde berabere, sonradan eklenen ikisinde pahalı."""
    k = _beklenen(kosu)
    for ad in am["karsilastirma"]:
        if ad != "A2":
            _kar(k, ad, -1, 30, 1), _kal_kar(k, h, ad, 1, 1, 1), _am_kar(am, ad, -1, -1, -1)
    return kur(k)


def _metinler(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    return [m for y in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else []) for m in _metinler(y)]


def _tablo(metin: str, bolum: str, sutun: int, alt: str = "") -> list[list[str]]:
    """Bölümün (varsa `alt` başlığının altındaki) `sutun` sütunlu satırları."""
    govde = _bolum(metin, bolum)
    if alt:
        govde = govde.split(f"--- {alt} ---")[1].split("\n---")[0]
    return [x for x in (re.split(r"\s{2,}", a.strip()) for a in govde.splitlines()) if len(x) == sutun]


def _satir(metin: str, anahtar: str) -> list[str]:
    """Seçimin DEMO satırı."""
    ag, kural, a = anahtar.split("|")
    [x] = [x for x in _tablo(metin, "DEMO", 18) if x[:3] == [AG_ADI[ag], {"yuk": "yüke göre", "bugunku": "bugünkü"}[kural], "—" if ag == "gebze" else {"hiz": "en hızlı", "maliyet": "en ucuz"}[a]]]
    return x


def _parcala(hucre: str) -> tuple[str, str]:
    """Raporun satış hücresi `+0,74 (üst sınır; −36,09 … +49,04; 5 artı, 5 eksi)` → demonun (değer, ek) yazımı."""
    m = re.fullmatch(rf"({SAYI})(?: \((üst sınır)?(?:; )?(?:({SAYI}) … ({SAYI}); (\d+) artı, (\d+) eksi)?\))?", hucre)
    assert m, hucre
    ek = f"{m[3]} ile {m[4]} arasında; {int(m[5]) + int(m[6])} senaryonun {m[5]} tanesinde artı, {m[6]} tanesinde eksi" if m[3] else "tek senaryo"
    return ("en çok " if m[2] else "") + m[1], ek


def _bire(iki: str) -> set[str]:
    """Raporun iki ondalıklı sayısının bir ondalıklı yazımı; tam ortadaysa ikisi de (raporun cümlesi ayırır)."""
    x = float(iki.replace(".", "").replace(",", ".").replace("−", "-"))
    return {rapor.isaretli(x + e, 1) for e in ((-0.005, 0.004) if iki.endswith("5") else (0,))}


def rapordan_eksik(icerik: dict, metin: str) -> list[str]:
    """Raporda kendi satırında durmayan her sayı ve hüküm; boş liste = hepsi raporda. Kartlar ile harita DEMO'dan, düzeltilmiş ağa göre
    fatura farkı ve ilk ölçüm ANA TABLO, SATIŞ ve ZAYIF TABAN'dan, sonradan eklenen iki ölçüm AYNI MAL'ın iki tablosundandır (yüke göre kural, bugünkü kural)."""
    eksik = []

    def bak(anahtar, ad, bulunan, beklenen):
        if bulunan != beklenen and not (isinstance(beklenen, set) and bulunan in beklenen):
            eksik.append(f"{anahtar}: {ad} {bulunan!r}, raporda {beklenen!r}")
    hafta = re.search(r"kapasite: (\d+) haftanın", _bolum(metin, "DEMO"))[1]
    ana = {x[0]: x[9] for x in _tablo(metin, "ANA TABLO", 11)} | {x[0]: x[7] for x in _tablo(metin, "ANA TABLO", 9) if x[0].startswith("A0")}
    zayif = {x[0].removesuffix(", bugünkü kural"): x for x in _tablo(metin, "ZAYIF TABAN", 13)}
    onceden = {x[0]: x for x in _tablo(metin, "SATIŞ", 8)}
    var = "bekliyor" not in _bolum(metin, "AYNI MAL")
    [kar, net] = [{x[0]: x for x in _tablo(metin, "AYNI MAL", n, f"{b}, üç ölçüm yan yana")} for b, n in (("Brüt kâr farkı", 5), ("Net ve hüküm", 8))] if var else ({}, {})
    bugunku = {x[0].removesuffix(", bugünkü kural"): x for n in (9, 11) for x in _tablo(metin, "AYNI MAL", n, "Bugünkü kuralla kurulan ağlar, üç ölçüm yan yana")} if var else {}
    for anahtar, r in icerik["sonuclar"].items():
        x, o, (ag, kural, atama) = _satir(metin, anahtar), r["ozet"], anahtar.split("|")
        ad = rapor.ad_({"gebze": {"yuk": "A2", "bugunku": "A0"}[kural]}.get(ag) or f"A{AGLAR.index(ag) + 2}_{atama}")
        for kart, beklenen in zip((rapor.s(o[KARTLAR[0]], 1), rapor.isaretli(o[KARTLAR[1]], 1), rapor.s(o[KARTLAR[3]], 2)), x[3:6], strict=True):
            bak(anahtar, "kart", kart, beklenen)
        iki = "0,00" if anahtar.startswith("gebze|yuk") else zayif[ad][3] if ag != "gebze" and kural == "bugunku" else ana[ad]
        cumle = re.search(rf"^  {re.escape(ad)}: yılda .*A2'ye göre ({SAYI}) milyon TL", _bolum(metin, "ANA TABLO"), re.M) if kural == "yuk" else None
        bak(anahtar, "düzeltilmiş ağa göre", rapor.isaretli(o[KARTLAR[2]], 1), {cumle[1]} if cumle and abs(o[KARTLAR[2]]) >= 1 else _bire(iki))
        # Hüküm cümlesi: raporun hükmü, sayısı ve kapasite haftası
        h, soz = r["hukum"], {"yok": "hüküm yok", "—": ""}
        ilk = x[8] if anahtar.startswith("gebze|yuk") else x[10]
        if soz.get(ilk, ilk) not in h["ad"]:
            eksik.append(f"{anahtar}: hüküm {h}")
        if ag != "gebze" and x[8] != "yok" and not re.search(rf"Bugünkü ağa göre (?:ilk ölçümde |yılda [\d,]+ milyon TL )?{x[8]}", h["not"]):
            eksik.append(f"{anahtar}: bugünkü ağa göre hüküm {h}")
        izinli = {y.lstrip("+−") for y in (x[7], x[9])} | ({x[17], hafta} if x[17] not in ("0", "—") else set())
        eksik += [f"{anahtar}: {n}" for n in re.findall(r"\d+(?:,\d+)?", h["ad"] + h["not"] + h["kosul"]) if n not in izinli]
        # Satışın üç ölçümü
        d = r["dagitim"]["magaza"]
        bak(anahtar, "harita", [d.count(c) for c in "kpKP-"], list(map(int, x[12:17])))
        satir = r.get("satis", {}).get("satirlar", [])
        ilk_kar = zayif[ad][7] if ag != "gebze" and kural == "bugunku" else None
        if not satir:
            if anahtar.startswith("gebze|bugunku") or x[6] != "0,0" or (ilk_kar or "0,00") != "0,00":
                bak(anahtar, "satış", "satis" in r, not anahtar.startswith("gebze|bugunku"))
            continue
        if ilk_kar is None:
            y = onceden[ad]
            say = re.match(r"(\d+) yolun (\d+) tanesinde artı, (\d+) tanesinde eksi", y[4])
            ilk_kar = f"{y[1].split(' ')[0]} ({'üst sınır; ' if 'üst sınır' in y[1] else ''}{y[2]} … {y[3]}; {say[2]} artı, {say[3]} eksi)"
        beklenen = [(*_parcala(ilk_kar), soz.get(x[10], x[10]))]
        tek = x[11] != "hepsi"
        for i in (1, 2):  # önceki yıl, sabit sipariş: (brüt kâr hücresi, hüküm)
            hucre, h = (kar[ad][i + 1], net[ad][2 * i + 3]) if var and kural == "yuk" else (bugunku[ad][2 + 3 * i], bugunku[ad][-1] if tek else bugunku[ad][4 + 3 * i]) if var else ("koşulmadı", None)
            if hucre == "koşulmadı":
                beklenen.append(("—", None, senaryolar.OLCULMEDI))
            else:
                beklenen.append((_parcala(hucre)[0], "tek senaryo" if tek else senaryolar.YONSUZ if i == 2 and "depo" in ad else None, "hüküm yok" if tek else h))
        for z, b in zip(satir, beklenen, strict=True):
            bak(anahtar, z["ad"], (z["deger"], z.get("ek"), z["hukum"]), b)
        eksik += [f"{anahtar}: {n}" for n in re.findall(r"\d+", r["satis"]["not"])]
    for x in icerik["aciklama"]:
        eksik += [f"açıklama: {n}" for n in re.findall(r"\d[\d.]*(?:,\d+)?", x) if not re.search(rf"(?<![\d.,]){re.escape(n.rstrip('.'))}(?!\d|[.,]\d)", _bolum(metin, "DEMO"))]
    return eksik


def test_sema(uc, uret, tmp_path):
    d = uret(uc)
    assert set(d) == {"surum", "parametreler", "aciklama", "ag", "sonuclar"} and list(d["sonuclar"]) == ANAHTARLAR
    assert [p["ad"] for p in d["parametreler"]] == ["ag", "kural", "atama"] and [p["baslangic"] for p in d["parametreler"]] == ["gebze", "bugunku", "hiz"]
    for p in d["parametreler"]:
        assert list(p["deger_etiketleri"]) == p["degerler"] and p["baslangic"] in p["degerler"]
    assert "varsayım" in d["parametreler"][0]["deger_etiketleri"]["ankara_aktarma"]
    for r in d["sonuclar"].values():
        assert set(r) - {"satis"} == {"ozet", "satirlar", "hukum", "dagitim"} and r["satirlar"] == [] and list(r["ozet"]) == KARTLAR
        assert set(r["hukum"]) == {"soz", "ad", "not", "kosul"} and len(r["dagitim"]["magaza"]) == len(d["ag"]["magazalar"]) == 10
    yol = senaryolar.yaz(d, tmp_path / "demo.json")
    assert yol.stat().st_size < senaryolar.BUTCE and json.loads(yol.read_text(encoding="utf-8")) == d


@pytest.mark.parametrize("var", [False, True])
def test_sayilar_raporda(uc, kos, uret, h, am, var):  # noqa: F811
    kod, out, err = kos(uc, h, korunum=False, am=am if var else None)
    assert kod == 0, err
    d = uret(uc, var)
    assert rapordan_eksik(d, out) == []
    # Denetim boş geçmiyor: her kaynaktan bir bozma yakalanır
    s = d["sonuclar"]
    for kart in KARTLAR:
        s["adana|yuk|hiz"]["ozet"][kart] += 3
    s["ankara_depo|yuk|hiz"]["satis"]["satirlar"][0]["ek"] += "."
    s["ankara_depo|bugunku|hiz"]["satis"]["satirlar"][0]["deger"] = "+9,99"
    s["adana|yuk|maliyet"]["satis"]["satirlar"][1]["hukum"] = "ucuz"
    s["adana|yuk|maliyet"]["satis"]["satirlar"][2]["deger"] = "+9,99"
    s["izmir|yuk|hiz"]["hukum"]["not"] = "Bugünkü ağa göre berabere."
    d["aciklama"].append("99.999 adet")
    assert len(rapordan_eksik(d, out)) == 10


def test_uc_olcum_yan_yana(uc, uret, h, am):  # noqa: F811
    """Teslim gününü değiştiren ağ satışı üç ölçümle, asıl olan önde yazar; tek sayıyla hüküm vermez. Üçü birleşirse cümle tektir."""
    d = uret(uc)["sonuclar"]
    x = d["ankara_depo|yuk|hiz"]
    assert [z["ad"] for z in x["satis"]["satirlar"]] == list(senaryolar.OLCUMLER.values()) and x["satis"]["satirlar"][0]["ad"].startswith("Sonucu görmeden")
    assert [z["hukum"] for z in x["satis"]["satirlar"]] == ["berabere", "pahalı", "pahalı"]
    assert x["hukum"]["ad"] == "sonucu görmeden planladığımız ölçümde berabere" and x["hukum"]["not"].startswith("Sonradan eklediğimiz iki ölçümde pahalı.")
    y = d["ankara_depo|bugunku|hiz"]["satis"]["satirlar"]  # günler aynı, satış aynı koşu
    assert [z["deger"] for z in y[1:]] == [z["deger"] for z in x["satis"]["satirlar"][1:]] and [z["hukum"] for z in y[1:]] == ["pahalı"] * 2
    for a, ek in (("izmir|yuk|hiz", f" {senaryolar.IZMIR_GUNU}"), ("izmir|yuk|maliyet", f" {senaryolar.IZMIR_GUNU}"), ("gebze|yuk|hiz", "")):
        assert d[a]["satis"] == {"satirlar": [], "not": senaryolar.GUN_AYNI + ek}
    assert "satis" not in d["gebze|bugunku|hiz"]
    # Sonradan eklenen ikisi ayrışırsa cümle ikisini de söyler
    _am_kar(am, "A5_hiz", 90, 90, 90), _am_kar(am, "A4_hiz", 90, 90, 90)
    n = uret(uc)["sonuclar"]["ankara_depo|yuk|hiz"]
    assert "önceki yılda pahalı, sabit siparişle ucuz." in n["hukum"]["not"] and n["satis"]["satirlar"][2]["hukum"] == "ucuz"
    _kar(uc, "A5_hiz", 1, 1, 1), _am_kar(am, "A5_hiz", 1, 1, 1), _am_kar(am, "A4_hiz", 1, 1, 1)
    n = uret(kur(uc))["sonuclar"]["ankara_depo|yuk|hiz"]["hukum"]
    assert n["ad"] == "üç ölçümde de pahalı" and "Sonradan" not in n["not"]
    # Ölçüm hiç yoksa
    assert [z["hukum"] for z in uret(uc, var=False)["sonuclar"]["adana|yuk|hiz"]["satis"]["satirlar"][1:]] == [senaryolar.OLCULMEDI] * 2


def test_hiz_kari_dusurur_denmez(uc, uret):
    """Eksi satış farkı gösteren her sonuç, bunun hızın kârı düşürdüğünü göstermediğini yanında yazar."""
    eksili = 0
    for a, r in uret(uc)["sonuclar"].items():
        s = r.get("satis", {"satirlar": [], "not": ""})
        eksi = any("−" in z["deger"] for z in s["satirlar"])
        assert (senaryolar.EKSI in s["not"] or senaryolar.GEC in s["not"]) >= eksi and (eksi or senaryolar.EKSI not in s["not"]), a
        eksili += eksi
    assert eksili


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
    """Satışı tek yolda koşan sonuç öyle yazılır ve hiçbir yerde ucuz, pahalı, berabere demez."""
    d = uret(_beklenen(kosu))
    tek = [a for a, r in d["sonuclar"].items() if any(z.get("ek") == "tek senaryo" for z in r.get("satis", {}).get("satirlar", []))]
    beklenen = {x["kol"] for x in kosu["demo"] if x["medyan"]["yol"] == 1}
    assert tek and len(tek) == len(beklenen)
    for a in tek:
        r = d["sonuclar"][a]
        assert [z["hukum"] for z in r["satis"]["satirlar"]] == ["hüküm yok", "hüküm yok", senaryolar.OLCULMEDI] and r["satis"]["satirlar"][1]["ek"] == "tek senaryo" and r["satis"]["satirlar"][2]["deger"] == "—" and "hüküm yok" in r["hukum"]["ad"] and "Tek senaryodan hüküm çıkmaz" in r["satis"]["not"]
        assert not re.search(r"ucuz|pahalı|berabere", r["hukum"]["ad"] + r["hukum"]["not"], re.I)
    assert not any("hüküm yok" in r["hukum"]["ad"] for a, r in d["sonuclar"].items() if a not in tek)


def test_yavaslayan_ag_kazandi_denmez(kosu, uret):  # noqa: F811
    d = uret(kosu)["sonuclar"]
    bugun = d["gebze|bugunku|hiz"]["ozet"]["ort_teslim_gunu"]
    for a, r in d.items():
        assert ("daha geç varıyor" in r.get("satis", {}).get("not", "")) == (r["ozet"]["ort_teslim_gunu"] > bugun), a


def test_kosul_ve_ust_sinir(uc, uret):
    """Parsiyelin iki koşulu her sonuçta; depoların ilk iki ölçümü "en çok", sabit siparişte yön bilinmez."""
    d = uret(uc)
    for a, r in d["sonuclar"].items():
        ag, kural, atama = a.split("|")
        assert "söz verdiği gün" in r["hukum"]["kosul"] and "tarifesi" in r["hukum"]["kosul"], a
        assert ("Düzeltilmiş ağ tek depoyla" in r["hukum"]["kosul"]) == (a.split("|")[:2] != ["gebze", "yuk"]), a
        satir = r.get("satis", {}).get("satirlar", [])
        depo = ag in ("ankara_depo", "adana")
        assert [z["deger"].startswith("en çok ") for z in satir if z["deger"] != "—"] == ([depo] * 2 + [False] * (atama + kural != "maliyetbugunku") if satir else []), a
        assert any(z.get("ek") == senaryolar.YONSUZ for z in satir) == (bool(satir) and depo and atama + kural != "maliyetbugunku"), a
        assert (senaryolar.EN_COK in r.get("satis", {}).get("not", "")) == (depo and bool(satir)), a


def test_hukum_sonuca_gore_doner(kosu, uret):  # noqa: F811
    """Bugünkü ağdan ucuz görünen tesis düzeltilmiş ağla da karşılaştırılır; fark dönerse söz de döner."""
    k = _beklenen(kosu)
    d = uret(k)["sonuclar"]
    assert d["izmir|yuk|hiz"]["hukum"]["ad"] == "yılda 10,0 milyon TL pahalı"
    assert d["izmir|yuk|hiz"]["hukum"]["not"].startswith("Bugünkü ağa göre yılda 10,0 milyon TL ucuz; bu kazanç tesisten değil, düzeltilen kuraldan geliyor.")
    assert d["gebze|yuk|hiz"]["hukum"]["ad"] == "bugünkü ağa göre yılda 20,0 milyon TL ucuz" and d["gebze|bugunku|hiz"]["hukum"]["ad"] == "düzeltilmiş ağa göre yılda 20,0 milyon TL pahalı"
    _tl(k, "A3_hiz", 20.0, 20.2, 20.4), _tl(k, "A2", 60.0, 60.2, 60.4)
    d = uret(kur(k))["sonuclar"]
    assert d["izmir|yuk|hiz"]["hukum"]["ad"] == "yılda 40,0 milyon TL ucuz" and "kuraldan" not in d["izmir|yuk|hiz"]["hukum"]["not"] and d["gebze|yuk|hiz"]["hukum"]["ad"].endswith("10,0 milyon TL pahalı")
    _tl(k, "A2", 50.1, 50.3, 50.5)
    assert uret(kur(k))["sonuclar"]["gebze|yuk|hiz"]["hukum"]["ad"] == "bugünkü ağa göre berabere"


def test_kapasite_asimi_soylenir(kosu, kos, uret, h, am):  # noqa: F811
    """Kapasitesini aşan tesisin hükmü kaç hafta aştığını söyler; aşmayan ve tesisi olmayan söylemez."""
    k = _beklenen(kosu)
    for ad in KOLLAR:
        for t in k["kollar"][ad]["maliyet"]["tesis"]:
            t["kapasite_ihlali_hafta"] = 13 if ad == "A6_hiz" and t["tesis_id"] == "ADANA" else 0
    d = uret(k)
    asan = [a for a, r in d["sonuclar"].items() if "kapasite" in r["hukum"]["not"]]
    assert asan == ["adana|yuk|hiz"]
    assert "Tesis 104 haftanın 13 tanesinde kapasitesini aşıyor; aşan malın ek gideri hesapta yok." in d["sonuclar"][asan[0]]["hukum"]["not"]
    kod, out, err = kos(k, h, korunum=False, am=am)
    assert kod == 0, err
    assert rapordan_eksik(d, out) == [] and _satir(out, asan[0])[17] == "13"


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
    for x in _metinler([d["parametreler"], d["aciklama"], [(r["hukum"], r.get("satis", {})) for r in d["sonuclar"].values()]]):
        assert not re.search(r"\b(?:19|20)\d{2}\b|\bA\d|A0|yol 0|\bM\d{3}", x), x
    m = senaryolar.metin(d)
    assert not any(f'"{kol}"' in m for kol in KOLLAR) and "magaza_id" not in m


def test_main_kosu_eksikse_yazmaz(tmp_path, monkeypatch, capsys):
    hedef = tmp_path / "site.json"
    monkeypatch.setattr(senaryolar, "HEDEF", hedef)
    monkeypatch.setattr(rapor, "KOSU", tmp_path / "yok" / "kosu.json")
    assert senaryolar.main() == 1 and not hedef.exists() and "Eksik" in capsys.readouterr().err


def test_main_ayni_mal_yoksa_yazmaz(kosu, h, tmp_path, monkeypatch, capsys):  # noqa: F811
    """Üç ölçümden ikisi eksikken demo dosyası yazılmaz."""
    hedef = tmp_path / "site.json"
    monkeypatch.setattr(senaryolar, "HEDEF", hedef)
    monkeypatch.setattr(rapor, "oku", lambda yol: rapor.Veri(kosu, h))
    assert senaryolar.main() == 1 and not hedef.exists() and "ayni_mal" in capsys.readouterr().err


def test_butce(kosu, uret, monkeypatch):  # noqa: F811
    d = uret(kosu)
    monkeypatch.setattr(senaryolar, "BUTCE", 100)
    with pytest.raises(ValueError, match="bütçeyi aşıyor"):
        senaryolar.metin(d)


# Gerçek dosyalar (git dışı cikti/ varsa): sitedeki demo dosyası koşudan üretilenle aynı, sayıları rapor.txt'de.
@pytest.mark.skipif(not (senaryolar.HEDEF.exists() and all((rapor.KOSU.parent / ad).exists() for ad in ("kosu.json", "hikaye.json", "ayni_mal.json", "rapor.txt"))), reason="koşu çıktısı ya da demo dosyası yok")
def test_site_dosyasi_kosudan_ve_rapordan():
    site = json.loads(senaryolar.HEDEF.read_text(encoding="utf-8"))
    v = rapor.oku(rapor.KOSU)
    assert site == senaryolar.uret(v, senaryolar.dugumler(), surum=site["surum"]), "site demo dosyası eski: python senaryolar.py"
    assert rapordan_eksik(site, (rapor.KOSU.parent / "rapor.txt").read_text(encoding="utf-8")) == []
    # Gün kuralı notunun ("bir gün", "iki gün") dayanağı raporun Gün çizgisi'dir; yazılardaki gün ile demonunki arasındaki fark açıklanır
    assert re.search(r"Ankara tesisi \d+ km ile 1 gün, İzmir tesisi \d+ km ile 2 gün sayılır", _bolum((rapor.KOSU.parent / "rapor.txt").read_text(encoding="utf-8"), "SINIRLAR"))
    assert "yalnız mağazada satılanın yerine giden maldan sayılır" in site["aciklama"][3] and "İzmir'deki iki gün sayılır" in site["aciklama"][3]
    x = site["sonuclar"]["izmir|bugunku|maliyet"]
    assert "daha geç varıyor" in x["satis"]["not"]
    # Faturanın neden düşük olduğu cümlesi raporun hesabına dayanır ve yalnız bu ağdadır
    assert [a for a, r in site["sonuclar"].items() if senaryolar.PARSIYELE in r["hukum"]["not"]] == ["izmir|bugunku|maliyet"]
    assert "Gebze'den kamyonla gitseydi ağ her yolda bugünkünden pahalı olurdu" in _bolum((rapor.KOSU.parent / "rapor.txt").read_text(encoding="utf-8"), "ZAYIF TABAN")
    assert all((senaryolar.BERABERE in r.get("satis", {}).get("not", "")) == ("berabere" in str([r["hukum"], r.get("satis", {}).get("satirlar")])) for r in site["sonuclar"].values())
    assert sum(z["hukum"] == senaryolar.OLCULMEDI for r in site["sonuclar"].values() for z in r.get("satis", {}).get("satirlar", [])) == 4

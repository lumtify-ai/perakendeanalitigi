"""Hikâyenin sahnesi (`rasyonalizasyon.hikaye`), raporun SAHNE ve DEMO bölümleri, demo senaryoları (`senaryolar.py`).

1. **Ölçüm.** `katki_tablosu` spec §5 katkısının SKU'ya bölünmüşüdür (toplamı `olcutler.katki`); `option_tablosu`
   kesilen option başına plan, talep, ikame ve katkı farkı (oyuncak koşularla elle hesap).
2. **Seçim.** `adaylar` dersi taşımayanı (talep ÷ plan Collection medyanının altında, kesmek kazandırıyor, model de
   kesiyor) ve kardeşi de kesilen kaybolanı süzer, iki yönde sıralar; `sahne_sec` iki yönün başını alır, `sahne_kur`
   iki yönde de adayı olan ilk sezonu. Sahnedeki iki option'ın ikame payı havuzun payının iki yanındadır, kaybolanın
   grubundan kural başka option kesmemiştir (`test_sahne_dersi_tasir`).
3. **Demo.** Demo dosyasının her değeri raporun DEMO bölümünün bastığı hücredir (`test_demo_degerleri_rapordan`):
   ikisi de `rapor.demo_kartlari`'ndan gelir. Gerçek çıktılar varsa (`cikti/` git dışı) aynı denetim onlarda da.
"""

import json
import re

import pandas as pd
import pytest
from oyuncak_kosu import kes_c1, lumoda

import rapor
import senaryolar
from rasyonalizasyon import hikaye, olcutler
from tests import sahte_rapor

HIKAYE_JSON = hikaye.CIKTI / "hikaye.json"
RAPOR_TXT = hikaye.CIKTI / "rapor.txt"


# ---------------------------------------------------------------------------
# Ölçüm (oyuncak koşular; elle hesap oyuncak_kosu.py'de)
# ---------------------------------------------------------------------------


def test_katki_tablosu_toplami_katkidir():
    """SKU başına katkıların toplamı spec §5 katkısıdır (Lumoda ve kesen kol); alt kategori toplamları da."""
    for k in (lumoda(), kes_c1()):
        t = hikaye.katki_tablosu(k, "AW24")
        assert t["katki"].sum() == pytest.approx(olcutler.katki(k, "AW24")["katki"])
        assert t.groupby("alt_kategori")["katki"].sum().sum() == pytest.approx(t["katki"].sum())
        # kalan yalnız oyun sezonunun Collection'ında
        assert (t.loc[~((t["line"] == "Collection") & (t["sezon_kodu"] == "AW24")), "kalan_alis"] == 0).all()


def test_option_tablosu_elle():
    """C1'i kesen kol (oyuncak): plan 60 + 40; Lumoda'da pencere talebi 12 + 4 + 3; kesilince talep 19 = ikame 5 +
    kalıcı 14; Lumoda katkısı 3.250 − 13 × 100 − 80 × 100 = −6.050; komşu (Mont, orta) C2: 6 adet, 600 − 6 × 80 = 120
    brüt → birim 20; ikame değeri 5 × 20 = 100; katkı farkı 100 − (−6.050) = 6.150."""
    t = hikaye.option_tablosu(lumoda(), kes_c1(), ["C1"], "AW24")
    assert list(t.columns) == hikaye.SUTUNLAR
    r = t.set_index("option_id").loc["C1"]
    assert (r["plan_adet"], r["gercek_talep"], r["kesilince_talep"], r["ikameyle_gecen"], r["kalici_kayip"]) == \
        (100, 19, 19, 5, 14)
    assert r["lumoda_katki"] == pytest.approx(-6050.0)
    assert (r["komsu_option"], r["komsu_adet"], r["komsu_marj"]) == (1, 6, 20.0)
    assert r["ikame_degeri"] == pytest.approx(100.0)
    assert r["katki_farki"] == pytest.approx(6150.0)
    assert r["model_tasir"]
    # grup (Mont, orta): Lumoda dünyasında C2; kural başka option kesmedi → kural dünyasında da C2 (komşu 1)
    assert (r["grup_option"], r["ayni_grupta_kesilen"]) == (1, 0)
    assert not hikaye.option_tablosu(lumoda(), kes_c1(), ["C1"], "AW24", model_kesilen=["C1"])["model_tasir"].any()
    with pytest.raises(ValueError):
        hikaye.option_tablosu(lumoda(), kes_c1(), ["X1"], "AW24")


# ---------------------------------------------------------------------------
# Seçim (saf; sahte option tablosu)
# ---------------------------------------------------------------------------


def _satir(o, plan, talep, kesilince, gecen, farki, *, tasir=True, alt="Kemer", seg="orta", kardes=0):
    return {"option_id": o, "ad": f"{o} ad", "alt_kategori": alt, "fiyat_segmenti": seg, "plan_adet": plan,
            "gercek_talep": talep, "kesilince_talep": kesilince, "ikameyle_gecen": gecen,
            "kalici_kayip": kesilince - gecen, "lumoda_katki": 1_000.0 - farki, "grup_option": 3 + kardes,
            "ayni_grupta_kesilen": kardes, "komsu_option": 3, "komsu_adet": 50,
            "komsu_marj": 0.0, "ikame_degeri": 1_000.0, "katki_farki": float(farki), "model_tasir": tasir}


def _tablo() -> pd.DataFrame:
    # havuz payı: Σ geçen 30+0+0+40+5+10+100+15 = 200 ÷ Σ talep 100×8 = 800 → 0,25
    return pd.DataFrame([
        _satir("A", 100, 300, 100, 30, -500),          # geçen yön (0,30)
        _satir("B", 100, 400, 100, 0, -900),           # kaybolan, talep ÷ plan 4
        _satir("C", 100, 800, 100, 0, -100),           # kaybolan, talep ÷ plan 8: B'nin önünde (aynı pay)
        _satir("D", 100, 200, 100, 40, -50),           # geçen yön (0,40): A'nın önünde
        _satir("E", 100, 90, 100, 5, -50),             # talep ≤ plan: ders taşımaz
        _satir("F", 100, 300, 100, 10, 20),            # kesmek kazandırır: ders taşımaz
        _satir("G", 100, 300, 100, 100, -10, tasir=False),  # model de kesiyor: aday değil
        _satir("H", 100, 300, 100, 15, -10),           # kaybolan (0,15)
    ], columns=hikaye.SUTUNLAR)


def test_aday_siralamasi():
    a = hikaye.adaylar(_tablo(), n=5)
    for s in hikaye.ADAY_SUTUNLARI[:9]:
        assert s in a.columns
    assert list(a.loc[a["yon"] == "gecen", "option_id"]) == ["D", "A"]
    assert list(a.loc[a["yon"] == "kaybolan", "option_id"]) == ["C", "B", "H"]
    assert list(a.loc[a["yon"] == "kaybolan", "sira"]) == [1, 2, 3]
    assert set(a["option_id"]).isdisjoint({"E", "F", "G"})
    h = hikaye.havuz(_tablo())
    assert h["ikame_payi"] == pytest.approx(0.25)
    assert (h["kesilen"], h["model_tasidi"], h["ders_tasiyan"]) == (8, 7, 5)
    assert h["katki_farki"] == pytest.approx(-500 - 900 - 100 - 50 - 50 + 20 - 10 - 10)
    # n yön başına
    b = hikaye.adaylar(_tablo(), n=1)
    assert list(b["option_id"]) == ["D", "C"]


def test_ders_collection_medyanina_gore():
    """Talep ÷ plan eşiği Collection medyanıdır: medyan 3,5'ken A (3), D (2), H (3) düşer; B (4) ve C (8) kalır."""
    a = hikaye.adaylar(_tablo(), n=5, medyan=3.5)
    assert list(a["option_id"]) == ["C", "B"]
    assert hikaye.havuz(_tablo(), 3.5)["ders_tasiyan"] == 2
    # eşit oran süzgeçten geçmez (kesin büyük)
    assert "A" not in set(hikaye.adaylar(_tablo(), medyan=3.0)["option_id"])


def test_kardesi_kesilen_kaybolan_aday_degil():
    """Kaybolan yönde grubundan kural'ın başka option kestiği option aday olmaz (düşük payı ortak kesimin sonucu);
    geçen yönde kesilen kardeş adaylığı bozmaz."""
    t = _tablo()
    t.loc[t["option_id"] == "C", ["ayni_grupta_kesilen", "grup_option"]] = [1, 4]
    t.loc[t["option_id"] == "D", ["ayni_grupta_kesilen", "grup_option"]] = [2, 5]
    a = hikaye.adaylar(t, n=5)
    assert list(a.loc[a["yon"] == "kaybolan", "option_id"]) == ["B", "H"]
    assert list(a.loc[a["yon"] == "gecen", "option_id"]) == ["D", "A"]
    assert (a["grup_option"] == a["komsu_option"] + a["ayni_grupta_kesilen"]).all()


def test_sahne_sezonu_iki_yonlu_ilk_sezon():
    """Sahne, iki yönde de adayı olan ilk oyun sezonundadır: kış sezonunda bütün kaybolanların kardeşi kesildiyse yaz."""
    kis = _tablo()
    kis.loc[kis["option_id"].isin(["B", "C", "H"]), ["ayni_grupta_kesilen", "grup_option"]] = [1, 4]
    taban = {"medyan_oran": 1.0}
    z, gecen, kaybolan = hikaye.sahne_kur({"AW24": kis, "SS25": _tablo()}, {"AW24": taban, "SS25": taban})
    assert (z, gecen["option_id"], kaybolan["option_id"]) == ("SS25", "D", "C")
    assert hikaye.sahne_kur({"AW24": _tablo(), "SS25": kis}, {"AW24": taban, "SS25": taban})[0] == "AW24"
    with pytest.raises(ValueError, match="sahne"):
        hikaye.sahne_kur({"AW24": kis}, {"AW24": taban})


def test_collection_tabani_oyuncak():
    """Collection tabanı: toplamlar çiftlerin toplamı, medyan oranların medyanı; çiftler hakem'in talep ve planı."""
    c = hikaye.collection_tabani(lumoda(), "AW24")
    assert c["n"] == len(c["ciftler"]) > 0
    assert c["toplam_talep"] == sum(d for d, _ in c["ciftler"])
    assert c["toplam_plan"] == sum(p for _, p in c["ciftler"])
    assert c["medyan_oran"] == pytest.approx(pd.Series([d / p for d, p in c["ciftler"]]).median())
    assert [19, 100] in c["ciftler"]                                       # C1 (test_option_tablosu_elle)


def test_sahne_dersi_tasir():
    """Sahnenin iki option'ı dersi taşır: ikisi de plana göre kuyrukta ama talebi Collection'ın ortasının üstünde
    (talep ÷ plan > sezonun Collection medyanı), ikisinde de kesmek kaybettirir, model ikisini de taşır; ikame payları
    havuzun payının iki yanında (biri komşuya geçer, biri kaybolur); kaybolanın grubundan kural başka option kesmedi
    (düşük payı kendi komşuluğunun, ortak kesimin değil). Gerçek `cikti/hikaye.json` varsa onda da."""
    a = hikaye.adaylar(_tablo())
    gecen, kaybolan = hikaye.sahne_sec(a)
    assert (gecen["option_id"], kaybolan["option_id"]) == ("D", "C")
    _ders(gecen, kaybolan, hikaye.havuz(_tablo())["ikame_payi"], 1.0)
    with pytest.raises(ValueError, match="kaybolan"):
        hikaye.sahne_sec(a[a["yon"] == "gecen"])
    if HIKAYE_JSON.is_file():
        h = json.loads(HIKAYE_JSON.read_text(encoding="utf-8"))
        sz = h["sahne"]
        a = h["adaylar"][sz["sezon"]]
        _ders(sz["gecen"], sz["kaybolan"], a["havuz"]["ikame_payi"], a["collection"]["medyan_oran"])
        assert h["demo"]["alt_kategori"] == sz["kaybolan"]["alt_kategori"]


def _ders(gecen, kaybolan, havuz_payi, medyan):
    for r in (gecen, kaybolan):
        assert r["gercek_talep"] / r["plan_adet"] > medyan and r["katki_farki"] < 0 and r["model_tasir"]
        assert r["kesilince_talep"] == r["ikameyle_gecen"] + r["kalici_kayip"]
        assert r["grup_option"] == r["komsu_option"] + r["ayni_grupta_kesilen"]
    pay = lambda r: r["ikameyle_gecen"] / r["kesilince_talep"]  # noqa: E731
    assert pay(gecen) > havuz_payi > pay(kaybolan)
    assert kaybolan["ayni_grupta_kesilen"] == 0


# ---------------------------------------------------------------------------
# Kayıt ve rapor
# ---------------------------------------------------------------------------


def test_kayit_kimlikleri():
    """hikaye.json yol 0 Lumoda anahtarını (Ruling R21), kullandığı koşuların anahtarlarını ve kod özetini taşır; yıl ve
    takvim tarihi taşımaz."""
    g = sahte_rapor.girdiler()
    h = g["hikaye"]
    assert h["lumoda_anahtar"] == g["oyun"]["kosular"]["lumoda"]["anahtar"]
    assert h["kod"] == sahte_rapor.HIKAYE
    for ad, a in h["kosu_anahtarlari"].items():
        assert g["oyun"]["kosular"][ad]["anahtar"] == a
    assert not rapor.yillar(json.dumps(h, ensure_ascii=False))


def _metin(tmp_path, g=None) -> str:
    v = rapor.hazirla(**sahte_rapor.yaz(tmp_path, g))
    kod, metin = rapor.tamponla(lambda: rapor.govde(v))
    assert kod == 0, metin
    return metin


def _bolum(metin: str, ad: str) -> str:
    bas = metin.index(f"=== {ad} ===")
    son = metin.find("\n=== ", bas + 1)
    return metin[bas:] if son < 0 else metin[bas:son]


def test_sahne_bolumu_basar(tmp_path):
    m = _bolum(_metin(tmp_path), "SAHNE")
    h = sahte_rapor.girdiler()["hikaye"]
    for rol in ("gecen", "kaybolan"):
        r = h["sahne"][rol]
        assert r["option_id"] in m
        assert rapor.s(r["plan_adet"]) in m and rapor.s(r["gercek_talep"]) in m
    assert "kış sezonu [AW24]" in m
    # Collection tabanı basılan terimlerle: Σ ve medyanın ortadaki iki oranı (sahte: 12.619 ÷ 7.297 ikisi de)
    assert "Σ talep 2.650.000 ÷ Σ plan 1.532.340 = 1,73" in m
    assert "medyanı 1,73 (ortadaki iki oranın ortalaması: 12.619 ÷ 7.297 ve 12.619 ÷ 7.297)" in m
    # kardeş durumu her iki option için yazılır (sahte: geçen option'ın kardeşi kesildi, kaybolanınki değil)
    assert "kardeşi de kesildi: grubundan kural 1 option daha kesti" in m
    assert "grubundan kural başka option kesmedi" in m
    assert "manşet MANŞET'teki yol medyanıdır" in m and "koşunun ölçülen katkı farkı" not in m
    # aday tablosu işlenenleri basar (I4)
    for baslik in ("kesilince talep", "komşuya geçen", "Lumoda katkısı (TL)", "ikame değeri (TL)",
                   "option hesabı: katkı farkı (TL)", "kural'ın da kestiği"):
        assert baslik in m


@pytest.mark.parametrize("boz", [
    lambda h: h["sahne"]["gecen"].__setitem__("ikameyle_gecen", h["sahne"]["gecen"]["ikameyle_gecen"] + 1),
    lambda h: h["adaylar"]["AW24"]["havuz"].__setitem__("ikameyle_gecen", 1),
    lambda h: h["sahne"].__setitem__("kaybolan", dict(h["sahne"]["gecen"])),
    lambda h: h["demo"]["sezonlar"]["SS25"]["kollar"]["kural"].__setitem__("kesilen", []),
    lambda h: h["demo"]["sezonlar"]["AW24"]["kollar"]["model"].__setitem__("alt_katki", 1.0),
    lambda h: h["demo"]["sezonlar"]["AW24"]["kollar"]["kural"].__setitem__("kalici_kayip", 0),
    lambda h: h["adaylar"]["SS25"]["collection"].__setitem__("toplam_talep", 2_650_001),
    lambda h: h["adaylar"]["AW24"]["collection"].__setitem__("medyan_oran", 1.5),
    lambda h: [r.update(ayni_grupta_kesilen=1, grup_option=r["grup_option"] + 1)
               for r in (h["sahne"]["kaybolan"], h["adaylar"]["AW24"]["satirlar"][-1])],
    lambda h: h["sahne"]["gecen"].__setitem__("grup_option", h["sahne"]["gecen"]["grup_option"] + 1),
    lambda h: h["sahne"].__setitem__("sezon", "SS25"),
], ids=["satir_dengesi", "havuz_teshis", "sahne_aday", "demo_kesilen", "demo_ayni_kosu", "demo_dengesi",
        "collection_toplami", "collection_medyani", "kaybolan_kardesi", "grup_uzlasmasi", "sahne_sezonu"])
def test_bozulan_hikaye_yakalanir(tmp_path, capsys, boz):
    g = sahte_rapor.girdiler()
    boz(g["hikaye"])
    v = rapor.hazirla(**sahte_rapor.yaz(tmp_path, g))
    assert rapor.tamponla(lambda: rapor.govde(v)) == (1, "")
    assert "korunum bozuldu" in capsys.readouterr().err


@pytest.mark.parametrize("boz,mesaj", [
    (lambda h: h.__setitem__("kod", "eski"), "hikaye.json bugünkü kodla"),
    (lambda h: h["kosu_anahtarlari"].__setitem__("kural_AW24", "eski"), "hikaye.json kural_AW24"),
], ids=["kod", "kosu_anahtari"])
def test_eski_hikaye_reddedilir(tmp_path, boz, mesaj):
    g = sahte_rapor.girdiler()
    boz(g["hikaye"])
    with pytest.raises(rapor.Eksik, match=mesaj):
        rapor.hazirla(**sahte_rapor.yaz(tmp_path, g))


@pytest.mark.parametrize("boz,mesaj", [
    (lambda h: h["adaylar"]["SS25"]["havuz"].__setitem__("model_tasidi", h["adaylar"]["SS25"]["havuz"]["kesilen"] - 1),
     "model kural'ın bütün kesimlerini taşır"),
    (lambda h: h["demo"].__setitem__("alt_kategori", "Çanta"), "DEMO: alt kategori"),
], ids=["model_hepsini_tasir", "demo_alt_kategori"])
def test_olcumsuz_iddia_eksik(tmp_path, capsys, boz, mesaj):
    """Metnin iddiası ölçümle tutmazsa bölüm basılmaz, `Eksik` (I3): "model hepsini taşır" ve "sahnenin kaybolan
    option'ının alt kategorisi"."""
    g = sahte_rapor.girdiler()
    boz(g["hikaye"])
    v = rapor.hazirla(**sahte_rapor.yaz(tmp_path, g))
    assert rapor.tamponla(lambda: rapor.govde(v)) == (1, "")
    assert mesaj in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------


def _demo_satiri(demo_bolumu: str, sezon: str, kol: str) -> list[str]:
    blok = demo_bolumu[demo_bolumu.index(f"--- {rapor.SEZON_ADLARI[sezon]} [{sezon}]"):]
    blok = blok[:blok.find("\n---", 1)] if "\n---" in blok[1:] else blok
    for satir in blok.splitlines():
        hucre = re.split(r"\s{2,}", satir.strip())
        if hucre and hucre[0] == rapor.kol_adi(kol):
            return hucre
    raise AssertionError(f"DEMO {sezon} {kol} satırı yok")


def _degerler_rapordan(icerik: dict, demo_bolumu: str) -> None:
    sutun = list(rapor.DEMO_KARTLARI)
    for anahtar, hucre in icerik["sonuclar"].items():
        kol, sz = anahtar.split("|")
        sezon = senaryolar.SEZON_KODLARI[sz]
        satir = _demo_satiri(demo_bolumu, sezon, kol)
        for kart, deger in hucre["ozet"].items():
            basili = rapor.s(deger, rapor.DEMO_KARTLARI[kart])
            assert satir[1 + sutun.index(kart)] == basili, (anahtar, kart, satir)


def test_demo_degerleri_rapordan(tmp_path):
    """Demo dosyasının her değeri raporun DEMO tablosunda, aynı kol × sezon satırında, aynı sütunda basıldığı gibi
    geçer (ikisi de `rapor.demo_kartlari`). Gerçek çıktılar varsa: sitedeki dosya `cikti/hikaye.json`'dan üretilenle
    aynı ve `cikti/rapor.txt` varsa değerleri onun DEMO bölümünde."""
    g = sahte_rapor.girdiler()
    icerik = senaryolar.uret(g["hikaye"])
    _degerler_rapordan(icerik, _bolum(_metin(tmp_path, g), "DEMO"))
    beklenen = 1
    for p in icerik["parametreler"]:
        beklenen *= len(p["degerler"])
    assert len(icerik["sonuclar"]) == beklenen
    if HIKAYE_JSON.is_file() and senaryolar.HEDEF.is_file():
        gercek = json.loads(HIKAYE_JSON.read_text(encoding="utf-8"))
        site = json.loads(senaryolar.HEDEF.read_text(encoding="utf-8"))
        assert site == senaryolar.uret(gercek), "site demo dosyası cikti/hikaye.json'dan üretilmemiş (senaryolar.py)"
        if RAPOR_TXT.is_file() and "TASLAK" not in (m := RAPOR_TXT.read_text(encoding="utf-8")):
            _degerler_rapordan(site, _bolum(m, "DEMO"))


def test_demo_sezon_kodu_ve_tarih_basmaz():
    """Site yazım kuralı: demo dosyasında sezon kodu, yıl ve takvim tarihi yok (sahte ve gerçek)."""
    metinler = [senaryolar.metin(senaryolar.uret(sahte_rapor.girdiler()["hikaye"]))]
    if senaryolar.HEDEF.is_file():
        metinler.append(senaryolar.HEDEF.read_text(encoding="utf-8"))
    for m in metinler:
        assert not re.search(r"(?:AW|SS)\d{2}", m)
        assert not rapor.yillar(m)
        assert not re.search(r"\d{4}-\d{2}-\d{2}", m)

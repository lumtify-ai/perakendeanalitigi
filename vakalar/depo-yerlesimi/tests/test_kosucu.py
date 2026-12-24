"""Koşucu: önbellek anahtarları, sürdürme, bütünlük, ayar mirası ve uçtan uca küçük koşu. Oyuncak veri, süreç havuzsuz."""

import dataclasses
import json
import shutil

import pandas as pd
import pytest
from sahte_kosu import GECMIS, KISA, kisa_izgara, kur, uzun_veri  # noqa: F401  (fikstürler)

from toplama_opt import kosucu as tk
from yerlesim_opt import dizilis, kosucu, olcu, parca, tasima
from yerlesim_opt import sabitler as s
from yerlesim_opt.kollar import KOLLAR, Y5_SINIRSIZ, YerlesimAyari

AYAR = YerlesimAyari(0.1, 1, 14)


@pytest.fixture(scope="module")
def aranmis(uzun_veri, tmp_path_factory):  # noqa: F811
    """`arama` bloğu bitmiş bir dizin; testler ondan kendi kopyasını alır."""
    k = kur(uzun_veri, tmp_path_factory.mktemp("arama"))
    kosucu.blok_arama(k)
    return k.dizin / "arama.json"


@pytest.fixture
def hazir(uzun_veri, aranmis, tmp_path):  # noqa: F811
    def yeni(**ek):
        (tmp_path / "arama.json").write_bytes(aranmis.read_bytes())
        return kur(uzun_veri, tmp_path, **ek)
    return yeni


def _isler(*kollar, yontemler=("T",), ayar=AYAR):
    return [kosucu.Is(y, ad, ayar) for y in yontemler for ad in kollar]


# --- Anahtarlar ve adlar --------------------------------------------------------------------
def test_onbellek_anahtari(monkeypatch):
    """`toplama_opt`, motor, yerleşim kodu ya da veri değişince eskir. Yerleşim kuran kod ölçümü eskitmez: ölçümü
    yerleşimin özeti tanır. Koşucunun kendisi hiçbirini eskitmez."""
    a = kosucu.anahtarlar("x")
    assert kosucu.anahtarlar("x") == a and all(kosucu.anahtarlar("y")[ad] != a[ad] for ad in a)
    asil = tk._kaynak

    def degisen(ad):
        monkeypatch.setattr(tk, "_kaynak", lambda m: asil(m) + (b"#" if m.__name__ == ad else b""))
        return {k for k, v in kosucu.anahtarlar("x").items() if v != a[k]}

    for m in s.YERLESIM_MODULLERI:
        beklenen = {"yerlesim", "olcum"} if m in ("sabitler", "dizilis") else {"yerlesim"}
        assert degisen(f"yerlesim_opt.{m}") == beklenen, m
    for m in ("girdi", "plan", "kollar", "oncelik", "gelis"):
        assert degisen(f"toplama_opt.{m}") == {"yerlesim", "olcum"}, m
    for ad in ("yerlesim_opt.parca", "toplama_opt.olcu", "toplama_opt.parca", "toplama_opt.birlesim", "toplama_opt.ayristir",
               "perakende_veri.lojistik.toplama", "perakende_veri.lojistik.gizli"):
        assert degisen(ad) == {"olcum"}, ad
    for ad in ("yerlesim_opt.kosucu", "yerlesim_opt.olcu", "yerlesim_opt.yan", "yerlesim_opt.hikaye"):
        assert degisen(ad) == set(), ad


def test_yerlesim_adi_yalniz_okunani_tasir(hazir):
    """Dosya adında yalnız kolun okuduğu ayar ve yöntem vardır; adın dışında kalanı değiştirmek yerleşimi değiştirmez."""
    k = hazir()
    farkli = [("T", AYAR), ("D", AYAR), ("T", YerlesimAyari(1.0, 1, 14)), ("T", YerlesimAyari(0.1, 2, 14)), ("T", YerlesimAyari(0.1, 1, 0))]
    beklenen = {"Y0": 1, "Y1": 1, "Y2": 2, "Y3": 2, "Y4": 4, "Y5": 5, Y5_SINIRSIZ.ad: 5, "tasimasiz": 1, "yalniz_seviye": 1, "bilen": 2}
    assert set(beklenen) == set(kosucu.KOL)
    assert {ad: len({kosucu.Is(y, ad, a).yerlesim for y, a in farkli}) for ad in kosucu.KOL} == beklenen
    k.yerlestir("t", "manset", _isler("Y5", yontemler=s.YONTEMLER))
    b = {y: kosucu._baglam(k._baglam_yolu("manset", y))[0] for y in s.YONTEMLER}
    for ad in kosucu.KOL:
        ozet = {}
        for y, a in farkli:
            ozet.setdefault(kosucu.Is(y, ad, a).yerlesim, set()).add(dizilis.ozet(kosucu.KOL[ad].kur(b[y], a)))
        assert all(len(x) == 1 for x in ozet.values()), ad


# --- Önbellek ----------------------------------------------------------------------------------
def test_yarida_kalan_surer(hazir, monkeypatch):
    """Yarıda ölen koşu yarım dosya bırakmaz; aynı komut yalnız eksikleri kurar ve ölçer, eklenen yol eski ölçüme eklenir."""
    asil, say = parca.olc_parca, []

    def sayan(p, d, yontem, yollar, oku):
        say.append((p.ad, dizilis.ozet(d), yontem, tuple(yollar)))
        if len(say) == olecek:
            raise ZeroDivisionError
        return asil(p, d, yontem, yollar, oku)

    monkeypatch.setattr(parca, "olc_parca", sayan)
    olecek, isler = 4, _isler("Y0", "Y2")
    with pytest.raises(ZeroDivisionError):
        hazir().hazirla("t", "kal", isler, (0,))
    biten, olecek = say[:3], 0
    say.clear()
    k = hazir()
    k.hazirla("t", "kal", isler, (0,))
    assert len(say) == 6 - 3 and not set(say) & set(biten)
    say.clear()
    k = hazir()
    k.hazirla("t", "kal", isler, (0, 1))
    assert len(say) == 6 and {y for *_, y in say} == {(1,)}
    assert "önbellekte" not in k.yazilan[-1]
    k.hazirla("t", "kal", isler, (0, 1))
    assert len(say) == 6 and "önbellekte" in k.yazilan[-1]
    assert not list(k.dizin.rglob("*.tmp"))
    x = k.sonuc("kal", isler[0], (0, 1))
    assert sorted(x.kirilim) == sorted(x.calisma) == [0, 1]
    with pytest.raises(FileNotFoundError, match="ölçüm yok"):
        k.sonuc("kal", isler[0], (2,))


def test_ayni_yerlesim_bir_kez_olculur(hazir, monkeypatch):
    """Ölçümün adı yerleşimin özetidir: yerleşim kodu değişip aynı tabloyu verirse yeniden ölçülmez, yalnız yeniden
    kurulur."""
    hazir().hazirla("t", "kal", _isler("Y2"), (0,))
    asil = tk._kaynak
    monkeypatch.setattr(tk, "_kaynak", lambda m: asil(m) + (b"#" if m.__name__ == "yerlesim_opt.birlikte" else b""))
    olculen = []
    monkeypatch.setattr(parca, "olc_parca", lambda *a: olculen.append(a))
    k = hazir()
    (k.dizin / "arama.json").write_text(json.dumps(json.loads((k.dizin / "arama.json").read_text(encoding="utf-8"))
                                                   | {"anahtar": k._json_anahtari("arama")}), encoding="utf-8")
    k.hazirla("t", "kal", _isler("Y2"), (0,))
    assert not olculen and len(list(k.dizin.glob("yerlesim/*/kal/Y2_*.parquet"))) == 2


def test_baska_plan_reddedilir(hazir):
    """Saklanan ölçümün planı yeniden kurulanınkiyle tutmuyorsa (bozuk ya da başka dosya) koşu durur."""
    k = hazir()
    k.hazirla("t", "kal", _isler("Y0"), (0,))
    y = next(iter(k.dizin.glob("olcum/*/kal/*/T_*.json")))
    y.write_text(json.dumps(json.loads(y.read_text(encoding="utf-8")) | {"plan": "baska"}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="başka plan"):
        hazir().hazirla("t", "kal", _isler("Y0"), (0, 1))


def test_butunluk(hazir, monkeypatch):
    """Planı bir satır düşüren ölçümü motor görmez; pencerenin satır sayısı ya da özeti tutmaz, koşu durur."""
    asil = parca.olc_parca
    monkeypatch.setattr(parca, "olc_parca", lambda *a: (x := asil(*a)) | {"satir_ozeti": x["satir_ozeti"] - (a[0].ad == "20230901")})
    with pytest.raises(RuntimeError, match="tam bir kez"):
        hazir().hazirla("t", "kal", _isler("Y0"), (0,))


def test_kosu_surerken_degisen_kod(hazir, monkeypatch, tmp_path):
    """Kod koşunun ortasında değişirse sıradaki aşama başlamaz, hiçbir JSON yazılmaz; `main` de her blokta bakar."""
    asil, k = tk._kaynak, hazir()
    for m, ad in (("yerlesim_opt.degeni", "yerlesim"), ("yerlesim_opt.parca", "olcum"), ("yerlesim_opt.kosucu", "kosu"), ("yerlesim_opt.olcu", "kosu")):
        with monkeypatch.context() as c:
            c.setattr(tk, "_kaynak", lambda x, m=m: asil(x) + (b"#" if x.__name__ == m else b""))
            with pytest.raises(RuntimeError, match=f"koşu sürerken değişti.*{ad}"):
                k.hazirla("t", "kal", _isler("Y0"), (0,))
            with pytest.raises(RuntimeError, match="koşu sürerken değişti"):
                k._json_yaz("arama", {})
    assert not list(k.dizin.rglob("*.parquet")) and k._json("arama")["w"]

    def degistir(k):
        monkeypatch.setattr(tk, "_kaynak", lambda x: asil(x) + b"#")
    kosan = []
    monkeypatch.setattr(kosucu, "BLOKLAR", {"arama": degistir, "kalibre": lambda k: kosan.append(1)})
    assert kosucu.main(["arama", "kalibre", "--dizin", str(tmp_path / "m")]) == 1 and not kosan


def test_json_kosucuyu_da_tanir(hazir, monkeypatch):
    """`arama.json` ve `kalibrasyon.json`'u yazan koşucu değişince ikisi de eskir."""
    k, asil = hazir(), tk._kaynak
    eski = {ad: k._json_anahtari(ad) for ad in ("arama", "kalibrasyon")}
    monkeypatch.setattr(tk, "_kaynak", lambda m: asil(m) + (b"#" if m.__name__ == "yerlesim_opt.kosucu" else b""))
    assert all(k._json_anahtari(ad) != x for ad, x in eski.items())


def test_eski_json_reddedilir(hazir):
    """`arama.json` ve `kalibrasyon.json` yoksa ya da başka kodla yazılmışsa hata, koşulacak bloğu söyler."""
    k = hazir()
    with pytest.raises(FileNotFoundError, match="kalibre"):
        k.ayarlar()
    y = k.dizin / "arama.json"
    d = json.loads(y.read_text(encoding="utf-8"))
    assert k.kestirim().tur == d["kestirim"]["tur"]
    y.write_text(json.dumps(d | {"anahtar": "eski"}), encoding="utf-8")
    k = kur(None, k.dizin)
    with pytest.raises(ValueError, match="`arama`"):
        k.kestirim()
    y.unlink()
    with pytest.raises(FileNotFoundError, match="`arama`"):
        kur(None, k.dizin).kestirim()


# --- Ölçüm ------------------------------------------------------------------------------------
def test_sonuc_butun_pencere(hazir, uzun_veri):  # noqa: F811
    """Parçaların toplamı, pencereyi tek parçada ölçmekle aynıdır; geceler kolun tablosununkidir, yıl süzgeci ikisini de
    böler."""
    k, i = hazir(), kosucu.Is("D", "Y4", AYAR)
    k.hazirla("t", "kal", [i], (0,))
    x = k.sonuc("kal", i, (0,))
    d = pd.read_parquet(k._yerlesim("kal", i))
    p = dataclasses.replace(k.parcalar["kal"][0], bit=k.parcalar["kal"][-1].bit)
    o = parca.olc_parca(p, d, "D", (0,), lambda bas, bit: uzun_veri)
    assert len(k.parcalar["kal"]) == 3 and x.ozet == dizilis.ozet(d)
    assert x.kirilim[0]["toplayici_saat"] == pytest.approx(o["kirilim"][0]["toplayici_saat"], rel=1e-12)
    assert x.kirilim[0]["satir"] == o["satir"] and x.calisma[0]["sonra_saat"] == pytest.approx(o["calisma"][0]["sonra_saat"])
    b, _ = kosucu._baglam(k._baglam_yolu("kal", None))
    g = tasima.geceler(d, KISA["kal"], b.gunluk.satir_ilk_gun, b.urun.set_index("urun_id").lansman, b.lokasyon)
    pd.testing.assert_frame_equal(x.geceler, g)
    assert len(x.karar) == 5 and x.karar[0]["hareket_sn"] >= tasima.saat(g[:1]) * 3600 - 1e-6
    y = k.sonuc("kal", i, (0,), yil=2023)
    assert y.kirilim == x.kirilim and y.geceler.equals(x.geceler)


def test_miras(hazir, monkeypatch):
    """Y3–Y5 ve `bilen` Y2'nin α'sını, Y5 Y4'ün P ve H'sini alır; iki yöntemin ayarı ayrıdır."""
    k = hazir()
    monkeypatch.setattr(k, "kalibrasyon", lambda: {"secilen": {"T": {"alfa": 0.5, "p": 2, "h": 28}, "D": {"alfa": 0.1, "p": 8, "h": 0}}})
    a = k.ayarlar()
    assert set(a) == set(s.YONTEMLER) and set(a["T"]) == set(s.KOL_SIRASI + s.KARSILASTIRMA)
    for y, (alfa, p, h) in (("T", (0.5, 2, 28)), ("D", (0.1, 8, 0))):
        assert a[y]["Y2"] == a[y]["Y3"] == a[y]["bilen"] == YerlesimAyari(alfa)
        assert a[y]["Y4"] == a[y]["Y5"] == YerlesimAyari(alfa, p, h)
        assert {a[y][ad] for ad in ("Y0", "Y1", "tasimasiz", "yalniz_seviye")} == {YerlesimAyari()}


# --- Bloklar -----------------------------------------------------------------------------------
def test_arama_blogu(hazir, uzun_veri):  # noqa: F811
    k = hazir()
    d = json.loads((k.dizin / "arama.json").read_text(encoding="utf-8"))
    kestirim, w = k.kestirim(), k._json("arama")["w"]
    assert len(kestirim.seviye_sn) == 4 and kestirim.tur > 100
    assert [x["w"] for x in d["w_tablo"]] == [1, 2, 4, 8, 13] and w == min(d["w_tablo"], key=lambda x: x["hata"])["w"]
    # sezon başı: her W için üç sınıf; geçmişi olmayanın hatası W'ye bağlı değildir
    t = pd.DataFrame(d["sezon_basi"]).pivot(index="w", columns="sinif", values="hata")
    assert t.shape == (5, 3) and t.yeni.nunique() == 1 and t.gecmisli.nunique() > 1
    assert {x["sinif"] for x in d["dort_hafta"]} == set(olcu.SINIFLAR)
    gecmisli = next(x for x in d["dort_hafta"] if x["sinif"] == "gecmisli")
    # W'nin seçildiği satırlar, dönemden çıkanların son günleri dışında
    assert gecmisli["gercek"] == pytest.approx(d["w_tablo"][0]["gercek"], rel=0.02)


def test_bloklar_uctan_uca(uzun_veri, kisa_izgara, tmp_path):  # noqa: F811
    """Bütün bloklar küçük pencerelerde: seçim tablolardan yeniden bulunur, `olc` ne kurar ne ölçer, korunumlar tutar."""
    k = kur(uzun_veri, tmp_path)
    with pytest.raises(FileNotFoundError, match="`arama`"):
        kosucu.blok_kalibre(k)
    kosucu.blok_arama(k)
    kosucu.blok_kalibre(k)
    kal = k.kalibrasyon()
    for y in s.YONTEMLER:
        assert len(kal["alfa"][y]["tablo"]) == 2 and len(kal["ph"][y]["tablo"]) == 4
        sec, alfa, ph = kal["secilen"][y], kal["alfa"][y], kal["ph"][y]
        assert alfa["tablo"][alfa["konum"]]["alfa"] == sec["alfa"] and {x["alfa"] for x in ph["tablo"]} == {sec["alfa"]}
        assert {a: ph["tablo"][ph["konum"]][a] for a in ("p", "h")} == {a: sec[a] for a in ("p", "h")}
        assert set(kal["bilgi"][y]) == {"Y1", "Y3", "Y5", Y5_SINIRSIZ.ad}
        assert kal["kenarda"][y] == ["alfa", "p", "h"]  # ikişer değerli ızgarada her seçim uçtadır
        assert kal["y0"][y]["toplama_saat"] > 0 and kal["y0"][y]["tasima_saat"] > 0
    with pytest.raises(FileNotFoundError, match="ölçüm yok"):
        kosucu.blok_olc(k)
    kosucu.blok_manset(k)
    dosyalar = sorted(tmp_path.glob("olcum/*/*/*/*.json"))
    kosucu.blok_olc(k)
    assert sorted(tmp_path.glob("olcum/*/*/*/*.json")) == dosyalar

    d = json.loads((tmp_path / "kosu.json").read_text(encoding="utf-8"))
    assert set(d["kollar"]) == set(s.YONTEMLER) and d["pencere"]["manset"]["gun"] == 14
    for y, kollar in d["kollar"].items():
        assert set(kollar) == set(s.KOL_SIRASI + s.KARSILASTIRMA)
        assert {o["satir"] for x in kollar.values() for o in x["kirilim"].values()} == {d["pencere"]["manset"]["satir"]}
        for ad, x in kollar.items():
            assert sorted(x["kirilim"]) == list("01234") and list(x["yillar"]) == ["2023"]
            assert x["yillar"]["2023"]["kirilim"] == x["kirilim"] and x["yillar"]["2023"]["calisma"] == x["calisma"]
            assert 0 < x["koridor"]["en_yogun"] <= x["koridor"]["en_yogun_uc"] <= 1 and x["dolum"]["km"] >= 0
            assert bool(x["karar"]) == (ad in ("Y3", "Y4", "Y5")) == (x["karar_saat"] is not None)
            saat = tasima.saat(olcu.gece_tablosu(x["geceler"]))
            assert x["tasima_saat"] == pytest.approx(saat) and (x["karar_saat"] is None or x["karar_saat"] >= saat - 1e-6)
        assert kollar["Y0"]["geceler"] == [] and kollar["Y1"]["geceler"][0]["gecis"]
        assert (d["manset"][y]["kol"] is None) == (not d["manset"][y]["gecen"])
        assert all(x["gecis"]["tasinan"] == sum(g["urun"] for g in x["geceler"] if g["gecis"]) for x in kollar.values())
        assert set(d["sahne"]["kollar"][y]) == {"Y1", "Y2", d["manset"][y]["kol"] or "Y4"}
    assert d["yayimlanan"] is None and d["anahtar"] == k._json_anahtari("kosu")
    demo = json.loads((tmp_path / "demo.json").read_text(encoding="utf-8"))
    assert (demo["gun"], demo["saat"]) == (d["demo"]["gun"], d["demo"]["saat"]) and demo["anahtar"] == d["anahtar"]
    assert d["demo"]["saatler_toplami"] == pytest.approx(d["kollar"]["D"]["Y0"]["kirilim"]["0"]["toplayici_saat"])
    # yayımlanan saat verilince tutmayan Y0 iki bloğu da durdurur; `manset` öbür kolları kurmadan önce
    (tmp_path / "kosu.json").unlink()
    k = kur(uzun_veri, tmp_path, yayim=s.YAYIMLANAN_SAAT)
    with pytest.raises(RuntimeError, match="yayımlanan"):
        kosucu.blok_olc(k)
    assert not (tmp_path / "kosu.json").exists()
    shutil.rmtree(tmp_path / "yerlesim")
    with pytest.raises(RuntimeError, match="yayımlanan"):
        kosucu.blok_manset(k)
    assert [y.name.split("_")[0] for y in tmp_path.glob("yerlesim/*/manset/*.parquet")] == ["Y0"]


def test_main_hatada_durur(tmp_path, monkeypatch):
    """Hata günlüğe yazılır, sonraki blok koşmaz, çıkış kodu 1."""
    kosan = []

    def patlar(k):
        raise ValueError("planda eksik satir")

    monkeypatch.setattr(kosucu, "BLOKLAR", {"arama": patlar, "kalibre": lambda k: kosan.append(1)})
    assert kosucu.main(["arama", "kalibre", "--dizin", str(tmp_path)]) == 1
    gunluk = (tmp_path / "kosu.log").read_text(encoding="utf-8")
    assert "HATA" in gunluk and "planda eksik satir" in gunluk and not kosan
    monkeypatch.setattr(kosucu, "BLOKLAR", {"arama": lambda k: kosan.append(k.isci)})
    assert kosucu.main(["arama", "--dizin", str(tmp_path), "--isci", "3"]) == 0 and kosan == [3]


def test_gercek_pencereler():
    """Koşucunun varsayılanları vakanın pencereleridir: kalibrasyon manşetten önce biter, geçmiş kalibrasyondan önce."""
    k = kosucu.Kosucu("yok", veri_kimligi="x")
    assert k.pencereler == {"kal": s.KAL, "manset": s.MANSET} and k.gecmis == s.GECMIS and k.yayim == s.YAYIMLANAN_SAAT
    assert GECMIS[1] == s.GECMIS[1] < s.KAL[0] and s.KAL[1] < s.MANSET[0]
    assert [len(k.parcalar[p]) for p in ("kal", "manset")] == [9, 48]
    assert set(kosucu.KOL) == set(KOLLAR) | {Y5_SINIRSIZ.ad}

"""Koşucu (`rota_opt.kosucu`): plan ve ölçüm önbelleği, gün birleşimi, plan denetimi, havuz, bloklar."""

import json

import numpy as np
import pandas as pd
import pytest

from oyuncak import PAZARTESILER
from perakende_veri.lojistik.olc import rota_olc
from rota_opt import denetim, girdi, kollar, kosucu, olcu, sabitler
from rota_opt.ayar import Ayar


def _casus(kol):
    """Kolu sarar, `planla` çağrılarını sayar."""
    sayac = []

    def f(g, a):
        sayac.append((tuple(g.gunler), a.kimlik))
        return kol.planla(g, a)

    return kollar.FonksiyonKol(kol.ad, kol.kalibre_edilir, f, tuple(kol.izgara())), sayac


def _k(veri, dizin, **kw):
    return kosucu.Kosucu(veri, dizin=dizin, veri_kimligi="oyuncak", isci=1, **kw)


def test_onbellek_anahtari(oyuncak, tmp_path, monkeypatch):
    """Plan gün başına `planlar/<anahtar>/{kol}_{kimlik}_{gün}.parquet`; aynı ayarda ikinci koşucu kolu
    çağırmaz; ayar değişince yeni dosya; anahtar kol kodunun özeti ve veri kimliğiyle değişir."""
    kol, sayac = _casus(kollar.KOLLAR["K2"])
    a = Ayar()
    k = _k(oyuncak, tmp_path)
    p = k.plan(kol, a, PAZARTESILER)
    assert len(sayac) == len(PAZARTESILER)
    for d in PAZARTESILER:
        y = k.plan_yolu("K2", a, d)
        assert y.exists() and y.name == f"K2_{a.kimlik}_{d:%Y%m%d}.parquet"
        assert y.parent.name == k.plan_anahtari
    p2 = _k(oyuncak, tmp_path).plan(kol, a, PAZARTESILER)
    assert len(sayac) == len(PAZARTESILER)
    pd.testing.assert_frame_equal(p, p2)
    b = Ayar(guvenlik_dk=60)
    _k(oyuncak, tmp_path).plan(kol, b, PAZARTESILER[:1])
    assert len(sayac) == len(PAZARTESILER) + 1 and k.plan_yolu("K2", b, PAZARTESILER[0]).exists()

    assert _k(oyuncak, tmp_path).plan_anahtari == k.plan_anahtari
    assert kosucu.Kosucu(oyuncak, dizin=tmp_path, veri_kimligi="baska", isci=1).plan_anahtari != k.plan_anahtari
    monkeypatch.setattr(kosucu, "kol_kod_ozeti", lambda: "degisti")
    k3 = _k(oyuncak, tmp_path)
    assert k3.plan_anahtari != k.plan_anahtari
    k3.plan(kol, a, PAZARTESILER[:1])
    assert len(sayac) == len(PAZARTESILER) + 2


def test_kol_kod_ozeti_kol_modullerini_kapsar(monkeypatch, tmp_path):
    """Kol modüllerinden birinin kaynağı değişince özet değişir; ölçüm tarafı (koşucu) değişince değişmez."""
    import inspect

    from rota_opt import pencere
    ozet = kosucu.kol_kod_ozeti()
    asil = kosucu._kaynak

    def sahte(m):
        return asil(m) + (b"#" if m is pencere else b"")

    monkeypatch.setattr(kosucu, "_kaynak", sahte)
    assert kosucu.kol_kod_ozeti() != ozet
    monkeypatch.setattr(kosucu, "_kaynak", lambda m: asil(m) + (b"#" if m.__name__ == "rota_opt.kosucu" else b""))
    assert kosucu.kol_kod_ozeti() == ozet
    assert inspect.getsourcefile(pencere)


@pytest.mark.parametrize("ad", sabitler.KOL_SIRASI)
def test_gun_birlesimi_cok_gunlu_planla_ayni(oyuncak, ad, tmp_path):
    """Gün kümesinin planı günlük planların birleşimidir: kolun çok günlü planıyla aynı satırlar
    ve aynı ölçüm (kollar günleri ayrı planlar)."""
    kol = kollar.KOLLAR[ad]
    a = Ayar(guvenlik_dk=60) if kol.kalibre_edilir else Ayar()
    birlesik = _k(oyuncak, tmp_path).plan(kol, a, PAZARTESILER)
    cok = kol.planla(girdi.kol_girdisi(oyuncak, PAZARTESILER), a)
    cok = cok.sort_values(list(kollar.PLAN_SIRASI), kind="stable").reset_index(drop=True)
    pd.testing.assert_frame_equal(birlesik, cok, check_dtype=False)
    assert rota_olc(birlesik, oyuncak, 0).ozet == rota_olc(cok, oyuncak, 0).ozet


def test_gecersiz_plan_onbellege_girmez(oyuncak, tmp_path):
    """Review Focus 1: koşucu her planı yazmadan önce denetler; geçersiz plan dosya bırakmaz."""
    def bozuk(g, a):
        p = kollar.k0_lumoda(g)
        return p[p.teslimat_id != p.teslimat_id.iloc[0]]

    kol = kollar.FonksiyonKol("KX", False, bozuk)
    k = _k(oyuncak, tmp_path)
    with pytest.raises(denetim.GecersizPlan):
        k.plan(kol, Ayar(), PAZARTESILER[:1])
    assert not k.plan_yolu("KX", Ayar(), PAZARTESILER[0]).exists()
    assert not list(tmp_path.rglob("*.tmp"))


def test_olcum_onbellegi_ve_lumoda_gunleri(oyuncak, tmp_path, monkeypatch):
    """Ölçüm `olcum/{sha}_y{yol}.json`'a yazılır ve ikinci kez hesaplanmaz; geç, aynı günlerde aynı
    yolda Lumoda'nın ölçümüyle sayılır (Lumoda ölçümü planın bütün günlerini kapsar)."""
    k = _k(oyuncak, tmp_path)
    kol = kollar.KOLLAR["K3"]
    a = Ayar(guvenlik_dk=30)
    d = k.olc(kol, a, PAZARTESILER, 2)
    p = k.plan(kol, a, PAZARTESILER)
    lum = rota_olc(kollar.k0_lumoda(girdi.kol_girdisi(oyuncak, PAZARTESILER)), oyuncak, 2)
    assert set(pd.to_datetime(lum.durak.tarih)) | set(pd.to_datetime(lum.parsiyel.tarih)) == set(PAZARTESILER)
    beklenen = olcu.olc_gec(p, oyuncak, 2, lum).ozet
    assert {x: d[x] for x in beklenen} == pytest.approx(beklenen, nan_ok=True)
    assert d["gun"] == len(PAZARTESILER)
    dosyalar = list((tmp_path / "olcum").glob("*_y2.json"))
    assert len(dosyalar) == 1 and json.loads(dosyalar[0].read_text(encoding="utf-8")) == d
    monkeypatch.setattr(olcu, "olc_gec", lambda *x: pytest.fail("önbellekteki ölçüm yeniden hesaplandı"))
    assert _k(oyuncak, tmp_path).olc(kol, a, PAZARTESILER, 2) == d
    with pytest.raises(FileNotFoundError):
        _k(oyuncak, tmp_path).olc(kol, Ayar(guvenlik_dk=90), PAZARTESILER, 2, kur=False)


def test_olcum_ozeti_kalemleri(oyuncak):
    """TL kalemleri rotalı TL'yi verir; bağlayıcı boyut sayıları sefer sayısını."""
    g = girdi.kol_girdisi(oyuncak, PAZARTESILER)
    o = rota_olc(kollar.KOLLAR["K4"].planla(g, Ayar()), oyuncak, 0)
    d = kosucu.olcum_ozeti(o, oyuncak, 3)
    assert d["tl_sefer_bedeli"] + d["tl_km"] + d["tl_surucu"] == pytest.approx(d["tl_rota"])
    assert d["baglayici_palet"] + d["baglayici_hacim"] + d["baglayici_agirlik"] == d["rota"]
    assert d["durak_satiri"] == len(o.durak) and d["gun"] == 3


def test_havuz_seri_ile_ayni(oyuncak, tmp_path):
    """Süreç havuzunun yazdığı planlar havuzsuz koşununkilerle aynı."""
    kol = kollar.KOLLAR["K5"]
    a = Ayar()
    seri = _k(oyuncak, tmp_path / "seri").plan(kol, a, PAZARTESILER)
    k = kosucu.Kosucu(oyuncak, dizin=tmp_path / "havuz", veri_kimligi="oyuncak", isci=2)
    assert k.hazirla([(kol, a, d) for d in PAZARTESILER]) == len(PAZARTESILER)
    assert k.hazirla([(kol, a, d) for d in PAZARTESILER]) == 0
    pd.testing.assert_frame_equal(k.plan(kol, a, PAZARTESILER, kur=False), seri)


def test_kalibre_blogu(oyuncak, tmp_path):
    """`kalibre` bloğu: kalibrasyon.json'da her kolun ayarı ve tablosu; kalibre edilmeyen kol `Ayar()`.
    Kalibre edilen bir kol geçemezse koşu durur (R33) ama dosya yazılır."""
    k = _k(oyuncak, tmp_path)
    gunler = {"kal": PAZARTESILER[:1], "manset": PAZARTESILER[1:], "tum": PAZARTESILER}
    try:
        kosucu.blok_kalibre(k, gunler)
        durdu = None
    except kosucu.Durdur as e:
        durdu = str(e)
    d = json.loads((tmp_path / "kalibrasyon.json").read_text(encoding="utf-8"))
    assert set(d["kollar"]) == set(sabitler.KOL_SIRASI) and d["anahtar"] == k.plan_anahtari
    for ad, x in d["kollar"].items():
        kol = kollar.KOLLAR[ad]
        assert len(x["tablo"]) == len(kol.izgara())
        if not kol.kalibre_edilir:
            assert x["ayar"]["kimlik"] == Ayar().kimlik
    gecemeyen = [ad for ad, x in d["kollar"].items() if x["kalibre_edilir"] and not x["gecti"]]
    assert (durdu is not None) == bool(gecemeyen)
    ayarlar = kosucu.kalibrasyon_ayarlari(k)
    assert {ad: a.kimlik for ad, a in ayarlar.items()} == {ad: x["ayar"]["kimlik"] for ad, x in d["kollar"].items()}


def test_egri_ayarlari():
    k5 = Ayar(guvenlik_dk=60)
    e = kosucu.egri_ayarlari(k5)
    assert [a.guvenlik_dk for a in e] == list(sabitler.IZGARA_GUVENLIK_DK)
    assert k5 in e


@pytest.mark.veri
def test_rota_verisi_yayimlananla_ayni(veri):
    """Koşucunun okuduğu tablolar `LojistikVeri.oku()`'nunkilerle aynı, tohum aynı."""
    v = kosucu.rota_verisi()
    assert v.tohum == veri.tohum == 2027
    for ad in kosucu.OKUNAN:
        pd.testing.assert_frame_equal(v.tablolar[ad], veri.tablolar[ad])


# ---------------------------------------------------------------------------
# Düzeltme turu 1: tazelik, gün sayısı, yıllar, demo, korunum, sahne
# ---------------------------------------------------------------------------

GUNLER = {"kal": PAZARTESILER[:1], "manset": PAZARTESILER[1:], "tum": PAZARTESILER}


def test_kalibrasyon_kodu_tazelik_anahtarinda(oyuncak, tmp_path, monkeypatch):
    """Review Important 1: seçim kuralının kodu (`kalibrasyon.py`) kalibrasyon.json'da ve koşunun
    anahtarlarında; değişince eski kalibrasyon.json reddedilir, ama planların anahtarı değişmez."""
    k = _k(oyuncak, tmp_path)
    try:
        kosucu.blok_kalibre(k, GUNLER)
    except kosucu.Durdur:
        pass
    d = json.loads((tmp_path / "kalibrasyon.json").read_text(encoding="utf-8"))
    assert d["kal_kod"] == kosucu.kal_kod_ozeti()
    assert kosucu.anahtarlar("x")["kal_kod"] == kosucu.kal_kod_ozeti()
    kosucu.kalibrasyon_ayarlari(k)
    asil = kosucu._kaynak
    monkeypatch.setattr(kosucu, "_kaynak",
                        lambda m: asil(m) + (b"#" if m.__name__ == "rota_opt.kalibrasyon" else b""))
    assert kosucu.kal_kod_ozeti() != d["kal_kod"]
    assert _k(oyuncak, tmp_path).plan_anahtari == k.plan_anahtari
    with pytest.raises(ValueError, match="kalibrasyon"):
        kosucu.kalibrasyon_ayarlari(_k(oyuncak, tmp_path))


def test_kalibrasyon_olcum_kodu_tazelik_anahtarinda(oyuncak, tmp_path, monkeypatch):
    """Son inceleme Minor 2: g seçimi ölçüme dayanır; kalibrasyon.json ölçüm kodunun özetini taşır ve ölçüm
    kodu değişince eski dosya reddedilir (yalnız `olc` yeniden koşulsa da)."""
    k = _k(oyuncak, tmp_path)
    try:
        kosucu.blok_kalibre(k, GUNLER)
    except kosucu.Durdur:
        pass
    d = json.loads((tmp_path / "kalibrasyon.json").read_text(encoding="utf-8"))
    assert d["olcum_kod"] == kosucu.olcum_kod_ozeti()
    kosucu.kalibrasyon_ayarlari(k)
    kosucu.kal_json(k)
    asil = kosucu._kaynak
    monkeypatch.setattr(kosucu, "_kaynak", lambda m: asil(m) + (b"#" if m.__name__ == "rota_opt.olcu" else b""))
    assert kosucu.olcum_kod_ozeti() != d["olcum_kod"]
    for f in (kosucu.kalibrasyon_ayarlari, kosucu.kal_json):
        with pytest.raises(ValueError, match="ölçüm"):
            f(_k(oyuncak, tmp_path))


def test_tam_json_kod_tazeligi(oyuncak, tmp_path, monkeypatch):
    """Son inceleme Minor 3: tam.json'u kuran kodun (`tam`, `blok_tam`) özeti dosyada; değişince `olc` eski
    tam.json'u reddeder. Pahalı kısımlar (örnek seçimi, CBC) sahteyle değiştirilir."""
    monkeypatch.setattr(kosucu.tam, "ornekler", lambda *a, **kw: [])
    bos = pd.DataFrame({"optimal": pd.Series(dtype=bool)})
    bos.attrs["guvenlik_dk"] = 0
    monkeypatch.setattr(kosucu.tam, "uzaklik", lambda *a, **kw: bos)
    k = _k(oyuncak, tmp_path)
    kosucu.blok_tam(k, GUNLER)
    d = json.loads((tmp_path / "tam.json").read_text(encoding="utf-8"))
    assert d["tam_kod"] == kosucu.tam_kod_ozeti() and d["anahtar"] == k.plan_anahtari
    assert kosucu.tam_json(k) == d
    asil = kosucu._kaynak
    monkeypatch.setattr(kosucu, "_kaynak", lambda m: asil(m) + (b"#" if m.__name__ == "rota_opt.tam" else b""))
    assert kosucu.tam_kod_ozeti() != d["tam_kod"]
    with pytest.raises(ValueError, match="tam"):
        kosucu.tam_json(k)
    monkeypatch.setattr(kosucu, "_kaynak", asil)
    monkeypatch.setattr(kosucu.inspect, "getsource",
                        lambda f, _g=kosucu.inspect.getsource: _g(f) + ("#" if f is kosucu.blok_tam else ""))
    assert kosucu.tam_kod_ozeti() != d["tam_kod"]


def test_olcum_anahtari_kol_kodunu_kapsar(oyuncak, tmp_path, monkeypatch):
    """Review Minor 1: Lumoda'nın başvuru planı kol kodundan kurulur; kol kodu ölçüm anahtarına girer."""
    o1 = _k(oyuncak, tmp_path).olcum_anahtari
    monkeypatch.setattr(kosucu, "kol_kod_ozeti", lambda: "degisti")
    assert _k(oyuncak, tmp_path).olcum_anahtari != o1


def test_olcum_gun_planin_gunleri(oyuncak, tmp_path, monkeypatch):
    """Review Minor 6: ölçümün `gun`'ü planın gerçekten taşıdığı ayrı günlerin sayısı (küme boyu değil)."""
    k = _k(oyuncak, tmp_path)
    kol, a = kollar.KOLLAR["K1"], Ayar()
    p = k.plan(kol, a, PAZARTESILER)
    assert k.olc(kol, a, PAZARTESILER, 0)["gun"] == 3
    eksik = p[pd.to_datetime(p.tarih).dt.normalize() != PAZARTESILER[1]]
    monkeypatch.setattr(kosucu.Kosucu, "plan", lambda self, *x, **kw: eksik.copy())
    assert _k(oyuncak, tmp_path / "b").olc(kol, a, PAZARTESILER, 0)["gun"] == 2


def _ayarlar():
    return {ad: (Ayar(guvenlik_dk=60) if kollar.KOLLAR[ad].kalibre_edilir else Ayar()) for ad in sabitler.KOL_SIRASI}


def test_yillar_toplanir(oyuncak, tmp_path):
    """R35: yıl başına ölçümler (bütün kollar, 5 yol); yılların TL'si ve geçi gün kümesinin bütünününkine
    toplanır; 2023 kalibrasyon, sonrası manşet günleridir."""
    k = _k(oyuncak, tmp_path)
    ayarlar = _ayarlar()
    tum = {(ad, yol): k.olc(kollar.KOLLAR[ad], a, PAZARTESILER, yol)  # planları da kurar
           for ad, a in ayarlar.items() for yol in sabitler.YOLLAR}
    y = kosucu.yillar(k, GUNLER, ayarlar)  # yalnız önbellekten
    assert list(y) == ["2023", "2024", "2025"]
    assert [y[x]["tur"] for x in y] == ["kal", "manset", "manset"] and [y[x]["gun"] for x in y] == [1, 1, 1]
    for ad, a in ayarlar.items():
        for yol in sabitler.YOLLAR:
            tum_o = tum[(ad, yol)]
            parca = [y[x]["kollar"][ad][str(yol)] for x in y]
            assert sum(o["tl"] for o in parca) == pytest.approx(tum_o["tl"], rel=1e-12)
            assert sum(o["gec"] for o in parca) == tum_o["gec"]
            assert sum(o["teslimat"] for o in parca) == tum_o["teslimat"]


def test_demo_oyuncakta(oyuncak, tmp_path, monkeypatch):
    """Review Minor 5: demo günü sırası Lumoda'nın günlük TL'sinden; seferler ölçümle tutarlı. R36: kollar
    K0, K2 (manşet kolu) ve K5; harita için düğüm konumları ve parsiyel mağazalar da yazılır."""
    k = _k(oyuncak, tmp_path)
    ayarlar = _ayarlar()
    assert kosucu.DEMO_KOLLARI == ("K0", "K2", "K5")
    for ad in kosucu.DEMO_KOLLARI:
        k.plan(kollar.KOLLAR[ad], ayarlar[ad], GUNLER["manset"])
    lum = rota_olc(kollar.k0_lumoda(girdi.kol_girdisi(oyuncak, GUNLER["manset"])), oyuncak, 0)
    gunluk = (lum.sefer.groupby("tarih").tl.sum().add(lum.parsiyel.groupby("tarih").tl.sum(), fill_value=0))
    ucuz, pahali = gunluk.idxmin(), gunluk.idxmax()
    for gun, sira in ((ucuz, 1), (pahali, 2)):
        monkeypatch.setattr(sabitler, "DEMO_PAZARTESI", f"{gun:%Y-%m-%d}")
        d = kosucu.demo(k, GUNLER, ayarlar)
        assert (d["gun"], d["sira"], d["medyan_sira"], d["gun_sayisi"]) == (f"{gun:%Y%m%d}", sira, 1, 2)
        assert d["gun_tl"] == pytest.approx(gunluk[gun])
        assert list(d["kollar"]) == list(kosucu.DEMO_KOLLARI)
        dugum = oyuncak.tablolar["dugum"].set_index("dugum_id")
        assert d["konum"]["depo"] == [dugum.boylam[sabitler.DEPO], dugum.enlem[sabitler.DEPO]]
        magaza = dugum[dugum.tip == "magaza"]
        assert d["konum"]["magazalar"] == {m: [magaza.boylam[m], magaza.enlem[m]] for m in sorted(magaza.index)}
        for ad in kosucu.DEMO_KOLLARI:
            x = d["kollar"][ad]
            assert len(x["seferler"]) == x["ozet"]["rota"]
            assert sum(sf["tl"] for sf in x["seferler"]) == pytest.approx(x["ozet"]["tl_rota"])
            assert sum(x["parsiyel_sehir"].values()) == x["ozet"]["parsiyel_teslimat"]
            assert all(m in d["konum"]["magazalar"] for sf in x["seferler"] for m in sf["magazalar"])
            o = olcu.olc_gec(k.plan(kollar.KOLLAR[ad], ayarlar[ad], [gun], kur=False), oyuncak, 0,
                             k.lumoda_olcumu([gun], 0))
            assert x["parsiyel_magazalar"] == sorted(set(o.parsiyel.hedef))
        assert d["kollar"]["K0"]["ozet"]["tl"] == pytest.approx(gunluk[gun])


def _yayimlanan(veri, gunler):
    """Oyuncağa yayımlanan Lumoda tablolarını kendi ölçümünden ekler (gerçek katmanın biçiminde)."""
    o = rota_olc(kollar.k0_lumoda(girdi.kol_girdisi(veri, gunler)), veri, 0)
    t = dict(veri.tablolar)
    t["lumoda_rota_maliyet"] = o.sefer.copy()
    t["lumoda_rota_durak"] = o.durak[["tarih", "teslimat_id", "zamaninda"]].copy()
    return type(veri)(t, tohum=veri.tohum), o


def test_korunum_oyuncakta(oyuncak, tmp_path):
    """Review Minor 5: K0 = yayımlanan seferler ve geç; bozulan bir sefer ya da zamanında bayrağı yakalanır."""
    v, o = _yayimlanan(oyuncak, PAZARTESILER)
    d = kosucu.korunum(_k(v, tmp_path), GUNLER)
    assert d["k0_yol0_yayimlanan"] and d["k0_gec_olculen"] == d["k0_gec_yayimlanan"] == olcu.gec_sayisi(o, o)
    t = dict(v.tablolar)
    m = t["lumoda_rota_maliyet"].copy()
    m.loc[0, "tl"] += 1.0
    assert not kosucu.korunum(_k(type(v)({**t, "lumoda_rota_maliyet": m}, tohum=v.tohum), tmp_path),
                              GUNLER)["k0_yol0_yayimlanan"]
    du = t["lumoda_rota_durak"].copy()
    du.loc[du.zamaninda.idxmax(), "zamaninda"] = False
    d2 = kosucu.korunum(_k(type(v)({**t, "lumoda_rota_durak": du}, tohum=v.tohum), tmp_path), GUNLER)
    assert d2["k0_gec_yayimlanan"] == d["k0_gec_yayimlanan"] + 1


class _SahteKosu:
    """`hikaye.sahne`'nin gördüğü kadarı: `veri.tablolar` ve `lumoda_olcumu`."""

    def __init__(self, tablolar, olcum):
        self.veri = type("V", (), {"tablolar": tablolar})()
        self._o = olcum

    def lumoda_olcumu(self, gunler, yol):
        assert yol == 0
        return self._o


def test_sahne_elle(monkeypatch):
    """Review Minor 5: elle kurulan ölçümde sınırdaki şehir (±SAHNE_YAKIN_DK), geç sayısı (teslimatın
    bir payı geçse geç), sefer sayısı ve uzak şehrin parsiyel aritmetiği. R42 (Görev 10 düzeltme turu):
    hikâyenin dayandığı Lumoda olguları (kalkış, çok şehirli sefer, kiralık ve filo, şehir başına sefer,
    pazartesi, araç, kalkış saati, dinlenme, varış günü, pencere; uzak şehrin sürüşü, tarife, km sınırı)."""
    from types import SimpleNamespace

    from rota_opt import hikaye
    d1, d2 = pd.Timestamp("2024-01-01"), pd.Timestamp("2024-01-08")
    monkeypatch.setattr(kosucu, "gun_kumeleri", lambda v: {"manset": pd.DatetimeIndex([d1, d2])})
    monkeypatch.setattr(sabitler, "SAHNE_YAKIN_DK", 60)
    monkeypatch.setattr(sabitler, "SAHNE_UZAK_SEHIR", "Erzurum")
    tablolar = {
        "dugum": pd.DataFrame({"dugum_id": ["DEPO", "A1", "B1", "B2", "E1"],
                               "tip": ["depo", "magaza", "magaza", "magaza", "magaza"],
                               "sehir": ["Kocaeli", "Aşehir", "Beşehir", "Beşehir", "Erzurum"]}),
        "mesafe": pd.DataFrame({"kaynak": ["DEPO"] * 4 + ["A1"], "hedef": ["A1", "B1", "B2", "E1", "B1"],
                                "plan_dk": [530.0, 560.0, 600.0, 1500.0, 999.0],
                                "km": [400.0, 450.0, 500.0, 1400.0, 50.0]}),
        "surucu_kurali": pd.DataFrame({"gunluk_surus_dk": [540], "gunluk_dinlenme_dk": [660]}),
        "magaza_teslim": pd.DataFrame({"magaza_id": ["A1", "B1", "B2", "E1"],
                                       "pencere_bas_dk": [330, 360, 390, 300], "pencere_bit_dk": [600, 570, 1035, 900]}),
        "filo": pd.DataFrame({"arac_id": ["KMY01"], "arac_tipi": ["kamyon"], "sahiplik": ["oz"]}),
        "parsiyel_tarife": pd.DataFrame({"km_alt": [0, 800], "km_ust": [800.0, float("inf")], "palet_tl": [1000.0, 3000.0]}),
    }
    # rota 3 (d2) iki şehre uğrar: Aşehir'den başlar (şehir başına seferde Aşehir'in sayılır)
    durak = pd.DataFrame({
        "tarih": [d1, d1, d1, d1, d2, d2, d2, d2],
        "rota_no": [0, 0, 1, 1, 2, 2, 3, 3],
        "teslimat_id": ["T1", "T2", "T3", "T4", "T4", "T5", "T9", "T10"],
        "hedef": ["A1", "A1", "B1", "B2", "B2", "B1", "A1", "B1"],
        "pencere_ihlali": [True, False, False, False, True, False, False, False],
        "gun_kaymasi": [False, False, True, False, False, False, False, False],
        "gerceklesen_varis_dk": [3000.0, 3100.0, 3000.0, 3200.0, 4000.0, 3300.0, 1700.0, 4400.0],
    })
    sefer = pd.DataFrame({"tarih": [d1, d1, d2, d2], "rota_no": [0, 1, 2, 3],
                          "arac_tipi": ["kamyonet", "kamyon", "kamyon", "kamyonet"],
                          "cikis_dk": [1980.0, 2760.0, 2760.0, 1500.0], "kiralik": [False, False, True, True],
                          "dinlenme_dk": [0.0, 660.0, 0.0, 0.0]})
    parsiyel = pd.DataFrame({"tarih": [d1, d2, d2], "teslimat_id": ["T6", "T7", "T8"],
                             "hedef": ["E1", "E1", "A1"], "tl": [100.0, 300.0, 50.0], "palet": [2.0, 3.0, 1.0]})
    s = hikaye.sahne(_SahteKosu(tablolar, SimpleNamespace(durak=durak, parsiyel=parsiyel, sefer=sefer)))
    # Aşehir 530 (−10), Beşehir medyan 580 (+40) yakın; Erzurum 1500 uzak. Beşehir: T3, T4 geç / 4 teslimat;
    # Beşehir'e uğrayan sefer 3 (rota 1, 2, 3)
    assert set(s["yakin_sehirler"]) == {"Aşehir", "Beşehir"}
    assert (s["sehir"], s["surus_dk"], s["gec"], s["teslimat"], s["sefer"]) == ("Beşehir", 580.0, 2, 4, 3)
    assert s["yakin_sehirler"]["Aşehir"] == {
        "surus_dk": 530.0, "gec": 1, "teslimat": 3, "sefer": 2, "pazartesi": 2, "tek_seferli_pazartesi": 2,
        "gec_pazartesi": 1, "arac": {"kamyonet": 2}, "kalkis_saat": 1, "kalkis_saat_sefer": 1, "dinlenen_sefer": 0,
        "varis_gunu": 2, "varis_gunu_teslimat": 2, "pencere_bas_dk": [330.0, 330.0], "pencere_bit_dk": [600.0, 600.0]}
    b = s["yakin_sehirler"]["Beşehir"]
    assert (b["sefer"], b["pazartesi"], b["tek_seferli_pazartesi"], b["gec_pazartesi"], b["arac"]) == (
        2, 2, 2, 1, {"kamyon": 2})
    assert (b["kalkis_saat"], b["kalkis_saat_sefer"], b["dinlenen_sefer"], b["varis_gunu"], b["varis_gunu_teslimat"],
            b["pencere_bas_dk"], b["pencere_bit_dk"]) == (22, 2, 1, 2, 3, [360.0, 390.0], [570.0, 1035.0])
    assert s["lumoda"] == {
        "sefer": 4, "pazartesi": 2, "sefer_pazartesi": 2.0, "kalkis_dk_en_erken": 1500.0, "kalkis_dk_en_gec": 2760.0,
        "ertesi_gun_kalkan": 4, "kalkis_dilim": {"00–06": 1, "06–12": 1, "18–24": 2}, "cok_sehirli_sefer": 1,
        # (d2, kamyon): kiralık 1, kendi 0 < filo 1 → dolu değil; (d2, kamyonet): kendi filo 0 → dolu
        "kiralik_sefer": 2, "kiralik_kume": 2, "kiralik_kume_filo_dolu": 1, "gunluk_dinlenme_dk": 660.0}
    assert (s["uzak_surus_dk"], s["uzak_rotali_teslimat"], s["parsiyel_en_yakin_km"], s["rotali_en_uzak_km"]) == (
        1500.0, 0, 400.0, 500.0)
    assert s["parsiyel_tarife"] == [[0.0, 800.0, 1000.0], [800.0, None, 3000.0]]
    assert (s["uzak_parsiyel_tl"], s["uzak_parsiyel_tl_pazartesi"], s["uzak_parsiyel_teslimat"],
            s["uzak_parsiyel_palet"], s["parsiyel_tl"], s["sinir_dk"]) == (400.0, 200.0, 2, 5.0, 450.0, 540.0)


# ---------------------------------------------------------------------------
# Görev 11 (R42): yazı 2 (maliyet) ve yazı 3 (K2) olguları
# ---------------------------------------------------------------------------


def test_maliyet_oyuncakta(oyuncak, tmp_path):
    """Yazı 2: tarife ve kendi filo yayımlanan tablolardan; sürücü saati kalemleri ölçülen süreye toplanır;
    Lumoda'nın kuralı (mağaza sırası, ilk durağa 06:00 varış) bütün seferlerinde tutar; planlanan çizelgede
    geç teslimat, çarpanlar 1 ile kurulan ölçümle aynı; pencere sayıları `magaza_teslim`'den."""
    from perakende_veri.lojistik import rota as _rota
    from perakende_veri.lojistik import sabitler as ls
    from rota_opt import hikaye
    man = GUNLER["manset"]
    k = _k(oyuncak, tmp_path)
    d = hikaye.maliyet(k, man)
    a = oyuncak.tablolar["arac_tipi"].set_index("arac_tipi")
    filo = oyuncak.tablolar["filo"]
    assert list(d["tarife"]) == list(a.sort_values("palet").index)
    for tip, x in d["tarife"].items():
        assert (x["palet"], x["sefer_tl"], x["km_tl"], x["surucu_saat_tl"]) == (
            a.palet[tip], a.sefer_tl[tip], a.km_tl[tip], a.surucu_saat_tl[tip])
        assert x["oz_arac"] == int(((filo.arac_tipi == tip) & (filo.sahiplik == "oz")).sum())
    assert d["kiralik_prim"] == ls.KIRALIK_PRIM and d["parsiyel_esik_km"] == ls.PARSIYEL_ESIK_KM
    o = k.lumoda_olcumu(man, 0)
    sure = d["sure_saat"]
    assert sure["toplam"] == pytest.approx(o.sefer.sure_dk.sum() / 60)
    assert sum(sure[x] for x in ("surus", "mola", "dinlenme", "bekleme", "bosaltma")) == pytest.approx(sure["toplam"])
    assert d["dinlenmeli_sefer"] == int((o.sefer.dinlenme_dk > 0).sum()) and d["sefer"] == len(o.sefer) > 0
    kural = d["kural"]
    assert kural["sira_artan"] == kural["ilk_varis_kural"] == d["sefer"]
    plan = _rota.rota_olc_cekirdek(kollar.k0_lumoda(girdi.kol_girdisi(oyuncak, man)), oyuncak.tablolar, None)
    gec = plan.durak[plan.durak.pencere_ihlali | plan.durak.gun_kaymasi]
    assert (kural["plan_gec_teslimat"], kural["plan_gec_sefer"]) == (
        gec.teslimat_id.nunique(), len(gec.drop_duplicates(["tarih", "rota_no"])))
    mt = oyuncak.tablolar["magaza_teslim"]
    uzun = mt.pencere_bit_dk - mt.pencere_bas_dk
    assert d["pencere"] == {"magaza": len(mt), "acilis_dk": [float(mt.pencere_bas_dk.min()), float(mt.pencere_bas_dk.max())],
                            "kapanis_dk": [float(mt.pencere_bit_dk.min()), float(mt.pencere_bit_dk.max())],
                            "uzunluk_dk": [float(uzun.min()), float(uzun.median()), float(uzun.max())]}


def test_maliyet_kurali_bozulunca_sayar(oyuncak, tmp_path, monkeypatch):
    """Kural sayıları ölçüdür, sabit değil: bir seferin durakları ters çevrilince ve kalkışı bir saat öne
    alınınca `sira_artan` ve `ilk_varis_kural` birer düşer."""
    from rota_opt import hikaye
    man = GUNLER["manset"]
    asil = kollar.k0_lumoda

    def bozuk(g):
        p = asil(g).copy()
        r = p[p.arac_tipi != sabitler.PARSIYEL].groupby(["tarih", "rota_no"]).size()
        t, no = r[r >= 2].index[0]
        m = (p.tarih == t) & (p.rota_no == no)
        n = int(m.sum())
        cik = p.loc[m, "cikis_dk"].dropna().iloc[0] - 60
        p.loc[m, "sira"] = list(range(n, 0, -1))
        p.loc[m, "cikis_dk"] = [cik if s == 1 else float("nan") for s in range(n, 0, -1)]
        return p.sort_values(["tarih", "rota_no", "sira"]).reset_index(drop=True)

    d0 = hikaye.maliyet(_k(oyuncak, tmp_path), man)
    monkeypatch.setattr(kollar, "k0_lumoda", bozuk)
    d1 = hikaye.maliyet(_k(oyuncak, tmp_path), man)
    assert d1["kural"]["sira_artan"] == d0["kural"]["sira_artan"] - 1
    assert d1["kural"]["ilk_varis_kural"] == d0["kural"]["ilk_varis_kural"] - 1


def test_pencere_k2_oyuncakta(oyuncak, tmp_path, monkeypatch):
    """Yazı 3: K2'nin seferleri Lumoda'nınkilerle (gün, mağaza kümesi) eşlenir; aynı tip ve kiralık, sırası
    değişen ve kalkışı kayan sefer sayıları; yol 0 süreleri ölçümle aynı; tutturulan pay kovaları her seferi
    bir kez sayar; sınırdaki şehirlerin geçi (bütün şehirler sınıra yakın sayılınca) toplam geçe eşit."""
    from rota_opt import hikaye
    man = GUNLER["manset"]
    monkeypatch.setattr(sabitler, "SAHNE_YAKIN_DK", 10_000)
    k = _k(oyuncak, tmp_path)
    ayarlar = _ayarlar()
    for ad in ("K0", "K2"):
        k.plan(kollar.KOLLAR[ad], ayarlar[ad], man)
    d = hikaye.pencere(k, man, ayarlar)
    p0 = k.plan(kollar.KOLLAR["K0"], ayarlar["K0"], man, kur=False)
    p2 = k.plan(kollar.KOLLAR["K2"], ayarlar["K2"], man, kur=False)

    def seferler(p):
        r = p[p.arac_tipi != sabitler.PARSIYEL].sort_values(["tarih", "rota_no", "sira"])
        return {(t, tuple(sorted(x.teslimat_id))): (x.arac_tipi.iloc[0], tuple(x.teslimat_id), x.cikis_dk.iloc[0])
                for (t, _), x in r.groupby(["tarih", "rota_no"])}

    s0, s2 = seferler(p0), seferler(p2)
    ortak = set(s0) & set(s2)
    assert d["sefer"] == len(s2) and d["ayni_kume"] == len(ortak)
    assert d["ayni_tip"] == sum(s0[x][0] == s2[x][0] for x in ortak)
    assert d["cok_durakli"] == sum(len(s0[x][1]) >= 2 for x in ortak)
    assert d["sira_degisen"] == sum(s0[x][1] != s2[x][1] for x in ortak)
    assert d["kalkis_gec"] == sum(s2[x][2] > s0[x][2] + sabitler.EPS for x in ortak)
    assert d["kalkis_erken"] == sum(s2[x][2] < s0[x][2] - sabitler.EPS for x in ortak)
    assert d["kalkis_gec"] + d["kalkis_erken"] + d["kalkis_ayni"] == d["ayni_kume"]
    l0 = k.lumoda_olcumu(man, 0)
    o2 = olcu.olc_gec(p2, oyuncak, 0, l0)
    for kol, o in (("lumoda", l0), ("k2", o2)):
        assert d["sure_saat"][kol]["toplam"] == pytest.approx(o.sefer.sure_dk.sum() / 60)
        assert d["sure_saat"][kol]["bekleme"] == pytest.approx(o.sefer.bekleme_dk.sum() / 60)
        assert d["sure_saat"][kol]["dinlenme"] == pytest.approx(o.sefer.dinlenme_dk.sum() / 60)
    assert d["guvenlik_dk"] == ayarlar["K2"].guvenlik_dk
    assert sum(d["pay_kovasi"].values()) == d["sefer"]
    assert set(d["pay_kovasi"]) <= {str(x) for x in sabitler.IZGARA_GUVENLIK_DK if x <= ayarlar["K2"].guvenlik_dk} | {"yok"}
    uzun = oyuncak.tablolar["magaza_teslim"].pencere_bit_dk - oyuncak.tablolar["magaza_teslim"].pencere_bas_dk
    assert d["pencere_paydan_kisa"] == int((uzun < ayarlar["K2"].guvenlik_dk).sum())
    sehir = d["sehirler"]
    for y in sabitler.YOLLAR:
        ly = k.lumoda_olcumu(man, y)
        assert sum(x["lumoda_gec"][str(y)] for x in sehir.values()) == olcu.gec_sayisi(ly, ly)
        assert sum(x["k2_gec"][str(y)] for x in sehir.values()) == olcu.gec_sayisi(olcu.olc_gec(p2, oyuncak, y, ly), ly)
    assert d["ayni_kiralik"] == d["ayni_kume"]  # K2 Lumoda'nın seferlerini ve kiralık bayrağını korur (oyuncakta da)
    rotali = set(_sehir(oyuncak, p0[p0.arac_tipi != sabitler.PARSIYEL].teslimat_id))
    ilk = {ad: {x: _sehir(oyuncak, pd.Series([v[1][0]])).iloc[0] for x, v in sx.items()}
           for ad, sx in (("lumoda", s0), ("k2", s2))}
    plan = {ad: hikaye._planlanan(p, oyuncak.tablolar) for ad, p in (("lumoda", p0), ("k2", p2))}
    for c, x in sehir.items():
        if c in rotali:
            assert x["lumoda_kalkis_saat_sefer"] >= 1 and 0 <= x["lumoda_kalkis_saat"] < 24
            assert x["k2_kalkis_saat_sefer"] >= 1 and 0 <= x["k2_kalkis_saat"] < 24
            for ad, sx in (("lumoda", s0), ("k2", s2)):
                cikis = [v[2] for k_, v in sx.items() if ilk[ad][k_] == c]
                assert x[f"{ad}_kalkis_medyan_dk"] == pytest.approx(float(np.median(cikis)))
                durak = plan[ad][_sehir(oyuncak, plan[ad].teslimat_id) == c]
                assert x[f"{ad}_plan_pay_medyan_dk"] == pytest.approx(float(durak.kalan_dk.median()))
                assert x[f"{ad}_plan_gec"] == int((durak.pencere_ihlali | durak.gun_kaymasi).sum())
            kayma = [s2[k_][2] - s0[k_][2] for k_ in ortak if ilk["lumoda"][k_] == c]
            assert x["kalkis_kayma_medyan_dk"] == pytest.approx(float(np.median(kayma)))
        else:  # yalnız parsiyel giden şehir (oyuncakta Erzurum): seferi yok
            assert (x["lumoda_kalkis_saat"], x["lumoda_kalkis_saat_sefer"]) == (None, 0)
            assert x["lumoda_kalkis_medyan_dk"] is None and x["kalkis_kayma_medyan_dk"] is None
            assert x["lumoda_plan_pay_medyan_dk"] is None and x["lumoda_plan_gec"] == 0


def _sehir(v, teslimat_id):
    sehir = v.tablolar["dugum"].set_index("dugum_id").sehir
    return teslimat_id.map(v.tablolar["teslimat"].set_index("teslimat_id").hedef).map(sehir)


def test_seferler_bolunmus_teslimat():
    """Bölünmüş teslimat (aynı teslimatı taşıyan iki araç) aynı (gün, mağaza kümesi)'ni iki kez verir:
    eşleme kayıp ve yanlış eşleşme olmadan sırayla numaralar (`rota_no` sırası)."""
    from rota_opt import hikaye
    d = pd.Timestamp("2024-01-01")
    p = pd.DataFrame({"tarih": [d] * 4, "rota_no": [0, 1, 2, 2], "arac_tipi": ["tir", "kamyon", "kamyon", "kamyon"],
                      "cikis_dk": [1500.0, 1600.0, 1700.0, float("nan")], "sira": [1, 1, 1, 2],
                      "teslimat_id": ["T1", "T1", "T2", "T3"]})
    x = hikaye._seferler(p)
    assert x.index.is_unique and len(x) == 3
    t1 = x[x.index.get_level_values("kume") == ("T1",)]
    assert list(t1.index.get_level_values("n")) == [0, 1]
    assert list(t1.tip) == ["tir", "kamyon"] and list(t1.cikis) == [1500.0, 1600.0]


# ---------------------------------------------------------------------------
# Görev 12 (R42): yazı 4 (K3) ve yazı 5 (K4) olguları
# ---------------------------------------------------------------------------


def _elle_plan(p0, seferler):
    """Lumoda'nın planından elle plan: `seferler` (gün, rota_no) → (araç tipi, kalkış, teslimatlar sırasıyla);
    adı geçen teslimatlar eski yerinden (sefer ya da parsiyel) çıkar."""
    ids = {i for _, _, x in seferler.values() for i in x}
    yeni = [{"tarih": pd.Timestamp(gun), "rota_no": no, "kaynak": sabitler.DEPO, "arac_tipi": tip,
             "cikis_dk": cikis if n == 1 else np.nan, "sira": n, "teslimat_id": i, "pay": 1.0}
            for (gun, no), (tip, cikis, x) in seferler.items() for n, i in enumerate(x, 1)]
    p = pd.concat([p0[~p0.teslimat_id.isin(ids)], pd.DataFrame(yeni).astype(p0.dtypes.to_dict())], ignore_index=True)
    return p.sort_values(list(kollar.PLAN_SIRASI), kind="stable").reset_index(drop=True)


def _elle_planla(k, monkeypatch, kol_adi, plan):
    """Koşucunun `kol_adi` planı yerine `plan`'ı vermesi."""
    asil = k.plan

    def sahte(kol, ayar, gunler, kur=True):
        return plan.copy() if kol.ad == kol_adi else asil(kol, ayar, gunler, kur=kur)

    monkeypatch.setattr(k, "plan", sahte)


def _sefer_sehirleri(v, p):
    """(tarih, rota_no) → ziyaret sırasıyla şehirler ve teslimatlar (rotalı seferler)."""
    r = p[p.arac_tipi != sabitler.PARSIYEL].sort_values(["tarih", "rota_no", "sira"])
    return {k_: (list(dict.fromkeys(_sehir(v, x.teslimat_id))), set(x.teslimat_id))
            for k_, x in r.groupby(["tarih", "rota_no"])}


def test_birlestirme_k3_oyuncakta(oyuncak, tmp_path, monkeypatch):
    """Yazı 4: K3'ün seferleri, çok şehirli seferler ve onlardaki teslimat ve geç (geç ∪ itilen); şehir
    başına geç (bütün şehirler sınıra yakın sayılınca toplamı her yolda geç sayısı), çok şehirli payı ve
    ortak şehirleri; şehir çifti (Lumoda'nın yol 0'da en çok geç kaldığı sınır şehri ve ona en yakın rotalı
    sınır şehri): km'ler, pazartesi başına palet, bir araca sığdıkları ve aynı seferde
    buluştukları pazartesiler; haftalık sürüş sınırı."""
    from rota_opt import hikaye
    man = GUNLER["manset"]
    monkeypatch.setattr(sabitler, "SAHNE_YAKIN_DK", 10_000)
    k = _k(oyuncak, tmp_path)
    ayarlar = _ayarlar()
    # oyuncakta K3 şehirleri birleştirmiyor: elle plan (ilk manşet gününde Ankara, sonra İstanbul tek seferde)
    p0 = k.plan(kollar.KOLLAR["K0"], ayarlar["K0"], man)
    _elle_planla(k, monkeypatch, "K3", _elle_plan(p0, {
        (man[0], 0): ("kamyon", 1354.0, ["T000010", "T000011", "T000008", "T000009"])}))
    d = hikaye.birlestirme(k, man, ayarlar)
    assert d["cok_sehirli_sefer"] == 1 and d["sehirler"]["Ankara"]["ortak"] == {"İstanbul": {"sefer": 1, "once": 1}}
    t = oyuncak.tablolar
    p3 = k.plan(kollar.KOLLAR["K3"], ayarlar["K3"], man, kur=False)
    sf = _sefer_sehirleri(oyuncak, p3)
    cok = {k_ for k_, (sl, _) in sf.items() if len(sl) > 1}
    cok_tes = set().union(*(sf[k_][1] for k_ in cok)) if cok else set()
    rotali = set().union(*(x[1] for x in sf.values()))
    assert d["sefer"] == len(sf) and d["cok_sehirli_sefer"] == len(cok)
    assert d["teslimat"] == len(rotali) and d["cok_sehirli_teslimat"] == len(cok_tes)
    assert d["haftalik_surus_dk"] == float(t["surucu_kurali"].haftalik_surus_dk.iloc[0])
    assert d["guvenlik_dk"] == ayarlar["K3"].guvenlik_dk
    for y in sabitler.YOLLAR:
        ly = k.lumoda_olcumu(man, y)
        o = olcu.olc_gec(p3, oyuncak, y, ly)
        g, itilen = olcu.gec_kumeleri(o, ly)
        assert d["gec"][str(y)] == len(g | itilen) == olcu.gec_sayisi(o, ly)
        assert d["gec_cok_sehirli"][str(y)] == len((g | itilen) & cok_tes)
        assert sum(x["k3_gec"][str(y)] for x in d["sehirler"].values()) == len(g | itilen)
        assert sum(x["lumoda_gec"][str(y)] for x in d["sehirler"].values()) == olcu.gec_sayisi(ly, ly)
    for c, x in d["sehirler"].items():
        tes_c = {i for i in rotali if _sehir(oyuncak, pd.Series([i])).iloc[0] == c}
        assert x["teslimat"] == len(tes_c) and x["cok_sehirli_teslimat"] == len(tes_c & cok_tes)
        ortak = {}
        for k_ in cok:
            sl = sf[k_][0]
            if c in sl:
                for z in sl:
                    if z != c:
                        n, once = ortak.get(z, (0, 0))
                        ortak[z] = (n + 1, once + (sl.index(c) < sl.index(z)))
        assert x["ortak"] == {z: {"sefer": n, "once": o_} for z, (n, o_) in ortak.items()}
    c = d["cift"]
    lgec0 = {s_: x["lumoda_gec"]["0"] for s_, x in d["sehirler"].items()}
    p0 = k.plan(kollar.KOLLAR["K0"], ayarlar["K0"], man, kur=False)
    lumoda_rotali = set(_sehir(oyuncak, p0[p0.arac_tipi != sabitler.PARSIYEL].teslimat_id))
    adaylar = sorted((s_ for s_ in d["sehirler"] if s_ in lumoda_rotali), key=lambda s_: (-lgec0[s_], s_))
    assert c["sehir"] == adaylar[0]
    dug = t["dugum"]
    mag = {s_: set(dug[(dug.tip == "magaza") & (dug.sehir == s_)].dugum_id) for s_ in adaylar}
    m = t["mesafe"]

    def km(a, b):
        return m[m.kaynak.isin(a) & m.hedef.isin(b)].km

    yakinlik = {s_: float(km(mag[c["sehir"]], mag[s_]).median()) for s_ in adaylar[1:]}
    assert c["komsu"] == min(yakinlik, key=lambda s_: (yakinlik[s_], s_))
    a, b = mag[c["sehir"]], mag[c["komsu"]]
    assert c["km_depo_sehir"] == pytest.approx(float(km({sabitler.DEPO}, a).median()))
    assert c["km_komsu_depo"] == pytest.approx(float(km(b, {sabitler.DEPO}).median()))
    assert c["km_arasi"] == pytest.approx(yakinlik[c["komsu"]])
    ters = m.set_index(["hedef", "kaynak"]).km
    assert c["mesafe_simetrik"] == all(abs(x.km - ters.get((x.kaynak, x.hedef), np.inf)) <= sabitler.EPS
                                       for x in m.itertuples())
    tes = t["teslimat"][pd.to_datetime(t["teslimat"].tarih).dt.normalize().isin(man)]
    tes = tes.assign(sehir=_sehir(oyuncak, tes.teslimat_id))
    pal = tes.groupby(["tarih", "sehir"]).palet.sum().unstack(fill_value=0)
    assert c["palet_sehir_medyan"] == pytest.approx(float(pal[c["sehir"]][pal[c["sehir"]] > 0].median()))
    assert c["palet_komsu_medyan"] == pytest.approx(float(pal[c["komsu"]][pal[c["komsu"]] > 0].median()))
    mt = t["magaza_teslim"].set_index("magaza_id")
    kap = t["arac_tipi"].set_index("arac_tipi").palet
    assert c["kapasite_palet"] == float(min(kap[mt.max_arac_tipi[x]] for x in a | b))
    ikisi = pal[(pal[c["sehir"]] > 0) & (pal[c["komsu"]] > 0)]
    assert c["ikisi_pazartesi"] == len(ikisi)
    assert c["sigan_pazartesi"] == int(((ikisi[c["sehir"]] + ikisi[c["komsu"]]) <= c["kapasite_palet"]).sum())
    ortak_sefer = [k_ for k_, (sl, _) in sf.items() if c["sehir"] in sl and c["komsu"] in sl]
    assert c["ortak_sefer"] == len(ortak_sefer) and c["ortak_pazartesi"] == len({k_[0] for k_ in ortak_sefer})
    og = pal.loc[sorted({k_[0] for k_ in ortak_sefer})]
    assert c["ortak_sigan_pazartesi"] == int(((og[c["sehir"]] + og[c["komsu"]]) <= c["kapasite_palet"]).sum())
    assert c["ortak_sehir_asan_pazartesi"] == int((og[c["sehir"]] > c["kapasite_palet"]).sum())
    sehir_sefer = p3[(p3.arac_tipi != sabitler.PARSIYEL) & p3.tarih.isin(og.index)
                     & (_sehir(oyuncak, p3.teslimat_id).to_numpy() == c["sehir"])]
    assert c["ortak_sehir_bolunen"] == int((sehir_sefer.pay < 1 - sabitler.EPS).sum())
    assert c["ortak_sehir_sefer"] == sorted(sehir_sefer.groupby("tarih").rota_no.nunique().astype(int).tolist())


def test_birlestirme_k3_konum_ve_tur(oyuncak, tmp_path, monkeypatch):
    """Yazı 4 (C1, I3): K3'ün planında planda geç teslimat (çarpanlar 1); kiralık tutulan pazartesi (planlanan
    ölçüm), Lumoda ve K3; çok şehirli seferde teslimatın şehrinin seferdeki sırası (1, 2, 3+) ve tek şehirli
    seferler: teslimat ve yol başına geç; şehir başına turlar (seferin şehirleri sırasıyla): teslimat ve geç."""
    from perakende_veri.lojistik import rota as _rota
    from rota_opt import hikaye
    man = GUNLER["manset"]
    monkeypatch.setattr(sabitler, "SAHNE_YAKIN_DK", 10_000)
    k = _k(oyuncak, tmp_path)
    ayarlar = _ayarlar()
    p0 = k.plan(kollar.KOLLAR["K0"], ayarlar["K0"], man)
    _elle_planla(k, monkeypatch, "K3", _elle_plan(p0, {
        (man[0], 0): ("kamyon", 1354.0, ["T000010", "T000011", "T000008", "T000009"])}))
    d = hikaye.birlestirme(k, man, ayarlar)
    t = oyuncak.tablolar
    p3 = k.plan(kollar.KOLLAR["K3"], ayarlar["K3"], man, kur=False)
    # bağımsız beklenti: tek çok şehirli sefer Ankara (2 teslimat) → İstanbul (2 teslimat)
    assert d["konum"]["1"]["teslimat"] == 2 and d["konum"]["2"]["teslimat"] == 2 and d["konum"]["3+"]["teslimat"] == 0
    assert d["konum"]["tek"]["teslimat"] == d["teslimat"] - 4
    assert d["sehirler"]["Ankara"]["turlar"]["Ankara→İstanbul"]["teslimat"] == 2
    assert d["sehirler"]["İstanbul"]["turlar"]["Ankara→İstanbul"]["teslimat"] == 2
    for y in sabitler.YOLLAR:
        assert sum(x["gec"][str(y)] for x in d["konum"].values()) == d["gec"][str(y)]
        for c, x in d["sehirler"].items():
            assert sum(z["gec"][str(y)] for z in x["turlar"].values()) >= x["k3_gec"][str(y)]
    for c, x in d["sehirler"].items():
        assert sum(z["teslimat"] for z in x["turlar"].values()) >= x["teslimat"]
    o3 = _rota.rota_olc_cekirdek(p3, t, None)
    assert d["plan_gec"] == int(o3.durak[o3.durak.pencere_ihlali | o3.durak.gun_kaymasi].teslimat_id.nunique())
    p0 = k.plan(kollar.KOLLAR["K0"], ayarlar["K0"], man, kur=False)
    o0 = _rota.rota_olc_cekirdek(p0, t, None)
    assert d["kiralik_pazartesi"] == {"K0": int(o0.sefer.groupby("tarih").kiralik.any().sum()),
                                      "K3": int(o3.sefer.groupby("tarih").kiralik.any().sum())}
    assert d["pazartesi"] == len(man)


def test_arac_k4_oyuncakta(oyuncak, tmp_path, monkeypatch):
    """Yazı 5: Lumoda'nın parsiyel teslimatlarının tek başına kendi araç seçeneği (`arac.uzak_adaylar`):
    aday, TL oranının medyanı, tek başına ucuz ve ucuzken planda geç (R18); K4'te kendi araca geçen
    teslimatlar, şehirleri, seferleri ve yol başına geçleri; yükü taşıyan en küçük tipten büyük tip
    seçilen sefer; K3 ve K4'ün planlanan TL'si (çarpanlar 1, ölçüm çekirdeği)."""
    from perakende_veri.lojistik import rota as _rota
    from rota_opt import arac, birlestirme, hikaye, sira, zaman
    man = GUNLER["manset"]
    k = _k(oyuncak, tmp_path)
    ayarlar = _ayarlar()
    for ad in ("K0", "K3"):
        k.plan(kollar.KOLLAR[ad], ayarlar[ad], man)
    # oyuncakta K4 Erzurum'u kendi aracına almıyor: elle plan (ilk gün Ankara seferinin sonuna, ikinci gün
    # kendi seferine)
    p0 = k.plan(kollar.KOLLAR["K0"], ayarlar["K0"], man, kur=False)
    _elle_planla(k, monkeypatch, "K4", _elle_plan(p0, {
        (man[0], 1): ("kamyon", 1354.0, ["T000010", "T000011", "T000012"]),
        (man[1], 2): ("kamyon", 1400.0, ["T000016"])}))
    d = hikaye.arac(k, man, ayarlar)
    assert (d["kendi_araca"], d["kendi_araca_sefer"], d["yalniz_uzak_sefer"]) == (2, 2, 1)
    assert d["kendi_araca_sehir"] == {"Erzurum": 2}
    g = girdi.kol_girdisi(oyuncak, man)
    _, par = sira.lumoda(g)
    par0 = set(par.teslimat_id)
    assert d["lumoda_parsiyel"] == len(par0) > 0
    oran, ucuz, ucuz_gec, n = [], 0, 0, 0
    for gun in g.gunler:
        u = arac.uzak_adaylar(gun, g, ayarlar["K4"])
        for r in u.adaylar:
            i = r.duraklar[0]
            n += 1
            oran.append(r.tl / u.parsiyel_tl[i])
            if r.tl < u.parsiyel_tl[i] - sabitler.EPS:
                ucuz += 1
                ucuz_gec += i not in u.kendi_araci
    assert (d["aday"], d["tek_ucuz"], d["tek_ucuz_planda_gec"]) == (n, ucuz, ucuz_gec)
    assert d["oran_medyan"] == pytest.approx(float(np.median(oran)))
    p4 = k.plan(kollar.KOLLAR["K4"], ayarlar["K4"], man, kur=False)
    sf = _sefer_sehirleri(oyuncak, p4)
    tasinan = set().union(*(x[1] for x in sf.values())) & par0
    assert d["kendi_araca"] == len(tasinan)
    assert d["kendi_araca_sehir"] == {str(c): int(n_) for c, n_ in
                                      _sehir(oyuncak, pd.Series(sorted(tasinan))).value_counts().items()}
    tasiyan = [x[1] for x in sf.values() if x[1] & tasinan]
    assert d["kendi_araca_sefer"] == len(tasiyan)
    assert d["yalniz_uzak_sefer"] == sum(x <= par0 for x in tasiyan)
    for y in sabitler.YOLLAR:
        ly = k.lumoda_olcumu(man, y)
        gg, itilen = olcu.gec_kumeleri(olcu.olc_gec(p4, oyuncak, y, ly), ly)
        assert d["kendi_araca_gec"][str(y)] == len((gg | itilen) & tasinan)
    b = zaman.baglam(g)
    r4 = p4[p4.arac_tipi != sabitler.PARSIYEL]
    buyuk = 0
    for _, x in r4.groupby(["tarih", "rota_no"]):
        yuk = birlestirme.yuk(list(x.teslimat_id), [float(p) for p in x.pay], b)
        buyuk += x.arac_tipi.iloc[0] != zaman.uygun_tipler(yuk, list(x.teslimat_id), g)[0]
    assert (d["tip_buyuk"], d["sefer"]) == (buyuk, len(sf))
    for ad in ("K3", "K4"):
        o = _rota.rota_olc_cekirdek(k.plan(kollar.KOLLAR[ad], ayarlar[ad], man, kur=False), oyuncak.tablolar, None)
        x = d["planlanan"][ad]
        assert x["rotali"] == pytest.approx(float(o.sefer.tl.sum()))
        assert x["parsiyel"] == pytest.approx(float(o.parsiyel.tl.sum()))
        assert x["toplam"] == pytest.approx(x["rotali"] + x["parsiyel"])

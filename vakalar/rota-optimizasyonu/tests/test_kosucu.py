"""Koşucu (`rota_opt.kosucu`): plan ve ölçüm önbelleği, gün birleşimi, plan denetimi, havuz, bloklar."""

import json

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

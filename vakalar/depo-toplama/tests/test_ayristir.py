"""Ayrıştırma kolu (`gelis`) ve vardiya sonrası çalışma (`ayristir`)."""

import json

import numpy as np
import pandas as pd
import pytest
from gelecek import T_LISTESI, gelecek_testi
from oyuncak import PENCERE
from test_k5 import AYARLAR
from test_kosucu import kucuk_izgara, kur  # noqa: F401 (fikstür)

from toplama_opt import ayristir, birlesim, girdi, kesim, kollar, kosucu, olcu, parca
from toplama_opt import sabitler as s
from toplama_opt.gelis import DOLU_ARABA, gelis_gruplari
from toplama_opt.plan import ARABA_UST
from toplama_opt.yakinlik import Havuz


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, *PENCERE)


def _havuz(emir_no, hacim):
    n = len(emir_no)
    return Havuz(np.array(emir_no), np.array(hacim, float), np.arange(n), np.zeros(n), np.zeros(n))


def test_gelis_sirasiyla_dolar():
    """Araba geliş sırasıyla dolar; sipariş sınırında ya da sıradaki sığmayınca kapanır, bir daha açılmaz."""
    ayar = AYARLAR[0].__class__(en_cok=3)
    a, b, c = gelis_gruplari([_havuz([9, 1, 5, 7, 3], [1] * 5), _havuz([0, 1, 2], [ARABA_UST * .6, ARABA_UST * .6, ARABA_UST * .1]), _havuz([4], [1])], ayar)
    assert a.tolist() == [1, 0, 0, 1, 0]  # sıra 1, 3, 5 | 7, 9
    assert b.tolist() == [0, 1, 1] and c.tolist() == [0]


@pytest.mark.parametrize("ayar", AYARLAR)
def test_yalniz_dalganin_ici_degisir(g, ayar):
    """Her emir bir kez; serbest anı, iş günü ve beklemeyen siparişler K5'inkilerle aynı; dalgada araba sayısı en azdır."""
    p, k5 = DOLU_ARABA.planla(g, ayar), kollar.KOLLAR["K5"].planla(g, ayar)
    assert parca.satir_ozeti(p) == parca.satir_ozeti(k5) and len(p) == len(k5) == len(g.satir)

    def emirler(x):
        return x.drop_duplicates("emir_id").assign(emir_id=lambda d: d.emir_id.astype(str)).set_index("emir_id")[["tarih", "serbest_dk"]].sort_index()
    pd.testing.assert_frame_equal(emirler(p), emirler(k5))
    online = p[p.emir_id.isin(g.emir.emir_id[g.emir.online])]
    n = online.groupby(["tarih", "tur_no"], observed=True).emir_id.nunique()
    assert n.max() <= ayar.en_cok and (n > 1).any()
    # dalgaya giren siparişler: aynı dalganın arabaları, sonuncusu dışında dolu (oyuncakta siparişler arabaya hep sığar)
    d = kesim.kesim_dalgalari(g, ayar)
    dalgada = g.emir.emir_id[g.emir.online.to_numpy() & ~d.tek]
    n = online[online.emir_id.isin(dalgada)].groupby(["tarih", "serbest_dk", "tur_no"], observed=True).emir_id.nunique()
    assert (n.groupby(["tarih", "serbest_dk"]).size() > 1).any()
    for _, x in n.groupby(["tarih", "serbest_dk"]):
        assert (np.sort(x.to_numpy())[1:] == ayar.en_cok).all()


@pytest.mark.parametrize("ayar", AYARLAR)
def test_gelecegi_gormez(ayar, oyuncak, g):
    a = gelecek_testi(DOLU_ARABA, g, ayar, T_LISTESI[1:], oyuncak)
    assert "oncelik" in a and (a.groupby("tur_no").emir_id.nunique() > 1).sum() > 5


@pytest.mark.parametrize("ayar", AYARLAR)
def test_birlesim_yalniz_onceligi_degistirir(ayar, oyuncak, g):
    """Turlar dolu arabanınkiler, öncelik K5'in yalın kesimininki; kol geleceği görmez."""
    p, dolu = birlesim.DOLU_YALIN.planla(g, ayar), DOLU_ARABA.planla(g, ayar)
    pd.testing.assert_frame_equal(p.drop(columns="oncelik"), dolu.drop(columns="oncelik"))
    tur = p.merge(g.emir[["emir_id", "online"]].astype({"emir_id": str}), left_on=p.emir_id.astype(str), right_on="emir_id")
    assert set(tur.oncelik[~tur.online] % 1440) == {18 * 60} and set(tur.oncelik[tur.online] % 1440) == {16 * 60}
    assert not np.array_equal(p.oncelik, dolu.oncelik)
    gelecek_testi(birlesim.DOLU_YALIN, g, ayar, T_LISTESI[1:], oyuncak)


def test_calisma_elle():
    """Pazartesi: sabah 06–14 (TP000), akşam 14–22 (TP001). Bitişten önce başlayan tur yalnız taşan kısmıyla sayılır."""
    vardiya = pd.DataFrame({"haftanin_gunu": [0, 0], "vardiya": ["sabah", "aksam"], "bas_dk": [360, 840], "bit_dk": [840, 1320], "kisi": [1, 1]})
    kisi = pd.DataFrame({"toplayici_id": ["TP000", "TP001"], "toplayici_no": [0, 1]})
    tur = pd.DataFrame({"tarih": pd.Timestamp("2024-01-01"), "toplayici_id": ["TP000", "TP001", "TP001", "TP001"],
                        "bas_dk": [820.0, 900.0, 1319.0, 1349.0], "bit_dk": [870.0, 930.0, 1349.0, 1361.0], "serbest_dk": [400, 900, 1319, 1200]})
    x = ayristir.calisma(tur, vardiya, kisi)
    assert x == pytest.approx({"sonra_saat": 41 / 60, "once_baslayan": 29 / 60, "son_dalga": 29 / 60, "asim_saat": 71 / 60})
    assert ayristir.calisma(tur.drop(columns="serbest_dk"), vardiya, kisi)["son_dalga"] is None
    y = ayristir.topla([x, x])
    assert y["asim_saat"] == pytest.approx(142 / 60) and ayristir.topla([{"son_dalga": None}] * 2) == {"son_dalga": None}


def test_yeniden_sec():
    """Bedel yalnız geç kuralının eşit saydığı satırlar arasında yeniden hesaplanır."""
    t = pd.DataFrame({"saat": [100.0, 101.0, 50.0], "bedel": [110.0, 111.0, 55.0], "oran_magaza": [.2, .2, .2], "oran_online": [.9, .9, 2.0]})
    assert ayristir.adaylar(t) == [0, 1]
    x = ayristir.yeniden_sec(t, {0: {"sonra_saat": 10.0, "asim_saat": 0.0}, 1: {"sonra_saat": 0.0, "asim_saat": 0.0}})
    assert (x["eski"]["konum"], x["sonra_saat"]["konum"], x["asim_saat"]["konum"]) == (0, 1, 0) and x["sonra_saat"]["bedel"] == [105.0, 101.0]
    tek = ayristir.yeniden_sec(t.assign(oran_online=[.9, .95, 2.0]), {})
    assert tek["aday"] == [0] and "sonra_saat" not in tek


@pytest.fixture
def hazir(oyuncak, tmp_path, kucuk_izgara):  # noqa: F811
    k = kur(oyuncak, tmp_path)
    for ad in ("kalibre", "manset", "sonradan"):
        kosucu.BLOKLAR[ad](k)
    return k


def test_blok(oyuncak, tmp_path, hazir):
    """Parçaların toplamı bütün pencereyi ölçmekle aynı; öbür blokların dosyalarına dokunmaz; ikinci koşu ölçmez."""
    k = hazir
    if not (k.dizin / "sonradan" / k.sonradan_anahtari / "manset" / "20230306" / "yalin_kesim.json").exists():
        pytest.skip("oyuncakta yalın kesim seçilmedi")
    once = {y: y.read_bytes() for y in tmp_path.rglob("*") if y.is_file()}
    kosucu.BLOKLAR["ayristir"](k)
    assert all(y.read_bytes() == x for y, x in once.items())
    d, ayar, pen = k._json("ayristir"), k.ayarlar()["K5"], k.pencereler["manset"]
    plan = DOLU_ARABA.planla(girdi.kol_girdisi(oyuncak, *pen), ayar)
    a = olcu.ayrintili(plan, olcu.pencere_verisi(oyuncak, *pen, s.AYIRMA_SN), 1)
    x = d["dolu_araba"]["yillar"]["2023"]["1"]
    assert x["toplayici_saat"] == pytest.approx(a.kirilim["toplayici_saat"], rel=1e-12) and x["emir"] == a.kirilim["emir"]
    assert set(d["calisma"]) == set(ayristir.PLANLAR) and d["planlar"]["manset"]["dolu_araba"] == d["planlar"]["manset"]["defter"]
    for ad in ("K0", "K5"):
        c, o = d["calisma"][ad]["yillar"]["2023"]["2"], k.ozet("manset", ad, k.ayarlar()[ad], 2)
        assert c["sonra_saat"] - c["once_baslayan"] == pytest.approx(o["mesai_sonrasi_saat"], abs=1e-9)
    b = k._json("birlesim")
    plan = birlesim.DOLU_YALIN.planla(girdi.kol_girdisi(oyuncak, *pen), ayar)
    a = olcu.ayrintili(plan, olcu.pencere_verisi(oyuncak, *pen, s.AYIRMA_SN), 1)
    y = b["olcum"]["yillar"]["2023"]["1"]
    assert y["toplayici_saat"] == pytest.approx(a.kirilim["toplayici_saat"], rel=1e-12) and y["tur"] == x["tur"]
    assert b["planlar"]["manset"]["dolu_yalin"] == b["planlar"]["manset"]["defter"]
    k2 = kur(oyuncak, tmp_path)
    kosucu.BLOKLAR["ayristir"](k2)
    assert not any("sn; geçen" in x for x in k2.satirlar) and k2._json("ayristir") == d and k2._json("birlesim") == b


def test_saklananla_ayni_olmali(tmp_path, hazir, monkeypatch):
    """Yeniden ölçüm saklanan ölçümden ayrılırsa, ya da kol emir düşürürse koşu durur."""
    k = hazir
    y = next(iter(tmp_path.glob("olcum/*/kal/*/K0_*.json")))
    d = json.loads(y.read_text(encoding="utf-8"))
    d["olcum"]["0|10.0"]["toplayici_saat"] += 1e-6
    y.write_text(json.dumps(d), encoding="utf-8")
    k._okunan.clear()
    with pytest.raises(RuntimeError, match="ölçüm saklananla aynı değil"):
        kosucu.BLOKLAR["ayristir"](k)


def test_eksik_emir_durdurur(hazir, monkeypatch):
    asil = parca.parca_plani

    def eksik(kol, *a, **kw):
        p = asil(kol, *a, **kw)
        return p[p.emir_id != p.emir_id.iloc[-1]].reset_index(drop=True) if kol.ad == ayristir.DOLU else p
    monkeypatch.setattr(parca, "parca_plani", eksik)
    with pytest.raises(RuntimeError, match="tam bir kez"):
        kosucu.BLOKLAR["ayristir"](hazir)


def test_anahtar(monkeypatch):
    """Yeni modüller yalnız kendi anahtarlarını değiştirir."""
    a, asil = kosucu.anahtarlar("x"), kosucu._kaynak
    for ad, degisen in (("gelis", "ayristir"), ("ayristir", "ayristir"), ("birlesim", "birlesim")):
        monkeypatch.setattr(kosucu, "_kaynak", lambda m, ad=ad: asil(m) + (b"#" if m.__name__ == f"toplama_opt.{ad}" else b""))
        assert {k for k, v in kosucu.anahtarlar("x").items() if v != a[k]} == {degisen}

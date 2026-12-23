"""K5'in kuyruk önceliği için üç kural: aynı turlar, yalnız `oncelik` sütunu başka; sonradan denenen blok."""

import json

import numpy as np
import pandas as pd
import pytest
from gelecek import T_LISTESI, gelecek_testi
from oyuncak import PENCERE
from test_k5 import AYARLAR
from test_kosucu import kucuk_izgara, kur  # noqa: F401 (fikstür)

from perakende_veri.lojistik import sabitler as ls
from toplama_opt import girdi, kalibrasyon, kesim, kollar, kosucu, olcu, oncelik, parca, sonradan
from toplama_opt import sabitler as s


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, *PENCERE)


def _planlar(g, ayar):
    return {ad: k.planla(g, ayar) for ad, k in oncelik.KURALLAR.items()}


@pytest.mark.parametrize("ayar", AYARLAR)
def test_yalniz_oncelik_degisir(g, ayar):
    """`bugunku` K5'in planının kendisidir; öbürleri ondan yalnız `oncelik` sütununda ayrılır."""
    p = _planlar(g, ayar)
    assert list(p) == ["bugunku", "gece_once", "yalin_kesim"]
    pd.testing.assert_frame_equal(p["bugunku"], kollar.KOLLAR["K5"].planla(g, ayar), check_exact=True)
    for ad in ("gece_once", "yalin_kesim"):
        pd.testing.assert_frame_equal(p[ad].drop(columns="oncelik"), p["bugunku"].drop(columns="oncelik"), check_exact=True)
        assert (p[ad].oncelik != p["bugunku"].oncelik).any()


@pytest.mark.parametrize("ayar", AYARLAR)
def test_yalin_kesim(g, ayar):
    """Öncelik turdaki en erken kesimin kendisi, iş gününün 00:00'ına göre; mağaza 18:00."""
    p = _planlar(g, ayar)["yalin_kesim"]
    magaza = p.emir_id.str.startswith("M-")
    assert (p.oncelik[magaza] == ls.DEPO_HAZIR_DK).all() and magaza.any()
    d = pd.Series(kesim.kesim_dalgalari(g, ayar).kesim, index=g.emir.emir_id)
    beklenen = p.emir_id.map(d).groupby([p.tarih, p.tur_no]).transform("min")
    np.testing.assert_array_equal(p.oncelik[~magaza], beklenen[~magaza])
    son = p.tarih == p.tarih.max()  # pencerenin son günü ertelenmez: akşamının kesimi her ayarda ertesi gündür
    assert set(p.oncelik[~magaza & ~son]) == ({960} if ayar.aksam_ertele else {960, 2400}) and set(p.oncelik[~magaza & son]) == {960, 2400}


@pytest.mark.parametrize("ayar", AYARLAR)
def test_gece_once(g, ayar):
    """Vardiya açılışında serbest online turlar bütün öbür işlerin önünde; iki öbeğin kendi içindeki sıra bugünkü."""
    p = _planlar(g, ayar)
    a, b = p["bugunku"], p["gece_once"]
    gece = ~a.emir_id.str.startswith("M-") & (a.serbest_dk <= 360)
    assert gece.any() and (~gece).any()
    for gun in a.tarih.unique():
        x = b[b.tarih == gun]
        assert x.oncelik[gece].max() < x.oncelik[~gece].min()
    for m in (gece, ~gece):
        np.testing.assert_array_equal(np.argsort(a.oncelik[m], kind="stable"), np.argsort(b.oncelik[m], kind="stable"))
    np.testing.assert_array_equal(a.oncelik[~gece], b.oncelik[~gece])


@pytest.mark.parametrize("ayar", AYARLAR)
@pytest.mark.parametrize("ad", list(oncelik.KURALLAR))
def test_gelecegi_gormez(ad, ayar, oyuncak, g):
    a = gelecek_testi(oncelik.KURALLAR[ad], g, ayar, T_LISTESI[1:], oyuncak)
    assert "oncelik" in a and (a.groupby("tur_no").emir_id.nunique() > 1).sum() > 5


def _hazir(oyuncak, dizin):
    k = kur(oyuncak, dizin)
    for ad in ("kalibre", "manset"):
        kosucu.BLOKLAR[ad](k)
    return k


def test_secim_yalniz_2023te(oyuncak, tmp_path, kucuk_izgara, monkeypatch):  # noqa: F811
    """Seçim manşet penceresi ölçülmeden, yalnız 2023 yol 0'dan ve kalibrasyonun kendi kuralıyla yapılır."""
    k = _hazir(oyuncak, tmp_path)
    olay, gorulen = [], []
    asil_secim, asil_kos = kalibrasyon.secim, k._kos
    monkeypatch.setattr(kalibrasyon, "secim", lambda t: gorulen.append(t) or olay.append("secim") or asil_secim(t))
    monkeypatch.setattr(k, "_kos", lambda blok, isler: olay.append(isler[0][2][1].pencere[0].strftime("%Y%m%d")) or asil_kos(blok, isler))
    kosucu.BLOKLAR["sonradan"](k)
    assert olay == ["20230304", "secim", "20230306"]
    d = json.loads((tmp_path / "sonradan.json").read_text(encoding="utf-8"))
    t, k5 = gorulen[0], k.ayarlar()["K5"]
    assert [r["kural"] for r in d["secim"]["tablo"]] == ["bugunku", "gece_once", "yalin_kesim"]
    assert t.saat[0] == k.ozet("kal", "K5", k5, 0)["toplayici_saat"]  # bugünkü kural K5'in saklanan ölçümü
    assert d["secim"]["kural"] == list(oncelik.KURALLAR)[asil_secim(t)[0]]
    # manşette yalnız seçilen kural ve daha önce bir kez ölçülmüş olan "gece havuzu önce"
    assert set(d["manset"]) == {d["secim"]["kural"], "gece_once"}
    for yillar in d["manset"].values():
        assert all(sorted(o) == [str(y) for y in s.YOLLAR] for o in yillar.values())
    assert all(yol == ["0|10.0"] for yol in ([*json.loads(y.read_text(encoding="utf-8"))["olcum"]]
                                              for y in tmp_path.glob("sonradan/*/kal/*/*.json")))


def test_olcum_butun_pencere(oyuncak, tmp_path, kucuk_izgara):  # noqa: F811
    """Parçaların toplamı, pencereyi tek seferde ölçmekle aynı; ikinci koşu yeniden ölçmez."""
    k = _hazir(oyuncak, tmp_path)
    once = {y: y.read_bytes() for y in tmp_path.rglob("*") if y.is_file()}
    kosucu.BLOKLAR["sonradan"](k)
    assert all(y.read_bytes() == x for y, x in once.items())  # saklanan plan, grup ve ölçümlere dokunmaz
    d = k._json("sonradan")
    ayar = k.ayarlar()["K5"]
    plan = oncelik.KURALLAR["gece_once"].planla(girdi.kol_girdisi(oyuncak, *k.pencereler["manset"]), ayar)
    o = olcu.olc(plan, olcu.pencere_verisi(oyuncak, *k.pencereler["manset"], s.AYIRMA_SN), 1)
    x = d["manset"]["gece_once"]["2023"]["1"]
    assert x["toplayici_saat"] == pytest.approx(o["toplayici_saat"], rel=1e-12) and x["emir"] == o["emir"]
    k2 = kur(oyuncak, tmp_path)
    kosucu.BLOKLAR["sonradan"](k2)
    assert not any("sn; geçen" in x for x in k2.satirlar) and k2._json("sonradan") == d


def test_baska_grup_ya_da_eksik_emir_durdurur(oyuncak, tmp_path, kucuk_izgara, monkeypatch):  # noqa: F811
    """Turları değişen ya da emir düşüren kural koşuyu durdurur; saklanan gruplarda olmayan havuz da."""
    k = _hazir(oyuncak, tmp_path)
    asil = parca.parca_plani

    def bozan(boz):
        def f(kol, *a, **kw):
            p = asil(kol, *a, **kw)
            return boz(p) if kol.ad == "gece_once" else p
        return f

    monkeypatch.setattr(parca, "parca_plani", bozan(lambda p: p.assign(serbest_dk=p.serbest_dk + 1)))
    with pytest.raises(RuntimeError, match="yalnız öncelik"):
        kosucu.BLOKLAR["sonradan"](k)
    monkeypatch.setattr(parca, "parca_plani", bozan(lambda p: p.iloc[:-1]))
    with pytest.raises(RuntimeError, match="yalnız öncelik"):
        kosucu.BLOKLAR["sonradan"](k)
    monkeypatch.setattr(parca, "parca_plani", asil)
    for y in tmp_path.glob("gruplar/*/kal/*.npz"):
        y.unlink()
    with pytest.raises(RuntimeError, match="saklanan gruplar"):
        kosucu.BLOKLAR["sonradan"](k)


def test_anahtar(monkeypatch):
    """Yeni modüller yalnız kendi anahtarlarını değiştirir: saklanan plan ve ölçümler geçerli kalır."""
    a, asil = kosucu.anahtarlar("x"), kosucu._kaynak
    for ad in ("oncelik", "sonradan"):
        monkeypatch.setattr(kosucu, "_kaynak", lambda m, ad=ad: asil(m) + (b"#" if m.__name__ == f"toplama_opt.{ad}" else b""))
        assert {k for k, v in kosucu.anahtarlar("x").items() if v != a[k]} == {"sonradan"}


def test_blok_sirasi():
    b = list(kosucu.BLOKLAR)
    assert b.index("manset") < b.index("sonradan") < b.index("ayristir") == b.index("olc") - 1
    assert sonradan.ONCEDEN_OLCULEN == "gece_once"

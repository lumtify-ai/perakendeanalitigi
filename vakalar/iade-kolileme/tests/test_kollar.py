"""Kollar ve turlar: her iade bir kez, parti sınırı, arabanın kapasitesi ve yükleme sırası, iadesiz parti, sıralı kol."""

import dataclasses

import numpy as np
import pandas as pd
import pytest

from iade_opt import kollar
from iade_opt.kollar import KOLLAR
from iade_opt.yuruyus import Mesafe, s_sirasi
from oyuncak import BOS_GUN, EKSIK_GUN, GUNLER

K = 4
KAPASITE = {"Orta": 8, "Büyük": 5, "Çok Büyük": 3}
PARTILI = [ad for ad, k in KOLLAR.items() if k.kapanis == "parti"]


@pytest.fixture(scope="module")
def planlar(g):
    return {ad: kollar.plan(k, g, K) for ad, k in KOLLAR.items()}


@pytest.fixture(scope="module")
def turlar(g, planlar):
    return {ad: kollar.turlar(k, planlar[ad], g) for ad, k in KOLLAR.items()}


def _gelis(g, p):
    """Plan satırlarının geliş partisi."""
    return p.iade_id.map(g.iade.set_index("iade_id").parti).to_numpy()


def test_kol_tablosu():
    """Plandaki tablo; kontrol kolları karşılaştırıldıkları basamaktan tek alanda ayrılır (`ikisi` ve büyük koliler dahil)."""
    assert [k.ad for k in KOLLAR.values()] == list(KOLLAR) == [
        "I0", "I1", "I2", "I3", "I4", "I2_gun", "I4_gun", "I2_arabasiz", "I4_arabasiz",
        "I0_buyuk", "I1_buyuk", "I2_buyuk", "I3_buyuk", "I4_buyuk", "I0_cok_buyuk", "ikisi", "yogunluk", "sirali"]
    assert dataclasses.astuple(KOLLAR["I0"]) == ("I0", "Orta", "yok", "gun", True, False, False)

    def fark(a, b):
        a, b = (dataclasses.asdict(KOLLAR[x]) for x in (a, b))
        return {c: a[c] for c in a if c != "ad" and a[c] != b[c]}

    beklenen = {
        ("I1", "I0"): {"araba": True}, ("I2", "I1"): {"kapanis": "parti", "rezerv": False}, ("I3", "I2"): {"acik": True},
        ("I4", "I2"): {"ayirma": "koridor"}, ("I2_gun", "I2"): {"kapanis": "gun"}, ("I4_gun", "I4"): {"kapanis": "gun"},
        ("I2_arabasiz", "I2"): {"araba": False}, ("I4_arabasiz", "I4"): {"araba": False},
        ("I0_buyuk", "I0"): {"koli": "Büyük"}, ("I1_buyuk", "I1"): {"koli": "Büyük"}, ("I2_buyuk", "I2"): {"koli": "Büyük"}, ("I3_buyuk", "I3"): {"koli": "Büyük"},
        ("I4_buyuk", "I4"): {"koli": "Büyük"}, ("I0_cok_buyuk", "I0"): {"koli": "Çok Büyük"},
        ("ikisi", "I4"): {"acik": True}, ("yogunluk", "I4"): {"ayirma": "yogunluk"}, ("sirali", "I2"): {"ayirma": "sirali"}}
    assert {ikili: fark(*ikili) for ikili in beklenen} == beklenen


@pytest.mark.parametrize("ad", KOLLAR)
def test_her_iade_bir_kez(g, planlar, turlar, ad):
    p = planlar[ad]
    assert p.groupby("iade_id").adet.sum().to_dict() == g.iade.set_index("iade_id").adet.to_dict()
    # her koli tam bir turda, bütün adedi ve gözleriyle
    binen = [(t.gun, k.no) for t in turlar[ad] for k in t.koliler]
    assert len(set(binen)) == len(binen)
    assert set(binen) == set(zip(p.tarih, p.koli_no))
    assert sum(k.adet for t in turlar[ad] for k in t.koliler) == g.iade.adet.sum()
    goz = p.assign(goz=p.iade_id.map(g.iade.set_index("iade_id").goz)).groupby(["tarih", "koli_no"]).goz.agg(set)
    assert all({z.lokasyon_id for z in k.gozler} == goz[(t.gun, k.no)] for t in turlar[ad] for k in t.koliler)


@pytest.mark.parametrize("ad", KOLLAR)
def test_parti_siniri(g, planlar, turlar, ad):
    """Parti kapanışlı kolda koli de araba da tek partinindir. Gün kapanışlı kolda araba günü aşmaz ve son kolisinin
    kapandığı partide çıkar."""
    p = planlar[ad].assign(gelis=_gelis(g, planlar[ad]))
    gelis = p.groupby(["tarih", "koli_no"]).gelis.agg(set)
    if ad in PARTILI:
        assert (gelis.map(len) == 1).all()
    else:
        assert (gelis.map(len) > 1).any()
    for t in turlar[ad]:
        assert t.parti == max(k.parti for k in t.koliler)
        icerik = set().union(*(gelis[(t.gun, k.no)] for k in t.koliler))
        assert icerik == {t.parti} if ad in PARTILI else max(icerik) <= t.parti


@pytest.mark.parametrize("ad", KOLLAR)
def test_araba_kapasitesi(turlar, ad):
    """8 Orta, 5 Büyük, 3 Çok Büyük; araba yoksa bir. Bir önceki dolmadan yeni araba başlamaz."""
    kol = KOLLAR[ad]
    kap = KAPASITE[kol.koli] if kol.araba else 1
    boylar = {}
    for t in turlar[ad]:
        boylar.setdefault((t.gun, t.parti if kol.kapanis == "parti" else 0), []).append(len(t.koliler))
    assert max(map(max, boylar.values())) == kap
    for x in boylar.values():
        assert set(x[:-1]) <= {kap} and 1 <= x[-1] <= kap


def test_kapasite_uc_koli(g):
    for tip, n in KAPASITE.items():
        assert kollar.araba_kapasitesi(tip, g) == n


@pytest.mark.parametrize("ad", KOLLAR)
def test_yukleme_sirasi(turlar, ad):
    """Araba bölge, sonra kapanış sırasıyla dolar; `gun` kapanışında sıra bütün günündür."""
    kol = KOLLAR[ad]
    kapsam = {}
    for t in turlar[ad]:
        kapsam.setdefault((t.gun, t.parti if kol.kapanis == "parti" else 0), []).extend((k.bolge, k.no) for k in t.koliler)
    assert all(x == sorted(x) for x in kapsam.values())
    if kol.ayirma in ("koridor", "yogunluk"):
        assert max(b for x in kapsam.values() for b, _ in x) == K - 1


def test_turlar_satir_sirasindan_bagimsiz(g, planlar, turlar):
    for ad in ("I1", "I4"):
        karisik = planlar[ad].sample(frac=1, random_state=1)
        assert kollar.turlar(KOLLAR[ad], karisik, g) == turlar[ad]


def test_i1_i0_kolileri_ayni(planlar):
    pd.testing.assert_frame_equal(planlar["I1"], planlar["I0"])


def test_i3_i2_kolileri_ayni(planlar):
    pd.testing.assert_frame_equal(planlar["I3"], planlar["I2"])
    assert not planlar["I2"].equals(planlar["I1"])  # parti sonu gerçekten koli kapatır


def test_iadesiz_parti(turlar):
    """Hiç iade gelmeyen gün ya da partide tur yoktur; öbür partiler etkilenmez."""
    for ad, tt in turlar.items():
        assert BOS_GUN not in {t.gun for t in tt}
        assert {t.gun for t in tt} == set(GUNLER.drop(BOS_GUN))
        assert 960 not in {t.parti for t in tt if t.gun == EKSIK_GUN}
    assert {t.parti for t in turlar["I2"] if t.gun == EKSIK_GUN} == {510, 750}


def test_bolge_sayisi_ister(g):
    """Ayıran kol K ister; ayırmayan kolun planı K'ya bakmaz."""
    for k in (None, 0):
        with pytest.raises(ValueError, match="K"):
            kollar.plan(KOLLAR["I4"], g, k)
    pd.testing.assert_frame_equal(kollar.plan(KOLLAR["I2"], g, None), kollar.plan(KOLLAR["I2"], g, 16))


def test_bilinmeyen_iade_reddedilir(g, planlar):
    p = planlar["I2"].assign(iade_id="yok")
    with pytest.raises(ValueError, match="iade_id"):
        kollar.turlar(KOLLAR["I2"], p, g)


def test_sirali_kol_goz_sirasinda(g, planlar):
    """Partinin iadeleri gözlerinin S sırasıyla dolar: art arda koliler yürüyüşte geri dönmez. Tek açık koli vardır."""
    m = Mesafe(g.lokasyon)
    d = g.iade.set_index("iade_id")
    p = planlar["sirali"]
    p = p.assign(goz=p.iade_id.map(d.goz), gelis=p.iade_id.map(d.parti))
    assert (p.bolge == 0).all()
    for _, x in p.groupby(["tarih", "gelis"]):
        yer = {z.lokasyon_id: i for i, z in enumerate(s_sirasi(m.goz(k) for k in x.goz))}
        assert np.all(np.diff(x.goz.map(yer).to_numpy()) >= 0)
    # öbür bütün kollarda parti içi sıra geliş sırasıdır
    q = planlar["I2"]
    assert q.drop_duplicates("iade_id").iade_id.tolist() == g.iade.iade_id.tolist()

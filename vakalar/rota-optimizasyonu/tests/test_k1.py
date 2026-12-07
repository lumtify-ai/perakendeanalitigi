"""K1 Sıra (`rota_opt.sira`): Lumoda'nın seferleri, sefer içinde km'yi en aza indiren sıra."""

import dataclasses
from itertools import permutations

import numpy as np
import pandas as pd
import pytest

from oyuncak import PAZARTESILER, tek_sefer_girdisi
from rota_opt import denetim, girdi, kollar, sabitler, sira, zaman
from rota_opt.ayar import Ayar

EPS = sabitler.EPS


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, PAZARTESILER)


def _seferler(plan) -> dict:
    """(tarih, rota_no) -> (kaynak, arac_tipi, {(teslimat_id, pay)})"""
    r = plan[plan.arac_tipi != sabitler.PARSIYEL]
    return {k: (d.kaynak.iloc[0], d.arac_tipi.iloc[0], frozenset(zip(d.teslimat_id, d.pay)))
            for k, d in r.groupby(["tarih", "rota_no"])}


def _sira(plan) -> list[str]:
    r = plan[plan.arac_tipi != sabitler.PARSIYEL].sort_values("sira")
    return list(r.teslimat_id)


def _parsiyel(plan):
    return plan[plan.arac_tipi == sabitler.PARSIYEL].reset_index(drop=True)


def _ayni_seferler(plan, k0):
    assert list(plan.columns) == list(kollar.PLAN_SUTUNLARI)
    assert _seferler(plan) == _seferler(k0)
    pd.testing.assert_frame_equal(_parsiyel(plan), _parsiyel(k0))
    r = plan[plan.arac_tipi != sabitler.PARSIYEL]
    for _, d in r.groupby(["tarih", "rota_no"]):
        assert list(d.sira) == list(range(1, len(d) + 1))
        assert d.cikis_dk.notna().sum() == 1 and pd.notna(d.cikis_dk.iloc[0])


def test_k1_ayni_seferler(g):
    k0 = kollar.k0_lumoda(g)
    k1 = sira.k1_sira(g, Ayar())
    _ayni_seferler(k1, k0)
    denetim.plan_denetle(k1, g)
    t = tek_sefer_girdisi(10, tohum=3)
    _ayni_seferler(sira.k1_sira(t, Ayar()), kollar.k0_lumoda(t))


def test_k1_kalkis_lumoda_kurali(g):
    for x in (g, tek_sefer_girdisi(10, tohum=11)):
        k1 = sira.k1_sira(x, Ayar())
        r = k1[k1.arac_tipi != sabitler.PARSIYEL]
        for _, d in r.groupby(["tarih", "rota_no"]):
            assert d.cikis_dk.iloc[0] == zaman.lumoda_kalkisi(d.teslimat_id.iloc[0], d.arac_tipi.iloc[0], x)
    # ilk durak değişince kalkış da değişir (yeni ilk durağınki)
    eski = x.lumoda_rota.sort_values("sira")
    assert d.teslimat_id.iloc[0] != eski.teslimat_id.iloc[0]
    assert d.cikis_dk.iloc[0] != eski.cikis_dk.iloc[0]


@pytest.mark.parametrize("n, esik", [(5, 8), (10, 8), (7, 3)])
def test_k1_km_azalmaz(g, n, esik):
    s0 = zaman.plan_seferleri(kollar.k0_lumoda(g), g)
    s1 = zaman.plan_seferleri(sira.k1_sira(g, Ayar(tam_sayim_esigi=esik)), g)
    assert (s1.km.to_numpy() <= s0.km.to_numpy() + EPS).all()
    # karışık Lumoda sırasında kazanç kesin
    t = tek_sefer_girdisi(n, tohum=11)
    k0 = zaman.plan_seferleri(kollar.k0_lumoda(t), t).km.iloc[0]
    k1 = zaman.plan_seferleri(sira.k1_sira(t, Ayar(tam_sayim_esigi=esik)), t).km.iloc[0]
    assert k1 < k0 - 1.0


def test_k1_tam_sayim_optimum():
    for tohum in range(5):
        t = tek_sefer_girdisi(5, tohum=tohum)
        ids = sorted(t.teslimat.teslimat_id)
        km = {p: sira.tur_km(list(p), t) for p in permutations(ids)}
        en_iyi = min(km.values())
        beklenen = min(p for p, k in km.items() if k <= en_iyi + EPS)  # eşitlikte sözlük sırası
        plan = sira.k1_sira(t, Ayar())
        assert tuple(_sira(plan)) == beklenen
        assert zaman.plan_seferleri(plan, t).km.iloc[0] == pytest.approx(en_iyi, abs=EPS)


def test_k1_esitlikte_sozluk_sirasi():
    # iki durak: gidiş-dönüş km'si iki sırada da aynı (mesafe simetrik); T000000 önce
    t = tek_sefer_girdisi(2, sira=[1, 0])
    assert _sira(sira.k1_sira(t, Ayar())) == ["T000000", "T000001"]
    assert _sira(sira.k1_sira(t, Ayar(tam_sayim_esigi=1))) == ["T000001", "T000000"]  # 2-opt eşitlikte kıpırdamaz


def test_k1_iki_opt_yerel_optimum():
    for tohum in range(3):
        t = tek_sefer_girdisi(10, tohum=tohum)
        r = _sira(sira.k1_sira(t, Ayar(tam_sayim_esigi=8)))
        assert sorted(r) == sorted(t.teslimat.teslimat_id)
        km = sira.tur_km(r, t)
        assert km <= sira.tur_km(_sira(kollar.k0_lumoda(t)), t) + EPS
        for i in range(len(r) - 1):
            for j in range(i + 1, len(r)):
                hamle = r[:i] + r[i:j + 1][::-1] + r[j + 1:]
                assert sira.tur_km(hamle, t) >= km - EPS, (tohum, i, j)


def _karistir(g, tohum):
    """Bütün tabloların satırları karışık, aynı içerik."""
    rng = np.random.default_rng(tohum)
    return dataclasses.replace(g, **{
        f.name: getattr(g, f.name).sample(frac=1.0, random_state=rng).reset_index(drop=True)
        for f in dataclasses.fields(g) if f.name != "gunler"})


def test_k1_belirlenimci(g):
    for x in (g, tek_sefer_girdisi(10, tohum=5)):
        a = sira.k1_sira(x, Ayar())
        for tohum in (1, 2):
            pd.testing.assert_frame_equal(sira.k1_sira(_karistir(x, tohum), Ayar()), a)


@pytest.mark.veri
def test_k1_veride_gecerli(veri):
    """Bir kalibrasyon pazartesisi: K1 geçerli, seferler K0'ınki, sefer başına km azalmaz."""
    v = girdi.kol_girdisi(veri, [pd.Timestamp("2023-03-06")])
    k0, k1 = kollar.k0_lumoda(v), sira.k1_sira(v, Ayar())
    _ayni_seferler(k1, k0)
    denetim.plan_denetle(k1, v)
    s0, s1 = zaman.plan_seferleri(k0, v), zaman.plan_seferleri(k1, v)
    assert (s1.km.to_numpy() <= s0.km.to_numpy() + EPS).all()


def _yalniz_parsiyel(g):
    """Bütün teslimatları parsiyel giden girdi (oyuncağın Erzurum teslimatları)."""
    k0 = kollar.k0_lumoda(g)
    return g.alt(k0.teslimat_id[k0.arac_tipi == sabitler.PARSIYEL])


def test_k1_yalniz_parsiyel(g):
    """Rotalı seferi olmayan girdi: K1 geçerli ve K0'ın parsiyel satırlarıyla aynı (uyarısız)."""
    x = _yalniz_parsiyel(g)
    k0 = kollar.k0_lumoda(x)
    assert len(k0) > 0 and (k0.arac_tipi == sabitler.PARSIYEL).all()
    k1 = sira.k1_sira(x, Ayar())
    denetim.plan_denetle(k1, x)
    pd.testing.assert_frame_equal(k1, k0)


def test_plan_kur_tipleri_sabit(g):
    """Boş parçalar birleştirmeye girmez: yalnız parsiyel, yalnız rotalı ve ikisi de boş planlarda
    sütun tipleri K0'ınkiyle aynı."""
    k0 = kollar.k0_lumoda(g)
    parsiyel = k0[k0.arac_tipi == sabitler.PARSIYEL]
    rotalar = [(t, rn, ky, tip, zaman.lumoda_kalkisi(ids[0], tip, g), ids, pay)
               for t, rn, ky, tip, ids, pay in sira.seferler(k0)]
    for plan in (sira.plan_kur([], parsiyel), sira.plan_kur(rotalar, parsiyel.iloc[:0]),
                 sira.plan_kur([], parsiyel.iloc[:0]), sira.plan_kur(rotalar, parsiyel)):
        assert plan.dtypes.to_dict() == k0.dtypes.to_dict()
    assert len(sira.plan_kur([], parsiyel.iloc[:0])) == 0

"""Tam çözüm: küçük havuzda bütün uygun gruplar arasından süresi en kısa bölüşüm, ve sezgisellerin ona uzaklığı."""

import dataclasses

import numpy as np
import pulp
import pytest
from oyuncak import BUYUK, PENCERE
from test_k3 import ARABA, _havuz, _rastgele, _sure

from toplama_opt import girdi, tam, yakinlik, yerel
from toplama_opt.ayar import Ayar

K5 = Ayar(yerel_tur=5)


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, *PENCERE)


def _bolusumler(n):
    """n siparişin bütün bölüşümleri (n = 6'da 203), grup numaraları ilk görülme sırasıyla."""
    liste = [[0]]
    for _ in range(n - 1):
        liste = [b + [k] for b in liste for k in range(max(b) + 2)]
    return [np.array(b) for b in liste]


def test_tam_kaba_kuvvet():
    """6 siparişte bütün bölüşümleri deneyen yazımla aynı süre; sınır 2, 3 ve 4 sipariş, dar ve geniş hacim."""
    assert len(_bolusumler(6)) == 203
    r = np.random.default_rng(4)
    cok = 0
    for en_cok, ayirma, hacim in ((4, 10, (1, 40)), (4, 0, (100, 200)), (3, 10, (1, 40)), (2, 5, (150, 300)), (4, 30, (1, 40))):
        h = _rastgele(r, 6, hacim=hacim)
        s = tam.tam_grupla(h, Ayar(ayirma_sn=ayirma), en_cok)
        uygun = [b for b in _bolusumler(6) if np.bincount(b).max() <= en_cok
                 and np.bincount(b, weights=h.hacim).max() <= ARABA + 1e-9]
        assert s.optimal and s.sure_sn == pytest.approx(min(_sure(h, b, ayirma) for b in uygun), abs=1e-6)
        assert s.sure_sn == pytest.approx(_sure(h, s.grup, ayirma), abs=1e-6)
        assert any((b == s.grup).all() for b in uygun)  # sınırlara uyar, ilk görülme sırasıyla numaralı
        cok += np.bincount(s.grup).max() > 1
    assert cok >= 3


@pytest.mark.parametrize("en_cok", [3, 4])
def test_tam_sezgiselden_kotu_degil(en_cok):
    r = np.random.default_rng(12)
    gecilen = 0
    for n in (7, 8, 9, 10, 10, 10):
        h = _rastgele(r, n, hacim=(20, 160))
        s = tam.tam_grupla(h, K5, en_cok)
        k3 = yakinlik.grupla(h, K5, en_cok)
        assert s.optimal
        for grup in (k3, yerel.iyilestir(h, k3, K5, en_cok), np.arange(n)):
            assert s.sure_sn <= _sure(h, grup, K5.ayirma_sn) + 1e-6
        gecilen += s.sure_sn < _sure(h, k3, K5.ayirma_sn) - 1
    assert gecilen > 1  # tam çözüm K3'ün bulamadığını buluyor


def test_tam_sinirlar(monkeypatch):
    """Sığmayan sipariş tek başına yine uygundur; büyük havuz reddedilir; kanıtlanmayan çözüm `optimal` değildir."""
    h = _havuz([[(3, 10)]] * 3, [600.0, 200.0, 280.0])
    assert tam.tam_grupla(h, Ayar(ayirma_sn=0)).grup.tolist() == [0, 1, 1]
    assert tam.tam_grupla(_havuz([[(3, 10)]]), Ayar()).grup.tolist() == [0]
    with pytest.raises(ValueError):
        tam.tam_grupla(_havuz([[(3, 10)]] * 11), Ayar())
    asil = pulp.LpProblem.solve

    def suresi_dolan(p, cozucu):
        asil(p, cozucu)
        p.assignStatus(pulp.LpStatusOptimal, pulp.LpSolutionIntegerFeasible)

    monkeypatch.setattr(pulp.LpProblem, "solve", suresi_dolan)
    s = tam.tam_grupla(h, Ayar(ayirma_sn=0))
    assert not s.optimal and s.grup.tolist() == [0, 1, 1]
    monkeypatch.setattr(pulp.LpProblem, "solve", lambda p, cozucu: p.assignStatus(pulp.LpStatusNotSolved))
    with pytest.raises(RuntimeError):
        tam.tam_grupla(h, Ayar(ayirma_sn=0))


def test_ornekler(g):
    """Bir günde art arda düşen 6–10 online sipariş; aynı tohum aynı örnekler. Sığmayan sipariş örneğe girmez."""
    a, b, c = tam.ornekler(g, 40, 5), tam.ornekler(g, 40, 5), tam.ornekler(g, 40, 6)
    no = [np.sort(h.emir_no).tolist() for h in a]
    assert no == [np.sort(h.emir_no).tolist() for h in b] != [np.sort(h.emir_no).tolist() for h in c]
    assert {len(h) for h in a} == {6, 7, 8, 9, 10}
    uygun = np.flatnonzero(g.emir.online & (g.emir.emir_id != BUYUK))
    gunler = set()
    for h, n in zip(a, no):
        i = np.searchsorted(uygun, n)
        assert (uygun[i] == n).all() and (np.diff(i) == 1).all()
        gun = set(g.emir.is_gunu.iloc[n])
        assert len(gun) == 1
        gunler |= gun
        st = g.satir[g.satir.emir_no.isin(n)]
        assert len(h.x) == len(st) and h.hacim.sum() == pytest.approx(st.hacim_dm3.sum())
        assert g.emir.emir_id.iloc[h.emir_no].is_monotonic_increasing
    assert len(gunler) == len(g.gunler)


def test_uzaklik(g):
    """Uzaklık %'si üç çözümün aynı sınırdaki süresindendir; K5 K3'ten uzak değildir."""
    havuzlar = tam.ornekler(g, 12, 5)
    u = tam.uzaklik(havuzlar, K5)
    d = u.ornek
    assert len(d) == 12 and d.optimal.all() and d.siparis.tolist() == [len(h) for h in havuzlar]
    for h, r in zip(havuzlar, d.itertuples()):
        k3 = yakinlik.grupla(h, K5, 4)
        k5 = yerel.iyilestir(h, k3, K5, 4)
        assert r.K3 == pytest.approx(100 * (_sure(h, k3, 10) / r.tam_sn - 1), abs=1e-6)
        assert r.K5 == pytest.approx(100 * (_sure(h, k5, 10) / r.tam_sn - 1), abs=1e-6)
        assert -1e-6 <= r.K5 <= r.K3 + 1e-6
    for ad in ("K3", "K5"):
        assert u.ortalama[ad] == pytest.approx(d[ad].mean()) and u.en_kotu[ad] == d[ad].max()
    assert u.en_kotu["K3"] > 0
    with pytest.raises(ValueError):  # K5'in tur sayısı 0 olsaydı K3'ü kendisiyle karşılaştırırdı
        tam.uzaklik(havuzlar, dataclasses.replace(K5, yerel_tur=0))

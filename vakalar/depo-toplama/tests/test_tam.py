"""Tam çözüm: küçük havuzda bütün uygun gruplar arasından süresi en kısa bölüşüm, ve sezgisellerin ona uzaklığı."""

import dataclasses
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pytest
from oyuncak import BUYUK, PENCERE
from test_k3 import ARABA, _havuz, _rastgele, _sure

from toplama_opt import girdi, tam, yakinlik, yerel
from toplama_opt.ayar import Ayar
from toplama_opt.sabitler import YEREL_TUR

K5 = Ayar(yerel_tur=YEREL_TUR)
# CBC'nin yerine geçen komutlar: tam modelin verdiği seçenekler sonlarına eklenir
ASILAN = (sys._base_executable, "-c", "import time; time.sleep(600)")
SONUCU_DEGISEN = ("import subprocess, sys; subprocess.run(sys.argv[2:], stdout=subprocess.DEVNULL, check=True); "
                  "yol = sys.argv[-1]; s = open(yol).read(); assert s.startswith('Optimal'); "
                  "open(yol, 'w').write(s.replace('Optimal', sys.argv[1], 1))")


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
    komut = tam.CBC_KOMUTU
    for ilk_satir, bulundu in (("Stopped on time", True), ("Stopped on time (no integer solution - continuous used)", False)):
        monkeypatch.setattr(tam, "CBC_KOMUTU", (sys._base_executable, "-c", SONUCU_DEGISEN, ilk_satir, *komut))
        if bulundu:
            s = tam.tam_grupla(h, Ayar(ayirma_sn=0))
            assert not s.optimal and s.grup.tolist() == [0, 1, 1]
        else:
            with pytest.raises(RuntimeError, match="çözüm bulamadı"):
                tam.tam_grupla(h, Ayar(ayirma_sn=0))
    monkeypatch.setattr(tam, "CBC_KOMUTU", (sys._base_executable, "-c", "raise SystemExit(3)"))
    with pytest.raises(RuntimeError, match="çıkış kodu 3"):
        tam.tam_grupla(h, Ayar(ayirma_sn=0))


def _kilitleyen_havuz():
    """CBC'nin çok iş parçacıklı kipinde (`-threads 1`) hiç bitmeyen havuz (rastgele 317 havuzda ilk)."""
    return _rastgele(np.random.default_rng(316), 10)


def test_cbc_kilitlenmez():
    """O havuz seri kipte hemen çözülür; bir havuz işçisinde de."""
    h = _kilitleyen_havuz()
    s = tam.tam_grupla(h, Ayar(), sure_sn=20)
    assert s.optimal and s.sure_sn == pytest.approx(820.8)
    with ProcessPoolExecutor(1) as havuz:
        b = havuz.submit(tam.tam_grupla, h, Ayar(), 4, 20).result(timeout=90)
    assert b.optimal and b.grup.tolist() == s.grup.tolist()


def _asilan_cbc():
    """Asılan CBC ile bir çözüm: (hata metni, geçen süre, başlatılan süreçlerin çıkış kodları). İşçide de koşar."""
    surecler, asil = [], subprocess.Popen

    class Popen(asil):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            surecler.append(self)

    eski = tam.CBC_KOMUTU, tam.KESME_PAYI_SN
    subprocess.Popen, tam.CBC_KOMUTU, tam.KESME_PAYI_SN = Popen, ASILAN, 1
    t = time.monotonic()
    try:
        tam.tam_grupla(_havuz([[(3, 10)]] * 3), Ayar(), sure_sn=1)
    except TimeoutError as h:
        return str(h), time.monotonic() - t, [p.returncode for p in surecler]
    finally:
        subprocess.Popen, (tam.CBC_KOMUTU, tam.KESME_PAYI_SN) = asil, eski


def _gecici_dizin(yol):
    tempfile.tempdir = yol


def test_asilan_cbc_kapatilir(tmp_path, monkeypatch):
    """Süre sınırına uymayan CBC süreci kapatılır, hata olarak bildirilir, geçici dosya kalmaz; işçide de."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    with ProcessPoolExecutor(1, initializer=_gecici_dizin, initargs=(str(tmp_path),)) as havuz:
        sonuclar = [_asilan_cbc(), havuz.submit(_asilan_cbc).result(timeout=90)]
    for hata, sure, kodlar in sonuclar:
        assert "CBC" in hata and 2 <= sure < 30
        assert len(kodlar) == 1 and kodlar[0] not in (None, 0)
    assert list(tmp_path.iterdir()) == []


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

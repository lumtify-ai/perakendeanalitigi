"""Bölgeler: dolu koridorların eşit bölünmesi, koridordan çok bölge, yoğunluğa göre sınırlar."""

import numpy as np
import pandas as pd
import pytest

from iade_opt import bolge
from iade_opt import sabitler as s
from perakende_veri.lojistik.sabitler import DEPO_KORIDOR_BOYU_M as BOY


def _tablo(koridorlar, yler=(0.7, 35.7)):
    """Her koridorun önünde ve arkasında birer göz."""
    return pd.DataFrame([(k, y) for k in koridorlar for y in yler], columns=["koridor", "y"])


def _bolgeler(d, dolu, K):
    b = bolge.koridor(d, np.asarray(dolu), K)
    return {(k, "on" if y < BOY / 2 else "arka"): int(z) for k, y, z in zip(d.koridor, d.y, b)}


def test_12_koridor_12_bolge(g):
    d = g.iade[g.iade.tarih == g.iade.tarih[0]]
    dolu = g.dolu_koridor(d.tarih.iloc[0])
    np.testing.assert_array_equal(bolge.koridor(d, dolu, 12), d.koridor.to_numpy() - 1)


@pytest.mark.parametrize("K", [1, 2, 4, 5, 8])
def test_koridorlar_esit_ve_bitisik(K):
    dolu = np.arange(1, 13)
    b = bolge.koridor(_tablo(dolu, (0.7,)), dolu, K)
    assert (np.diff(b) >= 0).all() and set(b) == set(range(K))
    boy = np.bincount(b)
    assert boy.max() - boy.min() <= 1


def test_16_bolge_ortadan():
    """24 yarım koridor (1 ön, 1 arka, 2 ön, 2 arka, 3 ön …) 16 bitişik gruba bölünür."""
    b = _bolgeler(_tablo(range(1, 13)), range(1, 13), 16)
    assert [b[k] for k in ((1, "on"), (1, "arka"), (2, "on"), (2, "arka"), (3, "on"), (3, "arka"))] == [0, 0, 1, 2, 2, 3]
    assert set(b.values()) == set(range(16))
    assert max(np.bincount(list(b.values()))) == 2


def test_24_bolge_yarim_koridor():
    b = _bolgeler(_tablo(range(1, 13)), range(1, 13), 24)
    assert sorted(b.values()) == list(range(24))


@pytest.mark.parametrize("dolu, K, beklenen", [([7], 1, 1), ([7], 8, 2), ([2, 5, 9], 4, 4), ([2, 5, 9], 16, 6)])
def test_az_koridor(dolu, K, beklenen):
    """Dolu koridor K'dan az: en çok koridor başına iki bölge açılır, numaralar aralıksızdır."""
    b = bolge.koridor(_tablo(dolu), np.array(dolu), K)
    assert set(b) == set(range(beklenen))


def test_bos_koridor_sayilmaz():
    """Bölmeye yalnız dolu koridorlar girer; iadesi olmayan dolu koridor da sayılır."""
    dolu = np.array([1, 2, 9, 10])
    np.testing.assert_array_equal(bolge.koridor(_tablo([2, 9], (0.7,)), dolu, 2), [0, 1])
    np.testing.assert_array_equal(bolge.koridor(_tablo([1, 2, 10], (0.7,)), dolu, 4), [0, 1, 3])
    with pytest.raises(ValueError, match="dolu"):
        bolge.koridor(_tablo([3]), dolu, 2)


# --- Yoğunluk ----------------------------------------------------------------------------


def DOLU(gun):
    """1–12 her gün dolu."""
    return np.arange(1, 13)


def _iadeler(satirlar):
    """(gün, koridor, y, adet) satırları; hacim adet başına 1 dm³."""
    d = pd.DataFrame(satirlar, columns=["gun", "koridor", "y", "adet"])
    return d.assign(tarih=pd.Timestamp("2023-03-01") + pd.to_timedelta(d.gun, unit="D"), hacim=1.0).drop(columns="gun")


def test_yogunluk_hacmi_boler():
    """Geçmişte 1. koridor tek başına hacmin yarısı: iki bölgede öbür üçü birlikte ikinci bölgedir."""
    d = _iadeler([(0, 1, 0.7, 30), (0, 2, 0.7, 10), (0, 3, 0.7, 10), (0, 4, 0.7, 10),
                  *((1, k, 0.7, 1) for k in (1, 2, 3, 4))])
    assert bolge.yogunluk(d, DOLU, 2)[4:].tolist() == [0, 1, 1, 1]
    # hacim = adet × adet hacmi: 4. koridorun ürünü büyük olunca sınır kayar
    assert bolge.yogunluk(d.assign(hacim=[1, 1, 1, 9, 1, 1, 1, 1]), DOLU, 2)[4:].tolist() == [0, 0, 0, 1]


def test_yogunluk_yuruyus_sirasi():
    """Çift koridor arkadan öne yürünür: 1 ön, 1 arka, 2 arka, 2 ön."""
    noktalar = [(1, 0.7), (1, 35.7), (2, 35.7), (2, 0.7)]
    d = _iadeler([(gun, k, y, 1) for gun in (0, 1) for k, y in noktalar])
    assert bolge.yogunluk(d, DOLU, 4)[4:].tolist() == [0, 1, 2, 3]
    assert bolge.yogunluk(d, DOLU, 2)[4:].tolist() == [0, 0, 1, 1]


def test_yogunluk_yonu_dolu_koridorun_sirasindan():
    """Yön koridorun numarasıyla değil dolu koridorlar arasındaki sırasıyla döner: 2, 5, 9 doluysa 2 önden arkaya, 5
    arkadan öne, 9 önden arkaya. Dolu koridor günden güne değişebilir."""
    noktalar = [(2, 0.7), (2, 35.7), (5, 35.7), (5, 0.7), (9, 0.7), (9, 35.7)]
    d = _iadeler([(gun, k, y, 1) for gun in (0, 1, 2) for k, y in noktalar])
    ucuncu = pd.Timestamp("2023-03-03")
    b = bolge.yogunluk(d, lambda gun: np.array([1, 2, 5, 9] if gun == ucuncu else [2, 5, 9]), 6)
    assert b[6:12].tolist() == [0, 1, 2, 3, 4, 5]
    assert b[12:].tolist() == [1, 0, 3, 2, 5, 4]


def test_yogunluk_yalniz_gecmis(g):
    """Bir günün ve sonrasının iadeleri değişince o günün, değişmeyen satırlarının bölgesi aynı kalır; 28 günden eskisi
    okunmaz; geçmişi olmayan gün tek bölgedir."""
    d = g.iade
    gun = d.tarih.iloc[len(d) // 2]
    b = bolge.yogunluk(d, DOLU, 8)
    sonra = (d.tarih >= gun).to_numpy()
    tek = sonra & (np.arange(len(d)) % 2 == 1)
    degisik = d.assign(adet=np.where(tek, 500, d.adet), koridor=np.where(tek, 12, d.koridor))
    c = bolge.yogunluk(degisik, DOLU, 8)
    bak = ~sonra | ((d.tarih == gun).to_numpy() & ~tek)
    np.testing.assert_array_equal(b[bak], c[bak])
    assert (b[(d.tarih == d.tarih.iloc[0]).to_numpy()] == 0).all() and b.max() > 0
    # pencerenin ucu: 28 gün önce okunur, 29 gün önce okunmaz
    for once, beklenen in ((s.YOGUNLUK_GUN, 1), (s.YOGUNLUK_GUN + 1, 0)):
        e = _iadeler([(0, 1, 0.7, 10), (0, 2, 0.7, 10), (once, 2, 0.7, 1)])
        assert bolge.yogunluk(e, DOLU, 2)[2] == beklenen

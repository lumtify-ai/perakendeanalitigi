"""En kısa tur: metre motorun metriğiyle (`lojistik.depo`) kaba kuvvete, sıra metreye eşit."""

from itertools import permutations

import numpy as np
import pytest

from perakende_veri.lojistik.depo import depo_lokasyon_uret, tur_yurume_m, yurume_m
from toplama_opt import yurume

LOK = depo_lokasyon_uret()
TOP = LOK[LOK.bolge == "toplama"].reset_index(drop=True)
SEVK = "P-SEVK"


def _turlar(r, boylar, koridor=16):
    """Tur başına rastgele gözler. `koridor`: turun en çok kaç koridora yayıldığı (aynı koridorda çok
    satır, aynı rafta iki satır ve arka ara koridoru kullandıran turlar çıksın)."""
    tur, goz = [], []
    for t, n in enumerate(boylar):
        k = r.choice(np.arange(1, 17), min(koridor, 16), replace=False)
        aday = np.flatnonzero(TOP.koridor.isin(k))
        tur += [t] * n
        goz += r.choice(aday, n, replace=n > 2 and r.random() < 0.3).tolist()
    return np.array(tur), np.array(goz)


def _matris(goz):
    """(1 + n)² uzaklık; 0 P-SEVK. Hepsi motorun metriğiyle."""
    ad = np.array([SEVK, *TOP.lokasyon_id.to_numpy(object)[goz]], dtype=object)
    n = len(ad)
    return yurume_m(np.repeat(ad, n), np.tile(ad, n), LOK).reshape(n, n)


def _kaba_kuvvet(goz):
    d = _matris(goz)
    p = np.array(list(permutations(range(1, len(goz) + 1))))
    return (d[0, p[:, 0]] + d[p[:, :-1], p[:, 1:]].sum(axis=1) + d[p[:, -1], 0]).min()


def _xy(goz):
    return TOP.x.to_numpy()[goz], TOP.y.to_numpy()[goz]


def _sirayla_yuru(tur, goz, sira, n_tur):
    """Turların verilen sırayla yürüyüşü; sıra her turda 1..n'in permütasyonu olmalı."""
    m = []
    for t in range(n_tur):
        i = np.flatnonzero(tur == t)
        assert sorted(sira[i]) == list(range(1, len(i) + 1))
        m.append(tur_yurume_m(TOP.lokasyon_id[goz[i[np.argsort(sira[i])]]].tolist(), LOK))
    return np.array(m)


def test_en_kisa_kaba_kuvvet():
    """300 rastgele tur, 1–7 satır: bütün permütasyonların en kısası; satırlar karışık verilir."""
    r = np.random.default_rng(3)
    boy = np.append(r.integers(1, 8, 290), [7] * 10)
    parca = [_turlar(r, b, k) for b, k in zip(np.split(boy, 3), (16, 2, 3))]
    tur = np.concatenate([t + 100 * i for i, (t, _) in enumerate(parca)])
    goz = np.concatenate([g for _, g in parca])
    o = r.permutation(len(tur))
    tur, goz = tur[o], goz[o]
    beklenen = [_kaba_kuvvet(goz[tur == t]) for t in range(300)]
    m, sira = yurume.en_kisa(tur, *_xy(goz), 300)
    np.testing.assert_allclose(m, beklenen, rtol=0, atol=1e-9)
    np.testing.assert_allclose(_sirayla_yuru(tur, goz, sira, 300), beklenen, rtol=0, atol=1e-9)
    np.testing.assert_array_equal(yurume.en_kisa_m(tur, *_xy(goz), 300), m)


@pytest.mark.parametrize("koridor", [2, 3, 4, 6, 16])
def test_en_kisa_on_bir_satir(koridor):
    """11 satırlı turlar Held–Karp ile: az koridorda çok satır, tam geçiş ve en büyük boşluk seçilir."""
    r = np.random.default_rng(koridor)
    n, T = 11, 60
    tur, goz = _turlar(r, [n] * T, koridor)
    d = np.stack([_matris(goz[tur == t]) for t in range(T)])
    f = np.full((1 << n, n, T), np.inf)
    for i in range(n):
        f[1 << i, i] = d[:, 0, i + 1]
    for s in range(1, 1 << n):
        for i in range(n):
            if s >> i & 1 and s != 1 << i:
                f[s, i] = (f[s ^ (1 << i)] + d[:, 1:, i + 1].T).min(axis=0)
    beklenen = (f[-1] + d[:, 1:, 0].T).min(axis=0)
    np.testing.assert_allclose(yurume.en_kisa(tur, *_xy(goz), T)[0], beklenen, rtol=0, atol=1e-9)


def test_en_kisa_sira_metreyi_verir():
    """1–90 satırlı turlarda dönen sırayla yürümek dönen metreyi verir."""
    r = np.random.default_rng(5)
    for koridor in (1, 3, 8, 16):
        tur, goz = _turlar(r, r.integers(1, 91, 60), koridor)
        m, sira = yurume.en_kisa(tur, *_xy(goz), 60)
        np.testing.assert_allclose(_sirayla_yuru(tur, goz, sira, 60), m, rtol=0, atol=1e-9)
        np.testing.assert_array_equal(yurume.en_kisa_m(tur, *_xy(goz), 60), m)


def test_ayni_raf_yurutmez():
    """Aynı raftaki (eşit x, y) satır metreyi değiştirmez; sıradaki yerleri arka arkaya ve girdi sırasındadır."""
    x, y = _xy(np.flatnonzero((TOP.koridor == 3) & (TOP.raf == 9))[:1])
    x2, y2 = _xy(np.flatnonzero((TOP.koridor == 12) & (TOP.raf == 20))[:1])
    m, sira = yurume.en_kisa(np.zeros(4, int), np.r_[x, x2, x, x], np.r_[y, y2, y, y], 1)
    assert m[0] == yurume.en_kisa_m(np.zeros(2, int), np.r_[x, x2], np.r_[y, y2], 1)[0]
    a = sira[[0, 2, 3]]
    assert (np.diff(a) == 1).all()


def test_parca_ve_bos_tur(monkeypatch):
    """Satırı olmayan tur 0 m'dir; topluca işlemenin parça boyu sonucu değiştirmez."""
    r = np.random.default_rng(8)
    tur, goz = _turlar(r, r.integers(1, 9, 50))
    tur = 2 * tur + 1
    butun = yurume.en_kisa(tur, *_xy(goz), 103)
    assert (butun[0][::2] == 0).all() and butun[0][101] == 0 and (butun[0][1:100:2] > 0).all()
    monkeypatch.setattr(yurume, "PARCA_TUR", 7)
    parca = yurume.en_kisa(tur, *_xy(goz), 103)
    np.testing.assert_array_equal(parca[0], butun[0])
    np.testing.assert_array_equal(parca[1], butun[1])
    np.testing.assert_array_equal(yurume.en_kisa_m(tur, *_xy(goz), 103), butun[0])
    bos = np.array([], int), np.array([]), np.array([])
    assert yurume.en_kisa_m(*bos, 3).tolist() == [0, 0, 0]
    assert yurume.en_kisa(*bos, 0)[1].tolist() == []


def test_en_kisa_hatalari():
    x, y = _xy(np.array([5]))
    rezerv = LOK[LOK.bolge == "rezerv"].iloc[0]
    for xx, yy in ((rezerv.x, rezerv.y), (x[0] + 1, y[0]), (x[0], y[0] + 0.3), (x[0], -7.0), (np.nan, y[0])):
        with pytest.raises(ValueError, match="toplama gözü"):
            yurume.en_kisa_m(np.array([0]), np.array([xx]), np.array([yy]), 1)
    for t in (-1, 1):
        with pytest.raises(ValueError, match="tur"):
            yurume.en_kisa(np.array([t]), x, y, 1)

"""Atama küçük örnekte kaba kuvvetle aynı; kapasite; hız tablosu elle."""

import itertools

import numpy as np
import pandas as pd
import pytest
from tedarikci_performans import secim as S


def test_atama_kaba_kuvvet():
    r = np.random.default_rng(3)
    for _ in range(5):
        n, s = 7, 3
        c, talep = r.uniform(0.8, 1.2, (n, s)), r.integers(100, 500, n).astype(float)
        deger, kap, lum = talep * r.uniform(1, 3, n), np.array([900.0, 900.0, 900.0]), r.integers(0, s, n)
        kap_e = np.maximum(kap, np.bincount(lum, weights=talep, minlength=s))
        en_iyi = min((sum(deger[i] * c[i, a] for i, a in enumerate(x)) for x in itertools.product(range(s), repeat=n)
                      if (np.bincount(x, weights=talep, minlength=s) <= kap_e).all()))
        a = S.ata(c, deger, talep, np.array(["Z"] * n), kap, lum)
        assert (np.bincount(a, weights=talep, minlength=s) <= kap_e + 1e-6).all()
        assert deger @ c[np.arange(n), a] == pytest.approx(en_iyi, rel=1e-3)


def test_aday_disi_secilmez_ve_sezonlar_ayri():
    c = np.array([[1.0, np.inf, np.nan], [2.0, 1.0, np.inf]] * 2)
    a = S.ata(c, np.ones(4), np.full(4, 10.0), np.array(["A", "A", "B", "B"]), np.full(3, 10.0), np.array([0, 0, 0, 0]))
    assert a.tolist() == [0, 1, 0, 1]


def test_hizin_degeri_elle():
    r = pd.DataFrame({"mense": ["Yerli", "Yerli", "Uzak Doğu"], "dalga": [1, 1, 1], "ilk": [100, 100, 200], "alis": [10.0, 10.0, 5.0],
                      "rpt": [50, 0, 100], "ek_adet": [40, 0, 20], "ek_fiyat": [20.0, 0.0, 10.0]})
    h = S.hizin_degeri(r)
    assert h.loc["Yerli", 1] == pytest.approx((800 - 500) / 2000)
    assert h.loc["Uzak Doğu", 1] == pytest.approx((200 - 500) / 1000)

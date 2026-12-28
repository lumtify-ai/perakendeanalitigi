"""Kampanya etkisi, büyüme, mağaza takvimi: bilinen değerleri geri bulur."""

import numpy as np
import pandas as pd

from talep_tahmini import aylik, veri
from talep_tahmini import sabitler as sb


def magaza(n=3):
    m = pd.DataFrame({"magaza": [f"M{i}" for i in range(n)] + ["ONL"], "bolge": ["Ege"] * n + ["Online"], "acilis": pd.Timestamp("2018-01-01")})
    for c in ("kapanis", "tadilat_bas", "tadilat_son"):
        m[c] = pd.NaT
    return m


def test_kampanya_etkisi_bilinen_esnekligi_bulur():
    N = len(aylik.GUNLER)
    r = np.zeros((N, 4, 1, 2))
    for i in range(30, N - 60, 60):
        r[i:i + 7] = 0.2 + 0.1 * (i // 60 % 3)
    bf = np.zeros(N, bool)
    bf[328] = True
    x = 100.0 * (1 - r) ** -1.8
    x[bf] = 250.0
    e, k = aylik.kampanya_etkisi(x, r, bf)
    assert abs(e - 1.8) < 1e-6 and abs(k - 2.5) < 1e-6


def test_buyume_olculur_ya_da_hedef_kullanilir():
    m, N = magaza(), len(aylik.GUNLER)
    x = np.full((N, 4, 1, 2), 100.0)
    x[aylik.GUNLER.year == 2024] = 108.0
    c = np.ones_like(x)
    x[aylik.GUNLER >= "2024-07-08"] = np.nan
    b, olculdu = aylik.buyume(aylik.buyume_ayrinti(x, c, m, "2024-07-08"))
    assert olculdu and abs(b - 1.08) < 0.002
    assert aylik.buyume(aylik.buyume_ayrinti(x, c, m, "2024-01-15")) == (sb.HEDEF_BUYUME, False)


def test_kapanan_magaza_buyumeye_girmez():
    m = magaza()
    m.loc[0, "kapanis"] = pd.Timestamp("2024-04-01")
    assert aylik.ayni_magaza(m, "2024-07-08").tolist() == [False, True, True, True]


def test_acik_mi():
    m = magaza(2)
    m.loc[0, "kapanis"] = pd.Timestamp("2024-04-01")
    m.loc[1, ["tadilat_bas", "tadilat_son"]] = [pd.Timestamp("2024-02-01"), pd.Timestamp("2024-03-01")]
    g = pd.DatetimeIndex(["2024-01-15", "2024-02-15", "2024-03-01", "2024-04-01"])
    assert veri.acik_mi(m, g)[:, :2].tolist() == [[True, True], [True, False], [True, True], [False, True]]

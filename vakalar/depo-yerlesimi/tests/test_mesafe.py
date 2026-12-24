"""Göz mesafesi: vakanın kendi hesabı motorun yürüyüş metriğiyle aynıdır (motor yalnız burada içe aktarılır)."""

import numpy as np
import pandas as pd

from perakende_veri.lojistik.depo import tur_yurume_m, yurume_m
from yerlesim_opt import mesafe


def test_goz_arasi_motorla_ayni(oyuncak):
    """500 rastgele çift, rezerv gözleri dahil; yarısı aynı koridordan. Motorun iki duraklı turu üç bacağın toplamıdır."""
    lok = oyuncak.tablolar["depo_lokasyon"]
    r = np.random.default_rng(3)
    a = r.integers(0, len(lok), 500)
    b = r.integers(0, len(lok), 500)
    ayni = lok.groupby(["bolge", "koridor"]).indices
    b[:250] = [r.choice(ayni[k]) for k in lok[["bolge", "koridor"]].iloc[a[:250]].itertuples(index=False, name=None)]
    ida, idb, x, y = (*(lok.lokasyon_id.to_numpy(object)[i] for i in (a, b)), lok.x.to_numpy(), lok.y.to_numpy())
    d = mesafe.goz_arasi_m(x[a], y[a], x[b], y[b])
    np.testing.assert_allclose(d, yurume_m(ida, idb, lok), atol=1e-9)
    gd = mesafe.gidis_donus_m(lok)
    np.testing.assert_allclose(d[::10] + (gd[a] + gd[b])[::10] / 2,
                               [tur_yurume_m([p, q], lok) for p, q in zip(ida[::10], idb[::10])], atol=1e-9)


def test_goz_arasi_elle():
    """Aynı koridor |Δy|; başka koridor kısa olan geçitten; tek nokta diziye yayınlanır."""
    np.testing.assert_allclose(mesafe.goz_arasi_m(1.5, 10.0, np.array([1.5, 4.5, 4.5]), np.array([30.0, 5.0, 30.0])),
                               [20.0, 3 + 15, 3 + 72.8 - 40])


def test_gidis_donus_motorla_ayni(oyuncak):
    """Her göz için tek duraklı tur, `lokasyon`'un satır sırasında (indeksinden bağımsız)."""
    lok = oyuncak.tablolar["depo_lokasyon"].sample(frac=1, random_state=1)
    sevk = np.full(len(lok), "P-SEVK", dtype=object)
    gd = mesafe.gidis_donus_m(lok)
    assert isinstance(gd, np.ndarray)
    np.testing.assert_allclose(gd, 2 * yurume_m(sevk, lok.lokasyon_id.to_numpy(object), lok), atol=1e-9)
    assert gd[0] == mesafe.gidis_donus_m(pd.DataFrame(lok.iloc[:1]))[0]

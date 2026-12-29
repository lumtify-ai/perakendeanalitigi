"""Geri kurma: bilinen talep, boş raf, dolu raf."""

import numpy as np
import pandas as pd

from talep_tahmini.talep import geri_kur


def ornek(raf, tohum=0, O=40, M=12, H=20):
    """Çarpımsal gerçek: hız(ürün, hafta) × mağaza × beden; satış = Poisson(gerçek × raftaki gün / 7)."""
    r = np.random.default_rng(tohum)
    mg, bd = r.uniform(0.5, 2, M), np.array([0.2, 0.35, 0.3, 0.15])
    s = []
    for o in range(O):
        duzey, egri = r.uniform(20, 60), np.exp(-np.arange(H) / 12)
        for h in range(H):
            for m in range(M):
                for b in range(4):
                    gun = raf(r, o, h, m, b)
                    ger = duzey * egri[h] * mg[m] * bd[b]
                    s.append((f"O{o}", f"M{m}", f"B{b}", h, gun, r.poisson(ger * gun / 7), ger))
    d = pd.DataFrame(s, columns=["option_id", "magaza", "beden", "yas", "gun", "satis", "ger"])
    return d.assign(sezon="S", alt="A", ust="U", iade=0.0, lansman=pd.Timestamp("2024-01-01"), indirim=pd.Timestamp("2024-01-01") + pd.Timedelta(days=7 * H))


def test_dolu_rafta_talep_satistir():
    d = ornek(lambda *_: 7)
    r = geri_kur(d)
    assert np.allclose(r["talep"], r["satis"], rtol=1e-6)


def test_bosalan_rafta_bilinen_talebi_bulur():
    # Ürünlerin yarısında bedenler dönemin ortasından sonra rastgele biter
    d = ornek(lambda r, o, h, m, b: 7 if o % 2 or h < 6 else int(r.random() < 0.5) * 7)
    r, g = geri_kur(d).set_index("option_id"), d.groupby("option_id")["ger"].sum()
    assert r["satis"].sum() < 0.9 * g.sum()
    assert abs(r["talep"].sum() / g.sum() - 1) < 0.02
    assert (r["talep"] / g - 1).abs().max() < 0.10


def test_butun_zincirde_biten_haftada_ortak_egri_kullanilir():
    d = ornek(lambda r, o, h, m, b: 0 if o == 0 and h >= 10 else 7)
    r, g = geri_kur(d).set_index("option_id"), d.groupby("option_id")["ger"].sum()
    assert r.loc["O0", "satis"] < 0.8 * g["O0"]
    assert abs(r.loc["O0", "talep"] / g["O0"] - 1) < 0.05


def test_kapali_magazaya_talep_yazilmaz():
    d = ornek(lambda r, o, h, m, b: 0 if m == 0 and h >= 10 else 7)
    acik = lambda mg, h: ~((mg == "M0") & (h >= np.datetime64("2024-03-11")))
    r = geri_kur(d, acik)
    assert np.allclose(r["talep"], r["satis"], rtol=1e-6)
    assert geri_kur(d)["talep"].sum() > r["talep"].sum()

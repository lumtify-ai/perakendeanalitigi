import numpy as np
import pandas as pd
import pytest

from musteri_terk import listeler as L, yontemler
from musteri_terk.hakem import gelmeme
from musteri_terk.nedenler import sabit_fark

D = pd.DataFrame({"no": [1, 2, 3, 4], "sessizlik": [200, 300, 10, 190], "net": [100., 50., 1000., 100.], "gelmedi": [1, 0, 0, 1],
                  "sonra_net": [0., 40., 900., 0.], "ziyaret": [2, 1, 9, 3], "ilk_son": [60, 0, 160, 4],
                  "agac": [.9, .8, .1, .5]})


def test_secim_kurallari():
    assert list(L.sec(D, "kural_uzun", 2)) == [1, 0]
    assert list(L.sec(D, "kural_harcama", 5)) == [0, 3, 1]         # eşitlikte küçük numara; 10 günlük giremez
    assert list(L.sec(D, "sessizlik_x", 2)) == [0, 3]
    assert list(L.sec(D, "agac_x", 1)) == [2]
    assert set(L.sec(D, "bilen_x", 2)) == {0, 3}


def test_olcu():
    o = L.olc(D, np.array([0, 1, 3]))
    assert (o["gelmeyen"], o["gelmeyen_net"], o["donen"], o["donen_sonra"], o["donen_ort"]) == (2, 200, 1, 40, 40)


def test_basabas_elle():
    # 60 gelmeyen, 40 dönen; dönen 1000 TL net, yarısı katkı; kupon 100: 40·100 / (60·400)
    assert L.basabas(60, 40, 1000, .5, 100) == pytest.approx(4000 / 24000)
    assert L.basabas(60, 40, 100, .5, 100) == float("inf")


def test_kontrol_grubu_sifir_etkide_sifir_civari():
    k = L.kontrol(np.r_[np.ones(6000), np.zeros(4000)], 1000, 500, 1)
    assert k["pay"] == .4 and k["alt"] < 0 < k["ust"] and k["ust"] < .04


def test_ritim_elle():
    r = yontemler.ritim(D, 38)
    assert r == pytest.approx([200 / 60, 300 / 38, 10 / 20, 190 / 7])


def test_gizli_gelmeme():
    assert gelmeme(np.array([0.]), np.array([12.]), np.array([1.]), np.array([0.]), 365)[0] == pytest.approx(np.exp(-12))
    assert gelmeme(np.array([1.]), np.array([12.]), np.array([1.]), np.array([0.]), 365)[0] == pytest.approx(1)


def test_sabit_fark_simpson():
    """Ham bakışta kol iyi, grup içinde kötü."""
    d = pd.DataFrame({"z": [1] * 110 + [2] * 110, "k": [True] * 10 + [False] * 100 + [True] * 100 + [False] * 10,
                      "s": [1] * 9 + [0] + [1] * 80 + [0] * 20 + [1] * 30 + [0] * 70 + [1] * 2 + [0] * 8})
    ham = d[d.k].s.mean() - d[~d.k].s.mean()
    assert ham < 0 and sabit_fark(d, ["z"], "k", "s") == pytest.approx(.1)

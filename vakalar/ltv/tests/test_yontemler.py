"""Haftalık seçim, tablo, eşitlik, sızıntı."""

import subprocess
import sys

import numpy as np
import pandas as pd

from ltv import yontemler
from ltv.veri import DAVRANIS, SEPET


def test_yontemler_hakemi_gormez():
    kod = "import sys, ltv.veri, ltv.pareto, ltv.yontemler; print([m for m in sys.modules if 'hakem' in m or m.startswith('perakende_veri')])"
    assert subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True, check=True).stdout.strip() == "[]"
    assert not {o for o in (*SEPET, *DAVRANIS) if "kalan" in o or o in ("gelmedi", "mno", "t0")}


def test_hafta_ici_secim():
    hafta = pd.Series(["a"] * 5 + ["b"] * 11)
    puan = np.r_[[5, 9, 1, 2, 3], np.arange(11)]
    s = yontemler.sec(puan, hafta)
    assert np.flatnonzero(s).tolist() == [1, 14, 15]
    puan[5:] = -puan[5:]                                    # gelecek hafta değişse de bu haftanın seçimi aynı
    assert yontemler.sec(puan, hafta)[:5].tolist() == s[:5].tolist()


def test_tablo_ogrenme_ortalamasi():
    o = pd.DataFrame({"segment": ["giris", "giris", "premium"], "indirimli": [True, True, False], "kalan": [10.0, 30.0, 100.0]})
    d = pd.DataFrame({"segment": ["premium", "giris", "orta"], "indirimli": [False, True, False]})
    assert yontemler.hucre_degeri(o, d).tolist() == [100.0, 20.0, 140 / 3]


def test_esitlikte_tutar_belirler():
    o = pd.DataFrame({"segment": ["premium", "giris"], "indirimli": [False, False], "kalan": [100.0, 10.0]})
    d = pd.DataFrame({"segment": ["giris", "premium", "premium", "giris"], "indirimli": [False] * 4, "tutar": [900.0, 200.0, 300.0, 100.0], "katki": [1.0] * 4,
                      "parca": [1] * 4, "pahali": [50.0, 50.0, 40.0, 60.0]})
    p = yontemler.puanlar(o, d, agacli=False)
    sira = {k: np.argsort(-p[k]).tolist() for k in ("pahali", "premium", "tablo")}
    assert sira == {"pahali": [3, 0, 1, 2], "premium": [2, 1, 0, 3], "tablo": [2, 1, 0, 3]}

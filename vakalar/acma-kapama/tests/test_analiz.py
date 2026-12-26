import numpy as np
from acma_kapama import analiz
from yardimci import gorunum


def test_acilis_ve_kapanis_ani(w, taban):
    g, m = gorunum(w, "M037")
    r = analiz.acilis_ani(taban, g, m)
    assert r["depodan_56"] <= r["ihtiyac_56"] and r["eksik"] == r["ihtiyac_56"] - r["depodan_56"]
    assert r["eksik_fazla_baska"] <= r["eksik_stoklu_baska"] <= r["eksik"]
    g, m = gorunum(w, "M006")
    r = analiz.kapanis_ani(g, m)
    assert r["stok_sez"] + r["stok_dev"] == g.magaza_stok[w.hucre_magaza == m].sum()


def test_wape_option_duzeyinde():
    assert analiz._wape(np.array([1.0, 3.0]), np.array([3.0, 1.0]), np.array([0, 0])) == 0
    assert analiz._wape(np.array([1.0, 3.0]), np.array([3.0, 1.0]), np.array([0, 1])) == 1

"""K1: Lumoda'nın turları, en kısa yürüyüş sırasıyla."""

import numpy as np
import pandas as pd
import pytest
from oyuncak import PENCERE

from perakende_veri.lojistik.olc import toplama_olc
from toplama_opt import girdi, kollar, olcu
from toplama_opt.ayar import Ayar
from toplama_opt.sabitler import AYIRMA_SN


@pytest.fixture(scope="module")
def planlar(oyuncak):
    g = girdi.kol_girdisi(oyuncak, *PENCERE)
    return {ad: kollar.KOLLAR[ad].planla(g, Ayar()) for ad in ("K0", "K1")}


def test_k1_ayni_turlar(planlar):
    """Turlar, üyeleri, kuyruk ve `zincir` Lumoda'nınkidir; yalnız `sira` değişir."""
    k0, k1 = (p.astype({c: object for c in ("emir_id", "urun_id", "lokasyon_id", "zincir")})
              for p in planlar.values())
    assert list(k1.columns) == list(k0.columns)
    a = ["tarih", "tur_no", "emir_id", "urun_id"]
    x, y = (p.sort_values(a, ignore_index=True) for p in (k0, k1))
    pd.testing.assert_frame_equal(x.drop(columns="sira"), y.drop(columns="sira"))
    assert (x.sira != y.sira).any()
    # plan (tarih, tur_no, sira) dizilişindedir ve sira tur içinde 1'den artar
    pd.testing.assert_frame_equal(k1, k1.sort_values(["tarih", "tur_no", "sira"], ignore_index=True))
    np.testing.assert_array_equal(k1.sira, k1.groupby(["tarih", "tur_no"]).cumcount() + 1)


def test_k1_yurume_artmaz(oyuncak, planlar):
    """Motorun ölçtüğü yürüyüş hiçbir turda artmaz, toplamda azalır."""
    pveri = olcu.pencere_verisi(oyuncak, *PENCERE, AYIRMA_SN)
    a, b = (toplama_olc(p, pveri, 0, gunler=pveri.gunler).tur.set_index(["tarih", "tur_no"]).yurume_m.sort_index()
            for p in planlar.values())
    assert a.index.equals(b.index)
    assert (b <= a + 1e-9).all() and b.sum() < a.sum() - 100

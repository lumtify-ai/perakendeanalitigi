"""Karne ve adil fiyat: elle örnekler ve bilinen etkiyi geri bulma."""

import numpy as np
import pandas as pd
import pytest
from tedarikci_performans import karne as K

TED = pd.DataFrame({"tedarikci_id": ["T1", "T2", "T3", "T4"], "uzmanlik": ["örgü", "dokuma", "örgü", "denim"],
                    "mense": ["Yerli", "Uzak Doğu", "Yerli", "Yakın"], "rpt_hafta": [5, 13, 5, 8]})


def test_karne_elle():
    t = pd.DataFrame({"tedarikci_id": ["T1", "T1", "T2"], "adet": [100, 300, 200], "hatali": [10, 0, 4], "numune": [34, 38, 36],
                      "sapma": [-1, 2, 9]})
    k = K.karne(t, TED)
    assert k.loc["T1", "hatali_orani"] == pytest.approx(10 / 400)         # sipariş adediyle, numuneyle değil
    assert k.loc["T1", "yanlis_oran"] == pytest.approx((10 / 34) / 2)
    assert (k.loc["T1", "gec_payi"], k.loc["T1", "lansmani_gecen"], k.loc["T2", "asim_gun"]) == (0.5, 0.0, 2.0)
    assert np.isnan(k.loc["T3", "teslim"])


def _modeller(n=600, tohum=1):
    r = np.random.default_rng(tohum)
    alt = r.choice(["Tişört", "Kazak", "Gömlek"], n)
    ted = r.choice(["T1", "T2", "T3"], n)
    taban = pd.Series(alt).map({"Tişört": 120, "Kazak": 340, "Gömlek": 260}).to_numpy()
    etki = pd.Series(ted).map({"T1": 1.1, "T2": 0.9, "T3": 1.0}).to_numpy()
    uz = np.where(((ted != "T2") & (alt != "Gömlek")) | ((ted == "T2") & (alt == "Gömlek")), 0.93, 1.0)
    return pd.DataFrame({"model": np.arange(n), "tedarikci_id": ted, "alt": alt, "kumas": r.choice(["pamuk", "yün"], n),
                         "segment": r.choice(["orta", "giris"], n), "alis": taban * etki * uz * np.exp(r.normal(0, 0.05, n)), "adet": 100})


def test_adil_fiyat_bilineni_bulur():
    f = K.AdilFiyat(_modeller(), TED)
    e = f.endeks / f.endeks[:3].mean()
    assert e[:3] == pytest.approx([1.1, 0.9, 1.0], abs=0.02)
    assert f.uzmanlik_indirimi == pytest.approx(0.93, abs=0.02)
    assert f.endeks[3] == pytest.approx(1.0)                              # hiç modeli yok: ortalama
    c = f.carpan(["Gömlek"])[0]
    assert c[1] / c[0] == pytest.approx(0.9 * 0.93 / 1.1, abs=0.02)


def test_az_model_ortalamaya_cekilir():
    m = _modeller()
    tek = m[m["tedarikci_id"] == "T1"].iloc[:1]
    tek = tek.assign(alis=tek["alis"] * 1.5)                              # tek model, tesadüfen çok pahalı
    f = K.AdilFiyat(pd.concat([m[m["tedarikci_id"] != "T1"], tek]), TED)
    assert 1.0 < f.endeks[0] < 1.6 and f.hata[0] > f.hata[1]


def test_ham_ortalama_urun_karmasini_olcer():
    m = _modeller()
    t2 = m["tedarikci_id"] == "T2"
    az = m[t2 & (m["alt"] != "Kazak")].iloc[:8]                           # en ucuz tedarikçi hemen hep pahalı ürünü yapıyor
    m = pd.concat([m[~t2 | (m["alt"] == "Kazak")], az])
    h, e = K.ham_fiyat(m, TED), K.AdilFiyat(m, TED).endeks
    assert h[1] == np.nanmax(h) and e[1] == e[:3].min()


def test_ortak_urunu_olmayan_karsilastirilamaz():
    m = _modeller()
    m = m[(m["tedarikci_id"] != "T2") | (m["alt"] == "Kazak")]            # uzmanlık indirimi T2'nin etkisinden ayrılamaz
    assert K.AdilFiyat(m, TED).endeks[1] == pytest.approx(1.0, abs=0.02)


def test_kopru():
    m = pd.DataFrame({"tedarikci_id": ["T1", "T2", "T2", "T3", "T4"], "alt": ["Kazak", "Kazak", "Şal", "Şal", "Jean"]})
    assert K.kopru(m) == [("T1", "T2", "T3"), ("T4",)]

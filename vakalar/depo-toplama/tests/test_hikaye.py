"""Sahne ve demo: seçim kuralları ve sayıların plandan bağımsız yeniden hesabı."""

import dataclasses
import json

import numpy as np
import pandas as pd
import pytest
from test_kosucu import K4, kur

from perakende_veri.lojistik import sabitler as ls
from toplama_opt import hikaye, kosucu, olcu, parca
from toplama_opt import sabitler as s
from toplama_opt.ayar import Ayar

PZT = pd.Timestamp("2023-03-06")
K5 = dataclasses.replace(K4, yerel_tur=3)


@pytest.fixture(scope="module")
def yakin_veri(oyuncak):
    """Pazartesi 10:05–10:45 arası, T05 koridorunda en çok 3 raf arayla dört tek satırlı sipariş; beşincisi aynı
    yerde ama 11:01'de düşer."""
    lok = oyuncak.tablolar["depo_lokasyon"]
    st, e = oyuncak.tablolar["toplama_satiri"], oyuncak.tablolar["toplama_emri"]
    dolu = set(st.lokasyon_id)
    bos = lok[(lok.bolge == "toplama") & (lok.koridor == 5) & (lok.seviye == 1) & ~lok.lokasyon_id.isin(dolu)].sort_values("raf")
    goz = bos[bos.raf.isin([10, 11, 13])].drop_duplicates("raf").lokasyon_id.tolist()
    assert len(goz) == 3
    yeni = [(f"O-Y{i}", "online", "ONL", PZT, dk, 960) for i, dk in enumerate((605, 612, 630, 645, 661))]
    ek = pd.DataFrame(yeni, columns=e.columns).astype(e.dtypes)
    urun = ["Y0", "Y1", "Y2"]
    ek_st = pd.DataFrame({"emir_id": [x[0] for x in yeni], "urun_id": ["Y0", "Y1", "Y2", "Y0", "Y1"], "adet": 1,
                          "lokasyon_id": [goz[0], goz[1], goz[2], goz[0], goz[1]]})
    fizik = oyuncak.tablolar["urun_fizik"]
    ek_f = pd.DataFrame({"urun_id": urun, "hacim_dm3": 1.0, "agirlik_kg": .3, "katlanabilir": True, "askili": False})
    return dataclasses.replace(oyuncak, tablolar={
        **oyuncak.tablolar, "toplama_emri": pd.concat([e, ek], ignore_index=True),
        "toplama_satiri": pd.concat([st, ek_st], ignore_index=True), "urun_fizik": pd.concat([fizik, ek_f], ignore_index=True)})


@pytest.fixture(scope="module")
def k(yakin_veri, tmp_path_factory):
    k = kur(yakin_veri, tmp_path_factory.mktemp("k"))
    ayarlar = {"K0": Ayar(), "K1": Ayar(), "K2": Ayar(n=5), "K3": Ayar(), "K4": K4, "K5": K5}
    k.ayarlar = lambda: ayarlar
    return k


def test_medyana_yakin_gun():
    """Medyana en yakın gün; eşit uzaklıkta erken olan."""
    g = pd.Series([10, 30, 20, 22, 99], index=pd.date_range("2023-03-06", periods=5))
    assert hikaye.medyana_yakin(g) == (pd.Timestamp("2023-03-09"), 22.0)
    assert hikaye.medyana_yakin(g[:4]) == (pd.Timestamp("2023-03-08"), 21.0)


def test_sahne(k, yakin_veri):
    d = hikaye.sahne(k, "K5")
    assert d["gun"] == "20230306" and d["pazartesi"] == 1
    e = yakin_veri.tablolar["toplama_emri"]
    pzt = e[(e.tarih == PZT) & (e.dusme_dk < 1320) & (e.tip == "online")]
    gece = e[(e.tarih == PZT - pd.Timedelta(days=1)) & (e.dusme_dk >= 1320) & (e.tip == "online")]
    assert d["online"] == d["medyan_online"] == len(pzt) + len(gece)
    assert d["gece_bekleyen"] == len(gece) + (pzt.dusme_dk < 360).sum() and d["magaza_emri"] == 3
    assert d["kadro_ilk"] == 4 and set(d["kollar"]) == {"K0", "K5"}

    o = d["ornek"]
    assert [x["dusme_dk"] for x in o["siparisler"]] == [605, 612, 630, 645] and o["saat"] == 10
    lok = yakin_veri.tablolar["depo_lokasyon"].set_index("lokasyon_id")
    # tek gözlük turun yürüyüşü elle: P-SEVK → ön ara koridor → koridor → raf ve dönüş
    sx, sy = ls.DEPO_NOKTALARI["P-SEVK"]
    metre = [2 * (abs(sy) + abs(lok.x[x["goz"]] - sx) + lok.y[x["goz"]]) for x in o["siparisler"]]
    assert [x["metre"] for x in o["siparisler"]] == pytest.approx(metre)
    assert o["birlikte_metre"] == pytest.approx(max(metre)) and o["ayri_metre"] == pytest.approx(sum(metre))
    assert o["birlikte_ayirma_sn"] == 4 * s.AYIRMA_SN and o["birlikte_yurume_sn"] == pytest.approx(max(metre))
    assert all(x["bas_dk"] >= x["dusme_dk"] and x["sure_dk"] > 0 for x in o["siparisler"])
    assert d["ornek_kume"] >= 1 and len(o["manset"]) >= 1
    assert sum(x["ornekten"] for x in o["manset"]) == 4


def test_demo(k):
    json_d, ozet = hikaye.demo(k, "K5")
    assert ozet["gun"] in ("20230306", "20230307") and list(ozet["kollar"]) == list(json_d["kollar"]) == ["K0", "K2", "K5"]
    assert list(hikaye.demo(k, None)[1]["kollar"]) == list(hikaye.demo(k, "K2")[1]["kollar"]) == ["K0", "K2", "K5"]
    assert list(hikaye.demo(k, "K4")[1]["kollar"]) == ["K0", "K2", "K4"]
    assert "gun" not in json_d and not any(x in json.dumps(json_d) for x in ("2023", "2024", "2025"))
    x, y = json_d["depo"]["koridor_x"], json_d["depo"]["raf_y"]
    assert len(x) == ls.TOPLAMA_KORIDOR and len(y) == ls.TOPLAMA_RAF
    a = hikaye.gun_olcumu(k, "manset", pd.Timestamp(ozet["gun"]), "K0", Ayar())
    dk = a.emir[(a.emir.tip == "online")]
    dk = dk[(dk.dusme_dk >= 60 * ozet["saat"]) & (dk.dusme_dk < 60 * ozet["saat"] + 60) & (dk.tarih == pd.Timestamp(ozet["gun"]))]
    assert ozet["kollar"]["K0"]["siparis"] == len(dk)
    for ad, kol in json_d["kollar"].items():
        t = ozet["kollar"][ad]
        assert t == hikaye.demo_toplam(kol["turlar"]) | {"gec": t["gec"]}
        for tur in kol["turlar"]:  # gözler arası yürüyüş, yazılan metreyi verir
            yol = [tuple(json_d["depo"]["sevk"]), *((x[g // len(y)], y[g % len(y)]) for g in tur["g"]), tuple(json_d["depo"]["sevk"])]
            boy = json_d["depo"]["boy"]
            m = sum(abs(a[1] - b[1]) if a[0] == b[0] else abs(a[0] - b[0]) + min(a[1] + b[1], 2 * boy - a[1] - b[1]) if a[1] >= 0 and b[1] >= 0
                    else abs(a[0] - b[0]) + abs(a[1]) + abs(b[1]) for a, b in zip(yol, yol[1:]))
            assert tur["m"] == pytest.approx(m, abs=.051)


def test_gun_olcumu_koşununkiyle_ayni(k):
    """Bir günün ölçümü, parçanın ölçümünün o günkü turlarıdır."""
    k.hazirla("t", "manset", [parca.KolIsi("K2", Ayar(n=5), ((0, 10.0),))])
    gunler = pd.date_range(*k.pencereler["manset"])
    t = olcu.topla([hikaye.gun_olcumu(k, "manset", g, "K2", Ayar(n=5)).kirilim for g in gunler])
    b = k.ozet("manset", "K2", Ayar(n=5), 0)
    assert t["tur"] == b["tur"] and np.isclose(t["toplayici_saat"], b["toplayici_saat"], rtol=1e-12)
    assert kosucu.SN == s.AYIRMA_SN

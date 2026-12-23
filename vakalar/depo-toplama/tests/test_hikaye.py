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
    t = hikaye.gun_olcumu(k, "manset", PZT, "K0", Ayar()).tur
    no = t.attrs["satir"].set_index("emir_id").tur_no
    assert [x["toplayici"] for x in o["siparisler"]] == [t.set_index("tur_no").toplayici_id[no[x["emir"]]] for x in o["siparisler"]]
    assert o["kume_boyu"] == 4 and o["birlikte_hacim"] == pytest.approx(4.0)  # her biri 1 dm³
    assert o["birlikte_en_erken_dk"] == 645 and o["birlikte_ilk_bekler_dk"] == 40
    assert d["ornek_kume"] >= 1 and len(o["manset"]) >= 1
    assert sum(x["ornekten"] for x in o["manset"]) == 4
    # kümenin dağılımı elle: Lumoda'da her sipariş kendi turunda, öbür kollarda günün planından
    assert set(o["kume"]) == {f"O-Y{i}" for i in range(4)} and o["dagilim"]["K0"] == {"siparis": 4, "tur": 4, "en_cok": 1, "an": None}
    for ad in ("K2", "K3", "K4", "K5"):
        st = hikaye.gun_olcumu(k, "manset", PZT, ad, k.ayarlar()[ad]).tur.attrs["satir"]
        tur = [st.tur_no[st.emir_id == x].iloc[0] for x in o["kume"]]
        an = {st.serbest_dk[st.emir_id == x].iloc[0] for x in o["kume"]}
        assert o["dagilim"][ad] == {"siparis": 4, "tur": len(set(tur)), "en_cok": max(map(tur.count, tur)), "an": len(an)}


def test_doluluk(k):
    """Sipariş sayısına göre online turlar, saklanan ölçümün tur ve sipariş sayılarına toplanır."""
    d = hikaye.doluluk(k, "K5")
    assert list(d) == ["K2", "K3", "K5", "dusme"] == list(hikaye.doluluk(k, None))
    dusme = d.pop("dusme")
    for ad, n in d.items():
        ayar = k.ayarlar()[ad]
        k.hazirla("t", "manset", [parca.KolIsi(ad, ayar, ((0, 10.0),))])
        o = k.ozet("manset", ad, ayar, 0)
        assert (sum(n), sum(i * x for i, x in enumerate(n)), n[1]) == (o["tur_online"], o["emir_online"], o["tek_siparisli_tur"])
        assert sum(dusme) == o["emir_online"] and all(x <= y for x, y in zip(o["gec_kalan_dk"], dusme, strict=True))


def test_ornek_buyuk_obek_kesilir(k, monkeypatch):
    """Öbek tura ya da arabaya sığmıyorsa gerçek büyüklüğü söylenir; tek tur düşme sırasıyla ilk sığanlardır."""
    a = hikaye.gun_olcumu(k, "manset", PZT, "K0", Ayar())
    with monkeypatch.context() as m:
        m.setattr(s, "EN_COK_SIPARIS", 3)
        o, _ = hikaye._ornek(a)
    assert o["kume_boyu"] == 4 and [x["dusme_dk"] for x in o["siparisler"]] == [605, 612, 630]
    assert o["birlikte_en_erken_dk"] == 630 and o["birlikte_ilk_bekler_dk"] == 25
    monkeypatch.setattr(hikaye, "ARABA_UST", 2.5)
    o, _ = hikaye._ornek(a)
    assert o["kume_boyu"] == 4 and len(o["siparisler"]) == 2 and o["birlikte_hacim"] == pytest.approx(2.0)


def test_gecler(k, yakin_veri):
    """Gün gün geç sayıları her yolda pencerenin ölçümüne toplanır; günün durumu motorun turlarından."""
    d = hikaye.gecler(k, "K5")
    assert d["gun"] == ["20230306", "20230307"] and list(d["kollar"]) == ["K0", "K5"]
    for ad, x in d["kollar"].items():
        ayar = k.ayarlar()[ad]
        k.hazirla("t", "manset", [parca.KolIsi(ad, ayar, tuple((y, 10.0) for y in s.YOLLAR))])
        for y in s.YOLLAR:
            o = k.ozet("manset", ad, ayar, y)
            assert sum(x["gec"][y]) == o["kesimi_kacan_online"] and sum(x["uzun"][y]) == o["gec_kalan_dk"][-1]
        o = k.ozet("manset", ad, ayar, 0)
        assert sum(x["durum"]["saat"]) == pytest.approx(o["toplayici_saat"]) and sum(x["durum"]["online"]) == o["emir_online"]
        assert sum(x["durum"]["aktif"]) == o["aktif_toplam"] and sum(x["durum"]["gec"]) == o["kesimi_kacan_online"]
        assert sum(x["durum"]["mesai_saat"]) == pytest.approx(o["mesai_sonrasi_saat"])
        a = hikaye.gun_olcumu(k, "manset", PZT, ad, ayar)
        gec_tur = a.tur[a.tur.bas_dk >= 1320]
        assert x["durum"]["mesai_saat"][0] == pytest.approx((gec_tur.bit_dk - gec_tur.bas_dk).sum() / 60)
        if ad == "K0":
            assert x["durum"]["mesai_son_dalga"][0] is None
        else:
            an = a.tur.attrs["satir"].groupby("tur_no").serbest_dk.first()
            son = gec_tur[gec_tur.tur_no.map(an) >= 1319]
            assert x["durum"]["mesai_son_dalga"][0] == pytest.approx((son.bit_dk - son.bas_dk).sum() / 60)
        e = yakin_veri.tablolar["toplama_emri"]
        on = e[(e.tip == "online")]
        gece = on[((on.tarih == PZT) & (on.dusme_dk < 360)) | ((on.tarih == PZT - pd.Timedelta(days=1)) & (on.dusme_dk >= 1320))]
        assert x["durum"]["gece"][0] == len(gece)
        # Lumoda ve K5'te geceden bekleyenlerin turları, elle
        st = a.tur.attrs["satir"]
        no = st[st.emir_id.isin(gece.emir_id)].tur_no.unique()
        t = a.tur[a.tur.tur_no.isin(no)]
        assert x["durum"]["gece_saat"][0] == pytest.approx((t.bit_dk - t.bas_dk).sum() / 60)
        assert x["durum"]["gece_son"][0] == t.bas_dk.max()
        m = a.tur[a.tur.magaza]
        assert x["durum"]["once_magaza_saat"][0] == pytest.approx((m.bit_dk - m.bas_dk)[m.bas_dk < t.bas_dk.max()].sum() / 60)
    v = yakin_veri.tablolar["vardiya"]
    v = v[v.haftanin_gunu == 0]
    kadro = sum(r.kisi * max(0, min(r.bit_dk, 960) - r.bas_dk) for r in v.itertuples()) / 60
    assert d["kollar"]["K5"]["durum"]["kadro_saat"][0] == pytest.approx(kadro)
    assert d["kollar"]["K0"]["durum"]["oncelik_payi"][0] is None and 0 <= d["kollar"]["K5"]["durum"]["oncelik_payi"][0] <= 1
    assert list(hikaye.gecler(k, None)["kollar"]) == ["K0", "K5"]


def test_demo(k):
    json_d, ozet = hikaye.demo(k, "K5")
    assert ozet["gun"] in ("20230306", "20230307") and list(ozet["kollar"]) == list(json_d["kollar"]) == ["K0", "K2", "K5"]
    assert list(hikaye.demo(k, None)[1]["kollar"]) == list(hikaye.demo(k, "K2")[1]["kollar"]) == ["K0", "K2", "K5"]
    assert list(hikaye.demo(k, "K4")[1]["kollar"]) == ["K0", "K2", "K4"]
    assert "gun" not in json_d and not any(x in json.dumps(json_d) for x in ("2023", "2024", "2025"))
    x, y = json_d["depo"]["koridor_x"], json_d["depo"]["raf_y"]
    assert len(x) == ls.TOPLAMA_KORIDOR and len(y) == ls.TOPLAMA_RAF
    assert all(x["gec"] == ozet["kollar"][ad]["gec"] for ad, x in json_d["kollar"].items())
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

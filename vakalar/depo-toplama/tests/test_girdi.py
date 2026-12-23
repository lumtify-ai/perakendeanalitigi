"""Kol girdisi, doğal toplama günü ve K0 (Lumoda'nın kuralının vaka içindeki yazımı)."""

import dataclasses
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from conftest import IKI_HAFTA
from oyuncak import BUYUK, PAZARTESI, PENCERE

from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.depo import depo_lokasyon_uret
from perakende_veri.lojistik.toplama import (PLAN_SUTUNLARI, TABLO_ADLARI, lumoda_toplama_plani,
                                             toplayici_tablosu, vardiya_tablosu)
from toplama_opt import girdi, kollar, plan, sabitler
from toplama_opt.ayar import Ayar
from toplama_opt.olcu import pencere_verisi


def _nesne(plan: pd.DataFrame) -> pd.DataFrame:
    """Kategorik sütunlar metne: motorun planıyla değer karşılaştırması."""
    return plan.astype({c: object for c in plan if isinstance(plan[c].dtype, pd.CategoricalDtype)})


def _lumoda(tablolar) -> pd.DataFrame:
    return lumoda_toplama_plani(tablolar["toplama_emri"], tablolar["toplama_satiri"],
                                tablolar["depo_lokasyon"], tablolar["urun_fizik"], tablolar["vardiya"])


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, *PENCERE)


# --- Doğal toplama günü -----------------------------------------------------------
def test_dogal_gun(oyuncak):
    """Online emir 21:59'da düşerse aynı günün, 22:00'de düşerse ertesi günün işidir. Mağaza emri
    her zaman kendi gününündür."""
    emir = pd.DataFrame({
        "tip": ["online", "online", "online", "magaza", "magaza"],
        "tarih": pd.Timestamp("2023-03-04"), "dusme_dk": [1319, 1320, 0, 360, 1330]}, index=[7, 3, 5, 1, 2])
    ig = girdi.is_gunu(emir, oyuncak.tablolar["vardiya"])
    assert list(ig.index) == [7, 3, 5, 1, 2] and ig.dtype == "datetime64[ns]"
    assert list(ig.dt.day) == [4, 5, 4, 4, 4]


def test_dogal_gun_vardiya_tablosundan(oyuncak):
    """Sınır sabit 22:00 değil, o hafta gününün kişisi olan son vardiyasının bitişidir."""
    v = oyuncak.tablolar["vardiya"].copy()
    v.loc[(v.haftanin_gunu == 5) & (v.vardiya == "aksam"), "kisi"] = 0
    emir = pd.DataFrame({"tip": "online", "tarih": pd.to_datetime(["2023-03-04", "2023-03-04", "2023-03-06"]),
                         "dusme_dk": [839, 840, 840]})
    assert list(girdi.is_gunu(emir, v).dt.day) == [4, 5, 6]


def test_yil_siniri():
    """31 Aralık 2023 21:59 kalibrasyonun, 22:00 manşetin işidir; hiçbir emir ikisinde birden değildir."""
    v = vardiya_tablosu()
    emir = pd.DataFrame({"emir_id": ["O-F1", "O-F2"], "tip": "online", "hedef": "ONL",
                         "tarih": pd.Timestamp("2023-12-31"), "dusme_dk": [1319, 1320], "kesim_dk": 2400})
    satir = pd.DataFrame({"emir_id": emir.emir_id, "urun_id": "U", "adet": 1, "lokasyon_id": "T01-01-1-1"})
    veri = SimpleNamespace(tablolar={
        "toplama_emri": emir, "toplama_satiri": satir, "depo_lokasyon": depo_lokasyon_uret(), "vardiya": v,
        "urun_fizik": pd.DataFrame({"urun_id": ["U"], "hacim_dm3": [1.0]}), "toplayici": toplayici_tablosu(v)})
    kal, manset = (girdi.kol_girdisi(veri, *p) for p in (sabitler.KAL, sabitler.MANSET))
    assert kal.emir.emir_id.tolist() == ["O-F1"] and kal.satir.emir_id.tolist() == ["O-F1"]
    assert manset.emir.emir_id.tolist() == ["O-F2"] and manset.satir.emir_id.tolist() == ["O-F2"]
    assert manset.emir.is_gunu.tolist() == [pd.Timestamp("2024-01-01")] and manset.emir.etkin_dk.tolist() == [-120]


# --- Kol girdisi --------------------------------------------------------------------
def test_pencere_dogal_gune_kesilir(oyuncak, g):
    """Pencereden önceki günün gece siparişi girer, son günün gece siparişi girmez (R1)."""
    e = oyuncak.tablolar["toplama_emri"]
    gec = (e.tip == "online") & (e.dusme_dk >= 1320)
    onceki, son = e[gec & (e.tarih == "2023-03-03")], e[gec & (e.tarih == PENCERE[1])]
    ic = e[e.tarih.between(*PENCERE)]
    assert len(onceki) >= 2 and len(son) >= 2
    beklenen = (set(ic.emir_id) | set(onceki.emir_id)) - set(son.emir_id)
    assert set(g.emir.emir_id) == beklenen
    assert list(g.gunler) == list(pd.date_range(*PENCERE))
    assert g.emir.is_gunu.isin(g.gunler).all()
    s = oyuncak.tablolar["toplama_satiri"]
    assert len(g.satir) == s.emir_id.isin(beklenen).sum()
    # önceki günün gecesi iş gününe göre eksi dakikada düşer ve kesimi o günün 16:00'ıdır
    d = g.emir[g.emir.emir_id.isin(onceki.emir_id)]
    assert (d.etkin_dk == d.dusme_dk - 1440).all() and (d.etkin_kesim_dk == 960).all()


def test_satir_tablosu(oyuncak, g):
    """Satırın birleştirilmiş sütunları kaynak tablolarla aynıdır."""
    st, tb = _nesne(g.satir), oyuncak.tablolar
    d = (st[["emir_id", "urun_id"]].merge(tb["toplama_satiri"], on=["emir_id", "urun_id"], how="left")
         .merge(tb["toplama_emri"], on="emir_id", how="left")
         .merge(tb["depo_lokasyon"][["lokasyon_id", "x", "y", "seviye", "lokasyon_no"]], on="lokasyon_id", how="left")
         .merge(tb["urun_fizik"][["urun_id", "hacim_dm3"]], on="urun_id", how="left"))
    for c in ("adet", "lokasyon_id", "x", "y", "seviye", "lokasyon_no", "dusme_dk", "kesim_dk"):
        np.testing.assert_array_equal(st[c].to_numpy(), d[c].to_numpy(), err_msg=c)
    np.testing.assert_array_equal(st.hacim_dm3, d.adet * d.hacim_dm3)
    np.testing.assert_array_equal(st.online, d.tip == "online")
    np.testing.assert_array_equal(st.is_gunu, girdi.is_gunu(d, tb["vardiya"]))
    assert st.hacim_dm3[st.emir_id == BUYUK].tolist() == [600.0]


def _degismezler(g):
    """`emir` geliş sırasında; `satir` `emir_no` sırasında; `emir_id` kodu `emir_no`'dur."""
    e, st = g.emir, g.satir
    assert e.index.equals(pd.RangeIndex(len(e))) and st.index.equals(pd.RangeIndex(len(st)))
    pd.testing.assert_frame_equal(e, e.sort_values(["is_gunu", "etkin_dk", "emir_id"]).reset_index(drop=True))
    assert st.emir_no.is_monotonic_increasing
    np.testing.assert_array_equal(st.emir_id.cat.codes, st.emir_no)
    np.testing.assert_array_equal(st.emir_id.astype(object), e.emir_id.to_numpy()[st.emir_no])
    np.testing.assert_array_equal(st.is_gunu, e.is_gunu.to_numpy()[st.emir_no])


def test_sira_degismezleri(g):
    _degismezler(g)
    esit = g.emir.groupby(["is_gunu", "etkin_dk"]).size()
    assert (esit > 1).any()  # eşit anda düşenler var: emir_id sırası sınanıyor


def test_kategorik_ve_sirasiz_tablolar_ayni_girdiyi_verir(oyuncak, g):
    """Metin yerine kategorik sütun ya da karışık satır sırası girdiyi değiştirmez."""
    tb = dict(oyuncak.tablolar)
    tb["toplama_satiri"] = tb["toplama_satiri"].astype(
        {"emir_id": "category", "urun_id": "category", "lokasyon_id": "category"})
    tb["toplama_emri"] = tb["toplama_emri"].sample(frac=1, random_state=3)
    g2 = girdi.kol_girdisi(dataclasses.replace(oyuncak, tablolar=tb), *PENCERE)
    pd.testing.assert_frame_equal(_nesne(g.emir), _nesne(g2.emir))
    pd.testing.assert_frame_equal(_nesne(g.satir), _nesne(g2.satir))


def test_gune_kes(g):
    gunler = [PAZARTESI, pd.Timestamp("2023-03-04")]
    k = girdi.gune_kes(g, gunler)
    assert list(k.gunler) == sorted(gunler)
    _degismezler(k)
    pd.testing.assert_frame_equal(k.emir, g.emir[g.emir.is_gunu.isin(gunler)].reset_index(drop=True))
    a = _nesne(k.satir).drop(columns="emir_no")
    b = _nesne(g.satir[g.satir.is_gunu.isin(gunler)]).drop(columns="emir_no").reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)


def test_girdi_hatalari(oyuncak, g):
    with pytest.raises(ValueError, match="pencere"):
        girdi.kol_girdisi(oyuncak, PENCERE[1], PENCERE[0])
    with pytest.raises(ValueError, match="emir yok"):
        girdi.kol_girdisi(oyuncak, "2023-06-01", "2023-06-02")
    with pytest.raises(ValueError, match="gün"):
        girdi.gune_kes(g, ["2023-03-08"])
    with pytest.raises(ValueError, match="gün"):
        girdi.gune_kes(g, [])
    for ad, sutun in (("depo_lokasyon", "lokasyon_id"), ("urun_fizik", "urun_id")):
        tb = dict(oyuncak.tablolar)
        kullanilan = g.satir[sutun].astype(object).iloc[0]
        tb[ad] = tb[ad][tb[ad][sutun] != kullanilan]
        with pytest.raises(ValueError, match=sutun):
            girdi.kol_girdisi(dataclasses.replace(oyuncak, tablolar=tb), *PENCERE)


def test_girdi_kaynagi_degistirmez(oyuncak):
    once = {ad: t.copy() for ad, t in oyuncak.tablolar.items()}
    g = girdi.kol_girdisi(oyuncak, *PENCERE)
    g.satir["x"] = 0.0
    g.emir["dusme_dk"] = 0
    g.vardiya["kisi"] = 0
    for ad, t in once.items():
        pd.testing.assert_frame_equal(oyuncak.tablolar[ad], t)


# --- Ayar, kollar --------------------------------------------------------------------
def test_ayar():
    assert Ayar() == Ayar() and Ayar().kimlik == Ayar().kimlik and len(Ayar().kimlik) == 12
    assert Ayar().ayirma_sn == sabitler.AYIRMA_SN
    baska = {f.name: 1 + 2 * getattr(Ayar(), f.name) for f in dataclasses.fields(Ayar)} | {"en_cok": 5}
    kimlikler = {Ayar().kimlik} | {dataclasses.replace(Ayar(), **{ad: x}).kimlik for ad, x in baska.items()}
    assert len(kimlikler) == 1 + len(dataclasses.fields(Ayar))
    for esit in (10, 10.0, np.float64(10), np.int64(10)):  # eşit ayar tek kimliktir
        a = Ayar(ayirma_sn=esit)
        assert type(a.ayirma_sn) is float and a == Ayar(ayirma_sn=10.0) and a.kimlik == Ayar(ayirma_sn=10.0).kimlik
    with pytest.raises(dataclasses.FrozenInstanceError):
        Ayar().n = 3


def test_sozlesme_motorla_ayni():
    """Kol modülü motoru içe aktaramaz; kopyalanan sözleşme motorunkiyle aynı kalmalı."""
    assert plan.PLAN_SUTUNLARI == PLAN_SUTUNLARI
    assert set(sabitler.OKUNAN_TABLOLAR) == set(TABLO_ADLARI)
    assert kollar.KOLLAR.keys() <= set(sabitler.KOL_SIRASI)
    for ad, kol in kollar.KOLLAR.items():
        assert kol.ad == ad and isinstance(kol, kollar.Kol) and len(kol.izgara()) >= 1


def test_k0_lumoda_plani_ile_ayni_oyuncak(oyuncak, g):
    k0 = kollar.KOLLAR["K0"].planla(g, Ayar())
    lumoda = _lumoda(pencere_verisi(oyuncak, *PENCERE, 0.0).tablolar)
    pd.testing.assert_frame_equal(_nesne(k0), lumoda, check_dtype=False)
    tur = k0.groupby(["tarih", "tur_no"], observed=True)
    assert tur.emir_id.nunique().max() == 1
    magaza_tur = k0[k0.emir_id.astype(str).str.startswith("M-")].groupby("emir_id", observed=True).tur_no.nunique()
    assert magaza_tur.min() >= 2  # araba bölme gerçekten sınanıyor


def test_k0_gun_gun_ayni(g):
    """Gün gün planlamak pencereyi tek seferde planlamakla aynıdır."""
    butun = _nesne(kollar.k0_lumoda(g))
    parca = pd.concat([_nesne(kollar.k0_lumoda(girdi.gune_kes(g, [d]))) for d in g.gunler], ignore_index=True)
    pd.testing.assert_frame_equal(butun, parca)


@pytest.mark.veri
def test_k0_lumoda_plani_ile_ayni(iki_hafta):
    """TAM, iki hafta: K0 motorun `lumoda_toplama_plani`'yla satır satır aynıdır."""
    k0 = kollar.k0_lumoda(girdi.kol_girdisi(iki_hafta, *IKI_HAFTA))
    lumoda = _lumoda(pencere_verisi(iki_hafta, *IKI_HAFTA, 0.0).tablolar)
    assert len(k0) > 50_000
    pd.testing.assert_frame_equal(_nesne(k0), lumoda, check_dtype=False)


def test_sabitler_lojistikle_uyumlu():
    assert sabitler.YOLLAR == ls.YOLLAR
    kal, manset = (pd.date_range(*p) for p in (sabitler.KAL, sabitler.MANSET))
    assert kal[0] == ls.PENCERE[0] and manset[-1] == ls.PENCERE[1]
    assert (manset[0] - kal[-1]).days == 1 and not len(kal.intersection(manset))

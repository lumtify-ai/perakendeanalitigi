"""Gorev 8: toplama emirleri, Lumoda toplamasi (emir emir) ve toplama olcumu."""

import numpy as np
import pandas as pd
import pytest

from perakende_veri.lojistik import sabitler as s
from perakende_veri.lojistik import toplama
from perakende_veri.lojistik.gizli import MAX_TOPLAYICI, gizli_gercek
from perakende_veri.lojistik.toplama import (
    PLAN_SUTUNLARI,
    lumoda_toplama_plani,
    toplama_olc_cekirdek,
)

BIR_GUN = np.timedelta64(1, "D")
PENCERE_GUNLERI = pd.date_range("2024-03-04", "2024-03-17")  # iki hafta, iki pazartesi


def _olc(plan, tablolar, yol=0, gunler=PENCERE_GUNLERI):
    return toplama_olc_cekirdek(plan, tablolar, gizli_gercek(yol), gunler=gunler)


# --- Emirler ve satirlar ------------------------------------------------------
@pytest.mark.veri
def test_emirler_tutar(toplama_emri_kucuk, toplama_satiri_kucuk, teslimat_kucuk,
                       teslimat_satiri_kucuk, girdi_kucuk):
    e, st = toplama_emri_kucuk, toplama_satiri_kucuk
    o = girdi_kucuk.online_satis
    assert list(e.columns) == ["emir_id", "tip", "hedef", "tarih", "dusme_dk", "kesim_dk"]
    assert e.emir_id.is_unique
    assert (e.tip == "magaza").sum() == len(teslimat_kucuk)
    assert (e.tip == "online").sum() == o.fis_id.nunique()
    assert list(st.columns) == ["emir_id", "urun_id", "adet", "lokasyon_id"]
    assert not st.duplicated(["emir_id", "urun_id"]).any()
    assert st.adet.sum() == teslimat_satiri_kucuk.adet.sum() + o.adet.sum()
    tip = st.emir_id.map(e.set_index("emir_id").tip)
    assert st.adet[tip == "magaza"].sum() == teslimat_satiri_kucuk.adet.sum()
    assert set(st.emir_id) == set(e.emir_id)
    assert st.lokasyon_id.notna().all()


@pytest.mark.veri
def test_kesim_kurali(toplama_emri_kucuk):
    e = toplama_emri_kucuk
    m = e[e.tip == "magaza"]
    assert (m.dusme_dk == s.MAGAZA_EMIR_DUSME_DK).all() and (m.kesim_dk == s.DEPO_HAZIR_DK).all()
    o = e[e.tip == "online"]
    ayni = o.dusme_dk < s.ONLINE_KESIM_DK
    assert (o.kesim_dk[ayni] == s.ONLINE_KESIM_DK).all()
    assert (o.kesim_dk[~ayni] == s.ONLINE_KESIM_DK + 1440).all()
    assert ayni.any() and (~ayni).any()


def test_kadro_tablolari():
    v = toplama.vardiya_tablosu()
    t = toplama.toplayici_tablosu()
    assert list(v.columns) == ["haftanin_gunu", "vardiya", "bas_dk", "bit_dk", "kisi"]
    assert list(t.columns) == ["toplayici_id", "toplayici_no"]
    assert set(v.haftanin_gunu) == set(range(7))
    assert ((v.bas_dk >= 0) & (v.bas_dk < v.bit_dk) & (v.bit_dk <= 1440)).all()
    assert v.groupby("haftanin_gunu").vardiya.nunique().between(2, 3).all()
    kisi = v.groupby("haftanin_gunu").kisi.sum()
    assert kisi[0] > kisi.drop(0).max()  # pazartesi daha kalabalik
    assert len(t) == kisi.max() <= MAX_TOPLAYICI
    assert list(t.toplayici_no) == list(range(len(t))) and t.toplayici_id.is_unique
    k = toplama.vardiya_kadrosu(v, t)
    assert (k.groupby("haftanin_gunu").size() == kisi).all()
    assert not k.duplicated(["haftanin_gunu", "toplayici_no"]).any()


# --- Lumoda plani -------------------------------------------------------------
def _hacim(plan, fizik):
    return plan.adet * plan.urun_id.map(fizik.set_index("urun_id").hacim_dm3)


@pytest.mark.veri
def test_lumoda_emir_emir(toplama_plani_kucuk, fizik_kucuk):
    p = toplama_plani_kucuk
    assert list(p.columns) == list(PLAN_SUTUNLARI)
    assert not p.duplicated(["tarih", "tur_no", "sira"]).any()
    g = p.assign(h=_hacim(p, fizik_kucuk)).groupby(["tarih", "tur_no"])
    assert (g.emir_id.nunique() == 1).all()  # bir tur tek emir
    h, n = g.h.sum(), g.size()
    assert ((h <= s.ARABA_HACMI_DM3 + 1e-9) | (n == 1)).all()
    # emrin turlari ardisik tur_no'lardir; magaza emirleri birden cok tura bolunur
    e = p.groupby("emir_id").agg(t0=("tur_no", "min"), t1=("tur_no", "max"),
                                 n=("tur_no", "nunique"), gun=("tarih", "nunique"))
    assert (e.gun == 1).all() and (e.t1 - e.t0 + 1 == e.n).all()
    assert (e.n[e.index.str.startswith("M-")] > 1).mean() > 0.5
    # her gunde tur_no 0..n-1
    for _, d in p.groupby("tarih"):
        assert sorted(d.tur_no.unique()) == list(range(d.tur_no.nunique()))


@pytest.mark.veri
def test_s_sekli(toplama_plani_kucuk, lokasyon):
    p = toplama_plani_kucuk.merge(lokasyon[["lokasyon_id", "x", "y"]], on="lokasyon_id")
    p = p.sort_values(["tarih", "tur_no", "sira"])
    g = p.groupby(["tarih", "tur_no"])
    assert (g.x.diff().fillna(0) >= 0).all()  # tur icinde koridor sirasi artan
    # koridor ici yon her koridorda doner: emir icinde ardisik koridorlarda y yonu zit
    m = p[p.emir_id.str.startswith("M-")]
    g = m.groupby(["emir_id", "x"], sort=False).y
    yon = (np.sign(g.last() - g.first())).reset_index()
    yon["r"] = yon.groupby("emir_id").cumcount()  # emir icinde kacinci koridor
    beklenen = np.where(yon.r % 2 == 0, 1, -1)  # ilk koridor onden arkaya
    assert ((yon.y == 0) | (yon.y == beklenen)).all()
    assert (yon.y != 0).mean() > 0.5


@pytest.mark.veri
def test_tur_sirasi_dusme(toplama_plani_kucuk, toplama_emri_kucuk):
    """Gun icinde emirler (etkin dusme_dk, emir_id) sirasiyla; magaza ve online karisik."""
    e = toplama_emri_kucuk.set_index("emir_id")
    p = toplama_plani_kucuk.drop_duplicates(["tarih", "emir_id"]).sort_values(["tarih", "tur_no"])
    kayma = (p.tarih - p.emir_id.map(e.tarih)).dt.days
    p = p.assign(d=p.emir_id.map(e.dusme_dk) - 1440 * kayma)
    for _, d in p.groupby("tarih"):
        anahtar = list(zip(d.d, d.emir_id))
        assert anahtar == sorted(anahtar)
    pzt = p[p.tarih == PENCERE_GUNLERI[0]]
    tip = pzt.emir_id.str[0].to_numpy()
    assert (tip == "O").any() and (tip == "M").any()
    assert tip[0] == "O"  # gece dusen online emirler sabah dalgasindan once


@pytest.mark.veri
def test_son_vardiyadan_sonra_ertesi_gun(toplama_plani_kucuk, toplama_emri_kucuk):
    e = toplama_emri_kucuk.set_index("emir_id")
    v = toplama.vardiya_tablosu().groupby("haftanin_gunu").bit_dk.max()
    p = toplama_plani_kucuk.drop_duplicates("emir_id")
    et = p.emir_id.map(e.tarih)
    gec = p.emir_id.map(e.dusme_dk) >= et.dt.dayofweek.map(v)
    assert ((p.tarih - et).dt.days == np.where(gec, 1, 0)).all()
    assert gec.any()
    assert (p.emir_id[gec].str.startswith("O-")).all()


# --- Olcum --------------------------------------------------------------------
@pytest.mark.veri
def test_ayni_plan_ayni_sonuc(toplama_plani_kucuk, tablolar_toplama_kucuk, olcum_toplama_kucuk):
    b = _olc(toplama_plani_kucuk.sample(frac=1, random_state=3), tablolar_toplama_kucuk)
    pd.testing.assert_frame_equal(olcum_toplama_kucuk.tur, b.tur)
    pd.testing.assert_frame_equal(olcum_toplama_kucuk.emir, b.emir)
    assert olcum_toplama_kucuk.ozet == b.ozet


@pytest.mark.veri
def test_olcum_yapisi(olcum_toplama_kucuk, toplama_plani_kucuk):
    o = olcum_toplama_kucuk
    for c in ("tarih", "tur_no", "toplayici_id", "bas_dk", "bit_dk", "satir", "adet", "yurume_m"):
        assert c in o.tur.columns
    assert (o.tur.bit_dk > o.tur.bas_dk).all() and (o.tur.yurume_m > 0).all()
    for c in ("emir_id", "bitis_dk", "kesim_dk", "kesimi_kacirdi"):
        assert c in o.emir.columns
    for k in ("toplayici_saat", "kesimi_kacan_emir", "yurume_m", "satir_saat"):
        assert k in o.ozet
    olculen = toplama_plani_kucuk[toplama_plani_kucuk.tarih.isin(PENCERE_GUNLERI)]
    assert o.tur.satir.sum() == len(olculen)
    # ayni toplayicinin turlari cakismaz
    for _, d in o.tur.groupby(["tarih", "toplayici_id"]):
        d = d.sort_values("bas_dk")
        assert (d.bas_dk.to_numpy()[1:] >= d.bit_dk.to_numpy()[:-1] - 1e-9).all()
    assert o.ozet["toplayici_saat"] == pytest.approx((o.tur.bit_dk - o.tur.bas_dk).sum() / 60)


@pytest.mark.veri
def test_satir_hizi_makul(olcum_toplama_kucuk):
    assert 40 <= olcum_toplama_kucuk.ozet["satir_saat"] <= 160


@pytest.mark.veri
def test_gun_ortak_rastgele_sayi(toplama_plani_kucuk, tablolar_toplama_kucuk, olcum_toplama_kucuk):
    """Bir gunun olcumu, baska gunlerin olculup olculmemesinden bagimsizdir."""
    gun = PENCERE_GUNLERI[2]
    tek = _olc(toplama_plani_kucuk, tablolar_toplama_kucuk, gunler=[gun])
    hepsi = olcum_toplama_kucuk.tur
    pd.testing.assert_frame_equal(tek.tur, hepsi[hepsi.tarih == gun].reset_index(drop=True))


@pytest.mark.veri
def test_yollar_farkli(toplama_plani_kucuk, tablolar_toplama_kucuk, olcum_toplama_kucuk):
    b = _olc(toplama_plani_kucuk, tablolar_toplama_kucuk, yol=1, gunler=PENCERE_GUNLERI[:3])
    a = olcum_toplama_kucuk.tur
    a = a[a.tarih.isin(PENCERE_GUNLERI[:3])].reset_index(drop=True)
    assert np.array_equal(a.yurume_m, b.tur.yurume_m)  # yurume plandan gelir
    assert not np.allclose(a.bit_dk - a.bas_dk, b.tur.bit_dk - b.tur.bas_dk)


# --- Gecersiz planlar (Review Focus 4) ----------------------------------------
@pytest.fixture(scope="module")
def plan_gun(toplama_plani_kucuk):
    """Bir gun ve ertesi gunun satirlari: o gunun aksaminda dusen online emirler ertesi
    gune tasindigindan, gunun emirlerinin hepsi ancak ikisiyle plandadir."""
    gun = PENCERE_GUNLERI[1]
    p = toplama_plani_kucuk
    return gun, p[p.tarih.isin([gun, gun + BIR_GUN])].reset_index(drop=True)


def _hata(plan, tablolar, gun, desen):
    with pytest.raises(ValueError, match=desen):
        _olc(plan, tablolar, gunler=[gun])


@pytest.mark.veri
def test_eksik_satir_hata(plan_gun, tablolar_toplama_kucuk):
    gun, p = plan_gun
    _olc(p, tablolar_toplama_kucuk, gunler=[gun])  # gecerli plan hata vermez
    # gunun kendi emrinden bir satir atilir. (Gunun ilk turlari onceki aksamdan tasinan
    # emirlerdir; tasinan tek satirli bir emir butunuyle atilirsa o emir ancak kendi
    # gunu de olculurse eksik sayilir: bu gunun olcumunde artik izi yoktur.)
    son = p.index[p.tarih == gun][-1]
    _hata(p.drop(index=son), tablolar_toplama_kucuk, gun, "eksik")
    _hata(pd.concat([p, p.iloc[[7]]], ignore_index=True), tablolar_toplama_kucuk, gun, "tekrar")
    x = p.copy()
    x.loc[3, "adet"] += 1
    _hata(x, tablolar_toplama_kucuk, gun, "adet")
    x = p.copy()
    x.loc[3, "emir_id"] = "M-YOK"
    _hata(x, tablolar_toplama_kucuk, gun, "bilinmeyen emir_id")
    x = p.copy()
    x.loc[3, "lokasyon_id"] = "T99-99-9-9"
    _hata(x, tablolar_toplama_kucuk, gun, "bilinmeyen lokasyon_id")
    x = p.copy()
    x.loc[3, "urun_id"] = "YOK-URUN"
    _hata(x, tablolar_toplama_kucuk, gun, "toplama_satiri")
    with pytest.raises(ValueError, match="bos"):
        _olc(p.iloc[:0], tablolar_toplama_kucuk, gunler=[gun])
    with pytest.raises(ValueError, match="eksik sutun"):
        _olc(p.drop(columns="sira"), tablolar_toplama_kucuk, gunler=[gun])


@pytest.mark.veri
def test_tur_ve_gun_hatalari(plan_gun, tablolar_toplama_kucuk):
    gun, p = plan_gun
    # ayni turda ayni sira iki kez (cakisan tur_no)
    x = p.copy()
    t0 = x.tur_no == x.tur_no.iloc[0]
    t1 = x.index[x.tur_no == x.tur_no[~t0].iloc[0]]
    x.loc[t1, "tur_no"] = x.tur_no.iloc[0]
    _hata(x, tablolar_toplama_kucuk, gun, "sira")
    # gunu olculmeyen plan: o gunun emirleri plana konmamis
    with pytest.raises(ValueError, match="eksik"):
        _olc(p, tablolar_toplama_kucuk, gunler=[gun, gun + BIR_GUN])
    # magaza emri baska gune konamaz
    m = p[p.emir_id.str.startswith("M-")]
    if len(m):
        x = p.copy()
        x.loc[m.index, "tarih"] = gun + BIR_GUN
        with pytest.raises(ValueError, match="gun"):
            _olc(x, tablolar_toplama_kucuk, gunler=[gun, gun + BIR_GUN])
    # online emir kendi gununden once toplanamaz
    o = p[p.emir_id.str.startswith("O-")]
    eid = o.emir_id.iloc[-1]
    x = p.copy()
    x.loc[x.emir_id == eid, "tarih"] = gun - BIR_GUN
    with pytest.raises(ValueError, match="gun"):
        _olc(x, tablolar_toplama_kucuk, gunler=[gun - BIR_GUN, gun])


# --- Elle hesaplanmis kucuk ornek ---------------------------------------------
def _ornek_tablolar(lokasyon):
    gun = pd.Timestamp("2024-03-05")  # sali
    emir = pd.DataFrame({
        "emir_id": ["M-A", "O-B", "O-C"], "tip": ["magaza", "online", "online"],
        "hedef": ["M01", "ONL", "ONL"], "tarih": [gun] * 3,
        "dusme_dk": [360, 300, 1330], "kesim_dk": [1080, 960, 960 + 1440],
    })
    lok = lokasyon[lokasyon.bolge == "toplama"].lokasyon_id.to_numpy()
    satir = pd.DataFrame({
        "emir_id": ["M-A", "M-A", "M-A", "O-B", "O-C"],
        "urun_id": ["U1", "U2", "U3", "U1", "U4"],
        "adet": [4, 2, 1, 1, 3],
        "lokasyon_id": [lok[0], lok[300], lok[900], lok[0], lok[50]],
    })
    fizik = pd.DataFrame({"urun_id": ["U1", "U2", "U3", "U4"], "hacim_dm3": [2.0, 3.0, 1.5, 9.0]})
    vardiya = pd.DataFrame({"haftanin_gunu": list(range(7)) * 2,
                            "vardiya": ["sabah"] * 7 + ["aksam"] * 7,
                            "bas_dk": [360] * 7 + [840] * 7, "bit_dk": [840] * 7 + [1320] * 7,
                            "kisi": [2] * 7 + [1] * 7})
    toplayici = pd.DataFrame({"toplayici_id": ["P0", "P1", "P2"], "toplayici_no": [0, 1, 2]})
    tablolar = {"toplama_emri": emir, "toplama_satiri": satir, "depo_lokasyon": lokasyon,
                "urun_fizik": fizik, "toplayici": toplayici, "vardiya": vardiya}
    return gun, tablolar


def test_elle_hesap(lokasyon):
    from perakende_veri.lojistik.depo import tur_yurume_m

    gun, tb = _ornek_tablolar(lokasyon)
    st = tb["toplama_satiri"]
    plan = pd.DataFrame({
        "tarih": [gun] * 4 + [gun + BIR_GUN],
        "tur_no": [0, 1, 1, 2, 0], "sira": [1, 1, 2, 1, 1],
        "emir_id": ["O-B", "M-A", "M-A", "M-A", "O-C"],
        "urun_id": ["U1", "U1", "U2", "U3", "U4"], "adet": [1, 4, 2, 1, 3],
        "lokasyon_id": [st.lokasyon_id[3], st.lokasyon_id[0], st.lokasyon_id[1],
                        st.lokasyon_id[2], st.lokasyon_id[4]],
    })
    g = gizli_gercek(0)
    o = toplama_olc_cekirdek(plan, tb, g)
    t = o.tur.set_index(["tarih", "tur_no"])
    loc = lokasyon.set_index("lokasyon_id")
    d0 = (gun - s.PENCERE[0]).days

    def sure(tur_satir, gun_no, no, bas, vardiya_bas, aktif):
        h = g.toplayici_hizi(np.array([gun_no]), np.array([no]),
                             np.array([int(bas - vardiya_bas)]))[0]
        w = tur_yurume_m(list(tur_satir.lokasyon_id), lokasyon)
        ara = g.arama_sn(loc.seviye[tur_satir.lokasyon_id].to_numpy(), np.full(len(tur_satir), gun_no),
                         loc.lokasyon_no[tur_satir.lokasyon_id].to_numpy()).sum()
        sn = (w / (s.YURUME_HIZI * h) + ara + tur_satir.adet.sum() * s.ADET_ALMA_SN / h)
        return sn / g.sikisiklik_carpani(np.array([aktif]))[0] / 60

    # tur 0 (O-B, dusme 300): vardiya 360'ta baslar; iki sabahcidan no'su kucuk olan (P0)
    r0 = t.loc[(gun, 0)]
    assert r0.toplayici_id == "P0" and r0.bas_dk == 360
    b0 = 360 + sure(plan.iloc[[0]], d0, 0, 360, 360, 1)
    assert r0.bit_dk == pytest.approx(b0)
    # tur 1 (M-A, dusme 360): P1 bos, 360'ta baslar; P0 o an mesgul -> aktif 2
    r1 = t.loc[(gun, 1)]
    assert r1.toplayici_id == "P1" and r1.bas_dk == 360
    b1 = 360 + sure(plan.iloc[[1, 2]], d0, 1, 360, 360, 2)
    assert r1.bit_dk == pytest.approx(b1)
    # tur 2: ilk bosalan toplayici (P0, b0 < b1); o an P1 mesgul -> aktif 2
    r2 = t.loc[(gun, 2)]
    assert b0 < b1 and r2.toplayici_id == "P0" and r2.bas_dk == pytest.approx(b0)
    b2 = b0 + sure(plan.iloc[[3]], d0, 0, b0, 360, 2)
    assert r2.bit_dk == pytest.approx(b2)
    # ertesi gune tasinan online emir (etkin dusme 1330 - 1440 < 0 -> vardiya basi)
    r3 = t.loc[(gun + BIR_GUN, 0)]
    assert r3.toplayici_id == "P0" and r3.bas_dk == 360
    e = o.emir.set_index("emir_id")
    assert e.bitis_dk["M-A"] == pytest.approx(max(b1, b2))
    assert e.bitis_dk["O-C"] == pytest.approx(r3.bit_dk + 1440)
    assert not e.kesimi_kacirdi.any()
    assert o.ozet["kesimi_kacan_emir"] == 0
    assert o.ozet["satir"] == 5


def _yalniz(tb, emirler):
    tb = dict(tb)
    tb["toplama_emri"] = tb["toplama_emri"][tb["toplama_emri"].emir_id.isin(emirler)]
    tb["toplama_satiri"] = tb["toplama_satiri"][tb["toplama_satiri"].emir_id.isin(emirler)]
    return tb


def test_kesim_ve_vardiya_sonu(lokasyon):
    gun, tb = _ornek_tablolar(lokasyon)
    st = tb["toplama_satiri"]
    # son vardiya bitisinden (1320) sonra dusen emir (1330) ayni gune konamaz
    plan = pd.DataFrame({"tarih": [gun], "tur_no": [0], "sira": [1], "emir_id": ["O-C"],
                         "urun_id": ["U4"], "adet": [3], "lokasyon_id": [st.lokasyon_id[4]]})
    with pytest.raises(ValueError, match="vardiya"):
        toplama_olc_cekirdek(plan, _yalniz(tb, ["O-C"]), gizli_gercek(0))
    # tek toplayici yetmez: vardiyasi biten toplayici mesai disi devam eder (hata degil)
    tb2 = _yalniz(tb, ["M-A", "O-B"])
    v = tb["vardiya"].copy()
    v["kisi"] = [1] * 7 + [0] * 7
    v["bit_dk"] = [361] * 7 + [1320] * 7
    tb2["vardiya"] = v
    plan = pd.DataFrame({
        "tarih": [gun] * 4, "tur_no": [0, 1, 1, 2], "sira": [1, 1, 2, 1],
        "emir_id": ["O-B", "M-A", "M-A", "M-A"], "urun_id": ["U1", "U1", "U2", "U3"],
        "adet": [1, 4, 2, 1],
        "lokasyon_id": [st.lokasyon_id[3], st.lokasyon_id[0], st.lokasyon_id[1], st.lokasyon_id[2]],
    })
    o = toplama_olc_cekirdek(plan, tb2, gizli_gercek(0), gunler=[gun])
    assert o.ozet["mesai_disi_tur"] == 2
    assert (o.tur.toplayici_id == "P0").all()
    assert (o.tur.bas_dk.to_numpy()[1:] >= o.tur.bit_dk.to_numpy()[:-1] - 1e-9).all()


# --- TAM: Lumoda kadrosu boyutlandirmasi (yavas) ------------------------------
@pytest.mark.veri
@pytest.mark.yavas
def test_lumoda_tam_kesim_ve_hiz(girdi_tam, fizik_tam, teslimat_tam, teslimat_satiri_tam, lokasyon):
    """VARDIYALAR ve toplama sabitleri eskimesin: TAM yol 0'da Lumoda kesimlerin cogunu
    tutar ve magaza satir hizi spec §7 bandindadir (Gorev 8 raporu: %2,7 / %2,0 / 71)."""
    from perakende_veri.lojistik import depo

    ar = depo.yerlesim_araliklari(girdi_tam.sezon)
    ak = depo.aktif_urunler(teslimat_satiri_tam, teslimat_tam, girdi_tam.online_satis,
                            girdi_tam.online_iade, ar)
    yer = depo.lumoda_yerlesim(girdi_tam.urun, girdi_tam.sezon, ak, lokasyon)
    e = toplama.toplama_emri_uret(teslimat_tam, girdi_tam.online_satis)
    st = toplama.toplama_satiri_uret(e, teslimat_satiri_tam, girdi_tam.online_satis, yer)
    p = lumoda_toplama_plani(e, st, lokasyon, fizik_tam)
    tb = {"toplama_emri": e, "toplama_satiri": st, "depo_lokasyon": lokasyon,
          "urun_fizik": fizik_tam, "toplayici": toplama.toplayici_tablosu(),
          "vardiya": toplama.vardiya_tablosu()}
    oz = toplama_olc_cekirdek(p, tb, gizli_gercek(0)).ozet
    assert oz["kesim_kacirma_magaza"] <= 0.05
    assert oz["kesim_kacirma_online"] <= 0.10
    assert 60 <= oz["satir_saat"] <= 120
    assert oz["araba_ihlali"] == 0

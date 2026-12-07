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
    assert list(p.columns) == [*PLAN_SUTUNLARI, "zincir"]
    assert (p.zincir == p.emir_id).all()  # emir emir: emrin turlari tek zincir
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
def test_magaza_emri_tek_toplayici(olcum_toplama_kucuk, toplama_plani_kucuk):
    """Spec §5: her magaza emrini bir toplayici bastan sona toplar; turlari arka arkaya."""
    p = toplama_plani_kucuk.drop_duplicates(["tarih", "tur_no"])[["tarih", "tur_no", "emir_id"]]
    t = olcum_toplama_kucuk.tur.merge(p, on=["tarih", "tur_no"])
    m = t[t.emir_id.str.startswith("M-")].sort_values(["emir_id", "tur_no"])
    assert (m.groupby("emir_id").toplayici_id.nunique() == 1).all()
    g = m.groupby("emir_id")
    onceki_bit = g.bit_dk.shift()
    ardisik = m.bas_dk[onceki_bit.notna()] - onceki_bit[onceki_bit.notna()]
    assert (ardisik.abs() < 1e-6).all()  # dusme 06:00'da; sonraki tur hemen baslar
    assert (g.size() > 1).any()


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
        with pytest.raises(ValueError, match="magaza emri kendi gunu disinda"):
            _olc(x, tablolar_toplama_kucuk, gunler=[gun, gun + BIR_GUN])
    # online emir kendi gununden once toplanamaz
    o = p[p.emir_id.str.startswith("O-")]
    eid = o.emir_id.iloc[-1]
    x = p.copy()
    x.loc[x.emir_id == eid, "tarih"] = gun - BIR_GUN
    with pytest.raises(ValueError, match="online emir kendi gununden once"):
        _olc(x, tablolar_toplama_kucuk, gunler=[gun - BIR_GUN, gun])


@pytest.mark.veri
def test_onceki_aksamin_emri_gerekli(plan_gun, tablolar_toplama_kucuk):
    """D olculurken D-1'in son vardiyasindan sonra dusen online emirler (D-1'de
    olculemezler) planda olmali; butunuyle atilmalari "eksik"tir."""
    gun, p = plan_gun
    e = tablolar_toplama_kucuk["toplama_emri"].set_index("emir_id")
    onceki = p[(p.tarih == gun) & (p.emir_id.map(e.tarih) == gun - BIR_GUN)]
    say = onceki.groupby("emir_id").size()
    hedef = say.index[say >= 2][0]  # cok satirli tasinan emir
    _hata(p[p.emir_id != hedef], tablolar_toplama_kucuk, gun, "eksik")


@pytest.mark.veri
def test_onceki_aksamin_emri_ayni_gun_hata(plan_gun, tablolar_toplama_kucuk):
    """3b siki: son vardiya bitisinde ya da sonra dusen online emir kendi gununde
    toplanamaz (kayma >= 1); D-1'e konarsa D'nin olcumunden kacamaz."""
    gun, p = plan_gun
    e = tablolar_toplama_kucuk["toplama_emri"].set_index("emir_id")
    onceki = p[(p.tarih == gun) & (p.emir_id.map(e.tarih) == gun - BIR_GUN)]
    x = p.copy()
    x.loc[x.emir_id == onceki.emir_id.iloc[0], "tarih"] = gun - BIR_GUN
    _hata(x, tablolar_toplama_kucuk, gun, "son vardiya bitisinde ya da sonra dusen online emir")


@pytest.mark.veri
def test_goz_tutarliligi(plan_gun, tablolar_toplama_kucuk):
    """Plan gozu serbest degildir: goz toplama bolgesindedir; ayni toplama gununde bir urun
    tek gozde, bir gozde tek urun vardir (R31)."""
    gun, p = plan_gun
    tb = tablolar_toplama_kucuk
    lok = tb["depo_lokasyon"]
    # rezerv goz
    x = p.copy()
    x.loc[3, "lokasyon_id"] = lok.lokasyon_id[lok.bolge == "rezerv"].iloc[0]
    _hata(x, tb, gun, "toplama bolgesinde olmayan goz")
    # ayni gun iki goz: urunun bir satiri o gun bos bir toplama gozune
    bugun = p[p.tarih == gun]
    say = bugun.groupby("urun_id").size()
    urun = say.index[say >= 2][0]
    dolu = set(p.lokasyon_id)
    bos_goz = next(g for g in lok.lokasyon_id[lok.bolge == "toplama"] if g not in dolu)
    x = p.copy()
    x.loc[bugun.index[bugun.urun_id == urun][0], "lokasyon_id"] = bos_goz
    _hata(x, tb, gun, "urun ayni yerlesim gununde birden cok gozde")
    # ayni gozde iki urun: bir urunun butun satirlari baska bir urunun gozune
    a, b = bugun.urun_id.unique()[:2]
    x = p.copy()
    x.loc[(p.tarih == gun) & (p.urun_id == a), "lokasyon_id"] = bugun.lokasyon_id[bugun.urun_id == b].iloc[0]
    _hata(x, tb, gun, "gozde ayni yerlesim gununde birden cok urun")


@pytest.mark.veri
def test_olculen_gunun_emri_olculmeyen_gune_kacamaz(plan_gun, tablolar_toplama_kucuk):
    """R29: `gunler` verilince olculen gunun emri olculmeyen gune itilemez (orada hicbir
    maliyete girmezdi). Istisna Lumoda'nin kesim kuralinin zaten kaydirdigi satirlar: son
    vardiyadan sonra dusen online emirler ertesi gun toplanir (plan_gun bunu tasir)."""
    gun, p = plan_gun
    tb = tablolar_toplama_kucuk
    _olc(p, tb, gunler=[gun])  # Lumoda'nin dilimi gecer (gec online ertesi gunde)
    e = tb["toplama_emri"].set_index("emir_id")
    tasi = (p.tarih == gun) & (p.emir_id.map(e.tarih) == gun) & p.emir_id.str.startswith("O-")
    assert tasi.any()
    x = p.copy()
    x.loc[tasi, "tarih"] = gun + BIR_GUN
    x.loc[tasi, "tur_no"] += 100_000
    _hata(x, tb, gun, "olculmeyen gun")
    # D-1'in gec online emri D'nin isidir (dogal gunu D): D+1'e itilemez
    onceki = p[(p.tarih == gun) & (p.emir_id.map(e.tarih) == gun - BIR_GUN)]
    eid = onceki.emir_id.iloc[0]
    x = p.copy()
    x.loc[x.emir_id == eid, "tarih"] = gun + BIR_GUN
    x.loc[x.emir_id == eid, "tur_no"] += 100_000
    _hata(x, tb, gun, "olculmeyen gun")


# --- Kaydirilan satirlar: dogal gun ve toplama gunu gozu (R29, R31) -------------
D = pd.Timestamp("2024-03-05")  # sali


def _kaydirma_tablolar(lokasyon, urun_b="U1", d=D):
    """O-a: d, normal online (dusme 1000); O-b: d+1 (dusme 400); O-g: d, gec online (dusme
    1330 >= son vardiya bitisi 1320). Urunler U0, `urun_b`, U2; satirdaki gozler ayri."""
    lok = lokasyon[lokasyon.bolge == "toplama"].lokasyon_id.to_numpy()
    emir = pd.DataFrame({"emir_id": ["O-a", "O-b", "O-g"], "tip": "online", "hedef": "ONL",
                         "tarih": [d, d + BIR_GUN, d], "dusme_dk": [1000, 400, 1330],
                         "kesim_dk": [960 + 1440] * 3})
    satir = pd.DataFrame({"emir_id": ["O-a", "O-b", "O-g"], "urun_id": ["U0", urun_b, "U2"],
                          "adet": 1, "lokasyon_id": [lok[0], lok[1], lok[2]]})
    tb = {"toplama_emri": emir, "toplama_satiri": satir, "depo_lokasyon": lokasyon,
          "urun_fizik": pd.DataFrame({"urun_id": ["U0", "U1", "U2"], "hacim_dm3": 2.0}),
          "toplayici": pd.DataFrame({"toplayici_id": ["P0", "P1"], "toplayici_no": [0, 1]}),
          "vardiya": pd.DataFrame({"haftanin_gunu": list(range(7)) * 2,
                                   "vardiya": ["sabah"] * 7 + ["aksam"] * 7,
                                   "bas_dk": [360] * 7 + [840] * 7,
                                   "bit_dk": [840] * 7 + [1320] * 7, "kisi": 1})}
    return lok, tb


def _kplan(satirlar):
    """(emir_id, urun_id, toplama gunu, goz) satirlarindan plan; her satir kendi turu."""
    return pd.DataFrame({"tarih": [x[2] for x in satirlar], "tur_no": range(len(satirlar)),
                         "sira": 1, "emir_id": [x[0] for x in satirlar],
                         "urun_id": [x[1] for x in satirlar], "adet": 1,
                         "lokasyon_id": [x[3] for x in satirlar]})


def test_gec_online_dogal_gunu_olculurse_kacamaz(lokasyon):
    """Final yeniden inceleme: D tarihli gec online emrin dogal toplama gunu D+1'dir.
    D+1 olculurken D+2'ye konamaz; D+1'de gecerlidir."""
    lok, tb = _kaydirma_tablolar(lokasyon)
    g = gizli_gercek(0)
    ertesi, sonraki = D + BIR_GUN, D + 2 * BIR_GUN
    gecerli = _kplan([("O-b", "U1", ertesi, lok[1]), ("O-g", "U2", ertesi, lok[2])])
    toplama_olc_cekirdek(gecerli, tb, g, gunler=[ertesi])
    kacan = _kplan([("O-b", "U1", ertesi, lok[1]), ("O-g", "U2", sonraki, lok[2])])
    with pytest.raises(ValueError, match="olculmeyen gun"):
        toplama_olc_cekirdek(kacan, tb, g, gunler=[ertesi])


def test_kaydirilan_satir_toplama_gunu_gozunde(lokasyon):
    """N1: D tarihli normal online emir D+1'e kaydirilir; D+1'de baska urunun gozune
    konamaz (motor gozu toplama gununde fiyatlar)."""
    lok, tb = _kaydirma_tablolar(lokasyon)
    ertesi = D + BIR_GUN
    plan = _kplan([("O-a", "U0", ertesi, lok[0]), ("O-b", "U1", ertesi, lok[0]),
                   ("O-g", "U2", ertesi, lok[2])])
    with pytest.raises(ValueError, match="gozde ayni yerlesim gununde birden cok urun"):
        toplama_olc_cekirdek(plan, tb, gizli_gercek(0))


def test_degistirilmis_yerlesim_istisnayi_acmaz(lokasyon):
    """T2-1: istisnanin aralik sinirlari cagiranin `tablolar["yerlesim"]`'inden okunmaz. Her gun
    yeni aralik baslatan (takas edilmis) bir yerlesim, kayan satiri toplama gunu gozunde baska
    urunle paylastirmaya izin vermez."""
    lok, tb = _kaydirma_tablolar(lokasyon)
    gunluk = pd.DataFrame({"urun_id": "U0", "gecerli_bas": pd.date_range(s.PENCERE[0], s.PENCERE[1]),
                           "lokasyon_id": lok[0]})
    tb["yerlesim"] = gunluk.assign(gecerli_bit=gunluk.gecerli_bas)
    ertesi = D + BIR_GUN
    plan = _kplan([("O-a", "U0", ertesi, lok[0]), ("O-b", "U1", ertesi, lok[0]),
                   ("O-g", "U2", ertesi, lok[2])])
    with pytest.raises(ValueError, match="gozde ayni yerlesim gununde birden cok urun"):
        toplama_olc_cekirdek(plan, tb, gizli_gercek(0))


def test_yerlesim_degisiminde_kayan_satir_istisna(lokasyon):
    """R31, R34: emir tarihi ile toplama gunu Lumoda yerlesiminin farkli araliklarindaysa
    (sabit sinir 2024-02-12, SS24) kayan satir emir tarihinin yerlesimiyle sinanir: U0 eski
    gozunde (02-11) ve yeni gozunde (02-12) ayni toplama gununde olabilir. Bir hafta sonra
    (sinir yok) ayni plan reddedilir."""
    for d, gecer in ((pd.Timestamp("2024-02-11"), True), (pd.Timestamp("2024-02-18"), False)):
        lok, tb = _kaydirma_tablolar(lokasyon, urun_b="U0", d=d)
        ertesi = d + BIR_GUN
        plan = _kplan([("O-a", "U0", ertesi, lok[0]), ("O-b", "U0", ertesi, lok[1]),
                       ("O-g", "U2", ertesi, lok[2])])
        if gecer:
            toplama_olc_cekirdek(plan, tb, gizli_gercek(0))
        else:
            with pytest.raises(ValueError, match="urun ayni yerlesim gununde birden cok gozde"):
                toplama_olc_cekirdek(plan, tb, gizli_gercek(0))


@pytest.mark.veri
def test_aktif_gercek_eszamanlilik(olcum_toplama_kucuk):
    """R9: her turun sikisiklik sayisi, cikan tur tablosundan yeniden hesaplanan
    gercek eszamanliliktir: baslangici kapsayan (`bas <= t < bit`) tur sayisi
    (kendisi ve ayni anda baslayanlar dahil)."""
    t = olcum_toplama_kucuk.tur
    for _, d in t.groupby("tarih"):
        b, e = d.bas_dk.to_numpy(), d.bit_dk.to_numpy()
        gercek = np.searchsorted(np.sort(b), b, "right") - np.searchsorted(np.sort(e), b, "right")
        np.testing.assert_array_equal(d.aktif_toplayici.to_numpy(), gercek)
    pzt = pd.DatetimeIndex(t.tarih).dayofweek == 0
    assert t.aktif_toplayici[pzt].mean() > 10


@pytest.mark.veri
def test_zincir_etiketi_adil(toplama_plani_kucuk, tablolar_toplama_kucuk):
    """R9: zincir yapisi takvimi degistirmiyorsa (tek turlu zincirler) zincir etiketi
    olcumu degistirmez; etiketin adi da onemsizdir. Pazartesi: magaza dalgasi dahil."""
    gun = PENCERE_GUNLERI[0]
    p = toplama_plani_kucuk
    p = p[p.tarih.isin([gun, gun + BIR_GUN])].reset_index(drop=True)
    yalin = p.drop(columns="zincir")
    a = _olc(yalin, tablolar_toplama_kucuk, gunler=[gun])
    tur_say = p.groupby(["tarih", "tur_no"]).ngroup()
    for etiket in (tur_say.astype(str), "Z" + (tur_say.max() - tur_say).astype(str)):
        b = _olc(yalin.assign(zincir=etiket), tablolar_toplama_kucuk, gunler=[gun])
        pd.testing.assert_frame_equal(a.tur, b.tur)
        pd.testing.assert_frame_equal(a.emir, b.emir)
        assert pd.Series(a.ozet).equals(pd.Series(b.ozet))
    assert a.ozet["tur_magaza"] > 0


# --- Elle hesaplanmis kucuk ornek ---------------------------------------------
def _sure(g, lokasyon, tur_satir, gun_no, no, bas, vardiya_bas, aktif):
    """Bir turun suresi (dk), gizli cagrilarla elle (modul belgesi, adim 5)."""
    from perakende_veri.lojistik.depo import tur_yurume_m

    loc = lokasyon.set_index("lokasyon_id")
    h = g.toplayici_hizi(np.array([gun_no]), np.array([no]),
                         np.array([int(bas - vardiya_bas)]))[0]
    w = tur_yurume_m(list(tur_satir.lokasyon_id), lokasyon)
    ara = g.arama_sn(loc.seviye[tur_satir.lokasyon_id].to_numpy(), np.full(len(tur_satir), gun_no),
                     loc.lokasyon_no[tur_satir.lokasyon_id].to_numpy()).sum()
    sn = (w / (s.YURUME_HIZI * h) + ara + tur_satir.adet.sum() * s.ADET_ALMA_SN / h)
    return sn / g.sikisiklik_carpani(np.array([aktif]))[0] / 60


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
    d0 = (gun - s.PENCERE[0]).days

    def sure(*a):
        return _sure(g, lokasyon, *a)

    # tur 0 (O-B, dusme 300): vardiya 360'ta baslar; iki sabahcidan no'su kucuk olan (P0).
    # Tur 1 de 360'ta baslar: ayni anda baslayanlar birbirini sayar -> aktif 2 (R9)
    r0 = t.loc[(gun, 0)]
    assert r0.toplayici_id == "P0" and r0.bas_dk == 360
    b0 = 360 + sure(plan.iloc[[0]], d0, 0, 360, 360, 2)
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


def test_zincir_tek_toplayici(lokasyon):
    """`zincir` ile M-A'nin iki turu ayni toplayicida arka arkaya (R7)."""
    from perakende_veri.lojistik.depo import tur_yurume_m

    gun, tb = _ornek_tablolar(lokasyon)
    st = tb["toplama_satiri"]
    plan = pd.DataFrame({
        "tarih": [gun] * 4, "tur_no": [0, 1, 1, 2], "sira": [1, 1, 2, 1],
        "emir_id": ["O-B", "M-A", "M-A", "M-A"], "urun_id": ["U1", "U1", "U2", "U3"],
        "adet": [1, 4, 2, 1],
        "lokasyon_id": [st.lokasyon_id[3], st.lokasyon_id[0], st.lokasyon_id[1], st.lokasyon_id[2]],
        "zincir": ["O-B", "M-A", "M-A", "M-A"],
    })
    g = gizli_gercek(0)
    o = toplama_olc_cekirdek(plan, _yalniz(tb, ["M-A", "O-B"]), g, gunler=[gun])
    t = o.tur.set_index("tur_no")
    assert t.toplayici_id[0] == "P0" and t.toplayici_id[1] == "P1" and t.toplayici_id[2] == "P1"
    assert t.bas_dk[2] == pytest.approx(t.bit_dk[1])
    # tur 2'nin suresi gizli cagrilarla elle: P1, vardiya ici dakika, aktif sayisi
    loc = lokasyon.set_index("lokasyon_id")
    d0 = (gun - s.PENCERE[0]).days
    b = t.bas_dk[2]
    h = g.toplayici_hizi(np.array([d0]), np.array([1]), np.array([int(b - 360)]))[0]
    lk = st.lokasyon_id[2]
    ara = g.arama_sn(np.array([loc.seviye[lk]]), np.array([d0]), np.array([loc.lokasyon_no[lk]]))[0]
    # R9: aktif = baslangici kapsayan butun turlar (kendisi dahil), cikan tablodan
    aktif = int(((t.bas_dk <= b) & (b < t.bit_dk)).sum())
    assert t.aktif_toplayici[2] == aktif
    sn = tur_yurume_m([lk], lokasyon) / (s.YURUME_HIZI * h) + ara + 1 * s.ADET_ALMA_SN / h
    assert t.bit_dk[2] == pytest.approx(b + sn / g.sikisiklik_carpani(np.array([aktif]))[0] / 60)


def test_sonraki_zincir_onceki_zincirin_turunu_kapsar(lokasyon):
    """R9: M-A zinciri (tur 0, 1) P0'da, M-B zinciri (tur 2, uzun) P1'de, ikisi 360'ta.
    Tur 1 baslarken tur 2 suruyor: tur 1, zincirinden sonra atanan tur 2'yi sayar
    (nedensel atama sayisi 1 verirdi)."""
    gun = pd.Timestamp("2024-03-05")
    d0 = (gun - s.PENCERE[0]).days
    lok = lokasyon[lokasyon.bolge == "toplama"].lokasyon_id.to_numpy()
    satir = pd.DataFrame({"emir_id": ["M-A", "M-A", "M-B"], "urun_id": ["U1", "U2", "U3"],
                          "adet": [1, 1, 300], "lokasyon_id": [lok[0], lok[300], lok[900]]})
    tb = {
        "toplama_emri": pd.DataFrame({"emir_id": ["M-A", "M-B"], "tip": "magaza",
                                      "hedef": ["M01", "M02"], "tarih": gun, "dusme_dk": 360,
                                      "kesim_dk": 1080}),
        "toplama_satiri": satir, "depo_lokasyon": lokasyon,
        "urun_fizik": pd.DataFrame({"urun_id": ["U1", "U2", "U3"], "hacim_dm3": 0.1}),
        "toplayici": pd.DataFrame({"toplayici_id": ["P0", "P1"], "toplayici_no": [0, 1]}),
        "vardiya": pd.DataFrame({"haftanin_gunu": range(7), "vardiya": "sabah", "bas_dk": 360,
                                 "bit_dk": 840, "kisi": 2}),
    }
    plan = satir.assign(tarih=gun, tur_no=[0, 1, 2], sira=1, zincir=satir.emir_id)
    g = gizli_gercek(0)
    t = toplama_olc_cekirdek(plan, tb, g).tur.set_index("tur_no")
    assert list(t.toplayici_id) == ["P0", "P0", "P1"]
    # 360'ta tur 0 ve tur 2 birlikte baslar: ikisi de aktif 2
    b0 = 360 + _sure(g, lokasyon, satir.iloc[[0]], d0, 0, 360, 360, 2)
    b2 = 360 + _sure(g, lokasyon, satir.iloc[[2]], d0, 1, 360, 360, 2)
    assert t.bit_dk[0] == pytest.approx(b0) and t.bit_dk[2] == pytest.approx(b2)
    assert b0 < b2  # tur 1 baslarken tur 2 suruyor
    assert t.bas_dk[1] == pytest.approx(b0)
    b1 = b0 + _sure(g, lokasyon, satir.iloc[[1]], d0, 0, b0, 360, 2)
    assert t.bit_dk[1] == pytest.approx(b1)
    assert list(t.aktif_toplayici) == [2, 2, 2]


def test_zincir_dogrulama(lokasyon):
    gun, tb = _ornek_tablolar(lokasyon)
    st = tb["toplama_satiri"]
    tb = _yalniz(tb, ["M-A", "O-B", "O-C"])
    taban = pd.DataFrame({
        "tarih": [gun] * 4 + [gun + BIR_GUN], "tur_no": [0, 1, 1, 2, 0], "sira": [1, 1, 2, 1, 1],
        "emir_id": ["O-B", "M-A", "M-A", "M-A", "O-C"], "urun_id": ["U1", "U1", "U2", "U3", "U4"],
        "adet": [1, 4, 2, 1, 3],
        "lokasyon_id": [st.lokasyon_id[3], st.lokasyon_id[0], st.lokasyon_id[1],
                        st.lokasyon_id[2], st.lokasyon_id[4]],
    })
    x = taban.assign(zincir=["Z1", "Z2", "Z2", "Z2", "Z1"])  # ayni zincir iki gunde
    with pytest.raises(ValueError, match="zincir.*tarih"):
        toplama_olc_cekirdek(x, tb, gizli_gercek(0))
    x = taban.assign(zincir=["Z1", "Z2", "Z3", "Z2", "Z4"])  # bir turda iki zincir
    with pytest.raises(ValueError, match="zincir.*tur"):
        toplama_olc_cekirdek(x, tb, gizli_gercek(0))
    x = taban.assign(zincir=["Z1", None, "Z2", "Z2", "Z4"])
    with pytest.raises(ValueError, match="bos"):
        toplama_olc_cekirdek(x, tb, gizli_gercek(0))


def _iki_vardiya_tek_kisi(lokasyon, n_emir=2, dusme=1000):
    """Sabahci P0 (360-840) ve aksamci P1 (840-1320); `n_emir` online emir `dusme`de."""
    gun = pd.Timestamp("2024-03-05")
    lok = lokasyon[lokasyon.bolge == "toplama"].lokasyon_id.to_numpy()
    ids = [f"O-{i}" for i in range(n_emir)]
    urun = [f"U{i}" for i in range(n_emir)]  # emir basina kendi gozunde bir urun
    tb = {
        "toplama_emri": pd.DataFrame({"emir_id": ids, "tip": "online", "hedef": "ONL",
                                      "tarih": gun, "dusme_dk": dusme, "kesim_dk": 960 + 1440}),
        "toplama_satiri": pd.DataFrame({"emir_id": ids, "urun_id": urun, "adet": 1,
                                        "lokasyon_id": [lok[(50 * i) % len(lok)] for i in range(n_emir)]}),
        "depo_lokasyon": lokasyon,
        "urun_fizik": pd.DataFrame({"urun_id": urun, "hacim_dm3": 2.0}),
        "toplayici": pd.DataFrame({"toplayici_id": ["P0", "P1"], "toplayici_no": [0, 1]}),
        "vardiya": pd.DataFrame({"haftanin_gunu": list(range(7)) * 2,
                                 "vardiya": ["sabah"] * 7 + ["aksam"] * 7,
                                 "bas_dk": [360] * 7 + [840] * 7,
                                 "bit_dk": [840] * 7 + [1320] * 7, "kisi": 1}),
    }
    plan = pd.DataFrame({"tarih": gun, "tur_no": range(n_emir), "sira": 1, "emir_id": ids,
                         "urun_id": urun, "adet": 1, "lokasyon_id": tb["toplama_satiri"].lokasyon_id})
    return plan, tb


def test_mesai_yedegi_son_vardiya_ekibi(lokasyon):
    """R8: vardiyasi bitmis sabahci (840'tan beri bos) birikmeyi almaz; yedek son biten
    vardiyanin ekibidir ve yedek tur toplayicinin bosalmasini bekler (monoton)."""
    plan, tb = _iki_vardiya_tek_kisi(lokasyon, n_emir=2, dusme=1000)
    for yol in range(5):
        o = toplama_olc_cekirdek(plan, tb, gizli_gercek(yol))
        t = o.tur.sort_values("tur_no")
        assert (t.toplayici_id == "P1").all()
        assert t.bas_dk.iloc[1] == pytest.approx(t.bit_dk.iloc[0])
    # cok tur: aksamci 1320'yi asar; sabahci yine hic kullanilmaz, bitisler artar
    plan, tb = _iki_vardiya_tek_kisi(lokasyon, n_emir=400, dusme=1000)
    o = toplama_olc_cekirdek(plan, tb, gizli_gercek(0))
    t = o.tur.sort_values("tur_no")
    assert (t.toplayici_id == "P1").all()
    assert (np.diff(t.bit_dk.to_numpy()) > 0).all()
    assert t.bit_dk.iloc[-1] > 1320
    assert o.ozet["mesai_disi_tur"] == (t.bas_dk >= 1320).sum() > 0
    assert o.ozet["yedek_tur"] == o.ozet["mesai_disi_tur"]


def test_araba_asimi_hata(lokasyon):
    gun, tb = _ornek_tablolar(lokasyon)
    st = tb["toplama_satiri"]
    tb = _yalniz(tb, ["M-A"])
    tb["urun_fizik"] = tb["urun_fizik"].assign(hacim_dm3=[300.0, 3.0, 1.5, 9.0])  # U1 x 4 = 1200
    iki = pd.DataFrame({
        "tarih": [gun] * 3, "tur_no": [0, 0, 1], "sira": [1, 2, 1],
        "emir_id": ["M-A"] * 3, "urun_id": ["U1", "U2", "U3"], "adet": [4, 2, 1],
        "lokasyon_id": [st.lokasyon_id[0], st.lokasyon_id[1], st.lokasyon_id[2]],
    })
    with pytest.raises(ValueError, match="araba"):
        toplama_olc_cekirdek(iki, tb, gizli_gercek(0))
    tek = iki.assign(tur_no=[0, 1, 1], sira=[1, 1, 2])  # arabayi asan satir tek basina
    toplama_olc_cekirdek(tek, tb, gizli_gercek(0))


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
    tutar ve magaza satir hizi spec §7 bandindadir (Gorev 8 duzeltme turu 2: %4,0 / %0,7 / 65)."""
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

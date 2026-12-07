import numpy as np
import pandas as pd
import pytest

from perakende_veri.lojistik import sabitler as s
from perakende_veri.lojistik.gizli import gizli_gercek
from perakende_veri.lojistik.rota import (
    lumoda_rota_plani,
    rota_olc_cekirdek,
    surus_suresi,
)
from perakende_veri.lojistik.tasima import arac_tipi_tablosu, parsiyel_tl

GUN = pd.Timestamp("2024-03-04")  # bir pazartesi dalgasi
TIPLER = ("kamyonet", "kamyon", "tir")


@pytest.fixture(scope="module")
def plan_gun(teslimat_kucuk, girdi_kucuk, mesafe_kucuk, magaza_teslim_kucuk):
    return lumoda_rota_plani(teslimat_kucuk, girdi_kucuk.magaza, mesafe_kucuk,
                             magaza_teslim_kucuk, gunler=[GUN])


@pytest.fixture(scope="module")
def sehir(girdi_kucuk):
    return girdi_kucuk.magaza.set_index("magaza_id").sehir


def _olc(plan, tablolar, yol=0):
    return rota_olc_cekirdek(plan, tablolar, gizli_gercek(yol))


def _yuk(plan, teslimat):
    """Plan satirina pay x (palet, hacim, agirlik) ekler."""
    p = plan.merge(teslimat[["teslimat_id", "hedef", "palet", "hacim_dm3", "agirlik_kg"]],
                   on="teslimat_id")
    pay = p["pay"] if "pay" in p else 1.0
    for c in ("palet", "hacim_dm3", "agirlik_kg"):
        p[c] = p[c] * pay
    return p


def test_surus_suresi_molalari():
    k = s.SURUCU_KURALI
    d = surus_suresi(np.array([0, 100, 270, 271, 540, 541, 600]), k)
    # 270'te 45 dk mola; 540'ta (surus surerse) 660 dk dinlenme
    np.testing.assert_allclose(d, [0, 100, 270, 316, 585, 1246, 1305])


@pytest.mark.veri
def test_lumoda_kurali(plan_lumoda_kucuk, teslimat_kucuk, magaza_teslim_kucuk, sehir):
    p = plan_lumoda_kucuk
    t = teslimat_kucuk
    # her teslimat tam bir kez (bolunenler paylariyla)
    pay = p.groupby("teslimat_id")["pay"].sum()
    assert set(pay.index) == set(t.teslimat_id)
    np.testing.assert_allclose(pay.to_numpy(), 1.0)
    p = _yuk(p, t)
    p["sehir"] = p.hedef.map(sehir)
    # Erzurum parsiyel; Istanbul ve Ankara rotali
    par = p[p.arac_tipi == "parsiyel"]
    assert set(par.sehir) == {"Erzurum"}
    assert (par.rota_no == -1).all() and (par.sira == 0).all() and par.cikis_dk.isna().all()
    rot = p[p.arac_tipi != "parsiyel"]
    assert set(rot.sehir) == {"İstanbul", "Ankara"}
    assert (rot.kaynak == "DEPO").all()
    g = rot.sort_values(["tarih", "rota_no", "sira"]).groupby(["tarih", "rota_no"], sort=True)
    # bir rota tek sehirden, sira magaza_id artan, cikis ilk satirda
    assert (g.sehir.nunique() == 1).all()
    assert g.hedef.apply(lambda h: h.is_monotonic_increasing).all()
    assert g.sira.apply(lambda x: list(x) == list(range(1, len(x) + 1))).all()
    assert g.cikis_dk.apply(lambda c: pd.notna(c.iloc[0])).all()
    assert (g.cikis_dk.first() >= s.DEPO_HAZIR_DK).all()
    # en kucuk uygun tip; magazanin max_arac_tipi sinirina uyar
    a = arac_tipi_tablosu().set_index("arac_tipi")
    sira_no = {x: i for i, x in enumerate(TIPLER)}
    yuk = g.agg(palet=("palet", "sum"), hacim=("hacim_dm3", "sum"),
                agirlik=("agirlik_kg", "sum"), tip=("arac_tipi", "first"))

    def sigar(tip, r):
        return (r.palet <= a.palet[tip] + 1e-9 and r.hacim <= a.hacim_m3[tip] * 1000 + 1e-6
                and r.agirlik <= a.agirlik_kg[tip] + 1e-6)

    for _, r in yuk.iterrows():
        assert sigar(r.tip, r)
        if r.tip != "kamyonet":
            assert not sigar(TIPLER[sira_no[r.tip] - 1], r)
    ust = magaza_teslim_kucuk.set_index("magaza_id").max_arac_tipi.map(sira_no)
    rot_ust = rot.assign(u=rot.hedef.map(ust)).groupby(["tarih", "rota_no"]).u.min()
    assert (yuk.tip.map(sira_no) <= rot_ust.reindex(yuk.index)).all()


@pytest.mark.veri
def test_lumoda_sigmayinca_kapanir(plan_lumoda_kucuk, teslimat_kucuk, magaza_teslim_kucuk, sehir):
    """Ayni (gun, sehir) icinde ardisik iki rota: sonrakinin ilk parcasi oncekine sigmaz."""
    a = arac_tipi_tablosu().set_index("arac_tipi")
    ust = magaza_teslim_kucuk.set_index("magaza_id").max_arac_tipi
    sira_no = {x: i for i, x in enumerate(TIPLER)}
    p = _yuk(plan_lumoda_kucuk[plan_lumoda_kucuk.arac_tipi != "parsiyel"], teslimat_kucuk)
    p["sehir"] = p.hedef.map(sehir)
    p = p.sort_values(["tarih", "rota_no", "sira"])
    for (_, _), d in p.groupby(["tarih", "sehir"]):
        rotalar = [r for _, r in d.groupby("rota_no", sort=True)]
        for onceki, sonraki in zip(rotalar, rotalar[1:]):
            ilk = sonraki.iloc[0]
            tip = min([*onceki.hedef.map(ust), ust[ilk.hedef]], key=sira_no.get)
            sigar = (onceki.palet.sum() + ilk.palet <= a.palet[tip] + 1e-9
                     and onceki.hacim_dm3.sum() + ilk.hacim_dm3 <= a.hacim_m3[tip] * 1000 + 1e-6
                     and onceki.agirlik_kg.sum() + ilk.agirlik_kg <= a.agirlik_kg[tip] + 1e-6)
            assert not sigar


@pytest.mark.veri
def test_lumoda_kalkisi(olcum_lumoda_yol0_kucuk, teslimat_kucuk):
    d = olcum_lumoda_yol0_kucuk.durak
    sef = olcum_lumoda_yol0_kucuk.sefer
    ilk = d[d.sira == 1].merge(teslimat_kucuk[["teslimat_id", "tarih", "varis_tarihi"]])
    ilk = ilk.merge(sef[["tarih", "rota_no", "cikis_dk"]], on=["tarih", "rota_no"])
    hedef = (ilk.varis_tarihi - ilk.tarih).dt.days * 1440 + s.LUMODA_ILK_VARIS_DK
    serbest = ilk.cikis_dk > s.DEPO_HAZIR_DK
    assert serbest.all()  # yayimlanan transitte DEPO hazir saati baglamaz
    fark = hedef[serbest] - ilk.planlanan_varis_dk[serbest]
    assert ((fark >= 0) & (fark < 1)).all()


@pytest.mark.veri
def test_yol0_lumoda_yayimlanan_gunde(olcum_lumoda_yol0_kucuk, teslimat_kucuk):
    o = olcum_lumoda_yol0_kucuk
    assert o.ozet["gun_kayan"] == 0
    d = o.durak.merge(teslimat_kucuk[["teslimat_id", "varis_tarihi"]], on="teslimat_id")
    assert (d.varis_gunu == d.varis_tarihi).all()
    assert not d.gun_kaymasi.any()
    rotali = teslimat_kucuk.teslimat_id[~teslimat_kucuk.teslimat_id.isin(o.parsiyel.teslimat_id)]
    assert set(d.teslimat_id) == set(rotali)


@pytest.mark.veri
def test_ozet_ve_tl(olcum_lumoda_yol0_kucuk, tablolar_rota_kucuk):
    o = olcum_lumoda_yol0_kucuk
    sef = o.sefer
    a = tablolar_rota_kucuk["arac_tipi"].set_index("arac_tipi")
    prim = np.where(sef.kiralik, s.KIRALIK_PRIM, 1.0)
    tl = (sef.arac_tipi.map(a.sefer_tl) * prim + sef.km * sef.arac_tipi.map(a.km_tl)
          + sef.sure_dk / 60 * sef.arac_tipi.map(a.surucu_saat_tl))
    np.testing.assert_allclose(sef.tl, tl)
    # sure = surus + mola + dinlenme + bekleme + bosaltma
    np.testing.assert_allclose(
        sef.sure_dk, sef.surus_dk + sef.mola_dk + sef.dinlenme_dk + sef.bekleme_dk + sef.bosaltma_dk)
    # kiralik: (gun, tip) basina oz filoyu asan rotalar, rota_no sirasiyla
    for (_, tip), g in sef.sort_values("rota_no").groupby(["tarih", "arac_tipi"]):
        oz = s.OZ_FILO[tip]
        assert list(g.kiralik) == [i >= oz for i in range(len(g))]
    oz = o.ozet
    assert oz["tl"] == pytest.approx(sef.tl.sum() + o.parsiyel.tl.sum())
    assert oz["tl_parsiyel"] == pytest.approx(o.parsiyel.tl.sum())
    assert oz["km"] == pytest.approx(sef.km.sum())
    assert oz["kapasite_ihlali"] == 0 and oz["surucu_ihlali"] == 0
    assert 0 < oz["zamaninda_pay"] <= 1 and 0 < oz["hacim_dolulugu"] <= 1
    assert oz["parsiyel_teslimat"] == len(o.parsiyel)
    # parsiyel bedel tarifeden
    np.testing.assert_allclose(o.parsiyel.tl, parsiyel_tl(o.parsiyel.palet, o.parsiyel.km))
    assert (o.parsiyel.km > s.PARSIYEL_ESIK_KM).all()


@pytest.mark.veri
def test_gece_yarisi_kaymasi_sayilir(plan_gun, tablolar_rota_kucuk, teslimat_kucuk, sehir):
    p = plan_gun.copy()
    hedef = p.teslimat_id.map(teslimat_kucuk.set_index("teslimat_id").hedef)
    ist = hedef.map(sehir) == "İstanbul"
    # Istanbul (1 gun transit): teslim gunu 23:00'te cikis -> varis ertesi gune duser
    p.loc[ist & p.cikis_dk.notna(), "cikis_dk"] = 1440 + 23 * 60
    o = _olc(p, tablolar_rota_kucuk)
    assert o.ozet["gun_kayan"] > 0
    d = o.durak.merge(teslimat_kucuk[["teslimat_id", "varis_tarihi"]], on="teslimat_id")
    kayan = d[d.gun_kaymasi]
    assert len(kayan) and (kayan.varis_gunu > kayan.varis_tarihi).all()
    assert not kayan.zamaninda.any()


@pytest.mark.veri
def test_eksik_ve_tekrar_hata(plan_gun, tablolar_rota_kucuk):
    with pytest.raises(ValueError, match="eksik"):
        _olc(plan_gun.iloc[1:], tablolar_rota_kucuk)
    with pytest.raises(ValueError, match="tekrar"):
        _olc(pd.concat([plan_gun, plan_gun.iloc[:1]]), tablolar_rota_kucuk)
    with pytest.raises(ValueError, match="bos"):
        _olc(plan_gun.iloc[:0], tablolar_rota_kucuk)
    erken = plan_gun.copy()
    i = erken.index[erken.cikis_dk.notna()][0]
    erken.loc[i, "cikis_dk"] = s.DEPO_HAZIR_DK - 1
    with pytest.raises(ValueError, match="DEPO"):
        _olc(erken, tablolar_rota_kucuk)
    tip = plan_gun.copy()
    tip.loc[i, "arac_tipi"] = "minibus"
    with pytest.raises(ValueError, match="arac_tipi"):
        _olc(tip, tablolar_rota_kucuk)
    gun = plan_gun.copy()
    gun["tarih"] = gun.tarih.where(gun.index != i, GUN + np.timedelta64(1, "D"))
    with pytest.raises(ValueError, match="tarih"):
        _olc(gun, tablolar_rota_kucuk)


@pytest.mark.veri
def test_bos_ve_kesirli_rota_no_sira_hata(plan_gun, tablolar_rota_kucuk):
    """NaN `sira` sessizce sona dizilmez, NaN `rota_no` anlasilmaz bir hatayla cokmez:
    ikisi de acik iletiyle reddedilir; kesirli deger de."""
    i = plan_gun.index[plan_gun.arac_tipi != "parsiyel"][0]
    for c in ("rota_no", "sira"):
        x = plan_gun.astype({c: float})
        x.loc[i, c] = np.nan
        with pytest.raises(ValueError, match="bos deger"):
            _olc(x, tablolar_rota_kucuk)
        x.loc[i, c] = 1.5
        with pytest.raises(ValueError, match="tamsayi"):
            _olc(x, tablolar_rota_kucuk)


# --- Elle hesaplanan zaman cizelgesi ------------------------------------------
class _Birler:
    """Butun gizli carpanlari 1 olan gizli gercek: cizelge elle izlenebilir."""

    def trafik_carpani(self, gun, kalkis_dk, kaynak_no, hedef_no, bolge):
        return np.ones(np.shape(np.atleast_1d(hedef_no)))

    def bosaltma_carpani(self, gun, magaza_no):
        return np.ones(np.shape(np.atleast_1d(magaza_no)))


def _elle_tablolar():
    """DEPO ve dort magaza; uc kamyon rotasi icin yalniz kullanilan bacaklar."""
    from perakende_veri.lojistik import tasima

    gun = GUN
    ertesi = pd.Timestamp("2024-03-05")
    dugum = pd.DataFrame({"dugum_id": ["DEPO", "M1", "M2", "M3", "M4"], "dugum_no": range(5),
                          "bolge": ["Marmara"] * 5})
    mesafe = pd.DataFrame(
        [("DEPO", "M1", 400.0, 300.0), ("M1", "M2", 350.0, 300.0), ("M2", "DEPO", 120.0, 100.0),
         ("DEPO", "M3", 150.0, 120.0), ("M3", "DEPO", 150.0, 600.0),
         ("DEPO", "M4", 500.0, 400.0), ("M4", "DEPO", 500.0, 400.0)],
        columns=["kaynak", "hedef", "km", "plan_dk"])
    magaza_teslim = pd.DataFrame({
        "magaza_id": ["M1", "M2", "M3", "M4"], "max_arac_tipi": ["tir"] * 4,
        "pencere_bas_dk": [360, 360, 600, 360], "pencere_bit_dk": [600, 600, 720, 600],
        "bosaltma_sabit_dk": [20.0, 15.0, 10.0, 10.0], "bosaltma_palet_dk": [5.0] * 4})
    teslimat = pd.DataFrame({
        "teslimat_id": ["T1", "T2", "T3", "T4"], "tarih": [gun] * 4,
        "hedef": ["M1", "M2", "M3", "M4"], "palet": [2, 3, 1, 1],
        "hacim_dm3": [1000.0] * 4, "agirlik_kg": [100.0] * 4,
        "varis_tarihi": [ertesi, ertesi, ertesi, gun]})
    tablolar = {"teslimat": teslimat, "dugum": dugum, "mesafe": mesafe,
                "magaza_teslim": magaza_teslim, "arac_tipi": tasima.arac_tipi_tablosu(),
                "filo": tasima.filo_tablosu(), "surucu_kurali": tasima.surucu_kurali_tablosu(),
                "parsiyel_tarife": tasima.parsiyel_tarife_tablosu()}
    plan = pd.DataFrame({
        "tarih": [gun] * 4, "rota_no": [0, 0, 1, 2], "kaynak": ["DEPO"] * 4,
        "arac_tipi": ["kamyon"] * 4, "cikis_dk": [1080.0, np.nan, 1080.0, 1080.0],
        "sira": [1, 2, 1, 1], "teslimat_id": ["T1", "T2", "T3", "T4"]})
    return plan, tablolar


def test_elle_hesap_cizelge():
    """Uc rota, butun carpanlar 1, kamyon (hiz 1), kural 270/45, 540/660. Hepsi 1080'de cikar.

    Rota 0: DEPO -300-> M1 -300-> M2 -100-> DEPO.
      270 surus (1350), 45 mola (1395), 30 surus: M1'e 1425. Hedef gun ertesi gun ->
      1440+360 = 1800'e kadar 375 bekler (>= 45: mola sayilir, kes = 0). Bosaltma 20+2x5 = 30
      (1830). M1->M2: gunluk surus 300 iken 240 surer (2070, gunluk 540) -> 660 dinlenme
      (2730) -> 60 surus: M2'ye 2790 (ertesi gun 1350 dk). Pencere 360-600 gecmis:
      bekleme yok, pencere ihlali, gun kaymasi yok. Bosaltma 15+3x5 = 30 (2820), donus 100
      (2920).
    Rota 1: DEPO -120-> M3 -600-> DEPO.
      M3'e 1200; hedef ertesi gun pencere basi 600 -> 2040'a kadar 840 bekler (>= 660:
      dinlenme sayilir, gunluk surus sifirlanir). Bosaltma 10+5 = 15 (2055). Donus 600:
      270 (2325), mola (2370), 270 (2640, gunluk 540), dinlenme (3300), 60: 3360.
    Rota 2: DEPO -400-> M4 -400-> DEPO, hedef gun ayni gun.
      270 (1350), mola (1395), 130: 1525 (ertesi gun 85 dk). Ertesi gunun pencere basina
      (1800) kadar 275 bekler; teslim gunu hedef gunden sonra: gun kaymasi, pencere
      ihlali yok. Bosaltma 15 (1815). Donus: gunluk surus 400 iken 140 (1955) ->
      dinlenme (2615) -> 260: 2875.
    """
    plan, tablolar = _elle_tablolar()
    o = rota_olc_cekirdek(plan, tablolar, _Birler())
    d = o.durak.set_index("teslimat_id")
    assert d.gerceklesen_varis_dk.to_dict() == pytest.approx(
        {"T1": 1425, "T2": 2790, "T3": 1200, "T4": 1525})
    # planlanan cizelge ayni algoritma, butun carpanlar 1: ayni sayilar
    assert d.planlanan_varis_dk.to_dict() == pytest.approx(d.gerceklesen_varis_dk.to_dict())
    assert d.teslim_dk.to_dict() == pytest.approx({"T1": 1800, "T2": 2790, "T3": 2040, "T4": 1800})
    assert d.bekleme_dk.to_dict() == pytest.approx({"T1": 375, "T2": 0, "T3": 840, "T4": 275})
    assert d.bosaltma_dk.to_dict() == pytest.approx({"T1": 30, "T2": 30, "T3": 15, "T4": 15})
    assert d.pencere_ihlali.to_dict() == {"T1": False, "T2": True, "T3": False, "T4": False}
    assert d.gun_kaymasi.to_dict() == {"T1": False, "T2": False, "T3": False, "T4": True}
    assert (d.varis_gunu == pd.Timestamp("2024-03-05")).all()

    f = o.sefer.set_index("rota_no")
    beklenen = {  # surus, mola, dinlenme, bekleme, bosaltma, donus, km
        0: (700, 45, 660, 375, 60, 2920, 870),
        1: (720, 45, 660, 840, 15, 3360, 300),
        2: (800, 45, 660, 275, 15, 2875, 1000),
    }
    for r, (sur, mol, din, bek, bos, don, km) in beklenen.items():
        x = f.loc[r]
        assert (x.surus_dk, x.mola_dk, x.dinlenme_dk, x.bekleme_dk, x.bosaltma_dk) == \
            pytest.approx((sur, mol, din, bek, bos)), r
        assert x.donus_dk == pytest.approx(don) and x.km == pytest.approx(km), r
        # sure, kalemlerinin toplamidir
        assert x.sure_dk == pytest.approx(don - 1080) == pytest.approx(sur + mol + din + bek + bos)
        assert not x.kiralik  # DEPO'nun 12 oz kamyonu var
        assert x.tl == pytest.approx(700 + km * 17 + (don - 1080) / 60 * 300), r
    assert o.ozet["teslimat"] == 4 and o.ozet["pencere_ihlali"] == 1
    assert o.ozet["gun_kayan"] == 1 and o.ozet["zamaninda_pay"] == pytest.approx(0.5)


@pytest.mark.veri
def test_ayni_plan_ayni_sonuc(plan_gun, tablolar_rota_kucuk):
    a, b = _olc(plan_gun, tablolar_rota_kucuk), _olc(plan_gun, tablolar_rota_kucuk)
    pd.testing.assert_frame_equal(a.sefer, b.sefer)
    pd.testing.assert_frame_equal(a.durak, b.durak)
    pd.testing.assert_frame_equal(a.parsiyel, b.parsiyel)
    assert a.ozet == b.ozet


@pytest.mark.veri
def test_ortak_rastgele_sayi(plan_gun, tablolar_rota_kucuk, teslimat_kucuk, sehir):
    """Ankara rotalari degisince Istanbul duraklari birebir ayni kalir (Review Focus 3)."""
    hedef = plan_gun.teslimat_id.map(teslimat_kucuk.set_index("teslimat_id").hedef)
    ank = hedef.map(sehir) == "Ankara"
    b = plan_gun.copy()
    b.loc[ank & b.cikis_dk.notna(), "cikis_dk"] += 90
    da, db = _olc(plan_gun, tablolar_rota_kucuk).durak, _olc(b, tablolar_rota_kucuk).durak
    ist = da.hedef.map(sehir) == "İstanbul"
    pd.testing.assert_frame_equal(da[ist].reset_index(drop=True), db[ist].reset_index(drop=True))
    assert not da[~ist].gerceklesen_varis_dk.equals(db[~ist].gerceklesen_varis_dk)


@pytest.mark.veri
def test_bolunen_rota_zamaninda(plan_lumoda_kucuk, olcum_lumoda_yol0_kucuk, tablolar_rota_kucuk,
                                sehir):
    d = olcum_lumoda_yol0_kucuk.durak
    d = d[d.hedef.map(sehir) == "İstanbul"].copy()
    n = d.groupby(["tarih", "rota_no"]).sira.transform("max")
    ikinci = d[d.sira > n // 2]
    ihlal = ikinci.groupby(["tarih", "rota_no"]).pencere_ihlali.sum()
    uzunluk = d.groupby(["tarih", "rota_no"]).sira.max()
    aday = uzunluk[ihlal.reindex(uzunluk.index, fill_value=0) > 0]
    tarih, rota_no = aday.sort_values(ascending=False, kind="stable").index[0]
    gun = plan_lumoda_kucuk[plan_lumoda_kucuk.tarih == tarih].copy()
    once = _olc(gun, tablolar_rota_kucuk)
    rota = (gun.rota_no == rota_no)
    yarim = uzunluk[(tarih, rota_no)] // 2
    ikinci_yari = rota & (gun.sira > yarim)
    cikis = gun.loc[rota & (gun.sira == 1), "cikis_dk"].iloc[0]
    gun.loc[ikinci_yari, "rota_no"] = gun.rota_no.max() + 1
    gun.loc[ikinci_yari, "sira"] -= yarim
    gun.loc[ikinci_yari & (gun.sira == 1), "cikis_dk"] = cikis
    sonra = _olc(gun, tablolar_rota_kucuk)
    kimlik = set(gun.loc[rota | ikinci_yari, "teslimat_id"])
    i0 = once.durak[once.durak.teslimat_id.isin(kimlik)].pencere_ihlali.sum()
    i1 = sonra.durak[sonra.durak.teslimat_id.isin(kimlik)].pencere_ihlali.sum()
    assert i1 < i0
    assert sonra.ozet["kapasite_ihlali"] == 0


@pytest.mark.veri
def test_kapasite_ihlali_sayilir(plan_gun, tablolar_rota_kucuk, teslimat_kucuk, sehir):
    p = plan_gun.copy()
    hedef = p.teslimat_id.map(teslimat_kucuk.set_index("teslimat_id").hedef)
    ist = (hedef.map(sehir) == "İstanbul") & (p.arac_tipi != "parsiyel")
    cikis = p.loc[ist, "cikis_dk"].dropna().min()
    # butun Istanbul teslimatlari tek kamyonete (bolunmus teslimatlar birlesir)
    tek = (p[ist].assign(hedef=hedef[ist]).groupby("teslimat_id", as_index=False)
           .agg(tarih=("tarih", "first"), hedef=("hedef", "first"))
           .sort_values("hedef"))
    tek = pd.DataFrame({
        "tarih": tek.tarih, "rota_no": 1000, "kaynak": "DEPO", "arac_tipi": "kamyonet",
        "cikis_dk": np.nan, "sira": np.arange(1, len(tek) + 1), "teslimat_id": tek.teslimat_id,
        "pay": 1.0,
    })
    tek.iloc[0, tek.columns.get_loc("cikis_dk")] = cikis
    yeni = pd.concat([p[~ist], tek], ignore_index=True)
    o = _olc(yeni, tablolar_rota_kucuk)
    assert o.ozet["kapasite_ihlali"] == 1
    assert o.sefer.set_index("rota_no").kapasite_ihlali[1000]


@pytest.mark.veri
def test_hedef_varis_verilir(plan_gun, tablolar_rota_kucuk, teslimat_kucuk):
    """Hedef gun bir gun sonraya alininca kayma olmaz, arac erken varip bekler."""
    hedef = teslimat_kucuk.set_index("teslimat_id").varis_tarihi + np.timedelta64(1, "D")
    a = _olc(plan_gun, tablolar_rota_kucuk)
    b = rota_olc_cekirdek(plan_gun, tablolar_rota_kucuk, gizli_gercek(0), hedef_varis=hedef)
    assert b.ozet["gun_kayan"] == 0
    assert b.sefer.bekleme_dk.sum() > a.sefer.bekleme_dk.sum() + 1000
    d = b.durak.merge(teslimat_kucuk[["teslimat_id", "varis_tarihi"]], on="teslimat_id")
    assert (d.varis_gunu == d.varis_tarihi + np.timedelta64(1, "D")).all()


@pytest.mark.veri
@pytest.mark.yavas
def test_tam_yol0_lumoda_yayimlanan_gunde(girdi_tam, fizik_tam):
    from perakende_veri.lojistik import tasima
    from perakende_veri.lojistik.teslimat import teslimat_uret

    dugum = tasima.dugum_tablosu(girdi_tam.magaza)
    mesafe = tasima.mesafe_uret(dugum)
    mt = tasima.magaza_teslim_uret(girdi_tam.magaza)
    t, _ = teslimat_uret(girdi_tam, fizik_tam, mesafe)
    tab = {"teslimat": t, "dugum": dugum, "mesafe": mesafe, "magaza_teslim": mt,
           "arac_tipi": tasima.arac_tipi_tablosu(), "filo": tasima.filo_tablosu(),
           "surucu_kurali": tasima.surucu_kurali_tablosu(),
           "parsiyel_tarife": tasima.parsiyel_tarife_tablosu()}
    o = _olc(lumoda_rota_plani(t, girdi_tam.magaza, mesafe, mt), tab)
    print("TAM_ROTA_OZET", o.ozet)
    assert o.ozet["gun_kayan"] == 0 and o.ozet["kapasite_ihlali"] == 0
    d = o.durak.merge(t[["teslimat_id", "varis_tarihi"]], on="teslimat_id")
    assert (d.varis_gunu == d.varis_tarihi).all()

import math

import numpy as np
import pandas as pd
import pytest

from perakende_veri.lojistik import sabitler as s
from perakende_veri.lojistik.ag import (
    AKTARMA,
    DEPO_TURU,
    aday_tesis_tablosu,
    ag_olc_cekirdek,
    ana_hat_tarifesi_uret,
)
from perakende_veri.lojistik.gizli import MAX_DUGUM, gizli_gercek
from perakende_veri.lojistik.rota import surus_suresi
from perakende_veri.lojistik.tasima import (
    arac_tipi_tablosu,
    dugum_tablosu,
    mesafe_uret,
    transit_gun,
)
from perakende_veri.v4.sabitler import GEBZE_DEPO

IKI_HAFTA = pd.date_range("2024-03-04", "2024-03-17")  # pazartesi .. pazar


def _tesis_tl(o, tesis, sutun):
    return float(o.tesis.set_index("tesis_id").loc[tesis, sutun])


# ---------------------------------------------------------------------------
# Aday tesisler, dugum, ana hat (veri gerektirmez ya da KUCUK)
# ---------------------------------------------------------------------------


def test_aday_tesis_tablosu():
    a = aday_tesis_tablosu()
    assert list(a.columns) == [
        "tesis_id", "sehir", "bolge", "enlem", "boylam", "tur", "yillik_sabit_tl",
        "acilis_tl", "kapasite_palet_hafta", "el_degistirme_tl_palet",
    ]
    assert {"GEBZE", "ANKARA", "IZMIR", "ADANA"} <= set(a.tesis_id)
    a = a.set_index("tesis_id")
    assert set(a.tur) <= {DEPO_TURU, AKTARMA}
    assert a.tur["ANKARA"] == DEPO_TURU
    # Gebze mevcut tesis: acilis yok, koordinati v4 deposu
    assert a.acilis_tl["GEBZE"] == 0
    assert (a.enlem["GEBZE"], a.boylam["GEBZE"]) == GEBZE_DEPO
    aday = a.drop(index="GEBZE")
    assert (aday[["yillik_sabit_tl", "acilis_tl", "kapasite_palet_hafta",
                  "el_degistirme_tl_palet"]] > 0).all().all()
    assert set(a.bolge) <= set(s.KIVRIM)
    assert s.TESIS_OMRU_YIL > 0


@pytest.mark.veri
def test_aday_bolgesi_yayimlanan_magazayla_ayni(girdi_tam):
    """Magazasi olan sehirde tesisin bolgesi yayimlanan magaza tablosundakidir."""
    m = girdi_tam.magaza.query("magaza_id != 'ONL'")
    bolge = m.groupby("sehir").bolge.agg(lambda x: set(x))
    for r in aday_tesis_tablosu().itertuples():
        if r.sehir in bolge.index:
            assert bolge[r.sehir] == {r.bolge}, r.tesis_id


@pytest.mark.veri
def test_dugum_aday_tesisleri(girdi_kucuk, girdi_tam, dugum_kucuk, dugum_ag_kucuk):
    d = dugum_ag_kucuk
    # Gebze ayri dugum degildir (DEPO'dur); adaylar magazalardan sonra gelir
    assert "GEBZE" not in set(d.dugum_id)
    assert d.tail(3).dugum_id.tolist() == ["ANKARA", "IZMIR", "ADANA"]
    assert d.tail(3).tip.eq("aday").all()
    # mevcut dugumlerin numarasi degismez (gizli cekilis anahtarlari)
    pd.testing.assert_frame_equal(d.head(len(dugum_kucuk)), dugum_kucuk)
    tam = dugum_tablosu(girdi_tam.magaza, aday_tesis_tablosu())
    assert len(tam) <= MAX_DUGUM
    # aday kimligi var olan bir dugumle cakisamaz
    bozuk = aday_tesis_tablosu().assign(tesis_id=lambda x: x.tesis_id.replace({"ANKARA": "DEPO"}))
    with pytest.raises(ValueError, match="cakis"):
        dugum_tablosu(girdi_kucuk.magaza, bozuk)


@pytest.mark.veri
def test_ana_hat_tarifesi(mesafe_ag_kucuk):
    tir = arac_tipi_tablosu().set_index("arac_tipi").loc["tir"]
    t = ana_hat_tarifesi_uret(mesafe_ag_kucuk, arac_tipi_tablosu())
    assert list(t.columns) == ["tesis_id", "km", "tir_sefer_tl"]
    assert t.tesis_id.tolist() == ["ANKARA", "IZMIR", "ADANA"]
    m = mesafe_ag_kucuk.query("kaynak == 'DEPO'").set_index("hedef")
    np.testing.assert_allclose(t.km, m.km[t.tesis_id].to_numpy())
    # gidis-donus: sefer + 2 x km x km_tl + 2 x (surus + zorunlu mola) x saat ucreti
    surus = surus_suresi(m.plan_dk[t.tesis_id].to_numpy() / tir.hiz_carpani, s.SURUCU_KURALI)
    bek = tir.sefer_tl + 2 * t.km * tir.km_tl + 2 * surus / 60 * tir.surucu_saat_tl
    np.testing.assert_allclose(t.tir_sefer_tl, bek)
    assert t.sort_values("km").tir_sefer_tl.is_monotonic_increasing
    assert t.tir_sefer_tl.min() > 15_000 and t.tir_sefer_tl.max() < 100_000
    # aday dugumu olmayan mesafe: hata
    with pytest.raises(ValueError, match="aday"):
        ana_hat_tarifesi_uret(mesafe_ag_kucuk.query("hedef != 'ADANA' and kaynak != 'ADANA'"),
                              arac_tipi_tablosu())


# ---------------------------------------------------------------------------
# Dogrulama (kucuk yapay tablolar; veri gerektirmez)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def tablolar_yapay():
    magaza = pd.DataFrame({
        "magaza_id": ["M001", "M002"], "sehir": ["İstanbul", "Ankara"],
        "bolge": ["Marmara", "İç Anadolu"], "enlem": [41.0, 39.93], "boylam": [29.0, 32.86],
    })
    dugum = dugum_tablosu(magaza, aday_tesis_tablosu())
    return {"dugum": dugum, "mesafe": mesafe_uret(dugum), "aday_tesis": aday_tesis_tablosu()}


def test_atama_kapali_tesise_hata(tablolar_yapay):
    with pytest.raises(ValueError, match="acik olmayan"):
        ag_olc_cekirdek(["GEBZE"], tablolar_yapay, gizli_gercek(0), atama={"M002": "ANKARA"})


def test_bilinmeyen_tesis_hata(tablolar_yapay):
    with pytest.raises(ValueError, match="bilinmeyen tesis"):
        ag_olc_cekirdek(["GEBZE", "TOKAT"], tablolar_yapay, gizli_gercek(0))


def test_gebze_kapaliysa_hata(tablolar_yapay):
    with pytest.raises(ValueError, match="GEBZE"):
        ag_olc_cekirdek(["ANKARA"], tablolar_yapay, gizli_gercek(0))


def test_atama_bilinmeyen_magaza_hata(tablolar_yapay):
    with pytest.raises(ValueError, match="bilinmeyen magaza"):
        ag_olc_cekirdek(["GEBZE", "ANKARA"], tablolar_yapay, gizli_gercek(0),
                        atama={"M999": "ANKARA"})


# ---------------------------------------------------------------------------
# Olcum (KUCUK)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def ag_lumoda(tablolar_ag_kucuk):
    return ag_olc_cekirdek(["GEBZE"], tablolar_ag_kucuk, gizli_gercek(0))


@pytest.fixture(scope="module")
def ag_ankara(tablolar_ag_kucuk):
    return ag_olc_cekirdek(["GEBZE", "ANKARA"], tablolar_ag_kucuk, gizli_gercek(0))


@pytest.mark.veri
def test_tek_depo_lumoda_ile_ayni(ag_lumoda, olcum_lumoda_yol0_kucuk, teslimat_kucuk):
    o = ag_lumoda
    # son ayak: Lumoda planinin rota olcumuyle birebir (ayni gunler, ayni yol)
    assert o.ozet["donem_son_ayak_tl"] == olcum_lumoda_yol0_kucuk.ozet["tl"]
    assert o.ozet["donem_ana_hat_tl"] == 0 and o.ozet["donem_el_degistirme_tl"] == 0
    assert o.rota.ozet == olcum_lumoda_yol0_kucuk.ozet
    # teslim gunu: yayimlanan (varis - tarih), adet agirlikli
    t = teslimat_kucuk
    gun = (t.varis_tarihi - t.tarih).dt.days
    assert o.ozet["ort_teslim_gun"] == pytest.approx(float((gun * t.adet).sum() / t.adet.sum()),
                                                      rel=1e-12)
    assert o.ozet["en_kotu_teslim_gun"] == int(gun[t.adet > 0].max()) == 3  # Erzurum
    assert set(o.teslimat.tesis_id) == {"GEBZE"}
    # Lumoda: tek depo, sabit ve acilis yok
    assert o.ozet["yillik_sabit_tl"] == 0 and o.ozet["yillik_acilis_tl"] == 0
    assert o.ozet["kapasite_ihlali_hafta"] == 0


@pytest.mark.veri
def test_ankara_deposu_ankarayi_kisaltir(ag_lumoda, ag_ankara, tablolar_ag_kucuk, girdi_kucuk):
    sehir = girdi_kucuk.magaza.set_index("magaza_id").sehir
    lum = ag_lumoda.teslimat.assign(sehir=lambda x: x.hedef.map(sehir))
    ank = ag_ankara.teslimat.assign(sehir=lambda x: x.hedef.map(sehir))
    # en yakin acik tesis: Ankara ve Erzurum Ankara'ya, Istanbul Gebze'de kalir
    tes = ank.groupby("sehir").tesis_id.agg(set)
    assert tes["Ankara"] == {"ANKARA"} and tes["Erzurum"] == {"ANKARA"}
    assert tes["İstanbul"] == {"GEBZE"}
    # Ankara magazalarinin teslim gunu 2'den 1'e iner
    assert (lum.loc[lum.sehir == "Ankara", "teslim_gun"] == 2).all()
    assert (ank.loc[ank.sehir == "Ankara", "teslim_gun"] == 1).all()
    assert ag_ankara.ozet["ort_teslim_gun"] < ag_lumoda.ozet["ort_teslim_gun"]
    # Istanbul'un rotalari ve olcumu degismez
    ist_l = ag_lumoda.rota.durak.merge(lum[["teslimat_id", "sehir"]])
    ist_a = ag_ankara.rota.durak.merge(ank[["teslimat_id", "sehir"]])
    ist_l, ist_a = ist_l[ist_l.sehir == "İstanbul"], ist_a[ist_a.sehir == "İstanbul"]
    assert len(ist_l) == len(ist_a)
    np.testing.assert_allclose(ist_l.sort_values(["teslimat_id", "pay"]).teslim_dk.to_numpy(),
                               ist_a.sort_values(["teslimat_id", "pay"]).teslim_dk.to_numpy())

    # yillik fark == Ankara'nin sabit + acilis/omur + ana hat + el degistirme - son ayak farki
    a = aday_tesis_tablosu().set_index("tesis_id").loc["ANKARA"]
    t = tablolar_ag_kucuk["teslimat"]
    gun_sayisi = (t.tarih.max() - t.tarih.min()).days + 1
    assert ag_ankara.ozet["gun_sayisi"] == gun_sayisi
    yil = 365 / gun_sayisi
    ank_t = t[t.teslimat_id.isin(ank.teslimat_id[ank.tesis_id == "ANKARA"])]
    hafta = ank_t.tarih - pd.to_timedelta(ank_t.tarih.dt.weekday, unit="D")
    tir = int(np.ceil(ank_t.groupby(hafta).palet.sum() / s.ARAC_TIPLERI["tir"][0]).sum())
    tarife = tablolar_ag_kucuk["ana_hat_tarifesi"].set_index("tesis_id").tir_sefer_tl["ANKARA"]
    ana_hat = tir * tarife
    el = a.el_degistirme_tl_palet * ank_t.palet.sum()
    son_ayak_farki = ag_lumoda.ozet["donem_son_ayak_tl"] - ag_ankara.ozet["donem_son_ayak_tl"]
    assert ag_ankara.ozet["donem_ana_hat_tl"] == pytest.approx(ana_hat, rel=1e-12)
    assert ag_ankara.ozet["donem_el_degistirme_tl"] == pytest.approx(el, rel=1e-12)
    assert _tesis_tl(ag_ankara, "ANKARA", "ana_hat_tir") == tir
    bek = (a.yillik_sabit_tl + a.acilis_tl / s.TESIS_OMRU_YIL
           + (ana_hat + el) * yil - son_ayak_farki * yil)
    fark = ag_ankara.ozet["yillik_tl"] - ag_lumoda.ozet["yillik_tl"]
    assert fark == pytest.approx(bek, rel=1e-9, abs=1e-3)
    # son ayak, Ankara'nin kendi rotalari ve parsiyeli kaynak tesisle ayrisir
    son = ag_ankara.tesis.set_index("tesis_id").son_ayak_tl
    assert son.sum() == pytest.approx(ag_ankara.ozet["donem_son_ayak_tl"], rel=1e-12)
    assert (ag_ankara.rota.sefer.query("kaynak == 'ANKARA'").durak > 0).all()
    # Erzurum Ankara'dan da parsiyel (yol km > esik), parsiyel bedeli Ankara km'siyle
    par = ag_ankara.rota.parsiyel
    assert set(par.kaynak) == {"ANKARA"}
    assert (par.km > s.PARSIYEL_ESIK_KM).all()


@pytest.mark.veri
def test_yilliklastirma_formulu(tablolar_ag_kucuk):
    o = ag_olc_cekirdek(["GEBZE", "ANKARA"], tablolar_ag_kucuk, gizli_gercek(0), gunler=IKI_HAFTA)
    z = o.ozet
    assert z["gun_sayisi"] == 14
    a = aday_tesis_tablosu().set_index("tesis_id").loc[["GEBZE", "ANKARA"]]
    degisken = z["donem_son_ayak_tl"] + z["donem_ana_hat_tl"] + z["donem_el_degistirme_tl"]
    bek = (degisken * 365 / 14 + a.yillik_sabit_tl.sum()
           + a.acilis_tl.sum() / s.TESIS_OMRU_YIL)
    assert z["yillik_tl"] == pytest.approx(bek, rel=1e-12)
    parca = (z["yillik_son_ayak_tl"] + z["yillik_ana_hat_tl"] + z["yillik_el_degistirme_tl"]
             + z["yillik_sabit_tl"] + z["yillik_acilis_tl"])
    assert z["yillik_tl"] == pytest.approx(parca, rel=1e-12)
    assert set(o.teslimat.tarih) <= set(IKI_HAFTA)


@pytest.mark.veri
def test_aktarma_hedef_gunu_ve_gunluk_ana_hat(tablolar_ag_kucuk, girdi_kucuk):
    """Ankara magazalari Izmir aktarmasina atanirsa: teslim gunu
    transit(DEPO->IZMIR) + transit(IZMIR->magaza) - 1; ana hat gun basina tir."""
    mag = girdi_kucuk.magaza.query("sehir == 'Ankara'").magaza_id.tolist()
    o = ag_olc_cekirdek(["GEBZE", "IZMIR"], tablolar_ag_kucuk, gizli_gercek(0),
                        atama={m: "IZMIR" for m in mag}, gunler=IKI_HAFTA)
    me = tablolar_ag_kucuk["mesafe"].set_index(["kaynak", "hedef"]).hava_km
    t = o.teslimat
    izm = t[t.tesis_id == "IZMIR"]
    assert set(izm.hedef) == set(mag) & set(t.hedef)
    bek = (transit_gun(np.array([me["DEPO", "IZMIR"]]))[0]
           + transit_gun(me.loc[[("IZMIR", h) for h in izm.hedef]].to_numpy()) - 1)
    np.testing.assert_array_equal(izm.hedef_gun_sayisi.to_numpy(), np.maximum(bek, 1))
    # atanmayan magazalar (Erzurum) en yakin acik tesise: Gebze
    assert set(t[~t.hedef.isin(mag)].tesis_id) == {"GEBZE"}
    pal = tablolar_ag_kucuk["teslimat"].set_index("teslimat_id").palet[izm.teslimat_id]
    gunluk = pal.groupby(izm.set_index("teslimat_id").tarih).sum()
    tir = int(np.ceil(gunluk / s.ARAC_TIPLERI["tir"][0]).sum())
    assert _tesis_tl(o, "IZMIR", "ana_hat_tir") == tir
    assert len(o.ana_hat) == len(gunluk)


@pytest.mark.veri
def test_kapasite_ihlali_sayilir(tablolar_ag_kucuk):
    tab = dict(tablolar_ag_kucuk)
    aday = tab["aday_tesis"].copy()
    aday.loc[aday.tesis_id == "ANKARA", "kapasite_palet_hafta"] = 5
    tab["aday_tesis"] = aday
    o = ag_olc_cekirdek(["GEBZE", "ANKARA"], tab, gizli_gercek(0), gunler=IKI_HAFTA)
    ank = o.teslimat[o.teslimat.tesis_id == "ANKARA"]
    hafta = ank.tarih - pd.to_timedelta(ank.tarih.dt.weekday, unit="D")
    bek = int((ank.palet.groupby(hafta).sum() > 5).sum())
    assert bek > 0
    assert o.ozet["kapasite_ihlali_hafta"] == bek  # reddedilmez, sayilir
    assert math.isfinite(o.ozet["yillik_tl"])

import numpy as np
import pandas as pd
import pytest

from perakende_veri.lojistik import sabitler
from perakende_veri.lojistik.tasima import (
    arac_tipi_tablosu,
    dugum_tablosu,
    filo_tablosu,
    magaza_teslim_uret,
    mesafe_uret,
    parsiyel_tarife_tablosu,
    parsiyel_tl,
    surucu_kurali_tablosu,
    transit_gun,
)
from perakende_veri.v4.magaza import haversine_km
from perakende_veri.v4.sabitler import GEBZE_DEPO


def _depo_km(dugum, mesafe, sehir):
    ids = dugum.query("tip == 'magaza' and sehir == @sehir").dugum_id
    d = mesafe.query("kaynak == 'DEPO' and hedef in @ids")
    return d


@pytest.mark.veri
def test_transit_yayimlananla_ayni(girdi_tam):
    m = girdi_tam.magaza.query("magaza_id != 'ONL'").set_index("magaza_id")
    hava = pd.Series(
        haversine_km(GEBZE_DEPO[0], GEBZE_DEPO[1], m.enlem.to_numpy(), m.boylam.to_numpy()),
        index=m.index,
    )
    s = girdi_tam.sevkiyat.query("kaynak == 'DEPO'").dropna(subset=["varis_tarihi"])
    s = s.assign(gun=(s.varis_tarihi - s.tarih).dt.days)
    gun = s.groupby("hedef").gun.agg(["min", "max"])
    assert (gun["min"] == gun["max"]).all()
    beklenen = pd.Series(transit_gun(hava.loc[gun.index].to_numpy()), index=gun.index)
    assert (beklenen == gun["min"]).all()
    sehir = m.sehir.loc[gun.index]
    assert gun["min"][sehir == "İstanbul"].eq(1).all()
    assert gun["min"][sehir == "Ankara"].eq(2).all()
    assert gun["min"][sehir == "Erzurum"].eq(3).all()
    assert sehir.nunique() == 25


def test_transit_esikleri():
    assert sabitler.TRANSIT_ESIKLERI_KM == (300, 800)
    g = transit_gun(np.array([0.0, 300.0, 300.1, 800.0, 800.1]))
    assert g.tolist() == [1, 1, 2, 2, 3]


def test_dugum_tablosu(girdi_kucuk, dugum_kucuk):
    d = dugum_kucuk
    assert list(d.columns) == ["dugum_id", "dugum_no", "tip", "sehir", "bolge", "enlem", "boylam"]
    assert "ONL" not in set(d.dugum_id)
    assert d.dugum_no.tolist() == list(range(len(d)))
    assert d.iloc[0].dugum_id == "DEPO" and d.iloc[0].tip == "depo"
    assert (d.iloc[0].enlem, d.iloc[0].boylam) == GEBZE_DEPO
    mag = d.query("tip == 'magaza'")
    assert mag.dugum_id.is_monotonic_increasing
    assert len(mag) == (girdi_kucuk.magaza.magaza_id != "ONL").sum()


def test_dugum_aday(girdi_kucuk):
    aday = pd.DataFrame({
        "tesis_id": ["T1", "T2"], "sehir": ["Ankara", "İzmir"],
        "bolge": ["İç Anadolu", "Ege"], "enlem": [39.9, 38.4], "boylam": [32.8, 27.1],
    })
    d = dugum_tablosu(girdi_kucuk.magaza, aday)
    assert d.tail(2).dugum_id.tolist() == ["T1", "T2"]
    assert d.tail(2).tip.eq("aday").all()
    assert d.dugum_no.tolist() == list(range(len(d)))


def test_mesafe_bilinmeyen_bolge_hata():
    """Bilinmeyen bolgenin kivrim katsayisi yoktur: sessizce NaN km degil, hata."""
    d = pd.DataFrame({
        "dugum_id": ["DEPO", "X"], "dugum_no": [0, 1], "tip": ["depo", "aday"],
        "sehir": ["Gebze", "X"], "bolge": ["Marmara", "Atlantis"],
        "enlem": [40.8, 39.0], "boylam": [29.43, 33.0],
    })
    with pytest.raises(ValueError, match="Atlantis"):
        mesafe_uret(d)


def test_mesafe_ozellikleri(dugum_kucuk, mesafe_kucuk):
    mesafe = mesafe_kucuk
    n = len(dugum_kucuk)
    assert list(mesafe.columns) == ["kaynak", "hedef", "hava_km", "km", "plan_dk"]
    assert len(mesafe) == n * n
    assert (mesafe.query("kaynak == hedef").km == 0).all()
    assert (mesafe.query("kaynak != hedef").km >= 2).all()
    assert (mesafe.query("kaynak == hedef").plan_dk == 0).all()
    # simetrik
    ters = mesafe.rename(columns={"kaynak": "hedef", "hedef": "kaynak"})
    j = mesafe.merge(ters, on=["kaynak", "hedef"], suffixes=("", "_t"))
    assert np.allclose(j.km, j.km_t) and np.allclose(j.plan_dk, j.plan_dk_t)
    # yol >= havadan
    assert (mesafe.km >= mesafe.hava_km - 1e-9).all()


def test_ucgen_esitsizligi(girdi_tam):
    d = dugum_tablosu(girdi_tam.magaza)
    m = mesafe_uret(d)
    ids = d.dugum_id.tolist()
    km = m.pivot(index="kaynak", columns="hedef", values="km").loc[ids, ids].to_numpy()
    # km[a,c] <= 1.05 * (km[a,b] + km[b,c])
    via = (km[:, :, None] + km[None, :, :]).min(axis=1)  # via[a,c] = min_b km[a,b]+km[b,c]
    assert (km <= 1.05 * via + 1e-9).all()


def test_istanbul_ankara_makul(dugum_kucuk, mesafe_kucuk):
    d = _depo_km(dugum_kucuk, mesafe_kucuk, "Ankara")
    assert len(d) > 0
    assert d.km.between(380, 520).all()
    ist = _depo_km(dugum_kucuk, mesafe_kucuk, "İstanbul")
    assert ist.km.between(2, 120).all()


def test_plan_dk_mantikli(dugum_kucuk, mesafe_kucuk):
    d = _depo_km(dugum_kucuk, mesafe_kucuk, "Ankara")
    saat = d.plan_dk / 60
    ort_hiz = d.km / saat
    assert ort_hiz.between(55, 75).all()  # uzun yolda ~HIZ_YOL
    # sehir ici kisa mesafe yavas
    kisa = mesafe_kucuk.query("0 < km <= @sabitler.SEHIR_ICI_KM")
    assert len(kisa) > 0
    assert ((kisa.km / (kisa.plan_dk / 60)) <= sabitler.HIZ_SEHIR_ICI + 1e-6).all()


def test_pencere_tipleri(girdi_tam):
    mt = magaza_teslim_uret(girdi_tam.magaza)
    m = girdi_tam.magaza.set_index("magaza_id")
    assert "ONL" not in set(mt.magaza_id)
    assert (mt.pencere_bit_dk > mt.pencere_bas_dk).all()
    assert list(mt.columns) == [
        "magaza_id", "pencere_bas_dk", "pencere_bit_dk", "bosaltma_sabit_dk",
        "bosaltma_palet_dk", "rampa", "max_arac_tipi",
    ]
    mt = mt.assign(tip=m.tip.loc[mt.magaza_id].to_numpy(),
                   genislik=mt.pencere_bit_dk - mt.pencere_bas_dk)
    g = mt.groupby("tip").genislik.mean()
    assert g["AVM"] < g["Outlet"] < g["Cadde"]
    avm = mt.query("tip == 'AVM'")
    assert (avm.pencere_bit_dk <= 10 * 60).all()  # acilis oncesi
    assert set(mt.max_arac_tipi) <= {"kamyonet", "kamyon", "tir"}


def test_magaza_teslim_belirlenimli_ve_alt_kume_kararli(girdi_tam, magaza_teslim_kucuk):
    tam = magaza_teslim_uret(girdi_tam.magaza).set_index("magaza_id")
    kucuk = magaza_teslim_kucuk.set_index("magaza_id")
    pd.testing.assert_frame_equal(tam.loc[kucuk.index], kucuk)
    pd.testing.assert_frame_equal(
        magaza_teslim_uret(girdi_tam.magaza).set_index("magaza_id"), tam
    )


def test_parsiyel_monoton():
    tab = parsiyel_tarife_tablosu()
    assert list(tab.columns) == ["km_alt", "km_ust", "palet_tl"]
    assert tab.palet_tl.is_monotonic_increasing
    km = np.linspace(1, 2500, 200)
    for palet in (1, 2, 5):
        t = parsiyel_tl(np.full_like(km, palet), km)
        assert (np.diff(t) >= 0).all()
    palet = np.arange(0, 12, dtype=float)
    t = parsiyel_tl(palet, np.full_like(palet, 600.0))
    assert (np.diff(t) >= 0).all()
    assert parsiyel_tl(np.array([0.0]), np.array([900.0]))[0] == 0


def test_parsiyel_esik_yeri(dugum_kucuk, mesafe_kucuk):
    esik = sabitler.PARSIYEL_ESIK_KM
    for sehir, parsiyel in (("Erzurum", True), ("Ankara", False), ("İstanbul", False)):
        d = _depo_km(dugum_kucuk, mesafe_kucuk, sehir)
        assert ((d.km > esik) == parsiyel).all(), sehir


def test_en_kucuk_arac_kamyonet():
    t = arac_tipi_tablosu().set_index("arac_tipi")
    assert list(t.index) == ["kamyonet", "kamyon", "tir"]
    for s in ("palet", "hacim_m3", "agirlik_kg", "sefer_tl", "boy_m"):
        assert t[s].is_monotonic_increasing and t[s].nunique() == 3, s
    assert t.loc["kamyonet", "palet"] < t.loc["kamyon", "palet"] < t.loc["tir", "palet"]
    assert sabitler.KIRALIK_PRIM > 1


def test_filo_surucu():
    f = filo_tablosu()
    assert list(f.columns) == ["arac_id", "arac_tipi", "sahiplik"]
    assert f.arac_id.is_unique
    assert set(f.sahiplik) == {"oz"}
    assert f.groupby("arac_tipi").size().to_dict() == sabitler.OZ_FILO
    s = surucu_kurali_tablosu()
    assert len(s) == 1
    r = s.iloc[0]
    assert (r.kesintisiz_surus_dk, r.mola_dk, r.gunluk_surus_dk,
            r.gunluk_dinlenme_dk, r.haftalik_surus_dk) == (270, 45, 540, 660, 3360)

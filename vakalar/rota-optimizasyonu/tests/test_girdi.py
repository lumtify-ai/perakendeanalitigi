"""Gün bölme, kol girdisi, ayar ve K0 (Lumoda'nın planı)."""

import dataclasses

import pandas as pd
import pytest

from oyuncak import BOS_PAZARTESI, PAZARTESILER, SALI
from rota_opt import girdi, kollar, sabitler
from rota_opt.ayar import Ayar


# ---------------------------------------------------------------------------
# Gün bölme
# ---------------------------------------------------------------------------


def test_gun_bolme():
    kal, man = girdi.gun_bol(pd.DatetimeIndex(["2024-01-01", "2023-01-02"]))
    assert list(kal) == [pd.Timestamp("2023-01-02")]
    assert list(man) == [pd.Timestamp("2024-01-01")]
    with pytest.raises(ValueError, match="pazartesi"):
        girdi.gun_bol(pd.DatetimeIndex(["2023-01-02", "2023-01-03"]))   # salı
    with pytest.raises(ValueError, match="yıl"):
        girdi.gun_bol(pd.DatetimeIndex(["2026-01-05"]))                 # 2026 pazartesisi
    with pytest.raises(ValueError, match="yıl"):
        girdi.gun_bol(pd.DatetimeIndex(["2022-12-26"]))                 # 2022 pazartesisi


def test_pazartesiler_oyuncak(oyuncak):
    """Yalnız teslimatı olan pazartesiler: salı ve teslimatsız pazartesi listeye girmez."""
    pz = girdi.pazartesiler(oyuncak)
    assert isinstance(pz, pd.DatetimeIndex)
    assert list(pz) == list(PAZARTESILER)
    assert SALI not in pz and BOS_PAZARTESI not in pz


@pytest.mark.veri
def test_pazartesi_sayilari(veri):
    pz = girdi.pazartesiler(veri)
    kal, man = girdi.gun_bol(pz)
    assert (len(pz), len(kal), len(man)) == (157, 52, 105)
    assert pd.Timestamp("2025-12-29") in pz and pd.Timestamp("2025-12-29") in man
    assert set(kal.year) == {sabitler.KAL_YILI}
    assert set(man.year) == set(sabitler.MANSET_YILLARI)


# ---------------------------------------------------------------------------
# Kol girdisi
# ---------------------------------------------------------------------------


def test_kol_girdisi_yalniz_izinli(oyuncak):
    gunler = PAZARTESILER[:2]
    g = girdi.kol_girdisi(oyuncak, gunler)
    alanlar = tuple(f.name for f in dataclasses.fields(g))
    assert alanlar == ("gunler",) + sabitler.OKUNAN_TABLOLAR
    assert len(sabitler.OKUNAN_TABLOLAR) == 9
    assert not hasattr(g, "lumoda_rota_durak")
    assert list(g.gunler) == list(gunler)
    # teslimat ve lumoda_rota yalnız gunler'in satırları, ve gunler'in bütün teslimatları
    t = oyuncak.tablolar["teslimat"]
    assert set(g.teslimat.tarih) <= set(gunler)
    assert set(g.lumoda_rota.tarih) <= set(gunler)
    assert set(g.teslimat.teslimat_id) == set(t.teslimat_id[t.tarih.isin(gunler)])
    assert set(g.lumoda_rota.teslimat_id) == set(g.teslimat.teslimat_id)
    # öbür tablolar bütün hâlleriyle
    pd.testing.assert_frame_equal(g.mesafe, oyuncak.tablolar["mesafe"])
    with pytest.raises(dataclasses.FrozenInstanceError):
        g.teslimat = t


def test_kol_girdisi_kopyadir(oyuncak):
    """Kol girdisini değiştirmek yayımlanan tabloları (ölçümün okuduklarını) değiştirmez."""
    g = girdi.kol_girdisi(oyuncak, PAZARTESILER)
    g.teslimat.loc[:, "palet"] = 99
    g.magaza_teslim.loc[:, "pencere_bit_dk"] = 0
    assert (oyuncak.tablolar["teslimat"].palet < 99).all()
    assert (oyuncak.tablolar["magaza_teslim"].pencere_bit_dk > 0).all()


def test_kol_girdisi_hatalari(oyuncak):
    with pytest.raises(ValueError, match="boş"):
        girdi.kol_girdisi(oyuncak, pd.DatetimeIndex([]))
    with pytest.raises(ValueError, match="teslimat"):
        girdi.kol_girdisi(oyuncak, pd.DatetimeIndex([PAZARTESILER[0], BOS_PAZARTESI]))


def test_tablolar_rota_cekirdeginin_tablolari(oyuncak):
    from perakende_veri.lojistik import rota
    g = girdi.kol_girdisi(oyuncak, PAZARTESILER)
    tb = g.tablolar()
    assert set(tb) == set(rota.TABLO_ADLARI) == set(sabitler.ROTA_TABLOLARI)
    assert tb["teslimat"] is g.teslimat
    assert "lumoda_rota" not in tb


def test_alt(oyuncak):
    g = girdi.kol_girdisi(oyuncak, PAZARTESILER)
    ilk = g.teslimat[g.teslimat.tarih == PAZARTESILER[1]].teslimat_id.iloc[:2].tolist()
    a = g.alt(ilk)
    assert sorted(a.teslimat.teslimat_id) == sorted(ilk)
    assert set(a.lumoda_rota.teslimat_id) == set(ilk)
    assert list(a.gunler) == [PAZARTESILER[1]]
    pd.testing.assert_frame_equal(a.mesafe, g.mesafe)
    with pytest.raises(ValueError, match="teslimat_id"):
        g.alt(["YOK"])
    with pytest.raises(ValueError, match="boş"):
        g.alt([])


# ---------------------------------------------------------------------------
# Ayar
# ---------------------------------------------------------------------------


def test_ayar_varsayilan_ve_kimlik():
    a = Ayar()
    assert a.guvenlik_dk == sabitler.GUVENLIK_DK
    assert a.surus_payi == sabitler.SURUS_PAYI
    assert a.tam_sayim_esigi == sabitler.TAM_SAYIM_ESIGI
    assert a.tasarruf_lambda == sabitler.TASARRUF_LAMBDA
    assert a.yerel_tur == sabitler.YEREL_TUR
    assert a.kalkis_adim_dk == sabitler.KALKIS_ADIM_DK
    assert len(a.kimlik) == 12 and int(a.kimlik, 16) >= 0
    assert Ayar().kimlik == a.kimlik
    assert Ayar(guvenlik_dk=a.guvenlik_dk + 15).kimlik != a.kimlik
    with pytest.raises(dataclasses.FrozenInstanceError):
        a.guvenlik_dk = 5


# ---------------------------------------------------------------------------
# K0
# ---------------------------------------------------------------------------


def test_k0_oyuncak(oyuncak):
    from perakende_veri.lojistik.gizli import gizli_gercek
    from perakende_veri.lojistik.rota import rota_olc_cekirdek
    g = girdi.kol_girdisi(oyuncak, PAZARTESILER)
    p = kollar.k0_lumoda(g, Ayar())
    assert tuple(p.columns) == kollar.PLAN_SUTUNLARI
    pd.testing.assert_frame_equal(p, g.lumoda_rota.sort_values(
        ["tarih", "rota_no", "sira", "teslimat_id"]).reset_index(drop=True)[list(kollar.PLAN_SUTUNLARI)])
    p.loc[:, "pay"] = 0.5
    assert (g.lumoda_rota.pay == 1).all()                       # kopya
    r = rota_olc_cekirdek(kollar.k0_lumoda(g, Ayar()), g.tablolar(), gizli_gercek(0))
    assert r.ozet["kapasite_ihlali"] == r.ozet["surucu_ihlali"] == 0
    assert r.ozet["parsiyel_teslimat"] > 0


def test_kollar_kaydi():
    k0 = kollar.KOLLAR["K0"]
    assert isinstance(k0, kollar.Kol)
    assert k0.ad == "K0" and k0.kalibre_edilir is False
    assert k0.izgara() == [Ayar()]
    assert set(kollar.KOLLAR) <= set(sabitler.KOL_SIRASI)
    assert sabitler.KOL_SIRASI == ("K0", "K1", "K2", "K3", "K4", "K5")


@pytest.mark.veri
def test_k0_taban_cizgisi(veri):
    """K0'ın 157 pazartesideki yol 0 ölçümü Lumoda'nın yayımlanan dünyasıdır.

    `sefer` yayımlanan `lumoda_rota_maliyet`'in pazartesi satırlarıyla ortak sütunlarda birebir
    aynıdır (Ruling R2: katman yayımlanan tablodan alt süre kalemlerini düşürür)."""
    from perakende_veri.lojistik.olc import rota_olc
    g = girdi.kol_girdisi(veri, girdi.pazartesiler(veri))
    r = rota_olc(kollar.k0_lumoda(g, Ayar()), veri, 0)
    oz = r.ozet
    assert oz["teslimat"] == 8867
    assert oz["parsiyel_teslimat"] == 3365
    assert round(oz["tl"] / 1e6, 1) == 114.4
    assert oz["pencere_ihlali"] == 862
    assert oz["gun_kayan"] == 0
    assert oz["kapasite_ihlali"] == oz["surucu_ihlali"] == 0
    m = veri.tablolar["lumoda_rota_maliyet"]
    m = m[m.tarih.dt.dayofweek == 0].reset_index(drop=True)
    assert set(m.columns) <= set(r.sefer.columns)
    assert set(r.sefer.columns) - set(m.columns) == {"surus_dk", "mola_dk", "dinlenme_dk", "bosaltma_dk"}
    ortak = list(m.columns)
    pd.testing.assert_frame_equal(r.sefer[ortak].reset_index(drop=True), m[ortak], check_exact=True)


@pytest.mark.veri
@pytest.mark.yavas
def test_k0_lumoda_planlari_ile_ayni(veri):
    """Yayımlanan `lumoda_rota` motorun Lumoda kuralının çıktısıyla pazartesilerde birebir."""
    from perakende_veri.lojistik.olc import lumoda_planlari
    pz = girdi.pazartesiler(veri)
    g = girdi.kol_girdisi(veri, pz)
    k0 = kollar.k0_lumoda(g, Ayar())
    lp = lumoda_planlari(veri)["rota"]
    lp = lp[lp.tarih.isin(pz)].sort_values(["tarih", "rota_no", "sira", "teslimat_id"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(k0, lp[list(kollar.PLAN_SUTUNLARI)], check_exact=True)

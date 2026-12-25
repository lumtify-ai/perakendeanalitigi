"""Koli doldurma: motorun iki planıyla aynı bölünme, bölünen satır, geleceği görmeme, kapanış partisi; girdi denetimi."""

import dataclasses

import numpy as np
import pandas as pd
import pytest

from iade_opt import girdi
from iade_opt import sabitler as s
from iade_opt.doldur import doldur, grup_kodu
from oyuncak import BUYUK_ADET, GUNLER, URUN
from perakende_veri.lojistik import iade as motor

P1, P2, P3 = 510, 750, 960


def _sira(g):
    return np.arange(len(g.iade))


def _motor_plani(kur, veri, tip, *ek):
    t = veri.tablolar
    return kur(t["iade_gelis"], t["urun_fizik"], t["depo_lokasyon"], *ek, koli_tipi=tip, koli_tablosu=t["koli_tipi"])


def _elle(g, satirlar, tarih="2023-08-16"):
    """(parti, adet, adet başına hacim) satırlarından küçük iade tablosu; ağırlık önemsiz."""
    d = pd.DataFrame(satirlar, columns=["parti", "adet", "hacim"])
    return d.assign(iade_id=[f"e{i}" for i in range(len(d))], tarih=pd.Timestamp(tarih), kg=0.01)


def _koliler(p):
    """Kolinin içeriği: (iade, adet) kümeleri."""
    return {frozenset(zip(k.iade_id, k.adet)) for _, k in p.groupby(["tarih", "koli_no"])}


def test_motor_sabitleri():
    """`iade.py` gizli gerçeği yüklediğinden bu üçü oradan alınamaz; burada eşlenir."""
    assert (s.PLAN_SUTUNLARI, s.IADE_NOKTASI, s.EPS) == (motor.PLAN_SUTUNLARI, motor.IADE_NOKTASI, motor.EPS)


@pytest.mark.parametrize("tip", ["Orta", "Büyük"])
def test_lumoda_planiyla_ayni(oyuncak, g, tip):
    p = doldur(g.iade, _sira(g), np.zeros(len(g.iade), int), tip, g)
    m = _motor_plani(motor.lumoda_iade_plani, oyuncak, tip)
    pd.testing.assert_frame_equal(p[list(s.PLAN_SUTUNLARI)], m)
    assert m.iade_id.duplicated().any()  # bölünen satır var
    assert (p.bolge == 0).all()


def test_koridor_planiyla_ayni(oyuncak, g):
    p = doldur(g.iade, _sira(g), g.iade.koridor.to_numpy(), "Orta", g)
    m = _motor_plani(motor.koridor_iade_plani, oyuncak, "Orta", oyuncak.tablolar["yerlesim"])
    assert _koliler(p) == _koliler(m)
    kor = p.merge(g.iade[["iade_id", "koridor"]], on="iade_id").koridor
    assert (p.bolge.to_numpy() == kor.to_numpy()).all()


def test_bolunen_satir(g):
    """Kullanılabilir 48 dm³'lük kolide 3 dm³'lük 40 adet: açık koli kapanır, 16 + 16 + 8; sonuncusu açık kalır."""
    d = _elle(g, [(P1, 1, 3.0), (P1, 40, 3.0), (P1, 8, 3.0), (P1, 1, 3.0)])
    p = doldur(d, np.arange(4), np.zeros(4, int), "Orta", g)
    assert list(zip(p.koli_no, p.iade_id, p.adet)) == [
        (0, "e0", 1), (1, "e1", 16), (2, "e1", 16), (3, "e1", 8), (3, "e2", 8), (4, "e3", 1)]


def test_bolunen_satirda_adet_kaybolmaz(g):
    grup = grup_kodu(g.iade.parti.to_numpy(), g.iade.koridor.to_numpy())
    p = doldur(g.iade, _sira(g), grup, "Orta", g)
    assert p.groupby("iade_id").adet.sum().to_dict() == g.iade.set_index("iade_id").adet.to_dict()
    buyuk = g.iade.iade_id[g.iade.adet == BUYUK_ADET]
    assert (p[p.iade_id.isin(buyuk)].groupby("iade_id").size() >= 2).all() and len(buyuk)


def test_agirlik_siniri(g):
    """Orta koli 15 kg: hacmi boş dursa da 6 kg'lık üçüncü iade yeni koliye girer; ağır satır ağırlıktan bölünür."""
    d = _elle(g, [(P1, 1, 1.0), (P1, 1, 1.0), (P1, 1, 1.0), (P1, 5, 1.0)]).assign(kg=6.0)
    p = doldur(d, np.arange(4), np.zeros(4, int), "Orta", g)
    assert list(zip(p.koli_no, p.iade_id, p.adet)) == [
        (0, "e0", 1), (0, "e1", 1), (1, "e2", 1), (2, "e3", 2), (3, "e3", 2), (4, "e3", 1)]


def test_tek_adedi_sigmayan_urun(g):
    with pytest.raises(ValueError, match="sığmayan"):
        doldur(_elle(g, [(P1, 1, 49.0)]), np.arange(1), np.zeros(1, int), "Orta", g)


def test_gelecegi_gormez(g):
    """Her partinin son iadesi başka ürün ve adet olunca öncekilerin kolisi aynı kalır."""
    d = g.iade
    grup = grup_kodu(d.parti.to_numpy(), d.koridor.to_numpy() // 4)
    son = ~d.duplicated(["tarih", "parti"], keep="last").to_numpy()
    baska = d.assign(adet=np.where(son, 55, d.adet), hacim=np.where(son, 2.5, d.hacim))
    p, q = (doldur(x, _sira(g), grup, "Orta", g) for x in (d, baska))
    oncekiler = set(d.iade_id[~son])
    pk, qk = ({frozenset(k.iade_id) & oncekiler for _, k in x[x.iade_id.isin(oncekiler)].groupby(["tarih", "koli_no"])}
              for x in (p, q))
    assert pk == qk
    assert len(q) > len(p)  # değişiklik gerçekten yeni koli açtı


def test_acik_koliler_bagimsiz(g):
    """Araya giren öbür grubun satırları bir grubun kolilerini değiştirmez; koli_no grup sırasındadır."""
    d = _elle(g, [(P1, 1, 20.0), (P1, 1, 40.0), (P1, 1, 20.0), (P1, 1, 20.0)])
    p = doldur(d, np.arange(4), np.array([2, 1, 2, 2]), "Orta", g)
    assert list(zip(p.koli_no, p.bolge, p.iade_id)) == [(0, 1, "e1"), (1, 2, "e0"), (1, 2, "e2"), (2, 2, "e3")]
    # gruplar tek tek doldurulunca aynı koliler çıkar
    grup = g.iade.koridor.to_numpy()
    hepsi = _koliler(doldur(g.iade, _sira(g), grup, "Orta", g))
    ayri = set().union(*(_koliler(doldur(x, np.arange(len(x)), np.zeros(len(x), int), "Orta", g))
                         for _, x in g.iade.groupby("koridor")))
    assert hepsi == ayri


def test_sira_uygulanir(g):
    """`sira` satır numaralarıdır, `grup` tablonun satırlarına aittir."""
    d = _elle(g, [(P1, 1, 30.0), (P1, 1, 30.0), (P1, 1, 10.0)])
    p = doldur(d, np.array([2, 0, 1]), np.zeros(3, int), "Orta", g)
    assert list(zip(p.koli_no, p.iade_id)) == [(0, "e2"), (0, "e0"), (1, "e1")]
    with pytest.raises(ValueError, match="sira"):
        doldur(d, np.array([0, 0, 1]), np.zeros(3, int), "Orta", g)


def test_grup_koduna_ham_parti_verilemez(g):
    """Kargo saati bölge kodu sanılıp koli gün boyu açık tutulmaz; koddaki parti satırın kendi partisidir."""
    parti = g.iade.parti.to_numpy()
    for grup in (parti, g.iade.parti, np.where(np.arange(len(parti)) == 5, parti, 0)):
        with pytest.raises(ValueError, match="grup_kodu"):
            doldur(g.iade, _sira(g), grup, "Orta", g)
    with pytest.raises(ValueError, match="partisi"):
        doldur(g.iade, _sira(g), grup_kodu(np.roll(parti, 1), 0), "Orta", g)


def test_kapanis_partisi(g):
    """Gün sonuna kadar açık koli: sığmayan iadenin partisinde, yoksa günün son partisinde kapanır. Grubunda parti olan
    koli o partide kapanır."""
    d = _elle(g, [(P1, 1, 30.0), (P2, 1, 30.0), (P2, 1, 10.0), (P3, 1, 45.0)])
    p = doldur(d, np.arange(4), np.zeros(4, int), "Orta", g)
    assert list(zip(p.koli_no, p.parti)) == [(0, P2), (1, P3), (1, P3), (2, P3)]
    p = doldur(d, np.arange(4), np.array([0, 1, 1, 0]), "Orta", g)  # 1. grubun kolisi P2'den sonra dolmaz
    assert p.parti[p.bolge == 1].tolist() == [P3, P3]
    p = doldur(_elle(g, [(P1, 40, 3.0), (P2, 1, 40.0)]), np.arange(2), np.zeros(2, int), "Orta", g)
    assert list(zip(p.koli_no, p.parti)) == [(0, P1), (1, P1), (2, P2), (3, P2)]  # bölünen satırın dolu parçaları hemen
    p = doldur(d, np.arange(4), grup_kodu(d.parti.to_numpy(), 7), "Orta", g)
    assert list(zip(p.koli_no, p.parti, p.bolge)) == [(0, P1, 7), (1, P2, 7), (1, P2, 7), (2, P3, 7)]


def test_rezerv_imleci_gunleri_asar(g):
    p = doldur(g.iade, _sira(g), np.zeros(len(g.iade), int), "Orta", g)
    koli = p.drop_duplicates(["tarih", "koli_no"])
    lok = g.lokasyon[g.lokasyon.bolge == "rezerv"].sort_values("lokasyon_no").lokasyon_id.to_numpy()
    assert koli.tarih.nunique() > 1
    assert koli.hedef_lokasyon_id.tolist() == lok[: len(koli)].tolist()


# --- Girdi -------------------------------------------------------------------------------


def test_girdi_tablosu(oyuncak, g):
    d, t = g.iade, oyuncak.tablolar
    assert list(d) == ["iade_id", "tarih", "parti", "urun_id", "adet", "hacim", "kg", "goz", "x", "y", "koridor"]
    pd.testing.assert_frame_equal(d, d.sort_values(["tarih", "parti", "iade_id"], kind="stable", ignore_index=True))
    assert d.set_index("iade_id").adet.to_dict() == t["iade_gelis"].set_index("iade_id").adet.to_dict()
    y = t["yerlesim"].merge(d, on="urun_id")
    y = y[(y.tarih >= y.gecerli_bas) & (y.tarih <= y.gecerli_bit)].set_index("iade_id")
    assert y.lokasyon_id.to_dict() == d.set_index("iade_id").goz.to_dict()
    kisa = girdi.hazirla(oyuncak, GUNLER[2:5])
    assert set(kisa.iade.tarih) == {GUNLER[2], GUNLER[4]}  # aradaki günde iade yok


def test_girdi_yerlesimi_degisir(oyuncak, g):
    y = oyuncak.tablolar["yerlesim"]
    ters = y.assign(lokasyon_id=y.groupby("gecerli_bas").lokasyon_id.transform(lambda x: x.to_numpy()[::-1]))
    h = girdi.hazirla(oyuncak, GUNLER, ters)
    assert (h.iade.goz != g.iade.goz).mean() > 0.9
    assert h.iade.drop(columns=["goz", "x", "y", "koridor"]).equals(g.iade.drop(columns=["goz", "x", "y", "koridor"]))


def test_girdi_reddeder(oyuncak):
    y = oyuncak.tablolar["yerlesim"]
    with pytest.raises(ValueError, match="gözü olmayan"):
        girdi.hazirla(oyuncak, GUNLER, y[y.urun_id != URUN[0]])
    with pytest.raises(ValueError, match="toplama gözü"):
        girdi.hazirla(oyuncak, GUNLER, y.assign(lokasyon_id=y.lokasyon_id.where(y.urun_id != URUN[0], "R01-01-1-1")))
    with pytest.raises(TypeError, match="DatetimeIndex"):
        girdi.hazirla(oyuncak, s.KAL)  # pencerenin iki ucu, günleri değil


def test_dolu_koridor(oyuncak, g):
    assert g.dolu_koridor(GUNLER[0]).tolist() == list(range(1, 13))
    y = oyuncak.tablolar["yerlesim"]
    kor = y.lokasyon_id.str[1:3].astype(int)
    h = dataclasses.replace(g, yerlesim=y[(kor > 3) | (y.gecerli_bas > GUNLER[0])])
    assert h.dolu_koridor(GUNLER[0]).tolist() == list(range(4, 13))
    assert h.dolu_koridor(GUNLER[-1]).tolist() == list(range(1, 13))

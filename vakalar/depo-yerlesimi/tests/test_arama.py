"""Arama kestirimi: bilinen katsayılarla üretilen turlar, geçmiş penceresinin sınırı, tur–satır eşlemesi."""

import numpy as np
import pandas as pd
import pytest

from perakende_veri.lojistik.olc import LojistikVeri
from toplama_opt import olcu
from toplama_opt.girdi import kol_girdisi
from toplama_opt.kollar import k0_lumoda
from yerlesim_opt import arama
from yerlesim_opt import sabitler as s

PENCERE = ("2023-08-17", "2023-08-20")
SEVIYE_SN, YURUME, ADET = (3.0, 5.0, 8.0, 12.0), 0.9, 1.7


@pytest.fixture(scope="module")
def sahte(oyuncak):
    """Oyuncak deponun K0 turları; süreleri bilinen katsayılardan. Yürüyüş uydurmadır: kestirim yayımlanan sütunu
    okur, kendisi hesaplamaz. Her üçüncü tur kalabalıkta başlar ve süresi anlamsızdır."""
    g = kol_girdisi(oyuncak, "2023-08-17", "2023-08-24")
    plan = k0_lumoda(g)
    x = plan.assign(sv=g.lokasyon.set_index("lokasyon_id").seviye.loc[plan.lokasyon_id.astype(object)].to_numpy())
    x["arama"] = np.array(SEVIYE_SN)[x.sv - 1]
    t = x.groupby(["tarih", "tur_no"], as_index=False).agg(satir=("sira", "size"), adet=("adet", "sum"), arama=("arama", "sum"))
    r = np.random.default_rng(4)
    t["yurume_m"], t["aktif_toplayici"] = r.uniform(40, 300, len(t)), np.where(np.arange(len(t)) % 3 == 2, 5, 1 + np.arange(len(t)) % 4)
    sn = np.where(t.aktif_toplayici <= 4, t.yurume_m * YURUME + t.adet * ADET + t.arama, 9999.0)
    t["bas_dk"] = r.uniform(360, 1200, len(t))
    t["bit_dk"] = t.bas_dk + sn / 60
    return LojistikVeri({**oyuncak.tablolar, arama.TABLO: t.drop(columns="arama")})


def _degis(veri, **sutun):
    t = veri.tablolar[arama.TABLO]
    return LojistikVeri({**veri.tablolar, arama.TABLO: t.assign(**sutun)})


def test_arama_sahte_turlar(sahte):
    k = arama.kestir(sahte, PENCERE)
    assert k.seviye_sn == pytest.approx(SEVIYE_SN) and len(k.seviye_sn) == 4
    assert (k.yurume_sn_m, k.adet_sn, k.r2) == pytest.approx((YURUME, ADET, 1.0))
    t = sahte.tablolar[arama.TABLO]
    assert k.tur == ((t.tarih <= PENCERE[1]) & (t.aktif_toplayici <= 4)).sum() > 20


def test_arama_yalniz_gecmis(sahte):
    """Pencere dışındaki turların süresi ve satır sayısı ne olursa olsun kestirim aynıdır."""
    t = sahte.tablolar[arama.TABLO]
    disi = t.tarih > PENCERE[1]
    assert disi.any()
    bozuk = _degis(sahte, bit_dk=t.bit_dk.where(~disi, t.bas_dk + 1e4), satir=t.satir.where(~disi, 99), aktif_toplayici=t.aktif_toplayici.where(~disi, 1))
    assert arama.kestir(bozuk, PENCERE) == arama.kestir(sahte, PENCERE)


@pytest.mark.parametrize("pencere", [("2023-08-17", "2023-08-21"), s.KAL, ("2023-01-01", "2023-08-20")])
def test_arama_gecmis_disi_pencere_hata(sahte, pencere):
    with pytest.raises(ValueError, match="geçmiş penceresi"):
        arama.kestir(sahte, pencere)
    with pytest.raises(ValueError, match="geçmiş penceresi"):
        arama.turlari_oku(pencere)


def test_arama_tutmayan_tur_hata(sahte):
    """Yayımlanan turun satırı ya da adedi planınkini tutmuyorsa eşleme yanlıştır; eksik ve fazla tur da öyle."""
    t = sahte.tablolar[arama.TABLO]
    ilk = np.arange(len(t)) == 0
    eksik = LojistikVeri({**sahte.tablolar, arama.TABLO: t[~ilk]})
    fazla = LojistikVeri({**sahte.tablolar, arama.TABLO: pd.concat([t, t[ilk].assign(tur_no=9999)])})
    for v in (_degis(sahte, satir=t.satir + ilk), _degis(sahte, adet=t.adet + ilk), eksik, fazla):
        with pytest.raises(ValueError, match="tutmayan"):
            arama.kestir(v, PENCERE)


# --- Yayımlanan katman ----------------------------------------------------------------
@pytest.mark.veri
def test_arama_monoton():
    """Geçmiş penceresinin bütün turları planla eşlenir; alçaktan yükseğe her seviye daha uzun aranır. Değerler
    motorun sabitleriyle karşılaştırılmaz."""
    v = olcu.pencere_oku(*s.GECMIS)
    k = arama.kestir(LojistikVeri({**v.tablolar, arama.TABLO: arama.turlari_oku()}, v.tohum))
    print(k)
    assert k.tur > 10_000 and 0 < k.r2 <= 1
    assert min(*k.seviye_sn, k.yurume_sn_m, k.adet_sn) > 0
    assert (np.diff(k.seviye_sn) > 0).all()

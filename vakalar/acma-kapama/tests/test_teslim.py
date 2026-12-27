"""Mağazadan gelen mal açılıştan önce varmaz; açıklanmamış kapanış planda sıfır görünmez."""

import numpy as np
import pytest
from acma_kapama import acilis, olcutler, tahmin, teslim
from acma_kapama import sabitler as sb
from acma_kapama import simulasyon as sim
from perakende_veri.v4.motor import dongu
from perakende_veri.v4.politika import Transferler
from perakende_veri.v4.takvim import gun_indisi


class YakindanAl:
    """Yeni mağazaya, 150 km içindeki mağazaların o anki sezonluk stoğundan birer adet."""

    def parametreler(self):
        return {}

    def __call__(self, g, m):
        w = g.dunya
        yakin = tahmin.aday_magaza(g) & (w.mesafe_km[m] <= 150)
        yakin[m] = False
        hedefte = np.isin(w.hucre_sku, w.hucre_sku[(w.hucre_magaza == m) & ~w.hucre_outlet_akisi])
        c = np.flatnonzero(yakin[w.hucre_magaza] & (g.magaza_stok > 0) & hedefte & ~w.hucre_outlet_akisi)
        return Transferler(w.hucre_magaza[c], np.full(c.size, m), w.hucre_sku[c], np.ones(c.size, dtype=np.int64))


def _iki_gunluk(w):
    """Depo yolu 2 gün olan ve 150 km içinde açık mağazası bulunan açılış."""
    for o in sb.OLAYLAR.values():
        if o.tur == "acilis" and o.magaza in set(w.magazalar["magaza_id"]):
            m = sim.magaza_indisi(w, o.magaza)
            if dongu.yolda_gun(w.depo_mesafe_km, depo=True)[m] == 2 and ((w.mesafe_km[m] <= 150).sum() > 1):
                return o, m
    pytest.skip("küçük dünyada böyle açılış yok")


def test_yakin_magazanin_mali_acilis_gunu_varir(w, taban, kok):
    o, m = _iki_gunluk(w)
    a = tahmin.acilis_gunu(w, m)
    ham = sim.kol(taban, o, "ham", {"acilis": YakindanAl()}, kok)
    assert teslim.erken_donen(w, m, ham.tablo["sevkiyat"]) > 0
    with pytest.raises(RuntimeError, match="açılıştan önce"):
        olcutler.korunum(taban, ham, w, o)
    k = sim.kol(taban, o, "teslim", {"acilis": teslim.Teslim(YakindanAl())}, kok)
    olcutler.korunum(taban, k, w, o)
    s = k.tablo["sevkiyat"]
    s = s[(s["tip"].astype(str) == "acilis_transferi") & (s["hedef"] == m) & (s["kaynak"] >= 0)]
    assert len(s) and (s["varis_gun"] == a).all()


def test_aciklanmamis_kapanis_planda_acik_gorunur(w):
    o = next(o for o in sb.OLAYLAR.values() if o.tur == "kapanis" and o.magaza in set(w.magazalar["magaza_id"]))
    m = sim.magaza_indisi(w, o.magaza)
    kapanis, karar = tahmin.kapanis_gunu(w, m), sim.karar_gunu(w, o)

    class G:
        dunya = w
        gun = karar - 30
    c = w.hucre_magaza == m
    assert tahmin.plan_araligi(w, kapanis, kapanis + 28)[c].sum() == 0
    p = teslim.acik_plan(G)(w, kapanis, kapanis + 28)
    onceki = tahmin.plan_araligi(w, kapanis - 28, kapanis)[c].sum()
    assert 0.3 * onceki < p[c].sum() < 3 * onceki
    diger = np.flatnonzero(~np.isin(w.hucre_magaza, [x[0] for x in teslim.aciklanmamis(w, G.gun)]))
    np.testing.assert_array_equal(p[diger], tahmin.plan_araligi(w, kapanis, kapanis + 28)[diger])
    G.gun = karar
    assert m not in [x[0] for x in teslim.aciklanmamis(w, karar)]
    assert gun_indisi(w.takvim["tarih"].iloc[0]) == 0


def test_bekletme_yalniz_acilis_transferine(w):
    asil = dongu.yolda_gun
    teslim.acilista_varsin(w, 0, 2)
    with pytest.raises(RuntimeError, match="denk gelmedi"):
        dongu.yolda_gun(np.array([-1.0]), depo=False)
    assert dongu.yolda_gun is asil
    assert acilis.Kural().parametreler() == teslim.Teslim(acilis.Kural()).parametreler()["ic"]

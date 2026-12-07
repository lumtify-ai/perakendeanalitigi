"""K2 Pencere (`rota_opt.pencere`): K1'in seferleri; sıra ve kalkış teslim penceresine göre."""

import pandas as pd
import pytest

from oyuncak import PAZARTESILER, tek_sefer_girdisi
from perakende_veri.lojistik.sabitler import DEPO_HAZIR_DK
from rota_opt import denetim, girdi, kollar, pencere, sabitler, sira, zaman
from rota_opt.ayar import Ayar
from test_k1 import _ayni_seferler, _karistir, _sira

EPS = sabitler.EPS


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, PAZARTESILER)


def _one_alma_oyuncagi():
    """İki komşu mağaza. T000000'ın penceresi geç açılır; T000001'in penceresi, T000000'da
    boşaltma bitip oraya gidilene dek kapanır. Gidiş-dönüş km'si iki sırada aynı, K1 sözlük
    sırasıyla T000000'ı öne koyar ve hangi kalkışta olursa olsun T000001 geç kalır."""
    return tek_sefer_girdisi(2, konum=[(41.00, 29.00), (41.02, 29.03)],
                             pencere=[(600, 900), (360, 620)], sira=[0, 1])


def _girdiler(g):
    return [g, tek_sefer_girdisi(10, tohum=3), tek_sefer_girdisi(6, tohum=4), _one_alma_oyuncagi()]


def test_k2_ayni_seferler(g):
    for x in _girdiler(g):
        k2 = pencere.k2_pencere(x, Ayar())
        _ayni_seferler(k2, kollar.k0_lumoda(x))
        denetim.plan_denetle(k2, x)


@pytest.mark.parametrize("guvenlik", [0, 60])
def test_k2_ihlal_k1den_fazla_degil(g, guvenlik):
    for x in _girdiler(g):
        a = Ayar(guvenlik_dk=guvenlik)
        s1 = zaman.plan_seferleri(sira.k1_sira(x, a), x)
        s2 = zaman.plan_seferleri(pencere.k2_pencere(x, a), x)
        assert (s2.ihlal.to_numpy() <= s1.ihlal.to_numpy()).all()


def test_k2_one_alma():
    t = _one_alma_oyuncagi()
    a = Ayar()
    k1 = sira.k1_sira(t, a)
    assert _sira(k1) == ["T000000", "T000001"]
    assert zaman.plan_seferleri(k1, t).ihlal.iloc[0] == 1
    assert zaman.en_gec_kalkis(_sira(k1), [1.0, 1.0], "tir", t, a) is None
    k2 = pencere.k2_pencere(t, a)
    assert _sira(k2) == ["T000001", "T000000"]
    assert zaman.plan_seferleri(k2, t).ihlal.iloc[0] == 0


@pytest.mark.parametrize("guvenlik", [0, 60])
def test_k2_kalkis_en_gec(g, guvenlik):
    a = Ayar(guvenlik_dk=guvenlik)
    for x in _girdiler(g):
        k2 = pencere.k2_pencere(x, a)
        r = k2[k2.arac_tipi != sabitler.PARSIYEL]
        for _, d in r.groupby(["tarih", "rota_no"]):
            ids, pay, tip = list(d.teslimat_id), list(d.pay), d.arac_tipi.iloc[0]
            cik = d.cikis_dk.iloc[0]
            e = zaman.en_gec_kalkis(ids, pay, tip, x, a)
            if e is not None:
                assert cik == e
                continue
            # ihlalsiz kalkış yok: ihlali en aza indiren kalkışların en geçi
            adaylar = pencere.kalkis_adaylari(ids, tip, x, a)
            ihlal = {k: zaman.cizelge(ids, pay, tip, k, x, guvenlik_dk=guvenlik).ihlal for k in adaylar}
            en_az = min(ihlal.values())
            assert cik == max(k for k, v in ihlal.items() if v == en_az)
            assert cik >= DEPO_HAZIR_DK - EPS


def test_kalkis_adaylari(g):
    """İhlalsiz kalkış yoksa bakılanlar: ızgara, depo hazır saati ve Lumoda kuralının kalkışı."""
    for x in _girdiler(g):
        for a in (Ayar(), Ayar(guvenlik_dk=60)):
            for _, _, _, tip, ids, _ in sira.seferler(sira.k1_sira(x, a)):
                beklenen = {*zaman.kalkis_izgarasi(ids, tip, x, a), float(DEPO_HAZIR_DK),
                            zaman.lumoda_kalkisi(ids[0], tip, x)}
                assert pencere.kalkis_adaylari(ids, tip, x, a) == sorted(beklenen, reverse=True)


@pytest.mark.parametrize("konum, sec", [
    ([(41.00, 29.00), (41.01, 29.01), (41.10, 28.80)], ["T000001", "T000000", "T000002"]),
    ([(41.00, 29.00), (41.06, 29.10), (41.10, 28.80)], ["T000000", "T000002", "T000001"]),
])
def test_k2_esit_ihlalde_ucuz_aday(konum, sec):
    """T000000 ve T000001'in pencereleri 20 dk: biri her sırada geç kalır. Öne alma adaylarının
    hepsi bir ihlalli; seçilen, adaylar arasında (ihlal, TL) en küçüğüdür."""
    t = tek_sefer_girdisi(3, konum=konum, pencere=[(360, 380), (360, 380), (360, 840)], sira=[0, 1, 2])
    a = Ayar()
    (tarih, rota_no, kaynak, tip, r, p), = sira.seferler(sira.k1_sira(t, a))
    adaylar, gorulen = [], set()
    while tuple(r) not in gorulen:
        gorulen.add(tuple(r))
        k = pencere.kalkis(r, p, tip, t, a)
        tl = zaman.plan_seferleri(sira.plan_kur([(tarih, rota_no, kaynak, tip, k, r, p)], pd.DataFrame()), t).tl.iloc[0]
        adaylar.append((zaman.cizelge(r, p, tip, k, t).ihlal, tl, list(r)))
        j = pencere.ilk_ihlal(r, p, tip, k, t, 0)
        if j in (None, 0):
            break
        r = r[:j - 1] + [r[j], r[j - 1]] + r[j + 1:]
    assert len(adaylar) == 3 and {x[0] for x in adaylar} == {1}
    assert len({round(x[1], 6) for x in adaylar}) == 3
    assert _sira(pencere.k2_pencere(t, a)) == min(adaylar)[2] == sec


def test_k2_belirlenimci(g):
    for x in (g, tek_sefer_girdisi(10, tohum=5), _one_alma_oyuncagi()):
        a = Ayar(guvenlik_dk=30)
        p = pencere.k2_pencere(x, a)
        for tohum in (1, 2):
            pd.testing.assert_frame_equal(pencere.k2_pencere(_karistir(x, tohum), a), p)


def test_kayit():
    k1, k2 = kollar.KOLLAR["K1"], kollar.KOLLAR["K2"]
    assert isinstance(k1, kollar.Kol) and isinstance(k2, kollar.Kol)
    assert not k1.kalibre_edilir and k1.izgara() == [Ayar()]
    assert k2.kalibre_edilir
    assert [a.guvenlik_dk for a in k2.izgara()] == list(sabitler.IZGARA_GUVENLIK_DK)
    assert all(a == Ayar(guvenlik_dk=a.guvenlik_dk) for a in k2.izgara())
    assert 0 in sabitler.IZGARA_GUVENLIK_DK


@pytest.mark.veri
def test_k2_veride_gecerli(veri):
    """Bir kalibrasyon pazartesisi: K2 geçerli, seferler K0'ınki, sefer başına ihlal K1'inkini aşmaz."""
    v = girdi.kol_girdisi(veri, [pd.Timestamp("2023-03-06")])
    k2 = pencere.k2_pencere(v, Ayar())
    _ayni_seferler(k2, kollar.k0_lumoda(v))
    denetim.plan_denetle(k2, v)
    s1, s2 = zaman.plan_seferleri(sira.k1_sira(v, Ayar()), v), zaman.plan_seferleri(k2, v)
    assert (s2.ihlal.to_numpy() <= s1.ihlal.to_numpy()).all()

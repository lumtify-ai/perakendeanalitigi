"""K3 Birleştirme (`rota_opt.birlestirme`): tasarruf yöntemiyle (Clarke-Wright) şehirler arası
birleştirme; kapasite, tip, pencere (R14: pay 0'daki ihlal artmaz), sürüş ve TL koşullarıyla."""

import dataclasses

import numpy as np
import pandas as pd
import pytest

from oyuncak import ADAPAZARI, ISTANBUL, IZMIT, PAZARTESILER, TEK_GUN, sehir_girdisi, tek_sefer_girdisi
from rota_opt import birlestirme, denetim, girdi, kollar, pencere, sabitler, zaman
from rota_opt.ayar import Ayar
from test_k1 import _karistir, _yalniz_parsiyel

EPS = sabitler.EPS
PARSIYEL = sabitler.PARSIYEL


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, PAZARTESILER)


def _koridor(pencere_=(360, 840)):
    """Gebze'nin doğusunda aynı koridorda iki şehir: İzmit (T000000) ve Adapazarı (T000001).
    Lumoda şehirleri birleştirmez: iki sefer."""
    return sehir_girdisi([{"yer": IZMIT, "pencere": pencere_}, {"yer": ADAPAZARI, "pencere": pencere_}])


def _buyuk():
    """İzmit'te `max_arac_tipi` kamyonet (4 palet) olan mağazaya 10 paletlik teslimat (T000000) ve
    Adapazarı'nda 1 paletlik teslimat (T000001). Lumoda'nın kuralı: 4 + 4 dolu parça, 2 kalan."""
    return sehir_girdisi([{"yer": IZMIT, "palet": 10, "max_arac_tipi": "kamyonet"},
                          {"yer": ADAPAZARI, "palet": 1}])


def _girdiler(g):
    return [g, _koridor(), _koridor((360, 400)), _buyuk(), tek_sefer_girdisi(10, tohum=3),
            sehir_girdisi([{"yer": IZMIT}, {"yer": ADAPAZARI, "pencere": (360, 600)},
                           {"yer": ISTANBUL, "palet": 3}, {"yer": IZMIT, "palet": 2}])]


def _rotalar(plan) -> list[tuple[str, list[str], list[float]]]:
    """(tip, duraklar, paylar), (tarih, rota_no) sırasıyla."""
    r = plan[plan.arac_tipi != PARSIYEL].sort_values(["tarih", "rota_no", "sira"])
    return [(d.arac_tipi.iloc[0], list(d.teslimat_id), list(d.pay))
            for _, d in r.groupby(["tarih", "rota_no"], sort=True)]


def _yuk(ids, pay, x):
    b = zaman.baglam(x)
    return sum(p * np.array([b.teslimat[t].palet, b.teslimat[t].hacim_dm3, b.teslimat[t].agirlik_kg])
               for t, p in zip(ids, pay))


def _gun_ihlali(plan, x) -> pd.Series:
    s = zaman.plan_seferleri(plan, x)
    return s.groupby("tarih").ihlal.sum()


@pytest.mark.parametrize("guvenlik", [0, 120])
def test_k3_kapasite_ve_tip(g, guvenlik):
    """Her plan denetimden geçer; her rotanın tipi yükünü taşıyan en küçük uygun tip."""
    a = Ayar(guvenlik_dk=guvenlik)
    for x in _girdiler(g):
        plan = birlestirme.k3_birlestirme(x, a)
        assert list(plan.columns) == list(kollar.PLAN_SUTUNLARI)
        denetim.plan_denetle(plan, x)
        r = plan[plan.arac_tipi != PARSIYEL]
        for _, d in r.groupby(["tarih", "rota_no"]):
            assert list(d.sira) == list(range(1, len(d) + 1))
            assert d.cikis_dk.notna().sum() == 1 and pd.notna(d.cikis_dk.iloc[0])
        for tip, ids, pay in _rotalar(plan):
            assert tip == zaman.uygun_tipler(_yuk(ids, pay, x), ids, x)[0]
        for _, d in r.groupby("tarih"):  # rota_no 0'dan, ilk durağın teslimat_id sırasıyla
            ilk = d[d.sira == 1].sort_values("rota_no")
            assert list(ilk.rota_no) == list(range(len(ilk)))
            assert list(ilk.teslimat_id) == sorted(ilk.teslimat_id)


def test_k3_sehirleri_birlestirir():
    """Aynı koridorda iki şehir: pencereler uyumluyken tek sefer olur (Lumoda'da iki), ikisinin de
    40 dakikalık penceresi aynı saatte kapanırken hiçbir sırada ikisine de yetişilmez, birleşmez."""
    x = _koridor()
    assert kollar.k0_lumoda(x).rota_no.nunique() == 2
    plan = birlestirme.k3_birlestirme(x, Ayar())
    (tip, ids, pay), = _rotalar(plan)
    assert sorted(ids) == ["T000000", "T000001"] and pay == [1.0, 1.0]
    assert zaman.plan_seferleri(plan, x).ihlal.sum() == 0
    assert zaman.plan_tl(plan, x)["toplam"] < zaman.plan_tl(kollar.k0_lumoda(x), x)["toplam"]

    x = _koridor((360, 400))
    for r in (["T000000", "T000001"], ["T000001", "T000000"]):
        assert pencere.kalkis(r, [1.0, 1.0], "kamyonet", x, Ayar()).ihlal0 > 0
    assert sorted(ids for _, ids, _ in _rotalar(birlestirme.k3_birlestirme(x, Ayar()))) == [
        ["T000000"], ["T000001"]]


def test_k3_surus_siniri():
    """Haftalık sürüş sınırı tek duraklı rotaları sığdırıp birleşiği aşınca birleşme durur; aynı
    şeyi `surus_payi` sınırı değiştirmeden yapar."""
    x = _koridor()
    tek = [zaman.cizelge([t], [1.0], "kamyonet", 1080.0, x).surus_dk for t in ("T000000", "T000001")]
    birlesik = zaman.cizelge(["T000000", "T000001"], [1.0, 1.0], "kamyonet", 1080.0, x).surus_dk
    assert max(tek) < birlesik
    sinir = (max(tek) + birlesik) / 2
    kural = x.surucu_kurali.assign(haftalik_surus_dk=sinir)
    kisa = dataclasses.replace(x, surucu_kurali=kural)
    assert len(_rotalar(birlestirme.k3_birlestirme(kisa, Ayar()))) == 2
    assert len(_rotalar(birlestirme.k3_birlestirme(x, Ayar()))) == 1
    haftalik = float(x.surucu_kurali.haftalik_surus_dk.iloc[0])
    pay = haftalik / ((max(tek) + birlesik) / 2) - 1
    assert len(_rotalar(birlestirme.k3_birlestirme(x, Ayar(surus_payi=pay)))) == 2


@pytest.mark.parametrize("guvenlik", [0, 60, 240])
def test_k3_ihlal_k2den_fazla_degil(g, guvenlik):
    """Gün başına planlanan ihlal (pay 0) K2'ninkini aşmaz."""
    a = Ayar(guvenlik_dk=guvenlik)
    for x in _girdiler(g):
        k2 = _gun_ihlali(pencere.k2_pencere(x, a), x)
        k3 = _gun_ihlali(birlestirme.k3_birlestirme(x, a), x)
        gun = k2.index.union(k3.index)
        assert (k3.reindex(gun, fill_value=0) <= k2.reindex(gun, fill_value=0)).all()


def test_k3_payi_dusuren_birlesme_kabul():
    """R14: birleşme yalnız pay 0'daki ihlali artırırsa reddedilir; tutturulan payı düşürmesi
    engel değildir. Pencereler 360–600: tek duraklı rotalar 240 dk payı tutturur, birleşik 120'yi
    tutar 180'i tutmaz, pay 0'da ihlalsizdir. 240'ta da birleşir ve bitişte R7'nin basamaklarıyla
    120'yi tutturur."""
    x = _koridor((360, 600))
    for t in ("T000000", "T000001"):
        assert pencere.kalkis([t], [1.0], "kamyonet", x, Ayar(guvenlik_dk=240)).pay_dk == 240
    for r in (["T000000", "T000001"], ["T000001", "T000000"]):
        k = pencere.kalkis(r, [1.0, 1.0], "kamyonet", x, Ayar(guvenlik_dk=240))
        assert (k.pay_dk, k.ihlal0) == (120, 0)
    for gv in (240, 120, 0):
        plan = birlestirme.k3_birlestirme(x, Ayar(guvenlik_dk=gv))
        (tip, ids, pay), = _rotalar(plan)
        k = pencere.kalkis(ids, pay, tip, x, Ayar(guvenlik_dk=gv))
        assert k.pay_dk == min(gv, 120) and plan.cikis_dk.iloc[0] == k.cikis_dk


def test_k3_parsiyel_kumesi_lumoda(g):
    """Parsiyel satırlar Lumoda'nınkiyle aynı; rotalı teslimatlar Lumoda'nın rotalılarıdır."""
    for x in (g, _yalniz_parsiyel(g)):
        k0, k3 = kollar.k0_lumoda(x), birlestirme.k3_birlestirme(x, Ayar())
        pd.testing.assert_frame_equal(k3[k3.arac_tipi == PARSIYEL].reset_index(drop=True),
                                      k0[k0.arac_tipi == PARSIYEL].reset_index(drop=True))
        assert set(k3.teslimat_id[k3.arac_tipi != PARSIYEL]) == set(k0.teslimat_id[k0.arac_tipi != PARSIYEL])
        denetim.plan_denetle(k3, x)
    x = _yalniz_parsiyel(g)
    pd.testing.assert_frame_equal(birlestirme.k3_birlestirme(x, Ayar()), kollar.k0_lumoda(x))


def test_k3_buyuk_teslimat_bolunur():
    """10 palet, mağazanın en büyük tipi kamyonet (4): Lumoda'nın kuralıyla 4 + 4 dolu parça sabit
    tek duraklı rota olur; yalnız 2 paletlik kalan parça birleşmeye girer ve Adapazarı'yla birleşir."""
    x = _buyuk()
    k0 = kollar.k0_lumoda(x)
    assert sorted(k0.pay[k0.teslimat_id == "T000000"]) == [0.2, 0.4, 0.4]
    plan = birlestirme.k3_birlestirme(x, Ayar())
    denetim.plan_denetle(plan, x)
    rotalar = sorted((sorted(zip(ids, pay)), tip) for tip, ids, pay in _rotalar(plan))
    assert rotalar == [([("T000000", 0.2), ("T000001", 1.0)], "kamyonet"),
                       ([("T000000", 0.4)], "kamyonet"), ([("T000000", 0.4)], "kamyonet")]


def test_baslangic_bolme_kurali():
    """Başlangıç: dolu parçalar sabit, kalan parça (Lumoda'nın `while kalan > parca`'sıyla: 8 palette
    4 + 4, kalan 4) birleşmeye girer; sığan teslimat tek parça."""
    x = sehir_girdisi([{"yer": IZMIT, "palet": 8, "max_arac_tipi": "kamyonet"},
                       {"yer": ADAPAZARI, "palet": 3, "max_arac_tipi": "kamyonet"}])
    sabit, aday = birlestirme.baslangic(TEK_GUN, x, Ayar())
    assert [(r.duraklar, r.paylar, r.tip) for r in sabit] == [(("T000000",), (0.5,), "kamyonet")]
    assert [(r.duraklar, r.paylar) for r in aday] == [(("T000000",), (0.5,)), (("T000001",), (1.0,))]


def test_tasarruflar():
    """s = km(D,a) + km(b,D) − λ km(a,b), yalnız s > 0, sıra (−s, a, b)."""
    x = sehir_girdisi([{"yer": IZMIT}, {"yer": ADAPAZARI}, {"yer": ISTANBUL}])
    b = zaman.baglam(x)
    ids = ["T000002", "T000000", "T000001"]
    km = {t: b.teslimat[t].hedef_no for t in ids}
    for lam in (1.0, 1.6):
        s = birlestirme.tasarruflar(ids, x, Ayar(tasarruf_lambda=lam))
        beklenen = []
        for p in sorted(ids):
            for q in sorted(ids):
                if p != q:
                    v = b.km[b.depo][km[p]] + b.km[km[q]][b.depo] - lam * b.km[km[p]][km[q]]
                    if v > EPS:
                        beklenen.append((v, p, q))
        beklenen.sort(key=lambda z: (-z[0], z[1], z[2]))
        assert [(p, q) for _, p, q in s] == [(p, q) for _, p, q in beklenen]
        assert np.allclose([v for v, _, _ in s], [v for v, _, _ in beklenen])
    # İstanbul batıda, koridor doğuda: λ büyüyünce İstanbul'la çiftlerin tasarrufu sıfırın altına iner
    s1 = birlestirme.tasarruflar(ids, x, Ayar(tasarruf_lambda=1.0))
    s2 = birlestirme.tasarruflar(ids, x, Ayar(tasarruf_lambda=1.6))
    assert len(s2) < len(s1)


def test_rota_tl_sefer_tl_ile_ayni(g):
    """Birleşmenin TL'si planın sefer TL'siyle aynı (kiralık primi yok: tek rota öz araçtır)."""
    x = _koridor()
    for ids in (["T000000"], ["T000001"], ["T000000", "T000001"]):
        r = birlestirme.rota_kur(tuple(ids), (1.0,) * len(ids), x, Ayar())
        assert r is not None
        assert abs(r.tl - pencere.sefer_tl(TEK_GUN, 0, "DEPO", r.tip, r.cikis_dk, ids, [1.0] * len(ids), x)) < 1e-6
        k = pencere.kalkis(ids, [1.0] * len(ids), r.tip, x, Ayar())
        assert (r.cikis_dk, r.ihlal) == (k.cikis_dk, k.ihlal0)


def test_birlestir_yalniz_uclar():
    """(a, b) yalnız a bir rotanın son, b başka bir rotanın ilk durağıyken birleştirir; yön
    çevrilmez. `tekil_tl` tek duraklı rotanın TL'sinin yerine geçer."""
    x = sehir_girdisi([{"yer": IZMIT}, {"yer": ADAPAZARI}, {"yer": IZMIT}])
    a = Ayar()
    iki = birlestirme.rota_kur(("T000000", "T000001"), (1.0, 1.0), x, a)
    tek = birlestirme.rota_kur(("T000002",), (1.0,), x, a)
    bas = [iki, tek]
    assert birlestirme.birlestir(bas, [(1.0, "T000000", "T000002")], x, a) == bas
    assert birlestirme.birlestir(bas, [(1.0, "T000002", "T000001")], x, a) == bas
    son = birlestirme.birlestir(bas, [(1.0, "T000002", "T000000")], x, a)
    assert [r.duraklar for r in son] == [("T000002", "T000000", "T000001")]
    son = birlestirme.birlestir(bas, [(1.0, "T000001", "T000002")], x, a)
    assert [r.duraklar for r in son] == [("T000000", "T000001", "T000002")]
    # tek duraklı rota kendi başına çok ucuzsa (K4'ün parsiyeli) birleşme TL'yi düşürmez
    assert birlestirme.birlestir(bas, [(1.0, "T000001", "T000002")], x, a,
                                 tekil_tl={"T000002": 1.0}) == bas


def test_birlestir_ihlal_artmaz():
    """R14: hiçbir payı tutmayan parça (İzmit'in penceresi başlamadan kapanır: her
    kalkışta 1 ihlal) Adapazarı'yla birleşince pay 0'daki ihlal parçalarınkinin toplamını (1)
    aşıyorsa birleşmez; aşmıyorsa birleşir."""
    a = Ayar()
    for pencere_b, birlesir in (((360, 400), False), ((360, 840), True)):
        x = sehir_girdisi([{"yer": IZMIT, "pencere": (500, 400)}, {"yer": ADAPAZARI, "pencere": pencere_b}])
        ra = birlestirme.rota_kur(("T000000",), (1.0,), x, a)
        rb = birlestirme.rota_kur(("T000001",), (1.0,), x, a)
        assert (ra.ihlal, rb.ihlal) == (1, 0)
        m = pencere.kalkis(["T000000", "T000001"], [1.0, 1.0], "kamyonet", x, a)
        assert m.pay_dk is None and m.ihlal0 == (1 if birlesir else 2)
        son = birlestirme.birlestir([ra, rb], [(1.0, "T000000", "T000001")], x, a)
        assert [r.duraklar for r in son] == ([("T000000", "T000001")] if birlesir else
                                             [("T000000",), ("T000001",)])


def test_k3_bitis_k2_sefer_adimi(g, monkeypatch):
    """Bitiş: her rotanın sırası ve kalkışı K2'nin sefer adımının (`pencere.sefer_sec`) çıktısı."""
    asil, donen = pencere.sefer_sec, []

    def kayitli(*args, **kw):
        donen.append(asil(*args, **kw))
        return donen[-1]

    monkeypatch.setattr(pencere, "sefer_sec", kayitli)
    a = Ayar(guvenlik_dk=60)
    for x in (g, _buyuk(), tek_sefer_girdisi(6, tohum=4)):
        donen.clear()
        plan = birlestirme.k3_birlestirme(x, a)
        r = plan[plan.arac_tipi != PARSIYEL]
        rotalar = sorted((tuple(d.teslimat_id), tuple(d.pay), float(d.cikis_dk.iloc[0]))
                         for _, d in r.groupby(["tarih", "rota_no"]))
        assert rotalar == sorted((tuple(dr), tuple(pr), float(k)) for dr, pr, k in donen)


def test_k3_belirlenimci(g):
    a = Ayar(guvenlik_dk=30)
    for x in (g, _koridor(), _buyuk(), tek_sefer_girdisi(10, tohum=5)):
        p = birlestirme.k3_birlestirme(x, a)
        for tohum in (1, 2):
            pd.testing.assert_frame_equal(birlestirme.k3_birlestirme(_karistir(x, tohum), a), p)


def test_kayit():
    k3 = kollar.KOLLAR["K3"]
    assert isinstance(k3, kollar.Kol) and k3.kalibre_edilir
    assert [a.guvenlik_dk for a in k3.izgara()] == list(sabitler.IZGARA_GUVENLIK_DK)
    assert all(a == Ayar(guvenlik_dk=a.guvenlik_dk) for a in k3.izgara())


@pytest.mark.veri
def test_k3_veride_gecerli(veri):
    """Bir kalibrasyon pazartesisi: K3 geçerli, parsiyeli Lumoda'nınki, gün ihlali K2'ninkini
    aşmaz."""
    v = girdi.kol_girdisi(veri, [pd.Timestamp("2023-03-06")])
    k0, k3 = kollar.k0_lumoda(v), birlestirme.k3_birlestirme(v, Ayar())
    denetim.plan_denetle(k3, v)
    pd.testing.assert_frame_equal(k3[k3.arac_tipi == PARSIYEL].reset_index(drop=True),
                                  k0[k0.arac_tipi == PARSIYEL].reset_index(drop=True))
    assert _gun_ihlali(k3, v).sum() <= _gun_ihlali(pencere.k2_pencere(v, Ayar()), v).sum()

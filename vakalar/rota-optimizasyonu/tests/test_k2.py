"""K2 Pencere (`rota_opt.pencere`): K1'in seferleri; sıra ve kalkış teslim penceresine göre."""

import dataclasses

import pandas as pd
import pytest

from oyuncak import PAZARTESILER, TEK_GUN, karistir, tek_sefer_girdisi, yalniz_parsiyel
from perakende_veri.lojistik.sabitler import DEPO_HAZIR_DK
from rota_opt import denetim, girdi, kollar, pencere, sabitler, sira, zaman
from rota_opt.ayar import Ayar
from test_k1 import _ayni_seferler, _sira

EPS = sabitler.EPS
SEC0 = ["T000001", "T000000", "T000002"]
SEC1 = ["T000000", "T000002", "T000001"]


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


@pytest.mark.parametrize("guvenlik", [0, 60, 240, 360])
def test_k2_ihlal_k1den_fazla_degil(g, guvenlik):
    """Sefer başına planlanan ihlal (pay 0) K1'inkini aşmaz; büyük payda da (R7)."""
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


def _basamakli(ids, pay, tip, x, guvenlik):
    """R7'nin kalkışı, `pencere`'den bağımsız: (kalkış, tutturulan pay ya da None)."""
    paylar = [guvenlik, *sorted((p for p in sabitler.IZGARA_GUVENLIK_DK if p < guvenlik), reverse=True)]
    for p in paylar:
        e = zaman.en_gec_kalkis(ids, pay, tip, x, Ayar(guvenlik_dk=p))
        if e is not None:
            return e, p
    adaylar = {*zaman.kalkis_izgarasi(ids, tip, x, Ayar()), float(DEPO_HAZIR_DK),
               zaman.lumoda_kalkisi(ids[0], tip, x)}
    c = {k: zaman.cizelge(ids, pay, tip, k, x) for k in adaylar}
    tl = {k: pencere.sefer_tl(pd.Timestamp("2023-01-02"), 0, "DEPO", tip, k, ids, pay, x) for k in adaylar}
    en_az = min(v.ihlal for v in c.values())
    ucuz = min(tl[k] for k in adaylar if c[k].ihlal == en_az)
    return min(k for k in adaylar if c[k].ihlal == en_az and tl[k] <= ucuz + EPS), None


@pytest.mark.parametrize("guvenlik", [0, 60, 240])
def test_k2_kalkis_basamakli(g, guvenlik):
    """K2'nin kalkışı R7'nin üç basamağıyla: kendi payında en geç ihlalsiz; yoksa ihlalsiz kalkışı
    olan en büyük küçük payınki; o da yoksa pay 0'da en az ihlal, sonra düşük TL, sonra erken."""
    a = Ayar(guvenlik_dk=guvenlik)
    for x in _girdiler(g):
        k2 = pencere.k2_pencere(x, a)
        r = k2[k2.arac_tipi != sabitler.PARSIYEL]
        for _, d in r.groupby(["tarih", "rota_no"]):
            ids, pay, tip = list(d.teslimat_id), list(d.pay), d.arac_tipi.iloc[0]
            k, p = _basamakli(ids, pay, tip, x, guvenlik)
            assert d.cikis_dk.iloc[0] == k
            assert pencere.kalkis(ids, pay, tip, x, a)[:2] == (k, p)
            assert k >= DEPO_HAZIR_DK - EPS


def test_k2_pay_tutmayan_pencere_kucuk_paya_duser():
    """Pencere 360–460: pay ≤ 100 dk tutar (en erken teslim pencere başı). 240'ta sefer ızgaranın
    tutan en büyük payına (90) düşer ve onun en geç ihlalsiz kalkışını alır."""
    t = tek_sefer_girdisi(1, pencere=[(360, 460)])
    ids, pay, tip = ["T000000"], [1.0], "tir"
    assert zaman.en_gec_kalkis(ids, pay, tip, t, Ayar(guvenlik_dk=90)) is not None
    assert zaman.en_gec_kalkis(ids, pay, tip, t, Ayar(guvenlik_dk=120)) is None
    for guvenlik in (120, 240, 360):
        k = pencere.kalkis(ids, pay, tip, t, Ayar(guvenlik_dk=guvenlik))
        assert k == (zaman.en_gec_kalkis(ids, pay, tip, t, Ayar(guvenlik_dk=90)), 90, 0)
        assert _sira(pencere.k2_pencere(t, Ayar(guvenlik_dk=guvenlik))) == ids
        assert pencere.k2_pencere(t, Ayar(guvenlik_dk=guvenlik)).cikis_dk.iloc[0] == k.cikis_dk
    assert pencere.kalkis(ids, pay, tip, t, Ayar(guvenlik_dk=60)).pay_dk == 60


def test_k2_buyuk_pay_gec_kalkmaz(g):
    """R7'nin ilkesi: bir sıranın g payındaki kalkışı, 1. basamağın uyduğu hiçbir küçük paydakinden
    geç değildir; tutturulan pay g büyüdükçe azalmaz."""
    x_ler = [*_girdiler(g), tek_sefer_girdisi(1, pencere=[(360, 460)]),
             tek_sefer_girdisi(4, tohum=8, pencere=[(360, 420), (360, 700), (400, 520), (360, 840)])]
    bakilan = 0
    for x in x_ler:
        for _, _, _, tip, ids, pay in sira.seferler(sira.k1_sira(x, Ayar())):
            onceki = None
            for gv in sabitler.IZGARA_GUVENLIK_DK:
                k = pencere.kalkis(ids, pay, tip, x, Ayar(guvenlik_dk=gv))
                for kucuk in (p for p in sabitler.IZGARA_GUVENLIK_DK if p < gv):
                    e = zaman.en_gec_kalkis(ids, pay, tip, x, Ayar(guvenlik_dk=kucuk))
                    if e is not None:
                        assert k.cikis_dk <= e + EPS
                        bakilan += 1
                if onceki is not None and onceki.pay_dk is not None:
                    assert k.pay_dk is not None and k.pay_dk >= onceki.pay_dk
                onceki = k
    assert bakilan > 100


def test_k2_secim_once_pay_sonra_ihlal():
    """Sıralar arasında önce tutturulan pay, sonra pay 0'daki ihlal, sonra TL. İki oyuncakta TL'si
    aynı ya da düşük olan K1 sırası, daha büyük payı ya da daha az ihlali olan adaya yenilir."""
    t = tek_sefer_girdisi(2, konum=[(41.00, 29.00), (41.02, 29.03)], pencere=[(360, 840), (360, 600)],
                          sira=[0, 1])
    a = Ayar(guvenlik_dk=240)
    (tarih, rota_no, kaynak, tip, r, p), = sira.seferler(sira.k1_sira(t, a))
    assert r == ["T000000", "T000001"]
    k1, k2 = pencere.kalkis(r, p, tip, t, a), pencere.kalkis(r[::-1], p, tip, t, a)
    assert (k1.pay_dk, k2.pay_dk) == (180, 240)
    assert pencere.sefer_tl(tarih, rota_no, kaynak, tip, k1.cikis_dk, r, p, t) <=         pencere.sefer_tl(tarih, rota_no, kaynak, tip, k2.cikis_dk, r[::-1], p, t) + EPS
    assert _sira(pencere.k2_pencere(t, a)) == ["T000001", "T000000"]

    t = tek_sefer_girdisi(3, konum=[(41.00, 29.00), (41.06, 29.10), (41.10, 28.80)],
                          pencere=[(360, 840), (360, 380), (360, 400)], sira=[0, 1, 2])
    a = Ayar()
    (tarih, rota_no, kaynak, tip, r, p), = sira.seferler(sira.k1_sira(t, a))
    secilen = ["T000001", "T000002", "T000000"]
    k1, ks = pencere.kalkis(r, p, tip, t, a), pencere.kalkis(secilen, p, tip, t, a)
    assert (k1.pay_dk, k1.ihlal0, ks.pay_dk, ks.ihlal0) == (None, 2, None, 1)
    assert pencere.sefer_tl(tarih, rota_no, kaynak, tip, k1.cikis_dk, r, p, t) <=         pencere.sefer_tl(tarih, rota_no, kaynak, tip, ks.cikis_dk, secilen, p, t) + EPS
    assert _sira(pencere.k2_pencere(t, a)) == secilen


def _r11_oyuncagi():
    return tek_sefer_girdisi(3, tohum=18, pencere=[(360, 400), (360, 600), (360, 520)])


def test_k2_buyuk_pay_kucuk_payin_sirasini_bulur():
    """R11: 240'ın kendi öne alma dizisi ihlalsiz kalkışı olan sıra bulamaz (ilk durak 240'ı
    tutmayınca dizi biter); 30'un dizisi bulur. K2 240'ta o sırayı seçer; sırası ve pay 0'daki
    ihlali 30'dakinden kötü değildir."""
    t = _r11_oyuncagi()
    (tarih, rota_no, kaynak, tip, r, p), = sira.seferler(sira.k1_sira(t, Ayar()))
    a240, a30 = Ayar(guvenlik_dk=240), Ayar(guvenlik_dk=30)
    tek = pencere.sefer_sec(tarih, rota_no, kaynak, tip, r, p, t, a240, paylar_listesi=[240])
    k_tek = pencere.kalkis(tek[0], tek[1], tip, t, a240)
    assert k_tek.pay_dk is None and k_tek.ihlal0 == 1
    bulunan = ("T000000", "T000002", "T000001")
    assert bulunan not in [x[0] for x in pencere.one_alma_dizisi(r, p, tip, t, a240)]
    assert bulunan in [x[0] for x in pencere.one_alma_dizisi(r, p, tip, t, a30)]
    k2_240, k2_30 = pencere.k2_pencere(t, a240), pencere.k2_pencere(t, a30)
    assert tuple(_sira(k2_240)) == bulunan
    k240 = pencere.kalkis(list(bulunan), p, tip, t, a240)
    k30 = pencere.kalkis(_sira(k2_30), p, tip, t, a30)
    assert k240.pay_dk is not None and k240.pay_dk >= k30.pay_dk
    assert zaman.plan_seferleri(k2_240, t).ihlal.iloc[0] <= zaman.plan_seferleri(k2_30, t).ihlal.iloc[0] == 0


def test_one_alma_dizisi_kendi_payiyla(g):
    """q payının dizisi: her adımda adayın q'daki kalkışında, q payıyla ilk ihlalli durak bir öne
    alınır; dizi ilk durakta, ihlal bitince ya da tekrar eden sırada biter."""
    adim = 0
    for x in [*_girdiler(g), _r11_oyuncagi()]:
        for _, _, _, tip, ids, pay in sira.seferler(sira.k1_sira(x, Ayar())):
            for q in sabitler.IZGARA_GUVENLIK_DK:
                a = Ayar(guvenlik_dk=q)
                dizi = pencere.one_alma_dizisi(ids, pay, tip, x, a)
                assert dizi[0] == (tuple(ids), tuple(pay))
                for (r, p), (r2, p2) in zip(dizi, dizi[1:]):
                    k = pencere.kalkis(list(r), list(p), tip, x, a)
                    j = pencere.ilk_ihlal(list(r), list(p), tip, k.cikis_dk, x, q)
                    assert j is not None and j > 0
                    assert r2 == r[:j - 1] + (r[j], r[j - 1]) + r[j + 1:]
                    adim += 1
                assert len({r for r, _ in dizi}) == len(dizi)
    assert adim > 20


def test_k2_pay_buyudukce_plan_riskli_olmaz(g):
    """R7 + R11, plan düzeyinde: ızgara boyunca g büyüdükçe her seferin tutturduğu pay azalmaz,
    pay 0'da planlanan ihlali artmaz."""
    x_ler = [*_girdiler(g), _r11_oyuncagi(),
             tek_sefer_girdisi(5, tohum=3, pencere=[(360, 600), (360, 520), (360, 520), (360, 840), (360, 430)]),
             tek_sefer_girdisi(4, tohum=17, pencere=[(360, 700), (360, 470), (360, 430), (360, 840)])]
    for x in x_ler:
        onceki = None
        for gv in sabitler.IZGARA_GUVENLIK_DK:
            a = Ayar(guvenlik_dk=gv)
            plan = pencere.k2_pencere(x, a)
            ihlal = zaman.plan_seferleri(plan, x).ihlal.to_numpy()
            pay = [pencere.kalkis(ids, py, tip, x, a).pay_dk for _, _, _, tip, ids, py in sira.seferler(plan)]
            pay = [-1 if v is None else v for v in pay]
            if onceki is not None:
                assert (ihlal <= onceki[0]).all(), (gv, ihlal, onceki[0])
                assert all(b >= o for b, o in zip(pay, onceki[1])), (gv, pay, onceki[1])
            onceki = (ihlal, pay)


def test_kalkis_adaylari(g):
    """3. basamağın kalkışları: ızgara, depo hazır saati ve Lumoda kuralının kalkışı."""
    for x in _girdiler(g):
        for a in (Ayar(), Ayar(guvenlik_dk=60)):
            for _, _, _, tip, ids, _ in sira.seferler(sira.k1_sira(x, a)):
                beklenen = {*zaman.kalkis_izgarasi(ids, tip, x, a), float(DEPO_HAZIR_DK),
                            zaman.lumoda_kalkisi(ids[0], tip, x)}
                assert pencere.kalkis_adaylari(ids, tip, x, a) == sorted(beklenen, reverse=True)


@pytest.mark.parametrize("konum, sec", [
    ([(41.00, 29.00), (41.01, 29.01), (41.10, 28.80)], SEC0),
    ([(41.00, 29.00), (41.06, 29.10), (41.10, 28.80)], SEC1),
])
def test_k2_esit_ihlalde_ucuz_aday(konum, sec):
    """T000000 ve T000001'in pencereleri 20 dk: biri her sırada geç kalır, hiçbir payda ihlalsiz
    kalkış yok (3. basamak). Öne alma adaylarının hepsi bir ihlalli; seçilen, adaylar arasında
    (pay 0 ihlali, TL) en küçüğüdür."""
    t = tek_sefer_girdisi(3, konum=konum, pencere=[(360, 380), (360, 380), (360, 840)], sira=[0, 1, 2])
    a = Ayar()
    (tarih, rota_no, kaynak, tip, r, p), = sira.seferler(sira.k1_sira(t, a))
    adaylar, gorulen = [], set()
    while tuple(r) not in gorulen:
        gorulen.add(tuple(r))
        k = pencere.kalkis(r, p, tip, t, a)
        assert k.pay_dk is None
        tl = pencere.sefer_tl(tarih, rota_no, kaynak, tip, k.cikis_dk, r, p, t)
        adaylar.append((zaman.cizelge(r, p, tip, k.cikis_dk, t).ihlal, tl, list(r)))
        j = pencere.ilk_ihlal(r, p, tip, k.cikis_dk, t, 0)
        if j in (None, 0):
            break
        r = r[:j - 1] + [r[j], r[j - 1]] + r[j + 1:]
    assert len(adaylar) == 3 and {x[0] for x in adaylar} == {1}
    assert len({round(x[1], 6) for x in adaylar}) == 3
    assert _sira(pencere.k2_pencere(t, a)) == min(adaylar)[2] == sec


def _r16_oyuncagi(ek_dk: float = 0.0, haftalik: float | None = None):
    """Üç komşu mağaza, K1 sırası T000000 → T000001 → T000002. T000000'ın penceresi geç açılır,
    T000002'ninki erken kapanır: K1 sırası geç kalır, öne alma T000002'yi başa taşır ve o sıra
    ihlalsizdir. `ek_dk` yalnız T000002 → T000000 bacağının planlanan sürüşüne eklenir (yön
    asimetrik: K1 sırası o bacağı kullanmaz); `haftalik` haftalık sürüş sınırının yerine geçer."""
    x = tek_sefer_girdisi(3, konum=[(41.00, 29.00), (41.02, 29.03), (41.04, 29.06)],
                          pencere=[(600, 900), (360, 840), (360, 620)], sira=[0, 1, 2])
    m = x.mesafe.copy()
    m.loc[(m.kaynak == "M103") & (m.hedef == "M101"), "plan_dk"] += ek_dk
    kural = x.surucu_kurali if haftalik is None else x.surucu_kurali.assign(haftalik_surus_dk=haftalik)
    return dataclasses.replace(x, mesafe=m, surucu_kurali=kural)


def test_sefer_sec_surus_sinirini_korur():
    """R16: sefer adımı yalnız planlanan sürüşü × (1 + `surus_payi`) haftalık sınırı aşmayan
    sıraları seçer; hiçbiri geçmezse girdi sırası kalır. Asimetrik bacakla öne alınan sıra sınırı
    aşar, girdi sırası aşmaz."""
    r, p, tip = ["T000000", "T000001", "T000002"], [1.0, 1.0, 1.0], "tir"
    one = ["T000002", "T000000", "T000001"]
    x = _r16_oyuncagi(ek_dk=60.0)
    surus = {tuple(o): zaman.cizelge(list(o), p, tip, 0.0, x).surus_dk
             for o, _ in pencere.aday_siralar(r, p, tip, x, Ayar())}
    assert tuple(one) in surus and surus[tuple(r)] == min(surus.values())
    assert surus[tuple(one)] > surus[tuple(r)] + 60 - EPS
    # sınır bağlamazken öne alınan sıra seçilir (ihlalsiz)
    assert pencere.sefer_sec(TEK_GUN, 0, "DEPO", tip, r, p, x, Ayar())[0] == one
    sinir = surus[tuple(r)] + 30
    for y, a in ((_r16_oyuncagi(60.0, haftalik=sinir), Ayar()),
                 (x, Ayar(surus_payi=float(x.surucu_kurali.haftalik_surus_dk.iloc[0]) / sinir - 1))):
        dr, pr, k = pencere.sefer_sec(TEK_GUN, 0, "DEPO", tip, r, p, y, a)
        assert dr != one
        assert zaman.cizelge(dr, pr, tip, k, y).surus_dk <= sinir + EPS
    # hiçbir sıra geçmez: girdi sırası, kendi kalkışıyla
    y = _r16_oyuncagi(60.0, haftalik=surus[tuple(r)] - 1)
    assert pencere.sefer_sec(TEK_GUN, 0, "DEPO", tip, r, p, y, Ayar()) == (
        r, p, pencere.kalkis(r, p, tip, y, Ayar()).cikis_dk)


def test_k2_belirlenimci(g):
    for x in (g, tek_sefer_girdisi(10, tohum=5), _one_alma_oyuncagi()):
        a = Ayar(guvenlik_dk=30)
        p = pencere.k2_pencere(x, a)
        for tohum in (1, 2):
            pd.testing.assert_frame_equal(pencere.k2_pencere(karistir(x, tohum), a), p)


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


def test_k2_yalniz_parsiyel(g):
    """Rotalı seferi olmayan girdi: K2 geçerli ve K0'ın parsiyel satırlarıyla aynı (uyarısız)."""
    x = yalniz_parsiyel(g)
    k0 = kollar.k0_lumoda(x)
    for a in (Ayar(), Ayar(guvenlik_dk=240)):
        k2 = pencere.k2_pencere(x, a)
        denetim.plan_denetle(k2, x)
        pd.testing.assert_frame_equal(k2, k0)


def test_tl_dataframe_yoluyla_ayni(g):
    """R21: seçimin TL'si (`pencere._tl`, DataFrame'siz) tek seferlik planın `plan_seferleri` TL'sine
    (`pencere.sefer_tl`) eşittir: her araç tipinde, iki kalkışta; öz aracı olmayan tipte ve `DEPO` dışı
    kaynakta kiralık primiyle."""
    kiralik = {"oz_yok": 0, "kaynak": 0}
    for x in (g, tek_sefer_girdisi(6, tohum=4),
              dataclasses.replace(g, filo=g.filo[g.filo.arac_tipi != "kamyon"])):
        b = zaman.baglam(x)
        for tarih, rota_no, _, _, r, p in sira.seferler(kollar.k0_lumoda(x)):
            for tip in b.tipler:
                for kaynak in ("DEPO", "M001"):
                    for k in (float(DEPO_HAZIR_DK), zaman.lumoda_kalkisi(r[0], tip, x) + 60.0):
                        yeni = pencere._tl(tarih, rota_no, kaynak, tip, k, tuple(r), tuple(p), x)
                        assert yeni == pencere.sefer_tl(tarih, rota_no, kaynak, tip, k, r, p, x)
                        kiralik["oz_yok"] += kaynak == "DEPO" and b.arac[tip].oz == 0
                        kiralik["kaynak"] += kaynak != "DEPO"
    assert min(kiralik.values()) > 0


def _kalkis_r32_oncesi(duraklar, paylar, arac_tipi, x, ayar):
    """R32 öncesi `pencere.kalkis` (başvuru): her payda `zaman.en_gec_kalkis`'in ayrı araması, 3.
    basamakta adayların çizelgesi yeniden."""
    for p in pencere.paylar_basamagi(ayar.guvenlik_dk):
        k = zaman.en_gec_kalkis(duraklar, paylar, arac_tipi, x, dataclasses.replace(ayar, guvenlik_dk=p))
        if k is not None:
            return pencere.Kalkis(k, p, 0)
    en_iyi = None
    for k in pencere.kalkis_adaylari(duraklar, arac_tipi, x, ayar):
        c = zaman.cizelge(duraklar, paylar, arac_tipi, k, x)
        if (en_iyi is None or c.ihlal < en_iyi[0]
                or (c.ihlal == en_iyi[0] and c.sure_dk < en_iyi[1] - EPS)
                or (c.ihlal == en_iyi[0] and abs(c.sure_dk - en_iyi[1]) <= EPS and k < en_iyi[2])):
            en_iyi = (c.ihlal, c.sure_dk, k)
    return pencere.Kalkis(en_iyi[2], None, en_iyi[0])


def _r32_girdileri(g):
    from oyuncak import ADAPAZARI, IZMIT, sehir_girdisi
    from test_k4 import ERZURUM
    return [*_girdiler(g),
            tek_sefer_girdisi(7, tohum=9, pencere=[(360, 420), (360, 450), (400, 480), (420, 500),
                                                   (360, 600), (600, 700), (360, 380)]),
            sehir_girdisi([{"yer": IZMIT, "pencere": (360, 400)}, {"yer": ADAPAZARI, "pencere": (360, 400)},
                           {"yer": ERZURUM, "palet": 6, "varis_gun": 3},
                           {"yer": ERZURUM, "palet": 2, "varis_gun": 1, "pencere": (360, 420)}])]


def test_kalkis_r32_eski_yolla_ayni(g, monkeypatch):
    """R32: tek taramalı, mola bandında duran `pencere.kalkis` R32 öncesi yolla birebir aynı (`==`): her
    oyuncakta her Lumoda seferinin ve tersinin bütün ön ekleri, her araç tipi, ızgaranın her payı. Üç
    basamağın hepsi ve mola bandı en az bir kez görülür; `zaman.CizelgeOkuyucu.ihlal` her payda
    `cizelge(..., guvenlik_dk).ihlal`."""
    basamak = {"kendi": 0, "kucuk": 0, "yok": 0, "bant": 0}
    bandinda = zaman.CizelgeOkuyucu.mola_bandinda

    def casus(self, c):
        sonuc = bandinda(self, c)
        basamak["bant"] += sonuc
        return sonuc

    monkeypatch.setattr(zaman.CizelgeOkuyucu, "mola_bandinda", casus)
    for x in _r32_girdileri(g):
        b = zaman.baglam(x)
        for _, _, _, _, r, p in sira.seferler(kollar.k0_lumoda(x)):
            for d, q in ((r, p), (r[::-1], p[::-1])):
                for n in range(1, len(d) + 1):
                    ids, pay = list(d[:n]), list(q[:n])
                    for tip in b.tipler:
                        for gp in sabitler.IZGARA_GUVENLIK_DK:
                            a = Ayar(guvenlik_dk=gp)
                            yeni = pencere.kalkis(ids, pay, tip, x, a)
                            assert yeni == _kalkis_r32_oncesi(ids, pay, tip, x, a)
                            basamak["kendi" if yeni.pay_dk == gp else "yok" if yeni.pay_dk is None
                                    else "kucuk"] += 1
                        for k in zaman.kalkis_izgarasi(ids, tip, x, Ayar())[::7]:
                            c = zaman.cizelge(ids, pay, tip, k, x)
                            for gp in (0, 30, 240):
                                assert (zaman.CizelgeOkuyucu(ids, x).ihlal(c, gp)
                                        == zaman.cizelge(ids, pay, tip, k, x, guvenlik_dk=gp).ihlal)
    assert min(basamak.values()) > 0, basamak


@pytest.fixture(scope="module")
def rota_veri():
    """Yayımlanan katmanın koşucunun okuduğu tabloları (tam `LojistikVeri`'den hafif)."""
    from rota_opt import kosucu
    return kosucu.rota_verisi()


@pytest.mark.veri
@pytest.mark.parametrize("gun", ["2023-01-02", "2023-05-22", "2023-10-09"])
def test_r32_uc_gunde_eski_yolla_ayni(rota_veri, gun, monkeypatch):
    """Review Minor 4 (R32): §4'ün üç gününde K5 (g=60) planı ve TL'si R32 öncesi kalkış yoluyla birebir."""
    import hashlib

    from perakende_veri.lojistik.olc import rota_olc
    from rota_opt import kosucu
    a = Ayar(guvenlik_dk=60)
    yeni = kosucu.plan_kur(kollar.KOLLAR["K5"], a, pd.Timestamp(gun), rota_veri)
    cagri = []

    def eski_kalkis(*x):
        cagri.append(1)
        return _kalkis_r32_oncesi(*x)

    monkeypatch.setattr(pencere, "kalkis", eski_kalkis)
    eski = kosucu.plan_kur(kollar.KOLLAR["K5"], a, pd.Timestamp(gun), rota_veri)
    assert cagri  # eski yol gerçekten koştu

    def ozet(p):
        return hashlib.sha256(p.to_csv(index=False, float_format="%.17g").encode()).hexdigest()

    assert ozet(yeni) == ozet(eski)
    assert rota_olc(yeni, rota_veri, 0).ozet["tl"] == rota_olc(eski, rota_veri, 0).ozet["tl"]

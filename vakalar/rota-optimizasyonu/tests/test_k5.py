"""K5 Birleşik (`rota_opt.yerel`): K4'ün günü üstünde yerel arama (taşı, değiştir, sefer içi 2-opt);
etkilenen rotalar K2'nin sefer adımı ve K4'ün tip kuralıyla yeniden kurulur, ölçüt gün `plan_tl`."""

import dataclasses

import pandas as pd
import pytest

from oyuncak import (ADAPAZARI, ISTANBUL, IZMIT, PAZARTESILER, karistir, sehir_girdisi, tek_sefer_girdisi,
                     yalniz_parsiyel)
from rota_opt import arac, birlestirme, denetim, girdi, kollar, pencere, sabitler, yerel, zaman
from rota_opt.ayar import Ayar

EPS = sabitler.EPS
PARSIYEL = sabitler.PARSIYEL
ERZURUM = ("Erzurum", "Doğu Anadolu", 39.905, 41.265)
ERZINCAN = ("Erzincan", "Doğu Anadolu", 39.750, 39.490)


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, PAZARTESILER)


def _uzak_ikili(carpan):
    """İki uzak şehir ve İzmit; tarife `carpan` katı (uzak teslimat rota ↔ parsiyel)."""
    x = sehir_girdisi([{"yer": ERZURUM, "palet": 6, "varis_gun": 3},
                       {"yer": ERZINCAN, "palet": 6, "varis_gun": 3}, {"yer": IZMIT, "palet": 2}])
    return dataclasses.replace(x, parsiyel_tarife=x.parsiyel_tarife.assign(
        palet_tl=x.parsiyel_tarife.palet_tl * carpan))


def _sehirler():
    """İki İzmit, Adapazarı ve İstanbul (3 palet); K5 K4'ü bir hamleyle iyileştirir."""
    return sehir_girdisi([{"yer": IZMIT}, {"yer": ADAPAZARI, "pencere": (360, 600)},
                          {"yer": ISTANBUL, "palet": 3}, {"yer": IZMIT, "palet": 2}])


def _girdiler(g):
    """Oyuncağın ilk pazartesisinde K5 K4'ü iki hamleyle iyileştirir (İstanbul'un iki rotası)."""
    return [g, tek_sefer_girdisi(6, tohum=4), _uzak_ikili(1.0), _uzak_ikili(2.5), _sehirler()]


def _gunun(plan, tarih):
    return plan[pd.to_datetime(plan.tarih).dt.normalize() == pd.Timestamp(tarih).normalize()]


def _gun_tl(plan, x) -> dict:
    return {pd.Timestamp(t): zaman.plan_tl(_gunun(plan, t), x)["toplam"] for t in x.gunler}


def _gun_ihlal(plan, x) -> dict:
    s = zaman.plan_seferleri(plan, x)
    return {pd.Timestamp(t): int(s.ihlal[s.tarih == pd.Timestamp(t)].sum()) for t in x.gunler}


@pytest.mark.parametrize("guvenlik", [0, 120])
def test_k5_k4ten_pahali_degil(g, guvenlik):
    """Gün başına planlanan TL K4'ünkini aşmaz; en az bir oyuncakta K4'ten ucuzdur."""
    a = Ayar(guvenlik_dk=guvenlik)
    ucuz = 0
    for x in _girdiler(g):
        k4, k5 = _gun_tl(arac.k4_arac(x, a), x), _gun_tl(yerel.k5_birlesik(x, a), x)
        assert k5.keys() == k4.keys()
        for t in k4:
            assert k5[t] <= k4[t] + EPS
        ucuz += sum(k5[t] < k4[t] - 1.0 for t in k4)
    assert ucuz > 0


def test_k5_olcut_plan_tl(g):
    """Aramanın gün TL'si ve ihlali, durumdan kurulan planın `plan_tl`'si ve planlanan ihlali; öz
    filosu olmayan girdide kiralık primi terimi de (her rota kiralık)."""
    a = Ayar()
    kiralik = 0
    for x in [*_girdiler(g), dataclasses.replace(g, filo=g.filo.iloc[0:0])]:
        for tarih in x.gunler:
            gun = yerel.Gun(tarih, x, a)
            for d in (gun.baslangic(), yerel.gun_ara(tarih, x, a).durum):
                tl, ihlal = gun.degerlendir(d)[:2]
                plan = yerel.durum_plani(tarih, d, x, a)
                assert abs(tl - zaman.plan_tl(plan, x)["toplam"]) < 1e-6
                assert ihlal == int(zaman.plan_seferleri(plan, x).ihlal.sum())
                kiralik += zaman.plan_tl(plan, x)["kiralik_rota"]
    assert kiralik > 0


def _hamle_kabul(tarih, eski, yeni, cikan, giren, x, a, tl0, ihlal0):
    """Hamle kabul edilebilir ve iyileştirir mi: yeni rotalar K3'ün 2. ve 4. koşulunu tutar, etkilenen
    rotaların pay 0'daki ihlali (R14; parsiyel 0) artmaz, gün ihlali artmaz, gün TL'si düşer."""
    yeni_r = [birlestirme.rota_kur(d, p, x, a) for d, p in giren]
    if any(r is None or not pencere.surus_siniri_icinde(r.duraklar, r.paylar, r.tip, x, a) for r in yeni_r):
        return False
    eski_ihlal = sum(birlestirme.rota_kur(d, p, x, a).ihlal for d, p in cikan)
    if sum(r.ihlal for r in yeni_r) > eski_ihlal:
        return False
    plan = yerel.durum_plani(tarih, yeni, x, a)
    denetim.plan_denetle(plan, x.alt(set(plan.teslimat_id)))
    if int(zaman.plan_seferleri(plan, x).ihlal.sum()) > ihlal0:
        return False
    return zaman.plan_tl(plan, x)["toplam"] < tl0 - EPS


def _tasimalar(d: "yerel.Durum", uzak: set):
    """Bütün tek taşıma hamleleri, testin kendi sayımıyla: `(yeni durum, çıkan, giren)` (çıkan ve
    giren rota içerikleri; parsiyel içerik sayılmaz)."""
    R = list(d.rotalar)
    for i, (da, pa) in enumerate(R):
        for k in range(len(da)):
            t, p = da[k], pa[k]
            a2 = (da[:k] + da[k + 1:], pa[:k] + pa[k + 1:])
            hedefler = []
            for j, (db, pb) in enumerate(R):
                if j == i or t in db:
                    continue
                for q in range(len(db) + 1):
                    hedefler.append((j, (db[:q] + (t,) + db[q:], pb[:q] + (p,) + pb[q:])))
            for j, b2 in hedefler:
                rot = [b2 if m == j else (a2 if m == i else r) for m, r in enumerate(R)]
                yield (yerel.Durum(tuple(r for r in rot if r[0]), d.parsiyel), [R[i], R[j]],
                       [r for r in (a2, b2) if r[0]])
            if t in uzak:
                rot = [a2 if m == i else r for m, r in enumerate(R)]
                yield (yerel.Durum(tuple(r for r in rot if r[0]), tuple(sorted((*d.parsiyel, t)))),
                       [R[i]], [a2] if a2[0] else [])
    for t in d.parsiyel:
        for j, (db, pb) in enumerate(R):
            for q in range(len(db) + 1):
                b2 = (db[:q] + (t,) + db[q:], pb[:q] + (1.0,) + pb[q:])
                rot = [b2 if m == j else r for m, r in enumerate(R)]
                yield (yerel.Durum(tuple(rot), tuple(x for x in d.parsiyel if x != t)), [R[j]], [b2])


def test_k5_yerel_optimum(g):
    """Yakınsamış (iyileşmesiz turla biten) aramada hiçbir tek taşıma hamlesi kabul edilip gün TL'sini
    düşürmez; taşımalar testin kendi sayımıyla, TL `plan_tl`'yle (aramanın alt sınırı atlanır)."""
    a = Ayar(yerel_tur=50)
    bakilan = 0
    for x in (g, _sehirler(), tek_sefer_girdisi(6, tohum=4), _uzak_ikili(2.5), _uzak_ikili(1.0)):
        uzak = set(kollar.k0_lumoda(x).query("arac_tipi == @PARSIYEL").teslimat_id)
        for tarih in x.gunler:
            s = yerel.gun_ara(tarih, x, a)
            assert s.tur < a.yerel_tur  # iyileşmesiz tur
            plan = yerel.durum_plani(tarih, s.durum, x, a)
            tl0 = zaman.plan_tl(plan, x)["toplam"]
            ihlal0 = int(zaman.plan_seferleri(plan, x).ihlal.sum())
            for yeni, cikan, giren in _tasimalar(s.durum, uzak):
                assert not _hamle_kabul(tarih, s.durum, yeni, cikan, giren, x, a, tl0, ihlal0)
                bakilan += 1
    assert bakilan > 50


@pytest.mark.parametrize("guvenlik", [0, 120])
def test_k5_kisitlar(g, guvenlik):
    """Plan denetimden geçer; gün başına planlanan ihlal K4'ünkini aşmaz; parsiyel Lumoda'nınkinin alt
    kümesi (`itilen` 0); her rota sürüş sınırında (sürüş payı dahil)."""
    for a in (Ayar(guvenlik_dk=guvenlik), Ayar(guvenlik_dk=guvenlik, surus_payi=0.5)):
        for x in _girdiler(g) + [yalniz_parsiyel(g)]:
            k0, k4, k5 = kollar.k0_lumoda(x), arac.k4_arac(x, a), yerel.k5_birlesik(x, a)
            assert list(k5.columns) == list(kollar.PLAN_SUTUNLARI)
            denetim.plan_denetle(k5, x)
            i4, i5 = _gun_ihlal(k4, x), _gun_ihlal(k5, x)
            assert all(i5[t] <= i4[t] for t in i4)
            assert set(k5.teslimat_id[k5.arac_tipi == PARSIYEL]) <= set(k0.teslimat_id[k0.arac_tipi == PARSIYEL])
            r = k5[k5.arac_tipi != PARSIYEL]
            for _, d in r.groupby(["tarih", "rota_no"]):
                assert list(d.sira) == list(range(1, len(d) + 1))
                assert d.cikis_dk.notna().sum() == 1 and pd.notna(d.cikis_dk.iloc[0])
                assert pencere.surus_siniri_icinde(list(d.teslimat_id), list(d.pay), d.arac_tipi.iloc[0], x, a)


def test_k5_tur_siniri(g):
    """`yerel_tur = 0` → K4'le birebir; `yerel_tur = 1` → en çok bir hamle."""
    for x in _girdiler(g):
        a = Ayar(yerel_tur=0)
        pd.testing.assert_frame_equal(yerel.k5_birlesik(x, a), arac.k4_arac(x, a))
    x = g
    tam = yerel.gun_ara(x.gunler[0], x, Ayar(yerel_tur=50))
    assert tam.hamle >= 2
    bir = yerel.gun_ara(x.gunler[0], x, Ayar(yerel_tur=1))
    assert (bir.tur, bir.hamle) == (1, 1)
    tl = {s: zaman.plan_tl(yerel.durum_plani(x.gunler[0], s.durum, x, Ayar()), x)["toplam"] for s in (tam, bir)}
    assert tl[tam] < tl[bir] - EPS


def test_alt_sinir_gecerli(g):
    """Ön elemenin alt sınırı her rota içeriğinin bütün tip seçeneklerinin TL'sini aşmaz."""
    a = Ayar()
    bakilan = 0
    for x in _girdiler(g):
        for tarih in x.gunler:
            gun = yerel.Gun(tarih, x, a)
            for d, p in gun.baslangic().rotalar:
                for k in range(len(d) + 1):
                    icerik = (d[:k] + d[k:][::-1], p[:k] + p[k:][::-1])
                    r = birlestirme.rota_kur(*icerik, x, a)
                    if r is None:
                        assert gun.alt_sinir(icerik) is None
                        continue
                    sec = arac.tip_secenekleri(tarih, r, x, a)
                    assert gun.alt_sinir(icerik) <= min(s.tl for s in sec.values()) + EPS
                    bakilan += 1
    assert bakilan > 20


def test_k5_belirlenimci(g):
    a = Ayar(guvenlik_dk=30)
    for x in (g, _sehirler(), _uzak_ikili(2.5)):
        p = yerel.k5_birlesik(x, a)
        for tohum in (1, 2):
            pd.testing.assert_frame_equal(yerel.k5_birlesik(karistir(x, tohum), a), p)


def test_kayit():
    k5 = kollar.KOLLAR["K5"]
    assert isinstance(k5, kollar.Kol) and k5.kalibre_edilir
    assert [a.guvenlik_dk for a in k5.izgara()] == list(sabitler.IZGARA_GUVENLIK_DK)
    assert all(a == Ayar(guvenlik_dk=a.guvenlik_dk) for a in k5.izgara())


@pytest.mark.veri
def test_k5_veride_gecerli(veri):
    """Bir kalibrasyon pazartesisi: K5 geçerli, K4'ten pahalı değil, ihlali K4'ünkini aşmaz."""
    v = girdi.kol_girdisi(veri, [pd.Timestamp("2023-03-06")])
    a = Ayar(guvenlik_dk=60)
    k4, k5 = arac.k4_arac(v, a), yerel.k5_birlesik(v, a)
    denetim.plan_denetle(k5, v)
    assert zaman.plan_tl(k5, v)["toplam"] <= zaman.plan_tl(k4, v)["toplam"] + EPS
    assert zaman.plan_seferleri(k5, v).ihlal.sum() <= zaman.plan_seferleri(k4, v).ihlal.sum()
    k0 = kollar.k0_lumoda(v)
    assert set(k5.teslimat_id[k5.arac_tipi == PARSIYEL]) <= set(k0.teslimat_id[k0.arac_tipi == PARSIYEL])


def test_k5_hamleler(g):
    """Hamle kümesi: uzak teslimat (Lumoda parsiyeli) rota ↔ parsiyel taşınır, Lumoda'nın rotalı
    teslimatı parsiyele hiç girmez; sayılar modül belgesinin kuralıyla; boşalan rota silinir."""
    yonler = [0, 0]  # rota → parsiyel, parsiyel → rota
    for x in (g, _uzak_ikili(2.5), _sehirler()):
        uzak = set(kollar.k0_lumoda(x).query("arac_tipi == @PARSIYEL").teslimat_id)
        for tarih in x.gunler:
            gun = yerel.Gun(tarih, x, Ayar())
            d = gun.baslangic()
            R = d.rotalar
            hamleler = list(gun.hamleler(d))
            for h in hamleler:
                assert set(h.durum.parsiyel) <= uzak
                assert all(r[0] for r in h.durum.rotalar)
                ids = [t for r in h.durum.rotalar for t in r[0]] + list(h.durum.parsiyel)
                assert sorted(ids) == sorted([t for r in R for t in r[0]] + list(d.parsiyel))
            rotada_uzak = sum(t in uzak for r in R for t in r[0])
            tasi = sum(sum(len(rb[0]) + 1 for j, rb in enumerate(R) if j != i and t not in rb[0])
                       for i, ra in enumerate(R) for t in ra[0])
            tasi += rotada_uzak + len(d.parsiyel) * sum(len(r[0]) + 1 for r in R)
            degis = sum(len(R[i][0]) * len(R[j][0]) for i in range(len(R)) for j in range(i + 1, len(R)))
            iki_opt = sum(len(r[0]) * (len(r[0]) - 1) // 2 for r in R)
            assert len(hamleler) == tasi + degis + iki_opt
            assert sum(len(h.durum.parsiyel) > len(d.parsiyel) for h in hamleler) == rotada_uzak
            yonler[0] += rotada_uzak
            yonler[1] += sum(len(h.durum.parsiyel) < len(d.parsiyel) for h in hamleler)
    assert min(yonler) > 0


def test_k5_ihlal_kurallari():
    """Kabulün iki ihlal kuralı ayrı ayrı bağlar. İstanbul'da X ve W (2'şer palet, pencere 360–390:
    biri boşaltırken öteki geç kalır), İzmit'te Y. (a) R14: [X] ve [Y]'yi (Y, X) girişiyle birleştirmek
    planda ihlalsizdir (sefer adımı X'i öne alır) ve ucuzdur, ama girişin pay 0'daki ihlali 1: red;
    (X, Y) girişi kabul. (b) Gün ihlali: [Y, X] ve [W]'den X'i W'ye taşımak R14'ü tutar (1 → 1) ve
    çok ucuzdur, ama planın ihlali 0 → 1: red."""
    x = sehir_girdisi([{"yer": ISTANBUL, "palet": 2, "pencere": (360, 390)},
                       {"yer": ISTANBUL, "palet": 2, "pencere": (360, 390)}, {"yer": IZMIT}])
    X, W, Y = "T000000", "T000001", "T000002"
    gun = yerel.Gun(x.gunler[0], x, Ayar())

    def kabul(d, giren, cikan):
        h = yerel.Hamle(yerel.Durum(giren, ()), cikan, giren)
        tl0, ihlal0, _ = gun.degerlendir(d)
        return gun._iyilestirir(h, tl0, ihlal0, sum(gun.en_ucuz(r) for r in d.rotalar))

    # (a)
    tek = (((X,), (1.0,)), ((Y,), (1.0,)))
    yx, xy = ((Y, X), (1.0, 1.0)), ((X, Y), (1.0, 1.0))
    assert (gun.rota(yx).ihlal, gun.rota(xy).ihlal) == (1, 0)
    for r in (yx, xy):
        tl, ihlal, _ = gun.degerlendir(yerel.Durum((r,), ()))
        assert ihlal == 0 and tl < gun.degerlendir(yerel.Durum(tek, ()))[0] - EPS
    assert not kabul(yerel.Durum(tek, ()), (yx,), tek)
    assert kabul(yerel.Durum(tek, ()), (xy,), tek)
    # (b)
    eski = (yx, ((W,), (1.0,)))
    yeni = (((Y,), (1.0,)), ((W, X), (1.0, 1.0)))
    assert sum(gun.rota(r).ihlal for r in yeni) <= sum(gun.rota(r).ihlal for r in eski)
    (tl0, ihlal0, _), (tl1, ihlal1, _) = gun.degerlendir(yerel.Durum(eski, ())), gun.degerlendir(yerel.Durum(yeni, ()))
    assert (ihlal0, ihlal1) == (0, 1) and tl1 < tl0 - EPS
    assert not kabul(yerel.Durum(eski, ()), yeni, eski)


def test_k5_kabul_kesin_iyilesme(g):
    """Gün TL'sini düşürmeyen hamle kabul edilmez. Öz filo yokken her rota kiralıktır; ön elemenin alt
    sınırı kiralık primini saymadığından değişmeyen gün son sınamaya kadar gelir ve orada reddedilir.
    Aramanın her hamlesi gün TL'sini `EPS`'ten fazla düşürür."""
    x = dataclasses.replace(g, filo=g.filo.iloc[0:0])
    bakilan = 0
    for tarih in x.gunler:
        gun = yerel.Gun(tarih, x, Ayar())
        d = gun.baslangic()
        tl0, ihlal0, _ = gun.degerlendir(d)
        taban = sum(gun.en_ucuz(r) for r in d.rotalar)
        for r in d.rotalar:
            assert taban + sum(gun.ptl[t] for t in d.parsiyel) < tl0 - EPS  # son sınamaya gelir
            assert not gun._iyilestirir(yerel.Hamle(d, (r,), (r,)), tl0, ihlal0, taban)
            bakilan += 1
        while (y := gun.tur(d)) is not None:
            assert gun.degerlendir(y)[0] < gun.degerlendir(d)[0] - EPS
            d = y
    assert bakilan > 0


def test_k5_surus_siniri():
    """K3'ün 4. koşulu: İzmit ve Adapazarı'nın birleşik rotası ucuzdur; haftalık sürüş sınırı tek
    duraklıları sığdırıp birleşiği aşınca hamle reddedilir, sınır olduğu gibiyken kabul edilir."""
    x = sehir_girdisi([{"yer": IZMIT}, {"yer": ADAPAZARI}])
    tek = [zaman.cizelge([t], [1.0], "kamyonet", 1080.0, x).surus_dk for t in ("T000000", "T000001")]
    birlesik = zaman.cizelge(["T000000", "T000001"], [1.0, 1.0], "kamyonet", 1080.0, x).surus_dk
    kisa = dataclasses.replace(x, surucu_kurali=x.surucu_kurali.assign(haftalik_surus_dk=(max(tek) + birlesik) / 2))
    ayri = (((("T000000",), (1.0,))), (("T000001",), (1.0,)))
    m = (("T000000", "T000001"), (1.0, 1.0))
    for y, beklenen in ((x, True), (kisa, False)):
        gun = yerel.Gun(x.gunler[0], y, Ayar())
        d = yerel.Durum(ayri, ())
        tl0, ihlal0, _ = gun.degerlendir(d)
        assert gun.degerlendir(yerel.Durum((m,), ()))[0] < tl0 - EPS
        assert gun._iyilestirir(yerel.Hamle(yerel.Durum((m,), ()), ayri, (m,)), tl0, ihlal0,
                                sum(gun.en_ucuz(r) for r in ayri)) == beklenen


def test_k5_r18_tek_uzak_gec_kalmaz():
    """R18 kendi başına: hamle uzak teslimatı tek başına, planda geç kalan kendi aracına bırakmaz. İstanbul'da
    X ve Y, Erzurum'a 8 paletlik F (Lumoda parsiyeli; varış ertesi gün: kendi aracıyla da birleşik rotada
    da geç). [X, F], [Y] → [F], [Y, X]: X'in batıya sapması kalkar, gün TL'si düşer; R14 toplamı (1 → 1)
    ve gün ihlali (1 → 1) artmaz, yani gün kapısı hamleyi durdurmaz. Hamleyi R18 reddeder."""
    x = sehir_girdisi([{"yer": ISTANBUL}, {"yer": ISTANBUL}, {"yer": ERZURUM, "palet": 8}])
    X, Y, F = "T000000", "T000001", "T000002"
    gun = yerel.Gun(x.gunler[0], x, Ayar())
    eski = (((X, F), (1.0, 1.0)), ((Y,), (1.0,)))
    yeni = (((F,), (1.0,)), ((Y, X), (1.0, 1.0)))
    assert F in gun.ptl and not arac.kendi_araci_izinli(gun.rota(yeni[0]))
    assert sum(gun.rota(r).ihlal for r in yeni) <= sum(gun.rota(r).ihlal for r in eski)
    (tl0, ihlal0, _), (tl1, ihlal1, _) = (gun.degerlendir(yerel.Durum(d, ())) for d in (eski, yeni))
    assert ihlal0 > 0 and ihlal1 <= ihlal0 and tl1 < tl0 - EPS
    assert all(gun.gecerli(r) for r in yeni)
    h = yerel.Hamle(yerel.Durum(yeni, ()), eski, yeni)
    assert not gun._iyilestirir(h, tl0, ihlal0, sum(gun.en_ucuz(r) for r in eski))

"""K3: dalgada bekleyen online siparişler, süreyi en çok kısaltan birleşmelerle gruplanır."""

import dataclasses

import numpy as np
import pandas as pd
import pytest
from gelecek import DK, T_LISTESI, gelecek_testi
from oyuncak import BUYUK, PENCERE

from toplama_opt import girdi, kollar, olcu, yakinlik, yurume
from toplama_opt.ayar import Ayar
from toplama_opt.sabitler import AYIRMA_SN, EN_COK_SIPARIS, PLAN_HIZI_M_SN
from toplama_opt.yakinlik import Havuz

KIMLIK = ["emir_id", "urun_id", "lokasyon_id", "zincir"]
ARABA = 480.0
X, Y = yurume.KORIDOR_DM / 10, yurume.RAF_DM / 10
DALGALAR = (15, 60, 120)


def _metin(plan):
    return plan.astype({c: object for c in KIMLIK})


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, *PENCERE)


def _havuz(emirler, hacim=None):
    """Emir başına (koridor, raf) listelerinden havuz; havuzdaki sıra `emir_id` sırasıdır."""
    no = np.repeat(np.arange(len(emirler)), [len(e) for e in emirler])
    k, r = np.array([n for e in emirler for n in e]).T
    return Havuz(emir_no=np.arange(len(emirler)), hacim=np.ones(len(emirler)) if hacim is None else np.asarray(hacim, float),
                 satir_emir=no, x=X[k], y=Y[r])


def _rastgele(r, n, koridor=16, hacim=(1, 40)):
    boy = [1 if r.random() < 0.5 else int(r.integers(2, 6)) for _ in range(n)]
    return _havuz([[(int(r.integers(koridor)), int(r.integers(26))) for _ in range(b)] for b in boy], r.uniform(*hacim, n))


def _sure(h, grup, ayirma):
    """Amacın, modülden bağımsız yazımı: en kısa yürüyüş + çok siparişli grupta satır × ayırma (sn)."""
    top = 0.0
    for k in np.unique(grup):
        uye = np.flatnonzero(grup == k)
        s = np.isin(h.satir_emir, uye)
        top += yurume.en_kisa_m(np.zeros(s.sum(), int), h.x[s], h.y[s], 1)[0] / PLAN_HIZI_M_SN
        top += ayirma * s.sum() * (len(uye) > 1)
    return top


def _elle_grupla(h, ayirma):
    """Kuralın budamasız yazımı: her adımda bütün çiftler, en büyük kazanç, eşitlikte küçük emir."""
    n = len(h.hacim)
    uye = {i: [i] for i in range(n)}
    satir = {i: np.flatnonzero(h.satir_emir == i) for i in range(n)}

    def yuru(listeler):
        t = np.repeat(np.arange(len(listeler)), [len(s) for s in listeler])
        s = np.concatenate(listeler)
        return yurume.en_kisa_m(t, h.x[s], h.y[s], len(listeler)) / PLAN_HIZI_M_SN

    w = dict(enumerate(yuru([satir[i] for i in range(n)])))
    while True:
        cift = [(a, b) for a in uye for b in uye if a < b and len(uye[a]) + len(uye[b]) <= EN_COK_SIPARIS
                and h.hacim[uye[a] + uye[b]].sum() <= ARABA + 1e-9]
        if not cift:
            break
        birlik = yuru([np.concatenate([satir[a], satir[b]]) for a, b in cift])
        kazanc = [w[a] + w[b] - u - ayirma * sum(len(satir[i]) for i in (a, b) if len(uye[i]) == 1)
                  for (a, b), u in zip(cift, birlik)]
        eksi, (a, b), u = min(((-round(k, 6), c, u) for k, c, u in zip(kazanc, cift, birlik)), key=lambda t: t[:2])
        if eksi >= 0:
            break
        uye[a] += uye.pop(b)
        satir[a] = np.concatenate([satir[a], satir.pop(b)])
        w[a] = u
        del w[b]
    grup = np.empty(n, int)
    for k, a in enumerate(sorted(uye)):
        grup[uye[a]] = k
    return grup


# --- dalga takvimi --------------------------------------------------------------------
def test_dalga_kapanislari():
    """İlk kapanış vardiya başı, sonra her `dalga_dk`, sonuncusu son bitişten 1 dk önce."""
    def k(*a):
        return yakinlik.dalga_kapanislari(*a).tolist()

    assert k(360, 1320, 120) == [360, 480, 600, 720, 840, 960, 1080, 1200, 1319]
    assert k(360, 1320, 15)[-3:] == [1290, 1305, 1319] and len(k(360, 1320, 15)) == 65
    assert k(360, 481, 60) == [360, 420, 480]  # son dalga aralığa denk gelince tekrar etmez
    assert k(420, 1320, 2000) == [420, 1319]
    for a in ((360, 1320, 0), (360, 360, 60)):
        with pytest.raises(ValueError):
            yakinlik.dalga_kapanislari(*a)


# --- grupla ---------------------------------------------------------------------------
def test_grupla_ayirma_esigi():
    """P-SEVK'in iki yanındaki tek satırlık iki sipariş yalnız sevk kolunu paylaşır: 14 sn kazanç.
    İkisinin de satırı ayrılır; ayırma 7 sn'nin altındaysa birleşirler, 7'de kazanç sıfırdır."""
    h = _havuz([[(7, 0)], [(8, 0)]])
    assert _sure(h, np.array([0, 1]), 0) - _sure(h, np.array([0, 0]), 0) == pytest.approx(14)
    for ayirma, birlesir in ((0, True), (6.9, True), (7, False), (10, False)):
        assert yakinlik.grupla(h, Ayar(ayirma_sn=ayirma)).tolist() == ([0, 0] if birlesir else [0, 1])


def test_grupla_ayirma_artisi():
    """Çok siparişli gruba katılanın yalnız kendi satırları ek ayırma getirir."""
    uzak = [(0, 25)]
    h = _havuz([uzak, uzak, [(0, 25)] * 9])
    w = _sure(h, np.arange(3), 0) / 3
    # 0+1: w − 20; sonra {0,1}+2: w − 90. Üçüncü önce katılsaydı w − 100
    a = (w - 0.5) / 9
    assert yakinlik.grupla(h, Ayar(ayirma_sn=a)).tolist() == [0, 0, 0]
    assert yakinlik.grupla(h, Ayar(ayirma_sn=(w + 0.5) / 9)).tolist() == [0, 0, 1]


def test_grupla_sinirlar():
    """En çok 20 sipariş ve 480 dm³; sığmayan sipariş hep tek başına."""
    ayni = [[(3, 10)]] * 45
    grup = yakinlik.grupla(_havuz(ayni), Ayar(ayirma_sn=0))
    assert np.bincount(grup).max() == EN_COK_SIPARIS and np.bincount(grup).sum() == 45
    h = _havuz(ayni, [481.0] + [100.0] * 44)
    grup = yakinlik.grupla(h, Ayar(ayirma_sn=0))
    hacim = np.bincount(grup, weights=h.hacim)
    assert (grup == grup[0]).sum() == 1 and np.sort(hacim)[-2] == 400
    tam = yakinlik.grupla(_havuz(ayni[:4], [120.0] * 4), Ayar(ayirma_sn=0))
    assert tam.tolist() == [0] * 4  # tam 480 sığar
    r = np.random.default_rng(5)
    for _ in range(5):
        h = _rastgele(r, 60, hacim=(20, 200))
        grup = yakinlik.grupla(h, Ayar(ayirma_sn=0))
        assert np.bincount(grup, weights=h.hacim).max() <= ARABA + 1e-9 and np.bincount(grup).max() <= EN_COK_SIPARIS


@pytest.mark.parametrize("ayirma", [0, 10, 30])
def test_grupla_budamasiz_ile_ayni(ayirma):
    """Üst sınırla budama sonucu değiştirmez: her adımda bütün çiftleri deneyen yazımla aynı gruplar.
    Az koridorlu havuzlarda eşit kazançlar boldur, eşitlik kuralı da sınanır."""
    r = np.random.default_rng(17 + ayirma)
    havuzlar = [_rastgele(r, int(n), k) for n, k in zip(r.integers(2, 34, 24), [16, 16, 2, 5] * 6)]
    birlesen = 0
    for h, grup in zip(havuzlar, yakinlik.grupla_hepsi(havuzlar, Ayar(ayirma_sn=ayirma)), strict=True):
        np.testing.assert_array_equal(grup, _elle_grupla(h, ayirma))
        np.testing.assert_array_equal(grup, yakinlik.grupla(h, Ayar(ayirma_sn=ayirma)))
        birlesen += len(grup) - grup.max() - 1
    assert birlesen > 100


def test_grupla_budamasiz_sinirda():
    """Budamasız yazımla karşılaştırma, grupların `EN_COK_SIPARIS`'e dayandığı büyük havuzda."""
    h = _rastgele(np.random.default_rng(41), 125, hacim=(1, 5))
    grup = yakinlik.grupla(h, Ayar(ayirma_sn=10))
    boy = np.bincount(grup)
    assert (boy == EN_COK_SIPARIS).sum() >= 2 and boy.min() < EN_COK_SIPARIS
    np.testing.assert_array_equal(grup, _elle_grupla(h, 10))


def test_alt_sinir():
    """Budamanın dayanağı: çiftin alt sınırı birleşik en kısa turu hiç aşmaz. Tek siparişlerde çoğu çiftte
    ona eşittir; birleşmelerden sonra kalan çok siparişli gruplarda da sınırdır."""
    def sinir_ve_tam(h, d, i, j):
        satir = [np.concatenate([d.satir[a], d.satir[b]]) for a, b in zip(i, j)]
        s = np.concatenate(satir)
        tam = yurume.en_kisa_m(np.repeat(np.arange(len(i)), [len(q) for q in satir]), h.x[s], h.y[s], len(i)) * 10
        return np.concatenate([d._alt_sinir(a, np.array([b])) for a, b in zip(i, j)]), tam

    r = np.random.default_rng(1)
    for koridor in (2, 5, 16):
        h = _rastgele(r, 60, koridor)
        d = yakinlik._Havuzda(h, np.zeros(60, np.int64), 0.0, 0)
        sinir, tam = sinir_ve_tam(h, d, *np.triu_indices(60, 1))
        assert (sinir <= tam + 1e-6).all() and np.isclose(sinir, tam).mean() > 0.5
        for kalan in (30, 12):  # rastgele birleşmeler: özetler grubun bütün satırlarını taşımalı
            while d.canli.sum() > kalan:
                a, b = np.sort(r.choice(np.flatnonzero(d.canli), 2, replace=False))
                d._birlestir(a, b)
            c = np.flatnonzero(d.canli)
            i, j = np.triu_indices(kalan, 1)
            assert d.sayi[c].max() > 2
            sinir, tam = sinir_ve_tam(h, d, c[i], c[j])
            assert (sinir <= tam + 1e-6).all()


def test_plan_sn():
    r = np.random.default_rng(3)
    h = _rastgele(r, 20)
    for grup in (np.arange(20), np.zeros(20, int), r.integers(0, 6, 20)):
        assert yakinlik.plan_sn(h, grup, Ayar(ayirma_sn=10)) == pytest.approx(_sure(h, grup, 10))


def test_havuz_ust(monkeypatch):
    """Büyük havuz koridor sırasıyla bölünür: parçalar arasında birleşme olmaz, sınır aşılmaz."""
    h = _havuz([[(k, 5)] for k in (0, 9, 0, 9, 0, 9, 0, 9)])
    assert yakinlik.grupla(h, Ayar(ayirma_sn=0)).max() == 0
    monkeypatch.setattr(yakinlik, "HAVUZ_UST", 4)
    assert yakinlik.grupla(h, Ayar(ayirma_sn=0)).tolist() == [0, 1] * 4
    monkeypatch.setattr(yakinlik, "HAVUZ_UST", 3)  # 8 sipariş: 3 + 3 + 2
    assert np.bincount(yakinlik.grupla(h, Ayar(ayirma_sn=0))).tolist() == [3, 3, 2]


# --- kol ------------------------------------------------------------------------------
def _gruplar(plan):
    p = _metin(plan)
    p = p[p.emir_id.str.startswith("O-")]
    return p.assign(an=p.tarih + p.serbest_dk.to_numpy() * DK)


@pytest.mark.parametrize("dalga", DALGALAR)
def test_k3_sure_tek_tekten_kotu_degil(g, dalga):
    """Her havuzda planlanan yürüme + ayırma tek tek toplamaktan uzun değildir; gece havuzlarında kısadır."""
    ayar = Ayar(dalga_dk=dalga)
    serbest, tek = yakinlik.dalga_ani(g, yakinlik.takvim(g.vardiya, dalga))
    havuzlar = yakinlik.dalga_havuzlari(g, serbest, tek)
    assert sum(len(h.emir_no) for h in havuzlar) == (g.emir.online & ~tek).sum()
    fark = [_sure(h, np.arange(len(h.emir_no)), AYIRMA_SN) - _sure(h, grup, AYIRMA_SN)
            for h, grup in zip(havuzlar, yakinlik.grupla_hepsi(havuzlar, ayar), strict=True)]
    assert min(fark) >= -1e-6 and sum(f > 60 for f in fark) >= len(g.gunler)


@pytest.mark.parametrize("dalga", DALGALAR)
def test_k3_dalgalar(oyuncak, g, dalga):
    """Sipariş, düştüğü andaki ya da sonraki ilk kapanışta serbesttir; gece birikeni vardiya başında.
    Bir grubun bütün siparişleri aynı dalgadandır. Motor planı ölçer."""
    plan = kollar.KOLLAR["K3"].planla(g, Ayar(dalga_dk=dalga))
    p = _gruplar(plan)
    e = g.emir[g.emir.online].set_index("emir_id")
    assert set(p.emir_id) == set(e.index)
    d = p[p.emir_id != BUYUK].drop_duplicates("emir_id").set_index("emir_id")
    kapanis = [*range(360, 1319, dalga), 1319]
    beklenen = [min(k for k in kapanis if k >= dk) for dk in e.etkin_dk[d.index]]
    np.testing.assert_array_equal(d.serbest_dk, beklenen)
    np.testing.assert_array_equal(d.tarih, e.is_gunu[d.index])
    b = p[p.emir_id == BUYUK]
    assert len(b) == 1 and b.serbest_dk.item() == 600 and b.zincir.item() == BUYUK
    boy = p.groupby(["tarih", "tur_no"]).emir_id.nunique()
    assert (boy > 1).sum() > 5 and (boy == 1).any() and boy.max() <= EN_COK_SIPARIS
    assert "oncelik" not in plan
    o = olcu.olc(plan, olcu.pencere_verisi(oyuncak, *PENCERE, AYIRMA_SN), 0)
    assert o["olculmeyen_satir"] == 0 and o["emir"] == len(g.emir)


def test_k3_vardiya_tablosundan(g):
    """Kapanışlar günün vardiya satırlarındandır: kişisi olmayan satır sayılmaz, arada boşluk ya da
    örtüşme olsa da ilk başlangıç ve son bitiş alınır. Son kapanıştan sonra düşen sipariş, vardiyasız
    günde her sipariş, düştüğü anda tek başına serbesttir."""
    v = pd.DataFrame([(0, "bos", 300, 1400, 0), (0, "sabah", 420, 700, 2), (0, "ara", 600, 900, 1),
                      (0, "aksam", 1000, 1200, 2),
                      *((gun, "gun", 360, 1320, 2) for gun in (1, 2, 3, 4, 5))],
                     columns=["haftanin_gunu", "vardiya", "bas_dk", "bit_dk", "kisi"])
    k = dataclasses.replace(g, vardiya=v)  # pazar vardiyasız
    p = _gruplar(kollar.KOLLAR["K3"].planla(k, Ayar(dalga_dk=120)))
    e = g.emir[g.emir.online].set_index("emir_id")
    assert set(p.emir_id) == set(e.index)
    p = p.assign(etkin=p.emir_id.map(e.etkin_dk), boy=p.groupby(["tarih", "tur_no"]).emir_id.transform("nunique"))
    pzt, paz = p[p.tarih == "2023-03-06"], p[p.tarih == "2023-03-05"]
    kapanis = [*range(420, 1199, 120), 1199]
    gec = pzt.etkin > 1199
    assert set(pzt.serbest_dk[~gec]) <= set(kapanis) and pzt.serbest_dk.min() == 420
    assert gec.sum() > 3 and (pzt.serbest_dk[gec] == pzt.etkin[gec]).all() and (pzt.boy[gec] == 1).all()
    assert len(paz) > 40 and (paz.serbest_dk == paz.etkin).all() and (paz.boy == 1).all()
    assert (pzt.boy > 1).any()


def test_k3_magaza_ayni(g):
    """Mağaza turları K1'inkidir."""
    a, b = (_metin(kollar.KOLLAR[ad].planla(g, Ayar())) for ad in ("K1", "K3"))
    a, b = (p[p.emir_id.str.startswith("M-")].reset_index(drop=True) for p in (a, b))
    for p in (a, b):
        p["tur_no"] = p.groupby(["tarih", "tur_no"]).ngroup()
    assert len(a) > 200 and (b.serbest_dk == 360).all()
    pd.testing.assert_frame_equal(a, b[a.columns])


@pytest.mark.parametrize("dalga", DALGALAR)
def test_gelecegi_gormez(dalga, oyuncak, g):
    # ilk an 05:59'dur: o ana kadar hiçbir dalga kapanmamıştır, karşılaştırılacak tur yoktur
    a = gelecek_testi(kollar.KOLLAR["K3"], g, Ayar(dalga_dk=dalga), T_LISTESI[1:], oyuncak)
    assert (a.groupby("tur_no").emir_id.nunique() > 1).sum() > 5


def test_gelecek_testi_dalgayi_yakalar(oyuncak, g):
    """Negatif kontrol: dalgası kapanmadan, son siparişi düşünce başlayan grup sınavdan geçmez."""
    def erken(k, ayar):
        return kollar.KOLLAR["K3"].planla(k, ayar).assign(serbest_dk=np.int32(-1440))

    with pytest.raises(AssertionError, match="erken, t = "):
        gelecek_testi(kollar.FonksiyonKol("erken", erken), g, Ayar(dalga_dk=120), T_LISTESI[1:], oyuncak)


def test_gelecek_testi_uyeligi_yakalar(oyuncak, g):
    """Negatif kontrol: serbest anları doğru, ama kiminle toplanacağı penceredeki emir sayısına bağlı kol."""
    def sizan(k, ayar):
        return kollar.KOLLAR["K3"].planla(k, dataclasses.replace(ayar, ayirma_sn=10 * (len(k.emir) % 4)))

    ayar = Ayar(dalga_dk=120)
    an = [_metin(p).groupby("emir_id").serbest_dk.first() for p in (sizan(g, ayar), kollar.KOLLAR["K3"].planla(g, ayar))]
    pd.testing.assert_series_equal(*an)
    with pytest.raises(AssertionError, match="sizan, t = "):
        gelecek_testi(kollar.FonksiyonKol("sizan", sizan), g, ayar, T_LISTESI[1:], oyuncak)


def test_belirlenimci(oyuncak, g, monkeypatch):
    """Aynı girdi aynı plan; tabloların emir sırası ve havuzların kaçar kaçar ilerlediği planı
    değiştirmez, girdi değişmez."""
    ayar = Ayar(dalga_dk=60)
    once = g.satir.copy()
    a = kollar.KOLLAR["K3"].planla(g, ayar)
    pd.testing.assert_frame_equal(a, kollar.KOLLAR["K3"].planla(g, ayar))
    pd.testing.assert_frame_equal(g.satir, once)
    tb = {**oyuncak.tablolar, "toplama_emri": oyuncak.tablolar["toplama_emri"].sample(frac=1, random_state=2)}
    g2 = girdi.kol_girdisi(dataclasses.replace(oyuncak, tablolar=tb), *PENCERE)
    pd.testing.assert_frame_equal(_metin(a), _metin(kollar.KOLLAR["K3"].planla(g2, ayar)))
    monkeypatch.setattr(yakinlik, "PARTI_CIFT", 1)
    pd.testing.assert_frame_equal(a, kollar.KOLLAR["K3"].planla(g, ayar))

"""Birlikte istenenler: tur tablosu yan vakanın planlarıyla, çift ağırlığı ve takaslar kaba kuvvetle eşlenir."""

import dataclasses
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from gelecek import KESTIRIM, W, gelecek_testi, oyuncak_baglam
from oyuncak import SINIR
from test_degeni import (AYAR, PAZARTESILER, UZUN, UZUN_BAS, UZUN_PENCERE, _elle_gece, _elle_kazanc, _gunler, _orta,
                         _sinifli, _uygula, uzun)  # noqa: F401  (uzun fikstürdür)
from test_kollar import _gunun, lok  # noqa: F401  (lok fikstürdür)

from toplama_opt import olcu
from toplama_opt.girdi import kol_girdisi
from yerlesim_opt import bedel as bedel_mod
from yerlesim_opt import degeni, dizilis, gecmis, kollar, parca
from yerlesim_opt import sabitler as s
from yerlesim_opt.birlikte import cift_agirligi, takaslar, yan_yana
from yerlesim_opt.kollar import KOLLAR, Kol, YerlesimAyari

GUN = pd.Timedelta(1, "D")
GECELER = sorted([UZUN_BAS, SINIR, *PAZARTESILER])
# Oyuncakta tur azdır, taşıma 2 dakikadır: metre pahalıysa her gecede birkaç takas vardır. `alfa` o kadar küçüktür
PAHALI, UZAK = KESTIRIM._replace(yurume_sn_m=10.0), YerlesimAyari(alfa=0.03, p=1, h=14)


def _baglam(veri, yontem="T") -> kollar.Baglam:
    return dataclasses.replace(oyuncak_baglam(veri, UZUN_PENCERE, yontem, UZUN[0]), kestirim=PAHALI)


def _pahali(ad: str, sinif=kollar.Baglam) -> Kol:
    """`gelecek_testi`'nin bağlamını `PAHALI` kestirimle ve `sinif`'la gören kol."""
    return Kol(ad, lambda b, a: KOLLAR[ad].kur(_sinifli(dataclasses.replace(b, kestirim=PAHALI), sinif), a))


def _tur(*turlar) -> SimpleNamespace:
    """Her tur ürün numaralarının listesidir."""
    return SimpleNamespace(tur=np.repeat(np.arange(len(turlar)), [len(t) for t in turlar]),
                           urun_no=np.array([u for t in turlar for u in t], int))


# ---------------------------------------------------------------------------
# Turlar
# ---------------------------------------------------------------------------


def _gun_turlari(t: gecmis.Turlar, gun) -> list[tuple]:
    """Günün turları, her biri sıralı ürün numaraları; turların adı ve sırası önemsizdir."""
    x = t.arasi(gun, gun)
    return sorted(tuple(sorted(g)) for _, g in pd.Series(x.urun_no).groupby(x.tur))


def _plan_turlari(plan: pd.DataFrame, veri, gun) -> list[tuple]:
    """`_gun_turlari`'nın planın kendisinden kurulan karşılığı."""
    g = plan[plan.tarih == gun]
    no = pd.Index(veri.tablolar["urun_fizik"].urun_id).get_indexer(g.urun_id.astype(object))
    return sorted(tuple(sorted(x)) for _, x in pd.Series(no).groupby(g.tur_no.to_numpy()))


@pytest.mark.parametrize("yontem", s.YONTEMLER)
def test_turlar_yontemin_plani(uzun, yontem):
    """Her günün turları, ölçümün kurduğu planın (`parca.yontem_kolu`) turlarıdır; mağaza ve online, her satır bir kez.
    Bloklara bölünerek okunur, sonuç bloktan bağımsızdır."""
    bas, bit = UZUN[1], UZUN[-1]
    t = gecmis.turlar(yontem, (bas, bit), uzun)
    kol, ayar = parca.yontem_kolu(yontem)
    plan = kol.planla(kol_girdisi(uzun, bas, bit), ayar)
    assert len(UZUN) > gecmis.TUR_BLOK_GUN and len(t.tur) == len(plan)
    for gun in t.gunler:
        beklenen = _plan_turlari(plan, uzun, gun)
        assert _gun_turlari(t, gun) == beklenen and beklenen, gun
    assert plan.emir_id.astype(str).str.startswith("M-").any()
    # tur numaraları bloklar arasında yinelenmez
    assert (np.diff(t.tur) >= 0).all() and t.tur[-1] + 1 == len(np.unique(t.tur)) == len(plan.drop_duplicates(["tarih", "tur_no"]))
    assert t.tur.dtype == np.int32 and t.urun_no.itemsize <= 2


def test_turlar_iki_yontem_farkli(uzun):
    t, d = (gecmis.turlar(y, (UZUN[1], UZUN[-1]), uzun) for y in s.YONTEMLER)
    assert len(t.tur) == len(d.tur) and t.tur[-1] > 2 * d.tur[-1]
    with pytest.raises(ValueError, match="toplama yöntemi"):
        gecmis.turlar("K0", (UZUN[1], UZUN[-1]), uzun)


def test_turlar_arasi(uzun):
    """İki uç dahildir; tablonun kapsamadığı gün `ValueError`, sessizce eksik sayılmaz."""
    t = gecmis.turlar("T", (UZUN[3], UZUN[20]), uzun)
    x = t.arasi(UZUN[5], UZUN[7])
    assert list(x.gunler) == list(UZUN[5:8])
    assert len(x.tur) == sum(len(t.arasi(g, g).tur) for g in UZUN[5:8]) and np.shares_memory(x.tur, t.tur)
    assert _gun_turlari(x, UZUN[6]) == _gun_turlari(t, UZUN[6])
    for uc in ((UZUN[2], UZUN[7]), (UZUN[5], UZUN[21])):
        with pytest.raises(ValueError, match="tur tablosu"):
            t.arasi(*uc)


# ---------------------------------------------------------------------------
# Çift ağırlığı
# ---------------------------------------------------------------------------


def test_cift_agirligi_elle():
    """Üç ürünlü turda her çift 2/3 (toplam 2 geçiş), iki ürünlüde 1, tek ürünlüde yok."""
    c = cift_agirligi(_tur([0, 1, 2]), np.arange(3))
    assert c == pytest.approx((np.ones((3, 3)) - np.eye(3)) * 2 / 3, abs=1e-9) and np.triu(c).sum() == pytest.approx(2)
    c = cift_agirligi(_tur([0, 1, 2], [2, 0], [1]), np.arange(3))
    assert c == pytest.approx(np.array([[0, 2 / 3, 5 / 3], [2 / 3, 0, 2 / 3], [5 / 3, 2 / 3, 0]]), abs=1e-9)
    # turda iki kez geçen ürün bir kez sayılır; listede olmayan ürün (4) turun boyuna sayılır, çift vermez
    assert cift_agirligi(_tur([0, 0, 1]), np.arange(2))[0, 1] == 1
    assert cift_agirligi(_tur([0, 4, 1]), np.arange(2))[0, 1] == pytest.approx(2 / 3, abs=1e-9)
    # satırlar `urunler`'in sırasındadır
    assert cift_agirligi(_tur([7, 3], [7, 5], [3, 7]), np.array([5, 7, 3])).tolist() == [[0, 1, 0], [1, 0, 2], [0, 2, 0]]


def test_cift_agirligi_kaba_kuvvet():
    """Rastgele turlarda çift çift toplamdır, simetriktir; turların ve satırların sırası tek biti değiştirmez."""
    r = np.random.default_rng(3)
    turlar = [r.integers(0, 30, r.integers(1, 12)).tolist() for _ in range(200)]
    urunler = r.permutation(30)[:22]
    yer, elle = {int(u): i for i, u in enumerate(urunler)}, np.zeros((22, 22))
    for t in map(set, turlar):
        for a in t & yer.keys():
            for b in (t & yer.keys()) - {a}:
                elle[yer[a], yer[b]] += 2 / len(t)
    x = _tur(*turlar)
    c = cift_agirligi(x, urunler)
    assert c == pytest.approx(elle, abs=1e-6) and (c == c.T).all() and (np.diag(c) == 0).all()
    p, ad = r.permutation(len(x.tur)), r.permutation(200)
    assert (cift_agirligi(SimpleNamespace(tur=ad[x.tur[p]], urun_no=x.urun_no[p]), urunler) == c).all()


def test_cift_agirligi_bos():
    assert (cift_agirligi(_tur(), np.arange(3)) == np.zeros((3, 3))).all()
    assert (cift_agirligi(_tur([0], [1]), np.arange(3)) == np.zeros((3, 3))).all()
    assert (cift_agirligi(_tur([8, 9]), np.arange(3)) == np.zeros((3, 3))).all()


# ---------------------------------------------------------------------------
# yan_yana
# ---------------------------------------------------------------------------


def _vekil(yer, cift, uzaklik) -> float:
    """Σ çift ağırlığı × mesafe; her çift bir kez."""
    return sum(cift[a, b] * uzaklik[yer[a], yer[b]] for a in range(len(yer)) for b in range(a))


def _elle_takas(yer, satir, bedel, malli, cift, uzaklik, seviye, tasima_sn):
    """Aynı seviyedeki bütün takasların en iyisi `(kazanç, i, j)`, tanımdan: vekilin düşüşü + `degeni`'nin kazancı.
    Eşitlikte küçük (i, j); kazandıran yoksa `None`."""
    once, aday = _vekil(yer, cift, uzaklik), []
    for j in range(len(yer)):
        for i in range(j):
            if seviye[yer[i]] == seviye[yer[j]]:
                k = once - _vekil(_uygula(yer, i, yer[j]), cift, uzaklik)
                k += _elle_kazanc(i, yer[j], yer, satir, bedel, malli, uzaklik, tasima_sn)
                aday.append((-round(float(k), 6), i, j))
    eksi, i, j = min(aday, default=(0, 0, 0))
    return None if eksi >= 0 else (-eksi, i, j)


def _ornek(r, tam: bool, n: int = 6):
    """6 ürün, 9 göz, 2 seviye; `tam`: tam sayılı, eşitliği bol."""
    m = n + 3
    x, y = r.integers(0, 2 if tam else 4, m) * 3.0, r.integers(0, 2 if tam else 5, m) * 1.0
    uzaklik = np.abs(x[:, None] - x) + np.abs(y[:, None] - y)
    cift = np.triu(r.integers(0, 4, (n, n)) * 1.0 if tam else r.gamma(0.5, 6.0, (n, n)), 1)
    satir = r.integers(0, 3, n) * 1.0 if tam else r.gamma(1.0, 2.0, n)
    bedel = r.integers(1, 3, m) * 1.0 if tam else r.uniform(1, 5, m)
    return (r.permutation(m)[:n], satir, bedel, r.random(n) < 0.7, cift + cift.T, uzaklik, r.integers(1, 3, m),
            float(r.choice([0, 1, 3, 8])))


def test_yan_yana_vekil_kaba_kuvvet():
    """200 küçük örnekte her takas, tanımdan hesaplanan bütün takasların en iyisidir; durunca kazandıran takas yoktur."""
    r, adim = np.random.default_rng(41), []
    for k in range(200):
        yer, *girdi = _ornek(r, tam=k % 2 == 0)
        bas, yurur = yer.copy(), yer.copy()
        yapilan = list(takaslar(yer, *girdi))
        for t in yapilan:
            kazanc, i, j = _elle_takas(yurur, *girdi)
            assert (t.urun, t.oteki) == (i, j) and t.kazanc == pytest.approx(kazanc, abs=2e-6), k
            yurur = _uygula(yurur, i, yurur[j])
        assert _elle_takas(yurur, *girdi) is None, k
        assert (yan_yana(yer, *girdi) == yurur).all() and (yer == bas).all(), k  # girdi değişmez
        adim.append(len(yapilan))
    assert max(adim) >= 4 and sum(a > 1 for a in adim) > 60


def _orta_girdi(lok, n=120):
    """Gerçek gözlerde 120 ürün, rastgele turlar. `iyilestir`'den sonraki yerler."""
    kucuk, yer, satir, c, malli = _orta(lok, n)
    r, u = np.random.default_rng(8), degeni.uzakliklar(kucuk)
    cift = cift_agirligi(_tur(*[r.integers(0, n, 6).tolist() for _ in range(400)]), np.arange(n)) * 5.0
    return degeni.iyilestir(yer, satir, c, malli, u), satir, c, malli, cift, u, kucuk.seviye.to_numpy()


def test_yan_yana_orta_boy(lok):
    """Orta boyda artımlı hesap baştan hesapla aynı kalır: takasların kazancı, vekilin düşüşü ile `degeni`'nin
    kazancının toplamıdır, son takastan sonra kazandıran yoktur."""
    yer, *girdi = _orta_girdi(lok)
    satir, c, malli, cift, u, seviye = girdi
    yurur, k = yer.copy(), 0
    for t in takaslar(yer, *girdi, 120.0):
        yeni = _uygula(yurur, t.urun, yurur[t.oteki])
        beklenen = _vekil(yurur, cift, u) - _vekil(yeni, cift, u) + _elle_kazanc(t.urun, yurur[t.oteki], yurur, satir, c, malli, u, 120.0)
        assert t.kazanc == pytest.approx(beklenen, abs=1e-5) and t.kazanc > 0
        yurur, k = yeni, k + 1
    assert k > 15
    assert next(takaslar(yurur, *girdi, 120.0), None) is None


def test_yan_yana_seviye_korunur(lok):
    """Yalnız gözler değiş tokuş edilir ve her ürün seviyesinde kalır."""
    yer, *girdi = _orta_girdi(lok)
    yeni, seviye = yan_yana(yer, *girdi, 120.0), girdi[-1]
    assert (yeni != yer).sum() > 20 and sorted(yeni) == sorted(yer) and (seviye[yeni] == seviye[yer]).all()


def test_yan_yana_en_cok(lok):
    """Üst sınır takas sayısınadır ve yapılanlar sınırsız koşunun ilkleridir; varsayılanı `BIRLIKTE_EN_COK`."""
    yer, *girdi = _orta_girdi(lok)
    hepsi = list(takaslar(yer, *girdi, 120.0))
    assert list(takaslar(yer, *girdi, 120.0, en_cok=7)) == hepsi[:7] and len(hepsi) > 7
    assert (yan_yana(yer, *girdi, 120.0, en_cok=0) == yer).all()
    assert s.BIRLIKTE_EN_COK == 300 and len(hepsi) < 300


def test_takasin_sayilan_suresi(lok):
    """`sure`, takasın kazancından düşülen taşımadır; `kayit` sonucu değiştirmez."""
    yer, *girdi = _orta_girdi(lok)
    satir, c, malli, _, u, _ = girdi
    yurur, kayit = yer.copy(), []
    assert (yan_yana(yer, *girdi, 120.0, kayit=kayit) == yan_yana(yer, *girdi, 120.0)).all()
    assert kayit == list(takaslar(yer, *girdi, 120.0)) and kayit
    for t in kayit:
        x = t.urun, yurur[t.oteki], yurur, satir, c, malli
        assert t.sure == pytest.approx(_elle_kazanc(*x, 0 * u, 0.0) - _elle_kazanc(*x, u, 120.0), abs=1e-6)
        yurur = _uygula(yurur, t.urun, yurur[t.oteki])


def test_yan_yana_elle():
    """Bir koridorda dört ürün; 0 ile 3 birlikte istenir. 0, 3'ün komşusuyla (2) takas edilir. Taşıma kazancı geçerse
    ya da göz başka seviyedeyse takas yoktur."""
    y = np.array([0.0, 1.0, 2.0, 3.0])
    u, cift = np.abs(y[:, None] - y), np.zeros((4, 4))
    cift[0, 3] = cift[3, 0] = 10.0

    def takas(tasima_sn=0.0, seviye=(1, 1, 1, 1), malli=False, cift=cift):
        return [(t.urun, t.oteki, t.kazanc) for t in takaslar(np.arange(4), np.zeros(4), np.ones(4), np.full(4, malli), cift, u,
                                                             np.array(seviye), tasima_sn)]

    assert takas() == [(0, 2, 20.0)]
    # mallı takas: üç taşıma ve iki yürüyüş (2 × 2 m)
    assert takas(5.0, malli=True) == [(0, 2, 1.0)] and takas(6.0, malli=True) == []
    assert takas(seviye=(1, 1, 2, 1)) == [(1, 3, 20.0)]  # 2 başka seviyede: 3, 0'ın komşusuna gelir
    assert takas(seviye=(1, 2, 2, 1)) == []  # 0 ile 3'ün kendi takası aralarındaki mesafeyi değiştirmez
    assert takas(cift=np.zeros((4, 4))) == []


def test_yan_yana_kayan_nokta_esitligi():
    """Yalnız yuvarlama hatası kadar büyük olan kazanç eşittir: küçük numaralı çift seçilir."""
    y = np.array([0.0, 1.0, 2.0, 100.0, 101.0, 102.0])
    u, cift = np.abs(y[:, None] - y), np.zeros((6, 6))
    cift[0, 2] = cift[2, 0] = 0.3
    cift[3, 5] = cift[5, 3] = 0.1 + 0.2  # 0,30000000000000004
    girdi = np.arange(6), np.zeros(6), np.ones(6), np.zeros(6, bool), cift, u, np.ones(6)
    assert [(t.urun, t.oteki, t.kazanc) for t in takaslar(*girdi)] == [(0, 1, 0.3), (3, 4, 0.3)]


def test_yan_yana_yanlis_girdi():
    bos = np.zeros((2, 2))
    with pytest.raises(ValueError, match="iki ürün"):
        yan_yana(np.array([1, 1]), np.ones(2), np.ones(2), np.ones(2, bool), bos, bos, np.ones(2), 1.0)
    with pytest.raises(ValueError, match="olmayan göz"):
        yan_yana(np.array([0, 2]), np.ones(2), np.ones(2), np.ones(2, bool), bos, bos, np.ones(2), 1.0)
    e = np.zeros((0, 0))
    assert yan_yana(np.array([], int), np.ones(0), np.ones(2), np.ones(0, bool), e, bos, np.ones(2), 1.0).tolist() == []


# ---------------------------------------------------------------------------
# Y5
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("yontem, h", [("T", 14), ("D", 0)])
def test_y5_geceler_elle(uzun, yontem, h):
    """Kolun her gecesi, elle yürütülen §4.5 ve ardından §4.6'dır: çift ağırlığı karardan önceki `W` haftanın
    turlarından, ufkun gününe ölçekli; takaslar tanımdan."""
    b = _baglam(uzun, yontem)
    b = dataclasses.replace(b, lokasyon=b.lokasyon[:80].reset_index(drop=True))
    d = KOLLAR["Y5"].kur(b, YerlesimAyari(0.03, 1, h))
    lok, c = b.lokasyon, bedel_mod.goz_bedeli(b.lokasyon, PAHALI, 0.03)
    kimlik, u, takas = pd.Index(lok.lokasyon_id), degeni.uzakliklar(lok), {}
    lansman = b.urun.set_index("urun_id").lansman
    kol, ayar = parca.yontem_kolu(yontem)
    plan = kol.planla(kol_girdisi(uzun, UZUN[0], UZUN[-1]), ayar)
    yer = b.onceki
    for gun in GECELER:
        i = int(gun >= SINIR)
        liste, son = b.listeler[i], b.araliklar[i][1]
        if gun not in (UZUN_BAS, SINIR) and h:
            son = min(son, gun + (h - 1) * GUN)
        y4 = _elle_gece(b, yer, liste, gun, son, 0.03)
        # turlar: son 14 gün (veri 24 Temmuz'da başlar, ilk gecede de tam iki hafta vardır)
        x = plan[(plan.tarih >= gun - 14 * GUN) & (plan.tarih < gun)]
        turlar = [set(t.urun_id) for _, t in x.groupby(["tarih", "tur_no"])]
        cift = np.zeros((len(liste),) * 2)
        for t in turlar:
            ic = liste.get_indexer([a for a in t if a in liste])
            cift[np.ix_(ic, ic)] += 2 / len(t)
        np.fill_diagonal(cift, 0)
        cift *= PAHALI.yurume_sn_m * ((son - gun).days + 1) / 14
        ilk = b.gunluk.once(gun).satir_ilk_gun
        malli = np.array([a in yer.index and (a in ilk.index or lansman[a] <= gun + 3 * GUN) for a in liste])
        n, takas[gun] = kimlik.get_indexer(y4), 0
        satir = b.beklenen(gun, son, liste).to_numpy()
        while (t := _elle_takas_hizli(n, satir, c, malli, cift, u, lok.seviye.to_numpy())) is not None:
            n, takas[gun] = _uygula(n, t[1], n[t[2]]), takas[gun] + 1
        yer = pd.Series(kimlik[n].to_numpy(object), index=liste)
        pd.testing.assert_series_equal(_gunun(d, gun), yer, check_names=False, check_index_type=False, obj=str(gun))
    assert min(takas.values()) > 0 and sum(takas.values()) > 20 and max(takas.values()) < 300, takas


def _elle_takas_hizli(yer, satir, c, malli, cift, u, seviye, tasima_sn=120.0):
    """`_elle_takas`, vekili her takasta dizi çarpımıyla baştan hesaplayarak."""
    vekil = lambda y: (cift * u[np.ix_(y, y)]).sum() / 2  # noqa: E731
    once, aday, liste = vekil(yer), [], yer.tolist()
    for j in range(len(yer)):
        for i in range(j):
            if seviye[yer[i]] == seviye[yer[j]]:
                k = once - vekil(_uygula(yer, i, yer[j])) + _elle_kazanc(i, liste[j], liste, satir, c, malli, u, tasima_sn)
                aday.append((-round(float(k), 6), i, j))
    eksi, i, j = min(aday)
    return None if eksi >= 0 else (-eksi, i, j)


def _iliskisiz(t: gecmis.Turlar) -> gecmis.Turlar:
    """Her satır kendi turunda: birlikte istenen çift yoktur."""
    return dataclasses.replace(t, tur=np.arange(len(t.tur), dtype=np.int32))


@pytest.mark.parametrize("yontem", s.YONTEMLER)
def test_iliski_yoksa_y4(uzun, yontem):
    """Hiçbir turda iki ürün yoksa Y5, Y4'tür; ilişki varken ondan ayrılır."""
    b = _baglam(uzun, yontem)
    y4 = KOLLAR["Y4"].kur(b, UZAK)
    assert KOLLAR["Y5"].kur(dataclasses.replace(b, turlar=_iliskisiz(b.turlar)), UZAK).equals(y4)
    y5 = KOLLAR["Y5"].kur(b, UZAK)
    assert not y5.equals(y4) and set(_gunler(y5)) <= set(GECELER)
    dizilis.denetle(y5, uzun.tablolar["depo_lokasyon"])


def test_y5_karar_kaydi_ve_sinirsiz(uzun, monkeypatch):
    """Kayıtta takaslar ayrı durur. Sınırsız Y5, sınırın bağlamadığı yerde Y5'in kendisidir; bağladığında ondan çok
    takas yapar."""
    b, kayit, sinirsiz = _baglam(uzun, "D"), [], []
    y5 = KOLLAR["Y5"].kur(b, UZAK, kayit)
    assert y5.equals(KOLLAR["Y5"].kur(b, UZAK)) and y5.equals(kollar.Y5_SINIRSIZ.kur(b, UZAK, sinirsiz))
    assert kayit == sinirsiz and [k.tarih for k in kayit] == GECELER
    assert sum(k.takas for k in kayit) > 3 and all((k.takas > 0) == (k.takas_sn > 0) for k in kayit)
    assert kollar.Y5_SINIRSIZ.ad not in KOLLAR
    monkeypatch.setattr(kollar, "BIRLIKTE_EN_COK", 1)
    dar = []
    KOLLAR["Y5"].kur(b, UZAK, dar)
    assert max(k.takas for k in dar) == 1


def test_y5_tur_ister(uzun):
    """Tursuz bağlamda öbür kollar kurulur, Y5 `ValueError` verir; sessizce Y4 olmaz. `p` de Y4'teki gibi ister."""
    b = dataclasses.replace(_baglam(uzun), turlar=None)
    KOLLAR["Y4"].kur(b, AYAR)
    with pytest.raises(ValueError, match="turlar"):
        KOLLAR["Y5"].kur(b, AYAR)
    with pytest.raises(ValueError, match="en az 1 hafta"):
        KOLLAR["Y5"].kur(_baglam(uzun), YerlesimAyari(0.3))


def test_baglam_turlari(uzun):
    """Turlar istenirse okunur, bağlamın kendi yönteminden; ilk gecenin `W` haftasından son güne kadardır. Veri daha geç
    başlıyorsa onun ilk gününden."""
    b = kollar.baglam(uzun, UZUN_PENCERE, KESTIRIM, W, "D", UZUN[0])
    assert b.turlar is None
    b = _baglam(uzun, "D")
    assert (b.turlar.gunler[0], b.turlar.gunler[-1]) == (UZUN_BAS - 14 * GUN, pd.Timestamp(UZUN_PENCERE[1]) - GUN)
    beklenen = gecmis.turlar("D", (b.turlar.gunler[0], b.turlar.gunler[-1]), uzun)
    assert (b.turlar.tur == beklenen.tur).all() and (b.turlar.urun_no == beklenen.urun_no).all()
    assert oyuncak_baglam(uzun, ("2023-07-31", "2023-08-10"), "T", UZUN[0]).turlar.gunler[0] == UZUN[0]


@pytest.mark.parametrize("yontem", s.YONTEMLER)
@pytest.mark.parametrize("ad", ("Y5",))
def test_gelecegi_gormez(uzun, ad, yontem):
    """İlk gece, sezon sınırı, sezon içi pazartesiler ve bir hafta ortası; iki toplama yöntemiyle."""
    gelecek_testi(_pahali(ad), uzun, UZUN_PENCERE, UZAK, (UZUN_BAS, SINIR, *PAZARTESILER, "2023-08-31"), yontem, UZUN[0])


@pytest.mark.parametrize("gun", GECELER)
def test_gelecek_testi_turlari_yakalar(uzun, gun):
    """Negatif kontrol: beklenen satırı dürüst okuyan, yalnız o gece turları bir hafta ileriden okuyan Y5 yakalanır."""
    class Goren(kollar.Baglam):
        def gecmis_turlar(self, g):
            return self.turlar.arasi(g, min(g + 6 * GUN, self.turlar.gunler[-1])) if g == gun else super().gecmis_turlar(g)

    with pytest.raises(AssertionError):
        gelecek_testi(_pahali("Y5", Goren), uzun, UZUN_PENCERE, UZAK, (gun,), veri_bas=UZUN[0])


def test_gecmis_turlar_sinirlari(uzun):
    """Karar gününden önceki `W` hafta; karar günü yoktur, verinin başından öncesi istenmez."""
    b = _baglam(uzun)
    assert list(b.gecmis_turlar(SINIR).gunler) == list(pd.date_range(SINIR - 14 * GUN, SINIR - GUN))
    b = oyuncak_baglam(uzun, ("2023-07-31", "2023-08-10"), "T", UZUN[0])
    assert list(b.gecmis_turlar(pd.Timestamp("2023-07-31")).gunler) == list(UZUN[:7])


@pytest.mark.parametrize("yontem", s.YONTEMLER)
@pytest.mark.parametrize("ad", ("Y5",))
def test_belirlenimci(uzun, ad, yontem):
    """Girdi tablolarının satır sırası sonucu değiştirmez."""
    tb = uzun.tablolar
    karisik = {t: tb[t].sample(frac=1, random_state=4).reset_index(drop=True)
               for t in ("toplama_emri", "toplama_satiri", "depo_lokasyon", "yerlesim", "urun_fizik", "urun")}
    veriler = uzun, uzun, dataclasses.replace(uzun, tablolar={**tb, **karisik})
    assert len({dizilis.ozet(KOLLAR[ad].kur(_baglam(v, yontem), UZAK)) for v in veriler}) == 1


# --- Yayımlanan katman ----------------------------------------------------------------------------
@pytest.mark.veri
@pytest.mark.parametrize("yontem", s.YONTEMLER)
def test_kalibrasyon_penceresinde(yayimlanan_yerlesim, yontem):
    """Y5 gerçek boyda: turlar yöntemin planının turlarıdır (iki hafta), yerleşim denetimden geçer, Y4'ten ayrılır ve
    ürünler Y4'ün ilk gecesindeki seviyelerinde kalır."""
    veri = olcu.pencere_oku(s.GECMIS[0], s.KAL[1])
    veri.tablolar.update(urun=gecmis.urun_oku(), yerlesim=yayimlanan_yerlesim)
    b = kollar.baglam(veri, s.KAL, KESTIRIM, W, yontem, turlar=True)
    bas = pd.Timestamp(s.KAL[0])
    kol, ayar = parca.yontem_kolu(yontem)
    plan = kol.planla(kol_girdisi(veri, bas - 14 * GUN, bas - GUN), ayar)
    x = b.gecmis_turlar(bas)
    assert list(x.gunler) == list(pd.date_range(bas - 14 * GUN, bas - GUN)) and len(x.tur) == len(plan)
    for gun in x.gunler:
        beklenen = _plan_turlari(plan, veri, gun)
        assert _gun_turlari(x, gun) == beklenen and beklenen, gun

    ayar = YerlesimAyari(0.1, 4, 28)
    y4, y5 = (KOLLAR[ad].kur(b, ayar) for ad in ("Y4", "Y5"))
    dizilis.denetle(y5, veri.tablolar["depo_lokasyon"])
    seviye = b.lokasyon.set_index("lokasyon_id").seviye
    a, c = _gunun(y4, bas), _gunun(y5, bas)
    assert (a != c).any() and (seviye[a].to_numpy() == seviye[c].to_numpy()).all()

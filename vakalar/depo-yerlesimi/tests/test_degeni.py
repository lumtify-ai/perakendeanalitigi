"""Değeni taşı: açgözlü iyileştirme kaba kuvvetle, Y3 ve Y4 elle yürütülen gecelerle eşlenir."""

import dataclasses

import numpy as np
import pandas as pd
import pytest
from gelecek import KESTIRIM, W, boz, gelecek_testi, oyuncak_baglam
from oyuncak import CIKAN, GIREN, KALAN, SINIR, oyuncak_veri
from test_kollar import BAS, BIT, _elle, _gunun, lok  # noqa: F401  (lok fikstürdür)

from toplama_opt import olcu
from toplama_opt.girdi import is_gunu
from yerlesim_opt import bedel as bedel_mod
from yerlesim_opt import degeni, dizilis, gecmis, kollar, tasima
from yerlesim_opt import sabitler as s
from yerlesim_opt.degeni import hareketler, iyilestir
from yerlesim_opt.kollar import KOLLAR, Kol, YerlesimAyari
from yerlesim_opt.mesafe import goz_arasi_m

GUN = pd.Timedelta(1, "D")
# uzun oyuncak: iki dönemde de sezon içi pazartesi vardır; veri son gecenin iki haftalık ufkunu kapsar
UZUN = pd.date_range("2023-07-24", "2023-09-24")
UZUN_PENCERE = ("2023-08-07", "2023-09-13")
UZUN_BAS = pd.Timestamp(UZUN_PENCERE[0])
PAZARTESILER = [pd.Timestamp(g) for g in ("2023-08-14", "2023-08-28", "2023-09-04", "2023-09-11")]
AYAR = YerlesimAyari(alfa=0.3, p=1, h=14)


# ---------------------------------------------------------------------------
# iyilestir
# ---------------------------------------------------------------------------


def _elle_kazanc(i, g, yer, satir, bedel, malli, uzaklik, tasima_sn) -> float:
    """`i` ürününü `g` gözüne koymanın kazancı; göz doluysa takastır. Spec §4.5'in sözleri, tek tek; yürüyüş 1 m/sn."""
    a = yer[i]
    m = uzaklik[a][g]
    kazanc = satir[i] * (bedel[a] - bedel[g])
    if g not in yer:
        return kazanc - (tasima_sn + m if malli[i] else 0)
    j = list(yer).index(g)
    kazanc += satir[j] * (bedel[g] - bedel[a])
    if malli[i] and malli[j]:
        return kazanc - (3 * tasima_sn + 2 * m)
    return kazanc - (tasima_sn + m if malli[i] or malli[j] else 0)


def _elle_en_iyi(yer, *girdi):
    """Bütün hareketlerin en kazançlısı `(ürün, göz, kazanç)`; eşitlikte küçük (ürün, göz). Kazandıran yoksa `None`."""
    yer = yer.tolist()
    aday = [(-round(float(_elle_kazanc(i, g, yer, *girdi)), 6), i, g)
            for i in range(len(yer)) for g in range(len(girdi[1])) if g != yer[i]]
    eksi, i, g = min(aday, default=(0, 0, 0))
    return None if eksi >= 0 else (i, g, -eksi)


def _uygula(yer, i, g):
    yer = yer.copy()
    yer[yer == g] = yer[i]
    yer[i] = g
    return yer


def _ornek(r, tam: bool):
    """Küçük rastgele örnek; `tam`: tam sayılı, eşitliği bol."""
    n = int(r.integers(1, 11))
    m = int(r.integers(n, n + 4)) if r.random() < 0.8 else n
    x, y = r.integers(0, 2 if tam else 4, m) * 3.0, r.integers(0, 2 if tam else 5, m) * 1.0
    uzaklik = np.abs(x[:, None] - x) + np.abs(y[:, None] - y)
    satir = r.integers(0, 5, n) * 3.0 if tam else r.gamma(1.0, 8.0, n)
    bedel = r.integers(1, 6, m) * 1.0 if tam else r.uniform(1, 12, m)
    return r.permutation(m)[:n], satir, bedel, r.random(n) < 0.7, uzaklik, float(r.choice([0, 1, 3, 8]))


def test_iyilestir_adim_adim_kaba_kuvvet():
    """200 küçük örnekte her adım, bütün hareketlerin elle hesaplanan en iyisidir; durunca kazandıran hareket yoktur."""
    r, adim, esitlik = np.random.default_rng(31), [], 0
    for k in range(200):
        yer, *girdi = _ornek(r, tam=k % 2 == 0)
        bas, yurur = yer.copy(), yer.copy()
        yapilan = list(hareketler(yer, *girdi))
        for h in yapilan:
            i, g, kazanc = _elle_en_iyi(yurur, *girdi)
            assert (h.urun, h.goz) == (i, g) and h.kazanc == pytest.approx(kazanc, abs=2e-6), k
            liste = yurur.tolist()
            esitlik += len({tuple(_uygula(yurur, a, b)) for a in range(len(yer)) for b in range(len(girdi[1]))
                            if b != liste[a] and round(float(_elle_kazanc(a, b, liste, *girdi)), 6) == kazanc}) > 1
            yurur = _uygula(yurur, i, g)
        assert _elle_en_iyi(yurur, *girdi) is None, k
        assert (iyilestir(yer, *girdi) == yurur).all() and (yer == bas).all(), k  # girdi değişmez
        adim.append(len(yapilan))
    assert max(adim) >= 6 and sum(a > 1 for a in adim) > 80 and esitlik > 20


def test_esitlikte_kucuk_numara():
    """Eşit kazançta küçük ürün, sonra küçük göz; eşitlik yürürken boşalan gözle doğsa da."""
    u = np.zeros((4, 4))
    iki = np.array([3.0, 3.0]), np.array([1.0, 1.0, 5.0, 5.0]), np.ones(2, bool)
    assert [h[:2] for h in hareketler(np.array([3, 2]), *iki, u, 1.0)] == [(0, 0), (1, 1)]
    # 0. ürün 0. gözden 1.'ye geçer; 1. ürünün 2. göze olan kazancı, boşalan 0. göze olanla eşittir
    u[1, 3] = u[3, 1] = 1000.0
    girdi = np.array([100.0, 10.0]), np.array([5.0, 1.0, 5.0, 9.0]), np.ones(2, bool)
    assert [h[:3] for h in hareketler(np.array([0, 3]), *girdi, u, 1.0)] == [(0, 1, 399.0), (1, 0, 39.0)]


def test_hareketin_sayilan_suresi():
    """`sure`, kazançtan düşülen taşımadır: taşıma bedavayken çıkan kazançla aradaki fark. `kayit` hareketleri yapıldıkları
    sırayla toplar, sonucu değiştirmez."""
    r, sureli = np.random.default_rng(32), 0
    for k in range(60):
        yer, satir, bedel, malli, uzaklik, tasima_sn = _ornek(r, tam=k % 2 == 0)
        yurur, kayit = yer.copy(), []
        sonuc = iyilestir(yer, satir, bedel, malli, uzaklik, tasima_sn, kayit=kayit)
        assert (sonuc == iyilestir(yer, satir, bedel, malli, uzaklik, tasima_sn)).all()
        assert kayit == list(hareketler(yer, satir, bedel, malli, uzaklik, tasima_sn))
        for h in kayit:
            bedava = _elle_kazanc(h.urun, h.goz, yurur, satir, bedel, malli, 0 * uzaklik, 0.0)
            sure = bedava - _elle_kazanc(h.urun, h.goz, yurur, satir, bedel, malli, uzaklik, tasima_sn)
            assert h.sure == pytest.approx(sure, abs=1e-6)
            yurur, sureli = _uygula(yurur, h.urun, h.goz), sureli + (h.sure > 0)
    assert sureli > 30


def test_iyilestir_bedel_artmaz():
    """Orta boy örnekte her adımda Σ satır × bedel azalır, en az hareketin kazancı kadar; tek göz iki ürüne verilmez."""
    r = np.random.default_rng(7)
    m, n = 90, 60
    x, y = r.uniform(0, 40, (2, m))
    uzaklik = np.abs(x[:, None] - x) + np.abs(y[:, None] - y)
    satir, bedel, malli = r.gamma(0.6, 60, n), r.uniform(4, 30, m), r.random(n) < 0.8
    yer = r.permutation(m)[:n]
    onceki, k = satir @ bedel[yer], 0
    for h in hareketler(yer, satir, bedel, malli, uzaklik, 120.0):
        yer, k = _uygula(yer, h.urun, h.goz), k + 1
        simdi = satir @ bedel[yer]
        assert h.kazanc > 0 and onceki - simdi >= h.kazanc - 1e-5 and len(set(yer)) == n
        onceki = simdi
    assert k > 20


def _orta(lok, n=200, tohum=3):
    """Gerçek gözlerden 260'ı ve `n` ürün: gözler, yer, satır, bedel, mallı."""
    r = np.random.default_rng(tohum)
    kucuk = lok.iloc[np.sort(r.permutation(len(lok))[:260])].reset_index(drop=True)
    return kucuk, r.permutation(len(kucuk))[:n], r.gamma(0.5, 200, n), bedel_mod.goz_bedeli(kucuk, KESTIRIM, 0.3), r.random(n) < 0.7


def test_tasima_pahaliysa_yerinde(lok):
    kucuk, yer, satir, c, _ = _orta(lok)
    u, hepsi = degeni.uzakliklar(kucuk), np.ones(len(yer), bool)
    assert (iyilestir(yer, satir, c, hepsi, u, 1e9) == yer).all()
    assert (iyilestir(yer, satir, c, hepsi, u, 120.0) != yer).any()


def test_tasima_bedavaysa_y2_bedeli(lok):
    """Taşıma ve yürüyüş bedavaysa varılan bedel, satırı çok olanı ucuz göze koymanınkidir."""
    kucuk, yer, satir, c, malli = _orta(lok)
    sonuc = iyilestir(yer, satir, c, malli, np.zeros((len(kucuk),) * 2), 0.0)
    assert satir @ c[sonuc] == pytest.approx(np.sort(satir)[::-1] @ np.sort(c)[:len(satir)])
    assert satir @ c[yer] > 1.2 * (satir @ c[sonuc])


def test_malsiz_bedava():
    """Tek satırlık kazanç malsız ürünü taşımaya yeter, mallıyı taşımaya yetmez."""
    uzaklik, c = np.array([[0.0, 5.0], [5.0, 0.0]]), np.array([3.0, 2.0])

    def son(satir, malli, yer=(0,)):
        return iyilestir(np.array(yer), np.array(satir, float), c, np.array(malli), uzaklik, 120.0).tolist()

    assert son([1], [False]) == [1] and son([1], [True]) == [0]
    assert son([125], [True]) == [0] and son([126], [True]) == [1]  # 120 sn + 5 m
    # takas: ikisi mallı 3 × 120 + 2 × 5; biri mallı 120 + 5; ikisi malsız 0
    for malli, sure in (((True, True), 370), ((True, False), 125), ((False, True), 125), ((False, False), 0)):
        assert son([sure, 0], malli, (0, 1)) == [0, 1] and son([sure + 1, 0], malli, (0, 1)) == [1, 0], malli


def test_hareketin_suresi_olcumunki(lok):
    """Her hareketin kazancı = beklenen satırın bedelindeki düşüş − ölçümün (`tasima.gece`, `saat`) o tek hareket için
    yazdığı süre: karar ve ölçüm aynı formülü kullanır."""
    kucuk, yer, satir, c, malli = _orta(lok)
    ad = np.array([f"u{i:03d}" for i in range(len(yer))], object)
    seri = lambda y: pd.Series(kucuk.lokasyon_id.to_numpy(object)[y], index=ad)  # noqa: E731
    gorulen = set()
    for h in hareketler(yer, satir, c, malli, degeni.uzakliklar(kucuk)):
        yeni, j = _uygula(yer, h.urun, h.goz), np.flatnonzero(yer == h.goz)
        gece = tasima.gece(seri(yer), seri(yeni), ad[malli], kucuk)
        assert h.kazanc == pytest.approx(satir @ (c[yer] - c[yeni]) - 3600 * tasima.saat(gece), abs=2e-6)
        gorulen.add((bool(malli[h.urun]), bool(malli[j[0]]) if len(j) else None))
        yer = yeni
    assert {(True, None), (False, None), (True, True)} <= gorulen and {(True, False), (False, True)} & gorulen


def test_uzakliklar(lok):
    parca = lok.iloc[::37].reset_index(drop=True)
    x, y, u = parca.x.to_numpy(), parca.y.to_numpy(), degeni.uzakliklar(parca)
    assert u.shape == (len(parca),) * 2 and (u == u.T).all() and (np.diag(u) == 0).all()
    assert all(u[i, j] == goz_arasi_m(x[i], y[i], x[j], y[j]) for i, j in np.random.default_rng(1).integers(0, len(parca), (50, 2)))


def test_iyilestir_yanlis_girdi():
    c, u = np.ones(3), np.zeros((3, 3))
    with pytest.raises(ValueError, match="iki ürün"):
        iyilestir(np.array([1, 1]), np.ones(2), c, np.ones(2, bool), u)
    with pytest.raises(ValueError, match="olmayan göz"):
        iyilestir(np.array([1, -1]), np.ones(2), c, np.ones(2, bool), u)
    assert iyilestir(np.array([], int), np.ones(0), c, np.ones(0, bool), u).tolist() == []


# ---------------------------------------------------------------------------
# Y3, Y4
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def uzun():
    """Dokuz haftalık oyuncak; ürünler ilk on rafa sıkışık, çok satanlar her pazartesi değişir."""
    v = oyuncak_veri(gunler=UZUN)
    tb, r = v.tablolar, np.random.default_rng(17)
    ilk = tb["depo_lokasyon"].lokasyon_id.to_numpy(object)[:80]
    y = tb["yerlesim"]
    y = y.assign(lokasyon_id=np.concatenate([r.permutation(ilk)[:len(g)] for _, g in y.groupby("gecerli_bas")]))
    e, st = tb["toplama_emri"], tb["toplama_satiri"]
    gun = is_gunu(e, tb["vardiya"]).to_numpy()[pd.Index(e.emir_id).get_indexer(st.emir_id)]
    hafta = (pd.DatetimeIndex(gun) - UZUN[0]).days.to_numpy() // 7
    urun = np.array([r.permutation(np.array(KALAN + CIKAN + GIREN, object)) for _ in range(hafta.max() + 1)])
    yeni = urun[hafta, (56 * r.random(len(st)) ** 3).astype(int)]
    return dataclasses.replace(v, tablolar={**tb, "yerlesim": y, "toplama_satiri": st.assign(urun_id=yeni)})


def _sinifli(b, sinif) -> kollar.Baglam:
    return sinif(**{f.name: getattr(b, f.name) for f in dataclasses.fields(b)})


def _baglam(veri) -> kollar.Baglam:
    return oyuncak_baglam(veri, UZUN_PENCERE, veri_bas=UZUN[0])


def _gunler(d, bas=UZUN_BAS) -> list[pd.Timestamp]:
    return sorted(pd.Timestamp(g) for g in d.gecerli_bas[d.gecerli_bas >= bas].unique())


def _elle_gece(b, onceki: pd.Series, liste, gun, son, alfa) -> pd.Series:
    """Spec §4.5'in bir gecesi, bağımsız yazım: `onceki` ürün -> göz, `liste` gecenin ürünleri."""
    lok, satir = b.lokasyon, b.beklenen(gun, son, liste)
    c = bedel_mod.goz_bedeli(lok, b.kestirim, alfa)
    yer = {u: g for u, g in onceki.items() if u in set(liste)}
    bos = [g for g in bedel_mod.ucuzdan(lok, c) if g not in set(yer.values())]
    for u in sorted(set(liste) - set(yer), key=lambda u: (-satir[u], u)):
        yer[u] = bos.pop(0)
    lansman = b.urun.set_index("urun_id").lansman
    ilk = {u: b.gunluk.gunler[m > 0].min() for u, m in zip(b.gunluk.urun, b.gunluk.satir) if m.any()}
    # malı depoda olan ve dün gece gözü olan ürün taşınır; yeni ürünün ilk yerleşmesi taşıma sayılmaz (§3)
    malli = np.array([u in onceki.index and (ilk.get(u, gun) < gun or lansman[u] <= gun + 3 * GUN) for u in liste])
    kimlik, x, y = lok.lokasyon_id.tolist(), lok.x.to_numpy(), lok.y.to_numpy()
    girdi = satir.to_numpy(), c, malli, goz_arasi_m(x[:, None], y[:, None], x, y), 120.0
    n = np.array([kimlik.index(yer[u]) for u in liste])
    while (h := _elle_en_iyi(n, *girdi)) is not None:
        n = _uygula(n, *h[:2])
    return pd.Series([kimlik[g] for g in n], index=liste)


@pytest.mark.parametrize("ad, h", [("Y3", 0), ("Y4", 14), ("Y4", 0)])
def test_geceler_elle(uzun, ad, h):
    """Kolun her gecesi (ilk gece, sezon sınırı, sezon içi pazartesiler) elle yürütülen spec §4.5'le aynıdır."""
    b = _baglam(uzun)
    b = dataclasses.replace(b, lokasyon=b.lokasyon[:80].reset_index(drop=True))
    d = KOLLAR[ad].kur(b, YerlesimAyari(alfa=1.0, p=1, h=h))
    yer, tasinan = b.onceki, {}
    for gun in [UZUN_BAS, SINIR] if ad == "Y3" else sorted([UZUN_BAS, SINIR, *PAZARTESILER]):
        i = int(gun >= SINIR)
        son = b.araliklar[i][1]
        if gun not in (UZUN_BAS, SINIR) and h:
            son = min(son, gun + (h - 1) * GUN)
        yeni = _elle_gece(b, yer, b.listeler[i], gun, son, 1.0)
        pd.testing.assert_series_equal(_gunun(d, gun), yeni, check_names=False, check_index_type=False, obj=str(gun))
        kalan = yeni.index.intersection(yer.index)
        tasinan[gun] = int((yeni[kalan] != yer[kalan]).sum())
        yer = yeni
    # sınırdan bir hafta önceki gecenin ufku kısadır, bu dar depoda hareketsiz kalabilir
    assert all(k > 0 for gun, k in tasinan.items() if gun != SINIR - 7 * GUN), tasinan


def test_y3_yalniz_sezon_basi(uzun):
    """Y3 yalnız pencerenin ilk gününde ve sezon sınırında değişir; `p` ve `h`'ye bakmaz. İlk gecesi Y4'ünküdür."""
    b = _baglam(uzun)
    d = KOLLAR["Y3"].kur(b, AYAR)
    assert _gunler(d) == [UZUN_BAS, SINIR]
    assert d.equals(KOLLAR["Y3"].kur(b, YerlesimAyari(alfa=0.3)))
    y4 = KOLLAR["Y4"].kur(b, AYAR)
    assert _gunun(y4, UZUN_BAS).equals(_gunun(d, UZUN_BAS))
    dizilis.denetle(y4, uzun.tablolar["depo_lokasyon"])


def test_y3_satirsiz_urun_yerinde(lok):
    """Satır beklenmeyen ürün, gözünü başka ürün almadıkça kıpırdamaz; hiçbirinden beklenmiyorsa kimse kıpırdamaz."""
    b = _elle([0] * 12, lok)
    assert _gunun(KOLLAR["Y3"].kur(b, AYAR), BAS).equals(b.onceki)
    assert not _gunun(KOLLAR["Y2"].kur(b, AYAR), BAS).equals(b.onceki)

    hiz = np.where(np.arange(300) % 2, np.random.default_rng(5).integers(1, 61, 300), 0)
    for gozler in (lok, lok[:300]):  # boş göz bol; hiç yok
        b = _elle(hiz, gozler)
        y = _gunun(KOLLAR["Y3"].kur(b, AYAR), BAS)
        oynayan = y.index[(y != b.onceki) & (hiz == 0)]
        assert (y != b.onceki).any() and b.onceki[oynayan].isin(y).all() and (len(oynayan) > 0) == (len(gozler) == 300)


def test_y3_az_tasir(uzun):
    """Y3, Y2'den az taşır; beklenen satırdaki bedeli de Y2'ninkinden az olamaz."""
    b = _baglam(uzun)
    lansman = b.urun.set_index("urun_id").lansman
    c = pd.Series(bedel_mod.goz_bedeli(b.lokasyon, KESTIRIM, 0.3), b.lokasyon.lokasyon_id)
    satir = b.beklenen(UZUN_BAS, b.araliklar[0][1], b.listeler[0])
    urun, tutar = [], []
    for ad in ("Y3", "Y2"):
        d = KOLLAR[ad].kur(b, AYAR)
        urun.append(tasima.geceler(d, UZUN_PENCERE, b.gunluk.satir_ilk_gun, lansman, b.lokasyon).urun.sum())
        tutar.append(satir.to_numpy() @ c[_gunun(d, UZUN_BAS)[satir.index]].to_numpy())
    assert 0 < urun[0] < urun[1] and tutar[0] >= tutar[1] - 1e-6


@pytest.mark.parametrize("p, h, geceler", [
    (1, 14, [("08-07", "08-20"), ("08-14", "08-20"), ("08-21", None), ("08-28", "09-10"), ("09-04", "09-17"), ("09-11", "09-24")]),
    (1, 0, [("08-07", "08-20"), ("08-14", "08-20"), ("08-21", None), ("08-28", None), ("09-04", None), ("09-11", None)]),
    (2, 28, [("08-07", "08-20"), ("08-21", None), ("09-04", "10-01")]),  # 21 Ağustos iki hafta sonradır ama sezon başıdır
    (3, 5, [("08-07", "08-20"), ("08-21", None), ("09-11", "09-15")]),   # sayım sınırda yeniden başlar
    (4, 14, [("08-07", "08-20"), ("08-21", None)]),
])
def test_y4_p_takvimi_ve_ufuk(uzun, p, h, geceler):
    bakilan = []

    class Yazan(kollar.Baglam):
        def beklenen(self, gun, son_gun, liste):
            bakilan.append((pd.Timestamp(gun), pd.Timestamp(son_gun)))
            return super().beklenen(gun, son_gun, liste)

    d = KOLLAR["Y4"].kur(_sinifli(_baglam(uzun), Yazan), YerlesimAyari(0.3, p, h))
    assert bakilan == [(pd.Timestamp(f"2023-{a}"), pd.Timestamp(f"2023-{c}" if c else "2024-02-11")) for a, c in geceler]
    assert {UZUN_BAS, SINIR} <= set(_gunler(d)) <= {a for a, _ in bakilan}


def test_sezon_ici_gunler():
    """Başlangıç pazartesi değilse ilk sezon içi gece, ondan en az `p` hafta sonraki ilk pazartesidir."""
    t = pd.Timestamp
    assert list(kollar.sezon_ici(t("2023-08-18"), t("2023-09-11"), 1)) == [t("2023-08-28"), t("2023-09-04"), t("2023-09-11")]
    assert list(kollar.sezon_ici(t("2023-08-21"), t("2023-09-18"), 2)) == [t("2023-09-04"), t("2023-09-18")]
    assert list(kollar.sezon_ici(t("2023-08-21"), t("2023-08-27"), 1)) == []


def test_y4_degismeyen_gece_satir_vermez(lok):
    """Hızlar aynı kaldıkça sezon içi gecede hareket yoktur, tabloya yeni diziliş yazılmaz."""
    d = KOLLAR["Y4"].kur(_elle([9, 5, 1], lok), YerlesimAyari(0.3, 1, 0))
    assert _gunler(d, BAS) == [BAS] and d.gecerli_bit.max() == BIT


@pytest.mark.parametrize("ad, geceler", [("Y3", [UZUN_BAS, SINIR]), ("Y4", sorted([UZUN_BAS, SINIR, *PAZARTESILER]))])
def test_karar_kaydi(uzun, ad, geceler):
    """`kayit` her karar gecesinin saydığı taşımayı yazar, yerleşimi değiştirmez. Kararın saydığı, gecenin net
    değişiminden ölçülenin üst sınırıdır."""
    b, kayit = _baglam(uzun), []
    d = KOLLAR[ad].kur(b, AYAR, kayit)
    assert d.equals(KOLLAR[ad].kur(b, AYAR))
    assert [k.tarih for k in kayit] == geceler and all(k.takas == k.takas_sn == 0 for k in kayit)
    g = tasima.geceler(d, UZUN_PENCERE, b.gunluk.satir_ilk_gun, b.urun.set_index("urun_id").lansman, b.lokasyon).set_index("tarih")
    for k in kayit:
        olculen = tasima.saat(g.loc[[k.tarih]]) * 3600 if k.tarih in g.index else 0.0
        assert (k.hareket > 0) == (k.hareket_sn > 0) and k.hareket_sn >= olculen - 1e-6, k
    assert kayit[0].hareket_sn > 0


def test_y4_p_ister(lok):
    with pytest.raises(ValueError, match="en az 1 hafta"):
        KOLLAR["Y4"].kur(_elle([1, 2], lok), YerlesimAyari(0.3))


@pytest.mark.parametrize("ad", ("Y3", "Y4"))
def test_gelecegi_gormez(uzun, ad):
    """İlk gece, sezon sınırı, sezon içi pazartesiler ve bir hafta ortası."""
    gelecek_testi(KOLLAR[ad], uzun, UZUN_PENCERE, AYAR, (UZUN_BAS, SINIR, *PAZARTESILER, "2023-08-31"), veri_bas=UZUN[0])


@pytest.mark.parametrize("gun", PAZARTESILER)
def test_gelecek_testi_sezon_icinde_yakalar(uzun, gun):
    """Koşul sezon içinde boş geçmez: Y4 o pazartesi taşır, önceki haftanın satırları değişince o gece değişir ve yalnız
    o gece geleceği okuyan bir Y4 yakalanır."""
    d = KOLLAR["Y4"].kur(_baglam(uzun), AYAR)
    assert gun in _gunler(d)
    assert not _gunun(d, gun).equals(_gunun(KOLLAR["Y4"].kur(_baglam(boz(uzun, gun - 7 * GUN)), AYAR), gun))

    class Goren(kollar.Baglam):
        def beklenen(self, g, son_gun, liste):
            return (self.gercek if g == gun else super().beklenen)(g, son_gun, liste)

    with pytest.raises(AssertionError):
        gelecek_testi(Kol("goren", lambda b, a: KOLLAR["Y4"].kur(_sinifli(b, Goren), a)), uzun, UZUN_PENCERE, AYAR, (gun,), veri_bas=UZUN[0])


@pytest.mark.parametrize("ad", ("Y3", "Y4"))
def test_belirlenimci(uzun, ad):
    """Girdi tablolarının satır sırası, sezon içi geceler dahil, sonucu değiştirmez."""
    tb = uzun.tablolar
    karisik = {t: tb[t].sample(frac=1, random_state=4).reset_index(drop=True)
               for t in ("toplama_emri", "toplama_satiri", "depo_lokasyon", "yerlesim", "urun_fizik", "urun")}
    veriler = uzun, uzun, dataclasses.replace(uzun, tablolar={**tb, **karisik})
    assert len({dizilis.ozet(KOLLAR[ad].kur(_baglam(v), AYAR)) for v in veriler}) == 1


def test_izgaralar():
    """Kalibrasyondan önce yazılmıştır, sonra değişmez."""
    assert (s.ALFA_IZGARA, s.P_IZGARA, s.H_IZGARA) == ((0.0, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0), (1, 2, 4, 8), (14, 28, 56, 0))


# --- Yayımlanan katman ----------------------------------------------------------------------------
@pytest.mark.veri
def test_kalibrasyon_penceresinde(yayimlanan_yerlesim):
    """Y3 ve Y4 gerçek boyda: denetimden geçer, sezon sınırı gecesinde Y2'den az taşır."""
    veri = olcu.pencere_oku(s.GECMIS[0], s.KAL[1])
    veri.tablolar.update(urun=gecmis.urun_oku(), yerlesim=yayimlanan_yerlesim)
    b = kollar.baglam(veri, s.KAL, KESTIRIM, W, "D")
    lansman, tasinan = b.urun.set_index("urun_id").lansman, {}
    for ad in ("Y2", "Y3", "Y4"):
        d = KOLLAR[ad].kur(b, YerlesimAyari(0.1, 4, 28))
        dizilis.denetle(d, veri.tablolar["depo_lokasyon"])
        tasinan[ad] = tasima.geceler(d, s.KAL, b.gunluk.satir_ilk_gun, lansman, b.lokasyon).urun.tolist()
    print(tasinan)
    assert [len(tasinan[ad]) for ad in ("Y2", "Y3")] == [1, 1] and 1 < len(tasinan["Y4"]) <= 5
    assert 0 < tasinan["Y3"][0] == tasinan["Y4"][0] < tasinan["Y2"][0]

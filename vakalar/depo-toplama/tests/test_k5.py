"""K5: K4'ün dalgalarında kurulan gruplar yerel aramayla iyileşir."""

import dataclasses
import itertools

import numpy as np
import pandas as pd
import pytest
from gelecek import T_LISTESI, gelecek_testi
from oyuncak import BUYUK, PENCERE
from test_k3 import ARABA, _havuz, _metin, _rastgele, _sure

from toplama_opt import girdi, kesim, kollar, olcu, yakinlik, yerel, yurume
from toplama_opt.ayar import Ayar
from toplama_opt.sabitler import AYIRMA_SN, EN_COK_SIPARIS, PLAN_HIZI_M_SN

# Oyuncak depoda ertelemesiz havuzlar birer gruba sığar, yerel aramaya iş kalmaz; ertelemeliler sığmaz.
AYARLAR = (Ayar(dalga_dk=60, son_dk=30, aksam_dalga_dk=120, yerel_tur=5),
           Ayar(dalga_dk=30, son_dk=15, aksam_dalga_dk=360, aksam_ertele=True, yerel_tur=2))
SONA_KADAR = 100  # yerel aramanın kendiliğinden durduğu kadar tur


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, *PENCERE)


def _hamleler(grup, hacim, en_cok):
    """Tek hamleyle varılan, sınırlara uyan bütün gruplamalar: taşı (yeni gruba da), değiştir."""
    n, yeni = len(grup), grup.max() + 1
    aday = []
    for i in range(n):
        for k in range(yeni + 1):
            if k != grup[i]:
                b = grup.copy()
                b[i] = k
                aday.append(b)
    for i, j in itertools.combinations(range(n), 2):
        if grup[i] != grup[j]:
            b = grup.copy()
            b[i], b[j] = grup[j], grup[i]
            aday.append(b)
    return [np.unique(b, return_inverse=True)[1] for b in aday
            if np.bincount(b).max() <= en_cok and np.bincount(b, weights=hacim).max() <= ARABA + 1e-9]


def _en_kisa_hamle(h, grup, ayirma, en_cok):
    """Tek hamleyle varılan gruplamaların en kısası (sn); `_sure`'nin bütün gruplamalara birden uygulanışı."""
    g = np.array(_hamleler(grup, h.hacim, en_cok))
    n, tur = len(h), g[:, h.satir_emir] + len(h) * np.arange(len(g))[:, None]
    metre = yurume.en_kisa_m(tur.ravel(), np.tile(h.x, len(g)), np.tile(h.y, len(g)), n * len(g))
    boy = np.array([np.bincount(b, minlength=n) for b in g])
    ayrilan = (np.take_along_axis(boy, g, axis=1)[:, h.satir_emir] > 1).sum(axis=1)
    return (metre.reshape(len(g), n).sum(axis=1) / PLAN_HIZI_M_SN + ayirma * ayrilan).min()


# --- iyilestir --------------------------------------------------------------------------
@pytest.mark.parametrize("ayirma", [0, 10, 30])
def test_k5_yerel_en_iyi(ayirma):
    """Arama kendiliğinden durduğunda, hamlelerin budamasız yazımı da iyileştiren hamle bulamaz. Başlangıç
    K3'ün ve rastgele grupların; sınır 4 ve 20 sipariş, dar hacim."""
    r = np.random.default_rng(23 + ayirma)
    ayar = Ayar(ayirma_sn=ayirma, yerel_tur=SONA_KADAR)
    iyilesen = 0
    for n, koridor, en_cok in ((9, 16, 4), (14, 16, 20), (14, 3, 4), (18, 16, 5), (18, 5, 20), (30, 16, 6), (12, 2, 20)) * 2:
        h = _rastgele(r, n, koridor, hacim=(20, 160))
        for bas in (yakinlik.grupla(h, ayar, en_cok), np.arange(n), r.permutation(n) // 2):
            grup = yerel.iyilestir(h, bas, ayar, en_cok)
            sure = _sure(h, grup, ayirma)
            assert sure <= _sure(h, bas, ayirma) + 1e-6
            iyilesen += sure < _sure(h, bas, ayirma) - 1
            assert _en_kisa_hamle(h, grup, ayirma, en_cok) >= sure - 2 * yerel.EN_AZ_KAZANC_SN
    assert iyilesen > 15


def test_k5_yerel_en_iyi_cok_havuz():
    """Aynı sınav, birlikte ilerleyen çok sayıda küçük havuzda: yeniden ele alınmayan çift gerçekten hamlesizdir
    (boş grubun yanındaki de)."""
    r = np.random.default_rng(0)
    ayar = Ayar(ayirma_sn=20, yerel_tur=SONA_KADAR)
    havuzlar = [_rastgele(r, int(n), hacim=(20, 160)) for n in r.integers(6, 14, 400)]
    bas = [r.permutation(len(h)) // 2 for h in havuzlar]
    for h, grup in zip(havuzlar, yerel.iyilestir_hepsi(havuzlar, bas, ayar), strict=True):
        assert _en_kisa_hamle(h, grup, 20, EN_COK_SIPARIS) >= yakinlik.plan_sn(h, grup, ayar) - 2 * yerel.EN_AZ_KAZANC_SN


def test_hamle_turleri():
    """Her hamle türü tek başına gerekliyken bulunur; ayırma, grup tek siparişe inince ya da tek siparişten
    çıkınca değişir."""
    ayar = Ayar(ayirma_sn=10, yerel_tur=1)
    sol, sag = [(0, 25)], [(15, 25)]
    # taşı: yanlış gruptaki sipariş
    h = _havuz([sol, sol, sag, sag, sag])
    assert yerel.iyilestir(h, np.array([0, 0, 0, 1, 1]), ayar).tolist() == [0, 0, 1, 1, 1]
    # değiştir: gruplar doluyken taşınamaz
    h = _havuz([sol, sag, sol, sag], [240.0] * 4)
    assert yerel.iyilestir(h, np.array([0, 0, 1, 1]), ayar).tolist() == [0, 1, 0, 1]
    # tek siparişli grup öbürüne katılır, boşalan grup kalkar
    h = _havuz([sol, sol, sol])
    assert yerel.iyilestir(h, np.array([0, 0, 1]), ayar).tolist() == [0, 0, 0]
    # yeni tek siparişli grup: P-SEVK'in iki yanı 14 sn kazandırır, ayırma 2 × 10 sn'dir
    h = _havuz([[(7, 0)], [(8, 0)]])
    assert yerel.iyilestir(h, np.array([0, 0]), ayar).tolist() == [0, 1]
    assert yerel.iyilestir(h, np.array([0, 0]), dataclasses.replace(ayar, ayirma_sn=6.9)).tolist() == [0, 0]
    # kalan grup çok siparişliyse yalnız ayrılanın satırı ayırmadan çıkar: 14 sn'ye karşı 10
    h = _havuz([[(7, 0)], [(7, 0)], [(8, 0)]])
    assert yerel.iyilestir(h, np.array([0, 0, 0]), ayar).tolist() == [0, 0, 0]


def test_k5_k4ten_kotu_degil(g):
    """Her havuzda planlanan süre K4'ünkinden uzun değildir; bazılarında kısadır."""
    kisalan = 0  # ertelemeli üç sabah havuzu
    for ayar in AYARLAR:
        d = kesim.kesim_dalgalari(g, ayar)
        havuzlar = yakinlik.dalga_havuzlari(g, d.serbest, d.tek, d.gun)
        k4 = yakinlik.grupla_hepsi(havuzlar, ayar)
        k5 = yerel.iyilestir_hepsi(havuzlar, k4, ayar)
        fark = [_sure(h, a, AYIRMA_SN) - _sure(h, b, AYIRMA_SN) for h, a, b in zip(havuzlar, k4, k5, strict=True)]
        assert min(fark) >= -1e-6
        kisalan += sum(f > 1 for f in fark)
        # birlikte ilerlemek tek tek çağırmakla aynı
        for h, a, b in zip(havuzlar, k4, k5):
            np.testing.assert_array_equal(yerel.iyilestir(h, a, ayar), b)
    assert kisalan == 3


@pytest.mark.parametrize("en_cok", [3, EN_COK_SIPARIS])
def test_k5_sinirlar(en_cok):
    """En çok `en_cok` sipariş ve 480 dm³; gruplar en küçük siparişlerinin sırasıyla boşluksuz numaralıdır."""
    r = np.random.default_rng(8)
    ayar = Ayar(ayirma_sn=5, yerel_tur=SONA_KADAR)
    degisen = 0
    for hacim in ((1, 5), (20, 200), (100, 300)):
        h = _rastgele(r, 90, hacim=hacim)
        a = yakinlik.grupla(h, ayar, en_cok)
        b = yerel.iyilestir(h, a, ayar, en_cok)
        for grup in (a, b):
            assert np.bincount(grup).max() <= en_cok and np.bincount(grup, weights=h.hacim).max() <= ARABA + 1e-9
        _, ilk = np.unique(b, return_index=True)
        assert (np.diff(ilk) > 0).all() and b.max() + 1 == len(ilk)
        degisen += (a != b).any()
    assert degisen >= 2


def test_yerel_tur_artinca_kotulesmez():
    h = _rastgele(np.random.default_rng(3), 120, hacim=(1, 30))
    a = yakinlik.grupla(h, Ayar())
    s = [yakinlik.plan_sn(h, yerel.iyilestir(h, a, Ayar(yerel_tur=t)), Ayar()) for t in range(6)]
    assert s[0] == yakinlik.plan_sn(h, a, Ayar()) and s[1] < s[0] and s == sorted(s, reverse=True)


def test_iyilestir_girdiyi_dogrular():
    h = _havuz([[(0, 5)]] * 3, [200.0] * 3)
    for grup, en_cok in (([0, 0, 0], 20), ([0, 0, 1], 1), ([0, 0], 20)):
        with pytest.raises(ValueError):
            yerel.iyilestir(h, np.array(grup), Ayar(yerel_tur=1), en_cok)
    assert yerel.iyilestir_hepsi([], [], Ayar(yerel_tur=1)) == []


# --- kol ------------------------------------------------------------------------------
def test_k5_izgarasi_yerel_arar():
    """K5'in her ayarında yerel arama açıktır; kapalı olsaydı K4 olurdu."""
    ayarlar = kollar.KOLLAR["K5"].izgara()
    assert ayarlar and all(a.yerel_tur >= 1 for a in ayarlar)


@pytest.mark.parametrize("ayar", AYARLAR)
def test_yerel_tur_sifir_k4(g, ayar):
    ayar = dataclasses.replace(ayar, yerel_tur=0)
    pd.testing.assert_frame_equal(kollar.KOLLAR["K5"].planla(g, ayar), kollar.KOLLAR["K4"].planla(g, ayar),
                                  check_exact=True)


@pytest.mark.parametrize("ayar", AYARLAR)
def test_k5_takvim_k4un(oyuncak, g, ayar):
    """Yalnız gruplar değişir: siparişin günü ve serbest anı, mağaza turları, sığmayan ve son dakika
    siparişlerinin tek başına turu K4'ünkidir. Motor planı ölçer."""
    a, b = (_metin(kollar.KOLLAR[ad].planla(g, ayar)) for ad in ("K4", "K5"))

    def siparis(p):
        p = p.assign(boy=p.groupby(["tarih", "tur_no"]).emir_id.transform("nunique"))
        return p.drop_duplicates("emir_id").set_index("emir_id").sort_index()

    sa, sb = siparis(a), siparis(b)
    pd.testing.assert_frame_equal(sa[["tarih", "serbest_dk"]], sb[["tarih", "serbest_dk"]])
    assert sb.boy.max() <= EN_COK_SIPARIS and (sa.oncelik != sb.oncelik).any() == ayar.aksam_ertele
    d = kesim.kesim_dalgalari(g, ayar)
    tek = g.emir.emir_id[d.tek].tolist()
    assert BUYUK in tek and len(tek) > 4 and (sb.boy[tek] == 1).all()
    np.testing.assert_array_equal(sa.oncelik[tek], sb.oncelik[tek])
    m = [p[p.emir_id.str.startswith("M-")].drop(columns="tur_no").reset_index(drop=True) for p in (a, b)]
    pd.testing.assert_frame_equal(*m)
    o = olcu.olc(kollar.KOLLAR["K5"].planla(g, ayar), olcu.pencere_verisi(oyuncak, *PENCERE, AYIRMA_SN), 0)
    assert o["olculmeyen_satir"] == 0 and o["emir"] == len(g.emir)


@pytest.mark.parametrize("ayar", AYARLAR)
def test_gelecegi_gormez(ayar, oyuncak, g):
    a = gelecek_testi(kollar.KOLLAR["K5"], g, ayar, T_LISTESI[1:], oyuncak)
    assert "oncelik" in a and (a.groupby("tur_no").emir_id.nunique() > 1).sum() > 5


def test_belirlenimci(oyuncak, g, monkeypatch):
    ayar = AYARLAR[1]
    a = kollar.KOLLAR["K5"].planla(g, ayar)
    pd.testing.assert_frame_equal(a, kollar.KOLLAR["K5"].planla(g, ayar))
    tb = {**oyuncak.tablolar, "toplama_emri": oyuncak.tablolar["toplama_emri"].sample(frac=1, random_state=2)}
    g2 = girdi.kol_girdisi(dataclasses.replace(oyuncak, tablolar=tb), *PENCERE)
    pd.testing.assert_frame_equal(_metin(a), _metin(kollar.KOLLAR["K5"].planla(g2, ayar)), check_exact=True)
    monkeypatch.setattr(yerel, "PARTI_CIFT", 1)  # kaçar kaçar hesaplandığı sonucu değiştirmez
    pd.testing.assert_frame_equal(a, kollar.KOLLAR["K5"].planla(g, ayar), check_exact=True)

"""Optimuma uzaklık (`rota_opt.tam`): küçük örneklerde küme bölme modeli (PuLP/CBC).

Sütunlar `rotalari_say`'ın geçerli rotaları (pay 0'da planlanan ihlali 0, sürüş sınırı içinde) ve uzak
teslimatın parsiyeli; tam ≤ K5 kurgu gereği (Ruling R25). Kaba kuvvet ve budamasız sayım yalnız
`zaman`'ın fonksiyonlarıyla kurulur."""

import dataclasses
import itertools
from collections import Counter

import pandas as pd
import pytest
from perakende_veri.lojistik.sabitler import KIRALIK_PRIM

from oyuncak import ADAPAZARI, ISTANBUL, IZMIT, PAZARTESILER, sehir_girdisi, tek_sefer_girdisi
from rota_opt import denetim, girdi, kollar, sabitler, tam, yerel, zaman
from rota_opt.ayar import Ayar

EPS = sabitler.EPS
PARSIYEL = sabitler.PARSIYEL
ERZURUM = ("Erzurum", "Doğu Anadolu", 39.905, 41.265)
A0 = Ayar(guvenlik_dk=0)


def _bes():
    """Beş teslimat: iki İzmit, dar pencereli Adapazarı, İstanbul ve uzak Erzurum (parsiyel ya da
    kendi aracı; tarife iki katı, kendi aracı yarışır)."""
    x = sehir_girdisi([{"yer": IZMIT, "palet": 2}, {"yer": ADAPAZARI, "pencere": (360, 600)},
                       {"yer": ISTANBUL, "palet": 3}, {"yer": IZMIT, "palet": 3, "pencere": (420, 560)},
                       {"yer": ERZURUM, "palet": 6, "varis_gun": 3}])
    return dataclasses.replace(x, parsiyel_tarife=x.parsiyel_tarife.assign(
        palet_tl=x.parsiyel_tarife.palet_tl * 2.0))


def _dar_filo(x):
    """Öz filo yalnız bir kamyonet: öbür her rota kiralık primi öder."""
    oz = x.filo[x.filo.arac_tipi == "kamyonet"].head(1)
    return dataclasses.replace(x, filo=oz.reset_index(drop=True))


def _rota_degerleri(blok, x, a):
    """`blok` (pay 1'li teslimatlar) tek rota olarak: tip → en ucuz TL, bütün sıralar, en geç ihlalsiz
    kalkış, sürüş sınırı; `zaman` ile."""
    b = zaman.baglam(x)
    deger = {}
    for sira_ in itertools.permutations(sorted(blok)):
        paylar = [1.0] * len(sira_)
        yuk = sum(pd.Series([b.teslimat[t].palet, b.teslimat[t].hacim_dm3, b.teslimat[t].agirlik_kg])
                  for t in sira_).to_numpy()
        for tip in zaman.uygun_tipler(yuk, sira_, x):
            k = zaman.en_gec_kalkis(sira_, paylar, tip, x, a)
            if k is None:
                continue
            c = zaman.cizelge(sira_, paylar, tip, k, x)
            if c.surus_dk * (1 + a.surus_payi) > b.kural[4] + EPS:
                continue
            tl = zaman.rota_tl(c, tip, x)
            deger[tip] = min(deger.get(tip, float("inf")), tl)
    return deger


def _bolusumler(ogeler):
    if not ogeler:
        yield []
        return
    ilk, kalan = ogeler[0], ogeler[1:]
    for p in _bolusumler(kalan):
        yield [[ilk], *p]
        for i in range(len(p)):
            yield [*p[:i], [ilk, *p[i]], *p[i + 1:]]


def _kaba_kuvvet(x, a):
    """Bütün bölüşümler × blok başına tip; parsiyel yalnız Lumoda'nın parsiyel teslimatına, tek başına."""
    b = zaman.baglam(x)
    k0 = kollar.k0_lumoda(x)
    p = k0[k0.arac_tipi == PARSIYEL]
    ptl = dict(zip(p.teslimat_id, zaman.parsiyel_tl(p, x)))
    ek = {t: b.arac[t].sefer_tl * (KIRALIK_PRIM - 1) for t in b.tipler}
    en_iyi, sayi = float("inf"), 0
    for bol in _bolusumler(sorted(x.teslimat.teslimat_id)):
        secenek = []
        for blok in bol:
            s = {("rota", t): v for t, v in _rota_degerleri(blok, x, a).items()}
            if len(blok) == 1 and blok[0] in ptl:
                s[("parsiyel", None)] = ptl[blok[0]]
            secenek.append(list(s.items()))
        for secim in itertools.product(*secenek):
            n = Counter(k[1] for k, _ in secim if k[0] == "rota")
            tl = sum(v for _, v in secim) + sum(ek[t] * max(0, m - b.arac[t].oz) for t, m in n.items())
            en_iyi = min(en_iyi, tl)
            sayi += 1
    return en_iyi, sayi


@pytest.mark.parametrize("filo", ["tam", "dar"])
def test_tam_kaba_kuvvetle_ayni(filo):
    """Beş teslimat: tam modelin TL'si bütün bölüşümlerin en ucuzu; plan geçerli, ihlalsiz, TL'si
    `plan_tl`."""
    x = _bes() if filo == "tam" else _dar_filo(_bes())
    beklenen, sayi = _kaba_kuvvet(x, A0)
    assert sayi > 52  # 52 bölüşüm, tip ve parsiyel seçenekleriyle daha çok
    s = tam.tam_coz(x, A0)
    assert s.optimal
    assert s.tl == pytest.approx(beklenen, abs=1e-6)
    assert s.alt_sinir == pytest.approx(s.tl, abs=1e-4)
    denetim.plan_denetle(s.plan, x)
    assert zaman.plan_tl(s.plan, x)["toplam"] == pytest.approx(s.tl, abs=1e-9)
    assert zaman.plan_seferleri(s.plan, x).ihlal.sum() == 0


def test_tam_kiralik_primi_sayilir():
    """Dar filoda optimum öz filodan fazla rota kullanıyorsa prim plan TL'sindedir; kiralık sayısı
    öz filoyu aşan rota sayısıdır."""
    x = _dar_filo(_bes())
    s = tam.tam_coz(x, A0)
    t = zaman.plan_tl(s.plan, x)
    assert t["kiralik_rota"] >= 1
    sef = zaman.plan_seferleri(s.plan, x)
    assert t["kiralik_rota"] == sum(max(0, n - (1 if tip == "kamyonet" else 0))
                                    for tip, n in sef.arac_tipi.value_counts().items())


def _alti():
    """Tek şehirde altı teslimat, dar ve kaymış pencereler: zaman budaması iş görür."""
    pencere = [(360, 400), (360, 410), (370, 420), (360, 840), (600, 840), (390, 450)]
    return tek_sefer_girdisi(6, tohum=3, pencere=pencere)


def _budamasiz(x, a):
    """Bütün sıralar (her uzunluk) × uygun tipler; geçerli olanların (küme, tip) → en ucuz TL."""
    b = zaman.baglam(x)
    ids = sorted(x.teslimat.teslimat_id)
    deger = {}
    for n in range(1, len(ids) + 1):
        for sira_ in itertools.permutations(ids, n):
            paylar = [1.0] * n
            yuk = sum(pd.Series([b.teslimat[t].palet, b.teslimat[t].hacim_dm3, b.teslimat[t].agirlik_kg])
                      for t in sira_).to_numpy()
            for tip in zaman.uygun_tipler(yuk, sira_, x):
                k = zaman.en_gec_kalkis(sira_, paylar, tip, x, a)
                if k is None:
                    continue
                c = zaman.cizelge(sira_, paylar, tip, k, x)
                if c.surus_dk * (1 + a.surus_payi) > b.kural[4] + EPS:
                    continue
                anahtar = (tuple(sorted((t, 1.0) for t in sira_)), tip)
                deger[anahtar] = min(deger.get(anahtar, float("inf")), zaman.rota_tl(c, tip, x))
    return deger


@pytest.mark.parametrize("guvenlik", [0, 60])
def test_budama_kayipsiz(guvenlik):
    """Budamalı sayım, bütün sıraların sayımının geçerli (küme, tip) kümesini ve her birinin en ucuz
    TL'sini birebir verir; budama gerçekten bir şey keser."""
    x, a = _alti(), Ayar(guvenlik_dk=guvenlik)
    beklenen = _budamasiz(x, a)
    r = tam.rotalari_say(x, a)
    bulunan = {(u, t): v for u, t, v in zip(r.uyeler, r.arac_tipi, r.tl)}
    assert len(bulunan) == len(r)
    assert bulunan.keys() == beklenen.keys()
    for k, v in beklenen.items():
        assert bulunan[k] == pytest.approx(v, abs=1e-9)
    kumeler = {u for u, _ in beklenen}
    assert 6 <= len(kumeler) < 2 ** 6 - 1  # zaman ve kapasite bazı kümeleri keser
    # satırın sırası, tipi ve kalkışı TL'yi verir
    for u, s_, p, t, k, v in zip(r.uyeler, r.sira, r.paylar, r.arac_tipi, r.cikis_dk, r.tl):
        assert tuple(sorted(zip(s_, p))) == u
        c = zaman.cizelge(s_, p, t, k, x, guvenlik_dk=a.guvenlik_dk)
        assert c.ihlal == 0 and zaman.rota_tl(c, t, x) == pytest.approx(v, abs=1e-9)
        assert k == zaman.en_gec_kalkis(s_, p, t, x, a)


def test_surus_siniri_sutunlari_eler():
    """R16: sürüş payı büyüyünce sınırı aşan rotalar sütun olmaz; sıfır payın bir alt kümesi kalır."""
    x = _alti()
    r0 = tam.rotalari_say(x, A0)
    sinir = zaman.baglam(x).kural[4]
    tekil = max(zaman.cizelge(s_, p, t, k, x).surus_dk
                for s_, p, t, k in zip(r0.sira, r0.paylar, r0.arac_tipi, r0.cikis_dk) if len(s_) == 1)
    a = Ayar(surus_payi=sinir / tekil - 1)  # tek duraklı rotalar sınıra sığar, uzun turlar sığmaz
    r = tam.rotalari_say(x, a)
    assert 0 < len(r) < len(r0)
    assert set(zip(r.uyeler, r.arac_tipi)) < set(zip(r0.uyeler, r0.arac_tipi))
    for s_, p, t, k in zip(r.sira, r.paylar, r.arac_tipi, r.cikis_dk):
        assert zaman.cizelge(s_, p, t, k, x).surus_dk * (1 + a.surus_payi) <= sinir + EPS


def _sehirler():
    return sehir_girdisi([{"yer": IZMIT}, {"yer": ADAPAZARI, "pencere": (360, 600)},
                          {"yer": ISTANBUL, "palet": 3}, {"yer": IZMIT, "palet": 2}])


def _girdiler(oyuncak):
    """Oyuncağın pazartesileri (biri uzak Erzurum'lu), şehirler ve beş teslimat."""
    return [*(girdi.kol_girdisi(oyuncak, [d]) for d in PAZARTESILER), _sehirler(), _bes(),
            _dar_filo(_bes())]


def test_tam_k5ten_kotu_degil(oyuncak):
    """Aynı girdide tam modelin planlanan TL'si K5'inkini aşmaz (R25: sütunlar K5'in her seçeneğini
    kapsar)."""
    for x in _girdiler(oyuncak):
        s = tam.tam_coz(x, A0)
        k5 = zaman.plan_tl(yerel.k5_birlesik(x, A0), x)["toplam"]
        assert s.optimal
        assert s.tl <= k5 + EPS


def test_sure_siniri_alt_sinir():
    """Bir saniyelik sınırda da alt sınır planın TL'sini aşmaz; optimalse ona eşittir. Sıfır saniyede
    CBC aramadan durur: plan sıcak başlangıçtır (her parça tek başına), optimal değildir, alt sınır
    günlükten okunur ve optimumu aşmaz."""
    for x in (_bes(), _alti()):
        s = tam.tam_coz(x, A0, sure_sn=1)
        assert s.alt_sinir <= s.tl + 1e-6
        if s.optimal:
            assert s.alt_sinir == pytest.approx(s.tl, abs=1e-4)
        denetim.plan_denetle(s.plan, x)
        s0 = tam.tam_coz(x, A0, sure_sn=0)
        assert not s0.optimal
        assert s0.alt_sinir <= s.tl + 1e-6 <= s0.tl + 2e-6
        assert zaman.plan_tl(s0.plan, x)["toplam"] == pytest.approx(s0.tl, abs=1e-9)
        denetim.plan_denetle(s0.plan, x)


def test_cbc_ozeti():
    """Süre sınırında CBC'nin özet satırları (PuLP'un paketlediği CBC'nin biçimi)."""
    log = ("Result - Stopped on time limit\n\nObjective value:                237362.00000000\n"
           "Lower bound:                    234156.668\nGap:                            0.01\n")
    assert tam._cbc_ozeti(log) == ("Stopped on time limit", 237362.0, 234156.668)
    assert tam._cbc_ozeti("Result - Optimal solution found\n\nObjective value:   7.5\n") == (
        "Optimal solution found", 7.5, None)


def test_tek_gun_ister(oyuncak):
    with pytest.raises(ValueError, match="tek gün"):
        tam.tam_coz(girdi.kol_girdisi(oyuncak, PAZARTESILER), A0)


def test_ornekler_kurali(oyuncak):
    """Yalnız 2024–2025 pazartesileri, (gün, bölge) kümesi, kendi araçlı teslimat sayısı sınırlar
    içinde; seçim belirlenimci ve sayı sınırı tutar."""
    o = tam.ornekler(oyuncak, PAZARTESILER, en_az=1, en_cok=5, sayi=10)
    assert o and len(o) <= 10
    t = oyuncak.tablolar["teslimat"].set_index("teslimat_id")
    bolge = oyuncak.tablolar["dugum"].set_index("dugum_id").bolge
    k5 = yerel.k5_birlesik(girdi.kol_girdisi(oyuncak, PAZARTESILER[1:]), A0)
    kendi = set(k5.teslimat_id[k5.arac_tipi != PARSIYEL])
    for ids in o:
        assert ids <= kendi and 1 <= len(ids) <= 5
        gun = pd.to_datetime(t.loc[list(ids), "tarih"]).dt.normalize()
        assert gun.nunique() == 1 and gun.iloc[0].year in (2024, 2025)
        assert bolge.loc[t.loc[list(ids), "hedef"]].nunique() == 1
        # kümenin bütün kendi araçlı teslimatları
        ayni = t[(pd.to_datetime(t.tarih).dt.normalize() == gun.iloc[0])
                 & (t.hedef.map(bolge) == bolge.loc[t.loc[next(iter(ids)), "hedef"]])].index
        assert ids == kendi & set(ayni)
    assert tam.ornekler(oyuncak, PAZARTESILER, en_az=1, en_cok=5, sayi=10) == o
    bir = tam.ornekler(oyuncak, PAZARTESILER, en_az=1, en_cok=5, sayi=1)
    assert len(bir) == 1 and set(bir) <= set(o)
    assert tam.ornekler(oyuncak, PAZARTESILER, en_az=6, en_cok=12) == []


def test_uzaklik_tablosu(oyuncak):
    """Örnek başına K5 ve tam aynı alt girdide, planlanan TL ile; fark (K5 − tam) / tam."""
    o = tam.ornekler(oyuncak, PAZARTESILER, en_az=1, en_cok=5, sayi=10)
    u = tam.uzaklik(oyuncak, o, A0)
    assert list(u.columns[:7]) == ["ornek", "n", "k5_tl", "tam_tl", "alt_sinir", "optimal", "fark_yuzde"]
    assert len(u) == len(o)
    assert (u.tam_tl <= u.k5_tl + EPS).all()
    assert u.optimal.all()
    assert u.fark_yuzde.to_numpy() == pytest.approx(((u.k5_tl - u.tam_tl) / u.tam_tl * 100).to_numpy())
    assert u.n.tolist() == [len(x) for x in o]
    assert u.attrs["guvenlik_dk"] == 0


@pytest.mark.veri
def test_tam_veride_k5ten_kotu_degil(veri):
    """Yayımlanan veride bir manşet pazartesisinin Ege kümesi (kendi araçlı teslimatları): tam ≤ K5."""
    o = tam.ornekler(veri, [pd.Timestamp("2024-03-04")], sayi=1)
    assert len(o) == 1
    u = tam.uzaklik(veri, o, A0, sure_sn=60)
    assert (u.tam_tl <= u.k5_tl + EPS).all()
    assert (u.alt_sinir <= u.tam_tl + 1e-6).all()


def test_uzaklik_guvenlik_payi_0_ister(oyuncak):
    """R24: uzaklık yalnız güvenlik payı 0'da ölçülür; başka pay `ValueError` (tam ≤ K5 yalnız orada
    kurgu gereğidir)."""
    o = tam.ornekler(oyuncak, PAZARTESILER, en_az=1, en_cok=5, sayi=1)
    with pytest.raises(ValueError, match="güvenlik payı 0"):
        tam.uzaklik(oyuncak, o, Ayar(guvenlik_dk=60))


def test_alt_sinirsiz_durus_satir_yazar(oyuncak, monkeypatch):
    """CBC alt sınır yazmadan durursa (`_cbc_ozeti` alt sınırı `None`) koşu kesilmez: `tam_coz` planı
    `alt_sinir = NaN`, `optimal = False` ile döner; uzaklık satırı yazılır, farkı NaN ("en çok" bile
    bilinmez)."""
    monkeypatch.setattr(tam, "_cbc_ozeti", lambda log: ("Stopped on time limit", None, None))
    x = _bes()
    s = tam.tam_coz(x, A0, sure_sn=0)
    assert not s.optimal and s.alt_sinir != s.alt_sinir
    denetim.plan_denetle(s.plan, x)
    o = tam.ornekler(oyuncak, PAZARTESILER, en_az=1, en_cok=5, sayi=2)
    u = tam.uzaklik(oyuncak, o, A0, sure_sn=0)
    assert len(u) == len(o)
    assert (~u.optimal).all() and u.alt_sinir.isna().all() and u.fark_yuzde.isna().all()

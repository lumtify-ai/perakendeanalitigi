"""K4 Araç ve yükleme (`rota_opt.arac`): K3'ün birleştirmesi; uzak teslimatta parsiyel ↔ kendi aracı
kararı, rota başına araç tipi ve öz filo / kiralık."""

import dataclasses

import numpy as np
import pandas as pd
import pytest

from oyuncak import (ADAPAZARI, IZMIT, PAZARTESILER, TEK_GUN, karistir, sehir_girdisi, tek_sefer_girdisi,
                     yalniz_parsiyel)
from perakende_veri.lojistik.olc import rota_olc
from perakende_veri.lojistik.rota import rota_olc_cekirdek
from perakende_veri.lojistik.sabitler import KIRALIK_PRIM
from rota_opt import arac, birlestirme, denetim, girdi, kollar, olcu, sabitler, zaman
from rota_opt.ayar import Ayar

EPS = sabitler.EPS
PARSIYEL = sabitler.PARSIYEL
ERZURUM = ("Erzurum", "Doğu Anadolu", 39.905, 41.265)
ERZINCAN = ("Erzincan", "Doğu Anadolu", 39.750, 39.490)


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, PAZARTESILER)


def _rotalar(plan) -> list[tuple[str, list[str], list[float]]]:
    """(tip, duraklar, paylar), (tarih, rota_no) sırasıyla."""
    r = plan[plan.arac_tipi != PARSIYEL].sort_values(["tarih", "rota_no", "sira"])
    return [(d.arac_tipi.iloc[0], list(d.teslimat_id), list(d.pay))
            for _, d in r.groupby(["tarih", "rota_no"], sort=True)]


def _filo(x, **adet):
    """Öz filo tip başına `adet` (verilmeyen tip yayımlanan sayıda)."""
    f = x.filo
    say = {t: adet.get(t, int((f.arac_tipi == t).sum())) for t in x.arac_tipi.arac_tipi}
    return pd.DataFrame([(f"{t}{i}", t, "oz") for t, n in say.items() for i in range(n)],
                        columns=["arac_id", "arac_tipi", "sahiplik"])


def _uzak(palet=8, carpan=1.0):
    """Erzurum'da (Gebze'den `PARSIYEL_ESIK_KM`'nin ötesinde; Lumoda parsiyel taşır) varışı üç gün
    sonra olan tek teslimat; parsiyel tarifesi `carpan` katı."""
    x = sehir_girdisi([{"yer": ERZURUM, "palet": palet, "varis_gun": 3}])
    return dataclasses.replace(x, parsiyel_tarife=x.parsiyel_tarife.assign(
        palet_tl=x.parsiyel_tarife.palet_tl * carpan))


def _filo_oyuncagi(izmit_max="tir"):
    """İzmit (T000000) ve Adapazarı (T000001), pencereleri aynı 40 dakikada kapanır: birleşmezler,
    iki tek duraklı rota. Öz kamyonet 1. Kamyonetin sefer bedeli, İzmit rotasında öz kamyoneti öz
    tırdan 50 TL ucuz yapacak kadar yüksek; kiralık primiyle kamyonet tırdan pahalı olur. Kamyon bu
    oyuncakta seçilmez (sefer bedeli çok yüksek)."""
    x = sehir_girdisi([{"yer": IZMIT, "pencere": (360, 400), "max_arac_tipi": izmit_max},
                       {"yer": ADAPAZARI, "pencere": (360, 400)}])
    y = sehir_girdisi([{"yer": IZMIT, "pencere": (360, 400)}, {"yer": ADAPAZARI, "pencere": (360, 400)}])
    tl = {(t, tip): birlestirme.rota_kur((t,), (1.0,), y, Ayar(), tip=tip).tl
          for t in ("T000000", "T000001") for tip in ("kamyonet", "tir")}
    a = x.arac_tipi.set_index("arac_tipi")
    fark = tl[("T000000", "tir")] - tl[("T000000", "kamyonet")]
    a.loc["kamyonet", "sefer_tl"] += fark - 50
    a.loc["kamyon", "sefer_tl"] += 1e6
    return dataclasses.replace(x, arac_tipi=a.reset_index(), filo=_filo(x, kamyonet=1))


def _girdiler(g):
    return [g, _filo_oyuncagi(), _uzak(carpan=3.0), _uzak(), tek_sefer_girdisi(6, tohum=4),
            sehir_girdisi([{"yer": ERZURUM, "palet": 6, "varis_gun": 3},
                           {"yer": ERZINCAN, "palet": 6, "varis_gun": 3}, {"yer": IZMIT, "palet": 2}]),
            dataclasses.replace(g, filo=_filo(g, kamyonet=1, kamyon=1, tir=1))]


@pytest.mark.parametrize("guvenlik", [0, 120])
def test_k4_gecerli(g, guvenlik):
    """Her plan denetimden geçer (kapasite, `max_arac_tipi`, kapsama, kalkış)."""
    a = Ayar(guvenlik_dk=guvenlik)
    for x in _girdiler(g):
        plan = arac.k4_arac(x, a)
        assert list(plan.columns) == list(kollar.PLAN_SUTUNLARI)
        denetim.plan_denetle(plan, x)
        r = plan[plan.arac_tipi != PARSIYEL]
        for _, d in r.groupby(["tarih", "rota_no"]):
            assert list(d.sira) == list(range(1, len(d) + 1))
            assert d.cikis_dk.notna().sum() == 1 and pd.notna(d.cikis_dk.iloc[0])


def test_filo_sec():
    """Açgözlü iyileştirme, yapay TL'lerle (öz kamyonet 8, kamyon 12, tır 4; kiralık primi yalnız
    sefer bedelinde). Her rota en ucuz tipinden başlar; en çok düşüren tek değişiklik önce."""
    x = sehir_girdisi([{"yer": IZMIT}])
    b = zaman.baglam(x)
    ek = {t: b.arac[t].sefer_tl * (KIRALIK_PRIM - 1) for t in b.tipler}
    # 9 kamyonet rotası: dokuzuncusu kiralık. Tır seçeneği kamyonetten d TL pahalı.
    d = [ek["kamyonet"] + 10] * 9
    d[3], d[7] = ek["kamyonet"] - 20, ek["kamyonet"] - 40
    tl = [{"kamyonet": 1000.0, "tir": 1000.0 + x} for x in d]
    tip = arac.filo_sec(tl, x)
    assert tip.count("tir") == 1 and tip[7] == "tir"  # en çok düşüren: 40 TL
    # eşitlikte rota sırası
    tl = [{"kamyonet": 1000.0, "tir": 1000.0 + ek["kamyonet"] - 30} for _ in range(9)]
    assert arac.filo_sec(tl, x) == ["tir"] + ["kamyonet"] * 8
    # iyileşme yoksa değişmez; başlangıç en ucuz tip (eşitlikte küçük tip)
    tl = [{"kamyonet": 1000.0, "kamyon": 1000.0, "tir": 900.0}, {"kamyonet": 1000.0, "kamyon": 1000.0}]
    assert arac.filo_sec(tl, x) == ["tir", "kamyonet"]
    # boş öz aracı olmayan tipe alınmaz: 5 tır rotası, beşincisi kiralık kalır (kamyon daha pahalı)
    tl = [{"kamyon": 2000.0, "tir": 1000.0}] * 5
    assert arac.filo_sec(tl, x) == ["tir"] * 5
    tl = [{"kamyon": 1000.0 + ek["tir"] - 1, "tir": 1000.0}] * 5
    assert arac.filo_sec(tl, x) == ["kamyon"] + ["tir"] * 4


def test_filo_sec_dolu_tipe_alinmaz():
    """R19: değişikliğin farkı gün TL'sindeki gerçek farktır; dolu tipe giren rota o tipin kiralık
    primini öder. 8 öz kamyonet 8 kamyonet rotasıyla dolu; 5 tır rotasından biri kiralık. Kiralık
    tırı kiralık kamyonete almak (a) primler sayılmazsa ucuz görünür, gerçekte pahalıdır; (b) primler
    sayılınca da ucuzdur ama kamyonette boş öz araç yok: ikisinde de değişiklik olmaz."""
    x = sehir_girdisi([{"yer": IZMIT}])
    b = zaman.baglam(x)
    ek = {t: b.arac[t].sefer_tl * (KIRALIK_PRIM - 1) for t in b.tipler}
    assert ek["kamyonet"] < ek["tir"]
    # fark: kamyonet seçeneği − tır seçeneği (öz TL); tırdan çıkan kiralık tır primini kazandırır
    for fark, gercek_isaret in ((ek["tir"] - ek["kamyonet"] / 2, +1),  # (a) primsiz −, gerçek +
                                ((ek["tir"] - ek["kamyonet"]) / 2, -1)):  # (b) gerçek −
        assert fark - ek["tir"] < 0
        assert np.sign(fark + ek["kamyonet"] - ek["tir"]) == gercek_isaret
        tl = [{"kamyonet": 1000.0}] * 8 + [{"kamyonet": 1000.0 + fark, "tir": 1000.0}] * 5
        assert arac.filo_sec(tl, x) == ["kamyonet"] * 8 + ["tir"] * 5


def test_k4_bos_oz_arac_kiraliktan_ucuzsa():
    """Öz kamyonet tek: iki kamyonet rotasından biri kiralık olurdu. Kiralık kamyonet öz tırdan
    pahalı olan İzmit rotası boş öz tıra alınır; Adapazarı öz kamyonette kalır, kiralık yok."""
    x = _filo_oyuncagi()
    k3 = birlestirme.k3_birlestirme(x, Ayar())
    assert sorted(tip for tip, _, _ in _rotalar(k3)) == ["kamyonet", "kamyonet"]
    assert zaman.plan_tl(k3, x)["kiralik_rota"] == 1
    plan = arac.k4_arac(x, Ayar())
    denetim.plan_denetle(plan, x)
    assert sorted((ids, tip) for tip, ids, _ in _rotalar(plan)) == [
        (["T000000"], "tir"), (["T000001"], "kamyonet")]
    tl = zaman.plan_tl(plan, x)
    assert tl["kiralik_rota"] == 0
    assert tl["toplam"] < zaman.plan_tl(k3, x)["toplam"] - EPS
    # öz kamyonet iki olunca ikisi de kamyonette kalır
    x2 = dataclasses.replace(x, filo=_filo(x, kamyonet=2))
    assert [tip for tip, _, _ in _rotalar(arac.k4_arac(x2, Ayar()))] == ["kamyonet", "kamyonet"]


def test_k4_max_arac_tipi():
    """İzmit'in en büyük tipi kamyonsa rota tıra alınamaz: iki kamyonet, biri kiralık. Her planda
    rota tipi duraklarının en küçük `max_arac_tipi`'sini aşmaz."""
    x = _filo_oyuncagi(izmit_max="kamyon")
    plan = arac.k4_arac(x, Ayar())
    denetim.plan_denetle(plan, x)
    assert [tip for tip, _, _ in _rotalar(plan)] == ["kamyonet", "kamyonet"]
    assert zaman.plan_tl(plan, x)["kiralik_rota"] == 1
    for y in (x, _filo_oyuncagi()):
        b = zaman.baglam(y)
        for tip, ids, pay in _rotalar(arac.k4_arac(y, Ayar())):
            assert b.arac[tip].sira <= min(b.max_tip[b.teslimat[t].hedef_no] for t in ids)
            assert tip in zaman.uygun_tipler(sum(p * np.array([b.teslimat[t].palet, b.teslimat[t].hacim_dm3,
                                                                b.teslimat[t].agirlik_kg])
                                                 for t, p in zip(ids, pay)), ids, y)


def test_k4_uzak_sehir_karari():
    """Lumoda Erzurum'u parsiyel taşır. K4 tek başına kendi aracının TL'si parsiyelden ucuzsa
    (tarife yüksek) kendi aracıyla, değilse (tarife olduğu gibi ya da düşük) parsiyelle taşır."""
    for carpan in (0.5, 1.0, 2.0, 3.0, 5.0):
        x = _uzak(carpan=carpan)
        k0 = kollar.k0_lumoda(x)
        assert list(k0.arac_tipi) == [PARSIYEL]
        oz = birlestirme.rota_kur(("T000000",), (1.0,), x, Ayar())
        assert oz.ihlal == 0
        par = float(zaman.parsiyel_tl(k0, x).sum())
        plan = arac.k4_arac(x, Ayar())
        denetim.plan_denetle(plan, x)
        if oz.tl < par:
            assert (plan.arac_tipi != PARSIYEL).all() and zaman.plan_seferleri(plan, x).ihlal.sum() == 0
            assert zaman.plan_tl(plan, x)["toplam"] < par
        else:
            pd.testing.assert_frame_equal(plan, k0)
    assert birlestirme.rota_kur(("T000000",), (1.0,), _uzak(carpan=3.0), Ayar()).tl < float(
        zaman.parsiyel_tl(kollar.k0_lumoda(_uzak(carpan=3.0)), _uzak(carpan=3.0)).sum())


def _iki_uzak(carpan):
    x = sehir_girdisi([{"yer": ERZURUM, "palet": 6, "varis_gun": 3},
                       {"yer": ERZINCAN, "palet": 6, "varis_gun": 3}])
    return dataclasses.replace(x, parsiyel_tarife=x.parsiyel_tarife.assign(
        palet_tl=x.parsiyel_tarife.palet_tl * carpan))


def test_k4_uzak_teslimatlar_birlesir():
    """İki uzak şehrin ikisi de tek başına parsiyelde kalır (kendi aracı pahalı). Tek başına maliyet
    `min(parsiyel, kendi aracı)` olduğundan birleşik araç iki parsiyelden ucuzsa birleşirler
    (tarife 2,5 katı); yalnız iki tek başına kendi aracından ucuzsa birleşmezler (tarife olduğu
    gibi: ikisi de parsiyel kalır)."""
    birlesik = birlestirme.rota_kur(("T000000", "T000001"), (1.0, 1.0), _iki_uzak(1.0), Ayar()).tl
    for carpan, birlesir in ((2.5, True), (1.0, False)):
        x = _iki_uzak(carpan)
        k0 = kollar.k0_lumoda(x)
        par = dict(zip(k0.teslimat_id, zaman.parsiyel_tl(k0, x)))
        tek = {t: birlestirme.rota_kur((t,), (1.0,), x, Ayar()).tl for t in par}
        assert all(tek[t] > par[t] for t in par) and birlesik < sum(tek.values())
        assert (birlesik < sum(par.values())) == birlesir
        plan = arac.k4_arac(x, Ayar())
        if birlesir:
            (tip, ids, _), = _rotalar(plan)
            assert sorted(ids) == ["T000000", "T000001"]
            assert zaman.plan_tl(plan, x)["toplam"] < sum(par.values())
        else:
            pd.testing.assert_frame_equal(plan, k0)


def _gec_uzak(*yakin):
    """`yakin` mağazalar, sonra Erzurum'a 8 paletlik teslimat; varış ertesi gün olduğundan hiçbir
    kalkışla yetişilmez (kendi aracı pay 0'da ihlalli). Tarife 10 katı: kendi aracı parsiyelden ucuz."""
    x = sehir_girdisi([*yakin, {"yer": ERZURUM, "palet": 8}])
    return dataclasses.replace(x, parsiyel_tarife=x.parsiyel_tarife.assign(
        palet_tl=x.parsiyel_tarife.palet_tl * 10))


def test_k4_gec_uzak_parsiyel_kalir():
    """R18: kendi aracı planda geç kalan uzak teslimat, kendi aracı parsiyelden ucuz olsa da parsiyel
    kalır; tek başına maliyeti parsiyel TL'dir; birleşmede ihlali 0 sayılır, bu yüzden onu geç
    taşıyacak birleşme (İzmit + Erzurum: ihlal 1, TL çok ucuz) reddedilir."""
    x = _gec_uzak()
    k0 = kollar.k0_lumoda(x)
    oz = birlestirme.rota_kur(("T000000",), (1.0,), x, Ayar())
    par = float(zaman.parsiyel_tl(k0, x).sum())
    assert list(k0.arac_tipi) == [PARSIYEL] and oz.ihlal > 0 and oz.tl < par
    u = arac.uzak_adaylar(TEK_GUN, x, Ayar())
    assert u.kendi_araci == frozenset() and u.tekil_tl == {"T000000": par}
    assert [(r.duraklar, r.ihlal) for r in u.adaylar] == [(("T000000",), 0)]
    pd.testing.assert_frame_equal(arac.k4_arac(x, Ayar()), k0)

    x = _gec_uzak({"yer": IZMIT, "palet": 2})  # T000000 İzmit (Lumoda rotalı), T000001 Erzurum
    k0 = kollar.k0_lumoda(x)
    assert list(k0.teslimat_id[k0.arac_tipi == PARSIYEL]) == ["T000001"]
    tek = {t: birlestirme.rota_kur((t,), (1.0,), x, Ayar()) for t in ("T000000", "T000001")}
    m = birlestirme.rota_kur(("T000000", "T000001"), (1.0, 1.0), x, Ayar())
    par = float(zaman.parsiyel_tl(k0, x).sum())
    assert (tek["T000000"].ihlal, tek["T000001"].ihlal, m.ihlal) == (0, 1, 1)
    assert m.tl < par + tek["T000000"].tl
    plan = arac.k4_arac(x, Ayar())
    assert [ids for _, ids, _ in _rotalar(plan)] == [["T000000"]]
    assert list(plan.teslimat_id[plan.arac_tipi == PARSIYEL]) == ["T000001"]
    assert zaman.plan_seferleri(plan, x).ihlal.sum() == 0


def test_k4_parsiyel_lumoda_alt_kumesi(g, oyuncak):
    """Lumoda'nın rotalı gönderdiği hiçbir teslimat parsiyele itilmez (`itilen` 0)."""
    for x in _girdiler(g) + [yalniz_parsiyel(g)]:
        k0, k4 = kollar.k0_lumoda(x), arac.k4_arac(x, Ayar())
        assert set(k4.teslimat_id[k4.arac_tipi == PARSIYEL]) <= set(k0.teslimat_id[k0.arac_tipi == PARSIYEL])
        assert set(k4.teslimat_id[k4.arac_tipi != PARSIYEL]) >= set(k0.teslimat_id[k0.arac_tipi != PARSIYEL])
    k0 = kollar.k0_lumoda(g)
    lum = rota_olc(k0, oyuncak, 0)
    assert olcu.olc_gec(arac.k4_arac(g, Ayar()), oyuncak, 0, lum).ozet["itilen"] == 0


def test_k4_kiralik_niyeti_motorla_ayni(g):
    """Planın niyeti (rota başına öz ya da kiralık) motorun kiralık sayımıyla aynı: `rota_no` her
    tipte öz rotaları önce verir. Tip başına kiralık = rota sayısının öz filoyu aşan kısmı."""
    bakilan = 0
    for x in _girdiler(g):
        b = zaman.baglam(x)
        plan = arac.k4_arac(x, Ayar())
        niyet = {}
        for tarih in x.gunler:
            rotalar, _ = arac.gun_plani(tarih, x, Ayar())
            niyet.update({(pd.Timestamp(tarih), r.rota_no): r.kiralik for r in rotalar})
        s = zaman.plan_seferleri(plan, x)
        assert dict(zip(zip(s.tarih, s.rota_no), s.kiralik)) == niyet
        if len(s):
            m = rota_olc_cekirdek(plan, x.tablolar(), gizli=None).sefer
            assert list(m.kiralik) == list(s.kiralik)
            for (_, tip), d in s.groupby(["tarih", "arac_tipi"]):
                assert d.kiralik.sum() == max(0, len(d) - b.arac[tip].oz)
            bakilan += int(s.kiralik.sum())
    assert bakilan > 0


def test_k4_belirlenimci(g):
    a = Ayar(guvenlik_dk=30)
    for x in (g, _filo_oyuncagi(), _uzak(carpan=3.0), tek_sefer_girdisi(8, tohum=5)):
        p = arac.k4_arac(x, a)
        for tohum in (1, 2):
            pd.testing.assert_frame_equal(arac.k4_arac(karistir(x, tohum), a), p)


def test_baglayici_boyut(g):
    """Rota başına palet, hacim ve ağırlık doluluk oranlarının en büyüğünün adı, sayılmış."""
    plan = arac.k4_arac(g, Ayar())
    b = zaman.baglam(g)
    beklenen = {"palet": 0, "hacim": 0, "agirlik": 0}
    for tip, ids, pay in _rotalar(plan):
        y = sum(p * np.array([b.teslimat[t].palet, b.teslimat[t].hacim_dm3, b.teslimat[t].agirlik_kg])
                for t, p in zip(ids, pay))
        beklenen[("palet", "hacim", "agirlik")[int(np.argmax(y / b.arac[tip].kapasite))]] += 1
    s = arac.baglayici_boyut(plan, g)
    assert list(s.index) == ["palet", "hacim", "agirlik"]
    assert s.to_dict() == beklenen and s.sum() == len(_rotalar(plan))
    assert arac.baglayici_boyut(kollar.k0_lumoda(yalniz_parsiyel(g)), g).sum() == 0


def test_kayit():
    k4 = kollar.KOLLAR["K4"]
    assert isinstance(k4, kollar.Kol) and k4.kalibre_edilir
    assert [a.guvenlik_dk for a in k4.izgara()] == list(sabitler.IZGARA_GUVENLIK_DK)
    assert all(a == Ayar(guvenlik_dk=a.guvenlik_dk) for a in k4.izgara())


@pytest.mark.veri
def test_k4_veride_gecerli(veri):
    """Bir kalibrasyon pazartesisi: K4 geçerli, parsiyeli Lumoda'nınkinin alt kümesi, kiralık niyeti
    motorunkiyle aynı."""
    v = girdi.kol_girdisi(veri, [pd.Timestamp("2023-03-06")])
    k0, k4 = kollar.k0_lumoda(v), arac.k4_arac(v, Ayar())
    denetim.plan_denetle(k4, v)
    assert set(k4.teslimat_id[k4.arac_tipi == PARSIYEL]) <= set(k0.teslimat_id[k0.arac_tipi == PARSIYEL])
    rotalar, _ = arac.gun_plani(v.gunler[0], v, Ayar())
    s = zaman.plan_seferleri(k4, v)
    assert list(s.kiralik) == [r.kiralik for r in sorted(rotalar, key=lambda r: r.rota_no)]

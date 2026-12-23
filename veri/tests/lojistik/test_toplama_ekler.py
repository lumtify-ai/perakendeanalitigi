"""Toplama motorunun uc istege bagli eki: ayirma suresi, en erken baslama, oncelik.

Kucuk ornekler sahte bir gizli gercekle kurulur (hiz ve sikisiklik 1): tur suresi testin
verdigi dakikadir, takvim elle izlenir."""

import numpy as np
import pandas as pd
import pytest

from perakende_veri.lojistik import sabitler as s
from perakende_veri.lojistik.depo import yurume_m
from perakende_veri.lojistik.gizli import gizli_gercek
from perakende_veri.lojistik.toplama import lumoda_toplama_plani, toplama_olc_cekirdek

GUN = pd.Timestamp("2024-03-05")  # sali
IKI_VARDIYA = ((360, 840, 1), (840, 1320, 1))  # sabahci P0, aksamci P1


class SahteGizli:
    """Hiz ve sikisiklik 1; arama goz basina verilen saniye."""

    def __init__(self, arama: dict[int, float]):
        self.arama = arama

    def toplayici_hizi(self, gun, toplayici_no, vardiya_ici_dk):
        return np.ones(len(gun))

    def sikisiklik_carpani(self, aktif_toplayici):
        return np.ones(len(aktif_toplayici))

    def arama_sn(self, seviye, gun, lokasyon_no):
        return np.array([self.arama[int(i)] for i in lokasyon_no], float)


def _tur(emirler, sure=5.0, **ek):
    """`emirler`: (emir_id, dusme_dk, satir) listesi; `ek`: zincir, serbest_dk, oncelik."""
    return {"emirler": emirler, "sure": sure, **ek}


def _dunya(lokasyon, turlar, vardiya=((360, 1320, 1),)):
    """Plan, tablolar ve ek yokken her turu tam `sure` dakika suren sahte gizli. Her satir
    kendi urunu ve gozudur; `tur_no` liste sirasidir."""
    lok = lokasyon[lokasyon.bolge == "toplama"]
    ids, nolar = lok.lokasyon_id.to_numpy(), lok.lokasyon_no.to_numpy()
    plan, emir, bacak = [], {}, []
    for no, t in enumerate(turlar):
        ek = {k: v for k, v in t.items() if k not in ("emirler", "sure")}
        goz = []
        for eid, dusme, adim in t["emirler"]:
            emir[eid] = dusme
            for _ in range(adim):
                i = len(plan)
                goz.append(i)
                plan.append({"tarih": GUN, "tur_no": no, "sira": len(goz), "emir_id": eid,
                             "urun_id": f"U{i}", "adet": 1, "lokasyon_id": ids[i], **ek})
        durak = ["P-SEVK", *ids[goz], "P-SEVK"]
        bacak += [(no, a, b) for a, b in zip(durak[:-1], durak[1:])]
    plan, bacak = pd.DataFrame(plan), pd.DataFrame(bacak, columns=["tur_no", "a", "b"])
    # turun suresi `sure` olsun: kalan sureyi ilk satirin aramasi doldurur
    yol = np.bincount(bacak.tur_no, yurume_m(bacak.a.to_numpy(object), bacak.b.to_numpy(object), lokasyon))
    elle = yol / s.YURUME_HIZI + plan.groupby("tur_no").size().to_numpy() * s.ADET_ALMA_SN
    kalan = 60 * np.array([t["sure"] for t in turlar]) - elle
    sn = np.where(plan.sira == 1, kalan[plan.tur_no], 0)
    arama = dict(zip(nolar[:len(plan)].tolist(), sn.tolist()))
    e = pd.DataFrame({"emir_id": list(emir), "dusme_dk": list(emir.values())})
    magaza = e.emir_id.str.startswith("M-")
    e = e.assign(tip=np.where(magaza, "magaza", "online"), hedef="X", tarih=GUN,
                 kesim_dk=np.where(magaza, s.DEPO_HAZIR_DK,
                                   s.ONLINE_KESIM_DK + 1440 * (e.dusme_dk >= s.ONLINE_KESIM_DK)))
    kisi = sum(v[2] for v in vardiya)
    tablolar = {
        "toplama_emri": e,
        "toplama_satiri": plan[["emir_id", "urun_id", "adet", "lokasyon_id"]],
        "depo_lokasyon": lokasyon,
        "urun_fizik": pd.DataFrame({"urun_id": plan.urun_id, "hacim_dm3": 0.1}),
        "toplayici": pd.DataFrame({"toplayici_id": [f"P{i}" for i in range(kisi)],
                                   "toplayici_no": range(kisi)}),
        "vardiya": pd.DataFrame([(g, f"v{i}", *v) for g in range(7) for i, v in enumerate(vardiya)],
                                columns=["haftanin_gunu", "vardiya", "bas_dk", "bit_dk", "kisi"]),
    }
    return plan, tablolar, SahteGizli(arama)


def _ayarli(tablolar, sn):
    return {**tablolar, "toplama_ayar": pd.DataFrame({"ayirma_sn": [sn]})}


def _ayni(a, b):
    pd.testing.assert_frame_equal(a.tur, b.tur, check_exact=True)
    pd.testing.assert_frame_equal(a.emir, b.emir, check_exact=True)
    assert pd.Series(a.ozet).equals(pd.Series(b.ozet))


def _tur_tablosu(dunya, **kw):
    return toplama_olc_cekirdek(*dunya, **kw).tur.set_index("tur_no")


# --- Ekler yokken --------------------------------------------------------------
@pytest.mark.veri
@pytest.mark.yavas
def test_eksiz_yayimlananla_ayni():
    """TAM, yol 0, bir pazartesi haftasi: eksiz Lumoda plani yayimlanan
    `toplama_gerceklesen`'i sutun sutun, bit bit verir."""
    pq = s.CIKTI_DIZINI / "parquet"
    if not (pq / "toplama_gerceklesen.parquet").exists():
        pytest.skip(f"yayimlanan katman yok: {pq}")
    gunler = pd.date_range("2024-05-06", "2024-05-12")

    def oku(ad, bas):
        return pd.read_parquet(pq / f"{ad}.parquet", filters=[("tarih", ">=", bas),
                                                             ("tarih", "<=", gunler[-1])])

    t = {ad: pd.read_parquet(pq / f"{ad}.parquet")
         for ad in ("toplama_satiri", "depo_lokasyon", "urun_fizik", "toplayici", "vardiya")}
    # pazar aksaminin gec online emirleri pazartesinin isidir: bir gun onceden oku
    t["toplama_emri"] = oku("toplama_emri", gunler[0] - np.timedelta64(1, "D"))
    st = t["toplama_satiri"]
    t["toplama_satiri"] = st[st.emir_id.isin(t["toplama_emri"].emir_id)]
    plan = lumoda_toplama_plani(t["toplama_emri"], t["toplama_satiri"], t["depo_lokasyon"],
                                t["urun_fizik"], t["vardiya"])
    o = toplama_olc_cekirdek(plan, t, gizli_gercek(0), gunler=gunler)
    beklenen = oku("toplama_gerceklesen", gunler[0]).reset_index(drop=True)
    assert len(beklenen) > 10_000 and list(o.tur.columns) == list(beklenen.columns)
    for c in beklenen.columns:
        np.testing.assert_array_equal(o.tur[c].to_numpy(), beklenen[c].to_numpy(), err_msg=c)


# --- Ayirma suresi --------------------------------------------------------------
def test_ayirma_sifir_ile_yok_ayni(lokasyon):
    plan, tb, _ = _dunya(lokasyon, [_tur([("O-a", 300, 1), ("O-b", 310, 2)]),
                                    _tur([("M-c", 360, 3)])])
    g = gizli_gercek(0)
    _ayni(toplama_olc_cekirdek(plan, tb, g), toplama_olc_cekirdek(plan, _ayarli(tb, 0), g))


def test_ayirma_elle_hesap(lokasyon):
    """Iki emirli 3 satirlik tur 3 x 10 sn uzar; tek emirli cok satirli tur uzamaz."""
    plan, tb, g = _dunya(lokasyon, [_tur([("O-a", 300, 1), ("O-b", 310, 2)], sure=5),
                                    _tur([("O-c", 300, 4)], sure=7)])
    yok = _tur_tablosu((plan, tb, g))
    var = _tur_tablosu((plan, _ayarli(tb, 10), g))
    assert list(yok.bit_dk - yok.bas_dk) == pytest.approx([5, 7])
    assert list((var.bit_dk - var.bas_dk) * 60) == pytest.approx([5 * 60 + 30, 7 * 60])
    assert list(var.columns) == list(yok.columns)


def test_ayirma_hiza_ve_sikisikliga_bolunur(lokasyon):
    """Ayirma, adet alma gibi toplayici hizina ve sikisikliga bolunur."""
    plan, tb, g = _dunya(lokasyon, [_tur([("O-a", 300, 1), ("O-b", 310, 2)])])
    g.toplayici_hizi = lambda gun, no, dk: np.full(len(gun), 0.8)
    g.sikisiklik_carpani = lambda aktif: np.full(len(aktif), 0.5)
    yok, var = _tur_tablosu((plan, tb, g)), _tur_tablosu((plan, _ayarli(tb, 10), g))
    assert (var.bit_dk[0] - yok.bit_dk[0]) * 60 == pytest.approx(3 * 10 / 0.8 / 0.5)


def test_ayirma_kesimi_etkiler(lokasyon):
    """959,8'de biten iki siparislik tur ayirmayla 960'i asar: ikisi de kesimi kacirir."""
    plan, tb, g = _dunya(lokasyon, [_tur([("O-a", 950, 1), ("O-b", 954, 2)], sure=5.8)])
    assert toplama_olc_cekirdek(plan, tb, g).ozet["kesimi_kacan_online"] == 0
    o = toplama_olc_cekirdek(plan, _ayarli(tb, 10), g)
    assert o.ozet["kesimi_kacan_online"] == 2
    assert o.emir.bitis_dk.to_numpy() == pytest.approx([960.3, 960.3])


@pytest.mark.parametrize("ayar", [
    pd.DataFrame({"ayirma_sn": [10.0, 10.0]}),
    pd.DataFrame({"ayirma_sn": []}),
    pd.DataFrame({"ayirma": [10.0]}),
    pd.DataFrame({"ayirma_sn": [-1.0]}),
    pd.DataFrame({"ayirma_sn": [np.nan]}),
    pd.DataFrame({"ayirma_sn": [np.inf]}),
    pd.DataFrame({"ayirma_sn": ["on"]}),
    pd.DataFrame({"ayirma_sn": [None]}),
], ids=["iki_satir", "bos", "sutun_yok", "eksi", "nan", "inf", "metin", "none"])
def test_ayirma_hatali_tablo(lokasyon, ayar):
    plan, tb, g = _dunya(lokasyon, [_tur([("O-a", 300, 1)])])
    with pytest.raises(ValueError, match="toplama_ayar"):
        toplama_olc_cekirdek(plan, {**tb, "toplama_ayar": ayar}, g)


# --- En erken baslama -------------------------------------------------------------
def test_serbest_yalniz_geciktirir(lokasyon):
    """Emirlerin en gec dususu 400: kucuk `serbest_dk` etkisiz, buyugu baslangici ceker."""
    def bas(**ek):
        return _tur_tablosu(_dunya(lokasyon, [_tur([("O-a", 380, 1), ("O-b", 400, 1)], **ek)])).bas_dk[0]

    assert bas() == 400
    assert bas(serbest_dk=390) == 400 and bas(serbest_dk=-50.0) == 400
    assert bas(serbest_dk=430.5) == 430.5


def test_serbest_vardiya_disi_hata(lokasyon):
    """Gunun son vardiya bitisinde (1320) ya da sonra serbest kalan tur hatadir."""
    for deger in (1320, 1400.0):
        with pytest.raises(ValueError, match="vardiya disi"):
            toplama_olc_cekirdek(*_dunya(lokasyon, [_tur([("O-a", 400, 1)], serbest_dk=deger)]))
    assert _tur_tablosu(_dunya(lokasyon, [_tur([("O-a", 400, 1)], serbest_dk=1319.5)])).bas_dk[0] == 1319.5


# --- Oncelik ----------------------------------------------------------------------
@pytest.mark.parametrize("bosalma, ilk", [(605.0, "online"), (595.0, "magaza"), (600.0, "online")])
def test_oncelik_hazir_isten_secer(lokasyon, bosalma, ilk):
    """Magaza zinciri 06:00'da (oncelik 1080), online tur 10:00'da (oncelik 960) serbest.
    10:05'te (ya da tam 10:00'da) bosalan online'i alir; 09:55'te bosalan magazayi alir,
    online'i beklemez ve baslayan zincir bolunmez."""
    turlar = [
        _tur([("O-ilk", 300, 1)], sure=bosalma - 360, zincir="ilk", oncelik=0),
        _tur([("M-a", 360, 1)], sure=20, zincir="M-a", oncelik=1080),
        _tur([("M-a", 360, 1)], sure=20, zincir="M-a", oncelik=1080),
        _tur([("O-b", 600, 1)], sure=3, zincir="O-b", oncelik=960),
    ]
    t = _tur_tablosu(_dunya(lokasyon, turlar))
    assert t.bit_dk[0] == pytest.approx(bosalma)
    if ilk == "online":
        assert list(t.bas_dk[[3, 1, 2]]) == pytest.approx([bosalma, bosalma + 3, bosalma + 23])
    else:
        assert list(t.bas_dk[[1, 2, 3]]) == pytest.approx([bosalma, bosalma + 20, bosalma + 40])
    # sutun yoksa kuyruk sabit: magaza zinciri her durumda once
    sabit = [{k: v for k, v in x.items() if k != "oncelik"} for x in turlar]
    assert list(_tur_tablosu(_dunya(lokasyon, sabit)).bas_dk) == pytest.approx(
        [360, bosalma, bosalma + 20, bosalma + 40])


def test_oncelik_esitlikte_kucuk_tur_no(lokasyon):
    t = _tur_tablosu(_dunya(lokasyon, [_tur([(f"O-{i}", 300, 1)], oncelik=o)
                                      for i, o in enumerate([7, 5, 7, 5])]))
    assert list(t.sort_values("bas_dk").index) == [1, 3, 0, 2]


def test_oncelik_hazir_is_yoksa_en_erken(lokasyon):
    """Hazir is yoksa en erken serbest kalan beklenir (oncelige bakilmaz); esitlikte once
    oncelik, sonra tur_no. Secilen is baglayicidir."""
    t = _tur_tablosu(_dunya(lokasyon, [_tur([("O-a", 700, 1)], oncelik=1),
                                      _tur([("O-b", 650, 1)], oncelik=9),
                                      _tur([("O-c", 650, 1)], oncelik=5),
                                      _tur([("O-d", 650, 1)], oncelik=5)]))
    assert list(t.bas_dk) == pytest.approx([700, 660, 650, 655])


def test_oncelik_serbest_dk_ile(lokasyon):
    """Secim, `serbest_dk` ile gecikmis serbest ani kullanir."""
    t = _tur_tablosu(_dunya(lokasyon, [_tur([("O-a", 300, 1)], oncelik=1, serbest_dk=500.0),
                                      _tur([("O-b", 300, 1)], oncelik=2, serbest_dk=0.0)]))
    assert list(t.bas_dk) == [500, 360]


def test_oncelik_vardiya_ve_mesai_yedegi(lokasyon):
    """Sabahci (360-840) 900'de serbest kalacak isi bekleyemez. Aksamci 1320'yi asan
    birikmeyi yine oncelik sirasiyla alir; sabahciya birikme verilmez."""
    t = _tur_tablosu(_dunya(lokasyon, [_tur([("O-a", 900, 1)], sure=500, oncelik=5),
                                      _tur([("O-b", 1000, 1)], oncelik=9),
                                      _tur([("O-c", 1000, 1)], oncelik=8),
                                      _tur([("O-d", 850, 1)], oncelik=7)], IKI_VARDIYA))
    assert (t.toplayici_id == "P1").all()
    assert list(t.bas_dk) == pytest.approx([900, 1405, 1400, 850])
    assert list(t.mesai_disi) == [False, True, True, False]


def _kural_oynat(t, z, vardiya):
    """Cikan takvimi kuralin dogrusal taramali tanimiyla karsilastirir. `z`: zincir basina
    (ilk tur_no, serbest, oncelik, son tur_no)."""
    son = max(v[1] for v in vardiya)
    kadro = [v for v in vardiya for _ in range(v[2])]
    bosalma = []  # (an, toplayici_no, aldigi zincirin ilk turu ya da yok)
    for p, (bas, bit, _) in enumerate(kadro):
        an = float(bas)
        benim = t[(t.toplayici_id == f"P{p}") & t.index.isin(z.index)].sort_values("bas_dk")
        for ilk in benim.index:
            bosalma.append((an, p, bit, ilk))
            an = t.bit_dk[z.son[ilk]]
        bosalma.append((an, p, bit, None))
    kalan = z.copy()
    for an, _, bit, ilk in sorted(bosalma, key=lambda x: x[:2]):
        aday = kalan
        if an < bit:
            aday = kalan[kalan.serbest < bit]
        elif bit != son:
            aday = kalan.iloc[:0]
        hazir = aday[aday.serbest <= an]
        sirala = hazir.sort_values(["oncelik", "no"]) if len(hazir) else aday.sort_values(
            ["serbest", "oncelik", "no"])
        assert ilk == (sirala.index[0] if len(sirala) else None)
        if ilk is not None:
            kalan = kalan.drop(index=ilk)
    assert not len(kalan)


def test_zincir_ortasinda_beklenir(lokasyon):
    """Zincirin sonraki turunun `serbest_dk`'si buyukse toplayici zincirin ortasinda bekler:
    o arada baska is almaz (O-c'yi oteki toplayici alir) ve suren tur sayilmaz."""
    t = _tur_tablosu(_dunya(lokasyon, [
        _tur([("M-a", 360, 1)], sure=10, zincir="M-a", serbest_dk=0),
        _tur([("M-a", 360, 1)], sure=20, zincir="M-a", serbest_dk=500),
        _tur([("O-b", 300, 1)], sure=100, zincir="O-b", serbest_dk=0),
        _tur([("O-c", 300, 1)], sure=5, zincir="O-c", serbest_dk=0),
    ], ((360, 1320, 2),)))
    assert list(t.toplayici_id) == ["P0", "P0", "P1", "P1"]
    assert list(t.bas_dk) == pytest.approx([360, 500, 360, 460])
    assert list(t.bit_dk) == pytest.approx([370, 520, 460, 465])
    assert list(t.aktif_toplayici) == [2, 1, 2, 1]


@pytest.mark.parametrize("tohum", range(3))
def test_oncelik_her_zincir_bir_kez(lokasyon, tohum):
    """Iki gun, gun basina rastgele 200 zincir; `tur_no` gun icinde karistirilir, zincirlerin
    turlari ic ice numaralanir. Her zincir bir kez, tek toplayicida arka arkaya; her secim
    kuralin dogrusal taramayla yazilmis tanimina uyar."""
    r = np.random.default_rng(tohum)
    vardiya = ((360, 840, 3), (480, 960, 2), (840, 1320, 2))
    turlar, tur_gun = [], []
    for i in range(400):
        dusme, onc = int(r.integers(300, 1310)), float(r.integers(0, 12))
        yeni = [_tur([(f"O-{i}", dusme, 1)], sure=float(r.uniform(4, 30)), zincir=f"Z{i}",
                     oncelik=onc) for _ in range(int(r.integers(1, 4)))]
        turlar += yeni
        tur_gun += [i % 2] * len(yeni)
    plan, tb, g = _dunya(lokasyon, turlar, vardiya)
    tur_gun, yeni_no = np.array(tur_gun), np.empty(len(turlar), np.int64)
    for k in (0, 1):
        yeni_no[tur_gun == k] = r.permutation(int((tur_gun == k).sum()))
    plan = plan.assign(tarih=GUN + pd.to_timedelta(tur_gun[plan.tur_no], unit="D"),
                       tur_no=yeni_no[plan.tur_no])
    e = tb["toplama_emri"]
    tb["toplama_emri"] = e.assign(tarih=e.emir_id.map(plan.groupby("emir_id").tarih.first()))
    o = toplama_olc_cekirdek(plan, tb, g)
    assert len(o.tur) == len(turlar) and o.tur.bas_dk.notna().all() and o.ozet["zincir"] == 400
    assert o.ozet["yedek_tur"] > 0  # mesai yedegi de oynar
    d = plan.merge(tb["toplama_emri"][["emir_id", "dusme_dk"]], on="emir_id")
    ic_ice = 0
    for gun, p in d.groupby("tarih"):
        t = o.tur[o.tur.tarih == gun].set_index("tur_no")
        for _, nolar in p.groupby("zincir").tur_no:
            n = np.sort(nolar.to_numpy())
            ic_ice += n[-1] - n[0] >= len(n)
            assert t.toplayici_id[n].nunique() == 1
            np.testing.assert_allclose(t.bas_dk[n[1:]].to_numpy(), t.bit_dk[n[:-1]].to_numpy())
        z = p.groupby("zincir").agg(no=("tur_no", "min"), son=("tur_no", "max"),
                                    serbest=("dusme_dk", "max"), oncelik=("oncelik", "first"))
        _kural_oynat(t, z.set_index("no", drop=False).rename_axis(None), vardiya)
    assert ic_ice > 100


def test_oncelik_kuyruk_sirasiysa_sabit_kuyrukla_ayni(lokasyon):
    """Butun is vardiya basinda hazirken ve oncelik tur_no sirasiyken iki yol ayni takvimi verir."""
    turlar = [_tur([(f"O-{i}", 300, 1 + i % 2)], oncelik=i) for i in range(60)]
    plan, tb, _ = _dunya(lokasyon, turlar, ((360, 420, 2), (400, 480, 2)))
    g = gizli_gercek(0)
    _ayni(toplama_olc_cekirdek(plan, tb, g), toplama_olc_cekirdek(plan.drop(columns="oncelik"), tb, g))


# --- Dogrulama --------------------------------------------------------------------
@pytest.mark.parametrize("sutun", ["serbest_dk", "oncelik"])
def test_ek_sutun_tutarsiz_hata(lokasyon, sutun):
    plan, tb, g = _dunya(lokasyon, [_tur([("O-a", 300, 2)], zincir="A"),
                                    _tur([("O-b", 300, 1)], zincir="B"),
                                    _tur([("O-a", 300, 1)], zincir="A")])

    def olc(*deger, p=plan):
        return toplama_olc_cekirdek(p.assign(**{sutun: list(deger)}), tb, g)

    olc(400, 400, 500, 400)
    with pytest.raises(ValueError, match=f"bir turda birden cok {sutun}"):
        olc(400, 401, 500, 400)
    with pytest.raises(ValueError, match="bos"):
        olc(400, 400, np.nan, 400)
    with pytest.raises(ValueError, match=f"{sutun} sonlu"):
        olc(400, 400, -np.inf, 400)
    with pytest.raises(ValueError, match=f"{sutun} sonlu"):
        olc("a", "a", "b", "a")
    # ayni zincirin turlari (0 ve 2): oncelik tek olmali, serbest_dk tur basinadir
    if sutun == "oncelik":
        with pytest.raises(ValueError, match="bir zincirde birden cok oncelik"):
            olc(400, 400, 500, 401)
        olc(400, 400, 500, 401, p=plan.drop(columns="zincir"))  # zincirsiz: tur basina
    else:
        olc(400, 400, 500, 401)

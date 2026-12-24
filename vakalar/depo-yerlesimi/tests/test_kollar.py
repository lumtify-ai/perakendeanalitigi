"""Baştan dizen kollar ve karşılaştırma kolları: oyuncak depoda ve elle kurulan bağlamlarda."""

import dataclasses
from itertools import permutations

import numpy as np
import pandas as pd
import pytest
from gelecek import KESTIRIM, W, boz, gelecek_testi, oyuncak_baglam
from oyuncak import CIKAN, GIREN, GUNLER, KALAN, PENCERE, SINIR

from perakende_veri.lojistik.depo import depo_lokasyon_uret
from perakende_veri.lojistik.olc import LojistikVeri
from perakende_veri.lojistik.sabitler import PENCERE as KATMAN
from toplama_opt import olcu
from yerlesim_opt import bedel, dizilis, gecmis, kollar, tasima
from yerlesim_opt import sabitler as s
from yerlesim_opt.kollar import KOLLAR, YerlesimAyari
from yerlesim_opt.mesafe import gidis_donus_m

GUN = pd.Timedelta(1, "D")
SINIRDAN = ("2023-08-21", "2023-08-23")  # kalibrasyon gibi: pencere sezon sınırında başlar
PENCERELER = (PENCERE, SINIRDAN)
GELECEGI_GOREN = "bilen"
DONEM_SONU = GUNLER[-1]  # `dar`'da son dönem verinin sonunda biter: `bilen` dönem sonuna kadar okur
BAS, BIT = pd.Timestamp("2023-09-04"), pd.Timestamp("2023-10-01")
AYAR = YerlesimAyari(alfa=0.3, p=1, h=14)  # p ve h'yi yalnız sezon içinde taşıyan kollar okur


@pytest.fixture(scope="module")
def lok():
    x = depo_lokasyon_uret()
    return x[x.bolge == "toplama"].reset_index(drop=True)


@pytest.fixture(scope="module")
def dar(oyuncak):
    """Oyuncak depo, Lumoda ürünleri ilk yedi rafa sıkışık dizmiş: bir rafta birden çok ürün vardır. Son dönem verinin
    son gününde biter."""
    y, r = oyuncak.tablolar["yerlesim"], np.random.default_rng(13)
    y = y.assign(gecerli_bit=y.gecerli_bit.clip(upper=DONEM_SONU))
    ilk = oyuncak.tablolar["depo_lokasyon"].lokasyon_id.to_numpy(object)[:56]
    goz = np.concatenate([r.permutation(ilk)[:len(g)] for _, g in y.groupby("gecerli_bas")])
    return dataclasses.replace(oyuncak, tablolar={**oyuncak.tablolar, "yerlesim": y.assign(lokasyon_id=goz)})


def _gunun(d, gun) -> pd.Series:
    g = d[(d.gecerli_bas <= gun) & (d.gecerli_bit >= gun)]
    return g.set_index("urun_id").lokasyon_id.sort_index()


def _elle(hiz, lok, gelecek=None) -> kollar.Baglam:
    """Tek dönemlik bağlam: devamlı ürünler, karardan önce günde `hiz`, sonra günde `gelecek` satır. Lumoda ürünleri
    `lok`'un sırasıyla dizmiştir."""
    urunler = pd.Index([f"u{i:03d}" for i in range(len(hiz))], dtype=object)
    gunler = pd.date_range(BAS - 28 * GUN, BIT)
    m = np.repeat(np.asarray(hiz)[:, None], len(gunler), axis=1)
    if gelecek is not None:
        m[:, 28:] = np.asarray(gelecek)[:, None]
    urun = pd.DataFrame({"urun_id": urunler, "alt_kategori": "Bluz", "cinsiyet": "Kadın", "beden": "M",
                         "lansman": pd.Timestamp("2022-07-04"), "cikis": pd.NaT, "devamli": True})
    urun = urun.astype({"lansman": "datetime64[ns]", "cikis": "datetime64[ns]"})
    yer = pd.Series(lok.lokasyon_id.to_numpy(object)[:len(hiz)], index=urunler)
    lumoda = pd.DataFrame({"urun_id": urunler, "gecerli_bas": BAS - 28 * GUN, "gecerli_bit": BIT, "lokasyon_id": yer.to_numpy()})
    return kollar.Baglam(pencere=(BAS, BIT), araliklar=((BAS, BIT),), listeler=(urunler,),
                         gunluk=gecmis.Gunluk(urunler, gunler, m, m * 1.0), urun=urun, lokasyon=lok, lumoda=lumoda,
                         onceki=yer, kestirim=KESTIRIM, w=W, yontem="T", son_okunan=BIT)


def _ilk_gece(b, ad, ayar=AYAR) -> pd.Series:
    return _gunun(KOLLAR[ad].kur(b, ayar), BAS)


def _goz(b, ad, ayar=AYAR) -> pd.DataFrame:
    """Kolun ilk gece kurduğu dizilişte ürün başına gözün satırı, ürün sırasında."""
    y = _ilk_gece(b, ad, ayar)
    return b.lokasyon.set_index("lokasyon_id").loc[y].set_index(y.index)


# --- Gözün bedeli ----------------------------------------------------------------------
def test_goz_bedeli_elle(lok):
    """T09-01'in ilk gözleri: x 25,5, y 0,7; gidip dönme 2 × (1,5 + 7,7) = 18,4 m."""
    x = lok[(lok.koridor == 9) & (lok.raf == 1) & (lok.goz == 1)]
    assert bedel.goz_bedeli(x, KESTIRIM, 0.5) == pytest.approx([0.5 * 18.4 * 1.1 + c for c in KESTIRIM.seviye_sn])
    assert bedel.goz_bedeli(x, KESTIRIM, 1.0, arama=False) == pytest.approx([18.4 * 1.1] * 4)
    assert bedel.goz_bedeli(x, KESTIRIM, 0.0) == pytest.approx(KESTIRIM.seviye_sn)


def test_karisik_sira(lok):
    """Bir permütasyondur; seviye sütununa ve satır sırasına bakmaz. Bir rafın sekiz gözünden ilk geleni belli bir
    seviyeyi kayırmaz (göz numarasıyla bozulan eşitlik hep yer seviyesini verirdi)."""
    sira = bedel.karisik_sira(lok)
    assert sorted(sira) == list(range(len(lok)))
    r = np.random.default_rng(2)
    assert (bedel.karisik_sira(lok.assign(seviye=r.permutation(lok.seviye))) == sira).all()
    p = r.permutation(len(lok))
    assert (bedel.karisik_sira(lok.iloc[p]) == sira[p]).all()
    ilk = lok.assign(sira=sira).sort_values("sira").drop_duplicates(["koridor", "raf"])
    assert len(ilk) == 416 and ilk.seviye.mean() == pytest.approx(2.5, abs=0.2)


def test_ucuzdan_kayan_nokta(lok):
    """Yalnız yuvarlama hatası kadar ayrılan bedeller eşittir, sırayı karışık sıra verir."""
    b = np.full(len(lok), 7.0)
    gurultu = b + np.random.default_rng(1).uniform(-1e-11, 1e-11, len(lok))
    assert (bedel.ucuzdan(lok, b) == bedel.ucuzdan(lok, gurultu)).all()
    assert (bedel.ucuzdan(lok, b) == lok.lokasyon_id.to_numpy()[np.argsort(bedel.karisik_sira(lok))]).all()


# --- Bağlam ------------------------------------------------------------------------------
def test_baglam(dar):
    b = oyuncak_baglam(dar, PENCERE, "D")
    # ufuk pencerenin değil dönemin sonuna kadardır
    assert b.araliklar == ((pd.Timestamp(PENCERE[0]), SINIR - GUN), (SINIR, DONEM_SONU)) and DONEM_SONU > b.pencere[1]
    assert [list(x) for x in b.listeler] == [sorted(KALAN + CIKAN), sorted(KALAN + GIREN)]
    assert (b.lokasyon.bolge == "toplama").all() and len(b.lokasyon) == 3328 and (b.w, b.yontem) == (W, "D")
    b = oyuncak_baglam(dar, SINIRDAN)
    assert b.araliklar == ((SINIR, DONEM_SONU),)
    assert list(b.onceki.index) == sorted(KALAN + CIKAN) and list(b.listeler[0]) == sorted(KALAN + GIREN)


def test_baglam_yanlis_girdi(dar):
    with pytest.raises(ValueError, match="önceki gün"):
        oyuncak_baglam(dar, ("2023-02-13", "2023-08-23"))
    with pytest.raises(ValueError, match="toplama yöntemi"):
        oyuncak_baglam(dar, PENCERE, "K0")


def _tarihli(veri, bas, bit):
    """`pencere_oku` gibi: yalnız tarihi `[bas, bit]` olan emirler."""
    e, st = veri.tablolar["toplama_emri"], veri.tablolar["toplama_satiri"]
    e = e[e.tarih.between(bas, bit)].reset_index(drop=True)
    return dataclasses.replace(veri, tablolar={**veri.tablolar, "toplama_emri": e,
                                               "toplama_satiri": st[st.emir_id.isin(e.emir_id)].reset_index(drop=True)})


def test_baglam_eksik_okunan_gecmis(dar):
    """Yalnız pencereden okunan tablolar her ürüne sessizce 0 satır verirdi. Kesik okumanın son günü de eksiktir: onda
    yalnız önceki gecenin siparişleri vardır."""
    with pytest.raises(ValueError, match="2023-01-02.*başlamıyor"):
        kollar.baglam(dar, PENCERE, KESTIRIM, W, "T")
    with pytest.raises(ValueError, match="2023-08-17.*başlamıyor"):
        oyuncak_baglam(_tarihli(dar, GUNLER[1], GUNLER[-1]), PENCERE)
    son = pd.Timestamp(PENCERE[1])
    with pytest.raises(ValueError, match="2023-08-22.*eksik"):
        oyuncak_baglam(_tarihli(dar, GUNLER[0], son - 2 * GUN), PENCERE)
    assert len(oyuncak_baglam(_tarihli(dar, GUNLER[0], son - GUN), PENCERE).araliklar) == 2


def test_baglam_beklenen_gelecegi_kesip_verir(dar):
    """Kolların talep yolu bozulan geleceği görmez, `gercek` görür."""
    a, c = (oyuncak_baglam(v, PENCERE) for v in (dar, boz(dar, SINIR)))
    x = [b.beklenen(SINIR, SINIR + 9 * GUN, b.listeler[1]) for b in (a, c)]
    pd.testing.assert_series_equal(*x)
    assert x[0].sum() > 0 and x[0][GIREN].sum() > 0
    assert (a.gercek(SINIR, DONEM_SONU, a.listeler[1]) != c.gercek(SINIR, DONEM_SONU, a.listeler[1])).any()


def test_gercek_verinin_sonunu_asmaz(lok):
    """Okunan son günden sonrası istenirse hata: kırpılsaydı `bilen` dönemin sonunu sessizce bilmezdi."""
    b = _elle([1, 1], lok, gelecek=[3, 5])
    assert b.gercek(BAS, BAS + GUN, b.listeler[0]).tolist() == [6, 10]
    assert b.gercek(BIT, BIT, b.listeler[0]).tolist() == [3, 5]
    for bas in (BAS, BIT, BIT + GUN):
        with pytest.raises(ValueError, match="gerçek satırlar okunmamış.*2023-10-02"):
            b.gercek(bas, BIT + GUN, b.listeler[0])
    with pytest.raises(ValueError, match="ters ufuk"):
        b.gercek(BIT, BIT - GUN, b.listeler[0])


def test_bilen_donem_sonuna_kadar_okur(oyuncak):
    """Dönemi verinin sonunu aşan bağlamda `bilen` kurulmaz, öbür kollar kurulur."""
    b = oyuncak_baglam(oyuncak, PENCERE)
    with pytest.raises(ValueError, match="gerçek satırlar okunmamış.*2024-02-11"):
        KOLLAR["bilen"].kur(b, AYAR)
    KOLLAR["Y2"].kur(b, AYAR)


def test_lumoda_sirasi_eksik_urun(dar):
    """Ürün tablosunda olmayan ürün sessizce gözsüz kalmaz."""
    u = gecmis.urunler(dar)
    assert sorted(kollar.lumoda_sirasi(u, pd.Index(GIREN))) == GIREN
    with pytest.raises(ValueError, match=f"ürün tablosunda olmayan.*{GIREN[3]}"):
        kollar.lumoda_sirasi(u[u.urun_id != GIREN[3]], pd.Index(GIREN))


def test_ayar_kimligi():
    assert YerlesimAyari(1).kimlik == YerlesimAyari(1.0).kimlik == YerlesimAyari(np.float64(1)).kimlik
    farkli = [YerlesimAyari(), YerlesimAyari(0.1), YerlesimAyari(0.1, 1), YerlesimAyari(0.1, 0, 1), YerlesimAyari(0.1, 11), YerlesimAyari(0.1, 1, 1)]
    assert len({a.kimlik for a in farkli}) == len(farkli)
    for yanlis in ({"alfa": -0.1}, {"p": -1}, {"h": -1}, {"alfa": float("nan")}):
        with pytest.raises(ValueError):
            YerlesimAyari(**yanlis)


# --- Bütün kollar --------------------------------------------------------------------------
def test_kol_kaydi():
    assert all(ad == k.ad for ad, k in KOLLAR.items()) and set(KOLLAR) <= set(s.KOL_SIRASI + s.KARSILASTIRMA)
    assert {"Y0", "Y1", "Y2", "Y3", "Y4", *s.KARSILASTIRMA} <= set(KOLLAR)


@pytest.mark.parametrize("pencere", PENCERELER, ids=("donem_ortasi", "sinirda"))
@pytest.mark.parametrize("ad", KOLLAR)
def test_her_urunun_tek_gozu(dar, ad, pencere):
    """Pencerenin ve önceki günün her gününde yerleşimdeki ürünler o günün listesinin tamamıdır, her biri tek gözde."""
    d = KOLLAR[ad].kur(oyuncak_baglam(dar, pencere), AYAR)
    dizilis.denetle(d, dar.tablolar["depo_lokasyon"])
    assert list(d.columns) == dizilis.SUTUNLAR
    for gun in pd.date_range(pd.Timestamp(pencere[0]) - GUN, pencere[1]):
        assert list(_gunun(d, gun).index) == sorted(KALAN + (CIKAN if gun < SINIR else GIREN)), gun


@pytest.mark.parametrize("pencere", PENCERELER, ids=("donem_ortasi", "sinirda"))
@pytest.mark.parametrize("ad", KOLLAR)
def test_onceki_gun_lumodanin_tamami(dar, ad, pencere):
    """Pencereden önceki gün, çıkan ürünler dahil, Lumoda'nın o günkü yerleşimidir: eksik ürünün ilk gece taşıması
    bedava kalırdı."""
    onceki = pd.Timestamp(pencere[0]) - GUN
    d = KOLLAR[ad].kur(oyuncak_baglam(dar, pencere), AYAR)
    pd.testing.assert_series_equal(_gunun(d, onceki), _gunun(dar.tablolar["yerlesim"], onceki), check_dtype=False)


@pytest.mark.parametrize("ad", KOLLAR)
def test_karar_geceleri(dar, ad):
    """Yerleşim yalnız pencerenin ilk gününde ve sezon sınırında değişebilir."""
    d = KOLLAR[ad].kur(oyuncak_baglam(dar, PENCERE), AYAR)
    baslar = d.gecerli_bas[d.gecerli_bas >= PENCERE[0]].unique()
    assert set(baslar) == ({SINIR} if ad == "Y0" else {pd.Timestamp(PENCERE[0]), SINIR})
    assert d.gecerli_bit.max() == DONEM_SONU


@pytest.mark.parametrize("ad", KOLLAR)
def test_belirlenimci(dar, ad):
    """Girdi tablolarının satır sırası sonucu değiştirmez."""
    tb = dar.tablolar
    karisik = {t: tb[t].sample(frac=1, random_state=4).reset_index(drop=True)
               for t in ("toplama_emri", "toplama_satiri", "depo_lokasyon", "yerlesim", "urun_fizik", "urun")}
    veriler = dar, dar, dataclasses.replace(dar, tablolar={**tb, **karisik})
    assert len({dizilis.ozet(KOLLAR[ad].kur(oyuncak_baglam(v, PENCERE), AYAR)) for v in veriler}) == 1


@pytest.mark.parametrize("ad", [ad for ad in KOLLAR if ad != GELECEGI_GOREN])
def test_gelecegi_gormez(dar, ad):
    gelecek_testi(KOLLAR[ad], dar, PENCERE, AYAR, (PENCERE[0], "2023-08-20", SINIR, "2023-08-23"))


@pytest.mark.parametrize("gun", (PENCERE[0], SINIR))
def test_gelecek_testi_yakalar(dar, gun):
    """Negatif kontrol: geleceği bilerek okuyan kol koşulu bozar."""
    with pytest.raises(AssertionError):
        gelecek_testi(KOLLAR[GELECEGI_GOREN], dar, PENCERE, AYAR, (gun,))


@pytest.mark.parametrize("ad", ("Y1", "Y2", "yalniz_seviye"))
def test_gecmisi_okur(dar, ad):
    """Karardan önceki satırlar değişince yerleşim değişir (sabit bir yerleşim geleceği görmeme testini de geçerdi)."""
    a, c = (KOLLAR[ad].kur(oyuncak_baglam(v, PENCERE), AYAR) for v in (dar, boz(dar, "2023-08-19")))
    assert _gunun(a, SINIR - GUN).equals(_gunun(c, SINIR - GUN))
    assert not _gunun(a, SINIR).equals(_gunun(c, SINIR))


# --- Y0 ---------------------------------------------------------------------------------------
def test_y0_lumoda(dar):
    d = KOLLAR["Y0"].kur(oyuncak_baglam(dar, PENCERE), AYAR)
    assert dizilis.ozet(d) == dizilis.ozet(dizilis.lumoda(dar, PENCERE))


# --- Y1 ---------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def cok(lok):
    """300 ürün, günde 1 … 60 satır; eşit hızlılar var."""
    return _elle(np.random.default_rng(6).integers(1, 61, 300), lok)


def _hiz_sirasi(b) -> list:
    hiz = b.gunluk.satir[:, 0]
    return [b.gunluk.urun[i] for i in np.lexsort((np.arange(len(hiz)), -hiz))]


def test_y1_en_hizli_en_yakin(cok, lok):
    """Hız azaldıkça mesafe azalmaz; boş kalan hiçbir göz dolulardan yakın değildir. `alfa` Y1'i değiştirmez."""
    x = _goz(cok, "Y1")
    m = gidis_donus_m(x.loc[_hiz_sirasi(cok)])
    assert (np.diff(m) > -1e-9).all() and m[0] == pytest.approx(gidis_donus_m(lok).min())
    dolu = lok.lokasyon_id.isin(_ilk_gece(cok, "Y1")).to_numpy()
    assert dolu.sum() == 300 and m[-1] <= gidis_donus_m(lok)[~dolu].min() + 1e-9
    assert x.equals(_goz(cok, "Y1", YerlesimAyari(alfa=0.0)))


def test_y1_seviyeden_bagimsiz(cok, lok):
    """Seviye sütunu ya da seviyelerin süresi değişince Y1 aynı; çok satanlar alçak rafları kayırmaz."""
    x = _goz(cok, "Y1")
    karisik = lok.assign(seviye=np.random.default_rng(9).permutation(lok.seviye))
    y = _goz(dataclasses.replace(cok, lokasyon=karisik), "Y1")
    assert (x[["koridor", "raf"]] == y[["koridor", "raf"]]).all(axis=None)
    ters = KESTIRIM._replace(seviye_sn=KESTIRIM.seviye_sn[::-1])
    assert x.equals(_goz(dataclasses.replace(cok, kestirim=ters), "Y1"))
    assert np.average(x.seviye, weights=cok.gunluk.satir[:, 0]) == pytest.approx(2.5, abs=0.25)


# --- Y2 ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("alfa", (0.0, 0.05, 0.3, 1.0))
def test_y2_kaba_kuvvet(lok, alfa):
    """6 ürün, 7 göz: Σ satır × bedel bütün atamaların en azıdır."""
    r = np.random.default_rng(12)
    hepsi = np.array(list(permutations(range(7), 6)))
    for _ in range(4):
        gozler = lok.iloc[np.sort(r.choice(len(lok), 7, replace=False))].reset_index(drop=True)
        b = _elle(r.integers(1, 9, 6), gozler)
        c, satir = bedel.goz_bedeli(gozler, KESTIRIM, alfa), b.gunluk.satir[:, 0] * 28
        y = pd.Index(gozler.lokasyon_id).get_indexer(_ilk_gece(b, "Y2", YerlesimAyari(alfa)))
        assert satir @ c[y] == pytest.approx((c[hepsi] * satir).sum(axis=1).min())


def test_y2_alfa_sifir_yalniz_seviye_siralar(cok, lok):
    """`alfa` 0 iken yalnız seviye sayılır: hız azaldıkça seviye yükselir, gözün yeri sonucu değiştirmez."""
    sifir, kucuk = YerlesimAyari(alfa=0.0), lok[lok.koridor <= 2].reset_index(drop=True)  # seviye başına 104 göz
    x = _goz(dataclasses.replace(cok, lokasyon=kucuk), "Y2", sifir).seviye
    assert (np.diff(x.loc[_hiz_sirasi(cok)]) >= 0).all() and x.value_counts().to_dict() == {1: 104, 2: 104, 3: 92}
    r = np.random.default_rng(3).permutation(len(kucuk))
    baska = kucuk.assign(x=kucuk.x.to_numpy()[r], y=kucuk.y.to_numpy()[r])
    pd.testing.assert_series_equal(x, _goz(dataclasses.replace(cok, lokasyon=baska), "Y2", sifir).seviye)


def test_esitlikte_urun_kodu(lok):
    """Beklenen satırı eşit ürünlerden kodu küçük olan ucuz gözü alır."""
    b = _elle([4, 4, 9, 4], lok)
    ucuz = bedel.ucuzdan(lok, bedel.goz_bedeli(lok, KESTIRIM, 0.3))
    assert _ilk_gece(b, "Y2").to_dict() == dict(zip(["u002", "u000", "u001", "u003"], ucuz))


def test_goz_yetmezse_hata(lok):
    with pytest.raises(ValueError, match="göz yetmiyor"):
        KOLLAR["Y2"].kur(dataclasses.replace(_elle([1, 2, 3], lok), lokasyon=lok[:2]), AYAR)


# --- Karşılaştırma kolları ----------------------------------------------------------------------
def test_yalniz_seviye_koridor_raf_ayni(dar):
    """Her ürün, her gün, Lumoda'nın o dönemdeki koridor ve rafındadır."""
    d = KOLLAR["yalniz_seviye"].kur(oyuncak_baglam(dar, PENCERE), AYAR)
    raf = lambda y: y.str.rsplit("-", n=2).str[0]  # noqa: E731
    for gun in pd.date_range(PENCERE[0], PENCERE[1]):
        pd.testing.assert_series_equal(raf(_gunun(d, gun)), raf(_gunun(dar.tablolar["yerlesim"], gun)), check_dtype=False)


def test_yalniz_seviye_hizli_alcakta(lok):
    """Rafın sekiz gözü en hızlı seviyeden dolar; rafta sekizden az ürün varsa yavaş gözler boş kalır."""
    b = _elle([1, 2, 3, 4, 5, 6, 7, 8, 1, 9, 5], lok)  # ilk raf dolu, ikincide üç ürün
    x = _goz(b, "yalniz_seviye")
    assert x.raf.tolist() == [1] * 8 + [2] * 3
    assert x.seviye.tolist() == [4, 4, 3, 3, 2, 2, 1, 1, 2, 1, 1]
    # sıralayan seviyenin numarası değil kestirilen süresidir
    ters = dataclasses.replace(b, kestirim=KESTIRIM._replace(seviye_sn=KESTIRIM.seviye_sn[::-1]))
    assert _goz(ters, "yalniz_seviye").seviye.tolist() == [1, 1, 2, 2, 3, 3, 4, 4, 3, 4, 4]


def test_tasimasiz_kalan_yerinde(dar):
    """Kalan ürün yerinden oynamaz; yeni ürünler alt kategori ve kod sırasıyla numarası küçük boş gözlere girer."""
    lok, y = dar.tablolar["depo_lokasyon"], dar.tablolar["yerlesim"]
    b = oyuncak_baglam(dar, PENCERE)
    d = KOLLAR["tasimasiz"].kur(b, AYAR)
    once, sonra = _gunun(y, SINIR - GUN), _gunun(d, SINIR)
    pd.testing.assert_series_equal(_gunun(d, pd.Timestamp(PENCERE[0])), once, check_dtype=False)
    pd.testing.assert_series_equal(sonra[KALAN], once[KALAN], check_dtype=False)
    bos = [g for g in lok.lokasyon_id[lok.bolge == "toplama"] if g not in set(once[KALAN])]
    u = dar.tablolar["urun"].set_index("urun_id").loc[GIREN].reset_index().sort_values(["alt_kategori", "urun_id"])
    assert sonra[u.urun_id].tolist() == bos[:len(GIREN)] and u.urun_id.tolist() != GIREN
    lansman = b.urun.set_index("urun_id").lansman
    assert tasima.geceler(d, PENCERE, b.gunluk.satir_ilk_gun, lansman, lok).urun.sum() == 0
    # pencere sınırda başlayınca da kalan ürün yerinde
    d = KOLLAR["tasimasiz"].kur(oyuncak_baglam(dar, SINIRDAN), AYAR)
    pd.testing.assert_series_equal(_gunun(d, SINIR), sonra)


def test_bilen_gercegi_kullanir(lok):
    """Hızlar karar günü tersine döner: Y2 geçmişe, `bilen` geleceğe göre dizer."""
    b = _elle([9, 5, 1], lok, gelecek=[1, 5, 9])
    y2, bilen = (_ilk_gece(b, ad).tolist() for ad in ("Y2", "bilen"))
    assert bilen == y2[::-1] and len(set(y2)) == 3
    duz = _elle([9, 5, 1], lok)
    assert _ilk_gece(duz, "bilen").equals(_ilk_gece(duz, "Y2"))


# --- Yayımlanan katman -----------------------------------------------------------------------------
@pytest.mark.veri
def test_lumoda_sirasi_yayimlananla_ayni(yayimlanan_yerlesim, lok):
    """`tasimasiz`'in yeni ürün sırası Lumoda'nınkidir: her dönemin listesi bu sırayla, numara sırasındaki gözlerdedir."""
    u = gecmis.urunler(LojistikVeri({"urun": gecmis.urun_oku()}))
    for _, g in yayimlanan_yerlesim.groupby("gecerli_bas"):
        sirali = kollar.lumoda_sirasi(u, g.urun_id)
        assert g.set_index("urun_id").lokasyon_id[sirali].tolist() == lok.lokasyon_id[:len(g)].tolist()


@pytest.mark.veri
def test_kalibrasyon_penceresi_yerlesimleri(yayimlanan_yerlesim):
    """Kollar kalibrasyon penceresinde: denetimden geçer, her gün listenin tamamı, önceki gün Lumoda'nın tamamı. `bilen`
    burada koşulmaz: tablolar dönem sonuna okunmaz."""
    veri = olcu.pencere_oku(KATMAN[0], s.KAL[1])
    veri.tablolar.update(urun=gecmis.urun_oku(), yerlesim=yayimlanan_yerlesim)
    b = kollar.baglam(veri, s.KAL, KESTIRIM, W, "T")
    y, bas, lok = veri.tablolar["yerlesim"], pd.Timestamp(s.KAL[0]), veri.tablolar["depo_lokasyon"]
    assert (len(b.onceki), len(b.listeler), len(b.listeler[0])) == (2477, 1, 2467)
    lansman = b.urun.set_index("urun_id").lansman
    tasinan = {}
    for ad in [ad for ad in KOLLAR if ad != GELECEGI_GOREN]:
        d = KOLLAR[ad].kur(b, AYAR)
        dizilis.denetle(d, lok)
        for gun in (bas - GUN, bas, pd.Timestamp(s.KAL[1])):
            assert _gunun(d, gun).index.equals(_gunun(y, gun).index), (ad, gun)
        assert _gunun(d, bas - GUN).equals(_gunun(y, bas - GUN)), ad
        tasinan[ad] = int(tasima.geceler(d, s.KAL, b.gunluk.satir_ilk_gun, lansman, lok).urun.sum())
    print(tasinan)
    assert tasinan["Y0"] > 1000 and tasinan["tasimasiz"] == 0 and min(tasinan["Y1"], tasinan["Y2"]) > 1000

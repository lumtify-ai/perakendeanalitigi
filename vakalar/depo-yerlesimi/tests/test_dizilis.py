"""Yerleşim tablosu: Lumoda'nınki, denetimi, özeti ve toplama satırlarına uygulanması."""

from types import SimpleNamespace

import pandas as pd
import pytest
from oyuncak import CIKAN, GIREN, ORTAK, PENCERE, SINIR, gece_emri

from perakende_veri.lojistik.olc import LojistikVeri
from toplama_opt import olcu
from yerlesim_opt import dizilis
from yerlesim_opt import sabitler as s

GUN = pd.Timedelta(days=1)


@pytest.fixture(scope="module")
def veri(oyuncak):
    """Yalnız doğal günü pencerede olan emirler."""
    return olcu.pencere_verisi(oyuncak, *PENCERE, 0.0)


@pytest.fixture(scope="module")
def lumoda(oyuncak):
    return dizilis.lumoda(oyuncak, PENCERE)


def _bol(d, urun, gun, goz):
    """`urun`'ü `gun`'den başlayarak `goz`'e taşınmış yerleşim."""
    ic = (d.urun_id == urun) & (d.gecerli_bas < gun) & (d.gecerli_bit >= gun)
    assert ic.sum() == 1
    return pd.concat([d[~ic], d[ic].assign(gecerli_bit=gun - GUN), d[ic].assign(gecerli_bas=gun, lokasyon_id=goz)],
                     ignore_index=True)


def _bos_goz(d, lokasyon):
    return lokasyon.lokasyon_id[(lokasyon.bolge == "toplama") & ~lokasyon.lokasyon_id.isin(d.lokasyon_id)].iloc[0]


def _goz(veri, emir_id, urun=ORTAK):
    st = veri.tablolar["toplama_satiri"]
    return st.lokasyon_id[(st.emir_id == emir_id) & (st.urun_id == urun)].item()


def _yerlesimde(d, gun, urun=ORTAK):
    return d.lokasyon_id[(d.urun_id == urun) & (d.gecerli_bas <= gun) & (d.gecerli_bit >= gun)].item()


# --- Lumoda'nın yerleşimi ------------------------------------------------------------
def test_lumoda_pencereyle_kesisen_satirlar(oyuncak):
    """Pencerenin ve önündeki günün satırları; ötesi yoktur. Aralıklar kırpılmaz."""
    y = oyuncak.tablolar["yerlesim"]
    ikinci = y[y.gecerli_bas == SINIR].reset_index(drop=True)
    pd.testing.assert_frame_equal(dizilis.lumoda(oyuncak, PENCERE), y)
    pd.testing.assert_frame_equal(dizilis.lumoda(oyuncak, (SINIR, "2023-08-23")), y)  # önündeki gün eski dönemdedir
    pd.testing.assert_frame_equal(dizilis.lumoda(oyuncak, (SINIR + GUN, "2023-08-23")), ikinci)
    assert not dizilis.lumoda(oyuncak, ("2023-08-01", SINIR - GUN)).urun_id.isin(GIREN).any()


# --- Uygulama ------------------------------------------------------------------------
def test_uygula_lumoda_ayni(oyuncak, veri, lumoda):
    """Lumoda'nın yerleşimi uygulanınca tablolar aynıdır (sezon sınırının gece siparişi dahil)."""
    y = dizilis.uygula(veri, lumoda)
    pd.testing.assert_frame_equal(y.tablolar["toplama_satiri"], veri.tablolar["toplama_satiri"])
    assert type(y) is type(veri) and y.tohum == veri.tohum
    assert all(y.tablolar[ad] is t for ad, t in veri.tablolar.items() if ad != "toplama_satiri")


def test_uygula_kategorik_satir(veri, lumoda):
    """`pencere_oku`'nun kategorik sütunları aynı gözleri verir ve kategorik kalır."""
    st = veri.tablolar["toplama_satiri"]
    kat = st.astype({c: "category" for c in ("emir_id", "urun_id", "lokasyon_id")})
    v = LojistikVeri({**veri.tablolar, "toplama_satiri": kat})
    y = dizilis.uygula(v, lumoda).tablolar["toplama_satiri"]
    assert isinstance(y.lokasyon_id.dtype, pd.CategoricalDtype)
    assert (y.lokasyon_id.astype(object) == st.lokasyon_id).all()


def test_uygula_girdiyi_degistirmez(veri, lumoda):
    once = veri.tablolar["toplama_satiri"].copy(deep=True)
    d = lumoda.assign(lokasyon_id=lumoda.groupby("gecerli_bas").lokasyon_id.transform(lambda x: x.to_numpy()[::-1]))
    d_once = d.copy(deep=True)
    y = dizilis.uygula(veri, d)
    assert (y.tablolar["toplama_satiri"].lokasyon_id != once.lokasyon_id).any()
    pd.testing.assert_frame_equal(veri.tablolar["toplama_satiri"], once)
    pd.testing.assert_frame_equal(d, d_once)


def test_gece_siparisi_yeni_gozden(oyuncak, veri, lumoda):
    """Hafta arası değişim: salı 22:30'da düşen sipariş çarşamba toplanır, çarşambanın gözünden."""
    carsamba = SINIR + 2 * GUN
    yeni = _bos_goz(lumoda, oyuncak.tablolar["depo_lokasyon"])
    y = dizilis.uygula(veri, _bol(lumoda, ORTAK, carsamba, yeni))
    eski = _yerlesimde(lumoda, SINIR)
    assert _goz(y, gece_emri(carsamba - GUN)) == yeni
    assert _goz(y, gece_emri(carsamba - 2 * GUN)) == eski  # salı toplanan


def test_sezon_siniri_eski_gozden(oyuncak, veri, lumoda):
    """Lumoda'nın sınırından önceki gece düşen sipariş emrin tarihindeki gözden toplanır; o gece çıkan ürünün yeni
    dönemde gözü yoktur. Kural Lumoda'nın sabit sınırlarına bağlıdır, uygulanan tablonun aralıklarına değil."""
    pazar = SINIR - GUN
    eski, yeni = _yerlesimde(lumoda, pazar), _yerlesimde(lumoda, SINIR)
    assert eski != yeni
    y = dizilis.uygula(veri, lumoda)
    assert _goz(y, gece_emri(pazar)) == eski and _goz(y, gece_emri(SINIR)) == yeni
    assert _goz(y, f"O-H{pazar:%Y%m%d}", CIKAN[-1]) == _yerlesimde(lumoda, pazar, CIKAN[-1])
    bos = _bos_goz(lumoda, oyuncak.tablolar["depo_lokasyon"])
    y = dizilis.uygula(veri, _bol(lumoda, ORTAK, pazar, bos))  # pazar taşınan ürün: pazarın gözü
    assert _goz(y, gece_emri(pazar)) == bos and _goz(y, gece_emri(pazar - GUN)) == bos


def test_yerlesimsiz_satir_hata(oyuncak, veri, lumoda):
    with pytest.raises(ValueError, match="yerleşimde gözü olmayan"):
        dizilis.uygula(veri, lumoda[lumoda.urun_id != ORTAK])  # ürün tabloda yok
    kisa = lumoda.assign(gecerli_bit=lumoda.gecerli_bit.clip(upper=SINIR + GUN))
    with pytest.raises(ValueError, match="yerleşimde gözü olmayan"):
        dizilis.uygula(veri, kisa)  # aralık erken biter
    with pytest.raises(ValueError, match="yerleşimde gözü olmayan"):
        dizilis.uygula(veri, lumoda[lumoda.gecerli_bas == SINIR])  # önceki dönem yok
    eksik = {**veri.tablolar, "toplama_emri": veri.tablolar["toplama_emri"].iloc[1:]}
    with pytest.raises(ValueError, match="toplama_emri'nde olmayan"):
        dizilis.uygula(LojistikVeri(eksik), lumoda)


# --- Denetim ve özet -----------------------------------------------------------------
def test_denetle_cift_goz_ve_cift_urun(oyuncak, lumoda):
    lok = oyuncak.tablolar["depo_lokasyon"]
    dizilis.denetle(lumoda, lok)
    bos = _bos_goz(lumoda, lok)
    dizilis.denetle(_bol(lumoda, ORTAK, SINIR + GUN, bos), lok)
    bozuk = {
        "birden çok gözde": pd.concat([lumoda, lumoda[lumoda.urun_id == ORTAK].assign(lokasyon_id=bos)]),
        "birden çok ürün": _bol(lumoda, ORTAK, SINIR + GUN, _yerlesimde(lumoda, SINIR + GUN, GIREN[0])),
        "toplama bölgesinde olmayan": lumoda.assign(
            lokasyon_id=[lok.lokasyon_id[lok.bolge == "rezerv"].iloc[0], *lumoda.lokasyon_id[1:]]),
        "toplama bölgesinde olmayan göz.*YOK": lumoda.assign(lokasyon_id=["YOK", *lumoda.lokasyon_id[1:]]),
        "boş değer": lumoda.assign(lokasyon_id=[None, *lumoda.lokasyon_id[1:]]),
        "ters aralık": lumoda.assign(gecerli_bit=lumoda.gecerli_bas - GUN),
    }
    for ileti, d in bozuk.items():
        with pytest.raises(ValueError, match=ileti):
            dizilis.denetle(d, lok)


def test_denetle_tek_gunluk_cakisma(oyuncak, lumoda):
    """Aralık uçları dahildir: bir gün üst üste binen iki aralık çakışır, bitişik iki aralık çakışmaz."""
    lok = oyuncak.tablolar["depo_lokasyon"]
    d = _bol(lumoda, ORTAK, SINIR + GUN, _bos_goz(lumoda, lok))
    ilk = (d.urun_id == ORTAK) & (d.gecerli_bit == SINIR)
    with pytest.raises(ValueError, match="birden çok gözde"):
        dizilis.denetle(d.assign(gecerli_bit=d.gecerli_bit.where(~ilk, SINIR + GUN)), lok)


def test_ozet_siradan_bagimsiz(lumoda):
    o = dizilis.ozet(lumoda)
    assert len(o) == 16 and int(o, 16) >= 0
    karisik = lumoda.sample(frac=1, random_state=3)
    assert dizilis.ozet(karisik) == o
    assert dizilis.ozet(karisik[karisik.columns[::-1]].astype({"urun_id": "category", "lokasyon_id": "category"})) == o
    takas = lumoda.lokasyon_id.to_numpy().copy()
    takas[[0, 1]] = takas[[1, 0]]
    assert dizilis.ozet(lumoda.assign(lokasyon_id=takas)) != o
    assert dizilis.ozet(lumoda.assign(gecerli_bit=lumoda.gecerli_bit - GUN)) != o


# --- Yayımlanan katman ----------------------------------------------------------------
@pytest.mark.veri
@pytest.mark.parametrize("pencere", [s.GECMIS, s.KAL, s.MANSET], ids=["gecmis", "kal", "manset"])
def test_y0_uygula_tam_katman_ayni(yayimlanan_yerlesim, pencere):
    """Üç pencere birlikte bütün katmandır: Lumoda'nın yerleşimi yayımlanan her satırın gözünü geri verir."""
    oku = olcu.pencere_oku(*pencere)
    v = olcu.pencere_verisi(oku, *pencere, 0.0)
    d = dizilis.lumoda(SimpleNamespace(tablolar={"yerlesim": yayimlanan_yerlesim}), pencere)
    dizilis.denetle(d, v.tablolar["depo_lokasyon"])
    eski = v.tablolar["toplama_satiri"].lokasyon_id
    yeni = dizilis.uygula(v, d).tablolar["toplama_satiri"].lokasyon_id
    assert len(eski) > 1_000_000 and yeni.isna().sum() == 0
    assert (yeni.cat.set_categories(eski.cat.categories).cat.codes.to_numpy() == eski.cat.codes.to_numpy()).all()

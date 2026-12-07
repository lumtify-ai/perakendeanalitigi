"""Gorev 11: olcum motorunun dis yuzu (`olc`): LojistikVeri, sariclar, yollar ve medyan."""

import numpy as np
import pandas as pd
import pytest

from perakende_veri.lojistik.olc import (
    LojistikVeri,
    ag_olc,
    iade_olc,
    lumoda_planlari,
    medyan,
    rota_olc,
    toplama_olc,
    yollarda_olc,
)
from perakende_veri.lojistik.sabitler import YOLLAR
from perakende_veri.lojistik.tablolar import SUTUNLAR

# Iki tam hafta (pazartesi baslar; ag olcumu ISO haftasi ister).
IKI_HAFTA = pd.date_range("2024-03-04", "2024-03-17")


def _sec(df, ad):
    return df[list(SUTUNLAR[ad])]


def test_oku_eksik_tablo(tmp_path):
    with pytest.raises(FileNotFoundError):
        LojistikVeri.oku(tmp_path)


@pytest.mark.veri
def test_lumoda_olcumu_yayimlanani_verir(veri_kucuk, lumoda_planlari_kucuk):
    """Spec §6: Lumoda planini olcmek yayimlanan gerceklesenleri verir (dosyadan okunmus
    tablolarla, tip donusumu olmadan)."""
    t, p = veri_kucuk.tablolar, lumoda_planlari_kucuk
    pd.testing.assert_frame_equal(p["rota"], t["lumoda_rota"])
    r = rota_olc(p["rota"], veri_kucuk, 0)
    pd.testing.assert_frame_equal(_sec(r.sefer, "lumoda_rota_maliyet"), t["lumoda_rota_maliyet"])
    pd.testing.assert_frame_equal(_sec(r.durak, "lumoda_rota_durak"), t["lumoda_rota_durak"])
    tp = toplama_olc(p["toplama"], veri_kucuk, 0)
    pd.testing.assert_frame_equal(_sec(tp.tur, "toplama_gerceklesen"), t["toplama_gerceklesen"])
    # pencere disi tasan gun (2025-12-30) olculmez ama sessizce dusmez: sayilir
    tasan = int((p["toplama"].tarih > pd.Timestamp("2025-12-29")).sum())
    assert tp.ozet["olculmeyen_satir"] == tasan > 0
    ip = iade_olc(p["iade"], veri_kucuk, 0)
    pd.testing.assert_frame_equal(_sec(ip.koli, "iade_isleme_gerceklesen"),
                                  t["iade_isleme_gerceklesen"])


@pytest.mark.veri
def test_toplama_tam_pencere_gunleri(veri_kucuk, lumoda_planlari_kucuk):
    """Pencerenin son gunu son vardiyadan sonra dusen online emirler planda ertesi gundedir;
    varsayilan olcum gunleri yalniz kendi emri olan gunlerdir (pencere disi gun olculmez)."""
    p = lumoda_planlari_kucuk["toplama"]
    tur = veri_kucuk.tablolar["toplama_gerceklesen"]
    assert p.tarih.max() == pd.Timestamp("2025-12-30")
    assert tur.tarih.max() == pd.Timestamp("2025-12-29")
    assert tur.tarih.min() == pd.Timestamp("2023-01-02")


@pytest.mark.veri
def test_lumoda_planlari_dilim(veri_kucuk, lumoda_planlari_kucuk):
    """Dilim tam pencere planindan kesilir (iade rezerv imleci ilk gune bagli); gunler
    birbirinden bagimsiz olculdugu icin dilimin olcumu yayimlananin o gunleridir."""
    t, tam = veri_kucuk.tablolar, lumoda_planlari_kucuk
    d = lumoda_planlari(veri_kucuk, IKI_HAFTA)
    # iade: tam planin o gunleri, rezerv gozleri dahil
    ip = tam["iade"][tam["iade"].tarih.isin(IKI_HAFTA)].reset_index(drop=True)
    pd.testing.assert_frame_equal(d["iade"], ip)
    k = iade_olc(d["iade"], veri_kucuk, 0).koli
    yay = t["iade_isleme_gerceklesen"]
    pd.testing.assert_frame_equal(_sec(k, "iade_isleme_gerceklesen"),
                                  yay[yay.tarih.isin(IKI_HAFTA)].reset_index(drop=True))
    # rota
    s = rota_olc(d["rota"], veri_kucuk, 0).sefer
    yay = t["lumoda_rota_maliyet"]
    pd.testing.assert_frame_equal(_sec(s, "lumoda_rota_maliyet"),
                                  yay[yay.tarih.isin(IKI_HAFTA)].reset_index(drop=True))
    # toplama: dilim, olculen gunlerin emirlerinin ertesi gune tasan satirlarini da tasir
    tur = toplama_olc(d["toplama"], veri_kucuk, 0).tur
    yay = t["toplama_gerceklesen"]
    pd.testing.assert_frame_equal(_sec(tur, "toplama_gerceklesen"),
                                  yay[yay.tarih.isin(IKI_HAFTA)].reset_index(drop=True))
    assert d["toplama"].tarih.max() == pd.Timestamp("2024-03-18")  # 03-17 aksaminin online emirleri


@pytest.mark.veri
def test_yollar_medyan(veri_kucuk):
    plan = lumoda_planlari(veri_kucuk, IKI_HAFTA)["rota"]
    df = yollarda_olc(rota_olc, plan, veri_kucuk)
    assert list(df.index) == list(YOLLAR) and df.index.name == "yol"
    tek = rota_olc(plan, veri_kucuk, 0).ozet
    assert set(df.columns) == set(tek)
    for k, v in tek.items():
        assert df.loc[0, k] == pytest.approx(v, nan_ok=True), k
    # yollar farkli dunyalardir
    assert df.sure_saat.nunique() == len(YOLLAR)
    m = medyan(df)
    assert isinstance(m, pd.Series)
    assert m["tl"] == pytest.approx(float(np.median(df.tl)))
    assert set(m.index) <= set(df.columns)


@pytest.mark.veri
def test_rota_olc_yalniz_depodan(veri_kucuk):
    """R28: dis yuzde rota ve parsiyel satiri yalniz `DEPO`'dan cikar. Aday tesisten
    (ana hat maliyeti ag olcumundedir) ya da magazadan (parsiyel km 0) cikis reddedilir."""
    gun = IKI_HAFTA[0]
    t = veri_kucuk.tablolar
    p = t["lumoda_rota"]
    p = p[p.tarih == gun].reset_index(drop=True)
    rota_olc(p, veri_kucuk, 0)  # Lumoda'nin plani gecer
    rotali = p.arac_tipi != "parsiyel"
    x = p.copy()
    x.loc[x.rota_no == x.rota_no[rotali].iloc[0], "kaynak"] = "ANKARA"
    with pytest.raises(ValueError, match="kaynak.*ANKARA"):
        rota_olc(x, veri_kucuk, 0)
    # bir rota parsiyele cevrilir, kaynagi teslimatin kendi magazasi
    x = p.copy()
    r = x.rota_no == x.rota_no[rotali].iloc[0]
    hedef = x.teslimat_id.map(t["teslimat"].set_index("teslimat_id").hedef)
    x.loc[r, ["rota_no", "sira", "cikis_dk", "arac_tipi"]] = [-1, 0, np.nan, "parsiyel"]
    x.loc[r, "kaynak"] = hedef[r]
    with pytest.raises(ValueError, match="kaynak"):
        rota_olc(x, veri_kucuk, 0)
    x.loc[r, "kaynak"] = "DEPO"
    rota_olc(x, veri_kucuk, 0)  # ayni parsiyel DEPO'dan gecerli


@pytest.mark.veri
def test_ag_olc_yayimlanan_tablolarla(veri_kucuk):
    """Yayimlanan `dugum` ve `mesafe` aday tesisleri tasir: ag olcumu yayimlanan tablolarla
    adaylari reddetmez; tek tesiste son ayak Lumoda'nin rotasidir."""
    tek = ag_olc(["GEBZE"], veri_kucuk, 0, gunler=IKI_HAFTA)
    iki = ag_olc(["GEBZE", "ANKARA"], veri_kucuk, 0, gunler=IKI_HAFTA)
    assert iki.ozet["acik"] == ["GEBZE", "ANKARA"]
    assert (iki.teslimat.tesis_id == "ANKARA").any()
    yay = veri_kucuk.tablolar["lumoda_rota_maliyet"]
    yay = yay[yay.tarih.isin(IKI_HAFTA)]
    assert tek.rota.sefer.tl.sum() == pytest.approx(yay.tl.sum())
    df = yollarda_olc(ag_olc, ["GEBZE", "ANKARA"], veri_kucuk, yollar=(0, 1), gunler=IKI_HAFTA)
    assert df.loc[0, "yillik_tl"] == pytest.approx(iki.ozet["yillik_tl"])
    assert "acik" not in medyan(df).index

"""Gorev 12: gerceklik bantlari (spec §7), bant olcumu ve cok tohum raporu."""

import json
import math

import numpy as np
import pandas as pd
import pytest

from perakende_veri.lojistik import bantlar as B
from perakende_veri.lojistik.bantlar import BANTLAR, bantlari_olc


def test_bant_anahtarlari():
    """Spec §7'nin bes bandi; iade koli dolulugu R11 geregi birlestirme payiyla degisti."""
    assert set(BANTLAR) == {"tasima_ciro_payi", "oz_arac_dolulugu", "zamaninda_pay",
                            "toplama_satir_saat", "iade_birlestirme_payi"}
    for ad, (alt, ust) in BANTLAR.items():
        assert 0 <= alt < ust, ad
    assert BANTLAR["oz_arac_dolulugu"] == (0.50, 0.70)
    assert BANTLAR["zamaninda_pay"] == (0.90, 0.96)
    assert BANTLAR["toplama_satir_saat"] == (60, 120)
    assert BANTLAR["iade_birlestirme_payi"] == (0.05, 0.40)
    assert BANTLAR["tasima_ciro_payi"] == (0.005, 0.04)


def test_bant_disi_isaretler():
    olc = {2027: {ad: (a + u) / 2 for ad, (a, u) in BANTLAR.items()},
           2028: {**{ad: (a + u) / 2 for ad, (a, u) in BANTLAR.items()}, "zamaninda_pay": 0.85}}
    assert B.bant_disi(olc) == [(2028, "zamaninda_pay")]


def test_rapor_yaz(tmp_path):
    """Tohum x bant tablosu; bant disi hucre isaretli; json geri okunur."""
    orta = {ad: (a + u) / 2 for ad, (a, u) in BANTLAR.items()}
    olc = {2027: {**orta, "gun_kayan": 0.0},
           2028: {**orta, "oz_arac_dolulugu": 0.81, "gun_kayan": 1.0}}
    md, js = B.rapor_yaz(olc, tmp_path / "rapor", olcek="tam", sure={2027: 1.0, 2028: 2.0})
    metin = md.read_text(encoding="utf-8")
    assert "| 2027 |" in metin and "| 2028 |" in metin
    satir = next(x for x in metin.splitlines() if x.startswith("| 2028 |"))
    assert B.ISARET in satir and "0,810" in satir
    satir = next(x for x in metin.splitlines() if x.startswith("| 2027 |"))
    assert B.ISARET not in satir
    d = json.loads(js.read_text(encoding="utf-8"))
    assert d["olcek"] == "tam"
    assert d["bant_disi"] == [[2028, "oz_arac_dolulugu"]]
    assert d["tohumlar"]["2028"]["oz_arac_dolulugu"] == pytest.approx(0.81)
    assert d["bantlar"]["zamaninda_pay"] == [0.90, 0.96]


def test_rapor_yasak_hedef():
    from perakende_veri.lojistik.sabitler import GIRDI_V4

    with pytest.raises(ValueError, match="reddedildi"):
        B.rapor_yaz({}, GIRDI_V4.parent / "rapor", olcek="tam")


@pytest.mark.veri
def test_kucuk_bant_fonksiyonu(veri_kucuk, girdi_kucuk, lumoda_planlari_kucuk):
    """Butun anahtarlar, sonlu degerler; yayimlanan tablolardan bagimsiz yeniden hesapla tutar."""
    o = bantlari_olc(veri_kucuk, girdi_kucuk.satis_ciro)
    for ad in BANTLAR:
        assert ad in o and math.isfinite(o[ad]), ad
    t = veri_kucuk.tablolar
    # zamaninda: rotali teslimatlarin butun paylari zamaninda
    dur = t["lumoda_rota_durak"]
    assert o["zamaninda_pay"] == pytest.approx(dur.groupby("teslimat_id").zamaninda.all().mean())
    # oz arac dolulugu: pazartesi, oz arac, baglayici boyut (palet/hacim/agirlik oranlarinin
    # en buyugu), sefer ortalamasi
    sef = t["lumoda_rota_maliyet"]
    a = t["arac_tipi"].set_index("arac_tipi")
    s = sef[(sef.tarih.dt.dayofweek == 0) & ~sef.kiralik]
    oran = np.maximum.reduce([s.palet / s.arac_tipi.map(a.palet),
                              s.hacim_dm3 / (s.arac_tipi.map(a.hacim_m3) * 1000),
                              s.agirlik_kg / s.arac_tipi.map(a.agirlik_kg)])
    assert o["oz_arac_dolulugu"] == pytest.approx(float(np.mean(oran)))
    # tasima: rota + parsiyel TL / depo cikisli ciro
    assert o["tasima_tl"] == pytest.approx(sef.tl.sum() + o["parsiyel_tl"])
    assert o["tasima_ciro_payi"] == pytest.approx(o["tasima_tl"] / girdi_kucuk.satis_ciro)
    # iade: Lumoda'nin iscilik toplami yayimlanan gerceklesenden
    lum = t["iade_isleme_gerceklesen"].iscilik_sn.sum() / 3600
    assert o["iade_lumoda_saat"] == pytest.approx(lum)
    assert o["iade_birlestirme_payi"] == pytest.approx(1 - o["iade_koridor_saat"] / lum)
    # toplama: magaza emri turlarinin satiri / toplayici-saati, tum pencerede
    p = lumoda_planlari_kucuk["toplama"]
    tip = p.emir_id.map(t["toplama_emri"].set_index("emir_id").tip)
    mag = (tip == "magaza").groupby([p.tarih, p.tur_no]).all()
    tur = t["toplama_gerceklesen"].set_index(["tarih", "tur_no"])
    m = mag.reindex(tur.index, fill_value=False).to_numpy(bool)  # eslesmeyen tur magaza degil
    hiz = tur.satir[m].sum() / ((tur.bit_dk - tur.bas_dk)[m].sum() / 60)
    assert o["toplama_satir_saat"] == pytest.approx(hiz)
    assert 0 <= o["kesim_kacirma_magaza"] <= 1 and 0 <= o["kesim_kacirma_online"] <= 1
    assert o["gun_kayan"] == 0


@pytest.mark.yavas
@pytest.mark.veri
def test_tam_bantlarda():
    """Yayimlanan TAM katman (varsayilan tohum) butun bantlarda."""
    from perakende_veri.lojistik.girdi import girdi_oku
    from perakende_veri.lojistik.olc import LojistikVeri

    veri = LojistikVeri.oku()  # TAM, varsayilan tohum
    olcum = bantlari_olc(veri, girdi_oku("tam").satis_ciro)
    for ad, (alt, ust) in BANTLAR.items():
        assert alt <= olcum[ad] <= ust, (ad, olcum[ad])
    assert olcum["gun_kayan"] == 0  # R6: yol 0'da Lumoda kaymaz
    assert olcum["kesim_kacirma_magaza"] <= 0.05
    assert olcum["kesim_kacirma_online"] <= 0.10

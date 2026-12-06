"""`rasyonalizasyon.hakem`: ölçüm penceresi, kâhin girdileri (oyuncak koşu, KÜÇÜK dünya, `veri`)."""

import numpy as np
import pandas as pd
import pytest
from oyuncak_kosu import BAS, BIT, kes_c1, kosu, lumoda

from rasyonalizasyon import gecis, hakem


def test_pencere_sezon_ve_outlet_akisi():
    """[en erken lansman, en geç çıkış + 84 gün): AW24'ün dalgaları 2024-08-19'da başlar, çıkış 2025-02-24."""
    assert hakem.pencere(lumoda(), "AW24") == (BAS, BIT)


@pytest.mark.parametrize("sezon", ["AW23", "SS24", "AW25", "aw24"])
def test_pencere_oyun_sezonu_ister(sezon):
    with pytest.raises(ValueError):
        hakem.pencere(lumoda(), sezon)


def test_gercek_talep_pencere_ve_toplam():
    """SKU → option toplamı, yalnız pencerede: C1'in pencere öncesi günü ve C2'nin pencere sonu günü dışarıda;
    stoksuz günün talebi (karşılanmayan) dahil."""
    t = hakem.gercek_talep(lumoda(), "AW24")
    assert t.name == "talep" and t.index.name == "option_id"
    assert t.to_dict() == {"C1": 12 + 4 + 3, "C2": 7, "C3": 2}


def test_gercek_talep_satirsiz_option_sifir():
    g = [("2024-09-01", "M001", "C1-S", 5, 5, 0)]
    t = hakem.gercek_talep(kosu(gercek_=g), "AW24")
    assert t.to_dict() == {"C1": 5, "C2": 0, "C3": 0}


def test_gercek_talep_lumoda_kosusu_ister():
    """Kâhin girdisi yolun Lumoda koşusundan gelir (R-PF2): kesen koşudan okunmaz."""
    with pytest.raises(ValueError, match="Lumoda"):
        hakem.gercek_talep(kes_c1(), "AW24")


def test_gercek_pay_sema():
    p = hakem.gercek_pay()
    assert list(p.columns) == gecis.SUTUNLAR
    assert p["alt_kategori"].tolist() == sorted(p["alt_kategori"])
    assert (p["olay_sayisi"] == 0).all() and p["olay_sayisi"].dtype == np.int64
    assert (p["kaynak"] == "gercek").all()
    assert ((p["pay"] > 0) & (p["pay"] < 1)).all()


def test_moq_fazlasi_kucuk(w, lumoda):
    """Lumoda'nın ilk alımında MOQ'nun eklediği adet ≥ 0; > 0 ise sipariş tedarikçinin MOQ'sundadır."""
    f = hakem.moq_fazlasi(lumoda, "AW24", w)
    opt = w.optionlar
    aw24 = opt[(opt["sezon_kodu"] == "AW24") & (opt["line"] == "Collection")]["option_id"].astype(str)
    assert sorted(f.index) == sorted(aw24)
    assert (f >= 0).all()
    sp = lumoda.tablo("siparis", ["tip", "option_id", "tedarikci_id", "adet"])
    sp = sp[sp["tip"].astype(str) == "ilk"]
    adet = sp.groupby(sp["option_id"].astype(str))["adet"].sum()
    ilk = sp.drop_duplicates("option_id")
    ted = dict(zip(ilk["option_id"].astype(str), ilk["tedarikci_id"].astype(str)))
    moq = lumoda.tablo("tedarikci", ["tedarikci_id", "moq_option"]).set_index("tedarikci_id")["moq_option"]
    for o in f.index[f > 0]:
        assert adet[o] == moq[ted[o]]
    print(f"\nKÜÇÜK AW24: MOQ'da {int((f > 0).sum())}/{len(f)} option, fazla {int(f.sum())} adet")


@pytest.mark.veri
def test_gercek_pay_ikame_payi_ile_ayni():
    """`gercek_pay` motorun kullandığı `IKAME_PAYI`'nin kendisi ve yayımlanan v4'ün her alt kategorisini taşır."""
    from perakende_analitik import kaynak as ok
    from perakende_veri.v4 import sabitler as v4_sabitler
    from perakende_veri.v4.motor import satis as v4_satis

    if not ok.VARSAYILAN_YOL.exists():
        pytest.skip("v4 verisi yok")
    assert v4_satis.sabitler.IKAME_PAYI is v4_sabitler.IKAME_PAYI
    p = hakem.gercek_pay()
    assert dict(zip(p["alt_kategori"], p["pay"])) == v4_sabitler.IKAME_PAYI
    con = ok.baglan()
    try:
        alt = set(con.execute("select distinct alt_kategori from urun").df()["alt_kategori"].astype(str))
    finally:
        con.close()
    assert alt == set(p["alt_kategori"])
    assert isinstance(p, pd.DataFrame)

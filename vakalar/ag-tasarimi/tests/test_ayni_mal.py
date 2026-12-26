"""Aynı mal ölçümü: A0'ın sürekli siparişleri öteki senaryolarda birebir oynatılır (KÜÇÜK dünya)."""

import json

import numpy as np
import pandas as pd
import pytest

from ag_opt import ayni_mal, gecikme, satis
from perakende_veri.v4.dunya import dunya_kur
from perakende_veri.v4.magaza import Olcek

SON = "2023-06-30"
DILIMLER = [("2023-01-01", "2023-03-31"), ("2023-04-01", SON)]


@pytest.fixture(scope="module")
def dunya():
    return dunya_kur(Olcek.KUCUK)


@pytest.fixture(scope="module")
def a0(dunya):
    sen = satis.senaryo("A0", dunya, None, None)
    ham = satis.simule(sen, dunya, SON, 1)
    return sen, ham, ayni_mal.surekli_siparisler(ham)


@pytest.fixture(scope="module")
def bir_gun(dunya):
    return satis.senaryo("bir gün", dunya, dict.fromkeys(dunya.magazalar.magaza_id, 1), None)


@pytest.fixture(scope="module")
def oynanan(dunya, a0, bir_gun):
    return ayni_mal.oynat(bir_gun, dunya, SON, 1, a0[2])


def _ayni(a, b):
    """İki ham çıktının bütün tabloları, siparişleri ve son durumu satır satır aynı."""
    assert a.keys() == b.keys()
    for ad, x in a.items():
        if isinstance(x, pd.DataFrame):
            pd.testing.assert_frame_equal(x, b[ad], obj=ad)
    assert a["siparis"] and _duz(a["siparis"]) == _duz(b["siparis"])
    for ad, x in a["son_durum"].items():
        np.testing.assert_array_equal(x, b["son_durum"][ad], ad)


def _duz(siparisler):
    return [{k: v.tolist() if isinstance(v, np.ndarray) else v for k, v in x.items()} for x in siparisler]


def test_a0_kendi_siparisleriyle_ayni(dunya, a0):
    """A0, kaydedilen siparişleriyle koşulunca motorun kendisidir; sipariş dosyadan (JSON) okunmuş olsa da."""
    sen, ham, siparis = a0
    b = ayni_mal.oynat(sen, dunya, SON, 1, json.loads(json.dumps(siparis)))
    _ayni(ham, b)
    assert ayni_mal.iz(ham) == ayni_mal.iz(b)
    ham["satis"].loc[0, "tutar"] += 0.01
    try:
        assert ayni_mal.iz(ham) != ayni_mal.iz(b)
    finally:
        ham["satis"].loc[0, "tutar"] = b["satis"].loc[0, "tutar"]


def test_ek_gun_ve_gecikmeyle_ayni(dunya):
    """Dört günlük teslim ve habersiz gecikme, vakanın öteki motor kopyasıyla (`gecikme`) aynı sonucu verir."""
    sen = satis.senaryo("x", dunya, {"M004": 4, "M001": 2}, {"M021": 1, "M022": 1, "M077": 2})
    ham = satis.simule(sen, dunya, SON, 0)
    _ayni(ham, ayni_mal.oynat(sen, dunya, SON, 0, ayni_mal.surekli_siparisler(ham)))


def test_surekli_siparisler_a0inkidir(dunya, a0, bir_gun, oynanan):
    """Kural koşsaydı siparişler başka olurdu; oynatılınca gün, adet, tedarikçi ve depoya giren sağlam mal A0'ınkidir."""
    _, ham, siparis = a0
    assert ayni_mal.surekli_siparisler(oynanan) == siparis
    assert ayni_mal.surekli_siparisler(satis.simule(bir_gun, dunya, SON, 1)) != siparis
    def giren(h):
        k = h["kalite"]
        return k[k.tip == "surekli"].drop(columns="siparis").sort_values(["gun", "option"], ignore_index=True)
    assert len(giren(ham)) > 20
    pd.testing.assert_frame_equal(giren(ham), giren(oynanan))


def test_yalniz_surekli_oynatilir(dunya, a0, oynanan):
    """`baslangic`, ilk alım ve RPT kayda girmez. RPT kuralı kendi kararını verir; A0'ınkiler senaryoya taşınmaz."""
    _, ham, siparis = a0
    tip = lambda h: {x["tip"] for x in h["siparis"]}  # noqa: E731
    assert {"baslangic", "surekli", "rpt"} < tip(ham) == tip(oynanan)
    sezonluk = dunya.optionlar["sezonluk"].to_numpy(dtype=bool)
    assert siparis and {x["tip"] for x in siparis} == {"surekli"} and not sezonluk[[x["option"] for x in siparis]].any()
    rpt = lambda h: _duz([x for x in h["siparis"] if x["tip"] == "rpt"])  # noqa: E731
    gec = satis.senaryo("çok geç", dunya, None, dict.fromkeys(dunya.magazalar.magaza_id, 10))  # satışı RPT'yi değiştirecek kadar
    gec = ayni_mal.oynat(gec, dunya, SON, 1, siparis)
    assert ayni_mal.surekli_siparisler(gec) == siparis and rpt(gec) != rpt(ham)
    assert not oynanan["satis"].equals(ham["satis"])


def test_mal_korunur(dunya, a0, oynanan):
    """Depoya giren sağlam mal = net satış + mağazada, depoda, yolda kalan; her SKU'da."""
    for h in (a0[1], oynanan):
        assert (ayni_mal.korunum_farki(h, dunya) == 0).all()
    bozuk = oynanan | {"satis": oynanan["satis"].iloc[1:]}
    assert (ayni_mal.korunum_farki(bozuk, dunya) != 0).sum() == 1


@pytest.mark.parametrize("satir", [ayni_mal.SUREKLI_SATIRI, gecikme.SATIR, gecikme.YOL_SATIRI])
@pytest.mark.parametrize("bozuk", [lambda k, x: k.replace(x, "pass"), lambda k, x: k.replace(x, f"{x}; {x}")], ids=["yok", "iki kez"])
def test_kaynak_degisirse_durur(tmp_path, monkeypatch, bozuk, satir):
    yol = tmp_path / "dongu.py"
    yol.write_text(bozuk(gecikme.KAYNAK.read_text(encoding="utf-8"), satir), encoding="utf-8")
    monkeypatch.setattr(gecikme, "KAYNAK", yol)
    with pytest.raises(RuntimeError, match="tam bir kez"):
        ayni_mal.oynatan_simule_et()


def test_oynatilmayan_siparis_durdurur(dunya, a0):
    """Sipariş gözden geçirme gününe denk gelmiyor ya da koşunun dışında kalıyorsa sessizce düşmez."""
    sen, _, siparis = a0
    for gun in (siparis[0]["siparis_gun"] + 1, 5000):
        with pytest.raises(RuntimeError, match="oynatılmadı"):
            ayni_mal.oynat(sen, dunya, "2023-01-31", 1, [siparis[0] | {"siparis_gun": gun}])


# --- Özet ---------------------------------------------------------------------------------------------
def test_ozet_satisin_ozetidir(dunya, a0, oynanan):
    """İki grubun toplamı vakanın satış özetiyle (`satis.ozetle`) aynıdır; bölünme satırların option'ından gelir."""
    kayit = {"imza": "x"} | ayni_mal.ozetle(oynanan, dunya, SON, DILIMLER)
    asil = satis.ozetle(oynanan, dunya, SON)
    assert json.loads(json.dumps(kayit, allow_nan=False)) == kayit
    ayni_mal.gunleri_denetle(kayit, asil)
    with pytest.raises(RuntimeError, match="satış kaydı"):
        ayni_mal.gunleri_denetle(ayni_mal.ozetle(a0[1], dunya, SON, DILIMLER), asil)
    pencere = (DILIMLER[0][0], SON)
    toplam, devamli, sezonluk = (satis.brut_kar(ayni_mal.grup(kayit, g), pencere) for g in (None, *ayni_mal.GRUPLAR))
    assert toplam == pytest.approx(satis.brut_kar(asil, pencere)) == pytest.approx(devamli + sezonluk)
    # elle: ham satırlardan devamlı ürünlerin brüt kârı
    s = oynanan["satis"].merge(dunya.takvim.reset_index(names="gun")[["gun", "tarih"]], on="gun")
    s = s[(s.tarih >= pencere[0])]
    o = dunya.hucre_option[s.hucre]
    kar = s.tutar - s.adet * dunya.urunler.alis_fiyati.to_numpy()[dunya.hucre_sku[s.hucre]]
    d = ~dunya.optionlar.sezonluk.to_numpy(dtype=bool)[o]
    assert 0 < devamli < toplam and devamli == pytest.approx(kar[d].sum() * 365 / 181)
    # option tablosu: yalnız devamlılar, dilim dilim, dönem toplamı
    t = pd.DataFrame(kayit["devamli_option"])
    assert set(t.option_id) == set(dunya.optionlar.option_id[~dunya.optionlar.sezonluk])
    for i, (bas, bit) in enumerate(DILIMLER):
        icinde = d & (s.tarih >= bas) & (s.tarih <= bit)
        assert t[f"brut_kar_{i}"].sum() == pytest.approx(kar[icinde].sum())


def test_is_kaydi_ve_denetimler(dunya, a0, tmp_path, monkeypatch):
    """İşin üç kipi: A0 siparişini yazar, oynatan ondan okur. A0 yoksa, eşitlik ya da satış kaydı tutmazsa dosya yazılmaz."""
    from ag_opt.satis_isi import Vektor
    monkeypatch.setattr(ayni_mal, "_dunya", lambda olcek: dunya)
    v = Vektor.kur(dict(zip(dunya.magazalar.magaza_id, a0[0].gun)))
    bir = Vektor.kur(dict.fromkeys(dunya.magazalar.magaza_id, 1))
    ortak = dict(son_gun=SON, yol=1, dilimler=DILIMLER, olcek=Olcek.KUCUK)
    y = {ad: tmp_path / f"{ad}.json" for ad in ("a0", "kendi", "bir", "kotu", "satis")}
    with pytest.raises(FileNotFoundError):
        ayni_mal.is_(v=bir, a0=y["a0"], hedef=y["bir"], **ortak)
    from ag_opt.altyapi import oku_json, yaz_json
    yaz_json(satis.kos(a0[0], dunya, SON, 1), y["satis"])
    ayni_mal.is_(v=v, hedef=y["a0"], kayitli=y["satis"], **ortak)
    ilk = oku_json(y["a0"])
    assert ilk["siparis"] == a0[2] and ilk["iz"] == ayni_mal.iz(a0[1])
    ayni_mal.is_(v=v, a0=y["a0"], esit=True, hedef=y["kendi"], **ortak)
    assert oku_json(y["kendi"])["gunluk"] == ilk["gunluk"]
    ayni_mal.is_(v=bir, a0=y["a0"], hedef=y["bir"], **ortak)
    assert "siparis" not in oku_json(y["bir"]) and oku_json(y["bir"])["gunluk"] != ilk["gunluk"]
    with pytest.raises(RuntimeError, match="motorun kendisi değil"):
        ayni_mal.is_(v=bir, a0=y["a0"], esit=True, hedef=y["kotu"], **ortak)
    with pytest.raises(RuntimeError, match="satış kaydı"):
        ayni_mal.is_(v=bir, hedef=y["kotu"], kayitli=y["satis"], **ortak)
    assert not y["kotu"].exists()

"""Seçim kuralları, berabere, günün fiyatı ve başabaşlar."""

import pandas as pd
import pytest

from ag_opt import kollar, secim
from ag_opt import sabitler as s


def test_sinir_sec_yuzde_iki_buyuk():
    """En ucuzun %2 yakınındaki en büyük sınır."""
    t = dict.fromkeys(s.SINIR_IZGARA, 200.0) | {350: 100.0, 450: 101.0, 500: 102.0, 600: 102.1}
    assert secim.sinir_sec(t) == 500
    assert secim.sinir_sec(t | {500: 103.0}) == 450
    assert secim.sinir_sec(dict.fromkeys(s.SINIR_IZGARA, 7.0)) == 830
    with pytest.raises(ValueError, match="ızgara"):
        secim.sinir_sec({350: 1.0})


def test_ag_sec_net():
    """Net maliyeti en az olan aday; eşitlikte merdivende önce gelen, yani A2."""
    t = dict.fromkeys(kollar.ADAYLAR, 40.0)
    assert secim.ag_sec(t) == "A2"
    assert secim.ag_sec(t | {"A4_maliyet": 39.0, "A6_hiz": 39.5}) == "A4_maliyet"
    with pytest.raises(ValueError, match="aday"):
        secim.ag_sec(t | {"A4x_hiz": 1.0})


def test_pazartesi_siniri():
    t = dict.fromkeys(s.PAZARTESI_IZGARA, 10.0)
    assert secim.pazartesi_siniri(t) == 830 and secim.pazartesi_siniri(t | {500: 9.99}) == 500


def test_berabere_iki_neden():
    taban = 100.0
    assert secim.berabere([30, 31, 32], [35, 36, 37], taban) == (False, [])
    assert secim.berabere([30, 31, 32], [31, 32, 33], taban) == (True, [secim.PAY_NEDENI])
    assert secim.berabere([30, 31, 40], [35, 36, 37], taban) == (True, [secim.ISARET_NEDENI])
    assert secim.berabere([30, 31, 32], [30, 32, 31], taban) == (True, [secim.PAY_NEDENI, secim.ISARET_NEDENI])
    assert secim.berabere([30, 30], [32, 32], taban)[0] is False  # tam %2 yeter
    with pytest.raises(ValueError):
        secim.berabere([1, 2], [1], taban)


def test_gun_kazanmayan_ag():
    """Gün kazandırmayan ya da kaybettiren ağda günün fiyatı yoktur; sonsuz ya da eksi fiyat basılmaz."""
    assert secim.gun_fiyati(8.0, 1.5, 0.25) == {"gun": 0.25, "fiyat": 32.0, "getiri": 6.0}
    for gun in (0.0, 0.0049, -0.0, -0.3):
        assert secim.gun_fiyati(5.5, 0.0, gun) is None
    assert secim.gun_fiyati(5.5, 0.0, 0.005) is not None


def test_basabas_yerine_koy():
    """Başabaş değerler yerine konunca kazanç sıfırlanır."""
    once = {"kamyon": 45.0, "parsiyel": 6.0}
    sonra = {"kamyon": 10.0, "parsiyel": 25.0}  # parsiyelin 20'si yeni geçen mal
    kazanc = sum(once.values()) - sum(sonra.values())
    b = secim.basabas(kazanc, 20.0, once["kamyon"], sonra["kamyon"])
    assert sum(sonra.values()) + (b["tarife_carpani"] - 1) * 20.0 == pytest.approx(sum(once.values()))
    # boşalan kamyon giderinin bu payı kısılamazsa
    assert sum(sonra.values()) + b["bosalan_pay"] * (45.0 - 10.0) == pytest.approx(sum(once.values()))
    # bugünkü kamyon giderinin bu payı ne olursa olsun ödenecekse
    assert max(sonra["kamyon"], b["kamyon_pay"] * 45.0) + sonra["parsiyel"] == pytest.approx(sum(once.values()))
    # tesis: gideri bu tutar olsaydı iki ağın neti eşit olurdu
    gider, net_farki = 4.0, 5.5
    assert net_farki - gider + secim.tesis_en_cok(gider, net_farki) == pytest.approx(0)


def test_basabas_payda_yoksa():
    assert secim.basabas(1.0, 0.0, 5.0, 5.0) == {"tarife_carpani": None, "bosalan_pay": None, "kamyon_pay": pytest.approx(1.2)}


def test_olcekli_maliyet():
    """Sevk edilen adet %1'den çok ayrılırsa yalnız mala bağlı kalemler adetle büyür."""
    z = {"yillik_tl": 50.0, "yillik_son_ayak_tl": 30.0, "yillik_ana_hat_tl": 6.0, "yillik_el_degistirme_tl": 4.0}
    assert secim.olcekli_maliyet([z, z], [1.004, 0.997]) == ([50.0, 50.0], False)
    tl, olceklendi = secim.olcekli_maliyet([z, z], [1.02, 1.03])
    assert olceklendi and tl == pytest.approx([50.8, 51.2])


def test_geciken_magazalar():
    """Teslimatlarının yarıdan çoğu kamyondan parsiyele geçen mağaza; zaten parsiyel olan ve teslimatsız olan değil."""
    a0 = pd.DataFrame({"magaza_id": list("ABCDE"), "parsiyel_pay": [0, 0, 0, 1, None]})
    a2 = pd.DataFrame({"magaza_id": list("ABCDE"), "parsiyel_pay": [0.5, 0.51, 0, 1, None]})
    assert secim.geciken(a0, a2) == ["B"]

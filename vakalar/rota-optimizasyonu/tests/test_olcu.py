"""Geç sayısı ve koşul (Global Constraints, Review Focus 3 ve 5).

Geç sayısı iki kümenin birleşimidir: rotalı teslimatlarda pencere ihlali ya da gün kayması olanlar
(bir payı ihlalliyse teslimat ihlallidir) ve Lumoda'nın rotalı gönderdiği ama kolun herhangi bir
payını parsiyele ittiği teslimatlar.
"""

import numpy as np
import pandas as pd
import pytest

from oyuncak import PAZARTESILER
from perakende_veri.lojistik.olc import rota_olc
from perakende_veri.lojistik.rota import RotaOlcumu
from rota_opt import girdi, kollar, olcu, sabitler, zaman
from rota_opt.ayar import Ayar
from rota_opt.denetim import plan_denetle


def _olcum(durak: list[tuple], parsiyel: list[str]) -> RotaOlcumu:
    d = pd.DataFrame(durak, columns=["teslimat_id", "pencere_ihlali", "gun_kaymasi"])
    return RotaOlcumu(sefer=pd.DataFrame(), durak=d,
                      parsiyel=pd.DataFrame({"teslimat_id": parsiyel}), ozet={})


def _parsiyele(plan, teslimat_id):
    p = plan.copy()
    i = p.teslimat_id == teslimat_id
    p.loc[i, ["rota_no", "sira", "cikis_dk", "arac_tipi"]] = [-1, 0, np.nan, sabitler.PARSIYEL]
    return p.sort_values(["tarih", "rota_no", "sira", "teslimat_id"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Geç sayısı
# ---------------------------------------------------------------------------


def test_gec_birlesim_tek_sayilir():
    lumoda = _olcum([("T1", False, False), ("T2", False, False), ("T3", True, False),
                     ("T4", False, False)], ["T5"])
    kol = _olcum([
        ("T1", True, False),    # bir payı geç ...
        ("T1", False, False),
        ("T2", False, True),    # gün kayması
        ("T4", False, False),   # zamanında
        ("T5", False, False),   # Lumoda'nın parsiyelini rotalı taşımak serbest
        ("T6", True, True),     # iki ihlal bir teslimat
    ], ["T1", "T3"])            # ... ve öbür payı itilen; T3 itilen
    assert olcu.gec_sayisi(kol, lumoda) == 4    # {T1, T2, T6} ∪ {T1, T3}
    assert olcu.gec_sayisi(lumoda, lumoda) == 1


def test_olc_gec_oyuncak(oyuncak):
    g = girdi.kol_girdisi(oyuncak, PAZARTESILER)
    k0 = kollar.k0_lumoda(g, Ayar())
    lum = rota_olc(k0, oyuncak, 0)
    o = olcu.olc_gec(k0, oyuncak, 0, lum)
    d = o.durak
    gec = d.teslimat_id[d.pencere_ihlali | d.gun_kaymasi].nunique()
    assert o.ozet["itilen"] == 0
    assert o.ozet["gec"] == o.ozet["gec_rotali"] == gec
    # bir rotalı teslimat parsiyele itilince geç sayısına girer
    t = k0.teslimat_id[k0.arac_tipi != sabitler.PARSIYEL].iloc[-1]
    o2 = olcu.olc_gec(_parsiyele(k0, t), oyuncak, 0, lum)
    assert o2.ozet["itilen"] == 1
    assert o2.ozet["gec"] == olcu.gec_sayisi(o2, lum)

    lumoda_olcumleri = {y: rota_olc(k0, oyuncak, y) for y in sabitler.YOLLAR}
    df = olcu.yollarda(k0, oyuncak, lumoda_olcumleri)
    assert list(df.index) == list(sabitler.YOLLAR)
    assert (df.itilen == 0).all() and (df.gec == df.gec_rotali).all()
    with pytest.raises(ValueError):
        olcu.yollarda(k0, oyuncak, {0: lum})


@pytest.mark.veri
def test_parsiyele_itilen_gec_sayilir(veri):
    """Review Focus 3, ilk manşet pazartesisi, yol 0.

    (a) K0'ın zamanında giden rotalı bir teslimatı (çok duraklı rotanın son durağı: öbür durakların
    çizelgesi değişmez) parsiyele itilince geç sayısı bir artar; zamanında pay ise yalnız paydanın
    bir küçülmesi kadar oynar, iteni cezalandırmaz.
    (b) Geç bir teslimat itilince zamanında pay yükselir ama geç sayısı düşmez."""
    _, man = girdi.gun_bol(girdi.pazartesiler(veri))
    g = girdi.kol_girdisi(veri, man[:1])
    k0 = kollar.k0_lumoda(g, Ayar())
    lum = rota_olc(k0, veri, 0)
    k = olcu.olc_gec(k0, veri, 0, lum).ozet
    d = lum.durak
    son = d[(d.pay == 1) & (d.sira > 1)
            & (d.sira == d.groupby(["tarih", "rota_no"]).sira.transform("max"))]
    n, z = k["teslimat"], round(k["zamaninda_pay"] * k["teslimat"])

    zamaninda = son.teslimat_id[son.zamaninda].iloc[0]
    o = olcu.olc_gec(_parsiyele(k0, zamaninda), veri, 0, lum).ozet
    assert o["itilen"] == 1
    assert o["gec_rotali"] == k["gec_rotali"]
    assert o["gec"] == k["gec"] + 1
    assert o["teslimat"] == n - 1
    assert o["zamaninda_pay"] == pytest.approx((z - 1) / (n - 1))

    gec = son.teslimat_id[~son.zamaninda].iloc[0]
    o = olcu.olc_gec(_parsiyele(k0, gec), veri, 0, lum).ozet
    assert o["zamaninda_pay"] > k["zamaninda_pay"]
    assert o["itilen"] == 1 and o["gec"] == k["gec"]


# ---------------------------------------------------------------------------
# Koşul
# ---------------------------------------------------------------------------


def test_kosul_yol_yol():
    lumoda = pd.DataFrame({"gec": [10, 10, 10, 10, 10]}, index=pd.Index(range(5), name="yol"))
    kol = pd.DataFrame({"gec": [10, 9, 10, 12, 10]}, index=pd.Index(range(5), name="yol"))
    k = olcu.kosul(kol, lumoda)
    assert k == olcu.Kosul(tutan_yol=4, gecti=False, asim={3: 2})
    assert olcu.kosul(lumoda, lumoda) == olcu.Kosul(tutan_yol=5, gecti=True, asim={})
    with pytest.raises(ValueError):
        olcu.kosul(kol.iloc[:4], lumoda)


# ---------------------------------------------------------------------------
# Kenar günler (Review Focus 5)
# ---------------------------------------------------------------------------


def test_kenar_gunler(oyuncak):
    # yalnız parsiyelli gün
    gun = PAZARTESILER[1]
    g = girdi.kol_girdisi(oyuncak, [gun])
    k0 = kollar.k0_lumoda(g, Ayar())
    p = k0.copy()
    p[["rota_no", "sira", "cikis_dk", "arac_tipi"]] = [-1, 0, np.nan, sabitler.PARSIYEL]
    assert plan_denetle(p, g) is None
    tl = zaman.plan_tl(p, g)
    assert tl["rota"] == 0 and tl["kiralik_rota"] == 0
    assert tl["parsiyel"] > 0 and tl["toplam"] == tl["parsiyel"]
    assert len(zaman.plan_seferleri(p, g)) == 0
    lum = rota_olc(k0, oyuncak, 0)
    o = olcu.olc_gec(p, oyuncak, 0, lum)
    rotali = lum.durak.teslimat_id.nunique()
    assert o.ozet["rota"] == 0 and o.ozet["itilen"] == rotali == o.ozet["gec"]

    # pencerenin son pazartesisi
    son = PAZARTESILER[2]
    assert son == pd.Timestamp("2025-12-29")
    g = girdi.kol_girdisi(oyuncak, [son])
    k0 = kollar.k0_lumoda(g, Ayar())
    o = olcu.olc_gec(k0, oyuncak, 0, rota_olc(k0, oyuncak, 0))
    assert o.ozet["rota"] > 0 and o.ozet["itilen"] == 0


@pytest.mark.veri
def test_kenar_gun_veride(veri):
    """2025-12-29'da varış yayımlı değildir (`varis_yayimli` False satırlar); ölçüm hata vermez."""
    son = pd.Timestamp("2025-12-29")
    assert son == girdi.pazartesiler(veri)[-1]
    assert not veri.tablolar["teslimat"].query("tarih == @son").varis_yayimli.all()
    g = girdi.kol_girdisi(veri, [son])
    k0 = kollar.k0_lumoda(g, Ayar())
    plan_denetle(k0, g)
    o = olcu.olc_gec(k0, veri, 0, rota_olc(k0, veri, 0))
    assert o.ozet["rota"] > 0 and o.ozet["itilen"] == 0
    assert o.ozet["gec"] == o.ozet["gec_rotali"]

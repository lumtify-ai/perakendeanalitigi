"""Plan denetimi (Review Focus 1): geçersiz plan ölçülmeden önce `GecersizPlan` verir."""

import pandas as pd
import pytest

from oyuncak import PAZARTESILER
from perakende_veri.lojistik import sabitler as ls
from rota_opt import girdi, kollar, sabitler
from rota_opt.ayar import Ayar
from rota_opt.denetim import GecersizPlan, plan_denetle

RS = ["tarih", "rota_no", "sira"]


@pytest.fixture()
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, PAZARTESILER)


@pytest.fixture()
def k0(g):
    return kollar.k0_lumoda(g, Ayar())


def _rota_maskesi(p, tarih, no):
    return (p.tarih == tarih) & (p.rota_no == no)


def _rotalar(p):
    r = p[p.arac_tipi != sabitler.PARSIYEL].sort_values(RS)
    return r.groupby(["tarih", "rota_no"], sort=True)


def _reddeder(p, g, neden):
    with pytest.raises(GecersizPlan) as e:
        plan_denetle(p, g)
    assert set(e.value.nedenler) == {neden}, str(e.value)
    assert neden in str(e.value)
    assert isinstance(e.value, ValueError)
    return str(e.value)


def test_gecerli_plan_gecer(g, k0):
    assert plan_denetle(k0, g) is None
    assert plan_denetle(k0.drop(columns="pay"), g) is None   # pay yoksa 1


def test_plan_denetimi_gecersizi_reddeder(g, k0):
    yuk = g.teslimat.set_index("teslimat_id")
    ust = g.magaza_teslim.set_index("magaza_id").max_arac_tipi
    sira_tip = {"kamyonet": 0, "kamyon": 1, "tir": 2}

    # 1. kapsama: bir teslimat planda yok; bir teslimatın payı yarım; girdide olmayan teslimat
    _reddeder(k0.drop(index=k0.index[0]), g, "kapsama")
    p = k0.copy()
    p.loc[p.index[0], "pay"] = 0.5
    _reddeder(p, g, "kapsama")
    p = pd.concat([k0, k0.iloc[[0]].assign(teslimat_id="T999999")], ignore_index=True)
    _reddeder(p, g, "kapsama")

    # 2. kapasite: dört paleti aşan rota kamyonete
    for (tarih, no), d in _rotalar(k0):
        if d.teslimat_id.map(yuk.palet).mul(d.pay).sum() > 4:
            break
    p = k0.copy()
    p.loc[_rota_maskesi(p, tarih, no), "arac_tipi"] = "kamyonet"
    _reddeder(p, g, "kapasite")

    # 3. tip: mağazaların en küçük üst tipini aşan rota tıra
    for (tarih, no), d in _rotalar(k0):
        if d.teslimat_id.map(yuk.hedef).map(ust).map(sira_tip).min() < sira_tip["tir"]:
            break
    p = k0.copy()
    p.loc[_rota_maskesi(p, tarih, no), "arac_tipi"] = "tir"
    _reddeder(p, g, "tip")

    # 4. kalkış: depo hazır olmadan
    (tarih, no), _ = next(iter(_rotalar(k0)))
    p = k0.copy()
    p.loc[_rota_maskesi(p, tarih, no) & (p.sira == 1), "cikis_dk"] = ls.DEPO_HAZIR_DK - 1
    _reddeder(p, g, "cikis")
    p = k0.copy()
    p.loc[_rota_maskesi(p, tarih, no), "cikis_dk"] = float("nan")
    _reddeder(p, g, "cikis")

    # 5. kaynak: rota ya da parsiyel satır DEPO dışından
    p = k0.copy()
    p.loc[_rota_maskesi(p, tarih, no), "kaynak"] = "M001"
    _reddeder(p, g, "kaynak")
    p = k0.copy()
    p.loc[p.index[p.arac_tipi == sabitler.PARSIYEL][0], "kaynak"] = "M001"
    _reddeder(p, g, "kaynak")

    # 6. tek tip: rotanın ikinci durağı başka tipte (ilk durağın tipi kapasiteyi taşır)
    for (tarih, no), d in _rotalar(k0):
        if len(d) > 1:
            break
    p = k0.copy()
    ikinci = p.index[_rota_maskesi(p, tarih, no) & (p.sira == 2)]
    p.loc[ikinci, "arac_tipi"] = "kamyonet" if d.arac_tipi.iloc[0] != "kamyonet" else "kamyon"
    _reddeder(p, g, "tek_tip")


def test_mesaj_ilk_bes_rotayi_tasir(g, k0):
    p = k0.copy()
    p.loc[p.arac_tipi != sabitler.PARSIYEL, "cikis_dk"] = ls.DEPO_HAZIR_DK - 1
    n = _rotalar(k0).ngroups
    assert n > 5
    m = _reddeder(p, g, "cikis")
    assert f"{n} rota" in m
    anahtarlar = [f"{t.date()}/{r}" for t, r in _rotalar(k0).groups]
    assert sum(a in m for a in anahtarlar) == 5


def test_birden_cok_neden_birlikte(g, k0):
    p = k0.copy()
    p.loc[p.index[p.arac_tipi == sabitler.PARSIYEL][0], "kaynak"] = "M001"
    p = p.drop(index=p.index[-1])
    with pytest.raises(GecersizPlan) as e:
        plan_denetle(p, g)
    assert {"kaynak", "kapsama"} <= set(e.value.nedenler)

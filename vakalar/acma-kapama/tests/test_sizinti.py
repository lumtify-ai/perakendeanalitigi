"""Kararlar yalnız açık alanları okur: gizli alana dokununca patlayan vekil dünyada aynı kararı verirler."""

import dataclasses

import numpy as np
import pytest
from acma_kapama import acilis, doluluk, kapanis, kontrol, teslim
from acma_kapama import sabitler as sb
from acma_kapama import simulasyon as sim
from perakende_veri.v4.motor import dongu
from yardimci import gorunum

YOL = dongu.yolda_gun

GIZLI = ("lam", "gizli", "esneklik", "sapma", "ilk_siparis", "gercek", "ilk_alim")


class Vekil:
    def __init__(self, w):
        object.__setattr__(self, "_w", w)

    def __getattr__(self, ad):
        if ad.startswith(GIZLI):
            raise AssertionError(f"gizli alan okundu: {ad}")
        return getattr(self._w, ad)


def _ayni(a, b):
    if hasattr(a, "adet"):
        for s in ("kaynak", "hedef", "sku", "adet"):
            np.testing.assert_array_equal(getattr(a, s), getattr(b, s))
    else:
        np.testing.assert_array_equal(a, b)


def test_vekil_gizliyi_yakalar(w):
    with pytest.raises(AssertionError):
        Vekil(w).lam


@pytest.mark.parametrize("magaza", ["M037", "M006"])
def test_kararlar_gizli_okumaz(w, magaza):
    g, m = gorunum(w, magaza)
    v = dataclasses.replace(g, dunya=Vekil(w))
    if sb.OLAYLAR[magaza].tur == "acilis":
        r = acilis.Rezerv(m, sim.karar_gunu(w, sb.OLAYLAR[magaza]))
        for p in (acilis.BenzerDepo(), acilis.Kural(rota_esigi=5), acilis.Opt(), kontrol.SezonlukKural(),
                  kontrol.DegerliAcilis(), doluluk.DoluluklaSinirli(28), teslim.Teslim(acilis.Kural(rota_esigi=5)), r):
            _ayni(p(g, m), p(v, m))
            dongu.yolda_gun = YOL          # Teslim'in bekletmesi motorsuz çağrıda yerinde kalır
        _ayni(r.replenishment(g), r.replenishment(v))
    else:
        for p in (kapanis.Dagit(rota_esigi=5), kapanis.DagitOpt(), kontrol.DegerliDagit()):
            _ayni(p(g, m), p(v, m))
        for kip in ("kes", "azalt"):
            r = kapanis.Replenishment(kip, m)
            _ayni(r(g), r(v))

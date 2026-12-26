"""Karar anının `Gorunum`'unu yakalamak: motor o güne kadar Lumoda ile koşar."""

import copy
import dataclasses

from acma_kapama import sabitler as sb
from acma_kapama import simulasyon as sim
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.politika import Politikalar


class _Dur(Exception):
    pass


def gorunum(w, magaza: str, gun: int | None = None):
    """`magaza`nın açılış/kapanış karar anındaki (`gun` verilirse o pazartesinin replenishment anındaki) görünüm."""
    m = sim.magaza_indisi(w, magaza)
    yuva = sb.OLAYLAR[magaza].tur if gun is None else "replenishment"
    lumoda = getattr(Politikalar(), yuva)
    tutulan = []

    def yakala(g, *mm):
        if (gun is None and mm == (m,)) or g.gun == gun:
            alan = {f.name: getattr(g, f.name) for f in dataclasses.fields(g)}
            tutulan.append(type(g)(**{a: (v if a == "dunya" else copy.deepcopy(v)) for a, v in alan.items()}))
            raise _Dur
        return lumoda(g, *mm)

    try:
        simule_et(w, Politikalar(**{yuva: yakala}))
    except _Dur:
        pass
    return tutulan[0], m


def degistir(g, **alan):
    return dataclasses.replace(g, **alan)

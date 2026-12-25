"""Ortak fikstürler: oyuncak ağ (hızlı) ve yayımlanan katmanın 2023'ü (`-m veri`)."""

import dataclasses

import pandas as pd
import pytest

from oyuncak import oyuncak_veri


@pytest.fixture(scope="session")
def oyuncak():
    return oyuncak_veri()


@pytest.fixture(scope="session")
def tam():
    """Yayımlanan katman, teslimatlar 2023 sonunda kesik: hiçbir test manşet dönemini göremez."""
    from ag_opt import girdi
    from ag_opt import sabitler as s
    veri = girdi.oku()
    t = veri.tablolar["teslimat"]
    t = t[t.tarih <= pd.Timestamp(s.KAL[1])].reset_index(drop=True)
    return dataclasses.replace(veri, tablolar=veri.tablolar | {"teslimat": t})

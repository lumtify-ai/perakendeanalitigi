"""Ortak fikstürler: KÜÇÜK v4 dünyası ve geçici önbellekte vakanın KÜÇÜK koşuları.

KÜÇÜK dünya (20 mağaza + ONL, 357 option): tam pencere koşusu ~6–7 sn. Oturumda bir kez: yol 0 Lumoda
koşusu (`carpan=None`) ve tek bir AW24 Collection option'ını kesen koşu (`carpan={o: 0}`). Kesilen
option Lumoda koşusunda en çok satan AW24 Collection option'ıdır: kesmenin sınadığı mal gerçekten
satılan maldır.
"""

import numpy as np
import pytest
from allocation import motor

from rasyonalizasyon import simulasyon

KUCUK = {"olcek": "kucuk"}
KESME_SEZONU = "AW24"


@pytest.fixture(scope="session")
def w():
    return motor.dunya("kucuk")


@pytest.fixture(scope="session")
def onbellek(tmp_path_factory):
    return tmp_path_factory.mktemp("kosular")


@pytest.fixture(scope="session")
def lumoda(onbellek):
    return simulasyon.kos("lumoda", yol=0, carpan=None, parametreler={}, onbellek=onbellek, **KUCUK)


@pytest.fixture(scope="session")
def kesilen(w, lumoda) -> tuple[int, str]:
    """(option indisi, option_id): Lumoda koşusunda en çok satan AW24 Collection option'ı."""
    opt = w.optionlar
    aday = np.flatnonzero(((opt["sezon_kodu"] == KESME_SEZONU) & (opt["line"] == "Collection")).to_numpy())
    assert aday.size > 0
    sku_opt = w.urunler.set_index("urun_id")["option_id"]
    satis = lumoda.tablo("satis", ["urun_id", "adet"])
    adet = satis.assign(option_id=satis["urun_id"].astype(str).map(sku_opt)).groupby("option_id")["adet"].sum()
    ids = opt["option_id"].astype(str).to_numpy()
    o = int(aday[np.argmax([adet.get(ids[i], 0) for i in aday])])
    assert adet.get(ids[o], 0) > 0 and w.ilk_alim[o] > 0
    return o, ids[o]


@pytest.fixture(scope="session")
def kes(kesilen, onbellek):
    """Tek option'ı (çarpan 0) kesen yol 0 koşusu."""
    return simulasyon.kos("kes_tek", yol=0, carpan={kesilen[1]: 0.0}, parametreler={"sezon": KESME_SEZONU},
                          onbellek=onbellek, **KUCUK)

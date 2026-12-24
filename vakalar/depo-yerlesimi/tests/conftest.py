"""Ortak fikstürler: oyuncak depo (hızlı) ve yayımlanan yerleşim tablosu (`-m veri`)."""

import pandas as pd
import pytest

from oyuncak import oyuncak_veri


@pytest.fixture(scope="session")
def oyuncak():
    return oyuncak_veri()


@pytest.fixture(scope="session")
def yayimlanan_yerlesim() -> pd.DataFrame:
    """Yayımlanan `yerlesim`. Yalnız `veri` işaretli testler ister."""
    from perakende_veri.lojistik.sabitler import CIKTI_DIZINI
    return pd.read_parquet(CIKTI_DIZINI / "parquet" / "yerlesim.parquet")

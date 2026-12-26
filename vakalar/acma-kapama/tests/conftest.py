"""KÜÇÜK v4 dünyası (20 mağaza + ONL) ve yol 0 taban koşusu, oturumda bir kez."""

import pytest
from acma_kapama import simulasyon as sim


@pytest.fixture(scope="session")
def w():
    return sim.dunya("kucuk")


@pytest.fixture(scope="session")
def kok(tmp_path_factory):
    return tmp_path_factory.mktemp("kosular")


@pytest.fixture(scope="session")
def taban(kok):
    return sim.taban(0, "kucuk", kok)

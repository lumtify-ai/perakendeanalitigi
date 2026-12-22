"""Kalibrasyon: ızgaralar, seçim kuralı ve seçimin manşeti görememesi."""

from itertools import product

import pytest

from toplama_opt import kollar
from toplama_opt import sabitler as s
from toplama_opt.ayar import Ayar


def test_izgaralar():
    """Kalibrasyondan önce yazılan ızgaralar (Görev 7, R10); sonuçtan sonra değişmez."""
    izgara = {ad: kol.izgara() for ad, kol in kollar.KOLLAR.items()}
    assert izgara["K0"] == izgara["K1"] == [Ayar()]
    assert izgara["K2"] == [Ayar(n=n) for n in (2, 3, 5, 8, 10, 15, 20)]
    assert izgara["K3"] == [Ayar(dalga_dk=d) for d in (15, 30, 60, 120)]
    assert izgara["K4"] == [Ayar(dalga_dk=d, son_dk=son, aksam_dalga_dk=a, aksam_ertele=e) for d, son, a, e in
                            product((15, 30, 60), (15, 30, 45, 60), (120, 360), (False, True))]
    assert len({a.kimlik for a in izgara["K4"]}) == 48
    assert s.SINIR_IZGARA == (5, 10, 15, 20) and s.YEREL_TUR == 10

"""`rasyonalizasyon.kural`: plan adedinde en alttaki ⌊n × derinlik⌋ option kesilir (çarpan 0), eşitlikte
`option_id` sırası; kalanlar haritaya girmez."""

import pandas as pd
import pytest

from rasyonalizasyon import kural
from rasyonalizasyon.sabitler import DERINLIK_TARAMASI, KURAL_DERINLIK


def _adaylar(planlar: dict[str, int]) -> pd.DataFrame:
    return pd.DataFrame({"option_id": list(planlar), "alt_kategori": "Kazak", "fiyat_segmenti": "orta",
                         "plan_adet": list(planlar.values())})


def test_kural_derinlik_ve_esitlik():
    # plan sırası: O7 (10), O2 = O5 (20, eşit), O9 (30), ...; derinlik 0,3 × 10 = 3 → O7, O2, O5
    a = _adaylar({"O9": 30, "O5": 20, "O1": 90, "O2": 20, "O7": 10, "O3": 40, "O4": 50, "O6": 60,
                  "O8": 70, "O0": 80})
    assert kural.kes(a, 0.3) == {"O7": 0.0, "O2": 0.0, "O5": 0.0}
    # eşitliğin öbür yanı: derinlik 0,2 → iki option; O2 ile O5 eşit, option_id sırası O2'yi seçer
    assert kural.kes(a, 0.2) == {"O7": 0.0, "O2": 0.0}
    # satır sırası sonucu değiştirmez
    assert kural.kes(a.sample(frac=1, random_state=3), 0.2) == {"O7": 0.0, "O2": 0.0}
    assert kural.kes(a, 0.05) == {}                     # ⌊10 × 0,05⌋ = 0
    assert all(isinstance(k, str) and v == 0.0 for k, v in kural.kes(a, 0.5).items())


def test_kural_210un_yuzde10u_21():
    a = _adaylar({f"O{i:03d}": 1000 - i for i in range(210)})
    kesilen = kural.kes(a)
    assert KURAL_DERINLIK == 0.10 and len(kesilen) == 21
    assert set(kesilen) == {f"O{i:03d}" for i in range(189, 210)}      # en küçük 21 plan
    assert [len(kural.kes(a, d)) for d in DERINLIK_TARAMASI] == [10, 21, 42]


def test_kural_derinlik_araligi():
    a = _adaylar({"O1": 1, "O2": 2})
    for d in (-0.1, 1.5, float("nan")):
        with pytest.raises(ValueError):
            kural.kes(a, d)

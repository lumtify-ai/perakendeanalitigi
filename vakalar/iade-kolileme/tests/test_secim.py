"""Seçim ve berabere kuralı (spec §3), elle kurulan ölçülerle."""

import pytest

from iade_opt import olcu, secim
from iade_opt import sabitler as s


def _olcum(saat=1000.0, koli=0, ayirma_adet=0, arama_adet=0, durak=0, acik=1.0, rezerv=False):
    """`saat`: 10 ve 10 saniyede toplam. Verilen koli, adet ve durak saatin içindedir; duyarlılıkta oynayan onlardır."""
    sabit = saat - (koli * 45 + (ayirma_adet + arama_adet) * 10) / 3600
    return olcu.Olcum(isleme_saat=sabit, kapama_saat=koli * 45 / 3600, yurume_saat=0.0, adet=1000, ayirma_adet=ayirma_adet,
                      arama_adet=arama_adet, koli=koli, tur=1, durak=durak, km=0.0, rezerv=rezerv, koli_tl=0.0, doluluk=0.9,
                      kg_medyan=1.0, kg_p95=2.0, acik_koli_ort=1.0, acik_koli_adet_ort=acik, acik_koli_ust=int(acik), bekleyen_adet=0,
                      kapasite_ihlali=None, haftalik={}, yillik={})


def test_k_sec_esitlikte_kucuk():
    t = {2: 110.0, 4: 100.0 + 1e-12, 8: 100.0, 12: 105.0, 16: 100.0}
    assert secim.k_sec(t) == 4  # fark kayan nokta gürültüsü: eşit sayılır
    assert secim.k_sec(dict(reversed(t.items()))) == 4
    assert secim.k_sec(t | {8: 99.0}) == 8


def test_k_sec_yalniz_izgarayi_gorur():
    """Duyarlılık değerleri seçime girmez; ızgaranın eksik değeri sessizce geçilmez."""
    t = dict.fromkeys(s.K_IZGARA, 100.0)
    assert secim.k_sec(t | {12: 90.0, 24: 1.0, 32: 1.0}) == 12
    with pytest.raises(KeyError):
        secim.k_sec({2: 100.0, 4: 90.0})


def test_kol_sec():
    t = {"I0": 1.0, "I1": 90.0, "I2": 80.0, "I3": 70.0, "I4": 70.0, "I4_gun": 5.0}
    assert secim.kol_sec(t) == "I3"  # eşitlikte önceki basamak; İ0 ve kontrol kolları aday değil
    assert secim.kol_sec(t | {"I4": 69.9}) == "I4"
    assert secim.kol_sec(t | {"I1": 60.0}) == "I1"
    with pytest.raises(KeyError):
        secim.kol_sec({"I1": 90.0, "I2": 80.0})


def test_berabere_iki_neden():
    acik_ara = {"I2": _olcum(1000), "I3": _olcum(900), "I4": _olcum(800)}
    assert secim.berabere(acik_ara) == (False, [])
    # en iyi ikinin farkı toplamın %2'sinden az: 800'e 815
    assert secim.berabere(acik_ara | {"I3": _olcum(815)}) == (True, [secim.PAY_NEDENI])
    # tam %2 berabere değildir
    assert secim.berabere(acik_ara | {"I3": _olcum(816)}) == (False, [])
    # sırayı bozan duyarlılık, fark büyükken de: İ4'ün göz durağı çok
    assert secim.berabere(acik_ara | {"I4": _olcum(800, durak=40_000)}) == (True, ["göz durağı 10 sn"])
    # sıra üçünündür: kazanan değişmeden ikinci ile üçüncünün yer değiştirmesi de bozar
    assert secim.berabere(acik_ara | {"I2": _olcum(910), "I3": _olcum(900, durak=7_200)}) == (True, ["göz durağı 10 sn"])


@pytest.mark.parametrize("ad, i4", [
    ("artan ayırma", dict(ayirma_adet=36_000, acik=30.0)),  # 3 + 0,5 × 30 = 18 sn: 80 saat fazlası
    ("kapama 15 sn", dict(koli=0)),
    ("göz durağı 10 sn", dict(durak=30_000)),
])
def test_her_duyarlilik_kendi_adiyla(ad, i4):
    """Öbür kollar değişmezken yalnız o duyarlılık sırayı bozar."""
    ucu = {"I2": _olcum(1000), "I3": _olcum(850, koli=8_000 if ad == "kapama 15 sn" else 0), "I4": _olcum(800, **i4)}
    assert secim.berabere(ucu) == (True, [ad])


def test_duyarliliklar_acik_koliyi_okur():
    """Artan ayırma K'yı değil gerçekten açık koliyi, adet başına sayar; 12 açık kolide 9 saniyedir."""
    o = _olcum(1000, ayirma_adet=3600, acik=12.0)
    d = secim.duyarliliklar({"I2": _olcum(1000), "I4": o})
    assert secim.artan_ayirma_sn(o) == 9.0
    assert list(d) == ["artan ayırma", "kapama 15 sn", "göz durağı 10 sn"]
    assert d["artan ayırma"] == {"I2": pytest.approx(1000), "I4": pytest.approx(999)}


def test_rezerve_giden_kapamadan_etkilenmez():
    d = secim.duyarliliklar({"I0": _olcum(1000, koli=3600, rezerv=True), "I2": _olcum(1000, koli=3600)})
    assert d["kapama 15 sn"] == {"I0": pytest.approx(1000), "I2": pytest.approx(970)}

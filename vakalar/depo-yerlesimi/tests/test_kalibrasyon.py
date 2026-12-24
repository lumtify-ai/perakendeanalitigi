"""Kalibrasyon: seçim kuralı ve seçimin manşeti görememesi."""

import ast
from pathlib import Path

import pandas as pd
import pytest
from sahte_kosu import KISA, kisa_izgara, kur, uzun_veri  # noqa: F401  (fikstürler)

from yerlesim_opt import kalibrasyon, kosucu
from yerlesim_opt import sabitler as s
from yerlesim_opt.kollar import YerlesimAyari


def _tablo(satirlar, y0=(10, 100)):
    """satirlar: (toplama saati, taşıma saati, geç mağaza, geç online)."""
    ad = ("toplama_saat", "tasima_saat", "gec_magaza", "gec_online")
    return kalibrasyon.tablo([(YerlesimAyari(i / 10), dict(zip(ad, x))) for i, x in enumerate(satirlar)],
                             dict(zip(ad, (1000.0, 50.0, *y0))))


def test_secim_kosul_tutan():
    """İki geç sayısı da Y0'ı aşmayanlardan toplam saati en az olan; taşıma toplama eklenir, sınır dahil, iki sayı ayrı."""
    t = _tablo([(900, 50, 10, 100), (800, 200, 0, 0), (700, 0, 11, 0), (600, 0, 0, 101), (940, 9, 1, 1)])
    assert t.saat.tolist() == [950, 1000, 700, 600, 949] and t.gecti.tolist() == [True, True, False, False, True]
    assert kalibrasyon.secim(t) == (4, True)


def test_secim_kosul_tutmazsa():
    """Koşulu tutan yoksa iki oranın büyüğü en az olan; saate bakılmaz."""
    t = _tablo([(500, 0, 5, 120), (900, 0, 11, 110), (400, 0, 20, 90), (950, 0, 11, 109)])
    assert t[["oran_magaza", "oran_online"]].max(axis=1).tolist() == pytest.approx([1.2, 1.1, 2, 1.1])
    assert kalibrasyon.secim(t) == (1, False)


def test_secim_esitlikte_izgarada_once_gelen():
    assert kalibrasyon.secim(_tablo([(900, 0, 11, 0), (800, 50, 0, 0), (850, 0, 0, 0)])) == (1, True)
    assert kalibrasyon.secim(_tablo([(900, 0, 12, 0), (800, 0, 11, 0), (700, 0, 11, 0)])) == (1, False)


def test_secim_y0da_gec_yoksa():
    """Y0'ın hiç geçi yoksa koşul sıfır geç ister; sıfıra bölünmez."""
    assert kalibrasyon.secim(_tablo([(70, 0, 1, 5), (90, 0, 0, 5), (80, 0, 0, 9)], (0, 10))) == (2, True)
    assert kalibrasyon.secim(_tablo([(70, 0, 1, 5), (60, 0, 2, 5)], (0, 10))) == (0, False)


def test_kenarda():
    """Seçilen değer ızgaranın ilk ya da son elemanıysa rapora yazılır."""
    assert [kalibrasyon.kenarda(x, s.P_IZGARA) for x in s.P_IZGARA] == [True, False, False, True]


def test_kalibrasyon_manseti_goremez(uzun_veri, kisa_izgara, tmp_path):  # noqa: F811
    """Seçen modül ölçümü, yolu ve pencereyi bilen hiçbir şeyi içe aktarmaz. `arama` ve `kalibre` blokları kalibrasyonun
    son gününden sonraki tek emri okumaz, yalnız yol 0'ı ölçer, manşet penceresinde yerleşim de kurmaz."""
    agac = ast.parse(Path(kalibrasyon.__file__).read_text(encoding="utf-8"))
    ithal = {d.module or "" for d in ast.walk(agac) if isinstance(d, ast.ImportFrom)}
    ithal |= {a.name for d in ast.walk(agac) if isinstance(d, ast.Import) for a in d.names}
    assert ithal <= {"__future__", "collections.abc", "dataclasses", "numpy", "pandas", "toplama_opt.kalibrasyon", "kollar"}

    k = kur(uzun_veri, tmp_path)
    kosucu.blok_arama(k)
    kosucu.blok_kalibre(k)
    assert k.istenen and max(bit for _, bit in k.istenen) == pd.Timestamp(KISA["kal"][1])
    olcumler = [y for y in tmp_path.glob("olcum/*/*/*/*.json") if y.name != "satirlar.json"]
    assert olcumler and all(set(k._olcum(y)["kirilim"]) == {"0"} for y in olcumler)
    for klasor in ("olcum", "yerlesim", "baglam"):
        assert (tmp_path / klasor).exists() and not list(tmp_path.glob(f"{klasor}/*/manset*"))

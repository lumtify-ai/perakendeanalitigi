"""Kalibrasyon: ızgaralar, seçim kuralı ve seçimin manşeti görememesi."""

import ast
import dataclasses
import json
from itertools import product
from pathlib import Path

import pandas as pd
import pytest
from oyuncak import PENCERE

from toplama_opt import girdi, kalibrasyon, kollar, kosucu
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


def test_en_cok_varsayilani_ve_siniri():
    assert Ayar().en_cok == s.EN_COK_SIPARIS == 20
    for en_cok in (0, 21):
        with pytest.raises(ValueError, match="en_cok"):
            Ayar(en_cok=en_cok)


@pytest.mark.parametrize("ad, ayar", [("K2", Ayar(n=8)), ("K3", Ayar()), ("K4", Ayar(son_dk=30, aksam_ertele=True)),
                                      ("K5", Ayar(son_dk=30, yerel_tur=3))])
def test_siparis_siniri(oyuncak, ad, ayar):
    """`en_cok` grubu sınırlar; varsayılanı bugünkü planı verir, küçüğü daha çok tur açar."""
    g = girdi.kol_girdisi(oyuncak, *PENCERE)

    def boylar(en_cok):
        p = kollar.KOLLAR[ad].planla(g, dataclasses.replace(ayar, en_cok=en_cok))
        return p.groupby(["tarih", "tur_no"]).emir_id.nunique()

    b = {n: boylar(n) for n in (3, 20)}
    assert b[3].max() == 3 < b[20].max() and len(b[3]) > len(b[20])


# --- Seçim -----------------------------------------------------------------------------
def _tablo(satirlar, lumoda):
    """satirlar: (saat, geç mağaza, geç online[, mesai dışı saat]); lumoda: (geç mağaza, geç online[, mesai dışı saat])."""
    def ozet(gec_magaza, gec_online, mesai=0.0):
        return {"kesimi_kacan_magaza": gec_magaza, "kesimi_kacan_online": gec_online, "mesai_sonrasi_saat": mesai}
    return kalibrasyon.tablo([(Ayar(n=i + 1), ozet(*x) | {"toplayici_saat": saat}) for i, (saat, *x) in enumerate(satirlar)], ozet(*lumoda))


def test_secim_pay():
    """İki geç sayısı da Lumoda'nınkinin en çok %80'i olanlardan saati en az olan; sınır dahil, iki sayı ayrı."""
    t = _tablo([(90, 0, 81), (95, 8, 80), (80, 9, 10), (99, 0, 0), (70, 10, 100)], (10, 100))
    assert kalibrasyon.secim(t) == (1, True, False)
    assert t.oran_magaza.tolist() == [0, .8, .9, 0, 1] and t.oran_online.tolist() == [.81, .8, .1, 0, 1]


def test_secim_pay_tutmazsa():
    """Pay hiçbir ayarda tutmazsa iki oranın büyüğü en az olan; eşitlikte az saatli."""
    t = _tablo([(70, 10, 95), (60, 20, 10), (75, 9, 85), (72, 2, 90), (90, 9, 70)], (10, 100))
    assert kalibrasyon.secim(t) == (3, False, False)  # büyük oranlar 1; 2; .9; .9; .9
    assert kalibrasyon.secim(t.iloc[:2]) == (0, False, False)


def test_secim_lumodada_gec_yoksa():
    """Lumoda'nın hiç geçi yoksa pay sıfır geç ister; sıfıra bölünmez."""
    assert kalibrasyon.secim(_tablo([(70, 1, 5), (90, 0, 5), (80, 0, 9)], (0, 10))) == (1, True, False)
    assert kalibrasyon.secim(_tablo([(70, 1, 5), (60, 2, 5)], (0, 10))) == (1, False, False)


def test_secim_mesai_suzgeci():
    """Mesai dışı saati Lumoda'nınkini aşmayan ayar varsa yalnız onlar aday: daha az saatli ama taşan ayar elenir.
    Sınır dahil."""
    t = _tablo([(70, 0, 10, 5.1), (80, 0, 10, 5.0), (90, 0, 10, 0.0)], (10, 100, 5.0))
    assert t.mesai_saat.tolist() == [5.1, 5.0, 0.0] and t.mesai_asiyor.tolist() == [True, False, False]
    assert kalibrasyon.secim(t) == (1, True, False)


def test_secim_mesaiyi_hepsi_asarsa():
    """Aşmayan ayar yoksa hepsi adaydır ve seçim işaretlenir; %80 kuralı aynen sürer."""
    t = _tablo([(70, 0, 90, 9.0), (80, 0, 80, 7.0), (90, 0, 10, 6.0)], (10, 100, 5.0))
    assert kalibrasyon.secim(t) == (1, True, True)


def test_secim_mesai_ve_pay_birlikte():
    """Süzgeçten geçenlerde pay tutmuyorsa düşme yolu yalnız onların içinde işler: taşan ayar payı tutsa da giremez."""
    t = _tablo([(70, 0, 50, 9.0), (80, 0, 95, 5.0), (85, 0, 90, 5.0), (75, 0, 85, 6.0)], (10, 100, 5.0))
    assert kalibrasyon.secim(t) == (2, False, False)
    t = _tablo([(70, 0, 95, 9.0), (80, 0, 90, 8.0)], (10, 100, 5.0))
    assert kalibrasyon.secim(t) == (1, False, True)


def test_kalibrasyon_manseti_goremez(oyuncak, tmp_path):
    """Seçen modül ölçümü ve yol alan hiçbir şeyi içe aktarmaz; kalibre bloğu yalnız kalibrasyon penceresinin
    tablolarını okur ve yalnız yol 0'ı ölçer."""
    agac = ast.parse(Path(kalibrasyon.__file__).read_text(encoding="utf-8"))
    adlar = {a.name for d in ast.walk(agac) if isinstance(d, (ast.Import, ast.ImportFrom)) for a in d.names}
    modul = {d.module for d in ast.walk(agac) if isinstance(d, ast.ImportFrom)}
    assert adlar | modul <= {"annotations", "Sequence", "Mapping", "NamedTuple", "typing", "Ayar", "GEC_PAYI", "np", "numpy", "pd", "pandas", "dataclasses",
                             "__future__", "collections.abc", "ayar", "sabitler"}

    istenen = []

    def oku(bas, bit):
        istenen.append((bas, bit))
        return oyuncak

    k = kosucu.Kosucu(tmp_path, isci=0, oku=oku, yayim=None, veri_kimligi="x",
                      pencereler={"kal": ("2023-03-04", "2023-03-05"), "manset": ("2023-03-06", "2023-03-07")})
    kosucu.blok_kalibre(k)
    assert istenen and max(bit for _, bit in istenen) == pd.Timestamp("2023-03-05")
    dosyalar = [json.loads(y.read_text(encoding="utf-8")) for y in tmp_path.glob("olcum/*/kal/*/*.json")]
    assert len(dosyalar) == 2 + 7 + 4 + 48 + 1 and {tuple(d["olcum"]) for d in dosyalar} == {("0|10.0",)}
    assert not list(tmp_path.glob("olcum/*/manset"))
    kal = k.kalibrasyon()
    assert {ad: len(x["tablo"]) for ad, x in kal["kollar"].items()} == {"K2": 7, "K3": 4, "K4": 48, "K5": 1}
    for x in kal["kollar"].values():
        r = x["tablo"][x["konum"]]
        assert x["mesai_asiyor"] == r["mesai_asiyor"] == (r["mesai_saat"] > kal["lumoda"]["mesai_sonrasi_saat"])
    a = k.ayarlar()
    assert a["K5"] == dataclasses.replace(a["K4"], yerel_tur=10) and a["K0"] == a["K1"] == Ayar()

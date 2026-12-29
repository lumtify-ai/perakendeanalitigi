"""Kollar elle örnekte; tahmin modülleri hakemi görmez; karar gününden sonrası tahmini değiştirmez."""

import ast
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from talep_tahmini import sabitler as sb
from talep_tahmini import tahmin

PAKET = Path(tahmin.__file__).parent


def bilgi():
    g = pd.DataFrame({"option_id": list("abcd"), "sezon": ["SS23", "SS23", "AW23", "AW23"], "alt": ["Etek", "Mont", "Etek", "Mont"],
                      "satis": [80.0, 100, 90, 200], "iade": [10.0, 0, 5, 20], "talep": [120.0, 110, 100, 260], "ilk": [93.0, 93, 93, 186]})
    return tahmin.Bilgi("AW24", "2024-01-15", g, pd.Series({"Etek": 186.0, "Mont": 93.0}), pd.DataFrame(), 1.10, True)


def test_kollar_elle():
    b = bilgi()
    assert tahmin.alim("lumoda", b).tolist() == pytest.approx([186, 93])
    assert tahmin.alim("gecen_satis", b).tolist() == pytest.approx([85, 180])          # geçen yılın aynı sezonu, iade düşülmüş
    assert tahmin.alim("gecen_buyume", b).tolist() == pytest.approx([93.5, 198])
    assert tahmin.alim("temiz", b).tolist() == pytest.approx([0.93 * 110, 0.93 * 286])
    s = 590 / 500                                                                       # geri kurulan talep ÷ planın ima ettiği
    assert tahmin.alim("sapma", b).tolist() == pytest.approx([186 * s, 93 * s])
    assert tahmin.alim("sapma_kategori", b).tolist() == pytest.approx([186 * 220 / 200, 93 * 370 / 300])
    assert tahmin.alim("x110", b).tolist() == pytest.approx([204.6, 102.3])
    g = pd.Series({"Etek": 200.0, "Mont": 200.0})
    assert tahmin.alim("kahin", b, g).tolist() == pytest.approx([186, 186])
    assert tahmin.alim("kahin_toplam", b, g).sum() == pytest.approx(372)


@pytest.mark.parametrize("modul", ["veri", "talep", "aylik", "tahmin"])
def test_tahmin_modulleri_hakemi_ve_ureteci_gormez(modul):
    a = ast.parse((PAKET / f"{modul}.py").read_text(encoding="utf-8"))
    ad = {n.name for x in ast.walk(a) if isinstance(x, ast.Import) for n in x.names}
    ad |= {f"{x.module}.{n.name}" for x in ast.walk(a) if isinstance(x, ast.ImportFrom) for n in x.names}
    assert not [x for x in ad if "hakem" in x or "perakende_veri" in x]


@pytest.mark.veri
def test_karardan_sonraki_kayit_tahmini_degistirmez():
    """Karar gününden sonraki satış, stok ve depo kaydı on katına çıkar; hiçbir kol oynamaz."""
    from talep_tahmini import veri
    con = veri.baglan()
    T = sb.KARAR["AW24"]
    once = tahmin.ogren(con, "AW24")
    con.execute(f"CREATE TEMP TABLE satis AS SELECT * REPLACE (CASE WHEN tarih >= DATE '{T}' THEN adet * 10 ELSE adet END AS adet) FROM satis")
    con.execute(f"CREATE TEMP TABLE stok AS SELECT * REPLACE (CASE WHEN tarih >= DATE '{T}' THEN 0 ELSE stoklu_gun END AS stoklu_gun) FROM stok")
    con.execute(f"CREATE TEMP TABLE depo_stok AS SELECT * REPLACE (CASE WHEN tarih >= DATE '{T}' THEN 0 ELSE adet END AS adet) FROM depo_stok")
    sonra = tahmin.ogren(con, "AW24")
    assert con.execute(f"SELECT MAX(adet) FROM satis WHERE tarih >= DATE '{T}'").fetchone()[0] >= 10
    for kol in tahmin.YONTEMLER:
        assert np.allclose(tahmin.alim(kol, once), tahmin.alim(kol, sonra)), kol


def test_carpan_bir_iken_dunya_ayni():
    from perakende_veri.v4.dunya import dunya_kur
    from perakende_veri.v4.magaza import Olcek
    w = dunya_kur(Olcek.KUCUK)
    v = dunya_kur(Olcek.KUCUK, ilk_alim_carpani={o: 1.0 for o in w.optionlar["option_id"]})
    for a, b in zip(w.ilk_siparisler, v.ilk_siparisler):
        assert a["option"] == b["option"] and a["gerceklesen_gun"] == b["gerceklesen_gun"] and np.array_equal(a["adetler"], b["adetler"])

"""Kararı veren modüller üreteci ve hakemi içe aktarmaz: gizli alanlara giden yol yalnız simulasyon ve hakemdir."""

import ast
from pathlib import Path

import pytest

PAKET = Path(__file__).resolve().parents[1] / "kampanya_plani"


@pytest.mark.parametrize("modul", ["veri", "esneklik", "esik", "plan"])
def test_karar_modulleri_ureteci_ve_hakemi_gormez(modul):
    a = ast.parse((PAKET / f"{modul}.py").read_text(encoding="utf-8"))
    ad = {n.name for x in ast.walk(a) if isinstance(x, ast.Import) for n in x.names}
    ad |= {f"{x.module}.{n.name}" for x in ast.walk(a) if isinstance(x, ast.ImportFrom) for n in x.names}
    assert not [x for x in ad if "hakem" in x or "perakende_veri" in x or "simulasyon" in x]

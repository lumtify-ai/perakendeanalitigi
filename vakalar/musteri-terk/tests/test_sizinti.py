"""Yöntem ve liste modülleri hakemi içe aktarmaz; hakem dosyası yokken de çalışır."""

import subprocess
import sys


def test_yontemler_hakemi_gormez():
    kod = ("import sys, musteri_terk.veri, musteri_terk.pareto, musteri_terk.yontemler, musteri_terk.listeler;"
           "print([m for m in sys.modules if 'hakem' in m or m.startswith('perakende_veri')])")
    assert subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True, check=True).stdout.strip() == "[]"


def test_ozellikler_sonuc_tasimaz():
    from musteri_terk.veri import OZELLIK
    from musteri_terk.yontemler import SADE
    assert not {o for o in (*OZELLIK, *SADE) if "sonra" in o or o in ("gelmedi", "no", "birakti")}

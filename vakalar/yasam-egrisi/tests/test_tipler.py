"""`tipler.py` hafif kalır: import grafiği motoru ve gizli gerçeği çekmez (Ruling B6)."""

import subprocess
import sys

KOD = """
import sys
import yasam_egrisi.tipler
kotu = [m for m in sys.modules if m == 'markdown.oyun' or m.split('.')[0] == 'perakende_veri']
print(','.join(kotu))
"""


def test_tipler_motoru_cekmez():
    r = subprocess.run([sys.executable, "-c", KOD], capture_output=True, text=True, check=True)
    assert r.stdout.strip() == ""

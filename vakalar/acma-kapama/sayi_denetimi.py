"""Açma-Kapama Transferi yazılarındaki her sayının `cikti/rapor.txt`'te geçtiğini denetler (eksik varsa çıkış 1).

    PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py

Kurallar ortak pakettedir (`perakende_analitik.sayi_denetimi`).
"""

import sys
from pathlib import Path

from perakende_analitik import sayi_denetimi as ortak

KOK = Path(__file__).resolve().parent
YAZI = KOK.parents[1] / "site" / "src" / "content" / "yazi" / "transfer" / "acma-kapama-transferi"

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(ortak.main(["--yazi", str(YAZI), "--rapor", str(KOK / "cikti" / "rapor.txt"),
                         "--komut", "PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt",
                         *sys.argv[1:]]))

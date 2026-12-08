"""Rota Optimizasyonu yazılarındaki her sayının `cikti/rapor.txt`'te geçtiğini denetler.

    cd vakalar/rota-optimizasyonu
    PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py          # eksik varsa çıkış kodu 1

Sayma kuralları ortak pakettedir (`perakende_analitik.sayi_denetimi`: Türkçe biçim, 10'dan büyük tam
sayılar, çitli kod blokları hariç); burada yalnız bu vakanın yazı dizini, rapor dosyası ve raporu üreten
komut bulunur. Ortak paketin eşleşmesi **zayıflatılmaz**: rapor yazıdaki sayıyı tam eşleşmeyle karşılamalı.
Yazılar yol medyanını yazar; yol 0 sayısı "yayımlanan veride" diye etiketlenir (spec §6).

Yayın dizini henüz yoksa (yazılar Görev 9'da) denetim 0 döner ve nedenini stderr'e yazar.
"""

import argparse
import sys
from pathlib import Path

from perakende_analitik import sayi_denetimi as ortak

KOK = Path(__file__).resolve().parent
YAZI_DIZINI = KOK.parents[1] / "site" / "src" / "content" / "yazi" / "depo-lojistik" / "rota-optimizasyonu"
RAPOR = KOK / "cikti" / "rapor.txt"
RAPOR_KOMUTU = "PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt"


def _yollar(argv: list[str]) -> tuple[Path | None, Path]:
    """`(verilen yazı dizini ya da None, denetlenecek rapor)`: argparse ile (`--rapor=DOSYA` ve
    `--rapor DOSYA` ortak denetimde aynı şeyi yapar)."""
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--yazi", type=Path)
    p.add_argument("--rapor", type=Path)
    bilinen, _ = p.parse_known_args(argv)
    return bilinen.yazi, (bilinen.rapor if bilinen.rapor is not None else RAPOR)


def main(argv: list[str] | None = None) -> int:
    """Varsayılan dizin ve rapor komutuyla ortak denetimi çağırır; verilen argümanlar üstüne yazar."""
    argv = list(argv or [])
    verilen_yazi, _ = _yollar(argv)
    if verilen_yazi is None and not YAZI_DIZINI.is_dir():
        print(f"uyarı: yazı yok ({YAZI_DIZINI}); denetlenecek sayı yok", file=sys.stderr)
        return 0
    return ortak.main(["--yazi", str(YAZI_DIZINI), "--rapor", str(RAPOR), "--komut", RAPOR_KOMUTU, *argv])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

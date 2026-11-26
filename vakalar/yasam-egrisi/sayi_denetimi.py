"""Ürün Yaşam Eğrisi yazılarındaki her sayının `cikti/rapor.txt`'te geçtiğini denetler.

    cd vakalar/yasam-egrisi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py          # eksik varsa çıkış kodu 1

Sayma kuralları ortak pakettedir (`perakende_analitik.sayi_denetimi`: Türkçe biçim, 10'dan büyük tam
sayılar, çitli kod blokları hariç); burada yalnız bu vakanın yazı dizini, rapor dosyası ve raporu
üreten komut bulunur. Ortak paketin eşleşmesi **zayıflatılmaz**: rapor yazıdaki sayıyı tam eşleşmeyle
karşılamalı.

Yayın dizini henüz yoksa (yazılar 11.–12. görevde) denetim 0 döner ve nedenini stderr'e yazar.
"""

import argparse
import sys
from pathlib import Path

from perakende_analitik import sayi_denetimi as ortak

KOK = Path(__file__).resolve().parent
YAZI_DIZINI = KOK.parents[1] / "site" / "src" / "content" / "yazi" / "range-plan" / "yasam-egrisi"
RAPOR = KOK / "cikti" / "rapor.txt"
RAPOR_KOMUTU = "PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py"
TASLAK_IMI = "TASLAK"      # `rapor.py --taslak` çıktısının imi; taslak rapor denetlenmez


def _yollar(argv: list[str]) -> tuple[Path | None, Path]:
    """`(verilen yazı dizini ya da None, denetlenecek rapor)`.

    **argparse ile** çözülür, dizi taramasıyla değil: `--rapor=DOSYA` ve `--rapor DOSYA` (ve
    argparse'ın kısaltmaları) ortak denetimde aynı şeyi yapıyor, bu yüzden kapı da aynı şeyi
    görmeli. Eski `"--rapor" in argv` sınaması `=` biçimini atlıyordu: taslak bir rapor kapıdan
    geçerdi (tur 2 bulgu 3)."""
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--yazi", type=Path)
    p.add_argument("--rapor", type=Path)
    bilinen, _ = p.parse_known_args(argv)
    return bilinen.yazi, (bilinen.rapor if bilinen.rapor is not None else RAPOR)


def main(argv: list[str] | None = None) -> int:
    """Varsayılan dizin ve rapor komutuyla ortak denetimi çağırır; verilen argümanlar üstüne yazar.

    Taslak bir raporu **reddeder**: `rapor.py --taslak` bölümleri "[eksik: …]" diye geçer, yani
    atlanan bölümün sayıları raporda hiç yok ve sağ kalanlar geçerli görünür. Böyle bir dosyayı
    denetlemek "bütün sayılar var" demenin en sessiz yolu olurdu."""
    argv = list(argv or [])
    verilen_yazi, yol = _yollar(argv)
    if yol.is_file() and TASLAK_IMI in yol.read_text(encoding="utf-8"):
        print(f"{yol} bir TASLAK raporu ({TASLAK_IMI!r} geçiyor): yazılara kaynak olamaz. "
              f"Kesin raporu üretin: {RAPOR_KOMUTU}", file=sys.stderr)
        return 2
    if verilen_yazi is None and not YAZI_DIZINI.is_dir():
        # yayın dizini henüz yoksa geçer (yazı yok); elle verilen dizin yoksa ortak denetim hata verir
        print(f"uyarı: yazı yok ({YAZI_DIZINI}); denetlenecek sayı yok", file=sys.stderr)
        return 0
    return ortak.main(["--yazi", str(YAZI_DIZINI), "--rapor", str(RAPOR),
                       "--komut", RAPOR_KOMUTU, *argv])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

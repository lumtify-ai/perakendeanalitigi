"""Koşu ortamı ve markdown önbelleğinin devri.

Bu vaka kendi önbelleğine (`cikti/kosular`) yazar; markdown'ın `cikti/`'sı salt okunurdur. Yol-Lumoda
koşuları ve öğrenilenler markdown'dan **kopyalanır** (anahtar markdown kodunun özetini taşır; kod
değişmediyse kopya geçerlidir, değiştiyse `onbellekte` False döner ve koşu yeniden simüle edilir).
"""

import logging
import shutil
from pathlib import Path

from markdown import oyun, simulasyon

from yasam_egrisi import sabitler

GUNLUK = logging.getLogger(__name__)

PAKET_KOKU = Path(__file__).resolve().parent
CIKTI = PAKET_KOKU.parent / "cikti"


def kur(olcek: str = "tam", gun_sayisi: int | None = None) -> oyun.Ortam:
    """Bu vakanın koşu ortamı: önbellek, çıktı ve öğrenme `cikti/` altında (markdown'ınkinden ayrı)."""
    return oyun.Ortam(olcek=olcek, onbellek=CIKTI / "kosular", cikti=CIKTI, ogrenme=CIKTI / "ogrenme",
                      gun_sayisi=gun_sayisi)


def markdown_ciktisi() -> Path:
    """Markdown vakasının `cikti/` dizini (yalnız okunur; oraya hiçbir şey yazılmaz)."""
    return Path(oyun.CIKTI)


def _lumoda_dizinleri(kok: Path, yol: int) -> list[Path]:
    """`kok` altında yolun Lumoda koşu dizinleri (`<ad>_<anahtar>`; `.yaziliyor-*` yarımları hariç)."""
    if not kok.is_dir():
        return []
    onek = simulasyon.lumoda_adi(yol) + "_"
    return sorted(d for d in kok.iterdir() if d.is_dir() and d.name.startswith(onek))


def _yoksa_kopyala(kaynak: str, hedef: str):
    """`copytree` için: hedefte dosya varsa dokunmaz (varsa atlar), yoksa kopyalar."""
    if not Path(hedef).exists():
        shutil.copy2(kaynak, hedef)


def onbellek_devral(yollar=sabitler.YOLLAR) -> dict[int, bool]:
    """Markdown'ın yol-Lumoda koşularını, öğrenme önbelleğini ve `kalibrasyon.json`'u bu vakanın
    önbelleğine kopyalar (hedefte olan dosyaya dokunmaz, yalnız olmayanı ekler; eksik kaynağı raporlar,
    hata vermez). Her yol için
    kopyadan sonra yolun Lumoda koşusunun önbellekte olup olmadığını döner.

    Kaynak dizin yoksa (markdown ızgarası koşulmamış ya da temizlenmiş) günlüğe uyarı yazılır, hiçbir şey
    kopyalanmaz ve yalnız bu vakanın kendi önbelleği sayılır."""
    ortam = kur()
    kaynak = markdown_ciktisi()
    if not kaynak.is_dir():
        GUNLUK.warning("markdown çıktısı yok (%s): devralınacak önbellek yok; önce markdown ızgarasını koşun",
                       kaynak)
    else:
        ortam.onbellek.mkdir(parents=True, exist_ok=True)
        for yol in yollar:
            for d in _lumoda_dizinleri(kaynak / "kosular", yol):
                shutil.copytree(d, ortam.onbellek / d.name, dirs_exist_ok=True, copy_function=_yoksa_kopyala)
        if (kaynak / "ogrenme").is_dir():
            shutil.copytree(kaynak / "ogrenme", ortam.ogrenme, dirs_exist_ok=True, copy_function=_yoksa_kopyala)
        else:
            GUNLUK.warning("markdown öğrenme önbelleği yok (%s)", kaynak / "ogrenme")
        if ortam.kalibrasyon_yolu.exists():
            pass    # bu vakanın kendi kalibrasyonu (Görev 7) markdown'ınkiyle ezilmez
        elif (kaynak / "kalibrasyon.json").is_file():
            ortam.cikti.mkdir(parents=True, exist_ok=True)
            shutil.copy2(kaynak / "kalibrasyon.json", ortam.kalibrasyon_yolu)
        else:
            GUNLUK.warning("markdown kalibrasyon.json yok (%s)", kaynak / "kalibrasyon.json")
    sonuc = {}
    for yol in yollar:
        # Dizin yoksa anahtar hesaplamaya (dünya kurulumu) gerek yok: koşu önbellekte olamaz
        if not _lumoda_dizinleri(ortam.onbellek, yol):
            sonuc[yol] = False
            continue
        kosum = oyun.Kosum(ad=simulasyon.lumoda_adi(yol), yol=yol, kol=oyun.LUMODA, sezon=None)
        sonuc[yol] = oyun.Yol(yol, ortam).onbellekte(kosum, None)
    return sonuc

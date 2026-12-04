"""Lumoda'yı Kaggle'a yüklenecek klasör olarak hazırlar.

    python -m perakende_veri.kaggle.hazirla --kullanici <kaggle-kullanici-adi>

Çıktı `cikti/kaggle/` altına gider (git dışı):

- `veri/`: 24 Parquet dosyası ve `dataset-metadata.json`. Kaggle API ile
  `kaggle datasets create -p .` yüklenir. Kaggle oluşturma sırasında dosya ve
  sütun açıklamalarını, etiketleri ve kaynağı almıyor; yüklemeden sonra
  `kaggle datasets metadata --update -p . <kullanici>/<slug>` ile verilir.
- `defter/`: başlangıç defteri ve `kernel-metadata.json`
  (`kaggle kernels push -p cikti/kaggle/defter`).

Dosyalar düz bir klasörde durur: Kaggle alt klasörleri sıkıştırır ve
sıkıştırılmış dosyanın önizlemesini göstermez. Perakende ve CRM tablolarının
adları çakışmaz.

Her tablonun her sütunu `sutunlar.py`'de açıklanmış olmalı; eksik ya da
fazla açıklama, tanımsız ya da eksik tablo betiği durdurur.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .sutunlar import TABLOLAR

PAKET = Path(__file__).parent
VERI_KOKU = PAKET.parents[2]
KAYNAKLAR = [VERI_KOKU / "cikti" / "v4" / "parquet", VERI_KOKU / "cikti" / "v4_crm" / "parquet"]

VERI_SLUG = "lumoda-synthetic-fashion-retail"
DEFTER_SLUG = "lumoda-starter-censored-demand"
DEFTER_DOSYASI = "lumoda-baslangic.ipynb"

BASLIK = "Lumoda: Synthetic Fashion Retail Chain"
ALT_BASLIK = "84 stores + online, 3 years, 8.5K SKUs: sales, stock, shipments, plans and CRM"

# Kaggle etiketleri (adıyla); usability puanı etiketsiz veri setini düşürür.
ETIKETLER = ["retail and shopping", "business", "time series analysis", "tabular",
             "clothing and accessories", "e-commerce services"]
# Usability'nin "veri toplama kaynağı" alanı. Sentetik veri: kaynak üreticinin kendisi.
KAYNAK = (
    "Fully synthetic. Simulated by the open-source generator at "
    "https://github.com/lumtify-ai/perakendeanalitigi (veri/src/perakende_veri/v4; retail layer seed 2026, "
    "CRM layer seed 4242). No real company, customer or personal data."
)
# Kaggle'ın değerlerinden biri; yeni veri sürümü bir takvime bağlı değil.
GUNCELLEME_SIKLIGI = "never"

# Kaggle'ın kabul ettiği alan türleri arasından.
_ENLEM_BOYLAM = {"enlem": "latitude", "boylam": "longitude"}


def kaggle_turu(sutun: str, tur: pa.DataType) -> str:
    """Arrow türünü Kaggle şemasının alan türüne çevirir."""
    if sutun in _ENLEM_BOYLAM:
        return _ENLEM_BOYLAM[sutun]
    if pa.types.is_dictionary(tur):
        tur = tur.value_type
    if pa.types.is_timestamp(tur) or pa.types.is_date(tur):
        return "datetime"
    if pa.types.is_boolean(tur):
        return "boolean"
    if pa.types.is_integer(tur):
        return "integer"
    if pa.types.is_floating(tur):
        return "decimal"
    return "string"


def tablolari_bul(kaynaklar: list[Path]) -> dict[str, Path]:
    """Kaynak klasörlerdeki Parquet dosyaları, tablo adına göre."""
    bulunan: dict[str, Path] = {}
    for kaynak in kaynaklar:
        for yol in sorted(Path(kaynak).glob("*.parquet")):
            if yol.stem in bulunan:
                raise ValueError(f"'{yol.stem}' iki kaynakta birden var: {bulunan[yol.stem]} ve {yol}")
            bulunan[yol.stem] = yol
    return bulunan


def dogrula(semalar: dict[str, pa.Schema], tablolar=TABLOLAR) -> list[str]:
    """Şemalar ile açıklamalar birebir örtüşüyor mu? Boş liste geçerli demektir."""
    hatalar: list[str] = []
    for ad in sorted(set(tablolar) - set(semalar)):
        hatalar.append(f"'{ad}' açıklanmış ama dosyası yok.")
    for ad in sorted(set(semalar) - set(tablolar)):
        hatalar.append(f"'{ad}' tablosunun açıklaması yok (sutunlar.py).")
    for ad in sorted(set(semalar) & set(tablolar)):
        gercek = set(semalar[ad].names)
        aciklanan = set(tablolar[ad][2])
        for sutun in sorted(gercek - aciklanan):
            hatalar.append(f"'{ad}.{sutun}' sütununun açıklaması yok.")
        for sutun in sorted(aciklanan - gercek):
            hatalar.append(f"'{ad}.{sutun}' açıklanmış ama tabloda yok.")
    return hatalar


def veri_tanimi(kullanici: str, semalar: dict[str, pa.Schema], aciklama: str, tablolar=TABLOLAR) -> dict:
    """Kaggle `dataset-metadata.json` içeriği. Tablolar önce katman, sonra ad sırasıyla."""
    sira = sorted(semalar, key=lambda ad: (tablolar[ad][0] != "retail", ad))
    return {
        "title": BASLIK,
        "subtitle": ALT_BASLIK,
        "id": f"{kullanici}/{VERI_SLUG}",
        "licenses": [{"name": "CC-BY-4.0"}],
        "keywords": ETIKETLER,
        "userSpecifiedSources": KAYNAK,
        "expectedUpdateFrequency": GUNCELLEME_SIKLIGI,
        "description": aciklama,
        "resources": [
            {
                "path": f"{ad}.parquet",
                "description": f"[{tablolar[ad][0]}] {tablolar[ad][1]}",
                "schema": {
                    "fields": [
                        {
                            "name": alan.name,
                            "description": tablolar[ad][2][alan.name],
                            "type": kaggle_turu(alan.name, alan.type),
                        }
                        for alan in semalar[ad]
                    ]
                },
            }
            for ad in sira
        ],
    }


def defter_tanimi(kullanici: str) -> dict:
    """Kaggle `kernel-metadata.json` içeriği. Gizli başlar; açmak kullanıcının kararı."""
    return {
        "id": f"{kullanici}/{DEFTER_SLUG}",
        "title": "Lumoda starter: censored demand",
        "code_file": DEFTER_DOSYASI,
        "language": "python",
        "kernel_type": "notebook",
        "is_private": True,
        "enable_gpu": False,
        "enable_internet": False,
        "dataset_sources": [f"{kullanici}/{VERI_SLUG}"],
        "competition_sources": [],
        "kernel_sources": [],
    }


def _bagla_ya_da_kopyala(kaynak: Path, hedef: Path) -> None:
    """Aynı diskte sabit bağlantı (1 GB'ı ikinci kez yazmaz), olmazsa kopya."""
    hedef.unlink(missing_ok=True)
    try:
        os.link(kaynak, hedef)
    except OSError:
        shutil.copy2(kaynak, hedef)


def hazirla(cikis: Path, kullanici: str, kaynaklar: list[Path] = KAYNAKLAR) -> list[str]:
    """Yükleme klasörlerini yazar. Hata varsa hiçbir şey yazmadan hataları döner."""
    yollar = tablolari_bul(kaynaklar)
    semalar = {ad: pq.read_schema(yol) for ad, yol in yollar.items()}
    hatalar = dogrula(semalar)
    if hatalar:
        return hatalar

    veri_klasoru = Path(cikis) / "veri"
    defter_klasoru = Path(cikis) / "defter"
    veri_klasoru.mkdir(parents=True, exist_ok=True)
    defter_klasoru.mkdir(parents=True, exist_ok=True)

    for ad, yol in yollar.items():
        _bagla_ya_da_kopyala(yol, veri_klasoru / yol.name)

    aciklama = (PAKET / "aciklama.md").read_text(encoding="utf-8")
    (veri_klasoru / "dataset-metadata.json").write_text(
        json.dumps(veri_tanimi(kullanici, semalar, aciklama), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    shutil.copy2(PAKET / DEFTER_DOSYASI, defter_klasoru / DEFTER_DOSYASI)
    (defter_klasoru / "kernel-metadata.json").write_text(
        json.dumps(defter_tanimi(kullanici), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return []


def main() -> None:
    # Windows konsolu cp1252 olabilir; Türkçe hata ve bilgi satırları düşmesin.
    sys.stdout.reconfigure(encoding="utf-8")
    ayristirici = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ayristirici.add_argument("--kullanici", required=True, help="Kaggle kullanıcı adı")
    ayristirici.add_argument("--cikis", type=Path, default=VERI_KOKU / "cikti" / "kaggle")
    argumanlar = ayristirici.parse_args()

    hatalar = hazirla(argumanlar.cikis, argumanlar.kullanici)
    if hatalar:
        for hata in hatalar:
            print(hata)
        raise SystemExit(f"{len(hatalar)} hata; hiçbir şey yazılmadı.")
    print(f"Hazır: {argumanlar.cikis}")


if __name__ == "__main__":
    main()

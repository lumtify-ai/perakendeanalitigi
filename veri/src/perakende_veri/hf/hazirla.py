"""Lumoda'yı Hugging Face veri seti deposu olarak hazırlar.

    python -m perakende_veri.hf.hazirla --depo <kullanici-ya-da-kurum>/lumoda-synthetic-fashion-retail

Çıktı `cikti/hf/` altına gider (git dışı): `retail/` ve `crm/` altında 24
Parquet dosyası ve veri kartı `README.md`. Yükleme:

    hf upload <depo> cikti/hf . --repo-type dataset --private

Kaggle paketiyle aynı kaynakları ve aynı açıklamaları kullanır
(`perakende_veri.kaggle`): tanıtım metni ortak, bağlantılar `?k=huggingface`
taşır. Hugging Face'te sütun açıklaması alanı yok; açıklamalar kartın içinde
tablo olarak durur. Her tablo veri görüntüleyicide ayrı bir yapılandırmadır
(`configs`), böylece 24 tablo tek bir şemaya zorlanmaz.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pyarrow.parquet as pq

from ..kaggle import hazirla as kaggle
from ..kaggle.sutunlar import CRM, PERAKENDE, TABLOLAR

ACIKLAMA = Path(kaggle.__file__).parent / "aciklama.md"
KLASOR = {PERAKENDE: "retail", CRM: "crm"}
# Görüntüleyici bu tabloyla açılır; yoksa alfabetik ilk tablo (depo_stok) gelir.
VARSAYILAN = "satis"

# Kaggle'a özgü cümle; burada açıklamalar kartın kendisinde.
_KAGGLE_CUMLESI = "**every column has an English description** in the data explorer."
_HF_CUMLESI = "**every column has an English description** in the tables below."

BASLIK = "Lumoda: Synthetic Fashion Retail Chain"
DEFTER = "https://www.kaggle.com/code/suyunu/lumoda-starter-censored-demand"
KAGGLE_VERI = "https://www.kaggle.com/datasets/suyunu/lumoda-synthetic-fashion-retail"


def _boyut_sinifi(satir: int) -> str:
    """Hugging Face'in `size_categories` değerlerinden biri."""
    for ust, ad in [(10**3, "n<1K"), (10**4, "1K<n<10K"), (10**5, "10K<n<100K"), (10**6, "100K<n<1M"),
                    (10**7, "1M<n<10M"), (10**8, "10M<n<100M"), (10**9, "100M<n<1B")]:
        if satir < ust:
            return ad
    return "1B<n<10B"


def tanitim(aciklama: str) -> str:
    """Kaggle tanıtım metnini Hugging Face'e uyarlar."""
    if _KAGGLE_CUMLESI not in aciklama:
        raise ValueError("aciklama.md'deki Kaggle cümlesi değişmiş; hf/hazirla.py'deki karşılığını güncelleyin.")
    return aciklama.replace(_KAGGLE_CUMLESI, _HF_CUMLESI).replace("?k=kaggle", "?k=huggingface")


def kart(depo: str, satirlar: dict[str, int], aciklama: str, tablolar=TABLOLAR) -> str:
    """Veri kartı: YAML üst bilgi, tanıtım, hızlı başlangıç ve tablo tablo sütunlar."""
    sira = sorted(satirlar, key=lambda ad: (tablolar[ad][0] != PERAKENDE, ad))
    yaml = [
        "---",
        "license: cc-by-4.0",
        f"pretty_name: \"{BASLIK}\"",
        "language:",
        "- en",
        "- tr",
        "task_categories:",
        "- time-series-forecasting",
        "- tabular-regression",
        "- tabular-classification",
        "tags:",
        *[f"- {t}" for t in ["retail", "fashion", "synthetic", "inventory", "supply-chain",
                             "demand-forecasting", "censored-demand", "crm", "parquet"]],
        "size_categories:",
        f"- {_boyut_sinifi(sum(satirlar.values()))}",
        "configs:",
    ]
    for ad in sira:
        yaml += [f"- config_name: {ad}", f"  data_files: {KLASOR[tablolar[ad][0]]}/{ad}.parquet"]
        if ad == VARSAYILAN:
            yaml.append("  default: true")
    yaml.append("---")

    hizli = f"""## Quick start

```python
import pandas as pd  # reading hf:// paths needs `pip install huggingface_hub`

base = "hf://datasets/{depo}"
sales = pd.read_parquet(f"{{base}}/retail/satis.parquet")   # 18M rows, ~84 MB
stock = pd.read_parquet(f"{{base}}/retail/stok.parquet")
```

or with 🤗 Datasets, one table at a time:

```python
from datasets import load_dataset

stores = load_dataset("{depo}", "magaza", split="train")
```

A worked starter notebook (censored demand: why a sales rate over calendar days is too low) is on [Kaggle]({DEFTER}), where the same data is also published: [{KAGGLE_VERI.removeprefix("https://www.")}]({KAGGLE_VERI}).
"""

    bolumler = ["## Tables and columns\n"]
    for katman, baslik in [(PERAKENDE, "Retail layer"), (CRM, "CRM layer")]:
        bolumler.append(f"### {baslik}\n")
        for ad in [a for a in sira if tablolar[a][0] == katman]:
            _, aciklama_t, sutunlar = tablolar[ad]
            bolumler.append(f"#### `{ad}` ({satirlar[ad]:,} rows)\n\n{aciklama_t}\n")
            bolumler.append("| Column | Description |\n|---|---|")
            bolumler += [f"| `{s}` | {m.replace('|', '/')} |" for s, m in sutunlar.items()]
            bolumler.append("")

    return "\n".join(yaml) + f"\n\n# {BASLIK}\n\n" + tanitim(aciklama) + "\n" + hizli + "\n" + "\n".join(bolumler)


def hazirla(cikis: Path, depo: str, kaynaklar: list[Path] = kaggle.KAYNAKLAR) -> list[str]:
    """Depo klasörünü yazar. Hata varsa hiçbir şey yazmadan hataları döner."""
    yollar = kaggle.tablolari_bul(kaynaklar)
    hatalar = kaggle.dogrula({ad: pq.read_schema(y) for ad, y in yollar.items()})
    if hatalar:
        return hatalar

    cikis = Path(cikis)
    satirlar: dict[str, int] = {}
    for ad, yol in yollar.items():
        hedef = cikis / KLASOR[TABLOLAR[ad][0]] / yol.name
        hedef.parent.mkdir(parents=True, exist_ok=True)
        kaggle._bagla_ya_da_kopyala(yol, hedef)
        satirlar[ad] = pq.ParquetFile(yol).metadata.num_rows

    (cikis / "README.md").write_text(kart(depo, satirlar, ACIKLAMA.read_text(encoding="utf-8")), encoding="utf-8")
    return []


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ayristirici = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ayristirici.add_argument("--depo", required=True, help="<kullanici-ya-da-kurum>/<veri-seti-adi>")
    ayristirici.add_argument("--cikis", type=Path, default=kaggle.VERI_KOKU / "cikti" / "hf")
    argumanlar = ayristirici.parse_args()

    hatalar = hazirla(argumanlar.cikis, argumanlar.depo)
    if hatalar:
        for hata in hatalar:
            print(hata)
        raise SystemExit(f"{len(hatalar)} hata; hiçbir şey yazılmadı.")
    print(f"Hazır: {argumanlar.cikis}")


if __name__ == "__main__":
    main()

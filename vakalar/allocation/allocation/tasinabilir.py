"""Mevcut koşuların makineden bağımsız kimliği (rapor KORUNUM ve Beden ve Koli denetimi için).

Koşu anahtarı (`motor.anahtar_icerigi`) v4 dosyasının parmak izini içerir: ad, boyut ve
değişiklik zamanı (mtime). mtime dosyayı yeniden indirmek, kopyalamak ya da açmakla değişir; içerik
aynı kalsa da anahtar değişir. `oyun.MEVCUT_ANAHTARLAR` bu yüzden yalnız onları üreten dosya
kopyasında tutar: başka bir makinede (ya da v4 dosyası yeniden indirildikten sonra) bütün koşular
yeniden koşulsa bile rapor KORUNUM'da durur.

Buradaki kimlik anahtarın içeriğinin aynısıdır, yalnız v4 parmak izinden mtime çıkarılır (ad ve
boyut kalır). Kimlik koşunun `meta.json`'undan hesaplanır: meta anahtarın bütün alanlarını taşır ve
bu alanların özeti koşunun anahtarına eşittir (`kosu_metasi` bunu denetler). Kod özeti, tohumlar,
parametreler ve paket sürümleri aynen kimlikte: küme bloğu mevcut koşuları değiştirseydi kimlikleri de
değişirdi.

Bu modül hiçbir kod özetine girmez (motorun `KOSU_MODULLERI`, yolların `kod_ozeti`, Beden ve Koli'nin
`olcum_metinleri` dışında); değişmesi önbelleği bozmaz. `oyun.MEVCUT_ANAHTARLAR` tarihsel kayıt olarak
kalır (`oyun.py` yolların kod özetindedir; ona dokunmak yolları yeniden ölçtürür).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import sabitler

# `motor.anahtar_icerigi`'nin alanları (`politikalar` yalnız politikası olan koşuda)
ANAHTAR_ALANLARI = ("ad", "parametreler", "turler", "politikalar", "talep_tohumu", "operasyon_tohumu",
                    "olcek", "gun_sayisi", "kod", "veri", "surumler")

# Küme kolları eklenmeden önceki koşuların taşınabilir kimlikleri (`oyun.MEVCUT_ANAHTARLAR` ile aynı
# koşular; v4 dosyası: perakende.duckdb, 219.164.672 bayt). 2026-12-06'da bu koşuların meta'sından
# hesaplandı; koşular yayımlanan sayıları birebir verdi (yazıların her sayısı raporda).
MEVCUT_KIMLIKLER = {
    "lumoda": "2ed4a26290bf2213251b163e5804c365408d458d3ac9a7a7d103d2271a83fde3",
    "pay_esit": "35d505daa298f0ee9efc1438519ad368e3134ca7a3639b7830f99ad6e9cf7fc0",
    "pay_benzer_tavansiz": "1d651555f570abdd3eba8298bb5953e62e4d7081ff7b608d9e6f36be2fc794af",
    "pay_tahmin_tavansiz": "a205ab3904ba02f57cce9e0d8b4a312892b3b8c196798ddc86441a7db78fc6c3",
    "pay_kahin": "d409ef3f24256d161524b98bb90185ed3229a96341e25c1824c0a3f7e91d7fad",
}


def _ozet(icerik: dict) -> str:
    # `motor._ozet` ile aynı kanonik JSON
    metin = json.dumps(icerik, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()


def kosu_metasi(ad: str, anahtar: str, kok: Path | None = None) -> dict:
    """Koşunun `meta.json`'u (`cikti/kosular/<ad>_<anahtar[:20]>/`); alanları anahtarı vermezse hata."""
    kok = Path(kok) if kok is not None else sabitler.CIKTI / "kosular"
    meta = json.loads((kok / f"{ad}_{anahtar[:20]}" / "meta.json").read_text(encoding="utf-8"))
    if meta.get("anahtar") != anahtar or _ozet(anahtar_icerigi(meta)) != anahtar:
        raise ValueError(f"{ad}: meta.json'un alanları koşunun anahtarını vermiyor")
    return meta


def anahtar_icerigi(meta: dict) -> dict:
    """Meta'dan anahtarın içeriği (özeti koşunun anahtarıdır)."""
    return {k: meta[k] for k in ANAHTAR_ALANLARI if k in meta}


def kimlik(meta: dict) -> str:
    """Taşınabilir kimlik: anahtarın içeriği, v4 parmak izinden mtime çıkarılmış."""
    icerik = anahtar_icerigi(meta)
    icerik["veri"] = list(icerik["veri"])[:2]
    return _ozet(icerik)


def kosu_kimligi(ad: str, anahtar: str, kok: Path | None = None) -> str:
    return kimlik(kosu_metasi(ad, anahtar, kok))


def mevcut_mu(ad: str, anahtar: str, kok: Path | None = None) -> bool:
    """`ad` koşusu (bu anahtarla) küme kolları öncesindeki koşunun aynısı mı (mtime dışında)."""
    try:
        return kosu_kimligi(ad, anahtar, kok) == MEVCUT_KIMLIKLER[ad]
    except (OSError, ValueError, KeyError):
        return False

"""Demo kadranının senaryoları (elle koşulur; build'in parçası değil).

    cd vakalar/rasyonalizasyon
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py               # cikti/hikaye.json'u yeniden ölçer + site dosyası
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py --hikayeden   # var olan cikti/hikaye.json'dan

Hedef: `site/src/data/senaryolar/sku-rasyonalizasyonu.json` (`site/src/components/Demo.astro` okur; `:has()` kadranı,
çalışma anında JavaScript yok).

**Kadran iki eksenli:** `kol` × `sezon` = 5 × 2 = 10 bileşim; anahtar `"<kol>|<sezon>"`. Kollar `hikaye.DEMO_KOLLARI`
(Lumoda dahil: hiç kesmeyen taban çizgisi). `sezon` değerleri sezon kodu değil (`kis`, `yaz`): değer sayfanın HTML'inde
radyo düğmesinin değeri olarak durur ve sayfada sezon kodu geçmez (site yazım kuralı).

**Kapsam** (Ruling R25): bir alt kategorinin Collection option'ları, hikâyenin sahnesindeki kaybolan option'ın alt
kategorisi (`hikaye.json` `demo.alt_kategori`). Kartlar: kesilen ve taşınan option, kesilenlerin plan adedi, kol
dünyasındaki talebi, komşuya geçen ve kaybolan talep, alt kategorinin katkı farkı (M TL, iki ondalık).

**Her değer raporun DEMO tablosunun hücresidir.** İkisi de `rapor.demo_kartlari`'ndan gelir (bu dosya hesap yapmaz,
yalnız taşır); `tests/test_hikaye.py::test_demo_degerleri_rapordan` her değerin DEMO tablosunda aynı kol × sezon
satırında basıldığı gibi geçtiğini arar. `surum` içeriğin özetidir: aynı girdiden iki üretim bayt bayt aynıdır.
"""

import argparse
import hashlib
import json
from pathlib import Path

import rapor
from rasyonalizasyon import hikaye

KOK = Path(__file__).resolve().parent
HIKAYE = KOK / "cikti" / "hikaye.json"
DIZI = "sku-rasyonalizasyonu"
HEDEF = KOK.parents[1] / "site" / "src" / "data" / "senaryolar" / f"{DIZI}.json"
BUTCE = 500 * 1024

SEZON_KODLARI = {"kis": "AW24", "yaz": "SS25"}
SEZON_ETIKETLERI = {"kis": "kış sezonu", "yaz": "yaz sezonu"}
KOL_ETIKETLERI = {
    "lumoda": "Lumoda'nın planı: hiçbirini kesmez",
    "kural": "kural: zincirde plana göre en alttaki %10'u keser",
    "model": "model: taşırsam ve kesersem hesabı",
    "kahin_talep": "kâhin: gerçek talebi bilir",
    "kahin_pay": "kâhin: komşuya geçen payı bilir",
}


def parametreler(h: dict) -> list[dict]:
    kollar = list(h["demo"]["kollar"])
    return [
        {"ad": "kol", "etiket": f"{h['demo']['alt_kategori']} option'larında yöntem", "degerler": kollar,
         "deger_etiketleri": {k: KOL_ETIKETLERI[k] for k in kollar}},
        {"ad": "sezon", "etiket": "Sezon", "degerler": list(SEZON_KODLARI), "deger_etiketleri": SEZON_ETIKETLERI},
    ]


def _surum(govde: dict) -> str:
    m = json.dumps(govde, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(m.encode("utf-8")).hexdigest()[:12]


def uret(h: dict) -> dict:
    """Demo dosyasının içeriği: `{surum, parametreler, sonuclar}` (`rapor.demo_kartlari`; modül notu)."""
    kartlar = rapor.demo_kartlari(h)
    sonuclar = {}
    for kol in h["demo"]["kollar"]:
        for sz, kod in SEZON_KODLARI.items():
            ozet = {k: (int(x) if rapor.DEMO_KARTLARI[k] == 0 else float(x)) for k, x in kartlar[(kol, kod)].items()}
            sonuclar[f"{kol}|{sz}"] = {"ozet": ozet, "satirlar": []}
    govde = {"parametreler": parametreler(h), "sonuclar": sonuclar}
    return {"surum": _surum(govde), **govde}


def metin(icerik: dict) -> str:
    """JSON metni; bütçeyi (`BUTCE`) aşarsa `ValueError`."""
    m = json.dumps(icerik, ensure_ascii=False, indent=1)
    if len(m.encode("utf-8")) >= BUTCE:
        raise ValueError(f"senaryo dosyası bütçeyi aşıyor: {len(m.encode('utf-8'))} bayt ≥ {BUTCE}")
    return m


def oku_hikaye(yol: Path = HIKAYE) -> dict:
    yol = Path(yol)
    if not yol.is_file():
        raise RuntimeError(f"{yol} yok: önce python -m rasyonalizasyon.hikaye")
    return json.loads(yol.read_text(encoding="utf-8"))


def yaz(icerik: dict | None = None, yol: Path = HEDEF) -> Path:
    """Demo dosyasını yazar (içerik verilmezse `cikti/hikaye.json`'dan üretir)."""
    icerik = uret(oku_hikaye()) if icerik is None else icerik
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(metin(icerik) + "\n", encoding="utf-8", newline="\n")
    return yol


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="senaryolar.py", description=__doc__.splitlines()[0])
    p.add_argument("--hikayeden", action="store_true", help="cikti/hikaye.json'u yeniden ölçmeden kullan")
    a = p.parse_args(argv)
    if not a.hikayeden:
        print(f"yazıldı: {hikaye.yaz()}")
    print(f"yazıldı: {yaz(uret(oku_hikaye()))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

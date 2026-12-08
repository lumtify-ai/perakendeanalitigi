"""Demo senaryoları (elle koşulur; build'in parçası değil).

    cd vakalar/rota-optimizasyonu
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py   # site/src/data/senaryolar/rota-optimizasyonu.json

Tek parametre, planı kuran kol (R36): Lumoda (K0), manşet kolu K2 ve K5. Bir pazartesinin (`DEMO_PAZARTESI`,
yol 0) seferleri; gün sayfada görünmez, kuralı ve kendisi raporun PARAMETRELER ve DEMO bölümlerindedir.

**Yalnız koşudan.** Girdi `cikti/kosu.json`'un `demo` alanıdır (`kosucu.demo`, `olc` bloğu); dosya rapor gibi
tazelik anahtarlarıyla okunur (`rapor.oku`: eskiyse çıkış 1). Bu dosya veriyi okumaz, kol koşmaz.

Kartlar (`KARTLAR`, bu sırayla) raporun DEMO satırlarındaki sayılardır, aynı yuvarlamayla (`rapor.yuv`):
sefer, kiralık sefer, taşıma maliyeti (bin TL, bir ondalık), palet doluluğu (yüzde, bir ondalık; R37: her
seferde bağlayan boyut palettir, hacim doluluğu kamyonları olduğundan boş gösterirdi), parsiyel teslimat, geç
teslimat. Test (`tests/test_senaryolar.py`) her kartı rapor.txt'nin DEMO satırında arar.

Her sonuç bir de `harita` taşır (Demo.astro onu derleme anında SVG'ye çizer): depo ve bütün mağazalar
([boylam, enlem], üç ondalık), sefer başına bir çizgi (depodan, durakları sırasıyla; dönüş çizilmez), kiralık
bayrağı ve parsiyel firmayla mal giden mağazalar.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import rapor

KOK = Path(__file__).resolve().parent
CIKTI = KOK / "cikti"
HEDEF = KOK.parents[1] / "site" / "src" / "data" / "senaryolar" / "rota-optimizasyonu.json"
BUTCE = 500 * 1024

# demo değeri → kol (kosucu.DEMO_KOLLARI)
KOLLAR = {"lumoda": "K0", "k2": "K2", "k5": "K5"}

PARAMETRELER = [
    {"ad": "kol", "etiket": "Planı kuran", "degerler": list(KOLLAR),
     "deger_etiketleri": {"lumoda": "Lumoda'nın planı", "k2": "Teslim saatine göre kalkış",
                          "k5": "Birleşik yöntem"}},
]

KARTLAR = ("sefer_sayisi", "kiralik_sefer", "tasima_bin_tl", "palet_doluluk_yuzde", "parsiyel_teslimat",
           "gec_teslimat")


def ozet(o: dict) -> dict:
    """Ölçüm özetinden kartlar (`KARTLAR` sırasıyla), raporun DEMO satırının yuvarlamasıyla."""
    return {"sefer_sayisi": int(o["rota"]), "kiralik_sefer": int(o["kiralik_rota"]),
            "tasima_bin_tl": rapor.yuv(o["tl"] / 1000, 1), "palet_doluluk_yuzde": rapor.yuv(o["doluluk_palet"] * 100, 1),
            "parsiyel_teslimat": int(o["parsiyel_teslimat"]), "gec_teslimat": int(o["gec"])}


def _nokta(bk: list[float]) -> list[float]:
    return [round(float(bk[0]), 3), round(float(bk[1]), 3)]


def harita(konum: dict, kol: dict) -> dict:
    depo = _nokta(konum["depo"])
    mag = {m: _nokta(bk) for m, bk in konum["magazalar"].items()}
    return {"depo": depo, "magazalar": [mag[m] for m in sorted(mag)],
            "seferler": [{"tip": sf["arac_tipi"], "kiralik": bool(sf["kiralik"]),
                          "noktalar": [depo, *(mag[m] for m in sf["magazalar"])]} for sf in kol["seferler"]],
            "parsiyel": [mag[m] for m in kol["parsiyel_magazalar"]]}


def sonuclar(demo: dict) -> dict:
    """`{kol: {ozet, satirlar: [], harita}}`; seferlerin sayısı ölçümünkini tutmazsa `RuntimeError`."""
    d = {}
    for kol, ad in KOLLAR.items():
        x = demo["kollar"].get(ad)
        if x is None:
            raise RuntimeError(f"{ad}: kosu.json'un demo alanında yok (önce: python -m rota_opt.kosucu olc)")
        if len(x["seferler"]) != int(x["ozet"]["rota"]):
            raise RuntimeError(f"{ad}: {len(x['seferler'])} sefer çizildi, ölçümde {x['ozet']['rota']}")
        d[kol] = {"ozet": ozet(x["ozet"]), "satirlar": [], "harita": harita(demo["konum"], x)}
    return d


# Harita açıklaması (Demo.astro haritanın altına basar). Gün verilmez: raporun DEMO gerekçesi, Lumoda'nın TL'si
# manşet pazartesilerinin medyanı olan gün.
SIRADAN_CUMLESI = "Kartlar ve harita sıradan bir pazartesinin seferlerini gösterir."
K2_CUMLESI = ("Teslim saatine göre kalkış Lumoda'nın seferlerini korur: aynı araçlar aynı mağazalara gider, "
              "değişen kalkış saati ve sefer içindeki durak sırasıdır. Bu yüzden haritası Lumoda'nınkine çok "
              "benzer; fark kartlarda.")


def _sefer_kumesi(harita: dict) -> list:
    """Seferler, durak sırası gözetilmeden: (araç tipi, kiralık, durakların noktaları sıralı)."""
    return sorted((sf["tip"], sf["kiralik"], sorted(sf["noktalar"][1:])) for sf in harita["seferler"])


def aciklama(sonuc: dict) -> list[str]:
    """K2 cümlesi yalnız K2'nin seferleri, durak sırası dışında (araç tipi, kiralık bayrağı, duraklar), Lumoda'nınkilerle
    aynıysa basılır."""
    cumleler = [SIRADAN_CUMLESI]
    if _sefer_kumesi(sonuc["k2"]["harita"]) == _sefer_kumesi(sonuc["lumoda"]["harita"]):
        cumleler.append(K2_CUMLESI)
    return cumleler


def _surum() -> str:
    """Kodun sürümü: HEAD'in kısa özeti (tarih yok: aynı commit'te iki üretim bayt bayt aynı)."""
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True,
                              cwd=KOK).stdout.strip()
    except Exception:  # noqa: BLE001 — git yoksa yerel
        return "yerel"


def uret(demo: dict, surum: str | None = None) -> dict:
    """Demo dosyasının içeriği: `{surum, parametreler, aciklama, sonuclar}` (`demo`: kosu.json'un `demo` alanı)."""
    s = sonuclar(demo)
    return {"surum": surum if surum is not None else _surum(), "parametreler": PARAMETRELER,
            "aciklama": aciklama(s), "sonuclar": s}


def metin(icerik: dict) -> str:
    """JSON metni; bütçeyi (`BUTCE`) aşarsa `ValueError`."""
    m = json.dumps(icerik, ensure_ascii=False, indent=1)
    if len(m.encode("utf-8")) >= BUTCE:
        raise ValueError(f"senaryo dosyası bütçeyi aşıyor: {len(m.encode('utf-8'))} bayt ≥ {BUTCE}")
    return m


def yaz(icerik: dict, yol: Path = HEDEF) -> Path:
    yol = Path(yol)
    yol.write_text(metin(icerik) + "\n", encoding="utf-8")
    return yol


def main() -> int:
    try:
        k = rapor.oku(rapor.KOSU)
    except rapor.Eksik as e:
        print(f"Eksik: {e}", file=sys.stderr)
        return 1
    print(f"yazıldı: {yaz(uret(k['demo']))}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

"""Demo dosyası: `site/src/data/senaryolar/acma-kapama-transferi.json` (elle koşulur; build'in parçası değil).

    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py

Kadran: 8 mağaza (4 açılan, 4 kapanan) × 4 karar; beş yolun medyanı. Her değer raporun DEMO tablosunun
hücresidir (`rapor.demo_satirlari`).
"""

import hashlib
import json
from pathlib import Path

import rapor

HEDEF = Path(__file__).resolve().parents[2] / "site" / "src" / "data" / "senaryolar" / "acma-kapama-transferi.json"
KARARLAR = {"lumoda": "Lumoda bugün", "ucuz": "depoda pay ayır / gönderimi azalt", "kural": "sekiz haftalık kural",
            "deger": "adet adet değer"}


def uret(v: rapor.Veri) -> dict:
    satirlar = rapor.demo_satirlari(v)
    olaylar = rapor.ACILIS + rapor.KAPANIS
    govde = {
        "parametreler": [
            {"ad": "magaza", "etiket": "Mağaza", "degerler": [o.magaza for o in olaylar],
             "deger_etiketleri": {o.magaza: f"{o.ad} {'açılıyor' if o.tur == 'acilis' else 'kapanıyor'}" for o in olaylar},
             "baslangic": "M077"},
            {"ad": "karar", "etiket": "Karar", "degerler": list(KARARLAR), "deger_etiketleri": KARARLAR,
             "baslangic": "kural"},
        ],
        "sonuclar": {f"{m}|{k}": {"ozet": s["kart"], "satirlar": [], "hukum": s["hukum"]}
                     for (m, k), s in satirlar.items()},
    }
    surum = hashlib.sha256(json.dumps(govde, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    return {"surum": surum, **govde}


if __name__ == "__main__":
    HEDEF.write_text(json.dumps(uret(rapor.oku()), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(HEDEF)

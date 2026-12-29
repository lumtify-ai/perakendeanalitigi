"""Demo dosyası: `site/src/data/senaryolar/yasam-boyu-deger.json` (elle koşulur; build'in parçası değil).

    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py

Kadran: ilk sepet × kanal × 90. gün durumu. Her değer raporun DEMO tablosunun hücresidir (`rapor.demo`).
"""

import hashlib
import json
from pathlib import Path

import rapor
from ltv.sabitler import CIKTI

HEDEF = Path(__file__).resolve().parents[2] / "site" / "src" / "data" / "senaryolar" / "yasam-boyu-deger.json"
SEPET = {"giris-tam": "giriş fiyatlı ürün, indirimsiz", "giris-indirimli": "giriş fiyatlı ürün, indirimli", "orta-tam": "orta fiyatlı ürün, indirimsiz",
         "orta-indirimli": "orta fiyatlı ürün, indirimli", "premium-tam": "premium ürün, indirimsiz", "premium-indirimli": "premium ürün, indirimli"}
KANAL = {"magaza": "mağazadan", "online": "internetten"}
DURUM = {"yeni": "dün geldi, daha bilmiyoruz", "geldi": "90 günde yeniden geldi", "gelmedi": "90 gündür yok"}
NOT = {"yeni": "Kalan, ilk günden sonraki 364 günün katkısıdır; ilk sepet içinde değildir.",
       "geldi": "Kalan burada 91. günden başlar; ilk 90 günde bıraktığı para içinde değildir.",
       "gelmedi": "Kalan burada 91. günden başlar. Bu müşterilerin yarısı ya da yarıya yakını yıl bitene kadar da gelmiyor."}
OLCUT = ("kalan_ort_tl", "kalan_ortanca_tl", "gelmeyen_yuzde", "ust_beste_yuzde")


def uret(a: dict) -> dict:
    s = {(r["sepet"].replace("|", "-"), r["kanal"], r["durum"]): {k: r[k] for k in OLCUT} for r in rapor.demo(a)}
    govde = {
        "parametreler": [
            {"ad": "sepet", "etiket": "İlk sepetinde ne vardı?", "degerler": list(SEPET), "deger_etiketleri": SEPET, "baslangic": "orta-tam"},
            {"ad": "kanal", "etiket": "Nereden geldi?", "degerler": list(KANAL), "deger_etiketleri": KANAL, "baslangic": "magaza"},
            {"ad": "durum", "etiket": "Sonra ne oldu?", "degerler": list(DURUM), "deger_etiketleri": DURUM, "baslangic": "yeni"},
        ],
        "sonuclar": {f"{p}|{k}|{d}": {"ozet": s[p, k, d], "satirlar": [], "hukum": {"soz": SEPET[p][0].upper() + SEPET[p][1:], "ad": f"{KANAL[k]}, {DURUM[d]}", "not": NOT[d]}}
                     for p in SEPET for k in KANAL for d in DURUM},
    }
    return {"surum": hashlib.sha256(json.dumps(govde, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12], **govde}


if __name__ == "__main__":
    a = json.loads((CIKTI / "analiz.json").read_text(encoding="utf-8"))
    HEDEF.write_text(json.dumps(uret(a), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(HEDEF)

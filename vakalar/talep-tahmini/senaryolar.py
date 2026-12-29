"""Demo dosyası: `site/src/data/senaryolar/talep-tahmini.json` (elle koşulur; build'in parçası değil).

    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py

Kadran: 17 kategori × 4 tahmin yöntemi. Her değer raporun DEMO tablosunun hücresidir (`rapor.demo_satirlari`).
"""

import hashlib
import json
from pathlib import Path

import rapor

HEDEF = Path(__file__).resolve().parents[2] / "site" / "src" / "data" / "senaryolar" / "talep-tahmini.json"
YONTEMLER = {"gecen_satis": "geçen yılın satışı", "temiz": "geçen yılın geri sayılan talebi, büyümeyle", "sapma": "Lumoda'nın planı, ölçülen hatası kadar düzeltilmiş",
             "x110": "Lumoda'nın planı, düz %10 fazlası"}
NOT = {
    "gecen_satis": "Geçen yıl aynı sezonda indirime kadar satılan ve geri gelmeyen adet neyse, o kadar sipariş verir.",
    "temiz": "Raf boşken kaçan satışı geri koyar, üstüne büyümeyi ekler: ölçülebildiyse ölçüleni, yoksa hedefi. Geçen yılın kampanyalarını ayıklamaz.",
    "sapma": "Kategorilerin payını Lumoda'nın planından alır. Planın geçmiş sezonlarda ne kadar eksik kaldığını ölçer, hepsini aynı oranda büyütür.",
    "x110": "Hiçbir şey ölçmez, her kategoride Lumoda'dan %10 fazla ister. Tedarikçinin kapasitesi dolarsa artış daha küçük kalır.",
}
KOSUL = "Tamamlanan üç sezonun toplamı, beş ayrı müşteri akışının ortancası."


def uret(a: dict) -> dict:
    satirlar = rapor.demo_satirlari(a)
    altlar = list(dict.fromkeys(alt for alt, _ in satirlar))
    govde = {
        "parametreler": [
            {"ad": "kategori", "etiket": "Hangi kategori?", "degerler": altlar, "deger_etiketleri": {x: x for x in altlar}, "baslangic": "Etek"},
            {"ad": "yontem", "etiket": "Sipariş neye göre verilsin?", "degerler": list(YONTEMLER), "deger_etiketleri": YONTEMLER, "baslangic": "gecen_satis"},
        ],
        "sonuclar": {f"{alt}|{kol}": {"ozet": satirlar[alt, kol], "satirlar": [], "hukum": {"soz": alt, "ad": YONTEMLER[kol], "not": f"{NOT[kol]} {KOSUL}"}}
                     for alt in altlar for kol in YONTEMLER},
    }
    surum = hashlib.sha256(json.dumps(govde, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    return {"surum": surum, **govde}


if __name__ == "__main__":
    HEDEF.write_text(json.dumps(uret(rapor.oku()), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(HEDEF)

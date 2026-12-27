"""Demo dosyası: `site/src/data/senaryolar/tedarikci-performansi.json` (elle koşulur; build'in parçası değil).

    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py

Kadran: 17 kategori × 4 seçim kuralı. Her değer raporun DEMO tablosunun hücresidir (`rapor.demo_satirlari`).
"""

import hashlib
import json
from pathlib import Path

import rapor

HEDEF = Path(__file__).resolve().parents[2] / "site" / "src" / "data" / "senaryolar" / "tedarikci-performansi.json"
KURALLAR = {"ham": "ortalama alışı en düşük olan", "dar": "aynı ürüne en ucuz olan", "toplam": "toplam bedeli en düşük olan",
            "lumoda_rptsiz": "tedarikçi aynı, uzağa tekrar sipariş yok"}
NOT = {
    "ham": "Tedarikçinin bütün ürünlerinin ortalama alış fiyatına bakar; ne ürettiğine bakmaz.",
    "dar": "Aynı ürünü kaça yaptığına, hatalı malına ve gecikmesine bakar; yalnız o kategoride denenmiş tedarikçiler arasından seçer.",
    "toplam": "Fiyat, hatalı mal ve gecikmenin yanına tekrar siparişin geçmişte kazandırdığını da koyar.",
    "lumoda_rptsiz": "Lumoda'nın tedarikçileri değişmez; yalnız Uzak Doğu'dan gelen ürünlere tekrar sipariş verilmez.",
}
KOSUL = "Tamamlanan iki sezonun toplamı, beş ayrı geleceğin ortancası, Lumoda'nın alışkanlığına göre."


def uret(a: dict) -> dict:
    satirlar = rapor.demo_satirlari(a)
    altlar = list(dict.fromkeys(alt for alt, _ in satirlar))
    govde = {
        "parametreler": [
            {"ad": "kategori", "etiket": "Hangi kategori?", "degerler": altlar, "deger_etiketleri": {x: x for x in altlar},
             "baslangic": "Elbise" if "Elbise" in altlar else altlar[0]},
            {"ad": "kural", "etiket": "Tedarikçi nasıl seçilsin?", "degerler": list(KURALLAR), "deger_etiketleri": KURALLAR, "baslangic": "toplam"},
        ],
        "sonuclar": {f"{alt}|{kol}": {"ozet": satirlar[alt, kol], "satirlar": [], "hukum": {"soz": alt, "ad": KURALLAR[kol], "not": f"{NOT[kol]} {KOSUL}"}}
                     for alt in altlar for kol in KURALLAR},
    }
    surum = hashlib.sha256(json.dumps(govde, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    return {"surum": surum, **govde}


if __name__ == "__main__":
    HEDEF.write_text(json.dumps(uret(rapor.oku()), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(HEDEF)

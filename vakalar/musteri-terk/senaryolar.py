"""Demo dosyası: `site/src/data/senaryolar/musteri-terk.json` (elle koşulur; build'in parçası değil).

    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py

Kadran: 5 liste kuralı × 4 liste boyu. Her değer raporun DEMO tablosunun hücresidir (`rapor.demo_satirlari`).
"""

import hashlib
import json
from pathlib import Path

import rapor
from musteri_terk.sabitler import LISTELER

HEDEF = Path(__file__).resolve().parents[2] / "site" / "src" / "data" / "senaryolar" / "musteri-terk.json"
KURALLAR = {"kural_uzun": "en uzun sessiz kalan", "kural_harcama": "180 gündür gelmeyen, en çok harcayan",
            "sessizlik_x": "sessizlik × harcama", "agac_x": "gitme olasılığı × harcama", "bilen_x": "geleceği bilen"}
NOT = {
    "kural_uzun": "En az 180 gündür gelmeyenler, en uzun süredir yok olandan başlayarak.",
    "kural_harcama": "En az 180 gündür gelmeyenler, geçen yıl en çok harcayandan başlayarak.",
    "sessizlik_x": "Kaç gündür gelmediği, geçen yıl harcadığıyla çarpılır; çarpımı büyük olan önce.",
    "agac_x": "Karar ağaçlarının verdiği gelmeme olasılığı, geçen yılki harcamayla çarpılır.",
    "bilen_x": "Sonraki yıl kimin gelmeyeceğini önceden bilen liste. Gerçekte kurulamaz, üst sınırı gösterir.",
}
KOSUL = "Kimse aranmadan, kimseye kupon gönderilmeden sonraki yıl ne olduğunu gösterir."


def uret(a: dict) -> dict:
    satirlar = rapor.demo_satirlari(a)
    govde = {
        "parametreler": [
            {"ad": "kural", "etiket": "Liste nasıl seçilsin?", "degerler": list(KURALLAR), "deger_etiketleri": KURALLAR,
             "baslangic": "kural_harcama"},
            {"ad": "boy", "etiket": "Listede kaç kişi olsun?", "degerler": [str(n) for n in LISTELER],
             "deger_etiketleri": {str(n): rapor.sayi(n) for n in LISTELER}, "baslangic": "50000"},
        ],
        "sonuclar": {f"{y}|{n}": {"ozet": satirlar[y, n], "satirlar": [],
                                  "hukum": {"soz": f"{rapor.sayi(n)} kişilik liste", "ad": KURALLAR[y], "not": f"{NOT[y]} {KOSUL}"}}
                     for y in KURALLAR for n in LISTELER},
    }
    surum = hashlib.sha256(json.dumps(govde, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    return {"surum": surum, **govde}


if __name__ == "__main__":
    HEDEF.write_text(json.dumps(uret(rapor.oku()), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(HEDEF)

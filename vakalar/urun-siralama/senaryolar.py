"""Demo dosyası: `site/src/data/senaryolar/urun-siralama.json` (elle koşulur; build'in parçası değil).

    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py

Kadran: kategori listesi × sıralama kuralı. Her değer raporun DEMO tablosunun hücresidir (`rapor.demo`).
"""

import hashlib
import json
from pathlib import Path

import rapor
from urun_siralama.sabitler import CIKTI

HEDEF = Path(__file__).resolve().parents[2] / "site" / "src" / "data" / "senaryolar" / "urun-siralama.json"
KURAL = {"lumoda": "son 7 günün satışı (Lumoda)", "tiklama": "son 7 günün tıklaması", "duzeltilmis": "düzeltilmiş ilgi", "fermuar": "fermuar: bir çok satan, bir çok ilgi gören",
         "fermuar_bedenli": "fermuar, bedeni kalana öncelik", "carpim": "ilgi × satış"}
NOT = {
    "lumoda": "Son yedi günde internetten en çok satılan en üstte. Yeni ürün en alttan başlar.",
    "tiklama": "Son yedi günde en çok tıklanan en üstte. Durduğu yerin payı çıkarılmaz.",
    "duzeltilmis": "Tıklama, gösterime ve durduğu sıranın payına bölünür. Az görülen ürün kategorisinin ortalamasına yaslanır.",
    "fermuar": "Bir sıra çok satandan, bir sıra düzeltilmiş ilgisi yüksek olandan. İkisinde de olan bir kez yazılır.",
    "fermuar_bedenli": "Fermuarın aynısı, ama ürünün ilgisi depoda bulunan bedenlerinin payıyla çarpılır.",
    "carpim": "Düzeltilmiş ilgi ile son yedi günün satışı çarpılır. İkisinde de iyi olan yükselir.",
}
KOSUL = "İki yılın ortalaması, beş ayrı tıklama akışının ortancası. Satış sıralamadan etkilenmez, o yüzden para yazılmaz."


def uret(a: dict) -> dict:
    s = {(r["liste"], r["kol"]): {k: v for k, v in r.items() if k not in ("liste", "kol")} for r in rapor.demo(a)}
    listeler = list(dict.fromkeys(l for l, _ in s))
    govde = {
        "parametreler": [
            {"ad": "liste", "etiket": "Hangi liste?", "degerler": listeler, "deger_etiketleri": {x: x for x in listeler}, "baslangic": "Kadın Alt Giyim"},
            {"ad": "kural", "etiket": "Liste neye göre dizilsin?", "degerler": list(KURAL), "deger_etiketleri": KURAL, "baslangic": "lumoda"},
        ],
        "sonuclar": {f"{l}|{k}": {"ozet": s[l, k], "satirlar": [], "hukum": {"soz": l, "ad": KURAL[k], "not": f"{NOT[k]} {KOSUL}"}} for l in listeler for k in KURAL},
    }
    return {"surum": hashlib.sha256(json.dumps(govde, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12], **govde}


if __name__ == "__main__":
    a = json.loads((CIKTI / "analiz.json").read_text(encoding="utf-8"))
    HEDEF.write_text(json.dumps(uret(a), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(HEDEF)

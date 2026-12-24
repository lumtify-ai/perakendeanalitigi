"""Demo dosyası (elle koşulur; build'in parçası değil).

    cd vakalar/depo-yerlesimi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py   # site/src/data/senaryolar/depo-yerlesimi.json

İki parametre: siparişler nasıl toplanıyor (tek tek, dolu araba) ve ürünler nerede duruyor (Lumoda, yakın, yakın ve alçak).

**Yalnız koşudan.** Girdi `cikti/demo.json`'dur; dosya rapor gibi tazelik anahtarlarıyla okunur (`rapor.oku`: eskiyse
çıkış 1). Bu dosya veriyi okumaz, kol koşmaz. Demonun günü siteye gitmez, yalnız haftanın hangi günü olduğu yazılır.

Kartlar ve kat başına alınan satır, raporun DEMO tablolarındaki sayılardır, aynı yuvarlamayla. Her sonuç bir `plan` taşır
(DepoPlani.astro onu derleme anında SVG'ye çizer): depo ölçüleri, tur başına yürünen yol ve `katlar`. Kat, rafın bir
seviyesidir, yerden yukarı dört tane: `satir` o saatte o kattan alınan satır, `siniflar` gözlerin boyası, göz başına bir
rakam (koridor, raf, göz sırasıyla; 0 satırı olmayan ya da boş göz, n ise `ESIKLER`'in n'incisini geçen). Çizilen yolun boyu
ölçülen metreyi vermezse üretim durur.
"""

from __future__ import annotations

import json
import subprocess
import sys
from bisect import bisect_right
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd

import rapor
from toplama_opt.hikaye import demo_toplam

KOK = Path(__file__).resolve().parent
CIKTI = KOK / "cikti"
HEDEF = KOK.parents[1] / "site" / "src" / "data" / "senaryolar" / "depo-yerlesimi.json"
BUTCE = 500 * 1024
ALANLAR = ("turlar", "gec", "gecti", "satir")
METRE_PAYI = 0.051  # demo dosyasında metre bir ondalıktır
KAT, KAT_GOZU = 4, 2
ESIKLER = (1, 50, 200)  # gözdeki ürünün önceki haftalardaki satırı: az, orta, çok istenen

# Sayfadaki anahtar → (koşudaki kod, düğmedeki ad, anlatım). Kod sayfaya gitmez.
YONTEMLER = {
    "tek-tek": ("T", "Tek tek", "Her sipariş için bir toplayıcı yola çıkar, malı raftaki yerinden, yani gözünden alır ve sevk alanına döner."),
    "dolu-araba": ("D", "Dolu araba", "Bir arabaya geliş sırasıyla yirmiye kadar sipariş konur; toplayıcı hepsini tek turda, malı raftaki "
                   "yerinden, yani gözünden alarak toplar."),
}
YERLESIMLER = {
    "lumoda": ("Y0", "Lumoda", "Lumoda ürünleri sezon başında kategori ve ürün kodu sırasıyla dizer, ne kadar istendiklerine bakmaz."),
    "yakin": ("Y1", "Yakın", "Çok istenmesi beklenen ürün sevk alanına yakın göze konur; gözün hangi katta olduğuna bakılmaz."),
    "yakin-alcak": ("Y2", "Yakın ve alçak", "Çok istenmesi beklenen ürün için gözün hem sevk alanına yakınlığı hem alçaklığı tartılır."),
}
SAYI_ADI = {1: "bir", 2: "iki", 3: "üç", 4: "dört"}
KOSUL_TUTTU = ("Bu yerleşim dizinin koşulunu tuttu: aynı günler beş kez, her seferinde biraz farklı koşullarla ölçüldü ve hiçbirinde "
               "Lumoda'nın yerleşiminden daha çok iş geciktirmedi.")
KOSUL_TUTMADI = ("Bu yerleşim dizinin koşulunu tutmadı: aynı günler beş kez, her seferinde biraz farklı koşullarla ölçüldü ve hiçbirinde "
                 "Lumoda'nın yerleşiminden daha çok iş geciktirmemesi gerekiyordu.")


def _yuv(x: float, ondalik: int) -> float:
    """`rapor.s`'nin yuvarlaması (yarım yukarı)."""
    return float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-ondalik), rounding=ROUND_HALF_UP))


def ozet(kol: dict) -> dict:
    t = demo_toplam(kol["turlar"])
    return {"tur_sayisi": t["tur"], "toplanan_siparis": t["siparis"], "yurunen_metre": _yuv(t["metre"], 1),
            "toplama_dakika": _yuv(t["dakika"], 1), "siparis_basina_dakika": _yuv(t["dakika"] / t["siparis"], 2), "gec_siparis": int(kol["gec"])}


def yol(depo: dict, gozler: list[list[float]]) -> list[list[float]]:
    """Sevkten çıkıp gözleri sırayla gezen ve sevke dönen en kısa yürüyüşün köşeleri (yan vakanın demosuyla aynı kural):
    koridor değişirken ön ya da arka ara koridordan hangisi kısaysa (eşitse ön) o kullanılır; sevke yalnız önden çıkılır."""
    boy, (sx, sy) = depo["boy"], depo["sevk"]
    d = [[sx, sy], [sx, 0.0]]
    for x, y in [*gozler, [sx, 0.0]]:
        x0, y0 = d[-1]
        if x != x0:
            ara = 0.0 if y0 + y <= 2 * boy - y0 - y else boy
            d += [[x0, ara], [x, ara]]
        d.append([x, y])
    d.append([sx, sy])
    return [p for i, p in enumerate(d) if i == 0 or p != d[i - 1]]


def _boy(d: list[list[float]]) -> float:
    return sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(d, d[1:]))


def katlar(kol: dict) -> list[dict]:
    """Yerden yukarı dört kat: o saatte alınan satır ve gözlerin boya sınıfı."""
    alinan = [s for t in kol["turlar"] for durak in t["s"] for s in durak]
    x = []
    for kat in range(KAT):
        gozler = [n for i, n in enumerate(kol["satir"]) if i // KAT_GOZU % KAT == kat]
        x.append({"satir": alinan.count(kat + 1), "siniflar": "".join(str(bisect_right(ESIKLER, n)) for n in gozler)})
    return x


def plan(ad: str, kol: dict, demo: dict) -> dict:
    depo = demo["depo"]
    x, y = depo["koridor_x"], depo["raf_y"]
    turlar = []
    for t in kol["turlar"]:
        gozler = [[x[g // len(y)], y[g % len(y)]] for g in t["g"]]
        d = yol(depo, gozler)
        if abs(_boy(d) - t["m"]) > METRE_PAYI:
            raise RuntimeError(f"{ad}: çizilen yol {_boy(d):.1f} m, ölçülen {t['m']} m (gözler {t['g']})")
        turlar.append({"yol": d, "gozler": gozler})
    sirali = sorted(range(len(turlar)), key=lambda i: (kol["turlar"][i]["m"], i))
    return {"koridorlar": x, "raflar": y, "boy": depo["boy"], "sevk": depo["sevk"], "turlar": turlar, "ornek": sirali[(len(sirali) - 1) // 2],
            "katlar": katlar(kol), "boya": {"hafta": demo["hafta"], "esikler": list(ESIKLER)}}


def uzayan_yol(yakin: dict, alcak: dict) -> str:
    """Yakın ve alçak yerleşim yakından çok yürüyüp daha kısa sürüyorsa bunu söyleyen cümle; değilse boş."""
    if alcak["yurunen_metre"] <= yakin["yurunen_metre"] or alcak["toplama_dakika"] >= yakin["toplama_dakika"]:
        return ""
    return (f" Bu saatte yakın yerleşimden daha çok yürünüyor ({rapor.s(alcak['yurunen_metre'], 1)} metre; orada {rapor.s(yakin['yurunen_metre'], 1)}) "
            f"ama toplama daha kısa sürüyor ({rapor.s(alcak['toplama_dakika'], 1)} dakika; orada {rapor.s(yakin['toplama_dakika'], 1)}): alçaktaki "
            "malı bulmak daha az zaman alıyor.")


def denetle(demo: dict) -> None:
    """Yöntem ve yerleşimler, alanlar, göz düzeni; eksikse `rapor.Eksik`."""
    kodlar = [kod for kod, *_ in YERLESIMLER.values()]
    for y, *_ in YONTEMLER.values():
        if list(demo["kollar"].get(y, ())) != kodlar:
            raise rapor.Eksik(f"demo.json {y}: {', '.join(kodlar)} beklenir; gelen: {', '.join(demo['kollar'].get(y, ()))}")
        for ad, kol in demo["kollar"][y].items():
            if eksik := [a for a in ALANLAR if a not in kol]:
                raise rapor.Eksik(f"demo.json {y} {ad}: {', '.join(eksik)} alanı yok; önce: python -m yerlesim_opt.kosucu olc")
            if not kol["turlar"]:
                raise rapor.Eksik(f"demo.json {y} {ad}: seçilen saatte tur yok, demo karşılaştırma yapamaz")
    depo = demo["depo"]
    if depo["goz_duzeni"] != [len(depo["koridor_x"]), len(depo["raf_y"]), KAT, KAT_GOZU]:
        raise rapor.Eksik(f"demo.json: goz_duzeni {depo['goz_duzeni']}; koridor, raf, {KAT} kat, {KAT_GOZU} göz beklenir")


def aciklama(demo: dict) -> list[str]:
    """Demonun altındaki paragraflar."""
    saat, gun, hafta = demo["saat"], rapor.GUN_ADI[pd.Timestamp(demo["gun"]).dayofweek], SAYI_ADI[demo["hafta"]]
    return [f"Bir {gun} günü öğleden sonra, saat {saat:02d}:00 ile {saat + 1:02d}:00 arasında toplanmaya hazır olan online siparişler. Bu tek bir "
            "saatin örneğidir ve yalnız toplamayı gösterir; ürünleri yeni gözlerine taşımanın süresi burada yok. Buradaki farkı dizinin ölçtüğü "
            "kazanç diye okumayın.",
            "Bir toplama yönteminin içinde üç yerleşim aynı siparişleri toplar; bu yüzden yerleşimleri aynı yöntemin içinde karşılaştırın. İki "
            "yöntemin siparişleri ise aynı değildir: dolu arabada sipariş, arabası kapanınca toplanmaya hazır olur.",
            "Dört küçük plan, rafın dört katını ayrı ayrı gösterir; sevk alanı altta, küçük karededir. Çizgi, gözdeki ürün "
            f"önceki {hafta} haftada ne kadar çok istendiyse o kadar kalın ve belirgindir. Mağazalara giden mal da sayılır. Satır, bir siparişteki "
            "tek bir üründür. Yerleşim sezon başında o güne kadar bilinenlerle kurulur, çizgiler ise "
            f"önceki {hafta} haftayı gösterir; sonradan daha çok ya da daha az istenen bir ürün bu yüzden beklenmedik bir yerde görünebilir."]


def uret(demo: dict, surum: str | None = None) -> dict:
    """Demo dosyasının içeriği: `{surum, parametreler, aciklama, sonuclar}` (`demo`: cikti/demo.json)."""
    denetle(demo)
    sonuclar = {}
    for yontem, (y, _, yontem_metni) in YONTEMLER.items():
        ozetler = {ad: ozet(kol) for ad, kol in demo["kollar"][y].items()}
        for yerlesim, (ad, _, yerlesim_metni) in YERLESIMLER.items():
            anahtar, kol = f"{yontem}|{yerlesim}", demo["kollar"][y][ad]
            metni = f"{yontem_metni} {yerlesim_metni}" + (uzayan_yol(ozetler["Y1"], ozetler["Y2"]) if ad == "Y2" else "")
            kosul = None if ad == "Y0" else KOSUL_TUTTU if kol["gecti"] else KOSUL_TUTMADI
            sonuclar[anahtar] = {"ozet": ozetler[ad], "satirlar": [], "plan": {"yontem": metni, "kosul": kosul} | plan(anahtar, kol, demo)}
    return {"surum": surum if surum is not None else _surum(),
            "parametreler": [{"ad": ad, "etiket": etiket, "degerler": list(x), "deger_etiketleri": {a: d[1] for a, d in x.items()}}
                             for ad, etiket, x in (("yontem", "Siparişler nasıl toplanıyor?", YONTEMLER), ("yerlesim", "Ürünler nerede duruyor?", YERLESIMLER))],
            "aciklama": aciklama(demo), "sonuclar": sonuclar}


def _surum() -> str:
    """Kodun sürümü: HEAD'in kısa özeti (tarih yok: aynı commit'te iki üretim bayt bayt aynı)."""
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True, cwd=KOK).stdout.strip()
    except Exception:  # noqa: BLE001 — git yoksa yerel
        return "yerel"


def metin(icerik: dict) -> str:
    """JSON metni; bütçeyi (`BUTCE`) aşarsa `ValueError`."""
    m = json.dumps(icerik, ensure_ascii=False, separators=(",", ":"))
    if len(m.encode("utf-8")) >= BUTCE:
        raise ValueError(f"senaryo dosyası bütçeyi aşıyor: {len(m.encode('utf-8'))} bayt ≥ {BUTCE}")
    return m


def yaz(icerik: dict, hedef: Path) -> Path:
    hedef.write_text(metin(icerik) + "\n", encoding="utf-8", newline="\n")
    return hedef


def main() -> int:
    try:
        icerik = uret(rapor.oku(rapor.KOSU).demo)
    except rapor.Eksik as e:
        print(f"Eksik: {e}", file=sys.stderr)
        return 1
    print(f"yazıldı: {yaz(icerik, HEDEF)}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())

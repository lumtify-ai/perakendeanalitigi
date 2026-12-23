"""Demo dosyası (elle koşulur; build'in parçası değil).

    cd vakalar/depo-toplama
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py   # site/src/data/senaryolar/depo-toplama.json

Tek parametre, siparişlerin nasıl toplandığı: Lumoda (K0), geliş sırasıyla gruplar (K2) ve koşunun demo için seçtiği
üçüncü kol (`hikaye.demo`: manşet kolu; manşet K2 ise ya da yoksa K5). Üçüncü sonucun adı ve anlatımı koşudan gelir;
manşet değişince elle düzeltilecek yer yoktur.

**Yalnız koşudan.** Girdi `cikti/demo.json`'dur; dosya rapor gibi tazelik anahtarlarıyla okunur (`rapor.oku`: eskiyse
çıkış 1). Bu dosya veriyi okumaz, kol koşmaz. Kol başına `turlar`'ın yanında üç alan ister: `gec` (o saatin
siparişlerinden geç kalan), `manset_gec` (`magaza`, `online`: yol 0'da bütün manşet penceresi) ve `gecti` (koşul beş
yolda da tuttu mu).

Kartlar raporun DEMO satırlarındaki sayılardır, aynı yuvarlamayla. Her sonuç bir de `plan` taşır (DepoPlani.astro onu
derleme anında SVG'ye çizer): depo ölçüleri ve tur başına yürünen yol (metre; sevkten çıkıp dönen kırık çizgi).
Çizilen yolun boyu ölçülen metreyi vermezse üretim durur.
"""

from __future__ import annotations

import json
import subprocess
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import rapor

KOK = Path(__file__).resolve().parent
CIKTI = KOK / "cikti"
HEDEF = KOK.parents[1] / "site" / "src" / "data" / "senaryolar" / "depo-toplama.json"
BUTCE = 500 * 1024
ALANLAR = ("turlar", "gec", "manset_gec", "gecti")
METRE_PAYI = 0.051  # demo dosyasında metre bir ondalıktır

# Kol → (düğmedeki ad, tek cümlelik anlatım). Sonuçların anahtarı sırasıyla ANAHTARLAR'dır; kol kodu sayfaya gitmez.
ANAHTARLAR = ("tek-tek", "gelis-sirasi", "secilen")
YONTEMLER = {
    "K0": ("Tek tek (Lumoda)", "Lumoda'da her sipariş için bir toplayıcı yola çıkar, malı raftaki yerinden, yani gözünden alır ve sevk alanına "
           "döner."),
    "K1": ("Tek tek, en kısa yoldan", "Her sipariş yine ayrı bir turdur; toplayıcı turun gözlerini en kısa yürüyüşle gezer."),
    "K2": ("Geliş sırasıyla gruplar", "Siparişler düştükleri sırayla gruplanır; toplayıcı bir grubu tek turda toplar. "
           "Gözlerin birbirine yakın olup olmadığına bakılmaz."),
    "K3": ("Yakın gözler birlikte", "Bekleyen siparişlere belli aralıklarla topluca bakılır; gözleri birbirine yakın olanlar aynı "
           "arabaya konur."),
    "K4": ("Yakın gözler ve kesim saati", "Gözleri birbirine yakın siparişler aynı arabaya konur. Grupların ne zaman kapanacağı ve hangi "
           "işin önce toplanacağı kesim saatine göre belirlenir."),
    "K5": ("Hepsi birlikte", "Gözleri birbirine yakın siparişler aynı arabaya konur, gruplar kesim saatine göre kapanır. Sonra "
           "siparişlerin grupları değiştirilir ve süreyi kısaltan her değişiklik tutulur."),
}

SIPARIS_NOTU = ("Gruplanan sipariş, grubu kapanınca toplanmaya hazır olur; bu yüzden üç sonuç tam aynı siparişleri göstermez. "
                "Karşılaştırırken sipariş başına süreye bakın: gruplama yürüyüşü kısaltabilir ama siparişleri ayırma işi ekler, süre "
                "ikisini de sayar.")
# K2'nin seçilen ayarı 3, sipariş sınırı 20'dir (test ikisini de denetler); son cümle iki yılın ölçümüdür (KAZANCIN AYRIŞTIRILMASI).
DOLULUK_NOTU = ("Geliş sırasıyla gruplar üçerlidir, üçüncü düzende ise bir arabaya yirmiye kadar sipariş konur; iki yılın ölçümünde "
                "aradaki farkın çoğu yakınlıktan değil, dolu arabalardan ve kesim takviminden gelir.")
KOSUL_TUTTU = ("Bu yöntem dizinin koşulunu tuttu: aynı günler beş kez, her seferinde biraz farklı koşullarla ölçüldü ve hiçbirinde "
               "Lumoda'dan daha çok iş geciktirmedi.")
KOSUL_TUTMADI = ("Bu yöntem dizinin koşulunu tutmadı: aynı günler beş kez, her seferinde biraz farklı koşullarla ölçüldü ve hiçbirinde "
                 "Lumoda'dan daha çok iş geciktirmemesi gerekiyordu.")
BASKA_DUNYADA = "Bu ilk ölçümde aşım yok; aşım öbür dört ölçümün en az birinde."


def _yuv(x: float, ondalik: int) -> float:
    """`rapor.s`'nin yuvarlaması (yarım yukarı)."""
    return float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-ondalik), rounding=ROUND_HALF_UP))


def ozet(kol: dict) -> dict:
    t = rapor.hikaye.demo_toplam(kol["turlar"])
    return {"tur_sayisi": t["tur"], "toplanan_siparis": t["siparis"], "yurunen_metre": _yuv(t["metre"], 1),
            "toplama_dakika": _yuv(t["dakika"], 1), "siparis_basina_metre": _yuv(t["metre"] / t["siparis"], 1),
            "siparis_basina_dakika": _yuv(t["dakika"] / t["siparis"], 2), "gec_siparis": int(kol["gec"])}


def yol(depo: dict, gozler: list[list[float]]) -> list[list[float]]:
    """Sevkten çıkıp gözleri sırayla gezen ve sevke dönen en kısa yürüyüşün köşeleri: koridor değişirken ön ya da arka ara
    koridordan hangisi kısaysa (eşitse ön) o kullanılır; sevke yalnız önden çıkılır."""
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


def kosul(kol: dict, lumoda: dict) -> str:
    if kol["gecti"]:
        return KOSUL_TUTTU
    a, b = kol["manset_gec"], lumoda["manset_gec"]
    cumleler = [KOSUL_TUTMADI, "Geç sayıları kartlardaki saatin değil, ölçülen dönemin tamamınındır: "
                f"beş ölçümün ilkinde {rapor.s(a['online'])} online sipariş ve {rapor.s(a['magaza'])} mağaza emri geç kaldı; "
                f"Lumoda'da bu sayılar {rapor.s(b['online'])} ve {rapor.s(b['magaza'])}."]
    if a["online"] <= b["online"] and a["magaza"] <= b["magaza"]:
        cumleler.append(BASKA_DUNYADA)
    return " ".join(cumleler)


def plan(ad: str, kol: dict, depo: dict) -> dict:
    x, y = depo["koridor_x"], depo["raf_y"]
    turlar = []
    for t in kol["turlar"]:
        gozler = [[x[g // len(y)], y[g % len(y)]] for g in t["g"]]
        d = yol(depo, gozler)
        if abs(_boy(d) - t["m"]) > METRE_PAYI:
            raise RuntimeError(f"{ad}: çizilen yol {_boy(d):.1f} m, ölçülen {t['m']} m (gözler {t['g']})")
        turlar.append({"yol": d, "gozler": gozler})
    sirali = sorted(range(len(turlar)), key=lambda i: (kol["turlar"][i]["m"], i))
    return {"yontem": YONTEMLER[ad][1], "kosul": None, "koridorlar": x, "raflar": y, "boy": depo["boy"], "sevk": depo["sevk"],
            "turlar": turlar, "ornek": sirali[(len(sirali) - 1) // 2]}


def denetle(demo: dict) -> list[str]:
    """Demonun üç kolu; eksik kol ya da alan `rapor.Eksik` verir."""
    kollar = list(demo["kollar"])
    if len(kollar) != 3 or kollar[:2] != ["K0", "K2"] or kollar[2] not in YONTEMLER:
        raise rapor.Eksik(f"demo.json'da K0, K2 ve bir kol daha beklenir; gelen: {', '.join(kollar)}")
    for ad, kol in demo["kollar"].items():
        if eksik := [a for a in ALANLAR if a not in kol]:
            raise rapor.Eksik(f"demo.json {ad}: {', '.join(eksik)} alanı yok; önce: python -m toplama_opt.kosucu olc")
        if not kol["turlar"]:
            raise rapor.Eksik(f"demo.json {ad}: seçilen saatte tur yok, demo karşılaştırma yapamaz")
    return kollar


def uret(demo: dict, surum: str | None = None) -> dict:
    """Demo dosyasının içeriği: `{surum, parametreler, aciklama, sonuclar}` (`demo`: cikti/demo.json)."""
    kollar = denetle(demo)
    sonuclar = {}
    for anahtar, ad in zip(ANAHTARLAR, kollar, strict=True):
        kol = demo["kollar"][ad]
        p = plan(ad, kol, demo["depo"])
        if ad != "K0":
            p["kosul"] = kosul(kol, demo["kollar"]["K0"])
        sonuclar[anahtar] = {"ozet": ozet(kol), "satirlar": [], "plan": p}
    saat = demo["saat"]
    aciklama = [f"Kartlar ve plan, sıradan bir hafta içi günde saat {saat:02d}:00 ile {saat + 1:02d}:00 arasında toplanmaya hazır olan online "
                "siparişleri gösterir.", SIPARIS_NOTU, *([DOLULUK_NOTU] if kollar[2] == "K5" else [])]
    return {"surum": surum if surum is not None else _surum(),
            "parametreler": [{"ad": "yontem", "etiket": "Siparişler nasıl toplanıyor?", "degerler": list(ANAHTARLAR),
                              "deger_etiketleri": {a: YONTEMLER[ad][0] for a, ad in zip(ANAHTARLAR, kollar)}}],
            "aciklama": aciklama, "sonuclar": sonuclar}


def _surum() -> str:
    """Kodun sürümü: HEAD'in kısa özeti (tarih yok: aynı commit'te iki üretim bayt bayt aynı)."""
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True,
                              cwd=KOK).stdout.strip()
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

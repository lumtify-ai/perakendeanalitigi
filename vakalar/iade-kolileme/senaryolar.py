"""Demo dosyası (elle koşulur; build'in parçası değil).

    cd vakalar/iade-kolileme
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py   # site/src/data/senaryolar/iade-kolileme.json

Üç parametre: masada ayırmanın ek süresi, rafta aramanın ek süresi, koli boyu.

**Yalnız koşudan.** Girdi `cikti/kosu.json`'dur, rapor gibi tazelik anahtarlarıyla okunur (`rapor.oku`: eskiyse çıkış 1).
Bu dosya veriyi okumaz, kol koşmaz. Kartlar ve hüküm raporun DEMO tablosunun satırıdır (`rapor.demo_sonuclari`); örnek
partinin seçim kuralı `iade_opt/hikaye.py`'dedir. Partinin günü ve kolların kodu siteye gitmez.

Her sonuç bir `plan` taşır (DepoPlani.astro onu derleme anında SVG'ye çizer): en az saatli düzende örnek partinin ilk arabası,
`turlar` onun koli koli yürüyüşü (kolileri birlikte boşaltan düzende tek parça). Parçalar uç uca eklenir; toplam boyları
ölçülen metreyi vermezse üretim durur.
"""

from __future__ import annotations

import json
import subprocess
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import rapor
from iade_opt import sabitler as sb
from iade_opt.olcu import toplam

KOK = Path(__file__).resolve().parent
HEDEF = KOK.parents[1] / "site" / "src" / "data" / "senaryolar" / "iade-kolileme.json"
BUTCE = 500 * 1024
METRE_PAYI = 1e-6
BASLANGIC = (10, 10, "orta")

# Sayfadaki anahtar → (koşudaki koli, düğmedeki ad)
KOLILER = {"orta": ("Orta", "Orta"), "buyuk": ("Büyük", "Büyük")}
# Kol → (kart, ad, belirtme hâli, düzenin anlatımı)
DUZENLER = {
    "I2": ("ayirmadan_saat", "Ayırmadan taşımak", "ayırmadan taşımayı",
           "Ayırmadan taşımak: ürünler geliş sırasıyla tek açık koliye girer. Araba dolu kolileri masadan doğrudan raflara götürür ve teker teker boşaltır."),
    "I3": ("rafta_ara_saat", "Rafta aramak", "rafta aramayı",
           "Rafta aramak: ürünler yine geliş sırasıyla tek açık koliye girer. Arabada ise bütün koliler açıktır; her rafta o rafın ürünleri hepsinde aranır, araba depoyu bir kez dolaşır."),
    "I4": ("masada_ayir_saat", "Masada ayırmak", "masada ayırmayı",
           "Masada ayırmak: depo {K} bölgeye bölünür ve her ürün kendi bölgesinin açık kolisine girer. Araba kolileri teker teker boşaltır; bir kolinin ürünleri birbirine yakın raflardadır."),
}


def _tam(x: float) -> int:
    """`rapor.s`'nin yuvarlaması (yarım yukarı)."""
    return int(Decimal(repr(float(x))).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _kucuk(ad: str) -> str:
    return ad[0].lower() + ad[1:]


# ---------------------------------------------------------------------------
# Çizim
# ---------------------------------------------------------------------------


def yollar(depo: dict, yuruyus: list[list[list[float]]]) -> list[list[list[float]]]:
    """Parça başına yolun köşeleri: masadan çıkar, gözleri sırayla gezer, her parça öncekinin bittiği yerden başlar, sonuncusu
    masaya döner. Koridor değişirken ön ya da arka ara geçitten hangisi kısaysa (eşitse ön) o kullanılır; masa ön geçidin
    önündedir. Aynı yönde yürürken uğranan göz köşe değildir."""
    masa, boy, simdi, sonuc = depo["masa"], depo["boy"], depo["masa"], []
    for i, gozler in enumerate(yuruyus):
        d = [simdi]
        for x, y in [*gozler, *([masa] if i == len(yuruyus) - 1 else [])]:
            x0, y0 = d[-1]
            if x != x0:
                ara = 0.0 if y0 + y <= 2 * boy - y0 - y else boy
                d += [[x0, ara], [x, ara]]
            d.append([x, y])
        simdi, kose = d[-1], d[:1]
        for p in d[1:]:
            if p == kose[-1]:
                continue
            if len(kose) > 1:
                a, b = kose[-2:]
                if any(a[e] == b[e] == p[e] and (b[1 - e] - a[1 - e]) * (p[1 - e] - b[1 - e]) > 0 for e in (0, 1)):
                    kose.pop()
            kose.append(p)
        sonuc.append(kose)
    return sonuc


def _boy(d: list[list[float]]) -> float:
    return sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(d, d[1:]))


def plan(demo: dict, kol: str, K: int) -> dict:
    """Kolun ilk arabası: anlatım, sayılar ve çizim."""
    depo, x, parti = demo["depo"], demo["kollar"][kol]["ilk"], demo["kollar"][kol]["parti"]
    yol = yollar(depo, x["yuruyus"])
    if abs(sum(map(_boy, yol)) - x["m"]) > METRE_PAYI:
        raise RuntimeError(f"{kol}: çizilen yol {sum(map(_boy, yol)):.3f} m, ölçülen {x['m']} m")
    s = rapor.s
    koli_adet, metre = f"{s(x['koli'])} koli, {s(x['adet'])} ürün", f"{s(x['m'], 1)} metre"
    parcali = len(yol) > 1
    return {"yontem": DUZENLER[kol[:2]][3].format(K=s(K)),
            "kosul": f"Örnek partinin ilk arabası: {koli_adet}, {metre}, {s(x['dk'], 1)} dakika yürüyüş. Partinin bütün ürünleri için {s(parti['tur'])} araba, {s(parti['m'], 1)} metre, "
                     f"{s(parti['dk'], 1)} dakika yürüyüş.",
            "baslik": f"Depo planında bir arabanın turu: {koli_adet}, {metre}. Noktalar ürünlerin bırakıldığı raflar. "
                      + ("Geniş soluk çizgiler kolilerin yürüyüşü, ince keskin çizgi ilk boşaltılan kolininki." if parcali else "Koliler birlikte boşaltılıyor; çizgi arabanın tek yürüyüşü."),
            "masa": {"ad": "İade masası", "rezerv_x": depo["rezerv_x"]}, "koridorlar": depo["koridor_x"], "raflar": depo["raf_y"], "boy": depo["boy"], "sevk": depo["masa"],
            "turlar": [{"yol": y, "gozler": [list(p) for p in dict.fromkeys(map(tuple, z))]} for y, z in zip(yol, x["yuruyus"], strict=True)], "ornek": 0}


# ---------------------------------------------------------------------------
# Sayfa
# ---------------------------------------------------------------------------


def hukum(x: dict) -> dict:
    """Üç düzenin sonucu, raporun kuralıyla: ilk ikinin farkı %2'nin altındaysa kazanan yoktur, ikisi berabere yazılır. Büyük
    kolide saatlerin neyi saymadığı da burada söylenir."""
    kosul = " Büyük kolide bir ürünü bulmanın uzaması bu saatlere katılmadı." if x["koli"] == "Büyük" else ""
    (_, ilk, ilki, _), (_, iki, _, _) = DUZENLER[x["ilk"]], DUZENLER[x["ikinci"]]
    if x["berabere"]:
        return {"soz": "Berabere", "ad": f"{_kucuk(ilk)} ile {_kucuk(iki)}",
                "not": f"Aralarında {rapor.s(x['ara'])} saat var; bu, toplamın yüzde {rapor.s(100 * sb.BERABERE_PAY)}'sinden az. Plan, saati az olan {ilki} gösterir.{kosul}"}
    return {"soz": "En az saatli düzen", "ad": _kucuk(ilk), "not": f"İkinci sıradaki {_kucuk(iki)} {rapor.s(x['ara'])} saat geride.{kosul}"}


def _koli(tip: str) -> str:
    return f"{'×'.join(f'{x:g}' for x in rapor.ls.KOLI_TIPLERI[tip][:3])} santimetre, dış hacmi {rapor.s(rapor.koli_dm3(tip))} litre"


def aciklama(v: rapor.Veri) -> list[str]:
    """Demonun altındaki paragraflar."""
    s, d, b = rapor.s, v.k["hikaye"]["demo"], v.k["bulma_basabas"]["manset"]
    buyuk = toplam(v.o["I2_buyuk"])
    araba, araba_buyuk = toplam(v.o["I1"]), toplam(v.o["I1_buyuk"])
    return [
        "Ek süre, işin tek açık koliyle yapılışına göre fazlasıdır. Masada ayıran kişi ürünü açık kolilerden doğru olanına koyar; soru, bunun tek açık koliye koymaktan kaç saniye uzun "
        "sürdüğüdür. Rafta arayan kişinin önünde arabanın bütün kolileri açıktır; soru, ürünü bulmanın tek açık kolide bulmaktan kaç saniye uzun sürdüğüdür. İkisi de ölçüm değil, "
        "varsayımdır. Kendi deponuzda ölçüp en yakın değeri seçin.",
        f"Orta koli {_koli('Orta')}; Büyük koli {_koli('Büyük')}. Ürünler ayrılmadan doldurulduğunda kapanan kolinin ortanca ağırlığı Orta'da {s(v.o['I2'].kg_medyan, 1)}, Büyük'te "
        f"{s(v.o['I2_buyuk'].kg_medyan, 1)} kilogramdır.",
        f"Kartlar tek bir arabanın değil, dizinin ölçtüğü bütün dönemin saatleridir: yayımlanan veride {s(v.k['pencere']['gun'])} gün, {s(v.kesif['adet'])} iade. Saate ayıklama, koliyi kapama, "
        f"yürüyüş ve seçtiğiniz ek süreler girer. İki fark kartında eksi, daha az saat demektir. Lumoda'nın bugünkü düzeni {s(toplam(v.o['I0']))} saat sürüyor: Orta koliler tek tek "
        f"rezerve, yani yedek malın durduğu yere, oradan da raflara taşınır. Yalnız araba, aynı kolileri arabayla taşımaktır: {s(araba)} saat. "
        "İki fark kartı da her zaman Orta kolili düzenlere göredir. Büyük'ü seçtiğinizde farkın bir bölümü kolinin kendisinden gelir: yalnız arabada Orta yerine Büyük koli kullanmak, tek başına "
        f"{rapor.isaretli(araba_buyuk - araba)} saat fark eder (büyük kolide ürünü bulmanın uzaması sayılmadan). İlk iki düzenin arası toplamın yüzde "
        f"{s(100 * sb.BERABERE_PAY)}'sinden azsa kazanan yoktur, berabere yazar.",
        "Büyük koliye daha çok ürün girer, bu yüzden aranan ürünü kolinin içinde bulmak uzayabilir. Bu uzama saatlerde sayılmaz. Ayırmadan taşırken büyük kolinin Orta koliye üstünlüğü, "
        f"bir ürünü bulmak {s(b['I2'], 1)} saniye uzarsa biter. Ek {s(sb.AYIRMA_SN)} saniyeyle masada ayıran Orta koliye üstünlüğü ise {s(b['I4'], 1)} saniye uzarsa biter."
        + (f" İki ek süre de {s(sb.AYIRMA_SN)} saniyeyken Büyük koliyle ayırmadan taşımak, Orta kolideki üç düzenden de az sürer: {s(buyuk)} saat. Görmek için Büyük'ü seçin."
           if buyuk < min(toplam(v.o[ad]) for ad in DUZENLER) else ""),
        f"Plan, depoya üstten bakıştır: {len(d['depo']['koridor_x'])} koridor ve aralarındaki raflar. İade masası sağ alttaki karedir; araba oradan çıkar, oraya döner. Her nokta bir ürünün "
        "bırakıldığı raf. Geniş soluk çizgilerin her biri bir kolinin yürüyüşüdür; aynı yerden ne kadar çok koli geçerse çizgi o kadar belirginleşir. İnce keskin çizgi ilk boşaltılan "
        "kolinindir. Rafta aramada koliler birlikte boşaltıldığından tek yürüyüş vardır. Sağdaki kesikli çerçeve rezervin başladığı yerdir.",
        f"Örnek parti, saat {rapor.SAAT_ADI.get(str(d['parti']), str(d['parti']))} kargosuyla gelen {s(d['adet'])} iadedir. Düzenlerin sonucu karşılaştırılmadan seçildi: ayırmadan taşınan ilk arabasının yolu, ilk "
        "arabası dolu olan partilerin ortancasına en yakın olan parti. İlk araba her düzende başka ürünler taşır; düzenleri karşılaştırırken partinin bütün arabalarına bakın. Dakikalar yalnız yürüyüştür, ek "
        "süreler içinde değildir.",
    ]


def uret(v: rapor.Veri, surum: str | None = None) -> dict:
    """Demo dosyasının içeriği: `{surum, parametreler, aciklama, sonuclar}`."""
    satir = {(x["ayirma_sn"], x["arama_sn"], x["koli"]): x for x in rapor.demo_sonuclari(v)}
    planlar = {kol: plan(v.k["hikaye"]["demo"], kol, v.K) for kol in {x["kol"] for x in satir.values()}}
    sonuclar = {}
    for a in rapor.DEMO_SN:
        for r in rapor.DEMO_SN:
            for koli, (tip, _) in KOLILER.items():
                x = satir[a, r, tip]
                sonuclar[f"{a}|{r}|{koli}"] = {
                    "ozet": {kart: _tam(x["toplam"][ad]) for ad, (kart, *_) in DUZENLER.items()} | {"lumoda_fark_saat": _tam(x["fark"]["I0"]), "araba_fark_saat": _tam(x["fark"]["I1"])},
                    "satirlar": [], "hukum": hukum(x), "plan": planlar[x["kol"]]}
    sn = {"degerler": list(rapor.DEMO_SN), "deger_etiketleri": {str(x): f"{x} sn" for x in rapor.DEMO_SN}}
    return {"surum": surum if surum is not None else _surum(),
            "parametreler": [{"ad": "ayirma", "etiket": "Masada ayırmanın ek süresi, ürün başına (tek açık koliye koymaya göre)", **sn, "baslangic": BASLANGIC[0]},
                             {"ad": "arama", "etiket": "Rafta aramanın ek süresi, ürün başına (tek açık kolide bulmaya göre)", **sn, "baslangic": BASLANGIC[1]},
                             {"ad": "koli", "etiket": "Koli", "degerler": list(KOLILER), "deger_etiketleri": {k: ad for k, (_, ad) in KOLILER.items()}, "baslangic": BASLANGIC[2]}],
            "aciklama": aciklama(v), "sonuclar": sonuclar}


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
        icerik = uret(rapor.oku(rapor.KOSU))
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

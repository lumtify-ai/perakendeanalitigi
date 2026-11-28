"""Demo kadranının senaryoları (elle koşulur; build'in parçası değil).

    cd vakalar/yasam-egrisi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py    # site/src/data/senaryolar/yasam-egrisi.json

**Kadran iki eksenli:** `kol` (eğri yöntemi) × `sezon` = 4 × 2 = 8 bileşim; anahtar `"<kol>|<sezon>"`.

`kol` **para kollarıdır** (`sabitler.PARA_KOLLARI`: E1, E2a, E2b, E3). E0 (ham satış) demoda yok:
para ızgarası E0'ı koşmaz (naif yol, yayımlanacak öneri değil), bu yüzden onun katkı kartı raporda
**yok** ve demo her hücrede aynı kart kümesini basmak zorunda. E0'ın doğruluk sayıları yazılarda ve
raporda duruyor.

`sezon` değerleri sezon kodu değil (`kis`, `yaz`): değer sayfanın HTML'inde radyo düğmesinin değeri
olarak durur ve sayfada sezon kodu geçmez (site yazım kuralı); etiketler mevsime görelidir.

**Her değer `cikti/rapor.txt`'ten okunur.** Bu dosya simülasyon koşmaz, veri okumaz, hesap da
yapmaz: raporun bastığı tabloların hücrelerini ayrıştırıp olduğu gibi taşır. Bir kart raporda
basılı değilse `RuntimeError`. Hane de raporun hanesidir (ölçüt oranları üç ondalık, para iki
ondalık): `tests/test_hikaye.py::test_demo_degerleri_rapordan` her değerin raporda **basıldığı
gibi** geçtiğini arar.

Kartlar (`KARTLAR`): dördü doğruluk (`WAPE`, `simetrik WAPE`, evre 2 yanlılığı, kuyruk ortalaması —
raporun `kol × ölçüt` tablosundan, yol 0), biri para (`opt` katkısı, yol 0). Dördüncü doğruluk
kartı kuyruk satırıdır: iki düzeltme adayını ölçütler aynı sıraya koymuyor ve demo bunu tek ekranda
göstermek için ölçütleri **yan yana** basar (rapordaki kural).

`surum` içeriğin özetidir (tarih ve commit yok): aynı girdiden iki üretim bayt bayt aynıdır.
"""

import argparse
import hashlib
import json
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

KOK = Path(__file__).resolve().parent
RAPOR = KOK / "cikti" / "rapor.txt"
DIZI = "yasam-egrisi"
HEDEF = KOK.parents[1] / "site" / "src" / "data" / "senaryolar" / f"{DIZI}.json"
BUTCE = 500 * 1024

KOLLAR = ("E1", "E2a", "E2b", "E3")
# demo değeri → raporun sezon başlığı (başlık sezon kodunu taşır, demo dosyası taşımaz)
SEZONLAR = {"kis": "AW24 (kış)", "yaz": "SS25 (yaz)"}
ANA_YOL = "yol 0"

PARAMETRELER = [
    {"ad": "kol", "etiket": "Eğri yöntemi", "degerler": list(KOLLAR),
     "deger_etiketleri": {"E1": "bugünkü yöntem", "E2a": "katmanlı bağ",
                          "E2b": "regresyonla arındırma", "E3": "kahin: gerçek eğri"}},
    {"ad": "sezon", "etiket": "Sezon", "degerler": list(SEZONLAR),
     "deger_etiketleri": {"kis": "kış sezonu", "yaz": "yaz sezonu"}},
]

# kart → raporun bloğu, o bloktaki sütunun **başlığı** ve basım hanesi. Sütun konumdan değil
# başlıktan bulunur (`hucre`): raporun tablosuna bir sütun eklenirse kart sessizce kayan bir
# hücreyi okumaz, başlık bulunamazsa `RuntimeError` verir.
KARTLAR = {
    "wape": {"blok": "kol × ölçüt", "sutun": "WAPE", "ondalik": 3},
    "simetrik_wape": {"blok": "kol × ölçüt", "sutun": "simetrik WAPE", "ondalik": 3},
    "evre2_yanlilik": {"blok": "kol × ölçüt", "sutun": "evre 2 yanlılığı", "ondalik": 3},
    "kuyruk_ort": {"blok": "kol × ölçüt", "sutun": "kuyruk ort |c÷t−1|", "ondalik": 3},
    "katki_mtl": {"blok": "`opt` katkısı (M TL)", "sutun": ANA_YOL, "ondalik": 2},
}

SAYI = re.compile(r"^[+−-]?\d{1,3}(?:\.\d{3})*(?:,\d+)?$")
# Tablo hücresi: tek boşluk sütun adının içinde olabilir, iki boşluk sütunu ayırır (`rapor.tablo`)
HUCRE = re.compile(r"[^ ](?:[^ ]| (?! ))*")


def anahtar(kol: str, sezon: str) -> str:
    return f"{kol}|{sezon}"


def _yuv(x: float, ondalik: int) -> Decimal:
    return Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-ondalik), rounding=ROUND_HALF_UP)


def turkce(x: float, ondalik: int) -> str:
    """Raporun sayı biçimi: binlik nokta, ondalık virgül, eksi işareti `−` (`rapor.s`)."""
    metin = f"{_yuv(x, ondalik):,.{ondalik}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return metin.replace("-", "−")


def sayi(metin: str) -> float:
    """Raporun bastığı sayıyı okur (binlik nokta atılır, ondalık virgül noktaya döner)."""
    return float(metin.replace("−", "-").replace(".", "").replace(",", "."))


def blok(rapor_metni: str, onek: str) -> str:
    """`--- <onek>…` ile açılan blok (bir sonraki `---` ya da `===` başlığına kadar); tek olmalı."""
    bulunan = []
    guncel = None
    for satir in rapor_metni.splitlines():
        if satir.startswith("--- ") or satir.startswith("=== "):
            if guncel is not None:
                bulunan.append("\n".join(guncel))
            guncel = [satir] if satir.startswith(f"--- {onek}") else None
            continue
        if guncel is not None:
            guncel.append(satir)
    if guncel is not None:
        bulunan.append("\n".join(guncel))
    if len(bulunan) != 1:
        raise RuntimeError(f"raporda `{onek}` bloğu {len(bulunan)} kez var (tam olarak bir olmalı)")
    return bulunan[0]


def _sutunlar(blok_metni: str, ilk_sutun: str) -> tuple[list[tuple[str, int]], str]:
    """(başlık, başlangıç konumu) çiftleri ve `ilk_sutun` ile açılan veri satırı. Tablo hücreleri
    `rapor.tablo` ile sola yaslanmış ve iki boşlukla ayrılmış: başlığın konumu satırın konumudur."""
    baslik = veri = None
    for satir in blok_metni.splitlines():
        parcalar = satir.split()
        if not parcalar:
            continue
        if baslik is None and satir.startswith("  ") and parcalar[0] == "kol":
            baslik = satir
        elif baslik is not None and parcalar[0] == ilk_sutun and satir.startswith("  "):
            veri = satir
            break
    if baslik is None or veri is None:
        raise RuntimeError(f"blokta `kol` başlığı ya da `{ilk_sutun}` satırı yok:\n{blok_metni}")
    return [(m.group(0), m.start()) for m in HUCRE.finditer(baslik)], veri


def hucre(blok_metni: str, ilk_sutun: str, sutun_basligi: str) -> str:
    """Bloğun `ilk_sutun` satırındaki `sutun_basligi` hücresi, raporun bastığı dizge hâliyle."""
    sutunlar, veri = _sutunlar(blok_metni, ilk_sutun)
    adlar = [ad for ad, _k in sutunlar]
    if adlar.count(sutun_basligi) != 1:
        raise RuntimeError(f"`{sutun_basligi}` sütunu başlıkta {adlar.count(sutun_basligi)} kez: {adlar}")
    i = adlar.index(sutun_basligi)
    son = sutunlar[i + 1][1] if i + 1 < len(sutunlar) else len(veri)
    deger = veri[sutunlar[i][1]:son].strip()
    if not SAYI.match(deger):
        raise RuntimeError(f"`{ilk_sutun}` / `{sutun_basligi}` hücresi sayı değil: {deger!r}")
    return deger


def ozet(rapor_metni: str, kol: str, sezon: str) -> dict:
    """Bir bileşimin kartları; her değer raporun bastığı hücredir (hanesi de raporun hanesi)."""
    cikti = {}
    for kart, tanim in KARTLAR.items():
        onek = f"{tanim['blok']} — {SEZONLAR[sezon]}"
        basili = hucre(blok(rapor_metni, onek), kol, tanim["sutun"])
        deger = sayi(basili)
        if turkce(deger, tanim["ondalik"]) != basili:
            raise RuntimeError(f"{kol}|{sezon} {kart}: raporun bastığı `{basili}` {tanim['ondalik']} "
                               f"ondalıkla `{turkce(deger, tanim['ondalik'])}` olarak kuruluyor")
        cikti[kart] = deger
    return cikti


def sonuclar(rapor_metni: str) -> dict:
    """`{"<kol>|<sezon>": {"ozet": {...}, "satirlar": []}}`, `PARAMETRELER` sırasıyla."""
    return {anahtar(kol, sezon): {"ozet": ozet(rapor_metni, kol, sezon), "satirlar": []}
            for kol in KOLLAR for sezon in SEZONLAR}


def _surum(govde: dict) -> str:
    m = json.dumps(govde, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(m.encode("utf-8")).hexdigest()[:12]


def oku_rapor(yol: Path = RAPOR) -> str:
    """`cikti/rapor.txt`; yoksa ya da taslaksa `RuntimeError` (taslak yazılara kaynak olamaz)."""
    yol = Path(yol)
    if not yol.is_file():
        raise RuntimeError(f"{yol} yok: önce `python rapor.py`")
    metin = yol.read_text(encoding="utf-8")
    if "TASLAK" in metin or "[eksik:" in metin:
        raise RuntimeError(f"{yol} taslak: demo dosyası yalnız tam rapordan yazılır")
    if "denetim tuttu" not in metin:
        raise RuntimeError(f"{yol} korunum sayımı taşımıyor: tam bir rapor değil")
    return metin


def uret(rapor_metni: str | None = None) -> dict:
    """Demo dosyasının içeriği: `{surum, parametreler, ikizler, sonuclar}`."""
    rapor_metni = oku_rapor() if rapor_metni is None else rapor_metni
    govde = {"parametreler": PARAMETRELER, "ikizler": {}, "sonuclar": sonuclar(rapor_metni)}
    return {"surum": _surum(govde), **govde}


def metin(icerik: dict) -> str:
    """JSON metni; bütçeyi (`BUTCE`) aşarsa `ValueError`."""
    m = json.dumps(icerik, ensure_ascii=False, indent=1)
    if len(m.encode("utf-8")) >= BUTCE:
        raise ValueError(f"senaryo dosyası bütçeyi aşıyor: {len(m.encode('utf-8'))} bayt ≥ {BUTCE}")
    return m


def yaz(icerik: dict | None = None, yol: Path = HEDEF) -> Path:
    """Demo dosyasını yazar (içerik verilmezse rapordan üretir)."""
    icerik = uret() if icerik is None else icerik
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(metin(icerik) + "\n", encoding="utf-8", newline="\n")
    return yol


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="senaryolar.py", description=__doc__.splitlines()[0])
    p.add_argument("--rapor", default=str(RAPOR), help="okunacak rapor (varsayılan cikti/rapor.txt)")
    a = p.parse_args(argv)
    print(f"yazıldı: {yaz(uret(oku_rapor(Path(a.rapor))))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

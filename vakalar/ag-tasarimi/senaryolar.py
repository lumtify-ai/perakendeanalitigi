"""Demo dosyası (elle koşulur; build'in parçası değil).

    cd vakalar/ag-tasarimi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py   # site/src/data/senaryolar/ag-tasarimi.json

Üç seçim: ağ, taşıma kuralı, mağazaların bağlandığı tesis. **Yalnız koşudan.** Girdi `cikti/kosu.json` ile `cikti/hikaye.json`'dur,
rapor gibi tazelik anahtarlarıyla okunur (`rapor.oku`: eskiyse çıkış 1); kol koşmaz. Kartlar ve hükümler raporun DEMO tablosunun
satırıdır (`rapor.demo_sonuclari`). Veriden yalnız mağaza ve tesislerin konumu okunur (yayımlanan `dugum` tablosu).

Harita (AgHaritasi.astro derleme anında SVG'ye çizer): konumlar bir kez `ag` alanında; her sonucun `dagitim`'i mağaza başına bir
hanedir. k, p: Gebze'den çoğunlukla kamyonla, parsiyelle. K, P: ikinci tesisten. -: malı olmayan mağaza.
"""

from __future__ import annotations

import json
import subprocess
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd
from perakende_veri.lojistik import sabitler as ls

import rapor
from ag_opt.kollar import HIZ, MALIYET

KOK = Path(__file__).resolve().parent
HEDEF = KOK.parents[1] / "site" / "src" / "data" / "senaryolar" / "ag-tasarimi.json"
BUTCE = 100 * 1024
BASLANGIC = ("gebze", "bugunku", HIZ)

# Sayfadaki anahtar → (koşudaki ağ, düğmedeki ad, ikinci tesisin düğümü)
AGLAR = {"gebze": ("Gebze", "Yalnız Gebze", None), "izmir": ("İzmir", "+ İzmir aktarma", "IZMIR"),
         "ankara_aktarma": ("Ankara aktarma", f"+ Ankara aktarma ({rapor.VARSAYIM})", "ANKARA"),
         "ankara_depo": ("Ankara depo", "+ Ankara depo", "ANKARA"), "adana": ("Adana", "+ Adana depo", "ADANA")}
KURALLAR = {"bugunku": ("lumoda", "Bugünkü"), "yuk": ("yuk", "Yüke göre")}
ATAMALAR = {HIZ: "En hızlı tesise", MALIYET: "En ucuz tesise"}
TESISLER = {"GEBZE": ("DEPO", "Gebze"), "IZMIR": ("IZMIR", "İzmir"), "ANKARA": ("ANKARA", "Ankara"), "ADANA": ("ADANA", "Adana")}


def _mtl(x: float) -> str:
    return rapor.s(abs(x) / 1e6, 1)


def _kart(x: float, ondalik: int) -> float:
    """Kartın değeri, raporun yuvarlamasıyla (yarım yukarı); sıfır işaretsiz."""
    return float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-ondalik), rounding=ROUND_HALF_UP)) + 0.0


def dugumler() -> pd.DataFrame:
    return pd.read_parquet(ls.CIKTI_DIZINI / "parquet" / "dugum.parquet", columns=["dugum_id", "enlem", "boylam"])


def konumlar(v: rapor.Veri, dugum: pd.DataFrame) -> dict:
    """[boylam, enlem], üç ondalık; mağazalar koşunun sırasıyla (bütün sonuçlarda aynı sıra)."""
    [sira] = {tuple(x["magaza"]["magaza_id"]) for x in v.k["demo"]}
    d = dugum.set_index("dugum_id")

    def nokta(kimlik: str) -> list[float]:
        return [round(float(d.boylam[kimlik]), 3), round(float(d.enlem[kimlik]), 3)]
    return {"magazalar": [nokta(m) for m in sira], "tesisler": {t: {"ad": ad, "nokta": nokta(kimlik)} for t, (kimlik, ad) in TESISLER.items()}}


# ---------------------------------------------------------------------------
# Metinler
# ---------------------------------------------------------------------------

KOSUL = "Bu sonuç, parsiyel firma söz verdiği gün varır ve tarifesi bugünkü gibi kalırsa geçerlidir."
TEK_TESIS = "Tek tesis olduğundan son seçim bir şey değiştirmez."


def _fark(net: float, hukum: str) -> str:
    """Raporun "ucuz" ve "pahalı"sı nete göredir; sayfada iyi ve kötü yazar, çünkü maliyeti artan ağın neti de iyi çıkabilir."""
    return "berabere" if hukum == "berabere" else f"net sonuç yılda {_mtl(net)} milyon TL daha {'iyi' if hukum == 'ucuz' else 'kötü'}"


def hukum(x: dict) -> dict:
    """Bugünkü ağa göre hüküm, raporunkidir. Tesis açan ağ, tesis açmadan kuralı değiştirmekle de karşılaştırılır: bugünkü ağdan ucuz
    görünmek tesisin kazandırdığını göstermez. Satışı tek yolda koşan sonuçta hüküm yoktur."""
    if x["kol"] == "A0":
        return {"soz": "Bugünkü ağ", "ad": "öbür sonuçlar buna göre ölçülür", "not": TEK_TESIS}
    notlar = []
    if x["hukum"] == "berabere":
        notlar.append(f"Net fark {rapor.isaretli(x['net'] / 1e6, 1)} milyon TL; hüküm vermeye yetecek kadar büyük değil ya da yönü denemeden denemeye değişiyor.")
    if not x["tam"]:
        notlar.append("Brüt kâr farkı ve net fark tek bir denemeden geliyor; başka bir denemede farklı çıkabilir.")
    elif x["hukum_a2"] and x["atama"]:
        notlar.append(f"Tesis açmadan yalnız kuralı değiştirmeye göre ise {_fark(x['net_a2'], x['hukum_a2'])}.")
    if x["ust_sinir"]:
        notlar.append("Deponun satışa etkisi üst sınırdır, net sonuç da en iyi halidir.")
    if x["asim"]:
        notlar.append(f"Tesis {rapor.s(x['hafta'])} haftanın {rapor.s(x['asim'])} tanesinde kapasitesini aşıyor; aşan malın ek gideri hesapta yok.")
    notlar.append(KOSUL)
    if not x["atama"]:
        notlar.append(TEK_TESIS)
    return {"soz": "Bugünkü ağa göre", "ad": _fark(x["net"], x["hukum"]) if x["tam"] else "hüküm yok, satış tek bir denemede ölçüldü", "not": " ".join(notlar)}


def aciklama(v: rapor.Veri, tek_var: bool) -> list[str]:
    """Demonun altındaki paragraflar."""
    s, sapma = rapor.s, rapor.tek_yol_sapmasi(v)
    gurultu = f" Tek deneme yanıltabilir: bütün denemelerde ölçülen ağlarda brüt kâr farkının denemeden denemeye standart sapması {_mtl(sapma[0])} ile {_mtl(sapma[1])} milyon TL arasında." if sapma else ""
    return [
        f"Bugünkü kuralda her tesis, {s(ls.PARSIYEL_ESIK_KM)} kilometreye kadar olan mağazalara kendi kamyonunu yollar; daha uzağa giden malı parsiyel firmaya, yani malı başka şirketlerin yüküyle aynı araçta "
        "taşıyan nakliyeciye verir. Yüke göre kuralda her seferden önce iki fiyat karşılaştırılır: o yükü kamyonla götürmenin planlanan bedeli ve parsiyel firmanın ücreti. Ucuz olan seçilir.",
        "Depo stok tutar. Aktarma tutmaz: mal Gebze'den gece gelir, sabah mağazalara dağıtılır. Ankara'daki aktarmanın giderleri ve kapasitesi veri setinde yoktur, bizim varsayımımızdır.",
        "En hızlı tesis, malı mağazaya en az günde ulaştırandır; gün eşitse yakın olan seçilir. En ucuz tesis, mağazanın şehrine yıl boyunca en az bedelle mal götürendir; şehirler ölçümden önceki bir dönemin "
        "teslimatlarıyla seçildi. Yalnız Gebze varken bu seçim bir şey değiştirmez.",
        f"Yıllık maliyete mağazaya taşıma, Gebze'den tesise taşıma, tesiste elden geçirme, tesisin sabit gideri ve açılış bedelinin yıllık payı girer. Sayılar {s(len(v.yollar))} denemenin medyanıdır; her denemede aynı dönem, trafiğin ve talebin şansı değiştirilerek yeniden ölçülür. "
        "Teslim günü hedeflenen gündür, bütün malın adetle ağırlıklı ortalaması alınır; yolda geciken kamyon sayılmaz. Net fark, maliyet farkından brüt kâr farkının çıkarılmasıdır; eksi, bugünkünden iyi demektir. Her kart ayrı bir medyan olduğundan net fark, öbür iki farktan "
        "hesaplanandan biraz ayrılabilir.",
        *([f"Bazı ağlarda satış tek bir denemede ölçüldü; bu sonuçların kartlarında tek yol yazar ve kazanan söylenmez. Onlarda maliyet yine bütün denemelerin medyanı, net fark ise o tek denemenindir; "
           f"ikisi birbirini tam tutmayabilir.{gurultu}"] if tek_var else []),
        "Depoların brüt kâr farkında en çok yazar: hesapta iki deponun stoğu ortak sayıldı. Gerçekte stok ikiye bölünür ve satış kazancı daha az olur.",
        "Haritada her işaret bir mağazadır; aynı şehirdekiler üst üste binmesin diye biraz aralandı. İçi boş işaret teslimatlarının yarıdan çoğu parsiyelle, içi dolu işaret en az yarısı kamyonla giden mağazadır.",
    ]


# ---------------------------------------------------------------------------
# Dosya
# ---------------------------------------------------------------------------


def _sonuc(x: dict, tesis: str | None) -> dict:
    notlar = {}
    ekler = [["en çok"] * x["ust_sinir"] + ["tek yol"] * (not x["tam"]), ["en iyi hali"] * x["ust_sinir"] + ["tek yol"] * (not x["tam"])]
    for kart, ek in zip(("brut_kar_farki_mtl", "ag_net_fark_mtl"), ekler):
        if ek:
            notlar[kart] = ", ".join(ek)
    return {"ozet": {"yillik_maliyet_mtl": _kart(x["maliyet"] / 1e6, 1), "maliyet_farki_mtl": _kart(x["maliyet_farki"] / 1e6, 1), "ort_teslim_gunu": _kart(x["gun"], 2),
                     "brut_kar_farki_mtl": _kart(x["kar"] / 1e6, 1), "ag_net_fark_mtl": _kart(x["net"] / 1e6, 1)},
            **({"notlar": notlar} if notlar else {}), "satirlar": [], "hukum": hukum(x), "dagitim": {**({"tesis": tesis} if tesis else {}), "magaza": x["dagitim"]}}


def satirlar(v: rapor.Veri) -> dict[str, dict]:
    """Sayfadaki anahtar → raporun DEMO satırı. Yalnız Gebze'de iki atama aynı satırdır."""
    satir = {(x["ag"], x["kural"], x["atama"]): x for x in rapor.demo_sonuclari(v)}
    return {f"{a}|{k}|{m}": satir[ag, kural, m if tesis else None] for a, (ag, _, tesis) in AGLAR.items() for k, (kural, _) in KURALLAR.items() for m in ATAMALAR}


def uret(v: rapor.Veri, dugum: pd.DataFrame, surum: str | None = None) -> dict:
    """Demo dosyasının içeriği: `{surum, parametreler, aciklama, ag, sonuclar}`."""
    satir = satirlar(v)
    sonuclar = {anahtar: _sonuc(x, AGLAR[anahtar.split("|")[0]][2]) for anahtar, x in satir.items()}
    etiketler = [("ag", "Ağ", {a: ad for a, (_, ad, _) in AGLAR.items()}), ("kural", "Taşıma kuralı", {k: ad for k, (_, ad) in KURALLAR.items()}),
                 ("atama", "Mağazalar hangi tesise bağlansın (ikinci tesis varsa)", ATAMALAR)]
    return {"surum": surum if surum is not None else _surum(),
            "parametreler": [{"ad": ad, "etiket": etiket, "degerler": list(d), "deger_etiketleri": dict(d), "baslangic": b} for (ad, etiket, d), b in zip(etiketler, BASLANGIC)],
            "aciklama": aciklama(v, not all(x["tam"] for x in satir.values())), "ag": konumlar(v, dugum), "sonuclar": sonuclar}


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
        icerik = uret(rapor.oku(rapor.KOSU), dugumler())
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

"""Demo dosyası (elle koşulur; build'in parçası değil).

    cd vakalar/ag-tasarimi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py   # site/src/data/senaryolar/ag-tasarimi.json

Üç seçim: ağ, taşıma kuralı, mağazaların bağlandığı tesis. **Yalnız koşudan.** Girdi `cikti/kosu.json`, `cikti/hikaye.json` ve
`cikti/ayni_mal.json`'dur, rapor gibi tazelik anahtarlarıyla okunur (`rapor.oku`: eskiyse çıkış 1); kol koşmaz. Kartlar raporun DEMO
tablosunun satırıdır (`rapor.demo_sonuclari`). Veriden yalnız mağaza ve tesislerin konumu okunur (yayımlanan `dugum` tablosu).

Satış tek sayıyla hüküm vermez: teslim gününü değiştiren ağda raporun üç ölçümü (`Veri.olcum`) yazılardaki adlarıyla yan yanadır, asıl
olan önceden yazılmış olandır. Koşulmayan ölçüm "bu bileşimde ölçmedik" der. Taban iki tanedir: bugünkü ağ ve düzeltilmiş ağ
(tek depo, yüke göre kural).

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

KOSUL = "Koşul: parsiyel firma malı söz verdiği gün getiriyor, tarifesi bugünkü gibi kalıyor."
TEK_TESIS = "Tek tesis olduğundan son seçim bir şey değiştirmez."
RAKIP = "Düzeltilmiş ağ tek depoyla çalışır, yalnız taşıma kuralı değişmiştir."
OLCULMEDI = "bu bileşimde ölçmedik"
# Raporun ölçümü (`Veri.olcum`) → yazılardaki adı
OLCUMLER = {"onceden": "Sonucu görmeden planladığımız ölçüm", "kal": "Sonradan eklediğimiz, aynı simülasyonun önceki yılı",
            "ayni": "Sonradan eklediğimiz, aynı iki yıl sabit siparişle"}
GUN_AYNI = "Mal mağazaya bugünkü günlerinde varıyor, satış değişmiyor."
BERABERE = "Berabere eşit demek değil, ayırt edemedik demek."
PARSIYELE = "Fatura bugünkünden düşük, çünkü bazı şehirlerin malı kamyondan parsiyele geçiyor; bunun için tesis gerekmez."  # raporun ZAYIF TABAN'ı
IZMIR_GUNU = "Bu, veri setinin gün kuralından geliyor: İzmir'deki tesis Gebze'den iki gün sayılıyor. Bir gün sayılsa bu aktarma gün kazandırabilirdi, satışını ölçmedik."  # raporun Gün çizgisi'si
GEC = "Mal bu ağda ortalama daha geç varıyor; tek senaryonun artısı da eksisi de kazanç ya da zarar sayılmaz."
EKSI = "Eksi sayı, erken gelen malın kârı düşürdüğünü göstermez."
EN_COK = "En çok: iki deponun stoğu tek havuz sayıldı, gerçekte bundan düşük beklenir."
YONSUZ = "fazla mı eksik mi, bilmiyoruz"


def _fatura(fark: float, hukum: str) -> str:
    """Günleri bugünküyle aynı olan ağda net fark faturanın farkıdır."""
    return "berabere" if hukum == "berabere" else f"yılda {_mtl(fark)} milyon TL {hukum}"


def _olculdu(v: rapor.Veri, kol: str, olcum: str) -> bool:
    """Ağın satışı bu ölçümle koştu mu? Koşulmayanda `olcum["ayni"]` okunmaz, başka ölçümün sayısını taşır."""
    return olcum == "onceden" or (olcum in v.olcum and (olcum != "ayni" or v.satis[kol]["kimlik"] in v.kosulan))


def hukum(v: rapor.Veri, x: dict, bugunku_gun: float) -> dict:
    """Kartların üstündeki hüküm; `kosul` altındaki küçük satırdır. Asıl taban düzeltilmiş ağdır: bugünkü ağdan ucuz görünmek tesisin kazandırdığını göstermez.
    Satışı tek senaryoda koşan sonuçta hüküm yoktur."""
    kol, a0, a2 = x["kol"], x["hukum"], x["hukum_a2"]
    if kol == "A0":
        return {"soz": "Bugünkü ağ", "ad": f"düzeltilmiş ağa göre {_fatura(x['net_a2'], a2)}", "not": TEK_TESIS, "kosul": f"{RAKIP} {KOSUL}"}
    if kol == "A2":
        return {"soz": "Düzeltilmiş ağ", "ad": f"bugünkü ağa göre {_fatura(x['net'], a0)}", "not": f"Tek depo, her seferden önce iki fiyat: yeni tesisin rakibi bu ağ. {TEK_TESIS}", "kosul": KOSUL}
    if v.ayni_gun(kol):
        ad, notlar = _fatura(x["net_a2"], a2), [f"Bugünkü ağa göre {_fatura(x['net'], a0)}" + ("; bu kazanç tesisten değil, düzeltilen kuraldan geliyor." if a0 == "ucuz" and a2 == "pahalı" and x["kural"] == "yuk" else ".")]
    elif not x["tam"]:
        ad, notlar = "hüküm yok, satışı tek senaryoda ölçtük", [PARSIYELE] * (x["kural"] == "lumoda" and x["maliyet_farki"] < 0 and x["gun"] > bugunku_gun)
    else:
        ek = [v.olcum[o].hukum(kol, "A2")[0] for o in ("kal", "ayni") if _olculdu(v, kol, o)]
        if ek == [a2, a2]:
            ad, notlar = f"üç ölçümde de {a2}", []
        else:
            ad = f"sonucu görmeden planladığımız ölçümde {a2}"
            notlar = [f"Sonradan eklediğimiz iki ölçümde {ek[0]}." if ek[0] == ek[1] else f"Sonradan eklediğimiz iki ölçümden önceki yılda {ek[0]}, sabit siparişle {ek[1]}."] if len(ek) == 2 else []
        notlar.append(f"Bugünkü ağa göre ilk ölçümde {a0}.")
    if x["asim"]:
        notlar.append(f"Tesis {rapor.s(x['hafta'])} haftanın {rapor.s(x['asim'])} tanesinde kapasitesini aşıyor; aşan malın ek gideri hesapta yok.")
    return {"soz": "Düzeltilmiş ağa göre", "ad": ad, "not": " ".join(notlar) or "Fatura farkı kartlarda; satışı katınca ne olacağını tek senaryo söyleyemez.", "kosul": f"{RAKIP} {KOSUL}"}


def satis(v: rapor.Veri, x: dict, bugunku_gun: float) -> dict | None:
    """Satışın üç ölçümü: `{satirlar: [{ad, deger, ek?, hukum}], not}`. Brüt kâr farkı bugünkü ağa göre, hüküm düzeltilmiş ağa göredir.
    Brüt kâr yalnız teslim gününe bağlıdır: günleri aynı olan ağlar aynı koşudur."""
    kol = x["kol"]
    if v.ayni_gun(kol):
        return None if kol == "A0" else {"satirlar": [], "not": " ".join([GUN_AYNI] + [IZMIR_GUNU] * (x["ag"] == AGLAR["izmir"][0]))}
    satir, eksi = [], False
    for o, ad in OLCUMLER.items():
        if not _olculdu(v, kol, o):
            satir.append({"ad": ad, "deger": "—", "hukum": OLCULMEDI})
            continue
        z = v if o == "onceden" else v.olcum[o]
        d = z.fark("kar", kol, "A0")
        ek = "tek senaryo" if not x["tam"] else YONSUZ if o == "ayni" and x["ust_sinir"] else None
        if o == "onceden" and x["tam"]:
            ek = (f"{rapor.im2(d['en_az'])} ile {rapor.im2(d['en_cok'])} arasında; {rapor.s(len(d['yollar']))} senaryonun {rapor.s(d['arti'])} tanesinde artı, {rapor.s(d['eksi'])} tanesinde eksi")
        eksi |= d["medyan"] < 0
        # Sabit siparişte iki sapma ters yönedir, orada "en çok" yazılmaz (raporun kuralı).
        satir.append({"ad": ad, "deger": "en çok " * (x["ust_sinir"] and o != "ayni") + rapor.im2(d["medyan"]), **({"ek": ek} if ek else {}), "hukum": z.hukum(kol, "A2")[0] if x["tam"] else "hüküm yok"})
    gec = x["gun"] > bugunku_gun
    notlar = [BERABERE] * ("berabere" in (x["hukum"], *(z["hukum"] for z in satir))) + [EKSI] * (eksi and not gec) + [EN_COK] * x["ust_sinir"] + ["Tek senaryodan hüküm çıkmaz."] * (not x["tam"]) + [GEC] * gec
    return {"satirlar": satir, "not": " ".join(notlar)}


def aciklama(v: rapor.Veri, tek_var: bool) -> list[str]:
    """Haritanın altındaki "Hesabın ayrıntısı" kutusunun paragrafları."""
    s = rapor.s
    return [
        f"Bugünkü kuralda her tesis, {s(ls.PARSIYEL_ESIK_KM)} kilometreye kadar olan mağazalara kendi kamyonunu yollar; daha uzağa giden malı parsiyel firmaya, yani malı başka şirketlerin yüküyle aynı araçta "
        "taşıyan nakliyeciye verir. Yüke göre kuralda her seferden önce iki fiyat karşılaştırılır: o yükü kamyonla götürmenin planlanan bedeli ve parsiyel firmanın ücreti. Ucuz olan seçilir.",
        "Depo stok tutar. Aktarma tutmaz: mal Gebze'den gece gelir, sabah mağazalara dağıtılır. Ankara'daki aktarmanın giderleri ve kapasitesi veri setinde yoktur, bizim varsayımımızdır.",
        "En hızlı tesis, malı mağazaya en az günde ulaştırandır; gün eşitse yakın olan seçilir. En ucuz tesis, mağazanın şehrine yıl boyunca en az bedelle mal götürendir; şehirler ölçümden önceki bir dönemin "
        "teslimatlarıyla seçildi. Yalnız Gebze varken bu seçim bir şey değiştirmez.",
        f"Yıllık faturaya mağazaya taşıma, Gebze'den tesise taşıma, tesiste elden geçirme, tesisin sabit gideri ve açılış bedelinin yıllık payı girer. Faturayı {s(len(v.yollar))} kez ölçtük, her seferinde yoldaki trafiğin ve "
        "boşaltmanın şansını değiştirdik; sayılar medyandır. Teslim günü hedeflenen gündür, bütün malın adetle ağırlıklı ortalaması alınır; yolda geciken kamyon sayılmaz. "
        "Yazılardaki kazanılan gün yalnız mağazada satılanın yerine giden maldan sayılır, bu yüzden buradaki farktan biraz ayrılabilir. "
        "Gün veri setinin kuralıdır, kuş uçuşu uzaklıkla basamak basamak artar: Ankara'daki tesis Gebze'den bir gün, İzmir'deki iki gün sayılır.",
        f"Satışı {s(len(v.yollar))} ayrı talep senaryosuyla baştan sona yeniden simüle ettik; ağlar arasında değişen yalnız teslim günüdür. Tablodaki sayı brüt kârın bugünkü ağa göre değişimidir, senaryoların medyanıdır. "
        "Hüküm, bu değişimi faturadaki farktan düşünce ağın düzeltilmiş ağın yanında nerede durduğunu söyler. Senaryoların hepsi aynı yönü göstermiyorsa ya da fark düzeltilmiş ağın faturasının yanında çok küçükse berabere deriz.",
        "Sonradan eklediğimiz iki ölçümü, ilkinin sonucu senaryodan senaryoya çok oynadığı için ekledik; onun yerine geçmezler. Önceki yıldan yalnız satışı aldık; erken gelen malın etkisi o yıl henüz birikmemiş olabilir. "
        "Sabit siparişte, her sezon satılan ürünlerin depo siparişini bugünkü ağınkine sabitledik: mal hızlı satılsa da depoya fazlası gelmiyor. "
        "Bu yüzden iki ölçüm de aktarmada hızın getirisini az gösterebilir. Depolarda tek havuz sayılan stok ters yöne çeker, ikisinin toplamının yönünü bilmiyoruz; \"en çok\" yalnız stoğu anlatır.",
        *([f"Bugünkü kuralla kurulup teslim gününü değiştiren ağlardan en ucuz tesise bağlananlarda satışı tek senaryoda ölçtük, bu yüzden hüküm vermedik. Sabit siparişli ölçümü onlarda hiç yapmadık; tabloda \"{OLCULMEDI}\" yazan yerler bunlardır."] if tek_var else []),
        "Haritada her işaret bir mağazadır; aynı şehirdekiler üst üste binmesin diye biraz aralandı. İçi boş işaret teslimatlarının yarıdan çoğu parsiyelle, içi dolu işaret en az yarısı kamyonla giden mağazadır.",
    ]


# ---------------------------------------------------------------------------
# Dosya
# ---------------------------------------------------------------------------


def _sonuc(v: rapor.Veri, x: dict, tesis: str | None, bugunku_gun: float) -> dict:
    uc = satis(v, x, bugunku_gun)
    return {"ozet": {"yillik_fatura_mtl": _kart(x["maliyet"] / 1e6, 1), "bugunku_farki_mtl": _kart(x["maliyet_farki"] / 1e6, 1),
                     "duzeltilmis_farki_mtl": _kart(v.fark("tl", x["kol"], "A2")["medyan"] / 1e6, 1), "ort_teslim_gunu": _kart(x["gun"], 2)},
            "satirlar": [], "hukum": hukum(v, x, bugunku_gun), **({"satis": uc} if uc else {}), "dagitim": {**({"tesis": tesis} if tesis else {}), "magaza": x["dagitim"]}}


def satirlar(v: rapor.Veri) -> dict[str, dict]:
    """Sayfadaki anahtar → raporun DEMO satırı. Yalnız Gebze'de iki atama aynı satırdır."""
    satir = {(x["ag"], x["kural"], x["atama"]): x for x in rapor.demo_sonuclari(v)}
    return {f"{a}|{k}|{m}": satir[ag, kural, m if tesis else None] for a, (ag, _, tesis) in AGLAR.items() for k, (kural, _) in KURALLAR.items() for m in ATAMALAR}


def uret(v: rapor.Veri, dugum: pd.DataFrame, surum: str | None = None) -> dict:
    """Demo dosyasının içeriği: `{surum, parametreler, aciklama, ag, sonuclar}`."""
    satir = satirlar(v)
    [bugunku_gun] = {x["gun"] for x in satir.values() if x["kol"] == "A0"}
    sonuclar = {anahtar: _sonuc(v, x, AGLAR[anahtar.split("|")[0]][2], bugunku_gun) for anahtar, x in satir.items()}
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
        v = rapor.oku(rapor.KOSU)
        if v.am is None:
            raise rapor.Eksik("cikti/ayni_mal.json yok: demo üç satış ölçümünü yan yana yazar; önce: python -m ag_opt.ayni_mal_kosucu")
        icerik = uret(v, dugumler())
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

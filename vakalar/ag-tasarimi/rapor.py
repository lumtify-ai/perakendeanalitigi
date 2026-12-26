"""Ağ Tasarımı dizisinin (5 yazı) yayımlanacak BÜTÜN sayıları buradan basılır.

    cd vakalar/ag-tasarimi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m ag_opt.kosucu kalibre manset pazartesi duyarlilik olc
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m ag_opt.hikaye
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m ag_opt.ayni_mal_kosucu
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt

Yazıya yeni bir sayı girmeden önce buraya eklenir; `sayi_denetimi.py` yazılardaki her sayıyı `cikti/rapor.txt`'te arar. Girdi
`cikti/kosu.json` ile `cikti/hikaye.json`'dur; ZAYIF TABAN farkı şehirlere ayırırken saklanan ağ ölçümlerinin mağaza tablolarını da okur
(`cikti/olcum/`), BİR GÜN KAÇA'nın "Gün çizgisi" ise veri setinden uzaklıkları ve penceredeki teslimatı (`gun_cizgisi.py`). Bu dosya kol
koşmaz. Biri yoksa, başka kodla ya da veriyle
yazılmışsa ya da korunum düşerse stdout'a tek satır gitmez, mesaj stderr'e, çıkış 1. `cikti/ayni_mal.json` (manşetten sonra eklenen
ölçüm) yoksa AYNI MAL bölümü "bekliyor" der, gerisi aynıdır; varsa ama eskiyse o da çıkış 1. O ölçümün 2023'ü yalnız koşu
kayıtlarındadır (`cikti/ayni_mal/`), oradan toplanır.

Tanımlar:
- **İki taban**: her karşılaştırma A0'a (bugünkü ağ) ve A2'ye (kuralı düzeltilmiş bugünkü ağ) göredir. Maliyette artı, pahalıdır.
- **Maliyet farkı** on yolda eşleşik farkların medyanıdır. **Satış farkı** medyan, en az, en çok ve işaret sayısıyla yazılır.
- **Net farkı** = maliyet farkı − brüt kâr farkı, yol yol. Hükmü `hukum` verir (`secim.berabere`); satışı bütün yollarda koşmayan
  kolun hükmü yoktur.
- **Aynı mal** hükmü tek başına taşımaz: AYNI MAL bölümü üç ölçümü yan yana koyar ve yalnız birleştiklerini söyler.
- "Pahalı", "ucuz", "berabere", "karşılıyor" diyen her cümle o anki sayılardan kurulur: sonuç dönerse cümle de döner.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import statistics
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
from perakende_veri.lojistik import sabitler as ls
from perakende_veri.v4 import sabitler as v4s

import gun_cizgisi
from ag_opt import ayni_mal_kosucu, hikaye, kosucu, secim, topla
from ag_opt import sabitler as sb
from ag_opt.kollar import ADAYLAR, HIZ, KOLLAR, KONTROL, MALIYET, MERDIVEN

KOSU = Path(__file__).resolve().parent / "cikti" / "kosu.json"
TESISLI = tuple(ad for ad in MERDIVEN if len(KOLLAR[ad].tesis) > 1)
ZAYIF = tuple(ad for ad in KONTROL if KOLLAR[ad].kural == "lumoda")
COKLU = tuple(ad for ad in KONTROL if len(KOLLAR[ad].tesis) > 2)
SINIR_KOSULARI = {"bir_gun": "bütün mağazalara 1 günde", "uc_gun": "bütün mağazalara 3 günde",
                  "geciken": "geciken mağazalara habersiz bir gün geç", "hepsi_gec": "bütün mağazalara habersiz bir gün geç"}
KALEMLER = {"yillik_son_ayak_tl": "son ayak", "yillik_ana_hat_tl": "ana hat", "yillik_el_degistirme_tl": "elden geçirme",
            "yillik_sabit_tl": "sabit gider", "yillik_acilis_tl": "açılış payı"}
VARSAYIM = "bizim varsayımımız"
GUN_KURALI = "veri setinin gün kuralıyla"  # İzmir aktarması bu kural yüzünden gün kazandırmaz (`_gun_cizgisi`)
KOSUL = "[parsiyel söz verdiği gün varır ve tarifesi bugünkü kalırsa]"
# Rota dizisinin sınanan cümlesi, `arac-ve-yukleme.mdx`'ten harfi harfine
ROTA_CUMLESI = "birleştirmeden sonra araçta ve parsiyelde aranacak büyük bir para kalmıyor, en azından bu tarifeyle"
# AYNI MAL'ın neden cümlesi, sonuç gelmeden yazılan eşikler: (devamlının oynamadaki payı en az, aynı malla kalan sapma en çok)
NEDEN_COGU, NEDEN_KISMI = (0.75, 0.5), (0.5, 0.75)
_TESIS_ADI = {"GEBZE": "Gebze", "IZMIR": "İzmir", "ANKARA": "Ankara", "ADANA": "Adana"}
_TUR = {"IZMIR": "aktarma", "ANKARA": "depo", "ADANA": "depo"}
_YONTEM = {"A0": "Lumoda (tek şehir, 830 km)", "A2": "Yüke göre (tek şehir)", "K3": "K3 birleştirme", "K5": "K5 birleşik yöntem",
           "K5_yuk": "K5 + yüke göre"}


class Eksik(Exception):
    """Raporun dayandığı girdi yok ya da eski (stderr, çıkış 1)."""


# ---------------------------------------------------------------------------
# Biçim (yan vakaların raporlarının kuralları)
# ---------------------------------------------------------------------------


def _yok(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def _sifir_mi(metin: str) -> bool:
    return not metin.strip("−-+0.,")


def s(x, ondalik: int = 0) -> str:
    """Türkçe sayı, yarım yukarı: 1.234.567 · 0,55 · −3,2 (yuvarlanınca sıfır olan negatif işaretsiz)."""
    if _yok(x):
        return "—"
    x = Decimal(repr(float(x)) if isinstance(x, float) else str(x)).quantize(Decimal(1).scaleb(-ondalik), rounding=ROUND_HALF_UP)
    metin = f"{x:,.{ondalik}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return metin.lstrip("-") if _sifir_mi(metin) else metin.replace("-", "−")


def isaretli(x, ondalik: int = 0) -> str:
    metin = s(x, ondalik)
    return metin if metin[0] in "−—" or _sifir_mi(metin) else "+" + metin


def yd(x, ondalik: int = 1) -> str:
    """Yüzde, x orandır: 0,01234 → %1,2; negatif → −%3,2."""
    if _yok(x):
        return "—"
    metin = s(100 * x, ondalik)
    return "−%" + metin[1:] if metin.startswith("−") else "%" + metin


def iyd(x, ondalik: int = 1) -> str:
    metin = yd(x, ondalik)
    return metin if metin[0] in "−—" or _sifir_mi(metin[1:]) else "+" + metin


def m2(x) -> str:
    """Tabloların milyon TL'si, iki ondalık."""
    return s(None if _yok(x) else x / 1e6, 2)


def im2(x) -> str:
    return isaretli(None if _yok(x) else x / 1e6, 2)


def _ondalik(x: float) -> int:
    return 1 if abs(x) >= 0.995e6 else 2


def m(x) -> str:
    """Cümlelerin milyon TL'si: bir ondalık, 1 milyonun altında iki."""
    return "—" if _yok(x) else s(x / 1e6, _ondalik(x))


def im(x) -> str:
    return "—" if _yok(x) else isaretli(x / 1e6, _ondalik(x))


def bolum(metin: str) -> None:
    print(f"\n=== {metin} ===")


def alt(metin: str) -> None:
    print(f"\n--- {metin} ---")


def yaz(metin: str) -> None:
    print(f"  {metin}")


def tablo(basliklar: Sequence[str], satirlar: Sequence[Sequence[str]]) -> None:
    gen = [max(map(len, sutun)) for sutun in zip(basliklar, *satirlar, strict=True)]
    for r in (basliklar, *satirlar):
        print("  " + "  ".join(c.ljust(g) for c, g in zip(r, gen)).rstrip())


def liste(x: Iterable[str]) -> str:
    """a, b ve c"""
    *bas, son = x
    return f"{', '.join(bas)} ve {son}" if bas else son


# ---------------------------------------------------------------------------
# Kollar
# ---------------------------------------------------------------------------


def tesis_adi(t: str, aktarma: bool = False) -> str:
    return f"Ankara aktarma ({VARSAYIM})" if aktarma else f"{_TESIS_ADI[t]} {_TUR[t]}"


def ad_(kol: str) -> str:
    """Kolun okunur adı. Ankara aktarma hiçbir yerde etiketsiz yazılmaz."""
    if kol in SINIR_KOSULARI:
        return SINIR_KOSULARI[kol]
    t = KOLLAR[kol]
    if kol == "geriye":
        return "Geriye bakınca"
    if len(t.tesis) == 1:
        return {"A0": "A0 Lumoda", "A1": "A1 Sınır", "A2": "A2 Yüke göre"}[kol]
    if len(t.tesis) > 2:
        return " + ".join(tesis_adi(x) for x in t.tesis[1:])
    no = kol.split("_")[0].removesuffix("x")
    return f"{no} {tesis_adi(t.tesis[1], t.aktarma)}, {'hızlı' if t.atama == HIZ else 'ucuz'}" + (", bugünkü kural" if t.kural == "lumoda" else "")


def depolu(kol: str) -> bool:
    """Stok tutan bir ikinci tesisi olan kol: satış etkisi üst sınırdır."""
    return kol in KOLLAR and not KOLLAR[kol].aktarma and any(_TUR.get(t) == "depo" for t in KOLLAR[kol].tesis)


def ust_sinir(v: Veri, kol: str) -> bool:
    """Satış etkisi üst sınır mı: raporda yalnız bu sözle, "en çok" yolların en yükseğiyle karışmasın."""
    return v.ust and depolu(kol) and not v.ayni_gun(kol)


def ust_(v: Veri, kol: str, metin: str) -> str:
    return f"{metin} (üst sınır)" if ust_sinir(v, kol) else metin


def yayilim(v: Veri, kol: str, d: Mapping) -> str:
    """Tablo hücresi: medyan (yollarda en düşük … en yüksek; iki işaretin yol sayısı)."""
    ek = ["üst sınır"] * ust_sinir(v, kol) + ([f"{im2(d['en_az'])} … {im2(d['en_cok'])}", f"{s(d['arti'])} artı, {s(d['eksi'])} eksi"] if len(d["yollar"]) > 1 else [])
    return im2(d["medyan"]) + (f" ({'; '.join(ek)})" if ek else "")


# ---------------------------------------------------------------------------
# Hesaplar (yalnız kosu.json ve hikaye.json'dan)
# ---------------------------------------------------------------------------


def _yollu(d: Mapping) -> dict[int, object]:
    """JSON'da metin olan yol numaraları."""
    return {int(y): x for y, x in d.items()}


class Veri:
    def __init__(self, k: dict, h: dict):
        self.k, self.h, kal = k, h, k["kalibrasyon"]
        self.yollar = tuple(k["parametreler"]["YOLLAR"])
        self.gun = k["pencere"]["gun"]
        self.secilen, self.ag = kal["secilen"], kal["secilen"]["ag"]
        self.ozet = {ad: _yollu(x["maliyet"]["ozet"]) for ad, x in k["kollar"].items()}
        self.satis = {ad: {**x, **{t: _yollu(x[t]) for t in ("yillik", "brut_kar", "sevk_orani")}} for ad, x in k["satis"].items()}
        self.kar = {ad: _yollu(x["brut_kar_farki"]["yollar"]) for ad, x in k["satis"].items()}
        net = {ad: topla.netler({y: SimpleNamespace(ozet=z) for y, z in o.items()},
                                {"sevk_orani": self.satis[ad]["sevk_orani"], "brut_kar_farki": {"yollar": self.kar[ad]}}) for ad, o in self.ozet.items()}
        self.tl = {ad: x["maliyet"] for ad, x in net.items()}
        self.net = {ad: x["net"] for ad, x in net.items()}
        self.olcekli = [ad for ad, x in net.items() if x["olcekli"]]
        self.a2 = statistics.median(z["yillik_tl"] for z in self.ozet["A2"].values())
        self.am: dict | None = None  # ayni_mal.json, kayıtlarından toplanan `kayit` ile
        self.olcum: dict[str, Veri] = {}  # AYNI MAL'ın yan yana koyduğu üç satış ölçümü; ağlar ve maliyetler aynıdır
        self.kosulan: set[str] = set()  # aynı malla koşulan gün vektörlerinin kimlikleri; ötekilerin `olcum["ayni"]`si okunmaz
        self.ust = True  # depoların satış etkisine "üst sınır" yazılır mı
        self.olcumler: Path | None = None  # saklanan ağ ölçümlerinin dizini, manşet penceresi
        self._magaza: dict[tuple[str, int], pd.DataFrame] = {}
        self._cizgi = None

    def cizgi(self):
        """Gün çizgisinin okuduğu tablolar (`gun_cizgisi.oku`), manşet penceresi; ilk istendiğinde okunur."""
        if self._cizgi is None:
            try:
                self._cizgi = gun_cizgisi.oku(self.k["pencere"]["bas"], self.k["pencere"]["bit"])
            except FileNotFoundError as e:
                raise Eksik(f"veri seti yok ({e}); önce: python -m perakende_veri.lojistik.uret") from e
        return self._cizgi

    def magaza(self, ad: str, yol: int) -> pd.DataFrame:
        """Kolun o yoldaki saklanan mağaza tablosu (`olcu.Olcum.magaza`), mağaza sırasıyla; TL'ler dönem toplamıdır."""
        if (ad, yol) not in self._magaza:
            y = self.olcumler / kosucu.ag_isi(ad, yol, self.secilen).dosya
            if not y.exists():
                raise Eksik(f"{y} yok; önce: python -m ag_opt.kosucu manset")
            self._magaza[ad, yol] = pd.DataFrame(json.loads(y.read_text(encoding="utf-8"))["magaza"]).set_index("magaza_id").sort_index()
        return self._magaza[ad, yol]

    def ayni_mal_ekle(self, am: dict) -> None:
        self.am, sat = am, self.k["satis"]
        kal = {ad: x | {"brut_kar_farki": topla.dagilim(_kal_kar(self, ad))} for ad, x in sat.items()}
        # günleri aynı olan ağın satışı aynı koşudur: bugünkü kuralla kurulan hızlı ağ da ölçülmüş sayılır
        kosulan = {sat[ad]["kimlik"]: x["toplam"] for ad, x in am["satis"].items() if ad in sat}
        ayni = {ad: x | (am["satis"][ad]["toplam"] if ad in am["satis"] else kosulan.get(x["kimlik"], {})) for ad, x in sat.items()}
        self.kosulan = set(kosulan)
        self.olcum = {ad: Veri(self.k | {"satis": x}, self.h) for ad, x in (("onceden", sat), ("kal", kal), ("ayni", ayni))}
        self.olcum["ayni"].ust = False  # orada ikinci bir sapma ters yöne iter, toplamının yönü bilinmez

    def medyan(self, ad: str, alan: str) -> float:
        return statistics.median(z[alan] for z in self.ozet[ad].values())

    def maliyet(self, ad: str) -> float:
        return statistics.median(self.tl[ad].values())

    def fark(self, tur: str, a: str, b: str) -> dict:
        """`a` eksi `b`, ikisinin de ölçüldüğü yollarda (`topla.dagilim`). `tur`: tl, kar, net."""
        x, y = getattr(self, tur)[a], getattr(self, tur)[b]
        return topla.dagilim({yol: x[yol] - y[yol] for yol in x if yol in y})

    def gun_kazanci(self, a: str, b: str = "A2") -> float:
        """Ortalama replenishment gününün kısalması, hedef günden."""
        return self.repl_gun(b) - self.repl_gun(a)

    def repl_gun(self, ad: str) -> float:
        return {"bir_gun": 1.0, "uc_gun": 3.0}.get(ad) or self.ozet[ad][0]["repl_gun"]

    def tam(self, ad: str) -> bool:
        """Satışı bütün yollarda koştu mu?"""
        return set(self.kar[ad]) == set(self.yollar)

    def hukum(self, a: str, b: str) -> tuple[str, str]:
        """(hüküm, gerekçe). Hüküm: ucuz, pahalı, berabere ya da yok."""
        if not (self.tam(a) and self.tam(b)):
            return "yok", "satışı yalnız yol 0'da koştu"
        esit, neden = secim.berabere([self.net[a][y] for y in self.yollar], [self.net[b][y] for y in self.yollar], self.a2)
        if esit:
            return "berabere", _neden(neden)
        return ("ucuz" if self.fark("net", a, b)["medyan"] < 0 else "pahalı"), ""

    def ayni_gun(self, ad: str) -> bool:
        """Kolun günleri bugünkünün aynısı: satışı aynı koşudur."""
        return self.satis[ad]["kimlik"] == self.satis["A0"]["kimlik"]


def _neden(x: Iterable[str]) -> str:
    """Berabere gerekçesi, okurun bildiği adla: `secim`'in "yalnız Gebze"si A2'dir."""
    return "; ".join(x).replace("yalnız Gebze'nin", "A2 maliyetinin")


def isaret(d: Mapping) -> str:
    return f"{s(len(d['yollar']))} yolun {s(d['arti'])} tanesinde artı, {s(d['eksi'])} tanesinde eksi"


def karisik(d: Mapping) -> bool:
    """Fark yolların hepsinde aynı işarette değil: medyanı bir oranın payı ya da paydası olamaz."""
    return max(d["arti"], d["eksi"]) < len(d["yollar"])


def kar_hucre(v: Veri, ad: str) -> str:
    """Tabloda brüt kâr farkı."""
    return im2(0) if v.ayni_gun(ad) else yayilim(v, ad, topla.dagilim(v.kar[ad]))


def satis_metni(v: Veri, ad: str, d: Mapping | None = None) -> str:
    """Brüt kâr farkının tek yazımı: yayılımı söylenmeden yazılmaz."""
    if ad in KOLLAR and v.ayni_gun(ad):
        return "brüt kâr farkı 0 (günler bugünküyle aynı, satış koşusu ortak)"
    d, ust = d or topla.dagilim(v.kar[ad]), "üst sınır; " if ust_sinir(v, ad) else ""
    if len(d["yollar"]) == 1:
        return f"brüt kâr farkı {im(d['medyan'])} milyon TL ({ust}yalnız yol 0; tek yol, hüküm verilmez)"
    return f"brüt kâr farkı {im(d['medyan'])} milyon TL ({ust}medyan; yollarda {im(d['en_az'])} ile {im(d['en_cok'])} arasında, {isaret(d)})"


def hukum_metni(v: Veri, a: str, b: str) -> str:
    h, neden = v.hukum(a, b)
    return {"yok": f"hüküm yok ({neden})", "berabere": f"BERABERE ({neden})"}.get(h, f"{b}'{'a' if b == 'A0' else 'ye'} göre {h}")


def olcek_notu(v: Veri, adlar: Iterable[str]) -> None:
    if x := [ad_(ad) for ad in adlar if ad in v.olcekli]:
        yaz(f"şu ağların toplamı, sevk ettikleri adetle orantılı düzeltildi (kalemleri düzeltilmemiştir): {'; '.join(x)}")


def yil_carpani(v: Veri) -> float:
    return 365 / v.gun


def oku(yol: Path) -> Veri:
    yan = yol.with_name("hikaye.json")
    for y, komut in ((yol, f"kosucu {' '.join(kosucu.BLOKLAR)}"), (yan, "hikaye")):
        if not y.exists():
            raise Eksik(f"{y} yok; önce: python -m ag_opt.{komut}")
    (k, h), bugun = (json.loads(y.read_text(encoding="utf-8")) for y in (yol, yan)), kosucu.anahtarlar()
    eski = [ad for ad, x in bugun.items() if k["anahtarlar"].get(ad) != x]
    eski += [f"{ad}.json" for ad, d in (("kosu", k), ("kalibrasyon", k["kalibrasyon"])) if d.get("anahtar") != bugun[ad]]
    eski += ["hikaye.json"] * (h.get("anahtar") != hikaye.anahtar())
    if eski:
        raise Eksik(f"{yol} eski: {', '.join(eski)} anahtarı bugünkünden farklı")
    v, am = Veri(k, h), yol.with_name("ayni_mal.json")
    v.olcumler = yol.parent / "olcum" / bugun["olcum"] / "manset"
    if am.exists():
        x, kosucu_ = json.loads(am.read_text(encoding="utf-8")), SimpleNamespace(anahtarlar=bugun)
        if x.get("anahtar") != ayni_mal_kosucu.sonuc_anahtari(kosucu_):
            raise Eksik(f"{am} eski: anahtarı bugünkünden farklı; önce: python -m ag_opt.ayni_mal_kosucu")
        v.ayni_mal_ekle(x | {"kayit": _kayitlar(v, x, yol.parent / "ayni_mal" / ayni_mal_kosucu.anahtar(kosucu_) / x["kapsam"]["pencere"][1])})
    return v


def _kayitlar(v: Veri, am: Mapping, dizin: Path) -> dict:
    """Aynı mal koşularının saklanan günlüklerinden: koşu -> dilim (`kal`: 2023; `pencere`: manşet; `hepsi`: 2023'ten manşetin sonuna)
    -> grup -> yol -> yıllık brüt kâr (`kar`), satılan adet (`adet`, iadeler düşülmüş), karşılanmayan talep (`kayip`). `ayni_mal.json` yalnız manşeti taşır. `giren`: A0'da ve motorun "hepsi 1 gün"ünde simülasyonun
    başından beri depoya varan devamlı adet (kusurlusu ayıklanmadan); `siparis_tutar`: A0'ın siparişleri `ayni_mal.json`'daki sayımı verir. Kaydın yolu ve
    imzası istenenle karşılaştırılır (`kimlik`)."""
    kal, pencere = v.k["kalibrasyon"]["pencere"], am["kapsam"]["pencere"]
    dilim = {"kal": kal, "pencere": pencere, "hepsi": (kal[0], pencere[1])}
    gun = {ad: (pd.Timestamp(b) - pd.Timestamp(a)).days + 1 for ad, (a, b) in dilim.items()}
    toplam: dict = {"kar": {}, "adet": {}, "kayip": {}}
    kimlik, siparis, giren, siparis_tutar = True, set(), {}, True
    son_gun = (pd.Timestamp(pencere[1]) - pd.Timestamp(v4s.ISINMA_BASLANGIC)).days
    for ad in ("A0", *ayni_mal_kosucu.OYNATILAN, ayni_mal_kosucu.MOTOR):
        for yol in am["kapsam"]["yollar"]:
            y = dizin / f"{ad}_{v.k['satis'][ad.removesuffix('_motor')]['kimlik']}_y{yol}.json"
            if not y.exists():
                raise Eksik(f"{y} yok: aynı mal koşusunun kaydı; önce: python -m ag_opt.ayni_mal_kosucu")
            x = json.loads(y.read_text(encoding="utf-8"))
            kimlik &= x["yol"] == yol and x["imza"] == am["satis"][ad]["toplam"]["imza"]
            if ad in ("A0", ayni_mal_kosucu.MOTOR):
                giren.setdefault(ad, {})[yol] = sum(sum(z["adetler"]) for z in x["siparis"] if z["gerceklesen_gun"] <= son_gun)
            if ad == "A0":
                siparis.add(json.dumps(x["siparis"]))
                siparis_tutar &= am["surekli_siparis"][str(yol)] == {"siparis": len(x["siparis"]), "adet": sum(sum(z["adetler"]) for z in x["siparis"])}
            g = pd.DataFrame(x["gunluk"]).rename(columns={"kayip_adet": "kayip"}).assign(kar=lambda t: t.tutar - t.maliyet)
            for d, (a, b) in dilim.items():
                t = g[g.tarih.between(a, b)].groupby("grup")[list(toplam)].sum() * 365 / gun[d]
                for olcu, z in toplam.items():
                    for grup, deger in (("toplam", t[olcu].sum()), ("devamli", t[olcu]["devamlı"]), ("sezonluk", t[olcu]["sezonluk"])):
                        z.setdefault(ad, {}).setdefault(d, {}).setdefault(grup, {})[yol] = float(deger)
    return {**toplam, "giren": giren, "siparis_tutar": siparis_tutar, "gun": gun, "kimlik": kimlik, "siparis_sayisi": len(siparis)}


# ---------------------------------------------------------------------------
# Bölümler
# ---------------------------------------------------------------------------


def kesif(v: Veri) -> None:
    bolum("KEŞİF")
    p, z, a = v.k["pencere"], v.ozet["A0"][0], v.k["ayrinti"]
    kal, yil = v.k["kalibrasyon"]["pencere"], yil_carpani(v)
    magaza = next(x for x in v.k["demo"] if x["kol"] == "A0")["magaza"]
    malli = sum(x["magaza"] for x in a["sehir"])
    palet = sum(t["palet"] for t in v.k["kollar"]["A0"]["maliyet"]["tesis"])
    adet = sum(t["adet"] for t in v.k["kollar"]["A0"]["maliyet"]["tesis"])
    yaz(f"manşet penceresi {p['bas']} … {p['bit']}, {s(p['gun'])} gün, {s(p['gun'] // 7)} hafta. Sınır, atama, geciken mağazalar ve manşet ağ bu pencerede seçilmedi; "
        f"kalibrasyon penceresinde ({kal[0]} … {kal[1]}, yol 0) seçildi")
    yaz(f"{s(len(magaza['magaza_id']))} mağaza var, {s(malli)} tanesine pencerede mal gitti; onlar {s(len(a['sehir']))} şehirde")
    yaz(f"yılda {s(z['teslimat'] * yil)} teslimat, {s(palet * yil)} palet, {s(adet * yil)} adet; teslimat başına ortalama {s(palet / z['teslimat'], 1)} palet, "
        f"teslimat başına {s(adet / z['teslimat'])} adet")
    yaz(f"bugün malın {yd(z['gun1_pay'])} kadarı 1, {yd(z['gun2_pay'])} kadarı 2, {yd(z['gun3_pay'])} kadarı 3 günde varır (adetle); ortalama {s(z['ort_hedef_gun'], 2)} gün. "
        f"Yalnız replenishment malında ortalama {s(z['repl_gun'], 2)} gün")
    n = {g: magaza["gun"].count(g) for g in sorted(set(magaza["gun"]))}
    yaz("mağaza sayısı, teslim gününe göre: " + ", ".join(f"{g} gün {s(x)} mağaza" for g, x in n.items())
        + f". Gün, kuş uçuşu uzaklıktandır: {s(ls.TRANSIT_ESIKLERI_KM[0])} km'ye kadar 1, {s(ls.TRANSIT_ESIKLERI_KM[1])} km'ye kadar 2, ötesi 3")
    yaz("bütün TL'ler yıllıktır (dönem toplamı × 365 / gün), milyon TL; tabloda iki, cümlede bir ondalık (1 milyonun altında iki). Yıllık olmayanlar yerinde söylenir: haftalık fatura, bir seferin ve bir paletin bedeli, PAZARTESİ'nin dönem toplamları")
    yaz("medyanlar toplanmaz: net farkın medyanı, maliyet farkının medyanı eksi brüt kâr farkının medyanına tam eşit olmayabilir")


def lumoda(v: Veri) -> None:
    bolum("LUMODA")
    z, a, yil = v.ozet["A0"], v.k["ayrinti"], yil_carpani(v)
    tl, kamyon, parsiyel = v.maliyet("A0"), v.medyan("A0", "donem_kamyon_tl") * yil, v.medyan("A0", "donem_parsiyel_tl") * yil
    yaz(f"A0: Gebze'den yolu {s(ls.PARSIYEL_ESIK_KM)} km'ye kadar olan her mağazaya, yük ne olursa olsun, kendi kamyonuyla gider; ötesini parsiyele verir. Bir kamyon tek şehre gider")
    yaz(f"yıllık fatura {m(tl)} milyon TL: kendi kamyonları {m(kamyon)} milyon TL ({yd(kamyon / tl)}), parsiyel {m(parsiyel)} milyon TL ({yd(parsiyel / tl)}). Başka kalem yok: "
        "Gebze'nin kendi gideri her ağda aynı sayılır ve yazılmaz; bu bir varsayımdır, ikinci tesis açılınca azalabilecek işi düşülmez")
    yaz("bu raporda \"kendi kamyonları\" o gün kiralanan araçları da içerir: parsiyel olmayan bütün seferler")
    yaz(f"yılda {s(z[0]['kamyonlu_teslimat'] * yil)} teslimat kamyonla, {s(z[0]['parsiyel_teslimat'] * yil)} teslimat parsiyelle")
    k = a["kamyon"]["A0"]
    yaz(f"haftada {s(k['sefer_hafta'], 1)} sefer ({s(k['kiralik_sefer_hafta'], 1)} tanesi kiralık araçla), {s(k['arac_gun_hafta'], 1)} araç günü; aynı gün yolda en çok {s(k['en_cok'])} araç; "
        f"palet yerlerinin {yd(k['doluluk'])} kadarı dolu. Bu satır ve tablo yol 0'dandır")
    tablo(["araç", "sefer/hafta", "araç günü/hafta", "kiralık sefer/hafta", "en çok aynı gün", "palet yeri doluluğu", "yılda milyon TL"],
          [[ad, s(x["sefer_hafta"], 1), s(x["arac_gun_hafta"], 1), s(x["kiralik_sefer_hafta"], 1), s(x["en_cok"]), yd(x["doluluk"]), m2(x["tl"])] for ad, x in k["tip"].items()])
    alt("Bir paletin bedeli, uzaklığa göre")
    yaz("aynı mal iki yoldan: kamyon sütunu, bütün mal Lumoda'nın seferleriyle gitseydi ölçülen bedelin palet başına düşenidir (yol 0); parsiyel sütunu tarifedir")
    dilim = [d for d in a["dilim"] if d["palet"]]
    tablo(["Gebze'den yol km", "mağaza", "yılda palet", "kamyon TL/palet", "parsiyel TL/palet", "A2'nin parsiyele verdiği palet payı"],
          [[_dilim_adi(d), s(d["magaza"]), s(d["palet"]), s(d["kamyon_tl_palet"]), s(d["parsiyel_tl_palet"]), yd(d["a2_parsiyel_palet_pay"])] for d in dilim])
    for ucuz, soz in ((True, "parsiyel"), (False, "kendi kamyonu")):
        x = [_dilim_adi(d) for d in dilim if (d["parsiyel_tl_palet"] < d["kamyon_tl_palet"]) == ucuz]
        if x:
            yaz(f"dilim ortalamasında {soz} ucuz olan dilimler: {'; '.join(x)}")
    _kamyonu_ucuz(a["sehir"], dilim)
    alt("Şehirler")
    yaz("yol 0; kamyon bedeli, bütün malı kamyonla gitseydi. Fatura sütunları şehrin yıllık son ayağıdır, bin TL")
    tablo(["şehir", "mağaza", "km", "yılda palet", "yılda sefer", "palet yeri doluluğu", "kamyon TL/palet", "A0 bin TL", "A2 bin TL", "A2'nin parsiyel payı (palet)", "parsiyele geçen sefer payı"],
          [[x["sehir"], s(x["magaza"]), s(x["km"]), s(x["palet"]), s(x["sefer"]), yd(x["palet_doluluk"]), s(x["hep_kamyon_tl"] / x["palet"]), s(x["a0_tl"] / 1e3), s(x["a2_tl"] / 1e3),
            yd(x["a2_parsiyel_palet_pay"]), yd(v.h["manset"]["gecen_sefer_pay"][x["sehir"]])] for x in sorted(a["sehir"], key=lambda x: x["km"])])
    donen = a["yeni_parsiyel"]["donen"]
    if x := [f"{y['sehir']} ({isaretli((y['a2_tl'] - y['a0_tl']) / 1e3, 1)} bin TL)" for y in a["sehir"] if y["a2_tl"] - y["a0_tl"] > 0.5]:
        yaz(f"A2'de faturası artan şehirler: {', '.join(x)}. Yüke göre kural {s(ls.PARSIYEL_ESIK_KM)} km'nin ötesinde yılda {s(donen['teslimat'])} teslimatı parsiyelden kamyona alıyor; kararı sefer çıkmadan, planlanan bedelle verir. "
            f"O teslimatlar A0'da {s(donen['a0_tl'] / 1e3)}, A2'de ölçülen {s(donen['a2_tl'] / 1e3)} bin TL")


def _kamyonu_ucuz(sehirler: Sequence[Mapping], dilim: Sequence[Mapping]) -> None:
    """Bütün malı kamyonla gitse palet başına tarifeden ucuza gelen şehirler; dilimin ortalaması onları gizleyebilir."""
    def yer(x):
        return next(d for d in dilim if d["km_alt"] < x["km"] and (_yok(d["km_ust"]) or x["km"] <= d["km_ust"]))
    ucuz = sorted((x for x in sehirler if x["hep_kamyon_tl"] / x["palet"] < yer(x)["parsiyel_tl_palet"]), key=lambda x: hikaye.sira(x["sehir"]))
    if not ucuz:
        yaz("kendi kamyonu şehir ortalamasında hiçbir şehirde ucuz değil")
        return
    yaz(f"şehir ortalamasında kendi kamyonu ucuz olan şehirler: {liste(x['sehir'] for x in ucuz)}")
    for d in dilim:
        x = [y for y in ucuz if yer(y) is d]
        if x and d["parsiyel_tl_palet"] < d["kamyon_tl_palet"]:
            yaz(f"{_dilim_adi(d)} diliminin ortalaması {liste(y['sehir'] for y in x)} şehirlerini gizliyor: kamyonla palet başına {' ve '.join(s(y['hep_kamyon_tl'] / y['palet']) for y in x)} TL, tarife {s(d['parsiyel_tl_palet'])} TL. "
                f"Dilimin paletinin {yd(sum(y['palet'] for y in x) / d['palet'])} kadarı onlarındır")


def _dilim_adi(d: Mapping) -> str:
    return f"{s(d['km_alt'])} km'den uzak" if _yok(d["km_ust"]) else f"{s(d['km_alt'])}–{s(d['km_ust'])}"


def varsayimlar(v: Veri) -> None:
    bolum("VARSAYIMLAR")
    p, a = v.k["parametreler"], v.k["parametreler"]["ANKARA_AKTARMA"]
    for x in ("depo stok tutar, aktarma tutmaz: mal gece gelir, sabah dağıtılır. Ana hat, Gebze ile tesis arasındaki taşımadır; tır dolu ya da boş, tam sefer ödenir",
              f"tesisin yıllık bedeli: sabit gider (kira, yönetim, işletme) + açılış bedelinin {s(ls.TESIS_OMRU_YIL)}'da biri + palet başına elden geçirme + ana hat",
              f"Ankara aktarma {VARSAYIM}; veri setinde Ankara stoklu depodur. İzmir aktarmasının büyüklüğü, kadrosu ve kapasitesi, Ankara'nın kirasıyla: yılda {m2(a['yillik_sabit_tl'])} milyon TL "
              f"sabit gider, {m(a['acilis_tl'])} milyon TL açılış, palet başına {s(a['el_degistirme_tl_palet'])} TL, haftada {s(a['kapasite_palet_hafta'])} palet",
              "iki atama ölçülür. Hızlı: mağaza en erken varan tesise, eşitlikte yakın olana. Ucuz: şehir, kalibrasyon yılında malını en ucuza götüren tesise",
              "parsiyelin geç kaldığı veride yoktur; söz verdiği gün varmış sayılır. Habersiz gecikme GEÇ KALMA'da, tarife TARİFE'de sınanır",
              "kendi kamyonunun gideri sefer, kilometre ve şoför saatidir: çalışmayan kamyon ve şoför bedavadır. KISILAMAYAN KAMYON bunu sınar",
              "satışta bölge deposunun stoğu Gebze'ninkiyle tek havuzdur. Gerçekte stok ikiye bölünür: depoların satış etkisi üst sınırdır, sayının yanında öyle yazılır",
              "stoklu depo malı ikinci kez elden geçirir (palet başına 400 TL); Gebze'nin azalan işi düşülmez. Bu, depoların aleyhinedir" if ls.ADAY_TESISLER["ANKARA"][7] == 400 else
              "stoklu depo malı ikinci kez elden geçirir; Gebze'nin azalan işi düşülmez. Bu, depoların aleyhinedir",
              f"kiralık araçta yalnız sabit sefer ücreti × {s(ls.KIRALIK_PRIM, 2)} olur; km ve şoför bedeli aynıdır. Sefer başına ek: "
              + ", ".join(f"{ad} {s(x[4] * (ls.KIRALIK_PRIM - 1))} TL" for ad, x in ls.ARAC_TIPLERI.items()) + f". İkinci tesisin bütün kamyonları kiralıktır. Yüke göre kural bu primi görmez. {_prim(v)}",
              f"maliyette yol, trafik ve boşaltma şansıdır; satışta talebin şansıdır. İkisi birbirinden bağımsızdır, aynı numara yalnız eşlemek içindir. {s(len(p['YOLLAR']))} yol; yol 0 yayımlanan veridir",
              f"berabere: iki ağın net farkı A2'nin maliyetinin %{s(100 * p['BERABERE_PAY'])}'sinden azsa ya da {s(len(p['YOLLAR']))} yolun hepsinde aynı işarette değilse. Satışı yalnız yol 0'da koşan kolda hüküm verilmez",
              f"günün kazancı hedef günden ve yalnız replenishment malından sayılır: ilk dağıtım lansman gününe göre çıkar, yolun kısalması onu erken getirmez. {s(p['GUN_ESIGI'], 3)} günden az kazanan ağ gün kazandırmıyor sayılır"):
        yaz(f"- {x}")
    alt("Tesisler")
    satir = []
    for t, (_, _, _, tur, sabit, acilis, kap, el) in ls.ADAY_TESISLER.items():
        if t != "GEBZE":
            satir.append([f"{_TESIS_ADI[t]} {tur}", m2(sabit), m2(acilis), s(el), s(kap), s(_tir_tl(v, t))])
    satir.append([f"Ankara aktarma ({VARSAYIM})", m2(a["yillik_sabit_tl"]), m2(a["acilis_tl"]), s(a["el_degistirme_tl_palet"]), s(a["kapasite_palet_hafta"]), s(_tir_tl(v, "ANKARA"))])
    tablo(["tesis", "sabit gider/yıl, milyon TL", "açılış, milyon TL", "elden geçirme TL/palet", "kapasite palet/hafta", "Gebze'den bir tır seferi TL"], satir)
    alt("Araçlar ve tarife")
    tablo(["araç", "palet", "sefer TL", "km TL", "şoför saati TL"], [[ad, s(x[0]), s(x[4]), s(x[3], 1), s(x[5])] for ad, x in ls.ARAC_TIPLERI.items()])
    yaz("parsiyel, palet başına: " + "; ".join(f"{_dilim_adi({'km_alt': a, 'km_ust': None if math.isinf(b) else b})} {'' if math.isinf(b) else 'km '}{s(tl)} TL" for a, b, tl in ls.PARSIYEL_TARIFE))


def _prim(v: Veri) -> str:
    """Primi gören kuralın ölçülen farkı (`hikaye.prim`)."""
    x = [y["tl"] for y in v.h["prim"].values()]
    return (f"Görseydi, kalibrasyon yılında (yol 0) ikinci tesisli {s(len(x))} aday ağın yıllık maliyeti {isaretli(min(x) / 1e3)} ile {isaretli(max(x) / 1e3)} bin TL arasında değişirdi. "
            "Çoklu ağlarda ve bugünkü kurallı ağlarda ölçülmedi")


def _tir_tl(v: Veri, tesis: str) -> float | None:
    """Ölçülen ağlardan bir ana hat seferinin bedeli."""
    for x in v.k["kollar"].values():
        for t in x["maliyet"]["tesis"]:
            if t["tesis_id"] == tesis and t["ana_hat_tir"]:
                return t["ana_hat_tl"] / t["ana_hat_tir"]
    return None


def kalibrasyon(v: Veri) -> None:
    bolum("KALİBRASYON")
    kal, sec = v.k["kalibrasyon"], v.secilen
    yaz(f"{kal['pencere'][0]} … {kal['pencere'][1]}, yalnız yol 0. Bütün seçimler burada yapıldı, manşet penceresinde yalnız ölçüldü")
    alt("A1'in mesafe sınırı")
    t = {int(km): tl for km, tl in kal["sinir_tl"].items()}
    en = min(t.values())
    tablo(["sınır km", *map(s, t)], [["yılda milyon TL", *(m2(x) for x in t.values())], ["en ucuza göre", *(iyd(x / en - 1) for x in t.values())]])
    yaz(f"en ucuzun %{s(100 * sb.SINIR_PAY)} yakınındaki en büyük sınır seçilir: {s(sec['sinir'])} km")
    alt("Ucuz atama: hangi şehir ikinci tesise bağlandı")
    for ad, x in kal["atamalar"].items():
        t = KOLLAR[ad].tesis[1]
        yaz(f"{ad_(ad)}: " + (liste(sorted(x["sehirler"][t], key=hikaye.sira)) if x["acilir"] else "hiçbir şehir bağlanmadı; ağ yine ölçülür, boş duran tesisin gideri ödenir"))
    ilk = next(iter(kal["atamalar"].values()))
    yaz(f"kalibrasyon yılında malı olmayan (sonradan açılan) {s(len(ilk['teslimatsiz_magaza']))} mağaza şehrindeki öteki mağazalarla bağlanır; "
        + (f"{liste(ilk['gebzeye_dusen_sehir'])} başka mağazası olmadığından Gebze'ye kalır" if ilk["gebzeye_dusen_sehir"] else "bu yüzden Gebze'ye kalan şehir yok"))
    alt("Adaylar")
    a = kal["adaylar"]
    tablo(["ağ", "maliyet", "brüt kâr farkı", "net", "kazanılan gün"],
          [[ad_(ad), m2(x["maliyet"]), ust_(v, ad, im2(x["brut_kar_farki"])), m2(x["net"]), s(x["kazanilan_gun"], 2)] for ad, x in sorted(a.items(), key=lambda y: y[1]["net"])])
    ilk, iki = sorted(a, key=lambda ad: a[ad]["net"])[:2]
    yaz(f"neti en az olan aday manşet ağdır: {ad_(sec['ag'])}, {m(a[ilk]['net'])} milyon TL; ikinci {ad_(iki)}, {m(a[iki]['net'])} milyon TL. Tek yol: berabere hükmü manşet penceresinde verilir")


def ana_tablo(v: Veri) -> None:
    bolum("ANA TABLO")
    yaz(f"yılda milyon TL, {s(len(v.yollar))} yolun medyanı; farklar yol yol eşleşik farkların medyanı, artı pahalı. Satış bu tabloda yoktur. A0'a göre bütün farklar şu koşulla okunur: {KOSUL}")
    olcek_notu(v, MERDIVEN)
    sevk = {ad: [abs(x - 1) for x in v.satis[ad]["sevk_orani"].values()] for ad in MERDIVEN}
    oran, tek = max(abs(statistics.median(v.satis[ad]["sevk_orani"].values()) - 1) for ad in MERDIVEN), max(sevk, key=lambda ad: max(sevk[ad]))
    yaz(f"taşıma yayımlanan teslimatlarla ölçülür; bu tablodaki ağların simülasyonda sevk ettiği adet bugünkünden yolların medyanında en çok {yd(oran, 2)} ayrılıyor, %{s(100 * sb.SEVK_ESIGI)} eşiğinin {'üstünde' if oran > sb.SEVK_ESIGI else 'altında'}; tek yolda en çok {yd(max(sevk[tek]), 2)} ({ad_(tek)}). Eşik medyana bakar")
    maliyet_tablosu(v, MERDIVEN)
    print()
    tablo(["ağ", "1 gün", "2 gün", "3 gün", "ortalama gün", "replenishment günü", "A2'ye göre kazanılan gün", f"{s(v.gun // 7)} haftada kapasiteyi aşan (yol 0)", "en dolu hafta palet"],
          [[ad_(ad), *(yd(z[f"gun{g}_pay"]) for g in (1, 2, 3)), s(z["ort_hedef_gun"], 2), s(z["repl_gun"], 2), s(v.gun_kazanci(ad), 2), *_kapasite(v, ad)]
           for ad in MERDIVEN for z in (v.ozet[ad][0],)])
    print()
    for ad in list(MERDIVEN)[1:]:
        yaz(f"{ad_(ad)}: yılda {m(v.maliyet(ad))} milyon TL; {iki_taban(v, ad)}")
    f = {ad: v.fark("tl", ad, "A2") for ad in TESISLI}
    n = sum(x["eksi"] == 0 and x["en_az"] > 0 for x in f.values())
    yaz(f"yalnız maliyette, ikinci tesisli {s(len(f))} adayın {'hepsi' if n == len(f) else f'{s(n)} tanesi'} {s(len(v.yollar))} yolun hepsinde A2'den pahalı; fark yollarda {im2(min(x['en_az'] for x in f.values()))} … {im2(max(x['en_cok'] for x in f.values()))} milyon TL")
    bagli_magazalar(v)


def _bagli(v: Veri, ad: str) -> tuple[list[str], list[str], int]:
    """(ikinci tesise bağlı mağazalar, şehirleri alfabeyle, malı olan bütün mağazalar), manşet penceresi."""
    x = next(y for y in v.k["demo"] if y["kol"] == ad)["magaza"]
    malli = [(mag, t) for mag, t, p in zip(x["magaza_id"], x["tesis_id"], x["parsiyel"]) if p is not None]
    bagli = [mag for mag, t in malli if t != "GEBZE"]
    return bagli, sorted({v.h["magaza"][mag] for mag in bagli}, key=hikaye.sira), len(malli)


def bagli_magazalar(v: Veri) -> None:
    alt("İkinci tesise kaç mağaza ve şehir bağlı")
    yaz("pencerede malı olan mağazalar. Hızlı atama mağazayı en erken varan tesise bağlar, taşıma kuralına bakmaz; ucuz atama maliyete bakar, kural değişince o da değişir")
    satir = []
    for ad in (*TESISLI, *ZAYIF):
        bagli, sehirler, n = _bagli(v, ad)
        satir.append([ad_(ad) if KOLLAR[ad].kural == "lumoda" else f"{ad_(ad)}, yüke göre kural", f"{s(len(bagli))} / {s(n)}", yd(len(bagli) / n, 0), s(len(sehirler)), liste(sehirler) if sehirler else "yok"])
    tablo(["ağ", "bağlı mağaza / hepsi", "payı", "şehir", "şehirler"], satir)


def maliyet_tablosu(v: Veri, adlar: Iterable[str]) -> None:
    satir = []
    for ad in adlar:
        f0, f2 = (v.fark("tl", ad, b) for b in ("A0", "A2"))
        satir.append([ad_(ad), *(m2(v.medyan(ad, k)) for k in KALEMLER), m2(v.maliyet(ad)), "" if ad == "A0" else im2(f0["medyan"]), "" if ad == "A0" else iyd(f0["medyan"] / v.maliyet("A0")),
                      "" if ad == "A2" else im2(f2["medyan"]), "" if ad == "A2" else f"{im2(f2['en_az'])} … {im2(f2['en_cok'])}"])
    tablo(["ağ", *KALEMLER.values(), "toplam", "A0'a göre", "A0'a göre %", "A2'ye göre", "A2'ye göre, yollarda en düşük … en yüksek"], satir)


def iki_taban(v: Veri, ad: str) -> str:
    """İki tabana maliyet farkı ve A0'a göre olanın koşulu; parsiyel kazancının tek yazımı."""
    x = []
    for b, ek in (("A0", "a"), ("A2", "ye")):
        if b != ad:
            f = v.fark("tl", ad, b)["medyan"]
            x.append(f"{b}'{ek} göre {im(f)} milyon TL ({iyd(f / v.maliyet(b))})")
    return " ve ".join(x) + (f" {KOSUL}" if KOLLAR[ad].kural != "lumoda" else "")


def _kapasite(v: Veri, ad: str) -> tuple[str, str]:
    """Kapasiteyi aşan hafta ve en dolu hafta (kapasiteyle), ikinci tesislerde."""
    t = [x for x in v.k["kollar"][ad]["maliyet"]["tesis"] if x["tesis_id"] != "GEBZE"]
    if not t:
        return "", ""
    return " + ".join(s(x["kapasite_ihlali_hafta"]) for x in t), " + ".join(f"{s(x['hafta_palet_max'])} (kapasite {s(x['kapasite_palet_hafta'])})" for x in t)


def satis(v: Veri) -> None:
    bolum("SATIŞ")
    y = v.satis["A0"]["yillik"]
    tutar, kar = (statistics.median(x) for x in ([z["tutar"] for z in y.values()], v.satis["A0"]["brut_kar"].values()))
    yaz(f"satış simülasyonu baştan sona yeniden koşar; değişen yalnız deponun mağazaya teslim günüdür. Bugünkü günlerle yılda {m(tutar)} milyon TL satış, {m(kar)} milyon TL brüt kâr (yolların medyanı). "
        "Brüt kâr = satış tutarı − satılan adedin alış fiyatı, iadeler düşülmüş, mağaza ve online birlikte")
    yaz("fark, aynı talep tohumuyla bugünkü günlere göredir. A2'nin günleri A0'ınkiyle aynı olduğundan iki tabana göre fark da aynıdır" if v.ayni_gun("A2") else "fark, aynı talep tohumuyla A0'a göredir")
    adlar = [ad for ad in (*TESISLI, *SINIR_KOSULARI) if ad not in KOLLAR or not v.ayni_gun(ad)]
    ayni = [ad_(ad) for ad in ADAYLAR if v.ayni_gun(ad)]
    yaz(f"{GUN_KURALI} günleri bugünküyle aynı olan, yani satışa etkisi sıfır olan ağlar: {'; '.join(ayni)}")
    gosterilen, satir = {}, []
    for ad in adlar:
        gosterilen.setdefault(v.satis[ad]["kimlik"], []).append(ad)
    for ayni_kosu in gosterilen.values():
        for ad in ayni_kosu:
            d, x = topla.dagilim(v.kar[ad]), v.k["satis"][ad]
            satir.append([ad_(ad), ust_(v, ad, im2(d["medyan"])), im2(d["en_az"]), im2(d["en_cok"]), isaret(d) if len(d["yollar"]) > 1 else "yalnız yol 0",
                          isaretli(x["adet_farki"]["medyan"] / 1e3, 1), isaretli(x["kayip_adet_farki"]["medyan"] / 1e3, 1), iyd(d["medyan"] / kar, 2)])
    yaz("tablolar yılda milyon TL; adetler yılda bin adet, yolların medyanı. \"Üst sınır\": stok ikiye bölünmediği için depo olduğundan iyi görünür, gerçekte daha düşük beklenir; aktarma stok tutmaz, onda bu yoktur")
    if ortak := [x for x in gosterilen.values() if len(x) > 1]:
        yaz(f"günleri aynı olan ağlar tek koşudur, sayıları aynıdır: {'; '.join(' ile '.join(map(ad_, x)) for x in ortak)}")
    tablo(["günler", "brüt kâr farkı, medyan", "yollarda en düşük", "yollarda en yüksek", "işaret", "satılan bin adet farkı", "kaçan talep bin adet farkı", "brüt kâra oranı"], satir)
    alt("Yol yol brüt kâr farkı")
    cok = [x for x in gosterilen.values() if len(v.kar[x[0]]) > 1]
    tablo(["günler", *(f"yol {y}" for y in v.yollar), "standart sapma"], [[ad_(ad), *(im2(v.kar[ad][y]) for y in v.yollar), m2(_sapma(v, ad))] for x in cok for ad in x])
    agir = [ad for ad in TESISLI if not v.ayni_gun(ad)]
    for ad in agir:
        med, sap = statistics.median(v.kar[ad].values()), _sapma(v, ad)
        yaz(f"{ad_(ad)}: {satis_metni(v, ad)}; tek yolun standart sapması {m(sap)} milyon TL, " + ("medyanın kendisinden büyük" if sap >= abs(med) else f"medyanın {yd(sap / abs(med))} kadarı"))
    zayif = [ad for x in cok for ad in x if _sapma(v, ad) >= 0.5 * abs(statistics.median(v.kar[ad].values()))]
    yaz("sapma, talebin şansı değişince farkın ne kadar oynadığıdır; " + ("oynamanın nedeni ayrıca ölçülmedi. " if v.am is None else "oynamanın nereden geldiğine AYNI MAL bölümü bakar. ") + (f"Sapması medyanının yarısını bulan: {'; '.join(map(ad_, zayif))}. Bu farklar tek yoldan okunamaz" if zayif else "Hiçbir koşuda sapma medyanın yarısını bulmuyor"))
    _yillarda_salinim(v, cok)


def _kal_kar(v: Veri, ad: str) -> dict[int, float]:
    """Yol -> kalibrasyon yılının brüt kâr farkı, bugünkü günlere göre."""
    x, a0 = (_yollu(v.h["kal_brut_kar"][v.satis[k]["kimlik"]]) for k in (ad, "A0"))
    return {y: x[y] - a0[y] for y in v.kar[ad]}


def _yillarda_salinim(v: Veri, kosular: Sequence[Sequence[str]]) -> None:
    """Yolların en azı ile en çoğunun arası yıl yıl. Yalnız ölçü: nedeni burada yazılmaz."""
    alt("Fark yıldan yıla ne kadar oynuyor")
    yil = v.k["kalibrasyon"]["pencere"][0][:4]
    yaz(f"aynı koşular üç dilimde: {yil} (kalibrasyon yılı) ve manşet penceresinin yılları. Hücre: medyan (yollarda en düşük … en yüksek; artı ve eksi yol sayısı), yılda milyon TL")
    satir, aralik = [], []
    for x in kosular:
        d = [topla.dagilim(y) for y in (_kal_kar(v, x[0]), *_yil(v, x[0])[1])]
        aralik.append([y["en_cok"] - y["en_az"] for y in d])
        satir += [[ad_(ad), *(yayilim(v, ad, y) for y in d), *(m2(y) for y in aralik[-1])] for ad in x]
    dilim = [yil, *(f"{i}. yıl ({bit[:4]})" for i, (_, bit) in enumerate(v.k["pencere"]["yillar"], 1))]
    tablo(["günler", *dilim, *(f"aralık {x}" for x in dilim)], satir)
    buyuyen = sum(min(x[1:]) > x[0] for x in aralik)
    en = [max(x[i] for x in aralik) for i in range(len(dilim))]
    yaz(f"yolların en düşüğü ile en yükseği arasındaki aralık ayrı {s(len(aralik))} koşunun " + ("hepsinde" if buyuyen == len(aralik) else f"{s(buyuyen)} tanesinde") + f" {yil}'ten sonraki her yılda {yil}'tekinden geniş"
        + f"; en geniş aralık {', '.join(f'{x} {m(y)}' for x, y in zip(dilim, en))} milyon TL. " + ("Bunun nedeni bu raporda ölçülmedi" if v.am is None else "Yıldan yıla neden genişlediği ölçülmedi"))


def _sapma(v: Veri, ad: str) -> float:
    return statistics.stdev(v.kar[ad].values())


def _am_aglar(v: Veri) -> list[str]:
    return [ad for ad in TESISLI if ad in v.am["karsilastirma"]]


def _uc_hukum(v: Veri, ad: str) -> dict[str, str]:
    """Ölçüm -> A2'ye göre hüküm."""
    return {olcum: x.hukum(ad, "A2")[0] for olcum, x in v.olcum.items()}


def _acik(d: Mapping) -> float:
    return d["en_cok"] - d["en_az"]


def ayni_mal(v: Veri) -> None:
    bolum("AYNI MAL")
    if v.am is None:
        yaz("bekliyor: aynı mal ölçümünün sonucu (cikti/ayni_mal.json) henüz yok. Öteki bölümler ona dayanmaz. Koşusu: python -m ag_opt.ayni_mal_kosucu")
        return
    aglar, b = _am_aglar(v), topla.dagilim(v.kar["bir_gun"])
    adlar, ad = (*aglar, "bir_gun", "geciken"), {o: _olcum_adi(v, o) for o in v.olcum}
    yil, depolar = v.k["kalibrasyon"]["pencere"][0][:4], [ad_(x) for x in aglar if depolu(x)]
    yaz("bu ölçüm manşet koşusundan SONRA eklendi. Önceden yazılmış ölçüm SATIŞ ve NET'tekidir: o da berabere kuralı da değişmedi, önce o okunur")
    yaz(f"eklenme nedeni: SATIŞ'ta fark, talebin şansıyla çok oynadı. Bütün mağazalara 1 günde ulaşmanın farkı yollarda {im(b['en_az'])} ile {im(b['en_cok'])} milyon TL arasındaydı")
    yaz("eşit tutulan: devamlı ürünlerin depo siparişleri. Her yolda bugünkü ağın (A0) verdiği siparişler, aynı gün ve aynı adetle, bütün senaryolara verilir. Gerisi motorun kuralıyla serbestçe koşar: "
        "RPT, ilk alım, ilk dağıtım, replenishment, talep, iade. Sezonluk ürünün RPT siparişi bu yüzden senaryodan senaryoya değişebilir")
    yaz("hızda sınırı: hızlı gelen mal devamlı üründe daha çok sattırsa da depoya fazladan mal gelmez. Oynatılan siparişler de A0'ın kendi satışına ve stoğuna göre verilmiştir, günleri değişen ağa uymayabilir. "
        "Hızlı ağlar burada olduklarından kötü görünebilir: sapma A2'nin lehinedir")
    yaz("gecikmede sınırı: sapmanın yönü bilinmez. Mal geç kalsa da A0'ın siparişleri gelmeye devam eder, bu zararı küçültür; uymayan sipariş ise büyütür")
    yaz("bu yüzden bu ölçüm tek başına ne \"A2'den pahalı\" ne \"gecikme şu kadar tutar\" dedirtir; aşağıda üç ölçüm yan yanadır. Eksi çıkan satış farkı da \"hızlı teslim kârı düşürür\" diye OKUNMAZ")
    yaz(f"depoya giren devamlı mal aynı olduğundan farkı her yıl yinelenen bir kazanç ya da zarar diye okunmaz. Siparişler simülasyonun başından ({v4s.ISINMA_BASLANGIC}) beri aynıdır; bu yüzden {yil} ve bütün dönemin toplamı da yazılır")
    yaz("yöntemin denetimi: motorla bütün tablolarda bire bir eşitlik tam veride yalnız yol 0'da, gecikmesiz koşuda sınandı; gecikmelisi oyuncak veride. Her yolda motorun koşusu saklanan satış kaydıyla gün gün, oynatılan siparişler A0'ınkiyle tek tek karşılaştırıldı")
    if depolar:
        yaz("depolarda iki sapma ters yöndedir: tek havuz sayılan stok satış etkisini büyük, gelmeyen fazladan mal küçük gösterir. Toplamının yönü bilinmez, bu yüzden aynı mal sütunlarında \"üst sınır\" yazılmaz; öteki iki ölçümün sütunlarında yazılır: " + "; ".join(depolar))
    yaz("ürün grupları bütünüyle ayrı değildir: müşteri aradığını bulamayınca öteki gruptan alabilir")
    if dis := [ad_(x) for x in ("A1", *TESISLI) if x not in aglar and v.ayni_gun(x)]:
        yaz(f"{GUN_KURALI} günleri A0'ınkiyle aynı olan ağların satış farkı üç ölçümde de sıfırdır, burada koşulmadılar: {'; '.join(dis)}")
    yaz(f"üç ölçüm: {ad['onceden']} (SATIŞ'taki); {ad['kal']} ({s(len(v.yollar))} yol; sipariş satışa göre değişir); {ad['ayni']}. "
        "Taşıma maliyeti üçünde de manşetinkidir, değişen yalnız satıştır. Yılda milyon TL; hücre: medyan (yollarda en düşük … en yüksek; artı ve eksi yol sayısı)")
    _kal_sinirlari(v, ad["kal"], b)
    alt("Brüt kâr farkı, üç ölçüm yan yana")
    uc = {x: {o: topla.dagilim(z.kar[x]) for o, z in v.olcum.items()} for x in adlar}
    dilim = {(x, g, d): _am_fark(v, x, d, g) for x in adlar for g in ("toplam", "devamli", "sezonluk") for d in ("kal", "hepsi")}
    bos, tek = v.olcum["ayni"], {}
    for x in adlar:
        tek.setdefault(v.satis[x]["kimlik"], x)
    tablo(["günler", *ad.values(), f"aynı mal, {yil}"], [[ad_(x), *(yayilim(v.olcum[o], x, d) for o, d in uc[x].items()), yayilim(bos, x, dilim[x, "toplam", "kal"])] for x in adlar])
    ayri = [uc[x] for x in tek.values()]
    yaz(f"{s(len(uc))} satır {s(len(ayri))} ayrı koşudur. En yüksek ile en düşük yolun arası bunların {s(sum(_acik(d['ayni']) < _acik(d['onceden']) for d in ayri))} tanesinde aynı malla önceden yazılmış ölçümdekinden dar. Farkın işareti bütün yollarda aynı olan koşu: "
        + "; ".join(f"{ad[o]}: {s(sum(not karisik(d[o]) for d in ayri))}" for o in ad))
    alt("Aynı malla fark, ürün grubuna ve yıla göre")
    yillar_ = [f"{i}. yıl ({bit[:4]})" for i, (_, bit) in enumerate(v.k["pencere"]["yillar"], 1)]
    gun = v.am["kayit"]["gun"]["hepsi"]
    if ortak := [f"{ad_(x)} yerine {ad_(tek[v.satis[x]['kimlik']])}" for x in adlar if tek[v.satis[x]["kimlik"]] != x]:
        yaz(f"günleri aynı olan ağlar tek koşudur, bu ve sonraki tabloda ilki yazılır: {'; '.join(ortak)}")
    tablo(["günler", "ürün", yil, *yillar_, ad["ayni"], f"bütün dönemin toplamı ({s(gun)} gün, yıllık değil)"],
          [[ad_(x), soz, *(yayilim(bos, x, d) for d in (dilim[x, g, "kal"], *z["yil_brut_kar_farki"], z["brut_kar_farki"], topla.dagilim({y: t * gun / 365 for y, t in dilim[x, g, "hepsi"]["yollar"].items()})))]
           for x in tek.values() for g, soz in (("toplam", "hepsi"), ("devamli", "devamlı"), ("sezonluk", "sezonluk")) for z in (v.am["satis"][x][g],)])
    yaz("medyanlar toplanmaz: devamlı ile sezonluğun medyanı, hepsininkine tam eşit olmayabilir")
    x = [dilim["bir_gun", "devamli", "kal"]["medyan"], *(d["medyan"] for d in v.am["satis"]["bir_gun"]["devamli"]["yil_brut_kar_farki"])]
    yaz(f"bütün mağazalara 1 gün, devamlı ürün, medyan: {', '.join(f'{a} {im(b)}' for a, b in zip([yil, *yillar_], x))} milyon TL. "
        + "Bütün dönemin toplamı " + _isaretli_metin(topla.dagilim({y: t * gun / 365 for y, t in dilim["bir_gun", "devamli", "hepsi"]["yollar"].items()}), 1e6, "milyon TL"))
    k23, a23 = uc["bir_gun"]["kal"], dilim["bir_gun", "toplam", "kal"]
    yaz(f"aynı günler {yil} yılında motorun kuralıyla {im(k23['medyan'])}, aynı malla {im(a23['medyan'])} milyon TL (medyan; işaret: {isaret(k23)}; {isaret(a23)})")
    _neden_eksi(v, yil, list(tek.values()))
    _am_net(v, aglar)
    _am_zayif(v)
    _am_gun(v, aglar)
    _am_geciken(v)
    _oynama(v)


def _kal_sinirlari(v: Veri, ad: str, manset: Mapping) -> None:
    """İkinci ölçümün sınırları: seçimin yapıldığı yıl, ödünç maliyet, henüz birikmemiş olabilecek etki."""
    kal = v.k["kalibrasyon"]
    yaz(f"{ad} ölçümünün sınırları:")
    for x in (f"{kal['pencere'][0][:4]} kalibrasyon yılıdır, seçimden bağımsız değildir. Manşet ağ o yılın netiyle seçildi, nete yol 0'ın o yılki brüt kâr farkı da girdi (yol 0 buradaki {s(len(v.yollar))} yoldan biridir). "
              + (f"Satış hiç sayılmasa da {ad_(v.ag)} seçilirdi, maliyeti de en azdı" if min(kal["adaylar"], key=lambda ad: kal["adaylar"][ad]["maliyet"]) == v.ag else "Yalnız maliyete bakılsa başka ağ seçilirdi") + "; geciken mağazalar da o yılın teslimatlarından seçildi",
              "taşıma maliyeti o yılın değil manşet penceresininkidir; o yılın maliyeti yalnız yol 0'da ölçüldü (KALİBRASYON)",
              "sipariş satışa, satış stoğa bağlı olduğundan etki zamanla birikebilir ve o yıl henüz birikmemiş olabilir: hızın getirisi de gecikmenin zararı da sonraki yıllardakinden küçük görünebilir",
              "depoların stoğu bu ölçümde de tek havuzdur: dört deponun satış etkisi bu bakımdan üst sınırdır",
              f"yolların birbirine yakın olması onu daha doğru yapmaz. Bütün mağazalara 1 günde ulaşmanın farkında en yüksek ile en düşük yolun arası o yıl {m(_acik(topla.dagilim(_kal_kar(v, 'bir_gun'))))}, manşet penceresinde {m(_acik(manset))} milyon TL"):
        yaz(f"- {x}")


def _isaretli_metin(d: Mapping, birim: float, soz: str) -> str:
    return f"{isaretli(d['medyan'] / birim, 1)} {soz} (medyan; {isaret(d)})"


def _neden_eksi(v: Veri, yil: str, adlar: Sequence[str]) -> None:
    """Aynı malda devamlı ürünün farkı: kayıtların gösterdiği kadarı. Nedenin kendisi ölçülmedi."""
    alt("Aynı malla devamlı üründe ne oluyor")
    gun, motor = v.am["kayit"]["gun"]["hepsi"], ayni_mal_kosucu.MOTOR

    def bin_(ad: str, olcu: str, dilim: str, grup: str) -> dict:
        kat = gun / 365 if dilim == "hepsi" else 1
        return topla.dagilim({y: x * kat for y, x in _am_fark(v, ad, dilim, grup, olcu)["yollar"].items()})

    def hucre(d: Mapping) -> str:
        return f"{isaretli(d['medyan'] / 1e3, 1)} ({isaretli(d['en_az'] / 1e3, 1)} … {isaretli(d['en_cok'] / 1e3, 1)}; {s(d['arti'])} artı, {s(d['eksi'])} eksi)"
    satirlar = [(ad, "aynı mal", "devamli") for ad in adlar] + [("bir_gun", "aynı mal", "sezonluk"), (motor, "motorun kuralı", "devamli"), (motor, "motorun kuralı", "sezonluk")]
    yaz("A0'a göre, bin adet; satılan adette iadeler düşülmüştür, kaçan talep karşılanamayan adettir")
    tablo(["günler", "sipariş", "ürün", f"satılan adet, {yil}", "satılan adet, bütün dönem", f"kaçan talep, {yil}", "kaçan talep, bütün dönem"],
          [[ad_("bir_gun" if ad == motor else ad), siparis, "devamlı" if g == "devamli" else "sezonluk", *(hucre(bin_(ad, olcu, d, g)) for olcu in ("adet", "kayip") for d in ("kal", "hepsi"))] for ad, siparis, g in satirlar])
    satilan, kacan, ilk = (bin_("bir_gun", o, d, "devamli") for o, d in (("adet", "hepsi"), ("kayip", "hepsi"), ("adet", "kal")))
    yaz(f"bütün mağazalara 1 gün, aynı mal, devamlı ürün, bütün dönem: satılan {_isaretli_metin(satilan, 1e3, 'bin adet')}, kaçan talep {_isaretli_metin(kacan, 1e3, 'bin adet')}")
    n, asan = len(v.yollar), sum(-x > max(ilk["yollar"][y], 0) for y, x in satilan["yollar"].items())
    if aciklanmaz := 2 * asan > n:
        yaz("bu, yolların çoğunda fazla satışın stoktan yenmesiyle açıklanmıyor: depoya giren mal aynıyken yenen stok, birikimli farkı en çok sıfıra indirir. "
            f"Kayıt {yil} başında başlar; stokla açıklanması için ondan önceki {s((v4s.BASLANGIC - v4s.ISINMA_BASLANGIC).days)} günde aynı miktarın fazladan satılmış olması gerekirdi. "
            f"{s(n)} yolun {s(asan)} tanesinde bu miktar {yil} yılının bütün kazancından (medyanda {isaretli(ilk['medyan'] / 1e3, 1)} bin adet) büyüktür" + (f"; öteki {s(n - asan)} yolda stoktan yeme dışlanamaz" if asan < n else ""))
    m_, sez = bin_(motor, "kayip", "hepsi", "devamli"), bin_("bir_gun", "adet", "hepsi", "sezonluk")
    if kacan["medyan"] > 0 > m_["medyan"]:
        giren = topla.dagilim({y: x - v.am["kayit"]["giren"]["A0"][y] for y, x in v.am["kayit"]["giren"][motor].items()})
        yaz(f"aynı günlerde siparişi motorun kuralı verince devamlı üründe kaçan talep {_isaretli_metin(m_, 1e3, 'bin adet')}. İki koşunun hızı aynıdır, değişen yalnız devamlı siparişlerdir: aynı mal koşusundaki kayıp hızın tek başına sonucu diye okunamaz")
        yaz(f"motorun kuralında depoya giren devamlı mal da değişiyor: A0'a göre {_isaretli_metin(giren, 1e3, 'bin adet')}; yollarda {isaretli(giren['en_az'] / 1e3, 1)} … {isaretli(giren['en_cok'] / 1e3, 1)} "
            f"(simülasyonun başından, {v4s.ISINMA_BASLANGIC}, beri varan mal; kusurlusu ayıklanmadan). Oradaki kaçan talep farkı da hızın tek başına sonucu diye okunamaz")
    if sez["en_az"] > 0:
        yaz(f"aynı mal koşusunda siparişi oynatılmayan sezonluk ürün ise her yolda daha çok satılıyor: {_isaretli_metin(sez, 1e3, 'bin adet')}")
    if aciklanmaz:
        yaz("olası neden: siparişler A0'ın satışına ve stoğuna göre verilmişti, yalnız A0'da olan bitene uyuyor; günleri değişen her senaryoda yanlış ürüne ya da yanlış güne denk gelebilir. "
            "Bu ÖLÇÜLMEDİ: kayıtlarda dönem sonu stoğu ve siparişin hangi üründe eksik kaldığı yok")


def _am_fark(v: Veri, ad: str, dilim: str, grup: str = "toplam", olcu: str = "kar") -> dict:
    """Aynı mal koşusunun A0'a göre yıllık farkı (`olcu`: kar, adet, kayip), kayıtlardan."""
    x = v.am["kayit"][olcu]
    return topla.dagilim({y: t - x["A0"][dilim][grup][y] for y, t in x[ayni_mal_kosucu.AYNI_GUN.get(ad, ad)][dilim][grup].items()})


def _am_net(v: Veri, aglar: Sequence[str]) -> None:
    alt("Net ve hüküm, üç ölçüm yan yana")
    yaz("A2'ye göre, aynı berabere kuralıyla; artı pahalı. İlk iki ölçümde depoların neti satış etkisi bakımından en iyi halidir, o etki üst sınırdan sayılır; aynı malda sapmanın yönü bilinmez")
    bos = v.olcum["ayni"]
    satir = [[ad_(ad), im2(v.fark("tl", ad, "A2")["medyan"]), *(c for z in v.olcum.values() for c in (yayilim(bos, ad, z.fark("net", ad, "A2")), z.hukum(ad, "A2")[0]))] for ad in aglar]
    tablo(["ağ", "maliyet farkı", *(c for o in v.olcum for c in (f"net: {_olcum_adi(v, o)}", "hüküm"))], satir)
    desen: dict[tuple[str, ...], list[str]] = {}
    for ad in aglar:
        desen.setdefault(tuple(_uc_hukum(v, ad).values()), []).append(ad_(ad))
    for h, x in desen.items():
        if len(set(h)) == 1:
            yaz(f"üç ölçümün üçü de {h[0]} diyor ({s(len(x))} ağ): {'; '.join(x)}")
        else:
            yaz(f"üç ölçüm AYNI ŞEYİ SÖYLEMİYOR ({s(len(x))} ağ): {'; '.join(x)}. " + "; ".join(f"{_olcum_adi(v, o)}: {z}" for o, z in zip(v.olcum, h)) + ". Üçü birlikte yazılır")
    yaz(_uc_ozet(v, aglar))


def _am_zayif(v: Veri) -> None:
    """ZAYIF TABAN'ın ağları (bugünkü kural), üç ölçüm yan yana. Yalnız yol 0'da koşanın hükmü yoktur; aynı malla koşulmayanın sayısı da."""
    alt("Bugünkü kuralla kurulan ağlar, üç ölçüm yan yana")
    yaz("aynı tesisler, taşıma kuralı Lumoda'nınki (ZAYIF TABAN). Satışa bakan yalnız teslim günüdür: hızlı atamada günler, yüke göre kuralla kurulan aynı ağınkidir, satış koşusu da aynıdır. "
        "Net ve hüküm düzeltilmiş tek depoya (A2) göre, aynı berabere kuralıyla; yılda milyon TL, artı net pahalı. Üç ölçümün sınırları yukarıdaki gibidir; ilk iki ölçümde depoların neti satış etkisi bakımından en iyi halidir")
    satir, desen = [], {}
    for ad in ZAYIF:
        h = _uc_hukum(v, ad)
        hucre = []
        for o, z in v.olcum.items():
            if o == "ayni" and v.satis[ad]["kimlik"] not in v.kosulan:
                hucre += ["koşulmadı", "", ""]
            else:
                hucre += [yayilim(z, ad, z.fark("kar", ad, "A2")), yayilim(v.olcum["ayni"], ad, z.fark("net", ad, "A2")), h[o] if v.tam(ad) else "tek yol, hüküm yok"]
        satir.append([ad_(ad), im2(v.fark("tl", ad, "A2")["medyan"]), *hucre])
        if v.tam(ad):
            desen.setdefault(tuple(h.values()), []).append(ad_(ad))
    tablo(["ağ", "maliyet farkı", *(c for o in v.olcum for c in (f"brüt kâr farkı: {_olcum_adi(v, o)}", "net", "hüküm"))], satir)
    for h, x in desen.items():
        yaz(f"bugünkü kuralla, {s(len(v.yollar))} yolda koşan ağ ({s(len(x))}): {'; '.join(x)}. " + "; ".join(f"{_olcum_adi(v, o)}: {z}" for o, z in zip(v.olcum, h)))
    if tek := [ad_(ad) for ad in ZAYIF if not v.tam(ad)]:
        yaz(f"satışı yalnız yol 0'da koşan, hükmü olmayan ağ ({s(len(tek))}): {'; '.join(tek)}")


def _yon_notu(aglar: Sequence[str]) -> str:
    """Sonradan eklenen iki okumanın hızda sapması: aktarmada yönü belli, depoda değil."""
    return "; ".join([f"aktarmalarda ({', '.join(dict.fromkeys(ad.split('_')[0] for ad in aglar if not depolu(ad)))}) sonradan eklenen iki okuma da hızın getirisini az gösterebilir"] * any(not depolu(ad) for ad in aglar)
                     + [f"depolarda ({', '.join(dict.fromkeys(ad.split('_')[0] for ad in aglar if depolu(ad)))}) tek havuz sayılan stok ters yöne iter, onlarda sapmanın yönü bilinmez"] * any(map(depolu, aglar)))


def _uc_ozet(v: Veri, aglar: Sequence[str]) -> str:
    """Üç ölçümün ortak hükmü, yazılara giren paragraf."""
    n, hepsi = len(aglar), [_uc_hukum(v, ad) for ad in aglar]
    berabere = "Berabere \"eşit\" değil, \"ayırt edilemedi\" demektir. " if any("berabere" in h.values() for h in hepsi) else ""
    pahali = (" \"Pahalı\" o iki okumanın kendi hükmüdür, önceden yazılmış hükmün yerine geçmez"
              if any(h["onceden"] != "pahalı" and "pahalı" in (h["kal"], h["ayni"]) for h in hepsi) else "")

    def say(o: str) -> str:
        h = [_uc_hukum(v, ad)[o] for ad in aglar]
        return f"{s(n)} ağın hepsi {h[0]}" if len(set(h)) == 1 else ", ".join(f"{s(h.count(x))} {x}" for x in ("pahalı", "berabere", "ucuz") if x in h)
    ucuz = [f"{ad_(ad)} ({', '.join(_olcum_adi(v, o) for o, h in _uc_hukum(v, ad).items() if h == 'ucuz')})" for ad in aglar if "ucuz" in _uc_hukum(v, ad).values()]
    ayni = [ad for ad in TESISLI if ad not in aglar and v.ayni_gun(ad)]
    ek = f". {GUN_KURALI[0].upper()}{GUN_KURALI[1:]} teslim gününü değiştirmeyen {s(len(ayni))} ağda satış farkı sıfırdır, hüküm üçünde de NET'tekidir: {'; '.join(f'{ad_(ad)} {v.hukum(ad, 'A2')[0]}' for ad in ayni)}" if ayni else ""
    return ("ÖZET: " + (f"en az bir ölçümde A2'den ucuz çıkan ağ: {'; '.join(ucuz)}" if ucuz else f"teslim gününü değiştiren ikinci tesisli {s(n)} ağın hiçbiri, üç ölçümün hiçbirinde A2'den ucuz değil")
            + f". Önceden yazılmış ölçümde {say('onceden')}. Sonradan eklenen iki okumada: {_olcum_adi(v, 'kal')}: {say('kal')}; {_olcum_adi(v, 'ayni')}: {say('ayni')}. {berabere}"
            f"Sınırı: {_yon_notu(aglar)}" + (f".{pahali}" if pahali else "") + ek)


def _am_gun(v: Veri, aglar: Sequence[str]) -> None:
    alt("Bir günün fiyatı ve değeri, üç ölçüm yan yana")
    kal = v.k["kalibrasyon"]["adaylar"]
    yaz("değer: brüt kâr farkı ÷ kazanılan ortalama replenishment günü. Aynı malda bu, her yıl yinelenen bir kazanç diye okunmaz. "
        f"Fiyat manşet penceresinin gününe, {_olcum_adi(v, 'kal')} sütununun değeri ise o yılın gününe bölünür: ikisi birebir karşılaştırılmaz; karşılama sayısı bölmeden, netten sayılır")
    satir, karsilar = [], []
    for ad in (*(x for x in aglar if v.gun_kazanci(x) >= sb.GUN_ESIGI), "bir_gun"):
        gun = v.gun_kazanci(ad)
        gun_kal = kal["A2"]["repl_gun"] - 1 if ad == "bir_gun" else kal[ad]["kazanilan_gun"]
        deger = [topla.dagilim({y: t / g for y, t in z.kar[ad].items()}) if g >= sb.GUN_ESIGI else None for o, z in v.olcum.items() for g in (gun_kal if o == "kal" else gun,)]
        fiyat = "kurulabilir ağ değil" if ad == "bir_gun" else m2(v.fark("tl", ad, "A2")["medyan"] / gun)
        karsilayan = [] if ad == "bir_gun" else [sum(x <= 0 for x in z.fark("net", ad, "A2")["yollar"].values()) for z in v.olcum.values()]
        karsilar += [karsilayan] * bool(karsilayan)
        satir.append([ad_(ad), s(gun, 2), s(gun_kal, 2), fiyat, *("—" if d is None else yayilim(v.olcum[o], ad, d) for o, d in zip(v.olcum, deger)), " / ".join(map(s, karsilayan))])
    p = v.k["pencere"]
    tablo(["günler", f"kazanılan gün, {p['bas'][:4]}–{p['bit'][:4]}", f"kazanılan gün, {v.k['kalibrasyon']['pencere'][0][:4]}", "bir günün fiyatı", *(f"değeri: {_olcum_adi(v, o)}" for o in v.olcum), f"maliyetini karşıladığı yol sayısı, aynı sırayla ({s(len(v.yollar))} yoldan)"], satir)
    if karsilar:
        def kac(x: Sequence[int]) -> str:
            return ("hiçbir ağda, hiçbir yolda" if max(x) == 0 else f"her ağda {s(min(x))} yolda" if min(x) == max(x) else f"ağa göre {s(min(x))} ile {s(max(x))} yolda")
        aglar_, n = [ad for ad in aglar if v.gun_kazanci(ad) >= sb.GUN_ESIGI], len(v.yollar)
        oynar = any(0 < x[0] < n for x in karsilar)
        yaz(f"ÖZET: {s(len(karsilar))} ağda bir günün getirisi maliyetini {s(len(v.yollar))} yolun kaçında karşılıyor? " + "; ".join(f"{_olcum_adi(v, o)}: {kac(x)}" for o, x in zip(v.olcum, zip(*karsilar))) + ". "
            + ("Önceden yazılmış ölçümdeki yollar getirinin yettiğini göstermez, yetmediğini de: satış yoldan yola oynuyor. " if oynar else "") + f"Sınırı: {_yon_notu(aglar_)}")


def _am_geciken(v: Veri) -> None:
    alt("Parsiyel habersiz bir gün geç kalırsa, üç ölçüm yan yana")
    x, n = _geciken(v), len(v.yollar)
    kazanc = topla.dagilim(_yollu(v.k["parsiyel"]["kazanc"]["yollar"]))
    yaz(f"geciken mağazalara hep bir gün geç gelir. A2'nin A0'a göre kazancı gecikmeden önce {m(kazanc['medyan'])} milyon TL {KOSUL}. Son üç sütun kazancın bittiği yerdir: yeni parsiyele geçen malın tarifesi, ödenmeye devam eden BOŞALAN kamyon giderinin payı, sabit kalan BUGÜNKÜ kamyon giderinin payı. Geriye kalan kazanç ile iki pay, tarife bugünkü kalırsa geçerlidir")
    bos = v.olcum["onceden"]
    tablo(["ölçüm", "gecikmenin brüt kâr farkı", "geriye kalan kazanç", "tarife", "boşalan gider", "bugünkü gider"],
          [[_olcum_adi(v, o), yayilim(bos, "geciken", gec), yayilim(bos, "geciken", kalan), *(_basabas_metni(b, ad) + ("" if kararli else " KARARSIZ") for ad in ("tarife_carpani", "bosalan_pay", "kamyon_pay"))]
           for o, (gec, kalan, b, kararli) in x.items()])
    kalan_ = [k for _, k, _, _ in x.values()]
    yaz("ÖZET: geciken mağazalara hep bir gün geç gelirse A2'nin kazancından geriye kalan, " + "; ".join(f"{_olcum_adi(v, o)}: medyanda {m2(k['medyan'])} milyon TL, {s(n)} yolun {s(k['arti'])} tanesinde kazanç kalıyor" for o, (_, k, _, _) in x.items())
        + " [tarife bugünkü kalırsa]. " + ("Üçünde de her yolda kazanç kalıyor" if all(k["en_az"] > 0 for k in kalan_) else "Medyan üçünde de artıdır, ama her yolda kazanç kaldığı üçünde birden görülmüyor: \"gecikme kazancı bitirmez\" denemez" if all(k["medyan"] > 0 for k in kalan_)
                                                   else "Üçü birleşmiyor: medyan bile her ölçümde artı değil"))
    zarar = {o: gec["eksi"] == n for o, (gec, _, _, _) in x.items()}
    yaz("üç ölçümün üçünde de gecikme her yolda zarar" if all(zarar.values()) else "gecikme her yolda zarar mı? " + "; ".join(f"{_olcum_adi(v, o)}: {'evet' if z else 'hayır, ' + isaret(x[o][0])}" for o, z in zarar.items()))
    if not (yazilir := _yazilir(v)):
        yaz("başabaş YAZILMAZ: " + ("yalnız aynı mal ölçümünde kararlı, onun sapmasının yönü de bilinmiyor" if x["ayni"][3] else "hiçbir ölçümde kararlı değil"))
        return
    yaz(f"başabaşı kararlı olan ölçüm {s(len(yazilir))} / {s(len(x))}: {'; '.join(_olcum_adi(v, o) for o in yazilir)}. Yazılabilecek değerler, hangi ölçümden geldikleri ve manşetten sonra eklendikleri söylenerek:")
    for ad, soz in (("tarife_carpani", "yeni parsiyele geçen malın tarifesi"), ("bosalan_pay", "ödenmeye devam eden boşalan gider"), ("kamyon_pay", "sabit kalan bugünkü gider")):
        yaz(f"geciken mağazalara hep bir gün geç gelirse kazancın bittiği yer, {soz}: " + ", ".join(f"{_basabas_metni(b, ad)} ({_olcum_adi(v, o)})" for o, b in yazilir.items()) + ("" if ad == "tarife_carpani" else " [tarife bugünkü kalırsa]"))
    if notlar := ["o yıl gecikmenin zararı sonrakilerden küçük olabilir, onun başabaşı iyimser olabilir"] * ("kal" in yazilir) + ["aynı malınkinde sapmanın yönü bilinmez"] * ("ayni" in yazilir):
        yaz("bu değerlerin sınırı: " + "; ".join(notlar))


def _paylar(v: Veri) -> dict[int, tuple[list[float], float, float]]:
    """Yol -> motorun kuralında "hepsi 1 gün"ün devamlı option farkları: en büyük üçü (yıllık TL, mutlak değerce), en büyüğün ve ilk
    üçün bütün farkların mutlak toplamındaki payı. İşaretler karışık olduğundan pay net farkla değil mutlak toplamla alınır."""
    sonuc = {}
    for y in v.yollar:
        f = sorted((sum(x[str(y)]) * yil_carpani(v) for x in v.am["devamli_option_farki"]["bir_gun_motor"].values()), key=abs, reverse=True)
        hepsi = sum(map(abs, f))
        sonuc[y] = f[:3], _bol(abs(f[0]), hepsi) or 0.0, _bol(sum(map(abs, f[:3])), hepsi) or 0.0
    return sonuc


def _oynama(v: Veri) -> None:
    """Yoldan yola oynama hangi üründe; nedeni ancak iki koşunun farkı kadar söylenir."""
    alt("Yoldan yola oynama nereden geliyor")
    x = {g: _yollu(v.am["satis"]["bir_gun_motor"][g]["brut_kar_farki"]["yollar"]) for g in ("toplam", "devamli", "sezonluk")}
    ayni, paylar = v.olcum["ayni"].kar["bir_gun"], _paylar(v)
    yaz("ele alınan koşu: bütün mağazalara 1 gün. Motorun kuralı SATIŞ'taki koşudur, orada devamlı ürünün siparişi de değişebilir. Aynı mal koşusunda günler ve talep aynıdır; tek fark, devamlı ürünün siparişlerinin A0'ınki olmasıdır. Yılda milyon TL")
    tablo(["yol", "motorun kuralı, hepsi", "devamlı", "sezonluk", "aynı mal, hepsi", "en büyük tek devamlı option", "ikinci", "en büyüğün payı", "ilk üçün payı"],
          [[f"yol {y}", *(im2(x[g][y]) for g in x), im2(ayni[y]), im2(f[0]), im2(f[1]) if len(f) > 1 else "—", yd(bir), yd(uc)] for y, (f, bir, uc) in paylar.items()])
    yaz("option'ın payı: devamlı option'ların farkları işaretine bakılmadan toplanır, pay o toplamdandır")
    t, d = ([x[g][y] for y in v.yollar] for g in ("toplam", "devamli"))
    sapma, kalan = statistics.stdev(t), statistics.stdev(ayni.values())
    if sapma <= 1e-9 * statistics.median(v.satis["A0"]["brut_kar"].values()):
        yaz("motorun kuralında fark yoldan yola oynamıyor: aranacak neden yok")
        return
    pay, oran = statistics.covariance(d, t) / statistics.variance(t), kalan / sapma
    yaz(f"oynamanın {yd(pay)} kadarı devamlı, {yd(1 - pay)} kadarı sezonluk üründedir (grubun farkının toplamla kovaryansı ÷ toplamın varyansı; ikisi %100 eder)" + ("; payı eksi çıkan grup öteki gruba ters yönde, az oynuyor" if not 0 <= pay <= 1 else ""))
    yaz(f"devamlı siparişler eşitlenince tek yolun standart sapması {m(sapma)} milyon TL'den {m(kalan)} milyon TL'ye {'iniyor' if oran < 1 else 'çıkıyor'}: öncekinin {yd(oran)} kadarı")
    kural = f"Lumoda'nın kuralı devamlı ürünün siparişini son {s(v4s.SUREKLI_DUZELTME_GUN)} günün satışıyla düzeltir; stok yokken kaçan satışı görmez"
    if pay >= NEDEN_COGU[0] and oran <= NEDEN_COGU[1]:
        yaz(f"bu koşuda oynamanın çoğu, teslim günü değişince devamlı ürünün siparişinin de değişmesinden geliyor. {kural}")
    elif pay >= NEDEN_KISMI[0] and oran <= NEDEN_KISMI[1]:
        yaz(f"bu koşuda oynamanın bir kısmı, teslim günü değişince devamlı ürünün siparişinin de değişmesinden geliyor; kalanının nedeni ölçülmedi. {kural}")
    else:
        yaz("bu ölçüm, oynamanın devamlı ürünün siparişinden geldiğini GÖSTERMİYOR; nedeni yazılmaz")
    oteki = {v.satis[ad]["kimlik"]: _sapma(v.olcum["ayni"], ad) / x for ad in (*_am_aglar(v), "geciken") if (x := _sapma(v, ad)) > 1e-9 * statistics.median(v.satis["A0"]["brut_kar"].values())}
    if oteki:
        yaz(f"SATIŞ'taki öteki {s(len(oteki))} ayrı koşuda devamlının payı ölçülmedi, yalnız kalan sapma bilinir: siparişler eşitlenince sapma önceden yazılmış ölçümdekinin {yd(min(oteki.values()))} ile {yd(max(oteki.values()))} arasında bir kadarı")
    yaz(f"bu sözün eşikleri sonuç gelmeden yazıldı. \"Çoğu\": devamlının payı en az {yd(NEDEN_COGU[0], 0)}, kalan sapma en çok {yd(NEDEN_COGU[1], 0)}. \"Bir kısmı\": en az {yd(NEDEN_KISMI[0], 0)} ve en çok {yd(NEDEN_KISMI[1], 0)}")
    bir, uc = ([p[i] for p in paylar.values()] for i in (1, 2))
    n = sum(y >= 0.5 for y in bir)
    yaz(f"en büyük tek option'ın payı yolların medyanında {yd(statistics.median(bir))} (yollarda {yd(min(bir))} … {yd(max(bir))}), ilk üçünki {yd(statistics.median(uc))}; tek option {s(len(bir))} yolun {s(n)} tanesinde yarıyı buluyor. "
        + ("Fark çoğu yolda tek option'da toplanıyor" if n > len(bir) / 2 else "Farkın tek option'da toplandığı genel olarak söylenemez" + (f", yalnız {'o yolda' if n == 1 else 'o yollarda'} böyledir" if n else "")))


def net(v: Veri) -> None:
    bolum("NET")
    yaz(f"net farkı = maliyet farkı − brüt kâr farkı, yol yol; yılda milyon TL, artı pahalı. A0'a göre farkların koşulu: {KOSUL}. Depoların neti satış etkisi bakımından en iyi halidir: o etki üst sınırdan sayılır")
    satir = []
    for ad in list(MERDIVEN)[1:]:
        n0, n2 = v.fark("net", ad, "A0"), v.fark("net", ad, "A2")
        satir.append([ad_(ad), im2(v.fark("tl", ad, "A0")["medyan"]), "" if ad == "A2" else im2(v.fark("tl", ad, "A2")["medyan"]), kar_hucre(v, ad),
                      im2(n0["medyan"]), hukum_metni(v, ad, "A0"), *(("", "", "") if ad == "A2" else (im2(n2["medyan"]), f"{im2(n2['en_az'])} … {im2(n2['en_cok'])}", hukum_metni(v, ad, "A2")))])
    tablo(["ağ", "maliyet, A0'a göre", "maliyet, A2'ye göre", "brüt kâr farkı", "net, A0'a göre", "hüküm", "net, A2'ye göre", "yollarda en düşük … en yüksek", "hüküm (A2)"], satir)
    ag = v.ag
    if ag == "A2":
        yaz(f"manşet ağ kalibrasyonda seçildi: {ad_(ag)}, ikinci tesis yok. Yılda {m(v.maliyet(ag))} milyon TL, {hukum_metni(v, ag, 'A0')}: {iki_taban(v, ag)}")
    else:
        yaz(f"manşet ağ kalibrasyonda seçildi: {ad_(ag)}. Yılda {m(v.maliyet(ag))} milyon TL; {iki_taban(v, ag)}; {satis_metni(v, ag)}")
    orta = {ad: statistics.median(v.net[ad].values()) for ad in ADAYLAR}
    ilk, iki = sorted(ADAYLAR, key=lambda ad: orta[ad])[:2]
    h, neden = v.hukum(ilk, iki)
    yaz(f"manşet penceresinde neti en az olan aday {'yine' if ilk == ag else 'seçilen ağ değil,'} {ad_(ilk)}: {m(orta[ilk])} milyon TL. İkinci {ad_(iki)}: {m(orta[iki])} milyon TL; "
        + (f"ikisi BERABERE ({neden})" if h == "berabere" else f"arası {m(abs(v.fark('net', iki, ilk)['medyan']))} milyon TL, berabere değil"))
    x = {ad: v.hukum(ad, "A2")[0] for ad in TESISLI}
    yaz(f"ikinci tesisli {s(len(x))} adaydan net olarak A2'den pahalı olan {s(_say(x, 'pahalı'))}, berabere kalan {s(_say(x, 'berabere'))}, ucuz olan {s(_say(x, 'ucuz'))}")
    y = {ad: v.hukum(ad, "A0")[0] for ad in TESISLI}
    yaz(f"aynı {s(len(y))} aday bugünkü ağa (A0) göre: pahalı {s(_say(y, 'pahalı'))}, berabere {s(_say(y, 'berabere'))}, ucuz {s(_say(y, 'ucuz'))} {KOSUL}")
    if _say(y, "ucuz") and not _say(x, "ucuz"):
        yaz(f"net olarak A0'dan ucuz çıkan {s(_say(y, 'ucuz'))} ağın ({'; '.join(ad_(ad) for ad, h in y.items() if h == 'ucuz')}) hiçbiri A2'den ucuz değil: onların kazancı tesisten değil, düzeltilen kuraldan gelir. Berabere kalan ağlar için bu net üstünden söylenemez; maliyette karşılaştırma ANA TABLO'dadır. Kural tek başına, tesissiz, {im(v.fark('net', 'A2', 'A0')['medyan'])} milyon TL {KOSUL}")
    f = v.fark("tl", "A1", "A2")
    yaz(f"yalnız mesafe sınırını {s(v.secilen['sinir'])} km'ye indirmek (A1): {iki_taban(v, 'A1')}; hüküm: {hukum_metni(v, 'A1', 'A2')}, A2'den fark yollarda {im2(f['en_az'])} … {im2(f['en_cok'])} milyon TL")
    if ayni := [ad_(ad) for ad in TESISLI if v.ayni_gun(ad)]:
        yaz(f"satış farkı sıfır olan {s(len(ayni))} ağın ({'; '.join(ayni)}) net hükmü {GUN_KURALI} geçerlidir (BİR GÜN KAÇA, Gün çizgisi)")
    if v.am is not None:
        aglar = _am_aglar(v)
        n = sum(len(set(_uc_hukum(v, ad).values())) == 1 for ad in aglar)
        yaz(f"günleri bugünkünden farklı {s(len(aglar))} ağın {s(n)} tanesinde AYNI MAL bölümündeki üç satış ölçümü aynı hükmü veriyor" + ("; ötekilerde bu tablonun hükmü tek başına yazılmaz" if n < len(aglar) else "")
            if n else f"günleri bugünkünden farklı {s(len(aglar))} ağın hiçbirinde AYNI MAL bölümündeki üç satış ölçümü aynı hükmü vermiyor: bu tablonun hükmü tek başına yazılmaz")
        yaz("berabere \"eşit\" değil, \"ayırt edilemedi\" demektir")


def _say(x: Mapping[str, str], h: str) -> int:
    return sum(y == h for y in x.values())


def bir_gun(v: Veri) -> None:
    bolum("BİR GÜN KAÇA")
    yaz("fiyat: ağın A2'ye göre yıllık maliyet farkı ÷ kazandığı ortalama replenishment günü. Getiri: aynı ağın brüt kâr farkı ÷ aynı gün. İkisi de \"ortalama bir gün\" içindir, yılda milyon TL")
    en = max(v.gun_kazanci(ad) for ad in TESISLI)
    yaz(f"bu ağlar en çok ortalama {s(en, 2)} gün kazandırıyor" + (", hiçbiri tam bir gün değil: fiyat, küçük kazancın tam güne oranlanmış halidir. Kazanç küçüldükçe oran büyür, tek başına okunmaz" if en < 1 else ""))
    satir, fiyatli = [], {}
    for ad in TESISLI:
        f, g = _gun_fiyati(v, ad)
        if f is None:
            satir.append([ad_(ad), s(v.gun_kazanci(ad), 2), im2(v.fark("tl", ad, "A2")["medyan"]), f"gün kazandırmıyor ({GUN_KURALI})", "", "", "", ""])
            continue
        fiyatli[ad] = (f, g)
        satir.append([ad_(ad), s(f["gun"], 2), im2(v.fark("tl", ad, "A2")["medyan"]), m2(f["fiyat"]), ust_(v, ad, m2(f["getiri"])), f"{m2(g['en_az'])} … {m2(g['en_cok'])}", isaret(g), "yazılmaz: işaret değişiyor" if karisik(g) else yd(f["getiri"] / f["fiyat"])])
    tablo(["ağ", "kazanılan gün", "A2'ye göre maliyet", "bir günün fiyatı", "bir günün getirdiği brüt kâr", "getiri, yollarda en düşük … en yüksek", "getirinin işareti", "getiri / fiyat"], satir)
    for ad in TESISLI:
        if ad in fiyatli:
            f, g = fiyatli[ad]
            yaz(f"{ad_(ad)}: ortalama {s(f['gun'], 2)} gün kazandırıyor. Bir gün yılda {m(f['fiyat'])} milyon TL'ye geliyor; o güne düşen brüt kâr farkı {im(f['getiri'])} milyon TL "
                f"({'üst sınır; ' if ust_sinir(v, ad) else ''}medyan; yollarda {im(g['en_az'])} ile {im(g['en_cok'])} arasında, {isaret(g)}). {_karsilar(v, ad)}")
        else:
            x = v.gun_kazanci(ad)
            yaz(f"{ad_(ad)}: {GUN_KURALI} gün kazandırmıyor" + (f", ortalama {s(-x, 2)} gün kaybettiriyor" if x <= -sb.GUN_ESIGI else "") + f"; A2'ye göre {im(v.fark('tl', ad, 'A2')['medyan'])} milyon TL{_neden_gunsuz(v, ad)}")
    if v.am is not None:
        yaz("bu tablonun getirisi yalnız önceden yazılmış ölçümdendir; aynı sayım üç ölçümle AYNI MAL bölümündedir")
    alt("Hız en çok ne getirirdi")
    b, gun = topla.dagilim(v.kar["bir_gun"]), v.repl_gun("A0") - 1
    yaz(f"bütün mağazalara 1 günde ulaşılsa (kurulabilir bir ağ değil, sınır): ortalama {s(gun, 2)} gün kazanılır, {satis_metni(v, 'bir_gun', b)}; gün başına {m(b['medyan'] / gun)} milyon TL")
    u, kayip = v.kar["uc_gun"][0], 3 - v.repl_gun("A0")
    yaz(f"bütün mağazalara 3 günde ulaşılsa: ortalama {s(kayip, 2)} gün kaybedilir, {satis_metni(v, 'uc_gun')}; kaybedilen gün başına {im(u / kayip)} milyon TL")
    if fiyatli:
        ucuz = min(fiyatli, key=lambda ad: v.fark("tl", ad, "A2")["medyan"])
        hizli = max(fiyatli, key=lambda ad: v.gun_kazanci(ad))
        for ad, soz in ((ucuz, "gün kazandıran en ucuz ağ"), (hizli, "en çok gün kazandıran ağ")) if ucuz != hizli else ((ucuz, "gün kazandıran ağların hem en ucuzu hem en hızlısı"),):
            yaz(f"{soz} {ad_(ad)}, A2'ye göre {im(v.fark('tl', ad, 'A2')['medyan'])} milyon TL. {_sinir_yeter(v, ad)}")
    _gun_cizgisi(v)


def _cizgi_durumlari(v: Veri) -> dict[tuple[str, int, str], dict]:
    """(ağ, tesisin Gebze'ye sayılan günü, bağlama) -> günlerin özeti. Bağlama: `yeniden` (hızlı atama o günlerle baştan), `ayni` (koşudaki)."""
    veri, sonuc = v.cizgi(), {}
    tesis = gun_cizgisi.tesisler(veri)
    for ad in TESISLI:
        t = KOLLAR[ad]
        asil = tesis[t.tesis[1]]["gun"]
        kosulan = gun_cizgisi.gunler(veri, ad, None, None if t.atama == HIZ else v.secilen["atama"][ad])
        for gun in (asil, 2 if asil == 1 else 1):
            if t.atama == HIZ:
                sonuc[ad, gun, "yeniden"] = gun_cizgisi.ozet(gun_cizgisi.gunler(veri, ad, gun))
            sonuc[ad, gun, "ayni"] = gun_cizgisi.ozet(gun_cizgisi.gunler(veri, ad, gun, {**v.secilen["atama"].get(ad, {}), **kosulan.tesis_id}))
    return sonuc


def _gun_cizgisi(v: Veri) -> None:
    """Hangi tesisin gün kazandırdığı, veri setinin uzaklığı güne çeviren basamağından gelir. Hesaptır: günler yeniden sayılır, kol koşmaz."""
    alt("Gün çizgisi: günü veri setinin kuralı belirliyor")
    tesis, d, (e1, e2) = gun_cizgisi.tesisler(v.cizgi()), _cizgi_durumlari(v), ls.TRANSIT_ESIKLERI_KM
    yaz(f"kural, kuş uçuşu uzaklıkla: {s(e1)} km'ye kadar 1 gün, {s(e2)} km'ye kadar 2 gün, ötesi 3 gün. Aktarmada gün, Gebze–tesis günü ile tesis–mağaza gününün toplamı eksi 1'dir. Depoda stok bölgede durur: gün yalnız tesis–mağaza günüdür")
    tablo(["tesis", "Gebze'ye kuş uçuşu km", "yol km", "sayılan gün", "en yakın çizgi"],
          [[_TESIS_ADI[t], s(x["hava_km"]), s(x["km"]), s(x["gun"]), f"{s(x['cizgi'])} km'nin {s(abs(x['uzaklik']))} km {'ötesinde' if x['uzaklik'] > 0 else 'içinde'}"] for t, x in tesis.items()])
    a, i = tesis["ANKARA"], tesis["IZMIR"]
    if a["gun"] != i["gun"]:
        yaz(f"Ankara ile İzmir'in Gebze'ye yolu birbirine yakın ({s(a['km'])} ve {s(i['km'])} km), sayılan günleri farklı ({s(a['gun'])} ve {s(i['gun'])}): arada {s(e1)} km çizgisi var. Aktarmaların gün kazandırıp kazandırmaması bu çizgiye bağlıdır")
    yaz("aşağıda tesisin Gebze'ye kaç gün sayıldığı değiştirildi, günler yeniden hesaplandı. Koşu değildir: satış ölçülmedi, fatura yeniden ölçülmedi")
    satir = []
    for (ad, gun, bag), x in d.items():
        asil, hiz = gun == tesis[KOLLAR[ad].tesis[1]]["gun"], KOLLAR[ad].atama == HIZ
        if asil and hiz and bag == "ayni":
            continue
        satir.append([ad_(ad), f"{s(gun)}{' (veri seti)' if asil else ''}", "koşudaki" if asil or bag == "ayni" else "yeni günlerle yeniden", s(x["bagli"]), s(x["erken"]), s(x["gec"]), isaretli(x["kazanc"], 2)])
    tablo(["ağ", "tesis kaç gün sayılıyor", "mağazaların bağlanması", "bağlı mağaza", "günü kısalan mağaza", "günü uzayan mağaza", "kazanılan ortalama replenishment günü"], satir)
    for ad in ("A4_hiz", "A3_hiz"):
        t = KOLLAR[ad].tesis[1]
        asil, yeni = tesis[t]["gun"], 2 if tesis[t]["gun"] == 1 else 1
        x, y = d[ad, asil, "yeniden"], d[ad, yeni, "yeniden"]
        yaz(f"{ad_(ad)}: {_TESIS_ADI[t]} {s(yeni)} gün sayılsaydı günü kısalan mağaza {s(x['erken'])} yerine {s(y['erken'])}, kazanılan ortalama gün {s(x['kazanc'], 2)} yerine {s(y['kazanc'], 2)} olurdu; bağlı mağaza {s(x['bagli'])} yerine {s(y['bagli'])}")
    for ad in ("A3_hiz", "A3_maliyet"):
        if i["gun"] == 2 and (x := d[ad, 1, "ayni"])["kazanc"] >= sb.GUN_ESIGI:
            tl = v.fark("tl", ad, "A2")["medyan"]
            yaz(f"{ad_(ad)}, İzmir 1 gün sayılsa ve mağazaların bağlanması koşudaki gibi kalsa: taşıma planı güne bakmaz, fatura A2'ye göre {im(tl)} milyon TL kalır (yoldaki trafiğin şansı dışında). "
                f"{s(x['erken'])} mağazanın günü kısalır, bir günün fiyatı {m(tl / x['kazanc'])} milyon TL olur. Satışı ölçülmedi: bu durumda İzmir için net hüküm yok")
    if (x := d["A3_hiz", 1, "yeniden"])["bagli"] != (y := d["A3_hiz", 1, "ayni"])["bagli"]:
        yaz(f"İzmir 1 gün sayılınca hızlı atama {s(y['bagli'])} yerine {s(x['bagli'])} mağazayı bağlar; bu bağlamanın faturası ölçülmedi")
    depo = [ad for ad in TESISLI if depolu(ad)]
    if _depolar_ayni(v, d):
        yaz(f"depoları etkilemez: tesisin Gebze'ye sayılan günü değişince {s(len(depo))} depo ağının hiçbirinde bağlı mağaza, günü kısalan mağaza ve kazanılan gün değişmiyor")
    if v.ayni_gun("A3_hiz") and v.ayni_gun("A3_maliyet"):
        yaz(f"İzmir aktarmasının \"gün kazandırmıyor\", \"satış farkı sıfır\" ve \"neti A2'den pahalı\" hükümleri bu raporun her yerinde {GUN_KURALI} geçerlidir. Kendi tırınız tesise bir gecede varıyorsa aktarma gün kazandırabilir; satışı ölçülmedi")


def _depolar_ayni(v: Veri, d: Mapping) -> bool:
    return all(len({tuple(x.values()) for (ad, _, _), x in d.items() if ad == depo}) == 1 for depo in TESISLI if depolu(depo))


def _cizgi_tutar(v: Veri, ad: str) -> bool:
    """Hesabın bağlaması, günleri ve kazancı, veri setinin günüyle, koşunun ölçtüğüdür."""
    x, b = gun_cizgisi.gunler(v.cizgi(), ad, None, None if KOLLAR[ad].atama == HIZ else v.secilen["atama"][ad]), v.magaza(ad, 0)
    b = b[b.teslimat > 0]
    return list(x.index) == list(b.index) and list(x.gun) == list(b.hedef_gun) and list(x.tesis_id) == list(b.tesis_id) and abs(gun_cizgisi.ozet(x)["kazanc"] - v.gun_kazanci(ad)) <= 1e-9


def _neden_gunsuz(v: Veri, ad: str) -> str:
    """Aktarma neden gün kazandırmıyor: malı önce tesise, sonra mağazaya gider (gün: ikisinin toplamı eksi 1, motorun kuralı)."""
    t = KOLLAR[ad].tesis[1]
    a, b = (next(x["magaza"] for x in v.k["demo"] if x["kol"] == k) for k in ("A0", ad))
    bagli = [(m_, x, y) for m_, x, y, yer in zip(b["magaza_id"], a["gun"], b["gun"], b["tesis_id"]) if yer == t and x is not None]
    kendi = {x for m_, x, _ in bagli if v.h["magaza"][m_] == _TESIS_ADI[t]}
    if depolu(ad) or len(kendi) != 1 or any(x != y for _, x, y in bagli):
        return ""
    return (f". Nedeni: {_TESIS_ADI[t]} Gebze'den zaten {s(next(iter(kendi)))} gündür. Aktarma malı önce oraya götürür, sonra mağazaya dağıtır; gün, iki yolun toplamı eksi 1'dir (gece yolda geçer). "
            f"Tesise bağlanan {s(len(bagli))} mağazanın hepsi bugünküyle aynı günde alıyor")


def _sinir_yeter(v: Veri, ad: str) -> str:
    """Bütün mağazalara 1 günde ulaşmanın getirisi yalnız "karşılamıyor" demeye yarar: ağın kendisi o kadar gün kazandırmaz."""
    b, f = v.kar["bir_gun"], v.fark("tl", ad, "A2")["yollar"]
    n = sum(b[y] >= f[y] for y in f)
    if n == 0:
        return f"Bütün mağazalara 1 günde ulaşmanın getireceği {m(statistics.median(b.values()))} milyon TL bile bunu hiçbir yolda karşılamıyor"
    return (f"Bütün mağazalara 1 günde ulaşmanın brüt kâr farkı (medyan {im(statistics.median(b.values()))} milyon TL) {s(len(f))} yolun {s(n)} tanesinde bu paradan büyük. Bu, ağın lehine kanıt değildir, yalnız ağı elemeye yetmez: "
            f"ağın kendisi ortalama {s(v.gun_kazanci(ad), 2)} gün kazandırıyor, {satis_metni(v, ad)}")


def _gun_fiyati(v: Veri, ad: str) -> tuple[dict | None, dict | None]:
    gun, kar = v.gun_kazanci(ad), v.fark("kar", ad, "A2")
    f = secim.gun_fiyati(v.fark("tl", ad, "A2")["medyan"], kar["medyan"], gun)
    return f, f and topla.dagilim({y: x / gun for y, x in kar["yollar"].items()})


def _karsilar(v: Veri, ad: str) -> str:
    """Yol yol: o yolun brüt kâr farkı o yolun maliyet farkını karşılıyor mu (günün getirisi ile fiyatı aynı güne bölünür)."""
    x = v.fark("net", ad, "A2")["yollar"].values()
    n = sum(y <= 0 for y in x)
    ek = " (satış etkisi üst sınırından)" if n and ust_sinir(v, ad) else ""
    if n in (0, len(x)):
        return f"Getirisi fiyatını {'hiçbir yolda karşılamıyor' if n == 0 else 'her yolda karşılıyor'}{ek}"
    return f"Getirisi fiyatını {s(len(x))} yolun {s(n)} tanesinde karşılıyor{ek}: yoldan yola işaret değişiyor, hüküm yok"


def yollar(v: Veri) -> None:
    bolum("YOLLAR")
    yaz(f"yılda milyon TL. Maliyetin yolu trafik ve boşaltma, satışınki talep tohumudur. A0'a göre farkların koşulu: {KOSUL}")
    alt("Maliyet")
    tablo(["ağ", *(f"yol {y}" for y in v.yollar)], [[ad_(ad), *(m2(v.tl[ad][y]) for y in v.yollar)] for ad in MERDIVEN])
    alt("Net fark, A2'ye göre")
    tablo(["ağ", *(f"yol {y}" for y in v.yollar)], [[ad_(ad), *(im2(x) for x in v.fark("net", ad, "A2")["yollar"].values())] for ad in MERDIVEN if ad != "A2"])


def yillar(v: Veri) -> None:
    bolum("YILLAR")
    d = v.k["pencere"]["yillar"]
    yaz(f"manşet penceresi {s(len(d))} dilimdir, her biri 52 hafta: " + "; ".join(f"{i}. yıl {a} … {b}" for i, (a, b) in enumerate(d, 1)) + f". Yılda milyon TL, yolların medyanı. A0'a göre farkların koşulu: {KOSUL}")
    if len(d) < 2:
        yaz("tek dilim: yıllar karşılaştırılmaz")
        return
    satir, hukumler, yolda = [], [], {}
    for ad in MERDIVEN:
        tl, kar = _yil(v, ad)
        t0, _ = _yil(v, "A0")
        t2, k2 = _yil(v, "A2")
        yol_farki = [{y: tl[i][y] - t2[i][y] - (kar[i][y] - k2[i][y]) for y in kar[i]} for i in range(len(d))]
        fark = [statistics.median(x.values()) for x in yol_farki]
        if ad != "A2":
            yolda[ad] = yol_farki
        hukumler.append((ad, fark))
        satir.append([ad_(ad), *(m2(statistics.median(x.values())) for x in tl), *("" if ad == "A0" else im2(statistics.median(tl[i][y] - t0[i][y] for y in tl[i])) for i in range(len(d))),
                      *("" if v.ayni_gun(ad) else ust_(v, ad, im2(statistics.median(x.values()))) for x in kar), *("" if ad == "A2" else im2(x) for x in fark)])
    ekle = [f"{i}. yıl" for i in range(1, len(d) + 1)]
    tablo(["ağ", *(f"maliyet {x}" for x in ekle), *(f"A0'a göre {x}" for x in ekle), *(f"brüt kâr farkı {x}" for x in ekle), *(f"net, A2'ye göre {x}" for x in ekle)], satir)
    donen = [ad_(ad) for ad, f in hukumler if ad != "A2" and min(f) < 0 < max(f)]
    yaz("brüt kâr farkının yollara dağılımı yıl yıl SATIŞ bölümündedir")
    yaz(f"net farkın medyanı yıldan yıla işaret değiştiren ağ: {'; '.join(donen) or 'yok'}")
    if x := [f"{e} {s(n)} ağ" for i, e in enumerate(ekle) if (n := sum(karisik(topla.dagilim(f[i])) for f in yolda.values()))]:
        yaz(f"bu, kararlılık demek değildir: net farkı aynı yılın içinde yoldan yola işaret değiştiren ağ sayısı {', '.join(x)} ({s(len(yolda))} ağdan)")
    alt("Bir günün getirisi, yıl yıl")
    for ad in (*(x for x in TESISLI if v.gun_kazanci(x) >= sb.GUN_ESIGI), "bir_gun"):
        kar = [topla.dagilim(x) for x in _yil(v, ad)[1]]
        gun = _yil_gun(v, ad)
        yaz(f"{ad_(ad)}: " + "; ".join(f"{i}. yıl {s(g, 2)} gün, {im(k['medyan'])} milyon TL, gün başına {im(k['medyan'] / g)} ({'üst sınır; ' if ust_sinir(v, ad) else ''}medyan; yollarda {im(k['en_az'] / g)} … {im(k['en_cok'] / g)}, {isaret(k)}){_yil_fiyati(v, ad, i - 1)}"
                                         for i, (g, k) in enumerate(zip(gun, kar), 1)))


def _yil(v: Veri, ad: str) -> tuple[list[dict], list[dict]]:
    """Dilim başına yol -> maliyet (yalnız kollarda; adetle düzeltilen kolda pencerenin düzeltmesiyle) ve yol -> brüt kâr farkı."""
    tl = [{y: z + v.tl[ad][y] - v.ozet[ad][y]["yillik_tl"] for y, z in _yollu(x).items()} for x in v.k["kollar"][ad]["maliyet"]["yillar"]] if ad in KOLLAR else []
    return tl, [_yollu(x["yollar"]) for x in v.k["satis"][ad]["yil_brut_kar_farki"]]


def _yil_gun(v: Veri, ad: str) -> list[float]:
    """Dilim başına kazanılan replenishment günü; tek depolu ağların günü aynıdır."""
    return [x["gun"] for x in v.k["gun_degeri"][ad]["yillar"]] if ad in SINIR_KOSULARI else [x["kazanilan_gun"] for x in v.k["karsilastirma"][ad]["yillar"]]


def _yil_fiyati(v: Veri, ad: str, i: int) -> str:
    f = None if ad in SINIR_KOSULARI else v.k["karsilastirma"][ad]["yillar"][i]["gun_fiyati"]
    return f", günün fiyatı {m(f['fiyat'])}" if f else ""


def haftalar(v: Veri) -> None:
    bolum("HAFTALAR")
    def tl(ad: str) -> dict[str, float]:
        h = v.k["kollar"][ad]["maliyet"]["haftalik"]
        return {w: sum(x) for w, *x in zip(h["hafta"], h["son_ayak_tl"], h["ana_hat_tl"], h["el_degistirme_tl"])}
    a0, a2 = tl("A0"), tl("A2")
    f = {w: a2[w] / a0[w] - 1 for w in a0}
    yaz(f"yol 0, {s(len(a0))} hafta, yalnız değişen giderler (sabit gider ve açılış payı yok). A2 haftaların {s(sum(x < 0 for x in f.values()))} tanesinde A0'dan ucuz; "
        f"haftalık fark medyan {iyd(statistics.median(f.values()))}, en iyi {iyd(min(f.values()))}, en kötü {iyd(max(f.values()))} {KOSUL}")
    yaz(f"bugünkü haftalık fatura medyan {s(statistics.median(a0.values()) / 1e3)} bin TL, en pahalı hafta {s(max(a0.values()) / 1e3)} bin TL; A2'de {s(statistics.median(a2.values()) / 1e3)} ve {s(max(a2.values()) / 1e3)} bin TL")
    asan = {ad: [t for t in v.k["kollar"][ad]["maliyet"]["tesis"] if t["tesis_id"] != "GEBZE" and t["kapasite_ihlali_hafta"]] for ad in TESISLI}
    for ad, t in asan.items():
        for x in t:
            yaz(f"kapasite, {ad_(ad)}: {s(len(a0))} haftanın {s(x['kapasite_ihlali_hafta'])} tanesinde aşılıyor; en dolu hafta {s(x['hafta_palet_max'])} palet, kapasite {s(x['kapasite_palet_hafta'])}")
    yaz(f"kapasitesini hiçbir haftada aşmayan ağlar: {'; '.join(ad_(ad) for ad, t in asan.items() if not t) or 'yok'}. Aşan ağ elenmedi, aşan haftanın ek gideri de sayılmadı")


def zayif_taban(v: Veri) -> None:
    bolum("ZAYIF TABAN")
    yaz(f"aynı tesisler bugünkü kuralla (her tesis {s(ls.PARSIYEL_ESIK_KM)} km'ye kadar kendi kamyonuyla). Maliyet {s(len(v.yollar))} yolun medyanı; yılda milyon TL, artı pahalı")
    satir = []
    for ad in ZAYIF:
        f0, f2 = v.fark("tl", ad, "A0"), v.fark("tl", ad, "A2")
        n0, n2 = v.fark("net", ad, "A0"), v.fark("net", ad, "A2")
        satir.append([ad_(ad), m2(v.maliyet(ad)), im2(f0["medyan"]), im2(f2["medyan"]), s(v.ozet[ad][0]["repl_gun"], 2), isaretli(-v.gun_kazanci(ad, "A0"), 2), _uzun(v, ad),
                      kar_hucre(v, ad), "hepsi" if v.tam(ad) else "yalnız yol 0", im2(n0["medyan"]), hukum_metni(v, ad, "A0"), im2(n2["medyan"]), hukum_metni(v, ad, "A2")])
    tablo(["ağ", "maliyet", "A0'a göre", "A2'ye göre", "replenishment günü", "gün farkı (artı uzuyor)", "3 günden geç varan mal", "brüt kâr farkı", "satış yolu", "net, A0'a göre", "hüküm", "net, A2'ye göre", "hüküm (A2)"], satir)
    olcek_notu(v, ZAYIF)
    ucuz = [ad for ad in ZAYIF if v.fark("tl", ad, "A0")["medyan"] < 0]
    if not ucuz:
        yaz("bugünkü kuralla hiçbir tesisin maliyeti medyanda A0'ınkinden düşük değil")
    if x := [f"{ad_(ad)} ({isaret(f)})" for ad in ZAYIF if ad not in ucuz for f in (v.fark("tl", ad, "A0"),) if f["eksi"]]:
        yaz(f"medyanda pahalı ama yoldan yola işaret değişiyor: {'; '.join(x)}")
    for ad in ucuz:
        _ucuz_gorunen(v, ad)


def _ucuz_gorunen(v: Veri, ad: str) -> None:
    """Bugünkü kuralla maliyeti A0'dan düşük çıkan tesis: kaç yolda, berabere eşiğinin neresinde, A2'ye göre ne. Yalnız A2'den her yolda
    pahalıysa "tuzak"tır."""
    f0, f2, n, gun = v.fark("tl", ad, "A0"), v.fark("tl", ad, "A2"), len(v.yollar), -v.gun_kazanci(ad, "A0")
    esik = sb.BERABERE_PAY * v.a2
    kac = f"{n} yolun hepsinde ucuz görünüyor" if f0["eksi"] == n else f"{n} yolun {f0['eksi']} tanesinde ucuz görünüyor, yoldan yola işaret değişiyor"
    esikte = f"; fark, {m(esik)} milyon TL'lik berabere eşiğinin altında" if abs(f0["medyan"]) < esik else ""
    a2 = "her yolda pahalı" if f2["eksi"] == 0 and f2["en_az"] > 0 else "her yolda ucuz" if f2["en_cok"] < 0 else "yoldan yola işaret değişiyor"
    yaz(f"{'tuzak' if a2 == 'her yolda pahalı' else 'bugünkü kuralla ucuz görünen'}: {ad_(ad)}. Maliyeti bugünkü ağa göre {kac} (medyan {im(f0['medyan'])} milyon TL{esikte}); "
        f"kuralı düzeltilmiş tek depoya (A2) göre {im(f2['medyan'])} milyon TL, {a2} {KOSUL}. "
        + (f"Ortalama replenishment günü {s(gun, 2)} gün uzuyor, " if gun >= sb.GUN_ESIGI else f"Ortalama replenishment günü farkı {isaretli(gun, 2)}; ") + satis_metni(v, ad)
        + (". Yavaşlayan bir ağda artı çıkan bu fark kazanç sayılmaz: tek yoldur ve tek yolun oynaması bundan büyüktür" if gun >= sb.GUN_ESIGI and not v.tam(ad) and (z := tek_yol_sapmasi(v)) and 0 < statistics.median(v.kar[ad].values()) < z[0] else ""))
    parsiyel, kamyon = _uzayan(v, ad)
    if parsiyel:
        yaz(f"  kamyondan parsiyele geçip geciken şehirler: {_gun_listesi(parsiyel)}. Bugün Gebze'nin {s(ls.PARSIYEL_ESIK_KM)} km'si içindedirler ve kamyonla giderler; yeni tesise {s(ls.PARSIYEL_ESIK_KM)} km'den uzaktırlar")
        pay = [x["a2_parsiyel_palet_pay"] for x in v.k["ayrinti"]["sehir"] if x["sehir"] in parsiyel]
        yaz(f"  malı parsiyele vermek için tesis gerekmez: yüke göre kural (A2), tesissiz ve günleri uzatmadan, bu şehirlerin her birinde malın {'tamamını' if min(pay) > 1 - 1e-9 else f'en az {yd(min(pay), 0)} kadarını'} parsiyele veriyor (paletle)")
    if kamyon:
        yaz(f"  yine kamyonla gidip geciken şehirler: {_gun_listesi(kamyon)}")
    _sehir_payi(v, ad, list(parsiyel))


def _sehirler(v: Veri, ad: str, yol: int) -> tuple[pd.DataFrame, float]:
    """Bugünkü kurallı ağın A0'a göre yıllık farkı: (ikinci tesise bağlı şehir -> `a0`, `ag` son ayağı, `ortak`, `palet`; Gebze'de
    kalanların son ayak farkı). `ortak`: ana hat ile elden geçirmenin payı, tesisten geçen malın paletine bölünmüş."""
    a, b, z = v.magaza("A0", yol), v.magaza(ad, yol), v.ozet[ad][yol]
    t = pd.DataFrame({"sehir": b.sehir, "a0": a.son_ayak_tl * yil_carpani(v), "ag": b.son_ayak_tl * yil_carpani(v), "palet": b.palet})
    bagli = b.tesis_id != "GEBZE"
    x = t[bagli].groupby("sehir")[["a0", "ag", "palet"]].sum()
    x = x[x.palet > 0]
    x["ortak"] = (z["yillik_ana_hat_tl"] + z["yillik_el_degistirme_tl"]) * x.palet / x.palet.sum()
    x["fark"] = x.ag - x.a0 + x.ortak
    return x.loc[sorted(x.index, key=hikaye.sira)], float((t.ag - t.a0)[~bagli].sum())


def _sehir_payi(v: Veri, ad: str, gecen: Sequence[str]) -> None:
    """Farkın şehirlere dağılımı (yol 0) ve kamyondan parsiyele geçen şehirlerin payı (bütün yollar)."""
    x, kalan = _sehirler(v, ad, 0)
    if x.empty:
        return
    z = v.ozet[ad][0]
    gider = z["yillik_sabit_tl"] + z["yillik_acilis_tl"]
    gunler = {c: _gun_araligi(v, k, x.index) for c, k in (("a0", "A0"), ("ag", ad))}
    yaz(f"  A0'a göre fark hangi şehirden geliyor: yol 0 (yayımlanan veri), yılda milyon TL, eksi ağ ucuz. Ana hat ve elden geçirme, tesisten geçen malın paletine bölündü {KOSUL}")
    satir = [[sehir, gunler["a0"][sehir], gunler["ag"][sehir], m2(y.a0), m2(y.ag), im2(y.ag - y.a0), im2(y.ortak), im2(y.fark)] for sehir, y in x.iterrows()]
    satir += [["Gebze'de kalan şehirler", "", "", "", "", im2(kalan), "", im2(kalan)], ["tesisin sabit gideri ve açılış payı", "", "", "", "", "", "", im2(gider)],
              ["toplam: ağın A0'a göre farkı", "", "", "", "", im2((x.ag - x.a0).sum() + kalan), im2(x.ortak.sum()), im2(x.fark.sum() + kalan + gider)]]
    tablo(["şehir", "gün, A0", "gün, ağ", "son ayak, A0", "son ayak, ağ", "son ayak farkı", "ana hat + elden geçirme payı", "net farkı"], satir)
    if not (gecen := [y for y in gecen if y in x.index]):
        return
    tir, son, ortak, net_, oteki, onsuz, en_az = ls.ARAC_TIPLERI["tir"][0], {}, {}, {}, {}, {}, {}
    for yol in v.yollar:
        t, z = _sehirler(v, ad, yol)[0], v.ozet[ad][yol]
        g, f = t.loc[gecen], v.tl[ad][yol] - v.tl["A0"][yol]
        son[yol], ortak[yol], net_[yol], onsuz[yol] = (g.ag - g.a0).sum(), g.ortak.sum(), g.fark.sum(), f - g.fark.sum()
        oteki[yol] = t.fark.sum() - g.fark.sum()
        # ana hattan en çok ne azalır: kalan mal bütün tırları tam doldursa
        kalan_tir = min(z["ana_hat_tir"], math.ceil((t.palet.sum() - g.palet.sum()) / tir))
        en_az[yol] = f - son[yol] - z["yillik_ana_hat_tl"] * (1 - kalan_tir / z["ana_hat_tir"]) - z["yillik_el_degistirme_tl"] * g.palet.sum() / t.palet.sum()
    son, ortak, net_, oteki, onsuz, en_az = map(topla.dagilim, (son, ortak, net_, oteki, onsuz, en_az))
    aralik = lambda d: f"{im2(d['medyan'])} (yollarda {im2(d['en_az'])} … {im2(d['en_cok'])})"  # noqa: E731
    yaz(f"  kamyondan parsiyele geçen {liste(gecen)}, {s(len(v.yollar))} yolun medyanı: son ayak {aralik(son)}, ana hat ve elden geçirme payı {im2(ortak['medyan'])}, net {aralik(net_)} milyon TL; " + (f"bağlı öteki {s(len(x) - len(gecen))} şehrin neti {im2(oteki['medyan'])}, " if len(x) > len(gecen) else "") + f"tesisin gideri {im2(gider)}; ağın bütün farkı {aralik(v.fark('tl', ad, 'A0'))} {KOSUL}")
    hukum = ("ağ her yolda bugünkünden pahalı olurdu" if onsuz["en_az"] > 0 and en_az["en_az"] > 0 else "ağ her yolda yine bugünkünden ucuz olurdu" if onsuz["en_cok"] < 0
             else "ağın bugünkünden ucuz mu pahalı mı olacağı bu hesapla söylenemez")
    yaz(f"  {liste(gecen)} bugünkü gibi Gebze'den kamyonla gitseydi {hukum}: A0'a göre pay palete göre bölününce {aralik(onsuz)}; kalan mal ana hat tırlarını tam doldursa bile en az {im2(en_az['en_az'])} milyon TL. Bu bir hesaptır, ayrıca koşulmadı {KOSUL}")


def _gun_araligi(v: Veri, ad: str, sehirler: Iterable[str]) -> dict[str, str]:
    """Şehir -> malı olan mağazalarının hedef günü (birden çoksa en azı ve en çoğu)."""
    b = v.magaza(ad, 0)
    g = b[b.palet > 0].groupby("sehir").hedef_gun
    return {x: s(a) if a == c else f"{s(a)}–{s(c)}" for x in sehirler for a, c in ((g.min()[x], g.max()[x]),)}


def _gun_listesi(x: Mapping[str, tuple[int, int]]) -> str:
    return "; ".join(f"{ad} {s(a)} günden {s(b)} güne" for ad, (a, b) in x.items())


def _uzun(v: Veri, ad: str) -> str:
    """Hedefi 4 gün ve ötesi olan malın payı (adet): aktarmadan sonra parsiyelle giden."""
    return yd(max(0.0, 1 - sum(v.ozet[ad][0][f"gun{g}_pay"] for g in (1, 2, 3))))


def _uzayan(v: Veri, ad: str) -> tuple[dict, dict]:
    """Bugün Gebze'den kamyonla giderken bu ağda ikinci tesisten daha geç varan şehirler (alfabeyle): parsiyele geçenler, kamyonda kalanlar.
    Şehir -> (bugünkü gün, ağdaki gün)."""
    bugun, x = ({m: (t, g, p) for m, t, g, p in zip(*(d["magaza"][k] for k in ("magaza_id", "tesis_id", "gun", "parsiyel")))}
                for d in (next(y for y in v.k["demo"] if y["kol"] == k) for k in ("A0", ad)))
    sonuc = {True: {}, False: {}}
    for magaza, (tesis, gun, parsiyel) in x.items():
        _, g0, p0 = bugun[magaza]
        if tesis != "GEBZE" and gun > g0 and p0 is False:
            sonuc[parsiyel][v.h["magaza"][magaza]] = (g0, gun)
    return tuple({y: z[y] for y in sorted(z, key=hikaye.sira)} for z in (sonuc[True], sonuc[False]))


def coklu(v: Veri) -> None:
    bolum("ÇOKLU TESİS")
    olcek_notu(v, COKLU)
    yaz("birden çok ikinci tesis, yüke göre kural, hızlı atama; Ankara stoklu depodur. Kontroldür, aday değildir. Ankara ile Adana depolarının satış etkisi üst sınırdır")
    tablo(["ağ", "maliyet", "A0'a göre", "A2'ye göre", "kazanılan gün (A2)", "brüt kâr farkı", "satış yolu", "net, A2'ye göre", "hüküm (A2)"],
          [[ad_(ad), m2(v.maliyet(ad)), im2(v.fark("tl", ad, "A0")["medyan"]), im2(v.fark("tl", ad, "A2")["medyan"]), s(v.gun_kazanci(ad), 2), kar_hucre(v, ad),
            "hepsi" if v.tam(ad) else "yalnız yol 0", im2(v.fark("net", ad, "A2")["medyan"]), hukum_metni(v, ad, "A2")] for ad in COKLU])
    yaz(f"A0'a göre farkların koşulu: {KOSUL}")
    kazanc = {ad: v.gun_kazanci(ad) for ad in (*TESISLI, *COKLU)}
    hizli = [ad for ad, x in kazanc.items() if x >= max(kazanc.values()) - 1e-9]
    yaz(f"ölçülen ağlardan en hızlısı{'' if len(hizli) == 1 else ', aynı günlerle'}: " + "; ".join(f"{ad_(ad)}, A2'ye göre {im(v.fark('tl', ad, 'A2')['medyan'])} milyon TL" for ad in hizli)
        + f". Ortalama replenishment günü {s(v.repl_gun(hizli[0]), 2)}, A2'den {s(kazanc[hizli[0]], 2)} gün kısa")


def geriye(v: Veri) -> None:
    bolum("GERİYE BAKINCA")
    f = v.fark("tl", "geriye", "A2")
    yaz("her sefer için ölçülen bedeli ucuz olan yol seçilir; sonucu gördüğü için uygulanamaz. Kuralın, aynı seferlerle, yalnız kamyon–parsiyel seçiminde kaçırdığı en çok parayı verir (kiralık prim payıyla). Seferleri değiştirmek, örneğin bir kamyona birkaç şehir vermek burada yoktur; o PAZARTESİ'dedir")
    yaz(f"yılda {m(v.maliyet('geriye'))} milyon TL; A2'ye göre {im(f['medyan'])} milyon TL (yollarda {im(f['en_az'])} … {im(f['en_cok'])}), A2 maliyetinin {yd(abs(f['medyan']) / v.maliyet('A2'))} kadarı. "
        f"A0'a göre {im(v.fark('tl', 'geriye', 'A0')['medyan'])} milyon TL {KOSUL}")


def gec_kalma(v: Veri) -> None:
    bolum("GEÇ KALMA")
    n = s(v.gun // 7)
    alt("Kendi kamyonları")
    yaz(f"{n} haftanın toplamı, yolların medyanı. Kamyonla gidip mağazanın penceresini ya da gününü kaçıran teslimat geç sayılır. Parsiyelin saati bilinmez, geç kalıp kalmadığı da")
    tablo(["ağ", "teslimat", "kamyonla", "geç kamyon", "kamyonlu teslimatta payı", "Rota dizisinin tanımıyla geç"],
          [[ad_(ad), s(v.ozet[ad][0]["teslimat"]), s(k), s(g), yd(g / k), s(v.medyan(ad, "gec_rota"))] for ad in ("A0", "A1", "A2") for k, g in ((v.medyan(ad, "kamyonlu_teslimat"), v.medyan(ad, "gec")),)])
    yaz("Rota dizisi, Lumoda'nın kamyonla gönderdiği malı parsiyele veren planda o teslimatı geç sayıyordu, çünkü saati bilinmiyor. O tanımla parsiyele geçen her mal geç görünür; bu yüzden o dizi bu seçeneği hiç denemedi")
    (g1, k1), (g2, k2) = ((v.medyan(ad, "gec"), v.medyan(ad, "kamyonlu_teslimat")) for ad in ("A1", "A2"))
    yaz(f"A2'nin geç kamyonu A1'inkinden {'çok' if g2 > g1 else 'az' if g2 < g1 else 'farklı değil'}: {s(g2)} ve {s(g1)}; kamyonlu teslimatta {yd(g2 / k2)} ve {yd(g1 / k1)}" + (". A2 daha ucuzdur ama bu bakımdan A1 daha iyidir" if g2 > g1 and v.maliyet("A2") < v.maliyet("A1") else ""))
    alt("Parsiyel habersiz bir gün geç kalırsa")
    p, gec = v.k["parsiyel"], v.secilen["geciken"]
    kazanc, kayip, kalan = (topla.dagilim(_yollu(p[k]["yollar"])) for k in ("kazanc", "geciken_brut_kar", "gecikince_kazanc"))
    kal_hafta = ((date.fromisoformat(v.k["kalibrasyon"]["pencere"][1]) - date.fromisoformat(v.k["kalibrasyon"]["pencere"][0])).days + 1) // 7
    pay = {ad: (sum(x.get(g, 0) for g in gec), sum(x.values())) for ad, x in (("kal", v.h["kal"]["yeni_teslimat"]), ("manset", v.h["manset"]["yeni_teslimat"]))}
    yaz(f"geciken mağaza: kalibrasyon yılında teslimatlarının yarısından çoğu Lumoda'nın kamyonundan parsiyele geçen {s(len(gec))} mağaza. Yeni geçen teslimatların {yd(_bol(*pay['manset']))} kadarı onlara gidiyor "
        f"(manşet penceresinin {n} haftasında {s(pay['manset'][1])} teslimattan {s(pay['manset'][0])}; kalibrasyonun {s(kal_hafta)} haftasında {yd(_bol(*pay['kal']))}, {s(pay['kal'][1])} teslimattan {s(pay['kal'][0])}); kalanı hiç gecikmeyen mağazalardadır")
    yaz("bu mağazaların bütün malı, kamyonla giden kısmı da, her seferinde habersiz bir gün geç varır. Yeni mağazanın açılış malı ve depodan outlete giden mal zamanında kalır")
    yaz(f"yüke göre kural (A2) yılda {m(kazanc['medyan'])} milyon TL kazandırıyor {KOSUL}" if kazanc["en_az"] > 0 else f"yüke göre kuralın (A2) maliyeti A0'a göre {im(-kazanc['medyan'])} milyon TL, {'her yolda pahalı' if kazanc['en_cok'] < 0 else 'yoldan yola işaret değişiyor'} {KOSUL}")
    yaz(f"bu mağazalara hep bir gün geç gelirse {satis_metni(v, 'geciken', kayip)}; A0'a göre geriye {m(kalan['medyan'])} milyon TL kalıyor (yollarda {m(kalan['en_az'])} … {m(kalan['en_cok'])}): "
        + _kalan(kazanc, kayip, kalan) + " [tarife bugünkü kalırsa]")
    if kayip["arti"]:
        yaz(f"{s(len(kayip['yollar']))} yolun {s(kayip['arti'])} tanesinde gecikme brüt kârı artırıyor görünüyor; o yollarda geriye kalan, gecikmesiz kazançtan ({m(kazanc['medyan'])}) büyük çıkıyor. Gecikme kâr getirir diye okunmaz: işaret yoldan yola dönüyor ve yukarıdaki {m(kalan['medyan'])} tek başına yazılmaz{'; üç ölçüm AYNI MAL bölümünde yan yanadır' if v.am else ''}")
    yaz(f"bütün mağazalara habersiz bir gün geç gelirse: {satis_metni(v, 'hepsi_gec')}. Bu koşu parsiyelin değil, bütün taşımanın gecikmesidir")


def _kalan(kazanc: Mapping, kayip: Mapping, kalan: Mapping) -> str:
    """Gecikmeden sonra kazanca ne olduğu, yolların hepsine bakarak."""
    if kazanc["en_az"] <= 0:
        return "gecikmeden önce de her yolda kazanç yoktu"
    if kalan["en_cok"] <= 0:
        return "kazanç bitiyor"
    if kalan["en_az"] <= 0:
        return "kazanç bazı yollarda bitiyor, yoldan yola işaret değişiyor"
    return "her yolda küçülüyor, hiçbirinde bitmiyor" if kayip["en_cok"] < 0 else "hiçbir yolda bitmiyor; gecikmenin satışa etkisi yoldan yola işaret değiştiriyor" if kayip["en_az"] < 0 else "gecikme kazancı küçültmüyor"


def _bol(a: float, b: float) -> float | None:
    return a / b if b else None


def tarife(v: Veri) -> None:
    bolum("TARİFE")
    t = v.k["duyarlilik"]["tarife"]
    carpan = list(t)
    yaz("bütün parsiyel tarifesi çarpılır, eski ve yeni parsiyel mal birlikte; yol 0, yılda milyon TL, satış yok. Yüke göre kural her tarifede yeniden karar verir: parsiyel pahalandıkça malı kamyona geri alır")
    tablo(["ağ", *(f"× {_carpan(c)}" for c in carpan)], [[ad_(ad), *(m2(t[c][ad]["yillik_tl"]) for c in carpan)] for ad in MERDIVEN])
    tablo(["harcama", *(f"× {_carpan(c)}" for c in carpan)], [[f"{ad_(ad)}, {soz}", *(m2(t[c][ad][alan]) for c in carpan)] for ad in ("A0", "A2") for soz, alan in (("kamyon", "kamyon_tl"), ("parsiyel", "parsiyel_tl"))])
    for ad in ("A1", "A2"):
        f = {c: t[c][ad]["yillik_tl"] - t[c]["A0"]["yillik_tl"] for c in carpan}
        biten = [c for c in carpan if f[c] >= 0]
        yaz(f"{ad_(ad)}, aynı tarifedeki A0'a göre: " + ", ".join(f"× {_carpan(c)} {im(x)}" for c, x in f.items()) + " milyon TL [parsiyel söz verdiği gün varırsa]; "
            + (f"kazanç × {_carpan(biten[0])} tarifede bitmiş" if biten else f"ölçülen en yüksek tarifede (× {_carpan(carpan[-1])}) A0'dan hâlâ ucuz"))
        son, dip = carpan[-1], max(carpan, key=lambda c: f[c])
        if not biten and dip != son and t[son][ad]["kamyon_tl"] > t[son]["A0"]["kamyon_tl"]:
            yaz(f"  bu aynı kazanç değildir: × {_carpan(dip)} tarifeye kadar {m(-f[dip])} milyon TL'ye iniyor, sonra yeniden büyüyor. × {_carpan(son)} tarifede {ad} kamyona {m(t[son][ad]['kamyon_tl'])} milyon TL harcıyor, A0 {m(t[son]['A0']['kamyon_tl'])}: "
                f"kazanç artık malı parsiyele vermekten değil, A0'ın uzaklık yüzünden parsiyele verdiği malı kamyona almaktan geliyor. \"Parsiyel {_carpan(son)} kat pahalansa da malı parsiyele vermek kazandırır\" diye okunmaz")
    sira = {c: min(ADAYLAR, key=lambda ad: t[c][ad]["yillik_tl"]) for c in carpan}
    yaz("maliyeti en az olan aday " + (f"her tarifede {ad_(sira[carpan[0]])}" if len(set(sira.values())) == 1 else "tarifeye göre değişiyor: " + ", ".join(f"× {_carpan(c)} {ad_(ad)}" for c, ad in sira.items())) + " (yalnız maliyet, satış sayılmadan)")
    for c, ad in sira.items():
        if ad != "A2":
            f, asan = t[c][ad]["yillik_tl"] - t[c]["A2"]["yillik_tl"], sum(z["kapasite_ihlali_hafta"] for z in v.k["kollar"][ad]["maliyet"]["tesis"] if z["tesis_id"] != "GEBZE")
            yaz(f"× {_carpan(c)} tarifede {ad_(ad)}, A2'ye göre {im(f)} milyon TL; {_yakin_soz(f, t[c]['A2']['yillik_tl'])}" + (f". Bugünkü malla kapasitesini {s(v.gun // 7)} haftanın {s(asan)} tanesinde aşıyor, aşımın bedeli sayılmadı" if asan else ""))
    alt("Kazancın bittiği tarife, plan sabitken")
    p, yil = v.k["parsiyel"], yil_carpani(v)
    yaz("burada A2 yeniden karar vermez: planı bugünkü tarifeyle kurulmuş halde kalır, yalnız fiyat değişir. Bu yüzden kazanç bir yerde biter; yukarıdaki tabloda ise kural kendini düzeltir")
    b = p["basabas"]
    yaz(f"yalnız yeni parsiyele geçen malın ({m(p['yeni_parsiyel_tl'])} milyon TL) tarifesi artarsa kazancın bittiği tarife: {_biter(b['tarife_carpani'], True)} [parsiyel söz verdiği gün varırsa]; {_gecikince(v, 'tarife_carpani')}")
    fark = (v.medyan("A2", "donem_parsiyel_tl") - v.medyan("A0", "donem_parsiyel_tl")) * yil
    if fark > 0:
        yaz(f"bütün parsiyelin tarifesi artarsa (A0'ın parsiyeli de pahalanır; A2 yılda {m(fark)} milyon TL daha çok parsiyel ödüyor) kazancın bittiği tarife: {_biter(1 + p['kazanc']['medyan'] / fark, True)} [parsiyel söz verdiği gün varırsa]")


def _yakin_soz(fark: float, taban: float) -> str:
    """Tek yoldan ölçülen maliyet farkı berabere eşiğinin neresinde."""
    return f"fark {_pay(sb.BERABERE_PAY)}'sinden {'az, berabere sayılır' if abs(fark) < sb.BERABERE_PAY * taban else 'büyük'} (yol 0, satışsız)"


def _pay(x: float) -> str:
    return f"%{s(100 * x)}"


def gecikince(v: Veri, kar: Mapping[int, float]) -> tuple[dict, dict]:
    """Geciken mağazaların yol yol brüt kâr farkından: A2'nin geriye kalan kazancı ve başabaşları (`topla.parsiyel_kazanci`'nin
    formülleri). Hangi satış ölçümü verilirse onunla hesaplar."""
    p = v.k["parsiyel"]
    kalan = topla.dagilim({y: v.ozet["A0"][y]["yillik_tl"] - v.ozet["A2"][y]["yillik_tl"] + x for y, x in kar.items()})
    return kalan, secim.basabas(kalan["medyan"], p["yeni_parsiyel_tl"], p["kamyon_once_tl"], p["kamyon_sonra_tl"])


def _basabas_metni(b: Mapping, ad: str) -> str:
    return _biter(b[ad] if ad != "kamyon_pay" or (b["bosalan_pay"] or 0) > 0 else None, ad == "tarife_carpani")


def _kararli(gec: Mapping, kalan: Mapping) -> bool:
    """Başabaş yazılabilir mi: gecikme her yolda zarar, geriye kazanç her yolda kalıyor."""
    return gec["eksi"] == len(gec["yollar"]) and kalan["en_az"] > 0


def _geciken(v: Veri) -> dict[str, tuple[dict, dict, dict, bool]]:
    """Ölçüm -> (gecikmenin brüt kâr farkı, geriye kalan kazanç, başabaşlar, kararlı mı)."""
    sonuc = {}
    for olcum, x in v.olcum.items():
        gec = topla.dagilim(x.kar["geciken"])
        kalan, b = gecikince(v, gec["yollar"])
        sonuc[olcum] = gec, kalan, b, _kararli(gec, kalan)
    return sonuc


def _yazilir(v: Veri) -> dict[str, dict]:
    """Başabaşı yazılabilecek ölçümler. Aynı malda gecikmenin zararındaki sapmanın yönü bilinmez: tek kararlı olan oysa hiçbiri yazılmaz."""
    x = {olcum: b for olcum, (_, _, b, kararli) in _geciken(v).items() if kararli}
    return {} if set(x) == {"ayni"} else x


def _olcum_adi(v: Veri, olcum: str) -> str:
    p = v.k["pencere"]
    yil, donem = v.k["kalibrasyon"]["pencere"][0][:4], f"{p['bas'][:4]}–{p['bit'][:4]}"
    return {"onceden": f"önceden yazılmış ölçüm, {donem}", "kal": f"motorun kuralı, {yil}", "ayni": f"aynı mal, {donem}"}[olcum]


def _am_yeri(v: Veri, ad: str) -> str:
    """Kararsız sayının yanına, öteki ölçümlerin verdiği."""
    if v.am is None:
        return ""
    if not (x := _yazilir(v)):
        return "; AYNI MAL bölümündeki üç ölçümden de yazılacak bir değer çıkmıyor"
    return "; AYNI MAL bölümünde kararlı olan ölçümlerden " + ", ".join(f"{_basabas_metni(b, ad)} ({_olcum_adi(v, o)})" for o, b in x.items()) + ("; o yılın zararı sonrakilerden küçük olabilir, sınırları oradadır" if "kal" in x else "")


def _gecikince(v: Veri, ad: str) -> str:
    """Gecikince başabaşın cümlesi (`ad`: `secim.basabas`'ın alanı). Gecikmenin etkisi ya da kalan kazanç yoldan yola işaret
    değiştiriyorsa medyanın başabaşı kararsızdır ve öyle yazılır."""
    d = topla.dagilim(v.kar["geciken"])
    kalan, b = gecikince(v, d["yollar"])
    n = len(d["yollar"])
    soz = f"geciken mağazalara hep bir gün geç gelirse medyandan {_basabas_metni(b, ad)}"
    if not karisik(d) and not karisik(kalan):
        return soz
    return (f"{soz}, KARARSIZ, tek başına yazılmaz: gecikme {s(n)} yolun {s(d['arti'])} tanesinde kârı artırıyor, {s(d['eksi'])} tanesinde azaltıyor; "
            + (f"kazanç {s(n - kalan['arti'])} yolda hiç kalmıyor" if kalan["arti"] < n else "kazanç her yolda kalıyor") + _am_yeri(v, ad))


def _biter(x: float | None, carpan: bool = False) -> str:
    """Başabaşın okunuşu: kazanç zaten yoksa ya da hiç bitmiyorsa sayı yerine söz."""
    if x is None or x <= (1 if carpan else 0):
        return "kazanç kalmadığından sınır yok"
    return f"× {s(x, 2)}" if carpan else yd(x) if x <= 1 else "hepsi ödense de kazanç bitmez"


def _carpan(c: str) -> str:
    x = float(c)
    return s(x, 0 if x == int(x) else 2 if round(x * 10) != x * 10 else 1)


def hacim(v: Veri) -> None:
    bolum("HACİM")
    h = v.k["duyarlilik"]["hacim"]
    kat, tesisli = list(h), [ad for ad in kosucu.HACIM_KOLLARI if len(KOLLAR[ad].tesis) > 1]
    yaz("adet, hacim ve ağırlık katlanır, koli ve palet yeniden sayılır; yol 0, yılda milyon TL, yalnız hızlı atama. Tesisin sabit gideri ve kapasitesi değişmez. Satış etkisi yalnız bugünkü hacimde bilinir, burada yoktur")
    tablo(["ağ", *(f"{c} kat" for c in kat), *(f"{c} katta tabana göre" for c in kat), *(f"{c} katta kapasiteyi aşan hafta" for c in kat)],
          [[ad_(ad), *(m2(h[c][ad]["yillik_tl"]) for c in kat), *("" if ad in ("A0", "A2") else im2(_hacim_farki(h, c, ad)) for c in kat), *("" if ad in ("A0", "A2") else s(h[c][ad]["kapasite_ihlali_hafta"]) for c in kat)]
           for ad in kosucu.HACIM_KOLLARI])
    yaz("taban aynı kurallı tek depodur: yüke göre ağlarda A2, bugünkü kurallı ağlarda A0")
    f = [h[c]["A2"]["yillik_tl"] - h[c]["A0"]["yillik_tl"] for c in kat]
    yaz("yüke göre kuralın A0'a göre farkı: " + ", ".join(f"{c} katta {im(x)} ({iyd(x / h[c]['A0']['yillik_tl'])})" for c, x in zip(kat, f)) + f" milyon TL {KOSUL}")
    for kural, soz, taban, ek in (("yuk", "yüke göre kuralla, ", "A2", "den"), ("lumoda", "", "A0", "dan")):
        for ad in (x for x in tesisli if KOLLAR[x].kural == kural):
            f = {c: _hacim_farki(h, c, ad) for c in kat}
            esit = [c for c in kat if abs(f[c]) < sb.BERABERE_PAY * h[c][taban]["yillik_tl"]]
            ucuz, x = next((c for c in kat if f[c] < 0 and c not in esit), None), list(f.values())
            yon = ", hacimle azalıyor" if all(a > b for a, b in zip(x, x[1:])) else ", hacimle artıyor" if all(a < b for a, b in zip(x, x[1:])) else ""
            yaz(f"{soz}{ad_(ad)}: {taban}'{'ye' if taban == 'A2' else 'a'} göre fark " + ", ".join(f"{c} katta {im(z)}" for c, z in f.items()) + f" milyon TL{yon}. "
                + (f"{taban}'{ek} açık farkla ilk ucuz olduğu hacim {ucuz} kat" if ucuz else f"Ölçülen hiçbir hacimde {taban}'{ek} açık farkla ucuz değil")
                + (f"; ilk berabere sayıldığı hacim {esit[0]} kat ({im(f[esit[0]])} milyon TL, {taban} maliyetinin %{s(100 * sb.BERABERE_PAY)}'sinden az), o hacimde kapasite " + (f"{s(h[esit[0]][ad]['hafta'])} haftanın {s(n)} tanesinde aşılıyor" if (n := h[esit[0]][ad]["kapasite_ihlali_hafta"]) else "hiçbir haftada aşılmıyor") if esit else ""))


def _hacim_farki(h: Mapping, c: str, ad: str) -> float:
    return h[c][ad]["yillik_tl"] - h[c]["A0" if KOLLAR[ad].kural == "lumoda" else "A2"]["yillik_tl"]


def kamyon(v: Veri) -> None:
    bolum("KISILAMAYAN KAMYON")
    p, a = v.k["parsiyel"], v.k["ayrinti"]["kamyon"]
    once, sonra, x = p["kamyon_once_tl"], p["kamyon_sonra_tl"], p["bosalan"]
    yaz(f"A2'de kendi kamyonlarının gideri yılda {m(once)} milyon TL'den {m(sonra)} milyon TL'ye iniyor: {m(once - sonra)} milyon TL boşalıyor. Haftada {s(x['sefer_hafta'], 1)} sefer ve {s(x['arac_gun_hafta'], 1)} araç günü azalıyor "
        f"(azalan seferlerin {s(x['kiralik_sefer_hafta'], 1)} kadarı kiralıktı: kiralık sefer bırakılınca gideri kalmaz, kısılması güç olabilecek kısım kalanıdır); aynı gün yolda en çok araç {s(a['A0']['en_cok'])} yerine {s(a['A2']['en_cok'])} (sefer ve araç sayıları yol 0'dan)")
    b = p["basabas"]
    yaz(f"birinci tanım, BOŞALAN giderin payı: boşalan {m(once - sonra)} milyon TL'nin bir kısmı kısılamayıp ödenmeye devam ederse kazancın bittiği pay: {_biter(b['bosalan_pay'])} {KOSUL}; {_gecikince(v, 'bosalan_pay')}")
    yaz(f"ikinci tanım, BUGÜNKÜ kamyon giderinin payı: bugünkü {m(once)} milyon TL'nin bir kısmı, kamyonlar çalışsa da yatsa da ödenecek olsaydı kazancın bittiği pay (A2'nin kalan kamyon gideri, {m(sonra)} milyon TL, bu sabit payın içinde sayılır): {_biter(b['kamyon_pay'] if (b['bosalan_pay'] or 0) > 0 else None)} {KOSUL}; {_gecikince(v, 'kamyon_pay')}")
    d = v.h["manset"]["degismeyen"]
    if d["oynayan"]:
        yaz(f"yolu değişmeyen malın bedeli de biraz oynuyor: {s(d['teslimat'])} teslimatın {s(d['oynayan'])} tanesinde, toplam yılda {isaretli(-d['tl'] / 1e3, 1)} bin TL (yol 0, A2 eksi A0). Kendi araçları günün seferlerine sırayla verilir; "
            "öndeki sefer parsiyele geçince arkadakinin aracı kiralık yerine kendi aracımız olabiliyor")
    yaz("iki yüzde birbirinin yerine yazılmaz: biri azalan giderin, öteki bütün kamyon faturasının payıdır")


def en_cok_bedel(v: Veri) -> None:
    bolum("TESİSİN EN ÇOK BEDELİ")
    yaz("tesisin sabit gideri ile açılış payı birlikte yılda en çok ne kadar olsaydı ağın neti A2'ninkine inerdi; yılda milyon TL. Eksi: tesis bedava verilse de ağın neti A2'ninkinden yüksek. Taşıma, ana hat ve elden geçirme ölçüldüğü gibi kalır")
    satir, cumle = [], []
    for ad in TESISLI:
        z, f = v.ozet[ad][0], v.fark("net", ad, "A2")
        gider = z["yillik_sabit_tl"] + z["yillik_acilis_tl"]
        d = topla.dagilim({y: secim.tesis_en_cok(gider, x) for y, x in f["yollar"].items()})
        satir.append([ad_(ad), m2(gider), ust_(v, ad, im2(d["medyan"])), f"{im2(d['en_az'])} … {im2(d['en_cok'])}"])
        cumle.append(f"{ad_(ad)}: tesis bugün yılda {m(gider)} milyon TL; {_bedava(v, ad, gider, d)}")
    tablo(["ağ", "tesisin gideri", "başa baş gideri", "yollarda en düşük … en yüksek"], satir)
    for x in cumle:
        yaz(x)
    _bedava_fatura(v)
    alt("Satış kaç katı getirmeliydi")
    for ad in TESISLI:
        tl, d = v.fark("tl", ad, "A2")["medyan"], v.fark("kar", ad, "A2")
        kar = d["medyan"]
        if v.gun_kazanci(ad) < sb.GUN_ESIGI:
            yaz(f"{ad_(ad)}: {GUN_KURALI} gün kazandırmıyor, satıştan bekleyeceği bir şey yok")
        elif tl <= 0:
            yaz(f"{ad_(ad)}: satış sayılmadan da A2'den pahalı değil")
        elif karisik(d):
            yaz(f"{ad_(ad)}: maliyet farkını karşılamak için yılda {m(tl)} milyon TL brüt kâr gerek; ölçülen {satis_metni(v, ad)}. Yoldan yola işaret değişiyor: kaç katı gerektiği söylenemez")
        elif kar <= 0:
            yaz(f"{ad_(ad)}: ölçülen brüt kâr farkı artı değil; maliyet farkını karşılaması için yılda {m(tl)} milyon TL gerekirdi")
        else:
            yaz(f"{ad_(ad)}: maliyet farkını karşılamak için yılda {m(tl)} milyon TL brüt kâr gerek; ölçülen {satis_metni(v, ad)}. Medyanı gerekenin {yd(kar / tl)} kadarı: başa baş için satış etkisi ölçülenin {s(tl / kar, 1)} katı olmalıydı")


def _giderler(v: Veri, ad: str) -> dict[int, float]:
    return {y: z["yillik_sabit_tl"] + z["yillik_acilis_tl"] for y, z in v.ozet[ad].items()}


def _bedava_fatura(v: Veri) -> None:
    """Tesisin binası, işletmesi ve açılışı bedava olsaydı yalnız fatura: satış sayılmaz, berabere kuralı aynıdır."""
    alt("Tesis bedava olsa fatura (satış sayılmadan)")
    esik, d, h = sb.BERABERE_PAY * v.a2, {}, {}
    yaz(f"tesisin sabit gideri ile açılış payı sıfır sayılır; geriye son ayak, ana hat ve elden geçirme kalır. A2'ye göre, yılda milyon TL, artı pahalı. Fark {m(esik)} milyon TL'den (A2 maliyetinin %{s(100 * sb.BERABERE_PAY)}'si) azsa ya da yolların hepsinde aynı işaret değilse berabere")
    for ad in TESISLI:
        gider = _giderler(v, ad)
        d[ad] = topla.dagilim({y: x - gider[y] for y, x in v.fark("tl", ad, "A2")["yollar"].items()})
        esit, neden = secim.berabere([v.tl[ad][y] - gider[y] for y in v.yollar], [v.tl["A2"][y] for y in v.yollar], v.a2)
        h[ad] = f"BERABERE ({_neden(neden)})" if esit else "A2'den ucuz" if d[ad]["medyan"] < 0 else "A2'den pahalı"
    n = len(v.yollar)
    tablo(["ağ", "tesisin gideri", "bugün A2'ye göre", "bedava olsa A2'ye göre", "yollarda en düşük … en yüksek", f"A2'den yüksek olduğu yol ({s(n)} yoldan)", "hüküm"],
          [[ad_(ad), m2(statistics.median(_giderler(v, ad).values())), im2(v.fark("tl", ad, "A2")["medyan"]), im2(x["medyan"]), f"{im2(x['en_az'])} … {im2(x['en_cok'])}", s(x["arti"]), h[ad]] for ad, x in d.items()])
    inen, esit = [ad for ad, x in d.items() if x["arti"] < n], [ad for ad in d if "BERABERE" in h[ad]]
    say = lambda tur: sum(tur in x for x in h.values())  # noqa: E731
    yaz(f"ÖZET: tesisin sabit gideri ve açılışı bedava olsa "
        + (f"{s(len(inen))} ağın faturası en az bir yolda A2'ninkinden yüksek değil: {'; '.join(map(ad_, inen))}" if inen else f"da {s(len(d))} ağın hiçbirinin faturası, {s(n)} yolun hiçbirinde A2'ninkinin altına inmiyor")
        + f". Medyan fark {im2(min(x['medyan'] for x in d.values()))} … {im2(max(x['medyan'] for x in d.values()))} milyon TL. A2'den pahalı {s(say('pahalı'))} ağ"
        + (f", ucuz {s(say('ucuz'))} ağ" if say("ucuz") else "") + (f"; berabere, yani ayırt edilemeyen {s(len(esit))} ağ: {'; '.join(map(ad_, esit))}" if esit else "") + ". Satış burada sayılmadı, neti yukarıdaki tablodadır")


def _bedava(v: Veri, ad: str, gider: float, d: Mapping) -> str:
    """Tesisin sabit gideri ve açılışı sıfır olsaydı ağ ile A2: raporun berabere kuralıyla. `d`: `tesis_en_cok`'un yolları."""
    ust = ", satış etkisi üst sınırından sayılırken" if ust_sinir(v, ad) else ""
    yollarda = f"(yollarda {im(-d['en_cok'])} … {im(-d['en_az'])})"
    if max(abs(d["en_az"]), abs(d["en_cok"])) < 1:
        return "ikinci tesisten hiç mal geçmiyor; bedava olsa ağ A2'nin aynısı"
    esit, neden = secim.berabere([v.net[ad][y] - gider for y in v.yollar], [v.net["A2"][y] for y in v.yollar], v.a2)
    if esit:
        return f"bedava olsa{ust} neti A2 ile BERABERE: medyan {im(-d['medyan'])} milyon TL {yollarda}; {_neden(neden)}"
    if d["medyan"] < 0:
        return f"bedava olsa da{ust} A2'den {m(-d['medyan'])} milyon TL pahalı {yollarda}"
    return f"A2'yle başa baş gelmesi için yılda {ust_(v, ad, m(d['medyan']) + ' milyon TL')} olmalıydı"


def pazartesi(v: Veri) -> None:
    bolum("PAZARTESİ")
    z, izgara = v.k["pazartesi"], v.k["parametreler"]["PAZARTESI_IZGARA"]
    kal, man, esik = z["kal"], z["manset"], z["esik"]
    yaz("Rota Optimizasyonu dizisinin yöntemleriyle kontrol: bir kamyon birkaç şehre uğrayabilince de malı parsiyele vermek kazandırıyor mu? Yalnız pazartesiler, yalnız Gebze'den, satış yok")
    yaz(f"o dizinin birleştirme ve birleşik yöntemleri {s(esik)} km'nin içindeki malı hiç parsiyele vermiyordu. Burada iki yoldan verilir: mesafe sınırı indirilir ({', '.join(map(s, izgara))} km denendi, yöntemin kendi en ucuzu alındı) "
        "ya da K5'in bitmiş planında parsiyelden pahalı seferler bütünüyle parsiyele çevrilir (K5 + yüke göre). İkincisi birlikte kurulmuş en iyi plan değildir")
    alt("Kalibrasyon yılı, dönem toplamı")
    d = {ad: x["yollar"]["0"]["donem_tl"] for ad, x in kal.items()}
    n = kal[f"A0_{esik}"]["pazartesi"]
    yaz(f"{s(n)} pazartesinin toplamı, yıla çevrilmemiş, yol 0, milyon TL. Rota dizisinin yazdığı TL'lerle yalnız bu tablo karşılaştırılır: manşetinde 105 pazartesi vardı, burada {s(man['A0']['pazartesi'])}. Lumoda'ya göre farkların koşulu: {KOSUL}")
    satirlar = [("A0", esik), ("A2", esik), *((kol, km) for kol in ("K3", "K5", "K5_yuk") for km in sorted({esik, z["sinir"][kol]}, reverse=True))]
    tablo(["yöntem", "sınır km", "dönem toplamı", "Lumoda'ya göre", "Lumoda'ya göre %", "yüke göre tek şehre göre", "geç kamyon", "kamyonlu teslimat", "Rota tanımıyla geç"],
          [[_YONTEM[kol], "" if kol in ("A0", "A2") else s(km) + (" (seçilen)" if km == z["sinir"][kol] else ""), m2(x := d[f"{kol}_{km}"]), "" if kol == "A0" else im2(x - d[f"A0_{esik}"]), "" if kol == "A0" else iyd(x / d[f"A0_{esik}"] - 1),
            "" if kol == "A2" else im2(x - d[f"A2_{esik}"]), *(s(kal[f"{kol}_{km}"]["yollar"]["0"][a]) for a in ("gec", "kamyonlu_teslimat", "gec_rota"))] for kol, km in satirlar])
    tablo(["sınırın seçimi, km", *map(s, izgara)], [[_YONTEM[kol], *(m2(z["sinir_tl"][kol][str(km)]) for km in izgara)] for kol in ("K3", "K5", "K5_yuk")])
    eski, yeni, yuk = d[f"K5_{esik}"], d[f"K5_{z['sinir']['K5']}"], d[f"K5_yuk_{z['sinir']['K5_yuk']}"]
    ucuz = min(yeni, yuk)
    yaz(f"Rota dizisinin birleşik yöntemi (K5, {s(esik)} km) bu yıl {m(eski)} milyon TL. Aynı yönteme parsiyel seçeneği verilince {m(yeni)} (sınır {s(z['sinir']['K5'])} km) ve {m(yuk)} (yüke göre) milyon TL: "
        + (f"en iyisi {m(eski - ucuz)} milyon TL ({yd((eski - ucuz) / eski)}) daha ucuz {KOSUL}. Baştaki sorunun cevabı: " + ("bir kamyon birkaç şehre uğrarken de malı parsiyele verebilmek kazandırıyor" if eski - ucuz >= sb.BERABERE_PAY * eski else "fark berabere eşiğinin altında, kazandırıyor denemez") if ucuz < eski else "hiçbiri daha ucuz değil")
        + ". Tek yoldan (yol 0) ve sınırı aynı yılın pazartesilerinde seçilmiş ölçümdür")
    yaz(f"o dizinin cümlesi: \"{ROTA_CUMLESI}\". " + (f"Bu seçenek o dizide denenmemişti; bulunan fark %{s(100 * sb.BERABERE_PAY)}'den büyük, cümle bu ölçümle çelişiyor" if eski - ucuz >= sb.BERABERE_PAY * eski
                                                    else f"Bulunan fark %{s(100 * sb.BERABERE_PAY)}'den az, cümle bu ölçümle çelişmiyor"))
    k = kal[f"K5_{z['sinir']['K5']}"]["donemeyen"]
    if k["teslimat"]:
        yaz(f"K5, sınırın ötesinde tek araca sığmayan malı kamyona geri alamaz: {s(z['sinir']['K5'])} km'de {s(k['teslimat'])} teslimat ({s(k['palet'])} palet), {s(k['kamyon_ucuz'])} tanesi kamyonla ucuza giderdi; kaçan toplam {m(k['kacan_tl'])} milyon TL. Küçük sınırlar bu kadar pahalı görünür")
    alt("Manşet penceresi, yıllık")
    y = {ad: {int(p): q for p, q in x["yollar"].items()} for ad, x in man.items()}
    yaz(f"{s(man['A0']['pazartesi'])} pazartesi, sınırlar kalibrasyondan, {s(len(v.yollar))} yolun medyanı; yılda milyon TL. Geç sayıları dönemindir. Lumoda'ya göre farkların koşulu: {KOSUL}"
        + ("" if z["sinir"]["K5"] == esik else f". {s(esik)} km'lik K5 bu pencerede ölçülmedi"))
    def f(a, b):
        return topla.dagilim({p: y[a][p]["yillik_tl"] - y[b][p]["yillik_tl"] for p in y[a]})
    def med(ad, alan):
        return statistics.median(q[alan] for q in y[ad].values())
    tablo(["yöntem", "sınır km", "maliyet", "Lumoda'ya göre", "yüke göre tek şehre göre", "yollarda en düşük … en yüksek", "geç kamyon", "kamyonlu teslimat", "Rota tanımıyla geç"],
          [[_YONTEM[ad], "" if ad in ("A0", "A2") else s(man[ad]["sinir"]), m2(med(ad, "yillik_tl")), "" if ad == "A0" else im2(f(ad, "A0")["medyan"]),
            *(("", "") if ad == "A2" else (im2((g := f(ad, "A2"))["medyan"]), f"{im2(g['en_az'])} … {im2(g['en_cok'])}")), *(s(med(ad, a)) for a in ("gec", "kamyonlu_teslimat", "gec_rota"))] for ad in man])
    taban = med("A2", "yillik_tl")
    for ad in ("K3", "K5", "K5_yuk"):
        esit, neden = secim.berabere([y[ad][p]["yillik_tl"] for p in v.yollar], [y["A2"][p]["yillik_tl"] for p in v.yollar], taban)
        x = f(ad, "A2")["medyan"]
        yaz(f"{_YONTEM[ad]} ({s(man[ad]['sinir'])} km), her kamyon tek şehre giden yüke göre kurala (A2) göre: " + (f"BERABERE ({_neden(neden)})" if esit else f"{'ucuz' if x < 0 else 'pahalı'}, {im(x)} milyon TL ({iyd(x / taban)})")
            + f". Berabere kuralı burada A2'nin pazartesi maliyetinin %{s(100 * sb.BERABERE_PAY)}'si ve {s(len(v.yollar))} yolun işaretidir")
    a0, a2 = (kal[f"{ad}_{esik}"]["yollar"]["0"] for ad in ("A0", "A2"))
    yaz(f"iki geç sayısı ayrı şeyi söyler. Kalibrasyon yılında A0'da {s(a0['gec'])} geç kamyon vardı, A2'de {s(a2['gec'])}. Rota dizisinin tanımıyla aynı plan {s(a2['gec_rota'])} geç verir: parsiyele geçen her teslimat, saati bilinmediği için geç sayılır. "
        "O dizinin koşulu geç sayısını artırmamaktı; bu tanımla parsiyel seçeneği baştan kapanmıştı, pahalı bulunduğu için değil")


def sahne(v: Veri) -> None:
    bolum("SAHNE")
    x = hikaye.sahne(v.k["ayrinti"]["sehir"], v.h["manset"])
    yaz("kural, sonuçlara bakmadan yazıldı: seferlerinin yarısından çoğu A2'de kamyondan parsiyele geçen şehirlerden, yıllık kamyon bedeli onların medyanına en yakın olanı, eşitlikte alfabede önce gelen. Yol 0")
    if x is None:
        yaz("KURAL ŞEHİR VERMİYOR: hiçbir şehrin seferlerinin çoğu parsiyele geçmiyor. Kural gevşetilmedi")
        return
    yaz(f"aday {s(len(x['aday']))} şehir: {', '.join(x['aday'])}; yıllık kamyon bedellerinin medyanı {s(x['medyan_tl'] / 1e3)} bin TL")
    yaz(f"şehir: {x['sehir']}; {s(x['magaza'])} mağaza, Gebze'den {s(x['magaza_km'])} km yol, yılda {s(x['sefer'])} sefer, {s(x['yillik_palet'])} palet; seferlerin {yd(x['gecen_sefer_pay'])} kadarı A2'de parsiyele geçiyor")
    yaz(f"ortanca sefer ({x['tarih']}; seferler palete, sonra bedele göre dizilince ortadaki): {s(x['palet'])} palet, {x['arac_tipi']}, palet yerlerinin {yd(x['doluluk'])} kadarı dolu, {s(x['durak'])} mağaza, gidiş dönüş {s(x['km'])} km, "
        f"yola çıkıştan dönüşe {s(x['sure_dk'] / 60, 1)} saat{', kiralık araç' if x['kiralik'] else ''}")
    ucuz = "parsiyel" if x["parsiyel_tl"] < x["kamyon_tl"] else "kamyon"
    yaz(f"o seferin bedeli: kamyonla {s(x['kamyon_tl'])} TL (palet başına {s(x['kamyon_tl'] / x['palet'])}), aynı mal parsiyelle {s(x['parsiyel_tl'])} TL (palet başına {s(x['parsiyel_tl'] / x['palet'])}). Ucuz olan {ucuz}: arası {s(abs(x['kamyon_tl'] - x['parsiyel_tl']))} TL, "
        f"kamyon parsiyelin {s(x['kamyon_tl'] / x['parsiyel_tl'], 1)} katı")
    yaz(f"şehrin yıllık faturası: bugün (A0) {s(x['a0_tl'] / 1e3)} bin TL, yüke göre (A2) {s(x['a2_tl'] / 1e3)} bin TL, fark {iyd(x['a2_tl'] / x['a0_tl'] - 1)} {KOSUL}")
    yaz(f"ortanca sefer şehrin ortalama seferi değildir: şehrin kamyonları ortalama {yd(x['palet_doluluk'])} dolu (palet yeriyle), ortalama sefer {s(x['hep_kamyon_tl'] / x['sefer'])} TL. Tipik sefer diye okunmaz")
    k, sabit = x["a5_kalem"], v.ozet["A5_hiz"][0]
    tesis = liste(_TESIS_ADI[t] for t in x["tesis"])
    gun = f"günü değişmez ({_gunler(x['gun_a0'])})" if x["gun_a0"] == x["gun_a5"] else f"günü {_gunler(x['gun_a0'])} yerine {_gunler(x['gun_a5'])}"
    yaz(f"Ankara'da stoklu depo açılsa (A5, hızlı atama) şehrin malı {tesis} deposundan gider; {gun}. Yıllık faturası {s(x['a5_tl'] / 1e3)} bin TL: son ayak {s(k['son_ayak_tl'] / 1e3)}, ana hat payı {s(k['ana_hat_tl'] / 1e3)}, "
        f"elden geçirme {s(k['el_degistirme_tl'] / 1e3)} bin TL. A0'a göre {iyd(x['a5_tl'] / x['a0_tl'] - 1)}, A2'ye göre {iyd(x['a5_tl'] / x['a2_tl'] - 1)} {KOSUL}")
    yaz(f"bu faturada deponun kendisi yoktur: sabit gideri ve açılış payı yılda {m(sabit['yillik_sabit_tl'] + sabit['yillik_acilis_tl'])} milyon TL, bütün şehirlerin ortak gideridir")


def _gunler(x: Sequence[int]) -> str:
    return "–".join(map(s, x)) + " gün"


def demo_sonuclari(v: Veri) -> list[dict]:
    """Demonun sonuçları (`senaryolar.py` da bunu okur): yolların medyanı, farklar A0'a göre. `tam` değilse brüt kâr ve net yalnız
    yol 0'dandır, hüküm "yok"tur. `sayim`: mağaza sayısı; Gebze'den kamyonla, parsiyelle; ikinci tesisten kamyonla, parsiyelle; malı olmayan.
    `asim`: ikinci tesisin kapasitesini aştığı hafta sayısı (yol 0), tesis yoksa boş; `hafta`: pencerenin haftası."""
    sonuc = []
    for x in v.k["demo"]:
        ad, dagitim = x["kol"], ""
        for t, p in zip(x["magaza"]["tesis_id"], x["magaza"]["parsiyel"], strict=True):
            c = "-" if p is None else "p" if p else "k"
            dagitim += c if t == "GEBZE" else c.upper()
        tesis = [z for z in v.k["kollar"][ad]["maliyet"]["tesis"] if z["tesis_id"] != "GEBZE"]
        sonuc.append({"kol": ad, "ag": x["ag"], "kural": x["kural"], "atama": x["atama"], "maliyet": v.maliyet(ad), "maliyet_farki": v.fark("tl", ad, "A0")["medyan"],
                      "gun": x["ort_gun"], "kar": v.fark("kar", ad, "A0")["medyan"], "net": v.fark("net", ad, "A0")["medyan"], "hukum": None if ad == "A0" else v.hukum(ad, "A0")[0],
                      "net_a2": v.fark("net", ad, "A2")["medyan"], "hukum_a2": None if ad == "A2" else v.hukum(ad, "A2")[0],
                      "tam": v.tam(ad), "ust_sinir": ust_sinir(v, ad), "dagitim": dagitim, "sayim": [dagitim.count(c) for c in "kpKP-"],
                      "asim": sum(z["kapasite_ihlali_hafta"] for z in tesis) if tesis else None, "hafta": v.gun // 7})
    return sonuc


def tek_yol_sapmasi(v: Veri) -> tuple[float, float] | None:
    """Demonun bütün yollarda koşan, günü bugünkünden farklı ağlarında tek yolun brüt kâr farkının standart sapması: en az, en çok."""
    x = [_sapma(v, y["kol"]) for y in v.k["demo"] if v.tam(y["kol"]) and not v.ayni_gun(y["kol"])]
    return (min(x), max(x)) if x else None


def demo(v: Veri) -> None:
    bolum("DEMO")
    yaz(f"sitedeki demonun sonuçları. Yılda milyon TL, {s(len(v.yollar))} yolun medyanı, artı pahalı (brüt kârda artı kazanç); gün, bütün malın hedef gününün adetle ortalaması. A0'a göre farkların koşulu: {KOSUL}")
    if sapma := tek_yol_sapmasi(v):
        yaz(f"satışı bütün yollarda koşan ağlarda tek yolun standart sapması {s(sapma[0] / 1e6, 1)} ile {s(sapma[1] / 1e6, 1)} milyon TL arasında; satışı yalnız yol 0'da koşanın hükmü yoktur. Brüt kâr farkının yollardaki aralığı ve işaret sayıları SATIŞ'tadır. \"En çok\" demo kartının sözüdür, öteki bölümlerin \"üst sınır\"ıdır")
    yaz(f"bugünkü kural: tesisten {s(ls.PARSIYEL_ESIK_KM)} km'ye kadar kendi kamyonuyla. Teslimatlarının yarıdan çoğu parsiyelle giden mağaza parsiyel, öteki kamyon sayılır")
    yaz(f"kapasite: {s(v.gun // 7)} haftanın kaçında ikinci tesisin haftalık paleti aşılıyor (yol 0); aşan ağ elenmedi, aşan malın ek gideri sayılmadı")
    satir = []
    for x in demo_sonuclari(v):
        def mtl(ad, x=x):
            return isaretli(x[ad] / 1e6, 1)
        ag = {"Gebze": "yalnız Gebze", "Ankara aktarma": f"Ankara aktarma ({VARSAYIM})", "İzmir": "İzmir aktarma", "Adana": "Adana depo"}.get(x["ag"], x["ag"])
        satir.append([ag, {"yuk": "yüke göre", "lumoda": "bugünkü"}[x["kural"]], {None: "—", HIZ: "en hızlı", MALIYET: "en ucuz"}[x["atama"]], s(x["maliyet"] / 1e6, 1), mtl("maliyet_farki"),
                      s(x["gun"], 2), ("en çok " if x["ust_sinir"] else "") + mtl("kar"), mtl("net"), x["hukum"] or "—", mtl("net_a2"), x["hukum_a2"] or "—", "hepsi" if x["tam"] else "yalnız yol 0", *map(s, x["sayim"]), s(x["asim"])])
    tablo(["ağ", "kural", "mağazalar", "maliyet", "maliyet, A0'a göre", "ortalama gün", "brüt kâr, A0'a göre", "net, A0'a göre", "hüküm", "net, A2'ye göre", "hüküm (A2)", "satış yolu",
           "Gebze kamyon", "Gebze parsiyel", "ikinci tesis kamyon", "ikinci tesis parsiyel", "malı yok", "kapasiteyi aşan hafta"], satir)


def _cizgi_siniri(v: Veri) -> str:
    t, d, e = gun_cizgisi.tesisler(v.cizgi()), _cizgi_durumlari(v), ls.TRANSIT_ESIKLERI_KM[0]
    a, i = t["ANKARA"], t["IZMIR"]
    ga, gi = (2 if x["gun"] == 1 else 1 for x in (a, i))
    return (f"teslim günü veri setinin basamaklı kuralından gelir, çizgi kuş uçuşu {s(e)} km'dir. Ankara tesisi {s(a['hava_km'])} km ile {s(a['gun'])} gün, İzmir tesisi {s(i['hava_km'])} km ile {s(i['gun'])} gün sayılır. "
            f"Ankara {s(ga)} gün sayılsa aktarmasının günü kısalttığı mağaza {s(d['A4_hiz', a['gun'], 'yeniden']['erken'])} yerine {s(d['A4_hiz', ga, 'yeniden']['erken'])}, "
            f"İzmir {s(gi)} gün sayılsa {s(d['A3_hiz', i['gun'], 'yeniden']['erken'])} yerine {s(d['A3_hiz', gi, 'yeniden']['erken'])} olurdu. Öyle bir durumda satışları ölçülmedi, net hükümleri yoktur"
            + ("; depolarda Gebze–tesis günü hesaba girmediği için bu değişiklik onları etkilemez" if _depolar_ayni(v, d) else ""))


def sinirlar(v: Veri) -> None:
    bolum("SINIRLAR")
    ek = () if v.am is None else ("aynı mal ölçümü manşetten sonra eklendi. Hızlı aktarmayı olduğundan kötü gösterebilir; depolarda ve gecikmenin zararında sapmasının yönü bilinmez. Tek başına hüküm taşımaz, \"hızlı teslim kârı düşürür\" diye okunmaz",
                                       f"{_olcum_adi(v, 'kal')} okuması kalibrasyon yılıdır ve taşıma maliyeti manşetinkidir; satış etkisi o yıl henüz birikmemiş olabilir, hızın getirisi de gecikmenin zararı da az görünebilir; depolarda tek havuz sayılan stok ters yöne iter")
    for x in (*ek, "asıl bulgu sentetik tarifeye dayanır: kamyon ve parsiyel fiyatları veri setinin varsayımıdır. Yazı oranı değil yöntemi önerir: kendi palet başına kamyon bedelinizi şehir şehir çıkarın, tarifenizle karşılaştırın",
              "parsiyelin saati, hasarı, kaybı ve teslim penceresi veride yok; kazanç bunları içermez",
              _cizgi_siniri(v),
              "yolda kalan kendi kamyonunun gecikmesi satışa taşınmaz, yalnız sayılır",
              "satış etkisi Lumoda'nın dağıtım kuralıyla ölçülür (haftada bir, dört haftalık hedefle). Daha az stokla çalışan bir zincirde bir gün daha değerli olabilir; ölçülmedi",
              "bölge deposunun stoğu Gebze'ninkiyle tek havuz sayıldı; ikiye bölünen stoğun güvenlik payı ve yoldaki stok paraya çevrilmedi. Depoların satış etkisi bu yüzden üst sınırdır",
              "depolar malı iki kez elden geçirir, Gebze'nin azalan işi düşülmedi; bu da depoların aleyhinedir ve ayrıca ölçülmedi. Azalan iş depodaki elden geçirme kadar sayılsa bile fark en çok o kadar küçülürdü: yılda "
              + ", ".join(f"{ad_(ad)} {m2(v.medyan(ad, 'yillik_el_degistirme_tl'))}" for ad in TESISLI if depolu(ad)) + " milyon TL",
              "teslim günü değişen mağazadan depoya dönen malın günü de değişir (motorun kuralı)",
              "habersiz gecikme koşusu mağazayı ya hep geciktirir ya hiç; tesisli ağların parsiyeli için ayrıca koşulmadı",
              "tesis baştan beri açıkmış gibi ölçülür; açılış yılının geçiş sancısı yalnız açılış bedeliyle temsil edilir",
              "her kamyon tek şehre giderken: birleştirme tesislerden denenmedi, yalnız Gebze'nin pazartesilerinde denendi",
              "tesisin yeri aranmadı, veri üç aday sunar; Gebze'yi taşımak ya da kapatmak, online siparişi bölgeden göndermek ve sevkiyat günlerini değiştirmek ölçülmedi",
              "hacim yalnız hızlı atamayla ve dört hacimde ölçüldü, satış sayılmadan. Ucuz atamalı ağ A2'ye daha yakınsa daha küçük bir hacimde başa baş gelebilir; \"hiçbir tesis\" denemez",
              "kapasitesini aşan ağ elenmedi, aşımın bedeli sayılmadı",
              "tek mağazanın brüt kâr farkı yazılmaz: tek yolda ölçüldü, gürültüsü farkın kendisinden büyük olabilir"):
        yaz(f"- {x}")


# ---------------------------------------------------------------------------
# Korunum
# ---------------------------------------------------------------------------


def _yakin(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def _ayni(a, b) -> bool:
    """Saklanan ile yeniden hesaplanan; sayılar kayan nokta payıyla."""
    if isinstance(a, Mapping):
        return isinstance(b, Mapping) and {str(k) for k in a} == {str(k) for k in b} and all(_ayni(x, {str(k): y for k, y in b.items()}[str(k)]) for k, x in a.items())
    if isinstance(a, (list, tuple)):
        return isinstance(b, (list, tuple)) and len(a) == len(b) and all(map(_ayni, a, b))
    if isinstance(a, bool) or a is None or isinstance(a, str):
        return a == b
    return b is not None and _yakin(a, b)


def denetimler(v: Veri) -> list[tuple[str, Callable[[], bool]]]:
    k, o, a, kal = v.k, v.ozet, v.k["ayrinti"], v.k["kalibrasyon"]
    yil, kollar, demo = yil_carpani(v), k["kollar"], {x["kol"]: x for x in k["demo"]}
    tesis = {ad: x["maliyet"]["tesis"] for ad, x in kollar.items()}

    def topla_(satirlar, alan):
        return sum(x[alan] for x in satirlar)
    a0, a2 = o["A0"][0], o["A2"][0]
    yeni, donen = a["yeni_parsiyel"]["yeni"], a["yeni_parsiyel"]["donen"]
    malli = topla_(tesis["A0"], "magaza")
    depo = v.h["manset"]["ankara_depo"].values()

    return [
        ("A0'ın yol 0'daki kamyon ve parsiyel gideri yayımlanan kaydınkidir",
         lambda: k["capa"] is not None and all(_yakin(k["capa"]["yayimlanan"][ad], a0[f"donem_{ad}_tl"]) for ad in ("kamyon", "parsiyel"))),
        ("beş kalem toplamı verir, kamyon ile parsiyel son ayağı; her kolda, her yolda",
         lambda: all(_yakin(sum(z[x] for x in KALEMLER), z["yillik_tl"]) and _yakin((z["donem_kamyon_tl"] + z["donem_parsiyel_tl"]) * yil, z["yillik_son_ayak_tl"]) for y in o.values() for z in y.values())),
        ("her kol aynı teslimatı, adedi ve paleti taşır",
         lambda: all(topla_(t, x) == topla_(tesis["A0"], x) for t in tesis.values() for x in ("teslimat", "adet", "palet")) and all(z["teslimat"] == a0["teslimat"] for y in o.values() for z in y.values())),
        ("tesislerin yıllık bedeli ağın toplamıdır; haftalar ve yıllar dönemi verir",
         lambda: all(_yakin(topla_(t, "yillik_tl"), o[ad][0]["yillik_tl"]) for ad, t in tesis.items())
         and all(_yakin(sum(x["maliyet"]["haftalik"][f"{ad}_tl"]), o[kol][0][f"donem_{ad}_tl"]) for kol, x in kollar.items() for ad in ("son_ayak", "ana_hat", "el_degistirme"))
         and all(_yakin(statistics.mean(x[str(y)] for x in kollar[ad]["maliyet"]["yillar"]), z["yillik_tl"]) for ad in o for y, z in o[ad].items())),
        ("malı olan her mağaza bir şehirde, bir mesafe diliminde ve bir taşıma yolunda sayılır; parsiyelde kaybolan mağaza yok",
         lambda: topla_(a["sehir"], "magaza") == topla_(a["dilim"], "magaza") == malli and all(topla_(t, "magaza") == malli for t in tesis.values())
         and all(sum(p is not None for p in x["magaza"]["parsiyel"]) == malli for x in demo.values())),
        ("şehirler A0'ın ve A2'nin son ayağını verir; A0'dan A2'ye fark, yolu değişen mal ile yolu değişmeyenin bedelindeki oynamadır",
         lambda: all(_yakin(topla_(a["sehir"], f"{ad.lower()}_tl"), o[ad][0]["yillik_son_ayak_tl"]) for ad in ("A0", "A2"))
         and _yakin(sum(x["a0_tl"] - x["a2_tl"] for x in (yeni, donen)) + v.h["manset"]["degismeyen"]["tl"], a0["yillik_tl"] - a2["yillik_tl"])),
        ("Ankara deposu açıkken şehirlerin payı A5'in son ayağı, ana hattı ve elden geçirmesidir; yeni geçen teslimatlar iki sayımda aynıdır",
         lambda: all(_yakin(topla_(depo, f"{ad}_tl"), o["A5_hiz"][0][f"yillik_{ad}_tl"]) for ad in ("son_ayak", "ana_hat", "el_degistirme"))
         and sum(v.h["manset"]["yeni_teslimat"].values()) == a2["gec_rota"] - a2["gec"] and _yakin(yeni["teslimat"], (a2["gec_rota"] - a2["gec"]) * yil)),
        ("zayıf tabanda şehirlerin payı, Gebze'de kalanlar ve tesisin gideri ağın A0'a göre farkını verir, her yolda; mağaza tablolarının son ayağı ve paleti ölçümünkidir",
         lambda: all(_sehir_tutar(v, ad, y) for ad in ZAYIF for y in v.yollar)),
        ("ikinci tesise bağlı mağaza sayısı tesisin ölçülen mağazalarıdır; tesisin gideri çıkınca geriye son ayak, ana hat ve elden geçirme kalır",
         lambda: all(len(_bagli(v, ad)[0]) == topla_([x for x in tesis[ad] if x["tesis_id"] != "GEBZE"], "magaza") and _bagli(v, ad)[2] == malli for ad in (*TESISLI, *ZAYIF))
         and all(_yakin(z["yillik_tl"] - _giderler(v, ad)[y], sum(z[x] for x in list(KALEMLER)[:3])) for ad in TESISLI for y, z in o[ad].items())),
        ("gün çizgisi hesabı, veri setinin günleriyle, koşunun bağlamasını, günlerini ve kazanılan gününü verir; depoların günü Gebze–tesis gününe bakmaz",
         lambda: all(_cizgi_tutar(v, ad) for ad in TESISLI) and _depolar_ayni(v, _cizgi_durumlari(v))),
        ("A1 ile A2'nin günleri A0'ınkidir, satışları aynı koşudur", lambda: v.ayni_gun("A1") and v.ayni_gun("A2") and not any(v.kar["A2"].values())),
        ("sınır, manşet ağ ve pazartesi sınırları kalibrasyondan kuralla yeniden bulunur",
         lambda: v.secilen["sinir"] == secim.sinir_sec({int(km): tl for km, tl in kal["sinir_tl"].items()}) and v.ag == secim.ag_sec({ad: x["net"] for ad, x in kal["adaylar"].items()})
         and all(k["pazartesi"]["sinir"][kol] == secim.pazartesi_siniri({int(km): tl for km, tl in t.items()}) for kol, t in k["pazartesi"]["sinir_tl"].items())),
        ("farklar ve hükümler ölçümlerden yeniden çıkar", lambda: _karsilastirma_tutar(v, k["karsilastirma"])),
        ("manşet satış koşularının kalibrasyon yılı, yol 0'da, kalibrasyonun kendi koşusunun brüt kâr farkını verir",
         lambda: all(_yakin(_kal_kar(v, ad)[0], x["brut_kar_farki"]) for ad, x in kal["adaylar"].items())),
        ("bir günün fiyatı ve getirisi saklananlarla aynıdır", lambda: all(_gun_tutar(v, ad) for ad in TESISLI) and all(_ayni(k["gun_degeri"][ad]["brut_kar_farki"], topla.dagilim(v.kar[ad])) for ad in ("bir_gun", "uc_gun"))),
        ("parsiyelin kazancı A0 ile A2'nin farkıdır; başabaşlar kazancı sıfırlar", lambda: _parsiyel_tutar(v)),
        ("A0 ile A1'in planı tarifeye bakmaz: × c tarifede gider, kamyonu + c × parsiyelidir", lambda: all(
            _yakin(x[ad]["yillik_tl"], (o[ad][0]["donem_kamyon_tl"] + float(c) * o[ad][0]["donem_parsiyel_tl"]) * yil) for c, x in k["duyarlilik"]["tarife"].items() for ad in ("A0", "A1"))),
        *(_am_denetimleri(v) if v.am is not None else []),
    ]


def _karsilastirma_tutar(v: Veri, saklanan: Mapping) -> bool:
    for ad, x in saklanan.items():
        b = x["karsi"]
        if not all(_ayni(x[f"{t}_farki"], v.fark(tur, ad, b)) for t, tur in (("maliyet", "tl"), ("brut_kar", "kar"), ("net", "net"))):
            return False
        if x["berabere"] is not {"yok": None, "berabere": True}.get(v.hukum(ad, b)[0], False):
            return False
    return True


def _am_denetimleri(v: Veri) -> list[tuple[str, Callable[[], bool]]]:
    am, sat, kayit, yol = v.am, v.am["satis"], v.am["kayit"], [str(y) for y in v.yollar]
    buyuk = {y: sat["A0"]["toplam"]["brut_kar"][y] for y in yol}

    def yakin(a: float, b: float, y: str) -> bool:
        """Farklar, çıkarıldıkları toplamın kayan nokta payıyla."""
        return abs(a - b) <= 1e-9 * buyuk[y]

    def kar(ad: str, g: str, y: str) -> float:
        return sat[ad][g]["brut_kar_farki"]["yollar"][y]

    def yillari(ad: str) -> bool:
        return all(yakin(d["yollar"][y] + z["yollar"][y], t["yollar"][y], y) for d, z, t in zip(*(sat[ad][g]["yil_brut_kar_farki"] for g in ("devamli", "sezonluk", "toplam")), strict=True) for y in yol)
    return [
        ("aynı mal: pencere, yıllar ve yollar manşetinkidir; A0 kendi siparişleriyle yol 0'da motorun aynısını verdi; motorun koşuları her yolda saklanan satış kaydıyla karşılaştırıldı",
         lambda: am["kosu_anahtari"] == v.k["anahtar"] and am["kapsam"]["maliyet"] == "manset" and list(am["kapsam"]["pencere"]) == [v.k["pencere"]["bas"], v.k["pencere"]["bit"]]
         and [list(x) for x in am["kapsam"]["yillar"]] == [list(x) for x in v.k["pencere"]["yillar"]] and tuple(am["kapsam"]["yollar"]) == v.yollar
         and all(set(x["toplam"]["brut_kar_farki"]["yollar"]) == set(yol) for x in sat.values())
         and am["denetim"]["kendi_siparisiyle_ayni"] == [0] and set(am["denetim"]["satis_kaydiyla_ayni"]) == {f"{ad}_y{y}" for ad in ("A0", "bir_gun_motor") for y in yol}),
        ("aynı mal: her kayıt istenen yolun ve günlerin kaydıdır; A0'ın sipariş listesi her yolda başkadır; kayıtlar manşet penceresinde saklanan sonucu verir",
         lambda: kayit["kimlik"] and kayit["siparis_sayisi"] == len(yol) and kayit["siparis_tutar"] and all(_yakin(t, sat[ad][g]["brut_kar"][str(y)]) for ad, x in kayit["kar"].items() for g, z in x["pencere"].items() for y, t in z.items())
         and all(_yakin(t, sat[ad][g]["yillik"][str(y)][alan]) for olcu, alan in (("adet", "adet"), ("kayip", "kayip_adet")) for ad, x in kayit[olcu].items() for g, z in x["pencere"].items() for y, t in z.items())),
        ("aynı mal: motorun kuralıyla koşan A0 ile bütün mağazalara 1 gün, SATIŞ'taki brüt kârı verir, yol yol; 2023'te de",
         lambda: all(_yakin(sat[a]["toplam"]["brut_kar"][y], v.k["satis"][b]["brut_kar"][y]) and _yakin(kayit["kar"][a]["kal"]["toplam"][int(y)], v.h["kal_brut_kar"][v.k["satis"][b]["kimlik"]][y])
                     for a, b in (("A0", "A0"), ("bir_gun_motor", "bir_gun")) for y in yol)
         and all(yakin(kar("bir_gun_motor", "toplam", y), v.kar["bir_gun"][int(y)], y) for y in yol)),
        ("aynı mal: devamlı ile sezonluk toplamı verir, yollarda ve yıllarda; devamlı option'lar devamlıyı verir",
         lambda: all(_yakin(x["devamli"]["brut_kar"][y] + x["sezonluk"]["brut_kar"][y], x["toplam"]["brut_kar"][y]) for x in sat.values() for y in yol)
         and all(yakin(kar(ad, "devamli", y) + kar(ad, "sezonluk", y), kar(ad, "toplam", y), y) for ad in sat for y in yol) and all(map(yillari, sat))
         and all(yakin(sum(sum(x[y]) for x in o.values()) * yil_carpani(v), kar(ad, "devamli", y), y) for ad, o in am["devamli_option_farki"].items() for y in yol)),
        ("aynı mal: maliyet farkları manşetinkidir; net farklar ve hükümler yeniden çıkar", lambda: _karsilastirma_tutar(v.olcum["ayni"], am["karsilastirma"])),
        ("bugünkü kuralla kurulan ağlar: günleri aynı olan ağların satışı üç ölçümde de aynıdır; net, maliyet farkı eksi brüt kâr farkıdır; yalnız yol 0'da koşanın hükmü yoktur",
         lambda: all(_zayif_tutar(v, ad) for ad in ZAYIF)),
    ]


def _zayif_tutar(v: Veri, ad: str) -> bool:
    kimlik, olcum = v.satis[ad]["kimlik"], {o: z for o, z in v.olcum.items() if o != "ayni" or v.satis[ad]["kimlik"] in v.kosulan}
    esler = [x for x in v.am["satis"] if x in v.satis and v.satis[x]["kimlik"] == kimlik] or [x for x in TESISLI if v.satis[x]["kimlik"] == kimlik]
    return (bool(esler) or not v.tam(ad)) and all(z.kar[ad] == z.kar[x] for x in esler for z in olcum.values() if v.tam(ad)) and all(
        abs(z.net[ad][y] - z.net["A2"][y] - (v.tl[ad][y] - v.tl["A2"][y]) + z.kar[ad][y] - z.kar["A2"][y]) <= 1e-9 * v.satis["A0"]["brut_kar"][y] for z in olcum.values() for y in z.kar[ad]
    ) and all((z.hukum(ad, "A2")[0] == "yok") != v.tam(ad) for z in olcum.values())


def _sehir_tutar(v: Veri, ad: str, yol: int) -> bool:
    (x, kalan), z, a = _sehirler(v, ad, yol), v.ozet[ad][yol], v.ozet["A0"][yol]
    ikinci = [t for t in v.k["kollar"][ad]["maliyet"]["tesis"] if t["tesis_id"] != "GEBZE"]
    return (abs(x.fark.sum() + kalan + _giderler(v, ad)[yol] - (z["yillik_tl"] - a["yillik_tl"])) <= 1e-9 * a["yillik_tl"] and x.palet.sum() == sum(t["palet"] for t in ikinci)
            and all(_yakin(v.magaza(b, yol).son_ayak_tl.sum() * yil_carpani(v), v.ozet[b][yol]["yillik_son_ayak_tl"]) for b in ("A0", ad)))


def _gun_tutar(v: Veri, ad: str) -> bool:
    f, x = _gun_fiyati(v, ad)[0], v.k["karsilastirma"][ad]
    return _ayni(x["gun_fiyati"], f) and _yakin(x["kazanilan_gun"], v.gun_kazanci(ad))


def _parsiyel_tutar(v: Veri) -> bool:
    p = v.k["parsiyel"]
    kazanc = topla.dagilim({y: z["yillik_tl"] - v.ozet["A2"][y]["yillik_tl"] for y, z in v.ozet["A0"].items()})
    kalan, basabas = gecikince(v, v.kar["geciken"])
    return (_ayni(p["gecikince_basabas"], basabas) and _ayni(p["kazanc"], kazanc) and _ayni(p["gecikince_kazanc"], kalan) and _yakin(p["yeni_parsiyel_tl"], v.k["ayrinti"]["yeni_parsiyel"]["yeni"]["a2_tl"])
            and _sifirlar(p, p["basabas"], kazanc["medyan"]) and _sifirlar(p, p["gecikince_basabas"], kalan["medyan"]))


def _sifirlar(p: Mapping, b: Mapping, kazanc: float) -> bool:
    """Başabaşlar yerine konunca kazanç biter: pahalanan mal, ödenmeye devam eden boşalan gider, hep ödenen kamyon gideri."""
    yeni, once, sonra = p["yeni_parsiyel_tl"], p["kamyon_once_tl"], p["kamyon_sonra_tl"]
    kalan = [(b["tarife_carpani"], lambda x: kazanc - (x - 1) * yeni), (b["bosalan_pay"], lambda x: kazanc - x * (once - sonra)), (b["kamyon_pay"], lambda x: kazanc + sonra - x * once)]
    return all(x is None or abs(f(x)) <= 1e-9 * max(once, yeni) for x, f in kalan)


def korunum(v: Veri) -> None:
    bolum("KORUNUM")
    sonuc = [(ad, f()) for ad, f in denetimler(v)]
    if bozuk := [ad for ad, tamam in sonuc if not tamam]:
        raise AssertionError("korunum bozuldu:\n  " + "\n  ".join(bozuk))
    for ad, _ in sonuc:
        yaz(f"tuttu: {ad}")


BOLUMLER = (kesif, lumoda, varsayimlar, kalibrasyon, ana_tablo, satis, ayni_mal, net, bir_gun, yollar, yillar, haftalar, zayif_taban, coklu, geriye, gec_kalma, tarife, hacim, kamyon, en_cok_bedel, pazartesi, sahne,
            demo, sinirlar, korunum)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rapor.py", description=__doc__.split("\n")[0])
    p.add_argument("--kosu", type=Path, default=KOSU, help="kosu.json; hikaye.json onun yanından okunur")
    a = p.parse_args(argv)
    tampon = io.StringIO()
    try:
        with contextlib.redirect_stdout(tampon):
            v = oku(a.kosu)
            for x in BOLUMLER:
                x(v)
    except AssertionError as e:
        print(e, file=sys.stderr)
        return 1
    except (Eksik, KeyError, TypeError, ValueError, IndexError, AttributeError) as e:
        print(f"Eksik: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    sys.stdout.write(tampon.getvalue().lstrip("\n"))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())

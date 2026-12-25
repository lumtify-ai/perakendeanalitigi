"""İade Kolileme dizisinin (5 yazı) yayımlanacak BÜTÜN sayıları buradan basılır.

    cd vakalar/iade-kolileme
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m iade_opt.kosucu kalibre manset yerlesim olc
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt

Yazıya yeni bir sayı girmeden önce buraya eklenir; `sayi_denetimi.py` yazılardaki her sayıyı `cikti/rapor.txt`'te arar.
Girdi yalnız `cikti/kosu.json`'dur: bu dosya veriyi okumaz, kol koşmaz. Dosya yoksa, başka kodla ya da veriyle
yazılmışsa ya da korunum düşerse stdout'a tek satır gitmez, mesaj stderr'e, çıkış 1.

Tanımlar:
- **Toplam saat** = ayıklama ve koliye koyma + koli kapama + yürüyüş + masada ayırma + rafta arama. Son ikisi adet başına
  **ek** süre varsayımıdır; ek süre alan kolun kazancı süresi yazılmadan yazılmaz.
- **İki taban**: her kazanç İ0'a (Lumoda) ve İ1'e (arabası olan Lumoda) göre, yan yana. Eksi, kazançtır.
- **Oynanabilir pay**: toplamın ayıklama ve koliye koyma dışında kalanı; hiçbir kol ayıklamaya dokunmaz.
- **Yol medyanı**: yazıların yüzdesi. Yollar yalnız ayıklama hızını değiştirir, kazanılan saat beş yolda aynıdır.
- **Kontrol kolu**: ölçülür, aday değildir. Büyük koli kollarında ürünü daha dolu kolide bulmanın süresi sayılmaz; bu
  kolların kazancı, üstünlüğün biteceği ek saniyeyle birlikte okunur.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import statistics
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from perakende_veri.lojistik import sabitler as ls

from iade_opt import hikaye, kosucu, olcu, secim
from iade_opt import sabitler as sb
from iade_opt.kollar import KOLLAR
from iade_opt.olcu import ADAYLAR, Bilesen, Olcum, basabas, bulma_basabas, toplam

KOSU = Path(__file__).resolve().parent / "cikti" / "kosu.json"
MERDIVEN, BUYUK = kosucu.MERDIVEN, kosucu.BUYUK
KONTROL = tuple(ad for ad in KOLLAR if ad not in MERDIVEN)
# yalnız arabası farklı olan kol çiftleri: (arabalı, arabasız)
ARABA_CIFTLERI = tuple((a.ad, b.ad) for a in KOLLAR.values() for b in KOLLAR.values() if a.araba and not b.araba and replace(a, ad=b.ad, araba=False) == b)
KISA = {ad: ad.replace("I", "İ") for ad in MERDIVEN} | {
    "I2_gun": "İ2 gün sonu", "I4_gun": "İ4 gün sonu", "I2_arabasiz": "İ2 arabasız", "I4_arabasiz": "İ4 arabasız",
    **{ad: f"{ad[:2].replace('I', 'İ')} Büyük koli" for ad in BUYUK}, "I0_cok_buyuk": "İ0 Çok Büyük koli",
    "ikisi": "ayır ve ara", "yogunluk": "İ4 yoğunluk bölgesi", "sirali": "sıralı parti"}
ADLAR = KISA | {"I0": "İ0 Lumoda", "I1": "İ1 Araba", "I2": "İ2 Doğrudan rafa", "I3": "İ3 Rafta ara", "I4": "İ4 Masada ayır"}
DEN = {"I0": "İ0'dan", "I1": "İ1'den", "I2": "İ2'den", "I3": "İ3'ten", "I4": "İ4'ten"}  # okunuşa göre ek
YER_ADI = {"manset": "Lumoda yerleşimi", "y2": "Depo Yerleşimi'nin dizilişi", "kal": "kalibrasyon dönemi"}
SAAT_ADI = {"510": "08:30", "750": "12:30", "960": "16:00"}
OLCULEN_KOLI = ("Orta", "Büyük", "Çok Büyük")
DEMO_SN = (0, 5, 10, 15)
SAKIN_PAY = 0.10  # sahnenin gününe "sakin" denen sıra: dönemin en az iade gelen onda biri
DEMO_KOLI = {"Orta": "", "Büyük": "_buyuk"}  # koli boyu -> kolun son eki
HARITA_SN = tuple(range(0, 31, 5))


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


def yd(x, ondalik: int = 1) -> str:
    """Yüzde, x zaten yüzde: 1,234 → %1,2; negatif → −%3,2."""
    if _yok(x):
        return "—"
    metin = s(x, ondalik)
    return "−%" + metin[1:] if metin.startswith("−") else "%" + metin


def isaretli(x, ondalik: int = 0) -> str:
    metin = s(x, ondalik)
    return metin if metin[0] in "−—" or _sifir_mi(metin) else "+" + metin


def iyd(x, ondalik: int = 1) -> str:
    """İşaretli yüzde."""
    metin = yd(x, ondalik)
    return metin if metin[0] in "−—" or _sifir_mi(metin[1:]) else "+" + metin


def baslik(metin: str) -> None:
    print(f"\n=== {metin} ===")


def alt(metin: str) -> None:
    print(f"\n--- {metin} ---")


def tablo(basliklar: list[str], satirlar: list[list[str]]) -> None:
    gen = [max(map(len, sutun)) for sutun in zip(basliklar, *satirlar, strict=True)]
    for r in (basliklar, *satirlar):
        print("  " + "  ".join(c.ljust(g) for c, g in zip(r, gen)).rstrip())


def siralama(t: Mapping[str, float]) -> list[str]:
    return sorted(t, key=lambda ad: round(t[ad], 9))


# ---------------------------------------------------------------------------
# Hesaplar (yalnız kosu.json'dan)
# ---------------------------------------------------------------------------


def oynanabilir(o: Bilesen, **sureler) -> float:
    return toplam(o, **sureler) - o.isleme_saat


def yuzde(fark: float, taban: float) -> float:
    return 100 * fark / taban if taban else float("nan")


def ek_saat(o: Bilesen) -> tuple[float, float]:
    """Manşet varsayımıyla masada ayırma ve rafta arama saati."""
    return (o.ayirma_adet or 0) * sb.AYIRMA_SN / 3600, o.arama_adet * sb.ARAMA_SN / 3600


def koli_dm3(tip: str) -> float:
    en, boy, yukseklik, *_ = ls.KOLI_TIPLERI[tip]
    return en * boy * yukseklik / 1000


def arabada_koli(tip: str) -> int:
    """Arabaya binen koli, dış hacimle (`kollar.araba_kapasitesi` gibi)."""
    return int((ls.ARABA_HACMI_DM3 + sb.EPS) // koli_dm3(tip))


def adet_sn(saat: float, o: Bilesen) -> float:
    return saat * 3600 / o.adet


class Veri:
    def __init__(self, k: dict):
        self.k, kal = k, k["kalibrasyon"]
        self.K, self.kol, self.K_artan = kal["secilen"]["K"], kal["secilen"]["kol"], kal["secilen"]["K_artan"]

        def oku(d: Mapping) -> dict[str, Olcum]:
            return {ad: Olcum(**x) for ad, x in d.items()}
        self.o, self.y2 = oku(k["kollar"]), oku(k["y2"]["kollar"])
        self.izgara = {int(K): Olcum(**x) for K, x in k["K"].items()}
        self.kal_izgara = {int(K): Olcum(**x) for K, x in kal["K"].items()}
        self.kal = oku(kal["kollar"]) | {"I4": self.kal_izgara[self.K]} | oku(kal["kontrol"])
        self.y2_k = Olcum(**k["y2"]["K"][str(sb.K_Y2)])
        self.isleme = {int(y): x for y, x in k["isleme_yollar"].items()}
        self.yillar = sorted(self.o["I0"].yillik)
        self.ozet, self.kesif, self.sahne = k["hikaye"]["ozet"], k["hikaye"]["kesif"], k["hikaye"]["sahne"]
        self.yer = {"manset": self.o, "y2": self.y2, "kal": self.kal}
        self.fiyatli = {ad: toplam(o) for ad, o in self.o.items() if o.ayirma_adet is not None}

    def medyan(self, ad: str) -> float:
        """Beş yolun toplam saat medyanı."""
        return statistics.median(toplam(self.o[ad], isleme=x) for x in self.isleme.values())

    def medyan_yuzde(self, ad: str, taban: str) -> float:
        return statistics.median(yuzde(toplam(self.o[ad], isleme=x) - (t := toplam(self.o[taban], isleme=x)), t) for x in self.isleme.values())


def kosul(ad: str) -> str:
    """Kolun kazancının dayandığı süre varsayımı; her kazanç cümlesinde yazılır."""
    k, x = KOLLAR[ad], []
    if k.bolgeli:
        x.append(f"masada ayırma adet başına ek {s(sb.AYIRMA_SN)} sn")
    if k.acik:
        x.append(f"rafta arama adet başına ek {s(sb.ARAMA_SN)} sn")
    if k.koli != "Orta":
        x.append("dolu kolide ürünü bulmanın uzaması sayılmadan")
    return ", ".join(x) or "ek süre varsayımı yok"


def iki_kosul(a: str, b: str) -> str:
    """İki kolun farkının dayandığı varsayımlar."""
    return ", ".join(dict.fromkeys(kosul(x) for x in (b, a) if KOLLAR[x].bolgeli or KOLLAR[x].acik or KOLLAR[x].koli != "Orta")) or "ek süre varsayımı yok"


def iki_taban(o: Mapping[str, Bilesen], ad: str) -> str:
    """Yol 0'da iki tabandan kazanç ve dayandığı varsayım; kazancın tek yazımı."""
    t = toplam(o[ad])
    return "; ".join(f"{KISA[b]}'{ek} göre {isaretli(t - toplam(o[b]))} saat ({iyd(yuzde(t - toplam(o[b]), toplam(o[b])))}, oynanabilir payda "
                     f"{iyd(yuzde(t - toplam(o[b]), oynanabilir(o[b])))})" for b, ek in (("I0", "a"), ("I1", "e")) if b != ad) + f" [{kosul(ad)}]"


KOL_BASLIK = ["kol", "ayıklama", "kapama", "yürüyüş", "ayırma (ek)", "arama (ek)", "toplam", "İ0'a göre saat", "İ0'a göre", "İ0 oynanabilir payına",
              "İ1'e göre saat", "İ1'e göre", "İ1 oynanabilir payına"]


def kol_tablosu(o: Mapping[str, Bilesen], adlar: Iterable[str], isim: Mapping[str, str] = ADLAR) -> None:
    """Saatler; ek süreler manşet varsayımındadır. Fark sütunları iki tabandan, yan yana."""
    satir = []
    for ad in adlar:
        x, (ayir, ara), t = o[ad], ek_saat(o[ad]), toplam(o[ad])
        farklar = []
        for b in ("I0", "I1"):
            f, tb = t - toplam(o[b]), toplam(o[b])
            farklar += ["", "", ""] if b == ad else [isaretli(f), iyd(yuzde(f, tb)), iyd(yuzde(f, oynanabilir(o[b])))]
        satir.append([isim[ad], *map(s, (x.isleme_saat, x.kapama_saat, x.yurume_saat, ayir, ara, t)), *farklar])
    tablo(KOL_BASLIK, satir)


def koli_tablosu(o: Mapping[str, Olcum], adlar: Iterable[str]) -> None:
    tablo(["kol", "koli", "doluluk", "koli kg medyan", "koli kg p95", "gidiş", "gidişte koli", "km", "göz durağı", "bekleyen adet", "koli gideri TL"],
          [[ADLAR[ad], s(x.koli), yd(100 * x.doluluk), s(x.kg_medyan, 1), s(x.kg_p95, 1), s(x.tur), s(x.koli / x.tur, 1), s(x.km), s(x.durak),
            s(x.bekleyen_adet), s(x.koli_tl)] for ad in adlar for x in (o[ad],)])


def oku(yol: Path) -> Veri:
    if not yol.exists():
        raise Eksik(f"{yol} yok; önce: python -m iade_opt.kosucu {' '.join(kosucu.BLOKLAR)}")
    k, bugun = json.loads(yol.read_text(encoding="utf-8")), kosucu.anahtarlar()
    eski = [ad for ad, x in bugun.items() if k["anahtarlar"].get(ad) != x]
    eski += [f"{ad}.json" for ad, d in (("kosu", k), ("kalibrasyon", k["kalibrasyon"])) if d.get("anahtar") != bugun[ad]]
    if eski:
        raise Eksik(f"{yol} eski: {', '.join(eski)} anahtarı bugünkünden farklı")
    return Veri(k)


# ---------------------------------------------------------------------------
# Bölümler
# ---------------------------------------------------------------------------


def _koridor_metni(d: Mapping[str, int]) -> str:
    return ", ".join(f"{k} dolu koridor {s(n)} gün" for k, n in d.items())


def kesif(v: Veri) -> None:
    baslik("KEŞİF")
    x, p, kp = v.kesif, v.k["pencere"], v.k["kalibrasyon"]["pencere"]
    print(f"  manşet penceresi {p['bas']} … {p['bit']}, {s(p['gun'])} gün, {s(len(v.isleme))} yol; hiçbir ayar bu pencerede seçilmedi. Kalibrasyon penceresi {kp[0]} … {kp[1]}, yalnız yol 0, "
          f"{s(v.kal['I0'].adet)} adet iade")
    print(f"  pencerede {s(x['adet'])} adet iade, {s(x['satir'])} iade satırı, {s(x['urun'])} ayrı ürün; satırların {yd(yuzde(x['tek_adet_satir'], x['satir']))} kadarı tek adetlik")
    z = x["gozlu"]
    if z["satir"] == z["gelen_satir"]:
        print(f"  pencerede gelen {s(z['gelen_satir'])} iade satırının hepsinin ({s(z['adet'])} adet) ürünü, geldiği gün yerleşimde bir toplama gözündeydi: rafı olmadığı için açıkta kalan iade yok (yerleşim tablosundan sayıldı)")
    else:
        print(f"  pencerede {s(z['gelen_satir'] - z['satir'])} iade satırının ürünü geldiği gün toplama gözünde değildi ({s(z['gelen_satir'])} satırdan; yerleşim tablosundan sayıldı)")
    print(f"  iade gelen gün {s(x['iadeli_gun'])}, kargo partisi {s(x['parti'])}; iade gelen günde ortalama {s(x['gun_adet']['ortalama'])} adet (medyan {s(x['gun_adet']['medyan'])}, "
          f"en çok {s(x['gun_adet']['en_cok'])}); bir partide medyan {s(x['parti_adet']['medyan'])} adet, en çok {s(x['parti_adet']['en_cok'])}")
    print("  kargo günde üç kez gelir, adetlerin payı: " + ", ".join(f"{SAAT_ADI.get(k, k)} {yd(yuzde(n, x['adet']))}" for k, n in x["saat_adet"].items()))
    print(f"  adetlerin {s(x['online_adet'])} tanesi müşteriden dönen online iade, {s(x['adet'] - x['online_adet'])} tanesi kapanan mağazaların malı")
    print(f"  depoda {s(x['toplama_koridoru'])} toplama koridoru var; Lumoda'nın yerleşiminde {_koridor_metni(x['dolu_koridor'])}; Depo Yerleşimi'nin dizilişinde {_koridor_metni(x['dolu_koridor_y2'])}")


def _parcalar(v: Veri) -> dict[str, float]:
    o, hiz = v.o["I0"], ls.YURUME_HIZI
    rezerv = v.ozet["I0"]["masa_rezerv_km"] * 1000 / hiz / 3600
    return {"ayıklama ve koliye koyma": o.isleme_saat, "koli kapama": o.kapama_saat, "masa–rezerv yürüyüşü": rezerv, "rezerv–raf yürüyüşü": o.yurume_saat - rezerv}


def lumoda(v: Veri) -> None:
    baslik("LUMODA")
    o, z, gun = v.o["I0"], v.ozet["I0"], v.k["pencere"]["gun"]
    t = toplam(o)
    print("  İ0: iadeler geliş sırasıyla tek açık koliye (Orta) girer, ürüne bakılmaz; sığmayan iade koliyi kapatır. Dolan koli tek başına rezerve götürülür, sonra tek başına raf raf dolaştırılır")
    print(f"  yayımlanan veride (yol 0) toplam {s(t)} saat, günde {s(t / gun, 1)} saat; beş yolun medyanı {s(v.medyan('I0'))} saat")
    print("  toplamın dört parçası: " + ", ".join(f"{ad} {s(x)} saat ({yd(yuzde(x, t))})" for ad, x in _parcalar(v).items()))
    print(f"  oynanabilir pay (ayıklama dışında kalan) {s(oynanabilir(o))} saat, toplamın {yd(yuzde(oynanabilir(o), t))} kadarı; bunun {yd(yuzde(o.yurume_saat, oynanabilir(o)))} kadarı yürüyüş")
    print(f"  {s(o.koli)} koli, {s(o.tur)} gidiş, {s(o.km)} km; koli başına ortalama {s(o.adet / o.koli, 1)} adet, {s(1000 * o.km / o.koli)} metre, {s(o.yurume_saat * 60 / o.koli, 1)} dakika yürüyüş, "
          f"{s(ls.KOLI_KAPAMA_SN)} saniye kapama, {s(o.isleme_saat * 60 / o.koli, 1)} dakika ayıklama ve koliye koyma")
    kap = arabada_koli("Orta")
    print(f"  arabaya {s(kap)} Orta koli sığar; Lumoda'nın gidişinde bir koli var, yani arabanın taşıyabileceğinin {yd(100 / kap)} kadarı. Koliler ise {yd(100 * o.doluluk)} dolu")
    alt("Bir Lumoda kolisi")
    k, g = z["koli"], z["tur"]
    satir = [("adet", k["adet"], 0), ("ayrı ürün", k["urun"], 0), ("göz", k["goz"], 0), ("koridor", k["koridor"], 0), ("doluluk %", {a: 100 * x for a, x in k["doluluk"].items()}, 1), ("kilo", k["kg"], 1),
             ("yürünen metre", g["m"], 0), ("bunun masa–rezerv parçası, metre", g["rezerv_m"], 0), ("yürüyüş, dakika", g["dk"], 1)]
    tablo(["koli başına", "medyan", "ortalama", "p95"], [[ad, s(x["medyan"], n), s(x["ortalama"], 1), s(x["p95"], n)] for ad, x, n in satir])
    alt("Bir iadenin dönüş yolu: adet başına saniye")
    print("  yol 0, dönemin ortalaması: saatler adede bölünür. Ayırma ve arama ek süre varsayımıdır; büyük koli kollarında ürünü kolide bulmanın uzaması sayılmaz")
    satir = []
    for ad in ("I0", "I1", "I2", "I3", "I4", "I1_buyuk", "I2_buyuk"):
        x, (a, r) = v.o[ad], ek_saat(v.o[ad])
        kalan = [adet_sn(q, x) for q in (x.kapama_saat, x.yurume_saat, a, r)]
        satir.append([ADLAR[ad], *(s(q, 1) for q in (adet_sn(x.isleme_saat, x), *kalan, adet_sn(toplam(x), x), sum(kalan)))])
    tablo(["kol", "ayıklama ve koyma", "kapama", "yürüyüş", "ayırma (ek)", "arama (ek)", "toplam", "ayıklama dışında"], satir)


def varsayimlar(v: Veri) -> None:
    baslik("VARSAYIMLAR")
    p = v.k["parametreler"]
    for x in (f"masada ayırma: iki ya da daha çok açık koliden doğrusuna koymak, tek açık koliye koymaya göre adet başına ek {s(p['AYIRMA_SN'])} saniye. Varsayımdır, ölçüm değildir",
              f"rafta arama: birden çok açık koliden ürünü bulmak, tek koliden bulmaya göre adet başına ek {s(p['ARAMA_SN'])} saniye. Varsayımdır, ölçüm değildir",
              "tek açık kolide ikisi de sıfırdır; arabada tek koli varsa arama sayılmaz",
              f"koli kapama koli başına {s(p['KOLI_KAPAMA_SN'])} saniye, yürüyüş saniyede {s(p['YURUME_HIZI'])} metre (katmanın sayıları)",
              f"araba {s(p['ARABA_HACMI_DM3'])} dm³, kolinin dış hacmiyle: " + ", ".join(f"{arabada_koli(ad)} {ad} koli" for ad in OLCULEN_KOLI),
              f"ölçülen düzen: {len(v.o)}, Lumoda'nın bugünkü yolu (İ0) içinde",
              "koliler: " + ", ".join(f"{ad} {en:g}×{boy:g}×{yuk:g} cm, {s(koli_dm3(ad))} dm³" for ad in OLCULEN_KOLI for en, boy, yuk in (ls.KOLI_TIPLERI[ad][:3],))
              + f"; hacmin %{s(100 * ls.KOLI_KULLANILABILIR_PAY)} kadarı kullanılır",
              "Lumoda koliyi tek tek taşır: motorun kuralıdır. Kolisini zaten arabayla taşıyan depo kazancını İ1'den sayar",
              "bir göze ürünü yerleştirme ve gözü bulma süresi hiçbir kolda sayılmaz (DUYARLILIK durak başına 10 saniyeyi dener)",
              f"bölge sayısı K, {', '.join(map(s, p['K_IZGARA']))} değerlerinden kalibrasyonda seçilir; {' ve '.join(map(s, p['K_DUYARLILIK']))} yalnız bilgidir",
              f"berabere: İ2, İ3, İ4'ün en iyi ikisinin farkı toplamın %{s(100 * p['BERABERE_PAY'])}'sinden azsa ya da bir duyarlılık sırayı bozuyorsa",
              "bekleyen adet: arabası, geldiği kargo partisinden sonraki bir partide çıkan iade. Rezervde ne kadar beklediği bilinmez, sayılmaz"):
        print(f"  - {x}")


def kalibrasyon(v: Veri) -> None:
    baslik("KALİBRASYON")
    k = v.k["kalibrasyon"]
    print(f"  {k['pencere'][0]} … {k['pencere'][1]}, yol 0, ayırma ve arama ek {s(sb.AYIRMA_SN)}'ar saniye. K ve manşet kolu yalnız bu dönemde seçildi; büyük koli kolları burada da ölçüldü ama aday değildi")
    kol_tablosu(v.kal, (*MERDIVEN, *BUYUK))
    alt("Bölge sayısının seçimi (İ4)")
    tablo(["K", "kapama", "yürüyüş", "ayırma (ek)", "toplam", "açık koli ortalama", "ayırma açık koliyle artsaydı, sn", "o zaman toplam", ""],
          [[s(K), s(o.kapama_saat), s(o.yurume_saat), s(ek_saat(o)[0]), s(toplam(o)), s(o.acik_koli_ort, 1), s(secim.artan_ayirma_sn(o), 1), s(k["K_artan_toplam"][str(K)]),
            "seçilen" if K == v.K else "artan sürede seçilirdi" if K == v.K_artan else ""] for K, o in v.kal_izgara.items()])
    t = k["toplam"]
    print(f"  seçilen K = {s(v.K)}; İ1–İ4'ten toplam saati en az olan {ADLAR[v.kol]}: manşet kolu odur")
    adaylar = siralama({ad: t[ad] for ad in secim.KOL_ADAYLARI})
    print("  adayların kalibrasyondaki sırası, toplam saati az olandan (ek süreler dahil): " + ", ".join(f"{ADLAR[ad]} {s(t[ad])}" for ad in adaylar))
    hepsi = {ad: toplam(o) for ad, o in v.kal.items()}
    sira = siralama(hepsi)
    print("  aday olmayan büyük kolilerle birlikte sıra: " + ", ".join(f"{i}. {KISA[ad]} {s(hepsi[ad])}" for i, ad in enumerate(sira, 1)))
    print(f"  İ2 Büyük koli bu dönemde de ölçülen {s(len(sira))} kolun {s(sira.index('I2_buyuk') + 1)}. sırasında: {s(hepsi['I2_buyuk'])} saat, manşet kolundan ({KISA[v.kol]}) {isaretli(hepsi['I2_buyuk'] - hepsi[v.kol])} saat [{iki_kosul('I2_buyuk', v.kol)}]")
    bulma_satirlari(v, "kal")


def ana_tablo(v: Veri) -> None:
    baslik("ANA TABLO")
    print(f"  manşet penceresi, yol 0, saat. Ayırma ve arama adet başına ek {s(sb.AYIRMA_SN)}'ar saniye varsayımıyla; İ4'te K = {s(v.K)}. Eksi, kazançtır")
    kol_tablosu(v.o, MERDIVEN)
    print()
    koli_tablosu(v.o, MERDIVEN)
    print("  bekleyen adet: arabası, geldiği kargo partisinden sonraki bir partide çıkan iade. Koli gideri her koli yeni alınırsa; masadan gidip boş dönen koli yeniden kullanılabilir")
    for ad in MERDIVEN[1:]:
        print(f"  {ADLAR[ad]}: {iki_taban(v.o, ad)}")


def _berabere_cumlesi(v: Veri) -> str:
    t = {ad: toplam(v.o[ad]) for ad in ADAYLAR}
    bir, iki, _ = siralama(t)
    fark = f"{KISA[bir]} ile {KISA[iki]} arasındaki fark {s(t[iki] - t[bir])} saat, {KISA[bir]} toplamının {yd(yuzde(t[iki] - t[bir], t[bir]))} kadarı, ayırma ve arama ek {s(sb.AYIRMA_SN)}'ar saniyeyle"
    b = v.k["berabere"]
    if not b["berabere"]:
        return f"berabere değil: en az saatli {ADLAR[bir]}; {fark}; hiçbir duyarlılık sırayı bozmuyor"
    neden = [f"fark %{s(100 * sb.BERABERE_PAY)} eşiğinin altında" if n == secim.PAY_NEDENI else f"şu duyarlılık sırayı bozuyor: {n}" for n in b["nedenler"]]
    return f"BU SANİYELERDE BERABERE: {fark}. Neden: {'; '.join(neden)}. Kazanan ilan edilmez" + ("; duyarlılıkların hiçbiri sırayı bozmuyor" if b["nedenler"] == [secim.PAY_NEDENI] else "")


def bulma_satirlari(v: Veri, yer: str) -> None:
    """İ2_buyuk'un Orta kolili kollara üstünlüğü adet başına kaç ek saniyede biter. İ4_buyuk burada yoktur: iki yanı da büyük
    kolilidir, onunki `koli_boyu`'nda ayrı cümledir."""
    x = {ad: b for ad, b in v.k["bulma_basabas"][yer].items() if KOLLAR[ad].koli == "Orta"}

    def liste(ekli: bool) -> str:
        return ", ".join(f"{KISA[ad]} karşısında {'zaten geride' if b is None else s(b, 1)}" for ad, b in x.items() if (KOLLAR[ad].bolgeli or KOLLAR[ad].acik) == ekli)
    print(f"  {YER_ADI[yer]}: büyük kolide bir ürünü bulmak, Orta kolidekine göre adet başına şu kadar saniye uzarsa İ2 Büyük koli'nin üstünlüğü biter: "
          f"{liste(False)}; ayırma ya da arama adet başına ek {s(sb.AYIRMA_SN)} saniye sayılırken {liste(True)}")


def manset(v: Veri) -> None:
    baslik("MANŞET")
    m, o = v.kol, v.o
    print(f"  manşet kolu: {ADLAR[m]}{f', K = {s(v.K)}' if KOLLAR[m].bolgeli else ''}. Kalibrasyon döneminde İ1–İ4'ten ek {s(sb.AYIRMA_SN)}'ar saniyeyle toplam saati en az olandı; bu dönemde yalnız ölçüldü")
    print(f"  beş yolun medyanı: {KISA[m]} {s(v.medyan(m))} saat, İ0 {s(v.medyan('I0'))} saat, İ1 {s(v.medyan('I1'))} saat; İ0'a göre {iyd(v.medyan_yuzde(m, 'I0'))}, İ1'e göre {iyd(v.medyan_yuzde(m, 'I1'))} [{kosul(m)}]")
    f0, f1 = (toplam(o[m]) - toplam(o[b]) for b in ("I0", "I1"))
    print(f"  aynı farkın saati beş yolda da aynıdır: İ0'a göre {isaretli(f0)}, İ1'e göre {isaretli(f1)} saat; günde {isaretli(f0 / v.k['pencere']['gun'], 1)} ve {isaretli(f1 / v.k['pencere']['gun'], 1)} saat [{kosul(m)}]")
    print(f"  oynanabilir payda (beş yolda aynı): İ0'a göre {iyd(yuzde(f0, oynanabilir(o['I0'])))}, İ1'e göre {iyd(yuzde(f1, oynanabilir(o['I1'])))} [{kosul(m)}]")
    print(f"  {_berabere_cumlesi(v)}")
    alt("Beş yolun medyanı, bütün düzenler")
    print("  ayırma ve arama ek 10'ar saniyeyle; büyük koli kollarında ürünü kolide bulmanın uzaması sayılmadan. Kontrol kolları aday değildi")
    tablo(["kol", "toplam", "İ0'a göre", "İ1'e göre", "İ0'a göre saat", "İ1'e göre saat", "ayırma (ek) sn", "arama (ek) sn", "aday mı"],
          [[ADLAR[ad], s(v.medyan(ad)), *("" if ad == b else iyd(v.medyan_yuzde(ad, b)) for b in ("I0", "I1")), *("" if ad == b else isaretli(toplam(o[ad]) - toplam(o[b])) for b in ("I0", "I1")),
            s(sb.AYIRMA_SN) if KOLLAR[ad].bolgeli else "0", s(sb.ARAMA_SN) if KOLLAR[ad].acik else "0", "aday" if ad in secim.KOL_ADAYLARI else "taban" if ad == "I0" else "kontrol"]
           for ad in siralama(v.fiyatli)])
    alt("Aday listesinde olmayan daha iyi düzen")
    t = v.fiyatli
    sira, tasinir = siralama(t), siralama({ad: x for ad, x in t.items() if KOLLAR[ad].koli != "Çok Büyük"})
    ilk, el = sira[0], tasinir[0]
    if ilk in secim.KOL_ADAYLARI:
        print(f"  toplam saati en az ölçülen düzen adaylardandır: {ADLAR[ilk]}")
        return
    print(f"  ölçülen ve süresi bilinen düzenlerden toplam saati en az olan, aday listemizde değildi: {ADLAR[ilk]}, {s(t[ilk])} saat; manşet kolu {KISA[m]} {s(t[m])} saat")
    if ilk != el:
        x = o[ilk]
        son = bulma_basabas(x, o["I2_buyuk"])
        print(f"  {KISA[ilk]} Lumoda'nın kuralıdır, koli gidişte yine tektir; medyan koli {s(x.kg_medyan, 1)} kg, p95 {s(x.kg_p95, 1)} kg ve uzun kenarı {ls.KOLI_TIPLERI['Çok Büyük'][0]:g} cm. "
              "Bu ağırlık yüzünden önerilmez: tek kişinin raflar arasında çalışacağı koli sayılmadı (tasarımın kararı, ölçüm değil). Kalibrasyon döneminde ve öbür yerleşimde ölçülmedi. "
              f"Saati, dolu kolide ürünü bulmanın uzaması sayılmadandır" + ("" if son is None else f"; bulmak İ2 Büyük koli'dekine göre adet başına {s(son, 1)} saniye uzarsa ona üstünlüğü biter"))
        print(f"  raflar arasında tek kişinin çalıştığı kolilerden (Orta, Büyük) toplam saati en az olan {ADLAR[el]}: {s(t[el])} saat; o da aday listemizde değildi, sonradan aday yapılmadı")
    x, kal = o[el], {ad: toplam(y) for ad, y in v.kal.items()}
    if el in kal:
        sk = siralama(kal)
        print(f"  {KISA[el]} kalibrasyon döneminde de ölçülen {s(len(sk))} kolun {s(sk.index(el) + 1)}. sırasında. O ölçüm manşet sonucu görüldükten sonra yapıldı ve hiçbir seçimde kullanılmadı")
    print(f"  {ADLAR[el]}: {iki_taban(o, el)}; beş yolun medyanıyla İ0'a göre {iyd(v.medyan_yuzde(el, 'I0'))}, İ1'e göre {iyd(v.medyan_yuzde(el, 'I1'))}")
    print(f"  {KISA[el]}, manşet kolu {DEN[m]} {s(t[m] - t[el])} saat az [{iki_kosul(el, m)}]; sınırı: koli medyan {s(x.kg_medyan, 1)} kg, p95 {s(x.kg_p95, 1)} kg (İ2'nin Orta kolisi {s(o['I2'].kg_medyan, 1)} ve {s(o['I2'].kg_p95, 1)})")
    bulma_satirlari(v, "manset")


def yollar(v: Veri) -> None:
    baslik("YOLLAR")
    print("  beş yol yalnız ayıklama hızını değiştirir ve ayıklama her kolda aynıdır: kazanılan saat beş yolda aynıdır, yalnız yüzde oynar. Beş yolda da çıkması bu yüzden kanıt değildir; "
          f"ayırma ve arama ek {s(sb.AYIRMA_SN)}'ar saniye")
    tablo(["yol", "ayıklama", *(KISA[ad] for ad in MERDIVEN), f"{KISA[v.kol]}, İ0'a göre", f"{KISA[v.kol]}, İ1'e göre", "ayırma (ek) sn", "arama (ek) sn"],
          [[str(y), s(i), *(s(t[ad]) for ad in MERDIVEN), *(iyd(yuzde(t[v.kol] - t[b], t[b])) for b in ("I0", "I1")), s(sb.AYIRMA_SN), s(sb.ARAMA_SN)]
           for y, i in v.isleme.items() for t in ({ad: toplam(v.o[ad], isleme=i) for ad in MERDIVEN},)])


def yillar(v: Veri) -> None:
    baslik("YILLAR")
    adlar = (*MERDIVEN, "I1_buyuk", "I2_buyuk")
    sira = []
    for yil in v.yillar:
        alt(yil)
        o = {ad: Bilesen(**v.o[ad].yillik[yil]) for ad in adlar}
        kol_tablosu(o, adlar)
        t = {ad: toplam(o[ad]) for ad in ADAYLAR}
        sira.append(siralama(t))
        bir, iki, _ = sira[-1]
        print(f"  {yil}: {KISA[bir]} ile {KISA[iki]} arası {s(t[iki] - t[bir])} saat ({yd(yuzde(t[iki] - t[bir], t[bir]))}), ayırma ve arama ek {s(sb.AYIRMA_SN)}'ar saniyeyle")
    print("  İ2, İ3, İ4'ün sırası yıl yıl: " + "; ".join(f"{yil} {', '.join(KISA[ad] for ad in x)}" for yil, x in zip(v.yillar, sira)) + ("; aynı" if len(set(map(tuple, sira))) == 1 else "; yıldan yıla değişiyor"))


def haftalar(v: Veri) -> None:
    baslik("HAFTALAR")
    h = v.k["pencere"]["tam_haftalar"]
    print(f"  yalnız yedi günü de pencerede olan haftalar sayılır: {s(len(h))} tam hafta; ayırma ve arama ek {s(sb.AYIRMA_SN)}'ar saniye, büyük kolide bulmanın uzaması sayılmadan")
    if not h:
        print("  tam hafta yok")
        return
    t = {ad: {w: toplam(Bilesen(**v.o[ad].haftalik[w])) for w in h} for ad in (*MERDIVEN, "I1_buyuk", "I2_buyuk")}
    for a, b in (("I1", "I0"), ("I2", "I1"), ("I3", "I0"), ("I3", "I1"), ("I3", "I2"), ("I4", "I0"), ("I4", "I1"), ("I4", "I2"), ("I4", "I3"), ("I1_buyuk", "I1"), ("I2_buyuk", "I0"), ("I2_buyuk", "I1"),
                 ("I2_buyuk", "I2"), ("I2_buyuk", "I4")):
        f = sorted(yuzde(t[a][w] - t[b][w], t[b][w]) for w in h)
        print(f"  {KISA[a]}, {DEN[b]} az saatli: {s(len(h))} haftanın {s(sum(x < 0 for x in f))} tanesinde; haftalık fark medyan {iyd(statistics.median(f))}, en iyi {iyd(f[0])}, en kötü {iyd(f[-1])} [{kosul(a)}]")


BASAMAKLAR = (("Araba (koliler aynı)", "I1", "I0"), ("Rezervi atlamak, koliler yine gün sonunda kapanır", "I2_gun", "I1"), ("Koliyi parti sonunda kapatmak", "I2", "I2_gun"),
              ("Doğrudan rafa, ikisi birlikte", "I2", "I1"), ("Rafta aramak", "I3", "I2"), ("Masada ayırmak", "I4", "I2"))


def _ek_haric(o: Bilesen) -> float:
    return toplam(o, ayirma_sn=0.0, arama_sn=0.0)


def basamaklar(v: Veri) -> None:
    baslik("BASAMAKLAR")
    o, i0 = v.o, v.o["I0"]
    print(f"  basamak farkı, yol 0, saat; önce ek süreler ödenmeden, sonra adet başına ek {s(sb.AYIRMA_SN)}'ar saniye ödenince. Son iki basamak seçenektir, ikisi de İ2'nin üstüne kurulur ve toplanmaz")
    satir = []
    for soz, a, b in BASAMAKLAR:
        x, y = o[a], o[b]
        ek = [p - q for p, q in zip(ek_saat(x), ek_saat(y))]
        f = toplam(x) - toplam(y)
        satir.append([soz, f"{KISA[a]} − {KISA[b]}", *(isaretli(getattr(x, c) - getattr(y, c)) for c in ("kapama_saat", "yurume_saat")), isaretli(_ek_haric(x) - _ek_haric(y)), *map(isaretli, ek), isaretli(f),
                      iyd(yuzde(f, toplam(i0))), iyd(yuzde(f, oynanabilir(i0)))])
    tablo(["basamak", "fark", "kapama", "yürüyüş", "ek süre ödenmeden", "ayırma (ek)", "arama (ek)", "ek süre ödenince", "İ0 toplamının", "İ0 oynanabilir payının"], satir)
    for ad in ("I3", "I4"):
        once, ek = _ek_haric(o[ad]) - _ek_haric(o["I2"]), sum(ek_saat(o[ad]))
        print(f"  {ADLAR[ad]}: yürüyüş İ2'nin {s(o['I2'].yurume_saat)} saatinden {s(o[ad].yurume_saat)} saate iniyor; ek süre ödenmeden kazanç {s(-once)} saat, ödenen ek süre {s(ek)} saat, "
              f"yani kazancın {yd(yuzde(ek, -once))} kadarı geri veriliyor, kalan {s(-once - ek)} saat [{kosul(ad)}]")
    kisalan, kapama = o["I2"].yurume_saat - o["I4"].yurume_saat, o["I4"].kapama_saat - o["I2"].kapama_saat
    print(f"  masada ayırınca kapanacak koli de artıyor: kısalan {s(kisalan)} saat yürüyüşün {s(kapama)} saati fazla kapamaya gidiyor, ek süre ödenmeden {s(kisalan - kapama)} saat kalıyor")
    araba, hepsi = toplam(o["I1"]) - toplam(i0), toplam(o[v.kol]) - toplam(i0)
    print(f"  araba tek başına {isaretli(araba)} saat: manşet kolunun İ0'a göre kazancının ({isaretli(hepsi)} saat) {yd(yuzde(araba, hepsi))} kadarı; İ1'in kazancında ek süre varsayımı yok, manşet kolununkinde var [{kosul(v.kol)}]")
    print(f"  İ1 − İ0: gidiş {s(i0.tur)} yerine {s(o['I1'].tur)}, yürüyüş {s(i0.km)} yerine {s(o['I1'].km)} km; koliler aynı")
    r0, r1 = v.ozet["I0"], v.ozet["I1"]
    print(f"  masa–rezerv yürüyüşü İ0'da {s(r0['masa_rezerv_km'])} km, İ1'de {s(r1['masa_rezerv_km'])} km; rezerv–raf yürüyüşü {s(r0['km'] - r0['masa_rezerv_km'])} ve {s(r1['km'] - r1['masa_rezerv_km'])} km")
    alt("Koliyi parti sonunda kapatmanın bedeli")
    for a, b in (("I2", "I2_gun"), ("I4", "I4_gun")):
        x, y = o[a], o[b]
        print(f"  {KISA[a]}, kolisini gün sonunda kapatan halinden {isaretli(toplam(x) - toplam(y))} saat ({iyd(yuzde(toplam(x) - toplam(y), toplam(y)))}): kapama {isaretli(x.kapama_saat - y.kapama_saat)}, yürüyüş "
              f"{isaretli(x.yurume_saat - y.yurume_saat)}; koli {s(y.koli)} yerine {s(x.koli)}, doluluk {yd(100 * y.doluluk)} yerine {yd(100 * x.doluluk)}. Karşılığında hiçbir iade sonraki partiyi beklemiyor; "
              f"gün sonunda kapatınca {s(y.bekleyen_adet)} adet ({yd(yuzde(y.bekleyen_adet, y.adet))}) bekliyor [{kosul(a)}]")
    alt("Arabası olan depo: önce yalnız koliyi büyütmek, sonra rezervi atlamak")
    tablo(["adım", "kapama", "yürüyüş", "toplam", "önceki adıma göre", "İ0'a göre", "İ1'e göre", "koli", "gidiş", "koli kg medyan"],
          [[ADLAR[a], s(x.kapama_saat), s(x.yurume_saat), s(toplam(x)), "" if b is None else isaretli(toplam(x) - toplam(o[b])), *("" if a == c else iyd(yuzde(toplam(x) - toplam(o[c]), toplam(o[c]))) for c in ("I0", "I1")),
            s(x.koli), s(x.tur), s(x.kg_medyan, 1)] for a, b in (("I1", None), ("I1_buyuk", "I1"), ("I2_buyuk", "I1_buyuk")) for x in (o[a],)])
    bb = [bulma_basabas(o[a], o["I1"]) for a in ("I1_buyuk", "I2_buyuk")]
    print(f"  bu kazanç, büyük kolide ürünü bulmak adet başına İ1 Büyük koli'de {s(bb[0], 1)}, İ2 Büyük koli'de {s(bb[1], 1)} saniye uzarsa biter; ayırma ve arama ek süresi istemez")
    adim = [toplam(o[a]) - toplam(o[b]) for a, b in (("I1", "I0"), ("I1_buyuk", "I1"), ("I2_buyuk", "I1_buyuk"), ("I4_buyuk", "I2_buyuk"))]
    esik = basabas(o["I4_buyuk"], o["I2_buyuk"], "ayirma_sn")
    print(f"  Lumoda'dan başlayıp sırayla: arabayı doldurmak {isaretli(adim[0])}, koliyi büyütmek {isaretli(adim[1])}, rezervi atlamak {isaretli(adim[2])}, en son masada ayırmak {isaretli(adim[3])} saat "
          f"[{kosul('I4_buyuk')}]; ayırma bu sırada " + (f"ancak adet başına ek {s(esik, 1)} saniyeden kısaysa kazandırır" if esik is not None else "ek süre sıfırken de kazandırmaz"))


def kontroller(v: Veri) -> None:
    baslik("KONTROLLER")
    o = v.o
    print(f"  manşet adayı olmayan kollar, yol 0; ayırma ve arama ek {s(sb.AYIRMA_SN)}'ar saniye. Sıralı parti ayrı tablodadır: ayırma süresi bilinmez")
    adlar = [ad for ad in KONTROL if ad != "sirali"]
    kol_tablosu(o, adlar)
    print()
    koli_tablosu(o, KONTROL)
    alt("Araba yokken")
    print(f"  arabasız, masadan tek tek: {KISA['I2_arabasiz']} {s(toplam(o['I2_arabasiz']))} saat, {KISA['I4_arabasiz']} {s(toplam(o['I4_arabasiz']))} saat; arabalı halleri {s(toplam(o['I2']))} ve {s(toplam(o['I4']))}")
    for a, b, soz in (("I4_arabasiz", "I2_arabasiz", "araba yokken"), ("I4", "I2", "araba varken")):
        f = toplam(o[a]) - toplam(o[b])
        print(f"  {soz} masada ayırmanın farkı {isaretli(f)} saat; ek süre ödenmeden {isaretli(_ek_haric(o[a]) - _ek_haric(o[b]))} saat, bunun yürüyüşü {isaretli(o[a].yurume_saat - o[b].yurume_saat)} [{kosul(a)}]")
    f = {a: toplam(o[a]) - toplam(o["I0"]) for a in ("I2_arabasiz", "I4_arabasiz")}
    print(f"  İ0'a göre İ2 arabasız {isaretli(f['I2_arabasiz'])}, İ4 arabasız {isaretli(f['I4_arabasiz'])} saat: İ4 arabasız farkının {yd(yuzde(f['I2_arabasiz'], f['I4_arabasiz']))} kadarını yalnız rezervi atlamak da verir; İ1'e göre "
          f"{isaretli(toplam(o['I2_arabasiz']) - toplam(o['I1']))} ve {isaretli(toplam(o['I4_arabasiz']) - toplam(o['I1']))} saat [{kosul('I4_arabasiz')}]")
    print("  " + basabas_cumlesi(o, "I4_arabasiz", "I1", "ayirma_sn", "masada ayırma"))
    farklar = {yer: [(a, toplam(x[a]) - toplam(x[b])) for a, b in ARABA_CIFTLERI if a in x and b in x] for yer, x in (("manset", o), ("y2", v.y2))}
    hepsi = [f for x in farklar.values() for _, f in x]
    print(f"  arabalı ve arabasız ölçülen {s(len(hepsi))} çiftin {s(sum(f < 0 for f in hepsi))} tanesinde araba kazandırıyor, saat farkı: "
          + "; ".join(f"{YER_ADI[yer]}: " + ", ".join(f"{KISA[a]} {isaretli(f)}" for a, f in x) for yer, x in farklar.items())
          + ". Çiftin iki yanı aynı ek süreyi öder: fark ek süreye bağlı değildir")
    alt("Hem masada ayırmak hem rafta aramak")
    x = o["ikisi"]
    print(f"  İ4'ün kolileri arabada hepsi açıkken yürüyüş {s(x.yurume_saat)} saate iniyor (İ4'te {s(o['I4'].yurume_saat)}), ama iki ek süre birden ödeniyor: {iki_taban(o, 'ikisi')}")
    alt("İadeler göz sırasına dizilirse")
    print("  sıralı parti: bütün partinin iadeleri göz sırasına dizilip doldurulur. Dizmenin süresi bilinmez; bu tabloda hiçbir kolun ayırma süresi sayılmaz, saatler yalnız birbiriyle karşılaştırılır")
    tablo(["kol", "kapama", "yürüyüş", "ayırma süresi hariç toplam", "İ0'a göre saat", "İ1'e göre saat"],
          [[ADLAR[ad], s(y.kapama_saat), s(y.yurume_saat), s(t), *("" if ad == b else isaretli(t - toplam(o[b])) for b in ("I0", "I1"))]
           for ad in ("I0", "I1", "I2", "I4", "sirali") for y in (o[ad],) for t in (olcu.toplam_ayirma_haric(y),)])
    print(f"  ayırma süresi sayılmadan sıralı parti İ4'ten {isaretli(olcu.toplam_ayirma_haric(o['sirali']) - olcu.toplam_ayirma_haric(o['I4']))} saat; dizmenin adet başına süresi İ4'ün ayırmasından en çok "
          f"{s(adet_sn(olcu.toplam_ayirma_haric(o['I4']) - olcu.toplam_ayirma_haric(o['sirali']), o['I4']), 1)} saniye uzun olabilir, yoksa İ4'ü geçemez")


def bolge_sayisi(v: Veri) -> None:
    baslik("BÖLGE SAYISI")
    print(f"  İ4, manşet penceresi, yol 0, ayırma adet başına ek {s(sb.AYIRMA_SN)} saniye. Bu tablo hiçbir şey seçmez; seçilen K = {s(v.K)}")
    tablo(["K", "kapama", "yürüyüş", "ayırma (ek)", "toplam", "İ0'a göre", "İ1'e göre", "koli", "doluluk", "açık koli ortalama", "açık koli en çok", "ayırma açık koliyle artarsa, sn", "o zaman toplam"],
          [[s(K), s(o.kapama_saat), s(o.yurume_saat), s(ek_saat(o)[0]), s(toplam(o)), *(iyd(yuzde(toplam(o) - toplam(v.o[b]), toplam(v.o[b]))) for b in ("I0", "I1")), s(o.koli), yd(100 * o.doluluk),
            s(o.acik_koli_ort, 1), s(o.acik_koli_ust), s(secim.artan_ayirma_sn(o), 1), s(toplam(o, ayirma_sn=secim.artan_ayirma_sn(o)))] for K, o in v.izgara.items()])
    en = min(v.izgara, key=lambda K: toplam(v.izgara[K]))
    print(f"  bu dönemde toplam saati en az olan K = {s(en)}" + (", seçilenle aynı" if en == v.K else f"; seçilen K = {s(v.K)} ondan {s(toplam(v.izgara[v.K]) - toplam(v.izgara[en]))} saat geride"))
    print("  bölge sayısına göre sınır: masada ayırma, Orta koliyle ayırmadan doğrudan rafa gidenden (İ2) ancak ek süre adet başına şu kadar saniyeden kısaysa az saatli: "
          + ", ".join(f"K = {s(K)}: {'ek süre sıfırken de geride' if (x := basabas(o, v.o['I2'], 'ayirma_sn')) is None else s(x, 1)}" for K, o in v.izgara.items()))
    i2, i4, z2, z4 = v.o["I2"], v.o["I4"], v.ozet["I2"]["koli"], v.ozet["I4"]["koli"]
    print(f"  dolu koli mi doğru koli mi: İ2'nin kolisi {yd(100 * i2.doluluk)} dolu ve medyan {s(z2['koridor']['medyan'])} koridora, {s(z2['goz']['medyan'])} göze dağılıyor; İ4'ünki {yd(100 * i4.doluluk)} dolu, medyan "
          f"{s(z4['koridor']['medyan'])} koridor, {s(z4['goz']['medyan'])} göz. İ4 {s(i4.koli - i2.koli)} koli fazla kapatıyor, yürüyüşü {s(i2.yurume_saat - i4.yurume_saat)} saat az [{kosul('I4')}]")
    print(f"  tek koridorluk kolilerin payı: İ2'de {yd(yuzde(v.ozet['I2']['tek_koridorlu_koli'], v.ozet['I2']['koli_sayisi']))}, İ4'te {yd(yuzde(v.ozet['I4']['tek_koridorlu_koli'], v.ozet['I4']['koli_sayisi']))}")
    alt("Bölge sınırı iadenin yoğunluğuna göre çizilirse")
    y, zy = v.o["yogunluk"], v.ozet["yogunluk"]
    f = toplam(y) - toplam(i4)
    print(f"  sınırlar önceki {s(sb.YOGUNLUK_GUN)} günün iade hacmini eşit bölünce toplam {isaretli(f)} saat ({iyd(yuzde(f, toplam(i4)))}): " + ("eşit koridordan kötü" if f > 0 else "eşit koridordan iyi")
          + f"; kapama {isaretli(y.kapama_saat - i4.kapama_saat)}, yürüyüş {isaretli(y.yurume_saat - i4.yurume_saat)} saat (yürüyüş {iyd(yuzde(y.yurume_saat - i4.yurume_saat, i4.yurume_saat))}) [{kosul('yogunluk')}]")

    def bolunen(z: Mapping) -> str:
        return yd(yuzde(z["bolunen_koridor_gun"], z["koridor_gun"]))
    print(f"  ölçülen tek fark sınırların yeri: iadesi birden çok bölgeye düşen koridorların payı (gün gün) yoğunluk bölgesinde {bolunen(zy)}, eşit koridorlu bölgede {bolunen(v.ozet['I4'])}; "
          f"tek koridorluk koli payı {yd(yuzde(zy['tek_koridorlu_koli'], zy['koli_sayisi']))} ve {yd(yuzde(v.ozet['I4']['tek_koridorlu_koli'], v.ozet['I4']['koli_sayisi']))}, koli başına ortalama koridor "
          f"{s(zy['koli']['koridor']['ortalama'], 1)} ve {s(z4['koridor']['ortalama'], 1)}. Kaybın hepsinin bundan geldiği ayrıca ölçülmedi")
    alt("Ayırma süresi açık koliyle artarsa hangi K")
    a, b = v.izgara[v.K_artan], v.izgara[v.K]
    ta, tb, t3 = toplam(a, ayirma_sn=secim.artan_ayirma_sn(a)), toplam(b, ayirma_sn=secim.artan_ayirma_sn(b)), toplam(v.o["I3"])
    kt = sorted(v.k["kalibrasyon"]["K_artan_toplam"].values())
    print(f"  ayırma {s(sb.ARTAN_AYIRMA[0])} saniye + açık koli başına {s(sb.ARTAN_AYIRMA[1], 1)} saniye olsaydı kalibrasyon K = {s(v.K_artan)} seçerdi (ikinci K ile arası {s(kt[1] - kt[0], 1)} saat)")
    print(f"  manşet döneminde o varsayımla: K = {s(v.K_artan)} toplam {s(ta)} saat (ayırma {s(secim.artan_ayirma_sn(a), 1)} sn), K = {s(v.K)} toplam {s(tb)} saat (ayırma {s(secim.artan_ayirma_sn(b), 1)} sn); "
          f"İ3 (arama {s(sb.ARAMA_SN)} sn) {s(t3)} saat, K = {s(v.K_artan)} toplamından {iyd(yuzde(t3 - ta, ta))}, K = {s(v.K)} toplamından {iyd(yuzde(t3 - tb, tb))}")
    print(f"  ayırma sabit {s(sb.AYIRMA_SN)} saniyeyse K = {s(v.K_artan)} toplam {s(toplam(a))} saat: İ1'e göre {iyd(yuzde(toplam(a) - toplam(v.o['I1']), toplam(v.o['I1'])))}, İ0'a göre "
          f"{iyd(yuzde(toplam(a) - toplam(v.o['I0']), toplam(v.o['I0'])))}. Seçim, ayırma süresinin koli sayısıyla nasıl arttığına bağlıdır")


def koli_boyu(v: Veri) -> None:
    baslik("KOLİ BOYU")
    o = v.o
    print(f"  Büyük koli kontrol koludur, aday değildi. Yol 0; ayırma ve arama ek {s(sb.AYIRMA_SN)}'ar saniye, büyük kolide ürünü bulmanın uzaması sayılmadan (başabaşı aşağıda)")
    kol_tablosu(o, (*BUYUK, "I0_cok_buyuk"))
    print("  yalnız koliyi büyütmenin (Orta → Büyük) kazancı, kol kol:")
    tablo(["düzen", "Orta toplam", "Büyük toplam", "fark saat", "fark", "kapama", "yürüyüş", "ayırma (ek) sn", "arama (ek) sn", "başabaş, bulma sn"],
          [[ADLAR[a], s(toplam(x)), s(toplam(y)), isaretli(toplam(y) - toplam(x)), iyd(yuzde(toplam(y) - toplam(x), toplam(x))), isaretli(y.kapama_saat - x.kapama_saat), isaretli(y.yurume_saat - x.yurume_saat),
            s(sb.AYIRMA_SN) if KOLLAR[a].bolgeli else "0", s(sb.ARAMA_SN) if KOLLAR[a].acik else "0", s(bulma_basabas(y, x), 1)] for a, b in zip(MERDIVEN, BUYUK) for x, y in ((o[a], o[b]),)])
    f0, f1, f2 = (toplam(o[f"{a}_buyuk"]) - toplam(o[a]) for a in ("I0", "I1", "I2"))
    print(f"  koliyi büyütmek arabasız depoda {isaretli(f0)}, arabalı depoda {isaretli(f1)} (İ1), doğrudan rafa gidende {isaretli(f2)} saat; araba tek başına {isaretli(toplam(o['I1']) - toplam(o['I0']))} saat "
          f"(büyük kolide ürünü bulmanın uzaması sayılmadan)")
    alt("Büyük koli neden az yürütüyor (İ2, doğrudan rafa)")
    a, b, za, zb = o["I2"], o["I2_buyuk"], v.ozet["I2"], v.ozet["I2_buyuk"]
    tablo(["", "Orta", "Büyük"], [
        ["koli", s(a.koli), s(b.koli)], ["gidiş", s(a.tur), s(b.tur)], ["gidişte ortalama koli", s(a.koli / a.tur, 1), s(b.koli / b.tur, 1)], ["gidişte ortalama adet", s(a.adet / a.tur, 1), s(b.adet / b.tur, 1)],
        *([f"koli başına {soz}, ortalama", s(za["koli"][c]["ortalama"], 1), s(zb["koli"][c]["ortalama"], 1)] for soz, c in (("adet", "adet"), ("göz", "goz"), ("koridor", "koridor"))),
        ["koli başına yürünen metre", s(1000 * a.km / a.koli), s(1000 * b.km / b.koli)], ["adet başına yürünen metre", s(1000 * a.km / a.adet, 1), s(1000 * b.km / b.adet, 1)],
        ["koli kg medyan", s(a.kg_medyan, 1), s(b.kg_medyan, 1)], ["koli kg p95", s(a.kg_p95, 1), s(b.kg_p95, 1)], ["koli gideri TL, her koli yeni alınırsa", s(a.koli_tl), s(b.koli_tl)]])
    oran = {c: zb["koli"][c]["ortalama"] / za["koli"][c]["ortalama"] for c in ("adet", "koridor")}
    print(f"  büyük kolide adet {s(oran['adet'], 1)} katına, koridor {s(oran['koridor'], 1)} katına, koli başına metre {s(b.km / b.koli / (a.km / a.koli), 1)} katına çıkıyor; arabanın taşıdığı hacim değişmiyor, "
          "ama depo koli başına bir kez dolaşıldığından daha az kez dolaşılıyor")
    print(f"  kazancın kapamadan gelen kısmı {s(a.kapama_saat - b.kapama_saat)}, yürüyüşten gelen kısmı {s(a.yurume_saat - b.yurume_saat)} saat (bulmanın uzaması sayılmadan)")
    alt("Büyük kolinin sınırı: kolide ürünü bulmak")
    print("  motor kolinin içinde ürün aramayı saymaz; büyük kolide adet daha çoktur. Aşağıdaki saniyeler yalnız büyük kolinin adetlerine yazılan ek süredir, varsayım değil sınırdır")
    for yer in ("kal", "manset", "y2"):
        bulma_satirlari(v, yer)
    x = [(soz, v.k["bulma_basabas"][yer]["I4_buyuk"]) for soz, yer in (("kalibrasyon döneminde", "kal"), ("Lumoda yerleşiminde", "manset"), ("Depo Yerleşimi'nin dizilişinde", "y2"))]
    x = [(soz, y) for soz, y in x if y is not None]
    f = toplam(o["I4_buyuk"]) - toplam(o["I2_buyuk"])
    print(f"  büyük koliyle de ayırmak: İ4 Büyük koli, İ2 Büyük koli'den {isaretli(f)} saat [{kosul('I4_buyuk')}]"
          + (". Ayrılmış büyük kolide ürünü bulmak, ayrılmamış büyük kolidekinden adet başına " + ", ".join(f"{soz} {s(y, 1)}" for soz, y in x)
             + " saniye kısaysa ikisi eşitlenir: büyük koliyle ayırmanın boşuna olduğu söylenemez" if x else ""))
    for a, b, deg, soz in (("I4_buyuk", "I2_buyuk", "ayirma_sn", "masada ayırma"), ("I3_buyuk", "I2_buyuk", "arama_sn", "rafta arama")):
        print("  " + basabas_cumlesi(o, a, b, deg, soz))


def basabas_cumlesi(o: Mapping[str, Bilesen], a: str, b: str, degisken: str, soz: str) -> str:
    """`a` ek süreyi öder, `b` ödemez: eşitlik saniyesi ve iki yanında kimin az saatli olduğu."""
    x = basabas(o[a], o[b], degisken)
    if x is None:
        return f"{soz}, {KISA[a]} ile {KISA[b]}: {KISA[a]} ek süre sıfırken de geride"
    return f"{soz}, {KISA[a]} ile {KISA[b]}: adet başına ek {s(x, 1)} saniyede eşit; ondan kısaysa {KISA[a]}, uzunsa {KISA[b]} az saatli"


CIFTLER = (("I4", "I2", "ayirma_sn", "masada ayırma"), ("I4", "I1", "ayirma_sn", "masada ayırma"), ("I4", "I0", "ayirma_sn", "masada ayırma"), ("I4", "I2_buyuk", "ayirma_sn", "masada ayırma"),
           ("I3", "I2", "arama_sn", "rafta arama"), ("I3", "I1", "arama_sn", "rafta arama"), ("I3", "I0", "arama_sn", "rafta arama"), ("I3", "I2_buyuk", "arama_sn", "rafta arama"))


def basabaslar(o: Mapping[str, Bilesen]) -> None:
    for a, b, deg, soz in CIFTLER:
        print("  " + basabas_cumlesi(o, a, b, deg, soz) + (" (kolide bulmanın uzaması sayılmadan)" if b == "I2_buyuk" else ""))
    esit = [(r, basabas(o["I4"], o["I3"], "ayirma_sn", arama_sn=float(r))) for r in (5, 10, 15)]
    print("  İ4 ile İ3 arası: " + "; ".join(f"rafta arama ek {s(r)} saniyeyse masada ayırma ek " + (f"{s(x, 1)} saniyeden kısayken İ4, uzunken İ3 az saatli" if x is not None else "ne olursa olsun İ3 az saatli") for r, x in esit))


def uclu(o: Mapping[str, Bilesen], ek: str, ayirma: float, arama: float) -> dict:
    """İki ek sürede İ2, İ3, İ4 (`ek`: koli boyunun son eki), yol 0. `ilk` en az saatlisi, eşitlikte önce gelen; `berabere`: ilk
    ikinin farkı `ilk`'in toplamının `BERABERE_PAY`'ından az. Farklar `ilk`'indir; İ1 hep Orta kolilidir."""
    t = {ad: toplam(o[ad + ek], ayirma_sn=float(ayirma), arama_sn=float(arama)) for ad in ADAYLAR}
    ilk, iki, _ = siralama(t)
    return {"toplam": t, "ilk": ilk, "ikinci": iki, "ara": t[iki] - t[ilk], "berabere": t[iki] - t[ilk] < sb.BERABERE_PAY * t[ilk] - 1e-9,
            "fark": {b: t[ilk] - toplam(o[b]) for b in ("I0", "I1")}}


def harita_tablosu(o: Mapping[str, Bilesen], sn: Sequence[int]) -> list[list[str]]:
    """Satır masada ayırma, sütun rafta arama: İ2, İ3, İ4'ten en az saatlisi, İ0'a / İ1'e göre yüzdesiyle; ilk ikisi berabereyse
    ikisinin adı."""
    def hucre(a: float, r: float) -> str:
        x = uclu(o, "", a, r)
        ad = f"berabere {KISA[x['ilk']]}, {KISA[x['ikinci']]}" if x["berabere"] else KISA[x["ilk"]]
        return f"{ad} " + " / ".join(iyd(yuzde(x["fark"][b], toplam(o[b]))) for b in ("I0", "I1"))
    return [[f"ayırma (ek) {s(a)} sn", *(hucre(a, r) for r in sn)] for a in sn]


def _buyuk_koli_sayisi(o: Mapping[str, Bilesen], sn: Sequence[int]) -> int:
    """`sn` × `sn` bileşimlerinin kaçında ayırmayan büyük koli, Orta kolili üçün en az saatlisinden de az saatlidir."""
    return sum(toplam(o["I2_buyuk"]) < min(uclu(o, "", a, r)["toplam"].values()) for a in sn for r in sn)


def iki_saniye(v: Veri) -> None:
    baslik("İKİ SANİYE")
    o = v.o
    print(f"  toplam iki ek süreye göre doğrusaldır. Adet başına bir ek saniye: masada ayırmada {s(o['I4'].ayirma_adet / 3600)}, rafta aramada {s(o['I3'].arama_adet / 3600)} saat")
    basabaslar(o)
    alt("Ayırmanın sınırı ve kısalttığı yürüyüş")
    print("  her satır aynı boy koliyi ayırmadan doğrudan rafa götürmeye (İ2) karşı; sınır, ek süre bundan uzunsa ayırmanın kazandırmadığı saniyedir. Büyük kolide ürünü bulmanın uzaması iki yanda da sayılmaz")
    tablo(["yerleşim", "koli", "iş", "kısalan yürüyüş, adet başına sn", "artan kapama, saat", "sınır, ek sn"],
          [[YER_ADI[yer], koli, soz, s(adet_sn(b.yurume_saat - x.yurume_saat, x), 1), isaretli(x.kapama_saat - b.kapama_saat), s(basabas(x, b, deg), 1)]
           for yer in ("manset", "y2") for koli, ek in DEMO_KOLI.items() for ad, deg, soz in (("I4", "ayirma_sn", "masada ayırma"), ("I3", "arama_sn", "rafta arama"))
           for x, b in ((v.yer[yer][ad + ek], v.yer[yer]["I2" + ek]),)])
    alt("İki sürenin haritası")
    print(f"  harita: her iki sürede İ2, İ3, İ4'ten en az saatlisi, İ0'a göre / İ1'e göre yüzdesi (yol 0). berabere: ilk ikinin farkı toplamın %{s(100 * sb.BERABERE_PAY)}'sinden az; ikisinin adı yazılır, yüzde "
          "az saatli olanındır")
    tablo(["en az saatli (üçünden)", *(f"arama (ek) {s(r)} sn" for r in HARITA_SN)], harita_tablosu(o, HARITA_SN))
    print(f"  İ2 Büyük koli ({s(toplam(o['I2_buyuk']))} saat, dolu kolide ürünü bulmanın uzaması sayılmadan) {s(len(HARITA_SN) ** 2)} hücrenin {s(_buyuk_koli_sayisi(o, HARITA_SN))} tanesinde, adı yazılandan az saatli")


def duyarlilik(v: Veri) -> None:
    baslik("DUYARLILIK")
    print("  her satır manşet varsayımından tek şeyi değiştirir; K ve kollar aynı kalır, seçim değişmez. Son satır dışında göz durağının süresi sıfırdır")
    d = {"manşet varsayımı": {ad: toplam(v.o[ad]) for ad in MERDIVEN}} | v.k["duyarliliklar"]
    satir, siralar = [], []
    for ad, t in d.items():
        sira = siralama({a: t[a] for a in ADAYLAR})
        siralar.append(sira)
        ayir = secim.artan_ayirma_sn(v.o["I4"]) if ad == "artan ayırma" else sb.AYIRMA_SN
        satir.append([ad, s(ayir, 1), s(sb.ARAMA_SN, 1), *(s(t[a]) for a in MERDIVEN), ", ".join(KISA[a] for a in sira), yd(yuzde(t[sira[1]] - t[sira[0]], t[sira[0]])),
                      *(iyd(yuzde(t[sira[0]] - t[b], t[b])) for b in ("I0", "I1"))])
    tablo(["", "ayırma (ek) sn", "arama (ek) sn", *(KISA[a] for a in MERDIVEN), "sıra", "ilk ikinin farkı", "ilkinin İ0'a göre", "ilkinin İ1'e göre"], satir)
    degisen = [ad for ad, x in zip(d, siralar) if x != siralar[0]]
    print("  sırayı bozan duyarlılık: " + (", ".join(degisen) or "yok"))
    print(f"  kapama {s(sb.KAPAMA_DOGRUDAN_SN)} sn yalnız masadan doğrudan rafa giden koliye uygulanır (bant ve rezerv etiketi gerekmez); İ0 ve İ1 değişmez")


def yerlesim(v: Veri) -> None:
    baslik("YERLEŞİM")
    a, b = v.o, v.y2
    print(f"  aynı kollar ve aynı K = {s(v.K)}, Depo Yerleşimi dizisinin sezon başında dizen önerisiyle (çok istenen ürün yakın ve alçak göze); manşet penceresi, yol 0, ayırma ve arama ek {s(sb.AYIRMA_SN)}'ar saniye")
    kol_tablosu(b, (*MERDIVEN, *BUYUK))
    t = {ad: toplam(x) for ad, x in b.items()}
    mer = siralama({ad: t[ad] for ad in secim.KOL_ADAYLARI})
    lum = siralama({ad: toplam(a[ad]) for ad in secim.KOL_ADAYLARI})
    print("  sıra, toplam saati az olandan: " + ", ".join(f"{ADLAR[ad]} {s(t[ad])}" for ad in mer) + "; Lumoda'nın yerleşiminde " + ", ".join(KISA[ad] for ad in lum) + (": sıra değişiyor" if mer != lum else ": sıra aynı"))
    for ad in ("I3", "I4"):
        f = t[ad] - t["I1"]
        print(f"  {ADLAR[ad]} orada yalnız arabadan (İ1) {isaretli(f)} saat ({iyd(yuzde(f, t['I1']))}), İ0'dan {isaretli(t[ad] - t['I0'])} saat ({iyd(yuzde(t[ad] - t['I0'], t['I0']))}): "
              + ("arabanın gerisinde kalıyor" if f > 0 else "arabanın önünde") + f" [{kosul(ad)}]")
    tum = siralama(t)
    print(f"  büyük kolilerle birlikte en az saatli: {ADLAR[tum[0]]} {s(t[tum[0]])} saat, ikinci {ADLAR[tum[1]]} {s(t[tum[1]])}; {iki_taban(b, tum[0])}")
    bulma_satirlari(v, "y2")
    alt("Neden: orada yürüyüşten kazanılacak az")
    for ad, soz in (("I3", "rafta arama"), ("I4", "masada ayırma")):
        k1, k2 = (x["I2"].yurume_saat - x[ad].yurume_saat for x in (a, b))
        print(f"  {soz} yürüyüşü Lumoda'nın yerleşiminde {s(a['I2'].yurume_saat)} saatten {s(a[ad].yurume_saat)} saate indiriyor ({s(k1)} saat), bu dizilişte {s(b['I2'].yurume_saat)} saatten {s(b[ad].yurume_saat)} saate "
              f"({s(k2)} saat); ödenen ek süre iki yerde de {s(sum(ek_saat(b[ad])))} saat")
    k = v.y2_k
    acik = t["I4"] - t["I2"]
    print(f"  İ4'ün burada geride kalması yalnız sabit tutulan K'dan değil: {s(sb.K_Y2)} bölgeyle (buradaki dolu koridor sayısı) toplam {s(toplam(k))} saat, K = {s(v.K)} ile {s(t['I4'])}; İ2'nin gerisi {s(acik)} saatten "
          f"{s(toplam(k) - t['I2'])} saate iniyor, farkın {yd(yuzde(t['I4'] - toplam(k), acik))} kadarı. {s(sb.K_Y2)} bölge de İ1'den {isaretli(toplam(k) - t['I1'])} saat [{kosul('I4')}]"
          if toplam(k) > t["I2"] else f"  İ4 {s(sb.K_Y2)} bölgeyle {s(toplam(k))} saat, İ2'nin önüne geçiyor: sıra K'ya bağlı [{kosul('I4')}]")
    alt("Bu dizilişte başabaşlar")
    basabaslar(b)
    alt("Yalnız yerleşimin iade saatine etkisi")
    tablo(["kol", "Lumoda yerleşimi", "bu diziliş", "fark saat", "fark", "ayırma (ek) sn", "arama (ek) sn"],
          [[ADLAR[ad], s(toplam(a[ad])), s(t[ad]), isaretli(t[ad] - toplam(a[ad])), iyd(yuzde(t[ad] - toplam(a[ad]), toplam(a[ad]))), s(sb.AYIRMA_SN) if KOLLAR[ad].bolgeli else "0", s(sb.ARAMA_SN) if KOLLAR[ad].acik else "0"]
           for ad in (*MERDIVEN, *BUYUK)])
    print(f"  Lumoda'nın kendi iade kuralı (İ0) yalnız yerleşim değişince {isaretli(t['I0'] - toplam(a['I0']))} saat ({iyd(yuzde(t['I0'] - toplam(a['I0']), toplam(a['I0'])))}). Depo Yerleşimi dizisinin yayımlanan sonucu iadeyi saymaz, değişmez")


def _parti_adi(p) -> str:
    return SAAT_ADI.get(str(p), str(p))


def sahne(v: Veri) -> None:
    baslik("SAHNE")
    d, m = v.sahne, v.sahne["medyan"]
    print("  kural, sonuçlara bakmadan: doluluğu bütün Lumoda kolilerinin medyanının üstünde olanlardan, rafa dağıtım yürüyüşü bütün kolilerin medyanına en yakın olan (eşitlikte ilki)")
    print(f"  medyanlar: doluluk {yd(100 * m['doluluk'])}, rafa dağıtım {s(m['dagitim_m'], 1)} metre; {s(d['koli'])} koliden {s(d['aday'])} tanesi medyandan dolu")
    print(f"  koli: {d['tarih']}, o günün {s(d['koli_no'] + 1)}. kolisi, {_parti_adi(d['parti'])} partisinde kapandı; {yd(100 * d['doluluk'])} dolu, {s(d['kg'], 1)} kg, {s(d['adet'])} adet, {s(d['urun'])} ayrı ürün")
    print("  içindekiler: " + ", ".join(f"{s(n)} {ad}" for ad, n in d["kategori"].items()))
    print("  adetlerin geldiği parti: " + ", ".join(f"{_parti_adi(p)} {s(n)} adet" for p, n in d["partiler"].items()))
    print(f"  masadan rezervdeki {d['rezerv']} gözüne gidip gelme {s(d['masa_rezerv_m'], 1)} metre; oradan raflara {s(d['dagitim_m'], 1)} metre: {s(d['goz'])} ayrı göz, {s(d['koridor'])} koridor "
          f"(sırasıyla {', '.join(map(str, d['koridor_sirasi']))})")
    print(f"  toplam {s(d['m'], 1)} metre, {s(d['dk'], 1)} dakika yürüyüş; adet başına {s(d['m'] / d['adet'], 1)} metre. Koliye giren en uzak ürünün gözü masadan {s(d['masa_en_uzak_m'], 1)} metre")
    print(f"  o gün Lumoda {s(d['gun']['adet'])} adedi {s(d['gun']['koli'])} koliyle, {s(d['gun']['m'])} metre yürüyerek yerine koyuyor; bu partide kapanan {s(d['parti_i0']['koli'])} koli {s(d['parti_i0']['m'])} metre")
    alt("Sahnenin dönemdeki yeri")
    y = d["yer"]
    satir = [("o günün adedi", "günlerin medyanı", "gun_adet", 0), ("o gün koli başına metre", "bütün kolilerin ortalaması", "gun_koli_m", 0), ("kolinin masa–rezerv yürüyüşü, metre", "kolilerin medyanı", "masa_rezerv_m", 1),
             ("kolinin bütün yürüyüşü, metre", "kolilerin medyanı", "koli_m", 1), ("partinin adedi", "partilerin medyanı", "parti_adet", 0)]
    tablo(["ölçü", "sahne", "dönem", "dönemin sayısı", "eşit ya da küçük olanların payı"], [[ad, s(y[a]["deger"], h), s(y[a]["donem"], h), soz, yd(100 * y[a]["pay"])] for ad, soz, a, h in satir])
    sakin = y["gun_adet"]["pay"] <= SAKIN_PAY + 1e-9
    print(f"  dönemin günlerinin {yd(100 * y['gun_adet']['pay'])} kadarında iade bu kadar ya da daha az. Koli kuralla seçildi, değiştirilmedi"
          + (f". Dönemin en sakin %{s(100 * SAKIN_PAY)} kadarı içinde, yani sakin bir gün: aşağıdaki partinin yüzdeleri dönemi temsil etmez" if sakin else ""))
    alt("Aynı kargo partisi, arabayla")
    print(f"  partide {s(d['parti_satir'])} iade satırı, {s(d['parti_adet'])} adet; Lumoda'da bu partide kapanan {s(d['parti_i0']['koli'])} koli {s(d['parti_i0']['adet'])} adet taşıyor (sayılar bu yüzden tam aynı değil). "
          f"Tabloda yürüyüş, kapama ve ek süre ayrı sütunlardadır, son sütun hepsinin toplamıdır; ek süre adet başına ek {s(sb.AYIRMA_SN)} saniyeyle (tek kolilik arabada arama sayılmaz). Tablonun altında gidiş gidiş yazılan dakikalar yalnız yürüyüştür")
    satir = []
    for ad, x in d["kollar"].items():
        ayir = x["adet"] * sb.AYIRMA_SN / 60 if KOLLAR[ad].bolgeli else 0.0
        ara = sum(t["adet"] for t in x["turlar"] if t["koli"] > 1) * sb.ARAMA_SN / 60 if KOLLAR[ad].acik else 0.0
        kapama = x["koli"] * ls.KOLI_KAPAMA_SN / 60
        satir.append([ADLAR[ad], s(x["koli"]), s(x["tur"]), s(x["durak"]), s(x["m"], 1), s(x["dk"], 1), s(kapama, 1), s(ayir, 1), s(ara, 1), s(x["dk"] + kapama + ayir + ara, 1)])
    tablo(["kol", "koli", "gidiş", "göz durağı", "metre", "yürüyüş dk", "kapama dk", "ayırma (ek) dk", "arama (ek) dk", "ayıklama hariç dk"], satir)
    for ad, x in d["kollar"].items():
        print(f"  {ADLAR[ad]}, gidiş gidiş: " + "; ".join(f"{s(t['koli'])} koli, {s(t['adet'])} adet, {s(t['goz'])} göz, {s(t['m'], 1)} metre, {s(t['dk'], 1)} dakika" for t in x["turlar"]))


def demo_sonuclari(v: Veri) -> list[dict]:
    """Sitedeki demonun bileşimleri (koli boyu, ayırma ve arama saniyesi): `uclu` ve `kol`, en az saatlinin koşudaki adı."""
    return [{"koli": koli, "ayirma_sn": a, "arama_sn": r, "kol": x["ilk"] + ek, **x} for koli, ek in DEMO_KOLI.items() for a in DEMO_SN for r in DEMO_SN for x in (uclu(v.o, ek, a, r),)]


def demo(v: Veri) -> None:
    baslik("DEMO")
    print(f"  İ2, İ3, İ4'ün manşet dönemi ({s(v.k['pencere']['gun'])} gün, {s(v.kesif['adet'])} adet iade) toplam saati, yol 0, koli boyunun ve iki ek sürenin demodaki değerlerinde; İ4'te K = {s(v.K)}")
    print(f"  berabere: ilk ikinin farkı toplamın %{s(100 * sb.BERABERE_PAY)}'sinden az; o satırda sıra ilan edilmez. Farklar az saatli olanındır: Lumoda (İ0) {s(toplam(v.o['I0']))} saat, dolu araba (İ1, Orta koli) {s(toplam(v.o['I1']))} saat")
    tablo(["koli", "ayırma (ek) sn", "arama (ek) sn", *(KISA[ad] for ad in ADAYLAR), "en az saatli (üçünden)", "ikinciyle arası saat", "hüküm", "İ0'a göre saat", "İ1'e göre saat"],
          [[x["koli"], s(x["ayirma_sn"]), s(x["arama_sn"]), *(s(x["toplam"][ad]) for ad in ADAYLAR), KISA[x["ilk"]], s(x["ara"]), "berabere" if x["berabere"] else "—",
            *(isaretli(x["fark"][b]) for b in ("I0", "I1"))] for x in demo_sonuclari(v)])
    print(f"  İ2 Büyük koli ({s(toplam(v.o['I2_buyuk']))} saat, dolu kolide ürünü bulmanın uzaması sayılmadan) Orta kolili {s(len(DEMO_SN) ** 2)} satırın {s(_buyuk_koli_sayisi(v.o, DEMO_SN))} tanesinde, adı yazılandan az saatli")
    print(f"  Büyük kolide ürünü bulmanın uzaması sayılmaz: İ2'nin Büyük koliyle üstünlüğü, bulmak adet başına İ2'nin Orta kolisine karşı {s(v.k['bulma_basabas']['manset']['I2'], 1)}, ek {s(sb.AYIRMA_SN)} saniyeyle "
          f"masada ayıran Orta koliye (İ4) karşı {s(v.k['bulma_basabas']['manset']['I4'], 1)} saniye uzarsa biter")
    alt("Demonun örnek partisi")
    d = v.k["hikaye"]["demo"]
    print("  kural, düzenlerin sonucu karşılaştırılmadan: altı düzende de (İ2, İ3, İ4; Orta ve Büyük koli) ilk arabası tam dolu olan partilerden, İ2'nin (Orta) ilk araba turu bu partilerin medyanına en yakın olan (eşitlikte ilki)")
    print(f"  {s(d['parti_sayisi'])} partiden {s(d['aday'])} tanesinin ilk arabası altı düzende de dolu; İ2'nin ilk turunun bu partilerdeki medyanı {s(d['medyan_m'], 1)} metre")
    print(f"  parti: {d['tarih']}, {_parti_adi(d['parti'])}; {s(d['satir'])} iade satırı, {s(d['adet'])} adet. Aşağıdaki dakikalar yalnız yürüyüştür; kapama ve ek süre içinde değildir")
    tablo(["ilk araba", "koli", "adet", "göz", "metre", "yürüyüş dk", "partide araba", "partide metre", "partide yürüyüş dk"],
          [[ADLAR[ad], *(s(x["ilk"][a]) for a in ("koli", "adet", "goz")), s(x["ilk"]["m"], 1), s(x["ilk"]["dk"], 1), s(x["parti"]["tur"]), s(x["parti"]["m"], 1), s(x["parti"]["dk"], 1)]
           for ad, x in d["kollar"].items()])


def sinirlar(v: Veri) -> None:
    baslik("SINIRLAR")
    o = v.o
    kor = {int(k): n for k, n in v.kesif["dolu_koridor"].items()}
    cok = max(kor, key=kor.get)
    for x in (f"ayırma ve arama adet başına ek {s(sb.AYIRMA_SN)}'ar saniye varsayımdır; ayırmanın İ2'ye karşı başabaşı {s(basabas(o['I4'], o['I2'], 'ayirma_sn'), 1)}, aramanınki {s(basabas(o['I3'], o['I2'], 'arama_sn'), 1)} "
              "saniyedir, yani varsayıma çok yakın: \"ayırın\" genel bir öneri olamaz",
              f"sıra bu depoya bağlıdır: {s(sum(kor.values()))} günün {s(kor[cok])} tanesinde mal {s(cok)} koridorda duruyor (en az {s(min(kor))}, en çok {s(max(kor))}) ve ayrılmamış Orta koli zaten ortalama "
              f"{s(v.ozet['I2']['koli']['koridor']['ortalama'], 1)} koridora gidiyor. Çok daha fazla koridorlu bir depoda büyük kolinin payı küçülebilir, ayırmanın sınırı yükselebilir; bu ölçülmedi",
              "Lumoda'nın koliyi tek tek taşıması motorun kuralıdır; arabası olan depo için kazanç İ1'den sayılır",
              f"ayıklama ve koliye koyma toplamın {yd(yuzde(o['I0'].isleme_saat, toplam(o['I0'])))} kadarıdır ve hiçbir düzen ona dokunmaz",
              "büyük kolide ürünü bulmanın uzaması ve ağır koliyle çalışmanın yorgunluğu sayılmaz; KOLİ BOYU sınırını verir",
              "Çok Büyük koli yalnız Lumoda'nın tek tek taşıyan kuralıyla ve manşet döneminde ölçüldü, arabayla ölçülmedi; ağırlığı yüzünden önerilmez",
              "rezervde bekleyen kolinin ne zaman dağıtıldığını motor bilmez: doğrudan rafa gitmenin malı daha erken satışa döndürmesi ölçülmedi",
              "iade masasında kuyruk, vardiya ve toplayıcılarla aynı koridorda karşılaşma sayılmaz",
              "göze yerleştirme ve gözü bulma süresi hiçbir kolda sayılmaz",
              "İ0 ve İ1'de raflara dağıtım rezerv gözünde başlar ve orada biter; işçinin bu yürüyüş için masadan rezervdeki göze gidip dönmesi sayılmaz (motorun kuralı). İ0 ve İ1'in saati bu yüzden biraz eksiktir",
              "kazanılan saat kendiliğinden para değildir: katmanda depo işçisinin ücreti yok, saat paraya çevrilmez",
              "kol, bölge sayısı ve manşet kalibrasyon döneminde seçildi; büyük koli bulgusu aday listesine sonradan eklenmedi"):
        print(f"  - {x}")


# ---------------------------------------------------------------------------
# Korunum
# ---------------------------------------------------------------------------


def _yakin(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


TOPLANAN = ("isleme_saat", "kapama_saat", "yurume_saat", "km", "adet", "arama_adet", "koli", "tur", "durak")


def denetimler(v: Veri) -> list[tuple[str, bool]]:
    k, o, kal = v.k, v.o, v.k["kalibrasyon"]
    hepsi = [*o.values(), *v.izgara.values()]
    ilk = o["I0"]
    berabere = secim.berabere(o)
    return [
        (f"İ0'ın toplamı yayımlanan kaydınkidir: {s(k['yayimlanan']['yayimlanan'], 1) if k['yayimlanan'] else '—'} saat",
         k["yayimlanan"] is None or (_yakin(toplam(ilk), k["yayimlanan"]["yayimlanan"]) and _yakin(toplam(ilk), k["yayimlanan"]["saat"]))),
        ("her kolda aynı iadeler ve aynı ayıklama saati var; ayıklama yolların 0. değeridir",
         all(x.adet == ilk.adet and _yakin(x.isleme_saat, ilk.isleme_saat) for x in (*hepsi, *v.y2.values(), v.y2_k)) and _yakin(v.isleme[0], ilk.isleme_saat)
         and v.kesif["adet"] == ilk.adet and all(x.adet == v.kal["I0"].adet for x in v.kal.values())),
        ("koşucunun toplamları bileşenlerden yeniden çıkar", all(_yakin(k["toplam"][ad], x) for ad, x in v.fiyatli.items()) and set(k["toplam"]) == set(v.fiyatli)),
        ("yıllar ve haftalar pencereye toplanır, her kolda",
         all(_yakin(sum(x[a] for x in d.values()), getattr(y, a)) for y in o.values() for d in (y.yillik, y.haftalik) for a in TOPLANAN)),
        ("tam haftalar pencereden yeniden bulunur", k["pencere"]["tam_haftalar"] == kosucu.tam_haftalar((k["pencere"]["bas"], k["pencere"]["bit"]))),
        ("K ve manşet kolu kalibrasyondan kuralla yeniden bulunur; büyük koli seçime girmez",
         v.K == secim.k_sec({K: toplam(x) for K, x in v.kal_izgara.items()}) and v.kol == secim.kol_sec({ad: toplam(v.kal[ad]) for ad in MERDIVEN})
         and v.K_artan == secim.k_sec({K: toplam(x, ayirma_sn=secim.artan_ayirma_sn(x)) for K, x in v.kal_izgara.items()}) and set(kal["toplam"]) == set(MERDIVEN)),
        ("İ4, bölge sayısı tablosunun seçilen K'sıdır", o["I4"] == v.izgara[v.K]),
        ("İ0 ile İ1'in, İ2 ile İ3'ün kolileri aynı sayıdadır; doğrudan rafa giden hiçbir partiyi beklemez",
         o["I0"].koli == o["I1"].koli and o["I2"].koli == o["I3"].koli and not any(o[ad].bekleyen_adet for ad in o if KOLLAR[ad].kapanis == "parti")),
        ("berabere hükmü yeniden bulunur", (k["berabere"]["berabere"], k["berabere"]["nedenler"]) == (berabere[0], berabere[1])),
        ("büyük kolinin başabaş saniyeleri yeniden bulunur",
         all((x is None and y is None) or _yakin(x, y) for yer, d in k["bulma_basabas"].items() for ad, x in d.items() for y in (bulma_basabas(v.yer[yer]["I2_buyuk"], v.yer[yer][ad]),))),
        ("koli ve gidiş özetleri ölçülen kolların koli, gidiş, adet ve kilometresidir",
         all((z["koli_sayisi"], z["tur_sayisi"], z["adet"]) == (o[ad].koli, o[ad].tur, o[ad].adet) and _yakin(z["km"], o[ad].km) for ad, z in v.ozet.items()) and set(v.ozet) == set(hikaye.OZET_KOLLARI)),
        ("sahnedeki partinin turları bütün partinin adedini taşır; koli yürüyüşü iki parçasına toplanır",
         all(x["adet"] == v.sahne["parti_adet"] and _yakin(x["m"], sum(t["m"] for t in x["turlar"])) for x in v.sahne["kollar"].values())
         and abs(v.sahne["m"] - v.sahne["masa_rezerv_m"] - v.sahne["dagitim_m"]) < 1e-5 and sum(v.sahne["kategori"].values()) == v.sahne["adet"]),
    ]


def korunum(v: Veri) -> None:
    baslik("KORUNUM")
    sonuc = denetimler(v)
    if bozuk := [ad for ad, tamam in sonuc if not tamam]:
        raise AssertionError("korunum bozuldu:\n  " + "\n  ".join(bozuk))
    for ad, _ in sonuc:
        print(f"  tuttu: {ad}")
    print("  koşu sırasında sınandı: her iade tam bir kez kolilenir, hiçbir koli hacim ve kilo sınırını aşmaz, tek kolilik turun yürüyüşü motorunkidir (tutmasaydı koşu dururdu)")


BOLUMLER = (kesif, lumoda, varsayimlar, kalibrasyon, ana_tablo, manset, yollar, yillar, haftalar, basamaklar, kontroller, bolge_sayisi, koli_boyu, iki_saniye, duyarlilik, yerlesim, sahne, demo,
            sinirlar, korunum)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rapor.py", description=__doc__.split("\n")[0])
    p.add_argument("--kosu", type=Path, default=KOSU)
    a = p.parse_args(argv)
    tampon = io.StringIO()
    try:
        with contextlib.redirect_stdout(tampon):
            v = oku(a.kosu)
            for bolum in BOLUMLER:
                bolum(v)
    except AssertionError as e:
        print(e, file=sys.stderr)
        return 1
    except (Eksik, KeyError, TypeError, ValueError, IndexError) as e:
        print(f"Eksik: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    sys.stdout.write(tampon.getvalue().lstrip("\n"))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())

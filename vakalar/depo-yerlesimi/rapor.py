"""Depo Yerleşimi dizisinin (6 yazı) yayımlanacak BÜTÜN sayıları buradan basılır.

    cd vakalar/depo-yerlesimi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yerlesim_opt.kosucu arama kalibre manset olc
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt

Yazıya yeni bir sayı girmeden önce buraya eklenir; `sayi_denetimi.py` yazılardaki her sayıyı `cikti/rapor.txt`'te arar.
Girdi yalnız `cikti/kosu.json` ve `cikti/demo.json`'dur (`kosucu.blok_olc`): bu dosya veriyi okumaz, kol koşmaz. Dosyalar
yoksa, başka kodla ya da veriyle yazılmışsa ya da korunum düşerse stdout'a tek satır gitmez, mesaj stderr'e, çıkış 1.

Tanımlar:
- **T** tek tek toplama (Lumoda'nın bugünkü kuralı), **D** dolu araba. Her sayı birinin içindedir; kazançları hiçbir satırda
  toplanmaz. HANGİSİ ÖNCE bölümü ikisini yalnız aynı tabandan (T, Lumoda yerleşimi) ölçülen ayrı durumlar olarak verir.
- **Toplam saat**: toplama saati (motorun toplayıcı saati) + taşıma saati. Kazanç yazan her satır ve tablo taşımayı da yazar.
- **Yol medyanı**: yazıların sayısı. Yol 0 yayımlanan dünyadır.
- **Fark**: kolun değeri eksi aynı yöntemin aynı yoldaki Lumoda yerleşimininki; yol başına eşlenir, sonra medyanı alınır. Bu
  yüzden medyanların farkına ve parçaların medyanlarının toplamına tam eşit olmayabilir. Eksi, kazançtır.
- **Koşul**: beş yolun her birinde geç mağaza emri ve geç online sipariş, ayrı ayrı, Lumoda'nınkini aşmaz.
- **Manşet**: koşulu geçen Y1–Y5'ten medyan toplam saati en az olan, yöntem başına ayrı. Karşılaştırma kolları aday değildir.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import statistics
import sys
from collections.abc import Callable, Mapping
from decimal import ROUND_HALF_UP, Decimal
from functools import cached_property
from pathlib import Path

import pandas as pd
from perakende_veri.lojistik import gizli
from perakende_veri.lojistik import sabitler as ls

from toplama_opt.olcu import Kosul
from toplama_opt.sabitler import AYIRMA_SN, EN_COK_SIPARIS
from yerlesim_opt import hikaye, kosucu, olcu, tasima
from yerlesim_opt import kalibrasyon as kalibrasyon_kurali
from yerlesim_opt import sabitler as sb

KOSU = Path(__file__).resolve().parent / "cikti" / "kosu.json"
MERDIVEN, KARSILASTIRMA = sb.KOL_SIRASI, sb.KARSILASTIRMA
KOLLAR = MERDIVEN + KARSILASTIRMA
ADLAR = {"Y0": "Y0 Lumoda", "Y1": "Y1 Yakın", "Y2": "Y2 Yakın ve alçak", "Y3": "Y3 Değeni taşı", "Y4": "Y4 Arada da taşı",
         "Y5": "Y5 Birlikte", "tasimasiz": "Taşımasız Lumoda", "yalniz_seviye": "Yalnız seviye", "bilen": "Bilen",
         kosucu.SINIRSIZ: "Y5, takas sınırı yok"}
YONTEM = {"T": "T, tek tek toplama", "D": "D, dolu araba"}
SAAT, IS = "toplayici_saat", "sikisiksiz_saat"
GEC_M, GEC_O = "kesimi_kacan_magaza", "kesimi_kacan_online"
BULUNMA = {0: "da", 1: "de", 2: "de", 3: "te", 4: "te"}  # yol numarasının eki
YOL_SAYISI = dict(enumerate(("hiçbir", "bir", "iki", "üç", "dört", "beş")))
GUN_ADI = ("pazartesi", "salı", "çarşamba", "perşembe", "cuma", "cumartesi", "pazar")
DOLUM_ESIGI = 5  # %, spec §7
Alan = str | Callable[[Mapping], float]


class Eksik(Exception):
    """Raporun dayandığı girdi yok ya da eski (stderr, çıkış 1)."""


# ---------------------------------------------------------------------------
# Biçim (yan vakanın raporunun kuralları)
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


def tarih(kimlik: str) -> str:
    k = str(kimlik).replace("-", "")
    return f"{k[:4]}-{k[4:6]}-{k[6:]}"


def baslik(metin: str) -> None:
    print(f"\n=== {metin} ===")


def alt(metin: str) -> None:
    print(f"\n--- {metin} ---")


def tablo(basliklar: list[str], satirlar: list[list[str]]) -> None:
    gen = [max(map(len, sutun)) for sutun in zip(basliklar, *satirlar, strict=True)]
    for r in (basliklar, *satirlar):
        print("  " + "  ".join(c.ljust(g) for c, g in zip(r, gen)).rstrip())


# ---------------------------------------------------------------------------
# Hesaplar (yalnız kosu.json'dan)
# ---------------------------------------------------------------------------


orta = olcu.medyan


def sikisiklik(k: Mapping) -> float:
    return k[SAAT] - k[IS]


PARCALAR: tuple[tuple[str, Alan], ...] = (("yürüme", "yurume_saat"), ("arama ve alma", "arama_alma_saat"), ("ayırma", "ayirma_saat"),
                                          ("sıkışıklık", sikisiklik))


class Olcum:
    """Bir kolun bir yöntemle ölçümü (bütün pencere ya da bir yıl)."""

    def __init__(self, x: Mapping, yil: str | None = None):
        def yollar(d):
            return {int(y): o for y, o in d.items()}
        k = x if yil is None else x["yillar"][yil]
        geceler, karar = olcu.gece_tablosu(x["geceler"]), x["karar"]
        if yil is not None:
            geceler = geceler[geceler.tarih.dt.year == int(yil)].reset_index(drop=True)
            karar = [o for o in karar if o["tarih"][:4] == yil]
        self.x, self.sonuc = x, olcu.Sonuc(yollar(k["kirilim"]), yollar(k["calisma"]), geceler, karar, x["ozet"])

    @property
    def geceler(self) -> pd.DataFrame:
        return self.sonuc.geceler

    @cached_property
    def tasima(self) -> float:
        return tasima.saat(self.geceler)

    def toplam(self, dk: float = sb.TASIMA_DK) -> dict[int, float]:
        return olcu.toplamlar(self.sonuc, dk)

    def al(self, alan: Alan) -> dict[int, float]:
        """Yol başına kırılım alanı ya da ondan hesap."""
        return {y: k[alan] if isinstance(alan, str) else alan(k) for y, k in self.sonuc.kirilim.items()}

    def med(self, alan: Alan) -> float:
        return orta(self.al(alan))

    def calisma(self, alan: str) -> dict[int, float]:
        return {y: c[alan] for y, c in self.sonuc.calisma.items()}


def alan_farki(o: Olcum, taban: Olcum, alan: Alan) -> float:
    return orta(olcu.fark(o.al(alan), taban.al(alan)))


def saat_farki(o: Olcum, taban: Olcum, dk: float = sb.TASIMA_DK) -> dict[int, float]:
    return olcu.fark(o.toplam(dk), taban.toplam(dk))


def oran(pay: Mapping[int, float], payda: Mapping[int, float]) -> float:
    """Yol başına yüzde payın medyanı; paydası sıfır olan yol varsa NaN."""
    return statistics.median(100 * pay[y] / payda[y] for y in payda) if all(payda.values()) else float("nan")


def kosulu(o: Olcum, y0: Olcum) -> Kosul:
    return olcu.kosul(o.sonuc.kirilim, y0.sonuc.kirilim)


def kosul_metni(k: Kosul) -> str:
    if k.gecti:
        return "koşul beş yolda da tutuyor"
    asim = [f"geç {ad} aşımı " + ", ".join(f"yol {y}'{BULUNMA[y]} +{s(n)}" for y, n in a.items())
            for ad, a in (("mağaza", k.asim_magaza), ("online", k.asim_online)) if a]
    return f"koşul {k.tutan_yol}/{len(sb.YOLLAR)} yolda tutuyor; " + "; ".join(asim)


def yon(f: Mapping[int, float]) -> str:
    """Farkın yollardaki işareti."""
    eksi, arti = sum(x < 0 for x in f.values()), sum(x > 0 for x in f.values())
    if max(eksi, arti) == len(f):
        return f"{YOL_SAYISI.get(len(f), s(len(f)))} yolda da {'eksi (kazanç)' if eksi else 'artı (kayıp)'}"
    return f"işareti yola göre değişiyor: {eksi} yolda eksi, {arti} yolda artı"


def fark_metni(o: Olcum, taban: Olcum, yuzde_taban: Olcum | None = None) -> str:
    """Kazancın tek yazımı: toplam saat farkı ve yüzdesi (`yuzde_taban` verilmezse `taban`ın toplamına), toplama ve taşıma."""
    f = saat_farki(o, taban)
    return (f"{isaretli(orta(f))} saat ({iyd(oran(f, (yuzde_taban or taban).toplam()))}); toplama {isaretli(alan_farki(o, taban, SAAT))}, "
            f"taşıma {isaretli(o.tasima - taban.tasima)}")


def yol_yol(f: Mapping[int, float]) -> str:
    return ", ".join(f"yol {y} {isaretli(x)}" for y, x in f.items())


def parca_metni(o: Olcum, taban: Olcum) -> str:
    return ", ".join(f"{ad} {isaretli(alan_farki(o, taban, a))}" for ad, a in PARCALAR)


class Veri:
    def __init__(self, k: dict, demo: dict):
        self.k, self.demo = k, demo
        self.yillar = sorted(k["kollar"]["T"]["Y0"]["yillar"])
        self.o = {y: {ad: Olcum(k["kollar"][y][ad]) for ad in KOLLAR} for y in sb.YONTEMLER}
        self.yil = {(y, yil): {ad: Olcum(k["kollar"][y][ad], yil) for ad in KOLLAR} for y in sb.YONTEMLER for yil in self.yillar}
        self.kosul = {y: {ad: kosulu(x[ad], x["Y0"]) for ad in KOLLAR} for y, x in self.o.items()}
        self.kol, self.gecen = {}, {}
        for y, x in self.o.items():
            self.kol[y], self.gecen[y] = olcu.manset_kolu({ad: a.sonuc for ad, a in x.items()})
        self.anlatilan = {y: kol or "Y4" for y, kol in self.kol.items()}  # manşet yoksa paylar ve duyarlılık Y4'ü anlatır
        self.gun = k["pencere"]["manset"]["gun"]


def oku(yol: Path) -> Veri:
    demo_yolu = yol.with_name("demo.json")
    for y in (yol, demo_yolu):
        if not y.exists():
            raise Eksik(f"{y} yok; önce: python -m yerlesim_opt.kosucu {' '.join(kosucu.BLOKLAR)}")
    k, d = (json.loads(y.read_text(encoding="utf-8")) for y in (yol, demo_yolu))
    kos = kosucu.Kosucu(yol.parent)
    eski = [ad for ad, x in kos.anahtarlar.items() if k["anahtarlar"].get(ad) != x]
    eski += [ad for ad, x in (("kosu", k), ("arama", k["arama"]), ("kalibrasyon", k["kalibrasyon"])) if x["anahtar"] != kos._json_anahtari(ad)]
    if d.get("anahtar") != k["anahtar"]:
        eski.append("demo")
    if eski:
        raise Eksik(f"{yol} eski: {', '.join(eski)} anahtarı bugünkünden farklı")
    return Veri(k, d)


def yontemler(v: Veri):
    """(yöntem, kolları, Y0) üçlüleri; her bölüm iki yöntemi ayrı başlıkta yazar."""
    for y in sb.YONTEMLER:
        alt(YONTEM[y])
        yield y, v.o[y], v.o[y]["Y0"]


# ---------------------------------------------------------------------------
# Bölümler
# ---------------------------------------------------------------------------


def kesif(v: Veri) -> None:
    baslik("KEŞİF")
    x, p, d = v.o["T"]["Y0"].sonuc.kirilim[0], v.k["pencere"]["manset"], v.k["depo"]
    online = 100 * x["satir_online"] / x["satir"]
    print(f"  manşet penceresi {sb.MANSET[0]} … {sb.MANSET[1]}, {s(p['gun'])} gün, {len(sb.YOLLAR)} yol; hiçbir ayar bu pencerede denenmedi")
    print(f"  pencerede {s(x['emir'])} emir ({s(x['emir_online'])} online sipariş, {s(x['emir_magaza'])} mağaza emri), {s(p['satir'])} toplama satırı; "
          f"günde {s(x['emir_online'] / p['gun'])} online sipariş, {s(p['satir'] / p['gun'])} satır")
    print(f"  toplama satırlarında online siparişlerin payı {yd(online)}, mağaza emirlerinin payı {yd(100 - online)}")
    print(f"  depoda {s(d['goz'])} toplama gözü: {s(d['koridor'])} koridor, koridorda {s(d['raf'])} raf, rafta {s(d['seviye'])} seviye, seviyede {s(d['seviyede_goz'])} göz; bir gözde bir ürün, bir ürün bir gözde")
    print(f"  kalibrasyon penceresi {sb.KAL[0]} … {sb.KAL[1]}, yalnız yol 0; geçmiş penceresi {sb.GECMIS[0]} … {sb.GECMIS[1]}, yalnız okunur")
    tablo(["dönem", "gün", "yerleşimdeki ürün"], [[f"{tarih(a['bas'])} … {tarih(a['bit'])}", s(a["gun"]), s(a["urun"])] for a in d["donemler"]])


def lumoda(v: Veri) -> None:
    baslik("LUMODA")
    ip, g = v.k["sahne"]["ilk_pay"], v.o["T"]["Y0"].geceler
    print("  Y0 = Lumoda'nın yayımlanan yerleşimi: ürünler her sezon başında kategori ve ürün kodu sırasıyla baştan dizilir, satış hızına bakılmaz")
    pay = v.o["T"]["Y0"].x["dagilim"]["seviye"]
    print("  Lumoda'da satırların raf seviyesine payı: " + ", ".join(f"{i}. seviye {yd(100 * a)}" for i, a in enumerate(pay, 1)) + " (1 yer, 4 en üst raf)")
    print(f"  en çok istenen %{s(100 * hikaye.ILK_PAY)} ürünün satır payı, dönem sırasıyla: " + ", ".join(yd(100 * a) for a in ip["donemler"]))
    ilk, *oteki = v.k["depo"]["donemler"]
    kisa = bool(oteki) and ilk["gun"] < min(a["gun"] for a in oteki)
    buyutur = bool(oteki) and ip["satirsiz"][0] > 0 and ip["donemler"][0] > max(ip["donemler"][1:])
    print(f"  bu paylardan ilki {'kısa bir dönemden' if kisa else 'pencerenin ilk döneminden'}: {s(ilk['gun'])} gün; "
          f"listesindeki {s(ilk['urun'])} ürünün {s(ip['satirsiz'][0])} tanesinin o günlerde hiç satırı yok{', bu da payı büyütür' if buyutur else ''}. "
          "Satırı olmayan ürün, dönem sırasıyla: " + ", ".join(map(s, ip["satirsiz"])))
    print(f"  en çok istenen %{s(100 * hikaye.ILK_PAY)} ürünün bütün penceredeki satır payı: {yd(100 * ip['pencere'])}")
    print(f"  en çok istenen %{s(100 * hikaye.ILK_PAY)} ürünün satırları Lumoda'da hangi seviyede: " + ", ".join(f"{i}. seviye {yd(100 * a)}" for i, a in enumerate(ip["seviye"], 1)))
    print(f"  Lumoda pencerede {len(g)} sezon başında ürünleri yeniden diziyor, taşınan ürün: " + "; ".join(f"{t:%Y-%m-%d} {s(n)}" for t, n in zip(g.tarih, g.urun))
          + f"; toplam taşıma {s(v.o['T']['Y0'].tasima, 1)} saat")
    print("  Lumoda'nın manşet penceresinde geçiş gecesi yok (ilk gün yerleşimini değiştirmiyor); taşımalarındaki kapalı zincir sayısı " + s(int(g.zincir.sum())))
    for y, _, y0 in yontemler(v):
        x = y0.sonuc.kirilim[0]
        print(f"  Lumoda yerleşiminde toplam {s(orta(y0.toplam()))} saat: toplama {s(y0.med(SAAT))} (günde {s(y0.med(SAAT) / v.gun, 1)}), taşıma {s(y0.tasima, 1)}")
        print("  toplama saatinin payları: " + ", ".join(f"{ad} {yd(oran(y0.al(a), y0.al(SAAT)))} ({s(y0.med(a))} saat)" for ad, a in PARCALAR))
        print(f"  {s(x['tur'])} tur, tur başına {s(x['satir'] / x['tur'], 1)} satır (online turda {s(x['satir_online'] / x['tur_online'], 1)} satır, "
              f"{s(x['emir_online'] / x['tur_online'], 1)} sipariş); yürüyüş {s(x['yurume_m'] / 1000)} km, satır başına {s(x['yurume_m'] / x['satir'], 1)} m")
        print(f"  geç mağaza emri {s(y0.med(GEC_M))}, geç online sipariş {s(y0.med(GEC_O))} (yol medyanı)")


def goz_bedeli(v: Veri) -> None:
    baslik("BİR GÖZÜN BEDELİ")
    e, m, alfa = v.k["arama"]["kestirim"], v.k["depo"]["gidis_donus_m"], {y: v.k["kalibrasyon"]["secilen"][y]["alfa"] for y in sb.YONTEMLER}
    sn = e["seviye_sn"]
    print("  bedel = alfa × sevk alanından göze gidip dönme süresi + o seviyede arama süresi; satır başına saniye")
    print("  arama süresi deponun kendi tur kayıtlarından kestirildi, satır başına: " + ", ".join(f"{i}. seviye {s(x, 2)} sn" for i, x in enumerate(sn, 1)))
    print("  aynı süreler bir ondalıkla: " + ", ".join(f"{i}. seviye {s(x, 1)} sn" for i, x in enumerate(sn, 1)))
    print(f"  kestirim: {s(e['tur'])} tur, r² {s(e['r2'], 3)}; yürüyüş metre başına {s(e['yurume_sn_m'], 2)} sn, almak adet başına {s(e['adet_sn'], 2)} sn")
    print(f"  en üst raftaki satırın araması yerdekinden {s(sn[3] - sn[0], 1)} sn uzun, {s(sn[3] / sn[0], 1)} katı")
    print("  motorun gerçek ortancası, yalnız karşılaştırma için (yöntemler görmez, kestirim onunla düzeltilmedi): "
          + ", ".join(f"{i}. seviye {s(x, 1)} sn" for i, x in sorted(gizli.ARAMA_SN.items()) if i <= hikaye.UST_SEVIYE))
    print(f"  sevk alanından göze gidip dönme: en yakın {s(m['en_az'], 1)} m, ortanca {s(m['medyan'], 1)} m, en uzak {s(m['en_cok'], 1)} m")
    yol = {ad: x * e["yurume_sn_m"] for ad, x in m.items()}
    print(f"  tek satırlık tur mesafenin tamamını öder: en yakın gözde {s(yol['en_az'], 1)} sn, en uzak gözde {s(yol['en_cok'], 1)} sn, arası {s(yol['en_cok'] - yol['en_az'], 1)} sn")
    satir = []
    for ad, a in (("tek satırlık tur", 1.0), *((f"{YONTEM[y]}, seçilen alfa", alfa[y]) for y in sb.YONTEMLER)):
        aralik = a * (yol["en_cok"] - yol["en_az"])
        satir.append([ad, s(a, 2), *(s(a * yol[u] + sn[i], 1) for u, i in (("en_az", 0), ("en_az", 3), ("en_cok", 0), ("en_cok", 3))),
                      s(aralik, 1), s(sn[3] - sn[0], 1), s(aralik / (sn[3] - sn[0]), 1)])
    print("  bir satırın bedeli (sn) dört uç gözde, mesafenin ve yüksekliğin satır başına en çok ne kadar değiştirdiği (sn) ve ikisinin oranı. "
          "Oran formülün uç değerlerinin oranıdır, ölçülen kazancın değil:")
    tablo(["", "alfa", "en yakın, yer", "en yakın, en üst", "en uzak, yer", "en uzak, en üst", "mesafenin aralığı", "yüksekliğin aralığı", "mesafe / yükseklik"], satir)
    for y in sb.YONTEMLER:
        x = v.o[y]["Y0"].sonuc.kirilim[0]
        print(f"  {YONTEM[y]}: seçilen alfa {s(alfa[y], 1)}, bedel formülü bir satıra gidip dönmenin %{s(100 * alfa[y])} kadarını sayar. Bu ağırlığı kalibrasyon seçti, ölçüm değildir; "
              f"Lumoda yerleşiminde ölçülen pay {yd(olculen_pay(v.o[y]['Y0']))}. Orada bir turda ortalama {s(x['satir'] / x['tur'], 1)} satır var")
    alt("Satırların kapıya uzaklığı ve seviyesi, kol başına")
    print("  satır başına ortalama gidip dönme: ürünün durduğu gözün sevk alanına uzaklığı (m), satır sayısıyla ağırlıklı; seviye sütunları satırların payı")
    tablo(["yöntem", "kol", "ortalama gidip dönme m", *(f"{i}. seviye" for i in range(1, 5))],
          [[y, ADLAR[ad], s(d["gidis_donus_m"], 1), *(yd(100 * a) for a in d["seviye"])] for y in sb.YONTEMLER for ad, o in v.o[y].items()
           for d in (o.x["dagilim"],)])
    print("  bir satırın gidip dönmenin ne kadarını yürüdüğü, ölçülen pay = satır başına yürünen metre / satır başına ortalama gidip dönme (yol medyanı):")
    tablo(["yöntem", "kol", "satır başına yürünen m", "ölçülen pay"],
          [[y, ADLAR[ad], s(o.med(lambda k: k["yurume_m"] / k["satir"]), 1), yd(olculen_pay(o))] for y in sb.YONTEMLER for ad, o in v.o[y].items()])


def olculen_pay(o: Olcum) -> float:
    """Satır başına yürünen metre / satır başına ortalama gidip dönme, yüzde, yol medyanı."""
    return 100 * o.med(lambda k: k["yurume_m"] / k["satir"]) / o.x["dagilim"]["gidis_donus_m"]


def _deger(x) -> str:
    if isinstance(x, (list, tuple)):
        return ", ".join(map(_deger, x))
    return x if isinstance(x, str) else s(x, 0 if float(x).is_integer() else 2)


def _h(h) -> str:
    return f"{s(h)} gün" if h else "dönem sonu"


def _sik_sinanmadi(v: Veri, y: str) -> bool:
    k = v.k["kalibrasyon"]
    return "p" in k["kenarda"][y] and k["secilen"][y]["p"] == min(sb.P_IZGARA)


def parametreler(v: Veri) -> None:
    baslik("PARAMETRELER")
    for ad, x in v.k["parametreler"].items():
        print(f"  {ad}: {_deger(x)}" + (" (0: dönem sonu)" if ad == "H_IZGARA" else ""))
    for y in sb.YONTEMLER:
        a, uc = v.k["kalibrasyon"]["secilen"][y], v.k["kalibrasyon"]["kenarda"][y]
        print(f"  seçilen ayar, {YONTEM[y]}: alfa {s(a['alfa'], 2)}, p {s(a['p'])} (sezon içinde {s(a['p'])} haftada bir taşıma gecesi), h {_h(a['h'])} (o gecelerin ufku); "
              + (f"ızgaranın ucunda: {', '.join(uc)}" if uc else "ızgaranın ucunda değer yok"))
        if _sik_sinanmadi(v, y):
            print(f"  {YONTEM[y]}: daha sık taşıma sınanmadı; p ızgaranın ilk değeri, haftada birden çok taşımak daha iyi olabilir")
    print(f"  hız penceresi W: {s(v.k['arama']['w'])} hafta, bütün kollarda ve iki yöntemde aynı")
    print(f"  taşıma: ürün başına {s(sb.TASIMA_DK)} dakika + iki göz arası yürüyüş ({s(ls.YURUME_HIZI, 1)} m/sn); kapalı zincir başına bir ek {s(sb.TASIMA_DK)} dakika; "
          f"{s(sb.TASIMA_DK)} dakika varsayımdır, ölçüm değildir")
    print(f"  dolu araba: geliş sırasıyla en çok {s(EN_COK_SIPARIS)} siparişlik arabalar, kesimi en erken olan önce; araba {s(ls.ARABA_HACMI_DM3)} dm³, ayırma satır başına {s(AYIRMA_SN)} sn")
    print(f"  Y5 bir gecede en çok {s(sb.BIRLIKTE_EN_COK)} takas yapar")


def kalibrasyon(v: Veri) -> None:
    baslik("KALİBRASYON")
    k, a = v.k["kalibrasyon"], v.k["arama"]
    print(f"  {sb.KAL[0]} … {sb.KAL[1]}, yalnız yol 0. Kural: iki geç sayısı da Lumoda'nınkini aşmayan ayarlardan toplam saati (toplama + taşıma) en az olan; "
          "öylesi yoksa iki oranın büyüğü en az olan. Alfa Y2'de, p ve h Y4'te seçilir; öbür kollar aynısını kullanır")
    basliklar = ["kol", "alfa", "p", "h", "toplama", "taşıma", "toplam", "fark", "geç mağaza", "geç online", "koşul"]
    for y in sb.YONTEMLER:
        y0 = k["y0"][y]
        ts = y0["toplama_saat"] + y0["tasima_saat"]
        alt(f"{YONTEM[y]}: ayar seçimi")
        print(f"  Lumoda: toplam {s(ts)} saat (toplama {s(y0['toplama_saat'])}, taşıma {s(y0['tasima_saat'], 1)}), geç mağaza {s(y0['gec_magaza'])}, geç online {s(y0['gec_online'])}")

        def satir(ad: str, r: Mapping, ts=ts) -> list[str]:
            okunan = kosucu.OKUNAN.get(ad, ())
            return [ADLAR[ad], s(r["alfa"], 2) if "alfa" in okunan else "", *((s(r["p"]), _h(r["h"])) if "p" in okunan else ("", "")),
                    s(r["toplama_saat"]), s(r["tasima_saat"], 1), s(r["saat"]), iyd(100 * (r["saat"] / ts - 1)), s(r["gec_magaza"]), s(r["gec_online"]),
                    "evet" if r["gecti"] else "hayır"]
        for ad, blok in (("Y2", k["alfa"][y]), ("Y4", k["ph"][y])):
            tablo([*basliklar, ""], [[*satir(ad, r), "seçilen" if i == blok["konum"] else ""] for i, r in enumerate(blok["tablo"])])
            if not blok["tuttu"]:
                print(f"  {ad}: koşul tutmadı")
        print("  seçimden sonra, bilgi için, aynı ayarla:")
        b = k["bilgi"][y]
        tablo([*basliklar, "takas", "bir gecede en çok takas"], [[*satir(ad, r), s(r["takas"]), s(r["en_cok_takas"])] for ad, r in b.items()])
        e, f = b["Y5"], b[kosucu.SINIRSIZ]
        print(f"  {y}, Y5'in takas sınırı sonucu gizliyor mu: sınırla toplam {s(e['saat'])} saat (taşıma {s(e['tasima_saat'])}), sınırsız "
              f"{s(f['saat'])} saat (taşıma {s(f['tasima_saat'])}); sınırsız − sınırlı {isaretli(f['saat'] - e['saat'])}")
    alt("Hız penceresi W")
    print("  her pazartesi, sonraki 28 günün satırını son W haftanın ortalamasıyla öngörmenin hatası (Σ|beklenen − gerçek| / Σ gerçek); W'yi yalnız bu tablo seçer")
    tablo(["W hafta", "hata", ""], [[s(r["w"]), yd(100 * r["hata"]), "seçilen" if r["w"] == a["w"] else ""] for r in a["w_tablo"]])
    print(f"  aynı ölçü sezon başında, {sb.KAL[0]} gecesinden {sb.KAL[1]} gününe; hiçbir şey seçmez:")
    sinif, basi = {"gecmisli": "geçmişi olan ürün", "yeni": "yeni ürün", "obur": "öbür"}, {(r["w"], r["sinif"]): r["hata"] for r in a["sezon_basi"]}

    def h(x):
        return yd(None if x is None else 100 * x)
    tablo(["W hafta", *(f"{sinif[c]}, hata" for c in olcu.SINIFLAR)], [[s(w), *(h(basi[w, c]) for c in olcu.SINIFLAR)] for w in sorted({w for w, _ in basi})])
    print("  sonraki 28 günde, seçilen W ile: " + "; ".join(f"{sinif[r['sinif']]} hatası {h(r['hata'])}" for r in a["dort_hafta"]))
    en = min((w for w, c in basi if c == "gecmisli"), key=lambda w: basi[w, "gecmisli"])
    print(f"  uzun ufukta (sezon başı) en az hatayı W = {s(en)} hafta veriyor ({h(basi[en, 'gecmisli'])}); seçilen W = {s(a['w'])} ile {h(basi[a['w'], 'gecmisli'])}. "
          "Kural önceden yazıldığı için W değişmedi")


ANA_BASLIK = ["kol", "toplama", "taşıma", "toplam", "fark saat", "fark", "yürüme", "arama ve alma", "ayırma", "sıkışıklık", "km", "tur", "taşınan ürün",
              "geç mağaza", "geç online", "tutan yol", "vardiya sonrası saat"]


def ana_satiri(ad: str, o: Olcum, y0: Olcum) -> list[str]:
    f = saat_farki(o, y0)
    return [ad, s(o.med(SAAT)), s(o.tasima, 1), s(orta(o.toplam())), isaretli(orta(f)), iyd(oran(f, y0.toplam())), *(s(o.med(a)) for _, a in PARCALAR),
            s(o.med("yurume_m") / 1000), s(o.med("tur")), s(int(o.geceler.urun.sum())), s(o.med(GEC_M)), s(o.med(GEC_O)),
            f"{kosulu(o, y0).tutan_yol}/{len(sb.YOLLAR)}", s(orta(o.calisma("sonra_saat")))]


def ana_tablo(v: Veri) -> None:
    baslik("ANA TABLO")
    print("  manşet penceresi, yol medyanı. Toplam = toplama + taşıma; fark, aynı yöntemdeki Lumoda yerleşimine göre, yol başına eşlenir. T ve D ayrı okunur")
    for y, x, y0 in yontemler(v):
        tablo(ANA_BASLIK, [ana_satiri(ADLAR[ad], o, y0) for ad, o in x.items()])
        print("  merdiven Y0–Y5; son üçü karşılaştırma koludur, manşet adayı değildir")
        for ad in KOLLAR[1:]:
            print(f"  {y}, {ADLAR[ad]}: Lumoda'dan fark {fark_metni(x[ad], y0)}; {kosul_metni(v.kosul[y][ad])}")


def yollar(v: Veri) -> None:
    baslik("YOLLAR")
    for y, x, y0 in yontemler(v):
        taban = y0.toplam()
        for ad, o in x.items():
            t, f = o.toplam(), saat_farki(o, y0)
            print(f"  {y}, {ADLAR[ad]}:")
            tablo(["yol", "toplama", "taşıma", "toplam", "fark saat", "fark", "geç mağaza", "geç online"],
                  [[str(i), s(k[SAAT]), s(o.tasima, 1), s(t[i]), isaretli(f[i]), iyd(100 * f[i] / taban[i]), s(k[GEC_M]), s(k[GEC_O])] for i, k in o.sonuc.kirilim.items()])


def manset(v: Veri) -> None:
    baslik("MANŞET")
    print("  koşulu geçen merdiven kollarından (Y1–Y5) medyan toplam saati en az olan, yöntem başına ayrı")
    for y, x, y0 in yontemler(v):
        if (kol := v.kol[y]) is None:
            print(f"  {y}: koşulu geçen kol yok: bu koşulla kazanç yok")
            continue
        o, sira = x[kol], v.gecen[y]
        f = saat_farki(o, y0)
        print(f"  {y} manşet kolu: {ADLAR[kol]}; toplam {s(orta(o.toplam()))} saat (toplama {s(o.med(SAAT))}, taşıma {s(o.tasima, 1)}), Lumoda {s(orta(y0.toplam()))}")
        print(f"  {y} manşet farkı: {fark_metni(o, y0)}; taşıma düşüldükten sonra günde {s(orta(f) / v.gun, 1)} saat")
        print(f"  toplama farkının parçaları: {parca_metni(o, y0)} saat (taşıma ayrıca {isaretli(o.tasima - y0.tasima)})")
        print(f"  yol yol toplam fark (taşıma dahil): {yol_yol(f)}; {yon(f)}")
        print(f"  geç mağaza {s(o.med(GEC_M))} (Lumoda {s(y0.med(GEC_M))}), geç online {s(o.med(GEC_O))} (Lumoda {s(y0.med(GEC_O))})")
        print(f"  koşulu geçenler, toplam saati az olandan: {', '.join(ADLAR[ad] for ad in sira)}")
        if len(sira) > 1:
            print(f"  {y}, manşet kolu ile ikinci ({ADLAR[sira[1]]}) arası: {fark_metni(o, x[sira[1]], y0)}; {yon(saat_farki(o, x[sira[1]]))}")


def yillar(v: Veri) -> None:
    baslik("YILLAR")
    for y in sb.YONTEMLER:
        kol, en = v.anlatilan[y], []
        for yil in v.yillar:
            x = v.yil[y, yil]
            y0 = x["Y0"]
            en.append(min(MERDIVEN[1:], key=lambda ad, x=x: orta(x[ad].toplam())))
            alt(f"{YONTEM[y]}, {yil}")
            tablo(["kol", "toplama", "taşıma", "toplam", "fark saat", "fark", "geç mağaza", "geç online", "tutan yol"],
                  [[ADLAR[ad], s(o.med(SAAT)), s(o.tasima, 1), s(orta(o.toplam())), isaretli(orta(f)), iyd(oran(f, y0.toplam())),
                    s(o.med(GEC_M)), s(o.med(GEC_O)), f"{kosulu(o, y0).tutan_yol}/{len(sb.YOLLAR)}"] for ad, o in x.items() for f in (saat_farki(o, y0),)])
            print(f"  {y} {yil}, {ADLAR[kol]}: {fark_metni(x[kol], y0)}; {kosul_metni(kosulu(x[kol], y0))}")
            for a, b in BASAMAKLAR:
                print(f"  {y} {yil}, {b} − {a}: {fark_metni(x[b], x[a], y0)}; {yon(saat_farki(x[b], x[a]))}")
        print(f"  {y}: merdivende toplam saati (taşıma dahil) en az olan kol, yıl yıl: " + ", ".join(f"{yil} {ADLAR[ad]}" for yil, ad in zip(v.yillar, en))
              + ("; aynı" if len(set(en)) == 1 else "; yıldan yıla değişiyor"))


BASAMAKLAR = tuple(zip(MERDIVEN, MERDIVEN[1:]))
BASAMAK_SOZU = {"Y1": "çok satanı kapıya yaklaştırmak", "Y2": "raf yüksekliğini de hesaba katmak", "Y3": "sezon başında değmeyen ürünü yerinde bırakmak",
                "Y4": "sezon içinde de taşımak", "Y5": "birlikte istenenleri yan yana koymak"}


def basamaklar(v: Veri) -> None:
    baslik("Y1–Y5")
    print("  basamak farkı: kol eksi bir önceki kol, yol başına eşlenir, sonra medyan; taşıma saati içindedir. Pay, basamağın manşet kolunun Lumoda'dan farkına oranı: "
          "eksi pay, basamağın kazancı azalttığını söyler; manşet kolundan sonraki basamak onun kazancının parçası değildir (—). Medyan paylar tam 100'e toplanmayabilir")
    for y, x, y0 in yontemler(v):
        kol = v.anlatilan[y]
        kazanc, satir = saat_farki(x[kol], y0), []
        for a, b in BASAMAKLAR:
            f = saat_farki(x[b], x[a])
            satir.append([f"{b} − {a}", isaretli(orta(f)), iyd(oran(f, y0.toplam())), isaretli(alan_farki(x[b], x[a], SAAT)), isaretli(x[b].tasima - x[a].tasima),
                          yd(oran(f, kazanc)) if MERDIVEN.index(b) <= MERDIVEN.index(kol) else "—", *(isaretli(f[i]) for i in f)])
        tablo(["basamak", "fark saat", "Lumoda'nın yüzdesi", "toplama farkı", "taşıma farkı", f"{kol} kazancındaki payı", *(f"yol {i}" for i in sb.YOLLAR)], satir)
        for a, b in BASAMAKLAR:
            print(f"  {y}, {b} − {a} ({BASAMAK_SOZU[b]}): {fark_metni(x[b], x[a], y0)}; {yon(saat_farki(x[b], x[a]))}")
            print(f"    {y}, {b} − {a}, toplama farkının parçaları: {parca_metni(x[b], x[a])}; taşıma ayrıca {isaretli(x[b].tasima - x[a].tasima)}; yürüyüş "
                  f"{isaretli(alan_farki(x[b], x[a], 'yurume_m') / 1000)} km")


def mesafe_yukseklik(v: Veri) -> None:
    baslik("MESAFE Mİ YÜKSEKLİK Mİ")
    print("  toplama saatinin parçaları: yürüme mesafeden, arama ve alma yükseklikten değişir; sıkışıklık, depoda daha az kişi olunca azalır. "
          "Yalnız seviye kolu koridoru ve rafı değiştirmez: yükseklik payının temiz alt sınırıdır")
    for y, x, y0 in yontemler(v):
        kol, satir = v.anlatilan[y], []
        for a, b in dict.fromkeys((("Y1", "Y0"), ("Y2", "Y1"), ("Y2", "Y0"), ("yalniz_seviye", "Y0"), (kol, "Y0"))):
            f = saat_farki(x[a], x[b])
            satir.append([f"{ADLAR[a]} − {ADLAR[b]}", *(isaretli(alan_farki(x[a], x[b], p)) for _, p in PARCALAR), isaretli(alan_farki(x[a], x[b], SAAT)),
                          isaretli(x[a].tasima - x[b].tasima), isaretli(orta(f)), iyd(oran(f, y0.toplam()))])
        tablo(["fark, saat", *(ad for ad, _ in PARCALAR), "toplama", "taşıma", "toplam", "Lumoda'nın yüzdesi"], satir)
        for ad in dict.fromkeys(("Y1", "Y2", "yalniz_seviye", kol)):
            yur, ara, is_ = (olcu.fark(x[ad].al(a), y0.al(a)) for a in ("yurume_saat", "arama_alma_saat", IS))
            print(f"  {y}, {ADLAR[ad]} − Lumoda, sıkışıksız iş {isaretli(orta(is_))} saat: yürümenin payı {yd(oran(yur, is_))}, arama ve almanın payı {yd(oran(ara, is_))} "
                  f"(taşıma ayrıca {isaretli(x[ad].tasima - y0.tasima)}); " + ("büyük parça yürüme" if orta(yur) < orta(ara) else "büyük parça arama ve alma"))
        print(f"  {y}, yalnız seviye: {fark_metni(x['yalniz_seviye'], y0)}; {yon(saat_farki(x['yalniz_seviye'], y0))}; {kosul_metni(v.kosul[y]['yalniz_seviye'])}")


def karsilastirma(v: Veri) -> None:
    baslik("KARŞILAŞTIRMA KOLLARI")
    print("  taşımasız Lumoda: kalan ürün yerinde durur, yeni ürün Lumoda'nın sırasıyla boş gözlere girer; hız bilgisi yoktur. Bilen: Y2'nin, dönemin gerçek satır "
          "sayılarını önceden bilen hali; üst sınır değildir")
    for y, x, y0 in yontemler(v):
        kol = v.anlatilan[y]
        for soz, a, b in (("her sezon yeniden dizmemek, taşımasız − Lumoda", "tasimasiz", "Y0"), (f"hıza göre dizmek ve taşımak, {ADLAR[kol]} − taşımasız", kol, "tasimasiz"),
                          ("sezon başında daha iyi tahmin, bilen − Y2", "bilen", "Y2"), ("bilen − Lumoda", "bilen", "Y0"), (f"{ADLAR[kol]} − bilen", kol, "bilen"),
                          ("yalnız seviye − Lumoda", "yalniz_seviye", "Y0")):
            print(f"  {y}, {soz}: {fark_metni(x[a], x[b], y0)}; {yon(saat_farki(x[a], x[b]))}")
        for ad in KARSILASTIRMA:
            print(f"  {y}, {ADLAR[ad]}: {kosul_metni(v.kosul[y][ad])}")
    print("  bilen − Y2 farkı seçilen W'ye de bağlıdır: sezon başında daha uzun hız penceresi daha az hata veriyordu (KALİBRASYON)")


def duyarlilik(v: Veri) -> None:
    baslik("TAŞIMA DUYARLILIĞI")
    print("  taşıma dakikası değişir, planlar aynı kalır (yürüyüş ve kapalı zincir hep sayılır); fark yol medyanı, başabaş iki komşu nokta arasında doğrusal")
    dk = sb.TASIMA_IZGARA
    for y, x, y0 in yontemler(v):
        kol = v.anlatilan[y]
        uc = (("Y4 − Y3 (sezon içinde taşımak)", x["Y4"], x["Y3"]), (f"{kol} − Lumoda", x[kol], y0), (f"{kol} − taşımasız Lumoda", x[kol], x["tasimasiz"]))
        farklar = [{d: orta(saat_farki(a, b, d)) for d in dk} for _, a, b in uc]
        tablo(["fark saat (toplama + taşıma)", *(f"{s(d)} dk" for d in dk)], [[ad, *(isaretli(f[d]) for d in dk)] for (ad, _, _), f in zip(uc, farklar)])
        for (ad, _, _), f in zip(uc, farklar):
            bb = olcu.basabas(f)
            print(f"  {y}, {ad}: " + (f"başabaş, ürün başına {s(bb, 1)} dakika taşıma" if bb is not None else
                                      f"sıfır geçişi yok, taşıma {s(dk[0])} dakikadan {s(dk[-1])} dakikaya fark hep {'eksi (kazanç)' if f[dk[0]] < 0 else 'artı (kayıp)'}"))
        gecen = v.gecen[y] or list(MERDIVEN[1:])
        print(f"  {y}: aynı planlarla, {'koşulu geçen' if v.gecen[y] else 'merdivendeki'} kollardan toplam saati en az olan, taşıma dakikasına göre: "
              + ", ".join(f"{s(d)} dk {ADLAR[min(gecen, key=lambda ad, d=d: orta(x[ad].toplam(d)))]}" for d in dk))
        o, f0, f2 = x[kol], saat_farki(x[kol], y0, 0), saat_farki(x[kol], y0)
        print(f"  {y}, {ADLAR[kol]} − Lumoda: ürün başına 0 dakika taşımayla {isaretli(orta(f0))} saat, {s(sb.TASIMA_DK)} dakikayla {isaretli(orta(f2))} saat")
        az = o.tasima - y0.tasima
        print(f"  {y}, {ADLAR[kol]} pencerede {s(int(o.geceler.urun.sum()))} ürün taşıyor, Lumoda {s(int(y0.geceler.urun.sum()))}; taşıma saati {s(o.tasima, 1)} ve {s(y0.tasima, 1)}. "
              + (f"Kazancın az taşımadan gelen payı {yd(oran({i: az for i in f2}, f2))}" if az < 0 else
                 "Kazancın az taşımadan gelen payı yok: Lumoda'dan çok taşıyor, kazancın hepsi toplamadan"))


def tasima_bolumu(v: Veri) -> None:
    baslik("TAŞIMA GECELERİ")
    sinirlar_ = {tarih(a["bas"]) for a in v.k["depo"]["donemler"][1:]}
    print("  geçiş gecesi: pencerenin ilk gecesi, Lumoda'nın yerleşiminden kolun kendi dizilişine geçiş. Sezon başı: penceredeki dönem sınırları. Kapalı zincir: "
          "dolu gözlere dönen taşımalar (iki ürünün takası gibi), bir ek taşıma ister")
    for y, x, _ in yontemler(v):
        satir = []
        for ad, o in x.items():
            g = o.geceler
            sinir = g.tarih.dt.strftime("%Y-%m-%d").isin(sinirlar_)
            satir.append([ADLAR[ad], *(h for p in (g[g.gecis], g[~g.gecis & sinir], g[~g.gecis & ~sinir]) for h in (s(int(p.urun.sum())), s(tasima.saat(p), 1))), s(len(g)),
                          s(int(g.urun.sum())), s(int(g.zincir.sum())), s(g.yurume_m.sum() / 1000), s(o.tasima, 1)])
        tablo(["kol", "geçiş gecesi ürün", "geçiş gecesi saat", "sezon başları ürün", "sezon başları saat", "sezon içi ürün", "sezon içi saat", "taşıma gecesi",
               "taşınan ürün", "kapalı zincir", "taşıma km", "taşıma saat"], satir)
        for ad, o in x.items():
            if (d := o.x["gecis"])["tasinan"]:
                print(f"  {y}, {ADLAR[ad]}, geçiş gecesi: {s(d['tasinan'])} ürün taşınıyor; dönem listesindeki {s(d['liste'])} üründen {s(d['beklenmeyen'])} tanesinin dönem sonuna "
                      f"kadar beklenen satırı 0, taşınanların {s(d['tasinan_beklenmeyen'])} tanesi bunlardan")
    alt("Kararın saydığı ve ölçülen taşıma")
    print("  taşımayı fiyatlayan kollar (Y3–Y5) karar verirken her hareketi tek tek ücretler; ölçülen, gecenin eski ve yeni yerleşiminin net farkıdır. "
          "Kol kendi taşımasını olduğundan pahalı görür")
    satir = []
    for y in sb.YONTEMLER:
        for ad in ("Y3", "Y4", "Y5"):
            o = v.o[y][ad]
            ilk = o.x["karar"][0]
            satir.append([y, ADLAR[ad], s(o.x["karar_saat"], 1), s(o.tasima, 1), s(o.x["karar_saat"] / o.tasima, 2) if o.tasima else "—",
                          s((ilk["hareket_sn"] + ilk["takas_sn"]) / 3600, 1), s(tasima.saat(o.geceler[o.geceler.gecis]), 1)])
    tablo(["yöntem", "kol", "kararın saydığı taşıma saati", "ölçülen taşıma saati", "oranı", "geçiş gecesi, kararın saydığı", "geçiş gecesi, ölçülen"], satir)


def koridor(v: Veri) -> None:
    baslik("KORİDOR")
    n = v.k["depo"]["koridor"]
    print(f"  bütün penceredeki satırların en yoğun koridora ve en yoğun üç koridora düşen payı; {s(n)} koridora eşit dağılsa birine {yd(100 / n)} düşerdi. "
          "Motor sıkışıklığı bütün depoda sayar, koridordaki kalabalığı bilmez")
    for y, x, y0 in yontemler(v):
        l_, kol = y0.x["koridor"], v.anlatilan[y]
        tablo(["kol", "en yoğun koridor", "en yoğun üç koridor", "en yoğun, Lumoda'dan (puan)", "üç koridor, Lumoda'dan (puan)"],
              [[ADLAR[ad], yd(100 * k["en_yogun"]), yd(100 * k["en_yogun_uc"]), *(isaretli(100 * (k[a] - l_[a]), 1) for a in ("en_yogun", "en_yogun_uc"))]
               for ad, o in x.items() for k in (o.x["koridor"],)])
        for alan, ad in (("en_yogun", "en yoğun koridorun"), ("en_yogun_uc", "en yoğun üç koridorun")):
            a, b = x[kol].x["koridor"][alan], l_[alan]
            print(f"  {y}, {ADLAR[kol]}: {ad} payı {yd(100 * a)}, Lumoda'da {yd(100 * b)}: trafiği Lumoda'dan {'daha çok' if a > b else 'daha az'} topluyor")


def dolum_payi(o: Olcum, y0: Olcum) -> tuple[float, float]:
    """Dolum yürüyüşü farkının saat karşılığı (1 m/sn) ve toplam saat farkına oranı (%, yol medyanı)."""
    saat_ = (o.x["dolum"]["km"] - y0.x["dolum"]["km"]) * 1000 / ls.YURUME_HIZI / 3600
    f = saat_farki(o, y0)
    return saat_, oran({i: saat_ for i in f}, f)


def dolum(v: Veri) -> None:
    baslik("DOLUM")
    t0 = v.o["T"]["Y0"].x["dolum"]
    print(f"  gözlere rezervden dolum yürüyüşü: bir günde gözün hacmini ({s(ls.TOPLAMA_GOZ_DM3)} dm³) aşan ürün aştığı kadar kez doldurulur; dolum sayısı yerleşimle değişmez, "
          f"yürüyüşü değişir. Bu yürüyüş hiçbir kolun saatine girmez; burada {s(ls.YURUME_HIZI, 1)} m/sn ile saate çevrilir")
    print(f"  dolum sayısı {s(t0['dolum'])}, bütün kollarda aynı; Lumoda'da {s(t0['km'])} km, {s(t0['km'] * 1000 / ls.YURUME_HIZI / 3600)} saat yürüyüş")
    for y, x, y0 in yontemler(v):
        pay = {ad: dolum_payi(o, y0) for ad, o in x.items() if ad != "Y0"}
        tablo(["kol", "dolum km", "Lumoda'dan fark km", "saat karşılığı", "taşıma farkı", "toplam fark saat (dolumsuz)", "dolum farkı / toplam fark"],
              [[ADLAR[ad], s(x[ad].x["dolum"]["km"]), isaretli(x[ad].x["dolum"]["km"] - y0.x["dolum"]["km"]), isaretli(a), isaretli(x[ad].tasima - y0.tasima),
                isaretli(orta(saat_farki(x[ad], y0))), iyd(p)] for ad, (a, p) in pay.items()])
        print("  son sütun: artı, dolum farkı toplam farkla aynı yönde (kazancı ya da kaybı büyütür); eksi, ters yönde (o kadarını geri alır)")
        kol = v.anlatilan[y]
        a, p = pay[kol]
        asan = [f"{ADLAR[ad]} (dolumu Lumoda'dan {'az, kazanç' if b < 0 else 'çok, kayıp'} yönünde)" for ad, (b, q) in pay.items() if abs(q) > DOLUM_ESIGI]
        print(f"  {y}, {ADLAR[kol]}: dolum yürüyüşü Lumoda'dan {isaretli(a)} saat, toplam farkın (taşıma dahil) {yd(abs(p))} kadarı; "
              + ("%5 eşiğini aşıyor" if abs(p) > DOLUM_ESIGI else "%5 eşiğini aşmıyor") + ("; dolum da kazancı büyütür" if p > 0 else "; kazancın o kadarını geri alır"))
        print(f"  {y}, %{DOLUM_ESIGI} eşiğini aşan kollar: {', '.join(asan) or 'yok'}")


def vardiya(v: Veri) -> None:
    baslik("VARDİYA SONRASI ÇALIŞMA")
    print("  son vardiya bittikten sonra çalışılan saat (bitmeden başlayıp taşan turlar dahil) ve toplayıcının kendi vardiyasını aşan saat; koşulun parçası değildir")
    for _, x, y0 in yontemler(v):
        satir = []
        for ad, o in x.items():
            f = {a: olcu.fark(o.calisma(a), y0.calisma(a)) for a in ("sonra_saat", "asim_saat")}
            satir.append([ADLAR[ad], *(h for a in f for h in (s(orta(o.calisma(a)), 1), isaretli(orta(f[a]), 1), isaretli(max(f[a].values()), 1)))])
        tablo(["kol", "son vardiyadan sonra saat", "Lumoda'dan", "Lumoda'dan, en kötü yol", "kendi vardiyasını aşan saat", "Lumoda'dan", "Lumoda'dan, en kötü yol"], satir)


def hangisi_once(v: Veri) -> None:
    baslik("HANGİSİ ÖNCE")
    t0, d0, t, d = v.o["T"]["Y0"], v.o["D"]["Y0"], v.o["T"][v.anlatilan["T"]], v.o["D"][v.anlatilan["D"]]
    print("  hepsi aynı tabandan ölçülür: Lumoda'nın yerleşimi, tek tek toplama. Ayrı durumlardır; kazançları birbirine eklenmez. "
          "Buradaki koşul da bu tabana göredir: geçler tek tek toplamadaki Lumoda'nınkini aşmıyor mu")
    print(f"  taban: toplam {s(orta(t0.toplam()))} saat (toplama {s(t0.med(SAAT))}, taşıma {s(t0.tasima, 1)})")
    for ad, o in (("yalnız toplama düzelirse (Lumoda yerleşimi, dolu araba)", d0), (f"yalnız yerleşim düzelirse (tek tek toplama, {ADLAR[v.anlatilan['T']]})", t),
                  (f"ikisi birden (dolu araba, {ADLAR[v.anlatilan['D']]})", d)):
        print(f"  {ad}: toplam {s(orta(o.toplam()))} saat; tabandan fark {fark_metni(o, t0)}; {kosul_metni(kosulu(o, t0))}")
    print(f"  yalnız yerleşim − yalnız toplama: {fark_metni(t, d0, t0)}; "
          + ("tek başına toplamayı düzeltmek daha çok kazandırıyor" if orta(saat_farki(t, d0)) > 0 else "tek başına yerleşimi düzeltmek daha çok kazandırıyor"))
    print("  ikinci adımın kazancı iki paydayla yazılır; yalnız aynı paydalı yüzdeler karşılaştırılır:")
    for ad, once, baslangic in (("dolu araba kurulduktan sonra yerleşimin kazandıracağı", d0, "dolu arabadaki Lumoda yerleşimi"),
                                ("yerleşim düzeldikten sonra dolu arabanın kazandıracağı (yerleşim dolu arabaya göre yeniden seçilir)", t, f"tek tek toplamadaki {ADLAR[v.anlatilan['T']]}")):
        f = saat_farki(d, once)
        print(f"  {ad}: {isaretli(orta(f))} saat, toplama {isaretli(alan_farki(d, once, SAAT))}, taşıma {isaretli(d.tasima - once.tasima)}; "
              f"ortak tabana göre {iyd(oran(f, t0.toplam()))}, kendi başlangıcına göre {iyd(oran(f, once.toplam()))} ({baslangic}, {s(orta(once.toplam()))} saat)")


def _yer(g: Mapping) -> str:
    return f"{s(g['koridor'])}. koridor, {s(g['raf'])}. raf, {s(g['seviye'])}. seviye, sevk alanından gidip dönme {s(g['gidis_donus_m'], 1)} m"


def sahne(v: Veri) -> None:
    baslik("SAHNE")
    d, e = v.k["sahne"], v.k["arama"]["kestirim"]
    ad, dn, p, g, a, b = d["ad"], d["donem"], d["pencere"], d["gun"], d["lumoda"], d["yakin"]
    print("  kural, sonuçlara bakmadan: birim ürün × dönem (Lumoda dönem içinde yer değiştirmez); dönem boyunca en üst seviyede duran tişörtlerden o dönemde en çok satır toplananı")
    if not d["tisort"]:
        print("  en üst seviyede duran tişört yok: aynı kural bütün ürünlerde uygulandı, hikâyenin ürünü tişört değildir")
    print(f"  ürün: {ad['cinsiyet']} {ad['model_adi']}, kategori {ad['alt_kategori']}, renk {ad['renk']}, beden {ad['beden']}, {ad['line']} çizgisi ({d['urun']})")
    print(f"  dönem {tarih(dn['bas'])} … {tarih(dn['bit'])}, {s(dn['gun'])} gün; o dönemde {s(d['satir'])} toplama satırı, günde {s(d['satir'] / dn['gun'], 1)}")
    print(f"  dönemin {s(dn['urun'])} ürünü arasında satır sayısında {s(d['sira'])}. sırada; en üst seviyede duran ürünler arasında {s(d['ust_seviye_sirasi'])}. sırada")
    print(f"  dönemdeki en yoğun günü {tarih(g['yogun_gun'])}: {s(g['yogun_satir'])} satır, o gün {s(g['yogun_sira'])}. sırada; en iyi günlük sırası {s(g['en_iyi_sira'])}; "
          f"günün en çok istenen ürünü olduğu gün {s(g['birinci'])}, ilk ona girdiği gün {s(g['ilk_on'])}")
    print(f"  bütün pencerede {s(p['satir'])} satır, {s(p['urun'])} ürün arasında {s(p['sira'])}. sırada; Lumoda'daki seviyesi, dönem sırasıyla: {', '.join(map(s, p['seviyeler']))}")

    def sn(x, alfa):
        return alfa * x["gidis_donus_m"] * e["yurume_sn_m"] + e["seviye_sn"][x["seviye"] - 1]
    print(f"  Lumoda'daki gözü {a['goz']}: {_yer(a)}")
    print(f"  kapıya en yakın yer seviyesi gözü {b['goz']}: {_yer(b)}")
    print("  aynı ürünün bir satırı tek başına toplansa (kestirimle, almak hariç): " + "; ".join(
        f"{soz} {s(sn(x, 1), 1)} sn (yürüme {s(x['gidis_donus_m'] * e['yurume_sn_m'], 1)}, arama {s(e['seviye_sn'][x['seviye'] - 1], 1)})"
        for soz, x in (("Lumoda'daki gözünde", a), ("kapıya en yakın yer seviyesinde", b))))
    for y in sb.YONTEMLER:
        alfa = v.k["kalibrasyon"]["secilen"][y]["alfa"]
        print(f"  aynı satır, {YONTEM[y]} bedeliyle (alfa {s(alfa, 1)}): Lumoda'daki gözünde {s(sn(a, alfa), 1)} sn, kapıya en yakın yer seviyesinde {s(sn(b, alfa), 1)} sn")
        for kol, x in d["kollar"][y].items():
            print(f"  {y}, {ADLAR[kol]} onu dönemin başında şuraya koyuyor: {_yer(x)}")
    b1 = d["gunun_birincisi"]
    print(f"  Lumoda'da günün en çok istenen ürünü hangi seviyede duruyor ({s(b1['gun'])} gün): " + ", ".join(
        f"{i}. seviye {s(n)} gün ({yd(100 * n / b1['gun'])})" for i, n in enumerate(b1["seviye"], 1)))
    print(f"  bu günlerin {s(b1['esit'])} tanesinde birinciliği birden çok ürün paylaşıyor, orada ürün kodu küçük olan sayıldı; tek birincisi olan {s(sum(b1['tek']))} günde: " + ", ".join(
        f"{i}. seviye {s(n)} gün" for i, n in enumerate(b1["tek"], 1)))
    ust = max(x[-1] / sum(x) for x in (b1["seviye"], b1["tek"]) if sum(x))  # iki sayımdan en üst seviyeye en çok pay vereni
    print(f"  eşit dağılsa her seviyeye {yd(100 / len(b1['seviye']), 0)} düşerdi: " + (
        "bu sayılar Lumoda'nın çok satanı özellikle en üst rafa koyduğunu göstermez" if ust <= 1 / len(b1["seviye"])
        else f"en üst seviyenin payı bundan büyük, {yd(100 * ust)}") + "; kuralı satışa da seviyeye de bakmaz")
    print("  Lumoda'da satırların seviye payları ve en çok istenen %20 ürünün satır payı LUMODA bölümündedir")


def demo(v: Veri) -> None:
    baslik("DEMO")
    d = v.k["demo"]
    print(f"  gün {tarih(d['gun'])} ({GUN_ADI[pd.Timestamp(d['gun']).dayofweek]}), yol 0: penceredeki {s(d['gun_sayisi'])} günden, Lumoda yerleşiminde dolu arabanın toplama saati medyana en yakını ({s(d['gun_saat'], 1)}; medyan {s(d['medyan_saat'], 1)})")
    print(f"  saat {d['saat']:02d}:00–{d['saat']:02d}:59: 10:00–15:00 arasında o gün en çok online sipariş düşen saat (" + ", ".join(
        f"{h}:00 {s(n)}" for h, n in d["saatlik"].items()) + f"); o gün düşen bütün online sipariş {s(d['online_dusen'])}, o gün toplanan {s(d['online_toplanan'])} "
          "(son vardiyadan sonra düşen ertesi gün toplanır, önceki gecenin siparişi o gün)")
    print("  turlar, o saat içinde serbest kalan online turlardır; bir yöntemin içinde siparişler üç yerleşimde de aynıdır, iki yöntem arasında aynı değildir. "
          "Yalnız toplamadır, bir saatlik örnekte taşıma yoktur; kazanç diye okunmaz")
    for y in sb.YONTEMLER:
        alt(f"{YONTEM[y]}: o saatin turları")
        tablo(["kol", "tur", "sipariş", "yürüyüş m", "süre dk", "sipariş başına m", "sipariş başına dk", "geç", *(f"{i}. seviye satır" for i in range(1, 5))],
              [[ADLAR[ad], s(x["tur"]), s(x["siparis"]), s(x["metre"], 1), s(x["dakika"], 1), s(x["metre"] / x["siparis"], 1) if x["siparis"] else "—",
                s(x["dakika"] / x["siparis"], 2) if x["siparis"] else "—", s(x["gec"]), *map(s, x["seviye"])] for ad, x in d["kollar"][y].items()])
    print(f"  gözlerin boyası: gözdeki ürünün önceki {s(v.demo['hafta'])} haftadaki satır sayısı (cikti/demo.json)")


def sinirlar(v: Veri) -> None:
    baslik("SINIRLAR")
    yogun = {y: v.o[y][v.anlatilan[y]].x["koridor"]["en_yogun"] > v.o[y]["Y0"].x["koridor"]["en_yogun"] for y in sb.YONTEMLER}
    for x in (f"bir ürünü taşımanın {s(sb.TASIMA_DK)} dakikası varsayımdır, ölçüm değildir; TAŞIMA DUYARLILIĞI başka değerleri verir",
              "raf seviyesinin arama süresi bu üretilmiş deponun sayısıdır; gerçek depoda kendi kayıtlarından ölçülmelidir",
              "sıkışıklık bütün depoda sayılır, koridorda değil: çok satanları bir koridora yığmanın bedelini ölçüm görmez. Manşet kolunun en yoğun koridoru Lumoda'nınkinden "
              + ", ".join(f"{YONTEM[y]} için {'daha yoğun' if f else 'daha seyrek'}" for y, f in yogun.items()),
              "gözlere rezervden dolumun yürüyüşü saate girmez; DOLUM kol başına yazar",
              "bir ürün bir gözdedir: çok satanı iki göze bölmek ölçülmedi",
              "dönemin ürün listesi sezon başında bilinir sayıldı (yayımlanan yerleşim); Lumoda da aynı listeyi kullanır",
              "taşıma gece yapılır, toplayıcıları yavaşlatmaz; kaç kişinin yaptığı modellenmez, yalnız saati sayılır",
              "malı depoya gelmemiş ürünün ayrılmış gözü bedelsiz değişir; malın lansmandan hemen önce geldiği varsayılır, bazı ürünlerin malı daha erken gelir. Sezon içinde taşıyan "
              "kolların taşıma saati bu yüzden biraz eksik sayılır",
              "bir kez geçmenin bedeli (geçiş gecesi) farkın içindedir: sonuç baştan böyle kurulmuş bir deponun değil, bugün geçen bir deponundur",
              f"hız penceresi W = {s(v.k['arama']['w'])} hafta dört haftalık öngörüyle seçildi; sezon başındaki uzun ufukta daha uzun pencere daha iyi olabilir. Bu yüzden Y1–Y3'ün kazancı "
              "biraz küçük, bilen ile Y2'nin farkı biraz büyük görünebilir",
              *(f"{YONTEM[y]}: haftada birden sık taşıma sınanmadı, seçilen p ızgaranın ilk değeridir" for y in sb.YONTEMLER if _sik_sinanmadi(v, y)),
              "kalibrasyon dört aydan biraz uzundur ve dönemden önce biter: geç gecelerin taşıması tam ödenir, yararının bir kısmı pencerenin dışında kalır. Seçim "
              "bu yüzden seyrek ve kısa ufuklu taşımaya yatkın olabilir; seçilen: " + ", ".join(
                  f"{YONTEM[y]} p {s(a['p'])}, h {_h(a['h'])}" for y, a in v.k["kalibrasyon"]["secilen"].items()),
              "taşımayı fiyatlayan kollar taşımayı olduğundan pahalı sayar (TAŞIMA GECELERİ); Y3 − Y2 farkı bu yüzden yalnız değmeyen taşımayı bırakmanın payı değildir",
              "Y5'in yan yana koyma hesabı bir vekildir (çift sıklığı × mesafe); gerçek etkisi motorla ölçüldü",
              "kazanılan saat kendiliğinden para değildir: vardiyalar ve kadro değişmez"):
        print(f"  - {x}")


# ---------------------------------------------------------------------------
# Korunum
# ---------------------------------------------------------------------------


def _yakin(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def _secim_tutar(blok: Mapping) -> bool:
    t = pd.DataFrame(blok["tablo"]).fillna({"oran_magaza": math.inf, "oran_online": math.inf})
    return kalibrasyon_kurali.secim(t) == (blok["konum"], blok["tuttu"])


def denetimler(v: Veri) -> list[tuple[str, bool]]:
    k, hepsi = v.k, [(y, ad, o) for y, x in v.o.items() for ad, o in x.items()]
    kirilimlar = [r for _, _, o in hepsi for r in o.sonuc.kirilim.values()]
    ref, sec, dk = v.o["T"]["Y0"].sonuc.kirilim[0], k["kalibrasyon"]["secilen"], k["demo"]["kollar"]
    return [
        ("Y0'ın toplama saati (taşımasız, yol medyanı) yan dizinin yayımlanan sayılarıdır: " + ", ".join(f"{y} {s(x)}" for y, x in sb.YAYIMLANAN_SAAT.items()),
         all(round(v.o[y]["Y0"].med(SAAT)) == x for y, x in sb.YAYIMLANAN_SAAT.items())),
        ("her kolda ve yolda pencerenin bütün günleri, emirleri, online siparişleri ve satırları toplandı",
         all([r[a] for a in ("gun", "emir", "emir_online", "satir")] == [v.gun, ref["emir"], ref["emir_online"], k["pencere"]["manset"]["satir"]] for r in kirilimlar)
         and all(sorted(o.sonuc.kirilim) == list(sb.YOLLAR) for _, _, o in hepsi)),
        ("yürüme, arama ve alma, ayırma sıkışıksız saate; mağaza ve online saat bütüne toplanır",
         all(_yakin(sum(r[a] for _, a in PARCALAR[:3]), r[IS]) and _yakin(r["saat_magaza"] + r["saat_online"], r[SAAT]) for r in kirilimlar)),
        ("yıllar pencereye toplanır: toplama saati, geçler ve taşıma, her kolda ve yolda",
         all(_yakin(sum(v.yil[y, yil][ad].sonuc.kirilim[i][a] for yil in v.yillar), r[a]) for y, ad, o in hepsi for i, r in o.sonuc.kirilim.items() for a in (SAAT, GEC_M, GEC_O))
         and all(_yakin(sum(v.yil[y, yil][ad].tasima for yil in v.yillar), o.tasima) for y, ad, o in hepsi)),
        ("taşıma saati gecelerin taşınan ürün, kapalı zincir ve yürüyüşünden hesaplanan saattir", all(_yakin(o.tasima, o.x["tasima_saat"]) for _, _, o in hepsi)),
        ("manşet kolu ve koşulu geçenler koşucununkidir", all((k["manset"][y]["kol"], k["manset"][y]["gecen"]) == (v.kol[y], v.gecen[y]) for y in sb.YONTEMLER)),
        ("seçilen ayarlar kalibrasyon tablolarından kuralla yeniden bulunur; kollar o ayarla koştu",
         all(_secim_tutar(k["kalibrasyon"][b][y]) for b in ("alfa", "ph") for y in sb.YONTEMLER)
         and all(k["kalibrasyon"][b][y]["tablo"][k["kalibrasyon"][b][y]["konum"]][a] == sec[y][a] for b, x in (("alfa", ("alfa",)), ("ph", ("p", "h"))) for y in sb.YONTEMLER for a in x)
         and all(o.x["ayar"][a] == sec[y][a] for y, ad, o in hepsi for a in kosucu.OKUNAN.get(ad, ()))),
        ("taşımayı fiyatlayan kolların saydığı taşıma ölçülenden az değildir", all(o.x["karar_saat"] is None or o.x["karar_saat"] >= o.tasima - 1e-6 for _, _, o in hepsi)),
        ("Lumoda'nın ve taşımasız kolun geçiş gecesi yok; Lumoda'nın taşımalarında kapalı zincir yok",
         all(not o.geceler.gecis.any() for _, ad, o in hepsi if ad in ("Y0", "tasimasiz")) and not v.o["T"]["Y0"].geceler.zincir.sum()),
        ("ayar ve yöntem okumayan kolların yerleşimi iki yöntemde aynıdır", all(v.o["T"][ad].sonuc.ozet == v.o["D"][ad].sonuc.ozet for ad in KOLLAR if ad not in kosucu.OKUNAN)),
        ("dolum sayısı bütün kollarda aynıdır; seviye payları her kolda bire toplanır",
         len({o.x["dolum"]["dolum"] for _, _, o in hepsi}) == 1 and all(_yakin(sum(o.x["dagilim"]["seviye"]), 1) for _, _, o in hepsi)),
        ("göz sayısı koridor × raf × seviye × seviyedeki gözdür",
         k["depo"]["goz"] == math.prod(k["depo"][a] for a in ("koridor", "raf", "seviye", "seviyede_goz"))),
        ("geçiş gecesinde taşınan ürün sayısı ölçülen gecenindir",
         all(int(o.geceler.urun[o.geceler.gecis].sum()) == o.x["gecis"]["tasinan"] for _, _, o in hepsi)),
        ("demo dosyasındaki turların toplamı DEMO satırlarıdır; bir yöntemde sipariş sayısı üç yerleşimde aynıdır",
         all(_yakin(a, z[ad_]) for y, x in dk.items() for ad, z in x.items() for ad_, a in hikaye.demo_toplam(v.demo["kollar"][y][ad]["turlar"]).items())
         and all(len({z["siparis"] for z in x.values()}) == 1 for x in dk.values())),
        ("gün gün saatler Y0'ın dolu arabadaki yol 0 ölçümüne toplanır; demo gününün saati o günkü ölçümdür",
         _yakin(k["demo"]["saatler_toplami"], v.o["D"]["Y0"].sonuc.kirilim[0][SAAT]) and abs(dk["D"]["Y0"]["gun_saat"] - k["demo"]["gun_saat"]) < 1e-6),
    ]


def korunum(v: Veri) -> None:
    baslik("KORUNUM")
    sonuc = denetimler(v)
    if bozuk := [ad for ad, tamam in sonuc if not tamam]:
        raise AssertionError("korunum bozuldu:\n  " + "\n  ".join(bozuk))
    for ad, _ in sonuc:
        print(f"  tuttu: {ad}")
    print("  koşu sırasında sınandı: her yerleşimde bir gün bir ürün bir gözde, bir gözde bir ürün, yalnız toplama gözleri; her kolun planlarında pencerenin her emir satırı tam bir kez "
          "(tutmasaydı koşu dururdu)")


BOLUMLER = (kesif, lumoda, goz_bedeli, parametreler, kalibrasyon, ana_tablo, yollar, manset, yillar, basamaklar, mesafe_yukseklik, karsilastirma, duyarlilik,
            tasima_bolumu, koridor, dolum, vardiya, hangisi_once, sahne, demo, sinirlar, korunum)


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

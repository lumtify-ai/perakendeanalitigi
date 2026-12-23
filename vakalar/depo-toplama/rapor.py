"""Depo Toplama dizisinin (6 yazı) yayımlanacak BÜTÜN sayıları buradan basılır.

    cd vakalar/depo-toplama
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m toplama_opt.kosucu kalibre manset duyarlilik sinir ucyil tam sonradan ayristir olc
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt

Yazıya yeni bir sayı girmeden önce buraya eklenir; `sayi_denetimi.py` yazılardaki her sayıyı `cikti/rapor.txt`'te
arar. Girdi yalnız `cikti/kosu.json` ve `cikti/demo.json`'dur (`kosucu.blok_olc`): bu dosya veriyi okumaz, kol
koşmaz. Dosyalar yoksa, başka kodla ya da veriyle yazılmışsa ya da korunum düşerse stdout'a tek satır gitmez,
mesaj stderr'e, çıkış 1.

Tanımlar:
- **Yol medyanı**: yazıların sayısı. Yol 0 yayımlanan dünyadır, "yayımlanan veride" diye anılır.
- **Fark**: kolun değeri eksi aynı yoldaki Lumoda'nınki; yol başına eşlenir, sonra medyanı alınır. Bu yüzden
  medyanların farkına ve parçaların medyanlarının toplamına tam eşit olmayabilir.
- **Koşul**: beş yolun her birinde geç mağaza emri ve geç online sipariş, ayrı ayrı, Lumoda'nınkini aşmaz.
- **Manşet**: koşulu geçen kollardan (K1–K5) saati en az olan.
- **İş / sıkışıklık**: sıkışıksız saat (aynı turlar, depoda başka kimse olmasa) ve saatin kalanı.
- **Sonra başlayan tur saati**: son vardiya bittiğinde ya da sonra BAŞLAYAN turların süresi. Vardiya bitmeden başlayıp
  sonraya taşan turu saymaz; vardiyadan sonra çalışılan saat VARDİYA SONRASI ÇALIŞMA bölümündedir.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import statistics
import sys
from collections.abc import Callable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd
from perakende_veri.lojistik import gizli
from perakende_veri.lojistik import sabitler as ls

from toplama_opt import ayristir, birlesim, hikaye, kosucu, olcu
from toplama_opt import kalibrasyon as kalibrasyon_kurali
from toplama_opt import sabitler as sb
from toplama_opt import sonradan as sonradan_kural

KOSU = Path(__file__).resolve().parent / "cikti" / "kosu.json"
KOLLAR = sb.KOL_SIRASI
ADLAR = {"K0": "K0 Lumoda", "K1": "K1 Sıra", "K2": "K2 Gruplama", "K3": "K3 Yakınlık", "K4": "K4 Kesim", "K5": "K5 Birleşik"}
GUNLER = ("pazartesi", "salı", "çarşamba", "perşembe", "cuma", "cumartesi", "pazar")
SAAT, IS, MESAI = "toplayici_saat", "sikisiksiz_saat", "mesai_sonrasi_saat"
MESAI_ASIYOR = "sonra başlayan tur saati Lumoda'yı aşıyor"
GEC_M, GEC_O = "kesimi_kacan_magaza", "kesimi_kacan_online"
PARCALAR = (("yürüme", "yurume_saat"), ("arama ve alma", "arama_alma_saat"), ("ayırma", "ayirma_saat"))
AYAR_ALANLARI = {"K2": ("n",), "K3": ("dalga_dk",), "K4": ("dalga_dk", "son_dk", "aksam_dalga_dk", "aksam_ertele"),
                 "K5": ("dalga_dk", "son_dk", "aksam_dalga_dk", "aksam_ertele", "yerel_tur")}
KURAL_ADLARI = {"bugunku": "bugünkü", "gece_once": "gece havuzu önce", "yalin_kesim": "yalın kesim"}
PLAN_ADLARI = {"K0": ADLAR["K0"], "K4": ADLAR["K4"], "K5": ADLAR["K5"], "yalin_kesim": "K5, yalın kesim", ayristir.DOLU: "dolu araba (geliş sırası)",
               birlesim.AD: "dolu araba, yalın kesim"}
OLCU_ADLARI = {"sonra_saat": "sonra çalışılan saat", "asim_saat": "vardiyasını aşan saat"}
BULUNMA = {0: "da", 1: "de", 2: "de", 3: "te", 4: "te"}  # yol numarasının eki
Yollar = dict[int, dict]


class Eksik(Exception):
    """Raporun dayandığı girdi yok ya da eski (stderr, çıkış 1)."""


# ---------------------------------------------------------------------------
# Biçim (rota raporunun kuralları)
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


def yd(x, ondalik: int = 2) -> str:
    """Yüzde, x zaten yüzde: 1,234 → %1,23; negatif → −%3,20."""
    if _yok(x):
        return "—"
    metin = s(x, ondalik)
    return "−%" + metin[1:] if metin.startswith("−") else "%" + metin


def yuzde(x) -> str:
    """İki ve bir ondalıkla: yazı ikisinden birini kullanır."""
    return f"{yd(x)} ≈ {yd(x, 1)}"


def isaretli(x, ondalik: int = 0) -> str:
    metin = s(x, ondalik)
    return metin if metin[0] in "−—" or _sifir_mi(metin) else "+" + metin


def saat(dk: float | None) -> str:
    """Günün dakikası → "15:03"; ertesi güne taşan "ertesi gün 00:05"."""
    if _yok(dk):
        return "—"
    gun, dk = divmod(math.floor(dk), 1440)
    return ("ertesi gün " if gun == 1 else "önceki gün " if gun == -1 else "") + f"{dk // 60:02d}:{dk % 60:02d}"


def tarih(kimlik: str) -> str:
    return f"{kimlik[:4]}-{kimlik[4:6]}-{kimlik[6:]}"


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


def med(o: Yollar, f: str | Callable[[dict], float]) -> float:
    """Alanın ya da yol başına hesabın yol medyanı."""
    return statistics.median(x[f] if isinstance(f, str) else f(x) for x in o.values())


def fark(o: Yollar, taban: Yollar, f: str | Callable[[dict], float] = SAAT, yuzde: bool = False) -> dict[int, float]:
    """Yol başına eşleşik fark (`yuzde`: tabanın yüzdesi)."""
    if set(o) != set(taban):
        raise Eksik(f"yollar farklı: {sorted(o)} ↔ {sorted(taban)}")
    al = (lambda x: x[f]) if isinstance(f, str) else f
    return {y: (al(o[y]) - al(taban[y])) * (100 / al(taban[y]) if yuzde else 1) for y in o}


def medf(*a, **k) -> float:
    return statistics.median(fark(*a, **k).values())


def sikisiklik(x: dict) -> float:
    return x[SAAT] - x[IS]


def bol(pay: str, payda: str, carp: float = 1) -> Callable[[dict], float]:
    return lambda x: carp * x[pay] / x[payda] if x[payda] else float("nan")


def basabas(farklar: dict[float, float]) -> float | None:
    """Saat farkının sıfır olduğu ayırma süresi (sn/satır), iki ölçüm arasında doğrusal; ilk değerde bile kazanç
    yoksa o değer, son değerde hâlâ kazanç varsa `None`."""
    noktalar = sorted(farklar.items())
    if noktalar[0][1] >= 0:
        return noktalar[0][0]
    for (x0, f0), (x1, f1) in zip(noktalar, noktalar[1:]):
        if f1 >= 0:
            return x0 + (x1 - x0) * f0 / (f0 - f1)
    return None


def kosul_metni(k: olcu.Kosul) -> str:
    if k.gecti:
        return "beş yolda da tutuyor"
    asim = [f"geç {ad} aşımı " + ", ".join(f"yol {y}'{BULUNMA[y]} +{s(n)}" for y, n in a.items())
            for ad, a in (("mağaza", k.asim_magaza), ("online", k.asim_online)) if a]
    return f"{k.tutan_yol}/{len(sb.YOLLAR)} yolda tutuyor; " + "; ".join(asim)


class Veri:
    def __init__(self, k: dict, demo: dict):
        def yollar(d):
            return {int(y): x for y, x in d.items()}

        self.k, self.demo = k, demo
        self.manset = {ad: yollar(k["manset"][ad]) for ad in KOLLAR}
        self.lum = self.manset["K0"]
        self.yillar = {yil: {ad: yollar(d[ad]) for ad in KOLLAR} for yil, d in sorted(k["yillar"].items())}
        self.ikibinuc = {ad: yollar(k["ikibinuc"][ad]) for ad in KOLLAR}
        self.duyarlilik = {ad: {float(x): yollar(o) for x, o in d.items()} for ad, d in k["duyarlilik"].items()}
        self.sinir = {int(n): yollar(o) for n, o in k["sinir"]["olcum"].items()}
        self.kosul = {ad: olcu.kosul_yollar(self.manset[ad], self.lum) for ad in KOLLAR[1:]}
        self.kol, self.gecen = olcu.manset_kolu(self.manset)
        self.gun = self.lum[0]["gun"]
        self.anlatilan = self.kol or "K5"  # manşet yoksa sahne, geç günler ve yıllar K5'i anlatır
        self.sinir_kolu = "K5" if self.anlatilan == "K1" else self.anlatilan  # K1 gruplamaz, sınır ona dokunmaz
        self.sonradan = {ad: {yil: yollar(o) for yil, o in sorted(d.items())} for ad, d in k["sonradan"]["manset"].items()}
        a = k["ayristir"]
        self.dolu = {yil: yollar(o) for yil, o in sorted(a["dolu_araba"]["yillar"].items())}
        self.dolu_23 = yollar(a["dolu_araba"]["kal"])
        self.calisma = {ad: {"2023": yollar(d["kal"]), **{yil: yollar(o) for yil, o in sorted(d["yillar"].items())}} for ad, d in (a["calisma"] | {birlesim.AD: k["birlesim"]["calisma"]}).items()}
        self.birlesim = {yil: yollar(o) for yil, o in sorted(k["birlesim"]["olcum"]["yillar"].items())}
        self.birlesim_23 = yollar(k["birlesim"]["olcum"]["kal"])
        self.gun_adlari = k["gecler"]["gun"]
        self.gecler = {ad: {"gec": yollar(d["gec"]), "uzun": yollar(d["uzun"]), "durum": d["durum"]}
                       for ad, d in k["gecler"]["kollar"].items()}


def oku(yol: Path) -> Veri:
    demo = yol.with_name("demo.json")
    for y in (yol, demo):
        if not y.exists():
            raise Eksik(f"{y} yok; önce: python -m toplama_opt.kosucu {' '.join(kosucu.BLOKLAR)}")
    k = json.loads(yol.read_text(encoding="utf-8"))
    eski = [ad for ad, x in kosucu.anahtarlar().items() if k["anahtarlar"].get(ad) != x]
    if eski:
        raise Eksik(f"{yol} eski: {', '.join(eski)} anahtarı bugünkünden farklı")
    return Veri(k, json.loads(demo.read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------
# Bölümler
# ---------------------------------------------------------------------------


def kesif(v: Veri) -> None:
    baslik("KEŞİF")
    for ad, etiket in (("kal", "kalibrasyon (2023; ayar yalnız yol 0'da seçilir)"), ("manset", "manşet (2024–2025, yollar 0–4)")):
        p = v.k["pencere"][ad]
        print(f"  {etiket}: {s(p['gun'])} gün; {s(p['emir'])} emir ({s(p['online'])} online sipariş, {s(p['emir'] - p['online'])} mağaza "
              f"emri), {s(p['satir'])} satır; günde {s(p['online'] / p['gun'])} online sipariş")
    print("  günler toplama günüdür: son vardiyadan sonra düşen sipariş ertesi günün işidir")


def lumoda(v: Veri) -> None:
    baslik("LUMODA")
    o, x = v.lum, v.lum[0]
    print("  K0 = Lumoda'nın yayımlanan planı: her emir kendi turlarında. Saatler yol medyanı; adet, tur ve metre yola bağlı değil")
    print(f"  toplayıcı saati {s(med(o, SAAT))} (günde {s(med(o, SAAT) / v.gun, 1)}); yayımlanan veride (yol 0) {s(x[SAAT])}")
    print(f"  saat: online {s(med(o, 'saat_online'))} ({yuzde(med(o, bol('saat_online', SAAT, 100)))}), mağaza {s(med(o, 'saat_magaza'))} "
          f"({yuzde(med(o, bol('saat_magaza', SAAT, 100)))})")
    print(f"  1–5 satırlı turların saatteki payı {yuzde(med(o, bol('saat_1_5', SAAT, 100)))}")
    print(f"  tek satırlı online sipariş {s(x['tek_satir_online'])} ({yuzde(100 * x['tek_satir_online'] / x['emir_online'])}); online tur "
          f"başına satır {s(x['satir_online'] / x['tur_online'], 2)}")
    print(f"  tur {s(x['tur'])} (online {s(x['tur_online'])}, mağaza {s(x['tur_magaza'])}); yürüyüş {s(x['yurume_m'] / 1000)} km, "
          f"günde {s(x['yurume_m'] / 1000 / v.gun, 1)} km")
    m, t, st = x["yurume_m"] - x["yurume_m_online"], x["tur_magaza"], x["satir"] - x["satir_online"]
    tablo(["yürüyüş", "tur başına m", "satır başına m"],
          [["bütün turlar", s(x["yurume_m"] / x["tur"], 1), s(x["yurume_m"] / x["satir"], 1)],
           ["online", s(x["yurume_m_online"] / x["tur_online"], 1), s(x["yurume_m_online"] / x["satir_online"], 1)],
           ["mağaza", s(m / t, 1), s(m / st, 1)]])
    print(f"  geç mağaza emri {s(med(o, GEC_M))}, geç online sipariş {s(med(o, GEC_O))} (yayımlanan veride {s(x[GEC_M])} ve {s(x[GEC_O])})")
    alt("Günün saatine göre düşen online sipariş")
    print("  toplama gününe değil düştüğü takvim saatine göre")
    tablo(["saat", "sipariş", "günde", "pay"], [[f"{h:02d}:00", s(n), s(n / v.gun, 1), yd(100 * n / x["emir_online"], 1)]
                                                 for h, n in enumerate(x["saat_online_siparis"])])
    alt("Haftanın günleri (gün başına)")
    tablo(["gün", "gün sayısı", "saat", "tur", "online sipariş", "mağaza emri"],
          [_hafta(o, [i], ad) for i, ad in enumerate(GUNLER)] + [_hafta(o, range(1, 7), "pazartesi dışı")])


def _hafta(o: Yollar, gunler, ad: str) -> list[str]:
    n = sum(o[0]["hafta_gun"][i] for i in gunler)

    def f(alan):
        return med(o, lambda x: sum(x[alan][i] for i in gunler)) / n if n else None
    return [ad, s(n), *(s(f(a), 1) for a in ("hafta_saat", "hafta_tur", "hafta_online", "hafta_magaza"))]


def parcalar(v: Veri) -> None:
    baslik("SÜRENİN PARÇALARI")
    print("  toplayıcı saati = yürüme + arama ve alma + ayırma + sıkışıklık. İlk üçü sıkışıksız süredir; sıkışıklık saatin kalanı.")
    print("  yol medyanı; pay, yol başına payın medyanı. Medyanlar tam toplanmayabilir, yol başına toplanır (KORUNUM)")
    f = [*((ad, alan) for ad, alan in PARCALAR), ("sıkışıklık", sikisiklik)]
    satir = []
    for ad, o in v.manset.items():
        r = [ADLAR[ad]]
        for _, a in f:
            pay = med(o, lambda x, a=a: 100 * (x[a] if isinstance(a, str) else a(x)) / x[SAAT])
            r.append(f"{s(med(o, a))} ({yd(pay, 1)})")
        satir.append([*r, s(med(o, IS)), s(med(o, SAAT))])
    tablo(["kol", *(ad for ad, _ in f), "sıkışıksız", "saat"], satir)
    sikisiklik_nedeni(v)


def sikisiklik_nedeni(v: Veri) -> None:
    alt("Sıkışıklık neden değişiyor")
    print("  tur başına aktif: tur başlarken turda olan kişi, turların ortalaması. Kalabalığın ölçüsü değildir: online turlar azalınca kalabalık "
          "pazartesinin ve mağazanın turları ortalamada ağır basar")
    print("  zaman ort. turda: toplam tur saati / takvim saati (günde 24), yani rastgele bir anda turda olan kişi. Oran: sıkışıksız bir saatlik işe "
          "binen sıkışıklık saati")
    print("  azalma ikiye ayrılır: Lumoda'nın oranıyla işin azalması, kalanı oranın değişmesi (yol başına, sonra medyan)")

    def oran(x):
        return sikisiklik(x) / x[IS]

    def iki(o):
        return {y: ((o[y][IS] - v.lum[y][IS]) * oran(v.lum[y]), (oran(o[y]) - oran(v.lum[y])) * o[y][IS]) for y in o}
    tablo(["kol", "tur başına aktif", "zaman ort. turda", "sıkışıklık saat", "oran", "Lumoda'dan fark", "işin azalmasından", "oranın değişmesinden"],
          [[ADLAR[ad], s(med(o, bol("aktif_toplam", "tur")), 1), s(med(o, bol(SAAT, "gun")) / 24, 1), s(med(o, sikisiklik)), s(med(o, oran), 2), isaretli(medf(o, v.lum, sikisiklik)),
            *(isaretli(statistics.median(x[i] for x in iki(o).values())) for i in (0, 1))] for ad, o in v.manset.items()])
    print("  pazartesiler ve öbür günler, yol 0:")
    satir = []
    for ad, g in v.gecler.items():
        d = g["durum"]
        for etiket, secim in (("pazartesi", _pazartesiler(v)), ("öbür günler", [i for i in range(len(v.gun_adlari)) if i not in set(_pazartesiler(v))])):
            tur, saat_, is_ = (sum(d[a][i] for i in secim) for a in ("tur", "saat", "sikisiksiz"))
            satir.append([ADLAR[ad], etiket, s(sum(d["aktif"][i] for i in secim) / tur, 1), s(saat_ / len(secim) / 24, 1), s(saat_), s(saat_ - is_), s((saat_ - is_) / is_, 2)])
    tablo(["kol", "gün", "tur başına aktif", "zaman ort. turda", "saat", "sıkışıklık saat", "oran"], satir)


def _pazartesiler(v: Veri) -> list[int]:
    return [i for i, g in enumerate(v.gun_adlari) if date.fromisoformat(g).weekday() == 0]


def _deger(x) -> str:
    if isinstance(x, bool):
        return "evet" if x else "hayır"
    if isinstance(x, list):
        return ", ".join(map(_deger, x))
    return x if isinstance(x, str) else str(x) if isinstance(x, int) and x > 10**6 else s(x, 0 if float(x).is_integer() else 2)


def parametreler(v: Veri) -> None:
    baslik("PARAMETRELER")
    for ad, x in v.k["parametreler"].items():
        if ad != "TAM_TOHUM":
            print(f"  {ad}: {_deger(x)}")
    alt("Verinin motorundan (perakende_veri)")
    print(f"  araba {s(ls.ARABA_HACMI_DM3)} dm³; yürüme {s(ls.YURUME_HIZI, 1)} m/sn")
    print("  arama süresinin ortancası (1. seviye zemin; her satırınki bunun çevresinde rastgele), satır başına sn: " + ", ".join(f"{k}. seviye {s(x, 1)}" for k, x in sorted(gizli.ARAMA_SN.items()))
          + f"; alma süresi, adet başına {s(ls.ADET_ALMA_SN, 1)} sn")
    print(f"  kesim saatleri: online sipariş {saat(ls.ONLINE_KESIM_DK)} (bu saatten önce düşen aynı gün, sonra düşen ertesi gün); mağaza emri "
          f"{saat(ls.DEPO_HAZIR_DK)} ({saat(ls.MAGAZA_EMIR_DUSME_DK)}'da düşer)")
    print(f"  kargo aracı online siparişleri günde bir kez, kesim saatinde ({saat(ls.ONLINE_KESIM_DK)}) alır: kesimden önce toplanan sipariş o saate kadar bekler")


def ayar_metni(ad: str, a: dict) -> str:
    return ", ".join(f"{x} {_deger(a[x])}" for x in AYAR_ALANLARI.get(ad, ())) or "ayarı yok"


def kalibrasyon(v: Veri) -> None:
    baslik("KALİBRASYON")
    k, lum = v.k["kalibrasyon"]["kollar"], v.k["kalibrasyon"]["lumoda"]
    print(f"  2023, yol 0. Kural: iki geç sayısı da Lumoda'nınkinin en çok {yd(100 * sb.GEC_PAYI, 0)}'i olan ayarlardan az bedellisi; yoksa "
          "iki oranın büyüğü en az olan (pay tutmadı)")
    print(f"  bedel yalnız seçimde kullanılır: saat, son vardiyadan sonra başlayan turlarda {s(sb.MESAI_KATI, 1)} kat sayılır (vardiya bitmeden başlayıp sonraya "
          "taşan tur bu ölçüde yoktur; yeni ölçüyle denetimi VARDİYA SONRASI ÇALIŞMA'dadır)")
    print(f"  Lumoda: {s(lum[SAAT])} saat, sonra başlayan tur saati {s(lum[MESAI], 1)}, geç mağaza {s(lum[GEC_M])}, geç online {s(lum[GEC_O])}")
    for ad, d in k.items():
        alt(ADLAR[ad])
        sec = d["tablo"][d["konum"]]
        print(f"  seçilen: {ayar_metni(ad, d['ayar'])}; {s(sec['saat'])} saat; pay {'tuttu' if d['pay_tuttu'] else 'tutmadı'}"
              + (f"; {MESAI_ASIYOR}" if sec["mesai_saat"] > lum[MESAI] else ""))
        tablo([*AYAR_ALANLARI[ad], "saat", "sonra başlayan tur saati", "bedel", "geç mağaza", "oranı", "geç online", "oranı", ""],
              [[*(_deger(r[x]) for x in AYAR_ALANLARI[ad]), s(r["saat"]), s(r["mesai_saat"], 1), s(r["bedel"]), s(r["gec_magaza"]), s(r["oran_magaza"], 2),
                s(r["gec_online"]), s(r["oran_online"], 2), "seçilen" if i == d["konum"] else ""] for i, r in enumerate(d["tablo"])])
        if ad == "K3":
            alt("K3: dalga uzayınca saatin parçaları")
            tablo(["dalga_dk", "online tur", "yürüme saat", "saatteki payı", "sıkışıksız iş", "sıkışıklık", "saat"],
                  [[s(x["dalga_dk"]), s(o["tur_online"]), s(o["yurume_saat"]), yd(100 * o["yurume_saat"] / o[SAAT], 1), s(o[IS]), s(sikisiklik(o)), s(o[SAAT])]
                   for x in v.k["dalgalar"] for o in (x["olcum"],)])
            a, b = (v.k["dalgalar"][i]["olcum"] for i in (0, -1))
            print(f"  en kısadan en uzuna: yürüme {isaretli(b['yurume_saat'] - a['yurume_saat'])} ({yd(100 * (b['yurume_saat'] / a['yurume_saat'] - 1), 1)}), sıkışıksız iş "
                  f"{isaretli(b[IS] - a[IS])}, sıkışıklık {isaretli(sikisiklik(b) - sikisiklik(a))}, saat {isaretli(b[SAAT] - a[SAAT])} ({yd(100 * (b[SAAT] / a[SAAT] - 1), 1)})")


def ana_satiri(ad: str, o: Yollar, lum: Yollar) -> list[str]:
    return [ad, s(med(o, SAAT)), s(med(o, bol("yurume_m", "gun", .001)) * o[0]["gun"]), s(med(o, "tur")),
            s(med(o, bol("emir_online", "tur_online")), 2), s(med(o, bol("aktif_toplam", "tur")), 1), s(med(o, "bekleme_saat")), s(med(o, "mesai_sonrasi_tur")),
            s(med(o, "mesai_sonrasi_saat")), s(med(o, GEC_M)), s(med(o, GEC_O)), isaretli(medf(o, lum)), yd(medf(o, lum, yuzde=True)),
            f"{olcu.kosul_yollar(o, lum).tutan_yol}/{len(o)}"]


ANA_BASLIK = ["kol", "saat", "yürüyüş km", "tur", "sipariş/tur", "aktif toplayıcı", "bekleme saat", "sonra başlayan tur", "sonra başlayan tur saati", "geç mağaza", "geç online",
              "fark saat", "fark", "tutan yol"]


def notlar(v: Veri, ad: str) -> str:
    d = v.k["kalibrasyon"]["kollar"].get(ad)
    return "; ".join(x for x, var in (("2023'te pay tutmadı", d and not d["pay_tuttu"]),
                                      (MESAI_ASIYOR, med(v.manset[ad], MESAI) > med(v.lum, MESAI))) if var)


def ana_tablo(v: Veri) -> None:
    baslik("ANA TABLO")
    print("  manşet penceresi, yol medyanı. sonra başlayan: son vardiya bittiğinde ya da sonra başlayan tur, vardiyadan sonraya taşanı saymaz (VARDİYA SONRASI ÇALIŞMA); sipariş/tur online turlarda; "
          "bekleme toplayıcının vardiya başından ya da önceki turundan sıradaki turuna kadar boş beklediği süredir, saate girmez; son turundan sonraki süre sayılmaz")
    print("  aktif toplayıcı: tur başlarken turda olan kişi, tur başına ortalama; kalabalığın ölçüsü değildir (Sıkışıklık neden değişiyor)")
    tablo([*ANA_BASLIK, "not"], [[*ana_satiri(ADLAR[ad], o, v.lum), notlar(v, ad)] for ad, o in v.manset.items()])


def yollar_bolumu(v: Veri) -> None:
    baslik("YOLLAR")
    for ad, o in v.manset.items():
        alt(ADLAR[ad])
        f, y = fark(o, v.lum), fark(o, v.lum, yuzde=True)
        tablo(["yol", "saat", "sıkışıksız", "fark", "fark %", "geç mağaza", "geç online"],
              [[str(i), s(x[SAAT]), s(x[IS]), isaretli(f[i]), yd(y[i]), s(x[GEC_M]), s(x[GEC_O])] for i, x in o.items()])


def bolunme(o: Yollar, taban: Yollar) -> str:
    """Saat farkının işi ve sıkışıklığı, yol başına eşleşik farkın medyanı."""
    pay = statistics.median(100 * (o[y][IS] - taban[y][IS]) / f if (f := o[y][SAAT] - taban[y][SAAT]) else float("nan") for y in o)
    return f"iş {isaretli(medf(o, taban, IS))} saat, sıkışıklık {isaretli(medf(o, taban, sikisiklik))} saat; işin payı {yd(pay, 1)}"


def fark_satirlari(v: Veri, o: Yollar, taban: Yollar) -> None:
    """Saat farkı, işe ve sıkışıklığa bölünmüş; hepsi yol başına eşleşik farkın medyanı."""
    n = o[0]["gun"]
    print(f"  fark {s(medf(o, taban))} saat ({yuzde(medf(o, taban, yuzde=True))}), günde {s(medf(o, taban) / n, 1)} saat")
    print(f"  farkın bölünmesi: {bolunme(o, taban)}")
    print("  işin parçaları: " + ", ".join(f"{ad} {isaretli(medf(o, taban, alan))}" for ad, alan in PARCALAR) + " saat")


def manset(v: Veri) -> None:
    baslik("MANŞET")
    if v.kol:
        o = v.manset[v.kol]
        print(f"  manşet kolu: {ADLAR[v.kol]}; {s(med(o, SAAT))} saat, Lumoda {s(med(v.lum, SAAT))}")
        fark_satirlari(v, o, v.lum)

        def zamli(x):
            return x[SAAT] + (sb.MESAI_KATI - 1) * x[MESAI]
        print(f"  ikincil: sonra başlayan turların saati {s(sb.MESAI_KATI, 1)} sayılsa fark {s(medf(o, v.lum, zamli))} saat ({yuzde(medf(o, v.lum, zamli, yuzde=True))})")
        f, y = fark(o, v.lum), fark(o, v.lum, yuzde=True)
        print("  yol yol: " + "; ".join(f"yol {i} {isaretli(f[i])} saat ({yd(y[i])})" for i in f))
        print(f"  yayımlanan veride (yol 0): {s(o[0][SAAT])} saat, Lumoda {s(v.lum[0][SAAT])}")
        print(f"  koşulu geçen kollar (az saatliden): {', '.join(v.gecen)}")
    else:
        print("  koşulu geçen kol yok: bu koşulla kazanç yok")
    for ad, k in v.kosul.items():
        print(f"  {ADLAR[ad]}: {kosul_metni(k)}; fark {isaretli(medf(v.manset[ad], v.lum))} saat ({yd(medf(v.manset[ad], v.lum, yuzde=True))})")


def yillar(v: Veri) -> None:
    baslik("YILLAR")
    kollar = list(dict.fromkeys(("K0", v.anlatilan, "K5")))
    for yil, d in v.yillar.items():
        alt(f"{yil} ({s(d['K0'][0]['gun'])} gün)")
        tablo(ANA_BASLIK, [ana_satiri(ADLAR[ad], d[ad], d["K0"]) for ad in kollar])
        for ad in kollar[1:]:
            print(f"  {ADLAR[ad]}: {kosul_metni(olcu.kosul_yollar(d[ad], d['K0']))}")
            print(f"  {ADLAR[ad]}, sonra başlayan tur saati Lumoda'ya göre: " + "; ".join(
                f"yol {y} {isaretli(o[MESAI] - d['K0'][y][MESAI])}" for y, o in d[ad].items()))
        gunler = [i for i, g in enumerate(v.gun_adlari) if g.startswith(str(yil))]
        x = v.gecler[v.anlatilan]["durum"]
        mesai, son = (sum(x[a][i] or 0 for i in gunler) for a in ("mesai_saat", "mesai_son_dalga"))
        print(f"  {ADLAR[v.anlatilan]}, sonra başlayan tur saati (yol 0): {s(mesai)}; bunun {s(son)} saati ({yd(100 * son / mesai if mesai else None, 1)}) vardiya bitiminden bir "
              "dakika önceki son kapanışta serbest kalan turların")


DURUM_BASLIK = ["gün", "", "kol", "geç online", "geç mağaza", "gece havuzu", "geç kalanı", "havuz saat", "mağaza saat", "kadro saat", "havuzun ilki",
                "havuzun sonu", "önce mağaza saat", "önce gündüz siparişi", "öncelikli mağaza turu"]
DURUM_ALANLARI = ("gec", "gec_magaza", "gece", "gece_gec", "gece_saat", "magaza_saat", "kadro_saat", "gece_ilk", "gece_son", "once_magaza_saat",
                  "once_gunduz", "oncelik_payi")
EN_GEC, KOTU = 10, 5  # yoğunlaşma tablosunun ve yıl farkının gün sayısı


def _durum_hucreleri(d: dict) -> list[str]:
    ek = {"gece_ilk": saat, "gece_son": saat, "oncelik_payi": lambda x: yd(None if x is None else 100 * x, 0)}
    return [ek[a](d[a]) if a in ek else s(d[a], 1 if a.endswith("saat") else 0) for a in DURUM_ALANLARI]


def _en_cok(x: list[int], n: int, secim=None) -> list[int]:
    """En büyük `n` değerin yerleri, sıfırlar hariç (eşitlikte erken gün)."""
    return [i for i in sorted(secim if secim is not None else range(len(x)), key=lambda i: (-x[i], i))[:n] if x[i] > 0]


def _yogunlasma(v: Veri, ad: str, donem: str, secim: list[int]) -> list[str]:
    g = v.gecler[ad]
    top = {y: sum(x[i] for i in secim) for y, x in g["gec"].items()}
    pay = [100 * sum(x[i] for i in _en_cok(x, EN_GEC, secim)) / top[y] if top[y] else float("nan") for y, x in g["gec"].items()]
    pzt = set(_pazartesiler(v))
    pzt_pay = [100 * sum(x[i] for i in secim if i in pzt) / top[y] if top[y] else float("nan") for y, x in g["gec"].items()]
    bos = [sum(x[i] == 0 for i in secim) for x in g["gec"].values()]
    r = [ADLAR[ad], donem, s(statistics.median(top.values())), yd(statistics.median(pay), 1), yd(statistics.median(pzt_pay), 1), s(statistics.median(bos))]
    if not (en := _en_cok(g["gec"][0], 1, secim)):
        return [*r, "—", "—", "—", "—"]
    online = g["durum"]["online"]
    return [*r, tarih(v.gun_adlari[en[0]]), s(g["gec"][0][en[0]]), s(online[en[0]]), s(online[en[0]] / statistics.median(online), 2)]


def gec_siparisler(v: Veri) -> None:
    baslik("GEÇ SİPARİŞLER")
    kol, n = v.anlatilan, len(v.gun_adlari)
    yil = {y: [i for i, g in enumerate(v.gun_adlari) if g.startswith(y)] for y in v.yillar}
    print("  geç online siparişler, toplandıkları güne yazılır; sayılar yol başına, sonra medyan. En geç gün yol 0'dandır; katı, o günün online "
          "siparişinin medyan güne oranı")
    tablo(["kol", "dönem", "geç online", f"en geç {EN_GEC} günün payı", "pazartesilerin payı", "geçi olmayan gün", "en geç gün", "geç", "online", "katı"],
          [_yogunlasma(v, ad, d, x) for ad in v.gecler for d, x in (("iki yıl", list(range(n))), *yil.items())])

    k5, k0 = v.gecler[kol], v.gecler["K0"]
    sinir_dk = sb.GEC_DK_SINIRLARI[-1]
    alt(f"Kesimden {sinir_dk} dakikadan uzun süre önce düşmüş geç siparişler")
    for ad, g in v.gecler.items():
        uzun = statistics.median(map(sum, g["uzun"].values()))
        ilk = _en_cok(g["gec"][0], EN_GEC)
        u = g["uzun"][0]
        print(f"  {ADLAR[ad]}: {s(uzun)}; yol 0'da {s(sum(u))}, en geç {EN_GEC} günde {s(sum(u[i] for i in ilk))}; açılışta zaten bekleyen "
              f"{s(sum(g['durum']['gece_gec']))}")

    gunler = _en_cok(k5["gec"][0], EN_GEC)
    alt(f"{ADLAR[kol]} için en geç {len(gunler)} gün, yol 0")
    print(f"  gece havuzu: ilk vardiya açıldığında bekleyen online siparişler. Saatler ölçülen toplayıcı saatidir; kadro {saat(ls.ONLINE_KESIM_DK)}'ya "
          "kadar vardiyadaki kişi saati")
    print("  önce: gece havuzunun sonuncusu başlamadan başlamış iş. Öncelikli mağaza turu: planda bütün gece havuzunun önüne konmuş mağaza turlarının payı")
    satir = [[tarih(v.gun_adlari[i]) if ad == "K0" else "", GUNLER[date.fromisoformat(v.gun_adlari[i]).weekday()] if ad == "K0" else "", ADLAR[ad],
              *_durum_hucreleri({a: g["durum"][a][i] for a in DURUM_ALANLARI})] for i in gunler for ad, g in v.gecler.items()]
    obur = [i for i in _pazartesiler(v) if i not in gunler]
    for ad, g in v.gecler.items():
        d = {a: statistics.median(x) if (x := [g["durum"][a][i] for i in obur if g["durum"][a][i] is not None]) else None for a in DURUM_ALANLARI}
        satir.append([f"öbür {s(len(obur))}" if ad == "K0" else "", "pazartesi, medyan" if ad == "K0" else "", ADLAR[ad], *_durum_hucreleri(d)])
    tablo(DURUM_BASLIK, satir)
    d = k5["durum"]
    tek = sum(d["gece_saat"][i] <= d["kadro_saat"][i] for i in gunler)
    birlikte = sum(d["gece_saat"][i] + d["magaza_saat"][i] <= d["kadro_saat"][i] for i in gunler)
    print(f"  {ADLAR[kol]}, {saat(ls.ONLINE_KESIM_DK)}'ya kadarki kadroya (saat toplamı olarak): geceden bekleyen havuz tek başına sığar: {tek}/{len(gunler)} gün; "
          f"mağaza işiyle birlikte sığar: {birlikte}/{len(gunler)} gün")
    print("  bu günlerin toplamı: " + "; ".join(
        f"{ADLAR[ad]} geç online {s(sum(g['durum']['gec'][i] for i in gunler))} (gece havuzundan {s(sum(g['durum']['gece_gec'][i] for i in gunler))}), "
        f"geç mağaza {s(sum(g['durum']['gec_magaza'][i] for i in gunler))}" for ad, g in v.gecler.items()))

    for y, secim in yil.items():
        alt(f"{y}: {ADLAR[kol]} ile Lumoda'nın farkı hangi günlerden")
        f = {yol: [k5["gec"][yol][i] - k0["gec"][yol][i] for i in range(n)] for yol in sb.YOLLAR}
        orta = [statistics.median(f[yol][i] for yol in sb.YOLLAR) for i in range(n)]
        kotu, iyi = _en_cok(orta, KOTU, secim), _en_cok([-x for x in orta], KOTU, secim)
        print(f"  gün gün fark, yol medyanı: en çok geri kaldığı ve en çok öne geçtiği {KOTU} gün")
        tablo(["gün", "", "K0 geç", f"{kol} geç", "fark"],
              [[tarih(v.gun_adlari[i]), GUNLER[date.fromisoformat(v.gun_adlari[i]).weekday()],
                *(s(statistics.median(g["gec"][yol][i] for yol in sb.YOLLAR)) for g in (k0, k5)), isaretli(orta[i])] for i in [*kotu, *iyi]])
        print(f"  yol yol: geri kaldığı ilk {len(kotu)} gün, yılın kalanı, toplam")
        tablo(["yol", f"ilk {len(kotu)} gün", "yılın kalanı", "toplam"],
              [[str(yol), isaretli(a := sum(x[i] for i in kotu)), isaretli(sum(x[i] for i in secim) - a), isaretli(sum(x[i] for i in secim))]
               for yol, x in f.items()])


def kol_bolumu(v: Veri, ad: str) -> None:
    baslik(ad)
    o, onceki = v.manset[ad], KOLLAR[KOLLAR.index(ad) - 1]
    print(f"  {ADLAR[ad]}: {ayar_metni(ad, v.k['ayarlar'][ad])}")
    print(f"  koşul: {kosul_metni(v.kosul[ad])}")
    for taban in dict.fromkeys(("K0", onceki)):
        alt(f"{ad} − {ADLAR[taban]}")
        fark_satirlari(v, o, v.manset[taban])
        t = v.manset[taban]
        print(f"  yürüyüş {isaretli(medf(o, t, 'yurume_m') / 1000)} km ({yd(medf(o, t, 'yurume_m', yuzde=True))}); tur {isaretli(medf(o, t, 'tur'))}; "
              f"geç mağaza {isaretli(medf(o, t, GEC_M))}, geç online {isaretli(medf(o, t, GEC_O))}")
    alt(f"{ad}: geç online siparişler")
    for a in ("K0", ad):
        gec_dagilimi(v.manset[a], ADLAR[a], v.k["doluluk"]["dusme"])


def gec_dagilimi(o: Yollar, ad: str, dusen: list[int]) -> None:
    print(f"  {ad}: {s(med(o, GEC_O))} geç; düştüğü dakika tek başına toplanmaya başlayıp yine geç kalan {s(med(o, 'yapisal_gec'))}")
    sinir = sb.GEC_DK_SINIRLARI
    etiket = [f"en çok {sinir[0]} dk", *(f"{b} dk" if b == a + 1 else f"{a + 1}–{b} dk" for a, b in zip(sinir, sinir[1:])),
              f"{sinir[-1]} dk'dan çok"]
    n = [med(o, lambda x, i=i: x["gec_kalan_dk"][i]) for i in range(len(etiket))]
    print("    düşme ile kesim arası: " + "; ".join(f"{e} {s(x)}" for e, x in zip(etiket, n)))
    print("    o aralıkta düşen siparişten geç kalan pay: " + "; ".join(f"{e} {yd(100 * x / y if y else None, 1)} ({s(y)} siparişte)"
                                                                         for e, x, y in zip(etiket, n, dusen)))


def duyarlilik(v: Veri) -> None:
    baslik("DUYARLILIK")
    print("  ayırma süresi (sn/satır) değişir, planlar aynı kalır; başabaş, farkın yol medyanı üstünde doğrusal ara değerdir")
    for ad, d in v.duyarlilik.items():
        alt(ADLAR[ad])
        f = {x: medf(o, v.lum) for x, o in d.items()}
        b = basabas(f)
        ust = max(f)
        print("  " + (f"başabaş {s(ust)} sn'nin üstünde: {s(ust)} sn'de bile fark {isaretli(f[ust])} saat" if b is None else
                      "hiçbir değerde kazanç yok" if f[min(f)] >= 0 else f"başabaş: satır başına {s(b, 1)} sn"))
        tablo(["sn/satır", "saat", "fark saat", "fark", "geç mağaza", "geç online", "koşul"],
              [[s(x), s(med(o, SAAT)), isaretli(f[x]), yuzde(medf(o, v.lum, yuzde=True)), s(med(o, GEC_M)), s(med(o, GEC_O)),
                kosul_metni(olcu.kosul_yollar(o, v.lum))] for x, o in d.items()])


def doluluk(v: Veri) -> None:
    baslik("ARABANIN DOLULUĞU")
    print(f"  online turlar, taşıdıkları sipariş sayısına göre; yola bağlı değil (bir turda en çok {sb.EN_COK_SIPARIS})")
    for ad, n in v.k["doluluk"].items():
        if ad == "dusme":
            continue
        tur, ust = sum(n), min(v.k["ayarlar"][ad]["n"], sb.EN_COK_SIPARIS) if ad == "K2" else sb.EN_COK_SIPARIS
        siparis = sum(i * x for i, x in enumerate(n))
        print(f"  {ADLAR[ad]}: {s(tur)} online tur; tam {ust} siparişle {s(n[ust])} (turların {yuzde(100 * n[ust] / tur)}, siparişlerin "
              f"{yuzde(100 * ust * n[ust] / siparis)}); daha azıyla {s(tur - n[ust])}, tek siparişli {s(n[1])}")


def sinir(v: Veri) -> None:
    baslik("SINIR")
    ad = v.k["sinir"]["kol"]
    if v.kol == "K1":
        print("  manşet kolu K1 gruplamaz, sipariş sınırı ona dokunmaz: sınır K5'te ölçüldü")
    print(f"  {ADLAR[ad]}, bir turda en çok bu kadar siparişle yeniden planlandı, başka her şey aynı; manşeti seçmez (sınır {sb.EN_COK_SIPARIS})")
    tablo(["en çok", *ANA_BASLIK[1:]], [ana_satiri(s(n), o, v.lum) for n, o in v.sinir.items()])


def uzaklik(v: Veri) -> None:
    baslik("TAM ÇÖZÜME UZAKLIK")
    t = v.k["tam"]
    o = t["ornek"]
    n = [r["siparis"] for r in o]
    print(f"  manşet penceresinden {s(len(o))} küçük havuz ({min(n)}–{max(n)} sipariş), bir turda en çok 4 sipariş; planlanan süreyle, ölçülenle değil")
    kanitli = sum(r["optimal"] for r in o)
    print(f"  tam çözümü kanıtlı havuz {s(kanitli)}" + ("; kalanında karşılaştırma eldeki en iyi çözümle" if kanitli < len(o) else ""))
    for ad, etiket in (("K3", "yakınlık (K3)"), ("K5", "yerel aramayla (K5)")):
        print(f"  {etiket}: tam çözümden ortalama {yuzde(t['ortalama'][ad])}, en kötü {yuzde(t['en_kotu'][ad])} uzun; "
              f"{s(sum(r[ad] < 1e-6 for r in o))} havuzda tam çözümün kendisi")


def sahne(v: Veri) -> None:
    baslik("SAHNE")
    d = v.k["sahne"]
    print(f"  gün: {tarih(d['gun'])} pazartesi, yol 0; {s(d['pazartesi'])} pazartesiden online sipariş sayısı medyana en yakını "
          f"({s(d['online'])}; medyan {s(d['medyan_online'], 1)})")
    print(f"  açılış {saat(d['vardiya_bas'])}; vardiyalar: "
          + "; ".join(f"{x['vardiya']} {saat(x['bas_dk'])}–{saat(x['bit_dk'])} {s(x['kisi'])} kişi" for x in d["kadro"]))
    print(f"  açılışta {s(d['kadro_ilk'])} toplayıcı, {s(d['magaza_emri'])} mağaza emri, geceden bekleyen {s(d['gece_bekleyen'])} online sipariş")
    for ad, x in d["kollar"].items():
        alt(f"o gün, {ADLAR[ad]}")
        print(f"  {s(x['tur'])} tur (online {s(x['tur_online'])}, mağaza {s(x['tur_magaza'])}), {s(x['saat'], 1)} saat (online {s(x['saat_online'], 1)}, "
              f"mağaza {s(x['saat_magaza'], 1)}), {s(x['metre'] / 1000, 1)} km; online turda {s(x['siparis_tur'], 2)} sipariş")
        print(f"  açılış dakikasında başlayan tur: mağaza {s(x['acilista_magaza'])}, online {s(x['acilista_online'])}; ilk mağaza turu "
              f"{saat(x['ilk_magaza_bas'])}, son mağaza turu biter {saat(x['son_magaza_bit'])}")
        print(f"  ilk online tur {saat(x['ilk_online_bas'])}; geceden bekleyenlerin sonuncusu başlar {saat(x['gece_son_bas'])}; gündüz düşen sipariş "
              f"toplanmaya başlayana kadar medyan {s(x['gunduz_bekleme_medyan_dk'], 1)}, en çok {s(x['gunduz_bekleme_en_uzun_dk'], 1)} dk bekler")
        print(f"  geç mağaza emri {s(x['gec_magaza'])}, geç online sipariş {s(x['gec_online'])}")
    o = d["ornek"]
    alt("Yan yana gözler, ayrı turlar")
    if o is None:
        print("  o gün örnek yok")
        return
    print(f"  aynı saatte düşen, aynı koridorda en çok {hikaye.YAKIN_RAF} raf arayla duran, tek satırlı en az üç sipariş: o gün "
          f"{s(d['ornek_kume'])} küme; en kalabalığı {s(o['kume_boyu'])} sipariş, saat {o['saat']:02d}:00–{o['saat']:02d}:59, koridor {o['koridor']}")
    tablo(["sipariş", "göz", "raf", "adet", "toplayıcı", "düştü", "başladı", "süre dk", "yürüyüş m"],
          [[r["emir"], r["goz"], s(r["raf"]), s(r["adet"]), r["toplayici"], saat(r["dusme_dk"]), saat(r["bas_dk"]), s(r["sure_dk"], 1), s(r["metre"], 1)]
           for r in o["siparisler"]])
    n = len(o["siparisler"])
    print(f"  tabloda {'hepsi' if n == o['kume_boyu'] else f'düşme sırasıyla ilk {n} sipariş'} var; bir tura en çok {sb.EN_COK_SIPARIS} sipariş ve "
          f"{s(ls.ARABA_HACMI_DM3)} dm³ sığar")
    print(f"  Lumoda'da ayrı ayrı: {s(o['ayri_metre'], 1)} m, {s(o['ayri_dk'], 1)} dk")
    print(f"  bu {n} sipariş tek turda: en erken {saat(o['birlikte_en_erken_dk'])} başlar (sonuncusu o an düşer), ilk sipariş bunun için {s(o['birlikte_ilk_bekler_dk'])} dk "
          f"bekler; toplam {s(o['birlikte_hacim'], 1)} dm³, arabaya sığar")
    print(f"  tek turun yolu: {s(o['birlikte_metre'], 1)} m en kısa yürüyüş ({s(o['birlikte_yurume_sn'])} sn, 1 m/sn'yle), ayırma "
          f"{s(o['birlikte_ayirma_sn'])} sn; arama ve alma iki durumda da aynı, burada yok")
    print(f"  kümenin {s(o['kume_boyu'])} siparişi kaç ayrı tura dağılıyor: "
          + "; ".join(f"{ADLAR[ad]} {s(x['tur'])} (en çok {s(x['en_cok'])} sipariş bir arada{'' if x['an'] is None else f"; {s(x['an'])} ayrı anda serbest"})" for ad, x in o["dagilim"].items()))
    for t in o["manset"]:
        print(f"  {ADLAR[d['kol']]}: bu siparişlerden {s(t['ornekten'])}, başlangıcı {saat(t['bas_dk'])} olan turda; tur {s(t['siparis'])} sipariş, {s(t['satir'])} satır, "
              f"{s(t['metre'], 1)} m, {s(t['sure_dk'], 1)} dk")


def demo(v: Veri) -> None:
    baslik("DEMO")
    d = v.k["demo"]
    print(f"  gün: {tarih(d['gun'])}, yol 0; {s(d['hafta_ici_gun'])} hafta içi günden online sipariş sayısı medyana en yakını ({s(d['online'])}; medyan "
          f"{s(d['medyan_online'], 1)})")
    print(f"  saat {d['saat']:02d}:00–{d['saat']:02d}:59: gündüz saatlerinden düşen sipariş sayısı medyana en yakını ({s(d['saatteki_siparis'])}; medyan "
          f"{s(d['saat_medyani'], 1)}). Turlar, o saat içinde serbest kalan online turlardır")
    tablo(["kol", "tur", "sipariş", "yürüyüş m", "süre dk", "sipariş başına m", "sipariş başına dk", "geç"],
          [[ADLAR[ad], s(x["tur"]), s(x["siparis"]), s(x["metre"], 1), s(x["dakika"], 1), s(x["metre"] / x["siparis"], 1) if x["siparis"] else "—",
            s(x["dakika"] / x["siparis"], 2) if x["siparis"] else "—", s(x["gec"])] for ad, x in d["kollar"].items()])


def uc_yil(v: Veri) -> None:
    baslik("ÜÇ YIL")
    o = {ad: {y: olcu.topla([v.ikibinuc[ad][y], v.manset[ad][y]]) for y in sb.YOLLAR} for ad in KOLLAR}
    print(f"  2023 ile manşetin toplamı ({s(o['K0'][0]['gun'])} gün), aynı ayarlar. Ayarlar 2023'te seçildi: ikincil satırdır, manşet değildir")
    print("  iki pencere ayrı planlandı: 2023'ün son günü ertesi güne iş bırakmaz")
    tablo(ANA_BASLIK, [ana_satiri(ADLAR[ad], x, o["K0"]) for ad, x in o.items()])


def sonradan(v: Veri) -> None:
    baslik("SONRADAN")
    d = v.k["sonradan"]["secim"]
    kural, lum23 = d["kural"], v.k["kalibrasyon"]["lumoda"]
    print("  manşet görüldükten sonra denendi; kural yalnız 2023'te seçildi; manşet değildir")
    print("  K5'in seçilen ayarı ve aynı turları; yalnız boşalan toplayıcının sıradaki işi seçme kuralı değişir:")
    print("  - bugünkü: kesimi − planlanan süresi en erken olan önce (K5'in kendisi)")
    print("  - gece havuzu önce: ilk vardiya açıldığında bekleyen online siparişler bütün işlerin önünde, gerisi bugünkü gibi")
    print(f"  - yalın kesim: kesimi en erken olan önce; aynı gün kesimi olan online iş ({saat(ls.ONLINE_KESIM_DK)}) mağazadan "
          f"({saat(ls.DEPO_HAZIR_DK)}) öncedir")
    alt("2023, yol 0: kuralın seçimi")
    print(f"  KALİBRASYON'un kuralı: iki geç sayısı da Lumoda'nınkinin en çok {yd(100 * sb.GEC_PAYI, 0)}'i olanlardan az bedellisi. Lumoda: {s(lum23[SAAT])} saat, "
          f"sonra başlayan tur saati {s(lum23[MESAI], 1)}, geç mağaza {s(lum23[GEC_M])}, geç online {s(lum23[GEC_O])}; pay {'tuttu' if d['pay_tuttu'] else 'tutmadı'}")
    tablo(["kural", "saat", "sonra başlayan tur saati", "bedel", "geç mağaza", "oranı", "geç online", "oranı", ""],
          [[KURAL_ADLARI[r["kural"]], s(r["saat"]), s(r["mesai_saat"], 1), s(r["bedel"]), s(r["gec_magaza"]), s(r["oran_magaza"], 2), s(r["gec_online"]),
            s(r["oran_online"], 2), "seçilen" if r["kural"] == kural else ""] for r in d["tablo"]])
    if kural == sonradan_kural.BUGUNKU:
        print("  bugünkü kural kaldı: manşet döneminde ölçülecek yeni kural yok")
    else:
        kendi, ad = v.sonradan[kural], f"K5, {KURAL_ADLARI[kural]}"
        for etiket, o, k5, lum in (("manşet dönemi", _iki_yil(kendi), v.manset["K5"], v.lum),
                                   *((yil, kendi[yil], x["K5"], x["K0"]) for yil, x in v.yillar.items())):
            alt(etiket)
            tablo(ANA_BASLIK, [ana_satiri(ADLAR["K0"], lum, lum), ana_satiri("K5, bugünkü", k5, lum), ana_satiri(ad, o, lum)])
            print(f"  {ad}: {kosul_metni(olcu.kosul_yollar(o, lum))}")
            print(f"  bugünkü K5'e göre: saat {isaretli(medf(o, k5))} ({yd(medf(o, k5, yuzde=True))}), geç online {isaretli(medf(o, k5, GEC_O))} "
                  f"({yd(medf(o, k5, GEC_O, yuzde=True), 1)}), geç mağaza {isaretli(medf(o, k5, GEC_M))}, sonra başlayan tur saati {isaretli(medf(o, k5, MESAI))}, "
                  f"sonra başlayan tur {isaretli(medf(o, k5, 'mesai_sonrasi_tur'))}")
            print(f"  farkın bölünmesi (bugünkü K5'e göre): {bolunme(o, k5)}")
    if kural != (onceki := sonradan_kural.ONCEDEN_OLCULEN):
        o = _iki_yil(v.sonradan[onceki])
        yil = "; ".join(f"{y}'te geç online {s(med(x, GEC_O))}, koşul {olcu.kosul_yollar(x, v.yillar[y]['K0']).tutan_yol}/{len(x)}"
                        for y, x in v.sonradan[onceki].items())
        print(f"\n  {KURAL_ADLARI[onceki]}: seçilmedi, ama seçimden önce manşet döneminde bir kez ölçülmüştü; sonucu: {s(med(o, SAAT))} saat (Lumoda'dan "
              f"{yd(medf(o, v.lum, yuzde=True))}), sonra başlayan tur saati {s(med(o, MESAI))}, geç mağaza {s(med(o, GEC_M))}, geç online {s(med(o, GEC_O))}, koşul "
              f"{olcu.kosul_yollar(o, v.lum).tutan_yol}/{len(o)}; {yil}")
    if yok := [KURAL_ADLARI[r["kural"]] for r in d["tablo"] if r["kural"] not in (*v.sonradan, sonradan_kural.BUGUNKU)]:
        print(f"  manşet döneminde ölçülmedi: {', '.join(yok)}")


def kazanc(v: Veri) -> None:
    baslik("KAZANCIN AYRIŞTIRILMASI")
    print("  ayrıştırma kolu: ayarı seçilmedi (K5'inki), manşet değildir, kazancın nereden geldiğini gösterir")
    print(f"  dolu araba (geliş sırası): K5'in dalgaları, takvimi ve kuyruk önceliği; dalganın içi yakınlığa bakmadan, geliş sırasıyla en çok {sb.EN_COK_SIPARIS} "
          "siparişlik arabalara bölünür, turlar en kısa yürüyüşle gezilir")
    print("  dolu araba, yalın kesim: aynı turlar; boşalan toplayıcı kesimi en erken olan işi alır (SONRADAN'ın seçtiği kural). Seçim yok, manşet değildir; ikisi de manşetten sonra denendi")
    print("  Lumoda → dolu araba: arabayı doldurmak, tur içi sıra ve kesim takvimi. Dolu araba → K5: siparişleri yakınlığa göre seçmek (K4) ve yerel arama (K5)")
    donemler = (("manşet dönemi", _iki_yil(v.dolu), _iki_yil(v.birlesim), v.manset), *((yil, o, v.birlesim[yil], v.yillar[yil]) for yil, o in v.dolu.items()),
                ("2023, yol 0", v.dolu_23, v.birlesim_23, {ad: {0: o[0]} for ad, o in v.ikibinuc.items()}))
    for etiket, dolu, yalin, d in donemler:
        lum, k4, k5 = d["K0"], d["K4"], d["K5"]
        alt(etiket)
        tablo(ANA_BASLIK, [_ana(ad, o, lum) for ad, o in ((ADLAR["K0"], lum), (PLAN_ADLARI[ayristir.DOLU], dolu), (PLAN_ADLARI[birlesim.AD], yalin),
                                                            (ADLAR["K4"], k4), (ADLAR["K5"], k5))])
        if len(dolu) == len(sb.YOLLAR):
            print(f"  dolu araba: {kosul_metni(olcu.kosul_yollar(dolu, lum))}")
            print(f"  dolu araba, yalın kesim: {kosul_metni(olcu.kosul_yollar(yalin, lum))}")
        print(f"  dolu arabada yalın kesimin etkisi: saat {isaretli(medf(yalin, dolu))}, geç online {isaretli(medf(yalin, dolu, GEC_O))}, geç mağaza {isaretli(medf(yalin, dolu, GEC_M))}")

        def pay(a, b, dolu=dolu, lum=lum, k5=k5):
            return statistics.median(100 * (a[y][SAAT] - b[y][SAAT]) / (k5[y][SAAT] - lum[y][SAAT]) for y in dolu)
        print(f"  K5'in kazancı {s(medf(k5, lum))} saat ({yuzde(medf(k5, lum, yuzde=True))}):")
        for ad, a, b in (("dolu araba ve kesim takvimi (dolu araba − Lumoda)", dolu, lum), ("yakınlık ve yerel arama (K5 − dolu araba)", k5, dolu),
                         ("  bunun yakınlığı (K4 − dolu araba)", k4, dolu), ("  bunun yerel araması (K5 − K4)", k5, k4)):
            print(f"    {ad}: {isaretli(medf(a, b))} saat, kazancın {yuzde(pay(a, b))}; Lumoda saatinin "
                  f"{yuzde(statistics.median(100 * (a[y][SAAT] - b[y][SAAT]) / lum[y][SAAT] for y in a))}; {bolunme(a, b)}")
        if len(dolu) == len(sb.YOLLAR):
            print(f"  yayımlanan veride (yol 0): Lumoda {s(lum[0][SAAT])}, dolu araba {s(dolu[0][SAAT])} ({yuzde(fark(dolu, lum, yuzde=True)[0])}), K5 {s(k5[0][SAAT])} "
                  f"({yuzde(fark(k5, lum, yuzde=True)[0])}); geç online {s(lum[0][GEC_O])}, {s(dolu[0][GEC_O])}, {s(k5[0][GEC_O])}; geç mağaza {s(lum[0][GEC_M])}, "
                  f"{s(dolu[0][GEC_M])}, {s(k5[0][GEC_M])}")
    alt("Kalibrasyon tablolarında aynı şey (2023, yol 0)")
    kal, lum = v.k["kalibrasyon"]["kollar"], v.k["kalibrasyon"]["lumoda"][SAAT]
    uc, dolu, yakin = _ayar_saati(kal["K2"]), max(kal["K2"]["tablo"], key=lambda x: x["n"]), _ayar_saati(kal["K3"])
    print("  geliş sırasıyla gruplama (K2) ve yakınlık (K3), dalga ya da kesim takvimi olmadan:")
    print(f"  Lumoda {s(lum)}; geliş sırasıyla {uc['n']}'lü {s(uc['saat'])} (Lumoda'dan {yuzde(100 * (uc['saat'] / lum - 1))}); geliş sırasıyla {dolu['n']}'li "
          f"{s(dolu['saat'])} ({yuzde(100 * (dolu['saat'] / lum - 1))}); yakınlık, {yakin['dalga_dk']} dk'lık dalga {s(yakin['saat'])} ({yuzde(100 * (yakin['saat'] / lum - 1))})")
    print(f"  {dolu['n']}'li gruptan yakınlığa: {isaretli(yakin['saat'] - dolu['saat'])} saat ({yuzde(100 * (yakin['saat'] / dolu['saat'] - 1))}), Lumoda saatinin "
          f"{yuzde(100 * (yakin['saat'] - dolu['saat']) / lum)}")


def _ayar_saati(d: dict) -> dict:
    return d["tablo"][d["konum"]]


def _ana(ad: str, o: Yollar, lum: Yollar) -> list[str]:
    """`ana_satiri`; yolların hepsi yoksa (2023, yol 0) koşul sütunu boş."""
    if len(o) == len(sb.YOLLAR):
        return ana_satiri(ad, o, lum)
    tam = ana_satiri(ad, {y: o[0] for y in sb.YOLLAR}, {y: lum[0] for y in sb.YOLLAR})
    return [*tam[:-1], ""]


def vardiya_sonrasi(v: Veri) -> None:
    baslik("VARDİYA SONRASI ÇALIŞMA")
    print("  sonra başlayan tur saati: son vardiya bittiğinde ya da sonra başlayan turların süresi (öbür bölümlerin sütunu)")
    print("  sonra çalışılan saat: turların son vardiya bitişinden sonraya düşen kısmı; vardiya bitmeden başlayıp taşan turlar dahil")
    print("  vardiyasını aşan saat: turların, toplayıcının kendi vardiyasının bitişinden sonraya düşen kısmı (sabahçının öğleden sonraya taşan işi de girer)")
    print("  son kapanıştan: sonra çalışılan saatin, vardiya bitiminden bir dakika önceki son dalgada serbest kalan turlardan gelen kısmı")
    lum = v.calisma["K0"]
    eski = {"K0": {"2023": v.ikibinuc["K0"], **{y: d["K0"] for y, d in v.yillar.items()}}, "K4": {"2023": v.ikibinuc["K4"], **{y: d["K4"] for y, d in v.yillar.items()}},
            "K5": {"2023": v.ikibinuc["K5"], **{y: d["K5"] for y, d in v.yillar.items()}}, ayristir.DOLU: {"2023": v.dolu_23, **v.dolu},
            birlesim.AD: {"2023": v.birlesim_23, **v.birlesim}, "yalin_kesim": v.sonradan.get("yalin_kesim", {})}

    def donem(x, yillar_):
        return None if any(y not in x for y in yillar_) else {y: ayristir.topla([{a: b for a, b in x[yil][y].items() if a in _CALISMA} for yil in yillar_])
                                                             for y in lum[yillar_[0]]}
    for etiket, yillar_ in (("manşet dönemi", list(v.yillar)), *((y, [y]) for y in v.yillar), ("2023, yol 0", ["2023"])):
        alt(etiket)
        taban, satir = donem(lum, yillar_), []
        for ad, d in v.calisma.items():
            o, e = donem(d, yillar_), donem(eski[ad], yillar_)
            satir.append([PLAN_ADLARI[ad], s(med(e, MESAI)) if e else "—", s(med(o, "sonra_saat")), isaretli(medf(o, taban, "sonra_saat")), s(med(o, "once_baslayan")),
                          "—" if o[0]["son_dalga"] is None else f"{s(med(o, 'son_dalga'))} ({yd(med(o, bol('son_dalga', 'sonra_saat', 100)), 1)})",
                          s(med(o, "asim_saat")), isaretli(medf(o, taban, "asim_saat"))])
        tablo(["plan", "sonra başlayan tur saati", "sonra çalışılan saat", "Lumoda'dan fark", "önce başlayıp taşan", "son kapanıştan", "vardiyasını aşan saat", "Lumoda'dan fark"], satir)
        if len(taban) == len(sb.YOLLAR):
            for ad in ("K5", "yalin_kesim", birlesim.AD):
                o = donem(v.calisma[ad], yillar_)
                for a, etiket_ in OLCU_ADLARI.items():
                    print(f"  {PLAN_ADLARI[ad]}, {etiket_}, Lumoda'ya göre: " + "; ".join(f"yol {y} {isaretli(x)}" for y, x in fark(o, taban, a).items()))
    o, taban = donem(v.calisma["K5"], list(v.yillar)), donem(lum, list(v.yillar))
    for a, etiket_ in OLCU_ADLARI.items():
        def zamli(kirilim, c, a=a):
            return {y: {"x": kirilim[y][SAAT] + (sb.MESAI_KATI - 1) * c[y][a]} for y in kirilim}
        z, t = zamli(v.manset["K5"], o), zamli(v.lum, taban)
        print(f"  K5'in farkı, {etiket_} {s(sb.MESAI_KATI, 1)} sayılsa: {s(medf(z, t, 'x'))} saat ({yuzde(medf(z, t, 'x', yuzde=True))})")
    alt("Seçimler yeni ölçülerle (2023, yol 0)")
    print(f"  ayar ve öncelik kuralı, sonra başlayan tur saati {s(sb.MESAI_KATI, 1)} sayılarak seçilmişti. Bedel yalnız geç kuralının eşit saydığı adaylar arasında karar verir")
    for ad, x in v.k["ayristir"]["secim"].items():
        adi = "öncelik kuralı" if ad == "kural" else ADLAR[ad]
        if len(x["aday"]) == 1:
            print(f"  {adi}: tek aday var, bedel seçime karışmaz")
            continue
        ayni = all(x[a]["konum"] == x["eski"]["konum"] for a in ayristir.OLCULER)
        print(f"  {adi}: {len(x['aday'])} aday; seçim iki yeni ölçüyle de {'aynı' if ayni else 'DEĞİŞİYOR'} (adayların bedeli, eski ölçüyle "
              + " ve ".join(map(s, x["eski"]["bedel"])) + "; " + "; ".join(f"{OLCU_ADLARI[a]} ile " + " ve ".join(map(s, x[a]["bedel"])) for a in ayristir.OLCULER) + ")")


_CALISMA = ("sonra_saat", "once_baslayan", "son_dalga", "asim_saat", MESAI)


def _ayristir_planlar(v: Veri) -> bool:
    """Ayrıştırma kolunun ve yeniden ölçülen planların her emir satırı bir kez; kol pencerenin bütün emirlerini topladı."""
    for p, x in v.k["ayristir"]["planlar"].items():
        if x["defter"]["satir"] != v.k["pencere"][p]["satir"] or not set(x) >= {*ayristir.PLANLAR, "defter"} or any(o != x["defter"] for o in x.values()):
            return False
    if any(x[birlesim.AD] != x["defter"] or x["defter"] != v.k["ayristir"]["planlar"][p]["defter"] for p, x in v.k["birlesim"]["planlar"].items()):
        return False
    return all((o["gun"], o["emir"], o["emir_online"], o["satir"]) == tuple(v.k["pencere"][p][a] for a in ("gun", "emir", "online", "satir"))
               for p, d in (("kal", v.dolu_23), ("manset", _iki_yil(v.dolu)), ("kal", v.birlesim_23), ("manset", _iki_yil(v.birlesim))) for o in d.values())


def _birlesim_turlari(v: Veri) -> bool:
    """Birleşim dolu arabanın turlarını toplar: tur sayısı ve yürüyüş her yolda ve yılda aynı."""
    ciftler = [(v.dolu_23, v.birlesim_23), *((o, v.birlesim[yil]) for yil, o in v.dolu.items())]
    return all(a[y]["tur"] == b[y]["tur"] and _yakin(a[y]["yurume_m"], b[y]["yurume_m"]) for a, b in ciftler for y in a)


def _calisma_tutar(v: Veri) -> bool:
    """Vardiyadan sonra çalışılan saat, bitişten önce ve sonra başlayanların toplamıdır; sonra başlayan kısmı saklanan ölçümdür."""
    eski = {**{(ad, y): v.yillar[y][ad] for ad in ("K0", "K4", "K5") for y in v.yillar}, **{(ayristir.DOLU, y): o for y, o in v.dolu.items()},
            **{(birlesim.AD, y): o for y, o in v.birlesim.items()},
            **{("yalin_kesim", y): o for y, o in v.sonradan.get("yalin_kesim", {}).items()}}
    return all(_yakin(x["sonra_saat"] - x["once_baslayan"], eski[ad, y][yol][MESAI]) and x["asim_saat"] >= x["sonra_saat"] - 1e-6
               for ad, y in eski for yol, x in v.calisma[ad][y].items())


def _iki_yil(o: dict[str, Yollar]) -> Yollar:
    return {y: olcu.topla([x[y] for x in o.values()]) for y in sb.YOLLAR}


def _sonradan_tamam(v: Veri) -> bool:
    """Seçim kalibrasyonun kuralıdır, bugünkü satır K5'in 2023 ölçümüdür, planlar K5'in turlarıdır ve her emir bir kezdir."""
    d, k5 = v.k["sonradan"], v.ikibinuc["K5"][0]
    t = d["secim"]["tablo"]
    i, tuttu = kalibrasyon_kurali.secim(pd.DataFrame(t).fillna({"oran_magaza": math.inf, "oran_online": math.inf}))
    return ((t[i]["kural"], tuttu) == (d["secim"]["kural"], d["secim"]["pay_tuttu"]) and t[0]["kural"] == sonradan_kural.BUGUNKU
            and _yakin(t[0]["saat"], k5[SAAT]) and _yakin(t[0]["mesai_saat"], k5[MESAI])
            and (t[0]["gec_magaza"], t[0]["gec_online"]) == (k5[GEC_M], k5[GEC_O]))


def _sonradan_planlar(v: Veri) -> bool:
    d = v.k["sonradan"]
    for p, x in d["planlar"].items():
        if x["defter"]["satir"] != v.k["pencere"][p]["satir"]:
            return False
        for ad in x.keys() - {"defter"}:
            if any(x[ad][a] != x["defter"][a] for a in ("satir", "satir_ozeti")) or x[ad]["turlar"] != x[ad]["k5_turlar"]:
                return False
    return (set(d["planlar"]["manset"]) >= set(v.sonradan) - {sonradan_kural.BUGUNKU}
            and all((o["gun"], o["emir"], o["emir_online"], o["satir"]) == tuple(v.k["pencere"]["manset"][a] for a in ("gun", "emir", "online", "satir"))
                    for x in v.sonradan.values() for o in _iki_yil(x).values()))


def sinirlar(v: Veri) -> None:
    baslik("SINIRLAR")
    for x in ("yalnız emir toplama: paketleme, sevk ve iade işleme yok",
              f"siparişe ayırma süresi (satır başına {s(sb.AYIRMA_SN)} sn) verinin değil bu çalışmanın varsayımıdır; DUYARLILIK öbür değerleri ölçer",
              f"bir turda en çok {sb.EN_COK_SIPARIS} online sipariş varsayımdır; SINIR daha küçüklerini ölçer",
              "mağaza emirlerinin turları Lumoda'nınkidir, yalnız tur içindeki sıra değişir",
              "bekleme saate girmez: turu geciktirmek sıkışıklığı, saati de düşürür; bu yüzden fark işe ve sıkışıklığa bölünür",
              f"ayar seçilirken son vardiyadan sonra başlayan turların saatinin {s(sb.MESAI_KATI, 1)} sayılması varsayımdır (fazla mesai %50 zamlı); manşet ham saattir",
              "vardiyalar ve kadro değişmez; kazanılan saat kadrodan düşülmedi",
              "sıkışıklık bütün depoda o an turda olan kişi sayısına bağlıdır, koridora değil: aynı koridora toplanan arabalar birbirini ayrıca yavaşlatmaz",
              "ayarların sayısal değerleri yalnız 2023'te ve yol 0'da seçildi; tasarımda 2024'ten dört haftaya bakıldı, ilk öncelik kuralı (kesim − planlanan "
              "süre) bunlardan ikisine bakılarak yazıldı"):
        print(f"  - {x}")


def _yakin(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def _ayni(a: dict, b: dict) -> bool:
    """İki kırılım aynı (ondalıklar toplama sırası kadar oynar)."""
    def duz(x):
        return [z for y in x for z in duz(y)] if isinstance(x, list) else [x]
    return a.keys() == b.keys() and all(_yakin(p, q) for ad in a for p, q in zip(duz(a[ad]), duz(b[ad]), strict=True))


def denetimler(v: Veri) -> list[tuple[str, bool]]:
    k = v.k
    olcumler = [x for d in (v.manset, v.ikibinuc, *v.duyarlilik.values(), {"": {}} | {n: o for n, o in v.sinir.items()}) for o in d.values()
                for x in o.values()]
    pencereler = {"kal": v.ikibinuc, "manset": v.manset}
    toplam = [hikaye.demo_toplam(v.demo["kollar"][ad]["turlar"]) for ad in k["demo"]["kollar"]]
    return [
        ("Lumoda'nın yol 0 ölçümü yayımlanan tablodaki tur, saat, yürüyüş ve geç sayılarıdır (iki pencere)",
         all(_yakin(k["yayimlanan"][p][a], d["K0"][0][a]) for p, d in pencereler.items() for a in ("tur", SAAT, "yurume_m", GEC_M, GEC_O))),
        ("her kolda ve yolda pencerenin bütün emirleri, online siparişleri ve satırları toplandı",
         all((x["gun"], x["emir"], x["emir_online"], x["satir"]) == tuple(k["pencere"][p][a] for a in ("gun", "emir", "online", "satir"))
             for p, d in pencereler.items() for o in d.values() for x in o.values())),
        ("yürüme, arama ve alma, ayırma sıkışıksız saate; mağaza ve online saat bütüne toplanır",
         all(_yakin(sum(x[a] for _, a in PARCALAR), x[IS]) and _yakin(x["saat_magaza"] + x["saat_online"], x[SAAT]) for x in olcumler)),
        ("geç dağılımı geç sayısına, saatlik ve haftalık dağılımlar sipariş sayısına ve saate toplanır",
         all(sum(x["gec_kalan_dk"]) == x[GEC_O] >= x["yapisal_gec"] and sum(x["saat_online_siparis"]) == sum(x["hafta_online"]) == x["emir_online"]
             and _yakin(sum(x["hafta_saat"]), x[SAAT]) for x in olcumler)),
        ("yıllar manşete toplanır (her kol, her yol, her sayı)",
         all(_ayni(olcu.topla([d[ad][y] for d in v.yillar.values()]), x) for ad, o in v.manset.items() for y, x in o.items())),
        (f"en çok {sb.EN_COK_SIPARIS} siparişlik sınır ve {s(sb.AYIRMA_SN)} sn ayırma manşetin ölçümüdür",
         all(_ayni(v.sinir[sb.EN_COK_SIPARIS][y], v.manset[k["sinir"]["kol"]][y]) for y in sb.YOLLAR)
         and all(_ayni(d[sb.AYIRMA_SN][y], v.manset[ad][y]) for ad, d in v.duyarlilik.items() for y in sb.YOLLAR)),
        ("kalibrasyonun seçtiği satır, kolun 2023 yol 0 ölçümüdür",
         all((r := d["tablo"][d["konum"]]) and _yakin(r["saat"], v.ikibinuc[ad][0][SAAT])
             and _yakin(r["mesai_saat"], v.ikibinuc[ad][0][MESAI]) and r["gec_magaza"] == v.ikibinuc[ad][0][GEC_M]
             and r["gec_online"] == v.ikibinuc[ad][0][GEC_O] for ad, d in k["kalibrasyon"]["kollar"].items())),
        ("koşucunun manşet kolu, sınır ve sahne kolları raporunkidir",
         (k["manset_kolu"], k["gecen"]) == (v.kol, v.gecen) and k["sinir"]["kol"] == v.sinir_kolu
         and k["sahne"]["kol"] == v.anlatilan and list(v.gecler) == ["K0", v.anlatilan]),
        ("dalga satırlarının saati K3'ün kalibrasyon tablosudur; günlerin sonra başlayan tur saati yol 0'ın ölçümüne toplanır",
         all(x["dalga_dk"] == r["dalga_dk"] and _yakin(x["olcum"][SAAT], r["saat"])
             for x, r in zip(k["dalgalar"], k["kalibrasyon"]["kollar"]["K3"]["tablo"], strict=True))
         and all(_yakin(sum(g["durum"]["mesai_saat"]), v.manset[ad][0][MESAI]) for ad, g in v.gecler.items())),
        ("gün gün geç siparişler her yolda manşetin geç sayısına toplanır; günlerin tur, saat, sipariş ve aktif toplayıcı toplamı yol 0'ın ölçümüdür",
         all(sum(g["gec"][y]) == x[GEC_O] and sum(g["uzun"][y]) == x["gec_kalan_dk"][-1] for ad, g in v.gecler.items() for y, x in v.manset[ad].items())
         and all(g["durum"]["gec"] == g["gec"][0] and _yakin(sum(g["durum"][a]), v.manset[ad][0][b]) for ad, g in v.gecler.items()
                 for a, b in (("tur", "tur"), ("saat", SAAT), ("sikisiksiz", IS), ("online", "emir_online"), ("aktif", "aktif_toplam")))),
        ("sonradan: kuralı 2023 yol 0 tablosundan kalibrasyonun seçimi verir; bugünkü kural K5'in 2023 ölçümüdür", _sonradan_tamam(v)),
        ("sonradan: denenen kuralların planlarında her emir satırı bir kez; turları K5'inkilerle aynı, yalnız öncelik başka", _sonradan_planlar(v)),
        ("ayrıştırma: ayrıştırma kolunun ve yeniden ölçülen planların her emir satırı bir kez", _ayristir_planlar(v)),
        ("ayrıştırma: yalın kesimli dolu arabanın turları dolu arabanınkilerle aynı, yalnız öncelik başka", _birlesim_turlari(v)),
        ("ayrıştırma: vardiyadan sonra çalışılan saatin sonra başlayan kısmı saklanan ölçümdür; vardiyasını aşan saat ondan az değildir", _calisma_tutar(v)),
        ("doluluk dağılımı online tur ve sipariş sayısına toplanır; sahnedeki küme her kolda bütündür",
         all(sum(n) == v.manset[ad][0]["tur_online"] and sum(i * x for i, x in enumerate(n)) == v.manset[ad][0]["emir_online"]
             and n[1] == v.manset[ad][0]["tek_siparisli_tur"] for ad, n in k["doluluk"].items() if ad != "dusme")
         and sum(k["doluluk"]["dusme"]) == v.lum[0]["emir_online"]
         and ((o := k["sahne"]["ornek"]) is None or all(x["siparis"] == o["kume_boyu"] for x in o["dagilim"].values()))),
        ("sahnedeki tek tur arabaya ve sipariş sınırına sığar",
         (o := k["sahne"]["ornek"]) is None or (o["birlikte_hacim"] <= ls.ARABA_HACMI_DM3 and len(o["siparisler"]) <= sb.EN_COK_SIPARIS)),
        ("demo dosyasındaki turların toplamı DEMO satırlarıdır",
         all(_yakin(t[a], x[a]) for t, x in zip(toplam, k["demo"]["kollar"].values()) for a in t)),
    ]


def korunum(v: Veri) -> None:
    baslik("KORUNUM")
    sonuc = denetimler(v)
    if bozuk := [ad for ad, tamam in sonuc if not tamam]:
        raise AssertionError("korunum bozuldu:\n  " + "\n  ".join(bozuk))
    for ad, _ in sonuc:
        print(f"  tuttu: {ad}")
    print("  koşu sırasında: her kolun planlarında pencerenin her emir satırı tam bir kez (tutmasaydı koşu dururdu)")


def govde(v: Veri) -> None:
    for f in (kesif, lumoda, parcalar, parametreler, kalibrasyon, ana_tablo, yollar_bolumu, manset, yillar, gec_siparisler):
        f(v)
    for ad in KOLLAR[1:]:
        kol_bolumu(v, ad)
    for f in (duyarlilik, doluluk, sinir, uzaklik, sahne, demo, uc_yil, sonradan, kazanc, vardiya_sonrasi, sinirlar, korunum):
        f(v)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rapor.py", description=__doc__.split("\n")[0])
    p.add_argument("--kosu", type=Path, default=KOSU)
    a = p.parse_args(argv)
    tampon = io.StringIO()
    try:
        with contextlib.redirect_stdout(tampon):
            govde(oku(a.kosu))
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
    sys.exit(main())

"""Rota Optimizasyonu dizisinin (6 yazı) yayımlanacak BÜTÜN sayıları buradan basılır.

    cd vakalar/rota-optimizasyonu
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m rota_opt.kosucu kalibre manset tum157 egri tam olc
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt

Kalıcı kural: yazıya yeni bir sayı girmeden önce buraya eklenir; sayı denetimi (`python sayi_denetimi.py`)
yazılardaki her sayının `cikti/rapor.txt`'te geçtiğini denetler. Sayılar Türkçe basılır (binlik nokta,
ondalık virgül, `%1,23`, `−0,32`). Yazılar yol medyanını yazar; yol 0 sayısı "yayımlanan veride" diye
etiketlenir. Para M TL'dir (iki ondalık; yanında bir ondalık), pazartesi başına TL tam sayı.

Girdi yalnız `cikti/kosu.json`'dur (`kosucu.blok_olc`); bu dosya veriyi okumaz, kol koşmaz. Rapor önce
tampona yazılır; `kosu.json` yoksa, anahtarları (kol kodu, ölçüm kodu, koşucu kodu, katmanın meta.json'u)
bugünkülerden farklıysa ya da korunum düşerse stdout'a tek satır gitmez, mesaj stderr'e, çıkış 1.

Bölümler (bu sırayla): KEŞİF, LUMODA, MALİYET, PARAMETRELER, KALİBRASYON, ANA TABLO, YOLLAR, MANŞET, YILLAR,
KALEMLER, K1, K2, K3, K4, K5, BAĞLAYICI BOYUT, EĞRİ, OPTİMUMA UZAKLIK, SAHNE, DEMO, 157 GÜN, SINIRLAR, KORUNUM.

Tanımlar (Global Constraints, spec §4.2):
- **Geç sayısı**: rotalı teslimatlarda (bir payı) `pencere_ihlali ∨ gun_kaymasi` olanlar ∪ Lumoda'nın
  rotalı gönderdiği ama kolun parsiyele ittiği teslimatlar; manşet günlerinin toplamı.
- **Koşul**: kol, beş yolun her birinde geç sayısı aynı yoldaki Lumoda'nınkini aşmıyorsa geçer.
- **Fark**: kolun TL'si eksi aynı yoldaki Lumoda'nın TL'si; yol başına eşleştirilir, sonra medyanı alınır.
- **Geçersiz**: bir yolda kapasite ya da sürücü ihlali olan kol; manşete girmez, GEÇERSİZ satırında yazar.
- **Manşet**: koşulu geçen, geçerli kollardan (K1–K5) farkı en küçük olanın farkı. K5 geçemezse K5'in hangi
  yolda kaç geçle aştığı yazılır. Geç kalmaya TL bedeli konmaz.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import statistics
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd

from rota_opt import kosucu, olcu
from rota_opt import sabitler as sb

KOK = Path(__file__).resolve().parent
KOSU = KOK / "cikti" / "kosu.json"
KOLLAR = sb.KOL_SIRASI
ADLAR = {"K0": "K0 Lumoda", "K1": "K1 Sıra", "K2": "K2 Pencere", "K3": "K3 Birleştirme", "K4": "K4 Araç",
         "K5": "K5 Birleşik"}
_TOL = 1e-6


class Eksik(Exception):
    """Raporun dayandığı girdi yok ya da eski (stderr, çıkış 1)."""


# ---------------------------------------------------------------------------
# Biçim (rasyonalizasyon raporunun kuralları)
# ---------------------------------------------------------------------------


def _yok(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def _sifir_mi(metin: str) -> bool:
    return metin.lstrip("-").replace(".", "").replace(",", "").strip("0") == ""


def yuv(x, ondalik: int = 0) -> float:
    """`s(x, ondalik)`'ın bastığı değer (yarım yukarı, ondalık aritmetikle)."""
    q = Decimal(1).scaleb(-ondalik)
    return float(Decimal(repr(float(x))).quantize(q, rounding=ROUND_HALF_UP))


def s(x, ondalik: int = 0) -> str:
    """Türkçe sayı: 1.234.567 · 0,55 · −3,2 (yuvarlanınca sıfır olan negatif işaretsiz)."""
    if _yok(x):
        return "—"
    if isinstance(x, int) and not isinstance(x, bool) and ondalik == 0:
        metin = f"{x:,}"
    else:
        metin = f"{yuv(x, ondalik):,.{ondalik}f}"
    metin = metin.replace(",", "_").replace(".", ",").replace("_", ".")
    if _sifir_mi(metin):
        metin = metin.lstrip("-")
    return metin.replace("-", "−")


def yd(x, ondalik: int = 2) -> str:
    """Yüzde, x zaten yüzde: 1,234 → %1,23; negatif → −%3,20."""
    if _yok(x):
        return "—"
    govde = s(abs(float(x)), ondalik)
    return ("−%" if x < 0 and not _sifir_mi(govde) else "%") + govde


def isaretli(x, ondalik: int = 0) -> str:
    metin = s(x, ondalik)
    return metin if metin.startswith("−") or metin == "—" or _sifir_mi(metin) else "+" + metin


def mtl(x) -> str:
    """M TL, iki ondalık ve bir ondalık: "78,67 (78,7)"."""
    return f"{s(x / 1e6, 2)} ({s(x / 1e6, 1)})"


def mtl_fark(x) -> str:
    return f"{isaretli(x / 1e6, 2)} M TL ({isaretli(x / 1e6, 1)})"


def yuzde(x) -> str:
    return f"{yd(x, 2)} ({yd(x, 1)})"


def baslik(metin: str) -> None:
    print(f"\n=== {metin} ===")


def alt(metin: str) -> None:
    print(f"\n--- {metin} ---")


def tablo(basliklar: list[str], satirlar: list[list[str]]) -> None:
    gen = [max(len(b), *(len(r[i]) for r in satirlar)) if satirlar else len(b) for i, b in enumerate(basliklar)]
    print("  " + "  ".join(b.ljust(g) for b, g in zip(basliklar, gen)))
    for r in satirlar:
        print("  " + "  ".join(c.ljust(g) for c, g in zip(r, gen)))


# yol numarasının bulunma eki (sıfır, bir, iki, üç, dört)
BULUNMA = {0: "da", 1: "de", 2: "de", 3: "te", 4: "te"}


def tarih(kimlik: str) -> str:
    """`YYYYMMDD` → `YYYY-MM-DD`."""
    return f"{kimlik[:4]}-{kimlik[4:6]}-{kimlik[6:]}"


def korunum(denetimler: list[tuple[str, bool]]) -> int:
    if not denetimler:
        raise AssertionError("korunum: hiç denetim yok")
    hatalar = [ad for ad, ok in denetimler if not bool(ok)]
    if hatalar:
        raise AssertionError("korunum bozuldu:\n  " + "\n  ".join(hatalar))
    return len(denetimler)


def tamponla(govde) -> tuple[int, str]:
    tampon = io.StringIO()
    try:
        with contextlib.redirect_stdout(tampon):
            govde()
    except AssertionError as e:
        print(e, file=sys.stderr)
        return 1, ""
    except Eksik as e:
        print(f"Eksik: {e}", file=sys.stderr)
        return 1, ""
    return 0, tampon.getvalue()


# ---------------------------------------------------------------------------
# Hesaplar (yalnız kosu.json'dan)
# ---------------------------------------------------------------------------


def yollar(d: dict) -> dict[int, dict]:
    return {int(y): v for y, v in sorted(d.items(), key=lambda x: int(x[0]))}


def med(o: dict[int, dict], alan: str) -> float:
    x = [float(v[alan]) for v in o.values() if not _yok(v[alan])]
    return statistics.median(x) if x else float("nan")


def farklar(o: dict[int, dict], lum: dict[int, dict], alan: str = "tl") -> dict[int, float]:
    """Yol başına eşleşik fark: kol − Lumoda, aynı yolda."""
    if set(o) != set(lum):
        raise Eksik(f"yollar farklı: {sorted(o)} ↔ {sorted(lum)}")
    return {y: float(o[y][alan]) - float(lum[y][alan]) for y in o}


def fark_medyani(o, lum, alan: str = "tl") -> float:
    return statistics.median(farklar(o, lum, alan).values())


def fark_yuzdesi(o, lum, alan: str = "tl") -> float:
    """Yol başına (kol − Lumoda) ÷ Lumoda × 100'ün medyanı."""
    f = farklar(o, lum, alan)
    return statistics.median(f[y] / float(lum[y][alan]) * 100 for y in f)


def kosul(o: dict[int, dict], lum: dict[int, dict]) -> olcu.Kosul:
    k = pd.DataFrame({"gec": {y: v["gec"] for y, v in o.items()}}).rename_axis("yol")
    lm = pd.DataFrame({"gec": {y: v["gec"] for y, v in lum.items()}}).rename_axis("yol")
    return olcu.kosul(k, lm)


def ihlaller(o: dict[int, dict]) -> dict[int, tuple[int, int]]:
    """Yol → (kapasite, sürücü) ihlali; yalnız ihlalli yollar."""
    return {y: (int(v["kapasite_ihlali"]), int(v["surucu_ihlali"])) for y, v in o.items()
            if v["kapasite_ihlali"] or v["surucu_ihlali"]}


class Veri:
    def __init__(self, k: dict):
        self.k = k
        self.manset = {ad: yollar(k["manset"][ad]) for ad in KOLLAR}
        self.tum = {ad: yollar(k["tum157"][ad]) for ad in KOLLAR}
        self.egri = {int(g): yollar(x) for g, x in k["egri"].items()}
        self.lum = self.manset["K0"]
        self.gun = {ad: len(x) for ad, x in k["gunler"].items()}
        self.ayar = {ad: int(k["ayarlar"][ad]["guvenlik_dk"]) for ad in KOLLAR}
        self.yil = {yil: {**x, "kollar": {ad: yollar(o) for ad, o in x["kollar"].items()}}
                    for yil, x in sorted(k["yillar"].items())}

    def gecersiz(self) -> dict[str, dict[int, tuple[int, int]]]:
        return {ad: ihlaller(o) for ad, o in self.manset.items() if ihlaller(o)}

    def manset_kolu(self) -> tuple[str | None, list[str]]:
        """(manşet kolu, koşulu geçen geçerli kollar farka göre sıralı)."""
        gecersiz = self.gecersiz()
        gecen = [ad for ad in KOLLAR[1:] if ad not in gecersiz and kosul(self.manset[ad], self.lum).gecti]
        gecen.sort(key=lambda ad: (fark_medyani(self.manset[ad], self.lum), KOLLAR.index(ad)))
        return (gecen[0] if gecen else None), gecen


def oku(yol: Path) -> dict:
    if not yol.exists():
        raise Eksik(f"{yol} yok; önce: python -m rota_opt.kosucu kalibre manset tum157 egri tam olc")
    k = json.loads(yol.read_text(encoding="utf-8"))
    bugun = kosucu.anahtarlar()
    eski = [ad for ad, x in bugun.items() if k.get("anahtarlar", {}).get(ad) != x]
    if eski:
        raise Eksik(f"{yol} eski: {', '.join(eski)} bugünkünden farklı; `python -m rota_opt.kosucu olc` "
                    "(planlar değiştiyse önceki bloklar) yeniden koşulmalı")
    return k


# ---------------------------------------------------------------------------
# Bölümler
# ---------------------------------------------------------------------------


def kesif(v: Veri) -> None:
    baslik("KEŞİF")
    g = v.gun
    print(f"  pazartesi: kalibrasyon {g['kal']} (2023, yalnız yol 0), manşet {g['manset']} (2024–2025, yollar 0–4), "
          f"toplam {g['tum']}")
    print("  kapsam: yalnız pazartesi teslimatları, kaynak yalnız DEPO (Gebze); pazartesi dışı Lumoda'nın kuralıyla kalır")
    o = v.lum[0]
    print(f"  manşette Lumoda (yol 0): rotalı teslimat (payda) {s(int(o['teslimat']))}, parsiyel teslimat "
          f"{s(int(o['parsiyel_teslimat']))}, sefer {s(int(o['rota']))}, kiralık sefer {s(int(o['kiralik_rota']))}")
    print(f"  sefer başına durak {s(o['durak_satiri'] / o['rota'], 2)}; 2+ duraklı sefer {s(int(o['rota_2_durak']))} "
          f"({yd(o['rota_2_durak'] / o['rota'] * 100, 1)}), 3+ duraklı {s(int(o['rota_3_durak']))} "
          f"({yd(o['rota_3_durak'] / o['rota'] * 100, 1)})")
    print(f"  TL'nin parsiyel payı (yol 0) {yuzde(o['tl_parsiyel'] / o['tl'] * 100)}; hacim doluluğu "
          f"{yd(o['hacim_dolulugu'] * 100, 1)}, öz araçta {yd(o['hacim_dolulugu_oz'] * 100, 1)}")


def _lumoda_satiri(etiket: str, o: dict, gun: int) -> list[str]:
    return [etiket, mtl(o["tl"]), mtl(o["tl_rota"]), mtl(o["tl_parsiyel"]), s(int(o["rota"])),
            s(int(o["kiralik_rota"])), s(o["km"], 0), s(int(o["gec"])), yd(o["zamaninda_pay"] * 100, 2),
            s(int(o["teslimat"])), s(o["tl"] / gun, 0)]


def _med_ozet(o: dict[int, dict]) -> dict:
    return {a: med(o, a) for a in o[0]}


def lumoda(v: Veri) -> None:
    baslik("LUMODA")
    print("  K0 = Lumoda'nın yayımlanan planı (lumoda_rota). TL M TL; geç = pencere ihlali ∪ gün kayması; "
          "zamanında pay rotalı teslimatlar üstünden, payda yanında")
    kal = v.k["kal_yol0"]["K0"]
    satir = [_lumoda_satiri("kalibrasyon, yol 0", kal, v.gun["kal"]),
             _lumoda_satiri("manşet, yol 0 (yayımlanan)", v.lum[0], v.gun["manset"]),
             _lumoda_satiri("manşet, yol medyanı", _med_ozet(v.lum), v.gun["manset"]),
             _lumoda_satiri("157 gün, yol 0", v.tum["K0"][0], v.gun["tum"]),
             _lumoda_satiri("157 gün, yol medyanı", _med_ozet(v.tum["K0"]), v.gun["tum"])]
    tablo(["küme", "TL", "rotalı", "parsiyel", "sefer", "kiralık", "km", "geç", "zamanında", "payda",
           "TL/pazartesi"], satir)
    print("  manşet yolları (geç):", ", ".join(f"yol {y} {s(int(o['gec']))}" for y, o in v.lum.items()))


def maliyet(v: Veri) -> None:
    """Yazı 2 (R42): tarife, Lumoda'nın kalemleri, sürücü saatinin kalemleri, kuralın ölçülen hâli, pencereler."""
    baslik("MALİYET")
    m = v.k["maliyet"]
    print("  tarife (yayımlanan arac_tipi; kendi araç: filo, sahiplik öz):")
    tablo(["tip", "palet", "sefer bedeli TL", "km TL", "sürücü saati TL", "kendi araç"],
          [[ARAC.get(t, t), s(x["palet"], 0), s(x["sefer_tl"], 0), s(x["km_tl"], 1), s(x["surucu_saat_tl"], 0),
            s(int(x["oz_arac"]))] for t, x in m["tarife"].items()])
    print(f"  kiralık araçta sefer bedeli × {s(m['kiralik_prim'], 2)} (kiralık primi); seferin TL'si = sefer bedeli + "
          "km × km TL + süre (saat) × sürücü saati TL; parsiyel palet başına, km dilimine göre (tarife SAHNE'de)")
    lum, o0 = v.lum, v.lum[0]
    print(f"  Lumoda'nın kalemleri (manşet, {v.gun['manset']} pazartesi); pay yol 0'ın toplamına göre:")
    satir = []
    for alan, etiket in (("tl_sefer_bedeli", "sefer bedeli (kiralık primi dahil)"), ("tl_kiralik_primi", "kiralık primi"),
                         ("tl_km", "km"), ("tl_surucu", "sürücü saati"), ("tl_rota", "rotalı"),
                         ("tl_parsiyel", "parsiyel"), ("tl", "toplam")):
        satir.append([etiket, mtl(o0[alan]), yd(o0[alan] / o0["tl"] * 100, 1), mtl(med(lum, alan)),
                      s(o0[alan] / v.gun["manset"], 0)])
    tablo(["kalem", "yol 0 (M TL)", "yol 0 payı", "yol medyanı (M TL)", "pazartesi başına TL (yol 0)"], satir)
    ayni, degisen = [], []
    for alan, etiket in (("tl_sefer_bedeli", "sefer bedeli"), ("tl_km", "km"), ("tl_parsiyel", "parsiyel"),
                         ("tl_surucu", "sürücü saati"), ("tl", "toplam")):
        x = [o[alan] for o in lum.values()]
        if max(x) - min(x) <= _TOL * max(1.0, abs(max(x))):
            ayni.append(etiket)
        else:
            degisen.append(f"{etiket} {s(min(x) / 1e6, 2)}–{s(max(x) / 1e6, 2)} M TL")
    g = [int(o["gec"]) for o in lum.values()]
    print(f"  yollar arasında (Lumoda): {(', '.join(ayni[:-1]) + ' ve ' + ayni[-1]) if len(ayni) > 1 else (ayni[0] if ayni else '—')} "
          f"her yolda aynı; değişen: {'; '.join(degisen) if degisen else '—'}; geç {s(min(g))}–{s(max(g))}")
    su = m["sure_saat"]
    kalem = ", ".join(f"{ad} {s(su[k], 0)} ({yd(su[k] / su['toplam'] * 100, 1)})" for k, ad in
                      (("surus", "sürüş"), ("mola", "mola"), ("dinlenme", "dinlenme"), ("bekleme", "bekleme"),
                       ("bosaltma", "boşaltma")))
    print(f"  sürücü saati: kalkıştan depoya dönüşe; yayımlanan veride (yol 0) {s(su['toplam'], 0)} saat: {kalem}; "
          f"dinlenmeli sefer {s(int(m['dinlenmeli_sefer']))} / {s(int(m['sefer']))}")
    k = m["kural"]
    print(f"  Lumoda'nın kuralı, manşet planında ölçülen: şehir başına sefer (SAHNE: birden çok şehre uğrayan sefer); "
          f"duraklar mağaza numarası sırasıyla {s(int(k['sira_artan']))} / {s(int(k['sefer']))} sefer; ilk durağa planlanan "
          f"varış hedef günün {saat(k['ilk_varis_dk'])}'ı (kalkış aşağı yuvarlanır, en çok 1 dk erken) "
          f"{s(int(k['ilk_varis_kural']))} / {s(int(k['sefer']))}; teslim penceresine bakılmaz: planlanan çizelgede "
          f"(bütün çarpanlar 1) penceresini kaçıran teslimat {s(int(k['plan_gec_teslimat']))} "
          f"({s(int(k['plan_gec_sefer']))} sefer); parsiyel eşiği {s(m['parsiyel_esik_km'], 0)} km")
    print("  zamanında (ölçüm motoru): teslim boşaltmanın başladığı andır; pencere açılmadan varan araç pencere açılana "
          "kadar bekler (bekleme geç değildir, süreye ve sürücü saatine girer); teslim pencere kapanışından sonraysa "
          "pencere ihlali, hedef günden sonraki bir günde ise gün kayması; ikisi de geçtir "
          "(perakende_veri.lojistik.rota.rota_olc_cekirdek; olcu.gec_kumeleri)")
    print("  yollar: planlar çarpansız planlanan sürelerle kurulur (planlanan çizelge); ölçüm motoru planı gizli gerçekle "
          "(yolun trafiği, mağazada boşaltma süresi) gerçekleşen süreye çevirir; trafiğin ve boşaltmanın şansı beş kez "
          "çekilir (yol 0–4); yol 0 yayımlanan dünyadır (KORUNUM: K0'ın yol 0 seferleri yayımlanan tabloyla aynı); "
          "manşet beş yolun medyanıdır (perakende_veri.lojistik.olc.yollarda_olc; olcu.yollarda)")
    pc = m["pencere"]
    print(f"  pencereler (magaza_teslim): {s(int(pc['magaza']))} mağaza; açılış {saat(pc['acilis_dk'][0])}–"
          f"{saat(pc['acilis_dk'][1])}; kapanış {saat(pc['kapanis_dk'][0])}–{saat(pc['kapanis_dk'][1])}; uzunluk en kısa "
          f"{s(pc['uzunluk_dk'][0], 0)} dk, medyan {s(pc['uzunluk_dk'][1], 0)} dk, en uzun {s(pc['uzunluk_dk'][2], 0)} dk")


PARAMETRE_ACIKLAMA = {
    "IZGARA_GUVENLIK_DK": "güvenlik payı ızgarası (dk; kalibrasyon ve eğri)",
    "IZGARA_SURUS_PAYI": "sürüş payı ızgarası (R30: tek değer)",
    "IZGARA_TASARRUF_LAMBDA": "tasarruf λ ızgarası (R30: tek değer)",
    "GUVENLIK_DK": "güvenlik payı varsayılanı (dk)",
    "SURUS_PAYI": "sürüş payı varsayılanı",
    "TAM_SAYIM_ESIGI": "sefer içi sırada bütün sıraların sayıldığı en büyük durak sayısı (üstünde 2-opt)",
    "TASARRUF_LAMBDA": "tasarruf yönteminde a–b bacağının ağırlığı",
    "YEREL_TUR": "yerel aramada en çok tur",
    "KALKIS_ADIM_DK": "en geç kalkış aramasının adımı (dk)",
    "PULP_EN_AZ_TESLIMAT": "tam model örneğinde en az kendi araçlı teslimat",
    "PULP_EN_COK_TESLIMAT": "tam model örneğinde en çok kendi araçlı teslimat",
    "PULP_ORNEK_SAYISI": "tam model örnek sayısı",
    "PULP_TOHUM": "örnek karıştırma tohumu",
    "PULP_SURE_SN": "CBC'nin örnek başına süre sınırı (sn)",
    "SAHNE_YAKIN_DK": "hikâye: sürüş sınırına yakınlık (dk)",
    "SAHNE_UZAK_SEHIR": "hikâye: parsiyeli anlatılan uzak şehir",
    "DEMO_PAZARTESI": "demo pazartesisi (manşette Lumoda'nın yol 0 TL'si medyan olan gün)",
}


def _deger(x) -> str:
    if isinstance(x, (list, tuple)):
        return "(" + ", ".join(_deger(y) for y in x) + ")"
    if isinstance(x, bool) or isinstance(x, str):
        return str(x)
    if isinstance(x, int):
        return str(x)
    return s(x, 2) if x != int(x) else s(x, 1)


def parametreler(v: Veri) -> None:
    baslik("PARAMETRELER")
    for ad, x in v.k["parametreler"].items():
        print(f"  {ad} = {_deger(x)}  — {PARAMETRE_ACIKLAMA.get(ad, '')}")
    print("  kalibrasyon: her kol yalnız güvenlik payında (R30); manşet ayarı kalibrasyondan gelir, manşette değişmez")


def kalibrasyon(v: Veri) -> None:
    baslik("KALİBRASYON")
    kal = v.k["kalibrasyon"]
    print(f"  2023'ün {v.gun['kal']} pazartesisi, yalnız yol 0. Aday: kapasite ve sürücü ihlali 0, geç ≤ Lumoda'nın "
          f"{s(int(kal['lumoda_gec0']))} geçi; en ucuz aday seçilir, TL eşitliğinde büyük pay")
    for ad in KOLLAR:
        x = kal["kollar"][ad]
        sec = int(x["ayar"]["guvenlik_dk"])
        alt(f"{ADLAR[ad]}: " + (f"güvenlik payı {sec} dk, " + ("geçti" if x["gecti"] else "GEÇEMEDİ")
                                if x["kalibre_edilir"] else "kalibre edilmez (Ayar())"))
        satir = [[("* " if int(r["guvenlik_dk"]) == sec else "  ") + str(int(r["guvenlik_dk"])), mtl(r["tl"]),
                  s(int(r["gec"])), isaretli(int(r["gec"]) - int(kal["lumoda_gec0"])), s(int(r["itilen"])),
                  s(int(r["kapasite_ihlali"])) + "/" + s(int(r["surucu_ihlali"])), "evet" if r["aday"] else "hayır"]
                 for r in x["tablo"]]
        tablo(["g (dk)", "TL", "geç", "Lumoda'ya", "itilen", "kap/sür", "aday"], satir)


def ana_tablo(v: Veri) -> None:
    baslik("ANA TABLO")
    print(f"  manşet ({v.gun['manset']} pazartesi), yol medyanı; fark yol başına eşleşik farkların medyanı; koşul: "
          "geç ≤ Lumoda, 5 yoldan kaçında")
    satir = []
    for ad in KOLLAR:
        o = v.manset[ad]
        kos = kosul(o, v.lum)
        satir.append([ADLAR[ad], str(v.ayar[ad]), mtl(med(o, "tl")), mtl(med(o, "tl_rota")), mtl(med(o, "tl_parsiyel")),
                      s(med(o, "rota"), 0), s(med(o, "kiralik_rota"), 0), s(med(o, "km"), 0),
                      yd(med(o, "hacim_dolulugu") * 100, 1), yd(med(o, "hacim_dolulugu_oz") * 100, 1),
                      yd(med(o, "zamaninda_pay") * 100, 2), s(med(o, "teslimat"), 0), s(med(o, "gec"), 0),
                      mtl_fark(fark_medyani(o, v.lum)), yd(fark_yuzdesi(o, v.lum), 2), f"{kos.tutan_yol}/5"])
    tablo(["kol", "g", "TL", "rotalı", "parsiyel", "sefer", "kiralık", "km", "hacim dol.", "hacim dol. öz",
           "zamanında", "payda", "geç", "fark", "fark %", "koşul"], satir)


def yollar_bolumu(v: Veri) -> None:
    baslik("YOLLAR")
    print("  kol × yol: TL (M TL), geç, Lumoda'nın geçi, aşım (geç − Lumoda, yalnız aşan yolda), TL farkı")
    for ad in KOLLAR:
        o = v.manset[ad]
        f = farklar(o, v.lum)
        alt(ADLAR[ad])
        satir = [[f"yol {y}", mtl(o[y]["tl"]), s(int(o[y]["gec"])), s(int(v.lum[y]["gec"])),
                  isaretli(int(o[y]["gec"]) - int(v.lum[y]["gec"])) if o[y]["gec"] > v.lum[y]["gec"] else "—",
                  mtl_fark(f[y]), s(int(o[y]["kapasite_ihlali"])) + "/" + s(int(o[y]["surucu_ihlali"]))]
                 for y in o]
        tablo(["yol", "TL", "geç", "Lumoda geç", "aşım", "TL farkı", "kap/sür"], satir)


def manset(v: Veri) -> None:
    baslik("MANŞET")
    ad, gecen = v.manset_kolu()
    gecersiz = v.gecersiz()
    for g_ad, yl in gecersiz.items():
        print(f"  GEÇERSİZ: {ADLAR[g_ad]} — " + "; ".join(f"yol {y}: kapasite ihlali {a}, sürücü ihlali {b}"
                                                          for y, (a, b) in yl.items()) + " (manşete girmez)")
    print("  koşulu geçen geçerli kollar (farka göre): " + (", ".join(ADLAR[x] for x in gecen) or "yok"))
    if ad is None:
        print("  manşet: koşulu geçen kol yok")
    else:
        o = v.manset[ad]
        f = farklar(o, v.lum)
        fm = fark_medyani(o, v.lum)
        print(f"  manşet kolu: {ADLAR[ad]} (güvenlik payı {v.ayar[ad]} dk, kalibrasyondan)")
        print(f"  TL farkı, yol medyanı: {mtl_fark(fm)} = {isaretli(fm, 0)} TL; yüzde {yd(fark_yuzdesi(o, v.lum), 2)} "
              f"({yd(fark_yuzdesi(o, v.lum), 1)})")
        print(f"  pazartesi başına ortalama: {isaretli(fm / v.gun['manset'], 0)} TL "
              f"({isaretli(fm / v.gun['manset'] / 1000, 1)} bin TL) ({v.gun['manset']} pazartesi)")
        print(f"  Lumoda yol medyanı {mtl(med(v.lum, 'tl'))} M TL → {ADLAR[ad]} {mtl(med(o, 'tl'))} M TL")
        print("  yol başına fark: " + "; ".join(f"yol {y} {mtl_fark(x)}" for y, x in f.items()))
        print(f"  yayımlanan veride (yol 0): {mtl_fark(f[0])} = {isaretli(f[0], 0)} TL "
              f"({yd(f[0] / v.lum[0]['tl'] * 100, 2)})")
        print(f"  geç, yol medyanı: {ADLAR[ad]} {s(med(o, 'gec'), 0)}, Lumoda {s(med(v.lum, 'gec'), 0)}; zamanında pay "
              f"{yd(med(o, 'zamaninda_pay') * 100, 2)} (payda {s(med(o, 'teslimat'), 0)}), Lumoda "
              f"{yd(med(v.lum, 'zamaninda_pay') * 100, 2)} (payda {s(med(v.lum, 'teslimat'), 0)})")
    if ad != "K5":
        k5 = kosul(v.manset["K5"], v.lum)
        if "K5" in gecersiz:
            print("  K5 geçersiz (yukarıda), manşete girmez")
        if not k5.gecti:
            print("  K5 geç koşulunu geçemedi: " + "; ".join(f"yol {y}'{BULUNMA[y]} {a} geçle aştı" for y, a in k5.asim.items())
                  + f" ({k5.tutan_yol}/5 yolda tuttu)")
    print("  geç kalmaya TL bedeli konmadı; geç koşulu ayrı tutulur")


def yil_kollari(v: Veri) -> list[str]:
    """YILLAR'ın kolları: Lumoda, manşet kolu, K3 ve K5 (tekrarsız). K3: yazı 4 birleştirmenin payının
    kalibrasyon yılında kıl payı tutup manşette tutmadığını söyler, yazı 6 yıl yıl gösterir."""
    ad, _ = v.manset_kolu()
    return list(dict.fromkeys(["K0", *([ad] if ad else []), "K3", "K5"]))


def yillar(v: Veri) -> None:
    baslik("YILLAR")
    kollar = yil_kollari(v)
    print("  yıl başına, manşet ayarlarıyla (kalibrasyondan): Lumoda, manşet kolu, K3 ve K5. 2023 kalibrasyon "
          "günleridir (ayarlar 2023'te, yalnız yol 0'da seçildi; yollar 1–4 kalibrasyonda kullanılmadı); "
          "2024 ve 2025 manşet günleridir. TL M TL; geç parantezde Lumoda'ya göre; fark % yol başına eşleşik")
    for kapsam in ("yol 0 (yayımlanan veri)", "yol medyanı"):
        alt(kapsam)
        bas = ["yıl", "pazartesi"]
        for ad in kollar:
            bas += [f"{ad} TL", f"{ad} geç"] if ad == "K0" else [f"{ad} TL", f"{ad} fark %", f"{ad} geç"]
            if ad != "K0" and kapsam == "yol medyanı":
                bas.append(f"{ad} koşul")
        bas.append("payda")
        satir = []
        for yil, x in v.yil.items():
            lum = x["kollar"]["K0"]
            r = [f"{yil} ({'kalibrasyon' if x['tur'] == 'kal' else 'manşet'})", s(x["gun"])]
            for ad in kollar:
                o = x["kollar"][ad]
                if kapsam.startswith("yol 0"):
                    tl, gec, fy = o[0]["tl"], o[0]["gec"], (o[0]["tl"] - lum[0]["tl"]) / lum[0]["tl"] * 100
                    dg = o[0]["gec"] - lum[0]["gec"]
                else:
                    tl, gec, fy = med(o, "tl"), med(o, "gec"), fark_yuzdesi(o, lum)
                    dg = fark_medyani(o, lum, "gec")
                if ad == "K0":
                    r += [mtl(tl), s(gec, 0)]
                else:
                    r += [mtl(tl), yd(fy, 2), f"{s(gec, 0)} ({isaretli(dg, 0)})"]
                    if kapsam == "yol medyanı":
                        r.append(f"{kosul(o, lum).tutan_yol}/5")
            r.append(s(lum[0]["teslimat"] if kapsam.startswith("yol 0") else med(lum, "teslimat"), 0))
            satir.append(r)
        tablo(bas, satir)


KALEMLER_ALANLARI = (("tl_rota", "rotalı"), ("tl_parsiyel", "parsiyel"), ("tl_sefer_bedeli", "sefer bedeli"),
                     ("tl_kiralik_primi", "kiralık primi (sefer bedelinin içinde)"), ("tl_km", "km"),
                     ("tl_surucu", "sürücü saati"))


def kalemler(v: Veri) -> None:
    baslik("KALEMLER")
    print("  fark kalem kalem: yol başına eşleşik farkların medyanı (kalem medyanlarının toplamı toplam farkın "
          "medyanını vermeyebilir); yayımlanan veride (yol 0) kalemler toplamı tutar. Rotalı = sefer bedeli + km + "
          "sürücü saati")
    for ad in KOLLAR[1:]:
        o = v.manset[ad]
        alt(ADLAR[ad])
        satir = [[etiket, mtl_fark(fark_medyani(o, v.lum, alan)), mtl_fark(farklar(o, v.lum, alan)[0])]
                 for alan, etiket in (("tl", "toplam"), *KALEMLER_ALANLARI)]
        tablo(["kalem", "fark (yol medyanı)", "fark (yol 0)"], satir)
        pay = farklar(o, v.lum, "tl_parsiyel")[0] / farklar(o, v.lum, "tl")[0] * 100 if farklar(o, v.lum)[0] else float("nan")
        print(f"  yol 0'da farkın parsiyel payı {yd(pay, 1)}")


def k1(v: Veri) -> None:
    baslik("K1")
    o, lum = v.manset["K1"], v.lum
    print(f"  Lumoda'nın seferleri aynı, yalnız sefer içi sıra: sefer başına durak {s(med(lum, 'durak_satiri') / med(lum, 'rota'), 2)}; "
          f"sırası değişebilen (2+ duraklı) sefer {s(med(lum, 'rota_2_durak'), 0)} / {s(med(lum, 'rota'), 0)} "
          f"({yd(med(lum, 'rota_2_durak') / med(lum, 'rota') * 100, 1)}); 3+ duraklı {s(med(lum, 'rota_3_durak'), 0)}")
    print(f"  K1'in sırası seferin gidiş-dönüş km'sini en aza indirir: en çok {sb.TAM_SAYIM_ESIGI} duraklı seferde bütün "
          "sıralar sayılır, daha büyüğünde 2-opt; kalkış yeni ilk durağa Lumoda'nın kuralıyla (sira.sirala, zaman.lumoda_kalkisi)")
    print(f"  km farkı (yol medyanı): {isaretli(fark_medyani(o, lum, 'km'), 0)} km ({yd(fark_yuzdesi(o, lum, 'km'), 2)}); "
          f"TL farkı {mtl_fark(fark_medyani(o, lum))} ({yd(fark_yuzdesi(o, lum), 2)})")
    print(f"  pazartesi başına: {isaretli(fark_medyani(o, lum) / v.gun['manset'], 0)} TL, "
          f"{isaretli(fark_medyani(o, lum, 'km') / v.gun['manset'], 0)} km")
    kos = kosul(o, lum)
    print(f"  geç, yol medyanı: K1 {s(med(o, 'gec'), 0)}, Lumoda {s(med(lum, 'gec'), 0)}; koşul {kos.tutan_yol}/5 yolda "
          + ("tuttu" if kos.gecti else "tuttu; aşan: " + ", ".join(f"yol {y} +{a}" for y, a in kos.asim.items())))


def k2(v: Veri) -> None:
    """Yazı 3 (R42; R41'in düzeltmesi): K2'nin seferleri Lumoda'nınkilerle, süre, tutturulan pay, sınırdaki şehirler."""
    baslik("K2")
    d = v.k["k2"]
    print(f"  K2: her seferde kalkış ve durak sırası; kalkış, planlanan çizelgede her durağın teslimi pencere kapanışından "
          f"en az güvenlik payı önce olan en geç saattir ({sb.KALKIS_ADIM_DK} dk adımla geçten erkene taranır); payı "
          "bozan durak bir öne alınır (başlangıç K1'in sırası); pay hiçbir kalkışta tutmazsa ızgaranın daha küçük "
          "paylarından tutanların en büyüğü, hiçbiri tutmazsa planda en az geç durak bırakan kalkış "
          "(pencere.k2_pencere: pencere.kalkis, pencere.one_alma_dizisi; zaman.en_gec_kalkis)")
    print(f"  manşet planı, Lumoda'nın seferleriyle (gün, teslimat kümesi) eşlenir: aynı araç tipi {s(int(d['ayni_tip']))}, "
          f"aynı kiralık bayrağı {s(int(d['ayni_kiralik']))}, aynı teslimat kümesi (aynı mağazalar) {s(int(d['ayni_kume']))} / "
          f"{s(int(d['sefer']))} sefer (Lumoda {s(int(d['lumoda_sefer']))})")
    print(f"  durak sırası değişen {s(int(d['sira_degisen']))} / {s(int(d['cok_durakli']))} (2+ duraklı)")
    f = d["kalkis_fark_medyan_dk"]
    print(f"  kalkış Lumoda'dan geç {s(int(d['kalkis_gec']))}, erken {s(int(d['kalkis_erken']))}, aynı "
          f"{s(int(d['kalkis_ayni']))} sefer; kalkış farkının medyanı {isaretli(f, 0)} dk ({isaretli(f / 60, 1)} saat)")
    L, K = d["sure_saat"]["lumoda"], d["sure_saat"]["k2"]
    # fark basılan (yuvarlanmış) değerlerin farkıdır: okur iki sayıyı çıkarınca aynısını bulur
    parca = [f"{ad} {s(L[a], 0)} → {s(K[a], 0)} saat ({isaretli(yuv(K[a]) - yuv(L[a]), 0)})" for a, ad in
             (("toplam", "sürücü saati"), ("bekleme", "mağaza önünde bekleme"), ("dinlenme", "dinlenme"))]
    print(f"  süre, yayımlanan veride (yol 0): {'; '.join(parca)}")
    kova = d["pay_kovasi"]
    sira = sorted((k for k in kova if k != "yok"), key=int, reverse=True)
    metin = "; ".join(f"{k} dk: {s(int(kova[k]))} sefer" for k in sira)
    if "yok" in kova:
        metin += f"; hiçbir payda tutmayan (planda geç durağı olan): {s(int(kova['yok']))} sefer"
    print(f"  güvenlik payı {d['guvenlik_dk']} dk (kalibrasyondan); planlanan çizelgede seferin bütün duraklarında "
          f"tutturduğu en büyük ızgara payı: {metin}")
    print(f"  penceresi güvenlik payından kısa mağaza {s(int(d['pencere_paydan_kisa']))} / {s(int(d['magaza']))}")
    print("  sınırdaki şehirler (SAHNE (a)): geç, yol medyanı ve yol 0; fark yol başına eşleşik farkların medyanı; "
          "en sık kalkış saati dilimi (SS:00–SS:59; sefer; ilk durağın şehrine göre)")

    def dilim(x, ad):
        h = x[f"{ad}_kalkis_saat"]
        return "—" if h is None else f"{int(h):02d}:00–{int(h):02d}:59 ({s(int(x[f'{ad}_kalkis_saat_sefer']))})"

    satir = []
    for c, x in d["sehirler"].items():
        lg, kg = x["lumoda_gec"], x["k2_gec"]
        fark = statistics.median(kg[y] - lg[y] for y in lg)
        satir.append([c, s(statistics.median(lg.values()), 0), s(statistics.median(kg.values()), 0), isaretli(fark, 0),
                      s(int(lg["0"])), s(int(kg["0"])), dilim(x, "lumoda"), dilim(x, "k2")])
    tablo(["şehir", "Lumoda geç", "K2 geç", "fark", "Lumoda geç (yol 0)", "K2 geç (yol 0)", "Lumoda en sık dilim",
           "K2 en sık dilim"], satir)
    print("  sınırdaki şehirlerin kalkışı ve planı: kalkışın medyanı (ilk durağın şehrine göre; gün pazartesiye göre); "
          "kayma, eşleşik seferlerde K2 − Lumoda kalkışının medyanı; planlanan çizelgede (bütün çarpanlar 1) şehrin "
          "teslimatlarının pencere kapanışına kalan payının medyanı ve penceresini kaçıran teslimat (hikaye.pencere)")

    def dk(x):
        return "—" if x is None else s(x, 0)

    satir = [[c, gun_saat(x["lumoda_kalkis_medyan_dk"]), gun_saat(x["k2_kalkis_medyan_dk"]),
              "—" if x["kalkis_kayma_medyan_dk"] is None else isaretli(x["kalkis_kayma_medyan_dk"], 0),
              dk(x["lumoda_plan_pay_medyan_dk"]), dk(x["k2_plan_pay_medyan_dk"]),
              s(int(x["lumoda_plan_gec"])), s(int(x["k2_plan_gec"]))] for c, x in d["sehirler"].items()]
    tablo(["şehir", "Lumoda kalkış", "K2 kalkış", "kayma (dk)", "Lumoda plan payı (dk)", "K2 plan payı (dk)",
           "Lumoda planda geç", "K2 planda geç"], satir)


def k3(v: Veri) -> None:
    """Yazı 4 (R42): K3'ün yöntemi, seferleri, çok şehirli seferler ve onlardaki geç, sınırdaki şehirler, şehir çifti."""
    baslik("K3")
    d = v.k["k3"]
    print("  K3: gün başına her rotalı teslimat tek duraklı seferle başlar (Lumoda'nın parsiyeli parsiyel kalır; araca "
          "sığmayan teslimat Lumoda'nın kuralıyla bölünür: dolu parçalar kendi seferiyle gider, yalnız kalan parça "
          "birleşmeye girer; birlestirme.baslangic); tasarruf s(a, b) = km(DEPO, a) + km(b, DEPO) − λ × km(a, b) "
          f"(λ = {s(sb.TASARRUF_LAMBDA, 1)}), büyükten küçüğe bir kez taranır; a bir seferin son, b başka bir seferin ilk "
          "durağıysa iki sefer şu koşulların hepsi tutarsa birleşir: yük, mağazaların kabul ettiği araçlardan yükü taşıyan "
          "en küçüğüne sığar (palet, hacim, ağırlık); kalkışı K2'nin kuralı seçer ve birleşik sefer planda (pay 0) "
          "parçalarının toplamından çok geç durak bırakmaz; planlanan sürüş haftalık sürüş sınırını aşmaz; planlanan TL "
          "parçalarınkinin toplamından küçüktür; sonra her sefere K2'nin sefer adımı (birlestirme.k3_birlestirme: "
          "birlestirme.tasarruflar, birlestirme.birlestir, pencere.surus_siniri_icinde, pencere.sefer_sec)")
    print(f"  güvenlik payı {d['guvenlik_dk']} dk (kalibrasyondan); haftalık sürüş sınırı {s(d['haftalik_surus_dk'], 0)} dk "
          f"({s(d['haftalik_surus_dk'] / 60, 0)} saat)")
    o3, o0 = v.manset["K3"][0], v.lum[0]
    print(f"  seferler (planlanan, yoldan bağımsız; yol 0 ölçümü): sefer K3 {s(int(o3['rota']))}, Lumoda {s(int(o0['rota']))}; "
          f"sefer başına durak K3 {s(o3['durak_satiri'] / o3['rota'], 2)}, Lumoda {s(o0['durak_satiri'] / o0['rota'], 2)}; "
          f"birden çok şehre uğrayan sefer K3 {s(int(d['cok_sehirli_sefer']))} / {s(int(d['sefer']))} "
          f"({yd(d['cok_sehirli_sefer'] / d['sefer'] * 100, 1)}), Lumoda {s(int(v.k['sahne']['lumoda']['cok_sehirli_sefer']))}")
    print(f"  çok şehirli seferde payı olan teslimat {s(int(d['cok_sehirli_teslimat']))} / {s(int(d['teslimat']))} "
          f"({yd(d['cok_sehirli_teslimat'] / d['teslimat'] * 100, 1)}); geç (yol medyanı) {s(statistics.median(d['gec'].values()), 0)}, "
          f"bunun çok şehirli seferlerde olanı {s(statistics.median(d['gec_cok_sehirli'].values()), 0)}; yol başına çok "
          f"şehirli payının medyanı {yd(statistics.median(d['gec_cok_sehirli'][y] / d['gec'][y] * 100 for y in d['gec'] if d['gec'][y]), 1)}")
    print("  sınırdaki şehirler (SAHNE (a)): geç, yol medyanı; fark yol başına eşleşik farkların medyanı; rotalı teslimat ve "
          "çok şehirli seferde olanı; en sık ortak şehir: aynı çok şehirli seferde (sefer; önce: şehir ortağından önce)")
    satir = []
    for c, x in d["sehirler"].items():
        lg, kg = x["lumoda_gec"], x["k3_gec"]
        ortak = sorted(x["ortak"].items(), key=lambda kv: (-kv[1]["sefer"], kv[0]))
        en = "—" if not ortak else f"{ortak[0][0]} {s(int(ortak[0][1]['sefer']))} (önce {s(int(ortak[0][1]['once']))})"
        satir.append([c, s(statistics.median(lg.values()), 0), s(statistics.median(kg.values()), 0),
                      isaretli(statistics.median(kg[y] - lg[y] for y in lg), 0), s(int(x["teslimat"])),
                      s(int(x["cok_sehirli_teslimat"])), en])
    tablo(["şehir", "Lumoda geç", "K3 geç", "fark", "teslimat", "çok şehirli seferde", "en sık ortak şehir"], satir)
    print("  sınırdaki şehirlerin turları (tur: seferin uğradığı şehirler sırasıyla; şehrin o turdaki teslimatı ve geçi, "
          "yol medyanı; geçi en çok iki tur):")
    for c, x in d["sehirler"].items():
        tur = sorted(x["turlar"].items(),
                     key=lambda kv: (-statistics.median(kv[1]["gec"].values()), -kv[1]["teslimat"], kv[0]))[:2]
        if tur:
            print(f"    {c}: " + "; ".join(f"{ad} {s(int(z['teslimat']))} teslimat, "
                                         f"{s(statistics.median(z['gec'].values()), 0)} geç" for ad, z in tur))
    print(f"  planda (bütün çarpanlar 1) penceresini kaçıran teslimat K3 {s(int(d['plan_gec']))}; kiralık araç tutulan "
          f"pazartesi (planlanan ölçüm) Lumoda {s(int(d['kiralik_pazartesi']['K0']))} / {s(int(d['pazartesi']))}, "
          f"K3 {s(int(d['kiralik_pazartesi']['K3']))} / {s(int(d['pazartesi']))}")

    def oran(k_: str) -> str:
        x = d["konum"][k_]
        g = statistics.median(x["gec"].values())
        return f"{s(g, 0)} / {s(int(x['teslimat']))} ({yd(g / x['teslimat'] * 100, 1) if x['teslimat'] else '—'})"

    print("  teslimatın şehrinin seferdeki sırasına göre geç (yol medyanı) / teslimat (hikaye.birlestirme; bölünen "
          f"teslimat ilk parçasının seferiyle): tek şehirli seferde {oran('tek')}; çok şehirli seferde 1. şehir "
          f"{oran('1')}, 2. şehir {oran('2')}, 3. ve sonraki şehir {oran('3+')}")
    c = d["cift"]
    if c is None:
        print("  şehir çifti yok (rotalı sınır şehri ikiden az)")
        return
    a, b = c["sehir"], c["komsu"]
    print(f"  şehir çifti {a} ve {b}: Lumoda'nın yol 0'da en çok geç kaldığı rotalı sınır şehri ve ona en yakın rotalı "
          f"sınır şehri (hikaye.birlestirme); km, mağazaların medyanı: DEPO → {a} {s(c['km_depo_sehir'], 0)} km, "
          f"{b} → DEPO {s(c['km_komsu_depo'], 0)} km, {a} ↔ {b} {s(c['km_arasi'], 0)} km; tasarruf "
          f"{s(yuv(c['km_depo_sehir']) + yuv(c['km_komsu_depo']) - sb.TASARRUF_LAMBDA * yuv(c['km_arasi']), 0)} km "
          f"(basılan km'lerle, λ = {s(sb.TASARRUF_LAMBDA, 1)}; mesafe tablosu "
          + ("simetrik: a → b = b → a)" if c["mesafe_simetrik"] else "simetrik değil)"))
    print(f"  palet, pazartesi başına medyan: {a} {s(c['palet_sehir_medyan'], 0)}, {b} {s(c['palet_komsu_medyan'], 0)}; ikisinin "
          f"mağazalarının kabul ettiği en büyük araç {s(c['kapasite_palet'], 0)} palet; ikisinin de teslimat aldığı pazartesi "
          f"{s(int(c['ikisi_pazartesi']))}, yükleri bir araca sığan {s(int(c['sigan_pazartesi']))}; K3'te ikisine aynı seferde "
          f"uğrayan sefer {s(int(c['ortak_sefer']))} ({s(int(c['ortak_pazartesi']))} pazartesi); bu pazartesilerden yükleri bir "
          f"araca sığan {s(int(c['ortak_sigan_pazartesi']))}, yalnız {a} yükü aracı aşan {s(int(c['ortak_sehir_asan_pazartesi']))}"
          + (f"; bu pazartesilerde {a}'nın bölünen teslimatı {s(int(c['ortak_sehir_bolunen']))}, {a}'nın teslimatlarını "
             f"taşıyan sefer pazartesi başına {s(min(c['ortak_sehir_sefer']))}–{s(max(c['ortak_sehir_sefer']))} "
             f"(medyan {s(statistics.median(c['ortak_sehir_sefer']), 0)})" if c["ortak_sehir_sefer"] else ""))


def _olculen_fark(o: dict[int, dict], taban: dict[int, dict]) -> str:
    """İki kolun ölçülen farkı (toplam, rotalı, parsiyel): yol başına eşleşik farkların medyanı."""
    return ", ".join(f"{ad} {mtl_fark(fark_medyani(o, taban, alan))}" for alan, ad in
                     (("tl", "toplam"), ("tl_rota", "rotalı"), ("tl_parsiyel", "parsiyel")))


def k4(v: Veri) -> None:
    """Yazı 5 (R42, R17): K4'ün yöntemi, uzak teslimatın tek başına seçeneği, kendi araca geçenler, tip, K4 − K3."""
    baslik("K4")
    d = v.k["k4"]
    print("  K4: K3'ün birleştirmesi, üstüne: Lumoda'nın parsiyel teslimatı da tek duraklı kendi araç seferiyle birleşmeye "
          "aday olur (bir araca sığmayan ya da tek başına sürüş sınırını aşan aday olmaz); tek kalırsa, kendi aracı "
          "parsiyelden ucuz değilse ya da planda geç kalıyorsa (R18) parsiyel kalır; Lumoda'nın rotalı teslimatı parsiyele "
          "itilmez; her seferde mağazaların kabul ettiği ve yükü taşıyan her araç tipi denenir (sıra ve kalkış K2'nin sefer "
          "adımıyla); gün başına her sefer en ucuz tipiyle başlar, sonra bir seferi boşta öz aracı olan başka bir tipe "
          "almak günün TL'sini düşürdükçe en çok düşüren alınır (kiralık: o tipteki öz filo doluysa, sefer bedeli × "
          f"{s(v.k['maliyet']['kiralik_prim'], 2)}) (arac.k4_arac: arac.uzak_adaylar, "
          "arac.kendi_araci_izinli, arac.tip_secenekleri, arac.filo_sec)")
    print(f"  uzak teslimat, tek başına (hikaye.arac: arac.uzak_adaylar, K4'ün ayarıyla): Lumoda'nın parsiyel teslimatı "
          f"{s(int(d['lumoda_parsiyel']))}; tek başına kendi araç seferine aday {s(int(d['aday']))}; kendi araç TL'si ÷ "
          f"parsiyel TL, medyan {s(d['oran_medyan'], 2)}; tek başına parsiyelden ucuz {s(int(d['tek_ucuz']))}; ucuzken "
          f"planda geç kaldığı için parsiyel kalan (R18) {s(int(d['tek_ucuz_planda_gec']))}")
    sehir = ", ".join(f"{c} {s(int(n))}" for c, n in d["kendi_araca_sehir"].items())
    print(f"  K4'te Lumoda'nın parsiyelinden kendi araca geçen teslimat {s(int(d['kendi_araca']))}"
          + (f" ({sehir})" if sehir else "")
          + f"; taşıyan sefer {s(int(d['kendi_araca_sefer']))}, yalnız böyle teslimat taşıyan {s(int(d['yalniz_uzak_sefer']))}; "
          f"bu teslimatlarda geç (yol medyanı) {s(statistics.median(d['kendi_araca_gec'].values()), 0)}")
    print(f"  araç tipi: yükü taşıyan en küçük uygun tipten (zaman.uygun_tipler) büyük tiple giden sefer {s(int(d['tip_buyuk']))} / "
          f"{s(int(d['sefer']))}")
    print(f"  K4 − K3, yol başına eşleşik farkların medyanı: {_olculen_fark(v.manset['K4'], v.manset['K3'])}")
    p3, p4 = d["planlanan"]["K3"], d["planlanan"]["K4"]
    f = p4["toplam"] - p3["toplam"]
    print(f"  K4 − K3, planlanan (çarpanlar 1, yoldan bağımsız): toplam {mtl_fark(f)} = {isaretli(f, 0)} TL, rotalı "
          f"{mtl_fark(p4['rotali'] - p3['rotali'])}, parsiyel {mtl_fark(p4['parsiyel'] - p3['parsiyel'])}; K3 {mtl(p3['toplam'])}, "
          f"K4 {mtl(p4['toplam'])} M TL")


def k5(v: Veri) -> None:
    """Yazı 6 (R42, R43): K5'in yöntemi (yerel arama) ve K4'e eklediği (ölçülen K5 − K4, eşleşik)."""
    baslik("K5")
    a = v.k["ayarlar"]["K5"]
    print("  K5: K4'ün günü üstünde gün başına yerel arama; her turda üç hamle bu sırayla denenir: taşı (bir seferin bir "
          "durağı başka bir seferin herhangi bir konumuna), değiştir (iki seferin birer durağı yer değiştirir), sefer içi "
          "2-opt (bir seferin durakları arasındaki bir parça ters çevrilir); yeni sefer açılmaz, boşalan sefer silinir; "
          "Lumoda'nın parsiyel teslimatı parsiyele de, parsiyelden bir sefere de taşınabilir; Lumoda'nın rotalı teslimatı "
          "parsiyele itilmez; hamlenin seferleri K3'ün koşullarını tutar (bir araca sığar; planda pay 0'da yerini aldığı "
          "seferlerden çok geç durak bırakmaz; planlanan sürüş sürüş sınırını aşmaz) ve günün planda geç durağı artmaz; "
          "araç tipleri K4'ün filo adımıyla yeniden seçilir; günün planlanan TL'sini düşüren ilk hamle uygulanır ve yeni "
          f"tur başlar; en çok {s(int(a['yerel_tur']))} tur (YEREL_TUR), hamlesiz tur aramayı bitirir (yerel.k5_birlesik: "
          "yerel.gun_ara)")
    print(f"  güvenlik payı {int(a['guvenlik_dk'])} dk (kalibrasyondan)")
    print(f"  K5 − K4, yol başına eşleşik farkların medyanı: {_olculen_fark(v.manset['K5'], v.manset['K4'])}")


def baglayici(v: Veri) -> None:
    baslik("BAĞLAYICI BOYUT")
    print("  seferin en dolu boyutu (yük ÷ tipin kapasitesi; palet, hacim, ağırlık) ve toplam yük ÷ toplam kapasite; "
          "planlanan yük, yoldan bağımsız (yol 0)")
    satir = []
    for ad in KOLLAR:
        o = v.manset[ad][0]
        n = o["rota"]
        satir.append([ADLAR[ad], s(int(n))] + [f"{s(int(o[f'baglayici_{b}']))} ({yd(o[f'baglayici_{b}'] / n * 100, 1)})"
                                               for b in ("palet", "hacim", "agirlik")]
                     + [yd(o[f"doluluk_{b}"] * 100, 1) for b in ("palet", "hacim", "agirlik")])
    tablo(["kol", "sefer", "palet bağlar", "hacim bağlar", "ağırlık bağlar", "palet dol.", "hacim dol.",
           "ağırlık dol."], satir)


def egri(v: Veri) -> None:
    baslik("EĞRİ")
    g5 = v.ayar["K5"]
    print(f"  K5, güvenlik payı ızgarası; manşet, 5 yol; TL ve geç yol medyanı; fark eşleşik. Hiçbir nokta manşet "
          f"seçmez (manşetin ayarı kalibrasyondan: {g5} dk). Lumoda: TL {mtl(med(v.lum, 'tl'))}, geç "
          f"{s(med(v.lum, 'gec'), 0)}")
    satir = []
    for g, o in sorted(v.egri.items()):
        kos = kosul(o, v.lum)
        satir.append([f"{g}" + (" ← kalibrasyon" if g == g5 else ""), mtl(med(o, "tl")), mtl_fark(fark_medyani(o, v.lum)),
                      yd(fark_yuzdesi(o, v.lum), 2), s(med(o, "gec"), 0), isaretli(med(o, "gec") - med(v.lum, "gec"), 0),
                      yd(med(o, "zamaninda_pay") * 100, 2), f"{kos.tutan_yol}/5"])
    tablo(["g (dk)", "TL", "fark", "fark %", "geç", "geç − Lumoda", "zamanında", "koşul"], satir)


def uzaklik(v: Veri) -> None:
    baslik("OPTİMUMA UZAKLIK")
    t = v.k["tam"]
    print(f"  güvenlik payı 0'da ({t['guvenlik_dk']} dk; R24), yol 0 (yayımlanan veri), planlanan TL ile: tek bir "
          f"pazartesinin tek bir bölgesinde K5'in kendi araçla götürdüğü {sb.PULP_EN_AZ_TESLIMAT}–"
          f"{sb.PULP_EN_COK_TESLIMAT} teslimatlık örneklerde K5 ↔ tam model (PuLP/CBC)")
    print(f"  örnek kuralı (R26, R29): manşet pazartesilerinin (gün, bölge) kümeleri, K5'in tam gün planında (Ayar(), "
          f"pay 0) kendi araçla giden teslimatları: {s(t['kume'])} küme; {sb.PULP_EN_AZ_TESLIMAT}–"
          f"{sb.PULP_EN_COK_TESLIMAT} teslimatlık {s(t['aralikta'])} ("
          + ", ".join(f"{b} {s(n)}" for b, n in t["aralikta_bolge"].items()) + "); kurulabilirlik süzgecinden "
          f"(Lumoda'da rotalı her parçanın tek başına ihlalsiz rotası) düşen {s(t['aralikta'] - t['kurulabilir'])}; "
          f"(tarih, bölge) sırası, tohum {sb.PULP_TOHUM} ile karıştırılıp ilk {sb.PULP_ORNEK_SAYISI}: {s(t['secilen'])} "
          f"örnek; CBC örnek başına {sb.PULP_SURE_SN} sn")
    u = pd.DataFrame(t["satirlar"])
    satir = []
    for r in u.itertuples():
        if r.optimal:
            fark = yd(r.fark_yuzde, 2)
        elif _yok(r.alt_sinir):
            fark = "— (alt sınır yok)"
        else:
            fark = "en çok " + yd(r.fark_yuzde, 2)
        satir.append([r.ornek, s(int(r.n)), s(r.k5_tl, 0), s(r.tam_tl, 0), s(r.alt_sinir, 0),
                      "evet" if r.optimal else "hayır", fark, s(r.sure_sn, 1)])
    tablo(["örnek", "n", "K5 TL", "tam TL", "alt sınır", "optimal", "fark", "süre sn"], satir)
    bilinen = u[~u.fark_yuzde.isna()]
    print(f"  optimal çözülen {s(int(u.optimal.sum()))}/{s(len(u))}"
          + ("" if u.optimal.all() else "; optimal olmayanların farkı alt sınıra göre: en çok"))
    print(f"  fark: ortalama {yuzde(bilinen.fark_yuzde.mean())}, medyan {yuzde(bilinen.fark_yuzde.median())}, en çok "
          f"{yuzde(bilinen.fark_yuzde.max())}; K5'in optimumdan pahalı olduğu örnek "
          f"{s(int((bilinen.fark_yuzde > 1e-9).sum()))}/{s(len(bilinen))}")
    taban = bilinen.tam_tl.where(bilinen.optimal, bilinen.alt_sinir)
    print(f"  toplam TL üstünden fark {yuzde((bilinen.k5_tl.sum() - taban.sum()) / taban.sum() * 100)}")
    u["bolge"] = u.ornek.str.split(" ", n=1).str[1]
    for b, x in u[~u.fark_yuzde.isna()].groupby("bolge"):
        print(f"  {b}: {s(len(x))} örnek, ortalama {yd(x.fark_yuzde.mean(), 2)}, en çok {yd(x.fark_yuzde.max(), 2)}")
    print(f"  cümle: \"sezgisel yöntem küçük örneklerde en iyinin ortalama {yd(bilinen.fark_yuzde.mean(), 1)} "
          f"yakınında\" (güvenlik payı 0'da; uzak bölgelerin küçük günlerinde)")


ARAC = {"kamyonet": "kamyonet", "kamyon": "kamyon", "tir": "tır"}
GUN_ADI = {0: "pazartesi", 1: "salı", 2: "çarşamba", 3: "perşembe", 4: "cuma"}


def saat(dk: float) -> str:
    """Günün dakikası → "SS:DD" (1440'ı aşan dakika ertesi günün saatidir)."""
    d = int(round(dk)) % 1440
    return f"{d // 60:02d}:{d % 60:02d}"


GUNLER = ("pazartesi", "salı", "çarşamba", "perşembe", "cuma", "cumartesi", "pazar")


def gun_saat(dk: float | None) -> str:
    """Pazartesinin 00.00'ından dakika → "salı 09:31"; None → "—"."""
    if dk is None:
        return "—"
    d = int(round(dk))
    return f"{GUNLER[d // 1440 % 7]} {saat(d)}"


def sahne(v: Veri) -> None:
    baslik("SAHNE")
    h = v.k["sahne"]
    print(f"  (a) sürüş sınırı ({s(h['sinir_dk'] / 60, 0)} saat = {s(h['sinir_dk'], 0)} dk) ± {sb.SAHNE_YAKIN_DK} dk "
          "içindeki şehirler (DEPO'dan mağazaya planlanan sürüş, mağazaların medyanı); Lumoda, manşet, yol 0:")
    tablo(["şehir", "sürüş dk", "geç", "rotalı teslimat"],
          [[c, s(x["surus_dk"], 0), s(int(x["gec"])), s(int(x["teslimat"]))] for c, x in h["yakin_sehirler"].items()])
    print(f"  en çok geç kalınan: {h['sehir']} — planlanan sürüş {s(h['surus_dk'], 0)} dk ({s(h['surus_dk'] / 60, 1)} "
          f"saat); {h['gun_sayisi']} pazarteside {s(int(h['gec']))} geç teslimat / {s(int(h['teslimat']))} rotalı "
          f"teslimat ({yd(h['gec'] / h['teslimat'] * 100, 1)}), {s(int(h['sefer']))} sefer")
    print(f"  (b) {h['uzak_sehir']}: parsiyel TL {mtl(h['uzak_parsiyel_tl'])} M TL ({h['gun_sayisi']} pazartesi), "
          f"pazartesi başına {s(h['uzak_parsiyel_tl_pazartesi'], 0)} TL; parsiyel teslimat "
          f"{s(int(h['uzak_parsiyel_teslimat']))}, {s(h['uzak_parsiyel_palet'], 0)} palet; Lumoda'nın bütün parsiyel "
          f"TL'sinin {yd(h['uzak_parsiyel_tl'] / h['parsiyel_tl'] * 100, 1)}'i")
    print(f"  {h['uzak_sehir']} için geç kalma söylenmez: parsiyelin zaman modeli yok")
    print(f"  {h['uzak_sehir']}: planlanan sürüş {s(h['uzak_surus_dk'], 0)} dk ({s(h['uzak_surus_dk'] / 60, 1)} saat; "
          f"günlük sürüş sınırının {s(h['uzak_surus_dk'] / h['sinir_dk'], 1)} katı); Lumoda'da rotalı teslimat "
          f"{s(int(h['uzak_rotali_teslimat']))}")
    bant = [f"{s(a, 0)}–{s(u, 0)} km {s(tl, 0)} TL" if u is not None else f"{s(a, 0)}+ km {s(tl, 0)} TL"
            for a, u, tl in h["parsiyel_tarife"]]
    print(f"  parsiyel tarifesi (palet başına, DEPO'dan km dilimi): {'; '.join(bant)}")
    print(f"  Lumoda'nın parsiyele verdiği mağazaların DEPO'ya en yakını {s(h['parsiyel_en_yakin_km'], 0)} km; "
          f"rotalı gönderdiklerinin en uzağı {s(h['rotali_en_uzak_km'], 0)} km")
    L = h["lumoda"]
    print(f"  (c) Lumoda, manşet, yol 0: sefer {s(int(L['sefer']))} / {s(int(L['pazartesi']))} pazartesi = pazartesi "
          f"başına {s(L['sefer_pazartesi'], 1)}")
    dilim = ", ".join(f"{k} {s(int(n))}" for k, n in L["kalkis_dilim"].items())
    print(f"  kalkış (pazartesinin 00:00'ından dakika): {s(L['kalkis_dk_en_erken'], 0)}–{s(L['kalkis_dk_en_gec'], 0)}; "
          f"ertesi gün (salı) kalkan sefer {s(int(L['ertesi_gun_kalkan']))} / {s(int(L['sefer']))}; "
          f"salı kalkış saati: {dilim}")
    print(f"  birden çok şehre uğrayan sefer {s(int(L['cok_sehirli_sefer']))} / {s(int(L['sefer']))}")
    print(f"  kiralık sefer {s(int(L['kiralik_sefer']))}; kiralık seferin çıktığı (pazartesi, araç tipi) kümesi "
          f"{s(int(L['kiralik_kume']))}, bunlardan kendi filonun o tipteki bütün araçlarının seferde olduğu "
          f"{s(int(L['kiralik_kume_filo_dolu']))}")
    print(f"  sürücü kuralı: günlük sürüş {s(h['sinir_dk'], 0)} dk, günlük dinlenme {s(L['gunluk_dinlenme_dk'], 0)} dk")
    print("  sınırdaki şehirlerin seferleri (sefer, uğradığı şehre göre; kalkış ve varış saatleri pazartesiye göre gün):")
    tablo(["şehir", "sefer", "teslimat alan pzt", "tek seferli pzt", "geçli pzt", "araç", "en sık kalkış",
           "dinlenmeli sefer", "en sık varış", "pencere açılış", "pencere kapanış"],
          [[c, s(int(x["sefer"])), s(int(x["pazartesi"])), s(int(x["tek_seferli_pazartesi"])),
            s(int(x["gec_pazartesi"])), ", ".join(f"{ARAC.get(a, a)} {s(int(n))}" for a, n in x["arac"].items()),
            f"{x['kalkis_saat']:02d}:00 ({s(int(x['kalkis_saat_sefer']))})", s(int(x["dinlenen_sefer"])),
            f"{GUN_ADI.get(x['varis_gunu'], x['varis_gunu'])} ({s(int(x['varis_gunu_teslimat']))})",
            "–".join(saat(dk) for dk in x["pencere_bas_dk"]), "–".join(saat(dk) for dk in x["pencere_bit_dk"])]
           for c, x in h["yakin_sehirler"].items()])


def demo(v: Veri) -> None:
    baslik("DEMO")
    d = v.k["demo"]
    print(f"  {tarih(d['gun'])}, yol 0. Gerekçe: manşet pazartesilerinde Lumoda'nın yol 0 TL'sine göre sırada "
          f"{d['sira']}. / {d['gun_sayisi']} (medyan {d['medyan_sira']}.): {s(d['gun_tl'], 0)} TL; sıradan bir pazartesi")
    print("  demonun kolları (R36): Lumoda, manşet kolu K2 ve K5; demo kartları bu satırlardan (bin TL bir ondalık; "
          "doluluk kartı palet doluluğu, bağlayan boyut: R37)")
    satir = []
    for ad in kosucu.DEMO_KOLLARI:
        o = d["kollar"][ad]["ozet"]
        satir.append([ADLAR[ad], s(int(o["rota"])), s(int(o["kiralik_rota"])), s(o["tl"], 0), s(o["tl"] / 1000, 1),
                      s(o["tl_rota"], 0), s(o["tl_parsiyel"], 0), s(int(o["parsiyel_teslimat"])),
                      yd(o["doluluk_palet"] * 100, 1), yd(o["hacim_dolulugu"] * 100, 1), s(o["km"], 0),
                      s(int(o["gec"]))])
    tablo(["kol", "sefer", "kiralık", "TL", "bin TL", "rotalı", "parsiyel", "parsiyel teslimat", "palet dol.",
           "hacim dol.", "km", "geç"], satir)
    k0 = d["kollar"]["K0"]["ozet"]
    for ad in kosucu.DEMO_KOLLARI[1:]:
        o = d["kollar"][ad]["ozet"]
        print(f"  {ADLAR[ad]}: fark: {isaretli(o['tl'] - k0['tl'], 0)} TL ({yd((o['tl'] - k0['tl']) / k0['tl'] * 100, 2)}), "
              f"sefer {isaretli(int(o['rota']) - int(k0['rota']))}")


def tum157(v: Veri) -> None:
    baslik("157 GÜN")
    print(f"  ikincil satır: {v.gun['tum']} pazartesi (kalibrasyon dahil), manşet ayarlarıyla, 5 yol; yol medyanı")
    lum = v.tum["K0"]
    satir = []
    for ad in KOLLAR:
        o = v.tum[ad]
        kos = kosul(o, lum)
        satir.append([ADLAR[ad], mtl(med(o, "tl")), mtl_fark(fark_medyani(o, lum)), yd(fark_yuzdesi(o, lum), 2),
                      s(med(o, "gec"), 0), f"{kos.tutan_yol}/5"])
    tablo(["kol", "TL", "fark", "fark %", "geç", "koşul"], satir)


def sinirlar(v: Veri) -> None:
    baslik("SINIRLAR")
    for x in ("yalnız pazartesi teslimatları ölçülür; pazartesi dışı Lumoda'nın kuralıyla kalır",
              "parsiyelin zaman modeli yok: parsiyel teslimatın geç kalıp kalmadığı ölçülmez; Lumoda'nın rotalı "
              "gönderdiğini parsiyele itmek geç sayılır",
              "geç kalmaya TL bedeli konmadı: geç sayısı ayrı bir koşuldur (beş yolun her birinde ≤ Lumoda)",
              "araç kimliği pazartesiler arasında taşınmaz: her pazartesi tek dalga; haftalık sürüş sınırı sefer "
              "başına sınanır",
              "optimuma uzaklık (PuLP) planlanan maliyetle, güvenlik payı 0'da ve küçük örneklerde; ölçülen TL değil",
              "kaynak yalnız DEPO; teslim günü, sıklık ve depo hazırlık saati değişmez",
              "kalibrasyon yalnız 2023'te, yol 0'da; manşet (2024–2025, 5 yol) örneklem dışı"):
        print(f"  - {x}")


_TOPLAM_TOL = 1e-9  # göreli: yılların toplamı ile bütünün ölçümü yalnız toplama sırasında ayrışır


def _ayni_toplam(parcalar: list[float], butun: float) -> bool:
    return abs(sum(parcalar) - butun) <= _TOPLAM_TOL * max(1.0, abs(butun))


def yillar_toplanir(v: Veri) -> bool:
    """Yılların ölçümleri manşetin ve kalibrasyonun ölçümlerine toplanır (her kol, her yol)."""
    man = [y for y, x in v.yil.items() if x["tur"] == "manset"]
    kal = [y for y, x in v.yil.items() if x["tur"] == "kal"]
    if sum(v.yil[y]["gun"] for y in man) != v.gun["manset"] or sum(v.yil[y]["gun"] for y in kal) != v.gun["kal"]:
        return False
    for ad in KOLLAR:
        for alan in ("tl", "gec", "teslimat"):
            for yol in sb.YOLLAR:
                if not _ayni_toplam([float(v.yil[y]["kollar"][ad][yol][alan]) for y in man],
                                    float(v.manset[ad][yol][alan])):
                    return False
            if not _ayni_toplam([float(v.yil[y]["kollar"][ad][0][alan]) for y in kal], float(v.k["kal_yol0"][ad][alan])):
                return False
    return True


def korunum_bolumu(v: Veri) -> None:
    baslik("KORUNUM")
    k = v.k
    gecersiz = v.gecersiz()
    denetim: list[tuple[str, bool]] = []
    olcumler = [("kal", ad, 0, o) for ad, o in k["kal_yol0"].items()]
    olcumler += [("manset", ad, y, o) for ad, x in v.manset.items() for y, o in x.items()]
    olcumler += [("tum157", ad, y, o) for ad, x in v.tum.items() for y, o in x.items()]
    olcumler += [("egri", "K5", y, o) for g, x in v.egri.items() for y, o in x.items()]
    olcumler += [(f"yil{yil}", ad, y, o) for yil, x in v.yil.items() for ad, oy in x["kollar"].items()
                 for y, o in oy.items()]
    temiz = [(b, ad, y) for b, ad, y, o in olcumler if not (o["kapasite_ihlali"] or o["surucu_ihlali"])]
    kirli = [(b, ad, y) for b, ad, y, o in olcumler if o["kapasite_ihlali"] or o["surucu_ihlali"]]
    denetim.append(("ihlalli ölçüm yalnız manşette GEÇERSİZ olan kollarda",
                    all(ad in gecersiz for _, ad, _ in kirli)))
    denetim.append(("K0 yol 0 seferleri yayımlanan lumoda_rota_maliyet ile aynı", k["korunum"]["k0_yol0_yayimlanan"]))
    denetim.append(("K0 geçi yayımlanan lumoda_rota_durak'ın zamansız teslimatları",
                    k["korunum"]["k0_gec_olculen"] == k["korunum"]["k0_gec_yayimlanan"]))
    denetim.append(("kalibrasyonun lumoda_gec0'ı K0'ın yol 0 kalibrasyon ölçümü",
                    int(k["kalibrasyon"]["lumoda_gec0"]) == int(k["kal_yol0"]["K0"]["gec"])))
    denetim.append(("kalibrasyonun seçtiği satırın geçi kal_yol0'ın geçi (aynı ayar, aynı ölçüm)",
                    all(int(next(r["gec"] for r in x["tablo"] if r["kimlik"] == x["ayar"]["kimlik"]))
                        == int(k["kal_yol0"][ad]["gec"]) for ad, x in k["kalibrasyon"]["kollar"].items())))
    denetim.append(("manşet ayarları kalibrasyonun ayarları",
                    all(k["ayarlar"][ad]["kimlik"] == k["kalibrasyon"]["kollar"][ad]["ayar"]["kimlik"] for ad in KOLLAR)))
    denetim.append(("eğrinin kalibrasyon noktası manşetin K5 ölçümü", v.egri.get(v.ayar["K5"]) == v.manset["K5"]))
    denetim.append(("eğri ızgarası IZGARA_GUVENLIK_DK", sorted(v.egri) == list(sb.IZGARA_GUVENLIK_DK)))
    denetim.append(("gün sayıları 52 / 105 / 157", (v.gun["kal"], v.gun["manset"], v.gun["tum"]) == (52, 105, 157)))
    denetim.append(("her ölçüm kendi gün kümesinin bütün günlerinde",
                    all(o["gun"] == (v.yil[b[3:]]["gun"] if b.startswith("yil") else
                                     v.gun[{"kal": "kal", "manset": "manset", "egri": "manset", "tum157": "tum"}[b]])
                        for b, _, _, o in olcumler)))
    denetim.append(("yıllar: 2024 + 2025 manşete, 2023 yol 0 kalibrasyon ölçümüne toplanır (TL, geç, payda); "
                    "yıl günleri 52 / 105", yillar_toplanir(v)))
    denetim.append(("yollar 0–4", all(sorted(x) == list(sb.YOLLAR) for x in [*v.manset.values(), *v.tum.values(),
                                                                          *v.egri.values()])))
    denetim.append(("K0'ın farkı her yolda 0", all(abs(x) < _TOL for x in farklar(v.lum, v.lum).values())))
    u = pd.DataFrame(k["tam"]["satirlar"])
    denetim.append(("tam güvenlik payı 0'da (R24)", int(k["tam"]["guvenlik_dk"]) == 0))
    denetim.append(("tam ≤ K5 her örnekte", bool((u.tam_tl <= u.k5_tl + _TOL).all())))
    denetim.append(("alt sınır ≤ tam", bool((u.alt_sinir.isna() | (u.alt_sinir <= u.tam_tl + 1e-4)).all())))
    denetim.append(("demo günü manşette Lumoda'nın medyan TL'li pazartesisi", k["demo"]["sira"] == k["demo"]["medyan_sira"]))
    denetim.append(("parametreler bugünkü sabitler", all(json.dumps(getattr(sb, ad)) == json.dumps(x)
                                                         for ad, x in k["parametreler"].items())))
    n = korunum(denetim)
    print(f"  {n} denetim tuttu: " + "; ".join(ad for ad, _ in denetim))
    if kirli:
        print(f"  {s(len(temiz))} / {s(len(olcumler))} ölçümde (blok × kol × yol) kapasite ihlali = sürücü ihlali = 0; "
              f"ihlalli: {s(len(kirli))}; GEÇERSİZ: {', '.join(gecersiz)}")
    else:
        print(f"  {s(len(temiz))} ölçümde (blok × kol × yol) kapasite ihlali = sürücü ihlali = 0; haftalık sürüş "
              "sınırı sürücü ihlali üretmedi")
    print(f"  plan önbelleği: {s(int(k['plan_dosyasi']))} günlük plan, her biri plan denetiminden geçti; tazelik: "
          "kol kodu, ölçüm kodu, koşucu kodu, kalibrasyon kodu ve katman meta.json'u bugünküyle aynı")


BOLUMLER = (kesif, lumoda, maliyet, parametreler, kalibrasyon, ana_tablo, yollar_bolumu, manset, yillar, kalemler, k1, k2,
            k3, k4, k5, baglayici,
            egri, uzaklik, sahne, demo, tum157, sinirlar, korunum_bolumu)


def govde(v: Veri) -> None:
    print("ROTA OPTİMİZASYONU — rapor (cikti/kosu.json)")
    for b in BOLUMLER:
        b(v)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rapor.py", description=__doc__.split("\n")[0])
    p.add_argument("--kosu", type=Path, default=KOSU)
    a = p.parse_args(argv)
    try:
        v = Veri(oku(a.kosu))
    except Eksik as e:
        print(f"Eksik: {e}", file=sys.stderr)
        return 1
    except (KeyError, TypeError, ValueError) as e:
        print(f"Eksik: kosu.json biçimi: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    kod, metin = tamponla(lambda: govde(v))
    if kod:
        return kod
    sys.stdout.write(metin)
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

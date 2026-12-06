"""Koleksiyonu Daraltmak dizisinin (SKU rasyonalizasyonu, 6 yazı) yayımlanacak BÜTÜN sayıları buradan basılır (v4).

    cd vakalar/rasyonalizasyon
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m rasyonalizasyon.oyun izgara --blok yol0 --blok yollar --blok derinlik --olc
    PYTHONIOENCODING=utf-8 .venv/Scripts/python analiz.py                     # cikti/analiz.json (koşusuz)
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py                 # cikti/hikaye.json + site demo dosyası (Görev 9)
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py --taslak            # eksik ya da eski girdiyle biçim denetimi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py --kucuk             # cikti/kucuk/ (geliştirme)

Kalıcı kural: yazıya yeni bir sayı girmeden önce buraya eklenir; sayı denetimi (`python sayi_denetimi.py`)
yazılardaki her sayının `cikti/rapor.txt`'te geçtiğini denetler. Sayılar Türkçe basılır (binlik nokta, ondalık
virgül, `%12,34`, `−0,32`). Uydurma sayı yasaktır. Rapor takvim tarihi ve yıl basmaz (karar anı ilk lansmana göre
gün olarak basılır); sezonlar yazının alıntılayacağı adlarla basılır ("kış sezonu", "yaz sezonu"), sezon kodu
yalnız köşeli parantezde, yazıya girmeyecek yerde.

Bölümler (`BOLUMLER`, bu sırayla; plan Görev 8, spec §4, §5, §8):

    KEŞİF        sezon başına aday, plan adedi, karar anı, karar anında görünen geçmiş; MOQ ve kapasite (analiz.json)
    GEÇİŞ        geçiş payı kestirimi ↔ gerçek pay, alt kategori başına (yol 0) ve yol başına özet; zincir payı ↔
                 gerçeğin karşılanmayan talep ağırlıklı ortalaması; plasebo (analiz.json)
    KESME        kol × sezon × yol kesilen option sayısı; kesilenlerin plan adedi ve gerçek talebi
    MANŞET       kol − Lumoda katkı farkı: yol başına (basılan iki katkının farkı), yol medyanı, kaç yolda önde; iki
                 sezon ve toplam. Manşet sayı yol medyanıdır, yol 0 değil (spec §8). Hiç kesmeyen kol için ayrı satır
                 (Ruling R13, R20): kol Lumoda'nın kendisidir, fark 0
    KÂHİNLER     kâhinlerin neden neredeyse hiç kesmediği: D > q option sayısı, ΣD, Σq ve oranları, en düşük net (R14, R20)
    TEŞHİS       kesen koşular: kesilenlerin talebi, ikameyle geçen, kalıcı kayıp, MOQ fazlası, kalan alış, markdown TL,
                 bulunabilirlik, istenen ↔ verilen ek ilk alım (Ruling R3)
    DERİNLİK     `kural` %5 / %10 / %20 (MANŞET biçiminde; ayrıştırma)
    SAHNE        hikâyenin iki option'ı (kural keser, model taşır; biri komşuya geçer, biri kardeşi kesilmeden
                 kaybolur; Ruling R24), sezon başına Collection talep ÷ plan tabanı (KÂHİNLER'in ΣD, Σq'su ve option
                 medyanı) ve aday listesi; havuz kural koşusunun teşhisiyle denetlenir (`cikti/hikaye.json`). Yol 0
                 kural koşusunun ölçülen farkı yalnız option hesabını sınar; manşet MANŞET'teki yol medyanıdır
    DEMO         demo alt kategorisinin kol × sezon kartları (`demo_kartlari`; `senaryolar.py` site dosyasına taşır;
                 Ruling R25)
    SINIRLAR     ölçümün varsayımları (R16, R17, modelin bilinen eğilimleri, spec §8 hedef dışı); "geçiş kestirimi düşük"
                 iddiası yalnız GEÇİŞ ölçümü tutarsa, dayanağıyla basılır (`gecis_dayanagi`; tutmazsa `Eksik`)
    KORUNUM      koşuların sözleşmeleri, toplamlar, tazelik

Rapor önce tampona yazılır; korunum tutmazsa ya da bir girdi eksik ya da eskiyse stdout'a tek satır gitmez, mesaj
stderr'e, çıkış kodu 1 (`Eksik`). Eski sayılır: ızgaranın (`oyun.BLOKLAR`) bir koşusu oyun.json'da yok ya da
oyun.json'da ızgarada olmayan bir koşu var; bir kayıt bugünkü ölçüm koduyla ölçülmemiş, kolun kaydı bugünkü karar
koduyla ya da yolunun bugünkü Lumoda koşusuyla değil, karar kaydı (`cikti/kararlar/<ad>.json`) oyun.json'dakiyle
aynı değil; kaydın anahtarı bugünkü kodun, verinin ve sürümlerin anahtarı değil (`simulasyon.hazirla`, koşmadan);
koşu önbellekte yok; `gecerli` ya da bir korunum False; `durdur` boş değil; bir yolun kaydı ya da geçiş hatası
yok; `analiz.json` bugünkü kodla ya da bu oyun.json'un koşularından değil; `hikaye.json` yok (Ruling R-PF3) ya da
`lumoda_anahtar`'ı yok ya da yol 0 Lumoda koşusununki değil (Ruling R21), bugünkü `hikaye` koduyla yazılmamış ya da
okuduğu bir koşunun anahtarı oyun.json'dakinden farklı. Kesin kipte de `Eksik`: TAM ölçekte aday
sayısı 210 değil; kesen bir koşunun `artis`'i yok; basılan "önde" sayısı ham farklardan sayılandan ayrı (bir fark
0,00'a yuvarlanıyor); bir bölümde alan eksik (KeyError/TypeError).
`--taslak` eski kayıtları kullanır, eksik girdiye dayanan bölümleri "[eksik: …]" diye geçer ve sonda listeler
(çıkış kodu 2; bu çıktı yazılara kaynak olamaz: `TASLAK` imi, sayı denetimi reddeder); `--kucuk` KÜÇÜK ölçeğin
çıktılarını okur (her zaman taslak).

Basılan her fark ve oran basılan işlenenlerden hesaplanır (`yuv`, `fark`, `bolum`); tek ondalıklı her fark iki
ondalıklı farkın bir kez yuvarlanmışıdır (`fark1`). Toplamın yol farkı basılan iki sezon farkının toplamıdır.
Para milyon TL'dir (iki ondalık; farkın yanında parantezde bir ondalık), değerleme netleri TL, paylar üç
ondalık, yüzdeler iki ondalık, adetler tam sayı. Bu dosya veriyi okumaz, simülasyon koşmaz; tanımlar
`rasyonalizasyon/olcutler.py`'nin ve `analiz.py`'nin notlarındadır.
"""

import argparse
import contextlib
import functools
import io
import json
import math
import re
import statistics
import sys
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import analiz
from rasyonalizasyon import hikaye as hikaye_modulu
from rasyonalizasyon import kaynak, oyun, sabitler, simulasyon

KOK = Path(__file__).resolve().parent
SEZONLAR = sabitler.OYUN_SEZONLARI
TOPLAM = "toplam"
SEZON_ADLARI = {"AW24": "kış sezonu", "SS25": "yaz sezonu", TOPLAM: "iki sezon"}
LUMODA = oyun.LUMODA
YOLLAR = sabitler.YOLLAR
KOLLAR = ("model", "kural", "kahin_talep", "kahin_pay")          # MANŞET sırası: spec §5'in manşeti önce
DERINLIK_ETIKETLERI = {f"kural_d{round(100 * d):02d}": d for d in oyun.EK_DERINLIKLER}
DERINLIKLER = tuple(sorted({**DERINLIK_ETIKETLERI, "kural": sabitler.KURAL_DERINLIK}.items(), key=lambda x: x[1]))
KOL_ADLARI = {LUMODA: "Lumoda", "kural": "kural", "model": "model", "kahin_talep": "kahin_talep",
              "kahin_pay": "kahin_pay", **{e: f"kural %{round(100 * d)}" for e, d in DERINLIK_ETIKETLERI.items()}}
KORUNUM_ALANLARI = ("kesilen_bos", "kesilen_indirimsiz", "katki_parcalari_toplami", "talep_dengesi",
                    "oteki_sezon_alimi_ayni", "kalan_alimi_azalmaz", "kalan_dengesi")
TASLAK_IMI = "TASLAK"
# Kapsam (spec §2): sezon başına 210 Collection option aday (tests/test_kaynak.py::test_adaylar_210); TAM ölçekte
# KEŞİF'in ve her değerlemenin aday sayısı bununla denetlenir.
ADAY_SAYISI = 210
_TOL = 1e-6


class Eksik(Exception):
    """Raporun dayandığı bir girdi yok ya da eski (stderr, çıkış 1; taslakta bölüm atlanır)."""

    def __init__(self, *neler: str):
        super().__init__("; ".join(neler))
        self.neler = list(neler)


# ---------------------------------------------------------------------------
# Biçim (İndirim Takvimi raporunun kuralları; ortak pakette biçim yardımcısı yok)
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
    """Yüzde, x zaten yüzde: 65,102 → %65,10; negatif → −%3,20."""
    if _yok(x):
        return "—"
    govde = s(abs(float(x)), ondalik)
    return ("−%" if x < 0 and not _sifir_mi(govde) else "%") + govde


def isaretli(x, ondalik: int = 0) -> str:
    metin = s(x, ondalik)
    return metin if metin.startswith("−") or metin == "—" or _sifir_mi(metin) else "+" + metin


def fark(a, b, ondalik: int = 0) -> float:
    """b − a, ikisi de `ondalik` hanede basıldığı gibi."""
    return yuv(yuv(b, ondalik) - yuv(a, ondalik), ondalik)


def tek_ondalik(x2) -> float:
    """İki ondalıklı değerin bir kez yarım yukarı yuvarlanmışı (ondalık aritmetikle)."""
    return float(Decimal(f"{float(x2):.2f}").quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def fark1(a, b) -> float:
    """b − a, bir ondalık: iki ondalıklı farkın (`fark(a, b, 2)`) bir kez yuvarlanmışı."""
    return tek_ondalik(fark(a, b, 2))


def bolum(a, b, ondalik_a: int = 0, ondalik_b: int = 0) -> float | None:
    payda = yuv(b, ondalik_b)
    return yuv(a, ondalik_a) / payda if payda else None


def mtl(x) -> float:
    return float(x) / 1e6


def mtl_metni(x2: float) -> str:
    """İki ondalıklı M TL farkı ve bir kez yuvarlanmışı: "−7,69 M TL (−7,7)"."""
    return f"{isaretli(x2, 2)} M TL ({isaretli(tek_ondalik(x2), 1)})"


def baslik(metin: str) -> None:
    print(f"\n=== {metin} ===")


def alt(metin: str) -> None:
    print(f"\n--- {metin} ---")


def _tablo(basliklar: list[str], satirlar: list[list[str]]) -> None:
    gen = [max(len(b), *(len(r[i]) for r in satirlar)) if satirlar else len(b) for i, b in enumerate(basliklar)]
    print("  " + "  ".join(b.ljust(g) for b, g in zip(basliklar, gen)))
    for r in satirlar:
        print("  " + "  ".join(c.ljust(g) for c, g in zip(r, gen)))


def tamponla(govde) -> tuple[int, str]:
    """`govde()`yi stdout'u tamponlayarak koşar: (0, metin) ya da korunum bozulursa (1, "") ve mesaj stderr'e."""
    tampon = io.StringIO()
    try:
        with contextlib.redirect_stdout(tampon):
            govde()
    except AssertionError as e:
        print(e, file=sys.stderr)
        return 1, ""
    except Eksik as e:
        print("Eksik: " + "\n  ".join(e.neler), file=sys.stderr)
        return 1, ""
    return 0, tampon.getvalue()


YIL = re.compile(r"(?<![0-9A-Za-z])(?:19|20)\d{2}(?![0-9A-Za-z])")


def yillar(metin: str) -> list[str]:
    """Metinde geçen yıllar (dört haneli 19xx / 20xx, harf ya da rakama bitişik olmayan; sezon kodu yakalanmaz)."""
    return YIL.findall(metin)


def korunum(denetimler: list[tuple[str, bool]]) -> int:
    """Denetimlerin hepsi tutmalı; tutmayanlar adlarıyla AssertionError. Döner: denetim sayısı."""
    if not denetimler:
        raise AssertionError("korunum: hiç denetim yok")
    hatalar = [ad for ad, ok in denetimler if not bool(ok)]
    if hatalar:
        raise AssertionError("korunum bozuldu:\n  " + "\n  ".join(hatalar))
    return len(denetimler)


def _yakin(a, b, tol: float = _TOL) -> bool:
    return a is not None and b is not None and abs(float(a) - float(b)) <= tol * max(1.0, abs(float(a)), abs(float(b)))


# ---------------------------------------------------------------------------
# Izgara ve tazelik
# ---------------------------------------------------------------------------


def izgara() -> list:
    """Raporun beklediği bütün koşular: `oyun.BLOKLAR` (yol 0, yollar, derinlik; 65)."""
    return list(dict.fromkeys(k for b in oyun.BLOKLAR for k in oyun.izgara(b)))


def kosum(yol: int, etiket: str, sezon: str | None = None) -> oyun.Kosum:
    if etiket == LUMODA:
        return oyun.Kosum(int(yol), None, LUMODA)
    if etiket in DERINLIK_ETIKETLERI:
        return oyun.Kosum(int(yol), sezon, "kural", DERINLIK_ETIKETLERI[etiket])
    return oyun.Kosum(int(yol), sezon, etiket)


def lumoda_adi(yol: int) -> str:
    return kosum(yol, LUMODA).ad


@functools.cache
def _lumoda_anahtari(yol: int, olcek: str) -> str:
    return simulasyon.hazirla(lumoda_adi(yol), yol=yol, carpan=None, parametreler={}, olcek=olcek).anahtar


def beklenen_anahtar(ks: oyun.Kosum, carpan: dict | None, olcek: str = "tam") -> str:
    """Bugünkü kodun, verinin ve sürümlerin koşu anahtarı (`simulasyon.hazirla`, koşmadan; `oyun.Yol.hazirlik`):
    hiç kesmeyen kol (boş çarpan) yolun Lumoda koşusudur."""
    if ks.kol == LUMODA or not carpan:
        return _lumoda_anahtari(ks.yol, olcek)
    return simulasyon.hazirla(ks.ad, yol=ks.yol, carpan=carpan, parametreler={"sezon": ks.sezon}, olcek=olcek).anahtar


def _json(yol: Path) -> dict | None:
    yol = Path(yol)
    return json.loads(yol.read_text(encoding="utf-8")) if yol.is_file() else None


def _korunum_metni(kor: dict) -> list[str]:
    return sorted(a for a in KORUNUM_ALANLARI if kor.get(a) is not True)


def gecerli_kosular(o: dict, *, olcum_kodu: str, karar_kodu: str, onbellek: Path, kararlar: Path,
                    anahtar) -> tuple[set, set, list]:
    """(geçerli adlar, oyun.json'da ölçülmüş adlar, sorunlar). Geçerli: modül notunun tazelik koşullarının hepsi.
    `anahtar(ks, carpan)`: beklenen koşu anahtarı (`beklenen_anahtar`; testler verir)."""
    kosular = o.get("kosular", {})
    beklenen = {k.ad for k in izgara()}
    sorun = [f"oyun.json: {ad} bugünkü ızgarada yok (eski koşu kaydı)" for ad in sorted(set(kosular) - beklenen)]
    gec, mevcut = set(), set()
    for k in izgara():
        e = kosular.get(k.ad)
        if e is None:
            sorun.append(f"oyun.json: {k.ad} yok (python -m rasyonalizasyon.oyun izgara … --olc)")
            continue
        mevcut.add(k.ad)
        lum = kosular.get(lumoda_adi(k.yol)) or {}
        ss = []
        if e.get("olcum_kodu") != olcum_kodu:
            ss.append("bugünkü ölçüm koduyla ölçülmemiş")
        if k.kol == LUMODA:
            if e.get("anahtar") != anahtar(k, None):
                ss.append("anahtarı bugünkü kodun, verinin ve sürümlerin anahtarı değil")
            sz = e.get("sezonlar") or {}
            korunumlar = {z: (sz.get(z) or {}).get("korunum") or {} for z in SEZONLAR}
        else:
            if e.get("karar_kodu") != karar_kodu:
                ss.append("bugünkü karar koduyla kurulmamış")
            if not lum.get("anahtar") or e.get("lumoda_anahtar") != lum.get("anahtar"):
                ss.append(f"yolunun bugünkü Lumoda koşusuyla ölçülmemiş (lumoda_anahtar ≠ {lumoda_adi(k.yol)})")
            karar = _json(Path(kararlar) / f"{k.ad}.json")
            if karar is None:
                ss.append("karar kaydı yok")
            elif karar.get("anahtar") != e.get("anahtar") or karar.get("karar_kodu") != e.get("karar_kodu"):
                ss.append("karar kaydı oyun.json'dakiyle aynı değil")
            elif e.get("anahtar") != anahtar(k, karar.get("carpan") or {}):
                ss.append("anahtarı bugünkü kodun, verinin ve sürümlerin anahtarı değil")
            if e.get("gecerli") is not True:
                ss.append("geçerli değil (gecerli False)")
            korunumlar = {e.get("sezon"): e.get("korunum") or {}}
        for z, kor in korunumlar.items():
            if _korunum_metni(kor):
                ss.append(f"korunum düştü ({z}): {', '.join(_korunum_metni(kor))}")
        a = e.get("anahtar") or ""
        dizin_adi = lumoda_adi(k.yol) if (k.kol != LUMODA and a == lum.get("anahtar")) else k.ad
        meta = _json(Path(onbellek) / f"{dizin_adi}_{a[:20]}" / "meta.json") or {}
        if not a or meta.get("anahtar") != a:
            ss.append(f"koşusu önbellekte yok ({dizin_adi}_{a[:20]})")
        if ss:
            sorun.append(f"oyun.json: {k.ad}: " + "; ".join(ss))
        else:
            gec.add(k.ad)
    return gec, mevcut, sorun


# ---------------------------------------------------------------------------
# Girdiler
# ---------------------------------------------------------------------------


@dataclass
class Veri:
    oyun: dict
    analiz: dict | None
    hikaye: dict | None
    olcek: str = "tam"
    taslak: bool = False
    gecerli: set = field(default_factory=set)
    mevcut: set = field(default_factory=set)
    eksik: list = field(default_factory=list)
    olcum_kodu: str = ""
    karar_kodu: str = ""


def hazirla(*, kucuk: bool = False, taslak: bool = False, cikti: Path | None = None, onbellek: Path | None = None,
            olcum_kodu: str | None = None, karar_kodu: str | None = None, analiz_kodu: str | None = None,
            hikaye_kodu: str | None = None, anahtar=None) -> Veri:
    """Girdileri okur ve tazeliklerini denetler (modül notu). Kesin kipte eksik ya da eski girdi `Eksik`; taslakta
    `Veri.eksik`'e yazılır. `oyun.json` her iki kipte de gerekir. Testler kodları ve `anahtar`'ı verir."""
    olcek = "kucuk" if kucuk else "tam"
    cikti = analiz.cikti_dizini(olcek) if cikti is None else Path(cikti)
    onbellek = simulasyon.KOSU_DIZINI if onbellek is None else Path(onbellek)
    okod = oyun.olcum_kodu() if olcum_kodu is None else olcum_kodu
    kkod = oyun.karar_kodu() if karar_kodu is None else karar_kodu
    anahtar = (lambda ks, c: beklenen_anahtar(ks, c, olcek)) if anahtar is None else anahtar
    o = _json(cikti / "oyun.json")
    if o is None:
        raise Eksik(f"{cikti / 'oyun.json'} yok: önce python -m rasyonalizasyon.oyun izgara … --olc")
    sorun = []
    if o.get("olcek") != olcek:
        sorun.append(f"oyun.json {o.get('olcek')} ölçeğinde (beklenen {olcek})")
    gec, mevcut, ek = gecerli_kosular(o, olcum_kodu=okod, karar_kodu=kkod, onbellek=onbellek,
                                      kararlar=cikti / "kararlar", anahtar=anahtar)
    sorun += ek
    if o.get("durdur"):
        sorun.append("oyun.json durdur (Ruling R19/R20): " + "; ".join(o["durdur"]))
    kosular = o.get("kosular", {})
    for p in YOLLAR:
        y = (o.get("yollar") or {}).get(str(p))
        lum = (kosular.get(lumoda_adi(p)) or {}).get("anahtar")
        if y is None:
            sorun.append(f"oyun.json yollar[{p}] yok")
            continue
        if y.get("lumoda_anahtar") != lum:
            sorun.append(f"oyun.json yollar[{p}] yolun bugünkü Lumoda koşusundan değil")
        eksik_s = [z for z in SEZONLAR if not (y.get("gecis_hatasi") or {}).get(z)]
        if eksik_s:
            sorun.append(f"oyun.json yollar[{p}] geçiş hatası yok: {', '.join(eksik_s)}")
    a = _json(cikti / "analiz.json")
    if a is None:
        sorun.append("analiz.json yok (python analiz.py)")
    else:
        if a.get("kod") != (analiz.kod_ozeti() if analiz_kodu is None else analiz_kodu):
            sorun.append("analiz.json bugünkü kodla yazılmamış (python analiz.py)")
        if a.get("olcek") != olcek:
            sorun.append(f"analiz.json {a.get('olcek')} ölçeğinde")
        for p in YOLLAR:
            lum = (kosular.get(lumoda_adi(p)) or {}).get("anahtar")
            if lum is None or (a.get("lumoda_anahtar") or {}).get(str(p)) != lum:
                sorun.append(f"analiz.json yol {p} bu oyun.json'un Lumoda koşusundan değil (python analiz.py)")
        for ad, an in (a.get("karar_anahtar") or {}).items():
            if (kosular.get(ad) or {}).get("anahtar") != an:
                sorun.append(f"analiz.json {ad} bu oyun.json'un koşusundan değil (python analiz.py)")
    h = _json(cikti / "hikaye.json")
    if h is None:
        sorun.append("hikaye.json yok (Ruling R-PF3: SAHNE ve DEMO Görev 9'da)")
    elif not h.get("lumoda_anahtar"):
        sorun.append("hikaye.json lumoda_anahtar yok (Ruling R21)")
    elif h["lumoda_anahtar"] != (kosular.get(lumoda_adi(0)) or {}).get("anahtar"):
        sorun.append("hikaye.json bu oyun.json'un yol 0 Lumoda koşusundan değil (Ruling R21)")
    else:
        if h.get("kod") != (hikaye_modulu.kod_ozeti() if hikaye_kodu is None else hikaye_kodu):
            sorun.append("hikaye.json bugünkü kodla yazılmamış (python -m rasyonalizasyon.hikaye)")
        if not h.get("kosu_anahtarlari"):
            sorun.append("hikaye.json kosu_anahtarlari yok")
        for ad, an in (h.get("kosu_anahtarlari") or {}).items():
            if (kosular.get(ad) or {}).get("anahtar") != an:
                sorun.append(f"hikaye.json {ad} bu oyun.json'un koşusundan değil (python -m rasyonalizasyon.hikaye)")
    if kucuk:
        sorun.append("KÜÇÜK ölçek: geliştirme çıktısı")
    if sorun and not (taslak or kucuk):
        raise Eksik(*sorun)
    return Veri(oyun=o, analiz=a, hikaye=h, olcek=olcek, taslak=taslak or kucuk, gecerli=gec, mevcut=mevcut,
                eksik=sorun, olcum_kodu=okod, karar_kodu=kkod)


# ---------------------------------------------------------------------------
# Kısayollar
# ---------------------------------------------------------------------------


def K(v: Veri, ad: str) -> dict:
    """Geçerli koşunun kaydı (taslakta ölçülmüş ama eski kayıt da); değilse `Eksik`."""
    if ad in v.gecerli or (v.taslak and ad in v.mevcut):
        return v.oyun["kosular"][ad]
    raise Eksik(f"koşu {ad}")


def R(v: Veri, yol: int, etiket: str, sezon: str) -> dict:
    return K(v, kosum(yol, etiket, sezon).ad)


def katki(v: Veri, yol: int, etiket: str, sezon: str) -> float:
    """Koşunun sezon katkısı (TL)."""
    if etiket == LUMODA:
        return K(v, lumoda_adi(yol))["sezonlar"][sezon]["katki"]["katki"]
    return R(v, yol, etiket, sezon)["katki"]["katki"]


def A(v: Veri) -> dict:
    if v.analiz is None:
        raise Eksik("analiz.json")
    return v.analiz


def AK(v: Veri, *yol: str) -> dict | None:
    """analiz.json'un bir parçası. Yoksa kesin kipte `Eksik`; taslakta None (bölüm o satırı "[eksik: …]" diye
    geçer, analizden bağımsız satırlar basılır)."""
    x = v.analiz
    for a in yol:
        x = (x or {}).get(a)
    if x is None and not v.taslak:
        raise Eksik("analiz.json " + " ".join(yol))
    return x


def H(v: Veri) -> dict:
    if v.hikaye is None:
        raise Eksik("hikaye.json (Ruling R-PF3; Görev 9)")
    return v.hikaye


def kol_adi(etiket: str) -> str:
    return KOL_ADLARI.get(etiket, etiket)


def mevcut_yollar(v: Veri, etiketler) -> list[int]:
    """Bu etiketlerin iki sezonu ve Lumoda'sı okunabilen yollar."""
    out = []
    for p in YOLLAR:
        adlar = [lumoda_adi(p)] + [kosum(p, e, z).ad for e in etiketler for z in SEZONLAR]
        if all(a in v.gecerli or (v.taslak and a in v.mevcut) for a in adlar):
            out.append(p)
    return out


def _yollar_metni(ps: list[int]) -> str:
    eksik = [p for p in YOLLAR if p not in ps]
    return " · ".join(map(str, ps)) + (f"; eksik yollar: {', '.join(map(str, eksik))}" if eksik else "")


def _aday(v: Veri, yol: int, sezon: str) -> int:
    return int(R(v, yol, "model", sezon)["degerle_ozeti"]["n"])


# ---------------------------------------------------------------------------
# KEŞİF
# ---------------------------------------------------------------------------


def kesif_bolumu(v: Veri, ek: list) -> None:
    a = A(v)
    kz = a.get("kesif")
    if not kz:
        raise Eksik("analiz.json kesif")  # KEŞİF bütünüyle analizden
    print(f"  kaynak: {'yayımlanan v4 DuckDB (analistin gördüğü veri)' if a.get('kaynak') == 'yayimlanan' else a.get('kaynak')}"
          "; kapsam: oyun sezonunun Collection option'ları (Outlet line, Basic ve NOS kesilmez, ikameyle satış alabilir).")
    print("  plan adedi = Lumoda'nın ilk sipariş adedi (spec §4); karar anı = sezonun ilk ilk-siparişinin verildiği gün; "
          "kollar o günden önceki her satırı görür.")
    for z in SEZONLAR:
        k = kz.get(z)
        if k is None:
            raise Eksik(f"analiz.json kesif {z}")
        alt(f"{SEZON_ADLARI[z]} [{z}]")
        print(f"  aday: {s(k['aday'])} Collection option; plan adedi toplam {s(k['plan_toplam'])}, en küçük "
              f"{s(k['plan_min'])}, en büyük {s(k['plan_max'])}; option başına ortalama "
              f"{s(bolum(k['plan_toplam'], k['aday']), 0)}")
        print(f"  karar anı: ilk lansmandan {s(k['karar_lansman_gun'])} gün önce")
        sz = " · ".join(f"{q} {s(d['option'])} (kapanmış {s(d['kapanmis'])})" for q, d in k["gecmis_sezonlar"].items())
        print(f"  karar anında görünen geçmiş: {s(k['gecmis_option'])} Collection option, kapanmış {s(k['gecmis_kapanmis'])}, "
              f"açık {s(k['gecmis_acik'])} [{sz}]")
        print(f"  modelin talep belirsizliği (gerçekleşen ÷ plan, R = satış ÷ plan): planı bilinen kapanmış "
              f"{s(k['gecmis_planli_kapanmis'])} option; zincirde ort. min(R, 1) {s(k['oran_satis'], 3)}, ort. R "
              f"{s(k['oran_talep'], 3)}")
        print(f"  MOQ'nun bağladığı option {s(k['moq_option'])}; kapasitenin kırptığı option {s(k['kapasite_kirpilan'])}; "
              f"kullanımı ≥ %{s(100 * analiz.DOLU_ESIGI)} olan tedarikçi {s(k['dolu_tedarikci'])}/"
              f"{s(k['tedarikci'])}, onlardaki option {s(k['dolu_option'])}/{s(k['aday'])}; en dolu tedarikçinin kullanımı {yd(100 * k['en_dolu'], 2)}")
        ek.append((f"KEŞİF {z}: Lumoda dünyasının ilk alımı analizdekiyle aynı", k.get("ilk_alim_ayni") is True))
        ek.append((f"KEŞİF {z}: geçmiş option sayıları toplamı", k["gecmis_option"] == k["gecmis_kapanmis"] + k["gecmis_acik"]
                   and sum(d["option"] for d in k["gecmis_sezonlar"].values()) == k["gecmis_option"]))
        with contextlib.suppress(Eksik):
            ek.append((f"KEŞİF {z}: aday sayısı modelin değerlemesindekiyle aynı", _aday(v, 0, z) == k["aday"]))
        if v.olcek == "tam":
            ek.append((f"KEŞİF {z}: aday sayısı kapsamdaki {ADAY_SAYISI}", k["aday"] == ADAY_SAYISI))


# ---------------------------------------------------------------------------
# GEÇİŞ
# ---------------------------------------------------------------------------


def _hata(v: Veri, yol: int, z: str) -> list[dict]:
    h = (((v.oyun.get("yollar") or {}).get(str(yol)) or {}).get("gecis_hatasi") or {}).get(z)
    if not h:
        raise Eksik(f"oyun.json yollar[{yol}] gecis_hatasi {z}")
    return h


def _hata_ozeti(h: list[dict]) -> tuple[int, int, float]:
    """(kestirimi gerçeğin altında olan, alt kategori, basılan farkların ortalama mutlak değeri)."""
    fk = [fark(r["gercek"], r["kestirim"], 3) for r in h]
    return sum(f < 0 for f in fk), len(fk), yuv(sum(abs(f) for f in fk) / len(fk), 3)


def gecis_bolumu(v: Veri, ek: list) -> None:
    print(f"Geçiş payı kestirimi (gecis.gecis_payi: karar anından önceki {s(kaynak.GECMIS_GUN)} günün stoksuzluk "
          "olayları, fark içinde fark) ↔ motorun gerçek ikame payı (gizli). fark = kestirim − gerçek, basılan üç "
          f"ondalıklı değerlerden; kaynak alt_kategori (≥ {s(sabitler.GECIS_EN_AZ_OLAY)} olay) ya da zincir (bütün "
          "olayların havuzu). Model bu payı kullanır; kahin_pay gerçeğini.")
    for z in SEZONLAR:
        h = _hata(v, 0, z)
        alt(f"{SEZON_ADLARI[z]} [{z}], yol 0 (yayımlanan veri)")
        _tablo(["alt kategori", "kestirim", "gerçek", "fark", "kaynak"],
               [[r["alt_kategori"], s(r["kestirim"], 3), s(r["gercek"], 3), isaretli(fark(r["gercek"], r["kestirim"], 3), 3),
                 r["kaynak"]] for r in h])
        alti, n, mae = _hata_ozeti(h)
        print(f"  kestirim gerçeğin altında: {s(alti)}/{s(n)} alt kategori; ortalama mutlak fark {s(mae, 3)}")
        ek.append((f"GEÇİŞ {z}: fark = kestirim − gerçek", all(_yakin(r["fark"], r["kestirim"] - r["gercek"], 1e-9) for r in h)))
        g = AK(v, "gecis", z)
        if g is None:
            print(f"  [eksik: analiz.json gecis {z}]")
            continue
        print(f"  zincir payı (bütün olayların havuzu, {s(g['olay_sayisi'])} olay) {s(g['zincir'], 3)}; gerçek payın "
              f"karşılanmayan talep ağırlıklı ortalaması {s(g['gercek'], 3)}; kestirimin aynı ağırlıkla ortalaması "
              f"{s(g['kestirim'], 3)} (fark {isaretli(fark(g['gercek'], g['kestirim'], 3), 3)})")
        print(f"  zincir payı ÷ gerçeğin ağırlıklı ortalaması {s(bolum(g['zincir'], g['gercek'], 3, 3), 2)}")
        print(f"  plasebo (A'nın stoklu kaldığı {s(g['plasebo_pencere'])} pencere; gerçek değeri 0): {isaretli(g['plasebo'], 3)}")
        zr = [r["kestirim"] for r in h if r["kaynak"] == "zincir"]
        ek.append((f"GEÇİŞ {z}: zincir kaynaklı alt kategorilerin payı analizdeki zincir payı",
                   all(_yakin(x, g["zincir"], 1e-9) for x in zr)))
    alt("yol başına (her yol kendi Lumoda dünyasının yayımlanan biçiminden öğrenir)")
    satir = []
    for p in YOLLAR:
        hucre = [str(p)]
        for z in SEZONLAR:
            try:
                alti, n, mae = _hata_ozeti(_hata(v, p, z))
                hucre += [f"{s(alti)}/{s(n)}", s(mae, 3)]
            except Eksik:
                hucre += ["—", "—"]
        satir.append(hucre)
    _tablo(["yol"] + [f"{SEZON_ADLARI[z]}: {b}" for z in SEZONLAR for b in ("altında", "ort. mutlak fark")], satir)
    tutar, dayanak = gecis_dayanagi(v)
    print(f"  kestirim düşük mü (SINIRLAR'ın dayanağı): {'evet' if tutar else 'HAYIR'}; {dayanak}")
    ek.append(("GEÇİŞ: kestirim her yolda ve sezonda gerçeğin altında (SINIRLAR iddiası)", tutar or v.taslak))
    if not (tutar or v.taslak):
        raise Eksik(f"GEÇİŞ: SINIRLAR'ın 'kestirim düşük' iddiası ölçümle tutmuyor ({dayanak})")


def gecis_dayanagi(v: Veri) -> tuple[bool, str]:
    """SINIRLAR'ın "geçiş kestirimi düşük" iddiasının ölçümü: (tutuyor mu, basılan dayanak). Tutar: her yolda ve
    sezonda alt kategorilerin yarısından çoğunda kestirim gerçeğin altında (basılan farklardan) ve analiz varsa
    kestirimin de zincir payının da karşılanmayan talep ağırlıklı ortalaması gerçeğinkinin altında (yol 0). Sayılar
    GEÇİŞ'te basılanlarla aynı yuvarlamada."""
    tutar, parca = True, []
    for z in SEZONLAR:
        oz = {}
        for p in YOLLAR:
            with contextlib.suppress(Eksik):
                oz[p] = _hata_ozeti(_hata(v, p, z))
        if not oz:
            raise Eksik(f"oyun.json gecis_hatasi {z}")
        tutar = tutar and all(alti > n / 2 for alti, n, _ in oz.values())
        p_az = min(oz, key=lambda p: (oz[p][0] / oz[p][1], p))
        alti, n, _ = oz[p_az]
        metin = (f"{SEZON_ADLARI[z]}: ölçülen {s(len(oz))} yolun en düşüğü yol {p_az}, {s(n)} alt kategoriden "
                 f"{s(alti)} tanesinde kestirim gerçeğin altında")
        g = AK(v, "gecis", z)
        if g is not None:
            kg, zg, gg = yuv(g["kestirim"], 3), yuv(g["zincir"], 3), yuv(g["gercek"], 3)
            tutar = tutar and kg < gg and zg < gg
            metin += (f"; yol 0'da ağırlıklı ortalama kestirim {s(kg, 3)} ve zincir payı {s(zg, 3)}, gerçeğin "
                      f"ağırlıklı ortalaması {s(gg, 3)}")
        parca.append(metin)
    return tutar, "; ".join(parca)


# ---------------------------------------------------------------------------
# KESME
# ---------------------------------------------------------------------------


def kesme_bolumu(v: Veri, ek: list) -> None:
    print("Kesilen option sayısı (kol × sezon × yol). Kesilen option çeşitte kalır, hiç mal almaz (spec §2). Plan adedi = "
          "Lumoda'nın ilk sipariş adedi; gerçek talep = Lumoda dünyasında pencere talebi (karşılanan + karşılanmayan).")
    ps = mevcut_yollar(v, KOLLAR)
    if not ps:
        raise Eksik("kol koşuları")
    print(f"  yollar: {_yollar_metni(ps)}")
    satir = []
    for e in KOLLAR:
        for z in SEZONLAR:
            satir.append([kol_adi(e), SEZON_ADLARI[z]] + [s(R(v, p, e, z)["kesilen_sayi"]) for p in ps])
    _tablo(["kol", "sezon"] + [f"yol {p}" for p in ps], satir)
    alt("kesilenlerin plan adedi ve gerçek talebi (yol başına; talep ÷ plan basılan değerlerden)")
    for e in KOLLAR:
        for z in SEZONLAR:
            rs = [(p, R(v, p, e, z)) for p in ps]
            if not any(r["kesilen_sayi"] for _, r in rs):
                continue
            parca = []
            for p, r in rs:
                t = r["teshis"]
                if not r["kesilen_sayi"]:
                    parca.append(f"yol {p}: kesim yok")
                    continue
                parca.append(f"yol {p}: {s(r['kesilen_sayi'])} option, plan {s(t['kesilen_plan_adet'])}, gerçek talep "
                             f"{s(t['kesilen_gercek_talep_lumoda'])} (÷ plan "
                             f"{s(bolum(t['kesilen_gercek_talep_lumoda'], t['kesilen_plan_adet']), 2)})")
                ek.append((f"KESME {r['ad']}: kesilen sayısı = liste = teşhis",
                           r["kesilen_sayi"] == len(r["kesilen"]) == t["kesilen_sayi"]))
            print(f"  {kol_adi(e)} · {SEZON_ADLARI[z]}: " + " · ".join(parca))


# ---------------------------------------------------------------------------
# MANŞET (ve DERİNLİK)
# ---------------------------------------------------------------------------


def fark_serisi(v: Veri, etiket: str, sezon: str, ps: list[int]) -> list[tuple[int, float, float, float]]:
    """Yol başına (yol, Lumoda katkısı, kol katkısı, fark): M TL, iki ondalık, basılan düzeylerden."""
    out = []
    for p in ps:
        lu, ko = yuv(mtl(katki(v, p, LUMODA, sezon)), 2), yuv(mtl(katki(v, p, etiket, sezon)), 2)
        out.append((p, lu, ko, fark(lu, ko, 2)))
    return out


def _bedel_denetimi(v: Veri, etiket: str, z: str, ps: list[int], med: float, ek: list, tol: float,
                    on: str = "MANŞET") -> None:
    b = ((v.oyun.get("bedel") or {}).get(etiket) or {}).get(z)
    if b is None:
        ek.append((f"{on} {etiket} {z}: oyun.json bedel kaydı var", v.taslak))
        return
    fk = {int(p): x for p, x in b["farklar"].items()}
    if z != TOPLAM:
        ek.append((f"{on} {etiket} {z}: bedel farkları = koşuların katki_fark'ı",
                   all(_yakin(fk.get(p), R(v, p, etiket, z)["katki_fark"]) for p in ps)))
    else:
        ek.append((f"{on} {etiket} {z}: bedel toplamının farkları = iki sezonun farkları toplamı",
                   all(_yakin(fk.get(p), sum(R(v, p, etiket, x)["katki_fark"] for x in SEZONLAR)) for p in ps)))
    if sorted(fk) == sorted(ps):
        raw = list(fk.values())
        ek.append((f"{on} {etiket} {z}: bedel medyanı ve önde yol farklardan",
                   _yakin(b["medyan"], statistics.median(raw)) and b["onde_yol"] == sum(x > 0 for x in raw)
                   and b["yollar"] == len(raw)))
        ek.append((f"{on} {etiket} {z}: basılan medyan bedel medyanıyla (yuvarlama payı içinde)",
                   abs(med - mtl(b["medyan"])) <= tol))


def manset_blogu(v: Veri, etiket: str, ps: list[int], ek: list, on: str = "MANŞET") -> None:
    """`etiket` − Lumoda: yol başına satırlar, sezon ve toplam için yol medyanı ve önde yol satırı."""
    seri = {}
    for z in SEZONLAR:
        seri[z] = fark_serisi(v, etiket, z, ps)
        for p, lu, ko, f in seri[z]:
            r = R(v, p, etiket, z)
            ek.append((f"{on} {r['ad']}: katki_fark = kol − Lumoda katkısı",
                       _yakin(r["katki_fark"], katki(v, p, etiket, z) - katki(v, p, LUMODA, z))))
    for z in (*SEZONLAR, TOPLAM):
        if z == TOPLAM:
            fs = [(p, yuv(seri[SEZONLAR[0]][i][3] + seri[SEZONLAR[1]][i][3], 2)) for i, p in enumerate(ps)]
            for i, (p, f) in enumerate(fs):
                print(f"    yol {p}: {SEZON_ADLARI[SEZONLAR[0]]} {isaretli(seri[SEZONLAR[0]][i][3], 2)} + "
                      f"{SEZON_ADLARI[SEZONLAR[1]]} {isaretli(seri[SEZONLAR[1]][i][3], 2)} = {mtl_metni(f)}")
        else:
            fs = [(p, f) for p, _, _, f in seri[z]]
            for p, lu, ko, f in seri[z]:
                print(f"    yol {p}: Lumoda {s(lu, 2)} · {kol_adi(etiket)} {s(ko, 2)} → {mtl_metni(f)}")
        degerler = [f for _, f in fs]
        med = yuv(statistics.median(degerler), 2)
        onde = sum(f > 0 for f in degerler)
        ham = [sum(R(v, p, etiket, x)["katki_fark"] for x in (SEZONLAR if z == TOPLAM else (z,))) for p in ps]
        if onde != sum(x > 0 for x in ham):
            neden = (f"{on} {kol_adi(etiket)} {z}: basılan önde yol sayısı {onde} ≠ ham farklardan "
                     f"{sum(x > 0 for x in ham)} (bir yolun farkı 0,00 M TL'ye yuvarlanıyor; daha çok ondalık gerekir)")
            if not v.taslak:
                raise Eksik(neden)
            print(f"  [uyarı: {neden}]")
        print(f"  {on} · {kol_adi(etiket)} − Lumoda · {SEZON_ADLARI[z]}: yol medyanı {mtl_metni(med)}; "
              f"{s(onde)}/{s(len(degerler))} yolda önde")
        _bedel_denetimi(v, etiket, z, ps, med, ek, 0.0101 if z != TOPLAM else 0.0201, on)


def kesmeyen_kol(v: Veri, etiket: str, ps: list[int]) -> bool:
    """Kol bütün yollarda ve iki sezonda hiç kesmedi ve koşusu Lumoda'nınki mi (Ruling R13, R20)."""
    return all(R(v, p, etiket, z)["kesilen_sayi"] == 0 and R(v, p, etiket, z)["lumoda_ile_ayni"] is True
               and R(v, p, etiket, z)["anahtar"] == K(v, lumoda_adi(p))["anahtar"] for p in ps for z in SEZONLAR)


def manset_bolumu(v: Veri, ek: list) -> None:
    print("Ölçüt: zincir katkısı, sezon + outlet akışı penceresinde (spec §5): Σ bütün option'lar (satış geliri − satılan "
          "adet × alış) − Σ oyun sezonunun Collection option'ları (pencere sonunda kalan adet × alış). Fark = kol − aynı "
          "yolun Lumoda'sı, M TL, basılan iki ondalıklı katkılardan; manşet sayı yol medyanıdır (yol 0 değil), "
          "önde = fark > 0.")
    ps = mevcut_yollar(v, KOLLAR)
    if not ps:
        raise Eksik("kol koşuları")
    print(f"  yollar: {_yollar_metni(ps)}")
    for e in KOLLAR:
        alt(f"{kol_adi(e)} − Lumoda")
        if kesmeyen_kol(v, e, ps):
            n = sorted({_aday(v, p, z) for p in ps for z in SEZONLAR})
            print(f"  MANŞET · {kol_adi(e)} iki sezonda ve {s(len(ps))} yolun hepsinde {'/'.join(s(x) for x in n)} "
                  f"option'dan 0'ını kesti: kol Lumoda'nın kendisi (koşu anahtarı Lumoda'nınkiyle aynı), "
                  f"{kol_adi(e)} − Lumoda = 0 tanım gereği.")
        else:
            for z in SEZONLAR:
                print(f"  {kol_adi(e)} · {SEZON_ADLARI[z]}: kesilen option (yol {' · '.join(map(str, ps))}) "
                      + " · ".join(s(R(v, p, e, z)["kesilen_sayi"]) for p in ps))
        manset_blogu(v, e, ps, ek)
        for p in ps:
            for z in SEZONLAR:
                r = R(v, p, e, z)
                if r["lumoda_ile_ayni"]:
                    ek.append((f"MANŞET {r['ad']}: Lumoda'yla aynı koşu → kesim 0, fark 0, anahtar Lumoda'nın",
                               r["kesilen_sayi"] == 0 and r["katki_fark"] == 0.0
                               and r["anahtar"] == K(v, lumoda_adi(p))["anahtar"]))


def derinlik_bolumu(v: Veri, ek: list) -> None:
    print("`kural` (plan adedinde en alttaki pay) derinlik taraması: %5, %10 (manşetteki kural), %20; MANŞET biçiminde. "
          "Yalnız kural için (ayrıştırma; spec §4).")
    etiketler = [e for e, _ in DERINLIKLER]
    ps = mevcut_yollar(v, etiketler)
    if not ps:
        raise Eksik("derinlik koşuları")
    print(f"  yollar: {_yollar_metni(ps)}")
    for e, d in DERINLIKLER:
        alt(f"kural %{s(100 * d, 0)}")
        for z in SEZONLAR:
            print(f"  {SEZON_ADLARI[z]}: kesilen option (yol {' · '.join(map(str, ps))}) "
                  + " · ".join(s(R(v, p, e, z)["kesilen_sayi"]) for p in ps))
        manset_blogu(v, e, ps, ek, on="DERİNLİK")


# ---------------------------------------------------------------------------
# KÂHİNLER
# ---------------------------------------------------------------------------


def kahinler_bolumu(v: Veri, ek: list) -> None:
    print("Kâhinler kazancın kaynağını ayırır: kahin_talep option'ın gerçek pencere talebini (D) bilir, kahin_pay gerçek "
          "ikame payını. İki dünyanın farkı (Ruling R14): net = m·S − a·(q − S) − p·m·S, S = beklenen satış. Kâhinde "
          "S = min(D, q). D ≥ q ise S = q ve net = m·q·(1 − p) > 0: yalnız D < q olan option kesilebilir. D = Lumoda "
          "dünyasında pencere talebi (karşılanan + karşılanmayan, outlet kuyruğu dahil); q = plan adedi.")
    ps = mevcut_yollar(v, ("model", "kahin_talep", "kahin_pay"))
    if not ps:
        raise Eksik("model ve kâhin koşuları")
    print(f"  yollar: {_yollar_metni(ps)}")
    for z in SEZONLAR:
        alt(f"{SEZON_ADLARI[z]} [{z}]")
        satir, oranlar, buyuk, ilk = [], [], [], None
        for p in ps:
            k = AK(v, "kahinler", str(p), z)
            kt, kp, md = R(v, p, "kahin_talep", z), R(v, p, "kahin_pay", z), R(v, p, "model", z)
            if k is None:
                d_sut = ["—"] * 5
            else:
                td, tq = yuv(k["toplam_d"]), yuv(k["toplam_q"])          # basılan tamsayılar; oran onlardan
                oran = yuv(bolum(td, tq), 2)
                oranlar.append(oran)
                buyuk.append(k["d_buyuk_q"])
                ilk = (p, k, oran) if ilk is None else ilk
                d_sut = [f"{s(k['d_buyuk_q'])}/{s(k['n'])}", s(k["d_kucuk_q"]), s(td), s(tq), s(oran, 2)]
                kk = k.get("kahin_talep") or {}
                ek.append((f"KÂHİNLER yol {p} {z}: kesilen her option'da D < q", kk.get("kesilen_d_kucuk_q") is True))
                ek.append((f"KÂHİNLER yol {p} {z}: analizin değerlemesi oyun.json'daki kahin_talep kaydıyla aynı",
                           kk.get("kes") == kt["kesilen_sayi"]
                           and _yakin(kk.get("net_min"), kt["degerle_ozeti"]["net_min"])))
                ek.append((f"KÂHİNLER yol {p} {z}: D > q + D < q ≤ n", k["d_buyuk_q"] + k["d_kucuk_q"] <= k["n"]))
                ek.append((f"KÂHİNLER yol {p} {z}: aday sayısı modelin değerlemesindekiyle aynı",
                           k["n"] == md["degerle_ozeti"]["n"]))
            satir.append([str(p)] + d_sut + [
                s(kt["kesilen_sayi"]), s(kt["degerle_ozeti"]["net_min"]), s(kt["degerle_ozeti"]["net_negatif"]),
                s(kp["kesilen_sayi"]), s(kp["degerle_ozeti"]["net_min"]), s(md["kesilen_sayi"]),
                s(md["degerle_ozeti"]["net_min"])])
        _tablo(["yol", "D > q", "D < q", "ΣD", "Σq", "ΣD ÷ Σq", "kahin_talep kesti", "en düşük net (TL)", "net < 0",
                "kahin_pay kesti", "en düşük net (TL)", "model kesti", "en düşük net (TL)"], satir)
        if ilk is None:
            print(f"  [eksik: analiz.json kahinler {z}]")
        else:
            p0, k0, oran0 = ilk
            b_med = statistics.median(buyuk)
            print(f"  KÂHİN · {SEZON_ADLARI[z]}: gerçek talebi planı aşan (D > q) option yol {p0}: {s(k0['d_buyuk_q'])}/"
                  f"{s(k0['n'])}, ΣD {s(yuv(k0['toplam_d']))} ÷ Σq {s(yuv(k0['toplam_q']))} = {s(oran0, 2)}; yol medyanı {s(b_med, 0 if float(b_med).is_integer() else 1)}/"
                  f"{s(k0['n'])}, ΣD ÷ Σq {s(yuv(statistics.median(oranlar), 2), 2)}")
        kt0 = R(v, ps[0], "kahin_talep", z)
        dk = "—" if ilk is None or ilk[0] != ps[0] else s((ilk[1].get("kahin_talep") or {}).get("net_min_d_kucuk_q"))
        print(f"  kahin_talep'in en düşük neti, yol {ps[0]}: {s(kt0['degerle_ozeti']['net_min'])} TL "
              f"({s(kt0['degerle_ozeti']['net_negatif'])} option'da net < 0, {s(kt0['kesilen_sayi'])} option kesti); "
              f"D < q olan option'ların en düşük neti {dk} TL")


# ---------------------------------------------------------------------------
# TEŞHİS
# ---------------------------------------------------------------------------


def _teshis_satirlari(v: Veri, r: dict, yol: int, z: str, ek: list) -> None:
    t = r["teshis"]
    lt = K(v, lumoda_adi(yol))["sezonlar"][z]["teshis"]
    talep = t["kesilen_gercek_talep"]
    print(f"  {kol_adi(r['etiket'])} · {SEZON_ADLARI[z]} · yol {yol}: {s(t['kesilen_sayi'])} option kesildi; plan adedi "
          f"{s(t['kesilen_plan_adet'])}; Lumoda dünyasında talebi {s(t['kesilen_gercek_talep_lumoda'])} adet, kol "
          f"dünyasında {s(talep)} = ikameyle geçen {s(t['ikameyle_gecen'])} + kalıcı kayıp {s(t['kalici_kayip'])} "
          f"(ikame payı {yd(100 * bolum(t['ikameyle_gecen'], talep) if talep else None, 2)}); MOQ fazlası "
          f"{s(t['moq_fazlasi'])}")
    print(f"    sezon sonu kalan alış {s(yuv(mtl(t['kalan_alis']), 2), 2)} M TL (Lumoda {s(yuv(mtl(lt['kalan_alis']), 2), 2)}; "
          f"{mtl_metni(fark(mtl(lt['kalan_alis']), mtl(t['kalan_alis']), 2))}); markdown TL "
          f"{s(yuv(mtl(t['markdown_tl']), 2), 2)} M TL (Lumoda {s(yuv(mtl(lt['markdown_tl']), 2), 2)}; "
          f"{mtl_metni(fark(mtl(lt['markdown_tl']), mtl(t['markdown_tl']), 2))})")
    print(f"    bulunabilirlik {yd(t['bulunabilirlik'])} (Lumoda {yd(lt['bulunabilirlik'])}; "
          f"{isaretli(fark(lt['bulunabilirlik'], t['bulunabilirlik'], 2), 2)} puan); kesilmeyen option'larda "
          f"{yd(t['bulunabilirlik_kalan'])}")
    ar = r.get("artis")
    if not ar:
        if not v.taslak:
            raise Eksik(f"oyun.json {r['ad']} artis yok (Ruling R3)")
        ar = {}
    print(f"    ek ilk alım (Ruling R3): {s(ar.get('artan_option'))} option'a istenen {s(ar.get('istenen_ek_adet'))} adet, "
          f"verilen {s(ar.get('verilen_ek_adet'))}; kapasitenin kırptığı {s(ar.get('kirpilan_option'))} option")
    ek.append((f"TEŞHİS {r['ad']}: kesilenlerin talebi = ikameyle geçen + kalıcı kayıp",
               talep == t["ikameyle_gecen"] + t["kalici_kayip"]))
    if ar:
        ek.append((f"TEŞHİS {r['ad']}: verilen ek alım ≤ istenen", ar["verilen_ek_adet"] <= ar["istenen_ek_adet"]))
    ek.append((f"TEŞHİS {r['ad']}: kalan alış = katkının kalan alışı", _yakin(t["kalan_alis"], r["katki"]["kalan_alis"])))


def teshis_bolumu(v: Veri, ek: list) -> None:
    print("Kesen koşuların teşhisi (manşet değil; spec §5). Kesilenlerin talebi kol dünyasında: kesilen option'a markdown "
          "uygulanmaz (Ruling R16), talebi Lumoda dünyasındakinden düşük olabilir. İkame payı = ikameyle geçen ÷ talep. "
          "Bulunabilirlik: fiziksel mağazalarda talebi olan hücre-günlerde kendi satışı olan payı.")
    ps = mevcut_yollar(v, KOLLAR)
    if not ps:
        raise Eksik("kol koşuları")
    for p in ps:
        rs = [(e, z, R(v, p, e, z)) for e in KOLLAR for z in SEZONLAR]
        kesen = [(e, z, r) for e, z, r in rs if r["kesilen_sayi"] > 0]
        alt(f"yol {p}: {s(len(kesen))} kesen koşu")
        for e, z, r in kesen:
            _teshis_satirlari(v, r, p, z, ek)
    alt("kural, yol başına (kesilenlerin kol dünyasındaki talebi)")
    satir = []
    for p in ps:
        for z in SEZONLAR:
            t = R(v, p, "kural", z)["teshis"]
            talep = t["kesilen_gercek_talep"]
            satir.append([str(p), SEZON_ADLARI[z], s(talep), s(t["ikameyle_gecen"]), s(t["kalici_kayip"]),
                          yd(100 * bolum(t["ikameyle_gecen"], talep) if talep else None, 2)])
    _tablo(["yol", "sezon", "talep", "ikameyle geçen", "kalıcı kayıp", "ikame payı"], satir)


# ---------------------------------------------------------------------------
# SAHNE, DEMO (Görev 9 doldurur), SINIRLAR
# ---------------------------------------------------------------------------


ROL_ADLARI = {"gecen": "komşuya geçen", "kaybolan": "kaybolan"}


def _kural_kaydi(v: Veri, z: str) -> tuple[dict, set, set]:
    """(kural kaydı, kural'ın kestikleri, model'in kestikleri), yol 0."""
    r = R(v, 0, "kural", z)
    return r, set(r["kesilen"]), set(R(v, 0, "model", z)["kesilen"])


def _medyan_terimleri(ciftler: list) -> list[tuple[int, int]]:
    """Talep ÷ plan medyanının terimleri: oranlara göre sıralı çiftlerin ortadaki biri (tek) ya da ikisi (çift)."""
    sirali = sorted(((int(d), int(p)) for d, p in ciftler), key=lambda c: (c[0] / c[1], c))
    n = len(sirali)
    return sirali[n // 2: n // 2 + 1] if n % 2 else sirali[n // 2 - 1: n // 2 + 1]


def _collection(v: Veri, z: str) -> dict:
    c = H(v)["adaylar"][z].get("collection")
    if c is None:
        raise Eksik(f"hikaye.json adaylar {z} collection")
    return c


def _taban_medyani(c: dict) -> tuple[list, float]:
    """(medyanın terimleri, medyan iki ondalıklı basıldığı gibi)."""
    terim = _medyan_terimleri(c["ciftler"])
    return terim, yuv(sum(d / p for d, p in terim) / len(terim), 2)


def _taban_bolumu(v: Veri, z: str, ek: list) -> float:
    """Sezonun Collection tabanı (hikaye.collection_tabani): toplamlar, oran ve medyan basılan terimlerden; döner: medyan
    (iki ondalıklı, basıldığı gibi)."""
    c = _collection(v, z)
    ciftler = c["ciftler"]
    terim, med = _taban_medyani(c)
    oran = yuv(bolum(c["toplam_talep"], c["toplam_plan"]), 2)
    terim_metni = " ve ".join(f"{s(d)} ÷ {s(p)}" for d, p in terim)
    print(f"  Collection tabanı (Lumoda dünyası, {s(c['n'])} option): Σ talep {s(c['toplam_talep'])} ÷ Σ plan "
          f"{s(c['toplam_plan'])} = {s(oran, 2)}; option başına talep ÷ plan medyanı {s(med, 2)} (ortadaki "
          f"{'oran' if len(terim) == 1 else 'iki oranın ortalaması'}: {terim_metni})")
    if v.olcek == "tam":
        ek.append((f"SAHNE {z}: Collection tabanı kapsamdaki {ADAY_SAYISI} option", c["n"] == ADAY_SAYISI))
    ek.append((f"SAHNE {z}: Collection tabanının toplamları çiftlerden",
               c["n"] == len(ciftler) and c["toplam_talep"] == sum(d for d, _ in ciftler)
               and c["toplam_plan"] == sum(p for _, p in ciftler) and all(p > 0 for _, p in ciftler)))
    ek.append((f"SAHNE {z}: Collection medyanı çiftlerden yeniden hesaplanan",
               _yakin(statistics.median(d / p for d, p in ciftler), c["medyan_oran"])
               and _yakin(sum(d / p for d, p in terim) / len(terim), c["medyan_oran"])))
    k = AK(v, "kahinler", "0", z)
    if k is None:
        print(f"  [eksik: analiz.json kahinler 0 {z}: Collection tabanı KÂHİNLER'in ΣD ve Σq'suyla karşılaştırılmadı]")
    else:
        ek.append((f"SAHNE {z}: Collection tabanı KÂHİNLER'in yol 0 ΣD ve Σq'su (aynı kaynak)",
                   (c["n"], c["toplam_talep"], c["toplam_plan"]) == (k["n"], k["toplam_d"], k["toplam_q"])))
    return med


def _aday_denetimi(v: Veri, z: str, r: dict, pay_h: float, medyan: float, ek: list) -> None:
    """Bir aday satırının sözleşmesi (hikaye.py modül notu): dengeler, ders süzgeci, yön, kural keser model taşır."""
    _, kural_kes, model_kes = _kural_kaydi(v, z)
    o = r["option_id"]
    pay = bolum(r["ikameyle_gecen"], r["kesilince_talep"])
    ek.append((f"SAHNE {z} {o}: kesilince talep = geçen + kaybolan",
               r["kesilince_talep"] == r["ikameyle_gecen"] + r["kalici_kayip"]))
    ek.append((f"SAHNE {z} {o}: kural kesti, model taşıdı", o in kural_kes and o not in model_kes and r["model_tasir"]))
    ek.append((f"SAHNE {z} {o}: ders (talep ÷ plan > Collection medyanı, katkı farkı < 0)",
               r["plan_adet"] > 0 and bolum(r["gercek_talep"], r["plan_adet"]) > medyan and r["katki_farki"] < 0
               and yuv(bolum(r["gercek_talep"], r["plan_adet"]), 2) > medyan))
    ek.append((f"SAHNE {z} {o}: ikame değeri = geçen × komşu birim brüt kâr; katkı farkı = ikame − Lumoda katkısı",
               _yakin(r["ikame_degeri"], r["ikameyle_gecen"] * r["komsu_marj"])
               and _yakin(r["katki_farki"], r["ikame_degeri"] - r["lumoda_katki"])))
    ek.append((f"SAHNE {z} {o}: yön ({r['yon']}) ikame payının havuza göre yeri",
               pay is not None and (pay > pay_h if r["yon"] == "gecen" else pay < pay_h)))
    ek.append((f"SAHNE {z} {o}: grup (Lumoda) = kural dünyasındaki komşular + kural'ın da kestiği",
               r["grup_option"] == r["komsu_option"] + r["ayni_grupta_kesilen"]
               and r["ayni_grupta_kesilen"] <= len(kural_kes) - 1))
    if r["yon"] == "kaybolan":
        ek.append((f"SAHNE {z} {o}: kaybolan adayın grubundan kural başka option kesmedi",
                   r["ayni_grupta_kesilen"] == 0))


def _aday_tablosu(satirlar: list[dict]) -> None:
    _tablo(["yön", "sıra", "option", "alt kategori", "segment", "plan", "talep", "talep ÷ plan", "kesilince talep",
            "komşuya geçen", "ikame payı", "gruptaki öbür option", "kural'ın da kestiği", "Lumoda katkısı (TL)",
            "komşu birim brüt kâr (TL)", "ikame değeri (TL)", "option hesabı: katkı farkı (TL)"],
           [[ROL_ADLARI[r["yon"]], str(r["sira"]), r["option_id"], r["alt_kategori"], r["fiyat_segmenti"],
             s(r["plan_adet"]), s(r["gercek_talep"]), s(bolum(r["gercek_talep"], r["plan_adet"]), 2),
             s(r["kesilince_talep"]), s(r["ikameyle_gecen"]),
             yd(100 * bolum(r["ikameyle_gecen"], r["kesilince_talep"]), 2), s(r["grup_option"]),
             s(r["ayni_grupta_kesilen"]), s(r["lumoda_katki"]), s(r["komsu_marj"], 2), s(r["ikame_degeri"]),
             isaretli(fark(r["lumoda_katki"], r["ikame_degeri"], 0))] for r in satirlar])


def sahne_bolumu(v: Veri, ek: list) -> None:
    h = H(v)
    sz, ad = h["sahne"], h["adaylar"]
    z = sz["sezon"]
    for zz in SEZONLAR:
        if ad.get(zz) is None:
            raise Eksik(f"hikaye.json adaylar {zz}")
        hv = ad[zz]["havuz"]
        if hv["model_tasidi"] != hv["kesilen"]:
            raise Eksik(f"SAHNE {zz}: 'model kural'ın bütün kesimlerini taşır (R13)' ölçümle tutmuyor: kural "
                        f"{hv['kesilen']} kesti, model {hv['model_tasidi']} taşıdı")
    print("Sahne (Ruling R24; rasyonalizasyon/hikaye.py): yol 0 (yayımlanan veri). Havuz: kural'ın kestiği option'lar "
          "(model hepsini taşır, R13; iki sezonda ölçüldü). Ders süzgeci: talep (Lumoda dünyasında, pencere) ÷ plan "
          "adedi sezonun Collection medyanının üstünde (plana göre kuyrukta, talebi Collection'ın ortasının üstünde) "
          "ve option hesabıyla katkı farkı < 0. Yön: ikame payı (komşuya geçen ÷ kesilince talep) havuzunkinden "
          "büyükse komşuya geçen, küçükse kaybolan; kaybolan aday ayrıca grubunda (aynı alt kategori ve fiyat "
          "segmenti) kural'ın başka option kesmediği option'dır. Sahne, iki yönde de adayı olan ilk sezonun iki "
          "yönünün başıdır.")
    print("Option hesabı (ölçüm değil): katkı farkı = ikame değeri − Lumoda katkısı; Lumoda katkısı = option'ın spec §5 "
          "katkısı Lumoda dünyasında; ikame değeri = komşuya geçen × komşu grubun birim brüt kârı (aynı alt kategori "
          "ve fiyat segmenti, kesilmeyen option'lar, kural dünyası). Toplamının yanında yol 0 kural koşusunun ölçülen "
          "farkı basılır; o fark yalnız option hesabını sınar. Manşet MANŞET'teki yol medyanıdır.")
    havuz_z = ad[z]["havuz"]
    pay_h = bolum(havuz_z["ikameyle_gecen"], havuz_z["kesilince_talep"])
    alt(f"sahne · {SEZON_ADLARI[z]} [{z}]: iki option yan yana (havuzun ikame payı {yd(100 * pay_h, 2)})")
    med_z = _taban_medyani(_collection(v, z))[1]
    ikisi = [("gecen", sz["gecen"]), ("kaybolan", sz["kaybolan"])]
    _tablo(["rol", "option", "ad", "alt kategori", "segment", "plan", "talep", "talep ÷ plan",
            "Collection medyanı", "kesilince talep", "komşuya geçen", "kaybolan", "ikame payı"],
           [[ROL_ADLARI[rol], r["option_id"], r["ad"], r["alt_kategori"], r["fiyat_segmenti"], s(r["plan_adet"]),
             s(r["gercek_talep"]), s(bolum(r["gercek_talep"], r["plan_adet"]), 2), s(med_z, 2),
             s(r["kesilince_talep"]), s(r["ikameyle_gecen"]), s(r["kalici_kayip"]),
             yd(100 * bolum(r["ikameyle_gecen"], r["kesilince_talep"]), 2)]
            for rol, r in ikisi])
    _tablo(["rol", "option", "gruptaki öbür option (Lumoda)", "kural'ın da kestiği", "kural dünyasında komşu",
            "komşu satış (adet)", "komşu birim brüt kâr (TL)", "Lumoda katkısı (TL)", "ikame değeri (TL)",
            "option hesabı: katkı farkı (TL)"],
           [[ROL_ADLARI[rol], r["option_id"], s(r["grup_option"]), s(r["ayni_grupta_kesilen"]), s(r["komsu_option"]),
             s(r["komsu_adet"]), s(r["komsu_marj"], 2), s(r["lumoda_katki"]), s(r["ikame_degeri"]),
             isaretli(fark(r["lumoda_katki"], r["ikame_degeri"], 0))]
            for rol, r in ikisi])
    for rol, r in ikisi:
        kardes = ("kardeşi de kesildi: grubundan kural " + s(r["ayni_grupta_kesilen"]) + " option daha kesti"
                  if r["ayni_grupta_kesilen"] else "grubundan kural başka option kesmedi")
        print(f"  {ROL_ADLARI[rol]} · {r['option_id']}: grubunda (alt kategori, fiyat segmenti) Lumoda dünyasında "
              f"kendisinden başka {s(r['grup_option'])} option vardı; {kardes}, kural dünyasında {s(r['komsu_option'])} komşu kaldı")
    for rol, r in ikisi:
        bas = next((x for x in ad[z]["satirlar"] if x["yon"] == rol and x["sira"] == 1), None)
        ek.append((f"SAHNE: {ROL_ADLARI[rol]} option aday listesinin başı", bas == r and r["yon"] == rol))
    ek.append((f"SAHNE: sahne sezonu iki yönde de adayı olan ilk sezon ({z})",
               z == next(zz for zz in SEZONLAR if all(any(x["yon"] == y for x in ad[zz]["satirlar"])
                                                          for y in hikaye_modulu.YONLER))))
    for zz in SEZONLAR:
        a = ad[zz]
        hv = a["havuz"]
        kr, kural_kes, model_kes = _kural_kaydi(v, zz)
        t = kr["teshis"]
        alt(f"adaylar · {SEZON_ADLARI[zz]} [{zz}], yön başına en çok {s(hikaye_modulu.ADAY_SAYISI)}")
        med = _taban_bolumu(v, zz, ek)
        print(f"  kural {s(hv['kesilen'])} option kesti; model bunlardan {s(hv['model_tasidi'])} option taşıdı; dersi "
              f"taşıyan {s(hv['ders_tasiyan'])}. Kesilenlerin plan adedi {s(hv['plan_adet'])}, Lumoda dünyasında "
              f"talebi {s(hv['gercek_talep'])} (÷ plan {s(bolum(hv['gercek_talep'], hv['plan_adet']), 2)}); kesilince "
              f"talebi {s(hv['kesilince_talep'])} = komşuya geçen {s(hv['ikameyle_gecen'])} + kaybolan "
              f"{s(hv['kalici_kayip'])} (ikame payı {yd(100 * bolum(hv['ikameyle_gecen'], hv['kesilince_talep']), 2)})")
        print(f"  option hesaplarının toplamı {isaretli(hv['katki_farki'])} TL; yol 0 kural koşusunun ölçülen katkı "
              f"farkı {isaretli(a['olculen_katki_farki'])} TL (aradaki "
              f"{isaretli(fark(hv['katki_farki'], a['olculen_katki_farki'], 0))} TL option hesabının görmediği "
              "etkilerdir, option'lara bölünmez). Bu ölçülen fark yalnız option hesabını sınar; manşet MANŞET'teki yol "
              "medyanıdır.")
        _aday_tablosu(a["satirlar"])
        ek.append((f"SAHNE {zz}: havuz = kural koşusunun teşhisi (sayı, plan, talep, geçen, kayıp)",
                   hv["kesilen"] == t["kesilen_sayi"] == len(kural_kes) and hv["plan_adet"] == t["kesilen_plan_adet"]
                   and hv["gercek_talep"] == t["kesilen_gercek_talep_lumoda"]
                   and hv["kesilince_talep"] == t["kesilen_gercek_talep"] and hv["ikameyle_gecen"] == t["ikameyle_gecen"]
                   and hv["kalici_kayip"] == t["kalici_kayip"]))
        ek.append((f"SAHNE {zz}: model'in taşıdığı = kural'ın kestikleri − model'in kestikleri",
                   hv["model_tasidi"] == len(kural_kes - model_kes)))
        ek.append((f"SAHNE {zz}: model kural'ın bütün kesimlerini taşır (R13)",
                   hv["model_tasidi"] == hv["kesilen"] and not (kural_kes & model_kes)))
        ek.append((f"SAHNE {zz}: ölçülen fark = koşunun katki_fark'ı", _yakin(a["olculen_katki_farki"], kr["katki_fark"])))
        pay_zz = bolum(hv["ikameyle_gecen"], hv["kesilince_talep"])
        for r in a["satirlar"]:
            _aday_denetimi(v, zz, r, pay_zz, med, ek)


DEMO_KARTLARI = {"kesilen_option": 0, "tasinan_option": 0, "kesilen_plan_adet": 0, "kesilen_talep_adet": 0,
                 "komsuya_gecen_adet": 0, "kaybolan_talep_adet": 0, "alt_katki_farki_mtl": 2}
DEMO_BASLIKLARI = ["kesilen", "taşınan", "kesilenlerin planı", "kesilenlere gelen talep", "komşuya geçen",
                   "kaybolan", "alt kategori farkı (M TL)"]


def demo_kartlari(h: dict) -> dict:
    """Demo kartları (kol, sezon) başına (`DEMO_KARTLARI`; `senaryolar.py` aynı değerleri site dosyasına taşır): sayılar
    hikaye.json'un ham ölçümünden, fark M TL iki ondalıklı basılan iki katkıdan (`fark`)."""
    d = h["demo"]
    out = {}
    for z in SEZONLAR:
        sz = d["sezonlar"][z]
        for kol in d["kollar"]:
            x = sz["kollar"][kol]
            out[(kol, z)] = {
                "kesilen_option": len(x["kesilen"]), "tasinan_option": len(sz["optionlar"]) - len(x["kesilen"]),
                "kesilen_plan_adet": int(x["kesilen_plan_adet"]), "kesilen_talep_adet": int(x["kesilen_talep"]),
                "komsuya_gecen_adet": int(x["ikameyle_gecen"]), "kaybolan_talep_adet": int(x["kalici_kayip"]),
                "alt_katki_farki_mtl": fark(mtl(sz["alt_katki_lumoda"]), mtl(x["alt_katki"]), 2) + 0.0}
    return out


def demo_bolumu(v: Veri, ek: list) -> None:
    h = H(v)
    d = h["demo"]
    ak = d["alt_kategori"]
    if ak != h["sahne"]["kaybolan"]["alt_kategori"]:
        raise Eksik(f"DEMO: alt kategori ({ak}) sahnenin kaybolan option'ınınki değil "
                    f"({h['sahne']['kaybolan']['alt_kategori']})")
    print(f"Demo (Ruling R25): {ak} option'ları (sahnenin kaybolan option'ının alt kategorisi), yol 0, kol × sezon. "
          "Kartlar site dosyasına (`senaryolar.py`) bu tablodan taşınır (rapor.demo_kartlari). Kesilenlere gelen talep kol "
          "dünyasındadır (= komşuya geçen + kaybolan). Alt kategori katkısı: spec §5 katkısının alt kategoriye düşeni "
          "(bütün line'lar ve sezonlar; ikame alt kategori içinde kalır); fark = kol − Lumoda, basılan iki ondalıklı "
          "katkılardan.")
    kartlar = demo_kartlari(h)
    for z in SEZONLAR:
        sz = d["sezonlar"][z]
        lum = yuv(mtl(sz["alt_katki_lumoda"]), 2)
        alt(f"{SEZON_ADLARI[z]} [{z}]: {ak}, {s(len(sz['optionlar']))} Collection option; Lumoda'da alt kategori "
            f"katkısı {s(lum, 2)} M TL")
        satir = []
        for kol in d["kollar"]:
            x, c = sz["kollar"][kol], kartlar[(kol, z)]
            satir.append([kol_adi(kol)] + [s(c[k], o) for k, o in DEMO_KARTLARI.items()]
                         + [s(yuv(mtl(x["alt_katki"]), 2), 2)])
            oyun_kes = set() if kol == LUMODA else set(R(v, 0, kol, z)["kesilen"])
            ek.append((f"DEMO {z} {kol}: kesilenler = oyun.json'daki kesilenler ∩ {ak}",
                       x["kesilen"] == sorted(oyun_kes & set(sz["optionlar"]))))
            ek.append((f"DEMO {z} {kol}: kesilenlerin talebi = komşuya geçen + kaybolan",
                       x["kesilen_talep"] == x["ikameyle_gecen"] + x["kalici_kayip"]))
            if kol == LUMODA or R(v, 0, kol, z)["lumoda_ile_ayni"]:
                ek.append((f"DEMO {z} {kol}: koşu Lumoda'nınki → kesim yok, fark 0",
                           not x["kesilen"] and x["kesilen_talep"] == 0 and x["alt_katki"] == sz["alt_katki_lumoda"]))
        _tablo(["kol"] + DEMO_BASLIKLARI + ["kol katkısı (M TL)"], satir)
        ek.append((f"DEMO {z}: kollar hikaye.py'nin demo kolları", list(d["kollar"]) == list(hikaye_modulu.DEMO_KOLLARI)))


SINIRLAR = (
    "kalite reddi: QC'de reddedilen hatalı mal tedarikçiye döner, katkıda maliyet sayılmaz (Ruling R17); arz depoya "
    "giren maldır. Hatalı oranı kesme kipinde Lumoda dünyasından türetilir, kollar arasında orantılıdır.",
    "kesilen option'a markdown uygulanmaz: fiyatı listede kalır (Ruling R16; taşımadığın malı indirime sokmazsın).",
    "modelin taşırsam tarafı: planın üstündeki satış (RPT'nin ek alımı) sayılmaz; taşımayı yalnız küçük gösterir.",
    "modelin kesersem tarafı: kalan option'lara verilen ek adetin kalan riski yok sayılır (ek adet hep satılır); "
    "kesmeye doğru eğilir.",
    "karmaşıklık maliyeti (numune, tasarım, katalog, depo yönetimi) Lumoda'da yok (spec §8): kesmenin bu kazancı "
    "ölçülmez.",
    "geçiş payı üretecin varsayımıdır: tek tur, yalnız aynı (mağaza, alt kategori, fiyat segmenti) grubu (spec §2).",
    "kesilen option çeşitte kalır (çeşit genişliği değişmez): kesmeye n^0,6 büyümesinden bedava kazanç yazılmaz "
    "(spec §2).",
    "tedarikçi seçimi ve kapasite sabittir; kalanların ek alımı kapasiteyi aşamaz (Ruling R1).",
)


def sinirlar_bolumu(v: Veri, ek: list) -> None:
    print("Ölçümün varsayımları ve hedef dışı kalanlar (yazı \"Sizin verinizde zor olan\"da söyler):")
    for x in SINIRLAR:
        print(f"  - {x}")
    tutar, dayanak = gecis_dayanagi(v)
    if tutar:
        print("  - geçiş payının kestirimi düşük çıkıyor (GEÇİŞ): stoksuzluklardan okunan pay gerçeğin altında; model "
              f"geçişi az görür, kahin_pay gerçeğini bilir. Ölçüm: {dayanak}.")
    elif v.taslak:
        print(f"  [eksik: 'kestirim düşük' iddiası ölçümle tutmuyor, basılmadı: {dayanak}]")
    else:
        raise Eksik(f"SINIRLAR: 'kestirim düşük' iddiası ölçümle tutmuyor ({dayanak})")


# ---------------------------------------------------------------------------
# KORUNUM
# ---------------------------------------------------------------------------


def korunum_bolumu(v: Veri, ek: list) -> None:
    sayi = 0
    for k in izgara():
        if not (k.ad in v.gecerli or (v.taslak and k.ad in v.mevcut)):
            continue
        e = K(v, k.ad)
        if k.kol == LUMODA:
            for z in SEZONLAR:
                kt = e["sezonlar"][z]["katki"]
                ek.append((f"{k.ad} ({z}): sözleşmeler", not _korunum_metni(e["sezonlar"][z]["korunum"])))
                ek.append((f"{k.ad} ({z}): katkı = oyun sezonu + öteki",
                           _yakin(kt["katki"], kt["oyun_sezonu"]["katki"] + kt["oteki"]["katki"])))
        else:
            kt = e["katki"]
            ek.append((f"{k.ad}: sözleşmeler ({', '.join(KORUNUM_ALANLARI)})",
                       e.get("gecerli") is True and not _korunum_metni(e["korunum"])))
            ek.append((f"{k.ad}: katkı = oyun sezonu + öteki",
                       _yakin(kt["katki"], kt["oyun_sezonu"]["katki"] + kt["oteki"]["katki"])))
            ek.append((f"{k.ad}: kesilen sayısı = liste = teşhis",
                       e["kesilen_sayi"] == len(e["kesilen"]) == e["teshis"]["kesilen_sayi"]))
            if e.get("degerle_ozeti"):
                ek.append((f"{k.ad}: değerlemenin kestikleri = kesilenler", e["degerle_ozeti"]["kes"] == e["kesilen_sayi"]))
                if v.olcek == "tam":
                    ek.append((f"{k.ad}: aday sayısı kapsamdaki {ADAY_SAYISI}", e["degerle_ozeti"]["n"] == ADAY_SAYISI))
            ek.append((f"{k.ad}: yolunun Lumoda koşusuyla ölçülmüş",
                       e.get("lumoda_anahtar") == (v.oyun["kosular"].get(lumoda_adi(k.yol)) or {}).get("anahtar")))
        sayi += 1
    ek.append(("ızgaranın bütün koşuları geçerli ve ölçülmüş", v.taslak or len(v.gecerli) == len(izgara())))
    ek.append(("oyun.json durdur boş", v.taslak or not v.oyun.get("durdur")))
    if v.olcek == "tam":
        ek.append(("yol 0 yayımlanan v4'ten öğrenir",
                   str((v.oyun["kosular"].get(lumoda_adi(0)) or {}).get("kaynak_kimligi", "")).startswith("v4:")))
    n = korunum(ek)
    print(f"  {s(n)} denetim tuttu: {s(sayi)} koşunun sözleşmeleri ({', '.join(KORUNUM_ALANLARI)}), katkı parçaları, "
          "kesilen sayıları, katkı farkları ve oyun.json bedel tablosu, teşhis toplamları, kâhin değerlemesi, geçiş farkları.")
    print("  her koşu bugünkü ölçüm ve karar koduyla, yolunun bugünkü Lumoda koşusuyla ölçülmüş; anahtarı bugünkü kodun, "
          "verinin ve kütüphane sürümlerinin anahtarı ve koşu önbellekte.")
    print(f"  oyun.json ölçüm kodu {v.olcum_kodu[:12]}; karar kodu {v.karar_kodu[:12]}; analiz.json "
          f"{(v.analiz or {}).get('kod', '—')[:12]}.")


BOLUMLER = [
    ("KEŞİF", kesif_bolumu), ("GEÇİŞ", gecis_bolumu), ("KESME", kesme_bolumu), ("MANŞET", manset_bolumu),
    ("KÂHİNLER", kahinler_bolumu), ("TEŞHİS", teshis_bolumu), ("DERİNLİK", derinlik_bolumu), ("SAHNE", sahne_bolumu),
    ("DEMO", demo_bolumu), ("SINIRLAR", sinirlar_bolumu), ("KORUNUM", korunum_bolumu),
]


def govde(v: Veri) -> None:
    """Bütün bölümler sırasıyla; korunum en sonda (tutmazsa AssertionError). Taslakta `Eksik` veren bölüm atlanır."""
    print("Koleksiyonu Daraltmak (SKU rasyonalizasyonu) — v4 raporu. Kaynak: cikti/oyun.json (python -m "
          "rasyonalizasyon.oyun), cikti/analiz.json (analiz.py), cikti/hikaye.json, cikti/kararlar/.")
    ek: list = []
    atlanan = []
    for ad, f in BOLUMLER:
        baslik(ad)
        try:
            f(v, ek)
        except Eksik as e:
            if not v.taslak:
                raise
            print(f"  [eksik: {'; '.join(e.neler)}]")
            atlanan.append(ad)
        except (KeyError, TypeError) as e:
            if not v.taslak:
                raise Eksik(f"{ad}: girdide eksik ya da bozuk alan ({type(e).__name__} {e})") from e
            print(f"  [eksik alan: {type(e).__name__} {e}]")
            atlanan.append(ad)
    if v.taslak:
        print(f"\n{TASLAK_IMI}: {s(len(v.eksik))} eksik ya da eski girdi, {s(len(atlanan))} bölüm atlandı "
              f"({', '.join(atlanan) or '—'}; bu çıktı yazılara kaynak olamaz):")
        for e in v.eksik:
            print(f"  {e}")
        if "KORUNUM" in atlanan:
            return
    korunum(ek)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rapor.py", description=__doc__.split("\n")[0])
    p.add_argument("--taslak", action="store_true", help="eski ya da eksik girdiyle biçim denetimi (çıkış 2)")
    p.add_argument("--kucuk", action="store_true", help="KÜÇÜK ölçeğin çıktıları (cikti/kucuk/; çıkış 2)")
    a = p.parse_args(argv)
    try:
        v = hazirla(kucuk=a.kucuk, taslak=a.taslak)
    except Eksik as e:
        print("Eksik:\n  " + "\n  ".join(e.neler), file=sys.stderr)
        return 1
    kod, metin = tamponla(lambda: govde(v))
    if kod:
        return kod
    if yillar(metin):
        print(f"korunum bozuldu: rapor yıl basıyor ({', '.join(sorted(set(yillar(metin))))})", file=sys.stderr)
        return 1
    sys.stdout.write(metin)
    return 2 if v.taslak else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

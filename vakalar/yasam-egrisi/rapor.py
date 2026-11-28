"""Ürün Yaşam Eğrisi dizisinin (6 yazı, `/range-plan/yasam-egrisi/`) yayımlanacak BÜTÜN sayıları
buradan basılır (v4).

    cd vakalar/yasam-egrisi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yasam_egrisi.oyun dogruluk   # cikti/oyun.json: dogruluk
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yasam_egrisi.oyun para       # cikti/oyun.json: kosular, bedel
    PYTHONIOENCODING=utf-8 .venv/Scripts/python analiz.py                       # cikti/analiz.json (koşusuz)
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py                        # cikti/rapor.txt
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py --taslak               # cikti/rapor-taslak.txt
    PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py                # yazılardaki sayılar burada mı

Kalıcı kural: yazıya yeni bir sayı girmeden önce buraya eklenir; `sayi_denetimi.py` yazılardaki her
sayının bu çıktıda geçtiğini denetler. Sayılar Türkçe basılır (binlik nokta, ondalık virgül, `%12,34`,
`−0,32`). Uydurma sayı yasaktır. **Rapor** takvim tarihi, yıl ve sezon kodu basabilir; yazılar basamaz
(denetimin işi yazılar).

Bölümler (`BOLUMLER`, bu sırayla):

    KEŞİF        kayıt tablosu ve kardeş maruziyeti sayıları (yayımlanan veri), ızgaranın gördüğü kayıt,
                 gizli gerçeğin ölçüm kapsamı, evre ÷ pencere kuralının gördüğü talep
    DOĞRULUK     kol × sezon ve kol × alt kategori (dalga **toplanarak**, F3); iki birleşik ölçüt
                 (WAPE ve simetrik WAPE) **yan yana**; ablasyon ve süpürme; yol medyanları
    SAHNE        hikâyenin tek hücresi (`cikti/sahne.json`, `python -m yasam_egrisi.hikaye`): E1 ile
                 gerçeğin evre 2 haftaları yan yana, ve sahnenin **havuzdaki** yeri (dalga kırılımı,
                 medyanlar, yüzdelikler) — "uç bir hücre mi seçtiniz" sorusunun cevabı
    AYRIŞTIRMA   GERÇEĞİN eğiliminin bileşimi (bileşen oranları, log payları, yaşam dışı çarpan) ve kol
                 başına yanlılık; bu bölüm kolun hatasının **nerede** olduğunu söylemez
    PARA         `opt` kolunun sezon katkısı, `bedel` (manşet E3 − E1), YAN ETKİ **ayrı satır**
    KONTROL      `kural` kolu ve kalibrasyon tablosu (tablo düz: "α bulundu" denmez)
    SINIRLAR     ölçümün ve okumanın sınırları; sonda korunum sayımı

**Neden iki ölçüt yan yana basılır.** İki düzeltme adayını (E2a katmanlı bağ, E2b regresyonla
arındırma) ölçütler **aynı sıraya koymuyor**: E2b iki birleşik ölçütte de (WAPE, simetrik WAPE) daha
iyi, E2a geç evre yanlılığında ve kuyrukta daha iyi. Bu yüzden rapor iki sütunu birlikte basar,
ölçüt başına en iyi kolu ayrı ayrı yazar ve **tek bir üstün kol satırı kurmaz**.

**Korunumlar.** Her bölümde basılan değerlerin kendi içinde tutarlılığı denetlenir (toplamlar, oranlar,
çapraz kaynaklar) ve her fark **basılan değerlerden** hesaplanır (`fark`, `fark1`): bir fark satırı aynı
raporda basılı iki sayıdan elle yeniden kurulabilir. Korunum tutmazsa stdout'a tek satır gitmez,
`cikti/rapor.txt` **yazılmaz**, mesaj stderr'e ve çıkış kodu 1 olur. `--taslak` eksik girdiye dayanan
bölümleri "[eksik: …]" diye geçer (çıkış 2) ve **ayrı** bir dosyaya yazar (`cikti/rapor-taslak.txt`):
o çıktı yazılara kaynak olamaz ve `sayi_denetimi` içinde "TASLAK" geçen bir raporu reddeder.

Korunum sayımı iki sayıdır: **ayrık tür** (yanlışlanabilir ayrı bir denetim) ve **örnek** (o denetimin
kaç hücrede koştuğu). 110 doğruluk satırında aynı kimliği sınayan döngü bir türdür, 110 örnektir.

Para milyon TL'dir (iki ondalık), ölçüt değerleri üç ondalık, yüzdeler iki ondalık, adetler tam sayı.
Tanımlar `yasam_egrisi/olcutler.py`'nin, `analiz.py`'nin ve markdown'ın `olcutler.py`'sinin notlarındadır.
Bu dosya veriyi okumaz ve simülasyon koşmaz.
"""

import argparse
import contextlib
import io
import json
import math
import os
import statistics
import sys
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import analiz
from yasam_egrisi import hakem, hikaye, olcutler, ortam as ortam_modulu, oyun, sabitler

KOK = Path(__file__).resolve().parent
RAPOR_ADI = "rapor.txt"
# Taslak **ayrı** dosyaya yazar: `cikti/rapor.txt` dizinin tek doğruluk kaynağı ve sayı denetimi
# yazıdaki her sayıyı orada arıyor; bölümleri atlanmış bir çıktıyı o yola koymak denetimi yanıltır
TASLAK_ADI = "rapor-taslak.txt"
# Tabanlar **ölçülen** sayılardan (tur 4): gerçek rapor 130 ayrık tür / 3.223 örnek bastı, sahte
# kayıt 130 tür / 3.067 örnek. `korunum()` ikisini de zorlar.
#   Tür tabanı = ölçülen tür sayısı − 1: doğru bir kayıtta meşru olarak yok olabilecek **tek** tür
#   `PARA/yan etki·manşetten ayrı` (bütün hücrelerinde manşet ve yan etki medyanı tam sıfırsa o
#   hücreler düşürülür). Bundan fazlası bir korunum ailesinin hiç koşmadığı anlamına gelir.
#   Örnek tabanı 3.040 = iki kayıttan küçüğünün (3.067) 27 altı: sıfır-sıfır düşürmeleri (en çok 3)
#   ve yol 0'ın Lumoda kalibrasyon blokları (10 örnek) bu payın içinde kalır; çöken bir döngü
#   (yüzlerce örnek) kalmaz.
KORUNUM_TABANI = 3_040          # en az bu kadar korunum **örneği**
# Tür sayısı **kodun** bir özelliği (dünyanın ölçümü değil): bu yüzden tam sayı olarak çivilenir ve
# değiştirmek bilinçli bir eylem olur. Bir korunum ailesi sessizce kaybolursa test kırmızıya döner.
# 130 → 131 (Görev 9, adım 0b): `AYRIŞTIRMA/bileşim·basılan çarpım gerçeğe eşit`. Blok artık
# `çarpım` sütununu **basılan** hücrelerden kuruyor ve bastığı pencereyi (0,002) iddia ediyor; o
# iddiayı `log payı` bloğundaki kardeşi gibi bir korunum zorluyor. Ham eşitlik (`çarpım gerçeği
# verir`) ayrıca duruyor: biri basım yolunu, öteki matematiği savunur.
# 131 → 152 (Görev 9b): SAHNE bölümü. Yirmi bir tür — sahnenin aday listesinin başı olduğunu
# çivileyen kayıt sağlaması, haftalık tablonun kendi aritmetiği (fazla = basılan E1 − basılan
# gerçek), hücre özetinin haftalardan iki yoldan yeniden kurulması (gün ağırlıklı oran, düz oran,
# adet toplamı, adet tanımı), havuz ölçümlerinin sayım / aralık / yüzdelik sınırları ve bölümün
# önsözünün dayandığı ölçüm (sahnenin alt kategorisi DOĞRULUK'ta ağırlıkta ve yanlılıkta en büyük:
# `bulgu`).
# 152 → 154 (Görev 9b, düzeltme turu 1): inceleme iki basılan cümleyi ölçüme bağlattı.
# `SAHNE/konum·option'ın E1 oranı mağazalar arası aynı` (`bulgu`) "E1 oranı option'ın bütün
# mağazalarında aynı, değişen gerçek oran" cümlesini savunur; `SAHNE/konum·hücre sayımı option ile
# mağaza arasında` (tripwire) **ne sayıldığını** çiviler (hücre yerine option sayan bir ölçüm dalga
# toplamı kimliğini geçiyordu). Defter bu satırla birlikte okunur: sayı değişince gerekçesi de
# buraya yazılır.
KORUNUM_TUR_SAYISI = 154
KORUNUM_TUR_TABANI = KORUNUM_TUR_SAYISI - 1   # raporun kendi zorladığı taban (bir tür düşebilir)
SEZONLAR = sabitler.TEST_SEZONLARI
TOPLAM = "toplam"
SEZON_ADLARI = {"AW24": "AW24 (kış)", "SS25": "SS25 (yaz)", TOPLAM: "iki sezon"}
LUMODA = "lumoda"
ANA_YOL = 0                     # yazıların sahnesi; öbür yollar yol medyanı satırında
KOLLAR = sabitler.KOLLAR
PARA_KOLLARI = sabitler.PARA_KOLLARI
ABLASYONLAR = ("E2b_fark", "E2b_duzey")
SWEEP = tuple(oyun.sweep_etiketi(d, e) for d, e in oyun.E2A_SWEEP)
KORUNUM_ALANLARI = ("rpt_birebir", "ilk_dagitim_birebir", "arz_birebir", "merdiven", "siglasmaz",
                    "pencere", "takvim_tabani")
# `toplamlar` iki koşunun **toplamı**dır: yalnız toplamsal ölçütler oradan okunur
TOPLAMSAL = ("katki", "ciro_sezon", "ciro_outlet", "ciro_toplam", "brut_kar", "arz_adet", "arz_alis",
             "markdown_tl", "cikis_kalan_adet", "cikis_kalan_magaza_adet", "cikis_kalan_depo_adet",
             "olu_stok_adet", "olu_stok_alis")
KOL_ACIKLAMALARI = {
    "E0": "ham satış (stoksuzluk ve karakter düzeltmesi yok)",
    "E1": "bugünkü yöntem (sitenin öğrenmesi: stoklu gün + karakter bölmesi)",
    "E2a": "katmanlı bağ (kardeş stoksuzluğunun en düşük dilimi)",
    "E2b": "regresyonla arındırma (maruziyet sürekli değişken)",
    "E3": "kahin (gizli gerçeğin eğilimi)",
    "E2b_fark": "bırakılan regresyon biçimi: haftalık farkın regresyonu (ana kol değil)",
    "E2b_duzey": "bırakılan regresyon biçimi: düzey regresyonu (ana kol değil)",
}
ANLATI_VARSAYIMLARI = {
    "kadro": "Pelin planner ve yaşam eğrisinin sahibi (K10); Ali ve Veli allocator, Pars veriyi açan "
             "analist — kadro anlatıdır, ölçümden gelmez",
    "evre": "\"evre 1\" tam fiyat, \"evre 2\" indirim dönemi; \"pencere\" karardan önceki 28 gün "
            "(`olcutler.evre_haftalari`; haftalar lansmandan sayılır)",
    "kuyruk": f"\"kuyruk\" lansmandan {olcutler.KUYRUK_HAFTASI}. hafta ve sonrası (R6)",
    "ayni_mal": "kollar aynı malı satar: arz (adet ve alış değeri) bütün kollarda birebir aynıdır "
                "(markdown R4), bu yüzden katkı farkı = ciro farkıdır",
}


class Eksik(Exception):
    """Raporun dayandığı bir girdi yok ya da eski (stderr, çıkış 1; taslakta bölüm atlanır)."""

    def __init__(self, *neler: str):
        super().__init__("; ".join(neler))
        self.neler = list(neler)


# ---------------------------------------------------------------------------
# Biçim (İndirim Takvimi raporunun kuralları)
# ---------------------------------------------------------------------------


def _yok(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def _sifir_mi(metin: str) -> bool:
    return metin.lstrip("-−").replace(".", "").replace(",", "").strip("0") == ""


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


def y(x, ondalik: int = 2) -> str:
    """Yüzde, x oran: 0,1234 → %12,34."""
    return "—" if _yok(x) else yd(100 * float(x), ondalik)


def isaretli(x, ondalik: int = 0) -> str:
    metin = s(x, ondalik)
    return metin if metin.startswith("−") or metin == "—" or _sifir_mi(metin) else "+" + metin


def fark(a, b, ondalik: int = 0) -> float:
    """b − a, ikisi de `ondalik` hanede **basıldığı gibi** (fark basılan değerlerden hesaplanır)."""
    return yuv(yuv(b, ondalik) - yuv(a, ondalik), ondalik)


def bolum(a, b, ondalik_a: int = 0, ondalik_b: int = 0) -> float | None:
    """a ÷ b, ikisi de basıldığı gibi (payda basıldığı hâliyle sıfırsa None)."""
    payda = yuv(b, ondalik_b)
    return yuv(a, ondalik_a) / payda if payda else None


def mtl(x) -> float:
    return float(x) / 1e6


def oran3(x) -> str:
    """Ölçüt oranı (WAPE, yanlılık, çarpan): üç ondalık."""
    return "—" if _yok(x) else s(x, 3)


def yon(x, arti: str, eksi: str, esit: str = "aynı") -> str:
    return arti if x > 0 else eksi if x < 0 else esit


def baslik(metin: str) -> None:
    print(f"\n=== {metin} ===")


def alt(metin: str) -> None:
    print(f"\n--- {metin} ---")


def tablo(basliklar: list[str], satirlar: list[list[str]]) -> None:
    if not satirlar:
        print("  " + "  ".join(basliklar))
        return
    gen = [max(len(b), *(len(r[i]) for r in satirlar)) for i, b in enumerate(basliklar)]
    print("  " + "  ".join(b.ljust(g) for b, g in zip(basliklar, gen)))
    for r in satirlar:
        print("  " + "  ".join(c.ljust(g) for c, g in zip(r, gen)))


# ---------------------------------------------------------------------------
# Korunum
# ---------------------------------------------------------------------------


# Korunum **sınıfları** (basılan sayım bunlara ayrılır; değerler basılan etiketlerdir).
# Neden: 120'yi aşan tür sayısı "120 bağımsız kimlik" diye okunmamalı. Tanımlar:
#   kimlik    bağımsız üretilmiş iki değeri karşılaştırır — iki hesap (toplam, oran, fark), iki
#             kaynak (analiz.json ↔ oyun.json), ya da iki ayrı kayıt alanı (koşunun `lumoda_anahtar`ı
#             ↔ Lumoda koşusunun `anahtar`ı). Yanlış bir sayı buradan düşer.
#   tripwire  bir aralık sınırı — tek ya da iki yanlı olabilir (x > 0, a ≤ b, 0 ≤ x ≤ 1).
#             Bozuk kayıtta düşer, **doğru** veride hiç düşmez: bir kimlik değil, alarm telidir.
#   kayit     başka bir modülün tek satırını yeniden ifade eder (ör. `analiz.olc_maruziyet`in payı)
#             ya da kaydın kendi biçimini / kümesini / sayısını / bayrağını denetler. Yalnız eski ya
#             da elle düzenlenmiş JSON'da düşer.
#   bulgu     basılan bir cümlenin dayandığı ölçümün hâlâ geçerli olduğunu söyler (düşerse cümle
#             yanlış olur). Üyeleri `BULGU`da sayılı (SINIRLAR'ın iki okuması ve SAHNE'nin alt
#             kategori gerekçesi); sayıyı burada yazmak her eklemede eskiyor.
#   pekistirme  başka iki denetimin **ima ettiği** bir eşitlik, ama onlardan daha sıkı: yuvarlama
#             bandının içini de kapatır. Bağımsız bir kimlik değil; silinirse bandın içinde bir
#             pencere açılır (bkz. `DOĞRULUK/kahin·yanlılık bir`, ölçülen pencere ≈ 2·10⁻³).
SINIFLAR = {"kimlik": "kimlik", "tripwire": "aralık tripwire'ı",
            "kayit": "kayıt sağlaması", "bulgu": "ölçülen okuma", "pekistirme": "sıkı tekrar"}

# Raporun bastığı **efsane**: her sınıfın tanımı. Okuyucunun eline geçen tek metin bu, bu yüzden
# sözlükten basılır ve test her basılan sınıfın burada tanımlı olmasını zorlar (tur 4 Important:
# paragraf dört sınıfı anlatırken sayım satırı beşini sayıyordu ve tripwire "tek yanlı" deniyordu).
SINIF_TANIMLARI = {
    "kimlik": "bağımsız üretilmiş iki değeri karşılaştırır — iki hesap (toplam, oran, fark), iki "
              "kaynak (analiz.json ↔ oyun.json) ya da iki ayrı kayıt alanı. Yanlış bir sayı buradan "
              "düşer.",
    # Üyelik **sayısı** da **oransal nitelemesi** de yazılmaz: kod ikisini de hesaplamıyor, elle
    # yazılan her sayı bir sonraki türle eskiyor ve "çoğu / bazıları" da ölçülmemiş bir dağılım
    # iddiasıdır. Tur 3 "hepsi tek yanlı" dedi, tur 4 "biri iki yanlı" dedi, tur 5 "çoğu tek yanlı"
    # dedi; ilk ikisi yanlıştı, üçüncüsü doğru ama hesaplanmamıştı. Doğru olan, niceliksiz cümle.
    "tripwire": "bir aralık sınırı: tek ya da iki yanlı olabilir — ör. `x > 0`, `a ≤ b`, "
                "`0 ≤ x ≤ 1`. Bozuk kayıtta düşer, doğru veride hiç düşmez: kimlik değil, "
                "alarm telidir.",
    "kayit": "başka bir modülün tek satırını yeniden ifade eder ya da kaydın kendi biçimini, "
             "kümesini, sayısını denetler; yalnız eski ya da elle düzenlenmiş JSON'da düşer.",
    "bulgu": "basılan bir cümlenin dayandığı ölçümün hâlâ geçerli olduğunu söyler; düşerse o cümle "
             "yanlış olur.",
    # Ölçülen pencere **basılmaz**: iki üyenin pencereleri ayrı birimde ve dört büyüklük mertebesi
    # uzakta (oran bandı ≈ 2·10⁻³ ↔ 0,02 M TL), tek bir sayı ikisini de anlatamaz.
    "pekistirme": "başka iki denetimin **ima ettiği** bir eşitlik, ama onlardan daha sıkı: basılan "
                  "değerlerin bıraktığı yuvarlama penceresinin içini de kapatır. Bağımsız bir "
                  "kimlik değil; yalıtan bir bozması olmayabilir.",
}

TRIPWIRE = frozenset({
    "KEŞİF/kayıt·hücre satırdan küçük", "KEŞİF/kayıt·option ve mağaza hücreden küçük",
    "KEŞİF/maruziyet·aralık", "KEŞİF/maruziyet·kardeşsiz satır satırın altında",
    # İki ölçülen ortalama arasında tek yanlı eşitsizlik (kimlik değil; tur 2 incelemesi)
    "KEŞİF/maruziyet·DEVAMLI kardeşin alt kümesi",
    # İki yanlı sınır (min < seçilen < max); yanındaki `·ızgara ucu kaydıyla uyumlu` kimliktir
    "KONTROL/kalibrasyon·ızgara ucunda değil",
    "KEŞİF/hakem·ölçülen düşenden büyük", "KEŞİF/pencere·grup sayısı",
    "KEŞİF/pencere·boş pencere payı maddi değil", "KEŞİF/pencere·payların toplamı 1'den küçük",
    "DOĞRULUK/satır·ölçütler negatif değil", "DOĞRULUK/satır·eğri boyu sıralı",
    "DOĞRULUK/satır·eğri grubu var", "DOĞRULUK/kırılım·alt ağırlık pozitif",
    # SAHNE: sıralama ve aralık sınırları (bozuk kayıtta düşer, doğru ölçümde hiç düşmez)
    "SAHNE/sahne·adaylar fazlaya göre sıralı", "SAHNE/hafta·gün tam sayı",
    "SAHNE/konum·havuz aralıkları sıralı", "SAHNE/konum·yüzdelikler sıralı",
    "SAHNE/konum·yüzdelik üstü hücre sayıları", "SAHNE/konum·sahne kümelerin aralığında",
    # Tur 1 incelemesi m5: `·dalga hücreleri havuzu topluyor` bölüntünün bölüntü olduğunu çiviler
    # ama **ne sayıldığını** çivilemez (hücre yerine option sayan bir `_ozet` o kimliği hâlâ
    # geçiyordu: 7+8+9 = 24). Bu iki yanlı sınır onu çiviler: bir hücre (option × mağaza) kümesinde
    # mağaza sayısı hücreden çok olamaz, hücre de option × mağaza çarpımını geçemez.
    "SAHNE/konum·hücre sayımı option ile mağaza arasında",
    "AYRIŞTIRMA/bileşim·evre oranları pozitif", "PARA/ölçüt·pozitif arz",
    "PARA/ölçüt·brüt kâr katkıdan büyük", "PARA/ölçüt·markdown cironun altında",
    "PARA/ölçüt·indirilen option sayısı", "SINIRLAR/kuyruk·ağırlıksız sayılar var"})

KAYIT_SAGLAMASI = frozenset({
    "KEŞİF/kayıt·alt kategori sayısı", "KEŞİF/maruziyet·ölçülemeyen payı basılan değerlerden",
    "KEŞİF/maruziyet·ölçülemeyen dilim −1", "KEŞİF/maruziyet·dilim kenarları artan",
    "KEŞİF/maruziyet·dilim sayısı", "KEŞİF/maruziyet·yüzdelikler sıralı",
    "KEŞİF/hakem·sezon etiketi", "SAHNE/kaynak·yol, sezon ve alt kategori",
    # Tur 1 incelemesi I1: `·aday listesinin başı` bir **kimlik değil**. Kayıt sahneyi iki kez
    # okur ama tek kez türetir (`hikaye.kayit`: hangi hücre olduğu `adaylar[0]`dan gelir, çizelge
    # satırı o kimliklerle bulunur), yani karşılaştırılan sekiz alan yazan tarafa göre yapı gereği
    # uyuşur: bu korunum yalnız eski ya da elle düzenlenmiş bir `sahne.json`'u yakalar — kayıt
    # sağlamasının tanımı tam olarak bu. Ölçüm sürüklenmesini `veri` işaretli test yakalıyor.
    "SAHNE/sahne·aday listesinin başı",
    "DOĞRULUK/ızgara·kol kümesi", "DOĞRULUK/ızgara·yol kümesi", "DOĞRULUK/ızgara·sezon kümesi",
    "DOĞRULUK/ızgara·ölçek", "DOĞRULUK/ızgara·satır sayısı", "DOĞRULUK/ızgara·satır kümesi tekil",
    "DOĞRULUK/satır·süpürme etiketi", "DOĞRULUK/süpürme·hücre kümesi",
    "DOĞRULUK/kırılım·kuyruk başlangıcı", "AYRIŞTIRMA/bileşim·bileşen kümesi", "AYRIŞTIRMA/kaynak·ayrıştırma kolu",
    "AYRIŞTIRMA/log payı·düşüş yoksa pay yok",
    "PARA/ızgara·eğri çakışması yok", "PARA/koşu·geçerli",
    "PARA/koşu·sözleşmeler", "PARA/koşu·eğri etiketi", "PARA/koşu·eğri kimliği var",
    "PARA/koşu·option tablosu kayıtlı",
    "PARA/toplam·geçerli", "PARA/toplam·kol kümesi", "PARA/toplam·koşu listesi",
    "PARA/bedel·anahtar kümesi", "PARA/bedel·yol sayısı", "PARA/yan etki·ayrı anahtar",
    "KONTROL/kural·eğri görmez", "KONTROL/kural·kol etiketi", "KONTROL/kalibrasyon·ölçek", "KONTROL/kalibrasyon·ızgara satır sayısı",
    "KONTROL/kalibrasyon·ızgara değerleri tekil"})

# Basılan bir cümlenin dayandığı ölçüm: düşerse cümle yanlış olur, o yüzden denetlenir.
# `SAHNE/kaynak·en ağır ve en yanlı alt kategori` buraya ait: SAHNE'nin önsözü sahnenin alt
# kategorisinin DOĞRULUK'taki iki tabloda en büyük olduğunu söylüyor, o cümle bu ölçüme dayanıyor.
BULGU = frozenset({"SINIRLAR/asimetri·E0 eksik tahmin ediyor", "SINIRLAR/kuyruk·hafif",
                   "SAHNE/kaynak·en ağır ve en yanlı alt kategori",
                   # SAHNE'nin "`E1 oranı` option'ın bütün mağazalarında aynı, değişen `gerçek
                   # oran`" cümlesi bu ölçüme dayanıyor (tur 1 incelemesi C1)
                   "SAHNE/konum·option'ın E1 oranı mağazalar arası aynı"})

# `·tahmin gerçeğe eşit` + `satır·evre 1/2 yanlılığı basılan değerlerden` bunu ima eder, ama yalnız
# `oran_bandi` kadar: ölçülen bantta (payda ≈ 0,61) pencere ≈ 2·10⁻³, yani bir bozuk `yanlilik_evre2`
# o pencerenin içinde kalıp öbür ikisinden kaçabilir. Bu yüzden silinmedi, sınıfı dürüstleştirildi.
# `PARA/aynı mal·katkı farkı ciro farkına birebir eşit` de buraya ait: `katki = ciro − arz_alis`
# (her kayıtta denetli) ve `arz_alis` kollar arası bayt denki (denetli) verildiğinde ham eşitlik
# **çıkarılabilir**. Yine de duruyor: basılan eşitliğin bıraktığı 0,02 M TL penceresini kapatıyor ve
# iki öncülün birlikte tuttuğunu tek satırda gösteriyor. Yalıtan bir bozma **yok** (onu bozmanın tek
# yolu arz eşitliğini bozmak, o da komşu korunumu düşürür) — bu yüzden bağımsız kimlik sayılmıyor.
PEKISTIRME = frozenset({"DOĞRULUK/kahin·yanlılık bir",
                        "PARA/aynı mal·katkı farkı ciro farkına birebir eşit"})


def korunum_sinifi(tur: str) -> str:
    """Korunum türünün sınıfı (`SINIFLAR`); listelerde olmayan tür **kimlik** sayılır."""
    if tur in TRIPWIRE:
        return "tripwire"
    if tur in KAYIT_SAGLAMASI:
        return "kayit"
    if tur in BULGU:
        return "bulgu"
    if tur in PEKISTIRME:
        return "pekistirme"
    return "kimlik"


def kor(ek: list, tur: str, metin: str, ok) -> None:
    """Bir korunum örneği: `tur` yanlışlanabilir denetimin adı (bölüm adıyla başlar), `metin` hangi
    hücrede koştuğu. Aynı `tur` birçok hücrede koşabilir: sayımda bir **tür**, çok **örnek**.
    Sınıf `tur` adından türer (`korunum_sinifi`), böylece sınıflandırma tek yerde durur."""
    ek.append((tur, metin, bool(ok), korunum_sinifi(tur)))


def bant(parca: int, ondalik: int = 2) -> float:
    """`parca` tane basılan değerin toplamı ile basılan toplamın arasındaki izinli yuvarlama bandı:
    her basım en çok yarım hane kaydırır, toplamın kendi basımı da bir yarım hane ekler."""
    return 0.5 * 10.0 ** -ondalik * (parca + 1)


def fark_bandi(parca: int = 1, ondalik: int = 2) -> float:
    """`parca` tane `fark()` sonucunun karşılaştırılacağı pencere. `fark(a, b, n)` iki işlenenini de
    basıldığı haneye yuvarlayıp çıkarır, bu yüzden **gerçek** farktan en çok iki yarım hane kayar;
    iki `fark` karşılaştırılıyorsa pencere iki katıdır. Kayıttaki ham farkın kendi basımı ayrı bir
    yarım hane ekler: o karşılaştırma `bant(2)` ile yapılır."""
    return parca * 2 * 0.5 * 10.0 ** -ondalik


def oran_bandi(pay, payda, ondalik: int = 3) -> float:
    """Basılan `pay` ÷ basılan `payda` oranının yuvarlama bandı (hata yayılımı: payda küçükse geniş).
    Oranın kendi basımı da bir yarım hane ekler."""
    adim = 0.5 * 10.0 ** -ondalik
    q = yuv(payda, ondalik)
    if q == 0:
        return float("inf")
    return adim + adim * (1.0 + abs(yuv(pay, ondalik) / q)) / abs(q)


def oran_tutuyor(oran, pay, payda, ondalik: int = 3) -> bool:
    """Basılan oran, basılan pay ve paydadan yeniden kurulabiliyor mu (bandı `oran_bandi`)."""
    if _yok(oran) or _yok(pay) or _yok(payda) or yuv(payda, ondalik) == 0:
        return False
    return abs(yuv(oran, ondalik) - yuv(pay, ondalik) / yuv(payda, ondalik)) <= oran_bandi(
        pay, payda, ondalik)


def isaret(x) -> str:
    """`olcutler._isaret` ile aynı alfabe (ASCII): kayıttaki `yon` ile karşılaştırılabilir olmalı."""
    return "+" if x > 0 else "-" if x < 0 else "0"


def yakin(a, b, rtol: float = 1e-9, atol: float = 1e-12) -> bool:
    """İki sayı (ya da None) eşit mi; None'lar yalnız birbirine eşittir."""
    if a is None or b is None:
        return a is None and b is None
    if _yok(a) or _yok(b):
        return False
    return abs(float(a) - float(b)) <= atol + rtol * max(abs(float(a)), abs(float(b)))


def korunum(ek: list, taban: bool = True) -> tuple[int, int, dict]:
    """Bütün denetimler tutmalı; tutmayan varsa `AssertionError` (türü ve hücresi adıyla). Tür ve örnek
    **tabanı** da burada zorlanır: yarı yarıya tür kaybeden bir rapor sessizce basmamalı (taban bir
    testin iddiası değil, raporun kendi kuralı). `taban=False` yalnız **taslak** kip içindir: orada
    bölümler bilerek atlanıyor ve tür sayısı doğal olarak düşük (taslak zaten yazılara kaynak değil).

    Döner: (örnek sayısı, ayrık tür sayısı, sınıf → tür sayısı)."""
    if not ek:
        raise AssertionError("korunum: hiç denetim yok")
    hatalar = [f"{tur} · {metin}" for tur, metin, ok, _sinif in ek if not ok]
    if hatalar:
        n = len(hatalar)
        raise AssertionError(f"korunum bozuldu ({s(n)} denetim):\n  " + "\n  ".join(hatalar[:40]))
    turler = {tur for tur, _m, _o, _s in ek}
    siniflar: dict = {}
    for tur in turler:
        siniflar[korunum_sinifi(tur)] = siniflar.get(korunum_sinifi(tur), 0) + 1
    if taban and (len(ek) < KORUNUM_TABANI or len(turler) < KORUNUM_TUR_TABANI):
        raise AssertionError(
            f"korunum tabanı tutmuyor: {s(len(turler))} ayrık tür / {s(len(ek))} örnek "
            f"(en az {s(KORUNUM_TUR_TABANI)} tür, {s(KORUNUM_TABANI)} örnek). Bir korunum ailesi "
            "hiç koşmamış olabilir: bölümlerin biri `Eksik` verip atlanmış ya da bir döngü boş.")
    return len(ek), len(turler), siniflar


def tamponla(govde_) -> tuple[int, str]:
    """`govde_()`yi stdout'u tamponlayarak koşar: (0, metin) ya da korunum bozulursa (1, "")."""
    tampon = io.StringIO()
    try:
        with contextlib.redirect_stdout(tampon):
            govde_()
    except AssertionError as e:
        print(e, file=sys.stderr)
        return 1, ""
    except Eksik as e:
        print("Eksik: " + "\n  ".join(e.neler), file=sys.stderr)
        return 1, ""
    return 0, tampon.getvalue()


# ---------------------------------------------------------------------------
# Girdiler
# ---------------------------------------------------------------------------


@dataclass
class Veri:
    oyun: dict
    analiz: dict | None
    kalibrasyon: dict | None
    cikti: Path
    olcek: str = "tam"
    taslak: bool = False
    eksik: list = field(default_factory=list)
    yollar: tuple = sabitler.YOLLAR
    sezonlar: tuple = SEZONLAR
    sahne: dict | None = None


def _json(yol: Path) -> dict | None:
    yol = Path(yol)
    return json.loads(yol.read_text(encoding="utf-8")) if yol.is_file() else None


def izgara_adlari(yollar=sabitler.YOLLAR, sezonlar=SEZONLAR) -> list[str]:
    """Raporun beklediği bütün para koşuları (`oyun.izgara_listesi`: 5 × (1 + 2 × 5) = 55)."""
    return [pk.kosum.ad for pk in oyun.izgara_listesi(yollar, sezonlar, PARA_KOLLARI, kontrol=True)]


def hazirla(ortam=None, taslak: bool = False, analiz_kodu: str | None = None) -> Veri:
    """`cikti/`'daki girdileri okur ve tazeliklerini denetler. Kesin kipte eksik ya da eski girdi
    `Eksik`; taslakta `Veri.eksik`'e yazılır. `oyun.json` her iki kipte de gerekir."""
    ortam = ortam or ortam_modulu.kur()
    cikti = Path(ortam.cikti)
    o = _json(cikti / "oyun.json")
    if o is None:
        raise Eksik(f"{cikti / 'oyun.json'} yok: önce python -m yasam_egrisi.oyun hepsi")
    sorun = []
    if o.get("olcek") != ortam.olcek:
        sorun.append(f"oyun.json {o.get('olcek')} ölçeğinde (beklenen {ortam.olcek})")
    if "dogruluk" not in o:
        sorun.append("oyun.json'da doğruluk ızgarası yok (python -m yasam_egrisi.oyun dogruluk)")
    if o.get("ozet_hatasi"):
        sorun.append(f"oyun.json özet hatası taşıyor: {o['ozet_hatasi']} "
                     "(özetler yeniden kurulmalı: --sadece-onbellek --zorla)")
    kosular = o.get("kosular") or {}
    yok = [ad for ad in izgara_adlari() if ad not in kosular or "olcutler" not in kosular[ad]]
    if yok:
        sorun.append(f"oyun.json: {s(len(yok))} para koşusu yok ya da ölçülmemiş ({', '.join(yok[:6])}"
                     f"{'…' if len(yok) > 6 else ''}; python -m yasam_egrisi.oyun para)")
    if (o.get("bedel") or {}).get(TOPLAM) is None:
        sorun.append("oyun.json: bedel toplamı yok (yarım ızgara; python -m yasam_egrisi.oyun para)")
    a = _json(cikti / "analiz.json")
    beklenen_kod = analiz.kod_ozeti() if analiz_kodu is None else analiz_kodu
    if a is None:
        sorun.append(f"{cikti / 'analiz.json'} yok (python analiz.py)")
    else:
        if a.get("kod") != beklenen_kod:
            sorun.append("analiz.json bugünkü analiz.py ile yazılmamış (python analiz.py)")
        if a.get("olcek") != ortam.olcek:
            sorun.append(f"analiz.json {a.get('olcek')} ölçeğinde")
    k = _json(cikti / "kalibrasyon.json")
    if k is None:
        sorun.append(f"{cikti / 'kalibrasyon.json'} yok (python -m yasam_egrisi.oyun para)")
    sh = _json(cikti / hikaye.SAHNE_ADI)
    if sh is None:
        sorun.append(f"{cikti / hikaye.SAHNE_ADI} yok (python -m yasam_egrisi.hikaye)")
    else:
        # Sahne de öbür ölçümler gibi tazelik denetlenir: eski bir kayıt başka bir sahneyi (ya da
        # eski bir eğri okumasını) basar ve hikâye yazısı onu alıntılar
        if sh.get("kod") != hikaye.kod_ozeti():
            sorun.append(f"{hikaye.SAHNE_ADI} bugünkü hikaye.py / olcutler.py ile yazılmamış "
                         "(python -m yasam_egrisi.hikaye)")
        if sh.get("olcek") != ortam.olcek:
            sorun.append(f"{hikaye.SAHNE_ADI} {sh.get('olcek')} ölçeğinde (beklenen {ortam.olcek})")
        if sh.get("surum") != hikaye.SURUM:
            sorun.append(f"{hikaye.SAHNE_ADI} sürümü {sh.get('surum')} "
                         f"(beklenen {hikaye.SURUM})")
    if sorun and not taslak:
        raise Eksik(*sorun)
    return Veri(oyun=o, analiz=a, kalibrasyon=k, cikti=cikti, olcek=ortam.olcek, taslak=taslak,
                eksik=sorun, sahne=sh)


# ---------------------------------------------------------------------------
# Kısayollar
# ---------------------------------------------------------------------------


def D(v: Veri) -> dict:
    d = v.oyun.get("dogruluk")
    if not d:
        raise Eksik("doğruluk ızgarası (python -m yasam_egrisi.oyun dogruluk)")
    return d


def satirlar(v: Veri) -> list:
    return D(v)["satirlar"]


def SAT(v: Veri, yol: int, sezon: str, kol: str) -> dict:
    for r in satirlar(v):
        if r["yol"] == int(yol) and r["sezon"] == sezon and r["kol"] == kol:
            return r
    raise Eksik(f"doğruluk satırı yok: yol {yol} {sezon} {kol}")


def AYR(v: Veri, yol: int, sezon: str) -> dict:
    a = D(v)["ayrinti"].get(f"{int(yol)}_{sezon}")
    if a is None:
        raise Eksik(f"doğruluk kırılımı yok: yol {yol} {sezon}")
    return a


def KOL(v: Veri, yol: int, sezon: str, kol: str) -> dict:
    k = AYR(v, yol, sezon)["kollar"].get(kol)
    if k is None:
        raise Eksik(f"doğruluk kırılımı yok: yol {yol} {sezon} {kol}")
    return k


def KOSU(v: Veri, ad: str) -> dict:
    r = (v.oyun.get("kosular") or {}).get(ad)
    if not r or "olcutler" not in r:
        raise Eksik(f"koşu {ad}")
    return r


def OPT(v: Veri, yol: int, sezon: str, kol: str) -> dict:
    return KOSU(v, oyun.kosu_adi(int(yol), sabitler.TUKETICI, sezon, kol))


def KURAL(v: Veri, yol: int, sezon: str) -> dict:
    return KOSU(v, oyun.kosu_adi(int(yol), sabitler.KONTROL, sezon))


def TOP(v: Veri, yol: int, kol: str) -> dict:
    t = ((v.oyun.get("toplamlar") or {}).get(str(int(yol))) or {}).get(kol)
    if t is None or "olcutler" not in t:
        raise Eksik(f"toplam yol {yol} {kol}")
    return t


def ham_katki(v: Veri, yol: int, sezon: str, kol: str) -> float:
    """Kolun (yol, sezon) katkısı, **ham TL** (yuvarlanmamış). `sezon == TOPLAM` ise `toplamlar`.

    Lumoda'nın ölçütleri **sezon anahtarlı**: tek sezon istenirse o bloğun katkısı okunur (eski kod
    `r["olcutler"]["katki"]` diyordu ve gerçek kayıtta `KeyError` verirdi — tur 4'ün canlı tuzağı)."""
    if sezon == TOPLAM:
        return float(TOP(v, yol, kol)["olcutler"]["katki"])
    if kol == LUMODA:
        bloklar = KOSU(v, oyun.kosu_adi(int(yol), LUMODA))["olcutler"]
        if sezon not in bloklar:
            raise Eksik(f"Lumoda koşusu yol {yol}: {sezon} ölçüt bloğu yok "
                        f"(kayıttaki sezonlar: {', '.join(sorted(bloklar))})")
        return float(bloklar[sezon]["katki"])
    r = KURAL(v, yol, sezon) if kol == sabitler.KONTROL else OPT(v, yol, sezon, kol)
    return float(r["olcutler"]["katki"])


def katki_mtl(v: Veri, yol: int, sezon: str, kol: str) -> float:
    """Kolun (yol, sezon) katkısı, M TL (`ham_katki`nin milyonu)."""
    return mtl(ham_katki(v, yol, sezon, kol))


def ham_yan(v: Veri, yol: int, sezon: str, kol: str) -> float:
    """Kolun test dışı option ciro farkı, **ham TL** (YAN ETKİ; manşete girmez)."""
    if sezon == TOPLAM:
        return float(TOP(v, yol, kol)["yan_etki"]["ciro_farki_test_disi"])
    r = KURAL(v, yol, sezon) if kol == sabitler.KONTROL else OPT(v, yol, sezon, kol)
    return float(r["yan_etki"]["ciro_farki_test_disi"])


def yan_mtl(v: Veri, yol: int, sezon: str, kol: str) -> float:
    """Kolun test dışı option ciro farkı, M TL (YAN ETKİ; manşete girmez)."""
    if sezon == TOPLAM:
        return mtl(TOP(v, yol, kol)["yan_etki"]["ciro_farki_test_disi"])
    r = KURAL(v, yol, sezon) if kol == sabitler.KONTROL else OPT(v, yol, sezon, kol)
    return mtl(r["yan_etki"]["ciro_farki_test_disi"])


def medyan(degerler: list[float], ondalik: int = 2) -> float:
    """Basılan değerlerin medyanı (önce basıldığı haneye yuvarlanır)."""
    return yuv(statistics.median([yuv(x, ondalik) for x in degerler]), ondalik)


# ---------------------------------------------------------------------------
# KEŞİF
# ---------------------------------------------------------------------------


def _analiz(v: Veri) -> dict:
    if v.analiz is None:
        raise Eksik("analiz.json (python analiz.py)")
    return v.analiz


def kesif_bolumu(v: Veri, ek: list) -> None:
    a = _analiz(v)
    print(f"Yayımlanan veriden (yol {s(a['yol'])}, kaynak: {a['kaynak']}); kayıt tablosu "
          "`markdown.ogrenme.yasam_kayitlari`'nın çıktısı (yalnız stoklu gün, karakter bölünmüş), "
          "ham tablo aynı hücre × haftanın stoksuz günleri dahil ham brüt satışı.")

    alt("kayıt tablosu")
    bas = ["sezon", "satır", "hücre", "option", "mağaza", "alt kat.", "en geç hafta", "stoklu gün",
           "düzeltilmiş satış", "ham satır", "ham ÷ kayıt"]
    sat = []
    for sezon in v.sezonlar:
        k, h = a["sezonlar"][sezon]["kayit"], a["sezonlar"][sezon]["ham"]
        pay = bolum(h["satir"], k["satir"])
        sat.append([sezon, s(int(k["satir"])), s(int(k["hucre"])), s(int(k["option"])),
                    s(int(k["magaza"])), s(int(k["alt_kategori"])), s(int(k["hafta_maks"])),
                    s(k["stoklu_gun"]), s(k["duzeltilmis_satis"]), s(int(h["satir"])), oran3(pay)])
        kor(ek, "KEŞİF/kayıt·alt satır toplamı", f"{sezon}: Σ alt kategori satırı = kayıt satırı",
            sum(x["satir"] for x in k["alt"].values()) == k["satir"])
        kor(ek, "KEŞİF/kayıt·alt stoklu gün toplamı", f"{sezon}: Σ alt stoklu gün = kayıt stoklu günü",
            yakin(sum(x["stoklu_gun"] for x in k["alt"].values()), k["stoklu_gun"]))
        kor(ek, "KEŞİF/kayıt·alt satış toplamı", f"{sezon}: Σ alt düzeltilmiş satış = kayıt toplamı",
            yakin(sum(x["duzeltilmis_satis"] for x in k["alt"].values()), k["duzeltilmis_satis"]))
        kor(ek, "KEŞİF/kayıt·alt kategori sayısı", f"{sezon}: alt kategori sayısı = kırılım satırı",
            k["alt_kategori"] == len(k["alt"]))
        kor(ek, "KEŞİF/kayıt·hücre satırdan küçük", f"{sezon}: hücre ≤ satır (hücre × hafta)",
            k["hucre"] <= k["satir"])
        kor(ek, "KEŞİF/kayıt·option ve mağaza hücreden küçük",
            f"{sezon}: option ve mağaza sayısı hücre sayısını aşmaz",
            k["option"] <= k["hucre"] and k["magaza"] <= k["hucre"])
    tablo(bas, sat)

    alt("alt kategori kırılımı (kayıt tablosu)")
    bas = ["sezon", "alt kategori", "satır", "satır payı", "stoklu gün", "stoklu gün payı",
           "düzeltilmiş satış"]
    sat = []
    for sezon in v.sezonlar:
        k = a["sezonlar"][sezon]["kayit"]
        paylar = []
        for ad, x in sorted(k["alt"].items()):
            p = bolum(x["satir"], k["satir"])
            paylar.append(p)
            sat.append([sezon, ad, s(int(x["satir"])), y(p), s(x["stoklu_gun"]),
                        y(bolum(x["stoklu_gun"], k["stoklu_gun"])), s(x["duzeltilmis_satis"])])
        kor(ek, "KEŞİF/kayıt·satır payları toplamı", f"{sezon}: Σ alt satır payı = 1",
            yakin(sum(paylar), 1.0, rtol=1e-6))
    tablo(bas, sat)

    alt("kardeş stoksuzluğu maruziyeti")
    print("  Kardeş = **aynı mağazada**, aynı alt kategori ve aynı fiyat segmentindeki öbür option'lar "
          "(`maruziyet.kardes_kumesi`; ikame mağaza içinde olduğu için küme mağazayı da ayırır). "
          "Maruziyet: kardeşin taban penceresindeki stoklu gün hızıyla ağırlıklı stoksuz gün payı "
          "(0–1; ölçülemeyen NaN). DEVAMLI kardeşler kümededir, ayrıca sayılır.")
    bas = ["sezon", "satır", "ölçülemeyen", "ölç.yen payı", "ortalama", "p10", "p50", "p90",
           "dilim kenarları", "kardeş ort.", "DEVAMLI ort.", "kardeşsiz satır"]
    sat = []
    for sezon in v.sezonlar:
        m = a["sezonlar"][sezon]["maruziyet"]
        kenar = " · ".join(oran3(x) for x in m["dilim_kenarlari"])
        sat.append([sezon, s(int(m["satir"])), s(int(m["olculemeyen"])), y(m["olculemeyen_payi"]),
                    oran3(m["ortalama"]), oran3(m["p10"]), oran3(m["p50"]), oran3(m["p90"]), kenar,
                    oran3(m["kardes_ortalama"]), oran3(m["devamli_ortalama"]),
                    s(int(m["kardessiz_satir"]))])
        kor(ek, "KEŞİF/maruziyet·satır kayıtla aynı", f"{sezon}: maruziyet satırı = kayıt satırı",
            m["satir"] == a["sezonlar"][sezon]["kayit"]["satir"])
        kor(ek, "KEŞİF/maruziyet·ölçülemeyen payı basılan değerlerden",
            f"{sezon}: ölçülemeyen payı = ölçülemeyen ÷ satır",
            yakin(m["olculemeyen_payi"], m["olculemeyen"] / m["satir"]))
        kor(ek, "KEŞİF/maruziyet·yüzdelikler sıralı", f"{sezon}: p10 ≤ p50 ≤ p90",
            m["p10"] <= m["p50"] <= m["p90"])
        kor(ek, "KEŞİF/maruziyet·dilim kenarları artan", f"{sezon}: dilim kenarları artan",
            list(m["dilim_kenarlari"]) == sorted(m["dilim_kenarlari"]))
        kor(ek, "KEŞİF/maruziyet·aralık", f"{sezon}: 0 ≤ ortalama ≤ 1 ve p90 ≤ 1",
            0.0 <= m["ortalama"] <= 1.0 and m["p90"] <= 1.0)
        kor(ek, "KEŞİF/maruziyet·DEVAMLI kardeşin alt kümesi",
            f"{sezon}: DEVAMLI kardeş ortalaması ≤ kardeş ortalaması",
            m["devamli_ortalama"] <= m["kardes_ortalama"])
        kor(ek, "KEŞİF/maruziyet·dilim sayısı", f"{sezon}: dilim kenarı sayısı = dilim − 1",
            len(m["dilim_kenarlari"]) == sabitler.MARUZIYET_DILIM - 1)
        kor(ek, "KEŞİF/maruziyet·kardeşsiz satır satırın altında",
            f"{sezon}: kardeşi olmayan satır sayısı toplam satırı aşmaz",
            0 <= m["kardessiz_satir"] <= m["satir"])
    tablo(bas, sat)

    alt("maruziyet dilimlerinin satırları (E2a en düşük dilimi kullanır)")
    bas = ["sezon"] + [f"dilim {s(i)}" for i in range(sabitler.MARUZIYET_DILIM)] + ["ölçülemeyen (−1)",
                                                                                   "toplam"]
    sat = []
    for sezon in v.sezonlar:
        m = a["sezonlar"][sezon]["maruziyet"]
        d = m["dilim_satirlari"]
        hucreler = [int(d[str(i)]) for i in range(sabitler.MARUZIYET_DILIM)]
        sat.append([sezon] + [s(x) for x in hucreler] + [s(int(d["-1"])), s(sum(d.values()))])
        kor(ek, "KEŞİF/maruziyet·dilim satırları toplamı", f"{sezon}: Σ dilim satırı = maruziyet satırı",
            sum(int(x) for x in d.values()) == m["satir"])
        kor(ek, "KEŞİF/maruziyet·ölçülemeyen dilim −1", f"{sezon}: dilim −1 = ölçülemeyen",
            int(d["-1"]) == m["olculemeyen"])
    tablo(bas, sat)

    alt("ızgaranın gördüğü kayıt (bütün yollar; `oyun.json` eğri girdisi)")
    bas = ["yol", "sezon", "kayıt satırı", "hücre", "ham satır", "maruziyet ort.", "ölçülemeyen payı"]
    sat = []
    for yol in v.yollar:
        for sezon in v.sezonlar:
            g = AYR(v, yol, sezon)["girdi"]
            if g is None:
                raise Eksik(f"eğri girdisi yok: yol {yol} {sezon} (doğruluk ızgarası önbellekten koştu)")
            sat.append([s(int(yol)), sezon, s(int(g["kayit_satiri"])), s(int(g["hucre"])),
                        s(int(g["ham_satiri"])), oran3(g["maruziyet_ortalama"]),
                        y(g["maruziyet_nan_payi"])])
            if int(yol) == a["yol"]:
                k = a["sezonlar"][sezon]
                kor(ek, "KEŞİF/çapraz·kayıt satırı", f"{sezon}: analiz.json = oyun.json kayıt satırı",
                    k["kayit"]["satir"] == g["kayit_satiri"])
                kor(ek, "KEŞİF/çapraz·hücre", f"{sezon}: analiz.json = oyun.json hücre sayısı",
                    k["kayit"]["hucre"] == g["hucre"])
                kor(ek, "KEŞİF/çapraz·ham satırı", f"{sezon}: analiz.json = oyun.json ham satırı",
                    k["ham"]["satir"] == g["ham_satiri"])
                kor(ek, "KEŞİF/çapraz·maruziyet ortalaması",
                    f"{sezon}: analiz.json = oyun.json maruziyet ortalaması",
                    yakin(k["maruziyet"]["ortalama"], g["maruziyet_ortalama"], rtol=1e-6))
                kor(ek, "KEŞİF/çapraz·öğrenilen kimliği",
                    f"{sezon}: analiz.json = oyun.json `Ogrenilen` içerik kimliği",
                    k["ogrenilen"] == g["ogrenilen"])
                kor(ek, "KEŞİF/çapraz·ölçülemeyen payı",
                    f"{sezon}: analiz.json = oyun.json ölçülemeyen payı",
                    yakin(k["maruziyet"]["olculemeyen_payi"], g["maruziyet_nan_payi"], rtol=1e-6))
    tablo(bas, sat)

    alt("gizli gerçeğin ölçüm kapsamı (hakem; ölçümden düşen hücre-gün)")
    bas = ["yol", "sezon", "ölçülen hücre-gün", "düşen", "kapalı mağaza", "lansman öncesi", "düşen payı"]
    sat = []
    for yol in v.yollar:
        for sezon in v.sezonlar:
            h = AYR(v, yol, sezon)["hakem_bilgi"]
            pay = bolum(h["dusen_hucre_gun"], h["olculen_hucre_gun"])
            sat.append([s(int(yol)), sezon, s(int(h["olculen_hucre_gun"])), s(int(h["dusen_hucre_gun"])),
                        s(int(h["kapali_hucre_gun"])), s(int(h["lansman_oncesi_hucre_gun"])), y(pay)])
            kor(ek, "KEŞİF/hakem·düşen hücre-gün toplamı",
                f"yol {yol} {sezon}: düşen = kapalı mağaza + lansman öncesi",
                h["dusen_hucre_gun"] == h["kapali_hucre_gun"] + h["lansman_oncesi_hucre_gun"])
            kor(ek, "KEŞİF/hakem·ölçülen düşenden büyük", f"yol {yol} {sezon}: ölçülen > düşen",
                h["olculen_hucre_gun"] > h["dusen_hucre_gun"])
            kor(ek, "KEŞİF/hakem·sezon etiketi", f"yol {yol} {sezon}: hakem kaydı bu sezonun",
                h["sezon"] == sezon)
    tablo(bas, sat)

    alt("evre ÷ pencere kuralının gördüğü talep (λ0 payı)")
    print("  Kural tanı notunun AW24 karar gününden türetildi ve SS25'e **ölçülmeden** uygulandı; "
          "aşağıdaki paylar onu ölçer. \"boş pencere\" penceresinde hiç talebi olmayan grup sayısıdır "
          "(o grup havuz oranına girmez). Dikkat: bu grup **sayısı**dır; havuz oranı λ0 ağırlıklı "
          "olduğu için dışlanan grupların ağırlık payı daha küçük ya da daha büyük olabilir ve kayıt "
          "o payı taşımıyor.")
    bas = ["yol", "sezon", "grup", "λ0", "pencere payı", "evre 1 payı", "evre 2 payı", "üç payın toplamı",
           "boş pencere", "en geç hafta"]
    sat = []
    for yol in v.yollar:
        for sezon in v.sezonlar:
            p = AYR(v, yol, sezon)["pencere_agirligi"]
            toplam_pay = yuv(p["pencere_payi"], 4) + yuv(p["evre1_payi"], 4) + yuv(p["evre2_payi"], 4)
            sat.append([s(int(yol)), sezon, s(int(p["grup_sayisi"])), s(p["lam0"]),
                        y(p["pencere_payi"]), y(p["evre1_payi"]), y(p["evre2_payi"]), y(toplam_pay),
                        s(int(p["bos_pencere"])), s(int(p["son_hafta_maks"]))])
            kor(ek, "KEŞİF/pencere·payların toplamı 1'den küçük",
                f"yol {yol} {sezon}: pencere + evre 1 + evre 2 payı ≤ 1", toplam_pay <= 1.0)
            kor(ek, "KEŞİF/pencere·λ0 doğruluk satırıyla aynı",
                f"yol {yol} {sezon}: pencere λ0 = doğruluk satırının λ0'ı",
                yakin(p["lam0"], SAT(v, yol, sezon, "E1")["lam0"], rtol=1e-9))
            # Boş pencereli grup havuz oranına girmez: sayısı basılır, payı maddi olursa rapor düşer
            # (sıfır olmasını şart koşmak tanısal bir sayı için fazla katı olurdu). Sınır **grup**
            # payıdır, havuzdan düşen λ0 payı değil: `pencere_agirligi` grup sayar, dışlanan grupların
            # ağırlığını taşımıyor (onu basmak `olcutler`e dokunmayı gerektirirdi).
            bos_pay = bolum(p["bos_pencere"], p["grup_sayisi"])
            kor(ek, "KEŞİF/pencere·boş pencere payı maddi değil",
                f"yol {yol} {sezon}: penceresinde talebi olmayan **grup** payı {y(bos_pay)} < %5; "
                "bu bir grup payı, havuz oranından düşen λ0 payı DEĞİL (kayıt o payı taşımıyor)",
                bos_pay is not None and bos_pay < 0.05)
            kor(ek, "KEŞİF/pencere·grup sayısı", f"yol {yol} {sezon}: ölçülen grup var",
                int(p["grup_sayisi"]) > 0)
    tablo(bas, sat)


# ---------------------------------------------------------------------------
# DOĞRULUK
# ---------------------------------------------------------------------------

# Ölçüt → (etiket, yönü: True = küçük iyi)
OLCUT_SUTUNLARI = (("wape", "WAPE", True), ("simetrik_wape", "simetrik WAPE", True))


def _olcut_satiri(r: dict) -> list[str]:
    return [oran3(r["wape"]), oran3(r["simetrik_wape"]), oran3(r["yanlilik_evre1"]),
            oran3(r["yanlilik_evre2"]), oran3(r["kuyruk_ort_mutlak"]), oran3(r["kuyruk_medyan"]),
            s(int(r["kuyruk_n"])), oran3(r["kapsam"])]


# "Ölçüt başına en iyi kol"un **tek** doğruluk kaynağı: (alan, etiket, 1'e uzaklıkla mı).
# `dogruluk_bolumu` tabloyu, `_en_iyi_kollar` SINIRLAR'ın maddesini bundan kuruyor; cümledeki
# etiketler de buradan geldiği için sıra değişse bile etiket–kol eşleşmesi kaymaz (tur 2 bulgu 2).
#  (alan, **düz** etiket, en iyisi 1'e uzaklıkla mı seçilir). Etiket düz: "1'e en yakın" bir **seçim
#  kuralıdır** ve yalnız seçim tablosunun başlığına eklenir (`_secim_etiketi`). `yol medyanı` tablosu
#  seçim yapmıyor, düz bir medyan basıyor; o başlıkta "1'e en yakın" medyanı "1'e uzaklıkların
#  medyanı" diye okutuyordu (tur 5 devri).
EN_IYI_KRITERLERI = (("wape", "WAPE", False), ("simetrik_wape", "simetrik WAPE", False),
                     ("yanlilik_evre2", "evre 2 yanlılığı", True),
                     ("kuyruk_ort_mutlak", "kuyruk ort |c÷t−1|", False))


def _secim_etiketi(etiket: str, uzaklik: bool) -> str:
    """Seçim tablosunun ölçüt etiketi: 1'e uzaklıkla seçilen ölçütte seçim kuralı da yazılır."""
    return f"{etiket} (1'e en yakın)" if uzaklik else etiket

OLCUT_BASLIKLARI = ["WAPE", "simetrik WAPE", "evre 1 yanlılığı", "evre 2 yanlılığı",
                    "kuyruk ort |c÷t−1|", "kuyruk medyan", "kuyruk n", "kapsam"]


def _satir_korunumlari(v: Veri, ek: list, yol: int, sezon: str, kol: str) -> None:
    """Bir doğruluk satırının kendi içinde tutarlılığı (her satırda koşar: bir tür, çok örnek)."""
    r = SAT(v, yol, sezon, kol)
    etiket = f"yol {yol} {sezon} {kol}"
    kor(ek, "DOĞRULUK/satır·kapsam tam", f"{etiket}: ölçülen ağırlık payı = 1",
        yakin(r["kapsam"], 1.0, rtol=1e-9))
    kor(ek, "DOĞRULUK/satır·evre 1 yanlılığı basılan değerlerden",
        f"{etiket}: evre 1 yanlılığı = basılan tahmin ÷ basılan gerçek (yuvarlama bandı içinde)",
        oran_tutuyor(r["yanlilik_evre1"], r["evre1_tahmin"], r["evre1_gercek"]))
    kor(ek, "DOĞRULUK/satır·evre 2 yanlılığı basılan değerlerden",
        f"{etiket}: evre 2 yanlılığı = basılan tahmin ÷ basılan gerçek (yuvarlama bandı içinde)",
        oran_tutuyor(r["yanlilik_evre2"], r["evre2_tahmin"], r["evre2_gercek"]))
    kor(ek, "DOĞRULUK/satır·ölçütler negatif değil", f"{etiket}: WAPE ve simetrik WAPE ≥ 0",
        r["wape"] >= 0 and r["simetrik_wape"] >= 0)
    kor(ek, "DOĞRULUK/satır·eğri boyu sıralı",
        f"{etiket}: en kısa ≤ medyan ≤ en uzun eğri son haftası",
        r["son_hafta_min"] <= r["son_hafta_medyan"] <= r["son_hafta_maks"])
    kor(ek, "DOĞRULUK/satır·eğri grubu var", f"{etiket}: eğri grup sayısı > 0",
        int(r["egri_grup_sayisi"]) > 0)
    kor(ek, "DOĞRULUK/satır·süpürme etiketi", f"{etiket}: `uret` adı ve seçenekleri kol etiketiyle uyumlu",
        (r["uret"], r["dilim_sayisi"], r["esik"]) == (
            (lambda c: (c[0], c[1].get("dilim_sayisi"), c[1].get("esik")))(oyun.kol_coz(kol))))


def _kol_kirilim_korunumlari(v: Veri, ek: list, yol: int, sezon: str, kol: str) -> None:
    k = KOL(v, yol, sezon, kol)
    etiket = f"yol {yol} {sezon} {kol}"
    alt_ = k["alt"]
    kor(ek, "DOĞRULUK/kırılım·alt λ0 toplamı", f"{etiket}: Σ alt kategori λ0 = kümenin λ0'ı",
        yakin(sum(x["lam0"] for x in alt_.values()), k["lam0"], rtol=1e-9))
    kor(ek, "DOĞRULUK/kırılım·alt ağırlık toplamı", f"{etiket}: Σ alt kategori ağırlığı = 1",
        yakin(sum(x["agirlik"] for x in alt_.values()), 1.0, rtol=1e-9))
    kor(ek, "DOĞRULUK/kırılım·alt ağırlık pozitif", f"{etiket}: her alt kategorinin ağırlığı > 0",
        all(x["agirlik"] > 0 for x in alt_.values()))
    kor(ek, "DOĞRULUK/kırılım·WAPE ağırlıklı ortalama",
        f"{etiket}: toplu WAPE = Σ ağırlık × alt WAPE (kapsam 1 olduğu için tam)",
        yakin(sum(x["agirlik"] * x["wape"] for x in alt_.values()), k["wape"], rtol=1e-9))
    kor(ek, "DOĞRULUK/kırılım·simetrik WAPE ağırlıklı ortalama",
        f"{etiket}: toplu simetrik WAPE = Σ ağırlık × alt simetrik WAPE",
        yakin(sum(x["agirlik"] * x["simetrik_wape"] for x in alt_.values()), k["simetrik_wape"],
              rtol=1e-9))
    kor(ek, "DOĞRULUK/kırılım·haftalık ağırlık payı toplamı", f"{etiket}: Σ haftalık ağırlık payı = 1",
        yakin(sum(x["agirlik_payi"] for x in k["haftalik"].values()), 1.0, rtol=1e-9))
    kuy = k["kuyruk"]
    gec = {h: x for h, x in k["haftalik"].items() if int(h) >= int(kuy["baslangic"])}
    kor(ek, "DOĞRULUK/kırılım·kuyruk ağırlık payı", f"{etiket}: kuyruk payı = Σ geç hafta payı",
        yakin(kuy.get("agirlik_payi"), sum(x["agirlik_payi"] for x in gec.values()), rtol=1e-9))
    kor(ek, "DOĞRULUK/kırılım·kuyruk n", f"{etiket}: kuyruk n = Σ geç hafta n",
        int(kuy["n"]) == sum(int(x["n"]) for x in gec.values()))
    kor(ek, "DOĞRULUK/kırılım·kuyruk başlangıcı", f"{etiket}: kuyruk haftası sabitle aynı",
        int(kuy["baslangic"]) == olcutler.KUYRUK_HAFTASI)
    kor(ek, "DOĞRULUK/kırılım·satır kırılımla aynı", f"{etiket}: satırın WAPE'si kırılımın WAPE'si",
        yakin(SAT(v, yol, sezon, kol)["wape"], k["wape"]))
    kor(ek, "DOĞRULUK/kırılım·evre yanlılığı kırılımla aynı",
        f"{etiket}: satırın evre 2 yanlılığı kırılımın `egilim_yanliligi`'ı",
        yakin(SAT(v, yol, sezon, kol)["yanlilik_evre2"], k["egilim_yanliligi"]["evre2"]))


def _en_iyi(v: Veri, yol: int, sezon: str, kollar, alan: str,
            birden_uzaklik: bool = False) -> tuple[list[str], float]:
    """Basılan değerler arasında en iyi kol(lar). Hata ölçütleri (WAPE, kuyruk) "küçük iyi";
    **yanlılık** 1'e yakın iyi (`birden_uzaklik`): en küçük yanlılık eksik tahmin eden kolu
    ödüllendirirdi (E0'ın evre 2 yanlılığı 1'in çok altında ve bu bir başarı değil).

    **Basılan hanede eşit olanlar ayrılmaz** ve hepsi döner. Ham değere göre sıralamak, basılan
    sayılardan okunamayan bir sıra kurardı: ölçülen AW24 WAPE'inde E2a 0,233908 ve E2b 0,234169,
    ikisi de **0,234** basılıyor — "E2a'nın WAPE'i en düşük" cümlesi raporun kendi tablosundan
    doğrulanamaz. Ölçüt iki kolu ayırmıyorsa rapor da ayırmaz."""
    çiftler = [(kol, yuv(SAT(v, yol, sezon, kol)[alan], 3)) for kol in kollar]
    # Ölçü de basılan hanede: `abs(0,9 − 1)` ile `abs(1,1 − 1)` kayan noktada son bitlerde ayrışır,
    # oysa ikisi de 0,100 basılır ve 1'e eşit uzaklıktadır
    olcu = (lambda d: yuv(abs(d - 1.0), 3)) if birden_uzaklik else (lambda d: d)
    en = min(olcu(d) for _k, d in çiftler)
    esit = [(kol, d) for kol, d in çiftler if olcu(d) == en]
    # Değerler de liste: 1'e eşit uzaklıkta iki **farklı** değer olabilir (0,900 ve 1,100). Tek değer
    # basmak, ana tabloda öbür kolun başka bir sayı gösterdiği bir hücre üretirdi (tur 4).
    return [kol for kol, _d in esit], [d for _k, d in esit]


def okuma_cumlesi(secim: list[tuple[str, str]]) -> str:
    """Bir hücrenin okuma cümlesi. `secim`: `(ölçüt etiketi, en iyi kol)` çiftleri,
    `EN_IYI_KRITERLERI` sırasında. **Sabit metin değil:** dört ölçütün en iyisi aynı kolsa rapor bunu
    söyler, ayrıysa sıralamanın ölçüte göre değiştiğini söyler. İkisinde de tek bir üstünlük satırı
    kurulmaz.

    Etiketler çiftin **içinden** geliyor, konumdan değil: `EN_IYI_KRITERLERI`'nin sırası değişse bile
    "WAPE → …" yanlış kola bağlanamaz (tur 2 bulgu 2).

    Neden türetiliyor: "sıralama ölçüte göre değişiyor" bugünkü ölçüm için doğru ama bir **bulgu**;
    sayılardan bağımsız basılırsa düşemeyen bir korunumla aynı kusur olur (K-A)."""
    kollar = [k for _e, k in secim]
    govde = ("Ölçüt başına en iyi kol: "
             + " · ".join(f"{etiket} → {kol}" for etiket, kol in secim) + ". ")
    # Eşitlik ("E2a = E2b") hemfikirlik DEĞİL: o ölçüt iki kolu ayırmıyor
    if len(set(kollar)) == 1 and " = " not in kollar[0]:
        return govde + (f"Bu hücrede dört ölçütün en iyisi de aynı kol ({kollar[0]}): ölçütler burada "
                        "aynı sıraya koyuyor. Rapor yine tek bir üstünlük satırı kurmuyor — sıra "
                        "ölçüte göre değişebilir ve öbür hücrelerde değişiyor olabilir; sütunlar "
                        "birlikte okunur.")
    return govde + ("Sıralama ölçüte göre değişiyor, bu yüzden raporda tek bir sıra kurulmuyor; "
                    "sütunlar birlikte okunur.")


def dogruluk_bolumu(v: Veri, ek: list) -> None:
    d = D(v)
    print(f"Doğruluk ızgarası: {s(len(d['yollar']))} yol × {s(len(d['sezonlar']))} sezon × "
          f"{s(len(d['kollar']))} kol = {s(len(d['satirlar']))} satır; dalgalar **toplanarak** (F3), "
          "ölçüm birimi (alt kategori × dalga) grubu, ağırlık gizli gerçeğin λ0'ı.")
    print("  WAPE = Σ w·|c÷t − 1| ÷ Σ w (asimetrik: fazla tahmin sınırsız, eksik tahmin en çok 1), "
          "simetrik WAPE = Σ w·|log(c÷t)| ÷ Σ w (k kat fazla ve k kat eksik eşit). "
          "İki sütun **birlikte** okunur; tek ölçütle kol sıralaması kurulmaz.")
    kor(ek, "DOĞRULUK/ızgara·satır sayısı", "satır sayısı = yol × sezon × kol",
        len(d["satirlar"]) == len(d["yollar"]) * len(d["sezonlar"]) * len(d["kollar"]))
    kor(ek, "DOĞRULUK/ızgara·satır kümesi tekil", "her (yol, sezon, kol) bir kez",
        len({(r["yol"], r["sezon"], r["kol"]) for r in d["satirlar"]}) == len(d["satirlar"]))
    kor(ek, "DOĞRULUK/ızgara·kol kümesi", "ızgaranın kolları `oyun.DOGRULUK_KOLLARI`",
        tuple(d["kollar"]) == tuple(oyun.DOGRULUK_KOLLARI))
    kor(ek, "DOĞRULUK/ızgara·yol kümesi", "ızgaranın yolları `sabitler.YOLLAR`",
        tuple(d["yollar"]) == tuple(int(x) for x in sabitler.YOLLAR))
    kor(ek, "DOĞRULUK/ızgara·sezon kümesi", "ızgaranın sezonları test sezonları",
        tuple(d["sezonlar"]) == tuple(SEZONLAR))
    kor(ek, "DOĞRULUK/ızgara·ölçek", "doğruluk bloğu raporun ölçeğinde", d["olcek"] == v.olcek)

    for sezon in v.sezonlar:
        alt(f"kol × ölçüt — {SEZON_ADLARI[sezon]}, yol {s(ANA_YOL)} (dalga toplanarak)")
        sat = []
        for kol in KOLLAR:
            r = SAT(v, ANA_YOL, sezon, kol)
            sat.append([kol, KOL_ACIKLAMALARI[kol]] + _olcut_satiri(r))
        tablo(["kol", "ne yapıyor"] + OLCUT_BASLIKLARI, sat)

        alt(f"ölçüt başına en iyi kol — {SEZON_ADLARI[sezon]}, yol {s(ANA_YOL)}")
        iyiler = []
        for alan, etiket, uzaklik in EN_IYI_KRITERLERI:
            kol, deg = _en_iyi(v, ANA_YOL, sezon, [k for k in KOLLAR if k != "E3"], alan, uzaklik)
            iyiler.append([_secim_etiketi(etiket, uzaklik), " = ".join(kol),
                           " = ".join(oran3(x) for x in deg)])
        tablo(["ölçüt", "en iyi kol (E3 hariç)", "değer"], iyiler)
        if any(" = " in x[1] for x in iyiler):
            print("  Eşit işaretli hücreler (`=`) basılan hanede **ayırt edilmiyor**: o ölçüt o iki "
                  "kolu ayırmıyor, rapor da ayırmaz. Değer sütunu her kolun kendi değerini verir; "
                  "yanlılıkta iki değer 1'e **eşit uzaklıkta** olduğu için eşittir (ör. 0,900 = "
                  "1,100), değerleri aynı olduğu için değil.")
        print("  " + okuma_cumlesi([(etiket, kol) for etiket, kol, _d in iyiler]))

    alt("kahin (E3) hatasızlığı")
    sat = []
    for yol in v.yollar:
        for sezon in v.sezonlar:
            r = SAT(v, yol, sezon, "E3")
            sat.append([s(int(yol)), sezon, oran3(r["wape"]), oran3(r["simetrik_wape"]),
                        oran3(r["yanlilik_evre1"]), oran3(r["yanlilik_evre2"])])
            etiket = f"yol {yol} {sezon}"
            kor(ek, "DOĞRULUK/kahin·WAPE sıfır", f"{etiket}: E3 WAPE = 0 ve simetrik WAPE = 0",
                yuv(r["wape"], 3) == 0.0 and yuv(r["simetrik_wape"], 3) == 0.0)
            kor(ek, "DOĞRULUK/kahin·yanlılık bir", f"{etiket}: E3 evre yanlılıkları = 1",
                yuv(r["yanlilik_evre1"], 3) == 1.0 and yuv(r["yanlilik_evre2"], 3) == 1.0)
            kor(ek, "DOĞRULUK/kahin·tahmin gerçeğe eşit", f"{etiket}: E3 tahmini = gerçek",
                yakin(r["evre1_tahmin"], r["evre1_gercek"], rtol=1e-9)
                and yakin(r["evre2_tahmin"], r["evre2_gercek"], rtol=1e-9))
    tablo(["yol", "sezon", "WAPE", "simetrik WAPE", "evre 1 yanlılığı", "evre 2 yanlılığı"], sat)

    alt("gerçeğin evre ÷ pencere oranı kollardan bağımsız (aynı hücrede bütün kollarda aynı)")
    print("  Tablo paylaşılan değeri basıyor; kolların kendi gerçek oranları **basılmıyor**, çünkü "
          f"hepsi aynı. \"Bütün kollarda aynı\" iddiası bu yüzden bir korunumla sınanıyor "
          f"(`DOĞRULUK/gerçek·kollar arası aynı`, {s(len(v.yollar) * len(v.sezonlar) * (len(D(v)['kollar']) - 1))} "
          "örnek) — okuyucu bunu raporun satırlarından değil o korunumdan alır.")
    sat = []
    for sezon in v.sezonlar:
        r = SAT(v, ANA_YOL, sezon, "E1")
        sat.append([sezon, oran3(r["evre1_gercek"]), oran3(r["evre2_gercek"]), s(r["lam0"])])
        for yol in v.yollar:
            taban = SAT(v, yol, sezon, KOLLAR[0])
            # Taban kolun kendisi döngüde DEĞİL: kendisiyle karşılaştırma kurgu gereği tutar
            for kol in [a for a in d["kollar"] if a != KOLLAR[0]]:
                o = SAT(v, yol, sezon, kol)
                kor(ek, "DOĞRULUK/gerçek·kollar arası aynı",
                    f"yol {yol} {sezon} {kol}: gerçek evre oranları {KOLLAR[0]}'ınkiyle aynı",
                    yakin(o["evre1_gercek"], taban["evre1_gercek"], rtol=1e-9)
                    and yakin(o["evre2_gercek"], taban["evre2_gercek"], rtol=1e-9))
                kor(ek, "DOĞRULUK/gerçek·λ0 kollar arası aynı",
                    f"yol {yol} {sezon} {kol}: λ0 {KOLLAR[0]}'ınkiyle aynı",
                    yakin(o["lam0"], taban["lam0"], rtol=1e-9))
    tablo(["sezon", "gerçek evre 1 ÷ pencere", "gerçek evre 2 ÷ pencere", "λ0"], sat)

    alt("E1'e göre fark (basılan iki değerden; yol 0)")
    bas = ["sezon", "kol", "WAPE farkı", "simetrik WAPE farkı", "evre 2 yanlılığı farkı",
           "kuyruk farkı"]
    sat = []
    for sezon in v.sezonlar:
        e1 = SAT(v, ANA_YOL, sezon, "E1")
        for kol in ("E0", "E2a", "E2b", "E3"):
            o = SAT(v, ANA_YOL, sezon, kol)
            farklar = [fark(e1[a], o[a], 3) for a in ("wape", "simetrik_wape", "yanlilik_evre2",
                                                      "kuyruk_ort_mutlak")]
            sat.append([sezon, f"{kol} − E1"] + [isaretli(x, 3) for x in farklar])
    tablo(bas, sat)

    for sezon in v.sezonlar:
        alt(f"kol × alt kategori — {SEZON_ADLARI[sezon]}, yol {s(ANA_YOL)} (dalga toplanarak)")
        altlar = sorted(KOL(v, ANA_YOL, sezon, "E1")["alt"])
        bas = ["alt kategori", "λ0 ağırlığı"] + [f"{k} WAPE | sim." for k in KOLLAR]
        sat = []
        for ad in altlar:
            satir = [ad, y(KOL(v, ANA_YOL, sezon, "E1")["alt"][ad]["agirlik"])]
            for kol in KOLLAR:
                x = KOL(v, ANA_YOL, sezon, kol)["alt"][ad]
                satir.append(f"{oran3(x['wape'])} | {oran3(x['simetrik_wape'])}")
            sat.append(satir)
        tablo(bas, sat)
        kor(ek, "DOĞRULUK/kırılım·alt kategori kümesi kollar arası aynı",
            f"{sezon}: bütün kollarda aynı alt kategori kümesi",
            all(sorted(KOL(v, ANA_YOL, sezon, k)["alt"]) == altlar for k in d["kollar"]))
        a = _analiz(v)
        kor(ek, "DOĞRULUK/kırılım·alt kategori sayısı analizle aynı",
            f"{sezon}: ölçülen alt kategori sayısı keşifteki kayıt tablosunun sayısı",
            len(altlar) == a["sezonlar"][sezon]["kayit"]["alt_kategori"])

        alt(f"evre 2 yanlılığı × alt kategori — {SEZON_ADLARI[sezon]}, yol {s(ANA_YOL)}")
        sat = []
        for ad in altlar:
            satir = [ad]
            for kol in KOLLAR:
                x = KOL(v, ANA_YOL, sezon, kol)["alt"][ad]
                satir.append(oran3(x["egilim_yanliligi"]["evre2"]))
                kor(ek, "DOĞRULUK/kırılım·alt evre 2 yanlılığı basılan değerlerden",
                    f"{sezon} {kol} {ad}: evre 2 yanlılığı = basılan tahmin ÷ basılan gerçek",
                    oran_tutuyor(x["egilim_yanliligi"]["evre2"], x["evre2_pencere"]["tahmin"],
                                 x["evre2_pencere"]["gercek"]))
            sat.append(satir)
        tablo(["alt kategori"] + list(KOLLAR), sat)

    # Beş yolun değeri de basılır: başlık "basılan yol değerlerinden" diyorsa o değerler raporda
    # olmalı (tur 5, okuyucu maddesi 2). Ölçüt başına bir tablo; 20 sütunluk tek tablo okunmazdı.
    for alan, etiket, _uzaklik in EN_IYI_KRITERLERI:
        alt(f"yol medyanı — {etiket} (medyan basılan beş yol değerinden)")
        bas = ["sezon", "kol"] + [f"yol {s(int(p))}" for p in v.yollar] + ["yol medyanı"]
        sat = []
        for sezon in v.sezonlar:
            for kol in KOLLAR:
                degerler = [SAT(v, p, sezon, kol)[alan] for p in v.yollar]
                sat.append([sezon, kol] + [oran3(x) for x in degerler]
                           + [oran3(medyan(degerler, 3))])
        tablo(bas, sat)

    alt("ablasyon (R1: bırakılan iki regresyon biçimi, ayrı kol olarak) ve E2a süpürmesi "
        "(R3: varsayılan değişmez)")
    sat = []
    for sezon in v.sezonlar:
        for kol in (*ABLASYONLAR, *SWEEP):
            r = SAT(v, ANA_YOL, sezon, kol)
            sat.append([sezon, kol, s(r["dilim_sayisi"]) if r["dilim_sayisi"] else "—",
                        s(r["esik"]) if r["esik"] else "—", oran3(r["wape"]),
                        oran3(r["simetrik_wape"]), oran3(r["yanlilik_evre2"]),
                        isaretli(fark(SAT(v, ANA_YOL, sezon, "E1")["wape"], r["wape"], 3), 3)])
    tablo(["sezon", "kol", "dilim", "eşik", "WAPE", "simetrik WAPE", "evre 2 yanlılığı",
           "WAPE − E1"], sat)
    for sezon in v.sezonlar:
        kor(ek, "DOĞRULUK/süpürme·varsayılan hücre E2a ile aynı",
            f"{sezon}: E2a = E2a_d{s(sabitler.MARUZIYET_DILIM)}_e{s(sabitler.MARUZIYET_ESIGI)}",
            yakin(SAT(v, ANA_YOL, sezon, "E2a")["wape"],
                  SAT(v, ANA_YOL, sezon,
                      oyun.sweep_etiketi(sabitler.MARUZIYET_DILIM, sabitler.MARUZIYET_ESIGI))["wape"],
                  rtol=1e-12))
        kor(ek, "DOĞRULUK/süpürme·hücre kümesi",
            f"{sezon}: süpürmenin bütün hücreleri ızgarada ({', '.join(SWEEP)})",
            set(SWEEP) <= set(d["kollar"]) and set(ABLASYONLAR) <= set(d["kollar"]))

    for yol in v.yollar:
        for sezon in v.sezonlar:
            for kol in d["kollar"]:
                _satir_korunumlari(v, ek, yol, sezon, kol)
            for kol in KOLLAR:
                _kol_kirilim_korunumlari(v, ek, yol, sezon, kol)


# ---------------------------------------------------------------------------
# SAHNE
# ---------------------------------------------------------------------------

# Hücre özetinin haftalardan yeniden kurulmasında izinli yuvarlama pencereleri. Haftalık oranlar üç
# ondalığa basılı (her biri en çok yarım hane kayar), özetin kendi basımı bir yarım hane daha ekler:
# ortalama (düz ya da gün ağırlıklı) en çok 0,0005 + 0,0005 kayar.
ORAN_ORTALAMA_BANDI = 0.001
# Haftalık adetlerin toplamı ile basılan tam sayı adet arasındaki pencere: `bant(hafta sayısı, 1)`
# ile hesaplanır (her haftalık adet bir ondalığa basılı), artı toplamın tam sayıya basımı.
SAHNE_ADET_ONDALIK = 1
SAHNE_OLCU_BASLIKLARI = ["ölçü", "değer"]
# Sahnenin **bugünkü biçimine** bağlı korunumlar (tur 1 incelemesi I4): başka bir sahnede meşru
# olarak düşebilirler ve düştüklerinde `korunum()` patladığı için bütün rapor basılmaz. Sebep →
# (türler, sebebin açıklaması); liste **koddan** basılır, çünkü prozaya elle yazılan bir liste bir
# sonraki türle eskir.
SAHNE_KIRILGAN = {
    "evre 2'de tek bir stoksuz hafta": (
        ("SAHNE/hafta·evre 2 haftaları eksiksiz", "SAHNE/hafta·E1 oranı haftaların ortalaması"),
        "`hikaye._olc` yalnız açık haftaları serer, özetin `E1 oranı` ise bütün aralığın "
        "ortalamasıdır"),
    "ham değerlerle basılan hücrelerin ayrışması": (
        ("SAHNE/hafta·en fazla veren hafta", "SAHNE/hafta·üstte hafta sayısı basılan haftalardan"),
        "kayıt ham argmax ve ham işaret taşır, korunum aynı sonucu **basılan** hücrelerden kurar; "
        "bu sahnede çakışıyorlar"),
}
SAHNE_KIRILGAN_TURLERI = tuple(t for turler, _a in SAHNE_KIRILGAN.values() for t in turler)


def _sahne(v: Veri) -> dict:
    if v.sahne is None:
        raise Eksik(f"{hikaye.SAHNE_ADI} (python -m yasam_egrisi.hikaye)")
    return v.sahne


def _kapali(aralik) -> str:
    """Yarı açık `[bas, son)` hafta aralığını kapalı aralık olarak basar (`15–21`)."""
    return f"{s(int(aralik[0]))}–{s(int(aralik[1]) - 1)}"


def _uc_sozu(deger: float, ozet: dict, alan: str = "fazla") -> str:
    """Bir değerin kümedeki yeri, **ölçülerek**: niteleme koddan gelir, elle yazılmaz (basılan
    medyan ve uçlarla karşılaştırılır, üç ondalık oran / bir ondalık adet hanesinde).

    Uçta **beraberlik sayılır** (tur 1 incelemesi m1): ölçülen havuzda en büyük fazlaya eşit yedi
    hücre var, "kümenin en büyüğü" demek onu kesin bir maksimum gibi gösteriyordu. `sirala`nın
    adetle beraberlik bozması da tam bu yüzden duruyor."""
    ondalik = 3 if alan == "fazla" else SAHNE_ADET_ONDALIK
    d, medyan_, en_cok, en_az = (yuv(deger, ondalik), yuv(ozet[f"medyan_{alan}"], ondalik),
                                 yuv(ozet[f"en_cok_{alan}"], ondalik),
                                 yuv(ozet[f"en_az_{alan}"], ondalik))
    for sinir, n, soz in ((en_cok, ozet[f"en_cok_{alan}_hucre"], "en büyüğü"),
                          (en_az, ozet[f"en_az_{alan}_hucre"], "en küçüğü")):
        if (d >= sinir) if soz == "en büyüğü" else (d <= sinir):
            return (f"kümenin {soz}" if int(n) <= 1
                    else f"kümenin {soz}ne eşit ({s(int(n))} hücre)")
    return yon(d - medyan_, "medyanın üstünde", "medyanın altında", "medyanın kendisi")


def _yuzdelik_sozu(deger: float, yuzdelikler: dict) -> str:
    """Değerin basılan yüzdeliklere göre yeri (adlar basılan yüzdeliklerden türer)."""
    sirali = sorted(yuzdelikler.items(), key=lambda x: yuv(x[1], 3))
    ustunde = [ad for ad, p in sirali if yuv(deger, 3) >= yuv(p, 3)]
    if not ustunde:
        return f"{s(int(sirali[0][0]))}. yüzdeliğin altında"
    return f"{s(int(ustunde[-1]))}. yüzdeliğe eşit ya da onun üstünde"


def _olcek_sozu(yayilim, aday_farki) -> str:
    """Aday sıralamasının option içi yayılıma göre ölçeği, **ölçülerek** (C1'in açıklaması).

    Beş dal ve her dal ayrı bir sonuç söyler: sıralanacak çift yok; adaylar basılan hanede eşit;
    fark yayılımın içinde; yayılım basılan hanede sıfır; fark yayılımı aşıyor. Oran her zaman
    **büyük olanın küçüğe** bölümüdür
    (yeniden inceleme 1: eski cümle 0,009 ÷ 0,018'i "1 katı" diye basıyordu) ve sonuç cümlesi dalın
    kendisinden gelir — eski cümle `sıra option seçimidir`i iki dalda da basıyordu, yani ölçüm
    sonucu değiştirse bile sonuç aynı kalıyordu."""
    y = yuv(yayilim, 3)
    f = None if _yok(aday_farki) else yuv(aday_farki, 3)
    if f is None:
        return ("aday listesinde sıralanacak bir çift yok (tek satır), bu yüzden sıranın ölçeği "
                "ölçülmüyor")
    if f == 0:
        return (f"fark basılan hanede sıfır ({oran3(f)}): bu çiftin sırası `sirala`'nın eşitlik "
                "bozmasından (fazla beklenen adet) geliyor, yani sıra mağaza farkının **içinde** "
                "kalıyor — sıra option seçimidir, hücreyi `sirala` seçiyor")
    if f <= y:
        return (f"yayılım farkın {s(bolum(y, f, 3, 3), 0)} katı: listedeki sıra, aynı option'ın "
                "mağazaları arasındaki yayılımın **içinde** kalıyor — sıra option seçimidir, "
                "hücreyi `sirala` seçiyor")
    if y == 0:
        return ("option içi yayılım basılan hanede sıfır: bu sahnede sıra tamamen option farkından "
                "geliyor, mağaza farkı basılan hanede görünmüyor")
    return (f"fark yayılımın {s(bolum(f, y, 3, 3), 0)} katı: listedeki sıra option içi yayılımı "
            "**aşıyor** — bu sahnede adaylar arasındaki fark mağaza farkının üstünde")


def _lam0_sozu(sahne: dict) -> str:
    """λ0 satırlarından kurulan evre 2 ÷ pencere bölmesi ve basılan gerçek orandan ayrışması (I2).

    Basılan paydalardan biri sıfırsa bölme **kurulamaz**: o zaman onu söyler. Eski kod bir None
    koruması yazıp kullanmıyordu ve `None > bant` karşılaştırması `TypeError` atardı (yeniden
    inceleme 6)."""
    ortak = ("λ0 satırları sahnenin **büyüklüğünü** verir (adet hesabının girdisi), oranını değil: "
             "oranlar λ0'ın **eğilim** bileşeni (`lam0_egilim`) üstünden ölçülüyor, λ0 ise talebin "
             "kendisidir (karakter dahil). ")
    lam0_hiz = bolum(sahne["evre2_lam0"], sahne["evre2_gun"], 1, 0)
    pencere_hiz = bolum(sahne["pencere_lam0"], sahne["pencere_gun"], 1, 0)
    bolme = (f"({s(sahne['evre2_lam0'], 1)} ÷ {s(sahne['evre2_gun'])}) ÷ "
             f"({s(sahne['pencere_lam0'], 1)} ÷ {s(sahne['pencere_gun'])})")
    if _yok(lam0_hiz) or _yok(pencere_hiz) or not pencere_hiz:
        return (ortak + f"Bu sahnede o bölme — {bolme} — basılan değerlerden **kurulamıyor** "
                "(basılan bir payda sıfır), bu yüzden karşılaştırma yapılmıyor.")
    oran = yuv(lam0_hiz / pencere_hiz, 3)
    ayrisma = abs(oran - yuv(sahne["gercek_oran"], 3))
    return (ortak + f"Bu yüzden λ0 satırlarından kurulan evre 2 ÷ pencere bölmesi — {bolme} = "
            f"{oran3(oran)} — basılan gerçek oranı ({oran3(sahne['gercek_oran'])}) "
            + ("**vermez**" if ayrisma > ORAN_ORTALAMA_BANDI else "basım penceresi içinde verir")
            + f"; ölçülen ayrışma {s(ayrisma, 4)}, basım penceresi {s(ORAN_ORTALAMA_BANDI, 3)}.")


def _havuz_satiri(etiket: str, o: dict) -> list[str]:
    return [etiket, s(int(o["hucre"])), s(int(o["option"])), s(int(o["magaza"])),
            oran3(o["en_az_fazla"]), oran3(o["medyan_fazla"]), oran3(o["en_cok_fazla"]),
            s(o["medyan_adet"], SAHNE_ADET_ONDALIK)]


def _havuz_korunumlari(ek: list, etiket: str, o: dict) -> None:
    kor(ek, "SAHNE/konum·havuz aralıkları sıralı",
        f"{etiket}: en az ≤ medyan ≤ en çok (fazla ve adet)",
        o["en_az_fazla"] <= o["medyan_fazla"] <= o["en_cok_fazla"]
        and o["en_az_adet"] <= o["medyan_adet"] <= o["en_cok_adet"])
    # Ne sayıldığını çiviliyen iki yanlı sınır (tur 1 incelemesi m5): hücre yerine option sayan bir
    # ölçüm buradan düşer, dalga toplamı kimliği onu geçiriyordu.
    #
    # Sınırın dayanağı (yeniden inceleme 5; eski yorum "tanımdan gelir" diyordu ve `_sahne_satiri`'yı
    # gerekçe gösteriyordu — o işlev **yalnız sahnenin kendi hücresini** denetler, havuzun geri
    # kalanını değil). Gerçek dayanak: çizelgenin hücresi (option × mağaza × **dalga**) üçlüsüdür,
    # ama `dalga` `hakem`de option düzeyinde bir niteliktir (`opt["dalga"]`), yani bir option'ın
    # bütün hücreleri aynı dalgadadır ve (option, mağaza) çifti option içinde **tekildir**. Üst sınır
    # `hücre ≤ option × mağaza` buradan gelir; alt sınır `mağaza ≤ hücre` her mağazanın en az bir
    # hücresi olmasından. Option bloğunda bu yüzden sıkı çıkıyor (24 ≤ 24 ≤ 24): orada hücre başına
    # bir mağaza var.
    kor(ek, "SAHNE/konum·hücre sayımı option ile mağaza arasında",
        f"{etiket}: mağaza ≤ hücre ≤ option × mağaza "
        f"({s(int(o['magaza']))} ≤ {s(int(o['hucre']))} ≤ "
        f"{s(int(o['option']) * int(o['magaza']))})",
        int(o["magaza"]) <= int(o["hucre"]) <= int(o["option"]) * int(o["magaza"]))


def sahne_bolumu(v: Veri, ek: list) -> None:
    k = _sahne(v)
    sahne, adaylar, haftalar, konum = k["sahne"], k["adaylar"], k["haftalar"], k["konum"]
    havuz, dalgalar, opt = konum["havuz"], konum["dalgalar"], konum["option"]
    print("Hikâyenin tek hücresi (K10): bugünkü yöntemin eğrisi (E1) ile gizli gerçeğin eğilimi "
          "**aynı** option × mağaza hücresinde, evre 2'nin her haftasında yan yana. Kaynak "
          f"`cikti/{hikaye.SAHNE_ADI}`; onu `python -m yasam_egrisi.hikaye` yazar (rapor veri "
          "okumaz).")
    # Zorunlu korunumun ne yaptığı **ve ne yapmadığı** basılıyor (tur 1 incelemesi I1): kayıt
    # sahneyi iki kez okuyor ama tek kez türetiyor, yani o korunum yazan tarafa göre yapı gereği
    # uyuşur ve eski / elle düzenlenmiş bir kaydı yakalar. Ölçümün sürüklenmesini yakalayan şey
    # `veri` işaretli test; raporun okuyucusu hangi aracın neyi savunduğunu bilmek zorunda.
    print("Sahne `hikaye.sahne_adaylari`'nın **ilk** adayıdır. Bunu ne çiviliyor: kayıt sahneyi iki "
          "kez **okur** (aday listesinin başı ve aynı hücrenin çizelge satırı) ama **tek kez** "
          "türetir (`sirala`nın başı), bu yüzden bu bölümün o iki kopyayı karşılaştıran korunumu "
          "eski ya da elle düzenlenmiş bir kaydı yakalar — ölçümün sürüklenmesini değil. Ölçümün "
          "sürüklenmesini `tests/test_hikaye.py`'deki `test_sahne_kaydi_adaylarin_ilkini_tasiyor` "
          "yakalar: diskteki kaydı canlı yeniden hesaplar, **sözlük sözlük** karşılaştırır (bayt "
          "karşılaştırması değil) ve `sahne_adaylari`'nın ilk satırıyla alan alan eşler. O test "
          "`veri` işaretlidir: yalnız gerçek v4 verisi (`PERAKENDE_V4_DB`) ve `cikti/sahne.json` "
          "yerindeyken koşar, temiz bir kopyada **atlanır** — yani bu güvence her koşumda değil, "
          "ölçümün yapıldığı yerde çalışır. Kaydın bugünkü kodla yazıldığını `kod` özeti her "
          "koşumda zorlar (tutmazsa rapor basılmaz).")
    # Seçim gerekçesi (F4) DOĞRULUK'ta basılı iki tablodan **ölçülür**: ağırlığın ve yanlılığın en
    # büyüğü gerçekten bu alt kategoride mi. İddiayı ölçmeden basmak, raporun hesaplamadığı bir
    # cümle olurdu (bu planı beş tur ısıran kusur). "En büyük" bir maksimum iddiasıdır, kesin
    # üstünlük değil: eşitlikte de doğrudur.
    kirilim = KOL(v, ANA_YOL, k["sezon"], "E1")["alt"]
    agirlik = {ad: x["agirlik"] for ad, x in kirilim.items()}
    yanlilik = {ad: x["egilim_yanliligi"]["evre2"] for ad, x in kirilim.items()}
    secilen = k["alt_kategori"]
    print(f"Alt kategori {secilen} (F4): DOĞRULUK'ta {k['sezon']}'ün λ0 ağırlığı en büyük "
          f"({y(agirlik.get(secilen))}) ve E1'in evre 2 yanlılığı en büyük "
          f"({oran3(yanlilik.get(secilen))}) alt kategorisi — her iki sayı da orada basılı ve "
          "burada korunumla sınanıyor. Havuz sayıları (son iki blok) KEŞİF'te değil **burada**: "
          "KEŞİF yayımlanan veriyi ölçer ve gizli gerçeği okumaz, havuz ise sahnenin ölçüldüğü aynı "
          "malzemedir (gerçeğin eğilimi × E1 eğrisi); \"uç bir hücre mi seçtiniz\" sorusunun cevabı "
          "sahnenin yanında durur.")
    kor(ek, "SAHNE/kaynak·yol, sezon ve alt kategori",
        f"sahne kaydı yol {s(ANA_YOL)}, test sezonu ve `hikaye.ALT_KATEGORI`",
        int(k["yol"]) == ANA_YOL and k["sezon"] in SEZONLAR
        and k["alt_kategori"] == hikaye.ALT_KATEGORI and k["egri_kolu"] == "E1")
    kor(ek, "SAHNE/kaynak·en ağır ve en yanlı alt kategori",
        f"{k['sezon']}: {secilen} λ0 ağırlığında ve E1 evre 2 yanlılığında en büyük "
        f"({y(agirlik.get(secilen))} · {oran3(yanlilik.get(secilen))})",
        secilen in agirlik
        and all(yuv(agirlik[secilen], 6) >= yuv(x, 6) for x in agirlik.values())
        and all(yuv(yanlilik[secilen], 3) >= yuv(x, 3) for x in yanlilik.values()))

    alt("sahne: kimlik ve özet")
    print(f"  option {sahne['option_id']} «{sahne['ad']}» · mağaza {sahne['magaza_id']} "
          f"«{sahne['magaza_ad']}» · {k['sezon']} dalga {s(int(sahne['dalga']))} · "
          f"yol {s(int(k['yol']))}")
    print(f"  pencere hafta {_kapali(sahne['pencere_araligi'])} (karardan önceki "
          f"{s(olcutler.PENCERE_HAFTA)} hafta), evre 2 hafta {_kapali(sahne['evre2_araligi'])} "
          "(indirim dönemi); haftalar lansmandan sayılır.")
    tablo(SAHNE_OLCU_BASLIKLARI, [
        ["E1 oranı (evre 2 ÷ pencere)", oran3(sahne["e1_oran"])],
        ["gerçek oran (evre 2 ÷ pencere)", oran3(sahne["gercek_oran"])],
        ["fazla (E1 − gerçek)", oran3(sahne["fazla"])],
        ["fazla beklenen adet", s(int(sahne["fazla_beklenen_adet"]))],
        # Etiketler **sayım** olduğunu söylüyor (tur 1 incelemesi I3): iki satır yukarıda "pencere
        # hafta 7–10" basılı, yani çıplak "hafta 7" gerçek bir hafta numarası gibi okunuyordu ve
        # sayı denetimi onu yakalayamaz (7 ≤ 10, denetim 10'dan büyük tam sayıları sayıyor)
        ["E1'in gerçeğin üstünde kaldığı evre 2 haftası sayısı", s(int(sahne["ustte_hafta"]))],
        ["ölçülen evre 2 haftası sayısı", s(int(sahne["evre2_hafta"]))],
        [f"pencere λ0 toplamı ({s(sahne['pencere_gun'])} stoklu günde)",
         s(sahne["pencere_lam0"], 1)],
        [f"evre 2 λ0 toplamı ({s(sahne['evre2_gun'])} stoklu günde)",
         s(sahne["evre2_lam0"], 1)]])
    # Tur 1 incelemesi I2: λ0 satırları okuru `(evre 2 λ0 ÷ gün) ÷ (pencere λ0 ÷ gün)` bölmesine
    # davet ediyor (adet cümlesi λ0 ÷ gün'ü günlük hız olarak öğretiyor), ama o bölme basılan
    # `gerçek oran`ı **vermiyor**: oranlar λ0'ın eğilim bileşeni (`lam0_egilim`) üstünden ölçülüyor,
    # λ0 talebin büyüklüğüdür (karakter dahil). Rapor bölmeyi kendisi yapıp ayrışmayı basıyor.
    print("  " + _lam0_sozu(sahne))
    kor(ek, "SAHNE/sahne·aday listesinin başı",
        f"basılan sahne aday listesinin ilk satırı: {sahne['option_id']} × {sahne['magaza_id']}",
        bool(adaylar) and all(sahne[a] == adaylar[0][a] for a in
                              ("option_id", "ad", "magaza_id", "magaza_ad", "hafta", "e1_oran",
                               "gercek_oran", "fazla_beklenen_adet")))
    kor(ek, "SAHNE/sahne·fazla basılan oranlardan",
        f"sahne ({sahne['option_id']} × {sahne['magaza_id']}): basılan fazla = basılan E1 oranı − "
        f"basılan gerçek oran ({oran3(sahne['fazla'])})",
        yakin(yuv(sahne["fazla"], 3), fark(sahne["gercek_oran"], sahne["e1_oran"], 3)))
    fazlalar = [fark(a["gercek_oran"], a["e1_oran"], 3) for a in adaylar]

    alt("aday listesi (sahne ilk satırdır; option başına option'ın en büyük hücresi)")
    print("  `hikaye.sahne_adaylari`'nın çıktısı: fazla büyükten küçüğe, eşitlikte fazla beklenen "
          "adet büyük olan önce. `fazla` sütunu listenin kendi iki oranından hesaplanıyor (kayıt "
          "aday başına fazla taşımıyor) ve **sıralamanın bu sütuna uyduğu** korunumla sınanıyor: "
          "sıra elle yeniden kurulabilir.")
    # Tur 1 incelemesi C1: eski cümle "ölçülen fazla option-dalga düzeyinde aynı; mağaza yalnız
    # ölçeği değiştiriyor" diyordu ve aynı bölümün option bloğu onu çürütüyordu. Ölçülen: `e1_oran`
    # eğriden gelir (option-dalga düzeyi, option'ın bütün mağazalarında aynı — korunum),
    # `gercek_oran` hücreden gelir, bu yüzden `fazla` mağazaya göre değişir ve aday satırı
    # option'ın **en büyük** hücresidir (`sirala` ... `groupby("option_id").head(1)`).
    e1_tekil = {oran3(a["e1_oran"]) for a in adaylar}
    yayilim = fark(opt["en_az_fazla"], opt["en_cok_fazla"], 3)
    aday_farki = fark(fazlalar[1], fazlalar[0], 3) if len(fazlalar) > 1 else None
    # Yeniden inceleme 2: o hücre option'ın hücrelerinden **biri** — en büyük fazlalı olanı.
    # "Option'ın bir hücresi değil" olduğu gibi yanlıştı.
    print("  Option başına **tek** hücre var ve o hücre option'ın hücreleri arasından **en büyük "
          "fazlalı** olanı (rastgele seçilmiş bir hücre değil): `sirala` fazlaya göre sıralayıp option başına ilk "
          f"satırı tutuyor. Ölçülen ayrım şu: `E1 oranı` option-dalga düzeyinde (eğri grubun "
          f"eğrisi), option'ın bütün mağazalarında aynı — korunum; bu listenin {s(len(adaylar))} "
          "adayında da "
          + ("tek bir değer" if len(e1_tekil) == 1
             else f"{s(len(e1_tekil))} ayrı değer") + f" ({', '.join(sorted(e1_tekil))}). Değişen "
          "`gerçek oran`, yani `fazla` da mağazaya göre değişiyor.")
    # C1'in açıklaması **her sahnede** basılıyor (yeniden inceleme 1): eski kod aday farkı 0,000'e
    # yuvarlandığında cümleyi hiç basmıyordu, yani düzeltmenin kendisi sessizce kaybolabiliyordu.
    print(f"  Sıralamanın ölçeği: sahnenin option'ında mağazalar arası fazla yayılımı "
          f"{oran3(yayilim)} (aşağıdaki option bloğu), listenin 1. ve 2. adayı arasındaki fark "
          + ("—" if _yok(aday_farki) else oran3(aday_farki))
          + f"; {_olcek_sozu(yayilim, aday_farki)}.")
    tablo(["sıra", "option", "ad", "mağaza", "en fazla veren hafta", "E1 oranı", "gerçek oran",
           "fazla", "fazla beklenen adet"],
          [[s(i + 1), a["option_id"], a["ad"], f"{a['magaza_id']} ({a['magaza_ad']})",
            s(int(a["hafta"])), oran3(a["e1_oran"]), oran3(a["gercek_oran"]), oran3(f),
            s(int(a["fazla_beklenen_adet"]))]
           for i, (a, f) in enumerate(zip(adaylar, fazlalar))])
    for i in range(len(fazlalar) - 1):
        kor(ek, "SAHNE/sahne·adaylar fazlaya göre sıralı",
            f"aday {s(i + 1)} → {s(i + 2)}: basılan fazla azalmıyor",
            fazlalar[i] >= fazlalar[i + 1])

    alt("sahnenin evre 2 haftaları")
    gun = [float(h["gun"]) for h in haftalar]
    e1 = [yuv(h["e1_oran"], 3) for h in haftalar]
    gercek = [yuv(h["gercek_oran"], 3) for h in haftalar]
    hafta_fazla = [fark(h["gercek_oran"], h["e1_oran"], 3) for h in haftalar]
    adetler = [yuv(h["fazla_beklenen_adet"], SAHNE_ADET_ONDALIK) for h in haftalar]
    gun_toplam = sum(yuv(x, 0) for x in gun)
    agirlikli = (sum(g * x for g, x in zip(gun, gercek)) / gun_toplam) if gun_toplam else None
    duz = sum(e1) / len(e1) if e1 else None
    adet_toplami = yuv(sum(adetler), SAHNE_ADET_ONDALIK)
    # `fazla beklenen adet`in kendi tanımıyla, **basılan** hücrelerden: Σ fazla × pencere günlük λ0
    # × haftanın günü. Pencere λ0 bir ondalığa, haftalık fazla üç ondalığa basılı; pencere günü tam
    # sayı (korunum). Pencere: her haftada fazlanın yarım hanesi (0,0005 · hız · gün) artı hızın
    # yarım hanesi (0,05 ÷ pencere günü) çarpı fazla, artı toplamın tam sayıya basımı (0,5).
    hiz = yuv(sahne["pencere_lam0"], 1) / yuv(sahne["pencere_gun"], 0)
    tanimdan = yuv(sum(max(f, 0.0) * hiz * g for f, g in zip(hafta_fazla, gun)), SAHNE_ADET_ONDALIK)
    tanim_bandi = (sum(0.0005 * hiz * g for g in gun)
                   + sum(max(f, 0.0) * (0.05 / yuv(sahne["pencere_gun"], 0)) * g
                         for f, g in zip(hafta_fazla, gun)) + 0.5)
    print("  Haftalık oranlar da pencereye görelidir: `E1 oranı` eğrinin o haftası ÷ eğrinin pencere "
          "ortalaması, `gerçek oran` haftanın günlük eğilimi ÷ pencerenin günlük eğilimi. `fazla` "
          "basılan iki hücrenin farkıdır (tam eşitlik, korunum).")
    # Ayrışma **yuvarlanmamış** yeniden kurmadan ölçülür: okuyucu basılan hücrelerden bir ortalama
    # hesaplıyor (0,1393), basılan özetle (0,139) karşılaştırıyor. İki tarafı da üç ondalığa
    # yuvarlayıp çıkarmak, ölçtüğü ayrışmayı gizler ("0,0000" basar) ve pencereyi bir yarım hane
    # gevşetir. Pencerenin türevi: haftalık değerlerin basımı en çok 0,0005 kaydırır (ağırlıklı
    # ortalama da aynı), özetin kendi basımı 0,0005 daha.
    print(f"  Hücre özeti bu haftalardan kurulur: `gerçek oran` haftaların **gün ağırlıklı** "
          f"ortalamasıdır (basılan hücrelerle {s(agirlikli, 4)}, basılan özet "
          f"{oran3(sahne['gercek_oran'])}; ölçülen ayrışma "
          f"{s(abs(agirlikli - yuv(sahne['gercek_oran'], 3)), 4)}, pencere "
          f"{s(ORAN_ORTALAMA_BANDI, 3)}), `E1 oranı` haftaların **düz** ortalamasıdır "
          f"({s(duz, 4)} ↔ {oran3(sahne['e1_oran'])}; ölçülen ayrışma "
          f"{s(abs(duz - yuv(sahne['e1_oran'], 3)), 4)}, aynı pencere) — evre 2 aralığının her "
          "haftası ölçülmüş olduğu için düz ortalama yeterli (korunum).")
    # Tur 1 incelemesi m7: "gün ağırlıklı" ile "düz" ayrımı kalınla vurgulanıyor, ama stoklu günler
    # eşitse iki kural **aynı aritmetiği** koşuyor. Hangisi geçerli: ölçülüp yazılıyor.
    gun_tekil = {yuv(x, 0) for x in gun}
    print("  Bu hücrede haftaların stoklu günü "
          + (f"eşit ({s(sorted(gun_tekil)[0])} gün): iki kural aynı aritmetiği koşuyor, ayrım "
             "tanımda kalıyor ve bu satırda sayıyı değiştirmiyor"
             if len(gun_tekil) == 1
             else f"eşit değil ({s(len(gun_tekil))} ayrı değer: "
                  f"{', '.join(s(x) for x in sorted(gun_tekil))}): gün ağırlıklı ortalama düz "
                  "ortalamadan ayrışıyor")
          + " — `stoklu gün` sütunu bunu gösteriyor.")
    print(f"  `fazla beklenen adet` iki yoldan kurulur: haftalık adetlerin toplamı "
          f"{s(adet_toplami, SAHNE_ADET_ONDALIK)} (pencere "
          f"{s(bant(len(adetler), SAHNE_ADET_ONDALIK) + 0.5, 3)}) ve tanımı — Σ fazla × pencere "
          f"günlük λ0 ({s(hiz, 3)} = {s(sahne['pencere_lam0'], 1)} ÷ {s(sahne['pencere_gun'])}) × "
          f"haftanın günü — {s(tanimdan, SAHNE_ADET_ONDALIK)} (pencere {s(tanim_bandi, 3)}); "
          f"basılan tam sayı {s(int(sahne['fazla_beklenen_adet']))}. Negatif hafta sıfır sayılır: "
          "E1'in altta kaldığı bir hafta öbür haftaların fazlasını eritmez.")
    # `fazla` sütunu **kayıttan** basılır (raporun kendi çıkarması değil): rapor kaydı basar,
    # korunum kaydı sınar. Hesaplanan farkı basmak sütunu tanım gereği tutarlı yapar ve hem
    # korunumu hem testi yapı gereği geçen bir iddiaya çevirirdi — ölçüm tarafı değişirse rapor
    # **düşmeli**, sessizce kendi içinde tutarlı başka bir sayı basmamalı.
    tablo(["hafta", "stoklu gün", "E1 oranı", "gerçek oran", "fazla", "fazla beklenen adet"],
          [[s(int(h["hafta"])), s(h["gun"]), oran3(h["e1_oran"]), oran3(h["gercek_oran"]),
            oran3(h["fazla"]), s(a, SAHNE_ADET_ONDALIK)]
           for h, a in zip(haftalar, adetler)])
    for h, f in zip(haftalar, hafta_fazla):
        kor(ek, "SAHNE/hafta·fazla basılan oranlardan",
            f"hafta {s(int(h['hafta']))}: fazla = basılan E1 oranı − basılan gerçek oran",
            yakin(yuv(h["fazla"], 3), f))
        kor(ek, "SAHNE/hafta·gün tam sayı",
            f"hafta {s(int(h['hafta']))}: stoklu gün tam sayı (basılan gün ham günün kendisi)",
            yuv(h["gun"], 0) == float(h["gun"]))
    kor(ek, "SAHNE/hafta·gün tam sayı", "pencere: stoklu gün tam sayı",
        yuv(sahne["pencere_gun"], 0) == float(sahne["pencere_gun"]))
    kor(ek, "SAHNE/hafta·evre 2 haftaları eksiksiz",
        f"basılan hafta sayısı = ölçülen evre 2 haftası = aralığın boyu "
        f"({s(len(haftalar))} hafta)",
        len(haftalar) == int(sahne["evre2_hafta"])
        == int(sahne["evre2_araligi"][1]) - int(sahne["evre2_araligi"][0]))
    kor(ek, "SAHNE/hafta·evre 2 günleri haftalardan",
        f"Σ basılan stoklu gün = basılan evre 2 günü ({s(gun_toplam)})",
        yakin(gun_toplam, yuv(sahne["evre2_gun"], 0)))
    kor(ek, "SAHNE/hafta·üstte hafta sayısı basılan haftalardan",
        f"E1'in üstte kaldığı hafta = basılan fazlası pozitif hafta sayısı "
        f"({s(int(sahne['ustte_hafta']))})",
        sum(1 for f in hafta_fazla if f > 0) == int(sahne["ustte_hafta"]))
    kor(ek, "SAHNE/hafta·en fazla veren hafta",
        f"sahnenin haftası basılan fazlanın en büyük olduğu hafta "
        f"({s(int(sahne['hafta']))})",
        int(haftalar[max(range(len(hafta_fazla)), key=lambda i: hafta_fazla[i])]["hafta"])
        == int(sahne["hafta"]))
    kor(ek, "SAHNE/hafta·gerçek oran gün ağırlıklı haftalardan",
        f"gün ağırlıklı ortalama {s(agirlikli, 4)} ↔ basılan {oran3(sahne['gercek_oran'])} "
        f"({s(ORAN_ORTALAMA_BANDI, 3)} penceresi)",
        agirlikli is not None
        and abs(agirlikli - yuv(sahne["gercek_oran"], 3)) <= ORAN_ORTALAMA_BANDI)
    kor(ek, "SAHNE/hafta·E1 oranı haftaların ortalaması",
        f"düz ortalama {s(duz, 4)} ↔ basılan {oran3(sahne['e1_oran'])} "
        f"({s(ORAN_ORTALAMA_BANDI, 3)} penceresi)",
        duz is not None and abs(duz - yuv(sahne["e1_oran"], 3)) <= ORAN_ORTALAMA_BANDI)
    kor(ek, "SAHNE/hafta·fazla beklenen adet haftalardan",
        f"Σ haftalık adet {s(adet_toplami, SAHNE_ADET_ONDALIK)} ↔ basılan "
        f"{s(int(sahne['fazla_beklenen_adet']))}",
        abs(adet_toplami - int(sahne["fazla_beklenen_adet"]))
        <= bant(len(adetler), SAHNE_ADET_ONDALIK) + 0.5)
    kor(ek, "SAHNE/hafta·fazla beklenen adet tanımdan",
        f"Σ fazla × pencere günlük λ0 × gün = {s(tanimdan, SAHNE_ADET_ONDALIK)} ↔ basılan "
        f"{s(int(sahne['fazla_beklenen_adet']))} ({s(tanim_bandi, 3)} penceresi)",
        abs(tanimdan - int(sahne["fazla_beklenen_adet"])) <= tanim_bandi)

    alt(f"{k['alt_kategori']} havuzu: dalga kırılımı (yol {s(int(k['yol']))}, {k['sezon']})")
    # `havuz` satırının hangi sütunu dalgaların toplamıdır: yalnız `hücre`. `option` ve `mağaza`
    # **tekil** sayımlardır (aynı mağaza birçok dalgada açıktır), bu yüzden dalga satırlarının
    # toplamı havuzu vermez — "sayım sütunlarında dalgaların toplamı" demek yanlış olurdu.
    print(f"  Havuz **süzgeçsiz** çizelgedir: E1'in gerçeğin altında kaldığı hücre varsa o da "
          f"sayılır (sahne seçimi onları düşürür, ölçüm düşürmez); bu ölçümde fazlası pozitif "
          f"olmayan hücre {s(int(havuz['fazlasi_pozitif_olmayan']))}. `havuz` satırı **hücre** "
          "sütununda dalgaların toplamıdır (korunum); `option` ve `mağaza` tekil sayımdır, çünkü "
          "aynı mağaza birden çok dalgada açık olabilir: dalga satırlarının mağaza toplamı "
          f"{s(sum(int(d['magaza']) for d in dalgalar))}, havuzun tekil mağazası "
          f"{s(int(havuz['magaza']))}. "
          "Dağılım sütunlarında `havuz` satırı havuzun **kendi** değeridir: medyan, dalga "
          "medyanlarının medyanı değildir. Medyan çift sayıda hücrede ortadaki iki değerin "
          "ortalamasıdır, bu yüzden yarım hane taşıyabilir.")
    tablo(["dalga", "hücre", "option", "mağaza", "en az fazla", "medyan fazla", "en çok fazla",
           "medyan fazla beklenen adet"],
          [_havuz_satiri(s(int(d["dalga"])), d) for d in dalgalar]
          + [_havuz_satiri("havuz", havuz)])
    for d in dalgalar:
        _havuz_korunumlari(ek, f"dalga {s(int(d['dalga']))}", d)
    _havuz_korunumlari(ek, "havuz", havuz)
    _havuz_korunumlari(ek, f"option {konum['option']['option_id']}", konum["option"])
    kor(ek, "SAHNE/konum·dalga hücreleri havuzu topluyor",
        f"Σ dalga hücresi = havuzun hücresi ({s(int(havuz['hucre']))})",
        sum(int(d["hucre"]) for d in dalgalar) == int(havuz["hucre"]))

    alt("sahnenin havuzdaki yeri")
    dalga = [d for d in dalgalar if int(d["dalga"]) == int(sahne["dalga"])][0]
    print(f"  Sahnenin fazlası {oran3(sahne['fazla'])}: havuzun medyanı "
          f"{oran3(havuz['medyan_fazla'])} ({s(int(havuz['hucre']))} hücre, "
          f"{s(int(havuz['option']))} option, {s(int(havuz['magaza']))} mağaza), sahnenin dalgasının "
          f"(dalga {s(int(dalga['dalga']))}) medyanı {oran3(dalga['medyan_fazla'])} ve aralığı "
          f"{oran3(dalga['en_az_fazla'])}–{oran3(dalga['en_cok_fazla'])}.")
    print(f"  Sahnenin option'ı {opt['option_id']} {s(int(opt['magaza']))} mağaza hücresinde "
          f"ölçülüyor: fazla {oran3(opt['en_az_fazla'])}–{oran3(opt['en_cok_fazla'])} (medyan "
          f"{oran3(opt['medyan_fazla'])}), fazla beklenen adet "
          f"{s(opt['en_az_adet'])}–{s(opt['en_cok_adet'])} "
          f"(medyan {s(opt['medyan_adet'], SAHNE_ADET_ONDALIK)}). Mağazalar arasında basılan iki "
          f"aralığın genişliği ölçülüyor: fazlada {oran3(yayilim)}, "
          f"adette {s(fark(opt['en_az_adet'], opt['en_cok_adet'], 0))} adet (basılan uçlardan). "
          f"Bu {s(int(opt['magaza']))} hücrede `E1 oranı` aynı ({oran3(opt['en_cok_e1'])}, korunum: "
          "eğri option-dalga düzeyinde okunuyor); değişen `gerçek oran`. Mağaza bu yüzden sahnenin "
          "hem **fazlasını** hem **ölçeğini** değiştiriyor: fazla gerçeğin o mağazadaki eğilimiyle, "
          "adet mağazanın talep büyüklüğüyle.")
    kor(ek, "SAHNE/konum·option'ın E1 oranı mağazalar arası aynı",
        f"option {opt['option_id']}: {s(int(opt['hucre']))} hücrede E1 oranı tek değer "
        f"({oran3(opt['en_cok_e1'])})",
        yuv(opt["en_az_e1"], 3) == yuv(opt["en_cok_e1"], 3))
    print(f"  Sahnenin fazla beklenen adedi {s(int(sahne['fazla_beklenen_adet']))}: havuzun medyanı "
          f"{s(havuz['medyan_adet'], SAHNE_ADET_ONDALIK)}, dalga {s(int(dalga['dalga']))}'nin "
          f"medyanı {s(dalga['medyan_adet'], SAHNE_ADET_ONDALIK)}, havuzun aralığı "
          f"{s(havuz['en_az_adet'])}–{s(havuz['en_cok_adet'])}.")
    # Tur 1 incelemesi m2: 630 değerlik dizi raporda basılı değil; basılı olan **hane**.
    print("  Yüzdelikler havuzun `fazla` değerlerinin **basıldığı hanede** (üç ondalık) sıralı "
          "dizisinden, doğrusal "
          "aradeğerlemeyle (`numpy.percentile`in varsayılan tanımı): `yer = (hücre − 1) × yüzdelik "
          "÷ 100`, `değer = komşu alt + ağırlık × (komşu üst − komşu alt)`. `sıra` komşu altın "
          "sıralı dizideki yeridir (küçükten büyüğe, 1'den başlar), yani satır elle yeniden "
          "kurulabilir.")
    sat = []
    for q in sorted(havuz["yuzdelik"], key=int):
        p, komsu = havuz["yuzdelik"][q], havuz["yuzdelik_komsu"][q]
        sat.append([s(int(q)), oran3(p), s(int(komsu["sira"])), oran3(komsu["alt"]),
                    oran3(komsu["ust"]), oran3(komsu["agirlik"]),
                    s(int(havuz["yuzdelik_ustu"][q]))])
        # Basılan üç hücreden (komşu alt, komşu üst, ağırlık) yeniden kurma penceresi: her birinin
        # yarım hanesi — ağırlık yalnız komşular ayrıksa etkili — artı yüzdeliğin kendi basımı
        band = 0.0005 * (2.0 + komsu["agirlik"]) + 0.0005 * abs(yuv(komsu["ust"], 3)
                                                                - yuv(komsu["alt"], 3))
        kurulan = yuv(komsu["alt"], 3) + yuv(komsu["agirlik"], 3) * (yuv(komsu["ust"], 3)
                                                                     - yuv(komsu["alt"], 3))
        kor(ek, "SAHNE/konum·yüzdelik komşu sıra istatistiklerinden",
            f"{s(int(q))}. yüzdelik basılan komşulardan kurulabiliyor ({s(band, 4)} penceresi)",
            abs(kurulan - yuv(p, 3)) <= band)
    tablo(["yüzdelik", "değer", "sıra", "komşu alt", "komşu üst", "ağırlık",
           "eşit ya da üstündeki hücre"], sat)
    # Komşuların eşitliği **ölçülür**, iddia edilmez: eşitse ağırlık sonucu değiştirmez ve yüzdelik
    # basılan bir hücre değerinin kendisidir; ayrıksa aradeğerleme ağırlıkla kurulur
    esit = [q for q in havuz["yuzdelik_komsu"]
            if yuv(havuz["yuzdelik_komsu"][q]["alt"], 3)
            == yuv(havuz["yuzdelik_komsu"][q]["ust"], 3)]
    print("  Bu ölçümde komşuların basılan değeri "
          + ("her iki yüzdelikte de eşit" if len(esit) == len(havuz["yuzdelik_komsu"])
             else f"{s(len(esit))} yüzdelikte eşit, {s(len(havuz['yuzdelik_komsu']) - len(esit))} "
                  "yüzdelikte ayrık")
          + ": eşit olduğu yerde ağırlık sonucu değiştirmez ve yüzdelik, havuzda **basılı** bir "
            "hücre değerinin kendisidir.")
    print(f"  Ölçülen yer: sahnenin fazlası dalga {s(int(dalga['dalga']))} içinde "
          f"{_uc_sozu(sahne['fazla'], dalga)}, havuzda {_uc_sozu(sahne['fazla'], havuz)} ve "
          f"{_yuzdelik_sozu(sahne['fazla'], havuz['yuzdelik'])}; fazla beklenen adedi dalga "
          f"{s(int(dalga['dalga']))} içinde {_uc_sozu(sahne['fazla_beklenen_adet'], dalga, 'adet')}, "
          f"havuzda {_uc_sozu(sahne['fazla_beklenen_adet'], havuz, 'adet')}.")
    yuzdelik_sirali = [yuv(havuz["yuzdelik"][q], 3) for q in sorted(havuz["yuzdelik"], key=int)]
    kor(ek, "SAHNE/konum·yüzdelikler sıralı",
        "medyan ≤ yüzdelikler (küçükten büyüğe) ≤ en çok",
        yuv(havuz["medyan_fazla"], 3) <= yuzdelik_sirali[0]
        and yuzdelik_sirali == sorted(yuzdelik_sirali)
        and yuzdelik_sirali[-1] <= yuv(havuz["en_cok_fazla"], 3))
    ustu = [int(havuz["yuzdelik_ustu"][q]) for q in sorted(havuz["yuzdelik"], key=int)]
    kor(ek, "SAHNE/konum·yüzdelik üstü hücre sayıları",
        f"üst yüzdeliğin üstündeki hücre alttakinden çok değil ve havuzun içinde ({ustu})",
        ustu == sorted(ustu, reverse=True) and 0 < ustu[-1] and ustu[0] <= int(havuz["hucre"]))
    for etiket, o in (("havuz", havuz), (f"dalga {s(int(dalga['dalga']))}", dalga),
                      (f"option {opt['option_id']}", opt)):
        kor(ek, "SAHNE/konum·sahne kümelerin aralığında",
            f"{etiket}: sahnenin fazlası ve adedi kümenin aralığında",
            o["en_az_fazla"] <= yuv(sahne["fazla"], 3) <= o["en_cok_fazla"]
            and o["en_az_adet"] <= int(sahne["fazla_beklenen_adet"]) <= o["en_cok_adet"])

    alt("sahne değişirse ne olur")
    print(f"  Bu bölümün {s(len(SAHNE_KIRILGAN_TURLERI))} korunumu sahnenin **bugünkü biçimine** "
          "bağlıdır; sebebiyle birlikte:")
    for sebep, (turler, aciklama) in SAHNE_KIRILGAN.items():
        print(f"    {sebep} → " + ", ".join(f"`{t.split('·')[-1]}`" for t in turler)
              + f" ({aciklama})")
    print(f"  Düştüklerinde olan şu: `korunum()` patlar ve **bütün** `{RAPOR_ADI}` basılmaz, yalnız "
          "bu bölüm değil — demo dosyası, yazıların sayı denetimi ve bütün zincir onunla durur. "
          "Bilinçli seçim: rapor sessizce yanlış basmaz, hiç basmaz ve bir sonraki sahne seçildiğinde "
          "bir insan karar verir.")


# ---------------------------------------------------------------------------
# AYRIŞTIRMA
# ---------------------------------------------------------------------------

EVRELER = ("evre1", "evre2")
EVRE_ADLARI = {"evre1": "evre 1 (tam fiyat)", "evre2": "evre 2 (indirim)"}
# `yaşam dışı çarpan`ın dışında bıraktığı bileşenler (`olcutler.ayristir`in tanımı: yaşam ve statik
# dışındaki bileşenlerin çarpımı — salt yaşam eğrisinin kaçıracağı çarpan)
YASAM_DISI_HARIC = ("statik", "yasam")
# Basılan altı hücrenin çarpımı ile basılan gerçek oranın arasındaki yuvarlama penceresi. Her hücre
# üç ondalığa basılır (en çok yarım hane kayar), çarpımın kendi basımı bir yarım hane daha ekler:
# ölçülen en kötü hücrede (`yasam` ≈ 0,19, gerçek ≈ 0,16) toplam ≈ 1,3·10⁻³. `log payı` bloğunun
# basılan toplam bandıyla aynı mantık; eşitliğin kendisi HAM değerler üstünde korunumla sınanıyor.
BASILAN_CARPIM_BANDI = 0.002


def _basilan_carpim(bilesenler: dict, adlar, haric=()) -> float:
    """`adlar` bileşenlerinin **basıldığı hâliyle** (üç ondalık) çarpımı, üç ondalığa basılmış:
    satırın çarpım sütunları basılan hücrelerden elle yeniden kurulabilsin (ham çarpım kurulamıyordu:
    tur 5 incelemesi, dört satırın üçünde basılan hücrelerin çarpımı basılan çarpımı tutmuyordu)."""
    return yuv(math.prod(yuv(bilesenler[ad], 3) for ad in adlar if ad not in haric), 3)


def ayristirma_bolumu(v: Veri, ek: list) -> None:
    print("Bu bölüm **gerçeğin eğiliminin neyden yapıldığını** söyler: geç sezon düşüşünün ne kadarı "
          "ürünün kendi yaşam eğrisi, ne kadarı mevsim, mağaza-günü, kanibalizasyon. Kolun hatasının "
          "hangi bileşende olduğunu **söylemez** ve söyleyemez: kollar tek bir eğri üretir (yaşam, "
          "mevsim ve takvimi birlikte taşımak zorunda), hatayı bileşenlere paylaştırmanın dürüst yolu "
          "yok (Görev 6 bulgusu). Bileşim kola bağlı değildir; kola bağlı olan tek sayı yanlılıktır.")
    bilesen = list(hakem.EGILIM_BILESENLERI)
    # Kimlik **ham değerlerde** tutar: basılan hücrelerin çarpımı üç ondalığa yuvarlanmış altı
    # sayıdan kurulduğu için gerçek orandan bir pencere kadar ayrışır ve o pencere aşağıdaki blokta
    # yazılıdır. Önsöz bandsız bir kimlik iddia edemez (tur 6, R33): okuma sırası önsöz → tablo.
    print(f"  Bileşen sırası: {', '.join(bilesen)} (`hakem.EGILIM_BILESENLERI`); basamaklı oranların "
          "çarpımı **ham değerlerde** gerçek oranın kendisidir, artık terim yok. Basılan hücrelerin "
          "çarpımı aşağıdaki blokta kendi penceresiyle veriliyor.")
    # Birim satırı DOĞRULUK'takinin karşılığı: havuz oranı `olcutler._havuz_orani` ile aynı gruplar
    # üstünde ve aynı ağırlıkla kurulur, ama DOĞRULUK'un λ0 ağırlığı değil **pencere** λ0'ıdır.
    print("  Ölçüm birimi (alt kategori × dalga) grubu; havuz oranı grupların pencere λ0'ıyla "
          "ağırlıklı ortalamasıdır (`olcutler._havuz_orani`: pencerede talebi olmayan grup oransızdır, "
          "havuza girmez). Alt kategori blokları aynı oranı o alt kategorinin grupları üstünde kurar.")

    alt(f"gerçeğin bileşimi — yol {s(ANA_YOL)} (evre ÷ pencere oranları)")
    bas = ["sezon", "evre", "gerçek oran"] + bilesen + ["çarpım", "yaşam dışı çarpan"]
    sat = []
    # Okuyucunun `yaşam dışı çarpan`ı basılan hücrelerden **bölerek** kurma denemesi, çarpım
    # penceresinden geniş bir pencere bırakıyor (payda `yasam` küçük). Bu blokta **ölçülen** en büyük
    # ayrışma basılıyor: bir üst sınır iddiası değil, satırlardan hesaplanan sayı (tur 6 bulgu 2).
    bolme_ayrismasi = 0.0
    for sezon in v.sezonlar:
        ayr = AYR(v, ANA_YOL, sezon)
        kor(ek, "AYRIŞTIRMA/kaynak·ayrıştırma kolu", f"{sezon}: ayrıştırma E1 kolundan hesaplanmış",
            ayr["ayristirma_kol"] == "E1")
        for evre in EVRELER:
            a = ayr["ayristirma"][evre]
            if a["bilesenler"] is None:
                raise Eksik(f"ayrıştırma {sezon} {evre}: bileşenler yok (pencerede talep yok)")
            # küme denetimi çarpımdan ÖNCE: eksik ya da yeniden adlandırılmış bileşen korunum
            # olarak düşmeli, çarpımda `KeyError` olarak değil
            kor(ek, "AYRIŞTIRMA/bileşim·bileşen kümesi",
                f"{sezon} {evre}: bileşenler `hakem.EGILIM_BILESENLERI` (sırasıyla)",
                list(a["bilesenler"]) == bilesen)
            if list(a["bilesenler"]) != bilesen:
                continue
            carpim = math.prod(a["bilesenler"][ad] for ad in bilesen)
            basilan_carpim = _basilan_carpim(a["bilesenler"], bilesen)
            basilan_yasam_disi = _basilan_carpim(a["bilesenler"], bilesen, YASAM_DISI_HARIC)
            sat.append([sezon, EVRE_ADLARI[evre], oran3(a["gercek"])]
                       + [oran3(a["bilesenler"][ad]) for ad in bilesen]
                       + [oran3(basilan_carpim), oran3(basilan_yasam_disi)])
            # Basılan hücrelerle kurulan `gerçek ÷ (yaşam × statik)` bölmesinin basılan sütundan
            # ayrışması (blok notu bunların en büyüğünü basıyor)
            bolen = yuv(a["bilesenler"]["yasam"], 3) * yuv(a["bilesenler"]["statik"], 3)
            if bolen:
                bolme_ayrismasi = max(bolme_ayrismasi,
                                      abs(yuv(yuv(a["gercek"], 3) / bolen, 3) - basilan_yasam_disi))
            etiket = f"{sezon} {evre}"
            kor(ek, "AYRIŞTIRMA/bileşim·çarpım gerçeği verir",
                f"{etiket}: Π bileşen oranı = gerçek oran", yakin(carpim, a["gercek"], rtol=1e-9))
            kor(ek, "AYRIŞTIRMA/bileşim·basılan çarpım gerçeğe eşit",
                f"{etiket}: basılan hücrelerin çarpımı basılan gerçek oranda "
                f"({s(BASILAN_CARPIM_BANDI, 3)} penceresi)",
                abs(basilan_carpim - yuv(a["gercek"], 3)) <= BASILAN_CARPIM_BANDI)
            kor(ek, "AYRIŞTIRMA/bileşim·evre oranları pozitif",
                f"{etiket}: gerçek ve tahmin oranı pozitif", a["gercek"] > 0 and a["tahmin"] > 0)
            kor(ek, "AYRIŞTIRMA/bileşim·yaşam dışı çarpan",
                f"{etiket}: yaşam dışı = gerçek ÷ (yaşam × statik)",
                yakin(a["yasam_disi"],
                      a["gercek"] / (a["bilesenler"]["yasam"] * a["bilesenler"]["statik"]), rtol=1e-9))
            kor(ek, "AYRIŞTIRMA/bileşim·yanlılık basılan değerlerden",
                f"{etiket}: yanlılık = tahmin ÷ gerçek",
                yakin(a["yanlilik"], a["tahmin"] / a["gercek"], rtol=1e-9))
            kor(ek, "AYRIŞTIRMA/bileşim·gerçek doğruluk satırıyla aynı",
                f"{etiket}: gerçek oran doğruluk satırının gerçeğiyle aynı",
                yakin(a["gercek"], SAT(v, ANA_YOL, sezon, "E1")[f"{evre}_gercek".replace("evre", "evre")],
                      rtol=1e-9))
            kor(ek, "AYRIŞTIRMA/bileşim·yanlılık doğrulukla aynı",
                f"{etiket}: yanlılık doğruluğun `egilim_yanliligi`'ıyla aynı",
                yakin(a["yanlilik"], KOL(v, ANA_YOL, sezon, ayr["ayristirma_kol"])
                      ["egilim_yanliligi"][evre], rtol=1e-9))
    print(f"  `çarpım` basılan altı hücrenin çarpımıdır (satır elle yeniden kurulabilsin): basılan "
          f"gerçek orandan en çok {s(BASILAN_CARPIM_BANDI, 3)} ayrışabilir; eşitliğin kendisi ham "
          "değerler üstünde korunumla sınanıyor. `yaşam dışı çarpan` = yaşam ve statik dışındaki "
          f"bileşenlerin ({', '.join(a for a in bilesen if a not in YASAM_DISI_HARIC)}) basılan "
          "hücrelerinden çarpımı: salt yaşam eğrisinin kaçıracağı çarpan. Ham değerlerde "
          "`gerçek ÷ (yaşam × statik)`'e eşittir (korunum), ama o bölmeyi **basılan** hücrelerle "
          "kurarsanız bu sütunla tam çakışmaz: bu blokta ölçülen en büyük ayrışma "
          f"{s(bolme_ayrismasi, 3)} — payda (`yasam`) küçük olduğu için bölmenin yuvarlama penceresi "
          "yukarıdaki çarpım penceresinden geniştir.")
    tablo(bas, sat)

    alt("düşüşün log payları (toplamı 1; negatif pay düşüşe karşı çalışan bileşen)")
    print("  Basılan toplam, üç ondalığa yuvarlanmış altı payın toplamı olduğu için 1'den en çok "
          "0,002 ayrışabilir (ör. 1,001); eşitliğin kendisi ham paylar üstünde korunumla sınanıyor.")
    bas = ["sezon", "evre"] + bilesen + ["toplam"]
    sat = []
    for sezon in v.sezonlar:
        for evre in EVRELER:
            a = AYR(v, ANA_YOL, sezon)["ayristirma"][evre]
            if a["log_pay"] is None:
                sat.append([sezon, EVRE_ADLARI[evre]] + ["—"] * (len(bilesen) + 1))
                kor(ek, "AYRIŞTIRMA/log payı·düşüş yoksa pay yok",
                    f"{sezon} {evre}: gerçek oran 1 ise log payı tanımsız", a["gercek"] == 1.0)
                continue
            paylar = [a["log_pay"][ad] for ad in bilesen]
            toplam = yuv(sum(yuv(p, 3) for p in paylar), 3)
            sat.append([sezon, EVRE_ADLARI[evre]] + [oran3(p) for p in paylar] + [oran3(toplam)])
            etiket = f"{sezon} {evre}"
            kor(ek, "AYRIŞTIRMA/log payı·toplamı 1", f"{etiket}: Σ log payı = 1",
                yakin(sum(paylar), 1.0, rtol=1e-9))
            kor(ek, "AYRIŞTIRMA/log payı·basılan toplam 1", f"{etiket}: basılan payların toplamı 1",
                abs(toplam - 1.0) <= 0.002)
            for ad in bilesen:
                kor(ek, "AYRIŞTIRMA/log payı·tanım",
                    f"{etiket} {ad}: log payı = log(oran) ÷ log(gerçek)",
                    yakin(a["log_pay"][ad],
                          math.log(a["bilesenler"][ad]) / math.log(a["gercek"]), rtol=1e-9))
    tablo(bas, sat)

    alt(f"kol başına yanlılık (tahmin ÷ gerçek; yol {s(ANA_YOL)}) — kola bağlı tek sayı")
    bas = ["sezon", "kol"] + [EVRE_ADLARI[e] for e in EVRELER]
    sat = []
    for sezon in v.sezonlar:
        for kol in KOLLAR:
            k = KOL(v, ANA_YOL, sezon, kol)
            sat.append([sezon, kol] + [oran3(k["egilim_yanliligi"][e]) for e in EVRELER])
    tablo(bas, sat)

    alt(f"gerçeğin bileşimi × alt kategori — yol {s(ANA_YOL)}, evre 2")
    print("  `çarpım` yine basılan hücrelerin çarpımıdır (yukarıdaki blokla aynı kural ve aynı "
          f"{s(BASILAN_CARPIM_BANDI, 3)} penceresi).")
    bas = ["sezon", "alt kategori", "gerçek oran"] + bilesen + ["çarpım"]
    sat = []
    for sezon in v.sezonlar:
        ayr = AYR(v, ANA_YOL, sezon)["ayristirma"]["alt"]
        for ad in sorted(ayr):
            a = ayr[ad]["evre2"]
            if a["bilesenler"] is None:
                continue
            carpim = math.prod(a["bilesenler"][x] for x in bilesen)
            basilan_carpim = _basilan_carpim(a["bilesenler"], bilesen)
            sat.append([sezon, ad, oran3(a["gercek"])]
                       + [oran3(a["bilesenler"][x]) for x in bilesen] + [oran3(basilan_carpim)])
            kor(ek, "AYRIŞTIRMA/bileşim·alt kategori çarpımı",
                f"{sezon} {ad} evre 2: Π bileşen oranı = gerçek oran",
                yakin(carpim, a["gercek"], rtol=1e-9))
            kor(ek, "AYRIŞTIRMA/bileşim·basılan çarpım gerçeğe eşit",
                f"{sezon} {ad} evre 2: basılan hücrelerin çarpımı basılan gerçek oranda "
                f"({s(BASILAN_CARPIM_BANDI, 3)} penceresi)",
                abs(basilan_carpim - yuv(a["gercek"], 3)) <= BASILAN_CARPIM_BANDI)
    tablo(bas, sat)


# ---------------------------------------------------------------------------
# PARA
# ---------------------------------------------------------------------------

# Satır açıklamaları **nötr**: "bedel" ve "getiri" işareti önceden varsayar, ölçülen manşet ise
# negatif çıktı (E3, E1'den az para yapıyor). İşaretin ne anlama geldiğini `manset_okumasi` söyler.
MANSET = ("e3_eksi_e1", "E3 − E1", "kahin eğrisinin E1'e göre katkı farkı")
FARK_SATIRLARI = (MANSET, ("e2a_eksi_e1", "E2a − E1", "katmanlı bağın E1'e göre katkı farkı"),
                  ("e2b_eksi_e1", "E2b − E1", "regresyonla arındırmanın E1'e göre katkı farkı"))
# Manşetin üç okuması; hangisinin basıldığı **basılan medyanın işaretine** bağlı
MANSET_OKUMALARI = {
    "+": ("gerçeğin eğrisini bilmek E1'e göre bu kadar **kazandırıyor**: eğriyi yanlış okumanın "
          "bedeli bu."),
    "-": ("gerçeğin eğrisini bilmek E1'e göre bu kadar **kaybettiriyor**. Yani bu karar zincirinde "
          "eğriyi doğru okumak parayı artırmıyor, azaltıyor: \"eğriyi yanlış okumanın bedeli\" bu "
          "veride negatif. Doğruluk ile para aynı yöne gitmiyor; DOĞRULUK'ta E3 tanım gereği "
          "hatasızken PARA'da E1'in altında kalıyor."),
    "0": ("gerçeğin eğrisini bilmek ile E1 arasındaki fark bu ölçekte **ayırt edilemiyor** "
          "(medyan basıldığı hanede sıfır)."),
}


def manset_okumasi(medyan: float, ayni: int, yol_sayisi: int) -> str:
    """Manşetin okuması: **basılan** medyanın işaretinden türer, sabit metin değil. Yön sayısı da
    yazılır, çünkü medyanın işareti tek başına yolların ne kadar hemfikir olduğunu söylemiyor."""
    return (MANSET_OKUMALARI[isaret(medyan)]
            + f" Yollar: {s(ayni)}/{s(yol_sayisi)} aynı yönde.")


def _olcut_korunumlari(v: Veri, ek: list, etiket: str, o: dict) -> None:
    """markdown `ozetle`sinin tanımları: basılan ölçütlerin kendi içinde tutarlılığı."""
    kor(ek, "PARA/ölçüt·ciro toplamı", f"{etiket}: ciro toplamı = sezon + outlet",
        yakin(o["ciro_toplam"], o["ciro_sezon"] + o["ciro_outlet"], rtol=1e-9))
    kor(ek, "PARA/ölçüt·katkı tanımı", f"{etiket}: katkı = ciro toplamı − arz alış değeri",
        yakin(o["katki"], o["ciro_toplam"] - o["arz_alis"], rtol=1e-9))
    kor(ek, "PARA/ölçüt·çıkışta kalan", f"{etiket}: çıkışta kalan = mağaza + depo",
        yakin(o["cikis_kalan_adet"], o["cikis_kalan_magaza_adet"] + o["cikis_kalan_depo_adet"],
              rtol=1e-9))
    kor(ek, "PARA/ölçüt·brüt kâr katkıdan büyük",
        f"{etiket}: brüt kâr ≥ katkı (satılan alış ≤ arz alış)", o["brut_kar"] >= o["katki"])
    kor(ek, "PARA/ölçüt·pozitif arz", f"{etiket}: arz adedi ve alış değeri pozitif",
        o["arz_adet"] > 0 and o["arz_alis"] > 0)
    kor(ek, "PARA/ölçüt·markdown cironun altında", f"{etiket}: markdown TL ciro toplamından küçük",
        0 <= o["markdown_tl"] <= o["ciro_toplam"])
    kor(ek, "PARA/ölçüt·indirilen option sayısı", f"{etiket}: indirilen option ≤ option sayısı",
        0 <= o["indirilen_option"] <= o["option_sayisi"])


def para_bolumu(v: Veri, ek: list) -> None:
    print(f"Para ızgarası: {s(len(sabitler.YOLLAR))} yol × (Lumoda + {s(len(SEZONLAR))} sezon × "
          f"({s(len(PARA_KOLLARI))} eğri kolu + `kural` kontrolü)) = {s(len(izgara_adlari()))} TAM koşu. "
          "Eğriyi tüketen kol İndirim Takvimi'nin `opt` kolu; ölçüt sezon katkısıdır "
          "(katkı = ciro toplamı − arz alış değeri).")
    print(f"  {ANLATI_VARSAYIMLARI['ayni_mal']}.")
    adlar = izgara_adlari()
    kosular = v.oyun["kosular"]
    kor(ek, "PARA/ızgara·eğri çakışması yok",
        "aynı (yol, sezon) içinde iki kol aynı eğriyi taşımıyor", not v.oyun.get("egri_cakismasi"))
    kodlar = {kosular[ad]["olcum_kodu"] for ad in adlar}
    kor(ek, "PARA/ızgara·tek ölçüm kodu", "bütün koşular aynı ölçüm koduyla ölçülmüş", len(kodlar) == 1)
    for ad in adlar:
        r = kosular[ad]
        kor(ek, "PARA/koşu·geçerli", f"{ad}: koşu geçerli", r.get("gecerli") is True)
        kor(ek, "PARA/koşu·option tablosu kayıtlı",
            f"{ad}: ölçümün okuduğu option tablosu dosyası kayıtta", bool(r.get("option_tablosu")))
        kor(ek, "PARA/koşu·yolunun Lumoda koşusuyla ölçülmüş",
            f"{ad}: `lumoda_anahtar` yolunun Lumoda koşusunun anahtarı",
            r.get("lumoda_anahtar") == (kosular.get(oyun.kosu_adi(r["yol"], LUMODA)) or {}).get("anahtar"))
        if r["kol"] == LUMODA:
            # Lumoda **sezon anahtarlı** ölçütler taşır (yol 0'ınki kalibrasyon sezonlarını da) ve
            # sözleşme taşımaz: taban koşusudur, `kos_bir` ona `korunum` yazmaz. Ölçütlerin kendi
            # içindeki tutarlılığı bu yüzden sezon **başına** denetlenir.
            bloklar = r["olcutler"]
            kor(ek, "PARA/Lumoda·sezon blokları",
                f"{ad}: ölçülen test sezonlarının ikisi de kayıtta ({', '.join(sorted(bloklar))})",
                set(v.sezonlar) <= set(bloklar))
            kor(ek, "PARA/Lumoda·option tablosu sezon başına",
                f"{ad}: option tablosu her ölçüt bloğu için kayıtlı",
                set(r["option_tablosu"] or {}) == set(bloklar))
            for sezon in sorted(bloklar):
                _olcut_korunumlari(v, ek, f"{ad} {sezon}", bloklar[sezon])
            if not set(v.sezonlar) <= set(bloklar):
                continue              # `Lumoda·sezon blokları` korunumu bunu zaten düşürdü
            kor(ek, "PARA/Lumoda·sezon katkıları toplamı",
                f"{ad}: test sezonlarının katkı toplamı `toplamlar`ın katkısı "
                "(kalibrasyon sezonları toplama girmez)",
                yakin(sum(float(bloklar[z]["katki"]) for z in v.sezonlar),
                      TOP(v, r["yol"], LUMODA)["olcutler"]["katki"], rtol=1e-9))
        else:
            kor(ek, "PARA/koşu·sözleşmeler", f"{ad}: {', '.join(KORUNUM_ALANLARI)}",
                all((r.get("korunum") or {}).get(x) is True for x in KORUNUM_ALANLARI))
            _olcut_korunumlari(v, ek, ad, r["olcutler"])
    for yol in v.yollar:
        for sezon in v.sezonlar:
            taban = OPT(v, yol, sezon, PARA_KOLLARI[0])["olcutler"]
            kimlikler = {OPT(v, yol, sezon, PARA_KOLLARI[0]).get("egri_kimlik")}
            # Taban kol "kollar arası aynı" döngüsünde DEĞİL (kendisiyle karşılaştırma düşemez);
            # eğri kimliği kümesine yine girer, çünkü oradaki iddia kümenin **ayrışıklığı**
            for kol in [a for a in PARA_KOLLARI if a != PARA_KOLLARI[0]]:
                r = OPT(v, yol, sezon, kol)
                etiket = f"yol {yol} {sezon} {kol}"
                kor(ek, "PARA/aynı mal·arz alış değeri kollar arası aynı",
                    f"{etiket}: arz alış değeri {PARA_KOLLARI[0]}'inkiyle bayt denki",
                    r["olcutler"]["arz_alis"] == taban["arz_alis"])
                kor(ek, "PARA/aynı mal·arz adedi kollar arası aynı",
                    f"{etiket}: arz adedi {PARA_KOLLARI[0]}'inkiyle aynı",
                    r["olcutler"]["arz_adet"] == taban["arz_adet"])
                kor(ek, "PARA/aynı mal·option sayısı kollar arası aynı",
                    f"{etiket}: option sayısı {PARA_KOLLARI[0]}'inkiyle aynı",
                    r["olcutler"]["option_sayisi"] == taban["option_sayisi"])
                kor(ek, "PARA/koşu·eğri etiketi", f"{etiket}: koşu kaydının `egri` alanı kol etiketi",
                    r.get("egri") == kol)
                kor(ek, "PARA/koşu·eğri kimliği var", f"{etiket}: enjekte edilen eğrinin içerik kimliği",
                    bool(r.get("egri_kimlik")))
                kimlikler.add(r.get("egri_kimlik"))
            kor(ek, "PARA/koşu·eğri kimlikleri ayrışık",
                f"yol {yol} {sezon}: dört kolun eğri kimliği birbirinden farklı",
                len(kimlikler) == len(PARA_KOLLARI))

    for sezon in (*v.sezonlar, TOPLAM):
        alt(f"`opt` katkısı (M TL) — {SEZON_ADLARI[sezon]}")
        bas = ["kol"] + [f"yol {s(int(p))}" for p in v.yollar] + ["yol medyanı"]
        sat = []
        for kol in (LUMODA, sabitler.KONTROL, *PARA_KOLLARI):
            if kol == LUMODA and sezon != TOPLAM:
                continue                       # Lumoda koşusu sezonlara bölünmez: yalnız toplam
            degerler = [katki_mtl(v, p, sezon, kol) for p in v.yollar]
            sat.append([kol] + [s(x, 2) for x in degerler] + [s(medyan(degerler, 2), 2)])
        tablo(bas, sat)

    alt("Lumoda tabanının sezon katkıları (M TL; taban koşusu sezonlara bölünmüş ölçüt taşır)")
    lum_sezonlari = sorted({z for yol in v.yollar
                            for z in KOSU(v, oyun.kosu_adi(int(yol), LUMODA))["olcutler"]})
    bas = ["yol"] + [SEZON_ADLARI.get(z, z) for z in lum_sezonlari] + ["test sezonları toplamı",
                                                                       "`toplamlar` katkısı"]
    sat = []
    for yol in v.yollar:
        bloklar = KOSU(v, oyun.kosu_adi(int(yol), LUMODA))["olcutler"]
        hucre = [s(mtl(bloklar[z]["katki"]), 2) if z in bloklar else "—" for z in lum_sezonlari]
        # Eksik sezon bloğu `Lumoda·sezon blokları` korunumunda düşer; tablo onu "—" basar
        test_toplam = yuv(sum(yuv(mtl(bloklar[z]["katki"]), 2) for z in v.sezonlar
                              if z in bloklar), 2)
        sat.append([s(int(yol))] + hucre + [s(test_toplam, 2),
                                            s(katki_mtl(v, yol, TOPLAM, LUMODA), 2)])
    tablo(bas, sat)
    print("  Kalibrasyon sezonları (yalnız yol 0'ın Lumoda koşusunda) `toplamlar`a **girmez**: "
          "toplam yalnız ölçülen iki test sezonudur. Son iki sütun bir basım adımı "
          f"({s(bant(len(v.sezonlar)), 3)} M TL) kadar ayrışabilir — soldaki basılan iki değerin "
          "toplamı, sağdaki ham toplamın basılmışı; korunum ham değerler üstünde koşuyor.")

    alt("iki sezonun toplamı basılan sezon katkılarından")
    print(f"  Son iki sütun {s(bant(len(v.sezonlar)), 3)} M TL kadar ayrışabilir: soldaki kayıttaki "
          "ham toplamın basılmışı, sağdaki basılan iki sezon katkısının toplamı. Eşitlik bu pencere "
          "içinde korunumla sınanıyor.")
    bas = ["kol", "yol"] + [SEZON_ADLARI[z] for z in v.sezonlar] + ["toplam", "basılanların toplamı"]
    sat = []
    for kol in (sabitler.KONTROL, *PARA_KOLLARI):
        for yol in v.yollar:
            sezonluk = [katki_mtl(v, yol, z, kol) for z in v.sezonlar]
            top = katki_mtl(v, yol, TOPLAM, kol)
            elle = yuv(sum(yuv(x, 2) for x in sezonluk), 2)
            sat.append([kol, s(int(yol))] + [s(x, 2) for x in sezonluk] + [s(top, 2), s(elle, 2)])
            kor(ek, "PARA/toplam·sezonların toplamı",
                f"yol {yol} {kol}: iki sezon toplamı basılan sezon katkılarının toplamı "
                f"(bant {s(bant(len(sezonluk)), 3)} M TL)",
                abs(yuv(top, 2) - elle) <= bant(len(sezonluk)))
    tablo(bas, sat)

    for sezon in (*v.sezonlar, TOPLAM):
        b = (v.oyun.get("bedel") or {}).get(sezon)
        if not b or "not" in b:
            raise Eksik(f"bedel {sezon}: {b.get('not') if b else 'yok'}")
        kor(ek, "PARA/bedel·anahtar kümesi",
            f"{SEZON_ADLARI[sezon]}: bedel kaydı üç fark ve yan etki taşıyor",
            set(b) == {a for a, _, _ in FARK_SATIRLARI} | {"yan_etki"})
        if set(b) != {a for a, _, _ in FARK_SATIRLARI} | {"yan_etki"}:
            continue
        alt(f"E1'e göre fark (M TL) — {SEZON_ADLARI[sezon]}; her yol basılan iki katkıdan")
        bas = ["fark", "ne"] + [f"yol {s(int(p))}" for p in v.yollar] + ["yol medyanı", "aynı yönde"]
        sat = []
        for anahtar, etiket, ne in FARK_SATIRLARI:
            kol = etiket.split(" − ")[0]
            farklar = [fark(katki_mtl(v, p, sezon, "E1"), katki_mtl(v, p, sezon, kol), 2)
                       for p in v.yollar]
            med = medyan(farklar, 2)
            yonu = isaret(med)
            ayni = sum(1 for x in farklar if isaret(x) == yonu)
            sat.append([etiket, ne] + [isaretli(x, 2) for x in farklar] + [isaretli(med, 2),
                                                                           f"{s(ayni)}/{s(len(farklar))}"])
            kayit = b[anahtar]
            kor(ek, "PARA/bedel·yol farkı basılan katkılardan",
                f"{SEZON_ADLARI[sezon]} {etiket}: her yolun farkı basılan iki katkıdan "
                f"(kayıttaki farkla {s(bant(2), 3)} M TL yuvarlama penceresi içinde)",
                all(abs(yuv(mtl(kayit["yol_farklari"][str(int(p))]), 2) - x) <= bant(2)
                    for p, x in zip(v.yollar, farklar)))
            kor(ek, "PARA/bedel·yol farkı kayıtla birebir",
                f"{SEZON_ADLARI[sezon]} {etiket}: kayıttaki yol farkı HAM katkı farkına birebir eşit "
                "(basılan pencerenin bıraktığı boşluğu kapatır)",
                all(yakin(kayit["yol_farklari"][str(int(p))],
                          ham_katki(v, p, sezon, kol) - ham_katki(v, p, sezon, "E1"), rtol=1e-9)
                    for p in v.yollar))
            kor(ek, "PARA/bedel·medyan basılan farklardan",
                f"{SEZON_ADLARI[sezon]} {etiket}: yol medyanı basılan farkların medyanı "
                f"(kayıttaki medyanla {s(bant(2), 3)} M TL penceresi içinde)",
                abs(yuv(mtl(kayit["medyan"]), 2) - med) <= bant(2))
            kor(ek, "PARA/bedel·yön basılan farklardan",
                f"{SEZON_ADLARI[sezon]} {etiket}: kayıttaki yön basılan medyanın işareti",
                kayit["yon"] == yonu)
            kor(ek, "PARA/bedel·aynı yönde sayısı",
                f"{SEZON_ADLARI[sezon]} {etiket}: kayıttaki yön sayısı basılan farklardan",
                int(kayit["yon_sayisi"]) == ayni)
            kor(ek, "PARA/bedel·yol sayısı", f"{SEZON_ADLARI[sezon]} {etiket}: beş yol",
                int(kayit["yol_sayisi"]) == len(sabitler.YOLLAR))
        tablo(bas, sat)

    manset_farklari = [fark(katki_mtl(v, p, TOPLAM, "E1"), katki_mtl(v, p, TOPLAM, "E3"), 2)
                       for p in v.yollar]
    med_manset = medyan(manset_farklari, 2)
    manset_ayni = sum(1 for x in manset_farklari if isaret(x) == isaret(med_manset))
    print(f"\nMANŞET · {MANSET[1]} ({MANSET[2]}, {SEZON_ADLARI[TOPLAM]}, yol medyanı): "
          f"{isaretli(med_manset, 2)} M TL — "
          f"{manset_okumasi(med_manset, manset_ayni, len(manset_farklari))}")
    print("  Manşet yalnız test option'larının katkısındandır; test dışı option'lara akan ciro "
          "aşağıdaki YAN ETKİ satırındadır ve manşete **girmez** (K6).")

    alt("YAN ETKİ · kolların test dışı ciro farkı (M TL; iki sezon toplamı) — ayrı satır, "
        "manşete girmez")
    print("  Her kolun Lumoda'ya göre test dışı option cirosu farkı. Aşağıdaki fark tablosu bu "
          "satırlardan kurulur, böylece YAN ETKİ'nin farkları da basılan iki değerden yeniden "
          "hesaplanabilir. Dikkat: aşağıdaki tablonun `yol medyanı` sütunu **farkların medyanıdır; "
          "medyanların farkı değil** — medyan doğrusal değildir, bu yüzden iki sayı ayrışır ve "
          "işaretleri bile ters çıkabilir. Bu tablonun iki medyanını çıkararak oradaki medyan farkı "
          "kurulamaz; fark satırının kendi yol hücrelerinden kurulur.")
    bas = ["kol"] + [f"yol {s(int(p))}" for p in v.yollar] + ["yol medyanı"]
    sat = []
    for kol in (sabitler.KONTROL, *PARA_KOLLARI):
        degerler = [yan_mtl(v, p, TOPLAM, kol) for p in v.yollar]
        sat.append([kol] + [s(x, 2) for x in degerler] + [s(medyan(degerler, 2), 2)])
    tablo(bas, sat)

    alt("YAN ETKİ · E1'e göre fark (M TL) — manşete girmez")
    bas = ["fark"] + [f"yol {s(int(p))}" for p in v.yollar] + ["yol medyanı", "aynı yönde"]
    sat = []
    for anahtar, etiket, _ in FARK_SATIRLARI:
        kol = etiket.split(" − ")[0]
        farklar = [fark(yan_mtl(v, p, TOPLAM, "E1"), yan_mtl(v, p, TOPLAM, kol), 2) for p in v.yollar]
        med = medyan(farklar, 2)
        yonu = isaret(med)
        ayni = sum(1 for x in farklar if isaret(x) == yonu)
        sat.append([etiket] + [isaretli(x, 2) for x in farklar] + [isaretli(med, 2),
                                                                   f"{s(ayni)}/{s(len(farklar))}"])
        kayit = (v.oyun["bedel"][TOPLAM]["yan_etki"] or {})[anahtar]
        kor(ek, "PARA/yan etki·yol farkı basılan değerlerden",
            f"{etiket} yan etki: her yolun farkı basılan iki değerden "
            f"({s(bant(2), 3)} M TL penceresi)",
            all(abs(yuv(mtl(kayit["yol_farklari"][str(int(p))]), 2) - x) <= bant(2)
                for p, x in zip(v.yollar, farklar)))
        kor(ek, "PARA/yan etki·yol farkı kayıtla birebir",
            f"{etiket} yan etki: kayıttaki yol farkı HAM yan etki farkına birebir eşit",
            all(yakin(kayit["yol_farklari"][str(int(p))],
                      ham_yan(v, p, TOPLAM, kol) - ham_yan(v, p, TOPLAM, "E1"), rtol=1e-9)
                for p in v.yollar))
        kor(ek, "PARA/yan etki·medyan basılan farklardan",
            f"{etiket} yan etki: medyan basılan farklardan ({s(bant(2), 3)} M TL penceresi)",
            abs(yuv(mtl(kayit["medyan"]), 2) - med) <= bant(2))
    tablo(bas, sat)
    for sezon in (*v.sezonlar, TOPLAM):
        kor(ek, "PARA/yan etki·ayrı anahtar",
            f"{SEZON_ADLARI[sezon]}: yan etki bedel kaydında ayrı anahtar",
            isinstance(v.oyun["bedel"][sezon].get("yan_etki"), dict))
        if not isinstance(v.oyun["bedel"][sezon].get("yan_etki"), dict):
            continue
        for anahtar, etiket, _ in FARK_SATIRLARI:
            b_, yan_ = v.oyun["bedel"][sezon], v.oyun["bedel"][sezon]["yan_etki"]
            if anahtar not in b_ or anahtar not in yan_:
                continue                      # `bedel·anahtar kümesi` korunumu bunu zaten düşürdü
            manset_med, yan_med = b_[anahtar]["medyan"], yan_[anahtar]["medyan"]
            if manset_med == 0.0 and yan_med == 0.0:
                # İddia bir **eşitsizlik**: ikisi de tam sıfırsa sağlanamaz. Kural eşiği gevşetmek
                # değil bu HÜCRENİN denetimini düşürmek; düşürüldüğü de basılır.
                print(f"  [{SEZON_ADLARI[sezon]} {etiket}: manşet ve yan etki medyanı **ikisi de tam "
                      "sıfır**; \"yan etki manşetten ayrı\" denetimi bu hücrede sağlanamaz ve "
                      "düşürüldü — eşik gevşetilmedi]")
                continue
            kor(ek, "PARA/yan etki·manşetten ayrı",
                f"{SEZON_ADLARI[sezon]} {etiket}: yan etki medyanı manşet medyanına eşit değil "
                "(aynı sayı olsaydı biri öbürünü okuyordu)",
                not yakin(manset_med, yan_med, rtol=1e-12))

    alt("Lumoda tabanına göre (M TL; iki sezon toplamı)")
    bas = ["kol", "yol", "katkı", "Lumoda", "fark"]
    sat = []
    for kol in (sabitler.KONTROL, *PARA_KOLLARI):
        for yol in v.yollar:
            o, lum = katki_mtl(v, yol, TOPLAM, kol), katki_mtl(v, yol, TOPLAM, LUMODA)
            sat.append([kol, s(int(yol)), s(o, 2), s(lum, 2), isaretli(fark(lum, o, 2), 2)])
    tablo(bas, sat)

    alt("öbür ölçütler (iki sezon toplamı; toplamsal ölçütler)")
    bas = ["kol", "yol", "ciro toplamı", "brüt kâr", "markdown TL", "çıkışta kalan", "ölü stok",
           "arz alış değeri"]
    sat = []
    for kol in (LUMODA, sabitler.KONTROL, *PARA_KOLLARI):
        for yol in v.yollar:
            o = TOP(v, yol, kol)["olcutler"]
            sat.append([kol, s(int(yol)), s(mtl(o["ciro_toplam"]), 2), s(mtl(o["brut_kar"]), 2),
                        s(mtl(o["markdown_tl"]), 2), s(o["cikis_kalan_adet"]),
                        s(o["olu_stok_adet"]), s(mtl(o["arz_alis"]), 2)])
            _olcut_korunumlari(v, ek, f"toplam yol {yol} {kol}", o)
            kor(ek, "PARA/toplam·geçerli", f"toplam yol {yol} {kol}: var ve geçerli",
                TOP(v, yol, kol).get("gecerli") is True)
            kor(ek, "PARA/toplam·koşu listesi",
                f"toplam yol {yol} {kol}: hangi koşulardan toplandığı kayıtlı",
                bool(TOP(v, yol, kol).get("kosular")))
    tablo(bas, sat)
    for yol in v.yollar:
        kor(ek, "PARA/toplam·kol kümesi", f"yol {yol}: toplamlar dört kol + kural + Lumoda",
            set(v.oyun["toplamlar"][str(int(yol))]) == {*PARA_KOLLARI, sabitler.KONTROL, LUMODA})

    alt("katkı farkı = ciro farkı (aynı mal: arz kollar arası birebir)")
    print(f"  İki sütun **ham** değerde birebir eşit (arz kollar arası bayt denki); basılan hâlleri "
          f"{s(fark_bandi(2), 3)} M TL kadar ayrışabilir, çünkü her fark iki işlenenini basıldığı "
          "haneye yuvarlayıp çıkarıyor. Eşitliğin kendisi ham değerler üstünde korunumla sınanıyor.")
    bas = ["kol", "yol", "katkı farkı", "ciro farkı"]
    sat = []
    for kol in ("E2a", "E2b", "E3"):
        for yol in v.yollar:
            kf = fark(katki_mtl(v, yol, TOPLAM, "E1"), katki_mtl(v, yol, TOPLAM, kol), 2)
            cf = fark(mtl(TOP(v, yol, "E1")["olcutler"]["ciro_toplam"]),
                      mtl(TOP(v, yol, kol)["olcutler"]["ciro_toplam"]), 2)
            sat.append([f"{kol} − E1", s(int(yol)), isaretli(kf, 2), isaretli(cf, 2)])
            kor(ek, "PARA/aynı mal·katkı farkı ciro farkına birebir eşit",
                f"yol {yol} {kol} − E1: HAM katkı farkı = HAM ciro farkı (arz bayt denki; basılan "
                "pencerenin bıraktığı boşluğu kapatır)",
                yakin(ham_katki(v, yol, TOPLAM, kol) - ham_katki(v, yol, TOPLAM, "E1"),
                      float(TOP(v, yol, kol)["olcutler"]["ciro_toplam"])
                      - float(TOP(v, yol, "E1")["olcutler"]["ciro_toplam"]), rtol=1e-9))
            kor(ek, "PARA/aynı mal·katkı farkı ciro farkına eşit",
                f"yol {yol} {kol} − E1: katkı farkı = ciro farkı (arz bayt denki olduğu için; "
                f"iki fark karşılaştırıldığı için pencere {s(fark_bandi(2), 3)} M TL)",
                abs(kf - cf) <= fark_bandi(2))
    tablo(bas, sat)


# ---------------------------------------------------------------------------
# KONTROL
# ---------------------------------------------------------------------------


def _kal(v: Veri) -> dict:
    if v.kalibrasyon is None:
        raise Eksik("kalibrasyon.json (python -m yasam_egrisi.oyun para)")
    return v.kalibrasyon


def secilen_deger(blok: dict, ad: str) -> float:
    """Kalibrasyonun seçtiği değer (`kural` → α, `tekduze` → oran)."""
    return blok["alfa"] if ad == "kural" else blok["oran"]


def kontrol_bolumu(v: Veri, ek: list) -> None:
    kal = _kal(v)
    print("`kural` kontrol kolu (K5/F5): eğriyi **hiç tüketmez**, bu yüzden koşu anahtarı eğri "
          "değişince değişmez ve (yol, sezon) başına tek koşudur. Eğri kollarının farkı bu tabana "
          "karşı değil E1'e karşı okunur; `kural` ızgaranın kendi gürültüsünü gösterir.")
    alfa = kal["kural"]["alfa"]
    print(f"  Kalibrasyonun α'sı: {oran3(alfa)}; tekdüze oran: {y(kal['tekduze']['oran'])} "
          f"(ölçüt: {kal['olcut']}).")

    alt("`kural` koşuları")
    bas = ["yol", "sezon", "α", "katkı (M TL)", "eğri alanı", "koşu adı"]
    sat = []
    sayi = 0
    for yol in v.yollar:
        for sezon in v.sezonlar:
            r = KURAL(v, yol, sezon)
            sayi += 1
            sat.append([s(int(yol)), sezon, oran3(r["parametreler"].get("alfa")),
                        s(mtl(r["olcutler"]["katki"]), 2), "yok" if "egri" not in r else r["egri"],
                        r["ad"]])
            etiket = f"yol {yol} {sezon}"
            kor(ek, "KONTROL/kural·eğri görmez", f"{etiket}: `kural` kaydı eğri taşımıyor",
                "egri" not in r and "egri_kimlik" not in r)
            kor(ek, "KONTROL/kural·α kalibrasyondan", f"{etiket}: koşunun α'sı kalibrasyonun α'sı",
                yakin(r["parametreler"].get("alfa"), alfa))
            kor(ek, "KONTROL/kural·kol etiketi", f"{etiket}: koşunun kolu `kural`",
                r["kol"] == sabitler.KONTROL)
            kor(ek, "KONTROL/kural·ölçüm kodu", f"{etiket}: `opt` koşularıyla aynı ölçüm kodu",
                r["olcum_kodu"] == OPT(v, yol, sezon, "E1")["olcum_kodu"])
    tablo(bas, sat)
    kor(ek, "KONTROL/kalibrasyon·ölçüm kodu", "kalibrasyon ızgarayla aynı ölçüm koduyla ölçülmüş",
        kal.get("olcum_kodu") == OPT(v, ANA_YOL, v.sezonlar[0], "E1")["olcum_kodu"])
    kor(ek, "KONTROL/kalibrasyon·ölçek", "kalibrasyon raporun ölçeğinde", kal.get("olcek") == v.olcek)

    alt("`kural` ile eğri kolları (iki sezon toplamı, M TL)")
    bas = ["yol", "kural", "E1", "E1 − kural", "E3", "E3 − kural"]
    sat = []
    for yol in v.yollar:
        kr, e1, e3 = (katki_mtl(v, yol, TOPLAM, k) for k in (sabitler.KONTROL, "E1", "E3"))
        sat.append([s(int(yol)), s(kr, 2), s(e1, 2), isaretli(fark(kr, e1, 2), 2), s(e3, 2),
                    isaretli(fark(kr, e3, 2), 2)])
    tablo(bas, sat)

    for ad, etiket, sutun, bicim in (("kural", "α (`kural` kolunun indirim derinliği katsayısı)",
                                      "α", oran3),
                                     ("tekduze", "tekdüze oran", "oran", lambda x: y(x))):
        blok = kal[ad]
        tab = [x for x in blok["tablo"] if x.get("gecerli") is not False]
        if not tab:
            raise Eksik(f"kalibrasyon {ad}: geçerli ızgara satırı yok")
        alt(f"kalibrasyon ızgarası — {etiket}")
        # En iyi **basılan** toplamla seçilir ve eşitlik ayırt edilmez (tur 4): `max` sessizce ilk
        # satırı alır, sonra `seçilen en iyi satır` korunumu o seçimi kayıttaki ham α ile
        # karşılaştırır — doğrulanamayan bir cümle ya da yanlış alarm.
        en_toplam = max(yuv(mtl(x["toplam"]), 2) for x in tab)
        en_iyiler = [x for x in tab if yuv(mtl(x["toplam"]), 2) == en_toplam]
        en_iyi = en_iyiler[0]
        sat = []
        for x in sorted(tab, key=lambda z: z["deger"]):
            d = fark(mtl(en_iyi["toplam"]), mtl(x["toplam"]), 2)
            pay = bolum(d, mtl(en_iyi["toplam"]), 2, 2)
            sat.append([bicim(x["deger"]), s(mtl(x["toplam"]), 2), isaretli(d, 2),
                        y(pay) if pay is not None else "—",
                        "seçilen" if yakin(x["deger"], secilen_deger(blok, ad)) else
                        ("en iyi (eşit)" if x in en_iyiler else "")])
        tablo([sutun, "iki kalibrasyon sezonunun toplamı (M TL)", "en iyiye fark", "payı", ""], sat)
        secilen = secilen_deger(blok, ad)
        if len(en_iyiler) > 1:
            print("  En yüksek toplam basılan hanede **eşit** ("
                  + " = ".join(bicim(x["deger"]) for x in en_iyiler)
                  + f"): basılan sayılar bu değerleri ayırmıyor, seçilen {bicim(secilen)} onların "
                    "arasından geliyor ve rapor eşitliği kırmıyor.")
        kor(ek, "KONTROL/kalibrasyon·seçilen en iyi satır",
            f"{ad}: seçilen değer basılan en yüksek toplamı veren (eşitse onlardan biri) satır",
            any(yakin(x["deger"], secilen) for x in en_iyiler))
        kor(ek, "KONTROL/kalibrasyon·ızgara satır sayısı",
            f"{ad}: ızgarada en az üç değer var (iç nokta seçilebilsin)", len(tab) >= 3)
        kor(ek, "KONTROL/kalibrasyon·ızgara değerleri tekil",
            f"{ad}: ızgarada aynı değer iki kez yok",
            len({x["deger"] for x in tab}) == len(tab))
        # Yayımlanacak iddia: kayıttaki boolean'a güvenmek yerine **basılan** ızgaradan hesaplanır
        degerler = sorted(x["deger"] for x in tab)
        ucta = not (degerler[0] < secilen < degerler[-1])
        kor(ek, "KONTROL/kalibrasyon·ızgara ucunda değil",
            f"{ad}: seçilen {bicim(secilen)} basılan ızgaranın ucunda değil "
            f"(en küçük {bicim(degerler[0])}, en büyük {bicim(degerler[-1])})", not ucta)
        kor(ek, "KONTROL/kalibrasyon·ızgara ucu kaydıyla uyumlu",
            f"{ad}: kayıttaki `izgara_ucunda` basılan ızgaradan hesaplananla aynı",
            bool(blok.get("izgara_ucunda")) == ucta)
        kalan = [x for x in tab if x not in en_iyiler]
        ikinci = (max(kalan, key=lambda x: yuv(mtl(x["toplam"]), 2)) if kalan else en_iyiler[-1])
        aralik = fark(mtl(ikinci["toplam"]), mtl(en_iyi["toplam"]), 2)
        oran = bolum(aralik, mtl(en_iyi["toplam"]), 2, 2)
        print(f"  Tablo **düz**: en iyi ({bicim(en_iyi['deger'])}) ile ikinci "
              f"({bicim(ikinci['deger'])}) arasındaki fark {s(aralik, 2)} M TL, yani {y(oran)}. "
              "Kalibrasyon bir değer **seçti**; o değerin doğru olduğunu göstermedi.")


# ---------------------------------------------------------------------------
# SINIRLAR
# ---------------------------------------------------------------------------


def _en_iyi_kollar(v: Veri, sezon: str) -> list[str]:
    """Bir sezonun ölçüt başına en iyi kolları (DOĞRULUK'un bastığı tabloyla **aynı** hesap: ölçüt
    listesi `EN_IYI_KRITERLERI`, tek kaynak). Basılan hanede eşit kollar `"E2a = E2b"` gibi tek bir
    dizgede birleşir, yani o ölçüt hemfikirlik saymaz."""
    return [" = ".join(_en_iyi(v, ANA_YOL, sezon, [k for k in KOLLAR if k != "E3"], alan,
                               uzaklik)[0])
            for alan, _etiket, uzaklik in EN_IYI_KRITERLERI]


def sinirlar_bolumu(v: Veri, ek: list) -> None:
    sezon = v.sezonlar[0]
    e0 = SAT(v, ANA_YOL, sezon, "E0")
    e1 = SAT(v, ANA_YOL, sezon, "E1")
    kuy = KOL(v, ANA_YOL, sezon, "E1")["kuyruk"]
    print("1. **Eğrinin biçimi bu veri setinde hediye** (F2): gizli gerçeğin eğilimi okunabiliyor ve "
          "kahin kolu (E3) kurulabiliyor. Gerçek hayatta kimsenin elinde yok; bu yüzden E3 bir hedef "
          "değil, üst sınırdır.")
    print("2. **WAPE asimetriktir**: fazla tahmin sınırsız, eksik tahmin en çok 1 cezalanır. "
          f"{sezon} yol {s(ANA_YOL)}'da E0 eksik tahmin ediyor (evre 1 yanlılığı "
          f"{oran3(e0['yanlilik_evre1'])}), E1 fazla ({oran3(e1['yanlilik_evre1'])}); bu yüzden her "
          "E0 karşılaştırması simetrik sütunla **birlikte** okunur "
          f"(E0 {oran3(e0['wape'])} | {oran3(e0['simetrik_wape'])}, "
          f"E1 {oran3(e1['wape'])} | {oran3(e1['simetrik_wape'])}).")
    # İddia **hücre başına** hemfikirlik: sezonların birleşimine bakmak, her hücresi hemfikir ama
    # sezonları farklı kol seçen bir ölçümde "ölçütler aynı sıraya koymuyor" bastırırdı — DOĞRULUK o
    # hücrelerde tersini söylerken (tur 2 bulgu 1).
    hucreler = {z: _en_iyi_kollar(v, z) for z in v.sezonlar}
    # Üç ayrı durum: dört ölçüt **tek** bir seçim mi veriyor; o seçim bir **eşitlik** mi; hangi
    # hücrelerde ölçütler gerçekten **ayrı** kolları seçiyor
    tek_secim = {z: len(set(x)) == 1 for z, x in hucreler.items()}
    esitlikli = {z: tek_secim[z] and " = " in x[0] for z, x in hucreler.items()}
    hepsi_tek = all(tek_secim.values())
    hepsi_hemfikir = hepsi_tek and not any(esitlikli.values())
    # Seçim dizgeleri eşitlikte `"E2a = E2b"` olabiliyor: kol listesi **kollardan** kurulmalı,
    # yoksa "en iyi çıkan kollar: E2a, E2a = E2b, E2b" gibi okunamaz bir liste basılır
    kollar = sorted({k for x in hucreler.values() for secim in x for k in secim.split(" = ")})
    if hepsi_hemfikir and len(kollar) == 1:
        print(f"3. **Ölçülen bütün hücrelerde dört ölçütün de en iyisi aynı kol ({kollar[0]})**: bu "
              "veride ölçütler aynı sıraya koyuyor. Rapor yine tek ölçütle bir üstünlük satırı "
              "kurmuyor — ölçütlerin karakteri farklı (biri asimetrik, biri simetrik, biri geç evre, "
              "biri kuyruk) ve sıra başka bir veride ayrışabilir; DOĞRULUK'taki sütunlar birlikte "
              "okunur.")
    elif hepsi_hemfikir:
        secim = " · ".join(f"{SEZON_ADLARI[z]} → {x[0]}" for z, x in hucreler.items())
        print(f"3. **Her hücrede dört ölçüt aynı kolu seçiyor, ama hücreler farklı kolları seçiyor** "
              f"({secim}): ölçütler bir hücre içinde ayrışmıyor, hücreler arasında ayrışıyor. Rapor "
              "yine tek ölçütle bir üstünlük satırı kurmuyor; DOĞRULUK'taki sütunlar birlikte okunur.")
    elif hepsi_tek:
        # Hemfikirlik eşitlik yüzünden bozuldu: ölçütler aynı sıraya KOYUYOR, yalnız iki kolu
        # ayırmıyor. Eski kod burada boş bir sezon listesiyle "aynı sıraya koymuyor" basıyordu.
        secim = " · ".join(f"{SEZON_ADLARI[z]} → {x[0]}" for z, x in hucreler.items())
        print("3. **Ölçütler aynı sıraya koyuyor ama iki kolu ayırmıyor** "
              f"({secim}): dört ölçütün en iyisi her hücrede aynı, ama o seçim basılan hanede "
              "**eşit** iki kol. Bu bir sıralama değil, bir ayırt edememe: rapor tek ölçütle bir "
              "üstünlük satırı kurmadığı gibi eşitliği de kırmıyor.")
    else:
        ayri = [SEZON_ADLARI[z] for z, x in hucreler.items() if len(set(x)) > 1]
        ayrisan = ", ".join(ayri)
        hucre_sozu = "hücresinde" if len(ayri) == 1 else "hücrelerinde"
        print("3. **İki düzeltme birbirine baskın değil**: ölçütler onları aynı sıraya koymuyor "
              f"({ayrisan} {hucre_sozu} ölçütler ayrı kolları seçiyor; ölçülen hücrelerde en iyi çıkan "
              f"kollar: {', '.join(kollar)}). Rapor ölçüt başına en iyi kolu ayrı basar; tek ölçütle "
              "kurulmuş bir üstünlük satırı yok.")
    print("4. **Ayrıştırma gerçeğin bileşimidir**, kolun hatasının yeri değil (Görev 6 bulgusu): "
          "kollar tek eğri üretir, hatayı bileşenlere paylaştırmanın dürüst yolu yok.")
    print("5. **Evre ÷ pencere kuralı** tanı notunun AW24 karar gününden türetildi ve SS25'e "
          "ölçülmeden uygulandı; KEŞİF'teki λ0 payları o kuralın her sezonda ne kadar talep gördüğünü "
          "ölçer.")
    print(f"6. **Kuyruk hafif**: lansmandan {s(olcutler.KUYRUK_HAFTASI)}. hafta ve sonrası "
          f"{sezon} yol {s(ANA_YOL)}'da λ0 ağırlığının yalnız {y(kuy['agirlik_payi'])}'ı "
          f"({s(int(kuy['n']))} grup-hafta çifti). Kuyruk satırı bu yüzden **ağırlıksız** verilir ve "
          "birleşik ölçütü hemen hiç hareket ettirmez.")
    print("7. **Maruziyetin sınırı**: option'ın kendi bedenlerinin stoksuzluğu maruziyete girmez "
          "(o hücrenin kendi sansürü) ve maruziyetten bağımsız ikame akışı ölçülemez.")
    # Büyüklük iddiası burada **tekrarlanmaz**: sayı KONTROL'de basılı ve orada hesaplanıyor.
    # Burada bir mertebe yazmak, raporun başka bir satırıyla karşılaştırılamayan ikinci bir iddia olur.
    print("8. **Kalibrasyon düz**: KONTROL'deki α ızgarasında en iyi ile ikincinin farkı (M TL ve "
          "yüzde olarak) orada basılı; `kural` kolunun α'sı seçildi, bulunmadı.")
    e3_farklari = [fark(katki_mtl(v, p, TOPLAM, "E1"), katki_mtl(v, p, TOPLAM, "E3"), 2)
                   for p in v.yollar]
    e3_med = medyan(e3_farklari, 2)
    e3_ayni = sum(1 for x in e3_farklari if isaret(x) == isaret(e3_med))
    if isaret(e3_med) == "-":
        print(f"8b. **Doğruluk ile para aynı yöne gitmiyor**: E3 tanım gereği hatasız (DOĞRULUK'ta "
              f"WAPE 0) ama PARA'da E1'in **altında** ({isaretli(e3_med, 2)} M TL, "
              f"{s(e3_ayni)}/{s(len(e3_farklari))} yolda aynı yönde). Bu vakanın ölçtüğü şey "
              "\"eğriyi doğru okumak bu karar zincirinde para kazandırır mı\" sorusudur ve ölçülen "
              "cevap hayır; doğruluk sıralamasından para sıralaması çıkarılamaz.")
    else:
        print(f"8b. **Doğruluk ve para**: E3'ün katkı farkı {isaretli(e3_med, 2)} M TL "
              f"({s(e3_ayni)}/{s(len(e3_farklari))} yolda aynı yönde); doğruluk sıralamasıyla para "
              "sıralamasının uyumu bu tek sayıdan çıkarılamaz, PARA bölümündeki tabloyla okunur.")
    print("9. **Para ölçümü İndirim Takvimi'nin `opt` koluna bağlıdır**: eğri oraya enjekte edilir, "
          "karar o vakanın kuralıyla verilir. Başka bir karar zincirinde (alım planı, RPT) aynı eğri "
          "farklı para üretir; bu rapor onu ölçmez.")
    print("10. **Yollar bir dağılım değildir**: beş talep yolu aynı dünyanın beş çekilişidir, "
          "güven aralığı değil. Rapor bu yüzden yol medyanını ve kaç yolda aynı yönde olduğunu basar.")
    kor(ek, "SINIRLAR/asimetri·E0 eksik tahmin ediyor",
        f"{sezon}: E0 evre 1 yanlılığı 1'in altında (eksik tahmin), E1 üstünde",
        e0["yanlilik_evre1"] < 1.0 < e1["yanlilik_evre1"])
    kor(ek, "SINIRLAR/kuyruk·hafif", f"{sezon}: kuyruk λ0 payı %5'in altında",
        kuy["agirlik_payi"] < 0.05)
    kor(ek, "SINIRLAR/kuyruk·ağırlıksız sayılar var",
        f"{sezon}: kuyruk satırı ağırlıksız medyan ve ortalama taşıyor",
        kuy.get("medyan") is not None and kuy.get("ort_mutlak") is not None)

    alt("anlatı varsayımları (veriden gelmeyen tanımlar)")
    for ad, metin in ANLATI_VARSAYIMLARI.items():
        print(f"  {ad}: {metin}")

    alt("korunum")
    ornek, tur, siniflar = korunum(ek, taban=not v.taslak)
    kirilim = " · ".join(f"{s(siniflar[a])} {SINIFLAR[a]}" for a in SINIFLAR if a in siniflar)
    print(f"  {s(ornek)} denetim tuttu ({s(tur)} ayrık korunum türü, {s(ornek)} örnek): basılan "
          "toplamların ve oranların kendi içinde tutarlılığı, çapraz kaynaklar (analiz.json ↔ "
          "oyun.json, doğruluk satırı ↔ kırılım, bedel kaydı ↔ basılan katkılar), koşu sözleşmeleri, "
          "aynı mal (arz kollar arası birebir) ve kalibrasyonun seçtiği değer.")
    print(f"  Türlerin sınıfları: {kirilim}. Tür sayısının tamamı **bağımsız kimlik olarak "
          f"okunmamalı**: yalnız {s(siniflar.get('kimlik', 0))} tanesi bağımsız üretilmiş iki değeri "
          "karşılaştırıyor.")
    print("  Sınıf tanımları:")
    for ad, etiket in SINIFLAR.items():
        print(f"    {etiket}: {SINIF_TANIMLARI[ad]}")
    print(f"  Taban: en az {s(KORUNUM_TUR_TABANI)} ayrık tür ve {s(KORUNUM_TABANI)} örnek; tabanı "
          "`korunum()` zorlar, rapor tutmazsa basılmaz. Bir tür birçok hücrede koşar (ör. kapsam "
          "denetimi bütün doğruluk satırlarında): sayım bu yüzden iki sayıdır.")
    print("  Her fark satırı aynı raporda basılı iki sayıdan elle yeniden hesaplanabilir "
          "(para iki ondalık M TL, ölçüt oranları üç ondalık).")


# ---------------------------------------------------------------------------
# Gövde ve CLI
# ---------------------------------------------------------------------------

BOLUMLER = [("KEŞİF", kesif_bolumu), ("DOĞRULUK", dogruluk_bolumu), ("SAHNE", sahne_bolumu),
            ("AYRIŞTIRMA", ayristirma_bolumu), ("PARA", para_bolumu), ("KONTROL", kontrol_bolumu),
            ("SINIRLAR", sinirlar_bolumu)]


def govde(v: Veri) -> None:
    """Bütün bölümler sırasıyla; korunum sayımı SINIRLAR'ın sonunda (tutmazsa `AssertionError`).
    Taslakta `Eksik` veren bölüm atlanır ve korunum sayımı yapılmaz."""
    print("Ürün Yaşam Eğrisi — v4 raporu. Kaynak: cikti/oyun.json (python -m yasam_egrisi.oyun "
          "dogruluk / para), cikti/analiz.json (python analiz.py), cikti/kalibrasyon.json, "
          f"cikti/{hikaye.SAHNE_ADI} (python -m yasam_egrisi.hikaye).")
    print(f"Ölçek {v.olcek}; kollar {', '.join(KOLLAR)}; para kolları {', '.join(PARA_KOLLARI)} "
          f"(E0 para kolu değildir: naif yol, yayımlanacak öneri değil); tüketici "
          f"`{sabitler.TUKETICI}`, kontrol `{sabitler.KONTROL}`.")
    ek: list = []
    atlanan = []
    for ad, islev in BOLUMLER:
        baslik(ad)
        try:
            islev(v, ek)
        except Eksik as e:
            if not v.taslak:
                raise
            print(f"  [eksik: {'; '.join(e.neler)}]")
            atlanan.append(ad)
    if v.taslak:
        print(f"\nTASLAK: {s(len(v.eksik))} eksik ya da eski girdi, {s(len(atlanan))} bölüm atlandı "
              "(bu çıktı yazılara kaynak olamaz):")
        for e in v.eksik:
            print(f"  {e}")
        if "SINIRLAR" in atlanan:
            return
        return
    korunum(ek)                      # kesin kipte taban da zorlanır


def rapor_yolu(ortam, taslak: bool = False) -> Path:
    """Raporun dosyası: kesin kipte `cikti/rapor.txt`, taslakta `cikti/rapor-taslak.txt`. Taslak
    **asla** kesin raporun yoluna yazmaz (sayı denetimi orayı okuyor)."""
    return Path(ortam.cikti) / (TASLAK_ADI if taslak else RAPOR_ADI)


def yaz(ortam=None, taslak: bool = False) -> str:
    """Raporu üretir, dosyasına yazar (`rapor_yolu`) ve metni döner. Korunum tutmazsa
    `AssertionError`, girdi eksikse `Eksik` (kesin kipte) ve **dosya yazılmaz**.

    Yazım atomiktir: önce geçici dosya, sonra `os.replace`. Yarım yazılmış bir rapor sayı
    denetiminin okuduğu yolda durur ve hayatta kalan ön ekindeki her sayıyı onaylar; yer
    değiştirme patlarsa önceki rapor olduğu gibi kalır (`analiz.yaz`'ın kalıbı)."""
    ortam = ortam or ortam_modulu.kur()
    v = hazirla(ortam, taslak=taslak)
    metin = io.StringIO()
    with contextlib.redirect_stdout(metin):
        govde(v)
    icerik = metin.getvalue()
    hedef = rapor_yolu(ortam, taslak)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_name(f".{hedef.name}.{os.getpid()}.yaziliyor")
    try:
        gecici.write_text(icerik, encoding="utf-8")
        os.replace(gecici, hedef)
    finally:
        # `os.replace` başarılıysa geçici yoktur; patlarsa artığı burada siliyoruz (yoksa yarıda
        # kesilen her koşum PID adlı bir dosya bırakır). `missing_ok`: iki dal da sessiz geçer.
        gecici.unlink(missing_ok=True)
    return icerik


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rapor.py", description=__doc__.split("\n")[0])
    p.add_argument("--taslak", action="store_true", help="eksik ya da eski girdiyle biçim denetimi")
    p.add_argument("--kucuk", action="store_true", help="KÜÇÜK ölçeğin çıktıları (her zaman taslak)")
    a = p.parse_args(argv)
    # `oyun._ortam` KÜÇÜK ölçekte `cikti/kucuk`a bakar (ızgaranın yazdığı yer); TAM'da `cikti`
    ortam = oyun._ortam("kucuk") if a.kucuk else ortam_modulu.kur()
    taslak = a.taslak or a.kucuk
    try:
        metin = yaz(ortam, taslak=taslak)
    except Eksik as e:
        print("Eksik:\n  " + "\n  ".join(e.neler), file=sys.stderr)
        return 1
    except AssertionError as e:
        print(e, file=sys.stderr)
        return 1
    sys.stdout.write(metin)
    print(f"\n({rapor_yolu(ortam, taslak)} yazıldı)", file=sys.stderr)
    if taslak:
        print("TASLAK: bu çıktı yazılara kaynak olamaz; sayı denetimi onu reddeder.", file=sys.stderr)
    return 2 if taslak else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

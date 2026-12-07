"""Lojistik katmaninin sabitleri (girdi yollari, tohum, pencere, olcek)."""

from pathlib import Path
from typing import Literal

import pandas as pd

from perakende_veri.v4 import sabitler as a_sabitler

LOJ_TOHUM = 2027  # v4 2026, CRM 4242 ile karismaz
YOLLAR = (0, 1, 2, 3, 4)  # yol 0 yayimlanan dunyadir
PENCERE = (pd.Timestamp("2023-01-02"), pd.Timestamp("2025-12-29"))  # iki uc dahil
KUCUK_SEHIRLER = ("İstanbul", "Ankara", "Erzurum")

CIKTI_DIZINI = a_sabitler.CIKTI_DIZINI.parent / "v4_lojistik"
DUCKDB_ADI = "lumoda-v4-lojistik.duckdb"

GIRDI_V4 = a_sabitler.CIKTI_DIZINI / "perakende.duckdb"
GIRDI_CRM = a_sabitler.CIKTI_DIZINI.parent / "v4_crm" / "lumoda-v4-crm.duckdb"

# Katmanin asla degistirmeyecegi yayimlanmis dosyalar (parmak izi testi).
YAYIMLANAN_DOSYALAR: tuple[Path, ...] = (
    GIRDI_V4,
    GIRDI_CRM,
    a_sabitler.CIKTI_DIZINI.parent / "lumoda-v4.duckdb",
)

Olcek = Literal["tam", "kucuk"]

# --- Urun fizigi, koli ve palet (fizik.py) ---------------------------------
# alt kategori -> (taban hacim dm3, taban agirlik kg, katlanabilir, askili).
# Taban, orta bedenin KATLANMIS / paketlenmis halidir (poset ici, kutusuz).
# Gerekce: katlanmis bir tisort ~30x25x2 cm = 1,5 dm3; kazak ve sweatshirt
# kalin orguyle 2-3 kati; mont, trenckot ve canta katlansa da hacimlidir.
# Askili (ceket, elbise, trenckot, mont) giysi kolide yatik tasinir ama
# kirisikligi onlemek icin hacim payi yuksektir. Katlanamayanlar (canta,
# kemer) sert/yuvarlak oldugu icin sikistirilamaz.
# Depo cikisli ortalama adet hacmi 1,5-4,5 dm3 bandinda kalmali (sevkiyat
# agirligi tisort, jean, kazak, gomlek gibi hacimli olmayan gruplarda toplanir).
ALT_KATEGORI_FIZIK: dict[str, tuple[float, float, bool, bool]] = {
    "Bluz": (1.4, 0.18, True, False),
    "Ceket": (5.0, 0.80, True, True),
    "Elbise": (2.4, 0.35, True, True),
    "Etek": (1.5, 0.25, True, False),
    "Gömlek": (1.8, 0.25, True, False),
    "Jean": (3.2, 0.65, True, False),
    "Kazak": (3.0, 0.45, True, False),
    "Kemer": (0.5, 0.15, False, False),
    "Mont": (9.0, 1.10, True, True),
    "Pantolon": (2.6, 0.45, True, False),
    "Sweatshirt": (3.6, 0.55, True, False),
    "Tişört": (1.3, 0.18, True, False),
    "Trençkot": (6.5, 0.90, True, True),
    "Tulum": (3.0, 0.50, True, False),
    "Çanta": (6.0, 0.70, False, False),
    "Şal": (0.9, 0.12, True, False),
    "Şort": (1.2, 0.22, True, False),
}
# Orta beden 1,0; her beden_sira basamagi hacim ve agirliga +%6 (XS..XL arasi ~%48).
BEDEN_CARPANI_ADIM = 0.06
FIZIK_GURULTU = 0.10  # option basina tek cekilis, +-%10 (kumas/kalip farki)

# koli tipi -> (en cm, boy cm, yukseklik cm, max kg, birim TL). Perakende
# kolilerinin yaygin olculeri; birim fiyat bos koli maliyeti (2025 TL).
KOLI_TIPLERI: dict[str, tuple[float, float, float, float, float]] = {
    "Küçük": (40, 30, 25, 10, 14.0),
    "Orta": (50, 40, 30, 15, 22.0),
    "Büyük": (60, 40, 40, 20, 31.0),
    "Çok Büyük": (80, 50, 40, 25, 48.0),
}
LUMODA_KOLI = "Büyük"  # Lumoda'nin orta-buyuk kolisi (spec §5)
LUMODA_KOLI_DOLULUK = 0.80  # eli ile doldurulan kolide kullanilabilir hacim payi

# (tip, taban en cm, taban boy cm, yuk yuksekligi cm, max kg): EUR palet.
PALET = ("EUR", 120, 80, 180, 1000)


def _palet_basina_koli() -> int:
    """Kurucu olcuden: tabana sigan koli x kat sayisi, agirlik sinirina da bakar."""
    _, pen, pboy, pyuk, pkg = PALET
    en, boy, yuk, kg, _ = KOLI_TIPLERI[LUMODA_KOLI]
    taban = max((pen // en) * (pboy // boy), (pen // boy) * (pboy // en))
    hacimce = int(taban * (pyuk // yuk))
    return int(min(hacimce, pkg // kg))


PALET_BASINA_KOLI = _palet_basina_koli()


# --- Tasima modeli (tasima.py) ---------------------------------------------
# Maliyetler TL, 2026 Turkiye. Yer tutucu degil ama kesin de degil: sonraki
# gorev gerceklik bantlarina (spec §7) gore ayarlar; degerler yalniz burada.
# Dayanak: mazot ~60 TL/L (2026 varsayimi, 2025'te ~50-55), asgari ucret
# brut isveren maliyeti ~38 bin TL/ay; tir/kamyon soforu asgarinin ~1,5 kati
# = ~57 bin TL / 195 sa ≈ 300 TL/sa; kamyonet soforu daha dusuk.
# km_tl: yakit (L/100km x 60 TL) + lastik, bakim, yag payi.
#   kamyonet ~10 L/100  -> 6,0 + 2,5 = 8,5;  kamyon ~22 L/100 -> 13,2 + 3,8 = 17;
#   tir ~32 L/100 -> 19,2 + 5,8 = 25.
# sefer_tl: sefer basina sabit pay (amortisman, sigorta, filo yonetimi, kopru
#   ve otoyol, yukleme rampasi bekleme). Kucuk arac ucuz.
# hiz_carpani: kamyon referans 1,0 (HIZ_YOL); kamyonet 1,15 (hizli limit, kolay
#   park), tir 0,95 (hiz limiti 80, agir yuk).
# hacim_m3/palet/agirlik_kg: kullanilabilir ic hacim; boy_m kasa boyu.
# palet: kasa tabanina tek katli EUR palet (120 x 80). Kamyon 7,5 m x 2,45 m kasa:
#   boyuna 6 sira x enine 3 = 18 palet (45 m3 hacimle tutarli; Gorev 12'ye kadar 14'tu,
#   kasa olcusuyle celisiyordu). Tir 13,6 m: 33. Kamyonet 4,2 m kasa ~1,7 m ic yukseklik:
#   180 cm yuklu palet ayakta sigmaz, alcak yuklenir; 4 palet karsiligi.
# arac tipi -> (palet, hacim_m3, agirlik_kg, km_tl, sefer_tl, surucu_saat_tl,
#               hiz_carpani, boy_m)
ARAC_TIPLERI: dict[str, tuple[int, float, float, float, float, float, float, float]] = {
    "kamyonet": (4, 14.0, 1200.0, 8.5, 300.0, 240.0, 1.15, 4.2),
    "kamyon": (18, 45.0, 8000.0, 17.0, 700.0, 300.0, 1.00, 7.5),
    "tir": (33, 90.0, 24000.0, 25.0, 1200.0, 330.0, 0.95, 13.6),
}
# Kiralik arac (gunluk spot/aylik sozlesmesiz): sefer_tl x prim. Piyasada
# spot kiralama sahip olmaya gore ~%30-40 pahalidir.
KIRALIK_PRIM = 1.35
# Ozel filo sayisi (tip basina). Bir gunde bunu asan seferler kiralik sayilir.
# Filo pazartesi tepesinin ~3/4'unu karsilar, kalan kiralanir (giyim perakendesinde
# yaygin: tepe gune gore filo kurulmaz). TAM'da pazartesi ~16 kamyon ve ~11 kamyonet
# seferi cikar; kamyon 12, kamyonet 8 (Gorev 12'ye kadar 10 ve 6: pazartesi seferlerinin
# ~%40'i kiralikti).
OZ_FILO: dict[str, int] = {"kamyonet": 8, "kamyon": 12, "tir": 4}

# Sehir ici/yol hizlari (km/sa, kamyon referansi).
SEHIR_ICI_KM = 30  # bu kadar km'lik ilk dilim sehir ici hizla gidilir
HIZ_SEHIR_ICI = 25
HIZ_YOL = 70  # TIR/kamyon otoyol ortalamasi (mola harici)

# Yol kivrim katsayisi (yol km / buyuk cember km), magaza.bolge'ye gore.
# Gercek: Gebze-Ankara ~430 km yol / ~306 km havadan = 1,4; Gebze-Erzurum
# ~1.300 km / ~1.008 km = 1,3. Ic Anadolu ve Karadeniz'de daha kivrimli yol.
# Aralik dar tutulur (1,30-1,40): iki bolgenin ortalamasi alinan mesafede
# ucgen esitsizligi %5 icinde kalir (1,40 / 1,35 = 1,037).
KIVRIM: dict[str, float] = {
    "Marmara": 1.30,
    "Ege": 1.30,
    "Akdeniz": 1.35,
    "İç Anadolu": 1.40,
    "Karadeniz": 1.40,
    "Doğu Anadolu": 1.35,
    "Güneydoğu Anadolu": 1.35,
}
DEPO_BOLGE = "Marmara"  # Gebze

# Depo -> magaza transit gunu = 1 + (hava_km > 300) + (hava_km > 800); hava_km
# BUYUK CEMBER (haversine) uzakligidir (v4/dunya.py'deki yayimlanan kural).
# Yayimlanan veride her mağaza icin sabit; test dogrular.
TRANSIT_ESIKLERI_KM = (300, 800)

# Lumoda bu YOL km'sinden ote magazalari parsiyel (palet basina) tasir.
# Secim (Gorev 6'da 1.000'den 830'a indi): yol 0'da (yayimlanan dunya)
# Lumoda'nin her durağı yayimlanan varis gunune dusmeli (spec §6, sert test).
# 1.000 km esikte yol 0'da tek bir Mersin (~837-840 km) rotasi kayar: ~765 dk
# planli surus, tek bacakli trafik cekilisiyle (~1,4x) 1.080 dk'yi asar ve
# ikinci 11 saatlik dinlenme varisi gece yarisinin otesine iter. 830, bu
# kaymayi gideren en buyuk 10'luk degerdir (840 Mersin'i rotali birakir).
# Boylece Mersin, Adana (~877) ve Sivas (~883) parsiyel; Kayseri (~764),
# Samsun (~785) ve daha yakinlar rotali. 3 gunluk transit grubu (yolda
# >= ~1.080 km, Erzurum ~1.340) parsiyel; Ankara (~410), Istanbul (<120) rotali.
# Obur yollarda (1-4) Lumoda'nin uzun yol rotalari kayabilir (olcumde Kayseri,
# yol basina 0-1 teslimat); spec §6 geregi bunlar ihlal sayilir, hata degil.
PARSIYEL_ESIK_KM = 830

# Parsiyel tarife: (yol km alt, ust, palet basi TL). Turkiye parsiyel palet
# fiyatlari 2026: ~900 TL sehir ici/bolge, ~1.500 yarim ulke, ~3.800 Dogu.
PARSIYEL_TARIFE: tuple[tuple[float, float, float], ...] = (
    (0, 150, 900.0),
    (150, 400, 1500.0),
    (400, 800, 2200.0),
    (800, 1300, 3000.0),
    (1300, float("inf"), 3800.0),
)

# Surucu kurali (AB 561/2006 ile uyumlu, dakika): 4,5 sa kesintisiz surus
# sonra 45 dk mola; gunluk 9 sa surus; 11 sa gunluk dinlenme; haftalik 56 sa.
SURUCU_KURALI = {
    "kesintisiz_surus_dk": 270,
    "mola_dk": 45,
    "gunluk_surus_dk": 540,
    "gunluk_dinlenme_dk": 660,
    "haftalik_surus_dk": 3360,
}

# Magaza teslim penceresi (gun ici dk). tip -> (taban baslangic, taban genislik,
# kaydirma +-dk, genislik kaydirma +-dk, bosaltma sabit dk, palet basi dk,
# rampa olasiligi, olasi max arac tipleri (olasiliklarla)).
# AVM: acilis (10:00) oncesi sabah penceresi, rampali, kamyon. Taban 06:00-10:00: AVM'nin
# servis girisi magazaya mali acilisa kadar alir (Gorev 12'ye kadar taban 09:00'da
# kapaniyordu, acilistan bir saat once; Lumoda'nin zamaninda payi bandin altindaydi).
# Cadde: gun boyu genis, rampasiz sokak boşaltmasi (yavas), kamyon/kamyonet.
# Outlet: orta, rampali, genis otopark: tir girebilir.
TESLIM_TIPI: dict[str, tuple] = {
    "AVM": (360, 240, 30, 15, 25, 8.0, 0.9, (("kamyon", 1.0),)),
    "Cadde": (480, 540, 60, 60, 12, 12.0, 0.2, (("kamyon", 0.7), ("kamyonet", 0.3))),
    "Outlet": (420, 360, 30, 30, 20, 7.0, 0.9, (("tir", 0.6), ("kamyon", 0.4))),
}
# Tip basina pencerenin en gec bitisi (gun ici dk): AVM magazasi mali acilistan (10:00)
# sonra almaz; kaydirilan pencere bunu asarsa acilista kapanir (cekilisler degismez).
PENCERE_EN_GEC_DK: dict[str, int] = {"AVM": 10 * 60}

# --- Rota (rota.py) ---------------------------------------------------------
# Lumoda ilk duraga yayimlanan varis gunu sabah 06:00'da varmayi planlar
# (pencere gozetilmez; sahada "ilk magaza acilistan once" kalibi). En erken
# pencere 05:30-06:30 arasinda acilir. Yol 0'da butun varislarin yayimlanan
# gune dusmesi icin sabah erken olmasi gun icinde 18 saatlik pay birakir.
LUMODA_ILK_VARIS_DK = 6 * 60
# Depo hazir saati: gunun toplamasi ve yuklemesi biter, arac `tarih` gunu
# 18:00'den once kalkamaz (her plan icin; olcum motoru dogrular). Yayimlanan
# transitte Lumoda'nin geri hesapli kalkisi bunu hic baglamaz (Istanbul ertesi
# gun ~04:20, Ankara ertesi gun ~22:00 kalkar).
DEPO_HAZIR_DK = 18 * 60

# --- Gebze deposu (depo.py) -------------------------------------------------
# Koordinat sistemi (metre): x binanin batisindan doguya, y ON ara koridorun
# (sevk tarafi) eksenini 0 alip arkaya dogru. Koridorlar y yonunde uzanir, iki
# ucta (y = 0 ve y = KORIDOR_BOYU_M) bina boyunca ara koridor gecer. Sevk
# hazirlik, iade isleme, mal kabul ve rampa on ara koridorun onunde (y < 0).
# Toplama koridorlari batida, rezerv koridorlari onlarin dogusundadir; ikisi
# AYNI koridor ailesidir ve ayni iki ara koridoru paylasir.
DEPO_KORIDOR_ARALIGI_M = 3.0  # koridor ekseninden eksenine (raf + yaya yolu)
# Toplama: raf goz = 1,4 m genis bay, bay basina seviye x 2 goz (sol/sag raf).
TOPLAMA_KORIDOR = 16
TOPLAMA_RAF = 26  # koridor basina bay (26 x 1,4 = 36,4 m)
TOPLAMA_BAY_M = 1.4
TOPLAMA_SEVIYE = 4  # 1 = zemin; gizli arama suresi seviyeyle artar
TOPLAMA_GOZ = 2  # sol ve sag raf
TOPLAMA_GOZ_DM3 = 280.0  # 1,4 m x 0,5 m derin x 0,4 m yuksek
# Rezerv: palet gozleri (1,2 x 0,8 x 1,5 m), bay 2,8 m = tarafta iki palet.
REZERV_KORIDOR = 14
REZERV_RAF = 13  # 13 x 2,8 = 36,4 m (toplama koridoruyla ayni boy)
REZERV_BAY_M = 2.8
REZERV_SEVIYE = 4
REZERV_GOZ = 4  # sol 2 + sag 2 palet
REZERV_GOZ_DM3 = 1440.0
DEPO_KORIDOR_BOYU_M = round(TOPLAMA_RAF * TOPLAMA_BAY_M, 6)
# Bolge dikdortgenleri: bolge -> (x0, y0, x1, y1). Toplama 0..48 m, rezerv 48..90 m.
_TOP_X1 = TOPLAMA_KORIDOR * DEPO_KORIDOR_ARALIGI_M
_REZ_X1 = _TOP_X1 + REZERV_KORIDOR * DEPO_KORIDOR_ARALIGI_M
DEPO_BOLGELERI: dict[str, tuple[float, float, float, float]] = {
    "toplama": (0.0, 0.0, _TOP_X1, DEPO_KORIDOR_BOYU_M),
    "rezerv": (_TOP_X1, 0.0, _REZ_X1, DEPO_KORIDOR_BOYU_M),
    "sevk_hazirlik": (0.0, -14.0, _TOP_X1, 0.0),
    "iade_isleme": (_TOP_X1, -14.0, 66.0, 0.0),
    "mal_kabul": (66.0, -14.0, _REZ_X1, 0.0),
    "rampa": (0.0, -26.0, _REZ_X1, -14.0),
}
# Bolge disi noktalar (x, y): sevk hazirlik toplama bolgesinin onunde, iade
# isleme rezervin onunde.
DEPO_NOKTALARI: dict[str, tuple[float, float]] = {
    "P-SEVK": (24.0, -7.0),
    "P-IADE": (57.0, -7.0),
}
# TAM olcekte en kalabalik yerlesim araliginin aktif SKU sayisi (Gorev 7'de
# olculdu; `test_toplama_kapasitesi_tam` esler). Toplama kapasitesi >= 1,15x.
TAM_EN_KALABALIK_AKTIF_SKU = 2516
TOPLAMA_KAPASITE_CARPANI = 1.15
# Lumoda yerlesiminin yayimlanan aralik baslari (`depo.yerlesim_araliklari`: pencere basi ve
# her ana sezonun ilk lansmani; v4 `sezon`'dan, tohumdan bagimsiz; `test_yerlesim_aralik_baslari`
# yayimlanan `yerlesim` ve sezon tablosuyla esler). Toplama goz dogrulamasinin kayan satir
# istisnasi bu sabit sinirlari kullanir: cagiranin `tablolar["yerlesim"]`'i istisnayi acamaz (R34).
YERLESIM_ARALIK_BASLARI = tuple(pd.Timestamp(x) for x in (
    "2023-01-02", "2023-02-13", "2023-08-21", "2024-02-12", "2024-08-19", "2025-02-10",
    "2025-08-18"))

# --- Toplama (toplama.py) ---------------------------------------------------
# Magaza emri cikis gunu sabahi, sabah vardiyasinin basinda duser (gecenin
# replenishment hesabi biter, emirler depoya iner); kesimi DEPO_HAZIR_DK.
MAGAZA_EMIR_DUSME_DK = 6 * 60
# Online siparis: 16:00'ya kadar dusen ayni gun kargoya verilir (kargo araci
# depodan aksamustu alir); sonra dusenin kesimi ertesi gun 16:00.
ONLINE_KESIM_DK = 16 * 60
# Toplama arabasi: iki katli, 6 x 60 L kasa + ust raf ~ 0,48 m3 kullanilabilir.
# Lumoda mağaza emrini kasalara doldurur; araba dolunca P-SEVK'e doner.
ARABA_HACMI_DM3 = 480.0
# Yuruyus hizi (m/sn) dolu arabayi iterken; serbest yuruyus ~1,3-1,4 m/sn,
# araba, donusler ve koridor girisleriyle ~1,0.
YURUME_HIZI = 1.0
# Adet basina alma: raftan cekme, sayma, okutma, kasaya koyma (sn). Magaza satiri
# ortalama ~6 adettir ve ayni gozden alinir; 3 sn/adet TAM'da magaza satir hizini
# bandin altina (~60/sa) iter. Arama (gozu bulma) gizli gercektedir, satir basinadir.
ADET_ALMA_SN = 2.0
# Vardiyalar (Pzt=0): haftanin_gunu -> ((ad, bas_dk, bit_dk, kisi), ...).
# Sabah 06-14, aksam 14-22; pazartesi magaza dalgasi (~22 bin satir) icin
# kalabalik ve 08-16 ara vardiyasi var. Cumartesi-pazar sabahi magaza satiri
# (lansman haftalari) icin biraz fazla. Gece vardiyasi yok: 22:00'den sonra
# dusen online emir ertesi sabah toplanir (kesimi ertesi gun oldugundan kacmaz).
# Kurucu boyutlandirmasi (TAM, yol 0, olay sirali olcum; Gorev 8 duzeltme turu 2):
# magaza emirlerinin ~%4'u, online emirlerin ~%0,7'si kesimi kacirir; kacan magaza
# emirleri pazartesi dalgasinda (~%4,5) ve lansman cumartesilerinde (~%12; 100 bin+
# adetlik ilk dagitim), kacan online emirler pazartesi 06:00 sonrasi magaza dalgasinin
# arkasinda bekleyenlerdir (~%2,3). Kalabalik sikisiklik yaratir: pazartesi ~62 kisi
# magaza satir hizini ~68/sa'e indirir (diger gunlerin ilk dagitim satirlari ~30
# adetlik oldugundan ~30/sa; toplam ~65). Turlarin ~%5'i mesai sonrasinda baslar.
VARDIYALAR: dict[int, tuple[tuple[str, int, int, int], ...]] = {
    0: (("sabah", 360, 840, 34), ("ara", 480, 960, 16), ("aksam", 840, 1320, 12)),
    1: (("sabah", 360, 840, 11), ("aksam", 840, 1320, 11)),
    2: (("sabah", 360, 840, 11), ("aksam", 840, 1320, 11)),
    3: (("sabah", 360, 840, 11), ("aksam", 840, 1320, 11)),
    4: (("sabah", 360, 840, 13), ("aksam", 840, 1320, 11)),
    5: (("sabah", 360, 840, 16), ("aksam", 840, 1320, 11)),
    6: (("sabah", 360, 840, 14), ("aksam", 840, 1320, 11)),
}

# --- Iade isleme (iade.py) --------------------------------------------------
# Online iade kargolari depoya gunde uc partide gelir (gun ici dk) ve paylari.
# Gerekce: kargo firmalari is adreslerine dagitimi sabah ilk turda (gecenin aktarma
# merkezi ayrimiyla biriken iadeler, en buyuk parti), ogle ve ikindi turlarinda yapar.
# Ayni gun yeniden satilabilmeleri icin iadeler gelir gelmez islenir.
IADE_KARGO_SAATLERI = (8 * 60 + 30, 12 * 60 + 30, 16 * 60)
IADE_KARGO_PAYLARI = (0.50, 0.30, 0.20)
# Lumoda'nin iade kolisi (spec §5: ürüne bakilmadan tek tip koli). Orta (50x40x30,
# 15 kg): iade masasinda tek kisinin tasidigi ve yerlestirme arabasina dizdigi standart
# koli; sevkiyattaki Büyük koli (20 kg) masada elle tasinmaz. Koli tipi doluluga
# etki etmez: gelis sirasiyla doldurmada dort tipin de ortalama dolulugu ~0,93-0,95
# (KUCUK, Gorev 9 olcumu; spec §7'nin dusuk-orta bandi bu kuralla tutmuyor).
LUMODA_IADE_KOLI = "Orta"
# Kolinin kullanilabilir hacim payi (elle doldurulan yumusak urun bosluk birakir).
# Sevkiyat kolisiyle ayni fizik; olcum motoru her plan icin bu siniri uygular.
KOLI_KULLANILABILIR_PAY = LUMODA_KOLI_DOLULUK
# Koli kapama: bant (~10 sn), etiket basma ve yapistirma (~15 sn), WMS'de koliyi
# kapatip hedef gozu okutma (~10 sn), yerlestirme arabasina alma (~10 sn).
KOLI_KAPAMA_SN = 45.0
# Iade masasindaki isci sayisi. TAM'da gunde ~1.740 adet x ~37,5 sn ~ 18 saat is:
# tek vardiyada dort kisi (tepe gunlerde fazla mesai). Olcum zaman simulasyonu
# yapmaz; sayi yalniz gizli hizlarin kimlere dagildigini belirler (<= MAX_ISCI).
IADE_ISCI_SAYISI = 4

# --- Ag (ag.py) -------------------------------------------------------------
# Lumoda bugun tek depoyla calisir (spec §5): GEBZE. Ag olcumunde GEBZE her zaman
# aciktir; dugum tablosunda ayri dugum degil, mevcut `DEPO` dugumudur.
MEVCUT_TESIS = "GEBZE"
# Acilis yatirimi (raf, rampa, WMS kurulumu, tadilat, ise alim) bu kadar yila bolunur:
# raf ve tadilat ~10 yilda amorti edilir; depo kira sozlesmeleri tipik 5-10 yil.
TESIS_OMRU_YIL = 10
# Tesis sehrinin bolgesi (kivrim katsayisi icin). Dort sehrin de yayimlanan `magaza`
# tablosunda magazasi var ve bolgeleri oradakiyle ayni (test esler); KUCUK olcekte
# Izmir ve Adana magazasi olmadigi icin bolge buradan okunur. Kaynak: resmi cografi
# bolgeler (Gebze/Kocaeli Marmara, Ankara Ic Anadolu, Izmir Ege, Adana Akdeniz).
TESIS_BOLGE: dict[str, str] = {
    "Gebze": "Marmara",
    "Ankara": "İç Anadolu",
    "İzmir": "Ege",
    "Adana": "Akdeniz",
}
DEPO_TURU, AKTARMA_TURU = "depo", "aktarma"
# tesis_id -> (sehir, enlem, boylam, tur, yillik_sabit_tl, acilis_tl,
#              kapasite_palet_hafta, el_degistirme_tl_palet)
# Fiyat tabani tasima sabitleriyle ayni (2025 sonu - 2026 TL); maliyet karsilastirmasi
# tek tabanda kalsin. Bilesenler:
# - yillik_sabit_tl = kira + yonetim kadrosu + isletme (enerji, guvenlik, sigorta, WMS
#   lisansi, forklift kirasi). Elleclemenin iscilikle degisen kismi sabit DEGIL,
#   el_degistirme_tl_palet'tedir (cift sayim yok).
#   Lojistik depo kirasi (2025, m2/ay): Ankara ~150 TL (~4 USD), Izmir ~170 TL (~4,5 USD),
#   Adana ~130 TL (~3,5 USD); Istanbul/Kocaeli'nin (~6-7 USD) altinda.
#   Yonetim: depo muduru ~120 bin, sef ~80 bin, idari ~50 bin TL/ay (isveren maliyeti).
# - el_degistirme_tl_palet: palet basina degisken elleclemenin isciligi ve sarfi.
#   Depo isci saati ~240 TL (asgarinin ~1,2 kati isveren maliyeti / 180 sa, bos sure payi).
#   depo: mal kabul + rafa koyma + magaza icin koli toplama + yukleme ~1,5 sa = 360 TL
#     + 40 TL sarf (strec, etiket, koli bandi) = 400 TL. Gebze'de ayni is zaten yapilir;
#     ikinci depo bunu ikinci kez yapar.
#   aktarma: indir, magazaya ayir, yukle ~0,5 sa = 120 TL + 30 TL sarf = 150 TL
#     (Turkiye'de 3PL aktarma tarifeleri ~150-250 TL/palet).
# - kapasite_palet_hafta: tesisin isleyebildigi haftalik palet. Tesis SINIFINDAN gelir
#   (`TESIS_SINIFLARI`, asagida), hicbir senaryonun akisindan degil (Gorev 12; onceki deger
#   ayni en yakin atama senaryosunun p90'indan boyutlaniyordu, ihlal sayisi kendi kendini
#   dogruluyordu). Tepe haftalar (sezon acilisi) fazla mesaiyle karsilanir; olcum asimi
#   reddetmez, sayar.
# - acilis_tl: raf (palet gozu ~3.000 TL), rampa dengeleyici, WMS/IT kurulumu, tadilat
#   (yangin, aydinlatma, ofis, guvenlik), ise alim ve egitim. Kira depozitosu (geri doner)
#   dahil degil.
# Turler:
# - ANKARA depo (brief). Sincan OSB civari (yaklasik koordinat), ~3.000 m2, ~900 palet gozu.
#   sabit: kira 3.000 x 150 x 12 = 5,4 M + yonetim (mudur, sef, idari) 3,0 M + isletme 1,6 M
#   = 10,0 M. acilis: raf 2,7 M + WMS/IT 1,5 M + tadilat 3,0 M + ise alim 1,3 M = 8,5 M.
# - IZMIR aktarma: Gebze -> Izmir ana hatti (~410 km yol, ~7 sa surus) surucunun gunluk
#   9 saatlik siniri icinde tek gecede biter: aksam yuklenen tir sabah aktarmaya varir,
#   stok tutmaya gerek yoktur. Kemalpasa OSB civari (yaklasik), ~1.000 m2, 4 rampa.
#   sabit: kira 1.000 x 170 x 12 = 2,04 M + yonetim (sef, idari) 1,56 M + isletme 0,6 M
#   = 4,2 M. acilis: 4 rampa dengeleyici 1,0 M + IT/entegrasyon 0,8 M + tadilat 0,7 M
#   + ise alim 0,3 M = 2,8 M.
# - ADANA depo: Gebze -> Adana ana hatti (~860 km yol, ~13 sa surus) gunluk 9 saatlik
#   surus sinirini asar; tek surucuyle 11 saatlik dinlenme ister, tek gecede aktarma
#   olmaz. Bolgeye hizli teslim ancak stok tutan depoyla olur. Haci Sabanci OSB civari
#   (yaklasik), ~2.700 m2, ~800 palet gozu.
#   sabit: kira 2.700 x 130 x 12 = 4,2 M + yonetim 3,0 M + isletme 1,5 M = 8,7 M.
#   acilis: raf 2,4 M + WMS/IT 1,5 M + tadilat 2,7 M + ise alim 1,3 M = 7,9 M.
# - GEBZE mevcut depo: acilis 0. Sabit ve elleclemesi her senaryoda aynidir (GEBZE her
#   zaman acik; isletmesini depo ve toplama dizileri olcer): ag olcumune 0 girer.
#   Kapasitesi ag sorusu degildir (bugun butun akisi tasiyor): sinirsiz.
# Tesis sinifinin haftalik kapasitesi: el elleclemesi iscilikle sinirlidir (4 rampa bir
# vardiyada bunun birkac katini yukler; rampa baglamaz). kapasite = el iscisi x
# HAFTALIK_IS_SAAT / palet basi el saati, 50'ye asagi yuvarli. Palet basi el saati
# `el_degistirme_tl_palet` gerekcesindekiyle aynidir (depo 1,5 sa, aktarma 0,5 sa).
HAFTALIK_IS_SAAT = 45.0  # 6 gun x 7,5 sa, tek vardiya
# sinif -> (el iscisi, palet basi el saati, tanim)
TESIS_SINIFLARI: dict[str, tuple[int, float, str]] = {
    # ~2.500-3.000 m2, ~800-900 palet gozu, 4 rampa: mal kabul, rafa koyma, magaza icin koli
    # toplama ve yukleme tek vardiyada 14 kisi -> 14 x 45 / 1,5 = 420 -> 400 palet/hafta.
    "bolge_deposu": (14, 1.5, "~3.000 m2 bolge deposu, 4 rampa, tek vardiya"),
    # ~1.000 m2, 4 rampa, gece vardiyasi: indir, magazaya ayir, yukle; 4 kisi
    # -> 4 x 45 / 0,5 = 360 -> 350 palet/hafta.
    "aktarma": (4, 0.5, "~1.000 m2 aktarma, 4 rampa, gece vardiyasi"),
}


def sinif_kapasitesi(sinif: str) -> float:
    """Tesis sinifinin haftalik palet kapasitesi (`TESIS_SINIFLARI`)."""
    isci, saat, _ = TESIS_SINIFLARI[sinif]
    return float(int(isci * HAFTALIK_IS_SAAT / saat) // 50 * 50)


ADAY_TESISLER: dict[str, tuple[str, float, float, str, float, float, float, float]] = {
    "GEBZE": ("Gebze", a_sabitler.GEBZE_DEPO[0], a_sabitler.GEBZE_DEPO[1], DEPO_TURU,
              0.0, 0.0, float("inf"), 0.0),
    "ANKARA": ("Ankara", 39.97, 32.56, DEPO_TURU, 10_000_000.0, 8_500_000.0,
               sinif_kapasitesi("bolge_deposu"), 400.0),
    "IZMIR": ("İzmir", 38.46, 27.38, AKTARMA_TURU, 4_200_000.0, 2_800_000.0,
              sinif_kapasitesi("aktarma"), 150.0),
    "ADANA": ("Adana", 36.99, 35.14, DEPO_TURU, 8_700_000.0, 7_900_000.0,
              sinif_kapasitesi("bolge_deposu"), 400.0),
}

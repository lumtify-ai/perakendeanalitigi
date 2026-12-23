"""Vakanın sabitleri: kapsam, kollar, ölçü varsayımları ve sızıntı kilidi."""

# --- Kapsam ---------------------------------------------------------------
# Penceredeki her gün ölçülür (iki uç dahil). Kalibrasyon yalnız yol 0; manşet yollar 0–4.
KAL = ("2023-01-02", "2023-12-31")
MANSET = ("2024-01-01", "2025-12-29")
YOLLAR = (0, 1, 2, 3, 4)

KOL_SIRASI = ("K0", "K1", "K2", "K3", "K4", "K5")

# --- Ölçü varsayımları ------------------------------------------------------
# Birden çok siparişin toplandığı turda satır başına siparişe ayırma süresi (sn). Verinin değil
# vakanın varsayımıdır; duyarlılık aynı planları ızgaranın her değeriyle yeniden ölçer.
AYIRMA_SN = 10.0
AYIRMA_IZGARA = (0, 5, 10, 15, 20, 30, 40, 50, 60)
# Bir turda en çok online sipariş: daha büyük grupta satır başına sabit ayırma inandırıcı olmaz.
EN_COK_SIPARIS = 20
# Kalibrasyonda aranan güvenlik payı: iki geç sayısı da Lumoda'nınkinin en çok bu katı.
GEC_PAYI = 0.80
# Kalibrasyon "saati en az" ayarı seçerken son vardiya bittikten sonra başlayan turların bir saatini bu kadar
# sayar. Varsayımdır: fazla mesai %50 zamlı ödenir. Manşetin ölçüsü ham saattir.
MESAI_KATI = 1.5

# Geç kalan online siparişin düştüğü an kesimden en çok bu kadar dakika önceydi (raporun aralıkları).
GEC_DK_SINIRLARI = (1, 2, 3, 5, 10, 15, 30, 60, 120, 240)

# --- Planlama varsayımları ---------------------------------------------------------
# Gruplayan kolun yürüyüşü süreye çevirdiği hız (m/sn). Planlayanın yuvarlak varsayımıdır, ölçülen
# hız değildir: yalnız yürüyüşün ayırma süresine karşı ağırlığını belirler.
PLAN_HIZI_M_SN = 1.0
# Turda satır başına yürüme dışı süre (sn): gözü bulma, alma ve sıkışıklığın payı. Kuyruk önceliğinin
# tahminidir. Gizli gerçek değil, deponun kendi kaydından bildiği sayıdır: 2023'te gerçekleşen turların
# (toplam süresi − toplam yürümesi / PLAN_HIZI_M_SN) / satır sayısı = 37,3; 5'e yuvarlanır. Kol kodu o
# kaydı okumaz, hesabı `tests/test_k4.py` (`-m veri`) yapar.
PLAN_SATIR_SN = 35
# Bundan çok siparişi olan havuz koridor sırasıyla bölünür (süre ve bellek sınırı). Hiçbir günün gece
# havuzunu bölmeyecek kadar büyüktür: kalibrasyonunkiler 2.000'in altında, manşette birkaç günün 2.300'e
# yakındır; sınır arada olsaydı iki dönem ayrı yöntemlerle gruplanırdı.
# Akşamı ertesi sabaha bırakan ayarda (`aksam_ertele`) sabah havuzu yoğun günlerde bunu aşar ve bölünür.
HAVUZ_UST = 3000
# K5'in yerel aramasının en çok tur sayısı. Arama hamlesiz turda kendiliğinden durur; 2023'ten iki haftanın
# bütün havuzları 9 turda bitti.
YEREL_TUR = 10

# --- Izgaralar -----------------------------------------------------------------------
# Kalibrasyon koşusundan önce yazıldı, sonuçtan sonra değişmez. K5'in ayrı ızgarası yoktur: K4'ün seçilen
# ayarı, `YEREL_TUR` ile.
N_IZGARA = (2, 3, 5, 8, 10, 15, 20)    # K2: grup büyüklüğü
DALGA_IZGARA_K3 = (15, 30, 60, 120)    # K3: dalga aralığı (dk)
DALGA_IZGARA_K4 = (15, 30, 60)         # K4: kesimden önceki dalga aralığı (dk)
SON_IZGARA = (15, 30, 45, 60)          # K4: kesimden önceki son dalganın kesime uzaklığı (dk)
AKSAM_IZGARA = (120, 360)              # K4: kesimden sonraki dalga aralığı (dk)
ERTELE_IZGARA = (False, True)          # K4: kesimden sonra düşen sipariş ertesi sabaha kalsın mı
# Tur başına en çok sipariş sınırının etkisi (R15); ayar ve manşet seçmez.
SINIR_IZGARA = (5, 10, 15, 20)
# Tam çözüme uzaklığın örnekleri (`tam.ornekler`), manşet penceresinden.
TAM_ORNEK = 200
TAM_TOHUM = 20261223

# --- Kolların gördüğü tablolar ----------------------------------------------------
OKUNAN_TABLOLAR = ("toplama_emri", "toplama_satiri", "depo_lokasyon", "urun_fizik", "vardiya",
                   "toplayici")

# --- Sızıntı kilidi (tests/test_sizinti.py) ------------------------------------------
# Kol modülleri bu adları ad, öznitelik ya da metin olarak kullanmaz: gerçekleşen tablolar, iade
# tabloları, gizli gerçek ve yalnız ölçümün sonucunda olan sütunlar. Kilidin tek istisnası bu atamadır.
YASAK_ADLAR: frozenset[str] = frozenset({
    "toplama_gerceklesen", "iade_gelis", "iade_isleme_gerceklesen", "gizli_gercek",
    "yurume_m", "mesai_disi", "aktif_toplayici", "bitis_dk", "kesimi_kacirdi",
    "toplayici_saat", "kesimi_kacan_magaza", "kesimi_kacan_online",
})
# Plan kuran taraf (kilitli) ve ölçen taraf. Paketteki her modül tam birindedir; henüz yazılmamış
# modüller de listededir.
KOL_MODULLERI = ("sabitler", "ayar", "girdi", "plan", "kollar", "yurume", "sira", "gruplama",
                 "yakinlik", "kesim", "yerel", "tam")
OLCUM_MODULLERI = ("olcu", "parca", "kalibrasyon", "kosucu", "hikaye")

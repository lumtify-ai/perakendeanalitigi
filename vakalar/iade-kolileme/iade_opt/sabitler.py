"""Vakanın sabitleri: pencereler, ayar ızgarası, süre varsayımları ve sızıntı kilidinin listeleri.

Koli, yürüyüş hızı, koli kapama süresi, araba hacmi ve kargo saatleri katmanın yayımlanan sabitleridir
(`perakende_veri.lojistik.sabitler`); burada yeniden yazılmaz, kullanan modül oradan alır.
"""

from perakende_veri.lojistik.sabitler import YOLLAR  # noqa: F401  (0–4; yol 0 yayımlanan dünya)

# --- Kapsam ---------------------------------------------------------------
# İki uç dahil. Kalibrasyon yalnız yol 0; ondan önceki dört haftayı yalnız yoğunluk kolu okur. Manşet bütün yollar.
KAL = ("2023-02-13", "2023-12-31")
MANSET = ("2024-01-01", "2025-12-29")

# --- Bölge sayısı ------------------------------------------------------------
# İlk kalibrasyon koşusundan önce yazıldı, sonra değişmez. Duyarlılık değerleri seçime girmez.
K_IZGARA = (2, 4, 8, 12, 16)
K_DUYARLILIK = (24, 32)
K_Y2 = 16  # Depo Yerleşimi'nin dizilişindeki dolu koridor sayısı: orada İ4 bir de bununla ölçülür (bilgi)
YOGUNLUK_GUN = 28  # yoğunluk kolunun sınırları önceki bu kadar günün iadesinden

# --- Süre varsayımları (sn) ------------------------------------------------------
# İkisi de EK süredir ve ölçüm değildir: masada iki ya da daha çok açık koliden doğrusuna koymanın tek açık koliye
# koymaya, rafta birden çok açık koliden ürünü bulmanın tek koliden bulmaya göre adet başına fazlası.
AYIRMA_SN = 10.0
ARAMA_SN = 10.0
# Duyarlılıklar: açık koliyle artan ayırma (sabit, koli başına), masadan doğrudan rafa giden kolinin kapaması (bant ve
# rezerv etiketi yok), göz durağı başına süre.
ARTAN_AYIRMA = (3.0, 0.5)
KAPAMA_DOGRUDAN_SN = 15.0
DURAK_SN = 10.0
# İ2, İ3, İ4'ün en iyi ikisinin farkı toplam saatin bu payından azsa rapor "berabere" yazar.
BERABERE_PAY = 0.02

# --- Motorla ortak adlar ------------------------------------------------------------
# Katmanın `lojistik/iade.py`'sindekilerle aynıdır (`tests/test_doldur.py` eşler). O modül gizli gerçeği yüklediğinden
# kol modülleri onu içe aktaramaz.
IADE_NOKTASI = "P-IADE"  # iade masası
PLAN_SUTUNLARI = ("tarih", "koli_no", "koli_tipi", "iade_id", "adet", "hedef_lokasyon_id")
EPS = 1e-6  # koli sınırında dm³ ve kg payı

# --- Sızıntı kilidi (tests/test_sizinti.py) ---------------------------------------
# Kol kuran taraf (kilitli) ve ölçen taraf. Paketteki her modül tam birindedir; henüz yazılmamış modüller de listededir.
KOL_MODULLERI = ("sabitler", "girdi", "doldur", "bolge", "yuruyus", "kollar")
OLCUM_MODULLERI = ("olcu", "secim", "isler", "kosucu", "yerlesim_y2", "hikaye")

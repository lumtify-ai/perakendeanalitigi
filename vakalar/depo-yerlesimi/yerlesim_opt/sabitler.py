"""Vakanın sabitleri: pencereler, toplama yöntemleri, taşıma varsayımı ve sızıntı kilidinin listeleri."""

from toplama_opt.ayar import Ayar

# --- Kapsam ---------------------------------------------------------------
# İki uç dahil; penceredeki her gün ölçülür. Geçmiş yalnız okunur; kalibrasyon yalnız yol 0, manşet bütün yollar.
GECMIS = ("2023-01-02", "2023-08-20")
KAL = ("2023-08-21", "2023-12-31")
MANSET = ("2024-01-01", "2025-12-29")
YOLLAR = (0, 1, 2, 3, 4)

# --- Toplama yöntemleri (Depo Toplama vakası, değişmeden) -------------------
# T: tek tek, Lumoda'nın bugünkü kuralı. D: dolu araba, yalın kesim; ayarı yan vakanın K5 için seçtiğidir.
YONTEMLER = ("T", "D")
D_AYAR = Ayar(dalga_dk=60, son_dk=60, aksam_dalga_dk=120, aksam_ertele=False, yerel_tur=10)
# Yan vakanın yayımladığı manşet saati (beş yolun medyanı); Y0'ın toplama saati bunu birebir vermelidir.
YAYIMLANAN_SAAT = {"T": 136365, "D": 85765}

# --- Taşıma ------------------------------------------------------------------
# Ürün başına dakika; iki göz arası yürüyüş ayrıca sayılır. Varsayımdır, ölçüm değildir: ızgara aynı planları
# başka değerlerle yeniden fiyatlar.
TASIMA_DK = 2.0
TASIMA_IZGARA = (0, 1, 2, 3, 5, 10)
# Mağazaların ilk dağıtımı lansmandan bu kadar gün önce toplanır: ürünün malı o gün depodadır, yeni ürün profili o gün
# başlar.
MAL_ONCE_GUN = 3

# --- Kollar --------------------------------------------------------------------
KOL_SIRASI = ("Y0", "Y1", "Y2", "Y3", "Y4", "Y5")
KARSILASTIRMA = ("tasimasiz", "yalniz_seviye", "bilen")  # manşet adayı değildir
# Kalibrasyon ızgaraları: ilk kalibrasyon koşusundan önce yazıldı, sonra değişmez.
ALFA_IZGARA = (0.0, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0)
P_IZGARA = (1, 2, 4, 8)    # hafta
H_IZGARA = (14, 28, 56, 0)  # gün; 0 dönem sonuna kadar
BIRLIKTE_EN_COK = 300  # Y5: bir gecede en çok takas

# --- Sızıntı kilidi (tests/test_sizinti.py) ---------------------------------------
# Yerleşim kuran taraf (kilitli) ve ölçen taraf. Paketteki her modül tam birindedir; henüz yazılmamış modüller de
# listededir.
YERLESIM_MODULLERI = ("sabitler", "dizilis", "mesafe", "tasima", "gecmis", "arama", "beklenen", "bedel", "kollar",
                      "degeni", "birlikte")
OLCUM_MODULLERI = ("parca", "yan", "olcu", "kalibrasyon", "kosucu", "hikaye")

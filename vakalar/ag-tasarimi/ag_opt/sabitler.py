"""Vakanın sabitleri: pencereler, ayar ızgarası, varsayımlar, duyarlılıklar.

Tarifeler, araçlar, tesisler ve Lumoda'nın 830 km sınırı katmanın yayımlanan sabitleridir
(`perakende_veri.lojistik.sabitler`); burada yeniden yazılmaz.
"""

from perakende_veri.lojistik.sabitler import AKTARMA_TURU

# --- Kapsam ---------------------------------------------------------------
# İki uç dahil, tam haftalar. Sınır, atama ve manşet ağ yalnız KAL'da ve yol 0'da seçilir; MANSET yalnız ölçülür.
KAL = ("2023-01-02", "2023-12-31")
MANSET = ("2024-01-01", "2025-12-28")
# Manşet yolları. Tek yolda satış farkı yaklaşık 1 milyon TL oynuyor (talep kararları kaydırıyor); beş yerine on yol.
YOLLAR = tuple(range(10))

# --- Seçim kuralları ----------------------------------------------------------
# Izgara ilk koşudan önce yazıldı, sonra değişmez. Seçilen, en ucuzun SINIR_PAY yakınındaki en büyük sınırdır (km).
SINIR_IZGARA = (150, 250, 350, 450, 500, 600, 700, 830)
SINIR_PAY = 0.02
# İki ağın net farkı yalnız Gebze'nin düzeltilmiş maliyetinin bu payından azsa kazanan yoktur.
BERABERE_PAY = 0.02
# Habersiz gecikmede geç kalan mağaza: teslimatlarının bundan çoğu Lumoda'nın kamyonundan parsiyele geçen (KAL, A2).
GECIKEN_PAY = 0.5
# Rota yöntemlerinin mesafe sınırı (km): her yöntemin KAL pazartesilerinde en ucuz olanı, eşitlikte büyüğü.
PAZARTESI_IZGARA = (350, 500, 600, 700, 830)
# Kolun sevk ettiği adet bugünkünden bundan çok ayrılırsa taşıma maliyeti adetle orantılı düzeltilir.
SEVK_ESIGI = 0.01
# Ortalama teslim gününü bundan az değiştiren kol gün kazandırmıyor sayılır; günün fiyatı hesaplanmaz.
GUN_ESIGI = 0.005

# --- Ankara aktarma: vakanın varsayımı --------------------------------------------
# Veride Ankara stoklu depodur. Bu, İzmir aktarmasının Ankara'da kurulmuş halidir: aynı büyüklük, kadro, kapasite ve
# açılış; yalnız kira farklı (1.000 m² × 150 TL × 12 ay; İzmir'de 170 TL).
ANKARA_AKTARMA = {"tur": AKTARMA_TURU, "yillik_sabit_tl": 3_960_000.0, "acilis_tl": 2_800_000.0,
                  "kapasite_palet_hafta": 350.0, "el_degistirme_tl_palet": 150.0}

# --- Duyarlılıklar ve satış ----------------------------------------------------------
TARIFE_CARPAN = (1, 1.25, 1.5, 1.75, 2, 2.5, 3)
HACIM_CARPAN = (1, 2, 3, 5)
TALEP_TOHUM_TABANI = 20261019  # satışta yol 0: None, yol p: taban + p (önceki vakaların kuralı)

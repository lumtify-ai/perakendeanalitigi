"""Vakanın sabitleri. Koşulardan önce yazıldı (tasarım §2–§4); sonuca bakıp ayarlanmaz."""

# Tahmin edilen sezon → karar günü: sezonun ilk siparişinin verildiği gün
KARAR = {"SS24": "2023-07-10", "AW24": "2024-01-15", "SS25": "2024-07-08", "AW25": "2025-01-13"}
ONCEKI = {"SS24": "SS23", "AW24": "AW23", "SS25": "SS24", "AW25": "AW24"}   # geçen yılın aynı sezonu
OLCUM_SEZONLARI = ("SS24", "AW24", "SS25")   # veride tamamlanan sezonlar (manşet)
ACIK_SEZON = "AW25"                          # veri bitmeden kapanmaz: ayrı satır, hükme girmez

# Aylık bütçe: karar gününde geçen yılki karşılığı bütünüyle bilinen aylar
AYLAR = {"SS24": ("2024-02", 5), "AW24": ("2024-08", 5), "SS25": ("2025-02", 5), "AW25": ("2025-08", 5)}

YOLLAR = (0, 1, 2, 3, 4)
TALEP_TOHUM_TABANI = 20261019     # öteki vakaların müşteri akışları

ALIM_ORANI = 0.93                 # Lumoda'nın ev kuralı: ilk alım = beklenen talebin %93'ü
HEDEF_BUYUME = 1.06               # Lumoda'nın yıllık büyüme hedefi; büyüme ölçülemiyorsa bu kullanılır

# Talebi geri kurma
EN_AZ_PAY = 0.10                  # mal, taşındığı yerlerin %10'undan azında kaldıysa haftanın hızı okunmaz
TUR = 5                           # hız, mağaza gücü ve beden payı sırayla kaç kez uydurulur

# Büyüme ve kampanya
GECIKME = 364                     # geçen yılın aynı haftasının aynı günü
EN_AZ_GUN = 91                    # bir yıllık karşılığı olan gün bundan azsa büyüme ölçülmez
KOMSU_GUN = 14                    # kampanya gününün karşılaştırıldığı komşu günler (iki yanda)

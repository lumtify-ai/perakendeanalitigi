"""Vakanın sabitleri. Koşulardan önce yazıldı (tasarım §3, §4); sonuca bakıp ayarlanmaz."""

KARAR_TARIHI = "2024-01-01"       # karne bu günden önceki kayıtları görür
OLCUM_SEZONLARI = ("AW24", "SS25")  # karardan sonra açılıp veride tamamlanan sezonlar (manşet)
ACIK_SEZON = "AW25"               # veri bitmeden kapanmaz: ayrı satır, hükme girmez

YOLLAR = (0, 1, 2, 3, 4)
TALEP_TOHUM_TABANI = 20261019     # öteki vakaların yolları
TESLIM_TOHUMU = 20261227

# Karne
EN_UZUN_SAPMA = 28                # planı karar gününe bundan yakın teslim karneye girmez (geciken görünmez kalırdı)
TESLIM_PAYI = 7                   # ilk sipariş lansmandan 7 gün önceye planlanır (yayımlanan takvim)
PUAN_AGIRLIK = {"fiyat": 0.40, "kalite": 0.30, "gecikme": 0.30}   # 100 puanlık karne; yaygın bir örnek, bizim seçimimiz

# Aday tedarikçi
EN_AZ_MODEL = 3                   # bir alt kategoride en az bu kadar model üretmişse "denenmiş"

# Yayımlanan `tedarikci.uzmanlik` alanının kapsadığı alt kategoriler
UZMANLIK = {
    "örgü": ("Tişört", "Sweatshirt", "Kazak"), "denim": ("Jean",), "dış giyim": ("Mont", "Ceket", "Trençkot"),
    "dokuma": ("Gömlek", "Bluz", "Pantolon", "Etek", "Şort", "Elbise", "Tulum"), "aksesuar": ("Çanta", "Şal", "Kemer"),
}
ALAN = {alt: alan for alan, altlar in UZMANLIK.items() for alt in altlar}

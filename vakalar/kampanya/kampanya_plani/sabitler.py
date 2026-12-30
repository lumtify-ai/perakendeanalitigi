"""Vakanın sabitleri. Eşikler, hüküm kuralı ve iz kampanyasının seçim kuralı koşulardan önce yazıldı; koşulardan sonra değişmez."""

OGRENME_SON = "2024-12-31"   # karar verisi burada biter
KARAR_BAS = "2025-01-01"     # kampanyalar bu günden itibaren değişir
KARAR_SON = "2025-12-31"     # ölçüm dönemi sonu

ESIK_ORAN = 0.10   # `esik` kolunun kampanya oranı
ESIK_PAYI = 0.50   # hücrenin esnekliği kâr eşiğini en az bu kadar aşmalı
ESIK_PAYI_GENIS = 0.25   # `esik_genis` kolunun payı (koşulardan önce eklendi: dar pay ölçülen esneklikle 16 hücre seçiyordu)
CEKME = 2.0        # mağaza çarpanı bu kadar "hayali kampanya" ile 1'e çekilir

YOLLAR = (0, 1, 2, 3, 4)
TALEP_TOHUM_TABANI = 20261019   # İlk Sevkiyat'ın tabanı; yol 0 yayımlanan akış, yol p: taban + p

KONTROL = "kategorisiz"
# kol → karar döneminde kapatılan Lumoda kampanya tipleri. Black Friday hiçbir kolda kapanmaz.
KAPALI = {
    "lumoda": (),
    "kategorisiz": ("kategori",),
    "ikincisiz": ("ikinci_urun",),
    "kampanyasiz": ("kategori", "ikinci_urun"),
    "kural": ("kategori",),
    "kagit": ("kategori",),
    "kagit_kahin": ("kategori",),
    "esik": ("kategori",),
    "esik_kahin": ("kategori",),
    "esik_genis": ("kategori",),
    "ters": ("kategori",),
}
KOLLAR = tuple(KAPALI)
PLANLI = ("kural", "kagit", "kagit_kahin", "esik", "esik_kahin", "esik_genis", "ters")
KAHIN = ("kagit_kahin", "esik_kahin", "ters")   # gerçek esnekliği okuyan kollar

HUKUM_GECER = 4     # kontrolü beş akışın en az bu kadarında geçen kol "geçiyor"
HUKUM_GECEMEZ = 1   # en çok bu kadarında geçen kol "geçemiyor"; arası "ayırt edilemiyor"

IZ_BOSLUK_GUN = 56            # iz kampanyasının bitişinden sonra aynı kategoride kampanyasız geçmesi gereken gün
IZ_HAFTA_ONCE, IZ_HAFTA_SONRA = 4, 8

OLCUM_DISI_TIPLER = ("Online", "Outlet")   # esneklik ölçümüne girmeyen mağaza tipleri
KATEGORILER = ("Aksesuar", "Alt Giyim", "Dış Giyim", "Elbise & Tulum", "Üst Giyim")

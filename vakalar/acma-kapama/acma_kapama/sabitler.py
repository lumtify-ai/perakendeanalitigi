"""Vakanın sabitleri. Eşikler koşulardan önce yazıldı (tasarım §3, §4); sonuca bakıp ayarlanmaz."""

from dataclasses import dataclass

YOLLAR = (0, 1, 2, 3, 4)          # yol 0 yayımlanan dünya
TALEP_TOHUM_TABANI = 20261019     # İlk Sevkiyat'ın tabanı: aynı yollar

# Tahmin
HIZ_PENCERESI = 28                # hız son 28 günden
MIN_YAS_GUN = 14                  # bundan yeni option'da hız yerine plan
MIN_MARUZIYET_GUN = 7.0           # rafta geçen (beden payıyla ağırlıklı) en az gün
BENZER_MIN_ACIK_GUN = 180
BENZER_METREKARE = 0.25

# Karar
DEVAMLI_UFUK = 28                 # devamlı ürün: Lumoda'nın hedefi (depo her hafta tazeler)
UFUK = 56                         # sezonluk: yeni mağazanın ve alıcının ihtiyaç ufku, vericinin koruması
ROTA_ESIGI = 50                   # bir mağaza çiftinde en az adet
TEKLEME_OUTLET_GUN = 56           # çıkışa bu kadar ya da daha az kala tekleme outlet'e

# Duyarlılık (yalnız yol 0)
UFUKLAR = (28, 56, 84)
ROTA_ESIKLERI = (25, 50, 100)

# Lumoda'nın yayımlanan indirim politikası (planlamacı bilir): sezon indirimi en az %30, outlet %50'den başlar
INDIRIM_ORANI = 0.30
OUTLET_ORANI = 0.50
OUTLET_GUN = 84


@dataclass(frozen=True)
class Paket:
    """Taşımanın birim maliyetleri (Blok Transfer `getiri.MALIYET_PAKETLERI` ile aynı)."""

    toplama_birim_tl: float
    kargo_rota_tl: float
    yipranma_orani: float         # alış fiyatının oranı, mağazadan her çıkışta


PAKETLER = {"dusuk": Paket(5.0, 300.0, 0.03), "orta": Paket(10.0, 500.0, 0.05), "yuksek": Paket(20.0, 900.0, 0.08)}


@dataclass(frozen=True)
class Olay:
    """Ölçülen olay. Pencere [karar günü, `sezon` çıkışı + OUTLET_GUN), veri sonuyla sınırlı."""

    magaza: str
    ad: str
    tur: str                      # "acilis" | "kapanis"
    sezon: str
    sezon_ortasi: bool = True


OLAYLAR = {o.magaza: o for o in (
    Olay("M033", "Bursa 2", "acilis", "SS23"),
    Olay("M037", "Antalya 1", "acilis", "SS24"),
    Olay("M041", "Kocaeli 1", "acilis", "AW24"),
    Olay("M044", "Adana 1", "acilis", "AW25"),
    Olay("M021", "Ankara 3", "acilis", "AW23", sezon_ortasi=False),
    Olay("M027", "İzmir 2", "acilis", "SS25", sezon_ortasi=False),
    Olay("M004", "İstanbul 4", "kapanis", "AW23"),
    Olay("M077", "Kars 1", "kapanis", "SS24"),
    Olay("M006", "İstanbul 6", "kapanis", "SS24"),
    Olay("M005", "İstanbul 5", "kapanis", "AW24"),
)}

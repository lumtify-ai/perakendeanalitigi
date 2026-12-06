"""Vakanın sabitleri (spec §2, §4; plan Global Constraints).

    OYUN_SEZONLARI     oyunun sezonları; kapsam yalnız bu sezonların Collection option'ları
    KOLLAR             karşılaştırılan kollar (Lumoda'nın bugünkü planı, kural, model, iki kahin)
    YOLLAR             talep yolları; yol 0 yayımlanan dünya (`allocation.oyun.talep_tohumu`)
    KURAL_DERINLIK     `kural` kolunun kestiği option payı (sezonun Collection option'larının kesri)
    DERINLIK_TARAMASI  derinlik duyarlılığı taraması
    GECIS_EN_AZ_OLAY   geçiş kestiriminde alt kategorinin kendi payını alması için gereken en az
                       stoksuzluk olayı; altında kalan alt kategori zincirin havuzlanmış payını alır
    TALEP_ORANI_EN_AZ  `model`'in talep belirsizliği: alt kategorinin kendi gerçekleşen ÷ plan dağılımını
                       alması için gereken en az kapanmış geçmiş option; altında zincirin dağılımı
    MARJ_EN_AZ         `model`'in marjı: (alt kategori, fiyat segmenti) grubunun kendi birim brüt kârını
                       alması için gereken en az geçmiş option; altında zincirin fiyat gerçekleşmesi

Karar modülüdür: `perakende_veri`'yi ve ölçüm modüllerini içe aktarmaz.
"""

OYUN_SEZONLARI = ("AW24", "SS25")
KOLLAR = ("lumoda", "kural", "model", "kahin_talep", "kahin_pay")
YOLLAR = (0, 1, 2, 3, 4)
KURAL_DERINLIK = 0.10
DERINLIK_TARAMASI = (0.05, 0.10, 0.20)
GECIS_EN_AZ_OLAY = 200
TALEP_ORANI_EN_AZ = 10
MARJ_EN_AZ = 3

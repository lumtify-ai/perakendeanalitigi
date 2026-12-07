"""Vakanın sabitleri: kapsam, kollar, sızıntı kilidi ve kurucunun parametreleri.

Kurucunun parametreleri (spec §7'nin bıraktıkları) burada adlıdır ve raporun PARAMETRELER
bölümünde basılır; değer değişikliği defterde Ruling olur.
"""

# --- Kapsam ---------------------------------------------------------------
# Kalibrasyon: 2023 pazartesileri, yalnız yol 0. Manşet: 2024–2025 pazartesileri, yollar 0–4.
KAL_YILI = 2023
MANSET_YILLARI = (2024, 2025)
YOLLAR = (0, 1, 2, 3, 4)
PAZARTESI = 0  # pd.Timestamp.dayofweek

KOL_SIRASI = ("K0", "K1", "K2", "K3", "K4", "K5")

# --- Planın sözlüğü (`perakende_veri.lojistik.rota` ile aynı; eşitliği test sınar) ------
DEPO = "DEPO"          # Gebze düğümü: rotaların ve parsiyelin çıktığı tek kaynak
PARSIYEL = "parsiyel"  # rotalanmayan satırın arac_tipi
EPS = 1e-6             # dakika, pay ve kapasite karşılaştırmaları

# --- Kolların gördüğü tablolar (spec §4.3) --------------------------------------
# Rota ölçüm çekirdeğinin okuduğu sekiz tablo (`perakende_veri.lojistik.rota.TABLO_ADLARI`;
# kol modülü `rota`'yı içe aktaramaz, eşitliği test sınar).
ROTA_TABLOLARI = ("teslimat", "dugum", "mesafe", "magaza_teslim", "arac_tipi", "filo",
                  "surucu_kurali", "parsiyel_tarife")
# KolGirdisi'nin alanları bu sırayla: çekirdeğin tabloları ve Lumoda'nın planı.
OKUNAN_TABLOLAR = ("teslimat", "mesafe", "arac_tipi", "filo", "magaza_teslim", "surucu_kurali",
                   "parsiyel_tarife", "dugum", "lumoda_rota")

# --- Sızıntı kilidi (tests/test_sizinti.py) ------------------------------------------
# Kol modülleri bu adları ad, öznitelik ya da metin olarak kullanmaz: gerçekleşen tablolar,
# gerçekleşen sütunlar ve gizli gerçek. Bu atama kilidin tek istisnasıdır.
YASAK_ADLAR: frozenset[str] = frozenset({
    "lumoda_rota_durak", "lumoda_rota_maliyet", "toplama_gerceklesen", "iade_isleme_gerceklesen",
    "gerceklesen_varis_dk", "teslim_dk", "varis_gunu", "bekleme_dk", "zamaninda",
    "pencere_ihlali", "gun_kaymasi", "gizli_gercek",
})
# Plan kuran taraf (kilitli) ve ölçen taraf. Paketteki her modül tam birindedir.
KOL_MODULLERI = ("sabitler", "ayar", "girdi", "zaman", "denetim", "kollar", "sira", "pencere",
                 "birlestirme", "arac", "yerel", "tam")
OLCUM_MODULLERI = ("olcu", "kalibrasyon", "kosucu", "hikaye")

# --- Kurucunun parametreleri: Ayar'ın varsayılanları ------------------------------
# Planda pencere bitişinden önce bırakılan pay (dk). 0: kol motorun belgelediği pencereyi
# olduğu gibi kullanır; ızgara kalibrasyonda payı arar.
GUVENLIK_DK = 0
# Planlanan sürüş × (1 + pay) ≤ haftalık sürüş sınırı. 0: sınır olduğu gibi.
SURUS_PAYI = 0.0
# Sefer içi sırada bütün permütasyonların sayıldığı en büyük durak sayısı (8! = 40 320);
# üstünde 2-opt.
TAM_SAYIM_ESIGI = 8
# Tasarruf yönteminde a-b bacağının ağırlığı (Clarke-Wright'ın kendisi 1).
TASARRUF_LAMBDA = 1.0
# Yerel aramada en çok tur sayısı.
YEREL_TUR = 20
# En geç kalkış aramasının adımı (dk).
KALKIS_ADIM_DK = 15

# --- Kurucunun parametreleri: ızgaralar ---------------------------------------------
# K2 (ve Görev 8'in eğrisi) güvenlik payını bu değerlerde arar (dk). Lumoda ilk durağa 06.00'da
# varır, mağaza pencereleri 6–8 saat açıktır; ızgara bu boşluğu ilk iki saatte yarım saatlik, sonra
# saatlik adımlarla 6 saate kadar örter. Kalibrasyon koşusundan önce sabittir.
IZGARA_GUVENLIK_DK = (0, 30, 60, 90, 120, 180, 240, 300, 360)
# Kollar yalnız güvenlik payında kalibre edilir (Ruling R30): sürüş payı ve tasarruf λ tek değerdir,
# varsayılanları. R16 planı zaten sürüş sınırında tutar; λ ölçüme göre ayarlanacak bir biçim düğmesidir.
IZGARA_SURUS_PAYI = (SURUS_PAYI,)
IZGARA_TASARRUF_LAMBDA = (TASARRUF_LAMBDA,)

# --- Kurucunun parametreleri: rapor (Görev 8; koşudan önce sabit) ---------------------
# Hikâye sahnesi (`hikaye.sahne`): DEPO'dan mağazasına planlanan sürüşü (`mesafe.plan_dk`, çarpan 1;
# şehrin mağazalarının medyanı) günlük sürüş sınırına (9 saat) en çok bu kadar dakika yakın şehirler.
SAHNE_YAKIN_DK = 60
# Hikâyenin parsiyel faturası kabarık uzak şehri (spec §5.2).
SAHNE_UZAK_SEHIR = "Erzurum"
# Demo pazartesisi (spec §5.4, yol 0): manşet pazartesilerinden Lumoda'nın yol 0 TL'si medyan olan
# gün (105 günün 53.'sü; sıradan bir pazartesi). Rapor kuralı yeniden sınar.
DEMO_PAZARTESI = "2024-07-01"

# --- Kurucunun parametreleri: optimuma uzaklık (Görev 7, `tam`) ----------------------
# Örnekler 2024–2025 pazartesilerinin (pazartesi, bölge) kümeleridir: K5'in tam gün planında
# kendi araçla giden teslimatı EN_AZ..EN_COK olan kümeler (tarih, bölge) sırasıyla dizilir,
# PULP_TOHUM'la karıştırılır, ilk PULP_ORNEK_SAYISI alınır (Ruling R26).
PULP_EN_AZ_TESLIMAT = 6
PULP_EN_COK_TESLIMAT = 12
PULP_ORNEK_SAYISI = 20
PULP_TOHUM = 7
# CBC'nin örnek başına süre sınırı (sn); dolarsa alt sınır basılır.
PULP_SURE_SN = 120

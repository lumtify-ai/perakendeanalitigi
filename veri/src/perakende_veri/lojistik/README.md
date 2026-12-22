# Lojistik katmanı

Lumoda'nın yayımlanan dünyasının (v4 ve CRM) üstüne kurulan ayrı bir veri katmanı. Satışa,
stoğa ya da sevkiyata dokunmaz. Aynı malın depodan nasıl çıktığını, mağazaya nasıl
gittiğini ve depoya dönen iadenin nasıl işlendiğini anlatır. Yayımlanan hiçbir dosya
değişmez.

## Kavramlar

- **Teslimat.** Bir gün depodan bir mağazaya çıkan bütün mal. Adetler yayımlanan
  `sevkiyat` ile birebir tutar.
- **Depo.** Gebze deposu. Toplama gözleri, rezerv gözleri ve aralarında yürüme yolu var.
- **Toplama.** Mağaza emirlerinin ve online siparişlerin raftan alınması. Bir **tur**, bir
  toplayıcının arabayla bir kez çıkıp sevk alanına dönmesidir.
- **Rota.** Teslimatların araçlara konup mağazalara götürülmesi. Uzak şehirlere parsiyel
  (palet başına ücretli) taşıma gider.
- **İade.** Depoya dönen online iadeler. Ayıklanır, koliye konur, koli bir göze yerleşir,
  ürünler satılmak üzere kendi toplama gözüne dağıtılır.
- **Ağ.** Gebze'ye ek bir depo ya da aktarma noktası açılırsa ne olur.
- **Gizli gerçek.** Trafik, boşaltma, toplayıcı hızı, arama süresi, iade hızı. Planı
  gerçekleşen süreye çeviren model. Yayımlanmaz.

## Tablolar

Yayım sırası `tablolar.TABLOLAR`, sütunlar `tablolar.SUTUNLAR` (beyaz liste). Zaman birimi
dakika: `tarih` gün, `*_dk` o güne göre dakika (1440'ı aşabilir).

| Tablo | Satır | Sütunlar |
|---|---|---|
| `urun_fizik` | ürün | urun_id, hacim_dm3, agirlik_kg, katlanabilir, askili |
| `koli_tipi` | koli tipi | koli_tipi, en_cm, boy_cm, yukseklik_cm, hacim_dm3, max_kg, birim_tl |
| `palet_tipi` | palet | palet_tipi, en_cm, boy_cm, yukseklik_cm, max_kg, palet_basina_koli, koli_tipi |
| `teslimat` | gün × mağaza | teslimat_id, tarih, varis_tarihi, varis_yayimli, hedef, adet_replenishment, adet_ilk_dagitim, adet_acilis_transferi, adet_outlet_akisi, adet, satir, hacim_dm3, agirlik_kg, koli, palet |
| `magaza_akisi` | mağazadan çıkan akış | akis_id, tarih, varis_tarihi, kaynak, hedef, tip, adet, hacim_dm3, agirlik_kg, koli, palet, km, parsiyel_tl |
| `depo_bolge` | depo bölgesi | bolge, x0, y0, x1, y1 |
| `depo_lokasyon` | göz | lokasyon_id, lokasyon_no, bolge, koridor, raf, seviye, goz, x, y, hacim_dm3 |
| `yerlesim` | ürün × dönem | urun_id, gecerli_bas, gecerli_bit, lokasyon_id |
| `toplama_emri` | emir | emir_id, tip, hedef, tarih, dusme_dk, kesim_dk |
| `toplama_satiri` | emir × ürün | emir_id, urun_id, adet, lokasyon_id |
| `toplayici` | kişi | toplayici_id, toplayici_no |
| `vardiya` | hafta günü × vardiya | haftanin_gunu, vardiya, bas_dk, bit_dk, kisi |
| `toplama_gerceklesen` | Lumoda'nın turu | tarih, tur_no, toplayici_id, bas_dk, bit_dk, satir, adet, hacim_dm3, yurume_m, mesai_disi, aktif_toplayici |
| `arac_tipi` | araç tipi | arac_tipi, palet, hacim_m3, agirlik_kg, km_tl, sefer_tl, surucu_saat_tl, hiz_carpani, boy_m |
| `parsiyel_tarife` | km dilimi | km_alt, km_ust, palet_tl |
| `filo` | Lumoda'nın aracı | arac_id, arac_tipi, sahiplik |
| `surucu_kurali` | tek satır | kesintisiz_surus_dk, mola_dk, gunluk_surus_dk, gunluk_dinlenme_dk, haftalik_surus_dk |
| `magaza_teslim` | mağaza | magaza_id, pencere_bas_dk, pencere_bit_dk, bosaltma_sabit_dk, bosaltma_palet_dk, rampa, max_arac_tipi |
| `dugum` | düğüm | dugum_id, dugum_no, tip, sehir, bolge, enlem, boylam |
| `mesafe` | düğüm × düğüm | kaynak, hedef, hava_km, km, plan_dk |
| `lumoda_rota` | Lumoda'nın plan satırı | tarih, rota_no, kaynak, arac_tipi, cikis_dk, sira, teslimat_id, pay |
| `lumoda_rota_durak` | Lumoda'nın durağı | tarih, rota_no, sira, teslimat_id, hedef, pay, palet, hedef_gun, planlanan_varis_dk, gerceklesen_varis_dk, teslim_dk, varis_gunu, bekleme_dk, gun_kaymasi, pencere_ihlali, zamaninda |
| `lumoda_rota_maliyet` | Lumoda'nın seferi | tarih, rota_no, kaynak, arac_tipi, cikis_dk, durak, palet, hacim_dm3, agirlik_kg, km, sure_dk, bekleme_dk, donus_dk, tl, kiralik, kapasite_ihlali, surucu_ihlali, pencere_ihlali_durak |
| `aday_tesis` | tesis | tesis_id, sehir, bolge, enlem, boylam, tur, yillik_sabit_tl, acilis_tl, kapasite_palet_hafta, el_degistirme_tl_palet |
| `ana_hat_tarifesi` | aday tesis | tesis_id, km, tir_sefer_tl |
| `iade_gelis` | iade | iade_id, tarih, gelis_dk, urun_id, adet, kaynak |
| `iade_isleme_gerceklesen` | Lumoda'nın kolisi | tarih, koli_no, koli_tipi, hedef_lokasyon_id, hedef_bolge, satir, adet, hacim_dm3, agirlik, hacim_dolulugu, kapasite_ihlali, yerlestirme_m, dagitim_m, iscilik_sn |

Notlar:

- `dugum` ve `mesafe` aday tesisleri de taşır. Adaylar mağazalardan sonra gelir; Gebze
  (`DEPO`) ve mağazaların numarası değişmez.
- `aktif_toplayici`: turun başladığı anda depoda süren tur sayısı (kendisi dahil).
  Koridor sıkışıklığı bundan gelir.
- `dagitim_m`: iade kolisinin hedef gözünden çıkıp içindeki ürünleri kendi toplama
  gözlerine bırakıp dönen yürüyüş. Ürünlerinin hepsi hedef gözdeyse 0.
- Parsiyel teslimatın bedeli `parsiyel_tarife` ile hesaplanır; `lumoda_rota_maliyet` yalnız
  araçlı seferlerdir.
- Gerçekleşen tablolar yalnız sonuç taşır: dakika, metre, TL ve sayı. Hiçbir gizli çarpan
  sütun olarak yazılmaz. Sürenin alt kalemleri de yazılmaz (sürüş, mola, dinlenme,
  boşaltma dakikası); bunlar ölçüm motorundan gelir. Ne açık olduğunu dürüstçe söyleyelim:
  - Yol 0'da Lumoda'nın kendi yaşadığı sonuçlar açıktır. Örneğin ilk durağa varış,
    o gün o yönde ilk bacağın trafiğini verir.
  - Trafik gürültüsü yönlüdür: dönüş bacağı gidişin çekilişini paylaşmaz. Bu yüzden
    süreden boşaltma çarpanı ayrılamaz.
  - Tek istisna seyrektir: aynı gün aynı mağazada son durağını yapıp aynı gün dönen,
    paleti farklı iki araç (bölünmüş teslimat; araç tipi ve teslim dakikası farklı
    olabilir) boşaltma çarpanını verir. Dönüş saatleri taranarak çözülür: KÜÇÜK'te ve
    TAM'da 3 mağaza-gün birebir, 10 mağaza-günde gerçek değer en çok 3 adayın içinde.
  - Yol 1–4 hakkında hiçbir tablo bilgi taşımaz.

## Lumoda'nın bugünkü kuralları

| Konu | Lumoda bugün |
|---|---|
| Rota | Şehir başına araç; şehirde mağazalar mağaza sırasıyla yüklenir, araç dolunca yenisi çıkar. Şehirler birleşmez, teslim penceresine bakılmaz. Yükü taşıyan en küçük araç. Gebze'den 830 km'den uzak mağazalara parsiyel. |
| Toplama | Emir emir: her mağaza emrini tek toplayıcı baştan sona toplar, online sipariş tek tek. Dalga ve gruplama yok. Araba dolunca tur biter. |
| Yerleşim | Sezon başında alt kategori, sonra ürün kodu sırasıyla gözlere dizilir. Hıza bakılmaz. |
| Ağ | Tek depo: Gebze. |
| İade | Geliş sırasıyla, ürüne bakılmadan tek tip (Orta) koliye; dolan koli rezervin sıradaki gözüne. |

## Ölçüm motoru

Seri kodu yalnız `perakende_veri.lojistik.olc`'u kullanır. Motor bir planı alır, gizli
gerçekle ölçer.

```python
import pandas as pd
from perakende_veri.lojistik.olc import (
    LojistikVeri, lumoda_planlari, rota_olc, toplama_olc, iade_olc, ag_olc,
    yollarda_olc, medyan,
)

veri = LojistikVeri.oku()                     # cikti/v4_lojistik/parquet
gunler = pd.date_range("2024-03-04", "2024-03-17")
lumoda = lumoda_planlari(veri, gunler)        # tam pencerede kurulur, sonra kesilir

r = rota_olc(lumoda["rota"], veri, yol=0)     # r.sefer, r.durak, r.parsiyel, r.ozet
t = toplama_olc(lumoda["toplama"], veri, yol=0)
i = iade_olc(lumoda["iade"], veri, yol=0)
a = ag_olc(["GEBZE", "ANKARA"], veri, yol=0, gunler=gunler)

df = yollarda_olc(rota_olc, benim_planim, veri)   # yol başına özet (5 satır)
manset = medyan(df)                                # yol medyanı
```

Planların biçimi çekirdeklerin belgesindedir (`rota.py`, `toplama.py`, `iade.py`).
Eksik ya da iki kez konmuş teslimat, emir satırı ya da iade `ValueError` verir; sessizce
sıfır sayılmaz.

Geçerli bir plan (motor bunları reddeder ya da sayar):

- **Rota**: her satır `DEPO`'dan çıkar; aday tesisten çıkış ve tesisin hesapladığı hedef
  gün yalnız `ag_olc`'dadır. `rota_no` ve `sira` boş olmayan tamsayıdır.
- **Rota**: araç kapasitesini ya da mağazanın `max_arac_tipi`'sini aşan sefer
  (`kapasite_ihlali`) ve haftalık sürüş sınırını aşan sefer (`surucu_ihlali`) reddedilmez,
  sayılır. Bunlardan biri sıfır değilse plan geçerli bir rakip değildir. Toplama arabası
  ve iade kolisi ise aşılınca reddedilir.
- **Rota**: parsiyelin zaman modeli yoktur. `zamaninda_pay`, `gun_kayan` ve
  `pencere_ihlali` yalnız rotalı teslimatlardandır (payda `teslimat`, parsiyel sayısı
  `parsiyel_teslimat`). Geç kalan mağazayı parsiyele itmek payı paydayı küçülterek
  yükseltir, bedeli TL'dedir; karşılaştırmada payda da yazılmalı.
- **Toplama**: göz toplama bölgesindedir; aynı toplama gününde bir ürün tek gözde, bir
  gözde tek ürün vardır (motor gözü toplama gününde fiyatlar). İstisna: Lumoda
  yerleşiminin değiştiği güne (altı sezon açılış günü; `YERLESIM_ARALIK_BASLARI` pencere başını da taşır) kayan
  satır, emir tarihinin yerleşimiyle sınanır. Sınırlar sabittir, `tablolar["yerlesim"]`'den
  okunmaz. Artık: yalnız sınır günü B ölçülürse (`gunler=[B]`) B-1'in kayan satırları
  istisnadır ve B'nin gözleriyle örtüşebilir (TAM'da altı sınırda toplam 4 799 satır);
  sınır gününü ölçerken önceki günü de ölçün. Göz hacmi sınanmaz.
- **Toplama**: `gunler` verilirse doğal toplama günü ölçülen gün olan satır ölçülmeyen bir
  günde toplanamaz. Doğal gün emrin tarihidir; son vardiyadan sonra düşen online emrinki
  ertesi gündür (D-1'in geç emirleri D'nin işidir).
- **İade**: rafa dağıtım Lumoda'nın yayımlanan yerleşimine göredir. Bir yerleşim
  yönteminin iade dağıtımına etkisi `yerlesim`'i değiştirilmiş ayrı bir kopyayla ölçülür:
  `LojistikVeri({**veri.tablolar, "yerlesim": benim}, veri.tohum)`. Asıl `veri`
  değiştirilmez, Lumoda'nın taban çizgisi yayımlanan yerleşimle kalır. Toplama ölçümü
  `yerlesim`'i okumaz (gözler plandandır), takas onu etkilemez.

Motorun varsayımları (planlar bunlarla yarışır):

- **Toplama** olay sıralı bir gün simülasyonudur. Boşalan toplayıcı kuyruktaki ilk işi
  alır; bir mağaza emrinin turlarını tek toplayıcı arka arkaya toplar. Günler
  birbirinden bağımsızdır. Daha ağır bir planın her ölçüde daha kötü çıkacağı garanti
  değildir: sıra ve eşzamanlılık sonucu değiştirir, sonucu ölçüm söyler.
  Beklemek `toplayici_saat`'e girmez, yalnız turların süresi toplanır. Turları
  geciktirmek sıkışıklığı, dolayısıyla saati iş azalmadan da düşürebilir; turları
  bekleten bir planda bekleme ve sıkışıklık ayrıca raporlanmalıdır.
- **İade**: işleme süresi iadenin geldiği andan atanan işçinin hızıyla ölçülür, her planda
  aynıdır. Planlar koli, kapama, yerleştirme ve rafa dağıtım yürüyüşünde ayrışır.
- **Ağ**: dönem maliyeti ISO haftası sayısıyla yıllığa çevrilir (365 / (7 × hafta)). Her
  tesisin kendi filosu vardır; yayımlanan filo Gebze'nindir, aday tesisin araçları
  kiralıktır. Atama verilmeyen mağaza önce en erken teslim gününe, sonra en kısa yola göre
  bir tesise gider.

Toplama ölçümünün isteğe bağlı üç eki vardır. Verilmeyen ekin hiçbir etkisi yoktur;
hiçbiri verilmezse sonuç bit bit aynıdır ve yayımlanan `toplama_gerceklesen`'i verir (test).
`ozet`'e ve tur tablosuna yeni alan eklenmez. Kurala uymayan değer `ValueError` verir.

| Ek | Nerede | Ne yapar |
|---|---|---|
| `ayirma_sn` | `tablolar["toplama_ayar"]`, tek satır, sonlu ve ≥ 0 | Birden çok `emir_id` taşıyan turda satır başına siparişe ayırma süresi (sn). Toplayıcı hızına ve sıkışıklığa bölünür; tek emirli tur ayırma yapmaz. |
| `serbest_dk` | plan sütunu, tur içinde tek değer | Tur bu dakikadan önce başlayamaz (iş gününün 00:00'ına göre). Turu yalnız geciktirir: serbest an, emirlerin en geç düşmesi ile bunun büyüğüdür. |
| `oncelik` | plan sütunu, zincir içinde tek değer | Kuyruk sabit liste olmaktan çıkar: boşalan toplayıcı o anda hazır zincirlerden önceliği en küçük olanı alır (eşitlikte küçük `tur_no`); hazır iş yoksa vardiyası bitmeden en erken serbest kalacak olanı bekler. Başlayan zincir bölünmez. |

Ayırma süresi planda değil ölçümdedir; bir plan kendi bedelini seçemez. Asıl `veri`
değiştirilmez, ayar ayrı bir kopyayla verilir:

```python
ayar = pd.DataFrame({"ayirma_sn": [10.0]})
v10 = LojistikVeri({**veri.tablolar, "toplama_ayar": ayar}, veri.tohum)
t = toplama_olc(benim_planim, v10, yol=0)     # planda serbest_dk ve oncelik olabilir
```

`lumoda_planlari` planları her zaman tam pencerede kurar, sonra keser. İade planında
rezerv gözü sırası ilk günden başlar; dilimden kurulan plan başka gözler seçerdi.
`toplama_olc` gün verilmezse planın kendi tarihli emri olan günlerini ölçer. Son
vardiyadan sonra düşen online sipariş ertesi gün toplanır; yalnız bunları taşıyan gün
(tam pencerede 2025-12-30) ölçülmez. Ölçülmeyen plan satırları sessizce düşmez:
sayıları `ozet["olculmeyen_satir"]`'dadır.

## Yollar ve medyan

Gizli gerçeğin gürültüsü beş yolda (0–4) yeniden çekilir. Yol 0 yayımlanan dünyadır:
Lumoda'nın planını yol 0'da ölçmek yayımlanan gerçekleşen tabloları birebir verir (test).
Bir yöntemin sonucu tek yolda şans olabilir; manşet sayı beş yolun medyanıdır.
`medyan` yalnız sayısal özet anahtarlarını alır (örneğin ağ ölçümündeki `acik` listesi
düşer). Bir yolda değeri boş (NaN) olan anahtarın medyanı kalan yollardan alınır; beş
yolda da boşsa sonuç boştur.

## Yeniden üretim

```
cd veri
python -m perakende_veri.lojistik.uret            # TAM -> cikti/v4_lojistik/
python -m perakende_veri.lojistik.uret --kucuk    # KÜÇÜK -> cikti/v4_lojistik_kucuk/
```

`--tohum N` başka bir tohumla kurar. Çıktının yanındaki `meta.json` tohumu, katman
sürümünü ve girdilerin parmak izini tutar; `LojistikVeri.oku` tohumu oradan alır, farklı
bir tohum verilirse `ValueError` verir. `PARSIYEL_ESIK_KM` (830 km) yalnız tohum 2027 için
türetildi: başka tohumla yol 0'da Lumoda'nın birkaç teslimatı yayımlanan günden kayabilir
(2029'da 2 teslimat), eşik o tohum için yeniden türetilmelidir.
`--hedef D` başka dizine yazar; yayımlanan dosyaların dizini (`cikti/v4/`,
`cikti/v4_crm/`, `cikti/`) reddedilir. Aynı tohum aynı parquet baytlarını verir.
Çıktı: `parquet/` (hepsi), `lumoda-v4-lojistik.duckdb` (hepsi) ve `csv/` (büyük
`toplama_satiri` ve `toplama_gerceklesen` hariç).

KÜÇÜK katman yayımlanan TAM'ın İstanbul, Ankara ve Erzurum mağazalarıdır; bütün ürünler
ve günler.

## Gerçeklik bantları

Lumoda'nın ölçülen dünyası sektörden makul aralıklarda olmalı (`bantlar.py`). Bantlar
Lumoda'nın planlarının yol 0 ölçümünden okunur; ayarlanan şey dünyadır (pencereler,
araçlar, filo), Lumoda'nın kuralları ve hiçbir kestirici değil.

| Bant | Aralık | Ne |
|---|---|---|
| `tasima_ciro_payi` | %0,5–4 | depo → mağaza taşıma TL'si (rotalı + parsiyel) / mağaza satış cirosu |
| `oz_arac_dolulugu` | 0,50–0,70 | pazartesi, Lumoda'nın kendi araçları; palet, hacim ve ağırlık oranlarının büyüğü, sefer ortalaması |
| `zamaninda_pay` | 0,90–0,96 | rotalı teslimatların zamanında payı |
| `toplama_satir_saat` | 60–120 | mağaza emri turlarında satır / toplayıcı-saat, bütün pencere |
| `iade_birlestirme_payi` | 0,05–0,40 | koridora göre ayıran basit bir planın Lumoda'nın iade işçiliğinden kazandığı pay |

```
python -m perakende_veri.lojistik.bantlar --tohumlar 2027 2028 2029 2030 2031
```

Her tohum için katmanı bellekte kurar, bantları ölçer ve `cikti/v4_lojistik_cok_tohum.md`
ile `.json` yazar; bant dışı hücre işaretlidir. TAM'da tohum başına ~7 GB bellek ister,
tohumlar sırayla koşar.

## Gizli gerçek neden dosyada değil

Seriler yöntemleri Lumoda'ya karşı yarıştırır. Gizli çarpanlar bir dosyada olsaydı bir
yöntem onları okuyup kendini onlara göre ayarlayabilirdi; ölçüm bir sınav olmaktan çıkardı.
Bu yüzden gizli gerçek yalnız bellekte, `gizli.py` ve `olc.py` içinde kurulur. Yayımlanan
tablolar beyaz listeyle sınanır: hiçbir gizli ad sütun değildir. Bir planın gerçekte ne
kadar süreceğini öğrenmenin tek yolu motora ölçtürmektir.

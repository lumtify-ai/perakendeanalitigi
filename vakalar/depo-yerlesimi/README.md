# Depo yerleşimi

Hangi ürün hangi gözde dursun ki aynı siparişler, bugünkünden geç kalmadan, daha az saatle toplansın ("Depo Yerleşimi"
dizisi, 6 yazı)? Lumoda bugün ürünleri her sezon başında kategori ve ürün kodu sırasıyla dizer, satışa bakmaz. Vaka
lojistik katmanının (`perakende_veri.lojistik`) üstünde durur; siparişleri toplayan plan yan vakanındır (`toplama_opt`,
`vakalar/depo-toplama`). İkisi de değiştirilmez.

**Sonuç.** 2024–2025'te, beş yolun medyanıyla, önerilen yerleşim (Y4) tek tek toplamada toplam saati 136.565'ten
93.098'e (−%31,9), dolu arabada 85.965'ten 73.940'a (−%14,0) indiriyor. Ürünleri taşımanın saati iki sayının da
içindedir; geç kalan mağaza emri de online sipariş de beş yolun hiçbirinde artmıyor. İki yöntem ayrı iki depo
durumudur, kazançları toplanmaz. Kazancın çoğu ilk iki basamaktan, çok istenen ürünü yakın ve alçak göze koymaktan gelir.

Her yerleşim iki toplama yöntemiyle ölçülür: **T** tek tek (Lumoda'nın bugünkü kuralı) ve **D** dolu araba (geliş
sırasıyla en çok 20 siparişlik arabalar, kesimi en erken olan önce; yan vakanın önerdiği düzen). Kollar bir merdivendir:

| kol | yerleşim | ne zaman değişir |
|---|---|---|
| `Y0` Lumoda | kategori, sonra ürün kodu (yayımlanan `yerlesim`) | sezon başı, hepsi |
| `Y1` Yakın | çok satır beklenen ürün, sevk alanına en yakın göze | sezon başı, hepsi |
| `Y2` Yakın ve alçak | çok satır beklenen ürün, bedeli (yürüme + arama) en düşük göze | sezon başı, hepsi |
| `Y3` Değeni taşı | Y2'nin bedeli; kalan ürün ancak kazancı taşımasını geçerse yer değiştirir | sezon başı |
| `Y4` Arada da taşı | Y3, ayrıca sezon içinde haftada bir aynı kural | sezon başı ve arada |
| `Y5` Birlikte | Y4, ayrıca aynı turda istenen ürünler aynı seviyede birbirine yakın | Y4 gibi |

Üç kol yalnız karşılaştırma içindir, manşet adayı değildir: `tasimasiz` (kalan ürün yerinde durur, yeni ürün Lumoda'nın
sırasıyla boş göze girer), `yalniz_seviye` (ürün kendi rafında kalır, çok istenen aşağı iner), `bilen` (Y2'nin, dönemin
gerçek satırlarını bilen hali).

## Ölçü ve koşul

- **Toplam saat** = toplayıcı saati (katmanın motoru ölçer) + taşıma saati (`tasima.py`). Bir ürünü taşımak 2 dakika +
  iki göz arası yürüyüştür; dolu gözler arasında kapanan her zincir (iki ürünün takası gibi) bir 2 dakika daha ister.
- **Geçişin bedeli içindedir.** Her kol Lumoda'nın yerleşiminden başlar, ilk gece kendi dizilişine geçer ve o taşımalar
  da sayılır. Sonuç baştan böyle kurulmuş bir deponun değil, bugün geçen bir deponundur.
- **Fark** aynı toplama yöntemindeki Y0'a göre yol başına alınır, sonra beş yolun medyanı.
- **Koşul:** kol, beş yolun her birinde hem geç mağaza emrinde hem geç online siparişte Y0'ı aşmıyorsa geçer. Birinin
  fazlası öbürünün azıyla kapanmaz.
- **Manşet:** koşulu geçen Y1–Y5'ten toplam saati en az olan, iki yöntem için ayrı.
- **Pencereler:** geçmiş (2 Ocak–20 Ağustos 2023) yalnız okunur; ayarlar kalibrasyon penceresinde (21 Ağustos–31 Aralık
  2023, yol 0) seçilir; manşet 1 Ocak 2024–29 Aralık 2025'tir (729 gün, beş yol), ayar orada değişmez.
- **Seçilen ayarlar:** hız penceresi W = 2 hafta (bütün kollar); alfa (yürümenin bedeldeki ağırlığı) T'de 0,5, D'de 0,2;
  sezon içi taşıma haftada bir, ufku 28 gün (iki yöntemde de).

## Ölçülen sonuç

Manşet penceresi, yol medyanı (`cikti/rapor.txt`, ANA TABLO). İki tablo ayrı okunur.

**T, tek tek toplama**

| kol | toplama | taşıma | toplam | fark | geç mağaza | geç online | koşulun tuttuğu yol |
|---|---:|---:|---:|---:|---:|---:|---:|
| Y0 Lumoda | 136.365 | 200,0 | 136.565 | | 561 | 19.443 | |
| Y1 Yakın | 97.210 | 316,1 | 97.526 | −%28,6 | 260 | 3.930 | 5/5 |
| Y2 Yakın ve alçak | 94.254 | 316,1 | 94.571 | −%30,8 | 210 | 3.261 | 5/5 |
| Y3 Değeni taşı | 94.409 | 239,3 | 94.649 | −%30,7 | 213 | 3.282 | 5/5 |
| **Y4 Arada da taşı (manşet)** | **92.138** | **959,8** | **93.098** | **−%31,9** | **198** | **2.397** | **5/5** |
| Y5 Birlikte | 91.300 | 1.807,7 | 93.107 | −%31,8 | 196 | 2.290 | 5/5 |
| taşımasız | 133.762 | 0,0 | 133.762 | −%2,0 | 520 | 16.276 | 5/5 |
| yalnız seviye | 132.021 | 272,9 | 132.294 | −%3,1 | 455 | 15.589 | 5/5 |
| bilen | 91.935 | 316,2 | 92.251 | −%32,5 | 203 | 2.599 | 5/5 |

**D, dolu araba**

| kol | toplama | taşıma | toplam | fark | geç mağaza | geç online | koşulun tuttuğu yol |
|---|---:|---:|---:|---:|---:|---:|---:|
| Y0 Lumoda | 85.765 | 200,0 | 85.965 | | 248 | 2.781 | |
| Y1 Yakın | 79.722 | 316,1 | 80.038 | −%6,9 | 197 | 1.146 | 5/5 |
| Y2 Yakın ve alçak | 74.011 | 318,6 | 74.330 | −%13,5 | 120 | 1.223 | 5/5 |
| Y3 Değeni taşı | 74.045 | 205,9 | 74.251 | −%13,6 | 124 | 1.232 | 5/5 |
| **Y4 Arada da taşı (manşet)** | **73.323** | **616,9** | **73.940** | **−%14,0** | **121** | **1.174** | **5/5** |
| Y5 Birlikte | 72.655 | 1.800,8 | 74.455 | −%13,4 | 119 | 1.153 | 5/5 |
| taşımasız | 86.404 | 0,0 | 86.404 | +%0,5 | 237 | 2.715 | 1/5 |
| yalnız seviye | 81.618 | 272,9 | 81.891 | −%4,7 | 202 | 2.540 | 5/5 |
| bilen | 72.932 | 318,1 | 73.250 | −%14,7 | 119 | 1.153 | 5/5 |

- **Mesafe mi, yükseklik mi?** Tek tek toplamada iş neredeyse bütünüyle mesafe: yakına koymak (Y1) 39.039 saat, üstüne
  alçağa da bakmak (Y2) 2.956 saat kazandırıyor. Dolu arabada ikisi yarı yarıya: 5.927 ve 5.708 saat.
- **Son basamaklar küçük.** Y3, Y2'den ayrı bir kazanç değildir. Tek tek toplamada Y4 ile Y5 başa baş (9 saat, işareti
  yola göre değişiyor); dolu arabada Y5, Y4'ün gerisinde.
- **Öneri:** önce Y2, kayıtlar oturunca Y4. Sezon içi taşıma, bir ürünü taşımak T'de 6,8, D'de 3,7 dakikayı geçince
  kendini ödemez.
- **Hangisi önce?** Lumoda'nın bugünkü halinden (tek tek toplama) yalnız toplamayı düzeltmek −%37,1, yalnız yerleşimi
  düzeltmek −%31,9, ikisi birden −%45,9. İlk ikisi toplanmaz.

## Okuma sırası

1. **`cikti/rapor.txt`**: dizinin tek doğruluk kaynağı. Bölümleri: KEŞİF, LUMODA, BİR GÖZÜN BEDELİ, PARAMETRELER,
   KALİBRASYON, ANA TABLO, YOLLAR, MANŞET, YILLAR, Y1–Y5, MESAFE Mİ YÜKSEKLİK Mİ, KARŞILAŞTIRMA KOLLARI, TAŞIMA
   DUYARLILIĞI, TAŞIMA GECELERİ, KORİDOR, DOLUM, VARDİYA SONRASI ÇALIŞMA, HANGİSİ ÖNCE, SAHNE, DEMO, SINIRLAR, KORUNUM.
2. **Yazılar** (`site/src/content/yazi/depo-lojistik/depo-yerlesimi/`), sırayla:
   - `en-ust-raftaki-tisort`: hikâye. Çok istenen bir tişört, Deniz ve Pars.
   - `bir-goz-kaca-mal-olur`: bir gözün satır başına bedeli, deponun kendi kayıtlarından.
   - `cok-satan-kapiya`: Y1.
   - `alcak-raf`: Y2.
   - `tasimaya-deger-mi`: Y3 ve Y4, taşımanın süresi.
   - `hangisi-once`: toplama mı yerleşim mi, öneri, ölçümün göremedikleri.
3. **Kod**, veri akışının sırasıyla (`yerlesim_opt/`):
   1. `sabitler.py`: pencereler, yöntemler, taşıma varsayımı, ızgaralar, sızıntı kilidinin listeleri.
   2. `dizilis.py`: yerleşim tablosu (`urun_id, gecerli_bas, gecerli_bit, lokasyon_id`) ve denetimi.
   3. `mesafe.py`: sevk alanından göze ve iki göz arası yürüyüş.
   4. `tasima.py`: iki yerleşimin farkından taşınan ürün, kapalı zincir ve saat.
   5. `gecmis.py`: kolların talep için gördüğü tek kapı; `once(gun)` karar gününden önceki günleri verir.
   6. `arama.py`: raf seviyesine göre arama süresi, geçmişin tur kayıtlarından.
   7. `beklenen.py`: ürünün önündeki günlerde beklenen satırı ve hız penceresi W.
   8. `bedel.py`: gözün satır başına bedeli ve ucuzdan pahalıya sırası.
   9. `kollar.py`: Y0–Y2, karşılaştırma kolları ve kol kaydı.
   10. `degeni.py`: Y3 ve Y4'ün taşıma kararı.
   11. `birlikte.py`: Y5'in takasları.
   12. `parca.py`: yarım aylık parçada yerleşimi satırlara yazar, planı `toplama_opt`'a kurdurur, motorla ölçer.
   13. `olcu.py`: toplam saat, Y0'a fark, koşul, manşet kolu, başabaş.
   14. `kalibrasyon.py`: ayar seçme kuralı.
   15. `yan.py`: saate girmeyen ölçüler (koridor payı, gözlere dolum).
   16. `hikaye.py`: hikâyenin sahnesi, geçiş gecesi, demo.
   17. `kosucu.py`: blokları süreç havuzunda koşar, sonuçları saklar.
4. **Vaka dizinindeki betikler:** `rapor.py` (raporu basar), `sayi_denetimi.py` (yazıdaki sayılar raporda mı),
   `senaryolar.py` (sitedeki depo planı demosunun verisi).

Docstring'lerdeki "spec §…" göndermeleri yayımlanmayan bir tasarım belgesinedir; gereken bilgi bu README'de ve
docstring'lerin kendisindedir.

Birkaç özel yardımcı bilerek modüller arasında paylaşılır: `_gun_no`, `_ornek`, `_yer` (`dizilis`), `_gunun` (`tasima`),
`_kazanc`, `_sure`, `_yer_denetle` (`degeni`). Bunları ortak bir modüle taşımak yerleşim ya da ölçüm anahtarını
değiştirir ve sonuç hiç değişmeden yaklaşık 32 dakikalık manşet koşusunu yeniden ister.

## Kollar neyi görür

- G günü geçerli olacak yerleşim yalnız G'den **önceki** günlerin satırlarıyla kurulur (test: G ve sonrası değişince
  G'nin yerleşimi aynı kalır).
- **Tek istisna ürün listesidir.** Bir dönemin ürünleri sezon başında bilinir sayılır: o dönemin yayımlanan `yerlesim`
  tablosundaki ürünler dönem boyunca birer göz tutar. Liste dönem içinde hareket görmüş ürünlerden kurulduğu için küçük
  bir gelecek bilgisi taşır; Lumoda da aynı listeyi kullanır.
- Okunan tablolar: `toplama_emri`, `toplama_satiri`, `depo_lokasyon`, `urun_fizik`, `yerlesim`, `vardiya`, `toplayici` ve
  v4'ün `urun` tablosu. Gerçekleşen turları (`toplama_gerceklesen`) yalnız `arama.py`, yalnız geçmiş penceresinde okur.
- Kollar gizli gerçeği, iade tablolarını ve ölçümü görmez. `tests/test_sizinti.py` bunu kilitler: yerleşim modülleri
  `perakende_veri`'den yalnız `lojistik.sabitler`'i, `toplama_opt`'tan yalnız plan kuran tarafı içe aktarabilir; yasak
  adlar docstring'de bile geçemez.
- `bilen` geleceği bilerek okur; bu yüzden aday değildir.

## Kurulum

Python 3.12. Windows, vaka dizininden (`vakalar/depo-yerlesimi`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.2 pandas==2.3.3 duckdb==1.5.5 pyarrow==25.0.1
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ../depo-toplama
.venv/Scripts/python -m pip install -e ".[dev]"
```

`python -c "import perakende_veri.lojistik as l, toplama_opt as t; print(l.__file__, t.__file__)"` (`.venv`'in Python'uyla)
bu depoyu göstermelidir.

Veri git dışıdır. `veri/cikti/v4_lojistik/` yoksa aşağıdakilerden eksik olanlar, bu sırayla, `veri/` dizininden ve aynı
`.venv` ile üretilir (lojistik katmanı ilk ikisini okur):

```
PY=../vakalar/depo-yerlesimi/.venv/Scripts/python
$PY -m perakende_veri.v4.uret          # veri/cikti/v4/, tohum 2026
$PY -m perakende_veri.v4.crm.uret      # veri/cikti/v4_crm/
$PY -m perakende_veri.lojistik.uret    # veri/cikti/v4_lojistik/, tohum 2027
```

Yan vakanın koşulmuş olması gerekmez; yalnız kodu kullanılır.

## Üretim sırası

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yerlesim_opt.kosucu arama kalibre manset olc
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py   # yazılardaki her sayı raporda mı
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py      # site/src/data/senaryolar/depo-yerlesimi.json
```

Blok sırası bağlayıcıdır:

- `arama` raf seviyesinin arama süresini kestirir, W'yi seçer; `cikti/arama.json`'u yazar.
- `kalibre` alfa'yı ve sezon içi taşımanın sıklığı ile ufkunu seçer; `cikti/kalibrasyon.json`'u yazar. İlk iki blok
  manşet penceresini okumaz.
- `manset` bütün kolları 2024–2025'te, iki yöntemle, beş yolda ölçer.
- `olc` sonuçları toplar, yan ölçüleri, sahneyi ve demoyu kurar; `cikti/kosu.json` ile `cikti/demo.json`'u yazar.

`rapor.py` ve `senaryolar.py` yalnız bu dosyaları okur; veri okumaz, kol koşmaz.

`--isci` süreç sayısıdır (varsayılan 9); bellek yetmezse azaltılır. Günlük `cikti/kosu.log`'dadır. Yarıda kalan ya da
öldürülen koşu aynı komutla kaldığı yerden sürer. Koşu sürerken kod değişirse ya da bir blok hata verirse koşu durur,
çıkış kodu 1'dir.

**Ölçülen süreler** (12 çekirdek, 9 işçi; sıfırdan yaklaşık 42,5 dk):

| blok | duvar | işçi tepe bellek |
|---|---:|---:|
| `arama` | 0,1 dk | 1.313 MB |
| `kalibre` | 9,5 dk | 1.293 MB (en çok iki işçi; ölçüm 486 MB) |
| `manset` | 32,0 dk | 2.624 MB (en çok iki işçi; ölçüm 777 MB) |
| `olc` | 0,9 dk | 710 MB |

Dört blok önbellekten yeniden verilince 1–1,5 dk sürer. Koşudan sonra `cikti/` yaklaşık 550 MB'dır.

## Önbellek

`cikti/` ve `.venv/` git dışıdır. Saklananlar: kolların girdileri (`cikti/baglam/`), yerleşim tabloları
(`cikti/yerlesim/`), parça ölçümleri (`cikti/olcum/`) ve JSON dosyaları. Klasör adları ve JSON'lar kodun ve verinin
özetini taşır. Ölçüm dosyasının adı yerleşimin içeriğinden gelir: kod değişip aynı tabloyu verirse yeniden ölçülmez.

| değişen | yeniden koşan |
|---|---|
| yerleşim modülleri (`sabitler`, `dizilis`, `mesafe`, `tasima`, `gecmis`, `arama`, `beklenen`, `bedel`, `kollar`, `degeni`, `birlikte`) | bütün yerleşimler; ölçümlerden yalnız tablosu değişenler (`sabitler` ve `dizilis` değişirse hepsi) |
| `parca.py`; `toplama_opt`'un `olcu`, `parca`, `sonradan`, `ayristir`, `birlesim`'i; katmanın motoru | bütün ölçümler; yerleşimler kalır |
| `toplama_opt`'un kol modülleri, `oncelik`'i ya da `gelis`'i; katmanın `sabitler.py`'si ya da `meta.json`'u; v4 `urun` tablosu | her şey |
| `olcu.py`, `kosucu.py` | dört blok, yerleşim ve ölçümler önbellekten |
| `kalibrasyon.py` | `kalibre`, `olc` (önbellekten); seçilen ayar değişirse `manset` de |
| `yan.py`, `hikaye.py` | `olc` |
| `rapor.py`, `sayi_denetimi.py`, `senaryolar.py`, testler, yazılar | koşu gerekmez |

Hangi bloğun gerektiği bilinmiyorsa dördü birden verilir; hazır olan yeniden yapılmaz. `rapor.py` `kosu.json` ya da
`demo.json` eskiyse tek satır basmaz, çıkış 1 verir. `toplama_opt/olcu.py` veriyi de okur ama yerleşim anahtarında
değildir: okuma kuralı değişirse `cikti/` silinip koşu baştan verilmelidir. `cikti/baglam/` tek başına silinmez; `olc`
onu okur, yerleşimler durdukça yeniden kurulmaz.

## Testler

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q          # oyuncak veri, 366 test, yaklaşık 8 dk
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q -m veri  # TAM katman, 15 test, yaklaşık 5,5 dk
```

`-m veri` testlerinden dördü Y0'ı yan vakanın saklanan ölçümüyle karşılaştırır; `vakalar/depo-toplama/cikti/` altında o
dosyalar yoksa atlanır. Aynı eşlik raporda da vardır (KORUNUM: 136.365 ve 85.765).

## Varsayımlar ve sınırlar

Tam liste raporun SINIRLAR bölümündedir.

- **Taşımanın 2 dakikası varsayımdır,** ölçüm değildir. Rapor 0–10 dakikayı da verir, ama planları yeniden kurmaz.
- **Taşıma gece yapılır,** toplayıcıları yavaşlatmaz; kaç kişinin yaptığı modellenmez.
- **Malı gelmemiş ürünün gözü bedelsiz değişir.** Yeni ürünün gözü sezon başında ayrılır; malı gelene kadar o gözü
  değiştirmek taşıma sayılmaz. Malın lansmandan 3 gün önce geldiği varsayılır. Y4'te böyle D'de 13.845, T'de 14.590
  göz değişimi var; taşımaları yerleşim tablosundan sayan bu yüzden bizden çok bulur. Veride malın çoğu biraz daha
  erken gelir: depo stoku lansmandan medyan 4, en erken 9 gün önce görünür. Yerleşimleri yeniden kurmadan, gerçek stok
  günleriyle saydık: Y0–Y3 değişmez, Y4'ün taşıması 11–12 saat, Y5'inki 13 saat kadar artar. Dolu arabada haftalık taşımanın
  kazancı 303 saatten 292 dolayına iner. Bu sayım ayrı bir denetimdir, `rapor.txt`'te yoktur.
- **Arama süreleri bu üretilmiş deponundur;** gerçek depoda kendi kayıtlarından ölçülmelidir.
- **Sıkışıklık koridora göre değildir.** Motor onu bütün depoda sayar; çok satanları bir koridora yığmanın bedelini
  görmez. En yoğun koridor Lumoda'da satırların %14,1'ini, Y4'te T'de %17,1'ini, D'de %15,0'ını alır.
- **Rezervden gözlere dolumun yürüyüşü saate girmez.** Girseydi Y4'ün kazancı T'de %1,2, D'de %4,2 büyürdü.
- **Bir ürün bir gözdedir;** çok satanı iki göze bölmek ölçülmedi.
- **Haftada birden sık taşıma sınanmadı:** seçilen sıklık ızgaranın ilk değeridir.
- **W dört haftalık öngörüyle seçildi;** sezon başında daha uzun pencere daha az hata veriyordu. Y1–Y3'ün kazancı bu
  yüzden biraz küçük görünebilir.
- **Taşımayı fiyatlayan kollar (Y3–Y5) onu olduğundan pahalı sayar;** Y3 ile Y2'nin farkı yalnız değmeyen taşımayı
  bırakmanın payı değildir.
- **Vardiyalar ve kadro sabittir.** Kazanılan saat kendiliğinden para değildir.

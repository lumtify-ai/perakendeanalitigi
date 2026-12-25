# İade kolileme

Müşteriden dönen ürün hangi koliye girsin, koli rafa nasıl gitsin ki aynı iadeler daha az saatle yerine dönsün ("İade
Kolileme" dizisi, 5 yazı)? Lumoda bugün iadeleri geliş sırasıyla koliye doldurur ve dolan koliyi rezerve kaldırır; sonra
her koli tek başına raf raf dolaştırılır. Vaka lojistik katmanının (`perakende_veri.lojistik`) üstünde durur; başka bir
yerleşimi yan vakadan alır (`yerlesim_opt`, `vakalar/depo-yerlesimi`). Hiçbiri değiştirilmez.

**Sonuç.** 2024–2025'te Lumoda'nın iade işi yayımlanan kayıtta 25.587 saat sürüyor. Kolileri dolu, arabası boş: 8 koli
alan arabada hep 1 koli var. Saatler yayımlanan yolun (yol 0), yüzdeler beş yolun medyanıdır.

- **Arabayı doldurmak** (I1) 3.605 saat kazandırıyor (−%14,8), hiçbir ek süre varsaymadan.
- **Önceden yazılan beş koldan** en az saatlisi masada ayırmak (I4): Lumoda'ya göre −%19,2, dolu arabaya göre −%5,2. Bu,
  ayırmanın ürün başına ek 10 saniye sürdüğü varsayımıyladır. Aynı ek süreyle rafta aramak (I3) 236 saat, yani
  %1,1 (yol 0) geride: **berabere**, kazanan ilan edilmez.
- **Kontrol olarak koyduğumuz büyük koli** beşinden de az saatli çıktı: hiç ayırmadan, arabayla, Büyük koliyle
  (`I2_buyuk`) Lumoda'ya göre −%22,7, dolu arabaya göre −%9,2. Koşulu var: motor kolinin içinde ürün aramayı saymaz.
  Büyük kolide bir ürünü bulmak Orta kolidekinden 4,6 saniye uzun sürerse Orta koliyle aynı işi yapan I2'ye üstünlüğü
  biter; ek 10 saniyeyle ayıran I4'e üstünlüğü 2,3 saniyede biter.
- **Büyük koli manşet değildir,** çünkü aday listesinde yoktu; sonuç görüldükten sonra eklenmedi. Kalibrasyon döneminde de
  birinci, ama o ölçüm manşetten sonra yapıldı ve hiçbir seçimde kullanılmadı.

Kollar bir merdivendir. Kodda `I0`, raporda İ0 yazılır.

| kol | koliye ne girer | koli rafa nasıl gider | ek süre |
|---|---|---|---|
| `I0` Lumoda | geliş sırası, tek açık koli, gün sonunda kapanır | tek tek rezerve, sonra tek tek raflara | |
| `I1` Araba | I0'ın kolileri | arabayla rezerve, oradan arabayla raflara, koli koli | |
| `I2` Doğrudan rafa | geliş sırası, kargo partisi bitince kapanır | masadan arabayla, koli koli | |
| `I3` Rafta ara | I2'nin kolileri | arabadakilerin hepsi açık, tek yürüyüş | rafta arama |
| `I4` Masada ayır | gözünün bölgesine göre, K açık koli | I2 gibi | masada ayırma |

On üç kol yalnız karşılaştırma içindir, manşet adayı değildir:

| kontrol | neyi ayırır |
|---|---|
| `I2_gun`, `I4_gun` | koliyi parti yerine gün sonunda kapatmak |
| `I2_arabasiz`, `I4_arabasiz` | araba yokken doğrudan rafa gitmek ve ayırmak |
| `I0_buyuk` … `I4_buyuk` | merdivenin Büyük koliyle hali (96 dm³, Orta 60 dm³) |
| `I0_cok_buyuk` | Lumoda'nın kuralı, Çok Büyük koliyle (160 dm³) |
| `ikisi` | hem masada ayırmak hem rafta aramak |
| `yogunluk` | bölge sınırları eşit koridorla değil, önceki 28 günün iadesiyle |
| `sirali` | bütün parti göz sırasına dizilir; süresi bilinmediği için saati toplama katılmaz |

`I0_cok_buyuk` 19.826 saatle ölçülenlerin en azıdır, ama önerilmez: kolisi medyan 19,9 kg, 80 cm uzunluğunda. Tek kişinin
raflar arasında çalışacağı koli sayılmadı; bu bizim kararımızdır, ölçüm değildir.

## Ölçü ve koşul

- **Toplam saat** = ayıklama ve koliye koyma + koli kapama + yürüyüş + masada ayırma + rafta arama. Ayıklama, kapama
  (koli başına 45 sn) ve koli sınırları motorundur (`iade_olc`); arabanın yürüyüşünü vaka, motorun mesafesiyle hesaplar.
  Arabada tek koli olunca iki yürüyüş her kolide aynıdır; I0'ın toplamı yayımlanan kaydınkidir.
- **İki ek süre varsayımdır, ölçüm değildir.** Masada birden çok açık koliden doğrusuna koymak, tek koliye koymaktan;
  rafta birden çok açık kolide bulmak, tek kolide bulmaktan ürün başına 10'ar saniye uzun sayılır.
- **Başabaş** (I2'ye karşı): ayırma ek 12,3, arama ek 11,7 saniyede kazancını bitirir. Varsayıma bu kadar yakın oldukları
  için "ayırın" genel bir öneri olamaz; ölçülmesi gereken sayı budur.
- **Berabere:** I2, I3 ve I4'ün en iyi ikisinin farkı toplamın %2'sinden azsa ya da bir duyarlılık üçünün sırasını
  bozuyorsa kazanan yoktur.
- **İki taban.** I0'a göre fark, kolileri tek tek taşıyan depo içindir. Arabasını zaten dolduran depo I1'e göre okur.
- **Pencereler:** kalibrasyon 13 Şubat–31 Aralık 2023 (yalnız yol 0), manşet 1 Ocak 2024–29 Aralık 2025 (729 gün). Bölge
  sayısı (K = 12) ve manşet kolu kalibrasyonda seçildi; manşet dönemi yalnız ölçüldü.
- **Beş yol kazanç hakkında bir şey söylemez.** Yollar yalnız ayıklama hızını değiştirir, ayıklama da her kolda aynıdır:
  kazanılan saat beş yolda birdir, yalnız yüzde oynar. Tutarlılığın kanıtı haftalardır: 104 tam haftanın hepsinde I1
  I0'dan, I4 I2'den az saatli; I4 I3'ü 100 haftada geçiyor (ayırma ve arama ek 10 saniyeyle).

## Ölçülen sonuç

Manşet penceresi (`cikti/rapor.txt`, ANA TABLO, KONTROLLER, MANŞET); saatler yol 0, yüzdeler beş yolun medyanı. Ayırma ve
arama ek 10'ar saniye; Büyük kolide bulmanın uzaması sayılmadan.

| kol | kapama | yürüyüş | ek süre | toplam (yol 0) | I0'a göre | I1'e göre |
|---|---:|---:|---:|---:|---:|---:|
| I0 Lumoda | 868 | 9.533 | | 25.587 | | |
| I1 Araba | 868 | 5.929 | | 21.983 | −%14,8 | |
| I2 Doğrudan rafa | 877 | 5.696 | | 21.758 | −%15,8 | −%1,1 |
| I3 Rafta ara | 877 | 1.406 | 3.680 | 21.148 | −%18,3 | −%4,0 |
| **I4 Masada ayır (manşet, I3 ile berabere)** | **1.012** | **1.027** | **3.688** | **20.912** | **−%19,2** | **−%5,2** |
| I1 Büyük koli (kontrol) | 537 | 4.582 | | 20.306 | −%21,7 | −%8,1 |
| I2 Büyük koli (kontrol) | 546 | 4.339 | | 20.071 | −%22,7 | −%9,2 |
| I4 Büyük koli (kontrol) | 690 | 891 | 3.688 | 20.455 | −%21,1 | −%7,4 |

Ayıklama ve koliye koyma her kolda 15.186 saattir, yani Lumoda'nın toplamının %59,3'ü; hiçbir düzen ona dokunmaz.

- **Sıra.** Lumoda'dan başlayıp adım adım: arabayı doldurmak −3.605, koliyi büyütmek −1.677, rezervi atlamak −234 saat. En
  son masada ayırmak ek 10 saniyeyle +384 saat; ancak ek süre 9,0 saniyenin altındaysa kazandırır.
- **Araba neden önce?** Ek süre istemiyor ve arabalı–arabasız ölçülen 6 çiftin 6'sında kazandırıyor. Her durumda en büyük
  adım değildir: ayırmanın ek süresi 6,5 saniyeden kısaysa arabasız ayırmak (`I4_arabasiz`) I1'i geçer.
- **Yerleşimi düzelmiş depoda sıra değişiyor.** Depo Yerleşimi'nin sezon başı dizilişinde yürüyüşten kazanılacak az kalır:
  ayırmak ve aramak dolu arabanın da gerisine düşüyor (ek 10 saniyeyle I1'den +430 ve +441 saat). `I2_buyuk`, bulmanın
  uzaması sayılmadan, orada da birinci.

## Okuma sırası

1. **`cikti/rapor.txt`**: dizinin tek doğruluk kaynağı. Bölümleri: KEŞİF, LUMODA, VARSAYIMLAR, KALİBRASYON, ANA TABLO,
   MANŞET, YOLLAR, YILLAR, HAFTALAR, BASAMAKLAR, KONTROLLER, BÖLGE SAYISI, KOLİ BOYU, İKİ SANİYE, DUYARLILIK, YERLEŞİM,
   SAHNE, DEMO, SINIRLAR, KORUNUM.
2. **Yazılar** (`site/src/content/yazi/depo-lojistik/iade-kolileme/`), sırayla:
   `dolu-koli-bos-araba` (hikâye), `bir-iadenin-donus-yolu` (saniyeler nereye gidiyor), `arabayi-doldurmak` (I1, I2, koli
   boyu), `masada-mi-rafta-mi` (I3, I4, ek sürenin sınırı), `once-araba-sonra-koli` (sıra, kendi ölçümünüz, sınırlar).
3. **Kod**, veri akışının sırasıyla (`iade_opt/`):
   1. `sabitler.py`: pencereler, K ızgarası, süre varsayımları. `girdi.py`: iadeler, ürünlerinin o günkü gözü ve fiziği.
   2. `doldur.py`: açık koli başına Lumoda'nın doldurma kuralı; koli planı. `bolge.py`: masadaki ayırmanın bölgeleri.
   3. `yuruyus.py`: mesafe, koridor sırası, araba turu. `kollar.py`: on sekiz kolun koli planı ve araba turları.
   4. `olcu.py`: motorun kapısı ve vakanın yürüyüşüyle ölçü; toplam, başabaş, iki ek sürenin haritası.
   5. `secim.py`: K'nın ve manşet kolun seçimi, duyarlılıklar, berabere kuralı.
   6. `yerlesim_y2.py`: Depo Yerleşimi'nin sezon başı dizilişi (Y2), onun işlevleriyle baştan.
   7. `isler.py`: işçi süreçte koşan işler: katmanı okuma, girdi, ölçüm.
   8. `hikaye.py`: keşif, özetler, sahne, demonun örnek partisi. `kosucu.py`: blokları koşar, sonuçları saklar.
4. **Vaka dizinindeki betikler:** `rapor.py` (raporu basar), `sayi_denetimi.py` (yazıdaki sayılar raporda mı),
   `senaryolar.py` (sitedeki demonun verisi).

Docstring'lerdeki "spec §…" yayımlanmayan bir tasarım belgesidir; gereken bilgi burada ve docstring'lerin kendisindedir.

## Kollar neyi görür

- Bir iadenin kolisi yalnız ondan önce gelenlere bağlıdır. `yogunluk` sınırlarını yalnız önceki 28 günün iadesinden çizer.
  Tek istisna `sirali`: masaya gelmiş partinin bütününü görür.
- Okunan tablolar: `iade_gelis`, `urun_fizik`, `koli_tipi`, `depo_lokasyon`, `yerlesim` (ürünün o günkü gözü).
- Kollar gizli gerçeği, gerçekleşen iade kaydını (`iade_isleme_gerceklesen`) ve ölçümü görmez. `tests/test_sizinti.py`
  bunu kilitler: kol modülleri `perakende_veri`'den yalnız `lojistik.sabitler`'i ve gözü veren `lokasyon_ata`'yı içe
  aktarabilir, yan vakalardan hiçbir şeyi; yasak adlar docstring'de bile geçemez.

## Kurulum

Python 3.12. Windows, vaka dizininden (`vakalar/iade-kolileme`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.2 pandas==2.3.3 duckdb==1.5.5 pyarrow==25.0.1
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ../depo-toplama
.venv/Scripts/python -m pip install -e ../depo-yerlesimi
.venv/Scripts/python -m pip install -e ".[dev]"
```

Veri git dışıdır; `veri/cikti/v4_lojistik/` yoksa nasıl üretileceği `../depo-yerlesimi/README.md`'dedir. Yan vakaların
koşulmuş olması gerekmez, yalnız kodları kullanılır.

## Üretim sırası

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m iade_opt.kosucu kalibre manset yerlesim olc
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py   # yazılardaki her sayı raporda mı
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py      # site/src/data/senaryolar/iade-kolileme.json
```

Blok sırası bağlayıcıdır. Süreler ve en çok bellek tutan işçinin tepesi koşu günlüğündendir (`cikti/kosu.log`; 12
çekirdek, 4 işçi; `olc` ayrı bir koşudan):

| blok | ne yapar | duvar | bellek |
|---|---|---:|---:|
| `kalibre` | 2023'te K'yı ve manşet kolu seçer, `cikti/kalibrasyon.json`'u yazar; Büyük kolileri de ölçer, seçime katmaz | 1,4 dk | 1.019 MB |
| `manset` | I0'ı yayımlanan kayıtla sınar (tutmazsa durur), bütün kolları ve K'ları ölçer | 4,7 dk | 1.570 MB |
| `yerlesim` | Y2 dizilişini kurar, merdiveni ve Büyük kolileri onda ölçer | 2,0 dk | 2.703 MB |
| `olc` | keşfi, özetleri, sahneyi ve demoyu çıkarır, `cikti/kosu.json`'u yazar | 1,1 dk | 1.607 MB |

Bilgisayar başka iş yaparken `yerlesim` ve `olc` 8 dakikaya kadar uzadı. Ölçümler hazırsa dört blok saniyeler sürer.
`--isci` süreç sayısıdır (varsayılan 4). Öldürülen koşu aynı komutla kaldığı yerden sürer; koşarken kod değişirse ya da
bir blok hata verirse durur, çıkış kodu 1'dir.

## Önbellek

`cikti/` ve `.venv/` git dışıdır. Ölçümler `cikti/olcum/`'da, Y2 dizilişi `cikti/yerlesim/`'de, raporun öbür olguları
`cikti/hikaye/`'de durur; adları kodun ve verinin özetini taşır.

| değişen | yeniden koşan |
|---|---|
| kol modülleri (`sabitler`, `girdi`, `doldur`, `bolge`, `yuruyus`, `kollar`), `olcu.py`, `isler.py`; katmanın motoru ya da `meta.json`'u | bütün ölçümler ve `olc` (dört blok) |
| `yerlesim_y2.py`; `yerlesim_opt`'un yerleşim modülleri ya da `kosucu`'su; `toplama_opt`'un kol modülleri, `olcu`'su, `oncelik`'i ya da `gelis`'i; v4 `urun` tablosu | `yerlesim`, `olc` |
| `hikaye.py`, `yerlesim_opt/hikaye.py` | `olc` |
| `secim.py`, `kosucu.py` | `kalibre` ve `olc`, ölçümler önbellekten; seçilen K değişirse `manset` ve `yerlesim` de |
| `rapor.py`, `sayi_denetimi.py`, `senaryolar.py`, testler, yazılar | koşu gerekmez |

Hangi bloğun gerektiği bilinmiyorsa dördü birden verilir. `rapor.py` ve `senaryolar.py` yalnız `kosu.json`'u okur; o
eskiyse ya da raporun korunum denetimi düşerse rapor basılmaz, çıkış 1.

**`kosucu.py` ölçüm anahtarında değildir.** Saklanan sayıyı belirleyen her satır (hangi tablo okunur, hangi günler
ölçülür) `isler.py`'de durmalıdır. İlk sürümde bunlar `kosucu.py`'deydi: okuma kuralı değişse eski ölçümler taze
sayılırdı.

## Testler

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q          # oyuncak veri, 280 test, 1–3 dk
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q -m veri  # TAM katman, 3 test, 3,5–5 dk
```

`-m veri` testleri I0'ı motorla ve yayımlanan kayıtla, Y2 dizilişini yan vakanın koşusuyla (yoksa atlanır) karşılaştırır;
bir de tasarımın 2023 ön ölçümünü yineler.

## Varsayımlar ve sınırlar

Tam liste raporun VARSAYIMLAR ve SINIRLAR bölümlerindedir. Önemlileri:

- **Lumoda'nın kolileri tek tek taşıması motorun kuralıdır.** Gerçek depo iki üç koli alıyorsa iki tabanın arasındadır.
- **Sıra bu depoya bağlıdır.** Lumoda'nın malı çoğu gün 12 koridorda durur, ayrılmamış Orta koli ortalama 8,4 koridora
  gider. Çok daha fazla koridorlu bir depoda büyük kolinin payı küçülebilir, ayırmanın sınırı yükselebilir; ölçülmedi.
- **Büyük kolide bulmanın uzaması ve ağır koliyle çalışmanın yorgunluğu saate girmez.** Rapor yalnız uzamanın sınırını
  verir. Büyük koli medyan 11,8 kg, Orta 7,3 kg.
- **Göze yerleştirme ve gözü bulma süresi hiçbir kolda sayılmaz.** Göz durağı başına 10 saniye eklemek sırayı bozmuyor.
- **I0 ve I1 biraz eksik sayılır:** raflara dağıtmak için masadan rezervdeki koliye gidip dönmek motorda yoktur.
- **En iyi K, ayırmanın açık koliyle nasıl uzadığına bağlıdır.** Süre açık koliyle artsaydı (3 sn + koli başına 0,5 sn)
  kalibrasyon K = 4'ü seçerdi.
- **Malın daha erken satışa dönmesi ölçülmedi:** kolinin rezervde ne kadar beklediği veride yoktur.
- **Çok Büyük koli** arabayla, kalibrasyon döneminde ve Y2'de ölçülmedi. **Kuyruk, vardiya ve koridorda karşılaşma**
  sayılmaz. Kazanılan saat kendiliğinden para değildir.

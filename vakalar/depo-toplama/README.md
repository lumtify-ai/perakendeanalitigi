# Depo toplama

Lumoda'nın mağaza emirlerini ve online siparişlerini, bugünkünden geç kalmadan, daha az toplayıcı saatiyle
toplamak ("Depo Toplama" dizisi, 6 yazı). Vaka lojistik katmanının (`perakende_veri.lojistik`) üstünde durur.
Katmanın toplama motoruna üç isteğe bağlı girdi eklenmiştir (aşağıda); verilmediklerinde motor aynı davranır.
Altı kol bir merdivendir; her basamak öncekinin üstüne bir karar ekler:

| kol | eklediği karar | seçilen ayar |
|---|---|---|
| `K0` Lumoda | emir emir toplama (taban çizgisi) | |
| `K1` Sıra | aynı turlar, tur içinde en kısa yürüyüş | |
| `K2` Gruplama | online siparişler geliş sırasıyla N'li gruplar halinde | N = 3 |
| `K3` Yakınlık | dalgada bekleyen siparişlerden süreyi en çok kısaltan gruplar (tasarruf yöntemi) | 15 dk'lık dalga |
| `K4` Kesim | dalga takvimi ve kuyruk önceliği kargo kesimine göre | 60 dk'lık dalga; kesime son 60 dk'da düşen beklemez; kesimden sonra 120 dk'lık dalga; ertesi güne bırakma yok |
| `K5` Birleşik | K4'ün gruplarında yerel arama (sipariş taşı, değiştir) | K4'ün ayarı, en çok 10 arama turu |

Mağaza emirleri hiçbir kolda gruplanmaz; K1'den itibaren yalnız tur içi sıraları değişir. Bir turda en çok 20
online sipariş vardır. K4 ve K5'te boşalan toplayıcı, hazır işlerden en geç başlama anı (kesim − planlanan
süre) en erken olanı alır.

## Ölçü ve koşul

- **Saat:** `toplayici_saat`, bütün turların süresi. Birden çok siparişin toplandığı turda satır başına 10 sn
  ayırma süresi eklenir.
- **Koşul:** kol, beş yolun her birinde hem geç mağaza emrinde hem geç online siparişte aynı yoldaki
  Lumoda'yı aşmıyorsa geçer. Birinin fazlası öbürünün azıyla kapanmaz.
- **Manşet:** koşulu geçen kollardan saati en az olan. Fark yol başına eşlenir, sonra medyanı alınır.
- **Pencere:** emirler toplama gününe göre kesilir (son vardiyadan sonra düşen online sipariş ertesi günün
  işidir). Her gün ölçülür. Ayarlar yalnız 2023'te, yol 0'da (yayımlanan dünya) seçilir; manşet 2024–2025
  (729 gün), beş yol, ayar değişmez.
- **Ayar seçimi:** iki geç sayısı da Lumoda'nınkinin en çok %80'i olan ayarlardan en az bedellisi (bedel: saat;
  son vardiyadan sonra başlayan turların saati 1,5 sayılır). Böyle ayar yoksa iki oranın büyüğü en az olan.
  K2–K5'in hiçbirinde %80 payı tutmadı. Bedeldeki saat son vardiya bittikten sonra *başlayan* turlardır; vardiya
  bitmeden başlayıp taşan tur içinde yoktur (aşağıda "Vardiya sonrası çalışma").
- **Bekleme ve sıkışıklık:** motor beklemeyi saate katmaz; turu geciktirmek sıkışıklığı, dolayısıyla saati iş
  azalmadan da düşürebilir. Rapor bu yüzden farkı işe ve sıkışıklığa böler, bekleme saatini ayrıca basar.

Kollar gizli gerçeği görmez (`KolGirdisi`). Gruplayan kollar bir turu yalnız o ana kadar düşmüş siparişlerle
kurar. Planlar yola bağlı değildir; `perakende_veri.lojistik.olc` ile beş yolda ölçülür.

## Ölçülen sonuç

Manşet dönemi, yol medyanı (`cikti/rapor.txt`):

| kol | toplayıcı saati | fark | geç mağaza | geç online | koşulun tuttuğu yol |
|---|---:|---:|---:|---:|---:|
| K0 Lumoda | 136.365 | | 561 | 19.443 | |
| K1 Sıra | 135.078 | −%0,94 | 538 | 17.873 | 5/5 |
| K2 Gruplama | 116.186 | −%14,80 | 410 | 14.024 | 5/5 |
| K3 Yakınlık | 79.012 | −%42,06 | 152 | 43.899 | 0/5 |
| K4 Kesim | 79.469 | −%41,72 | 148 | 14.790 | 5/5 |
| **K5 Birleşik (manşet)** | **78.742** | **−%42,26** | **142** | **14.189** | **5/5** |

- K5 Lumoda'dan 57.623 saat az (günde 79,0 saat). Farkın %76,9'u daha az iş, kalanı daha az sıkışıklık.
- Yıl yıl aynı değil: K5 tek başına 2024'te koşulu 1/5 yolda, 2025'te 5/5 yolda tutuyor.
- Ayırma süresi duyarlılığı (planlar aynı): K5'in koşulu 15 sn'de 3/5, 20 sn'de 0/5 yolda tutuyor; saat farkı
  satır başına 45,5 sn'de sıfırlanıyor.
- Turda en çok 10 siparişle K5'in koşulu 3/5, 5 siparişle 0/5 yolda tutuyor.
- Tam çözüme uzaklık (200 küçük havuz, planlanan süre): K3 ortalama %2,95, en kötü %15,92; K5 ortalama %0,82,
  en kötü %10,69.

## Kazanç nereden geliyor

Ayrıştırma kolu (`dolu_araba`, `gelis.py`): K5'in ayarı, dalgaları, takvimi ve kuyruk önceliği; yalnız dalganın içi
yakınlığa bakmadan, geliş sırasıyla en çok 20 siparişlik arabalara bölünür. **Ayarı seçilmedi, manşet değildir;
kazancın nereden geldiğini gösterir.** Manşet dönemi, yol medyanı:

| plan | saat | fark | geç mağaza | geç online | tutan yol | 2024'te tutan yol |
|---|---:|---:|---:|---:|---:|---:|
| Lumoda | 136.365 | | 561 | 19.443 | | |
| dolu araba (geliş sırası) | 87.503 | −%35,83 | 204 | 17.278 | 5/5 | 0/5 |
| dolu araba, yalın kesim | 85.765 | −%37,11 | 248 | 2.781 | 5/5 | 5/5 |
| K5 Birleşik | 78.742 | −%42,26 | 142 | 14.189 | 5/5 | 1/5 |

| adım | saat | kazancın payı | iş | sıkışıklık |
|---|---:|---:|---:|---:|
| dolu araba ve kesim takvimi (dolu araba − Lumoda) | −48.862 | %84,8 | −37.465 | −11.397 |
| yakınlık ve yerel arama (K5 − dolu araba) | −8.761 | %15,2 | −6.767 | −1.995 |

"Dolu araba, yalın kesim" 6. yazının önerdiği birleşimdir (`birlesim.py`): dolu arabanın aynı turları, kuyrukta
kesimi en erken olan iş önce. Bunun da ayarı seçilmedi, manşet görüldükten sonra ölçüldü ve manşet değildir. 2025'te de
5/5 yolda tutar.

2023'ün kalibrasyon tabloları aynı şeyi söyler: geliş sırasıyla 20'li gruplar 36.656 saat, 15 dk'lık yakınlık dalgası
35.557 saat (−%3,0). Siparişlerini zaten gruplayarak toplayan bir depoda kazanç bu kadar olmaz.

## Vardiya sonrası çalışma

"Sonra başlayan tur saati" yalnız son vardiya bittiğinde (22:00) ya da sonra başlayan turları sayar. K4 ve K5'in son
akşam dalgası 21:59'da kapanır; turları o an başlar, 22:00'den sonra sürer ve bu sütunda görünmez. `ayristir` bloğu
bu yüzden iki ölçü daha hesaplar: turların 22:00'den sonraya düşen kısmı ve toplayıcının kendi vardiyasının
bitişinden sonraya düşen kısmı. Manşet dönemi, yol medyanı:

| plan | sonra başlayan tur saati | sonra çalışılan saat | 2024 | 2025 | vardiyasını aşan saat | 2024 | 2025 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Lumoda | 5.698 | 5.891 | 1.761 | 4.129 | 12.198 | 3.912 | 8.279 |
| K4 Kesim | 4.224 | 7.688 | 3.635 | 4.053 | 9.596 | 4.255 | 5.341 |
| K5 Birleşik | 4.060 | 7.562 | 3.574 | 3.988 | 9.462 | 4.175 | 5.288 |
| K5, yalın kesim | 5.194 | 7.617 | 3.596 | 4.021 | 10.251 | 4.451 | 5.820 |
| dolu araba (geliş sırası) | 6.049 | 9.434 | 4.493 | 4.941 | 11.565 | 5.194 | 6.371 |
| dolu araba, yalın kesim | 6.430 | 9.490 | 4.526 | 4.964 | 12.640 | 5.571 | 7.058 |

Vardiyadan sonra çalışılan saat kendiliğinden azalmaz, artar; K5'te %97,3'ü son dalganın turlarındandır. Vardiyasını
aşan saat K5'te iki yılın toplamında azalır, 2024'te biraz artar; yalın kesimli dolu arabada toplamda da artar.

Ayarlar ve sonradan denenen kural, eski ölçüyü 1,5 sayan bedelle seçildi. Aynı seçimler iki yeni ölçüyle de aynı
çıkar (2023, yol 0; rapordaki VARDİYA SONRASI ÇALIŞMA).

## Sonradan denenen kural

Manşet sonucu görüldükten sonra, K5'in yoğun pazartesilerde gece biriken online siparişleri mağaza işinin
arkasında bıraktığı anlaşıldı. Aynı turlarla yalnız boşalan toplayıcının sıradaki işi seçme kuralı
değiştirilerek üç kural karşılaştırıldı. **Bu bölüm manşet değildir ve manşeti değiştirmez.**

- **bugünkü:** kesimi − planlanan süresi en erken olan iş önce (K5'in kendisi).
- **gece havuzu önce:** ilk vardiya açıldığında bekleyen online siparişler bütün işlerin önünde, gerisi
  bugünkü gibi.
- **yalın kesim:** kesimi en erken olan iş önce (online 16:00, mağaza 18:00).

Kural 2023'te, yol 0'da, yukarıdaki ayar seçimi kuralıyla seçildi:

| kural | saat | sonra başlayan tur saati | bedel | geç mağaza | geç online |
|---|---:|---:|---:|---:|---:|
| Lumoda | 60.754 | 1.798,7 | | 166 | 5.886 |
| bugünkü | 35.539 | 1.645,1 | 36.362 | 32 | 4.971 |
| gece havuzu önce | 35.436 | 1.637,2 | 36.254 | 43 | 2.137 |
| **yalın kesim (seçilen)** | 34.537 | 2.128,7 | 35.601 | 68 | 1.138 |

Manşet döneminin iki yılında ölçülenler (yol medyanı):

| kural | saat | fark | sonra başlayan tur saati | geç mağaza | geç online | geç online 2024 | geç online 2025 | tutan yol |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Lumoda | 136.365 | | 5.698 | 561 | 19.443 | 4.368 | 15.075 | |
| bugünkü | 78.742 | −%42,26 | 4.060 | 142 | 14.189 | 4.581 | 9.674 | 5/5 |
| gece havuzu önce | 78.746 | −%42,25 | 4.050 | 127 | 4.937 | 1.697 | 3.085 | 5/5 |
| yalın kesim | 76.820 | −%43,67 | 5.194 | 213 | 2.644 | 1.210 | 1.441 | 5/5 |

Gece havuzu kuralı 2023'te seçilmedi, ama seçimden önce manşet döneminin iki yılında bir kez ölçülmüştü;
satırı bu yüzden tabloda. Yalın kesim geç online siparişi azaltırken geç mağaza emrini ve son
vardiyadan sonra başlayan tur saatini artırıyor.

Yazıların ve demonun bütün sayıları `cikti/rapor.txt`'te basılıdır; `sayi_denetimi.py` yazıları buna karşı
denetler.

## Okuma sırası

1. **`cikti/rapor.txt`**: dizinin tek doğruluk kaynağı. Bölümleri: KEŞİF, LUMODA, SÜRENİN PARÇALARI,
   PARAMETRELER, KALİBRASYON, ANA TABLO, YOLLAR, MANŞET, YILLAR, GEÇ SİPARİŞLER, K1–K5, DUYARLILIK, ARABANIN
   DOLULUĞU, SINIR, TAM ÇÖZÜME UZAKLIK, SAHNE, DEMO, ÜÇ YIL, SONRADAN,
   KAZANCIN AYRIŞTIRILMASI, VARDİYA SONRASI ÇALIŞMA, SINIRLAR, KORUNUM.
2. **Yazılar** (`site/src/content/yazi/depo-lojistik/depo-toplama/`), sırayla:
   - `denizin-sabahi`: hikâye. Pazartesi sabahı, geceden bekleyen siparişler, Deniz ve Pars.
   - `bir-turun-suresi`: turun dört parçası, Lumoda'nın saati, kesim, ölçü ve koşul.
   - `sira-ve-gruplama`: K1 ve K2.
   - `yakin-gozler`: K3.
   - `kesim-saati`: K4 ve kuyruk önceliği.
   - `kac-siparis-beklemeli`: K5, sonuç, ayırma süresi, kazanılan saat ve para, turdaki sipariş sayısı.
3. **Kod**, veri akışının sırasıyla (`toplama_opt/`):
   1. `sabitler.py`, `ayar.py`: kapsam, varsayımlar, ızgaralar ve kolun ayarı.
   2. `girdi.py`: toplama günü ve `KolGirdisi`; kolların gördüğü tek kapı.
   3. `plan.py`: Lumoda'nın turları ve satır dizilişinden plan tablosu.
   4. `yurume.py`: en kısa toplama turu (Ratliff–Rosenthal), bütün turlar için birlikte.
   5. `sira.py`: K1.
   6. `gruplama.py`: grupları plana çeviren ortak adım ve K2.
   7. `yakinlik.py`: dalga takvimi, havuzlar, tasarruf yöntemi ve K3.
   8. `kesim.py`: kesime göre dalgalar, kuyruk önceliği ve K4.
   9. `yerel.py`: grupların yerel araması ve K5.
   10. `kollar.py`: K0 ve kol kaydı.
   11. `tam.py`: en çok 10 siparişlik havuzda tam çözüm (PuLP/CBC); K3 ve K5'in ona uzaklığı.
   12. `olcu.py`: pencereyi okuma, ölçüm, toplanabilir kırılım, geç koşulu ve manşet kolu.
   13. `parca.py`: pencereyi yarım aylık parçalarda planlayıp ölçme ve gruplama önbelleği; sonuç bütün
       pencereninkiyle aynıdır.
   14. `kalibrasyon.py`: ayar seçme kuralı.
   15. `kosucu.py`: blokları süreç havuzunda koşar, sonuçları saklar.
   16. `hikaye.py`: hikâyenin sahnesi, demo ve geç siparişlerin günleri.
   17. `oncelik.py`, `sonradan.py`: sonradan denenen üç öncelik kuralı.
   18. `gelis.py`, `ayristir.py`: ayrıştırma kolu; vardiyadan sonra çalışılan saat ve seçimin onunla denetimi.
   19. `birlesim.py`: dolu arabanın turları yalın kesim kuralıyla; `ayristir` bloğunun ikinci yarısı.
4. **Vaka dizinindeki betikler:** `rapor.py` (raporu basar), `sayi_denetimi.py` (yazıdaki sayılar raporda mı),
   `senaryolar.py` (sitedeki depo planı demosunun verisi).

Kol modülleri gizli gerçeği ve ölçümü görmez: `tests/test_sizinti.py` içe aktarmaları ve yasak adları
(docstring dahil) kilitler; kol modülleri `perakende_veri`'den yalnız `perakende_veri.lojistik.sabitler`'i alır.

`oncelik.py`, `sonradan.py`, `gelis.py`, `ayristir.py` ve `birlesim.py` uzun koşudan sonra eklendi ve
`sabitler.py`'deki modül listelerinde bilerek yoktur: `sabitler.py` kol anahtarına girdiği için listeyi değiştirmek
saklanan bütün planları eskitirdi. Sızıntı testi onları kendi ek listesiyle aynı kurallarla tarar.

## Motordaki üç isteğe bağlı girdi

`perakende_veri.lojistik.toplama`; ayrıntısı katmanın README'sindedir.

| girdi | nerede | ne yapar |
|---|---|---|
| `ayirma_sn` | `tablolar["toplama_ayar"]`, tek satır | Birden çok sipariş taşıyan turda satır başına ayırma süresi. Planın değil ölçümün girdisidir. |
| `serbest_dk` | plan sütunu | Tur bu dakikadan önce başlayamaz; dalga kapanmadan grubun toplanmasını engeller. |
| `oncelik` | plan sütunu | Boşalan toplayıcı hazır işlerden önceliği en küçük olanı alır (K4, K5). |

## Kurulum

Python 3.12. Windows, vaka dizininden (`vakalar/depo-toplama`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.2 pandas==2.3.3 duckdb==1.5.5 pyarrow==25.0.1
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ".[dev]"
```

`pulp==3.3.2` `pyproject.toml`'dadır. Katman `veri/cikti/v4_lojistik/` altındadır
(`python -m perakende_veri.lojistik.uret`, tohum 2027).
`python -c "import perakende_veri.lojistik as l; print(l.__file__)"` bu depoyu göstermelidir.

## Testler

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q          # oyuncak veri, yaklaşık 6,5 dk
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q -m veri  # TAM katmandan pencereler
```

## Üretim sırası

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m toplama_opt.kosucu kalibre manset duyarlilik sinir ucyil tam sonradan ayristir olc
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py      # site/src/data/senaryolar/depo-toplama.json
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py   # yazılardaki her sayı raporda mı
```

Blok sırası bağlayıcıdır:

- `kalibre` (2023, yol 0) ayarları `cikti/kalibrasyon.json`'a yazar; sonraki bloklar oradan okur.
- `manset` altı kolu 2024–2025'te beş yolda ölçer.
- `duyarlilik` K5 ve K2'nin planlarını öbür ayırma süreleriyle, `sinir` K5'i turda en çok 5, 10, 15 siparişle,
  `ucyil` aynı ayarları 2023'te beş yolda ölçer.
- `tam` `cikti/tam.json`'u, `sonradan` `cikti/sonradan.json`'u yazar.
- `ayristir` `cikti/ayristir.json`'u ve `cikti/birlesim.json`'u yazar; yeniden kurduğu planların ölçümünü saklananla
  birebir karşılaştırır.
- `olc` sonuçları toplar, sahneyi, geç siparişlerin günlerini ve demoyu kurup `cikti/kosu.json` ile
  `cikti/demo.json`'u yazar.

`rapor.py` `kosu.json` ve `demo.json`'u okur; veri okumaz, kol koşmaz. `senaryolar.py` de yalnız koşunun
çıktısını kullanır.

`--isci` süreç sayısıdır (varsayılan 6). Günlük `cikti/kosu.log`'dadır. Yarıda kalan ya da öldürülen koşu aynı
komutla kaldığı yerden sürer: dosyalar geçici adla yazılıp yerine konur, hazır ölçümler yeniden yapılmaz. Bir
blok hata verirse koşu durur, çıkış kodu 1'dir.

**Ölçülen süreler** (12 çekirdek, 6 işçi; blokların toplamı yaklaşık 2 sa 59 dk):

| blok | duvar | işçi tepe bellek |
|---|---:|---:|
| `kalibre` | 52,1 dk | 877 MB |
| `manset` | 33,4 dk | 1.034 MB |
| `duyarlilik` | 14,6 dk | 790 MB |
| `sinir` | 57,2 dk | 1.065 MB |
| `ucyil` | 2,5 dk | 658 MB |
| `tam` | 1,2 dk | 2.726 MB (tek işçi) |
| `sonradan` | 3,3 dk | 784 MB |
| `ayristir` | 10,7 dk | 796 MB |
| `olc` | 4,3 dk | 815 MB (ana süreç 829 MB) |

Altı işçiyle yaklaşık 6–7 GB boş bellek gerekir. Koşudan sonra `cikti/` 79 MB'dır.

## Önbellek

`cikti/` ve `.venv/` git dışıdır. Plan saklanmaz; saklanan, dalgalardaki gruplamalar (`cikti/gruplar/`), ölçüm
kırılımları (`cikti/olcum/`, `cikti/sonradan/`, `cikti/ayristir/`) ve pencere özetleridir (`cikti/defter/`). Klasör
adları ve JSON dosyaları kodun ve katmanın özetini taşır:

| değişen | yeniden koşan |
|---|---|
| kol modülleri (`sabitler`, `ayar`, `girdi`, `plan`, `kollar`, `yurume`, `sira`, `gruplama`, `yakinlik`, `kesim`, `yerel`), katmanın `sabitler.py`'si ya da `meta.json`'u | her şey, gruplamalar dahil |
| `olcu.py`, `parca.py`; katmanın `olc.py`, `toplama.py`, `gizli.py`, `depo.py`'si | bütün ölçümler ve JSON dosyaları; gruplamalar kalır |
| `kalibrasyon.py` | `kalibre`, `sonradan`, `ayristir`, `olc` (ölçümler önbellekten); seçilen ayar değişirse `manset` ve sonrası da |
| `tam.py` | `tam`, `olc` |
| `oncelik.py`, `sonradan.py` | `sonradan`, `ayristir`, `olc` |
| `gelis.py`, `ayristir.py` | `ayristir`, `olc` |
| `birlesim.py` | `ayristir` (yalnız birleşimin ölçümleri), `olc` |
| `kosucu.py`, `hikaye.py` | `olc` |

`rapor.py` anahtarlardan biri eskiyse tek satır basmaz, çıkış 1 verir. Yalnız rapor metni ya da yazı değişikliği
için koşu gerekmez.

## Varsayımlar ve sınırlar

- **Ayırma süresi** (çok siparişli turda satır başına 10 sn) verinin değil bu vakanın varsayımıdır; duyarlılık
  0–60 sn arasını ölçer, ama planları yeniden kurmaz.
- **Bir turda en çok 20 online sipariş** varsayımdır; rapor daha küçük sınırları da ölçer.
- **Yürüme hızı 1 m/sn** hem motorun hem planlayanın değeridir; arama ve alma süreleri katmanındır.
- **Planlanan sürede** satır başına yürüme dışı 35 sn sayılır (2023'ün gerçekleşen turlarından yuvarlanmış
  ortalama). Yalnız kuyruk önceliğinin tahminidir, ölçülen saate girmez.
- **Fazla mesai:** ayar seçilirken son vardiyadan sonra başlayan turların saati 1,5 kat sayılır; manşet ham saattir.
- **Vardiyalar ve kadro sabittir.** Kazanılan saat kadrodan düşülmedi; kendiliğinden para değildir.
- Yalnız emir toplama ölçülür: paketleme, sevk, iade işleme, gözlerin yeri ve kamyon kalkışı kapsam dışıdır.
- Mağaza emirlerinin turları Lumoda'nınkidir.
- **Sıkışıklık koridora göre değildir.** Motor onu bütün depoda o an turda olan kişi sayısından hesaplar; aynı koridora
  toplanan arabalar birbirini ayrıca yavaşlatmaz.
- **K4'ün seçilen 60 dk'lık dalgası ve 60 dk'lık kesim payı** ızgaranın en büyük değerleridir; daha uzunu denenmedi.
- Ayarların sayısal değerleri yalnız 2023'te ve yol 0'da seçildi; tasarımda 2024'ten dört haftaya bakıldı, ilk öncelik
  kuralı (kesim − planlanan süre) bunlardan ikisine bakılarak yazıldı.
- Tam çözüme uzaklık 6–10 siparişlik havuzlarda, turda en çok 4 siparişle ve planlanan süreyledir; 20 siparişlik
  turların uzaklığı değildir.

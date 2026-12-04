# Kaggle paketi

Lumoda v4'ü (perakende ve CRM katmanı, 24 tablo) Kaggle'a yüklenecek hâle
getirir. Veri sentetik, lisans CC BY 4.0.

| Dosya | Ne işe yarar |
|---|---|
| `sutunlar.py` | Her tablonun ve her sütunun İngilizce açıklaması. Kaggle'ın veri görüntüleyicisinde görünür. |
| `aciklama.md` | Veri setinin Kaggle sayfasındaki tanıtım metni (İngilizce, sonunda Türkçe paragraf). |
| `hazirla.py` | Yükleme klasörünü üretir; açıklanmamış ya da fazla açıklanmış sütunda durur. |
| `lumoda-baslangic.ipynb` | Başlangıç defteri, çıktılarıyla birlikte. |
| `defter_kur.py` | Defterin hücrelerini yeniden yazar (çıktısız). |
| `kapak.png`, `kapak-564x284.png` | Kaggle başlık ve küçük resmi (2x ve tam ölçü). Desen gerçek veriden: mağaza × hafta ızgarasında SKU'ların rafta kaldığı gün oranı; turuncu boş raf. |
| `kapak_kur.py` | Kapağı yeniden çizer (`python kapak_kur.py <izgara.parquet klasörü> <çıktı.png>`; ızgara `stok`'tan mağaza × hafta ortalama `stoklu_gun / 7`). |

Sütun adları Türkçe kalır: sitedeki kod ve yazılar bu adları kullanıyor.
Bütün bağlantılar `?k=kaggle` taşır; gelen okur sitenin sayacında `kaggle`
kanalında görünür.

## Paketi üretmek

Önce v4 ve CRM verisi üretilmiş olmalı (`cikti/v4/parquet`,
`cikti/v4_crm/parquet`).

```
python -m perakende_veri.kaggle.hazirla --kullanici <kaggle-kullanici-adi>
```

Çıktı `cikti/kaggle/` (git dışı): `veri/` altında 24 Parquet ve
`dataset-metadata.json`, `defter/` altında defter ve `kernel-metadata.json`.
Parquet dosyaları aynı diskte sabit bağlantıyla gelir, 1 GB ikinci kez
yazılmaz.

## Yüklemek

Kaggle hesabı ve API anahtarı kullanıcıdadır. İlk yükleme 2026-12-03'te
Kaggle CLI 2.2.5 ile yapıldı (`uv tool install kaggle --with six`; `six`
bağımlılığı eksik geliyor). İki tuzak:

- **Yeni biçim anahtar (`KGAT_…`) `kaggle.json`'dan okunmaz.** Okuma
  komutları anahtarsız da çalıştığı için bağlantı varmış gibi görünür, yazma
  ise giriş uyarısıyla sessizce düşer (çıkış kodu 0). Anahtar
  `KAGGLE_API_TOKEN` ortam değişkeniyle verilir.
- **Windows'ta göreli `-p cikti/kaggle/veri` yüklemeyi bozar:** araç yükleme
  önbelleğinin dosya adını bu yoldan kurar ve var olmayan bir klasöre yazmaya
  çalışır. Komutu klasörün içinden `-p .` ile çalıştırın.

```
cd cikti/kaggle/veri   && kaggle datasets create -p .
cd cikti/kaggle/defter && kaggle kernels push -p .
```

**Kaggle aracını `PYTHONUTF8=1` ile çalıştırın.** `metadata --update` tanım
dosyasını kodlama belirtmeden açıyor; Windows'ta UTF-8 metin cp1252 okunur ve
Kaggle'a bozuk gider ("satış" → "satÄ±ÅŸ"). 2026-12-04'te tanıtım ve
açıklamalar bu yüzden bir gün bozuk kaldı, UTF-8 kipinde yeniden gönderilince
düzeldi. `kernels push` defteri UTF-8 okuyor, onda sorun yok.

**Oluşturmadan sonra tanımı güncellemek gerekir.** Kaggle `create` sırasında
dosya açıklamalarını, etiketleri, kaynağı ve güncelleme sıklığını almıyor;
bunlar `kaggle datasets metadata --update -p <klasör> suyunu/lumoda-synthetic-fashion-retail`
ile verilir. Güncelleme komutu lisansı kısa adla (`CC-BY-4.0`) reddeder
("invalid license"); JSON'un bir kopyasında Kaggle'ın uzun adı
(`Attribution 4.0 International (CC BY 4.0)`) yazılır. 2026-12-04'te
etiketler, kaynak, sıklık ve dosya açıklamaları böyle işlendi; sütun
açıklamaları aynı istekle gitti ama sayfada görünmedi (doğrulanmadı).
Usability 8,2'de kaldı ("missing file descriptions"): Kaggle'ın önizleme
gösteremediği dört büyük dosyada (`satis`, `fis`, `fis_satir`, `online_olay`,
80 MB üstü) açıklama sayfada hiç çizilmiyor; şemasız yeniden göndermek de
değiştirmedi. 25 MB'lık `stok`'ta görünüyor. Puanı tamamlamanın tek bilinen
yolu bu dosyaları bölmek; tablo başına tek dosya düzenini bozduğu için
yapılmadı.

Veri seti `kaggle datasets create` ile **gizli** başlar; `--public` verilmez.
Defter de `is_private: true` ile gider. İkisi Kaggle'da gözden geçirildikten
sonra sayfadan herkese açılır. Defter veri setine bağlı olduğu için veri seti
önce yüklenmeli.

Web arayüzünden yüklenecekse: `veri/` klasöründeki Parquet dosyaları
sürüklenir, başlık, alt başlık ve açıklama `dataset-metadata.json`'dan
kopyalanır. Sütun açıklamalarını arayüzden tek tek girmek yerine API yolu
önerilir; `resources` alanı onları kendisi yazar.

Önerilen etiketler (Kaggle arayüzünden eklenir): retail, business,
time series analysis, tabular, clothing and accessories, e-commerce services.

## Defteri yeniden çalıştırmak

Defter veriyi Kaggle'da `/kaggle/input` altında kendisi bulur; yerelde
`LUMODA_DATA` ortam değişkeni yükleme klasörünü göstermelidir:

```
LUMODA_DATA=cikti/kaggle/veri jupyter nbconvert --to notebook --execute --inplace src/perakende_veri/kaggle/lumoda-baslangic.ipynb
```

Defter pandas, pyarrow ve matplotlib ister; yerel tam koşu birkaç dakika
sürüyor (`satis` 18 milyon, `stok` 10 milyon satır). Bellek kullanımı
ölçülmedi; Kaggle'ın standart defter makinesinde çalışacağı varsayımı henüz
sınanmadı.

## Sürüm

Paket v4 içindir. Veri sürümü değişince (`veri-v5` gibi) `sutunlar.py`
güncellenir, `hazirla.py` eksik açıklamada durarak bunu hatırlatır; Kaggle'a
`kaggle datasets version -p cikti/kaggle/veri -m "v5"` ile yeni sürüm
yüklenir.

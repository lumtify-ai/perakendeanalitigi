# perakendeanalitigi.com

**Canlı: https://perakendeanalitigi.com**

Türkçe perakende analitiği vakaları: her vaka tek bir somut soruyu matematiksel
model, SQL ve Python ile uçtan uca çözer. Kullanılan veri seti, çözüm kodu ve
demo senaryoları burada açık olarak yayımlanır.

Bir [Lumtify](https://lumtify.com) projesidir.

## Depo yapısı

| Dizin | İçerik |
|---|---|
| `site/` | Astro ile üretilen statik site |
| `veri/` | Sentetik moda perakende veri setinin üreticisi (Python) |
| `vakalar/` | Vaka başına tam çözüm kodu: model, SQL, notebook, senaryo önhesaplama |

Sitedeki kod küratörlüdür: okunabilir tek bir SQL ve tek bir Python dosyası
gösterilir. Ham katman — tam çözüm, testler, alternatifler — bu depodadır.

## Diziler ve kodları

Her dizinin yazıları sitede, tam çözüm kodu `vakalar/` altında durur.

| Dizi | Kod |
|---|---|
| [İlk Sevkiyat](https://perakendeanalitigi.com/allocation/ilk-sevkiyat/) | `vakalar/allocation` |
| [Depodan Mağazaya](https://perakendeanalitigi.com/replenishment/depodan-magazaya/) | `vakalar/replenishment` |
| [Tekrar Sipariş (RPT)](https://perakendeanalitigi.com/rpt/tekrar-siparis/) | `vakalar/rpt` |
| [Blok Transfer](https://perakendeanalitigi.com/transfer/blok-transfer/) | `vakalar/blok-transfer` |
| [Kırıklık Transferi](https://perakendeanalitigi.com/transfer/kiriklik-transferi/) | `vakalar/kiriklik` |
| [Açma-Kapama Transferi](https://perakendeanalitigi.com/transfer/acma-kapama-transferi/) | `vakalar/acma-kapama` |
| [İndirim Takvimi](https://perakendeanalitigi.com/indirim/indirim-takvimi/) | `vakalar/markdown` |
| [Kampanya Planı](https://perakendeanalitigi.com/indirim/kampanya-plani/) | `vakalar/kampanya` |
| [Yaşam Eğrisi](https://perakendeanalitigi.com/range-plan/yasam-egrisi/) | `vakalar/yasam-egrisi` |
| [Koleksiyonu Daraltmak](https://perakendeanalitigi.com/koleksiyon/sku-rasyonalizasyonu/) | `vakalar/rasyonalizasyon` |
| [Beden ve Koli](https://perakendeanalitigi.com/assortment/beden-koli/) | `vakalar/beden-paket` |
| [Talep Tahmini](https://perakendeanalitigi.com/assortment/talep-tahmini/) | `vakalar/talep-tahmini` |
| [Mağaza Gruplama](https://perakendeanalitigi.com/magaza-kumeleme/magaza-gruplama/) | `vakalar/kumeleme` |
| [Tedarikçi Performansı](https://perakendeanalitigi.com/tedarik/tedarikci-performansi/) | `vakalar/tedarikci-performans` |
| [Satış Kaybı](https://perakendeanalitigi.com/is-zekasi/satis-kaybi/) | `vakalar/yok-satma` |
| [Kırıklık ve Atıl Stok](https://perakendeanalitigi.com/is-zekasi/kiriklik-atil-stok/) | `vakalar/kiriklik` |
| [Rota Optimizasyonu](https://perakendeanalitigi.com/depo-lojistik/rota-optimizasyonu/) | `vakalar/rota-optimizasyonu` |
| [Depo Toplama](https://perakendeanalitigi.com/depo-lojistik/depo-toplama/) | `vakalar/depo-toplama` |
| [Depo Yerleşimi](https://perakendeanalitigi.com/depo-lojistik/depo-yerlesimi/) | `vakalar/depo-yerlesimi` |
| [İade Kolileme](https://perakendeanalitigi.com/depo-lojistik/iade-kolileme/) | `vakalar/iade-kolileme` |
| [Ağ Tasarımı](https://perakendeanalitigi.com/depo-lojistik/ag-tasarimi/) | `vakalar/ag-tasarimi` |
| [Müşteri Terk Tahmini](https://perakendeanalitigi.com/crm/musteri-terk/) | `vakalar/musteri-terk` |
| [Ürün Sıralama](https://perakendeanalitigi.com/crm/urun-siralama/) | `vakalar/urun-siralama` |
| [Yaşam Boyu Değer](https://perakendeanalitigi.com/crm/yasam-boyu-deger/) | `vakalar/ltv` |

Konuya yeni başlayanlar için: [Perakende nedir?](https://perakendeanalitigi.com/temeller/perakende-nedir/),
[Perakende analitiği nedir?](https://perakendeanalitigi.com/temeller/perakende-analitigi-nedir/),
[Merchandiser ne iş yapar?](https://perakendeanalitigi.com/temeller/merchandiser-ne-is-yapar/) ve
[perakende metrikleri ve formülleri](https://perakendeanalitigi.com/temeller/perakende-metrikleri/).
Terimler [sözlükte](https://perakendeanalitigi.com/sozluk/); veri setinin tabloları
[veri seti sayfasında](https://perakendeanalitigi.com/veri-seti/).

## Dağıtım

Site Cloudflare Pages üzerinde barındırılır.

| Ayar | Değer |
|---|---|
| Build komutu | `npm run build` |
| Çıktı dizini | `site/dist` |
| Kök dizin | `site` |
| İzlenen yollar | `site/*`, `vakalar/*` |

`veri/` izlenen yolların dışındadır: veri üreticisindeki bir Python commit'i
siteyi yeniden kurmaz.

## Veri seti

Tek kurgusal moda perakende zinciri, Lumoda: 84 mağaza ve bir online kanal,
2023–2025, 1.870 option (8.506 SKU). Bütün vakalar ve yazılar aynı evreni (v4)
kullanır.

Veri **tamamen sentetiktir**; hiçbir gerçek şirket verisi içermez. Üretim sabit
tohumludur (2026), yani aynı komut her zaman aynı veriyi üretir.

Üretilen dosyalar repoya girmez; `veri-v4` etiketiyle GitHub Releases üzerinden
CSV, Parquet ve tek dosya DuckDB olarak dağıtılır. Önceki sürümler (v1, v2, v3)
arşiv olarak Releases'te duruyor; üretici kodları yalnız kendi etiketlerinde.

Yeniden üretmek için (çekirdek ve CRM katmanı):

```bash
cd veri && pip install -e ".[dev]"
python -m perakende_veri.v4.uret
python -m perakende_veri.v4.crm.uret
```

## Lisans

Kod MIT (`LICENSE`). Veri setleri ve yazılı içerik CC BY 4.0 (`LICENSE-VERI`).

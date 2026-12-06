---
terim: SKU
kisa: Stock Keeping Unit; stokta ayrı sayılan en küçük ürün birimi. Moda perakendesinde bir option'ın bir bedeni.
ingilizce: Stock Keeping Unit
esanlam:
  - stok kodu
  - stok birimi
sayfa: true
aramaBasligi: SKU nedir? Perakendede stok birimi ne demek
---

SKU (stock keeping unit), stokta ayrı sayılan en küçük ürün birimidir. Bir
şirketin "bundan elimde kaç tane var?" diye sorduğu her satır bir SKU'dur.
Moda perakendesinde bu, bir modelin bir renginin bir bedenidir: siyah
balıkçı yaka kazağın M bedeni.

## SKU kodu nasıl kurulur?

İyi bir SKU kodu okunabilir olur. [Ürün
Hiyerarşisi](/temeller/urun-hiyerarsisi/) yazısındaki örnekte kod üç
parçadan oluşur:

MDL0012-SYH-M = ürün kodu – renk kodu – beden

Rapor satırına bakan kişi hangi model, hangi renk, hangi beden olduğunu kodun
kendisinden görür. Kodu böyle kurmayan sistemlerde herkes yanında bir çeviri
tablosuyla çalışır.

## Kaç SKU, kaç karar?

Aynı yazıdaki Lumoda'da 148 model, 370 option ve 1.678 SKU var.
Option'ların çoğu beş bedenli, aksesuarlar tek beden. Stok mağazada durduğu
için asıl tablo mağaza çarpı SKU'dur: 1.678 × 84 = 140.952 hücre. Her
hücrede ayrı bir soru vardır: stok var mı, satıyor mu, duruyor mu?

Bu yüzden ölçüm SKU düzeyinde yapılır. Stok, satış, kırık beden ve atıl
stok SKU düzeyinde sayılır. Karar ise çoğu zaman bir üst düzeyde, option
düzeyinde verilir. Tek bir bedeni tek başına taşımak, gittiği yerde eksik
bir set kurar ve ayrıldığı yerde seti bozar.

## Neyle karıştırılır?

**Barkod.** Barkod (EAN, GTIN) ürünün üzerindeki, okuyucuyla taranan
numaradır ve genellikle ulusal ya da uluslararası bir sisteme bağlıdır. SKU
ise şirketin kendi iç kodudur. Çoğu zaman bir SKU'ya bir barkod düşer, ama
ikisini kuran sistem ve amaç farklıdır.

**Model kodu.** Model kodu tasarımı anlatır, SKU ise sayılan birimi. Bir
model kodunun altında renk ve beden sayısı kadar SKU olur.

**Pazaryeri stok kodu.** Pazaryerleri satıcıdan her ürün satırı için bir
stok kodu ister. Bu, satıcının kendi SKU'sudur ve çoğu zaman renk ve beden
birlikte seçilen varyantı anlatır.

## Perakende analitiğinde neden önemli?

Satış verisinin en alt katmanı SKU'dur, ama anlamlı soru nadiren orada
sorulur. "Hangi SKU çok sattı?" sorusunun cevabı çoğu zaman bir bedenin
hikâyesini anlatır. "Hangi option'ı nereye gönderelim?" sorusu ise bütün
bedenleri birlikte düşünmeyi gerektirir. İyi bir analiz SKU'da ölçer, option
ya da model düzeyinde karar verir ve ikisini birbirine karıştırmaz.

SKU sayısı bir maliyettir de. Her yeni renk ve beden, depoda bir göz,
mağazada bir askı ve raporda bir satır daha demektir. Koleksiyon genişledikçe
her SKU'nun derinliği azalır ve kırık beden ihtimali artar.

SKU rasyonalizasyonu, adına rağmen çoğu zaman option düzeyinde yapılır:
koleksiyondan bir bedeni değil, bir rengi çıkarırız. [Koleksiyonu
Daraltmak](/koleksiyon/sku-rasyonalizasyonu/) dizisi bu kararın sonuçlarını ölçer.

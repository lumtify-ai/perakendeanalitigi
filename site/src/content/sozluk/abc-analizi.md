---
terim: ABC analizi
kisa: Kalemleri tek bir ölçüye göre büyükten küçüğe dizip A, B ve C diye üç sınıfa ayırmak. Toplamın çoğunu taşıyan az sayıda kalemi öne çıkarır.
ingilizce: ABC analysis
esanlam:
  - ABC sınıflandırması
  - Pareto analizi
  - 80/20 kuralı
sayfa: true
aramaBasligi: ABC analizi nedir? Nasıl yapılır, Pareto ile farkı
---

ABC analizi, bir listedeki kalemleri tek bir ölçüye göre büyükten küçüğe
dizip üç sınıfa ayırmaktır. A, toplamın çoğunu taşıyan az sayıda kalemdir.
C, sayıca kalabalık ama toplamda az yer tutan geri kalandır. Stok yönetiminde ürünler böyle
sınıflanır; perakendede mağazalar ve müşteriler de. Psikolojideki ABC
analizi başka bir şeydir, bu sayfa işletmedekini anlatıyor.

## ABC analizi nasıl yapılır?

1. Neyi, hangi ölçüyle sınıflayacağınızı seçin: ürünleri yıllık ciroyla,
   mağazaları ciroyla, müşterileri bıraktıkları kazançla.
2. Kalemleri bu ölçüye göre büyükten küçüğe dizin.
3. Her kalemin toplamdaki payını ve birikimli payı hesaplayın.
4. Sınırları koyun.

Sınır iki türlü konur. Paya göre koyarsanız birikimli cironun ilk %80'ine
kadar olanlar A, sonraki %15 B, son %5 C olur. Sayıya göre koyarsanız
kalemlerin ilk %20'si A, sonraki %30'u B, kalan yarısı C olur. Bu oranlar
alışkanlıktır, kural değildir.

Bir örnek: on ürünün yıllık cirosu aşağıdaki gibi olsun, toplam 1.000 bin
TL. Sınırlar paya göre konmuş.

| Ürün | Ciro, bin TL | Birikimli pay | Sınıf |
|---|---:|---:|---|
| 1 | 400 | %40 | A |
| 2 | 250 | %65 | A |
| 3 | 120 | %77 | A |
| 4 | 80 | %85 | B |
| 5 | 50 | %90 | B |
| 6 | 40 | %94 | B |
| 7 | 25 | %96,5 | C |
| 8 | 15 | %98 | C |
| 9 | 12 | %99,2 | C |
| 10 | 8 | %100 | C |

Üç ürün cironun %77'sini getiriyor. Son dört ürün %6'sını.

## Pareto ile farkı

Pareto ilkesi bir gözlemdir: sonucun büyük kısmı az sayıda kalemden gelir.
80/20 kuralı diye bilinir. ABC analizi bu gözleme dayanan bir sınıflama
yöntemidir. Pareto analizi listeyi ikiye böler, ABC üçe.

80 ve 20 sabit sayılar değildir, her veride başka çıkar. Bu sitenin örnek
zinciri [Lumoda](/veri-seti/)'da yeni müşterilerin en değerli onda biri, iki
yıllık toplam katkının %42'sini getiriyor. Koleksiyondaki ürünlerin plan
adedi en küçük onda biri ise kış sezonunda 937.950 adetlik planın 20.350
adediydi: yaklaşık %2'si.

## Bu sitedeki örnek: ciro sınıfı

Lumoda mağazalarını böyle sınıflıyor. Son on iki ayın net cirosuna göre
sıralıyor, ilk %20'ye A, sonraki %30'a B, kalanına C diyor. Gruplanan 67
mağazanın 13'ü A, 20'si B, 34'ü C. A sınıfının alt sınırı 116,4 milyon TL,
B'ninki 53,4 milyon TL. Sitede bunun adı [ciro
sınıfı](/sozluk/#ciro-sinifi).

Sınıf kolay hesaplanıyor ve sezondan sezona pek değişmiyor. Ama [Mağaza
Gruplama](/magaza-kumeleme/magaza-gruplama/) dizisi bir şey daha ölçtü:
sınıf, mağazanın müşterisi hakkında neredeyse hiçbir şey söylemiyor. Ciro
sınıfının mağazaların gerçek müşteri profiliyle uyumu 0,035 çıktı. Bu
ölçüde 1 tam uyum, 0 kurayla gruplama demek.

Depoda aynı fikir yerleşime uygulanır: en çok istenen ürün sevk alanına en
yakın göze konur. Lumoda'nın deposunda bu kural, siparişler tek tek
toplanırken deponun saatinin %28,6'sını kazandırdı. Yirmiye kadar sipariş
aynı turda toplanırken kazanç %6,9'da kaldı. İki sayı da ürünleri yeni
gözlerine taşımanın saati düşüldükten sonra. Ölçüm [Çok Satan
Kapıya](/depo-lojistik/depo-yerlesimi/cok-satan-kapiya/) yazısında.

## Neyle karıştırılır?

**XYZ analizi.** ABC kalemin ne kadar büyük olduğuna bakar. XYZ talebinin ne
kadar düzenli olduğuna: X düzenli, Z düzensiz. İkisi birlikte de kullanılır.

**Ciro sınıfı.** ABC analizinin mağazalara, ciroyla uygulanmış hâlidir.

**Stok devir hızı.** ABC payı ölçer, [stok devir
hızı](/sozluk/stok-devir-hizi/) stoğun ne kadar çabuk döndüğünü. Çok satan
bir A ürünü stoğu büyükse yavaş dönebilir.

## Ne zaman yanıltır?

**Tek ölçü tek şeyi görür.** Ciroya göre A olan ürün kâra göre B olabilir.
Lumoda'nın ciro sınıfı mağazanın ölçeğini taşıyor, müşterisini taşımıyor.
Büyük bir mağaza ile küçük bir mağaza aynı şeyleri satıyor olabilir.

**C'yi kesmek kazandırmayabilir.** Listenin altı küçük görünür, kesmesi
kolaydır. Lumoda'da plan adedi en küçük %10 ürünü kesen kural,
zincirin katkısını iki sezonda 14,53 milyon TL düşürdü. Kesilen ürünlerin
planı küçüktü, ama talebine göre de az planlanmışlardı: toplam talepleri
toplam planlarının iki katından fazlaydı. Bu hesap, ürün azalınca düşen numune, katalog ve depo yükünü
saymıyor. Ayrıntısı Koleksiyonu Daraltmak dizisinin [Kural Tabanlı
Yöntem](/koleksiyon/sku-rasyonalizasyonu/kural-tabanli-yontem/) yazısında.

**Yeni kalem C görünür.** Geçmişi kısa olanın toplamı küçük çıkar. Lumoda'da
yarım yıllık geçmişi olmayan yeni mağaza sıralamaya girmiyor ve C alıyor.
Bunlardan birinin cirosu bir yıla tamamlansa A sınırının üstünde kalıyordu.

**Sınırın iki yanı birbirine benzer.** A'nın sonuncusu ile B'nin ilki
arasında çoğu zaman anlamlı bir fark yoktur. Sınıfa göre çok farklı
davranan bir kural, bu ikisine haksızlık eder.

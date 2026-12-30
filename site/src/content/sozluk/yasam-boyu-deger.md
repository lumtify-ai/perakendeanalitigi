---
terim: Yaşam boyu değer (LTV)
kisa: Bir müşterinin bundan sonra bırakacağı kazancın bugünden yapılan tahmini. Hangi süre ve hangi kazanç olduğu söylenmeden bir anlam taşımaz.
ingilizce: Customer lifetime value
esanlam:
  - LTV
  - CLV
  - CLTV
  - müşteri yaşam boyu değeri
sayfa: true
aramaBasligi: LTV nedir? Müşteri yaşam boyu değeri (CLV) nasıl hesaplanır
---

LTV (lifetime value), bir müşterinin bir şirkete bundan sonra bırakacağı
kazancın bugünden yapılan tahminidir. Türkçesi müşteri yaşam boyu
değeridir. CLV ve CLTV aynı şeyin başka kısaltmalarıdır.

## LTV nasıl hesaplanır?

En yaygın formül bir bölmedir:

LTV = müşterinin yıllık katkısı ÷ yıllık kayıp oranı

Bir örnek: bir müşteri yılda 2.000 TL katkı bırakıyor ve müşterilerin %40'ı
ertesi yıl gelmiyor olsun. LTV 2.000 ÷ 0,40, yani 5.000 TL'dir. Mantığı
şudur: her yıl %40'ı giden müşteriler ortalama iki buçuk yıl kalır.

Aynı hesap çarpma olarak da yazılır: ortalama sepet × yılda alışveriş
sayısı × kâr marjı × müşterinin kaldığı yıl.

Bu sitenin örnek zinciri [Lumoda](/veri-seti/) için formül şunu veriyor:
bir müşteri yılda ortalama 2.399 TL bırakıyor, takvim yılıyla bakınca bir
yıl gelenlerin yaklaşık %46'sı ertesi yıl gelmiyor. Formül 5.239 TL veriyor. Sonra gerçeğe bakıldı. Kaydın ilk
ayında gelen müşteriler üç yıla yakın izlendi ve kişi başı 5.518 TL
bırakmışlardı. Formülün bütün ömür dediği parayı üç yıl dolmadan geçmişler
ve hâlâ geliyorlar. Bu grup ortalamadan biraz iyi müşterilerden oluşuyor,
karşılaştırırken bunu da sayın. Hesabı [İkinci
Yıl](/crm/yasam-boyu-deger/ikinci-yil/) yazısı yapıyor.

Formülün asıl eksiği tarihtir. Paranın ne zaman geleceğini söylemez.

## Hesaptan önce üç karar

Aynı müşteriler için birbirinden çok farklı sayılar söylenebilir ve hepsi
doğru olabilir. Fark üç karardan gelir.

**Hangi para?** Kasadan geçen para müşterinin değeri değildir. Lumoda'da
bir yıl içinde ilk kez gelen müşterilerin iki yıllık hesabı şöyle:

| İki yılda, müşteri başına | TL |
|---|---:|
| Kasadan geçen | 8.104 |
| İade | −1.146 |
| Malın alış maliyeti | −2.844 |
| Katkı | 4.114 |

Müşteriye harcayacağınız parayı kasadan geçenle karşılaştırırsanız iki kat
cömert olursunuz.

**Kaç yıl?** Ne kadar uzun bakarsanız değer o kadar büyür, cevabı da o
kadar geç alırsınız. Aynı müşteriler ilk alışverişte ortalama 832 TL, ilk
yılın sonunda 2.748 TL, ikinci yılın sonunda 4.114 TL katkı bırakmıştı.

**Hangi günden sonra?** Karar verdiğiniz gün ilk alışveriş bitmiştir, o
para kasadadır. [Yaşam Boyu Değer](/crm/yasam-boyu-deger/) dizisi bu yüzden
ilk sepeti saymıyor ve sonraki bir yılın katkısına bakıyor. Bu ölçüyle
dizide sınanan yeni müşterilerin değeri ortalama 2.007 TL.

Üç kararın ayrıntısı [Bir Müşteri Kaç
Lira](/crm/yasam-boyu-deger/bir-musteri-kac-lira/) yazısında.

## Ortalama müşteri yok

LTV çoğu zaman tek bir ortalama olarak söylenir. Lumoda'da iki yıllık katkı
ortalama 4.114 TL, ama sıranın tam ortasındaki müşteri 2.227 TL bırakmış.
Müşterilerin %69'u ortalamanın altında. En değerli onda bir, toplam
katkının %42'sini getiriyor.

Ortalama bütçe için doğrudur. Karşınızdaki tek müşteri için değildir.

## Neyle karıştırılır?

**Toplam alışveriş.** İadeyi ve malın maliyetini düşmez. Çok alıp çok iade
eden müşteri toplam alışverişe göre üst sıralarda, katkıya göre aşağıda
durur.

**Geçmiş harcama.** LTV ileriye bakar. Lumoda'da bir yılını doldurmuş
müşterilere ikinci yıl için geçen yılın aynısı yazılınca kişi başı 2.810 TL
çıktı. Gerçekleşen 1.375 TL oldu, çünkü ilk yılın içinde bir daha gelmeyecek
olan ilk sepet vardı.

**Müşteri edinme maliyeti.** Bir müşteriyi kazanmak için harcanan paradır,
kısaltması CAC. LTV ile yan yana konur. Karşılaştırırken harcanan paranın
kaç yılda geri geldiğini sorun.

**Kredideki LTV.** Bankacılıkta LTV, loan to value'nun kısaltmasıdır ve
kredinin teminatın değerine oranıdır. Müşteri değeriyle ilgisi yoktur.

## Ne zaman yanıltır?

**Yanında süre ve ölçü yazmıyorsa.** "Müşterimizin LTV'si dört bin lira"
cümlesi eksiktir. Kaç yılda, kasadan geçen mi katkı mı, ilk alışveriş
içinde mi?

**Müşteriler farklı süre izlendiyse.** Üç yıl önce gelenle geçen ay gelen
karşılaştırılırsa eski müşteri değerli görünür. Yalnız daha uzun süre
izlenmiştir. Herkese aynı süreyi koyun.

**Kişi sayan oranla para tahmin edilirse.** Elde tutma oranı kaç kişinin
döndüğünü söyler, paranın ne kadarının döndüğünü söylemez. Lumoda'da ilk
yılın parası elde tutma oranıyla çarpılınca tahmin %34 fazla çıktı.

**Kartsız alışveriş değeri küçültür.** Lumoda'da ilk kez mağazadan kart
okutanların sonraki bir yılda geldiği günlerin yalnız %63'ü kayıtta
görünüyor. Kayıttan hesaplanan değer olduğundan küçük çıkar.

**Fiyatlar artıyorsa.** İki yıl önceki yüz lira ile bugünkü yüz lira aynı
değildir. Yılları toplamadan önce aynı yılın parasına çevirin.

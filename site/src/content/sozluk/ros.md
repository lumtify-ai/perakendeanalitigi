---
terim: ROS
kisa: "Rate of Sale: bir ürünün belli bir sürede ortalama satış hızı, genelde günlük ya da haftalık adet. Doğru ölçümde ürünün rafta olduğu günlere bölünür."
ingilizce: Rate of Sale
esanlam:
  - satış hızı
sayfa: true
aramaBasligi: ROS nedir? Perakendede satış hızı nasıl hesaplanır
---

ROS (rate of sale), bir ürünün belli bir sürede ortalama ne hızla
sattığıdır. Genellikle günlük ya da haftalık adet olarak söylenir: "bu
ürün bu mağazada haftada şu kadar satıyor." Türkçede satış hızı denir.

Finansta aynı kısaltma satış kârlılığı (return on sales) anlamına gelir.
Perakende planlamada ise ROS her zaman satış hızıdır.

## Nasıl hesaplanır?

En basit hâli şudur:

ROS = dönemdeki satış adedi ÷ dönemdeki gün sayısı

Bu hesap bir şeyi gözden kaçırır. Ürün dönemin bir kısmında rafta yoksa o
günlerde satış sıfırdır, ama talep sıfır değildir. Boş günleri paydada
tutmak hızı olduğundan düşük gösterir. Bu yüzden doğru payda takvim günü
değil, stoklu gündür:

ROS = dönemdeki satış adedi ÷ ürünün rafta olduğu gün sayısı

[Depodan Mağazaya](/replenishment/depodan-magazaya/kural-tabanli-yontem/)
dizisinde haftalık hız bu kuralla ölçülüyor: son yedi günün satışı, son yedi
gündeki stoklu güne bölünüyor ve yediyle çarpılıyor. Stoklu gün, bir mağaza
ve option için bedenlerinden en az birinin rafta olduğu ya da satış yaptığı
gündür.

Pencerenin uzunluğu da bir karardır. Kısa pencere hıza çabuk tepki verir
ama gürültülüdür: tek bir iyi gün hızı şişirir. Uzun pencere sakindir ama
geç kalır: ürün yavaşladığında hız bunu haftalar sonra gösterir.

## ROS nerede kullanılır?

ROS, planlamanın en çok kullanılan girdilerinden biridir:

- **Emniyet stoğu:** ROS × emniyet günü. Aynı dizide emniyet günü 14, 21 ve
  28 alınarak üç ayrı taban denendi.
- **Cover:** eldeki stok ÷ ROS. Elde kaç günlük ya da kaç haftalık mal
  kaldığını söyler.
- **Transfer:** malı alacak mağaza seçilirken, o ürünü en hızlı satan
  mağazalar öne çıkar.
- **Tekrar sipariş:** ürünün zincir genelindeki hızı, yeniden ürettirmeye
  değip değmeyeceğinin ilk işaretidir.

## Neyle karıştırılır?

**STR.** STR gelen malın yüzde kaçının satıldığını söyleyen bir orandır.
ROS ise birim zamandaki adettir. Büyük bir mağazanın ROS'u yüksek, STR'si
düşük olabilir: çok satıyordur ama ona daha da çok mal gitmiştir.

**Toplam satış.** Bir ayda aynı adedi satan iki ürün raporda aynı görünür.
Ama biri ayın tamamında rafta durup bu adede ulaştıysa, öteki ilk haftada
bitip ayın geri kalanında rafta yoksa, ikincinin hızı çok daha yüksektir.
Fark yalnız stoklu güne bakınca görünür.

**Talep.** ROS gözlenen satışın hızıdır. Raf boşken müşterinin istediği ama
alamadığı adetleri içermez. Stoklu güne bölmek bu farkı küçültür, ama
tamamen kapatmaz. Ürünün bedenlerinden biri bitmişse ürün rafta sayılır, o
bedenin talebi yine kaybolur.

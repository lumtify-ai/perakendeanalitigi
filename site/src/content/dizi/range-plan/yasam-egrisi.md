---
baslik: Yaşam Eğrisi
alan: range-plan
algoritmalar: [yasam-egrisi]
ozet: >-
  Pelin'in range planı, her ürünün satışının ömrü boyunca nasıl yükselip
  söneceğine dair bir varsayıma dayanır. Ama satıştan okunan eğri, talebin
  eğrisi değildir: rafta olmayan haftaları eksik gösterir. Dizi eğriyi
  birkaç yolla kestirir, her birinin gerçeğe ne kadar yaklaştığını ve farkın
  parayla ne ettiğini ölçer. Sonuçta bir kazanan ilan etmez; hangi ölçütün
  hangi yöntemi öne çıkardığını olduğu gibi gösterir.
demo: true
demoAciklama: >-
  Ürünün yaşam eğrisi hangi yöntemle kestirilsin? Eğri yöntemini ve sezonu
  seçin; tahmin hatasının ve katkının nasıl değiştiğini görün.
---

Bu dizi, bir ürünün satışının ömrü boyunca nasıl yükselip söndüğünü
satıştan okumaya çalışır. Önce satışın talebi neden eksik gösterdiğine
bakar: ürün rafta yokken satış düşer, talep düşmez. Sonra birkaç yöntemi
aynı ürünlerde yan yana koyup simülasyonun bildiği gerçek eğriye karşı
ölçer. Son olarak farkı tek bir kararda, indirim takviminde, paraya
çevirir; ölçütler aynı yöntemi öne çıkarmıyor, dizi bunu saklamıyor.

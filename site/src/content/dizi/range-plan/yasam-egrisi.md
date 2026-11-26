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
# GEÇİCİ: demo verisi (src/data/senaryolar/yasam-egrisi.json) henüz yok; build onsuz
# düşer. Dosyayı üreten görev bu satırı `demo: true` yapar.
demo: false
---

Bu dizi, bir ürünün yaşam eğrisinin satış verisinden nasıl kestirildiğini ve
bu kestirimin nerede yanıldığını anlatır. Önce satışın talebi neden eksik
gösterdiğine bakar: rafta olmayan haftada satış sıfıra yaklaşır, talep ise
yerinde durur. Sonra eğriyi kestirmek için yöntemleri aynı ürünlerde yan yana koyar:
satışı olduğu gibi almak, bu blogun önceki çalışmalarında da başlangıç
alınan benzer ürünleri havuzlama yöntemi ve rafta olmama yüzünden kesilen
veriyi düzelten iki yöntem. Bir de simülasyonun bildiği gerçek eğri vardır.

Gerçek eğri bir tavan işlevi görür; hiçbir şirketin eline geçmez. Dizi her
yöntemin ona ne kadar yaklaştığını, farkın range plan kararına ve paraya ne
yansıdığını ölçer. İki düzeltmenin her ölçütte aynı sırayı vermemesi ve
paradaki farkın kararın kendi değerinin yanında küçük kalması, bulguların
bir parçasıdır; dizi bunları saklamadan anlatır.

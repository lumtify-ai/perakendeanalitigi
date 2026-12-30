---
terim: Cover
kisa: Mevcut stoğun satış hızına bölünmesiyle bulunan yeterlilik süresi; kaç haftalık satışı karşılayacağını söyler.
ingilizce: Cover / Weeks of Supply
esanlam:
  - stok cover
  - stok yeterliliği
  - hafta karşılığı
  - kapsama
sayfa: true
aramaBasligi: Stok cover ne demek? Perakendede cover nasıl hesaplanır
---

Cover, eldeki stoğun bugünkü satış hızıyla kaç hafta yeteceğini söyleyen
sayıdır. Stok satış hızına bölünerek bulunur. Sekiz haftalık cover, stoğun
sekiz haftalık satışı karşılayacağı anlamına gelir. Türkçede kapsama ya da
stok yeterliliği de denir.

## Cover nasıl hesaplanır?

Cover (hafta) = eldeki stok ÷ haftalık satış

Bu sitenin örnek zinciri [Lumoda](/veri-seti/) için bir örnek. Bir
kazaktan Malatya'daki mağazada 103 adet var ve haftada 9,60 adet satılıyor.
Cover 10,7 haftadır. Aynı kazaktan Adana'daki mağazada 104 adet var ve haftada 18 adet
satılıyor. Cover 5,8 haftadır. Stok neredeyse aynı, ömrü bambaşka.

Hesaptan önce üç şeye karar verilir.

**Hangi stok?** Yalnız raftaki mi, yoldaki ve depodaki de mi? Mağaza için
karar veriliyorsa mağazanın stoğu sayılır. Ürünün bütünü için karar
veriliyorsa depodaki ve yoldaki mal da eklenir.

**Hangi hız?** Son kaç haftanın satışı? Kısa dönem oynaktır, uzun dönem
eskidir. Çoğu zaman son iki ile dört hafta alınır.

**Hangi günler?** Rafın boş olduğu gün satış yapılamaz. Hız yalnız rafta mal
olan günlerden ölçülmelidir.

## Nerede kullanılır?

**Transferde.** Malı verecek mağazayı stok adedi değil cover seçer. İki ayrı
eşik kullanılır: sahadaki söyleyişle mal 14 cover'dan 6 cover'a çekilir. 14,
verecek mağazadaki bolluğun eşiğidir. 6, alacak mağazadaki kıtlığın
tavanıdır. Arada kalan mağazalara dokunulmaz. Gerekçesi [Bu Karar Nasıl
Verilir](/transfer/blok-transfer/karar-nasil-verilir/) yazısında.

**İndirimde.** Soru şudur: elimdeki mal bu hızla, mağazadan toplanacağı güne
kadar biter mi? Cover o güne kalan haftalardan uzunsa mal bitmeyecek
demektir ve fiyat bir kademe iner. [İndirim Takvimi](/indirim/indirim-takvimi/)
dizisindeki [Kural Tabanlı
Yöntem](/indirim/indirim-takvimi/kural-tabanli-yontem/) yazısı bu kuralı
kuruyor. Orada hesaba raftaki, yoldaki, depodaki ve tedarikçiden gelecek
malın hepsi giriyor, hız da son iki haftadan ölçülüyor.

**Depodan mağazaya sevkiyatta.** Depodaki mal herkese yetmediğinde sıra
gerekir. Bir kural, mal gittikten sonra bile cover'ı en kısa kalacak
mağazaya önce verir. Lumoda'da bu kural, ihtiyacı en büyük olana önce
vermekle ve eşit bölmekle yarıştırıldı. Rafta mal bulunma oranında üçü arasındaki
fark yarım puanın altında kaldı. Depo bilerek kıt bırakıldığında da bir
puanı geçmedi. Ölçüm [On Adet, On
Mağaza](/replenishment/depodan-magazaya/koli-mi-acik-mi/) yazısında.

**Alım planında.** Dönem sonunda ne kadar stok kalması gerektiği çoğu zaman
cover ile söylenir: "ay sonunda sekiz haftalık satış kadar stok kalsın." Bu
hedef [OTB](/sozluk/otb/) hesabının girdisidir.

## Neyle karıştırılır?

**STR.** Cover bugünden ileriye bakar: bu stok kaç hafta gider?
[STR](/sozluk/str/) geçmişten bugüne bakar: gönderdiğimin ne kadarı
satıldı? Malatya'daki mağazaya o kazaktan 154 adet gönderilmiş, 51'i
satılmıştı: %33,1.

**Stok devir hızı.** [Stok devir hızı](/sozluk/stok-devir-hizi/) geçmiş bir
dönemin özetidir ve çoğu zaman şirketin bütünü için söylenir. İkisi aynı
bölmenin iki yüzüdür: yılda dört kez dönen stok, kabaca 13 haftalık cover
demektir.

**Güvenlik stoğu.** [Güvenlik stoğu](/sozluk/safety-stock/) tampon olarak
tutulan adettir. Cover bir süredir.

## Ne zaman yanıltır?

**Bedeni kırılmış üründe cover büyür.** Aranan bedenler bitince satış düşer,
satış düşünce cover uzar. Lumoda'daki örnekte İstanbul'daki bir mağazanın
rafında aynı kazaktan 21 adet kalmış, S ve M bedenleri bitmişti. Yalnız
cover'a bakan biri bu mağazayı stok fazlası sanabilir. Oysa mağaza, rafında
bu kazak varken haftada 33,60 adet satıyordu; o hızla 21 kazak bir hafta bile gitmez.
Cover'ı [kırıklıkla](/sozluk/kiriklik/) birlikte okuyun.

**Satış sıfırsa bölme yapılamaz.** Hiç satmayan ama rafta duran üründe cover
sonsuzdur. Hesabı yazarken bu durumu ayrıca ele alın.

**Geçmişin hızı geleceğin hızı değildir.** Sezonun sonuna doğru talep erir,
kampanya haftasında şişer. Son iki haftanın hızıyla hesaplanan cover,
önümüzdeki haftaların böyle geçeceğini varsayar.

**Toplam cover mağazayı gizler.** Zincirin toplamında yeterli görünen stok,
bir mağazada fazla, ötekinde eksik olabilir. Malatya ile Adana örneği bunu
gösteriyor.

**Eşikleri yükseltmek temkinli olmak değildir.** Lumoda'da iki eşik takımı
aynı stokla denendi. 18'den verip 14'e alan plan, 14'ten verip 6'ya alan
plandan biraz daha fazla mal taşıdı ve kâğıtta %2,3 daha çok kazandırdı.
Ama rafı boş bulacak müşterinin daha azını kurtardı. 14 haftalık malı olan
mağazanın zaten bir eksiği yoktu.

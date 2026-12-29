---
baslik: İade Kolileme
alan: depo-lojistik
ozet: >-
  Müşteriden dönen ürün önce bir koliye, oradan yeniden rafına gider.
  Lumoda'da koliler dolu, onları taşıyan araba ise neredeyse boştur. Dizi aynı
  iadelerin daha az saatle yerine dönmesi için neyin değişmesi gerektiğini
  sorar: araba mı, koli mi, yoksa ürünleri ayırmanın yolu mu?
algoritmalar: [iade-kolileme]
demo: true
demoAciklama: >-
  İade ürünler masada mı ayrılsın, rafta mı aransın? Ayırmanın ve aramanın ek
  süresini, koli boyunu seçin; hangi yolun kaç saat tuttuğunu görün.
---

Müşteriden dönen bir ürün hangi koliye girmeli, o koli rafa nasıl gitmeli?
Deniz'in deposunda iade masasındaki kişi ürünü ayıklar ve önündeki tek açık
koliye koyar. Dolan koli rezerve, yani yedek malın durduğu yere kaldırılır.
Sonra raflara dağıtılır: koli arabaya konur, içindeki her ürün kendi gözüne, yani
raftaki yerine bırakılır, araba sıradaki koli için geri döner. Deniz kolilerin
iyi dolduğunu söylüyor. Pars ise arabaya bakıyor: birkaç koli birden taşıyabilen
arabada neden hep tek koli var?

Dizi önce bir iadenin dönüş yolunu parçalarına ayırır: ayıklamak, koliyi
kapamak, yürümek. Sonra değişiklikleri birer birer dener: arabayı doldurmak,
koliyi büyütmek, rezerve uğramadan doğrudan rafa gitmek, bir de
karışık dolan kolinin uzattığı yolu kısaltmak. Karışık koliyle uğraşmanın iki
yolu vardır. Masada ayıran kişi her ürünü birkaç açık koliden doğru olanına
koyar. Rafta arayan kişi arabadaki bütün kolileri açar ve uğradığı rafın
ürünlerini hepsinde arar. İkisi de yürüyüşü kısaltır, ikisi de her ürüne biraz
süre ekler. Lumoda'nın verisi bu sürenin kaç saniye olduğunu söylemez; dizi bu
yüzden bu iki düzenin kaç saniyeye kadar işe yaradığını hesaplar.

[Depo Toplama](/depo-lojistik/depo-toplama/) ve
[Depo Yerleşimi](/depo-lojistik/depo-yerlesimi/) dizileri siparişin depodan
çıkışını anlatır; bu dizi ürünün depoya dönüşünü. Son yazı, bir deponun bu
değişiklikleri hangi sırayla denemesi gerektiğini sorar.

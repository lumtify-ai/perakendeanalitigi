---
terim: Müşteri terki (churn)
kisa: Müşterinin bir daha gelmemek üzere bırakması. Perakendede kimse bunu haber vermez; ancak sessizliğinden tahmin edilir.
ingilizce: Customer churn
esanlam:
  - churn
  - müşteri kaybı
  - churn oranı
  - churn rate
sayfa: true
aramaBasligi: Churn nedir? Müşteri terki ve churn oranı nasıl hesaplanır
---

Churn, müşterinin bir şirketten alışverişi bırakmasıdır. Türkçesi müşteri
terki ya da müşteri kaybıdır. Churn oranı, belli bir dönemde bırakan
müşterilerin payıdır.

## Churn oranı nasıl hesaplanır?

Churn oranı = dönem içinde bırakan müşteri ÷ dönem başındaki müşteri

Bir örnek: yıl başında 1.000 abonesi olan bir hizmet yıl içinde bunların
150'sini kaybetmiş olsun. Yıllık churn oranı %15'tir. Kalan %85'e elde tutma
oranı denir.

Oranın yanına dönemi yazın. Aylık %2 küçük görünür, ama yılda kabaca her beş
müşteriden birinin gitmesi demektir.

## Perakendede "bıraktı" ne demek?

Telefon hattında ya da abonelikte müşteri sözleşmesini kapatır, gittiği gün
bellidir. Mağazada böyle bir gün yoktur. Müşteri haber vermez, gelmez olur. Bu yüzden
formüldeki "bırakan müşteri" perakendede sayılmaz, tanımlanır.

Ölçülebilen şey müşterinin gelmediğidir. [Müşteri Terk
Tahmini](/crm/musteri-terk/) dizisi bunu şöyle tanımlıyor. Bir karar günü
seçilir. O günden önceki bir yılda en az bir kez gelmiş müşteriler alınır.
Sonraki bir yılda bir kez bile alışveriş yapmayan müşteri "gelmedi" sayılır.

Bu sitenin örnek zinciri [Lumoda](/veri-seti/) için sonuç şöyle: karar
gününden önceki yılda 971 bin müşteri alışveriş yapmış, sonraki yıl bunların
%43'ü gelmemiş. Gelmeyenlerin %48'i o yıl zaten tek bir kez uğramıştı.

## "Altı aydır gelmeyen gitmiştir" kuralı

En yaygın kural bir gün sayısıdır: 180 gündür gelmeyen herkes gitmiş
sayılır. Lumoda'da bu kural 298 bin müşteriyi etiketliyor. Bunların %30'u
sonraki yıl kendiliğinden gelmiş. Kural, gelmeyecek olanların da ancak
yarısını yakalıyor.

Eşiği oynatmak işi çözmüyor. 60 güne inince gelmeyeceklerin %82'si
yakalanıyor, ama etiket 625 bin müşteriye yapışıyor ve bunların %45'i
sonradan geliyor.

Sorun herkese aynı eşiği koymaktır. Aşağıdaki tablo, sonraki yıl yeniden
gelen müşterilerin payını gösteriyor.

| Ne zamandır yok | Geçen yıl bir kez gelmiş | Geçen yıl on kez ve üstü gelmiş |
|---|---:|---:|
| Bir aydan az | %68 | %93 |
| Altı aydır | %41 | %4 |

Altı aydır gelmeyen iki müşteri aynı şeyi söylemiyor. Yılda bir gelen için
altı ay olağan bir aradır. Sık gelen biri altı aydır yoksa büyük olasılıkla
gitmiştir. Doğru soru "kaç gündür gelmiyor" değil, "bu müşteri için bu süre
uzun mu" sorusudur. Tablonun tamamı [Kim Gitti
Sayılır](/crm/musteri-terk/kim-gitti-sayilir/) yazısında.

## Neyle karıştırılır?

**Gelmedi ile bıraktı.** Kayıttan yalnız müşterinin gelmediği okunur.
Lumoda sentetik bir zincir olduğu için kimin gerçekten bıraktığı ayrıca
yazılı. Gelmeyenlerin %16'sı hiç bırakmamış. Ya o yıl alışveriş yapmamış ya
da yapmış, kartını okutmamış.

**Elde tutma oranı.** %100'den churn oranı çıkarılınca kalan paydır. İkisi de
dönemin ve müşterinin nasıl tanımlandığına bağlıdır. Lumoda'nın elde tutma oranı bir
tanımla %66, takvim yılından takvim yılına bakınca %54 çıkıyor. İkisi de
doğru ölçülmüş.

**Müşteri kaybı ile ciro kaybı.** Lumoda'da gelmeyenler müşterilerin
%43'üydü, ama kartıyla tanınan müşterilerin geçen yıl harcadığı paranın
%30'unu bırakmışlardı. Gelmeyenler kalabalık, ama ortalamadan az harcayan
bir kalabalık.

**Churn analizi.** Kimin bırakacağını önceden kestirme işidir. Churn oranı
olmuş olanı sayar, analiz olacak olanı tahmin eder. Yöntemlerin
karşılaştırması [Gitme
Olasılığı](/crm/musteri-terk/gitme-olasiligi/) yazısında.

## Ne zaman yanıltır?

**Kartsız alışveriş terk gibi görünür.** Lumoda'nın mağaza fişlerinin
%42'sinde müşteri numarası yok, çünkü kasada kart okutulmamış. Gelmedi
denen müşteri gelmiş, yalnız görülmemiş olabilir.

**Aynı kişinin iki kaydı olabilir.** Telefonunu değiştirir, yeni kart alır.
Eski kayıt susar, yenisi başlar. Bir müşteri kaybedilmiş, bir müşteri
kazanılmış gibi görünür.

**Mevsim.** Yalnız kışın mont alan müşteriye yazın "gitti" demek kolaydır.
Bir yıldan kısa bakılan her ölçüde bu tuzak vardır.

**İsabetli liste, değerli liste değildir.** Lumoda'da en uzun süredir
gelmeyen elli bin müşterinin %80'i sonraki yıl gerçekten gelmedi. Ama bu
listedeki gelmeyenlerin geçen yıl bıraktığı para 53,8 milyon TL'ydi.
Rastgele elli bin müşteri seçilseydi gelmeyenlerin parası 60,6 milyon TL
olurdu. En uzun süredir gelmeyenler çoğunlukla zaten pek gelmeyenlerdi. Ayrıntısı [Kimi
Aramalı](/crm/musteri-terk/kimi-aramali/) yazısında.

**Geri gelenlerin hepsini kampanya getirmez.** Bir kısmı zaten gelecekti.
[Kontrol grubu](/sozluk/kontrol-grubu/) olmadan kampanyanın payı bilinmez.

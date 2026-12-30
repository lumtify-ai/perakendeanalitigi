---
terim: Aktarma
kisa: Stok tutmayan dağıtım noktası. Mal ana depodan gece gelir, sabah bölgedeki mağazalara dağıtılır; rafa hiç girmez.
ingilizce: cross-dock
esanlam:
  - aktarma merkezi
  - çapraz sevkiyat
  - cross-dock
  - cross docking
sayfa: true
aramaBasligi: Cross dock nedir? Aktarma merkezi ve çapraz sevkiyat
---

Cross dock, malın bir tesiste rafa girmeden, gelen araçtan giden araca
geçirilmesidir. Türkçede aktarma, aktarma merkezi ya da çapraz sevkiyat
denir. Tesis stok tutmaz. Mal orada kısa bir süre durur ve yoluna devam
eder.

## Cross dock nasıl çalışır?

Perakendedeki en yaygın hâli şöyledir. Ana depo, bir bölgedeki mağazaların
malını hazırlar ve büyük bir araçla aktarma merkezine gönderir. Mal gece
gelir. Sabah küçük araçlara bölünür ve bölgedeki mağazalara dağıtılır.

Mağazaya ne gideceğine ana depo karar verir, aktarma yalnız dağıtır. Ana
depodan aktarmaya olan taşımaya [ana hat](/sozluk/#ana-hat) denir.

Aynı ad, tedarikçiden gelen malın depoda rafa konmadan doğrudan mağaza
araçlarına ayrılması için de kullanılır.

## Depodan farkı

Fark stoktur. Depoda ürün rafta bekler ve mağazanın malı o raftan toplanır.
Aktarmada bekleyen mal yoktur. Bu yüzden daha küçük bir yer ve daha az kişi
yeter.

Bu sitenin örnek zinciri [Lumoda](/veri-seti/) için düşünülen aday
tesislerden ikisi farkı gösteriyor:

| Tesis | Sabit gider, yılda milyon TL | Açılış, milyon TL | Elden geçirme, palet başına TL |
|---|---:|---:|---:|
| Ankara, depo | 10,0 | 8,5 | 400 |
| İzmir, aktarma | 4,2 | 2,8 | 150 |

Aktarma üç bedelde de ucuz. Karşılığında bağımsız değildir: ana depodan
araç gelmezse dağıtacak malı da olmaz. Kalemlerin ayrıntısı [Bir Ağın
Maliyeti](/depo-lojistik/ag-tasarimi/bir-agin-maliyeti/) yazısında.

## Ne kazandırır, neye mal olur?

Kazancı kısalan yoldur. Mağazaya giden son araç artık uzaktaki ana depodan
değil, yakındaki tesisten çıkar. Karşısına dört kalem gelir: ana hat, malın
tesiste elden geçmesi, tesisin sabit gideri ve açılış bedeli.

Lumoda'da İzmir'e bir aktarma konuyor ve her mağaza, malı en erken
ulaştıran tesise bağlanıyor. Mağazaya giden son yolun yıllık parası 38,98
milyon TL'den 35,56 milyon TL'ye iniyor. Ana depodan İzmir'e giden
tırlar ise yılda 3,89 milyon TL tutuyor. Kısalan yoldan kazanılan para
tırlara yetmiyor. Üstüne elden geçirme ve tesisin kendi gideri biniyor.
Sonuçta yıllık fatura 5,4 milyon TL büyüyor. Her şehir malını en ucuza
götüren tesise bağlandığında da 5,0 milyon TL büyüyor.

Bu karşılaştırmanın tabanı tesissiz ağdır, ama düzeltilmiş hâli: hangi
malın kamyonla, hangisinin [parsiyelle](/sozluk/parsiyel/) gideceği önce
düzeltilmiş. Hesap [İkinci Tesis
Nereye?](/depo-lojistik/ag-tasarimi/ikinci-tesis-nereye/) yazısında; orada
denenen sekiz ağın sekizinde de fatura büyüyor.

Aktarmanın öbür getirisi hızdır. Aynı yazıda Ankara'ya konan bir aktarma,
mağazalar en hızlı tesise bağlandığında, satılanın yerine giden malı
mağazaya ortalama 0,31 gün erken ulaştırıyor ve yılda 9,0 milyon TL fazla
ödetiyor. Ankara'ya depo açmak da 0,31 gün kazandırıyor, ama 17,7 milyon TL
fazla ödetiyor. Ankara'daki aktarma veri setinde yok, yazının kendi
varsayımı.

## Neyle karıştırılır?

**Depo, dağıtım merkezi.** Stok tutar. Mağazanın isteği oradaki raftan
karşılanır.

**Parsiyel.** Parsiyelde malı bir nakliye firması, başka şirketlerin yüküyle
birlikte kendi ağında taşır. Aktarma zincirin kendi ağında açtığı bir
tesistir.

**Kargo aktarma merkezi.** Kargo takibinde görülen aktarma merkezi de aynı
işi yapar: paket orada depolanmaz, yön değiştirir.

**Mağazalar arası transfer.** Transfer, bir mağazadaki malın başka bir
mağazaya gönderilmesidir. Aktarma ise depodan mağazaya giden malın yolu
üstündeki bir duraktır.

## Ne zaman yanıltır?

**Kısalan yol tek kalemdir.** Yolun kısalması kendiliğinden kazanç demek
değildir. Öbür dört kalemi ödemeye yetip yetmediğine bakılır.

**Ana hat dolu araçla hesaplanırsa.** Az mal geçen haftada da araç yola
çıkar ve seferin tamamı ödenir. Lumoda'da ana depodan Ankara'ya bir tır
seferi 24.938 TL.

**Kaç mağazanın bağlanacağı sonucu değiştirir.** Tesise az mağaza
bağlarsanız sabit gideri az palet taşır. Çok mağaza bağlarsanız ana hat
büyür. Lumoda'da Ankara aktarmasının fazladan bedeli, mağazalar en hızlı
tesise bağlanınca 9,0 milyon TL, en ucuz tesise bağlanınca 5,2 milyon TL.

**Kazanılan gün varsayıma bağlıdır.** Lumoda'nın İzmir aktarması hiç gün
kazandırmıyor. Nedeni veri setinin teslim günü kuralı: İzmir ana depodan
iki gün sayılıyor ve aktarma bunu değiştirmiyor. Aracınız oraya bir gecede
varıyorsa sonuç başka olabilir. Günü kendi sevkiyat sürenizle ölçün.

**Stok yoksa tampon da yoktur.** Aktarmadaki mal o günün malıdır. Ana depoda
ya da yolda bir aksama olursa mağazaya gidecek mal olmaz.

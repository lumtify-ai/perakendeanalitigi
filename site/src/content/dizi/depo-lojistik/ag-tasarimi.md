---
baslik: Ağ Tasarımı
alan: depo-lojistik
ozet: >-
  Lumoda'nın bütün mağazalarına mal Gebze'deki tek depodan gider. Dizi, yanına
  ikinci bir tesis açmaya değip değmeyeceğini sorar: böyle bir ağ kaça mal olur,
  malı kaç gün erken ulaştırır, erken varan mal ne kadar satış getirir?
algoritmalar: [ag-tasarimi]
demo: true
demoAciklama: >-
  Gebze'nin yanına ikinci bir tesis açmaya değer mi? Ağı, taşıma kuralını ve
  mağazaların bağlanacağı tesisi seçin; yıllık faturayı ve teslim süresini
  görün.
---

Lumoda Gebze'deki deposunun yanına ikinci bir tesis açmalı mı? Levent uzak
şehirlere giden kamyonların faturasına bakıyor ve Ankara'da bir depo istiyor.
Deniz stoğu iki depoya bölmek istemiyor: aranan ürün hep öbür depoda kalır
diyor. Pars ikisine de aynı soruyu soruyor: bugünkü depoyla yapılabilecek en iyi
işi yaptık mı?

Dizi bu tartışmayla açılır, sonra bir ağın maliyetini kalemlerine ayırır:
mağazaya taşıma, Gebze'den yeni tesise uzanan [ana hat](/sozluk/#ana-hat), malın
tesiste bir kez daha elden geçmesi, tesisin kendi gideri ve açılış bedeli. İkinci
tesis stok tutan bir depo olabilir; stok tutmayan, gece gelen malı sabah dağıtan
bir [aktarma](/sozluk/#aktarma) da olabilir.

Tesis açmadan önce bugünkü ağa bakılır: hangi mal Lumoda'nın kendi kamyonuyla,
hangisi [parsiyel](/sozluk/#parsiyel) firmayla, yani malı başka şirketlerin
yüküyle aynı araçta taşıyan nakliyeciyle gitmeli? Ardından İzmir, Ankara ve Adana
birer birer denenir; mağazalar önce malı en erken ulaştıran, sonra en ucuza
ulaştıran tesise bağlanır. Son yazı hızı paraya çevirir: malın bir gün erken
varması kaça gelir, karşılığında ne kadar satış getirir?

En büyük kazanç tesissiz geldi. Her seferden önce kamyonun ve parsiyelin
fiyatına bakıp ucuzunu seçmek yıllık faturayı 16,7 milyon TL azaltıyor. İki koşulu
var: parsiyel firma malı söz verdiği gün getirecek, tarifesi de bugünkü gibi
kalacak. Ayrıca boşalan kamyonların gideri de gerçekten kısılmalı. İkinci tesisin rakibi
bugünkü ağ değil, kuralı böyle düzeltilmiş ağ. Denenen sekiz ikinci tesis
kurulumunun sekizinin de faturası onunkinden büyük.

Veri setinin gün kuralıyla İzmir'de açılan tesis malı daha erken ulaştırmıyor,
hesabı orada kapanıyor. Ankara ve Adana biraz erken ulaştırıyor. Bunun satışını üç
ayrı ölçümle aradık. Sonucu görmeden planladığımız ölçümde bu ağlar düzeltilmiş
ağla berabere, yani farkı ayırt edemedik. Sonradan eklediğimiz iki ölçümde pahalı.
Üçünün hiçbirinde daha ucuz çıkan bir tesis yok. Dizinin önerisi bu yüzden bir
sıra: önce kural, sonra gerekirse tesis.

[Rota Optimizasyonu](/depo-lojistik/rota-optimizasyonu/) dizisi kamyonların
yolunu tek depodan çizer; bu dizi yolun nereden başlaması gerektiğini sorar.

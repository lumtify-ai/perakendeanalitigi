---
baslik: Ağ Tasarımı
alan: depo-lojistik
ozet: >-
  Lumoda'nın bütün mağazalarına mal Gebze'deki tek depodan gider. Dizi, yanına
  ikinci bir tesis açmaya değip değmeyeceğini sorar: böyle bir ağ kaça mal olur,
  malı kaç gün erken ulaştırır, erken varan mal ne kadar satış getirir?
algoritmalar: [ag-tasarimi]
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

[Rota Optimizasyonu](/depo-lojistik/rota-optimizasyonu/) dizisi kamyonların
yolunu tek depodan çizer; bu dizi yolun nereden başlaması gerektiğini sorar.

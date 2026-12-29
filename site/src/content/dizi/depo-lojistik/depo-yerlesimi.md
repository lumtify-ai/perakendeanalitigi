---
baslik: Depo Yerleşimi
alan: depo-lojistik
ozet: >-
  Lumoda'nın deposunda ürünler raflara kategori sırasıyla dizilir; hangisinin
  daha çok istendiğine bakılmaz. Deniz çok istenen ürünleri sevk alanının yanına
  almak istiyor. Dizi hangi ürünün hangi gözde durması gerektiğini, cevabın
  siparişlerin nasıl toplandığına göre değişip değişmediğini ve ürünü taşımanın
  kazandırdığı saate değip değmediğini sorar.
algoritmalar: [depo-yerlesim]
demo: true
demoAciklama: >-
  Çok istenen ürün sevk alanının yanına alınırsa ne kazanılır? Toplama yöntemini
  ve ürünlerin yerini seçin; toplama süresini ve geç kalan siparişleri görün.
---

Hangi ürün depoda nerede durmalı? Lumoda'nın bugünkü cevabı kısa: ürünler her
sezon başında kategori ve ürün kodu sırasıyla raflara dizilir. Çok istenen bir
tişörtün gözü, yani raftaki yeri, bu yüzden rafın en üst katına ya da sevk
alanının uzağına düşebilir. Sevk alanı, malın depodan çıktığı yer. Tişört her
istendiğinde toplayıcı, yani siparişi raflardan alan kişi, o göze gider ve sevk
alanına döner. Deniz çok istenen ürünleri sevk alanının yanına almak istiyor.
Pars önce siparişlerin nasıl toplandığını soruyor. Tek bir siparişle yola çıkan
toplayıcı için iyi olan göz, arabasına yirmi siparişi birden alan toplayıcı için
de iyi mi?

Dizi önce bir gözün kaça mal olduğunu hesaplar: oraya yürümek ne kadar sürer, o
yükseklikte ürünü bulmak ne kadar? Sonra yerleşimleri birer birer dener: çok
istenen ürünü yakına koymak, hem yakına hem alçağa koymak, yalnız taşımaya değen
ürünü taşımak, sezon içinde de taşımak, birlikte istenen ürünleri yan yana koymak.
Her yerleşim iki toplama yöntemiyle ayrı ayrı ölçülür. Ürünü bir gözden öbürüne
taşımak da zaman alır; bu saat kazançtan düşülür. Koşul
[Depo Toplama](/depo-lojistik/depo-toplama/) dizisindekiyle aynıdır: Lumoda'nın
bugünkü yerleşiminden daha çok iş geciktiren bir yerleşim kazanmış sayılmaz. Son
yazı, bir deponun önce toplama yöntemini mi yoksa yerleşimini mi düzeltmesi
gerektiğini sorar.

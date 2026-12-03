---
terim: Safety stock
kisa: Emniyet stoğu; satış hızlandığında ya da mal geciktiğinde rafı boş bırakmamak için tutulan ek stok. Öngörüye tampon olarak eklenir ya da hedefin tabanı olarak kurulur.
esanlam:
  - emniyet stoğu
  - güvenlik stoku
sayfa: true
aramaBasligi: Emniyet stoğu (safety stock) nedir, nasıl hesaplanır?
---

Emniyet stoğu (safety stock), satışın beklenenden hızlı gittiği ya da malın
geç geldiği günler için tutulan ek stoktur. Amacı, tahmin yanıldığında da
rafın boş kalmamasıdır. Sahada güvenlik stoku da denir.

## Nasıl hesaplanır?

Sahada üç yol kullanılır ve üçünün de savunucusu vardır.

**Sabit adet.** Her mağaza ve ürün için bir taban: "bu üründen rafta en az
şu kadar dursun." En basit ve en kolay anlaşılan yol budur.

**Satış hızına göre.** Günlük satış hızı (ROS) × emniyet günü. Hızlı satan
üründe emniyet stoğu yükselir, satmayan üründe yükselmez.

**İstatistiksel.** Talebin oynaklığından türetilir:

emniyet stoğu = Z × σ × √süre

Z istenen hizmet düzeyinden gelir, yüzde 95 için 1,65'tir. σ haftalık
satışın standart sapmasıdır. Süre, bir sonraki malın gelmesine kadar geçen
süredir ve σ ile aynı birimde yazılır. Excel'de Z değerini `NORM.S.TERS(0,95)`
verir, σ'yı `STDSAPMA.S`. Ders kitaplarının cevabı budur.

## Tampon mu, taban mı?

Hesaplanan sayı iki şekilde kullanılır ve fark büyüktür.

- **Tampon:** hedef = öngörü + emniyet stoğu. Her ürüne öngörünün üstünde
  ek mal gider.
- **Taban:** hedef = max(öngörü, emniyet stoğu). Öngörü yeterince büyükse
  emniyet stoğu hiç devreye girmez.

[Depodan Mağazaya](/replenishment/depodan-magazaya/kural-tabanli-yontem/)
dizisi onu taban olarak kullanıyor. Orada sezonun ilk 17 pazartesisinde,
satıştaki çiftlerin ortalama %42,7'sinde emniyet stoğu öngörüden büyük
çıkıyor ve hedefi o belirliyor. Yani kararların beşte ikisinden fazlasında
sözü öngörü değil taban söylüyor. Emniyet stoğu küçük bir ayar sanılır.
Aslında replenishment'ın en büyük kaldıraçlarından biridir.

## Neyle karıştırılır?

**Hedef stok.** Emniyet stoğu hedefin bir parçasıdır, hedefin kendisi
değildir. Hedef, önümüzdeki dönemin satış beklentisiyle birlikte kurulur.

**Minimum sergileme.** Rafın dolu görünmesi için konan adettir. Sabit adet
yöntemine benzer ama amacı farklıdır. Emniyet stoğu satışı kaçırmamak için
tutulur, minimum sergileme ürünü göstermek için.

**Depo stoğu.** Depoda bekleyen mal da bir tampondur, ama bütün zincir
içindir ve henüz hiçbir mağazaya ait değildir. Emniyet stoğu ise her mağaza
ve ürün için ayrı hesaplanır ve rafta durur.

## Moda perakendesinde neden zor?

Ders kitabındaki formül, talebin her hafta aynı dağılımdan geldiğini
varsayar. Sezonluk üründe öyle değildir. Ürün yaşam eğrisinde ilerler,
yeni bir ürünün σ'sını ölçecek geçmiş de çoğu zaman yoktur.

İkinci tuzak boş raftır. Ürün rafta yokken satış sıfır görünür ve ölçülen
hız gerçek talepten düşük çıkar. Hız bu yüzden takvim gününe değil, ürünün
rafta olduğu güne bölünerek ölçülmelidir. Yoksa emniyet stoğu en çok
gereken üründe en düşük çıkar.

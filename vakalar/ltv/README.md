# Yaşam boyu değer

Yeni müşteri kaç lira eder, bunu ne zaman biliriz ("Yaşam Boyu Değer" dizisi)? Vaka, Lumoda'ya ilk kez gelen müşterinin ilk sepetinden sonraki bir yılda
bırakacağı katkıyı tahmin eder ve her hafta yeni gelenlerin beşte birini seçen listeleri karşılaştırır. Yalnız yayımlanan CRM tabloları kullanılır; `veri/` değişmez.

**Tanımlar** (`veri.py`). Katkı = net satış − adet × alış fiyatı, iade düşülmüş. **Kalan değer** = ilk alışverişten sonraki 1.–364. günün katkısı. İlk sepet kalan değerin
içinde değildir, iadesi içindedir (eksi; raporun duyarlılık satırı onsuz sonucu verir): karar verildiğinde o para kasadadır; hedefte bırakılırsa büyük sepet, kendi kendini tahmin ettiği için iyi görünür (raporun YANILGI bölümü).

**Kollar** (`yontemler.py`). Taban `sepet` (ilk sepetin tutarı), manşet `tablo` (fiyat segmenti × indirim, altı hücrenin öğrenme dönemindeki ortalaması), ucuz çözüm
`pahali` (sepetteki en pahalı parça), `agac` (artırmalı ağaçlar), `premium` (önce premium sepet, sonra tutar). Eşitlikte tutar belirler. `gizli` ve `bilen` hakemdir, yöntem değildir. Seçim her haftanın kendi içindedir. Öğrenme ve ölçüm
pencereleri `sabitler.py`'de; öğrenme sonuçları ölçümdeki ilk müşteriden önce kapanır.

**İkinci yıl.** Klasik model (`pareto.py`, Müşteri Terk vakasından) ziyaret beklentisi × ziyaret başına katkıdır; yanında ilk yılı aynen taşımak ve elde tutma payıyla çarpmak var.

**Dürüstlük.** Aynı müşterilerle bir ön ölçüm yapıldı, manşet onu gördükten sonra seçildi. `pahali`, haftalık seçim, 7 ve 60 gün, `gizli` ön ölçümde yoktu. İlk ayda gelenlerin üç
yıla yakın izlenmesi (`uc_yil`) ilk koşudan sonra; `premium` kolu, ilk sepetsiz ilk yıl × elde tutma (`oran_sepetsiz`), elde tutmanın takvim yılı tanımı, iade duyarlılığı ve
haftayı küme sayan yarı aralıklar bağımsız incelemeden sonra eklendi. 2. ve 3. çeyrek ölçüm penceresinin kendisidir; yeni kanıt yalnız 1. çeyrektir (Nisan–Haziran gelenleri).
Liste pazartesi kurulur ama kalan değer müşterinin ertesi gününden sayılır: toplamın yaklaşık %1'i karardan önce gelir, bütün kollarda aynıdır.

**Sınırlar.** Veride reklam gideri ve hoş geldin hediyesi yok: liste kime ulaştığını ölçer, hediyenin ne değiştirdiğini ölçmez. Bedel tablosundaki tutarlar varsayımdır.
Üreteçte müşterinin değeri gizli tipinden gelir, ilk sepet o tipin iziyle dolar; premium işaretinin gücü başka bir zincirde farklı olabilir. Kartsız alışveriş görünmez.

**Hakem.** Gizli kaydı Müşteri Terk vakası çıkarır (`musteri_terk.hakem_uret`). `hakem.dogrula`, kimlikli fişlerin yayımlananla birebir olduğunu denetler; tutmazsa analiz durur.

## Kurulum ve koşu

Python 3.12. Windows, vaka dizininden (`vakalar/ltv`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.4 pandas==2.3.3 duckdb==1.5.6 pyarrow==26.0.0 scipy==1.18.1 scikit-learn==1.7.2
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install -e ".[dev]"

.venv/Scripts/python -m ltv.analiz                               # cikti/analiz.json (~3 dk, ~8 GB bellek; hakem kaydı gerekir)
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py     # yazılardaki her sayı raporda mı
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py        # sitenin demo dosyası
.venv/Scripts/python -m pytest                                   # küçük örnekler, ~5 dk
```

Veri başka yerdeyse `PERAKENDE_CRM` (v4_crm/parquet), `PERAKENDE_V4_PARQUET` (v4/parquet) ve `PERAKENDE_HAKEM` (Müşteri Terk'in `cikti/hakem` klasörü) ortam değişkenleriyle gösterilir.

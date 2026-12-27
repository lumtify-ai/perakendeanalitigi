# Açma-kapama transferi

Sezon ortasında açılan mağazanın malını kim vermeli, kapanan mağazanın malı nereye gitmeli ("Açma-Kapama Transferi"
dizisi)? Vaka v4 üretecinin simülatörünü (`perakende_veri.v4`) bir kapıdan kullanır; üreteç ve öteki vakalar değiştirilmez.

**Karşılaştırma.** Her koşuda yalnız bir mağazanın açılış ya da kapanış kararı değişir. Müşteri akışı aynıdır; Lumoda'nın RPT,
markdown ve elle transfer kararları taban koşudan kaydedilip yeniden oynatılır, yani sezonluk mal ve indirimler birebir aynıdır.
Kararlar yalnız o gün bilinen açık alanları okur (`tests/test_sizinti.py`). Beş talep yolu; sayılar medyandır, bütün zincirde ölçülür.

| kol | ne |
|---|---|
| Lumoda | açılışta yalnız depoda ne varsa; kapanışta replenishment sürer, kalan mal depoya |
| `benzer_depo` | ihtiyaç benzer mağazadan, mal yalnız depodan |
| `rezerv` | açılış kararından itibaren yeni mağazanın 56 günlük payı depoda ayrılır (`benzer_depo` 28 günlük gönderir, yani iki şey birden değişir) |
| `kural` | önce depo, kalanı derin mağazalar; 56 günlük ihtiyaç, en az 50 adet |
| `sezonluk_kural` | aynı kural, 56 gün yerine sezon sonu |
| `degerli_kural` | her adede beklenen satış değeri, sıralamayla |
| `sinirli_deger`, `sinirli_56` | aynısı; yeni mağaza zincirin ortanca mağazasından daha dolu açılamaz (depodan 28 ya da 56 günlük) |
| `opt` | aynı değerler, tamsayılı program (HiGHS) |
| `kes` / `azalt` | karardan sonra hiç gönderme / kapanışa kadar satılacak kadar gönder |
| `dagit`, `azalt_dagit` | sezonluk mal kuralla mağazalara, tekleme outlet'e, kalanı depoya |
| `azalt_degerli`, `azalt_opt` | adet değeriyle: sıralama / tamsayılı program |

**Ölçü.** Açılışta net = Δ sezonluk ciro − Δ taşıma; her sezon satılan ürünlerin kârı ayrı satırdır, çünkü siparişi kayan birkaç
option bütün zincire gürültü yayar. Kapanışta net = Δ sezonluk ciro + Δ o ürünlerin kârı − Δ taşıma, çünkü karar doğrudan onlar
üzerinedir. Rapor iki ölçüyü de her kol için basar. Açılışta dışarıda kalan kâr yalnız gürültü değildir: mağazadan mal alan
kolların çoğunda beş yolun beşinde azalır, bu yüzden TOPLAM tablosu ikisini yan yana verir. `sezonluk_kural`, `degerli_kural`, `azalt_degerli` ve `sinirli_deger` ilk
sonuçlar görüldükten sonra, kazancın kaynağını ve uygulanabilirliğini ayırmak için eklendi.

**Sınırlar.** Raf kapasitesi, işçilik, açılış ve tasfiye indirimi modelde yok. Kargo rota başına sabittir, uzaklığa bakmaz. Adana'nın
sezonu veride kapanmaz; toplamlar onsuz da basılır.

**Açılış günü.** Simülatörde 150 km içindeki mağazadan çıkan mal ertesi gün varır; karar açılıştan iki gün önceyse mal kapalı
kapıya gelir ve depoya döner. `teslim.py` mağazadan gelen malı açılış gününden önce vardırmaz ve henüz açıklanmamış kapanış ve
tadilatları karardan gizler (`tests/test_teslim.py`, `tests/test_sizinti.py`). Kapanış kolları bu ikinci düzeltmeyi kullanmaz:
inceleme sırasında bakıldı, o mağazalara koşu başına en çok 9 adet gidiyor (raporda satırı yok).

**Bilinen sadeleştirme.** Doluluk sınırlı kollar mağazalardan en değerli adetleri alır; bunların yarısından çoğu depoda da
bulunan SKU'lardandır (raporun ADRES bölümü). Hesap o adetlerin sonraki haftalarda replenishment'la gelebileceğini bilmez;
kazancın ne kadarının onlardan geldiğini ayıran bir kol koşulmadı.

## Kurulum ve koşu

Python 3.12. Windows, vaka dizininden (`vakalar/acma-kapama`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.4 pandas==2.3.3 duckdb==1.5.6 pyarrow==26.0.0 scipy==1.18.1 scikit-learn==1.7.2 lightgbm==4.5.0
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ".[dev]"

.venv/Scripts/python -m acma_kapama.oyun kos          # bütün koşular (cikti/kosular; üç süreçte ~5 saat, --yol ile bölünür)
.venv/Scripts/python -m acma_kapama.analiz            # karar anı dökümü (cikti/analiz.json, lumoda.json)
.venv/Scripts/python -m acma_kapama.oyun olc          # cikti/sonuc.json
.venv/Scripts/python -m acma_kapama.adres             # cikti/adres.json (malı kim verdi, nereye gitti)
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py     # yazılardaki her sayı raporda mı
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py        # sitenin demo dosyası
.venv/Scripts/python -m pytest                        # küçük dünyada, ~1,5 dk
```

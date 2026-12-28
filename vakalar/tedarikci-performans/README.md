# Tedarikçi performansı ve seçimi

Ucuz tedarikçi gerçekten ucuz mu ("Tedarikçi Performansı" dizisi)? Vaka yayımlanan v4 veri setinden karne çıkarır, 750 sezonluk option'ın
tedarikçisini yeniden seçer ve seçimi aynı zincirde yeniden koşar; üreteç (`veri/`) değiştirilmez.

**Karar.** 2024-01-01'de, bir kez. Karne, adil fiyat ve hız tablosu yalnız o günden önceki sipariş, kalite kontrol ve satış kayıtlarını görür
(`tests/test_sizinti.py`). Devamlı ürünlerin ve önceki sezonların tedarikçisi değişmez.

**Kollar.** Taban `lumoda`, manşet `toplam` (adil fiyat + hatalı mal + gecikme − tekrar siparişin geçmişteki getirisi), ucuz çözüm
`lumoda_rptsiz` (tedarikçi aynı, Uzak Doğu'ya tekrar sipariş yok). Öteki kollar kazancın kaynağını ayırmak içindir; liste `oyun.py`de.
Manşet ve ölçü (net ciro − alım, tamamlanan iki sezon, beş yolun medyanı) vaka koşularından önce spec'e yazıldı.
`toplam_rptsiz` (önerinin iki adımı bir arada) ve kalan malın alıştan değerlendiği satır ilk sonuçlar görüldükten sonra eklendi; manşet değişmedi.

**Neden kendi koşucusu var?** Üretecin iki huyu karşılaştırmayı bozardı. Teslim gecikmeleri tek akıştan sırayla çekilir: bir option'ın menşei değişince
ondan sonraki herkesin gecikmesi yeniden çekilir. Burada her option'ın şansı (yol, option)'a bağlıdır ve bütün kollarda aynıdır. Liste fiyatı alış fiyatından
türer: ucuz alış etiketi de düşürürdü. Burada etiket Lumoda'nınkinde kalır (`simulasyon.py`).

**Gizli kayıt.** `hakem.py` tedarikçinin gerçek maliyetini, hatalı oranını ve gecikme eğilimini üreteçten okur; yalnız ölçümde ve `kahin_*` kollarında
kullanılır.

**Sınırlar.** Kapasite yayımlanan veride yok, planlamacının bildiği varsayılır; ana koşularda yalnız ilk siparişi sınırlar. Tekrar sipariş de kapasiteden yenince
(`kapasite.py`, sonradan eklendi) manşet yarıdan fazla azalır ve `genis_rptsiz` öne geçer. Hatalı malın parası ödenmiş, sezon sonunda kalan mal sıfır değerli
sayılır. Hız tablosu tek kapanmış sezondan gelir; biçimi seçilirken sonraki iki sezona da bakıldı. Gecikmenin günlük bedeli üst sınırdır. Pazarlık, teklif,
ödeme vadesi, eksik teslim ve sosyal uygunluk veride yok; yakındaki tedarikçiye siparişi geç vermenin tahmine getirisi modellenmez.

## Kurulum ve koşu

Python 3.12. Windows, vaka dizininden (`vakalar/tedarikci-performans`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.4 pandas==2.3.3 duckdb==1.5.6 pyarrow==26.0.0 scipy==1.18.1
.venv/Scripts/python -m pip install -e ../ortak -e ../../veri
.venv/Scripts/python -m pip install -e ".[dev]"

.venv/Scripts/python -m tedarikci_performans.oyun ata            # seçimler (~12 dk)
.venv/Scripts/python -m tedarikci_performans.oyun kos            # 13 kol × 5 yol; koşu başına 4–8 dk; en çok dört süreç (bellek), --yol ile bölünür
.venv/Scripts/python -m tedarikci_performans.kapasite           # duyarlılık: 5 kol × 5 yol
.venv/Scripts/python -m tedarikci_performans.analiz              # cikti/analiz.json
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py     # yazılardaki her sayı raporda mı
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py        # sitenin demo dosyası
.venv/Scripts/python -m pytest -m "veri or not veri"             # küçük örnekler ve sızıntı testi, ~1 dk
```

Veri başka yerdeyse `PERAKENDE_V4_DB` ortam değişkeniyle gösterilir.

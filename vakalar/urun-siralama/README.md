# Ürün sıralama

En çok satanı en üste mi koyalım ("Ürün Sıralama" dizisi)? Vaka, Lumoda'nın internet mağazasında kategori (13) ve arama (17) listelerinin günlük sırasını tıklama
kaydından öğrenir ve iki yılı her kuralla yeniden oynatır; üreteç (`veri/`) değiştirilmez.

**Verinin sınırı.** Üreteçte online satış tıklamadan önce bellidir: sıralama satışı **değiştirmez**. Bu yüzden ölçü tıklamadır, para iddiası yoktur. Tıklama olasılığı sıranın
payı × ürünün ilgisidir; düzeltme yöntemi tam bunu varsayar, yani burada kendisine en uygun zeminde sınanır.

**Sıranın payı** (`sira.py`). Aynı ürün aynı gün hem kategori hem arama listesinde, başka sıralarda durur; fark sıranındır. 2023 kaydından bir kez öğrenilir.

**Kollar** (`yontemler.py`). Taban `lumoda` (son 7 günün satışı), manşet `duzeltilmis` (tıklama ÷ (gösterim × sıranın payı), son 28 gün, az görülen ürün kategorisinin
ortalamasına yaslanır), ucuz çözümler `yer_ayir` ve `lumoda_bedenli`, tavan `kahin` (gizli ilgi; yalnız `hakem.py`). Manşet ve ölçü (100 liste görüntülemesinde beklenen
tıklama, beş tıklama akışının medyanı, dört yarıyıl) koşulardan önce yazıldı. `fermuar`, `carpim` ve "satılanın ilk 10'daki payı" ölçüsü iki aylık bir denemeden sonra,
kesin koşulardan önce eklendi; `fermuar_tiklama` ve `fermuar_bedenli` bütün kolların denemesinden sonra; **öneri** (fermuar) manşet kol değildir.

**Motor** (`motor.py`). Üretecin tıklama kodu, `dunya_uret`in bir kez çıkardığı gizli kayıtla. `motor.dogrula`, Lumoda'nın sırasıyla yayımlanan `online_liste_gunluk` tablosunu
satır satır yeniden ürettiğini denetler; tutmazsa koşular ve analiz durur. `dunya_uret` iş parçacığı sınırı olmadan (`OMP_NUM_THREADS` tanımsız) ve `veri/.venv` ile koşulmalıdır.

**Sızıntı.** Yöntemler gizli kaydı ve üreteci içe aktarmaz; d sabahının sırası yalnız d−1'e kadarki kayda bakar (`tests/test_yontemler.py`).

**Sınırlar.** Beş akış yalnız tıklama şansını değiştirir, ürünlerin ilgisi beşinde de aynıdır. Her listenin trafiği Lumoda'nınkine sabitlenmiştir. Bu yalnız ölçüdedir: yöntemin
kendi kaydında listelerin trafiği, listelenen ürünlerin satışına göre birkaç yüzde kayar. İlgi müşteriye göre
değişmez, kişiye özel sıra bu veride sınanamaz.

## Kurulum ve koşu

Python 3.12. Windows, vaka dizininden (`vakalar/urun-siralama`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.4 pandas==2.3.3 duckdb==1.5.6 pyarrow==26.0.0 scikit-learn==1.7.2
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ".[dev]"

../../veri/.venv/Scripts/python -m urun_siralama.dunya_uret      # gizli kayıt (cikti/dunya.pkl; ~40 dk, ~6 GB bellek)
.venv/Scripts/python -m urun_siralama.kosu                       # 16 kol × 5 akış; koşu başına ~10 sn, ağaç modeli ~1 dk
.venv/Scripts/python -m urun_siralama.analiz                     # cikti/analiz.json
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py     # yazılardaki her sayı raporda mı
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py        # sitenin demo dosyası
.venv/Scripts/python -m pytest                                   # motor testleri dunya.pkl ister, yoksa atlanır
```

Veri başka yerdeyse `PERAKENDE_CRM` ve `PERAKENDE_V4_PARQUET` ortam değişkenleriyle gösterilir.

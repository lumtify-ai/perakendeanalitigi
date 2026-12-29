# Orta dönem talep tahmini

Geçen yıl ne sattıysak onu mu alalım ("Talep Tahmini" dizisi)? Vaka yayımlanan v4 veri setinden sezonluk kategorilerin talebini ve ay ay satış bütçesini tahmin eder,
tahmini ilk alıma çevirir ve aynı sezonları yeniden oynatır; üreteç (`veri/`) değiştirilmez.

**Karar.** Sezonun ilk siparişinin verildiği gün (dört sezon, `sabitler.KARAR`). Tahmin yalnız o günden önceki satış, stok ve sipariş kayıtlarını görür
(`tests/test_tahmin.py`, sızıntı testi). Kampanya takvimi ile kararı verilmiş mağaza açılış ve kapanışları bilinir sayılır.

**Talebi geri kurma** (`talep.py`). satış = ürünün haftalık hızı × mağazanın gücü × bedenin payı × rafta olduğu gün; talep = ürünün taşındığı her yer rafta olsaydı.

**Kollar** (`tahmin.py`). Taban `lumoda`, manşet `sapma` (Lumoda'nın planı × kapanmış sezonlarda ölçülen tek sapma), ucuz çözüm `x110` (düz %10 fazla). Alım, tahminin %93'üdür
(Lumoda'nın ev kuralı); yalnız `gecen_*` kolları satışın kendisini alır. Manşet ve ölçü (net ciro − alım, kapanmış üç sezon, beş müşteri akışının medyanı) koşulardan önce yazıldı.
`x150` ve `kahin_x120` ilk akışın sonuçları görüldükten sonra eklendi. Hakemin gerçek talebi ilk tam koşudan sonra etiket fiyatından kampanya
fiyatına çevrildi ve `kahin*` kolları yeniden koşuldu; para ölçüsü ve manşet değişmedi.

**Gizli kayıt.** `hakem.py` üretecin gerçek beklenen talebini o günün kampanya fiyatıyla okur (`liste` sütunu: hiç kampanya olmasaydı); yalnız ölçümde ve `kahin*` kollarında kullanılır.

**Sınırlar.** Beş akış yalnız günlük rastlantıyı değiştirir, sezonun gerçek talebi beşinde de aynıdır. Kararlar Lumoda'nın yaşadığı geçmişten verilir; bir kolun yanlışının ertesi
yılın kaydını bozması modellenmez. Lumoda'nın planı üreteçten mağaza ve kategori düzeyini bilir, gerçek bir plandan iyi olabilir; kampanyaları ise saymaz. `temiz` kolu geçen
yılın kampanyalarını ayıklamaz. Fazla alımın depo, taşıma ve nakit bedeli hesapta yok.
Alım artışı tedarikçinin sezon kapasitesiyle sınırlı, tekrar sipariş değil.

## Kurulum ve koşu

Python 3.12. Windows, vaka dizininden (`vakalar/talep-tahmini`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.4 pandas==2.3.3 duckdb==1.5.6 pyarrow==26.0.0 scikit-learn==1.7.2
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ".[dev]"

.venv/Scripts/python -m talep_tahmini.oyun ata               # bütün kolların kategori alımları (~2 dk)
.venv/Scripts/python -m talep_tahmini.oyun kos               # 15 kol × 5 akış; koşu başına 4–10 dk, ~7 GB; --kol ve --yol ile bölünür
.venv/Scripts/python -m talep_tahmini.analiz                 # cikti/analiz.json
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py # yazılardaki her sayı raporda mı
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py    # sitenin demo dosyası
.venv/Scripts/python -m pytest -m "veri or not veri"         # sızıntı testi dahil
```

Veri başka yerdeyse `PERAKENDE_V4_DB` ortam değişkeniyle gösterilir. Aynı anda başka iş varken `OMP_NUM_THREADS=3` ağaç modelini hızlandırır.

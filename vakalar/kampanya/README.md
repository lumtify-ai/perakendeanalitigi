# Kampanya planı

Kampanya kazandırıyor mu ("Kampanya Planı" dizisi)? Vaka yayımlanan v4 veri setinden mağaza × kategori fiyat esnekliğini ölçer, kampanyanın kâr eşiğini hesaplar, karar yılının
on kategori kampanyasını farklı kurallarla yeniden kurar ve aynı yılı yeniden oynatır; üreteç (`veri/`) değiştirilmez.

**Karar.** Kategori kampanyalarının kapsamı ve oranı: hangi kategori, hangi mağazalar, yüzde kaç. Tarih ve süre Lumoda'nınkidir. Plan öğrenme döneminin (karar yılından önceki
kayıtlar) verisinden bir kez kurulur ve beş talep akışının hepsinde aynıdır. Black Friday bütün kollarda aynı kalır; ikinci ürün kampanyası yalnız bağlam kollarında kapatılır.

**Ölçüm** (`esneklik.py`). Fark içinde fark: kampanyalı bölgelerin satış artışı, aynı günlerde kampanyasız bölgelerin değişimine bölünür. Havuz, kategori ve mağaza çarpanı;
mağaza çarpanı kampanya sayısıyla 1'e çekilir (`CEKME`). Temiz kampanyası olmayan kategori havuz değerini alır.

**Kâr eşiği** (`esik.py`). ε\*(r, m) = ln[(1 − m) ÷ (1 − r − m)] ÷ −ln(1 − r); m = alış ÷ liste. Kâğıt hesabı: taban liste cirosu × [(1 − r)^(−ε) · (1 − r − m) − (1 − m)].
Taban, bir yıl önceki aynı günlerin (± 14 gün, kampanyalı günler hariç) indirimsiz satışıdır.

**Kollar** (`plan.py`, `sabitler.KAPALI`). Kontrol `kategorisiz` (kategori kampanyası yok); öbür kollar aynı akışta ona göre ölçülür. Taban `lumoda`, ucuz çözüm `kural`
(geçen yıl aynı hafta stoğu en bol kategori), `kagit` (ölçülen esneklikle beklenen kârı en yüksek seçim), öneri adayı `esik` (yalnız esnekliği kâr eşiğini `ESIK_PAYI` kadar aşan
hücreler, `ESIK_ORAN` oranıyla). Hakem kolları gerçek esnekliği bilir: `kagit_kahin`, `esik_kahin`, `ters`. Ölçü brüt kârdır (net ciro − satılan malın alış maliyeti, karar yılı,
zincirin tamamı); hüküm kuralı (beş akışın en az dördü) ve manşet kuralı koşulardan önce yazıldı. Planlar koşulardan önce `planlar.json` olarak depoya girdi.
`esik_genis` kolu (pay `ESIK_PAYI_GENIS`) planlar görüldükten sonra, koşulardan önce eklendi: ölçülen esneklikle `esik` yalnız 16 hücre seçiyordu.

**Gizli kayıt.** `hakem.py` ve `simulasyon.gercek_eps` üretecin gerçek esnekliğini okur; yalnız ölçümün sınanmasında ve hakem kollarında kullanılır. Kararı veren modüller
(`veri`, `esneklik`, `esik`, `plan`) yalnız yayımlanan tabloları okur (`tests/test_sizinti.py`).

**Sınırlar.** Lumoda'da kampanya mağazaya müşteri çekmez, sepeti büyütmez; tek getirisi fiyata tepkidir. Kampanya satışı öne çekmez: bugünkü indirim yarının talebini azaltmaz.
Bu ikisi ters yönde çalışır; gerçek zincirde sonuç ikisine bağlıdır. İkinci ürün kampanyası üreteçte düz indirim sayılır. Beş akış yalnız günlük rastlantıyı değiştirir.
Lumoda'nın ikmali kampanyayı önceden bilmez; kampanya için ayrıca mal çekilmez. Tek kampanya izi yalnız yayımlanan talep akışında koşulur.

## Kurulum ve koşu

Python 3.12. Windows, vaka dizininden (`vakalar/kampanya`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.4 pandas==2.3.3 duckdb==1.5.6 pyarrow==26.0.0
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ".[dev]"

.venv/Scripts/python -m kampanya_plani.simulasyon --planlar  # planlar.json ve cikti/plan_*.parquet
.venv/Scripts/python -m kampanya_plani.simulasyon            # 11 kol × 5 akış; koşu başına 3–4 dk, ~7 GB; --kol ve --yol ile bölünür
.venv/Scripts/python -m kampanya_plani.iz                    # tek kampanya izi: dört koşu
.venv/Scripts/python -m kampanya_plani.analiz                # cikti/analiz.json
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py # yazılardaki her sayı raporda mı
.venv/Scripts/python -m pytest -m "veri or motor or not veri"  # veri ve küçük ölçekli motor testleri dahil
```

Veri başka yerdeyse `PERAKENDE_V4_DB` ortam değişkeniyle gösterilir.

`rapor.txt` iki koşuda birebir aynıdır. `analiz.json`'da tek tük sayının dördüncü ondalığı oynayabilir (DuckDB'nin kayan noktalı toplamı iş parçacığı sırasına bağlı).
Tek kampanya izi kampanyadan sonraki sekiz haftayı izler; sekizinci haftada fark hâlâ sürüyor, yani iz etkinin tamamını göstermez.

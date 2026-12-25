# İade kolileme

Müşteriden dönen ürün hangi koliye girsin, koli rafa nasıl gitsin ki aynı iadeler daha az saatle yerine dönsün ("İade
Kolileme" dizisi)? Lumoda bugün iadeleri geliş sırasıyla koliye doldurur, dolan koliyi rezerve kaldırır; sonra her koli
tek başına raf raf dolaştırılır. Vaka lojistik katmanının (`perakende_veri.lojistik`) üstünde durur; katman ve yan vakalar
(`toplama_opt`, `yerlesim_opt`) değiştirilmez.

| kol | koliye ne girer | koli rafa nasıl gider | ek süre |
|---|---|---|---|
| `I0` Lumoda | geliş sırası, tek açık koli | tek tek rezerve, sonra tek tek raflara | |
| `I1` Araba | I0'ın kolileri | arabayla rezerve, oradan arabayla raflara, koli koli | |
| `I2` Doğrudan rafa | geliş sırası, kargo partisi bitince kapanır | masadan arabayla, koli koli | |
| `I3` Rafta ara | I2'nin kolileri | arabadakilerin hepsi açık, tek yürüyüş | rafta arama |
| `I4` Masada ayır | gözünün bölgesine göre, K açık koli | I2 gibi | masada ayırma |

**Ölçü.** Toplam saat = ayıklama ve koliye koyma + koli kapama + yürüyüş + masada ayırma + rafta arama. Ayıklama, kapama ve
koli sınırları motorundur (`iade_olc`); arabanın yürüyüşünü vaka hesaplar, motorun mesafesi ve S sırasıyla. Ayırma ve
arama adet başına 10'ar saniyelik **ek** süre varsayımlarıdır, ölçüm değildir.

**Çapa.** Arabada tek koli olunca vakanın yürüyüşü, Lumoda'nın planındaki her kolide motorunkiyle aynıdır (en çok 1e-6 m
fark); toplam saat yayımlanan `iade_isleme_gerceklesen`'in toplamını verir (`tests/test_capa.py`).

## Kod (`iade_opt/`)

1. `sabitler.py`: pencereler, bölge sayısı ızgarası, süre varsayımları, sızıntı kilidinin listeleri.
2. `girdi.py`: iadeler, ürünlerinin o günkü gözü ve fiziği.
3. `doldur.py`: açık koli başına Lumoda'nın doldurma kuralı; koli planı.
4. `bolge.py`: masadaki ayırmanın bölgeleri, eşit koridorla ya da geçmişin yoğunluğuyla.
5. `yuruyus.py`: mesafe, S sırası, araba turu.
6. `kollar.py`: I0–I4 ve kontrol kolları; kolun koli planı ve araba turları.
7. `olcu.py`: motorun kapısı ve vakanın yürüyüşüyle ölçü; toplam saat, başabaş saniyeleri, iki ek sürenin haritası.
8. `secim.py`: K'nın ve manşet kolun seçimi, duyarlılıklar, berabere kuralı.
9. `yerlesim_y2.py`: Depo Yerleşimi'nin önerdiği diziliş (Y2), onun işlevleriyle baştan.
10. `isler.py`: işçi süreçte koşan işler: katmanı okuma, girdi, ölçüm.
11. `hikaye.py`: raporun öbür olguları: keşif, kol başına koli ve gidiş özetleri, gerçek bir koli (sahne).
12. `kosucu.py`: süreç havuzu, önbellek ve bloklar.

Bir iadenin kolisi yalnız ondan önce gelenlere bağlıdır; yoğunluk sınırları yalnız önceki 28 günü okur. Kol kuran modüller
ölçümü ve gizli gerçeği görmez (`tests/test_sizinti.py`).

## Kurulum

Python 3.12. Windows, vaka dizininden (`vakalar/iade-kolileme`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.2 pandas==2.3.3 duckdb==1.5.5 pyarrow==25.0.1
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ../depo-toplama
.venv/Scripts/python -m pip install -e ../depo-yerlesimi
.venv/Scripts/python -m pip install -e ".[dev]"
```

Veri git dışıdır; `veri/cikti/v4_lojistik/` yoksa nasıl üretileceği `../depo-yerlesimi/README.md`'dedir.

## Koşu

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m iade_opt.kosucu kalibre manset yerlesim olc
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py      # site/src/data/senaryolar/iade-kolileme.json (demo)
```

K ve manşet kol kalibrasyon penceresinde (yol 0) seçilir → `cikti/kalibrasyon.json`; manşet dönemi yalnız ölçülür →
`cikti/kosu.json`. Ölçümler `cikti/olcum/`'da saklanır, anahtarı kodun, motorun ve verinin özetidir; öldürülen koşu aynı
komutla kaldığı yerden sürer. Varsayılan 4 işçi (`--isci`), baştan yaklaşık 8 dk.

`rapor.py` ve `senaryolar.py` yalnız `cikti/kosu.json`'u okur; yazıların bütün sayıları `rapor.py`'nin çıktısındadır. Koşu eskiyse ya da korunum
düşerse hiçbir şey basmaz, çıkış 1. `sayi_denetimi.py` yazılardaki her sayıyı `cikti/rapor.txt`'te arar.

## Testler

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q          # oyuncak veri, yaklaşık 40 sn
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q -m veri  # TAM katman, 1–2 dk
```

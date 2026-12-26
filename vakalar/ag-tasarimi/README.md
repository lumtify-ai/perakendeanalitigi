# Ağ tasarımı

Lumoda Gebze'nin yanına ikinci bir tesis açmalı mı: ne kadara mal olur, malı kaç gün erken ulaştırır, o gün kaç liralık
satış getirir ("Ağ Tasarımı" dizisi)? Vaka lojistik katmanının (`perakende_veri.lojistik`) üstünde durur; katman ve yan
vakalar değiştirilmez.

## Kurulum

Python 3.12. Windows, vaka dizininden (`vakalar/ag-tasarimi`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.2 pandas==2.3.3 duckdb==1.5.5 pyarrow==25.0.1 pulp==3.3.2
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ../rota-optimizasyonu
.venv/Scripts/python -m pip install -e ".[dev]"
```

Veri git dışıdır; `veri/cikti/v4_lojistik/` yoksa `python -m perakende_veri.lojistik.uret` ile üretilir.

## Koşu

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m ag_opt.kosucu kalibre manset pazartesi duyarlilik olc
```

Bloklar sırayla koşar; her birinin ne yaptığı `ag_opt/kosucu.py`'nin başındadır. Sınır, atama, geciken mağazalar ve manşet ağ
`kalibre`'de, yalnız 2023'ten seçilir. En uzunu `manset`'in satış koşularıdır: her biri üç dakikaya, 7 GB belleğe yakındır,
işçi sayısı boş bellekten hesaplanır. Aynı anda ikinci bir koşucu çalıştırılmaz. Öldürülen koşu aynı komutla kaldığı yerden
sürer. Günlük `cikti/kosu.log`'dadır, sonuçlar `cikti/kosu.json`'da toplanır.

Koşudan sonra, sırayla:

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m ag_opt.hikaye               # sahne ve ek ölçüler, birkaç dakika
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m ag_opt.ayni_mal_kosucu      # aynı mal ölçümü, dört saate yakın
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt     # yayımlanan bütün sayılar, saniyeler
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py               # yazılardaki her sayı raporda mı
```

Aynı mal ölçümü manşetten sonra eklendi: devamlı ürünlerin siparişleri her senaryoda bugünkü ağınkiyle aynı tutulur. Sonucu
(`cikti/ayni_mal.json`) yoksa raporun AYNI MAL bölümü "bekliyor" der, gerisi çıkar; varsa koşu kayıtları da (`cikti/ayni_mal/`)
yerinde olmalıdır. `rapor.py` veriyi okumaz, kol koşmaz; girdilerinden biri eskiyse ya da bir korunum denetimi tutmazsa hiçbir
şey basmaz, çıkış kodu 1'dir.

## Önbellek

`cikti/` git dışıdır. İş başına bir dosya vardır; dizini kodun ve verinin özetini taşır. Yorum ve belge dizgesi kod sayılmaz.

| değişen | yeniden koşan |
|---|---|
| `atama`, `kollar` | ağ ölçümleri: `kalibre`, `manset`, `duyarlilik`, `olc`; satış önbellekten |
| `sabitler` | aynısı ve `pazartesi`, ölçümleri önbellekten |
| `girdi`, `tasima`, `isler`, `olcu`; katmanın motoru ya da `meta.json`'u | aynısı ve `pazartesi`, ölçümleriyle (`olcu`'da planları durur) |
| `pazartesi`, `rota_opt` | `pazartesi`, `olc` |
| `satis`, `gecikme`, `satis_isi`, v4 simülasyonu | satış koşuları: `kalibre`, `manset`, `olc` |
| `ayrinti` | `olc` |
| `secim`, `topla`, `kosucu` | `kalibre`, `pazartesi` (`topla`'da gerekmez) ve `olc`, ölçümler önbellekten; seçilenler değişirse `manset`, `duyarlilik` de |
| `altyapi`, testler | koşu gerekmez |
| `hikaye` | yalnız `ag_opt.hikaye`; `kalibrasyon.json` ya da ayrıntılar değişince de |
| `ayni_mal`; `satis` satırındakiler | aynı mal koşularının hepsi |
| `ayni_mal_kosucu`; `kosu.json`'un anahtarı | aynı malın yalnız toplanması, koşuları önbellekten |

Anahtarın görmedikleri, değişirse `cikti/` silinir:

- katmanın tabloları: `meta.json` katmanın girdilerini boyut ve tarihleriyle tanır; `teslimat`, `tablolar` ya da `girdi`
  modülü değişip katman aynı girdilerle yeniden üretilirse anahtar aynı kalır;
- ağ ölçümünde `perakende_veri.v4.sabitler` (`lojistik.sabitler` ondan okur; satışın anahtarında vardır);
- Python ve kütüphane sürümleri.

Hangi bloğun gerektiği bilinmiyorsa beşi birden verilir: eksik olmayan iş koşmaz.

## Testler

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q          # oyuncak veri
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q -m veri  # yayımlanan TAM veri
```

`veri` testlerinin bastığı her sayı 2023'tendir. Tek istisna yayımlanan satış tablosuyla eşitlik testidir: simülasyonu bütün
dönem için koşar, ama yalnız geçip geçmediğini (geçmezse farklı sütunların adını) yazar.

Rota yöntemi testi (`test_rota_vakasiyla_ayni`) `rota-optimizasyonu` vakasının plan önbelleğini okur (`cikti/planlar`, git
dışı). Önbellek başka bir kopyadaysa yolu `ROTA_PLANLARI` ortam değişkeniyle verilir; bulunamazsa test atlanır.

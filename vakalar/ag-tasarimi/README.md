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

## Önbellek

`cikti/` git dışıdır. İş başına bir dosya vardır; dizini kodun ve verinin özetini taşır. Yorum ve belge dizgesi kod sayılmaz.

| değişen | yeniden koşan |
|---|---|
| `sabitler`, `atama`, `kollar`; katmanın motoru ya da `meta.json`'u | ağ ölçümleri: bütün bloklar, satış önbellekten |
| `girdi`, `tasima`, `isler`, `olcu` | aynısı ve `pazartesi` (`olcu`'da yalnız ölçümü, planlar durur) |
| `pazartesi`, `rota_opt` | `pazartesi`, `olc` |
| `satis`, `gecikme`, `satis_isi`, v4 simülasyonu | satış koşuları: `kalibre`, `manset`, `olc` |
| `ayrinti` | `olc` |
| `secim`, `topla`, `kosucu` | `kalibre` ve `olc`, ölçümler önbellekten; seçilenler değişirse `manset`, `duyarlilik` de |
| `altyapi`, testler | koşu gerekmez |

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

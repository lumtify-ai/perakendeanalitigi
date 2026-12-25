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

## Testler

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q          # oyuncak veri
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q -m veri  # yayımlanan TAM veri
```

`veri` testlerinin bastığı her sayı 2023'tendir. Tek istisna yayımlanan satış tablosuyla eşitlik testidir: simülasyonu bütün
dönem için koşar, ama yalnız geçip geçmediğini (geçmezse farklı sütunların adını) yazar.

Rota yöntemi testi (`test_rota_vakasiyla_ayni`) `rota-optimizasyonu` vakasının plan önbelleğini okur (`cikti/planlar`, git
dışı). Önbellek başka bir kopyadaysa yolu `ROTA_PLANLARI` ortam değişkeniyle verilir; bulunamazsa test atlanır.

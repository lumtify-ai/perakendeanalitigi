# Rota optimizasyonu

Lumoda'nın pazartesi mağaza teslimatlarını aynı mal, aynı gün ve aynı pencerelerle daha ucuza
taşımak. Vaka lojistik katmanının (`perakende_veri.lojistik`) üstünde durur, onu değiştirmez.

## Kurulum

Windows, vaka dizininden (`vakalar/rota-optimizasyonu`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.2 pandas==2.3.3 duckdb==1.5.5 pyarrow==25.0.1
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ".[dev]"
```

Katman `veri/cikti/v4_lojistik/` altındadır (`python -m perakende_veri.lojistik.uret`).

## Testler

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q          # hızlı, oyuncak veri
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q -m veri  # TAM katman
```

`cikti/` ve `.venv/` git dışıdır.

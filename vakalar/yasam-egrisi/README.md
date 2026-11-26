# Yaşam eğrisi

Lumoda v4 sentetik verisinde ürün yaşam eğrisi vakası: yayımlanan satıştan yaşam eğrisini öğrenmek ve v4
motorunda aynı malla ölçmek. Bu dosyanın geri kalanı (koşum, tanımlar, sonuçlar, sınırlar) vaka bittiğinde
yazılır; şimdilik yalnız kurulum var.

## Kurulum

    cd vakalar/yasam-egrisi
    python -m venv .venv
    .venv/Scripts/pip install numpy==2.5.4 pandas==2.3.3 duckdb==1.5.6 pyarrow==26.0.0 \
        scikit-learn==1.7.2 scipy==1.18.1 lightgbm==4.5.0 threadpoolctl==3.7.0 pulp==3.3.2
    .venv/Scripts/pip install -e ../ortak              # perakende_analitik (kaynak, sayı denetimi)
    .venv/Scripts/pip install --no-deps -e ../../veri  # perakende_veri (hakem ve simülasyon)
    .venv/Scripts/pip install --no-deps -e ../allocation
    .venv/Scripts/pip install --no-deps -e ../kumeleme
    .venv/Scripts/pip install --no-deps -e ../markdown # İndirim takvimi vakası: oyun ve önbellek
    .venv/Scripts/pip install -e ".[dev]"

Kütüphane sürümleri markdown vakasının `.venv`'iyle aynıdır ve koşu önbelleğinin anahtarındadır; biri
değişirse bütün koşular yeniden simüle edilir. `allocation`, `kumeleme` ve `markdown` `--no-deps` kurulur.

**Veri.** `veri/cikti/v4/perakende.duckdb` (ya da `PERAKENDE_V4_DB`).

**Önbellek.** Vaka kendi `cikti/kosular`'ına yazar; markdown'ın `cikti/`'sına dokunmaz. Markdown ızgarası
koşulmuşsa yol-Lumoda koşuları, öğrenme önbelleği ve `kalibrasyon.json` oradan kopyalanır
(`yasam_egrisi.ortam.onbellek_devral`); yoksa bu eksik raporlanır ve koşular sıfırdan simüle edilir.

## Testler

    .venv/Scripts/python -m pytest tests -q -m "not veri"
    .venv/Scripts/python -m pytest tests -q                  # gerçek veri testleri dahil

Windows konsolunda `PYTHONIOENCODING=utf-8`. İşaretler: `veri` (gerçek v4 verisi), `yavas` (dakikalar süren koşu).

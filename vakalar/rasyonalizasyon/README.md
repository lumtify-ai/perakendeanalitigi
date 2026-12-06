# SKU rasyonalizasyonu

Lumoda v4 sentetik verisinde sezon öncesi option kesme vakası. Tasarım:
`docs/superpowers/specs/2026-12-05-sku-rasyonalizasyonu-design.md` (`docs/` ayrı depodur).

## Kurulum

    cd vakalar/rasyonalizasyon
    python -m venv .venv
    .venv/Scripts/pip install numpy==2.5.4 pandas==2.3.3 duckdb==1.5.6 pyarrow==26.0.0 \
        scikit-learn==1.7.2 scipy==1.18.1 lightgbm==4.5.0 threadpoolctl==3.7.0
    .venv/Scripts/pip install -e ../ortak              # perakende_analitik (kaynak, sayı denetimi)
    .venv/Scripts/pip install --no-deps -e ../../veri  # perakende_veri (ilk_alim_carpani)
    .venv/Scripts/pip install --no-deps -e ../allocation   # İlk Sevkiyat motoru ve yardımcıları
    .venv/Scripts/pip install --no-deps -e ../kumeleme
    .venv/Scripts/pip install --no-deps -e ../markdown
    .venv/Scripts/pip install -e ".[dev]"

Kütüphane sürümleri İlk Sevkiyat ve İndirim Takvimi vakalarının `.venv`'iyle aynıdır ve koşu
önbelleğinin anahtarındadır (`allocation.motor.SURUM_PAKETLERI`): biri değişirse bütün koşular yeniden
koşulur. `perakende_veri` bu deponun `veri/`'sinden kurulur (`ilk_alim_carpani` parametresi oradadır):
`python -c "import perakende_veri; print(perakende_veri.__file__)"` bu depoyu göstermelidir.

Yayımlanan v4 veritabanı `veri/cikti/v4/perakende.duckdb`'dir; başka yerdeyse `PERAKENDE_V4_DB` ortam
değişkeniyle gösterilir (bütün ızgara aynı değerle koşar: dosyanın parmak izi koşu anahtarındadır).

Testler: `.venv/Scripts/python -m pytest -q` (hızlı takım, KÜÇÜK dünya); yayımlanan v4 ile TAM eşdeğerlik
`-m veri` (~4 dk, ~8 GB). Koşu önbelleği `cikti/kosular/`'dadır (git dışı).

## Rapor

    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m rasyonalizasyon.oyun izgara --blok yol0 --blok yollar --blok derinlik --olc
    PYTHONIOENCODING=utf-8 .venv/Scripts/python analiz.py                 # cikti/analiz.json (koşmaz; ~10 dk, TAM dünya kurar)
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py             # cikti/hikaye.json (sahne, demo) + site demo dosyası
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
    PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py          # yazılardaki her sayı raporda mı

`rapor.py` eksik ya da eski girdide stdout'a bir şey yazmaz, çıkış 1; `--taslak` eksiklerle biçimi gösterir
(çıkış 2, `TASLAK` imi; sayı denetimi taslağı reddeder). Bölümler ve tazelik kuralları `rapor.py`'nin notunda.

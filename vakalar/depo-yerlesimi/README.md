# Depo yerleşimi

Hangi ürün hangi gözde dursun ki aynı siparişler, bugünkünden geç kalmadan, daha az saatle toplansın ("Depo Yerleşimi"
dizisi, 6 yazı)? Vaka lojistik katmanının (`perakende_veri.lojistik`) üstünde durur; siparişleri toplayan plan yan
vakanındır (`toplama_opt`, `vakalar/depo-toplama`). İkisi de değiştirilmez.

- **Yerleşim** bir tablodur: `urun_id, gecerli_bas, gecerli_bit, lokasyon_id` (`yerlesim_opt/dizilis.py`).
- **İki toplama yöntemi:** `T` tek tek (Lumoda'nın bugünkü kuralı), `D` dolu araba, yalın kesim. İkisi toplanmaz.
- **Ölçüm** parça parçadır (`yerlesim_opt/parca.py`): yerleşim satırların gözüne yazılır, planı `toplama_opt` kurar,
  katmanın motoru ölçer.

## Kurulum

Python 3.12. Windows, vaka dizininden (`vakalar/depo-yerlesimi`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.2 pandas==2.3.3 duckdb==1.5.5 pyarrow==25.0.1
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ../depo-toplama
.venv/Scripts/python -m pip install -e ".[dev]"
```

Katman `veri/cikti/v4_lojistik/` altındadır (`python -m perakende_veri.lojistik.uret`, tohum 2027).

## Koşu

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yerlesim_opt.kosucu arama kalibre  # ayarları seçer, manşet penceresini okumaz
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yerlesim_opt.kosucu manset olc     # 2024–2025, cikti/kosu.json ve demo.json
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt                 # yazılardaki bütün sayılar
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py                           # yazılardaki sayılar raporda var mı
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py                               # site/src/data/senaryolar/depo-yerlesimi.json (demo)
```

Öldürülen koşu aynı komutla kaldığı yerden sürer; koşu sürerken kod değişirse durur. Kod değişince rapor eski `kosu.json`'u reddeder:
dört blok yeniden verilir, saklanan yerleşim ve ölçümler kullanılır; günlük `cikti/kosu.log`'dadır. Bellek yetmezse `--isci` azaltılır.

## Testler

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q          # oyuncak veri
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q -m veri  # TAM katman; Y0 yan vakanın saklanan ölçümüyle aynı mı
```

Y0 eşliği `vakalar/depo-toplama/cikti/` altındaki parça dosyalarını okur; onlar yoksa o testler atlanır.

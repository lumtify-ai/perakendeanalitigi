# Depo toplama

Lumoda'nın mağaza emirlerini ve online siparişlerini, bugünkünden geç kalmadan, daha az toplayıcı saatiyle
toplamak ("Depo Toplama" dizisi). Vaka lojistik katmanının (`perakende_veri.lojistik`) üstünde durur, onu
değiştirmez. Kollar bir merdivendir; her basamak öncekinin üstüne bir karar ekler:

- `K0` Lumoda: emir emir toplama; taban çizgisi.
- `K1` Sıra: aynı turlar, tur içinde en kısa yürüyüş.
- `K2` Gruplama: online siparişler geliş sırasıyla N'li gruplar halinde.
- `K3` Yakınlık: dalgada bekleyen siparişlerden yürüyüşü en çok kısaltan gruplar.
- `K4` Kesim: dalga takvimi ve kuyruk önceliği kargo kesimine göre.
- `K5` Birleşik: K4'ün üstünde yerel arama.

## Ölçü

- **Saat:** `toplayici_saat`, bütün turların süresi. Birden çok siparişin toplandığı turda satır başına 10 sn
  ayırma süresi eklenir; bu vakanın varsayımıdır.
- **Koşul:** kol, beş yolun her birinde hem geç mağaza emrinde hem geç online emirde aynı yoldaki Lumoda'yı
  aşmıyorsa geçer. Birinin fazlası öbürünün azıyla kapanmaz.
- **Bekleme ve sıkışıklık:** motor beklemeyi saate katmaz; turları geciktirmek sıkışıklığı ve saati iş
  azalmadan da düşürebilir. Bu yüzden her ölçüm `bekleme_saat`, `ortalama_aktif` ve `sikisiksiz_saat` de verir.
- **Pencere:** emirler doğal toplama gününe göre kesilir (son vardiyadan sonra düşen online sipariş ertesi günün
  işidir). Pencerenin her günü ölçülür. Kalibrasyon 2023, yalnız yol 0; manşet 2024–2025, beş yol.

Tasarım belgesi `docs/superpowers/specs/2026-12-22-depo-toplama-design.md`'dir (`docs/` ayrı depodur).

## Kod

1. `sabitler.py`, `ayar.py`: kapsam, varsayımlar ve kolun ayarı.
2. `girdi.py`: doğal gün ve `KolGirdisi`; kolların gördüğü tek kapı.
3. `plan.py`: Lumoda'nın turları ve satır dizilişinden plan tablosu.
4. `yurume.py`, `sira.py`: en kısa tur (Ratliff–Rosenthal, turlar üstünde topluca) ve K1.
5. `gruplama.py`: grupları plana çeviren ortak adım ve K2.
6. `yakinlik.py`: dalga takvimi, havuzlar, tasarruf yöntemi ve K3.
7. `kesim.py`: kesime göre dalgalar, öncelik ve K4.
8. `yerel.py`: grupların yerel araması (sipariş taşı, değiştir) ve K5.
9. `tam.py`: en çok 10 siparişlik havuzda tam çözüm (PuLP/CBC), K3 ve K5'in ona uzaklığı.
10. `kollar.py`: kol kaydı ve K0.
11. `olcu.py`: pencereyi okuma, ölçüm, ölçümün toplanabilir kırılımı, geç koşulu ve manşet kuralı.
12. `parca.py`: pencereyi yarım aylık parçalarda planlayıp ölçmek; sonuç bütün pencereninkiyle aynıdır.
13. `kalibrasyon.py`: ayar seçme kuralı.
14. `kosucu.py`: blokları süreç havuzunda koşar, sonuçları saklar.
15. `hikaye.py`: hikâyenin sahnesi ve demo dosyası.
16. `oncelik.py`, `sonradan.py`: manşet görüldükten sonra denenen kuyruk öncelikleri; manşete girmez.
17. `rapor.py`, `sayi_denetimi.py`: yazılardaki bütün sayılar ve denetimleri.
18. `senaryolar.py`: sitedeki demonun dosyası (`python senaryolar.py`; girdisi `cikti/demo.json`).

Kol modülleri gizli gerçeği ve ölçümü görmez: `tests/test_sizinti.py` içe aktarmaları ve yasak adları (docstring
dahil) kilitler; `perakende_veri`'den yalnız `perakende_veri.lojistik.sabitler` alınır.

## Kurulum

Windows, vaka dizininden (`vakalar/depo-toplama`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.2 pandas==2.3.3 duckdb==1.5.5 pyarrow==25.0.1
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ".[dev]"
```

`pulp==3.3.2` `pyproject.toml`'dadır. Katman `veri/cikti/v4_lojistik/` altındadır
(`python -m perakende_veri.lojistik.uret`).
`python -c "import perakende_veri.lojistik as l; print(l.__file__)"` bu depoyu göstermelidir.

## Koşu

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m toplama_opt.kosucu kalibre manset duyarlilik sinir ucyil tam sonradan olc
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py
```

Günlük `cikti/kosu.log`'dadır. Yarıda kalan koşu aynı komutla kaldığı yerden sürer; `--isci` süreç sayısıdır
(varsayılan 6). Kol ya da ölçüm kodu değişince önbellek kendiliğinden eskir.

## Testler

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q          # hızlı, oyuncak veri
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q -m veri  # TAM katmandan pencereler
```

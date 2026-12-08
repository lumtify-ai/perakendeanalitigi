# Rota optimizasyonu

Lumoda'nın pazartesi mağaza teslimatlarını aynı mal, aynı gün ve aynı pencerelerle daha ucuza
taşımak ("Pazartesi Seferleri" dizisi, 6 yazı). Vaka lojistik katmanının (`perakende_veri.lojistik`)
üstünde durur, onu değiştirmez. Altı kol bir merdivendir; her basamak öncekinin üstüne bir karar ekler:

- `K0` Lumoda: yayımlanan plan (`lumoda_rota`); taban çizgisi.
- `K1` Sıra: Lumoda'nın seferleri, sefer içinde km'yi en kısa yapan sıra.
- `K2` Pencere: aynı seferler; kalkış, planda her durağın teslimi pencere kapanışından en az güvenlik payı
  önce olan en geç saat; payı bozan durak öne alınır.
- `K3` Birleştirme: tek duraklı seferlerden tasarruf yöntemi (Clarke-Wright); birleşme koşulları yük, plan
  riski (pay 0'da geç durak), haftalık sürüş sınırı ve planlanan TL.
- `K4` Araç: K3 + Lumoda'nın parsiyel teslimatı birleşmeye aday + araç tipi ve öz/kiralık filo seçimi.
- `K5` Birleşik: K4'ün günü üstünde yerel arama (taşı, değiştir, sefer içi 2-opt; en çok `YEREL_TUR` tur).

Kapsam yalnız pazartesi teslimatları ve DEPO'dur; pazartesi dışı Lumoda'nın kuralıyla kalır. Kollar gizli
gerçeği görmez (`KolGirdisi`); planlar `perakende_veri.lojistik.olc` ile beş yolda (yol 0 = yayımlanan dünya)
ölçülür. Güvenlik payı yalnız 2023 pazartesilerinde (52), yalnız yol 0'da seçilir; manşet 2024–2025
pazartesileridir (105), beş yol, ayar değişmez. **Koşul:** kol, beş yolun her birinde geç sayısı aynı yoldaki
Lumoda'nınkini aşmıyorsa geçer; geç kalmaya TL bedeli konmaz. Manşet, koşulu geçen en ucuz kolun yol başına
eşleşik TL farkının medyanıdır.

Tasarım belgesi `docs/superpowers/specs/2026-12-07-rota-optimizasyonu-design.md`'dir (`docs/` ayrı depodur).

**Ölçülen sonuç** (manşet, yol medyanı; `cikti/rapor.txt`):

- Koşulu beş yolun hepsinde geçen kollar K1 ve K2; manşet kolu **K2 Pencere** (güvenlik payı 300 dk):
  Lumoda'dan −1,27 M TL (−%1,61), pazartesi başına −12.048 TL; geç 560 → 358. Seferler ve araçlar Lumoda'nın;
  farkın tamamına yakını sürücü saatinden.
- K3, K4 ve K5 hiçbir yolda geçemiyor. K5 −6,85 M TL (−%8,71) ama geç 719; Lumoda'yı yol başına 137–193
  geçle aşıyor. K3 −%7,99, K4 −%7,90: parsiyeli kendi araca almak (K4) K3'e ölçülen bir şey eklemiyor (R17).
- Gözlenen: planın zamanında dediği teslimat yolda geç kalabiliyor; neden olduğunu tek bir sayıyla
  gösteremiyoruz. 2023'te yol 0'da seçilen 60 dk'lık pay sonraki yıllarda tutmuyor (yol 0 geç, Lumoda / K3 /
  K5: 2023 318 / 312 / 315, 2024 323 / 332 / 349, 2025 221 / 320 / 365); son yılda Lumoda'nın geçi düşüyor,
  iki yönteminki o kadar düşmüyor. K2 bütünde geçi azaltıyor ama Antalya'da kalkışı geciktirip planın payını
  daraltırken yolda geçi artırıyor. K3'ün planında geç yok; yolda geçler turun sonraki şehirlerinde
  toplanıyor. Planın payı yolun payı değil (R34, R43).
- EĞRİ (K5, manşet günlerinde, hiçbir nokta manşet seçmez): pay 180 dk'da 5/5 yolda geçiyor ve −%8,20.
- Optimuma uzaklık (güvenlik payı 0'da, 6–12 teslimatlık 20 örnek, Akdeniz ve Ege): K5 tam modelin ortalama
  %4,1 yakınında; 20/20 örnek optimal çözüldü, K5 9'unda pahalı, en çok %21,5.

Yazıların ve demonun bütün sayıları `cikti/rapor.txt`'te basılıdır; `sayi_denetimi.py` bunu zorlar. Yazıların
sözle kurduğu olgular da (yöntem tanımları, sahneler) raporun bir satırına dayanır (R42).

## Okuma sırası

1. **`cikti/rapor.txt`**: dizinin tek doğruluk kaynağı. Bölümleri: KEŞİF, LUMODA, MALİYET, PARAMETRELER,
   KALİBRASYON, ANA TABLO, YOLLAR, MANŞET, YILLAR, KALEMLER, K1–K5 (her kolun yöntem satırı ve yazının
   olguları), BAĞLAYICI BOYUT, EĞRİ, OPTİMUMA UZAKLIK, SAHNE, DEMO, 157 GÜN, SINIRLAR, KORUNUM. Manşet
   sayıları yol medyanıdır; yol 0 sayıları "yayımlanan veride" diye etiketlenir.
2. **Yazılar** (`site/src/content/yazi/depo-lojistik/rota-optimizasyonu/`), sırayla:
   - `leventin-pazartesisi`: hikâye. Levent'in tablosu, rampada Deniz, Antalya, Erzurum'un faturası, Pars.
   - `bir-seferin-maliyeti`: seferin ve parsiyelin faturası, Lumoda'nın kuralı, ölçü ve koşul.
   - `sira-ve-pencere`: K1 ve K2; güvenlik payı ve Antalya.
   - `sehirleri-birlestirmek`: K3; geçin seferde birikmesi, Antalya–Kemer ve Fethiye.
   - `arac-ve-yukleme`: K4; bağlayan boyut palet, parsiyel mi kamyon mu.
   - `karari-kim-verir`: K5, manşet, planın payı ile yolun payı, EĞRİ, optimuma uzaklık, demo bağlantısı
     ve Lumtify köprüsü.
3. **Kod**, veri akışının sırasıyla (`rota_opt/`):
   1. `sabitler.py`, `ayar.py`: parametreler (raporun PARAMETRELER bölümü) ve kolun ayarı.
   2. `girdi.py`: `KolGirdisi`; kolların gördüğü tek kapı.
   3. `zaman.py`: planlanan çizelge (motorun algoritması, bütün çarpanlar 1), en geç kalkış, plan TL'si.
   4. `sira.py` (K1), `pencere.py` (K2), `birlestirme.py` (K3), `arac.py` (K4), `yerel.py` (K5); `kollar.py`
      kaydı.
   5. `denetim.py`: plan denetimi (`GecersizPlan`); kapasite ve sürücü ihlali ölçümden önce yakalanır.
   6. `olcu.py`: beş yolda ölçüm ve geç sayısı (pencere ihlali ∪ gün kayması ∪ parsiyele itilen).
   7. `kalibrasyon.py`: 2023, yol 0; ölçücüyü argüman olarak alır, manşet günlerini göremez.
   8. `tam.py`: PuLP/CBC tam modeli, yalnız küçük örneklerde (optimuma uzaklık).
   9. `kosucu.py`: önbellek, süreç havuzu ve koşu blokları; `hikaye.py`: yazıların olguları.
   10. `rapor.py`, `senaryolar.py` (demo), `sayi_denetimi.py`.

Kol modülleri gizli gerçeği ve ölçümü görmez: `tests/test_sizinti.py` içe aktarmaları ve yasak sütun
adlarını (docstring dahil) kilitler; kol modülleri `perakende_veri`'den yalnız `perakende_veri.lojistik.sabitler`'i
alır (R4).

## Kurulum

Windows, vaka dizininden (`vakalar/rota-optimizasyonu`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.2 pandas==2.3.3 duckdb==1.5.5 pyarrow==25.0.1
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install --no-deps -e ../../veri
.venv/Scripts/python -m pip install -e ".[dev]"
```

`pulp==3.3.2` `pyproject.toml`'dadır. Katman `veri/cikti/v4_lojistik/` altındadır
(`python -m perakende_veri.lojistik.uret`); `LojistikVeri.oku().tohum == 2027` olmalıdır.
`python -c "import perakende_veri.lojistik as l; print(l.__file__)"` bu depoyu göstermelidir.

## Testler

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q          # hızlı, oyuncak veri
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q -m veri  # TAM katman
```

## Üretim sırası

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python -m rota_opt.kosucu kalibre manset tum157 egri tam olc
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py      # site/src/data/senaryolar/rota-optimizasyonu.json
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py   # yazılardaki her sayı raporda mı
```

Sıra bağlayıcıdır. `kalibre` ayarları `cikti/kalibrasyon.json`'a yazar, `manset`, `tum157` ve `egri` onları
okur; `tam` `cikti/tam.json`'u yazar; `olc` kol koşmaz, önbellekteki planları ölçer, sahneyi, yazıların
olgularını ve demoyu kurup `cikti/kosu.json`'u yazar. `rapor.py` ve `senaryolar.py` yalnız `kosu.json`'u okur
(veri okumaz, kol koşmaz); yazılar ve demo dosyası raporu okur.

Uzun koşu ayrık bir süreçte, yaklaşık 10 işçiyle koşulmalıdır (R31; yalnız süreç, iş parçacığı değil:
`tam.tam_coz` çalışma dizinini değiştirir). Günlük `cikti/kosu.log`'dadır.

**Ölçülen süreler** (12 çekirdek, 10 işçi; 3 sa 04 dk duvar saati, ~30 sa CPU):

| blok | plan | CPU | duvar |
|---|---:|---:|---:|
| `kalibre` | 1.976 | 12,4 sa | 75,5 dk |
| `manset` | 630 | 2,0 sa | 12,8 dk |
| `tum157` | yeni plan yok | | 0,4 dk |
| `egri` | 840 | 15,5 sa | 93,8 dk |
| `tam` | 20 örnek | | 1,0 dk |
| `olc` | | | 0,4 dk |

Örnek gün: K5, 2023-10-09'u tek süreçte 14,1 sn'de planlar (kalkış taramasının sonucu değiştirmeyen
hızlandırmasından önce 36,9 sn; R32). Tepe bellek: işçi 140 MB, ana süreç 287 MB (son `olc`).

## Önbellek

`cikti/` ve `.venv/` git dışıdır.

- Plan gün başınadır: `cikti/planlar/<plan anahtarı>/{kol}_{ayar.kimlik}_{YYYYMMDD}.parquet` (3.446 günlük
  plan). Plan anahtarı kol modüllerinin ve `perakende_veri.lojistik.sabitler`'in kod özeti ile katmanın
  `meta.json` sha256'sıdır; kol kodu değişirse bütün planlar yeniden kurulur. Her plan yazılmadan önce plan
  denetiminden geçer; yarım dosya kalmaz, öldürülen koşu kaldığı yerden sürer.
- Ölçüm: `cikti/olcum/{sha}_y{yol}.json` (planın içeriği, gün kümesi, ölçüm kodu ve veri kimliği).
- `kosu.json` ve `kalibrasyon.json` kol, ölçüm, koşucu ve kalibrasyon kodunun özetini ve katmanın `meta.json`'unu
  taşır; `rapor.py` eskiyse çıkış 1 verir, tek satır basmaz. `tam.json` `tam` ve `blok_tam` kodunun özetini
  taşır; `olc` eskisini okumaz.
- Yalnız rapor ya da yazı değişikliği için koşu gerekmez: `rapor.py` `kosu.json`'dan saniyeler içinde basar.
  Yazıların olgusu (`hikaye.py`) değişirse yalnız `olc` bloğu yeniden koşulur (önbellekten; son koşuda 0,4 dk).

## Sınırlar

- Yalnız pazartesi teslimatları ölçülür; pazartesi dışı Lumoda'nın kuralıyla kalır. Kaynak yalnız DEPO; teslim
  günü, sıklık ve depo hazırlık saati değişmez.
- Parsiyelin zaman modeli yok: parsiyel teslimatın geç kalıp kalmadığı ölçülmez; Lumoda'nın rotalı gönderdiğini
  parsiyele itmek geç sayılır.
- Geç kalmaya TL bedeli konmadı; geç sayısı ayrı bir koşuldur.
- Araç kimliği pazartesiler arasında taşınmaz: her pazartesi tek dalga; haftalık sürüş sınırı sefer başına
  sınanır.
- Kalibrasyon yalnız güvenlik payında (R30), yalnız 2023'te ve yol 0'da; manşet örneklem dışıdır. EĞRİ manşet
  günlerinde ölçülür ve bir ayar seçmez.
- Optimuma uzaklık planlanan maliyetle, güvenlik payı 0'da ve uzak bölgelerin küçük örneklerinde; ölçülen TL
  değildir. OR-Tools ya da hazır VRP çözücüsü yok; PuLP/CBC yalnız bu örneklerde.

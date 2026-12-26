# Ağ tasarımı

Lumoda Gebze'nin yanına ikinci bir tesis açmalı mı: ne kadara mal olur, malı kaç gün erken ulaştırır, o gün kaç liralık
satış getirir ("Ağ Tasarımı" dizisi)? Vaka lojistik katmanının (`perakende_veri.lojistik`) üstünde durur; katman ve yan
vakalar değiştirilmez.

**Sonuç.** 2024–2025, yılda milyon TL, on yolun medyanı. Parsiyelin kazancı iki koşula bağlıdır: firma söz verdiği gün
getirir, tarifesi bugünkü kalır.

- **Tesis açmadan, yalnız kuralı düzeltmek** (A2: her seferden önce kamyonla parsiyelin fiyatını karşılaştır) faturayı 55,7'den
  39,0'a indiriyor (−%30,0). Manşet budur; 2023'te seçildi.
- **İkinci tesisli sekiz ağın sekizi de** faturada A2'den pahalı (+5,0 … +23,4), on yolun onunda. Veri
  setinin gün kuralıyla (kuş uçuşu 300 km'ye kadar bir gün) İzmir hiç gün kazandırmıyor: tesisi 314 km, Ankara'nınki 281 km.
  En çok kazandıran Adana ortalama 0,42 gün.
- **Satış sayılınca** Ankara ve Adana'nın altı ağı önceden yazılmış ölçümde A2 ile **berabere**: fark yoldan yola yön
  değiştiriyor. Sonucu gördükten sonra eklenen iki okumada (aynı koşunun 2023 yılı; devamlı siparişleri sabit tutan "aynı mal")
  altısı da pahalı. Bu iki okuma aktarmada hızın getirisini az gösterebilir, depolarda sapmanın yönü bilinmez; önceden
  yazılmış hükmün yerine geçmezler. Üçünün hiçbirinde A2'den ucuz ağ yok.
- **Malı parsiyele geçen 23 mağazaya mal hep bir gün geç gelirse** 16,7'lik kazançtan geriye, aynı sırayla, 7,55, 13,89 ve
  15,13 kalıyor. İlkinde on yolun üçünde kazanç hiç kalmıyor.

| kol | ne |
|---|---|
| `A0` Lumoda | tek depo; 830 km'ye kadar kamyon, ötesi parsiyel. Yayımlanan kayıt, birebir |
| `A1` Sınır | tek depo; sınır 500 km (2023'te seçildi) |
| `A2` Yüke göre | tek depo; her seferde ucuz olan |
| `A3` İzmir aktarma, `A4` Ankara aktarma, `A5` Ankara depo, `A6` Adana depo | A2'nin kuralıyla ikinci tesis. `_hiz`: mağaza malı en erken ulaştıran tesise; `_maliyet`: şehir en ucuza götürene |

Ankara aktarma veride yoktur, bizim varsayımımızdır. Aday olmayan kontroller: bugünkü kuralla tesis (`A3x` … `A6x`), birden çok
tesis (`coklu_*`), geriye bakınca (`geriye`), bütün mağazalara 1 ve 3 gün, geciken parsiyel, tarife ve hacim ızgaraları, Rota
Optimizasyonu'nun yöntemiyle pazartesiler.

**Sınırlar.** İki tarife de veri setinin varsayımıdır; oran değil yöntem taşınır. Parsiyelin geliş saati, hasarı ve kaybı
veride yok. Satış simülasyonu iki deponun stoğunu tek havuz sayar: depoların satış etkisi, siparişi motorun verdiği iki ölçümde
üst sınırdır. Lumoda haftada bir, dört haftalık hedefle dağıtır; daha az stokla çalışan zincirde bir gün daha değerli olabilir.
Çalışmayan kamyonun gideri hesapta sıfıra iner; boşalan giderin %63,1'i kısılamazsa kazanç biter. Tamamı raporun SINIRLAR
bölümündedir. Aktarmaların gün kazandırıp kazandırmaması 300 km çizgisine bağlıdır: raporun BİR GÜN KAÇA bölümünde "Gün çizgisi".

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
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py                  # site/src/data/senaryolar/ag-tasarimi.json
```

Aynı mal ölçümü manşetten sonra eklendi: devamlı ürünlerin siparişleri her senaryoda bugünkü ağınkiyle aynı tutulur. Sonucu
(`cikti/ayni_mal.json`) yoksa raporun AYNI MAL bölümü "bekliyor" der, gerisi çıkar; varsa koşu kayıtları da (`cikti/ayni_mal/`)
yerinde olmalıdır. `rapor.py` kol koşmaz; veri setinden yalnız "Gün çizgisi" için uzaklıkları ve teslimatı okur (`gun_cizgisi.py`).
Girdilerinden biri eskiyse ya da bir korunum denetimi tutmazsa hiçbir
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

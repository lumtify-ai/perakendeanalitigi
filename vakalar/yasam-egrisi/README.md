# Yaşam eğrisi

Lumoda v4 sentetik verisinde ürün yaşam eğrisi vakası: yayımlanan satıştan yaşam eğrisini öğrenmek ve
v4 motorunda aynı malla ölçmek. Beş eğri kolu (`E0` ham satış, `E1` sitenin bugünkü yöntemi, `E2a`
katmanlı bağ, `E2b` maruziyeti sıfıra uzatma, `E3` gizli gerçeğin eğilimi = kahin) iki sezonda ve beş
talep yolunda **doğrulukta** yan yana koşuldu; **parada** bunların dördü koşuldu (`E0` para kolu
değildir: naif yol, yayımlanacak öneri değil — raporun kendi ikinci satırı). Para zincirine eğri
İndirim Takvimi vakasının `opt` koluna enjekte edilerek girdi ve kararın kuralı hiç değişmedi.

**Ölçülen sonuç.** Doğrulukta kahin tanım gereği hatasız. Parada kahin, bugünkü yöntemin **altında**:
iki sezon toplamında yol medyanı −2,72 M TL, beş yolun beşinde aynı yönde. Aynı kol daha çok indirim
TL'si üretiyor, sezon çıkışında daha az mal ve daha az ölü stok bırakıyor (yol 0: 313,03 → 334,90;
294.832 → 280.250; 145.028 → 134.921). Yani doğruluk sıralamasından para sıralaması çıkmıyor; eğriyi
doğru okumanın karşılığı ölçüte göre işaret değiştiriyor. Eğriyi hiç tüketmeyen `kural` kontrol kolu
kahini beş yolun beşinde geçiyor.

Bütün sayılar `cikti/rapor.txt`'te (700 satır) basılı; yazılar ve demo dosyası sayılarını **yalnız**
oradan alır ve `sayi_denetimi.py` bunu zorlar.

## Okuma sırası

1. **`cikti/rapor.txt`** — dizinin tek doğruluk kaynağı. Bölümler: KEŞİF, DOĞRULUK, SAHNE,
   AYRIŞTIRMA, PARA, KONTROL, SINIRLAR. Sonundaki SINIRLAR bloğu on maddede neyin ölçülmediğini
   sayar; rapora bakmadan önce okunacak yer orası.
2. **Yazılar** (`site/src/content/yazi/range-plan/yasam-egrisi/`), sırayla:
   `pelinin-kazagi` (hikâye: eğri "hâlâ satar" dedi, satmadı) · `karar-nasil-verilir` (eğri hangi
   kararlara giriyor, bu vaka hangisini ölçüyor, kahin neden kurulabiliyor) · `egriyi-satistan-okumak`
   (stoklu gün, karakter bölmesi, eşleşmiş zincir; `E0` ↔ `E1`) · `neden-yanlis-okuyoruz` (gerçeğin
   bileşimi; neden hatanın yeri söylenemiyor) · `egriyi-duzeltmek` (maruziyet, `E2a`, `E2b`, ablasyon,
   sınır) · `basari-nasil-olculur` (para, kontrol kolu, dizinin bulgusu).
3. **Kod**, veri akışının sırasıyla: `yasam_egrisi/sabitler.py` → `kayit.py` (kayıt ve ham tablo) →
   `maruziyet.py` (kardeş stoksuzluğu) → `egri.py` (dört yayımlanan-veri kolu) → `hakem.py` (gizli
   gerçek, `E3`) → `olcutler.py` (doğruluk, ayrıştırma, bedel) → `oyun.py` (ızgaralar) → `analiz.py`
   (keşif ve maruziyet dağılımı) → `hikaye.py` (sahne seçimi) → `rapor.py` (basım ve korunumlar) →
   `senaryolar.py` (demo JSON).

`egri.py` ve `maruziyet.py` **yalnız yayımlanan veriyi** görür; bunu `tests/test_sizinti.py` alt
süreçte içe aktarma grafiğiyle kilitler. Gizli gerçek yalnız `hakem.py`'de okunur.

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

**Veri.** `veri/cikti/v4/perakende.duckdb` (ya da `PERAKENDE_V4_DB`). Bu dosya depoda yoktur, ~219 MB
ve `perakende_veri` ile üretilir.

**Önbellek.** Vaka kendi `cikti/kosular`'ına yazar; markdown'ın `cikti/`'sına dokunmaz. Markdown ızgarası
koşulmuşsa yol-Lumoda koşuları, öğrenme önbelleği ve `kalibrasyon.json` oradan kopyalanır
(`yasam_egrisi.ortam.onbellek_devral`); yoksa bu eksik raporlanır ve koşular sıfırdan simüle edilir.
Devir "varsa atla" biçiminde çalışır: var olan dosya üzerine yazılmaz. Devralınan anahtar markdown
**kodunun** özetini taşır — markdown değişirse anahtar değişir ve koşular yeniden simüle edilir.

**Yayımlanan koşuda devir hiç kullanılmadı.** Bu makinede `vakalar/markdown/cikti` yalnız
`kalibrasyon.json` taşıyor; `kosular` ve `ogrenme` yok. Yani yukarıdaki iki daldan ikincisi
gerçekleşti: eksik raporlandı ve 55 TAM koşunun hepsi sıfırdan simüle edildi (aşağıdaki süreler bu
koşumun süreleri). Kalibrasyon da devralınmadı; bu vakanın kendi `cikti/kalibrasyon.json`'u
("varsa atla" dalı) TAM ölçekte kendi ızgarasıyla ölçüldü, markdown'ınki KÜÇÜK ölçektir. Rapordaki
hiçbir sayı markdown'ın önbelleğinden gelmiyor. Devrin kopyalama yolu bu yüzden gerçek bir devirle
hiç sınanmadı ve `test_ortam.py`'nin iki testi kalıcı olarak atlanıyor.

## Üretim sırası

    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yasam_egrisi.oyun dogruluk  # cikti/oyun.json
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yasam_egrisi.oyun para      # cikti/oyun.json
    PYTHONIOENCODING=utf-8 .venv/Scripts/python analiz.py                      # cikti/analiz.json
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yasam_egrisi.hikaye         # cikti/sahne.json
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py                       # cikti/rapor.txt
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py                  # demo JSON (rapordan)
    PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py               # yazıdaki sayılar

Sıra bağlayıcıdır: `rapor.py` veri okumaz, yalnız `cikti/`'daki JSON'ları okur, bu yüzden ondan önce
`oyun`, `analiz.py` ve `hikaye` koşmuş olmalı. `senaryolar.py` ve yazılar da raporun kendisini okur.

**Ölçülen süreler** (bu makinede, önbellek boşken):

| Adım | Süre | Ne koşuyor |
|---|---|---|
| `oyun dogruluk` | 2 sa 6 dk | 5 yol × 2 sezon × 11 kol; öğrenme önbelleğini de kurar |
| `oyun para` | ~4 saat | 55 TAM koşu: 5 yol × (Lumoda + 2 sezon × (4 `opt` + `kural`)) |
| `analiz.py` | dakikalar | tek DuckDB oturumu; keşif tabloları ve maruziyet dağılımı |
| `hikaye` | dakikalar | sahne adaylarını gerçek veride ölçer |
| `rapor.py` | 2,58 sn | veri okumaz; 3.309 korunum denetimiyle basar |
| `senaryolar.py`, `sayi_denetimi.py` | 0,13 sn ve 0,13 sn | raporu okur, hesap yapmaz |

Son iki satırın üç betiği birer koşumda ölçüldü (tekrar edilmedi); ilk dördü yayımlanan koşunun
süreleri. Tabloda tahmin yok.

Önbellek dolu bir makinede ızgaralar yeniden simüle etmez. Diskte tuttuğu yer küçük değil: `cikti/`
bugün ~13 GB (`kosular` 11 GB, `ogrenme` 1,7 GB, `kucuk` 624 MB, `hakem` 73 MB). `cikti/`
`.gitignore`'dadır.

`cikti/rapor.txt` dizinin tek doğruluk kaynağıdır: demo dosyası (`senaryolar.py`) ve yazılar
sayılarını oradan alır, `sayi_denetimi.py` bunu zorlar. Hikâyenin sahnesi
`yasam_egrisi.hikaye.sahne_adaylari()` ile seçilir (ölçüm tarafı: gizli gerçeği okur);
`python -m yasam_egrisi.hikaye` seçilen sahneyi, evre 2 haftalarını ve sahnenin Kazak havuzundaki
yerini `cikti/sahne.json`'a yazar ve raporun SAHNE bölümü oradan basılır (rapor veri okumaz).

**Sahne değişirse.** SAHNE bölümünün dört korunumu sahnenin bugünkü biçimine bağlıdır
(`rapor.SAHNE_KIRILGAN`; raporun "sahne değişirse ne olur" bloğu sebepleriyle basar): evre 2'de tek
bir stoksuz hafta ya da ham değerlerle basılan hücrelerin ayrışması onları meşru olarak düşürür.
Düştüklerinde `korunum()` patlar ve **bütün** `cikti/rapor.txt` basılmaz — yalnız o bölüm değil, demo
ve yazıların sayı denetimi de onunla durur. Bu bilinçli: yeni sahne seçildiğinde rapor sessizce
yanlış basmaz, hiç basmaz ve kararı bir insan verir.

## Testler

    .venv/Scripts/python -m pytest tests -q -m "not yavas and not veri"   # hızlı takım: 353 test
    .venv/Scripts/python -m pytest tests -q                               # gerçek veri testleri dahil

Windows konsolunda `PYTHONIOENCODING=utf-8`. İşaretler: `veri` (gerçek v4 verisi), `yavas` (dakikalar
süren koşu). Hızlı takım bu makinede 4–9 dakika sürüyor (ölçülen iki koşum: 4 dk 11 sn ve 8 dk 31 sn;
fark `cikti/` önbelleğinin sıcaklığından) ve 14 test seçimden düşüyor. Gerçek veri testleri
`PERAKENDE_V4_DB` ister.

**Temiz bir kopyada altı test gerekçeli atlanır.** `cikti/` `.gitignore`'da olduğu için depodan yeni
klonlanmış bir kopyada ölçümün çıktıları yoktur ve onlara bakan testler `skipif` ile düşer. Ölçülen
sayı (hızlı takım, boş `cikti/` ile koşuldu): **6 atlanan**. Raporu okuyan üç demo testi —
`test_demo_degerleri_rapordan`, `test_demo_kartlari_dogru_sutundan`,
`test_demo_yeniden_uretilebilir` — ve ölçülen kaydı okuyan üç rapor testi —
`test_sahte_kayit_gercegin_sekliyle_ayni`, `test_gercek_rapor_korunumlari_gecer`,
`test_korunum_tabani_gercek_sayimdan`. Gerçek veri testleri de koşulursa `veri` işaretli
`test_sahne_kaydi_adaylarin_ilkini_tasiyor` eklenir ve sayı yediye çıkar.

Atlama sessiz değil: her gerekçe neyin **denetlenmediğini** adıyla söyler ve varsa yerine ne koştuğunu
yazar (ör. tür tabanı ölçülen rapordan doğrulanmasa da tür sayısı her koşumda `KORUNUM_TUR_SAYISI`
ile tam eşitlikte sınanır). Bu güvenceleri geri getirmenin yolu raporu üretmektir: `cikti/oyun.json`
elde varsa `analiz.py` + `hikaye` + `rapor.py`, yoksa yukarıdaki üretim sırasının tamamı.

**Korunum sayısı bir bakım yüküdür.** `rapor.KORUNUM_TUR_SAYISI` bugün 154 (3.309 örnek; raporun
kendi zorladığı taban 153 tür / 3.040 örnek). Bu kasıtlı: raporun bastığı her yeni sayı bir korunum
borcu getiriyor, çünkü basılan değerin başka bir yoldan yeniden kurulabildiği denetlenmeli. Tür
sayısı düşerse `korunum()` patlar ve rapor **hiç** basılmaz. Yani bir satır eklemek ucuz değil; bu
vakanın fiyatı bu ve küçültmüyoruz. Türlerin yalnız 84'ü bağımsız kimlik (iki ayrı yoldan üretilmiş
değerin karşılaştırması); gerisi aralık tripwire'ı, kayıt sağlaması, ölçülen okuma ve sıkı tekrar.

**Korunumun ısırdığı mutasyonla gösterilir.** `araclar/` altındaki yedi koşucu, defterdeki mutasyon
gösterimlerinin aracıdır: her mutasyonu uygular, koruduğu testi koşar, dosyayı geri yazar
(`PYTHONIOENCODING=utf-8 .venv/Scripts/python araclar/mutasyon_g8f.py M32`). Kullanımı ve hangi
hedeflerin bugünkü kodda artık tutmadığı `araclar/README.md`'de.

## Sınırlar

Tam liste `cikti/rapor.txt`'in SINIRLAR bölümünde, on madde. En çok yanlış okunanlar:

- **Eğrinin biçimi bu veri setinde hediye.** Gizli gerçeğin eğilimi okunabildiği için kahin kolu
  kurulabiliyor. Gerçek hayatta kimsenin elinde yok; `E3` bir hedef değil, **doğrulukta** bir üst sınır.
- **Para yalnız bir karar zincirinde ölçüldü.** Eğri İndirim Takvimi'nin `opt` koluna enjekte edilir
  ve karar o vakanın kuralıyla verilir. Aynı eğri alım planında ya da tekrar siparişte farklı para
  üretir; bu rapor onu ölçmez.
- **Hatanın yeri ölçülmedi.** AYRIŞTIRMA gerçeğin bileşimini verir, kolun hatasının hangi bileşende
  olduğunu vermez: kollar tek bir eğri üretir ve hatayı bileşenlere paylaştırmanın dürüst yolu yok.
  Kola bağlı tek sayı yanlılıktır.
- **Maruziyetin sınırı.** Option'ın kendi bedenlerinin stoksuzluğu maruziyete girmez (o, hücrenin
  kendi sansürü) ve maruziyetten bağımsız ikame akışı **ölçülemez**. `E2a`/`E2b` sansürün izini
  arındırır, ikame akışını çözmez.
- **WAPE asimetriktir** (fazla tahmin sınırsız, eksik tahmin en çok 1 cezalanır), bu yüzden her
  karşılaştırma simetrik sütunla **birlikte** okunur ve tek ölçütle kol sıralaması kurulmaz.
- **Yollar bir dağılım değildir**: beş talep yolu aynı dünyanın beş çekilişi, güven aralığı değil.
  Rapor bu yüzden yol medyanını ve kaç yolda aynı yönde olduğunu basar — ve yol medyanı **farkların**
  medyanıdır, medyanların farkı değil.
- **Kalibrasyon düz.** `kural` kontrol kolunun α'sı seçildi, bulunmadı: en iyi ile ikinci arasındaki
  fark 0,28 M TL, yani %0,04.

İki bilinen boşluk kayda geçiyor. Birincisi, yazılar eğriyi besleyen kaynak sezonları sayıyor
(ölçülen kış için bir önceki kış; ölçülen yaz için kendinden önceki iki yaz — kodlarıyla AW23 ve
SS23 + SS24) ama bu demetler raporda kaynak olarak **basılı değil**; üç bağımsız yoldan
doğrulandı (`markdown/ogrenme.py` süzgeci, `markdown/tests/test_ogrenme.py` kilidi, gerçek DB
sorgusu), yine de "yazıdaki her sayı raporda" iddiasının kenarında bir delik. İkincisi, markdown'ın
koşu önbelleği bu makinede yok; `onbellek_devral`'ın kopyalama yolu bu yüzden gerçek bir devirle hiç
sınanmadı ve iki testi kalıcı olarak atlanıyor.

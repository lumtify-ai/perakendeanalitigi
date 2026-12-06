# SKU rasyonalizasyonu

Lumoda v4 sentetik verisinde sezon öncesi option kesme vakası ("Koleksiyonu Daraltmak" dizisi, 6 yazı).
Karar günü sezonun ilk siparişinin tedarikçiye verildiği gündür. O gün Collection'ın 210 option'ından
hangilerinin hiç mal almayacağına karar verilir. Beş kol aynı v4 motorunda, iki oyun sezonunda (kış, yaz)
ve beş talep yolunda koşulur:

- `lumoda`: hiçbir option'ı kesmez; taban çizgisi budur.
- `kural`: plana göre en alttaki %10'u keser (21 option).
- `model`: her option için taşırsam ↔ kesersem hesabını yapar ve **net = m·S − a·(q − S) − p·m·S** < 0
  olanları keser.
- `kahin_talep`: modelin hesabını gerçek taleple yapar.
- `kahin_pay`: modelin hesabını gerçek geçiş payıyla yapar.

Tasarım belgesi `docs/superpowers/specs/2026-12-05-sku-rasyonalizasyonu-design.md`'dir (`docs/` ayrı
depodur).

**Ölçülen sonuç.** Model iki sezonda ve beş yolun hepsinde hiçbir option'ı kesmiyor. Kol Lumoda'nın
kendisi oluyor: koşu anahtarı aynı, model − Lumoda tanım gereği 0. `kahin_pay` da hiç kesmiyor.

`kural` iki sezon toplamında yol medyanıyla −14,53 M TL kaybettiriyor (kış −6,84, yaz −7,52) ve beş
yolun hiçbirinde önde değil. Kestiği option'ların gerçek talebi planlarının 2,36–2,43 katı. Plan
küçük, ama option zayıf değil.

`kahin_talep` yalnız kışta kesiyor: dört yolda bir option, bir yolda iki. Kazancı yol medyanıyla +0,73 M TL ve beş
yolun beşinde önde. Yazda hiç kesmiyor.

Derinlik taramasında (%5 / %10 / %20) kural her derinlikte kaybettiriyor ve kayıp derinlikten hızlı
büyüyor.

Yazıların ve demonun bütün sayıları `cikti/rapor.txt`'te basılıdır. Yazılar ve demo dosyası sayılarını **yalnız** oradan
alır; `sayi_denetimi.py` bunu zorlar.

## Okuma sırası

1. **`cikti/rapor.txt`**: dizinin tek doğruluk kaynağı. Bölümleri şunlardır:
   - KEŞİF: adaylar, plan, karar anı ve görünen geçmiş; MOQ ve kapasite.
   - GEÇİŞ: geçiş payının kestirimi ile gerçeği.
   - KESME: kol × sezon × yol kesilen option sayısı.
   - MANŞET: kol − Lumoda, yol medyanı ve kaç yolda önde.
   - KÂHİNLER: neden neredeyse hiç kesmiyorlar.
   - TEŞHİS: kesen koşuların iç dökümü.
   - DERİNLİK: kuralın %5 / %10 / %20 derinlikleri.
   - SAHNE: hikâyenin iki option'ı.
   - DEMO: demo kartları.
   - SINIRLAR: ölçümün varsayımları.
   - KORUNUM: denetimler ve tazelik.

   Manşet sayılar yol medyanıdır. Sahne ve demo yol 0'dan basılır. TEŞHİS her yolu basar; yazılar yol
   0'ınkini kullanır ("yayımlanan veride").
2. **Yazılar** (`site/src/content/yazi/koleksiyon/sku-rasyonalizasyonu/`), sırayla:
   - `hangisini-cikaralim`: hikâye. Banu'nun listesi, Pelin'in planı, Pars'ın sorusu.
   - `kural-tabanli-yontem`: kuralın kendisi ve derinlik taraması.
   - `talep-nereye-gider`: geçiş payı ve stoksuzluklardan okunan kestirimi.
   - `kesmenin-hesabi`: iki dünya, model, iki kâhin ve hesabın eğilimleri.
   - `karar-nasil-verilir`: hangi option, ne zaman, kim, ne kadar derin; bütçe sabit mi.
   - `basari-nasil-olculur`: manşet, teşhis, demo ve Lumtify köprüsü.
3. **Kod**, veri akışının sırasıyla:
   1. `rasyonalizasyon/sabitler.py`
   2. `kaynak.py`: karar anına kadarki yayımlanan veri kapısı.
   3. `gecis.py`: stoksuzluklardan geçiş payı.
   4. `kural.py`
   5. `model.py`: `girdi_kur`, `degerle`, `carpan`.
   6. `hakem.py`: gizli gerçek; kâhinlerin tek kaynağı.
   7. `sarmalayici.py`: `Kesme`, kesilen option'ın mal hareketlerini süzer.
   8. `simulasyon.py`: koşu, anahtar ve önbellek.
   9. `olcutler.py`: katkı, teşhis ve sözleşmeler.
   10. `oyun.py`: ızgara, karar kayıtları, `olc`.
   11. `analiz.py`: keşif, geçiş ve kâhin değerlemesi.
   12. `hikaye.py` ve `senaryolar.py`: sahne ve demo.
   13. `rapor.py`
   14. `sayi_denetimi.py`

Karar modülleri (`kaynak`, `gecis`, `kural`, `model`) gizli gerçeği görmez. Bunu `tests/test_sizinti.py`
içe aktarma grafiğiyle kilitler. Kâhinin gizli girdisi yalnız `hakem`'den, `oyun` üzerinden argüman olarak
gelir. Modelin `Girdi.talep`'i her zaman None'dır.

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

Kütüphane sürümleri İlk Sevkiyat ve İndirim Takvimi vakalarının `.venv`'iyle aynıdır ve koşu önbelleğinin
anahtarındadır (`allocation.motor.SURUM_PAKETLERI`). Biri değişirse bütün koşular yeniden koşulur.

`perakende_veri` bu deponun `veri/` dizininden kurulur; `ilk_alim_carpani` parametresi oradadır.
`python -c "import perakende_veri; print(perakende_veri.__file__)"` bu depoyu göstermelidir.

**Veri.** Yayımlanan v4 veritabanı `veri/cikti/v4/perakende.duckdb`'dir; başka yerdeyse `PERAKENDE_V4_DB`
ortam değişkeniyle gösterilir. Bütün ızgara aynı değerle koşmalıdır, çünkü dosyanın parmak izi hem koşu
anahtarında hem yol 0 kararlarının kaynak kimliğindedir.

## Üretim sırası

    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m rasyonalizasyon.oyun izgara --blok yol0 --blok yollar --blok derinlik --olc
    PYTHONIOENCODING=utf-8 .venv/Scripts/python analiz.py          # cikti/analiz.json (koşmaz; TAM dünya kurar)
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py      # cikti/hikaye.json + site demo dosyası
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
    PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py   # yazılardaki her sayı raporda mı

Sıra bağlayıcıdır:

- `analiz.py` `oyun.json`'un koşularını okur.
- `senaryolar.py` sahneyi kural koşusunun teşhisiyle denetler.
- `rapor.py` veri okumaz, simülasyon koşmaz; yalnız `cikti/`'daki JSON'ları ve önbellekteki koşuları okur.
- Yazılar ve demo dosyası raporu okur.

Izgaranın üç bloğu vardır, toplam 65 koşu:

- `yol0`: yol 0'da Lumoda ve dört kol × iki sezon; 9 koşu.
- `yollar`: yol 1–4'te aynısı; 36 koşu.
- `derinlik`: kural %5 ve %20, beş yol × iki sezon; 20 koşu.

Hiç kesmeyen kolun koşusu yolun Lumoda koşusunun kendisidir; aynı anahtardır ve önbellekten okunur. Bu
yüzden 65 koşunun 40'ı ayrı dizindir.

**Ölçülen süreler** (bu makinede):

| Adım | Süre | Ne koşuyor |
|---|---|---|
| `oyun izgara … --olc` | 15.765 sn (~4 sa 23 dk) | 65 koşu. Yol 0'ın 4 ayrı koşusu önceki bir koşumdan (`yol0` bloğu) önbellekteydi; yani 36 yeni simülasyon ve 65 ölçüm. Ayrı koşulan her biri ~210–700 sn; sürecin tepe belleği ~8,9 GB; koşu başına ~153 MB önbellek |
| Aynı komutla yeniden ölçüm, önbellek dolu | 844 sn | 65 koşunun hepsi önbellekten, simülasyon yok; kayıtlar yeniden ölçülür |
| `analiz.py` | 340 sn | Keşif, geçiş, kâhin değerlemesi; TAM dünyayı bir kez kurar |

Önbellek tamamen boşken `yol0` bloğunun 4 ayrı simülasyonu da koşulur: `izgara_yol0.log`'da 213,2, 216,4,
226,2 ve 208,6 sn, toplam ~15 dk daha.

`rapor.py`, `senaryolar.py` ve `sayi_denetimi.py` hesap yapmaz; saniyeler sürer, ayrıca ölçülmedi.

## Önbellek ve tazelik

`cikti/` `.gitignore`'dadır. Izgara bitince `cikti/kosular` 5,9 GB (41 koşu dizini: ızgaranın 40'ı ve eski anahtarlı bir Lumoda), `cikti/yayimlanan` 835 MB
(yolların Lumoda koşularının yayımlanan biçimi), `cikti/girdiler` 104 MB (geçiş payı girdileri, Parquet).
Karar kayıtları `cikti/kararlar/`'dadır.

**Koşu anahtarı** (`simulasyon.hazirla`, koşmadan hesaplanır). Şunlardan kurulur:

- ad, parametreler, yol;
- sarılan yuvalar ve kesilen `option_id`'ler;
- tohumlar ve ölçek;
- İlk Sevkiyat kod özeti (v4 kodu dahil), v4 parmak izi ve kütüphane sürümleri;
- çarpan haritasının kimliği (`ilk_alim_carpani_kimligi`);
- bu paketin simülasyonu etkileyen kodunun özeti (`vaka_kod_ozeti`: `SIMULASYON_MODULLERI` ve ortak
  kapanışı).

Bunlardan biri değişirse koşu yeni bir dizine yeniden koşulur. Eski dizin silinmez; elle temizlenir.

**Karar kodu anahtarda değildir.** `KOSU_DISI` modülleri (`kaynak`, `gecis`, `kural`, `model`, `hakem`,
`olcutler`, `oyun`, `hikaye`, `rapor`) anahtara girmez. Kararın içeriği çarpan kimliğiyle girer: model aynı
çarpanı üretiyorsa koşu yeniden koşulmaz.

Karar kaydı (`cikti/kararlar/<ad>.json`) karar kodu özetini (`oyun.karar_kodu`), kaynak kimliğini ve yolun
Lumoda anahtarını taşır. Üçü de tutmazsa karar yeniden hesaplanır. Lumoda anahtarı ayrıca gerekir, çünkü
`kahin_talep`'in talebi yolun Lumoda koşusundan gelir.

`oyun.json`'daki her kayıt ölçüm kodu özetini (`oyun.olcum_kodu`, artı `OLCUM_SURUMU`) taşır. Ölçüm kodu
değişince kayıt yeniden ölçülür, koşu yeniden koşulmaz.

**Rapor tazeliği.** `rapor.py` eski bir girdiyle basmaz: stdout boş kalır ve çıkış kodu 1 olur. Eski
sayılan durumlar şunlardır:

- ızgaranın bir koşusu eksik;
- bir kayıt bugünkü ölçüm ya da karar koduyla ölçülmemiş;
- anahtarı bugünkü kodun, verinin ve sürümlerin anahtarı değil;
- koşu önbellekte yok;
- `analiz.json` bugünkü kodla ya da bu `oyun.json`'un koşularından üretilmemiş;
- `hikaye.json`'un `lumoda_anahtar`'ı yol 0 Lumoda'sınınki değil;
- bir korunum tutmuyor.

Yayımlanan raporun KORUNUM bölümü 709 denetimi ve koşuları ölçen kodların özetlerini basar: ölçüm kodu
02d4ba2c108e, karar kodu ad69ede14630, `analiz.json` e3d275b882ca.

`--taslak` eksiklerle biçimi gösterir. Çıkış kodu 2'dir ve çıktı `TASLAK` imini taşır; sayı denetimi bu
çıktıyı reddeder. Tam kural listesi `rapor.py`'nin notundadır.

## Testler

    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q          # hızlı takım, KÜÇÜK dünya
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m pytest -q -m veri  # yayımlanan v4 ile TAM (~4 dk, ~8 GB)

Hızlı takım 216 test; bu makinede bir koşumda 542 sn sürdü ve `veri` işaretli 7 test seçimden düştü. `-m veri` `PERAKENDE_V4_DB` ister. KÜÇÜK ölçeğin çıktıları `cikti/kucuk/`'tedir.

## Sınırlar

Tam liste `cikti/rapor.txt`'in SINIRLAR bölümündedir. En çok yanlış okunanlar şunlar:

- **Karmaşıklık maliyeti yok.** Numune, tasarım, katalog ve depo yönetimi Lumoda'da yoktur. Kesmenin bu
  kazancı ölçülmedi. Vaka kesmenin satış tarafını ölçer.
- **Geçiş payı üretecin varsayımıdır.** Tek tur geçer, yalnız aynı (mağaza, alt kategori, fiyat segmenti)
  grubunun içinde. Başka kategoriye, mağazaya ya da online'a geçiş yoktur.
- **Kesilen option çeşitte kalır.** Hiç mal almaz, ama çeşit genişliği değişmez. Kesmeye n^0,6
  büyümesinden bedava kazanç yazılmaz.
- **Kesilen option'a markdown uygulanmaz** (R16).
- **Tedarikçi seçimi ve kapasite sabittir** (R1). Kalanların ek alımı kapasiteyi aşamaz; boşalan kapasite
  kendiliğinden başka option'a dağıtılmaz, yalnız kolun kendi istediği ek alıma açıktır (`kural` hiç ek
  alım istemez; `kahin_talep`'in istediği her adet karşılandı). Kesilen bütçenin yeni bir option'a harcanması vakanın dışındadır.
- **Kalite reddi tedarikçiye döner** (R17) ve katkıda maliyet sayılmaz. Oran kollar arasında aynıdır.
- **Modelin bilinen eğilimleri** iki yöne çeker:
  - taşırsam tarafı planın üstündeki satışı (RPT'nin ek alımı) saymaz;
  - kesersem tarafı komşulara verilen ek adedin kalma riskini yok sayar;
  - geçiş payının kestirimi gerçeğin altında çıkar (GEÇİŞ: her yolda 17 alt kategorinin en az 16'sında);
  - pay alt kategori başına tek sayıdır, option'ın komşu sayısını bilmez.
- **Yollar bir dağılım değildir.** Beş talep yolu aynı dünyanın beş çekilişidir; güven aralığı değil.
  Manşet **farkların** yol medyanıdır.
- **Option hesabı bir tahmindir.** Kesilen tek option'ın TL değeri (komşuya geçen getiri eksi Lumoda
  katkısı) ölçülmez. Ölçülen fark bütün kesim listesi için vardır; option hesaplarının toplamıyla farkı
  SAHNE'de basılıdır. Tek bir option'a en yakın ölçüm, yaz sezonunda Şal'ın tek Collection option'ının
  kesildiği demo kartıdır: alt kategorinin ölçülen katkı farkı.

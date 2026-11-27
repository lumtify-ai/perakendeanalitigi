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

## Üretim sırası

    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yasam_egrisi.oyun dogruluk  # cikti/oyun.json
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yasam_egrisi.oyun para      # cikti/oyun.json
    PYTHONIOENCODING=utf-8 .venv/Scripts/python analiz.py                      # cikti/analiz.json
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yasam_egrisi.hikaye         # cikti/sahne.json
    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py                       # cikti/rapor.txt
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py                  # demo JSON (rapordan)
    PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py               # yazıdaki sayılar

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

    .venv/Scripts/python -m pytest tests -q -m "not veri"
    .venv/Scripts/python -m pytest tests -q                  # gerçek veri testleri dahil

Windows konsolunda `PYTHONIOENCODING=utf-8`. İşaretler: `veri` (gerçek v4 verisi), `yavas` (dakikalar süren koşu).

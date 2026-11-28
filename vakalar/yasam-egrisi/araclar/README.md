# Mutasyon koşucuları (K-A kanıt üreticileri)

Bu yedi betik, defterdeki ~60 mutasyon gösteriminin aracıdır. Her biri bir **mutasyon listesi**
taşır: `(ad, dosya, eski metin, yeni metin, test adı)`. Koşucu sırayla her mutasyonu uygular, o
mutasyonun koruduğu testi koşar, sonucu bir satır olarak basar ve dosyayı `finally` içinde eski
hâline **geri yazar**.

Neden burada: planın varlık sebebi K-A — "yayımlanan her iddianın dayandığı denetim, koruduğu kodun
kasıtlı bir mutasyonu altında düştüğü gösterilmelidir". O gösterimi üreten araç ürünle birlikte
gitmezse ne okur yeniden koşabilir ne de korunum ekleyecek sonraki kişi kuralı izleyebilir. Yer
`vakalar/yasam-egrisi/araclar/`: mutasyonladığı kodun yanında, ama `tests/` dışında — dosya adları
`test_` ile başlamadığı için pytest onları toplamaz.

## Bir mutasyonu koşmak

    cd vakalar/yasam-egrisi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python araclar/mutasyon_g8f.py M32   # yalnız M32
    PYTHONIOENCODING=utf-8 .venv/Scripts/python araclar/mutasyon_g8f.py       # dosyadaki hepsi

Çıktıda `DUSTU` beklenen sonuçtur: mutasyon testi kırdı, yani korunum gerçekten o kodu koruyor.
`GECTI !!` bir boşluktur — mutasyon gözlenmedi. `ATLANDI` hedef metnin bugünkü kodda bulunmadığını
söyler.

**Koşarken dosya gerçekten değişir.** Çalışma ağacı temiz olmalı; koşumdan sonra `git status` ile
doğrulayın. `mutasyon_g8.py`'nin M27–M29'u `yasam_egrisi/oyun.py`'yi hedefler; o dosyanın bayt
dokunulmazlığı ızgara önbelleğinin anahtarındadır, bu yüzden koşumun `finally`si kesilirse
(Ctrl-C'nin ötesi: süreç öldürülürse) dosyayı `git checkout` ile geri alın.

## Hedefi bugünkü kodda tutmayan mutasyonlar

Dal incelemesinin düzeltme dalgasında ölçüldü: 87 hedef metinden **67'si** bugünkü kodda duruyor,
**20'si** tutmuyor ve `ATLANDI` basıyor. Tutmayanların 19'u bu dalın kendi geliştirme tarihinde
eskidi (`rapor.py` mutasyonların yazıldığı andan sonra 28 commit boyunca yeniden yazıldı):
`mutasyon_g8.py` M6–M12 ve M18, `mutasyon_g8f.py` M33, M34, M37b, `mutasyon_g8f2.py` M42, M43, M45,
`mutasyon_g8f3.py` M54, M56, `mutasyon_g8f4.py` M58, `mutasyon_g8f5.py` M65, M66 — bunların hepsi
`rapor.py` hedefli. **Onarılmadılar**: çapayı bugünkü koda taşımak, o mutasyonun o gün gösterdiği
şeyi göstermeye devam ettiğini iddia etmek olurdu ve bu ölçülmedi.

**Düzeltme: bayat çıpalar yalnız `rapor.py` hedefli değil.** Bu bölümün ilk hâli öyle diyordu,
yanlıştı. Dalganın sonrasındaki yeniden inceleme üç çıpa daha ölçtü — `mutasyon_g8.py` M22,
`mutasyon_g8f2.py` M46 ve M47, üçü de **`sayi_denetimi.py`** hedefli — ve toplamı 22 atlama / 20
ayrık çıpa olarak buldu. Sebep koşucuların kendi düzeltmesi: ham bayt eşleşmesine geçildi, oysa
`sayi_denetimi.py` diskte CRLF (64 CRLF, 0 yalın LF; `rapor.py` ve `oyun.py` LF), çıpalar ise `\n`
yazıyor, yani eşleşme ham baytta düşüp normalize edildiğinde tutuyor. Bu üç gösterim yeniden
üretilemiyor; savundukları şey canlı `test_sayi_denetimi_*` testlerinde duruyor.

**Sayıya değil koşuma güvenin:** bayat çıpaların yetkili listesi koşucuların bastığı `ATLANDI`
satırlarıdır. Yukarıdaki adlar ölçüldüğü günün kaydı; kod değiştikçe liste de değişir.

Yirmincisi (`mutasyon_g8f.py` M32) bu düzeltme dalgasında eskidi, çünkü `rapor.yaz`'ın atomik
yazımına `try/finally` eklendi; o yüzden **yalnız o** yeniden çapalandı ve entry'nin içinde
gerekçesi yazılı.

## Buraya alınırken değişen iki şey

1. **Yol.** Betikler `C:/tmp`'de sabit bir worktree yoluyla yazılmıştı; `KOK` artık
   `pathlib.Path(__file__).resolve().parents[1]` ile türetiliyor.
2. **Bayt koruyan yazım.** Dosyayı geri yazan satırlar `write_text`/`read_text` yerine
   `write_bytes`/`read_bytes` kullanıyor. Sebebi ölçüldü: Windows'ta `write_text` metin kipinde
   `\n`'i `\r\n`'e çeviriyordu, yani koşucu mutasyonu geri alsa bile dosyanın **bütün satır
   sonlarını** değiştirip bırakıyordu. `yasam_egrisi/oyun.py`'nin bayt dokunulmazlığı ızgara
   önbelleğinin anahtarındadır (özet satır sonunu normalize ettiği için anahtar hayatta kalıyordu,
   ama dosya baytları kalmıyordu), bu yüzden koşucunun dosyayı baytına kadar geri koyması gerekiyor.

Mutasyon listeleri ve koşum mantığı aynı.

Doğrulandı (düzeltme dalgası): `mutasyon_g8f.py M32` → `DUSTU`, `rapor.py` sonrasında bayt aynı;
`mutasyon_g8.py M27 M28 M29` → üçü de `DUSTU`, `yasam_egrisi/oyun.py` sonrasında bayt aynı.

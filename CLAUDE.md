# perakendeanalitigi.com — çalışma notları

Projenin durumu ve sıradaki iş `docs/DURUM.md`'de; yeni bir oturumda önce onu oku.

## İngilizce baskı (retailanalyticslab.com)

Sitenin İngilizce baskısı ayrı bir depoda yaşar: `C:\Claude\retailanalyticslab`
(github.com/lumtify-ai/retailanalyticslab). Yazılar, kod, veri adları, kadro ve terimler orada
İngilizceye çevrilir; bu depo kaynaktır. İngilizce işler o klasörde açılan oturumda yapılır.

- `site/src/layouts/Temel.astro`, İngilizcesi olan her dizinlenen sayfaya hreflang basar
  (`tr`: kendisi; `en` ve `x-default`: İngilizce sayfa). Çiftler `site/src/data/ingilizce.json`'da,
  okuyan kod `site/src/lib/ingilizce.ts`.
- `ingilizce.json` **elle düzenlenmez.** Onu İngilizce depo yazar, kendi sözlüğünden
  (`glossary/site.tsv`, `glossary/terms.tsv`): orada `site/` içinde `npm run build`, ardından
  `npm run export-pairs`. Çıkan dosya bu depoya commit'lenir.
- Yeni yazı, dizi ya da terim eklemek için bir şey yapmak gerekmez. İngilizcesi yayımlanana kadar
  o sayfada hreflang olmaz; İngilizce depodaki `npm run port-status` onu "Not ported yet" diye
  listeler. Çevrilmiş bir sayfayı sonradan düzeltmek de serbesttir; aynı rapor onu
  "Turkish committed after the English last changed" diye gösterir.
- **Dikkat:** yayımlanmış bir sayfanın adresini değiştirmek (yazı, dizi, alan ya da terim
  slug'ı), sayfayı silmek ya da `dizinlenmesin` yapmak İngilizce tarafı da ilgilendirir.
  `site/tests/build.test.ts`'teki "ingilizce.json'daki her Türkçe yol üretilmiş, dizinlenen bir
  sayfa" testi bunu yakalar ve kırılır. Çözümü İngilizce depoda: sözlükte slug'ı güncelle,
  export-pairs'i yeniden çalıştır, çıkan JSON'u buraya commit'le. Eski adres için
  `site/public/_redirects`'e yönlendirme de ekle.
- İngilizce veri, veri üretecinin (`veri/`) sabit bir commit'ini kurar (2026-12-07 itibarıyla
  4514351). `veri/` bu depoda tek kaynaktır; üreteç değişikliğini İngilizce depoya kopyalama.
  Yayımlanan veri setinin sayılarını değiştiren bir iş olursa İngilizce tarafta sabitlemenin
  bilinçli olarak yükseltilmesi gerekir; bunu hatırlat.

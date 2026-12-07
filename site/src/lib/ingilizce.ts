// site/src/lib/ingilizce.ts
//
// Sitenin İngilizce baskısıyla (retailanalyticslab.com) sayfa sayfa eşleşmesi:
// sayfa başındaki hreflang bağlantıları için (src/layouts/Temel.astro).
//
// Çiftler src/data/ingilizce.json'da. Dosyayı İngilizce repo yazar
// (site/scripts/export-pairs.ts, kendi sözlüğünden: glossary/site.tsv ve
// terms.tsv) ve yalnız yayında ve indekslenen İngilizce sayfaları koyar; elle
// düzenlenmez. Yeni bir Türkçe yazının İngilizcesi yayımlanınca dosya yeniden
// yazılır; o zamana kadar yazının çifti yoktur ve hreflang basılmaz.

import veri from '../data/ingilizce.json'

export const INGILIZCE_SITE: string = veri.site

const ciftler = new Map<string, string>(veri.ciftler.map((c) => [c.tr, c.en]))

/** Bütün çiftler, dosyadaki sırayla (testler için). */
export function ingilizceCiftleri(): { tr: string; en: string }[] {
  return veri.ciftler
}

/** Türkçe yolun İngilizce karşılığı; çifti yoksa undefined. */
export function ingilizceYolu(yol: string): string | undefined {
  return ciftler.get(yol.endsWith('/') ? yol : `${yol}/`)
}

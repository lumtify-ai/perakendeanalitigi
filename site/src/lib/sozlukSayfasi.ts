// site/src/lib/sozlukSayfasi.ts
//
// Sözlüğün kendi sayfası olan maddeleri. Sözlük tek sayfaydı ve terimler o
// sayfadaki çapalardı; Google tek bir sayfayı otuz ayrı "… nedir" aramasında
// öne çıkaramıyor. Aranan terimler `/sozluk/<terim>/` adresinde kendi
// sayfasını alır, gerisi tek sayfada çapa olarak kalır.
//
// Kısa sayfa açmak işe yaramaz: Search Console'da "tarandı, dizine
// eklenmedi" listesi zaten uzun. Bu yüzden sayfası olan madde bir alt
// kelime sınırını geçmeli ve en az bir yayındaki yazıda geçmeli; o yazılar
// sayfanın altında listelenir, derin yazılara iç bağlantı da buradan gider.

/** Kendi sayfası olan bir sözlük maddesinin gövdesindeki en az kelime. */
export const TERIM_SAYFASI_ASGARI_KELIME = 350

const TERIM_DESENI = /<T\s+k=["']([^"']+)["']/g

export type TerimGirdi = {
  id: string
  body: string
  data: { sayfa?: boolean; aramaBasligi?: string }
}

export type TerimYazisi = {
  id: string
  body: string
  data: { durum?: string }
}

/** Yazılardaki terim bağının hedefi: sayfası varsa sayfa, yoksa çapa. */
export function terimAdresi(id: string, sayfa: boolean | undefined): string {
  return sayfa ? `/sozluk/${id}/` : `/sozluk/#${id}`
}

/**
 * Markdown gövdesindeki okunur kelime sayısı. Bağlantı adresleri, HTML
 * etiketleri ve biçim işaretleri sayılmaz; yalnız okurun gördüğü sözcükler.
 */
export function kelimeSay(govde: string): number {
  const duz = govde
    .replace(/<[^>]+>/g, ' ')
    .replace(/\]\([^)]*\)/g, ']')
    .replace(/[#*_`>|[\]$\\-]+/g, ' ')
  return duz.split(/\s+/).filter((parca) => /[\p{L}\p{N}]/u.test(parca)).length
}

/** Terimin geçtiği yayındaki yazılar, id sırasıyla. Hazırlanıyor olanlar dışarıda. */
export function terimiGecenYazilar<Y extends TerimYazisi>(yazilar: Y[], terim: string): Y[] {
  return yazilar
    .filter((y) => y.data.durum !== 'hazirlaniyor')
    .filter((y) => [...y.body.matchAll(TERIM_DESENI)].some((e) => e[1] === terim))
    .sort((a, b) => a.id.localeCompare(b.id))
}

/** Sayfası olan maddelerin kuralları. Boş dizi dönerse geçerlidir. */
export function sozlukSayfalariniDogrula(terimler: TerimGirdi[], yazilar: TerimYazisi[]): string[] {
  const hatalar: string[] = []
  for (const terim of terimler) {
    if (!terim.data.sayfa) continue
    const dosya = `src/content/sozluk/${terim.id}.md`
    if (!terim.data.aramaBasligi?.trim()) {
      hatalar.push(`${dosya}: "sayfa: true" olan madde "aramaBasligi" taşımalı (sayfanın başlığı ve H1'i).`)
    }
    const kelime = kelimeSay(terim.body)
    if (kelime < TERIM_SAYFASI_ASGARI_KELIME) {
      hatalar.push(
        `${dosya}: kendi sayfası olan madde en az ${TERIM_SAYFASI_ASGARI_KELIME} kelime olmalı, ` +
          `${kelime} kelime. Kısa sayfa dizine girmez; ya gövdeyi genişletin ya "sayfa"yı kaldırın.`,
      )
    }
    if (terimiGecenYazilar(yazilar, terim.id).length === 0) {
      hatalar.push(
        `${dosya}: kendi sayfası olan madde en az bir yayındaki yazıda <T k="${terim.id}"> ile geçmeli; ` +
          'sayfa okuru o yazılara götürür.',
      )
    }
  }
  return hatalar
}

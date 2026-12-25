// site/src/lib/rafKatlari.ts
//
// Depo Yerleşimi demosunun kat planları: rafın dört katı, her biri depoya üstten bakan
// küçük bir plan. Çizim src/components/RafKatlari.astro'da, derleme anında; JavaScript
// yok. Üreteci vakalar/depo-yerlesimi/senaryolar.py.
//
// Göz başına bir işaret 3.328 öğe olurdu. Aynı sınıftan art arda gözler tek çizgide
// birleşir ve bir sınıfın bütün çizgileri tek <path>'tir. Sınıf yalnız renkle değil,
// çizginin kalınlığıyla da ayrılır; sayıları başlıkta, kattan alınan satır altyazıda yazar.
//
// Tailwind bu dosyayı da tarar: yeni bir yardımcı sınıf adı geçerse site CSS'i ve
// onu bağlayan her sayfa değişir (bkz. demoHaritasi.ts).

export type Kat = {
  /** O saatte bu kattan alınan satır. */
  satir: number
  /** Göz başına bir rakam (koridor, raf, göz sırasıyla): 0 satırı olmayan ya da boş göz, n ise n'inci eşiği geçen. */
  siniflar: string
}

export type Boya = {
  /** Satırların sayıldığı, demodaki günden önceki hafta sayısı. */
  hafta: number
  /** Sınıfların alt sınırı, artan. */
  esikler: number[]
}

const KORIDOR = 12 // bir koridor: sol göz 4, yürünen boşluk 4, sağ göz 4
const RAF = 5
const KAT_GOZU = 2
const HAFTA_ADI = ['', 'bir', 'iki', 'üç', 'dört']
const KAT_ADLARI = ['Yer katı', '2. kat', '3. kat', 'En üst kat']

export const katAdi = (sira: number) => KAT_ADLARI[sira]

/** Planın kenar payıyla kutusu; sevk alanı altta, ön ara koridorun önündedir. */
export function katKutusu(koridor: number, raf: number): string {
  return `-2 -2 ${koridor * KORIDOR + 4} ${raf * RAF + 14}`
}

/** Göz sütununun ortası. */
const sutun = (koridor: number, goz: number) => koridor * KORIDOR + (goz === 0 ? 2 : KORIDOR - 2)

/** Rafların zemini: planı kaplayan tek yatay çizgi; kesikleri göz sütunlarıdır (`KAT_STILI`). */
export function katZemini(koridor: number, raf: number): { d: string; kalinlik: number } {
  return { d: `M0 ${(raf * RAF) / 2}H${koridor * KORIDOR}`, kalinlik: raf * RAF }
}

/** Rafları ayıran ince çizgiler: planı kaplayan tek dikey çizgi; kesikleri rafların arasıdır (`KAT_STILI`). */
export function katBolmesi(koridor: number, raf: number): { d: string; kalinlik: number } {
  return { d: `M${(koridor * KORIDOR) / 2} 0V${raf * RAF}`, kalinlik: koridor * KORIDOR }
}

/** Bir sınıfın gözleri, tek yol; aynı sütunda art arda gelenler tek çizgidir. Ön raf altta. */
export function katYolu(siniflar: string, raf: number, sinif: number): string {
  const aranan = String(sinif)
  const koridor = siniflar.length / (raf * KAT_GOZU)
  let yol = ''
  for (let k = 0; k < koridor; k++) {
    for (let g = 0; g < KAT_GOZU; g++) {
      for (let r = 0; r < raf; r++) {
        const bas = r
        while (r < raf && siniflar[(k * raf + r) * KAT_GOZU + g] === aranan) r++
        if (r > bas) yol += `M${sutun(k, g)} ${(raf - bas) * RAF}V${(raf - r) * RAF}`
      }
    }
  }
  return yol
}

const sayi = (x: number) => x.toLocaleString('tr-TR')

/** Sınıfın satır aralığı: "50–199", sonuncusu "200 ve üstü". */
export function esikAraligi({ esikler }: Boya, sinif: number): string {
  const alt = esikler[sinif - 1]
  return sinif === esikler.length ? `${sayi(alt)} ve üstü` : `${sayi(alt)}–${sayi(esikler[sinif] - 1)}`
}

/** Kat planının <title>'ı: resmin söylediği, sayıyla. */
export function katBasligi(sira: number, kat: Kat, boya: Boya): string {
  const say = (sinif: number) => sayi([...kat.siniflar].filter((s) => s === String(sinif)).length)
  const parcalar = boya.esikler.map((_, i) => `${esikAraligi(boya, i + 1)} satır: ${say(i + 1)} göz`).reverse()
  return `${katAdi(sira)}, depoya üstten bakış. Önceki ${HAFTA_ADI[boya.hafta]} haftada ${parcalar.join(', ')}, satırı olmayan ya da boş: ${say(0)} göz.`
}

/** İşaretlerin anahtarının girişi. */
export const anahtarBasligi = ({ hafta }: Boya) => `Gözdeki üründen önceki ${HAFTA_ADI[hafta]} haftada alınan satır:`

/** Aynı yerdeki gözleri tek yolda çizen iki katman: koyu halka, açık iç. */
export const GOZ_STILI = [
  '.plan-gozler { fill: none; stroke: var(--koyu); stroke-width: 7.3; stroke-linecap: round }',
  '.plan-gozler.ic { stroke: var(--bg); stroke-width: 4.7 }',
]

/** Demonun <style> bloğuna yalnız kat planı taşıyan demoda eklenir. */
export const KAT_STILI = [
  '.demo .katlar { display: grid; grid-template-columns: 1fr 1fr; gap: .9rem 1rem; max-width: 38rem; margin: .6rem auto 0 }',
  '.demo .kat { margin: 0; min-width: 0 }',
  '.demo .kat figcaption { font-size: .75rem; line-height: 1.4; color: var(--soluk); margin-bottom: .3rem }',
  '.kat strong { font-size: .8125rem; margin-right: .3rem }',
  '.kat svg { display: block; width: 100%; height: auto; background: var(--bg); box-shadow: inset 0 0 0 1px var(--cizgi); border-radius: .3rem }',
  '.kat path { fill: none }',
  '.kat-raf { stroke: var(--soluk); stroke-opacity: .16; stroke-dasharray: 4 4 4 0 }',
  '.kat-bolme { stroke: var(--bg); stroke-dasharray: .35 4.3 .35 0 }',
  '.kat-1, .kat-2, .kat-3 { stroke: var(--vurgu) }',
  '.kat-1 { stroke-width: 1; stroke-opacity: .55 }',
  '.kat-2 { stroke-width: 2.2; stroke-opacity: .75 }',
  '.kat-3 { stroke-width: 4 }',
  ...GOZ_STILI,
  '.kat-sevk { fill: var(--koyu) }',
  '.demo .kat-anahtar { font-size: .75rem; line-height: 1.7; color: var(--soluk); max-width: 38rem; margin: 1.1rem auto 0 }',
  '.kat-anahtar span { white-space: nowrap; margin-right: .8rem }',
  '.kat-anahtar svg { display: inline-block; width: .5rem; height: .9rem; margin-right: .3rem; vertical-align: -.15rem }',
]

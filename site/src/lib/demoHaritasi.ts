// site/src/lib/demoHaritasi.ts
//
// Demo haritasının (Rota Optimizasyonu) sözleşmesi, izdüşümü ve metinleri. Çizim
// src/components/DemoHaritasi.astro'da, derleme anında; JavaScript yok. Üreteci
// vakalar/rota-optimizasyonu/senaryolar.py.
//
// Tailwind kaynakları (bu dosya dahil) tarar: burada yeni bir yardımcı sınıf adı geçerse
// site CSS'i ve onu bağlayan her sayfa değişir. Bu yüzden çerçeve gölgeyle çizilir ve
// yorumlarda öyle adlar anılmaz.

import { ANADOLU, TRAKYA } from './turkiyeSiniri'

/** [boylam, enlem] */
export type Nokta = [number, number]

/** Noktalar [boylam, enlem]. Her sefer depodan çıkıp durakları sırasıyla gezen bir çizgi;
 *  parsiyel, malı parsiyel firmayla giden mağazalar. */
export type Harita = {
  depo: Nokta
  magazalar: Nokta[]
  seferler: { tip: string; kiralik: boolean; noktalar: Nokta[] }[]
  parsiyel: Nokta[]
}

// Eş dikdörtgen izdüşüm: boylam ve enlem doğrusal; yatay ölçek orta enlemin kosinüsüyle
// daralır ki Türkiye basık görünmesin.
const BOYLAM: Nokta = [25.5, 45]
const ENLEM: Nokta = [35.8, 42.3]
export const HARITA_GENISLIK = 640
export const HARITA_YUKSEKLIK = Math.round(
  (HARITA_GENISLIK * (ENLEM[1] - ENLEM[0])) /
    ((BOYLAM[1] - BOYLAM[0]) * Math.cos((((ENLEM[0] + ENLEM[1]) / 2) * Math.PI) / 180)),
)

/** Noktanın SVG koordinatları, bir ondalıkla. Kaydırma, işaretin köşesi için. */
export function haritaNoktasi([boylam, enlem]: Nokta, kaydir = 0): [string, string] {
  const x = ((boylam - BOYLAM[0]) / (BOYLAM[1] - BOYLAM[0])) * HARITA_GENISLIK
  const y = ((ENLEM[1] - enlem) / (ENLEM[1] - ENLEM[0])) * HARITA_YUKSEKLIK
  return [(x - kaydir).toFixed(1), (y - kaydir).toFixed(1)]
}

/** Haritanın zemini: Türkiye'nin dış çizgisi, iki kapalı halkalı tek SVG yolu. */
export function ulkeYolu(): string {
  return [ANADOLU, TRAKYA]
    .map((halka) => 'M' + halka.map((nokta) => haritaNoktasi(nokta).join(',')).join('L') + 'Z')
    .join('')
}

/** SVG'nin <title>'ı: sayfadaki açıklamayla aynı sözcükler ("sefer"). */
export function haritaBasligi(harita: Harita): string {
  const kiralik = harita.seferler.filter((sefer) => sefer.kiralik).length
  const kiralikMetni = kiralik > 0 ? `${kiralik} tanesi kiralık araçla (kesikli çizgi)` : 'kiralık araç yok'
  return (
    `Haritada ${harita.seferler.length} sefer, ${kiralikMetni}. ` +
    'Her çizgi depodan çıkıp mağazaları sırasıyla gezen bir sefer; içi boş kareler malı parsiyel ' +
    `firmayla giden ${harita.parsiyel.length} mağaza.`
  )
}

/** Haritanın altındaki açıklama; parsiyel firma ilk geçtiği yerde tanımlanır. */
export const HARITA_ACIKLAMASI =
  'Her çizgi depodan çıkıp mağazaları sırasıyla gezen bir sefer; kesikli çizgi kiralık araçla sefer. ' +
  'Gri noktalar mağazalar, dolu kare depo, içi boş kareler malı parsiyel firmayla giden mağazalar. ' +
  'Parsiyel firma, malı başka şirketlerin yüküyle aynı araçta taşıyan nakliyecidir. ' +
  "Karelere çizgi gitmez: o mağazalara Lumoda'nın kamyonu uğramaz, malı parsiyel firma götürür. " +
  'Aynı şehirdeki mağazaların kareleri üst üste biner. ' +
  'Yanında ne çizgi ne kare olan gri noktalar o gün teslimatı olmayan mağazalardır.'

/** Demonun <style> bloğuna yalnız harita taşıyan demoda eklenir. */
export const HARITA_STILI = [
  '.demo .harita { display: block; width: 100%; height: auto; margin-top: 1.1rem;',
  '  background: var(--kutu-zemin); box-shadow: inset 0 0 0 1px var(--cizgi); border-radius: .4rem }',
  '.harita-ulke { fill: var(--soluk); fill-opacity: .1; stroke: var(--soluk); stroke-opacity: .5;',
  '  stroke-width: .8; stroke-linejoin: round }',
  '.harita-magaza { fill: var(--soluk); opacity: .55 }',
  '.harita-sefer { fill: none; stroke: var(--vurgu); stroke-width: 1.4; stroke-linejoin: round; opacity: .8 }',
  '.harita-parsiyel { fill: none; stroke: var(--koyu); stroke-width: 1.2 }',
  '.harita-depo { fill: var(--koyu) }',
  '.harita-acik { color: var(--soluk); font-size: .75rem; margin: .6rem 0 0 }',
]

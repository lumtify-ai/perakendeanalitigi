// site/src/lib/depoPlani.ts
//
// Demo depo planının (Depo Toplama, Depo Yerleşimi, İade Kolileme) sözleşmesi, ölçeği ve metinleri. Çizim
// src/components/DepoPlani.astro'da, derleme anında; JavaScript yok. Üreteci
// vakaların senaryolar.py'si: çizilen her yolun boyu ölçülen metredir.
//
// Tailwind bu dosyayı da tarar: yeni bir yardımcı sınıf adı geçerse site CSS'i ve
// onu bağlayan her sayfa değişir (bkz. demoHaritasi.ts).

import type { Boya, Kat } from './rafKatlari'

/** Depo koordinatı, metre: [x, y]. y = 0 ön ara koridor, sevk alanı onun önünde (y < 0). */
export type Konum = number[]

export type Plan = {
  /** Yöntemin tek cümlelik anlatımı. */
  yontem: string
  /** Koşulu tutup tutmadığı; Lumoda'nın kendisinde yok. */
  kosul: string | null
  koridorlar: number[]
  raflar: number[]
  boy: number
  sevk: Konum
  turlar: { yol: Konum[]; gozler: Konum[] }[]
  /** Öne çıkarılan turun sırası: uzunluğu ortada olan. */
  ornek: number
  /** Yalnız Depo Yerleşimi demosunda: rafın katları, yerden yukarı, ve gözlerin boyası (src/lib/rafKatlari.ts). */
  katlar?: Kat[]
  boya?: Boya
  /**
   * Yalnız İade Kolileme demosunda: yürüyüş sevk alanından değil iade masasından başlar (`sevk` onun yeridir),
   * masa toplama koridorlarının sağında, rezervin önündedir. Resmin başlığını ve açıklamasını senaryo dosyası
   * yazar; `turlar` tek bir arabanın kolileri, uç uca.
   */
  masa?: { ad: string; rezerv_x: number }
  baslik?: string
}

const BIRIM = 12.5 // bir metre
const YAN = 1.4 // raf bloğunun dışında kalan pay, metre
const ALT = 2.2
const YARIM_KORIDOR = 0.62 // yürünen boşluğun yarısı, metre

const MASA_SAGI = 3 // iade masasının sağında kalan pay, metre

/** Raf bloğunun eni, metre: ilk koridorun solundaki pay sağda da vardır. */
function planEni({ koridorlar }: Plan): number {
  return koridorlar[koridorlar.length - 1] + koridorlar[0]
}

export function planOlcusu(plan: Plan): { genislik: number; yukseklik: number } {
  return {
    genislik: Math.round(((plan.masa ? plan.sevk[0] + MASA_SAGI : planEni(plan)) + 2 * YAN) * BIRIM),
    yukseklik: Math.round((plan.boy - plan.sevk[1] + YAN + ALT) * BIRIM),
  }
}

/** Konumun SVG koordinatları, bir ondalıkla: sevk alanı altta, arka ara koridor üstte. */
export function planNoktasi(plan: Plan, [x, y]: Konum): [string, string] {
  return [((x + YAN) * BIRIM).toFixed(1), ((plan.boy + YAN - y) * BIRIM).toFixed(1)]
}

/** Koridorların arasındaki raf blokları, tek yol. */
export function rafYolu(plan: Plan): string {
  const { koridorlar, raflar, boy } = plan
  const sol = [0, ...koridorlar.map((x) => x + YARIM_KORIDOR)]
  const sag = [...koridorlar.map((x) => x - YARIM_KORIDOR), planEni(plan)]
  const alt = raflar[0]
  return sol
    .map((x, i) => {
      const [x0, y0] = planNoktasi(plan, [x, boy - alt])
      const [x1, y1] = planNoktasi(plan, [sag[i], alt])
      return `M${x0} ${y0}H${x1}V${y1}H${x0}Z`
    })
    .join('')
}

/** İade masasının arkasındaki rezervin başı: sağı açık kesikli çerçeve ve yazısının yeri. */
export function rezervAlani(plan: Plan): { d: string; yazi: [string, string] } | undefined {
  if (!plan.masa) return undefined
  const bas = plan.masa.rezerv_x - YARIM_KORIDOR
  const son = plan.sevk[0] + MASA_SAGI + YAN
  const [x0, y0] = planNoktasi(plan, [bas, plan.boy - plan.raflar[0]])
  const [x1, y1] = planNoktasi(plan, [son, plan.raflar[0]])
  return { d: `M${x1} ${y0}H${x0}V${y1}H${x1}`, yazi: planNoktasi(plan, [(bas + son) / 2, plan.boy / 2]) }
}

/** Rafları gözlere ayıran ince çizgiler, tek yol. */
export function gozYolu(plan: Plan): string {
  const [x0] = planNoktasi(plan, [0, 0])
  const [x1] = planNoktasi(plan, [planEni(plan), 0])
  return plan.raflar
    .slice(1, -1)
    .map((y) => `M${x0} ${planNoktasi(plan, [0, y])[1]}H${x1}`)
    .join('')
}

/** Tur çizgisinin saydamlığı: tur azken (en çok üç) .4, on ve üstünde .16. */
export function turSaydamligi(tur: number): number {
  return Math.max(0.16, Math.min(0.4, Number((1.6 / tur).toFixed(2))))
}

export function yolNoktalari(plan: Plan, yol: Konum[]): string {
  return yol.map((nokta) => planNoktasi(plan, nokta).join(',')).join(' ')
}

/**
 * Bir turun yolu, <path> olarak: tur yalnız koridor ve ara koridor boyunca yürüdüğü için her
 * köşe tek sayıdır. Çok sonuçlu demoda (Depo Yerleşimi) sayfayı küçültür.
 */
export function turYolu(plan: Plan, yol: Konum[]): string {
  const [[x0, y0], ...kalan] = yol.map((nokta) => planNoktasi(plan, nokta).map(Number))
  let [x, y] = [x0, y0]
  let d = `M${x} ${y}`
  for (const [x1, y1] of kalan) {
    if (x1 !== x && y1 !== y) throw new Error(`tur köşeden geçiyor: ${x} ${y} → ${x1} ${y1}`)
    d += x1 === x ? `V${y1}` : `H${x1}`
    ;[x, y] = [x1, y1]
  }
  return d
}

/** Bütün turların durduğu yerler, tekrarsız, tek yol: yuvarlak uçlu sıfır boylu çizgiler. */
export function gozNoktalari(plan: Plan): string {
  const noktalar = plan.turlar.flatMap((tur) => tur.gozler).map((goz) => planNoktasi(plan, goz).map(Number))
  return [...new Set(noktalar.map(([x, y]) => `M${x} ${y}h0`))].join('')
}

const sayi = (x: number) => x.toLocaleString('tr-TR')

/** SVG'nin <title>'ı. */
export function planBasligi(plan: Plan, siparis: number): string {
  if (plan.baslik) return plan.baslik
  return (
    `Depo planında ${sayi(plan.turlar.length)} tur, ${sayi(siparis)} sipariş. ` +
    'Geniş soluk çizgiler bütün turların yürüdüğü yol, noktalar malın alındığı gözler, ince keskin çizgi örnek bir tur.'
  )
}

/**
 * Planın altındaki açıklama; senaryo dosyasının cümleleri buna eklenir. Kat planı taşıyan demoda tur
 * planı "büyük plan"dır (üstünde dört küçük plan var) ve süreye giren kalabalık da söylenir.
 */
export function planAciklamasi(plan: Plan): string {
  return (
    `${plan.katlar ? 'Büyük plan' : 'Plan'}, depoya üstten bakıştır: ${plan.koridorlar.length} koridor ve aralarındaki raflar. Her nokta bir malın raftaki yeri, yani gözü. ` +
    'Her geniş soluk çizgi bir tur: toplayıcı sevk alanından çıkar, malı gözlerden alır ve aynı yere döner. ' +
    'Aynı yerden ne kadar çok tur geçerse çizgi o kadar belirginleşir; toplam tur azsa her çizgi daha belirgin çizilir. ' +
    'İnce keskin çizgi örnek bir turdur: turlar uzunluğa göre dizilince ortada kalan (ortada iki tur varsa kısası). ' +
    'Süre yürümeyi, gözü bulmayı, malı almayı ve gruptaki siparişleri ayırmayı kapsar' +
    (plan.katlar ? '; depo kalabalıkken herkesin yavaşlaması da içindedir. ' : '. ') +
    'Geç kalan sipariş kesim saatini, yani o gün yola çıkmak için toplanmış olması gereken son saati kaçırandır.'
  )
}

/** Yalnız iade masalı planda (İade Kolileme). */
export const MASA_STILI = [
  '.plan-rezerv { fill: none; stroke: var(--soluk); stroke-width: 1.5; stroke-dasharray: 7 5 }',
  '.plan-yazi.masa { font-size: 26px; text-anchor: end }',
  '.plan-yazi.rezerv { font-size: 26px; text-anchor: middle; fill: var(--soluk) }',
]

/** Demonun <style> bloğuna yalnız plan taşıyan demoda eklenir. */
export const PLAN_STILI = [
  '.demo .plan { display: block; width: 100%; max-width: 38rem; height: auto; margin: 1.1rem auto 0;',
  '  background: var(--bg); box-shadow: inset 0 0 0 1px var(--cizgi); border-radius: .4rem }',
  '.plan-raf { fill: var(--soluk); fill-opacity: .16 }',
  '.plan-bolme { fill: none; stroke: var(--bg); stroke-width: 1 }',
  '.plan-tur { fill: none; stroke: var(--vurgu); stroke-width: 8; stroke-linejoin: round }',
  '.plan-goz { fill: var(--bg); stroke: var(--koyu); stroke-width: 1.3 }',
  '.plan-ornek { fill: none; stroke: var(--koyu); stroke-width: 2.5; stroke-linejoin: round }',
  '.plan-ornek-goz { fill: var(--koyu) }',
  '.plan-sevk { fill: var(--koyu) }',
  '.plan-yazi { fill: var(--koyu); font-family: var(--arayuz); font-size: 22px }',
  '.demo .plan-yontem, .demo .plan-kosul { font-size: .875rem; line-height: 1.55; margin: 1rem 0 0 }',
  '.demo .plan-kosul { margin-top: .5rem; padding-left: .75rem; border-left: 3px solid var(--vurgu-cizgi) }',
  '.plan-acik { color: var(--soluk); font-size: .75rem; margin: .8rem 0 0 }',
]

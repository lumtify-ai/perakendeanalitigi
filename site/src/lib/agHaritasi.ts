// site/src/lib/agHaritasi.ts
//
// Ağ Tasarımı demosunun haritası: her mağaza hangi tesisten, çoğunlukla hangi yolla besleniyor. Çizim
// src/components/AgHaritasi.astro'da, derleme anında; JavaScript yok. Üreteci vakalar/ag-tasarimi/senaryolar.py.
//
// Tesis hem renkle hem şekille, taşıma yolu dolguyla ayrılır: renk tek başına bilgi taşımaz. Yirmi sonucun yirmi
// haritası aynı ülke çizgisini ve aynı işaretleri kullanır; ikisi sayfada bir kez tanımlanır (AgAnahtari.astro).
//
// Tailwind kaynakları tarar (bkz. demoHaritasi.ts): burada yeni bir yardımcı sınıf adı geçmesin.

import { HARITA_GENISLIK, HARITA_YUKSEKLIK, haritaNoktasi, type Nokta } from './demoHaritasi'

/** Konumlar bütün sonuçlarda ortaktır; mağazaların sırası `Dagitim.magaza`'nın sırasıdır. */
export type AgKonumlari = { magazalar: Nokta[]; tesisler: Record<string, { ad: string; nokta: Nokta }> }

/**
 * Bir sonucun dağıtımı. `tesis`: ikinci tesis, yoksa yalnız Gebze. `magaza`: mağaza başına bir hane;
 * k ve p Gebze'den çoğunlukla kamyonla ve parsiyelle, K ve P ikinci tesisten, - malı olmayan.
 */
export type Dagitim = { tesis?: string; magaza: string }

/** Bir sonucun satışı: ölçüm başına bir satır (`deger` ve `ek` basıma hazır metin); günler bugünküyle aynıysa yalnız `not`. */
export type Satis = { satirlar: { ad: string; deger: string; ek?: string; hukum: string }[]; not: string }

type Piksel = [number, number]
type Isaret = { kod: string; isaret: string; sinif: string; ad: string }

/** Çizim ve anahtar aynı sırayla. */
export const ISARETLER: Isaret[] = [
  { kod: 'k', isaret: 'ag-daire', sinif: 'ag-gebze dolu', ad: "Gebze'den, çoğunlukla kamyonla" },
  { kod: 'p', isaret: 'ag-daire', sinif: 'ag-gebze bos', ad: "Gebze'den, çoğunlukla parsiyelle" },
  { kod: 'K', isaret: 'ag-baklava', sinif: 'ag-ikinci dolu', ad: 'İkinci tesisten, çoğunlukla kamyonla' },
  { kod: 'P', isaret: 'ag-baklava', sinif: 'ag-ikinci bos', ad: 'İkinci tesisten, çoğunlukla parsiyelle' },
]
export const MALSIZ: Isaret = { kod: '-', isaret: 'ag-daire', sinif: 'ag-malsiz', ad: 'Malı olmayan mağaza' }

const MAGAZA_ARASI = 9.5
const TESIS_ARASI = 13

/**
 * Mağazaların SVG koordinatları: aynı şehirdekiler üst üste binmesin diye birbirini, tesisin üstündekiler tesisi
 * iter. Yalnız duran mağaza yerinde kalır. Tesislerin hepsi hesaba girer ki ağ değişince mağazalar kıpırdamasın.
 */
export function aralikliNoktalar(konumlar: AgKonumlari): Piksel[] {
  const p = konumlar.magazalar.map((nokta) => haritaNoktasi(nokta).map(Number) as Piksel)
  const tesisler = Object.values(konumlar.tesisler).map(({ nokta }) => haritaNoktasi(nokta).map(Number) as Piksel)
  /** a'dan b'ye itme; aynı noktadaysalar yönü sıra numarası verir. */
  const itme = (a: Piksel, b: Piksel, aralik: number, sira: number): Piksel | undefined => {
    const [dx, dy] = [b[0] - a[0], b[1] - a[1]]
    const d = Math.hypot(dx, dy)
    if (d >= aralik) return undefined
    const aci = 2.4 * sira
    const [x, y] = d > 0.01 ? [dx / d, dy / d] : [Math.cos(aci), Math.sin(aci)]
    return [x * (aralik - d), y * (aralik - d)]
  }
  for (let tur = 0; tur < 400; tur++) {
    let kipirdadi = false
    for (let i = 0; i < p.length; i++) {
      for (let j = 0; j < i; j++) {
        const f = itme(p[j], p[i], MAGAZA_ARASI, i)
        if (!f) continue
        p[i] = [p[i][0] + f[0] / 2, p[i][1] + f[1] / 2]
        p[j] = [p[j][0] - f[0] / 2, p[j][1] - f[1] / 2]
        kipirdadi = true
      }
      for (const t of tesisler) {
        const f = itme(t, p[i], TESIS_ARASI, i)
        if (!f) continue
        p[i] = [p[i][0] + f[0], p[i][1] + f[1]]
        kipirdadi = true
      }
    }
    if (!kipirdadi) break
  }
  return p.map(([x, y]) => [Number(x.toFixed(1)), Number(y.toFixed(1))])
}

/**
 * Tesisin adının ortası (taban çizgisi): tesise en yakın, hiçbir mağazayı ve tesisi örtmeyen yer. Kalabalık
 * Marmara'da ad mağazaların dışına çıkar. `onceki`: haritaya yazılmış ad; ikisi birbirine değmez.
 */
export function adYeri(kimlik: string, konumlar: AgKonumlari, noktalar: Piksel[], onceki?: { ad: string; yer: Piksel }): Piksel {
  const { ad, nokta } = konumlar.tesisler[kimlik]
  const [x, y] = haritaNoktasi(nokta).map(Number)
  const dolu = [...noktalar, ...Object.values(konumlar.tesisler).map((t) => haritaNoktasi(t.nokta).map(Number) as Piksel)]
  const [en, boy] = [4.8 * ad.length + 6, 7 + 6]
  const adaylar: Piksel[] = []
  for (let dy = -70; dy <= 70; dy += 2) for (let dx = -80; dx <= 80; dx += 4) adaylar.push([dx, dy])
  adaylar.sort((a, b) => Math.hypot(a[0] / 2, a[1]) - Math.hypot(b[0] / 2, b[1]))
  const yer = adaylar.find(
    ([dx, dy]) =>
      x + dx > en && x + dx < HARITA_GENISLIK - en && y + dy > boy && y + dy < HARITA_YUKSEKLIK - boy &&
      dolu.every(([a, b]) => Math.abs(a - x - dx) > en || Math.abs(b - y - dy) > boy) &&
      (!onceki || Math.abs(onceki.yer[0] - x - dx) > en + 4.8 * onceki.ad.length || Math.abs(onceki.yer[1] - 6 - y - dy) > 2 * boy),
  )
  if (!yer) throw new Error(`ağ haritası: "${ad}" adına yer yok`)
  return [Number((x + yer[0]).toFixed(1)), Number((y + yer[1] + 6).toFixed(1))]
}

/** Aynı işareti taşıyan mağazalar; mağazası olmayan işaret yok. */
export function isaretGruplari(dagitim: Dagitim, noktalar: Piksel[]): (Isaret & { noktalar: Piksel[] })[] {
  const haneler = [...dagitim.magaza]
  const izinli = dagitim.tesis ? 'kpKP-' : 'kp-'
  if (haneler.length !== noktalar.length || haneler.some((kod) => !izinli.includes(kod))) {
    throw new Error(`ağ haritası: ${noktalar.length} mağazaya uymayan dağıtım "${dagitim.magaza}"`)
  }
  return [...ISARETLER, MALSIZ]
    .map((isaret) => ({ ...isaret, noktalar: noktalar.filter((_, i) => haneler[i] === isaret.kod) }))
    .filter((grup) => grup.noktalar.length > 0)
}

/** SVG'nin <title>'ı; aynı cümle haritanın altında da yazar. */
export function agBasligi(konumlar: AgKonumlari, { tesis, magaza }: Dagitim): string {
  const say = (kod: string) => [...magaza].filter((hane) => hane === kod).length
  const pay = (k: string, p: string) =>
    `${say(k) + say(p)} mağaza: ${say(k)} çoğunlukla kamyonla, ${say(p)} çoğunlukla parsiyelle.`
  return [
    `Türkiye haritasında ${magaza.length} mağaza.`,
    `Gebze'den mal alan ${pay('k', 'p')}`,
    ...(tesis ? [`İkinci tesis ${konumlar.tesisler[tesis].ad}; oradan mal alan ${pay('K', 'P')}`] : []),
    ...(say('-') ? [`Malı olmayan ${say('-')} mağaza.`] : []),
  ].join(' ')
}

/** Demonun <style> bloğuna yalnız ağ haritası taşıyan demoda eklenir. */
export const AG_STILI = [
  '.demo { --ag-ikinci: #a8480f }',
  '@media (prefers-color-scheme: dark) { .demo { --ag-ikinci: #fbbf24 } }',
  '.demo .ag-kosul { font-size: .8125rem; line-height: 1.5; color: var(--soluk); margin: -.6rem 0 1rem }',
  '.demo .ag-satis { margin-top: 1.1rem; font-size: .875rem; line-height: 1.45 }',
  '.demo .ag-satis table { display: table; width: 100%; margin: 0; font-size: inherit }',
  '.demo .ag-satis caption { text-align: left; font-weight: 600; color: var(--koyu); padding-bottom: .3rem }',
  '.demo .ag-satis :is(th, td) { padding: .4rem .55rem; text-align: left; vertical-align: top; white-space: normal }',
  '.demo .ag-satis thead th { font-size: .75rem; font-weight: 400; color: var(--soluk) }',
  '.demo .ag-satis tbody th { font-weight: 400; width: 38% }',
  '.demo .ag-satis td strong { white-space: nowrap }',
  '.demo .ag-satis small { display: block; font-size: .75rem; color: var(--soluk) }',
  '.demo .ag-satis p { font-size: .8125rem; line-height: 1.5; margin: .5rem 0 0 }',
  '.ag-tanim { display: block }',
  '.demo .ag-harita { display: block; width: 100%; height: auto; margin-top: 1.1rem;',
  '  background: var(--bg); box-shadow: inset 0 0 0 1px var(--cizgi); border-radius: .4rem }',
  '.ag-ulke { fill: var(--soluk); fill-opacity: .1; stroke: var(--soluk); stroke-opacity: .5; stroke-width: .8; stroke-linejoin: round }',
  '.ag-gebze { --ag-renk: var(--vurgu) }',
  '.ag-ikinci { --ag-renk: var(--ag-ikinci) }',
  '.ag-gebze, .ag-ikinci { fill: var(--ag-renk); stroke: var(--ag-renk); stroke-width: 1.6 }',
  '.ag-gebze.bos, .ag-ikinci.bos { fill: var(--bg) }',
  '.ag-malsiz { fill: none; stroke: var(--soluk); stroke-dasharray: 2 1.5 }',
  '.ag-tesis { stroke: var(--bg); stroke-width: 1.5 }',
  '.ag-yazi { fill: var(--koyu); stroke: var(--bg); stroke-width: 4; paint-order: stroke; stroke-linejoin: round;',
  '  font-family: var(--arayuz); font-size: 17px; font-weight: 600; text-anchor: middle }',
  '.demo .ag-sayim { font-size: .8125rem; line-height: 1.5; margin: .6rem 0 0 }',
  '.demo .ag-anahtar { display: flex; flex-flow: row wrap; gap: .35rem 1.1rem; font-size: .8125rem; margin: .8rem 0 0; padding: 0; list-style: none }',
  '.ag-anahtar li { display: inline-flex; align-items: center; gap: .4rem; margin: 0 }',
  '.ag-anahtar svg { width: 1rem; height: 1rem }',
  '.demo .ag-ayrinti { margin-top: 1rem; font-size: .8125rem }',
  '.demo .ag-ayrinti summary { cursor: pointer; font-weight: 600; color: var(--koyu) }',
  '.demo .ag-acik { color: var(--soluk); font-size: .75rem; margin: .8rem 0 0 }',
]

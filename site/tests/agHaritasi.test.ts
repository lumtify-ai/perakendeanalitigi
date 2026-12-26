// site/tests/agHaritasi.test.ts
//
// Ağ Tasarımı demosunun haritası (src/lib/agHaritasi.ts): üst üste binen mağazaların aralanması, işaretlerin
// gruplanması, resmin başlığı ve renklerin okunurluğu. Türkiye'nin çizgisi ve izdüşüm demoHaritasi.ts'tendir.
import { describe, expect, it } from 'vitest'
import { AG_STILI, adYeri, agBasligi, aralikliNoktalar, isaretGruplari, type AgKonumlari } from '../src/lib/agHaritasi'
import { haritaNoktasi, type Nokta } from '../src/lib/demoHaritasi'

const konumlar: AgKonumlari = {
  // Altısı aynı noktada, biri Gebze'nin üstünde, ikisi yalnız.
  magazalar: [...Array.from({ length: 6 }, () => [28.98, 41.02] as Nokta), [29.43, 40.8], [41.27, 39.9], [35.49, 38.72]],
  tesisler: { GEBZE: { ad: 'Gebze', nokta: [29.43, 40.8] }, ANKARA: { ad: 'Ankara', nokta: [32.56, 39.97] } },
}
const uzaklik = (a: number[], b: number[]) => Math.hypot(a[0] - b[0], a[1] - b[1])

describe('ağ haritası', () => {
  it('üst üste binen mağazaları aralar, yalnız olanı yerinde bırakır, tesisin üstünü boşaltır', () => {
    const p = aralikliNoktalar(konumlar)
    for (let i = 0; i < p.length; i++) {
      for (let j = 0; j < i; j++) expect(uzaklik(p[i], p[j]), `${i}-${j}`).toBeGreaterThan(8)
      for (const t of Object.values(konumlar.tesisler)) {
        expect(uzaklik(p[i], haritaNoktasi(t.nokta).map(Number)), String(i)).toBeGreaterThan(10)
      }
      expect(uzaklik(p[i], haritaNoktasi(konumlar.magazalar[i]).map(Number)), String(i)).toBeLessThan(25)
    }
    expect(p[7]).toEqual(haritaNoktasi(konumlar.magazalar[7]).map(Number))
    expect(aralikliNoktalar(konumlar)).toEqual(p) // her build aynı
  })

  it('mağazaları tesise ve yola göre gruplar; bilinmeyen haneyi ve eksik uzunluğu reddeder', () => {
    const p = aralikliNoktalar(konumlar)
    const g = isaretGruplari({ tesis: 'ANKARA', magaza: 'kkkppkK-P' }, p)
    expect(g.map((x) => [x.kod, x.noktalar.length])).toEqual([['k', 4], ['p', 2], ['K', 1], ['P', 1], ['-', 1]])
    expect(g[2].noktalar).toEqual([p[6]])
    // Tesis şekille de ayrılır, taşıma yolu dolguyla da: renk tek başına bilgi taşımaz.
    expect(new Set(g.map((x) => `${x.isaret} ${x.sinif.split(' ').pop()}`)).size).toBe(5)
    expect(g[0].isaret).not.toBe(g[2].isaret)
    expect(() => isaretGruplari({ magaza: 'kkkppkk-x' }, p)).toThrow()
    expect(() => isaretGruplari({ magaza: 'kk' }, p)).toThrow()
    expect(() => isaretGruplari({ magaza: 'kkkppkK-p' }, p)).toThrow() // ikinci tesis yokken ondan mal alan mağaza
  })

  it('tesisin adı hiçbir mağazayı ve tesisi örtmez, tesisin yakınında durur', () => {
    const p = aralikliNoktalar(konumlar)
    for (const [kimlik, { ad, nokta }] of Object.entries(konumlar.tesisler)) {
      const [x, y] = adYeri(kimlik, konumlar, p)
      expect(uzaklik([x, y], haritaNoktasi(nokta).map(Number)), ad).toBeLessThan(60)
      const engel = [...p, ...Object.values(konumlar.tesisler).map((t) => haritaNoktasi(t.nokta).map(Number))]
      // Yazının kutusu: taban çizgisinin 13 üstünden 1 altına, harf başına yarım genişlik 4,8.
      expect(engel.filter(([a, b]) => Math.abs(a - x) < 4.8 * ad.length && b > y - 13 && b < y + 1), ad).toEqual([])
    }
  })

  it('ikinci tesisin adı Gebze’nin adına değmez', () => {
    const p = aralikliNoktalar(konumlar)
    // Gebze'nin adını Ankara'nın tek başına seçeceği yere koyunca Ankara kayar.
    const yer = adYeri('ANKARA', konumlar, p)
    const [x, y] = adYeri('ANKARA', konumlar, p, { ad: 'Gebze', yer })
    expect(Math.abs(x - yer[0]) > 4.8 * ('Ankara'.length + 'Gebze'.length) || Math.abs(y - yer[1]) > 14).toBe(true)
  })

  it('başlık sayıları verir', () => {
    expect(agBasligi(konumlar, { tesis: 'ANKARA', magaza: 'kkkppkK-P' })).toBe(
      "Türkiye haritasında 9 mağaza. Gebze'den mal alan 6 mağaza: 4 çoğunlukla kamyonla, 2 çoğunlukla parsiyelle. " +
        'İkinci tesis Ankara; oradan mal alan 2 mağaza: 1 çoğunlukla kamyonla, 1 çoğunlukla parsiyelle. Malı olmayan 1 mağaza.',
    )
    expect(agBasligi(konumlar, { magaza: 'kkkkkkkkk' })).toBe(
      "Türkiye haritasında 9 mağaza. Gebze'den mal alan 9 mağaza: 9 çoğunlukla kamyonla, 0 çoğunlukla parsiyelle.",
    )
  })

  it('ikinci tesisin rengi iki temada da harita zemininden en az 4,5:1 ayrılır', () => {
    const parlaklik = (hex: string) =>
      [1, 3, 5]
        .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
        .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
        .reduce((t, c, i) => t + c * [0.2126, 0.7152, 0.0722][i], 0)
    const [acik, koyu] = [...AG_STILI.join('\n').matchAll(/--ag-ikinci: (#[0-9a-f]{6})/g)].map(([, renk]) => parlaklik(renk))
    expect((parlaklik('#fbfbfc') + 0.05) / (acik + 0.05)).toBeGreaterThan(4.5)
    expect((koyu + 0.05) / (parlaklik('#0f172a') + 0.05)).toBeGreaterThan(4.5)
  })
})

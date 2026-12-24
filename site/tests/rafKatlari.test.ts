// site/tests/rafKatlari.test.ts
import { describe, expect, it } from 'vitest'
import { KAT_STILI, esikAraligi, katBasligi, katBolmesi, katKutusu, katYolu, katZemini, type Boya } from '../src/lib/rafKatlari'

// İki koridor, üç raf, rafta iki göz. Sıra koridor, raf, göz: ilk koridorun sol sütunu 3,3,0; sağı 1,0,1.
const SINIFLAR = '313001' + '000020'
const BOYA: Boya = { hafta: 2, esikler: [1, 50, 200] }

describe('raf katları', () => {
  it('aynı sütunda art arda gelen gözler tek çizgidir, ön raf alttadır', () => {
    expect(katYolu(SINIFLAR, 3, 3)).toBe('M2 15V5')
    expect(katYolu(SINIFLAR, 3, 1)).toBe('M10 15V10M10 5V0')
    expect(katYolu(SINIFLAR, 3, 2)).toBe('M14 5V0')
  })

  it('çizgilerin boyu, sınıftaki göz sayısı kadar raftır', () => {
    for (const sinif of [1, 2, 3]) {
      const boy = [...katYolu(SINIFLAR, 3, sinif).matchAll(/M\d+ (\d+)V(\d+)/g)].reduce((n, [, a, b]) => n + Number(a) - Number(b), 0)
      expect(boy / 5, String(sinif)).toBe([...SINIFLAR].filter((s) => s === String(sinif)).length)
    }
  })

  it('zemin ve raf bölmeleri birer çizgidir ve planı kaplar; kesikleri göz sütunu ve raf aralığıdır', () => {
    expect(katZemini(2, 3)).toEqual({ d: 'M0 7.5H24', kalinlik: 15 })
    expect(katBolmesi(2, 3)).toEqual({ d: 'M12 0V15', kalinlik: 24 })
    expect(katKutusu(2, 3)).toBe('-2 -2 28 29')
    // Kesiklerin toplamı bir koridordur (sol göz, boşluk, sağ göz) ve bir raftır.
    const kesik = (sinif: string) => {
      const stil = KAT_STILI.find((x) => x.startsWith(`.${sinif} {`))!
      return stil.match(/stroke-dasharray: ([\d. ]+)/)![1].trim().split(' ').reduce((n, x) => n + Number(x), 0)
    }
    expect(kesik('kat-raf')).toBe(12)
    expect(kesik('kat-bolme')).toBeCloseTo(5)
  })

  it('başlık renge bağlı kalmaz: her sınıfın göz sayısını aralığıyla söyler', () => {
    expect([1, 2, 3].map((n) => esikAraligi(BOYA, n))).toEqual(['1–49', '50–199', '200 ve üstü'])
    expect(katBasligi(3, { satir: 4, siniflar: SINIFLAR }, BOYA)).toBe(
      'En üst kat, depoya üstten bakış. Önceki iki haftada 200 ve üstü satır: 2 göz, 50–199 satır: 1 göz, 1–49 satır: 2 göz, satırı olmayan ya da boş: 7 göz.',
    )
  })
})

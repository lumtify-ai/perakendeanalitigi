// site/tests/depoPlani.test.ts
import { describe, expect, it } from 'vitest'
import { gozNoktalari, planAciklamasi, planBasligi, planOlcusu, rezervAlani, turSaydamligi, turYolu, yolNoktalari, type Plan } from '../src/lib/depoPlani'

describe('depo planı', () => {
  it('tur azsa her tur daha belirgin çizilir, çoksa üst üste binme okunur', () => {
    for (const n of [1, 2, 3]) expect(turSaydamligi(n), String(n)).toBe(0.4)
    expect(turSaydamligi(6)).toBeLessThan(turSaydamligi(3))
    expect(turSaydamligi(6)).toBeGreaterThan(turSaydamligi(12))
    for (const n of [12, 47, 200]) expect(turSaydamligi(n), String(n)).toBe(0.16)
  })

  it('örnek turun anlatımı bir ve iki turda da doğrudur; göz ilk geçtiği yerde tanımlanır', () => {
    const metin = planAciklamasi({ koridorlar: [1.5, 4.5] } as Plan)
    expect(metin).toContain('uzunluğa göre dizilince ortada kalan (ortada iki tur varsa kısası)')
    expect(metin).not.toContain('öbür turların')
    expect(metin.slice(metin.indexOf('göz') - 40, metin.indexOf('göz') + 10)).toContain('raftaki yeri, yani gözü')
  })

  it('kat planı da varsa tur planı "Büyük plan"dır ve süredeki kalabalık söylenir; yoksa metin eskisidir', () => {
    const plan = { koridorlar: [1.5, 4.5] } as Plan
    expect(planAciklamasi(plan)).toMatch(/^Plan, depoya/)
    expect(planAciklamasi(plan)).not.toContain('kalabalık')
    const katli = planAciklamasi({ ...plan, katlar: [] })
    expect(katli).toMatch(/^Büyük plan, depoya/)
    expect(katli).toContain('kalabalıkken herkesin yavaşlaması da içindedir. Geç kalan')
  })

  it('kısa yazılan tur aynı köşelerden geçer, aynı göz bir kez çizilir', () => {
    const plan = { koridorlar: [1.5, 4.5], raflar: [0.7, 2.1], boy: 2.8, turlar: [{ gozler: [[1.5, 0.7], [4.5, 2.1]] }, { gozler: [[1.5, 0.7]] }] } as Plan
    const yol = [[3, -7], [3, 0], [1.5, 0], [1.5, 0.7], [1.5, 0], [3, 0], [3, -7]]
    let [x, y] = [NaN, NaN]
    const koseler = [...turYolu(plan, yol).matchAll(/M([\d.]+) ([\d.]+)|H([\d.]+)|V([\d.]+)/g)].map(([, mx, my, h, v]) => {
      ;[x, y] = mx ? [Number(mx), Number(my)] : [h ? Number(h) : x, v ? Number(v) : y]
      return [x, y]
    })
    expect(koseler).toEqual(yolNoktalari(plan, yol).split(' ').map((n) => n.split(',').map(Number)))
    expect(() => turYolu(plan, [[0, 0], [1, 1]])).toThrow('köşeden')
    expect(gozNoktalari(plan).match(/M/g)).toHaveLength(2)
  })

  it('iade masalı plan masayı da içine alır, başlığını kendi taşır; masasız planın ölçüsü ve başlığı eskisidir', () => {
    const plan = { koridorlar: [1.5, 4.5], raflar: [0.7, 2.1], boy: 2.8, sevk: [3, -7], turlar: [] } as unknown as Plan
    expect(planOlcusu(plan).genislik).toBe(Math.round((6 + 2.8) * 12.5))
    expect(rezervAlani(plan)).toBeUndefined()
    expect(planBasligi(plan, 4)).toContain('4 sipariş')
    const masali = { ...plan, sevk: [9, -7], masa: { ad: 'İade masası', rezerv_x: 7.5 }, baslik: 'Bir araba' } as Plan
    const { genislik } = planOlcusu(masali)
    expect(genislik).toBe(Math.round((12 + 2.8) * 12.5))
    expect(planBasligi(masali, 0)).toBe('Bir araba')
    // Çerçevenin sağı resmin kenarında açık kalır; solu son toplama koridorunun rafından sonradır.
    const [, sag, sol] = rezervAlani(masali)!.d.match(/^M([\d.]+) [\d.]+H([\d.]+)V/)!.map(Number)
    expect(sag).toBeCloseTo(genislik, 0)
    expect(sol).toBeGreaterThan((6 + 1.4) * 12.5 - 1)
  })
})

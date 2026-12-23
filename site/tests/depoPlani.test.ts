// site/tests/depoPlani.test.ts
import { describe, expect, it } from 'vitest'
import { planAciklamasi, turSaydamligi, type Plan } from '../src/lib/depoPlani'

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
})

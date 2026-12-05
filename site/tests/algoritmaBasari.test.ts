// site/tests/algoritmaBasari.test.ts
//
// Algoritma Başarısı dizisi yeni bir koşuya dayanmaz: dokuz dizinin
// yayımlanmış sonuçlarını yan yana koyar. Kural (spec 2026-12-05 R1): dizinin
// her sayısı, dizinin dışındaki yayımlanmış bir yazıda aynen geçer. Yeni
// türetilmiş bir sayı (iki dizinin farkı, bir toplam) bu testte düşer.
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

const YAZI_KOKU = join(__dirname, '..', 'src', 'content', 'yazi')
const DIZI = join('is-zekasi', 'algoritma-basari')

function mdxDosyalari(kok: string): string[] {
  return readdirSync(kok, { withFileTypes: true, recursive: true })
    .filter((g) => g.isFile() && g.name.endsWith('.mdx'))
    .map((g) => join(g.parentPath, g.name))
}

function govde(dosya: string): string {
  const metin = readFileSync(dosya, 'utf8')
  // Ön bilgi (--- ... ---) sayılmaz; özetteki sayı gövdede de geçmeli.
  return metin.replace(/^---[\s\S]*?\n---\n/, '')
}

/** 1.234.567,89 · 97,8 · 0,596 · 2 gibi sayı dizgeleri. */
function sayilar(metin: string): string[] {
  return [...metin.matchAll(/\d+(?:[.,]\d+)*/g)].map((e) => e[0])
}

function kacisli(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

describe('Algoritma Başarısı dizisi', () => {
  const tumu = mdxDosyalari(YAZI_KOKU)
  const dizininki = tumu.filter((d) => d.includes(DIZI))
  const kaynak = tumu
    .filter((d) => !d.includes(DIZI))
    .map(govde)
    .join('\n')

  it('üç yazısı var', () => {
    expect(dizininki.length).toBe(3)
  })

  for (const dosya of dizininki) {
    const ad = dosya.slice(dosya.lastIndexOf(DIZI) + DIZI.length + 1)
    it(`${ad}: her sayı yayımlanmış başka bir yazıda geçer`, () => {
      const eksik = new Set<string>()
      for (const sayi of sayilar(govde(dosya))) {
        const desen = new RegExp(`(?<![\\d.,])${kacisli(sayi)}(?![\\d]|[.,]\\d)`)
        if (!desen.test(kaynak)) eksik.add(sayi)
      }
      expect([...eksik]).toEqual([])
    })
  }
})

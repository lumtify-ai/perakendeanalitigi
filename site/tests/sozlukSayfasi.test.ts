// site/tests/sozlukSayfasi.test.ts
import { describe, expect, it } from 'vitest'
import {
  kelimeSay,
  sozlukSayfalariniDogrula,
  terimAdresi,
  terimiGecenYazilar,
  TERIM_SAYFASI_ASGARI_KELIME,
  type TerimGirdi,
  type TerimYazisi,
} from '../src/lib/sozlukSayfasi'

const uzunGovde = (n: number) => Array.from({ length: n }, (_, i) => `kelime${i}`).join(' ')

function yazi(id: string, body: string, durum?: string): TerimYazisi {
  return { id, body, data: durum ? { durum } : {} }
}

describe('terimAdresi', () => {
  it('sayfası olan terim kendi adresine, olmayan çapaya gider', () => {
    expect(terimAdresi('str', true)).toBe('/sozluk/str/')
    expect(terimAdresi('cover', false)).toBe('/sozluk/#cover')
    expect(terimAdresi('cover', undefined)).toBe('/sozluk/#cover')
  })
})

describe('kelimeSay', () => {
  it('okurun gördüğü sözcükleri sayar, adres ve işaretleri saymaz', () => {
    expect(kelimeSay('STR, **satılan** adedin [oranıdır](/sozluk/#str).')).toBe(4)
    expect(kelimeSay('## Nasıl hesaplanır\n\n| a | b |\n|---|---|\n| 1 | 2 |')).toBe(6)
    expect(kelimeSay('<span class="x">iki kelime</span>')).toBe(2)
  })

  it('tire ve yalnız işaretten oluşan parçalar kelime değildir', () => {
    expect(kelimeSay('- bir\n- iki — üç')).toBe(3)
  })
})

describe('terimiGecenYazilar', () => {
  const yazilar = [
    yazi('b/x/ikinci', 'Bir <T k="str">STR</T> cümlesi.'),
    yazi('a/x/birinci', "Başka <T k='str'>oran</T>."),
    yazi('a/x/taslak', '<T k="str">STR</T>', 'hazirlaniyor'),
    yazi('a/x/baska', '<T k="strateji">x</T> ve <T k="cover">cover</T>'),
  ]

  it('terimi tam adıyla geçen yayındaki yazıları id sırasıyla verir', () => {
    expect(terimiGecenYazilar(yazilar, 'str').map((y) => y.id)).toEqual(['a/x/birinci', 'b/x/ikinci'])
  })

  it('hiç geçmiyorsa boş döner', () => {
    expect(terimiGecenYazilar(yazilar, 'moq')).toEqual([])
  })
})

describe('sozlukSayfalariniDogrula', () => {
  const yazilar = [yazi('a/x/y', '<T k="str">STR</T>')]
  const gecerli: TerimGirdi = {
    id: 'str',
    body: uzunGovde(TERIM_SAYFASI_ASGARI_KELIME),
    data: { sayfa: true, aramaBasligi: 'STR nedir?' },
  }

  it('geçerli madde hata vermez, sayfası olmayan madde denetlenmez', () => {
    const kisa: TerimGirdi = { id: 'cover', body: 'kısa', data: {} }
    expect(sozlukSayfalariniDogrula([gecerli, kisa], yazilar)).toEqual([])
  })

  it('arama başlığı eksikse söyler', () => {
    const hatalar = sozlukSayfalariniDogrula([{ ...gecerli, data: { sayfa: true } }], yazilar)
    expect(hatalar.join('\n')).toContain('aramaBasligi')
  })

  it('kısa gövdeyi kelime sayısıyla reddeder', () => {
    const hatalar = sozlukSayfalariniDogrula(
      [{ ...gecerli, body: uzunGovde(TERIM_SAYFASI_ASGARI_KELIME - 1) }],
      yazilar,
    )
    expect(hatalar.join('\n')).toContain(`${TERIM_SAYFASI_ASGARI_KELIME - 1} kelime`)
  })

  it('hiçbir yayındaki yazıda geçmeyen maddeyi reddeder', () => {
    const hatalar = sozlukSayfalariniDogrula([gecerli], [yazi('a/x/y', '<T k="str">x</T>', 'hazirlaniyor')])
    expect(hatalar.join('\n')).toContain('<T k="str">')
  })
})

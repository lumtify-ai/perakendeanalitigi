// site/tests/demoBicim.test.ts
//
// Demo kartlarındaki sayının biçimi. Bileşen değeri `toLocaleString('tr-TR')`
// ile basıyordu; bu, Mağaza Gruplama demosunda ARI 1.0'ı "1", kararlılık
// 0.97'yi "0,97" gösteriyordu, oysa rapor ve yazılar bu ölçütleri üç
// ondalıkla basar ("1,000", "0,970"). Ondalık sayısı ölçüt başına bir
// sözlükten gelir; sözlükte olmayan ölçütler eskisi gibi basılır, öteki
// dizilerin demoları değişmez.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { demoDegeri } from '../src/lib/demoBicim'

describe('demoDegeri', () => {
  it('kümeleme ölçütlerini üç ondalıkla basar', () => {
    expect(demoDegeri('hakem_ari', 1)).toBe('1,000')
    expect(demoDegeri('hakem_ari', 0.022)).toBe('0,022')
    expect(demoDegeri('siluet', 0.308)).toBe('0,308')
    expect(demoDegeri('siluet', 0.27)).toBe('0,270')
    expect(demoDegeri('kararlilik', 0.97)).toBe('0,970')
  })

  it('beden ve koli ölçütlerini raporun basamağıyla basar', () => {
    // Rapor ilk 4 hafta yüzdelerini bir ondalıkla (%97,0 gibi sıfırlı da),
    // brüt kârı tam TL olarak basar; sıfır ondalık "97" olarak düşmemeli.
    expect(demoDegeri('bulunabilirlik_ilk4', 96.5)).toBe('96,5')
    expect(demoDegeri('bulunabilirlik_ilk4', 97)).toBe('97,0')
    expect(demoDegeri('beden_kayip_payi_ilk4', 58.4)).toBe('58,4')
    expect(demoDegeri('kirik_cift_pay_yuzde_ilk4', 2)).toBe('2,0')
    expect(demoDegeri('brut_kar_tl', 535940376)).toBe('535.940.376')
  })

  it('indirim takvimi ölçütlerini bir ondalıkla basar, eksi sıfırı düşürür', () => {
    // Rapor milyon TL, bin adet ve yüzdeleri bir ondalıkla basar; 82.0 "82"
    // olarak düşmemeli, yuvarlanınca sıfır olan fark "-0,0" görünmemeli.
    expect(demoDegeri('olu_stok_bin', 4.3)).toBe('4,3')
    expect(demoDegeri('markdown_mtl', 14)).toBe('14,0')
    expect(demoDegeri('son_str', 82)).toBe('82,0')
    expect(demoDegeri('tf_str', 50)).toBe('50,0')
    expect(demoDegeri('tf_str', 46.6)).toBe('46,6')
    // İlk Sevkiyat'ın kartı ayrı anahtar: tam sayı değeri eskisi gibi düşer.
    expect(demoDegeri('tam_fiyat_str', 54)).toBe('54')
    expect(demoDegeri('katki_farki_mtl', 0.5)).toBe('0,5')
    expect(demoDegeri('katki_farki_mtl', -0.2)).toBe('-0,2')
    expect(demoDegeri('katki_farki_mtl', 0)).toBe('0,0')
    expect(demoDegeri('katki_farki_mtl', -0)).toBe('0,0')
  })

  it('kırıklık transferi ölçütlerini raporun basamağıyla basar', () => {
    // Net fark ve iki dönüş yüzdesi bir ondalıkla (3 "3,0" olarak), kırık
    // beden farkı tam sayı olarak basılır; yuvarlanınca sıfır eksi görünmez.
    expect(demoDegeri('net_fark_mtl', 3)).toBe('3,0')
    expect(demoDegeri('net_fark_mtl', -0.04)).toBe('0,0')
    expect(demoDegeri('saha_donus_yuzde', 41)).toBe('41,0')
    expect(demoDegeri('etki_donus_yuzde', 12.34)).toBe('12,3')
    expect(demoDegeri('kirik_beden_farki', 1234)).toBe('1.234')
    expect(demoDegeri('kirik_beden_farki', 1234.4)).toBe('1.234')
  })

  it('koleksiyonu daraltmak ölçütlerini raporun basamağıyla basar', () => {
    // Rapor alt kategorinin katkı farkını milyon TL iki ondalıkla (DEMO tablosu),
    // adetleri tam sayı basar; yuvarlanınca sıfır eksi görünmez.
    expect(demoDegeri('alt_katki_farki_mtl', -1.5)).toBe('-1,50')
    expect(demoDegeri('alt_katki_farki_mtl', 0)).toBe('0,00')
    expect(demoDegeri('alt_katki_farki_mtl', -0.001)).toBe('0,00')
    expect(demoDegeri('kesilen_plan_adet', 4800)).toBe('4.800')
  })

  it('Demo.astro kırıklık transferi ölçütlerine etiket verir', () => {
    // Etiket eksikse okuyucu 'net_fark_mtl' gibi ham anahtarı görürdü.
    const kaynak = readFileSync(
      fileURLToPath(new URL('../src/components/Demo.astro', import.meta.url)),
      'utf8',
    )
    for (const [olcut, etiket] of [
      ['net_fark_mtl', 'Net fark (milyon TL)'],
      ['kirik_beden_farki', 'Kırık beden farkı'],
      ['saha_donus_yuzde', 'Alınanın satışa dönüşü (%)'],
      ['etki_donus_yuzde', 'Gerçek ek satış (%)'],
    ]) {
      expect(kaynak, olcut).toContain(`${olcut}: '${etiket}'`)
    }
  })

  it('Depo Toplama kartlarını raporun hanesiyle basar', () => {
    // Rapor DEMO tablosu: metre, dakika ve sipariş başına metre bir ondalık; tur ve sipariş tam sayı.
    expect(demoDegeri('yurunen_metre', 4520)).toBe('4.520,0')
    expect(demoDegeri('toplama_dakika', 118)).toBe('118,0')
    expect(demoDegeri('siparis_basina_metre', 13.7)).toBe('13,7')
    expect(demoDegeri('siparis_basina_dakika', 2.5)).toBe('2,50')
    expect(demoDegeri('tur_sayisi', 47)).toBe('47')
    expect(demoDegeri('toplanan_siparis', 1250)).toBe('1.250')
    expect(demoDegeri('gec_siparis', 0)).toBe('0')
  })

  it('Ağ Tasarımı kartlarını raporun hanesiyle, farkları işaretiyle basar', () => {
    // Rapor DEMO tablosu: para milyon TL bir ondalık, gün iki ondalık; farkta artı da yazılır.
    expect(demoDegeri('yillik_fatura_mtl', 35)).toBe('35,0')
    expect(demoDegeri('bugunku_farki_mtl', 6.4)).toBe('+6,4')
    expect(demoDegeri('bugunku_farki_mtl', -16.1)).toBe('−16,1')
    expect(demoDegeri('ort_teslim_gunu', 1.9)).toBe('1,90')
    expect(demoDegeri('duzeltilmis_farki_mtl', 1.6)).toBe('+1,6')
    expect(demoDegeri('duzeltilmis_farki_mtl', 0)).toBe('0,0')
    expect(demoDegeri('duzeltilmis_farki_mtl', 0.04)).toBe('0,0')
    expect(demoDegeri('duzeltilmis_farki_mtl', -0.04)).toBe('0,0')
  })

  it('Açma-Kapama Transferi farklarını bin TL, tam sayı ve işaretle basar', () => {
    for (const olcut of ['sezonluk_ciro_bin', 'devamli_kar_bin', 'tasima_farki_bin', 'net_farki_bin']) {
      expect(demoDegeri(olcut, 4633), olcut).toBe('+4.633')
      expect(demoDegeri(olcut, -28), olcut).toBe('−28')
      expect(demoDegeri(olcut, 0), olcut).toBe('0')
    }
  })

  it('Müşteri Terk Tahmini harcamasını milyon TL, bir ondalıkla basar', () => {
    expect(demoDegeri('gelmeyen_harcama_mtl', 300)).toBe('300,0')
    expect(demoDegeri('gelmeyen_kisi', 35310)).toBe('35.310')
  })

  it('Tedarikçi Performansı farklarını milyon TL, tekrar siparişi adet olarak işaretle basar', () => {
    for (const olcut of ['alim_farki_mtl', 'ciro_farki_mtl', 'alim_sonrasi_fark_mtl']) {
      expect(demoDegeri(olcut, 4), olcut).toBe('+4,0')
      expect(demoDegeri(olcut, -12.3), olcut).toBe('−12,3')
    }
    expect(demoDegeri('rpt_farki_adet', -13040)).toBe('−13.040')
  })

  it('Talep Tahmini: tahmin farkı yüzde, ilk sipariş adet, kalan mal milyon TL, hepsi işaretli', () => {
    expect(demoDegeri('tahmin_farki_yuzde', -52)).toBe('−52')
    expect(demoDegeri('ilk_alim_farki_adet', 13040)).toBe('+13.040')
    expect(demoDegeri('kalan_farki_mtl', -11.5)).toBe('−11,5')
    expect(demoDegeri('kalan_farki_mtl', 2)).toBe('+2,0')
  })

  it('Ürün Sıralama: tıklama bir ondalık, fark işaretli yüzde, ilk 10 payı tam yüzde', () => {
    expect(demoDegeri('tiklama_100', 114)).toBe('114,0')
    expect(demoDegeri('tiklama_farki_yuzde', 35)).toBe('+35')
    expect(demoDegeri('tiklama_farki_yuzde', 0)).toBe('0')
    expect(demoDegeri('ilk10_satis_yuzde', 49)).toBe('49')
    expect(demoDegeri('bedenli_tiklama_100', 97.5)).toBe('97,5')
  })

  it('Yaşam Boyu Değer: tam TL ve tam yüzde', () => {
    expect(demoDegeri('kalan_ort_tl', 4049)).toBe('4.049')
    expect(demoDegeri('kalan_ortanca_tl', 0)).toBe('0')
    expect(demoDegeri('gelmeyen_yuzde', 21)).toBe('21')
    expect(demoDegeri('ust_beste_yuzde', 39)).toBe('39')
  })

  it('sözlükte olmayan ölçütü eskisi gibi basar', () => {
    for (const [olcut, deger] of [
      ['en_kucuk_kume', 7],
      ['bulunabilirlik', 69.51],
      ['net_kar_tl', 1234567],
      ['tam_fiyat_str', 52.7],
      ['sure_sn', 0.5],
    ] as const) {
      expect(demoDegeri(olcut, deger), olcut).toBe(deger.toLocaleString('tr-TR'))
    }
  })

  it('Demo.astro değeri bu biçimleyiciyle basar', () => {
    const kaynak = readFileSync(
      fileURLToPath(new URL('../src/components/Demo.astro', import.meta.url)),
      'utf8',
    )
    expect(kaynak).toContain('demoDegeri(olcut, sonuclar[anahtar].ozet[olcut])')
    expect(kaynak).not.toContain(".toLocaleString('tr-TR')")
  })
})

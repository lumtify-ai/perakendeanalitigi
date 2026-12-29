// site/src/lib/demoBicim.ts

/**
 * Demo kartında sabit ondalıkla basılan ölçütler. Rapor ve yazılar bu
 * ölçütleri bu kadar ondalıkla basar; `toLocaleString` sondaki sıfırları
 * attığı için ARI 1.0 "1", kararlılık 0.97 "0,97", bulunabilirlik 97.0 "97"
 * görünürdü.
 */
const ONDALIK: Record<string, number> = {
  hakem_ari: 3,
  kararlilik: 3,
  siluet: 3,
  // Beden ve Koli: rapor ilk 4 hafta yüzdelerini bir ondalıkla, brüt kârı
  // tam TL olarak basar.
  bulunabilirlik_ilk4: 1,
  beden_kayip_payi_ilk4: 1,
  kirik_cift_pay_yuzde_ilk4: 1,
  brut_kar_tl: 0,
  // İndirim Takvimi: rapor para ve adet kartlarını bir ondalıkla basar
  // (milyon TL, bin adet, yüzde). Tam fiyat STR kartı `tf_str` adıyla gelir:
  // İlk Sevkiyat demosunun `tam_fiyat_str` kartı tam sayı basmaya devam eder,
  // sözlüğe girmez; yoksa o demonun çıktısı değişirdi.
  katki_farki_mtl: 1,
  olu_stok_bin: 1,
  markdown_mtl: 1,
  son_str: 1,
  tf_str: 1,
  // Kırıklık Transferi: rapor net farkı milyon TL, dönüşleri yüzde olarak
  // bir ondalıkla, kırık beden farkını tam sayı basar.
  net_fark_mtl: 1,
  kirik_beden_farki: 0,
  saha_donus_yuzde: 1,
  etki_donus_yuzde: 1,
  // Yaşam Eğrisi: rapor ölçüt oranlarını üç, parayı iki ondalıkla basar ve demo değerleri
  // doğrudan o hücrelerden gelir (bkz. vakalar/yasam-egrisi/senaryolar.py). Hane raporunkinden
  // ayrılırsa demo raporda bulunmayan bir sayı basar.
  wape: 3,
  simetrik_wape: 3,
  evre2_yanlilik: 3,
  kuyruk_ort: 3,
  katki_mtl: 2,
  // Koleksiyonu Daraltmak: rapor alt kategorinin katkı farkını milyon TL olarak iki ondalıkla basar
  // (DEMO tablosu; vakalar/rasyonalizasyon/senaryolar.py değerleri oradan taşır). Adet kartları tam sayıdır.
  alt_katki_farki_mtl: 2,
  // Rota Optimizasyonu: rapor taşıma maliyetini bin TL, palet doluluğunu yüzde olarak bir
  // ondalıkla basar (DEMO tablosu; vakalar/rota-optimizasyonu/senaryolar.py). Adetler tam sayı.
  tasima_bin_tl: 1,
  palet_doluluk_yuzde: 1,
  // Depo Toplama: rapor metreyi ve dakikayı bir, sipariş başına dakikayı iki ondalıkla basar (DEMO tablosu;
  // vakalar/depo-toplama/senaryolar.py). Tur ve sipariş tam sayı.
  yurunen_metre: 1,
  toplama_dakika: 1,
  siparis_basina_metre: 1,
  siparis_basina_dakika: 2,
  // Ağ Tasarımı: rapor parayı milyon TL olarak bir, teslim gününü iki ondalıkla basar (DEMO tablosu;
  // vakalar/ag-tasarimi/senaryolar.py).
  yillik_fatura_mtl: 1,
  bugunku_farki_mtl: 1,
  duzeltilmis_farki_mtl: 1,
  ort_teslim_gunu: 2,
  // Açma-Kapama Transferi: rapor farkları bin TL olarak tam sayı basar (DEMO tablosu; vakalar/acma-kapama/senaryolar.py).
  sezonluk_ciro_bin: 0,
  devamli_kar_bin: 0,
  tasima_farki_bin: 0,
  net_farki_bin: 0,
  // Müşteri Terk Tahmini: rapor harcamayı milyon TL olarak bir ondalıkla basar (DEMO tablosu; vakalar/musteri-terk/senaryolar.py).
  gelmeyen_harcama_mtl: 1,
  // Tedarikçi Performansı: rapor farkları milyon TL olarak bir ondalıkla, tekrar siparişi adet olarak basar (DEMO tablosu; vakalar/tedarikci-performans/senaryolar.py).
  alim_farki_mtl: 1,
  ciro_farki_mtl: 1,
  alim_sonrasi_fark_mtl: 1,
  rpt_farki_adet: 0,
  // Talep Tahmini: rapor tahmin farkını yüzde, ilk siparişi adet, kalan malı milyon TL olarak basar (DEMO tablosu; vakalar/talep-tahmini/senaryolar.py).
  tahmin_farki_yuzde: 0,
  ilk_alim_farki_adet: 0,
  kalan_farki_mtl: 1,
  // Ürün Sıralama: rapor 100 liste görüntülemesindeki tıklamayı bir ondalıkla, farkı ve payı tam yüzde olarak basar (DEMO tablosu; vakalar/urun-siralama/senaryolar.py).
  tiklama_100: 1,
  tiklama_farki_yuzde: 0,
  ilk10_satis_yuzde: 0,
  bedenli_tiklama_100: 1,
  // Yaşam Boyu Değer: rapor kalan değeri tam TL, payları tam yüzde olarak basar (DEMO tablosu; vakalar/ltv/senaryolar.py).
  kalan_ort_tl: 0,
  kalan_ortanca_tl: 0,
  gelmeyen_yuzde: 0,
  ust_beste_yuzde: 0,
}

/** Artısı da yazılan farklar. Eksi, satış tablosundaki gibi "−" yazılır. */
const ISARETLI = new Set([
  'bugunku_farki_mtl',
  'duzeltilmis_farki_mtl',
  'sezonluk_ciro_bin',
  'devamli_kar_bin',
  'tasima_farki_bin',
  'net_farki_bin',
  'alim_farki_mtl',
  'ciro_farki_mtl',
  'alim_sonrasi_fark_mtl',
  'rpt_farki_adet',
  'tahmin_farki_yuzde',
  'ilk_alim_farki_adet',
  'kalan_farki_mtl',
  'tiklama_farki_yuzde',
])

/** Bir demo ölçütünün değerini Türkçe sayı biçimiyle basar. */
export function demoDegeri(olcut: string, deger: number): string {
  const ondalik = ONDALIK[olcut]
  if (ondalik === undefined) return deger.toLocaleString('tr-TR')
  // Yuvarlanınca sıfır çıkan değer eksi işaretsiz basılır ("-0,0" değil).
  if (Math.abs(deger) < 0.5 / 10 ** ondalik) deger = 0
  const metin = deger.toLocaleString('tr-TR', {
    minimumFractionDigits: ondalik,
    maximumFractionDigits: ondalik,
  })
  if (!ISARETLI.has(olcut)) return metin
  return deger > 0 ? `+${metin}` : metin.replace('-', '−')
}

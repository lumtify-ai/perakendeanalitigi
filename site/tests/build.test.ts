// site/tests/build.test.ts
import { execSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readdirSync, readFileSync, existsSync } from 'node:fs'
import { join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import matter from 'gray-matter'
import { beforeAll, describe, expect, it } from 'vitest'
import { algoritmaBul, asamaBul, HARITA } from '../src/data/harita'
import { INGILIZCE_SITE, ingilizceCiftleri, ingilizceYolu } from '../src/lib/ingilizce'
import { kelimeSay } from '../src/lib/sozlukSayfasi'
import { ANADOLU, TRAKYA } from '../src/lib/turkiyeSiniri'
import type { Nokta } from '../src/lib/demoHaritasi'
import {
  aktifAlgoritmalar,
  asamalar,
  diziler,
  diziSiralamasi,
  noindexBeklenen,
  YAZI_KOKU,
  yayindakiYaziSayisi,
} from './yardimci/icerikDurumu'

const DIST = fileURLToPath(new URL('../dist/', import.meta.url))
/** astro.config.mjs'deki `site`; site haritası mutlak adres basar. */
const SITE = 'https://perakendeanalitigi.com'
/** src/layouts/Temel.astro'nun `dizinlenmesin` ile bastığı etiket. */
const NOINDEX = '<meta name="robots" content="noindex">'


function oku(yol: string): string {
  return readFileSync(DIST + yol, 'utf-8')
}

/**
 * dist altindaki butun HTML dosyalari, DIST'e gore egik cizgili yollarla.
 *
 * Site genelinde gecerli olmasi gereken vaatler (JavaScript yok, tarih yok)
 * yalnizca bir iki ornek sayfada test edilirse yeni bir sablon sessizce
 * vaadi bozabilir. Bu yardimci, kontrolu agacin tamamina yayar.
 */
function tumSayfalar(): { yol: string; html: string }[] {
  const sonuc: { yol: string; html: string }[] = []
  function gez(dizin: string) {
    for (const ad of readdirSync(dizin, { withFileTypes: true })) {
      const tamYol = join(dizin, ad.name)
      if (ad.isDirectory()) gez(tamYol)
      else if (ad.name.endsWith('.html')) {
        sonuc.push({
          yol: relative(DIST, tamYol).split(sep).join('/'),
          html: readFileSync(tamYol, 'utf-8'),
        })
      }
    }
  }
  gez(DIST)
  return sonuc
}

// JSON-LD disindaki her <script>. Yapay zeka tarayicilari JS calistirmaz;
// JavaScript'e bagli her sey onlar icin yok demektir.
const SCRIPT_DESENI = /<script(?![^>]*type="application\/ld\+json")/

beforeAll(() => {
  execSync('npm run build', { cwd: fileURLToPath(new URL('..', import.meta.url)), stdio: 'inherit' })
}, 300_000)

describe('build çıktısı', () => {
  it('ana sayfa kökte üretilir, dil öneki yok', () => {
    expect(existsSync(DIST + 'index.html')).toBe(true)
    expect(existsSync(DIST + 'tr')).toBe(false)
  })

  it('eski /tr/ adresleri kalıcı olarak yeni yerine taşınır', () => {
    // Site 2026-08-30'a kadar /tr/ önekiyle yayımlandı. Dışarıda paylaşılmış
    // her eski bağlantı bu satıra bağlı; düşerse hepsi 404 olur.
    expect(oku('_redirects')).toMatch(/^\/tr\/\*\s+\/:splat\s+301$/m)
  })

  it('eğik çizgisiz /tr de taşınır', () => {
    // `/tr/*` deseni çıplak `/tr`'yi yakalamaz — Cloudflare orada 404 döner.
    // Search Console 2026-09-03'te tam bu adresi "Bulunamadı (404)" olarak
    // raporladı. Ayrı bir satır gerekiyor; bu kökteki eski 302 sıçraması
    // değil, yalnızca eski bağlantıları izleyen ziyaretçinin ödediği bedel.
    expect(oku('_redirects')).toMatch(/^\/tr\s+\/\s+301$/m)
  })

  it('robots.txt her tarayıcıya açık ve izni açıkça yazıyor', () => {
    // Sitenin bütün stratejisi alıntılanmak üzerine kurulu; hiçbir tarayıcı
    // engellenmez. Content-Signal yazılmazsa site sahibi "ne izin verir ne
    // yasaklar" sayılır, o yüzden dört sinyal de açıkça yazılı (2026-09-03).
    const robots = oku('robots.txt')
    expect(robots).toMatch(/^User-agent: \*$/m)
    expect(robots).toMatch(/^Allow: \/$/m)
    expect(robots).toMatch(/^Content-Signal: search=yes,ai-input=yes,ai-train=yes,use=full$/m)
    expect(robots).not.toMatch(/^Disallow:\s*\/\s*$/m)
    expect(robots).toContain('Sitemap: https://perakendeanalitigi.com/sitemap-index.xml')
  })

  it('sayfa dili türkçe işaretlenir', () => {
    expect(oku('index.html')).toContain('lang="tr"')
  })
})

describe('dağıtım yapılandırması', () => {
  const KOK = fileURLToPath(new URL('../', import.meta.url))

  it('wrangler yapılandırması dist dizinini gösterir', () => {
    // Dosyanın varlığı içeriği kadar önemli: wrangler yapılandırma
    // bulamayınca kendi auto-config akışını koşuyor, @astrojs/cloudflare
    // adaptörünü kuruyor ve build'i çakıyor. 2026-09-03'te iki dağıtım
    // üst üste böyle düştü.
    const yapilandirma = readFileSync(KOK + 'wrangler.jsonc', 'utf-8')
    expect(yapilandirma).toMatch(/"directory":\s*"\.\/dist"/)
  })

  it('olmayan adres özel 404 sayfasını sunar', () => {
    // Varsayılan `none` gövdesiz 404 döndürür; canlıda ölçüldü, 0 bayt
    // geliyordu ve üretilen 404.html hiç sunulmuyordu (2026-09-03).
    const yapilandirma = readFileSync(KOK + 'wrangler.jsonc', 'utf-8')
    expect(yapilandirma).toMatch(/"not_found_handling":\s*"404-page"/)
    expect(existsSync(DIST + '404.html')).toBe(true)
  })

  it('cloudflare adaptörü bağımlılıklara girmez', () => {
    // Site tamamen statik; SSR adaptörüne ihtiyacı yok ve Astro 7 ile
    // uyumsuz. Bir araç onu sessizce eklerse bu test düşer.
    const pkg = JSON.parse(readFileSync(KOK + 'package.json', 'utf-8'))
    const hepsi = { ...pkg.dependencies, ...pkg.devDependencies }
    expect(Object.keys(hepsi)).not.toContain('@astrojs/cloudflare')
  })

  it('Worker yalnız sayaç adresinde önce çalışır', () => {
    // Sayfalar statik kalmalı: Worker her isteğe girerse süre, kota ve
    // arıza yüzeyi bütün siteye yayılır. Dosya JSONC olduğu için metne bakılır.
    const yapilandirma = readFileSync(KOK + 'wrangler.jsonc', 'utf-8')
    expect(yapilandirma).toMatch(/"run_worker_first":\s*\[\s*"\/sayac\.gif"\s*\]/)
    expect(yapilandirma).toMatch(/"main":\s*"worker\/index\.ts"/)
  })

  it('sayaç gerçek bir dosyayla gölgelenmez', () => {
    expect(existsSync(DIST + 'sayac.gif')).toBe(false)
  })

  it('wrangler sürümü sabitlenmiş', () => {
    // `npx wrangler deploy` yoksa en güncelini indirir; 4.128.0'daki
    // auto-config davranışı tam da böyle, biz hiçbir şey değiştirmeden geldi.
    const pkg = JSON.parse(readFileSync(KOK + 'package.json', 'utf-8'))
    expect(pkg.devDependencies.wrangler).toMatch(/^\d+\.\d+\.\d+$/)
  })
})

describe('içerik koleksiyonları', () => {
  it('beş koleksiyon da dolu', async () => {
    const { readdirSync } = await import('node:fs')
    const icerik = fileURLToPath(new URL('../src/content/', import.meta.url))
    for (const ad of ['alan', 'dizi', 'yazi', 'sozluk', 'kadro']) {
      expect(readdirSync(icerik + ad).length).toBeGreaterThan(0)
    }
  })
})

describe('temel düzen', () => {
  it('üst menü her sayfada var', () => {
    const html = oku('index.html')
    expect(html).toContain('href="/veri-seti/"')
    expect(html).toContain('href="/sozluk/"')
  })

  it('sayfa açıklaması meta olarak basılır', () => {
    expect(oku('index.html')).toContain('name="description"')
  })

  it('hiçbir sayfada tarih görünmez', () => {
    // Ana spec'in başarısızlık işareti: "son yazı: 4 ay önce"
    const html = oku('index.html')
    expect(html).not.toMatch(/\d{1,2}\s+(Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık)/)
  })
})

describe('sözlük terim sayfaları', () => {
  // Sözlük tek sayfaydı; aranan terimler kendi sayfasını aldı
  // (src/lib/sozlukSayfasi.ts). İlk dalga Search Console ve arama
  // önerilerinden seçildi; RPT, replenishment ve markdown bilerek yok,
  // onların aynı aramayı karşılayan alan sayfası var.
  const SOZLUK_KOKU = fileURLToPath(new URL('../src/content/sozluk/', import.meta.url))
  const sayfaliMaddeler = () =>
    readdirSync(SOZLUK_KOKU)
      .filter((ad) => ad.endsWith('.md'))
      .map((ad) => ({ id: ad.slice(0, -3), data: matter(readFileSync(SOZLUK_KOKU + ad, 'utf-8')).data }))
      .filter((m) => m.data.sayfa === true)

  // İkinci dalga: sitede karşılığı olmayan, aranan iki terim (stok devir
  // hızı, OTB). Üçüncü dalga: kısa maddesi olan, dizisi yayında, aranan beş
  // terim (lead time, LFL, parsiyel, churn, LTV), ardından beş terim daha
  // (ABC analizi, cross-dock, fiyat esnekliği, cover, kontrol grubu). Yeni bir
  // madde sayfalanırsa bu listeye bilerek eklenir.
  it('ilk dalganın on, ikinci dalganın iki, üçüncü dalganın on maddesi ve kâr marjı sayfalı', () => {
    expect(sayfaliMaddeler().map((m) => m.id).sort()).toEqual(
      [
        'asorti', 'atil-stok', 'kanibalizasyon', 'kiriklik', 'moq', 'option', 'ros', 'safety-stock', 'sku', 'str',
        'otb', 'stok-devir-hizi',
        'ayni-magaza-buyumesi', 'musteri-terki', 'parsiyel', 'tedarik-suresi', 'yasam-boyu-deger',
        'abc-analizi', 'aktarma', 'cover', 'fiyat-esnekligi', 'kontrol-grubu',
        'kar-marji',
      ].sort(),
    )
  })

  it('her terim sayfası arama başlığını, tanımı, işaretlemeyi ve yazı bağlarını taşır', () => {
    for (const { id, data } of sayfaliMaddeler()) {
      const html = oku(`sozluk/${id}/index.html`)
      expect(html, id).toContain(`<title>${data.aramaBasligi} · perakendeanalitigi.com</title>`)
      expect(html, id).toContain(`<h1>${data.aramaBasligi}</h1>`)
      expect(html, id).toContain(`<link rel="canonical" href="${SITE}/sozluk/${id}/">`)
      expect(html, id).toContain('"@type":"DefinedTerm"')
      expect(html, id).toContain('href="/sozluk/"')
      expect(html, id).not.toContain('noindex')
      const bolum = html.slice(html.indexOf('id="bu-sitede"'))
      expect(bolum.match(/<li><a href="\/[a-z-]+\/[a-z0-9/-]+\/">/g)?.length ?? 0, id).toBeGreaterThan(0)
    }
  })

  it('sözlük sayfası sayfalı maddeyi kısa tanımla bırakır ve sayfasına bağlar', () => {
    const html = oku('sozluk/index.html')
    for (const { id } of sayfaliMaddeler()) {
      const bas = html.indexOf(`id="${id}"`)
      expect(bas, id).toBeGreaterThan(-1)
      const bolum = html.slice(bas, html.indexOf('</section>', bas))
      expect(bolum, id).toContain(`href="/sozluk/${id}/"`)
      expect(bolum, id).toContain('class="ayrinti"')
    }
  })

  it('hiçbir sayfa sayfalı maddeye çapayla bağlanmaz, bütün sözlük bağları çözülür', () => {
    const sayfali = new Set(sayfaliMaddeler().map((m) => m.id))
    const sozluk = oku('sozluk/index.html')
    for (const { yol, html } of tumSayfalar()) {
      for (const [, madde] of html.matchAll(/href="\/sozluk\/#([^"]+)"/g)) {
        expect(sayfali.has(madde), `${yol} → #${madde}`).toBe(false)
        expect(sozluk, `${yol} → #${madde}`).toContain(`id="${madde}"`)
      }
      for (const [, madde] of html.matchAll(/href="\/sozluk\/([a-z0-9-]+)\/"/g)) {
        expect(existsSync(DIST + `sozluk/${madde}/index.html`), `${yol} → ${madde}`).toBe(true)
      }
    }
  })

  it('yazıdaki terim bağı terim sayfasına gider', () => {
    const html = oku('temeller/urun-hiyerarsisi/index.html')
    expect(html).toContain('href="/sozluk/option/"')
    expect(html).toContain('href="/sozluk/sku/"')
  })

  it('terim sayfaları site haritasında', () => {
    const harita = oku('sitemap-0.xml')
    for (const { id } of sayfaliMaddeler()) {
      expect(harita, id).toContain(`<loc>${SITE}/sozluk/${id}/</loc>`)
    }
  })

  it('RPT, replenishment ve indirim alan sayfaları aranan soruyu başlıkta taşır, H1 haritadaki adda kalır', () => {
    const rpt = oku('rpt/index.html')
    expect(rpt).toMatch(/<title>RPT ne demek\?[^<]* · perakendeanalitigi\.com<\/title>/)
    expect(rpt).toContain('<h1>RPT</h1>')
    expect(oku('replenishment/index.html')).toMatch(/<title>Replenishment ne demek\?[^<]*<\/title>/)
    const allocation = oku('allocation/index.html')
    expect(allocation).toMatch(/<title>Allocation ne demek\?[^<]*<\/title>/)
    expect(allocation).toContain('<h1>Allocation — ilk sevkiyat</h1>')
    // Gösterim alan üç sorgu sayfada ara başlık olarak durur (Search Console, 2026-12-29).
    for (const soru of ['RPT sipariş ne demek?', 'RPT ürün ne demek?']) expect(rpt).toContain(`>${soru}</h2>`)
    expect(oku('indirim/index.html')).toMatch(/<title>[^<]*[Mm]arkdown[^<]*<\/title>/)
  })

  it('hiçbir iki sayfa aynı <title>’ı taşımaz', () => {
    // "Başarı Nasıl Ölçülür" on üç dizinin, "Bu Karar Nasıl Verilir" dokuzunun
    // yazısıdır. Başlık yalnız yazının adı olunca on üç sayfa aynı <title>'ı
    // basıyordu ve Search Console onların çoğunu "tarandı, dizine eklenmedi"
    // diye bıraktı (2026-12-29). Dizili yazının <title>'ı dizi adını da taşır.
    const sayfalar = new Map<string, string[]>()
    for (const { yol, html } of tumSayfalar()) {
      const baslik = html.match(/<title>([^<]*)<\/title>/)![1]
      sayfalar.set(baslik, [...(sayfalar.get(baslik) ?? []), yol])
    }
    const yinelenen = [...sayfalar].filter(([, yollar]) => yollar.length > 1)
    expect(yinelenen).toEqual([])
  })

  it('dizili yazının <title>’ı dizi adını taşır, H1 yazının adında kalır', () => {
    const html = oku('indirim/indirim-takvimi/basari-nasil-olculur/index.html')
    expect(html).toContain('<title>Başarı Nasıl Ölçülür: İndirim Takvimi · perakendeanalitigi.com</title>')
    expect(html).toContain('<h1>Başarı Nasıl Ölçülür</h1>')
    expect(html).toContain('"headline":"Başarı Nasıl Ölçülür"')
  })

  it('hiçbir sayfada kelime bağlantıya boşluksuz yapışmaz', () => {
    // Astro, metin satırı ile alt satırdaki <a> arasındaki satır sonunu boşluk
    // saymaz: ana sayfa "HikâyelerdekiAli, Veli ve Pelin" basıyordu. Kaynakta
    // boşluk {' '} ile açıkça yazılır.
    const HARF = '0-9A-Za-zçğıöşüÇĞİÖŞÜâ'
    const yapisik = new RegExp(`[${HARF}:;,.]<a href=|</a>[${HARF}]`)
    const suclular = tumSayfalar()
      .filter(({ html }) => yapisik.test(html.replace(/<(script|style|svg)\b[\s\S]*?<\/\1>/g, '')))
      .map(({ yol }) => yol)
    expect(suclular).toEqual([])
  })

  it('ana sayfa ve sözlük, kendi sayfası olan her terime doğrudan bağlanır', () => {
    // Terim sayfaları sitenin arama sorusuna en yakın sayfalarıdır; ana sayfa
    // dış bağlantıların çoğunu alır. Aradaki yol tek tık olmalı.
    const ana = oku('index.html')
    const sozluk = oku('sozluk/index.html')
    const dizin = sozluk.slice(sozluk.indexOf('class="terim-sayfalari"'), sozluk.indexOf('</nav>', sozluk.indexOf('class="terim-sayfalari"')))
    const sayfalilar = sayfaliMaddeler()
    expect(sayfalilar.length).toBeGreaterThanOrEqual(12)
    for (const { id, data } of sayfalilar) {
      expect(ana, id).toContain(`<a href="/sozluk/${id}/">${data.aramaBasligi}</a>`)
      expect(dizin, id).toContain(`href="/sozluk/${id}/"`)
    }
  })

  it('her demo sayfası dizisinin kendi açıklamasını basar, ortak kalıbı değil', () => {
    // Yirmi demo sayfası "… demosu: parametreleri değiştirin, önerinin nasıl
    // değiştiğini görün." kalıbını basıyordu; fark yalnız dizinin adıydı.
    const demolu = diziler().filter((dizi) => dizi.demo)
    expect(demolu.length).toBeGreaterThanOrEqual(20)
    const kok = fileURLToPath(new URL('../src/content/dizi/', import.meta.url))
    for (const { alan, dizi } of demolu) {
      const kimlik = `${alan}/${dizi}`
      const { data } = matter(readFileSync(join(kok, alan, `${dizi}.md`), 'utf-8'))
      const aciklama = String(data.demoAciklama ?? '').replace(/\s+/g, ' ').trim()
      expect(aciklama.length, kimlik).toBeGreaterThan(80)
      const html = oku(`${kimlik}/demo/index.html`)
      expect(html, kimlik).toContain(`<meta name="description" content="${aciklama}">`)
      expect(html, kimlik).not.toContain('parametreleri değiştirin')
    }
  })
})

describe('sözlük', () => {
  it('sözlük sayfası her maddeyi çapayla basar', () => {
    const html = oku('sozluk/index.html')
    expect(html).toContain('id="cover"')
    expect(html).toContain('id="kiriklik"')
    expect(html).toContain('Sell-Through Rate')
  })

  it('kırıklık dizilerinin terimleri sözlükte, kırıklık iki tanımı taşır', () => {
    const html = oku('sozluk/index.html')
    for (const madde of ['atil-stok', 'tekleme', 'asorti', 'std']) {
      expect(html, madde).toContain(`id="${madde}"`)
    }
    // Kırıklığın gövdesi kendi sayfasına taşındı (sözlük terim sayfaları).
    const kiriklik = oku('sozluk/kiriklik/index.html')
    expect(kiriklik).toContain('Net kırıklık')
    expect(kiriklik).toContain('Brüt kırıklık')
    expect(kiriklik).toContain('yüzde 40')
    expect(kiriklik).toContain('4/7')
    expect(kiriklik).toContain('Blok Transfer dizisi alıcı seçerken daha dar bir tanımla çalışır')
    expect(kiriklik).toContain('biri sıfırsa set kırık sayılır.')
  })

  it('kırıklık transferi yayında: haritada etkin, altı yazısı sırayla, kapak ve yazılar dizinlenir', () => {
    // Sonuç yazısı gelince dizi yayımlanmış sayılır: algoritma yazılmış
    // görünür, kapak noindex basmaz, altı yazı ve demo site haritasına girer.
    expect(oku('transfer/index.html')).toContain(
      'algoritma--aktif"><span class="durum-noktasi durum-noktasi--aktif" aria-hidden="true">●</span><span class="algoritma-adi">Kırıklık transferi (tekleme)</span>',
    )
    const kapak = oku('transfer/kiriklik-transferi/index.html')
    expect(kapak).not.toContain(NOINDEX)
    const site = oku('sitemap-0.xml')
    const yazilar = [
      'tek-kalan-bedenler',
      'karar-nasil-verilir',
      'kural-tabanli-yontem',
      'satis-potansiyeli',
      'transferi-kurmak',
      'basari-nasil-olculur',
    ]
    const yerler = yazilar.map((yazi) => kapak.indexOf(`href="/transfer/kiriklik-transferi/${yazi}/"`))
    expect(yerler.every((y) => y > -1), 'kapak altı yazıya bağlanır').toBe(true)
    expect([...yerler].sort((a, b) => a - b), 'kapak yazıları sırayla listeler').toEqual(yerler)
    for (const yazi of yazilar) {
      expect(oku(`transfer/kiriklik-transferi/${yazi}/index.html`), yazi).not.toContain(NOINDEX)
      expect(site, yazi).toContain(`/transfer/kiriklik-transferi/${yazi}/`)
    }
  })

  it('kırıklık transferi: hikâye kadroyla açılır, kadran beşinci yazıda, köprü yalnız sonda', () => {
    const KOK = 'transfer/kiriklik-transferi/'
    expect(oku(KOK + 'tek-kalan-bedenler/index.html')).toContain('kadro-kutusu')
    expect(oku(KOK + 'transferi-kurmak/index.html')).toContain('Net fark (milyon TL)')
    const son = oku(KOK + 'basari-nasil-olculur/index.html')
    expect(son.split('lumtify-koprusu').length - 1, 'köprü tam bir kez').toBe(1)
    const kopru = son.slice(son.indexOf('lumtify-koprusu'), son.indexOf('</aside>', son.indexOf('lumtify-koprusu')))
    expect(kopru).toContain('eksik beden kalan bedenlerin satışını düşürmüyor')
    expect(kopru).toContain('vericinin')
    expect(kopru).toContain('Let Us Make Trade Intelligent For You')
    expect(son).toContain('sergileme etkisi yok')
    for (const yazi of ['tek-kalan-bedenler', 'karar-nasil-verilir', 'kural-tabanli-yontem', 'satis-potansiyeli', 'transferi-kurmak']) {
      expect(oku(`${KOK}${yazi}/index.html`), yazi).not.toContain('lumtify-koprusu')
    }
  })

  it('kavram dizisi Kırıklık ve Atıl Stok yayında, hikâyesiz ve sonuçsuz', () => {
    // Ruling R32: kavram dizisi hikâye ve sonuç yazısı istemez; iki anlatım
    // yazısıyla yayımlanır, haritada yazıldı görünür, site haritasına girer.
    expect(oku('is-zekasi/index.html')).toContain(
      'algoritma--aktif"><span class="durum-noktasi durum-noktasi--aktif" aria-hidden="true">●</span><span class="algoritma-adi">Kırıklık ve atıl stok analizi</span>',
    )
    const kapak = oku('is-zekasi/kiriklik-atil-stok/index.html')
    expect(kapak).not.toContain(NOINDEX)
    for (const yazi of ['kiriklik-nedir', 'atil-stok-nedir']) {
      const yol = `/is-zekasi/kiriklik-atil-stok/${yazi}/`
      expect(kapak, yazi).toContain(`href="${yol}"`)
      expect(oku(`is-zekasi/kiriklik-atil-stok/${yazi}/index.html`), yazi).not.toContain(NOINDEX)
      expect(oku('sitemap-0.xml'), yazi).toContain(yol)
    }
    // Blok Transfer'in dar tanım notu genel tanıma bağlanır (R-PF2).
    expect(oku('transfer/blok-transfer/karar-nasil-verilir/index.html')).toContain(
      'href="/is-zekasi/kiriklik-atil-stok/kiriklik-nedir/"',
    )
  })

  it('depo terimleri sözlükte: göz ve slotting, kendi sayfaları açılmadan', () => {
    const html = oku('sozluk/index.html')
    for (const madde of ['goz', 'slotting']) {
      expect(html, madde).toContain(`id="${madde}"`)
      expect(existsSync(DIST + `sozluk/${madde}/index.html`), madde).toBe(false)
    }
  })

  it('sözlük DefinedTermSet olarak işaretlenir', () => {
    expect(oku('sozluk/index.html')).toContain('DefinedTermSet')
  })

  it('tooltip tanımı HTML içinde durur', () => {
    // Yapay zekâ tarayıcıları JS çalıştırmaz; tanım DOM'da olmalı
    const html = oku('transfer/blok-transfer/sonuclar/index.html')
    expect(html).toContain('class="terim"')
    expect(html).toContain('yeterlilik süresi')
  })

  it('tooltip için script üretilmez', () => {
    const html = oku('transfer/blok-transfer/sonuclar/index.html')
    expect(html).not.toMatch(/<script(?![^>]*type="application\/ld\+json")/)
  })
})

describe('kadro', () => {
  it('kadro sayfası üç karakteri de tanıtır', () => {
    const html = oku('kadro/index.html')
    expect(html).toContain('Ali')
    expect(html).toContain('Veli')
    expect(html).toContain('Pelin')
    expect(html).toContain('Allocator')
    expect(html).toContain('Planner')
  })
})

describe('yazı sayfası', () => {
  it('dizili yazı üretilir', () => {
    expect(existsSync(DIST + 'transfer/blok-transfer/sonuclar/index.html')).toBe(true)
  })

  it('tekil alanın yazısı üretilir', () => {
    expect(existsSync(DIST + 'temeller/urun-hiyerarsisi/index.html')).toBe(true)
  })

  it('rozet ve kırıntı yolu basılır', () => {
    const html = oku('transfer/blok-transfer/sonuclar/index.html')
    expect(html).toContain('rozet-sonuc')
    expect(html).toContain('BreadcrumbList')
    expect(html).toContain('href="/transfer/blok-transfer/"')
  })

  it('teknik ve sonuç yazıları TechArticle işaretlenir', () => {
    expect(oku('transfer/blok-transfer/sonuclar/index.html')).toContain('TechArticle')
  })

  it('hikâye yazısı Article işaretlenir', () => {
    const html = oku('transfer/blok-transfer/magazanin-sorunu/index.html')
    expect(html).toContain('"@type":"Article"')
  })

  it('dizi gezinmesi önceki ve sonrakini verir', () => {
    const html = oku('transfer/blok-transfer/matematiksel-model/index.html')
    expect(html).toContain('href="/transfer/blok-transfer/karar-nasil-verilir/"')
    expect(html).toContain('href="/transfer/blok-transfer/sql-ve-greedy/"')
  })

  it('hikâye yazısı kadro kutusuyla açılır', () => {
    const html = oku('transfer/blok-transfer/magazanin-sorunu/index.html')
    expect(html).toContain('kadro-kutusu')
    expect(html).toContain('Allocator')
  })
})

describe('Mağaza Gruplama dizisi', () => {
  const KOK = 'magaza-kumeleme/magaza-gruplama/'

  it('hikâye yazısı kadro kutusuyla açılır', () => {
    const html = oku(KOK + 'ali-nin-anadolu-magazasi/index.html')
    expect(html).toContain('kadro-kutusu')
    expect(html.indexOf('kadro-kutusu')).toBeLessThan(html.indexOf('<h2'))
  })

  it('kapak altı yazıyı sırayla listeler ve demoya bağlanır', () => {
    const html = oku(KOK + 'index.html')
    const sira = [
      'ali-nin-anadolu-magazasi',
      'karar-nasil-verilir',
      'kural-tabanli-yontem',
      'makine-ogrenmesiyle-gruplama',
      'kumeyi-kullanmak',
      'basari-nasil-olculur',
    ]
    const yerler = sira.map((slug) => html.indexOf(`href="/${KOK}${slug}/"`))
    expect(yerler.every((y) => y > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    expect(html).toContain(`href="/${KOK}demo/"`)
  })

  it('ilk iki yazı sözlüğün üç yeni maddesine bağlanır', () => {
    const iki = oku(KOK + 'ali-nin-anadolu-magazasi/index.html') + oku(KOK + 'karar-nasil-verilir/index.html')
    for (const madde of ['kume', 'ciro-sinifi', 'satis-karisimi']) {
      expect(iki, madde).toContain(`href="/sozluk/#${madde}"`)
    }
  })
})

describe('Beden ve Koli dizisi', () => {
  const KOK = 'assortment/beden-koli/'

  it('hikâye yazısı kadro kutusuyla açılır', () => {
    const html = oku(KOK + 'l-bedeni-yine-bitti/index.html')
    expect(html).toContain('kadro-kutusu')
    expect(html.indexOf('kadro-kutusu')).toBeLessThan(html.indexOf('<h2'))
  })

  it('kapak altı yazıyı sırayla listeler ve demoya bağlanır', () => {
    const html = oku(KOK + 'index.html')
    const sira = [
      'l-bedeni-yine-bitti',
      'karar-nasil-verilir',
      'beden-egrisini-okumak',
      'koliyi-tasarlamak',
      'ilk-sevkiyatta-sinamak',
      'basari-nasil-olculur',
    ]
    const yerler = sira.map((slug) => html.indexOf(`href="/${KOK}${slug}/"`))
    expect(yerler.every((y) => y > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    expect(html).toContain(`href="/${KOK}demo/"`)
  })

  it('ilk iki yazı beden eğrisi, koli ve açık adet maddelerine bağlanır', () => {
    const iki = oku(KOK + 'l-bedeni-yine-bitti/index.html') + oku(KOK + 'karar-nasil-verilir/index.html')
    for (const madde of ['beden-egrisi', 'koli', 'acik-adet']) {
      expect(iki, madde).toContain(`href="/sozluk/#${madde}"`)
    }
  })

  it('assortment aşaması Sezon Öncesi haritasında diziye bağlanır', () => {
    const html = oku('sezon-oncesi/index.html')
    expect(html).toContain('href="/assortment/"')
    expect(html).toContain(`href="/${KOK}"`)
  })
})

describe('İndirim Takvimi dizisi', () => {
  const KOK = 'indirim/indirim-takvimi/'

  it('hikâye yazısı kadro kutusuyla açılır', () => {
    const html = oku(KOK + 'iki-lacivert-tulum/index.html')
    expect(html).toContain('kadro-kutusu')
    // Yer tutucu gövdede başlık yok; başlık gelince kutu ondan önce kalmalı.
    const baslik = html.indexOf('<h2')
    if (baslik > -1) expect(html.indexOf('kadro-kutusu')).toBeLessThan(baslik)
  })

  it('kapak altı yazıyı sırayla listeler ve demoya bağlanır', () => {
    const html = oku(KOK + 'index.html')
    const sira = [
      'iki-lacivert-tulum',
      'karar-nasil-verilir',
      'kural-tabanli-yontem',
      'indirim-ne-kadar-sattirir',
      'takvimi-kurmak',
      'basari-nasil-olculur',
    ]
    const yerler = sira.map((slug) => html.indexOf(`href="/${KOK}${slug}/"`))
    expect(yerler.every((y) => y > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    expect(html).toContain(`href="/${KOK}demo/"`)
  })

  it('sözlüğün üç yeni maddesi var ve dizideki sözlük bağları sözlükte çözülür', () => {
    const sozluk = oku('sozluk/index.html')
    for (const madde of ['markdown', 'fiyat-esnekligi', 'olu-stok']) {
      expect(sozluk, madde).toContain(`id="${madde}"`)
    }
    // Dizideki her sözlük bağı sözlükte bir çapaya çıkmalı.
    for (const slug of ['iki-lacivert-tulum', 'karar-nasil-verilir']) {
      const html = oku(KOK + slug + '/index.html')
      for (const [, madde] of html.matchAll(/href="\/sozluk\/#([^"]+)"/g)) {
        expect(sozluk, madde).toContain(`id="${madde}"`)
      }
    }
  })

  it('ilk iki yazı sözlüğün üç yeni maddesine bağlanır', () => {
    const iki = oku(KOK + 'iki-lacivert-tulum/index.html') + oku(KOK + 'karar-nasil-verilir/index.html')
    for (const madde of ['markdown', 'olu-stok']) {
      expect(iki, madde).toContain(`href="/sozluk/#${madde}"`)
    }
    // Fiyat esnekliği sonradan kendi sayfasına çıktı.
    expect(iki).toContain('href="/sozluk/fiyat-esnekligi/"')
  })

  it('indirim aşaması Sezon İçi haritasında diziye bağlanır, aşama sayfası dizinlenir', () => {
    // İlk iki yazı yayında: aşama aktif, haritada /indirim/ bağını taşır ve
    // aşama sayfası artık noindex basmaz.
    const harita = oku('sezon-ici/index.html')
    expect(harita).toContain('İndirim, promosyon ve kampanya')
    expect(harita).toContain('href="/indirim/"')
    expect(harita).toContain(`href="/${KOK}"`)
    const asama = oku('indirim/index.html')
    expect(asama).toContain(`href="/${KOK}"`)
    expect(asama).not.toContain(NOINDEX)
  })
})

describe('Yaşam Eğrisi dizisi', () => {
  const KOK = 'range-plan/yasam-egrisi/'

  it('alan ve dizi kapağı üretilir, alan kapağı diziyi listeler, kapak demoya bağlanır', () => {
    const alan = oku('range-plan/index.html')
    expect(alan).toContain(`href="/${KOK}"`)
    const kapak = oku(KOK + 'index.html')
    expect(kapak).toContain('Yaşam Eğrisi')
    expect(kapak).toContain(`href="/${KOK}demo/"`)
  })

  it('demo sayfası üretilir, kartların etiketi var ve ham anahtar sızmıyor', async () => {
    // Kartlar (iki WAPE, evre 2 yanlılığı, kuyruk ortalaması, sezon katkısı)
    // Demo.astro'nun ETIKETLER sözlüğünden, basamak demoBicim.ts'ten gelir;
    // etiket eksikse okuyucu 'evre2_yanlilik' görür.
    const { default: veri } = await import('../src/data/senaryolar/yasam-egrisi.json')
    const ilk = Object.keys(veri.sonuclar)[0]
    const olcutler = Object.keys(veri.sonuclar[ilk as keyof typeof veri.sonuclar].ozet)
    expect([...olcutler].sort()).toEqual(['evre2_yanlilik', 'katki_mtl', 'kuyruk_ort', 'simetrik_wape', 'wape'])
    const html = oku(KOK + 'demo/index.html')
    for (const etiket of [
      'Eğri hatası, WAPE',
      'Eğri hatası, simetrik WAPE',
      'İndirim döneminde yanlılık (tahmin ÷ gerçek)',
      'Kuyrukta ortalama sapma',
      'Sezon katkısı (milyon TL)',
    ]) {
      expect(html, etiket).toContain(`<dt>${etiket}</dt>`)
    }
    for (const olcut of olcutler) {
      expect(html, olcut).not.toContain(`<dt>${olcut}</dt>`)
    }
    // Yazım kuralı, dizi geneli: yayımlanan metinde takvim tarihi, yıl ya da sezon
    // kodu geçmez — ölçülen sezonlar mevsim adıyla anılır (rapor `AW24 (kış)` basar
    // ki proza mevsim kelimesini kullanabilsin). Kural demo sayfası için burada,
    // yazı kaynakları için aşağıdaki expect'te zorlanıyor; dal incelemesi C1 bu
    // sınıfın görev başına okunduğunda görünmediğini ölçtü.
    //
    // Kapının kapsamı, abartmamak için: aşağıdaki expect kuralın **yalnız sezon
    // kodu** kısmını zorlar. Yıl ve takvim tarihi kapıda değil (bugün ikisi de
    // temiz: yazı kaynaklarında yıl ve tarih yok). Onları da kapıya bağlamak yeni
    // bir davranış ve kendi incelemesini hak ediyor.
    expect(html).toContain('kış sezonu')
    expect(html).not.toContain('AW24')

    // Bütün yazı kaynakları (yalnız bu dizi değil): tek `expect`, kaçan dosyayı adıyla söyler.
    const kodlar = (readdirSync(YAZI_KOKU, { recursive: true }) as string[])
      .filter((ad) => ad.endsWith('.mdx'))
      .flatMap((ad) => {
        const metin = readFileSync(join(YAZI_KOKU, ad), 'utf-8')
        return [...metin.matchAll(/\b(?:AW|SS)\d{2}\b/g)].map(
          ([kod]) => `${ad.split(sep).join('/')}: ${kod}`,
        )
      })
    expect(kodlar).toEqual([])
  })

  it('yaşam eğrisi senaryosu sözleşmeye uyar, oran kartları üç ondalıkla basılır', async () => {
    const { default: veri } = await import('../src/data/senaryolar/yasam-egrisi.json')
    const beklenen = veri.parametreler.reduce(
      (carpim: number, p: { degerler: unknown[] }) => carpim * p.degerler.length,
      1,
    )
    expect(Object.keys(veri.sonuclar).length).toBe(beklenen)
    const html = oku(KOK + 'demo/index.html')
    for (const [etiket, ondalik] of [
      ['Eğri hatası, WAPE', 3],
      ['Sezon katkısı (milyon TL)', 2],
    ] as [string, number][]) {
      const degerler = html
        .split(`<dt>${etiket}</dt><dd>`)
        .slice(1)
        .map((parca) => parca.slice(0, parca.indexOf('</dd>')))
      expect(degerler.length, etiket).toBe(beklenen)
      for (const deger of degerler) {
        expect(deger, etiket).toMatch(new RegExp(`^-?\\d{1,3}(\\.\\d{3})*,\\d{${ondalik}}$`))
      }
    }
  })

  it('range plan aşaması içerikten türeyen durumda: alan var, aktiflik yayındaki yazıdan gelir', () => {
    // Durum elle yazılmaz: yazı yayına girince aşama kendiliğinden aktif olur
    // ve bu beklenti de kendiliğinden onu bekler (tests/yardimci/icerikDurumu.ts).
    const asama = asamalar().find((a) => a.slug === 'range-plan')
    expect(asama?.alanVar).toBe(true)
    const yayinda = yayindakiYaziSayisi('range-plan', 'yasam-egrisi') > 0
    expect(asama?.aktif).toBe(yayinda)
    const harita = oku('sezon-oncesi/index.html')
    expect(harita.includes('href="/range-plan/"')).toBe(yayinda)
    expect(oku('range-plan/index.html').includes(NOINDEX)).toBe(!yayinda)
  })

  it('demo devri: senaryo verisi geldiyse dizi demo: true olmalı', () => {
    // Tripwire: veri dosyası eklenip bayrak false bırakılırsa demo sayfası
    // sessizce hiç üretilmez. Dosya geldi, bayrak true.
    const veri = existsSync(fileURLToPath(new URL('../src/data/senaryolar/yasam-egrisi.json', import.meta.url)))
    const dizi = diziler().find((d) => d.alan === 'range-plan' && d.dizi === 'yasam-egrisi')
    expect(dizi).toBeDefined()
    if (veri) expect(dizi!.demo, 'senaryo JSON var, demo: true yapılmadı').toBe(true)
  })

  it('sözlük bağları çift yönlü: yaşam eğrisi ikame ve sansürlü talebe, onlar da ona bakar', () => {
    const sozluk = oku('sozluk/index.html')
    const madde = (id: string) => {
      const bas = sozluk.indexOf(`id="${id}"`)
      expect(bas, id).toBeGreaterThan(-1)
      const son = sozluk.indexOf('</section>', bas)
      return sozluk.slice(bas, son).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ')
    }
    const yasam = madde('yasam-egrisi')
    expect(yasam).toContain('bkz. ikame')
    expect(yasam).toContain('bkz. sansürlü talep')
    expect(madde('ikame')).toContain('bkz. yaşam eğrisi')
    expect(madde('sansurlu-talep')).toContain('bkz. yaşam eğrisi')
  })
})

describe('Koleksiyonu Daraltmak dizisi', () => {
  const KOK = 'koleksiyon/sku-rasyonalizasyonu/'
  // Altı yazı da yayında; köprü yalnız son yazıda (basari-nasil-olculur, BEKLENEN_KOPRU_SAYFALARI'nda; R-PF4).
  const ICERIK = join(__dirname, '..', 'src', 'content')

  it('alan ve dizi kapağı üretilir, alan kapağı diziyi listeler', () => {
    const alan = oku('koleksiyon/index.html')
    expect(alan).toContain(`href="/${KOK}"`)
    expect(alan).toContain('Koleksiyon geliştirme')
    const kapak = oku(KOK + 'index.html')
    expect(kapak).toContain('Koleksiyonu Daraltmak')
  })

  it('dizi frontmatter kaydı harita kimliğine bağlı', () => {
    const dizi = diziler().find((d) => d.alan === 'koleksiyon' && d.dizi === 'sku-rasyonalizasyonu')
    expect(dizi).toBeDefined()
    const veri = matter(
      readFileSync(join(ICERIK, 'dizi', 'koleksiyon', 'sku-rasyonalizasyonu.md'), 'utf-8'),
    ).data
    expect(veri.baslik).toBe('Koleksiyonu Daraltmak')
    expect(veri.algoritmalar).toEqual(['sku-rasyonalizasyonu'])
    expect(algoritmaBul('sku-rasyonalizasyonu')?.asama.slug).toBe('koleksiyon')
  })

  it('sayfa metninde yıl, takvim tarihi ve sezon kodu yok', () => {
    for (const yol of [
      join('alan', 'koleksiyon.md'),
      join('dizi', 'koleksiyon', 'sku-rasyonalizasyonu.md'),
    ]) {
      const metin = readFileSync(join(ICERIK, yol), 'utf-8')
      expect(metin, yol).not.toMatch(/(?:AW|SS)\d{2}/)
      expect(metin, yol).not.toMatch(/(?:19|20)\d{2}/)
    }
  })

  it('sözlük bağları: ikame, kanibalizasyon, option ve sku diziye bakar', () => {
    // Kendi sayfası olan maddeler (sayfa: true) dizin sayfasında yalnız kısa
    // tanımla durur; gövde ve bağlar /sozluk/<madde>/ sayfasındadır.
    const sozluk = oku('sozluk/index.html')
    const bas = sozluk.indexOf('id="ikame"')
    expect(bas).toBeGreaterThan(-1)
    expect(sozluk.slice(bas, sozluk.indexOf('</section>', bas))).toContain(`href="/${KOK}"`)
    for (const id of ['kanibalizasyon', 'option', 'sku']) {
      expect(oku(`sozluk/${id}/index.html`), id).toContain(`href="/${KOK}"`)
    }
  })

  it('demo: senaryo dosyası var ve dizi demo: true (Ruling R22)', () => {
    // Görev 9 demo dosyasını üretti; ikisinden biri düşerse demo sayfası ya hiç
    // üretilmez (bayrak false) ya da build atar (dosya yok). Dosya
    // vakalar/rasyonalizasyon/senaryolar.py ile yeniden üretilir.
    const yol = fileURLToPath(new URL('../src/data/senaryolar/sku-rasyonalizasyonu.json', import.meta.url))
    expect(existsSync(yol), 'src/data/senaryolar/sku-rasyonalizasyonu.json yok').toBe(true)
    const dizi = diziler().find((d) => d.alan === 'koleksiyon' && d.dizi === 'sku-rasyonalizasyonu')
    expect(dizi!.demo, 'senaryo JSON var, demo: true yapılmadı').toBe(true)
    expect(oku(KOK + 'index.html')).toContain(`href="/${KOK}demo/"`)
  })

  it('demo sayfası: bütün bileşimler, kartların etiketi var, ham anahtar ve sezon kodu yok', async () => {
    const { default: veri } = await import('../src/data/senaryolar/sku-rasyonalizasyonu.json')
    const beklenen = veri.parametreler.reduce(
      (carpim: number, p: { degerler: unknown[] }) => carpim * p.degerler.length,
      1,
    )
    expect(Object.keys(veri.sonuclar).length).toBe(beklenen)
    const ilk = Object.keys(veri.sonuclar)[0] as keyof typeof veri.sonuclar
    const olcutler = Object.keys(veri.sonuclar[ilk].ozet)
    const html = oku(KOK + 'demo/index.html')
    for (const etiket of [
      'Kesilen option',
      'Taşınan option',
      'Kesilenlerin plan adedi',
      'Kesilenlere gelen talep (adet)',
      "Komşu option'a geçen talep (adet)",
      'Kaybolan talep (adet)',
      "Alt kategorinin katkı farkı, Lumoda'ya göre (milyon TL)",
    ]) {
      expect(html, etiket).toContain(`<dt>${etiket.replace("'", '&#39;')}</dt>`)
    }
    for (const olcut of olcutler) expect(html, olcut).not.toContain(`<dt>${olcut}</dt>`)
    expect(html).toContain('kış sezonu')
    expect(html).not.toMatch(/(?:AW|SS)\d{2}/)
  })

  it('yazılar: dosyalar geldiyse altısı sırayla listelenir', () => {
    const dosyalar = existsSync(join(YAZI_KOKU, 'koleksiyon', 'sku-rasyonalizasyonu'))
      ? readdirSync(join(YAZI_KOKU, 'koleksiyon', 'sku-rasyonalizasyonu')).filter((a) => a.endsWith('.mdx'))
      : []
    if (dosyalar.length === 0) return // Görev 11 yazıları ekleyince aktif olur
    const html = oku(KOK + 'index.html')
    for (const ad of dosyalar) expect(html).toContain(ad.replace(/\.mdx$/, ''))
    expect(dosyalar.length).toBe(6)
  })
})

// Rota Optimizasyonu dizisinin yazım kuralları (spec §1, plan Görev 9). Dizi çapındaki
// kurallar brief'te değil burada durur (Yaşam Eğrisi dersi). Ölçüm düzyazı üstündedir: frontmatter, import
// satırları, çitli kod, MDX yorumları, JSX etiketleri (iç metni kalır) ve <Lumtify> gövdesi sayılmaz.
const AYLAR = 'Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık'
const YIL = /\b(?:19|20)\d{2}\b/
const TAKVIM_TARIHI = new RegExp(`\\b\\d{1,2}[./-]\\d{1,2}[./-]\\d{2,4}\\b|\\b\\d{1,2}\\s+(?:${AYLAR})`)
const SEZON_KODU = /\b(?:AW|SS|FW)\d{2}\b/

/** Sayfada görünen metinde yıl, takvim tarihi ya da sezon kodu: bulunanların listesi (boş = temiz). */
function tarihIzleri(metin: string): string[] {
  const iz: string[] = []
  for (const [ad, desen] of [
    ['yıl', YIL],
    ['takvim tarihi', TAKVIM_TARIHI],
    ['sezon kodu', SEZON_KODU],
  ] as [string, RegExp][]) {
    const m = metin.match(desen)
    if (m) iz.push(`${ad}: ${m[0]}`)
  }
  return iz
}

/** Bir MDX yazısının ölçülen düzyazısı (bkz. yukarı). */
function duzyazi(kaynak: string): string {
  return matter(kaynak)
    // import'lar çok satırlı da olabilir: `import {\n  A,\n  B,\n} from '...'`
    .content.replace(/^import\s[^;]*?\bfrom\s*['"][^'"\n]*['"];?[ \t]*$/gm, '')
    .replace(/^(?:import|export)\s.*$/gm, '')
    .replace(/^(```|~~~)[^\n]*\n[\s\S]*?^\1\s*$/gm, '')
    .replace(/\{\/\*[\s\S]*?\*\/\}/g, '')
    .replace(/<Lumtify\b[^>]*\/>/g, '')
    .replace(/<Lumtify\b[\s\S]*?<\/Lumtify>/g, '')
    .replace(/<\/?[A-Za-z][^>]*>/g, ' ')
}

/** Rakam grupları: 723.935, %11,67, 25 her biri bir sayı. Bağlantı adresleri sayılmaz. */
function sayiSay(metin: string): number {
  return (metin.replace(/\]\([^)]*\)/g, ']').match(/\d+(?:[.,]\d+)*/g) ?? []).length
}

/** Boş satırla ayrılan bloklar, kırpılmış. */
function bloklar(metin: string): string[] {
  return metin
    .split(/\n\s*\n/)
    .map((b) => b.trim())
    .filter((b) => b.length > 0)
}

type YaziKimligi = { ad: string; tip: string; sira: number }

/** Bir yazının yazım kuralı ihlalleri (`ad: kural`); boş dizi = kurallara uyuyor. */
function yazimIhlalleri(kaynak: string, { ad, tip, sira }: YaziKimligi): string[] {
  const hatalar: string[] = []
  const hikaye = tip === 'hikaye'
  const ham = matter(kaynak).content
  const govde = duzyazi(kaynak)
  const kelime = kelimeSay(govde)
  const [enAz, enCok] = hikaye ? [900, 1100] : [1100, 1500]
  if (kelime < enAz || kelime > enCok) hatalar.push(`${ad}: ${kelime} kelime (${enAz}–${enCok})`)
  const sayi = sayiSay(govde)
  const sayiSiniri = hikaye ? 14 : 40
  if (sayi > sayiSiniri) hatalar.push(`${ad}: ${sayi} sayı (en çok ${sayiSiniri})`)
  if (sira >= 2) {
    const tablolar = (ham.match(/^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/gm) ?? []).length
    if (tablolar > 1) hatalar.push(`${ad}: ${tablolar} tablo (en çok 1)`)
    const kodlar = (ham.match(/^(```|~~~)[^\n]*\n[\s\S]*?^\1\s*$/gm) ?? []).length
    if (kodlar > 1) hatalar.push(`${ad}: ${kodlar} çitli kod (en çok 1)`)
    const ilk = bloklar(govde).find((b) => !/^(?:#|\||-\s|\d+\.\s|>)/.test(b))
    if (!ilk?.includes('?')) hatalar.push(`${ad}: ilk düzyazı paragrafında soru yok`)
    if (!/^## Sizin verinizde zor olan\s*$/m.test(ham)) hatalar.push(`${ad}: "## Sizin verinizde zor olan" yok`)
  }
  for (const b of bloklar(govde)) {
    if (b.startsWith('—') && (b.match(/—/g) ?? []).length > 1) {
      hatalar.push(`${ad}: — ile açılan paragrafta ikinci — var: ${b.slice(0, 40)}…`)
    }
  }
  // Frontmatter'ın özeti ve başlığı da sayfada görünür: tarih denetimi import dışındaki bütün dosyada.
  for (const iz of tarihIzleri(kaynak.replace(/^(?:import|export)\s.*$/gm, ''))) hatalar.push(`${ad}: ${iz}`)
  return hatalar
}

describe('Rota Optimizasyonu dizisi', () => {
  const KOK = 'depo-lojistik/rota-optimizasyonu/'
  const ICERIK = join(__dirname, '..', 'src', 'content')
  const YAZILAR = join(YAZI_KOKU, 'depo-lojistik', 'rota-optimizasyonu')
  const SAYFA_MDLERI = [
    join('alan', 'depo-lojistik.md'),
    join('dizi', 'depo-lojistik', 'rota-optimizasyonu.md'),
    join('kadro', 'deniz.md'),
    join('kadro', 'levent.md'),
  ]

  /** Dizinin yazıları (dosya adı, frontmatter); klasör yoksa boş. */
  function yazilar(): { ad: string; slug: string; kaynak: string; tip: string; sira: number; durum: string }[] {
    if (!existsSync(YAZILAR)) return []
    return readdirSync(YAZILAR)
      .filter((ad) => ad.endsWith('.mdx'))
      .map((ad) => {
        const kaynak = readFileSync(join(YAZILAR, ad), 'utf-8')
        const { data } = matter(kaynak)
        return {
          ad,
          slug: ad.replace(/\.mdx$/, ''),
          kaynak,
          tip: String(data.tip),
          sira: Number(data.sira),
          durum: String(data.durum ?? 'yayinda'),
        }
      })
      .sort((a, b) => a.sira - b.sira)
  }

  it('alan ve dizi kapağı üretilir, alan kapağı diziyi listeler, kapak demoya bağlanır', () => {
    const alan = oku('depo-lojistik/index.html')
    expect(alan).toContain(`href="/${KOK}"`)
    expect(alan).toContain('Depo ve lojistik')
    const kapak = oku(KOK + 'index.html')
    expect(kapak).toContain('Rota Optimizasyonu')
    expect(kapak).toContain(`href="/${KOK}demo/"`)
  })

  it('dizi ve alan frontmatter kaydı harita kimliğine bağlı', () => {
    const dizi = matter(readFileSync(join(ICERIK, 'dizi', 'depo-lojistik', 'rota-optimizasyonu.md'), 'utf-8')).data
    expect(dizi.baslik).toBe('Rota Optimizasyonu')
    expect(dizi.alan).toBe('depo-lojistik')
    expect(dizi.algoritmalar).toEqual(['rota'])
    expect(dizi.demo).toBe(true)
    expect(algoritmaBul('rota')?.asama.slug).toBe('depo-lojistik')
    const alan = matter(readFileSync(join(ICERIK, 'alan', 'depo-lojistik.md'), 'utf-8')).data
    expect(String(alan.aramaBasligi ?? '')).not.toBe('')
    expect(String(alan.tanim).length).toBeGreaterThanOrEqual(40)
    expect(oku('depo-lojistik/index.html')).toContain(`<title>${alan.aramaBasligi}`)
  })

  it('kadro sayfası Deniz ve Levent’i rolleriyle tanıtır', () => {
    const html = oku('kadro/index.html')
    expect(html).toContain('id="deniz"')
    expect(html).toContain('Deniz · Depo müdürü')
    expect(html).toContain('id="levent"')
    expect(html).toContain('Levent · Lojistik sorumlusu')
  })

  it('kadro sayfasının başlığı ve girişi kişileri saymaz, ad listesi vermez (R38)', () => {
    // Kadro büyüdükçe "üç kişi" ya da "Ali, Veli, Pelin" eskir; sayfa bütün kadroyu kapsar.
    const html = oku('kadro/index.html')
    const baslik = html.match(/<title>([^<]*)<\/title>/)![1]
    const giris = html.slice(html.indexOf('<h1'), html.indexOf('<section'))
    for (const metin of [baslik, giris]) {
      expect(metin).not.toMatch(/\b(?:\d+|iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on)\s+kişi/i)
      expect(metin).not.toMatch(/Ali, Veli/)
    }
    for (const kisi of readdirSync(join(ICERIK, 'kadro')).filter((ad) => ad.endsWith('.md'))) {
      expect(html, kisi).toContain(`id="${kisi.replace(/\.md$/, '')}"`)
    }
  })

  it('dizi sayfası ve demo parsiyel firmayı ilk geçtiği yerde düz Türkçeyle tanımlar', () => {
    const tanim = 'başka şirketlerin yüküyle aynı araçta taşıyan'
    const dizi = matter(readFileSync(join(ICERIK, 'dizi', 'depo-lojistik', 'rota-optimizasyonu.md'), 'utf-8')).content
    expect(dizi).toContain(tanim)
    const ilk = dizi.indexOf('parsiyel')
    expect(dizi.slice(ilk, ilk + 120)).toContain(tanim)
    const demo = oku(KOK + 'demo/index.html').replace(/<[^>]+>/g, ' ').replace(/&#39;/g, "'")
    expect(demo).toContain(`Parsiyel firma, malı ${tanim} nakliyecidir.`)
    // Karelere neden çizgi gitmediği ve tek başına gri noktalar açıklamada söylenir.
    expect(demo).toContain("Karelere çizgi gitmez: o mağazalara Lumoda'nın kamyonu uğramaz, malı parsiyel firma götürür.")
    expect(demo).toContain('o gün teslimatı olmayan mağazalardır.')
  })

  it('alan, dizi ve kadro sayfalarının metninde yıl, takvim tarihi ve sezon kodu yok', () => {
    const izler = SAYFA_MDLERI.flatMap((yol) =>
      tarihIzleri(readFileSync(join(ICERIK, yol), 'utf-8')).map((iz) => `${yol}: ${iz}`),
    )
    expect(izler).toEqual([])
  })

  it('demo: senaryo dosyası var, bütün bileşimler, kartların etiketi var, ham anahtar ve gün yok', async () => {
    const { default: veri } = await import('../src/data/senaryolar/rota-optimizasyonu.json')
    expect(veri.parametreler.map((p: { ad: string }) => p.ad)).toEqual(['kol'])
    expect(Object.keys(veri.sonuclar)).toEqual(['lumoda', 'k2', 'k5'])
    const html = oku(KOK + 'demo/index.html')
    for (const anahtar of Object.keys(veri.sonuclar)) expect(html).toContain(`data-anahtar="${anahtar}"`)
    for (const etiket of [
      'Sefer',
      'Kiralık araçla sefer',
      'Taşıma maliyeti (bin TL)',
      'Kamyonların palet doluluğu (%)',
      'Parsiyel firmayla giden teslimat',
      'Geç teslimat',
    ]) {
      expect(html, etiket).toContain(`<dt>${etiket}</dt>`)
    }
    for (const olcut of Object.keys(veri.sonuclar.lumoda.ozet)) expect(html, olcut).not.toContain(`<dt>${olcut}</dt>`)
    for (const etiket of Object.values(veri.parametreler[0].deger_etiketleri)) {
      expect(html, etiket).toContain(`<span>${String(etiket).replace("'", '&#39;')}</span>`)
    }
    // Kartlar raporun bastığı haneyle: taşıma ve doluluk bir ondalık. Doluluk kartı palettir (R37): hacim
    // her seferde palet bağlarken kamyonları olduğundan boş gösterirdi.
    const ondalik = (x: number) => x.toLocaleString('tr-TR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
    expect(html).toContain(`<dt>Taşıma maliyeti (bin TL)</dt><dd>${ondalik(veri.sonuclar.lumoda.ozet.tasima_bin_tl)}</dd>`)
    expect(html).toContain(`<dt>Kamyonların palet doluluğu (%)</dt><dd>${ondalik(veri.sonuclar.lumoda.ozet.palet_doluluk_yuzde)}</dd>`)
    expect(Object.keys(veri.sonuclar.lumoda.ozet)).not.toContain('hacim_doluluk_yuzde')
    // Harita açıklaması: tarihsiz "sıradan bir pazartesi" ve senaryo dosyasının cümleleri.
    const aciklama = html.slice(html.indexOf('<p class="harita-acik">'), html.indexOf('</p>', html.indexOf('<p class="harita-acik">')))
    expect(aciklama).toContain('sıradan bir pazartesi')
    for (const cumle of veri.aciklama) expect(aciklama).toContain(cumle.replace(/'/g, '&#39;'))
    expect(html).not.toMatch(SCRIPT_DESENI)
    expect(tarihIzleri(html.replace(/<[^>]+>/g, ' '))).toEqual([])
  })

  it('harita: sonuç başına bir SVG, sefer başına bir polyline, kiralık kesikli, erişilebilir başlık', async () => {
    const { default: veri } = await import('../src/data/senaryolar/rota-optimizasyonu.json')
    const html = oku(KOK + 'demo/index.html')
    const anahtarlar = Object.keys(veri.sonuclar) as (keyof typeof veri.sonuclar)[]
    for (const anahtar of anahtarlar) {
      const bas = html.indexOf(`<div class="demo-sonuc" data-anahtar="${anahtar}"`)
      expect(bas, anahtar).toBeGreaterThan(-1)
      const sonraki = html.indexOf('<div class="demo-sonuc"', bas + 1)
      const parca = html.slice(bas, sonraki > -1 ? sonraki : html.indexOf('<p class="demo-not"', bas))
      const { ozet, harita } = veri.sonuclar[anahtar]
      expect((parca.match(/<svg\b/g) ?? []).length, anahtar).toBe(1)
      expect(parca, anahtar).toMatch(/<svg[^>]*role="img"/)
      expect(parca, anahtar).toMatch(/<svg[^>]*>\s*<title>[^<]+<\/title>/)
      // Başlık sayfadaki açıklamayla aynı sözcüğü kullanır ("sefer"); kiralık yoksa "kiralık araç yok".
      const baslik = parca.match(/<title>([^<]+)<\/title>/)![1]
      expect(baslik, anahtar).toContain(`Haritada ${ozet.sefer_sayisi} sefer, `)
      expect(baslik, anahtar).toContain('gezen bir sefer')
      if (ozet.kiralik_sefer === 0) expect(baslik, anahtar).toContain('kiralık araç yok')
      else expect(baslik, anahtar).toContain(`${ozet.kiralik_sefer} tanesi kiralık araçla`)
      expect(baslik, anahtar).not.toContain('0 tanesi')
      expect((parca.match(/<polyline\b/g) ?? []).length, anahtar).toBe(ozet.sefer_sayisi)
      expect((parca.match(/<polyline\b[^>]*class="harita-sefer kiralik"/g) ?? []).length, anahtar).toBe(ozet.kiralik_sefer)
      expect((parca.match(/class="harita-magaza"/g) ?? []).length, anahtar).toBe(harita.magazalar.length)
      expect((parca.match(/class="harita-parsiyel"/g) ?? []).length, anahtar).toBe(harita.parsiyel.length)
      // Zemin: Türkiye'nin dış çizgisi, öteki işaretlerden önce (altta) çizilir.
      expect((parca.match(/<path class="harita-ulke" d="M[^"]+Z[^"]*Z"/g) ?? []).length, anahtar).toBe(1)
      expect(parca.indexOf('class="harita-ulke"'), anahtar).toBeLessThan(parca.indexOf('class="harita-magaza"'))
    }
    expect(html).toContain('stroke-dasharray')
  })

  it('harita zemini: her demo noktası karada, denizler ve komşu ülkeler dışarıda', async () => {
    const { default: veri } = await import('../src/data/senaryolar/rota-optimizasyonu.json')
    // Işın atma: noktadan doğuya giden ışın halkayı tek sayıda keserse nokta içeridedir.
    const icinde = ([x, y]: Nokta, halka: Nokta[]) => {
      let ic = false
      for (let i = 0, j = halka.length - 1; i < halka.length; j = i++) {
        const [x1, y1] = halka[j]
        const [x2, y2] = halka[i]
        if (y1 > y !== y2 > y && x < x1 + ((y - y1) * (x2 - x1)) / (y2 - y1)) ic = !ic
      }
      return ic
    }
    const karada = (nokta: Nokta) => icinde(nokta, ANADOLU) || icinde(nokta, TRAKYA)
    const noktalar = Object.values(veri.sonuclar).flatMap(({ harita }) => [
      harita.depo,
      ...harita.magazalar,
      ...harita.parsiyel,
      ...harita.seferler.flatMap((sefer) => sefer.noktalar),
    ]) as Nokta[]
    expect(noktalar.length).toBeGreaterThan(100)
    expect(noktalar.filter((nokta) => !karada(nokta))).toEqual([])
    const disarida: Record<string, Nokta> = {
      Karadeniz: [34, 43],
      Marmara: [28.2, 40.7],
      Ege: [25.8, 38.5],
      Akdeniz: [31, 36],
      'İzmit körfezi': [29.6, 40.73],
      Kıbrıs: [33.4, 35.1],
      Tiflis: [44.8, 41.7],
      Halep: [37.15, 36.2],
    }
    for (const [ad, nokta] of Object.entries(disarida)) expect(karada(nokta), ad).toBe(false)
    for (const [ad, nokta] of Object.entries({ Ankara: [32.85, 39.93], Edirne: [26.56, 41.68], Hakkari: [43.74, 37.58], Antakya: [36.16, 36.2] } as Record<string, Nokta>)) {
      expect(karada(nokta), ad).toBe(true)
    }
  })

  it('harita ve depo planı yalnız kendi demolarında: başka demo sayfasında SVG yok', () => {
    const svgli = tumSayfalar().filter(({ yol, html }) => yol.endsWith('/demo/index.html') && /<svg\b|<polyline\b/.test(html))
    expect(svgli.map(({ yol }) => yol).sort()).toEqual([
      'depo-lojistik/ag-tasarimi/demo/index.html',
      'depo-lojistik/depo-toplama/demo/index.html',
      'depo-lojistik/depo-yerlesimi/demo/index.html',
      'depo-lojistik/iade-kolileme/demo/index.html',
      `${KOK}demo/index.html`,
    ])
    expect(oku(KOK + 'demo/index.html')).not.toContain('plan-')
    expect(oku('depo-lojistik/depo-toplama/demo/index.html')).not.toContain('harita-')
    expect(oku('depo-lojistik/depo-yerlesimi/demo/index.html')).not.toContain('harita-')
  })

  it('yazım denetimi kötü bir yazıyı yakalar, kurallara uyanı geçirir', () => {
    // Yazılar gelmeden kuralların boş geçmediğinin kanıtı: aynı fonksiyon elle kurulan iki yazıda.
    const cumle = 'Levent sabah tabloya bakar ve kamyonların nereye gittiğini sayar. '
    const iyiHikaye = `---\nbaslik: X\ntip: hikaye\nsira: 1\n---\n\nimport Kadro from 'x'\n\n<Kadro />\n\n${cumle.repeat(100)}\n\n## Sahne\n\n— Kamyon yine geç kaldı.\n\nGebze'de 25 sefer var.\n`
    expect(yazimIhlalleri(iyiHikaye, { ad: 'iyi', tip: 'hikaye', sira: 1 })).toEqual([])
    const kotuHikaye = `---\nbaslik: X\nozet: SS25 sezonu\n---\n\n${cumle.repeat(40)}\n\n— Bir — iki.\n\n${'12 '.repeat(15)}\n\n2024 yılında, 1 Temmuz günü.\n`
    const k = yazimIhlalleri(kotuHikaye, { ad: 'kotu', tip: 'hikaye', sira: 1 }).join('\n')
    for (const beklenen of ['kelime', 'sayı', 'ikinci —', 'yıl: 2024', 'takvim tarihi: 1 Temmuz', 'sezon kodu: SS25']) {
      expect(k, beklenen).toContain(beklenen)
    }
    const teknik = (govde: string) => `---\nbaslik: X\ntip: teknik\nsira: 3\n---\n\n${govde}`
    const tablo = '| a | b |\n|---|---|\n| x | y |\n'
    const kod = '```python\nx = 1\n```\n'
    const iyiTeknik = teknik(`Bu yazının sorusu ne?\n\n${cumle.repeat(130)}\n\n${tablo}\n${kod}\n## Sizin verinizde zor olan\n\nÇok şey.\n`)
    expect(yazimIhlalleri(iyiTeknik, { ad: 'iyi', tip: 'teknik', sira: 3 })).toEqual([])
    const kotuTeknik = teknik(`Bu yazı bir şey anlatır.\n\n${cumle.repeat(130)}\n\n${tablo}\n${tablo}\n${kod}\n${kod}\n## Sonuç\n`)
    const t = yazimIhlalleri(kotuTeknik, { ad: 'kotu', tip: 'teknik', sira: 3 }).join('\n')
    for (const beklenen of ['2 tablo', '2 çitli kod', 'soru yok', 'Sizin verinizde zor olan']) {
      expect(t, beklenen).toContain(beklenen)
    }
    // Çok satırlı import sayılmaz, JSX etiketinin iç metni sayılır.
    const importlu = `---\nbaslik: X\n---\n\nimport {\n  Alfa,\n  Beta,\n  Gama,\n} from '../x'\nimport Kadro from 'y'\n\n<Kadro />\n\nBir <T k="sefer">sefer</T> var.\n`
    expect(kelimeSay(duzyazi(importlu))).toBe(3)
    expect(duzyazi(importlu)).not.toMatch(/Alfa|Beta|Gama|from/)
    // Lumtify gövdesi ve çitli kod sayılmaz.
    const lumtify = teknik(`Soru?\n\n<Lumtify>\n${'123 '.repeat(50)}\n</Lumtify>\n\n${cumle.repeat(130)}\n\n## Sizin verinizde zor olan\n\nx\n`)
    expect(yazimIhlalleri(lumtify, { ad: 'l', tip: 'teknik', sira: 6 })).toEqual([])
  })

  it('yazılar: yayındaki her yazı dizinin yazım kurallarına uyar (dosyalar geldikçe etkin)', () => {
    const hatalar = yazilar()
      .filter((y) => y.durum === 'yayinda')
      .flatMap((y) => yazimIhlalleri(y.kaynak, y))
    // hazırlanan iskelet de sayfada görünür: tarih kuralı ona da uygulanır
    const iskelet = yazilar()
      .filter((y) => y.durum !== 'yayinda')
      .flatMap((y) => tarihIzleri(y.kaynak).map((iz) => `${y.ad}: ${iz}`))
    expect([...hatalar, ...iskelet]).toEqual([])
  })

  it('yazılar: hikâye yazısı kadro kutusuyla açılır (kutu ilk <h2’den önce)', () => {
    for (const y of yazilar().filter((x) => x.tip === 'hikaye')) {
      const html = oku(`${KOK}${y.slug}/index.html`)
      expect(html, y.ad).toContain('kadro-kutusu')
      const baslik = html.indexOf('<h2')
      if (baslik > -1) expect(html.indexOf('kadro-kutusu'), y.ad).toBeLessThan(baslik)
    }
  })

  it('yazılar: en çok altı, sıra 1–6 tekil, hikâye birinci, kapak hepsini sırayla listeler', () => {
    const y = yazilar()
    expect(y.length).toBeLessThanOrEqual(6)
    const siralar = y.map((x) => x.sira)
    expect(new Set(siralar).size).toBe(siralar.length)
    expect(siralar.every((s) => s >= 1 && s <= 6)).toBe(true)
    for (const x of y) if (x.sira === 1) expect(x.tip).toBe('hikaye')
    if (y.length === 0) return
    const html = oku(KOK + 'index.html')
    const yerler = y.map((x) => html.indexOf(`href="/${KOK}${x.slug}/"`))
    expect(yerler.every((yer) => yer > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
  })

  it('dizi kapandı: altı yazının hepsi yayında, köprü son yazıda (R39)', () => {
    // Yazım kuralları yalnız yayındaki yazılara uygulanır (R39); kapanışta hiçbir yazı denetimin dışında kalmaz.
    const y = yazilar()
    expect(y.length).toBe(6)
    expect(y.map((x) => x.sira)).toEqual([1, 2, 3, 4, 5, 6])
    expect(y.filter((x) => x.durum !== 'yayinda').map((x) => x.ad)).toEqual([])
    expect(y[5].tip).toBe('sonuc')
    expect(oku(`${KOK}${y[5].slug}/index.html`)).toContain('lumtify-koprusu')
  })
})

describe('Depo Toplama dizisi', () => {
  const KOK = 'depo-lojistik/depo-toplama/'
  const ICERIK = join(__dirname, '..', 'src', 'content')
  const YAZILAR = join(YAZI_KOKU, 'depo-lojistik', 'depo-toplama')
  const DIZI_MD = join(ICERIK, 'dizi', 'depo-lojistik', 'depo-toplama.md')
  /** Dizinin altı yazısı, sırayla (spec §5). */
  const SIRA = ['denizin-sabahi', 'bir-turun-suresi', 'sira-ve-gruplama', 'yakin-gozler', 'kesim-saati', 'kac-siparis-beklemeli']

  /** Dizinin var olan yazıları, sıra numarasıyla; klasör yoksa boş. */
  function yazilar(): { ad: string; slug: string; kaynak: string; tip: string; sira: number; durum: string }[] {
    if (!existsSync(YAZILAR)) return []
    return readdirSync(YAZILAR)
      .filter((ad) => ad.endsWith('.mdx'))
      .map((ad) => {
        const kaynak = readFileSync(join(YAZILAR, ad), 'utf-8')
        const { data } = matter(kaynak)
        return {
          ad,
          slug: ad.replace(/\.mdx$/, ''),
          kaynak,
          tip: String(data.tip),
          sira: Number(data.sira),
          durum: String(data.durum ?? 'yayinda'),
        }
      })
      .sort((a, b) => a.sira - b.sira)
  }

  /** Demo sayfasında bir sonucun HTML'i. */
  function sonucHtml(html: string, anahtar: string): string {
    const bas = html.indexOf(`<div class="demo-sonuc" data-anahtar="${anahtar}"`)
    expect(bas, anahtar).toBeGreaterThan(-1)
    const sonraki = html.indexOf('<div class="demo-sonuc"', bas + 1)
    return html.slice(bas, sonraki > -1 ? sonraki : html.indexOf('<p class="plan-acik">', bas))
  }
  const metni = (html: string) => html.replace(/<style[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, ' ').replace(/&#39;/g, "'")

  it('dizi harita kimliğine bağlı; alan kapağı diziyi listeler, dizi kapağı demoya bağlanır', () => {
    const { data } = matter(readFileSync(DIZI_MD, 'utf-8'))
    expect(data).toMatchObject({ baslik: 'Depo Toplama', alan: 'depo-lojistik', algoritmalar: ['depo-toplama'], demo: true })
    expect(algoritmaBul('depo-toplama')?.asama.slug).toBe('depo-lojistik')
    expect(oku('depo-lojistik/index.html')).toContain(`href="/${KOK}"`)
    const kapak = oku(KOK + 'index.html')
    expect(kapak).toContain('Depo Toplama')
    expect(kapak).toContain(`href="/${KOK}demo/"`)
  })

  it('dizi sayfası Deniz ve Pars’ı anar; sonuç söylemez, tarih vermez', () => {
    // Sayfa ölçümden önce yazıldı: rakam taşımaması, sonuç söylemediğinin denetlenebilir yanıdır.
    const kaynak = readFileSync(DIZI_MD, 'utf-8')
    expect(kaynak).toContain('Deniz')
    expect(kaynak).toContain('Pars')
    expect(matter(kaynak).content + matter(kaynak).data.ozet).not.toMatch(/\d/)
    expect(tarihIzleri(kaynak)).toEqual([])
  })

  it('demo: üç yöntemin kartları ve adları senaryo dosyasından; script, ham anahtar ve tarih yok', async () => {
    const { default: veri } = await import('../src/data/senaryolar/depo-toplama.json')
    const html = oku(KOK + 'demo/index.html')
    const [parametre] = veri.parametreler
    expect(Object.keys(veri.sonuclar)).toEqual(parametre.degerler)
    expect(parametre.degerler.length).toBe(3)
    // Üçüncü yöntem koşudan gelir (K3, K4 ya da K5): test adını bilmez, yalnız basıldığına bakar.
    for (const etiket of Object.values(parametre.deger_etiketleri)) expect(html).toContain(`<span>${etiket.replace(/'/g, '&#39;')}</span>`)
    const bir = (x: number) => x.toLocaleString('tr-TR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
    const iki = (x: number) => x.toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    const tam = (x: number) => x.toLocaleString('tr-TR')
    for (const [anahtar, { ozet, plan }] of Object.entries(veri.sonuclar)) {
      const parca = sonucHtml(html, anahtar)
      for (const [etiket, deger] of [
        ['Tur', tam(ozet.tur_sayisi)],
        ['Toplanan sipariş', tam(ozet.toplanan_siparis)],
        ['Yürünen yol (m)', bir(ozet.yurunen_metre)],
        ['Toplama süresi (dk)', bir(ozet.toplama_dakika)],
        ['Sipariş başına yürüyüş (m)', bir(ozet.siparis_basina_metre)],
        ['Sipariş başına süre (dk)', iki(ozet.siparis_basina_dakika)],
        ['Geç kalan sipariş', tam(ozet.gec_siparis)],
      ]) {
        expect(parca, `${anahtar}: ${etiket}`).toContain(`<dt>${etiket}</dt><dd>${deger}</dd>`)
      }
      expect((parca.match(/<dt>/g) ?? []).length, anahtar).toBe(7)
      expect(metni(parca), anahtar).toContain(plan.yontem)
      // Koşulun tutup tutmadığı kartların hemen altında yazar; Lumoda ölçünün kendisidir, onda yazmaz.
      if (anahtar === 'tek-tek') {
        expect(plan.kosul).toBeNull()
        expect(parca).not.toContain('plan-kosul')
      } else {
        expect(plan.kosul, anahtar).toMatch(/koşulunu tut(?:tu|madı)/)
        expect(metni(parca), anahtar).toContain(plan.kosul)
      }
    }
    const aciklama = metni(html.slice(html.indexOf('<p class="plan-acik">')))
    for (const cumle of veri.aciklama) expect(aciklama).toContain(cumle)
    expect(html).not.toMatch(SCRIPT_DESENI)
    expect(tarihIzleri(metni(html))).toEqual([])
    expect(metni(html)).not.toMatch(/\bK[0-5]\b/)
  })

  it('depo planı: sonuç başına bir SVG; 16 koridor, tur başına bir çizgi, bir örnek tur, erişilebilir başlık', async () => {
    const { default: veri } = await import('../src/data/senaryolar/depo-toplama.json')
    const html = oku(KOK + 'demo/index.html')
    const say = (parca: string, desen: RegExp) => (parca.match(desen) ?? []).length
    for (const [anahtar, { ozet, plan }] of Object.entries(veri.sonuclar)) {
      const parca = sonucHtml(html, anahtar)
      expect(say(parca, /<svg\b/g), anahtar).toBe(1)
      expect(parca, anahtar).toMatch(/<svg[^>]*role="img"/)
      const baslik = parca.match(/<svg[^>]*>\s*<title>([^<]+)<\/title>/)![1]
      expect(baslik, anahtar).toContain(`${ozet.tur_sayisi.toLocaleString('tr-TR')} tur, ${ozet.toplanan_siparis.toLocaleString('tr-TR')} sipariş`)
      expect(plan.koridorlar.length, anahtar).toBe(16)
      expect(say(parca, /<polyline class="plan-tur"/g), anahtar).toBe(ozet.tur_sayisi)
      expect(say(parca, /<polyline class="plan-ornek"/g), anahtar).toBe(1)
      expect(say(parca, /class="plan-goz"/g), anahtar).toBe(plan.turlar.reduce((n, t) => n + t.gozler.length, 0))
      // Bütün işaretler çizim alanının içinde.
      const [, g, y] = parca.match(/viewBox="0 0 (\d+) (\d+)"/)!.map(Number)
      for (const [, noktalar] of parca.matchAll(/points="([^"]+)"/g)) {
        for (const nokta of noktalar.split(' ')) {
          const [a, b] = nokta.split(',').map(Number)
          expect(a >= 0 && a <= g && b >= 0 && b <= y, `${anahtar}: ${nokta}`).toBe(true)
        }
      }
    }
  })

  it('yazılar: altısı da yayında, yazım kurallarına uyar, sırası ve yeri bellidir', () => {
    const y = yazilar()
    expect(y.map((x) => x.slug)).toEqual(SIRA)
    expect(y.filter((x) => x.durum !== 'yayinda').map((x) => x.ad)).toEqual([])
    expect(y.map((x) => x.sira)).toEqual(y.map((x) => SIRA.indexOf(x.slug) + 1))
    for (const x of y) {
      expect(x.tip === 'hikaye', x.ad).toBe(x.sira === 1)
      expect(x.tip === 'sonuc', x.ad).toBe(x.sira === SIRA.length)
      // Köprü yalnız son yazıda, bir kez.
      expect((x.kaynak.match(/<Lumtify\b/g) ?? []).length, x.ad).toBe(x.sira === SIRA.length ? 1 : 0)
    }
    expect(y.flatMap((x) => yazimIhlalleri(x.kaynak, x))).toEqual([])
    const kapak = oku(KOK + 'index.html')
    const yerler = y.map((x) => kapak.indexOf(`href="/${KOK}${x.slug}/"`))
    expect(yerler.every((yer) => yer > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    for (const x of y.filter((x) => x.tip === 'hikaye')) {
      const html = oku(`${KOK}${x.slug}/index.html`)
      expect(html).toContain('kadro-kutusu')
      const baslik = html.indexOf('<h2')
      if (baslik > -1) expect(html.indexOf('kadro-kutusu')).toBeLessThan(baslik)
    }
  })

  it('yayındaki dizi prova demosuyla çıkmaz', async () => {
    // Demo dosyası gerçek koşudan önce prova verisiyle kuruldu (`surum: prova`); `python senaryolar.py` onu yeniler.
    const { default: veri } = await import('../src/data/senaryolar/depo-toplama.json')
    expect(veri.surum).not.toBe('prova')
  })
})

describe('Depo Yerleşimi dizisi', () => {
  const KOK = 'depo-lojistik/depo-yerlesimi/'
  const YAZILAR = join(YAZI_KOKU, 'depo-lojistik', 'depo-yerlesimi')
  const DIZI_MD = join(__dirname, '..', 'src', 'content', 'dizi', 'depo-lojistik', 'depo-yerlesimi.md')
  /** Dizinin altı yazısı, sırayla (spec §5). */
  const SIRA = ['en-ust-raftaki-tisort', 'bir-goz-kaca-mal-olur', 'cok-satan-kapiya', 'alcak-raf', 'tasimaya-deger-mi', 'hangisi-once']

  /** Dizinin yazıları, sıra numarasıyla. */
  function yazilar(): { ad: string; slug: string; kaynak: string; tip: string; sira: number; durum: string }[] {
    return readdirSync(YAZILAR)
      .filter((ad) => ad.endsWith('.mdx'))
      .map((ad) => {
        const kaynak = readFileSync(join(YAZILAR, ad), 'utf-8')
        const { data } = matter(kaynak)
        return {
          ad,
          slug: ad.replace(/\.mdx$/, ''),
          kaynak,
          tip: String(data.tip),
          sira: Number(data.sira),
          durum: String(data.durum ?? 'yayinda'),
        }
      })
      .sort((a, b) => a.sira - b.sira)
  }

  /** Demo sayfasında bir sonucun HTML'i. */
  function sonucHtml(html: string, anahtar: string): string {
    const bas = html.indexOf(`<div class="demo-sonuc" data-anahtar="${anahtar}"`)
    expect(bas, anahtar).toBeGreaterThan(-1)
    const sonraki = html.indexOf('<div class="demo-sonuc"', bas + 1)
    return html.slice(bas, sonraki > -1 ? sonraki : html.indexOf('<p class="plan-acik">', bas))
  }
  const metni = (html: string) => html.replace(/<style[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, ' ').replace(/&#39;/g, "'")
  const say = (parca: string, desen: RegExp) => (parca.match(desen) ?? []).length

  it('dizi harita kimliğine bağlı; alan kapağı diziyi listeler, dizi kapağı demoya bağlanır', () => {
    const { data } = matter(readFileSync(DIZI_MD, 'utf-8'))
    expect(data).toMatchObject({ baslik: 'Depo Yerleşimi', alan: 'depo-lojistik', algoritmalar: ['depo-yerlesim'], demo: true })
    expect(algoritmaBul('depo-yerlesim')?.asama.slug).toBe('depo-lojistik')
    expect(oku('depo-lojistik/index.html')).toContain(`href="/${KOK}"`)
    expect(oku(KOK + 'index.html')).toContain(`href="/${KOK}demo/"`)
  })

  it('dizi sayfası soruyla açılır, Deniz ve Pars’ı anar; sonuç söylemez, tarih vermez', () => {
    // Rakam taşımaması, sonuç söylemediğinin denetlenebilir yanıdır; sonuçlar yazılarındır.
    const kaynak = readFileSync(DIZI_MD, 'utf-8')
    const { content, data } = matter(kaynak)
    expect(bloklar(content)[0]).toMatch(/^[^.]+\?/)
    expect(content).toContain('Deniz')
    expect(content).toContain('Pars')
    expect(content + data.ozet).not.toMatch(/\d/)
    expect(tarihIzleri(kaynak)).toEqual([])
  })

  it('demo: iki yöntem × üç yerleşim, kartlar ve cümleler senaryo dosyasından; script, kol kodu ve tarih yok', async () => {
    const { default: veri } = await import('../src/data/senaryolar/depo-yerlesimi.json')
    const html = oku(KOK + 'demo/index.html')
    const [yontem, yerlesim] = veri.parametreler
    expect([yontem.degerler.length, yerlesim.degerler.length]).toEqual([2, 3])
    expect(Object.keys(veri.sonuclar)).toEqual(yontem.degerler.flatMap((y) => yerlesim.degerler.map((d) => `${y}|${d}`)))
    for (const p of veri.parametreler) {
      for (const etiket of Object.values(p.deger_etiketleri)) expect(html).toContain(`<span>${etiket}</span>`)
    }
    const hane = (n: number) => (x: number) => x.toLocaleString('tr-TR', { minimumFractionDigits: n, maximumFractionDigits: n })
    for (const [anahtar, { ozet, plan }] of Object.entries(veri.sonuclar)) {
      const parca = sonucHtml(html, anahtar)
      const kartlar = [
        ['Tur', hane(0)(ozet.tur_sayisi)],
        ['Toplanan sipariş', hane(0)(ozet.toplanan_siparis)],
        ['Yürünen yol (m)', hane(1)(ozet.yurunen_metre)],
        ['Toplama süresi (dk)', hane(1)(ozet.toplama_dakika)],
        ['Sipariş başına süre (dk)', hane(2)(ozet.siparis_basina_dakika)],
        ['Geç kalan sipariş', hane(0)(ozet.gec_siparis)],
      ]
      for (const [etiket, deger] of kartlar) expect(parca, `${anahtar}: ${etiket}`).toContain(`<dt>${etiket}</dt><dd>${deger}</dd>`)
      expect(say(parca, /<dt>/g), anahtar).toBe(kartlar.length)
      expect(metni(parca), anahtar).toContain(plan.yontem)
      // Koşul kartların hemen altında yazar; Lumoda ölçünün kendisidir, onda yazmaz.
      if (anahtar.endsWith('|lumoda')) expect(parca).not.toContain('plan-kosul')
      else expect(metni(parca), anahtar).toContain(plan.kosul)
    }
    const aciklama = metni(html.slice(html.indexOf('<p class="plan-acik">')))
    expect(say(html, /<p class="plan-acik">/g)).toBe(veri.aciklama.length + 1)
    for (const paragraf of veri.aciklama) expect(aciklama).toContain(paragraf)
    // Okur bir saatin farkını kazanç sanmasın, iki yöntemi birbiriyle karşılaştırmasın.
    for (const soz of ['tek bir saatin örneğidir', 'kazanç diye okumayın', 'aynı yöntemin içinde karşılaştırın', 'aynı değildir']) {
      expect(aciklama).toContain(soz)
    }
    expect(html).not.toMatch(SCRIPT_DESENI)
    expect(tarihIzleri(metni(html))).toEqual([])
    expect(metni(html)).not.toMatch(/\bY[0-5]\b/)
    expect(JSON.stringify(veri)).not.toContain('"gun"')
  })

  it('demo: bir yöntemin içinde üç yerleşimin turu ve siparişi aynıdır; yakın ve alçak, yakından çok yürüyüp kısa sürer', async () => {
    const { default: veri } = await import('../src/data/senaryolar/depo-yerlesimi.json')
    for (const y of ['tek-tek', 'dolu-araba'] as const) {
      const [lumoda, yakin, alcak] = (['lumoda', 'yakin', 'yakin-alcak'] as const).map((d) => veri.sonuclar[`${y}|${d}`])
      for (const x of [yakin, alcak]) {
        expect([x.ozet.tur_sayisi, x.ozet.toplanan_siparis], y).toEqual([lumoda.ozet.tur_sayisi, lumoda.ozet.toplanan_siparis])
      }
      expect(alcak.ozet.yurunen_metre, y).toBeGreaterThan(yakin.ozet.yurunen_metre)
      expect(alcak.ozet.toplama_dakika, y).toBeLessThan(yakin.ozet.toplama_dakika)
      expect(alcak.plan.yontem, y).toContain('daha çok yürünüyor')
    }
  })

  it('demo planları: sonuç başına dört kat ve bir tur planı; erişilebilir başlık, gözler sınıf başına tek yol', async () => {
    const { default: veri } = await import('../src/data/senaryolar/depo-yerlesimi.json')
    const html = oku(KOK + 'demo/index.html')
    for (const [anahtar, { ozet, plan }] of Object.entries(veri.sonuclar)) {
      const parca = sonucHtml(html, anahtar)
      const resimler = [...parca.matchAll(/<svg[^>]*role="img"[^>]*>\s*<title>([^<]+)<\/title>/g)].map(([, baslik]) => baslik)
      expect(resimler.length, anahtar).toBe(5)
      // Anahtarın küçük örnekleri dışında başlıksız resim yok.
      expect(say(parca, /<svg\b/g) - say(parca, /<svg[^>]*aria-hidden="true"/g), anahtar).toBe(5)
      expect(resimler[4], anahtar).toContain(`${ozet.tur_sayisi} tur, ${ozet.toplanan_siparis} sipariş`)
      const turlar = parca.match(/<g class="plan-tur"[^>]*>([\s\S]*?)<\/g>/)![1]
      expect(say(turlar, /<path d="M/g), anahtar).toBe(ozet.tur_sayisi)
      expect(say(parca, /<polyline class="plan-ornek"/g), anahtar).toBe(1)
      // Katlar yukarıdan aşağı; alınan satır resmin dışında, yazıyla.
      const altyazilar = [...parca.matchAll(/<figcaption>([\s\S]*?)<\/figcaption>/g)].map(([, x]) => metni(x).replace(/\s+/g, ' ').trim())
      const beklenen = ['Yer katı', '2. kat', '3. kat', 'En üst kat'].map((ad, i) => `${ad} bu saatte ${plan.katlar[i].satir} satır alındı`)
      expect(altyazilar, anahtar).toEqual(beklenen.reverse())
      for (const sinif of [1, 2, 3]) expect(say(parca, new RegExp(`<path class="kat-${sinif}"`, 'g')), anahtar).toBe(5) // dört kat ve anahtar
    }
    // Altı sonuçta 20 bine yakın göz ve 300'den çok tur var; tek tek öğe olsalar sayfa megabaytı bulurdu.
    expect(Buffer.byteLength(html)).toBeLessThan(150 * 1024)
  })

  it('Depo Toplama demosunun HTML’i bu dizinin eklediği çizimle değişmedi', () => {
    // Özet, kat planı eklenmeden önceki build'den. Depo Toplama demosu bilerek değiştirilirse burada yenilenir.
    const html = oku('depo-lojistik/depo-toplama/demo/index.html')
    const bas = html.indexOf('<div class="demo" id="demo-depo-toplama"')
    const demo = html.slice(bas, html.indexOf('</main>', bas))
    expect(createHash('sha256').update(demo).digest('hex')).toBe('cc62d11c5df77df7b88a2f36d41e6069716a52532fac3b34a2ec05a6d317f484')
  })

  it('yazılar: altısı da yayında, yazım kurallarına uyar, sırası ve yeri bellidir', () => {
    const y = yazilar()
    expect(y.map((x) => x.slug)).toEqual(SIRA)
    expect(y.filter((x) => x.durum !== 'yayinda').map((x) => x.ad)).toEqual([])
    expect(y.map((x) => x.sira)).toEqual([1, 2, 3, 4, 5, 6])
    for (const x of y) {
      expect(x.tip === 'hikaye', x.ad).toBe(x.sira === 1)
      expect(x.tip === 'sonuc', x.ad).toBe(x.sira === SIRA.length)
      // Köprü yalnız son yazıda, bir kez.
      expect((x.kaynak.match(/<Lumtify\b/g) ?? []).length, x.ad).toBe(x.sira === SIRA.length ? 1 : 0)
    }
    expect(y.flatMap((x) => yazimIhlalleri(x.kaynak, x))).toEqual([])
    const kapak = oku(KOK + 'index.html')
    const yerler = y.map((x) => kapak.indexOf(`href="/${KOK}${x.slug}/"`))
    expect(yerler.every((yer) => yer > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    const html = oku(`${KOK}${y[0].slug}/index.html`)
    expect(html).toContain('kadro-kutusu')
    const baslik = html.indexOf('<h2')
    if (baslik > -1) expect(html.indexOf('kadro-kutusu')).toBeLessThan(baslik)
  })
})

describe('İade Kolileme dizisi', () => {
  const KOK = 'depo-lojistik/iade-kolileme/'
  const YAZILAR = join(YAZI_KOKU, 'depo-lojistik', 'iade-kolileme')
  const DIZI_MD = join(__dirname, '..', 'src', 'content', 'dizi', 'depo-lojistik', 'iade-kolileme.md')
  /** Dizinin beş yazısı, sırayla. */
  const SIRA = ['dolu-koli-bos-araba', 'bir-iadenin-donus-yolu', 'arabayi-doldurmak', 'masada-mi-rafta-mi', 'once-araba-sonra-koli']

  /** Dizinin var olan yazıları, sıra numarasıyla; klasör yoksa boş. */
  function yazilar(): { ad: string; slug: string; kaynak: string; tip: string; sira: number; durum: string }[] {
    if (!existsSync(YAZILAR)) return []
    return readdirSync(YAZILAR)
      .filter((ad) => ad.endsWith('.mdx'))
      .map((ad) => {
        const kaynak = readFileSync(join(YAZILAR, ad), 'utf-8')
        const { data } = matter(kaynak)
        return {
          ad,
          slug: ad.replace(/\.mdx$/, ''),
          kaynak,
          tip: String(data.tip),
          sira: Number(data.sira),
          durum: String(data.durum ?? 'yayinda'),
        }
      })
      .sort((a, b) => a.sira - b.sira)
  }

  /** Demo sayfasında bir sonucun HTML'i. */
  function sonucHtml(html: string, anahtar: string): string {
    const bas = html.indexOf(`<div class="demo-sonuc" data-anahtar="${anahtar}"`)
    expect(bas, anahtar).toBeGreaterThan(-1)
    const sonraki = html.indexOf('<div class="demo-sonuc"', bas + 1)
    return html.slice(bas, sonraki > -1 ? sonraki : html.indexOf('<p class="plan-acik">', bas))
  }
  const metni = (html: string) =>
    html.replace(/<style[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, '').replace(/&#39;/g, "'").replace(/\s+/g, ' ')
  const say = (parca: string, desen: RegExp) => (parca.match(desen) ?? []).length

  it('dizi harita kimliğine bağlı; alan kapağı diziyi listeler, dizi kapağı demoya bağlanır', () => {
    const { data } = matter(readFileSync(DIZI_MD, 'utf-8'))
    expect(data).toMatchObject({ baslik: 'İade Kolileme', alan: 'depo-lojistik', algoritmalar: ['iade-kolileme'], demo: true })
    expect(algoritmaBul('iade-kolileme')?.asama.slug).toBe('depo-lojistik')
    expect(oku('depo-lojistik/index.html')).toContain(`href="/${KOK}"`)
    expect(oku(KOK + 'index.html')).toContain(`href="/${KOK}demo/"`)
  })

  it('dizi sayfası soruyla açılır, Deniz ve Pars’ı anar, komşu dizilere bağlanır; sonuç söylemez, tarih vermez', () => {
    // Rakam taşımaması, sonuç söylemediğinin denetlenebilir yanıdır; sonuçlar yazılarındır.
    const kaynak = readFileSync(DIZI_MD, 'utf-8')
    const { content, data } = matter(kaynak)
    expect(bloklar(content)[0]).toMatch(/^[^.]+\?/)
    for (const soz of ['Deniz', 'Pars', '](/depo-lojistik/depo-toplama/)', '](/depo-lojistik/depo-yerlesimi/)']) expect(content).toContain(soz)
    expect(content + data.ozet).not.toMatch(/\d/)
    expect(content + data.ozet).not.toMatch(/\b(?:Bey|Hanım|kadın|adam)\b/i)
    expect(tarihIzleri(kaynak)).toEqual([])
  })

  it('demo: 4 × 4 × 2 bileşim, 10, 10 ve Orta seçili açılır; kartlar ve hüküm senaryo dosyasından', async () => {
    const { default: veri } = await import('../src/data/senaryolar/iade-kolileme.json')
    const html = oku(KOK + 'demo/index.html')
    const [ayirma, arama, koli] = veri.parametreler
    expect([ayirma.degerler, arama.degerler, koli.degerler]).toEqual([[0, 5, 10, 15], [0, 5, 10, 15], ['orta', 'buyuk']])
    expect(Object.keys(veri.sonuclar)).toEqual(
      ayirma.degerler.flatMap((a) => arama.degerler.flatMap((r) => koli.degerler.map((k) => `${a}|${r}|${k}`))),
    )
    const secili = [...html.matchAll(/<input[^>]*\bchecked\b[^>]*>/g)].map(([x]) => [x.match(/name="([^"]+)"/)![1], x.match(/value="([^"]+)"/)![1]])
    expect(secili).toEqual([
      ['iade-kolileme-ayirma', '10'],
      ['iade-kolileme-arama', '10'],
      ['iade-kolileme-koli', 'orta'],
    ])
    // :has() bilmeyen tarayıcıda da seçili görünen bileşimin sonucu durur.
    expect(html).toContain('.demo-sonuclar > [data-anahtar="10|10|orta"] { display: block }')
    expect(html).not.toContain('.demo-sonuc:first-of-type')
    for (const p of [ayirma, arama]) {
      expect(p.etiket).toMatch(/ek süresi/)
      expect(p.etiket).toContain('tek açık koli')
      expect(html).toContain(`<legend>${p.etiket}</legend>`)
    }
    const tam = (x: number) => x.toLocaleString('tr-TR')
    for (const [anahtar, { ozet, hukum, plan }] of Object.entries(veri.sonuclar)) {
      const parca = sonucHtml(html, anahtar).replace(/&#39;/g, "'")
      const kartlar = [
        ['Ayırmadan taşıyarak (saat)', tam(ozet.ayirmadan_saat)],
        ['Rafta arayarak (saat)', tam(ozet.rafta_ara_saat)],
        ['Masada ayırarak (saat)', tam(ozet.masada_ayir_saat)],
        ["En az saatlinin Lumoda'dan farkı (saat)", tam(ozet.lumoda_fark_saat)],
        ['En az saatlinin dolu arabadan farkı (saat)', tam(ozet.araba_fark_saat)],
      ]
      for (const [etiket, deger] of kartlar) expect(parca, `${anahtar}: ${etiket}`).toContain(`<dt>${etiket}</dt><dd>${deger}</dd>`)
      expect(say(parca, /<dt>/g), anahtar).toBe(kartlar.length)
      expect(metni(parca), anahtar).toContain(`${hukum.soz}: ${hukum.ad}. ${hukum.not}`)
      expect(metni(parca), anahtar).toContain(plan.yontem)
      expect(metni(parca), anahtar).toContain(plan.kosul)
      // Hükmün en az saatlisi kartlardaki en küçük sayıdır.
      const adlar = ['ayırmadan taşımak', 'rafta aramak', 'masada ayırmak']
      const saatler = [ozet.ayirmadan_saat, ozet.rafta_ara_saat, ozet.masada_ayir_saat]
      expect(hukum.ad.startsWith(adlar[saatler.indexOf(Math.min(...saatler))]), anahtar).toBe(true)
      const [bir, iki] = [...saatler].sort((a, b) => a - b)
      expect(hukum.soz, anahtar).toBe(iki - bir < 0.02 * bir ? 'Berabere' : 'En az saatli düzen')
    }
  })

  it('demo: açıklama büyük kolinin sınırını söyler; script, kol kodu ve tarih yok', async () => {
    const { default: veri } = await import('../src/data/senaryolar/iade-kolileme.json')
    const html = oku(KOK + 'demo/index.html')
    expect(say(html, /<p class="plan-acik">/g)).toBe(veri.aciklama.length)
    const aciklama = metni(html.slice(html.indexOf('<p class="plan-acik">')))
    for (const paragraf of veri.aciklama) expect(aciklama).toContain(paragraf)
    for (const soz of ['Bu uzama saatlerde sayılmaz', 'saniye uzarsa biter', 'ölçüm değil, varsayımdır', "Büyük'ü seçin"]) {
      expect(aciklama).toContain(soz)
    }
    // Depo Toplama planının cümleleri buraya geçmez.
    for (const soz of ['Geç kalan', 'sevk alanı', 'Sevk alanı', 'sipariş']) expect(metni(html.slice(html.indexOf('<div class="demo"'))).split('Bütün kombinasyonlar')[0]).not.toContain(soz)
    expect(html).not.toMatch(SCRIPT_DESENI)
    expect(tarihIzleri(metni(html))).toEqual([])
    expect(metni(html)).not.toMatch(/[İI][0-4]\b|\bK\s*=/)
    expect(JSON.stringify(veri)).not.toContain('"tarih"')
  })

  it('demo planları: sonuç başına başlıklı tek resim, koli başına bir çizgi; sayfa 400 KB’ı aşmaz', async () => {
    const { default: veri } = await import('../src/data/senaryolar/iade-kolileme.json')
    const html = oku(KOK + 'demo/index.html')
    for (const [anahtar, { plan }] of Object.entries(veri.sonuclar)) {
      const parca = sonucHtml(html, anahtar)
      const resimler = [...parca.matchAll(/<svg[^>]*role="img"[^>]*>\s*<title>([^<]+)<\/title>/g)].map(([, baslik]) => baslik)
      expect(resimler, anahtar).toEqual([plan.baslik])
      expect(say(parca, /<svg\b/g), anahtar).toBe(1)
      const turlar = parca.match(/<g class="plan-tur"[^>]*>([\s\S]*?)<\/g>/)![1]
      expect(say(turlar, /<path d="M/g), anahtar).toBe(plan.turlar.length)
      expect(say(parca, /class="plan-ornek"/g), anahtar).toBe(1)
      expect(parca, anahtar).toContain('>İade masası</text>')
    }
    expect(Buffer.byteLength(html)).toBeLessThan(400 * 1024)
  })

  it('öteki dizilerin demo HTML’i bu dizinin eklediği seçenek ve çizimle değişmedi', () => {
    // Özetler, bu dizinin demosu eklenmeden önceki build'den; İade Kolileme'ninki Ağ Tasarımı'ndan, Ağ Tasarımı'nınki Açma-Kapama Transferi'nden, onunki Müşteri Terk Tahmini'nden, Müşteri Terk'inki Tedarikçi Performansı'ndan, onunki Talep Tahmini'nden, Talep Tahmini'ninki Ürün Sıralama'dan, onunki Yaşam Boyu Değer'den öncekinden. Bir demo bilerek değiştirilirse yalnız onun özeti yenilenir.
    const ONCEKI: Record<string, string> = {
      'acma-kapama-transferi': 'a8564100fe0fb1c8',
      'ag-tasarimi': '207e1427cbfe93ae',
      'beden-koli': '63eb660223c37fde',
      'blok-transfer': 'fd2eedfd994a9d5f',
      'depo-toplama': 'd270ffcdc1406c2f',
      'depo-yerlesimi': 'a916f3ce3f38648c',
      'depodan-magazaya': '9153d357e77ccfe5',
      'iade-kolileme': '47462a7d1f1e54a7',
      'ilk-sevkiyat': 'c229ed0d8e89ef2f',
      'indirim-takvimi': '0903ea39df40a20f',
      'kiriklik-transferi': 'ff32ff2ee450ae33',
      'magaza-gruplama': '30e3552f6aecaac5',
      'musteri-terk': '69a572737f6f9e14',
      'rota-optimizasyonu': '6d37e30e459ff92d',
      'sku-rasyonalizasyonu': '87a0532b38d7cf70',
      'talep-tahmini': '79a8a2ddd78baa91',
      'tedarikci-performansi': '29e870b554445da7',
      'transfer-getirisi': 'cab21079a81fe6c6',
      'urun-siralama': '42ed7a381d7b8f4b',
      'yasam-egrisi': '31e0826f464cba74',
    }
    const bulunan: Record<string, string> = {}
    for (const { html } of tumSayfalar()) {
      for (const [, ad] of html.matchAll(/<div class="demo" id="demo-([^"]+)"/g)) {
        if (!(ad in ONCEKI)) continue
        const bas = html.indexOf(`<div class="demo" id="demo-${ad}"`)
        const ozet = createHash('sha256').update(html.slice(bas, html.indexOf('<p class="demo-not">', bas))).digest('hex').slice(0, 16)
        expect(ozet, ad).toBe(ONCEKI[ad])
        bulunan[ad] = ozet
      }
    }
    expect(bulunan).toEqual(ONCEKI)
  })

  it('yazılar: beşi de yayında, yazım kurallarına uyar, sırası ve yeri bellidir', () => {
    const y = yazilar()
    expect(y.map((x) => x.slug)).toEqual(SIRA)
    expect(y.filter((x) => x.durum !== 'yayinda').map((x) => x.ad)).toEqual([])
    expect(y.map((x) => x.sira)).toEqual([1, 2, 3, 4, 5])
    for (const x of y) {
      expect(x.tip === 'hikaye', x.ad).toBe(x.sira === 1)
      expect(x.tip === 'sonuc', x.ad).toBe(x.sira === SIRA.length)
      // Köprü yalnız son yazıda, bir kez.
      expect((x.kaynak.match(/<Lumtify\b/g) ?? []).length, x.ad).toBe(x.sira === SIRA.length ? 1 : 0)
      // Kol kodları (İ0–İ4) yazıya geçmez; kod bloğundaki adlar da kendi sözüyledir.
      expect(x.kaynak, x.ad).not.toMatch(/[İI][0-4](?!\d)/)
    }
    expect(y.flatMap((x) => yazimIhlalleri(x.kaynak, x))).toEqual([])
    const kapak = oku(KOK + 'index.html')
    const yerler = y.map((x) => kapak.indexOf(`href="/${KOK}${x.slug}/"`))
    expect(yerler.every((yer) => yer > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    const html = oku(`${KOK}${y[0].slug}/index.html`)
    expect(html).toContain('kadro-kutusu')
    const baslik = html.indexOf('<h2')
    if (baslik > -1) expect(html.indexOf('kadro-kutusu')).toBeLessThan(baslik)
    // Karar yazısı demoya ve yerleşimi değiştiren diziye bağlanır.
    const son = oku(`${KOK}${SIRA[SIRA.length - 1]}/index.html`)
    for (const adres of [`/${KOK}demo/`, '/depo-lojistik/depo-yerlesimi/']) expect(son, adres).toContain(`<a href="${adres}">`)
  })
})

describe('Ağ Tasarımı dizisi', () => {
  const KOK = 'depo-lojistik/ag-tasarimi/'
  const YAZILAR = join(YAZI_KOKU, 'depo-lojistik', 'ag-tasarimi')
  const DIZI_MD = join(__dirname, '..', 'src', 'content', 'dizi', 'depo-lojistik', 'ag-tasarimi.md')
  /** Dizinin beş yazısı, sırayla. */
  const SIRA = ['ankaraya-bir-depo', 'bir-agin-maliyeti', 'once-bugunku-ag', 'ikinci-tesis-nereye', 'bir-gun-kaca']

  /** Dizinin var olan yazıları, sıra numarasıyla; klasör yoksa boş. */
  function yazilar(): { ad: string; slug: string; kaynak: string; tip: string; sira: number; durum: string }[] {
    if (!existsSync(YAZILAR)) return []
    return readdirSync(YAZILAR)
      .filter((ad) => ad.endsWith('.mdx'))
      .map((ad) => {
        const kaynak = readFileSync(join(YAZILAR, ad), 'utf-8')
        const { data } = matter(kaynak)
        return {
          ad,
          slug: ad.replace(/\.mdx$/, ''),
          kaynak,
          tip: String(data.tip),
          sira: Number(data.sira),
          durum: String(data.durum ?? 'yayinda'),
        }
      })
      .sort((a, b) => a.sira - b.sira)
  }

  /** Demo sayfasında bir sonucun HTML'i. */
  function sonucHtml(html: string, anahtar: string): string {
    const bas = html.indexOf(`<div class="demo-sonuc" data-anahtar="${anahtar}"`)
    expect(bas, anahtar).toBeGreaterThan(-1)
    const sonraki = html.indexOf('<div class="demo-sonuc"', bas + 1)
    return html.slice(bas, sonraki > -1 ? sonraki : html.indexOf('<svg class="ag-tanim"', bas))
  }
  const metni = (html: string) =>
    html.replace(/<style[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, '').replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/\s+/g, ' ')
  const say = (parca: string, desen: RegExp) => (parca.match(desen) ?? []).length

  it('dizi harita kimliğine bağlı; alan kapağı diziyi listeler, dizi kapağı demoya bağlanır', () => {
    const { data } = matter(readFileSync(DIZI_MD, 'utf-8'))
    expect(data).toMatchObject({ baslik: 'Ağ Tasarımı', alan: 'depo-lojistik', algoritmalar: ['ag-tasarimi'], demo: true })
    expect(algoritmaBul('ag-tasarimi')?.asama.slug).toBe('depo-lojistik')
    expect(oku('depo-lojistik/index.html')).toContain(`href="/${KOK}"`)
    expect(oku(KOK + 'index.html')).toContain(`href="/${KOK}demo/"`)
  })

  it('dizi sayfası soruyla açılır, kadroyu anar, Rota’ya bağlanır, parsiyeli tanımlar; tarih vermez', () => {
    const kaynak = readFileSync(DIZI_MD, 'utf-8')
    const { content, data } = matter(kaynak)
    expect(bloklar(content)[0]).toMatch(/^[^.]+\?/)
    for (const soz of ['Levent', 'Deniz', 'Pars', '](/depo-lojistik/rota-optimizasyonu/)', '](/sozluk/aktarma/)', '](/sozluk/#ana-hat)']) expect(content).toContain(soz)
    expect(content.replace(/\s+/g, ' ')).toContain('malı başka şirketlerin yüküyle aynı araçta taşıyan nakliyeci')
    // Bulgu: tek sayı, yanında iki koşulu; satış hükmü üç ölçümle birlikte.
    const metin = content.replace(/\s+/g, ' ')
    expect((content + data.ozet).match(/\d+(?:,\d+)?/g)).toEqual(['16,7'])
    expect(metin).toMatch(/16,7 milyon TL azaltıyor\. İki koşulu var: parsiyel firma malı söz verdiği gün getirecek, tarifesi de bugünkü gibi kalacak/)
    expect(metin).toMatch(/planladığımız ölçümde bu ağlar düzeltilmiş ağla berabere.*Sonradan eklediğimiz iki ölçümde pahalı/)
    expect(metin).toContain('önce kural, sonra gerekirse tesis')
    expect(content + data.ozet).not.toMatch(/\b(?:Bey|Hanım|kadın|adam)\b/i)
    expect(tarihIzleri(kaynak)).toEqual([])
  })

  it('sözlük: aktarma ve ana hat listede; aktarmanın sayfası var, ana hattın yok', () => {
    const html = oku('sozluk/index.html')
    for (const id of ['aktarma', 'ana-hat']) expect(html).toContain(`id="${id}"`)
    expect(existsSync(DIST + 'sozluk/aktarma/index.html')).toBe(true)
    expect(existsSync(DIST + 'sozluk/ana-hat/index.html')).toBe(false)
  })

  it('demo: 5 × 2 × 2 bileşim, bugünkü ağ seçili açılır; kartlar, notlar ve hüküm senaryo dosyasından', async () => {
    const { default: veri } = await import('../src/data/senaryolar/ag-tasarimi.json')
    const html = oku(KOK + 'demo/index.html')
    const [ag, kural, atama] = veri.parametreler
    expect([ag.degerler, kural.degerler, atama.degerler]).toEqual([
      ['gebze', 'izmir', 'ankara_aktarma', 'ankara_depo', 'adana'],
      ['bugunku', 'yuk'],
      ['hiz', 'maliyet'],
    ])
    expect(Object.keys(veri.sonuclar)).toEqual(
      ag.degerler.flatMap((a) => kural.degerler.flatMap((k) => atama.degerler.map((m) => `${a}|${k}|${m}`))),
    )
    expect(html).toContain('<span>+ Ankara aktarma (bizim varsayımımız)</span>')
    const secili = [...html.matchAll(/<input[^>]*\bchecked\b[^>]*>/g)].map(([x]) => [x.match(/name="([^"]+)"/)![1], x.match(/value="([^"]+)"/)![1]])
    expect(secili).toEqual([
      ['ag-tasarimi-ag', 'gebze'],
      ['ag-tasarimi-kural', 'bugunku'],
      ['ag-tasarimi-atama', 'hiz'],
    ])
    const bicim = (x: number, hane: number, isaret = false) =>
      (isaret && x > 0 ? '+' : '') + x.toLocaleString('tr-TR', { minimumFractionDigits: hane, maximumFractionDigits: hane }).replace('-', '−')
    type Satir = { ad: string; deger: string; ek?: string; hukum: string }
    for (const [anahtar, { ozet, hukum, ...sonuc }] of Object.entries(veri.sonuclar)) {
      const parca = sonucHtml(html, anahtar)
      const kartlar: [string, string][] = [
        ['Yıllık fatura (milyon TL)', bicim(ozet.yillik_fatura_mtl, 1)],
        ['Fatura farkı, bugünkü ağa göre (milyon TL)', bicim(ozet.bugunku_farki_mtl, 1, true)],
        ['Fatura farkı, düzeltilmiş ağa göre (milyon TL)', bicim(ozet.duzeltilmis_farki_mtl, 1, true)],
        ['Ortalama teslim günü', bicim(ozet.ort_teslim_gunu, 2)],
      ]
      for (const [etiket, deger] of kartlar) expect(parca, `${anahtar}: ${etiket}`).toContain(`<dt>${etiket}</dt><dd>${deger}</dd>`)
      expect(say(parca, /<dt>/g), anahtar).toBe(kartlar.length)
      expect(metni(parca), anahtar).toContain(`${hukum.soz}: ${hukum.ad}. ${hukum.not}`)
      // İki koşul her sonuçta görünür yerde: kutunun içinde değil.
      expect(metni(parca), anahtar).toContain(hukum.kosul)
      expect(hukum.kosul, anahtar).toMatch(/söz verdiği gün.*tarifesi bugünkü/)
      // Satış tek sayıyla yazılmaz: ya üç ölçüm yan yana ya da farkın olmadığı söylenir.
      const satis = 'satis' in sonuc ? (sonuc.satis as { satirlar: Satir[]; not: string }) : undefined
      const govde = [...parca.matchAll(/<tr>\s*<th scope="row">[\s\S]*?<\/tr>/g)].map(([x]) => metni(x).trim())
      expect(govde, anahtar).toEqual(
        (satis?.satirlar ?? []).map(({ ad, deger, ek, hukum: h }) => `${ad}${deger}${ek ? ` ${ek}` : ''}${h}`),
      )
      expect([0, 3], anahtar).toContain(govde.length)
      expect(satis === undefined, anahtar).toBe(anahtar.startsWith('gebze|bugunku|'))
      if (satis) expect(metni(parca), anahtar).toContain(satis.not)
      if (satis?.satirlar.length) {
        expect(satis.satirlar.map((x) => x.ad.split(' ')[0]), anahtar).toEqual(['Sonucu', 'Sonradan', 'Sonradan'])
        // "Hızlı teslim kârı düşürür" izlenimi bırakılmaz.
        if (satis.satirlar.some((x) => x.deger.includes('−'))) expect(satis.not, anahtar).toMatch(/kârı düşürdüğünü göstermez|daha geç varıyor/)
        // Satışı tek senaryoda ölçülen sonuç kazanan söylemez.
        const tek = satis.satirlar[0].ek === 'tek senaryo'
        expect(hukum.ad.includes('hüküm yok'), anahtar).toBe(tek)
        if (tek) expect(hukum.ad + hukum.not, anahtar).not.toMatch(/ucuz|pahalı|berabere/i)
      }
    }
    // Yalnız Gebze'de mağaza seçimi etkisizdir ve sayfa bunu söyler.
    for (const k of ['bugunku', 'yuk'] as const) {
      expect(veri.sonuclar[`gebze|${k}|hiz`]).toEqual(veri.sonuclar[`gebze|${k}|maliyet`])
      expect(veri.sonuclar[`gebze|${k}|hiz`].hukum.not).toContain('son seçim bir şey değiştirmez')
    }
  })

  it('demo: açıklama kuralları ve sınırları söyler; script, kol kodu ve tarih yok', async () => {
    const { default: veri } = await import('../src/data/senaryolar/ag-tasarimi.json')
    const html = oku(KOK + 'demo/index.html')
    expect(say(html, /<p class="ag-acik">/g)).toBe(veri.aciklama.length)
    const aciklama = metni(html.slice(html.indexOf('<details class="ag-ayrinti">')))
    for (const paragraf of veri.aciklama) expect(aciklama).toContain(paragraf)
    for (const soz of ['bizim varsayımımızdır', 'Yalnız Gebze varken bu seçim bir şey değiştirmez', 'ilkinin sonucu senaryodan senaryoya çok oynadığı için ekledik', 'ikisinin toplamının yönünü bilmiyoruz', 'yolda geciken kamyon sayılmaz']) {
      expect(aciklama).toContain(soz)
    }
    expect(html).not.toMatch(SCRIPT_DESENI)
    expect(tarihIzleri(metni(html))).toEqual([])
    expect(metni(html)).not.toMatch(/\bA[0-6]\b|yol 0/)
  })

  it('demo haritaları: sonuç başına başlıklı tek resim, mağaza başına bir işaret, ortak anahtar; sayfa 400 KB’ı aşmaz', async () => {
    const { default: veri } = await import('../src/data/senaryolar/ag-tasarimi.json')
    const html = oku(KOK + 'demo/index.html')
    for (const [anahtar, { dagitim }] of Object.entries(veri.sonuclar)) {
      const parca = sonucHtml(html, anahtar)
      const resimler = [...parca.matchAll(/<svg[^>]*role="img"[^>]*>\s*<title>([^<]+)<\/title>/g)].map(([, baslik]) => baslik)
      expect(resimler.length, anahtar).toBe(1)
      expect(say(parca, /<svg\b/g), anahtar).toBe(1)
      const hane = (kod: string) => [...dagitim.magaza].filter((x) => x === kod).length
      const baslik = resimler[0].replace(/&#39;/g, "'")
      expect(baslik, anahtar).toContain(`Türkiye haritasında ${veri.ag.magazalar.length} mağaza. Gebze'den mal alan ${hane('k') + hane('p')} mağaza: ${hane('k')} çoğunlukla kamyonla, ${hane('p')} çoğunlukla parsiyelle.`)
      // Aynı cümle ekranda da okunur.
      expect(metni(parca.slice(parca.indexOf('<p class="ag-sayim"'))), anahtar).toContain(baslik)
      expect(say(parca, /<use href="#ag-daire"/g), anahtar).toBe(hane('k') + hane('p') + hane('-'))
      expect(say(parca, /<use href="#ag-baklava"/g), anahtar).toBe(hane('K') + hane('P'))
      expect(say(parca, /<rect class="ag-tesis/g), anahtar).toBe(anahtar.startsWith('gebze|') ? 1 : 2)
    }
    for (const id of ['ag-ulke', 'ag-daire', 'ag-baklava']) expect(say(html, new RegExp(` id="${id}"`, 'g')), id).toBe(1)
    for (const ad of ["Gebze'den, çoğunlukla kamyonla", "Gebze'den, çoğunlukla parsiyelle", 'İkinci tesisten, çoğunlukla kamyonla', 'İkinci tesisten, çoğunlukla parsiyelle']) {
      expect(metni(html.slice(html.indexOf('<ul class="ag-anahtar"')))).toContain(ad)
    }
    expect(Buffer.byteLength(html)).toBeLessThan(400 * 1024)
  })

  it('yazılar: var olanlar sırasında ve yerinde, yayındakiler yazım kurallarına uyar (dosyalar geldikçe etkin)', () => {
    const y = yazilar()
    for (const x of y) {
      expect(x.slug, x.ad).toBe(SIRA[x.sira - 1])
      expect(x.tip === 'hikaye', x.ad).toBe(x.sira === 1)
      expect(x.tip === 'sonuc', x.ad).toBe(x.sira === SIRA.length)
      // Köprü yalnız son yazıda, bir kez.
      const kopru = (x.kaynak.match(/<Lumtify\b/g) ?? []).length
      expect(kopru, x.ad).toBe(x.sira === SIRA.length && x.durum === 'yayinda' ? 1 : 0)
      // Kol kodları (A0–A6) yazıya geçmez.
      expect(x.kaynak, x.ad).not.toMatch(/\bA[0-6]\b/)
    }
    expect(y.filter((x) => x.durum === 'yayinda').flatMap((x) => yazimIhlalleri(x.kaynak, x))).toEqual([])
    // Hazırlanan iskelet de sayfada görünür: tarih kuralı ona da uygulanır.
    expect(y.flatMap((x) => tarihIzleri(x.kaynak).map((iz) => `${x.ad}: ${iz}`))).toEqual([])
    const kapak = oku(KOK + 'index.html')
    const yerler = y.map((x) => kapak.indexOf(`href="/${KOK}${x.slug}/"`))
    expect(yerler.every((yer) => yer > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    for (const x of y.filter((z) => z.tip === 'hikaye' && z.durum === 'yayinda')) {
      const html = oku(`${KOK}${x.slug}/index.html`)
      expect(html, x.ad).toContain('kadro-kutusu')
      const baslik = html.indexOf('<h2')
      if (baslik > -1) expect(html.indexOf('kadro-kutusu'), x.ad).toBeLessThan(baslik)
    }
  })
})

describe('Açma-Kapama Transferi dizisi', () => {
  const KOK = 'transfer/acma-kapama-transferi/'
  const YAZILAR = join(YAZI_KOKU, 'transfer', 'acma-kapama-transferi')
  const DIZI_MD = join(__dirname, '..', 'src', 'content', 'dizi', 'transfer', 'acma-kapama-transferi.md')
  /** Dizinin altı yazısı, sırayla. */
  const SIRA = [
    'biri-aciliyor-biri-kapaniyor',
    'yeni-magazanin-ihtiyaci',
    'mali-kim-verecek',
    'kapanmadan-once',
    'kapanan-magazanin-mali',
    'basari-nasil-olculur',
  ]
  const yazilar = () =>
    readdirSync(YAZILAR)
      .filter((ad) => ad.endsWith('.mdx'))
      .map((ad) => {
        const kaynak = readFileSync(join(YAZILAR, ad), 'utf-8')
        const { data } = matter(kaynak)
        return { ad, slug: ad.replace(/\.mdx$/, ''), kaynak, tip: String(data.tip), sira: Number(data.sira), durum: String(data.durum) }
      })
      .sort((a, b) => a.sira - b.sira)
  const metni = (html: string) =>
    html.replace(/<style[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, '').replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/\s+/g, ' ')

  it('dizi harita kimliğine bağlı; alan kapağı diziyi listeler, dizi kapağı demoya bağlanır', () => {
    const kaynak = readFileSync(DIZI_MD, 'utf-8')
    const { data, content } = matter(kaynak)
    expect(data).toMatchObject({ baslik: 'Açma-Kapama Transferi', alan: 'transfer', algoritmalar: ['acma-kapama-transferi'], demo: true })
    expect(algoritmaBul('acma-kapama-transferi')?.asama.slug).toBe('transfer')
    expect(oku('transfer/index.html')).toContain(`href="/${KOK}"`)
    expect(oku(KOK + 'index.html')).toContain(`href="/${KOK}demo/"`)
    expect(bloklar(content)[0]).toContain('?')
    expect(tarihIzleri(kaynak)).toEqual([])
  })

  it('demo: 8 mağaza × 4 karar, Kars seçili açılır; kartlar ve hüküm senaryo dosyasından; script, tarih yok', async () => {
    const { default: veri } = await import('../src/data/senaryolar/acma-kapama-transferi.json')
    const { demoDegeri } = await import('../src/lib/demoBicim')
    const html = oku(KOK + 'demo/index.html')
    const [magaza, karar] = veri.parametreler
    expect([magaza.degerler.length, karar.degerler.length]).toEqual([8, 4])
    expect(Object.keys(veri.sonuclar)).toEqual(magaza.degerler.flatMap((m) => karar.degerler.map((k) => `${m}|${k}`)))
    const secili = [...html.matchAll(/<input[^>]*\bchecked\b[^>]*>/g)].map(([x]) => x.match(/value="([^"]+)"/)![1])
    expect(secili).toEqual(['M077', 'kural'])
    const ETIKET: Record<string, string> = {
      tasinan_sezonluk: 'Olay günü taşınan sezonluk mal (adet)',
      magazalar_arasi: 'Bunun mağazalar arası gideni (adet)',
      olay_rotasi: 'Mağazalar arası rota',
      sezonluk_ciro_bin: "Sezonluk ciro, Lumoda'ya göre (bin TL)",
      devamli_kar_bin: "Her sezon satılan ürünlerin kârı, Lumoda'ya göre (bin TL)",
      tasima_farki_bin: "Taşıma gideri, Lumoda'ya göre (bin TL)",
      net_farki_bin: "Net, Lumoda'ya göre (bin TL)",
    }
    for (const [anahtar, { ozet, hukum }] of Object.entries(veri.sonuclar)) {
      const bas = html.indexOf(`<div class="demo-sonuc" data-anahtar="${anahtar}"`)
      expect(bas, anahtar).toBeGreaterThan(-1)
      const son = html.indexOf('<div class="demo-sonuc"', bas + 1)
      const parca = html.slice(bas, son > -1 ? son : html.indexOf('<p class="demo-not">', bas))
      expect(Object.keys(ozet), anahtar).toEqual(Object.keys(ETIKET))
      for (const [olcut, deger] of Object.entries(ozet)) {
        expect(parca, `${anahtar}: ${olcut}`).toContain(`<dt>${ETIKET[olcut].replace(/'/g, '&#39;')}</dt><dd>${demoDegeri(olcut, deger)}</dd>`)
      }
      expect(metni(parca), anahtar).toContain(`${hukum.soz}: ${hukum.ad}. ${hukum.not}`)
      if (anahtar.endsWith('|lumoda')) expect([ozet.sezonluk_ciro_bin, ozet.net_farki_bin], anahtar).toEqual([0, 0])
    }
    expect(html).not.toMatch(SCRIPT_DESENI)
    expect(tarihIzleri(metni(html))).toEqual([])
  })

  it('yazılar: altısı da yayında, yazım kurallarına uyar, sırası ve yeri bellidir', () => {
    const y = yazilar()
    expect(y.map((x) => x.slug)).toEqual(SIRA)
    expect(y.filter((x) => x.durum !== 'yayinda').map((x) => x.ad)).toEqual([])
    expect(y.map((x) => x.sira)).toEqual([1, 2, 3, 4, 5, 6])
    for (const x of y) {
      expect(x.tip === 'hikaye', x.ad).toBe(x.sira === 1)
      expect(x.tip === 'sonuc', x.ad).toBe(x.sira === SIRA.length)
      expect((x.kaynak.match(/<Lumtify\b/g) ?? []).length, x.ad).toBe(x.sira === SIRA.length ? 1 : 0)
      // Terim: depodan mağazaya giden mal "replenishment"tır; mağaza kimlikleri yazıya geçmez.
      expect(x.kaynak, x.ad).not.toMatch(/ikmal|\bM0\d\d\b/i)
    }
    expect(y.flatMap((x) => yazimIhlalleri(x.kaynak, x))).toEqual([])
    const kapak = oku(KOK + 'index.html')
    const yerler = y.map((x) => kapak.indexOf(`href="/${KOK}${x.slug}/"`))
    expect(yerler.every((yer) => yer > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    expect(oku(`${KOK}${SIRA[0]}/index.html`)).toContain('kadro-kutusu')
    expect(oku(`${KOK}${SIRA[4]}/index.html`)).toContain(`<a href="/${KOK}demo/">`)
  })
})

describe('Müşteri Terk Tahmini dizisi', () => {
  const KOK = 'crm/musteri-terk/'
  const YAZILAR = join(YAZI_KOKU, 'crm', 'musteri-terk')
  const DIZI_MD = join(__dirname, '..', 'src', 'content', 'dizi', 'crm', 'musteri-terk.md')
  /** Dizinin altı yazısı, sırayla. */
  const SIRA = [
    'karstan-kimse-gelmedi',
    'kim-gitti-sayilir',
    'gitme-olasiligi',
    'kimi-aramali',
    'neden-gidiyorlar',
    'basari-nasil-olculur',
  ]
  const yazilar = () =>
    readdirSync(YAZILAR)
      .filter((ad) => ad.endsWith('.mdx'))
      .map((ad) => {
        const kaynak = readFileSync(join(YAZILAR, ad), 'utf-8')
        const { data } = matter(kaynak)
        return { ad, slug: ad.replace(/\.mdx$/, ''), kaynak, tip: String(data.tip), sira: Number(data.sira), durum: String(data.durum) }
      })
      .sort((a, b) => a.sira - b.sira)
  const metni = (html: string) =>
    html.replace(/<style[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, '').replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/\s+/g, ' ')

  it('dizi harita kimliğine bağlı; alan kapağı diziyi listeler, dizi kapağı demoya bağlanır', () => {
    const kaynak = readFileSync(DIZI_MD, 'utf-8')
    const { data, content } = matter(kaynak)
    expect(data).toMatchObject({ baslik: 'Müşteri Terk Tahmini', alan: 'crm', algoritmalar: ['musteri-terk'], demo: true })
    expect(algoritmaBul('musteri-terk')?.asama.slug).toBe('crm')
    expect(oku('crm/index.html')).toContain(`href="/${KOK}"`)
    expect(oku(KOK + 'index.html')).toContain(`href="/${KOK}demo/"`)
    expect(bloklar(content)[0]).toContain('?')
    expect(tarihIzleri(kaynak)).toEqual([])
  })

  it('demo: 5 liste kuralı × 4 liste boyu, Ece’nin kuralı ve 50.000 seçili açılır; kartlar ve hüküm senaryo dosyasından; script, tarih yok', async () => {
    const { default: veri } = await import('../src/data/senaryolar/musteri-terk.json')
    const { demoDegeri } = await import('../src/lib/demoBicim')
    const html = oku(KOK + 'demo/index.html')
    const [kural, boy] = veri.parametreler
    expect([kural.degerler.length, boy.degerler.length]).toEqual([5, 4])
    expect(Object.keys(veri.sonuclar)).toEqual(kural.degerler.flatMap((k) => boy.degerler.map((n) => `${k}|${n}`)))
    const secili = [...html.matchAll(/<input[^>]*\bchecked\b[^>]*>/g)].map(([x]) => x.match(/value="([^"]+)"/)![1])
    expect(secili).toEqual(['kural_harcama', '50000'])
    const ETIKET: Record<string, string> = {
      gelmeyen_kisi: 'Sonraki yıl gelmeyen müşteri',
      donen_kisi: 'Kendiliğinden gelen müşteri',
      gelmeyen_harcama_mtl: 'Gelmeyenlerin geçen yılki harcaması (milyon TL)',
      medyan_sessizlik: 'Ortanca sessizlik (gün)',
    }
    for (const [anahtar, { ozet, hukum }] of Object.entries(veri.sonuclar)) {
      const bas = html.indexOf(`<div class="demo-sonuc" data-anahtar="${anahtar}"`)
      expect(bas, anahtar).toBeGreaterThan(-1)
      const son = html.indexOf('<div class="demo-sonuc"', bas + 1)
      const parca = html.slice(bas, son > -1 ? son : html.indexOf('<p class="demo-not">', bas))
      expect(Object.keys(ozet), anahtar).toEqual(Object.keys(ETIKET))
      for (const [olcut, deger] of Object.entries(ozet)) {
        expect(parca, `${anahtar}: ${olcut}`).toContain(`<dt>${ETIKET[olcut].replace(/'/g, '&#39;')}</dt><dd>${demoDegeri(olcut, deger)}</dd>`)
      }
      expect(metni(parca), anahtar).toContain(`${hukum.soz}: ${hukum.ad}. ${hukum.not}`)
      expect(ozet.gelmeyen_kisi + ozet.donen_kisi, anahtar).toBe(Number(anahtar.split('|')[1]))
    }
    expect(html).not.toMatch(SCRIPT_DESENI)
    expect(tarihIzleri(metni(html))).toEqual([])
  })

  it('yazılar: altısı da yayında, yazım kurallarına uyar, sırası ve yeri bellidir', () => {
    const y = yazilar()
    expect(y.map((x) => x.slug)).toEqual(SIRA)
    expect(y.filter((x) => x.durum !== 'yayinda').map((x) => x.ad)).toEqual([])
    expect(y.map((x) => x.sira)).toEqual([1, 2, 3, 4, 5, 6])
    for (const x of y) {
      expect(x.tip === 'hikaye', x.ad).toBe(x.sira === 1)
      expect(x.tip === 'sonuc', x.ad).toBe(x.sira === SIRA.length)
      expect((x.kaynak.match(/<Lumtify\b/g) ?? []).length, x.ad).toBe(x.sira === SIRA.length ? 1 : 0)
      // Mağaza kimlikleri yazıya geçmez; veride kampanya yok, listenin müşteri "kurtardığı" söylenmez.
      expect(x.kaynak, x.ad).not.toMatch(/kurtar|\bM0\d\d\b/i)
    }
    expect(y.flatMap((x) => yazimIhlalleri(x.kaynak, x))).toEqual([])
    const kapak = oku(KOK + 'index.html')
    const yerler = y.map((x) => kapak.indexOf(`href="/${KOK}${x.slug}/"`))
    expect(yerler.every((yer) => yer > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    expect(oku(`${KOK}${SIRA[0]}/index.html`)).toContain('kadro-kutusu')
    expect(oku(`${KOK}${SIRA[3]}/index.html`)).toContain(`<a href="/${KOK}demo/">`)
  })
})

describe('Tedarikçi Performansı dizisi', () => {
  const KOK = 'tedarik/tedarikci-performansi/'
  const YAZILAR = join(YAZI_KOKU, 'tedarik', 'tedarikci-performansi')
  const DIZI_MD = join(__dirname, '..', 'src', 'content', 'dizi', 'tedarik', 'tedarikci-performansi.md')
  /** Dizinin altı yazısı, sırayla. */
  const SIRA = [
    'ucuza-aldik',
    'karne-nasil-tutulur',
    'kim-gercekten-ucuz',
    'hizin-degeri',
    'karar-nasil-verilir',
    'basari-nasil-olculur',
  ]
  const yazilar = () =>
    readdirSync(YAZILAR)
      .filter((ad) => ad.endsWith('.mdx'))
      .map((ad) => {
        const kaynak = readFileSync(join(YAZILAR, ad), 'utf-8')
        const { data } = matter(kaynak)
        return { ad, slug: ad.replace(/\.mdx$/, ''), kaynak, tip: String(data.tip), sira: Number(data.sira), durum: String(data.durum) }
      })
      .sort((a, b) => a.sira - b.sira)
  const metni = (html: string) =>
    html.replace(/<style[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, '').replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/\s+/g, ' ')

  it('dizi harita kimliğine bağlı; alan kapağı diziyi listeler, dizi kapağı demoya bağlanır', () => {
    const kaynak = readFileSync(DIZI_MD, 'utf-8')
    const { data, content } = matter(kaynak)
    expect(data).toMatchObject({ baslik: 'Tedarikçi Performansı', alan: 'tedarik', algoritmalar: ['tedarikci-performans-secim'], demo: true })
    expect(algoritmaBul('tedarikci-performans-secim')?.asama.slug).toBe('tedarik')
    expect(oku('tedarik/index.html')).toContain(`href="/${KOK}"`)
    expect(oku(KOK + 'index.html')).toContain(`href="/${KOK}demo/"`)
    expect(bloklar(content)[0]).toContain('?')
    expect(tarihIzleri(kaynak)).toEqual([])
  })

  it('demo: 17 kategori × 4 seçim kuralı, Elbise ve toplam bedel seçili açılır; kartlar ve hüküm senaryo dosyasından; script, tarih yok', async () => {
    const { default: veri } = await import('../src/data/senaryolar/tedarikci-performansi.json')
    const { demoDegeri } = await import('../src/lib/demoBicim')
    const html = oku(KOK + 'demo/index.html')
    const [kategori, kural] = veri.parametreler
    expect([kategori.degerler.length, kural.degerler.length]).toEqual([17, 4])
    expect(Object.keys(veri.sonuclar)).toEqual(kategori.degerler.flatMap((k) => kural.degerler.map((n) => `${k}|${n}`)))
    const secili = [...html.matchAll(/<input[^>]*\bchecked\b[^>]*>/g)].map(([x]) => x.match(/value="([^"]+)"/)![1])
    expect(secili).toEqual(['Elbise', 'toplam'])
    const ETIKET: Record<string, string> = {
      alim_farki_mtl: "Alım parası, Lumoda'ya göre (milyon TL)",
      ciro_farki_mtl: "Satıştan gelen para, Lumoda'ya göre (milyon TL)",
      alim_sonrasi_fark_mtl: 'Alım düşüldükten sonra fark (milyon TL)',
      rpt_farki_adet: "Tekrar sipariş, Lumoda'ya göre (adet)",
    }
    for (const [anahtar, { ozet, hukum }] of Object.entries(veri.sonuclar)) {
      const bas = html.indexOf(`<div class="demo-sonuc" data-anahtar="${anahtar}"`)
      expect(bas, anahtar).toBeGreaterThan(-1)
      const son = html.indexOf('<div class="demo-sonuc"', bas + 1)
      const parca = html.slice(bas, son > -1 ? son : html.indexOf('<p class="demo-not">', bas))
      expect(Object.keys(ozet), anahtar).toEqual(Object.keys(ETIKET))
      for (const [olcut, deger] of Object.entries(ozet)) {
        expect(parca, `${anahtar}: ${olcut}`).toContain(`<dt>${ETIKET[olcut].replace(/'/g, '&#39;')}</dt><dd>${demoDegeri(olcut, deger)}</dd>`)
      }
      expect(metni(parca), anahtar).toContain(`${hukum.soz}: ${hukum.ad}. ${hukum.not}`)
      // Net fark, ciro farkı eksi alım farkı değildir (üçü de ayrı ortanca); işaretleri yine de tutarlı olmalı.
      expect(Math.abs(ozet.ciro_farki_mtl - ozet.alim_farki_mtl - ozet.alim_sonrasi_fark_mtl), anahtar).toBeLessThan(6)
    }
    expect(html).not.toMatch(SCRIPT_DESENI)
    expect(tarihIzleri(metni(html))).toEqual([])
  })

  it('yazılar: altısı da yayında, yazım kurallarına uyar, sırası ve yeri bellidir', () => {
    const y = yazilar()
    expect(y.map((x) => x.slug)).toEqual(SIRA)
    expect(y.filter((x) => x.durum !== 'yayinda').map((x) => x.ad)).toEqual([])
    expect(y.map((x) => x.sira)).toEqual([1, 2, 3, 4, 5, 6])
    for (const x of y) {
      expect(x.tip === 'hikaye', x.ad).toBe(x.sira === 1)
      expect(x.tip === 'sonuc', x.ad).toBe(x.sira === SIRA.length)
      expect((x.kaynak.match(/<Lumtify\b/g) ?? []).length, x.ad).toBe(x.sira === SIRA.length ? 1 : 0)
      // Tedarikçi kimlikleri (T01…T18) yazıya geçmez, adları geçer.
      expect(x.kaynak, x.ad).not.toMatch(/\bT(?:0\d|1[0-8])\b|ikmal/i)
    }
    expect(y.flatMap((x) => yazimIhlalleri(x.kaynak, x))).toEqual([])
    const kapak = oku(KOK + 'index.html')
    const yerler = y.map((x) => kapak.indexOf(`href="/${KOK}${x.slug}/"`))
    expect(yerler.every((yer) => yer > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    expect(oku(`${KOK}${SIRA[0]}/index.html`)).toContain('kadro-kutusu')
    expect(oku(`${KOK}${SIRA[4]}/index.html`)).toContain(`<a href="/${KOK}demo/">`)
  })
})

describe('Talep Tahmini dizisi', () => {
  const KOK = 'assortment/talep-tahmini/'
  const YAZILAR = join(YAZI_KOKU, 'assortment', 'talep-tahmini')
  const DIZI_MD = join(__dirname, '..', 'src', 'content', 'dizi', 'assortment', 'talep-tahmini.md')
  /** Dizinin altı yazısı, sırayla. */
  const SIRA = [
    'gecen-yil-ne-sattik',
    'satis-talep-degildir',
    'gecen-yili-temizlemek',
    'buyumeyi-kim-bilebilir',
    'tahminden-alima',
    'basari-nasil-olculur',
  ]
  const yazilar = () =>
    readdirSync(YAZILAR)
      .filter((ad) => ad.endsWith('.mdx'))
      .map((ad) => {
        const kaynak = readFileSync(join(YAZILAR, ad), 'utf-8')
        const { data } = matter(kaynak)
        return { ad, slug: ad.replace(/\.mdx$/, ''), kaynak, tip: String(data.tip), sira: Number(data.sira), durum: String(data.durum) }
      })
      .sort((a, b) => a.sira - b.sira)
  const metni = (html: string) =>
    html.replace(/<style[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, '').replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/\s+/g, ' ')

  it('dizi harita kimliğine bağlı; alan kapağı diziyi listeler, dizi kapağı demoya bağlanır', () => {
    const kaynak = readFileSync(DIZI_MD, 'utf-8')
    const { data, content } = matter(kaynak)
    expect(data).toMatchObject({ baslik: 'Talep Tahmini', alan: 'assortment', algoritmalar: ['orta-donem-talep'], demo: true })
    expect(algoritmaBul('orta-donem-talep')?.asama.slug).toBe('assortment')
    expect(oku('assortment/index.html')).toContain(`href="/${KOK}"`)
    expect(oku(KOK + 'index.html')).toContain(`href="/${KOK}demo/"`)
    expect(bloklar(content)[0]).toContain('?')
    expect(tarihIzleri(kaynak)).toEqual([])
  })

  it('demo: 17 kategori × 4 yöntem, Etek ve geçen yılın satışı seçili açılır; kartlar ve hüküm senaryo dosyasından; script, tarih yok', async () => {
    const { default: veri } = await import('../src/data/senaryolar/talep-tahmini.json')
    const { demoDegeri } = await import('../src/lib/demoBicim')
    const html = oku(KOK + 'demo/index.html')
    const [kategori, yontem] = veri.parametreler
    expect([kategori.degerler.length, yontem.degerler.length]).toEqual([17, 4])
    expect(Object.keys(veri.sonuclar)).toEqual(kategori.degerler.flatMap((k) => yontem.degerler.map((n) => `${k}|${n}`)))
    const secili = [...html.matchAll(/<input[^>]*\bchecked\b[^>]*>/g)].map(([x]) => x.match(/value="([^"]+)"/)![1])
    expect(secili).toEqual(['Etek', 'gecen_satis'])
    const ETIKET: Record<string, string> = {
      tahmin_farki_yuzde: 'Tahmin, gerçek talebe göre (%)',
      ilk_alim_farki_adet: "İlk sipariş, Lumoda'ya göre (adet)",
      kalan_farki_mtl: "Sezon sonunda kalan mal, Lumoda'ya göre (milyon TL)",
      alim_sonrasi_fark_mtl: 'Alım düşüldükten sonra fark (milyon TL)',
    }
    for (const [anahtar, { ozet, hukum }] of Object.entries(veri.sonuclar)) {
      const bas = html.indexOf(`<div class="demo-sonuc" data-anahtar="${anahtar}"`)
      expect(bas, anahtar).toBeGreaterThan(-1)
      const son = html.indexOf('<div class="demo-sonuc"', bas + 1)
      const parca = html.slice(bas, son > -1 ? son : html.indexOf('<p class="demo-not">', bas))
      expect(Object.keys(ozet), anahtar).toEqual(Object.keys(ETIKET))
      for (const [olcut, deger] of Object.entries(ozet)) {
        expect(parca, `${anahtar}: ${olcut}`).toContain(`<dt>${ETIKET[olcut].replace(/'/g, '&#39;')}</dt><dd>${demoDegeri(olcut, deger)}</dd>`)
      }
      expect(metni(parca), anahtar).toContain(`${hukum.soz}: ${hukum.ad}. ${hukum.not}`)
    }
    expect(html).not.toMatch(SCRIPT_DESENI)
    expect(tarihIzleri(metni(html))).toEqual([])
  })

  it('yazılar: altısı da yayında, yazım kurallarına uyar, sırası ve yeri bellidir', () => {
    const y = yazilar()
    expect(y.map((x) => x.slug)).toEqual(SIRA)
    expect(y.filter((x) => x.durum !== 'yayinda').map((x) => x.ad)).toEqual([])
    expect(y.map((x) => x.sira)).toEqual([1, 2, 3, 4, 5, 6])
    for (const x of y) {
      expect(x.tip === 'hikaye', x.ad).toBe(x.sira === 1)
      expect(x.tip === 'sonuc', x.ad).toBe(x.sira === SIRA.length)
      expect((x.kaynak.match(/<Lumtify\b/g) ?? []).length, x.ad).toBe(x.sira === SIRA.length ? 1 : 0)
      expect(x.kaynak, x.ad).not.toMatch(/\bMDL\d|ikmal/i)
    }
    expect(y.flatMap((x) => yazimIhlalleri(x.kaynak, x))).toEqual([])
    const kapak = oku(KOK + 'index.html')
    const yerler = y.map((x) => kapak.indexOf(`href="/${KOK}${x.slug}/"`))
    expect(yerler.every((yer) => yer > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    expect(oku(`${KOK}${SIRA[0]}/index.html`)).toContain('kadro-kutusu')
    expect(oku(`${KOK}${SIRA[4]}/index.html`)).toContain(`<a href="/${KOK}demo/">`)
  })
})

describe('Kampanya Planı dizisi', () => {
  const KOK = 'indirim/kampanya-plani/'
  const YAZILAR = join(YAZI_KOKU, 'indirim', 'kampanya-plani')
  const DIZI_MD = join(__dirname, '..', 'src', 'content', 'dizi', 'indirim', 'kampanya-plani.md')
  /** Dizinin altı yazısı, sırayla. */
  const SIRA = [
    'ayni-kampanya-iki-magaza',
    'kampanyanin-kar-esigi',
    'esneklik-magazadan-magazaya-degisir',
    'kagittaki-kazanc',
    'karar-nasil-verilir',
    'basari-nasil-olculur',
  ]
  const yazilar = () =>
    readdirSync(YAZILAR)
      .filter((ad) => ad.endsWith('.mdx'))
      .map((ad) => {
        const kaynak = readFileSync(join(YAZILAR, ad), 'utf-8')
        const { data } = matter(kaynak)
        return {
          ad, slug: ad.replace(/\.mdx$/, ''), kaynak, tip: String(data.tip), sira: Number(data.sira), durum: String(data.durum),
          baslik: String(data.baslik), ozet: String(data.ozet),
        }
      })
      .sort((a, b) => a.sira - b.sira)

  it('dizi harita kimliğine bağlı, demosu yok; alan kapağı iki diziyi de listeler', () => {
    const kaynak = readFileSync(DIZI_MD, 'utf-8')
    const { data, content } = matter(kaynak)
    expect(data).toMatchObject({ baslik: 'Kampanya Planı', alan: 'indirim', algoritmalar: ['fiyat-elastikiyeti'] })
    expect(data.demo ?? false).toBe(false)
    expect(algoritmaBul('fiyat-elastikiyeti')?.asama.slug).toBe('indirim')
    const alan = oku('indirim/index.html')
    expect(alan).toContain(`href="/${KOK}"`)
    expect(alan).toContain('href="/indirim/indirim-takvimi/"')
    expect(existsSync(DIST + KOK + 'demo/index.html')).toBe(false)
    expect(oku(KOK + 'index.html')).not.toContain(`href="/${KOK}demo/"`)
    expect(bloklar(content)[0]).toContain('?')
    expect(tarihIzleri(kaynak)).toEqual([])
  })

  it('yazılar: altısı da yayında, yazım kurallarına uyar, sırası ve yeri bellidir', () => {
    const y = yazilar()
    expect(y.map((x) => x.slug)).toEqual(SIRA)
    expect(y.filter((x) => x.durum !== 'yayinda').map((x) => x.ad)).toEqual([])
    expect(y.map((x) => x.sira)).toEqual([1, 2, 3, 4, 5, 6])
    for (const x of y) {
      expect(x.tip === 'hikaye', x.ad).toBe(x.sira === 1)
      expect(x.tip === 'sonuc', x.ad).toBe(x.sira === SIRA.length)
      expect((x.kaynak.match(/<Lumtify\b/g) ?? []).length, x.ad).toBe(x.sira === SIRA.length ? 1 : 0)
      // Ürün ve kampanya kimliği, saha dışı terim, kol adları sayfaya çıkmaz
      expect(x.kaynak, x.ad).not.toMatch(/\bMDL\d|\bKAT20|ikmal|esik_(?:genis|kahin)|kagit_kahin|kategorisiz|kampanyasiz|ikincisiz/i)
      // Her yazı en az bir sözlük terimine bağlanır
      expect(x.kaynak, x.ad).toMatch(/<T k="[a-z-]+">/)
      // İkinci ürün kampanyası manşet değildir: başlıkta ve özette geçmez
      expect(`${x.baslik} ${x.ozet}`, x.ad).not.toMatch(/ikinci ürün/i)
    }
    expect(y.flatMap((x) => yazimIhlalleri(x.kaynak, x))).toEqual([])
    const kapak = oku(KOK + 'index.html')
    const yerler = y.map((x) => kapak.indexOf(`href="/${KOK}${x.slug}/"`))
    expect(yerler.every((yer) => yer > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    expect(oku(`${KOK}${SIRA[0]}/index.html`)).toContain('kadro-kutusu')
    const harita = oku('sitemap-0.xml')
    for (const slug of SIRA) expect(harita, slug).toContain(`/${KOK}${slug}/`)
  })

  it('sınırlar açık yazılır; dizi öbür dizilere ve sözlüğe bağlanır', () => {
    const y = Object.fromEntries(yazilar().map((x) => [x.sira, x.kaynak]))
    // Üreteçte kampanyanın müşteri çekme ve sepet etkisi yok: 2., 4. ve 6. yazıda söylenir
    for (const sira of [2, 4, 6]) expect(y[sira], `yazı ${sira}`).toMatch(/müşteri çekm/i)
    // Satışı öne çekme de yok: 4. ve 6. yazıda
    for (const sira of [4, 6]) expect(y[sira], `yazı ${sira}`).toMatch(/öne çek/i)
    expect(y[1]).toMatch(/seçilmiş|seçtik/i)
    expect(y[2]).toContain('<T k="kar-marji">')
    expect(y[3]).toContain('<T k="kontrol-grubu">')
    expect(Object.values(y).join('\n')).toContain('<T k="fiyat-esnekligi">')
    expect(Object.values(y).join('\n')).toContain('/indirim/indirim-takvimi/')
    expect(Object.values(y).join('\n')).toContain('/assortment/talep-tahmini/')
  })
})

describe('Ürün Sıralama dizisi', () => {
  const KOK = 'crm/urun-siralama/'
  const YAZILAR = join(YAZI_KOKU, 'crm', 'urun-siralama')
  const DIZI_MD = join(__dirname, '..', 'src', 'content', 'dizi', 'crm', 'urun-siralama.md')
  /** Dizinin altı yazısı, sırayla. */
  const SIRA = [
    'etek-kacinci-sirada',
    'sira-mi-urun-mu',
    'tiklamayi-duzeltmek',
    'yeni-urun-nereye',
    'cok-tiklanan-cok-satan',
    'basari-nasil-olculur',
  ]
  const yazilar = () =>
    readdirSync(YAZILAR)
      .filter((ad) => ad.endsWith('.mdx'))
      .map((ad) => {
        const kaynak = readFileSync(join(YAZILAR, ad), 'utf-8')
        const { data } = matter(kaynak)
        return { ad, slug: ad.replace(/\.mdx$/, ''), kaynak, tip: String(data.tip), sira: Number(data.sira), durum: String(data.durum) }
      })
      .sort((a, b) => a.sira - b.sira)
  const metni = (html: string) =>
    html.replace(/<style[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, '').replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/\s+/g, ' ')

  it('dizi harita kimliğine bağlı; alan kapağı diziyi listeler, dizi kapağı demoya bağlanır', () => {
    const kaynak = readFileSync(DIZI_MD, 'utf-8')
    const { data, content } = matter(kaynak)
    expect(data).toMatchObject({ baslik: 'Ürün Sıralama', alan: 'crm', algoritmalar: ['urun-siralama'], demo: true })
    expect(algoritmaBul('urun-siralama')?.asama.slug).toBe('crm')
    expect(oku('crm/index.html')).toContain(`href="/${KOK}"`)
    expect(oku(KOK + 'index.html')).toContain(`href="/${KOK}demo/"`)
    expect(bloklar(content)[0]).toContain('?')
    expect(tarihIzleri(kaynak)).toEqual([])
  })

  it('demo: 11 liste × 6 kural, Kadın Alt Giyim ve Lumoda’nın kuralı seçili açılır; kartlar ve hüküm senaryo dosyasından; script, tarih yok', async () => {
    const { default: veri } = await import('../src/data/senaryolar/urun-siralama.json')
    const { demoDegeri } = await import('../src/lib/demoBicim')
    const html = oku(KOK + 'demo/index.html')
    const [kategori, yontem] = veri.parametreler
    expect([kategori.degerler.length, yontem.degerler.length]).toEqual([11, 6])
    expect(Object.keys(veri.sonuclar)).toEqual(kategori.degerler.flatMap((k) => yontem.degerler.map((n) => `${k}|${n}`)))
    const secili = [...html.matchAll(/<input[^>]*\bchecked\b[^>]*>/g)].map(([x]) => x.match(/value="([^"]+)"/)![1])
    expect(secili).toEqual(['Kadın Alt Giyim', 'lumoda'])
    const ETIKET: Record<string, string> = {
      tiklama_100: 'Tıklama, 100 liste açılışında',
      tiklama_farki_yuzde: "Tıklama farkı, Lumoda'ya göre (%)",
      ilk10_satis_yuzde: 'Satılan parçaların ilk 10 sıradaki payı (%)',
      bedenli_tiklama_100: 'Bedeni bulunan tıklama, 100 liste açılışında',
    }
    for (const [anahtar, { ozet, hukum }] of Object.entries(veri.sonuclar)) {
      const bas = html.indexOf(`<div class="demo-sonuc" data-anahtar="${anahtar}"`)
      expect(bas, anahtar).toBeGreaterThan(-1)
      const son = html.indexOf('<div class="demo-sonuc"', bas + 1)
      const parca = html.slice(bas, son > -1 ? son : html.indexOf('<p class="demo-not">', bas))
      expect(Object.keys(ozet), anahtar).toEqual(Object.keys(ETIKET))
      for (const [olcut, deger] of Object.entries(ozet)) {
        expect(parca, `${anahtar}: ${olcut}`).toContain(`<dt>${ETIKET[olcut].replace(/'/g, '&#39;')}</dt><dd>${demoDegeri(olcut, deger)}</dd>`)
      }
      expect(metni(parca), anahtar).toContain(`${hukum.soz}: ${hukum.ad}. ${hukum.not}`)
    }
    expect(html).not.toMatch(SCRIPT_DESENI)
    expect(tarihIzleri(metni(html))).toEqual([])
  })

  it('yazılar: altısı da yayında, yazım kurallarına uyar, sırası ve yeri bellidir', () => {
    const y = yazilar()
    expect(y.map((x) => x.slug)).toEqual(SIRA)
    expect(y.filter((x) => x.durum !== 'yayinda').map((x) => x.ad)).toEqual([])
    expect(y.map((x) => x.sira)).toEqual([1, 2, 3, 4, 5, 6])
    for (const x of y) {
      expect(x.tip === 'hikaye', x.ad).toBe(x.sira === 1)
      expect(x.tip === 'sonuc', x.ad).toBe(x.sira === SIRA.length)
      expect((x.kaynak.match(/<Lumtify\b/g) ?? []).length, x.ad).toBe(x.sira === SIRA.length ? 1 : 0)
      expect(x.kaynak, x.ad).not.toMatch(/\bMDL\d|ikmal/i)
    }
    expect(y.flatMap((x) => yazimIhlalleri(x.kaynak, x))).toEqual([])
    const kapak = oku(KOK + 'index.html')
    const yerler = y.map((x) => kapak.indexOf(`href="/${KOK}${x.slug}/"`))
    expect(yerler.every((yer) => yer > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    expect(oku(`${KOK}${SIRA[0]}/index.html`)).toContain('kadro-kutusu')
    expect(oku(`${KOK}${SIRA[4]}/index.html`)).toContain(`<a href="/${KOK}demo/">`)
  })
})

describe('Yaşam Boyu Değer dizisi', () => {
  const KOK = 'crm/yasam-boyu-deger/'
  const YAZILAR = join(YAZI_KOKU, 'crm', 'yasam-boyu-deger')
  const DIZI_MD = join(__dirname, '..', 'src', 'content', 'dizi', 'crm', 'yasam-boyu-deger.md')
  /** Dizinin altı yazısı, sırayla. */
  const SIRA = [
    'buyuk-poset',
    'bir-musteri-kac-lira',
    'ilk-sepet-ne-soyler',
    'ne-kadar-beklemeli',
    'ikinci-yil',
    'basari-nasil-olculur',
  ]
  const yazilar = () =>
    readdirSync(YAZILAR)
      .filter((ad) => ad.endsWith('.mdx'))
      .map((ad) => {
        const kaynak = readFileSync(join(YAZILAR, ad), 'utf-8')
        const { data } = matter(kaynak)
        return { ad, slug: ad.replace(/\.mdx$/, ''), kaynak, tip: String(data.tip), sira: Number(data.sira), durum: String(data.durum) }
      })
      .sort((a, b) => a.sira - b.sira)
  const metni = (html: string) =>
    html.replace(/<style[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, '').replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/\s+/g, ' ')

  it('dizi harita kimliğine bağlı; alan kapağı diziyi listeler, dizi kapağı demoya bağlanır', () => {
    const kaynak = readFileSync(DIZI_MD, 'utf-8')
    const { data, content } = matter(kaynak)
    expect(data).toMatchObject({ baslik: 'Yaşam Boyu Değer', alan: 'crm', algoritmalar: ['ltv'], demo: true })
    expect(algoritmaBul('ltv')?.asama.slug).toBe('crm')
    expect(oku('crm/index.html')).toContain(`href="/${KOK}"`)
    expect(oku(KOK + 'index.html')).toContain(`href="/${KOK}demo/"`)
    expect(bloklar(content)[0]).toContain('?')
    expect(tarihIzleri(kaynak)).toEqual([])
  })

  it('demo: 6 sepet × 2 kanal × 3 durum, indirimsiz orta sepet seçili açılır; kartlar ve hüküm senaryo dosyasından; script, tarih yok', async () => {
    const { default: veri } = await import('../src/data/senaryolar/yasam-boyu-deger.json')
    const { demoDegeri } = await import('../src/lib/demoBicim')
    const html = oku(KOK + 'demo/index.html')
    const [sepet, kanal, sonrasi] = veri.parametreler
    expect([sepet, kanal, sonrasi].map((p) => p.degerler.length)).toEqual([6, 2, 3])
    expect(Object.keys(veri.sonuclar)).toEqual(sepet.degerler.flatMap((p) => kanal.degerler.flatMap((k) => sonrasi.degerler.map((d) => `${p}|${k}|${d}`))))
    const secili = [...html.matchAll(/<input[^>]*\bchecked\b[^>]*>/g)].map(([x]) => x.match(/value="([^"]+)"/)![1])
    expect(secili).toEqual(['orta-tam', 'magaza', 'yeni'])
    const ETIKET: Record<string, string> = {
      kalan_ort_tl: 'Kalan değer, ortalama (TL)',
      kalan_ortanca_tl: 'Kalan değer, ortadaki müşteri (TL)',
      gelmeyen_yuzde: 'Bir daha gelmeyen (%)',
      ust_beste_yuzde: 'En değerli beşte bire girenler (%)',
    }
    for (const [anahtar, { ozet, hukum }] of Object.entries(veri.sonuclar)) {
      const bas = html.indexOf(`<div class="demo-sonuc" data-anahtar="${anahtar}"`)
      expect(bas, anahtar).toBeGreaterThan(-1)
      const son = html.indexOf('<div class="demo-sonuc"', bas + 1)
      const parca = html.slice(bas, son > -1 ? son : html.indexOf('<p class="demo-not">', bas))
      expect(Object.keys(ozet), anahtar).toEqual(Object.keys(ETIKET))
      for (const [olcut, deger] of Object.entries(ozet)) {
        expect(parca, `${anahtar}: ${olcut}`).toContain(`<dt>${ETIKET[olcut].replace(/'/g, '&#39;')}</dt><dd>${demoDegeri(olcut, deger)}</dd>`)
      }
      expect(metni(parca), anahtar).toContain(`${hukum.soz}: ${hukum.ad}. ${hukum.not}`)
    }
    expect(html).not.toMatch(SCRIPT_DESENI)
    expect(tarihIzleri(metni(html))).toEqual([])
  })

  it('yazılar: altısı da yayında, yazım kurallarına uyar, sırası ve yeri bellidir', () => {
    const y = yazilar()
    expect(y.map((x) => x.slug)).toEqual(SIRA)
    expect(y.filter((x) => x.durum !== 'yayinda').map((x) => x.ad)).toEqual([])
    expect(y.map((x) => x.sira)).toEqual([1, 2, 3, 4, 5, 6])
    for (const x of y) {
      expect(x.tip === 'hikaye', x.ad).toBe(x.sira === 1)
      expect(x.tip === 'sonuc', x.ad).toBe(x.sira === SIRA.length)
      expect((x.kaynak.match(/<Lumtify\b/g) ?? []).length, x.ad).toBe(x.sira === SIRA.length ? 1 : 0)
      expect(x.kaynak, x.ad).not.toMatch(/\bMDL\d|ikmal/i)
    }
    expect(y.flatMap((x) => yazimIhlalleri(x.kaynak, x))).toEqual([])
    const kapak = oku(KOK + 'index.html')
    const yerler = y.map((x) => kapak.indexOf(`href="/${KOK}${x.slug}/"`))
    expect(yerler.every((yer) => yer > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
    expect(oku(`${KOK}${SIRA[0]}/index.html`)).toContain('kadro-kutusu')
    expect(oku(`${KOK}${SIRA[2]}/index.html`)).toContain(`<a href="/${KOK}demo/">`)
  })
})

describe('dizi sayfası', () => {
  it('altı yazıyı sırayla listeler', () => {
    const html = oku('transfer/blok-transfer/index.html')
    const sira = ['magazanin-sorunu', 'karar-nasil-verilir', 'matematiksel-model', 'sql-ve-greedy', 'mip-ve-pulp', 'sonuclar']
    const yerler = sira.map((slug) => html.indexOf(slug))
    expect(yerler.every((y) => y > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
  })

  it('kısayolu açıkça söyler', () => {
    expect(oku('transfer/blok-transfer/index.html')).toMatch(/hikâye|hikaye/i)
  })

  it('CreativeWorkSeries olarak işaretlenir', () => {
    expect(oku('transfer/blok-transfer/index.html')).toContain('CreativeWorkSeries')
  })
})

describe('"Perakende analitiği nedir?" yazısı', () => {
  const YOL = 'temeller/perakende-analitigi-nedir/index.html'

  it('arama sorgusunu başlıkta ve adreste taşır', () => {
    const html = oku(YOL)
    expect(html).toContain('<title>Perakende Analitiği Nedir? · perakendeanalitigi.com</title>')
    expect(html).toMatch(/<h1>Perakende Analitiği Nedir\?<\/h1>/)
    expect(html).toContain('"@type":"Article"')
  })

  it('başlığın hemen altında tanımla açılır', () => {
    // Özet başlığın altına basılır; Google'ın alıntılayacağı paragraf budur.
    const html = oku(YOL)
    expect(html).toMatch(/<p class="ozet">Perakende analitiği, /)
  })

  it('site haritasında ilan edilir', () => {
    expect(oku('sitemap-0.xml')).toContain(`${SITE}/temeller/perakende-analitigi-nedir/`)
  })

  it('Temeller rafında ürün hiyerarşisinden önce gelir', () => {
    const html = oku('temeller/index.html')
    const nedir = html.indexOf('href="/temeller/perakende-analitigi-nedir/"')
    expect(nedir).toBeGreaterThan(-1)
    expect(nedir).toBeLessThan(html.indexOf('href="/temeller/urun-hiyerarsisi/"'))
  })

  it('yayındaki dört diziye bağlanır', () => {
    const html = oku(YOL)
    for (const dizi of [
      '/transfer/blok-transfer/',
      '/replenishment/depodan-magazaya/',
      '/rpt/tekrar-siparis/',
      '/is-zekasi/satis-kaybi/',
    ]) {
      expect(html, dizi).toContain(`href="${dizi}"`)
    }
  })
})

// Temeller'in arama için yazılmış üç yazısı (SEO planı C): alan dışından
// okur getirir, kadroyu ve terim sayfalarını tek yerden bağlar.
describe('Temeller: perakende nedir, merchandiser, metrikler', () => {
  const YAZILAR: [string, string][] = [
    ['perakende-nedir', 'Perakende Nedir, Ne Demek?'],
    ['merchandiser-ne-is-yapar', 'Merchandiser Ne Demek, Ne İş Yapar?'],
    ['perakende-metrikleri', 'Perakende Matematiği: Metrikler ve Formülleri'],
  ]

  it('üçü de üretilir, başlıkta sorguyu taşır, site haritasında ilan edilir', () => {
    const harita = oku('sitemap-0.xml')
    for (const [slug, baslik] of YAZILAR) {
      const html = oku(`temeller/${slug}/index.html`)
      expect(html, slug).toContain(`<title>${baslik} · perakendeanalitigi.com</title>`)
      expect(html, slug).toContain('"@type":"Article"')
      expect(harita, slug).toContain(`${SITE}/temeller/${slug}/`)
    }
  })

  it('özet tanımla açılır', () => {
    expect(oku('temeller/perakende-nedir/index.html')).toMatch(/<p class="ozet">Perakende, /)
    expect(oku('temeller/merchandiser-ne-is-yapar/index.html')).toMatch(/<p class="ozet">Merchandiser, /)
    expect(oku('temeller/perakende-metrikleri/index.html')).toMatch(/<p class="ozet">Perakende matematiği, /)
  })

  it('raf sırası: perakende nedir, analitik nedir, hiyerarşi, merchandiser, metrikler', () => {
    const html = oku('temeller/index.html')
    const sira = ['perakende-nedir', 'perakende-analitigi-nedir', 'urun-hiyerarsisi', 'merchandiser-ne-is-yapar', 'perakende-metrikleri']
    const yerler = sira.map((slug) => html.indexOf(`href="/temeller/${slug}/"`))
    expect(yerler.every((y) => y > -1)).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)
  })

  it('metrikler yazısı sayfası olan her ölçüyü kendi sayfasına bağlar', () => {
    const html = oku('temeller/perakende-metrikleri/index.html')
    for (const id of [
      'str', 'ros', 'cover', 'stok-devir-hizi', 'kiriklik', 'atil-stok', 'safety-stock', 'kar-marji',
      'fiyat-esnekligi', 'otb', 'tedarik-suresi', 'moq', 'ayni-magaza-buyumesi', 'musteri-terki', 'yasam-boyu-deger',
    ]) {
      expect(html, id).toContain(`href="/sozluk/${id}/"`)
    }
  })

  it('üç yazı birbirine ve "Perakende analitiği nedir?"e bağlanır', () => {
    const nedir = oku('temeller/perakende-nedir/index.html')
    expect(nedir).toContain('href="/temeller/perakende-analitigi-nedir/"')
    expect(nedir).toContain('href="/temeller/merchandiser-ne-is-yapar/"')
    const mer = oku('temeller/merchandiser-ne-is-yapar/index.html')
    expect(mer).toContain('href="/temeller/perakende-metrikleri/"')
    expect(mer).toContain('href="/temeller/perakende-analitigi-nedir/"')
    expect(oku('temeller/perakende-metrikleri/index.html')).toContain('href="/temeller/merchandiser-ne-is-yapar/"')
  })

  it('tarih, yıl ya da sezon kodu taşımaz', () => {
    for (const [slug] of YAZILAR) {
      expect(tarihIzleri(readFileSync(`src/content/yazi/temeller/${slug}.mdx`, 'utf8')), slug).toEqual([])
    }
  })
})

describe('alan sayfası', () => {
  it('dizili alan dizileri listeler', () => {
    const html = oku('transfer/index.html')
    expect(html).toContain('href="/transfer/blok-transfer/"')
  })

  it('tekil alan yazıları listeler', () => {
    const html = oku('temeller/index.html')
    expect(html).toContain('href="/temeller/urun-hiyerarsisi/"')
  })

  it('tanım paragrafıyla açılır', () => {
    // Hikâyeyle açılan sayfa alıntılanmaz (ana spec §9)
    const html = oku('transfer/index.html')
    const govde = html.slice(html.indexOf('<main'))
    expect(govde).toMatch(/Transfer,\s*bir mağazada/)
  })

  // Eski hali yalnizca tr/transfer sayfasinda `<pre` ariyordu ve mevcut alan
  // metninde zaten kod blogu yoktu: test hicbir zaman kirilamazdi. Kural
  // artik build dogrulamasinda zorlaniyor (src/lib/dogrula.ts ·
  // alanGovdeleriDogrula, tests/dogrula.test.ts); burada yalnizca sonucun
  // gercekten oyle oldugu, hem de her alan sayfasi icin dogrulaniyor.
  it('alan sayfası kod içermez', () => {
    for (const alan of [
      'transfer/index.html',
      'temeller/index.html',
      'rpt/index.html',
      'replenishment/index.html',
    ]) {
      expect(oku(alan), alan).not.toContain('<pre')
    }
  })
})

describe('ana sayfa', () => {
  it('tanım paragrafıyla açılır', () => {
    const govde = oku('index.html')
    expect(govde).toMatch(/Perakende analitiği/)
  })

  it('site adını WebSite olarak işaretler', () => {
    // Google arama sonucundaki site adını ana sayfanın WebSite kaydından
    // okur; kayıt yokken alan adını ya da tahmin ettiği bir adı basar.
    const kayitlar = [...oku('index.html').matchAll(
      /<script type="application\/ld\+json">(.*?)<\/script>/g,
    )].map((m) => JSON.parse(m[1]))
    const site = kayitlar.find((k) => k['@type'] === 'WebSite')
    expect(site).toMatchObject({
      name: 'Perakende Analitiği',
      alternateName: 'perakendeanalitigi.com',
      url: `${SITE}/`,
      inLanguage: 'tr',
    })
  })

  it('"Perakende analitiği nedir?" yazısına bağlanır', () => {
    // Raf listesi dışında tanım paragrafının hemen altında da bağlantı var:
    // ana sayfaya gelen arama ziyaretçisi ayrıntılı tanımı ilk ekranda bulur.
    const html = oku('index.html')
    const olcu = html.slice(html.indexOf('<main'), html.indexOf('id="harita"'))
    expect(olcu).toContain('href="/temeller/perakende-analitigi-nedir/"')
  })

  it("Lumoda'yı yayımlanan veri setinin mağaza sayısıyla tanıtır", () => {
    // Veri seti sayfası 84 mağaza ve online kanal diyor; ana sayfa eskiden
    // v1'in 25 mağazasını söylüyordu.
    const html = oku('index.html')
    expect(html).not.toMatch(/25 mağaza/)
    expect(html).toMatch(/84 mağaza/)
  })

  it('WebSite kaydı yalnız ana sayfadadır', () => {
    // Google kaydı yalnız ana sayfada okur; başka sayfada tekrarı gürültü.
    for (const { yol, html } of tumSayfalar()) {
      if (yol === 'index.html') continue
      expect(html, yol).not.toContain('"@type":"WebSite"')
    }
  })

  it('ağacın tamamını gösterir', () => {
    const html = oku('index.html')
    expect(html).toContain('href="/transfer/"')
    expect(html).toContain('href="/temeller/"')
    expect(html).toContain('href="/transfer/blok-transfer/"')
  })

  it('akış veya son yazılar bölümü içermez', () => {
    const html = oku('index.html')
    expect(html).not.toMatch(/son yazılar|en yeni|güncel yazılar/i)
  })
})

describe('veri seti sayfası', () => {
  it('Dataset olarak işaretlenir', () => {
    // Rakipler veri yayınlamaz; bu işaretleme ayrıştırıcıdır
    expect(oku('veri-seti/index.html')).toContain('"@type":"Dataset"')
  })

  it("v4'ün tablolarını listeler", () => {
    const html = oku('veri-seti/index.html')
    for (const tablo of [
      'magaza', 'magaza_olay', 'urun', 'paket', 'tedarikci', 'sezon', 'takvim',
      'kampanya', 'mfp_plan', 'range_plan', 'magaza_plan', 'siparis',
      'kalite_kontrol', 'satis', 'fiyat', 'stok', 'depo_stok', 'sevkiyat',
      'musteri', 'fis', 'fis_satir', 'online_liste_gunluk', 'online_olay', 'yorum',
    ]) {
      expect(html, tablo).toContain(`<code>${tablo}</code>`)
    }
  })

  it('kayıp satışı tablo olarak listelemez', () => {
    // v4 kayıp satışı yayımlamaz; kestirmek yok-satma dizisinin işidir
    expect(oku('veri-seti/index.html')).not.toContain('kayip_satis')
  })

  it("v4 release'ine bağlanır; v1–v3 arşiv bağlantıları yerinde kalır", () => {
    const html = oku('veri-seti/index.html')
    expect(html).toContain('releases/tag/veri-v4')
    expect(html).toContain('Önceki sürümler (arşiv)')
    // Bütün diziler v4'te; eski "henüz taşınmadı" cümlesi geri gelmemeli.
    expect(html).not.toContain('henüz v4')
    expect(html).toContain('releases/tag/veri-v3')
    expect(html).toContain('releases/tag/veri-v2')
    expect(html).toContain('releases/tag/veri-v1')
    expect(html).toContain('python -m perakende_veri.v4.uret')
    expect(html).toContain('python -m perakende_veri.v4.crm.uret')
  })

  it('üç formatı da duyurur', () => {
    const html = oku('veri-seti/index.html')
    expect(html).toContain('CSV')
    expect(html).toContain('Parquet')
    expect(html).toContain('DuckDB')
  })
})

describe('13. aşama adı', () => {
  it("harita 13. aşamayı 'İş Zekası ve Analitik' diye adlandırır, adres aynı kalır", () => {
    const asama = HARITA.flatMap((faz) => faz.asamalar).find((a) => a.no === 13)!
    expect(asama.ad).toBe('İş Zekası ve Analitik')
    expect(asama.slug).toBe('is-zekasi')
  })

  it('ana sayfa ve faz sayfası yeni adı basar, eskisini basmaz', () => {
    for (const yol of ['index.html', 'diger-surecler/index.html']) {
      const html = oku(yol)
      expect(html, yol).toContain('İş Zekası ve Analitik')
      expect(html, yol).not.toContain('İş zekası<')
    }
  })
})

describe('demo', () => {
  it('demo sayfası üretilir', () => {
    expect(existsSync(DIST + 'transfer/blok-transfer/demo/index.html')).toBe(true)
  })

  it('bütün kombinasyonlar HTML içinde hazır durur', () => {
    // Sunucu yok; sayfa her koşulda anında açılır
    const html = oku('transfer/blok-transfer/demo/index.html')
    expect(html).toContain('data-anahtar="6|0|greedy"')
    expect(html).toContain('data-anahtar="26|14|mip"')
  })

  it('parametre seçimi radio ile yapılır, script ile değil', () => {
    const html = oku('transfer/blok-transfer/demo/index.html')
    expect(html).toContain('type="radio"')
  })

  it('senaryo dosyası bütçeyi aşmıyor', async () => {
    // Kombinasyon sayısı çarpımsal büyür; sınır dosya boyutudur
    const { statSync } = await import('node:fs')
    const yol = fileURLToPath(new URL('../src/data/senaryolar/blok-transfer.json', import.meta.url))
    expect(statSync(yol).size).toBeLessThan(500 * 1024)
  })

  it('demo JSON sözleşmeye uyar', async () => {
    const { default: veri } = await import('../src/data/senaryolar/blok-transfer.json')
    expect(Array.isArray(veri.parametreler)).toBe(true)
    const beklenenAnahtarSayisi = veri.parametreler.reduce(
      (carpim: number, p: { degerler: unknown[] }) => carpim * p.degerler.length,
      1,
    )
    expect(Object.keys(veri.sonuclar).length).toBe(beklenenAnahtarSayisi)
  })

  it('sonuç görünürlüğü saf css :has() ile üretilir, script değil', () => {
    // hidden özniteliği yerine build-zamanında üretilen bir <style> bloğu
    // seçili radyo birleşimine karşılık gelen [data-anahtar] bloğunu açar.
    const html = oku('transfer/blok-transfer/demo/index.html')
    expect(html).toContain('<style')
    expect(html).toContain(':has(')
    // `hidden` ÖZNİTELİĞİ aranıyor, alt dize değil: `aria-hidden` erişilebilirlik
    // notudur ve görünürlük mekanizmasıyla ilgisi yoktur.
    expect(html).not.toMatch(/\shidden(=|>|\s)/)
    expect(html).not.toMatch(/<script(?![^>]*type="application\/ld\+json")/)
  })

  it(':has() desteklenmeyen tarayıcı için @supports yedeği var', () => {
    const html = oku('transfer/blok-transfer/demo/index.html')
    expect(html).toContain('@supports not selector(:has(*))')
  })

  it('üretilen kural sayısı kombinasyon sayısına eşit', async () => {
    const { default: veri } = await import('../src/data/senaryolar/blok-transfer.json')
    const beklenenAnahtarSayisi = veri.parametreler.reduce(
      (carpim: number, p: { degerler: unknown[] }) => carpim * p.degerler.length,
      1,
    )
    const html = oku('transfer/blok-transfer/demo/index.html')
    const stilEslesme = html.match(/<style[^>]*>([\s\S]*?)<\/style>/)
    expect(stilEslesme).not.toBeNull()
    const stilIcerigi = stilEslesme![1]
    const kuralSayisi = (stilIcerigi.match(/\[data-anahtar="[^"]+"\]\s*\{\s*display:\s*block\s*\}/g) ?? []).length
    expect(kuralSayisi).toBe(beklenenAnahtarSayisi)
  })

  it('kapalı tavan ekranda etiketiyle görünür', () => {
    // Ham "0" okuyucuya bir şey söylemez; kadranın ilk tıkı yayımlanmış
    // referans senaryodur ve adı vardır.
    const html = oku('transfer/blok-transfer/demo/index.html')
    expect(html).toContain('kapalı')
  })

  it('kayıp satış yakalama ölçütü ekranda', () => {
    // 18 → 14 gibi kötü bir kombinasyonun neden kötü olduğu net kazançta
    // görünmüyor; yalnız bu metrikte görünüyor.
    const html = oku('transfer/blok-transfer/demo/index.html')
    expect(html).toContain('Kayıp satış yakalama')
    expect(html).not.toContain('kayip_yakalama_yuzde')   // ham anahtar sızmasın
  })

  it('getiri demosunun ölçüt etiketleri var', async () => {
    // Etiket eksikse bileşen ham anahtarı basar; okuyucu 'net_kar_tl' görür.
    const { default: veri } = await import('../src/data/senaryolar/transfer-getirisi.json')
    const ilk = Object.keys(veri.sonuclar)[0]
    const olcutler = Object.keys(veri.sonuclar[ilk as keyof typeof veri.sonuclar].ozet)
    const kaynak = await import('node:fs').then((fs) =>
      fs.readFileSync(fileURLToPath(new URL('../src/components/Demo.astro', import.meta.url)), 'utf8'),
    )
    for (const olcut of olcutler) {
      expect(kaynak).toContain(`${olcut}:`)
    }
  })

  it('mağaza gruplama demosunun ölçüt etiketleri var ve ham anahtar sızmıyor', async () => {
    // Kümeleme demosunun kartları (hakem ARI, kararlılık, en küçük küme,
    // siluet) Demo.astro'nun ETIKETLER sözlüğünden gelir; etiket eksikse
    // okuyucu 'hakem_ari' görür.
    const { default: veri } = await import('../src/data/senaryolar/magaza-gruplama.json')
    const ilk = Object.keys(veri.sonuclar)[0]
    const olcutler = Object.keys(veri.sonuclar[ilk as keyof typeof veri.sonuclar].ozet)
    expect(olcutler.sort()).toEqual(['en_kucuk_kume', 'hakem_ari', 'kararlilik', 'siluet'])
    const html = oku('magaza-kumeleme/magaza-gruplama/demo/index.html')
    for (const etiket of ['Hakem uyumu, ARI', 'Kararlılık', 'En küçük küme', 'Siluet']) {
      expect(html, etiket).toContain(`<dt>${etiket}</dt>`)
    }
    for (const olcut of olcutler) {
      expect(html, olcut).not.toContain(`<dt>${olcut}</dt>`)
    }
  })

  it('mağaza gruplama senaryosu sözleşmeye uyar', async () => {
    const { default: veri } = await import('../src/data/senaryolar/magaza-gruplama.json')
    const beklenen = veri.parametreler.reduce(
      (carpim: number, p: { degerler: unknown[] }) => carpim * p.degerler.length,
      1,
    )
    expect(Object.keys(veri.sonuclar).length).toBe(beklenen)
  })

  it('beden ve koli demosunun ölçüt etiketleri var, değerler raporun basamağıyla', async () => {
    // Kartlar (ilk 4 hafta bulunabilirlik, beden kaybı payı, kırık set, brüt
    // kâr) Demo.astro'nun ETIKETLER sözlüğünden, basamak demoBicim.ts'ten
    // gelir; rapor bunları %96,5 ve 535.940.376 diye basar.
    const { default: veri } = await import('../src/data/senaryolar/beden-koli.json')
    const ilk = Object.keys(veri.sonuclar)[0]
    const olcutler = Object.keys(veri.sonuclar[ilk as keyof typeof veri.sonuclar].ozet)
    expect([...olcutler].sort()).toEqual([
      'beden_kayip_payi_ilk4',
      'brut_kar_tl',
      'bulunabilirlik_ilk4',
      'kirik_cift_pay_yuzde_ilk4',
    ])
    const html = oku('assortment/beden-koli/demo/index.html')
    for (const etiket of [
      'İlk 4 hafta bulunabilirlik (%)',
      'İlk 4 hafta beden kaybı payı (%)',
      'İlk 4 hafta kırık set (%)',
      'Brüt kâr (TL)',
    ]) {
      expect(html, etiket).toContain(`<dt>${etiket}</dt>`)
    }
    for (const olcut of olcutler) {
      expect(html, olcut).not.toContain(`<dt>${olcut}</dt>`)
    }
    const kart = kesit(html, 'data-anahtar="1|7"', '</dl>')
    for (const deger of ['96,5', '58,4', '2,2', '535.940.376']) {
      expect(kart, deger).toContain(`<dd>${deger}</dd>`)
    }
  })

  it('beden ve koli senaryosu sözleşmeye uyar', async () => {
    const { default: veri } = await import('../src/data/senaryolar/beden-koli.json')
    const beklenen = veri.parametreler.reduce(
      (carpim: number, p: { degerler: unknown[] }) => carpim * p.degerler.length,
      1,
    )
    expect(Object.keys(veri.sonuclar).length).toBe(beklenen)
  })

  it('indirim takvimi demosunun ölçüt etiketleri var ve ham anahtar sızmıyor', async () => {
    // Kartlar (katkı farkı, ölü stok, markdown TL, tam fiyat STR, sezon sonu
    // STR) Demo.astro'nun ETIKETLER sözlüğünden gelir; etiket eksikse
    // okuyucu 'olu_stok_bin' görür.
    const { default: veri } = await import('../src/data/senaryolar/indirim-takvimi.json')
    const ilk = Object.keys(veri.sonuclar)[0]
    const olcutler = Object.keys(veri.sonuclar[ilk as keyof typeof veri.sonuclar].ozet)
    expect([...olcutler].sort()).toEqual([
      'katki_farki_mtl',
      'markdown_mtl',
      'olu_stok_bin',
      'son_str',
      'tf_str',
    ])
    const html = oku('indirim/indirim-takvimi/demo/index.html')
    for (const etiket of [
      "Katkı farkı, Lumoda'ya göre (milyon TL)",
      'Ölü stok (bin adet)',
      'Markdown TL (milyon TL)',
      'Tam fiyat STR (%)',
      'Sezon sonu STR (%)',
    ]) {
      expect(html, etiket).toContain(`<dt>${etiket.replace("'", '&#39;')}</dt>`)
    }
    for (const olcut of olcutler) {
      expect(html, olcut).not.toContain(`<dt>${olcut}</dt>`)
    }
  })

  it('indirim takvimi demosunda para ve adet kartları bir ondalıkla basılır, eksi sıfır görünmez', () => {
    // Değerlerin kendisi TAM koşuyla değişir; sınanan biçim: virgülden sonra
    // tek basamak ve "-0,0" yok (katkı farkı Lumoda'nın kendi kartında sıfır).
    const html = oku('indirim/indirim-takvimi/demo/index.html')
    for (const etiket of ['Ölü stok (bin adet)', 'Markdown TL (milyon TL)', 'Tam fiyat STR (%)', 'Sezon sonu STR (%)']) {
      const degerler = html
        .split(`<dt>${etiket}</dt><dd>`)
        .slice(1)
        .map((parca) => parca.slice(0, parca.indexOf('</dd>')))
      expect(degerler.length, etiket).toBeGreaterThan(0)
      for (const deger of degerler) expect(deger, etiket).toMatch(/^-?\d{1,3}(\.\d{3})*,\d$/)
    }
    expect(html).not.toContain('<dd>-0,0</dd>')
  })

  it('indirim takvimi senaryosu sözleşmeye uyar', async () => {
    const { default: veri } = await import('../src/data/senaryolar/indirim-takvimi.json')
    const beklenen = veri.parametreler.reduce(
      (carpim: number, p: { degerler: unknown[] }) => carpim * p.degerler.length,
      1,
    )
    expect(Object.keys(veri.sonuclar).length).toBe(beklenen)
  })

  it('getiri senaryosu sözleşmeye uyar', async () => {
    const { default: veri } = await import('../src/data/senaryolar/transfer-getirisi.json')
    const beklenen = veri.parametreler.reduce(
      (carpim: number, p: { degerler: unknown[] }) => carpim * p.degerler.length,
      1,
    )
    expect(Object.keys(veri.sonuclar).length).toBe(beklenen)
  })
})

describe("dağıtım", () => {
  it("site haritası üretilir", () => {
    expect(existsSync(DIST + "sitemap-index.xml")).toBe(true)
  })

  it("robots.txt site haritasına işaret eder", () => {
    expect(oku("robots.txt")).toContain("Sitemap: https://perakendeanalitigi.com/sitemap-index.xml")
  })
})

describe('site geneli vaatler', () => {
  it('gezici bütün üretilmiş sayfaları bulur', () => {
    // Aşağıdaki site geneli testler boş bir listede sessizce geçerdi; bu
    // iddia onları vakumdan korur.
    const sayfalar = tumSayfalar()
    expect(sayfalar.length).toBeGreaterThanOrEqual(15)
    expect(sayfalar.map(({ yol }) => yol)).toContain('index.html')
    expect(sayfalar.map(({ yol }) => yol)).toContain(
      'transfer/blok-transfer/sonuclar/index.html',
    )
  })

  it('her sayfada tam bir sayaç görseli var', () => {
    // Ölçüm JavaScript'siz bu görselle yapılıyor; hangi sayfada yoksa o sayfa
    // ziyaret raporunda sıfır görünür, bu da okunmuyor sanılmasına yol açar.
    const suclular = tumSayfalar()
      .filter(({ html }) => (html.match(/<img[^>]*src="\/sayac\.gif"/g) ?? []).length !== 1)
      .map(({ yol }) => yol)
    expect(suclular).toEqual([])
  })

  it('hiçbir sayfada JavaScript yok', () => {
    // Tooltip, demo ve gezinme saf CSS ile çalışır; tek istisna JSON-LD.
    const suclular = tumSayfalar()
      .filter(({ html }) => SCRIPT_DESENI.test(html))
      .map(({ yol }) => yol)
    expect(suclular).toEqual([])
  })

  it('hiçbir sayfada tarih görünmez', () => {
    // Ana spec'in başarısızlık işareti iki biçimde çıkar: mutlak tarih ve
    // göreli ifade. Asıl işaret ikincisidir: "son yazı: 4 ay önce".
    const mutlak =
      /\d{1,2}\s+(Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık)/
    const goreli = /\d+\s+(gün|hafta|ay|yıl)\s+önce/
    const suclular = tumSayfalar()
      .filter(({ html }) => mutlak.test(html) || goreli.test(html))
      .map(({ yol }) => yol)
    expect(suclular).toEqual([])
  })

  it('Lumtify köprüsü her dizinin son yazısında tam bir kez geçer, başka hiçbir sayfada değil', () => {
    // Huni kuralı: köprü her dizinin SON yazısında durur, başka hiçbir yerde
    // değil. Dizi büyüyünce yeri de kayar; yeni dizi kendi köprüsünü getirir.
    //
    // BEKLENEN_KOPRU_SAYFALARI kasıtlı olarak tüketicidir (exhaustive): bu
    // listede olmayan bir sayfada köprü belirmesi tam da bu testin yakalamak
    // için var olduğu hatadır — bir kadro biyografisine, bir sözlük
    // maddesine, bir dizi özetine ya da paylaşılan bir layout parçasına
    // sızan bir <Lumtify /> ya da düz "lumtify-koprusu" metni. Yeni bir dizi
    // tamamlanıp kendi köprüsünü kazandığında bu listeye tek satır eklenir.
    const BEKLENEN_KOPRU_SAYFALARI = [
      'transfer/blok-transfer/basari-nasil-olculur/index.html',
      'replenishment/depodan-magazaya/basari-nasil-olculur/index.html',
      'rpt/tekrar-siparis/rpt-geldi/index.html',
      'is-zekasi/satis-kaybi/kaybin-sahibi/index.html',
      'allocation/ilk-sevkiyat/basari-nasil-olculur/index.html',
      'magaza-kumeleme/magaza-gruplama/basari-nasil-olculur/index.html',
      'assortment/beden-koli/basari-nasil-olculur/index.html',
      'indirim/indirim-takvimi/basari-nasil-olculur/index.html',
      'transfer/kiriklik-transferi/basari-nasil-olculur/index.html',
      'range-plan/yasam-egrisi/basari-nasil-olculur/index.html',
      'is-zekasi/algoritma-basari/hakem-yokken/index.html',
      'koleksiyon/sku-rasyonalizasyonu/basari-nasil-olculur/index.html',
      'depo-lojistik/rota-optimizasyonu/karari-kim-verir/index.html',
      'depo-lojistik/depo-toplama/kac-siparis-beklemeli/index.html',
      'depo-lojistik/depo-yerlesimi/hangisi-once/index.html',
      'depo-lojistik/iade-kolileme/once-araba-sonra-koli/index.html',
      'depo-lojistik/ag-tasarimi/bir-gun-kaca/index.html',
      'transfer/acma-kapama-transferi/basari-nasil-olculur/index.html',
      'crm/musteri-terk/basari-nasil-olculur/index.html',
      'tedarik/tedarikci-performansi/basari-nasil-olculur/index.html',
      'assortment/talep-tahmini/basari-nasil-olculur/index.html',
      'crm/urun-siralama/basari-nasil-olculur/index.html',
      'crm/yasam-boyu-deger/basari-nasil-olculur/index.html',
      'indirim/kampanya-plani/basari-nasil-olculur/index.html',
    ]

    const gecenler = tumSayfalar().filter(({ html }) => html.includes('lumtify-koprusu'))
    for (const { html } of gecenler) {
      expect(html.split('lumtify-koprusu').length - 1).toBe(1)
    }
    expect(gecenler.map(({ yol }) => yol).sort()).toEqual([...BEKLENEN_KOPRU_SAYFALARI].sort())
  })

  it('satış kaybı köprüsü kendi giriş paragrafını basar, kanonik cümle aynı kalır (R29)', () => {
    // Lumtify bileşeni dizi başına ilk paragraf alabilir; içerik verilmezse
    // varsayılan (blok-transfer) paragrafı basılır ve öbür dizilerin
    // sayfaları değişmez.
    const html = oku('is-zekasi/satis-kaybi/kaybin-sahibi/index.html')
    const kopru = html.slice(html.indexOf('lumtify-koprusu'), html.indexOf('</aside>', html.indexOf('lumtify-koprusu')))
    expect(kopru).toContain('ikameyi kalıcı kayıptan ayıracak bir hakem')
    expect(kopru).not.toContain('kargo tarifesi')
    expect(kopru).toContain('iş zekâsı ve optimizasyonla')
    expect(kopru).toContain('Let Us Make Trade Intelligent For You')
    expect(kopru).toContain('hangi kaybın hangi masaya ait olduğunu')
    expect(kopru).not.toContain('başabaş eşiğini')
    // İçerik vermeyen dizi varsayılan (blok-transfer) paragraflarını basar.
    const blok = oku('transfer/blok-transfer/basari-nasil-olculur/index.html')
    expect(blok).toContain('kargo tarifesi')
    expect(blok).toContain('başabaş eşiğini')
  })

  it('DM köprüsü kendi giriş ve kapanış paragrafını basar, kanonik cümle aynı kalır (R29)', () => {
    const html = oku('replenishment/depodan-magazaya/basari-nasil-olculur/index.html')
    const kopru = html.slice(html.indexOf('lumtify-koprusu'), html.indexOf('</aside>', html.indexOf('lumtify-koprusu')))
    expect(kopru).toContain('kaç adedinin kolide, kaç adedinin açıkta')
    expect(kopru).toContain('bulunabilirliği doğru ölçecek bir hakem yoktur')
    expect(kopru).toContain('binlerce mağaza–option çifti')
    expect(kopru).toContain('iş zekâsı ve optimizasyonla')
    expect(kopru).toContain('Let Us Make Trade Intelligent For You')
    expect(kopru).toContain('hangi bedenden kaç adet')
    expect(kopru).not.toContain('kargo tarifesi')
    expect(kopru).not.toContain('başabaş eşiğini')
  })

  it('RPT köprüsü kendi giriş ve kapanış paragrafını basar, kanonik cümle aynı kalır (R29)', () => {
    const html = oku('rpt/tekrar-siparis/rpt-geldi/index.html')
    const kopru = html.slice(html.indexOf('lumtify-koprusu'), html.indexOf('</aside>', html.indexOf('lumtify-koprusu')))
    expect(kopru).toContain('Gerçek bir zincirde o hakem yoktur')
    expect(kopru).toContain('pazarlıkla değişir')
    expect(kopru).toContain('haftalık rutinle')
    expect(kopru).toContain('iş zekâsı ve optimizasyonla')
    expect(kopru).toContain('Let Us Make Trade Intelligent For You')
    expect(kopru).toContain('ne kadar RPT verileceğini')
    expect(kopru).not.toContain('kargo tarifesi')
    expect(kopru).not.toContain('başabaş eşiğini')
  })

  it('İlk Sevkiyat köprüsü kendi giriş ve kapanış paragrafını basar, kanonik cümle aynı kalır', () => {
    const html = oku('allocation/ilk-sevkiyat/basari-nasil-olculur/index.html')
    const kopru = html.slice(html.indexOf('lumtify-koprusu'), html.indexOf('</aside>', html.indexOf('lumtify-koprusu')))
    expect(kopru).toContain('verisi dağınıktır')
    expect(kopru).toContain('başka bir hiyerarşide tutulur')
    expect(kopru).toContain('söyleyecek bir hakem yoktur')
    expect(kopru).toContain('her dalgada binlerce mağaza')
    expect(kopru).toContain('iş zekâsı ve optimizasyonla')
    expect(kopru).toContain('Let Us Make Trade Intelligent For You')
    expect(kopru).toContain('kaç paket gideceğini')
    expect(kopru).not.toContain('kargo tarifesi')
    expect(kopru).not.toContain('başabaş eşiğini')
  })

  it('Mağaza Gruplama köprüsü kendi giriş ve kapanış paragrafını basar, kanonik cümle aynı kalır', () => {
    const html = oku('magaza-kumeleme/magaza-gruplama/basari-nasil-olculur/index.html')
    const kopru = html.slice(html.indexOf('lumtify-koprusu'), html.indexOf('</aside>', html.indexOf('lumtify-koprusu')))
    expect(kopru).toContain('öznitelik kaydı dağınıktır')
    expect(kopru).toContain('söyleyecek bir hakem yoktur')
    expect(kopru).toContain('verilen kararların sonucunda görünür')
    expect(kopru).toContain('iş zekâsı ve optimizasyonla')
    expect(kopru).toContain('Let Us Make Trade Intelligent For You')
    expect(kopru).toContain('komşularının kümesine koyar')
    expect(kopru).toContain('planlanacağını sezgiyle değil, ölçümle söyler')
    expect(kopru).not.toContain('kargo tarifesi')
    expect(kopru).not.toContain('başabaş eşiğini')
  })

  it('Beden ve Koli köprüsü kendi giriş ve kapanış paragrafını basar, kanonik cümle aynı kalır', () => {
    const html = oku('assortment/beden-koli/basari-nasil-olculur/index.html')
    const kopru = html.slice(html.indexOf('lumtify-koprusu'), html.indexOf('</aside>', html.indexOf('lumtify-koprusu')))
    expect(kopru).toContain('stoksuz günün kaydı eksiktir')
    expect(kopru).toContain('pazarlıkla belirlenir')
    expect(kopru).toContain('söyleyecek bir hakem yoktur')
    expect(kopru).toContain('iş zekâsı ve optimizasyonla')
    expect(kopru).toContain('Let Us Make Trade Intelligent For You')
    expect(kopru).toContain('bugünkü kolinizle aynı malla')
    expect(kopru).toContain('bedelini ödemeye değdiğini sezgiyle değil, ölçümle söyler')
    expect(kopru).not.toContain('kargo tarifesi')
    expect(kopru).not.toContain('başabaş eşiğini')
  })

  it('İndirim Takvimi köprüsü kendi giriş ve kapanış paragrafını basar, kanonik cümle aynı kalır', () => {
    const html = oku('indirim/indirim-takvimi/basari-nasil-olculur/index.html')
    const kopru = html.slice(html.indexOf('lumtify-koprusu'), html.indexOf('</aside>', html.indexOf('lumtify-koprusu')))
    expect(kopru).toContain('müşterisi indirimi beklemiyor')
    expect(kopru).toContain('kampanya ile markdown aynı')
    expect(kopru).toContain('söyleyecek bir hakem yoktur')
    expect(kopru).toContain('her pazartesi yüzlerce option')
    expect(kopru).toContain('iş zekâsı ve optimizasyonla')
    expect(kopru).toContain('Let Us Make Trade Intelligent For You')
    expect(kopru).toContain('bugünkü indirim')
    expect(kopru).toContain('katkısına ne getireceğini sezgiyle değil, ölçümle söyler')
    expect(kopru).not.toContain('kargo tarifesi')
    expect(kopru).not.toContain('başabaş eşiğini')
  })

  it('Koleksiyonu Daraltmak köprüsü kendi giriş ve kapanış paragrafını basar, kanonik cümle aynı kalır', () => {
    const html = oku('koleksiyon/sku-rasyonalizasyonu/basari-nasil-olculur/index.html')
    const kopru = html.slice(html.indexOf('lumtify-koprusu'), html.indexOf('</aside>', html.indexOf('lumtify-koprusu')))
    expect(kopru).toContain('hiçbir kaydı kalmaz')
    expect(kopru).toContain('doğrulayacak bir hakem yoktur')
    expect(kopru).toContain('iş zekâsı ve optimizasyonla')
    expect(kopru).toContain('Let Us Make Trade Intelligent For You')
    expect(kopru).toContain('taşırsam ve')
    expect(kopru).toContain('option başına bir TL')
    expect(kopru).toContain('sezgiyle değil, ölçümle söyler')
    expect(kopru).not.toContain('kargo tarifesi')
    expect(kopru).not.toContain('başabaş eşiğini')
  })

  it('köprüde kalın cümle ile sonraki cümle arasında boşluk var', () => {
    for (const { yol, html } of tumSayfalar().filter(({ html }) => html.includes('lumtify-koprusu'))) {
      expect(html, yol).toContain('</strong> Adı da oradan geliyor')
    }
  })
})

describe('üst menü', () => {
  // Tasarım dokümanı §9. Menüdeki çapa olmadan derin bir yazı sayfasından
  // haritaya giden üst düzey bir yol yoktu. Çapa önce "Alanlar"dı; içerik
  // ağacı Lumtify haritasına oturunca "Harita" oldu.
  it('beş bağlantıyı da her sayfada basar', () => {
    for (const { yol, html } of tumSayfalar()) {
      expect(html, yol).toContain('<a href="/#harita">Harita</a>')
      expect(html, yol).toContain('href="/veri-seti/"')
      expect(html, yol).toContain('href="/sozluk/"')
      expect(html, yol).toContain('href="/kadro/"')
      expect(html, yol).toContain('href="https://github.com/lumtify-ai/perakendeanalitigi"')
    }
  })

  it('menüdeki tek dış bağlantı depo, ve güvenli açılıyor', () => {
    // Menünün diğer dördü site içi. Dış bağlantı yeni sekmede açılıyorsa
    // rel="noopener" şart; ayrıca menüde başka dış bağlantı BİRİKMEMELİ —
    // huni kuralı: kanıt öne, çağrı sona (Lumtify yalnız altbilgide ve
    // dizinin son yazısındaki köprüde).
    const html = oku('sozluk/index.html')
    const menu = html.slice(html.indexOf('<nav'), html.indexOf('</nav>'))
    const disBaglantilar = menu.match(/href="https?:\/\/[^"]+"/g) ?? []
    expect(disBaglantilar).toEqual(['href="https://github.com/lumtify-ai/perakendeanalitigi"'])
    expect(menu).toContain('rel="noopener"')
  })

  it('Harita bağlantısının hedefi ana sayfada gerçekten var', () => {
    expect(oku('index.html')).toContain('id="harita"')
  })
})

describe('yayın durumu', () => {
  // Tasarım dokümanı §3'ün taslak mekanizması: hazırlanıyor yazı, aktif
  // olmayan aşamanın sayfası ve bütün yazıları hazırlanıyor olan dizinin
  // kapağı ile demosu üretilir ama noindex basar ve site haritasına girmez.
  // Mekanizmanın kendisi tests/yayinDurumu.test.ts'te sentetik ağaç üzerinde
  // sınanıyor; burada beklenen küme içerikten türetilip build çıktısıyla
  // karşılaştırılıyor (tests/yardimci/icerikDurumu.ts).
  it('noindex tam olarak içerikten türeyen taslak sayfalarda basılır', () => {
    const basanlar = tumSayfalar()
      .filter(({ html }) => html.includes(NOINDEX))
      .map(({ yol }) => '/' + yol.replace(/index\.html$/, ''))
      .sort()
    expect(basanlar).toEqual(noindexBeklenen())
    // Meta etiketin dışında "noindex" geçen sayfa da olmamalı (ör. yanlış
    // biçimde basılmış bir etiket); desen ayrışırsa yukarısı boşa geçerdi.
    const ciplak = tumSayfalar()
      .filter(({ html }) => html.includes('noindex') && !html.includes(NOINDEX))
      .map(({ yol }) => yol)
    expect(ciplak).toEqual([])
  })

  it('site haritası noindex olmayan her sayfayı ilan eder, noindex olanı etmez', () => {
    // Önceki hâli /^tr\/…/ desenine bakıyordu; önek kalktığından beri hiçbir
    // sayfayla eşleşmiyor ve boşa geçiyordu.
    const haritaXml = oku('sitemap-0.xml')
    const dislanan = new Set(noindexBeklenen())
    const adresler = tumSayfalar()
      .map(({ yol }) => yol)
      .filter((yol) => yol.endsWith('index.html'))
      .map((yol) => '/' + yol.replace(/index\.html$/, ''))
    expect(adresler.length).toBeGreaterThanOrEqual(15)
    const eksik = adresler.filter((a) => !dislanan.has(a) && !haritaXml.includes(`<loc>${SITE}${a}</loc>`))
    const fazla = adresler.filter((a) => dislanan.has(a) && haritaXml.includes(`<loc>${SITE}${a}</loc>`))
    expect(eksik).toEqual([])
    expect(fazla).toEqual([])
  })

  it('yayına açık sayfalar noindex basmaz', () => {
    for (const yol of [
      'index.html',
      'sozluk/index.html',
      'transfer/index.html',
      'temeller/urun-hiyerarsisi/index.html',
      'transfer/blok-transfer/magazanin-sorunu/index.html',
      'transfer/blok-transfer/karar-nasil-verilir/index.html',
      'transfer/blok-transfer/matematiksel-model/index.html',
      'transfer/blok-transfer/sql-ve-greedy/index.html',
      'transfer/blok-transfer/mip-ve-pulp/index.html',
    ]) {
      expect(oku(yol), yol).not.toContain('noindex')
    }
  })

  it('site haritası yayına açık adresleri ilan etmeye devam eder', () => {
    const harita = oku('sitemap-0.xml')
    expect(harita).toContain('/transfer/blok-transfer/')
    expect(harita).toContain('/sozluk/')
    expect(harita).toContain('/veri-seti/')
    expect(harita).toContain('/temeller/urun-hiyerarsisi/')
    expect(harita).toContain('/transfer/blok-transfer/magazanin-sorunu/')
    expect(harita).toContain('/transfer/blok-transfer/karar-nasil-verilir/')
    expect(harita).toContain('/transfer/blok-transfer/matematiksel-model/')
    expect(harita).toContain('/transfer/blok-transfer/sql-ve-greedy/')
    expect(harita).toContain('/transfer/blok-transfer/mip-ve-pulp/')
  })

  it('sonuç yazısının sayfası üretilir', () => {
    // Dizi kapağı ona bağlanıyor; kırık bağlantı bırakılmaz.
    expect(existsSync(DIST + 'transfer/blok-transfer/sonuclar/index.html')).toBe(true)
  })
})

describe('gömülü demo', () => {
  // Tasarım dokümanı §5: terim, kadro ve demo aynı deseni kullanır —
  // tek kaynak, ikinci gösterim. Demo bu deseni tamamlar.
  it('demo sonuclar yazısına gömülüdür', () => {
    const html = oku('transfer/blok-transfer/sonuclar/index.html')
    expect(html).toContain('data-anahtar="6|0|greedy"')
    expect(html).toContain('data-anahtar="26|14|mip"')
  })

  it('gömülü demonun style bloğu article bağlamında derlenir', () => {
    const html = oku('transfer/blok-transfer/sonuclar/index.html')
    const baslangic = html.indexOf('<article')
    const bitis = html.indexOf('</article>')
    expect(baslangic).toBeGreaterThan(-1)
    const govde = html.slice(baslangic, bitis)
    expect(govde).toContain('<style')
    expect(govde).toContain(':has(')
    expect(govde).toContain('demo-sonuclar')
  })

  it('yedinci yazı üretiliyor ve getiri demosunu taşıyor', () => {
    const html = oku('transfer/blok-transfer/basari-nasil-olculur/index.html')
    // İki başabaş ölçütü ayrı ayrı görünmeli: fark yönetsel kural, ihtimal
    // ise seçilen vericinin üstüne binen mutlak baraj. Etiketleri karışırsa
    // yazının tablosu kadranla çelişir.
    expect(html).toContain('Başabaş fark (puan)')
    expect(html).toContain('Başabaş alıcı ihtimali (%)')
    expect(html).toContain('Alıcı mağazada satma ihtimali')
    expect(html).not.toMatch(/<script(?![^>]*type="application\/ld\+json")/)
  })

  it('gömülü demo da JavaScript getirmez', () => {
    const html = oku('transfer/blok-transfer/sonuclar/index.html')
    expect(html).not.toMatch(SCRIPT_DESENI)
  })
})

describe('KaTeX', () => {
  it('satır içi ve blok matematik build sırasında derlenir', () => {
    const html = oku('transfer/blok-transfer/matematiksel-model/index.html')
    expect(html).toContain('class="katex"')
    expect(html).toContain('katex-display')
    // MathML gövdesi HTML'in içinde durur; tarayıcı JS'i gerekmez
    expect(html).toContain('katex-mathml')
  })
})

describe('schema.org kapsamı', () => {
  it('teknik yazı da TechArticle işaretlenir', () => {
    // Daha önce yalnızca sonuc yazısı üzerinden test ediliyordu; eşlemenin
    // iki kolu da kilitlensin.
    expect(oku('transfer/blok-transfer/matematiksel-model/index.html')).toContain(
      '"@type":"TechArticle"',
    )
  })

  it('anlatıcı yazı Article işaretlenir', () => {
    expect(oku('temeller/urun-hiyerarsisi/index.html')).toContain('"@type":"Article"')
  })

  it('tekil sayfalarda da BreadcrumbList var', () => {
    // Tasarım dokümanı §11 "her sayfa" diyor. Ana sayfa hariç: orada kırıntı
    // yolu anlamsızdır.
    for (const yol of ['sozluk/index.html', 'kadro/index.html', 'veri-seti/index.html']) {
      expect(oku(yol), yol).toContain('BreadcrumbList')
    }
  })

  it('JSON-LD adresleri yapılandırmadaki origin ile üretilir', () => {
    // Alan adı hâlâ açık bir soru; elle yazılan origin değişince üç JSON-LD
    // sessizce yanlış URL basardı.
    const html = oku('transfer/blok-transfer/index.html')
    expect(html).toContain('"item":"https://perakendeanalitigi.com/transfer/"')
    expect(html).toContain('"url":"https://perakendeanalitigi.com/transfer/blok-transfer/')
  })
})

describe('tekil alan yazısı', () => {
  it('dizi gezinmesi taşımaz', () => {
    // Tekil alan yazısı bir algoritmaya ait değildir; önceki/sonraki yoktur.
    const html = oku('temeller/urun-hiyerarsisi/index.html')
    expect(html).not.toContain('dizi-gezinme')
    expect(html).not.toContain('rel="prev"')
    expect(html).not.toContain('rel="next"')
  })

  it('kırıntı yolu iki basamaklıdır', () => {
    const html = oku('temeller/urun-hiyerarsisi/index.html')
    expect(html).toContain('href="/temeller/"')
    expect(html).toContain('"position":2')
    expect(html).not.toContain('"position":3')
  })
})

describe('adresler', () => {
  it('yayındaki on dört yazının adresi değişmez', () => {
    // İçerik ağacı Lumtify haritasına göre yeniden düzenlendi (2026-09-26);
    // transfer, replenishment ve temeller zaten aşama slug'ında duruyordu ve
    // yerinden kıpırdamamalı. Dışarıda paylaşılmış bağlantıların hepsi bu
    // listeye bağlı; biri kayarsa yönlendirmesiz 404 olur.
    const YAYINDAKILER = [
      ...[
        'magazanin-sorunu',
        'karar-nasil-verilir',
        'matematiksel-model',
        'sql-ve-greedy',
        'mip-ve-pulp',
        'sonuclar',
        'basari-nasil-olculur',
      ].map((y) => `transfer/blok-transfer/${y}`),
      ...[
        'sabahki-toplama-emri',
        'karar-nasil-verilir',
        'koli-mi-acik-mi',
        'kural-tabanli-yontem',
        'tahminle-yontem',
        'basari-nasil-olculur',
      ].map((y) => `replenishment/depodan-magazaya/${y}`),
      'temeller/urun-hiyerarsisi',
    ]
    expect(YAYINDAKILER).toHaveLength(14)
    const eksikler = YAYINDAKILER.filter((yol) => !existsSync(DIST + yol + '/index.html'))
    expect(eksikler).toEqual([])
  })

  it('RPT yeni adresinde', () => {
    // RPT dizisi eski "planlama" alanından haritadaki kendi aşamasına taşındı.
    const RPT_YAZILARI = [
      'ucuncu-pazartesi',
      'rpt-karari-nasil-verilir',
      'ne-kadar-daha-satardi',
      'hangi-urun-rpt-adayi',
      'ne-kadar-ne-zaman',
      'rpt-geldi',
    ]
    const eksikler = RPT_YAZILARI.filter(
      (y) => !existsSync(DIST + `rpt/tekrar-siparis/${y}/index.html`),
    )
    expect(eksikler).toEqual([])
    expect(existsSync(DIST + 'planlama')).toBe(false)
  })

  it('eski RPT adresleri kalıcı olarak taşınır', () => {
    // Canlıda (2026-09-26) sıra doğru olduğu hâlde `/planlama/*` joker satırı
    // özel satırlardan önce uygulandı: bütün RPT yazıları ve çıplak
    // /planlama/rpt bile /rpt/ aşama sayfasına düştü. Bu yüzden genel joker
    // kaldırıldı; /planlama ve /planlama/ tam adres satırlarıyla taşınır ve
    // /planlama altında tek joker RPT dizisininkidir.
    const yonlendirmeler = oku('_redirects')
    const desenler = [
      /^\/planlama\/rpt\/\*\s+\/rpt\/tekrar-siparis\/:splat\s+301$/m,
      /^\/planlama\/rpt\s+\/rpt\/tekrar-siparis\/\s+301$/m,
      /^\/planlama\/\s+\/rpt\/\s+301$/m,
      /^\/planlama\s+\/rpt\/\s+301$/m,
    ]
    for (const desen of desenler) expect(yonlendirmeler).toMatch(desen)
    const planlamaJokerleri = yonlendirmeler
      .split('\n')
      .filter((satir) => /^\/planlama\/[^\s]*\*/.test(satir))
    expect(planlamaJokerleri).toHaveLength(1)
    expect(planlamaJokerleri[0]).toMatch(/^\/planlama\/rpt\/\*/)
  })
})

/** Bir sayfanın bağladığı bütün stylesheet dosyalarının birleşik içeriği. */
function baglıCss(html: string): string {
  return [...html.matchAll(/<link rel="stylesheet" href="\/([^"]+)"/g)]
    .map(([, dosya]) => oku(dosya))
    .join('')
}

describe('sayfa iskeleti', () => {
  it('body genişlik sınırı taşımaz', () => {
    const css = baglıCss(oku('index.html'))
    expect(css).not.toMatch(/body\s*\{[^}]*max-width/)
    expect(css).not.toMatch(/body\{[^}]*max-width/)
  })

  it('harita sayfaları geniş çerçevede', () => {
    for (const yol of ['index.html', 'sezon-ici/index.html', 'rpt/index.html']) {
      expect(oku(yol), yol).toContain('<main class="duzen-harita"')
    }
    // Yazı sayfası kendi çerçevesinde: 72rem içinde yan menüler ve 40rem
    // okuma sütunu (spec §6; Temel.astro · duzen="yazi").
    expect(oku('transfer/blok-transfer/sonuclar/index.html')).toContain(
      '<main class="duzen-yazi"',
    )
    expect(oku('sozluk/index.html')).toContain('<main class="duzen-okuma"')
  })

  it("ölçüler CSS'te", () => {
    const css = baglıCss(oku('index.html'))
    expect(css).toContain('72rem')
    expect(css).toContain('40rem')
  })

  it('tablo ve kod kendi içinde kayar', () => {
    const css = baglıCss(oku('index.html'))
    const tabloKayar = /table\s*\{[^}]*overflow-x:\s*auto/.test(css)
    const kodKayar = /pre\s*\{[^}]*overflow-x:\s*auto/.test(css)
    expect(tabloKayar).toBe(true)
    expect(kodKayar).toBe(true)
  })

  it('ölü sınıf yok, sr-only tek tanımlı', () => {
    // .yatay-kaydir hiçbir işaretlemede kullanılmıyordu. .sr-only'yi
    // Tailwind zaten üretiyor (sınıf .astro dosyalarında geçtiği için);
    // elle yazılmış ikinci bir tanım ikisinden hangisinin kazandığını
    // kaynak sırasına bırakırdı.
    const css = baglıCss(oku('index.html'))
    expect(css).not.toContain('.yatay-kaydir')
    expect((css.match(/\.sr-only\{/g) ?? []).length).toBe(1)
  })
})

const BOS_ETIKETLER = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'])

/**
 * `<main>` içindeki her açılış etiketi: adı, kendi sınıfları ve atalarının
 * sınıfları. Küçük bir yığın yürüyücüsü — tam bir HTML ayrıştırıcısı değil,
 * ama Astro'nun ürettiği düzgün işaretleme için yeterli.
 */
function mainEtiketleri(html: string): { ad: string; siniflar: string[]; atalar: string[] }[] {
  const bas = html.indexOf('<main')
  const govde = html.slice(bas, html.indexOf('</main>', bas)).replace(/<!--[\s\S]*?-->/g, '')
  const yigin: { ad: string; siniflar: string[] }[] = []
  const sonuc: { ad: string; siniflar: string[]; atalar: string[] }[] = []
  for (const [etiket, kapanis, hamAd] of govde.matchAll(/<(\/?)([a-zA-Z][\w-]*)\b[^>]*>/g)) {
    const ad = hamAd.toLowerCase()
    if (kapanis) {
      const yer = yigin.map((e) => e.ad).lastIndexOf(ad)
      if (yer > -1) yigin.length = yer
      continue
    }
    const siniflar = etiket.match(/class="([^"]*)"/)?.[1].split(/\s+/).filter(Boolean) ?? []
    sonuc.push({ ad, siniflar, atalar: yigin.flatMap((e) => e.siniflar) })
    if (!BOS_ETIKETLER.has(ad) && !etiket.endsWith('/>')) yigin.push({ ad, siniflar })
  }
  return sonuc
}

describe('okuma ölçüsü', () => {
  // Harita düzeni (72rem) yalnızca süreç hattına ve dizi kartlarına geniş
  // çerçeve verir; düz yazının satırı her sayfada 40rem'de kalır (spec §2).
  // Ölçü paylaşılan .olcu sınıfıyla kurulur. Geniş kalmasına izin verilen
  // bloklar: süreç hattı, dizi kartları, kırıntı yolu ve ekran okuyucu
  // başlıkları (görünmez).
  const DUZ_YAZI = new Set(['p', 'ul', 'ol', 'dl', 'h1', 'h2', 'h3', 'h4', 'blockquote', 'table', 'pre'])
  const GENIS_SERBEST = ['surec-hatti', 'dizi-kartlari', 'kirinti', 'sr-only']

  it("CSS'te .olcu 40rem", () => {
    expect(baglıCss(oku('index.html'))).toMatch(/\.olcu\{[^}]*max-width:40rem/)
  })

  it('harita düzenindeki her düz yazı bloğu ölçünün içinde', () => {
    for (const yol of ['index.html', 'rpt/index.html', 'temeller/index.html', ...FAZ_SAYFALARI]) {
      const etiketler = mainEtiketleri(oku(yol))
      const bloklar = etiketler.filter((e) => DUZ_YAZI.has(e.ad))
      expect(bloklar.length, yol).toBeGreaterThan(3)
      for (const blok of bloklar) {
        const hepsi = [...blok.siniflar, ...blok.atalar]
        if (GENIS_SERBEST.some((s) => hepsi.includes(s))) continue
        expect(hepsi, `${yol} <${blok.ad} class="${blok.siniflar.join(' ')}">`).toContain('olcu')
      }
    }
  })

  it('geniş bloklar ölçünün dışında', () => {
    const genisler = [
      ['index.html', 'surec-hatti'],
      ['rpt/index.html', 'dizi-kartlari'],
    ] as const
    for (const [yol, sinif] of genisler) {
      const blok = mainEtiketleri(oku(yol)).find((e) => e.siniflar.includes(sinif))
      expect(blok, yol).toBeDefined()
      expect(blok!.atalar, yol).not.toContain('olcu')
    }
  })
})

/**
 * Bir sınıf belirtecini taşıyan öğe sayısı. Ham metinde saymak yanlış olur:
 * Astro bileşen CSS'ini sayfaya gömebilir ve aynı sınıf adı orada da geçer.
 * Yalnızca işaretlemedeki class="..." değerlerine bakılır.
 */
function sinifSay(html: string, uyar: (belirtec: string) => boolean): number {
  let sayi = 0
  for (const [, deger] of html.matchAll(/class="([^"]*)"/g)) {
    if (deger.split(/\s+/).some(uyar)) sayi++
  }
  return sayi
}

/**
 * Faz haritasındaki her aşamanın işaretlemesi, sırayla. Aşama <li>'leri iç
 * içe değil; bir aşama bir sonrakinin başladığı yerde (ya da listenin
 * kapanışında) biter. Liste içinde başka <ol> yok, ilk </ol> haritanın sonu.
 */
function asamaBloklari(html: string): string[] {
  const bas = html.indexOf('<ol class="faz-haritasi">')
  if (bas === -1) return []
  const govde = html.slice(bas, html.indexOf('</ol>', bas))
  return govde
    .split('<li class="asama ')
    .slice(1)
    .map((parca) => '<li class="asama ' + parca)
}

const FAZ_SAYFALARI = [
  'sezon-oncesi/index.html',
  'sezon-ici/index.html',
  'diger-surecler/index.html',
]

describe('harita', () => {
  it('faz sayfaları üretilir', () => {
    for (const yol of FAZ_SAYFALARI) expect(existsSync(DIST + yol), yol).toBe(true)
    // Spec §0.1 madde 8: her faz sayfası haritadaki aşamalarının hepsini
    // basar. Sayılar HARITA'dan türer; harita.ts değişince test elle
    // güncellenmez.
    expect(HARITA.map((faz) => `${faz.slug}/index.html`)).toEqual(FAZ_SAYFALARI)
    for (const faz of HARITA) {
      expect(sinifSay(oku(`${faz.slug}/index.html`), (b) => b === 'asama'), faz.slug).toBe(
        faz.asamalar.length,
      )
    }
  })

  it('haritanın bütün algoritmaları görünür', () => {
    // Spec §0.1 madde 10: her faz sayfası kendi algoritmalarının hepsini
    // basar (bugün 10 / 9 / 15). Beklenen sayı HARITA'dan türer.
    const algoritmaMi = (b: string) => b.startsWith('algoritma--')
    for (const faz of HARITA) {
      const beklenen = faz.asamalar.reduce((t, a) => t + a.algoritmalar.length, 0)
      expect(sinifSay(oku(`${faz.slug}/index.html`), algoritmaMi), faz.slug).toBe(beklenen)
    }
  })

  it('aktif algoritmalar diziye bağlanır', () => {
    // Beklenen küme içerikten türer (tests/yardimci/icerikDurumu.ts): yeni
    // bir dizi yayına girince test kendiliğinden yeni sayıyı bekler.
    const aktifler = aktifAlgoritmalar()
    expect(aktifler.size).toBeGreaterThan(0)
    const aktifMi = (b: string) => b === 'algoritma--aktif'
    for (const faz of HARITA) {
      const beklenen = [...aktifler].filter((id) => algoritmaBul(id)?.faz.slug === faz.slug)
      expect(sinifSay(oku(`${faz.slug}/index.html`), aktifMi), faz.slug).toBe(beklenen.length)
    }
    for (const dizi of diziler().filter((d) => d.yayinda)) {
      const faz = asamaBul(dizi.alan)!.faz.slug
      expect(oku(`${faz}/index.html`), dizi.adres).toContain(`href="${dizi.adres}"`)
    }
  })

  it('durum ekran okuyucuya da metinle iletilir: her algoritma satırı yazıldı/yazılmadı taşır', () => {
    // Spec §8: durum yalnızca renk ve şekille değil, metinle de verilir.
    // DurumNoktasi'nin ● / ○ işareti aria-hidden; yanındaki algoritma-adi
    // yalnızca adı taşıyor, durumu değil — bu yüzden görünmez ama okunur
    // bir sr-only metin (.sr-only) eklenir. Beklenen sayı sınıf sayısından
    // türer (sinifSay), elle yazılmaz.
    const aktifMi = (b: string) => b === 'algoritma--aktif'
    const solukMi = (b: string) => b === 'algoritma--soluk'
    for (const yol of FAZ_SAYFALARI) {
      const html = oku(yol)
      const aktifBeklenen = sinifSay(html, aktifMi)
      const solukBeklenen = sinifSay(html, solukMi)

      const aktifSatirlar = [
        ...html.matchAll(/<li class="algoritma algoritma--aktif">([\s\S]*?)<\/li>/g),
      ]
      // Soluk algoritma iki biçimde basılır: aktif aşamanın listesinde bir
      // <li>, soluk aşamanın tek satırında bir <span> (spec §4).
      const solukSatirlar = [
        ...html.matchAll(/<li class="algoritma algoritma--soluk">([\s\S]*?)<\/li>/g),
        ...html.matchAll(
          /<span class="algoritma algoritma--soluk">([^<]*<span class="sr-only">[^<]*<\/span>)<\/span>/g,
        ),
      ]
      expect(aktifSatirlar.length, yol).toBe(aktifBeklenen)
      expect(solukSatirlar.length, yol).toBe(solukBeklenen)

      // Okuma sırası "ad, durum": sr-only metin algoritmanın adından sonra
      // gelir — soluk aşamanın tek satırıyla aynı sıra ("RPT … yazıldı").
      for (const [, govde] of aktifSatirlar) {
        expect(govde, yol).toContain('<span class="sr-only">yazıldı</span>')
        expect(govde.indexOf('class="algoritma-adi"'), yol).toBeGreaterThan(-1)
        expect(govde.indexOf('class="sr-only"'), yol).toBeGreaterThan(govde.indexOf('class="algoritma-adi"'))
      }
      for (const [, govde] of solukSatirlar) {
        expect(govde, yol).toContain('<span class="sr-only">yazılmadı</span>')
        const ad = govde.indexOf('class="algoritma-adi"')
        if (ad > -1) expect(govde.indexOf('class="sr-only"'), yol).toBeGreaterThan(ad)
      }
    }
  })

  it('aşama sayfasındaki algoritma listesi madde işareti basmaz', () => {
    // Satırın kendi noktası (● / ○) var; `main ul`'un disc işareti de
    // kalırsa "• ●" çift işaret çıkar. Sıfırlama kuralı faz haritasına
    // kapsamlanmamalı: AlgoritmaSatiri listesi nerede basılırsa geçerli.
    const html = oku('rpt/index.html')
    expect(html).toContain('<ul class="algoritmalar">')
    const css = baglıCss(html)
    // Seçici `.algoritmalar` ile başlar (önünde `{`, `}` ya da `,`): önüne
    // bir ata sınıfı (`.faz-haritasi `) eklenmiş kural aşama sayfasını
    // kapsamaz.
    expect(css).toMatch(/(?:^|[{},])\.algoritmalar\{[^}]*list-style(-type)?:none/)
    expect(css).toMatch(/(?:^|[{},])\.algoritmalar>\.algoritma\{[^}]*text-indent:-1\.1rem/)
  })

  it('faz sayfası ilerlemeyi söyler', () => {
    // Spec §4: "3 / 9 algoritma yazıldı". Aktif sayı içerikten türer.
    const aktifler = aktifAlgoritmalar()
    for (const faz of HARITA) {
      const algoritmalar = faz.asamalar.flatMap((a) => a.algoritmalar)
      const aktif = algoritmalar.filter((a) => aktifler.has(a.id)).length
      expect(oku(`${faz.slug}/index.html`), faz.slug).toContain(
        `${aktif} / ${algoritmalar.length} algoritma yazıldı`,
      )
    }
  })

  it('her aşama satırı aktif/toplam taşır', () => {
    const aktifler = aktifAlgoritmalar()
    for (const faz of HARITA) {
      const bloklar = asamaBloklari(oku(`${faz.slug}/index.html`))
      expect(bloklar.length, faz.slug).toBe(faz.asamalar.length)
      faz.asamalar.forEach((asama, i) => {
        const aktif = asama.algoritmalar.filter((a) => aktifler.has(a.id)).length
        expect(bloklar[i], asama.slug).toContain(
          `<span class="asama-ilerleme">${aktif} / ${asama.algoritmalar.length}</span>`,
        )
      })
    }
  })

  it('soluk aşama tek blok, algoritmaları bağlantısız ve tek satırda', () => {
    let solukSayisi = 0
    for (const yol of FAZ_SAYFALARI) {
      for (const blok of asamaBloklari(oku(yol))) {
        if (!blok.startsWith('<li class="asama asama--soluk"')) continue
        solukSayisi++
        expect(blok, yol).not.toContain('<a')
        expect(blok, yol).not.toContain('<ul')
        const satirlar = [...blok.matchAll(/<p class="soluk-algoritmalar">([\s\S]*?)<\/p>/g)]
        expect(satirlar.length, yol).toBe(1)
        const [, satir] = satirlar[0]
        const adet = sinifSay(satir, (b) => b === 'algoritma--soluk')
        expect(adet, yol).toBeGreaterThan(0)
        // n algoritma arasında n-1 ayraç.
        expect((satir.match(/·/g) ?? []).length, yol).toBe(adet - 1)
      }
    }
    expect(solukSayisi).toBeGreaterThan(0)
  })

  it('aktif aşama algoritmaları liste halinde', () => {
    let aktifSayisi = 0
    for (const yol of FAZ_SAYFALARI) {
      for (const blok of asamaBloklari(oku(yol))) {
        if (!blok.startsWith('<li class="asama asama--aktif"')) continue
        aktifSayisi++
        expect(blok, yol).toContain('<ul')
        const maddeler = [...blok.matchAll(/<li class="algoritma[^"]*">([\s\S]*?)<\/li>/g)]
        expect(maddeler.length, yol).toBeGreaterThan(0)
        for (const [, govde] of maddeler) expect(govde, yol).toContain('durum-noktasi')
      }
    }
    expect(aktifSayisi).toBeGreaterThan(0)
  })

  it('dizi etiketi yazı sayısını taşır, algoritma adı bağlantısız kalır', () => {
    // Haritada tıklanan tek öğe dizi etiketidir, algoritma adı değil
    // (spec §0.1 madde 5). Etiketin adı ve sayısı içerikten türer: dizinin
    // başlığı ve yayındaki yazı sayısı.
    const html = oku('sezon-ici/index.html')
    expect(html).toContain('class="dizi-etiketi"')
    const blok = diziler().find((d) => d.adres === '/transfer/blok-transfer/')!
    const sayi = yayindakiYaziSayisi('transfer', 'blok-transfer')
    expect(sayi).toBeGreaterThan(0)
    expect(html).toContain(`class="dizi-etiketi" href="${blok.adres}">${blok.baslik} · ${sayi} yazı<`)

    // Her aktif algoritma satırının içinde yalnızca dizi-etiketi sınıflı <a>
    // olabilir; algoritma adının kendisi bir bağlantı değildir.
    const satirlar = [...html.matchAll(/<li class="algoritma algoritma--aktif">([\s\S]*?)<\/li>/g)]
    expect(satirlar.length).toBeGreaterThan(0)
    for (const [, govde] of satirlar) {
      const baglantilar = [...govde.matchAll(/<a[^>]*>/g)]
      expect(baglantilar.length).toBeGreaterThan(0)
      for (const [baglanti] of baglantilar) {
        expect(baglanti).toContain('class="dizi-etiketi"')
      }
      expect(govde).not.toMatch(/<span class="algoritma-adi"><a/)
    }
  })

  it('hiçbir sayfada değinme izi yok', () => {
    // Değinme kavramı kalktı (spec §0.1 madde 7): okur "X dizisinde
    // değinildi" notlarıyla karşılaşmamalı. Algoritma ya aktif ya soluktur.
    const suclular = tumSayfalar()
      .filter(({ html }) => html.includes('deginme-notu') || /değinildi/i.test(html))
      .map(({ yol }) => yol)
    expect(suclular).toEqual([])
  })

  it('soluk aşamaya bağlantı yok ve sayfası üretilmez', () => {
    // Onaylanmış sapma: alan dosyası olan ama aktif olmayan aşamanın sayfası
    // yine üretilir (taslak dizinin kırıntı yolu ona bağlanır), yalnızca
    // noindex basar ve site haritasına girmez. Her aşamanın durumu içerikten
    // türer; slug listesi elle tutulmaz.
    const haritaXml = oku('sitemap-0.xml')
    const haritaSayfalari = [...FAZ_SAYFALARI, 'index.html']
    const asamaAktifMi = (b: string) => b === 'asama--aktif'
    for (const asama of asamalar()) {
      const adres = `/${asama.slug}/`
      if (!asama.alanVar) {
        expect(existsSync(DIST + asama.slug), `${asama.slug}: alan dosyası yok`).toBe(false)
      } else if (!asama.aktif) {
        expect(existsSync(DIST + asama.slug + '/index.html'), asama.slug).toBe(true)
        expect(oku(asama.slug + '/index.html'), asama.slug).toContain(NOINDEX)
        expect(haritaXml, asama.slug).not.toContain(`<loc>${SITE}${adres}</loc>`)
      }
      if (asama.aktif) {
        expect(oku(`${asama.faz}/index.html`), asama.slug).toContain(`href="${adres}"`)
      } else {
        for (const yol of haritaSayfalari) {
          expect(oku(yol), `${yol} → ${asama.slug}`).not.toContain(`href="${adres}"`)
        }
      }
    }
    for (const faz of HARITA) {
      const beklenen = asamalar().filter((a) => a.faz === faz.slug && a.aktif).length
      expect(sinifSay(oku(`${faz.slug}/index.html`), asamaAktifMi), faz.slug).toBe(beklenen)
    }
  })

  it('aşama listesi tarayıcı numarası basmaz, yalnızca haritanın numarası görünür', () => {
    // "1. 07 Allocation" hatası: <ol> kendi numarasını, bileşen haritanın
    // numarasını basıyordu. Numarayı kapatan kural paylaşılan stil
    // dosyasında; sayfanın bağladığı CSS'te gerçekten var mı diye bakılır.
    for (const yol of FAZ_SAYFALARI) {
      const html = oku(yol)
      expect(html, yol).toContain('<ol class="faz-haritasi">')
      const stiller = [...html.matchAll(/<link rel="stylesheet" href="\/([^"]+)"/g)]
        .map(([, dosya]) => oku(dosya))
        .join('')
      expect(stiller, yol).toMatch(/\.faz-haritasi\{[^}]*list-style(-type)?:none/)
    }
    // Her fazın ilk aşaması haritanın kendi numarasıyla (07, 12 gibi), iki
    // haneli; numara HARITA'dan türer.
    for (const faz of HARITA) {
      const no = String(faz.asamalar[0].no).padStart(2, '0')
      expect(oku(`${faz.slug}/index.html`), faz.slug).toContain(`<span class="asama-no">${no}</span>`)
    }
  })

  it('ana sayfa üç fazı ve Temeller rafını gösterir', () => {
    const html = oku('index.html')
    expect(html).toContain('href="/sezon-oncesi/"')
    expect(html).toContain('href="/sezon-ici/"')
    expect(html).toContain('href="/diger-surecler/"')
    expect(html).toContain('href="/temeller/"')
    expect(html).toContain('id="harita"')
  })

  it('ana sayfada süreç hattı ve Temeller rafı sırayla', () => {
    // Spec §3: tanım, süreç hattı (faz kartları segment başlığı olarak
    // içinde), Temeller rafı. Menünün "Harita" çapası (id="harita") hattın
    // bölümünde durur.
    const html = oku('index.html')
    const bolum = html.indexOf('id="harita"')
    const hat = html.indexOf('<ol class="surec-hatti"')
    const raf = html.indexOf('class="temeller-rafi')
    const sira = [bolum, hat, raf]
    expect(sira.every((y) => y > -1), sira.join(',')).toBe(true)
    expect([...sira].sort((a, b) => a - b)).toEqual(sira)
    // Bölüm etiketi hattın hemen öncesinde açılır; arada başka bölüm yok.
    expect(html.slice(bolum, hat)).not.toContain('<section')
  })

  it('Diğer Süreçler sayfası kendi fazıyla başlar ve 404 sayfası ona bağlanır', () => {
    const html = oku('diger-surecler/index.html')
    expect(html).toContain('<h1>Diğer Süreçler</h1>')
    expect(html).toContain('"@type":"CollectionPage"')
    expect(oku('404.html')).toContain('href="/diger-surecler/"')
  })

  it('kırıntı yolu fazla başlar', () => {
    const kirinti = (yol: string) => {
      const html = oku(yol)
      const bas = html.indexOf('class="kirinti"')
      expect(bas, yol).toBeGreaterThan(-1)
      return html.slice(bas, html.indexOf('</nav>', bas))
    }
    const yazi = kirinti('replenishment/depodan-magazaya/sabahki-toplama-emri/index.html')
    const sira = ['href="/sezon-ici/"', 'Sezon İçi', 'Replenishment', 'Depodan Mağazaya']
    const yerler = sira.map((parca) => yazi.indexOf(parca))
    expect(yerler.every((y) => y > -1), yerler.join(',')).toBe(true)
    expect([...yerler].sort((a, b) => a - b)).toEqual(yerler)

    expect(kirinti('temeller/urun-hiyerarsisi/index.html')).not.toContain('Sezon')

    // Demo sayfası da fazla başlar; önceden faz basamağı eksikti.
    const demo = kirinti('transfer/blok-transfer/demo/index.html')
    const demoSirasi = [
      'href="/sezon-ici/"',
      'Sezon İçi',
      'href="/transfer/"',
      'href="/transfer/blok-transfer/"',
      'Demo',
    ]
    const demoYerleri = demoSirasi.map((parca) => demo.indexOf(parca))
    expect(demoYerleri.every((y) => y > -1), demoYerleri.join(',')).toBe(true)
    expect([...demoYerleri].sort((a, b) => a - b)).toEqual(demoYerleri)
  })

  it('Temeller rafı sözlüğe ve veri setine bağlanır', () => {
    const html = oku('temeller/index.html')
    const govde = html.slice(html.indexOf('<main'))
    expect(govde).toContain('href="/sozluk/"')
    expect(govde).toContain('href="/veri-seti/"')
  })
})

/** Ana sayfadaki süreç hattının istasyonları, sırayla: açılış etiketi ve gövdesi. */
function istasyonlar(html: string): { acilis: string; govde: string }[] {
  return [...html.matchAll(/(<li class="istasyon[ "][^>]*>)([\s\S]*?)<\/li>/g)].map(
    ([, acilis, govde]) => ({ acilis, govde }),
  )
}

describe('aşama sayfası dizi kartı', () => {
  // Spec §5: aşama sayfası tanım + algoritma satırları + dizi kartları
  // (başlık, özet, yazı sayısı). Sınıf adı yeni bileşenin
  // (DiziKarti.astro) bastığı sabit ad. Beklenen yazı sayısı içerikten
  // türer (tests/yardimci/icerikDurumu.ts · yayindakiYaziSayisi); RPT'ye
  // yeni bir yazı eklendiğinde bu test elle güncellenmeden geçer.
  it('dizi kartı basar', () => {
    const html = oku('rpt/index.html')
    const beklenen = yayindakiYaziSayisi('rpt', 'tekrar-siparis')
    expect(beklenen).toBeGreaterThan(0)
    expect(html).toContain('class="dizi-karti"')
    expect(html).toContain('href="/rpt/tekrar-siparis/"')
    expect(html).toContain(`${beklenen} yazı`)
  })
})

describe('dizi kapağı yazı listesi', () => {
  // Spec §5: numaralı yazı listesi, her satırda sıra, başlık, tip rozeti,
  // özet. Sınıf adı `dizi-yazi-listesi` — ana sayfadaki Temeller rafı ve
  // aşama sayfasındaki tekil "Yazılar" listesi `yazi-listesi` sınıfını
  // zaten kullanıyordu; aynı adı burada da kullanmak o sayfaları
  // istemeden yeniden biçimlendirirdi (kontrolör kararı, brief'teki
  // `ol.yazi-listesi` ifadesinin yerine geçer).
  it('yazıları tip rozetiyle listeler', () => {
    const html = oku('rpt/tekrar-siparis/index.html')
    const bas = html.indexOf('<ol class="dizi-yazi-listesi">')
    expect(bas).toBeGreaterThan(-1)
    const govde = html.slice(bas, html.indexOf('</ol>', bas))
    const maddeler = [...govde.matchAll(/<li>([\s\S]*?)<\/li>/g)]
    expect(maddeler.length).toBe(yayindakiYaziSayisi('rpt', 'tekrar-siparis'))
    for (const [, madde] of maddeler) {
      expect(madde).toContain('class="rozet')
      expect(madde).toContain('<p class="ozet">')
    }
  })

  it('demo bağlantısı olan dizide bağlantı listenin altında durur', () => {
    const html = oku('transfer/blok-transfer/index.html')
    const listeSonu = html.indexOf('</ol>')
    const demoBas = html.indexOf('class="demo-baglanti"')
    expect(listeSonu).toBeGreaterThan(-1)
    expect(demoBas).toBeGreaterThan(listeSonu)
  })
})

describe('ana sayfa süreç hattı', () => {
  it('ana sayfada haritanın her aşaması bir istasyon', () => {
    // Spec §3: bugün 15 aşama, dolu = aktif, boş halka = soluk. İstasyon
    // sayısı HARITA'dan, aktif sayısı içerikten türer
    // (tests/yardimci/icerikDurumu.ts).
    const html = oku('index.html')
    const asamaSayisi = HARITA.flatMap((faz) => faz.asamalar).length
    expect(sinifSay(html, (b) => b === 'istasyon')).toBe(asamaSayisi)
    const aktifBeklenen = asamalar().filter((a) => a.aktif).length
    expect(aktifBeklenen).toBeGreaterThan(0)
    expect(sinifSay(html, (b) => b === 'istasyon--aktif')).toBe(aktifBeklenen)
    expect(sinifSay(html, (b) => b === 'istasyon--soluk')).toBe(asamaSayisi - aktifBeklenen)
    // Durum şekille birlikte metinle de iletilir.
    for (const { acilis, govde } of istasyonlar(html)) {
      const aktif = acilis.includes('istasyon--aktif')
      expect(govde, acilis).toContain(`<span class="sr-only">${aktif ? 'yazıldı' : 'yazılmadı'}</span>`)
    }
  })

  it('istasyonlar faz sırasıyla', () => {
    const html = oku('index.html')
    const sira = istasyonlar(html).map(({ acilis }) => acilis.match(/data-faz="([^"]+)"/)?.[1])
    expect(sira).toEqual(HARITA.flatMap((faz) => faz.asamalar.map(() => faz.slug)))
    // Numara haritanın kendi numarası, iki haneli.
    const numaralar = istasyonlar(html).map(({ govde }) => govde.match(/<span class="asama-no">(\d+)<\/span>/)?.[1])
    expect(numaralar).toEqual(
      HARITA.flatMap((faz) => faz.asamalar.map((a) => String(a.no).padStart(2, '0'))),
    )
    // Segment başlıkları faz sayfasına bağlanır, hattın içinde.
    const hat = html.slice(html.indexOf('<ol class="surec-hatti"'))
    for (const faz of HARITA) expect(hat, faz.slug).toContain(`href="/${faz.slug}/"`)
  })

  it('fazlar alt alta; ortak sütun sayısı haritadan basılır', () => {
    // Aşama eklenince hat kendiliğinden yeniden dizilsin diye CSS hiçbir
    // aşama sayısı yazmaz; SurecHatti.astro haritadan satır içi değişken
    // basar. Üç faz satırı tek bir sütun sayısını paylaşır (en kalabalık
    // fazın aşama sayısı) ki istasyonlar satırlar arasında alt alta hizalansın.
    const html = oku('index.html')
    const sutunSayisi = Math.max(...HARITA.map((faz) => faz.asamalar.length))
    expect(html).toContain(`<ol class="surec-hatti" style="--sutun-sayisi: ${sutunSayisi}">`)
    expect(html).not.toContain('--oranlar')
    expect(html).not.toContain('--adet')
    // Her faz satırı kendi hattını taşır: segment başına bir durak listesi,
    // içinde o fazın aşamaları kadar istasyon.
    const segmentler = hatSegmentleri(html)
    expect(segmentler.length).toBe(HARITA.length)
    HARITA.forEach((faz, i) => {
      expect(segmentler[i].match(/<ol class="hat-duraklari"/g)?.length, faz.slug).toBe(1)
      expect(istasyonlar(segmentler[i]).length, faz.slug).toBe(faz.asamalar.length)
    })
    // Her istasyon fazı içindeki 1 tabanlı sırasını taşır; yedinci bir aşama
    // eklense de yerleşim bu değerden okunur.
    const sutunlar = istasyonlar(html).map(({ acilis }) => Number(acilis.match(/style="--sutun: (\d+)"/)?.[1]))
    expect(sutunlar).toEqual(HARITA.flatMap((faz) => faz.asamalar.map((_, i) => i + 1)))
  })

  it('sezon ekseni Sezon Öncesi satırından Sezon İçi satırına bağlanır', () => {
    // Bağlayıcı yalnızca ekseni sürdüren faz satırında: Sezon Öncesi'nin
    // hemen ardından Sezon İçi geliyorsa. Diğer Süreçler eksende durmaz,
    // ona bağlayıcı çizilmez. Beklenen HARITA sırasından türer.
    const html = oku('index.html')
    const beklenen = HARITA.map(
      (faz, i) => faz.slug === 'sezon-oncesi' && HARITA[i + 1]?.slug === 'sezon-ici',
    )
    expect(beklenen.filter(Boolean).length).toBe(1)
    const acilislar = [...html.matchAll(/<li class="(hat-segmenti[^"]*)"/g)].map(([, s]) => s.split(/\s+/))
    expect(acilislar.map((s) => s.includes('hat-segmenti--devam'))).toEqual(beklenen)
    expect(sinifSay(html, (b) => b === 'hat-segmenti--devam')).toBe(1)
  })

  it('aktif istasyon aşamaya ve dizisine bağlanır', () => {
    const html = oku('index.html')
    const aktifler = new Set(asamalar().filter((a) => a.aktif).map((a) => a.slug))
    const yayindakiler = diziler().filter((d) => d.yayinda)
    for (const { acilis, govde } of istasyonlar(html)) {
      if (!acilis.includes('istasyon--aktif')) continue
      const slug = [...aktifler].find((s) => govde.includes(`<a class="asama-adi" href="/${s}/">`))
      expect(slug, acilis).toBeDefined()
      for (const dizi of yayindakiler.filter((d) => asamaBul(d.alan)?.asama.slug === slug)) {
        expect(govde, dizi.adres).toMatch(new RegExp(`class="dizi-etiketi" href="${dizi.adres}">[^<]+ · \\d+ yazı<`))
      }
    }
  })

  it('soluk istasyon bağlantısız', () => {
    let soluk = 0
    for (const { acilis, govde } of istasyonlar(oku('index.html'))) {
      if (!acilis.includes('istasyon--soluk')) continue
      soluk++
      expect(govde, acilis).not.toContain('<a')
    }
    expect(soluk).toBeGreaterThan(0)
  })

  it('her faza bir faz kartı', () => {
    // Spec §3: faz adı (bağlantı), "a / t algoritma yazıldı". Aktif sayı
    // içerikten türer; aktif aşaması olmayan faz "0 / N" gösterir. Kart
    // segmentin başlığıdır: hattın içinde, segmentin durak listesinden önce;
    // faz adı ayrı bir kart satırında tekrarlanmaz.
    const html = oku('index.html')
    expect(sinifSay(html, (b) => b === 'faz-karti')).toBe(HARITA.length)
    expect(html).not.toContain('faz-kartlari')
    const kartlar = [...html.matchAll(/<header class="faz-karti">([\s\S]*?)<\/header>/g)].map(([, g]) => g)
    expect(kartlar.length).toBe(HARITA.length)
    const segmentler = hatSegmentleri(html)
    expect(segmentler.length).toBe(HARITA.length)
    for (const segment of segmentler) {
      expect(segment.indexOf('<header class="faz-karti">')).toBe(0)
      expect(segment.indexOf('</header>')).toBeLessThan(segment.indexOf('<ol class="hat-duraklari"'))
    }
    const aktifler = aktifAlgoritmalar()
    HARITA.forEach((faz, i) => {
      const algoritmalar = faz.asamalar.flatMap((a) => a.algoritmalar)
      const aktif = algoritmalar.filter((a) => aktifler.has(a.id)).length
      expect(kartlar[i], faz.slug).toContain(`href="/${faz.slug}/"`)
      expect(kartlar[i], faz.slug).toContain(`${aktif} / ${algoritmalar.length} algoritma yazıldı`)
      const aktifAsamasiYok = asamalar().every((a) => a.faz !== faz.slug || !a.aktif)
      if (aktifAsamasiYok) expect(kartlar[i], faz.slug).toContain(`0 / ${algoritmalar.length} algoritma yazıldı`)
    })
  })

  it('ana sayfa artık algoritma listesini basmaz', () => {
    // Algoritmalar faz sayfalarında (spec §3).
    const html = oku('index.html')
    expect(sinifSay(html, (b) => b.startsWith('algoritma--'))).toBe(0)
    expect(html).not.toContain('algoritma--')
  })

  it('süreç hattı geniş ekranda faz satırları, dar ekranda dikey', () => {
    // 64rem ve üstünde her faz bir satır: solda faz kartı, sağda hat. Durak
    // listesi hattın ortak sütun sayısını kullanır; istasyon sütunu da
    // değişkenle gelir, CSS'te aşama sayısı yazmaz.
    const css = baglıCss(oku('index.html'))
    expect(css).toMatch(/\.surec-hatti\{[^}]*list-style(-type)?:none/)
    // Derlenmiş CSS medya sorgusunu aralık sözdizimine çevirir: (width>=64rem).
    const genis = css.match(/@media \((?:min-width:\s*|width>=)64rem\)\{[^@]*\.surec-hatti[,{\s][^@]*/)?.[0] ?? ''
    expect(genis).toMatch(/\.hat-duraklari\{[^}]*grid-template-columns:repeat\(var\(--sutun-sayisi\),\s*minmax\(0,\s*1fr\)\)/)
    expect(genis).toMatch(/\.istasyon\{[^}]*grid-column:var\(--sutun\)/)
    expect(genis).toMatch(/\.hat-segmenti--devam::?after\{/)
    // Adlar artık çizginin üstüne ve altına sırayla yazılmıyor: tek sıra,
    // çizginin altında. Eski düzenin artıkları kalmasın.
    expect(css).not.toMatch(/\.istasyon:nth-child\((odd|even)\)/)
    expect(css).not.toContain('--oranlar')
    expect(css).not.toContain('subgrid')
    expect(genis).not.toMatch(/nth-child\(\d+\)/)
    expect(genis).not.toMatch(/\dfr \dfr/)
  })
})

/** Ana sayfadaki süreç hattının faz satırları (hat-segmenti), sırayla. */
function hatSegmentleri(html: string): string[] {
  return html
    .slice(html.indexOf('<ol class="surec-hatti"'))
    .split(/<li class="hat-segmenti[^"]*">/)
    .slice(1)
}

/** `acilis` ile başlayan öğenin, ilk `kapanis`a kadarki işaretlemesi; yoksa ''. */
function kesit(html: string, acilis: string, kapanis: string): string {
  const bas = html.indexOf(acilis)
  if (bas === -1) return ''
  return html.slice(bas, html.indexOf(kapanis, bas) + kapanis.length)
}

/** Üretilmiş bütün yazı sayfaları: içerikteki her .mdx bir sayfa. */
function yaziSayfalari(): { yol: string; html: string }[] {
  const yollar = (readdirSync(YAZI_KOKU, { recursive: true }) as string[])
    .map((ad) => ad.split(sep).join('/'))
    .filter((ad) => ad.endsWith('.mdx'))
    .map((ad) => `${ad.slice(0, -'.mdx'.length)}/index.html`)
  return yollar.map((yol) => ({ yol, html: oku(yol) }))
}

describe('yazı sayfası yan gezinmesi', () => {
  // Spec §6: 64rem üstünde üç sütun — sol menü (dizinin yazıları), okuma
  // sütunu, sağ menü ("Bu yazıda", h2 başlıkları). Hikâyede sağ menü yok;
  // h2'siz yazıda da yok. 64rem altında dizi listesi başlığın altında bir
  // <details> kutusu. Sayılar içerikten türer (tests/yardimci/icerikDurumu.ts).
  const RPT = diziSiralamasi('rpt', 'tekrar-siparis')

  it('teknik yazıda "Bu yazıda" h2 sayısı kadar bağlantı', () => {
    const html = oku('rpt/tekrar-siparis/ne-kadar-daha-satardi/index.html')
    const menu = kesit(html, '<nav class="bu-yazida"', '</nav>')
    const hedefler = [...menu.matchAll(/<a href="#([^"]+)"/g)].map(([, id]) => id)
    const makale = kesit(html, '<article', '</article>')
    const h2Sayisi = (makale.match(/<h2[\s>]/g) ?? []).length
    expect(h2Sayisi).toBeGreaterThan(0)
    expect(hedefler.length).toBe(h2Sayisi)
    for (const id of hedefler) expect(html, id).toContain(`id="${id}"`)
    expect(menu).toContain('aria-label="Bu yazıda"')
  })

  it('hikâyede "Bu yazıda" yok', () => {
    const html = oku('rpt/tekrar-siparis/ucuncu-pazartesi/index.html')
    expect(html).toContain('rozet-hikaye')
    expect(sinifSay(html, (b) => b === 'bu-yazida')).toBe(0)
  })

  it("h2'siz yazıda boş kutu yok", () => {
    const sayfalar = yaziSayfalari()
    expect(sayfalar.length).toBeGreaterThan(0)
    for (const { yol, html } of sayfalar) {
      if (sinifSay(html, (b) => b === 'bu-yazida') === 0) continue
      expect(kesit(html, '<nav class="bu-yazida"', '</nav>'), yol).toContain('<a ')
    }
  })

  it('sol menü dizinin bütün yazılarını taşır', () => {
    expect(RPT.length).toBeGreaterThan(2)
    const suanki = RPT[2]
    const html = oku(`rpt/tekrar-siparis/${suanki}/index.html`)
    const menu = kesit(html, '<nav class="dizi-yan-menu"', '</nav>')
    expect(menu).toContain('aria-label="Dizinin yazıları"')
    expect((menu.match(/<li[\s>]/g) ?? []).length).toBe(RPT.length)
    for (const slug of RPT) expect(menu).toContain(`href="/rpt/tekrar-siparis/${slug}/"`)
    expect(menu).toMatch(
      new RegExp(`href="/rpt/tekrar-siparis/${suanki}/"[^>]*aria-current="page"`),
    )
    expect((menu.match(/aria-current="page"/g) ?? []).length).toBe(1)
    expect(menu).toContain('href="/rpt/tekrar-siparis/"')
  })

  it('hazırlanıyor yazı sol menüde işaretli', () => {
    // İçerikte hazırlanıyor yazı olmadığında bu test yalnızca dizinin
    // yayındaki yazılarının işaretsiz olduğunu doğrular.
    for (const { dizi, alan } of diziler()) {
      const sira = diziSiralamasi(alan, dizi)
      if (sira.length === 0) continue
      const menu = kesit(oku(`${alan}/${dizi}/${sira[0]}/index.html`), '<nav class="dizi-yan-menu"', '</nav>')
      const isaretli = (menu.match(/hazırlanıyor/g) ?? []).length
      const beklenen = sira.length - yayindakiYaziSayisi(alan, dizi)
      expect(isaretli, `${alan}/${dizi}`).toBe(beklenen)
    }
  })

  it('sol menü DOM sırasında başlıktan ve gövdeden sonra', () => {
    // Görsel yeri grid yerleşimiyle solda; işaretlemede yazının arkasında
    // durur ki ekran okuyucu ve klavye önce kırıntı yolu, başlık ve yazıya
    // gelsin (atlama bağlantısı gerekmez).
    const html = oku(`rpt/tekrar-siparis/${RPT[2]}/index.html`)
    const menu = html.indexOf('class="dizi-yan-menu"')
    expect(menu).toBeGreaterThan(-1)
    expect(html.indexOf('class="kirinti"')).toBeLessThan(menu)
    expect(html.indexOf('<h1')).toBeLessThan(menu)
    expect(html.indexOf('</article>')).toBeLessThan(menu)
    const css = baglıCss(html)
    expect(css).toMatch(/\.dizi-yan-menu\{[^}]*grid-column:1/)
  })

  it('mobil dizi kutusu', () => {
    const html = oku(`rpt/tekrar-siparis/${RPT[2]}/index.html`)
    const kutu = kesit(html, '<details class="dizi-kutusu"', '</details>')
    expect(kutu).not.toBe('')
    const ozet = kesit(kutu, '<summary', '</summary>')
    expect(ozet).toContain(`3 / ${RPT.length}`)
    expect((kutu.match(/<li[\s>]/g) ?? []).length).toBe(RPT.length)
    // Kutu başlığın altında, yazının gövdesinden önce.
    expect(html.indexOf('<details class="dizi-kutusu"')).toBeGreaterThan(html.indexOf('<h1'))
  })

  it('tekil yazı sol menüsüz', () => {
    const html = oku('temeller/urun-hiyerarsisi/index.html')
    expect(sinifSay(html, (b) => b === 'dizi-yan-menu')).toBe(0)
    expect(sinifSay(html, (b) => b === 'dizi-kutusu')).toBe(0)
    expect(html).toContain('<article')
  })

  it('yazı sonunda önceki/sonraki kalır, liste sol menüye taşındı', () => {
    const html = oku(`rpt/tekrar-siparis/${RPT[2]}/index.html`)
    const son = kesit(html, '<nav class="dizi-gezinme"', '</nav>')
    expect(son).toContain(`rel="prev" href="/rpt/tekrar-siparis/${RPT[1]}/"`)
    expect(son).toContain(`rel="next" href="/rpt/tekrar-siparis/${RPT[3]}/"`)
    expect(son).toContain('href="/rpt/tekrar-siparis/"')
    expect(son).not.toContain('<ol')
  })

  it('geniş öğeler sağ menünün üstünden taşar', () => {
    // Spec §0.6 (seçenek b): sağ menülü yazıda da pre, KaTeX, demo, tablo ve
    // .genis okuma sütunundan sağ sütuna taşar; opak zemin ve menüden yüksek
    // bir katmanla sticky menüyü örterek geçer. Sağ sütun boşken yalnız
    // üst sınır (52rem) farklı: işaretleme o zaman `yazi-duzeni--sag-bos`.
    for (const { yol, html } of yaziSayfalari()) {
      const sagMenu = sinifSay(html, (b) => b === 'bu-yazida') > 0
      const sagBos = sinifSay(html, (b) => b === 'yazi-duzeni--sag-bos') > 0
      expect(sagBos, yol).toBe(!sagMenu)
    }
    const css = baglıCss(oku('rpt/tekrar-siparis/ne-kadar-daha-satardi/index.html'))
    const kurallar = [...css.matchAll(/([^{}]*)\{([^{}]*)\}/g)].map(([, secici, govde]) => ({
      parcalar: secici.split(',').map((p) => p.trim()),
      govde,
    }))
    const zIndex = (govde: string) => Number(/z-index:\s*(\d+)/.exec(govde)?.[1] ?? NaN)

    const menu = kurallar.find(
      (k) => k.parcalar.includes('.bu-yazida') && /position:\s*sticky/.test(k.govde),
    )
    expect(menu).toBeDefined()
    const menuKatmani = zIndex(menu!.govde)
    expect(Number.isFinite(menuKatmani)).toBe(true)

    // Genişleyen kurallar sağ-boş değiştiricisine bağlı değil: sağ menülü
    // sayfada da geçerli.
    const genisleyen = kurallar.filter((k) =>
      /(?:^|[;\s])(?:width|max-width):\s*var\(--genis-olcu\)/.test(k.govde),
    )
    for (const oge of ['pre', '.katex-display', '.demo', '.genis', 'table']) {
      const secici = `.yazi-govdesi ${oge}`
      const kural = genisleyen.find((k) => k.parcalar.includes(secici))
      expect(kural, secici).toBeDefined()
      expect(kural!.govde, secici).toMatch(/box-sizing:\s*border-box/)
      expect(kural!.govde, secici).toMatch(/position:\s*relative/)
      expect(zIndex(kural!.govde), secici).toBeGreaterThan(menuKatmani)
      // Opak zemin: ya yazı düzeni kuralında ya öğenin kendi temel kuralında.
      const zeminli = kurallar.some(
        (k) =>
          (k.parcalar.includes(secici) || k.parcalar.includes(oge)) &&
          /background:\s*var\(--/.test(k.govde),
      )
      expect(zeminli, secici).toBe(true)
    }
    // Tablo gerektiği kadar genişler, daha genişse içinde kayar.
    const tablo = genisleyen.find((k) => k.parcalar.includes('.yazi-govdesi table'))!
    expect(tablo.govde).toMatch(/width:\s*max-content/)
    expect(tablo.govde).toMatch(/min-width:\s*100%/)
    expect(css).toMatch(/(?:^|[}\s])table\s*\{[^}]*overflow-x:\s*auto/)
    // Odak görünür (spec §8): klavye odağı sağ menüdeyken menü blokların
    // üstüne çıkar ve opak zemin alır; yoksa bloğun altında kalan bağlantının
    // odak halkası görünmezdi.
    const odak = kurallar.find((k) => k.parcalar.includes('.bu-yazida:focus-within'))
    expect(odak, '.bu-yazida:focus-within').toBeDefined()
    expect(odak!.govde).toMatch(/background:\s*var\(--bg\)/)
    const blokKatmani = Math.max(
      ...genisleyen.map((k) => zIndex(k.govde)).filter((z) => Number.isFinite(z)),
    )
    expect(zIndex(odak!.govde)).toBeGreaterThan(blokKatmani)
    // Ölçü: sağ sütunun sağ kenarı; sağ sütun boşken 52rem sınırı.
    expect(css).toMatch(/\.yazi-duzeni\s*\{\s*--genis-olcu:\s*calc\(20rem \+ 50cqi\)/)
    expect(css).toMatch(/\.yazi-duzeni--sag-bos\s*\{\s*--genis-olcu:\s*min\(52rem,\s*20rem \+ 50cqi\)/)
  })

  it('yan menüler sticky, CSS saf', () => {
    const css = baglıCss(oku('rpt/tekrar-siparis/ne-kadar-daha-satardi/index.html'))
    expect(css).toMatch(/\.dizi-yan-menu[^{]*\{[^}]*position:\s*sticky/)
    expect(css).toMatch(/\.bu-yazida[^{]*\{[^}]*position:\s*sticky/)
  })
})

describe('İngilizce baskıyla hreflang çiftleri', () => {
  const ALTERNATE = /<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">/g

  it('çifti olan her dizinlenen sayfa kendini ve İngilizcesini gösterir; dizinlenmeyen sayfa ve 404 göstermez', () => {
    const yanlis: string[] = []
    let ciftli = 0
    for (const { yol, html } of tumSayfalar()) {
      const baglantilar = [...html.matchAll(ALTERNATE)].map((m) => [m[1], m[2]])
      const urlYolu = '/' + yol.replace(/index\.html$/, '')
      const en = ingilizceYolu(urlYolu)
      if (yol === '404.html' || html.includes(NOINDEX) || en === undefined) {
        if (baglantilar.length > 0) yanlis.push(`${yol}: çifti olmayan ya da dizinlenmeyen sayfada hreflang`)
        continue
      }
      const beklenen = [
        ['tr', SITE + urlYolu],
        ['en', INGILIZCE_SITE + en],
        ['x-default', INGILIZCE_SITE + en],
      ]
      if (JSON.stringify(baglantilar) !== JSON.stringify(beklenen)) yanlis.push(`${yol}: ${JSON.stringify(baglantilar)}`)
      else ciftli += 1
    }
    expect(yanlis).toEqual([])
    expect(ciftli).toBeGreaterThan(100)
  })

  it('ingilizce.json\'daki her Türkçe yol üretilmiş, dizinlenen bir sayfa', () => {
    const eksik = ingilizceCiftleri()
      .map((c) => c.tr)
      .filter((tr) => {
        const dosya = DIST + tr.slice(1) + 'index.html'
        return !existsSync(dosya) || readFileSync(dosya, 'utf-8').includes(NOINDEX)
      })
    expect(eksik).toEqual([])
  })
})

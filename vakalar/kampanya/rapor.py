"""Vakanın raporu: yazılardaki her sayının kaynağı.

    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt

Girdi: cikti/analiz.json (kampanya_plani.analiz). Hiçbir şey koşmaz, veri okumaz.
"""

import json
import sys
from pathlib import Path

CIKTI = Path(__file__).resolve().parent / "cikti"
KATEGORILER = ("Üst Giyim", "Alt Giyim", "Elbise & Tulum", "Dış Giyim", "Aksesuar")
KOL_ADI = {
    "lumoda": "Lumoda'nın kampanyaları", "kategorisiz": "kategori kampanyası yok (KONTROL)", "ikincisiz": "ikinci ürün kampanyası yok", "kampanyasiz": "kategori ve ikinci ürün yok",
    "kural": "stoğu bol kategoriye (ucuz çözüm)", "kagit": "kâğıt hesabı, ölçülen esneklik", "kagit_kahin": "kâğıt hesabı, gerçek esneklik (hakem)",
    "esik": "eşik kuralı, ölçülen esneklik (ÖNERİ ADAYI)", "esik_genis": "eşik kuralı, dar pay (koşulardan önce eklendi)", "esik_kahin": "eşik kuralı, gerçek esneklik (hakem)",
    "ters": "en kötü seçim, gerçek esneklik (hakem)",
}
SIRA = ("lumoda", "kural", "kagit", "kagit_kahin", "esik", "esik_genis", "esik_kahin", "ters")
TUR = {"ikinci_urun": "ikinci ürün", "kategori": "kategori", "black_friday": "Black Friday", "kampanyasiz": "kampanyasız satış"}
BOLUM = {"kampanya_hucreleri": "kampanya hücreleri", "ayni_urun_diger_magaza": "aynı ürünler, kampanya dışı mağazalar", "diger": "zincirin geri kalanı"}
GELIR = {"dusuk": "düşük", "orta": "orta", "yuksek": "yüksek"}


def sayi(x: float, ondalik: int = 0, isaret: bool = False) -> str:
    x = round(float(x), ondalik) + 0.0
    m = f"{abs(x):,.{ondalik}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return ("−" if x < 0 else "+" if isaret and x > 0 else "") + m


def yuzde(x: float, ondalik: int = 0, isaret: bool = False) -> str:
    m = sayi(100 * x, ondalik, isaret)
    return m[0] + "%" + m[1:] if m[0] in "−+" else "%" + m


def mn(x: float, ondalik: int = 1, isaret: bool = True) -> str:
    return sayi(x / 1e6, ondalik, isaret)


def bin_(x: float, ondalik: int = 0, isaret: bool = True) -> str:
    return sayi(x / 1e3, ondalik, isaret)


def tablo(baslik, satirlar) -> None:
    satirlar = [[str(x) for x in r] for r in satirlar]
    en = [max(len(r[i]) for r in [list(baslik), *satirlar]) for i in range(len(baslik))]
    for r in [list(baslik), *satirlar]:
        print("  " + "  ".join(x.ljust(n) if i == 0 else x.rjust(n) for i, (x, n) in enumerate(zip(r, en))))


def bolum(ad: str, *not_: str) -> None:
    print(f"\n{ad}\n{'=' * len(ad)}")
    for s in not_:
        print(s)


def veri(a: dict) -> None:
    v = a["veri"]
    bolum("1. Karar yılında kampanyalar (yayımlanan veri)", "Ciro ve indirim mn TL, adet bin; pay zincir cirosuna göre.")
    tablo(["tür", "sayı", "ciro", "pay", "verilen indirim", "adet"],
          [[TUR[t], sayi(d["sayi"]) if d["sayi"] else "", mn(d["ciro"], 1, False), yuzde(d["ciro"] / v["toplam_ciro"], 1), mn(d["indirim"], 1, False), bin_(d["adet"], 0, False)]
           for t in TUR for d in [v["tur"][t]]])
    k = v["tur"]["kategori"]
    print(f"  Kategori kampanyalarında verilen indirim, o kampanyaların cirosunun {yuzde(k['indirim'] / k['ciro'])}'i; liste fiyatıyla tutarın {yuzde(k['indirim'] / (k['ciro'] + k['indirim']))}'i.")
    print(f"  Zincir cirosu {mn(v['toplam_ciro'], 0, False)} mn TL. Öğrenme döneminde bitmiş kategori kampanyası: {v['ogrenme_kategori_kampanyasi']}.")


def esik(a: dict) -> None:
    e = a["esik"]
    bolum("2. Kâr eşiği", "Marj: satılan malın alış ÷ liste fiyatı (öğrenme döneminin son yılı, adetle ağırlıklı).",
          "Kâr eşiği: indirimin brüt kârı düşürmemesi için gereken en küçük esneklik. Gereken kat: brüt kârın aynı kalması için satış adedinin çıkması gereken kat.")
    tablo(["kategori", "alış ÷ liste", "brüt marj"], [[k, sayi(e["marj"][k], 2), yuzde(1 - e["marj"][k])] for k in KATEGORILER])
    print("\n  Kâr eşiği (esneklik):")
    tablo(["oran", *KATEGORILER, "ciro eşiği"], [[yuzde(float(r)), *[sayi(d[k]["esik"], 2) for k in KATEGORILER], sayi(1, 2)] for r, d in e["oran"].items()])
    print("\n  Gereken satış katı (brüt kâr için) ve ciro için gereken kat:")
    tablo(["oran", *KATEGORILER, "ciro için"], [[yuzde(float(r)), *[sayi(d[k]["kat"], 2) for k in KATEGORILER], sayi(e["ciro_kati"][r], 2)] for r, d in e["oran"].items()])
    m = e["marj"]["Üst Giyim"]
    alis = round(100 * m, 1)      # örnek, bir ondalığa yuvarlanmış alışla kurulur ki satırlar birbirini tutsun
    print("\n  Örnek: liste fiyatı 100 TL olan bir Üst Giyim ürünü (alışı %s TL, tam fiyatta kalan %s TL):" % (sayi(alis, 1), sayi(100 - alis, 1)))
    tablo(["oran", "indirimli fiyat", "kalan para", "kalan paradaki düşüş", "gereken satış katı", "ciro için gereken kat"],
          [[yuzde(float(r)), sayi(100 * (1 - float(r))), sayi(100 * (1 - float(r)) - alis, 1), yuzde(100 * float(r) / (100 - alis)), sayi(d["Üst Giyim"]["kat"], 2), sayi(e["ciro_kati"][r], 2)] for r, d in e["oran"].items()])
    print("\n  Aynı sayılar yüzde artış olarak (kat − 1):")
    tablo(["oran", *KATEGORILER, "ciro için"], [[yuzde(float(r)), *[yuzde(d[k]["kat"] - 1) for k in KATEGORILER], yuzde(e["ciro_kati"][r] - 1)] for r, d in e["oran"].items()])


def kampanyalar(a: dict) -> None:
    bolum("3. Lumoda'nın on kategori kampanyası eşiğin neresinde", "Esneklik: kampanya mağazalarının taban ciroyla ağırlıklı ortalaması. Kâğıt hesabı bin TL (beklenen brüt kâr farkı).",
          "Eşiği geçen mağaza: o kampanyada esnekliği kâr eşiğinin üstünde olan mağaza sayısı.")
    tablo(["#", "kategori", "kapsam", "oran", "gün", "mağaza", "kâr eşiği", "gereken kat", "ölçülen ε", "gerçek ε", "eşiği geçen (ölçülen)", "eşiği geçen (gerçek)", "kâğıt (ölçülen)", "kâğıt (gerçek)"],
          [[i + 1, r["kategori"], "Basic, NOS" if r["line"] else "hepsi", yuzde(r["oran"]), r["gun"], r["magaza"], sayi(r["esik"], 2), sayi(r["kat"], 2), sayi(r["eps_olculen"], 2),
            sayi(r["eps_gercek"], 2), r["esik_ustu_magaza_olculen"], r["esik_ustu_magaza_gercek"], bin_(r["kagit_olculen"]), bin_(r["kagit_gercek"])] for i, r in enumerate(a["kampanyalar"])])
    k = a["kampanyalar"]
    print(f"  Ölçülen esnekliği kâr eşiğinin üstünde olan kampanya: {sum(r['eps_olculen'] > r['esik'] for r in k)} / {len(k)}; gerçek esneklikle: {sum(r['eps_gercek'] > r['esik'] for r in k)} / {len(k)}.")
    print(f"  Kâğıt hesabının toplamı: ölçülen esneklikle {mn(sum(r['kagit_olculen'] for r in k))} mn TL, gerçek esneklikle {mn(sum(r['kagit_gercek'] for r in k))} mn TL.")
    print(f"  Oranlar: {', '.join(yuzde(o) + ' × ' + str(sum(r['oran'] == o for r in k)) for o in sorted({r['oran'] for r in k}))}. Süre {min(r['gun'] for r in k)}–{max(r['gun'] for r in k)} gün.")


def cift(a: dict) -> None:
    c = a["cift"]
    bolum("4. Hikâyenin kampanyası ve iki mağazası (SEÇİLMİŞ ÖRNEK)",
          f"Kampanya: {c['kategori']}, {yuzde(c['oran'])} indirim, {c['gun']} gün. Ön dönem: kampanyadan hemen önceki aynı uzunlukta günler. İz için seçilen kampanyanın aynısı.",
          "İki mağaza, ön dönemde en az 100 adet satan outlet dışı kampanya mağazaları içinde satış katı en yüksek ve en düşük olandır.")
    def satir(ad, m):
        return [ad, m["sehir"], m["tip"], sayi(m["adet_once"]), sayi(m["adet_kamp"]), sayi(m["kat"], 2), yuzde(m["kat"] - 1), bin_(m["ciro_once"], 0, False), bin_(m["ciro_kamp"], 0, False),
                yuzde(m["ciro_kamp"] / m["ciro_once"] - 1, 0, True), bin_(m["brut_once"], 0, False), bin_(m["brut_kamp"], 0, False), bin_(m["brut_kamp"] - m["brut_once"]),
                yuzde(m["brut_kamp"] / m["brut_once"] - 1, 0, True)]
    tablo(["", "şehir", "tip", "önce adet", "kampanya adet", "kat", "artış", "önce ciro", "kampanya ciro", "ciro farkı", "önce brüt kâr", "kampanya brüt kâr", "fark (bin TL)", "fark"],
          [satir("çok satan", c["yuksek"]), satir("az satan", c["dusuk"])])
    t = c["toplam"]
    print(f"  Brüt kârın aynı kalması için gereken satış katı {sayi(c['gereken_kat'], 2)} ({yuzde(c['gereken_kat'] - 1)} artış); cironun aynı kalması için {sayi(c['ciro_kati'], 2)} ({yuzde(c['ciro_kati'] - 1)} artış). Kâr eşiği {sayi(c['esik'], 2)}.")
    print(f"  Kampanyanın {c['magaza_sayisi']} mağazası: satış katının ortancası {sayi(c['kat_ortanca'], 2)}; satış adedi artan {c['adet_artan']}, cirosu artan {c['ciro_artan']}, "
          f"gereken katı geçen {c['gereken_kati_gecen']}, brüt kârı artan {c['brut_artan']}, brüt kârı düşen {c['magaza_sayisi'] - c['brut_artan']} mağaza.")
    print(f"  Toplam: adet {sayi(t['adet_once'])} → {sayi(t['adet_kamp'])} ({sayi(t['adet_kamp'] / t['adet_once'], 2)} kat); ciro {mn(t['ciro_once'], 1, False)} → {mn(t['ciro_kamp'], 1, False)} mn TL; "
          f"brüt kâr {mn(t['brut_once'], 2, False)} → {mn(t['brut_kamp'], 2, False)} mn TL ({mn(t['brut_kamp'] - t['brut_once'], 2)}).")
    print(f"  Hakem (yazıda gelir düzeyi olarak söylenir): çok satan mağaza {GELIR[c['yuksek']['gelir']]} gelirli, gerçek esnekliği {sayi(c['yuksek']['eps_gercek'], 2)}; "
          f"az satan {GELIR[c['dusuk']['gelir']]} gelirli, {sayi(c['dusuk']['eps_gercek'], 2)}.")


def olcum(a: dict) -> None:
    h = a["olcum"]
    m = h["magaza"]
    e = a["ek"]["olcum"]
    bolum("5. Esnekliğin ölçümü (fark içinde fark; hakem gerçeği bilir)",
          f"Ölçüme giren kategori kampanyası: {h['kampanya']['toplam']} ({', '.join(k + ' ' + str(n) for k, n in sorted(h['kampanya']['kategori'].items()))}).",
          f"Öğrenme döneminin {e['ogrenme_kampanyasi']} kategori kampanyasından {e['kayit_oncesi']}'i satış kaydı başlamadan önce; satış kaydı olan {e['satis_kaydi_olan']} kampanyanın "
          f"{e['cakisan']}'i başka kampanya ya da indirimle çakıştığı için ayıklandı, {h['kampanya']['toplam']}'si kaldı.",
          f"Aday mağaza {m['aday']}, ölçülen {m['olculen']}; ölçülmeyen {m['aday'] - m['olculen']} mağazanın {e['olculmeyen_outlet']}'u outlet (ölçüm dışı tutuldu, çarpanı 1 sayıldı), "
          f"{e['olculmeyen_diger']}'i temiz kampanya görmemiş yeni mağaza. Ölçülen mağaza başına kampanya en az {m['kampanya_en_az']}, ortanca {sayi(m['kampanya_ortanca'])}, en çok {m['kampanya_en_cok']}.")
    satirlar = [["havuz (tek sayı)", sayi(h["havuz"]["olculen"], 2), sayi(h["havuz"]["gercek"], 2), yuzde(h["havuz"]["hata"], 0, True)]]
    satirlar += [[k, sayi(d["olculen"], 2), sayi(d["gercek"], 2), yuzde(d["hata"], 0, True)] for k, d in sorted(h["kategori"].items())]
    satirlar += [[k + " (ölçülemedi, havuz)", sayi(d["olculen"], 2), sayi(d["gercek"], 2), yuzde(d["hata"], 0, True)] for k, d in sorted(h["olculmeyen_kategori"].items())]
    tablo(["düzey", "ölçülen", "gerçek", "hata"], satirlar)
    print(f"  Kategori ölçümünün ortalama hatası {yuzde(h['kategori_hata'])}.")
    c = h["carpan"]
    print("\n  Mağaza çarpanı (mağazanın esnekliği ÷ kategorinin ortalaması):")
    tablo(["", "en küçük", "en büyük", "ortalama hata", "sıra korelasyonu"],
          [["ham ölçüm", sayi(c["ham"]["en_kucuk"], 2), sayi(c["ham"]["en_buyuk"], 2), yuzde(c["ham"]["hata"], 1), sayi(c["ham"]["sira"], 2)],
           [f"ortalamaya çekilmiş (çekme {sayi(a['sabitler']['cekme'])})", sayi(c["cekilmis"]["en_kucuk"], 2), sayi(c["cekilmis"]["en_buyuk"], 2), yuzde(c["cekilmis"]["hata"], 1), sayi(c["cekilmis"]["sira"], 2)],
           ["gerçek", sayi(c["gercek"]["en_kucuk"], 2), sayi(c["gercek"]["en_buyuk"], 2), "", ""]])
    if "gelir" in h:
        print("\n  Gelir düzeyine göre ortalama çarpan (gelir düzeyi yayımlanan veride yok; yalnız hakem bilir):")
        tablo(["gelir", "mağaza", "ham", "çekilmiş", "gerçek"], [[GELIR[g], d["magaza"], sayi(d["ham"], 2), sayi(d["cekilmis"], 2), sayi(d["gercek"], 2)] for g, d in h["gelir"].items()])
    u = h["hucre"]
    print(f"\n  Mağaza × kategori hücresi ({u['sayi']} hücre): ortalama göreli hata")
    tablo(["ölçüm", "hata", "sıra korelasyonu"],
          [["herkese tek sayı", yuzde(u["tek_sayi"]["hata"], 1), ""], ["kategori", yuzde(u["kategori"]["hata"], 1), sayi(u["kategori"]["sira"], 2)],
           ["kategori × mağaza çarpanı", yuzde(u["magaza"]["hata"], 1), sayi(u["magaza"]["sira"], 2)]])
    print(f"  Son ölçümde hücrelerin {yuzde(u['magaza']['yuzde10_icinde'])}'i gerçeğin ±%10'u içinde; en büyük hata {yuzde(u['magaza']['en_buyuk_hata'])}.")


def planlar(a: dict) -> None:
    p, s = a["planlar"], a["sabitler"]
    bolum("6. Kolların planları", "On kampanyanın tarihi ve süresi bütün kollarda Lumoda'nınki. Taban ciro: kampanya günlerinde beklenen indirimsiz satış, liste fiyatıyla (mn TL).",
          f"Eşik kuralı: oran {yuzde(s['esik_oran'])}, esneklik kâr eşiğini en az {sayi(s['esik_payi'], 2)} aşmalı (dar pay kolunda {sayi(s['esik_payi_genis'], 2)}). Kâğıt hesabı mn TL.")
    satirlar = []
    for kol in SIRA:
        d = p[kol]
        if not d.get("satir"):
            satirlar.append([KOL_ADI[kol], "0", *[""] * 9])
            continue
        satirlar.append([KOL_ADI[kol], d["magaza"], d["hucre"], d["satir"], ", ".join(yuzde(o) for o in d["oranlar"]), mn(d["liste_ciro"], 1, False), sayi(d["eps_kendi"], 2), sayi(d["eps_gercek"], 2),
                         yuzde(d["esik_ustu_gercek"]), mn(d["kagit_kendi"]), mn(d["kagit_gercek"])])
    tablo(["kol", "mağaza", "mağaza × kategori", "kampanya satırı", "oran", "taban ciro", "kolun bildiği ε", "gerçek ε", "gerçekte eşiğin üstünde", "kâğıt (kolun ε'si)", "kâğıt (gerçek ε)"], satirlar)
    for kol in SIRA:
        if p[kol].get("satir"):
            print(f"  {KOL_ADI[kol]}: {', '.join(p[kol]['kategoriler'])}")
    for kol in ("esik", "esik_genis"):
        d = p[kol]
        if d.get("satir"):
            print(f"  {KOL_ADI[kol]}: {d['hucre']} hücrenin {d['dogru_hucre']}'i gerçek esneklikle de seçilirdi; gerçek esneklik {d['tavan_hucre']} hücre seçer.")
    ek = a["ek"]
    print("  Stoğu bol kategoriye (ucuz çözüm), on kampanyada seçilen kategori: " + ", ".join(f"{k} {n}" for k, n in sorted(ek["kural_kategori"].items(), key=lambda x: -x[1])) + ".")
    print("  Eşik kuralında seçilen her mağaza × kategori hücresi on kampanya döneminin " + " ve ".join(f"{'/'.join(map(str, v))}'unda ({KOL_ADI[k].split(',')[1].strip()})" for k, v in ek["esik_slot"].items())
          + " indirimde; bütün line'lar.")
    c = a["cift"]
    for ad_, etiket in (("yuksek", "çok satan"), ("dusuk", "az satan")):
        print(f"  Hikâyenin {etiket} mağazası ({c[ad_]['sehir']}): eşik kuralında " + (", ".join(ek["cift_secim"][ad_]["esik"]) or "yok")
              + "; dar payda " + (", ".join(ek["cift_secim"][ad_]["esik_genis"]) or "yok") + ".")


def kollar(a: dict) -> None:
    k, n = a["kollar"], a["sabitler"]["akis"]
    bolum("7. Kollar: karar yılının sonucu", f"{n} talep akışı; düzeyler akışların ORTALAMASI (mn TL; adet ve kaçan satış bin). Hüküm tablosundaki farklar ise eşli farkların ortancasıdır.")
    tablo(["kol", "brüt kâr", "ciro", "verilen indirim", "satılan adet", "kaçan satış", "alım", "yıl sonu stok (adet)", "yıl sonu stok (TL)"],
          [[KOL_ADI[kol], mn(d["brut"], 1, False), mn(d["ciro"], 1, False), mn(d["indirim"], 1, False), bin_(d["adet"], 0, False), bin_(d["kacan_adet"], 0, False), mn(d["alim"], 1, False),
            bin_(d["son_stok_adet"], 0, False), mn(d["son_stok_maliyet"], 1, False)] for kol in ("kategorisiz", *SIRA, "ikincisiz", "kampanyasiz") for d in [k[kol]["duzey"]]])

    bolum("8. Hüküm: kategori kampanyasız kola göre brüt kâr farkı", "Fark her akışta aynı akışın kontrol koluna göre (mn TL). Hüküm: beş akışın en az dördünde geçen 'geçiyor', en çok birinde geçen 'geçemiyor'.")
    tablo(["kol", "ortanca", "en küçük", "en büyük", "geçen akış", "hüküm", "ciro", "verilen indirim", "adet (bin)", "kaçan (bin)", "yıl sonu stok (bin adet)"],
          [[KOL_ADI[kol], mn(f["brut"]["ortanca"]), mn(f["brut"]["en_kucuk"]), mn(f["brut"]["en_buyuk"]), f"{f['brut']['gecen_akis']} / {n}", k[kol]["hukum"], mn(f["ciro"]["ortanca"]),
            mn(f["indirim"]["ortanca"]), bin_(f["adet"]["ortanca"]), bin_(f["kacan_adet"]["ortanca"]), bin_(f["son_stok_adet"]["ortanca"])] for kol in SIRA for f in [k[kol]["fark"]]])
    print("\n  Akış akış brüt kâr farkı (mn TL):")
    tablo(["kol", *[f"akış {i + 1}" for i in range(n)]], [[KOL_ADI[kol], *[mn(k[kol]["akis_fark"][str(y)], 2) for y in sorted(int(x) for x in k[kol]["akis_fark"])]] for kol in SIRA])
    kon, lum, es_ = k["kategorisiz"]["duzey"], k["lumoda"]["fark"], k["esik"]["fark"]
    print(f"  Lumoda kategori kampanyalarında {mn(lum['indirim']['ortanca'], 1, False)} mn TL daha fazla indirim veriyor; ciro {mn(lum['ciro']['ortanca'])} mn TL, satılan adet {bin_(lum['adet']['ortanca'])} bin, "
          f"kaçan satış {bin_(lum['kacan_adet']['ortanca'])} bin, brüt kâr {mn(lum['brut']['ortanca'])} mn TL.")
    print(f"  Öneri adayı: indirim {mn(es_['indirim']['ortanca'])} mn TL, ciro {mn(es_['ciro']['ortanca'])} mn TL, adet {bin_(es_['adet']['ortanca'])} bin, brüt kâr {mn(es_['brut']['ortanca'])} mn TL; "
          f"kontrol kolunun brüt kârının ({mn(kon['brut'], 0, False)} mn TL) {yuzde(es_['brut']['ortanca'] / kon['brut'], 2)}'i.")
    print("\n  Brüt kâr farkının kategoriye dağılımı (ortanca, mn TL):")
    tablo(["kol", *KATEGORILER], [[KOL_ADI[kol], *[mn(k[kol]["kategori"][x]) for x in KATEGORILER]] for kol in SIRA])

    bolum("9. Kâğıt ve kasa", "Kâğıt: planın beklenen brüt kâr farkı (mn TL). Kasa: koşulardaki ortanca fark.")
    p = a["planlar"]
    tablo(["kol", "kâğıt (kolun ε'si)", "kâğıt (gerçek ε)", "kasa", "kasa − kâğıt (gerçek ε)"],
          [[KOL_ADI[kol], mn(p[kol]["kagit_kendi"]), mn(p[kol]["kagit_gercek"]), mn(k[kol]["fark"]["brut"]["ortanca"]), mn(k[kol]["fark"]["brut"]["ortanca"] - p[kol]["kagit_gercek"])]
           for kol in SIRA if p[kol].get("satir")])

    bolum("10. Bağlam: Lumoda'ya göre (mn TL; ikinci ürün kampanyası üreteçte düz indirim sayılır, manşet değildir)")
    b = a["baglam"]
    tablo(["kol", "brüt kâr ortanca", "en küçük", "en büyük", "geçen akış", "ciro", "verilen indirim", "adet (bin)"],
          [[KOL_ADI[kol].replace(" (KONTROL)", ""), mn(f["brut"]["ortanca"]), mn(f["brut"]["en_kucuk"]), mn(f["brut"]["en_buyuk"]), f"{f['brut']['gecen_akis']} / {n}", mn(f["ciro"]["ortanca"]),
            mn(f["indirim"]["ortanca"]), bin_(f["adet"]["ortanca"])] for kol in ("ikincisiz", "kampanyasiz", "kategorisiz", "kural", "kagit", "esik", "esik_genis", "esik_kahin") for f in [b[kol]]])
    lum = k["lumoda"]["duzey"]
    print(f"  Lumoda'nın brüt kârı {mn(lum['brut'], 0, False)} mn TL; kategori kampanyalarını kaldırmanın farkı bunun {yuzde(b['kategorisiz']['brut']['ortanca'] / lum['brut'], 1)}'i.")


def iz(a: dict) -> None:
    for d in a["iz"]:
        ad = "Lumoda'nın kampanyası" if d["cift"] == "lumoda" else "kâğıt hesabının aynı tarihteki kampanyası"
        bolum(f"11{'a' if d['cift'] == 'lumoda' else 'b'}. Tek kampanyanın izi: {ad}",
              f"{d['kategori']}, {yuzde(d['oran'])}, {d['gun']} gün, {a['ek']['iz_lumoda']['acik_magaza'] if d['cift'] == 'lumoda' else d['magaza']} açık mağaza{', Basic ve NOS' if d['line'] else ''}. "
              "Aynı dünya, tek fark bu kampanya; birinci talep akışı.",
              "Fark = kampanyalı − kampanyasız. Hafta 0 kampanya dönemidir; sonrası yedişer gün.")
        kl, ks = d["duzey"]["kampanyali"], d["duzey"]["kampanyasiz"]
        print("  Kampanya hücrelerinde kampanya dönemi:")
        tablo(["", "adet", "ciro (bin TL)", "brüt kâr (bin TL)", "kaçan satış (adet)"],
              [["kampanyasız", sayi(ks["donem"]["adet"]), bin_(ks["donem"]["ciro"], 0, False), bin_(ks["donem"]["brut"], 0, False), sayi(ks["donem"]["kacan"])],
               ["kampanyalı", sayi(kl["donem"]["adet"]), bin_(kl["donem"]["ciro"], 0, False), bin_(kl["donem"]["brut"], 0, False), sayi(kl["donem"]["kacan"])]])
        print(f"  Satış katı {sayi(kl['donem']['adet'] / ks['donem']['adet'], 2)}; kaçan satış {sayi(kl['donem']['kacan'] / max(ks['donem']['kacan'], 1), 1)} katı. "
              f"Kampanyalı kolda talebin {yuzde(kl['donem']['kacan'] / (kl['donem']['kacan'] + kl['donem']['adet']))}'i boş rafa çarptı (kampanyasızda {yuzde(ks['donem']['kacan'] / (ks['donem']['kacan'] + ks['donem']['adet']))}).")
        fiyat_s, fiyat_l = ks["donem"]["ciro"] / ks["donem"]["adet"], kl["donem"]["ciro"] / kl["donem"]["adet"]
        print(f"  Parça başına ciro {sayi(fiyat_s)} → {sayi(fiyat_l)} TL: {yuzde(1 - fiyat_l / fiyat_s)} düşüş (kampanyanın oranı {yuzde(d['oran'])}); "
              f"parça başına brüt kâr {sayi(ks['donem']['brut'] / ks['donem']['adet'])} → {sayi(kl['donem']['brut'] / kl['donem']['adet'])} TL.")
        STOK = {"-1": "kampanyadan önceki son sayım", "0": "kampanyanın içindeki sayım", "1": "bitişten sonraki ilk sayım", "4": "4 hafta sonra", "8": "8 hafta sonra"}
        print("  Mağaza stoğu haftada bir, pazartesi sayılır. Kampanya hücrelerinin mağaza stoğu (adet): " + "; ".join(
            f"{STOK[h]} {sayi(ks['stok'][h])} → {sayi(kl['stok'][h])}" for h in STOK) + " (kampanyasız → kampanyalı)")
        print("  Aynı stok bin adet olarak: " + "; ".join(f"{sayi(ks['stok'][h] / 1e3)} → {sayi(kl['stok'][h] / 1e3)}" for h in STOK)
              + f". Kampanyanın içindeki sayımda fark {sayi((ks['stok']['0'] - kl['stok']['0']) / 1e3)} bin adet ({yuzde(1 - kl['stok']['0'] / ks['stok']['0'])}); "
              f"bitişten sonraki ilk sayımda {sayi((ks['stok']['1'] - kl['stok']['1']) / 1e3)} bin adet ({yuzde(1 - kl['stok']['1'] / ks['stok']['1'])}); "
              f"4 hafta sonra {sayi((ks['stok']['4'] - kl['stok']['4']) / 1e3, 1)} bin, 8 hafta sonra {sayi((ks['stok']['8'] - kl['stok']['8']) / 1e3, 1)} bin adet.")
        sn = d["sonra"]
        print(f"  Sonraki sekiz haftada kampanya hücrelerinde satış {sayi(sn['kampanya_hucreleri']['adet'], 0, True)} adet, kaçan satış {sayi(sn['kampanya_hucreleri']['kacan'], 0, True)} adet; "
              f"aynı ürünlerin öbür mağazalarında satış {sayi(sn['ayni_urun_diger_magaza']['adet'], 0, True)} adet, kaçan satış {sayi(sn['ayni_urun_diger_magaza']['kacan'], 0, True)} adet.")
        print("\n  Brüt kâr farkı nerede (bin TL):")
        tablo(["bölüm", "kampanya dönemi", "sonraki 8 hafta", "toplam", "adet farkı (dönem)", "adet farkı (sonra)", "kaçan satış farkı (toplam)"],
              [[BOLUM[b], bin_(d["donem"][b]["brut"]), bin_(d["sonra"][b]["brut"]), bin_(d["pencere"][b]["brut"]), sayi(d["donem"][b]["adet"], 0, True), sayi(d["sonra"][b]["adet"], 0, True),
                sayi(d["pencere"][b]["kacan"], 0, True)] for b in BOLUM] +
              [["zincir", bin_(sum(d["donem"][b]["brut"] for b in BOLUM)), bin_(sum(d["sonra"][b]["brut"] for b in BOLUM)), bin_(d["pencere_toplam"]["brut"]),
                sayi(sum(d["donem"][b]["adet"] for b in BOLUM), 0, True), sayi(sum(d["sonra"][b]["adet"] for b in BOLUM), 0, True), sayi(d["pencere_toplam"]["kacan"], 0, True)]])
        if d["cift"] == "lumoda":
            print(f"  Kampanyanın bölgelerinde o günlerde açık {a['ek']['iz_lumoda']['acik_magaza']} mağaza var; {a['ek']['iz_lumoda']['ortak_magaza']}'si kâğıt hesabının aynı tarihteki kampanyasında da yer alıyor. "
                  "Bu izin iki dünyasında yılın öbür kategori kampanyaları yerinde.")
        else:
            ik = a["ek"]["iz_kagit"]
            print(f"  Kâğıt hesabının {ik['magaza']} mağazasının {ik['esik_ustu']}'unda ölçülen esneklik kâr eşiğinin üstünde (kâğıt farkı toplamı {bin_(ik['fark_arti'])} bin TL); "
                  f"mağaza sayısı sabit olduğu için kalan {ik['magaza'] - ik['esik_ustu']} mağaza eşiğin altından dolduruldu ({bin_(ik['fark_eksi'])} bin TL), {ik['outlet']}'u outlet. "
                  "Bu izin iki dünyasında yılın öbür kategori kampanyaları yok.")
        if "kagit_farki" in d:
            print(f"  Kâğıt hesabı bu kampanyadan {bin_(d['kagit_farki'])} bin TL bekliyordu (taban ciro {mn(d['taban_liste_ciro'], 1, False)} mn TL, ölçülen esneklik {sayi(d['ort_eps'], 2)}).")
        print("\n  Hafta hafta (kampanya hücreleri; brüt kâr bin TL):")
        kh = "kampanya_hucreleri"
        tablo(["hafta", "adet farkı", "brüt kâr farkı", "kaçan satış farkı", "stok kampanyasız", "stok kampanyalı", "öbür mağazalar brüt", "geri kalan brüt"],
              [[sayi(r["hafta"], 0, True) if r["hafta"] else "0", sayi(r[f"{kh}_adet"], 0, True), bin_(r[f"{kh}_brut"]), sayi(r[f"{kh}_kacan"], 0, True),
                sayi(r["stok_kampanyasiz"]) if r["stok_kampanyasiz"] is not None else "", sayi(r["stok_kampanyali"]) if r["stok_kampanyali"] is not None else "",
                bin_(r["ayni_urun_diger_magaza_brut"]), bin_(r["diger_brut"])] for r in d["hafta"]])


def manset(a: dict) -> None:
    k, n = a["kollar"], a["sabitler"]["akis"]
    e = k["esik"]
    bolum("12. Manşet (kural koşulardan önce yazıldı)")
    f = e["fark"]["brut"]
    if e["hukum"] == "geçiyor":
        print(f"  Eşik kuralı kontrol kolunu {f['gecen_akis']} / {n} akışta geçiyor: manşet ortanca fark, {mn(f['ortanca'])} mn TL.")
    else:
        print(f"  Eşik kuralı kontrol kolunu {f['gecen_akis']} / {n} akışta geçiyor ({e['hukum']}): manşet \"kampanya kâr için yapılmaz; hedefleme zararı sıfıra indirir\".")
    l = k["lumoda"]["fark"]["brut"]
    print(f"  Lumoda'nın kategori kampanyaları: {mn(l['ortanca'])} mn TL ({l['gecen_akis']} / {n} akışta kontrolün üstünde, {k['lumoda']['hukum']}).")
    print("  Hükümler: " + "; ".join(f"{KOL_ADI[kol]}: {k[kol]['hukum']}" for kol in SIRA))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    a = json.loads((CIKTI / "analiz.json").read_text(encoding="utf-8"))
    print("KAMPANYA PLANI — RAPOR")
    print("Yazılardaki her sayı bu dosyadan okunur. Para TL; mn = milyon.")
    for f in (veri, esik, kampanyalar, cift, olcum, planlar, kollar, iz, manset):
        f(a)


if __name__ == "__main__":
    main()

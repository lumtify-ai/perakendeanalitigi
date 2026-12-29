"""Vakanın raporu: yazılardaki ve demodaki her sayının kaynağı.

    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt

Girdi: cikti/analiz.json (talep_tahmini.analiz). Hiçbir şey koşmaz, veri okumaz.
"""

import json
import sys
from pathlib import Path

CIKTI = Path(__file__).resolve().parent / "cikti"
OLCUM = ("SS24", "AW24", "SS25")
SEZON = {"SS23": "ilk yaz", "AW23": "ilk kış", "SS24": "ikinci yaz", "AW24": "ikinci kış", "SS25": "üçüncü yaz", "AW25": "üçüncü kış (yarım)"}
KOL_ADI = {
    "lumoda": "Lumoda'nın alımı", "gecen_satis": "geçen yılın satışı", "gecen_buyume": "geçen yılın satışı × büyüme", "temiz": "geçen yılın geri kurulan talebi × büyüme",
    "agac": "ağaç modeli", "sapma": "PLAN × TEK SAPMA (manşet)", "sapma_kategori": "plan × kategori sapması", "x090": "Lumoda × 0,90", "x110": "Lumoda × 1,10 (ucuz çözüm)",
    "x120": "Lumoda × 1,20", "x130": "Lumoda × 1,30", "x150": "Lumoda × 1,50 (sonradan eklendi)", "kahin_toplam": "toplam talebi bilen (hakem)", "kahin": "kategori talebini bilen (hakem)",
    "kahin_x120": "kategori talebini bilen × 1,20 (hakem, sonradan eklendi)",
}
ADIM = {"gecen": "geçen yılın aynı haftası", "kampanya": "+ kampanya", "magaza": "+ mağaza", "buyume": "+ büyüme", "agac": "ağaç modeli", "plan": "Lumoda'nın bütçesi",
        "hedefle": "büyüme yerine hep hedef", "buyume_bilinse": "büyüme bilinseydi", "agac_duzey_bilinse": "ağaç, düzey bilinseydi"}
DEMO_KOL = ("gecen_satis", "temiz", "sapma", "x110")


def sayi(x: float, ondalik: int = 0, isaret: bool = False) -> str:
    x = round(float(x), ondalik) + 0.0
    m = f"{abs(x):,.{ondalik}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return ("−" if x < 0 else "+" if isaret and x > 0 else "") + m


def yuzde(x: float, ondalik: int = 0, isaret: bool = False) -> str:
    m = sayi(100 * x, ondalik, isaret)
    return m[0] + "%" + m[1:] if m[0] in "−+" else "%" + m


def mn(x: float, ondalik: int = 1, isaret: bool = True) -> str:
    return sayi(x / 1e6, ondalik, isaret)


def tablo(baslik, satirlar) -> None:
    satirlar = [[str(x) for x in r] for r in satirlar]
    en = [max(len(r[i]) for r in [list(baslik), *satirlar]) for i in range(len(baslik))]
    for r in [list(baslik), *satirlar]:
        print("  " + "  ".join(x.ljust(n) if i == 0 else x.rjust(n) for i, (x, n) in enumerate(zip(r, en))))


def bolum(ad: str, *not_: str) -> None:
    print(f"\n{ad}\n{'=' * len(ad)}")
    for s in not_:
        print(s)


def oku() -> dict:
    return json.loads((CIKTI / "analiz.json").read_text(encoding="utf-8"))


def demo_satirlari(a: dict) -> dict:
    """(kategori, kol) → kartlar, raporun bastığı haneyle. Üç sezonun toplamı."""
    k, p = a["kategori"]["satir"], a["para"]["demo"]
    # Bütün ölçü sezonlarının kategorileri: mont yalnız kışın, şort yalnız yazın var
    altlar = sorted({alt for s in OLCUM for alt in k[s]}, key=lambda alt: (-sum(k[s][alt]["gercek"] for s in OLCUM if alt in k[s]), alt))
    d = {}
    for alt in altlar:
        g = sum(k[s][alt]["gercek"] for s in OLCUM if alt in k[s])
        for kol in DEMO_KOL:
            t = sum(k[s][alt][kol] for s in OLCUM if alt in k[s])
            d[alt, kol] = {"tahmin_farki_yuzde": int(round(100 * (t / g - 1))), "ilk_alim_farki_adet": int(round(p[kol][alt]["ilk"])),
                           "kalan_farki_mtl": round(p[kol][alt]["kalan"] / 1e6, 1) + 0.0, "alim_sonrasi_fark_mtl": round(p[kol][alt]["net"] / 1e6, 1) + 0.0}
    return d


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = oku()
    h = lambda x: f"{yuzde(x['hata'], 1)} ({yuzde(x['sapma'], 1, True)})"

    bolum("SATIŞ VE TALEP", "Tam fiyat dönemi (lansmandan indirime), sezonluk ürün, adet. satış = brüt; gerçek = üretecin gizli beklenen talebi, o günün kampanya fiyatıyla (yalnız ölçü); etiketten = hiç kampanya olmasaydı.",
          "geri kurulan: satış = ürünün haftalık hızı × mağazanın gücü × bedenin payı × rafta olduğu gün; talep = her yer rafta olsaydı.")
    tablo(("sezon", "option", "satış", "iade", "net", "geri kurulan", "gerçek", "Lumoda'nın ilk alımı", "satış ÷ gerçek", "net ÷ gerçek", "geri kurulan ÷ gerçek", "rafta olma payı"),
          [(SEZON[s], x["option"], sayi(x["satis"]), sayi(x["iade"]), sayi(x["satis"] - x["iade"]), sayi(x["talep"]), sayi(x["gercek"]), sayi(x["ilk"]), yuzde(x["satis"] / x["gercek"]),
            yuzde((x["satis"] - x["iade"]) / x["gercek"]), yuzde(x["talep"] / x["gercek"]), yuzde(x["raf_payi"])) for s, x in a["geri"].items()])
    print()
    tablo(("bin adet", "satış", "geri kurulan", "gerçek", "etiketten", "Lumoda'nın planı", "kampanyanın eklediği", "plan ÷ gerçek", "plan ÷ etiketten"),
          [(SEZON[s], *(sayi(x[c] / 1e3) for c in ("satis", "talep", "gercek", "liste")), sayi(x["ilk"] / 0.93 / 1e3), yuzde(x["gercek"] / x["liste"] - 1, 0, True), yuzde(x["ilk"] / 0.93 / x["gercek"]), yuzde(x["ilk"] / 0.93 / x["liste"])) for s, x in a["geri"].items()])
    print()
    tablo(("sezon", "kategori hatası: satış", "geri kurulan", "ürün ürün hata: satış", "geri kurulan"),
          [(SEZON[s], h(x["hata_satis"]), h(x["hata_talep"]), h(x["option_hata_satis"]), h(x["option_hata_talep"])) for s, x in a["geri"].items()])
    t = {c: sum(x[c] for x in a["geri"].values()) for c in ("satis", "iade", "talep", "gercek", "liste")}
    print(f"\n  Beş sezon toplamı: satış {sayi(t['satis'])}, iade {sayi(t['iade'])} ({yuzde(t['iade'] / t['satis'])}), geri kurulan {sayi(t['talep'])}, gerçek {sayi(t['gercek'])}; satış ÷ gerçek {yuzde(t['satis'] / t['gercek'])}, geri kurulan ÷ gerçek {yuzde(t['talep'] / t['gercek'])}")
    print(f"  İade oranı (bütün satış): online {yuzde(a['iade']['online'])}, mağaza {yuzde(a['iade']['mağaza'], 1)}")
    o = a["ornek"]
    print(f"\n  Örnek: {o['ad']} ({o['option_id']}): ilk alım {sayi(o['ilk'])}, satış {sayi(o['satis'])}, iade {sayi(o['iade'])}, geri kurulan {sayi(o['talep'])}, gerçek {sayi(o['gercek'])}, rafta olma payı {yuzde(o['raf_payi'])}")
    en = max(g for _, _, g in o["hafta"])
    print("    hafta: " + " ".join(f"{i + 1}:{sayi(s)} ({yuzde(g / en)})" for i, s, g in o["hafta"]) + "  (satış; parantezde rafta olma, en dolu haftaya göre)")
    print("\n  Etek:")
    tablo(("sezon", "satış", "iade", "net", "geri kurulan", "gerçek", "ilk alım"), [(SEZON[s], *(sayi(v) for v in (x["satis"], x["iade"], x["satis"] - x["iade"], x["talep"], x["gercek"], x["ilk"])))
          for s, x in ((s, a["geri"][s]["kategori"]["Etek"]) for s in a["geri"] if "Etek" in a["geri"][s]["kategori"])])

    bolum("AYLIK BÜTÇE", "Ay × kanal × üst kategori net satış adedi; beş ay, karar yedi ay önce. Her hücre: mutlak hata (toplam sapma).")
    adim = list(ADIM)
    tablo(("yöntem", *(SEZON[s] for s in a["butce"]), "dördü"), [(ADIM[k], *(h(x["hata"][k]) for x in a["butce"].values()), h(a["butce_toplam"][k])) for k in adim])
    print()
    tablo(("sezon", "esneklik", "Black Friday", "kullanılan büyüme", "ölçüldü", "aylık büyümenin aralığı", "gereken büyüme"),
          [(SEZON[s], sayi(x["esneklik"], 2), sayi(x["bf"], 1), yuzde(x["buyume"] - 1, 1, True), "evet" if x["olculdu"] else "hayır, hedef",
            f"{yuzde(min(x['ay_buyume'].values()), 1, True)} … {yuzde(max(x['ay_buyume'].values()), 1, True)}" if x["olculdu"] else "—", yuzde(x["gereken_buyume"] - 1, 1, True)) for s, x in a["butce"].items()])
    print("  Gereken büyüme, ürün türüne göre: " + "; ".join(f"{SEZON[s]} sezonluk {yuzde(x['gereken_dv'][0] - 1, 1, True)}, yıl boyu satılan {yuzde(x['gereken_dv'][1] - 1, 1, True)} (geçen yılın adedindeki payı {yuzde(x['pay_devamli'])})" for s, x in a["butce"].items()))
    e = a["butce"]["SS25"]["esneklik"]
    print(f"  %25 indirimli kampanyada satış {sayi(0.75 ** -e, 1)} katına çıkıyor (esneklik {sayi(e, 2)}).")
    for s, x in a["butce"].items():
        if x["ay_buyume"]:
            print(f"  {SEZON[s]}, ay ay ölçülen büyüme: " + " ".join(yuzde(v, 1, True) for v in x["ay_buyume"].values()))
    for s, x in a["butce"].items():
        print(f"\n  {SEZON[s]}: ay ay toplam sapma")
        tablo(("ay", "gerçek", *(ADIM[k] for k in adim[:6])), [(m[-2:], sayi(v["gercek"]), *(yuzde(v[k] / v["gercek"] - 1, 0, True) for k in adim[:6])) for m, v in x["ay"].items()])
        print("   " + " | ".join(f"{k}: " + ", ".join(f"{ADIM[q]} {yuzde(v[q] / v['gercek'] - 1, 0, True)}" for q in ("gecen", "buyume", "plan")) for k, v in x["kanal"].items()))

    print("\n  Bütün zinciri kapsayan kampanyalı gün sayısı, bu yıl (geçen yıl):")
    for s, x in a["kampanya_gun"].items():
        print(f"    {SEZON[s]}: " + ", ".join(f"{m[-2:]}. ay {b} ({g})" for m, (b, g) in x.items()))

    K = a["kategori"]
    bolum("KATEGORİ TAHMİNİ", "Alt kategori başına tam fiyat talebi, gizli gerçeğe göre mutlak hata (toplam sapma). geçen yılın satışı kollarında iade düşülmüş satış.")
    sz = list(K["hata"])
    tablo(("yöntem", *(SEZON[s] for s in sz)), [(KOL_ADI[k], *(h(K["hata"][s][k]) for s in sz)) for k in KOL_ADI])
    print("\n  Duyarlılık: aynı hata, hiç kampanya olmasaydı istenecek adede (etiketten talep) göre")
    tablo(("yöntem", *(SEZON[s] for s in sz)), [(KOL_ADI[k], *(h(K["hata_liste"][s][k]) for s in sz)) for k in KOL_ADI])
    print()
    tablo(("alım, Lumoda'ya göre", *(SEZON[s] for s in sz)), [(KOL_ADI[k], *(sayi(K["alim"][k][s] / K["alim"]["lumoda"][s], 2) for s in sz)) for k in KOL_ADI])
    print()
    for s in sz:
        x, y = K["sapma"][s], K["sapma_kat"][s]
        print(f"  {SEZON[s]} kararında planın sapması: tek sayı {sayi(x['son'], 3)}; sezon sezon " + ", ".join(f"{SEZON[q]} {sayi(v, 2)}" for q, v in x["sezon"].items())
              + f"; kategoride en az {y['en_az'][0]} {sayi(y['en_az'][1], 2)}, en çok {y['en_cok'][0]} {sayi(y['en_cok'][1], 2)}")
    for s in sz:
        print(f"\n  {SEZON[s]}, kategori kategori (bin adet)")
        q = ("lumoda", "gecen_satis", "temiz", "agac", "sapma", "sapma_kategori")
        tablo(("kategori", "gerçek", *(KOL_ADI[k] for k in q)), [(alt, sayi(v["gercek"] / 1e3, 1), *(sayi(v[k] / 1e3, 1) for k in q)) for alt, v in sorted(K["satir"][s].items(), key=lambda t: -t[1]["gercek"])])

    if "para" not in a:
        return
    P = a["para"]
    bolum("PARA", "net ciro − alım, Lumoda'ya göre fark, milyon TL; kapanmış üç sezonun sezonluk ürünleri, beş müşteri akışının medyanı [en az … en çok], artı çıkan akış sayısı.",
          "Beş akışta günlük rastlantı değişir, sezonun gerçek talebi aynıdır. kalan mal alıştan: sezon sonunda satılmayan mal alış fiyatından geri yazılır.")
    tablo(("Lumoda", "ciro mn", "alım mn", "ilk alım", "RPT", "satılan", "tam fiyat satılan"),
          [(SEZON[s], mn(x["ciro"], 1, False), mn(x["alim"], 1, False), sayi(x["ilk"]), sayi(x["rpt"]), sayi(x["satilan"]), sayi(x["satilan_tam"])) for s, x in P["taban"].items()])
    print(f"  Üç sezonun toplamı: ciro {mn(sum(P['taban'][s]['ciro'] for s in OLCUM), 1, False)}, alım {mn(sum(P['taban'][s]['alim'] for s in OLCUM), 1, False)}, ikisinin farkı {mn(sum(P['taban'][s]['ciro'] - P['taban'][s]['alim'] for s in OLCUM), 1, False)}")
    print()
    tablo(("kol", "NET", "aralık", "artı", *(SEZON[s] for s in OLCUM), "kalan mal alıştan", "artı", "alım", "ciro", "kalan mal", SEZON["AW25"], "yıl boyu satılan ürünler", "bütün zincir"),
          [(KOL_ADI[k], mn(x["olcum"]["net"]["medyan"]), f"{mn(x['olcum']['net']['en_az'])} … {mn(x['olcum']['net']['en_cok'])}", f"{x['olcum']['net']['arti']}/5", *(mn(x[s]["net"]["medyan"]) for s in OLCUM),
            mn(x["olcum"]["net_kalan"]["medyan"]), f"{x['olcum']['net_kalan']['arti']}/5", mn(x["olcum"]["alim"]["medyan"]), mn(x["olcum"]["ciro"]["medyan"]), mn(x["olcum"]["kalan"]["medyan"]),
            mn(x["AW25"]["net"]["medyan"]), mn(x["devamli"]["net"]["medyan"]), mn(x["butun"]["net"]["medyan"])) for k, x in P["kol"].items()])
    print()
    tablo(("kol, adet farkı", "ilk alım", "RPT", "satılan", "tam fiyat satılan"), [(KOL_ADI[k], *(sayi(x["olcum"][c]["medyan"], 0, True) for c in ("ilk", "rpt", "satilan", "satilan_tam"))) for k, x in P["kol"].items()])
    print("\n  Tedarikçi kapasitesi artışı keser: istenen artış ile siparişin gerçekte ne kadar değiştiği (üç sezon, ilk alım) ve değişen parça başına net:")
    ilk = sum(P["taban"][s]["ilk"] for s in OLCUM)
    for k, x in P["kol"].items():
        o = x["olcum"]
        istek = {"x090": "%10 eksik istendi; ", "x110": "%10 fazla istendi; ", "x120": "%20 fazla istendi; ", "x130": "%30 fazla istendi; ", "x150": "%50 fazla istendi; "}.get(k, "")
        print(f"    {KOL_ADI[k]}: {istek}ilk alım {yuzde(o['ilk']['medyan'] / ilk, 1, True)}, değişen parça başına {sayi(o['net']['medyan'] / o['ilk']['medyan'], 0, True)} TL")
    print("\n  Yıl boyu satılan ürünlere geçen müşteri (ölçü sezonlarının dışında, bütün dönem; medyan [en az … en çok]) ve bütün zincirin net farkı (yarım kalan üçüncü kış dışında):")
    for k, x in P["kol"].items():
        g = lambda o: f"{mn(o['medyan'])} [{mn(o['en_az'])} … {mn(o['en_cok'])}], {o['arti']}/5"
        print(f"    {KOL_ADI[k]}: ciro {g(x['devamli']['ciro'])}; net {g(x['devamli']['net'])}; bütün zincir net {g(x['butun']['net'])}, kalan alıştan {g(x['butun']['net_kalan'])}")
    print("\n  Kalan mal alıştan, sezon sezon:")
    tablo(("kol", *(SEZON[s] for s in OLCUM)), [(KOL_ADI[k], *(mn(x[s]["net_kalan"]["medyan"]) for s in OLCUM)) for k, x in P["kol"].items()])
    print("\n  Aynı akışta iki kolun farkı (medyan [en az … en çok], artı):")
    for ad, x in P["cift"].items():
        p, q = ad.split("-")
        print(f"    {KOL_ADI[p]} − {KOL_ADI[q]}: " + "; ".join(f"{e} {mn(x[c]['medyan'])} [{mn(x[c]['en_az'])} … {mn(x[c]['en_cok'])}], {x[c]['arti']}/5" for c, e in (("net", "net"), ("net_kalan", "kalan alıştan"))))
    print("\n  Bütün zincirde aynı akışta iki kolun farkı (üçüncü kış dışında):")
    for ad, x in P["cift_butun"].items():
        p, q = ad.split("-")
        print(f"    {KOL_ADI[p]} − {KOL_ADI[q]}: " + "; ".join(f"{e} {mn(x[c]['medyan'])} [{mn(x[c]['en_az'])} … {mn(x[c]['en_cok'])}], {x[c]['arti']}/5" for c, e in (("net", "net"), ("net_kalan", "kalan alıştan"))))
    print("\n  Farkın en çok geldiği kategoriler (net, mn TL):")
    for k, v in P["yogun"].items():
        print(f"    {KOL_ADI[k]}: " + ", ".join(f"{alt} {mn(x)}" for alt, x in v))

    print("\n  Etek, üçüncü yaz (hikâyenin sahnesi); Lumoda'ya göre fark, beş akışın medyanı:")
    b = P["taban_kat"]["SS25"]["Etek"]
    print(f"    Lumoda: ilk alım {sayi(b['ilk'])}, RPT {sayi(b['rpt'])}, satılan {sayi(b['satilan'])}, tam fiyattan satılan {sayi(b['satilan_tam'])}, ciro {mn(b['ciro'], 1, False)} mn")
    tablo(("kol", "ilk alım", "RPT", "satılan", "tam fiyat satılan", "ciro mn", "alım mn", "kalan mal mn", "net mn"),
          [(KOL_ADI[k], *(sayi(P["demo_sezon"][k]["SS25"]["Etek"][c], 0, True) for c in ("ilk", "rpt", "satilan", "satilan_tam")), *(mn(P["demo_sezon"][k]["SS25"]["Etek"][c]) for c in ("ciro", "alim", "kalan", "net"))) for k in P["kol"]])

    bolum("DEMO", "Üç sezonun toplamı. tahmin farkı = tahmin ÷ gerçek talep − 1; ötekiler Lumoda'ya göre, beş akışın medyanı.")
    tablo(("kategori", "kol", "tahmin farkı", "ilk alım farkı", "kalan mal mn", "net mn"),
          [(alt, KOL_ADI[kol], sayi(v["tahmin_farki_yuzde"], 0, True), sayi(v["ilk_alim_farki_adet"], 0, True), sayi(v["kalan_farki_mtl"], 1, True), sayi(v["alim_sonrasi_fark_mtl"], 1, True))
           for (alt, kol), v in demo_satirlari(a).items()])


if __name__ == "__main__":
    main()

"""Vakanın raporu: yazılardaki ve demodaki her sayının kaynağı.

    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt

Girdi: cikti/analiz.json (tedarikci_performans.analiz). Hiçbir şey koşmaz, veri okumaz.
"""

import json
import sys
from pathlib import Path

CIKTI = Path(__file__).resolve().parent / "cikti"
KOL_ADI = {
    "lumoda": "Lumoda'nın alışkanlığı", "ham": "ortalaması en ucuz", "puan": "100 puanlık karne", "dar": "adil en ucuz (denenmiş)",
    "genis": "adil en ucuz (denenmiş + uzman)", "toplam": "TOPLAM BEDEL (manşet)", "toplam_dar": "toplam bedel (yalnız denenmiş)",
    "yerli": "önce yerli (kontrol)", "lumoda_rptsiz": "aynı tedarikçi, uzağa RPT yok", "genis_rptsiz": "adil en ucuz + uzağa RPT yok",
    "toplam_rptsiz": "toplam bedel + uzağa RPT yok (sonradan eklendi)",
    "kahin_fiyat": "gerçek en ucuz (hakem)", "kahin_toplam": "toplam bedel, gerçek değerlerle (hakem)",
}
DEMO_KOL = ("ham", "dar", "toplam", "lumoda_rptsiz")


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
    """(kategori, kol) → kartlar, raporun bastığı haneyle."""
    altlar = [k for k, _ in sorted(a["demo"]["toplam"].items(), key=lambda x: -x[1]["option"])]
    return {(alt, kol): {"alim_farki_mtl": round(a["demo"][kol][alt]["alim"]["medyan"] / 1e6, 1) + 0.0, "ciro_farki_mtl": round(a["demo"][kol][alt]["ciro"]["medyan"] / 1e6, 1) + 0.0,
                         "alim_sonrasi_fark_mtl": round(a["demo"][kol][alt]["net"]["medyan"] / 1e6, 1) + 0.0, "rpt_farki_adet": int(round(a["demo"][kol][alt]["rpt"]["medyan"]))}
            for alt in altlar for kol in DEMO_KOL}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = oku()
    k, f, h, s = a["karne"], a["fiyat"], a["hiz"], a["sonuc"]

    bolum("VERİ", f"18 tedarikçi; bütün veride {sayi(a['siparis_toplam'])} sipariş. Karar gününden önce planlanıp karneye giren {sayi(k['teslim'])} teslim, {sayi(k['adet'])} adet.",
          f"Kararı verilen sezonluk option: {a['karar_option']}; ölçülen iki sezonda {s['option']['olcum']}. Yol sayısı {a['yol']}.")

    bolum("KARNE", "sapma = gerçekleşen − planlanan (gün). 'lansmanı aşan' = 7 günden çok geciken teslimin payı. hatalı = hatalı adet ÷ teslim edilen adet.")
    tablo(("tedarikçi", "menşe", "teslim", "adet", "ort. sapma", "en çok", "geç gelen", "lansmanı aşan", "ort. aşım gün", "hatalı", "yanlış payda", "puan"),
          [(r["ad"], r["mense"], sayi(r["teslim"]), sayi(r["adet"]), sayi(r["sapma"], 1), sayi(r["sapma_en_cok"]), yuzde(r["gec_payi"]), yuzde(r["lansmani_gecen"]), sayi(r["asim_gun"], 1),
            yuzde(r["hatali_orani"], 1), yuzde(r["yanlis_oran"]), sayi(r["puan"])) for r in k["satirlar"]])
    print()
    tablo(("menşe", "teslim", "ort. sapma", "en çok", "hatalı", "ilk sipariş", "lansmandan sonra gelen ilk sipariş"),
          [(m, sayi(d["teslim"]), sayi(d["sapma"], 1), sayi(d["en_cok"]), yuzde(d["hatali"], 1), sayi(k["ilk_siparis"][m]["n"]), yuzde(k["ilk_siparis"][m]["lansmani_gecen"]))
           for m, d in k["mense"].items()])
    e = k["tasan_ornek"]
    print(f"\n  Zincirde hatalı: {sayi(k['hatali'])} adet, {yuzde(k['hatali_orani'], 1)}. Hatalı adedi numuneden büyük görünen teslim: {yuzde(k['tasan_pay'])}")
    print(f"  Örnek teslim: {sayi(e['adet'])} adet, numune {sayi(e['numune'])}, hatalı {sayi(e['hatali'])} (numuneye bölünce {yuzde(e['hatali'] / e['numune'])}, teslime bölünce {yuzde(e['hatali'] / e['adet'], 1)})")
    print(f"  Gizli profille sıra uyumu (1 = aynı sıra): gecikme {sayi(k['uyum']['sapma'], 2)}, hatalı {sayi(k['uyum']['hatali'], 2)}, yanlış paydayla hatalı {sayi(k['uyum']['yanlis'], 2)}")
    print(f"  Hiç teslime bakmadan yalnız menşe ortalamasıyla gecikme sırası {sayi(k['uyum']['yalniz_mense'], 2)}; bütün kayıtla Uzak Doğu'nun kendi içinde {sayi(k['uyum']['sapma_uzak'], 2)}")
    tablo(("ilk kaç teslim", "gecikme uyumu", "yalnız Uzak Doğu içinde", "hatalı uyumu", "bu kadar teslimi olan tedarikçi"),
          [(n, sayi(d["sapma"], 2), sayi(d["sapma_uzak"], 2), sayi(d["hatali"], 2), d["yeten"]) for n, d in k["ogrenme"].items()])

    hat = {r["ad"]: r["hatali_orani"] for r in k["satirlar"]}
    bolum("ADİL FİYAT", "satılabilir birim = adil ÷ (1 − hatalı oranı).", f"{f['model']} model × tedarikçi. adil = aynı ürünü kaça yapar (1 = ortalama); gerçek = gizli maliyet çarpanı ÷ ortalaması.",
          f"Uzmanlık indirimi {yuzde(1 - f['uzmanlik'], 1)} (gizli kayıttaki gerçeği {yuzde(1 - f['uzmanlik_gercek'])}); bir modelin fiyatındaki açıklanamayan oynama {yuzde(f['gurultu'])}.")
    tablo(("tedarikçi", "menşe", "model", "ortalama alış TL", "adil", "± hata", "satılabilir birim", "gerçek"),
          [(r["ad"], r["mense"], r["model"], sayi(r["ham"]), sayi(r["adil"], 2), sayi(r["hata"], 2), sayi(r["adil"] / (1 - hat[r["ad"]]), 2), sayi(r["gercek"], 2)) for r in sorted(f["satirlar"], key=lambda r: r["ham"])])
    print(f"\n  Gerçek maliyetle sıra uyumu: ortalama alış {sayi(f['uyum']['ham'], 2)}, adil fiyat {sayi(f['uyum']['adil'], 2)}")
    print(f"  Köprü kümeleri ({len(f['kopru'])}): " + " | ".join(f"{len(x)}: {', '.join(x)}" for x in f["kopru"]))
    print("  Tek denenmiş tedarikçisi olan kategoriler: " + ", ".join(f["tek_tedarikcili"]))
    tablo(("kategori", "tedarikçi", "model", "aynı ürüne adil çarpan"), [(alt, r["ad"], r["model"], sayi(r["carpan"], 2)) for alt, x in f["kategori"].items() for r in x])

    bolum("HIZ", f"Kapanmış tam sezon sayısı {len(h['sezon'])}. kazanç = tekrar siparişin getirdiği ek satış − alışı; oran = kazanç ÷ ilk alım tutarı.")
    tablo(("menşe", "dalga", "option", "RPT alan", "RPT adet", "ek satılan", "satılan payı", "RPT alışı mn", "kazanç mn", "ilk alım mn", "oran"),
          [(r["mense"], r["dalga"], r["option"], r["rptli"], sayi(r["rpt_adet"]), sayi(r["ek_adet"]), yuzde(r["ek_adet"] / r["rpt_adet"]) if r["rpt_adet"] else "—",
            mn(r["rpt_alis"], 1, False), mn(r["kazanc"]), mn(r["ilk_tutar"], 1, False), yuzde(r["oran"], 1, True)) for r in h["hucre"]])
    for m in ("Yerli", "Yakın", "Uzak Doğu"):
        x = [r for r in h["hucre"] if r["mense"] == m]
        top = {q: sum(r[q] for r in x) for q in ("option", "rptli", "rpt_adet", "ek_adet", "kazanc", "ilk_tutar")}
        print(f"  {m}: {top['option']} option'ın {top['rptli']}'i RPT almış, {sayi(top['rpt_adet'])} adet; satılan {yuzde(top['ek_adet'] / top['rpt_adet'])}; kazanç {mn(top['kazanc'])} mn TL, ilk alımın {yuzde(top['kazanc'] / top['ilk_tutar'], 1, True)}'i")
    print("  Bildirilen RPT süresi (hafta): " + ", ".join(f"{m} {en_az}–{en_cok}" for m, (en_az, en_cok) in h["rpt_hafta"].items()))
    print("  Karnedeki aşım × günlük bedel: " + ", ".join(f"{r['ad']} {yuzde(r['asim_gun'] * h['gun_basina']['gun_basina'], 1)}" for r in k["satirlar"] if r["asim_gun"] > 0))
    g, gg = h["gec_gelen"], h["gun_basina"]
    print(f"\n  Uzak Doğu'dan ilk siparişler: zamanında {g['zamaninda']['n']} option, ilk 28 günde ilk alımın {yuzde(g['zamaninda']['p28'])}'i satılmış, sonunda {yuzde(g['zamaninda']['hepsi'])};")
    print(f"  lansmandan sonra gelen {g['gec']['n']} option: {yuzde(g['gec']['p28'])} ve {yuzde(g['gec']['hepsi'])}")
    print(f"  Geç kalan bir günün üst sınır bedeli, ürünün alışına göre {yuzde(gg['gun_basina'], 1)}: ilk 28 günün payı {yuzde(gg['ilk28_payi'])}, indirimden önce ortalama {sayi(gg['fiyat_once'])} TL, sonra {sayi(gg['fiyat_sonra'])} TL, alış {sayi(gg['alis'])} TL")

    bolum("ATAMA", "değişen = Lumoda'dan farklı tedarikçiye giden option payı (üç sezonun kararı)")
    mense = ("Yerli", "Yakın", "Uzak Doğu")
    tablo(("kol", "değişen", *mense), [(KOL_ADI[x], yuzde(v["degisen"]), *(yuzde(v["mense"].get(m, 0)) for m in mense)) for x, v in a["atama"].items()])
    for x in ("lumoda", "dar", "toplam"):
        print(f"\n  {KOL_ADI[x]}")
        for alt, v in a["atama"][x]["kategori"].items():
            print(f"    {alt:<11} " + ", ".join(f"{t} {n}" for t, n in v.items()))

    q = a["aday"]
    print(f"\n  Option başına aday: denenmiş {sayi(q['aday_dar'], 1)}, denenmiş + uzman {sayi(q['aday_genis'], 1)}; denenmiş tek adayı (ya da hiç) olan option {yuzde(q['tek_adayli_dar'])}")
    tablo(("kol", "o kategoride denenmemiş tedarikçiye giden", "ne denenmiş ne uzman", "iş alan tedarikçi", "kapasitesi dolu tedarikçi × sezon"),
          [(KOL_ADI[x], yuzde(v["denenmemis"]), yuzde(v["aday_disi"]), v["tedarikci"], f"{v['dolu']}/{v['hucre']}") for x, v in q["kol"].items()])

    e = a["ornek"]
    y = lambda x, isaret=False: sayi(100 * x, 0, isaret)
    bolum("ÖRNEK", f"{e['alt']}: ortalama tedarikçinin 100 TL'ye yaptığı ürünün bedeli, kalem kalem (TL). hız = RPT'nin geçmişteki getirisi, toplamdan düşülür.",
          "Karar verilen option'ların dalgası: " + ", ".join(f"{d}. dalga {n}" for d, n in sorted(e["dalga"].items())))
    tablo(("tedarikçi", "menşe", "model", "denenmiş", "adil", "hatalı", "gecikme", "hız 1", "hız 2", "hız 3", "toplam 1", "toplam 2", "toplam 3"),
          [(r["ad"], r["mense"], r["model"], "evet" if r["denenmis"] else "hayır", y(r["adil"]), y(r["hatali"], True), y(r["gec"], True),
            *(y(r["hiz"][d], True) for d in "123"), *(y(r["toplam"][d]) for d in "123")) for r in e["satirlar"]])

    l = s["kol"]["lumoda"]["olcum"]
    bolum("SONUÇ", "Tamamlanan iki sezon, karar option'ları; beş yolun medyanı, milyon TL, Lumoda'ya göre. artı = farkın artı olduğu yol sayısı.",
          f"Lumoda: ciro {mn(l['ciro']['duzey'], 0, False)}, alım {mn(l['alim']['duzey'], 0, False)}, ciro − alım {mn(l['net']['duzey'], 0, False)}; hatalı malın bedeli {mn(l['hatali_tl']['duzey'], 1, False)}; RPT {sayi(l['rpt']['duzey'])} adet; lansmandan sonra gelen ilk sipariş {sayi(l['gec']['duzey'])} option")
    satir = lambda x, d: (KOL_ADI[x], mn(d["alim"]["medyan"]), mn(d["ciro"]["medyan"]), mn(d["net"]["medyan"]), f"{d['net']['arti']}/5", mn(min(d["net"]["yol"])), mn(max(d["net"]["yol"])),
                          yuzde(d["net"]["medyan"] / l["net"]["duzey"], 1, True), mn(d["hatali_tl"]["medyan"]), sayi(d["rpt"]["medyan"], 0, True), sayi(d["gec"]["medyan"], 0, True))
    tablo(("kol", "alım", "ciro", "ciro − alım", "artı", "en az", "en çok", "Lumoda'ya oran", "hatalı bedeli", "RPT adet", "geç gelen"), [satir(x, v["olcum"]) for x, v in s["kol"].items() if x != "lumoda"])
    print("\n  İki kol arasındaki fark (ciro − alım, aynı yolda):")
    tablo(("kol | eksi kol", "medyan", "artı", "ilk sezon", "ikinci sezon", "üçüncü (yarım)"),
          [(" | ".join(KOL_ADI[y] for y in x.split("|")), mn(v["medyan"]), f"{v['arti']}/5", *(mn(v["sezon"][z]) for z in ("AW24", "SS25", "AW25"))) for x, v in s["ikili"].items()])
    print("\n  Elde kalan mal: ölçüde sıfır değerli. Yanda alış fiyatından sayılsaydı fark ne olurdu (üst sınır), Lumoda'ya göre, milyon TL:")
    tablo(("kol", "kalan mal (alışla)", "fark, kalan sıfır", "fark, kalan alıştan", "üçüncü sezonda kalan", "üçüncü, kalan sıfır", "üçüncü, kalan alıştan", "Uzak Doğu'ya RPT adet"),
          [(KOL_ADI[x], mn(v["olcum"]["kalan_tl"]["duzey"], 1, False), mn(v["olcum"]["net"]["medyan"]), mn(v["olcum"]["net_kalan"]["medyan"]), mn(v["AW25"]["kalan_tl"]["duzey"], 1, False),
            mn(v["AW25"]["net"]["medyan"]), mn(v["AW25"]["net_kalan"]["medyan"]), sayi(v["olcum"]["uzak_rpt"]["duzey"])) for x, v in s["kol"].items()])
    print("\n  Sezon sezon ve ölçü dışı (ciro − alım). Üçüncü sezonun verisi sezon bitmeden kesilir; karar dışı ürünlerde ciro − alım dönemin stok değişimini de taşır.")
    tablo(("kol", "ilk sezon", "ikinci sezon", "üçüncü (yarım)", "karar dışı"), [(KOL_ADI[x], *(mn(v[z]["net"]["medyan"]) for z in ("AW24", "SS25", "AW25", "karar_disi"))) for x, v in s["kol"].items() if x != "lumoda"])
    print("\n  Hatalı malın parası ödenmeseydi (ciro − alım + hatalı bedeli):")
    tablo(("kol", "fark"), [(KOL_ADI[x], mn(v["olcum"]["net"]["medyan"] + v["olcum"]["hatali_tl"]["medyan"])) for x, v in s["kol"].items() if x != "lumoda"])

    bolum("DÖKÜM", "Tamamlanan iki sezon, milyon TL, beş yolun medyanı.")
    for x, d in a["dokum"].items():
        print(f"\n  {KOL_ADI[x]}: {d['degisen']} option yer değiştirdi")
        tablo(("menşeden menşeye", "option", "alım", "ciro", "ciro − alım", "RPT adet"), [(m.replace(">", " → "), v["n"], mn(v["alim"]), mn(v["ciro"]), mn(v["net"]), sayi(v["rpt"], 0, True)) for m, v in d["mense"].items()])
        tablo(("kategori", "alım", "ciro", "ciro − alım", "artı", "RPT adet"), [(m, mn(v["alim"]), mn(v["ciro"]), mn(v["net"]), f"{v['net_arti']}/5", sayi(v["rpt"], 0, True)) for m, v in sorted(d["kategori"].items(), key=lambda q: -q[1]["net"])])

    bolum("SAHNE", f"'{KOL_ADI[a['sahne']['kol']]}' seçiminin kategori içi taşımaları (tamamlanan iki sezon). birim = ilk alımın ortalama alış fiyatı, TL.")
    tablo(("kategori", "eski", "yeni", "option", "birim eski", "birim yeni", "alım", "RPT alışı", "ciro", "ciro − alım", "artı", "RPT eski", "RPT yeni", "geç eski", "geç yeni"),
          [(r["alt"], r["eski"], r["yeni"], r["n"], sayi(r["birim_eski"]), sayi(r["birim_yeni"]), mn(r["fark"]["alim"]["medyan"]), mn(r["fark"]["rpt_tl"]["medyan"]), mn(r["fark"]["ciro"]["medyan"]), mn(r["fark"]["net"]["medyan"]),
            f"{r['fark']['net']['arti']}/5", sayi(r["fark"]["rpt"]["duzey"] - r["fark"]["rpt"]["medyan"]), sayi(r["fark"]["rpt"]["duzey"]), sayi(r["fark"]["gec"]["duzey"] - r["fark"]["gec"]["medyan"]), sayi(r["fark"]["gec"]["duzey"]))
           for r in a["sahne"]["satirlar"]])

    bolum("TEK MODEL", "Sonuca kendi yönünde en çok katkı veren model (bütün renkleri) çıkınca ne kalır (ciro − alım, milyon TL). iyi = Lumoda'dan iyi çıkan option, beş yolun ortancası.")
    tablo(("küme", "option", "yeri/satışı değişen", "iyi", "fark", "model", "kategori", "renk", "alış TL", "modelin payı", "model çıkınca", "artı"),
          [({"dar": KOL_ADI["dar"], "genis": KOL_ADI["genis"], "toplam": KOL_ADI["toplam"], "sahne": "hikâyenin elbiseleri"}[x], v["option"], v["oynayan"], v["iyi"], mn(v["tam"]), v["model"], v["alt"], v["renk"], sayi(v["alis"]),
            mn(v["pay"]), mn(v["kalan"]), f"{v['kalan_arti']}/5") for x, v in a["tek_model"].items()])
    print("  Hikâyenin elbiselerinde yol yol iyi çıkan: " + ", ".join(str(x) for x in a["tek_model"]["sahne"]["iyi_yol"]))

    q = a["kapasite"]
    bolum("KAPASİTE", "Ana koşularda kapasite yalnız ilk siparişi sınırlar. İki ölçüm sezonu, 36 tedarikçi × sezon; ortancalar.")
    tablo(("kol", "ilk + RPT kapasiteyi aşan", "kapasite üstü RPT adet", "bütün RPT adet", "pay"), [(KOL_ADI[x], sayi(v["asan"]), sayi(v["ust"]), sayi(v["rpt"]), yuzde(v["ust"] / v["rpt"])) for x, v in q["ana"].items()])
    print("\n  Duyarlılık (sonradan eklendi): tekrar sipariş de sezonluk kapasiteden yer, bütün kollarda. O dünyadaki Lumoda'ya göre, milyon TL:")
    AD = {**KOL_ADI, "toplam_pay": "toplam bedel, tekrar siparişe baştan yer ayırarak"}
    tablo(("kol", "alım", "ciro", "ciro − alım", "artı", "en az", "en çok", "kalan alıştan", "RPT adet", "ilk sezon", "ikinci sezon", "üçüncü (yarım)"),
          [(AD[x], mn(v["olcum"]["alim"]["medyan"]), mn(v["olcum"]["ciro"]["medyan"]), mn(v["olcum"]["net"]["medyan"]), f"{v['olcum']['net']['arti']}/5", mn(min(v["olcum"]["net"]["yol"])), mn(max(v["olcum"]["net"]["yol"])),
            mn(v["olcum"]["net_kalan"]["medyan"]), sayi(v["olcum"]["rpt"]["duzey"]), *(mn(v[z]["net"]["medyan"]) for z in ("AW24", "SS25", "AW25"))) for x, v in q["kol"].items()])
    print(f"  Yer ayıran toplam bedel − (adil en ucuz + uzağa RPT yok): {mn(q['pay_genis']['medyan'])}, {q['pay_genis']['arti']}/5. Atamasının {yuzde(q['pay_atama']['degisen'])}'i toplam bedelden farklı; "
          + ", ".join(f"{m} {yuzde(x)}" for m, x in q["pay_atama"]["mense"].items()))

    bolum("KURALIN KENDİ BEKLENTİSİ", "Toplam bedelin kendi ölçüsüyle kategori kategori beklediği bedel değişimi (ölçülen iki sezon, milyon TL; eksi iyi) ve gerçekleşen ciro − alım farkı.")
    tablo(("kategori", "beklediği bedel", "gerçekleşen fark"), [(x, mn(v), mn(a["dokum"]["toplam"]["kategori"][x]["net"])) for x, v in sorted(a["kendi_bedeli"].items(), key=lambda z: z[1])])

    bolum("DUYARLILIK", "Varsayım değişince toplam bedelin seçtiği tedarikçi değişen option payı ve yerlinin payı (koşu yok).")
    tablo(("varsayım", "değişen", "yerli payı"), [({"gecikme_yok": "gecikmenin bedeli sıfır", "hiz_yari": "hız tablosu yarıya", "hiz_bir_bucuk": "hız tablosu bir buçuk katına"}[x], yuzde(v["degisen"]), yuzde(v["yerli"])) for x, v in a["duyarlilik"].items()])

    bolum("DEMO", "Kategori × kural, tamamlanan iki sezon, Lumoda'ya göre, milyon TL (beş yolun medyanı).")
    tablo(("kategori", "kural", "alım", "ciro", "ciro − alım", "RPT adet"), [(alt, KOL_ADI[kol], sayi(v["alim_farki_mtl"], 1, True), sayi(v["ciro_farki_mtl"], 1, True), sayi(v["alim_sonrasi_fark_mtl"], 1, True), sayi(v["rpt_farki_adet"], 0, True))
                                                                   for (alt, kol), v in demo_satirlari(a).items()])


if __name__ == "__main__":
    main()

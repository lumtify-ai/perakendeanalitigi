"""Vakanın raporu: yazılardaki ve demodaki her sayının kaynağı.

    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt

Girdi: cikti/analiz.json (musteri_terk.analiz). Hiçbir şey koşmaz, veri okumaz.
"""

import json
import sys
from datetime import date
from pathlib import Path

from musteri_terk.listeler import LISTE_ADI
from musteri_terk.sabitler import KURAL_GUN, LISTE, LISTELER

CIKTI = Path(__file__).resolve().parent / "cikti"
YONTEM_ADI = {"sessizlik": "sessizlik", "ritim": "kendi ritmi", "olasilik": "klasik model", "lojistik": "lojistik regresyon",
              "agac": "karar ağaçları", "bilgili": "gizli bilgiyle (hakem)"}
DEMO_YONTEM = ("kural_uzun", "kural_harcama", "sessizlik_x", "agac_x", "bilen_x")
KUPON = 200


def sayi(x: float, ondalik: int = 0, isaret: bool = False) -> str:
    x = round(float(x), ondalik) + 0.0
    m = f"{abs(x):,.{ondalik}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return ("−" if x < 0 else "+" if isaret and x > 0 else "") + m


def yuzde(x: float, ondalik: int = 0, isaret: bool = False) -> str:
    m = sayi(100 * x, ondalik, isaret)
    return m[0] + "%" + m[1:] if m[0] in "−+" else "%" + m


def milyon(x: float, ondalik: int = 0) -> str:
    return sayi(x / 1e6, ondalik)


def tablo(baslik, satirlar) -> None:
    en = [max(len(str(r[i])) for r in [baslik, *satirlar]) for i in range(len(baslik))]
    for r in [baslik, *satirlar]:
        print("  " + "  ".join(str(x).ljust(n) if i == 0 else str(x).rjust(n) for i, (x, n) in enumerate(zip(r, en))))


def bolum(ad: str, *not_: str) -> None:
    print(f"\n{ad}\n{'=' * len(ad)}")
    for s in not_:
        print(s)


def oku() -> dict:
    return json.loads((CIKTI / "analiz.json").read_text(encoding="utf-8"))


def demo_satirlari(a: dict) -> dict:
    """(yöntem, liste boyu) → kartlar; değerler raporun bastığı haneyle."""
    o = {}
    for y in DEMO_YONTEM:
        for n in LISTELER:
            v = a["liste"][str(n)][y]
            o[y, n] = {"gelmeyen_kisi": v["gelmeyen"], "donen_kisi": v["donen"], "gelmeyen_harcama_mtl": round(v["gelmeyen_net"] / 1e6, 1),
                       "medyan_sessizlik": round(v["sessizlik"])}
    return o


def veri(a):
    g, v = a["genel"], a["veri"]
    bolum("VERİ", "Karar günü 2024-12-31; geçmiş 365 gün, ufuk 365 gün. Kimlikli müşteri = kartlı mağaza ya da online alışverişi olan.")
    print(f"  hakem yayımlanan fişlerle birebir: {sayi(a['dogrulama']['fis'])} kimlikli fiş, {a['dogrulama']['fark']} fark")
    print(f"  mağaza satış fişlerinin kimlikli payı {yuzde(v['kimlikli_pay'])} (kartsız {yuzde(1 - v['kimlikli_pay'])})")
    print(f"  ardışık iki ziyaret arasının zincir medyanı {sayi(v['medyan_aralik'])} gün")
    print(f"  geçmişte gelen müşteri {sayi(g['musteri'])} ({sayi(g['musteri'] / 1e3)} bin); sonraki yıl gelmeyen {sayi(g['gelmeyen'])} ({yuzde(g['gelmeyen'] / g['musteri'])})")
    print(f"  geçmiş harcama (net) {milyon(g['net'])} milyon TL ({sayi(g['net'] / 1e9, 1)} milyar); gelmeyenlerin {milyon(g['gelmeyen_net'])} milyon TL "
          f"({sayi(g['gelmeyen_net'] / 1e9, 1)} milyar; {yuzde(g['gelmeyen_net'] / g['net'])})")
    print(f"  tek ziyaretli müşteri payı {yuzde(g['tek'] / g['musteri'])}; gelmeyenlerin {yuzde(g['tek_gelmeyen'] / g['gelmeyen'])}'i tek ziyaretli")
    print(f"  en çok harcayan %10 müşterinin harcama payı {yuzde(g['ust10_pay'])}")
    for ad, s in (("net", "geçmiş harcama (TL)"), ("agac", "gelmeme olasılığı, karar ağaçları"), ("olasilik", "gelmeme olasılığı, klasik model")):
        x, y = g["yayilim"][ad]
        print(f"  {s}: 10. yüzdelik {sayi(x, 0 if ad == 'net' else 2)}, 90. yüzdelik {sayi(y, 0 if ad == 'net' else 2)}, oranı {sayi(y / x)} kat")
    print("\n  HAKEM: gelmeyenler gerçekte ne yaptı?")
    t = g["gelmeyen"]
    tablo(["", "kişi", "gelmeyenlerin payı"],
          [["karar gününde zaten bırakmış", sayi(g["h_gelmedi_birakti"]), yuzde(g["h_gelmedi_birakti"] / t)],
           ["yıl içinde bırakmış", sayi(g["h_gelmedi_birakacak"]), yuzde(g["h_gelmedi_birakacak"] / t)],
           ["bırakmamış, kimlikli gelmemiş", sayi(g["h_gelmedi_kaldi"]), yuzde(g["h_gelmedi_kaldi"] / t)],
           ["  bunlardan kartsız gelmiş olan", sayi(g["h_gelmedi_kaldi_kartsiz"]), yuzde(g["h_gelmedi_kaldi_kartsiz"] / t)]])
    print(f"  karar gününde bırakmış müşteri {sayi(g['h_birakti'])} ({yuzde(g['h_birakti'] / g['musteri'])}); "
          f"geldikten sonra yıl içinde bırakan {sayi(g['h_geldi_birakacak'])}")


def kural(a):
    bolum("KURAL", "X gündür gelmeyen gitmiştir. Yanlış alarm = etiketlenip sonraki yıl gelen. Yakalanan = gelmeyenlerin etiketlenen payı.")
    tablo(["eşik (gün)", "etiketlenen", "bin", "yanlış alarm", "yakalanan", "hakem: gerçekten bırakmış", "dönenin harcaması (mn TL)"],
          [[r["gun"], sayi(r["etiket"]), sayi(r["etiket"] / 1e3), yuzde(r["yanlis"]), yuzde(r["yakalanan"]), yuzde(r["h_birakti"]),
            milyon(r["donen_net"])] for r in a["kural"]["esik"]])
    print("\n  AYNI SESSİZLİK, GEÇMİŞTEKİ ZİYARET SAYISINA GÖRE: sonraki yıl gelenlerin payı (parantezde kişi)")
    h = lambda r, k: f"{yuzde(r[k])} ({sayi(r[k + '_kisi'])})" if r[k + "_kisi"] >= 100 else "–"
    tablo(["sessizlik (gün)", "1 ziyaret", "2–4", "5–9", "10+"],
          [[f"{r['alt']}–{r['ust'] - 1}", *(h(r, k) for k in ("tek", "az", "orta", "cok"))] for r in a["kural"]["donus"]])
    print("\n  HAKEM: aynı hücrelerde karar gününde bırakmış olanların payı")
    b = lambda r, k: yuzde(r[k + "_birakti"]) if r[k + "_kisi"] >= 100 else "–"
    tablo(["sessizlik (gün)", "1 ziyaret", "2–4", "5–9", "10+"],
          [[f"{r['alt']}–{r['ust'] - 1}", *(b(r, k) for k in ("tek", "az", "orta", "cok"))] for r in a["kural"]["donus"]])


def yontem(a):
    bolum("YÖNTEM", "AUC: rastgele bir gelmeyenin puanı, rastgele bir gelenden yüksek çıkma payı (0,5 yazı tura, 1 kusursuz).",
          "en riskli %10 = en yüksek puanlı onda birin sonraki yıl gelmeme payı.")
    y = a["yontem"]
    tablo(["yöntem", "AUC", "100 çiftte", "AUC, 5+ ziyaretli", "en riskli %10 gelmeme", "AUC, hakem: bırakmış"],
          [[YONTEM_ADI[k], sayi(v["auc"], 3), sayi(100 * v["auc"]), sayi(v["auc5"], 3), yuzde(v["ust10"]),
            sayi(v["auc_birakti"], 3) if v["auc_birakti"] else "–"] for k, v in y.items()])
    r, al, s, b = a["bilgi"]["pareto"]
    print(f"  klasik modelin parametreleri: r {sayi(r, 2)}, alfa {sayi(al, 2)}, s {sayi(s, 2)}, beta {sayi(b, 2)} (ay)")
    print("\n  KALİBRASYON: olasılığa göre on eşit dilim, söylenen → gerçekleşen gelmeme payı")
    tablo(["dilim", *(YONTEM_ADI[k] for k in ("olasilik", "lojistik", "agac"))],
          [[i + 1, *(f"{yuzde(y[k]['kalibrasyon'][i][0])} → {yuzde(y[k]['kalibrasyon'][i][1])}" if i < len(y[k]["kalibrasyon"]) else "–"
                     for k in ("olasilik", "lojistik", "agac"))] for i in range(10)])


def kararlilik(a):
    k = a["kararlilik"]
    bolum("KARARLILIK", "Beş karar günü, 180 gün ufuk; öğrenme 180 gün öncesinden. Üstte AUC, altta 50 bin kişilik listede gelmeyenlerin harcaması (mn TL).")
    ys = list(k[0]["auc"])
    tablo(["karar günü", "gelmeyen", *(YONTEM_ADI[y] for y in ys)],
          [[r["T"], yuzde(r["gelmedi"]), *(sayi(r["auc"][y], 3) for y in ys)] for r in k])
    print()
    ls = list(k[0]["liste"])
    tablo(["karar günü", *(LISTE_ADI[x] for x in ls)], [[r["T"], *(milyon(r["liste"][x]) for x in ls)] for r in k])
    for x, y in (("sessizlik_x", "kural_harcama"), ("agac_x", "sessizlik_x"), ("agac_x", "olasilik_x")):
        f = [r["liste"][x] / r["liste"][y] - 1 for r in k]
        print(f"  {LISTE_ADI[x]} − {LISTE_ADI[y]}: {', '.join(yuzde(v, 1, True) for v in f)}; {sum(v > 0 for v in f)}/{len(f)} günde önde")


def liste(a):
    taban = a["liste"][str(LISTE)]["kural_harcama"]["gelmeyen_net"]
    bolum("LİSTE", "Manşet: listedeki, sonraki yıl gelmeyen müşterilerin geçmiş net harcaması. Dönen = kimse aramadan sonraki yıl gelen.")
    for n in LISTELER:
        l = a["liste"][str(n)]
        t = l["kural_harcama"]["gelmeyen_net"]
        print(f"\n  {sayi(n)} kişilik liste")
        tablo(["liste", "gelmeyen", "pay", "dönen", "pay", "gelmeyenin harcaması (mn TL)", "tabana göre", "dönenin sonraki harcaması (mn TL)",
               "medyan sessizlik", "ort. ziyaret"],
              [[LISTE_ADI[k], sayi(v["gelmeyen"]), yuzde(v["gelmeyen"] / v["kisi"]), sayi(v["donen"]), yuzde(v["donen"] / v["kisi"]),
                milyon(v["gelmeyen_net"], 1), yuzde(v["gelmeyen_net"] / t - 1, 0, True), milyon(v["donen_sonra"], 1), sayi(v["sessizlik"]),
                sayi(v["ziyaret"], 1)] for k, v in l.items()])
    r = a["liste"]["rastgele"]
    print(f"\n  rastgele {sayi(LISTE)} kişi: gelmeyen {yuzde(r['gelmeyen'] / r['kisi'])}, harcaması {milyon(r['gelmeyen_net'], 1)} milyon TL")
    l = a["liste"][str(LISTE)]
    s, g, b, k = (l[x]["gelmeyen_net"] for x in ("sessizlik_x", "agac_x", "bilen_x", "kural_uzun"))
    print(f"  tabandan sessizlik x harcamaya {milyon(s - taban, 1)} milyon TL; oradan ağaca {milyon(g - s, 1)} milyon TL ({yuzde(g / s - 1, 0, True)})")
    print(f"  en uzun sessizden tabana (yalnız parayla sıralamak) {milyon(taban - k, 1)} milyon TL, {sayi(taban / k, 1)} kat")
    print(f"  sonucu bilen listeye göre: taban {yuzde(taban / b)}, sessizlik x harcama {yuzde(s / b)}, ağaç x harcama {yuzde(g / b)}")
    bb = a["liste"]["bugunu_bilen"]
    print(f"  karar gününde kimin bıraktığını bilen (geleceği bilmeyen) liste {milyon(bb, 1)} milyon TL: ağaç listesinin sonucu bilene farkının "
          f"{yuzde((bb - g) / (b - g))}'i bugünü, kalanı geleceği bilmemekten")
    for ad, v in a["liste"]["ortak"].items():
        x, y = ad.split(", ")
        print(f"  ortak müşteri: {LISTE_ADI[x]} ile {LISTE_ADI[y]} {sayi(v)} ({yuzde(v / LISTE)})")
    print(f"\n  HAKEM, {sayi(LISTE)} kişilik liste: kim bu insanlar?")
    tablo(["liste", "karar gününde bırakmış", "yıl içinde bırakacak (gelmeyen)", "bırakmamış ama gelmemiş", "bırakmışların harcaması (mn TL)"],
          [[LISTE_ADI[k], yuzde(v["h_birakti"] / v["kisi"]), yuzde(v["h_gelmedi_birakacak"] / v["kisi"]), yuzde(v["h_gelmedi_kaldi"] / v["kisi"]),
            milyon(v["h_birakti_net"], 1)] for k, v in l.items()])


def basabas(a):
    bolum("BAŞABAŞ", f"Kupon varsayımdır; veride kampanya yok. Katkı oranı {yuzde(a['katki'])} (son 365 günün net satışı − alış maliyeti, bütün zincir).",
          "Gereken pay = gelmeyecek müşterilerin yüzde kaçı dönerse kampanya kendini öder. Kendiliğinden dönen de kuponu kullanır.")
    l = a["liste"][str(LISTE)]
    ks = list(next(iter(a["basabas"].values())))
    tablo(["liste", "dönenin yıllık harcaması (TL)", *(f"kupon {k} TL" for k in ks), f"boşa kupon, {KUPON} TL (mn TL)"],
          [[LISTE_ADI[x], sayi(l[x]["donen_ort"]), *(yuzde(v[k], 1) if v[k] != float("inf") else "–" for k in ks),
            milyon(l[x]["donen"] * KUPON, 1)] for x, v in a["basabas"].items() if x not in ("bilen_x",)])
    v = l["sessizlik_x"]
    k = a["katki"] * v["donen_ort"]
    print(f"\n  sessizlik x harcama: dönen bir müşterinin yıllık katkısı {sayi(k)} TL; kupon {KUPON} TL")
    for c in ks:
        g = a["basabas"]["sessizlik_x"][c] * v["gelmeyen"]
        print(f"  kupon {c} TL: başabaş için {sayi(g)} ek müşteri; listenin bütününde dönme payı {sayi(100 * g / LISTE, 1)} puan artmalı "
              f"({yuzde(v['donen'] / LISTE, 1)} → {yuzde((v['donen'] + g) / LISTE, 1)})")


def kontrol(a):
    bolum("KONTROL", "sessizlik x harcama listesi, hiçbir kampanya yokken. Listeden rastgele bir grup ayrılır, dönme payı kalanla karşılaştırılır (1.000 çekiliş).")
    k = a["kontrol"]
    v = a["liste"][str(LISTE)]["sessizlik_x"]
    print(f"  kimse aramadan dönen {yuzde(k[0]['pay'])}: {sayi(v['donen'])} kişi, sonraki yıl {milyon(v['donen_sonra'], 0)} milyon TL")
    tablo(["ayrılan grup", "farkın %95 aralığı (puan)"],
          [[sayi(r["grup"]), f"{sayi(100 * r['alt'], 1, True)} … {sayi(100 * r['ust'], 1, True)}"] for r in k])


def neden(a):
    i = a["iade"]
    bolum("NEDEN", "İADE: geçmişte en az bir iadesi olan ile hiç olmayan. bırakan = hakem: karar gününde ya da yıl içinde bırakmış.")
    tablo(["", "iade eden", "etmeyen"],
          [["müşteri", sayi(i["ham"]["kisi"]["True"]), sayi(i["ham"]["kisi"]["False"])],
           ["ortalama ziyaret", sayi(i["ham"]["ziyaret"]["True"], 1), sayi(i["ham"]["ziyaret"]["False"], 1)],
           ["sonraki yıl gelmeyen", yuzde(i["ham"]["gelmedi"]["True"]), yuzde(i["ham"]["gelmedi"]["False"])],
           ["hakem: bırakan", yuzde(i["ham"]["birakan"]["True"]), yuzde(i["ham"]["birakan"]["False"])]])
    print("\n  aynı ziyaret sayısında")
    tablo(["ziyaret", "gelmeyen: iade eden", "etmeyen", "fark (puan)", "bırakan: iade eden", "etmeyen"],
          [[f"{g['ziyaret']}{'+' if g['ziyaret'] == 8 else ''}", yuzde(g["gelmedi_1"]), yuzde(g["gelmedi_0"]),
            sayi(100 * (g["gelmedi_1"] - g["gelmedi_0"]), 1, True), yuzde(g["birakan_1"]), yuzde(g["birakan_0"])] for g in i["grup"]])
    print("\n  sabit tutulan → iade edenin farkı (puan; ağırlık iade edenlerin dağılımı)")
    print(f"  hiçbiri: gelmeyen {sayi(100 * (i['ham']['gelmedi']['True'] - i['ham']['gelmedi']['False']), 1, True)}, "
          f"bırakan {sayi(100 * (i['ham']['birakan']['True'] - i['ham']['birakan']['False']), 1, True)}")
    for ad, v in i["sabit"].items():
        print(f"  {ad}: gelmeyen {sayi(100 * v['gelmedi'], 1, True)}, bırakan {sayi(100 * v['birakan'], 1, True)}")
    print("  üretecin kuralı: iadeden sonraki 90 gün aylık bırakma olasılığı 1,2 katına çıkar (yüzde 20 fazla)")
    print("\n  KAPANAN MAĞAZA: kapanıştan önceki 365 günde en çok gittiği mağaza orası olan müşteriler, sonraki 365 gün")
    for m, v in a["kapanis"].items():
        print(f"\n  {m} ({v['sehir']})")
        tablo(["müşteri", "kişi", "hiç gelmedi", "önceki yıl online", "sonraki yıl online", "mağazaya geldi", "hakem: önceden bırakmış", "hakem: yıl içinde bırakmış",
               "hakem: bırakmamış ama gelmemiş"],
              [[g["grup"], sayi(g["kisi"]), *(yuzde(g[k]) for k in ("gelmedi", "onl_once", "onl", "mag", "once_birakti", "birakti", "kaldi_gelmedi"))] for g in v["grup"]])
        k, o = (next(g for g in v["grup"] if g["grup"] == ad) for ad in ("kapanan", "öteki şehirler"))
        f = {s: 100 * (k[s] - o[s]) for s in ("gelmedi", "kaldi_gelmedi")}
        print(f"  kapanan − öteki şehirler: gelmeyen {sayi(f['gelmedi'], 0, True)} puan; bunun {sayi(f['kaldi_gelmedi'], 0, True)} puanı bırakmamış, "
              f"{sayi(f['gelmedi'] - f['kaldi_gelmedi'], 0, True)} puanı bırakmış müşteri")
        print(f"  gelmeyenler içinde hakeme göre bırakmış olan: {', '.join(g['grup'] + ' ' + yuzde(g['gelmeyende_birakan']) for g in v['grup'])}; "
              f"bütün müşterilerde bırakan: {', '.join(g['grup'] + ' ' + yuzde(g['birakan']) for g in v['grup'])} "
              f"(kapanan − öteki şehirler {sayi(100 * (k['birakan'] - o['birakan']), 0, True)} puan)")
    print("\n  M004'ün önceki yılı 260 gündür (yayımlanan veri 2023-01-01'de başlar). M005 (2025-02-03) kapanışının sonraki yılı veride tamamlanmaz, ölçülmedi.")


def sahne(a):
    s = a["sahne"]
    bolum("SAHNE", f"Ece'nin listesi: {KURAL_GUN} gündür gelmeyen {sayi(s['etiket'])} müşteri ({sayi(s['etiket'] / 1e3)} bin).")
    for ad, k in (("sık gelen", "sik"), ("seyrek gelen", "seyrek")):
        m = s[k]
        print(f"  {ad} (aday {sayi(s[k + '_aday'])}): K{m['no']:07d}, {m['ziyaret']} ziyaret, {m['sessizlik']} gündür yok, ilk-son arası {m['ilk_son']} gün (ortalama {sayi(m['ilk_son'] / (m['ziyaret'] - 1))} günde bir), "
              f"harcama {sayi(m['net'])} TL; sonraki yıl {len(m['sonra'])} ziyaret")
        if m["sonra"]:
            print(f"    karar gününden {(date.fromisoformat(m['sonra'][0]) - date.fromisoformat('2024-12-31')).days} gün sonra geldi")
        print(f"    ziyaretler {', '.join(m['gunler'])}; sonra {', '.join(m['sonra']) or 'yok'}")
        p = s[k + "_profil"]
        print(f"    aynı profildeki {sayi(p['kisi'])} müşterinin sonraki yıl geleni {yuzde(p['donen'])}")
        print(f"    gelmeme olasılığı: klasik model {yuzde(m['olasilik'])}, karar ağaçları {yuzde(m['agac'])}")
    k = s["kars"]
    print(f"  Kars mağazasının müşterisi: geçmişte gelen {sayi(k['gelen'])}, listede {sayi(k['listede'])}, sonraki yıl gelmeyen {sayi(k['sonra_gelmeyen'])}; "
          f"listedekilerin hakeme göre bırakmış olanı {sayi(k['listede_birakti'])}")


def demo(a):
    bolum("DEMO", "Yöntem × liste boyu (senaryolar.py bu tablodan yazar).")
    tablo(["liste", "boy", "gelmeyen", "dönen", "gelmeyenin harcaması (mn TL)", "medyan sessizlik"],
          [[LISTE_ADI[y], sayi(n), sayi(v["gelmeyen_kisi"]), sayi(v["donen_kisi"]), sayi(v["gelmeyen_harcama_mtl"], 1), sayi(v["medyan_sessizlik"])]
           for (y, n), v in demo_satirlari(a).items()])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = oku()
    print("MÜŞTERİ TERK TAHMİNİ — rapor (Lumoda v4 CRM, yayımlanan tablolar; hakem = üretecin gizli kaydı)")
    for f in (veri, kural, yontem, kararlilik, liste, basabas, kontrol, neden, sahne, demo):
        f(a)

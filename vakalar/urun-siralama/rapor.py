"""Rapor: `cikti/analiz.json` → düz metin.

    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
"""

from __future__ import annotations

import json
import sys

from urun_siralama.sabitler import CIKTI, KOLLAR, MANSET

AD = {"lumoda": "Lumoda (son 7 günün satışı)", "rastgele": "zar", "tiklama": "son 7 günün tıklaması", "oran": "tıklama ÷ gösterim, 28 gün",
      "duzeltilmis": "DÜZELTİLMİŞ İLGİ (manşet)", "kesif": "düzeltilmiş ilgi + keşif", "agac": "düzeltilmiş ilgi + ağaç modeli",
      "yer_ayir": "Lumoda + yeni ürüne yer (ucuz çözüm)", "lumoda_bedenli": "Lumoda + bedeni kırık olan sona (ucuz çözüm)",
      "duzeltilmis_bedenli": "düzeltilmiş ilgi × beden payı", "fermuar": "FERMUAR (öneri adayı, denemeden sonra eklendi)",
      "fermuar_tiklama": "fermuar, düzeltmesiz: 7 günün tıklaması (kontrol, bütün kolların denemesinden sonra eklendi)",
      "fermuar_bedenli": "fermuar × beden payı (kontrol, bütün kolların denemesinden sonra eklendi)", "carpim": "ilgi × satış (denemeden sonra eklendi)", "kahin": "gizli ilgi (tavan)", "kahin_bedenli": "gizli ilgi × beden payı (tavan)"}


def s(x, n=1, isaret=False):
    if abs(x) < 0.5 / 10 ** n:
        x = 0.0
    t = f"{abs(x):,.{n}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return ("−" if x < 0 else "+" if isaret and x > 0 else "") + t


def y(x, n=1, isaret=False):
    t = s(x, n, isaret)
    return (t[0] + "%" + t[1:]) if t[0] in "−+" else "%" + t


def ara(o, n=1, bic=s, **k):
    return f"{bic(o['medyan'], n, **k)} [{bic(o['en_az'], n, **k)} … {bic(o['en_cok'], n, **k)}]"


def liste_adi(l):
    p = l.split(":")
    return f"{p[2]} {p[1]}".replace(" & ", " ve ") if p[0] == "kategori" else f"arama: {p[1]}"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = json.loads((CIKTI / "analiz.json").read_text(encoding="utf-8"))
    K = a["kol"]
    p = print
    p("ÜRÜN SIRALAMA — rapor\n")
    if "denetim" in a:
        p(f"Motor yayımlanan listeyi satır satır yeniden üretiyor: {s(a['denetim']['satir'], 0)} satır, {a['denetim']['fark']} fark.")
    p(f"Ölçüm: iki yıl, {a['trafik']['gun']} gün, günde ortalama {s(a['trafik']['goruntuleme_gun'], 0)} liste görüntülemesi (kategori ve arama).")
    p("Tıklama = 100 liste görüntülemesi başına beklenen tıklama (gizli ilgi, Lumoda'nın liste trafiği). Satış bu veride sıralamadan etkilenmez; para iddiası yok.\n")

    p("SIRANIN PAYI\n============")
    e = a["egri"]
    p("1. sıra = 1. ham: tıklama ÷ gösterim; düzeltilmiş: aynı ürün, aynı gün, iki liste; gizli: üretecin eğrisi.")
    p(f"  {'sıra':>5} {'ham':>7} {'düzeltilmiş':>12} {'gizli':>7}")
    for i in (1, 2, 3, 5, 8, 10, 15, 20, 24, 30, 33, 40, 48):
        p(f"  {i:>5} {s(e['ham'][i-1], 3):>7} {s(e['duzeltilmis'][i-1], 3):>12} {s(e['gizli'][i-1], 3):>7}")
    p(f"  Düzeltilmiş eğrinin gizliden en büyük sapması {y(e['sapma_en_cok_yuzde'])}.")
    p(f"  1. sıra 10. sıranın {s(1 / e['duzeltilmis'][9])} katı, 33. sıranın {s(1 / e['duzeltilmis'][32])} katı, 48. sıranın {s(1 / e['duzeltilmis'][47])} katı görülüyor (ham: {s(1 / e['ham'][9])} / {s(1 / e['ham'][32])} / {s(1 / e['ham'][47])}).")
    p("  Kategori listelerinde tıklamanın payı: ilk 5 sıra " + y(a["sira_payi"]["5"], 0) + ", ilk 10 " + y(a["sira_payi"]["10"], 0) + ", ilk 24 " + y(a["sira_payi"]["24"], 0) + ".\n")

    z = a["iki_liste"]
    p(f"  Öğrenme yılında {s(z['urun_gun'], 0)} ürün-gün iki listede birden; {s(z['ayni_sira'], 0)}'inde sıra da aynı. Aynı sırada yüz gösterimde tıklama: kategori {s(z['kategori'], 2)}, arama {s(z['arama'], 2)} (oran {s(z['arama_bolu_kategori'], 3)}).")
    p(f"  İki listede birden duran ürün-günlerin {y(z['farkli_sira_arama_ustte'], 0)}'inde arama sırası daha üstte.\n")

    p("KOLLAR\n======")
    p("Beş tıklama akışının medyanı [en az … en çok]. ilk 10'da satış: o gün online satılan adedin yüzde kaçı kategori listesinin ilk 10 sırasındaki üründendi.")
    p(f"  {'kol':<48} {'tıklama':>8} {'Lumoda farkı':>26} {'artı':>5} {'tavan payı':>10} {'ilk 10 satış':>12} {'ilk 5':>7} {'ilk 24':>7} {'bedenli tıklama':>15} {'fark':>8} {'bedensiz':>9} {'yeni ürün':>9} {'yeni farkı':>10}")
    for k in KOLLAR:
        v = K[k]
        p(f"  {AD[k]:<48} {s(v['tpg']['medyan']):>8} {ara(v['fark'], 1, y, isaret=True):>26} {v['fark']['arti']}/5 {y(v['tavan_payi']['medyan'], 0):>10} {y(v['gorunen']['10']['medyan']):>12}"
          f" {y(v['gorunen']['5']['medyan']):>7} {y(v['gorunen']['24']['medyan']):>7} {s(v['bedenli']['medyan']):>15} {y(v['bedenli_fark']['medyan'], 1, True):>8} {s(v['bedensiz']['medyan']):>9} {s(v['yeni']['medyan']):>9} {y(v['yeni_fark']['medyan'], 0, True):>10}")
    p("  tavan payı: Lumoda ile tavan arasındaki farkın kapanan kısmı. bedensiz: tıklananın bedenlerinden depoda bulunmayanların payı kadar tıklama. yeni ürün: ilk 28 gününü yaşayan Collection ürünleri.\n")
    f, L = K["fermuar"], K["lumoda"]
    for k in ("duzeltilmis", "tiklama", "fermuar", "fermuar_tiklama", "fermuar_bedenli", "carpim", "rastgele"):
        v = K[k]
        p(f"  {AD[k]}: ilk 10'da satış Lumoda'dan {s(v['gorunen']['10']['medyan'] - L['gorunen']['10']['medyan'], 1, True)} puan; bedensiz tıklama payı {y(100 * v['bedensiz']['medyan'] / v['tpg']['medyan'])}")
    p(f"  Lumoda: bedensiz tıklama payı {y(100 * L['bedensiz']['medyan'] / L['tpg']['medyan'])}; düzeltilmiş ilgi × beden payı: {y(100 * K['duzeltilmis_bedenli']['bedensiz']['medyan'] / K['duzeltilmis_bedenli']['tpg']['medyan'])}\n")

    p("  Yarıyıl yarıyıl tıklama farkı (Lumoda'ya göre) ve ilk 10'da satış:")
    p(f"  {'kol':<48} " + " ".join(f"{x + '. yarıyıl':>20}" for x in "1234"))
    for k in KOLLAR:
        p(f"  {AD[k]:<48} " + " ".join(f"{y(K[k]['yariyil'][x]['medyan'], 1, True) + ' / ' + y(K[k]['yariyil10'][x]['medyan'], 0):>20}" for x in "1234"))
    p(f"  Hüküm ({AD[MANSET]}): beş akışın beşi ve dört yarıyılın dördü artı → {'TUTTU' if a['hukum'] else 'TUTMADI'}\n")
    p("  Yeni ürün dışındakilerin tıklaması (100 listede): " + "; ".join(f"{AD[k]} {s(K[k]['oteki']['medyan'])} ({y(K[k]['oteki_fark']['medyan'], 1, True)}), yeni ürünün eklediği {s(K[k]['yeni']['medyan'] - K['lumoda']['yeni']['medyan'], 1, True)}" for k in ("lumoda", "yer_ayir", "duzeltilmis", "fermuar", "carpim")))
    p("  Liste türü (tıklama farkı): " + "; ".join(f"{AD[k]}: kategori {y(K[k]['tur']['kategori']['medyan'], 1, True)}, arama {y(K[k]['tur']['arama']['medyan'], 1, True)}" for k in ("duzeltilmis", "fermuar", "carpim", "yer_ayir")) + "\n")

    p("  Aynı akışta iki kolun farkı:")
    for c, v in a["cift"].items():
        x, z = c.split(" − ")
        p(f"    {AD[x]} − {AD[z]}: tıklama {ara(v['tpg'], 1, y, isaret=True)}, {v['tpg']['arti']}/5; bedenli tıklama {y(v['bedenli']['medyan'], 1, True)}, {v['bedenli']['arti']}/5; yeni ürün {y(v['yeni']['medyan'], 1, True)}, {v['yeni']['arti']}/5")

    p("\nYENİ ÜRÜN\n=========")
    p("Collection ürününün çıkışından sonraki günlere göre: tıklaması, gizli ilgiyi bilen sıranın yüzde kaçı; ortanca kategori sırası (akış 0).")
    yas = ["0-2", "3-6", "7-13", "14-27"]
    p(f"  {'kol':<48} " + " ".join(f"{'gün ' + x:>14}" for x in yas) + "   listeye giremediği gün   ilk 5'te günde değişen")
    for k in KOLLAR:
        v = K[k]
        p(f"  {AD[k]:<48} " + " ".join(f"{y(v['yas_kahine_gore'][x]['medyan'], 0) + ' / ' + s(v['sira']['yeni_ortanca_sira'][x], 0):>14}" for x in yas)
          + f" {y(v['sira']['yeni_gorunmeyen_yuzde']):>14} {s(v['sira']['ilk5_degisen'], 2):>12}")
    p("  listeye giremediği gün: ilk 28 gününü yaşayan ürünün, satışta ve depoda olduğu hâlde kategori listesinin 48 sırasına giremediği günlerin payı.")
    p(f"  Bütün ürünlerde {s(L['sira']['uygun_gun'], 0)} uygun ürün-günün {s(L['sira']['gorunmeyen_gun'], 0)}'i ({y(L['sira']['gorunmeyen_yuzde'])}) listeye sığmıyor; bu sayı listenin boyundan gelir, sıralamayla değişmez.")

    p("\nÇOK TIKLANAN, ÇOK SATAN\n=======================")
    t = a["tiklama_satis"]
    p("Yayımlanan kayıt, ölçüm dönemi. 100 tıklamada alınan adet: " + ", ".join(f"{k} {s(v)}" for k, v in t["yuz_tiklamada_alim"].items()) + f"; hepsi {s(t['genel'])}.")
    p(f"  En az 1.000 tıklama almış {s(t['urun'], 0)} üründe: onda biri {s(t['alim_dagilim']['10'])} ve altında, ortancası {s(t['alim_dagilim']['50'])}, onda biri {s(t['alim_dagilim']['90'])} ve üstünde.")
    p(f"  {'liste':<26} {'ürün':>5} {'satış hızı ~ ilgi sıra uyumu':>30} {'iki ilk 10’un ortak ürünü':>26}")
    for l, v in t["uyum"].items():
        p(f"  {liste_adi(l):<26} {v['n']:>5} {s(v['uyum'], 2, True):>30} {t['ilk10_ortak'][l]:>26}")

    p("\nSAHNE\n=====")
    q = a["sahne"]
    p(f"{q['urun']}; {liste_adi(q['kategori'])} ve {q['arama']}; yayımlanan kayıt.")
    p(f"  {'gün':>4} {'kategori sırası':>16} {'tıklama':>8} {'gösterim':>9} {'yüzde':>7} {'arama sırası':>13} {'tıklama':>8} {'gösterim':>9} {'yüzde':>7} {'satılan':>8} {'depoda beden':>13}")
    for g in q["gunler"]:
        c, d = g["kategori"], g["arama"]
        x = lambda v: (f"{v['sira']}/{v['uzunluk']}", s(v["tiklama"], 0), s(v["gosterim"], 0), y(100 * v["tiklama"] / v["gosterim"])) if "sira" in v else ("listede yok", "", "", "")
        p("  {:>4} {:>16} {:>8} {:>9} {:>7} {:>13} {:>8} {:>9} {:>7} {:>8} {:>13}".format(g["gun"], *x(c), *x(d), s(g["online_satis"], 0), y(g["beden"], 0)))
    for ad, l in (("kategori", "kategori"), ("arama", "arama")):
        for n in (7, 14):
            v = [g[l] for g in q["gunler"][:n] if "sira" in g[l]]
            T, G = sum(x["tiklama"] for x in v), sum(x["gosterim"] for x in v)
            p(f"  ilk {n} gün {ad}: {len(v)} gün listede, tıklama {s(T, 0)}, gösterim {s(G, 0)}, {y(100 * T / G)}")
    p(f"  İlk iki haftada {liste_adi(q['kategori'])} listesinin üstü ve etek; ilgi = tıklama ÷ (gösterim × sıranın payı), 100'de; listenin ortalaması {s(100 * q['liste_ilgi_ortalamasi'])}:")
    for r in q["ilk_iki_hafta"]:
        p(f"    ortanca sıra {s(r['sira'], 1):>5}  {r['ad']:<60} kategoride tıklama {s(r['tiklama'], 0):>7}  online satılan {s(r['online_satis'], 0):>6}  ilgi {s(100 * r['ilgi']):>6}  ilgi sırası {r['ilgi_sirasi']}")
    t = a["liste_turleri"]
    p(f"  Etek ilk iki haftada ayrıca `yeni gelenler` sayfasında ortanca {s(t['sahne_sira'], 0)}. sırada, {s(t['sahne_tiklama'], 0)} tıklama. Bu sayfanın sırası bütün kollarda aynıdır, tıklama ölçüsüne girmez.")
    p("  Yayımlanan kayıtta tıklamanın listelere dağılımı: " + ", ".join(f"{k.replace('_', ' ')} {y(v)}" for k, v in sorted(t["pay"].items(), key=lambda x: -x[1])) + ".")
    p("  Eteğin kategori sırası, gün gün (akış 0): ")
    for k, v in q["kol_sira"].items():
        p(f"    {AD[k]:<48} " + " ".join(f"{x if x else '–':>3}" for x in v))

    p("  14. günde listenin ilk yirmisi (akış 0):")
    for i in range(20):
        p(f"    {i + 1:>2}  " + " | ".join(f"{v[i]:<62}" for v in q["liste14"].values()))
    for k, v in q["liste14"].items():
        n = next((i + 1 for i, x in enumerate(v) if x.endswith("*")), None)
        p(f"    * {q['pantolon']['ad']} (yukarıdaki {s(q['pantolon']['tiklama'], 0)} tıklamalı ürün), {AD[k]}: {n if n else 'listede yok'}")

    p("\nCANLI DENEY\n===========")
    d = a["deney"]
    p(f"Olay kaydı ({s(d['gun'], 0)} gün): günde {s(d['oturum_gun'], 0)} ziyaret, ziyaret başına {s(d['goruntuleme'] / d['oturum'])} liste; ziyaretlerin {y(100 * d['siparis_orani'])}'i siparişle bitiyor.")
    p(f"Ziyaret başına ciro siparişle biten ziyaret payından daha oynaktır: aynı göreli fark {s(d['ciro_kat'])} kat ziyaret ister (siparişlerin {y(100 * d['sepet_iade_tam'])}'i bütünüyle iade).")
    p("Siparişle biten ziyaret payındaki bir farkı görmek için gereken süre; site iki yarıya bölünüyor, %80 güç, %5 yanılma:")
    for f_ in (1, 2, 5, 10):
        v = d[f"fark_{f_}"]
        p(f"  göreli %{f_} fark: yarı başına {s(v['oturum_kol'], 0)} ziyaret, {s(v['gun'], 1)} gün; ölçü ziyaret başına ciro (iadesi düşülmüş) olursa {s(v['ciro_gun'], 1)} gün")

    p("\nDEMO\n====")
    p(f"  {'liste':<26} {'kol':<48} {'tıklama':>8} {'fark %':>7} {'ilk 10 satış %':>14} {'bedenli':>8}")
    for r in demo(a):
        p(f"  {r['liste']:<26} {AD[r['kol']]:<48} {s(r['tiklama_100']):>8} {s(r['tiklama_farki_yuzde'], 0, True):>7} {s(r['ilk10_satis_yuzde'], 0):>14} {s(r['bedenli_tiklama_100']):>8}")


DEMO_KOL = ["lumoda", "tiklama", "duzeltilmis", "fermuar", "fermuar_bedenli", "carpim"]


def demo(a: dict) -> list[dict]:
    out = []
    for l in a["tiklama_satis"]["uyum"]:
        for k in DEMO_KOL:
            v = a["kol"][k]["liste"][l]
            out.append({"liste": liste_adi(l), "kol": k, "tiklama_100": round(v["tpg"]["medyan"], 1), "tiklama_farki_yuzde": round(v["fark"]["medyan"]) + 0,
                        "ilk10_satis_yuzde": round(v["ilk10"]["medyan"]), "bedenli_tiklama_100": round(v["bedenli"]["medyan"], 1)})
    return out


if __name__ == "__main__":
    main()

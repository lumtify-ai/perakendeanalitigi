"""Rapor: `cikti/analiz.json` → düz metin (veri okumaz).

    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
"""

from __future__ import annotations

import json
import sys

from ltv.sabitler import BEDELLER, BEKLE, CIKTI, HEDIYELER

AD = {"zar": "zar", "sepet": "ilk sepetin tutarı (TABAN)", "sepet_katki": "ilk sepetin katkısı", "parca": "parça sayısı", "pahali": "en pahalı parça (ucuz çözüm)", "premium": "premium mu, sonra tutar (sonra)",
      "tablo": "TABLO: segment × indirim (manşet)", "agac": "ağaç modeli", "gizli": "ağaç + gizli tip ve hız (hakem)", "bilen": "sonucu bilen",
      "harcama": "o güne kadarki harcama", "tablo_geldi": "tablo × yeniden geldi mi", "aynen": "ilk yıl aynen tekrar eder", "oran": "ilk yıl × zincirin elde tutma payı",
      "klasik": "klasik model (Pareto/NBD)",
      "oran_sepetsiz": "ilk sepetsiz ilk yıl × elde tutma (sonra)"}
SEG = {"giris": "giriş", "orta": "orta", "premium": "premium"}
TIP = {"aile_alisverisci": "aile alışverişçisi", "gelip_gecen": "gelip geçen", "indirim_avcisi": "indirim avcısı", "klasik_temelci": "klasik temelci",
       "online_tutkunu": "online tutkunu", "premium_sadik": "premium sadık", "trend_avcisi": "trend avcısı"}


def s(x, n=0, isaret=False):
    if abs(x) < 0.5 / 10 ** n:
        x = 0.0
    t = f"{abs(x):,.{n}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return ("−" if x < 0 else "+" if isaret and x > 0 else "") + t


def y(x, n=0, isaret=False):
    """Oran (0–1) → yüzde."""
    t = s(100 * x, n, isaret)
    return (t[0] + "%" + t[1:]) if t[0] in "−+" else "%" + t


def hucre(k):
    a, b = k.split("|")[:2]
    return f"{SEG[a]}, {'indirimli' if b == 'indirimli' else 'tam fiyat'}"


def ozet(p, ad, v):
    p(f"  {ad:<34} {s(v['n']):>8} kişi  ilk sepet {s(v['sepet']):>6} TL (katkı {s(v['sepet_katki']):>6})  kalan {s(v['kalan']):>6}  ortanca {s(v['ortanca']):>6}  bir daha gelmedi {y(v['gelmedi']):>4}  ziyaret {s(v['ziyaret'], 1):>4}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = json.loads((CIKTI / "analiz.json").read_text(encoding="utf-8"))
    p = print
    w = a["pencere"]
    p("YAŞAM BOYU DEĞER — rapor\n")
    p(f"Gizli kayıt yayımlanan fişlerle birebir: {s(a['hakem']['fis'])} fiş, {a['hakem']['fark']} fark.")
    p(f"Öğrenme: {s(w['ogrenme'])} yeni müşteri; ölçüm: {s(w['olcum'])} yeni müşteri, {s(w['hafta'], 1)} hafta, haftada {s(w['olcum'] / w['hafta'])}.")
    p("Katkı = net satış − alış maliyeti, iade düşülmüş. Kalan = ilk günden sonraki 364 günün katkısı; ilk sepet içinde değil. Tutarlar TL, kişi başı.\n")

    v = a["deger"]
    p("DEĞER (bir takvim yılında gelenler, iki yıl izlendi)\n=====")
    p(f"  {s(v['n'])} kişi. İlk sepet {s(v['sepet_ciro'])} TL ciro, {s(v['sepet'])} TL katkı. 12 ay {s(v['yil1'])}, 24 ay {s(v['yil2'])}; ikinci yılın eklediği {s(v['yil2'] - v['yil1'])} ({y((v['yil2'] - v['yil1']) / v['yil2'])}), ilk sepetin payı {y(v['sepet'] / v['yil2'])}, ilk yılın payı {y(v['yil1'] / v['yil2'])}.")
    p(f"  24 ayda kasadan geçen {s(v['brut24'])}, iade {s(v['iade24'])} ({y(v['iade24'] / v['brut24'])}), net ciro {s(v['ciro24'])}, alış maliyeti {s(v['ciro24'] - v['yil2'])}, katkı {s(v['yil2'])} (net cironun {y(v['yil2'] / v['ciro24'])}'i).")
    p(f"  Ortanca {s(v['ortanca24'])}; ortalamanın altında kalan {y(v['ortalamanin_altinda'])}. Yüzdelikler: " + ", ".join(f"{k}. {s(x)}" for k, x in v["yuzdelik"].items()) + ".")
    p("  Toplam katkıdaki pay: " + ", ".join(f"en değerli %{k} → {y(x)}" for k, x in v["pay"].items()) + f". Bir daha gelmeyen: 12 ayda {y(v['gelmedi12'])}, 24 ayda {y(v['gelmedi24'])}.")
    p("  73 günlük dilimler (kişi başı katkı / o dilimde gelenlerin payı): " + "  ".join(f"{d['q'] + 1}: {s(d['katki'])} / {y(d['gelen'])}" for d in v["dilim"]) + "\n")

    p("YANILGI (sıra korelasyonu; ölçüm dönemi)\n=======")
    for k, ad in (("tutar", "ilk sepetin tutarı"), ("katki", "ilk sepetin katkısı"), ("parca", "parça sayısı"), ("pahali", "en pahalı parça")):
        x = a["yanilgi"][k]
        p(f"  {ad:<24} ilk sepet hedefin içinde {s(x['icinde'], 2)}, dışında {s(x['disinda'], 2)}")
    H = a["hucre"]
    p("  Parça sayısına göre:")
    for k, x in H["parca"].items():
        ozet(p, f"{k}{' ve üstü' if k == '5' else ''} parça", x)
    p("  Tam fiyatlı premium, parça sayısına göre:")
    for k, x in H["premium_tam_parca"].items():
        ozet(p, f"{k}{' ve üstü' if k == '3' else ''} parça", x)
    p("  Sahne:")
    ozet(p, "5+ parça, premium değil, karışık", H["sahne"]["dolu"])
    ozet(p, "tek parça, tam fiyatlı premium", H["sahne"]["tek"])
    q = H["sahne"]
    p(f"  Tek parçanın kalanı dolu sepetin {s(q['tek']['kalan'] / q['dolu']['kalan'], 1)} katı; dolu sepetin tutarı tek parçanın {s(q['dolu']['sepet'] / q['tek']['sepet'], 1)} katı.")
    p("  İlk alışverişin kanalı:")
    ozet(p, "mağaza", H["kanal"]["magaza"])
    ozet(p, "internet", H["kanal"]["online"])

    p("\nTABLO (altı hücre)\n=====")
    for d, ad in (("ogrenme", "öğrenme"), ("olcum", "ölçüm")):
        p(f"  {ad}:")
        for k, x in H[d].items():
            ozet(p, hucre(k), x)
    p("  İndirimle gelen − tam fiyatla gelen, kalan değer:")
    for k, x in H["indirim_farki"].items():
        p(f"    {SEG[k]:<8} ham {s(x['ham'])} ({y(x['ham'] / x['tam'])}), gizli tip sabitken {s(x['tip_sabit'])} ({y(x['tip_sabit'] / x['tam'])}); farkın {y(1 - x['tip_sabit'] / x['ham'])}'i kimin geldiğinden (tam fiyatlıların tip dağılımıyla {y(1 - x['tip_sabit_tam'] / x['ham'])})")
    p("  Gizli tipler (hakem): hücredeki pay")
    for k, x in H["tip"].items():
        p(f"    {hucre(k):<20} " + ", ".join(f"{TIP[t]} {y(z)}" for t, z in x.items()))
    for k, x in H["tip_deger"].items():
        ozet(p, TIP[k], x)

    L = a["liste"]
    p("\nLİSTE (her hafta gelenlerin beşte biri)\n=====")
    z = L["hepsi"]
    p(f"  Herkes: {s(z['n'])} kişi, kalan toplam {s(z['toplam_mtl'], 1)} milyon TL, kişi başı {s(z['kisi'])}, bir daha gelmeyen {y(z['gelmedi'])}.")
    for k, x in L["secilen"].items():
        p(f"  {AD[k]:<38} {s(x['n'])} kişi  {s(x['toplam_mtl'], 1):>6} milyon TL  kişi başı {s(x['kisi']):>6}  toplamdaki pay {y(x['pay']):>4}  bir daha gelmedi {y(x['gelmedi']):>4}  sıra korelasyonu {s(L['korelasyon'][k], 2)}")
    for k, x in L["fark"].items():
        m, n = k.split(" − ")
        p(f"  {AD[m]} − {AD[n]}: {s(x['mtl'], 1, True)} milyon TL (±{s(x['yari_aralik'], 1)}), {y(x['yuzde'] / 100, 1, True)}; iki listenin ortak kişisi {y(x['ortak'])}")
    x = L["secilen"]
    p(f"  Bilen ile taban arasının {y((x['tablo']['toplam_mtl'] - x['sepet']['toplam_mtl']) / (x['bilen']['toplam_mtl'] - x['sepet']['toplam_mtl']))}'ini tablo kapatıyor.")
    q = L["iadesiz"]
    p(f"  Duyarlılık: ilk sepetin iadesi hedefte (kişi başı {s(q['iade_kisi'])} TL). Çıkarılınca sepet {s(q['liste']['sepet'], 1)}, en pahalı {s(q['liste']['pahali'], 1)}, tablo {s(q['liste']['tablo'], 1)} milyon TL; tablo − sepet {y(q['liste']['tablo'] / q['liste']['sepet'] - 1, 1, True)}; sahne {s(q['tek'])} / {s(q['dolu'])} ({s(q['tek'] / q['dolu'], 1)} katı); korelasyon tutar {s(q['korelasyon']['tutar'], 2)}, parça {s(q['korelasyon']['parca'], 2)}.")
    for k, x in L["listede_kim"].items():
        p(f"  Listede kim var, {AD[k]}: premium {y(x['premium'])}, indirimli {y(x['indirimli'])}, parça {s(x['parca'], 1)}, ilk sepet {s(x['sepet'])} TL")
    p("  Geliş ayına göre (milyon TL; taban / en pahalı / tablo / ağaç): " + "  ".join(f"{k}. ay: " + " / ".join(s(x[m], 1) for m in ("sepet", "pahali", "tablo", "agac")) for k, x in L["ay"].items()))
    p("  Çeyrek çeyrek (öğrenme her birinde bir yıl önce kapanmış gelenler):")
    for k, x in a["ceyrek"].items():
        p(f"    {k}. çeyrek: {s(x['n'])} kişi (öğrenme {s(x['ogrenme'])}); taban {s(x['sepet'], 1)}, en pahalı {s(x['pahali'], 1)}, tablo {s(x['tablo'], 1)} ({y(x['tablo'] / x['sepet'] - 1, 1, True)}), ağaç {s(x['agac'], 1)}")
    p(f"  Hüküm (üç çeyrek ve altı ayın hepsinde artı): {'TUTTU' if a['hukum'] else 'TUTMADI'}")

    p("\nBEKLEME (aynı kişiler, karar n gün sonra; kalan = n+1.–364. gün)\n=======")
    B = a["bekleme"]
    for n in map(str, BEKLE):
        b = B[n]
        p(f"  {n}. gün: 365 günün katkısından geçen pay {y(b['gecen_pay'])}, kalan kişi başı {s(b['kisi'])}, toplam {s(b['toplam_mtl'], 1)} milyon TL")
        for k in ("sepet", "harcama", "tablo", "tablo_geldi", "agac", "bilen"):
            if k in b["kol"]:
                x = b["kol"][k]
                p(f"      {AD[k]:<36} {s(x['toplam_mtl'], 1):>6} milyon TL  kişi başı {s(x['kisi']):>6}  kalanın payı {y(x['pay']):>4}  bir daha gelmedi {y(x['gelmedi']):>4}  sıra korelasyonu {s(b['korelasyon'][k], 2)}")
        if "geldi" in b:
            p(f"      yeniden gelen {y(b['geldi_pay'])}")
            ozet(p, "    yeniden gelen", b["geldi"])
            ozet(p, "    henüz gelmeyen", b["gelmeyen"])
    t0 = B["0"]["kol"]["tablo"]["toplam_mtl"]
    p("  İlk günkü tabloya göre (yüzde): " + "; ".join(f"{n}. gün tablo × yeniden geldi mi {y(B[str(n)]['kol']['tablo_geldi']['toplam_mtl'] / t0 - 1, 1, True)}, ağaç {y(B[str(n)]['kol']['agac']['toplam_mtl'] / t0 - 1, 1, True)}, harcama {y(B[str(n)]['kol']['harcama']['toplam_mtl'] / t0 - 1, 1, True)}" for n in BEKLE[1:]))
    p("  Farkın %95 yarı aralığı (milyon TL, haftalar küme): " + "; ".join(f"{n}. gün tablo × yeniden geldi mi {s(B[str(n)]['kol']['tablo_geldi']['toplam_mtl'] - t0, 1, True)} (±{s(B[str(n)]['fark']['tablo_geldi'], 1)}), ağaç {s(B[str(n)]['kol']['agac']['toplam_mtl'] - t0, 1, True)} (±{s(B[str(n)]['fark']['agac'], 1)})" for n in BEKLE[1:]))
    t1 = B["0"]["kol"]["agac"]["toplam_mtl"]
    p("  Ağaç, kendi ilk günkü hâline göre: " + "; ".join(f"{n}. gün {y(B[str(n)]['kol']['agac']['toplam_mtl'] / t1 - 1, 1, True)}" for n in BEKLE[1:]))
    p("  Hücreler, 30. gün:")
    for k, x in B["30"]["hucre"].items():
        ozet(p, f"{hucre(k)}, {'geldi' if k.endswith('|geldi') else 'gelmedi'}", x)

    i = a["ikinci_yil"]
    p("\nİKİNCİ YIL (ilk 365 günü bilinenler, sonraki 365 gün sorulur)\n==========")
    p(f"  {s(i['n'])} kişi. İlk yıl {s(i['yil1'])} TL, ikinci yıl {s(i['yil2'])} TL ({y(i['yil2'] / i['yil1'])}). İlk yıl {s(i['ziyaret1'], 1)} ziyaret, ikinci yıl {s(i['ziyaret2'], 1)}; ikinci yıl gelen {y(i['geldi2'])}.")
    p(f"  Zincirin elde tutma payı (yarım yılda gelen herkesin sonraki 365 günde dönen kısmı, eski müşteriler dahil): {y(i['elde_tutma'])}. Klasik modelin beklediği ziyaret {s(i['ziyaret_beklenti'], 1)}.")
    for k, x in i["tahmin"].items():
        p(f"  {AD[k]:<38} kişi başı {s(x['kisi']):>6}  toplam sapma {y(x['sapma'] / 100, 0, True):>6}  sıra korelasyonu {s(x['korelasyon'], 2)}  seçtiği onda birin gerçek payı {y(x['onda_pay'])}")
    p(f"  İlk yıl ilk sepetsiz {s(i['yil1_sepetsiz'])} TL. İlk sepeti çıkaran kol ilk koşudan sonra, `oran`ın neden şişirdiğini göstermek için eklendi.")
    e = i["takvim"]
    p(f"  Elde tutma takvim yılından takvim yılına ölçülseydi ({y(e['pay'])}): ilk yıl × pay {s(e['oran'])} ({y(e['oran'] / i['yil2'] - 1, 0, True)}); ilk sepetsiz ilk yıl × pay {s(e['sepetsiz'])} ({y(e['sepetsiz'] / i['yil2'] - 1, 0, True)}).")
    e = i["yeni_eski"]
    p(f"  Yeni gelen ile eski müşteri: yarıyılda gelenin sonraki 365 günde dönme payı yeni {y(e['tutma_yeni'])}, eski {y(e['tutma_eski'])}; takvim yılından takvim yılına yeni {y(e['takvim_yeni'])}, eski {y(e['takvim_eski'])}.")
    b, t = i["onluk"][-1], i
    p(f"  En değerli onda bir: ilk yıldan ikinciye kalan pay {y(b['yil2'] / b['yil1'])} (herkes {y(t['yil2'] / t['yil1'])}); ilk sepetsiz {s(b['yil1_sepetsiz'])} → {s(b['yil2'])}, {y(b['yil2'] / b['yil1_sepetsiz'])} (herkes {y(t['yil2'] / t['yil1_sepetsiz'])}).")
    p("  İlk yılın onda birlik dilimleri (ilk yıl → ikinci yıl gerçek / klasik): " + "  ".join(f"{x['q']}: {s(x['yil1'])} → {s(x['yil2'])} / {s(x['klasik'])}" for x in i["onluk"]))
    f = i["formul"]
    p(f"  Formül: yıllık katkı {s(f['yillik_katki'])} ÷ yıllık kayıp {y(f['kayip23'])} = {s(f['deger'])} TL (ömür {s(f['yil'], 1)} yıl). Yeni gelenin iki yılda bıraktığı {s(v['yil2'])}, formülün {y(v['yil2'] / f['deger'])}'i.")
    u = i["uc_yil"]
    p(f"  İlk ayda gelen {s(u['n'])} kişi üç yıla yakın izlendi ({s(u['gun'])} gün): ilk yıl {s(u['yil1'])}, iki yıl {s(u['yil2'])}, {s(u['gun'])} gün {s(u['toplam'])}.")
    p(f"  Kalan daha sadık ({s(i['kidem']['n'])} kişi, takvim yılıyla): birinci yıl gelenin ikinci yıl gelme payı {y(i['kidem']['ikinci'])}, ikinci yıl gelenin üçüncü yıl gelme payı {y(i['kidem']['ucuncu'])}.")

    d = a["bedel"]
    p("\nBEDEL (müşteri başına ödenen c varsayım; 365 günlük katkı, ilk sepet dahil)\n=====")
    p(f"  Ortalama: öğrenme {s(d['ortalama_ogrenme'])}, ölçüm {s(d['ortalama'])}.")
    for k, x in d["hucre"].items():
        p(f"  {hucre(k):<20} öğrenme {s(x['ogrenme']):>6}  ölçüm {s(x['olcum']):>6}")
    for c in BEDELLER:
        x = d["bedel"][str(c)]
        p(f"  c = {s(c)}: herkese tek karar {s(x['tek'], 1)} milyon TL; sepete göre {s(x['sepete'], 1)} milyon TL (fark {s(x['sepete'] - x['tek'], 1, True)}), alınan müşteri {y(x['alinan'])}")
    p("  Biriken katkı (iki yıl izlenenler) ve c'nin geri döndüğü ay (30 gün):")
    for k, x in d["birikim"].items():
        p(f"  {'hepsi' if k == 'hepsi' else hucre(k):<20} " + "  ".join(f"{m}. ay {s(z)}" for m, z in x["ay"].items()) + "  | " + "  ".join(f"{s(c)} → {x['geri'][str(c)] or 'iki yılda dönmüyor'}" for c in BEDELLER))

    e = a["deney"]
    p("\nKURA (tablo listesi; yarısına hediye, yarısına yok; ölçü 364 günlük kalan katkı; %80 güç, %5 yanılma)\n====")
    p(f"  Listede haftada {s(e['hafta'])} kişi, kalan ortalama {s(e['ortalama'])}, standart sapma {s(e['sapma'])}.")
    for k, x in e["etki"].items():
        p(f"  %{k} etki ({s(x['tl'])} TL): grup başına {s(x['grup'])} kişi, {s(x['hafta'])} haftalık liste")
    for g in HEDIYELER:
        x = e["hediye"][str(g)]
        p(f"  {g} TL hediye: başabaş için kalanın %{s(x['gereken_yuzde'], 1)} artması gerekir (zar listesinde %{s(x['herkese'], 1)}); bu etkiyi görmek için grup başına {s(x['grup'])} kişi, {s(x['hafta'])} haftalık liste")

    g = a["gorunurluk"]
    p("\nGÖRÜNMEYEN (hakem)\n==========")
    for k, ad in (("magaza", "ilk kimlikli alışverişi mağazadan"), ("online", "ilk kimlikli alışverişi internetten")):
        p(f"  {ad}: {s(g[k]['n'])} kişi; daha önce kartsız gelmiş {y(g[k]['once'])}; sonraki 364 günde geldiği günlerin kayıtta görüneni {y(g[k]['gorunen'])}")

    p("\nDEMO\n====")
    p(f"  {'ilk sepet':<20} {'kanal':<9} {'durum':<9} {'kişi':>7} {'ortalama':>9} {'ortanca':>8} {'gelmedi %':>10} {'en değerli beşte birde %':>25}")
    for r in demo(a):
        p(f"  {hucre(r['sepet']):<20} {r['kanal']:<9} {r['durum']:<9} {s(r['n']):>7} {s(r['kalan_ort_tl']):>9} {s(r['kalan_ortanca_tl']):>8} {s(r['gelmeyen_yuzde']):>10} {s(r['ust_beste_yuzde']):>25}")


def demo(a: dict) -> list[dict]:
    return [{"sepet": r["sepet"], "kanal": r["kanal"], "durum": r["durum"], "n": r["n"], "kalan_ort_tl": round(r["kalan"]) + 0, "kalan_ortanca_tl": round(r["ortanca"]) + 0,
             "gelmeyen_yuzde": round(100 * r["gelmedi"]), "ust_beste_yuzde": round(100 * r["ust"])} for r in a["demo"]]


if __name__ == "__main__":
    main()

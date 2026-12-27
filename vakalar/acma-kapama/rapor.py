"""Vakanın raporu: yazılardaki ve demodaki her sayının kaynağı.

    PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt

Girdi: cikti/sonuc.json (acma_kapama.oyun olc), cikti/analiz.json (acma_kapama.analiz). Hiçbir şey koşmaz.
"""

import argparse
import json
import statistics as st
import sys
from pathlib import Path

from acma_kapama import sabitler as sb
from acma_kapama import simulasyon as sim
from acma_kapama.oyun import ACILIS_KOLLARI, KAPANIS_KOLLARI, MANSET, SEZON_BASI_KOLLARI, kollar

CIKTI = Path(__file__).resolve().parent / "cikti"
KOL_ADI = {"benzer_depo": "ihtiyacı doğru hesapla, yalnız depo", "rezerv": "depoda pay ayır",
           "kural": "depo + derin mağazalar (kural)", "sezonluk_kural": "aynı kural, sezon sonuna bakarak",
           "degerli_kural": "adet adet değer, sıralamayla",
           "sinirli_56": "doluluk sınırıyla, depodan 56 gün",
           "sinirli_deger": "doluluk sınırıyla, depodan 28 gün", "opt": "depo + mağazalar (program)",
           "kes": "gönderimi kes", "azalt": "gönderimi azalt", "dagit": "gönderim sürsün, malı dağıt",
           "azalt_dagit": "azalt + dağıt (kural)", "azalt_degerli": "azalt + adet adet değer, sıralamayla", "azalt_opt": "azalt + dağıt (program)"}


def sayi(x: float, ondalik: int = 0, isaret: bool = False) -> str:
    x = round(float(x), ondalik) + 0.0
    m = f"{abs(x):,.{ondalik}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return ("−" if x < 0 else "+" if isaret and x > 0 else "") + m


def bin_(x: float) -> str:
    """TL → bin TL, işaretli, tam sayı."""
    return sayi(x / 1e3, 0, True)


def tablo(baslik: list[str], satirlar: list[list[str]]) -> None:
    en = [max(len(str(r[i])) for r in [baslik, *satirlar]) for i in range(len(baslik))]
    for r in [baslik, *satirlar]:
        print("  " + "  ".join(str(x).ljust(n) if i == 0 else str(x).rjust(n) for i, (x, n) in enumerate(zip(r, en))))


class Veri:
    def __init__(self, sonuc: dict, analiz: dict):
        self.kod = sonuc["kod"]
        self.s = {(r["olay"], r["kol"], r["yol"]): r for r in sonuc["satirlar"]}
        self.a = analiz["yollar"]
        if analiz["kod"] != self.kod:
            raise RuntimeError("sonuc.json ile analiz.json ayrı kodlardan")

    def yollar(self, olay: str, kol: str, alan) -> list[float]:
        f = alan if callable(alan) else (lambda r: r[alan])
        return [f(self.s[olay, kol, y]) for y in sb.YOLLAR if (olay, kol, y) in self.s]

    def med(self, olay, kol, alan) -> float:
        return st.median(self.yollar(olay, kol, alan))

    def toplam(self, olaylar, kol, alan) -> list[float]:
        """Yol başına olayların toplamı (olaylar ayrı koşulardır; toplam bir koşu değildir)."""
        return [sum(self.s[o, kol, y][alan] for o in olaylar) for y in sb.YOLLAR]

    def an(self, olay, yol=0, parca="an") -> dict:
        return self.a[str(yol)][olay][parca]


def onde(x: list[float]) -> str:
    return f"{sum(v > 0 for v in x)}/{len(x)}"


def gun_metni(v: Veri, o: sb.Olay) -> str:
    r = next(r for r in v.s.values() if r["olay"] == o.magaza)
    return f"pencere {r['bit'] - r['bas']} gün"


ACILIS = [o for o in sb.OLAYLAR.values() if o.tur == "acilis" and o.sezon_ortasi]
SEZON_BASI = [o for o in sb.OLAYLAR.values() if o.tur == "acilis" and not o.sezon_ortasi]
KAPANIS = [o for o in sb.OLAYLAR.values() if o.tur == "kapanis"]


def net_alani(tur: str) -> str:
    """Manşet (tasarım §9 R5, R7): açılışta sezonluk ciro − taşıma; kapanışta devamlının kârı da içinde."""
    return "net_sez" if tur == "acilis" else "net_orta"


def manset(v: Veri, olaylar, kollari) -> None:
    for o in olaylar:
        print(f"\n--- {o.ad} [{o.magaza}], {gun_metni(v, o)} ---")
        satir = []
        for k in kollari:
            n = v.yollar(o.magaza, k, net_alani(o.tur))
            oteki = v.yollar(o.magaza, k, "net_orta" if o.tur == "acilis" else "net_sez")
            dev = v.yollar(o.magaza, k, "d_dev_kar")
            satir.append([KOL_ADI[k], bin_(st.median(n)), onde(n), f"{bin_(min(n))}…{bin_(max(n))}",
                          bin_(v.med(o.magaza, k, "d_sez_ciro")), bin_(v.med(o.magaza, k, "d_tasima_orta")),
                          sayi(v.med(o.magaza, k, "d_sez_adet"), 0, True), bin_(st.median(dev)),
                          f"{bin_(min(dev))}…{bin_(max(dev))}", bin_(st.median(oteki)), onde(oteki)])
        tablo(["kol (bin TL; 5 yolun medyanı)", "net", "önde", "en az…en çok", "sezonluk ciro", "taşıma",
               "sezonluk adet", "devamlı kâr", "devamlı en az…en çok",
               "öteki ölçü*", "önde*"], satir)


DEMO_KOLU = {"acilis": {"ucuz": "rezerv", "kural": "kural", "deger": "sinirli_deger"},
             "kapanis": {"ucuz": "azalt", "kural": "azalt_dagit", "deger": "azalt_degerli"}}
UCUZ_ADI = {"acilis": "depoda pay ayır", "kapanis": "gönderimi azalt"}
DEMO_NOTU = {
    "acilis": {
        "lumoda": "Yeni mağazaya yalnız depoda ne kaldıysa gider.",
        "ucuz": "Açılış kararından itibaren yeni mağazanın payı depoda ayrılır, öteki mağazalara gitmez.",
        "kural": "Önce depo verir, sezonluğun kalanını malı fazla olan mağazalar tamamlar.",
        "deger": "Her adet, sezon sonuna kadar en çok para edeceği yere gider; yeni mağaza zincirin ortanca mağazasından daha dolu açılmaz."},
    "kapanis": {
        "lumoda": "Replenishment kapanışa kadar sürer, kalan mal depoya döner.",
        "ucuz": "Mağazaya yalnız kapanışa kadar satacağı gider, kalan mal depoya döner.",
        "kural": "Gönderim azalır, sezonluk mal ihtiyacı olan mağazalara gider; kalanı, sezonun bitmesine sekiz haftadan az varsa outlet'e, yoksa depoya.",
        "deger": "Gönderim azalır, her sezonluk adet en çok para edeceği mağazaya, outlet'e ya da depoya gider."}}


DEMO_NET = {"acilis": " Net, sezonluk cirodan taşımayı düşer; öteki ürünlerin kârı ayrı durur. Her sayı beş senaryonun ortancasıdır.",
            "kapanis": " Net, sezonluk ciroya öteki ürünlerin kârını ekler, taşımayı düşer. Her sayı beş senaryonun ortancasıdır."}


def demo_satirlari(v: Veri) -> dict:
    """(mağaza, karar) → {kart, hukum}; beş yolun medyanı, her kart ayrı. Lumoda satırının transferi tabandan."""
    sonuc = {}
    for o in ACILIS + KAPANIS:
        for karar in ("lumoda", "ucuz", "kural", "deger"):
            if karar == "lumoda":
                kart = {"tasinan_sezonluk": v.lumoda_transfer[o.magaza], "magazalar_arasi": 0, "olay_rotasi": 0,
                        "sezonluk_ciro_bin": 0, "devamli_kar_bin": 0, "tasima_farki_bin": 0, "net_farki_bin": 0}
            else:
                k = DEMO_KOLU[o.tur][karar]
                m = lambda a, b=1: round(v.med(o.magaza, k, a) / b)  # noqa: E731, B023
                kart = {"tasinan_sezonluk": m("transfer_sez"), "magazalar_arasi": m("transfer_sez_magaza"),
                        "olay_rotasi": m("transfer_rota"), "sezonluk_ciro_bin": m("d_sez_ciro", 1e3),
                        "devamli_kar_bin": m("d_dev_kar", 1e3), "tasima_farki_bin": m("d_tasima_orta", 1e3),
                        "net_farki_bin": m(net_alani(o.tur), 1e3)}
            sonuc[o.magaza, karar] = {"kart": kart, "hukum": {
                "soz": f"{o.ad} {'açılıyor' if o.tur == 'acilis' else 'kapanıyor'}",
                "ad": {"lumoda": "Lumoda'nın kararı", "ucuz": UCUZ_ADI[o.tur], "kural": "sekiz haftalık kural",
                       "deger": "adet adet değer"}[karar], "not": DEMO_NOTU[o.tur][karar] + ("" if karar == "lumoda" else DEMO_NET[o.tur])}}
    return sonuc


def ayristirma(v: Veri) -> None:
    """Programın kazancı nereden geliyor: kollar arası fark, yol başına olayların toplamı."""
    print("\n=== KAZANÇ NEREDEN === (kollar arası fark; olayların toplamı, yol medyanı, bin TL)")
    satir = []
    a, k = [o.magaza for o in ACILIS], [o.magaza for o in KAPANIS]
    for ad, ids, net, x, y in (
            ("açılış: Lumoda → kural (56 gün)", a, "net_sez", None, "kural"),
            ("açılış: kural → sezon sonuna bakmak", a, "net_sez", "kural", "sezonluk_kural"),
            ("açılış: → adet adet değer", a, "net_sez", "sezonluk_kural", "degerli_kural"),
            ("açılış: adet adet değer → doluluk sınırı (depodan 56 gün)", a, "net_sez", "degerli_kural", "sinirli_56"),
            ("açılış: doluluk sınırı, depodan 56 → 28 gün", a, "net_sez", "sinirli_56", "sinirli_deger"),
            ("açılış: kural → doluluk sınırlı değer", a, "net_sez", "kural", "sinirli_deger"),
            ("açılış: adet adet değer → çözücü", a, "net_sez", "degerli_kural", "opt"),
            ("kapanış: Lumoda → azalt", k, "net_orta", None, "azalt"),
            ("kapanış: azalt → kuralla dağıt", k, "net_orta", "azalt", "azalt_dagit"),
            ("kapanış: azalt → adet adet değerle dağıt", k, "net_orta", "azalt", "azalt_degerli"),
            ("kapanış: adet adet değer → çözücü", k, "net_orta", "azalt_degerli", "azalt_opt")):
        t = v.toplam(ids, y, net)
        if x:
            t = [p - q for p, q in zip(t, v.toplam(ids, x, net))]
        satir.append([ad, bin_(st.median(t)), onde(t), f"{bin_(min(t))}…{bin_(max(t))}"])
    tablo(["adım", "ek net", "önde", "en az…en çok"], satir)
    print("\n  olayların toplamı, yol medyanı: mağazadan alınan adet, rota; kim kazandı, kim kaybetti (sezonluk ciro, bin TL)")
    satir = []
    for ids, ks in ((a, ACILIS_KOLLARI), (k, KAPANIS_KOLLARI)):
        for kol in ks:
            m = lambda alan: st.median(v.toplam(ids, kol, alan))  # noqa: E731, B023
            satir.append([("açılış: " if ids is a else "kapanış: ") + KOL_ADI[kol], sayi(m("transfer_sez_magaza")),
                          sayi(m("transfer_rota")), bin_(m("d_sez_kendi")), bin_(m("d_sez_uc")), bin_(m("d_sez_online")),
                          bin_(m("d_sez_kalan"))])
    tablo(["kol", "mağaza/outlet arası adet", "rota", "olayın mağazası", "öteki uçtakiler", "online", "öteki"], satir)


def rapor(v: Veri) -> None:
    print("Açma-Kapama Transferi — v4 raporu. Kaynak: cikti/sonuc.json, cikti/analiz.json.")
    print("Net (kol − Lumoda, bütün zincir, karar gününden sezon çıkışı + 84 güne): açılışta sezonluk net ciro − taşıma (R5); "
          "kapanışta sezonluk net ciro + devamlının kârı − taşıma (R7). Öteki ölçü*: açılışta devamlının kârı da içinde, kapanışta "
          "dışında. Olay başına ayrı koşu; 5 yol, medyan ve kaçında önde.")
    p = sb.PAKETLER["orta"]
    print(f"Taşıma: adet başına {sayi(p.toplama_birim_tl)} TL toplama, rota başına {sayi(p.kargo_rota_tl)} TL kargo, "
          f"mağazadan çıkan malda alışın %{sayi(p.yipranma_orani * 100)}'i yıpranma. Eşikler: ihtiyaç ufku {sb.UFUK} gün, "
          f"devamlıda {sb.DEVAMLI_UFUK} gün, rota eşiği {sb.ROTA_ESIGI} adet, tekleme outlet'e çıkışa ≤ "
          f"{sb.TEKLEME_OUTLET_GUN} gün kala; hız son {sb.HIZ_PENCERESI} gün.")

    print("\n=== İHTİYAÇ === (açılış anı, sezonluk; yol 0 ve yolların medyanı)")
    for o in ACILIS + SEZON_BASI:
        a = v.an(o.magaza)
        print(f"\n--- {o.ad} [{o.magaza}]: {sayi(a['m2'])} m²; benzer mağaza {a['benzer_ad']} [{a['benzer']}], "
              f"{sayi(a['benzer_m2'])} m², {sayi(a['benzer_km'])} km; açılış transferi kararı açılıştan "
              f"{a['acilis'] - a['gun']} gün önce ---")
        if "ihtiyac_28" not in a:
            print("  o gün rafta olabilecek sezonluk option yok")
            continue
        print(f"  sezonluk option {a['sez_option']}; benzer mağazada {a['benzer_option']} option, {sayi(a['benzer_stok'])} adet")
        tablo(["sezonluk adet, yol 0", "28 gün", "56 gün"],
              [[ad, sayi(a[f"{k}_28"]), sayi(a[f"{k}_56"])] for ad, k in
               (("Lumoda'nın planı", "plan"), ("benzer mağazadan ihtiyaç", "ihtiyac"), ("gerçek talep (hakem)", "gercek"),
                ("planın depoda olanı", "plan_depodan"), ("ihtiyacın depoda olanı", "depodan"))])
        med = lambda k: st.median(v.an(o.magaza, y)[k] for y in sb.YOLLAR)  # noqa: E731
        for u in (28, 56):
            print(f"  option düzeyinde hata (WAPE), {u} gün, yol medyanı: plan %{sayi(100 * med(f'wape_plan_{u}'))}, "
                  f"benzer mağaza %{sayi(100 * med(f'wape_ihtiyac_{u}'))}; toplam ÷ gerçek: plan "
                  f"{sayi(med(f'plan_{u}') / med(f'gercek_{u}'), 2)}, benzer {sayi(med(f'ihtiyac_{u}') / med(f'gercek_{u}'), 2)}")
        e = a["eksik"]
        print(f"  56 günlük ihtiyaçta deponun karşılayamadığı {sayi(e)} adet; bunun {sayi(a['eksik_stoklu_baska'])} adedi "
              f"başka mağazaların rafında var, {sayi(a['eksik_fazla_baska'])} adedi kendi 56 gününden fazla")
        print(f"  {a['verici_aday']} aday vericide en çok verebilenler: {' · '.join(sayi(x) for x in a['verebilen_en_cok'])} "
              f"adet; {sb.ROTA_ESIGI} adedi geçen (paylaşmadan önce) {a['esigi_gecen']} mağaza; aynı SKU'lardan bu mağazaların rafında "
              f"{sayi(a['zincir_magaza_stok'])}, depoda {sayi(a['depo_stok'])} adet")

    print("\n=== KARŞILANMAYAN === (yeni mağazanın ilk 84 günü; talep − kendi rafından satış)")
    satir = []
    for o in ACILIS + SEZON_BASI:
        ks = list(ACILIS_KOLLARI) if o.sezon_ortasi else list(SEZON_BASI_KOLLARI)
        for k in ks:
            x = v.yollar(o.magaza, k, lambda r: 100 * r["karsilanmayan_sez"] / r["talep_sez"])
            satir.append([o.ad, KOL_ADI[k], "%" + sayi(st.median(x), 1), sayi(v.med(o.magaza, k, "talep_sez")),
                          sayi(v.med(o.magaza, k, "karsilanmayan_sez"))])
        satir.append([o.ad, "Lumoda", "%" + sayi(st.median(v.lumoda_kars[o.magaza]), 1), "", ""])
    tablo(["mağaza", "kol", "sezonluk karşılanmayan", "talep", "karşılanmayan adet"], satir)

    print("\n=== AÇILIŞ ===")
    manset(v, ACILIS, ACILIS_KOLLARI)
    print("\n--- açılış günü doluluk: mağazaya gönderilen bütün mal ÷ kart kapasitesi (yol medyanı); zincirin ortanca, en dolu mağazası ---")
    satir = []
    for o in ACILIS:
        kap = v.an(o.magaza)["kapasite"]
        med = lambda a: st.median(v.an(o.magaza, y)[a] for y in sb.YOLLAR)  # noqa: E731, B023
        satir.append([o.ad, sayi(kap), sayi(med("doluluk_ortanca"), 2), sayi(med("doluluk_en_cok"), 2)]
                     + [sayi(v.med(o.magaza, k, lambda r: r["transfer_sez"] + r["transfer_dev"]) / kap, 2) for k in ACILIS_KOLLARI])
    tablo(["mağaza", "kapasite", "zincir ortancası", "en dolu", *ACILIS_KOLLARI], satir)
    print("\n--- transferin dökümü (yol medyanı): kim kazandı, kim kaybetti (sezonluk ciro, bin TL) ---")
    satir = []
    for o in ACILIS:
        for k in ACILIS_KOLLARI:
            m = lambda a: v.med(o.magaza, k, a)  # noqa: E731, B023
            satir.append([f"{o.ad}, {KOL_ADI[k]}", sayi(m("transfer_sez")), sayi(m("transfer_sez_magaza")),
                          sayi(m("transfer_rota")), bin_(m("d_sez_kendi")), bin_(m("d_sez_uc")), bin_(m("d_sez_online")),
                          bin_(m("d_sez_kalan"))])
    tablo(["olay, kol", "sezonluk adet", "mağazadan", "rota", "yeni mağaza", "verenler", "online", "öteki"], satir)
    print("\n=== SEZON BAŞI AÇILIŞLARI (karşılaştırma) ===")
    manset(v, SEZON_BASI, SEZON_BASI_KOLLARI)

    print("\n=== KARARDAN KAPANIŞA === (yol 0; yolların medyanı parantezde)")
    satir = []
    for o in KAPANIS:
        k, r = v.an(o.magaza, 0, "karar"), v.an(o.magaza, 0, "arada")
        med = lambda p, a: st.median(v.an(o.magaza, y, p)[a] for y in sb.YOLLAR)  # noqa: E731, B023
        satir.append([o.ad, str(k["kapanis"] - k["gun"]), sayi(k["stok_sez"] + k["stok_dev"]),
                      sayi(k["bekle_sez"] + k["bekle_dev"]), sayi(k["yetmeyen"]),
                      f"{sayi(r['giden'])} ({sayi(med('arada', 'giden'))})", sayi(r["giden_sez"]),
                      f"{sayi(r['satilan'])} ({sayi(med('arada', 'satilan'))})"])
    tablo(["mağaza", "gün (ilk pazartesiden)", "raftaki", "satması beklenen", "raf yetmeyecek SKU'ların eksiği",
           "Lumoda'nın gönderdiği", "sezonluğu", "satılan"], satir)
    print("\n  Karardan kapanışa kapanan mağazada karşılanmayan talep, adet (yol medyanı; sezonluk + devamlı)")
    satir = []
    for o in KAPANIS:
        satir.append([o.ad, sayi(st.median(v.lumoda_kapanis[o.magaza]))] + [
            sayi(st.median(v.yollar(o.magaza, k, lambda r: r["karsilanmayan_sez"] + r["karsilanmayan_dev"])))
            for k in ("kes", "azalt")])
    tablo(["mağaza", "Lumoda", "gönderimi kes", "gönderimi azalt"], satir)

    print("\n=== KAPANIŞ GÜNÜ === (yol 0)")
    for o in KAPANIS:
        a = v.an(o.magaza)
        print(f"  {o.ad} [{o.magaza}]: devamlı {sayi(a['stok_dev'])}, sezonluk {sayi(a['stok_sez'])} adet, {a['sez_option']} option, "
              f"{a['sez_sku']} SKU, liste fiyatıyla {sayi(a['liste_mtl'], 2)} M TL; çıkışa {' · '.join(map(str, a['kalan_gun']))} gün")
        en = " · ".join(f"{ad} {sayi(n)} adet ({sayi(km)} km)" for ad, n, km in a["alici_en_cok"])
        print(f"    ihtiyacı olan mağaza {a['alici_say']}; {sb.ROTA_ESIGI} adedi geçen {a['esigi_gecen']}; en çok alabilenler {en}; "
              f"zincirde ihtiyacı olan toplam {sayi(a['ihtiyaci_olan_var'])}; aynı SKU'lardan depoda {sayi(a['depo_ayni_sku'])}; "
              f"en yakın outlet {a['outlet']} {sayi(a['outlet_km'])} km, tekleme kuralıyla oraya gidebilecek {sayi(a['tekleme_outlet'])}")

    print("\n=== KAPANIŞ ===")
    manset(v, KAPANIS, KAPANIS_KOLLARI)
    print("\n--- transferin dökümü (yol medyanı; sezonluk ciro, bin TL) ---")
    satir = []
    for o in KAPANIS:
        for k in KAPANIS_KOLLARI:
            m = lambda a: v.med(o.magaza, k, a)  # noqa: E731, B023
            satir.append([f"{o.ad}, {KOL_ADI[k]}", sayi(m("transfer_sez")), sayi(m("transfer_dev")),
                          sayi(m("transfer_sez_magaza")), sayi(m("transfer_rota")), sayi(m("d_sevk_adet"), 0, True),
                          bin_(m("d_sez_kendi")), bin_(m("d_sez_uc")), bin_(m("d_sez_online")), bin_(m("d_sez_kalan"))])
    tablo(["olay, kol", "sezonluk", "devamlı", "mağaza/outlet'e", "rota", "zincirde sevk", "kapanan", "alanlar", "online",
           "öteki"], satir)

    print("\n=== TOPLAM === (olayların ayrı koşularının toplamı; yol medyanı, bin TL)")
    satir = []
    for ad, ol_, ks in (("açılış, 4 olay", ACILIS, ACILIS_KOLLARI),
                        ("açılış, sezonu kapanan 3 olay", [o for o in ACILIS if o.magaza != "M044"], ACILIS_KOLLARI),
                        ("kapanış, 4 olay", KAPANIS, KAPANIS_KOLLARI)):
        for k in ks:
            ids = [o.magaza for o in ol_]
            net = net_alani(ol_[0].tur)
            t = {a: v.toplam(ids, k, a) for a in ("net_dusuk", "net_orta", "net_yuksek", "net_sez", "d_sez_ciro", "d_tasima_orta", "d_dev_kar",
                                                  "d_tasima_dusuk", "d_tasima_yuksek")}
            diger = "net_orta" if net == "net_sez" else "net_sez"
            dusuk, yuksek = t["net_dusuk"], t["net_yuksek"]
            if net == "net_sez":
                dusuk, yuksek = ([a - b for a, b in zip(t["d_sez_ciro"], t[f"d_tasima_{x}"])] for x in ("dusuk", "yuksek"))
            satir.append([f"{ad}: {KOL_ADI[k]}", bin_(st.median(t[net])), onde(t[net]),
                          bin_(st.median(dusuk)), bin_(st.median(yuksek)), bin_(st.median(t["d_sez_ciro"])),
                          bin_(st.median(t["d_tasima_orta"])), bin_(st.median(t["d_dev_kar"])), onde(t["d_dev_kar"]),
                          bin_(st.median(t[diger])), onde(t[diger])])
    tablo(["kol", "net", "önde", "net, ucuz taşıma", "net, pahalı taşıma", "sezonluk ciro", "taşıma", "devamlı kâr",
           "devamlı önde", "öteki ölçü*", "önde*"], satir)

    ayristirma(v)

    print("\n=== DUYARLILIK === (yol 0; net, bin TL)")
    satir = []
    for o in ACILIS + KAPANIS:
        k0 = MANSET[o.tur]
        n = net_alani(o.tur)
        satir.append([o.ad, bin_(v.s[o.magaza, k0, 0][n])]
                     + [bin_(v.s[o.magaza, k, 0][n]) for k in kollar(o, "duyarlilik")])
    tablo(["olay", "56 gün, 50 adet", "28 gün", "84 gün", "25 adet", "100 adet"], satir)

    print("\n=== ADRES === (sezonluk adet, yol medyanı: açılışta malı veren, kapanışta malı alan)")
    satir = []
    for o in sb.OLAYLAR.values():
        for kol in ACILIS_KOLLARI if o.tur == "acilis" else KAPANIS_KOLLARI:
            r = [x for x in v.adres["satirlar"] if x["olay"] == o.magaza and x["kol"] == kol]
            if r:
                satir.append([f"{o.ad}, {KOL_ADI[kol]}"] + [sayi(st.median(x[a] for x in r)) for a in ("depo", "magaza", "outlet", "istanbul")]
                             + [", ".join(f"{ad} {sayi(n)}" for ad, n in r[0]["en_cok"][:3])])
    tablo(["olay, kol", "depo", "mağaza", "outlet", "bunların İstanbul'da olanı", "en çok (yol 0)"], satir)
    print("\n  açılışta mağazalardan istenen adetlerin depoda da bulunan SKU'lardan olanı (kararı izleyen 7 günde depo o SKU'yu bir "
          "mağazaya gönderdi); 4 olayın toplamı, yol medyanı")
    satir = []
    for kol in ("kural", "sezonluk_kural", "degerli_kural", "sinirli_56", "sinirli_deger", "opt"):
        r = [[x for x in v.adres["satirlar"] if x["kol"] == kol and x["yol"] == y and x["olay"] in {o.magaza for o in ACILIS}]
             for y in sb.YOLLAR]
        satir.append([KOL_ADI[kol], sayi(st.median(sum(x["magaza"] + x["outlet"] for x in q) for q in r)),
                      sayi(st.median(sum(x["depoda_da"] for x in q) for q in r)),
                      "%" + sayi(st.median(100 * sum(x["depoda_da"] for x in q) / sum(x["magaza"] + x["outlet"] for x in q) for q in r))])
    tablo(["kol", "mağazalardan", "depoda da olan", "pay"], satir)
    print("  açılış günü çeşitteki sezonluk option: " + "; ".join(
        f"{sb.OLAYLAR[m].ad} {x['option']}, bir ay içinde çıkan {x['bir_ayda_cikan']}, ilk çıkışa {x['en_erken']} gün" for m, x in v.adres["sezon_basi"].items()))

    print("\n=== SAHNE === (yol 0)")
    s, k, a = v.an("M077", 0, "sahne"), v.an("M077"), v.an("M037")
    print(f"  Kars 1 kapanış günü rafında {sayi(k['stok_sez'] + k['stok_dev'])} adet: {sayi(k['stok_sez'])} sezonluk, "
          f"{sayi(k['stok_dev'])} devamlı. Antalya 1 {k['gun'] - a['acilis']} gün önce açılmış, {sayi(s['km'])} km ötede. Kars'ın sezonluğundan "
          f"Antalya'nın çeşidinde olan {sayi(s['cesitte_olan'])}, ihtiyacı olan {sayi(s['ihtiyaci_olan'])} adet; Antalya'nın "
          f"o günkü 56 günlük sezonluk eksiği {sayi(s['hedefin_toplam_eksigi'])} adet")

    print("\n=== DEMO === (beş yolun medyanı, her sütun ayrı; bin TL)")
    tablo(["mağaza, karar", "taşınan sezonluk", "mağazalar arası", "rota", "sezonluk ciro", "devamlı kâr", "taşıma", "net"],
          [[f"{sb.OLAYLAR[m].ad}, {k}"] + [sayi(x, 0, a.endswith("_bin")) for a, x in s_["kart"].items()]
           for (m, k), s_ in demo_satirlari(v).items()])

    print("\n=== KORUNUM ===")
    print(f"  {len(v.s)} koşu ölçüldü; hepsinde karardan önceki satış ve sevkiyat Lumoda'yla aynı (tutmayan koşu ölçülmez)")
    for o in sb.OLAYLAR.values():
        for y in sb.YOLLAR:
            if len({r["varlik"] for r in v.s.values() if r["olay"] == o.magaza and r["yol"] == y}) > 1:
                raise RuntimeError(f"{o.magaza} y{y}: sezonluk arz kollar arasında farklı")
    print("  her olay ve yolda satılan + kalan sezonluk mal kollar arasında adedi adedine aynı")
    print(f"  kod özeti {v.kod[:12]}")


def oku(sonuc: Path = CIKTI / "sonuc.json", analiz: Path = CIKTI / "analiz.json") -> Veri:
    v = Veri(json.loads(sonuc.read_text(encoding="utf-8")), json.loads(analiz.read_text(encoding="utf-8")))
    if v.kod != sim.kod_ozeti():
        raise RuntimeError("sonuc.json bugünkü koddan değil: python -m acma_kapama.oyun olc")
    v.adres = json.loads((CIKTI / "adres.json").read_text(encoding="utf-8"))
    if v.adres["kod"] != v.kod:
        raise RuntimeError("adres.json bugünkü koddan değil: python -m acma_kapama.adres")
    lum = json.loads((CIKTI / "lumoda.json").read_text(encoding="utf-8"))
    v.lumoda_kars = {m: [100 * x["karsilanmayan_sez"] / x["talep_sez"] for x in d] for m, d in lum.items()}
    v.lumoda_kapanis = {m: [x["karsilanmayan_sez"] + x["karsilanmayan_dev"] for x in d] for m, d in lum.items()}
    v.lumoda_transfer = {m: round(st.median(x["transfer_sez"] for x in d)) for m, d in lum.items()}
    return v


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args()
    rapor(oku())

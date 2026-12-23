"""Sahte `kosu.json` ve `demo.json`: raporun okuduğu bütün alanlar, tutarlı ama uydurma sayılarla.

Bir kolun yoldaki saati, yolun Lumoda saati eksi kolun kazancıdır; sayılar elle değiştirilip rapor sınanır.
"""

import copy
import dataclasses
import json

import numpy as np
import pandas as pd

from toplama_opt import ayristir, hikaye, kalibrasyon, kosucu, olcu
from toplama_opt import sabitler as s
from toplama_opt.ayar import Ayar

GUN = {"kal": 364, "2024": 366, "2025": 363}
ONLINE_GUN, MAGAZA_GUN = 1000, 10
KAZANC = {"K0": 0.0, "K1": 0.02, "K2": 0.10, "K3": 0.15, "K4": 0.18, "K5": 0.20}  # Lumoda saatinin payı
GEC = {"K0": (20, 100), "K1": (20, 100), "K2": (10, 130), "K3": (20, 160), "K4": (12, 80), "K5": (12, 80)}  # yıl başına
K4 = Ayar(dalga_dk=30, son_dk=30, aksam_dalga_dk=120)
AYARLAR = {"K0": Ayar(), "K1": Ayar(), "K2": Ayar(n=10), "K3": Ayar(dalga_dk=30), "K4": K4,
           "K5": dataclasses.replace(K4, yerel_tur=10)}


def kirilim(ad: str, gun: int, yol: int, sn: float = 10.0) -> dict:
    """Yolun Lumoda saati günde 200 + 2 × yol. Kazancın yarısı yürüme, yarısı sıkışıklıktır; ayırma saniyesi
    başına günde 0,8 saat eklenir (K0, K1'de ayırma yok)."""
    lumoda = gun * (200.0 + 2 * yol)
    ayirma = 0.0 if ad in ("K0", "K1") else gun * 0.8 * sn
    kazanc = KAZANC[ad] * lumoda + (0.0 if ad in ("K0", "K1") else gun * 8.0)
    yurume, arama = 0.4 * lumoda - kazanc / 2, 0.3 * lumoda
    sikisiksiz = yurume + arama + ayirma
    saat = sikisiksiz + 0.3 * lumoda - kazanc / 2
    magaza, online = (GEC[ad][0] * gun // 363, (GEC[ad][1] + yol) * gun // 363)
    tur_online = gun * (ONLINE_GUN if ad in ("K0", "K1") else 100)
    hafta = [gun // 7 + (i < gun % 7) for i in range(7)]
    kalan = [0] * (len(s.GEC_DK_SINIRLARI) + 1)
    kalan[3] = online
    saatlik = [0] * 24
    saatlik[10], saatlik[20] = gun * 600, gun * 400
    return {
        "gun": gun, "tur": tur_online + gun * 80, "tur_online": tur_online, "tur_magaza": gun * 80,
        "satir": gun * 5500, "satir_online": gun * 1500, "adet": gun * 9000,
        "emir": gun * (ONLINE_GUN + MAGAZA_GUN), "emir_online": gun * ONLINE_GUN, "emir_magaza": gun * MAGAZA_GUN,
        "tek_satir_online": gun * 700, "tek_siparisli_tur": tur_online if ad in ("K0", "K1") else gun * 5,
        "toplayici_saat": saat, "saat_magaza": 0.4 * saat, "saat_online": 0.6 * saat, "saat_1_5": 0.55 * saat,
        "sikisiksiz_saat": sikisiksiz, "yurume_saat": yurume, "arama_alma_saat": arama, "ayirma_saat": ayirma,
        "yurume_m": yurume * 3600, "yurume_m_online": yurume * 1800, "bekleme_saat": gun * 90.0,
        "aktif_toplam": 12 * tur_online, "kesimi_kacan_magaza": magaza, "kesimi_kacan_online": online,
        "yapisal_gec": online // 2, "mesai_disi_tur": gun * 3, "mesai_sonrasi_tur": gun, "mesai_sonrasi_saat": gun * 0.25,
        "gec_kalan_dk": kalan, "saat_online_siparis": saatlik, "hafta_gun": hafta,
        "hafta_saat": [saat * h / gun for h in hafta], "hafta_tur": [h * 1080 for h in hafta],
        "hafta_online": [h * ONLINE_GUN for h in hafta], "hafta_magaza": [h * MAGAZA_GUN for h in hafta]}


def _yollar(ad, gun, sn=10.0) -> dict:
    return {y: kirilim(ad, gun, y, sn) for y in s.YOLLAR}


def _kalibrasyon() -> dict:
    kollar = {}
    for ad in ("K2", "K3", "K4", "K5"):
        a = AYARLAR[ad]
        o = kirilim(ad, GUN["kal"], 0)
        satir = {**dataclasses.asdict(a), "kimlik": a.kimlik, "saat": o["toplayici_saat"], "gec_magaza": o["kesimi_kacan_magaza"],
                 "gec_online": o["kesimi_kacan_online"], "oran_magaza": .5, "oran_online": .8,
                 "mesai_saat": o["mesai_sonrasi_saat"], "bedel": o["toplayici_saat"] + 0.5 * o["mesai_sonrasi_saat"]}
        kollar[ad] = {"ayar": {**dataclasses.asdict(a), "kimlik": a.kimlik}, "konum": 1, "pay_tuttu": ad != "K3",
                      "tablo": [satir | {"kimlik": "x", "saat": satir["saat"] + 5000, "oran_magaza": None}, satir]}
    return {"anahtar": "x", "lumoda": kirilim("K0", GUN["kal"], 0), "kollar": kollar}


def _dalgalar() -> list[dict]:
    """K3'ün kalibrasyon satırları: ilkinin saati 5.000 fazla, fark sıkışıklıkta."""
    o = kirilim("K3", GUN["kal"], 0)
    return [{"dalga_dk": AYARLAR["K3"].dalga_dk, "olcum": o | {"toplayici_saat": o["toplayici_saat"] + x}} for x in (5000, 0)]


def _gun_ozeti(k: float) -> dict:
    return {"tur": 1100, "tur_online": 1000, "tur_magaza": 100, "saat": 310.5 * k, "saat_magaza": 140.25, "saat_online": 170.25,
            "metre": 210000.0, "gec_magaza": 0, "gec_online": 1, "siparis_tur": 1.0, "acilista_magaza": 34, "acilista_online": 0,
            "ilk_online_bas": 421.5, "ilk_magaza_bas": 360.0, "son_magaza_bit": 455.25, "gece_son_bas": 480.0,
            "gunduz_bekleme_medyan_dk": 2.5, "gunduz_bekleme_en_uzun_dk": 88.0}


def _sahne(kol: str) -> dict:
    sip = [{"emir": f"O-{i}", "urun": f"U{i}", "goz": f"T05-1{i}-1-1", "raf": 10 + i, "adet": 1, "toplayici": f"TP00{i % 2}", "dusme_dk": 605 + 7 * i,
            "bas_dk": 606.0 + 7 * i, "sure_dk": 3.25, "metre": 71.5 + i} for i in range(4)]
    return {"gun": "20240506", "pazartesi": 104, "online": 1234, "medyan_online": 1233.5, "kol": kol, "vardiya_bas": 360,
            "kadro_ilk": 34, "kadro": [{"vardiya": "sabah", "bas_dk": 360, "bit_dk": 840, "kisi": 34}], "magaza_emri": 50,
            "gece_bekleyen": 210, "kollar": {"K0": _gun_ozeti(1), kol: _gun_ozeti(.8)}, "ornek_kume": 17,
            "ornek": {"saat": 10, "koridor": 5, "siparisler": sip, "ayri_metre": 292.0, "ayri_dk": 13.0, "birlikte_metre": 74.5,
                      "birlikte_yurume_sn": 74.5, "birlikte_ayirma_sn": 40.0, "kume_boyu": 22, "birlikte_en_erken_dk": 626,
                      "birlikte_ilk_bekler_dk": 21, "birlikte_hacim": 12.5,
                      "dagilim": {ad: {"siparis": 22, "tur": n, "en_cok": 23 - n, "an": None if ad == "K0" else n} for ad, n in (("K0", 22), ("K2", 19), (kol, 3))},
                      "manset": [{"bas_dk": 630.0, "sure_dk": 15.5, "metre": 160.0, "siparis": 14, "satir": 18, "ornekten": 4}]}}


def _doluluk(gun: int) -> list[int]:
    """`kirilim`'in günde 100 online turu, 1.000 siparişi ve 5 tek siparişli turu; 5'i dolu."""
    n = [0] * (s.EN_COK_SIPARIS + 1)
    n[1], n[5], n[10], n[20] = 5 * gun, gun, 89 * gun, 5 * gun
    return n


def _gecler(man: dict, yillar: dict, kol: str) -> dict:
    """Her yılın geçleri ilk iki pazartesisinde (yarısından bir fazlası ilkinde), başka gün geç yok."""
    gun = pd.date_range(*s.MANSET)
    pzt = {yil: np.flatnonzero((gun.year == int(yil)) & (gun.dayofweek == 0))[:2] for yil in yillar}
    kollar = {}
    for ad in ("K0", kol):
        gec = {yol: np.zeros(len(gun), int) for yol in s.YOLLAR}
        for yil, d in yillar.items():
            for yol in s.YOLLAR:
                n = d[ad][yol]["kesimi_kacan_online"]
                gec[yol][pzt[yil]] = min(n, n // 2 + 1), n - min(n, n // 2 + 1)
        o, n = man[ad][0], len(gun)
        sabit = {"kadro_saat": 424.0, "magaza_saat": 430.0, "magaza_son_bit": 1250.0, "gec_magaza": 4, "gece": 1900, "gece_saat": 55.5,
                 "gece_ilk": 480.0, "gece_son": 1053.0, "gece_gec": 0, "once_magaza_saat": 410.0, "once_gunduz": 33,
                 "oncelik_payi": None if ad == "K0" else 0.75}
        kollar[ad] = {"gec": {y: x.tolist() for y, x in gec.items()}, "uzun": {y: [0] * n for y in s.YOLLAR},
                      "durum": {a: [x] * n for a, x in sabit.items()} | {
                          "mesai_saat": [o["mesai_sonrasi_saat"] / n] * n,
                          "mesai_son_dalga": [None if ad == "K0" else 0.2 * o["mesai_sonrasi_saat"] / n] * n,
                          "saat": [o["toplayici_saat"] / n] * n, "sikisiksiz": [o["sikisiksiz_saat"] / n] * n, "gec": gec[0].tolist(),
                          "tur": [o["tur"] // n] * n, "aktif": [o["aktif_toplam"] // n] * n, "online": [ONLINE_GUN] * n}}
    return {"gun": [f"{x:%Y%m%d}" for x in gun], "kollar": kollar}


SONRADAN = {"gece_once": (2, -30), "yalin_kesim": (4, -50)}  # bugünkü K5'ten geç mağaza ve geç online farkı, yıl başına


def _sonradan(k: dict) -> dict:
    """Üç kural da payı tutar, `yalin_kesim`'in bedeli en azdır."""
    a = AYARLAR["K5"]
    k5 = k["ikibinuc"]["K5"][0]

    def olcum(o, kural, pay):
        o = copy.deepcopy(o)
        if kural != "bugunku":
            m, online = SONRADAN[kural]
            n = o["kesimi_kacan_online"] + online
            o |= {"kesimi_kacan_magaza": o["kesimi_kacan_magaza"] + m, "kesimi_kacan_online": n, "yapisal_gec": 0}
            o["gec_kalan_dk"] = [n if i == 3 else 0 for i in range(len(o["gec_kalan_dk"]))]
            dus = pay * o["yurume_saat"]
            for x in ("toplayici_saat", "sikisiksiz_saat", "yurume_saat", "saat_online"):
                o[x] -= dus
            o["hafta_saat"][0] -= dus
        return o
    paylar = {"bugunku": 0.0, "gece_once": 0.01, "yalin_kesim": 0.05}
    lumoda = k["kalibrasyon"]["lumoda"]
    olcumler = [(a, olcum(k5, ad, p)) for ad, p in paylar.items()]
    t = kalibrasyon.tablo(olcumler, lumoda)
    i, tuttu = kalibrasyon.secim(t)
    satir = {p: k["pencere"][p]["satir"] for p in ("kal", "manset")}
    ozet = {"satir_ozeti": 123, "turlar": "abc", "k5_turlar": "abc"}
    return {"secim": {"kural": list(paylar)[i], "pay_tuttu": tuttu,
                      "tablo": [{"kural": ad, **r} for ad, r in zip(paylar, t.to_dict("records"))]},
            "manset": {ad: {yil: {yol: olcum(o, ad, paylar[ad]) for yol, o in d["K5"].items()} for yil, d in k["yillar"].items()}
                       for ad in ("yalin_kesim", "gece_once")},
            "planlar": {"kal": {ad: ozet | {"satir": satir["kal"]} for ad in ("defter", *SONRADAN)},
                        "manset": {ad: ozet | {"satir": satir["manset"]} for ad in ("defter", *SONRADAN)}}}


TASAN = {"K0": 0.1, "K4": 0.9, "K5": 0.8, "yalin_kesim": 0.85, "dolu_araba": 0.9, "dolu_yalin": 0.9}  # günde, bitişten önce başlayıp taşan saat


def _ayristir(k: dict) -> dict:
    """Dolu araba: K5'in kazancının dörtte üçü. Vardiya sonrası: sonra başlayan saat + taşan kısım; vardiya aşımı günde 2 saat fazla."""
    def dolu(k5, lum):
        o, dus = copy.deepcopy(k5), 0.25 * (lum["toplayici_saat"] - k5["toplayici_saat"])
        for x in ("toplayici_saat", "sikisiksiz_saat", "yurume_saat", "saat_online"):
            o[x] += dus
        o["hafta_saat"][0] += dus
        return o

    def calisma(ad, o):
        sonra = o["mesai_sonrasi_saat"] + TASAN[ad] * o["gun"]
        return {"sonra_saat": sonra, "once_baslayan": TASAN[ad] * o["gun"], "son_dalga": None if ad == "K0" else 0.9 * sonra, "asim_saat": sonra + 2.0 * o["gun"]}

    d = {"kal": {0: dolu(k["ikibinuc"]["K5"][0], k["ikibinuc"]["K0"][0])},
         "yillar": {yil: {y: dolu(x["K5"][y], x["K0"][y]) for y in s.YOLLAR} for yil, x in k["yillar"].items()}}
    eski = {ad: {"kal": {0: k["ikibinuc"][ad][0]}, "yillar": {yil: x[ad] for yil, x in k["yillar"].items()}} for ad in ("K0", "K4", "K5")}
    eski |= {"dolu_araba": d, "yalin_kesim": {"kal": {0: k["ikibinuc"]["K5"][0]}, "yillar": k["sonradan"]["manset"]["yalin_kesim"]}}
    kural = pd.DataFrame(k["sonradan"]["secim"]["tablo"])
    ozet = {p: {"satir": k["pencere"][p]["satir"], "satir_ozeti": 123} for p in ("kal", "manset")}
    return {"dolu_araba": d,
            "calisma": {ad: {"kal": {y: calisma(ad, o) for y, o in eski[ad]["kal"].items()},
                             "yillar": {yil: {y: calisma(ad, o) for y, o in x.items()} for yil, x in eski[ad]["yillar"].items()}} for ad in ayristir.PLANLAR},
            "secim": {"K2": {"aday": [1], "eski": {"konum": 1, "bedel": [1.0]}},
                      "kural": ayristir.yeniden_sec(kural, {i: {"sonra_saat": 100.0, "asim_saat": 200.0} for i in ayristir.adaylar(kural)})},
            "planlar": {p: {ad: dict(o) for ad in ("defter", *ayristir.PLANLAR)} for p, o in ozet.items()}}


def _birlesim(k: dict) -> dict:
    """Dolu arabanın turları, 40 saat az."""
    a = copy.deepcopy(k["ayristir"])
    for o in (*a["dolu_araba"]["kal"].values(), *(o for x in a["dolu_araba"]["yillar"].values() for o in x.values())):
        o["toplayici_saat"] -= 40.0
    return {"olcum": a["dolu_araba"], "calisma": a["calisma"]["dolu_araba"],
            "planlar": {p: {"defter": x["defter"], "dolu_yalin": dict(x["defter"])} for p, x in a["planlar"].items()}}


def sonradan_sec(k: dict, kural: str) -> dict:
    """2023 sayıları, seçim `kural`'ı versin diye değişir."""
    d, lumoda = k["sonradan"], k["kalibrasyon"]["lumoda"]
    if kural == "bugunku":  # öbür ikisi mağazada bugünkünden daha çok gecikir
        for r in d["secim"]["tablo"][1:]:
            r["gec_magaza"] = 2 * lumoda["kesimi_kacan_magaza"]
            r["oran_magaza"] = 2.0
    else:
        d["secim"]["tablo"][2] |= {"gec_magaza": 2 * lumoda["kesimi_kacan_magaza"], "oran_magaza": 2.0}
    i, tuttu = kalibrasyon.secim(pd.DataFrame(d["secim"]["tablo"]))
    assert d["secim"]["tablo"][i]["kural"] == kural
    d["secim"] |= {"kural": kural, "pay_tuttu": tuttu}
    if kural == "bugunku":
        d["manset"]["bugunku"] = {yil: o["K5"] for yil, o in k["yillar"].items()}
    d["manset"] = {ad: x for ad, x in d["manset"].items() if ad in (kural, "gece_once")}
    return k


def yeniden(k: dict) -> dict:
    """Manşet (`yillar`) elle değişince ona bağlı alanları (toplam, manşet kolu, duyarlılık, sınır, sahne) kurar."""
    y = k["yillar"]
    k["manset"] = {ad: {yol: olcu.topla([y[yil][ad][yol] for yil in y]) for yol in s.YOLLAR} for ad in s.KOL_SIRASI}
    kol, k["gecen"] = olcu.manset_kolu(k["manset"])
    k["manset_kolu"] = kol
    d = {ad: {float(x): {yol: olcu.topla([kirilim(ad, GUN[yil], yol, x) for yil in y]) for yol in s.YOLLAR}
              for x in s.AYIRMA_IZGARA} for ad in dict.fromkeys(x for x in (kol, "K5", "K2") if x)}
    for ad in d:
        d[ad][10.0] = k["manset"][ad]
    k["duyarlilik"] = d
    sinir = kol or "K5"  # testlerde manşet K1 olmaz
    k["sinir"] = {"kol": sinir, "olcum": {n: k["manset"][sinir if n == 20 else "K2"] for n in s.SINIR_IZGARA}}
    k["sahne"] = _sahne(sinir)
    k["gecler"] = _gecler(k["manset"], y, sinir)
    k["doluluk"] = {ad: _doluluk(GUN["2024"] + GUN["2025"]) for ad in dict.fromkeys(("K2", "K3", sinir))}
    gun = GUN["2024"] + GUN["2025"]
    k["doluluk"]["dusme"] = [0] * 10 + [gun * ONLINE_GUN]
    k["doluluk"]["dusme"][3], k["doluluk"]["dusme"][10] = gun, gun * (ONLINE_GUN - 1)
    k["sonradan"] = _sonradan(k)
    k["ayristir"] = _ayristir(k)
    k["birlesim"] = _birlesim(k)
    return k


def kosu() -> dict:
    pencere = {ad: {"gun": g, "emir": g * (ONLINE_GUN + MAGAZA_GUN), "online": g * ONLINE_GUN, "satir": g * 5500}
               for ad, g in (("kal", GUN["kal"]), ("manset", GUN["2024"] + GUN["2025"]))}
    k = {"anahtarlar": kosucu.anahtarlar(), "parametreler": {ad: getattr(s, ad) for ad in kosucu.PARAMETRELER},
         "pencere": pencere, "kalibrasyon": _kalibrasyon(), "dalgalar": _dalgalar(), "ayarlar": {ad: dataclasses.asdict(a) for ad, a in AYARLAR.items()},
         "yillar": {yil: {ad: _yollar(ad, GUN[yil]) for ad in s.KOL_SIRASI} for yil in ("2024", "2025")},
         "ikibinuc": {ad: _yollar(ad, GUN["kal"]) for ad in s.KOL_SIRASI},
         "tam": {"ornek": [{"siparis": 6 + i % 5, "tam_sn": 300.0, "optimal": i > 0, "K3": 1.5, "K5": 0.25} for i in range(20)],
                 "ortalama": {"K3": 1.5, "K5": 0.25}, "en_kotu": {"K3": 9.75, "K5": 2.5}}}
    yeniden(k)
    demo = demo_json()
    k["demo"] = {"gun": "20240509", "hafta_ici_gun": 521, "online": 1100, "medyan_online": 1099.0, "saat": 11, "saatteki_siparis": 80,
                 "saat_medyani": 79.5, "kollar": {ad: hikaye.demo_toplam(x["turlar"]) | {"gec": 0} for ad, x in demo["kollar"].items()}}
    k["yayimlanan"] = {ad: {a: o[a] for a in ("tur", "toplayici_saat", "yurume_m", "kesimi_kacan_magaza", "kesimi_kacan_online")}
                       for ad, o in (("kal", k["ikibinuc"]["K0"][0]), ("manset", k["manset"]["K0"][0]))}
    return k


def demo_json() -> dict:
    tur = {"g": [3, 29], "m": 120.5, "dk": 6.25, "n": 1, "b": 661.0}
    return {"saat": 11, "depo": {}, "kollar": {"K0": {"turlar": [tur] * 80, "gec": 0}, "K2": {"turlar": [tur | {"n": 10}] * 8, "gec": 0},
                                             "K5": {"turlar": [tur | {"n": 16}] * 5, "gec": 0}}}


def yaz(dizin, k: dict, demo: dict | None = None):
    y = dizin / "kosu.json"
    y.write_text(json.dumps(copy.deepcopy(k)), encoding="utf-8")
    (dizin / "demo.json").write_text(json.dumps(demo or demo_json()), encoding="utf-8")
    return y

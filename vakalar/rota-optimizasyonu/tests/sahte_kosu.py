"""Rapor testleri için sahte `kosu.json` (`kosucu.blok_olc`'un biçimi): tutarlı, küçük, elle kurulan
sayılar. `kosu(**degisiklik)` sözlüğü döner; `yaz(dizin, kosu)` dosyaya yazar.

Varsayılan dünyada K5 her yolda geçer ve en ucuzdur; K1 yol 2'de Lumoda'yı aşar; manşet K5.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from rota_opt import kosucu, sabitler
from rota_opt.ayar import Ayar

GUN_MANSET = 105
GUN_KAL = 52
YOLLAR = sabitler.YOLLAR

# kol -> (yol başına TL farkı Lumoda'ya göre, yol başına geç farkı), Lumoda TL'si yol başına
LUMODA_TL = [78_665_855.72, 78_694_089.54, 78_701_000.00, 78_650_000.00, 78_720_000.00]
LUMODA_GEC = [620, 640, 610, 655, 630]
FARK = {
    "K0": ([0.0] * 5, [0] * 5),
    "K1": ([-150_000.0, -140_000.0, -160_000.0, -155_000.0, -149_000.0], [-5, -2, 3, -1, 0]),
    "K2": ([-180_000.0, -170_000.0, -175_000.0, -182_000.0, -171_000.0], [-20, -18, -25, -30, -15]),
    "K3": ([-900_000.0, -880_000.0, -910_000.0, -905_000.0, -890_000.0], [-10, -12, -8, -9, -11]),
    "K4": ([-950_000.0, -940_000.0, -930_000.0, -960_000.0, -945_000.0], [-10, -11, -7, -9, -12]),
    "K5": ([-1_300_000.0, -1_210_000.0, -1_250_000.0, -1_330_000.0, -1_280_000.0], [-1, -3, 0, -2, -4]),
}
GUVENLIK = {"K0": 0, "K1": 0, "K2": 60, "K3": 180, "K4": 180, "K5": 120}


def ozet(tl: float, gec: int, gun: int, **ek) -> dict:
    tl_par = tl * 0.33
    tl_rota = tl - tl_par
    d = {"km": tl / 40, "sure_saat": tl / 1500, "tl": tl, "tl_rota": tl_rota, "tl_parsiyel": tl_par, "rota": 1900,
         "kiralik_rota": 60, "teslimat": 5931, "parsiyel_teslimat": 2200, "pencere_ihlali": gec - 3,
         "kapasite_ihlali": 0, "surucu_ihlali": 0, "gun_kayan": 3, "zamaninda_pay": 1 - gec / 5931,
         "hacim_dolulugu": 0.41, "hacim_dolulugu_oz": 0.43, "gec": gec, "gec_rotali": gec, "itilen": 0,
         "gun": gun, "durak_satiri": 5962, "rota_2_durak": 900, "rota_3_durak": 300,
         "tl_sefer_bedeli": tl_rota * 0.3, "tl_kiralik_primi": tl_rota * 0.01, "tl_km": tl_rota * 0.5,
         "tl_surucu": tl_rota * 0.2, "baglayici_palet": 1500, "baglayici_hacim": 350, "baglayici_agirlik": 50,
         "doluluk_palet": 0.55, "doluluk_hacim": 0.41, "doluluk_agirlik": 0.2}
    d.update(ek)
    return d


def _yollar(ad: str, gun: int, olcek: float = 1.0) -> dict:
    dtl, dgec = FARK[ad]
    return {str(y): ozet((LUMODA_TL[y] + dtl[y]) * olcek, LUMODA_GEC[y] + dgec[y], gun) for y in YOLLAR}


def _ayar(ad: str) -> dict:
    a = Ayar(guvenlik_dk=GUVENLIK[ad])
    return {**{k: getattr(a, k) for k in a.__dataclass_fields__}, "kimlik": a.kimlik}


# Demo (R36, R37): K0, K2, K5; kol başına TL, sefer, kiralık, palet ve hacim doluluğu, parsiyel teslimat ve geç.
DEMO = {"K0": (723_934.93, 3, 1, 0.558, 0.212, 4, 6), "K2": (718_402.47, 3, 1, 0.5581, 0.2234, 4, 2),
        "K5": (639_465.55, 2, 0, 0.79358, 0.30649, 4, 11)}
KONUM = {"depo": [29.43, 40.8], "magazalar": {"M001": [28.98, 41.016], "M002": [32.85, 39.92],
                                             "M003": [27.14, 38.42], "M004": [41.27, 39.9]}}


def _sefer(no: int, magazalar: list[str], kiralik: bool) -> dict:
    return {"rota_no": no, "arac_tipi": "tir", "kiralik": kiralik, "magazalar": magazalar,
            "sehirler": ["x"] * len(magazalar), "km": 120.0, "tl": 4000.0, "hacim_dolulugu": 0.5, "gec": 0}


def demo() -> dict:
    kollar = {}
    for ad, (tl, sefer, kiralik, palet, hacim, parsiyel, gec) in DEMO.items():
        rotalar = [["M001"], ["M002", "M003"], ["M003"]][:sefer]
        kollar[ad] = {"ayar": _ayar(ad),
                      "ozet": ozet(tl, gec, 1, rota=sefer, kiralik_rota=kiralik, doluluk_palet=palet, hacim_dolulugu=hacim,
                                   parsiyel_teslimat=parsiyel),
                      "seferler": [_sefer(i, m, i < kiralik) for i, m in enumerate(rotalar)],
                      "parsiyel_sehir": {"Erzurum": parsiyel}, "parsiyel_magazalar": ["M004"]}
    return {"gun": "20240701", "gun_sayisi": GUN_MANSET, "sira": 53, "medyan_sira": 53, "gun_tl": 723_934.93,
            "medyan_tl": 723_934.93, "konum": copy.deepcopy(KONUM), "kollar": kollar}


# Yazı 2 (hikaye.maliyet) ve yazı 3 (hikaye.pencere) olguları
MALIYET = {
    "tarife": {"kamyonet": {"palet": 4.0, "sefer_tl": 300.0, "km_tl": 8.5, "surucu_saat_tl": 240.0, "oz_arac": 8},
               "kamyon": {"palet": 18.0, "sefer_tl": 700.0, "km_tl": 17.0, "surucu_saat_tl": 300.0, "oz_arac": 12},
               "tir": {"palet": 33.0, "sefer_tl": 1200.0, "km_tl": 25.0, "surucu_saat_tl": 330.0, "oz_arac": 4}},
    "kiralik_prim": 1.35, "parsiyel_esik_km": 830.0, "sefer": 2_625,
    "sure_saat": {"surus": 35_952.4, "mola": 2_721.2, "dinlenme": 29_865.0, "bekleme": 3_283.8, "bosaltma": 4_997.9,
                  "toplam": 76_820.3},
    "dinlenmeli_sefer": 1_611,
    "kural": {"sefer": 2_625, "sira_artan": 2_625, "ilk_varis_dk": 360.0, "ilk_varis_kural": 2_625,
              "plan_gec_teslimat": 240, "plan_gec_sefer": 195},
    "pencere": {"magaza": 84, "acilis_dk": [330.0, 540.0], "kapanis_dk": [555.0, 1110.0],
                "uzunluk_dk": [210.0, 255.0, 600.0]},
}
K2 = {
    "sefer": 2_625, "lumoda_sefer": 2_625, "ayni_kume": 2_625, "ayni_tip": 2_625, "ayni_kiralik": 2_625,
    "cok_durakli": 1_644, "sira_degisen": 939, "kalkis_gec": 2_255, "kalkis_erken": 370, "kalkis_ayni": 0,
    "kalkis_fark_medyan_dk": 60.18,
    "sure_saat": {"lumoda": dict(MALIYET["sure_saat"]),
                  "k2": {"surus": 35_027.0, "mola": 2_773.0, "dinlenme": 28_248.0, "bekleme": 571.4, "bosaltma": 5_000.0,
                         "toplam": 71_618.8}},
    "guvenlik_dk": 60, "pay_kovasi": {"60": 2_000, "30": 600, "yok": 25}, "pencere_paydan_kisa": 47, "magaza": 84,
    "sehirler": {"Antalya": {"lumoda_gec": {str(y): 120 + y for y in YOLLAR}, "k2_gec": {str(y): 130 + 2 * y for y in YOLLAR},
                             "lumoda_kalkis_saat": 9, "lumoda_kalkis_saat_sefer": 121, "k2_kalkis_saat": 9,
                             "k2_kalkis_saat_sefer": 119, "lumoda_kalkis_medyan_dk": 1982.0,
                             "k2_kalkis_medyan_dk": 2011.13, "kalkis_kayma_medyan_dk": 30.13,
                             "lumoda_plan_pay_medyan_dk": 163.3, "k2_plan_pay_medyan_dk": 122.3, "lumoda_plan_gec": 48,
                             "k2_plan_gec": 0},
                 "Konya": {"lumoda_gec": {str(y): 30 for y in YOLLAR}, "k2_gec": {str(y): 18 for y in YOLLAR},
                           "lumoda_kalkis_saat": 21, "lumoda_kalkis_saat_sefer": 278, "k2_kalkis_saat": None,
                           "k2_kalkis_saat_sefer": 0, "lumoda_kalkis_medyan_dk": 2734.0, "k2_kalkis_medyan_dk": None,
                           "kalkis_kayma_medyan_dk": None, "lumoda_plan_pay_medyan_dk": 240.0,
                           "k2_plan_pay_medyan_dk": None, "lumoda_plan_gec": 3, "k2_plan_gec": 0}},
}

# Yazı 4 (hikaye.birlestirme) ve yazı 5 (hikaye.arac) olguları
K3 = {
    "sefer": 1_913, "cok_sehirli_sefer": 605, "teslimat": 5_931, "cok_sehirli_teslimat": 2_249,
    "gec": {str(y): 650 + y for y in YOLLAR}, "gec_cok_sehirli": {str(y): 370 + y for y in YOLLAR},
    "guvenlik_dk": 180, "haftalik_surus_dk": 3_360.0,
    "sehirler": {"Antalya": {"lumoda_gec": {str(y): 120 + y for y in YOLLAR}, "k3_gec": {str(y): 140 + 2 * y for y in YOLLAR},
                             "teslimat": 408, "cok_sehirli_teslimat": 230,
                             "ortak": {"Kemer": {"sefer": 8, "once": 8}, "Fethiye": {"sefer": 56, "once": 55}},
                             "turlar": {"Antalya": {"teslimat": 170, "gec": {str(y): 70 + y for y in YOLLAR}},
                                        "Antalya→Fethiye": {"teslimat": 181, "gec": {str(y): 55 for y in YOLLAR}},
                                        "Kocaeli→Antalya": {"teslimat": 17, "gec": {str(y): 9 for y in YOLLAR}}}},
                 "Konya": {"lumoda_gec": {str(y): 30 for y in YOLLAR}, "k3_gec": {str(y): 28 for y in YOLLAR},
                           "teslimat": 411, "cok_sehirli_teslimat": 0, "ortak": {}, "turlar": {}}},
    "plan_gec": 3, "kiralik_pazartesi": {"K0": 101, "K3": 29}, "pazartesi": 105,
    "konum": {"1": {"teslimat": 1_140, "gec": {str(y): 75 + y for y in YOLLAR}},
              "2": {"teslimat": 1_040, "gec": {str(y): 250 for y in YOLLAR}},
              "3+": {"teslimat": 60, "gec": {str(y): 30 for y in YOLLAR}},
              "tek": {"teslimat": 3_690, "gec": {str(y): 281 for y in YOLLAR}}},
    "cift": {"sehir": "Antalya", "komsu": "Kemer", "km_depo_sehir": 702.4, "km_komsu_depo": 741.6, "km_arasi": 44.2,
             "mesafe_simetrik": True, "palet_sehir_medyan": 16.0, "palet_komsu_medyan": 3.0, "kapasite_palet": 18.0,
             "ikisi_pazartesi": 105, "sigan_pazartesi": 36, "ortak_sefer": 8, "ortak_pazartesi": 8,
             "ortak_sigan_pazartesi": 0, "ortak_sehir_asan_pazartesi": 8, "ortak_sehir_bolunen": 1,
             "ortak_sehir_sefer": [1, 2, 2, 2, 2, 2, 2, 3]},
}
K4 = {
    "lumoda_parsiyel": 2_221, "aday": 2_217, "oran_medyan": 3.8164, "tek_ucuz": 1, "tek_ucuz_planda_gec": 0,
    "kendi_araca": 79, "kendi_araca_sehir": {"Gaziantep": 29, "Malatya": 27, "Mersin": 19, "Adana": 4},
    "kendi_araca_sefer": 66, "yalniz_uzak_sefer": 10, "kendi_araca_gec": {str(y): 11 + y for y in YOLLAR},
    "sefer": 1_932, "tip_buyuk": 0,
    "planlanan": {"K3": {"rotali": 40_843_357.2, "parsiyel": 29_214_200.0, "toplam": 70_057_557.2},
                  "K4": {"rotali": 42_534_030.1, "parsiyel": 27_369_200.0, "toplam": 69_903_230.1}},
}


def kosu(**degisiklik) -> dict:
    gunler = {"kal": [f"2023{i:04d}" for i in range(GUN_KAL)], "manset": [f"2024{i:04d}" for i in range(GUN_MANSET)],
              "tum": [f"x{i}" for i in range(GUN_KAL + GUN_MANSET)]}
    kal_kollar = {}
    for ad in sabitler.KOL_SIRASI:
        kalibre = ad not in ("K0", "K1")
        izgara = sabitler.IZGARA_GUVENLIK_DK if kalibre else (0,)
        tablo = [{"kimlik": Ayar(guvenlik_dk=g).kimlik, "guvenlik_dk": g, "surus_payi": 0.0, "tasarruf_lambda": 1.0,
                  "tl": 35_000_000.0 + g * 1000, "tl_rota": 23_000_000.0, "tl_parsiyel": 12_000_000.0,
                  "rota": 930, "kiralik_rota": 50, "gec": 400 - g, "gec_rotali": 400 - g, "itilen": 0,
                  "kapasite_ihlali": 0, "surucu_ihlali": 0, "aday": 400 - g <= 318} for g in izgara]
        kal_kollar[ad] = {"kalibre_edilir": kalibre, "ayar": _ayar(ad), "gecti": True, "tablo": tablo}
    tam_satir = [{"ornek": f"2024-01-{i + 1:02d} {'Ege' if i % 2 else 'Akdeniz'}", "n": 6 + i % 6,
                  "k5_tl": 100_000.0 + i, "tam_tl": 95_000.0, "alt_sinir": 95_000.0, "optimal": True,
                  "fark_yuzde": (100_000.0 + i - 95_000.0) / 95_000.0 * 100, "sure_sn": 1.0} for i in range(20)]
    k = {
        "anahtarlar": kosucu.anahtarlar(),
        "parametreler": {ad: getattr(sabitler, ad) for ad in kosucu.PARAMETRELER},
        "gunler": gunler,
        "kalibrasyon": {"anahtar": "x", "gunler": gunler["kal"], "lumoda_gec0": 318, "kollar": kal_kollar},
        "ayarlar": {ad: _ayar(ad) for ad in sabitler.KOL_SIRASI},
        "kal_yol0": {ad: ozet(35_729_988.0 - 100_000 * i, 318 - i, GUN_KAL) for i, ad in enumerate(sabitler.KOL_SIRASI)},
        "manset": {ad: _yollar(ad, GUN_MANSET) for ad in sabitler.KOL_SIRASI},
        "tum157": {ad: _yollar(ad, GUN_MANSET + GUN_KAL, 1.5) for ad in sabitler.KOL_SIRASI},
        "egri": {str(g): {str(y): ozet(LUMODA_TL[y] - 1_400_000 + 1_500 * g, LUMODA_GEC[y] + 40 - g // 3, GUN_MANSET)
                          for y in YOLLAR} for g in sabitler.IZGARA_GUVENLIK_DK},
        "tam": {"anahtar": "x", "guvenlik_dk": 0, "kume": 578, "aralikta": 206,
                "aralikta_bolge": {"Akdeniz": 95, "Ege": 105, "İç Anadolu": 6}, "kurulabilir": 206, "secilen": 20,
                "satirlar": tam_satir},
        "sahne": {"yakin_sehirler": {"Antalya": {
                      "surus_dk": 552.5, "gec": 37, "teslimat": 400, "sefer": 300, "pazartesi": GUN_MANSET,
                      "tek_seferli_pazartesi": 90, "gec_pazartesi": 30, "arac": {"kamyon": 290, "tir": 10},
                      "kalkis_saat": 9, "kalkis_saat_sefer": 300, "dinlenen_sefer": 300, "varis_gunu": 2,
                      "varis_gunu_teslimat": 400, "pencere_bas_dk": [345.0, 375.0], "pencere_bit_dk": [570.0, 600.0]}},
                  "lumoda": {"sefer": 2_600, "pazartesi": GUN_MANSET, "sefer_pazartesi": 2_600 / GUN_MANSET,
                             "kalkis_dk_en_erken": 1_582.0, "kalkis_dk_en_gec": 2_846.0, "ertesi_gun_kalkan": 2_600,
                             "kalkis_dilim": {"00–06": 200, "06–12": 1_400, "18–24": 1_000}, "cok_sehirli_sefer": 0,
                             "kiralik_sefer": 500, "kiralik_kume": 120, "kiralik_kume_filo_dolu": 120,
                             "gunluk_dinlenme_dk": 660.0},
                  "uzak_surus_dk": 1_000.0, "uzak_rotali_teslimat": 0, "parsiyel_en_yakin_km": 840.0,
                  "rotali_en_uzak_km": 820.0, "parsiyel_tarife": [[0.0, 800.0, 1_000.0], [800.0, None, 3_000.0]],
                  "sinir_dk": 540.0, "sehir": "Antalya", "surus_dk": 552.5, "gec": 37, "teslimat": 400, "sefer": 300,
                  "gun_sayisi": GUN_MANSET, "uzak_sehir": "Erzurum", "uzak_parsiyel_tl": 3_150_000.0,
                  "uzak_parsiyel_tl_pazartesi": 30_000.0, "uzak_parsiyel_teslimat": 315,
                  "uzak_parsiyel_palet": 900.0, "parsiyel_tl": 26_000_000.0},
        "maliyet": MALIYET,
        "k2": copy.deepcopy(K2),
        "k3": copy.deepcopy(K3),
        "k4": copy.deepcopy(K4),
        "demo": demo(),
        "korunum": {"k0_yol0_yayimlanan": True, "k0_gec_yayimlanan": 1180, "k0_gec_olculen": 1180},
        "plan_dosyasi": 6000,
    }
    k["egri"][str(GUVENLIK["K5"])] = copy.deepcopy(k["manset"]["K5"])  # eğrinin kalibrasyon noktası
    for ad, x in k["kalibrasyon"]["kollar"].items():  # seçilen satırın geçi = kal_yol0'ın geçi (korunum)
        next(r for r in x["tablo"] if r["kimlik"] == x["ayar"]["kimlik"])["gec"] = k["kal_yol0"][ad]["gec"]
    k["yillar"] = yillar(k)
    for yol, deger in degisiklik.items():
        hedef = k
        parca = yol.split("__")
        for p in parca[:-1]:
            hedef = hedef[p]
        hedef[parca[-1]] = deger
    return copy.deepcopy(k)


def _yari(o: dict, ilk: bool) -> dict:
    """Ölçümün yarısı (toplanan alanlar); `ilk` değilse kalanı: iki yarı toplanınca ölçüm çıkar."""
    d = dict(o)
    for alan in ("tl", "gec", "teslimat"):
        yarim = o[alan] / 2 if isinstance(o[alan], float) else o[alan] // 2
        d[alan] = yarim if ilk else o[alan] - yarim
    return d


def yillar(k: dict) -> dict:
    """R35 sahtesi: 2023 kalibrasyon (yol 0'ı `kal_yol0`), 2024 ve 2025 manşetin iki yarısı."""
    return {
        "2023": {"tur": "kal", "gun": GUN_KAL,
                 "kollar": {ad: {str(y): dict(k["kal_yol0"][ad], gun=GUN_KAL) for y in YOLLAR}
                            for ad in sabitler.KOL_SIRASI}},
        "2024": {"tur": "manset", "gun": 53,
                 "kollar": {ad: {y: dict(_yari(o, True), gun=53) for y, o in k["manset"][ad].items()}
                            for ad in sabitler.KOL_SIRASI}},
        "2025": {"tur": "manset", "gun": 52,
                 "kollar": {ad: {y: dict(_yari(o, False), gun=52) for y, o in k["manset"][ad].items()}
                            for ad in sabitler.KOL_SIRASI}},
    }


def yaz(dizin: Path, k: dict) -> Path:
    y = Path(dizin) / "kosu.json"
    y.write_text(json.dumps(k, ensure_ascii=False), encoding="utf-8")
    return y

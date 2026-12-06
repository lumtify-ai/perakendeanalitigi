"""Rapor testleri için sahte girdiler: `oyun.json`, karar kayıtları, koşu önbelleğinin `meta.json`'ları,
`analiz.json`, `hikaye.json` (gerçek veri ve koşu yok). Izgaranın 65 kaydı (`rapor.izgara()`), sezon başına 210
aday; bütün korunum denetimleri tutar; testler tek bir alanı bozar.

Bulgular gerçek ızgaradaki gibi kurulur (Ruling R13, R20): `model` ve `kahin_pay` hiçbir yolda kesmez (anahtarı
Lumoda'nınki, fark 0); `kahin_talep` yalnız yol 0'ın kış sezonunda 1 option keser; `kural` 21, `kural_d05` 10,
`kural_d20` 42 option keser.

`yaz(tmp_path, g=None, hikaye=True)` girdileri diske yazar ve `rapor.hazirla`'nın anahtar sözcüklerini döndürür.
"""

import copy
import hashlib
import json
from pathlib import Path

import pandas as pd

import rapor
from rasyonalizasyon import hikaye, oyun

OLCUM = "o" * 64
KARAR = "k" * 64
ANALIZ = "a" * 64
HIKAYE = "h" * 64
ADAY = 210
LUMODA_KATKI = {"AW24": 2_983_249_295.06, "SS25": 3_226_132_456.10}
# etiket → (yol 0 katkı farkı TL, kesilen option) sezon başına; yol p farkı = yol 0 + p × YOL_ADIMI
ETKI = {"kural": {"AW24": (-7_686_393.48, 21), "SS25": (-7_518_322.83, 21)},
        "kural_d05": {"AW24": (-2_104_512.0, 10), "SS25": (-1_998_000.0, 10)},
        "kural_d20": {"AW24": (-16_500_250.0, 42), "SS25": (-15_210_400.0, 42)}}
YOL_ADIMI = 151_250.0
KAHIN_TALEP_KAZANCI = 732_818.0
ALT_KATEGORILER = ("Bluz", "Ceket", "Elbise", "Etek", "Gömlek", "Jean", "Kazak", "Kemer", "Mont", "Pantolon",
                   "Sweatshirt", "Tişört", "Trençkot", "Tulum", "Çanta", "Şal", "Şort")
ZINCIR = {"AW24": 0.11228285647542757, "SS25": 0.0631}


def anahtar(ad: str) -> str:
    return hashlib.sha256(ad.encode()).hexdigest()


def beklenen(ks, carpan) -> str:
    """`rapor.beklenen_anahtar`'ın sahtesi: hiç kesmeyen kol yolun Lumoda'sı."""
    if ks.kol == oyun.LUMODA or not carpan:
        return anahtar(rapor.lumoda_adi(ks.yol))
    return anahtar(ks.ad)


def _katki(k: float) -> dict:
    oyun_k = 0.14 * k
    oteki = k - oyun_k
    kalan = 74_934_584.27
    o = {"ciro": oyun_k + 350_000_000.0 + kalan, "satilan_alis": 350_000_000.0, "kalan_alis": kalan,
         "satilan_adet": 949_275.0, "kalan_adet": 166_049.0, "katki": oyun_k}
    t = {"ciro": oteki + 1_700_000_000.0, "satilan_alis": 1_700_000_000.0, "satilan_adet": 5_986_591.0,
         "line": {"Basic": 0.6 * oteki, "Collection": 0.1 * oteki, "NOS": 0.25 * oteki, "Outlet": 0.05 * oteki},
         "katki": oteki}
    return {"katki": k, "ciro": o["ciro"] + t["ciro"], "satilan_alis": o["satilan_alis"] + t["satilan_alis"],
            "kalan_alis": kalan, "oyun_sezonu": o, "oteki": t, "pencere": ["2024-08-19", "2025-05-19"]}


KORUNUM = {a: True for a in rapor.KORUNUM_ALANLARI}


def _teshis(kesilen: int, kalan_alis: float) -> dict:
    talep = 1_530 * kesilen
    gecen = round(0.155 * talep)
    return {"kesilen_sayi": kesilen, "kesilen_plan_adet": 969 * kesilen, "kesilen_gercek_talep": talep,
            "ikameyle_gecen": gecen, "kalici_kayip": talep - gecen, "kesilen_gercek_talep_lumoda": 2_353 * kesilen,
            "moq_fazlasi": 0, "kalan_alis": kalan_alis, "markdown_tl": 37_835_972.52 - 31_000.0 * kesilen,
            "bulunabilirlik": 69.28 - 0.078 * kesilen, "bulunabilirlik_kalan": 69.18 if kesilen else 69.28}


def _degerle(kesilen: int, net_min: float) -> dict:
    return {"n": ADAY, "kes": kesilen, "net_negatif": kesilen, "beklenen_tasi": 442_871_885.3,
            "beklenen_kes": 61_293_179.5, "net_toplam": 381_578_705.8, "net_min": net_min, "net_medyan": 1_361_387.9,
            "net_max": 9_699_415.2, "en_dusuk_net": [{"option_id": "MDL0478-GRM", "net": net_min}]}


def _optionlar(z: str, n: int) -> list[str]:
    return [f"MDL{z}{i:03d}-GRM" for i in range(n)]


def _kol(ks, lum: dict) -> tuple[dict, dict]:
    """(oyun.json kaydı, karar kaydı)."""
    z, p = ks.sezon, ks.yol
    lk = LUMODA_KATKI[z] + 1_000.0 * p
    carpan, kes_n, f, net_min = {}, 0, 0.0, 69_470.39 + p
    if ks.etiket in ETKI:
        f0, kes_n = ETKI[ks.etiket][z]
        f = f0 + YOL_ADIMI * p
        carpan = {o: 0.0 for o in _optionlar(z, kes_n)}
    elif ks.kol == "kahin_talep" and p == 0 and z == "AW24":
        kes_n, f, net_min = 1, KAHIN_TALEP_KAZANCI, -632_654.98
        carpan = {"MDL0478-GRM": 0.0, **{o: 1.0065772287839965 for o in _optionlar(z, 8)}}
    elif ks.kol == "kahin_talep":
        net_min = 72_867.0 + p
    ayni = not carpan
    a = lum["anahtar"] if ayni else beklenen(ks, carpan)
    kesilen = sorted(o for o, c in carpan.items() if c == 0.0)
    kt = _katki(lk + f)
    teshis = _teshis(kes_n, kt["kalan_alis"])
    artan = [o for o, c in carpan.items() if c > 1.0]
    e = {"ad": ks.ad, "yol": p, "kol": ks.kol, "sezon": z, "derinlik": ks.derinlik, "etiket": ks.etiket, "anahtar": a,
         "lumoda_anahtar": lum["anahtar"], "lumoda_ile_ayni": ayni, "karar_kodu": KARAR, "olcum_kodu": OLCUM,
         "kaynak_kimligi": lum["kaynak_kimligi"], "kesilen_sayi": kes_n, "kesilen": kesilen, "artan_sayi": len(artan),
         "carpan_en_buyuk": max((carpan[o] for o in artan), default=None),
         "degerle_ozeti": None if ks.kol == "kural" else _degerle(kes_n, net_min),
         "degerle_tablosu": None if ks.kol == "kural" else f"kararlar/{ks.ad}_degerle.parquet",
         "katki": kt, "teshis": teshis, "korunum": dict(KORUNUM),
         "artis": {"artan_option": len(artan), "istenen_ek_adet": 470 if artan else 0,
                   "verilen_ek_adet": 470 if artan else 0, "kirpilan_option": 0},
         "katki_fark": kt["katki"] - lk, "gecerli": True}
    karar = {"ad": ks.ad, "anahtar": a, "karar_kodu": KARAR, "carpan": carpan, "kesilen": kesilen,
             "lumoda_anahtar": lum["anahtar"]}
    return e, karar


def _gecis_hatasi(z: str, p: int) -> list[dict]:
    rows = []
    for i, ak in enumerate(ALT_KATEGORILER):
        gercek = (0.20, 0.25, 0.30, 0.40)[i % 4]
        zincir = i % 3 == 1
        kes = ZINCIR[z] if zincir else (0.362 if ak == "Gömlek" else 0.05 * (i % 5) + 0.001 * p)
        rows.append({"alt_kategori": ak, "kestirim": kes, "gercek": gercek, "fark": kes - gercek,
                     "kaynak": "zincir" if zincir else "alt_kategori"})
    return rows


def oyun_kaydi() -> tuple[dict, dict]:
    """(oyun.json, {ad: karar kaydı})."""
    kosular, kararlar = {}, {}
    for ks in rapor.izgara():
        if ks.kol != oyun.LUMODA:
            continue
        p = ks.yol
        kosular[ks.ad] = {
            "ad": ks.ad, "yol": p, "kol": oyun.LUMODA, "anahtar": beklenen(ks, None), "olcum_kodu": OLCUM,
            "kaynak_kimligi": 'v4:["perakende.duckdb", 219164672, 1]' if p == 0 else f"kosu:{anahtar(ks.ad)}",
            "talep_tohumu": None if p == 0 else 1000 + p,
            "sezonlar": {z: {"katki": _katki(LUMODA_KATKI[z] + 1_000.0 * p),
                             "teshis": _teshis(0, 74_934_584.27), "korunum": dict(KORUNUM)} for z in rapor.SEZONLAR}}
    for ks in rapor.izgara():
        if ks.kol == oyun.LUMODA:
            continue
        e, k = _kol(ks, kosular[rapor.lumoda_adi(ks.yol)])
        kosular[ks.ad], kararlar[ks.ad] = e, k
    yollar = {str(p): {"yol": p, "lumoda_anahtar": kosular[rapor.lumoda_adi(p)]["anahtar"],
                       "kaynak_kimligi": kosular[rapor.lumoda_adi(p)]["kaynak_kimligi"],
                       "gecis_hatasi": {z: _gecis_hatasi(z, p) for z in rapor.SEZONLAR}} for p in rapor.YOLLAR}
    o = {"olcek": "tam", "kosular": kosular, "yollar": yollar, "bedel": oyun.bedel_tablosu(kosular), "durdur": []}
    return o, kararlar


def analiz_kaydi(o: dict) -> dict:
    kos = o["kosular"]
    kesif = {}
    for z, (gun, plan) in {"AW24": (217, 1_532_340), "SS25": (217, 1_701_980)}.items():
        kesif[z] = {"aday": ADAY, "plan_toplam": plan, "plan_min": 630 if z == "AW24" else 400, "plan_max": 21_400,
                    "karar_ani": "2024-01-15" if z == "AW24" else "2024-07-08",
                    "lansman_ilk": "2024-08-19" if z == "AW24" else "2025-02-10", "karar_lansman_gun": gun,
                    "gecmis_option": 630, "gecmis_kapanmis": 420, "gecmis_acik": 210, "gecmis_planli_kapanmis": 420,
                    "gecmis_sezonlar": {"AW23": {"option": 210, "kapanmis": 0}, "SS23": {"option": 210, "kapanmis": 210},
                                        "AW22": {"option": 210, "kapanmis": 210}},
                    "oran_satis": 0.912, "oran_talep": 1.087, "ilk_alim_ayni": True,
                    "moq_option": 0 if z == "AW24" else 1, "kapasite_kirpilan": 0 if z == "AW24" else 1,
                    "tedarikci": 13 if z == "AW24" else 17, "dolu_tedarikci": 3 if z == "AW24" else 6,
                    "dolu_option": 46 if z == "AW24" else 106, "en_dolu": 0.9995 if z == "AW24" else 1.0}
    kahinler, karar_anahtar = {}, {}
    for p in rapor.YOLLAR:
        kahinler[str(p)] = {}
        for z in rapor.SEZONLAR:
            kt = kos[oyun.Kosum(p, z, "kahin_talep").ad]
            karar_anahtar[kt["ad"]] = kt["anahtar"]
            buyuk = (175 if z == "AW24" else 182) - p
            kahinler[str(p)][z] = {
                "n": ADAY, "d_buyuk_q": buyuk, "d_kucuk_q": ADAY - buyuk - 1, "toplam_d": 2_650_000 + 10_000 * p,
                "toplam_q": 1_532_340, "kahin_talep": {
                    "kes": kt["kesilen_sayi"], "net_negatif": kt["kesilen_sayi"],
                    "net_min": kt["degerle_ozeti"]["net_min"], "net_min_option": "MDL0478-GRM",
                    "net_min_d_kucuk_q": kt["degerle_ozeti"]["net_min"], "kesilen_d_kucuk_q": True}}
    gecis = {z: {"olay_sayisi": 5_209 if z == "AW24" else 5_905, "zincir": ZINCIR[z],
                 "plasebo": -0.002 if z == "AW24" else 0.006, "plasebo_pencere": 20_000,
                 "gercek": 0.298 if z == "AW24" else 0.302, "kestirim": 0.110 if z == "AW24" else 0.073,
                 "agirlik": {a: 1.0 for a in ALT_KATEGORILER}} for z in rapor.SEZONLAR}
    return {"kod": ANALIZ, "olcek": "tam", "kaynak": "yayimlanan",
            "lumoda_anahtar": {str(p): kos[rapor.lumoda_adi(p)]["anahtar"] for p in rapor.YOLLAR},
            "karar_anahtar": karar_anahtar, "kesif": kesif, "kahinler": kahinler, "gecis": gecis}


def _option_tablosu(kesilen: list[str]) -> pd.DataFrame:
    """`hikaye.option_tablosu`'nun sahtesi: toplamları `_teshis(len(kesilen))` ile aynı (plan 969, Lumoda talebi 2.353,
    kesilince talep 1.530 option başına; geçen toplamı round(0,155 × talep)). İlk option payı havuzun üstünde
    (geçen yön), ikincisi sıfır (kaybolan yön; grubundan kural başka option kesmez); ilk 10 option Kemer, kalanı
    Çanta. Grup sayıları uzlaşır: grup_option = komsu_option + ayni_grupta_kesilen."""
    n = len(kesilen)
    t = _teshis(n, 0.0)
    gecen = [600, 0] + [0] * (n - 2)
    kalan = t["ikameyle_gecen"] - 600
    for i in range(2, n):
        gecen[i] = kalan // (n - 2) + (1 if i - 2 < kalan % (n - 2) else 0)
    satir = []
    for i, o in enumerate(kesilen):
        marj = 10.0
        ikame = gecen[i] * marj
        ayni = 0 if i == 1 else 1
        satir.append({"option_id": o, "ad": "Sahte Model Siyah", "alt_kategori": "Kemer" if i < 10 else "Çanta",
                      "fiyat_segmenti": "premium" if i == 1 else "orta", "plan_adet": 969, "gercek_talep": 2_353, "kesilince_talep": 1_530,
                      "ikameyle_gecen": gecen[i], "kalici_kayip": 1_530 - gecen[i], "lumoda_katki": ikame + 10_000.0 + i,
                      "grup_option": 3 + ayni, "ayni_grupta_kesilen": ayni, "komsu_option": 3, "komsu_adet": 400, "komsu_marj": marj, "ikame_degeri": ikame,
                      "katki_farki": -(10_000.0 + i), "model_tasir": True})
    return pd.DataFrame(satir, columns=hikaye.SUTUNLAR)


def _demo(o: dict, tablolar: dict) -> dict:
    """Demonun ham ölçümü: Kemer (tablonun ilk 10 option'ı) ve kesilmeyen 2 option; kural 10'unu keser, kahin_talep
    yol 0 kış sezonunda başka alt kategoride keser (koşusu ayrı: alt kategori katkısı biraz farklı)."""
    kos = o["kosular"]
    sezonlar = {}
    for z in rapor.SEZONLAR:
        t = tablolar[z].iloc[:10]
        optionlar = sorted(list(t["option_id"]) + [f"MDL{z}9{i}-SYH" for i in range(2)])
        lum = 1_250_000.0 + (0.0 if z == "AW24" else 100_000.0)
        kollar = {}
        for kol in hikaye.DEMO_KOLLARI:
            x = {"kesilen": [], "kesilen_plan_adet": 0, "kesilen_talep": 0, "ikameyle_gecen": 0, "kalici_kayip": 0,
                 "alt_katki": lum}
            if kol == "kural":
                x = {"kesilen": sorted(t["option_id"]), "kesilen_plan_adet": int(t["plan_adet"].sum()),
                     "kesilen_talep": int(t["kesilince_talep"].sum()), "ikameyle_gecen": int(t["ikameyle_gecen"].sum()),
                     "kalici_kayip": int(t["kalici_kayip"].sum()), "alt_katki": lum - 612_345.67}
            elif kol != oyun.LUMODA and not kos[f"{kol}_{z}"]["lumoda_ile_ayni"]:
                x["alt_katki"] = lum + 1_234.0
            kollar[kol] = x
        sezonlar[z] = {"optionlar": optionlar, "alt_katki_lumoda": lum, "kollar": kollar}
    return {"alt_kategori": "Kemer", "kollar": list(hikaye.DEMO_KOLLARI), "sezonlar": sezonlar}


def collection_tabani() -> dict:
    """`hikaye.collection_tabani`'nın sahtesi: analiz'in yol 0 ΣD ve Σq'su (2.650.000, 1.532.340), 210 çift; medyan
    12.619 ÷ 7.297 ≈ 1,73 (kesilenlerin 2.353 ÷ 969 ≈ 2,43'ünün altında)."""
    ciftler = [[12_619, 7_297]] * (ADAY - 1) + [[12_629, 7_267]]
    return {"n": ADAY, "toplam_talep": sum(d for d, _ in ciftler), "toplam_plan": sum(p for _, p in ciftler),
            "medyan_oran": 12_619 / 7_297, "ciftler": ciftler}


def hikaye_kaydi(o: dict) -> dict:
    """`hikaye.kayit` ile kurulur (yapı gerçek kayıtla aynı); kural koşularının teşhisiyle tutarlı."""
    kos = o["kosular"]
    tablolar = {z: _option_tablosu(kos[f"kural_{z}"]["kesilen"]) for z in rapor.SEZONLAR}
    adlar = ["lumoda"] + [f"{k}_{z}" for z in rapor.SEZONLAR for k in ("kural", "model", "kahin_talep", "kahin_pay")]
    return hikaye.kayit(kod=HIKAYE, lumoda_anahtar=kos["lumoda"]["anahtar"],
                        kosu_anahtarlari={a: kos[a]["anahtar"] for a in adlar}, tablolar=tablolar,
                        tabanlar={z: collection_tabani() for z in rapor.SEZONLAR}, olculen={z: kos[f"kural_{z}"]["katki_fark"] for z in rapor.SEZONLAR},
                        demo=_demo(o, tablolar))


def girdiler() -> dict:
    o, k = oyun_kaydi()
    return {"oyun": o, "kararlar": k, "analiz": analiz_kaydi(o), "hikaye": hikaye_kaydi(o)}


def _yaz_json(yol: Path, x) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(x, ensure_ascii=False), encoding="utf-8")


def yaz(tmp_path: Path, g: dict | None = None, *, hikaye: bool = True, onbellek_disi: tuple = ()) -> dict:
    """Girdileri `tmp_path`'e yazar (koşu `meta.json`'ları dahil; `onbellek_disi` adlarınki yazılmaz) ve
    `rapor.hazirla`'nın anahtar sözcüklerini döndürür."""
    g = girdiler() if g is None else copy.deepcopy(g)
    cikti, onbellek = Path(tmp_path) / "cikti", Path(tmp_path) / "kosular"
    _yaz_json(cikti / "oyun.json", g["oyun"])
    for ad, k in g["kararlar"].items():
        _yaz_json(cikti / "kararlar" / f"{ad}.json", k)
    if g.get("analiz") is not None:
        _yaz_json(cikti / "analiz.json", g["analiz"])
    if hikaye and g.get("hikaye") is not None:
        _yaz_json(cikti / "hikaye.json", g["hikaye"])
    kos = g["oyun"]["kosular"]
    for ad, e in kos.items():
        if ad in onbellek_disi:
            continue
        lum = kos.get(rapor.lumoda_adi(e["yol"])) or {}
        dizin = rapor.lumoda_adi(e["yol"]) if e["kol"] != oyun.LUMODA and e["anahtar"] == lum.get("anahtar") else ad
        _yaz_json(onbellek / f"{dizin}_{e['anahtar'][:20]}" / "meta.json", {"anahtar": e["anahtar"]})
    return {"cikti": cikti, "onbellek": onbellek, "olcum_kodu": OLCUM, "karar_kodu": KARAR, "analiz_kodu": ANALIZ,
            "hikaye_kodu": HIKAYE, "anahtar": beklenen}

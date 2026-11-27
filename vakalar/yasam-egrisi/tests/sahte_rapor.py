"""Raporun girdilerinin sahtesi: `oyun.json`, `analiz.json`, `kalibrasyon.json`.

Rapor 5 saatlik ızgaranın çıktısını okur; testte o çıktı yok ve **olmamalı** (`cikti/` uçuş hâlinde).
Buradaki kayıtlar bu yüzden sıfırdan kurulur, ama şekilleri uydurulmaz:

* doğruluk kaydı **gerçek** `olcutler.dogruluk` / `olcutler.ayristir` ile, oyuncak bir `hakem.Egilim`
  üstünde hesaplanır ve `oyun._dogruluk_satiri` / `oyun._pencere_agirligi` / `oyun._egri_boyu` ile
  paketlenir — yani raporun okuduğu her alan adı ızgaranın yazdığı koddan gelir;
* para kaydı elle kurulur (simülasyon koşulamaz) ama ölçütleri markdown'ın `ozetle`sinin
  **tanımlarına** uyar (`ciro_toplam = ciro_sezon + ciro_outlet`, `katki = ciro_toplam − arz_alis`,
  `cikis_kalan_adet = mağaza + depo`) ve `bedel` gerçek `olcutler.bedel` ile hesaplanır;
* `arz_alis` ve `arz_adet` kollar arası **bayt denki**dir (markdown R4; Görev 7'nin M15 ölçümü), yani
  katkı farkı = ciro farkı eşitliği sahte veride de tutar.

`bozuk=` bir alanı bilerek bozar (`test_bozulan_korunum_yakalanir`): "<bölüm>.<alan>" anahtarları
`BOZMALAR`da.
"""

import copy
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from yasam_egrisi import hakem, hikaye, olcutler, oyun, sabitler

SUTUN = ["sezon_tipi", "duzey", "grup", "dalga", "hafta", "carpan", "kaynak"]
ALTLAR = (("Kazak", "Üst Giyim", 1, 4.0), ("Kazak", "Üst Giyim", 2, 3.0),
          ("Gömlek", "Üst Giyim", 1, 2.0), ("Etek", "Alt Giyim", 1, 1.0))
HAFTA = 24
OLCUM_KODU = "a" * 64
# Yol 0'ın Lumoda koşusu kalibrasyon sezonlarını da kapsar (ölçülen kayıt: AW23, SS24); öbür
# yolların Lumoda'sı yalnız test sezonlarını taşır. `toplamlar` yalnız **test** sezonlarını toplar.
KALIBRASYON_SEZONLARI = frozenset({"AW23", "SS24"})
# Kol başına eğri tabanı: gerçek 0,85; E3 tam, E1 en fazla fazla tahmin eden, E2b en iyi (ızgaranın
# ölçtüğü sıraya benzesin ki raporun okuma satırları sahte veride de anlamlı olsun)
TABANLAR = {"E0": 0.78, "E1": 0.90, "E2a": 0.88, "E2b": 0.87, "E3": 0.85,
            "E2b_fark": 0.92, "E2b_duzey": 0.93,
            "E2a_d2_e200": 0.885, "E2a_d4_e200": 0.88, "E2a_d2_e50": 0.884, "E2a_d4_e50": 0.879}


# ---------------------------------------------------------------------------
# Oyuncak dünya
# ---------------------------------------------------------------------------


def egri_tablosu(taban: float, sezon_tipi: str, boy: int = HAFTA) -> pd.DataFrame:
    """`Ogrenilen.yasam` şemasında yapay eğri: her düzeyde `taban ** hafta`."""
    satir = []
    for duzey, gruplar in (("alt_kategori", ("Kazak", "Gömlek", "Etek")),
                           ("ust_kategori", ("Üst Giyim", "Alt Giyim")), ("line", ("Collection",))):
        for grup in gruplar:
            for dalga in (1, 2, 3):
                satir += [(sezon_tipi, duzey, grup, dalga, h, taban ** h, duzey) for h in range(boy)]
    t = pd.DataFrame(satir, columns=SUTUN)
    t["dalga"] = t["dalga"].astype(np.int64)
    t["hafta"] = t["hafta"].astype(np.int64)
    t.attrs = {"kendi_bagi": 1300, "e1_yedegi": 0, "bagsiz": 0, "dislanan_olculemeyen": 0}
    return t


def egilim(sezon: str, yol: int = 0) -> hakem.Egilim:
    """Kapalı biçimli `Egilim`: gerçek eğri tam `0,85^h`; yol ölçeği hücre büyüklüğünü kaydırır."""
    satir = []
    for no, (alt, ust, dalga, olcek) in enumerate(ALTLAR):
        for h in range(HAFTA):
            b = {ad: 1.0 for ad in hakem.BILESENLER}
            b["statik"] = olcek * (1.0 + 0.05 * yol)
            b["yasam"] = 0.85 ** h
            b["mevsim"] = 1.0 + 0.004 * h          # yaşam dışı bir bileşen de 1'den ayrılsın
            egilimi = 7 * math.prod(b[ad] for ad in hakem.EGILIM_BILESENLERI)
            satir.append({"hucre": no, "alt_kategori": alt, "ust_kategori": ust, "dalga": dalga,
                          "hafta": h, "gun": 7, "lam0_egilim": egilimi, "lam0": egilimi, **b})
    bilgi = {"sezon": sezon, "hucre": 4, "hucre_hafta": 4 * HAFTA,
             "olculen_hucre_gun": 3_700_000 + 1000 * yol, "kapali_hucre_gun": 296_000 + 100 * yol,
             "lansman_oncesi_hucre_gun": 940_000 + 200 * yol}
    bilgi["dusen_hucre_gun"] = bilgi["kapali_hucre_gun"] + bilgi["lansman_oncesi_hucre_gun"]
    return hakem.Egilim(pd.DataFrame(satir), bilgi)


def girdi_bilgisi(yol: int, sezon: str) -> dict:
    """`YolGirdisi.bilgi()[sezon]` biçiminde kayıt sayıları (analiz.json bunlarla tutarlı kurulur)."""
    t = 1 if sezon == "AW24" else 2
    return {"kayit_satiri": 358_957 + 1000 * yol + 7000 * t, "ham_satiri": 522_845 + 1300 * yol + 9000 * t,
            "hucre": 24_680 + 100 * yol + 300 * t, "ogrenilen": f"kimlik{yol}{t}",
            "maruziyet_nan_payi": 0.0, "maruziyet_ortalama": 0.20481036284987808 + 0.001 * yol}


# ---------------------------------------------------------------------------
# Doğruluk kaydı
# ---------------------------------------------------------------------------


# Sezon başına farklı en iyi kol: SS25'te E2a gerçeğe (0,85) en yakın taban, E2b en uzak. Sayılar
# **hesaplanır** (gerçek `olcutler.dogruluk`), elle konmaz: hücre içinde dört ölçüt yine hemfikir ama
# iki sezon farklı kolu seçer. Bulgu 1'in dalı budur.
# `E2a_d4_e200` süpürmenin **varsayılan hücresi**, yani tanım gereği E2a'nın kendisi: raporun
# `süpürme·varsayılan hücre E2a ile aynı` korunumu bunu sınıyor, ikisi birlikte kaydırılmalı.
SEZON_TABANLARI = {"SS25": {"E2a": 0.86, "E2a_d4_e200": 0.86, "E2b": 0.90}}


def tabanlar(sezon: str, sezon_ayrisir: bool = False) -> dict:
    """Kol → eğri tabanı; `sezon_ayrisir` ise `SEZON_TABANLARI`'nın sezon kaymasıyla."""
    if not sezon_ayrisir:
        return TABANLAR
    return {**TABANLAR, **SEZON_TABANLARI.get(sezon, {})}


def dogruluk_kaydi(yollar=sabitler.YOLLAR, sezonlar=sabitler.TEST_SEZONLARI,
                   kollar=oyun.DOGRULUK_KOLLARI, olcek: str = "tam",
                   sezon_ayrisir: bool = False) -> dict:
    """`oyun.dogruluk_izgarasi`'nın `oyun.json`'a yazdığı blok, oyuncak dünyada **gerçek** ölçütlerle."""
    satirlar, ayrinti = [], {}
    for yol in yollar:
        for sezon in sezonlar:
            e = egilim(sezon, yol)
            gercek = hakem.gercek_egri(e, sezon[:2])
            taban = tabanlar(sezon, sezon_ayrisir)
            egriler = {ad: egri_tablosu(taban[ad], sezon[:2]) for ad in kollar}
            if "E3" in egriler:
                # Kahin gerçeğin kendisidir (`hakem.e3_kahin`): eğrisi gerçek eğrinin **aynısı**,
                # yoksa raporun "E3 hatasız" korunumu sahte veride kurgu gereği düşerdi
                e3 = gercek.copy()
                e3.attrs = {"kahin": True}
                egriler["E3"] = e3
            kol_kayitlari = {}
            for ad in kollar:
                d = olcutler.dogruluk(egriler[ad], e, gercek=gercek)
                kol_kayitlari[ad] = d
                satirlar.append(oyun._dogruluk_satiri(yol, sezon, ad, d, egriler[ad]))
            ayr_kol = "E1"
            ayrinti[f"{yol}_{sezon}"] = {
                "kollar": kol_kayitlari, "ayristirma": olcutler.ayristir(egriler[ayr_kol], e),
                "ayristirma_kol": ayr_kol, "hakem_bilgi": e.bilgi,
                "evreler": {int(d): list(v) for d, v in olcutler.EVRELER[sezon].items()},
                "pencere_agirligi": oyun._pencere_agirligi(e, olcutler.EVRELER[sezon]),
                "girdi": girdi_bilgisi(yol, sezon),
                "egri_boyu": {ad: oyun._egri_boyu(egriler[ad]) for ad in kollar},
                "egri_bilgi": {ad: oyun.egri_bilgisi(egriler[ad]) for ad in kollar}}
    return {"olcek": olcek, "kollar": list(kollar), "yollar": [int(y) for y in yollar],
            "sezonlar": list(sezonlar), "satirlar": satirlar, "ayrinti": ayrinti}


# ---------------------------------------------------------------------------
# Para kaydı
# ---------------------------------------------------------------------------

# Kol × yol katkı kaydırması (M TL); E3 en yüksek, E1 taban. Yollar arası dağılım işaret sayısını
# (`yon_sayisi`) 5'ten küçük yapacak kadar oynak: raporun "kaç yolda aynı yönde" satırı anlamlı olsun.
KATKI_KAYMASI = {"E1": (0.0, 0.0, 0.0, 0.0, 0.0),
                 "E2a": (-1.8, 0.4, -0.6, 0.3, -0.5),
                 "E2b": (-1.2, 0.7, -0.2, 0.5, -0.1),
                 "E3": (-0.3, 1.1, 1.6, 0.6, 2.4)}
YAN_KAYMASI = {"E1": (0.0, 0.0, 0.0, 0.0, 0.0),
               "E2a": (0.9, 0.2, 0.3, 0.1, 0.4),
               "E2b": (0.7, 0.3, 0.2, 0.2, 0.3),
               "E3": (-0.2, 0.5, 0.7, 0.3, 0.9)}
KURAL_KAYMASI = (-4.0, -3.4, -3.9, -3.1, -4.4)
LUMODA_KAYMASI = (-9.0, -8.2, -8.8, -7.9, -9.4)


def _olcutler(ciro_sezon: float, ciro_outlet: float, arz_alis: float, arz_adet: float,
              magaza: float, depo: float) -> dict:
    """markdown `ozetle`sinin tanımlarına uyan ölçüt sözlüğü (raporun korunumları bunları sınar)."""
    ciro = ciro_sezon + ciro_outlet
    return {"option_sayisi": 1456.0, "ciro_sezon": ciro_sezon, "ciro_outlet": ciro_outlet,
            "ciro_toplam": ciro, "brut_kar": ciro - 0.62 * arz_alis, "katki": ciro - arz_alis,
            "markdown_tl": 0.11 * ciro, "markdown_tl_online": 0.02 * ciro, "kampanya_tl": 0.03 * ciro,
            "islem_tl": 0.01 * ciro, "outlet_indirim_tl": 0.04 * ciro,
            "arz_adet": arz_adet, "arz_alis": arz_alis,
            "tam_fiyat_str": 61.25, "son_str": 88.4,
            "cikis_kalan_adet": magaza + depo, "cikis_kalan_magaza_adet": magaza,
            "cikis_kalan_depo_adet": depo, "cikis_kalan_liste": 3.1 * (magaza + depo),
            "cikis_kalan_alis": 1.2 * (magaza + depo), "olu_stok_adet": 0.4 * depo,
            "olu_stok_alis": 1.2 * 0.4 * depo, "indirilen_option": 1290.0,
            "ilk_indirim_hafta_medyan": -3.0, "ort_en_derin": 38.5, "muaf_str_ind": 72.1,
            "bulunabilirlik": 96.42, "kayip_orani": 3.58}


def _yan_etki(fark: float, lumoda_tabani: float) -> dict:
    return {"ciro_farki_test_disi": fark, "ciro_test_disi_lumoda": lumoda_tabani,
            "ciro_farki_basic": 0.6 * fark, "ciro_farki_collection": 0.1 * fark,
            "ciro_farki_nos": 0.2 * fark, "ciro_farki_outlet": 0.1 * fark,
            "ikame_alinan": 4788.0, "ikame_alinan_lumoda": 4647.0, "ikame_alinan_farki": 141.0,
            "ikame_giden": 8144.0, "ikame_giden_lumoda": 7074.0, "ikame_giden_farki": 1070.0,
            "elle_transfer_farki": 5.0, "elle_transfer_farki_test": -10.0}


def _kosu(ad: str, yol: int, kol: str, sezon: str | None, olcutler_: dict, *, egri: str | None = None,
          yan: dict | None = None, alfa: float | None = None, lumoda_anahtar: str = "",
          sezonlar: tuple | None = None) -> dict:
    """Bir koşu kaydı. `sezon is None` (Lumoda) ise `olcutler` ve `option_tablosu` **sezon
    anahtarlıdır** ve kayıt sözleşme (`korunum`) taşımaz — ölçülen kaydın şekli bu
    (`test_lumoda_kaydi_sezon_anahtarli`). `sezonlar` Lumoda'nın kapsadığı sezonlar."""
    sezon_kumesi = tuple(sezonlar or sabitler.TEST_SEZONLARI)
    r = {"ad": ad, "yol": int(yol), "kol": kol, "sezon": sezon, "deger": alfa, "kalibrasyon": False,
         "aciklama": kol, "parametreler": {"kol": kol} | ({"alfa": alfa} if alfa is not None else {}),
         "anahtar": f"anahtar_{ad}", "lumoda_anahtar": lumoda_anahtar, "olcum_kodu": OLCUM_KODU,
         "olcutler": olcutler_, "gecerli": True,
         "option_tablosu": (f"olcum/{ad}.parquet" if sezon is not None
                            else {s: f"olcum/{ad}_{s}.parquet" for s in sezon_kumesi})}
    if sezon is not None:
        # Sözleşmeler yalnız kol koşularında: Lumoda taban koşusudur, `kos_bir` ona `korunum` yazmaz
        r["korunum"] = {a: True for a in ("rpt_birebir", "ilk_dagitim_birebir", "arz_birebir",
                                         "merdiven", "siglasmaz", "pencere", "takvim_tabani")}
    if yan is not None:
        r["yan_etki"] = yan
    if egri is not None:
        r["egri"] = egri
        r["egri_kimlik"] = f"kimlik_{egri}_{yol}_{sezon}"
    return r


def para_kayitlari(yollar=sabitler.YOLLAR, sezonlar=sabitler.TEST_SEZONLARI,
                   kollar=sabitler.PARA_KOLLARI) -> tuple[dict, dict]:
    """(`kosular`, `yollar` bilgisi): yol başına Lumoda, sezon başına dört `opt` kolu ve `kural`."""
    kosular, yol_bilgisi = {}, {}
    for yol in yollar:
        yol = int(yol)
        lum_anahtar = f"anahtar_{oyun.kosu_adi(yol, 'lumoda')}"
        for sezon in sezonlar:
            t = 1 if sezon == "AW24" else 2
            arz_alis = 17_316_741.90 + 1_000_000 * yol + 500_000 * t     # kollar arası BAYT DENKİ
            arz_adet = 1_284_310.0 + 10_000 * yol + 5_000 * t
            taban = 382_000_000.0 + 3_000_000 * yol + 11_000_000 * t
            for kol in kollar:
                ad = oyun.kosu_adi(yol, sabitler.TUKETICI, sezon, kol)
                ciro = taban + 1e6 * KATKI_KAYMASI[kol][yol]
                kosular[ad] = _kosu(ad, yol, sabitler.TUKETICI, sezon,
                                    _olcutler(0.93 * ciro, 0.07 * ciro, arz_alis, arz_adet,
                                              74_000.0 + 10 * yol, 31_000.0 + 10 * t),
                                    egri=kol, yan=_yan_etki(1e6 * YAN_KAYMASI[kol][yol], 223_347_449.5),
                                    lumoda_anahtar=lum_anahtar)
            ad = oyun.kosu_adi(yol, sabitler.KONTROL, sezon)
            ciro = taban + 1e6 * KURAL_KAYMASI[yol]
            kosular[ad] = _kosu(ad, yol, sabitler.KONTROL, sezon,
                                _olcutler(0.93 * ciro, 0.07 * ciro, arz_alis, arz_adet,
                                          74_000.0 + 10 * yol, 31_000.0 + 10 * t),
                                yan=_yan_etki(1e6 * -0.4, 223_347_449.5), alfa=1.0,
                                lumoda_anahtar=lum_anahtar)
        ad = oyun.kosu_adi(yol, "lumoda")
        # Lumoda'nın ölçütleri **sezon başına**; yol 0 kalibrasyon sezonlarını da kapsar
        lum_sezonlari = tuple(sezonlar) + (tuple(sorted(KALIBRASYON_SEZONLARI)) if yol == 0 else ())
        lum_olcut = {}
        for i, sezon in enumerate(lum_sezonlari, start=1):
            ciro = 382_000_000.0 + 3_000_000 * yol + 11_000_000 * i + 1e6 * LUMODA_KAYMASI[yol]
            lum_olcut[sezon] = _olcutler(0.93 * ciro, 0.07 * ciro,
                                         17_316_741.90 + 1_000_000 * yol + 500_000 * i,
                                         1_284_310.0 + 10_000 * yol + 5_000 * i,
                                         74_000.0 + 10 * yol, 31_000.0 + 10 * i)
        kosular[ad] = _kosu(ad, yol, "lumoda", None, lum_olcut, lumoda_anahtar=lum_anahtar,
                            sezonlar=lum_sezonlari)
        kosular[ad]["anahtar"] = lum_anahtar
        yol_bilgisi[str(yol)] = {"yol": yol, "kaynak": "yayimlanan" if yol == 0 else "kosu",
                                 "lumoda": oyun.kosu_adi(yol, "lumoda"), "lumoda_anahtar": lum_anahtar,
                                 "egri_girdisi": {s: girdi_bilgisi(yol, s) for s in sezonlar}}
    return kosular, yol_bilgisi


def _topla(kosular: dict, adlar: list[str], alan: str) -> dict:
    ilk = kosular[adlar[0]][alan]
    return {a: sum(float(kosular[ad][alan][a]) for ad in adlar) for a in ilk}


def _topla_bloklar(bloklar: list[dict]) -> dict:
    """Birkaç ölçüt sözlüğünü toplar (Lumoda'nın sezon blokları gibi)."""
    return {a: sum(float(b[a]) for b in bloklar) for a in bloklar[0]}


def toplamlar(kosular: dict, yollar=sabitler.YOLLAR, sezonlar=sabitler.TEST_SEZONLARI,
              kollar=sabitler.PARA_KOLLARI) -> dict:
    """`oyun.toplam_kaydi` biçimi: iki sezonun **toplamı** (parquet yerine kayıttaki ölçütler toplanır;
    tanımı toplamsal olmayan alanlar (STR, medyan) oranlanmaz — rapor onları toplamdan okumaz)."""
    sonuc: dict = {}
    for yol in yollar:
        yol = int(yol)
        for kol in ("lumoda", sabitler.KONTROL, *kollar):
            if kol == "lumoda":
                adlar = [oyun.kosu_adi(yol, "lumoda")]
                yan = None
            elif kol == sabitler.KONTROL:
                adlar = [oyun.kosu_adi(yol, sabitler.KONTROL, s) for s in sezonlar]
                yan = _topla(kosular, adlar, "yan_etki")
            else:
                adlar = [oyun.kosu_adi(yol, sabitler.TUKETICI, s, kol) for s in sezonlar]
                yan = _topla(kosular, adlar, "yan_etki")
            # `toplam_kaydi` iki sezonun option tablolarını **birleştirip** `ozetle` çağırır: adet ve
            # tutar toplanır (`option_sayisi` = birleşimin satır sayısı da toplanır), oran ve medyan
            # ise yeniden hesaplanır. Sahte kayıt bu ayrımı korur. Lumoda'nın blokları **tek koşunun
            # içinde** sezon anahtarlı, bu yüzden toplamı oradan gelir (yalnız test sezonları).
            if kol == "lumoda":
                bloklar = [kosular[adlar[0]]["olcutler"][s] for s in sezonlar]
                o = _topla_bloklar(bloklar)
                ilk_blok = bloklar[0]
            else:
                o = _topla(kosular, adlar, "olcutler")
                ilk_blok = kosular[adlar[0]]["olcutler"]
            for a in ("tam_fiyat_str", "son_str", "ilk_indirim_hafta_medyan", "ort_en_derin",
                      "muaf_str_ind", "bulunabilirlik", "kayip_orani"):
                o[a] = float(ilk_blok[a])
            sonuc.setdefault(str(yol), {})[kol] = {
                "olcutler": o, **({"yan_etki": yan} if yan is not None else {}),
                "gecerli": True, "kosular": adlar}
    return sonuc


def bedel(kosular: dict, toplamlar_: dict, yollar=sabitler.YOLLAR,
          sezonlar=sabitler.TEST_SEZONLARI, kollar=sabitler.PARA_KOLLARI) -> dict:
    """`oyun.bedel_kaydi` ile aynı: gerçek `olcutler.bedel`."""
    return oyun.bedel_kaydi(kosular, toplamlar_, yollar, sezonlar, kollar)


# ---------------------------------------------------------------------------
# analiz.json ve kalibrasyon.json
# ---------------------------------------------------------------------------

ALT_PAYLARI = {"Kazak": 0.42, "Gömlek": 0.34, "Etek": 0.24}


def analiz_kaydi(yol: int = 0, sezonlar=sabitler.TEST_SEZONLARI, olcek: str = "tam",
                 kod: str = "analizkodu") -> dict:
    """`analiz.olc` çıktısının biçiminde sahte kayıt; sayıları `girdi_bilgisi` ile **tutarlı** (raporun
    çapraz korunumu ikisinin aynı şeyi söylediğini sınar)."""
    sezon_blok = {}
    for sezon in sezonlar:
        g = girdi_bilgisi(yol, sezon)
        satir = g["kayit_satiri"]
        stoklu = 5 * satir
        alt = {}
        for ad, pay in ALT_PAYLARI.items():
            alt[ad] = {"satir": int(round(pay * satir)), "stoklu_gun": float(round(pay * stoklu)),
                       "duzeltilmis_satis": float(round(pay * 0.3 * stoklu))}
        # paylar yuvarlanınca toplam kaymasın: artık ilk alt kategoriye yazılır
        ilk = next(iter(ALT_PAYLARI))
        alt[ilk]["satir"] += satir - sum(a["satir"] for a in alt.values())
        alt[ilk]["stoklu_gun"] += stoklu - sum(a["stoklu_gun"] for a in alt.values())
        alt[ilk]["duzeltilmis_satis"] += 0.3 * stoklu - sum(a["duzeltilmis_satis"] for a in alt.values())
        dilim = {"-1": 0, "0": satir // 4, "1": satir // 4, "2": satir // 4,
                 "3": satir - 3 * (satir // 4)}
        sezon_blok[sezon] = {
            "kayit": {"satir": satir, "hucre": g["hucre"], "option": 1456, "magaza": 80,
                      "alt_kategori": len(ALT_PAYLARI), "hafta_maks": 26, "stoklu_gun": float(stoklu),
                      "duzeltilmis_satis": 0.3 * stoklu, "alt": alt},
            "ham": {"satir": g["ham_satiri"], "hucre": g["hucre"], "brut_satis": 0.33 * stoklu,
                    "gun": 7.0 * g["ham_satiri"]},
            "maruziyet": {"satir": satir, "olculemeyen": 0, "olculemeyen_payi": 0.0,
                          "ortalama": g["maruziyet_ortalama"], "p10": 0.02, "p50": 0.17, "p90": 0.46,
                          "dilim_kenarlari": [0.06, 0.17, 0.31], "dilim_satirlari": dilim,
                          "kardes_ortalama": 18.4, "kardes_min": 0, "kardes_maks": 61,
                          "kardessiz_satir": 912, "devamli_ortalama": 4.3, "devamli_maks": 11},
            "ogrenilen": g["ogrenilen"], "bitis": "ögrenme bitişi"}
    return {"surum": 1, "olcek": olcek, "kod": kod, "yol": int(yol), "kaynak": "yayimlanan",
            "sezonlar": sezon_blok}


def kalibrasyon_kaydi(olcum_kodu: str = OLCUM_KODU) -> dict:
    """Ölçülen kalibrasyonun biçimi: α tablosu **düz** (en iyi ile ikincinin farkı %0,04)."""
    return {"olcek": "tam", "olcum_kodu": olcum_kodu, "lumoda_anahtar": "anahtar_lumoda",
            "olcut": "katki (iki kalibrasyon sezonunun toplamı)",
            "en_erken_karar": {"AW23": "2023-11-13", "SS24": "2024-05-06"},
            "kural": {"alfa": 1.0, "izgara_ucunda": False,
                      "tablo": [{"deger": 0.6, "toplam": 700_298_940.10, "gecerli": True},
                                {"deger": 0.8, "toplam": 707_465_484.21, "gecerli": True},
                                {"deger": 1.0, "toplam": 709_701_545.99, "gecerli": True},
                                {"deger": 1.25, "toplam": 709_419_886.47, "gecerli": True},
                                {"deger": 1.5, "toplam": 706_122_310.08, "gecerli": True}]},
            "tekduze": {"oran": 0.40, "izgara_ucunda": False,
                        "tablo": [{"deger": 0.30, "toplam": 682_419_474.54, "gecerli": True},
                                  {"deger": 0.40, "toplam": 683_642_947.94, "gecerli": True},
                                  {"deger": 0.50, "toplam": 681_997_969.91, "gecerli": True}]}}


# ---------------------------------------------------------------------------
# Sahne kaydı (cikti/sahne.json)
# ---------------------------------------------------------------------------

# Enjekte edilen havuz, **gerçek** `hikaye` koduyla ölçülür (doğruluk kaydının `olcutler.dogruluk`
# ile ölçüldüğü gibi): raporun okuduğu her alan adı ve her kimlik kaydı yazan koddan gelir.
# Pencere hafta 0–1, evre 1 hafta 3, evre 2 hafta 4–6 (yarı açık aralıklar); pencerenin günlük
# eğilim hızı 10, günlük λ0 hızı 25 (ikisi birbirinin sabit katı DEĞİL).
SAHNE_EVRE = olcutler.Evre(pencere=(0, 2), evre1=(3, 4), evre2=(4, 7))
# Evre 2'nin ortasındaki hafta yalnız **bir** gün stoklu (o yüzden günlük hızı yüksek): gerçek
# oranın `gün ağırlıklı` ortalama olduğu ancak eşit olmayan günlerde ölçülebilir — bütün haftalar
# 7 günse ağırlıklı ortalama düz ortalamanın kendisidir ve ağırlığı düşüren bir mutasyon fikstürde
# ayırt edilemez (ölçülen raporda bütün haftalar 7 gün: orada ayrım yapılamıyor).
SAHNE_TABAN = {0: (7, 140.0, 70.0), 1: (7, 210.0, 70.0), 2: (7, 140.0, 70.0), 3: (7, 140.0, 70.0),
               4: (7, 70.0, 35.0), 5: (1, 28.0, 14.0), 6: (7, 14.0, 7.0)}
SAHNE_ALT, SAHNE_UST = "Kazak", "Üst Giyim"
SAHNE_MAGAZALAR = (("M001", 3.0), ("M002", 2.0), ("M003", 1.0))
# Mağaza başına çarpan kayması: `0,0054 + 0,013 · i`. Kaymanın **sıfır olmaması** gerekiyor, yoksa
# oranlar üç ondalıkta tam çıkar ve haftalık `fazla`yı HAM değerlerden hesaplayan bir uygulama
# basılan hücrelerin farkıyla aynı sayıyı verir: fikstür o mutasyonu ayırt edemez. 0,0054 sahnenin
# hücresinde hafta 4'ü yuvarlama sınırının (0,xxx5) üstüne taşıyor — ham fark 0,613, basılan
# hücrelerin farkı 0,612 (ölçülen gerçek raporda da aynı ayrışma var: hafta 16).
SAHNE_KAYMA = (0.0054, 0.013)
# option → (dalga, evre 2 eğilim çarpanı). Çarpan küçükse gerçek düşük, yani **fazla** büyük.
# `KZK9`un çarpanı 4: gerçek E1'in ÜSTÜNDE kalıyor (fazla negatif) ve havuzda sayılıyor ama aday
# olamıyor. `KZK0` çarpanı en küçük ama hücresi mikroskobik (adet 0): aday süzgeci onu da düşürür,
# yani sahne havuzun en büyük fazlası DEĞİL — kaydın `sahne` araması gerçekten iş yapıyor.
SAHNE_OPTIONLARI = (("KZK1", 1, 0.25), ("KZK2", 1, 0.50), ("KZK3", 1, 0.80),
                    ("KZK4", 2, 0.20), ("KZK5", 2, 0.45), ("KZK6", 2, 0.75),
                    ("KZK7", 3, 0.30), ("KZK8", 3, 0.60), ("KZK9", 3, 4.00))
SAHNE_MIKRO = ("KZK0", 1, 0.15, 0.0005)


def _sahne_hucresi(carpan: float, olcek: float, kayma: float = 0.0) -> dict:
    """Hafta → (gün, λ0, λ0 eğilimi): evre 2 eğilimi `carpan + kayma` ile ölçeklenir (gerçek oran,
    yani fazla değişir), bütün λ0 `olcek` ile büyür (fazla beklenen adet değişir, oranlar
    değişmez). `kayma` mağaza başına küçük bir fark verir: yüzdeliklerin komşuları eşit çıkmasın,
    yoksa aradeğerleme ağırlığını bozan bir mutasyon fikstürde ayırt edilemez."""
    return {h: (g, l * olcek, e * olcek * (carpan + kayma if h >= 4 else 1.0))
            for h, (g, l, e) in SAHNE_TABAN.items()}


def sahne_egilimi() -> hakem.Egilim:
    """Kazak havuzu: 9 option × 3 mağaza + mikroskobik bir hücre (28 hücre, üç dalga)."""
    satir = []
    hucreler = {(o, m, dalga): _sahne_hucresi(carpan, olcek, SAHNE_KAYMA[0] + SAHNE_KAYMA[1] * i)
                for o, dalga, carpan in SAHNE_OPTIONLARI
                for i, (m, olcek) in enumerate(SAHNE_MAGAZALAR)}
    o, dalga, carpan, olcek = SAHNE_MIKRO
    hucreler[(o, SAHNE_MAGAZALAR[0][0], dalga)] = _sahne_hucresi(carpan, olcek)
    for (option, magaza, dalga), haftalar in hucreler.items():
        for hafta, (gun, lam0, egilimi) in haftalar.items():
            satir.append({"option_id": option, "magaza_id": magaza, "dalga": int(dalga),
                          "alt_kategori": SAHNE_ALT, "ust_kategori": SAHNE_UST, "hafta": hafta,
                          "gun": gun, "lam0": lam0, "lam0_egilim": egilimi})
    return hakem.Egilim(pd.DataFrame(satir), {"sezon": "AW24"})


SAHNE_EGRISI = [1.0, 1.0, 1.0, 1.0, 0.7153, 0.8, 0.8]


def sahne_egrisi() -> pd.DataFrame:
    """Üç dalgada aynı eğri: pencerede 1,0, evre 2'de 0,7153 · 0,8 · 0,8. İlk evre 2 haftasının
    çarpanı **tam değil**: sahnenin hücresinde haftalık fazlanın ham farkı (0,613) basılan
    hücrelerin farkından (0,612) ayrılıyor, yani `·hafta·fazla basılan oranlardan` korunumunu
    fikstür de ısırabiliyor (ölçülen raporda aynı ayrışma hafta 16'da var)."""
    return pd.DataFrame([{"sezon_tipi": "AW", "duzey": "alt_kategori", "grup": SAHNE_ALT,
                          "dalga": d, "hafta": h, "carpan": c, "kaynak": "alt_kategori"}
                         for d in (1, 2, 3) for h, c in enumerate(SAHNE_EGRISI)])


def sahne_kaydi(olcek: str = "tam") -> dict:
    """Sahte `cikti/sahne.json`: **gerçek** `hikaye` koduyla, enjekte edilmiş havuz üstünde."""
    e, egri = sahne_egilimi(), sahne_egrisi()
    evreler = {d: SAHNE_EVRE for d in (1, 2, 3)}
    cizelge = hikaye.sahne_cizelgesi(e, egri, alt=SAHNE_ALT, evreler=evreler)
    adaylar = hikaye.sirala(hikaye.dersi_tasiyanlar(cizelge)).head(5).copy()
    adaylar["ad"] = [f"{x} Kazak" for x in adaylar["option_id"]]
    adaylar["magaza_ad"] = [f"Mağaza {x[-1]}" for x in adaylar["magaza_id"]]
    bas = adaylar.iloc[0]
    haftalar = hikaye.hucre_haftalari(e, egri, bas["option_id"], bas["magaza_id"],
                                      int(hikaye._sahne_satiri(cizelge, bas)["dalga"]),
                                      alt=SAHNE_ALT, evreler=evreler)
    return hikaye.kayit(adaylar, cizelge, haftalar, yol=0, sezon="AW24", evre=SAHNE_EVRE,
                        alt=SAHNE_ALT, olcek=olcek)


# ---------------------------------------------------------------------------
# Tam kayıt ve bozmalar
# ---------------------------------------------------------------------------


_ONBELLEK: dict = {}


def oyun_kaydi(yollar=sabitler.YOLLAR, sezonlar=sabitler.TEST_SEZONLARI, olcek: str = "tam",
               sezon_ayrisir: bool = False) -> dict:
    """Tam `oyun.json` kaydı. **Önbellekli** ve her çağrıda derin kopya döner: doğruluk bloğu 5 yol ×
    2 sezon × 11 kol için gerçek `olcutler.dogruluk`u koşuyor (saniyeler) ve 34 bozma testi bunu
    yeniden kurmamalı. Kopya olmadan bir testin bozması öbürüne sızardı."""
    anahtar = (tuple(int(y) for y in yollar), tuple(sezonlar), olcek, sezon_ayrisir)
    if anahtar not in _ONBELLEK:
        kosular, yol_bilgisi = para_kayitlari(yollar, sezonlar)
        top = toplamlar(kosular, yollar, sezonlar)
        _ONBELLEK[anahtar] = {"olcek": olcek, "kosular": kosular, "yollar": yol_bilgisi,
                              "toplamlar": top,
                              "dogruluk": dogruluk_kaydi(yollar, sezonlar, olcek=olcek,
                                                         sezon_ayrisir=sezon_ayrisir),
                              "bedel": bedel(kosular, top, yollar, sezonlar), "egri_cakismasi": []}
    return copy.deepcopy(_ONBELLEK[anahtar])


def _ayrinti(o: dict, yol: int = 0, sezon: str = "AW24") -> dict:
    return o["dogruluk"]["ayrinti"][f"{yol}_{sezon}"]


def _satir(o: dict, kol: str, yol: int = 0, sezon: str = "AW24") -> dict:
    for s in o["dogruluk"]["satirlar"]:
        if s["kol"] == kol and s["yol"] == yol and s["sezon"] == sezon:
            return s
    raise KeyError((kol, yol, sezon))


def _opt(o: dict, kol: str, yol: int = 0, sezon: str = "AW24") -> dict:
    return o["kosular"][oyun.kosu_adi(yol, sabitler.TUKETICI, sezon, kol)]


def _kural(o: dict, yol: int = 0, sezon: str = "AW24") -> dict:
    return o["kosular"][oyun.kosu_adi(yol, sabitler.KONTROL, sezon)]


def _kirilim(o: dict, kol: str = "E1", yol: int = 0, sezon: str = "AW24") -> dict:
    return _ayrinti(o, yol, sezon)["kollar"][kol]


def _mar(a: dict, sezon: str = "AW24") -> dict:
    return a["sezonlar"][sezon]["maruziyet"]


def _kyt(a: dict, sezon: str = "AW24") -> dict:
    return a["sezonlar"][sezon]["kayit"]


# Her bozma ayrı bir korunum **ailesini** hedefler; test hepsini tek tek koşar ve raporun düştüğünü
# ve mesajın o aileyi adlandırdığını sınar. İkinci alan mesajda **geçmesi gereken** metindir (çoğunda
# bölüm adı; girdi denetimine düşen bozmalarda o denetimin cümlesi).
BOZMALAR: dict = {
    # KEŞİF
    "kesif_kayit_satiri": (lambda o, a, k: a["sezonlar"]["AW24"]["kayit"].update(satir=1), "KEŞİF"),
    "kesif_dilim_toplami": (lambda o, a, k: a["sezonlar"]["AW24"]["maruziyet"]["dilim_satirlari"]
                            .update({"0": 7}), "KEŞİF"),
    "kesif_alt_toplami": (lambda o, a, k: a["sezonlar"]["AW24"]["kayit"]["alt"]["Etek"].update(satir=3),
                          "KEŞİF"),
    "kesif_hakem_dusen": (lambda o, a, k: _ayrinti(o)["hakem_bilgi"].update(dusen_hucre_gun=5), "KEŞİF"),
    "kesif_pencere_lam0": (lambda o, a, k: _ayrinti(o)["pencere_agirligi"].update(lam0=5.0), "KEŞİF"),
    "kesif_capraz_hucre": (lambda o, a, k: a["sezonlar"]["AW24"]["kayit"].update(hucre=9), "KEŞİF"),
    "kesif_yuzdelik": (lambda o, a, k: a["sezonlar"]["AW24"]["maruziyet"].update(p50=0.9), "KEŞİF"),
    # DOĞRULUK
    "dogruluk_alt_lam0": (lambda o, a, k: _ayrinti(o)["kollar"]["E1"]["alt"]["Kazak"].update(lam0=5.0),
                          "DOĞRULUK"),
    "dogruluk_kapsam": (lambda o, a, k: _satir(o, "E1").update(kapsam=0.5), "DOĞRULUK"),
    "dogruluk_yanlilik": (lambda o, a, k: _satir(o, "E1").update(yanlilik_evre1=9.0), "DOĞRULUK"),
    "dogruluk_kahin": (lambda o, a, k: _satir(o, "E3").update(wape=0.3), "DOĞRULUK"),
    "dogruluk_arz_lam0": (lambda o, a, k: _satir(o, "E2a").update(lam0=5.0), "DOĞRULUK"),
    "dogruluk_haftalik_pay": (lambda o, a, k: _ayrinti(o)["kollar"]["E1"]["haftalik"][3]
                              .update(agirlik_payi=0.9), "DOĞRULUK"),
    "dogruluk_kuyruk_n": (lambda o, a, k: _ayrinti(o)["kollar"]["E1"]["kuyruk"].update(n=3), "DOĞRULUK"),
    "dogruluk_toplu_wape": (lambda o, a, k: _satir(o, "E1").update(wape=0.5), "DOĞRULUK"),
    # AYRIŞTIRMA
    "ayristirma_carpim": (lambda o, a, k: _ayrinti(o)["ayristirma"]["evre1"]["bilesenler"]
                          .update(mevsim=2.0), "AYRIŞTIRMA"),
    "ayristirma_log_pay": (lambda o, a, k: _ayrinti(o)["ayristirma"]["evre1"]["log_pay"]
                           .update(yasam=0.1), "AYRIŞTIRMA"),
    "ayristirma_yasam_disi": (lambda o, a, k: _ayrinti(o)["ayristirma"]["evre1"].update(yasam_disi=3.0),
                              "AYRIŞTIRMA"),
    "ayristirma_yanlilik": (lambda o, a, k: _ayrinti(o)["ayristirma"]["evre1"].update(yanlilik=7.0),
                            "AYRIŞTIRMA"),
    "ayristirma_gercek": (lambda o, a, k: _ayrinti(o)["ayristirma"]["evre2"].update(gercek=0.9),
                          "AYRIŞTIRMA"),
    # PARA
    "para_ciro_toplam": (lambda o, a, k: _opt(o, "E1")["olcutler"].update(ciro_toplam=1.0), "PARA"),
    "para_katki": (lambda o, a, k: _opt(o, "E1")["olcutler"].update(katki=1.0), "PARA"),
    "para_arz_alis": (lambda o, a, k: _opt(o, "E2b")["olcutler"].update(arz_alis=1.0), "PARA"),
    "para_kalan": (lambda o, a, k: _opt(o, "E1")["olcutler"].update(cikis_kalan_adet=1.0), "PARA"),
    "para_toplam_katki": (lambda o, a, k: o["toplamlar"]["0"]["E1"]["olcutler"].update(katki=1.0), "PARA"),
    "para_medyan": (lambda o, a, k: o["bedel"]["AW24"]["e3_eksi_e1"].update(medyan=1.0), "PARA"),
    "para_yon_sayisi": (lambda o, a, k: o["bedel"]["AW24"]["e3_eksi_e1"].update(yon_sayisi=5), "PARA"),
    "para_yol_farki": (lambda o, a, k: o["bedel"]["AW24"]["e3_eksi_e1"]["yol_farklari"].update({"2": 1.0}),
                       "PARA"),
    "para_cakisma": (lambda o, a, k: o.update(egri_cakismasi=[{"yol": 0, "sezon": "AW24",
                                                            "kollar": ["E1", "E2a"]}]), "PARA"),
    "para_egri_etiketi": (lambda o, a, k: _opt(o, "E2a").update(egri="E1"), "PARA"),
    "para_sozlesme": (lambda o, a, k: _opt(o, "E1")["korunum"].update(arz_birebir=False), "PARA"),
    "para_ozet_hatasi": (lambda o, a, k: o.update(ozet_hatasi={"bedel": "KeyError: katki"}),
                         "özet hatası"),
    # KONTROL
    "kontrol_alfa": (lambda o, a, k: o["kosular"][oyun.kosu_adi(0, sabitler.KONTROL, "AW24")]
                     ["parametreler"].update(alfa=0.6), "KONTROL"),
    "kontrol_egri": (lambda o, a, k: o["kosular"][oyun.kosu_adi(0, sabitler.KONTROL, "AW24")]
                     .update(egri="E1"), "KONTROL"),
    "kontrol_olcum_kodu": (lambda o, a, k: _opt(o, "E1").update(olcum_kodu="b" * 64), "KONTROL"),
    # --- ikinci tur: ilk turda bozmayla kapsanmayan korunum aileleri ---
    "kesif_alt_stoklu": (lambda o, a, k: _kyt(a)["alt"]["Etek"].update(stoklu_gun=3.0), "KEŞİF"),
    "kesif_alt_satis": (lambda o, a, k: _kyt(a)["alt"]["Etek"].update(duzeltilmis_satis=3.0), "KEŞİF"),
    "kesif_alt_kategori_sayisi": (lambda o, a, k: _kyt(a).update(alt_kategori=9), "KEŞİF"),
    "kesif_devamli_kardes": (lambda o, a, k: _mar(a).update(devamli_ortalama=99.0), "KEŞİF"),
    "kesif_maruziyet_araligi": (lambda o, a, k: _mar(a).update(p90=1.4), "KEŞİF"),
    "kesif_dilim_kenar_sirasi": (lambda o, a, k: _mar(a).update(dilim_kenarlari=[0.3, 0.1, 0.2]),
                                 "KEŞİF"),
    "kesif_dilim_kenar_sayisi": (lambda o, a, k: _mar(a).update(dilim_kenarlari=[0.1, 0.2]), "KEŞİF"),
    "kesif_olculemeyen_dilimi": (lambda o, a, k: _mar(a)["dilim_satirlari"].update({"-1": 5}), "KEŞİF"),
    "kesif_olculemeyen_payi": (lambda o, a, k: _mar(a).update(olculemeyen_payi=0.5), "KEŞİF"),
    "kesif_capraz_ham": (lambda o, a, k: a["sezonlar"]["AW24"]["ham"].update(satir=5), "KEŞİF"),
    "kesif_capraz_maruziyet": (lambda o, a, k: _mar(a).update(ortalama=0.5), "KEŞİF"),
    "kesif_hakem_sezonu": (lambda o, a, k: _ayrinti(o)["hakem_bilgi"].update(sezon="SS25"), "KEŞİF"),
    "kesif_hakem_olculen": (lambda o, a, k: _ayrinti(o)["hakem_bilgi"].update(olculen_hucre_gun=5),
                            "KEŞİF"),
    "kesif_bos_pencere": (lambda o, a, k: _ayrinti(o)["pencere_agirligi"].update(bos_pencere=2),
                          "KEŞİF"),
    "kesif_pencere_grubu": (lambda o, a, k: _ayrinti(o)["pencere_agirligi"].update(grup_sayisi=0),
                            "KEŞİF"),
    "kesif_pencere_paylari": (lambda o, a, k: _ayrinti(o)["pencere_agirligi"].update(evre1_payi=0.9),
                              "KEŞİF"),
    "dogruluk_gercek_kollar_arasi": (lambda o, a, k: _satir(o, "E2a").update(evre1_gercek=0.9),
                                     "DOĞRULUK"),
    "dogruluk_kahin_tahmini": (lambda o, a, k: _satir(o, "E3").update(evre1_tahmin=0.9), "DOĞRULUK"),
    "dogruluk_kahin_yanliligi": (lambda o, a, k: _satir(o, "E3").update(yanlilik_evre2=1.4),
                                 "DOĞRULUK"),
    "dogruluk_alt_wape": (lambda o, a, k: _kirilim(o)["alt"]["Kazak"].update(wape=0.9), "DOĞRULUK"),
    "dogruluk_alt_simetrik": (lambda o, a, k: _kirilim(o)["alt"]["Kazak"].update(simetrik_wape=0.9),
                              "DOĞRULUK"),
    "dogruluk_alt_agirlik": (lambda o, a, k: _kirilim(o)["alt"]["Kazak"].update(agirlik=0.9),
                             "DOĞRULUK"),
    "dogruluk_alt_yanlilik": (lambda o, a, k: _kirilim(o)["alt"]["Kazak"]["egilim_yanliligi"]
                              .update(evre2=9.0), "DOĞRULUK"),
    "dogruluk_alt_kumesi": (lambda o, a, k: _kirilim(o, "E2a")["alt"]
                            .update(Yelek=dict(_kirilim(o, "E2a")["alt"]["Kazak"])), "DOĞRULUK"),
    "dogruluk_egilim_yanliligi": (lambda o, a, k: _kirilim(o)["egilim_yanliligi"].update(evre2=9.0),
                                  "DOĞRULUK"),
    "dogruluk_kuyruk_payi": (lambda o, a, k: _kirilim(o)["kuyruk"].update(agirlik_payi=0.012),
                             "DOĞRULUK"),
    "dogruluk_kuyruk_baslangici": (lambda o, a, k: _kirilim(o)["kuyruk"].update(baslangic=5),
                                   "DOĞRULUK"),
    "dogruluk_egri_boyu": (lambda o, a, k: _satir(o, "E1").update(son_hafta_min=99), "DOĞRULUK"),
    "dogruluk_egri_grubu": (lambda o, a, k: _satir(o, "E1").update(egri_grup_sayisi=0), "DOĞRULUK"),
    "dogruluk_supurme_etiketi": (lambda o, a, k: _satir(o, "E2a_d2_e50").update(esik=200), "DOĞRULUK"),
    "dogruluk_negatif_olcut": (lambda o, a, k: _satir(o, "E1").update(simetrik_wape=-0.1), "DOĞRULUK"),
    "dogruluk_supurme_varsayilani": (lambda o, a, k: _satir(o, "E2a_d4_e200").update(wape=0.9),
                                     "DOĞRULUK"),
    "dogruluk_kol_kumesi": (lambda o, a, k: o["dogruluk"]["kollar"].remove("E2a_d2_e50"), "DOĞRULUK"),
    "dogruluk_satir_tekrari": (lambda o, a, k: o["dogruluk"]["satirlar"]
                               .append(dict(o["dogruluk"]["satirlar"][0])), "DOĞRULUK"),
    "dogruluk_sezon_kumesi": (lambda o, a, k: o["dogruluk"].update(sezonlar=["AW24"]), "DOĞRULUK"),
    "dogruluk_yol_kumesi": (lambda o, a, k: o["dogruluk"].update(yollar=[0, 1, 2, 3]), "DOĞRULUK"),
    "dogruluk_olcegi": (lambda o, a, k: o["dogruluk"].update(olcek="kucuk"), "DOĞRULUK"),
    "ayristirma_alt_carpimi": (lambda o, a, k: _ayrinti(o)["ayristirma"]["alt"]["Kazak"]["evre2"]
                               ["bilesenler"].update(mevsim=2.0), "AYRIŞTIRMA"),
    "ayristirma_bilesen_kumesi": (lambda o, a, k: _ayrinti(o)["ayristirma"]["evre1"].update(
        bilesenler=dict(reversed(list(_ayrinti(o)["ayristirma"]["evre1"]["bilesenler"].items())))),
        "AYRIŞTIRMA"),
    "ayristirma_kolu": (lambda o, a, k: _ayrinti(o).update(ayristirma_kol="E2a"), "AYRIŞTIRMA"),
    "para_arz_adedi": (lambda o, a, k: _opt(o, "E2b")["olcutler"].update(arz_adet=1.0), "PARA"),
    "para_option_sayisi": (lambda o, a, k: _opt(o, "E2b")["olcutler"].update(option_sayisi=1.0), "PARA"),
    "para_bedel_anahtari": (lambda o, a, k: o["bedel"]["AW24"].pop("e2a_eksi_e1"), "PARA"),
    "para_bedel_yol_sayisi": (lambda o, a, k: o["bedel"]["AW24"]["e3_eksi_e1"].update(yol_sayisi=3),
                              "PARA"),
    "para_egri_kimligi_ayni": (lambda o, a, k: _opt(o, "E2a").update(
        egri_kimlik=_opt(o, "E2b")["egri_kimlik"]), "PARA"),
    "para_egri_kimligi_yok": (lambda o, a, k: _opt(o, "E2a").update(egri_kimlik=""), "PARA"),
    "para_kosu_gecersiz": (lambda o, a, k: _opt(o, "E1").update(gecerli=False), "PARA"),
    "para_lumoda_anahtari": (lambda o, a, k: _opt(o, "E1").update(lumoda_anahtar="baskaanahtar"),
                             "PARA"),
    "para_toplam_gecersiz": (lambda o, a, k: o["toplamlar"]["0"]["E1"].update(gecerli=False), "PARA"),
    "para_toplam_kol_kumesi": (lambda o, a, k: o["toplamlar"]["0"].update(
        E9=dict(o["toplamlar"]["0"]["E1"])), "PARA"),
    "para_toplam_kosulari": (lambda o, a, k: o["toplamlar"]["0"]["E1"].update(kosular=[]), "PARA"),
    "para_lumoda_sezon_eksik": (lambda o, a, k: o["kosular"]["lumoda"]["olcutler"].pop("SS25"),
                                "PARA"),
    "para_lumoda_option_tablosu": (lambda o, a, k: o["kosular"]["lumoda"]["option_tablosu"]
                                   .pop("AW24"), "PARA"),
    "para_lumoda_sezon_katkisi": (lambda o, a, k: o["kosular"]["y2_lumoda"]["olcutler"]["AW24"]
                                  .update(katki=1.0), "PARA"),
    # Yalnız sezon toplamını bozar: blok kendi içinde TUTARLI kalır (ciro = sezon + outlet,
    # katki = ciro − arz_alis), bu yüzden `ölçüt·…` korunumları susar ve sırayı
    # `Lumoda·sezon katkıları toplamı` tek başına tutmak zorunda kalır
    "para_lumoda_sezon_toplami": (lambda o, a, k: o["kosular"]["y2_lumoda"]["olcutler"]["AW24"]
                                  .update(ciro_sezon=o["kosular"]["y2_lumoda"]["olcutler"]["AW24"]
                                          ["ciro_sezon"] + 1.0,
                                          ciro_toplam=o["kosular"]["y2_lumoda"]["olcutler"]["AW24"]
                                          ["ciro_toplam"] + 1.0,
                                          katki=o["kosular"]["y2_lumoda"]["olcutler"]["AW24"]
                                          ["katki"] + 1.0), "PARA"),
    "para_yan_ayri_anahtar": (lambda o, a, k: o["bedel"]["AW24"].update(yan_etki=None), "PARA"),
    "para_yan_mansetle_ayni": (lambda o, a, k: o["bedel"]["AW24"]["yan_etki"]["e3_eksi_e1"].update(
        medyan=o["bedel"]["AW24"]["e3_eksi_e1"]["medyan"]), "PARA"),
    "para_yan_yol_farki": (lambda o, a, k: o["bedel"]["toplam"]["yan_etki"]["e3_eksi_e1"]
                           ["yol_farklari"].update({"2": 1.0}), "PARA"),
    # 12.000 TL ölçeğinde bozma: basılan pencere (0,015 M TL = 15.000 TL) bunu **geçirir**, ham
    # kimlik yakalar. Bandın genişlemesinin bedelini ödeyen denetim bu (tur 4 inceleme maddesi 3).
    "para_bedel_yol_farki_ince": (lambda o, a, k: o["bedel"]["AW24"]["e3_eksi_e1"]["yol_farklari"]
                                  .update({"2": o["bedel"]["AW24"]["e3_eksi_e1"]["yol_farklari"]["2"]
                                           + 12_000.0}), "PARA"),
    "para_yan_yol_farki_ince": (lambda o, a, k: o["bedel"]["toplam"]["yan_etki"]["e2b_eksi_e1"]
                                ["yol_farklari"].update(
                                    {"3": o["bedel"]["toplam"]["yan_etki"]["e2b_eksi_e1"]
                                     ["yol_farklari"]["3"] + 12_000.0}), "PARA"),
    "para_yan_medyani": (lambda o, a, k: o["bedel"]["toplam"]["yan_etki"]["e2a_eksi_e1"]
                         .update(medyan=1.0), "PARA"),
    "para_brut_kar": (lambda o, a, k: _opt(o, "E1")["olcutler"].update(brut_kar=1.0), "PARA"),
    # Lumoda'nın ölçütleri sezon anahtarlı: bozma şekle uymalı, yoksa kaydı bozmaz **şeklini** bozar
    "para_arz_sifir": (lambda o, a, k: [b.update(arz_adet=0.0)
                                        for x in o["kosular"].values()
                                        for b in (x["olcutler"].values() if x["kol"] == "lumoda"
                                                  else [x["olcutler"]])], "PARA"),
    "kontrol_kalibrasyon_secilen": (lambda o, a, k: k["kural"].update(alfa=0.8), "KONTROL"),
    "kontrol_izgara_ucunda": (lambda o, a, k: k["kural"].update(izgara_ucunda=True), "KONTROL"),
    "kontrol_izgara_ucu_kaydi": (lambda o, a, k: k["tekduze"].update(izgara_ucunda=True), "KONTROL"),
    "kontrol_kalibrasyon_olcegi": (lambda o, a, k: k.update(olcek="kucuk"), "KONTROL"),
    "kontrol_kisa_izgara": (lambda o, a, k: k["kural"].update(tablo=k["kural"]["tablo"][:2]),
                            "KONTROL"),
    "kontrol_tekrarli_deger": (lambda o, a, k: k["kural"]["tablo"]
                               .append(dict(k["kural"]["tablo"][0])), "KONTROL"),
    "kontrol_kural_kolu": (lambda o, a, k: _kural(o).update(kol=sabitler.TUKETICI), "KONTROL"),
    "sinirlar_asimetri": (lambda o, a, k: _satir(o, "E0").update(
        yanlilik_evre1=1.5, evre1_tahmin=_satir(o, "E0")["evre1_gercek"] * 1.5), "SINIRLAR"),
    "sinirlar_kuyruk_agir": (lambda o, a, k: [x["kuyruk"].update(agirlik_payi=0.5)
                                              for x in _ayrinti(o)["kollar"].values()], "SINIRLAR"),
    "sinirlar_kuyruk_medyani": (lambda o, a, k: _kirilim(o)["kuyruk"].update(medyan=None), "SINIRLAR"),
    # --- üçüncü tur: yeni eklenen tripwire'lar ---
    "para_markdown_cirodan_buyuk": (lambda o, a, k: _opt(o, "E1")["olcutler"]
                                    .update(markdown_tl=9e9), "PARA"),
    "para_indirilen_option": (lambda o, a, k: _opt(o, "E1")["olcutler"]
                              .update(indirilen_option=9e9), "PARA"),
    "para_option_tablosu_yok": (lambda o, a, k: _opt(o, "E1").update(option_tablosu=""), "PARA"),
    "dogruluk_alt_agirlik_sifir": (lambda o, a, k: [x.update(agirlik=0.0) for x in
                                                    _kirilim(o)["alt"].values()], "DOĞRULUK"),
    "kesif_option_hucreden_buyuk": (lambda o, a, k: _kyt(a).update(option=9_999_999), "KEŞİF"),
    "kesif_kardessiz_satir": (lambda o, a, k: _mar(a).update(kardessiz_satir=9_999_999), "KEŞİF"),
    "kesif_capraz_ogrenilen": (lambda o, a, k: a["sezonlar"]["AW24"]
                               .update(ogrenilen="baskakimlik"), "KEŞİF"),
    "ayristirma_evre_orani": (lambda o, a, k: _ayrinti(o)["ayristirma"]["evre1"].update(tahmin=0.0),
                              "AYRIŞTIRMA"),
    # SAHNE'nin önsözünün dayandığı ölçüm: sahnenin alt kategorisi λ0 ağırlığında en büyük
    "sahne_alt_agirligi": (lambda o, a, k: _agirligi_takasla(o), "SAHNE"),
}

def _agirligi_takasla(o: dict, sezon: str = "AW24") -> None:
    """Sahnenin alt kategorisinin λ0 ağırlığını başka bir alt kategoriyle **takaslar**: SAHNE'nin
    önsözü "en ağır alt kategori" diyor ve o cümle bir `bulgu` korunumuna dayanıyor. Takas, ağırlık
    toplamını (1) ve pozitifliği bozmaz — bu yüzden yalnız o bulgu düşer, komşu korunumlar değil."""
    for kol in _ayrinti(o, 0, sezon)["kollar"].values():
        alt_ = kol["alt"]
        oteki = sorted(a for a in alt_ if a != hikaye.ALT_KATEGORI)[0]
        alt_[hikaye.ALT_KATEGORI]["agirlik"], alt_[oteki]["agirlik"] = (
            alt_[oteki]["agirlik"], alt_[hikaye.ALT_KATEGORI]["agirlik"])


def _haftayi_kaydir(sh: dict) -> None:
    """Özetin haftasını, fazlanın en büyük olmadığı bir evre 2 haftasına taşır — **aday kopyasını
    da** aynı haftaya. Hedef hafta bir kez hesaplanır: iki kopyayı ayrı ayrı hesaplayan bir bozma,
    ilk güncellemeden sonra başka bir hafta seçip ikisini ayırıyor ve `·aday listesinin başı`
    korunumunu da düşürüyordu (bozma iki korunumu birden alıyordu)."""
    hedef = int([h["hafta"] for h in sh["haftalar"]
                 if int(h["hafta"]) != int(sh["sahne"]["hafta"])][0])
    sh["sahne"]["hafta"] = hedef
    sh["adaylar"][0]["hafta"] = hedef


# Sahne bozmaları **sahne kaydını** alır (öbürleri üç kaydı); `yaz` hangi imzayı çağıracağını
# `SAHNE_BOZMALARI` üyeliğinden bilir. Her bozma mümkün olduğunca **tek** korunumu yalıtıyor:
# yorumlarda hangi korunumu düşürdüğü ve yalıtıp yalıtmadığı yazılı.
SAHNE_BOZMALARI: dict = {
    # Kaydın tazeliği `hazirla`da denetli (korunum değil, `Eksik`): mesaj dosyayı adlandırır
    "sahne_kod": (lambda sh: sh.update(kod="eskikod"), "sahne.json"),
    "sahne_surum": (lambda sh: sh.update(surum=99), "sahne.json"),
    "sahne_olcek": (lambda sh: sh.update(olcek="kucuk"), "sahne.json"),
    "sahne_yolu": (lambda sh: sh.update(yol=3), "SAHNE"),          # ·yol, sezon ve alt kategori
    # Sahnenin kimliği aday listesinin başından ayrılıyor (ZORUNLU korunum; yalıtır: sıralama ve
    # oranlar olduğu gibi kalıyor)
    "sahne_aday_basi": (lambda sh: sh["sahne"].update(option_id=sh["adaylar"][1]["option_id"]),
                        "SAHNE"),
    # Aday listesinin sırası bozuluyor, sahne yerinde kalıyor (yalıtır: ·adaylar fazlaya göre sıralı)
    "sahne_aday_sirasi": (lambda sh: sh["adaylar"].insert(1, sh["adaylar"].pop(3)), "SAHNE"),
    # Özetin fazlası basılan iki orandan ayrışıyor (yalıtır: ·sahne·fazla basılan oranlardan;
    # aralık ve yüzdelik denetimleri bir binde kaymaya duyarsız)
    "sahne_fazla": (lambda sh: sh["sahne"].update(fazla=sh["sahne"]["fazla"] - 0.001), "SAHNE"),
    # Bir haftanın fazlası basılan hücrelerinden ayrışıyor (·hafta·fazla basılan oranlardan)
    "sahne_haftalik_fazla": (lambda sh: sh["haftalar"][2].update(
        fazla=sh["haftalar"][2]["fazla"] + 0.002), "SAHNE"),
    # Özetin haftası, basılan fazlanın en büyük olduğu hafta DEĞİL (hangi hafta olduğu kayıttan
    # okunur: fikstürde en büyük fazla son haftada, sabit bir dizin bozmayı etkisiz bırakıyordu).
    # Aday kopyası da birlikte kaydırılıyor ki yalnız `·en fazla veren hafta` düşsün (yoksa
    # `·aday listesinin başı` da düşer ve bozma iki korunumu birden alır)
    "sahne_hafta": (_haftayi_kaydir, "SAHNE"),
    "sahne_ustte_hafta": (lambda sh: sh["sahne"].update(
        ustte_hafta=sh["sahne"]["ustte_hafta"] - 1), "SAHNE"),
    "sahne_evre2_araligi": (lambda sh: sh["sahne"].update(
        evre2_araligi=[sh["sahne"]["evre2_araligi"][0], sh["sahne"]["evre2_araligi"][1] + 1]),
        "SAHNE"),
    "sahne_evre2_gun": (lambda sh: sh["sahne"].update(evre2_gun=sh["sahne"]["evre2_gun"] + 7),
                        "SAHNE"),
    "sahne_kesirli_gun": (lambda sh: sh["haftalar"][0].update(gun=6.5), "SAHNE"),
    # Gün ağırlıklı ortalamadan ayrışma: özetin gerçek oranı iki binde kayıyor, `fazla` ile aday
    # kopyası birlikte kaydırılıyor ki yalnız bu korunum düşsün
    "sahne_gercek_oran": (lambda sh: (sh["sahne"].update(
        gercek_oran=sh["sahne"]["gercek_oran"] + 0.002, fazla=sh["sahne"]["fazla"] - 0.002),
        sh["adaylar"][0].update(gercek_oran=sh["adaylar"][0]["gercek_oran"] + 0.002)), "SAHNE"),
    "sahne_e1_oran": (lambda sh: (sh["sahne"].update(
        e1_oran=sh["sahne"]["e1_oran"] - 0.002, fazla=sh["sahne"]["fazla"] - 0.002),
        sh["adaylar"][0].update(e1_oran=sh["adaylar"][0]["e1_oran"] - 0.002)), "SAHNE"),
    # Haftalık adetlerin toplamı özetten ayrışıyor (yalıtır: ·fazla beklenen adet haftalardan;
    # tanımdan kurma `fazla` sütununu okuyor, haftalık adedi değil)
    "sahne_haftalik_adet": (lambda sh: sh["haftalar"][0].update(
        fazla_beklenen_adet=sh["haftalar"][0]["fazla_beklenen_adet"] * 3), "SAHNE"),
    # Tanımdan kurma penceresinden çıkıyor (yalıtır: ·fazla beklenen adet tanımdan)
    "sahne_pencere_lam0": (lambda sh: sh["sahne"].update(
        pencere_lam0=sh["sahne"]["pencere_lam0"] * 1.2), "SAHNE"),
    "sahne_dalga_hucre": (lambda sh: sh["konum"]["dalgalar"][0].update(
        hucre=sh["konum"]["dalgalar"][0]["hucre"] + 1), "SAHNE"),
    # Option bloğunun hücre sayımı mağaza sayısının altına düşüyor: bir (option × mağaza) kümesinde
    # olamaz (yalıtır: dalga toplamı kimliği option bloğunu görmüyor)
    "sahne_option_hucre": (lambda sh: sh["konum"]["option"].update(hucre=1), "SAHNE"),
    # Option'ın mağazaları arasında E1 oranı değişiyor: eğri option-dalga düzeyinde okunuyor, bu
    # yüzden değişemez — raporun "bu hücrelerde E1 oranı aynı" cümlesi buna dayanıyor
    "sahne_option_e1": (lambda sh: sh["konum"]["option"].update(
        en_az_e1=sh["konum"]["option"]["en_cok_e1"] - 0.01), "SAHNE"),
    "sahne_havuz_araligi": (lambda sh: sh["konum"]["dalgalar"][0].update(
        en_az_fazla=sh["konum"]["dalgalar"][0]["en_cok_fazla"]), "SAHNE"),
    # Medyan 90. yüzdeliğin üstüne çıkıyor ama uçların içinde kalıyor (yalıtır: ·yüzdelikler sıralı)
    "sahne_yuzdelik_sirasi": (lambda sh: sh["konum"]["havuz"].update(
        medyan_fazla=sh["konum"]["havuz"]["yuzdelik"]["90"] + 0.001), "SAHNE"),
    # Aradeğerleme ağırlığı (yalıtır: ·yüzdelik komşu sıra istatistiklerinden)
    "sahne_yuzdelik_agirligi": (lambda sh: sh["konum"]["havuz"]["yuzdelik_komsu"]["95"].update(
        agirlik=0.0), "SAHNE"),
    "sahne_yuzdelik_ustu": (lambda sh: sh["konum"]["havuz"]["yuzdelik_ustu"].update(
        **{"95": sh["konum"]["havuz"]["yuzdelik_ustu"]["90"] + 5}), "SAHNE"),
    # Sahnenin fazlası dalgasının aralığının dışına çıkıyor (kümenin kendi aralığı sıralı kalıyor)
    "sahne_dalga_disinda": (lambda sh: [
        d.update(en_cok_fazla=d["medyan_fazla"]) for d in sh["konum"]["dalgalar"]
        if int(d["dalga"]) == int(sh["sahne"]["dalga"])], "SAHNE"),
}
BOZMALAR = {**BOZMALAR, **SAHNE_BOZMALARI}


def olcutleri_ayristir(o: dict, yol: int = 0, sezonlar=sabitler.TEST_SEZONLARI) -> None:
    """E2a'nın kuyruk ölçütünü E2b'nin altına indirir: birleşik ölçütlerin en iyisi E2b kalır, kuyruğun
    en iyisi E2a olur. Gerçek ölçümün karakteri bu (E2b birleşikte, E2a kuyrukta kazanıyor); sahte
    kayıtta bütün ölçütlerin en iyisi E2b olduğu için raporun okuma cümlesi orada sınanamıyordu.

    Yalnız satırın `kuyruk_ort_mutlak` alanına dokunur: o alanı başka bir basılan değere bağlayan
    korunum yok (kırılımın `kuyruk`u ayrı okunur), bu yüzden kayıt tutarlı kalır."""
    for sezon in sezonlar:
        e2b = _satir(o, "E2b", yol, sezon)["kuyruk_ort_mutlak"]
        _satir(o, "E2a", yol, sezon)["kuyruk_ort_mutlak"] = 0.5 * e2b


def manseti_isaretle(o: dict, isaret: int, yan_sifir: bool = False) -> None:
    """E3'ün katkı kaymasını `isaret` ile ölçekler: manşet medyanı pozitif (+1), **negatif** (−1) ya
    da tam sıfır (0) olur. Gerçek ölçümde manşet **negatif** (E3, E1'den az para yapıyor), yani
    raporun okuma cümlesi üç durumu da doğru söylemek zorunda.

    `yan_sifir` ayrıca yan etki farklarını da sıfırlar: o zaman bir sezonun manşet medyanı ile yan
    etki medyanı **ikisi de tam 0** olur ve `yan etki·manşetten ayrı` korunumu o hücre için
    sağlanamaz (eşitsizlik iddiası). Rapor o hücreyi **düşürmek** zorunda, eşiği gevşetmek değil.
    Ölçütler kaydın kendi içinde tutarlı kalsın diye ciro da aynı oranda kaydırılır."""
    for yol in sabitler.YOLLAR:
        for sezon in sabitler.TEST_SEZONLARI:
            for kol in sabitler.PARA_KOLLARI:
                r = _opt(o, kol, int(yol), sezon)
                if kol == "E3":
                    taban = _opt(o, "E1", int(yol), sezon)["olcutler"]
                    kayma = isaret * (r["olcutler"]["ciro_toplam"] - taban["ciro_toplam"])
                    ciro = taban["ciro_toplam"] + kayma
                    r["olcutler"].update(_olcutler(0.93 * ciro, 0.07 * ciro,
                                                   r["olcutler"]["arz_alis"],
                                                   r["olcutler"]["arz_adet"],
                                                   r["olcutler"]["cikis_kalan_magaza_adet"],
                                                   r["olcutler"]["cikis_kalan_depo_adet"]))
                if yan_sifir:
                    r["yan_etki"]["ciro_farki_test_disi"] = float(
                        _opt(o, "E1", int(yol), sezon)["yan_etki"]["ciro_farki_test_disi"])
    top = toplamlar(o["kosular"], sabitler.YOLLAR, sabitler.TEST_SEZONLARI)
    o["toplamlar"] = top
    o["bedel"] = bedel(o["kosular"], top, sabitler.YOLLAR, sabitler.TEST_SEZONLARI)


def yaz(cikti: Path, bozuk: str | None = None, yollar=sabitler.YOLLAR,
        sezonlar=sabitler.TEST_SEZONLARI, olcek: str = "tam", analiz_kodu: str = "analizkodu",
        kalibrasyon: dict | None = None, olcut_ayrisir=False,
        sezon_ayrisir: bool = False, manset_isareti: int | None = None,
        yan_sifir: bool = False) -> dict:
    """Sahte `oyun.json`, `analiz.json`, `kalibrasyon.json` ve `sahne.json`'u `cikti`ya yazar;
    `bozuk` verilirse `BOZMALAR[bozuk]` uygulanır. **Yalnız** verilen dizine yazar (testte
    `tmp_path`)."""
    cikti = Path(cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    o = oyun_kaydi(yollar, sezonlar, olcek, sezon_ayrisir)
    a = analiz_kaydi(0, sezonlar, olcek, analiz_kodu)
    k = kalibrasyon if kalibrasyon is not None else kalibrasyon_kaydi()
    sh = sahne_kaydi(olcek)
    if olcut_ayrisir:
        # `olcut_ayrisir="AW24"` yalnız o sezonu ayrıştırır: SINIRLAR'ın "bir hücre ayrışıyor, öbürü
        # hemfikir" dalı (mesajın sezon listesi) ancak böyle koşulur
        olcutleri_ayristir(o, sezonlar=((olcut_ayrisir,) if isinstance(olcut_ayrisir, str)
                                        else sabitler.TEST_SEZONLARI))
    if manset_isareti is not None or yan_sifir:
        manseti_isaretle(o, 1 if manset_isareti is None else manset_isareti, yan_sifir)
    if bozuk is not None:
        if bozuk in SAHNE_BOZMALARI:
            BOZMALAR[bozuk][0](sh)
        else:
            BOZMALAR[bozuk][0](o, a, k)
    for ad, icerik in (("oyun.json", o), ("analiz.json", a), ("kalibrasyon.json", k),
                       (hikaye.SAHNE_ADI, sh)):
        (cikti / ad).write_text(json.dumps(icerik, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"oyun": o, "analiz": a, "kalibrasyon": k, "sahne": sh}

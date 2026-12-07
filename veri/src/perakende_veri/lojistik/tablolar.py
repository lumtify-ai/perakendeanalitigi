"""Katman montaji: yayim sirasi (`TABLOLAR`), sutun beyaz listesi (`SUTUNLAR`), `katmani_kur`.

Yayimlanan her tablo `SUTUNLAR`'daki sutunlarla, o sirayla yazilir; listede olmayan sutun
yazilmaz (sizinti kapisi, `uret.yaz` de sinar). Gizli gercek hicbir tabloya girmez:
`gizli.GIZLI_ADLAR`'daki hicbir ad sutun degildir ve gerceklesen tablolar yalniz sonuc
tasir (dakika, metre, TL, sayi).

Gerceklesen tablolar (Lumoda'nin bugunku planlarinin yol 0 olcumu, `olc` uzerinden):

- `lumoda_rota`: Lumoda'nin rota plani (`RotaPlani`; parsiyel satirlar dahil).
- `lumoda_rota_durak`: rotali plan satiri basina planlanan ve gerceklesen varis, teslim,
  bekleme, ihlaller. `bosaltma_dk` YAZILMAZ: yayimlanan `magaza_teslim` sabitlerine tek
  bolmeyle gizli bosaltma carpanini verirdi.
- `lumoda_rota_maliyet`: `RotaOlcumu.sefer`; km, sure, TL, bekleme, ihlaller. Surenin alt
  kalemleri (`surus_dk`, `mola_dk`, `dinlenme_dk`, `bosaltma_dk`) YAZILMAZ.

Ne acik (R16, R17): yol 0'da Lumoda'nin yasadigi sonuclar yayimlanir. Ilk duraga varis o
gun o yondeki ilk bacagin trafigini verir. Trafik gurultusu YONLU kesim basinadir (gizli.py):
donus bacagi gidisin cekilisini paylasmaz, bu yuzden `donus_dk` / `sure_dk` / `tl`'den
bosaltma carpani ayrilamaz (`test_bosaltma_geri_cozulemez`). Seyrek istisna (R18): ayni gun
ayni magazada son duragini yapip ayni gun donen, paleti farkli iki arac (bolunmus teslimat;
arac tipi ve teslim dakikasi farkli olabilir) donus ve bosaltma cekilislerini paylasir; iki
denklem iki bilinmeyen verir, donus saatleri taranarak cozulur. Gorev 12 sayimi (son dunya):
KUCUK'te 3 magaza-gun birebir, 10 magaza-gunde gercek deger en cok 3 adayin icinde; TAM'da
ayni (3 ve 10, 12 cift). Yol 1-4 hakkinda hicbir tablo bilgi tasimaz.
- `toplama_gerceklesen`: Lumoda toplama planinin `ToplamaOlcumu.tur`'u (tur basina).
- `iade_isleme_gerceklesen`: Lumoda iade planinin `IadeOlcumu.koli`'si (koli basina).

Dugum ve mesafe aday tesisleri de tasir (`dugum_tablosu(magaza, aday_tesis_tablosu())`):
adaylar magazalardan sonra gelir, var olan `dugum_no`'lar (gizli cekilis anahtari)
degismez; Lumoda'nin rota olcumu adaysiz tablolarla yapilanin aynisidir (test).
"""

from __future__ import annotations

import pandas as pd

from . import depo, fizik, tasima, teslimat, toplama
from .ag import aday_tesis_tablosu, ana_hat_tarifesi_uret
from .girdi import girdi_oku
from .iade import iade_gelis_uret
from .sabitler import LOJ_TOHUM, Olcek

# Katmanin bicim surumu (`meta.json`): tablo ya da sutun degisirse artar.
KATMAN_SURUMU = 1


class Katman(dict):
    """`TABLOLAR` sirasinda tablo sozlugu; kuruldugu `olcek` ve `tohum`'u tasir (`uret.yaz`
    bunlari `meta.json`'a yazar)."""

    def __init__(self, tablolar, olcek: str, tohum: int):
        super().__init__(tablolar)
        self.olcek = olcek
        self.tohum = int(tohum)


# Yayim sirasi (parquet, DuckDB ve README bu sirayi izler).
TABLOLAR: tuple[str, ...] = (
    "urun_fizik", "koli_tipi", "palet_tipi", "teslimat", "magaza_akisi", "depo_bolge",
    "depo_lokasyon", "yerlesim", "toplama_emri", "toplama_satiri", "toplayici", "vardiya",
    "toplama_gerceklesen", "arac_tipi", "parsiyel_tarife", "filo", "surucu_kurali",
    "magaza_teslim", "dugum", "mesafe", "lumoda_rota", "lumoda_rota_durak",
    "lumoda_rota_maliyet", "aday_tesis", "ana_hat_tarifesi", "iade_gelis",
    "iade_isleme_gerceklesen",
)

# Beyaz liste: yazilan sutunlarin TAMAMI, yazilis sirasiyla.
SUTUNLAR: dict[str, tuple[str, ...]] = {
    "urun_fizik": ("urun_id", "hacim_dm3", "agirlik_kg", "katlanabilir", "askili"),
    "koli_tipi": ("koli_tipi", "en_cm", "boy_cm", "yukseklik_cm", "hacim_dm3", "max_kg",
                  "birim_tl"),
    "palet_tipi": ("palet_tipi", "en_cm", "boy_cm", "yukseklik_cm", "max_kg",
                   "palet_basina_koli", "koli_tipi"),
    "teslimat": ("teslimat_id", "tarih", "varis_tarihi", "varis_yayimli", "hedef",
                 "adet_replenishment", "adet_ilk_dagitim", "adet_acilis_transferi",
                 "adet_outlet_akisi", "adet", "satir", "hacim_dm3", "agirlik_kg", "koli",
                 "palet"),
    "magaza_akisi": ("akis_id", "tarih", "varis_tarihi", "kaynak", "hedef", "tip", "adet",
                     "hacim_dm3", "agirlik_kg", "koli", "palet", "km", "parsiyel_tl"),
    "depo_bolge": ("bolge", "x0", "y0", "x1", "y1"),
    "depo_lokasyon": ("lokasyon_id", "lokasyon_no", "bolge", "koridor", "raf", "seviye", "goz",
                      "x", "y", "hacim_dm3"),
    "yerlesim": ("urun_id", "gecerli_bas", "gecerli_bit", "lokasyon_id"),
    "toplama_emri": ("emir_id", "tip", "hedef", "tarih", "dusme_dk", "kesim_dk"),
    "toplama_satiri": ("emir_id", "urun_id", "adet", "lokasyon_id"),
    "toplayici": ("toplayici_id", "toplayici_no"),
    "vardiya": ("haftanin_gunu", "vardiya", "bas_dk", "bit_dk", "kisi"),
    "toplama_gerceklesen": ("tarih", "tur_no", "toplayici_id", "bas_dk", "bit_dk", "satir",
                            "adet", "hacim_dm3", "yurume_m", "mesai_disi", "aktif_toplayici"),
    "arac_tipi": ("arac_tipi", "palet", "hacim_m3", "agirlik_kg", "km_tl", "sefer_tl",
                  "surucu_saat_tl", "hiz_carpani", "boy_m"),
    "parsiyel_tarife": ("km_alt", "km_ust", "palet_tl"),
    "filo": ("arac_id", "arac_tipi", "sahiplik"),
    "surucu_kurali": ("kesintisiz_surus_dk", "mola_dk", "gunluk_surus_dk",
                      "gunluk_dinlenme_dk", "haftalik_surus_dk"),
    "magaza_teslim": ("magaza_id", "pencere_bas_dk", "pencere_bit_dk", "bosaltma_sabit_dk",
                      "bosaltma_palet_dk", "rampa", "max_arac_tipi"),
    "dugum": ("dugum_id", "dugum_no", "tip", "sehir", "bolge", "enlem", "boylam"),
    "mesafe": ("kaynak", "hedef", "hava_km", "km", "plan_dk"),
    "lumoda_rota": ("tarih", "rota_no", "kaynak", "arac_tipi", "cikis_dk", "sira",
                    "teslimat_id", "pay"),
    "lumoda_rota_durak": ("tarih", "rota_no", "sira", "teslimat_id", "hedef", "pay", "palet",
                          "hedef_gun", "planlanan_varis_dk", "gerceklesen_varis_dk",
                          "teslim_dk", "varis_gunu", "bekleme_dk", "gun_kaymasi",
                          "pencere_ihlali", "zamaninda"),
    "lumoda_rota_maliyet": ("tarih", "rota_no", "kaynak", "arac_tipi", "cikis_dk", "durak",
                            "palet", "hacim_dm3", "agirlik_kg", "km", "sure_dk", "bekleme_dk",
                            "donus_dk", "tl", "kiralik", "kapasite_ihlali", "surucu_ihlali",
                            "pencere_ihlali_durak"),
    "aday_tesis": ("tesis_id", "sehir", "bolge", "enlem", "boylam", "tur", "yillik_sabit_tl",
                   "acilis_tl", "kapasite_palet_hafta", "el_degistirme_tl_palet"),
    "ana_hat_tarifesi": ("tesis_id", "km", "tir_sefer_tl"),
    "iade_gelis": ("iade_id", "tarih", "gelis_dk", "urun_id", "adet", "kaynak"),
    "iade_isleme_gerceklesen": ("tarih", "koli_no", "koli_tipi", "hedef_lokasyon_id",
                                "hedef_bolge", "satir", "adet", "hacim_dm3", "agirlik",
                                "hacim_dolulugu", "kapasite_ihlali", "yerlestirme_m",
                                "dagitim_m", "iscilik_sn"),
}

if tuple(SUTUNLAR) != TABLOLAR:
    raise AssertionError("SUTUNLAR TABLOLAR sirasinda olmali")


def yayim_sec(ad: str, df: pd.DataFrame) -> pd.DataFrame:
    """Tablonun beyaz listedeki sutunlari, o sirayla. Eksik sutun hata verir (sessizce
    bos sutun yazilmaz); listede olmayan sutun dusurulur."""
    sut = list(SUTUNLAR[ad])
    eksik = [c for c in sut if c not in df.columns]
    if eksik:
        raise ValueError(f"{ad}: beyaz listedeki sutun tabloda yok: {eksik}")
    return df.loc[:, sut].reset_index(drop=True)


def katmani_kur(olcek: Olcek = "tam", tohum: int = LOJ_TOHUM) -> Katman:
    """Yayimlanan girdilerden katmani kurar; `TABLOLAR` sirasinda, `SUTUNLAR` sutunlariyla.

    Once girdi tablolari (fizik, tasima, teslimat, depo, toplama, ag, iade) kurulur ve beyaz
    listeye indirilir. Lumoda'nin planlari ve yol 0 olcumleri bu YAYIMA GIDEN tablolardan,
    serilerin kullanacagi ayni yoldan (`olc.lumoda_planlari`, `olc.*_olc`) uretilir; boylece
    dosyadan okunan katmanda Lumoda'yi olcmek yayimlanan gerceklesenleri verir (spec §6).
    """
    from .olc import LojistikVeri, iade_olc, lumoda_planlari, rota_olc, toplama_olc

    g = girdi_oku(olcek)
    urun_fizik = fizik.urun_fizik_uret(g.urun, tohum=tohum)
    aday = aday_tesis_tablosu()
    dugum = tasima.dugum_tablosu(g.magaza, aday)
    mesafe = tasima.mesafe_uret(dugum)
    tes, tes_satir = teslimat.teslimat_uret(g, urun_fizik, mesafe)
    lokasyon = depo.depo_lokasyon_uret()
    aralik = depo.yerlesim_araliklari(g.sezon)
    aktif = depo.aktif_urunler(tes_satir, tes, g.online_satis, g.online_iade, aralik)
    yerlesim = depo.lumoda_yerlesim(g.urun, g.sezon, aktif, lokasyon)
    emir = toplama.toplama_emri_uret(tes, g.online_satis)
    vardiya = toplama.vardiya_tablosu()
    arac = tasima.arac_tipi_tablosu()
    girdi_tablolari = {
        "urun_fizik": urun_fizik,
        "koli_tipi": fizik.koli_tipi_tablosu(),
        "palet_tipi": fizik.palet_tipi_tablosu(),
        "teslimat": tes,
        "magaza_akisi": teslimat.magaza_akisi_uret(g, urun_fizik, mesafe),
        "depo_bolge": depo.depo_bolge_tablosu(),
        "depo_lokasyon": lokasyon,
        "yerlesim": yerlesim,
        "toplama_emri": emir,
        "toplama_satiri": toplama.toplama_satiri_uret(emir, tes_satir, g.online_satis, yerlesim),
        "toplayici": toplama.toplayici_tablosu(vardiya),
        "vardiya": vardiya,
        "arac_tipi": arac,
        "parsiyel_tarife": tasima.parsiyel_tarife_tablosu(),
        "filo": tasima.filo_tablosu(),
        "surucu_kurali": tasima.surucu_kurali_tablosu(),
        "magaza_teslim": tasima.magaza_teslim_uret(g.magaza, tohum=tohum),
        "dugum": dugum,
        "mesafe": mesafe,
        "aday_tesis": aday,
        "ana_hat_tarifesi": ana_hat_tarifesi_uret(mesafe, arac, aday),
        "iade_gelis": iade_gelis_uret(g, tohum=tohum),
    }
    del g, tes_satir, aktif
    veri = LojistikVeri({ad: yayim_sec(ad, df) for ad, df in girdi_tablolari.items()}, tohum=tohum)
    del girdi_tablolari

    # Lumoda'nin planlari tam pencerede kurulur ve yol 0'da olculur
    plan = lumoda_planlari(veri)
    r = rota_olc(plan["rota"], veri, 0)
    cikti = {
        "lumoda_rota": yayim_sec("lumoda_rota", plan["rota"]),
        "lumoda_rota_durak": yayim_sec("lumoda_rota_durak", r.durak),
        "lumoda_rota_maliyet": yayim_sec("lumoda_rota_maliyet", r.sefer),
    }
    del r
    cikti["toplama_gerceklesen"] = yayim_sec(
        "toplama_gerceklesen", toplama_olc(plan.pop("toplama"), veri, 0).tur)
    cikti["iade_isleme_gerceklesen"] = yayim_sec(
        "iade_isleme_gerceklesen", iade_olc(plan.pop("iade"), veri, 0).koli)
    tum = {**veri.tablolar, **cikti}
    return Katman({ad: tum[ad] for ad in TABLOLAR}, olcek=olcek, tohum=tohum)

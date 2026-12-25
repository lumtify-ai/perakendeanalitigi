"""İki küçük dünya: hızlı testler TAM katmanı okumadan çalışsın.

`oyuncak_veri`: Gebze, üç aday tesis ve yedi şehirde on mağaza; tablolar katmanın kendi kurucularıyla. Ölçülen günler
(`GUNLER`) 2023-01-02 pazartesiden iki hafta. Ankara'nın M004'ü bir gün 40 palet alır (kamyona sığmaz, üç sefere bölünür);
son parçanın aracı M005'i de götürür. Erzurum ve Adana 830 km'nin ötesindedir. İzmir'e ve Bursa'ya `GUNLER`'de teslimat yoktur:
İzmir'inki sonradan başlar (yeni açılan mağaza), Bursa'nınki hiç yoktur.

`el_tablolari`: elle hesaplanan bedeller için DEPO, ANKARA tesisi ve A, B, C mağazaları; yuvarlak mesafe ve süreler.
"""

from __future__ import annotations

import pandas as pd

from perakende_veri.lojistik import ag, tasima
from perakende_veri.lojistik.olc import LojistikVeri
from perakende_veri.lojistik.sabitler import LOJ_TOHUM

GUNLER = pd.date_range("2023-01-02", "2023-01-15")
SONRA = pd.Timestamp("2023-03-06")

MAGAZA = pd.DataFrame([
    ("M001", "İstanbul", "Marmara", 41.016, 28.980), ("M002", "İstanbul", "Marmara", 41.043, 29.010),
    ("M003", "Eskişehir", "İç Anadolu", 39.777, 30.520), ("M004", "Ankara", "İç Anadolu", 39.925, 32.855),
    ("M005", "Ankara", "İç Anadolu", 39.890, 32.800), ("M006", "Kayseri", "İç Anadolu", 38.722, 35.487),
    ("M007", "Erzurum", "Doğu Anadolu", 39.905, 41.265), ("M008", "Adana", "Akdeniz", 37.000, 35.321),
    ("M009", "İzmir", "Ege", 38.423, 27.143), ("M010", "Bursa", "Marmara", 40.195, 29.060),
], columns=["magaza_id", "sehir", "bolge", "enlem", "boylam"])

# max_arac_tipi; pencere, boşaltma ve rampa hepsinde aynı
_ARAC = dict(zip(MAGAZA.magaza_id, ("kamyon", "kamyonet", "kamyon", "kamyon", "kamyon", "tir", "tir", "kamyon", "kamyon", "tir")))

PAZARTESI1, SALI, CUMARTESI, PAZARTESI2 = (pd.Timestamp(x) for x in ("2023-01-02", "2023-01-03", "2023-01-07", "2023-01-09"))
_YUK = {  # gün -> mağaza -> palet
    PAZARTESI1: {"M001": 3, "M002": 2, "M003": 2, "M004": 40, "M005": 3, "M006": 2, "M007": 2, "M008": 3},
    SALI: {"M001": 1, "M004": 2},
    CUMARTESI: {"M006": 9, "M007": 6},
    PAZARTESI2: {"M001": 2, "M003": 1, "M004": 4, "M005": 2, "M006": 1, "M007": 1, "M008": 22},
    SONRA: {"M001": 2, "M004": 3, "M009": 28},
}


def teslimat_tablosu(yuk: dict, mesafe: pd.DataFrame) -> pd.DataFrame:
    """Gün -> mağaza -> palet sözlüğünden teslimat tablosu. Palet başına 40 adet, 700 dm³, 100 kg. Cumartesinin malı ilk
    dağıtımdır, öteki günlerinki replenishment."""
    hava = mesafe[mesafe.kaynak == "DEPO"].set_index("hedef").hava_km
    d = pd.DataFrame([(gun, m, p) for gun, x in yuk.items() for m, p in x.items()], columns=["tarih", "hedef", "palet"])
    d["tarih"] = d.tarih.astype("datetime64[ns]")
    adet, ilk = 40 * d.palet, d.tarih.dt.weekday == 5
    return pd.DataFrame({
        "teslimat_id": [f"T{i:06d}" for i in range(len(d))], "tarih": d.tarih,
        "varis_tarihi": d.tarih + pd.to_timedelta(tasima.transit_gun(hava[d.hedef].to_numpy()), unit="D"),
        "varis_yayimli": True, "hedef": d.hedef, "adet_replenishment": adet.where(~ilk, 0),
        "adet_ilk_dagitim": adet.where(ilk, 0), "adet_acilis_transferi": 0, "adet_outlet_akisi": 0, "adet": adet,
        "satir": 3 * d.palet, "hacim_dm3": 700.0 * d.palet, "agirlik_kg": 100.0 * d.palet, "koli": 9 * d.palet,
        "palet": d.palet,
    })


def _ortak(arac: dict[str, str]) -> dict[str, pd.DataFrame]:
    return {
        "magaza_teslim": pd.DataFrame([(m, 420, 780, 20, 10.0, True, a) for m, a in arac.items()], columns=[
            "magaza_id", "pencere_bas_dk", "pencere_bit_dk", "bosaltma_sabit_dk", "bosaltma_palet_dk", "rampa", "max_arac_tipi"]),
        "arac_tipi": tasima.arac_tipi_tablosu(), "filo": tasima.filo_tablosu(),
        "surucu_kurali": tasima.surucu_kurali_tablosu(), "parsiyel_tarife": tasima.parsiyel_tarife_tablosu(),
        "aday_tesis": ag.aday_tesis_tablosu(),
    }


def oyuncak_veri() -> LojistikVeri:
    o = _ortak(_ARAC)
    dugum = tasima.dugum_tablosu(MAGAZA, o["aday_tesis"])
    mesafe = tasima.mesafe_uret(dugum)
    return LojistikVeri(o | {"dugum": dugum, "mesafe": mesafe, "teslimat": teslimat_tablosu(_YUK, mesafe),
                             "ana_hat_tarifesi": ag.ana_hat_tarifesi_uret(mesafe, o["arac_tipi"])}, LOJ_TOHUM)


# İki yönü eşit bacaklar: km, planlanan sürüş dakikası. 138 dk kamyonetle 120, 460 dk 400 dakikadır (hız çarpanı 1,15).
_EL_YOL = {("DEPO", "A"): (100, 138), ("DEPO", "B"): (500, 460), ("DEPO", "C"): (510, 483), ("A", "B"): (420, 391),
           ("A", "C"): (430, 414), ("B", "C"): (20, 46), ("DEPO", "ANKARA"): (490, 450), ("ANKARA", "A"): (400, 391),
           ("ANKARA", "B"): (10, 23), ("ANKARA", "C"): (20, 46)}
EL_GUN = pd.Timestamp("2023-01-02")


def el_tablolari(yuk: dict[str, int], tir_tl: float = 30_000.0) -> dict[str, pd.DataFrame]:
    """`yuk` mağaza -> palet, tek gün (`EL_GUN`). A bir şehirde, B ile C öbüründe. Bütün mağazalar en çok kamyon alır."""
    kenar = _EL_YOL | {(b, a): x for (a, b), x in _EL_YOL.items()} | {(d, d): (0, 0) for d in ("DEPO", "ANKARA", "A", "B", "C")}
    mesafe = pd.DataFrame([(a, b, km / 1.4, float(km), float(dk)) for (a, b), (km, dk) in kenar.items()],
                          columns=["kaynak", "hedef", "hava_km", "km", "plan_dk"])
    dugum = pd.DataFrame({"dugum_id": ["DEPO", "A", "B", "C", "ANKARA"], "dugum_no": range(5),
                          "tip": ["depo", "magaza", "magaza", "magaza", "aday"],
                          "sehir": ["Gebze", "Yakın", "Uzak", "Uzak", "Ankara"], "bolge": "Marmara"})
    return _ortak(dict.fromkeys("ABC", "kamyon")) | {
        "dugum": dugum, "mesafe": mesafe, "teslimat": teslimat_tablosu({EL_GUN: yuk}, mesafe),
        "ana_hat_tarifesi": pd.DataFrame({"tesis_id": ["ANKARA"], "km": [490.0], "tir_sefer_tl": [tir_tl]})}


def magaza_tablosu(tablolar: dict) -> pd.DataFrame:
    """`lumoda_rota_plani`'nın `magaza` girdisi."""
    d = tablolar["dugum"]
    return d.loc[d.tip == "magaza", ["dugum_id", "sehir"]].rename(columns={"dugum_id": "magaza_id"})


def planla(kural, tablolar: dict, gunler=None, kaynak: str = "DEPO") -> pd.DataFrame:
    return kural(tablolar["teslimat"], magaza_tablosu(tablolar), tablolar["mesafe"], tablolar["magaza_teslim"], gunler, kaynak)

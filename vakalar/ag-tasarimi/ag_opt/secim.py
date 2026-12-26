"""Seçim kuralları, berabere, günün fiyatı ve başabaşlar (spec §3, §4.4). Yalnız sayı alır, sayı döner."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

from . import sabitler as s
from .kollar import ADAYLAR

PAY_NEDENI = f"fark yalnız Gebze'nin %{s.BERABERE_PAY * 100:g}'sinden az"
ISARET_NEDENI = "yolların hepsinde aynı işaret değil"
MALA_BAGLI = ("yillik_son_ayak_tl", "yillik_ana_hat_tl", "yillik_el_degistirme_tl")
EPS = 1e-9


def _tam(tablo: Mapping, beklenen: Sequence, ad: str) -> None:
    if set(tablo) != set(beklenen):
        raise ValueError(f"{ad} {sorted(beklenen)} olmalı, verilen {sorted(tablo)}")


def sinir_sec(tablo: Mapping[int, float]) -> int:
    """A1'in sınırı. `tablo`: km -> yıllık TL. En ucuzun `SINIR_PAY` yakınındaki en büyük sınır: kamyon gereksiz bırakılmaz."""
    _tam(tablo, s.SINIR_IZGARA, "ızgara")
    esik = min(tablo.values()) * (1 + s.SINIR_PAY) + EPS
    return max(km for km, tl in tablo.items() if tl <= esik)


def ag_sec(tablo: Mapping[str, float]) -> str:
    """Manşet ağ, atamasıyla. `tablo`: aday -> net yıllık TL. Eşitlikte `ADAYLAR`'da önce gelen."""
    _tam(tablo, ADAYLAR, "aday")
    return min(ADAYLAR, key=lambda ad: round(tablo[ad], 6))


def pazartesi_siniri(tablo: Mapping[int, float]) -> int:
    """Rota yönteminin sınırı: en ucuzu, eşitlikte büyüğü. Yöntemin lehinedir, her biri kendi en iyisiyle yarışır."""
    _tam(tablo, s.PAZARTESI_IZGARA, "ızgara")
    return min(tablo, key=lambda km: (round(tablo[km], 6), -km))


def geciken(a0: pd.DataFrame, a2: pd.DataFrame) -> list[str]:
    """Teslimatlarının `GECIKEN_PAY`'dan çoğu A0'da kamyonlayken A2'de parsiyele geçen mağazalar (`Olcum.magaza`, KAL)."""
    once, sonra = (x.set_index("magaza_id").parsiyel_pay.astype(float) for x in (a0, a2))
    return sorted(once.index[(sonra - once) > s.GECIKEN_PAY])


def olcekli_maliyet(ozetler: Sequence[Mapping], sevk_orani: Sequence[float]) -> tuple[list[float], bool]:
    """Yol yol yıllık maliyet ve ölçeklenip ölçeklenmediği. Taşıma yayımlanan teslimatlarla ölçülür; kolun simülasyonu
    bugünkünden medyanda `SEVK_ESIGI`'nden farklı adet sevk ettiyse mala bağlı kalemler adet oranıyla çarpılır."""
    olcekle = abs(float(np.median(sevk_orani)) - 1) > s.SEVK_ESIGI
    return [z["yillik_tl"] + (olcekle and (r - 1) * sum(z[k] for k in MALA_BAGLI))
            for z, r in zip(ozetler, sevk_orani, strict=True)], olcekle


def berabere(a: Sequence[float], b: Sequence[float], taban: float) -> tuple[bool, list[str]]:
    """İki ağın yol yol eşleşen net maliyetleri; `taban` A2'nin yıllık maliyeti. (berabere mi, nedenler)."""
    fark = np.array([x - y for x, y in zip(a, b, strict=True)])
    nedenler = [PAY_NEDENI] * bool(abs(np.median(fark)) < s.BERABERE_PAY * taban - EPS)
    nedenler += [ISARET_NEDENI] * (not ((fark > EPS).all() or (fark < -EPS).all()))
    return bool(nedenler), nedenler


def gun_fiyati(maliyet_farki: float, brut_kar_farki: float, gun: float) -> dict | None:
    """Kazanılan bir ortalama günün yıllık bedeli ve getirdiği brüt kâr. `gun`: kolun kazandırdığı ortalama replenishment
    günü, hedef günden. `GUN_ESIGI`'nden az kazandıran kolda `None`: bölünecek gün yoktur."""
    if gun < s.GUN_ESIGI:
        return None
    return {"gun": gun, "fiyat": maliyet_farki / gun, "getiri": brut_kar_farki / gun}


def basabas(kazanc: float, yeni_parsiyel_tl: float, kamyon_once: float, kamyon_sonra: float) -> dict[str, float | None]:
    """Tesissiz kazancın (yıllık TL) bittiği noktalar, plan değişmeden:

    - `tarife_carpani`: yalnız yeni parsiyele geçen malın tarifesi bununla çarpılırsa;
    - `bosalan_pay`: boşalan kamyon giderinin (önce − sonra) bu payı kısılamayıp ödenmeye devam ederse;
    - `kamyon_pay`: bugünkü kamyon giderinin bu payı, kamyonlar çalışsa da yatsa da ödenecekse.
    """
    bosalan = kamyon_once - kamyon_sonra
    return {"tarife_carpani": 1 + kazanc / yeni_parsiyel_tl if yeni_parsiyel_tl > 0 else None,
            "bosalan_pay": kazanc / bosalan if bosalan > 0 else None,
            "kamyon_pay": (kazanc + kamyon_sonra) / kamyon_once if kamyon_once > 0 else None}


def tesis_en_cok(gider: float, net_farki: float) -> float:
    """Tesisin sabit gideri ile açılış payı (`gider`, yıllık) en çok ne kadar olsaydı ağın neti A2'ninkine inerdi. Eksiyse tesis
    bedava olsa da pahalıdır. `net_farki`: ağın neti − A2'nin neti."""
    return gider - net_farki

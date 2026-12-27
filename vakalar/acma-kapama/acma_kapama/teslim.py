"""Mağazalardan mal alan açılış kararlarının iki düzeltmesi (inceleme sonrası, tasarım R12).

1. Mal açılıştan önce varmaz. Motor açılış kararını depo yolu kadar önce sorar (Antalya ve Adana'da 2 gün); 150 km
   içindeki mağazanın malı 1 günde varır, kapalı kapıyı bulur ve depoya döner. Burada sevk açılış gününe varacak kadar
   bekletilir: mal vericinin rafından karar günü iner, açılış günü teslim edilir.
2. Plan, mağazaların kendi kapanış ve tadilat takvimini bilir (üretecin tasarımı). Kararı henüz açıklanmamış bir
   kapanış planda sıfır görünür ve mağazanın malını "fazla" gösterir. Burada o günlerin planı, mağazanın önceki 28 günü
   ile option'ın zincirdeki gidişinden geri konur.

Modül `simulasyon.KOD`'da değildir; özeti kolun parametrelerine, oradan koşu anahtarına girer.
"""

import hashlib
from functools import lru_cache
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
from perakende_veri.v4.motor import dongu
from perakende_veri.v4.takvim import gun_indisi

from acma_kapama import tahmin

OZET = hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]
GECMIS = 28


def aciklanmamis(w, gun: int) -> list[tuple[int, int, int]]:
    """[(mağaza, kapalı günlerin başı, sonu)]: kararı `gun`den sonra açıklanacak kapanış ve tadilatlar."""
    yer = {mid: i for i, mid in enumerate(w.magazalar["magaza_id"])}
    sonuc = []
    for r in w.magaza_olay.itertuples():
        if r.olay in ("kapanis", "tadilat") and gun_indisi(r.karar_tarihi) > gun:
            bit = gun_indisi(r.bitis_tarihi) if r.olay == "tadilat" else w.gun_sayisi + 366
            sonuc.append((yer[r.magaza_id], gun_indisi(r.olay_tarihi), bit))
    return sonuc


def acik_plan(g):
    """`tahmin.plan_araligi`nin yerine: açıklanmamış kapalı günler açıkmış gibi."""
    asil, olaylar = tahmin.plan_araligi, aciklanmamis(g.dunya, int(g.gun))

    @lru_cache(maxsize=None)          # bir karar aynı aralığı her mağaza için sorar
    def plan(w, bas: int, bit: int) -> np.ndarray:
        p = asil(w, bas, bit)
        for m, b, s in olaylar:
            i, k = max(bas, b), min(bit, s)
            if i >= k:
                continue
            c = np.flatnonzero(w.hucre_magaza == m)
            once = w.ileri_plan_option(b - GECMIS, GECMIS)
            oran = np.divide(w.ileri_plan_option(i, k - i), once, out=np.zeros(len(once)), where=once > 0)
            p = p.copy()
            p[c] += asil(w, b - GECMIS, b)[c] * oran[w.hucre_option[c]]
        return p
    return plan


def acilista_varsin(w, m: int, bekle: int) -> None:
    """Motorun bir sonraki mağaza → mağaza yol hesabı en az `bekle` gün olur; sonra motor eski hâline döner."""
    asil, km_m = dongu.yolda_gun, w.mesafe_km[:, m]

    def bir_kez(km, depo=True):
        dongu.yolda_gun = asil
        if depo or not np.isin(km, km_m).all():
            raise RuntimeError("bekletme açılış transferine denk gelmedi")
        return np.maximum(asil(km, depo=False), bekle)

    dongu.yolda_gun = bir_kez


class Teslim:
    """`karar`ı (mağazalardan mal alan bir açılış politikası) iki düzeltmeyle uygular."""

    def __init__(self, karar):
        self.karar = karar

    def parametreler(self) -> dict:
        return {"teslim": OZET, "karar": type(self.karar).__qualname__, "ic": self.karar.parametreler()}

    def __call__(self, g, m: int):
        with mock.patch.object(tahmin, "plan_araligi", acik_plan(g)):
            t = self.karar(g, m)
        if (np.asarray(t.adet)[np.asarray(t.kaynak) >= 0] > 0).any():
            acilista_varsin(g.dunya, m, tahmin.acilis_gunu(g.dunya, m) - int(g.gun))
        return t


def erken_donen(w, m: int, sevkiyat: pd.DataFrame) -> int:
    """Yeni mağazaya açılıştan önce varıp depoya dönen adet: 0 olmalı."""
    s = sevkiyat
    return int(s["adet"][(s["tip"].astype(str) == "geri_yonlendirme") & (s["kaynak"] == m) & (s["gun"] < tahmin.acilis_gunu(w, m))].sum())

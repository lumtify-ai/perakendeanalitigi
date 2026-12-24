"""Bir parçanın (yarım ay) bir yerleşimle ve bir toplama yöntemiyle ölçümü.

Parçayı bölen, planı kuran ve ölçen kod yan vakanındır (`toplama_opt`); burada yalnız satırların gözleri yazılır.
Plan yola bağlı değildir, bir kez kurulur. İki yöntem de parça sınırını aşan iş bırakmaz: K2'nin devir defterine
gerek yoktur.

Yerleşim yalnız doğal toplama günü parçanın (ve önündeki günün) olan emirlere yazılır: son günün gece siparişleri
okunan tabloda vardır ama pencerenin işi değildir, yerleşimin ertesi günü kapsaması gerekmez.
"""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd

from toplama_opt import olcu
from toplama_opt import parca as tparca
from toplama_opt.ayar import Ayar
from toplama_opt.ayristir import calisma
from toplama_opt.birlesim import DOLU_YALIN
from toplama_opt.kollar import KOLLAR, Kol
from toplama_opt.sabitler import AYIRMA_SN

from . import dizilis
from .sabitler import D_AYAR


def yontem_kolu(yontem: str) -> tuple[Kol, Ayar]:
    """Toplama yönteminin yan vakadaki kolu ve ayarı."""
    if yontem == "T":
        return KOLLAR["K0"], Ayar()
    if yontem == "D":
        return DOLU_YALIN, D_AYAR
    raise ValueError(f"bilinmeyen toplama yöntemi: {yontem!r}")


def olc_parca(p: tparca.Parca, d: pd.DataFrame, yontem: str, yollar: Sequence[int], oku: tparca.Oku) -> dict:
    """`d` yerleşimiyle parçanın planı ve ölçümü: `plan` (özet), `satir`, `satir_ozeti` ve yol başına `kirilim`
    (`toplama_opt.olcu`) ile `calisma` (`toplama_opt.ayristir`). Taşıma saati burada yoktur. `d` önce denetlenir
    (`dizilis.denetle`): çakışan yerleşim `ValueError`."""
    kol, ayar = yontem_kolu(yontem)

    def yerlestir(bas, bit):
        veri = olcu.pencere_verisi(oku(bas, bit), bas, bit, AYIRMA_SN)
        dizilis.denetle(d, veri.tablolar["depo_lokasyon"])
        return dizilis.uygula(veri, d)

    veri, g = tparca.parca_girdisi(p, yerlestir)
    plan = tparca.parca_plani(kol, ayar, p, g, {})
    pv = tparca.plan_verisi(veri, plan, p, AYIRMA_SN)
    serbest = plan.drop_duplicates(["tarih", "tur_no"])[["tarih", "tur_no", "serbest_dk"]] if "serbest_dk" in plan else None
    kirilim, calisan = {}, {}
    for yol in yollar:
        a = olcu.ayrintili(plan, pv, yol)
        tur = a.tur if serbest is None else a.tur.merge(serbest, on=["tarih", "tur_no"], validate="1:1")
        kirilim[yol], calisan[yol] = a.kirilim, calisma(tur, g.vardiya, g.toplayici)
    return {"plan": tparca.plan_ozeti(plan), "satir": len(plan), "satir_ozeti": tparca.satir_ozeti(plan),
            "kirilim": kirilim, "calisma": calisan}


def parca_ozeti(p: tparca.Parca, oku: tparca.Oku) -> dict:
    """Parçanın yayımlanan satırlarının sayısı ve sırasız özeti. `olc_parca`'nınkiler buna eşitse her emir satırı
    planda tam bir kezdir."""
    st = olcu.pencere_verisi(oku(p.bas, p.bit), p.bas, p.bit, AYIRMA_SN).tablolar["toplama_satiri"]
    return {"satir": len(st), "satir_ozeti": tparca.satir_ozeti(st)}

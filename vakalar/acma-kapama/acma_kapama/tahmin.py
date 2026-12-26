"""Karar anında talep tahmini. Yalnız `Gorunum`'un açık alanları okunur: satış, rafta olma, plan.

    hiz       bir mağazadaki option'ın günlük satışı, yalnız rafta olduğu günlerden
    ileri     hız × planın o option için öngördüğü büyüme
    benzer    yeni mağazaya benzeyen açık mağaza
    ihtiyac   yeni mağazanın ihtiyacı: benzer mağazanın hızı, iki mağazanın plan oranıyla ölçeklenmiş
"""

from functools import lru_cache

import numpy as np
import pandas as pd

from acma_kapama import sabitler as sb


@lru_cache(maxsize=32)
def plan_araligi(w, bas: int, bit: int) -> np.ndarray:
    """[C] [bas, bit) plan talebi (boş aralıkta 0; salt okunur). Bir karar aynı aralığı her mağaza için sorar."""
    p = w.ileri_plan(bas, bit - bas) if bit > bas else np.zeros(len(w.hucre_option))
    p.setflags(write=False)
    return p


def _option_topla(w, c, deger) -> np.ndarray:
    return np.bincount(w.hucre_option[c], weights=deger, minlength=len(w.optionlar))


def maruziyet(g, c) -> np.ndarray:
    """[O] `c` hücrelerinde (tek mağaza) option'ın son 28 günde rafta geçirdiği gün; bedenler zincirin
    beden payıyla ağırlıklı (yalnız S rafta idiyse S'nin payı kadar)."""
    w, d = g.dunya, g.gun
    stoklu = g.stoklu_gecmisi[max(d - sb.HIZ_PENCERESI, 0):d, c].sum(axis=0)
    return _option_topla(w, c, stoklu * w.sku_beden_payi[w.hucre_sku[c]])


def hiz(g, c) -> tuple[np.ndarray, np.ndarray]:
    """`c` (tek mağazanın hücreleri) → ([O] günlük option hızı, [O] bilinir mi). Bilinmez: rafta 7 günden az
    geçmiş ya da 14 günden yeni option."""
    w = g.dunya
    m = maruziyet(g, c)
    satis = _option_topla(w, c, g.satis_28[c])
    yas = g.gun - w.optionlar["lansman_gun"].to_numpy()
    bilinir = (m >= sb.MIN_MARUZIYET_GUN) & (yas >= sb.MIN_YAS_GUN)
    return np.divide(satis, m, out=np.zeros(len(m)), where=bilinir), bilinir


def ileri(g, c, bas: int, bit: int) -> np.ndarray:
    """[len(c)] tek mağazanın hücrelerinde [bas, bit) beklenen satış: hız × 28 × (aralığın planı ÷ son 28 günün
    planı). Hızı bilinmeyen ya da geçmiş planı olmayan option'da planın kendisi."""
    w, d = g.dunya, g.gun
    ho, pay = w.hucre_option[c], w.sku_beden_payi[w.hucre_sku[c]]
    v, bilinir = hiz(g, c)
    gelecek = plan_araligi(w, bas, bit)[c]
    gel_o = _option_topla(w, c, gelecek)
    gec_o = _option_topla(w, c, plan_araligi(w, d - sb.HIZ_PENCERESI, d)[c])
    olur = bilinir & (gec_o > 0)
    adet_o = np.divide(v * sb.HIZ_PENCERESI * gel_o, gec_o, out=np.zeros(len(v)), where=olur)
    return np.where(olur[ho], adet_o[ho] * pay, gelecek)


def aday_magaza(g) -> np.ndarray:
    """[M] normal (AVM/Cadde), bugün açık, kapanış kararı olmayan mağazalar."""
    tip = g.dunya.magazalar["tip"].to_numpy()
    return np.isin(tip, ["AVM", "Cadde"]) & np.asarray(g.acik_magaza) & ~np.asarray(g.kapanacak)


def benzer(g, m: int) -> int:
    """Aynı tipte, en az 180 gündür açık, metrekaresi ±%25 içindeki en yakın mağaza; yoksa aynı tipte
    metrekaresi en yakın olan."""
    w = g.dunya
    mag = w.magazalar
    tip, mk = mag["tip"].to_numpy(), mag["metrekare"].to_numpy(dtype=float)
    acik_gun = (pd.Timestamp(g.tarih) - mag["acilis_tarihi"]).dt.days.to_numpy()
    aday = aday_magaza(g) & (tip == tip[m]) & (acik_gun >= sb.BENZER_MIN_ACIK_GUN)
    aday[m] = False
    if not aday.any():
        raise ValueError(f"{mag['magaza_id'].iloc[m]}: benzer mağaza adayı yok")
    fark = np.abs(mk / mk[m] - 1.0)
    yakin = aday & (fark <= sb.BENZER_METREKARE)
    if yakin.any():
        return int(np.argmin(np.where(yakin, w.mesafe_km[m], np.inf)))
    return int(np.argmin(np.where(aday, fark, np.inf)))


def acilis_gunu(w, m: int) -> int:
    return int((pd.Timestamp(w.magazalar["acilis_tarihi"].iloc[m]) - pd.Timestamp(w.takvim["tarih"].iloc[0])).days)


def kapanis_gunu(w, m: int) -> int:
    return int((pd.Timestamp(w.magazalar["kapanis_tarihi"].iloc[m]) - pd.Timestamp(w.takvim["tarih"].iloc[0])).days)


def acilis_hucreleri(w, m: int, gun: int | None = None) -> np.ndarray:
    """Yeni mağazanın açılış transferiyle dolan hücreleri (Lumoda'nınkiyle aynı): penceresi açılış günü açık,
    outlet akışı olmayan, lansmanı açılıştan (ve `gun`'den) önce olan option'lar."""
    a = acilis_gunu(w, m)
    lansman = w.optionlar["lansman_gun"].to_numpy()[w.hucre_option]
    return np.flatnonzero((w.hucre_magaza == m) & ~w.hucre_online & ~w.hucre_outlet_akisi
                          & (w.hucre_acilis <= a) & (a < w.hucre_kapanis) & (lansman < a)
                          & (lansman < (a if gun is None else gun)))


def ihtiyac(g, m: int, c, bas: int, bit: int) -> np.ndarray:
    """[len(c)] yeni mağazanın [bas, bit) ihtiyacı: benzer mağazanın option hızı × 28 × (yeni mağazanın
    aralıktaki planı ÷ benzer mağazanın son 28 günlük planı), bedenlere zincirin beden payıyla. Benzerde
    olmayan ya da hızı bilinmeyen option'da planın kendisi."""
    w, d = g.dunya, g.gun
    b = np.flatnonzero((w.hucre_magaza == benzer(g, m)) & ~w.hucre_outlet_akisi)
    v, bilinir = hiz(g, b)
    gelecek = plan_araligi(w, bas, bit)[c]
    gel_o = _option_topla(w, c, gelecek)
    gec_o = _option_topla(w, b, plan_araligi(w, d - sb.HIZ_PENCERESI, d)[b])
    olur = bilinir & (gec_o > 0)
    adet_o = np.divide(v * sb.HIZ_PENCERESI * gel_o, gec_o, out=np.zeros(len(v)), where=olur)
    ho = w.hucre_option[c]
    return np.where(olur[ho], adet_o[ho] * w.sku_beden_payi[w.hucre_sku[c]], gelecek)

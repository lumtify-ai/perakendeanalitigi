"""Urun fizigi (hacim, agirlik), koli ve palet tablolari, Lumoda koli kurali.

`urun_fizik_uret`: SKU basina hacim/agirlik. Taban, alt kategoriden;
beden carpani `1 + BEDEN_CARPANI_ADIM * (beden_sira - orta_sira)` (orta_sira =
option'in bedenlerinin medyan beden_sira'si, STD 1,0); gurultu option basina
tek cekilis (±%10), bedenler ayni carpani paylasir. Option numarasi,
siralanmis tekil option_id listesindeki sirasidir; boylece cekilis urun
tablosunun satir sirasindan bagimsizdir.
"""

import numpy as np
import pandas as pd

from .rastgele import lojistik_uretici
from .sabitler import (
    ALT_KATEGORI_FIZIK,
    BEDEN_CARPANI_ADIM,
    FIZIK_GURULTU,
    KOLI_TIPLERI,
    LOJ_TOHUM,
    LUMODA_KOLI,
    LUMODA_KOLI_DOLULUK,
    PALET,
    PALET_BASINA_KOLI,
)


def urun_fizik_uret(urun: pd.DataFrame, tohum: int = LOJ_TOHUM) -> pd.DataFrame:
    """Sutunlar: urun_id, hacim_dm3, agirlik_kg, katlanabilir, askili (urun_id sirasiyla)."""
    bilinmeyen = set(urun["alt_kategori"]) - set(ALT_KATEGORI_FIZIK)
    if bilinmeyen:
        raise ValueError(f"fizigi tanimsiz alt kategori: {sorted(bilinmeyen)}")
    u = urun.sort_values("urun_id").reset_index(drop=True)
    option_ids = sorted(u["option_id"].unique())
    no = {o: i for i, o in enumerate(option_ids)}
    gurultu = {
        o: 1.0 + FIZIK_GURULTU * (2.0 * lojistik_uretici("fizik", i, tohum=tohum).random() - 1.0)
        for o, i in no.items()
    }
    orta = u.groupby("option_id")["beden_sira"].transform("median")
    carpan = 1.0 + BEDEN_CARPANI_ADIM * (u["beden_sira"].astype(float) - orta)
    fiz = u["alt_kategori"].map(ALT_KATEGORI_FIZIK)
    taban_h = fiz.map(lambda t: t[0]).astype(float)
    taban_a = fiz.map(lambda t: t[1]).astype(float)
    g = u["option_id"].map(gurultu).astype(float)
    return pd.DataFrame({
        "urun_id": u["urun_id"].astype(str),
        "hacim_dm3": (taban_h * carpan * g).round(3),
        "agirlik_kg": (taban_a * carpan * g).round(3),
        "katlanabilir": fiz.map(lambda t: t[2]).astype(bool),
        "askili": fiz.map(lambda t: t[3]).astype(bool),
    })


def koli_tipi_tablosu() -> pd.DataFrame:
    satirlar = [
        (ad, en, boy, yuk, en * boy * yuk / 1000.0, kg, tl)
        for ad, (en, boy, yuk, kg, tl) in KOLI_TIPLERI.items()
    ]
    return pd.DataFrame(
        satirlar,
        columns=["koli_tipi", "en_cm", "boy_cm", "yukseklik_cm", "hacim_dm3", "max_kg", "birim_tl"],
    )


def palet_tipi_tablosu() -> pd.DataFrame:
    tip, en, boy, yuk, kg = PALET
    return pd.DataFrame([{
        "palet_tipi": tip, "en_cm": en, "boy_cm": boy, "yukseklik_cm": yuk,
        "max_kg": kg, "palet_basina_koli": PALET_BASINA_KOLI, "koli_tipi": LUMODA_KOLI,
    }])


def lumoda_kolile(hacim_dm3: np.ndarray, agirlik_kg: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Teslimat basina (koli, palet). Hacim 0 ise 0. Lumoda kolisi: LUMODA_KOLI."""
    en, boy, yuk, max_kg, _ = KOLI_TIPLERI[LUMODA_KOLI]
    v = en * boy * yuk / 1000.0
    h = np.asarray(hacim_dm3, dtype=float)
    a = np.asarray(agirlik_kg, dtype=float)
    koli = np.maximum(np.ceil(h / (v * LUMODA_KOLI_DOLULUK)), np.ceil(a / max_kg))
    koli = np.where(h > 0, koli, 0).astype("int64")
    palet = np.ceil(koli / PALET_BASINA_KOLI).astype("int64")
    return koli, palet

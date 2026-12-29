"""Vakanın simülasyon kapısı: kategori başına alım çarpanlarını v4 zincirinde koşar (önbellekli).

Kategorinin çarpanı içindeki her option'a aynen uygulanır. Üreteç ilk alımı ve teslim sapmalarını önce Lumoda'nınkiyle kurar, sonra adedi
ölçekler: teslim şansı, tedarikçi, etiket fiyatı ve tekrar sipariş kuralı bütün kollarda aynıdır. Artışı tedarikçinin sezon kapasitesi sınırlar.
"""

import hashlib
import json
import os
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import perakende_veri.v4 as v4
from perakende_veri.v4 import sabitler as v4s
from perakende_veri.v4.dunya import dunya_kur
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.politika import Politikalar
from perakende_veri.v4.takvim import gun_indisi

from talep_tahmini import sabitler as sb

PAKET = Path(__file__).resolve().parent
KOSULAR = PAKET.parent / "cikti" / "kosular"


def talep_tohumu(yol: int) -> int | None:
    return None if yol == 0 else sb.TALEP_TOHUM_TABANI + yol


@lru_cache(maxsize=1)
def kod_ozeti() -> str:
    h = hashlib.sha256()
    kok = Path(v4.__file__).resolve().parent
    for p in [PAKET / "simulasyon.py", *sorted(kok.glob("*.py")), *sorted((kok / "motor").glob("*.py"))]:
        h.update(p.name.encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def ozet(w, ham: dict) -> pd.DataFrame:
    """Option başına net satış, ciro ve alım (2023-01-01'den veri sonuna)."""
    O, op = len(w.optionlar), w.optionlar
    bas = gun_indisi(v4s.BASLANGIC)
    s, k = ham["satis"], ham["kalite"]
    s, k = s[s["gun"] >= bas], k[k["gun"] >= bas]
    so, ko = w.hucre_option[s["hucre"].to_numpy()], k["option"].to_numpy()
    top = lambda i, v: np.bincount(i, weights=np.asarray(v, dtype=float), minlength=O)
    erken = s["gun"].to_numpy() < op["indirim_gun"].to_numpy()[so]
    return pd.DataFrame({
        "option_id": op["option_id"], "sezon": op["sezon_kodu"], "alt": op["alt_kategori"], "alis": op["alis_fiyati"], "liste": op["liste_fiyati"],
        "ciro": top(so, s["tutar"]), "satilan": top(so, s["adet"]), "satilan_tam": top(so[erken], s["adet"].to_numpy()[erken]),
        "ilk": top(ko, k["adet"] * (k["tip"] == "ilk")), "rpt": top(ko, k["adet"] * (k["tip"] == "rpt")), "alinan": top(ko, k["adet"]),
    })


def kos(ad: str, carpan: dict[str, float] | None, yol: int, kok: Path = KOSULAR) -> pd.DataFrame:
    """`carpan`: option_id → ilk alım çarpanı; None = Lumoda."""
    iz = json.dumps({k: repr(float(v)) for k, v in sorted((carpan or {}).items())})
    a = hashlib.sha256(json.dumps([iz, yol, kod_ozeti(), np.__version__]).encode()).hexdigest()[:16]
    yer = Path(kok) / f"{ad}_y{yol}_{a}.parquet"
    if not yer.exists():
        t0 = time.perf_counter()
        w = dunya_kur(ilk_alim_carpani=carpan)
        d = ozet(w, simule_et(w, Politikalar(), talep_tohumu=talep_tohumu(yol)))
        yer.parent.mkdir(parents=True, exist_ok=True)
        gecici = yer.with_suffix(f".{os.getpid()}.tmp")
        d.to_parquet(gecici, index=False)
        gecici.replace(yer)
        print(f"y{yol} {ad:<16} {time.perf_counter() - t0:5.0f} sn", flush=True)
    return pd.read_parquet(yer)

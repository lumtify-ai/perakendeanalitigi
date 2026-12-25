"""Ağ ölçümünün okuduğu tablolar ve onların değiştirilmiş kopyaları.

`aktarma_ankara`, `tarife` ve `hacim` verilen veriye dokunmaz; yalnız değişen tablosu yeni olan bir `LojistikVeri` döner.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pandas as pd
from perakende_veri.lojistik.ag import TABLO_ADLARI
from perakende_veri.lojistik.fizik import lumoda_kolile
from perakende_veri.lojistik.olc import LojistikVeri
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI
from perakende_veri.lojistik.tablolar import KATMAN_SURUMU

from . import sabitler as s


def oku(dizin: Path = CIKTI_DIZINI) -> LojistikVeri:
    """Yayımlanan katmandan yalnız ağ ölçümünün okuduğu tablolar (`ag.TABLO_ADLARI`)."""
    meta = json.loads((Path(dizin) / "meta.json").read_text(encoding="utf-8"))
    if meta["katman_surumu"] != KATMAN_SURUMU:
        raise ValueError(f"katman sürümü {meta['katman_surumu']}, beklenen {KATMAN_SURUMU}")
    return LojistikVeri({ad: pd.read_parquet(Path(dizin) / "parquet" / f"{ad}.parquet") for ad in TABLO_ADLARI},
                        int(meta["tohum"]))


def _degistir(veri: LojistikVeri, ad: str, tablo: pd.DataFrame) -> LojistikVeri:
    return dataclasses.replace(veri, tablolar=veri.tablolar | {ad: tablo})


def aktarma_ankara(veri: LojistikVeri) -> LojistikVeri:
    """Ankara stoklu depo yerine aktarma (`sabitler.ANKARA_AKTARMA`). Kimliği ve yeri değişmez."""
    a = veri.tablolar["aday_tesis"].copy()
    a.loc[a.tesis_id == "ANKARA", list(s.ANKARA_AKTARMA)] = list(s.ANKARA_AKTARMA.values())
    return _degistir(veri, "aday_tesis", a)


def tarife(veri: LojistikVeri, k: float) -> LojistikVeri:
    """Parsiyel tarifesi × k."""
    p = veri.tablolar["parsiyel_tarife"]
    return _degistir(veri, "parsiyel_tarife", p.assign(palet_tl=p.palet_tl * k))


def hacim(veri: LojistikVeri, k: int) -> LojistikVeri:
    """k kat mal: adet, hacim ve ağırlık katlanır, koli ve palet Lumoda'nın kuralıyla yeniden sayılır."""
    t = veri.tablolar["teslimat"]
    t = t.assign(**{c: t[c] * k for c in t.columns if c.startswith("adet") or c in ("hacim_dm3", "agirlik_kg")})
    t["koli"], t["palet"] = lumoda_kolile(t.hacim_dm3.to_numpy(), t.agirlik_kg.to_numpy())
    return _degistir(veri, "teslimat", t)

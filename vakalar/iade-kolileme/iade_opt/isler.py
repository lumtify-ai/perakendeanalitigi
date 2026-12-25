"""İşçi süreçte koşan işler: katmanı okur, ölçülecek girdiyi hazırlar, ölçer ve dosyasına yazar.

Buradaki her satır saklanan sonucu belirler; bu yüzden modül hem ölçümlerin hem Y2 dizilişinin tazelik anahtarındadır
(`kosucu.anahtarlar`). Hangi işlerin koşulacağına ve sonuçların nasıl toplanacağına `kosucu` karar verir.
"""

from __future__ import annotations

import dataclasses
import functools
import json
import os
from collections.abc import Callable
from pathlib import Path

import pandas as pd
from perakende_veri.lojistik.olc import LojistikVeri
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI
from perakende_veri.lojistik.tablolar import KATMAN_SURUMU
from toplama_opt.parca import yaz_json, yerine_koy

from . import girdi, kollar, olcu, yerlesim_y2
from . import sabitler as s
from .kollar import KOLLAR

PENCERELER = {"kal": s.KAL, "manset": s.MANSET}
TABLOLAR = ("iade_gelis", "urun_fizik", "koli_tipi", "depo_lokasyon", "yerlesim")  # kolların ve `iade_olc`'nin okuduğu


def oku(dizin: Path = CIKTI_DIZINI) -> LojistikVeri:
    """Yayımlanan katmandan yalnız `TABLOLAR`; bütün katman işçi başına 2,3 GB tutardı."""
    meta = json.loads((Path(dizin) / "meta.json").read_text(encoding="utf-8"))
    if meta["katman_surumu"] != KATMAN_SURUMU:
        raise ValueError(f"katman sürümü {meta['katman_surumu']}, beklenen {KATMAN_SURUMU}")
    return LojistikVeri({ad: pd.read_parquet(Path(dizin) / "parquet" / f"{ad}.parquet") for ad in TABLOLAR}, int(meta["tohum"]))


@functools.lru_cache(maxsize=1)
def _girdi(oku: Callable[[], LojistikVeri], pencere: tuple[str, str], yerlesim: Path | None
           ) -> tuple[LojistikVeri, girdi.Girdi, pd.DatetimeIndex]:
    """Tablolar, verinin başından pencerenin sonuna iadeler, ölçülecek günler. Pencereden sonraki iadeler burada düşer."""
    gunler = pd.date_range(*pencere)
    veri = oku()
    gelis = veri.tablolar["iade_gelis"]
    gelis = gelis[gelis.tarih <= gunler[-1]].reset_index(drop=True)
    veri = dataclasses.replace(veri, tablolar=veri.tablolar | {"iade_gelis": gelis})
    g = girdi.hazirla(veri, pd.date_range(gelis.tarih.min(), gunler[-1]), None if yerlesim is None else pd.read_parquet(yerlesim))
    return veri, g, gunler


def olcum_isi(oku, pencere, yerlesim: Path | None, kol: str, K: int | None, hedef: Path) -> None:
    veri, g, gunler = _girdi(oku, pencere, yerlesim)
    yaz_json(dataclasses.asdict(olcu.olc(KOLLAR[kol], veri, g, K, gunler)), hedef)


def isleme_isi(oku, pencere, hedef: Path) -> None:
    """Yol -> ayıklama saati. Plana bağlı değildir (`olcu.isleme_yollar`); İ2'nin planıyla ölçülür."""
    veri, g, gunler = _girdi(oku, pencere, None)
    g = dataclasses.replace(g, iade=g.iade[g.iade.tarih >= gunler[0]].reset_index(drop=True))
    yaz_json(olcu.isleme_yollar(veri, kollar.plan(KOLLAR["I2"], g), gunler), hedef)


def y2_isi(kur, oku, pencere, hedef: Path) -> None:
    """Dizilişin tablosu (`.parquet`) ve künyesi (`.json`, en son yazılır: varsa iş bitmiştir)."""
    d, kunye = kur(pencere)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_name(f"{hedef.name}.{os.getpid()}.tmp")
    yerlesim_y2.uzat(oku().tablolar["yerlesim"], d).to_parquet(gecici, index=False)
    yerine_koy(gecici, hedef)
    yaz_json(kunye, hedef.with_suffix(".json"))

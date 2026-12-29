"""Yayımlanan veriden okunanlar: ürün künyesi, günlük liste kaydı, beden stoğu. Yöntemlerin bilgisi buradan gelir."""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

from .sabitler import CEKIRDEK, CRM, GUN0


def gun(tarih: str) -> int:
    return int((np.datetime64(tarih) - np.datetime64(GUN0)).astype(int))


def tarih(d: int) -> str:
    return str(np.datetime64(GUN0) + int(d))


def urunler(option_id: np.ndarray) -> pd.DataFrame:
    """Option künyesi, `option_id` sırasında."""
    u = duckdb.sql(f"""SELECT option_id, any_value(ad) ad, any_value(renk) renk, any_value(cinsiyet) cinsiyet, any_value(ust_kategori) ust,
            any_value(alt_kategori) alt, any_value(line) line, any_value(sezon_kodu) sezon, any_value(kumas) kumas, any_value(kalip) kalip,
            any_value(desen) desen, any_value(detay) detay, any_value(renk_kodu) renk_kodu, any_value(fiyat_segmenti) segment,
            any_value(liste_fiyati) fiyat, any_value(model_kodu) model, COUNT(*) beden_sayisi
        FROM '{(CEKIRDEK / 'urun.parquet').as_posix()}' GROUP BY 1""").df().set_index("option_id")
    return u.loc[option_id].reset_index()


def liste_kaydi(bas: str, son: str) -> pd.DataFrame:
    """Kategori ve arama listelerinin kaydı [bas, son]. Listede olmadan satılan ürün kayda aramanın 1. sırası diye düşer: gösterimi listeninkini
    tutmayan satır odur, `listede` = False."""
    d = duckdb.sql(f"""SELECT date_diff('day', DATE '{GUN0}', CAST(tarih AS DATE)) gun, liste, sira::INTEGER sira, option_id, gosterim, tiklama, satin_alma
        FROM '{(CRM / 'online_liste_gunluk.parquet').as_posix()}'
        WHERE (liste LIKE 'kategori:%' OR liste LIKE 'arama:%') AND CAST(tarih AS DATE) BETWEEN DATE '{bas}' AND DATE '{son}'""").df()
    d["liste"] = d.liste.astype(str)
    v = d.groupby(["gun", "liste"]).gosterim.agg(lambda x: x.mode().iloc[0]).rename("v").reset_index()
    d = d.merge(v, on=["gun", "liste"])
    d["listede"] = d.gosterim == d.v
    return d.drop(columns="v")


def dolu_beden(option_id: np.ndarray, gunler: int) -> np.ndarray:
    """[gün, option] sabah depoda bulunan beden payı (0–1)."""
    x = duckdb.sql(f"""WITH u AS (SELECT urun_id, option_id, COUNT(*) OVER (PARTITION BY option_id) n FROM '{(CEKIRDEK / 'urun.parquet').as_posix()}')
        SELECT date_diff('day', DATE '{GUN0}', CAST(tarih AS DATE)) gun, option_id, SUM((adet > 0)::INTEGER) / any_value(n) dolu
        FROM '{(CEKIRDEK / 'depo_stok.parquet').as_posix()}' JOIN u USING (urun_id) GROUP BY ALL""").df()
    out = np.zeros((gunler, len(option_id)))
    i = pd.Index(option_id).get_indexer(x.option_id)
    m = (x.gun >= 0) & (x.gun < gunler) & (i >= 0)
    out[x.gun[m], i[m]] = x.dolu[m]
    return out

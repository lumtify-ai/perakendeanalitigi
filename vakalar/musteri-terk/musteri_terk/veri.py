"""Müşteri tablosu: karar günü T'de müşteri başına bir satır (yalnız yayımlanan CRM tabloları).

Özellikler T'den geriye `GECMIS` güne bakar; T'den sonrası yalnız iki sonuç sütununda (`sonra_ziyaret`, `sonra_net`)
okunur. Ziyaret = müşteri × gün: aynı gün iki fiş bir ziyarettir.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from .sabitler import GECMIS, VERI

#: Yöntemlerin görebildiği sütunlar. Kimlik ve sonuç sütunları bunların dışında kalır.
OZELLIK = ("ziyaret", "sessizlik", "satis", "iade", "iade_sayisi", "iade_gun", "adet", "online", "ziyaret90", "ziyaret180",
           "satis180", "ilk_son", "ilk", "kidem")


def baglan(kok: Path = VERI) -> duckdb.DuckDBPyConnection:
    """Bellekte bağlantı; `ziyaret` (müşteri × gün satış) ve `iade` (müşteri × gün) tabloları kurulur."""
    con = duckdb.connect()
    con.execute("SET memory_limit='6GB'; SET threads=6")
    kok = Path(kok).as_posix()
    con.execute(f"CREATE VIEW fis AS SELECT * FROM '{kok}/fis.parquet'")
    con.execute(f"CREATE VIEW musteri AS SELECT * FROM '{kok}/musteri.parquet'")
    kur(con)
    return con


def kur(con) -> None:
    con.execute("""CREATE TABLE ziyaret AS SELECT CAST(substr(musteri_id, 2) AS INTEGER) AS no, CAST(tarih AS DATE) t,
        SUM(tutar)::DOUBLE tutar, SUM(adet)::INTEGER adet, MAX((kanal = 'online')::INTEGER) online
        FROM fis WHERE fis_tipi = 'satis' AND musteri_id IS NOT NULL GROUP BY 1, 2""")
    con.execute("""CREATE TABLE iade AS SELECT CAST(substr(musteri_id, 2) AS INTEGER) AS no, CAST(tarih AS DATE) t,
        -SUM(tutar)::DOUBLE tutar FROM fis WHERE fis_tipi = 'iade' AND musteri_id IS NOT NULL GROUP BY 1, 2""")


def tablo(con, T: str, ufuk: int, gecmis: int = GECMIS) -> pd.DataFrame:
    """Geçmişte en az bir satış fişi olan her müşteri, `no` sırasıyla."""
    d = con.execute(f"""
        WITH z AS (SELECT no, COUNT(*) ziyaret, MAX(t) son, MIN(t) ilkt, SUM(tutar) satis, SUM(adet) adet, AVG(online) online,
                     SUM((t > DATE '{T}' - 90)::INTEGER) ziyaret90, SUM((t > DATE '{T}' - 180)::INTEGER) ziyaret180,
                     SUM(CASE WHEN t > DATE '{T}' - 180 THEN tutar ELSE 0 END) satis180
                   FROM ziyaret WHERE t <= DATE '{T}' AND t > DATE '{T}' - {gecmis} GROUP BY 1),
        i AS (SELECT no, COUNT(*) iade_sayisi, SUM(tutar) iade, MAX(t) son_iade FROM iade
              WHERE t <= DATE '{T}' AND t > DATE '{T}' - {gecmis} GROUP BY 1),
        s AS (SELECT no, COUNT(*) n, SUM(tutar) h FROM ziyaret WHERE t > DATE '{T}' AND t <= DATE '{T}' + {ufuk} GROUP BY 1),
        si AS (SELECT no, SUM(tutar) h FROM iade WHERE t > DATE '{T}' AND t <= DATE '{T}' + {ufuk} GROUP BY 1),
        m AS (SELECT CAST(substr(musteri_id, 2) AS INTEGER) AS no, CAST(kayit_tarihi AS DATE) kayit FROM musteri)
        SELECT z.no, z.ziyaret, date_diff('day', son, DATE '{T}') sessizlik, satis, COALESCE(iade, 0) iade,
               COALESCE(iade_sayisi, 0) iade_sayisi, COALESCE(date_diff('day', son_iade, DATE '{T}'), 999) iade_gun, adet, online,
               ziyaret90, ziyaret180, satis180, date_diff('day', ilkt, son) ilk_son, date_diff('day', ilkt, DATE '{T}') ilk,
               date_diff('day', kayit, DATE '{T}') kidem,
               COALESCE(s.n, 0) sonra_ziyaret, COALESCE(s.h, 0) - COALESCE(si.h, 0) sonra_net
        FROM z LEFT JOIN i USING (no) LEFT JOIN s USING (no) LEFT JOIN si USING (no) JOIN m USING (no) ORDER BY z.no""").df()
    d["net"] = d.satis - d.iade
    d["gelmedi"] = (d.sonra_ziyaret == 0).astype(np.int8)
    return d


def medyan_aralik(con, T: str, gecmis: int = GECMIS) -> float:
    """Ardışık iki ziyaret arasının zincir medyanı (T'den önceki geçmişte)."""
    return float(con.execute(f"""SELECT MEDIAN(a) FROM (SELECT date_diff('day', LAG(t) OVER (PARTITION BY no ORDER BY t), t) a
        FROM ziyaret WHERE t <= DATE '{T}' AND t > DATE '{T}' - {gecmis}) WHERE a IS NOT NULL""").fetchone()[0])

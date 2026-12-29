"""Yeni müşteri tablosu (yalnız yayımlanan veri).

Her müşterinin günü ilk kimlikli alışverişinden sayılır: 0. gün ilk sepet, 1.–364. gün **kalan değer**. Katkı = tutar − adet × alış
fiyatı; iade eksi yazılır. `tablo(con, pencere, n)` n. günün akşamına kadar bilinenleri özellik, n+1.–364. günü sonuç yapar.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from .sabitler import CEKIRDEK, INDIRIM_ESIK, UFUK, VERI

#: İlk günün akşamında bilinenler.
SEPET = ("online", "magaza", "yas", "cinsiyet", "parca", "cesit", "tutar", "katki", "indirim_payi", "pahali", "kategori", "line", "segment")
#: n > 0 ise o güne kadarki davranış.
DAVRANIS = ("ziyaret_n", "satis_n", "katki_n", "son_n")
SONUC = ("kalan", "kalan_ciro", "kalan_ziyaret")


def baglan(kok: Path = VERI, cekirdek: Path = CEKIRDEK) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET memory_limit='8GB'; SET threads=6; SET preserve_insertion_order=false")
    for t in ("fis", "fis_satir", "musteri"):
        con.execute(f"CREATE VIEW {t} AS SELECT * FROM '{(Path(kok) / t).as_posix()}.parquet'")
    con.execute(f"CREATE VIEW urun AS SELECT * FROM '{(Path(cekirdek) / 'urun').as_posix()}.parquet'")
    kur(con)
    return con


def kur(con) -> None:
    """`yeni` (müşteri, ilk gün), `ilk` (ilk sepet), `hareket` (müşteri × gün × satış/iade; gün ilk alışverişten)."""
    con.execute("""CREATE TABLE f AS SELECT CAST(substr(fis_id, 2) AS INTEGER) AS fid, CAST(substr(musteri_id, 2) AS INTEGER) AS mno,
        CAST(tarih AS DATE) AS t, fis_tipi = 'iade' AS iade, kanal = 'online' AS online, magaza_id FROM fis WHERE musteri_id IS NOT NULL""")
    con.execute("""CREATE TABLE yeni AS SELECT m.mno, t0, yas, cinsiyet FROM (SELECT CAST(substr(musteri_id, 2) AS INTEGER) AS mno,
            CAST(kayit_tarihi AS DATE) AS kayit, yas_grubu AS yas, cinsiyet FROM musteri) m
        JOIN (SELECT mno, MIN(t) AS t0 FROM f WHERE NOT iade GROUP BY 1) i ON i.mno = m.mno AND i.t0 = m.kayit""")
    con.execute("""CREATE TABLE satir AS SELECT f.mno, f.fid, date_diff('day', y.t0, f.t) AS g, f.iade, f.online, f.magaza_id, s.urun_id,
            s.adet, s.tutar::DOUBLE AS tutar, s.indirim_tutari::DOUBLE AS indirim, (s.tutar - s.adet * u.alis_fiyati)::DOUBLE AS katki,
            u.ust_kategori AS kategori, u.line, u.fiyat_segmenti AS segment
        FROM f JOIN yeni y USING (mno) JOIN (SELECT CAST(substr(fis_id, 2) AS INTEGER) AS fid, urun_id, adet, tutar, indirim_tutari FROM fis_satir) s
            USING (fid) JOIN urun u USING (urun_id)""")
    con.execute("""CREATE TABLE hareket AS SELECT mno, g, iade, ROUND(SUM(tutar), 2) AS tutar, ROUND(SUM(katki), 2) AS katki FROM satir GROUP BY 1, 2, 3""")
    con.execute("CREATE TABLE s0 AS SELECT * FROM satir WHERE g = 0 AND NOT iade")
    con.execute("DROP TABLE satir")
    baskin = lambda k: f"""(SELECT mno, arg_max({k}, (x, {k})) AS {k} FROM (SELECT mno, {k}, ROUND(SUM(tutar), 2) AS x FROM s0 GROUP BY 1, 2) GROUP BY 1)"""
    con.execute(f"""CREATE TABLE ilk AS SELECT * FROM (SELECT mno, MAX(online::INTEGER) AS online, MIN(magaza_id) AS magaza, SUM(adet)::INTEGER AS parca,
            COUNT(DISTINCT urun_id)::INTEGER AS cesit, ROUND(SUM(tutar), 2) AS tutar, ROUND(SUM(katki), 2) AS katki, SUM(indirim) / NULLIF(SUM(indirim) + SUM(tutar), 0) AS indirim_payi,
            MAX(tutar / adet) AS pahali FROM s0 GROUP BY 1)
        JOIN {baskin('kategori')} USING (mno) JOIN {baskin('line')} USING (mno) JOIN {baskin('segment')} USING (mno)""")


def tablo(con, pencere: tuple[str, str], n: int = 0, ufuk: int = UFUK) -> pd.DataFrame:
    """Pencerede gelen her müşteri bir satır, `mno` sırasıyla."""
    a, b = pencere
    d = con.execute(f"""SELECT y.mno, y.t0, date_trunc('week', y.t0) AS hafta, y.yas, y.cinsiyet, i.* EXCLUDE (mno),
            COALESCE(h.ziyaret_n, 0) AS ziyaret_n, i.tutar + COALESCE(h.satis_n, 0) AS satis_n, i.katki + COALESCE(h.katki_n, 0) AS katki_n,
            COALESCE(h.son_n, 0) AS son_n, COALESCE(h.kalan, 0) AS kalan, COALESCE(h.kalan_ciro, 0) AS kalan_ciro, COALESCE(h.kalan_ziyaret, 0) AS kalan_ziyaret
        FROM yeni y JOIN ilk i USING (mno) LEFT JOIN (SELECT mno,
            COUNT(*) FILTER (g > 0 AND g <= {n} AND NOT iade) AS ziyaret_n, SUM(tutar) FILTER ((g > 0 OR iade) AND g <= {n}) AS satis_n,
            SUM(katki) FILTER ((g > 0 OR iade) AND g <= {n}) AS katki_n, MAX(g) FILTER (g <= {n} AND NOT iade) AS son_n,
            SUM(katki) FILTER (g > {n} AND g <= {ufuk}) AS kalan, SUM(tutar) FILTER (g > {n} AND g <= {ufuk}) AS kalan_ciro,
            COUNT(*) FILTER (g > {n} AND g <= {ufuk} AND NOT iade) AS kalan_ziyaret FROM hareket GROUP BY 1) h USING (mno)
        WHERE y.t0 BETWEEN DATE '{a}' AND DATE '{b}' ORDER BY y.mno""").df()
    para = ["satis_n", "katki_n", "kalan", "kalan_ciro"]
    d[para] = d[para].round(2)                                # toplama sırası son haneyi oynatmasın
    d["indirim_payi"] = d.indirim_payi.fillna(0).round(9)
    d["indirimli"] = d.indirim_payi > INDIRIM_ESIK
    d["gelmedi"] = (d.kalan_ziyaret == 0).astype(np.int8)
    return d

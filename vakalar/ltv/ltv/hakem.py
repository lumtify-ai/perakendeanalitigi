"""Hakem: gizli kaydı okur (Müşteri Terk vakasının çıkardığı). Yalnız `analiz` çağırır, yöntemler görmez."""

from __future__ import annotations

from datetime import date

import pandas as pd

from .sabitler import GUN0, HAKEM

GIZLI = ("arketip", "ziyaret_hizi", "terk_p", "kart_olasiligi")


def gun(t: str) -> int:
    return (date.fromisoformat(t) - date.fromisoformat(GUN0)).days


def bagla(con) -> None:
    con.execute(f"CREATE VIEW h_musteri AS SELECT * FROM '{(HAKEM / 'musteri.parquet').as_posix()}' WHERE no > 0")
    con.execute(f"CREATE VIEW h_fis AS SELECT * FROM '{(HAKEM / 'fis.parquet').as_posix()}'")


def dogrula(con) -> dict:
    """Gizli kaydın kimlikli fişleri yayımlananla (müşteri, gün, kanal, tip) düzeyinde birebir; değilse durur."""
    fark = con.execute(f"""
        WITH y AS (SELECT mno, date_diff('day', DATE '{GUN0}', t) AS gun, online::INTEGER AS kanal, iade::INTEGER AS tip, COUNT(*) AS n FROM f GROUP BY ALL),
        h AS (SELECT no AS mno, gun, kanal::INTEGER AS kanal, tip::INTEGER AS tip, COUNT(*) AS n FROM h_fis
              WHERE kart AND gun BETWEEN {gun('2023-01-01')} AND {gun('2025-12-31')} GROUP BY ALL)
        SELECT COUNT(*) FROM y FULL JOIN h USING (mno, gun, kanal, tip) WHERE y.n IS DISTINCT FROM h.n""").fetchone()[0]
    n = con.execute("SELECT COUNT(*) FROM f").fetchone()[0]
    if fark:
        raise RuntimeError(f"gizli kayıt yayımlananla tutmuyor: {fark} fark")
    return {"fis": n, "fark": fark}


def ekle(con, d: pd.DataFrame) -> pd.DataFrame:
    h = con.execute(f"SELECT no AS mno, {', '.join(GIZLI)} FROM h_musteri").df()
    return d.merge(h, on="mno", how="left", validate="1:1")


def gorunurluk(con, pencere: tuple[str, str]) -> dict:
    """Yeni görünenlerin kaçı önce kartsız gelmiş; sonraki 364 günün satış ziyaretlerinin kaçı kayıtta. İlk alışverişin kanalına göre."""
    a, b = pencere
    d = con.execute(f"""SELECT kanal, COUNT(*) AS n, AVG((once > 0)::INTEGER) AS once, SUM(kayitli) / SUM(hepsi) AS gorunen FROM (
          SELECT y.mno, ANY_VALUE(i.online) AS kanal, COUNT(*) FILTER (h.gun < y.g0) AS once,
                 COUNT(DISTINCT h.gun) FILTER (h.gun > y.g0 AND h.gun <= y.g0 + 364) AS hepsi,
                 COUNT(DISTINCT h.gun) FILTER (h.kart AND h.gun > y.g0 AND h.gun <= y.g0 + 364) AS kayitli
          FROM (SELECT mno, date_diff('day', DATE '{GUN0}', t0) AS g0 FROM yeni WHERE t0 BETWEEN DATE '{a}' AND DATE '{b}') y
          JOIN ilk i USING (mno) JOIN h_fis h ON h.no = y.mno AND h.tip = 0 GROUP BY 1) GROUP BY 1 ORDER BY 1""").df()
    return {("online" if r.kanal else "magaza"): {"n": int(r.n), "once": float(r.once), "gorunen": float(r.gorunen)} for r in d.itertuples()}

"""Hakem: gizli kaydı okur. Yalnız ölçü modülleri (`analiz`, `nedenler`) çağırır, yöntemler görmez."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from .sabitler import GUN0, HAKEM


def gun(t: str) -> int:
    return (date.fromisoformat(t) - date.fromisoformat(GUN0)).days


def bagla(con) -> None:
    con.execute(f"CREATE VIEW h_musteri AS SELECT * FROM '{(HAKEM / 'musteri.parquet').as_posix()}' WHERE no > 0")
    con.execute(f"CREATE VIEW h_fis AS SELECT * FROM '{(HAKEM / 'fis.parquet').as_posix()}'")
    con.execute(f"CREATE VIEW h_bos AS SELECT * FROM '{(HAKEM / 'bos_ziyaret.parquet').as_posix()}'")


def dogrula(con) -> dict:
    """Gizli kaydın kimlikli fişleri yayımlananla (müşteri, gün, kanal, tip) düzeyinde birebir; değilse durur."""
    fark = con.execute(f"""
        WITH y AS (SELECT CAST(substr(musteri_id, 2) AS INTEGER) AS no, date_diff('day', DATE '{GUN0}', CAST(tarih AS DATE)) gun,
                     (kanal = 'online')::INTEGER kanal, (fis_tipi = 'iade')::INTEGER tip, COUNT(*) n
                   FROM fis WHERE musteri_id IS NOT NULL GROUP BY ALL),
        h AS (SELECT no, gun, kanal::INTEGER kanal, tip::INTEGER tip, COUNT(*) n FROM h_fis
              WHERE kart AND gun BETWEEN {gun('2023-01-01')} AND {gun('2025-12-31')} GROUP BY ALL)
        SELECT COUNT(*) FROM y FULL JOIN h USING (no, gun, kanal, tip) WHERE y.n IS DISTINCT FROM h.n""").fetchone()[0]
    n = con.execute("SELECT (SELECT COUNT(*) FROM fis WHERE musteri_id IS NOT NULL), (SELECT COUNT(*) FROM musteri), "
                    "(SELECT COUNT(*) FROM h_musteri)").fetchone()
    if fark or n[1] != n[2]:
        raise RuntimeError(f"gizli kayıt yayımlananla tutmuyor: {fark} fark, müşteri {n[1]} / {n[2]}")
    return {"fis": n[0], "musteri": n[1], "fark": fark}


def ekle(con, d: pd.DataFrame, T: str, ufuk: int) -> pd.DataFrame:
    """`birakti` (terk günü ≤ T), `birakacak` (T < terk ≤ T + ufuk), `kartsiz_geldi` (ufukta kartsız satış fişi), `bilgili` (gizli
    bilgiyle gelmeme olasılığı)."""
    g = gun(T)
    h = con.execute(f"""SELECT m.no, terk_gun, kart_olasiligi, ziyaret_hizi, terk_p, ev_kapandi, COALESCE(k.n, 0) kartsiz
        FROM h_musteri m LEFT JOIN (SELECT no, COUNT(*) n FROM h_fis WHERE NOT kart AND tip = 0 AND no > 0
             AND gun > {g} AND gun <= {g + ufuk} GROUP BY 1) k USING (no) ORDER BY m.no""").df().set_index("no").loc[d.no]
    d = d.copy()
    tg = h.terk_gun.to_numpy()
    d["birakti"] = (tg >= 0) & (tg <= g)
    d["birakacak"] = (tg > g) & (tg <= g + ufuk)
    d["kartsiz_geldi"] = h.kartsiz.to_numpy() > 0
    d["bilgili"] = np.where(d.birakti, 1.0, gelmeme(h.terk_p.to_numpy(float), h.ziyaret_hizi.to_numpy(float),
                                                    d.online.to_numpy(float), h.kart_olasiligi.to_numpy(float), ufuk))
    return d


def gelmeme(terk_p, hiz, online, kart, ufuk) -> np.ndarray:
    """Üretecin kuralı: her ay başında terk_p ile bırakır, sağ kaldığı ayda hiz/12 ziyaret; kimlikli görünen pay online + kartlı."""
    ay = round(ufuk / 30.4)
    h = hiz / 12 * (online + (1 - online) * kart)
    p, sag = np.zeros_like(h), np.ones_like(h)
    for m in range(ay):
        p += sag * terk_p * np.exp(-h * m)
        sag = sag * (1 - terk_p)
    return p + sag * np.exp(-h * ay)

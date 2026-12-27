"""Neden gidiyorlar (spec §4.6): iade yanılgısı ve kapanan mağazalar. Hakem sütunları karşılaştırma içindir."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .hakem import gun


def iade(d: pd.DataFrame) -> dict:
    """İade eden ve etmeyenin gelmeme payı: ham, ziyaret sayısına göre, ve sabitlenmiş fark (ağırlık = iade edenlerin dağılımı)."""
    d = d.assign(iadeli=d.iade_sayisi > 0, zg=d.ziyaret.clip(upper=8), sg=(d.sessizlik // 60).clip(upper=5),
                 kg=np.select([d.online == 0, d.online == 1], [0, 2], 1), birakan=d.birakti | d.birakacak)
    o = {"ham": {}, "grup": [], "sabit": {}}
    for s in ("gelmedi", "birakan"):
        o["ham"][s] = {str(bool(k)): float(v) for k, v in d.groupby("iadeli")[s].mean().items()}
    o["ham"]["kisi"] = {str(bool(k)): int(v) for k, v in d.groupby("iadeli").size().items()}
    o["ham"]["ziyaret"] = {str(bool(k)): float(v) for k, v in d.groupby("iadeli").ziyaret.mean().items()}
    for z, g in d.groupby("zg"):
        satir = {"ziyaret": int(z)}
        for f, h in g.groupby("iadeli"):
            satir |= {f"kisi_{int(f)}": len(h), f"gelmedi_{int(f)}": float(h.gelmedi.mean()), f"birakan_{int(f)}": float(h.birakan.mean())}
        o["grup"].append(satir)
    for ad, sutun in (("ziyaret", ["zg"]), ("ziyaret, kanal", ["zg", "kg"]), ("ziyaret, kanal, son geliş", ["zg", "kg", "sg"])):
        o["sabit"][ad] = {s: sabit_fark(d, sutun, "iadeli", s) for s in ("gelmedi", "birakan")}
    return o


def sabit_fark(d: pd.DataFrame, sutun, kol: str, sonuc: str) -> float:
    g = d.groupby([*sutun, kol])[sonuc].agg(["mean", "size"]).unstack(kol)
    g = g.dropna()
    w = g["size"][True]
    return float(((g["mean"][True] - g["mean"][False]) * w).sum() / w.sum())


def kapanis(con, magaza: str, olay: str, sehirler: dict) -> list[dict]:
    """Kapanıştan önceki 365 günde en çok gittiği mağazası `magaza` olanlar, aynı şehirdekiler ve ötekiler: sonraki 365 gün."""
    g = gun(olay)
    ayni = [m for m, s in sehirler.items() if s == sehirler[magaza] and m not in (magaza, "ONL")]
    d = con.execute(f"""
        WITH f AS (SELECT CAST(substr(musteri_id, 2) AS INTEGER) AS no, magaza_id, COUNT(*) n, MAX(CAST(tarih AS DATE)) son FROM fis
                   WHERE fis_tipi = 'satis' AND musteri_id IS NOT NULL AND kanal = 'magaza'
                     AND CAST(tarih AS DATE) < DATE '{olay}' AND CAST(tarih AS DATE) >= DATE '{olay}' - 365 GROUP BY 1, 2),
        e AS (SELECT no, ARG_MAX(magaza_id, (n, son, magaza_id)) ev FROM f GROUP BY 1),
        g AS (SELECT CAST(substr(musteri_id, 2) AS INTEGER) AS no, MAX((kanal = 'online')::INTEGER) onl, MAX((kanal = 'magaza')::INTEGER) mag
              FROM fis WHERE fis_tipi = 'satis' AND musteri_id IS NOT NULL
                AND CAST(tarih AS DATE) >= DATE '{olay}' AND CAST(tarih AS DATE) < DATE '{olay}' + 365 GROUP BY 1)
        , p AS (SELECT CAST(substr(musteri_id, 2) AS INTEGER) AS no, MAX((kanal = 'online')::INTEGER) onl FROM fis
              WHERE fis_tipi = 'satis' AND musteri_id IS NOT NULL
                AND CAST(tarih AS DATE) < DATE '{olay}' AND CAST(tarih AS DATE) >= DATE '{olay}' - 365 GROUP BY 1)
        SELECT e.no, ev, COALESCE(g.onl, 0) onl, COALESCE(p.onl, 0) onl_once, COALESCE(mag, 0) mag, (terk_gun >= 0 AND terk_gun < {g}) once_birakti,
               (terk_gun >= {g} AND terk_gun < {g + 365}) birakti
        FROM e LEFT JOIN g USING (no) LEFT JOIN p USING (no) JOIN h_musteri USING (no)""").df()
    d["grup"] = np.where(d.ev == magaza, "kapanan", np.where(d.ev.isin(ayni), "aynı şehir", "öteki şehirler"))
    d["gelmedi"] = (d.onl == 0) & (d.mag == 0)
    d["kaldi_gelmedi"] = d.gelmedi & ~d.once_birakti & ~d.birakti
    d["birakan"] = d.once_birakti | d.birakti
    return [{"grup": k, "kisi": len(v), "gelmeyende_birakan": float(v.birakan[v.gelmedi].mean()),
             **{s: float(v[s].mean()) for s in ("gelmedi", "onl_once", "onl", "mag", "once_birakti", "birakti", "birakan", "kaldi_gelmedi")}}
            for k, v in d.groupby("grup")]

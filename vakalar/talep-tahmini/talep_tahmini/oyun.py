"""Kollar × müşteri akışları.

    python -m talep_tahmini.oyun ata                       # yalnız alımlar (koşmaz), özet basar
    python -m talep_tahmini.oyun kos [--kol sapma] [--yol 0]
"""

import argparse
import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

from talep_tahmini import hakem, simulasyon, tahmin, veri
from talep_tahmini import sabitler as sb

CIKTI = Path(__file__).resolve().parents[1] / "cikti"
ALIMLAR = CIKTI / "alimlar.json"


def alimlar_yaz() -> dict:
    """Bütün kolların kategori alımları; bir kez hesaplanır, bütün akışlarda aynıdır."""
    con = veri.baglan()
    d = {}
    for sezon in sb.KARAR:
        b = tahmin.ogren(con, sezon)
        g = hakem.kategori(sezon)
        for kol in tahmin.KOLLAR:
            d.setdefault(kol, {})[sezon] = {k: float(v) for k, v in tahmin.alim(kol, b, g if kol in tahmin.KAHINLER else None).items()}
    ALIMLAR.parent.mkdir(parents=True, exist_ok=True)
    ALIMLAR.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


@lru_cache(maxsize=1)
def alimlar() -> dict:
    return json.loads(ALIMLAR.read_text(encoding="utf-8")) if ALIMLAR.exists() else alimlar_yaz()


def carpan(kol: str) -> dict[str, float] | None:
    if kol == "lumoda":
        return None
    a = alimlar()
    il = veri.ilk_alim(veri.baglan(), list(sb.KARAR))
    kat = il.groupby(["sezon", "alt"])["ilk"].sum()
    return {o: a[kol][s][k] / kat[s, k] for o, s, k in il[["option_id", "sezon", "alt"]].itertuples(index=False)}


def kos(kol: str, yol: int) -> pd.DataFrame:
    return simulasyon.kos(kol, carpan(kol), yol)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("is_", choices=("ata", "kos"))
    p.add_argument("--kol", action="append")
    p.add_argument("--yol", type=int, action="append")
    a = p.parse_args()
    if a.is_ == "ata":
        d = alimlar_yaz()
        t = pd.DataFrame({k: {s: sum(v.values()) for s, v in x.items()} for k, x in d.items()}).T
        print((t / t.loc["lumoda"]).round(3).to_string())
        for s in sb.KARAR:
            g = hakem.kategori(s)
            print(s, "hata % (gizli talebe göre)", {k: round(100 * float((pd.Series(d[k][s]) / (1 if k.startswith("gecen_") else sb.ALIM_ORANI) - g).abs().sum() / g.sum()), 1) for k in d})
        return
    for y in a.yol or sb.YOLLAR:
        for kol in a.kol or tahmin.KOLLAR:
            kos(kol, y)


if __name__ == "__main__":
    main()

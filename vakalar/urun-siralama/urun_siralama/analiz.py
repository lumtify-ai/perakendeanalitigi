"""Ölçü: koşulardan `cikti/analiz.json`. Tıklama beklenen tıklamadır (gizli ilgi, Lumoda'nın liste trafiği); satış iddiası yok (spec §2).

    python -m urun_siralama.analiz
"""

from __future__ import annotations

import json
import sys

import duckdb
import numpy as np
import pandas as pd

from . import kosu, veri
from .motor import dogrula
from .sabitler import AKISLAR, BAS, CIKTI, CRM, KOLLAR, MANSET, SON, TABAN
from .sira import ham_egri

YARIYIL = [("1", "2024-01-01", "2024-06-30"), ("2", "2024-07-01", "2024-12-31"), ("3", "2025-01-01", "2025-06-30"), ("4", "2025-07-01", "2025-12-31")]
YAS = [(0, 2), (3, 6), (7, 13), (14, 27)]
YENI_GUN = 28
CIFT = [("duzeltilmis", "oran"), ("duzeltilmis", "tiklama"), ("kesif", "duzeltilmis"), ("agac", "duzeltilmis"), ("yer_ayir", "lumoda"),
        ("duzeltilmis_bedenli", "duzeltilmis"), ("duzeltilmis_bedenli", "lumoda"), ("lumoda_bedenli", "lumoda"), ("tiklama", "lumoda"),
        ("duzeltilmis", "yer_ayir"), ("kahin", "duzeltilmis")]


def ozet(x) -> dict:
    x = np.asarray(x, float)
    return {"medyan": float(np.median(x)), "en_az": float(x.min()), "en_cok": float(x.max()), "arti": int((x > 0).sum()), "n": len(x)}


def yukle(kol: str, akis: int) -> dict:
    with np.load(kosu.KOSULAR / f"{kol}_{akis}.npz") as z:
        return {k: z[k] for k in z.files}


def tpg(s: dict, sutun: str, gunler=slice(None), listeler=slice(None)) -> float:
    """100 liste görüntülemesi başına beklenen tıklama."""
    w = s["agirlik"][gunler][:, listeler]
    return float(100 * (s[sutun][gunler][:, listeler] * w).sum() / w.sum())


def goreli(a, b) -> dict:
    return ozet(100 * (np.asarray(a) / np.asarray(b) - 1))


def uygunluk(h: dict, d: int) -> np.ndarray:
    hz = h["dn"].hz
    l, c, v = hz.penceresi
    return hz.stoklu[d] & (l <= d) & (d <= c) & v


def sira_olculeri(h: dict, kol: str) -> dict:
    """Akış 0: kategori listesinde hiç görünmeyen uygun ürün-gün, gün başına ilk 5'te değişen ürün, yeni ürünün ortanca sırası."""
    s = yukle(kol, 0)["sira"]
    hz, a = h["dn"].hz, veri.gun(BAS)
    kat = s[:, hz.liste_turu[s[1]] == 0]
    d, l, r, op = kat
    gorunen = pd.Series(1, index=pd.MultiIndex.from_arrays([d, op])).groupby(level=0).size()
    toplam = {x: int(uygunluk(h, x).sum()) for x in gorunen.index}
    yeni = (h["u"].line.to_numpy()[op] == "Collection") & (d - hz.penceresi[0][op] < YENI_GUN) & (hz.penceresi[0][op] >= a)
    ilk5 = pd.DataFrame({"d": d, "l": l, "op": op})[r <= 5]
    dun = ilk5.assign(d=ilk5.d + 1)
    ayni = len(ilk5.merge(dun, on=["d", "l", "op"]))
    return {"gorunmeyen_gun": int(sum(toplam.values()) - gorunen.sum()), "uygun_gun": int(sum(toplam.values())),
            "gorunmeyen_yuzde": float(100 * (1 - gorunen.sum() / sum(toplam.values()))),
            "ilk5_degisen": float(5 * (1 - ayni / len(ilk5[ilk5.d > a]))),
            "yeni_ortanca_sira": {f"{x}-{y}": float(np.median(r[yeni & (d - hz.penceresi[0][op] >= x) & (d - hz.penceresi[0][op] <= y)])) for x, y in YAS}}


def yeni_maske(h: dict) -> np.ndarray:
    """[gün, option] ölçüm penceresinde çıkan Collection ürününün yaşı; değilse −1."""
    a, b = veri.gun(BAS), veri.gun(SON)
    lans = h["dn"].hz.penceresi[0]
    yas = np.arange(a, b + 1)[:, None] - lans[None, :]
    return np.where((h["u"].line.to_numpy() == "Collection") & (lans >= a) & (yas >= 0), yas, -1)


def deney(h: dict) -> dict:
    """Canlı deney hesabı: kol başına kaç oturum, iki kola eşit bölünen sitede kaç gün (%80 güç, %5 yanılma)."""
    v = duckdb.sql(f"""SELECT COUNT(DISTINCT oturum_id) oturum, SUM((olay_tipi = 'siparis')::INTEGER) siparis,
            SUM((olay_tipi = 'liste_goruntuleme')::INTEGER) goruntuleme, SUM((olay_tipi = 'tiklama')::INTEGER) tiklama,
            COUNT(DISTINCT CAST(zaman AS DATE)) gun FROM '{(CRM / 'online_olay.parquet').as_posix()}'""").df().iloc[0]
    p = float(v.siparis / v.oturum)
    out = {k: float(v[k]) for k in v.index} | {"siparis_orani": p, "oturum_gun": float(v.oturum / v.gun)}
    for f in (1, 2, 5, 10):
        n = 2 * (1.96 + 0.8416) ** 2 * p * (1 - p) / (p * f / 100) ** 2
        out[f"fark_{f}"] = {"oturum_kol": float(n), "gun": float(2 * n / out["oturum_gun"])}
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    h = kosu.hazirla(denetle=False)
    dn, a = h["dn"], veri.gun(BAS)
    son = veri.gun("2025-08-31")
    out = {"denetim": dogrula(dn, veri.liste_kaydi("2023-01-01", "2025-08-31"), son)}
    from perakende_veri.v4.crm.online import bakilma
    gizli = bakilma(np.arange(1, 49)) / bakilma(1)
    out["egri"] = {"ham": ham_egri(h["kayit"]).tolist(), "duzeltilmis": h["egri"].tolist(), "gizli": gizli.tolist(),
                   "sapma_en_cok_yuzde": float(100 * np.abs(h["egri"] / gizli - 1).max())}
    tur = dn.hz.liste_turu
    gun = {ad: slice(veri.gun(x) - a, veri.gun(y) - a + 1) for ad, x, y in YARIYIL}
    yas = yeni_maske(h)
    ham: dict = {}
    for kol in KOLLAR:
        r = {"tpg": [], "bedenli": [], "yeni": [], "gercek": [], "yariyil": {y: [] for y in gun}, "tur": {"kategori": [], "arama": []},
             "liste": {l: [] for l in dn.listeler if l.startswith(("kategori", "arama"))}, "yas": {f"{x}-{y}": [] for x, y in YAS}}
        for i in range(AKISLAR):
            s = yukle(kol, i)
            r["tpg"].append(tpg(s, "beklenen"))
            r["bedenli"].append(tpg(s, "bedenli"))
            v = s["agirlik"].sum()
            r["yeni"].append(float(100 * s["tik_option"][(yas >= 0) & (yas < YENI_GUN)].sum() / v))
            r["gercek"].append(float(100 * s["gerceklesen"].sum() / v))
            for y, g in gun.items():
                r["yariyil"][y].append(tpg(s, "beklenen", g))
            for ad, t in (("kategori", 0), ("arama", 3)):
                r["tur"][ad].append(tpg(s, "beklenen", slice(None), np.flatnonzero(tur == t)))
            for l in r["liste"]:
                r["liste"][l].append(tpg(s, "beklenen", slice(None), [dn.listeler.index(l)]))
            for x, y in YAS:
                r["yas"][f"{x}-{y}"].append(float(s["tik_option"][(yas >= x) & (yas <= y)].sum()))
        r["sira"] = sira_olculeri(h, kol)
        ham[kol] = r
        print(kol, round(np.median(r["tpg"]), 2), flush=True)
    L, K = ham[TABAN], ham["kahin"]
    out["kol"] = {}
    for kol, r in ham.items():
        out["kol"][kol] = {
            "tpg": ozet(r["tpg"]), "gercek": ozet(r["gercek"]), "fark": goreli(r["tpg"], L["tpg"]), "bedenli": ozet(r["bedenli"]),
            "bedenli_fark": goreli(r["bedenli"], L["bedenli"]), "bedensiz": ozet(np.array(r["tpg"]) - np.array(r["bedenli"])),
            "yeni": ozet(r["yeni"]), "yeni_fark": goreli(r["yeni"], L["yeni"]),
            "tavan_payi": ozet(100 * (np.array(r["tpg"]) - L["tpg"]) / (np.array(K["tpg"]) - L["tpg"])),
            "yariyil": {y: goreli(v, L["yariyil"][y]) for y, v in r["yariyil"].items()},
            "tur": {t: goreli(v, L["tur"][t]) for t, v in r["tur"].items()},
            "liste": {l: {"tpg": ozet(v), "fark": goreli(v, L["liste"][l])} for l, v in r["liste"].items()},
            "yas_kahine_gore": {y: ozet(100 * np.array(v) / np.array(K["yas"][y])) for y, v in r["yas"].items()},
            "yas_lumodaya_gore": {y: goreli(v, L["yas"][y]) for y, v in r["yas"].items()},
            "sira": r["sira"]}
    out["cift"] = {f"{x} − {y}": {"tpg": goreli(ham[x]["tpg"], ham[y]["tpg"]), "bedenli": goreli(ham[x]["bedenli"], ham[y]["bedenli"]),
                                 "yeni": goreli(ham[x]["yeni"], ham[y]["yeni"])} for x, y in CIFT}
    m = out["kol"][MANSET]
    out["hukum"] = bool(m["fark"]["arti"] == AKISLAR and all(v["arti"] == AKISLAR for v in m["yariyil"].values()))
    s = yukle(TABAN, 0)
    out["trafik"] = {"goruntuleme_gun": float(s["agirlik"].sum() / len(s["agirlik"])), "gun": int(len(s["agirlik"]))}
    out["deney"] = deney(h)
    (CIKTI / "analiz.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Koşuları ve tahminleri ölçer, `cikti/analiz.json`a yazar. Hakemi (gizli talep) yalnız burada ve kâhin kollarında okuruz.

    python -m talep_tahmini.analiz [--parasiz]
"""

import argparse
import json

import numpy as np
import pandas as pd

from talep_tahmini import aylik, hakem, oyun, simulasyon, tahmin, veri
from talep_tahmini import sabitler as sb

CIKTI = oyun.CIKTI
SEZONLAR = (*sb.OLCUM_SEZONLARI, sb.ACIK_SEZON)


def hata(f, g) -> dict:
    """Ağırlıklı mutlak hata ve toplam sapma (tahmin ÷ gerçek − 1)."""
    f, g = np.asarray(f, float), np.asarray(g, float)
    return {"hata": float(np.abs(f - g).sum() / g.sum()), "sapma": float(f.sum() / g.sum() - 1)}


def geri_kurma(con) -> dict:
    """Her sezon, bir yıl sonraki karar gününde görülen hâliyle: satış, iade, geri kurulan talep, gizli gerçek."""
    d = {}
    for sezon, T in [*sb.KARAR.items(), ("son", "2026-01-01")]:
        g = tahmin.geri_kurulan(con, T)
        son = g["sezon"].unique() if sezon != "son" else ["SS25"]
        for s in son:
            if s in d:
                continue
            x = g[g["sezon"] == s].merge(hakem.gercek_talep()[["option_id", "gercek", "liste", "plan"]], on="option_id")
            k = x.groupby("alt")[["satis", "iade", "talep", "ilk", "gercek", "liste", "plan"]].sum()
            d[s] = {"T": T, "option": len(x), **{c: float(x[c].sum()) for c in ("satis", "iade", "talep", "ilk", "gercek", "liste", "plan")},
                    "raf_payi": float((x["raf_payi"] * x["talep"]).sum() / x["talep"].sum()),
                    "hata_satis": hata(k["satis"], k["gercek"]), "hata_talep": hata(k["talep"], k["gercek"]), "hata_plan": hata(k["plan"], k["gercek"]),
                    "option_hata_satis": hata(x["satis"], x["gercek"]), "option_hata_talep": hata(x["talep"], x["gercek"]),
                    "kategori": {a: {c: float(v) for c, v in r.items()} for a, r in k.iterrows()}}
    return d


def iade_kanal(con) -> dict:
    r = con.execute("""SELECT CASE WHEN magaza_id::VARCHAR = 'ONL' THEN 'online' ELSE 'mağaza' END, -SUM(CASE WHEN adet < 0 THEN adet END) / SUM(CASE WHEN adet > 0 THEN adet END)
                       FROM (SELECT DISTINCT * FROM satis) GROUP BY 1""").fetchall()
    return {a: float(b) for a, b in r}


def ornek_option(con) -> dict:
    """Yazı 2'nin örneği: SS24 eteklerinin çok satan yarısından, raflarda en az kalanı."""
    T = sb.KARAR["SS25"]
    h = veri.pencere_hucreleri(con, ["SS24"], T)
    g = tahmin.geri_kurulan(con, T)
    g = g[(g["sezon"] == "SS24") & (g["alt"] == "Etek")].merge(hakem.gercek_talep()[["option_id", "gercek"]], on="option_id")
    x = g[g["satis"] >= g["satis"].median()].sort_values("raf_payi").iloc[0]
    e = h[h["option_id"] == x["option_id"]].groupby("yas").agg(satis=("satis", "sum"), gun=("gun", "sum"))
    ad = con.execute("SELECT any_value(model_adi)::VARCHAR, any_value(renk)::VARCHAR, any_value(alt_kategori)::VARCHAR FROM urun WHERE option_id::VARCHAR = ?", [x["option_id"]]).fetchone()
    return {"option_id": x["option_id"], "ad": " / ".join(map(str, ad)), **{k: float(x[k]) for k in ("satis", "iade", "talep", "gercek", "ilk", "raf_payi")},
            "hafta": [(int(i), float(r.satis), float(r.gun)) for i, r in e.iterrows()]}


def kampanya_gunleri(con) -> dict:
    """Ay ay, bütün zinciri kapsayan kampanyalı gün (ikinci ürün ve Black Friday): bu yıl ve geçen yıl."""
    k = veri.kampanyalar(con)
    k = k[k["tip"].isin(["ikinci_urun", "black_friday"])]
    say = lambda p: sum(((k["baslangic"] <= g) & (k["bitis"] >= g)).any() for g in pd.date_range(p.start_time, p.end_time.normalize()))
    return {s: {str(a): [int(say(a)), int(say(a - 12))] for a in aylik.aylar(s)} for s in SEZONLAR}


def butce(con) -> tuple[dict, dict]:
    d, demo = {}, {}
    top = {}
    for sezon in SEZONLAR:
        b = aylik.Butce(con, sezon)
        g = aylik.gercek(con, b)
        s = {**b.adimlar, "agac": b.agac(), "plan": aylik.plan(con, b)}
        s["hedefle"] = s["magaza"] * sb.HEDEF_BUYUME
        s["buyume_bilinse"] = s["magaza"] * (g.sum() / s["magaza"].sum())
        s["agac_duzey_bilinse"] = s["agac"] * (g.sum() / s["agac"].sum())
        q = b.buyume_gunluk.groupby(b.buyume_gunluk["tarih"].dt.to_period("M")).agg(bu=("bu", "sum"), gecen=("gecen", "sum"), n=("bu", "size"))
        ay = (q["bu"] / q["gecen"] - 1)[q["n"] >= 28]
        d[sezon] = {"esneklik": b.esneklik, "bf": b.bf, "buyume": b.buyume, "olculdu": b.olculdu, "ay_buyume": {str(k): float(v) for k, v in ay.items()},
                    "gereken_buyume": float(g.sum() / s["magaza"].sum()), "gereken_dv": aylik.gereken_buyume_dv(con, b), "pay_devamli": float(b.magaza_dv[1] / b.magaza_dv.sum()), "gercek": float(g.sum()), "tahmin": {k: float(v.sum()) for k, v in s.items()},
                    "hata": {k: hata(v, g) for k, v in s.items()},
                    "ay": {str(a): {"gercek": float(g[i].sum()), **{k: float(v[i].sum()) for k, v in s.items()}} for i, a in enumerate(b.ay)},
                    "kanal": {("mağaza", "online")[k]: {"gercek": float(g[:, k].sum()), **{n: float(v[:, k].sum()) for n, v in s.items()}} for k in (0, 1)}}
        for k, v in {**s, "gercek": g}.items():
            top.setdefault(k, []).append(v.ravel())
    G = np.concatenate(top["gercek"])
    return d, {k: hata(np.concatenate(v), G) for k, v in top.items() if k != "gercek"}


def kategori(con) -> dict:
    a = oyun.alimlar()
    d = {"hata": {}, "alim": {k: {s: sum(v.values()) for s, v in x.items()} for k, x in a.items()}, "satir": {}, "sapma": {}, "sapma_kat": {}}
    for s in SEZONLAR:
        g = hakem.kategori(s)
        b = tahmin.ogren(con, s)
        d["sapma"][s] = {"son": tahmin._sapma(b.gecmis), "sezon": {x: tahmin._sapma(y) for x, y in b.gecmis.groupby("sezon")}, "buyume": b.buyume}
        k = b.gecmis.groupby("alt")[["talep", "ilk"]].apply(tahmin._sapma)
        d["sapma_kat"][s] = {"en_az": [k.idxmin(), float(k.min())], "en_cok": [k.idxmax(), float(k.max())]}
        t = {kol: pd.Series(a[kol][s]) / (1 if kol.startswith("gecen_") else sb.ALIM_ORANI) for kol in a}
        d["hata"][s] = {kol: hata(t[kol].reindex(g.index), g) for kol in a}
        l = hakem.kategori(s, "liste")
        d.setdefault("hata_liste", {})[s] = {kol: hata(t[kol].reindex(l.index), l) for kol in a}
        d["satir"][s] = {alt: {"gercek": float(g[alt]), **{kol: float(t[kol][alt]) for kol in a}} for alt in g.index}
    return d


def oz(v) -> dict:
    v = np.asarray(v, float)
    return {"medyan": float(np.median(v)), "en_az": float(v.min()), "en_cok": float(v.max()), "arti": int((v > 0).sum()), "n": len(v), "yol": v.tolist()}


def para() -> dict:
    yol = list(sb.YOLLAR)
    L = {y: oyun.kos("lumoda", y) for y in yol}

    def fark(kol, y):
        a, b = oyun.kos(kol, y), L[y]
        r = b[["option_id", "sezon", "alt"]].copy()
        al = lambda d: d["alinan"] * d["alis"]
        ka = lambda d: np.maximum(d["alinan"] - d["satilan"], 0) * d["alis"]
        r["ciro"], r["alim"], r["kalan"] = a["ciro"] - b["ciro"], al(a) - al(b), ka(a) - ka(b)
        r["net"] = r["ciro"] - r["alim"]
        r["net_kalan"] = r["net"] + r["kalan"]
        for c in ("ilk", "rpt", "satilan", "satilan_tam"):
            r[c] = a[c] - b[c]
        return r
    OLC = ("net", "net_kalan", "ciro", "alim", "kalan", "ilk", "rpt", "satilan", "satilan_tam")
    F = {(k, y): fark(k, y) for k in tahmin.KOLLAR if k != "lumoda" for y in yol}
    d = {"kol": {}, "demo": {}, "taban": {}, "cift": {}}
    olcum = list(sb.OLCUM_SEZONLARI)
    for s in SEZONLAR:
        x = [L[y][L[y]["sezon"] == s] for y in yol]
        d["taban"][s] = {"ciro": float(np.median([q["ciro"].sum() for q in x])), "alim": float(np.median([(q["alinan"] * q["alis"]).sum() for q in x])),
                         **{c: float(np.median([q[c].sum() for q in x])) for c in ("ilk", "rpt", "satilan", "satilan_tam", "alinan")}}
    for k in tahmin.KOLLAR[1:]:
        t = {}
        for ad, sec in {"olcum": olcum, **{s: [s] for s in SEZONLAR}}.items():
            t[ad] = {c: oz([F[k, y].loc[F[k, y]["sezon"].isin(sec), c].sum() for y in yol]) for c in OLC}
        # İkame: sezonluk ürün eksik kalınca müşterinin bir kısmı devamlı ürüne geçer; ölçü sezonlarının dışında kalan etki
        t["devamli"] = {c: oz([F[k, y].loc[F[k, y]["sezon"] == "DEVAMLI", c].sum() for y in yol]) for c in ("net", "ciro", "satilan")}
        # Bütün zincir, sezon bitmeden kesilen AW25 dışında (alımının tamamı sayılır, satışı yarım kalır)
        t["butun"] = {c: oz([F[k, y].loc[F[k, y]["sezon"] != "AW25", c].sum() for y in yol]) for c in ("net", "net_kalan")}
        d["kol"][k] = t
        d["demo"][k] = {alt: {c: oz([F[k, y].loc[F[k, y]["sezon"].isin(olcum) & (F[k, y]["alt"] == alt), c].sum() for y in yol])["medyan"] for c in OLC}
                        for alt in sorted(L[0].loc[L[0]["sezon"].isin(olcum), "alt"].unique())}
        d.setdefault("demo_sezon", {})[k] = {s: {alt: {c: oz([F[k, y].loc[(F[k, y]["sezon"] == s) & (F[k, y]["alt"] == alt), c].sum() for y in yol])["medyan"] for c in OLC}
                                                  for alt in sorted(L[0].loc[L[0]["sezon"] == s, "alt"].unique())} for s in SEZONLAR}
    d["taban_kat"] = {s: {alt: {c: float(np.median([L[y].loc[(L[y]["sezon"] == s) & (L[y]["alt"] == alt), c].sum() for y in yol])) for c in ("ilk", "rpt", "satilan", "satilan_tam", "ciro")}
                          for alt in sorted(L[0].loc[L[0]["sezon"] == s, "alt"].unique())} for s in SEZONLAR}
    n = lambda k, y, c="net", s=olcum: F[k, y].loc[F[k, y]["sezon"].isin(s), c].sum()
    for a, b in (("sapma", "x110"), ("sapma", "sapma_kategori"), ("kahin", "sapma"), ("kahin", "kahin_toplam"), ("kahin", "temiz"), ("temiz", "gecen_buyume"), ("x120", "x110"), ("x130", "x120"), ("x150", "x130"), ("x120", "sapma"), ("x130", "kahin"), ("kahin_x120", "x120"), ("kahin_x120", "kahin"), ("kahin_x120", "x130"), ("kahin", "x130"), ("kahin", "x120"), ("x150", "x120")):
        d["cift"][f"{a}-{b}"] = {c: oz([n(a, y, c) - n(b, y, c) for y in yol]) for c in ("net", "net_kalan")}
    b = lambda k, y, c: F[k, y].loc[F[k, y]["sezon"] != "AW25", c].sum()
    for x1, x2 in (("sapma", "x110"), ("x120", "x110"), ("x130", "x110"), ("x150", "x130"), ("kahin", "sapma"), ("kahin_x120", "x130")):
        d.setdefault("cift_butun", {})[f"{x1}-{x2}"] = {c: oz([b(x1, y, c) - b(x2, y, c) for y in yol]) for c in ("net", "net_kalan")}
    # Üç sezonun toplamı tek bir kategoriden mi geliyor?
    d["yogun"] = {k: sorted(((a, v["net"]) for a, v in d["demo"][k].items()), key=lambda t: -abs(t[1]))[:5] for k in ("sapma", "temiz", "gecen_satis", "x110", "x130")}
    return d


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--parasiz", action="store_true", help="koşulara bakmadan yalnız tahmin ölçüleri")
    a = p.parse_args()
    con = veri.baglan()
    yer = CIKTI / "analiz.json"
    d = json.loads(yer.read_text(encoding="utf-8")) if yer.exists() else {}
    yaz = lambda: yer.write_text(json.dumps(d, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if a.parasiz or "kategori" not in d:
        d |= {"geri": geri_kurma(con), "iade": iade_kanal(con), "ornek": ornek_option(con), "kampanya_gun": kampanya_gunleri(con)}
        yaz()
        d["butce"], d["butce_toplam"] = butce(con)
        yaz()
        d["kategori"] = kategori(con)
        yaz()
    if not a.parasiz:
        d["para"] = para()
        yaz()


if __name__ == "__main__":
    main()

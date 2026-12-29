"""Ölçü: koşulardan `cikti/analiz.json`. Tıklama beklenen tıklamadır (gizli ilgi, Lumoda'nın liste trafiği); satış iddiası yok (spec §2).

    python -m urun_siralama.analiz
"""

from __future__ import annotations

import json
import os
import sys

import duckdb
import numpy as np
import pandas as pd

from . import kosu, veri
from .motor import dogrula
from .sabitler import AKISLAR, BAS, CIKTI, CRM, GECMIS_BAS, KOLLAR, MANSET, SON, TABAN
from .sira import ham_egri

YARIYIL = [("1", "2024-01-01", "2024-06-30"), ("2", "2024-07-01", "2024-12-31"), ("3", "2025-01-01", "2025-06-30"), ("4", "2025-07-01", "2025-12-31")]
YAS = [(0, 2), (3, 6), (7, 13), (14, 27)]
YENI_GUN = 28
CIFT = [("duzeltilmis", "oran"), ("duzeltilmis", "tiklama"), ("kesif", "duzeltilmis"), ("agac", "duzeltilmis"), ("yer_ayir", "lumoda"),
        ("duzeltilmis_bedenli", "duzeltilmis"), ("duzeltilmis_bedenli", "lumoda"), ("lumoda_bedenli", "lumoda"), ("tiklama", "lumoda"),
        ("duzeltilmis", "yer_ayir"), ("kahin", "duzeltilmis"), ("fermuar", "lumoda"), ("fermuar", "duzeltilmis"), ("carpim", "fermuar"),
        ("fermuar", "fermuar_tiklama"), ("fermuar_bedenli", "fermuar"), ("fermuar_bedenli", "carpim"), ("fermuar_bedenli", "lumoda"),
        ("lumoda", "rastgele")]
YER = {"5": 0, "10": 1, "24": 2}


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
    """Akış 0: kategori listesinin 48 sırasına sığmayan uygun ürün-gün (yönteme bağlı değil), ilk 28 günündeki ürünün dışarıda kaldığı gün, gün başına ilk 5'te değişen ürün, yeni ürünün ortanca sırası."""
    s = yukle(kol, 0)["sira"]
    hz, a = h["dn"].hz, veri.gun(BAS)
    kat = s[:, hz.liste_turu[s[1]] == 0]
    d, l, r, op = kat
    gorunen = pd.Series(1, index=pd.MultiIndex.from_arrays([d, op])).groupby(level=0).size()
    toplam = {x: int(uygunluk(h, x).sum()) for x in gorunen.index}
    yeni = (h["u"].line.to_numpy()[op] == "Collection") & (d - hz.penceresi[0][op] < YENI_GUN) & (hz.penceresi[0][op] >= a)
    line, lans = h["u"].line.to_numpy(), hz.penceresi[0]
    yeni_uygun = {x: uygunluk(h, x) & (line == "Collection") & (x - lans < YENI_GUN) & (lans >= a) for x in toplam}
    n_yeni = int(sum(m.sum() for m in yeni_uygun.values()))
    ilk5 = pd.DataFrame({"d": d, "l": l, "op": op})[r <= 5]
    dun = ilk5.assign(d=ilk5.d + 1)
    ayni = len(ilk5.merge(dun, on=["d", "l", "op"]))
    return {"gorunmeyen_gun": int(sum(toplam.values()) - gorunen.sum()), "uygun_gun": int(sum(toplam.values())),
            "gorunmeyen_yuzde": float(100 * (1 - gorunen.sum() / sum(toplam.values()))),
            "yeni_uygun_gun": n_yeni, "yeni_gorunmeyen_yuzde": float(100 * (1 - yeni.sum() / n_yeni)),
            "ilk5_degisen": float(5 * (1 - ayni / len(ilk5[ilk5.d > a]))),
            "yeni_ortanca_sira": {f"{x}-{y}": float(np.median(r[yeni & (d - hz.penceresi[0][op] >= x) & (d - hz.penceresi[0][op] <= y)])) for x, y in YAS}}


def yeni_maske(h: dict) -> np.ndarray:
    """[gün, option] ölçüm penceresinde çıkan Collection ürününün yaşı; değilse −1."""
    a, b = veri.gun(BAS), veri.gun(SON)
    lans = h["dn"].hz.penceresi[0]
    yas = np.arange(a, b + 1)[:, None] - lans[None, :]
    return np.where((h["u"].line.to_numpy() == "Collection") & (lans >= a) & (yas >= 0), yas, -1)


def liste_turleri(h: dict) -> dict:
    """Ölçülmeyen iki listeyle birlikte: tıklamanın liste türüne dağılımı ve sahnedeki ürünün ilk iki haftada `yeni gelenler`deki yeri."""
    f = (CRM / "online_liste_gunluk.parquet").as_posix()
    v = duckdb.sql(f"SELECT split_part(liste, ':', 1) tur, SUM(tiklama)::DOUBLE t FROM '{f}' WHERE tarih BETWEEN '{BAS}' AND '{SON}' GROUP BY 1").df()
    dn = h["dn"]
    l0 = int(dn.hz.penceresi[0][np.flatnonzero(dn.option_id == SAHNE)[0]])
    e = duckdb.sql(f"""SELECT SUM(tiklama)::DOUBLE t, MEDIAN(sira) s FROM '{f}' WHERE liste = 'yeni_gelenler' AND option_id = '{SAHNE}'
            AND tarih BETWEEN '{veri.tarih(l0)}' AND '{veri.tarih(l0 + 13)}'""").df().iloc[0]
    return {"pay": {r.tur: float(100 * r.t / v.t.sum()) for r in v.itertuples()}, "sahne_tiklama": float(e.t), "sahne_sira": float(e.s)}


def deney(h: dict) -> dict:
    """Canlı deney hesabı: kol başına kaç oturum, iki kola eşit bölünen sitede kaç gün (%80 güç, %5 yanılma)."""
    v = duckdb.sql(f"""SELECT COUNT(DISTINCT oturum_id) oturum, SUM((olay_tipi = 'siparis')::INTEGER) siparis,
            SUM((olay_tipi = 'liste_goruntuleme')::INTEGER) goruntuleme, SUM((olay_tipi = 'tiklama')::INTEGER) tiklama,
            COUNT(DISTINCT CAST(zaman AS DATE)) gun FROM '{(CRM / 'online_olay.parquet').as_posix()}'""").df().iloc[0]
    p = float(v.siparis / v.oturum)
    out = {k: float(v[k]) for k in v.index} | {"siparis_orani": p, "oturum_gun": float(v.oturum / v.gun)}
    # Ziyaret başına ciro (iadesi düşülmüş): sepet de oynar, aynı göreli fark daha uzun sürer.
    b = duckdb.sql(f"""WITH o AS (SELECT DISTINCT fis_id FROM '{(CRM / 'online_olay.parquet').as_posix()}' WHERE olay_tipi = 'siparis'),
            x AS (SELECT s.fis_id, s.fis_satir_id, s.tutar FROM '{(CRM / 'fis_satir.parquet').as_posix()}' s JOIN o USING (fis_id)),
            i AS (SELECT orijinal_fis_satir_id fis_satir_id, SUM(tutar) iade FROM '{(CRM / 'fis_satir.parquet').as_posix()}' WHERE orijinal_fis_satir_id IS NOT NULL GROUP BY 1),
            n AS (SELECT fis_id, SUM(x.tutar + COALESCE(i.iade, 0)) net FROM x LEFT JOIN i USING (fis_satir_id) GROUP BY 1)
            SELECT AVG(net) ort, AVG(net * net) kare, AVG((net <= 0.005)::INTEGER) bos FROM n""").df().iloc[0]
    out["sepet_ort"], out["sepet_iade_tam"] = float(b.ort), float(b.bos)
    out["ciro_kat"] = float((b.kare / (p * b.ort ** 2) - 1) / ((1 - p) / p))
    for f in (1, 2, 5, 10):
        n = 2 * (1.96 + 0.8416) ** 2 * p * (1 - p) / (p * f / 100) ** 2
        out[f"fark_{f}"] = {"oturum_kol": float(n), "gun": float(2 * n / out["oturum_gun"]), "ciro_gun": float(2 * n * out["ciro_kat"] / out["oturum_gun"])}
    return out


def gorunen(s: dict, yer: str, gunler=slice(None), listeler=slice(None)) -> float:
    """Emniyet: o gün online satılan adedin yüzde kaçı kategori listesinin ilk `yer` sırasındaki üründendi."""
    x = s["satis_sira"][gunler][:, listeler]
    return float(100 * x[..., YER[yer]].sum() / x[..., 3].sum())


def tiklama_satis(h: dict) -> dict:
    """Yayımlanan kayıtta (ölçüm penceresi) çok tıklanan ile çok satanın uyumu; ürün çizgisine göre 100 tıklamada alım."""
    k = veri.liste_kaydi(BAS, SON)
    k = k[k.listede].copy()
    k["etkin"] = k.gosterim * h["egri"][k.sira.to_numpy() - 1]
    k = k.merge(h["u"][["option_id", "line", "ad"]], on="option_id")
    c = k.groupby("line")[["tiklama", "satin_alma"]].sum()
    satis = k.groupby("option_id").agg(s=("satin_alma", "sum"), n=("gun", "nunique"))
    o = k[k.liste.str.startswith("kategori")].groupby(["liste", "option_id"]).agg(t=("tiklama", "sum"), e=("etkin", "sum"), n=("gun", "nunique")).reset_index()
    o = o[o.n >= 28]
    o["hiz"], o["ilgi"] = o.option_id.map(satis.s / satis.n), o.t / o.e
    uyum = {l: {"n": len(x), "uyum": float(x.hiz.corr(x.ilgi, method="spearman"))} for l, x in o.groupby("liste") if len(x) >= 30}
    ust = o.groupby("liste").apply(lambda x: len(set(x.nlargest(10, "hiz").option_id) & set(x.nlargest(10, "ilgi").option_id)), include_groups=False)
    t = k.groupby("option_id")[["tiklama", "satin_alma"]].sum()
    t = t[t.tiklama >= 1000]
    r = 100 * t.satin_alma / t.tiklama
    return {"yuz_tiklamada_alim": {l: float(100 * v.satin_alma / v.tiklama) for l, v in c.iterrows()}, "genel": float(100 * c.satin_alma.sum() / c.tiklama.sum()),
            "uyum": uyum, "ilk10_ortak": {l: int(ust[l]) for l in uyum},
            "alim_dagilim": {q: float(np.percentile(r, int(q))) for q in ("10", "50", "90")}, "urun": int(len(r))}


def iki_liste(h: dict) -> dict:
    """Öğrenme yılının kaydı: aynı ürün aynı gün hem kategori hem arama listesinde; aynı sırada duruyorsa iki listede eşit mi tıklanıyor?"""
    k = h["kayit"][h["kayit"].listede]
    al = ["gun", "option_id", "sira", "tiklama", "gosterim"]
    m = k[k.liste.str.startswith("kategori")][al].merge(k[k.liste.str.startswith("arama")][al], on=["gun", "option_id"], suffixes=("_k", "_a"))
    e = m[m.sira_k == m.sira_a]
    oran = lambda x, y: float(100 * x[f"tiklama_{y}"].sum() / x[f"gosterim_{y}"].sum())
    # aynı ürün-günler eşit ağırlıkla: gösterim farkı ürün karışımını bozmasın
    yk, ya = e.tiklama_k / e.gosterim_k, e.tiklama_a / e.gosterim_a
    return {"urun_gun": int(len(m)), "ayni_sira": int(len(e)), "kategori": float(100 * yk.mean()), "arama": float(100 * ya.mean()),
            "arama_bolu_kategori": float(ya.mean() / yk.mean()), "farkli_sira_arama_ustte": float(100 * (m.sira_a < m.sira_k).mean())}


SAHNE = "MDL0560-BRD"
SAHNE_KOL = ["lumoda", "tiklama", "duzeltilmis", "fermuar", "carpim", "yer_ayir", "kahin"]


def sahne(h: dict) -> dict:
    """Hikâyenin eteği, ilk 28 gün: iki listedeki yeri ve tıklaması yayımlanan kayıttan; öbür kollardaki yeri akış 0'dan."""
    dn = h["dn"]
    o = int(np.flatnonzero(dn.option_id == SAHNE)[0])
    l0 = int(dn.hz.penceresi[0][o])
    kat, ara = dn.listeler[dn.hz.kat_liste[o]], dn.listeler[dn.hz.arama_liste[o]]
    k = veri.liste_kaydi(veri.tarih(l0 - 28), veri.tarih(l0 + 28))
    k = k[k.listede].copy()
    k["etkin"] = k.gosterim * h["egri"][k.sira.to_numpy() - 1]
    m = h["u"].set_index("option_id")
    gunler = []
    for d in range(l0, l0 + 28):
        r = {"gun": d - l0 + 1, "beden": float(100 * h["dolu"][d, o]), "online_satis": int(dn.hz.satin[d, o])}
        for ad, l in (("kategori", kat), ("arama", ara)):
            x = k[(k.gun == d) & (k.liste == l)]
            y = x[x.option_id == SAHNE]
            r[ad] = {"uzunluk": len(x)} | ({"sira": int(y.sira.iloc[0]), "tiklama": int(y.tiklama.iloc[0]), "gosterim": int(y.gosterim.iloc[0]), "satis": int(y.satin_alma.iloc[0])}
                                          if len(y) else {})
        gunler.append(r)
    ilk = k[(k.liste == kat) & (k.gun >= l0) & (k.gun < l0 + 14)]
    ust = ilk.groupby("option_id").agg(sira=("sira", "median"), tiklama=("tiklama", "sum"), etkin=("etkin", "sum"), gosterim=("gosterim", "sum"), satis=("satin_alma", "sum"), gun=("gun", "nunique"))
    ust["ilgi"] = ust.tiklama / ust.etkin
    ust["ilgi_sirasi"] = ust.ilgi.rank(ascending=False).astype(int)
    ust["online_satis"] = [int(dn.hz.satin[l0:l0 + 14, np.flatnonzero(dn.option_id == x)[0]].sum()) for x in ust.index]     # bütün listelerden
    ust["ad"] = [f"{m.ad[x]} ({m.renk[x]})" for x in ust.index]
    pantolon = str(ust[ust.sira <= 10].tiklama.idxmin())        # tepede duran, en az tıklanan ürün: siyah pantolon
    kollar, liste14 = {}, {}
    for kol in SAHNE_KOL:
        s = yukle(kol, 0)["sira"]
        x = s[:, (s[3] == o) & (s[1] == dn.hz.kat_liste[o]) & (s[0] >= l0) & (s[0] < l0 + 28)]
        yer = dict(zip((x[0] - l0 + 1).tolist(), x[2].tolist()))
        kollar[kol] = [yer.get(g) for g in range(1, 29)]
        if kol in ("lumoda", "duzeltilmis", "fermuar"):         # çıkıştan iki hafta sonraki listenin tepesi
            x = s[:, (s[1] == dn.hz.kat_liste[o]) & (s[0] == l0 + 13)]
            liste14[kol] = [f"{m.ad[i]} ({m.renk[i]})" + (" *" if i == pantolon else "") for i in dn.option_id[x[3][np.argsort(x[2])]]]
    return {"urun": f"{m.ad[SAHNE]} ({m.renk[SAHNE]})", "kategori": kat, "arama": ara, "gunler": gunler, "kol_sira": kollar, "liste14": liste14, "pantolon": ust.loc[pantolon].to_dict(),
            "liste_ilgi_ortalamasi": float(ilk.tiklama.sum() / ilk.etkin.sum()),
            "ilk_iki_hafta": ust.sort_values("sira").head(8).reset_index().to_dict("records") + ust[ust.index == SAHNE].reset_index().to_dict("records")}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    h = kosu.hazirla(denetle=False)
    dn, a = h["dn"], veri.gun(BAS)
    out = {} if os.environ.get("SIRALAMA_DENEME") else {"denetim": dogrula(dn, veri.liste_kaydi(GECMIS_BAS, SON), veri.gun(SON))}
    from perakende_veri.v4.crm.online import bakilma
    gizli = bakilma(np.arange(1, 49)) / bakilma(1)
    out["egri"] = {"ham": ham_egri(h["kayit"]).tolist(), "duzeltilmis": h["egri"].tolist(), "gizli": gizli.tolist(),
                   "sapma_en_cok_yuzde": float(100 * np.abs(h["egri"] / gizli - 1).max())}
    tur = dn.hz.liste_turu
    gun = {ad: slice(veri.gun(x) - a, veri.gun(y) - a + 1) for ad, x, y in YARIYIL}
    yas = yeni_maske(h)
    ham: dict = {}
    for kol in KOLLAR:
        r = {"tpg": [], "g5": [], "g10": [], "g24": [], "bedenli": [], "yeni": [], "gercek": [], "yariyil": {y: [] for y in gun}, "yariyil10": {y: [] for y in gun}, "tur": {"kategori": [], "arama": []},
             "liste": {l: [] for l in dn.listeler if l.startswith(("kategori", "arama"))},
             "liste10": {l: [] for l in dn.listeler if l.startswith("kategori")}, "listebeden": {l: [] for l in dn.listeler if l.startswith("kategori")}, "yas": {f"{x}-{y}": [] for x, y in YAS}}
        for i in range(AKISLAR):
            s = yukle(kol, i)
            r["tpg"].append(tpg(s, "beklenen"))
            r["bedenli"].append(tpg(s, "bedenli"))
            for yer in YER:
                r["g" + yer].append(gorunen(s, yer))
            v = s["agirlik"].sum()
            r["yeni"].append(float(100 * s["tik_option"][(yas >= 0) & (yas < YENI_GUN)].sum() / v))
            r["gercek"].append(float(100 * s["gerceklesen"].sum() / v))
            for y, g in gun.items():
                r["yariyil"][y].append(tpg(s, "beklenen", g))
                r["yariyil10"][y].append(gorunen(s, "10", g))
            for ad, t in (("kategori", 0), ("arama", 3)):
                r["tur"][ad].append(tpg(s, "beklenen", slice(None), np.flatnonzero(tur == t)))
            for l in r["liste"]:
                r["liste"][l].append(tpg(s, "beklenen", slice(None), [dn.listeler.index(l)]))
            for l in r["liste10"]:
                i0 = [dn.listeler.index(l)]
                r["liste10"][l].append(gorunen(s, "10", slice(None), i0))
                r["listebeden"][l].append(tpg(s, "bedenli", slice(None), i0))
            for x, y in YAS:
                r["yas"][f"{x}-{y}"].append(float(s["tik_option"][(yas >= x) & (yas <= y)].sum()))
        r["sira"] = sira_olculeri(h, kol)
        ham[kol] = r
        print(f"{kol:20s} {np.median(r['tpg']):6.2f}  ilk 10'da satış %{np.median(r['g10']):.1f}  bedenli {np.median(r['bedenli']):6.2f}  yeni {np.median(r['yeni']):.2f}", flush=True)
    L, K = ham[TABAN], ham["kahin"]
    out["kol"] = {}
    for kol, r in ham.items():
        out["kol"][kol] = {
            "tpg": ozet(r["tpg"]), "gercek": ozet(r["gercek"]), "fark": goreli(r["tpg"], L["tpg"]), "bedenli": ozet(r["bedenli"]),
            "bedenli_fark": goreli(r["bedenli"], L["bedenli"]), "bedensiz": ozet(np.array(r["tpg"]) - np.array(r["bedenli"])),
            "gorunen": {yer: ozet(r["g" + yer]) for yer in YER},
            "yeni": ozet(r["yeni"]), "yeni_fark": goreli(r["yeni"], L["yeni"]),
            "oteki": ozet(np.array(r["tpg"]) - r["yeni"]), "oteki_fark": goreli(np.array(r["tpg"]) - r["yeni"], np.array(L["tpg"]) - L["yeni"]),
            "tavan_payi": ozet(100 * (np.array(r["tpg"]) - L["tpg"]) / (np.array(K["tpg"]) - L["tpg"])),
            "yariyil": {y: goreli(v, L["yariyil"][y]) for y, v in r["yariyil"].items()},
            "yariyil10": {y: ozet(v) for y, v in r["yariyil10"].items()},
            "tur": {t: goreli(v, L["tur"][t]) for t, v in r["tur"].items()},
            "liste": {l: {"tpg": ozet(v), "fark": goreli(v, L["liste"][l])} | (
                {"ilk10": ozet(r["liste10"][l]), "bedenli": ozet(r["listebeden"][l])} if l in r["liste10"] else {}) for l, v in r["liste"].items()},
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
    out["tiklama_satis"] = tiklama_satis(h)
    out["sahne"] = sahne(h)
    out["iki_liste"] = iki_liste(h)
    out["liste_turleri"] = liste_turleri(h)
    out["sira_payi"] = {str(n): float(100 * h["kayit"][h["kayit"].liste.str.startswith("kategori") & (h["kayit"].sira <= n)].tiklama.sum()
                                      / h["kayit"][h["kayit"].liste.str.startswith("kategori")].tiklama.sum()) for n in (5, 10, 24)}
    (CIKTI / "analiz.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

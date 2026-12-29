"""Bütün ölçümler → `cikti/analiz.json` (spec §4).

    .venv/Scripts/python -m ltv.analiz
"""

from __future__ import annotations

import json
import time
from datetime import date, timedelta

import numpy as np
import pandas as pd
from scipy.stats import norm, spearmanr

from . import hakem, pareto, veri, yontemler
from .sabitler import BEDELLER, BEKLE, CEYREKLER, CIKTI, HEDIYELER, IKI_YIL, OGRENME, OLCUM, SEGMENTLER, TOHUM, UFUK

MN = 1e6
KOSUL = [(s, i) for s in SEGMENTLER for i in (False, True)]


def ad(s, i) -> str:
    return f"{s}|{'indirimli' if i else 'tam'}"


def ozet(d: pd.DataFrame) -> dict:
    return {"n": len(d), "sepet": d.tutar.mean(), "sepet_katki": d.katki.mean(), "kalan": d.kalan.mean(), "ortanca": d.kalan.median(),
            "gelmedi": d.gelmedi.mean(), "ziyaret": d.kalan_ziyaret.mean()}


def liste(y: np.ndarray, s: np.ndarray, gelmedi: np.ndarray) -> dict:
    return {"n": int(s.sum()), "toplam_mtl": y[s].sum() / MN, "kisi": y[s].mean(), "pay": y[s].sum() / y.sum(), "gelmedi": gelmedi[s].mean()}


def deger(con) -> dict:
    """2023'te gelenler: ilk sepet, 12 ay, 24 ay; dağılım; çeyrek çeyrek akış."""
    d = veri.tablo(con, IKI_YIL)
    i = veri.tablo(con, IKI_YIL, ufuk=729)
    assert (d.mno == i.mno).all()
    y1, y2 = d.katki + d.kalan, d.katki + i.kalan
    sirali = np.sort(y2.to_numpy())[::-1]
    pay = {str(p): sirali[:int(p / 100 * len(sirali))].sum() / sirali.sum() for p in (1, 10, 20, 50)}
    c = con.execute(f"""SELECT g // 73 AS q, SUM(katki) AS k, COUNT(DISTINCT mno) FILTER (NOT iade) AS n FROM hareket JOIN yeni USING (mno)
        WHERE t0 BETWEEN DATE '{IKI_YIL[0]}' AND DATE '{IKI_YIL[1]}' AND g BETWEEN 1 AND 729 GROUP BY 1 ORDER BY 1""").df()
    iade = con.execute(f"""SELECT SUM(tutar) FILTER (NOT iade) AS brut, -SUM(tutar) FILTER (iade) AS iade FROM hareket JOIN yeni USING (mno)
        WHERE t0 BETWEEN DATE '{IKI_YIL[0]}' AND DATE '{IKI_YIL[1]}' AND g <= 729""").fetchone()
    # sahne ve örnek için aynı değere giden iki yol yok; yüzdelikler yeter
    return {"n": len(d), "sepet_ciro": d.tutar.mean(), "sepet": d.katki.mean(), "yil1": y1.mean(), "yil2": y2.mean(), "ciro24": (d.tutar + i.kalan_ciro).mean(),
            "brut24": iade[0] / len(d), "iade24": iade[1] / len(d), "ortanca24": y2.median(), "yuzdelik": {str(p): float(np.percentile(y2, p)) for p in (10, 25, 50, 75, 90, 99)},
            "ortalamanin_altinda": (y2 < y2.mean()).mean(), "pay": pay, "gelmedi12": d.gelmedi.mean(), "gelmedi24": i.gelmedi.mean(),
            "dilim": [{"q": int(r.q), "katki": r.k / len(d), "gelen": r.n / len(d)} for r in c.itertuples()]}


def yanilgi(d: pd.DataFrame) -> dict:
    """Sinyalin sıra korelasyonu: ilk sepet hedefin içindeyken / dışındayken."""
    tam = d.katki + d.kalan
    return {k: {"icinde": spearmanr(d[k], tam)[0], "disinda": spearmanr(d[k], d.kalan)[0]} for k in ("tutar", "katki", "parca", "pahali")}


def haftalik(f: np.ndarray, hafta: pd.Series) -> float:
    """Toplam farkın %95 yarı aralığı (milyon TL): haftalar bağımsız kümeler, haftanın kişi sayısı sabit."""
    e = f - f.mean()
    h = pd.Series(e).groupby(hafta.to_numpy()).sum()
    return 1.96 * np.sqrt((h ** 2).sum() * len(h) / (len(h) - 1)) / MN


def iadesiz(con, d: pd.DataFrame, s: dict) -> dict:
    """Duyarlılık: ilk sepetin iadesi kalan değerden çıkarılınca (iade satırı ilk gün alınan satıra bağlıysa eksisi sayılmaz)."""
    k = con.execute(f"""SELECT f.mno, SUM(s.tutar - s.adet * u.alis_fiyati)::DOUBLE AS iade0 FROM fis_satir s JOIN f ON f.fid = CAST(substr(s.fis_id, 2) AS INTEGER) AND f.iade
        JOIN yeni y USING (mno) JOIN urun u USING (urun_id) JOIN fis_satir o ON o.fis_satir_id = s.orijinal_fis_satir_id
        JOIN f g ON g.fid = CAST(substr(o.fis_id, 2) AS INTEGER) AND g.t = y.t0 WHERE date_diff('day', y.t0, f.t) <= {UFUK} GROUP BY 1""").df()
    i = d[["mno"]].merge(k, how="left", on="mno").iade0.fillna(0).to_numpy()
    y = d.kalan.to_numpy() - i
    dolu, tek = ((d.parca >= 5) & (d.segment != "premium")).to_numpy(), ((d.parca == 1) & (d.segment == "premium") & ~d.indirimli).to_numpy()
    return {"iade_kisi": i.mean(), "liste": {m: y[s[m]].sum() / MN for m in ("sepet", "pahali", "tablo")}, "dolu": y[dolu].mean(), "tek": y[tek].mean(),
            "korelasyon": {m: spearmanr(d[m], y)[0] for m in ("tutar", "parca")}}


def listeler(con, d: pd.DataFrame, ogr: pd.DataFrame) -> tuple[dict, dict]:
    p = yontemler.puanlar(ogr, d)
    y, g = d.kalan.to_numpy(), d.gelmedi.to_numpy()
    h, ho = hakem.ekle(con, d), hakem.ekle(con, ogr)
    p["gizli"] = yontemler.agac(ho, h, [*veri.SEPET, *hakem.GIZLI])
    p["bilen"] = y
    s = {k: yontemler.sec(v, d.hafta) for k, v in p.items()}
    out = {"hepsi": {"n": len(d), "toplam_mtl": y.sum() / MN, "kisi": y.mean(), "gelmedi": g.mean()}, "secilen": {k: liste(y, v, g) for k, v in s.items()},
           "korelasyon": {k: spearmanr(v, y)[0] for k, v in p.items()}}
    fark = lambda a, b: y * (s[a].astype(float) - s[b])
    out["fark"] = {}
    for a, b in (("tablo", "sepet"), ("pahali", "sepet"), ("tablo", "pahali"), ("agac", "tablo"), ("gizli", "agac"), ("tablo", "premium")):
        f = fark(a, b)
        out["fark"][f"{a} − {b}"] = {"mtl": f.sum() / MN, "yari_aralik": haftalik(f, d.hafta), "yuzde": 100 * f.sum() / y[s[b]].sum(),
                                    "ortak": (s[a] & s[b]).sum() / s[a].sum()}
    ay = d.t0.dt.month
    out["ay"] = {str(m): {k: y[s[k] & (ay == m)].sum() / MN for k in ("sepet", "pahali", "tablo", "agac")} for m in sorted(ay.unique())}
    out["listede_kim"] = {k: {"premium": (d.segment[s[k]] == "premium").mean(), "indirimli": d.indirimli[s[k]].mean(), "parca": d.parca[s[k]].mean(), "sepet": d.tutar[s[k]].mean()} for k in ("sepet", "pahali", "tablo")}
    out["iadesiz"] = iadesiz(con, d, s)
    return out, s


def ceyrekler(con) -> dict:
    out = {}
    for k, (a, b) in CEYREKLER.items():
        son = date.fromisoformat(a) - timedelta(days=UFUK + 1)         # sonucu a'dan önce kapanmış gelenler
        ogr, d = veri.tablo(con, ("2023-01-01", str(son))), veri.tablo(con, (a, b))
        p, y = yontemler.puanlar(ogr, d), d.kalan.to_numpy()
        out[k] = {"n": len(d), "ogrenme": len(ogr), "kisi": y.mean(), **{m: y[yontemler.sec(p[m], d.hafta)].sum() / MN for m in ("sepet", "pahali", "tablo", "agac")}}
    return out


def hucreler(con, d: pd.DataFrame, ogr: pd.DataFrame) -> dict:
    out = {"olcum": {ad(s, i): ozet(d[(d.segment == s) & (d.indirimli == i)]) for s, i in KOSUL},
           "ogrenme": {ad(s, i): ozet(ogr[(ogr.segment == s) & (ogr.indirimli == i)]) for s, i in KOSUL}}
    out["parca"] = {str(k): ozet(d[d.parca.clip(upper=5) == k]) for k in range(1, 6)}
    out["premium_tam_parca"] = {str(k): ozet(d[(d.segment == "premium") & ~d.indirimli & (d.parca.clip(upper=3) == k)]) for k in (1, 2, 3)}
    out["kanal"] = {("online" if k else "magaza"): ozet(d[d.online == k]) for k in (0, 1)}
    out["sahne"] = {"dolu": ozet(d[(d.parca >= 5) & (d.segment != "premium")]), "tek": ozet(d[(d.parca == 1) & (d.segment == "premium") & ~d.indirimli])}
    h = hakem.ekle(con, d)
    out["tip"] = {ad(s, i): h[(h.segment == s) & (h.indirimli == i)].arketip.value_counts(normalize=True).to_dict() for s, i in KOSUL}
    out["tip_deger"] = {k: ozet(v) for k, v in h.groupby("arketip")}
    # indirimle gelen − tam fiyatla gelen; ham ve gizli tip sabitken (indirimlilerin tip dağılımıyla)
    out["indirim_farki"] = {}
    for s in SEGMENTLER:
        x = h[h.segment == s]
        m = x.pivot_table(index="arketip", columns="indirimli", values="kalan", aggfunc=["mean", "size"]).dropna()
        w = m["size"][True] / m["size"][True].sum()
        out["indirim_farki"][s] = {"ham": x[x.indirimli].kalan.mean() - x[~x.indirimli].kalan.mean(), "tip_sabit": float((w * (m["mean"][True] - m["mean"][False])).sum()),
                                   "tip_sabit_tam": float((m["size"][False] / m["size"][False].sum() * (m["mean"][True] - m["mean"][False])).sum()),
                                   "tam": x[~x.indirimli].kalan.mean()}
    return out


def bekleme(con) -> dict:
    out, ilk = {}, None
    for n in BEKLE:
        ogr, d = veri.tablo(con, OGRENME, n), veri.tablo(con, OLCUM, n)
        y, g = d.kalan.to_numpy(), d.gelmedi.to_numpy()
        p = yontemler.puanlar(ogr, d, n) | {"bilen": y}
        if n == 0:
            ilk = y * yontemler.sec(p["tablo"], d.hafta)
        r = {"kisi": y.mean(), "gecen_pay": 1 - y.sum() / (d.katki_n.sum() + y.sum()), "toplam_mtl": y.sum() / MN, "kol": {k: liste(y, yontemler.sec(v, d.hafta), g) for k, v in p.items()},
             "korelasyon": {k: spearmanr(v, y)[0] for k, v in p.items()}}
        if n:
            gel = d.ziyaret_n > 0
            r["fark"] = {m: haftalik(y * yontemler.sec(p[m], d.hafta) - ilk, d.hafta) for m in ("tablo_geldi", "agac")}
            r |= {"geldi_pay": gel.mean(), "geldi": ozet(d[gel]), "gelmeyen": ozet(d[~gel]),
                  "hucre": {f"{ad(s, i)}|{'geldi' if k else 'gelmedi'}": ozet(d[(d.segment == s) & (d.indirimli == i) & (gel == k)]) for s, i in KOSUL for k in (True, False)}}
        out[str(n)] = r
    return out


def demo(con) -> list[dict]:
    """İlk sepet × kanal × 90. gün durumu. Ölçüm döneminde gelenler."""
    a, b = veri.tablo(con, OLCUM, 0), veri.tablo(con, OLCUM, 90)
    assert (a.mno == b.mno).all()
    out = []
    for s, i in KOSUL:
        for o in (0, 1):
            m = (a.segment == s) & (a.indirimli == i) & (a.online == o)
            for durum, x, k in (("yeni", a, m), ("geldi", b, m & (b.ziyaret_n > 0)), ("gelmedi", b, m & (b.ziyaret_n == 0))):
                v = x[k]
                out.append({"sepet": ad(s, i), "kanal": "online" if o else "magaza", "durum": durum, "n": len(v), "pay": len(v) / len(a), "kalan": v.kalan.mean(), "ortanca": v.kalan.median(),
                            "gelmedi": v.gelmedi.mean(), "ust": (v.kalan > (a if durum == "yeni" else b).kalan.quantile(0.8)).mean()})
    return out


def ikinci_yil(con) -> dict:
    """2023'ün ilk yarısında gelenler: ilk 365 gün bilinir (0.–364.), 365.–729. gün sorulur."""
    d = veri.tablo(con, OGRENME, UFUK, 729)
    y, k1 = d.kalan.to_numpy(), d.katki_n.to_numpy()
    ay = pareto.AY
    x, son, sure = d.ziyaret_n.to_numpy(float), d.son_n.to_numpy(float) / ay, np.full(len(d), 365 / ay)
    par = pareto.ogren(x, son, sure)
    ziyaret = pareto.ziyaret_beklentisi(par, x, son, sure, 365 / ay)
    zincir = k1.sum() / (x + 1).sum()                                     # ziyaret başına katkı, zincir
    kisi = (k1 + 3 * zincir) / (x + 1 + 3)                                # az ziyaretlinin ortalaması zincire yaslanır
    yil = con.execute("""WITH a AS (SELECT mno, year(t) AS y, COUNT(DISTINCT t) AS z FROM f WHERE NOT iade GROUP BY 1, 2)
        SELECT a.y, COUNT(*) AS n, AVG((b.mno IS NOT NULL)::INTEGER) AS tutma FROM a LEFT JOIN a b ON b.mno = a.mno AND b.y = a.y + 1 WHERE a.y IN (2023, 2024) GROUP BY 1 ORDER BY 1""").df()
    k = con.execute("""SELECT SUM(s.tutar - s.adet * u.alis_fiyati)::DOUBLE / (SELECT COUNT(DISTINCT mno) FROM f WHERE NOT iade AND year(t) = 2024)
        FROM fis_satir s JOIN fis USING (fis_id) JOIN urun u USING (urun_id) WHERE musteri_id IS NOT NULL AND year(CAST(tarih AS DATE)) = 2024""").fetchone()[0]
    # sınamada kullanılan elde tutma payı: karar gününden (2024 ortası) önce kapanan iki yarı: ilk yarı 2023'te gelen herkesten sonraki 365 günde dönenler
    tut = con.execute("""WITH a AS (SELECT DISTINCT mno FROM f WHERE NOT iade AND t BETWEEN DATE '2023-01-01' AND DATE '2023-06-30')
        SELECT AVG((mno IN (SELECT mno FROM f WHERE NOT iade AND t BETWEEN DATE '2023-07-01' AND DATE '2024-06-29'))::INTEGER) FROM a""").fetchone()[0]
    sonra = k1 - d.katki.to_numpy()                                       # ilk yıl, ilk sepetsiz
    # oran_sepetsiz yarışın kolu değildir: `oran`ın neden şişirdiğini göstermek için ilk koşudan sonra eklendi (spec §9)
    tahmin = {"aynen": k1, "oran": k1 * tut, "klasik": ziyaret * kisi, "oran_sepetsiz": sonra * tut}
    onda = len(y) // 10
    out = {"n": len(d), "yil1": k1.mean(), "yil2": y.mean(), "ziyaret1": (x + 1).mean(), "ziyaret2": d.kalan_ziyaret.mean(), "geldi2": 1 - d.gelmedi.mean(), "par": np.exp(par).tolist(),
           "ziyaret_beklenti": ziyaret.mean(), "elde_tutma": tut, "yil1_sepetsiz": sonra.mean(),
           "tahmin": {m: {"kisi": v.mean(), "sapma": 100 * (v.sum() / y.sum() - 1), "korelasyon": spearmanr(v, y)[0], "onda_pay": y[np.argsort(-v, kind="stable")[:onda]].sum() / y.sum()} for m, v in (tahmin | {"bilen": y}).items()}}
    q = pd.qcut(k1, 10, labels=False)
    out["onluk"] = [{"q": int(j) + 1, "yil1": k1[q == j].mean(), "yil1_sepetsiz": sonra[q == j].mean(), "yil2": y[q == j].mean(), "klasik": tahmin["klasik"][q == j].mean()} for j in range(10)]
    t24 = yil.set_index("y").tutma
    # yeni gelen gerçekten daha mı çok kaybediliyor: aynı iki tanım, yeni ve eski ayrı
    p = con.execute("""WITH a AS (SELECT DISTINCT mno FROM f WHERE NOT iade AND t BETWEEN DATE '2023-01-01' AND DATE '2023-06-30'),
        b AS (SELECT DISTINCT mno FROM f WHERE NOT iade AND t BETWEEN DATE '2023-07-01' AND DATE '2024-06-29'), c AS (SELECT DISTINCT mno FROM f WHERE NOT iade AND year(t) = 2023),
        e AS (SELECT DISTINCT mno FROM f WHERE NOT iade AND year(t) = 2024),
            i AS (SELECT CAST(substr(musteri_id, 2) AS INTEGER) AS mno, CAST(kayit_tarihi AS DATE) AS ilk FROM musteri)
        SELECT AVG((b.mno IS NOT NULL)::INTEGER) FILTER (h AND ilk >= DATE '2023-01-01'), AVG((b.mno IS NOT NULL)::INTEGER) FILTER (h AND ilk < DATE '2023-01-01'),
            AVG((e.mno IS NOT NULL)::INTEGER) FILTER (ilk >= DATE '2023-01-01'), AVG((e.mno IS NOT NULL)::INTEGER) FILTER (ilk < DATE '2023-01-01')
        FROM (SELECT c.mno, a.mno IS NOT NULL AS h FROM c LEFT JOIN a USING (mno)) x JOIN i USING (mno) LEFT JOIN b ON b.mno = x.mno LEFT JOIN e ON e.mno = x.mno""").fetchone()
    out["takvim"] = {"pay": t24[2023], "oran": k1.mean() * t24[2023], "sepetsiz": sonra.mean() * t24[2023]}     # aynı çarpım, öteki elde tutma tanımıyla
    out["yeni_eski"] = dict(zip(("tutma_yeni", "tutma_eski", "takvim_yeni", "takvim_eski"), p))
    out["formul"] = {"yillik_katki": k, "tutma23": t24[2023], "kayip23": 1 - t24[2023], "deger": k / (1 - t24[2023]), "yil": 1 / (1 - t24[2023])}
    # kıdem arttıkça kalan pay: ısınmanın ikinci yarısında kaydolanlar, takvim yılıyla
    e = con.execute("""WITH m AS (SELECT CAST(substr(musteri_id, 2) AS INTEGER) AS mno FROM musteri WHERE CAST(kayit_tarihi AS DATE) BETWEEN DATE '2022-07-04' AND DATE '2022-12-31'),
        a AS (SELECT mno, MAX((year(t) = 2023)::INTEGER) AS a, MAX((year(t) = 2024)::INTEGER) AS b, MAX((year(t) = 2025)::INTEGER) AS c FROM f JOIN m USING (mno) WHERE NOT iade GROUP BY 1)
        SELECT SUM(a), SUM(a * b), SUM(b), SUM(b * c) FROM a""").fetchone()
    # formülün parası kaç yılda gelir: verinin ilk ayında gelenler, tam üç yıla en yakın pencere
    u = con.execute("""SELECT COUNT(DISTINCT mno), SUM(katki), SUM(katki) FILTER (g < 730), SUM(katki) FILTER (g < 365) FROM hareket JOIN yeni USING (mno)
        WHERE t0 BETWEEN DATE '2023-01-01' AND DATE '2023-01-31' AND g < 1065""").fetchone()
    out["uc_yil"] = {"n": int(u[0]), "gun": 1065, "toplam": u[1] / u[0], "yil2": u[2] / u[0], "yil1": u[3] / u[0]}
    out["kidem"] = {"n": int(e[0]), "ikinci": e[1] / e[0], "ucuncu": e[3] / e[2]}
    return out


def bedel(con, d: pd.DataFrame, ogr: pd.DataFrame) -> dict:
    """Müşteri başına c TL ödenirse (ilk sepet dahil 365 günlük katkı − c). Tek bedel: ortalama c'yi geçiyorsa herkese; sepete göre: hücresi geçiyorsa."""
    tam, tam_o = (d.katki + d.kalan).to_numpy(), ogr.assign(kalan=ogr.katki + ogr.kalan)
    v, ort = yontemler.hucre_degeri(tam_o, d), tam_o.kalan.mean()
    out = {"ortalama_ogrenme": ort, "ortalama": tam.mean(), "hucre": {ad(s, i): {"ogrenme": tam_o[(tam_o.segment == s) & (tam_o.indirimli == i)].kalan.mean(),
           "olcum": tam[(d.segment == s) & (d.indirimli == i)].mean()} for s, i in KOSUL},
           "bedel": {str(c): {"tek": (tam - c).sum() / MN if ort > c else 0.0, "sepete": (tam - c)[v > c].sum() / MN, "alinan": (v > c).mean()} for c in BEDELLER}}
    a, b = IKI_YIL
    h = con.execute(f"""SELECT segment, COALESCE(indirim_payi, 0) > 0.05 AS i, g // 30 AS ay, SUM(h.katki) AS k FROM hareket h JOIN yeni USING (mno) JOIN ilk USING (mno)
        WHERE t0 BETWEEN DATE '{a}' AND DATE '{b}' AND g < 720 GROUP BY ALL""").df()
    n = con.execute(f"SELECT segment, COALESCE(indirim_payi, 0) > 0.05 AS i, COUNT(*) AS n FROM ilk JOIN yeni USING (mno) WHERE t0 BETWEEN DATE '{a}' AND DATE '{b}' GROUP BY ALL").df()
    out["birikim"] = {}
    for s, i in KOSUL:
        x = h[(h.segment == s) & (h.i == i)].set_index("ay").k.sort_index().cumsum() / n[(n.segment == s) & (n.i == i)].n.iloc[0]
        out["birikim"][ad(s, i)] = {"ay": {str(m): float(x[m - 1]) for m in (1, 3, 6, 12, 18, 24)}, "geri": {str(c): (int(x.index[x >= c][0]) + 1 if (x >= c).any() else None) for c in BEDELLER}}
    x = h.groupby("ay").k.sum().sort_index().cumsum() / n.n.sum()
    out["birikim"]["hepsi"] = {"ay": {str(m): float(x[m - 1]) for m in (1, 3, 6, 12, 18, 24)}, "geri": {str(c): (int(x.index[x >= c][0]) + 1 if (x >= c).any() else None) for c in BEDELLER}}
    return out


def deney(d: pd.DataFrame, s: np.ndarray) -> dict:
    """Kura: listedekilerin bir kısmına hediye, bir kısmına yok. %80 güç, %5 yanılma. Eşit iki grup."""
    y = d.kalan.to_numpy()[s]
    z = (norm.ppf(0.975) + norm.ppf(0.8)) ** 2
    hafta = s.sum() / (d.t0.nunique() / 7)                                # ilk ve son hafta yarım olabilir
    grup = lambda f: 2 * z * y.var() / f ** 2
    return {"ortalama": y.mean(), "sapma": y.std(), "hafta": hafta, "gun_sayisi": int(d.t0.nunique()),
            "etki": {str(p): {"tl": y.mean() * p / 100, "grup": grup(y.mean() * p / 100), "hafta": 2 * grup(y.mean() * p / 100) / hafta} for p in (2, 5, 10, 20)},
            "hediye": {str(g): {"gereken_yuzde": 100 * g / y.mean(), "herkese": 100 * g / d.kalan.mean(), "grup": grup(g), "hafta": 2 * grup(g) / hafta} for g in HEDIYELER}}


def yuvarla(x):
    """Paralel toplamanın son haneleri koşudan koşuya oynar; dosya aynı kalsın."""
    if isinstance(x, dict):
        return {k: yuvarla(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [yuvarla(v) for v in x]
    return float(f"{x:.9g}") if isinstance(x, (float, np.floating)) else x


def main() -> None:
    t0 = time.time()
    de = lambda s: print(f"{time.time() - t0:6.0f} sn  {s}", flush=True)
    con = veri.baglan()
    hakem.bagla(con)
    A = {"hakem": hakem.dogrula(con)}
    de("hakem birebir")
    ogr, d = veri.tablo(con, OGRENME), veri.tablo(con, OLCUM)
    A["pencere"] = {"ogrenme": len(ogr), "olcum": len(d), "hafta": d.t0.nunique() / 7, "ogrenme_kisi": ogr.kalan.mean()}
    A["deger"] = deger(con); de("değer")
    A["yanilgi"] = yanilgi(d)
    A["liste"], s = listeler(con, d, ogr); de("listeler")
    A["ceyrek"] = ceyrekler(con); de("çeyrekler")
    A["hukum"] = bool(all(v["tablo"] > v["sepet"] for v in A["ceyrek"].values()) and all(v["tablo"] > v["sepet"] for v in A["liste"]["ay"].values()))
    A["hucre"] = hucreler(con, d, ogr); de("hücreler")
    A["bekleme"] = bekleme(con); de("bekleme")
    A["ikinci_yil"] = ikinci_yil(con); de("ikinci yıl")
    A["bedel"] = bedel(con, d, ogr)
    A["deney"] = deney(d, s["tablo"])
    A["gorunurluk"] = hakem.gorunurluk(con, OLCUM); de("görünürlük")
    A["demo"] = demo(con); de("demo")
    CIKTI.mkdir(exist_ok=True)
    (CIKTI / "analiz.json").write_text(json.dumps(yuvarla(A), ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()

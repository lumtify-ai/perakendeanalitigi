"""Bütün ölçüler → cikti/analiz.json. Koşular önbellekte olmalı (`oyun kos`); eksikse koşar.

    python -m tedarikci_performans.analiz
"""

import json

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from perakende_veri.v4.sabitler import UZMANLIK_MALIYET_CARPANI

from tedarikci_performans import kapasite, oyun, secim, veri
from tedarikci_performans import sabitler as sb
from tedarikci_performans import simulasyon as sim
from tedarikci_performans.karne import ham_fiyat, kopru, puan

ILK_K = (5, 10, 20, 40)


def _uyum(a, b) -> float:
    return float(spearmanr(a, b, nan_policy="omit")[0])


def karne_bolumu(con, b: secim.Bilgi, w) -> dict:
    t = veri.teslimler(con)
    g = w.gizli_tedarikci.set_index("tedarikci_id")
    k = b.karne.copy()
    k["ad"] = b.ted["ad"].to_numpy()
    k["mense"] = b.ted["mense"].to_numpy()
    k["puan"] = puan(b.karne, b.modeller, b.ted)
    sirali = t.assign(oran=t["hatali"] / t["adet"])
    uzak, bek = (b.ted["mense"] == "Uzak Doğu").to_numpy(), g["gecikme_beklenen_gun"].reindex(b.ted["tedarikci_id"]).to_numpy()
    ogrenme = {}
    for n in ILK_K:
        e = sirali.groupby("tedarikci_id").head(n).groupby("tedarikci_id")[["oran", "sapma"]].mean().reindex(b.ted["tedarikci_id"])
        ogrenme[n] = {"sapma_uzak": _uyum(e["sapma"].to_numpy()[uzak], bek[uzak]), "hatali": _uyum(e["oran"], g["hatali_orani"]), "sapma": _uyum(e["sapma"], g["gecikme_beklenen_gun"]),
                      "yeten": int((t.groupby("tedarikci_id").size() >= n).sum())}
    menseler = t.merge(b.ted[["tedarikci_id", "mense"]], on="tedarikci_id")
    ilk = menseler[menseler["tip"] == "ilk"].groupby("mense")
    yalniz_mense = b.ted["mense"].map(menseler.groupby("mense")["sapma"].mean()).to_numpy()
    tasma = t["hatali"] > t["numune"]
    ornek = t[tasma].assign(o=lambda d: d["hatali"] / d["numune"]).sort_values("adet").iloc[-1]
    return {
        "teslim": len(t), "adet": int(t["adet"].sum()), "hatali": int(t["hatali"].sum()), "hatali_orani": float(t["hatali"].sum() / t["adet"].sum()),
        "tasan_pay": float(tasma.mean()),
        "tasan_ornek": {a: int(ornek[a]) for a in ("adet", "numune", "hatali")},
        "uyum": {"hatali": _uyum(k["hatali_orani"], g["hatali_orani"]), "yanlis": _uyum(k["yanlis_oran"], g["hatali_orani"]),
                 "sapma": _uyum(k["sapma"], g["gecikme_beklenen_gun"]), "yalniz_mense": _uyum(yalniz_mense, bek),
                 "sapma_uzak": _uyum(k["sapma"].to_numpy()[uzak], bek[uzak])},
        "ogrenme": ogrenme,
        "mense": {m: {"teslim": len(d), "sapma": float(d["sapma"].mean()), "en_cok": int(d["sapma"].max()), "hatali": float(d["hatali"].sum() / d["adet"].sum())}
                  for m, d in menseler.groupby("mense")},
        "ilk_siparis": {m: {"n": len(d), "lansmani_gecen": float((d["sapma"] > sb.TESLIM_PAYI).mean())} for m, d in ilk},
        "satirlar": k.reset_index().to_dict("records"),
    }


def fiyat_bolumu(b: secim.Bilgi, w) -> dict:
    g, m = w.gizli_tedarikci, b.modeller
    ham = ham_fiyat(m, b.ted)
    gercek = g["maliyet_carpani"].to_numpy()
    ad = b.ted["ad"].to_numpy()
    altlar = sorted(m["alt"].unique())
    c = b.fiyat.carpan(altlar)
    n = m.groupby(["alt", "tedarikci_id"]).size().unstack(fill_value=0).reindex(index=altlar, columns=b.ted["tedarikci_id"], fill_value=0)
    kategori = {a: [{"ad": ad[s], "model": int(n.iloc[i, s]), "carpan": float(c[i, s])} for s in np.argsort(c[i]) if n.iloc[i, s] > 0]
                for i, a in enumerate(altlar)}
    return {
        "model": len(m), "gurultu": b.fiyat.gurultu, "uzmanlik": b.fiyat.uzmanlik_indirimi, "uzmanlik_gercek": UZMANLIK_MALIYET_CARPANI,
        "uyum": {"ham": _uyum(ham, gercek), "adil": _uyum(b.fiyat.endeks, gercek)},
        "kopru": [[ad[list(b.ted["tedarikci_id"]).index(t)] for t in k] for k in kopru(m)],
        "tek_tedarikcili": [a for a in altlar if (n.loc[a] >= sb.EN_AZ_MODEL).sum() == 1],
        "satirlar": [{"ad": ad[s], "mense": b.ted["mense"][s], "ham": float(ham[s]), "adil": float(b.fiyat.endeks[s]), "hata": float(b.fiyat.hata[s]),
                      "model": int(b.fiyat.model_sayisi[s]), "gercek": float(gercek[s] / gercek.mean()),
                      "ana_kategori": n.columns.size and n.iloc[:, s].idxmax(), "taban": float(m.loc[m["tedarikci_id"] == b.ted["tedarikci_id"][s], "alis"].mean())}
                     for s in range(len(ad))],
        "kategori": kategori,
    }


def hiz_bolumu(con, b: secim.Bilgi) -> dict:
    r = b.rpt.assign(alis_rpt=lambda d: d["rpt"] * d["alis"], ilk_tutar=lambda d: d["ilk"] * d["alis"])
    r["kazanc"] = r["ek_adet"] * r["ek_fiyat"] - r["alis_rpt"]
    hucre = [{"mense": m, "dalga": int(d), "option": len(x), "rptli": int((x["rpt"] > 0).sum()), "rpt_adet": int(x["rpt"].sum()), "ek_adet": float(x["ek_adet"].sum()),
              "rpt_alis": float(x["alis_rpt"].sum()), "kazanc": float(x["kazanc"].sum()), "ilk_tutar": float(x["ilk_tutar"].sum()),
              "oran": float(x["kazanc"].sum() / x["ilk_tutar"].sum())} for (m, d), x in r.groupby(["mense", "dalga"])]
    veri.temiz_satis(con)
    gec = con.execute(f"""
        WITH o AS (SELECT option_id::VARCHAR option_id, any_value(lansman_tarihi)::DATE l, any_value(tedarikci_id)::VARCHAR t FROM urun
                   WHERE sezon_kodu::VARCHAR IN ({veri._kapanan_sezonlar(sb.KARAR_TARIHI)}) GROUP BY 1),
        p AS (SELECT option_id::VARCHAR option_id, any_value(gerceklesen_teslim)::DATE g, SUM(adet) adet FROM siparis WHERE tip::VARCHAR = 'ilk' GROUP BY 1),
        s AS (SELECT u.option_id::VARCHAR option_id, SUM(CASE WHEN x.tarih < o.l + 28 THEN x.adet ELSE 0 END) a28, SUM(x.adet) a
              FROM temiz_satis x JOIN urun u USING (urun_id) JOIN o ON o.option_id = u.option_id::VARCHAR GROUP BY 1)
        SELECT date_diff('day', o.l, p.g) gec, s.a28 / p.adet p28, s.a / p.adet hepsi
        FROM o JOIN p USING (option_id) JOIN s USING (option_id) JOIN tedarikci t ON t.tedarikci_id::VARCHAR = o.t WHERE t.mense::VARCHAR = 'Uzak Doğu'""").df()
    ozet = {ad: {"n": len(x), "p28": float(x["p28"].median()), "hepsi": float(x["hepsi"].median())}
            for ad, x in (("zamaninda", gec[gec["gec"] <= 0]), ("gec", gec[gec["gec"] > 0]))}
    return {"sezon": sorted(r["sezon"].unique()), "hucre": hucre, "gec_gelen": ozet, "gun_basina": veri.indirimin_bedeli(con),
            "rpt_hafta": {m: (int(x.min()), int(x.max())) for m, x in b.ted.groupby("mense")["rpt_hafta"]}}


class Olcu:
    def __init__(self, w):
        op = w.optionlar
        self.w, self.karar = w, sim.karar_optionlari(w)
        self.sezon, self.alt = op["sezon_kodu"].to_numpy(), op["alt_kategori"].to_numpy()
        self.olcum = self.karar & np.isin(self.sezon, sb.OLCUM_SEZONLARI)
        self.mense = w.tedarikciler["mense"].to_numpy()

    def topla(self, d: pd.DataFrame, i: np.ndarray) -> dict:
        x, a = d[i], d["alis"][i]
        return {"ciro": float(x["ciro"].sum()), "alim": float((x["alinan"] * a).sum()), "net": float((x["ciro"] - x["alinan"] * a).sum()),
                "hatali_tl": float((x["hatali"] * a).sum()), "alinan": int(x["alinan"].sum()), "rpt": int(x["alinan_rpt"].sum()),
                "rpt_tl": float((x["alinan_rpt"] * a).sum()), "satilan": int(x["satilan"].sum()),
                "kalan_tl": float(((x["alinan"] - x["hatali"] - x["satilan"]) * a).sum()), "net_kalan": float((x["ciro"] - (x["hatali"] + x["satilan"]) * a).sum()),
                "uzak_rpt": int(x["alinan_rpt"][self.mense[x["ted"]] == "Uzak Doğu"].sum()),
                "gec": int((x["ilk_teslim"] > x["lansman"]).sum()), "uzak": int((self.mense[x["ted"]] == "Uzak Doğu").sum())}

    def fark(self, kol: str, i: np.ndarray) -> dict:
        """Yol yol kol − Lumoda, medyan ve işaret sayısı."""
        s = [(self.topla(oyun.kos(kol, y), i), self.topla(oyun.kos("lumoda", y), i)) for y in sb.YOLLAR]
        o = {}
        for a in s[0][0]:
            f = [x[a] - l[a] for x, l in s]
            o[a] = {"yol": f, "medyan": float(np.median(f)), "arti": int(sum(v > 0 for v in f)), "duzey": float(np.median([x[a] for x, _ in s]))}
        return o


def sonuc_bolumu(o: Olcu) -> dict:
    kume = {"olcum": o.olcum, **{z: o.karar & (o.sezon == z) for z in (*sb.OLCUM_SEZONLARI, sb.ACIK_SEZON)}, "karar_disi": ~o.karar}
    s = {kol: {ad: o.fark(kol, i) for ad, i in kume.items()} for kol in oyun.KOLLAR}
    # Aynı yolda iki kol arası (hız teriminin, aday kümesinin, yasağın payı)
    ikili = {}
    for a, b in (("toplam", "genis"), ("toplam", "toplam_dar"), ("toplam", "lumoda_rptsiz"), ("toplam", "yerli"), ("kahin_toplam", "toplam"),
                 ("genis_rptsiz", "genis"), ("toplam", "genis_rptsiz"), ("toplam_rptsiz", "toplam"), ("toplam_rptsiz", "genis_rptsiz"), ("dar", "puan"), ("kahin_toplam", "kahin_fiyat")):
        f = [s[a]["olcum"]["net"]["yol"][y] - s[b]["olcum"]["net"]["yol"][y] for y in sb.YOLLAR]
        ikili[f"{a}|{b}"] = {"yol": f, "medyan": float(np.median(f)), "arti": int(sum(v > 0 for v in f)),
                             "sezon": {z: float(np.median(np.subtract(s[a][z]["net"]["yol"], s[b][z]["net"]["yol"]))) for z in (*sb.OLCUM_SEZONLARI, sb.ACIK_SEZON)}}
    return {"option": {ad: int(i.sum()) for ad, i in kume.items()}, "kol": s, "ikili": ikili}


def dokum(o: Olcu, kol: str) -> dict:
    """Ölçüm sezonlarında menşe değişimi ve kategori: beş yolun medyanı."""
    ilk, k = oyun.kos("lumoda", 0), oyun.kos(kol, 0)
    e, y = o.mense[ilk["ted"]], o.mense[k["ted"]]
    r = {"degisen": int(((ilk["ted"] != k["ted"]).to_numpy() & o.olcum).sum()), "degisen_karar": int(((ilk["ted"] != k["ted"]).to_numpy() & o.karar).sum()), "mense": {}, "kategori": {}}
    for a in np.unique(e):
        for b in np.unique(y):
            i = o.olcum & (e == a) & (y == b) & (ilk["ted"] != k["ted"]).to_numpy()
            if i.any():
                f = o.fark(kol, i)
                r["mense"][f"{a}>{b}"] = {"n": int(i.sum()), **{x: f[x]["medyan"] for x in ("ciro", "alim", "net", "rpt")}}
    for a in np.unique(o.alt):
        f = o.fark(kol, o.olcum & (o.alt == a))
        r["kategori"][a] = {x: f[x]["medyan"] for x in ("ciro", "alim", "net", "rpt")} | {"net_arti": f["net"]["arti"]}
    return r


def atama_bolumu(o: Olcu) -> dict:
    ad = o.w.tedarikciler["ad"].to_numpy()
    r = {}
    for kol, (kural, _) in oyun.KOLLAR.items():
        t = (o.w.tedarikci_idx if kural is None else oyun.atama(kural))
        k = t[o.karar]
        r[kol] = {"degisen": float((k != o.w.tedarikci_idx[o.karar]).mean()),
                  "mense": {m: float((o.mense[k] == m).mean()) for m in np.unique(o.mense)},
                  "kategori": {a: {ad[s]: int(n) for s, n in pd.Series(t[o.karar & (o.alt == a)]).value_counts().items()} for a in np.unique(o.alt)}}
    return r


def sahne_maskesi(o: Olcu) -> np.ndarray:
    """Hikâyenin elbiseleri: Ege → Ningbo (`dar`)."""
    ad = o.w.tedarikciler["ad"].to_numpy()
    e, y = ad[oyun.kos("lumoda", 0)["ted"]], ad[oyun.kos("dar", 0)["ted"]]
    return o.olcum & (o.alt == "Elbise") & (e == "Ege Tekstil") & (y == "Ningbo Hengtai Garment")


def sahne(o: Olcu, kol: str = "dar") -> dict:
    """Aynı kategoride ucuza geçişler: en çok option'ın taşındığı (kategori, eski, yeni) üçlüleri."""
    ad = o.w.tedarikciler["ad"].to_numpy()
    e, y = oyun.kos("lumoda", 0)["ted"].to_numpy(), oyun.kos(kol, 0)["ted"].to_numpy()
    d = pd.DataFrame({"alt": o.alt, "e": e, "y": y})[o.olcum & (e != y)]
    r = []
    for (a, i, j), g in d.groupby(["alt", "e", "y"]):
        m = np.zeros(len(e), dtype=bool)
        m[g.index] = True
        f = o.fark(kol, m)
        lum = o.topla(oyun.kos("lumoda", 0), m)
        birim = [float((oyun.kos(x, 0)["alis"][m] * oyun.kos("lumoda", 0)["alinan_ilk"][m]).sum() / oyun.kos("lumoda", 0)["alinan_ilk"][m].sum()) for x in ("lumoda", kol)]
        r.append({"alt": a, "eski": ad[i], "yeni": ad[j], "n": len(g), "lumoda": lum, "birim_eski": birim[0], "birim_yeni": birim[1],
                  "fark": {x: {"medyan": f[x]["medyan"], "arti": f[x]["arti"], "duzey": f[x]["duzey"]} for x in f}})
    return {"kol": kol, "satirlar": sorted(r, key=lambda x: -x["n"])}


def ornek(b: secim.Bilgi, o: Olcu, alt: str = "Elbise") -> dict:
    """Bir kategoride toplam bedelin kalemleri: her aday, 100 TL'lik ürün için; hız dalgaya göre."""
    opt, _, _ = oyun.girdi()
    i = int(np.flatnonzero((opt["alt_kategori"] == alt) & (opt["line"] == "Collection"))[0])
    tek = opt.iloc[[i]]
    carpan, hatali = b.fiyat.carpan(tek["alt_kategori"])[0], b.karne["hatali_orani"].to_numpy()
    dar, genis = secim.denenmis(b, tek)[0], np.isfinite(secim.kol_bedeli("genis", b, tek)[0])
    hiz = {d: secim.hiz_tablosu(b, tek.assign(dalga=d))[0] for d in (1, 2, 3)}
    gec = b.gec * secim.ilk_asim(b)
    n = b.modeller[b.modeller["alt"] == alt].groupby("tedarikci_id").size().reindex(b.ted["tedarikci_id"], fill_value=0).to_numpy()
    r = [{"ad": b.ted["ad"][s], "mense": o.mense[s], "model": int(n[s]), "denenmis": bool(dar[s]), "adil": float(carpan[s]),
          "hatali": float(carpan[s] / (1 - hatali[s]) - carpan[s]), "gec": float(gec[s]), "hiz": {d: float(h[s]) for d, h in hiz.items()},
          "toplam": {d: float(carpan[s] / (1 - hatali[s]) + gec[s] - h[s]) for d, h in hiz.items()}} for s in np.flatnonzero(genis)]
    return {"alt": alt, "satirlar": sorted(r, key=lambda x: x["adil"]),
            "dalga": {int(d): int(x) for d, x in opt.loc[opt["alt_kategori"] == alt, "dalga"].value_counts().items()}}


def aday_kapasite(b: secim.Bilgi, o: Olcu) -> dict:
    """Kaç aday var, seçilenin kaçı o kategoride denenmemiş, kaç tedarikçi–sezon kapasitesinde dolu."""
    opt, _, talep = oyun.girdi()
    dar, genis = secim.denenmis(b, opt), np.isfinite(secim.kol_bedeli("genis", b, opt))
    kap, sezon = o.w.gizli_tedarikci["kapasite_sezon_adet"].to_numpy(), opt["sezon_kodu"].to_numpy()
    herkes = lambda a: float((~genis[np.arange(len(a)), a] & (a != o.w.tedarikci_idx[o.karar])).mean())
    r = {"aday_dar": float(dar.sum(1).mean()), "aday_genis": float(genis.sum(1).mean()), "tek_adayli_dar": float((dar.sum(1) <= 1).mean()), "kol": {}}
    for kol, (kural, _) in oyun.KOLLAR.items():
        a = (o.w.tedarikci_idx if kural is None else oyun.atama(kural))[o.karar]
        dolu = [np.bincount(a[sezon == z], weights=talep[sezon == z], minlength=len(kap)) / kap for z in np.unique(sezon)]
        r["kol"][kol] = {"aday_disi": herkes(a), "denenmemis": float((~dar[np.arange(len(a)), a]).mean()), "dolu": int(sum((d > 0.95).sum() for d in dolu)),
                         "hucre": int(sum(len(d) for d in dolu)), "tedarikci": int(len(np.unique(a)))}
    return r


def tek_model(o: Olcu, kol: str, i: np.ndarray) -> dict:
    """Sonuca kendi yönünde en çok katkı veren model (renkleri bir arada) çıkınca ne kalır."""
    model = o.w.optionlar["model_kodu"].to_numpy()
    net = np.array([((k["ciro"] - k["alinan"] * k["alis"]) - (l["ciro"] - l["alinan"] * l["alis"])).to_numpy()
                    for k, l in ((oyun.kos(kol, y), oyun.kos("lumoda", y)) for y in sb.YOLLAR)])
    yon = np.sign(np.median(net[:, i].sum(1)))
    katki = pd.Series(np.median(net, 0)[i] * yon).groupby(model[i]).sum()
    en = katki.idxmax()
    j = i & (model == en)
    kalan = net[:, i & ~j].sum(1)
    n = net[:, i]
    oynayan = np.abs(n).max(0) > 0
    return {"model": str(en), "alt": str(o.alt[j][0]), "renk": int(j.sum()), "alis": float(oyun.kos("lumoda", 0)["alis"][j].mean()), "option": int(i.sum()),
            "tam": float(np.median(net[:, i].sum(1))), "pay": float(np.median(net[:, j].sum(1))), "kalan": float(np.median(kalan)), "kalan_arti": int((kalan > 0).sum()),
            "oynayan": int(oynayan.sum()), "iyi": int((np.median(n, 0) > 0).sum()), "iyi_yol": [int(x) for x in (n > 0).sum(1)]}


def kapasite_bolumu(o: Olcu) -> dict:
    """Ana koşularda kapasiteyi aşan tekrar sipariş; tekrar sipariş de kapasiteden yenince sonuç."""
    kap = o.w.gizli_tedarikci["kapasite_sezon_adet"].to_numpy()
    r = {"ana": {}, "kol": {}}
    for kol in ("lumoda", "genis_rptsiz", "toplam", "yerli"):
        asan, ust, rpt = [], [], []
        for y in sb.YOLLAR:
            x, n, u = oyun.kos(kol, y), 0, 0.0
            for z in sb.OLCUM_SEZONLARI:
                i = o.karar & (o.sezon == z)
                ilk, tek = (np.bincount(x["ted"][i], weights=x[c][i], minlength=len(kap)) for c in ("alinan_ilk", "alinan_rpt"))
                n += int((ilk + tek > kap).sum())
                u += float(np.maximum(ilk + tek - np.maximum(kap, ilk), 0).sum())
            asan.append(n), ust.append(u), rpt.append(float(x["alinan_rpt"][o.olcum].sum()))
        r["ana"][kol] = {"asan": float(np.median(asan)), "ust": float(np.median(ust)), "rpt": float(np.median(rpt))}
    for kol in kapasite.KOLLAR:
        r["kol"][kol] = {}
        for ad, i in (("olcum", o.olcum), *((z, o.karar & (o.sezon == z)) for z in (*sb.OLCUM_SEZONLARI, sb.ACIK_SEZON))):
            s = [(o.topla(kapasite.kos(kol, y), i), o.topla(kapasite.kos("lumoda", y), i)) for y in sb.YOLLAR]
            r["kol"][kol][ad] = {a: {"yol": [x[a] - l[a] for x, l in s], "medyan": float(np.median([x[a] - l[a] for x, l in s])), "duzey": float(np.median([x[a] for x, _ in s])),
                                     "arti": int(sum(x[a] > l[a] for x, l in s))} for a in ("alim", "ciro", "net", "net_kalan", "rpt")}
    f = np.subtract(r["kol"]["toplam_pay"]["olcum"]["net"]["yol"], r["kol"]["genis_rptsiz"]["olcum"]["net"]["yol"])
    r["pay_genis"] = {"medyan": float(np.median(f)), "arti": int((f > 0).sum())}
    pay, k = kapasite.atama("toplam_pay"), o.karar
    r["pay_atama"] = {"degisen": float((pay[k] != oyun.atama("toplam")[k]).mean()), "mense": {m: float((o.mense[pay[k]] == m).mean()) for m in np.unique(o.mense)}}
    return r


def kendi_bedeli(o: Olcu, b: secim.Bilgi) -> dict:
    """Kuralın kendi ölçüsüyle kategori kategori beklediği değişim (ölçülen iki sezon, TL)."""
    opt, urun, talep = oyun.girdi()
    c, yeni, eski = secim.bedel(b, opt, True), oyun.atama("toplam")[o.karar], o.w.tedarikci_idx[o.karar]
    r, i = np.arange(len(opt)), np.isin(opt["sezon_kodu"], sb.OLCUM_SEZONLARI)
    return {a: float(v) for a, v in pd.Series((urun * talep * (c[r, yeni] - c[r, eski]))[i]).groupby(opt["alt_kategori"].to_numpy()[i]).sum().items()}


def duyarlilik(o: Olcu, b: secim.Bilgi) -> dict:
    """Varsayım değişince atama ne kadar değişir (koşmaz)."""
    from dataclasses import replace

    w, k = o.w, o.karar
    ana = oyun.atama("toplam")[k]
    opt, urun, talep = oyun.girdi()
    kap = w.gizli_tedarikci["kapasite_sezon_adet"].to_numpy()
    r = {}
    for ad, x in (("gecikme_yok", replace(b, gec=0.0)), ("hiz_yari", replace(b, hiz=b.hiz / 2)), ("hiz_bir_bucuk", replace(b, hiz=b.hiz * 1.5))):
        a = secim.ata(secim.kol_bedeli("toplam", x, opt), urun * talep, talep, opt["sezon_kodu"].to_numpy(), kap, w.tedarikci_idx[k])
        r[ad] = {"degisen": float((a != ana).mean()), "yerli": float((o.mense[a] == "Yerli").mean())}
    return r


def main() -> None:
    con, b, w = veri.baglan(), oyun.bilgi(), sim.lumoda_dunyasi()
    o = Olcu(w)
    a = {
        "karar_option": int(o.karar.sum()), "yol": len(sb.YOLLAR),
        "siparis_toplam": con.execute("SELECT COUNT(DISTINCT siparis_id) FROM siparis").fetchone()[0],
        "karne": karne_bolumu(con, b, w), "fiyat": fiyat_bolumu(b, w), "hiz": hiz_bolumu(con, b), "atama": atama_bolumu(o),
        "sonuc": sonuc_bolumu(o), "dokum": {k: dokum(o, k) for k in ("ham", "dar", "genis", "toplam", "yerli")}, "sahne": sahne(o),
        "duyarlilik": duyarlilik(o, b), "ornek": ornek(b, o), "aday": aday_kapasite(b, o),
        "kapasite": kapasite_bolumu(o), "kendi_bedeli": kendi_bedeli(o, b),
        "tek_model": {"dar": tek_model(o, "dar", o.olcum), "genis": tek_model(o, "genis", o.olcum), "toplam": tek_model(o, "toplam", o.olcum), "sahne": tek_model(o, "dar", sahne_maskesi(o))},
        "demo": {kol: {alt: {x: o.fark(kol, o.olcum & (o.alt == alt))[x] for x in ("ciro", "alim", "net", "rpt")} | {"option": int((o.olcum & (o.alt == alt)).sum())}
                       for alt in np.unique(o.alt)} for kol in oyun.KOLLAR if kol != "lumoda"},
    }
    (oyun.CIKTI / "analiz.json").write_text(json.dumps(a, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()

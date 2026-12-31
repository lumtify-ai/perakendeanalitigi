"""Koşuların ve ölçümlerin çözümlemesi → cikti/analiz.json (rapor.py bunu okur).

    python -m kampanya_plani.analiz

Eksik koşu varsa koşar (koşu başına birkaç dakika); iz dosyaları yoksa o bölüm boş kalır (`python -m kampanya_plani.iz`).
"""

import json
import math

import numpy as np
import pandas as pd

from kampanya_plani import esik as es
from kampanya_plani import esneklik, hakem, iz
from kampanya_plani import plan as pl
from kampanya_plani import sabitler as sb
from kampanya_plani import simulasyon, veri

OLCULER = ("brut", "ciro", "indirim", "adet", "kacan_adet", "alim", "son_stok_adet", "son_stok_maliyet")
ORANLAR = (0.10, 0.20, 0.30, 0.40)
CIFT_EN_AZ_ADET = 100      # hikâye çiftine girecek mağazanın ön dönem satışı en az bu kadar


def hukum(gecen_akis: int) -> str:
    if gecen_akis >= sb.HUKUM_GECER:
        return "geçiyor"
    return "geçemiyor" if gecen_akis <= sb.HUKUM_GECEMEZ else "ayırt edilemiyor"


def farklar(kosular: pd.DataFrame, kontrol: str = sb.KONTROL, olculer=OLCULER) -> pd.DataFrame:
    """Her kolun, aynı akışın `kontrol` koluna göre farkı: ortanca, en küçük, en büyük ve farkın artı olduğu akış sayısı."""
    t = kosular.set_index(["kol", "yol"]).sort_index()
    satirlar = []
    for kol in dict.fromkeys(kosular["kol"]):
        if kol == kontrol:
            continue
        for o in olculer:
            d = (t.loc[kol, o] - t.loc[kontrol, o]).dropna()
            satirlar.append({"kol": kol, "olcu": o, "ortanca": float(d.median()), "en_kucuk": float(d.min()), "en_buyuk": float(d.max()), "gecen_akis": int((d > 0).sum())})
    return pd.DataFrame(satirlar, columns=["kol", "olcu", "ortanca", "en_kucuk", "en_buyuk", "gecen_akis"])


def kosu_tablosu() -> pd.DataFrame:
    satirlar = []
    for kol in sb.KOLLAR:
        for yol in sb.YOLLAR:
            d = simulasyon.kos(kol, yol)
            satirlar.append({"kol": kol, "yol": yol, **{o: d[o] for o in OLCULER}, **{f"brut_{k}": v["brut"] for k, v in d["kategori"].items()}})
    return pd.DataFrame(satirlar)


def veri_ozeti(con) -> dict:
    t = con.execute(
        "SELECT COALESCE(k.tip, 'kampanyasiz') tip, COUNT(DISTINCT s.kampanya_id) sayi, SUM(s.tutar) ciro, SUM(s.indirim_tutari) indirim, SUM(s.adet) adet "
        "FROM satis s LEFT JOIN kampanya k ON s.kampanya_id = k.kampanya_id WHERE s.tarih >= ? AND s.tarih <= ? GROUP BY 1 ORDER BY 1",
        [pd.Timestamp(sb.KARAR_BAS), pd.Timestamp(sb.KARAR_SON)]).df()
    k = veri.kampanyalar(con)
    kat = k[k["tip"] == "kategori"]
    ogr = kat[kat["bitis"] <= pd.Timestamp(sb.OGRENME_SON)]
    return {"tur": {r.tip: {"sayi": int(r.sayi), "ciro": float(r.ciro), "indirim": float(r.indirim), "adet": int(r.adet)} for r in t.itertuples()},
            "toplam_ciro": float(t["ciro"].sum()), "ogrenme_kategori_kampanyasi": int(len(ogr))}


def esik_tablosu(marj: pd.Series) -> dict:
    """Oran × kategori: kâr eşiği (esneklik) ve brüt kârı korumak için satışın çıkması gereken kat."""
    return {"marj": {k: float(marj[k]) for k in sb.KATEGORILER},
            "ciro_kati": {f"{r:.2f}": 1.0 / (1.0 - r) for r in ORANLAR},
            "oran": {f"{r:.2f}": {k: {"esik": float(es.kar_esigi(r, marj[k])), "kat": float((1 - marj[k]) / (1 - r - marj[k]))} for k in sb.KATEGORILER} for r in ORANLAR}}


def lumoda_plani(con) -> pd.DataFrame:
    """Lumoda'nın karar dönemindeki kategori kampanyaları, plan tablosu biçiminde (aday mağazalar)."""
    k, ad = veri.kampanyalar(con).set_index("kampanya_id"), pl.adaylar(con)
    return pl._birlestir([pl._satirlar(s, ad.loc[ad["bolge"].isin(s.bolgeler), "magaza_id"], k.loc[s.kimlik, "kapsam_ust_kategori"], s.line, s.oran) for s in pl.slotlar(con)])


def kagit_beklentisi(con, plan: pd.DataFrame, eps: pd.DataFrame, marj: pd.Series) -> pd.DataFrame:
    """Plan satırı başına taban liste cirosu, esneklik, kâr eşiği ve kâğıt üstündeki brüt kâr farkı."""
    parcalar = []
    for (_, line, oran), q in plan.groupby(["slot", "line", "oran"], sort=True):
        t = veri.taban_liste_cirosu(con, q["baslangic"].iat[0], q["bitis"].iat[0], line)
        q = q.merge(t, how="left", on=["magaza_id", "ust_kategori"]).merge(eps, how="left", on=["magaza_id", "ust_kategori"])
        m = q["ust_kategori"].map(marj).to_numpy()
        q["liste_ciro"] = q["liste_ciro"].fillna(0.0)
        q["esik"] = es.kar_esigi(float(oran), m)
        q["fark"] = es.kagit_farki(q["liste_ciro"], q["eps"], float(oran), m)
        parcalar.append(q)
    return pd.concat(parcalar, ignore_index=True)


def plan_ozeti(con, plan: pd.DataFrame, kendi: pd.DataFrame, gercek: pd.DataFrame, marj: pd.Series) -> dict:
    a, b = kagit_beklentisi(con, plan, kendi, marj), kagit_beklentisi(con, plan, gercek, marj)
    w = b["liste_ciro"].to_numpy()
    return {"satir": int(len(plan)), "magaza": int(plan["magaza_id"].nunique()), "hucre": int(plan[["magaza_id", "ust_kategori"]].drop_duplicates().shape[0]),
            "kategoriler": sorted(plan["ust_kategori"].unique()), "oranlar": sorted(float(x) for x in plan["oran"].unique()),
            "liste_ciro": float(w.sum()), "kagit_kendi": float(a["fark"].sum()), "kagit_gercek": float(b["fark"].sum()),
            "eps_kendi": float(np.average(a["eps"], weights=w)), "eps_gercek": float(np.average(b["eps"], weights=w)),
            "esik": float(np.average(b["esik"], weights=w)), "esik_ustu_gercek": float((b["eps"] > b["esik"]).mean()), "esik_ustu_kendi": float((a["eps"] > a["esik"]).mean())}


def kampanya_satirlari(con, olculen: pd.DataFrame, gercek: pd.DataFrame, marj: pd.Series) -> list[dict]:
    """Lumoda'nın on kampanyası: kapsam, kâr eşiği, ölçülen ve gerçek esneklik, kâğıt hesabı."""
    p, k = lumoda_plani(con), veri.kampanyalar(con).set_index("kampanya_id")
    a, b = kagit_beklentisi(con, p, olculen, marj), kagit_beklentisi(con, p, gercek, marj)
    satirlar = []
    for s in pl.slotlar(con):
        qa, qb = a[a["slot"] == s.kimlik], b[b["slot"] == s.kimlik]
        w = qa["liste_ciro"].to_numpy()
        satirlar.append({"kampanya": s.kimlik, "kategori": k.loc[s.kimlik, "kapsam_ust_kategori"], "line": s.line, "oran": s.oran, "gun": int((s.bitis - s.baslangic).days + 1),
                         "magaza": int(len(qa)), "esik": float(qa["esik"].iat[0]), "kat": float((1 - marj[qa["ust_kategori"].iat[0]]) / (1 - s.oran - marj[qa["ust_kategori"].iat[0]])),
                         "eps_olculen": float(np.average(qa["eps"], weights=w)), "eps_gercek": float(np.average(qb["eps"], weights=w)),
                         "esik_ustu_magaza_olculen": int((qa["eps"] > qa["esik"]).sum()), "esik_ustu_magaza_gercek": int((qb["eps"] > qb["esik"]).sum()),
                         "liste_ciro": float(w.sum()), "kagit_olculen": float(qa["fark"].sum()), "kagit_gercek": float(qb["fark"].sum())})
    return satirlar


def magaza_katlari(con, kampanya_id: str) -> pd.DataFrame:
    """Bir kategori kampanyasında mağaza başına: ön dönem (aynı uzunluk, tam hafta geri) ve kampanya dönemi adet, ciro, brüt kâr; satış katı."""
    r = veri.kampanyalar(con).set_index("kampanya_id").loc[kampanya_id]
    bas, bit = pd.Timestamp(r["baslangic"]), pd.Timestamp(r["bitis"])
    geri = pd.Timedelta(days=7 * math.ceil(((bit - bas).days + 1) / 7))
    bolgeler = ", ".join("'" + b.replace("'", "''") + "'" for b in r["kapsam_bolge"].split(","))
    t = con.execute(
        "SELECT s.magaza_id::VARCHAR magaza_id, m.sehir, m.tip, s.tarih >= ? kamp, SUM(s.adet) adet, SUM(s.tutar) ciro, SUM(s.tutar - s.adet * u.alis_fiyati) brut "
        "FROM satis s JOIN urun u ON s.urun_id = u.urun_id JOIN magaza m ON s.magaza_id = m.magaza_id "
        f"WHERE u.ust_kategori = ? AND m.tip <> 'Online' AND m.bolge IN ({bolgeler}) AND ((s.tarih >= ? AND s.tarih <= ?) OR (s.tarih >= ? AND s.tarih <= ?))"
        + veri._line_kosulu(r["kapsam_line"]) + " GROUP BY 1, 2, 3, 4 ORDER BY 1, 4", [bas, r["kapsam_ust_kategori"], bas - geri, bit - geri, bas, bit]).df()
    o, k = (t[t["kamp"] == v].set_index("magaza_id") for v in (False, True))
    d = o[["sehir", "tip", "adet", "ciro", "brut"]].join(k[["adet", "ciro", "brut"]], lsuffix="_once", rsuffix="_kamp", how="inner").reset_index()
    d["kat"] = d["adet_kamp"] / d["adet_once"]
    return d


def hikaye_cifti(con, marj: pd.Series, gercek: pd.DataFrame, gelir: pd.Series) -> dict:
    """İz için seçilen kampanyada, ön dönemde en az `CIFT_EN_AZ_ADET` satan outlet dışı mağazalardan satış katı en yüksek ve en düşük olanı (seçilmiş örnek)."""
    kid = iz.sec(con)
    r = veri.kampanyalar(con).set_index("kampanya_id").loc[kid]
    d = magaza_katlari(con, kid)
    d = d[(d["tip"] != "Outlet") & (d["adet_once"] >= CIFT_EN_AZ_ADET)].sort_values(["kat", "magaza_id"]).reset_index(drop=True)
    m = float(marj[r["kapsam_ust_kategori"]])
    gereken = (1 - m) / (1 - float(r["oran"]) - m)
    ge = gercek[gercek["ust_kategori"] == r["kapsam_ust_kategori"]].set_index("magaza_id")["eps"]
    def magaza(q):
        return {"magaza_id": q.magaza_id, "sehir": q.sehir, "tip": q.tip, "adet_once": int(q.adet_once), "adet_kamp": int(q.adet_kamp), "kat": float(q.kat),
                "ciro_once": float(q.ciro_once), "ciro_kamp": float(q.ciro_kamp), "brut_once": float(q.brut_once), "brut_kamp": float(q.brut_kamp),
                "gelir": str(gelir.get(q.magaza_id, "")), "eps_gercek": float(ge.get(q.magaza_id, np.nan))}
    return {"kampanya": kid, "kategori": r["kapsam_ust_kategori"], "line": r["kapsam_line"], "oran": float(r["oran"]), "gun": int((r["bitis"] - r["baslangic"]).days + 1),
            "magaza_sayisi": int(len(d)), "gereken_kat": float(gereken), "ciro_kati": 1.0 / (1.0 - float(r["oran"])), "esik": float(es.kar_esigi(float(r["oran"]), m)),
            "kat_ortanca": float(d["kat"].median()), "gereken_kati_gecen": int((d["kat"] >= gereken).sum()), "ciro_katini_gecen": int((d["kat"] >= 1.0 / (1.0 - float(r["oran"]))).sum()),
            "brut_artan": int((d["brut_kamp"] > d["brut_once"]).sum()), "ciro_artan": int((d["ciro_kamp"] > d["ciro_once"]).sum()),
            "adet_artan": int((d["adet_kamp"] > d["adet_once"]).sum()),
            "toplam": {s: float(d[s].sum()) for s in ("adet_once", "adet_kamp", "ciro_once", "ciro_kamp", "brut_once", "brut_kamp")},
            "yuksek": magaza(d.iloc[-1]), "dusuk": magaza(d.iloc[0])}


def iz_ozeti() -> list[dict]:
    yer = simulasyon.CIKTI / "iz.json"
    if not yer.exists():
        return []
    cikti = []
    for bilgi in json.loads(yer.read_text(encoding="utf-8")):
        t = pd.read_parquet(simulasyon.CIKTI / f"iz_{bilgi['cift']}.parquet")
        a, b = (t[t["kol"] == k].set_index(["bolum", "hafta"])[list(iz.OLCULER)] for k in ("kampanyali", "kampanyasiz"))
        f = a - b
        hafta = f.index.get_level_values("hafta")
        def parca(q):
            return {bolum: {o: float(q.xs(bolum, level="bolum")[o].sum()) for o in ("adet", "ciro", "brut", "kacan")} for bolum in iz.BOLUMLER}
        d = dict(bilgi)
        d["donem"], d["sonra"], d["pencere"] = parca(f[hafta == 0]), parca(f[hafta > 0]), parca(f[hafta >= 0])
        d["pencere_toplam"] = {o: float(f[hafta >= 0][o].sum()) for o in ("adet", "ciro", "brut", "kacan")}
        kh = "kampanya_hucreleri"
        d["duzey"] = {kol: {"donem": {o: float(q.loc[(kh, 0), o]) for o in ("adet", "ciro", "brut", "kacan")},
                            "once_hafta": {o: float(q.loc[(kh, -1), o]) for o in ("adet", "ciro", "brut", "kacan")},
                            "stok": {str(h): float(q.loc[(kh, h), "stok"]) for h in (-1, 0, 1, 4, 8)}} for kol, q in (("kampanyali", a), ("kampanyasiz", b))}
        d["hafta"] = [{"hafta": int(h), **{f"{bolum}_{o}": float(f.loc[(bolum, h), o]) for bolum in iz.BOLUMLER for o in ("adet", "brut", "kacan")},
                       "stok_kampanyali": float(a.loc[(kh, h), "stok"]), "stok_kampanyasiz": float(b.loc[(kh, h), "stok"])} for h in sorted(set(hafta))]
        cikti.append(d)
    return cikti


def ekler(con, olcum, olculen: pd.DataFrame, marj: pd.Series, planlar: dict, cift: dict) -> dict:
    """Yazıların sözel iddialarını taşıyan sayımlar: ölçüme girmeyenler, izlenen kampanyanın mağazaları, kolların seçtikleri."""
    ad = pl.adaylar(con)
    k, son = veri.kampanyalar(con), pd.Timestamp(sb.OGRENME_SON)
    kk = k[(k["tip"] == "kategori") & (k["bitis"] <= son)]
    ilk_gun = pd.Timestamp(con.execute("SELECT MIN(tarih) FROM satis").fetchone()[0])
    uzunluk = (kk["bitis"] - kk["baslangic"]).dt.days + 1
    kayitli = int((kk["baslangic"] - pd.to_timedelta(7 * np.ceil(uzunluk / 7), unit="D") >= ilk_gun).sum())   # ön dönemi satış kaydına sığan
    disarida = ad[~ad["magaza_id"].isin(olcum.carpan.index)]
    kid = cift["kampanya"]
    r = k.set_index("kampanya_id").loc[kid]
    slot = next(s for s in pl.slotlar(con) if s.kimlik == kid)
    p = planlar["kagit"]
    p = p[p["slot"] == kid]
    kt = pl.kagit_tablosu(con, slot, olculen, marj).merge(p[["magaza_id", "ust_kategori"]]).merge(ad[["magaza_id", "tip"]])
    m = veri.magazalar(con)
    acik = m[(m["tip"] != "Online") & m["bolge"].isin(r["kapsam_bolge"].split(",")) & (pd.to_datetime(m["acilis_tarihi"]) <= r["baslangic"])
             & ~(pd.to_datetime(m["kapanis_tarihi"]) < r["bitis"])]
    def secim(kol, magaza_id):
        q = planlar[kol]
        return sorted(q.loc[q["magaza_id"] == magaza_id, "ust_kategori"].unique())
    return {
        "olcum": {"ogrenme_kampanyasi": int(len(kk)), "satis_kaydi_olan": kayitli, "kayit_oncesi": int(len(kk)) - kayitli,
                  "cakisan": kayitli - int(len(olcum_kampanyalari(con))),
                  "olculmeyen_outlet": int((disarida["tip"] == "Outlet").sum()), "olculmeyen_diger": int((disarida["tip"] != "Outlet").sum())},
        "kural_kategori": {str(a): int(b) for a, b in planlar["kural"].drop_duplicates(["slot", "ust_kategori"])["ust_kategori"].value_counts().items()},
        "esik_slot": {kol: sorted(int(x) for x in planlar[kol].groupby(["magaza_id", "ust_kategori"])["slot"].nunique().unique()) for kol in ("esik", "esik_genis")},
        "cift_secim": {ad_: {kol: secim(kol, cift[ad_]["magaza_id"]) for kol in ("esik", "esik_genis")} for ad_ in ("yuksek", "dusuk")},
        "iz_kagit": {"magaza": int(len(kt)), "esik_ustu": int((kt["fark"] > 0).sum()), "outlet": int((kt["tip"] == "Outlet").sum()),
                     "fark_arti": float(kt.loc[kt["fark"] > 0, "fark"].sum()), "fark_eksi": float(kt.loc[kt["fark"] <= 0, "fark"].sum())},
        "iz_lumoda": {"acik_magaza": int(len(acik)), "ortak_magaza": int(acik["magaza_id"].isin(kt["magaza_id"]).sum())},
    }


def olcum_kampanyalari(con) -> list[str]:
    return sorted(esneklik.gozlemler(con)["kampanya_id"].unique())


def yuvarla(x):
    if isinstance(x, dict):
        return {k: yuvarla(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [yuvarla(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return None if not math.isfinite(x) else round(float(x), 4)
    if isinstance(x, np.integer):
        return int(x)
    return x


def coz() -> dict:
    con, w = veri.baglan(), simulasyon.dunya()
    marj = veri.marj(con, sb.OGRENME_SON)
    ad = pl.adaylar(con)
    olcum = esneklik.olc(esneklik.gozlemler(con))
    olculen, gercek = olcum.hucre(list(ad["magaza_id"])), simulasyon.gercek_eps(w, list(ad["magaza_id"]))
    gm = w.gizli_magaza
    gelir = pd.Series(gm["gelir"].to_numpy(), index=(gm["magaza_id"] if "magaza_id" in gm.columns else w.magazalar["magaza_id"]).astype(str).to_numpy())
    g = esneklik.gozlemler(con)
    h = hakem.karsilastir(olcum, gercek, gelir)
    h["kampanya"] = {"toplam": int(g["kampanya_id"].nunique()), "kategori": {k: int(q["kampanya_id"].nunique()) for k, q in g.groupby("ust_kategori")}}

    planlar = simulasyon.planlar()
    p = {"lumoda": plan_ozeti(con, lumoda_plani(con), olculen, gercek, marj)}
    for kol in sb.PLANLI:
        p[kol] = plan_ozeti(con, planlar[kol], gercek if kol in sb.KAHIN or kol == "esik_kahin" else olculen, gercek, marj) if len(planlar[kol]) else {"satir": 0}
    hucreler = lambda kol: set(map(tuple, planlar[kol][["magaza_id", "ust_kategori"]].drop_duplicates().to_numpy()))
    tavan = hucreler("esik_kahin")
    for kol in ("esik", "esik_genis"):
        s = hucreler(kol)
        p[kol].update(dogru_hucre=len(s & tavan), tavan_hucre=len(tavan))

    k = kosu_tablosu()
    f, fl = farklar(k), farklar(k, kontrol="lumoda")
    kontrol = k[k["kol"] == sb.KONTROL].set_index("yol")["brut"]
    kat = farklar(k, olculer=tuple(f"brut_{x}" for x in sb.KATEGORILER))
    kollar = {}
    for kol in sb.KOLLAR:
        q = k[k["kol"] == kol]
        kollar[kol] = {"duzey": {o: float(q[o].mean()) for o in OLCULER}, "akis": {str(r.yol): float(r.brut) for r in q.itertuples()},
                       "akis_fark": {str(r.yol): float(r.brut - kontrol[r.yol]) for r in q.itertuples()}}
        if kol != sb.KONTROL:
            kollar[kol]["fark"] = {r.olcu: {"ortanca": r.ortanca, "en_kucuk": r.en_kucuk, "en_buyuk": r.en_buyuk, "gecen_akis": r.gecen_akis} for r in f[f["kol"] == kol].itertuples()}
            kollar[kol]["hukum"] = hukum(kollar[kol]["fark"]["brut"]["gecen_akis"])
            kollar[kol]["kategori"] = {r.olcu[5:]: r.ortanca for r in kat[kat["kol"] == kol].itertuples()}
    baglam = {kol: {r.olcu: {"ortanca": r.ortanca, "en_kucuk": r.en_kucuk, "en_buyuk": r.en_buyuk, "gecen_akis": r.gecen_akis} for r in fl[fl["kol"] == kol].itertuples()}
              for kol in sb.KOLLAR if kol != "lumoda"}
    return {"sabitler": {"esik_oran": sb.ESIK_ORAN, "esik_payi": sb.ESIK_PAYI, "esik_payi_genis": sb.ESIK_PAYI_GENIS, "cekme": sb.CEKME, "akis": len(sb.YOLLAR)},
            "veri": veri_ozeti(con), "esik": esik_tablosu(marj), "kampanyalar": kampanya_satirlari(con, olculen, gercek, marj),
            "cift": (cift := hikaye_cifti(con, marj, gercek, gelir)), "olcum": h, "planlar": p, "kollar": kollar, "baglam": baglam, "iz": iz_ozeti(),
            "ek": ekler(con, olcum, olculen, marj, planlar, cift)}


def main() -> None:
    simulasyon.CIKTI.mkdir(parents=True, exist_ok=True)
    (simulasyon.CIKTI / "analiz.json").write_text(json.dumps(yuvarla(coz()), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(simulasyon.CIKTI / "analiz.json")


if __name__ == "__main__":
    main()

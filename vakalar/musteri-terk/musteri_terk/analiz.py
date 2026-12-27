"""Bütün ölçüm (spec §4). Ağır adım: `python -m musteri_terk.analiz` → `cikti/analiz.json`; rapor yalnız onu okur."""

from __future__ import annotations

import json
import sys
import time
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from . import hakem, listeler, nedenler
from .sabitler import CEKIRDEK, CIKTI, GECMIS, KURAL_GUN, LISTE, LISTELER, OGRENME, OLCUM, TOHUM, UFUK
from .veri import baglan, medyan_aralik, tablo
from .yontemler import YONTEMLER, puanla

KARAR_GUNLERI = ("2024-06-30", "2024-09-30", "2024-12-31", "2025-03-31", "2025-06-30")
KISA_UFUK = 180
KUPONLAR = (100, 200, 300)
KONTROL = (1_000, 5_000, 10_000)
KAPANISLAR = (("M077", "2024-04-01"), ("M006", "2024-07-22"), ("M004", "2023-09-18"))
ESIKLER = (60, 90, 120, 180, 270)
KARARLILIK_LISTE = ("kural_harcama", "sessizlik_x", "ritim_x", "olasilik_x", "lojistik_x", "agac_x")


def eksi(T: str, g: int) -> str:
    return str(date.fromisoformat(T) - timedelta(days=g))


def genel(d: pd.DataFrame) -> dict:
    g = d.gelmedi == 1
    return {"musteri": len(d), "gelmeyen": int(g.sum()), "net": float(d.net.sum()), "gelmeyen_net": float(d.net[g].sum()),
            "tek": int((d.ziyaret == 1).sum()), "tek_gelmeyen": int((g & (d.ziyaret == 1)).sum()),
            "ust10_pay": float(d.net.nlargest(len(d) // 10).sum() / d.net.sum()),
            "yayilim": {s: [float(x) for x in d[s].quantile([.1, .9])] for s in ("net", "agac", "olasilik")},
            "h_birakti": int(d.birakti.sum()), "h_gelmedi_birakti": int((g & d.birakti).sum()),
            "h_gelmedi_birakacak": int((g & d.birakacak).sum()), "h_gelmedi_kaldi": int((g & ~d.birakti & ~d.birakacak).sum()),
            "h_gelmedi_kaldi_kartsiz": int((g & ~d.birakti & ~d.birakacak & d.kartsiz_geldi).sum()),
            "h_geldi_birakacak": int((~g & d.birakacak).sum())}


def kural(d: pd.DataFrame) -> dict:
    o = {"esik": [], "donus": []}
    for x in ESIKLER:
        e = d.sessizlik >= x
        o["esik"].append({"gun": x, "etiket": int(e.sum()), "yanlis": float(1 - d.gelmedi[e].mean()),
                          "yakalanan": float(d.gelmedi[e].sum() / d.gelmedi.sum()), "h_birakti": float(d.birakti[e].mean()),
                          "donen_net": float(d.sonra_net[e].sum())})
    for alt, ust in ((0, 30), (30, 60), (60, 90), (90, 120), (120, 150), (150, 180), (180, 210), (210, 240), (240, 270)):
        s = d[(d.sessizlik >= alt) & (d.sessizlik < ust)]
        sat = {"alt": alt, "ust": ust}
        for ad, a, u in (("tek", 1, 1), ("az", 2, 4), ("orta", 5, 9), ("cok", 10, 999)):
            v = s[(s.ziyaret >= a) & (s.ziyaret <= u)]
            sat |= {ad: float(1 - v.gelmedi.mean()) if len(v) else None, f"{ad}_kisi": len(v),
                    f"{ad}_birakti": float(v.birakti.mean()) if len(v) else None}
        o["donus"].append(sat)
    return o


def yontem(d: pd.DataFrame) -> dict:
    o = {}
    b = (d.ziyaret >= 5).to_numpy()
    n = len(d) // 10
    for y in (*YONTEMLER, "bilgili"):
        p, g = d[y].to_numpy(float), d.gelmedi.to_numpy()
        i = np.argsort(-p, kind="stable")[:n]
        o[y] = {"auc": float(roc_auc_score(g, p)), "auc5": float(roc_auc_score(g[b], p[b])), "ust10": float(g[i].mean()),
                "auc_birakti": float(roc_auc_score(d.birakti, p)) if y != "bilgili" else None}
        if y in ("olasilik", "lojistik", "agac"):
            q = pd.qcut(p, 10, labels=False, duplicates="drop")
            o[y]["kalibrasyon"] = [[float(p[q == k].mean()), float(g[q == k].mean())] for k in range(q.max() + 1)]
    return o


def liste(d: pd.DataFrame) -> dict:
    o = {}
    for n in LISTELER:
        o[str(n)] = {ad: listeler.olc(d, listeler.sec(d, ad, n)) for ad in listeler.LISTE_ADI}
    r = np.random.default_rng(TOHUM).choice(len(d), LISTE, replace=False)
    o["rastgele"] = listeler.olc(d, np.sort(r))
    o["bugunu_bilen"] = float((d.net * d.birakti).nlargest(LISTE).sum())
    a, b = (set(listeler.sec(d, k, LISTE)) for k in ("sessizlik_x", "agac_x"))
    c = set(listeler.sec(d, "kural_harcama", LISTE))
    o["ortak"] = {"sessizlik_x, agac_x": len(a & b), "kural_harcama, sessizlik_x": len(a & c)}
    return o


def katki_orani(con, T: str) -> float:
    """Son 365 günde (net satış − alış maliyeti) ÷ net satış; çekirdek satışından, bütün zincir."""
    k = CEKIRDEK.as_posix()
    c, m = con.execute(f"""SELECT SUM(s.tutar), SUM(s.adet * u.alis_fiyati) FROM '{k}/satis.parquet' s JOIN '{k}/urun.parquet' u
        USING (urun_id) WHERE CAST(s.tarih AS DATE) <= DATE '{T}' AND CAST(s.tarih AS DATE) > DATE '{T}' - 365""").fetchone()
    return float((c - m) / c)


def sahne(con, d: pd.DataFrame) -> dict:
    """Ece'nin listesi (180+ gün) ve Pars'ın çektiği iki müşteri. Seçim kuralı: ikisi de 190–200 gündür sessiz.
    Sık gelen: geçmişte 12+ ziyaret, sonra gelmemiş ve hakeme göre bırakmış. Seyrek gelen: 2 ziyaret, arası 160–175 gün,
    sonra gelmiş (sonucu bilinerek seçildi; aynı profilin dönme payı `*_profil`de). Her birinde koşulu sağlayanlardan harcaması ortanca olan."""
    e = d[d.sessizlik >= KURAL_GUN]
    s = e[(e.sessizlik >= 190) & (e.sessizlik <= 200)]
    a = s[(s.ziyaret >= 12) & (s.gelmedi == 1) & s.birakti]
    b = s[(s.ziyaret == 2) & (s.ilk_son.between(160, 175)) & (s.gelmedi == 0)]
    o = {"etiket": len(e), "sik_aday": len(a), "seyrek_aday": len(b)}
    for ad, k in (("sik", s[s.ziyaret >= 12]), ("seyrek", s[(s.ziyaret == 2) & s.ilk_son.between(160, 175)])):
        o[f"{ad}_profil"] = {"kisi": len(k), "donen": float(1 - k.gelmedi.mean())}
    for ad, k in (("sik", a), ("seyrek", b)):
        m = k.sort_values(["net", "no"]).iloc[(len(k) - 1) // 2]
        gunler = [str(x[0]) for x in con.execute(f"""SELECT t FROM ziyaret WHERE no = {int(m.no)} AND t > DATE '{OLCUM}' - 365
            AND t <= DATE '{OLCUM}' ORDER BY t""").fetchall()]
        sonra = [str(x[0]) for x in con.execute(f"""SELECT t FROM ziyaret WHERE no = {int(m.no)} AND t > DATE '{OLCUM}'
            AND t <= DATE '{OLCUM}' + 365 ORDER BY t""").fetchall()]
        o[ad] = {"no": int(m.no), "ziyaret": int(m.ziyaret), "sessizlik": int(m.sessizlik), "ilk_son": int(m.ilk_son),
                 "net": float(m.net), "gunler": gunler, "sonra": sonra, "olasilik": float(m.olasilik), "agac": float(m.agac)}
    # Listedeki Kars: geçmişteki mağaza ziyaretlerinin çoğu kapanan mağazada
    ev = con.execute(f"""SELECT CAST(substr(musteri_id, 2) AS INTEGER) AS no, magaza_id, COUNT(*) n, MAX(tarih) son FROM fis
        WHERE fis_tipi = 'satis' AND kanal = 'magaza' AND musteri_id IS NOT NULL AND CAST(tarih AS DATE) <= DATE '{OLCUM}'
        AND CAST(tarih AS DATE) > DATE '{OLCUM}' - 365 GROUP BY 1, 2""").df()
    ev = ev.sort_values(["no", "n", "son"]).drop_duplicates("no", keep="last")
    kars = ev.no[ev.magaza_id == "M077"]
    k = d[d.no.isin(kars)]
    o["kars"] = {"gelen": len(k), "listede": int((k.sessizlik >= KURAL_GUN).sum()), "sonra_gelmeyen": int(k.gelmedi.sum()),
                 "listede_birakti": int(k.birakti[k.sessizlik >= KURAL_GUN].sum())}
    return o


def hazirla(con, T: str, ogrenme: str, ufuk: int):
    ogr = tablo(con, ogrenme, ufuk)
    d = tablo(con, T, ufuk)
    p, bilgi = puanla(ogr, d, medyan_aralik(con, T), ufuk, tohum=0)
    d = pd.concat([d, p.drop(columns="sessizlik")], axis=1)
    return hakem.ekle(con, d, T, ufuk), bilgi


def kararlilik(con) -> list[dict]:
    """Beş karar gününde yöntemler ve listeler (180 gün ufuk). Ağır; `cikti/kararlilik.json`'a yazılır."""
    o = []
    for T in KARAR_GUNLERI:
        e, _ = hazirla(con, T, eksi(T, KISA_UFUK), KISA_UFUK)
        o.append({"T": T, "musteri": len(e), "gelmedi": float(e.gelmedi.mean()),
                  "auc": {y: float(roc_auc_score(e.gelmedi, e[y])) for y in YONTEMLER},
                  "liste": {ad: listeler.olc(e, listeler.sec(e, ad, LISTE))["gelmeyen_net"] for ad in KARARLILIK_LISTE}})
        print(T, flush=True)
    return o


def yaz(ad: str, o) -> None:
    (CIKTI / ad).write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")


def oku(ad: str):
    return json.loads((CIKTI / ad).read_text(encoding="utf-8"))


def main(adimlar: list[str]) -> None:
    """Adımlar: `puan` (cikti/olcum.parquet, bilgi.json), `kararlilik` (kararlilik.json), `olcu` (analiz.json; ötekileri okur)."""
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.perf_counter()
    con = baglan()
    hakem.bagla(con)
    dogrulama = hakem.dogrula(con)
    print("hakem yayımlananla birebir", dogrulama, flush=True)
    if "puan" in adimlar:
        d, bilgi = hazirla(con, OLCUM, OGRENME, UFUK)
        d.to_parquet(CIKTI / "olcum.parquet", index=False)
        yaz("bilgi.json", bilgi)
    if "kararlilik" in adimlar:
        yaz("kararlilik.json", kararlilik(con))
    if "olcu" in adimlar:
        yaz("analiz.json", olcu(con, pd.read_parquet(CIKTI / "olcum.parquet"), dogrulama))
    print(f"bitti {time.perf_counter() - t0:.0f} sn", flush=True)


def olcu(con, d: pd.DataFrame, dogrulama: dict) -> dict:
    o = {"dogrulama": dogrulama}
    n = con.execute("""SELECT COUNT(*), AVG((musteri_id IS NOT NULL)::INTEGER) FROM fis WHERE fis_tipi = 'satis' AND kanal = 'magaza'""").fetchone()
    o["veri"] = {"magaza_fis": n[0], "kimlikli_pay": float(n[1]), "ziyaret": con.execute("SELECT COUNT(*) FROM ziyaret").fetchone()[0],
                 "medyan_aralik": medyan_aralik(con, OLCUM)}
    o["bilgi"], o["genel"], o["kural"], o["yontem"], o["liste"] = oku("bilgi.json"), genel(d), kural(d), yontem(d), liste(d)
    k = katki_orani(con, OLCUM)
    o["katki"] = k
    o["basabas"] = {ad: {str(c): listeler.basabas(v["gelmeyen"], v["donen"], v["donen_ort"], k, c) for c in KUPONLAR}
                    for ad, v in o["liste"][str(LISTE)].items()}
    s = d.iloc[listeler.sec(d, "sessizlik_x", LISTE)]
    o["kontrol"] = [listeler.kontrol(s.gelmedi, g, 1_000, TOHUM) for g in KONTROL]
    o["iade"] = nedenler.iade(d)
    sehir = dict(con.execute(f"SELECT magaza_id, sehir FROM '{CEKIRDEK.as_posix()}/magaza.parquet'").fetchall())
    o["kapanis"] = {m: {"sehir": sehir[m], "grup": nedenler.kapanis(con, m, t, sehir)} for m, t in KAPANISLAR}
    o["sahne"] = sahne(con, d)
    o["kararlilik"] = oku("kararlilik.json")
    return o


if __name__ == "__main__":
    main(sys.argv[1:] or ["puan", "kararlilik", "olcu"])

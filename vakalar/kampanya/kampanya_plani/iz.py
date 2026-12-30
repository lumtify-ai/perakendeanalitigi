"""Tek kampanyanın izi: aynı dünyada kampanya açıkken ve kapalıyken, hafta hafta ne değişiyor.

İki çift koşulur, yalnız yayımlanan talep akışında:
  lumoda : Lumoda ve bir kategori kampanyası çıkarılmış Lumoda
  kagit  : kategori kampanyasız zincir ve ona `kagit` planının aynı slotu eklenmiş hâli
Kampanya, koşulardan önce yazılı kuralla seçilir (`sec`). Zincir üç bölüme ayrılır: kampanya hücreleri, aynı ürünlerin kampanya dışı
mağazaları ve geri kalan her şey.

    python -m kampanya_plani.iz            # cikti/iz_lumoda.parquet, cikti/iz_kagit.parquet, cikti/iz.json
"""

import json

import numpy as np
import pandas as pd
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.politika import Politikalar
from perakende_veri.v4.takvim import gun_indisi

from kampanya_plani import plan as pl
from kampanya_plani import sabitler as sb
from kampanya_plani import simulasyon, veri

BOLUMLER = ("kampanya_hucreleri", "ayni_urun_diger_magaza", "diger")
OLCULER = ("adet", "ciro", "brut", "kacan", "stok")


def _sec(kamp: pd.DataFrame, ciro: pd.Series) -> str:
    """Karar dönemindeki kategori kampanyalarından, bitişinden sonraki `IZ_BOSLUK_GUN` günde aynı üst kategoride başka kategori kampanyası
    başlamayanlar içinde kampanya dönemi cirosu en yüksek olan."""
    k = kamp[(kamp["tip"] == "kategori") & (kamp["baslangic"] >= pd.Timestamp(sb.KARAR_BAS)) & (kamp["bitis"] <= pd.Timestamp(sb.KARAR_SON))]
    adaylar = []
    for r in k.itertuples():
        sonraki = k[(k["kampanya_id"] != r.kampanya_id) & (k["kapsam_ust_kategori"] == r.kapsam_ust_kategori)
                    & (k["baslangic"] > r.bitis) & (k["baslangic"] <= r.bitis + pd.Timedelta(days=sb.IZ_BOSLUK_GUN))]
        if sonraki.empty:
            adaylar.append((float(ciro.get(r.kampanya_id, 0.0)), r.kampanya_id))
    if not adaylar:
        raise ValueError("iz için uygun kampanya yok")
    return max(adaylar, key=lambda a: (a[0], a[1]))[1]


def sec(con) -> str:
    ciro = con.execute("SELECT kampanya_id::VARCHAR k, SUM(tutar) c FROM satis WHERE kampanya_id IS NOT NULL AND tarih >= ? AND tarih <= ? GROUP BY 1",
                       [pd.Timestamp(sb.KARAR_BAS), pd.Timestamp(sb.KARAR_SON)]).df().set_index("k")["c"]
    return _sec(veri.kampanyalar(con), ciro)


def hafta_no(gun: np.ndarray, g_bas: int, g_bit: int) -> np.ndarray:
    """Kampanya dönemi 0; ondan önceki yedi gün −1, sonraki yedi gün +1."""
    gun = np.asarray(gun)
    return np.where(gun < g_bas, -np.ceil((g_bas - gun) / 7.0), np.where(gun > g_bit, np.ceil((gun - g_bit) / 7.0), 0.0)).astype(int)


def _tablo(w, ham: dict, maske: np.ndarray, g_bas: int, g_bit: int) -> pd.DataFrame:
    hm, ho = np.asarray(w.hucre_magaza), np.asarray(w.hucre_option)
    alis = w.optionlar["alis_fiyati"].to_numpy(dtype=float)
    kamp = maske[hm, ho]
    bolum = np.where(kamp, 0, np.where(maske.any(axis=0)[ho], 1, 2))
    ilk, son = g_bas - 7 * sb.IZ_HAFTA_ONCE, g_bit + 7 * sb.IZ_HAFTA_SONRA
    dizin = pd.MultiIndex.from_product([range(3), range(-sb.IZ_HAFTA_ONCE, sb.IZ_HAFTA_SONRA + 1)], names=["b", "hafta"])
    t = pd.DataFrame(0.0, index=dizin, columns=list(OLCULER))
    s = ham["satis"]
    s = s[(s["gun"] >= ilk) & (s["gun"] <= son)]
    c = s["hucre"].to_numpy()
    g = pd.DataFrame({"b": bolum[c], "hafta": hafta_no(s["gun"].to_numpy(), g_bas, g_bit), "adet": s["adet"].to_numpy(dtype=float), "ciro": s["tutar"].to_numpy(dtype=float)})
    g["brut"] = g["ciro"] - g["adet"] * alis[ho[c]]
    t.loc[:, ["adet", "ciro", "brut"]] = g.groupby(["b", "hafta"])[["adet", "ciro", "brut"]].sum().reindex(dizin, fill_value=0.0).to_numpy()
    k = ham["gizli_kayip"]
    k = k[(k["gun"] >= ilk) & (k["gun"] <= son)]
    g = pd.DataFrame({"b": bolum[k["hucre"].to_numpy()], "hafta": hafta_no(k["gun"].to_numpy(), g_bas, g_bit), "kacan": k["adet"].to_numpy(dtype=float)})
    t["kacan"] = g.groupby(["b", "hafta"])["kacan"].sum().reindex(dizin, fill_value=0.0).to_numpy()
    st = ham["stok"]
    gunler = np.sort(st["gun"].unique())
    for h in range(-sb.IZ_HAFTA_ONCE, sb.IZ_HAFTA_SONRA + 1):
        bitis = g_bas + 7 * h + 6 if h < 0 else g_bit + 7 * h          # haftanın son günü
        uygun = gunler[(gunler <= bitis + 1) & (gunler > bitis - 6)]    # hafta sonunu izleyen sayıma en yakın mağaza stoğu
        if len(uygun):
            q = st[st["gun"] == uygun.max()]
            top = np.bincount(bolum[q["hucre"].to_numpy()], weights=q["adet"].to_numpy(dtype=float), minlength=3)
            for b in range(3):
                t.loc[(b, h), "stok"] = top[b]
        else:
            t.loc[(slice(None), h), "stok"] = np.nan
    t = t.reset_index()
    t["bolum"] = t["b"].map(dict(enumerate(BOLUMLER)))
    return t.drop(columns="b")


def izle(w_kampanyali, w_kampanyasiz, maske: np.ndarray, g_bas: int, g_bit: int) -> pd.DataFrame:
    """İki dünyayı koşar; kol × bölüm × hafta başına adet, ciro, brüt kâr, kaçan satış ve hafta sonu mağaza stoğu."""
    parcalar = []
    for kol, w in (("kampanyali", w_kampanyali), ("kampanyasiz", w_kampanyasiz)):
        ham = simule_et(w, Politikalar())
        parcalar.append(_tablo(w, ham, maske, g_bas, g_bit).assign(kol=kol))
        del ham
    return pd.concat(parcalar, ignore_index=True)[["kol", "bolum", "hafta", *OLCULER]]


def lumoda_maskesi(w, kampanya_id: str) -> np.ndarray:
    """Lumoda kampanyasının hücreleri: kapsam bölgelerinin online olmayan mağazaları × kapsamdaki option'lar."""
    r = w.kampanya[w.kampanya["kampanya_id"].astype(str) == kampanya_id].iloc[0]
    m = w.magazalar["bolge"].isin(r.kapsam_bolge.split(",")).to_numpy() & (w.magazalar["tip"] != "Online").to_numpy()
    o = (w.optionlar["ust_kategori"] == r.kapsam_ust_kategori).to_numpy()
    if r.kapsam_line:
        o &= w.optionlar["line"].isin(r.kapsam_line.split(",")).to_numpy()
    return m[:, None] & o[None, :]


def kos(cift: str) -> tuple[pd.DataFrame, dict]:
    con, w = veri.baglan(), simulasyon.dunya()
    kid = sec(con)
    r = w.kampanya[w.kampanya["kampanya_id"].astype(str) == kid].iloc[0]
    g_bas, g_bit = gun_indisi(r.baslangic), gun_indisi(r.bitis)
    bilgi = {"cift": cift, "kampanya": kid, "baslangic": str(pd.Timestamp(r.baslangic).date()), "bitis": str(pd.Timestamp(r.bitis).date()), "gun": int(g_bit - g_bas + 1)}
    if cift == "lumoda":
        maske = lumoda_maskesi(w, kid)
        t = izle(simulasyon.takvimle(w), simulasyon.takvimle(w, cikar=frozenset({kid})), maske, g_bas, g_bit)
        bilgi.update(kategori=r.kapsam_ust_kategori, line=r.kapsam_line, oran=float(r.oran), magaza=int(maske.any(axis=1).sum()))
    elif cift == "kagit":
        p = simulasyon.planlar()["kagit"]
        p = p[p["slot"] == kid]
        maske = simulasyon.plan_matrisleri(w, p)[0][2] > 0
        kapali = frozenset({"kategori"})
        t = izle(simulasyon.takvimle(w, p, kapali), simulasyon.takvimle(w, None, kapali), maske, g_bas, g_bit)
        slot = next(s for s in pl.slotlar(con) if s.kimlik == kid)
        kt = pl.kagit_tablosu(con, slot, pl.olculen_eps(con), veri.marj(con, sb.OGRENME_SON)).merge(p[["magaza_id", "ust_kategori"]])
        bilgi.update(kategori=p["ust_kategori"].iat[0], line=p["line"].iat[0], oran=float(p["oran"].iat[0]), magaza=int(p["magaza_id"].nunique()),
                     kagit_farki=float(kt["fark"].sum()), taban_liste_ciro=float(kt["liste_ciro"].sum()), ort_eps=float(np.average(kt["eps"], weights=kt["liste_ciro"])))
    else:
        raise ValueError(cift)
    return t, bilgi


def main() -> None:
    bilgiler = []
    for cift in ("lumoda", "kagit"):
        t, bilgi = kos(cift)
        simulasyon.CIKTI.mkdir(parents=True, exist_ok=True)
        t.to_parquet(simulasyon.CIKTI / f"iz_{cift}.parquet", index=False)
        bilgiler.append(bilgi)
        print(bilgi, flush=True)
    (simulasyon.CIKTI / "iz.json").write_text(json.dumps(bilgiler, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

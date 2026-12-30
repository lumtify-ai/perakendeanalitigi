"""Karar dönemindeki kategori kampanyalarının planı: her kampanya için hangi mağaza, hangi kategori, hangi oran.

Kampanyanın tarihi ve süresi Lumoda'nınkidir ("slot"). Kollar yalnız kapsamı ve oranı seçer. Bütün kolların çıktısı aynı biçimde bir
tablodur: slot, baslangic, bitis, magaza_id, ust_kategori, line, oran. Plan, öğrenme döneminin verisinden bir kez kurulur.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from kampanya_plani import esik as es
from kampanya_plani import esneklik
from kampanya_plani import sabitler as sb
from kampanya_plani import veri

SUTUNLAR = ["slot", "baslangic", "bitis", "magaza_id", "ust_kategori", "line", "oran"]


@dataclass(frozen=True)
class Slot:
    kimlik: str
    baslangic: pd.Timestamp
    bitis: pd.Timestamp
    oran: float
    line: str                   # "" = bütün line'lar
    bolgeler: tuple[str, ...]
    magaza_sayisi: int          # kapsam bölgelerindeki aday mağaza sayısı


def adaylar(con) -> pd.DataFrame:
    """Kampanya yapılabilecek mağazalar: online değil, öğrenme dönemi sonunda açık."""
    m, son = veri.magazalar(con), pd.Timestamp(sb.OGRENME_SON)
    acik = (pd.to_datetime(m["acilis_tarihi"]) <= son) & ~(pd.to_datetime(m["kapanis_tarihi"]) <= son)
    return m[(m["tip"] != "Online") & acik].reset_index(drop=True)


def slotlar(con) -> list[Slot]:
    k, ad = veri.kampanyalar(con), adaylar(con)
    k = k[(k["tip"] == "kategori") & (k["baslangic"] >= pd.Timestamp(sb.KARAR_BAS)) & (k["bitis"] <= pd.Timestamp(sb.KARAR_SON))]
    return [Slot(r.kampanya_id, pd.Timestamp(r.baslangic), pd.Timestamp(r.bitis), float(r.oran), r.kapsam_line, tuple(r.kapsam_bolge.split(",")),
                 int(ad["bolge"].isin(r.kapsam_bolge.split(",")).sum())) for r in k.itertuples()]


def _satirlar(slot: Slot, magaza_ids, kategori: str, line: str, oran: float) -> pd.DataFrame:
    return pd.DataFrame({"slot": slot.kimlik, "baslangic": slot.baslangic, "bitis": slot.bitis, "magaza_id": sorted(magaza_ids),
                         "ust_kategori": kategori, "line": line, "oran": oran}, columns=SUTUNLAR)


def _birlestir(parcalar: list[pd.DataFrame]) -> pd.DataFrame:
    dolu = [p for p in parcalar if len(p)]
    return pd.concat(dolu, ignore_index=True) if dolu else pd.DataFrame(columns=SUTUNLAR)


def kural(con, slotlar: list[Slot]) -> pd.DataFrame:
    """Esneklik bilmeyen kural: bir yıl önce aynı hafta zincir stoğu en çok haftalık olan kategori; bölgeler, oran ve line Lumoda'nınki."""
    ad = adaylar(con)
    parcalar = []
    for s in slotlar:
        c = veri.cover(con, s.baslangic).reindex(list(sb.KATEGORILER)).dropna()
        parcalar.append(_satirlar(s, ad.loc[ad["bolge"].isin(s.bolgeler), "magaza_id"], c.idxmax(), s.line, s.oran))
    return _birlestir(parcalar)


def kagit_tablosu(con, slot: Slot, eps: pd.DataFrame, marj: pd.Series) -> pd.DataFrame:
    """Slot için mağaza × kategori: taban liste cirosu, esneklik ve kâğıt üstündeki brüt kâr farkı."""
    ad = adaylar(con)
    t = pd.MultiIndex.from_product([ad["magaza_id"], list(sb.KATEGORILER)], names=["magaza_id", "ust_kategori"]).to_frame(index=False)
    t = t.merge(veri.taban_liste_cirosu(con, slot.baslangic, slot.bitis, slot.line), how="left", on=["magaza_id", "ust_kategori"])
    t = t.merge(eps, how="left", on=["magaza_id", "ust_kategori"], validate="one_to_one")
    if t["eps"].isna().any():
        raise ValueError("esneklik tablosunda eksik mağaza × kategori var")
    t["liste_ciro"] = t["liste_ciro"].fillna(0.0)
    t["fark"] = es.kagit_farki(t["liste_ciro"], t["eps"], slot.oran, t["ust_kategori"].map(marj))
    return t


def kagit(con, slotlar: list[Slot], eps: pd.DataFrame, marj: pd.Series, en_kotu: bool = False) -> pd.DataFrame:
    """Kâğıt hesabı: slotun oranı, line'ı ve mağaza sayısıyla, beklenen brüt kâr farkı en yüksek (en_kotu: en düşük) kategori ve mağazalar."""
    parcalar = []
    for s in slotlar:
        t = kagit_tablosu(con, s, eps, marj)
        en = None
        for k in sb.KATEGORILER:
            q = t[t["ust_kategori"] == k].sort_values(["fark", "magaza_id"], ascending=[en_kotu, True], kind="mergesort").head(s.magaza_sayisi)
            toplam = float(q["fark"].sum())
            if en is None or (toplam < en[0] if en_kotu else toplam > en[0]):
                en = (toplam, k, list(q["magaza_id"]))
        parcalar.append(_satirlar(s, en[2], en[1], s.line, s.oran))
    return _birlestir(parcalar)


def esik(con, slotlar: list[Slot], eps: pd.DataFrame, marj: pd.Series, pay: float = sb.ESIK_PAYI) -> pd.DataFrame:
    """Yalnız esnekliği kâr eşiğini `pay` kadar aşan mağaza × kategori hücreleri; bütün line'lar, `ESIK_ORAN` oranı. Hücre yoksa plan boştur."""
    ad = set(adaylar(con)["magaza_id"])
    e = eps[eps["magaza_id"].isin(ad)].copy()
    e["sinir"] = es.kar_esigi(sb.ESIK_ORAN, e["ust_kategori"].map(marj).to_numpy()) + pay
    gecen = e[e["eps"] >= e["sinir"]]
    parcalar = [_satirlar(s, q["magaza_id"], k, "", sb.ESIK_ORAN) for s in slotlar for k, q in gecen.groupby("ust_kategori", sort=True)]
    return _birlestir(parcalar)


def olculen_eps(con) -> pd.DataFrame:
    """Aday mağazalar × kategoriler için ölçülen esneklik (öğrenme dönemi)."""
    return esneklik.olc(esneklik.gozlemler(con)).hucre(list(adaylar(con)["magaza_id"]))


def kur(kol: str, con, eps: pd.DataFrame | None = None) -> pd.DataFrame | None:
    """Kolun planı. Kontrol kolları için None. Kâhin kolları esnekliği dışarıdan (`eps`) alır; öbürleri kendileri ölçer."""
    if kol not in sb.PLANLI:
        return None
    sl = slotlar(con)
    if kol == "kural":
        return kural(con, sl)
    if kol in sb.KAHIN:
        if eps is None:
            raise ValueError(f"{kol}: gerçek esneklik tablosu verilmeli")
    else:
        eps = olculen_eps(con)
    m = veri.marj(con, sb.OGRENME_SON)
    if kol in ("esik", "esik_kahin"):
        return esik(con, sl, eps, m)
    if kol == "esik_genis":
        return esik(con, sl, eps, m, pay=sb.ESIK_PAYI_GENIS)
    return kagit(con, sl, eps, m, en_kotu=(kol == "ters"))


def ozet(plan: pd.DataFrame | None) -> list[dict]:
    """Planın okunur özeti: slot başına kategoriler, mağaza sayısı, hücre sayısı, oran."""
    if plan is None or plan.empty:
        return []
    return [{"slot": s, "baslangic": str(q["baslangic"].iat[0].date()), "bitis": str(q["bitis"].iat[0].date()), "kategoriler": sorted(q["ust_kategori"].unique()),
             "line": q["line"].iat[0], "oran": float(q["oran"].iat[0]), "magaza": int(q["magaza_id"].nunique()), "hucre": int(len(q))}
            for s, q in plan.groupby("slot", sort=False)]

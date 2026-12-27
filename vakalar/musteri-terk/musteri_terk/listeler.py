"""Arama listeleri (spec §3) ve listeden çıkan para (spec §4.3, §4.4). Hakemi okumaz; hakem sütunları varsa yalnız sayar."""

from __future__ import annotations

import numpy as np
import pandas as pd

#: ad → raporda ve demoda görünen sözlü karşılığı
LISTE_ADI = {
    "kural_uzun": "180+ gün, en uzun sessizden",
    "kural_harcama": "180+ gün, en çok harcayandan",
    "esik120_harcama": "120+ gün, en çok harcayandan",
    "esik90_harcama": "90+ gün, en çok harcayandan",
    "harcama": "yalnız harcama",
    "agac": "yalnız olasılık (ağaç)",
    "sessizlik_x": "sessizlik x harcama",
    "ritim_x": "ritim x harcama",
    "olasilik_x": "klasik model x harcama",
    "lojistik_x": "lojistik x harcama",
    "agac_x": "ağaç x harcama",
    "bilen_x": "sonucu bilen",
}


def puan(d: pd.DataFrame, ad: str) -> np.ndarray:
    """Listenin sıralama puanı; büyük olan önce. Listeye giremeyen −inf."""
    net, s = d.net.to_numpy(float), d.sessizlik.to_numpy(float)
    if ad == "kural_uzun":
        return np.where(s >= 180, s, -np.inf)
    if ad == "kural_harcama":
        return np.where(s >= 180, net, -np.inf)
    if ad.startswith("esik"):
        return np.where(s >= int(ad[4:].split("_")[0]), net, -np.inf)
    if ad == "harcama":
        return net
    if ad == "agac":
        return d.agac.to_numpy(float)
    y = ad.removesuffix("_x")
    carpan = d.gelmedi.to_numpy(float) if y == "bilen" else d[y].to_numpy(float)
    return carpan * net


def sec(d: pd.DataFrame, ad: str, n: int) -> np.ndarray:
    """İlk n müşterinin satır konumları. Eşitlikte küçük müşteri numarası önce (`d`, `no` sırasında)."""
    p = puan(d, ad)
    i = np.argsort(-p, kind="stable")[:n]
    return i[np.isfinite(p[i])]


def olc(d: pd.DataFrame, i: np.ndarray) -> dict:
    s = d.iloc[i]
    g, k = s[s.gelmedi == 1], s[s.gelmedi == 0]
    o = {"kisi": len(s), "gelmeyen": len(g), "gelmeyen_net": float(g.net.sum()), "donen": len(k),
         "donen_sonra": float(k.sonra_net.sum()), "donen_ort": float(k.sonra_net.mean()) if len(k) else 0.0,
         "sessizlik": float(s.sessizlik.median()), "ziyaret": float(s.ziyaret.mean())}
    if "birakti" in s:
        b, y = s.birakti.to_numpy(bool), s.birakacak.to_numpy(bool)
        gm, kartsiz = s.gelmedi.to_numpy(bool), s.kartsiz_geldi.to_numpy(bool)
        o |= {"h_birakti": int(b.sum()), "h_birakti_net": float(s.net[b].sum()),
              "h_gelmedi_birakacak": int((gm & ~b & y).sum()), "h_gelmedi_kaldi": int((gm & ~b & ~y).sum()),
              "h_gelmedi_kartsiz": int((gm & kartsiz).sum())}
    return o


def basabas(gelmeyen: int, donen: int, donus_neti: float, katki: float, kupon: float) -> float:
    """Kampanyanın kendini ödemesi için gelmeyecek müşterilerin yüzde kaçının dönmesi gerekir.

    Kupon kendiliğinden dönecek olana da gider (donen · kupon boşa); dönen her ek müşteri donus_neti · katki − kupon bırakır.
    """
    kazanc = donus_neti * katki - kupon
    return float("inf") if kazanc <= 0 or not gelmeyen else donen * kupon / (gelmeyen * kazanc)


def kontrol(gelmedi: np.ndarray, grup: int, cekilis: int, tohum: int) -> dict:
    """Listeden rastgele ayrılan `grup` kişinin dönme payı: kampanya yokken bile ne kadar oynar."""
    donen = 1 - np.asarray(gelmedi, float)
    r = np.random.default_rng(tohum)
    p = np.array([(lambda j: donen[j].mean() - (donen.sum() - donen[j].sum()) / (len(donen) - grup))(
        r.choice(len(donen), grup, replace=False)) for _ in range(cekilis)])
    return {"pay": float(donen.mean()), "grup": grup, "cekilis": cekilis, "alt": float(np.quantile(p, .025)),
            "ust": float(np.quantile(p, .975))}

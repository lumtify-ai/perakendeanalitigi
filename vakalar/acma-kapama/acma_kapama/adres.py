"""Transferin öteki ucu: açılışta malı kim verdi, kapanışta mal nereye gitti. Önbellekteki koşuların sevkiyatından okur.

    python -m acma_kapama.adres          # cikti/adres.json
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from acma_kapama import sabitler as sb
from acma_kapama import simulasyon as sim
from acma_kapama.oyun import ACILIS_KOLLARI, KAPANIS_KOLLARI

HEDEF = Path(__file__).resolve().parents[1] / "cikti" / "adres.json"


def adres(w, olay: sb.Olay, sevkiyat: pd.DataFrame) -> dict:
    """Olay günü taşınan sezonluk adet, öteki uca göre."""
    m = sim.magaza_indisi(w, olay.magaza)
    acilis = olay.tur == "acilis"
    s = sevkiyat[(sevkiyat["tip"].astype(str) == ("acilis_transferi" if acilis else "kapanis_transferi"))
                 & (sevkiyat["hedef" if acilis else "kaynak"] == m)]
    s = s[w.optionlar["sezonluk"].to_numpy(dtype=bool)[w.sku_option[s["sku"].to_numpy()]]]
    uc, adet = s["kaynak" if acilis else "hedef"].to_numpy(), s["adet"].to_numpy()
    il, tip = w.magazalar["sehir"].to_numpy(), w.magazalar["tip"].to_numpy()
    mag = uc >= 0
    outlet = mag & (tip[uc] == "Outlet")
    ist = mag & (il[uc] == "İstanbul")
    # Mağazalardan istenen SKU'lardan hangileri depoda da vardı: kararı izleyen hafta depo onları herhangi bir mağazaya gönderdi
    gun = int(s["gun"].iloc[0]) if len(s) else 0
    v = sevkiyat[(sevkiyat["kaynak"] < 0) & (sevkiyat["hedef"] >= 0) & (sevkiyat["gun"] > gun) & (sevkiyat["gun"] <= gun + 7)]
    depoda_da = mag & np.isin(s["sku"].to_numpy(), v["sku"].to_numpy())
    paylar = np.bincount(uc[mag], weights=adet[mag], minlength=len(w.magazalar)).astype(int)
    sira = [i for i in np.argsort(-paylar, kind="stable")[:6] if paylar[i] > 0]
    return {"depo": int(adet[~mag].sum()), "magaza": int(adet[mag & ~outlet].sum()), "outlet": int(adet[outlet].sum()),
            "istanbul": int(adet[ist].sum()), "depoda_da": int(adet[depoda_da].sum()), "en_cok": [[w.magazalar["ad"].iloc[i], int(paylar[i])] for i in sira]}


def sezon_basi(w, olay: sb.Olay) -> dict:
    """Açılış günü rafta olabilecek sezonluk option'lar: kaçı bir ay içinde çıkıyor, en erken ve en geç çıkışa kaç gün."""
    m, d = sim.magaza_indisi(w, olay.magaza), sim.olay_gunu(w, olay)
    c = (w.hucre_magaza == m) & ~w.hucre_outlet_akisi
    o = np.unique(w.hucre_option[c])
    t = w.optionlar.iloc[o]
    t = t[t["sezonluk"].astype(bool) & (t["lansman_gun"] <= d) & (t["cikis_gun"] > d)]
    kalan = t["cikis_gun"].to_numpy() - d
    return {"option": len(t), "bir_ayda_cikan": int((kalan <= 28).sum()), "en_erken": int(kalan.min()), "en_gec": int(kalan.max())}


def main() -> None:
    w = sim.dunya()
    sonuc = {"kod": sim.kod_ozeti(), "satirlar": [], "sezon_basi": {}}
    for o in sb.OLAYLAR.values():
        if o.tur == "acilis":
            sonuc["sezon_basi"][o.magaza] = sezon_basi(w, o)
        for kol in ACILIS_KOLLARI if o.tur == "acilis" else KAPANIS_KOLLARI:
            for y in sb.YOLLAR:
                p = list(sim.KOSULAR.glob(f"{o.magaza}_{kol}_y{y}_*"))
                if not p:
                    continue          # sezon başı açılışların bütün kolları koşulmaz
                if len(p) > 1:
                    raise RuntimeError(f"{o.magaza} {kol} y{y}: birden çok koşu, eskisini silin: {p}")
                sonuc["satirlar"].append({"olay": o.magaza, "kol": kol, "yol": y, **adres(w, o, pd.read_parquet(p[0] / "sevkiyat.parquet"))})
    HEDEF.write_text(json.dumps(sonuc, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Teslimat ve magaza cikisli akislar.

Teslimat = (cikis `tarih`, `hedef`) basina `kaynak = 'DEPO'` olan butun
yayimlanan `sevkiyat` satirlarinin toplami. Magaza cikisli akislar
(`kaynak != 'DEPO'`) rotalanmaz; yalniz parsiyel maliyetle gosterilir.
Yayimlanan hicbir sey degismez, hicbir satir dusmez.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .fizik import lumoda_kolile
from .girdi import Girdi
from .tasima import parsiyel_tl, transit_gun

TIPLER = ("replenishment", "ilk_dagitim", "acilis_transferi", "outlet_akisi")


def _satir_fizigi(sev: pd.DataFrame, fizik: pd.DataFrame) -> pd.DataFrame:
    """Satira adet x birim hacim ve agirlik ekler (eksik urun hata verir)."""
    f = fizik.set_index("urun_id")
    hacim = sev.urun_id.map(f.hacim_dm3)
    agirlik = sev.urun_id.map(f.agirlik_kg)
    if hacim.isna().any() or agirlik.isna().any():
        eksik = sorted(sev.urun_id[hacim.isna()].unique())[:5]
        raise ValueError(f"fizigi olmayan urun_id: {eksik}")
    return sev.assign(
        hacim_dm3=sev.adet.to_numpy(float) * hacim.to_numpy(float),
        agirlik_kg=sev.adet.to_numpy(float) * agirlik.to_numpy(float),
    )


def teslimat_uret(
    g: Girdi, fizik: pd.DataFrame, mesafe: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """`(teslimat, teslimat_satiri)`. Varis yayimlandiysa o; bos kalirsa planlanan
    `tarih + transit_gun(hava_km)` ve `varis_yayimli = False`."""
    sev = g.sevkiyat[g.sevkiyat.kaynak == "DEPO"]
    sev = _satir_fizigi(sev, fizik)
    # kimlikler acik siralamayla verilir
    anahtar = sev.sort_values(["tarih", "hedef"], kind="stable")
    grup = anahtar.groupby(["tarih", "hedef"], sort=True)

    t = grup.agg(
        varis_yayimlanan=("varis_tarihi", "max"),
        adet=("adet", "sum"),
        hacim_dm3=("hacim_dm3", "sum"),
        agirlik_kg=("agirlik_kg", "sum"),
    ).reset_index()
    # ayni (tarih, hedef) icinde en fazla bir varis tarihi vardir
    if (grup.varis_tarihi.nunique() > 1).any():
        raise ValueError("ayni (tarih, hedef) icin birden fazla yayimlanan varis_tarihi")

    tip_adet = (
        anahtar.pivot_table(index=["tarih", "hedef"], columns="tip", values="adet",
                            aggfunc="sum", fill_value=0)
        .reindex(columns=list(TIPLER), fill_value=0)
        .add_prefix("adet_")
        .reset_index()
    )
    bilinmeyen = set(anahtar.tip.unique()) - set(TIPLER)
    if bilinmeyen:
        raise ValueError(f"depo cikisli bilinmeyen tip: {sorted(bilinmeyen)}")
    t = t.merge(tip_adet, on=["tarih", "hedef"], how="left")

    satir_sayisi = anahtar.groupby(["tarih", "hedef"]).urun_id.nunique().rename("satir").reset_index()
    t = t.merge(satir_sayisi, on=["tarih", "hedef"], how="left")

    depo = mesafe[mesafe.kaynak == "DEPO"].set_index("hedef").hava_km
    hava = t.hedef.map(depo)
    if hava.isna().any():
        raise ValueError(f"mesafede olmayan hedef: {sorted(t.hedef[hava.isna()].unique())[:5]}")
    planli = t.tarih + pd.to_timedelta(transit_gun(hava.to_numpy()), unit="D")
    t["varis_yayimli"] = t.varis_yayimlanan.notna()
    t["varis_tarihi"] = t.varis_yayimlanan.where(t.varis_yayimli, planli)
    t["koli"], t["palet"] = lumoda_kolile(t.hacim_dm3.to_numpy(), t.agirlik_kg.to_numpy())
    t.insert(0, "teslimat_id", [f"T{i:06d}" for i in range(len(t))])
    t = t[[
        "teslimat_id", "tarih", "varis_tarihi", "varis_yayimli", "hedef",
        *[f"adet_{x}" for x in TIPLER], "adet", "satir",
        "hacim_dm3", "agirlik_kg", "koli", "palet",
    ]]

    # teslimat_satiri: ayni teslimatta ayni urunun tipleri toplanir
    ts = (
        anahtar.groupby(["tarih", "hedef", "urun_id"], sort=True).adet.sum().reset_index()
        .merge(t[["teslimat_id", "tarih", "hedef"]], on=["tarih", "hedef"], how="left")
    )
    ts = ts[["teslimat_id", "urun_id", "adet"]].sort_values(["teslimat_id", "urun_id"], kind="stable")
    return t, ts.reset_index(drop=True)


def magaza_akisi_uret(g: Girdi, fizik: pd.DataFrame, mesafe: pd.DataFrame) -> pd.DataFrame:
    """`kaynak != 'DEPO'` akislari `(tarih, kaynak, hedef, tip)` basina. `km` yol km'si,
    `parsiyel_tl = parsiyel_tl(palet, km)`. `varis_tarihi` yayimlandigi gibi (bos olabilir)."""
    sev = g.sevkiyat[g.sevkiyat.kaynak != "DEPO"]
    sev = _satir_fizigi(sev, fizik)
    anahtar = ["tarih", "kaynak", "hedef", "tip"]
    a = (
        sev.groupby(anahtar, sort=True)
        .agg(varis_tarihi=("varis_tarihi", "max"), adet=("adet", "sum"),
             hacim_dm3=("hacim_dm3", "sum"), agirlik_kg=("agirlik_kg", "sum"))
        .reset_index()
    )
    a["koli"], a["palet"] = lumoda_kolile(a.hacim_dm3.to_numpy(), a.agirlik_kg.to_numpy())
    yol = mesafe.set_index(["kaynak", "hedef"]).km
    km = yol.reindex(pd.MultiIndex.from_frame(a[["kaynak", "hedef"]])).to_numpy()
    if np.isnan(km).any():
        raise ValueError("mesafede olmayan kaynak-hedef cifti")
    a["km"] = km
    a["parsiyel_tl"] = parsiyel_tl(a.palet.to_numpy(), km)
    a.insert(0, "akis_id", [f"A{i:06d}" for i in range(len(a))])
    return a[["akis_id", "tarih", "varis_tarihi", "kaynak", "hedef", "tip",
              "adet", "hacim_dm3", "agirlik_kg", "koli", "palet", "km", "parsiyel_tl"]]


def _kapali_araliklar(g: Girdi) -> pd.DataFrame:
    """Magaza basina kapali `[bas, bit)` araliklar: acilistan once, kapanistan sonra,
    tadilat. `bas`/`bit` bos olabilir (sinirsiz)."""
    m = g.magaza[g.magaza.magaza_id != "ONL"]
    o = g.magaza_olay
    ac = o[o.olay == "acilis"].set_index("magaza_id").olay_tarihi
    kap = o[o.olay == "kapanis"].set_index("magaza_id").olay_tarihi
    satir = []
    for mid, acilis, kapanis in zip(m.magaza_id, m.acilis_tarihi, m.kapanis_tarihi):
        acilis = ac.get(mid, acilis)
        kapanis = kap.get(mid, kapanis)
        if pd.notna(acilis):
            satir.append((mid, pd.NaT, acilis, "acilistan_once"))
        if pd.notna(kapanis):
            satir.append((mid, kapanis, pd.NaT, "kapanistan_sonra"))
    for r in o[o.olay == "tadilat"].itertuples():
        satir.append((r.magaza_id, r.olay_tarihi, r.bitis_tarihi, "tadilat"))
    return pd.DataFrame(satir, columns=["magaza_id", "bas", "bit", "neden"])


def tutarlilik_raporu(g: Girdi, teslimat: pd.DataFrame, magaza_akisi: pd.DataFrame) -> dict:
    """Bulgu raporu; hicbir satir dusmez.

    - `varisi_yayimlanmamis`: planlanan varisli teslimat sayisi.
    - `kapali_magazaya`: `varis_tarihi` magazanin kapali oldugu bir gune dusen teslimatlar
      (`sayi`, `teslimat_id`, `neden` ve `tip` dagilimi).
    - `adet_farki`: yayimlanan sevkiyatla teslimat + magaza akisi arasindaki fark (0 olmali).
    """
    kapali = _kapali_araliklar(g)
    t = teslimat[["teslimat_id", "hedef", "varis_tarihi", *[f"adet_{x}" for x in TIPLER]]]
    j = t.merge(kapali, left_on="hedef", right_on="magaza_id", how="inner")
    ic = ((j.bas.isna() | (j.varis_tarihi >= j.bas)) & (j.bit.isna() | (j.varis_tarihi < j.bit)))
    j = j[ic]
    kimlik = sorted(j.teslimat_id.unique())
    tip_say = {x: int(((j.drop_duplicates("teslimat_id")[f"adet_{x}"]) > 0).sum()) for x in TIPLER}

    s = g.sevkiyat
    depo = s[s.kaynak == "DEPO"]
    fark = {"toplam": int(teslimat.adet.sum() + magaza_akisi.adet.sum() - s.adet.sum())}
    for tip in TIPLER:
        fark[tip] = int(teslimat[f"adet_{tip}"].sum() - depo.loc[depo.tip == tip, "adet"].sum())
    fark["magaza_akisi"] = int(magaza_akisi.adet.sum() - s.loc[s.kaynak != "DEPO", "adet"].sum())
    return {
        "varisi_yayimlanmamis": int((~teslimat.varis_yayimli).sum()),
        "kapali_magazaya": {
            "sayi": len(kimlik),
            "teslimat_id": kimlik,
            "neden": j.drop_duplicates(["teslimat_id", "neden"]).neden.value_counts().to_dict(),
            "tip": tip_say,
        },
        "adet_farki": fark,
    }

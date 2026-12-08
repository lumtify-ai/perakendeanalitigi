"""Plan denetimi (Review Focus 1): geçersiz plan ölçülmeden reddedilir.

Kapasiteyi aşan ya da kuralı çiğneyen bir plan sessizce ölçülürse ucuz görünür. `plan_denetle`
deterministik ihlalleri planda yakalar ve `GecersizPlan` verir. Nedenler (`GecersizPlan.nedenler`
anahtarları):

- `kapsama`: girdinin bir teslimatının payları toplamı 1 değil ya da planda girdide olmayan
  teslimat var;
- `kapasite`: rotanın palet, hacim ya da ağırlık yükü tipinin kapasitesini aşıyor;
- `tip`: rota tipi duraklarının en küçük `max_arac_tipi`'sini aşıyor (ya da bilinmeyen tip);
- `cikis`: rotanın kalkışı boş ya da `DEPO_HAZIR_DK`'dan önce;
- `kaynak`: satır `DEPO` dışından çıkıyor;
- `tek_tip`: rotada birden çok araç tipi.

Rotanın tipi ilk durağının (sıra) tipidir; kapasite ve tip onunla sınanır. Mesaj nedeni, sayıyı ve
ilk 5 rotayı (`tarih/rota_no`; kapsamada teslimat_id) taşır.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import DEPO_HAZIR_DK

from . import zaman
from .girdi import KolGirdisi
from .sabitler import DEPO, EPS, PARSIYEL

ILK = 5


class GecersizPlan(ValueError):
    """Ölçülmemesi gereken plan. `nedenler`: neden → açıklama."""

    def __init__(self, nedenler: dict[str, str]):
        self.nedenler = dict(nedenler)
        super().__init__("geçersiz plan: " + "; ".join(f"{k}: {v}" for k, v in self.nedenler.items()))


def _rotalar(anahtar) -> str:
    a = list(anahtar)
    return f"{len(a)} rota, ilk {min(len(a), ILK)}: " + ", ".join(
        f"{pd.Timestamp(t).date()}/{int(r)}" for t, r in a[:ILK])


def plan_denetle(plan: pd.DataFrame, g: KolGirdisi) -> None:
    """Plan geçerliyse `None`; değilse bütün nedenleriyle `GecersizPlan`."""
    b = zaman.baglam(g)
    p = plan.reset_index(drop=True).copy()
    p["tarih"] = pd.to_datetime(p.tarih).dt.normalize()
    p["pay"] = p["pay"].astype(float) if "pay" in p else 1.0
    nedenler: dict[str, str] = {}

    gerekli = pd.Index(g.teslimat.teslimat_id)
    toplam = p.groupby("teslimat_id").pay.sum()
    toplam = toplam.reindex(gerekli.union(toplam.index), fill_value=0.0)
    kotu = toplam.index[((toplam - 1).abs() > EPS) | ~toplam.index.isin(gerekli)]
    if len(kotu):
        nedenler["kapsama"] = (f"payları toplamı 1 olmayan ya da girdide olmayan {len(kotu)} teslimat, "
                               f"ilk {min(len(kotu), ILK)}: {list(map(str, kotu[:ILK]))}")

    disari = p[p.kaynak != DEPO]
    if len(disari):
        nedenler["kaynak"] = f"{DEPO} dışından çıkan satır; " + _rotalar(
            disari.drop_duplicates(["tarih", "rota_no"])[["tarih", "rota_no"]].itertuples(index=False))

    r = p[p.arac_tipi != PARSIYEL].sort_values(["tarih", "rota_no", "sira"], kind="stable")
    if len(r):
        tes = [b.teslimat.get(t) for t in r.teslimat_id]
        r = r.assign(
            palet=r.pay * [x.palet if x else 0.0 for x in tes],
            hacim=r.pay * [x.hacim_dm3 if x else 0.0 for x in tes],
            agirlik=r.pay * [x.agirlik_kg if x else 0.0 for x in tes],
            ust=[b.max_tip[x.hedef_no] if x else np.inf for x in tes])  # bilinmeyeni kapsama yakalar
        gr = r.groupby(["tarih", "rota_no"], sort=True)
        rota = gr.agg(tip=("arac_tipi", "first"), tip_sayisi=("arac_tipi", "nunique"),
                      palet=("palet", "sum"), hacim=("hacim", "sum"),
                      agirlik=("agirlik", "sum"), ust=("ust", "min"))
        rota["cikis"] = gr.cikis_dk.nth(0).to_numpy()  # ilk durağın kalkışı

        cok = rota.index[rota.tip_sayisi > 1]
        if len(cok):
            nedenler["tek_tip"] = "birden çok araç tipi; " + _rotalar(cok)

        a = [b.arac.get(t) for t in rota.tip]
        tanimsiz = np.array([x is None for x in a])
        kap = np.array([x.kapasite if x else [np.inf] * 3 for x in a])
        asim = ((rota[["palet", "hacim", "agirlik"]].to_numpy() > kap + EPS).any(axis=1))
        if asim.any():
            nedenler["kapasite"] = "palet, hacim ya da ağırlık kapasiteyi aşıyor; " + _rotalar(rota.index[asim])

        sira = np.array([x.sira if x else -1 for x in a])
        buyuk = tanimsiz | (sira > rota.ust.to_numpy())
        if buyuk.any():
            nedenler["tip"] = "tip durakların en küçük max_arac_tipi'sini aşıyor; " + _rotalar(rota.index[buyuk])

        erken = rota.cikis.isna() | (rota.cikis < DEPO_HAZIR_DK - EPS)
        if erken.any():
            nedenler["cikis"] = (f"kalkış boş ya da depo hazır saatinden ({DEPO_HAZIR_DK} dk) önce; "
                                 + _rotalar(rota.index[erken]))

    if nedenler:
        raise GecersizPlan(nedenler)

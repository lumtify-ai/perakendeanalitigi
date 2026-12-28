"""Duyarlılık: tekrar sipariş de tedarikçinin sezonluk kapasitesinden yer. İlk sonuçlar görüldükten sonra, bağımsız incelemenin
sorusu üzerine eklendi; manşet değildir.

Üreteçte ve ana koşularda kapasite yalnız ilk siparişi sınırlar. Burada her karar option'ının tekrar siparişi, tedarikçisinin o
sezonda ilk siparişlerden artan kapasitesiyle kırpılır (artan, en az sipariş adedinin altındaysa verilmez). Kural bütün kollarda, Lumoda'da
da aynıdır. `toplam_pay`: siparişleri dağıtırken beklenen tekrar siparişe (kapanmış sezonda menşe × dalga başına RPT ÷ ilk alım) baştan yer ayıran toplam bedel.

    python -m tedarikci_performans.kapasite [--yol 0 --yol 1] [--kol toplam]
"""

import argparse
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.politika import LumodaRPT, Politikalar

from tedarikci_performans import oyun, secim
from tedarikci_performans import sabitler as sb
from tedarikci_performans import simulasyon as sim

KOSULAR = oyun.CIKTI / "kosular_kapasite"
# kol → (atama, uzağa tekrar sipariş açık mı)
KOLLAR = {"lumoda": ("lumoda", True), "lumoda_rptsiz": ("lumoda", False), "genis_rptsiz": ("genis", False), "toplam": ("toplam", True), "toplam_pay": ("toplam_pay", True)}


class KapasiteliRPT:
    def __init__(self, w, uzaga_rpt: bool):
        self.ic = LumodaRPT() if uzaga_rpt else sim.UzagaRptYok(w)
        self.karar, self.ted = sim.karar_optionlari(w), w.tedarikci_idx
        self.sezon, _ = pd.factorize(w.optionlar["sezon_kodu"])
        self.moq = w.tedarikciler["moq_option"].to_numpy()
        kap = w.gizli_tedarikci["kapasite_sezon_adet"].to_numpy()
        ilk = np.zeros((self.sezon.max() + 1, len(kap)))
        for x in w.ilk_siparisler:
            if self.karar[x["option"]]:
                ilk[self.sezon[x["option"]], self.ted[x["option"]]] += x["adetler"].sum()
        self.kalan = np.maximum(kap - ilk, 0).astype(np.int64)

    def __call__(self, g) -> dict:
        r = {}
        for o, a in sorted(self.ic(g).items()):
            if self.karar[o]:
                y = (self.sezon[o], self.ted[o])
                a = min(int(np.sum(a)), int(self.kalan[y]) // 10 * 10)
                if a < self.moq[self.ted[o]]:
                    continue
                self.kalan[y] -= a
            r[o] = a
        return r


def beklenen_rpt(b: secim.Bilgi, opt: pd.DataFrame) -> np.ndarray:
    """[n, S] ilk alımın adedine oranla beklenen tekrar sipariş (karar gününden önce kapanmış sezondan)."""
    g = b.rpt.groupby(["mense", "dalga"])[["rpt", "ilk"]].sum()
    d = (g["rpt"] / g["ilk"]).unstack("dalga").reindex(b.ted["mense"]).fillna(0.0)
    return np.where((opt["line"] == "Collection").to_numpy()[:, None], d[opt["dalga"]].to_numpy().T, 0.0)


def pay_ayiran_atama() -> np.ndarray:
    w, b = sim.lumoda_dunyasi(), oyun.bilgi()
    karar = sim.karar_optionlari(w)
    opt, urun, talep = oyun.girdi()
    yer = Path(str(oyun._atama_yeri("toplam_pay")).replace(".npy", f"_{_ozet()}.npy"))
    if not yer.exists():
        a = w.tedarikci_idx.copy()
        a[karar] = ata_yuklu(secim.kol_bedeli("toplam", b, opt), urun * talep, talep[:, None] * (1 + beklenen_rpt(b, opt)), opt["sezon_kodu"].to_numpy(),
                             w.gizli_tedarikci["kapasite_sezon_adet"].to_numpy(), w.tedarikci_idx[karar])
        np.save(yer, a)
    return np.load(yer)


def ata_yuklu(c, deger, yuk, sezon, kapasite, lumoda) -> np.ndarray:
    """`secim.ata` gibi, ama yük tedarikçiye göre değişir: [n, S]."""
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_array

    secilen, S = lumoda.copy(), c.shape[1]
    for z in np.unique(sezon):
        i = np.flatnonzero(sezon == z)
        r = np.arange(len(i))
        cz = np.where(np.isfinite(c[i]), c[i], np.inf)
        cz[r, lumoda[i]] = np.where(np.isfinite(cz[r, lumoda[i]]), cz[r, lumoda[i]], 1e3)
        a, s = np.nonzero(np.isfinite(cz))
        k, y = np.arange(len(a)), yuk[i]
        kap = np.maximum(kapasite, np.bincount(lumoda[i], weights=y[r, lumoda[i]], minlength=S))
        olcek = y.mean()
        m = milp((deger[i][a] / deger[i].mean()) * cz[a, s], integrality=np.ones(len(a)), bounds=Bounds(0, 1), constraints=[
            LinearConstraint(coo_array((np.ones(len(a)), (a, k)), shape=(len(i), len(a))), 1, 1),
            LinearConstraint(coo_array((y[a, s] / olcek, (s, k)), shape=(S, len(a))), -np.inf, kap / olcek)],
            options={"mip_rel_gap": 1e-3, "node_limit": 2000})
        if m.x is None:
            raise RuntimeError(f"{z}: atama çözülemedi ({m.message})")
        sec = m.x > 0.5
        secilen[i[a[sec]]] = s[sec]
    return secilen


def _ozet() -> str:
    return hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]


def atama(ad: str) -> np.ndarray | None:
    return None if ad == "lumoda" else pay_ayiran_atama() if ad == "toplam_pay" else oyun.atama(ad)


def kos(kol: str, yol: int) -> pd.DataFrame:
    ad, uzaga = KOLLAR[kol]
    a = atama(ad)
    h = hashlib.sha256((_ozet() + sim.kod_ozeti() + str(yol)).encode() + (b"" if a is None else a.astype(np.int64).tobytes())).hexdigest()[:16]
    yer = KOSULAR / f"{kol}_y{yol}_{h}.parquet"
    if not yer.exists():
        w = sim.dunya(a, yol)
        d = sim.ozet(w, simule_et(w, Politikalar(rpt=KapasiteliRPT(w, uzaga)), talep_tohumu=sim.talep_tohumu(yol)))
        yer.parent.mkdir(parents=True, exist_ok=True)
        gecici = yer.with_suffix(".tmp")
        d.to_parquet(gecici, index=False)
        gecici.replace(yer)
        print(f"y{yol} {kol}", flush=True)
    return pd.read_parquet(yer)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--yol", type=int, action="append")
    p.add_argument("--kol", action="append")
    a = p.parse_args()
    for kol in a.kol or KOLLAR:
        for y in a.yol or sb.YOLLAR:
            kos(kol, y)


if __name__ == "__main__":
    main()

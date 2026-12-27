"""Seçim: her karar option'ına bir tedarikçi. Bedel tablosu [option, tedarikçi] + kapasite → tamsayılı program.

Toplam bedel (ürünün 1 TL'lik değeri başına):

    adil fiyat ÷ (1 − hatalı oranı)  +  gecikme × gün başına kayıp  −  tekrar siparişin geçmişteki getirisi (menşe × dalga)

Kural yalnız karar gününden önceki yayımlanan kayıtları ve planlamacının bildiklerini (kapasite, plan, takvim) görür.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_array

from tedarikci_performans import sabitler as sb
from tedarikci_performans import veri
from tedarikci_performans.karne import AdilFiyat, ham_fiyat, karne, puan, uzman

KOLLAR = ("ham", "puan", "dar", "genis", "toplam", "toplam_dar", "yerli")      # yayımlanan bilgiyle
MANSET = "toplam"


@dataclass
class Bilgi:
    """Karar günü bilinenler."""

    ted: pd.DataFrame
    karne: pd.DataFrame
    fiyat: AdilFiyat
    modeller: pd.DataFrame
    rpt: pd.DataFrame
    hiz: pd.DataFrame        # [menşe × dalga] tekrar siparişin net kazancı ÷ ilk alım tutarı
    gec: float               # geç kalan gün başına, aynı ölçekte kayıp (üst sınır)


def hizin_degeri(r: pd.DataFrame) -> pd.DataFrame:
    """[menşe × dalga] Σ(tekrar siparişin getirisi − alışı) ÷ Σ ilk alım tutarı. Tekrar siparişi olmayan option paydadadır."""
    d = r.assign(kazanc=r["ek_adet"] * r["ek_fiyat"] - r["rpt"] * r["alis"], ilk_tutar=r["ilk"] * r["alis"])
    g = d.groupby(["mense", "dalga"])[["kazanc", "ilk_tutar"]].sum()
    return (g["kazanc"] / g["ilk_tutar"]).unstack("dalga")


def ogren(con, T: str = sb.KARAR_TARIHI) -> Bilgi:
    ted, t, m = veri.tedarikciler(con), veri.teslimler(con, T), veri.modeller(con, T)
    r = veri.rpt_gecmisi(con, T)
    return Bilgi(ted, karne(t, ted), AdilFiyat(m, ted), m, r, hizin_degeri(r), veri.indirimin_bedeli(con, T)["gun_basina"])


def hiz_tablosu(b: "Bilgi", opt: pd.DataFrame) -> np.ndarray:
    """[n, S] tekrar siparişin beklenen getirisi, ilk alımın 1 TL'si başına. Outlet serisi tekrar sipariş almaz."""
    d = b.hiz.reindex(b.ted["mense"]).fillna(0.0)
    return np.where((opt["line"] == "Collection").to_numpy()[:, None], d[opt["dalga"]].to_numpy().T, 0.0)


def denenmis(b: Bilgi, opt: pd.DataFrame) -> np.ndarray:
    """[n, S] tedarikçi bu alt kategoride en az `EN_AZ_MODEL` model üretmiş mi."""
    n = b.modeller.groupby(["alt", "tedarikci_id"]).size()
    return np.array([[n.get((a, t), 0) >= sb.EN_AZ_MODEL for t in b.ted["tedarikci_id"]] for a in opt["alt_kategori"]])


def bedel(b: Bilgi, opt: pd.DataFrame, hizli: bool, carpan=None, hatali=None, asim=None) -> np.ndarray:
    """[n, S] toplam bedel. `carpan`, `hatali`, `asim` verilirse (kâhin kolları) öğrenilenin yerine geçer."""
    carpan = b.fiyat.carpan(opt["alt_kategori"]) if carpan is None else carpan
    hatali = b.karne["hatali_orani"].to_numpy() if hatali is None else hatali
    asim = ilk_asim(b) if asim is None else asim
    c = carpan / (1 - hatali) + b.gec * asim
    return c - hiz_tablosu(b, opt) if hizli else c


def ilk_asim(b: Bilgi) -> np.ndarray:
    return b.karne["asim_gun"].to_numpy()


def kol_bedeli(ad: str, b: Bilgi, opt: pd.DataFrame, gercek: dict | None = None) -> np.ndarray:
    """[n, S]; aday olmayan tedarikçi +sonsuz."""
    dar = denenmis(b, opt)
    genis = dar | uzman(b.ted, opt["alt_kategori"])
    S = len(b.ted)
    if ad == "ham":
        return np.broadcast_to(ham_fiyat(b.modeller, b.ted), (len(opt), S)).copy()
    if ad == "puan":
        return np.where(dar, -puan(b.karne, b.modeller, b.ted), np.inf)
    if ad in ("dar", "genis"):
        return np.where(dar if ad == "dar" else genis, bedel(b, opt, False), np.inf)
    if ad in ("toplam", "toplam_dar"):
        return np.where(genis if ad == "toplam" else dar, bedel(b, opt, True), np.inf)
    if ad == "yerli":
        return np.where((b.ted["mense"] == "Yerli").to_numpy(), bedel(b, opt, False), 1 + bedel(b, opt, False))
    if ad in ("kahin_fiyat", "kahin_toplam"):
        return bedel(b, opt, ad == "kahin_toplam", **gercek)
    raise ValueError(ad)


def ata(c: np.ndarray, deger: np.ndarray, talep: np.ndarray, sezon: np.ndarray, kapasite: np.ndarray, lumoda: np.ndarray) -> np.ndarray:
    """[n] tedarikçi: Σ değer × bedel en küçük, sezon başına kapasite içinde. Lumoda'nın seçimi her zaman adaydır; onun
    zaten aştığı kapasite, aştığı kadar açık kalır (yani Lumoda'nın ataması her zaman uygun bir çözümdür)."""
    c = np.where(np.isnan(c), np.inf, c)
    secim = lumoda.copy()
    for z in np.unique(sezon):
        i = np.flatnonzero(sezon == z)
        S = c.shape[1]
        ben = c[i, lumoda[i]]
        sinirli = c[i].copy()
        # Bedeli hesaplanamayan mevcut tedarikçi son çare olarak kalır.
        yedek = np.where(np.isfinite(ben), ben, 1e3)
        sinirli[np.arange(len(i)), lumoda[i]] = yedek
        a, s = np.nonzero(np.isfinite(sinirli))
        w = (deger[i][a] / deger[i].mean()) * sinirli[a, s]
        k = np.arange(len(a))
        kap = np.maximum(kapasite, np.bincount(lumoda[i], weights=talep[i], minlength=S))
        olcek = talep[i].mean()
        r = milp(w, integrality=np.ones(len(a)), bounds=Bounds(0, 1), constraints=[
            LinearConstraint(coo_array((np.ones(len(a)), (a, k)), shape=(len(i), len(a))), 1, 1),
            LinearConstraint(coo_array((talep[i][a] / olcek, (s, k)), shape=(S, len(a))), -np.inf, kap / olcek)],
            options={"mip_rel_gap": 1e-3, "node_limit": 2000})
        if r.x is None:
            raise RuntimeError(f"{z}: atama çözülemedi ({r.message})")
        sec = r.x > 0.5
        secim[i[a[sec]]] = s[sec]
    return secim

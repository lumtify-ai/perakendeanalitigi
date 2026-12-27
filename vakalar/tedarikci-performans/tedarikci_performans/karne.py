"""Karne: tedarikçi başına gecikme ve hatalı mal; adil fiyat; 100 puanlık özet."""

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

from tedarikci_performans import sabitler as sb


def karne(t: pd.DataFrame, ted: pd.DataFrame) -> pd.DataFrame:
    """`t`: `veri.teslimler`. Satırlar `ted` sırasında; teslimi olmayan tedarikçi NaN."""
    g = t.assign(gec=(t["sapma"] > 0), gec7=(t["sapma"] > sb.TESLIM_PAYI), asim=np.maximum(t["sapma"] - sb.TESLIM_PAYI, 0),
                 yanlis=t["hatali"] / t["numune"]).groupby("tedarikci_id")
    k = pd.DataFrame({
        "teslim": g.size(), "adet": g["adet"].sum(), "hatali_orani": g["hatali"].sum() / g["adet"].sum(),
        "sapma": g["sapma"].mean(), "sapma_en_cok": g["sapma"].max(), "gec_payi": g["gec"].mean(),
        "lansmani_gecen": g["gec7"].mean(), "asim_gun": g["asim"].mean(), "yanlis_oran": g["yanlis"].mean(),
    })
    return k.reindex(ted["tedarikci_id"])


def uzman(ted: pd.DataFrame, altlar) -> np.ndarray:
    """[len(altlar), S]: alt kategori tedarikçinin yayımlanan uzmanlık alanında mı."""
    return np.array([[sb.ALAN[a] == u for u in ted["uzmanlik"]] for a in altlar])


class AdilFiyat:
    """log(alış) = alt kategori + kumaş + segment + uzmanlık indirimi + tedarikçi + gürültü.

    Tedarikçi etkisi rastgeledir: az modeli olanın ya da ötekilerle ortak kategorisi bulunmayanın etkisi sıfıra (zincirin
    ortalamasına) çekilir. Çekme oranı veriden, en çok olabilirlikle seçilir."""

    def __init__(self, m: pd.DataFrame, ted: pd.DataFrame):
        self.ted = ted
        self.sutunlar = pd.get_dummies(m[["alt", "kumas", "segment"]], dtype=float).columns
        X = self._X(m, uzman(ted, m["alt"])[np.arange(len(m)), ted["tedarikci_id"].searchsorted(m["tedarikci_id"])])
        Z = (m["tedarikci_id"].to_numpy()[:, None] == ted["tedarikci_id"].to_numpy()[None, :]).astype(float)
        y = np.log(m["alis"].to_numpy())
        q, r_ = np.linalg.qr(X)
        q = q[:, np.abs(np.diag(r_)) > 1e-9] if np.linalg.matrix_rank(X) == X.shape[1] else np.linalg.svd(X, full_matrices=False)[0][:, : np.linalg.matrix_rank(X)]
        dik = lambda a: a - q @ (q.T @ a)
        Zd, yd, n = dik(Z), dik(y), len(y) - q.shape[1]
        ozd, U = np.linalg.eigh(Zd @ Zd.T)
        ozd, uy = np.maximum(ozd, 0), U.T @ yd

        def eksi_ll(lg):       # REML; lg = log(tedarikçi varyansı ÷ gürültü varyansı)
            v = 1 + np.exp(lg) * ozd
            return 0.5 * (n * np.log((uy**2 / v).sum() / n) + np.log(v).sum())

        lg = minimize_scalar(eksi_ll, bounds=(-12, 8), method="bounded").x
        self.oran = float(np.exp(lg))
        A = np.eye(Z.shape[1]) / self.oran + Zd.T @ Zd
        self.etki = np.linalg.solve(A, Zd.T @ yd)
        self.gurultu = float(np.sqrt((uy**2 / (1 + self.oran * ozd)).sum() / n))
        self.hata = self.gurultu * np.sqrt(np.diag(np.linalg.inv(A)))
        self.b = np.linalg.lstsq(X, y - Z @ self.etki, rcond=None)[0]
        self.uzmanlik_indirimi = float(np.exp(self.b[-1]))
        self.model_sayisi = Z.sum(axis=0).astype(int)

    def _X(self, m, uy):
        X = pd.get_dummies(m[["alt", "kumas", "segment"]], dtype=float).reindex(columns=self.sutunlar, fill_value=0.0)
        return np.column_stack([X.to_numpy(), np.asarray(uy, dtype=float)])

    @property
    def endeks(self) -> np.ndarray:
        """[S] uzmanlık indirimi ayrılmış fiyat düzeyi (1 = zincirin ortalaması)."""
        return np.exp(self.etki)

    def carpan(self, altlar) -> np.ndarray:
        """[n, S]: aynı ürünü kim kaça yapar (1 = uzman olmayan ortalama tedarikçi)."""
        return self.endeks[None, :] * np.where(uzman(self.ted, altlar), self.uzmanlik_indirimi, 1.0)

    def urun_duzeyi(self, m: pd.DataFrame) -> np.ndarray:
        """[n]: ürünün tedarikçiden bağımsız beklenen alış fiyatı (yalnız ağırlık için)."""
        return np.exp(self._X(m, np.zeros(len(m))) @ self.b)


def kopru(m: pd.DataFrame) -> list[list[str]]:
    """Ortak alt kategoriyle birbirine bağlanan tedarikçi kümeleri: kümeler arasında fiyat karşılaştırılamaz."""
    kume = {t: {t} for t in sorted(m["tedarikci_id"].unique())}
    for _, g in m.groupby("alt"):
        birlesik = set().union(*(kume[t] for t in g["tedarikci_id"].unique()))
        for t in birlesik:
            kume[t] = birlesik
    return sorted({tuple(sorted(k)) for k in kume.values()}, key=lambda k: (-len(k), k))


def ham_fiyat(m: pd.DataFrame, ted: pd.DataFrame) -> np.ndarray:
    """[S] tedarikçiden alınan malın adet ağırlıklı ortalama alış fiyatı (ürün karması düzeltilmemiş)."""
    g = m.assign(t=m["alis"] * m["adet"]).groupby("tedarikci_id")
    return (g["t"].sum() / g["adet"].sum()).reindex(ted["tedarikci_id"]).to_numpy()


def puan(k: pd.DataFrame, m: pd.DataFrame, ted: pd.DataFrame) -> np.ndarray:
    """[S] 0–100 karne puanı: fiyat (kategori ortalamasına göre), hatalı oranı ve ortalama gecikme; her biri en iyiden en
    kötüye 1–0 ölçeklenir, `PUAN_AGIRLIK` ile toplanır."""
    ort = m.groupby("alt")["alis"].transform("mean")
    f = (m["alis"] / ort).groupby(m["tedarikci_id"]).mean().reindex(ted["tedarikci_id"]).to_numpy()
    olc = {"fiyat": f, "kalite": k["hatali_orani"].to_numpy(), "gecikme": k["sapma"].to_numpy()}
    return 100 * sum(a * (np.nanmax(olc[ad]) - olc[ad]) / (np.nanmax(olc[ad]) - np.nanmin(olc[ad])) for ad, a in sb.PUAN_AGIRLIK.items())

"""Sıralama yöntemleri. Her biri sabah yalnız kendi kaydını, yayımlanan satışı ve ürün künyesini görür; gizli ilgiyi görmez."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .motor import Kayit

PENCERE = 28            # ilgi kaç günlük kayıttan okunur
YENI = 14               # yer ayırma kuralının "yeni" saydığı gün
YERLER = (5, 10, 15, 20, 25, 30)
OZELLIKLER = ["alt", "ust", "cinsiyet", "line", "segment", "kalip", "desen", "kumas", "detay", "renk"]


class Yontem:
    ad = ""

    def puan(self, d: int, g, k: Kayit) -> np.ndarray:
        raise NotImplementedError

    def diz(self, g, liste: str, dizi: np.ndarray, puan: np.ndarray) -> np.ndarray:
        """Listeyi puana göre dizer; eşitlikte Lumoda'nın sırası korunur."""
        return dizi[np.argsort(-puan[dizi], kind="stable")]


class Rastgele(Yontem):
    ad = "rastgele"

    def __init__(self, tohum: int = 0):
        self.r = np.random.default_rng(tohum)

    def puan(self, d, g, k):
        return self.r.random(len(g.satis7))


class Tiklama(Yontem):
    """Son 7 günün tıklama adedi: Lumoda'nın kuralı, satış yerine tıklamayla."""

    ad = "tiklama"

    def puan(self, d, g, k):
        return k.tik[max(d - 7, 0):d].sum(0)


class Oran(Yontem):
    """Son 28 günün tıklama ÷ gösterimi; hiç gösterilmeyen sona."""

    ad = "oran"

    def puan(self, d, g, k):
        t, v = k.tik[max(d - PENCERE, 0):d].sum(0), k.gos[max(d - PENCERE, 0):d].sum(0)
        return np.where(v > 0, t / np.maximum(v, 1), -1.0)


def grup_ortalamasi(tik, etkin, grup) -> np.ndarray:
    """Option başına grubunun ortalama ilgisi (tıklama ÷ etkin gösterim); kayıtsız grupta genel ortalama."""
    n = grup.max() + 1
    t, e = np.bincount(grup, tik, n), np.bincount(grup, etkin, n)
    genel = tik.sum() / max(etkin.sum(), 1e-9)
    return np.where(e > 0, t / np.maximum(e, 1e-9), genel)[grup]


def yayilim(tik, etkin, ort) -> float:
    """İlginin grup ortalaması çevresindeki göreli yayılımı (varyans; Poisson payı düşülür)."""
    m = etkin * ort > 20
    if m.sum() < 10:
        return 1.0
    r = tik[m] / (etkin[m] * ort[m])
    return max(float(np.var(r) - np.mean(1 / (etkin[m] * ort[m]))), 0.05)


class Duzeltilmis(Yontem):
    """Sıranın payı çıkarılmış ilgi: tıklama ÷ (gösterim × sıranın payı); az görülen ürün kategorisinin ortalamasına yaslanır."""

    ad = "duzeltilmis"

    def __init__(self, u: pd.DataFrame, onsel=None):
        self.grup = pd.factorize(u.alt + u.cinsiyet)[0]
        self.onsel = onsel

    def ortalama(self, d, t, e, g, k):
        if self.onsel is not None:
            return self.onsel.ver(d, g, k)
        return grup_ortalamasi(t, e, self.grup)

    def puan(self, d, g, k):
        a = max(d - PENCERE, 0)
        t, e = k.tik[a:d].sum(0), k.etkin[a:d].sum(0)
        ort = self.ortalama(d, t, e, g, k)
        guc = 1 / yayilim(t, e, ort)
        self.son = (t + guc, e + guc / np.maximum(ort, 1e-12))
        return self.son[0] / self.son[1]


class Kesif(Duzeltilmis):
    """Aynı ilgi, ama ortalama yerine belirsizliğin içinden bir çekiliş (Thompson örneklemesi): az görülen ürün arada öne çıkar."""

    ad = "kesif"

    def __init__(self, u, onsel=None, tohum: int = 0):
        super().__init__(u, onsel)
        self.r = np.random.default_rng(tohum)

    def puan(self, d, g, k):
        super().puan(d, g, k)
        return self.r.gamma(self.son[0], 1 / self.son[1])


class YerAyir(Yontem):
    """Ucuz çözüm: Lumoda'nın sırası, ama son 14 günde çıkan ürünler 5, 10, 15… sıralarına; en yeni önce."""

    ad = "yer_ayir"

    def puan(self, d, g, k):
        return np.where((g.lansman_gun > d - YENI) & (g.lansman_gun <= d), g.lansman_gun, -1).astype(float)

    def diz(self, g, liste, dizi, puan):
        return yerlestir(dizi, dizi[puan[dizi] >= 0][np.argsort(-puan[dizi[puan[dizi] >= 0]], kind="stable")])


def yerlestir(dizi: np.ndarray, yeni: np.ndarray) -> np.ndarray:
    """`yeni` ürünleri sırayla `YERLER`e koyar; zaten daha yukarıda duran yerinden inmez."""
    sira = {o: i + 1 for i, o in enumerate(dizi)}
    koy = {}
    for yer in YERLER:
        while len(yeni) and sira[yeni[0]] <= yer:
            yeni = yeni[1:]
        if not len(yeni) or yer > len(dizi):
            break
        koy[yer] = yeni[0]
        yeni = yeni[1:]
    kalan = iter([x for x in dizi if x not in set(koy.values())])
    return np.array([koy[i] if i in koy else next(kalan) for i in range(1, len(dizi) + 1)], dtype=np.int64)


class Agac:
    """Yeni ürünün ilk günkü tahmini: künyesinden ağaç modeli. Ayda bir, o güne kadarki kayıttan yeniden öğrenir; hedef, ürünün ilgisi ÷
    grubunun ortalaması."""

    def __init__(self, u: pd.DataFrame):
        self.grup = pd.factorize(u.alt + u.cinsiyet)[0]
        x = pd.DataFrame({c: pd.factorize(u[c])[0] for c in OZELLIKLER})
        x["goreli_fiyat"] = u.fiyat / u.groupby("alt").fiyat.transform("median")
        self.x = x.to_numpy(float)
        self.kat = list(range(len(OZELLIKLER)))
        self.model, self.ay = None, None

    def ver(self, d, g, k):
        from sklearn.ensemble import HistGradientBoostingRegressor
        a = max(d - PENCERE, 0)
        ort = grup_ortalamasi(k.tik[a:d].sum(0), k.etkin[a:d].sum(0), self.grup)
        if self.ay != d // 28:
            self.ay = d // 28
            t, e = k.tik[:d].sum(0), k.etkin[:d].sum(0)
            b = e * grup_ortalamasi(t, e, self.grup)
            m = b > 20
            self.model = HistGradientBoostingRegressor(loss="poisson", max_iter=150, learning_rate=0.06, min_samples_leaf=20,
                                                       categorical_features=self.kat, random_state=0)
            self.model.fit(self.x[m], t[m] / b[m], sample_weight=np.minimum(b[m], 2000))
            self.carpan = np.clip(self.model.predict(self.x), 0.2, 5)
        return ort * self.carpan


def fermuarla(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """İki sıradan birer birer: 1. a'nın ilki, 2. b'nin ilki, 3. a'nın sıradaki… Alınmış ürün atlanır."""
    alinan, out = set(), []
    i, j = iter(a.tolist()), iter(b.tolist())
    while len(out) < len(a):
        for kaynak in (i, j):
            x = next((x for x in kaynak if x not in alinan), None)
            if x is not None:
                alinan.add(x)
                out.append(x)
    return np.array(out, dtype=np.int64)


class Fermuar(Duzeltilmis):
    """Bir sıra çok satandan (Lumoda'nın sırası), bir sıra çok ilgi görenden (düzeltilmiş ilgi)."""

    ad = "fermuar"

    def diz(self, g, liste, dizi, puan):
        return fermuarla(dizi, dizi[np.argsort(-puan[dizi], kind="stable")])


class FermuarTiklama(Tiklama):
    """Düzeltmesiz fermuar (kontrol): bir sıra çok satandan, bir sıra son 7 günde çok tıklanandan."""

    ad = "fermuar_tiklama"
    diz = Fermuar.diz


class FermuarBedenli(Fermuar):
    """Fermuar, ama ilgi sırası depoda bulunan beden payıyla çarpılmış ilgiden."""

    ad = "fermuar_bedenli"

    def __init__(self, u, dolu: np.ndarray):
        super().__init__(u)
        self.dolu = dolu

    def puan(self, d, g, k):
        return super().puan(d, g, k) * self.dolu[d]


class Carpim(Duzeltilmis):
    """İlgi × son 7 günün satışı: ikisinde de iyi olan yukarı."""

    ad = "carpim"

    def puan(self, d, g, k):
        return super().puan(d, g, k) * (np.asarray(g.satis7) + 1.0)


class BedenliX(Yontem):
    """Bir yöntemin puanı × sabah depoda bulunan beden payı."""

    def __init__(self, ic: Yontem, dolu: np.ndarray):
        self.ic, self.dolu, self.ad = ic, dolu, ic.ad + "_bedenli"

    def puan(self, d, g, k):
        return self.ic.puan(d, g, k) * self.dolu[d]


class LumodaBedenli(Yontem):
    """Ucuz çözüm 2: Lumoda'nın sırası, ama bedenlerinin yarısı bitmiş ürün listenin sonuna."""

    ad = "lumoda_bedenli"

    def __init__(self, dolu):
        self.dolu = dolu

    def puan(self, d, g, k):
        return (self.dolu[d] >= 0.5).astype(float)

"""Aylık satış bütçesi: geçen yılın aynı haftası, adım adım temizlenmiş.

    geçen yıl → kampanya (geçen yılınki çıkar, bu yılınki girer) → mağaza (kapanan düşer, yeni açılan girer) → büyüme

Tahmin ay × kanal × üst kategoridedir; karar günü sezonun ilk sipariş günüdür. Bu yılın kampanya takvimi planlanmış sayılır.
"""

import numpy as np
import pandas as pd

from talep_tahmini import sabitler as sb
from talep_tahmini import veri

BASLANGIC, BITIS = pd.Timestamp("2023-01-01"), pd.Timestamp("2025-12-31")
GUNLER = pd.date_range(BASLANGIC, BITIS)
ADIMLAR = ("gecen", "kampanya", "magaza", "buyume")


def kup(con, T: str, m: pd.DataFrame, ustler: list[str], brut: bool = False) -> np.ndarray:
    """[gün, mağaza, üst kategori, devamlı mı] net satış; `T` ve sonrası NaN."""
    g = veri.gunluk_satis(con, T, brut)
    x = np.zeros((len(GUNLER), len(m), len(ustler), 2))
    i = pd.Index(m["magaza"]).get_indexer(g["magaza"])
    np.add.at(x, ((pd.to_datetime(g["tarih"]) - BASLANGIC).dt.days.to_numpy()[i >= 0], i[i >= 0], pd.Index(ustler).get_indexer(g["ust"])[i >= 0],
                  g["devamli"].to_numpy(int)[i >= 0]), g["adet"].to_numpy()[i >= 0])
    x[GUNLER >= pd.Timestamp(T)] = np.nan
    return x


def oranlar(k: pd.DataFrame, m: pd.DataFrame, ustler: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """[gün, mağaza, üst, devamlı mı] kampanya oranı (üst üste gelirse büyüğü) ve [gün] Black Friday mı."""
    bos = lambda v: v is None or v == "" or pd.isna(v)
    r = np.zeros((len(GUNLER), len(m), len(ustler), 2))
    bf = np.zeros(len(GUNLER), bool)
    for x in k.itertuples():
        gun = (GUNLER >= x.baslangic) & (GUNLER <= x.bitis)
        if x.tip == "black_friday":
            bf |= gun
        mg = np.ones(len(m), bool) if bos(x.kapsam_bolge) else m["bolge"].isin(x.kapsam_bolge.split(",")).to_numpy()
        us = np.ones(len(ustler), bool) if bos(x.kapsam_ust_kategori) else np.isin(ustler, x.kapsam_ust_kategori.split(","))
        dv = np.array([bos(x.kapsam_line), True])      # line kapsamı yalnız devamlı ürünü sayar
        ix = np.ix_(gun, mg, us, dv)
        r[ix] = np.maximum(r[ix], x.oran)
    return r, bf


def kampanya_etkisi(x: np.ndarray, r: np.ndarray, bf: np.ndarray) -> tuple[float, float]:
    """(esneklik, Black Friday çarpanı). Devamlı üründe kampanya günü, ±14 gün içindeki kampanyasız aynı haftanın günleriyle karşılaştırılır.

    satış = komşu ortalaması × (1 − oran)^(−esneklik). Black Friday trafiği de artırdığı için ayrı, tek çarpandır."""
    s, o = x[..., 1], r[..., 1]
    N = len(s)
    temiz = np.where((o == 0) & ~bf[:, None, None], s, np.nan)
    kom = np.stack([np.concatenate([np.full((k,) + s.shape[1:], np.nan), temiz[:N - k]]) if k > 0 else
                    np.concatenate([temiz[-k:], np.full((-k,) + s.shape[1:], np.nan)]) for k in (-14, -7, 7, 14)])
    var = np.isfinite(kom).sum(axis=0)
    b = np.nansum(kom, axis=0) / np.maximum(var, 1)
    i = (o > 0) & ~bf[:, None, None] & (var > 0) & np.isfinite(s) & (b > 0)
    S, B, L = np.maximum(s[i], 0), b[i], -np.log(1 - o[i])
    e = 0.0
    for _ in range(50):                                # Poisson olabilirliğinin Newton adımı
        mu = B * np.exp(e * L)
        adim = ((S - mu) * L).sum() / (mu * L * L).sum() if len(S) else 0.0
        e += adim
        if abs(adim) < 1e-9:
            break
    j = bf[:, None, None] & (var > 0) & np.isfinite(s)
    return float(e), float(s[j].sum() / b[j].sum()) if b[j].sum() > 0 else 1.0


def kampanya_carpani(r: np.ndarray, bf: np.ndarray, esneklik: float, bf_carpani: float) -> np.ndarray:
    c = (1 - r) ** -esneklik
    c[bf] = bf_carpani
    return c


def ayni_magaza(m: pd.DataFrame, T: str) -> np.ndarray:
    """İki yıl boyunca açık kalan, tadilat görmeyen yerler (online dahil)."""
    return ((m["acilis"] < BASLANGIC - pd.Timedelta(days=180)) & m["kapanis"].isna() & m["tadilat_bas"].isna()).to_numpy()


def buyume_ayrinti(x: np.ndarray, c: np.ndarray, m: pd.DataFrame, T: str) -> pd.DataFrame:
    """Bir yıllık karşılığı bilinen günler: aynı mağazaların kampanyadan arınmış satışı ve 364 gün öncesi."""
    a = ayni_magaza(m, T)
    y = (x / c)[:, a].sum(axis=(1, 2, 3))
    g = np.arange(len(GUNLER))
    i = g[(g >= sb.GECIKME) & (GUNLER < pd.Timestamp(T))]
    return pd.DataFrame({"tarih": GUNLER[i], "bu": y[i], "gecen": y[i - sb.GECIKME]})


def buyume(d: pd.DataFrame) -> tuple[float, bool]:
    """(büyüme çarpanı, ölçüldü mü). Karşılaştırılacak gün azsa Lumoda'nın hedefi."""
    return (float(d["bu"].sum() / d["gecen"].sum()), True) if len(d) >= sb.EN_AZ_GUN else (sb.HEDEF_BUYUME, False)


def aylar(sezon: str) -> list[pd.Period]:
    b, n = sb.AYLAR[sezon]
    return [pd.Period(b, "M") + i for i in range(n)]


def topla(x: np.ndarray, m: pd.DataFrame, ay: list[pd.Period]) -> np.ndarray:
    """[ay, kanal, üst kategori]; kanal 0 mağaza, 1 online."""
    onl = (m["magaza"] == "ONL").to_numpy()
    p = GUNLER.to_period("M")
    return np.stack([np.stack([x[p == a][:, ~onl].sum(axis=(0, 1, 3)), x[p == a][:, onl].sum(axis=(0, 1, 3))]) for a in ay])


class Butce:
    """Bir sezonun karar günündeki aylık tahminleri. `adimlar[ad] -> [ay, kanal, üst]`."""

    def __init__(self, con, sezon: str, T: str | None = None):
        T = T or sb.KARAR[sezon]
        self.sezon, self.ay = sezon, aylar(sezon)
        m = self.m = veri.magazalar(con, T)
        us = self.ust = [r[0] for r in con.execute("SELECT DISTINCT ust_kategori::VARCHAR FROM urun ORDER BY 1").fetchall()]
        x = kup(con, T, m, us)
        r, bf = oranlar(veri.kampanyalar(con), m, us)
        # Etki iade düşülmeden ölçülür: kampanyanın iadesi bir hafta sonraki kampanyasız güne yazılır, net satışta etkiyi büyük gösterir
        self.esneklik, self.bf = kampanya_etkisi(kup(con, T, m, us, brut=True), r, bf)
        c = kampanya_carpani(r, bf, self.esneklik, self.bf)
        self.buyume_gunluk = buyume_ayrinti(x, c, m, T)
        self.buyume, self.olculdu = buyume(self.buyume_gunluk)

        G = sb.GECIKME
        hedef = np.flatnonzero(np.isin(GUNLER.to_period("M"), self.ay))
        def yay(v):
            o = np.zeros_like(x)
            o[hedef] = v
            return o
        gecen = x[hedef - G]
        kamp = gecen / c[hedef - G] * c[hedef]
        ac = veri.acik_mi(m, GUNLER)
        bu, eski = ac[hedef], ac[hedef - G]
        fiz = (m["magaza"] != "ONL").to_numpy()
        kalan = bu & eski & fiz
        ort = np.nansum(np.where(kalan[..., None, None], kamp, 0), axis=1) / kalan.sum(axis=1)[:, None, None]
        # Kapalı gün sıfır; geçen yıl kapalı olan mağaza, iki yıl da açık mağazaların o günkü ortalaması kadar satar
        mag = np.where((bu & eski)[..., None, None], kamp, 0) + np.where((bu & ~eski)[..., None, None], ort[:, None], 0)
        self.adimlar = {a: topla(yay(v), m, self.ay) for a, v in zip(ADIMLAR, (gecen, kamp, mag, mag * self.buyume))}
        self.magaza_dv = mag.sum(axis=(0, 1, 2))           # büyüme öncesi toplam: [sezonluk, devamlı]
        self._girdi = (x, r, c, bf, ac)

    def agac(self) -> np.ndarray:
        """Aynı geçmişten ağaç modeli: gün × mağaza × üst kategori satışını takvim, kampanya, mağaza ve kategoriden öğrenir; düzeyi büyümeyle taşınır."""
        from sklearn.ensemble import HistGradientBoostingRegressor
        x, r, c, bf, ac = self._girdi
        m, us = self.m, self.ust
        n, M, U = x.shape[:3]
        gi, mi, ui = np.meshgrid(np.arange(n), np.arange(M), np.arange(U), indexing="ij")
        F = np.stack([gi * 0 + GUNLER.dayofyear.to_numpy()[:, None, None], gi * 0 + GUNLER.dayofweek.to_numpy()[:, None, None], ui, mi,
                      np.broadcast_to(m["m2"].fillna(0).to_numpy()[None, :, None], gi.shape), np.broadcast_to((m["magaza"] == "ONL").to_numpy()[None, :, None], gi.shape),
                      r[..., 0], r[..., 1], np.broadcast_to(bf[:, None, None], gi.shape)], axis=-1).astype(float)
        y = x.sum(axis=-1)
        eg = np.isfinite(y) & ac[:, :, None]
        yas = (GUNLER - GUNLER[np.flatnonzero(np.isfinite(y).any(axis=(1, 2)))[-1]]).days.to_numpy()       # son bilinen güne göre
        tasima = self.buyume ** (yas / 365.0)
        hedef = np.isin(GUNLER.to_period("M"), self.ay)[:, None, None] & ac[:, :, None]
        hedef = np.broadcast_to(hedef, y.shape)
        mod = HistGradientBoostingRegressor(loss="poisson", max_iter=400, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=100,
                                            categorical_features=[1, 2, 3], random_state=0)
        mod.fit(F[eg], np.maximum(y, 0)[eg] / np.broadcast_to(tasima[:, None, None], y.shape)[eg])
        t = np.zeros(x.shape)
        t[..., 0][hedef] = mod.predict(F[hedef]) * np.broadcast_to(tasima[:, None, None], y.shape)[hedef]
        return topla(t, m, self.ay)


def gercek(con, b: Butce) -> np.ndarray:
    """Ölçü: gerçekleşen net satış [ay, kanal, üst]. Yalnız analiz okur."""
    m = veri.magazalar(con, "2026-01-01")
    return topla(np.nan_to_num(kup(con, "2026-01-01", m, b.ust)), m, b.ay)


def gereken_buyume_dv(con, b: Butce) -> list[float]:
    """Gereken büyüme, sezonluk ve devamlı üründe ayrı ayrı."""
    m = veri.magazalar(con, "2026-01-01")
    x = np.nan_to_num(kup(con, "2026-01-01", m, b.ust))[np.isin(GUNLER.to_period("M"), b.ay)].sum(axis=(0, 1, 2))
    return [float(v) for v in x / b.magaza_dv]


def plan(con, b: Butce) -> np.ndarray:
    p = veri.mfp(con).set_index(["ay", "kanal", "ust"])["adet"]
    return np.array([[[p.get((str(a), k, u), 0.0) for u in b.ust] for k in (0, 1)] for a in b.ay])

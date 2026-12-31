"""Esnekliğin kategori kampanyalarından ölçümü: fark içinde fark.

Bir kategori kampanyası bazı bölgelerde yapılır, öbürlerinde yapılmaz. Kampanyalı mağazaların satışının kampanya öncesine göre artışı,
kampanyasız mağazaların aynı dönemdeki değişimine bölünür; geriye kalan, indirimin etkisidir. Yalnız yayımlanan tablolar okunur.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from kampanya_plani import sabitler as sb
from kampanya_plani import veri

GUN = pd.Timedelta(days=1)
SUTUNLAR = ["kampanya_id", "ust_kategori", "oran", "magaza_id", "kapsam", "kampta", "adet"]


def gozlemler(con, son=sb.OGRENME_SON) -> pd.DataFrame:
    """Kampanya × mağaza × dönem (ön dönem, kampanya dönemi) satış adedi. `son`'dan sonra biten kampanya girmez."""
    son = pd.Timestamp(son)
    kamp = veri.kampanyalar(con)
    mag = veri.magazalar(con)
    mag = mag[~mag["tip"].isin(sb.OLCUM_DISI_TIPLER)].set_index("magaza_id")
    acilis = pd.to_datetime(mag["acilis_tarihi"])
    kapanis = pd.to_datetime(mag["kapanis_tarihi"]).fillna(pd.Timestamp.max)
    u = con.execute("SELECT DISTINCT option_id::VARCHAR option_id, ust_kategori, line, lansman_tarihi, cikis_tarihi FROM urun ORDER BY 1").df().set_index("option_id")
    lansman, cikis = pd.to_datetime(u["lansman_tarihi"]), pd.to_datetime(u["cikis_tarihi"]).fillna(pd.Timestamp.max)
    indirimli = con.execute("SELECT option_id::VARCHAR option_id, hafta_baslangic FROM fiyat WHERE indirim_orani > 0 AND hat = 'normal'").df()
    tadilat = con.execute("SELECT magaza_id::VARCHAR magaza_id, olay_tarihi, bitis_tarihi FROM magaza_olay WHERE olay = 'tadilat'").df()
    ilk_gun = pd.Timestamp(con.execute("SELECT MIN(tarih) FROM satis").fetchone()[0])

    def kapsam_maskesi(k) -> np.ndarray:
        m = np.ones(len(u), dtype=bool)
        if k.kapsam_ust_kategori:
            m &= (u["ust_kategori"] == k.kapsam_ust_kategori).to_numpy()
        if k.kapsam_line:
            m &= u["line"].isin(k.kapsam_line.split(",")).to_numpy()
        return m

    parcalar = []
    for k in kamp[(kamp["tip"] == "kategori") & (kamp["bitis"] <= son)].itertuples():
        uzunluk = (k.bitis - k.baslangic).days + 1
        on_bas = k.baslangic - pd.Timedelta(days=7 * int(np.ceil(uzunluk / 7)))
        on_bit, kamp_bit = on_bas + pd.Timedelta(days=uzunluk), k.bitis + GUN   # ikisi de dışlayıcı
        if on_bas < ilk_gun:
            continue
        om = kapsam_maskesi(k) & (lansman <= on_bas).to_numpy() & (cikis >= kamp_bit).to_numpy()
        for d in kamp[(kamp["kampanya_id"] != k.kampanya_id) & (kamp["baslangic"] < kamp_bit) & (kamp["bitis"] >= on_bas)].itertuples():
            om &= ~kapsam_maskesi(d)
        hafta = indirimli[(indirimli["hafta_baslangic"] > on_bas - pd.Timedelta(days=7)) & (indirimli["hafta_baslangic"] < kamp_bit)]
        om &= ~u.index.isin(hafta["option_id"].unique())
        if not om.any():
            continue
        acik = (acilis <= on_bas) & (kapanis >= kamp_bit)
        for t in tadilat.itertuples():
            if t.magaza_id in acik.index and pd.Timestamp(t.olay_tarihi) < kamp_bit and pd.Timestamp(t.bitis_tarihi) > on_bas:
                acik[t.magaza_id] = False
        con.register("_opt", pd.DataFrame({"option_id": u.index[om]}))
        s = con.execute(
            "SELECT s.magaza_id::VARCHAR magaza_id, s.tarih >= ? AS kampta, SUM(s.adet) adet FROM satis s JOIN urun u ON s.urun_id = u.urun_id "
            "WHERE s.adet > 0 AND u.option_id::VARCHAR IN (SELECT option_id FROM _opt) AND ((s.tarih >= ? AND s.tarih < ?) OR (s.tarih >= ? AND s.tarih < ?)) "
            "GROUP BY 1, 2 ORDER BY 1, 2", [k.baslangic, on_bas, on_bit, k.baslangic, kamp_bit]).df()
        con.unregister("_opt")
        s = s[s["magaza_id"].isin(acik.index[acik])].copy()
        s["kapsam"] = s["magaza_id"].map(mag["bolge"]).isin(k.kapsam_bolge.split(","))
        s["kampanya_id"], s["ust_kategori"], s["oran"] = k.kampanya_id, k.kapsam_ust_kategori, k.oran
        parcalar.append(s[SUTUNLAR])
    if not parcalar:
        return pd.DataFrame(columns=SUTUNLAR)
    return pd.concat(parcalar, ignore_index=True)


def did(g: pd.DataFrame, anahtar: list[str]) -> pd.DataFrame:
    """Kampanya (× anahtar) başına y = ln(K_k ÷ K_ö) − ln(D_k ÷ D_ö), x = −ln(1 − oran) ve ağırlık w. Kontrol: kampanyanın kapsam dışı mağazalarının tamamı."""
    satirlar = []
    for kid, p in g.groupby("kampanya_id", sort=True):
        dis = p[~p["kapsam"]]
        dk, do = dis.loc[dis["kampta"], "adet"].sum(), dis.loc[~dis["kampta"], "adet"].sum()
        ic = p[p["kapsam"]]
        gruplar = [((), ic)] if not anahtar else list(ic.groupby(anahtar, sort=True))
        for a, q in gruplar:
            kk, ko = q.loc[q["kampta"], "adet"].sum(), q.loc[~q["kampta"], "adet"].sum()
            if min(kk, ko, dk, do) <= 0:
                continue
            a = a if isinstance(a, tuple) else (a,)
            satirlar.append({"kampanya_id": kid, "ust_kategori": p["ust_kategori"].iat[0], **dict(zip(anahtar, a)),
                             "y": float(np.log(kk / ko) - np.log(dk / do)), "x": float(-np.log(1.0 - p["oran"].iat[0])),
                             "w": float(1.0 / (1.0 / kk + 1.0 / ko + 1.0 / dk + 1.0 / do))})
    return pd.DataFrame(satirlar, columns=["kampanya_id", "ust_kategori", *anahtar, "y", "x", "w"])


def _egim(d: pd.DataFrame) -> float:
    return float((d["w"] * d["y"]).sum() / (d["w"] * d["x"]).sum())


def cek(f: float, n: float) -> float:
    """Ham mağaza çarpanını kampanya sayısına göre 1'e çeker."""
    return (n * f + sb.CEKME) / (n + sb.CEKME)


@dataclass(frozen=True)
class Olcum:
    havuz: float
    kategori: pd.Series          # ust_kategori → ε̂ (yalnız temiz kampanyası olanlar)
    carpan: pd.Series            # magaza_id → 1'e çekilmiş çarpan
    ham_carpan: pd.Series        # magaza_id → çekilmemiş çarpan
    kampanya_sayisi: pd.Series   # magaza_id → ölçüme giren kampanya sayısı

    def hucre(self, magaza_ids, kategoriler=sb.KATEGORILER) -> pd.DataFrame:
        """Mağaza × kategori ε̂ = ε̂_kategori × çarpan. Ölçülmemiş kategori havuzu, ölçülmemiş mağaza 1 alır."""
        satirlar = [{"magaza_id": m, "ust_kategori": k, "eps": float(self.kategori.get(k, self.havuz)) * float(self.carpan.get(m, 1.0))}
                    for m in magaza_ids for k in kategoriler]
        return pd.DataFrame(satirlar, columns=["magaza_id", "ust_kategori", "eps"])


def olc(g: pd.DataFrame) -> Olcum:
    d0 = did(g, [])
    if d0.empty:
        raise ValueError("ölçüme giren kampanya yok")
    havuz = _egim(d0)
    kategori = pd.Series({k: _egim(q) for k, q in d0.groupby("ust_kategori", sort=True)}, dtype=float)
    dm = did(g, ["magaza_id"])
    dm["beklenen"] = dm["x"] * dm["ust_kategori"].map(kategori)
    ham, n = {}, {}
    for m, q in dm.groupby("magaza_id", sort=True):
        ham[m] = float((q["w"] * q["y"]).sum() / (q["w"] * q["beklenen"]).sum())
        n[m] = len(q)
    ham, n = pd.Series(ham, dtype=float), pd.Series(n, dtype=float)
    return Olcum(havuz=havuz, kategori=kategori, carpan=pd.Series({m: cek(ham[m], n[m]) for m in ham.index}, dtype=float), ham_carpan=ham, kampanya_sayisi=n)

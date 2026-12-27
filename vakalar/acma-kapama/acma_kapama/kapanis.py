"""Kapanış kararları (motorun `kapanis` ve `replenishment` yuvaları).

    Replenishment("kes")     karardan sonra kapanacak mağazaya mal gitmez
    Replenishment("azalt")   yalnız kapanışa kadar satılacak kadar gider
    Dagit                    sezonluk mal ihtiyacı olan mağazalara, tekleme outlet'e, kalanı depoya
    DagitOpt                 aynı karar tamsayılı programla
"""

import numpy as np
from perakende_veri.v4.politika import Transferler, lumoda_replenishment

from acma_kapama import eniyi, tahmin
from acma_kapama import sabitler as sb
from acma_kapama.acilis import acgozlu, birlestir, hucre_tablosu, omurluk_talep


class Replenishment:
    KIPLER = ("kes", "azalt")

    def __init__(self, kip: str, m: int):
        if kip not in self.KIPLER:
            raise ValueError(f"kip {self.KIPLER}'den biri olmalı: {kip!r}")
        self.kip, self.m = kip, int(m)

    def parametreler(self) -> dict:
        return {"kip": self.kip, "m": self.m}

    def __call__(self, g) -> np.ndarray:
        istek = np.array(lumoda_replenishment(g), dtype=np.int64)
        w, m = g.dunya, self.m
        if not (g.kapanacak[m] and g.acik_magaza[m]):
            return istek
        c = np.flatnonzero(w.hucre_magaza == m)
        if self.kip == "kes":
            istek[c] = 0
            return istek
        n = np.flatnonzero((w.hucre_magaza == m) & ~w.hucre_outlet_akisi)
        satilacak = np.ceil(tahmin.ileri(g, n, g.gun, tahmin.kapanis_gunu(w, m)) - 1e-9).astype(np.int64)
        istek[n] = np.minimum(istek[n], np.maximum(satilacak - g.magaza_stok[n] - g.yolda[n], 0))
        return istek


def _stok(g, m: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(sku, adet, sezonluk mu) kapanan mağazanın rafı."""
    w = g.dunya
    c = np.flatnonzero((w.hucre_magaza == m) & (g.magaza_stok > 0))
    return w.hucre_sku[c], g.magaza_stok[c].astype(np.int64), \
        w.optionlar["sezonluk"].to_numpy(dtype=bool)[w.hucre_option[c]]


def alici_ihtiyaci(g, m: int, sku: np.ndarray, ufuk: int) -> tuple[np.ndarray, np.ndarray]:
    """(alıcılar [R], ihtiyaç [R, n]): `ufuk` günlük (çıkışla sınırlı; plan çıkışta biter) beklenen satış −
    stok − yolda."""
    w, d = g.dunya, g.gun
    aday = tahmin.aday_magaza(g)
    aday[m] = False
    rs = np.flatnonzero(aday)
    ihtiyac = np.zeros((rs.size, sku.size), dtype=np.int64)
    for i, r in enumerate(rs):
        c = np.flatnonzero((w.hucre_magaza == r) & ~w.hucre_outlet_akisi)
        konum = np.full(len(w.urunler), -1, dtype=np.int64)
        konum[w.hucre_sku[c]] = np.arange(c.size)
        j = konum[sku]
        var = j >= 0
        acik = np.floor(tahmin.ileri(g, c, d, d + ufuk) + 1e-9).astype(np.int64) - g.magaza_stok[c] - g.yolda[c]
        ihtiyac[i, var] = np.maximum(acik[j[var]], 0)
    return rs, ihtiyac


def en_yakin_outlet(g, m: int) -> int | None:
    w = g.dunya
    aday = (w.magazalar["tip"].to_numpy() == "Outlet") & np.asarray(g.acik_magaza) & ~np.asarray(g.kapanacak)
    return int(np.argmin(np.where(aday, w.mesafe_km[m], np.inf))) if aday.any() else None


def tekleme_yeri(g, m: int, sku: np.ndarray) -> np.ndarray:
    """[n] teklemenin hedefi: çıkışa 56 gün ya da daha az kaldıysa ve en yakın outlet o option'ı alıyorsa
    outlet, yoksa depo (−1)."""
    w = g.dunya
    hedef = np.full(sku.size, -1, dtype=np.int64)
    o = en_yakin_outlet(g, m)
    if o is None:
        return hedef
    kalan = w.optionlar["cikis_gun"].to_numpy()[w.sku_option[sku]] - g.gun
    alir = (hucre_tablosu(w, o, normal=False)[sku] >= 0) | (hucre_tablosu(w, o)[sku] >= 0)
    hedef[(kalan <= sb.TEKLEME_OUTLET_GUN) & alir] = o
    return hedef


class Dagit:
    def __init__(self, ufuk: int = sb.UFUK, rota_esigi: int = sb.ROTA_ESIGI):
        self.ufuk, self.rota_esigi = int(ufuk), int(rota_esigi)

    def parametreler(self) -> dict:
        return {"ufuk": self.ufuk, "rota_esigi": self.rota_esigi}

    def _pay(self, g, m: int, sku: np.ndarray, adet: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(alıcılar [R], [R, n] adet)."""
        rs, ihtiyac = alici_ihtiyaci(g, m, sku, self.ufuk)
        return rs, acgozlu(ihtiyac, adet, self.rota_esigi)

    def _tekleme(self, g, m: int, sku: np.ndarray) -> np.ndarray:
        return tekleme_yeri(g, m, sku)

    def __call__(self, g, m: int) -> Transferler:
        sku, adet, sez = _stok(g, m)
        parcalar = [(m, -1, sku[~sez], adet[~sez])]
        s, a = sku[sez], adet[sez]
        if s.size:
            rs, pay = self._pay(g, m, s, a)
            kalan = a - pay.sum(axis=0)
            parcalar += [(m, int(r), s, pay[i]) for i, r in enumerate(rs)]
            parcalar.append((m, self._tekleme(g, m, s), s, kalan))
        return birlestir(parcalar)


class DagitOpt(Dagit):
    """Alıcı, outlet ve depo seçimi tamsayılı program. Deponun değeri online'ın kalan talebidir; depoya giden mal
    haftalık kamyonla döner, rota bedeli yoktur."""

    def parametreler(self) -> dict:
        return {"program": True}

    def __call__(self, g, m: int) -> Transferler:
        w, d = g.dunya, g.gun
        paket = sb.PAKETLER["orta"]
        sku, adet, sez = _stok(g, m)
        parcalar = [(m, -1, sku[~sez], adet[~sez])]
        s, a = sku[sez], adet[sez]
        if s.size:
            n = int(a.max())
            liste = w.urunler["liste_fiyati"].to_numpy(dtype=float)[s]
            aday = tahmin.aday_magaza(g)
            aday[m] = False
            hedefler = [int(r) for r in np.flatnonzero(aday)]
            kazanc = []
            for r in hedefler:
                kazanc.append(self._magaza_degeri(g, r, s, liste, n, g.magaza_stok + g.yolda))
            onl = int(np.flatnonzero((w.magazalar["tip"] == "Online").to_numpy())[0])
            depo = np.zeros(len(w.hucre_option))
            depo[w.hucre_online] = g.depo[w.hucre_sku[w.hucre_online]]
            kazanc.append(self._magaza_degeri(g, onl, s, liste, n, depo))
            hedefler.append(-1)
            o = en_yakin_outlet(g, m)
            if o is not None:
                kazanc.append(self._outlet_degeri(g, o, s, liste, n))
                hedefler.append(o)
            kazanc = np.stack(kazanc)
            kayip = np.where(np.arange(n)[None, None, :] < a[None, :, None], 0.0, np.inf)
            rota = np.array([[0.0 if h < 0 else paket.kargo_rota_tl for h in hedefler]])
            # toplama ve yıpranma her hedefte aynıdır, karara girmez
            pay = eniyi.coz(kazanc, kayip, rota, np.zeros(s.size))[0]
            parcalar += [(m, h, s, pay[i]) for i, h in enumerate(hedefler)]
            parcalar.append((m, -1, s, a - pay.sum(axis=0)))
        return birlestir(parcalar)

    @staticmethod
    def _magaza_degeri(g, r: int, sku, liste, n: int, eldeki) -> np.ndarray:
        w = g.dunya
        c = np.flatnonzero((w.hucre_magaza == r) & ~w.hucre_outlet_akisi)
        t = hucre_tablosu(w, r)[sku]
        var = np.flatnonzero(t >= 0)
        d1, d2 = omurluk_talep(g, c, g.gun, lambda i, k: tahmin.ileri(g, c, i, k))
        yer = np.searchsorted(c, t[var])
        v = np.zeros((sku.size, n))
        v[var] = eniyi.deger(liste[var], d1[yer], d2[yer], eldeki[t[var]], n)
        return v

    @staticmethod
    def _outlet_degeri(g, o: int, sku, liste, n: int) -> np.ndarray:
        """Outlet'in çıkıştan sonraki 84 günlük plan talebi, yarı fiyatla."""
        w = g.dunya
        t = hucre_tablosu(w, o, normal=False)[sku]
        v = np.zeros((sku.size, n))
        cik = w.optionlar["cikis_gun"].to_numpy()[w.sku_option[sku]]
        for k in np.unique(cik[t >= 0]):
            var = np.flatnonzero((t >= 0) & (cik == k))
            talep = tahmin.plan_araligi(w, int(k), int(k) + sb.OUTLET_GUN)[t[var]]
            v[var] = eniyi.deger(liste[var] * (1 - sb.OUTLET_ORANI), talep, np.zeros(var.size),
                                 g.magaza_stok[t[var]] + g.yolda[t[var]], n)
        return v

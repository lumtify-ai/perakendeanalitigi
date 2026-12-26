"""Açılış kararları (motorun `acilis` ve `replenishment` yuvaları).

    BenzerDepo   ihtiyaç benzer mağazadan, mal yalnız depodan
    Rezerv       açılış kararından itibaren yeni mağazanın sezonluk payı depoda replenishment'a kapanır
    Kural        önce depo, kalan sezonluk ihtiyaç derin mağazalardan
    Opt          depo payı Kural'daki gibi, vericiler tamsayılı programdan
"""

import numpy as np
from perakende_veri.v4.motor.durum import orantili_kes
from perakende_veri.v4.politika import Transferler, lumoda_acilis, lumoda_replenishment

from acma_kapama import eniyi, tahmin
from acma_kapama import sabitler as sb


def birlestir(parcalar) -> Transferler:
    """(kaynak, hedef, sku [n], adet [n]) parçaları → `Transferler` (sıfır adetler düşer)."""
    k, h, s, a = [], [], [], []
    for kaynak, hedef, sku, adet in parcalar:
        adet = np.asarray(adet, dtype=np.int64)
        v = adet > 0
        n = int(v.sum())
        k.append(np.broadcast_to(np.asarray(kaynak, dtype=np.int64), len(adet))[v])
        h.append(np.broadcast_to(np.asarray(hedef, dtype=np.int64), len(adet))[v])
        s.append(np.asarray(sku, dtype=np.int64)[v])
        a.append(adet[v])
        assert len(k[-1]) == n
    if not k:
        return Transferler.bos()
    return Transferler(*(np.concatenate(x).astype(np.int64) for x in (k, h, s, a)))


def hucre_tablosu(w, m: int, normal: bool = True) -> np.ndarray:
    """[S] mağazanın SKU → hücre indisi (−1: yok); `normal` False ise outlet akışı hücreleri."""
    c = np.flatnonzero((w.hucre_magaza == m) & (w.hucre_outlet_akisi != normal))
    t = np.full(len(w.urunler), -1, dtype=np.int64)
    t[w.hucre_sku[c]] = c
    return t


def sezonluk_hucre(w, c) -> np.ndarray:
    return w.optionlar["sezonluk"].to_numpy(dtype=bool)[w.hucre_option[c]]


class _Acilis:
    ufuk = sb.UFUK

    def parametreler(self) -> dict:
        return {"ufuk": self.ufuk}

    def _depo(self, g, m: int, sezonluk_ufuk: int):
        """(hücreler, istek, depodan verilen): benzer mağazaya göre ihtiyaç, deponun karşıladığı kadar."""
        w = g.dunya
        c = tahmin.acilis_hucreleri(w, m)
        a = tahmin.acilis_gunu(w, m)
        istek = np.where(sezonluk_hucre(w, c), tahmin.ihtiyac(g, m, c, a, a + sezonluk_ufuk),
                         tahmin.ihtiyac(g, m, c, a, a + sb.DEVAMLI_UFUK))
        istek = np.maximum(np.rint(istek).astype(np.int64) - g.magaza_stok[c] - g.yolda[c], 0)
        return c, istek, np.minimum(istek, g.depo[w.hucre_sku[c]])


class BenzerDepo(_Acilis):
    ufuk = sb.DEVAMLI_UFUK

    def __call__(self, g, m: int) -> Transferler:
        c, _, depodan = self._depo(g, m, self.ufuk)
        return birlestir([(-1, m, g.dunya.hucre_sku[c], depodan)])


class Rezerv(_Acilis):
    """Aynı nesne iki yuvaya takılır: `.replenishment` ve `__call__` (açılış)."""

    def __init__(self, m: int, karar_gun: int, ufuk: int = sb.UFUK):
        self.m, self.karar_gun, self.ufuk = int(m), int(karar_gun), int(ufuk)

    def parametreler(self) -> dict:
        return {"ufuk": self.ufuk, "m": self.m, "karar_gun": self.karar_gun}

    def pay(self, g) -> np.ndarray:
        """[S] depoda ayrılan sezonluk adet: bugüne dek lansmanı yapılmış option'lar."""
        w = g.dunya
        a = tahmin.acilis_gunu(w, self.m)
        c = tahmin.acilis_hucreleri(w, self.m, g.gun)
        c = c[sezonluk_hucre(w, c)]
        ayrilan = np.zeros(len(w.urunler), dtype=np.int64)
        if c.size:
            ayrilan[w.hucre_sku[c]] = np.rint(tahmin.ihtiyac(g, self.m, c, a, a + self.ufuk)).astype(np.int64)
        return np.minimum(ayrilan, g.depo)

    def replenishment(self, g) -> np.ndarray:
        istek = lumoda_replenishment(g)
        if not self.karar_gun <= g.gun < tahmin.acilis_gunu(g.dunya, self.m):
            return istek
        return orantili_kes(istek, g.dunya.hucre_sku, g.depo - self.pay(g))

    def __call__(self, g, m: int) -> Transferler:
        """Ayrılan sezonluk pay + devamlıda Lumoda'nın kendi açılış transferi (tek fark ayırmak olsun)."""
        w = g.dunya
        lum = lumoda_acilis(g, m)
        dev = ~w.optionlar["sezonluk"].to_numpy(dtype=bool)[w.sku_option[lum.sku]]
        pay = self.pay(g)
        s = np.flatnonzero(pay)
        return birlestir([(-1, m, lum.sku[dev], lum.adet[dev]), (-1, m, s, pay[s])])


def verici_fazlasi(g, m: int, sku: np.ndarray, ufuk: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(vericiler [V], stok [V, n], fazla [V, n]): fazla = stok − ⌈kendi `ufuk` günlük beklenen satışı⌉."""
    w, d = g.dunya, g.gun
    aday = tahmin.aday_magaza(g)
    aday[m] = False
    vs = np.flatnonzero(aday)
    stok = np.zeros((vs.size, sku.size), dtype=np.int64)
    fazla = np.zeros_like(stok)
    for i, v in enumerate(vs):
        c = np.flatnonzero((w.hucre_magaza == v) & ~w.hucre_outlet_akisi)
        konum = np.full(len(w.urunler), -1, dtype=np.int64)
        konum[w.hucre_sku[c]] = np.arange(c.size)
        j = konum[sku]
        var = j >= 0
        stok[i, var] = g.magaza_stok[c][j[var]]
        gerek = np.ceil(tahmin.ileri(g, c, d, d + ufuk) - 1e-9).astype(np.int64)
        fazla[i, var] = np.maximum(stok[i, var] - gerek[j[var]], 0)
    return vs, stok, fazla


def acgozlu(verilebilir: np.ndarray, ihtiyac: np.ndarray, esik: int) -> np.ndarray:
    """[V, n] en çok verebilenden başla; `esik`in altında kamyon kalkmaz (eşitlikte küçük indis)."""
    kalan = ihtiyac.astype(np.int64).copy()
    adet = np.zeros_like(verilebilir)
    bos = np.ones(len(verilebilir), dtype=bool)
    while bos.any():
        teklif = np.minimum(verilebilir, kalan)
        toplam = np.where(bos, teklif.sum(axis=1), -1)
        i = int(np.argmax(toplam))
        if toplam[i] < esik:
            break
        adet[i] = teklif[i]
        kalan -= teklif[i]
        bos[i] = False
    return adet


class Kural(_Acilis):
    def __init__(self, ufuk: int = sb.UFUK, rota_esigi: int = sb.ROTA_ESIGI):
        self.ufuk, self.rota_esigi = int(ufuk), int(rota_esigi)

    def parametreler(self) -> dict:
        return {"ufuk": self.ufuk, "rota_esigi": self.rota_esigi}

    def __call__(self, g, m: int) -> Transferler:
        w = g.dunya
        c, istek, depodan = self._depo(g, m, self.ufuk)
        sku = w.hucre_sku[c]
        parcalar = [(-1, m, sku, depodan)]
        eksik = np.where(sezonluk_hucre(w, c), istek - depodan, 0)
        e = np.flatnonzero(eksik > 0)
        if e.size:
            vs, _, fazla = verici_fazlasi(g, m, sku[e], self.ufuk)
            adet = acgozlu(fazla, eksik[e], self.rota_esigi)
            parcalar += [(int(v), m, sku[e], adet[i]) for i, v in enumerate(vs)]
        return birlestir(parcalar)


def omur(w, sku, d: int) -> tuple[np.ndarray, np.ndarray]:
    """SKU'ların (indirim günü, çıkış günü); ikisi de `d`'den küçük olamaz."""
    o = w.sku_option[sku]
    ind = np.maximum(w.optionlar["indirim_gun"].to_numpy()[o], d)
    return ind, np.maximum(w.optionlar["cikis_gun"].to_numpy()[o], d)


def omurluk_talep(g, c, bas: int, tahminci) -> tuple[np.ndarray, np.ndarray]:
    """Hücrelerin (indirime kadar, indirimden çıkışa kadar) beklenen talebi. `tahminci(bas, bit) → [len(c)]`;
    aynı indirim/çıkış günlü option'lar bir arada hesaplanır (sezon başına bir çift)."""
    w = g.dunya
    ind, cik = omur(w, w.hucre_sku[c], bas)
    d1, d2 = np.zeros(c.size), np.zeros(c.size)
    for i, k in {(int(a), int(b)) for a, b in zip(ind, cik)}:
        v = (ind == i) & (cik == k)
        d1[v], d2[v] = tahminci(bas, i)[v], tahminci(i, k)[v]
    return d1, d2


class Opt(_Acilis):
    """Depo payı `Kural`daki gibi; verici seçimi tamsayılı program (`eniyi.coz`)."""

    def __call__(self, g, m: int) -> Transferler:
        w, d = g.dunya, g.gun
        paket = sb.PAKETLER["orta"]
        c, istek, depodan = self._depo(g, m, self.ufuk)
        sku = w.hucre_sku[c]
        parcalar = [(-1, m, sku, depodan)]
        e = np.flatnonzero(sezonluk_hucre(w, c))
        if e.size:
            ce, se = c[e], sku[e]
            liste = w.urunler["liste_fiyati"].to_numpy(dtype=float)[se]
            alis = w.urunler["alis_fiyati"].to_numpy(dtype=float)[se]
            a = tahmin.acilis_gunu(w, m)
            d1, d2 = omurluk_talep(g, ce, a, lambda i, k: tahmin.ihtiyac(g, m, ce, i, k))
            vs, stok, _ = verici_fazlasi(g, m, se, self.ufuk)
            n = max(int(stok.max(initial=0)), 1)
            kazanc = eniyi.deger(liste, d1, d2, g.magaza_stok[ce] + g.yolda[ce] + depodan[e], n)[None]
            kayip = np.full((vs.size, se.size, n), np.inf)
            for i, v in enumerate(vs):
                t = hucre_tablosu(w, int(v))[se]
                var = np.flatnonzero(t >= 0)
                cv = t[var]
                hepsi = np.flatnonzero((w.hucre_magaza == v) & ~w.hucre_outlet_akisi)
                yer = np.searchsorted(hepsi, cv)
                e1, e2 = omurluk_talep(g, hepsi, d, lambda x, y: tahmin.ileri(g, hepsi, x, y))
                son = eniyi.deger(liste[var], e1[yer], e2[yer], np.zeros(var.size), n)   # j'inci adedin değeri
                for k in range(n):          # verilen k+1'inci adet, rafın sondan k'ıncı adedidir
                    j = stok[i, var] - 1 - k
                    ok = j >= 0
                    kayip[i, var[ok], k] = son[ok, j[ok]]
            birim = paket.toplama_birim_tl + paket.yipranma_orani * alis
            adet = eniyi.coz(kazanc, kayip, np.full((vs.size, 1), paket.kargo_rota_tl), birim)
            parcalar += [(int(v), m, se, adet[i, 0]) for i, v in enumerate(vs)]
        return birlestir(parcalar)

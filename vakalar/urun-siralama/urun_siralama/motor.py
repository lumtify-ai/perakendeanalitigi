"""Online dünya: üretecin tıklama motoru, verilen sıralamayla gün gün. Gizli ilgiyi yalnız burası ve `hakem` bilir."""

from __future__ import annotations

import pickle
from dataclasses import dataclass, field
from functools import lru_cache
from types import SimpleNamespace

import numpy as np
from perakende_veri.v4.crm import online as o

from .sabitler import CIKTI


class Dunya:
    def __init__(self, p: dict):
        self.hz = o._Hazir(**p["hz"], olay_satir={}, olay_fis={})
        self.option_id = p["option_id"]
        self.sabit, self.tohum, (self.bas, self.son) = p["sabit"], p["tohum"], p["pencere"]
        self._wa, kamp = p["w_a"], p["kampanya"]
        self._dunya = SimpleNamespace(kampanya_takvimi=lambda d: kamp[d][None, :])
        self._nufus = SimpleNamespace(magaza=SimpleNamespace(onl=0))
        self.listeler = self.hz.listeler
        self._onbellek: dict = {}
        self.olculen = np.isin(self.hz.liste_turu, (0, 3))      # kategori ve arama; öbür ikisinin sırası tanımından gelir

    def hucreler(self, d: int, siralama) -> o.Hucreler:
        return o.gun_hucreleri(d, self.hz, self._dunya, self._nufus, siralama, self._wa[self.bas + ((d - self.bas) // 7) * 7])

    def lumoda(self, d: int) -> o.Hucreler:
        """Lumoda'nın sırası rastlantısızdır ve kollar arasında aynıdır; bir kez hesaplanır."""
        if d not in self._onbellek:
            self._onbellek[d] = self.hucreler(d, o.lumoda_siralama)
        return self._onbellek[d]

    def gun(self, d: int, hc, tohum: int) -> o.GunSonucu:
        return o.online_gun(d, self.hz, hc, self.sabit, tohum, False)


@lru_cache(1)
def dunya() -> Dunya:
    with open(CIKTI / "dunya.pkl", "rb") as f:
        return Dunya(pickle.load(f))


def dogrula(dn: Dunya, k, son: int) -> dict:
    """Motor, Lumoda'nın sırası ve yayımlanan tohumla kategori ve arama listelerini satır satır yeniden üretiyor mu; üretmiyorsa durur."""
    parca = []
    for d in range(dn.bas, son + 1):
        g = dn.gun(d, dn.lumoda(d), dn.tohum)
        m = dn.olculen[g.liste]
        parca.append(np.stack([np.full(m.sum(), d), g.liste[m], g.sira[m], g.option[m], g.gosterim[m], g.tiklama[m], g.satin_alma[m]]))
    a = np.concatenate(parca, axis=1).T
    l = {x: i for i, x in enumerate(dn.listeler)}
    op = {x: i for i, x in enumerate(dn.option_id)}
    k = k[k.gun <= son]
    b = np.stack([k.gun, k.liste.map(l), k.sira, k.option_id.map(op), k.gosterim, k.tiklama, k.satin_alma], axis=1).astype(np.int64)
    a, b = a[np.lexsort(a.T[::-1])], b[np.lexsort(b.T[::-1])]
    if a.shape != b.shape or (a != b).any():
        raise RuntimeError(f"motor yayımlananı tutmuyor: {a.shape} / {b.shape}")
    return {"satir": int(len(a)), "fark": 0}


@dataclass
class Kayit:
    """Bir yöntemin kendi dünyasında biriken kayıt: [gün, option] tıklama, gösterim, etkin gösterim (gösterim × sıranın öğrenilen payı)."""

    tik: np.ndarray
    gos: np.ndarray
    etkin: np.ndarray
    satis: np.ndarray
    egri: np.ndarray

    @classmethod
    def bos(cls, D: int, O: int, satis: np.ndarray, egri: np.ndarray) -> "Kayit":
        return cls(np.zeros((D, O)), np.zeros((D, O)), np.zeros((D, O)), satis, egri)

    def ekle(self, d: int, g, olculen: np.ndarray) -> None:
        m = olculen[g.liste] & ~g.enjekte
        op, s = g.option[m], g.sira[m] - 1
        np.add.at(self.tik[d], op, g.tiklama[m])
        np.add.at(self.gos[d], op, g.gosterim[m])
        np.add.at(self.etkin[d], op, g.gosterim[m] * self.egri[s])


@dataclass
class Sonuc:
    """Gün × liste: görüntüleme başına beklenen tıklama, bunun bedeni bulunan payı, listeye giremeyen uygun ürün; option × gün sıra ve tıklama."""

    beklenen: np.ndarray
    bedenli: np.ndarray
    agirlik: np.ndarray            # Lumoda'nın görüntüleme payı × günün görüntülemesi
    tik_option: np.ndarray         # beklenen tıklama
    gerceklesen: np.ndarray        # günlük gerçekleşen tıklama (ölçülen listeler)
    satis_sira: np.ndarray         # [gün, liste, 4] o gün satılan adet: kategori listesinin ilk 5, 10, 24 sırasında ve toplam
    sira: dict = field(default_factory=dict)

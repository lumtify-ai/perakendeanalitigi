"""Bir teslim gününün satış karşılığı: aynı v4 simülasyonu, yalnız depodan mağazaya giden malın yolu değişmiş.

Koşu 2022 Temmuz'undan başlar, Lumoda'nın bütün kuralları aynıdır. Motor yolu iki yönde de aynı günden okur: teslim günü
değişen mağazadan depoya dönen mal da o kadar günde varır. Habersiz gecikme dönüşü değiştirmez (`gecikme`).

Bir TAM koşu üç dakikaya, 7 GB belleğe yakındır; motorun çıktısı saklanmaz, `kos` küçük bir özet döner.
"""

from __future__ import annotations

import dataclasses
import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd
from perakende_veri.v4.dunya import Dunya, yolda_gun
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.sabitler import BASLANGIC
from perakende_veri.v4.takvim import gun_indisi

from . import gecikme as _gecikme
from . import sabitler as s

GUN_KM = {1: 100.0, 2: 500.0, 3: 1000.0}  # motor teslim gününü depo uzaklığından okur (`yolda_gun`), en çok 3
EN_COK_GUN = 5  # aktarmadan geçen en uzun yol: 3 + 3 − 1. Motorun takvimi ufkun 8 gün ötesine uzanır
KANALLAR = ("mağaza", "online")


@dataclass(frozen=True)
class Senaryo:
    """Mağaza başına teslim günü (1–`EN_COK_GUN`) ve habersiz gecikme (gün); dünyanın mağaza sırasıyla, online dahil."""

    ad: str
    gun: tuple[int, ...]
    gecikme: tuple[int, ...]

    @property
    def imza(self) -> str:
        """Aynı vektörlerin imzası aynıdır, ada bakmaz: koşu paylaşılır."""
        return hashlib.sha256(repr((self.gun, self.gecikme)).encode()).hexdigest()[:16]


def denetle(gun: Iterable, gecikme: Iterable) -> None:
    """Koşulamayacak günlerde `ValueError`. Dünya istemez: koşucu bütün vektörleri ölçümden önce bununla dener."""
    gun, gecikme = list(gun), list(gecikme)
    if any(int(x) != x for x in (*gun, *gecikme)):
        raise ValueError("gün tam sayı olmalı")
    if not all(1 <= g <= EN_COK_GUN for g in gun) or any(e < 0 for e in gecikme):
        raise ValueError(f"teslim günü 1–{EN_COK_GUN} olmalı, gecikme eksi olamaz")


def senaryo(ad: str, dunya: Dunya, gun: Mapping[str, int] | None, gecikme: Mapping[str, int] | None) -> Senaryo:
    """Verilmeyen mağaza yayımlanan gününde ve zamanındadır. Online depodan satar: günü verilse de değişmez."""
    gun, gecikme = ({} if x is None else dict(x) for x in (gun, gecikme))  # `olcu.gun_vektoru` Series döner
    if not gun.keys() | gecikme.keys() <= set(dunya.magazalar.magaza_id):
        raise ValueError("dünyada olmayan mağaza")
    g = _vektor(dunya, yolda_gun(dunya.depo_mesafe_km), gun)
    e = _vektor(dunya, np.zeros(len(dunya.magazalar)), gecikme)
    denetle(g, e)
    return Senaryo(ad, tuple(map(int, g)), tuple(map(int, e)))


def _vektor(dunya: Dunya, varsayilan: np.ndarray, verilen: Mapping[str, int]) -> list:
    m = dunya.magazalar
    return [v if tip == "Online" else verilen.get(kimlik, v) for kimlik, tip, v in zip(m.magaza_id, m.tip, varsayilan)]


def simule(senaryo: Senaryo, dunya: Dunya, son_gun, yol: int) -> dict:
    """Senaryonun ham motor çıktısı, `son_gun` dahil. `dunya` değişmez. Yol 0 yayımlanan talep, yol p `taban + p` tohumudur.
    Motorun kendisi koşar; kopyası (`gecikme`) yalnız üç günden uzun teslimde ya da habersiz gecikmede."""
    n = gun_indisi(son_gun) + 1
    if not gun_indisi(BASLANGIC) < n <= dunya.gun_sayisi:
        raise ValueError(f"son gün simülasyonun dışında: {son_gun}")
    kisa = [min(g, max(GUN_KM)) for g in senaryo.gun]
    yol_eki = np.array(senaryo.gun) - kisa
    w = dataclasses.replace(dunya, depo_mesafe_km=np.array([GUN_KM[g] for g in kisa]))
    ayar = {"gun_sayisi": n, "talep_tohumu": s.TALEP_TOHUM_TABANI + yol if yol else None}
    if any(senaryo.gecikme) or yol_eki.any():
        return _gecikme.gecikmeli_simule_et()(w, np.array(senaryo.gecikme), yol_eki, **ayar)
    return simule_et(w, **ayar)


def kos(senaryo: Senaryo, dunya: Dunya, son_gun, yol: int) -> dict:
    """Koşar ve özetler (`ozetle`); JSON'a olduğu gibi yazılır. Ad taşımaz: aynı imzalı kollar kaydı paylaşır."""
    return {"imza": senaryo.imza, "yol": yol} | ozetle(simule(senaryo, dunya, son_gun, yol), dunya, son_gun)


def ozetle(ham: Mapping, dunya: Dunya, son_gun) -> dict:
    """Motor çıktısından iki tablo (sütun -> liste), yayımlanan dönemin başından `son_gun`'e.

    `gunluk`: her gün ve kanal (mağaza, online) için `tutar`, `adet`, `maliyet` (adet × alış fiyatı; üçünde de iade eksi),
    `kayip_adet` (karşılanmayan talep) ve `sevk_adet` (o gün depodan mağazalara çıkan). `magaza`: mağaza ve takvim yılı için
    `brut_kar`, o yılın koşulan `gun`'ünden 365 güne çevrilmiş. Yıllar takvim yılıdır, ölçüm penceresi değil: mağazaların
    toplamı `brut_kar(kayit, KAL)`'ı vermez (KAL 2 Ocak'ta başlar).
    """
    bas = gun_indisi(BASLANGIC)
    tarih = pd.date_range(BASLANGIC, son_gun)
    n, m_sayisi = len(tarih), len(dunya.magazalar)

    def al(ad: str, *sutunlar: str) -> list[np.ndarray]:
        t = ham[ad]
        icinde = t["gun"].to_numpy() >= bas
        return [t["gun"].to_numpy()[icinde] - bas, *(t[c].to_numpy()[icinde] for c in sutunlar)]

    def topla(gun: np.ndarray, online: np.ndarray, deger: np.ndarray) -> np.ndarray:
        return np.bincount(gun * 2 + online, weights=deger, minlength=2 * n)

    gun, hucre, adet, tutar = al("satis", "hucre", "adet", "tutar")
    maliyet = adet * dunya.urunler["alis_fiyati"].to_numpy(dtype=float)[dunya.hucre_sku[hucre]]
    online = dunya.hucre_online[hucre]
    g = {"tutar": topla(gun, online, tutar), "adet": topla(gun, online, adet), "maliyet": topla(gun, online, maliyet)}

    yillar, yil = np.unique(tarih.year, return_inverse=True)
    kar = np.bincount(yil[gun] * m_sayisi + dunya.hucre_magaza[hucre], weights=tutar - maliyet,
                      minlength=len(yillar) * m_sayisi)
    yil_gun = np.repeat(np.bincount(yil), m_sayisi)

    gun, hucre, adet = al("gizli_kayip", "hucre", "adet")
    g["kayip_adet"] = topla(gun, dunya.hucre_online[hucre], adet)
    gun, kaynak, hedef, adet = al("sevkiyat", "kaynak", "hedef", "adet")
    depodan = (kaynak < 0) & (hedef >= 0)
    g["sevk_adet"] = topla(gun[depodan], np.zeros(depodan.sum(), dtype=np.int64), adet[depodan])

    return {
        "gunluk": {"tarih": np.repeat(tarih.strftime("%Y-%m-%d"), 2).tolist(), "kanal": list(KANALLAR) * n,
                   **{k: (v.astype(np.int64) if k.endswith("adet") else v).tolist() for k, v in g.items()}},
        "magaza": {"magaza_id": dunya.magazalar["magaza_id"].tolist() * len(yillar),
                   "yil": np.repeat(yillar, m_sayisi).tolist(), "gun": yil_gun.tolist(),
                   "brut_kar": (kar * 365 / yil_gun).tolist()},
    }


def yillik(kayit: Mapping, pencere: tuple[str, str]) -> dict[str, float]:
    """Pencerenin (iki uç dahil) günlük toplamları, mağaza + online, 365 güne çevrilmiş."""
    g = pd.DataFrame(kayit["gunluk"])
    bas, son = (pd.Timestamp(t) for t in pencere)
    if not pd.Timestamp(g.tarih.iloc[0]) <= bas <= son <= pd.Timestamp(g.tarih.iloc[-1]):
        raise ValueError(f"pencere koşunun dışında: {pencere}")
    icinde = g.tarih.between(f"{bas:%Y-%m-%d}", f"{son:%Y-%m-%d}")
    return (g[icinde].drop(columns=["tarih", "kanal"]).sum() * 365 / ((son - bas).days + 1)).to_dict()


def brut_kar(kayit: Mapping, pencere: tuple[str, str]) -> float:
    """Yıllık brüt kâr: tutar − adet × alış fiyatı, iadeler düşülmüş, mağaza + online."""
    y = yillik(kayit, pencere)
    return y["tutar"] - y["maliyet"]

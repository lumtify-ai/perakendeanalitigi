"""Vakanın ölçüsü: toplam saat, Y0'a fark, geç koşulu, manşet kolu, başabaş ve satır tahmininin hatası.

**Toplam saat** = toplayıcı saati + taşıma saati (`tasima.saat`). Taşıma yola bağlı değildir. Fark, aynı toplama
yöntemindeki Y0'a göre **yol başına** alınır, medyan sonra: yollar aynı siparişlerin başka gerçekleşmeleridir. İki toplama
yöntemi (T, D) hiçbir yerde toplanmaz; buradaki her işlev tek yöntemin sonuçlarını alır.

Geç koşulu yan vakanınkidir (`kosul`): her yolda iki geç sayısı da Y0'ınkini aşmaz, biri öbürünü kapatmaz.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from toplama_opt.olcu import kosul_yollar as kosul

from . import tasima
from .beklenen import GECMIS_GUN, beklenen
from .gecmis import Gunluk
from .sabitler import KOL_SIRASI, TASIMA_DK

SINIFLAR = ("gecmisli", "yeni", "obur")


@dataclass(frozen=True, eq=False)
class Sonuc:
    """Bir kolun bir pencerede (ya da bir yılında), bir toplama yöntemiyle ölçümü. `kirilim` ve `calisma` yol başınadır
    (`parca.olc_parca`), `geceler` `tasima.geceler`'in tablosu, `karar` kolun kendi saydığı taşıma (`kollar.Karar`
    alanlarıyla; taşımayı fiyatlamayan kolda boş), `ozet` yerleşimin özeti."""
    kirilim: dict[int, dict]
    calisma: dict[int, dict]
    geceler: pd.DataFrame
    karar: Sequence[Mapping]
    ozet: str


def gece_kayitlari(geceler: pd.DataFrame) -> list[dict]:
    """`tasima.geceler`'in tablosu, JSON'a yazılacak biçimde; `gece_tablosu` geri kurar."""
    return geceler.assign(tarih=geceler.tarih.dt.strftime("%Y-%m-%d")).to_dict("records")


def gece_tablosu(kayitlar: Sequence[Mapping]) -> pd.DataFrame:
    return pd.DataFrame(list(kayitlar), columns=["tarih", *tasima.Gece._fields, "gecis"]).astype(
        {"tarih": "datetime64[ns]", "urun": "int64", "zincir": "int64", "yurume_m": "float64", "gecis": bool})


def toplam(kirilim: Mapping, geceler: pd.DataFrame, dk: float = TASIMA_DK) -> float:
    """Bir yolun toplam saati; taşınan ürün (ve kapalı zincir) başına `dk` dakika."""
    return kirilim["toplayici_saat"] + tasima.saat(geceler, dk)


def toplamlar(x: Sonuc, dk: float = TASIMA_DK) -> dict[int, float]:
    return {yol: toplam(k, x.geceler, dk) for yol, k in x.kirilim.items()}


def fark(kol: Mapping[int, float], y0: Mapping[int, float]) -> dict[int, float]:
    """Yol -> kolun Y0'dan farkı (eksi kazançtır). İki tarafın yolları aynı olmalıdır (`ValueError`)."""
    if kol.keys() != y0.keys():
        raise ValueError(f"yollar eşleşmiyor: {sorted(kol)} ve {sorted(y0)}")
    return {yol: kol[yol] - y0[yol] for yol in sorted(y0)}


def medyan(x: Mapping[int, float]) -> float:
    return statistics.median(x.values())


def manset_kolu(yontem: Mapping[str, Sonuc]) -> tuple[str | None, list[str]]:
    """Bir toplama yönteminin kollarından koşulu geçen Y1–Y5, medyan toplam saat sırasında, ve ilki; geçen yoksa `None`.
    Karşılaştırma kolları aday değildir."""
    gecen = [ad for ad in KOL_SIRASI[1:] if ad in yontem and kosul(yontem[ad].kirilim, yontem["Y0"].kirilim).gecti]
    gecen.sort(key=lambda ad: (medyan(toplamlar(yontem[ad])), ad))
    return (gecen[0] if gecen else None), gecen


def basabas(farklar: Mapping[float, float]) -> float | None:
    """Taşıma dakikası -> fark tablosunun ilk sıfır geçişi, komşu iki nokta arasında doğrusal; geçiş yoksa `None`."""
    dk = sorted(farklar)
    for a, b in zip(dk, dk[1:]):
        x, y = farklar[a], farklar[b]
        if x == 0:
            return float(a)
        if x * y < 0:
            return a + (b - a) * x / (x - y)
    return float(dk[-1]) if farklar[dk[-1]] == 0 else None


def pencere_gunluk(gunluk: Gunluk, pencere) -> pd.DataFrame:
    """Pencerenin satırı olan ürün-günleri: `urun_id, tarih, satir, hacim_dm3` (`yan`'ın iki ölçüsünün girdisi)."""
    a, b = gunluk.gunler.searchsorted([pd.Timestamp(pencere[0]), pd.Timestamp(pencere[1]) + pd.Timedelta(1, "D")])
    i, k = np.nonzero(gunluk.satir[:, a:b])
    return pd.DataFrame({"urun_id": gunluk.urun.to_numpy(object)[i], "tarih": gunluk.gunler[a:b][k],
                         "satir": gunluk.satir[:, a:b][i, k], "hacim_dm3": gunluk.hacim[:, a:b][i, k]})


def tahmin_hatasi(gunluk: Gunluk, urun: pd.DataFrame, liste, gun, son_gun, w: int) -> pd.DataFrame:
    """`gun` gecesinin `[gun, son_gun]` tahmini gerçekleşenle: sınıf başına `urun` (sayısı), `mutlak` (Σ|beklenen −
    gerçek|), `beklenen`, `gercek`. Toplanabilir; hata `mutlak / gercek`'tir. **Geleceği okur**: yalnız raporun
    sınırları içindir, hiçbir şey seçmez.

    Sınıflar `beklenen`'in üç yoludur: `gecmisli` (ilk satırı ≥ 14 gün önce), `yeni` (lansman profili), `obur`."""
    liste, gun, son_gun = pd.Index(liste), pd.Timestamp(gun), pd.Timestamp(son_gun)
    if not gunluk.gunler[0] <= gun <= son_gun <= gunluk.gunler[-1]:
        raise ValueError(f"günlük satırlar ufku kapsamıyor: {gun.date()} … {son_gun.date()}")
    a, b = gunluk.gunler.get_indexer([gun, son_gun])
    yer, u = gunluk.yer(liste), urun.set_index("urun_id").loc[liste]
    ilk = gunluk.once(gun).ilk[yer]
    gecmisli = (ilk >= 0) & (ilk <= a - GECMIS_GUN)
    yeni = ~gecmisli & ~u.devamli.to_numpy(bool) & (u.lansman > gun - pd.Timedelta(GECMIS_GUN, "D")).to_numpy()
    x = beklenen(gunluk, urun, liste, gun, son_gun, w).to_numpy()
    y = gunluk.satir[yer, a:b + 1].sum(axis=1)
    t = pd.DataFrame({"urun": 1, "mutlak": np.abs(x - y), "beklenen": x, "gercek": y})
    return t.groupby(np.where(gecmisli, "gecmisli", np.where(yeni, "yeni", "obur"))).sum().reindex(list(SINIFLAR), fill_value=0)

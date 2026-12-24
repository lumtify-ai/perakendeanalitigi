"""Ürünün önündeki ufukta beklenen toplama satırı ve hız penceresi W (spec §4.4).

Karar günü G'dir; yalnız G'den önceki günlerin satırları okunur (`Gunluk.once`). Ufuk `[G, son_gun]`, iki uç dahil;
ürünün çıkış tarihinden (o gün dahil) sonrası sayılmaz.

- **Geçmişi olan ürün** (ilk satırı ≥ 14 gün önce): son W haftanın günlük ortalaması × ufkun günü. Ürün pencereden
  yeniyse ortalama ilk satırından bu yanadır.
- **Yeni ürün** (geçmişi yok, lansmanı 14 günden yakın ya da ileride): lansmana göre yaş profili. Ufkun günlerine
  düşen yaşlar toplanır; yaş −3'ten başlar, çünkü mağazaların ilk dağıtımı lansmandan 3 gün önce toplanır.
- **Yeni olmayan ama geçmişi de olmayan ürün** (devamlılar dahil): yine W haftanın ortalaması. Satırsız günleri talebin
  yokluğudur; payda ilk satırından değil, ürünün satılabildiği ilk günden sayılır. Hiç satırı yoksa 0.

**Profil** G'yi içeren dönemden bir önceki dönemde lansman görmüş ürünlerindir; dönemler Lumoda'nın yerleşim
aralıklarıdır. G'nin kendi döneminde lansman görenler, kararda görülebilseler de katılmaz. Önceki dönemde lansman yoksa
G'den önceki bütün lansmanlar, o da yoksa 0. Devamlı ürünler hiç katılmaz. Hücre alt kategori ve bedendir; 5'ten az
ürünü varsa alt kategori, o da azsa bütün yeni ürünler.

Bir yaşın değeri hücrenin satırları / ürün-günleridir; ürün-gün yalnız G'den önceyse, verinin içindeyse ve ürünün
çıkışını geçmiyorsa sayılır. Önceki dönem bu dönemden kısa olabilir: görülen son yaştan sonrası, görülen son yedi yaşın
ortalamasını alır. Daha küçük, hiç görülmemiş yaş 0'dır (yalnız lansmanı verinin başından önce olan hücrelerde).
"""

from __future__ import annotations

from collections import defaultdict
from typing import NamedTuple

import numpy as np
import pandas as pd

from .dizilis import ARALIK_BASLARI, _gun_no, _ornek
from .gecmis import Gunluk
from .sabitler import KAL, MAL_ONCE_GUN

GECMIS_GUN = 14        # ilk satırı bu kadar gün önce olan ürünün geçmişi vardır
YAS_BAS = -MAL_ONCE_GUN  # profil mağazaların ilk dağıtımıyla başlar
HUCRE_EN_AZ = 5
KUYRUK_GUN = 7         # görülmemiş son yaşlar bu kadar son yaşın ortalamasıdır; bir hafta, haftanın günleri dengeli
W_IZGARA = (1, 2, 4, 8, 13)  # hafta
W_UFUK = 28            # W, sonraki bu kadar günün satırını öngörmesine göre seçilir
YOK = 1 << 30          # hiç gelmeyen gün


class _Profil(NamedTuple):
    """Hücre başına bir satır. `birikim[h, j]`: ilk `j` yaşın toplamı; `kuyruk[h]`: sonraki her yaşın değeri."""
    hucre: dict  # (alt kategori, beden), alt kategori ya da None (bütün yeni ürünler) -> satır
    birikim: np.ndarray
    kuyruk: np.ndarray

    def yerler(self, alt, beden) -> np.ndarray:
        h, hepsi = self.hucre, self.hucre[None]
        return np.array([h.get((a, b), h.get(a, hepsi)) for a, b in zip(alt, beden, strict=True)], np.int64)

    def toplam(self, yer: np.ndarray, yas: np.ndarray) -> np.ndarray:
        """`YAS_BAS`'tan `yas`'a (hariç) kadar yaşların toplamı."""
        j, n = np.maximum(yas - YAS_BAS, 0), self.birikim.shape[1] - 1
        return self.birikim[yer, np.minimum(j, n)] + self.kuyruk[yer] * np.maximum(j - n, 0)


def _kaynak(lansman: np.ndarray, devamli: np.ndarray, gun: int) -> np.ndarray:
    """Profili veren ürünler (gün numaraları 1970'ten bu yana)."""
    aralik = _gun_no(ARALIK_BASLARI)
    i = np.searchsorted(aralik, gun, side="right") - 1
    if i >= 1 and (onceki := ~devamli & (lansman >= aralik[i - 1]) & (lansman < aralik[i])).any():
        return onceki
    return ~devamli & (lansman < gun)


def _profil(satir: np.ndarray, lansman: np.ndarray, cikis: np.ndarray, alt: np.ndarray, beden: np.ndarray) -> _Profil:
    """`satir`: kaynak ürünlerin karardan önceki günleri; `lansman` ve `cikis` o dizinin gün numaralarıdır."""
    t = satir.shape[1]
    if not len(satir) or not t:
        return _Profil({None: 0}, np.zeros((1, 1)), np.zeros(1))
    yas = np.arange(YAS_BAS, (np.minimum(cikis, t - 1) - lansman).max() + 1)
    gun = lansman[:, None] + yas
    gorulen = (gun >= 0) & (gun < t) & (gun <= cikis[:, None])
    deger = np.where(gorulen, np.take_along_axis(satir, np.clip(gun, 0, t - 1), axis=1), 0)

    uye = defaultdict(list)
    for i, (a, b) in enumerate(zip(alt, beden, strict=True)):
        for h in (None, a, (a, b)):
            uye[h].append(i)
    uye = {h: i for h, i in uye.items() if h is None or len(i) >= HUCRE_EN_AZ}
    pay, payda = (np.array([d[i].sum(axis=0) for i in uye.values()]) for d in (deger, gorulen))
    ortalama = np.divide(pay, payda, out=np.zeros(pay.shape), where=payda > 0)
    kuyruk = np.zeros(len(uye))
    for h in range(len(uye)):
        if len(gorulmus := np.flatnonzero(payda[h])):
            son = gorulmus[-KUYRUK_GUN:]
            kuyruk[h] = pay[h, son].sum() / payda[h, son].sum()
            ortalama[h, gorulmus[-1] + 1:] = kuyruk[h]
    birikim = np.hstack([np.zeros((len(uye), 1)), ortalama.cumsum(axis=1)])
    return _Profil({h: i for i, h in enumerate(uye)}, birikim, kuyruk)


def beklenen(gunluk: Gunluk, urun: pd.DataFrame, liste, gun, son_gun, w: int) -> pd.Series:
    """`liste` ürünlerinin `[gun, son_gun]`'de beklenen satırı, `liste` sırasında. `urun`: `gecmis.urunler`; `w` hafta.

    `gunluk` karar gününden önceki günü kapsamalıdır (`ValueError`); fazlası okunmaz."""
    liste = pd.Index(liste)
    gun, son_gun = map(pd.Timestamp, (gun, son_gun))
    if son_gun < gun:
        raise ValueError(f"ters ufuk: {gun.date()} … {son_gun.date()}")
    if not len(liste):
        return pd.Series(dtype=float, index=liste, name="beklenen")
    g = gunluk.once(gun)
    sifir = _gun_no(gunluk.gunler[:1])[0]
    t = (gun - gunluk.gunler[0]).days  # karar gününün numarası; geçmişin günleri 0 … t − 1
    if t != len(g.gunler):
        raise ValueError(f"günlük satırlar karar gününden önce bitiyor ya da ondan sonra başlıyor: {gun.date()}")

    ui = pd.Index(urun.urun_id).get_indexer(liste)
    if (ui < 0).any():
        raise ValueError(f"bilinmeyen ürün: {_ornek(liste[ui < 0])}")
    yer = g.yer(liste)
    # ürün tablosunun gün numaraları: verinin ilk günü 0
    lansman = _gun_no(urun.lansman) - sifir
    cikis = np.where(urun.cikis.isna(), YOK, _gun_no(urun.cikis) - sifir)
    devamli = urun.devamli.to_numpy(bool)
    lan, cik = lansman[ui], cikis[ui]
    son = np.minimum(cik, (son_gun - gunluk.gunler[0]).days) + 1  # ufkun ürün için bittiği gün (hariç)

    ilk = np.where(g.ilk[yer] < 0, YOK, g.ilk[yer])
    gecmisli = ilk <= t - GECMIS_GUN
    yeni = ~gecmisli & ~devamli[ui] & (lan > t - GECMIS_GUN)

    # hız × gün
    w_bas = max(t - 7 * w, 0)
    payda = t - np.maximum(np.where(gecmisli, ilk, np.maximum(lan + YAS_BAS, 0)), w_bas)
    hiz = g.satir[yer, w_bas:t].sum(axis=1) / np.maximum(payda, 1)
    sonuc = hiz * np.maximum(son - t, 0)

    if yeni.any():
        kaynak = np.flatnonzero(_kaynak(lansman + sifir, devamli, t + sifir))
        alt, beden = urun.alt_kategori.to_numpy(object), urun.beden.to_numpy(object)
        p = _profil(g.satir[g.yer(urun.urun_id.to_numpy(object)[kaynak])], lansman[kaynak], cikis[kaynak], alt[kaynak], beden[kaynak])
        h = p.yerler(alt[ui[yeni]], beden[ui[yeni]])
        bit = np.maximum(son[yeni], t)
        sonuc[yeni] = np.maximum(p.toplam(h, bit - lan[yeni]) - p.toplam(h, t - lan[yeni]), 0)
    return pd.Series(sonuc, index=liste, name="beklenen")


def w_sec(gunluk: Gunluk, urun: pd.DataFrame, pencere=KAL) -> tuple[int, pd.DataFrame]:
    """Hız penceresi: sonraki 28 günün satırını en az hatayla öngören `W_IZGARA` elemanı, eşitlikte küçük olan.

    Pencerenin, sonraki 28 günü de pencerede olan her pazartesisinde geçmişi olan ürünlerin beklenen ve gerçek satırları;
    hata = Σ|beklenen − gerçek| / Σ gerçek, bütün pazartesiler birlikte. Pencereden sonraki satırlar okunmaz. Tablo:
    `w, pazartesi` (sayısı)`, mutlak, gercek, hata`."""
    bas, bit = map(pd.Timestamp, pencere)
    gunluk = gunluk.once(bit + pd.Timedelta(1, "D"))
    if gunluk.gunler[-1] != bit:
        raise ValueError(f"günlük satırlar pencereyi kapsamıyor: {bit.date()}")
    pazartesiler = pd.date_range(bas, bit - pd.Timedelta(W_UFUK - 1, "D"), freq="W-MON")
    mutlak, gercek = np.zeros(len(W_IZGARA)), 0
    bilinen = gunluk.urun.isin(urun.urun_id)
    for gun in pazartesiler:
        t = (gun - gunluk.gunler[0]).days
        i = np.flatnonzero(bilinen & (gunluk.ilk >= 0) & (gunluk.ilk <= t - GECMIS_GUN))
        olan = gunluk.satir[i, t:t + W_UFUK].sum(axis=1)
        gercek += int(olan.sum())
        son_gun = gun + pd.Timedelta(W_UFUK - 1, "D")
        mutlak += [np.abs(beklenen(gunluk, urun, gunluk.urun[i], gun, son_gun, w).to_numpy() - olan).sum() for w in W_IZGARA]
    if not gercek:
        raise ValueError(f"hız penceresi seçilecek satır yok: {bas.date()} … {bit.date()}")
    tablo = pd.DataFrame({"w": W_IZGARA, "pazartesi": len(pazartesiler), "mutlak": mutlak, "gercek": gercek, "hata": mutlak / gercek})
    return W_IZGARA[int(np.argmin(mutlak))], tablo

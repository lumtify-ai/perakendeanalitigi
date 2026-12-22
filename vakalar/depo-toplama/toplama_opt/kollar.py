"""Kollar: `KolGirdisi`'nden bir toplama planı kuran saf fonksiyonlar.

Plan `perakende_veri.lojistik.toplama`'nın belgelediği biçimdedir: `PLAN_SUTUNLARI`, `zincir` ve
isteğe bağlı `serbest_dk` ile `oncelik`. Kimlik sütunları kategorik kalır (bellek); motor ikisini de
kabul eder. Kol gizli gerçeği görmez, plan yola bağlı değildir.

K0 Lumoda'nın bugünkü kuralıdır, motordaki kuralın vaka içindeki yazımı: emir emir, S-şekli yürüyüş,
araba dolunca yeni tur, geliş sırasıyla kuyruk. Yapı taşları (`s_sirasi`, `araba_bol`, `plan_kur`)
öbür kollar için de açıktır. K1–K5 kendi görevlerinde `KOLLAR`'a kaydolur.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import ARABA_HACMI_DM3

from .ayar import Ayar
from .girdi import KolGirdisi

PLAN_SUTUNLARI = ("tarih", "tur_no", "sira", "emir_id", "urun_id", "adet", "lokasyon_id")
EPS = 1e-9  # araba hacmi karşılaştırması (dm³), motorunki


@runtime_checkable
class Kol(Protocol):
    ad: str

    def izgara(self) -> list[Ayar]: ...

    def planla(self, g: KolGirdisi, ayar: Ayar) -> pd.DataFrame: ...


@dataclass(frozen=True)
class FonksiyonKol:
    """Bir plan fonksiyonunu ve ayar ızgarasını `Kol` olarak saran kayıt."""
    ad: str
    fonksiyon: Callable[[KolGirdisi, Ayar], pd.DataFrame]
    ayarlar: tuple[Ayar, ...] = field(default=(Ayar(),))

    def izgara(self) -> list[Ayar]:
        return list(self.ayarlar)

    def planla(self, g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
        return self.fonksiyon(g, ayar)


def bas_isareti(*anahtarlar: np.ndarray) -> np.ndarray:
    """Anahtarlardan biri önceki satırdan farklıysa doğru (ilk satır hep doğru)."""
    yeni = np.ones(len(anahtarlar[0]), bool)
    yeni[1:] = False
    for a in anahtarlar:
        yeni[1:] |= a[1:] != a[:-1]
    return yeni


def s_sirasi(grup: np.ndarray, x: np.ndarray, y: np.ndarray, lokasyon_no: np.ndarray) -> np.ndarray:
    """Satırların (grup, S-şekli) sırası: koridorlar artan x ile; grubun ilk koridorunda önden arkaya,
    sonrakilerde yön her koridorda döner; aynı rafta `lokasyon_no` yönle birlikte."""
    o = np.lexsort((lokasyon_no, y, x, grup))
    yeni_grup = bas_isareti(grup[o])
    kor = np.cumsum(bas_isareti(grup[o], x[o]))
    ilk = np.maximum.accumulate(np.where(yeni_grup, kor, 0))
    yon = np.where((kor - ilk) % 2 == 1, -1, 1)
    return o[np.lexsort((yon * lokasyon_no[o], yon * y[o], x[o], grup[o]))]


def araba_bol(grup: np.ndarray, hacim: np.ndarray) -> np.ndarray:
    """Tur başı işareti: her grup yeni tur açar; grup içinde sıradaki satır arabaya
    (`ARABA_HACMI_DM3`) sığmıyorsa yeni tur açılır. Tek başına sığmayan satır tek başına turdur."""
    yeni = bas_isareti(grup)
    bas = np.flatnonzero(yeni)
    bit = np.append(bas[1:], len(grup))
    ust = ARABA_HACMI_DM3 + EPS
    for a, b in ((bas[k], bit[k]) for k in np.flatnonzero(np.add.reduceat(hacim, bas) > ust)):
        dolu = 0.0
        for i, v in enumerate(hacim[a:b].tolist(), int(a)):
            if dolu > 0 and dolu + v > ust:
                yeni[i] = True
                dolu = 0.0
            dolu += v
    return yeni


def plan_kur(g: KolGirdisi, sira: np.ndarray, yeni_tur: np.ndarray) -> pd.DataFrame:
    """`g.satir`'ın `sira` dizilişinden ve tur başı işaretinden plan. Diziliş iş gününe göre sıralı
    olmalıdır; `tur_no` gün içinde 0'dan, `sira` tur içinde 1'den başlar, `zincir` emirdir."""
    st = g.satir
    gun = st.is_gunu.to_numpy()[sira]
    tur, i = np.cumsum(yeni_tur) - 1, np.arange(len(sira))
    emir_id = st.emir_id.array.take(sira)
    return pd.DataFrame({
        "tarih": gun,
        "tur_no": (tur - np.maximum.accumulate(np.where(bas_isareti(gun), tur, 0))).astype(np.int32),
        "sira": (i - np.maximum.accumulate(np.where(yeni_tur, i, 0)) + 1).astype(np.int32),
        "emir_id": emir_id,
        "urun_id": st.urun_id.array.take(sira),
        "adet": st.adet.to_numpy()[sira],
        "lokasyon_id": st.lokasyon_id.array.take(sira),
        "zincir": emir_id,
    }, copy=False)


def k0_lumoda(g: KolGirdisi, ayar: Ayar | None = None) -> pd.DataFrame:
    """K0: Lumoda'nın bugünkü planı. Emirler geliş sırasıyla (`emir_no`), her emir kendi turlarında ve
    tek toplayıcıda. Ayar kullanılmaz."""
    st = g.satir
    no = st.emir_no.to_numpy()
    o = s_sirasi(no, st.x.to_numpy(), st.y.to_numpy(), st.lokasyon_no.to_numpy())
    return plan_kur(g, o, araba_bol(no[o], st.hacim_dm3.to_numpy()[o]))


KOLLAR: dict[str, Kol] = {
    "K0": FonksiyonKol("K0", k0_lumoda),
}

"""Plan kurmanın yapı taşları: Lumoda'nın turları ve satır dizilişinden plan tablosu.

Plan `perakende_veri.lojistik.toplama`'nın belgelediği biçimdedir: `PLAN_SUTUNLARI`, `zincir` ve
isteğe bağlı `serbest_dk` ile `oncelik`. Kimlik sütunları kategorik kalır (bellek); motor ikisini de
kabul eder. Bir plan iki diziyle taşınır: `g.satir`'ın plandaki dizilişi (satır numaraları) ve her
satır için "yeni tur burada başlar" işareti.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import ARABA_HACMI_DM3

from .girdi import KolGirdisi

PLAN_SUTUNLARI = ("tarih", "tur_no", "sira", "emir_id", "urun_id", "adet", "lokasyon_id")
EPS = 1e-9  # araba hacmi karşılaştırması (dm³), motorunki
ARABA_UST = ARABA_HACMI_DM3 + EPS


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
    for a, b in ((bas[k], bit[k]) for k in np.flatnonzero(np.add.reduceat(hacim, bas) > ARABA_UST)):
        dolu = 0.0
        for i, v in enumerate(hacim[a:b].tolist(), int(a)):
            if dolu > 0 and dolu + v > ARABA_UST:
                yeni[i] = True
                dolu = 0.0
            dolu += v
    return yeni


def lumoda_turlari(g: KolGirdisi, grup: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Lumoda'nın kuralıyla (diziliş, tur başı işareti): her grup S-şekli sırasıyla toplanır, araba
    dolunca yeni tur açılır. `grup` satır başına grup numarasıdır; verilmezse emir (`emir_no`)."""
    st = g.satir
    grup = st.emir_no.to_numpy() if grup is None else grup
    o = s_sirasi(grup, st.x.to_numpy(), st.y.to_numpy(), st.lokasyon_no.to_numpy())
    return o, araba_bol(grup[o], st.hacim_dm3.to_numpy()[o])


def plan_kur(g: KolGirdisi, sira: np.ndarray, yeni_tur: np.ndarray, gun: np.ndarray | None = None,
             zincir: np.ndarray | None = None, **ekler: np.ndarray) -> pd.DataFrame:
    """`g.satir`'ın `sira` dizilişinden ve tur başı işaretinden plan. Emir başına verilenler (`emir_no`
    sırasında): `gun` iş günü (yoksa emrin doğal günü), `zincir` zincirin adını veren emrin numarası
    (yoksa emrin kendisi), `ekler` isteğe bağlı plan sütunları. Diziliş iş gününe göre sıralı
    olmalıdır; `tur_no` gün içinde 0'dan, `sira` tur içinde 1'den başlar."""
    st = g.satir
    no = st.emir_no.to_numpy()[sira]
    gun = (g.emir.is_gunu.to_numpy() if gun is None else gun)[no]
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
        "zincir": emir_id if zincir is None else pd.Categorical.from_codes(zincir[no], dtype=emir_id.dtype),
        **{ad: deger[no] for ad, deger in ekler.items()},
    }, copy=False)

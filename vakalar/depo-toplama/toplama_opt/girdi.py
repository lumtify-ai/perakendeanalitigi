"""Doğal toplama günü ve kolların gördüğü girdi.

Doğal gün, emrin toplandığı en erken iş günüdür: emrin tarihi; o günün son vardiya bitişinde ya da
sonra düşen online emirde ertesi gün. Bir pencere doğal güne göre kesilir: önceki günün gece
siparişleri pencerenin ilk sabahına girer, son günün gece siparişleri pencerede yoktur (R1).

`KolGirdisi` kolların okuyabildiği her şeydir. Emir ve satır tabloları büyük olduğundan (manşet
≈ 2,4 M emir, 6,6 M satır) metin sütunları kategorik, sayılar dar türdedir. Değişmezler:

- `emir` geliş sırasındadır: (`is_gunu`, `etkin_dk`, `emir_id`). Satır numarası `emir_no`'dur;
- `satir` `emir_no` sırasındadır, bir emrin satırları bitişiktir ve kaynak sırasını korur;
- `satir.emir_id`'nin kategori kodu `emir_no`, `satir.lokasyon_id`'ninki `lokasyon`'un satır
  numarasıdır. `urun_id`'nin kodu kaynağa bağlıdır, sıralamada kullanılmaz.

İş gününe göre dakika: `etkin_dk` ve `etkin_kesim_dk`, emrin `is_gunu`'nün 00:00'ına göredir
(`dusme_dk` ve `kesim_dk` ise tablodaki gibi emrin kendi tarihine göre). Gece devreden emrin
`etkin_dk`'si eksidir.

`veri` ördek tipidir (`veri.tablolar` sözlüğü olan her şey); ölçüm motoru içe aktarılmaz.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import pandas as pd

ONLINE = "online"
GUN = np.timedelta64(1, "D")


def gun_dizini(bas, bit) -> pd.DatetimeIndex:
    """Penceredeki her gün, iki uç dahil. Ters pencere `ValueError`."""
    g = pd.date_range(pd.Timestamp(bas).normalize(), pd.Timestamp(bit).normalize(), name="tarih")
    if not len(g):
        raise ValueError(f"boş pencere: {bas} … {bit}")
    return g


def son_vardiya_bitisi(vardiya: pd.DataFrame) -> np.ndarray:
    """Hafta günü (Pzt=0) başına kişisi olan son vardiyanın bitişi (dk); vardiyasız gün −inf."""
    son = np.full(7, -np.inf)
    b = vardiya[vardiya.kisi > 0].groupby("haftanin_gunu").bit_dk.max()
    son[b.index.to_numpy()] = b.to_numpy()
    return son


def is_gunu(emir: pd.DataFrame, vardiya: pd.DataFrame) -> pd.Series:
    """Emir başına doğal toplama günü (`emir`'in indeksiyle)."""
    tarih = emir.tarih.to_numpy("datetime64[ns]")
    son = son_vardiya_bitisi(vardiya)[emir.tarih.dt.dayofweek.to_numpy()]
    ertesi = (emir.tip == ONLINE).to_numpy() & (emir.dusme_dk.to_numpy() >= son)
    return pd.Series(tarih + ertesi.astype(np.int64) * GUN, index=emir.index, name="is_gunu")


def pencere_kes(veri, gunler: pd.DatetimeIndex) -> tuple[pd.DataFrame, pd.DataFrame, np.ndarray]:
    """Doğal günü `gunler`'in iki ucu arasında olan emirler (`is_gunu` sütunuyla, kaynak
    sırasında), onların satırları ve satır başına emrin sıra numarası."""
    e, st = veri.tablolar["toplama_emri"], veri.tablolar["toplama_satiri"]
    ig = is_gunu(e, veri.tablolar["vardiya"])
    ic = ((ig >= gunler[0]) & (ig <= gunler[-1])).to_numpy()
    if not ic.any():
        raise ValueError(f"pencerede emir yok: {gunler[0].date()} … {gunler[-1].date()}")
    e = e[ic].assign(is_gunu=ig[ic]).reset_index(drop=True)
    no = pd.Index(e.emir_id).get_indexer(st.emir_id)
    return e, st[no >= 0].reset_index(drop=True), no[no >= 0]


@dataclass(frozen=True, eq=False)
class KolGirdisi:
    """Modül belgesindeki değişmezlerle bir pencerenin emirleri, satırları ve depo tabloları.

    `emir`: emir_id, tip, hedef, tarih, dusme_dk, kesim_dk, is_gunu, etkin_dk, etkin_kesim_dk, online.
    `satir`: emir_no, emir_id, urun_id, adet, lokasyon_id, x, y, seviye, lokasyon_no, hacim_dm3
    (satırın toplam hacmi: adet × ürün hacmi), online, dusme_dk, kesim_dk, is_gunu, etkin_dk."""
    gunler: pd.DatetimeIndex
    emir: pd.DataFrame
    satir: pd.DataFrame
    lokasyon: pd.DataFrame
    vardiya: pd.DataFrame
    toplayici: pd.DataFrame


def _kod(anahtar: pd.Series, deger: pd.Series, ad: str) -> np.ndarray:
    """`deger`'in `anahtar`'daki satır numaraları; bulunmayan `ValueError`."""
    i = pd.Index(anahtar).get_indexer(deger)
    if (i < 0).any():
        raise ValueError(f"bilinmeyen {ad}: {sorted(set(deger[i < 0].astype(str)))[:5]}")
    return i


def kol_girdisi(veri, bas, bit) -> KolGirdisi:
    """Doğal günü `[bas, bit]` içinde olan emirlerin kol girdisi."""
    tb = veri.tablolar
    gunler = gun_dizini(bas, bit)
    e, st, no = pencere_kes(veri, gunler)

    # emir: geliş sırası
    kayma = 1440 * ((e.is_gunu.to_numpy() - e.tarih.to_numpy("datetime64[ns]")) // GUN).astype(np.int64)
    dusme, kesim = e.dusme_dk.to_numpy(), e.kesim_dk.to_numpy()
    e = e.assign(tip=e.tip.astype("category"), hedef=e.hedef.astype("category"),
                 dusme_dk=dusme.astype(np.int32), kesim_dk=kesim.astype(np.int32),
                 etkin_dk=(dusme - kayma).astype(np.int32), etkin_kesim_dk=(kesim - kayma).astype(np.int32),
                 online=(e.tip == ONLINE).to_numpy())
    id_sira = np.arange(len(e))
    if not e.emir_id.is_monotonic_increasing:
        id_sira[np.argsort(e.emir_id.to_numpy(object), kind="stable")] = np.arange(len(e))
    o = np.lexsort((id_sira, e.etkin_dk.to_numpy(), e.is_gunu.to_numpy().view(np.int64)))
    yeni_no = np.empty(len(e), np.int32)
    yeni_no[o] = np.arange(len(e), dtype=np.int32)
    e = e.iloc[o].reset_index(drop=True)

    # satır: emir sırası, birleştirilmiş sütunlar
    no = yeni_no[no]
    o = np.argsort(no, kind="stable")
    no, st = no[o], st.iloc[o]
    lok = tb["depo_lokasyon"].reset_index(drop=True)
    li = _kod(lok.lokasyon_id, st.lokasyon_id, "lokasyon_id")
    fizik = tb["urun_fizik"]
    birim = fizik.hacim_dm3.to_numpy(float)[_kod(fizik.urun_id, st.urun_id, "urun_id")]
    adet = st.adet.to_numpy()
    satir = pd.DataFrame({
        "emir_no": no,
        "emir_id": pd.Categorical.from_codes(no, categories=pd.Index(e.emir_id)),
        "urun_id": st.urun_id.astype("category").array,
        "adet": adet.astype(np.int32),
        "lokasyon_id": pd.Categorical.from_codes(li, categories=pd.Index(lok.lokasyon_id)),
        "x": lok.x.to_numpy(float)[li], "y": lok.y.to_numpy(float)[li],
        "seviye": lok.seviye.to_numpy(np.int8)[li],
        "lokasyon_no": lok.lokasyon_no.to_numpy(np.int32)[li],
        "hacim_dm3": adet * birim,
        **{c: e[c].to_numpy()[no] for c in ("online", "dusme_dk", "kesim_dk", "is_gunu", "etkin_dk")},
    }, copy=False)
    return KolGirdisi(gunler=gunler, emir=e, satir=satir, lokasyon=lok.copy(),
                      vardiya=tb["vardiya"].copy(), toplayici=tb["toplayici"].copy())


def gune_kes(g: KolGirdisi, gunler: Iterable) -> KolGirdisi:
    """Yalnız doğal günü `gunler`'de olan emirlerin girdisi; numaralar yeniden verilir. Günler
    bitişik olmak zorunda değildir. Boş liste ya da pencerede olmayan gün `ValueError`."""
    k = pd.DatetimeIndex(sorted(set(pd.DatetimeIndex(list(gunler)).normalize())), name="tarih")
    if not len(k) or len(k.difference(g.gunler)):
        raise ValueError(f"boş ya da pencerede olmayan gün: {[str(d.date()) for d in k.difference(g.gunler)[:5]]}")
    return emir_sec(g, g.emir.is_gunu.isin(k).to_numpy(), k)


def emir_sec(g: KolGirdisi, ic: np.ndarray, gunler: pd.DatetimeIndex) -> KolGirdisi:
    """Yalnız `ic` (emir başına) emirlerin girdisi, günleri `gunler` olan pencereyle; numaralar yeniden
    verilir."""
    e = g.emir[ic].reset_index(drop=True)
    st = g.satir[ic[g.satir.emir_no.to_numpy()]].reset_index(drop=True)
    no = (np.cumsum(ic, dtype=np.int32) - 1)[st.emir_no.to_numpy()]
    st["emir_no"] = no
    st["emir_id"] = pd.Categorical.from_codes(no, categories=pd.Index(e.emir_id))
    return KolGirdisi(gunler=gunler, emir=e, satir=st, lokasyon=g.lokasyon, vardiya=g.vardiya,
                      toplayici=g.toplayici)

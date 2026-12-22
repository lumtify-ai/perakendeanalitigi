"""Ölçüm: bir pencerenin tabloları, katmanın toplama ölçümü ve geç koşulu.

Pencere doğal toplama gününe göre kesilir (`girdi`): tablolarda ve ölçülen günlerde yalnız pencerenin
işi vardır, `gunler` her zaman pencerenin bütün günleridir (R1). Pencerenin dışına itilen iş motorda
`ValueError` verir.

`olc`, katmanın özetine üç sayı ekler. Motor beklemeyi saate katmaz ve turları geciktirmek aynı anda
süren turu, dolayısıyla sıkışıklığı ve saati düşürür (R5); saatteki farkın ne kadarının daha az iş, ne
kadarının daha az sıkışıklık olduğu bunlarla ayrılır:

- `bekleme_saat`: toplayıcının boş kaldığı an (vardiya başı ya da önceki turunun bitişi) ile sıradaki
  turunun başlangıcı arasındaki süreler. Son turdan sonraki boşluk sayılmaz (R2);
- `ortalama_aktif`: turların başladığı anda süren tur sayısının tur ortalaması;
- `sikisiksiz_saat`: Σ tur süresi × sıkışıklık çarpanı. Aynı turlar aynı kişilerle, sıkışıklık hiç
  olmasa kaç saat sürerdi.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from perakende_veri.lojistik.gizli import gizli_gercek
from perakende_veri.lojistik.olc import LojistikVeri, toplama_olc
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI
from perakende_veri.lojistik.tablolar import KATMAN_SURUMU
from perakende_veri.lojistik.toplama import vardiya_kadrosu

from .girdi import GUN, gun_dizini, pencere_kes
from .sabitler import OKUNAN_TABLOLAR, YOLLAR


@dataclass
class PencereVerisi(LojistikVeri):
    """Bir pencerenin `LojistikVeri`'si ve ölçülecek günleri."""
    gunler: pd.DatetimeIndex | None = None


# ---------------------------------------------------------------------------
# Okuma ve pencere
# ---------------------------------------------------------------------------


def pencere_oku(bas, bit, dizin: Path = CIKTI_DIZINI) -> LojistikVeri:
    """Yayımlanan katmandan yalnız `OKUNAN_TABLOLAR`; emir ve satırlar `[bas − 1 gün, bit]` tarihli
    emirlerinki. Bütün katmanı okumadan `kol_girdisi` ve `pencere_verisi`'ne yeter. Satırın metin
    sütunları kategoriktir. Satır dosyasında tarih yoktur: `emir_id` türün içinde tarihle arttığından
    önce tür başına `emir_id` aralığı okunur, sonra emirlere göre süzülür."""
    gunler = gun_dizini(bas, bit)
    meta = json.loads((Path(dizin) / "meta.json").read_text(encoding="utf-8"))
    if meta.get("katman_surumu") != KATMAN_SURUMU:
        raise ValueError(f"katman sürümü {meta.get('katman_surumu')}, beklenen {KATMAN_SURUMU}")
    p = Path(dizin) / "parquet"
    tb = {ad: pd.read_parquet(p / f"{ad}.parquet") for ad in OKUNAN_TABLOLAR
          if ad not in ("toplama_emri", "toplama_satiri")}
    e = pd.read_parquet(p / "toplama_emri.parquet", filters=[
        ("tarih", ">=", gunler[0] - GUN), ("tarih", "<=", gunler[-1])])
    if not len(e):
        raise ValueError(f"katmanda emir yok: {gunler[0].date()} … {gunler[-1].date()}")
    aralik = e.groupby("tip").emir_id.agg(["min", "max"])
    st = pq.read_table(p / "toplama_satiri.parquet",
                       filters=[[("emir_id", ">=", a), ("emir_id", "<=", b)]
                                for a, b in aralik.itertuples(index=False)])
    # süzdükten sonra kodlanır: dosyadan sözlükle okumak süzülen satırların da kimliklerini taşırdı
    st = st.to_pandas(strings_to_categorical=True)
    ic = pd.Index(e.emir_id).get_indexer(st.emir_id) >= 0
    tb |= {"toplama_emri": e, "toplama_satiri": st if ic.all() else st[ic].reset_index(drop=True)}
    return LojistikVeri(tb, int(meta["tohum"]))


def pencere_verisi(veri: LojistikVeri, bas, bit, ayirma_sn: float) -> PencereVerisi:
    """Yalnız pencerenin emirleri ve satırları (yayımlanan sütunlarla), öbür tablolar olduğu gibi ve
    ayırma süresi (`toplama_ayar`). `veri` değişmez."""
    gunler = gun_dizini(bas, bit)
    e, st, _ = pencere_kes(veri, gunler)
    return PencereVerisi({**veri.tablolar, "toplama_emri": e.drop(columns="is_gunu"), "toplama_satiri": st,
                          "toplama_ayar": pd.DataFrame({"ayirma_sn": [float(ayirma_sn)]})},
                         veri.tohum, gunler)


# ---------------------------------------------------------------------------
# Ölçüm
# ---------------------------------------------------------------------------


def bekleme_saat(tur: pd.DataFrame, vardiya: pd.DataFrame, toplayici: pd.DataFrame) -> float:
    """Tur tablosundan (`tarih, toplayici_id, bas_dk, bit_dk`) toplam bekleme, saat (modül belgesi)."""
    kadro = vardiya_kadrosu(vardiya, toplayici)
    t = pd.DataFrame({"tarih": tur.tarih, "haftanin_gunu": tur.tarih.dt.dayofweek,
                      "toplayici_id": tur.toplayici_id, "bas": tur.bas_dk, "bit": tur.bit_dk})
    t = t.merge(kadro[["haftanin_gunu", "toplayici_id", "bas_dk"]], how="left", validate="m:1",
                on=["haftanin_gunu", "toplayici_id"])
    t = t.sort_values(["tarih", "toplayici_id", "bas"], kind="stable")
    bosalma = t.groupby(["tarih", "toplayici_id"], sort=False).bit.shift().fillna(t.bas_dk)
    return float((t.bas - bosalma).sum(skipna=False) / 60)


def olc(plan: pd.DataFrame, pveri: PencereVerisi, yol: int) -> dict:
    """Planı pencerenin bütün günlerinde, `yol`'da ölçer: `toplama_olc`'un özeti ve `bekleme_saat`,
    `ortalama_aktif`, `sikisiksiz_saat` (modül belgesi)."""
    o = toplama_olc(plan, pveri, yol, gunler=pveri.gunler)
    aktif = o.tur.aktif_toplayici.to_numpy()
    carpan = gizli_gercek(yol, pveri.tohum).sikisiklik_carpani(aktif)
    sure = (o.tur.bit_dk - o.tur.bas_dk).to_numpy()
    return {**o.ozet,
            "bekleme_saat": bekleme_saat(o.tur, pveri.tablolar["vardiya"], pveri.tablolar["toplayici"]),
            "ortalama_aktif": float(np.mean(aktif)),
            "sikisiksiz_saat": float((sure * carpan).sum() / 60)}


# ---------------------------------------------------------------------------
# Koşul
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Kosul:
    gecti: bool                   # her yolda iki geç sayısı da Lumoda'nınkini aşmadı
    tutan_yol: int                # ikisinin birden aşmadığı yol sayısı
    asim_magaza: dict[int, int]   # aşan yol -> Lumoda'yı kaç geç mağaza emriyle aştı
    asim_online: dict[int, int]   # aşan yol -> kaç geç online emirle


def kosul(kol: pd.DataFrame, lumoda: pd.DataFrame, yollar: Sequence[int] = YOLLAR) -> Kosul:
    """Geç koşulu. `kol` ve `lumoda` yol başına `olc` özetidir (indeks yol; `kesimi_kacan_magaza`,
    `kesimi_kacan_online`). Mağaza ve online ayrı sınanır: birinin fazlası öbürünün azıyla kapanmaz.
    İki özetin de yolları tam `yollar` olmalı, geç sayısı eksik (NaN) olmamalıdır (`ValueError`)."""
    beklenen = sorted(yollar)
    for ad, d in (("kol", kol), ("Lumoda", lumoda)):
        if not beklenen or sorted(d.index) != beklenen:
            raise ValueError(f"{ad} yolları {list(d.index)}, beklenen {beklenen}")
        if d[["kesimi_kacan_magaza", "kesimi_kacan_online"]].isna().any(axis=None):
            raise ValueError(f"eksik geç sayısı: {ad}")

    def asim(sutun: str) -> dict[int, int]:
        fark = (kol[sutun] - lumoda[sutun].reindex(kol.index)).sort_index()
        return {int(y): int(f) for y, f in fark.items() if f > 0}

    m, o = asim("kesimi_kacan_magaza"), asim("kesimi_kacan_online")
    asan = m.keys() | o.keys()
    return Kosul(gecti=not asan, tutan_yol=len(kol) - len(asan), asim_magaza=m, asim_online=o)

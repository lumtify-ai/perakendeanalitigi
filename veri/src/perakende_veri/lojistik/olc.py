"""Olcum motorunun dis yuzu: seriler yalniz bunu kullanir.

- `LojistikVeri`: yayimlanan katman tablolarinin sozlugu (`LojistikVeri.oku(dizin)` parquet
  dosyalarindan okur). Seriler ve motor yalniz bu tablolari gorur.
- `rota_olc`, `toplama_olc`, `ag_olc`, `iade_olc`: `gizli_gercek(yol)`'u kurup cekirdegi
  yayimlanan tablolarla cagiran ince sariclar. Gizli gercek yalniz burada (ve `gizli`'de)
  kurulur; hicbir tabloya yazilmaz.
- `lumoda_planlari`: Lumoda'nin bugunku rota, toplama ve iade planlari. Planlar HER ZAMAN
  tam pencerede kurulur, sonra `gunler`'e kesilir: iade planinin rezerv imleci planin ilk
  gunune baglidir (dongu gunler boyunca surer), dilimden kurulan plan baska gozler secerdi.
- `yollarda_olc` ve `medyan`: ayni plani yollarda (0..4) olcer; mansetteki sayi yol
  medyanidir. Yol 0 yayimlanan dunyadir.

Olcum gunleri:
- rota: planin gunleri.
- toplama: `gunler` verilmezse planin, KENDI tarihli emri bulunan gunleri. Son vardiyadan
  sonra dusen online emir ertesi gun toplanir; yalniz bu tasan emirleri tasiyan gun
  (orn. tam pencere planinda 2025-12-30) olculmez, o emirler onceki gunun emirleri olarak
  dogrulanir. `lumoda_planlari(veri, gunler)`'in dilimi bu kuralla `gunler`'i olcer.
- iade, ag: cekirdegin kurali (`gunler` verilmezse planin / teslimatin butun gunleri).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import json

import numpy as np
import pandas as pd

from . import ag, iade, rota, toplama
from .gizli import gizli_gercek
from .sabitler import CIKTI_DIZINI, LOJ_TOHUM, YOLLAR
from .tablolar import KATMAN_SURUMU, TABLOLAR

__all__ = [
    "LojistikVeri", "rota_olc", "toplama_olc", "ag_olc", "iade_olc", "lumoda_planlari",
    "yollarda_olc", "medyan",
]


@dataclass
class LojistikVeri:
    """Yayimlanan katman. `tohum` katmanin kuruldugu tohumdur (gizli gercek de onunla
    kurulur); yayimlanan katman `LOJ_TOHUM` iledir. `oku` tohumu `meta.json`'dan alir."""

    tablolar: dict[str, pd.DataFrame]
    tohum: int = LOJ_TOHUM

    @classmethod
    def oku(cls, dizin: Path = CIKTI_DIZINI, tohum: int | None = None) -> LojistikVeri:
        """`dizin/parquet/<tablo>.parquet` dosyalarini `TABLOLAR` sirasiyla okur. Tohum
        `dizin/meta.json`'dandir; `tohum` verilip ondan farkliysa `ValueError` (baska tohumla
        olcmek yayimlanan gerceklesenleri vermezdi). `meta.json` yoksa `FileNotFoundError`."""
        dizin = Path(dizin)
        pq = dizin / "parquet"
        eksik = [ad for ad in TABLOLAR if not (pq / f"{ad}.parquet").exists()]
        if eksik:
            raise FileNotFoundError(f"{pq}: eksik tablo {eksik}")
        mp = dizin / "meta.json"
        if not mp.exists():
            raise FileNotFoundError(f"{mp} yok (katman `uret.yaz` ile yazilmali)")
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("katman_surumu") != KATMAN_SURUMU:
            raise ValueError(f"katman surumu {m.get('katman_surumu')}, beklenen {KATMAN_SURUMU}")
        if tohum is not None and int(tohum) != int(m["tohum"]):
            raise ValueError(f"tohum {tohum} katmanin tohumu {m['tohum']} ile celisiyor ({mp})")
        return cls({ad: pd.read_parquet(pq / f"{ad}.parquet") for ad in TABLOLAR},
                   tohum=int(m["tohum"]))


def _gun_dizisi(gunler) -> np.ndarray:
    return np.unique(pd.to_datetime(pd.Series(list(gunler))).dt.normalize()
                     .to_numpy("datetime64[ns]"))


def _emir_tarihi(plan: pd.DataFrame, emir: pd.DataFrame) -> np.ndarray:
    i = pd.Index(emir.emir_id).get_indexer(plan.emir_id)
    if (i < 0).any():
        raise ValueError("planda toplama_emri'nde olmayan emir_id")
    return emir.tarih.to_numpy("datetime64[ns]")[i]


# ---------------------------------------------------------------------------
# Lumoda'nin planlari
# ---------------------------------------------------------------------------


def lumoda_planlari(veri: LojistikVeri, gunler: Sequence[pd.Timestamp] | None = None
                    ) -> dict[str, pd.DataFrame]:
    """Lumoda'nin `rota`, `toplama` ve `iade` planlari, yayimlanan tablolardan.

    Tam pencerede kurulur, `gunler` verilirse kesilir: rota ve iade o gunlerin satirlari;
    toplama o gunlerde toplanan satirlar ve o gunlerin emirlerinin ertesi gune tasan
    satirlari (son vardiyadan sonra dusen online emirler)."""
    t = veri.tablolar
    d = t["dugum"]
    magaza = d.loc[d.tip == "magaza", ["dugum_id", "sehir"]].rename(columns={"dugum_id": "magaza_id"})
    r = rota.lumoda_rota_plani(t["teslimat"], magaza, t["mesafe"], t["magaza_teslim"])
    tp = toplama.lumoda_toplama_plani(t["toplama_emri"], t["toplama_satiri"], t["depo_lokasyon"],
                                      t["urun_fizik"], t["vardiya"])
    ip = iade.lumoda_iade_plani(t["iade_gelis"], t["urun_fizik"], t["depo_lokasyon"],
                                koli_tablosu=t["koli_tipi"])
    if gunler is not None:
        g = _gun_dizisi(gunler)
        r = r[np.isin(r.tarih.to_numpy("datetime64[ns]"), g)].reset_index(drop=True)
        sec = (np.isin(tp.tarih.to_numpy("datetime64[ns]"), g)
               | np.isin(_emir_tarihi(tp, t["toplama_emri"]), g))
        tp = tp[sec].reset_index(drop=True)
        ip = ip[np.isin(ip.tarih.to_numpy("datetime64[ns]"), g)].reset_index(drop=True)
    return {"rota": r, "toplama": tp, "iade": ip}


# ---------------------------------------------------------------------------
# Sariclar: gizli gercegi kurar, cekirdegi yayimlanan tablolarla cagirir
# ---------------------------------------------------------------------------


def rota_olc(plan: pd.DataFrame, veri: LojistikVeri, yol: int,
             hedef_varis: pd.Series | None = None) -> rota.RotaOlcumu:
    """Rota planini yolda olcer (`rota.rota_olc_cekirdek`). `hedef_varis` verilmezse
    yayimlanan `teslimat.varis_tarihi`."""
    return rota.rota_olc_cekirdek(plan, veri.tablolar, gizli_gercek(yol, veri.tohum), hedef_varis)


def toplama_olc(plan: pd.DataFrame, veri: LojistikVeri, yol: int,
                gunler: Sequence[pd.Timestamp] | None = None) -> toplama.ToplamaOlcumu:
    """Toplama planini yolda olcer (`toplama.toplama_olc_cekirdek`). `gunler` verilmezse
    planin kendi tarihli emri bulunan gunleri (modul belgesi). Olculen gunler disinda kalan
    plan satirlari sessizce dusmez: sayilari `ozet["olculmeyen_satir"]`'dadir."""
    if plan is None or len(plan) == 0:
        # cekirdek bos plani reddeder (Review Focus 4); reddetmeseydi anahtar yine olurdu
        o = toplama.toplama_olc_cekirdek(plan, veri.tablolar, gizli_gercek(yol, veri.tohum),
                                         gunler)
        o.ozet["olculmeyen_satir"] = 0
        return o
    pt = pd.to_datetime(plan.tarih).dt.normalize().to_numpy("datetime64[ns]")
    if gunler is None:
        kendi = pt == _emir_tarihi(plan, veri.tablolar["toplama_emri"])
        gunler = pd.DatetimeIndex(np.unique(pt[kendi]))
    o = toplama.toplama_olc_cekirdek(plan, veri.tablolar, gizli_gercek(yol, veri.tohum), gunler)
    o.ozet["olculmeyen_satir"] = int((~np.isin(pt, _gun_dizisi(gunler))).sum())
    return o


def ag_olc(acik: Sequence[str], veri: LojistikVeri, yol: int,
           atama: Mapping[str, str] | None = None,
           gunler: Sequence[pd.Timestamp] | None = None) -> ag.AgOlcumu:
    """Acik tesislerle agi yolda olcer (`ag.ag_olc_cekirdek`)."""
    return ag.ag_olc_cekirdek(acik, veri.tablolar, gizli_gercek(yol, veri.tohum), atama, gunler)


def iade_olc(plan: pd.DataFrame, veri: LojistikVeri, yol: int,
             gunler: Sequence[pd.Timestamp] | None = None) -> iade.IadeOlcumu:
    """Iade planini yolda olcer (`iade.iade_olc_cekirdek`)."""
    return iade.iade_olc_cekirdek(plan, veri.tablolar, gizli_gercek(yol, veri.tohum), gunler)


# ---------------------------------------------------------------------------
# Yollar ve medyan
# ---------------------------------------------------------------------------


def yollarda_olc(olc_fn: Callable, plan, veri: LojistikVeri, yollar: Sequence[int] = YOLLAR,
                 **kw) -> pd.DataFrame:
    """`olc_fn(plan, veri, yol, **kw)`'yu her yolda cagirir; yol basina `ozet` (indeks `yol`).
    `ag_olc` icin `plan` acik tesis listesidir."""
    satir = [{"yol": int(y), **olc_fn(plan, veri, int(y), **kw).ozet} for y in yollar]
    return pd.DataFrame(satir).set_index("yol")


def medyan(df: pd.DataFrame) -> pd.Series:
    """Sayisal ozet sutunlarinin yol medyani (mansetteki sayi). Yalniz sayisal anahtarlar:
    sayisal olmayan sutunlar (orn. ag olcumunun `acik` listesi) dusulur. NaN atlanir: bir
    yolda bos olan anahtarin medyani kalan yollardandir; butun yollarda bossa NaN."""
    return df.select_dtypes("number").median()

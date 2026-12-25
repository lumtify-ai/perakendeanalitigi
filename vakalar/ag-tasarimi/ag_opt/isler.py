"""İşçi süreçte koşan işler (satış hariç, `satis_isi`): veriyi okur, pencereye keser, ölçer, dosyasına yazar.

Buradaki her satır saklanan sayıyı belirler, modül bu yüzden tazelik anahtarındadır. Hangi işlerin koşacağına `kosucu` karar
verir.
"""

from __future__ import annotations

import dataclasses
import functools
import hashlib
from collections.abc import Callable, Sequence
from pathlib import Path

import pandas as pd
from perakende_veri.lojistik import ag
from perakende_veri.lojistik.olc import LojistikVeri

from . import atama, kollar, olcu, pazartesi, tasima
from .altyapi import gecici_yol, oku_json, yaz_json, yerine_koy
from .kollar import Tanim

Oku = Callable[[], LojistikVeri]
Pencere = tuple[str, str]
Atama = tuple[tuple[str, str], ...]


@dataclasses.dataclass(frozen=True)
class AgIsi:
    """Bir ağ ölçümünün bütün girdileri; `dosya` hepsini taşır."""

    tanim: Tanim
    yol: int
    sinir: int | None = None
    atama: Atama | None = None
    tarife: float = 1
    hacim: int = 1

    @property
    def dosya(self) -> str:
        parcalar = [f"{self.tanim.ad}_y{self.yol}"]
        if self.sinir is not None:
            parcalar.append(f"s{self.sinir}")
        if self.atama is not None:
            parcalar.append("a" + hashlib.sha256(repr(sorted(self.atama)).encode()).hexdigest()[:8])
        parcalar += [f"t{self.tarife:g}"] * (self.tarife != 1) + [f"h{self.hacim}"] * (self.hacim != 1)
        return "_".join(parcalar) + ".json"


@functools.lru_cache(maxsize=1)
def pencere_verisi(oku: Oku, pencere: Pencere) -> LojistikVeri:
    """Yalnız penceredeki teslimatlar: kalibrasyon işi manşet döneminin malını göremez."""
    veri = oku()
    t = veri.tablolar["teslimat"]
    t = t[t.tarih.between(*map(pd.Timestamp, pencere))].reset_index(drop=True)
    return dataclasses.replace(veri, tablolar=veri.tablolar | {"teslimat": t})


def ag_isi(oku: Oku, pencere: Pencere, is_: AgIsi, hedef: Path) -> None:
    veri = kollar.veri_hazirla(is_.tanim, pencere_verisi(oku, pencere), is_.tarife, is_.hacim)
    gunler = pd.date_range(*pencere)
    o = olcu.olc(kollar.kur(is_.tanim, veri, is_.yol, gunler, is_.sinir, is_.atama), veri, is_.yol, gunler)
    yaz_json(o.sozluk(), hedef)


def oku_olcum(yol: Path) -> olcu.Olcum:
    return olcu.Olcum.sozlukten(oku_json(yol))


def atama_isi(oku: Oku, pencere: Pencere, t: Tanim, hedef: Path) -> None:
    """Maliyete göre atama. `teslimatsiz_magaza`: pencerede malı olmayan mağazalar; şehrinde başka mağaza da yoksa Gebze'ye
    bağlanır (`gebzeye_dusen_sehir`)."""
    veri = kollar.veri_hazirla(t, pencere_verisi(oku, pencere))
    a = atama.maliyet(t.tesis, veri, kollar.kural_kur(t, veri), pd.date_range(*pencere))
    d = veri.tablolar["dugum"]
    sehir = d[d.tip == "magaza"].set_index("dugum_id").sehir
    malli = sehir.index.isin(veri.tablolar["teslimat"].hedef)
    yaz_json({"atama": a, "acilir": any(x != ag.GEBZE for x in a.values()),
              "sehirler": {x: sorted({sehir[m] for m, y in a.items() if y == x}) for x in t.tesis[1:]},
              "teslimatsiz_magaza": sorted(sehir.index[~malli]),
              "gebzeye_dusen_sehir": sorted(set(sehir[~malli]) - set(sehir[malli]))}, hedef)


# --- Rota yöntemiyle kontrol: yalnız pazartesiler ---------------------------------------------------


def pazartesiler(pencere: Pencere) -> pd.DatetimeIndex:
    return pd.date_range(*pencere, freq="W-MON")


def plan_isi(oku: Oku, pencere: Pencere, kol: str, gun: pd.Timestamp, sinir: int, hedef: Path) -> None:
    p = pazartesi.plan(kol, pencere_verisi(oku, pencere), gun, sinir)
    gecici = gecici_yol(hedef)
    p.to_parquet(gecici, index=False)
    yerine_koy(gecici, hedef)


def pazartesi_isi(oku: Oku, pencere: Pencere, kol: str, sinir: int, planlar: Sequence[Path], yollar: Sequence[int], hedef: Path) -> None:
    """Penceredeki bütün pazartesilerin yol yol ölçümü. K3 ve K5 saklanan `planlar`'dan, K5_yuk K5'inkilerden; A0 ve A2 burada
    planlanır. `donemeyen`: sınırın ötesinde K5'in kamyona geri alamadığı teslimatlar."""
    veri, gunler = pencere_verisi(oku, pencere), pazartesiler(pencere)
    malli = gunler[gunler.isin(veri.tablolar["teslimat"].tarih)]
    if kol == "A0":
        plan = pazartesi.girdi(veri, malli, sinir).lumoda_rota
    elif kol == "A2":
        plan = pd.concat([pazartesi.plan("yuk", veri, g, sinir) for g in malli], ignore_index=True)
    else:
        plan = pd.concat([pd.read_parquet(y) for y in planlar], ignore_index=True)
        if kol == "K5_yuk":
            plan = pazartesi.cevir(plan, veri)
    yaz_json({"kol": kol, "sinir": sinir, "pazartesi": len(gunler), "donemeyen": pazartesi.donemeyen(veri, gunler, sinir),
              "yollar": {y: pazartesi.olc(plan, veri, y, gunler) for y in yollar}}, hedef)

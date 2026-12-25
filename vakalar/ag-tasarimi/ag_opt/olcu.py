"""Ağ ölçümü: bir kol (açık tesisler, taşıma kuralı, atama) motorla (`ag_olc`) ölçülür, vakanın tabloları eklenir."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd
from perakende_veri.lojistik import ag
from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.olc import LojistikVeri, ag_olc
from perakende_veri.lojistik.rota import RotaOlcumu

from . import tasima
from .tasima import Kural

TABLOLAR = ("tesis", "magaza", "haftalik")


@dataclass(frozen=True)
class Kol:
    ad: str
    tesis: tuple[str, ...]  # açık tesisler, Gebze dahil
    kural: Kural
    atama: Mapping[str, str] | None = None  # mağaza -> tesis; verilmeyen mağaza motorun varsayılanıyla


@dataclass
class Olcum:
    """Bir kolun bir yoldaki ölçümü.

    `ozet` motorunkine ekler: `donem_kamyon_tl`, `donem_parsiyel_tl`; `repl_gun` (replenishment adediyle ağırlıklı **hedef**
    gün: satış koşusu onu görür, kazanılan gün ondan sayılır); `gun1_pay`, `gun2_pay`, `gun3_pay` (bütün adedin hedefi 1, 2, 3
    gün olan payı; 1'den eksiği aktarmadan 4 günde alandır); `repl_gun_gerceklesen` (kamyonun yolda kaldığı günler dahil);
    `kamyonlu_teslimat`; `gec` ve `gec_rota` (`gecler`). Motorunkiler: `ort_hedef_gun` hedef, `ort_teslim_gun` gerçekleşen gündür.

    `tesis` motorun tablosudur. `magaza` bütün mağazalardır: `magaza_id, sehir, tesis_id, hedef_gun, teslimat, palet,
    parsiyel_pay` (teslimat sayısıyla; teslimatı yoksa boş), `son_ayak_tl` (sefer bedeli palete bölünür). `haftalik` hafta
    başına üç değişken kalemdir. TL'ler dönem toplamıdır; yalnız `ozet`'in ve `tesis`'in `yillik_*` alanları yıllıktır.
    """

    ad: str
    yol: int
    ozet: dict
    tesis: pd.DataFrame
    magaza: pd.DataFrame
    haftalik: pd.DataFrame

    def sozluk(self) -> dict:
        """JSON'a yazılacak hal; `sozlukten` geri kurar."""
        return {"ad": self.ad, "yol": self.yol, "ozet": self.ozet, **{t: getattr(self, t).to_dict("list") for t in TABLOLAR}}

    @classmethod
    def sozlukten(cls, d: Mapping) -> Olcum:
        return cls(**{**d, **{t: pd.DataFrame(d[t]) for t in TABLOLAR}})


def _atama(kol: Kol, veri: LojistikVeri) -> pd.Series:
    t = veri.tablolar
    return ag._atama(list(kol.tesis), kol.atama, t["dugum"], t["mesafe"], t["aday_tesis"])


def gun_vektoru(kol: Kol, veri: LojistikVeri) -> pd.Series:
    """Mağaza -> çıkıştan sonra kaçıncı gün varması hedeflenir (1–3, aktarmadan geçen 4 olabilir); motorun hedef günü.
    Bütün mağazalar."""
    a, t = _atama(kol, veri), veri.tablolar
    hava = t["mesafe"].set_index(["kaynak", "hedef"]).hava_km
    gun = ag._hedef_gun(a.to_numpy(), a.index.to_numpy(), t["aday_tesis"].set_index("tesis_id"), hava)
    return pd.Series(gun, index=a.index, name="hedef_gun")


def olc(kol: Kol, veri: LojistikVeri, yol: int, gunler) -> Olcum:
    with tasima.uygula(kol.kural):
        o = ag_olc(list(kol.tesis), veri, yol, kol.atama, gunler)
    t = o.teslimat.assign(hafta=_hafta(o.teslimat.tarih))
    son = pd.concat([x[["teslimat_id", "tl"]] for x in (tasima.palete_bol(o.rota.durak, o.rota.sefer), o.rota.parsiyel)])
    t["son_ayak_tl"] = t.teslimat_id.map(son.groupby("teslimat_id").tl.sum())
    return Olcum(kol.ad, yol, o.ozet | _ek_ozet(o, t, veri), o.tesis, _magaza(kol, t, veri), _haftalik(o, t, veri))


def _hafta(tarih: pd.Series) -> pd.Series:
    """ISO haftasının pazartesisi, `YYYY-AA-GG`."""
    return (tarih - pd.to_timedelta(tarih.dt.weekday, unit="D")).dt.strftime("%Y-%m-%d")


def _ek_ozet(o: ag.AgOlcumu, t: pd.DataFrame, veri: LojistikVeri) -> dict:
    adet = t.adet / t.adet.sum()
    repl = t.teslimat_id.map(veri.tablolar["teslimat"].set_index("teslimat_id").adet_replenishment)
    return {
        "donem_kamyon_tl": o.rota.ozet["tl_rota"], "donem_parsiyel_tl": o.rota.ozet["tl_parsiyel"],
        "repl_gun": float((t.hedef_gun_sayisi * repl).sum() / repl.sum()),
        "repl_gun_gerceklesen": float((t.teslim_gun * repl).sum() / repl.sum()),
        **{f"gun{g}_pay": float(adet[t.hedef_gun_sayisi == g].sum()) for g in (1, 2, 3)},
        "kamyonlu_teslimat": int((~t.parsiyel).sum()), **gecler(o.rota, veri),
    }


def gecler(o: RotaOlcumu, veri: LojistikVeri) -> dict[str, int]:
    """`gec`: kamyonla gidip penceresini ya da gününü kaçıran teslimat sayısı. `gec_rota`: Rota dizisinin tanımı, bunlar ile
    Lumoda'nın kamyonla gönderip planın parsiyele verdikleri."""
    d = o.durak
    gec = set(d.teslimat_id[d.pencere_ihlali | d.gun_kaymasi])
    # Lumoda yalnız Gebze'den, sınırına kadar kamyonla gider; hangi teslimatın kamyonlu olduğu uzaklıktan bellidir
    km = veri.tablolar["mesafe"].query("kaynak == @ag.DEPO_DUGUM").set_index("hedef").km
    itilen = set(o.parsiyel.teslimat_id[o.parsiyel.hedef.map(km) <= ls.PARSIYEL_ESIK_KM])
    return {"gec": len(gec), "gec_rota": len(gec | itilen)}


def _magaza(kol: Kol, t: pd.DataFrame, veri: LojistikVeri) -> pd.DataFrame:
    dugum = veri.tablolar["dugum"]
    m = dugum.loc[dugum.tip == "magaza", ["dugum_id", "sehir"]].set_index("dugum_id").rename_axis("magaza_id")
    olculen = t.groupby("hedef").agg(teslimat=("teslimat_id", "size"), palet=("palet", "sum"),
                                     parsiyel_pay=("parsiyel", "mean"), son_ayak_tl=("son_ayak_tl", "sum"))
    m = m.assign(tesis_id=_atama(kol, veri), hedef_gun=gun_vektoru(kol, veri)).join(olculen)
    dolu = {"teslimat": 0, "palet": 0, "son_ayak_tl": 0.0}
    return m.fillna(dolu).astype({"teslimat": np.int64, "palet": np.int64}).reset_index()


def _haftalik(o: ag.AgOlcumu, t: pd.DataFrame, veri: LojistikVeri) -> pd.DataFrame:
    el = t.tesis_id.map(veri.tablolar["aday_tesis"].set_index("tesis_id").el_degistirme_tl_palet)
    h = t.assign(el_degistirme_tl=t.palet * el).groupby("hafta")[["son_ayak_tl", "el_degistirme_tl"]].sum()
    ana_hat = o.ana_hat.tl.groupby(_hafta(o.ana_hat.donem)).sum()
    return h.assign(ana_hat_tl=ana_hat.reindex(h.index, fill_value=0.0)).reset_index()

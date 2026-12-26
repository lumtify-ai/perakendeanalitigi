"""Kollar: açık tesisler, taşıma kuralı, atama.

Taşıma kuralları kapanıştır, süreçler arasında taşınmaz. Koşucu bu yüzden `Tanim` gönderir; işçi `veri_hazirla` ve `kur` ile
ölçülecek `olcu.Kol`'u yapar. Kural ölçülen verinin tablolarını okur: tarife ya da hacim değişince karar da değişir.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import pandas as pd
from perakende_veri.lojistik import ag
from perakende_veri.lojistik.olc import LojistikVeri, ag_olc
from perakende_veri.lojistik.rota import RotaOlcumu

from . import atama as _atama
from . import girdi, tasima
from .olcu import Kol

HIZ, MALIYET = "hiz", "maliyet"


@dataclass(frozen=True)
class Tanim:
    ad: str
    tesis: tuple[str, ...]  # açık tesisler, Gebze dahil
    kural: str  # lumoda (830 km), sinir, yuk, geriye
    atama: str | None = None  # `HIZ` ya da `MALIYET`; yalnız Gebze'de yok
    aktarma: bool = False  # Ankara stoklu depo değil, aktarma (`sabitler.ANKARA_AKTARMA`)


_G = ag.GEBZE
_TESISLER = {3: ("IZMIR", False), 4: ("ANKARA", True), 5: ("ANKARA", False), 6: ("ADANA", False)}


def _tesisli(ek: str, kural: str) -> list[Tanim]:
    return [Tanim(f"A{i}{ek}_{a}", (_G, tesis), kural, a, aktarma)
            for i, (tesis, aktarma) in _TESISLER.items() for a in (HIZ, MALIYET)]


MERDIVEN = {t.ad: t for t in (Tanim("A0", (_G,), "lumoda"), Tanim("A1", (_G,), "sinir"), Tanim("A2", (_G,), "yuk"),
                              *_tesisli("", "yuk"))}
# Manşet adayı değildir: bugünkü kuralla tesisler, birden çok tesis, ölçülen bedelle seçen "geriye bakınca".
KONTROL = {t.ad: t for t in (*_tesisli("x", "lumoda"),
                             Tanim("coklu_IA", (_G, "IZMIR", "ANKARA"), "yuk", HIZ),
                             Tanim("coklu_ID", (_G, "IZMIR", "ADANA"), "yuk", HIZ),
                             Tanim("coklu_AD", (_G, "ANKARA", "ADANA"), "yuk", HIZ),
                             Tanim("coklu_uc", (_G, "IZMIR", "ANKARA", "ADANA"), "yuk", HIZ),
                             Tanim("geriye", (_G,), "geriye"))}
KOLLAR = MERDIVEN | KONTROL
ADAYLAR = tuple(ad for ad in MERDIVEN if ad not in ("A0", "A1"))  # manşet ağ bunlardan seçilir


def taban(ad: str) -> str:
    """Kolun karşılaştırıldığı yalnız Gebze'li kol: kural aynı kalır, yalnız tesis eklenir."""
    return "A0" if KOLLAR[ad].kural == "lumoda" else "A2"


def veri_hazirla(t: Tanim, veri: LojistikVeri, tarife: float = 1, hacim: int = 1) -> LojistikVeri:
    """Kolun ölçüleceği veri. Değişmeyen tablo yeniden hesaplanmaz; `veri`'ye dokunulmaz."""
    if t.aktarma:
        veri = girdi.aktarma_ankara(veri)
    if tarife != 1:
        veri = girdi.tarife(veri, tarife)
    return veri if hacim == 1 else girdi.hacim(veri, hacim)


def kur(t: Tanim, veri: LojistikVeri, yol: int, gunler, sinir: float | None = None,
        atama: Mapping[str, str] | Sequence[tuple[str, str]] | None = None) -> Kol:
    """`veri` `veri_hazirla`'nınkidir. `sinir` yalnız A1'in, `atama` yalnız maliyet atamalı kollarındır; ikisi de KAL'da
    seçilmiştir."""
    if (t.kural == "sinir") != (sinir is not None):
        raise ValueError(f"{t.ad}: sınır yalnız ve hep A1'e verilir")
    if (t.atama == MALIYET) != (atama is not None):
        raise ValueError(f"{t.ad}: atama yalnız ve hep maliyet atamalı kola verilir")
    kural = kural_kur(t, veri, yol, gunler, sinir)
    return Kol(t.ad, t.tesis, kural, _atama.hiz(t.tesis, veri) if t.atama == HIZ else None if atama is None else dict(atama))


def kural_kur(t: Tanim, veri: LojistikVeri, yol: int = 0, gunler=None, sinir: float | None = None) -> tasima.Kural:
    match t.kural:
        case "lumoda":
            return tasima.lumoda
        case "sinir":
            return tasima.sinir(sinir)
        case "yuk":
            return tasima.yuke_gore(veri.tablolar)
        case "geriye":
            return tasima.secilen(geriye_secimi(veri, yol, gunler))
    raise ValueError(f"bilinmeyen kural: {t.kural}")


def geriye_secimi(veri: LojistikVeri, yol: int, gunler) -> frozenset:
    """Yalnız Gebze'den, bütün mal kamyonla giderken **ölçülen** sefer bedeli parsiyelden pahalı olan teslimatlar. Sonucu
    gören tek seçimdir: uygulanamaz, yüke göre kuralın kaçırdığı en çok parayı verir."""
    with tasima.uygula(tasima.secilen(frozenset())):
        o = ag_olc([_G], veri, yol, None, gunler).rota
    return tasima.parsiyeli_ucuz(o.durak, olculen_bedel(o, veri))


def olculen_bedel(o: RotaOlcumu, veri: LojistikVeri) -> pd.DataFrame:
    """Gebze'nin seferleri, `tasima.sefer_bedeli`'nin sütunlarıyla; `kamyon_tl` planlanan değil, ölçülen bedeldir."""
    plan = o.durak[[*tasima.SEFER, "sira", "teslimat_id", "pay"]].merge(o.sefer[[*tasima.SEFER, "arac_tipi"]], on=tasima.SEFER)
    planlanan = tasima.sefer_bedeli(plan, veri.tablolar["teslimat"], veri.tablolar, ag.DEPO_DUGUM)
    olculen = o.sefer[[*tasima.SEFER, "tl"]].rename(columns={"tl": "kamyon_tl"})
    return planlanan.drop(columns="kamyon_tl").merge(olculen, on=tasima.SEFER)

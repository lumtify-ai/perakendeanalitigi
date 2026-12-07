"""K4 Araç ve yükleme: K3'ün birleştirmesi, üstüne iki karar.

**Uzak teslimat** (`uzak_adaylar`). Lumoda'nın parsiyel teslimatları da birleşmeye aday olur.
Aday, teslimatın tek duraklı kendi araç rotasıdır (yükü taşıyan en küçük uygun tip, basamaklı
kalkış, `birlestirme.rota_kur`); bir tipe sığmayan ya da tek başına sürüş sınırını aşan teslimat
aday olmaz, parsiyel kalır. Tek başına maliyeti (`birlestir`'in `tekil_tl`'si)
`min(parsiyel TL, kendi araç TL'si)`; kendi aracıyla pay 0'da planlanan ihlali varsa kendi aracı
seçenek değildir, maliyeti parsiyel TL'dir. Parsiyelin zaman modeli yoktur, bu yüzden adayın
ihlali birleşme koşulu 3'te 0 sayılır: onu taşıyan birleşik rota, rotalı parçasından fazla ihlal
planlamaz. Birleşmeden sonra tek kalan aday, kendi araç TL'si parsiyelden ucuz değilse (ya da
ihlalliyse) parsiyel kalır. Lumoda'nın rotalı teslimatı parsiyele itilmez.

**Tip** (`tip_secenekleri`). Rotanın her uygun tipinde (`zaman.uygun_tipler`: yük ve
`max_arac_tipi`) K2'nin sefer adımı (`pencere.sefer_sec`) sırayı ve kalkışı verir; TL öz araçla
(`birlestirme.rota_tl`). Tip, sürüş sınırını aşıyorsa (`pencere.surus_siniri_icinde`) ya da pay
0'da planlanan ihlali birleşmenin tipindekinden (yükü taşıyan en küçük tip) fazlaysa seçenek
değildir; birleşmenin tipi her zaman seçenektir.

**Filo** (`filo_sec`). Gün başına her rota en ucuz seçeneğiyle başlar (eşitlikte küçük tip). Gün
TL'si öz TL'lerin toplamı artı tip başına öz filoyu aşan rota sayısı × `sefer_tl × (KIRALIK_PRIM −
1)`; hangi rotanın kiralık olduğu toplamı değiştirmez. Sonra açgözlü iyileştirme: gün TL'sini en
çok düşüren tek değişiklik (bir rotayı boş öz aracı olan başka bir seçeneğine almak) uygulanır,
iyileşme `EPS`'i aşmayana dek; eşitlikte rota sırası, sonra küçük tip. Değişikliğin farkı gün TL'sindeki
gerçek farktır (Ruling R19): çıkılan tip doluysa onun primi düşer, girilen tip doluysa onun primi
eklenir. Boş öz araç şartıyla ikincisi hep 0'dır; fark gerçek olduğundan her adım gün TL'sini düşürür
ve iyileştirme şarttan bağımsız olarak biter.

**Plan** (`gun_plani`). Tip içinde rotalar ilk durağın `teslimat_id`'si (eşitlikte durak ve pay
dizileri) sırasıyla; ilk `oz` tanesi öz, gerisi kiralık (planın niyeti). `rota_no` gün içinde
(kiralık, ilk durak, duraklar, paylar) sırasıyla: her tipte öz rotalar önce gelir, motorun
kiralık sayımı (`zaman.plan_seferleri`) niyetle aynı olur.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import NamedTuple

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import KIRALIK_PRIM

from . import birlestirme, pencere, sira, zaman
from .ayar import Ayar
from .birlestirme import Rota
from .girdi import KolGirdisi
from .sabitler import DEPO, EPS, PARSIYEL

BOYUTLAR = ("palet", "hacim", "agirlik")


class Uzak(NamedTuple):
    adaylar: list[Rota]          # tek duraklı, ihlali 0 sayılmış, `teslimat_id` sırasıyla
    tekil_tl: dict[str, float]   # birleşmede tek başına maliyet
    parsiyel_tl: dict[str, float]
    kendi_araci: frozenset[str]  # tek kalırsa kendi aracıyla gider (ihlalsiz ve parsiyelden ucuz)


@dataclass(frozen=True)
class Secenek:
    duraklar: tuple[str, ...]
    paylar: tuple[float, ...]
    cikis_dk: float
    tl: float   # öz araçla planlanan TL
    ihlal: int  # pay 0 ile planlanan ihlal


@dataclass(frozen=True)
class AracRotasi:
    rota_no: int
    tip: str
    kiralik: bool  # planın niyeti
    duraklar: tuple[str, ...]
    paylar: tuple[float, ...]
    cikis_dk: float


def _gunun(df: pd.DataFrame, tarih) -> pd.DataFrame:
    return df[pd.to_datetime(df.tarih).dt.normalize() == pd.Timestamp(tarih).normalize()]


def kendi_araci_izinli(r: Rota) -> bool:
    """R18: uzak teslimat tek başına kendi aracıyla ancak pay 0'da planlanan ihlali yoksa gider
    (`r`: teslimatın tek duraklı `birlestirme.rota_kur` rotası)."""
    return r.ihlal == 0


def uzak_adaylar(tarih, g: KolGirdisi, ayar: Ayar) -> Uzak:
    """Günün Lumoda parsiyel teslimatlarından modül belgesinin adayları."""
    _, parsiyel = sira.lumoda(g)
    p = _gunun(parsiyel, tarih)
    ptl = {t: float(x) for t, x in zip(p.teslimat_id, zaman.parsiyel_tl(p, g))}
    adaylar, tekil, kendi = [], {}, set()
    for t in sorted(ptl):
        r = birlestirme.rota_kur((t,), (1.0,), g, ayar)
        if r is None or not pencere.surus_siniri_icinde(r.duraklar, r.paylar, r.tip, g, ayar):
            continue
        if kendi_araci_izinli(r) and r.tl < ptl[t] - EPS:
            kendi.add(t)
        tekil[t] = min(r.tl, ptl[t]) if kendi_araci_izinli(r) else ptl[t]
        adaylar.append(replace(r, ihlal=0))
    return Uzak(adaylar, tekil, ptl, frozenset(kendi))


def tip_secenekleri(tarih, r: Rota, g: KolGirdisi, ayar: Ayar) -> dict[str, Secenek]:
    """Rotanın tip seçenekleri, küçükten büyüğe (modül belgesi). `r.tip` her zaman içindedir."""
    b = zaman.baglam(g)
    secenek = {}
    for tip in zaman.uygun_tipler(birlestirme.yuk(r.duraklar, r.paylar, b), r.duraklar, g):
        dr, pr, cikis = pencere.sefer_sec(tarih, 0, DEPO, tip, list(r.duraklar), list(r.paylar), g, ayar)
        if tip != r.tip and not pencere.surus_siniri_icinde(dr, pr, tip, g, ayar):
            continue
        c = zaman.cizelge(dr, pr, tip, cikis, g)
        secenek[tip] = Secenek(tuple(dr), tuple(pr), cikis, birlestirme.rota_tl(c, tip, g), c.ihlal)
    taban = secenek[r.tip].ihlal
    return {t: s for t, s in secenek.items() if t == r.tip or s.ihlal <= taban}


def filo_sec(tl: Sequence[Mapping[str, float]], g: KolGirdisi) -> list[str]:
    """Rota başına tip: `tl[i]` i. rotanın seçenek → öz TL'si. En ucuz başlangıç ve açgözlü
    iyileştirme (modül belgesi)."""
    b = zaman.baglam(g)
    oz = {t: b.arac[t].oz for t in b.tipler}
    ek = {t: b.arac[t].sefer_tl * (KIRALIK_PRIM - 1) for t in b.tipler}
    sirali = [sorted(s, key=lambda t: b.arac[t].sira) for s in tl]
    tip = []
    for s, sr in zip(tl, sirali):
        en = sr[0]
        for t in sr[1:]:
            if s[t] < s[en] - EPS:
                en = t
        tip.append(en)
    n = Counter(tip)
    while True:
        en_iyi = None
        for i, (s, sr) in enumerate(zip(tl, sirali)):
            t = tip[i]
            for u in sr:
                if u == t or n[u] >= oz[u]:
                    continue
                d = s[u] - s[t] - (ek[t] if n[t] > oz[t] else 0.0) + (ek[u] if n[u] >= oz[u] else 0.0)
                if d < -EPS and (en_iyi is None or d < en_iyi[0] - EPS):
                    en_iyi = (d, i, u)
        if en_iyi is None:
            return tip
        _, i, u = en_iyi
        n[tip[i]] -= 1
        n[u] += 1
        tip[i] = u


def gun_rotalari(tarih, g: KolGirdisi, ayar: Ayar) -> tuple[list[Rota], list[str]]:
    """Günün tip seçiminden önceki rotaları (sabit parçalar, sonra birleşmiş rotalar; `gun_plani`'nın
    tip seçeneklerine giren sırayla) ve parsiyel kalan teslimatları (`teslimat_id` sırasıyla)."""
    sabit, aday = birlestirme.baslangic(tarih, g, ayar)
    uzak = uzak_adaylar(tarih, g, ayar)
    hepsi = [*aday, *uzak.adaylar]
    son = birlestirme.birlestir(hepsi, birlestirme.tasarruflar([r.duraklar[0] for r in hepsi], g, ayar),
                                g, ayar, uzak.tekil_tl)
    tek_uzak = {r.duraklar[0] for r in son if len(r.duraklar) == 1 and r.duraklar[0] in uzak.tekil_tl}
    kalan = tek_uzak - uzak.kendi_araci
    parsiyel = sorted(set(uzak.parsiyel_tl) - {t for r in son for t in r.duraklar} | kalan)
    return [*sabit, *(r for r in son if not (len(r.duraklar) == 1 and r.duraklar[0] in kalan))], parsiyel


def gun_plani(tarih, g: KolGirdisi, ayar: Ayar) -> tuple[list[AracRotasi], list[str]]:
    """Günün rotaları (`rota_no` sırasıyla) ve parsiyel kalan teslimatları (`teslimat_id` sırasıyla)."""
    rotalar, parsiyel = gun_rotalari(tarih, g, ayar)
    return arac_rotalari([tip_secenekleri(tarih, r, g, ayar) for r in rotalar], g), parsiyel


def arac_rotalari(secenekler: Sequence[Mapping[str, Secenek]], g: KolGirdisi) -> list[AracRotasi]:
    """Rota başına tip seçeneklerinden (`tip_secenekleri`, rota sırasıyla) filo ve plan: tip
    `filo_sec`'le, öz ya da kiralık ve `rota_no` modül belgesinin **Plan** kuralıyla."""
    tipler = filo_sec([{t: s.tl for t, s in sec.items()} for sec in secenekler], g)
    secilen = [sec[t] for sec, t in zip(secenekler, tipler)]

    oz = {t: zaman.baglam(g).arac[t].oz for t in set(tipler)}
    kiralik = [False] * len(secilen)
    for t in oz:
        idx = sorted((i for i, x in enumerate(tipler) if x == t),
                     key=lambda i: (secilen[i].duraklar[0], secilen[i].duraklar, secilen[i].paylar))
        for i in idx[oz[t]:]:
            kiralik[i] = True
    sira_ = sorted(range(len(secilen)), key=lambda i: (kiralik[i], secilen[i].duraklar[0],
                                                     secilen[i].duraklar, secilen[i].paylar))
    return [AracRotasi(no, tipler[i], kiralik[i], secilen[i].duraklar, secilen[i].paylar,
                       secilen[i].cikis_dk) for no, i in enumerate(sira_)]


def k4_arac(g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
    """K4: K3'ün birleştirmesi, uzak teslimatta parsiyel ↔ kendi aracı, tip ve öz filo / kiralık."""
    _, lumoda_parsiyel = sira.lumoda(g)
    rotalar, parsiyel = [], []
    for tarih in g.gunler:
        r, p = gun_plani(tarih, g, ayar)
        rotalar += [(tarih, x.rota_no, DEPO, x.tip, x.cikis_dk, list(x.duraklar), list(x.paylar)) for x in r]
        parsiyel += p
    return sira.plan_kur(rotalar, lumoda_parsiyel[lumoda_parsiyel.teslimat_id.isin(parsiyel)])


def baglayici_boyut(plan: pd.DataFrame, g: KolGirdisi) -> pd.Series:
    """Rota başına palet, hacim ve ağırlık doluluk oranlarının (yük / tipin kapasitesi) en büyüğünün
    adı (`BOYUTLAR`; eşitlikte önceki), sayılmış. İndeks `BOYUTLAR`, rotası olmayan boyut 0."""
    b = zaman.baglam(g)
    r = plan[plan.arac_tipi != PARSIYEL]
    adlar = []
    for _, d in r.groupby(["tarih", "rota_no"], sort=True):
        tip = d.arac_tipi.iloc[0]
        y = birlestirme.yuk(list(d.teslimat_id), [float(x) for x in d.pay], b)
        adlar.append(BOYUTLAR[int(np.argmax(y / b.arac[tip].kapasite))])
    return pd.Series(Counter(adlar), dtype="int64").reindex(list(BOYUTLAR), fill_value=0).rename("rota")

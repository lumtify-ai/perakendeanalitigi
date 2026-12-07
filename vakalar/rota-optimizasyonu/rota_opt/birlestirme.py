"""K3 Birleştirme: tasarruf yöntemi (Clarke-Wright). Lumoda şehirleri birleştirmez; K3 gün başına
her rotalı teslimatı tek duraklı bir rotayla başlatır ve tasarrufu büyük olan uçları birleştirir.

**Başlangıç** (`baslangic`). Lumoda'nın parsiyel kümesi parsiyel kalır. Rotalı teslimat, duraklarının
en büyük izinli tipine (`max_arac_tipi`) sığıyorsa tek parçadır. Sığmıyorsa Lumoda'nın kuralıyla
bölünür: o tipe sığan tam palet sayısı `parca`; kalan `parca`'yı aştıkça `parca` paletlik dolu bir
parça ayrılır. Dolu parçalar sabit tek duraklı rotadır, yalnız kalan parça birleşmeye girer.

**Tasarruf** (`tasarruflar`). Sıralı çiftler (a, b) için
`s = km(DEPO, a) + km(b, DEPO) − tasarruf_lambda × km(a, b)`; yalnız `s > EPS`, sıra `(−s, a, b)`.

**Birleşme** (`birlestir`). Çiftler bu sırayla bir kez taranır. Birleşik `ri + rj` şunların hepsi
tutarsa `ri` ile `rj`'nin yerine geçer:

1. `ri ≠ rj`; a `ri`'nin son, b `rj`'nin ilk durağı (yön çevrilmez: pencere yönü bağlar).
2. Yük `zaman.uygun_tipler`'e sığar; tip yükü taşıyan en küçük uygun tiptir (Lumoda'nın tip
   kuralı; filo K4'te).
3. Kalkış `pencere.kalkis` (R7'nin basamakları, `ayar.guvenlik_dk`'da). Birleşme planı riskli
   yapmaz (Ruling R13): pay 0'daki ihlali parçalarınkinin toplamını aşmaz ve tutturduğu pay
   parçaların küçük payından küçük değildir (hiçbir payı tutmamak en küçüğüdür).
4. Planlanan sürüş × (1 + `surus_payi`) haftalık sürüş sınırını aşmaz.
5. Planlanan TL parçalarınkinin toplamından küçüktür (kiralık primi hariç; tek duraklı parçada
   `tekil_tl` verildiyse onun değeri).

**Bitiş** (`k3_birlestirme`). Her rotaya K2'nin sefer adımı (`pencere.sefer_sec`: birleşme
sırasından öne alma adayları ve basamaklı kalkış); birleşme sırası adayların ilkidir, seçilen
ondan riskli olmaz. `rota_no` gün içinde ilk durağın `teslimat_id` sırasıyla (eşitlikte durak ve
pay dizileri).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import pencere, sira, zaman
from .ayar import Ayar
from .girdi import KolGirdisi
from .sabitler import DEPO, EPS


@dataclass(frozen=True)
class Rota:
    duraklar: tuple[str, ...]
    paylar: tuple[float, ...]
    tip: str
    cikis_dk: float
    tl: float           # planlanan TL, kiralık primi hariç
    ihlal: int          # pay 0 ile planlanan ihlal (`Kalkis.ihlal0`)
    pay_dk: int | None  # ihlalsiz tutturulan güvenlik payı (`Kalkis.pay_dk`)


def rota_tl(c: zaman.Cizelge, tip: str, g: KolGirdisi) -> float:
    """Çizelgenin planlanan TL'si, öz araçla: `sefer_tl + km × km_tl + süre / 60 × saat_tl`."""
    a = zaman.baglam(g).arac[tip]
    return a.sefer_tl + c.km * a.km_tl + c.sure_dk / 60 * a.saat_tl


def _yuk(duraklar: Sequence[str], paylar: Sequence[float], b: zaman.Baglam) -> np.ndarray:
    y = np.zeros(3)
    for t, p in zip(duraklar, paylar):
        d = b.teslimat[t]
        y += p * np.array([d.palet, d.hacim_dm3, d.agirlik_kg])
    return y


def rota_kur(duraklar: tuple[str, ...], paylar: tuple[float, ...], g: KolGirdisi, ayar: Ayar,
             tip: str | None = None) -> Rota | None:
    """Duraklar bu sırayla: tip (verilmezse yükü taşıyan en küçük uygun tip; yoksa `None`),
    basamaklı kalkış, TL. Sürüş sınırına bakmaz."""
    if tip is None:
        uygun = zaman.uygun_tipler(_yuk(duraklar, paylar, zaman.baglam(g)), duraklar, g)
        if not uygun:
            return None
        tip = uygun[0]
    k = pencere.kalkis(list(duraklar), list(paylar), tip, g, ayar)
    c = zaman.cizelge(duraklar, paylar, tip, k.cikis_dk, g)
    return Rota(tuple(duraklar), tuple(paylar), tip, k.cikis_dk, rota_tl(c, tip, g), k.ihlal0, k.pay_dk)


def _gun_teslimatlari(tarih, g: KolGirdisi) -> list[str]:
    """Günün rotalı teslimatları (Lumoda'nın parsiyel kümesi dışı), `teslimat_id` sırasıyla."""
    _, parsiyel = sira.lumoda(g)
    t = g.teslimat
    gun = pd.to_datetime(t.tarih).dt.normalize() == pd.Timestamp(tarih).normalize()
    return sorted(set(t.teslimat_id[gun]) - set(parsiyel.teslimat_id))


def baslangic(tarih, g: KolGirdisi, ayar: Ayar) -> tuple[list[Rota], list[Rota]]:
    """Günün başlangıç rotaları: `(sabit, aday)`. Sabit rotalar bölünen teslimatların dolu
    parçalarıdır; adaylar tek parçalı teslimatlar ve kalan parçalar, `teslimat_id` sırasıyla."""
    b = zaman.baglam(g)
    sabit, aday = [], []
    for t in _gun_teslimatlari(tarih, g):
        d = b.teslimat[t]
        tam = np.array([d.palet, d.hacim_dm3, d.agirlik_kg])
        if zaman.uygun_tipler(tam, [t], g):
            aday.append(rota_kur((t,), (1.0,), g, ayar))
            continue
        u = b.max_tip[d.hedef_no]
        if u < 0:
            raise ValueError(f"teslimatın mağazası magaza_teslim'de yok: {t}")
        cap = b.arac[b.tipler[u]].kapasite
        palet = int(d.palet)
        birim = tam / palet
        parca = int(min(cap[0], np.floor(cap[1] / birim[1] + EPS), np.floor(cap[2] / birim[2] + EPS)))
        if parca < 1:
            raise ValueError(f"tek palet bile {b.tipler[u]} aracına sığmıyor: {t}")
        kalan = palet
        while kalan > parca:
            sabit.append(rota_kur((t,), (parca / palet,), g, ayar))
            kalan -= parca
        aday.append(rota_kur((t,), (kalan / palet,), g, ayar))
    return sabit, aday


def tasarruflar(duraklar: Iterable[str], g: KolGirdisi, ayar: Ayar) -> list[tuple[float, str, str]]:
    """`(s, a, b)`: `s = km(DEPO, a) + km(b, DEPO) − tasarruf_lambda × km(a, b) > EPS` olan sıralı
    çiftler, `(−s, a, b)` sırasıyla."""
    b = zaman.baglam(g)
    ids = sorted(set(duraklar))
    no = {t: b.teslimat[t].hedef_no for t in ids}
    lam = ayar.tasarruf_lambda
    s = [(b.km[b.depo][no[p]] + b.km[no[q]][b.depo] - lam * b.km[no[p]][no[q]], p, q)
         for p in ids for q in ids if p != q]
    return sorted((x for x in s if x[0] > EPS), key=lambda x: (-x[0], x[1], x[2]))


def _pay(p: int | None) -> int:
    return -1 if p is None else p


def birlestir(baslangic: list[Rota], adaylar: Iterable[tuple[float, str, str]], g: KolGirdisi,
              ayar: Ayar, tekil_tl: dict | None = None) -> list[Rota]:
    """Modül belgesinin birleşme adımı. `adaylar` `(s, a, b)` çiftleri, taranacak sırayla
    (`tasarruflar`). `tekil_tl`: `teslimat_id` → tek duraklı rotasının TL'si yerine geçen değer
    (5. koşulda). Dönen rotalar ilk durağın `teslimat_id`'si, sonra durak ve pay dizileriyle sıralı.
    Bir teslimat birden çok rotada olamaz."""
    rotalar = dict(enumerate(baslangic))
    gorulen = [t for r in baslangic for t in r.duraklar]
    if len(gorulen) != len(set(gorulen)):
        raise ValueError("bir teslimat birden çok başlangıç rotasında")
    bas = {r.duraklar[0]: i for i, r in rotalar.items()}
    son = {r.duraklar[-1]: i for i, r in rotalar.items()}
    tekil_tl = tekil_tl or {}
    haftalik = zaman.baglam(g).kural[4]
    carpan = 1.0 + ayar.surus_payi

    def tl(r: Rota) -> float:
        if len(r.duraklar) == 1 and r.duraklar[0] in tekil_tl:
            return float(tekil_tl[r.duraklar[0]])
        return r.tl

    yeni_no = len(baslangic)
    for _, a, b in adaylar:
        i, j = son.get(a), bas.get(b)
        if i is None or j is None or i == j:
            continue
        ri, rj = rotalar[i], rotalar[j]
        m = rota_kur(ri.duraklar + rj.duraklar, ri.paylar + rj.paylar, g, ayar)
        if m is None:
            continue
        if m.ihlal > ri.ihlal + rj.ihlal or _pay(m.pay_dk) < min(_pay(ri.pay_dk), _pay(rj.pay_dk)):
            continue
        c = zaman.cizelge(m.duraklar, m.paylar, m.tip, m.cikis_dk, g)
        if c.surus_dk * carpan > haftalik + EPS:
            continue
        if not m.tl < tl(ri) + tl(rj) - EPS:
            continue
        del rotalar[i], rotalar[j], son[a], bas[b]
        rotalar[yeni_no] = m
        bas[m.duraklar[0]] = son[m.duraklar[-1]] = yeni_no
        yeni_no += 1
    return sorted(rotalar.values(), key=lambda r: (r.duraklar[0], r.duraklar, r.paylar))


def k3_birlestirme(g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
    """K3: gün başına tasarruf yöntemiyle birleştirme, sonra her rotaya K2'nin sefer adımı."""
    _, parsiyel = sira.lumoda(g)
    rotalar = []
    for tarih in g.gunler:
        sabit, aday = baslangic(tarih, g, ayar)
        if not sabit and not aday:
            continue
        son = birlestir(aday, tasarruflar([r.duraklar[0] for r in aday], g, ayar), g, ayar)
        secilen = []
        for r in [*sabit, *son]:
            dr, pr, cikis = pencere.sefer_sec(tarih, 0, DEPO, r.tip, list(r.duraklar), list(r.paylar), g, ayar)
            secilen.append((tuple(dr), tuple(pr), r.tip, cikis))
        secilen.sort(key=lambda x: (x[0][0], x[0], x[1]))
        rotalar += [(tarih, no, DEPO, tip, cikis, list(dr), list(pr))
                    for no, (dr, pr, tip, cikis) in enumerate(secilen)]
    return sira.plan_kur(rotalar, parsiyel)

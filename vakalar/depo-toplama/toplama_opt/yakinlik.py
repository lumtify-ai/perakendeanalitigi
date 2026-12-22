"""K3 Yakınlık: dalgada bekleyen online siparişler, süreyi en çok kısaltan birleşmelerle gruplanır.

**Dalga.** Gün `dalga_dk` aralıklı kapanışlara bölünür (`dalga_kapanislari`). Sipariş, düştüğü andaki
ya da sonraki ilk kapanışa kadar bekler; aynı kapanışı bekleyenler bir havuzdur ve grupları kapanış
anında serbest kalır. Gece biriken siparişler vardiya başındaki ilk kapanıştadır. Kapanışlar günün
vardiya satırlarından gelir: ilk başlangıç, son bitiş. İki tür sipariş beklemez, düştüğü anda tek
başına serbesttir: son kapanıştan sonra düşen (vardiyasız günde hepsi) ve arabaya sığmayan.

**Gruplama** (`grupla`; tasarruf yöntemi, Clarke ve Wright 1964). Her sipariş tek başına bir grupla
başlar. Her adımda birleşince süreyi en çok kısaltan iki grup birleşir:

    kazanç = yürüme(a) + yürüme(b) − yürüme(a ∪ b) − ayırma artışı

Yürüme en kısa turdur (`yurume`), `PLAN_HIZI_M_SN` ile süreye çevrilir. Ayırma yalnız çok siparişli
grupta satır başına `ayirma_sn`'dir: tek siparişli grup birleşince kendi satırları da ayrılır. Arama ve
alma süresi gruplamayla değişmez, hesaba girmez. Kazanç pozitif değilse durulur. Grup en çok `en_cok`
(verilmezse `ayar.en_cok`) sipariştir ve arabaya sığar. Eşit kazançta (1e-6 sn'ye yuvarlanmış) küçük
`emir_id`'li çift önce gelir; grubun kimliği en küçük `emir_id`'sidir.

**Budama** sonucu değiştirmez. Her çift önce bir üst sınır alır: yürüme(a ∪ b) yerine onun kapalı
formdaki alt sınırı (`alt_sinir_dm`). En kısa tur, yalnız sınırı o anki en iyi kazanca yetişen
çiftler için hesaplanır; en büyük değer tam hesaplanmış bir çiftinki olunca o çift birleşir.

Havuzlar birbirinden bağımsızdır, birlikte ilerler: her turda bütün havuzların istediği yürüyüşler tek
çağrıda hesaplanır. `HAVUZ_UST`'ü aşan havuz koridor sırasıyla (siparişin en soldaki, sonra en sağdaki
koridoru, sonra `emir_id`) eşit parçalara bölünür; parçalar arasında birleşme aranmaz.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .ayar import Ayar
from .girdi import KolGirdisi
from .gruplama import emir_hacmi, planla_gruplar
from .plan import ARABA_UST
from .sabitler import EN_COK_SIPARIS, HAVUZ_UST, PLAN_HIZI_M_SN
from .yurume import BOY_DM, KOL_DM, KORIDOR_DM, RAF_DM, SEVK_DM, en_kisa_m

PARTI_CIFT = 16_000_000  # birlikte ilerleyen havuzların toplam çift tablosu (bellek: çift başına 12 bayt)
ONDEN = 8  # satır başına bir kerede hesaplanan çift (çağrı sayısını azaltır, sonucu değiştirmez)
YOK = -np.inf  # birleşemeyen ya da kazandırmayan çift


# ---------------------------------------------------------------------------
# Dalga takvimi
# ---------------------------------------------------------------------------


def dalga_kapanislari(vardiya_bas: int, vardiya_bit: int, dalga_dk: int) -> np.ndarray:
    """Günün kapanış dakikaları: vardiya başı, sonra her `dalga_dk`, sonuncusu bitişten 1 dk önce."""
    if dalga_dk < 1 or vardiya_bit - 1 < vardiya_bas:
        raise ValueError(f"dalga kurulamaz: {vardiya_bas}–{vardiya_bit}, her {dalga_dk} dk")
    return np.append(np.arange(vardiya_bas, vardiya_bit - 1, dalga_dk), vardiya_bit - 1)


def gun_uclari(vardiya: pd.DataFrame) -> dict[int, tuple[int, int]]:
    """Hafta günü (Pzt=0) -> kişisi olan ilk vardiyanın başı, son vardiyanın bitişi. Vardiyasız gün yoktur."""
    v = vardiya[vardiya.kisi > 0].groupby("haftanin_gunu").agg(bas=("bas_dk", "min"), bit=("bit_dk", "max"))
    return {int(gun): (int(bas), int(bit)) for gun, bas, bit in v.itertuples()}


def takvim(vardiya: pd.DataFrame, dalga_dk: int) -> dict[int, np.ndarray]:
    """Hafta günü -> kapanışlar. Vardiyasız gün yoktur."""
    return {gun: dalga_kapanislari(bas, bit, dalga_dk) for gun, (bas, bit) in gun_uclari(vardiya).items()}


def dalga_ani(g: KolGirdisi, kapanislar: dict[int, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Emir başına (`emir_no` sırasında) serbest an, iş gününün dakikası olarak, ve `tek`: dalgaya
    girmeyen, düştüğü anda tek başına serbest online sipariş. Mağaza emrinin anı düşme anıdır."""
    online, etkin = g.emir.online.to_numpy(), g.emir.etkin_dk.to_numpy(np.int64)
    serbest, bekler = etkin.copy(), np.zeros(len(etkin), bool)
    hafta_gunu = g.emir.is_gunu.dt.dayofweek.to_numpy()
    for gun, kapanis in kapanislar.items():
        i = np.flatnonzero(online & (hafta_gunu == gun) & (etkin <= kapanis[-1]))
        serbest[i], bekler[i] = kapanis[np.searchsorted(kapanis, etkin[i])], True
    bekler &= emir_hacmi(g) <= ARABA_UST
    return np.where(bekler, serbest, etkin), online & ~bekler


# ---------------------------------------------------------------------------
# Havuz
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class Havuz:
    """Birlikte gruplanabilecek siparişler, `emir_id` sırasında. Gruplar havuzdaki yerle anılır."""
    emir_no: np.ndarray     # sipariş -> `KolGirdisi.emir` satırı
    hacim: np.ndarray       # sipariş -> dm³
    satir_emir: np.ndarray  # satır -> siparişin havuzdaki yeri, artan
    x: np.ndarray           # satır -> gözün koordinatı (m)
    y: np.ndarray

    def __len__(self) -> int:
        return len(self.emir_no)

    def sec(self, yer: np.ndarray) -> Havuz:
        """Yalnız `yer`'deki (artan) siparişlerin havuzu."""
        yeni = np.full(len(self), -1)
        yeni[yer] = np.arange(len(yer))
        s = yeni[self.satir_emir] >= 0
        return Havuz(self.emir_no[yer], self.hacim[yer], yeni[self.satir_emir[s]], self.x[s], self.y[s])


Gruplayan = Callable[[Sequence[Havuz], Ayar], list[np.ndarray]]  # havuz başına sipariş -> grup no


def havuzlara_ayir(g: KolGirdisi, havuz_no: np.ndarray) -> list[Havuz]:
    """Emir başına havuz numarasından (0'dan boşluksuz; −1 havuza girmez) havuzlar."""
    ic = np.flatnonzero(havuz_no >= 0)
    if not len(ic):
        return []
    ic = ic[np.lexsort((pd.factorize(g.emir.emir_id.to_numpy(object)[ic], sort=True)[0], havuz_no[ic]))]
    yer = np.full(len(g.emir), -1)
    yer[ic] = np.arange(len(ic))
    hacim = emir_hacmi(g)[ic]
    satir_yer = yer[g.satir.emir_no.to_numpy()]
    s = np.argsort(satir_yer, kind="stable")
    s = s[np.searchsorted(satir_yer[s], 0):]
    satir_yer, x, y = satir_yer[s], g.satir.x.to_numpy()[s], g.satir.y.to_numpy()[s]
    kes = np.append(0, np.cumsum(np.bincount(havuz_no[ic])))
    satir_kes = np.searchsorted(satir_yer, kes)
    return [Havuz(ic[a:b], hacim[a:b], satir_yer[p:q] - a, x[p:q], y[p:q])
            for a, b, p, q in zip(kes, kes[1:], satir_kes, satir_kes[1:])]


def dalga_havuzlari(g: KolGirdisi, serbest: np.ndarray, tek: np.ndarray, gun: np.ndarray | None = None) -> list[Havuz]:
    """Aynı iş gününde aynı anda serbest kalan, `tek` olmayan online siparişlerin havuzları. `gun` emir
    başına planlanan iş günüdür; verilmezse doğal gün."""
    gun = g.emir.is_gunu.to_numpy() if gun is None else gun
    no = np.full(len(g.emir), -1)
    i = np.flatnonzero(g.emir.online.to_numpy() & ~tek)
    if len(i):
        no[i] = pd.DataFrame({"gun": gun[i], "an": serbest[i]}).groupby(["gun", "an"]).ngroup()
    return havuzlara_ayir(g, no)


def plan_sn(havuz: Havuz, grup: np.ndarray, ayar: Ayar) -> float:
    """Bir gruplamanın amacı: planlanan yürüme + ayırma süresi (sn). `grup` 0'dan boşluksuzdur."""
    n = int(grup.max()) + 1
    tur = grup[havuz.satir_emir]
    cok = np.bincount(grup, minlength=n) > 1
    metre = en_kisa_m(tur, havuz.x, havuz.y, n).sum()
    return float(metre / PLAN_HIZI_M_SN + ayar.ayirma_sn * cok[tur].sum())


# ---------------------------------------------------------------------------
# Tasarruf yöntemi
# ---------------------------------------------------------------------------


def dolu_raflar(h: Havuz) -> np.ndarray:
    """Sipariş × koridor × raf: siparişin orada gözü var mı."""
    dolu = np.zeros((len(h), len(KORIDOR_DM), len(RAF_DM)), bool)
    dolu[h.satir_emir, np.searchsorted(KORIDOR_DM, np.rint(h.x * 10)), np.searchsorted(RAF_DM, np.rint(h.y * 10))] = True
    return dolu


def koridor_ozeti(dolu: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Grup × koridor `on`, `atla` ve grup başına `sol`, `sag` (dm). `on` önden girip dönmenin, `atla` en
    büyük gözsüz aralığı atlayarak önden ve arkadan girip dönmenin uzunluğudur; gözü olmayan koridorda 0.
    Aralıklara koridorun iki ucu da girer (yalnız önden ya da yalnız arkadan girmek). `sol` ve `sag`
    P-SEVK ile gözlü koridorların uçlarıdır. Satır eklenince `on` ve `atla` kısalmaz: iki grubun birleşimi
    en az ikisinin büyüğü kadardır."""
    var = dolu.any(axis=2)
    # koridor boyunca: buraya kadarki son göz (yoksa ön uç) ile sıradaki göz (ya da arka uç) arası
    son = np.maximum.accumulate(np.where(dolu, RAF_DM, 0), axis=2)
    aralik = np.maximum(BOY_DM - son[:, :, -1], RAF_DM[0] * dolu[:, :, 0])
    aralik = np.maximum(aralik, np.where(dolu[:, :, 1:], RAF_DM[1:] - son[:, :, :-1], 0).max(axis=2))
    x = np.where(var, KORIDOR_DM, SEVK_DM)
    return ((2 * son[:, :, -1]).astype(np.int16), np.where(var, 2 * (BOY_DM - aralik), 0).astype(np.int16),
            np.minimum(x.min(axis=1), SEVK_DM), np.maximum(x.max(axis=1), SEVK_DM))


def alt_sinir_dm(on: np.ndarray, atla: np.ndarray, sol: np.ndarray, sag: np.ndarray) -> np.ndarray:
    """Koridor özeti en az bu olan, en az bir gözlü turlar en az bu kadardır (dm).

    Ara koridorlarda en uçtaki koridora kadar gidiş dönüş gerekir. Koridorlarda ya hep önden girilip
    dönülür, ya da arka ara koridora çıkılır. Çıkılıyorsa her koridor en ucuz seçeneğinden kısa
    olamaz ve en az iki boydan boya geçiş vardır (biri gidiş biri dönüş)."""
    ucuz = np.minimum(atla, BOY_DM)
    iki = np.partition(ucuz, -2, axis=1)[:, -2:].sum(axis=1)
    return 2 * (KOL_DM + sag - sol) + np.minimum(on.sum(axis=1), ucuz.sum(axis=1) + 2 * BOY_DM - iki)


class _Havuzda:
    """Bir havuzun birleşme durumu. Grup, en küçük siparişinin yeriyle anılır.

    `kazanc[i, j]` (i < j) çiftin kazancı ya da üst sınırıdır; `birlik[i, j]` tam hesaplandıysa birleşik
    turun uzunluğu (dm), değilse −1. `en`, `en_j` satırın en büyüğü ve yeridir."""

    def __init__(self, h: Havuz, dm: np.ndarray, ayirma_sn: float, satir_ofset: int,
                 en_cok: int = EN_COK_SIPARIS):
        n = len(h)
        self.dm, self.en_cok = dm, en_cok
        self.grup, self.canli = np.arange(n), np.ones(n, bool)
        self.sayi, self.hacim = np.ones(n, np.int64), h.hacim.copy()
        say = np.bincount(h.satir_emir, minlength=n)
        self.ayrilacak = ayirma_sn * say  # birleşince ayırmaya girecek satırlar (sn); çok siparişlide 0
        kes = np.append(0, np.cumsum(say)) + satir_ofset
        self.satir = [np.arange(a, b) for a, b in zip(kes, kes[1:])]
        self.on, self.atla, self.sol, self.sag = koridor_ozeti(dolu_raflar(h))
        self.kazanc = np.full((n, n), YOK)
        self.birlik = np.full((n, n), -1, np.int32)
        for i in range(n - 1):
            self.kazanc[i, i + 1:] = self._ust_sinir(i, i + 1)
        self.en_j = self.kazanc.argmax(axis=1)
        self.en = self.kazanc[np.arange(n), self.en_j]

    def _alt_sinir(self, i: int, j) -> np.ndarray:
        """i ile her j'nin birleşik turu en az bu kadardır (dm)."""
        return alt_sinir_dm(np.maximum(self.on[i], self.on[j]), np.maximum(self.atla[i], self.atla[j]),
                            np.minimum(self.sol[i], self.sol[j]), np.maximum(self.sag[i], self.sag[j]))

    def _sn(self, i, j, birlik) -> np.ndarray:
        """Birleşik turu `birlik` dm olan çiftlerin kazancı (sn); pozitif değilse `YOK`."""
        yurume = (self.dm[i] + self.dm[j] - birlik) / (10 * PLAN_HIZI_M_SN)
        k = np.round(yurume - (self.ayrilacak[i] + self.ayrilacak[j]), 6)
        return np.where(k > 0, k, YOK)

    def _ust_sinir(self, i: int, bas: int = 0) -> np.ndarray:
        """i'nin yeri `bas`'tan başlayan gruplarla kazancının üst sınırı; birleşemeyenlerle `YOK`."""
        j = bas + np.flatnonzero(self.canli[bas:] & (self.sayi[i] + self.sayi[bas:] <= self.en_cok)
                                 & (self.hacim[i] + self.hacim[bas:] <= ARABA_UST))
        ust = np.full(len(self.canli) - bas, YOK)
        if len(j):
            ust[j - bas] = self._sn(i, j, self._alt_sinir(i, j))
        return ust

    def _satir_en(self, r: np.ndarray) -> None:
        if len(r):
            self.en_j[r] = self.kazanc[r].argmax(axis=1)
            self.en[r] = self.kazanc[r, self.en_j[r]]

    def _birlestir(self, i: int, j: int) -> None:
        self.grup[self.grup == j] = i
        self.canli[j] = False
        self.sayi[i] += self.sayi[j]
        self.hacim[i] += self.hacim[j]
        self.dm[i] = self.birlik[i, j]
        self.ayrilacak[i] = 0
        self.satir[i] = np.concatenate([self.satir[i], self.satir[j]])
        for a in (self.on, self.atla):
            np.maximum(a[i], a[j], out=a[i])
        self.sol[i], self.sag[i] = min(self.sol[i], self.sol[j]), max(self.sag[i], self.sag[j])
        self.kazanc[j], self.kazanc[:j, j] = YOK, YOK
        ust = self._ust_sinir(i)
        self.kazanc[i, i + 1:], self.kazanc[:i, i] = ust[i + 1:], ust[:i]
        self.birlik[i], self.birlik[:i, i] = -1, -1
        # en büyüğü değişebilecek satırlar; boş satır, i çok siparişli olunca yeniden aday olabilir
        eski = (self.en > YOK) & ((self.en_j == j) | (self.en_j == i))
        eski[:i] |= (ust[:i] > YOK) & (ust[:i] >= self.en[:i])
        eski[[i, j]] = True
        self._satir_en(np.flatnonzero(eski))

    def ilerle(self) -> tuple[np.ndarray, np.ndarray] | None:
        """En büyük kazanç tam bilindikçe birleştirir. Birleşik turu gereken çiftleri, bittiyse
        `None` döndürür."""
        while True:
            i = int(self.en.argmax())
            if self.en[i] == YOK:
                return None
            j = int(self.en_j[i])
            if self.birlik[i, j] < 0:
                break
            self._birlestir(i, j)
        r = np.flatnonzero(self.en > YOK)
        tam = self.birlik[r, self.en_j[r]] >= 0
        esik = self.en[r[tam]].max(initial=YOK)
        r = r[~tam & (self.en[r] >= esik)]
        if len(r) > ONDEN:
            return r, self.en_j[r]
        # az satır kaldıysa her birinin sıradaki çiftleri de istenir: küçük çağrının sabit maliyeti baskındır
        aday = np.where(self.birlik[r] < 0, self.kazanc[r], YOK)
        j = np.argpartition(-aday, min(ONDEN, aday.shape[1]) - 1, axis=1)[:, :ONDEN]
        uyar = np.take_along_axis(aday, j, axis=1) >= max(esik, 0)
        return np.repeat(r, uyar.sum(axis=1)), j[uyar]

    def isle(self, i: np.ndarray, j: np.ndarray, dm: np.ndarray) -> None:
        """`ilerle`'nin istediği birleşik tur uzunlukları."""
        self.birlik[i, j] = dm
        self.kazanc[i, j] = self._sn(i, j, dm)
        self._satir_en(np.unique(i))


def tur_dm(havuz_satir: np.ndarray, x: np.ndarray, y: np.ndarray, n: int) -> np.ndarray:
    """`en_kisa_m`, desimetre tamsayısıyla: depo ölçüleri tam desimetredir, farklar yuvarlanmaz."""
    return np.rint(en_kisa_m(havuz_satir, x, y, n) * 10).astype(np.int64)


def _birlikte_grupla(havuzlar: list[Havuz], ayirma_sn: float, en_cok: int) -> list[np.ndarray]:
    """Havuz başına siparişin grubu, grubun en küçük siparişinin yeriyle."""
    x, y = (np.concatenate([getattr(h, a) for h in havuzlar]) for a in ("x", "y"))
    kes = np.append(0, np.cumsum([len(h) for h in havuzlar]))
    dm = tur_dm(np.concatenate([h.satir_emir + a for h, a in zip(havuzlar, kes)]), x, y, int(kes[-1]))
    ofset = np.append(0, np.cumsum([len(h.x) for h in havuzlar]))
    durum = [_Havuzda(h, dm[a:b].copy(), ayirma_sn, int(o), en_cok) for h, a, b, o in zip(havuzlar, kes, kes[1:], ofset)]
    suren = durum
    while True:
        istek = [(d, *c) for d in suren if (c := d.ilerle()) is not None]
        if not istek:
            return [d.grup for d in durum]
        satir = [d.satir[k] for d, i, j in istek for cift in zip(i.tolist(), j.tolist()) for k in cift]
        boy = np.fromiter(map(len, satir), np.int64, len(satir))
        s = np.concatenate(satir)
        uzunluk = tur_dm(np.repeat(np.arange(len(satir)) // 2, boy), x[s], y[s], len(satir) // 2)
        a = 0
        for d, i, j in istek:
            d.isle(i, j, uzunluk[a:a + len(i)])
            a += len(i)
        suren = [d for d, _, _ in istek]


def _bol(h: Havuz) -> list[np.ndarray]:
    """`HAVUZ_UST`'ü aşan havuzun parçaları (havuzdaki yerler), koridor sırasıyla."""
    if len(h) <= HAVUZ_UST:
        return [np.arange(len(h))]
    sol, sag = np.full(len(h), np.inf), np.full(len(h), -np.inf)
    np.minimum.at(sol, h.satir_emir, h.x)
    np.maximum.at(sag, h.satir_emir, h.x)
    return [np.sort(p) for p in np.array_split(np.lexsort((sag, sol)), -(-len(h) // HAVUZ_UST))]


def grupla_hepsi(havuzlar: Sequence[Havuz], ayar: Ayar, en_cok: int | None = None) -> list[np.ndarray]:
    """Her havuzun `grupla`'sı. Havuzlar birlikte ilerlediğinden tek tek çağırmaktan hızlıdır."""
    en_cok = ayar.en_cok if en_cok is None else en_cok
    parca = [(k, yer) for k, h in enumerate(havuzlar) for yer in _bol(h)]
    kare = np.cumsum([len(yer) ** 2 for _, yer in parca])
    sonuc = [np.empty(len(h), np.int64) for h in havuzlar]
    a = 0
    while a < len(parca):
        b = max(a + 1, int(np.searchsorted(kare, (kare[a - 1] if a else 0) + PARTI_CIFT, side="right")))
        for (k, yer), grup in zip(parca[a:b], _birlikte_grupla(
                [havuzlar[k].sec(yer) for k, yer in parca[a:b]], ayar.ayirma_sn, en_cok)):
            sonuc[k][yer] = yer[grup]
        a = b
    return [np.unique(grup, return_inverse=True)[1] for grup in sonuc]


def grupla(havuz: Havuz, ayar: Ayar, en_cok: int | None = None) -> np.ndarray:
    """Sipariş -> grup no (modül belgesi). Gruplar en küçük siparişlerinin sırasıyla 0'dan numaralıdır."""
    return grupla_hepsi([havuz], ayar, en_cok)[0]


# ---------------------------------------------------------------------------
# Kol
# ---------------------------------------------------------------------------


def dalga_gruplari(g: KolGirdisi, serbest: np.ndarray, tek: np.ndarray, ayar: Ayar,
                   gun: np.ndarray | None = None, gruplayan: Gruplayan | None = None) -> pd.DataFrame:
    """`planla_gruplar`'ın istediği liste: dalga havuzlarının grupları ve `tek` siparişler. Her online
    sipariş bir kez vardır. `gun` emir başına planlanan iş günüdür; verilmezse doğal gün. Havuzları
    `gruplayan` böler; verilmezse `grupla_hepsi`."""
    gun = g.emir.is_gunu.to_numpy() if gun is None else gun
    havuzlar = dalga_havuzlari(g, serbest, tek, gun)
    no, grup, sayi = [np.flatnonzero(tek)], [np.arange(tek.sum())], int(tek.sum())
    for h, k in zip(havuzlar, (gruplayan or grupla_hepsi)(havuzlar, ayar)):
        no.append(h.emir_no)
        grup.append(sayi + k)
        sayi += int(k.max()) + 1
    no = np.concatenate(no)
    return pd.DataFrame({"emir_id": g.emir.emir_id.to_numpy()[no], "grup": np.concatenate(grup),
                         "is_gunu": gun[no], "serbest_dk": serbest[no].astype(np.int32)})


def k3_yakinlik(g: KolGirdisi, ayar: Ayar, gruplayan: Gruplayan | None = None) -> pd.DataFrame:
    """K3: `ayar.dalga_dk` aralıklı dalgalar, her dalgada `ayar.ayirma_sn`'yi bilen `grupla`. Dalgaları
    `gruplayan` böler; verilmezse `grupla_hepsi`."""
    ani = dalga_ani(g, takvim(g.vardiya, ayar.dalga_dk))
    return planla_gruplar(g, dalga_gruplari(g, *ani, ayar, gruplayan=gruplayan))

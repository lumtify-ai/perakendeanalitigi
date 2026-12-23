"""K5 Birleşik: K4'ün dalgaları ve kuyruğu; her dalganın grupları yerel aramayla iyileştirilir.

K3'ün birleştirmesi geri dönmez: erken birleşen iki sipariş, sonra gelenlere göre yanlış grupta kalmış
olabilir. Yerel arama siparişleri gruplar arasında oynatır. Amaç K3'ünkidir: planlanan yürüme + ayırma
süresi (`yakinlik.plan_sn`). Takvim, serbest an, öncelik kuralı ve dalgaya girmeyen siparişler K4'ünkidir.

**Hamle** iki grup arasındadır: bir sipariş taşınır ya da iki sipariş yer değiştirir. Gruplardan biri boş
olabilir (tek siparişli yeni grup doğar), tek siparişli grup öbürüne katılınca boşalır ve kalkar.
Gruplar en çok `en_cok` siparişte ve arabada kalır.

**Arama.** Bir turda havuzdaki her grup çifti bir kez, sabit sırayla ele alınır; çiftin en çok kısaltan
hamlesi, varsa, o anda yapılır (eşit kazançta küçük `emir_id`). Yani havuzun en iyi hamlesi aranmaz,
iyileştiren ilk çiftte hamle yapılır. En çok `yerel_tur` tur atılır, hamlesiz turda durulur. Hamle
`EN_AZ_KAZANC_SN`'den çok kısaltmalıdır: yuvarlama döngüye sokamaz. Önceki turun başından beri değişmeyen iki
grup yeniden ele alınmaz, aralarında hamle olmadığı bilinir. Sıra bir lig fikstürüdür: aynı adımdaki
çiftlerin ortak grubu yoktur, bu yüzden adımın bütün çiftleri birlikte hesaplanır ve sonuç tek tek ele
almakla aynıdır. Havuzlar bağımsızdır, birlikte ilerler.

**Budama** sonucu değiştirmez ve komşuluk kısıtlanmaz: iki grup arasındaki her hamle adaydır. Kazancın iki
üst sınırı vardır. İlki: bir gruba sipariş eklemek turunu kısaltmaz, kazanç en çok ayrılan siparişlerin
bıraktığı yoldur. İkincisi yeni turların kapalı formdaki alt sınırıdır (`yakinlik.alt_sinir_dm`). En kısa
tur yalnız iki sınırı da geçen hamleler için hesaplanır.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from .ayar import Ayar
from .girdi import KolGirdisi
from .kesim import k4_kesim
from .plan import ARABA_UST
from .sabitler import PLAN_HIZI_M_SN
from .yakinlik import Gruplayan, Havuz, alt_sinir_dm, dolu_raflar, grupla_hepsi, koridor_ozeti, tur_dm

EN_AZ_KAZANC_SN = 1e-3  # bundan az kısaltan hamle yapılmaz
PARTI_SIPARIS = 60_000  # birlikte ilerleyen havuzların siparişi (bellek: sipariş başına ~0,6 KB)
PARTI_CIFT = 2_000  # bir kerede hesaplanan grup çifti (bellek: çift başına (en_cok + 1)² hamle)


def _fikstur(n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """n takımın bütün çiftleri (i < j) ve adımları: bir adımda her takım en çok bir kez oynar."""
    i, j = np.triu_indices(n, 1)
    m = n - 1 + n % 2  # tek sayı; n çiftse son takım, kendisiyle eşleşecek takımla oynar
    return i, j, np.where(j < m, i + j, 2 * i) % m


class _Arama:
    """Birlikte ilerleyen havuzların durumu. Siparişler ve gruplar havuzlar boyunca numaralıdır.

    `YOK` numaralı sipariş "sipariş yok" demektir (satırı ve hacmi 0). `uye[g]` grubun siparişleridir, artan
    ve `YOK` ile dolu; son sütun hep `YOK`'tur. Böylece (a, b) sipariş çifti tek bir hamle biçimidir: a
    gidip b gelir, biri `YOK` ise taşımadır.

    `kalan_*` dizileri çıkarılmış grubu anlatır: `kalan[o]` siparişin grubunun onsuz hali, `kalan[YOK + 1 + g]`
    grubun kendisidir."""

    def __init__(self, havuzlar: Sequence[Havuz], gruplar: Sequence[np.ndarray], ayirma_sn: float, en_cok: int):
        ofset = np.append(0, np.cumsum([len(h) for h in havuzlar]))
        self.ofset, self.ayirma, self.en_cok, self.YOK = ofset, ayirma_sn, en_cok, int(ofset[-1])
        self.x, self.y = (np.concatenate([getattr(h, a) for h in havuzlar]) for a in ("x", "y"))
        self.satir = np.append(np.concatenate([np.bincount(h.satir_emir, minlength=len(h)) for h in havuzlar]), 0)
        self.satir_bas = np.append(0, np.cumsum(self.satir[:-1]))
        self.hacim = np.append(np.concatenate([h.hacim for h in havuzlar]), 0.0)
        dolu = [dolu_raflar(h) for h in havuzlar]
        self.dolu = np.concatenate([*dolu, np.zeros((1, *dolu[0].shape[1:]), bool)])
        self.ozet = koridor_ozeti(self.dolu)

        sayi = [int(k.max()) + 1 for k in gruplar]
        self.havuz = np.repeat(np.arange(len(havuzlar)), sayi)  # grup -> havuz
        grup = np.concatenate([k + a for k, a in zip(gruplar, np.append(0, np.cumsum(sayi)))])
        self.uye = np.full((len(self.havuz), en_cok + 1), self.YOK)
        o = np.argsort(grup, kind="stable")
        bas = np.append(0, np.cumsum(np.bincount(grup)))
        self.uye[grup[o], np.arange(len(o)) - bas[grup[o]]] = o

        n = self.YOK + 1 + len(self.uye)
        self.kalan = [np.zeros((n, *a.shape[1:]), a.dtype) for a in self.ozet]
        self.kalan_dm, self.biraktigi_dm = np.zeros(n, np.int64), np.zeros(self.YOK + 1, np.int64)
        self.boy, self.grup_satir = (np.zeros(len(self.uye), np.int64) for _ in range(2))
        self.grup_hacim = np.zeros(len(self.uye))
        self._yenile(np.arange(len(self.uye)))
        self.degisen = np.ones(len(self.uye), bool)  # önceki turun başından beri
        self.adimlar: list[np.ndarray] = []

    def _tur_dm(self, uye: np.ndarray) -> np.ndarray:
        """Satır başına bir grubun (siparişler, `YOK` ile dolu) en kısa turu."""
        t, c = np.nonzero(uye < self.YOK)
        s = uye[t, c]
        boy = self.satir[s]
        satir = np.repeat(self.satir_bas[s] - np.cumsum(boy) + boy, boy) + np.arange(boy.sum())
        return tur_dm(np.repeat(t, boy), self.x[satir], self.y[satir], len(uye))

    def _yenile(self, g: np.ndarray) -> None:
        """Üyeleri değişen grupların ve üyelerinin özetleri."""
        uye = self.uye[g]
        self.boy[g] = (uye < self.YOK).sum(axis=1)
        self.grup_satir[g], self.grup_hacim[g] = self.satir[uye].sum(axis=1), self.hacim[uye].sum(axis=1)
        goz = self.dolu[uye].sum(axis=1, dtype=np.uint8)  # rafta gözü olan üye sayısı
        t, c = np.nonzero(uye < self.YOK)
        s = uye[t, c]
        yer = np.concatenate([s, self.YOK + 1 + g])
        for hedef, deger in zip(self.kalan, koridor_ozeti(np.concatenate([goz[t] - self.dolu[s], goz]) > 0)):
            hedef[yer] = deger
        onsuz = np.concatenate([uye[t], uye])
        onsuz[np.arange(len(s)), c] = self.YOK
        self.kalan_dm[yer] = self._tur_dm(onsuz)
        self.biraktigi_dm[s] = self.kalan_dm[self.YOK + 1 + g[t]] - self.kalan_dm[s]

    def _bos_grup_ekle(self) -> None:
        """Boş grubu kalmayan havuza bir tane ekler ve fikstürü yeniler."""
        dolu = np.setdiff1d(self.havuz, self.havuz[self.boy == 0])
        if not len(dolu) and self.adimlar:
            return
        n = len(dolu)
        self.havuz = np.append(self.havuz, dolu)
        self.uye = np.concatenate([self.uye, np.full((n, self.en_cok + 1), self.YOK)])
        self.kalan = [np.concatenate([a, np.zeros((n, *a.shape[1:]), a.dtype)]) for a in self.kalan]
        self.kalan_dm = np.append(self.kalan_dm, np.zeros(n, np.int64))
        self.boy, self.grup_satir = (np.append(a, np.zeros(n, np.int64)) for a in (self.boy, self.grup_satir))
        self.grup_hacim, self.degisen = np.append(self.grup_hacim, np.zeros(n)), np.append(self.degisen, np.ones(n, bool))
        yeni = self.YOK + 1 + np.arange(len(self.uye) - n, len(self.uye))
        for a, bos in zip(self.kalan, self.ozet):
            a[yeni] = bos[self.YOK]
        cift, adim = [], []
        for g in np.split(np.argsort(self.havuz, kind="stable"), np.cumsum(np.bincount(self.havuz))[:-1]):
            i, j, a = _fikstur(len(g))
            cift.append(np.stack([g[i], g[j]], axis=1))
            adim.append(a)
        cift, adim = np.concatenate(cift), np.concatenate(adim)
        self.adimlar = np.split(cift[np.argsort(adim, kind="stable")], np.cumsum(np.bincount(adim))[:-1])

    def _alt_sinir(self, kalan: np.ndarray, gelen: np.ndarray, boy: np.ndarray) -> np.ndarray:
        """`kalan`'a `gelen` eklenince tur en az bu kadardır (dm); boş kalan grupta 0."""
        (on, atla, sol, sag), (on2, atla2, sol2, sag2) = ([a[i] for a in d] for d, i in
                                                        ((self.kalan, kalan), (self.ozet, gelen)))
        sinir = alt_sinir_dm(np.maximum(on, on2), np.maximum(atla, atla2), np.minimum(sol, sol2), np.maximum(sag, sag2))
        return np.where(boy > 0, np.maximum(sinir, self.kalan_dm[kalan]), 0)

    def _adaylar(self, ga: np.ndarray, gb: np.ndarray) -> tuple[np.ndarray, ...]:
        """Grup çiftlerinin sınırlara uyan ve ilk üst sınırı geçen hamleleri: çift, `uye` sütunları, ayırmadan
        kazanılan süre (sn) ve hamleden sonraki sipariş sayıları."""
        a, b = self.uye[ga][:, :, None], self.uye[gb][:, None, :]
        var_a, var_b = a < self.YOK, b < self.YOK
        sayi = var_b.astype(np.int64) - var_a
        satir, hacim = self.satir[b] - self.satir[a], self.hacim[b] - self.hacim[a]

        def yeni(dizi, fark):
            return dizi[ga][:, None, None] + fark, dizi[gb][:, None, None] - fark

        (na, nb), (la, lb), (ha, hb) = yeni(self.boy, sayi), yeni(self.grup_satir, satir), yeni(self.grup_hacim, hacim)
        ayrilan = self.grup_satir * (self.boy > 1)
        ayirma = self.ayirma * ((ayrilan[ga] + ayrilan[gb])[:, None, None] - la * (na > 1) - lb * (nb > 1))
        uyar = ((na <= self.en_cok) & (nb <= self.en_cok) & (ha <= ARABA_UST) & (hb <= ARABA_UST)
                & ((self.biraktigi_dm[a] + self.biraktigi_dm[b]) / (10 * PLAN_HIZI_M_SN) + ayirma > EN_AZ_KAZANC_SN))
        # `YOK` yalnız son sütunuyla sayılır; iki yanı `YOK` olan hamle yoktur
        son = np.arange(self.en_cok + 1) == self.en_cok
        uyar &= (var_a | son[:, None]) & (var_b | son) & (var_a | var_b)
        p, i, j = np.nonzero(uyar)
        return p, i, j, ayirma[p, i, j], na[p, i, j], nb[p, i, j]

    def _hamleler(self, ga: np.ndarray, gb: np.ndarray) -> np.ndarray:
        """Ortak grubu olmayan çiftlerde çiftin en çok kısaltan hamlesini yapar; değişen gruplar döner."""
        def sn(dm, ayirma):
            return np.round(dm / (10 * PLAN_HIZI_M_SN) + ayirma, 6)

        def yeni_uye(g, sutun, gelen):
            uye = self.uye[g]
            uye[np.arange(len(g)), sutun] = gelen
            return uye

        p, i, j, ayirma, na, nb = self._adaylar(ga, gb)
        a, b, oa, ob = ga[p], gb[p], self.uye[ga[p], i], self.uye[gb[p], j]
        kalan_a, kalan_b = np.where(oa < self.YOK, oa, self.YOK + 1 + a), np.where(ob < self.YOK, ob, self.YOK + 1 + b)
        eski = self.kalan_dm[self.YOK + 1 + a] + self.kalan_dm[self.YOK + 1 + b]
        # her adım yeni turlardan birini daha iyi bilir, umudu kalmayan hamleler elenir
        dm_a, dm_b = self._alt_sinir(kalan_a, ob, na), self.kalan_dm[kalan_b]
        for adim in range(4):
            if adim == 1:
                dm_b = self._alt_sinir(kalan_b, oa, nb)
            elif adim == 2:
                dm_a = self._tur_dm(yeni_uye(a, i, ob))
            elif adim == 3:
                dm_b = self._tur_dm(yeni_uye(b, j, oa))
            kazanc = sn(eski - dm_a - dm_b, ayirma)
            k = kazanc > EN_AZ_KAZANC_SN
            p, i, j, ayirma, nb, a, b, oa, ob, kalan_b, eski, dm_a, dm_b, kazanc = (
                z[k] for z in (p, i, j, ayirma, nb, a, b, oa, ob, kalan_b, eski, dm_a, dm_b, kazanc))
            if not len(p):
                return p
        o = np.lexsort((j, i, -kazanc, p))
        o = o[np.unique(p[o], return_index=True)[1]]
        g = np.concatenate([a[o], b[o]])
        self.uye[g] = np.sort(yeni_uye(g, np.concatenate([i[o], j[o]]), np.concatenate([ob[o], oa[o]])), axis=1)
        self._yenile(g)
        return g

    def tur(self) -> bool:
        """Her grup çiftini bir kez ele alır. Hamle yapıldı mı?"""
        self._bos_grup_ekle()
        onceki, self.degisen = self.degisen, np.zeros(len(self.uye), bool)
        for adim in self.adimlar:
            bak = onceki | self.degisen
            adim = adim[bak[adim].any(axis=1) & (self.boy[adim] > 0).any(axis=1)]
            for k in range(0, len(adim), PARTI_CIFT):
                self.degisen[self._hamleler(*adim[k:k + PARTI_CIFT].T)] = True
        return bool(self.degisen.any())

    def gruplar(self) -> list[np.ndarray]:
        """Havuz başına sipariş -> grup no; gruplar en küçük siparişlerinin sırasıyla 0'dan numaralıdır."""
        ilk = np.empty(self.YOK, np.int64)
        g, c = np.nonzero(self.uye < self.YOK)
        ilk[self.uye[g, c]] = self.uye[g, 0]
        return [np.unique(ilk[a:b], return_inverse=True)[1] for a, b in zip(self.ofset, self.ofset[1:])]


def _dogrula(h: Havuz, grup: np.ndarray, en_cok: int) -> None:
    if len(grup) != len(h):
        raise ValueError(f"{len(h)} siparişlik havuza {len(grup)} grup numarası")
    boy, hacim = np.bincount(grup), np.bincount(grup, weights=h.hacim)
    if boy.max() > en_cok or (boy == 0).any() or ((boy > 1) & (hacim > ARABA_UST)).any():
        raise ValueError(f"grup numaraları boşluksuz, gruplar en çok {en_cok} sipariş ve {ARABA_UST:.0f} dm³ olmalı")


def iyilestir_hepsi(havuzlar: Sequence[Havuz], gruplar: Sequence[np.ndarray], ayar: Ayar,
                    en_cok: int | None = None) -> list[np.ndarray]:
    """Her havuzun `iyilestir`'i. Havuzlar birlikte ilerlediğinden tek tek çağırmaktan hızlıdır."""
    en_cok = ayar.en_cok if en_cok is None else en_cok
    for h, grup in zip(havuzlar, gruplar, strict=True):
        _dogrula(h, grup, en_cok)
    if ayar.yerel_tur < 1 or not len(havuzlar):
        return list(gruplar)
    parti = np.cumsum([len(h) for h in havuzlar]) // PARTI_SIPARIS
    sonuc = []
    for k in np.split(np.arange(len(havuzlar)), np.flatnonzero(np.diff(parti)) + 1):
        arama = _Arama([havuzlar[i] for i in k], [gruplar[i] for i in k], ayar.ayirma_sn, en_cok)
        for _ in range(ayar.yerel_tur):
            if not arama.tur():
                break
        sonuc += arama.gruplar()
    return sonuc


def iyilestir(havuz: Havuz, grup: np.ndarray, ayar: Ayar, en_cok: int | None = None) -> np.ndarray:
    """Sipariş -> grup no: `grup`'un (0'dan boşluksuz) en çok `ayar.yerel_tur` tur aramayla iyileşmiş hali
    (modül belgesi). 0 turda `grup` aynen döner."""
    return iyilestir_hepsi([havuz], [grup], ayar, en_cok)[0]


def grupla_ve_iyilestir(havuzlar: Sequence[Havuz], ayar: Ayar, en_cok: int | None = None) -> list[np.ndarray]:
    """K5'in gruplaması: K3'ün grupları, yerel aramayla."""
    return iyilestir_hepsi(havuzlar, grupla_hepsi(havuzlar, ayar, en_cok), ayar, en_cok)


def k5_birlesik(g: KolGirdisi, ayar: Ayar, gruplayan: Gruplayan | None = None) -> pd.DataFrame:
    """K5: K4, grupları `ayar.yerel_tur` tur yerel aramayla iyileşmiş (ya da `gruplayan`'ın)."""
    return k4_kesim(g, ayar, gruplayan or grupla_ve_iyilestir)

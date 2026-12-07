"""K5 Birleşik: K4'ün günü üstünde gün başına yerel arama.

**Durum** (`Durum`). Günün rotaları tip seçiminden önceki içerikleriyle, `(duraklar, paylar)`: K2'nin
sefer adımına giren sıra; ve parsiyel teslimatlar. Başlangıç K4'ün günüdür (`arac.gun_rotalari`, aynı
sırayla); bu yüzden `yerel_tur = 0` K4'le birebir aynıdır.

**Kurulum ve ölçüt.** Rota içeriği K4'ün kuralıyla kurulur: `birlestirme.rota_kur` (yükü taşıyan en
küçük uygun tip, basamaklı kalkış, pay 0'daki ihlal), sonra `arac.tip_secenekleri` (her uygun tipte
K2'nin sefer adımı). Günün tipleri `arac.filo_sec`'le seçilir. Gün TL'si seçilen öz TL'ler + tip başına
öz filoyu aşan rota sayısı × `sefer_tl × (KIRALIK_PRIM − 1)` + parsiyel TL'dir: günün planının
`zaman.plan_tl(...)["toplam"]`'ı (testli). Gün ihlali seçilen seçeneklerin pay 0'daki ihlal toplamı,
planın planlanan ihlalidir.

**Hamleler**, her turda bu sırayla; rotalar durumdaki, duraklar rotadaki sırayla taranır:
1. Taşı: bir rotanın bir durağı (teslimat ya da bölünmüş teslimatın bir payı, payıyla) başka bir
   rotanın her konumuna (baştan sona); durak Lumoda'nın parsiyel teslimatıysa (uzak) parsiyele de.
   Sonra parsiyeldeki her uzak teslimat (`teslimat_id` sırasıyla) her rotanın her konumuna. Aynı
   teslimatın başka payını taşıyan rotaya taşınmaz. Yeni rota açılmaz; boşalan rota silinir.
2. Değiştir: iki rotanın birer durağı yer değiştirir, her biri ötekinin konumuna.
3. Sefer içi 2-opt: bir rotanın `i..j` durakları ters çevrilir.
Lumoda'nın rotalı gönderdiği teslimat parsiyele itilmez.

**Kabul.** Hamlenin yeni rotaları K3'ün koşullarını tutar (`birlestirme.birlestir`'in sınamalarıyla):
2. bir tipe sığar (`rota_kur` `None` değil); 3. yeni rotaların pay 0'daki ihlali (`Rota.ihlal`, R14)
toplamı yerini aldıkları rotalarınkini aşmaz, parsiyel 0 sayılır (R18); 4. sürüş sınırı
(`pencere.surus_siniri_icinde`, R16). Tek başına kalan uzak teslimatın rotası pay 0'da ihlalsizdir
(R18, `arac.kendi_araci_izinli`: K4'ün kendi aracı kuralı). Ayrıca gün ihlali artmaz: filo adımı
dokunulmayan bir rotanın tipini de değiştirebilir, gün toplamı onu da kapsar. Gün TL'si `EPS`'ten fazla
düşen ilk hamle uygulanır ve tur biter. En çok `ayar.yerel_tur` tur; hamlesiz tur aramayı bitirir.

**Ön eleme** (yalnız hız; sonucu değiştirmez). Hamlenin gün TL'sinin alt sınırı: dokunulmayan rotaların
en ucuz seçeneği + yeni rotaların alt sınırı (`Gun.alt_sinir`) + parsiyel TL (kiralık primi ≥ 0). Alt
sınır gün TL'sinden `EPS` kadar küçük değilse hamle kurulmadan atlanır. Rota içeriğinin alt sınırı,
uygun tipleri üstünde en küçük `sefer_tl + KM × km_tl + (PD / hiz + boşaltma) / 60 × saat_tl`'dir.
KM ve PD depo ve duraklardan geçen her turun km'si ve planlanan sürüş dakikası için alt sınırdır: her
noktaya en ucuz giriş bacaklarının (ya da her noktadan en ucuz çıkışların) toplamı; üçgen eşitsizliği
gerekmez (mesafe tablosunun km'si onu her yerde sağlamaz). Rotanın süresi sürüş ve boşaltmadan kısa
olamaz; mola ve bekleme ≥ 0.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Sequence
from typing import NamedTuple

import pandas as pd
from perakende_veri.lojistik.sabitler import KIRALIK_PRIM

from . import arac, birlestirme, pencere, sira, zaman
from .arac import AracRotasi, Secenek
from .ayar import Ayar
from .birlestirme import Rota
from .girdi import KolGirdisi
from .sabitler import DEPO, EPS

Icerik = tuple[tuple[str, ...], tuple[float, ...]]  # (duraklar, paylar)


class Durum(NamedTuple):
    rotalar: tuple[Icerik, ...]  # K2'nin sefer adımına giren sırayla
    parsiyel: tuple[str, ...]    # `teslimat_id` sırasıyla


class Hamle(NamedTuple):
    durum: Durum                 # hamleden sonra
    cikan: tuple[Icerik, ...]    # yerini bırakan rotalar
    giren: tuple[Icerik, ...]    # yeni rotalar (boşalan rota girmez)


class Arama(NamedTuple):
    durum: Durum
    tur: int    # koşulan tur, hamlesiz son tur dahil
    hamle: int  # kabul edilen hamle


def _tur_alt(dugumler: Sequence[int], m: list[list[float]]) -> float:
    """`dugumler`'den (her biri bir kez) geçen her kapalı turun `m` toplamı için alt sınır: her
    noktaya en ucuz giriş bacaklarının ya da her noktadan en ucuz çıkışların toplamının büyüğü."""
    n = len(dugumler)
    giris = sum(min(m[dugumler[u]][dugumler[v]] for u in range(n) if u != v) for v in range(n))
    cikis = sum(min(m[dugumler[u]][dugumler[v]] for v in range(n) if v != u) for u in range(n))
    return max(giris, cikis)


class Gun:
    """Bir günün araması: kurulum önbellekleri (içerik başına), ölçüt ve hamleler."""

    def __init__(self, tarih, g: KolGirdisi, ayar: Ayar):
        self.tarih, self.g, self.ayar = pd.Timestamp(tarih), g, ayar
        self.b = zaman.baglam(g)
        _, lp = sira.lumoda(g)
        p = lp[pd.to_datetime(lp.tarih).dt.normalize() == self.tarih.normalize()]
        self.ptl = {t: float(x) for t, x in zip(p.teslimat_id, zaman.parsiyel_tl(p, g))}
        self.ek = {t: a.sefer_tl * (KIRALIK_PRIM - 1) for t, a in self.b.arac.items()}
        self._rota: dict[Icerik, Rota | None] = {}
        self._sec: dict[Icerik, dict[str, Secenek]] = {}
        self._alt: dict[Icerik, float | None] = {}

    # --- kurulum -------------------------------------------------------------------------

    def baslangic(self) -> Durum:
        rotalar, parsiyel = arac.gun_rotalari(self.tarih, self.g, self.ayar)
        return Durum(tuple((r.duraklar, r.paylar) for r in rotalar), tuple(parsiyel))

    def rota(self, icerik: Icerik) -> Rota | None:
        if icerik not in self._rota:
            self._rota[icerik] = birlestirme.rota_kur(*icerik, self.g, self.ayar)
        return self._rota[icerik]

    def gecerli(self, icerik: Icerik) -> bool:
        """K3'ün 2. ve 4. koşulu."""
        r = self.rota(icerik)
        return r is not None and pencere.surus_siniri_icinde(r.duraklar, r.paylar, r.tip, self.g, self.ayar)

    def secenekler(self, icerik: Icerik) -> dict[str, Secenek]:
        if icerik not in self._sec:
            self._sec[icerik] = arac.tip_secenekleri(self.tarih, self.rota(icerik), self.g, self.ayar)
        return self._sec[icerik]

    def en_ucuz(self, icerik: Icerik) -> float:
        return min(s.tl for s in self.secenekler(icerik).values())

    def alt_sinir(self, icerik: Icerik) -> float | None:
        """İçeriğin her tip seçeneğinin TL'si için alt sınır (modül belgesi); tipe sığmıyorsa `None`."""
        if icerik in self._alt:
            return self._alt[icerik]
        d, p = icerik
        b = self.b
        tipler = zaman.uygun_tipler(birlestirme.yuk(d, p, b), d, self.g)
        deger = None
        if tipler:
            h = [b.teslimat[t].hedef_no for t in d]
            km = _tur_alt([b.depo, *h], b.km)
            pdk = _tur_alt([b.depo, *h], b.plan_dk)
            bos = sum(b.bos_sabit[x] + q * b.teslimat[t].palet * b.bos_palet[x] for t, q, x in zip(d, p, h))
            deger = min(a.sefer_tl + km * a.km_tl + (pdk / a.hiz + bos) / 60 * a.saat_tl
                        for a in (b.arac[t] for t in tipler))
        self._alt[icerik] = deger
        return deger

    # --- ölçüt ---------------------------------------------------------------------------

    def degerlendir(self, d: Durum) -> tuple[float, int, list[str]]:
        """Gün TL'si, gün ihlali ve rota başına tip (modül belgesi)."""
        sec = [self.secenekler(r) for r in d.rotalar]
        tipler = arac.filo_sec([{t: s.tl for t, s in x.items()} for x in sec], self.g)
        n = Counter(tipler)
        tl = (sum(x[t].tl for x, t in zip(sec, tipler))
              + sum(self.ek[t] * max(0, k - self.b.arac[t].oz) for t, k in n.items())
              + sum(self.ptl[t] for t in d.parsiyel))
        return tl, sum(x[t].ihlal for x, t in zip(sec, tipler)), tipler

    def arac_rotalari(self, d: Durum) -> list[AracRotasi]:
        return arac.arac_rotalari([self.secenekler(r) for r in d.rotalar], self.g)

    # --- arama ---------------------------------------------------------------------------

    def hamleler(self, d: Durum) -> Iterator[Hamle]:
        """Modül belgesinin hamleleri, sırasıyla."""
        R = d.rotalar

        def yeni(degisen: dict[int, Icerik | None], parsiyel: tuple[str, ...] = d.parsiyel) -> Durum:
            rot = (degisen[m] if m in degisen else r for m, r in enumerate(R))
            return Durum(tuple(r for r in rot if r is not None), parsiyel)

        # 1. taşı
        for i, (da, pa) in enumerate(R):
            for k, t in enumerate(da):
                a2 = (da[:k] + da[k + 1:], pa[:k] + pa[k + 1:]) if len(da) > 1 else None
                kalan = (a2,) if a2 else ()
                for j, (db, pb) in enumerate(R):
                    if j == i or t in db:
                        continue
                    for q in range(len(db) + 1):
                        b2 = (db[:q] + (t,) + db[q:], pb[:q] + (pa[k],) + pb[q:])
                        yield Hamle(yeni({i: a2, j: b2}), (R[i], R[j]), (*kalan, b2))
                if t in self.ptl:
                    yield Hamle(yeni({i: a2}, tuple(sorted((*d.parsiyel, t)))), (R[i],), kalan)
        for t in d.parsiyel:
            kalan_p = tuple(x for x in d.parsiyel if x != t)
            for j, (db, pb) in enumerate(R):
                for q in range(len(db) + 1):
                    b2 = (db[:q] + (t,) + db[q:], pb[:q] + (1.0,) + pb[q:])
                    yield Hamle(yeni({j: b2}, kalan_p), (R[j],), (b2,))
        # 2. değiştir
        for i, (da, pa) in enumerate(R):
            for j in range(i + 1, len(R)):
                db, pb = R[j]
                for k, s in enumerate(da):
                    if s in db:
                        continue
                    for q, u in enumerate(db):
                        if u in da:
                            continue
                        a2 = (da[:k] + (u,) + da[k + 1:], pa[:k] + (pb[q],) + pa[k + 1:])
                        b2 = (db[:q] + (s,) + db[q + 1:], pb[:q] + (pa[k],) + pb[q + 1:])
                        yield Hamle(yeni({i: a2, j: b2}), (R[i], R[j]), (a2, b2))
        # 3. sefer içi 2-opt
        for i, (da, pa) in enumerate(R):
            for k in range(len(da) - 1):
                for q in range(k + 1, len(da)):
                    a2 = (da[:k] + da[k:q + 1][::-1] + da[q + 1:], pa[:k] + pa[k:q + 1][::-1] + pa[q + 1:])
                    yield Hamle(yeni({i: a2}), (R[i],), (a2,))

    def _iyilestirir(self, h: Hamle, tl0: float, ihlal0: int, taban: float) -> bool:
        """Hamle kabul edilir ve gün TL'sini düşürür mü (`taban`: rotaların en ucuz seçenekleri)."""
        alt = [self.alt_sinir(r) for r in h.giren]
        if any(x is None for x in alt):
            return False
        sabit = taban - sum(self.en_ucuz(r) for r in h.cikan) + sum(self.ptl[t] for t in h.durum.parsiyel)
        if sabit + sum(alt) >= tl0 - EPS:
            return False
        if not all(self.gecerli(r) for r in h.giren):
            return False
        if any(len(r[0]) == 1 and r[0][0] in self.ptl and not arac.kendi_araci_izinli(self.rota(r))
               for r in h.giren):
            return False
        if sum(self.rota(r).ihlal for r in h.giren) > sum(self.rota(r).ihlal for r in h.cikan):
            return False
        if sabit + sum(self.en_ucuz(r) for r in h.giren) >= tl0 - EPS:
            return False
        tl, ihlal, _ = self.degerlendir(h.durum)
        return ihlal <= ihlal0 and tl < tl0 - EPS

    def tur(self, d: Durum) -> Durum | None:
        """Bir tur: ilk kabul edilen hamleden sonraki durum; yoksa `None`."""
        tl0, ihlal0, _ = self.degerlendir(d)
        taban = sum(self.en_ucuz(r) for r in d.rotalar)
        for h in self.hamleler(d):
            if self._iyilestirir(h, tl0, ihlal0, taban):
                return h.durum
        return None

    def ara(self) -> Arama:
        """K4'ün gününden en çok `ayar.yerel_tur` tur; hamlesiz tur aramayı bitirir."""
        d, tur, hamle = self.baslangic(), 0, 0
        while tur < self.ayar.yerel_tur:
            tur += 1
            yeni = self.tur(d)
            if yeni is None:
                break
            d, hamle = yeni, hamle + 1
        return Arama(d, tur, hamle)


def gun_ara(tarih, g: KolGirdisi, ayar: Ayar) -> Arama:
    """Günün araması: son durum, koşulan tur ve kabul edilen hamle sayısı."""
    return Gun(tarih, g, ayar).ara()


def _plan(gunler: Sequence[tuple[Gun, Durum]], g: KolGirdisi) -> pd.DataFrame:
    _, lp = sira.lumoda(g)
    rotalar, parsiyel = [], []
    for gun, d in gunler:
        rotalar += [(gun.tarih, x.rota_no, DEPO, x.tip, x.cikis_dk, list(x.duraklar), list(x.paylar))
                    for x in gun.arac_rotalari(d)]
        parsiyel += d.parsiyel
    return sira.plan_kur(rotalar, lp[lp.teslimat_id.isin(parsiyel)])


def durum_plani(tarih, d: Durum, g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
    """Günün bir durumunun planı: rotalar K4'ün tip, filo ve `rota_no` kuralıyla, parsiyel satırlar
    Lumoda'nınkiler."""
    return _plan([(Gun(tarih, g, ayar), d)], g)


def k5_birlesik(g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
    """K5: K4'ün günü üstünde gün başına yerel arama (taşı, değiştir, sefer içi 2-opt)."""
    gunler = []
    for tarih in g.gunler:
        gun = Gun(tarih, g, ayar)
        gunler.append((gun, gun.ara().durum))
    return _plan(gunler, g)

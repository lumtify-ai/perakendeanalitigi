"""Plan çizelgesi ve plan maliyeti: kolların adayları değerlendirdiği tek ölçü.

Rota motorunun belgelediği zaman çizelgesidir (`perakende_veri.lojistik.rota` modül belgesinin
1–4. adımları), bütün çarpanlar 1; kol motoru içe aktaramadığı için burada yeniden yazılır ve
testle motorun planlanan çizelgesine (`rota_olc_cekirdek(plan, tablolar, gizli=None)`) 1e-6
içinde bağlanır. Rota başına, dakika, teslimatın `tarih`'ine göre:

1. `cikis_dk`'da `DEPO`'dan çıkılır. Bacak sürüşü `plan_dk / hiz_carpani`. Zorunlu molalar
   `surucu_kurali`'ndan: kesintisiz sürüş sınırından sonra mola; günlük sürüş sınırından sonra,
   sürüş sürecekse dinlenme.
2. Varış hedef günden önceyse hedef günün pencere başına, aynı gün pencereden önceyse pencere
   başına kadar beklenir. Molayı aşan bekleme molanın, dinlenmeyi aşan bekleme dinlenmenin
   yerine geçer.
3. Teslim (boşaltmanın başı) pencere bitişinden sonraysa ya da hedef günden sonraki bir güne
   düşerse durak ihlallidir.
4. Boşaltma `sabit + palet × palet_dk`. Son duraktan sonra `DEPO`'ya dönüş km, süre ve TL'ye girer.

Rota TL'si `sefer_tl × (kiralıksa KIRALIK_PRIM) + km × km_tl + süre / 60 × sürücü_saat_tl`.
Kiralık: (tarih, kaynak, tip) içinde `rota_no` sırasıyla tipin öz araç sayısını aşan rota;
`DEPO` dışından çıkan rotanın öz aracı yoktur. Parsiyel TL `palet × tarife(km)`.
"""

from __future__ import annotations

import weakref
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import DEPO_HAZIR_DK, KIRALIK_PRIM, LUMODA_ILK_VARIS_DK

from .girdi import KolGirdisi
from .sabitler import DEPO, EPS, PARSIYEL


@dataclass(frozen=True)
class _Teslimat:
    hedef_no: int
    hedef_rel: int  # hedef gün − teslimat günü (gün)
    palet: float
    hacim_dm3: float
    agirlik_kg: float


@dataclass(frozen=True)
class _Arac:
    sira: int  # palet kapasitesine göre küçükten büyüğe
    kapasite: np.ndarray  # palet, hacim_dm3, agirlik_kg
    hiz: float
    sefer_tl: float
    km_tl: float
    saat_tl: float
    oz: int  # DEPO'nun öz araç sayısı


@dataclass(frozen=True, eq=False)
class Baglam:
    """`KolGirdisi`'nden çizelgenin dizileri (girdi başına bir kez kurulur)."""
    no: dict[str, int]  # dugum_id -> dugum_no
    depo: int
    km: list[list[float]]
    plan_dk: list[list[float]]
    pencere_bas: list[float]
    pencere_bit: list[float]
    bos_sabit: list[float]
    bos_palet: list[float]
    max_tip: list[int]  # dugum_no -> en büyük izinli tip sırası (mağaza olmayan -1)
    teslimat: dict[str, _Teslimat]
    arac: dict[str, _Arac]
    tipler: tuple[str, ...]  # küçükten büyüğe
    kural: tuple[float, float, float, float, float]
    tarife_alt: np.ndarray
    tarife_tl: np.ndarray


_BAGLAMLAR: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def baglam(g: KolGirdisi) -> Baglam:
    b = _BAGLAMLAR.get(g)
    if b is None:
        b = _BAGLAMLAR[g] = _kur(g)
    return b


def _kur(g: KolGirdisi) -> Baglam:
    dugum = g.dugum.sort_values("dugum_no")
    n = len(dugum)
    if not (dugum.dugum_no.to_numpy() == np.arange(n)).all():
        raise ValueError("dugum_no 0..n-1 olmali")
    no = dict(zip(dugum.dugum_id, dugum.dugum_no.astype(int)))
    m = g.mesafe
    k, h = m.kaynak.map(no), m.hedef.map(no)
    if k.isna().any() or h.isna().any():
        raise ValueError("mesafede düğümde olmayan kimlik")
    km = np.full((n, n), np.nan)
    pdk = np.full((n, n), np.nan)
    km[k.to_numpy(int), h.to_numpy(int)] = m.km.to_numpy(float)
    pdk[k.to_numpy(int), h.to_numpy(int)] = m.plan_dk.to_numpy(float)

    a = g.arac_tipi.sort_values("palet", kind="stable").reset_index(drop=True)
    tipler = tuple(a.arac_tipi)
    oz = g.filo[g.filo.sahiplik == "oz"].arac_tipi.value_counts()
    arac = {r.arac_tipi: _Arac(i, np.array([r.palet, r.hacim_m3 * 1000, r.agirlik_kg], dtype=float),
                               float(r.hiz_carpani), float(r.sefer_tl), float(r.km_tl),
                               float(r.surucu_saat_tl), int(oz.get(r.arac_tipi, 0)))
            for i, r in enumerate(a.itertuples())}

    mt = g.magaza_teslim
    mno = mt.magaza_id.map(no)
    if mno.isna().any():
        raise ValueError("magaza_teslim'de düğümde olmayan mağaza")
    mno = mno.to_numpy(int)
    if not mt.max_arac_tipi.isin(tipler).all():
        raise ValueError("magaza_teslim'de bilinmeyen max_arac_tipi")

    def dizi(deger, bos=np.nan):
        x = np.full(n, bos, dtype=float)
        x[mno] = np.asarray(deger, dtype=float)
        return x.tolist()

    t = g.teslimat
    tarih = pd.to_datetime(t.tarih).dt.normalize()
    rel = (pd.to_datetime(t.varis_tarihi).dt.normalize() - tarih).dt.days
    hno = t.hedef.map(no)
    if hno.isna().any():
        raise ValueError("teslimat hedefi düğümde yok")
    teslimat = {i: _Teslimat(int(hn), int(r), float(p), float(v), float(w))
                for i, hn, r, p, v, w in zip(t.teslimat_id, hno, rel, t.palet, t.hacim_dm3, t.agirlik_kg)}

    sk = g.surucu_kurali.iloc[0]
    kural = (float(sk.kesintisiz_surus_dk), float(sk.mola_dk), float(sk.gunluk_surus_dk),
             float(sk.gunluk_dinlenme_dk), float(sk.haftalik_surus_dk))
    tar = g.parsiyel_tarife.sort_values("km_alt")
    return Baglam(
        no=no, depo=no[DEPO], km=km.tolist(), plan_dk=pdk.tolist(),
        pencere_bas=dizi(mt.pencere_bas_dk), pencere_bit=dizi(mt.pencere_bit_dk),
        bos_sabit=dizi(mt.bosaltma_sabit_dk), bos_palet=dizi(mt.bosaltma_palet_dk),
        max_tip=[int(x) for x in dizi(mt.max_arac_tipi.map({x: i for i, x in enumerate(tipler)}), -1)],
        teslimat=teslimat, arac=arac, tipler=tipler, kural=kural,
        tarife_alt=tar.km_alt.to_numpy(float), tarife_tl=tar.palet_tl.to_numpy(float))


# ---------------------------------------------------------------------------
# Sürücü kuralı: sürüş + zorunlu mola ve dinlenme
# ---------------------------------------------------------------------------


def _sur(t: float, kes: float, gor: float, surus: float, kural) -> tuple[float, float, float]:
    """`surus` dk sürer, gereken mola ve dinlenmeyi ekler; `(t, kes, gor)`. `kes` son moladan,
    `gor` son dinlenmeden beri sürüş dakikasıdır."""
    lim, mola_dk, gun_lim, dinlenme_dk, _ = kural
    kalan = surus
    while kalan > EPS:
        if gor >= gun_lim - EPS:
            t += dinlenme_dk
            gor = kes = 0.0
        elif kes >= lim - EPS:
            t += mola_dk
            kes = 0.0
        adim = max(min(kalan, lim - kes, gun_lim - gor), 0.0)
        t += adim
        kes += adim
        gor += adim
        kalan -= adim
    return t, kes, gor


def _surus_suresi(surus: float, kural) -> float:
    """Dinlenmiş sürücünün `surus` dk sürüşü için geçen süre (zorunlu molalar dahil)."""
    return _sur(0.0, 0.0, 0.0, surus, kural)[0]


# ---------------------------------------------------------------------------
# Rota çizelgesi
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class Cizelge:
    cikis_dk: float
    varis_dk: np.ndarray       # durak başına planlanan varış
    teslim_bas_dk: np.ndarray  # durak başına teslim (boşaltmanın başı, beklemeden sonra)
    donus_dk: float
    surus_dk: float            # mola, dinlenme ve bekleme hariç sürüş
    km: float
    ihlal: int                 # teslimi `pencere_bit − guvenlik_dk`'yı aşan ya da güne kayan durak
    surucu_asimi: bool         # surus_dk × surus_carpani > haftalık sürüş sınırı

    @property
    def sure_dk(self) -> float:
        return self.donus_dk - self.cikis_dk


class CizelgeOkuyucu:
    """Bir durak dizisinin (herhangi bir kalkış ve payla kurulmuş) çizelgelerini okur; kalkış araması
    bir çizelgeyi bütün paylarda okur (Ruling R32). Durakların sınırları bir kez okunur."""

    def __init__(self, duraklar: Sequence[str], g: KolGirdisi):
        b = baglam(g)
        self._sinir = [(d.hedef_rel, b.pencere_bit[d.hedef_no]) for d in (_tes(b, t) for t in duraklar)]
        _, self._mola_dk, _, self._dinlenme_dk, _ = b.kural

    def ihlal(self, c: Cizelge, guvenlik_dk: int) -> int:
        """`guvenlik_dk` payıyla ihlal sayısı: `cizelge(..., guvenlik_dk=guvenlik_dk).ihlal`'in aynısı,
        aynı işlemlerle (teslim zamanları paya bağlı değildir)."""
        n = 0
        for (rel, bit), basla in zip(self._sinir, c.teslim_bas_dk.tolist()):
            tgun = basla // 1440
            if tgun > rel or basla - tgun * 1440 > bit - guvenlik_dk + EPS:
                n += 1
        return n

    def mola_bandinda(self, c: Cizelge) -> bool:
        """İlk durakta en az mola kadar ama dinlenmeden az bekleniyor mu (`cizelge`'nin
        karşılaştırmasıyla). Böyle iki kalkışın çizelgesi ilk teslimden sonra aynıdır: teslim pencere
        başıdır (kalkışa bağlı değil), bekleme kesintisiz sürüşü sıfırlar, günlük sürüş ilk bacağınkidir
        (kalkışa bağlı değil). Kalkış büyüdükçe ilk varış azalmaz, bekleme artmaz; bu yüzden bantta iki
        kalkış arasındaki her kalkış da banttadır."""
        w = float(c.teslim_bas_dk[0]) - float(c.varis_dk[0])
        return w >= self._mola_dk - EPS and not w >= self._dinlenme_dk - EPS


def _tes(b: Baglam, teslimat_id: str) -> _Teslimat:
    try:
        return b.teslimat[teslimat_id]
    except KeyError:
        raise ValueError(f"girdide olmayan teslimat_id: {teslimat_id}") from None


def _arac(b: Baglam, arac_tipi: str) -> _Arac:
    try:
        return b.arac[arac_tipi]
    except KeyError:
        raise ValueError(f"bilinmeyen arac_tipi: {arac_tipi}") from None


def cizelge(duraklar: Sequence[str], paylar: Sequence[float], arac_tipi: str, cikis_dk: float,
            g: KolGirdisi, guvenlik_dk: int = 0, surus_carpani: float = 1.0) -> Cizelge:
    """`duraklar` (teslimat_id, ziyaret sırasıyla) ve payları `DEPO`'dan `cikis_dk`'da çıkan
    `arac_tipi` aracıyla; modül belgesinin 1–4. adımları, bütün çarpanlar 1. `guvenlik_dk`
    yalnız `ihlal`'i, `surus_carpani` yalnız `surucu_asimi`'ni etkiler."""
    if len(duraklar) == 0 or len(duraklar) != len(paylar):
        raise ValueError("durak listesi boş ya da paylarla aynı uzunlukta değil")
    b = baglam(g)
    a = _arac(b, arac_tipi)
    lim, mola_dk, _, dinlenme_dk, haftalik = b.kural
    t = float(cikis_dk)
    kes = gor = 0.0
    konum = b.depo
    km = surus_top = 0.0
    n = len(duraklar)
    varis, teslim = np.empty(n), np.empty(n)
    ihlal = 0
    for j, (tid, pay) in enumerate(zip(duraklar, paylar)):
        d = _tes(b, tid)
        h = d.hedef_no
        surus = b.plan_dk[konum][h] / a.hiz
        t, kes, gor = _sur(t, kes, gor, surus, b.kural)
        km += b.km[konum][h]
        surus_top += surus
        konum = h
        varis[j] = t
        gun = t // 1440
        bas = b.pencere_bas[h]
        if gun < d.hedef_rel:
            basla = d.hedef_rel * 1440 + bas
        elif t - gun * 1440 < bas:
            basla = gun * 1440 + bas
        else:
            basla = t
        w = basla - t
        if w >= mola_dk - EPS:
            kes = 0.0
        if w >= dinlenme_dk - EPS:
            gor = 0.0
        teslim[j] = basla
        tgun = basla // 1440
        if tgun > d.hedef_rel or basla - tgun * 1440 > b.pencere_bit[h] - guvenlik_dk + EPS:
            ihlal += 1
        t = basla + (b.bos_sabit[h] + (pay * d.palet) * b.bos_palet[h])
    surus = b.plan_dk[konum][b.depo] / a.hiz
    t, kes, gor = _sur(t, kes, gor, surus, b.kural)
    km += b.km[konum][b.depo]
    surus_top += surus
    return Cizelge(cikis_dk=float(cikis_dk), varis_dk=varis, teslim_bas_dk=teslim, donus_dk=t,
                   surus_dk=surus_top, km=km, ihlal=ihlal,
                   surucu_asimi=surus_top * surus_carpani > haftalik + EPS)


# ---------------------------------------------------------------------------
# Kalkış
# ---------------------------------------------------------------------------


def _ilk_bacak(b: Baglam, d: _Teslimat, a: _Arac) -> float:
    return _surus_suresi(b.plan_dk[b.depo][d.hedef_no] / a.hiz, b.kural)


def lumoda_kalkisi(ilk: str, arac_tipi: str, g: KolGirdisi) -> float:
    """Lumoda'nın kalkışı: ilk durağa (`ilk`, teslimat_id) planlanan varış hedef günün
    `LUMODA_ILK_VARIS_DK`'sı olacak biçimde geriden (aşağı yuvarlı dk); `DEPO_HAZIR_DK`'dan
    erken olamaz."""
    b = baglam(g)
    d = _tes(b, ilk)
    gec = _ilk_bacak(b, d, _arac(b, arac_tipi))
    return max(float(np.floor(d.hedef_rel * 1440 + LUMODA_ILK_VARIS_DK - gec)), float(DEPO_HAZIR_DK))


def kalkis_izgarasi(duraklar: Sequence[str], arac_tipi: str, g: KolGirdisi, ayar) -> list[float]:
    """En geç kalkış aramasının adayları, geçten erkene. Üst sınır ilk durağa planlanan varışı onun
    pencere bitişine denk getiren kalkıştır; oradan `DEPO_HAZIR_DK`'ya kadar `ayar.kalkis_adim_dk`
    adımla inilir. Üst sınır `DEPO_HAZIR_DK`'dan erkense boş."""
    if len(duraklar) == 0:
        raise ValueError("boş durak listesi")
    if ayar.kalkis_adim_dk <= 0:
        raise ValueError("kalkis_adim_dk pozitif olmalı")
    b = baglam(g)
    d = _tes(b, duraklar[0])
    ust = d.hedef_rel * 1440 + b.pencere_bit[d.hedef_no] - _ilk_bacak(b, d, _arac(b, arac_tipi))
    n = int(np.floor((ust - DEPO_HAZIR_DK + EPS) / ayar.kalkis_adim_dk)) + 1
    return [ust - i * ayar.kalkis_adim_dk for i in range(max(n, 0))]


def en_gec_kalkis(duraklar: Sequence[str], paylar: Sequence[float], arac_tipi: str,
                  g: KolGirdisi, ayar) -> float | None:
    """İhlalsiz en geç kalkış: `kalkis_izgarasi`'nın `ihlal == 0` olan ilk adayı (güvenlik payı
    `ayar.guvenlik_dk`). Aday yoksa `None`."""
    for k in kalkis_izgarasi(duraklar, arac_tipi, g, ayar):
        if cizelge(duraklar, paylar, arac_tipi, k, g, guvenlik_dk=ayar.guvenlik_dk).ihlal == 0:
            return k
    return None


# ---------------------------------------------------------------------------
# Araç tipi
# ---------------------------------------------------------------------------


def uygun_tipler(yuk: np.ndarray, duraklar: Sequence[str], g: KolGirdisi) -> list[str]:
    """`yuk` (palet, hacim_dm3, agirlik_kg) sığan ve durakların en küçük `max_arac_tipi`'sini
    aşmayan tipler, küçükten büyüğe."""
    b = baglam(g)
    ust = min(b.max_tip[_tes(b, t).hedef_no] for t in duraklar)
    y = np.asarray(yuk, dtype=float)
    return [t for t in b.tipler
            if b.arac[t].sira <= ust and bool((y <= b.arac[t].kapasite + EPS).all())]


# ---------------------------------------------------------------------------
# Plan maliyeti
# ---------------------------------------------------------------------------


def _plan(plan: pd.DataFrame) -> pd.DataFrame:
    p = plan.reset_index(drop=True).copy()
    p["tarih"] = pd.to_datetime(p.tarih).dt.normalize()
    p["pay"] = p["pay"].astype(float) if "pay" in p else 1.0
    return p


SEFER_SUTUNLARI = ("tarih", "rota_no", "kaynak", "arac_tipi", "cikis_dk", "durak", "km", "surus_dk",
                   "donus_dk", "sure_dk", "ihlal", "kiralik", "tl")


def rota_tl(c: Cizelge, arac_tipi: str, g: KolGirdisi, kiralik: bool = False) -> float:
    """Çizelgenin planlanan TL'si, `plan_seferleri`'nin formülüyle:
    `sefer_tl × (kiralıksa KIRALIK_PRIM) + km × km_tl + süre / 60 × saat_tl`."""
    a = _arac(baglam(g), arac_tipi)
    return a.sefer_tl * (KIRALIK_PRIM if kiralik else 1.0) + c.km * a.km_tl + c.sure_dk / 60 * a.saat_tl


def plan_seferleri(plan: pd.DataFrame, g: KolGirdisi) -> pd.DataFrame:
    """Rota başına planlanan çizelge ve TL, (tarih, rota_no) sırasıyla. Kalkış rotanın ilk dolu
    `cikis_dk`'sıdır; çizelge her rotayı `DEPO`'dan kurar (kaynağı plan denetimi sınar)."""
    b = baglam(g)
    p = _plan(plan)
    r = p[p.arac_tipi != PARSIYEL].sort_values(["tarih", "rota_no", "sira"], kind="stable")
    satir = []
    for (tarih, rota_no), d in r.groupby(["tarih", "rota_no"], sort=True):
        tip = d.arac_tipi.iloc[0]
        cik = d.cikis_dk.dropna()
        if cik.empty:
            raise ValueError(f"cikis_dk bos rota: {tarih.date()}/{rota_no}")
        c = cizelge(list(d.teslimat_id), list(d.pay), tip, float(cik.iloc[0]), g)
        satir.append((tarih, int(rota_no), d.kaynak.iloc[0], tip, c.cikis_dk, len(d), c.km,
                      c.surus_dk, c.donus_dk, c.sure_dk, c.ihlal))
    s = pd.DataFrame(satir, columns=list(SEFER_SUTUNLARI[:-2]))
    if s.empty:
        return s.assign(kiralik=pd.Series(dtype=bool), tl=pd.Series(dtype=float))
    # öz araç sırası (tarih, kaynak, tip) içinde rota_no sırasıyla; yalnız DEPO'nun öz aracı var
    sira = s.sort_values(["tarih", "kaynak", "arac_tipi", "rota_no"]).groupby(
        ["tarih", "kaynak", "arac_tipi"]).cumcount().reindex(s.index).to_numpy()
    a = s.arac_tipi.map(lambda x: b.arac[x])
    oz = np.where(s.kaynak.to_numpy() == DEPO, [x.oz for x in a], 0)
    s["kiralik"] = sira >= oz
    s["tl"] = (np.array([x.sefer_tl for x in a]) * np.where(s.kiralik, KIRALIK_PRIM, 1.0)
               + s.km.to_numpy() * np.array([x.km_tl for x in a])
               + s.sure_dk.to_numpy() / 60 * np.array([x.saat_tl for x in a]))
    return s


def parsiyel_tl(plan: pd.DataFrame, g: KolGirdisi) -> np.ndarray:
    """Parsiyel satır başına TL: `pay × palet × tarife(kaynaktan yol km'si)`; tarife dilimi
    `km_alt`'a göre sağ-açık."""
    b = baglam(g)
    p = _plan(plan)
    p = p[p.arac_tipi == PARSIYEL]
    if p.empty:
        return np.zeros(0)
    d = [_tes(b, t) for t in p.teslimat_id]
    palet = p.pay.to_numpy() * np.array([x.palet for x in d])
    km = np.array([b.km[b.no[k]][x.hedef_no] for k, x in zip(p.kaynak, d)])
    dilim = np.clip(np.searchsorted(b.tarife_alt, km, side="left") - 1, 0, len(b.tarife_alt) - 1)
    return palet * b.tarife_tl[dilim]


def plan_tl(plan: pd.DataFrame, g: KolGirdisi) -> dict:
    """Planın planlanan TL'si: `rota` (rotalı), `parsiyel`, `toplam` ve `kiralik_rota` sayısı."""
    s = plan_seferleri(plan, g)
    rota_tl = float(s.tl.sum()) if len(s) else 0.0
    par = float(parsiyel_tl(plan, g).sum())
    return {"rota": rota_tl, "parsiyel": par, "toplam": rota_tl + par,
            "kiralik_rota": int(s.kiralik.sum()) if len(s) else 0}

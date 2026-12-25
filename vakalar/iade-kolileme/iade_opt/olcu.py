"""Kolun ölçüsü: motorun kapısı ve işçiliği, vakanın yürüyüşü, sonradan eklenen iki süre.

**Toplam saat** = ayıklama ve koliye koyma + koli kapama + yürüyüş + masada ayırma + rafta arama. İlk ikisi ve koli
sınırları motorundur (`iade_olc`); yürüyüş `yuruyus.tur`'un metresidir. Ayırma ve arama adet başına **ek** sürelerdir,
ölçüm değildir: ölçü yalnız kaç adede yazılacaklarını taşır, saniyeyi `toplam` alır. Toplam bütün saniyelere göre
doğrusal olduğundan başabaş ve harita yeniden koşu istemez.

Ayırma, masada K ≥ 2 bölgeye ayıran kolun her adedine; arama, iki ya da daha çok kolinin birden açık olduğu turun her
adedine yazılır. Sıralı partinin ek süresi bilinmez: `ayirma_adet`'i `None`'dır ve `toplam` onu reddeder.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields, replace

import numpy as np
import pandas as pd
from perakende_veri.lojistik.olc import LojistikVeri, iade_olc
from perakende_veri.lojistik.sabitler import KOLI_KAPAMA_SN, YOLLAR, YURUME_HIZI

from .girdi import Girdi
from .kollar import Kol, TurKaydi, plan, turlar
from .sabitler import ARAMA_SN, AYIRMA_SN, YOGUNLUK_GUN
from .yuruyus import tur

ADAYLAR = ("I2", "I3", "I4")  # haritanın kolları, eşitlik sırasında
CAPA_M = 1e-6  # tek kolilik rezervli turun motordan en çok farkı (metre)


@dataclass(frozen=True)
class Bilesen:
    """Bir dönemin toplanabilir bileşenleri (yol 0). `rezerv`: koliler rezerve uğrar mı."""
    isleme_saat: float
    kapama_saat: float
    yurume_saat: float
    adet: int
    ayirma_adet: int | None
    arama_adet: int
    koli: int
    tur: int
    durak: int
    km: float
    rezerv: bool


@dataclass(frozen=True)
class Olcum(Bilesen):
    """Bütün günlerin ölçüsü; alanları JSON'a yazılabilir (`Olcum(**kayit)` geri kurar).

    `koli_tl` her koli yeni alınırsa gideridir. `acik_koli_ort`/`_ust`: iadesi olan bir parti biterken masada açık duran
    koli sayısının ortalaması ve en çoğu; `acik_koli_adet_ort` partiyi adediyle ağırlıklar (adet başına ödenen süre için).
    `bekleyen_adet`: geldiği partide masadan çıkmayan adet. `kapasite_ihlali`: aynı gün aynı rezerv gözüne sığmayan koliler
    (motorun sayımı), rezerve uğramayan kolda `None`. `haftalik` haftanın pazartesisi, `yillik` yıl -> `Bilesen`
    alanları (`toplam(Bilesen(**x))`)."""
    koli_tl: float
    doluluk: float
    kg_medyan: float
    kg_p95: float
    acik_koli_ort: float
    acik_koli_adet_ort: float
    acik_koli_ust: int
    bekleyen_adet: int
    kapasite_ihlali: int | None
    haftalik: dict[str, dict]
    yillik: dict[str, dict]


def _dilim(kol: Kol, veri: LojistikVeri, g: Girdi, gunler: pd.DatetimeIndex) -> Girdi:
    """`g`'nin, kolun `gunler`'i planlamak için gördüğü günleri; `g` bunların bütün iadelerini taşımıyorsa `ValueError`."""
    gelis = veri.tablolar["iade_gelis"].tarih
    bas, son = gunler.min(), gunler.max()
    if kol.rezerv:
        bas = gelis.min()
    elif kol.ayirma == "yogunluk":
        bas -= pd.Timedelta(YOGUNLUK_GUN, "D")
    d = g.iade[g.iade.tarih.between(bas, son)].reset_index(drop=True)
    if len(d) != gelis.between(bas, son).sum():
        raise ValueError(f"{kol.ad}: girdide {bas.date()} … {son.date()} iadeleri eksik")
    return replace(g, iade=d)


def _acik_koli(kol: Kol, p: pd.DataFrame, gelis: np.ndarray) -> pd.Series:
    """(gün, parti) başına parti biterken masadaki açık koli. Bölgenin ilk iadesinden kapanışa kadar hep tek açık kolisi
    vardır: parti kapanışında partinin, gün kapanışında o ana kadarki günün bölgeleri sayılır."""
    t = pd.DataFrame({"gun": p.tarih, "parti": gelis, "bolge": p.bolge}).drop_duplicates().sort_values(["gun", "parti"])
    if kol.kapanis == "parti":
        return t.groupby(["gun", "parti"]).size()
    yeni = ~t.duplicated(["gun", "bolge"])
    return yeni.groupby([t.gun, t.parti]).sum().groupby(level="gun").cumsum()


def _bekleyen(p: pd.DataFrame, gelis: np.ndarray, tt: list[TurKaydi]) -> int:
    cikis = pd.DataFrame([(t.gun, k.no, t.parti) for t in tt for k in t.koliler], columns=["tarih", "koli_no", "cikis"])
    q = p[["tarih", "koli_no", "adet"]].merge(cikis, on=["tarih", "koli_no"], how="left", validate="many_to_one")
    return int(q.adet[gelis < q.cikis.to_numpy()].sum())


def _bilesen(x: pd.DataFrame, rezerv: bool, ayirir: bool | None) -> dict:
    """Günlerin toplamı, `Bilesen` alanlarıyla."""
    d = {c: x[c].sum().item() for c in x}
    d |= {"ayirma_adet": None if ayirir is None else d["adet"] if ayirir else 0, "rezerv": rezerv}
    return {f.name: d[f.name] for f in fields(Bilesen)}


def olc(kol: Kol, veri: LojistikVeri, g: Girdi, K: int | None, gunler: pd.DatetimeIndex) -> Olcum:
    """Kolu `gunler`'de, yol 0'da ölçer. Yerleşim `g`'ninkidir: motor da `g.yerlesim`'i görür.

    `g` ölçülen günlerden çoğunu taşıyabilir; rezerve giden kol verinin ilk gününden, yoğunluk kolu 28 gün önceden
    başlayarak planlanır ve kesilir. `g` o günleri taşımıyorsa `ValueError`."""
    g = _dilim(kol, veri, g, gunler)
    p = plan(kol, g, K)
    p = p[p.tarih.isin(gunler)].reset_index(drop=True)
    motor = iade_olc(p, LojistikVeri({**veri.tablolar, "yerlesim": g.yerlesim}, veri.tohum), 0, gunler)
    k, ozet = motor.koli, motor.ozet

    tt = turlar(kol, p, g)
    yol = [tur([(x.hedef, x.gozler) for x in t.koliler], rezerv=kol.rezerv, acik=kol.acik) for t in tt]
    if kol.rezerv and not kol.araba:  # çapa: koli başına motorun kendi yürüyüşü
        biz = pd.Series([y.m for y in yol], index=pd.MultiIndex.from_tuples([(t.gun, t.koliler[0].no) for t in tt]))
        fark = (biz - k.set_index(["tarih", "koli_no"]).eval("yerlestirme_m + dagitim_m")).abs()
        if not (fark <= CAPA_M).all():
            raise AssertionError(f"{kol.ad}: yürüyüş motorunkinden ayrıldı ({fark.max()} m)")

    yurume_sn = (k.yerlestirme_m + k.dagitim_m) / YURUME_HIZI
    gunluk = pd.DataFrame({"isleme_saat": (k.iscilik_sn - KOLI_KAPAMA_SN - yurume_sn) / 3600,
                           "kapama_saat": KOLI_KAPAMA_SN / 3600, "adet": k.adet, "koli": 1}).groupby(k.tarih).sum()
    aranan = [sum(x.adet for x in t.koliler) if kol.acik and len(t.koliler) > 1 else 0 for t in tt]
    gunluk = gunluk.join(pd.DataFrame({
        "yurume_saat": [y.m / YURUME_HIZI / 3600 for y in yol], "km": [y.m / 1000 for y in yol],
        "durak": [y.durak for y in yol], "tur": 1, "arama_adet": aranan}).groupby([t.gun for t in tt]).sum())

    ayirir = None if kol.ayirma == "sirali" else kol.bolgeli and K >= 2

    def donemler(ad: pd.Index) -> dict[str, dict]:
        return {donem: _bilesen(x, kol.rezerv, ayirir) for donem, x in gunluk.groupby(ad)}

    gun = gunluk.index
    gelis = g.iade.parti.to_numpy()[pd.Index(g.iade.iade_id).get_indexer(p.iade_id)]
    acik = _acik_koli(kol, p, gelis)
    parti_adet = p.adet.groupby([p.tarih, gelis]).sum()  # `acik` ile aynı sırada: (gün, parti)
    return Olcum(
        **_bilesen(gunluk, kol.rezerv, ayirir),
        koli_tl=ozet["koli_tl"], doluluk=ozet["koli_dolulugu"],
        kg_medyan=float(k.agirlik.median()), kg_p95=float(k.agirlik.quantile(0.95)),
        acik_koli_ort=float(acik.mean()), acik_koli_adet_ort=float(np.average(acik, weights=parti_adet)),
        acik_koli_ust=int(acik.max()), bekleyen_adet=_bekleyen(p, gelis, tt),
        kapasite_ihlali=ozet["kapasite_ihlali"] if kol.rezerv else None,
        haftalik=donemler((gun - pd.to_timedelta(gun.dayofweek, "D")).strftime("%Y-%m-%d")),
        yillik=donemler(gun.strftime("%Y")))


def isleme_yollar(veri: LojistikVeri, plan0: pd.DataFrame, gunler: pd.DatetimeIndex) -> dict[int, float]:
    """Yol -> ayıklama ve koliye koyma saati. Motor işçiyi gelişten atadığından plana bağlı değildir: her kolda aynıdır."""
    return {yol: iade_olc(plan0, veri, yol, gunler).ozet["isleme_saat"] for yol in YOLLAR}


def _katsayi(o: Bilesen) -> dict[str, int]:
    """Süre varsayımı -> o saniyenin kaç kez ödendiği."""
    if o.ayirma_adet is None:
        raise ValueError("ayırma süresi bilinmeyen kolun toplamı yok: `toplam_ayirma_haric`")
    return {"ayirma_sn": o.ayirma_adet, "arama_sn": o.arama_adet, "durak_sn": o.durak, "kapama_sn": 0 if o.rezerv else o.koli}


def toplam(o: Bilesen, isleme: float | None = None, ayirma_sn: float = AYIRMA_SN, arama_sn: float = ARAMA_SN,
           durak_sn: float = 0.0, kapama_sn: float = KOLI_KAPAMA_SN) -> float:
    """Toplam saat. `isleme` verilirse başka yolun ayıklama saatidir (`isleme_yollar`). `kapama_sn` yalnız masadan doğrudan
    rafa giden kolilerin kapamasıdır; rezerve giden koli hep motorun süresini öder."""
    sn = {"ayirma_sn": ayirma_sn, "arama_sn": arama_sn, "durak_sn": durak_sn, "kapama_sn": kapama_sn}
    sabit = (o.isleme_saat if isleme is None else isleme) + o.yurume_saat + (o.kapama_saat if o.rezerv else 0.0)
    return sabit + sum(n * sn[ad] for ad, n in _katsayi(o).items()) / 3600


def toplam_ayirma_haric(o: Bilesen, **sureler) -> float:
    """Masada ayırma **sayılmadan** toplam; ayırma süresi bilinmeyen sıralı parti yalnız böyle söylenir. `sureler`
    `toplam`'ınkilerdir, `ayirma_sn` dışında."""
    return toplam(replace(o, ayirma_adet=0), ayirma_sn=0.0, **sureler)


def basabas(a: Bilesen, b: Bilesen, degisken: str, **sureler) -> float | None:
    """`degisken` kaç saniye olursa iki toplam eşitlenir? (`ayirma_sn`, `arama_sn`, `durak_sn`, `kapama_sn`.) Öbür süreler
    `sureler`'den, yoksa `toplam`'ın varsayılanlarındandır. İki toplam paralelse ya da yalnız eksi saniyede kesişiyorsa
    `None`."""
    ka, kb = _katsayi(a), _katsayi(b)
    if degisken not in ka:
        raise ValueError(f"bilinmeyen süre: {degisken} ({', '.join(ka)})")
    egim = (ka[degisken] - kb[degisken]) / 3600
    if egim == 0:
        return None
    x = (toplam(b, **sureler, **{degisken: 0.0}) - toplam(a, **sureler, **{degisken: 0.0})) / egim
    return x if x >= 0 else None


def bulma_basabas(buyuk: Bilesen, o: Bilesen, **sureler) -> float | None:
    """Büyük kolide ürünü bulmak adet başına kaç saniye uzun sürerse `buyuk`'ün `o`'ya üstünlüğü biter? Motor kolinin içinde
    aramayı saymaz; büyük kolide adet daha çoktur. Zaten geride olan kolda `None`."""
    x = (toplam(o, **sureler) - toplam(buyuk, **sureler)) * 3600 / buyuk.adet
    return x if x >= 0 else None


def harita(olcumler: Mapping[str, Bilesen], sn: Iterable[float] = range(31)) -> pd.DataFrame:
    """İki ek sürenin her ikilisinde İ2, İ3, İ4'ten en az saatlisi (eşitlikte bu sırayla) ve onun İ0 ile İ1'e farkı (eksi
    kazançtır)."""
    sn = list(sn)
    satir = []
    for ayirma in sn:
        for arama in sn:
            t = {ad: toplam(olcumler[ad], ayirma_sn=ayirma, arama_sn=arama) for ad in ("I0", "I1", *ADAYLAR)}
            kazanan = min(ADAYLAR, key=lambda ad: round(t[ad], 9))
            satir.append((ayirma, arama, kazanan, t[kazanan] - t["I0"], t[kazanan] - t["I1"]))
    return pd.DataFrame(satir, columns=["ayirma_sn", "arama_sn", "kazanan", "fark_I0", "fark_I1"])

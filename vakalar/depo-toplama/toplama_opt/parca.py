"""Parça: pencereyi yarım aylık parçalara bölüp her parçayı tek başına planlamak ve ölçmek.

Bir pencere (iki yıl, 2,5 milyon emir) tek seferde belleğe sığar ama birkaç süreçte aynı anda sığmaz. Ölçüm
motorunda günler bağımsızdır; bir parça, o günlerde **toplanan** emirlerle tek başına ölçülünce o günlerin
turları bütün pencereninkilerle aynıdır (`tests/test_parca.py` birebir sınar). Gün sınırını aşan iki iş vardır:

- **K4, K5, akşamı erteleyen ayar.** Bir günün akşam siparişleri ertesi günün işidir. Parçanın girdisine önceki
  günün akşamı ve boş bir ertesi gün eklenir, plandan yalnız parçanın günleri alınır.
- **K2'nin açık grubu.** Parça sonunda dolmamış grubun siparişleri sonraki parçaya devreder ve onun girdisinin
  başına girer. Devirler sırayla hesaplanır (`defter`), parçalar ondan sonra birbirini beklemez.

Pencerenin iki ucunda kural bütün pencereninkidir: önceki günden iş gelmez, son gün ertelenmez, son açık grup
kapanır.

**Defter**, kollardan önce kurulur: parça başına emir ve satır sayıları, satır özeti (`satir_ozeti`: satırların
sırasız toplanabilir özeti), K2'nin devirleri ve yayımlanan ölçüm. Bir kolun parça planlarının özetleri defterin
özetlerine toplanıyorsa pencerenin her emir satırı planlarda tam bir kez vardır (motor yalnız parçanın içini
görür).

**Grup defteri** (`GrupDefteri`) K3–K5'in havuz gruplamalarını saklar. Anahtar havuzun içeriği (sipariş başına
hacim, satırların gözleri), sipariş sınırı ve ayırma süresidir: aynı gün, aynı dalga başı ve sonu aynı havuzdur,
hangi kolun ya da ayarın istediği önemli değildir.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd
from perakende_veri.lojistik.olc import LojistikVeri

from . import girdi, olcu
from .ayar import Ayar
from .girdi import KolGirdisi
from .gruplama import k2_acik
from .kollar import KOLLAR, Kol
from .plan import bas_isareti
from .yakinlik import Gruplayan, Havuz, grupla_hepsi
from .yerel import iyilestir_hepsi

BIR_GUN = pd.Timedelta(days=1)
Oku = Callable[[pd.Timestamp, pd.Timestamp], LojistikVeri]  # `olcu.pencere_oku` ya da testin tabloları


# ---------------------------------------------------------------------------
# Parçalar
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Parca:
    bas: pd.Timestamp
    bit: pd.Timestamp
    pencere: tuple[pd.Timestamp, pd.Timestamp]

    @property
    def ad(self) -> str:
        return f"{self.bas:%Y%m%d}"

    @property
    def gunler(self) -> pd.DatetimeIndex:
        return girdi.gun_dizini(self.bas, self.bit)


def parcalar(pencere: tuple) -> list[Parca]:
    """Ayın 1–15'i ve kalanı. Ay ve yıl sınırı aşılmaz: yıl toplamları parça toplamlarıdır."""
    g = girdi.gun_dizini(*pencere)
    kes = np.flatnonzero(bas_isareti(g.year.to_numpy(), g.month.to_numpy(), g.day.to_numpy() > 15))
    return [Parca(g[a], g[b - 1], (g[0], g[-1])) for a, b in zip(kes, np.append(kes[1:], len(g)))]


def parca_girdisi(p: Parca, oku: Oku) -> tuple[LojistikVeri, KolGirdisi]:
    """Parçanın ve (pencerede varsa) önceki gününün tabloları ve girdisi."""
    bas = max(p.bas - BIR_GUN, p.pencere[0])
    veri = oku(bas, p.bit)
    return veri, girdi.kol_girdisi(veri, bas, p.bit)


def _ekle(p: Parca, g: KolGirdisi, devreden: Sequence[str], aksam: bool, ertesi: bool) -> KolGirdisi:
    """Parçanın emirleri, `devreden` siparişler ve istenirse önceki günün kesimden sonra düşen siparişleri."""
    e = g.emir
    ic = (e.is_gunu >= p.bas).to_numpy()
    if len(devreden):
        i = pd.Index(e.emir_id).get_indexer(devreden)
        if (i < 0).any():
            raise ValueError(f"{p.ad}: devreden sipariş önceki günden eski: {np.asarray(devreden)[i < 0][:5].tolist()}")
        ic[i] = True
    if aksam:
        ic |= (e.online & (e.etkin_kesim_dk >= 1440)).to_numpy()
    return girdi.emir_sec(g, ic, girdi.gun_dizini(g.gunler[0], p.bit + BIR_GUN if ertesi else p.bit))


def parca_plani(kol: Kol, ayar: Ayar, p: Parca, g: KolGirdisi, d: dict, gruplayan: Gruplayan | None = None) -> pd.DataFrame:
    """Kolun bütün pencere planının, parçanın günlerindeki satırları. `g` `parca_girdisi`'nin, `d` `defter`'dir."""
    devreden = kalan = ()
    if kol.ad == "K2":
        x = d["parcalar"][p.ad]
        devreden, kalan = (x[a].get(str(min(ayar.n, ayar.en_cok))) for a in ("devreden", "kalan"))
        if devreden is None:
            raise ValueError(f"defterde n = {min(ayar.n, ayar.en_cok)} yok")
    ertesi = ayar.aksam_ertele and p.bit < p.pencere[1]
    plan = kol.planla(_ekle(p, g, devreden, ayar.aksam_ertele, ertesi), ayar, gruplayan)
    tut = ((plan.tarih >= p.bas) & (plan.tarih <= p.bit)).to_numpy()
    if len(kalan):
        tut &= ~plan.emir_id.isin(kalan).to_numpy()
    plan = plan[tut].reset_index(drop=True)
    gun, tur_no = plan.tarih.to_numpy(), plan.tur_no.to_numpy()
    tur = np.cumsum(bas_isareti(gun, tur_no)) - 1  # düşen turların numaraları kapanır
    plan["tur_no"] = (tur - np.maximum.accumulate(np.where(bas_isareti(gun), tur, 0))).astype(np.int32)
    return plan


def plan_verisi(veri: LojistikVeri, plan: pd.DataFrame, p: Parca, ayirma_sn: float) -> olcu.PencereVerisi:
    """Parçanın ölçüm tabloları: yalnız `plan`'ın emirleri ve onların bütün satırları."""
    e, st = veri.tablolar["toplama_emri"], veri.tablolar["toplama_satiri"]
    emirler = plan.emir_id.astype("category").cat.remove_unused_categories().cat.categories
    return ayirma_ver(olcu.PencereVerisi(
        {**veri.tablolar, "toplama_emri": e[e.emir_id.isin(emirler)].reset_index(drop=True),
         "toplama_satiri": st[st.emir_id.isin(emirler)].reset_index(drop=True)}, veri.tohum, p.gunler), ayirma_sn)


def ayirma_ver(pv: olcu.PencereVerisi, ayirma_sn: float) -> olcu.PencereVerisi:
    return replace(pv, tablolar={**pv.tablolar, "toplama_ayar": pd.DataFrame({"ayirma_sn": [float(ayirma_sn)]})})


# ---------------------------------------------------------------------------
# Özetler ve defter
# ---------------------------------------------------------------------------


def satir_ozeti(satir: pd.DataFrame) -> int:
    """(`emir_id`, `urun_id`, `adet`) satırlarının sıradan bağımsız, toplanabilir (mod 2^64) özeti."""
    h = pd.util.hash_pandas_object(satir[["emir_id", "urun_id", "adet"]].astype({"adet": np.int64}), index=False)
    return int(h.sum())


def plan_ozeti(plan: pd.DataFrame) -> str:
    """Planın bütün sütunlarının, satır sırasıyla özeti (kategori kodlarına bağlı değil)."""
    h = hashlib.sha256(",".join(plan.columns).encode())
    h.update(pd.util.hash_pandas_object(plan, index=False).to_numpy().tobytes())
    return h.hexdigest()[:16]


def defter(parcalar_: Sequence[Parca], oku: Oku, n_ler: Iterable[int], yayim: Path | None = None) -> dict:
    """Modül belgesindeki defter. `n_ler` K2'nin devri hesaplanacak grup büyüklükleri; `yayim` katmanın dizini
    (verilirse yayımlanan ölçümün özeti de girer)."""
    d, acik = {}, {str(n): [] for n in sorted(set(n_ler))}
    for p in parcalar_:
        veri, g = parca_girdisi(p, oku)
        ic = _ekle(p, g, (), False, False)
        online = ic.emir.online.to_numpy()
        gun = ic.emir.groupby([ic.emir.is_gunu, online]).size().unstack(fill_value=0).reindex(p.gunler)
        if not (gun.sum(axis=1) > 0).all():
            raise ValueError(f"{p.ad}: emri olmayan gün")
        kalan = {}
        for n, devreden in acik.items():
            k = _ekle(p, g, devreden, False, False)
            kalan[n] = k.emir.emir_id.iloc[k2_acik(k, Ayar(n=int(n)))].tolist() if p.bit < p.pencere[1] else []
        d[p.ad] = {"gun": [f"{x:%Y%m%d}" for x in p.gunler], "emir": len(ic.emir), "online": int(online.sum()),
                   "satir": len(ic.satir), "satir_ozeti": satir_ozeti(ic.satir),
                   "gun_online": gun[True].astype(int).tolist(), "gun_magaza": gun.get(False, 0 * gun[True]).astype(int).tolist(),
                   "devreden": acik, "kalan": kalan}
        if yayim is not None:
            k0 = KOLLAR["K0"].planla(ic, Ayar())
            d[p.ad]["yayimlanan"] = olcu.yayimlanan_ozet(k0, plan_verisi(veri, k0, p, 0.0), yayim)
        acik = kalan
    return {"parcalar": d}


# ---------------------------------------------------------------------------
# Grup defteri
# ---------------------------------------------------------------------------


class GrupDefteri:
    """Havuz -> gruplar; `dosya`'da (npz) kalıcı. Aynı dosyayı aynı anda tek süreç kullanır."""

    def __init__(self, dosya: Path):
        self.dosya, self.kirli, self.gruplar = Path(dosya), False, {}
        if self.dosya.exists():
            with np.load(self.dosya) as z:
                anahtar, boy, grup = z["anahtar"], z["boy"], z["grup"]
            self.gruplar = dict(zip((bytes(k) for k in anahtar), np.split(grup, np.cumsum(boy)[:-1])))

    def __len__(self) -> int:
        return len(self.gruplar)

    def yaz(self) -> None:
        if not self.kirli:
            return
        gecici = self.dosya.with_name(f"{self.dosya.name}.{os.getpid()}.tmp")
        with open(gecici, "wb") as f:
            np.savez(f, anahtar=np.array([np.frombuffer(k, np.uint8) for k in self.gruplar]),
                     boy=np.array([len(x) for x in self.gruplar.values()]), grup=np.concatenate(list(self.gruplar.values())))
        yerine_koy(gecici, self.dosya)
        self.kirli = False

    def _al(self, havuzlar: Sequence[Havuz], ayar: Ayar, yerel_tur: int, hesapla) -> list[np.ndarray]:
        anahtarlar = []
        for h in havuzlar:
            k = hashlib.sha256(f"{ayar.en_cok};{ayar.ayirma_sn!r};{yerel_tur};{len(h)}".encode())
            for a in (h.hacim, h.satir_emir.astype(np.int64), h.x, h.y):
                k.update(np.ascontiguousarray(a).tobytes())
            anahtarlar.append(k.digest())
        eksik = [i for i, k in enumerate(anahtarlar) if k not in self.gruplar]
        if eksik:
            for i, grup in zip(eksik, hesapla(eksik), strict=True):
                self.gruplar[anahtarlar[i]] = grup.astype(np.uint16)
            self.kirli = True
        return [self.gruplar[k].astype(np.int64) for k in anahtarlar]

    def _yakin(self, havuzlar: Sequence[Havuz], ayar: Ayar) -> list[np.ndarray]:
        return self._al(havuzlar, ayar, 0, lambda i: grupla_hepsi([havuzlar[k] for k in i], ayar))

    def _yerel(self, havuzlar: Sequence[Havuz], ayar: Ayar) -> list[np.ndarray]:
        def hesapla(i):
            h = [havuzlar[k] for k in i]
            return iyilestir_hepsi(h, self._yakin(h, ayar), ayar)
        return self._al(havuzlar, ayar, ayar.yerel_tur, hesapla) if ayar.yerel_tur else self._yakin(havuzlar, ayar)

    def gruplayan(self, kol: str) -> Gruplayan | None:
        """Kolun dalgalarını bölen fonksiyon; dalgası olmayan kolda `None`."""
        return {"K3": self._yakin, "K4": self._yakin, "K5": self._yerel}.get(kol)


# ---------------------------------------------------------------------------
# Parça işi (işçi süreçte)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class KolIsi:
    """Bir kolun bir ayarla planı ve istenen ölçümleri: (yol, ayırma süresi)."""
    kol: str
    ayar: Ayar
    olcumler: tuple[tuple[int, float], ...]

    @property
    def dosya(self) -> str:
        return f"{self.kol}_{self.ayar.kimlik}.json"


def olcum_adi(yol: int, ayirma_sn: float) -> str:
    return f"{yol}|{float(ayirma_sn)}"


def yerine_koy(gecici: Path, hedef: Path) -> None:
    """`os.replace`; dosyayı o an başka bir program (virüs tarayıcısı) tutuyorsa biraz bekleyip yeniden dener."""
    for bekle in (0.1, 0.5, 2, 5, None):
        try:
            return os.replace(gecici, hedef)
        except PermissionError:
            if bekle is None:
                raise
            time.sleep(bekle)


def yaz_json(d: dict, hedef: Path, girinti: int | None = 1) -> None:
    """Geçici adla yazıp yerine koyar: yarım dosya kalmaz."""
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_name(f"{hedef.name}.{os.getpid()}.tmp")
    gecici.write_text(json.dumps(d, ensure_ascii=False, indent=girinti, default=lambda x: x.item(),
                                 separators=None if girinti else (",", ":")), encoding="utf-8")
    yerine_koy(gecici, hedef)


def parca_isi(p: Parca, isler: Sequence[KolIsi], d: dict, dizin: Path, grup_dosyasi: Path, oku: Oku) -> None:
    """`isler`'in eksik ölçümlerini yapar; her (kol, ayar) bitince yazar."""
    veri, g = parca_girdisi(p, oku)
    grup_dosyasi.parent.mkdir(parents=True, exist_ok=True)
    gruplar = GrupDefteri(grup_dosyasi)
    for i in isler:
        y = dizin / i.dosya
        eski = json.loads(y.read_text(encoding="utf-8")) if y.exists() else None
        plan = parca_plani(KOLLAR[i.kol], i.ayar, p, g, d, gruplar.gruplayan(i.kol))
        gruplar.yaz()
        yeni = {"plan": plan_ozeti(plan), "satir": len(plan), "satir_ozeti": satir_ozeti(plan), "olcum": {}}
        if eski is not None:
            if eski["plan"] != yeni["plan"]:
                raise RuntimeError(f"{y}: aynı kol ve ayar başka plan verdi")
            yeni["olcum"] = eski["olcum"]
        pv = plan_verisi(veri, plan, p, 0.0)
        for yol, sn in i.olcumler:
            if olcum_adi(yol, sn) not in yeni["olcum"]:
                yeni["olcum"][olcum_adi(yol, sn)] = olcu.ayrintili(plan, ayirma_ver(pv, sn), yol).kirilim
        yaz_json(yeni, y, girinti=None)

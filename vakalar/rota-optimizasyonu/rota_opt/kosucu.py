"""Koşucu: plan ve ölçüm önbelleği, süreç havuzu, kalibrasyon ortamı ve koşu blokları.

    cd vakalar/rota-optimizasyonu
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m rota_opt.kosucu kalibre manset tum157 egri tam olc

Bloklar (bu sırayla; her biri önbellekte olanı yeniden kurmaz, öldürülen koşu kaldığı yerden sürer):

- `kalibre`: 2023 pazartesileri (52), yol 0. Kalibre edilen kollar (K2–K5) ızgaranın her ayarıyla,
  K0 ve K1 `Ayar()` ile; `kalibrasyon.kalibre` → `cikti/kalibrasyon.json`.
- `manset`: 2024–2025 pazartesileri (105), her kol kalibrasyon ayarıyla, yollar 0–4.
- `tum157`: 157 pazartesi, aynı ayarlarla, yollar 0–4 (raporda ikincil satır).
- `egri`: K5, kalibrasyon ayarının güvenlik payı `IZGARA_GUVENLIK_DK`'nın her değeriyle, manşet,
  yollar 0–4 (spec §5.3; hiçbir nokta manşet seçmez).
- `tam`: optimuma uzaklık (Görev 7, R24: güvenlik payı 0) → `cikti/tam.json`.
- `olc`: kol koşmaz; önbellekteki planları ölçer, sahneyi, yazı 2–5'in olgularını (`hikaye.maliyet`,
  `hikaye.pencere`, `hikaye.birlestirme`, `hikaye.arac`) ve demoyu kurar → `cikti/kosu.json`.
  Önbellekte olmayan plan hata verir.

Herhangi bir ölçümde kapasite ya da sürücü ihlali çıkarsa ya da kalibre edilen bir kol kalibrasyonda
geçemezse koşu durur (çıkış 3; Ruling R33).

**Önbellek.** Plan gün başınadır: `cikti/planlar/<plan anahtarı>/{kol}_{ayar.kimlik}_{YYYYMMDD}.parquet`.
Plan anahtarı kol modüllerinin (`sabitler.KOL_MODULLERI`) ve `perakende_veri.lojistik.sabitler`'in kod
özeti ile katmanın `meta.json` sha256'sıdır; gün kümesinin planı günlük planların birleşimidir (kollar
günleri ayrı planlar; test sınar). Her plan yazılmadan önce `denetim.plan_denetle`'den geçer; dosya
geçici adla yazılıp yerine taşınır (yarım dosya kalmaz). Ölçüm `cikti/olcum/{sha}_y{yol}.json`: sha,
planın içeriği, gün kümesi, ölçüm kodunun özeti ve veri kimliğidir. Ölçülen her plan, aynı günlerde
aynı yolda Lumoda'nın (K0) ölçümüyle geç sayılır (`olcu.olc_gec`).

**Havuz.** Planlar `ProcessPoolExecutor` ile (yalnız süreç: `tam.tam_coz` çalışma dizinini değiştirir);
her işçi katmanın rota tablolarını bir kez alır. Günlük (`cikti/kosu.log`) blok başı/sonu, ilerleme,
süre ve tepe bellek yazar.
"""

from __future__ import annotations

import argparse
import ctypes
import dataclasses
import hashlib
import inspect
import json
import math
import os
import sys
import time
from collections.abc import Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
from perakende_veri.lojistik import gizli as _gizli
from perakende_veri.lojistik import olc as _olc
from perakende_veri.lojistik import rota as _rota
from perakende_veri.lojistik import sabitler as _lsabitler
from perakende_veri.lojistik.olc import LojistikVeri, rota_olc
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI
from perakende_veri.lojistik.tablolar import KATMAN_SURUMU

from . import denetim, girdi, hikaye, kalibrasyon, kollar, olcu, tam
from . import sabitler as s
from .ayar import Ayar

KOK = Path(__file__).resolve().parents[1]
CIKTI = KOK / "cikti"
ISCI = 10
BLOKLAR = ("kalibre", "manset", "tum157", "egri", "tam", "olc")
# Koşucunun okuduğu katman tabloları: rota ölçüm çekirdeği, Lumoda'nın planı ve yayımlanan
# gerçekleşenleri (korunum). Öbür tablolar (toplama, iade; ~3,5 GB) okunmaz.
OKUNAN = (*s.ROTA_TABLOLARI, "lumoda_rota", "lumoda_rota_durak", "lumoda_rota_maliyet")


class Durdur(RuntimeError):
    """Ruling R33: ihlal ya da kalibrasyonda geçemeyen kol; koşu durur, karar kontrolcünün."""


# ---------------------------------------------------------------------------
# Kimlikler
# ---------------------------------------------------------------------------


def _sha(*parcalar: str | bytes) -> str:
    h = hashlib.sha256()
    for p in parcalar:
        h.update(p if isinstance(p, bytes) else p.encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def _kaynak(modul) -> bytes:
    return Path(inspect.getsourcefile(modul)).read_bytes().replace(b"\r\n", b"\n")


def kol_kod_ozeti() -> str:
    """Kol modüllerinin ve yayımlanan kural sabitlerinin kaynak özeti (plan anahtarına girer)."""
    import importlib
    moduller = [importlib.import_module(f"rota_opt.{m}") for m in sorted(s.KOL_MODULLERI)]
    return _sha(*(_kaynak(m) for m in [*moduller, _lsabitler]))


def olcum_kod_ozeti() -> str:
    """Ölçümün kaynak özeti: `olcu`, katmanın ölçüm motoru ve `olcum_ozeti` (ölçüm anahtarına girer)."""
    return _sha(*(_kaynak(m) for m in (olcu, _olc, _rota, _gizli, _lsabitler)), inspect.getsource(olcum_ozeti))


def kal_kod_ozeti() -> str:
    """Kalibrasyonun seçim kuralının (`kalibrasyon.py`) kaynak özeti: kalibrasyon.json'a ve koşunun
    anahtarlarına girer, plan anahtarına girmez (planlar seçim kuralına bağlı değil)."""
    return _sha(_kaynak(kalibrasyon))


def tam_kod_ozeti() -> str:
    """tam.json'u kuran kodun özeti: `tam` (örnek kuralı, model) ve `blok_tam` (havuz ve R29 süzgecinin
    sayımları); tam.json'a girer, `olc` sınar."""
    return _sha(_kaynak(tam), inspect.getsource(blok_tam))


def kosu_kod_ozeti() -> str:
    """`kosu.json`'u yazan kodun özeti: koşucu ve hikâye (rapor tazeliği sınar)."""
    return _sha(*(_kaynak(m) for m in (sys.modules[__name__], hikaye)))


def meta_sha(dizin: Path = CIKTI_DIZINI) -> str:
    return hashlib.sha256((Path(dizin) / "meta.json").read_bytes()).hexdigest()


def anahtarlar(veri_kimligi: str | None = None) -> dict:
    """Koşunun tazelik anahtarları (rapor bugünkü değerleriyle karşılaştırır)."""
    v = veri_kimligi if veri_kimligi is not None else meta_sha()
    return {"kol_kod": kol_kod_ozeti(), "olcum_kod": olcum_kod_ozeti(), "kosu_kod": kosu_kod_ozeti(),
            "kal_kod": kal_kod_ozeti(), "veri": v}


def gun_kimligi(gun) -> str:
    return f"{pd.Timestamp(gun):%Y%m%d}"


def _gunler(gunler) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(sorted(set(pd.DatetimeIndex(pd.to_datetime(list(gunler))).normalize())), name="tarih")


def rota_verisi(dizin: Path = CIKTI_DIZINI) -> LojistikVeri:
    """Yayımlanan katmanın `OKUNAN` tabloları, `LojistikVeri.oku` gibi (meta, sürüm, tohum)."""
    dizin = Path(dizin)
    m = json.loads((dizin / "meta.json").read_text(encoding="utf-8"))
    if m.get("katman_surumu") != KATMAN_SURUMU:
        raise ValueError(f"katman sürümü {m.get('katman_surumu')}, beklenen {KATMAN_SURUMU}")
    return LojistikVeri({ad: pd.read_parquet(dizin / "parquet" / f"{ad}.parquet") for ad in OKUNAN},
                        tohum=int(m["tohum"]))


def gun_kumeleri(veri) -> dict[str, pd.DatetimeIndex]:
    pz = girdi.pazartesiler(veri)
    kal, man = girdi.gun_bol(pz)
    return {"kal": kal, "manset": man, "tum": pz}


# ---------------------------------------------------------------------------
# Bellek ve günlük
# ---------------------------------------------------------------------------


class _Bellek(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


def tepe_bellek_mb() -> float:
    """Sürecin tepe çalışma kümesi (MB); Windows dışında `ru_maxrss`."""
    if os.name != "nt":
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    k32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Bellek), ctypes.c_ulong]
    b = _Bellek()
    b.cb = ctypes.sizeof(_Bellek)
    if not psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(b), b.cb):
        return float("nan")
    return b.PeakWorkingSetSize / 2**20


class Gunluk:
    """Zaman damgalı satırlar; dosya verilirse ona da (satır satır, hemen)."""

    def __init__(self, dosya: Path | None = None):
        self.dosya = Path(dosya) if dosya else None
        if self.dosya:
            self.dosya.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, metin: str) -> None:
        satir = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {metin}"
        print(satir, flush=True)
        if self.dosya:
            with open(self.dosya, "a", encoding="utf-8") as f:
                f.write(satir + "\n")


def _sessiz(_: str) -> None:
    pass


# ---------------------------------------------------------------------------
# Plan işi (işçi süreçte de koşar)
# ---------------------------------------------------------------------------

_ISCI_VERISI: LojistikVeri | None = None


def _isci_baslat(veri: LojistikVeri) -> None:
    global _ISCI_VERISI
    _ISCI_VERISI = veri


def _yaz_atomik_parquet(df: pd.DataFrame, yol: Path) -> None:
    gecici = yol.with_name(f".{yol.name}.{os.getpid()}.tmp")
    df.to_parquet(gecici, index=False)
    os.replace(gecici, yol)


def _yaz_atomik_json(veri: dict, yol: Path) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(f".{yol.name}.{os.getpid()}.tmp")
    gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=1, default=_json_varsayilan), encoding="utf-8")
    os.replace(gecici, yol)


def _json_varsayilan(x):
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return float(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, (pd.Timestamp,)):
        return str(x.date()) if x == x.normalize() else str(x)
    raise TypeError(f"JSON'a yazılamaz: {type(x)}")


def plan_kur(kol: kollar.Kol, ayar: Ayar, gun, veri) -> pd.DataFrame:
    """Kolun tek günlük planı, denetlenmiş (geçersizse `denetim.GecersizPlan`)."""
    g = girdi.kol_girdisi(veri, [gun])
    p = kol.planla(g, ayar)
    denetim.plan_denetle(p, g)
    return p.reset_index(drop=True)


def _plan_isi(kol: kollar.Kol, ayar: Ayar, gun, yol: str) -> tuple[float, float]:
    bas = time.perf_counter()
    _yaz_atomik_parquet(plan_kur(kol, ayar, gun, _ISCI_VERISI), Path(yol))
    return time.perf_counter() - bas, tepe_bellek_mb()


# ---------------------------------------------------------------------------
# Ölçüm özeti
# ---------------------------------------------------------------------------


def olcum_ozeti(o, veri, gun_sayisi: int) -> dict:
    """Ölçümün raporladığı her şey: katmanın `ozet`'i (`gec`, `gec_rotali`, `itilen` dahil), sefer
    başına durak, TL kalemleri (sefer bedeli, kiralık primi, km, sürücü saati), bağlayıcı boyut
    (seferin en dolu boyutu; sayılar ve toplam yük ÷ toplam kapasite) ve gün sayısı."""
    a = veri.tablolar["arac_tipi"].set_index("arac_tipi")
    sf = o.sefer
    tip = sf.arac_tipi
    sefer_tl = tip.map(a.sefer_tl).to_numpy(float)
    kiralik = sf.kiralik.to_numpy(bool)
    kap = {"palet": tip.map(a.palet).to_numpy(float), "hacim": tip.map(a.hacim_m3).to_numpy(float) * 1000,
           "agirlik": tip.map(a.agirlik_kg).to_numpy(float)}
    yuk = {"palet": sf.palet.to_numpy(float), "hacim": sf.hacim_dm3.to_numpy(float),
           "agirlik": sf.agirlik_kg.to_numpy(float)}
    d = {k: (float(v) if isinstance(v, (float, np.floating)) else int(v)) for k, v in o.ozet.items()}
    d.update(
        gun=int(gun_sayisi),
        durak_satiri=int(len(o.durak)),
        rota_2_durak=int((sf.durak >= 2).sum()),
        rota_3_durak=int((sf.durak >= 3).sum()),
        tl_sefer_bedeli=float((sefer_tl * np.where(kiralik, _lsabitler.KIRALIK_PRIM, 1.0)).sum()),
        tl_kiralik_primi=float((sefer_tl * (_lsabitler.KIRALIK_PRIM - 1.0) * kiralik).sum()),
        tl_km=float((sf.km.to_numpy(float) * tip.map(a.km_tl).to_numpy(float)).sum()),
        tl_surucu=float((sf.sure_dk.to_numpy(float) / 60 * tip.map(a.surucu_saat_tl).to_numpy(float)).sum()),
    )
    if len(sf):
        oran = pd.DataFrame({b: yuk[b] / kap[b] for b in kap})
        bag = oran.idxmax(axis=1).value_counts()
        for b in kap:
            d[f"baglayici_{b}"] = int(bag.get(b, 0))
            d[f"doluluk_{b}"] = float(yuk[b].sum() / kap[b].sum())
    else:
        for b in kap:
            d[f"baglayici_{b}"] = 0
            d[f"doluluk_{b}"] = float("nan")
    return d


# ---------------------------------------------------------------------------
# Koşucu
# ---------------------------------------------------------------------------


class OnbellekKol:
    """Bir kolu koşucunun önbelleğinden planlayan `Kol` (kalibrasyon bunu görür): `planla(g, ayar)`
    `g.gunler`'in önbellekteki (yoksa kurulan, denetlenen) planıdır."""

    def __init__(self, kol: kollar.Kol, kosucu: Kosucu):
        self.kol, self.kosucu = kol, kosucu
        self.ad, self.kalibre_edilir = kol.ad, kol.kalibre_edilir

    def izgara(self) -> list[Ayar]:
        return self.kol.izgara()

    def planla(self, g, ayar: Ayar) -> pd.DataFrame:
        return self.kosucu.plan(self.kol, ayar, g.gunler)


class Kosucu:
    """Plan ve ölçüm önbelleği (modül belgesi). `veri_kimligi` verilmezse yayımlanan katmanın
    `meta.json` sha256'sı; `isci` ≤ 1 havuzsuz koşar."""

    def __init__(self, veri, dizin: Path = CIKTI, veri_kimligi: str | None = None, isci: int = ISCI,
                 gunluk=None):
        self.veri = veri
        self.dizin = Path(dizin)
        self.veri_kimligi = veri_kimligi if veri_kimligi is not None else meta_sha()
        self.isci = isci
        self.gunluk = gunluk or _sessiz
        self.plan_anahtari = _sha(kol_kod_ozeti(), self.veri_kimligi)[:16]
        # Lumoda'nın başvuru planı (`k0_lumoda`, `kol_girdisi`) kol kodundan kurulur: o da anahtarda
        self.olcum_anahtari = _sha(olcum_kod_ozeti(), kol_kod_ozeti(), self.veri_kimligi)[:16]
        self._lumoda: dict = {}
        self._planlar: dict = {}
        self.tepe_mb = 0.0

    # --- planlar ---

    def plan_yolu(self, kol_adi: str, ayar: Ayar, gun) -> Path:
        return self.dizin / "planlar" / self.plan_anahtari / f"{kol_adi}_{ayar.kimlik}_{gun_kimligi(gun)}.parquet"

    def hazirla(self, isler: Iterable[tuple[kollar.Kol, Ayar, pd.Timestamp]], blok: str = "") -> int:
        """Önbellekte olmayan (kol, ayar, gün) planlarını kurar (havuzla); kurulan iş sayısı."""
        eksik, gorulen = [], set()
        for kol, ayar, gun in isler:
            y = self.plan_yolu(kol.ad, ayar, gun)
            if y not in gorulen and not y.exists():
                gorulen.add(y)
                eksik.append((kol, ayar, pd.Timestamp(gun), y))
        if not eksik:
            return 0
        eksik[0][3].parent.mkdir(parents=True, exist_ok=True)
        # uzun işler önce (K5, büyük pay): havuzun sonu boş beklemesin
        sira = {k: i for i, k in enumerate(s.KOL_SIRASI)}
        eksik.sort(key=lambda x: (-sira.get(x[0].ad, -1), -x[1].guvenlik_dk, x[2]))
        bas, n, toplam_sn = time.time(), len(eksik), 0.0
        self.gunluk(f"[{blok}] plan: {n} iş ({self.isci} işçi)")
        if self.isci <= 1:
            _isci_baslat(self.veri)
            for i, (kol, ayar, gun, y) in enumerate(eksik, 1):
                sn, mb = _plan_isi(kol, ayar, gun, str(y))
                toplam_sn += sn
                self.tepe_mb = max(self.tepe_mb, mb)
            self.gunluk(f"[{blok}] plan bitti: {n} iş, {toplam_sn:.0f} sn CPU, {time.time() - bas:.0f} sn")
            return n
        son_yazim = time.time()
        with ProcessPoolExecutor(max_workers=self.isci, initializer=_isci_baslat, initargs=(self.veri,)) as h:
            isler_ = {h.submit(_plan_isi, kol, ayar, gun, str(y)): (kol.ad, ayar.guvenlik_dk, gun)
                      for kol, ayar, gun, y in eksik}
            for i, f in enumerate(as_completed(isler_), 1):
                sn, mb = f.result()
                toplam_sn += sn
                self.tepe_mb = max(self.tepe_mb, mb)
                if time.time() - son_yazim > 120 or i == n:
                    son_yazim = time.time()
                    gecen = time.time() - bas
                    kalan = gecen / i * (n - i)
                    ad, gd, gun = isler_[f]
                    self.gunluk(f"[{blok}] {i}/{n} plan ({ad} g={gd} {gun:%Y-%m-%d} {sn:.0f} sn); geçen "
                                f"{gecen / 60:.1f} dk, kalan ~{kalan / 60:.0f} dk; CPU {toplam_sn / 3600:.2f} sa; "
                                f"işçi tepe bellek {self.tepe_mb:.0f} MB")
        self.gunluk(f"[{blok}] plan bitti: {n} iş, {toplam_sn / 3600:.2f} sa CPU, {(time.time() - bas) / 60:.1f} dk")
        return n

    def plan(self, kol: kollar.Kol, ayar: Ayar, gunler, kur: bool = True) -> pd.DataFrame:
        """`gunler`'in planı: günlük planların birleşimi, (tarih, rota_no, sira, teslimat_id) sırasıyla.
        Eksik gün `kur` ise kurulur, değilse `FileNotFoundError`."""
        g = _gunler(gunler)
        anahtar = (kol.ad, ayar.kimlik, tuple(g))
        if anahtar in self._planlar:
            return self._planlar[anahtar].copy()
        if kur:
            self.hazirla([(kol, ayar, d) for d in g])
        yollar = [self.plan_yolu(kol.ad, ayar, d) for d in g]
        eksik = [y.name for y in yollar if not y.exists()]
        if eksik:
            raise FileNotFoundError(f"önbellekte olmayan plan ({len(eksik)}): {eksik[:3]}")
        p = pd.concat([pd.read_parquet(y) for y in yollar], ignore_index=True)
        p = p.sort_values(list(kollar.PLAN_SIRASI), kind="stable").reset_index(drop=True)
        self._planlar[anahtar] = p
        return p.copy()

    # --- ölçümler ---

    def lumoda_olcumu(self, gunler, yol: int):
        """Lumoda'nın (K0) `gunler`'deki planının `yol`'daki ölçümü (bellekte)."""
        g = _gunler(gunler)
        anahtar = (tuple(g), int(yol))
        if anahtar not in self._lumoda:
            p = kollar.k0_lumoda(girdi.kol_girdisi(self.veri, g))
            self._lumoda[anahtar] = rota_olc(p, self.veri, int(yol))
        return self._lumoda[anahtar]

    def olc(self, kol: kollar.Kol, ayar: Ayar, gunler, yol: int, kur: bool = True) -> dict:
        """Planın `yol`'daki ölçümü (`olcum_ozeti`), önbellekli. Lumoda'nın ölçümü planın bütün
        günlerini kapsar: plan `gunler` dışı gün taşırsa `ValueError`."""
        g = _gunler(gunler)
        p = self.plan(kol, ayar, g, kur=kur)
        disi = set(pd.to_datetime(p.tarih).dt.normalize()) - set(g)
        if disi:
            raise ValueError(f"plan ölçülen günler dışında gün taşıyor: {sorted(disi)[:3]}")
        sha = _sha(self.olcum_anahtari, ",".join(map(gun_kimligi, g)),
                   p.to_csv(index=False, float_format="%.17g"))[:20]
        y = self.dizin / "olcum" / f"{sha}_y{int(yol)}.json"
        if y.exists():
            return json.loads(y.read_text(encoding="utf-8"))
        o = olcu.olc_gec(p, self.veri, int(yol), self.lumoda_olcumu(g, yol))
        d = olcum_ozeti(o, self.veri, int(pd.to_datetime(p.tarih).dt.normalize().nunique()))
        _yaz_atomik_json(d, y)
        return d

    def yollarda(self, kol: kollar.Kol, ayar: Ayar, gunler, yollar: Sequence[int] = s.YOLLAR,
                 kur: bool = True) -> dict[int, dict]:
        return {int(y): self.olc(kol, ayar, gunler, y, kur=kur) for y in yollar}


# ---------------------------------------------------------------------------
# Kalibrasyon ortamı
# ---------------------------------------------------------------------------


def kalibrasyon_ortami(veri, kal_gunleri) -> kalibrasyon.KalibrasyonOrtami:
    """Kalibrasyon ortamı: girdi yalnız `kal_gunleri`; ölçücü yol 0'a bağlı, plan `kal_gunleri` dışı
    tarih taşırsa `ValueError`; `lumoda_gec0` K0'ın aynı ölçücüyle geç sayısı. `kal_gunleri` 2023
    pazartesileri değilse `ValueError`."""
    g = _gunler(kal_gunleri)
    kal, man = girdi.gun_bol(g)  # pazartesi dışı ya da kapsam dışı yıl: ValueError
    if len(man) or not len(kal):
        raise ValueError(f"kalibrasyon günleri yalnız {s.KAL_YILI} pazartesileridir; verilen: "
                         f"{[str(d.date()) for d in man[:3]] or 'boş'}")
    kg = girdi.kol_girdisi(veri, kal)
    lumoda = rota_olc(kollar.k0_lumoda(kg), veri, 0)
    izinli = set(kal)

    def olc0(plan: pd.DataFrame):
        disi = sorted(set(pd.to_datetime(plan.tarih).dt.normalize()) - izinli)
        if disi:
            raise ValueError(f"kalibrasyon ölçücüsü yalnız kalibrasyon günlerini ölçer: {[str(d.date()) for d in disi[:3]]}")
        return olcu.olc_gec(plan, veri, 0, lumoda)

    return kalibrasyon.KalibrasyonOrtami(girdi=kg, olc0=olc0, lumoda_gec0=olcu.gec_sayisi(lumoda, lumoda))


# ---------------------------------------------------------------------------
# Bloklar
# ---------------------------------------------------------------------------


def _ayar_json(a: Ayar) -> dict:
    return {**dataclasses.asdict(a), "kimlik": a.kimlik}


def _ayar(d: dict) -> Ayar:
    return Ayar(**{f.name: d[f.name] for f in dataclasses.fields(Ayar)})


def _ihlalli(adi: str, olcumler: dict) -> list[str]:
    return [f"{adi} yol {y}: kapasite {o['kapasite_ihlali']}, sürücü {o['surucu_ihlali']}"
            for y, o in olcumler.items() if o["kapasite_ihlali"] or o["surucu_ihlali"]]


def blok_kalibre(k: Kosucu, gunler: dict) -> dict:
    kal = gunler["kal"]
    k.hazirla([(kol, a, d) for kol in kollar.KOLLAR.values() for a in kol.izgara() for d in kal], "kalibre")
    ortam = kalibrasyon_ortami(k.veri, kal)
    sonuc, dur = {}, []
    for ad, kol in kollar.KOLLAR.items():
        r = kalibrasyon.kalibre(OnbellekKol(kol, k), ortam)
        sonuc[ad] = {"kalibre_edilir": kol.kalibre_edilir, "ayar": _ayar_json(r.ayar), "gecti": r.gecti,
                     "tablo": r.tablo.to_dict("records")}
        ihlal = r.tablo[(r.tablo.kapasite_ihlali > 0) | (r.tablo.surucu_ihlali > 0)]
        dur += [f"{ad} g={x.guvenlik_dk}: kapasite {x.kapasite_ihlali}, sürücü {x.surucu_ihlali}"
                for x in ihlal.itertuples()]
        if kol.kalibre_edilir and not r.gecti:
            en = r.tablo.loc[r.tablo.gec.idxmin()]
            dur.append(f"{ad} kalibrasyonda geçemedi: en az geç {en.gec} (g={en.guvenlik_dk}), Lumoda {ortam.lumoda_gec0}")
        k.gunluk(f"[kalibre] {ad}: g={r.ayar.guvenlik_dk}, geçti={r.gecti}, "
                 f"geç {int(r.tablo.loc[r.tablo.kimlik == r.ayar.kimlik, 'gec'].iloc[0])} / Lumoda {ortam.lumoda_gec0}")
    _yaz_atomik_json({"anahtar": k.plan_anahtari, "kal_kod": kal_kod_ozeti(), "olcum_kod": olcum_kod_ozeti(),
                      "gunler": [gun_kimligi(d) for d in kal],
                      "lumoda_gec0": int(ortam.lumoda_gec0), "kollar": sonuc}, k.dizin / "kalibrasyon.json")
    if dur:
        raise Durdur("kalibrasyon: " + "; ".join(dur))
    return sonuc


def kal_json(k: Kosucu) -> dict:
    """Taze kalibrasyon.json: plan anahtarı, seçim kuralının kodu ve ölçüm kodu bugünküyle aynı (g seçimi
    ölçüme dayanır; ölçüm kodu değişince `kalibre` yeniden koşulur, planlar önbellekten)."""
    y = k.dizin / "kalibrasyon.json"
    if not y.exists():
        raise FileNotFoundError(f"{y} yok: önce `kalibre` bloğu")
    d = json.loads(y.read_text(encoding="utf-8"))
    if d["anahtar"] != k.plan_anahtari:
        raise ValueError(f"{y} başka kodla ya da veriyle yazılmış (anahtar {d['anahtar']} ≠ {k.plan_anahtari})")
    if d.get("kal_kod") != kal_kod_ozeti():
        raise ValueError(f"{y} başka bir kalibrasyon kuralıyla yazılmış (kalibrasyon.py değişti): `kalibre` yeniden")
    if d.get("olcum_kod") != olcum_kod_ozeti():
        raise ValueError(f"{y} başka bir ölçüm koduyla yazılmış (ölçüm değişti): `kalibre` yeniden")
    return d


def kalibrasyon_ayarlari(k: Kosucu) -> dict[str, Ayar]:
    return {ad: _ayar(x["ayar"]) for ad, x in kal_json(k)["kollar"].items()}


def egri_ayarlari(k5: Ayar) -> list[Ayar]:
    """Eğrinin noktaları: K5'in kalibrasyon ayarı, güvenlik payı ızgaranın her değeriyle."""
    return [dataclasses.replace(k5, guvenlik_dk=x) for x in s.IZGARA_GUVENLIK_DK]


def _olc_kollar(k: Kosucu, blok: str, ayarlar: dict[str, Ayar], gun: pd.DatetimeIndex, kur: bool = True) -> dict:
    k.hazirla([(kollar.KOLLAR[ad], a, d) for ad, a in ayarlar.items() for d in gun], blok)
    sonuc, dur = {}, []
    for ad, a in ayarlar.items():
        o = k.yollarda(kollar.KOLLAR[ad], a, gun, kur=kur)
        sonuc[ad] = o
        dur += _ihlalli(f"{ad} g={a.guvenlik_dk}", o)
    k.gunluk(f"[{blok}] ölçüldü: {len(ayarlar)} plan × {len(s.YOLLAR)} yol")
    if dur:
        raise Durdur(f"{blok}: " + "; ".join(dur))
    return sonuc


def blok_manset(k: Kosucu, gunler: dict, kur: bool = True) -> dict:
    return _olc_kollar(k, "manset", kalibrasyon_ayarlari(k), gunler["manset"], kur)


def blok_tum157(k: Kosucu, gunler: dict, kur: bool = True) -> dict:
    return _olc_kollar(k, "tum157", kalibrasyon_ayarlari(k), gunler["tum"], kur)


def blok_egri(k: Kosucu, gunler: dict, kur: bool = True) -> dict:
    k5 = kollar.KOLLAR["K5"]
    noktalar = egri_ayarlari(kalibrasyon_ayarlari(k)["K5"])
    k.hazirla([(k5, a, d) for a in noktalar for d in gunler["manset"]], "egri")
    sonuc, dur = {}, []
    for a in noktalar:
        o = k.yollarda(k5, a, gunler["manset"], kur=kur)
        sonuc[str(a.guvenlik_dk)] = o
        dur += _ihlalli(f"K5 g={a.guvenlik_dk}", o)
    k.gunluk(f"[egri] ölçüldü: {len(noktalar)} nokta × {len(s.YOLLAR)} yol")
    if dur:
        raise Durdur("egri: " + "; ".join(dur))
    return sonuc


def blok_tam(k: Kosucu, gunler: dict) -> dict:
    """Optimuma uzaklık (R24, R26, R29): K5'in `Ayar()` planı (güvenlik payı 0; eğrinin ilk noktası)
    önbellekten; uyan bütün kümeler (havuz) ve seçilen örnekler; `tam.uzaklik` → `cikti/tam.json`."""
    a0 = Ayar()
    k5 = kollar.KOLLAR["K5"]
    man = gunler["manset"]
    k.hazirla([(k5, a0, d) for d in man], "tam")
    k5_plani = k.plan(k5, a0, man)
    bas = time.time()
    havuz = tam.ornekler(k.veri, man, k5_plani=k5_plani, sayi=10**9)
    secilen = tam.ornekler(k.veri, man, k5_plani=k5_plani)
    # kurulabilirlik süzgecinden önceki kümeler (R29): kendi araçla giden teslimatların (gün, bölge) kümeleri
    g = girdi.kol_girdisi(k.veri, man)
    bolge = tam._bolge(g)
    kendi = k5_plani[k5_plani.arac_tipi != s.PARSIYEL].drop_duplicates("teslimat_id")
    kume = kendi.assign(bolge=kendi.teslimat_id.map(bolge), tarih=pd.to_datetime(kendi.tarih).dt.normalize())
    boy = kume.groupby(["tarih", "bolge"]).teslimat_id.nunique()
    aralik = boy[(boy >= s.PULP_EN_AZ_TESLIMAT) & (boy <= s.PULP_EN_COK_TESLIMAT)]
    k.gunluk(f"[tam] örnekler: {len(boy)} küme, {len(aralik)} aralıkta, {len(havuz)} kurulabilir, "
             f"{len(secilen)} seçildi ({time.time() - bas:.0f} sn)")
    bas = time.time()
    u = tam.uzaklik(k.veri, secilen, a0)
    k.gunluk(f"[tam] uzaklık: {len(u)} örnek, {u.optimal.sum()} optimal ({time.time() - bas:.0f} sn)")
    d = {"anahtar": k.plan_anahtari, "tam_kod": tam_kod_ozeti(), "guvenlik_dk": int(u.attrs["guvenlik_dk"]),
         "kume": int(len(boy)), "aralikta": int(len(aralik)),
         "aralikta_bolge": {str(b): int(n) for b, n in aralik.groupby(level="bolge").size().items()},
         "kurulabilir": int(len(havuz)), "secilen": int(len(secilen)),
         "satirlar": u.to_dict("records")}
    _yaz_atomik_json(d, k.dizin / "tam.json")
    return d


def _json_oku(y: Path, anahtar: str) -> dict:
    if not y.exists():
        raise FileNotFoundError(f"{y} yok")
    d = json.loads(y.read_text(encoding="utf-8"))
    if d.get("anahtar") != anahtar:
        raise ValueError(f"{y} başka kodla ya da veriyle yazılmış")
    return d


def tam_json(k: Kosucu) -> dict:
    """Taze tam.json: plan anahtarı ve onu kuran kod (`tam_kod_ozeti`) bugünküyle aynı."""
    d = _json_oku(k.dizin / "tam.json", k.plan_anahtari)
    if d.get("tam_kod") != tam_kod_ozeti():
        raise ValueError(f"{k.dizin / 'tam.json'} başka bir tam/blok_tam koduyla yazılmış: `tam` yeniden")
    return d


def _gunluk_tl(o) -> pd.Series:
    return o.sefer.groupby("tarih").tl.sum().add(o.parsiyel.groupby("tarih").tl.sum(), fill_value=0.0)


# Demonun kolları (R36): Lumoda, manşet kolu K2 ve K5 (az ve dolu sefer, yanında geç sayısı).
DEMO_KOLLARI = ("K0", "K2", "K5")


def demo(k: Kosucu, gunler: dict, ayarlar: dict[str, Ayar]) -> dict:
    """Demo pazartesisi (`DEMO_PAZARTESI`, yol 0): gerekçe (Lumoda'nın yol 0 günlük TL'sinin manşet
    medyanı mı), `DEMO_KOLLARI`'nın seferleri ve parsiyel mağazaları; harita için depo ve bütün mağazaların
    konumu (`dugum`, [boylam, enlem])."""
    man = gunler["manset"]
    gun = pd.Timestamp(s.DEMO_PAZARTESI)
    tl = _gunluk_tl(k.lumoda_olcumu(man, 0)).reindex(man, fill_value=0.0)
    sirali = tl.sort_values(kind="stable")
    dugum = k.veri.tablolar["dugum"].set_index("dugum_id")
    magaza = dugum[dugum.tip == "magaza"]
    d = {"gun": gun_kimligi(gun), "gun_sayisi": int(len(man)), "sira": int(list(sirali.index).index(gun)) + 1,
         "medyan_sira": int((len(man) + 1) // 2), "gun_tl": float(tl[gun]), "medyan_tl": float(tl.median()),
         "konum": {"depo": [float(dugum.boylam[s.DEPO]), float(dugum.enlem[s.DEPO])],
                   "magazalar": {m: [float(magaza.boylam[m]), float(magaza.enlem[m])] for m in sorted(magaza.index)}},
         "kollar": {}}
    hedef = k.veri.tablolar["teslimat"].set_index("teslimat_id").hedef
    for ad in DEMO_KOLLARI:
        kol = kollar.KOLLAR[ad]
        p = k.plan(kol, ayarlar[ad], [gun], kur=False)
        o = olcu.olc_gec(p, k.veri, 0, k.lumoda_olcumu([gun], 0))
        a = k.veri.tablolar["arac_tipi"].set_index("arac_tipi")
        seferler = []
        for (t, r), x in o.durak.groupby(["tarih", "rota_no"], sort=True):
            sf = o.sefer[(o.sefer.tarih == t) & (o.sefer.rota_no == r)].iloc[0]
            mag = [hedef[i] for i in x.sort_values("sira").teslimat_id]
            seferler.append({"rota_no": int(r), "arac_tipi": sf.arac_tipi, "kiralik": bool(sf.kiralik),
                             "magazalar": mag, "sehirler": [dugum.sehir[m] for m in mag],
                             "km": float(sf.km), "tl": float(sf.tl),
                             "hacim_dolulugu": float(sf.hacim_dm3 / (a.hacim_m3[sf.arac_tipi] * 1000)),
                             "gec": int((x.pencere_ihlali | x.gun_kaymasi).sum())})
        d["kollar"][ad] = {"ayar": _ayar_json(ayarlar[ad]), "ozet": olcum_ozeti(o, k.veri, 1), "seferler": seferler,
                           "parsiyel_sehir": {str(c): int(n) for c, n in o.parsiyel.hedef.map(dugum.sehir)
                                              .value_counts().sort_index().items()},
                           "parsiyel_magazalar": sorted(set(map(str, o.parsiyel.hedef)))}
    return d


def korunum(k: Kosucu, gunler: dict) -> dict:
    """K0'ın 157 pazartesideki yol 0 seferleri yayımlanan `lumoda_rota_maliyet`'in pazartesi satırlarıyla
    ortak sütunlarda birebir (R2); K0'ın geçi yayımlanan `lumoda_rota_durak`'ın zamansız teslimatları."""
    tum = gunler["tum"]
    o = k.lumoda_olcumu(tum, 0)
    m = k.veri.tablolar["lumoda_rota_maliyet"]
    m = m[pd.to_datetime(m.tarih).dt.normalize().isin(tum)].reset_index(drop=True)
    assert len(m), "korunum: yayımlanan tabloda koşunun günleri yok"
    ortak = [c for c in m.columns if c in o.sefer.columns]
    esit = len(ortak) == len(m.columns) and o.sefer[ortak].reset_index(drop=True).equals(m[ortak])
    durak = k.veri.tablolar["lumoda_rota_durak"]
    durak = durak[pd.to_datetime(durak.tarih).dt.normalize().isin(tum)]
    yay_gec = int((~durak.groupby("teslimat_id").zamaninda.all()).sum())
    return {"k0_yol0_yayimlanan": bool(esit), "k0_gec_yayimlanan": yay_gec,
            "k0_gec_olculen": int(olcu.gec_sayisi(o, o))}


def yillar(k: Kosucu, gunler: dict, ayarlar: dict[str, Ayar]) -> dict:
    """R35: yıl başına (gün kümesinin yılları) her kolun manşet ayarıyla 5 yoldaki ölçümü, önbellekteki
    planlardan. `tur`: yılın günleri kalibrasyon günleriyse "kal", manşet günleriyse "manset"."""
    kal, man = set(gunler["kal"]), set(gunler["manset"])
    tum = gunler["tum"]
    d = {}
    for yil in sorted(set(tum.year)):
        g = tum[tum.year == yil]
        tur = "kal" if set(g) <= kal else "manset" if set(g) <= man else None
        if tur is None:
            raise ValueError(f"{yil} hem kalibrasyon hem manşet günü taşıyor")
        d[str(yil)] = {"tur": tur, "gun": int(len(g)),
                       "kollar": {ad: {str(y): o for y, o in k.yollarda(kollar.KOLLAR[ad], a, g, kur=False).items()}
                                  for ad, a in ayarlar.items()}}
    k.gunluk(f"[yillar] ölçüldü: {len(d)} yıl × {len(ayarlar)} kol × {len(s.YOLLAR)} yol")
    return d


def blok_olc(k: Kosucu, gunler: dict) -> dict:
    """`kosu.json`: önbellekteki planların ölçümleri, kalibrasyon, eğri, tam, sahne, maliyet, K2–K4, demo, korunum."""
    kal = kal_json(k)
    tam_d = tam_json(k)
    ayarlar = {ad: _ayar(x["ayar"]) for ad, x in kal["kollar"].items()}
    manset = blok_manset(k, gunler, kur=False)
    tum157 = blok_tum157(k, gunler, kur=False)
    egri = blok_egri(k, gunler, kur=False)
    kal0 = {ad: k.olc(kollar.KOLLAR[ad], a, gunler["kal"], 0, kur=False) for ad, a in ayarlar.items()}
    kosu = {
        "anahtarlar": anahtarlar(k.veri_kimligi),
        "parametreler": {ad: getattr(s, ad) for ad in PARAMETRELER},
        "gunler": {ad: [gun_kimligi(d) for d in g] for ad, g in gunler.items()},
        "kalibrasyon": kal,
        "ayarlar": {ad: _ayar_json(a) for ad, a in ayarlar.items()},
        "kal_yol0": kal0,
        "manset": manset,
        "tum157": tum157,
        "egri": egri,
        "yillar": yillar(k, gunler, ayarlar),
        "tam": tam_d,
        "sahne": hikaye.sahne(k),
        "maliyet": hikaye.maliyet(k, gunler["manset"]),
        "k2": hikaye.pencere(k, gunler["manset"], ayarlar),
        "k3": hikaye.birlestirme(k, gunler["manset"], ayarlar),
        "k4": hikaye.arac(k, gunler["manset"], ayarlar),
        "demo": demo(k, gunler, ayarlar),
        "korunum": korunum(k, gunler),
        "plan_dosyasi": len(list((k.dizin / "planlar" / k.plan_anahtari).glob("*.parquet"))),
    }
    _yaz_atomik_json(kosu, k.dizin / "kosu.json")
    k.gunluk(f"[olc] {k.dizin / 'kosu.json'} yazıldı")
    return kosu


PARAMETRELER = ("IZGARA_GUVENLIK_DK", "IZGARA_SURUS_PAYI", "IZGARA_TASARRUF_LAMBDA", "GUVENLIK_DK", "SURUS_PAYI",
                "TAM_SAYIM_ESIGI", "TASARRUF_LAMBDA", "YEREL_TUR", "KALKIS_ADIM_DK", "PULP_EN_AZ_TESLIMAT",
                "PULP_EN_COK_TESLIMAT", "PULP_ORNEK_SAYISI", "PULP_TOHUM", "PULP_SURE_SN", "SAHNE_YAKIN_DK",
                "SAHNE_UZAK_SEHIR", "DEMO_PAZARTESI")

BLOK_FONKSIYONLARI = {"kalibre": blok_kalibre, "manset": blok_manset, "tum157": blok_tum157, "egri": blok_egri,
                      "tam": blok_tam, "olc": blok_olc}


def kos(k: Kosucu, bloklar: Sequence[str], gunler: dict) -> None:
    for b in bloklar:
        bas, tepe0 = time.time(), k.tepe_mb
        k.gunluk(f"[{b}] başladı")
        BLOK_FONKSIYONLARI[b](k, gunler)
        k.gunluk(f"[{b}] bitti: {(time.time() - bas) / 60:.1f} dk; işçi tepe bellek {k.tepe_mb:.0f} MB "
                 f"(önce {tepe0:.0f}); ana süreç tepe bellek {tepe_bellek_mb():.0f} MB")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m rota_opt.kosucu", description=__doc__.split("\n")[0])
    p.add_argument("bloklar", nargs="+", choices=BLOKLAR)
    p.add_argument("--isci", type=int, default=ISCI)
    p.add_argument("--dizin", type=Path, default=CIKTI)
    p.add_argument("--gunluk", type=Path, default=None, help="günlük dosyası (varsayılan <dizin>/kosu.log)")
    p.add_argument("--ilk", type=int, default=None, help="geliştirme: her gün kümesinin ilk N günü")
    a = p.parse_args(argv)
    gunluk = Gunluk(a.gunluk or a.dizin / "kosu.log")
    veri = rota_verisi()
    gunler = gun_kumeleri(veri)
    if a.ilk is not None:  # geliştirme: ilk N gün; manşete demo günü eklenir (olc onu ister)
        kal, man = gunler["kal"][:a.ilk], gunler["manset"][:a.ilk].union([pd.Timestamp(s.DEMO_PAZARTESI)])
        gunler = {"kal": kal, "manset": man, "tum": kal.union(man)}
    k = Kosucu(veri, dizin=a.dizin, isci=a.isci, gunluk=gunluk)
    gunluk(f"koşu: {' '.join(a.bloklar)}; plan anahtarı {k.plan_anahtari}; işçi {a.isci}; pid {os.getpid()}; "
           f"günler {', '.join(f'{ad} {len(g)}' for ad, g in gunler.items())}")
    try:
        kos(k, a.bloklar, gunler)
    except Durdur as e:
        gunluk(f"DUR (R33): {e}")
        return 3
    except Exception as e:  # günlüğe yaz, sonra yükselt
        gunluk(f"HATA: {type(e).__name__}: {e}")
        raise
    gunluk("koşu bitti")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

"""Koşucunun alt yapısı: JSON dosyaları, kod özeti, günlük, boş bellek, süreç havuzu. Hiçbir sayıyı belirlemez, bu yüzden
tazelik anahtarlarında değildir."""

from __future__ import annotations

import ast
import ctypes
import functools
import hashlib
import importlib
import inspect
import json
import math
import multiprocessing
import os
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

GB = 2**30

# ---------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------


def temiz(x):
    """JSON'a yazılabilir hal: numpy türleri Python'a, NaN ve sonsuz `None`'a, demetler listeye çevrilir."""
    if isinstance(x, Mapping):
        return {str(k): temiz(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [temiz(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    return None if isinstance(x, float) and not math.isfinite(x) else x


def yerine_koy(gecici: Path, hedef: Path) -> None:
    """`os.replace`; dosyayı o an başka bir program tutuyorsa biraz bekleyip yeniden dener."""
    for bekle in (0.1, 0.5, 2, 5, None):
        try:
            return os.replace(gecici, hedef)
        except PermissionError:
            if bekle is None:
                raise
            time.sleep(bekle)


def gecici_yol(hedef: Path) -> Path:
    hedef.parent.mkdir(parents=True, exist_ok=True)
    return hedef.with_name(f"{hedef.name}.{os.getpid()}.tmp")


def yaz_json(d: Mapping, hedef: Path) -> None:
    """Geçici adla yazıp yerine koyar: yarım dosya kalmaz."""
    gecici = gecici_yol(hedef)
    gecici.write_text(json.dumps(temiz(d), ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    yerine_koy(gecici, hedef)


def oku_json(yol: Path) -> dict:
    return json.loads(yol.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Kod özeti
# ---------------------------------------------------------------------------


def kaynak(modul) -> str:
    """Modülün kaynak metni."""
    return Path(inspect.getsourcefile(modul)).read_text(encoding="utf-8")


@functools.lru_cache(maxsize=None)
def _kod(metin: str) -> str:
    """Kodun ağacı; yorumlar ve belge dizgeleri yoktur, yazım düzeltmesi saatlik koşuları eskitmez."""
    agac = ast.parse(metin)
    for d in ast.walk(agac):
        if isinstance(d, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and ast.get_docstring(d, False) is not None:
            d.body = d.body[1:]
    return ast.dump(agac)


def ozet(*parcalar: str) -> str:
    return hashlib.sha256("\0".join(parcalar).encode()).hexdigest()[:12]


def kod_ozeti(paket: str, adlar: Sequence[str]) -> str:
    return ozet(*(_kod(kaynak(importlib.import_module(f"{paket}.{ad}"))) for ad in adlar))


# ---------------------------------------------------------------------------
# Günlük ve bellek
# ---------------------------------------------------------------------------


class Gunluk:
    def __init__(self, dosya: Path):
        self.dosya = dosya
        dosya.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, metin: str) -> None:
        satir = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {metin}"
        print(satir, flush=True)
        with open(self.dosya, "a", encoding="utf-8") as f:
            f.write(satir + "\n")


class _Durum(ctypes.Structure):
    _fields_ = [("boy", ctypes.c_ulong), ("yuk", ctypes.c_ulong),
                *((ad, ctypes.c_ulonglong) for ad in ("fiziksel", "bos_fiziksel", "sayfa", "bos_sayfa", "sanal", "bos_sanal", "ek"))]


class _Bellek(ctypes.Structure):
    _fields_ = [("boy", ctypes.c_ulong), ("sayfa_hatasi", ctypes.c_ulong),
                *((ad, ctypes.c_size_t) for ad in ("tepe", "simdi", "a", "b", "c", "d", "ayrilan", "ayrilan_tepe"))]


def bos_bellek_gb() -> float:
    """Kullanılabilir bellek: boş fiziksel bellek ile ayrılabilecek belleğin küçüğü."""
    if os.name != "nt":
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / GB
    d = _Durum()
    d.boy = ctypes.sizeof(d)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(d))
    return min(d.bos_fiziksel, d.bos_sayfa) / GB


def tepe_bellek_gb() -> float:
    """Sürecin tepe çalışma kümesi."""
    if os.name != "nt":
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20
    k32, psapi, b = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi"), _Bellek()
    b.boy, k32.GetCurrentProcess.restype = ctypes.sizeof(b), ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Bellek), ctypes.c_ulong]
    return b.tepe / GB if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(b), b.boy) else float("nan")


# ---------------------------------------------------------------------------
# Süreç havuzu
# ---------------------------------------------------------------------------


def _ana_ile_kapan() -> None:
    """İşçinin açılışı: ana süreç ölürse işçi de o an kapanır, bellek tutup beklemez."""
    def bekle():
        multiprocessing.parent_process().join()
        os._exit(1)
    threading.Thread(target=bekle, daemon=True).start()


def _isci(islev: Callable, *girdiler) -> tuple[float, float]:
    bas = time.perf_counter()
    islev(*girdiler)
    return time.perf_counter() - bas, tepe_bellek_gb()


def havuzda(blok: str, isler: Sequence[tuple[str, Callable, tuple]], isci: int, gunluk: Callable[[str], None]) -> None:
    """(ad, işlev, girdileri) işlerini sırayla dağıtır; sonuçlarını işler kendi dosyalarına yazar. `isci` 0 ise bu süreçte
    koşar (testler). Bir iş hata verirse süren işler öldürülür, hata yukarı çıkar. En çok dakikada bir günlüğe yazar."""
    bas, biten, tepe, son = time.time(), 0, 0.0, 0.0

    def bitti(ad: str, sonuc: tuple[float, float]) -> None:
        nonlocal biten, tepe, son
        biten, tepe = biten + 1, max(tepe, sonuc[1])
        if time.time() - son >= 60 or biten == len(isler):
            son, gecen = time.time(), (time.time() - bas) / 60
            gunluk(f"[{blok}] {biten}/{len(isler)} {ad}: {sonuc[0]:.0f} sn; geçen {gecen:.1f} dk, kalan "
                   f"~{gecen * (len(isler) / biten - 1):.0f} dk; işçi tepe bellek {tepe:.1f} GB")

    if isci < 1:
        for ad, islev, girdiler in isler:
            bitti(ad, _isci(islev, *girdiler))
        return
    h = ProcessPoolExecutor(max_workers=min(isci, len(isler)), initializer=_ana_ile_kapan)
    try:
        gelecek = {h.submit(_isci, islev, *girdiler): ad for ad, islev, girdiler in isler}
        for f in as_completed(gelecek):
            bitti(gelecek[f], f.result())
    except BaseException:
        for p in list((h._processes or {}).values()):  # yalnız bu havuzun işçileri
            p.terminate()
        h.shutdown(wait=False, cancel_futures=True)
        raise
    h.shutdown()

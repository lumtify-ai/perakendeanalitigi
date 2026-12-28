"""Kollar × yollar.

    python -m tedarikci_performans.oyun kos [--yol 0 --yol 1] [--kol toplam]
    python -m tedarikci_performans.oyun ata                  # yalnız atamalar (koşmaz), özet basar
"""

import argparse
import hashlib
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from perakende_veri.v4.plan import talep_tahmini

from tedarikci_performans import hakem, secim, veri
from tedarikci_performans import sabitler as sb
from tedarikci_performans import simulasyon as sim

CIKTI = Path(__file__).resolve().parents[1] / "cikti"

# kol → (atama kuralı, uzağa tekrar sipariş açık mı)
KOLLAR = {
    "lumoda": (None, True), "lumoda_rptsiz": (None, False),
    **{k: (k, True) for k in secim.KOLLAR}, "genis_rptsiz": ("genis", False),
    "toplam_rptsiz": ("toplam", False),     # ilk sonuçlar görüldükten sonra eklendi: önerinin iki adımı bir arada
    "kahin_fiyat": ("kahin_fiyat", True), "kahin_toplam": ("kahin_toplam", True),
}


@lru_cache(maxsize=1)
def bilgi() -> secim.Bilgi:
    return secim.ogren(veri.baglan())


@lru_cache(maxsize=1)
def girdi() -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Karar option'ları, tedarikçiden bağımsız birim değerleri, plan talepleri."""
    w = sim.lumoda_dunyasi()
    karar = sim.karar_optionlari(w)
    opt = w.optionlar[karar].reset_index(drop=True)
    urun = bilgi().fiyat.urun_duzeyi(opt.rename(columns={"alt_kategori": "alt", "fiyat_segmenti": "segment"}))
    return opt, urun, np.asarray(talep_tahmini(w.plan_ozeti, w.optionlar))[karar]


def _atama_yeri(kural: str) -> Path:
    h = hashlib.sha256(sim.kod_ozeti().encode())
    for m in ("sabitler", "veri", "karne", "secim", "hakem"):
        h.update((sim.PAKET / f"{m}.py").read_bytes().replace(b"\r\n", b"\n"))
    return CIKTI / "atamalar" / f"{kural}_{h.hexdigest()[:12]}.npy"


@lru_cache(maxsize=None)
def atama(kural: str | None) -> np.ndarray | None:
    """[O] tedarikçi indisi; karar dışı option'larda Lumoda'nınki. Bir kez hesaplanır, bütün yollarda aynıdır."""
    if kural is None:
        return None
    yer = _atama_yeri(kural)
    if yer.exists():
        return np.load(yer)
    w, b = sim.lumoda_dunyasi(), bilgi()
    karar = sim.karar_optionlari(w)
    opt, urun, talep = girdi()
    c = secim.kol_bedeli(kural, b, opt, hakem.gercek(w, opt) if kural.startswith("kahin") else None)
    a = w.tedarikci_idx.copy()
    a[karar] = secim.ata(c, urun * talep, talep, opt["sezon_kodu"].to_numpy(),
                         w.gizli_tedarikci["kapasite_sezon_adet"].to_numpy(), w.tedarikci_idx[karar])
    yer.parent.mkdir(parents=True, exist_ok=True)
    np.save(yer, a)
    return a


def kos(kol: str, yol: int) -> pd.DataFrame:
    kural, rpt = KOLLAR[kol]
    return sim.kos(kol, atama(kural), yol, uzaga_rpt=rpt)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("is_", choices=("kos", "ata"))
    p.add_argument("--yol", type=int, action="append")
    p.add_argument("--kol", action="append")
    a = p.parse_args()
    if a.is_ == "ata":
        w = sim.lumoda_dunyasi()
        k = sim.karar_optionlari(w)
        for kural in dict.fromkeys(x for x, _ in KOLLAR.values() if x):
            t = atama(kural)[k]
            d = pd.Series(w.tedarikciler["mense"].to_numpy()[t]).value_counts(normalize=True).round(2).to_dict()
            print(f"{kural:<14} değişen %{100 * (t != w.tedarikci_idx[k]).mean():.0f}  {d}")
        return
    for y in a.yol or sb.YOLLAR:
        for kol in a.kol or KOLLAR:
            kos(kol, y)


if __name__ == "__main__":
    main()

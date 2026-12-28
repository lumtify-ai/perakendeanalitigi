"""Vakanın simülasyon kapısı: bir tedarikçi atamasını v4 zincirinde koşar.

    w = dunya(atama, yol)          # atama: [O] tedarikçi satır indisi; None = Lumoda
    k = kos("toplam", atama, yol)  # option başına ciro, alım, hatalı, RPT (önbellekli)

Yalnız karar option'larının (`karar_optionlari`) tedarikçisi değişebilir. Kollar arasında üç şey sabit tutulur:

1. Teslim ve kalite şansı. Üreteç sapmaları bütün option'lar için tek akıştan sırayla çeker; bir option'ın menşei
   değişince ondan sonraki herkesin sapması yeniden çekilir. Burada her karar option'ının şansı (yol, option)'a bağlı
   bir tekdüze sayıdır, tedarikçinin dağılımı o sayıyı güne çevirir. Öteki option'lar Lumoda dünyasının sapmalarını taşır.
2. Liste fiyatı. Lumoda'nın kuralı alış × çarpandır; ucuz alış etiketi de düşürürdü. Etiket Lumoda dünyasındakidir.
3. Müşteri akışı (`talep_tohumu`).
"""

import dataclasses
import hashlib
import json
import os
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import perakende_veri.v4 as v4
from perakende_veri.v4 import sabitler as v4s
from perakende_veri.v4.dunya import RPT_SAPMA_SAYISI, dunya_kur
from perakende_veri.v4.magaza import Olcek
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.plan import en_buyuk_kalan
from perakende_veri.v4.politika import LumodaRPT, Politikalar
from perakende_veri.v4.takvim import gun_indisi
from scipy.stats import beta, binom

from tedarikci_performans import sabitler as sb

PAKET = Path(__file__).resolve().parent
KOSULAR = PAKET.parent / "cikti" / "kosular"
OLCEKLER = {"tam": Olcek.TAM, "kucuk": Olcek.KUCUK}


def talep_tohumu(yol: int) -> int | None:
    return None if yol == 0 else sb.TALEP_TOHUM_TABANI + yol


def karar_gunu() -> int:
    return gun_indisi(pd.Timestamp(sb.KARAR_TARIHI))


@lru_cache(maxsize=1)
def lumoda_dunyasi(olcek: str = "tam"):
    return dunya_kur(OLCEKLER[olcek])


def karar_optionlari(w) -> np.ndarray:
    """[O] bool: en uzun ilk sipariş süresiyle bile siparişi karar gününden sonra verilecek sezonluk option'lar."""
    o = w.optionlar
    en_uzun = int(w.tedarikciler["ilk_siparis_hafta"].max())
    siparis = o["lansman_gun"].to_numpy() - v4s.PLANLANAN_TESLIM_ONCE_GUN - 7 * en_uzun
    return o["sezonluk"].to_numpy(dtype=bool) & (siparis >= karar_gunu())


def sapma(gizli: pd.DataFrame, ted: np.ndarray, u: np.ndarray) -> np.ndarray:
    """`teslim_sapmasi`nın dağılımı, tekdüze `u` [n, k] ile (gün)."""
    mense = gizli["mense"].to_numpy()[ted]
    par = gizli["gecikme_parametre_t"].to_numpy()[ted][:, None]
    g = v4s.YERLI_GURULTU_MAKS_GUN
    ham = np.rint(par + np.floor(u * (2 * g + 1)) - g)
    alt, ust = np.empty((len(ted), 1)), np.empty((len(ted), 1))
    for ad, m in v4s.MENSE_V4.items():
        i = mense == ad
        alt[i], ust[i] = m["sapma_min"], m["sapma_maks"]
        if ad != "Yerli" and i.any():
            ham[i] = np.rint(par[i] * m["sapma_maks"] * beta.ppf(u[i], *v4s.SAPMA_BETA))
    return np.clip(ham, alt, ust).astype(np.int64)


def dunya(atama: np.ndarray | None, yol: int, olcek: str = "tam"):
    lum = lumoda_dunyasi(olcek)
    karar = karar_optionlari(lum)
    if atama is None:
        w = lum
    else:
        atama = np.asarray(atama, dtype=np.int64)
        if not np.array_equal(atama[~karar], lum.tedarikci_idx[~karar]):
            raise ValueError("karar dışı option'ın tedarikçisi değişemez")
        w = dunya_kur(OLCEKLER[olcek], tedarikci_secimi=lambda *_: atama)
    O, g, ted = len(w.optionlar), w.gizli_tedarikci, w.tedarikci_idx
    R = RPT_SAPMA_SAYISI
    u = np.random.default_rng([sb.TESLIM_TOHUMU, yol]).random((O, R + 2))
    s = np.zeros((O, R + 1), dtype=np.int64)
    s[karar] = sapma(g, ted[karar], u[karar][:, : R + 1])
    rpt = lum.sapma_rpt.copy()
    rpt[karar] = s[karar, 1:]

    alan = w.optionlar["alt_kategori"].map(v4s.ALT_KATEGORI_ALAN).to_numpy()
    uyum = alan == w.tedarikciler["uzmanlik"].to_numpy()[ted]
    oran = g["hatali_orani"].to_numpy()[ted] * np.where(uyum, v4s.UZMANLIK_HATALI_CARPANI, 1.0)
    eski = {x["option"]: x for x in lum.ilk_siparisler}
    siparisler = []
    for x in w.ilk_siparisler:
        o = x["option"]
        if not karar[o]:
            if not np.array_equal(x["adetler"], eski[o]["adetler"]):
                raise RuntimeError("karar dışı option'ın ilk alımı değişti")
            siparisler.append(eski[o])
            continue
        n = int(x["adetler"].sum())
        numune = min(n, v4s.NUMUNE_TABAN + n // v4s.NUMUNE_BOLEN)
        kotu = n * int(binom.ppf(u[o, R + 1], numune, oran[o])) // numune
        siparisler.append({**x, "gerceklesen_gun": x["planlanan_gun"] + int(s[o, 0]), "numune": numune,
                           "hatali": en_buyuk_kalan(kotu, x["adetler"])})

    urunler, optionlar = w.urunler.copy(), w.optionlar.copy()
    urunler["liste_fiyati"] = lum.urunler["liste_fiyati"].to_numpy()
    optionlar["liste_fiyati"] = lum.optionlar["liste_fiyati"].to_numpy()
    return dataclasses.replace(w, urunler=urunler, optionlar=optionlar, ilk_siparisler=siparisler,
                               sapma_rpt=rpt, sapma_surekli=lum.sapma_surekli)


@lru_cache(maxsize=1)
def kod_ozeti() -> str:
    h = hashlib.sha256()
    for p in [PAKET / "simulasyon.py", PAKET / "sabitler.py"] + sorted(Path(v4.__file__).resolve().parent.glob("*.py")) + sorted(
            (Path(v4.__file__).resolve().parent / "motor").glob("*.py")):
        h.update(p.name.encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


class UzagaRptYok:
    """Lumoda'nın tekrar sipariş kuralı; karar option'larından Uzak Doğu'da üretilenlere tekrar sipariş verilmez."""

    def __init__(self, w):
        uzak = (w.tedarikciler["mense"] == "Uzak Doğu").to_numpy()[w.tedarikci_idx]
        self.kapali, self.lumoda = uzak & karar_optionlari(w), LumodaRPT()

    def __call__(self, g) -> dict:
        return {o: a for o, a in self.lumoda(g).items() if not self.kapali[o]}


def ozet(w, ham: dict) -> pd.DataFrame:
    """Option başına: tam pencere (2023-01-01'den veri sonuna) satış ve alım."""
    O = len(w.optionlar)
    s, k = ham["satis"], ham["kalite"]
    bas = gun_indisi(v4s.BASLANGIC)
    s, k = s[s["gun"] >= bas], k[k["gun"] >= bas]
    so, ko = w.hucre_option[s["hucre"].to_numpy()], k["option"].to_numpy()
    top = lambda i, v: np.bincount(i, weights=np.asarray(v, dtype=float), minlength=O)
    op = w.optionlar
    erken = s["gun"].to_numpy() < op["indirim_gun"].to_numpy()[so]
    ilk_teslim = np.full(O, -1, dtype=np.int64)
    ilk = k[k["tip"] == "ilk"]
    ilk_teslim[ilk["option"].to_numpy()] = ilk["gun"].to_numpy()
    rpt_teslim = np.full(O, -1, dtype=np.int64)
    r = k[k["tip"] == "rpt"]
    rpt_teslim[r["option"].to_numpy()] = r["gun"].to_numpy()
    return pd.DataFrame({
        "option_id": op["option_id"], "ted": w.tedarikci_idx, "alis": op["alis_fiyati"], "liste": op["liste_fiyati"],
        "ciro": top(so, s["tutar"]), "satilan": top(so, s["adet"]),
        "ciro_indirimsiz": top(so[erken], s["tutar"].to_numpy()[erken]),
        "satilan_indirimsiz": top(so[erken], s["adet"].to_numpy()[erken]),
        "alinan_ilk": top(ko, k["adet"] * (k["tip"] == "ilk")), "alinan_rpt": top(ko, k["adet"] * (k["tip"] == "rpt")),
        "alinan": top(ko, k["adet"]), "hatali": top(ko, k["hatali"]),
        "ilk_teslim": ilk_teslim, "rpt_teslim": rpt_teslim, "lansman": op["lansman_gun"],
    })


def kos(ad: str, atama: np.ndarray | None, yol: int, uzaga_rpt: bool = True, olcek: str = "tam",
        kok: Path = KOSULAR) -> pd.DataFrame:
    iz = hashlib.sha256(b"lumoda" if atama is None else np.asarray(atama, np.int64).tobytes()).hexdigest()
    a = hashlib.sha256(json.dumps([iz, yol, uzaga_rpt, olcek, kod_ozeti(), np.__version__]).encode()).hexdigest()[:16]
    yer = Path(kok) / f"{ad}_y{yol}_{a}.parquet"
    if not yer.exists():
        t0 = time.perf_counter()
        w = dunya(atama, yol, olcek)
        pol = Politikalar() if uzaga_rpt else Politikalar(rpt=UzagaRptYok(w))
        d = ozet(w, simule_et(w, pol, talep_tohumu=talep_tohumu(yol)))
        yer.parent.mkdir(parents=True, exist_ok=True)
        gecici = yer.with_suffix(f".{os.getpid()}.tmp")
        d.to_parquet(gecici, index=False)
        gecici.replace(yer)
        print(f"y{yol} {ad:<16} {time.perf_counter() - t0:5.0f} sn", flush=True)
    return pd.read_parquet(yer)

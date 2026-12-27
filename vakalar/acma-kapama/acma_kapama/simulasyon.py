"""Vakanın simülasyon kapısı: dünya, taban koşu, kol koşuları, önbellek.

    t = taban(yol)                                         # yolun Lumoda koşusu + kayıtlı kararlar
    k = kol(t, OLAYLAR["M077"], "azalt_dagit", {"kapanis": Dagit(), "replenishment": Replenishment("azalt", m)})

Taban koşu (`Taban`) bütün zinciri veri sonuna kadar koşar. Kol koşusu yalnız bir olayın kararını değiştirir; RPT,
markdown ve elle transfer tabandan yeniden oynatılır, pencere sonunda durur. Saklanan: penceredeki satış, ikame,
kalıcı kayıp, sevkiyat; olayın mağazasının pazartesi stoğu; son stok; pencereden önceki satış ve sevkiyatın özeti.

Önbellek anahtarı: simüle edilen sonucu değiştiren kod (bu paketin `KOD`'u ve `perakende_veri/v4`), kolun yuvaları
ve parametreleri, yol, ölçek, pencere, kütüphane sürümleri.
"""

import hashlib
import json
import os
import pickle
import shutil
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import perakende_veri.v4 as v4
import scipy
from perakende_veri.v4 import sabitler as v4s
from perakende_veri.v4.dunya import dunya_kur
from perakende_veri.v4.magaza import Olcek
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.politika import LumodaElleTransfer, LumodaMarkdown, LumodaRPT, Politikalar
from perakende_veri.v4.takvim import gun_indisi

from acma_kapama import sabitler as sb
from acma_kapama.oynat import Kaydeden, Oynatan

PAKET = Path(__file__).resolve().parent
KOSULAR = PAKET.parent / "cikti" / "kosular"
KOD = ("sabitler", "tahmin", "eniyi", "acilis", "kapanis", "oynat", "simulasyon")
OLCEKLER = {"tam": Olcek.TAM, "kucuk": Olcek.KUCUK}
OYNATILAN = {"rpt": LumodaRPT, "markdown": LumodaMarkdown, "elle_transfer": LumodaElleTransfer}
TABLOLAR = ("satis", "ikame_satis", "gizli_kayip", "sevkiyat", "stok")


@lru_cache(maxsize=1)
def dunya(olcek: str = "tam"):
    return dunya_kur(OLCEKLER[olcek])


def talep_tohumu(yol: int) -> int | None:
    return None if yol == 0 else sb.TALEP_TOHUM_TABANI + yol


def magaza_indisi(w, magaza_id: str) -> int:
    return int(np.flatnonzero((w.magazalar["magaza_id"] == magaza_id).to_numpy())[0])


def veri_sonu() -> int:
    """Yayımlanan verinin son günü + 1."""
    return gun_indisi(v4s.BITIS) + 1


def karar_gunu(w, olay: sb.Olay) -> int:
    o = w.magaza_olay
    r = o[(o["magaza_id"] == olay.magaza) & (o["olay"] == olay.tur)]
    return gun_indisi(r["karar_tarihi"].iloc[0])


def olay_gunu(w, olay: sb.Olay) -> int:
    o = w.magaza_olay
    r = o[(o["magaza_id"] == olay.magaza) & (o["olay"] == olay.tur)]
    return gun_indisi(r["olay_tarihi"].iloc[0])


def pencere(w, olay: sb.Olay) -> tuple[int, int]:
    """[karar günü, sezon çıkışı + 84), veri sonuyla sınırlı."""
    cikis = gun_indisi(v4s.SEZONLAR[olay.sezon]["cikis"])
    return karar_gunu(w, olay), min(cikis + sb.OUTLET_GUN, veri_sonu())


@lru_cache(maxsize=1)
def kod_ozeti() -> str:
    h = hashlib.sha256()
    v4_kok = Path(v4.__file__).resolve().parent
    for p in [PAKET / f"{m}.py" for m in KOD] + sorted(v4_kok.rglob("*.py")):
        h.update(p.name.encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def onceki_ozet(satis: pd.DataFrame, sevkiyat: pd.DataFrame, bas: int) -> str:
    """`bas`tan önceki satış ve sevkiyatın içerik özeti: kol ile taban aynı olmalı."""
    h = hashlib.sha256()
    for t, sut in ((satis, ["gun", "hucre", "adet"]), (sevkiyat, ["gun", "kaynak", "hedef", "sku", "adet"])):
        a = t.loc[t["gun"].to_numpy() < bas, sut].to_numpy(dtype=np.int64)
        h.update(a.tobytes() + b"\0")
    return h.hexdigest()


@dataclass
class Kosu:
    ad: str
    yol: int
    bas: int
    bit: int
    tablo: dict                # TABLOLAR → DataFrame (gün ≥ bas)
    son_stok: np.ndarray       # [C] raf + yolda, koşu sonunda
    son_depo: np.ndarray       # [S] depo + yolda
    onceki: str
    meta: dict


@dataclass
class Taban:
    yol: int
    olcek: str
    tablo: dict                # TABLOLAR → DataFrame (bütün günler)
    talep: pd.DataFrame        # gun, hucre, adet: olay mağazalarında gerçek talep
    kayit: dict                # yuva → {gün: karar}
    meta: dict

    def kosu(self, olay: sb.Olay, w) -> Kosu:
        """Tabanın olay penceresine kırpılmış hâli (kol koşularıyla aynı biçim). Son stok pencere sonunda bilinmez;
        malın korunumu satıştan okunur."""
        bas, bit = pencere(w, olay)
        t = {a: d[(d["gun"] >= bas) & (d["gun"] < bit)] for a, d in self.tablo.items()}
        m = magaza_indisi(w, olay.magaza)
        t["stok"] = t["stok"][w.hucre_magaza[t["stok"]["hucre"].to_numpy()] == m]
        return Kosu("lumoda", self.yol, bas, bit, t, None, None,
                    onceki_ozet(self.tablo["satis"], self.tablo["sevkiyat"], bas), dict(self.meta))


def _anahtar(icerik: dict) -> str:
    icerik = {**icerik, "kod": kod_ozeti(), "surum": [np.__version__, pd.__version__, scipy.__version__]}
    return hashlib.sha256(json.dumps(icerik, sort_keys=True, default=str).encode()).hexdigest()[:20]


def _yaz(dizin: Path, tablolar: dict, nesne: dict) -> None:
    gecici = dizin.with_name(f"{dizin.name}.{os.getpid()}.tmp")
    shutil.rmtree(gecici, ignore_errors=True)
    gecici.mkdir(parents=True)
    for ad, d in tablolar.items():
        d.to_parquet(gecici / f"{ad}.parquet", index=False)
    with open(gecici / "nesne.pkl", "wb") as f:
        pickle.dump(nesne, f)
    shutil.rmtree(dizin, ignore_errors=True)
    gecici.rename(dizin)


def _oku(dizin: Path, adlar) -> tuple[dict, dict] | None:
    if not (dizin / "nesne.pkl").exists():
        return None
    with open(dizin / "nesne.pkl", "rb") as f:
        nesne = pickle.load(f)
    return {a: pd.read_parquet(dizin / f"{a}.parquet") for a in adlar}, nesne


def _incelt(ham: dict) -> dict:
    """Saklanan sütunlar, küçük türler."""
    t = {"satis": ham["satis"][["gun", "hucre", "adet", "tutar"]], "ikame_satis": ham["ikame_satis"],
         "gizli_kayip": ham["gizli_kayip"], "stok": ham["stok"],
         "sevkiyat": ham["sevkiyat"][["gun", "varis_gun", "kaynak", "hedef", "sku", "adet", "tip"]]}
    sonuc = {}
    for ad, d in t.items():
        sonuc[ad] = pd.DataFrame({k: (d[k].astype("category") if k == "tip" else d[k].astype(float) if k == "tutar"
                                      else d[k].astype(np.int32)) for k in d.columns})
    return sonuc


def taban(yol: int, olcek: str = "tam", kok: Path = KOSULAR) -> Taban:
    anahtar = _anahtar({"ad": "lumoda", "yol": yol, "olcek": olcek})
    dizin = Path(kok) / f"lumoda_y{yol}_{anahtar}"
    oku = _oku(dizin, (*TABLOLAR, "talep"))
    if oku is None:
        t0 = time.perf_counter()
        w = dunya(olcek)
        kaydeden = {a: Kaydeden(tur()) for a, tur in OYNATILAN.items()}
        ham = simule_et(w, Politikalar(**kaydeden), gun_sayisi=veri_sonu(), kayit_talep=True,
                        talep_tohumu=talep_tohumu(yol))
        idx = [magaza_indisi(w, m) for m in sb.OLAYLAR if m in set(w.magazalar["magaza_id"])]
        c = np.flatnonzero(np.isin(w.hucre_magaza, idx))
        dilim = ham["talep"][:, c]
        g, j = np.nonzero(dilim)
        talep = pd.DataFrame({"gun": g.astype(np.int32), "hucre": c[j].astype(np.int32),
                              "adet": dilim[g, j].astype(np.int32)})
        _yaz(dizin, {**_incelt(ham), "talep": talep},
             {"kayit": {a: k.kayit for a, k in kaydeden.items()},
              "meta": {"anahtar": anahtar, "sn": round(time.perf_counter() - t0, 1)}})
        oku = _oku(dizin, (*TABLOLAR, "talep"))
    t, nesne = oku
    return Taban(yol, olcek, {a: t[a] for a in TABLOLAR}, t["talep"], nesne["kayit"], nesne["meta"])


def _kimlik(nesne) -> dict:
    ic = nesne.__self__ if hasattr(nesne, "__self__") else nesne      # bağlı yöntem (Rezerv.replenishment)
    p = getattr(ic, "parametreler", None)
    ad = f"{type(ic).__module__}.{type(ic).__qualname__}" if p else f"{nesne.__module__}.{nesne.__qualname__}"
    return {"tur": ad, "parametreler": p() if p else {}}


def kol(t: Taban, olay: sb.Olay, ad: str, yuvalar: dict, kok: Path = KOSULAR) -> Kosu:
    """`yuvalar`: {"acilis" | "kapanis" | "replenishment": politika}. Açılış/kapanış kararı yalnız `olay`ın
    mağazasında uygulanır; öteki olaylar Lumoda'nındır."""
    w = dunya(t.olcek)
    bas, bit = pencere(w, olay)
    m = magaza_indisi(w, olay.magaza)
    icerik = {"ad": ad, "yol": t.yol, "olcek": t.olcek, "olay": olay.magaza, "bas": bas, "bit": bit,
              "taban": t.meta["anahtar"], "yuvalar": {a: _kimlik(p) for a, p in yuvalar.items()}}
    anahtar = _anahtar(icerik)
    dizin = Path(kok) / f"{olay.magaza}_{ad}_y{t.yol}_{anahtar}"
    oku = _oku(dizin, TABLOLAR)
    if oku is None:
        t0 = time.perf_counter()
        pol = {a: Oynatan(k) for a, k in t.kayit.items()}
        for a, p in yuvalar.items():
            pol[a] = p if a == "replenishment" else _YalnizMagaza(p, getattr(Politikalar(), a), m)
        ham = simule_et(w, Politikalar(**pol), gun_sayisi=bit, talep_tohumu=talep_tohumu(t.yol))
        tablolar = _incelt(ham)
        onceki = onceki_ozet(tablolar["satis"], tablolar["sevkiyat"], bas)
        tablolar = {a: d[d["gun"] >= bas] for a, d in tablolar.items()}
        s = tablolar["stok"]
        tablolar["stok"] = s[w.hucre_magaza[s["hucre"].to_numpy()] == m]
        son = ham["son_durum"]
        _yaz(dizin, tablolar, {"son_stok": son["magaza_stok"] + son["yolda_hucre"],
                               "son_depo": son["depo"] + son["yolda_depo"], "onceki": onceki,
                               "meta": {**icerik, "anahtar": anahtar, "sn": round(time.perf_counter() - t0, 1)}})
        oku = _oku(dizin, TABLOLAR)
    tablolar, n = oku
    return Kosu(ad, t.yol, bas, bit, tablolar, n["son_stok"], n["son_depo"], n["onceki"], n["meta"])


class _YalnizMagaza:
    def __init__(self, politika, lumoda, m: int):
        self.politika, self.lumoda, self.m = politika, lumoda, m

    def __call__(self, g, m: int):
        return (self.politika if int(m) == self.m else self.lumoda)(g, m)

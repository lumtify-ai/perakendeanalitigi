"""Vakanın simülasyon kapısı: bir kolun kampanya planını v4 zincirinde koşar ve karar döneminin ölçülerini saklar (önbellekli).

Üreteç ve motor değişmez. `Dunya` dondurulmuş bir veri sınıfıdır; kol yalnız kampanya tablosunu ve günlük oran takvimini
`dataclasses.replace` ile değiştirir. Karar döneminden önce her şey Lumoda'nınkidir.

    python -m kampanya_plani.simulasyon --planlar            # planlar.json (koşulardan önce)
    python -m kampanya_plani.simulasyon --kol esik --yol 0 1 # eksik koşuları yapar
"""

import argparse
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
from perakende_veri.v4.dunya import dunya_kur
from perakende_veri.v4.kampanya import kampanya_takvimi
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.politika import Politikalar
from perakende_veri.v4.takvim import gun_indisi

from kampanya_plani import plan as pl
from kampanya_plani import sabitler as sb
from kampanya_plani import veri

PAKET = Path(__file__).resolve().parent
CIKTI = PAKET.parent / "cikti"
KOSULAR = CIKTI / "kosular"


def talep_tohumu(yol: int) -> int | None:
    return None if yol == 0 else sb.TALEP_TOHUM_TABANI + yol


@lru_cache(maxsize=1)
def dunya():
    return dunya_kur()


@lru_cache(maxsize=1)
def kod_ozeti() -> str:
    h = hashlib.sha256()
    kok = Path(v4.__file__).resolve().parent
    for p in [PAKET / "simulasyon.py", *sorted(kok.glob("*.py")), *sorted((kok / "motor").glob("*.py"))]:
        h.update(p.name.encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def plan_matrisleri(w, plan: pd.DataFrame) -> list[tuple[int, int, np.ndarray]]:
    """Plan tablosunu slot başına (ilk gün, son gün, [mağaza × option] oran) üçlüsüne açar. Kategori ve line, üretecin kapsam kuralıyla option'a açılır."""
    mi = pd.Index(w.magazalar["magaza_id"].astype(str))
    ust, line = w.optionlar["ust_kategori"].to_numpy(), w.optionlar["line"].to_numpy()
    cikti = []
    for _, q in plan.groupby("slot", sort=True):
        a = np.zeros((len(mi), len(ust)))
        for (k, ln, oran), r in q.groupby(["ust_kategori", "line", "oran"], sort=True):
            m = mi.get_indexer(r["magaza_id"].astype(str))
            if (m < 0).any():
                raise ValueError("planda dünyada olmayan mağaza var")
            o = np.flatnonzero((ust == k) & (np.isin(line, ln.split(",")) if ln else True))
            a[np.ix_(m, o)] = np.maximum(a[np.ix_(m, o)], float(oran))
        a.setflags(write=False)
        cikti.append((gun_indisi(q["baslangic"].iat[0]), gun_indisi(q["bitis"].iat[0]), a))
    return cikti


def takvimle(w, plan: pd.DataFrame | None = None, kapali=frozenset(), cikar=frozenset()):
    """Kampanya takvimi değiştirilmiş dünya.

    `kapali`: karar döneminde başlayan ve tipi bu kümede olan Lumoda kampanyaları tablodan çıkar. `cikar`: kimliği verilen kampanyalar çıkar.
    `plan`: slot başına mağaza × kategori oranları kalan takvimin üstüne bindirilir (hücrede yüksek olan oran geçerlidir).
    """
    k = w.kampanya
    at = ((k["baslangic"] >= pd.Timestamp(sb.KARAR_BAS)) & k["tip"].isin(list(kapali))) | k["kampanya_id"].astype(str).isin(list(cikar))
    taban = k[~at].reset_index(drop=True)
    tk = kampanya_takvimi(taban, w.magazalar, w.optionlar, w.lam.gun_sayisi)
    ekler = plan_matrisleri(w, plan) if plan is not None and len(plan) else []
    if not ekler:
        return dataclasses.replace(w, kampanya=taban, kampanya_takvimi=tk)
    ilk, son = min(e[0] for e in ekler), max(e[1] for e in ekler)
    onbellek: dict[int, np.ndarray] = {}

    def takvim(d: int) -> np.ndarray:
        if d < ilk or d > son:
            return tk(d)
        if d not in onbellek:
            a = tk(d)
            for g0, g1, ek in ekler:
                if g0 <= d <= g1:
                    a = np.maximum(a, ek)
            a.setflags(write=False)
            onbellek[d] = a
        return onbellek[d]

    return dataclasses.replace(w, kampanya=taban, kampanya_takvimi=takvim)


def gercek_eps(w, magaza_ids) -> pd.DataFrame:
    """Gizli esneklik, mağaza × üst kategori (kategorinin option'larının ortalaması). Yalnız kâhin kolları ve hakem okur."""
    mi = pd.Index(w.magazalar["magaza_id"].astype(str))
    ust, e = w.optionlar["ust_kategori"].to_numpy(), np.asarray(w.esneklik)
    satirlar = [{"magaza_id": m, "ust_kategori": k, "eps": float(e[mi.get_loc(m), ust == k].mean())} for m in magaza_ids for k in sb.KATEGORILER]
    return pd.DataFrame(satirlar, columns=["magaza_id", "ust_kategori", "eps"])


def ozet(w, ham: dict) -> dict:
    """Karar döneminin ölçüleri (zincirin tamamı). Brüt kâr = net ciro − satılan malın alış maliyeti; iadeler eksi satırdır."""
    g0, g1 = gun_indisi(sb.KARAR_BAS), gun_indisi(sb.KARAR_SON)
    op = w.optionlar
    alis, ust = op["alis_fiyati"].to_numpy(dtype=float), op["ust_kategori"].to_numpy()
    ho = np.asarray(w.hucre_option)
    donem = lambda t: t[(t["gun"] >= g0) & (t["gun"] <= g1)]
    s, kayip, alim = donem(ham["satis"]), donem(ham["gizli_kayip"]), donem(ham["kalite"])
    so = ho[s["hucre"].to_numpy()]
    adet, tutar = s["adet"].to_numpy(dtype=float), s["tutar"].to_numpy(dtype=float)
    mal = adet * alis[so]
    stok, depo = ham["stok"], ham["depo_stok"]
    stok = stok[stok["gun"] == stok.loc[stok["gun"] <= g1, "gun"].max()]
    depo = depo[depo["gun"] == depo.loc[depo["gun"] <= g1, "gun"].max()]
    stok_o, depo_o = ho[stok["hucre"].to_numpy()], np.asarray(w.sku_option)[depo["sku"].to_numpy()]
    r = {
        "ciro": float(tutar.sum()), "indirim": float(s["indirim_tutari"].sum()), "adet": int(adet.sum()), "satilan_maliyet": float(mal.sum()),
        "alim": float((alim["adet"].to_numpy(dtype=float) * alis[alim["option"].to_numpy()]).sum()), "kacan_adet": int(kayip["adet"].sum()),
        "son_stok_adet": int(stok["adet"].sum() + depo["adet"].sum()),
        "son_stok_maliyet": float((stok["adet"].to_numpy(dtype=float) * alis[stok_o]).sum() + (depo["adet"].to_numpy(dtype=float) * alis[depo_o]).sum()),
    }
    r["brut"] = r["ciro"] - r["satilan_maliyet"]
    r["kategori"] = {k: {"ciro": float(tutar[ust[so] == k].sum()), "brut": float((tutar - mal)[ust[so] == k].sum()), "adet": int(adet[ust[so] == k].sum())}
                     for k in sb.KATEGORILER}
    return r


@lru_cache(maxsize=1)
def planlar() -> dict:
    """Kol → plan tablosu (kontrol kollarında None). Kâhin kolları gizli esnekliği burada alır."""
    con = veri.baglan()
    gercek = gercek_eps(dunya(), list(pl.adaylar(con)["magaza_id"]))
    return {kol: pl.kur(kol, con, gercek if kol in sb.KAHIN else None) for kol in sb.KOLLAR}


def anahtar(plan: pd.DataFrame | None, kapali, yol: int) -> str:
    iz = "yok" if plan is None else plan.assign(baslangic=plan["baslangic"].astype(str), bitis=plan["bitis"].astype(str)).to_csv(index=False, float_format="%.6f")
    return hashlib.sha256(json.dumps([iz, sorted(kapali), yol, kod_ozeti(), np.__version__]).encode()).hexdigest()[:16]


def kos(kol: str, yol: int, kok: Path = KOSULAR) -> dict:
    plan, kapali = planlar()[kol], sb.KAPALI[kol]
    yer = Path(kok) / f"{kol}_y{yol}_{anahtar(plan, kapali, yol)}.json"
    if not yer.exists():
        t0 = time.perf_counter()
        w = takvimle(dunya(), plan, frozenset(kapali))
        d = ozet(w, simule_et(w, Politikalar(), talep_tohumu=talep_tohumu(yol)))
        d.update(kol=kol, yol=yol)
        yer.parent.mkdir(parents=True, exist_ok=True)
        gecici = yer.with_suffix(f".{os.getpid()}.tmp")
        gecici.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        gecici.replace(yer)
        print(f"y{yol} {kol:<12} {time.perf_counter() - t0:5.0f} sn  brüt {d['brut'] / 1e6:8.1f} mn", flush=True)
    return json.loads(yer.read_text(encoding="utf-8"))


def planlari_yaz(yer: Path = PAKET.parent / "planlar.json") -> Path:
    """Planların özeti depoya girer (koşulardan önce commit'lenir); tabloların kendisi `cikti/` altına yazılır."""
    yer.write_text(json.dumps({kol: pl.ozet(p) for kol, p in planlar().items()}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    CIKTI.mkdir(parents=True, exist_ok=True)
    for kol, p in planlar().items():
        if p is not None:
            p.to_parquet(CIKTI / f"plan_{kol}.parquet", index=False)
    return yer


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--kol", nargs="*", default=list(sb.KOLLAR))
    a.add_argument("--yol", nargs="*", type=int, default=list(sb.YOLLAR))
    a.add_argument("--planlar", action="store_true")
    p = a.parse_args()
    if p.planlar:
        print(planlari_yaz())
        return
    for yol in p.yol:
        for kol in p.kol:
            kos(kol, yol)


if __name__ == "__main__":
    main()

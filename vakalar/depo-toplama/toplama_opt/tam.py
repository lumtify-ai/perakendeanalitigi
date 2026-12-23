"""Tam çözüme uzaklık: küçük havuzların en iyi gruplaması ve K3 ile K5'in ona farkı.

En çok `HAVUZ_SINIRI` siparişlik havuzda, en çok `en_cok` siparişli ve arabaya sığan bütün gruplar
sayılır; tek sipariş hep uygundur. Her grup bir sütundur, bedeli grubun en kısa yürüyüşü ve ayırma
süresidir (K3'ün amacı, `yakinlik.plan_sn`). Küme bölme modeli her siparişi tam bir gruba koyan en ucuz
sütunları seçer (PuLP, birlikte gelen CBC; seri kip, sabit tohum).

`en_cok` 4'tür: 20 siparişlik sınır bu kadar küçük havuzda bağlamaz, gruplama sorusu kolaylaşırdı.
Karşılaştırmada K3 ve K5 aynı havuzu aynı sınırla böler. Uzaklık küçük havuzların uzaklığıdır, 20 siparişlik
turların değil.
"""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import chain, combinations
from pathlib import Path

import numpy as np
import pandas as pd
import pulp

from .ayar import Ayar
from .girdi import KolGirdisi
from .gruplama import emir_hacmi
from .plan import ARABA_UST
from .sabitler import PLAN_HIZI_M_SN
from .yakinlik import Havuz, grupla_hepsi, havuzlara_ayir, plan_sn
from .yerel import iyilestir_hepsi
from .yurume import en_kisa_m

HAVUZ_SINIRI = 10
ORNEK_SIPARIS = (6, 10)  # örnek havuzun en az ve en çok siparişi
CBC_KOMUTU = (pulp.PULP_CBC_CMD.pulp_cbc_path,)
# `-threads 0` seri kiptir. 1 ve üstü CBC'nin çok iş parçacıklı kipini açar; o kip bu modellerin bazısında
# kilitlenir, hiç bitmez ve kendi süre sınırına da uymaz.
CBC_SECENEKLERI = ("-threads", "0", "-randomSeed", "1", "-randomCbcSeed", "1", "-ratio", "0", "-allow", "0",
                   "-timeMode", "elapsed")
KESME_PAYI_SN = 15  # CBC süre sınırını bu kadar aşarsa süreç kapatılır (açılış ve yazma payı)


@dataclass(frozen=True, eq=False)
class TamSonuc:
    sure_sn: float
    optimal: bool     # çözücü daha iyisinin olmadığını kanıtladı
    grup: np.ndarray  # sipariş -> grup no; gruplar en küçük siparişlerinin sırasıyla


def _sutunlar(h: Havuz, ayar: Ayar, en_cok: int) -> tuple[list[tuple[int, ...]], np.ndarray]:
    """Uygun gruplar (havuzdaki yerler) ve süreleri (sn)."""
    grup = [k for k in chain.from_iterable(combinations(range(len(h)), n) for n in range(1, en_cok + 1))
            if len(k) == 1 or h.hacim[list(k)].sum() <= ARABA_UST]
    satir = [np.flatnonzero(h.satir_emir == i) for i in range(len(h))]
    s = [np.concatenate([satir[i] for i in k]) for k in grup]
    boy = np.array([len(a) for a in s])
    s = np.concatenate(s)
    metre = en_kisa_m(np.repeat(np.arange(len(grup)), boy), h.x[s], h.y[s], len(grup))
    return grup, metre / PLAN_HIZI_M_SN + ayar.ayirma_sn * boy * np.array([len(k) > 1 for k in grup])


def _cbc_coz(p: pulp.LpProblem, sure_sn: float) -> None:
    """`p`'yi CBC ile çözer, değerleri ve durumu `p`'ye yazar. PuLP'un kendi çağrısı süreci sınırsız bekler;
    burada süreç `sure_sn` + `KESME_PAYI_SN`'de kapatılır ve `TimeoutError` verilir. Geçici dosyalar silinir."""
    with tempfile.TemporaryDirectory(prefix="tam_") as dizin:
        model, cozum = str(Path(dizin) / "model.mps"), str(Path(dizin) / "cozum.txt")
        adlar = p.writeMPS(model, rename=1)[:3]
        try:
            # zaman aşımında `run` yalnız kendi başlattığı süreci kapatır ve bitmesini bekler
            r = subprocess.run([*CBC_KOMUTU, model, "-sec", str(sure_sn), *CBC_SECENEKLERI, "-solve",
                                "-printingOptions", "all", "-solution", cozum],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=sure_sn + KESME_PAYI_SN, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise TimeoutError(f"CBC {sure_sn} sn sınırına uymadı, {sure_sn + KESME_PAYI_SN} sn'de kapatıldı") from None
        if r.returncode or not Path(cozum).exists():
            raise RuntimeError(f"CBC çözüm yazmadı (çıkış kodu {r.returncode})")
        durum, degerler, *_, cozum_durumu = pulp.COIN_CMD(path=CBC_KOMUTU[0]).readsol_MPS(cozum, p, *adlar)
    p.assignVarsVals(degerler)
    p.assignStatus(durum, cozum_durumu)


def tam_grupla(havuz: Havuz, ayar: Ayar, en_cok: int = 4, sure_sn: float = 60) -> TamSonuc:
    """Havuzun en kısa süreli gruplaması. `sure_sn` çözücünün süre sınırıdır: dolarsa eldeki en iyi çözüm
    `optimal=False` ile döner, hiç çözüm yoksa `RuntimeError`. Sınıra uymayan çözücü kapatılır
    (`TimeoutError`)."""
    if not 1 <= len(havuz) <= HAVUZ_SINIRI:
        raise ValueError(f"tam çözüm 1..{HAVUZ_SINIRI} sipariş içindir: {len(havuz)}")
    gruplar, bedel = _sutunlar(havuz, ayar, en_cok)
    p = pulp.LpProblem("gruplama", pulp.LpMinimize)
    sec = [p.add_variable(f"g{k:04d}", cat=pulp.LpBinary) for k in range(len(gruplar))]
    p += pulp.lpSum(c * v for c, v in zip(bedel.tolist(), sec))
    for i in range(len(havuz)):
        p += pulp.lpSum(v for k, v in zip(gruplar, sec) if i in k) == 1, f"s{i}"
    _cbc_coz(p, sure_sn)
    if p.sol_status not in (pulp.LpSolutionOptimal, pulp.LpSolutionIntegerFeasible):
        raise RuntimeError(f"CBC çözüm bulamadı: {pulp.LpSolution[p.sol_status]}")
    ilk = np.full(len(havuz), -1)
    for k, v in zip(gruplar, sec):
        if v.value() > 0.5:
            if (ilk[list(k)] >= 0).any():
                raise RuntimeError("tam modelin çözümü bir siparişi iki gruba koydu")
            ilk[list(k)] = k[0]
    if (ilk < 0).any():
        raise RuntimeError("tam modelin çözümünde grupsuz sipariş var")
    grup = np.unique(ilk, return_inverse=True)[1]
    return TamSonuc(plan_sn(havuz, grup, ayar), p.sol_status == pulp.LpSolutionOptimal, grup)


def ornekler(g: KolGirdisi, sayi: int, tohum: int) -> list[Havuz]:
    """`sayi` örnek havuz: rastgele bir iş gününde art arda düşen `ORNEK_SIPARIS` arası sayıda online
    sipariş, yani kısa bir dalganın havuzu. Gün, sayı ve ilk sipariş eşit olasılıklıdır; arabaya sığmayan
    sipariş atlanır, örnekler kesişebilir. Yeterli siparişi olmayan gün çekilmez."""
    no = np.flatnonzero(g.emir.online.to_numpy() & (emir_hacmi(g) <= ARABA_UST))  # geliş sırasında
    _, bas, boy = np.unique(g.emir.is_gunu.to_numpy()[no], return_index=True, return_counts=True)
    bas, boy = bas[boy >= ORNEK_SIPARIS[1]], boy[boy >= ORNEK_SIPARIS[1]]
    if not len(bas):
        raise ValueError(f"hiçbir günde {ORNEK_SIPARIS[1]} sipariş yok")
    r = np.random.default_rng(tohum)
    havuzlar = []
    for _ in range(sayi):
        gun, n = r.integers(len(bas)), r.integers(ORNEK_SIPARIS[0], ORNEK_SIPARIS[1] + 1)
        a = bas[gun] + r.integers(boy[gun] - n + 1)
        havuz_no = np.full(len(g.emir), -1)
        havuz_no[no[a:a + n]] = 0
        havuzlar += havuzlara_ayir(g, havuz_no)
    return havuzlar


@dataclass(frozen=True, eq=False)
class Uzaklik:
    ornek: pd.DataFrame   # örnek başına: siparis, tam_sn, optimal ve K3, K5'in tam çözümden farkı (%)
    ortalama: pd.Series   # K3, K5
    en_kotu: pd.Series


def uzaklik(havuzlar: Sequence[Havuz], ayar: Ayar, en_cok: int = 4, sure_sn: float = 60) -> Uzaklik:
    """K3'ün ve K5'in (K3 + `ayar.yerel_tur` tur yerel arama) aynı havuz ve sınırla planladığı süre, tam
    çözümünkinden yüzde kaç uzun. `optimal` olmayan örnekte fark eldeki en iyi çözümedir."""
    if ayar.yerel_tur < 1:
        raise ValueError("K5'in uzaklığı için yerel_tur en az 1 olmalı")
    tam = [tam_grupla(h, ayar, en_cok, sure_sn) for h in havuzlar]
    k3 = grupla_hepsi(havuzlar, ayar, en_cok)
    k5 = iyilestir_hepsi(havuzlar, k3, ayar, en_cok)
    d = pd.DataFrame({"siparis": [len(h) for h in havuzlar], "tam_sn": [t.sure_sn for t in tam],
                      "optimal": [t.optimal for t in tam]})
    for ad, gruplar in (("K3", k3), ("K5", k5)):
        d[ad] = 100 * (np.array([plan_sn(h, k, ayar) for h, k in zip(havuzlar, gruplar)]) / d.tam_sn - 1)
    return Uzaklik(d, d[["K3", "K5"]].mean(), d[["K3", "K5"]].max())

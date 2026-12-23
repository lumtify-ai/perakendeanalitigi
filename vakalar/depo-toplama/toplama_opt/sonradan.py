"""Manşet görüldükten sonra denenen öncelik kuralları (`oncelik.KURALLAR`). Manşet değildir ve manşeti değiştirmez.

Uzun koşu bitince K5'in yoğun pazartesilerde gece bekleyen online siparişleri mağaza işinin arkasında bıraktığı
görüldü. Bu blok aynı ayar ve aynı turlarla yalnız kuyruk sırasını değiştirir:

1. Üç kural 2023'te, yalnız yol 0'da ölçülür; biri kalibrasyonun kendi kuralıyla (`kalibrasyon.secim`) seçilir.
2. Seçilen kural manşet penceresinde yollar 0–4'te ölçülür. `ONCEDEN_OLCULEN` seçilmese de ölçülür: seçimden önce
   manşet penceresinde bir kez ölçülmüştü, rapor sayısını saklamaz. Başka kural o pencerede ölçülmez.

Planlar saklanan gruplardan kurulur; yeni bir gruplama gerekirse, `bugunku` K5'in saklanan planını vermezse ya da bir
kuralın planı ondan `oncelik` dışında ayrılırsa koşu durur. Bugünkü kuralın sayıları K5'in saklanan ölçümleridir.
Ölçümler `cikti/sonradan/<anahtar>/<pencere>/<parça>/<kural>.json`, sonuç `cikti/sonradan.json`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

from . import kalibrasyon, olcu, parca
from . import sabitler as s
from .ayar import Ayar
from .oncelik import KURALLAR

if TYPE_CHECKING:
    from .kosucu import Kosucu

BUGUNKU, ONCEDEN_OLCULEN = "bugunku", "gece_once"


def parca_isi(p: parca.Parca, ayar: Ayar, k5_plani: str, kurallar: Sequence[str], yollar: Sequence[int], d: dict, dizin: Path,
              grup_dosyasi: Path, oku: parca.Oku) -> None:
    """Parçada `kurallar`'ın planları ve ölçümleri. `k5_plani` K5'in saklanan plan özetidir."""
    veri, g = parca.parca_girdisi(p, oku)
    gruplar = parca.GrupDefteri(grup_dosyasi)

    def planla(kural):
        plan = parca.parca_plani(KURALLAR[kural], ayar, p, g, d, gruplar.gruplayan("K5"))
        if gruplar.kirli:
            raise RuntimeError(f"{p.ad}: saklanan gruplar eksik, turlar K5'inkiler olmalı")
        return plan, parca.plan_ozeti(plan.drop(columns="oncelik"))

    k5, turlar = planla(BUGUNKU)
    if parca.plan_ozeti(k5) != k5_plani:
        raise RuntimeError(f"{p.ad}: bugünkü kural K5'in saklanan planını vermedi")
    for kural in kurallar:
        plan, kendi = planla(kural)
        if kendi != turlar:
            raise RuntimeError(f"{p.ad} {kural}: plan K5'inkinden yalnız öncelik sütununda ayrılmalı")
        pv = parca.plan_verisi(veri, plan, p, s.AYIRMA_SN)
        parca.yaz_json({"satir": len(plan), "satir_ozeti": parca.satir_ozeti(plan), "turlar": kendi, "k5_turlar": turlar,
                        "olcum": {parca.olcum_adi(y, s.AYIRMA_SN): olcu.ayrintili(plan, pv, y).kirilim for y in yollar}},
                       dizin / f"{kural}.json", girinti=None)


class _Olcumler:
    """Bir pencerede kuralların ölçümleri: eksikleri koşar, saklananları okur."""

    def __init__(self, k: Kosucu, pencere: str, kurallar: Sequence[str], yollar: Sequence[int]):
        self.k, self.pencere, self.ayar, self.yollar = k, pencere, k.ayarlar()["K5"], yollar
        self.kurallar = [ad for ad in kurallar if ad != BUGUNKU]
        self.kok = k.dizin / "sonradan" / k.sonradan_anahtari / pencere
        self.d = k.defter(pencere)["parcalar"]
        k5 = {p.ad: k._olcum(k._dizin(pencere, p) / parca.KolIsi("K5", self.ayar, ()).dosya) for p in k.parcalar[pencere]}
        kuyruk = []
        for p in k.parcalar[pencere]:
            eksik = [ad for ad in self.kurallar if not (self.kok / p.ad / f"{ad}.json").exists()]
            if eksik:
                grup = k.dizin / "gruplar" / k.grup_anahtari / pencere / f"{p.ad}.npz"
                kuyruk.append((p.ad, self.d[p.ad]["online"], (parca_isi, p, self.ayar, k5[p.ad]["plan"], eksik, yollar,
                                                              {"parcalar": {p.ad: self.d[p.ad]}}, self.kok / p.ad, grup, k.oku)))
        k.gunluk(f"[sonradan] {pencere}: {', '.join(self.kurallar)}; " + (f"{len(kuyruk)} parçada eksik ölçüm" if kuyruk else "hepsi önbellekte"))
        if kuyruk:
            k._kos("sonradan", kuyruk)
        self.dosya = {ad: {p.ad: json.loads((self.kok / p.ad / f"{ad}.json").read_text(encoding="utf-8")) for p in k.parcalar[pencere]}
                      for ad in self.kurallar}

    def ozet(self, kural: str, yol: int, yil: int | None = None) -> dict:
        if kural == BUGUNKU:
            return self.k.ozet(self.pencere, "K5", self.ayar, yol, yil=yil)
        return olcu.topla([self.dosya[kural][p.ad]["olcum"][parca.olcum_adi(yol, s.AYIRMA_SN)] for p in self.k.parcalar[self.pencere]
                           if yil is None or p.bas.year == yil])

    def planlar(self) -> dict[str, dict]:
        """Defterin ve her kuralın satır sayısı ve özeti; kuralın ve K5'in turlarının (öncelik hariç plan) özeti."""
        def satirlar(x):
            return {"satir": sum(o["satir"] for o in x), "satir_ozeti": sum(o["satir_ozeti"] for o in x) % 2**64}

        def birlesik(x, alan):
            return hashlib.sha256("\0".join(o[alan] for o in x).encode()).hexdigest()[:16]
        sonuc = {"defter": satirlar(self.d.values())}
        for ad, x in self.dosya.items():
            sonuc[ad] = satirlar(x.values()) | {"turlar": birlesik(x.values(), "turlar"), "k5_turlar": birlesik(x.values(), "k5_turlar")}
        return sonuc


def blok(k: Kosucu) -> None:
    ayar, lumoda = k.ayarlar()["K5"], k.kalibrasyon()["lumoda"]
    kal = _Olcumler(k, "kal", list(KURALLAR), (0,))
    t: pd.DataFrame = kalibrasyon.tablo([(ayar, kal.ozet(ad, 0)) for ad in KURALLAR], lumoda)
    i, tuttu = kalibrasyon.secim(t)
    secilen = list(KURALLAR)[i]
    k.gunluk(f"[sonradan] 2023'te seçilen kural: {secilen}; pay {'tuttu' if tuttu else 'TUTMADI'}")
    kurallar = list(dict.fromkeys((secilen, ONCEDEN_OLCULEN)))
    man = _Olcumler(k, "manset", kurallar, s.YOLLAR)
    yillar = sorted({p.bas.year for p in k.parcalar["manset"]})
    parca.yaz_json({
        "anahtar": k._json_anahtari("sonradan"),
        "secim": {"kural": secilen, "pay_tuttu": tuttu,
                  "tablo": [{"kural": ad, **r} for ad, r in zip(KURALLAR, t.replace(float("inf"), None).to_dict("records"))]},
        "manset": {ad: {yil: {y: man.ozet(ad, y, yil) for y in s.YOLLAR} for yil in yillar} for ad in kurallar},
        "planlar": {"kal": kal.planlar(), "manset": man.planlar()},
    }, k.dizin / "sonradan.json")

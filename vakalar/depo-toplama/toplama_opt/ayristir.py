"""Manşetten sonra koşan iki ek ölçüm. İkisi de ayar ya da manşet seçmez.

**Ayrıştırma.** `gelis.DOLU_ARABA`, K5'in seçilen ayarıyla: kazancın ne kadarı dolu arabadan ve kesim takviminden,
ne kadarı yakınlıktan ve yerel aramadan geliyor? 2023'te yol 0, manşet penceresinde yollar 0–4.

**Vardiya sonrası çalışma.** Saklanan `mesai_sonrasi_saat` yalnız son vardiya bittiğinde ya da sonra BAŞLAYAN turların
süresidir. K4 ve K5'in son dalgası bitişten bir dakika önce kapanır: o an başlayan tur vardiyadan sonra sürer ama
sayılmaz. Burada `PLANLAR`'ın turları yeniden ölçülür ve sayılır (`calisma`):

- `sonra_saat`: turların son vardiya bitişinden sonraya düşen kısmı; `once_baslayan`: bunun, bitişten önce başlamış
  turlardan geleni; `son_dalga`: bunun, bitişten bir dakika önce ya da sonra serbest kalan turlardan geleni (`serbest_dk`
  taşımayan planda `None`);
- `asim_saat`: turların, toplayıcının kendi vardiyasının bitişinden sonraya düşen kısmı.

Yeniden ölçüm saklananla aynı olmalıdır: K0, K4 ve K5'in plan özeti ve kırılımı `cikti/olcum`'dakiyle, yalın kesiminki
`cikti/sonradan`'dakiyle birebir karşılaştırılır; tutmazsa koşu durur.

**Seçim.** Kalibrasyonun bedeli vardiya sonrasını eski ölçüyle sayar. Bedel yalnız geç kuralının eşit saydığı adaylar
arasında karar verir; o adaylar 2023 yol 0'da yeni iki ölçüyle de fiyatlanır ve seçimin değişip değişmediği yazılır.

Ölçümler `cikti/ayristir/<anahtar>/<pencere>/<parça>/<plan>.json`, sonuç `cikti/ayristir.json`.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from perakende_veri.lojistik.toplama import vardiya_kadrosu

from . import kalibrasyon, olcu, parca
from . import sabitler as s
from .ayar import Ayar
from .gelis import DOLU_ARABA
from .girdi import son_vardiya_bitisi
from .kollar import KOLLAR, Kol
from .oncelik import KURALLAR

if TYPE_CHECKING:
    from .kosucu import Kosucu

DOLU = DOLU_ARABA.ad
PLANLAR = ("K0", "K4", "K5", "yalin_kesim", DOLU)
OLCULER = ("sonra_saat", "asim_saat")  # seçimin yeniden fiyatlandığı iki ölçü


@dataclass(frozen=True)
class Is:
    """Bir plan ve ölçülecek yolları. `gruplar`: saklanan gruplaması kullanılan kol."""
    ad: str
    kol: str
    ayar: Ayar
    yollar: tuple[int, ...]

    @property
    def planlayan(self) -> Kol:
        return {DOLU: DOLU_ARABA, **KURALLAR}.get(self.kol) or KOLLAR[self.kol]

    @property
    def gruplar(self) -> str:
        return "K5" if self.kol in KURALLAR else self.kol


# ---------------------------------------------------------------------------
# Ölçüm
# ---------------------------------------------------------------------------


def calisma(tur: pd.DataFrame, vardiya: pd.DataFrame, toplayici: pd.DataFrame) -> dict:
    """Modül belgesindeki toplanabilir saatler. `tur`: motorun tur tablosu, varsa planın `serbest_dk`'siyle."""
    hafta = tur.tarih.dt.dayofweek
    son = son_vardiya_bitisi(vardiya)[hafta.to_numpy()]
    kadro = vardiya_kadrosu(vardiya, toplayici).set_index(["haftanin_gunu", "toplayici_id"]).bit_dk
    kendi = kadro.reindex(pd.MultiIndex.from_arrays([hafta, tur.toplayici_id.astype(object)])).to_numpy(float)
    if np.isnan(kendi).any():
        raise ValueError("kadroda olmayan toplayıcı")
    bas, bit = tur.bas_dk.to_numpy(), tur.bit_dk.to_numpy()

    def sonrasi(sinir):
        return np.maximum(bit - np.maximum(bas, sinir), 0) / 60
    sonra = sonrasi(son)
    return {"sonra_saat": float(sonra.sum()), "once_baslayan": float(sonra[bas < son].sum()),
            "son_dalga": float(sonra[tur.serbest_dk.to_numpy() >= son - 1].sum()) if "serbest_dk" in tur else None,
            "asim_saat": float(sonrasi(kendi).sum())}


def topla(x: Sequence[Mapping]) -> dict:
    return {a: None if x[0][a] is None else float(sum(o[a] for o in x)) for a in x[0]}


def parca_isi(p: parca.Parca, isler: Sequence[Is], d: dict, dizin: Path, grup_dosyasi: Path, oku: parca.Oku) -> None:
    veri, g = parca.parca_girdisi(p, oku)
    gruplar = parca.GrupDefteri(grup_dosyasi)
    for i in isler:
        plan = parca.parca_plani(i.planlayan, i.ayar, p, g, d, gruplar.gruplayan(i.gruplar))
        if gruplar.kirli:
            raise RuntimeError(f"{p.ad} {i.ad}: saklanan gruplar eksik")
        pv = parca.plan_verisi(veri, plan, p, s.AYIRMA_SN)
        serbest = plan.drop_duplicates(["tarih", "tur_no"])[["tarih", "tur_no", "serbest_dk"]] if "serbest_dk" in plan else None
        kirilim, calisan = {}, {}
        for yol in i.yollar:
            a = olcu.ayrintili(plan, pv, yol)
            tur = a.tur if serbest is None else a.tur.merge(serbest, on=["tarih", "tur_no"], validate="1:1")
            kirilim[yol], calisan[yol] = a.kirilim, calisma(tur, g.vardiya, g.toplayici)
        parca.yaz_json({"plan": parca.plan_ozeti(plan), "satir": len(plan), "satir_ozeti": parca.satir_ozeti(plan),
                        "kirilim": kirilim, "calisma": calisan}, dizin / f"{i.ad}.json", girinti=None)


class _Olcumler:
    """Bir pencerede `isler`'in ölçümleri: eksikleri koşar, saklananları okur, bilinen planları denetler."""

    def __init__(self, k: Kosucu, pencere: str, isler: Sequence[Is]):
        self.k, self.pencere, self.isler = k, pencere, {i.ad: i for i in isler}
        kok = k.dizin / "ayristir" / k.ayristir_anahtari / pencere
        d, kuyruk = k.defter(pencere)["parcalar"], []
        for p in k.parcalar[pencere]:
            eksik = [i for i in isler if not (kok / p.ad / f"{i.ad}.json").exists()]
            if eksik:
                grup = k.dizin / "gruplar" / k.grup_anahtari / pencere / f"{p.ad}.npz"
                kuyruk.append((p.ad, d[p.ad]["online"], (parca_isi, p, eksik, {"parcalar": {p.ad: d[p.ad]}}, kok / p.ad, grup, k.oku)))
        k.gunluk(f"[ayristir] {pencere}: {', '.join(self.isler)}; " + (f"{len(kuyruk)} parçada eksik ölçüm" if kuyruk else "hepsi önbellekte"))
        if kuyruk:
            k._kos("ayristir", kuyruk)
        self.dosya = {ad: {p.ad: json.loads((kok / p.ad / f"{ad}.json").read_text(encoding="utf-8")) for p in k.parcalar[pencere]}
                      for ad in self.isler}
        for ad, i in self.isler.items():
            self._denetle(i, d)

    def _denetle(self, i: Is, d: dict) -> None:
        """Pencerenin her emir satırı planda bir kez; saklanan plan ve kırılımlar yeniden ölçülenle aynı."""
        x = self.dosya[i.ad]
        for a in ("satir", "satir_ozeti"):
            if (sum(o[a] for o in x.values()) - sum(p[a] for p in d.values())) % 2**64:
                raise RuntimeError(f"{self.pencere} {i.ad}: pencerenin emir satırları planda tam bir kez değil ({a})")
        for p in self.k.parcalar[self.pencere]:
            if i.kol in KOLLAR:
                eski = self.k._olcum(self.k._dizin(self.pencere, p) / parca.KolIsi(i.kol, i.ayar, ()).dosya)
                if eski["plan"] != x[p.ad]["plan"]:
                    raise RuntimeError(f"{self.pencere} {p.ad} {i.ad}: plan saklananla aynı değil")
            elif i.kol in KURALLAR:
                y = self.k.dizin / "sonradan" / self.k.sonradan_anahtari / self.pencere / p.ad / f"{i.kol}.json"
                eski = json.loads(y.read_text(encoding="utf-8"))
            else:
                continue
            for yol in i.yollar:
                if eski["olcum"][parca.olcum_adi(yol, s.AYIRMA_SN)] != x[p.ad]["kirilim"][str(yol)]:
                    raise RuntimeError(f"{self.pencere} {p.ad} {i.ad} yol {yol}: ölçüm saklananla aynı değil")

    def _sec(self, ad: str, alan: str, yol: int, yil: int | None) -> list[dict]:
        return [self.dosya[ad][p.ad][alan][str(yol)] for p in self.k.parcalar[self.pencere] if yil is None or p.bas.year == yil]

    def kirilim(self, ad: str, yil: int | None = None) -> dict[int, dict]:
        return {y: olcu.topla(self._sec(ad, "kirilim", y, yil)) for y in self.isler[ad].yollar}

    def calisma(self, ad: str, yil: int | None = None) -> dict[int, dict]:
        return {y: topla(self._sec(ad, "calisma", y, yil)) for y in self.isler[ad].yollar}

    def planlar(self) -> dict[str, dict]:
        def satirlar(x):
            return {"satir": sum(o["satir"] for o in x), "satir_ozeti": sum(o["satir_ozeti"] for o in x) % 2**64}
        return {"defter": satirlar(self.k.defter(self.pencere)["parcalar"].values())} | {ad: satirlar(x.values()) for ad, x in self.dosya.items()}


# ---------------------------------------------------------------------------
# Seçimin yeni ölçüyle denetimi
# ---------------------------------------------------------------------------


def adaylar(t: pd.DataFrame) -> list[int]:
    """`kalibrasyon.secim`'in bedelle karar verdiği satırlar: payı tutanlar, yoksa büyük oranı en az olanlar."""
    buyuk = np.maximum(t.oran_magaza.to_numpy(float), t.oran_online.to_numpy(float))
    tutan = buyuk <= s.GEC_PAYI
    return np.flatnonzero(tutan if tutan.any() else buyuk == buyuk.min()).tolist()


def yeniden_sec(t: pd.DataFrame, saatler: Mapping[int, Mapping]) -> dict:
    """Adayların iki yeni ölçüyle bedeli ve seçilen satır. `saatler`: aday satır -> `calisma`; tek adayda boş."""
    aday = adaylar(t)
    sonuc = {"aday": aday, "eski": {"konum": kalibrasyon.secim(t)[0], "bedel": [float(t.bedel[i]) for i in aday]}}
    for olcu_adi in OLCULER if len(aday) > 1 else ():
        bedel = t.bedel.to_numpy(float, copy=True)
        for i in aday:
            bedel[i] = t.saat[i] + (s.MESAI_KATI - 1) * saatler[i][olcu_adi]
        sonuc[olcu_adi] = {"konum": kalibrasyon.secim(t.assign(bedel=bedel))[0], "bedel": bedel[aday].tolist()}
    return sonuc


def blok(k: Kosucu) -> None:
    ayarlar, k5 = k.ayarlar(), k.ayarlar()["K5"]
    tablolar = {ad: pd.DataFrame(x["tablo"]) for ad, x in k.kalibrasyon()["kollar"].items() if ad != "K5"}
    tablolar["kural"] = pd.DataFrame(k._json("sonradan")["secim"]["tablo"])
    tablolar = {ad: t.fillna({"oran_magaza": np.inf, "oran_online": np.inf}) for ad, t in tablolar.items()}

    def is_(ad, yollar):
        kol = ad if ad in KOLLAR or ad in KURALLAR else DOLU
        return Is(ad, kol, ayarlar[ad] if ad in KOLLAR else k5, tuple(yollar))

    aday_isleri = {}  # (tablo, satır) -> iş; yalnız birden çok adayı olan tablolarda
    for ad, t in tablolar.items():
        if len(i := adaylar(t)) > 1:
            for j in i:
                aday_isleri[ad, j] = (Is(f"{ad}_{t.kimlik[j]}", ad, KOLLAR[ad].izgara()[j], (0,)) if ad in KOLLAR
                                      else Is(t.kural[j], t.kural[j] if t.kural[j] != "bugunku" else "K5", k5, (0,)))
    tek = {i.ad: i for i in [*(is_(ad, (0,)) for ad in PLANLAR), *aday_isleri.values()]}
    kal = _Olcumler(k, "kal", list(tek.values()))
    secim = {ad: yeniden_sec(t, {j: kal.calisma(i.ad)[0] for (x, j), i in aday_isleri.items() if x == ad}) for ad, t in tablolar.items()}
    for ad, x in secim.items():
        k.gunluk(f"[ayristir] {ad}: {len(x['aday'])} aday; seçim " + (
            "aynı" if all(x[o]["konum"] == x["eski"]["konum"] for o in OLCULER if o in x) else "DEĞİŞİYOR"))
    man = _Olcumler(k, "manset", [is_(ad, s.YOLLAR) for ad in PLANLAR])
    yillar = sorted({p.bas.year for p in k.parcalar["manset"]})
    parca.yaz_json({
        "anahtar": k._json_anahtari("ayristir"),
        "dolu_araba": {"kal": kal.kirilim(DOLU), "yillar": {yil: man.kirilim(DOLU, yil) for yil in yillar}},
        "calisma": {ad: {"kal": kal.calisma(ad), "yillar": {yil: man.calisma(ad, yil) for yil in yillar}} for ad in PLANLAR},
        "secim": secim,
        "planlar": {"kal": kal.planlar(), "manset": man.planlar()},
    }, k.dizin / "ayristir.json")

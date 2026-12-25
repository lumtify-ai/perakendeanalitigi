"""Hikâyenin sahnesi (gerçek bir şehrin faturası) ve geciken mağazaların payı. Hiçbir kol, sınır ya da ağ seçmez.

    cd vakalar/ag-tasarimi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m ag_opt.hikaye      # koşudan sonra, bir dakikadan kısa

**Sahnenin kuralı** sonuçlara bakmadan yazıldı: bir şehrin seferlerinin yarısından çoğunun malını Lumoda kamyonla gönderip yüke göre
kural (A2) parsiyele veriyorsa şehir adaydır; adaylardan yıllık kamyon bedeli adayların medyanına en yakın olan alınır, eşitlikte
alfabede önce gelen (`sahne`). Şehirlerin faturası `kosu.json`'dadır (`ayrinti`); burada onda olmayan üç şey ölçülür (`olc`, yol 0):
şehrin seferlerinden kaçının geçtiği, Ankara deposu açık ağın şehirlere bölünmüş bedeli, yeni geçen teslimatların mağazalara dağılımı.

`cikti/hikaye.json`'a yazılır; anahtarı ayrıntılarınkini ve bu modülü taşır. Koşucunun anahtarlarında bu modül yoktur.
"""

from __future__ import annotations

import statistics
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import pandas as pd
from perakende_veri.lojistik import ag
from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.olc import LojistikVeri, ag_olc

from . import ayrinti, girdi, isler, kosucu, tasima
from .altyapi import kod_ozeti, ozet, yaz_json

COGU = 0.5
_ALFABE = {h: i for i, h in enumerate("abcçdefgğhıijklmnoöprsştuüvyz")}


def anahtar(veri_kimligi: str | None = None) -> str:
    return ozet(kosucu.anahtarlar(veri_kimligi)["ayrinti"], kod_ozeti("ag_opt", ["hikaye"]))


def yaz(oku: isler.Oku = girdi.oku, pencereler: Mapping = kosucu.PENCERELER, dizin: Path = kosucu.CIKTI, veri_kimligi: str | None = None) -> None:
    """`yeni_teslimat` iki pencerede de vardır: geciken mağazalar kalibrasyonda seçildi, manşet döneminde ölçüldü. `magaza`:
    mağaza -> şehir."""
    d = {ad: olc(isler.pencere_verisi(oku, p), pd.date_range(*p)) for ad, p in pencereler.items()}
    yaz_json({"anahtar": anahtar(veri_kimligi), "manset": d["manset"], "kal": {"yeni_teslimat": d["kal"]["yeni_teslimat"]},
              "magaza": ayrinti._sehir(oku()).to_dict()}, dizin / "hikaye.json")


# ---------------------------------------------------------------------------
# Ölçü
# ---------------------------------------------------------------------------


def olc(veri: LojistikVeri, gunler: pd.DatetimeIndex) -> dict:
    """`gecen_sefer_pay`: şehir -> seferlerinden geçenlerin payı (bütün malın kamyonla gittiği planın seferleri).
    `yeni_teslimat`: mağaza -> pencerede yeni geçen teslimat. `ankara_depo`: `_ankara_depo`."""
    hep = _olc(veri, gunler, tasima.secilen(frozenset())).rota
    a0, a2 = (ayrinti._mal(_olc(veri, gunler, k).rota, veri) for k in (tasima.lumoda, tasima.yuke_gore(veri.tablolar)))
    yeni = ~a0.parsiyel & a2.parsiyel
    # bir seferin malı hep birlikte geçer: sefer tek şehre gider, kural seferi bölmez
    sefer = hep.durak.assign(gecen=hep.durak.teslimat_id.map(yeni), sehir=hep.durak.hedef.map(ayrinti._sehir(veri)))
    sefer = sefer.groupby(tasima.SEFER).agg(sehir=("sehir", "first"), gecen=("gecen", "any"))
    return {"gecen_sefer_pay": sefer.groupby("sehir").gecen.mean().to_dict(),
            "yeni_teslimat": a0.hedef[yeni].value_counts().sort_index().to_dict(), "ankara_depo": _ankara_depo(veri, gunler)}


def _olc(veri: LojistikVeri, gunler: pd.DatetimeIndex, kural: tasima.Kural, tesis: Sequence[str] = ()) -> ag.AgOlcumu:
    with tasima.uygula(kural):
        return ag_olc([ag.GEBZE, *tesis], veri, 0, None, gunler)


def _ankara_depo(veri: LojistikVeri, gunler: pd.DatetimeIndex) -> dict[str, dict]:
    """Ankara deposu açıkken (A5, hızlı atama) şehir -> yıllık son ayak, ana hat, elden geçirme. Ana hat, depodan geçen malın
    paletine bölünür. `tesis`: şehrin mağazalarını besleyenler; `gun`, `gun_a0`: hedef günleri, orada ve bugün."""
    o = _olc(veri, gunler, tasima.yuke_gore(veri.tablolar), ["ANKARA"])
    a, yil, t = o.tesis.set_index("tesis_id"), 365 / len(gunler), veri.tablolar["teslimat"].set_index("teslimat_id")
    d = o.teslimat.merge(ayrinti._mal(o.rota, veri)[["tl"]], left_on="teslimat_id", right_index=True)
    d = d.assign(sehir=d.hedef.map(ayrinti._sehir(veri)), gun_a0=d.teslimat_id.map((t.varis_tarihi - t.tarih).dt.days),
                 **{k: d.palet * d.tesis_id.map(a[k] / a.palet) for k in ("ana_hat_tl", "el_degistirme_tl")})
    return {ad: {"tesis": sorted(set(x.tesis_id)), "gun": sorted(set(x.hedef_gun_sayisi)), "gun_a0": sorted(set(x.gun_a0)),
                 "palet": x.palet.sum() * yil, "son_ayak_tl": x.tl.sum() * yil,
                 **{k: x[k].sum() * yil for k in ("ana_hat_tl", "el_degistirme_tl")}} for ad, x in d.groupby("sehir")}


# ---------------------------------------------------------------------------
# Sahne
# ---------------------------------------------------------------------------


def sira(ad: str) -> list[int]:
    """Türk alfabesine göre sıralama anahtarı."""
    return [_ALFABE.get(h, len(_ALFABE)) for h in ad.replace("I", "ı").replace("İ", "i").lower()]


def sahne(sehirler: Sequence[Mapping], olculen: Mapping) -> dict | None:
    """Seçilen şehir, ortanca seferi, bugünkü ve yüke göre yıllık faturası, Ankara deposu açılsa faturası ve günü. `sehirler`
    `ayrinti`'nın, `olculen` `olc`'nindir. Hiçbir şehir aday değilse `None`: kural gevşetilmez."""
    aday = sorted((x for x in sehirler if olculen["gecen_sefer_pay"][x["sehir"]] > COGU), key=lambda x: sira(x["sehir"]))
    if not aday:
        return None
    medyan = statistics.median(x["hep_kamyon_tl"] for x in aday)
    x = min(aday, key=lambda x: round(abs(x["hep_kamyon_tl"] - medyan), 6))  # `min` eşitlikte ilkini, yani alfabede önce geleni alır
    sefer, depo = x["ortanca_sefer"], olculen["ankara_depo"][x["sehir"]]
    kalem = {k: depo[k] for k in ("son_ayak_tl", "ana_hat_tl", "el_degistirme_tl")}
    return {"aday": [y["sehir"] for y in aday], "medyan_tl": medyan, "gecen_sefer_pay": olculen["gecen_sefer_pay"][x["sehir"]],
            **{k: x[k] for k in ("sehir", "magaza", "sefer", "hep_kamyon_tl", "a0_tl", "a2_tl", "a2_parsiyel_palet_pay", "palet_doluluk")},
            "yillik_palet": x["palet"], "magaza_km": x["km"],
            **{k: sefer[k] for k in ("tarih", "durak", "palet", "km", "arac_tipi", "kiralik", "sure_dk", "kamyon_tl", "parsiyel_tl")},
            "doluluk": sefer["palet"] / ls.ARAC_TIPLERI[sefer["arac_tipi"]][0],
            "a5_kalem": kalem, "a5_tl": sum(kalem.values()), "tesis": depo["tesis"], "gun_a0": depo["gun_a0"], "gun_a5": depo["gun"]}


if __name__ == "__main__":
    yaz()
    print(f"{kosucu.CIKTI / 'hikaye.json'} yazıldı", file=sys.stderr)

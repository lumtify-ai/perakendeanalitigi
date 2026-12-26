"""Aynı mal ölçümünün koşucusu (`ayni_mal`); `olc`'tan sonra koşar, `kosu.json`'u ve anahtarlarını değiştirmez.

    cd vakalar/ag-tasarimi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m ag_opt.ayni_mal_kosucu --deneme   # iki ay, yol 0: beş dakika
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m ag_opt.ayni_mal_kosucu            # 81 koşu, dört saate yakın

Her yolda önce A0 motorun kendisiyle koşar ve sürekli siparişleri saklanır; sonra Ankara ve Adana'nın iki ataması, "hepsi 1 gün"
ve "geciken mağazalar" o siparişlerle koşar. Yol 0'da A0 kendi siparişleriyle de koşar: bütün tabloları motorunkiyle aynı
olmalıdır. En son "hepsi 1 gün" motorun kendi kuralıyla koşar: iki ölçümün farkı ürün grubuna ayrılır. A5'in günleri A4'ünkidir,
A2'ninkiler A0'ınki; koşuları paylaşırlar.

Koşulan her şey ölçümden önce kurulur ve denenir. İş başına bir dosya vardır (`cikti/ayni_mal/<anahtar>/`), öldürülen koşu aynı
komutla sürer; işler tek işçide sırayla koşar, çünkü sonrakiler A0'ın dosyasını okur. Sonuç `cikti/ayni_mal.json`'dadır: farklar A0'a
göre, yıllık, yol yol (`topla.satis_tablosu`), bütün ürünler ile devamlı ve sezonluk ayrı; ağların A2'ye göre neti ve beraberliği
manşetin fonksiyonlarıyla ve aynı ölçülmüş taşıma maliyetiyle (`topla.karsilastir`, `secim.berabere`). A1 ile A3'ün günleri
A0'ınkidir, satış farkları sıfırdır, burada yokturlar.

Koşu sürerken bu dosya DEĞİŞTİRİLMEZ: "kod değişti" denetimi onu kapsamaz, sonucun anahtarı ise en sonda diskten hesaplanır.
Option başına farkların dilimleri (`topla.yillar`) koşu kayıtlarının içindedir ama anahtarlarında yoktur: dilimler değişirse
`cikti/ayni_mal/` silinir. Kayıtların yolunu, imzasını ve option toplamlarını `rapor.py`'nin KORUNUM bölümü denetler.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import altyapi, ayni_mal, isler, kosucu, topla
from . import sabitler as s
from .altyapi import kod_ozeti, oku_json, ozet, yaz_json
from .satis_isi import Vektor

OYNATILAN = ("A4_hiz", "A4_maliyet", "A6_hiz", "A6_maliyet", "bir_gun", "geciken")
AYNI_GUN = {"A2": "A0", "A5_hiz": "A4_hiz", "A5_maliyet": "A4_maliyet"}  # günleri aynı kol -> koşusu
AGLAR = ("A2", "A4_hiz", "A4_maliyet", "A5_hiz", "A5_maliyet", "A6_hiz", "A6_maliyet")
KENDI, MOTOR = "A0_kendi", "bir_gun_motor"
GRUPLAR = {"toplam": None, "devamli": ayni_mal.GRUPLAR[0], "sezonluk": ayni_mal.GRUPLAR[1]}


@dataclass(frozen=True)
class Kapsam:
    """`pencere`: satışın ölçüldüğü günler; `maliyet`: taşıma maliyetinin penceresi (`kosucu.PENCERELER`)."""

    maliyet: str
    pencere: tuple[str, str]
    yollar: tuple[int, ...]
    dizin: Path


TAM = Kapsam("manset", s.MANSET, s.YOLLAR, kosucu.CIKTI)
# Yalnız kalibrasyon yılından iki ay: koşuyu dener, sonucu bir şey söylemez
DENEME = Kapsam("kal", (s.KAL[0], "2023-02-26"), (0,), kosucu.CIKTI / "ayni_mal_deneme")


def anahtar(k: kosucu.Kosucu) -> str:
    """Koşuların anahtarı: satış kodu ve `ayni_mal`. Bu modül yalnız sonucun anahtarındadır."""
    return ozet(k.anahtarlar["satis"], kod_ozeti("ag_opt", ["ayni_mal"]))


def sonuc_anahtari(k: kosucu.Kosucu) -> str:
    return ozet(anahtar(k), k.anahtarlar["kosu"], kod_ozeti("ag_opt", ["ayni_mal_kosucu"]))


def vektorler(k: kosucu.Kosucu) -> dict[str, Vektor]:
    """Koşulacak günler, manşetinkiler; koşulamayan gün ya da günleri ayrışmış ortak kol burada hata verir."""
    secilen = k.kalibrasyon()["secilen"]
    v = {ad: x for ad, (x, _) in kosucu.satis_istekleri(kosucu.gun_vektorleri(k, secilen), secilen["geciken"]).items()}
    if farkli := [ad for ad, asil in AYNI_GUN.items() if v[ad] != v[asil]]:
        raise RuntimeError(f"günleri aynı olması gereken kollar ayrışmış: {farkli}")
    return {ad: v[ad] for ad in ("A0", *OYNATILAN)} | {KENDI: v["A0"], MOTOR: v["bir_gun"]}


def isleri(k: kosucu.Kosucu, kapsam: Kapsam) -> dict[tuple[str, int], dict]:
    """(koşu, yol) -> `ayni_mal.is_`'in girdileri, koşulacakları sırayla. Motorun koşuları manşetin saklanan satış kaydıyla
    karşılaştırılır; manşette kaydı olmayan koşu `FileNotFoundError`."""
    v, son = vektorler(k), kapsam.pencere[1]
    dizin = kapsam.dizin / "ayni_mal" / anahtar(k) / son

    def is_(ad: str, yol: int, **ek) -> tuple[tuple[str, int], dict]:
        return (ad, yol), dict(v=v[ad], son_gun=son, yol=yol, dilimler=topla.yillar(kapsam.pencere),
                               hedef=dizin / f"{ad}_{v[ad].kimlik}_y{yol}.json", **ek)

    def kayitli(ad: str, yol: int) -> Path | None:
        y = k._satis_yolu(kapsam.maliyet, v[ad], yol)
        if not y.exists() and kapsam.maliyet == "manset":
            raise FileNotFoundError(f"{y} yok: önce `manset` bloğu")
        return y if y.exists() else None

    liste = []
    for yol in kapsam.yollar:
        a0 = is_("A0", yol, kayitli=kayitli("A0", yol))
        liste += [a0, *([is_(KENDI, yol, a0=a0[1]["hedef"], esit=True)] if yol == 0 else []),
                  *(is_(ad, yol, a0=a0[1]["hedef"]) for ad in OYNATILAN)]
    return dict(liste + [is_(MOTOR, yol, kayitli=kayitli(MOTOR, yol)) for yol in kapsam.yollar])


def _calistir(islev: Callable, girdiler: Mapping) -> None:
    islev(**girdiler)


def olc(k: kosucu.Kosucu, kapsam: Kapsam, gunluk: Callable[[str], None], islev: Callable = ayni_mal.is_, isci: int = 1) -> dict[tuple[str, int], dict]:
    """Eksik koşuları yapar. `isci`: 1, ya da testlerde 0 (bu süreçte); daha çoğu A0'dan önce onu okuyanı koşabilirdi."""
    if isci > 1:
        raise ValueError("işler sırayla koşar")
    liste, once = isleri(k, kapsam), anahtar(k)
    eksik = [(f"{ad}_y{yol}", _calistir, (islev, x)) for (ad, yol), x in liste.items() if not x["hedef"].exists()]
    gunluk(f"[aynı mal] {len(liste)} koşu geçerli, {len(eksik)} eksik; {len({x['v'] for x in liste.values()})} ayrı vektör, "
           f"{len(kapsam.yollar)} yol; anahtar {once}; boş bellek {altyapi.bos_bellek_gb():.1f} GB")
    if eksik:
        altyapi.havuzda("aynı mal", eksik, isci, gunluk)
    if anahtar(kosucu.Kosucu(k.dizin, veri_kimligi=k.veri_kimligi)) != once:
        raise RuntimeError("kod ya da veri koşu sürerken değişti; koşuyu yeniden başlatın")
    return liste


def topla_(k: kosucu.Kosucu, kapsam: Kapsam, liste: Mapping[tuple[str, int], Mapping]) -> dict:
    """Saklanan koşulardan `ayni_mal.json`."""
    kayit: dict[str, dict[int, dict]] = {}
    for (ad, yol), x in liste.items():
        kayit.setdefault(ad, {})[yol] = oku_json(x["hedef"])
    kayit |= {ad: kayit[asil] for ad, asil in AYNI_GUN.items()}

    def tablolar(ad: str) -> dict[str, dict]:
        sonuc = {}
        for g, secim in GRUPLAR.items():
            a, b = ({y: ayni_mal.grup(x, secim) for y, x in kayit[i].items() if y in kayit[ad]} for i in (ad, "A0"))
            t = sonuc[g] = topla.satis_tablosu(a, b, kapsam.pencere)
            bugun = topla.satis_tablosu(b, b, kapsam.pencere)["yillik"]
            t["sevk_adet_farki"] = topla.dagilim({y: t["yillik"][y]["sevk_adet"] - bugun[y]["sevk_adet"] for y in a})
        return sonuc

    satislar = {ad: tablolar(ad) for ad in ("A0", *AGLAR, "bir_gun", "geciken", MOTOR)}
    o, yil_gun = _olcumler(k, kapsam)
    toplam = {ad: satislar[ad]["toplam"] for ad in AGLAR}
    net = {ad: topla.netler(o[ad], toplam[ad]) for ad in AGLAR}
    return {"kapsam": {"pencere": kapsam.pencere, "yillar": topla.yillar(kapsam.pencere), "yollar": kapsam.yollar, "maliyet": kapsam.maliyet},
            "denetim": {"kendi_siparisiyle_ayni": [y for ad, y in liste if ad == KENDI], "satis_kaydiyla_ayni": [f"{ad}_y{y}" for (ad, y), x in liste.items() if x.get("kayitli")]},
            "surekli_siparis": {y: {"siparis": len(x["siparis"]), "adet": sum(sum(i["adetler"]) for i in x["siparis"])} for y, x in kayit["A0"].items()},
            "satis": satislar, "net": net,
            "karsilastirma": {ad: topla.karsilastir(ad, "A2", o, net, toplam, yil_gun, kapsam.pencere) for ad in AGLAR[1:]},
            "devamli_option_farki": {ad: _option_farki(kayit[ad], kayit["A0"]) for ad in ("bir_gun", MOTOR)}}


def _olcumler(k: kosucu.Kosucu, kapsam: Kapsam) -> tuple[dict, dict]:
    """Ağların saklanan taşıma ölçümleri ve yıllık günleri; manşette maliyet `kosu.json`'unkidir."""
    secilen = k.kalibrasyon()["secilen"]
    liste = [(ad, yol, kosucu.ag_isi(ad, yol, secilen)) for ad in AGLAR for yol in kapsam.yollar]
    o = kosucu._grupla(liste, k.oku_olcum(kapsam.maliyet, [i for *_, i in liste]))
    if kapsam.maliyet == "manset":
        kosu = k.oku_blok("kosu", "olc")["kollar"]
        for ad, x in o.items():
            if any(kosu[ad]["maliyet"]["ozet"][str(yol)]["yillik_tl"] != z.ozet["yillik_tl"] for yol, z in x.items()):
                raise RuntimeError(f"{ad}: saklanan ölçümün maliyeti kosu.json'unkiyle aynı değil")
    pencere = k.pencereler[kapsam.maliyet]
    teslimat = isler.pencere_verisi(k.oku, pencere).tablolar["teslimat"]
    return o, {ad: topla.yil_gunleri(x[kapsam.yollar[0]], teslimat, pencere) for ad, x in o.items()}


def _option_farki(kol: Mapping[int, Mapping], bugun: Mapping[int, Mapping]) -> dict[str, dict[int, list[float]]]:
    """Devamlı option -> yol -> her yıllık dilimde A0'a göre brüt kâr farkı, dilimin toplamı."""
    sonuc: dict[str, dict[int, list[float]]] = {}
    for yol, x in kol.items():
        a, b = (pd.DataFrame(i["devamli_option"]).set_index("option_id") for i in (x, bugun[yol]))
        for option, satir in (a - b).iterrows():
            sonuc.setdefault(option, {})[yol] = satir.tolist()
    return sonuc


def kos(k: kosucu.Kosucu, kapsam: Kapsam, gunluk: Callable[[str], None], islev: Callable = ayni_mal.is_, isci: int = 1) -> None:
    """Koşar, toplar, yazar. Girdisi olan `kosu.json` taze değilse hiçbir şey koşmaz."""
    k.oku_blok("kosu", "olc")
    _olcumler(k, kapsam)
    liste = olc(k, kapsam, gunluk, islev, isci)
    yaz_json({"anahtar": sonuc_anahtari(k), "kosu_anahtari": k.anahtarlar["kosu"], **topla_(k, kapsam, liste)}, kapsam.dizin / "ayni_mal.json")
    gunluk("[aynı mal] ayni_mal.json yazıldı")


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="python -m ag_opt.ayni_mal_kosucu", description=__doc__.split("\n")[0])
    a.add_argument("--deneme", action="store_true", help="kalibrasyon yılından iki ay, yol 0")
    kapsam = DENEME if a.parse_args(argv).deneme else TAM
    gunluk, bas = altyapi.Gunluk(kapsam.dizin / "ayni_mal.log"), time.time()
    k = kosucu.Kosucu()
    gunluk(f"aynı mal: {kapsam.pencere[0]} – {kapsam.pencere[1]}; pid {os.getpid()}; kosu {k.anahtarlar['kosu']}")
    try:
        kos(k, kapsam, gunluk)
    except Exception as e:
        gunluk(f"[aynı mal] HATA: {type(e).__name__}: {e}\n{traceback.format_exc()}koşu durdu")
        return 1
    gunluk(f"[aynı mal] bitti: {(time.time() - bas) / 60:.1f} dk")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Koşucu: kolları ölçer, saklar; K'yı ve manşet kolu seçer, `kosu.json`'u toplar.

    cd vakalar/iade-kolileme
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m iade_opt.kosucu kalibre manset yerlesim olc

Bloklar, bu sırayla:

- `kalibre`: kalibrasyon penceresi, yol 0. İ0–İ3 ve İ4'ün bütün K ızgarası → `cikti/kalibrasyon.json`: seçilen K, seçilen
  manşet kol, ayırma açık koliyle artsaydı seçilecek K (bilgi). Seçimden sonra, o K ile, büyük koli kontrolleri (`BUYUK`):
  yazılır, seçime girmez. Manşet döneminin iadelerini görmez.
- `manset`: önce İ0; yayımlanan kaydın toplamını vermezse koşu durur. Sonra bütün kollar seçilen K ile, İ4 ızgaranın ve
  duyarlılığın bütün K'larıyla, bir kez de yolların ayıklama saati.
- `yerlesim`: Depo Yerleşimi'nin Y2 dizilişi (`yerlesim_y2`) kurulur, İ0–İ4 ve büyük koli kontrolleri o dizilişte ölçülür.
- `olc`: ölçmez; saklananları toplar → `cikti/kosu.json`.

**Saklama.** Kol, K, pencere ve yerleşim başına bir dosya: `cikti/olcum/<anahtar>/<pencere>/<yerlesim>/<kol>_K<k>.json`
(`olcu.Olcum`; K'sı olmayan kolda `<kol>.json`). Anahtar kol ve ölçü kodunun, motorun ve verinin özetidir (`anahtarlar`):
biri değişince eski dosyalar okunmaz. Dosyalar geçici adla yazılıp yerine konur; öldürülen koşu aynı komutla kaldığı
yerden sürer. Hata koşuyu durdurur: günlüğe yazılır, çıkış kodu 1. Süreç havuzu, günlük ve özetler yan vakanındır
(`toplama_opt.kosucu`).
"""

from __future__ import annotations

import argparse
import dataclasses
import functools
import json
import os
import sys
import time
import traceback
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import pandas as pd
from perakende_veri.lojistik.olc import LojistikVeri
from perakende_veri.lojistik.sabitler import ARABA_HACMI_DM3, CIKTI_DIZINI, KOLI_KAPAMA_SN, YURUME_HIZI
from perakende_veri.lojistik.tablolar import KATMAN_SURUMU
from toplama_opt import kosucu as tk
from toplama_opt.parca import yaz_json, yerine_koy
from yerlesim_opt import kosucu as yk

from . import girdi, kollar, olcu, secim, yerlesim_y2
from . import sabitler as s
from .kollar import KOLLAR
from .olcu import Olcum, toplam

CIKTI = Path(__file__).resolve().parents[1] / "cikti"
ISCI = 4
PENCERELER = {"kal": s.KAL, "manset": s.MANSET}
TABLOLAR = ("iade_gelis", "urun_fizik", "koli_tipi", "depo_lokasyon", "yerlesim")  # kolların ve `iade_olc`'nin okuduğu
MERDIVEN = ("I0", *secim.KOL_ADAYLARI)
BUYUK = tuple(f"{ad}_buyuk" for ad in MERDIVEN)  # merdiven, Büyük koliyle: her pencerede ve yerleşimde ölçülür, aday değildir
_MOTOR = ("olc", "iade", "gizli", "rastgele", "depo", "sabitler")
PARAMETRELER = ("KAL", "MANSET", "K_IZGARA", "K_DUYARLILIK", "YOGUNLUK_GUN", "AYIRMA_SN", "ARAMA_SN", "ARTAN_AYIRMA",
                "KAPAMA_DOGRUDAN_SN", "DURAK_SN", "BERABERE_PAY")

Yer = tuple[str, int | None]  # kol, K


def anahtarlar(veri_kimligi: str | None = None) -> dict[str, str]:
    """Tazelik anahtarları: saklanan ölçümler (`olcum`), Y2 dizilişi (`y2`), `kalibrasyon.json` ve `kosu.json`. `veri_kimligi`
    verilmezse katmanın `meta.json`'udur."""
    olcum = tk._birlesik(tk._ozet("iade_opt", [*s.KOL_MODULLERI, "olcu"]), tk._ozet("perakende_veri.lojistik", _MOTOR),
                         tk.anahtarlar(veri_kimligi)["veri"])
    y2 = tk._birlesik(yk.anahtarlar(veri_kimligi)["yerlesim"], tk._ozet("iade_opt", ["yerlesim_y2"]))
    kalibrasyon = tk._birlesik(olcum, tk._ozet("iade_opt", ["secim", "kosucu"]))
    return {"olcum": olcum, "y2": y2, "kalibrasyon": kalibrasyon, "kosu": tk._birlesik(kalibrasyon, y2)}


# ---------------------------------------------------------------------------
# İşler (işçi süreçte)
# ---------------------------------------------------------------------------


def oku(dizin: Path = CIKTI_DIZINI) -> LojistikVeri:
    """Yayımlanan katmandan yalnız `TABLOLAR`; bütün katman işçi başına 2,3 GB tutardı."""
    meta = json.loads((Path(dizin) / "meta.json").read_text(encoding="utf-8"))
    if meta["katman_surumu"] != KATMAN_SURUMU:
        raise ValueError(f"katman sürümü {meta['katman_surumu']}, beklenen {KATMAN_SURUMU}")
    return LojistikVeri({ad: pd.read_parquet(Path(dizin) / "parquet" / f"{ad}.parquet") for ad in TABLOLAR}, int(meta["tohum"]))


def yayimlanan(pencere) -> float:
    """Yayımlanan kayıtta (yol 0) penceredeki iade işçiliği, saat."""
    t = pd.read_parquet(CIKTI_DIZINI / "parquet" / "iade_isleme_gerceklesen.parquet", columns=["tarih", "iscilik_sn"])
    return float(t.iscilik_sn[t.tarih.between(*map(pd.Timestamp, pencere))].sum() / 3600)


@functools.lru_cache(maxsize=1)
def _girdi(oku: Callable[[], LojistikVeri], pencere: tuple[str, str], yerlesim: Path | None
           ) -> tuple[LojistikVeri, girdi.Girdi, pd.DatetimeIndex]:
    """Tablolar, verinin başından pencerenin sonuna iadeler, ölçülecek günler. Pencereden sonraki iadeler burada düşer."""
    gunler = pd.date_range(*pencere)
    veri = oku()
    gelis = veri.tablolar["iade_gelis"]
    gelis = gelis[gelis.tarih <= gunler[-1]].reset_index(drop=True)
    veri = dataclasses.replace(veri, tablolar=veri.tablolar | {"iade_gelis": gelis})
    g = girdi.hazirla(veri, pd.date_range(gelis.tarih.min(), gunler[-1]), None if yerlesim is None else pd.read_parquet(yerlesim))
    return veri, g, gunler


def olcum_isi(oku, pencere, yerlesim: Path | None, kol: str, K: int | None, hedef: Path) -> None:
    veri, g, gunler = _girdi(oku, pencere, yerlesim)
    yaz_json(dataclasses.asdict(olcu.olc(KOLLAR[kol], veri, g, K, gunler)), hedef)


def isleme_isi(oku, pencere, hedef: Path) -> None:
    """Yol -> ayıklama saati. Plana bağlı değildir (`olcu.isleme_yollar`); İ2'nin planıyla ölçülür."""
    veri, g, gunler = _girdi(oku, pencere, None)
    g = dataclasses.replace(g, iade=g.iade[g.iade.tarih >= gunler[0]].reset_index(drop=True))
    yaz_json(olcu.isleme_yollar(veri, kollar.plan(KOLLAR["I2"], g), gunler), hedef)


def y2_isi(kur, oku, pencere, hedef: Path) -> None:
    """Dizilişin tablosu (`.parquet`) ve künyesi (`.json`, en son yazılır: varsa iş bitmiştir)."""
    d, kunye = kur(pencere)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_name(f"{hedef.name}.{os.getpid()}.tmp")
    yerlesim_y2.uzat(oku().tablolar["yerlesim"], d).to_parquet(gecici, index=False)
    yerine_koy(gecici, hedef)
    yaz_json(kunye, hedef.with_suffix(".json"))


# ---------------------------------------------------------------------------
# Koşucu
# ---------------------------------------------------------------------------


def _oku_json(y: Path) -> dict:
    return json.loads(y.read_text(encoding="utf-8"))


class Kosucu:
    """`isci` 0 ise işler bu süreçte koşar (testler). `oku` katmanı, `y2` başka dizilişi, `yayim` İ0'ın pencerede vermesi
    gereken saati verir; `yayim` `None` ise karşılaştırılmaz."""

    def __init__(self, dizin: Path = CIKTI, isci: int = ISCI, oku: Callable[[], LojistikVeri] = oku,
                 y2: Callable = yerlesim_y2.kur, yayim: Callable | None = yayimlanan, veri_kimligi: str | None = None,
                 pencereler: dict | None = None, gunluk: Callable[[str], None] = lambda metin: None):
        self.dizin, self.isci, self.oku, self.y2, self.yayim, self.gunluk = Path(dizin), isci, oku, y2, yayim, gunluk
        self.pencereler, self.veri_kimligi = pencereler or PENCERELER, veri_kimligi
        self.anahtarlar = anahtarlar(veri_kimligi)

    def tazelik(self) -> None:
        """Kod ya da veri koşu başladıktan sonra değiştiyse durur: işçiler modülleri diskten yeniden okur, sonuçları eski
        anahtarın altına yazılırdı."""
        if anahtarlar(self.veri_kimligi) != self.anahtarlar:
            raise RuntimeError("kod ya da veri koşu sürerken değişti; koşuyu yeniden başlatın")

    def kos(self, blok: str, isler: Sequence[tuple[Path, Callable, tuple]]) -> None:
        """(bitince var olan dosya, işlev, girdileri): dosyası olmayan işleri yan vakanın havuzunda koşar."""
        self.tazelik()
        eksik = [(y.stem, 1.0, (f, *girdiler)) for y, f, girdiler in isler if not y.exists()]
        self.gunluk(f"[{blok}] {len(isler)} iş, {len(eksik)} eksik")
        if eksik:
            tk.Kosucu._kos(self, blok, eksik)  # `self`'ten yalnız `isci` ve `gunluk`'ü okur
            self.tazelik()

    # --- ölçümler ---

    @property
    def y2_tablosu(self) -> Path:
        return self.dizin / "yerlesim" / f"y2-{self.anahtarlar['y2']}.parquet"

    def _dosya(self, pencere: str, ad: str, y2: bool = False) -> Path:
        return self.dizin / "olcum" / self.anahtarlar["olcum"] / pencere / (self.y2_tablosu.stem if y2 else "lumoda") / f"{ad}.json"

    def _olcum_dosyasi(self, pencere: str, yer: Yer, y2: bool) -> Path:
        kol, K = yer
        return self._dosya(pencere, f"{kol}_K{K}" if KOLLAR[kol].bolgeli else kol, y2)

    def olc(self, blok: str, pencere: str, yerler: Sequence[Yer], y2: bool = False) -> dict[Yer, Olcum]:
        """Eksikleri ölçer, hepsini okur."""
        self.kos(blok, list({y: (y, olcum_isi, (self.oku, self.pencereler[pencere], self.y2_tablosu if y2 else None, *yer, y))
                             for yer in yerler for y in [self._olcum_dosyasi(pencere, yer, y2)]}.values()))
        return self.oku_olcum(pencere, yerler, y2)

    def oku_olcum(self, pencere: str, yerler: Sequence[Yer], y2: bool = False) -> dict[Yer, Olcum]:
        """Saklanan ölçümler; olmayan `FileNotFoundError`."""
        return {yer: Olcum(**_oku_json(self._olcum_dosyasi(pencere, yer, y2))) for yer in yerler}

    # --- blokların dosyaları ---

    def yaz(self, ad: str, d: dict) -> None:
        self.tazelik()
        yaz_json({"anahtar": self.anahtarlar[ad], **d}, self.dizin / f"{ad}.json")

    def kalibrasyon(self) -> dict:
        """`cikti/kalibrasyon.json`; yoksa `FileNotFoundError`, başka kodla ya da veriyle yazılmışsa `ValueError`."""
        y = self.dizin / "kalibrasyon.json"
        if not y.exists():
            raise FileNotFoundError(f"{y} yok: önce `kalibre` bloğu")
        if (d := _oku_json(y))["anahtar"] != self.anahtarlar["kalibrasyon"]:
            raise ValueError(f"{y} başka kodla ya da veriyle yazılmış: `kalibre` yeniden koşulmalı")
        return d


# ---------------------------------------------------------------------------
# Bloklar
# ---------------------------------------------------------------------------


def _yerlesim_yerleri(K: int) -> list[Yer]:
    return [(ad, K) for ad in (*MERDIVEN, *BUYUK)]


def _bulma(o: Mapping[str, Olcum]) -> dict[str, float | None]:
    """Büyük koli ve arabanın (İ2_buyuk) üstünlüğü, ürünü kolide bulmak adet başına kaç saniye uzarsa biter."""
    return {ad: olcu.bulma_basabas(o["I2_buyuk"], o[ad]) for ad in ("I4", "I2", "I1")}


def _k_yerleri() -> list[Yer]:
    return [("I4", K) for K in (*s.K_IZGARA, *s.K_DUYARLILIK)]


def _yayim_denetle(k: Kosucu, i0: Olcum) -> dict | None:
    if k.yayim is None:
        return None
    x = {"saat": toplam(i0), "yayimlanan": k.yayim(k.pencereler["manset"])}
    if abs(x["saat"] - x["yayimlanan"]) > 1e-9 * x["yayimlanan"]:
        raise RuntimeError(f"İ0'ın toplamı {x['saat']} saat, yayımlanan kaydınki {x['yayimlanan']}")
    return x


def blok_kalibre(k: Kosucu) -> None:
    izgara = [("I4", K) for K in s.K_IZGARA]
    o = k.olc("kalibre", "kal", [*((ad, None) for ad in MERDIVEN if ad != "I4"), *izgara])
    K_toplam = {K: toplam(o[ad, K]) for ad, K in izgara}
    K_artan = {K: toplam(o[ad, K], ayirma_sn=secim.artan_ayirma_sn(o[ad, K])) for ad, K in izgara}
    K = secim.k_sec(K_toplam)
    toplamlar = {ad: toplam(o[ad, K if ad == "I4" else None]) for ad in MERDIVEN}
    secilen = {"K": K, "kol": secim.kol_sec(toplamlar), "K_artan": secim.k_sec(K_artan)}
    kontrol = {ad: x for (ad, _), x in k.olc("kalibre büyük", "kal", [(ad, K) for ad in BUYUK]).items()}
    k.yaz("kalibrasyon", {"pencere": k.pencereler["kal"], "secilen": secilen, "toplam": toplamlar, "K_toplam": K_toplam,
                          "K_artan_toplam": K_artan, "kollar": {ad: dataclasses.asdict(x) for (ad, _), x in o.items() if ad != "I4"},
                          "K": {K: dataclasses.asdict(o[ad, K]) for ad, K in izgara},
                          "kontrol": {ad: dataclasses.asdict(x) for ad, x in kontrol.items()},
                          "kontrol_toplam": {ad: toplam(x) for ad, x in kontrol.items()}})
    k.gunluk(f"[kalibre] K = {K} (artan ayırmada {secilen['K_artan']}); manşet kol {secilen['kol']}; "
             + ", ".join(f"{ad} {t:.1f}" for ad, t in toplamlar.items())
             + "; seçime girmeyen: " + ", ".join(f"{ad} {toplam(x):.1f}" for ad, x in kontrol.items()))


def blok_manset(k: Kosucu) -> None:
    K = k.kalibrasyon()["secilen"]["K"]
    _yayim_denetle(k, k.olc("manset I0", "manset", [("I0", K)])["I0", K])
    k.kos("manset yollar", [(y := k._dosya("manset", "isleme_yollar"), isleme_isi, (k.oku, k.pencereler["manset"], y))])
    o = k.olc("manset", "manset", [*((ad, K) for ad in KOLLAR), *_k_yerleri()])
    k.gunluk("[manset] " + ", ".join(f"{ad} {toplam(o[ad, K]):.1f}" for ad in MERDIVEN))


def blok_yerlesim(k: Kosucu) -> None:
    K = k.kalibrasyon()["secilen"]["K"]
    y = k.y2_tablosu
    k.kos("yerlesim kur", [(y.with_suffix(".json"), y2_isi, (k.y2, k.oku, k.pencereler["manset"], y))])
    o = k.olc("yerlesim", "manset", _yerlesim_yerleri(K), y2=True)
    k.gunluk("[yerlesim] " + ", ".join(f"{ad} {toplam(x):.1f}" for (ad, _), x in o.items()))


def tam_haftalar(pencere) -> list[str]:
    """Yedi günü de pencerede olan haftaların pazartesileri, `Olcum.haftalik`'in anahtarlarıyla."""
    bas, bit = map(pd.Timestamp, pencere)
    return list(pd.date_range(bas, bit - pd.Timedelta(6, "D"), freq="W-MON").strftime("%Y-%m-%d"))


def blok_olc(k: Kosucu) -> None:
    kal = k.kalibrasyon()
    K, pencere = kal["secilen"]["K"], k.pencereler["manset"]
    o = {ad: x for (ad, _), x in k.oku_olcum("manset", [(ad, K) for ad in KOLLAR]).items()}
    izgara = {K_: x for (_, K_), x in k.oku_olcum("manset", _k_yerleri()).items()}
    y2 = {ad: x for (ad, _), x in k.oku_olcum("manset", _yerlesim_yerleri(K), y2=True).items()}
    merdiven = {ad: o[ad] for ad in MERDIVEN}
    kal_o = {ad: Olcum(**x) for ad, x in (kal["kollar"] | {"I4": kal["K"][str(K)]} | kal["kontrol"]).items()}
    bulma = {"kal": _bulma(kal_o), "manset": _bulma(o), "y2": _bulma(y2)}
    berabere, nedenler = secim.berabere(o)
    kayit = dataclasses.asdict
    k.yaz("kosu", {
        "anahtarlar": k.anahtarlar,
        "parametreler": {ad: getattr(s, ad) for ad in PARAMETRELER}
        | {"KOLI_KAPAMA_SN": KOLI_KAPAMA_SN, "ARABA_HACMI_DM3": ARABA_HACMI_DM3, "YURUME_HIZI": YURUME_HIZI},
        "pencere": {"bas": pencere[0], "bit": pencere[1], "gun": len(pd.date_range(*pencere)), "tam_haftalar": tam_haftalar(pencere)},
        "yayimlanan": _yayim_denetle(k, o["I0"]),
        "kalibrasyon": kal,
        "isleme_yollar": _oku_json(k._dosya("manset", "isleme_yollar")),
        "toplam": {ad: toplam(x) for ad, x in o.items() if x.ayirma_adet is not None},
        "duyarliliklar": secim.duyarliliklar(merdiven),
        "berabere": {"berabere": berabere, "nedenler": nedenler},
        "bulma_basabas": bulma,
        "kollar": {ad: kayit(x) for ad, x in o.items()},
        "K": {K_: kayit(x) for K_, x in izgara.items()},
        "y2": {**_oku_json(k.y2_tablosu.with_suffix(".json")), "kollar": {ad: kayit(x) for ad, x in y2.items()}},
    })
    k.gunluk(f"[olc] kosu.json; K {K}, kol {kal['secilen']['kol']}; " + (f"berabere: {', '.join(nedenler)}" if berabere else "berabere değil"))


BLOKLAR = {"kalibre": blok_kalibre, "manset": blok_manset, "yerlesim": blok_yerlesim, "olc": blok_olc}


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="python -m iade_opt.kosucu", description=__doc__.split("\n")[0])
    a.add_argument("bloklar", nargs="+", choices=list(BLOKLAR))
    a.add_argument("--isci", type=int, default=ISCI)
    a.add_argument("--dizin", type=Path, default=CIKTI)
    a = a.parse_args(argv)
    gunluk = tk.Gunluk(a.dizin / "kosu.log")
    k = Kosucu(a.dizin, a.isci, gunluk=gunluk)
    gunluk(f"koşu: {' '.join(a.bloklar)}; {a.isci} işçi; pid {os.getpid()}; anahtar {k.anahtarlar['olcum']}")
    for ad in a.bloklar:
        bas = time.time()
        try:
            BLOKLAR[ad](k)
        except Exception as e:
            gunluk(f"[{ad}] HATA: {type(e).__name__}: {e}\n{traceback.format_exc()}koşu durdu")
            return 1
        gunluk(f"[{ad}] bitti: {(time.time() - bas) / 60:.1f} dk; ana süreç tepe bellek {tk.tepe_bellek_mb():.0f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())

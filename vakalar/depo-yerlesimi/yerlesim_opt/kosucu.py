"""Koşucu: yerleşimleri kurar, iki toplama yöntemiyle ölçer, saklar; ayarları seçer ve `kosu.json`'u toplar.

    cd vakalar/depo-yerlesimi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yerlesim_opt.kosucu arama kalibre manset olc

Bloklar, bu sırayla:

- `arama`: raf seviyesine göre arama süresi (geçmiş penceresi), hız penceresi W (kalibrasyon penceresi) ve satır
  tahmininin hatası → `cikti/arama.json`. Hata tablosu yalnız raporun sınırları içindir, hiçbir şey seçmez.
- `kalibre`: kalibrasyon penceresi, yalnız yol 0. Y0; Y2 × `ALFA_IZGARA` → α; o α ile Y4 × `P_IZGARA` × `H_IZGARA` → p, h;
  toplama yöntemi (T, D) başına ayrı. Ardından, seçimi etkilemeden, Y1, Y3, Y5 ve takas sınırı olmayan Y5 →
  `cikti/kalibrasyon.json`. Manşet penceresini okumaz.
- `manset`: 2024–2025, Y0–Y5 ve üç karşılaştırma kolu, kalibrasyonun ayarlarıyla, yollar 0–4. Y0 yan vakanın yayımladığı
  saati vermezse koşu durur.
- `olc`: yerleşim kurmaz, kol ölçmez; saklananları toplar, koridor payını ve dolum yürüyüşünü sayar, sahneyi ve demoyu
  (`hikaye`) kurar → `cikti/kosu.json`, `cikti/demo.json`. Demo gününü seçmek için Y0'ı yol 0'da gün gün yeniden koşar.

**İki iş, iki önbellek.**

- *Yerleşim*: bir kolun bir ayarla bütün penceredeki tablosu. Kolların gördüğü her şey (`kollar.Baglam`) verinin başından
  okunur, bir kez kurulup `cikti/baglam/`'a yazılır, işçiler oradan alır. Sonuç `cikti/yerlesim/<anahtar>/<pencere>/
  <kol>_<ayar>[_<yöntem>].parquet`, yanında geceleri ve kolun kendi saydığı taşımayla `.json`. Adda yalnız kolun okuduğu
  ayar vardır (`OKUNAN`): yöntemi yalnız Y5 okur, öbür kolların tablosu iki yöntemde aynı dosyadır.
- *Ölçüm*: bir parça (yarım ay). İşçi yalnız kendi günlerini okur, yerleşimleri dosyadan alır → `cikti/olcum/<anahtar>/
  <pencere>/<parça>/<yöntem>_<yerleşim özeti>.json`. Ad yerleşimin **içeriğinin** özetidir: kol kodu değişip aynı tabloyu
  verirse yeniden ölçülmez.

Yerleşim anahtarı kolların, plan kuran `toplama_opt`'un ve verinin; ölçüm anahtarı ölçen kodun, motorun ve verinin
özetidir (`anahtarlar`). Dosyalar geçici adla yazılıp yerine konur; öldürülen koşu aynı komutla kaldığı yerden sürer. Hata
koşuyu durdurur: günlüğe yazılır, çıkış kodu 1. Süreç havuzu, günlük ve bellek ölçümü yan vakanındır
(`toplama_opt.kosucu`).
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import functools
import hashlib
import json
import os
import pickle
import sys
import time
import traceback
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI

from toplama_opt import kosucu as tk
from toplama_opt import olcu as tolcu
from toplama_opt import parca as tparca
from toplama_opt.ayristir import topla as calisma_topla

from . import arama, dizilis, gecmis, hikaye, kalibrasyon, kollar, olcu, parca, tasima, yan
from . import beklenen as bk
from . import sabitler as s
from .kollar import YerlesimAyari

CIKTI = Path(__file__).resolve().parents[1] / "cikti"
ISCI = 9  # kalibrasyonun parça sayısı
BAGLAM_ISCI = 2  # bağlam verinin başından okunur: 2023 tek başına işçi başına ~1,2 GB
PENCERELER = {"kal": s.KAL, "manset": s.MANSET}
BIR_GUN = dizilis.BIR_GUN

KOL = {**kollar.KOLLAR, kollar.Y5_SINIRSIZ.ad: kollar.Y5_SINIRSIZ}
SINIRSIZ = kollar.Y5_SINIRSIZ.ad
# Kolun `YerlesimAyari`'ndan okuduğu alanlar; listede olmayan kol hiçbirini okumaz
OKUNAN = {"Y2": ("alfa",), "Y3": ("alfa",), "bilen": ("alfa",),
          **dict.fromkeys(("Y4", "Y5", SINIRSIZ), ("alfa", "p", "h"))}
YONTEM_OKUYAN = ("Y5", SINIRSIZ)  # çift sıklığı yöntemin turlarındandır
# Ne yerleşimi ne ölçümü eskiten, ama `cikti/*.json`'ları yazan modüller
KOSU_MODULLERI = ("yan", "olcu", "kalibrasyon", "kosucu", "hikaye")


# ---------------------------------------------------------------------------
# Anahtarlar
# ---------------------------------------------------------------------------


def anahtarlar(veri_kimligi: str | None = None) -> dict[str, str]:
    """Tazelik anahtarları: `yerlesim`, `olcum` ve ikisinin de içindeki `veri` (katman ve v4 ürün tablosu)."""
    t = tk.anahtarlar(veri_kimligi)
    veri = tk._birlesik(t["veri"], veri_kimligi or hashlib.sha256(gecmis.URUN_YOLU.read_bytes()).hexdigest())
    return {"yerlesim": tk._birlesik(t["kol"], tk._ozet("toplama_opt", ["oncelik", "gelis"]), tk._ozet("yerlesim_opt", s.YERLESIM_MODULLERI), veri),
            "olcum": tk._birlesik(*(t[ad] for ad in ("kol", "olcum", "sonradan", "ayristir", "birlesim")),
                                  tk._ozet("yerlesim_opt", ["sabitler", "dizilis", "parca"]), veri),
            "veri": veri}


# ---------------------------------------------------------------------------
# İşler (işçi süreçte)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Is:
    """Bir toplama yöntemiyle ölçülecek kol ve ayarı."""
    yontem: str
    kol: str
    ayar: YerlesimAyari

    @property
    def okunan_yontem(self) -> str | None:
        return self.yontem if self.kol in YONTEM_OKUYAN else None

    @property
    def yerlesim(self) -> str:
        """Yerleşim dosyasının adı: yalnız kolun okuduğu ayar ve yöntem (`OKUNAN`)."""
        ayar = YerlesimAyari(**{a: getattr(self.ayar, a) for a in OKUNAN.get(self.kol, ())})
        return "_".join(x for x in (self.kol, ayar.kimlik, self.okunan_yontem) if x)


def butun_oku(bas, bit) -> tolcu.LojistikVeri:
    """`toplama_opt.olcu.pencere_oku`'nun tabloları ve kolların ayrıca istedikleri: yayımlanan `yerlesim`, v4 `urun`, geçmiş
    penceresinin turları (yalnız `arama.kestir` okur)."""
    v = tolcu.pencere_oku(bas, bit)
    ek = {"yerlesim": pd.read_parquet(CIKTI_DIZINI / "parquet" / "yerlesim.parquet"), "urun": gecmis.urun_oku(), arama.TABLO: arama.turlari_oku()}
    return dataclasses.replace(v, tablolar={**v.tablolar, **ek})


def _yerine(hedef: Path, yaz: Callable[[Path], object]) -> None:
    """`yaz` geçici ada yazar, dosya sonra yerine konur."""
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_name(f"{hedef.name}.{os.getpid()}.tmp")
    yaz(gecici)
    tparca.yerine_koy(gecici, hedef)


def kestirim_isi(pencere, butun) -> dict:
    return arama.kestir(butun(*pencere), pencere)._asdict()


def _hata_kayitlari(t: pd.DataFrame, **ek) -> list[dict]:
    """`olcu.tahmin_hatasi`'nın tablosu, sınıf başına hatasıyla (gerçek satırı olmayan sınıfta `None`)."""
    return [{**ek, "sinif": ad, **x, "hata": x["mutlak"] / x["gercek"] if x["gercek"] else None} for ad, x in t.to_dict("index").items()]


def hiz_isi(gecmis_bas, pencere, butun) -> dict:
    """W, tablosu ve tahminin hatası: pencerenin ilk gecesinden pencerenin sonuna (her W ile) ve W'nin seçildiği
    pazartesilerde sonraki 28 güne (seçilen W ile). Listeler o günün yayımlanan yerleşimidir."""
    veri = butun(gecmis_bas, pencere[1])
    bas, bit = map(pd.Timestamp, pencere)
    gunluk, urun, lumoda = gecmis.gunluk_satir(veri), gecmis.urunler(veri), dizilis.lumoda(veri, pencere)
    w, tablo = bk.w_sec(gunluk, urun, pencere)
    ufuk = (bk.W_UFUK - 1) * BIR_GUN
    hafta = sum(olcu.tahmin_hatasi(gunluk, urun, tasima._gunun(lumoda, gun).index, gun, gun + ufuk, w)
                for gun in pd.date_range(bas, bit - ufuk, freq="W-MON"))
    liste = tasima._gunun(lumoda, bas).index
    return {"w": w, "w_tablo": tablo.to_dict("records"),
            "sezon_basi": [x for a in bk.W_IZGARA for x in _hata_kayitlari(olcu.tahmin_hatasi(gunluk, urun, liste, bas, bit, a), w=a)],
            "dort_hafta": _hata_kayitlari(hafta)}


def baglam_isi(pencere, gecmis_bas, kestirim: arama.Kestirim, w: int, yontem: str | None, butun, hedef: Path) -> None:
    """Kolların bağlamını, deponun bütün gözleriyle (`yan.dolum` rezervi ister) yazar. `yontem` verilirse o yöntemin
    turlarıyla (Y5), yoksa tursuz (öbür kollar)."""
    veri = butun(gecmis_bas, pencere[1])
    b = kollar.baglam(veri, pencere, kestirim, w, yontem or "T", veri_bas=gecmis_bas, turlar=yontem is not None)
    _yerine(hedef, lambda y: y.write_bytes(pickle.dumps((b, veri.tablolar["depo_lokasyon"]), protocol=pickle.HIGHEST_PROTOCOL)))


@functools.lru_cache(maxsize=1)
def _baglam(yol: Path) -> tuple[kollar.Baglam, pd.DataFrame]:
    return pickle.loads(yol.read_bytes())


def yerlesim_isi(baglam_yolu: Path, i: Is, hedef: Path) -> None:
    """Kolun tablosu (`.parquet`) ve künyesi (`.json`, en son yazılır: varsa iş bitmiştir)."""
    (b, _), kayit = _baglam(baglam_yolu), []
    d = KOL[i.kol].kur(b, i.ayar, *([kayit] if i.kol in kollar.TASIYAN else []))
    dizilis.denetle(d, b.lokasyon)
    g = tasima.geceler(d, b.pencere, b.gunluk.satir_ilk_gun, b.urun.set_index("urun_id").lansman, b.lokasyon)
    _yerine(hedef, lambda y: d.to_parquet(y, index=False))
    tparca.yaz_json({"ozet": dizilis.ozet(d), "geceler": olcu.gece_kayitlari(g),
                     "karar": [{**k._asdict(), "tarih": f"{k.tarih:%Y-%m-%d}"} for k in kayit]}, hedef.with_suffix(".json"))


def parca_isi(p: tparca.Parca, isler: Sequence[tuple[str, str, Path, tuple[int, ...]]], dizin: Path, oku) -> None:
    """Parçanın eksik ölçümleri. `isler`: toplama yöntemi, yerleşimin özeti, dosyası, ölçülecek yollar. Saklanan ölçüme
    yeni yol eklenirken plan saklananla aynı olmalıdır. Parçanın kendi satır özeti de (`satirlar.json`) burada yazılır."""
    oku = functools.lru_cache(maxsize=1)(oku)  # bütün ölçümler aynı tabloları okur
    for yontem, ozet, dosya, yollar in isler:
        d = pd.read_parquet(dosya)
        if dizilis.ozet(d) != ozet:
            raise RuntimeError(f"{dosya}: yerleşim künyesindeki özetle tutmuyor")
        yeni = parca.olc_parca(p, d, yontem, yollar, oku)
        yeni |= {ad: {str(yol): x for yol, x in yeni[ad].items()} for ad in ("kirilim", "calisma")}
        y = dizin / f"{yontem}_{ozet}.json"
        if y.exists():
            eski = json.loads(y.read_text(encoding="utf-8"))
            if eski["plan"] != yeni["plan"]:
                raise RuntimeError(f"{y}: aynı yerleşim başka plan verdi")
            yeni |= {ad: eski[ad] | yeni[ad] for ad in ("kirilim", "calisma")}
        tparca.yaz_json(yeni, y, girinti=None)
    if not (y := dizin / "satirlar.json").exists():
        tparca.yaz_json(parca.parca_ozeti(p, oku), y)


def yan_isi(baglam_yolu: Path, dosya: Path) -> dict:
    """Bir yerleşimin saate girmeyen ölçüleri (`yan`; `hikaye`'den dağılım ve geçiş gecesi), penceredeki satırlarla."""
    (b, depo), d = _baglam(baglam_yolu), pd.read_parquet(dosya)
    x = olcu.pencere_gunluk(b.gunluk, b.pencere)
    return {"koridor": yan.koridor_payi(yan.goz_satiri(d, x)), "dolum": yan.dolum(d, x, depo),
            "dagilim": hikaye.dagilim(b, d), "gecis": hikaye.gecis(b, d)}


def hikaye_isi(baglam_yolu: Path, dosyalar: dict[str, dict[str, Path]], saatler: pd.Series, adlar, oku) -> dict:
    """Depo, sahne ve demo (`hikaye`). `dosyalar`: yöntem -> kol -> yerleşim; `saatler`: gün -> Y0'ın dolu arabadaki saati."""
    b, _ = _baglam(baglam_yolu)
    d = {y: {ad: pd.read_parquet(yol) for ad, yol in x.items()} for y, x in dosyalar.items()}
    dosya, ozet = hikaye.demo(b, saatler, {y: {ad: x[ad] for ad in hikaye.DEMO_KOLLARI} for y, x in d.items()}, functools.lru_cache(maxsize=1)(oku))
    return {"depo": hikaye.depo(b), "sahne": hikaye.sahne(b, adlar(), {y: {ad: t for ad, t in x.items() if ad != "Y0"} for y, x in d.items()}),
            "demo": (dosya, ozet | {"saatler_toplami": float(saatler.sum())})}


# ---------------------------------------------------------------------------
# Koşucu
# ---------------------------------------------------------------------------


class Kosucu:
    """`isci` 0 ise işler bu süreçte koşar (testler). `oku` parçaların, `butun` kolların tablolarını okur; `gecmis`'in ilk
    günü verinin başıdır. `yayim`: Y0'ın yöntem başına vermesi gereken manşet saati, `None` ise karşılaştırılmaz. `adlar`
    ürünlerin okura söylenen adlarını okur."""

    def __init__(self, dizin: Path = CIKTI, isci: int = ISCI, oku: tparca.Oku = tolcu.pencere_oku, butun: tparca.Oku = butun_oku,
                 veri_kimligi: str | None = None, pencereler: dict | None = None, gecmis: tuple = s.GECMIS,
                 yayim: dict | None = s.YAYIMLANAN_SAAT, gunluk: Callable[[str], None] = lambda metin: None,
                 adlar: Callable[[], pd.DataFrame] = hikaye.urun_adlari):
        self.dizin, self.isci, self.oku, self.butun, self.gunluk, self.adlar = Path(dizin), isci, oku, butun, gunluk, adlar
        self.pencereler, self.gecmis, self.yayim = pencereler or PENCERELER, gecmis, yayim
        self.parcalar = {ad: tparca.parcalar(p) for ad, p in self.pencereler.items()}
        self.veri_kimligi, self.anahtarlar = veri_kimligi, anahtarlar(veri_kimligi)
        self._kod = self._bugunku_kod()
        self._okunan: dict[Path, dict] = {}

    # --- tazelik ---

    def _bugunku_kod(self) -> dict[str, str]:
        return {**anahtarlar(self.veri_kimligi), "kosu": tk._ozet("yerlesim_opt", KOSU_MODULLERI)}

    def tazelik(self) -> None:
        """Kod ya da veri koşu başladıktan sonra değiştiyse durur: işçiler modülleri diskten yeniden okur, sonuçları eski
        anahtarın altına yazılırdı."""
        if eski := [ad for ad, x in self._bugunku_kod().items() if x != self._kod[ad]]:
            raise RuntimeError(f"koşu sürerken değişti: {', '.join(eski)} anahtarı; koşuyu yeniden başlatın")

    def _kos(self, blok: str, isler: list[tuple[str, float, tuple]]) -> dict:
        """Havuz yan vakanındır; `self`'ten yalnız `isci` ve `gunluk`'ü okur."""
        self.tazelik()
        return tk.Kosucu._kos(self, blok, isler)

    # --- saklananlar ---

    def _olcum(self, y: Path) -> dict | None:
        if y not in self._okunan and y.exists():
            self._okunan[y] = json.loads(y.read_text(encoding="utf-8"))
        return self._okunan.get(y)

    def _yerlesim(self, pencere: str, i: Is) -> Path:
        return self.dizin / "yerlesim" / self.anahtarlar["yerlesim"] / pencere / f"{i.yerlesim}.parquet"

    def _kunye(self, pencere: str, i: Is) -> dict:
        y = self._yerlesim(pencere, i).with_suffix(".json")
        if (x := self._olcum(y)) is None:
            raise FileNotFoundError(f"ölçüm yok: {pencere} {i} (yerleşimi kurulmamış)")
        return x

    def _baglam_yolu(self, pencere: str, yontem: str | None) -> Path:
        return self.dizin / "baglam" / self.anahtarlar["yerlesim"] / f"{pencere}_{yontem or 'ortak'}.pkl"

    def _parca_dizini(self, pencere: str, p: tparca.Parca) -> Path:
        return self.dizin / "olcum" / self.anahtarlar["olcum"] / pencere / p.ad

    def _json_anahtari(self, ad: str) -> str:
        """Hepsi kol kodunun, `olcu`'nün ve koşucunun; `kalibrasyon.json` ölçümün ve seçim kuralının, `kosu.json`
        `KOSU_MODULLERI`'nin hepsinin de özetini taşır."""
        if ad == "arama":
            return tk._birlesik(self.anahtarlar["yerlesim"], tk._ozet("yerlesim_opt", ["olcu", "kosucu"]))
        return tk._birlesik(self.anahtarlar["yerlesim"], self.anahtarlar["olcum"],
                            tk._ozet("yerlesim_opt", KOSU_MODULLERI if ad == "kosu" else ["olcu", "kosucu", ad]))

    def _json(self, ad: str) -> dict:
        """`cikti/<ad>.json`; yoksa ya da başka kodla yazılmışsa hata, yeniden koşulacak bloğu söyler."""
        y, blok = self.dizin / f"{ad}.json", {"kalibrasyon": "kalibre"}.get(ad, ad)
        if (d := self._olcum(y)) is None:
            raise FileNotFoundError(f"{y} yok: önce `{blok}` bloğu")
        if d["anahtar"] != self._json_anahtari(ad):
            raise ValueError(f"{y} başka kodla ya da veriyle yazılmış: `{blok}` yeniden koşulmalı")
        return d

    def _json_yaz(self, ad: str, d: dict) -> None:
        self.tazelik()
        tparca.yaz_json({"anahtar": self._json_anahtari(ad), **d}, y := self.dizin / f"{ad}.json")
        self._okunan.pop(y, None)

    def kestirim(self) -> arama.Kestirim:
        x = self._json("arama")["kestirim"]
        return arama.Kestirim(**x | {"seviye_sn": tuple(x["seviye_sn"])})

    def kalibrasyon(self) -> dict:
        return self._json("kalibrasyon")

    def ayarlar(self) -> dict[str, dict[str, YerlesimAyari]]:
        """Yöntem -> kol -> manşet ayarı. α Y2'den, p ve h Y4'ten miras kalır; okumayan kolda varsayılan ayar."""
        sec = self.kalibrasyon()["secilen"]
        return {y: {ad: YerlesimAyari(**{a: sec[y][a] for a in OKUNAN.get(ad, ())}) for ad in s.KOL_SIRASI + s.KARSILASTIRMA}
                for y in s.YONTEMLER}

    # --- kurmak ve ölçmek ---

    def yerlestir(self, blok: str, pencere: str, isler: Sequence[Is]) -> None:
        """Eksik yerleşimleri (ve önce onların bağlamlarını) kurar."""
        eksik = {y: i for i in isler if not (y := self._yerlesim(pencere, i)).with_suffix(".json").exists()}
        if not eksik:
            return
        kestirim, w = self.kestirim(), self._json("arama")["w"]
        baglamlar = {y: self._baglam_yolu(pencere, y) for y in dict.fromkeys(i.okunan_yontem for i in eksik.values())}
        yok = {y: yol for y, yol in baglamlar.items() if not yol.exists()}
        if yok:
            havuz = copy.copy(self)
            havuz.isci = min(self.isci, BAGLAM_ISCI)
            havuz._kos(f"{blok} bağlam", [(yol.stem, 1.0, (baglam_isi, self.pencereler[pencere], self.gecmis[0], kestirim, w, y, self.butun, yol))
                                          for y, yol in yok.items()])
        hafta = self._gun(pencere) / 7

        def agirlik(i: Is) -> float:  # karar gecesi sayısı; Y5'in gecesi uzundur
            gece = 2 + (hafta / i.ayar.p if "p" in OKUNAN.get(i.kol, ()) else 0)
            return gece * (4 if i.okunan_yontem else 1)
        self._kos(f"{blok} yerleşim", [(y.stem, agirlik(i), (yerlesim_isi, baglamlar[i.okunan_yontem], i, y)) for y, i in eksik.items()])

    def _gun(self, pencere: str) -> int:
        return sum(len(p.gunler) for p in self.parcalar[pencere])

    def hazirla(self, blok: str, pencere: str, isler: Sequence[Is], yollar: Sequence[int]) -> None:
        """Eksik yerleşimleri kurar, eksik yolları ölçer, sonra her planın pencereyi tam örttüğünü sınar."""
        self.tazelik()
        self.yerlestir(blok, pencere, isler)
        olculecek = {(i.yontem, self._kunye(pencere, i)["ozet"]): self._yerlesim(pencere, i) for i in isler}
        kuyruk = []
        for p in self.parcalar[pencere]:
            dizin, eksik = self._parca_dizini(pencere, p), []
            for (yontem, ozet), dosya in olculecek.items():
                var = (self._olcum(dizin / f"{yontem}_{ozet}.json") or {"kirilim": ()})["kirilim"]
                if kalan := tuple(y for y in yollar if str(y) not in var):
                    eksik.append((yontem, ozet, dosya, kalan))
            if eksik or not (dizin / "satirlar.json").exists():
                kuyruk.append((p.ad, float(len(p.gunler)), (parca_isi, p, eksik, dizin, self.oku)))
        self.gunluk(f"[{blok}] {pencere}: {len(isler)} kol ayarı, {len(olculecek)} ayrı ölçüm, {len(self.parcalar[pencere])} parça; "
                    + (f"{len(kuyruk)} parçada eksik ölçüm" if kuyruk else "hepsi önbellekte"))
        if kuyruk:
            self._kos(blok, kuyruk)
            self._okunan = {y: x for y, x in self._okunan.items() if "olcum" not in y.parts}
        for i in isler:
            self._butunluk(pencere, i)

    def satirlar(self, pencere: str) -> dict:
        """Pencerenin emir satırlarının sayısı ve sırasız özeti (mod 2^64)."""
        x = [self._olcum(self._parca_dizini(pencere, p) / "satirlar.json") for p in self.parcalar[pencere]]
        return {"satir": sum(o["satir"] for o in x), "satir_ozeti": sum(o["satir_ozeti"] for o in x) % 2**64}

    def _parcalar(self, pencere: str, i: Is, yollar: Sequence[int], yil: int | None = None) -> list[dict]:
        ad, x = f"{i.yontem}_{self._kunye(pencere, i)['ozet']}.json", []
        for p in self.parcalar[pencere]:
            if yil is None or p.bas.year == yil:
                o = self._olcum(self._parca_dizini(pencere, p) / ad)
                if o is None or any(str(y) not in o["kirilim"] for y in yollar):
                    raise FileNotFoundError(f"ölçüm yok: {pencere} {p.ad} {i} yollar {tuple(yollar)}")
                x.append(o)
        return x

    def _butunluk(self, pencere: str, i: Is) -> None:
        """Penceredeki her emir satırı kolun planlarında tam bir kez."""
        x = self._parcalar(pencere, i, ())
        for ad, olan in self.satirlar(pencere).items():
            if (sum(o[ad] for o in x) - olan) % 2**64:
                raise RuntimeError(f"{pencere} {i}: pencerenin emir satırları planda tam bir kez değil ({ad})")

    def sonuc(self, pencere: str, i: Is, yollar: Sequence[int], yil: int | None = None) -> olcu.Sonuc:
        """Penceredeki (`yil` verilirse o yılki) ölçümlerin toplamı ve geceler; ölçüm yoksa `FileNotFoundError`."""
        x, kunye = self._parcalar(pencere, i, yollar, yil), self._kunye(pencere, i)
        geceler = olcu.gece_tablosu(kunye["geceler"])
        karar = [k for k in kunye["karar"] if yil is None or int(k["tarih"][:4]) == yil]
        return olcu.Sonuc({y: tolcu.topla([o["kirilim"][str(y)] for o in x]) for y in yollar},
                          {y: calisma_topla([o["calisma"][str(y)] for o in x]) for y in yollar},
                          geceler if yil is None else geceler[geceler.tarih.dt.year == yil].reset_index(drop=True), karar, kunye["ozet"])


# ---------------------------------------------------------------------------
# Bloklar
# ---------------------------------------------------------------------------


def blok_arama(k: Kosucu) -> None:
    kal = k.pencereler["kal"]
    x = k._kos("arama", [("kestirim", 2.0, (kestirim_isi, k.gecmis, k.butun)), ("hız penceresi", 1.0, (hiz_isi, k.gecmis[0], kal, k.butun))])
    k._json_yaz("arama", {"kestirim": x["kestirim"], **x["hız penceresi"]})
    e = k.kestirim()
    k.gunluk(f"[arama] seviye 1–4: {' / '.join(f'{a:.2f}' for a in e.seviye_sn)} sn; {e.tur} tur; W = {x['hız penceresi']['w']} hafta")


def _karar_saat(karar: Sequence[dict]) -> float | None:
    """Kolun kendi hesabında saydığı taşıma saati; taşımayı fiyatlamayan kolda `None`."""
    return sum(x["hareket_sn"] + x["takas_sn"] for x in karar) / 3600 if karar else None


def _olcu_satiri(x: olcu.Sonuc) -> dict:
    """Kalibrasyonun gördüğü sayılar: yalnız yol 0."""
    o = x.kirilim[0]
    return {"toplama_saat": o["toplayici_saat"], "tasima_saat": tasima.saat(x.geceler), "gec_magaza": o["kesimi_kacan_magaza"],
            "gec_online": o["kesimi_kacan_online"], "tasinan": int(x.geceler.urun.sum()), "zincir": int(x.geceler.zincir.sum()),
            "gece": len(x.geceler), "karar_saat": _karar_saat(x.karar), "takas": sum(a["takas"] for a in x.karar),
            "en_cok_takas": max((a["takas"] for a in x.karar), default=0), "ozet": x.ozet}


def blok_kalibre(k: Kosucu) -> None:
    yol0, izgaralar = (0,), {"alfa": s.ALFA_IZGARA, "p": s.P_IZGARA, "h": s.H_IZGARA}

    def olc(isler: Sequence[Is]) -> dict[Is, dict]:
        k.hazirla("kalibre", "kal", isler, yol0)
        return {i: _olcu_satiri(k.sonuc("kal", i, yol0)) for i in isler}

    def kayitlar(t: pd.DataFrame) -> list[dict]:
        return t.replace([np.inf, np.nan], None).to_dict("records")

    def sec(yontem: str, olcumler: dict[Is, dict]) -> tuple[YerlesimAyari, dict]:
        t = kalibrasyon.tablo([(i.ayar, o) for i, o in olcumler.items()], y0[yontem])
        konum, tuttu = kalibrasyon.secim(t)
        r = t.loc[konum]
        k.gunluk(f"[kalibre] {yontem} {next(iter(olcumler)).kol}: {r.kimlik}; koşul {'tuttu' if tuttu else 'TUTMADI'}; toplam {r.saat:.0f} saat (toplama "
                 f"{r.toplama_saat:.0f} + taşıma {r.tasima_saat:.0f}; Y0 {y0[yontem]['toplama_saat'] + y0[yontem]['tasima_saat']:.0f}); geç mağaza "
                 f"{r.gec_magaza} / {y0[yontem]['gec_magaza']}, geç online {r.gec_online} / {y0[yontem]['gec_online']}")
        return list(olcumler)[konum].ayar, {"konum": konum, "tuttu": tuttu, "tablo": kayitlar(t)}

    alfa_isleri = {y: [Is(y, "Y2", YerlesimAyari(a)) for a in s.ALFA_IZGARA] for y in s.YONTEMLER}
    y0_isleri = {y: Is(y, "Y0", YerlesimAyari()) for y in s.YONTEMLER}
    o = olc([*y0_isleri.values(), *(i for x in alfa_isleri.values() for i in x)])
    y0 = {y: o[i] for y, i in y0_isleri.items()}
    alfa = {y: sec(y, {i: o[i] for i in x}) for y, x in alfa_isleri.items()}

    ph_isleri = {y: [Is(y, "Y4", dataclasses.replace(alfa[y][0], p=p, h=h)) for p in s.P_IZGARA for h in s.H_IZGARA] for y in s.YONTEMLER}
    o = olc([i for x in ph_isleri.values() for i in x])
    ph = {y: sec(y, {i: o[i] for i in x}) for y, x in ph_isleri.items()}

    # seçimden sonra, bilgi için: öbür kollar aynı ayarla
    bilgi = olc([Is(y, ad, ph[y][0]) for y in s.YONTEMLER for ad in ("Y1", "Y3", "Y5", SINIRSIZ)])
    secilen = {y: dataclasses.asdict(ph[y][0]) for y in s.YONTEMLER}
    k._json_yaz("kalibrasyon", {
        "secilen": secilen,
        "kenarda": {y: [a for a, izgara in izgaralar.items() if kalibrasyon.kenarda(secilen[y][a], izgara)] for y in s.YONTEMLER},
        "y0": y0, "alfa": {y: x for y, (_, x) in alfa.items()}, "ph": {y: x for y, (_, x) in ph.items()},
        "bilgi": {y: {i.kol: kayitlar(kalibrasyon.tablo([(i.ayar, x)], y0[y]))[0] for i, x in bilgi.items() if i.yontem == y} for y in s.YONTEMLER},
        "satirlar": k.satirlar("kal"),
    })
    for y, x in k.kalibrasyon()["bilgi"].items():
        k.gunluk(f"[kalibre] {y} seçilen {ph[y][0].kimlik} (ızgara ucunda: {', '.join(k.kalibrasyon()['kenarda'][y]) or '—'}); "
                 + "; ".join(f"{ad} {r['saat']:.0f}" for ad, r in x.items()))


def _manset_isleri(k: Kosucu) -> dict[str, dict[str, Is]]:
    return {y: {ad: Is(y, ad, a) for ad, a in x.items()} for y, x in k.ayarlar().items()}


def _yayimlanan(k: Kosucu, y0: dict[str, olcu.Sonuc]) -> dict | None:
    """Y0'ın toplama saati (taşımasız, yolların medyanı) yan vakanın yayımladığı mı."""
    if k.yayim is None:
        return None
    saat = {y: tolcu.medyan(x.kirilim) for y, x in y0.items()}
    return {y: {"saat": saat[y], "yayimlanan": k.yayim[y], "tuttu": round(saat[y]) == k.yayim[y]} for y in saat}


def _yayim_denetle(k: Kosucu, y0: dict[str, olcu.Sonuc]) -> dict | None:
    """`_yayimlanan`; tutmayan yöntemde hata."""
    x = _yayimlanan(k, y0)
    for y, a in (x or {}).items():
        if not a["tuttu"]:
            raise RuntimeError(f"{y}: Y0'ın toplama saati {a['saat']:.1f}, yan vakanın yayımlanan sayısı {a['yayimlanan']}")
    return x


def blok_manset(k: Kosucu) -> None:
    """Önce Y0 ölçülür ve yayımlanan sayıyla karşılaştırılır; tutmazsa öbür kollar hiç kurulmaz."""
    isler = _manset_isleri(k)
    k.hazirla("manset Y0", "manset", [x["Y0"] for x in isler.values()], s.YOLLAR)
    _yayim_denetle(k, {y: k.sonuc("manset", x["Y0"], s.YOLLAR) for y, x in isler.items()})
    k.hazirla("manset", "manset", [i for x in isler.values() for i in x.values()], s.YOLLAR)
    for y, x in isler.items():
        kol, gecen = olcu.manset_kolu({ad: k.sonuc("manset", i, s.YOLLAR) for ad, i in x.items()})
        k.gunluk(f"[manset] {y}: manşet kolu {kol or 'yok (koşulu geçen kol yok)'}; geçenler: {', '.join(gecen) or '—'}")


PARAMETRELER = ("GECMIS", "KAL", "MANSET", "YOLLAR", "TASIMA_DK", "TASIMA_IZGARA", "MAL_ONCE_GUN", "ALFA_IZGARA", "P_IZGARA", "H_IZGARA",
                "BIRLIKTE_EN_COK")


def _kol_kaydi(k: Kosucu, i: Is, yan_olculer: dict) -> dict:
    x = k.sonuc("manset", i, s.YOLLAR)
    yillar = sorted({p.bas.year for p in k.parcalar["manset"]})
    return {"ayar": dataclasses.asdict(i.ayar), "ozet": x.ozet, "kirilim": x.kirilim, "calisma": x.calisma,
            "yillar": {yil: {"kirilim": a.kirilim, "calisma": a.calisma} for yil in yillar for a in [k.sonuc("manset", i, s.YOLLAR, yil)]},
            "geceler": olcu.gece_kayitlari(x.geceler), "tasima_saat": tasima.saat(x.geceler), "karar": x.karar, "karar_saat": _karar_saat(x.karar),
            **yan_olculer}


def blok_olc(k: Kosucu) -> None:
    isler = _manset_isleri(k)
    sonuc = {y: {ad: k.sonuc("manset", i, s.YOLLAR) for ad, i in x.items()} for y, x in isler.items()}
    yayimlanan = _yayim_denetle(k, {y: x["Y0"] for y, x in sonuc.items()})
    for x in isler.values():
        for i in x.values():
            k._butunluk("manset", i)
    dosyalar = {i.yerlesim: k._yerlesim("manset", i) for x in isler.values() for i in x.values()}
    baglam_yolu = k._baglam_yolu("manset", None)
    yanlar = k._kos("olc yan", [(ad, 1.0, (yan_isi, baglam_yolu, y)) for ad, y in dosyalar.items()])
    manset = {}
    for y, x in sonuc.items():
        kol, gecen = olcu.manset_kolu(x)
        manset[y] = {"kol": kol, "gecen": gecen, "kosul": {ad: dataclasses.asdict(olcu.kosul(a.kirilim, x["Y0"].kirilim)) for ad, a in x.items()}}
    parcalar = k.parcalar["manset"]
    gunluk = k._kos("olc gün", [(p.ad, float(len(p.gunler)), (hikaye.gun_saatleri, p, dosyalar[isler["D"]["Y0"].yerlesim], "D", k.oku)) for p in parcalar])
    saatler = pd.Series([x for p in parcalar for x in gunluk[p.ad]], index=pd.DatetimeIndex([g for p in parcalar for g in p.gunler]))
    anlatilan = {y: dict.fromkeys((*hikaye.DEMO_KOLLARI, manset[y]["kol"] or "Y4")) for y in isler}
    h = k._kos("olc hikâye", [("hikâye", 1.0, (hikaye_isi, baglam_yolu, {y: {ad: dosyalar[isler[y][ad].yerlesim] for ad in x} for y, x in anlatilan.items()},
                                                saatler, k.adlar, k.oku))])["hikâye"]
    demo, demo_ozeti = h.pop("demo")
    for y, x in demo["kollar"].items():
        for ad, z in x.items():
            r = sonuc[y][ad].kirilim[0]
            z |= {"manset_gec": {"magaza": r["kesimi_kacan_magaza"], "online": r["kesimi_kacan_online"]}, "gecti": ad == "Y0" or ad in manset[y]["gecen"]}
    k.tazelik()
    tparca.yaz_json({**demo, "anahtar": k._json_anahtari("kosu")}, k.dizin / "demo.json", girinti=None)  # rapor iki dosyayı da sınar
    k._json_yaz("kosu", {
        "anahtarlar": k.anahtarlar,
        "parametreler": {ad: getattr(s, ad) for ad in PARAMETRELER},
        "pencere": {"manset": {"gun": k._gun("manset"), **k.satirlar("manset")}},
        "arama": k._json("arama"), "kalibrasyon": k.kalibrasyon(),
        "kollar": {y: {ad: _kol_kaydi(k, i, yanlar[i.yerlesim]) for ad, i in x.items()} for y, x in isler.items()},
        "manset": manset,
        "yayimlanan": yayimlanan, **h, "demo": demo_ozeti,
    })
    k.gunluk(f"[olc] kosu.json ve demo.json ({(k.dizin / 'demo.json').stat().st_size / 1024:.0f} KB) yazıldı; manşet kolu " + ", ".join(f"{y}: {x['kol']}" for y, x in manset.items()))


BLOKLAR = {"arama": blok_arama, "kalibre": blok_kalibre, "manset": blok_manset, "olc": blok_olc}


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="python -m yerlesim_opt.kosucu", description=__doc__.split("\n")[0])
    a.add_argument("bloklar", nargs="+", choices=list(BLOKLAR))
    a.add_argument("--isci", type=int, default=ISCI)
    a.add_argument("--dizin", type=Path, default=CIKTI)
    a = a.parse_args(argv)
    gunluk = tk.Gunluk(a.dizin / "kosu.log")
    k = Kosucu(a.dizin, a.isci, gunluk=gunluk)
    gunluk(f"koşu: {' '.join(a.bloklar)}; {a.isci} işçi; pid {os.getpid()}; anahtar yerleşim {k.anahtarlar['yerlesim']}, ölçüm {k.anahtarlar['olcum']}")
    for ad in a.bloklar:
        bas = time.time()
        try:
            k.tazelik()
            BLOKLAR[ad](k)
        except Exception as e:
            gunluk(f"[{ad}] HATA: {type(e).__name__}: {e}\n{traceback.format_exc()}koşu durdu")
            return 1
        gunluk(f"[{ad}] bitti: {(time.time() - bas) / 60:.1f} dk; ana süreç tepe bellek {tk.tepe_bellek_mb():.0f} MB")
    gunluk("koşu bitti")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

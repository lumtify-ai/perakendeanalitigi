"""Koşucu: kolları ölçer, saklar; 2023'te seçer, manşet dönemini ölçer, raporun okuduğu `kosu.json`'u toplar.

    cd vakalar/ag-tasarimi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m ag_opt.kosucu kalibre manset pazartesi duyarlilik olc

Bloklar, bu sırayla:

- `kalibre`: yalnız KAL, yol 0; satış simülasyonu KAL'ın son günü biter. A1'in sınırı, her ağın iki kuralla maliyet ataması,
  habersiz gecikmede geç kalan mağazalar, adayların maliyeti ve brüt kârı, manşet ağ → `cikti/kalibrasyon.json`.
- `manset`: önce bütün satış senaryoları kurulur; koşulamayan varsa hiçbir şey ölçülmeden durur. Sonra A0, yol 0; son ayağı
  yayımlanan kaydı vermezse koşu durur. Sonra bütün kolların maliyeti `YOLLAR`'da, en son satış koşuları: merdiven, "hepsi
  1 gün" ve "geciken mağazalar" `YOLLAR`'da, öteki vektörler yol 0'da. Aynı günleri veren kollar tek koşuyu paylaşır.
- `pazartesi`: rota yöntemiyle kontrol. K3, K5 ve K5_yuk'un sınırı KAL'ın pazartesilerinde, yol 0'da seçilir; MANSET'inkiler,
  A0 ve A2 ile, `YOLLAR`'da ölçülür → `cikti/pazartesi.json`.
- `duyarlilik`: MANSET, yol 0. Tarife çarpanı × merdiven, hacim çarpanı × ağlar (hız ataması) × iki kural.
- `olc`: yazıların ayrıntıları (`ayrinti`) ölçülür, saklananlar toplanır (`topla`) → `cikti/kosu.json`.

**Saklama.** İş başına bir dosya; adı işin girdilerini, dizini kodun ve verinin özetini taşır (`anahtarlar`): kod ya da veri
değişince eski dosya okunmaz. Yorum ve belge dizgesi kod sayılmaz. Dosyalar geçici adla yazılıp yerine konur; öldürülen koşu
aynı komutla kaldığı yerden sürer. Hata koşuyu durdurur: günlüğe yazılır, çıkış kodu 1.

**Bellek.** Satış işçisi dünyayı bellekte tutar, koşu başına 7 GB'a çıkar; işçi sayısı koşu başlarken boş bellekten hesaplanır
(`satis_iscisi`). Ağır bloklar sırayla koşar, aynı anda ikinci bir koşucu çalıştırılmaz.
"""

from __future__ import annotations

import argparse
import os
import pkgutil
import sys
import time
import traceback
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path

import pandas as pd
import rota_opt
from perakende_veri import v4
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI, PARSIYEL_ESIK_KM
from perakende_veri.lojistik.tasima import parsiyel_tl
from perakende_veri.v4 import motor

from . import altyapi, atama, ayrinti, girdi, isler, satis_isi, secim, tasima, topla
from . import sabitler as s
from .altyapi import kod_ozeti, oku_json, ozet, yaz_json
from .isler import AgIsi
from .kollar import ADAYLAR, HIZ, KOLLAR, KONTROL, MALIYET, MERDIVEN, veri_hazirla
from .olcu import Kol, Olcum, gun_vektoru
from .satis_isi import Vektor

CIKTI = Path(__file__).resolve().parents[1] / "cikti"
PENCERELER = {"kal": s.KAL, "manset": s.MANSET}
ISCI = {"ag": 4, "pazartesi": 10}
SATIS_GB, SATIS_PAY, SATIS_EN_COK = 9, 0.7, 3
ROTA_KOLLARI = ("K3", "K5")  # planı saklanan yöntemler; K5_yuk K5'in planından çevrilir
PARAMETRELER = ("KAL", "MANSET", "YOLLAR", "SINIR_IZGARA", "SINIR_PAY", "BERABERE_PAY", "GECIKEN_PAY", "PAZARTESI_IZGARA", "GUN_ESIGI",
                "SEVK_ESIGI", "ANKARA_AKTARMA", "TARIFE_CARPAN", "HACIM_CARPAN")

_MOTOR = ("ag", "olc", "rota", "gizli", "rastgele", "tasima", "fizik", "sabitler")
_SATIS_DISI = ("uret", "kirlet", "tablolar", "crm")  # yayım adımları: simülasyonu değiştirmez


def anahtarlar(veri_kimligi: str | None = None) -> dict[str, str]:
    """Tazelik anahtarları: ağ ölçümleri, satış koşuları, Rota planları ve ölçümleri, `pazartesi.json` (`pazartesi_blok`: sınırı
    seçen kod da), ayrıntılar, `kalibrasyon.json`, `kosu.json`.
    `veri_kimligi` verilmezse katmanın `meta.json`'udur."""
    veri = veri_kimligi or ozet((CIKTI_DIZINI / "meta.json").read_text(encoding="utf-8"))
    motor_ = kod_ozeti("perakende_veri.lojistik", _MOTOR)
    olcum = ozet(kod_ozeti("ag_opt", ["sabitler", "girdi", "tasima", "atama", "olcu", "kollar", "isler"]), motor_, veri)
    satis = ozet(kod_ozeti("ag_opt", ["satis", "gecikme", "satis_isi"]), repr(s.TALEP_TOHUM_TABANI),
                 kod_ozeti("perakende_veri.v4", [m.name for m in pkgutil.iter_modules(v4.__path__) if m.name not in _SATIS_DISI]),
                 kod_ozeti("perakende_veri.v4.motor", [m.name for m in pkgutil.iter_modules(motor.__path__)]))
    rota = ozet(kod_ozeti("ag_opt", ["girdi", "tasima", "pazartesi", "isler"]), motor_, veri,
                kod_ozeti("rota_opt", [m.name for m in pkgutil.iter_modules(rota_opt.__path__) if m.name not in ("kosucu", "hikaye")]))
    pazartesi = ozet(rota, kod_ozeti("ag_opt", ["olcu"]))
    pazartesi_blok = ozet(pazartesi, kod_ozeti("ag_opt", ["sabitler", "secim", "kosucu"]))
    ayrinti_ = ozet(olcum, kod_ozeti("ag_opt", ["ayrinti"]))
    kalibrasyon = ozet(olcum, satis, kod_ozeti("ag_opt", ["secim", "topla", "kosucu"]))
    return {"olcum": olcum, "satis": satis, "rota": rota, "pazartesi": pazartesi, "pazartesi_blok": pazartesi_blok,
            "ayrinti": ayrinti_, "kalibrasyon": kalibrasyon, "kosu": ozet(kalibrasyon, pazartesi_blok, ayrinti_)}


def satis_iscisi(bos_gb: float) -> int:
    return max(1, min(SATIS_EN_COK, int(SATIS_PAY * bos_gb // SATIS_GB)))


def yayimlanan(pencere) -> dict[str, float]:
    """Yayımlanan kayıtta (yol 0) Lumoda'nın kamyon ve parsiyel gideri, dönem toplamı."""
    bas, son = map(pd.Timestamp, pencere)

    def oku(ad: str, *sutunlar: str) -> pd.DataFrame:
        return pd.read_parquet(CIKTI_DIZINI / "parquet" / f"{ad}.parquet", columns=["tarih", *sutunlar],
                               filters=[("tarih", ">=", bas), ("tarih", "<=", son)])
    plan = oku("lumoda_rota", "teslimat_id", "arac_tipi")
    t = oku("teslimat", "teslimat_id", "hedef", "palet")
    t = t[t.teslimat_id.isin(plan.teslimat_id[plan.arac_tipi == "parsiyel"])]
    m = pd.read_parquet(CIKTI_DIZINI / "parquet" / "mesafe.parquet").query("kaynak == 'DEPO'").set_index("hedef").km
    tarife = pd.read_parquet(CIKTI_DIZINI / "parquet" / "parsiyel_tarife.parquet")
    return {"kamyon": float(oku("lumoda_rota_maliyet", "tl").tl.sum()),
            "parsiyel": float(parsiyel_tl(t.palet.to_numpy(), t.hedef.map(m).to_numpy(), tarife).sum())}


# ---------------------------------------------------------------------------
# Koşucu
# ---------------------------------------------------------------------------


class Kosucu:
    """`isci` 0 ise işler bu süreçte koşar (testler), verilmezse `ISCI` ve `satis_iscisi`. `oku` katmanı, `satis_kos` bir
    vektörün satış kaydını, `yayim` A0'ın pencerede vermesi gereken gideri verir; `yayim` `None` ise karşılaştırılmaz."""

    def __init__(self, dizin: Path = CIKTI, isci: int | None = None, oku: isler.Oku = girdi.oku, satis_kos: Callable = satis_isi.tam_kos,
                 yayim: Callable | None = yayimlanan, veri_kimligi: str | None = None, pencereler: Mapping | None = None,
                 gunluk: Callable[[str], None] = lambda metin: None):
        self.dizin, self.isci, self.oku, self.satis_kos, self.yayim, self.gunluk = Path(dizin), isci, oku, satis_kos, yayim, gunluk
        self.pencereler, self.veri_kimligi = dict(pencereler or PENCERELER), veri_kimligi
        self.anahtarlar = anahtarlar(veri_kimligi)

    def tazelik(self, ad: str) -> None:
        """Kod ya da veri koşu başladıktan sonra değiştiyse durur: işçiler modülleri diskten yeniden okur, sonuçları eski
        anahtarın altına yazılırdı."""
        if anahtarlar(self.veri_kimligi)[ad] != self.anahtarlar[ad]:
            raise RuntimeError(f"kod ya da veri koşu sürerken değişti ({ad}); koşuyu yeniden başlatın")

    def kos(self, blok: str, anahtar: str, isci: int, liste: Iterable[tuple[Path, Callable, tuple]]) -> None:
        """(bitince var olan dosya, işlev, dosyadan önceki girdileri): dosyası olmayan işleri koşar, her dosyayı bir kez."""
        liste = {y: (f, girdiler) for y, f, girdiler in liste}
        eksik = [(y.stem, f, (*girdiler, y)) for y, (f, girdiler) in liste.items() if not y.exists()]
        self.gunluk(f"[{blok}] {len(liste)} iş, {len(eksik)} eksik")
        if eksik:
            self.tazelik(anahtar)
            altyapi.havuzda(blok, eksik, isci if self.isci is None else self.isci, self.gunluk)
            self.tazelik(anahtar)

    def _yol(self, tur: str, anahtar: str, *parcalar: str) -> Path:
        return self.dizin.joinpath(tur, self.anahtarlar[anahtar], *parcalar)

    # --- ağ ölçümleri ---

    def _olcum_yolu(self, pencere: str, is_: AgIsi) -> Path:
        return self._yol("olcum", "olcum", pencere, is_.dosya)

    def olc(self, blok: str, pencere: str, liste: Sequence[AgIsi]) -> list[Olcum]:
        """Eksikleri ölçer, hepsini okur."""
        self.kos(blok, "olcum", ISCI["ag"], [(self._olcum_yolu(pencere, i), isler.ag_isi, (self.oku, self.pencereler[pencere], i))
                                             for i in liste])
        return self.oku_olcum(pencere, liste)

    def oku_olcum(self, pencere: str, liste: Sequence[AgIsi]) -> list[Olcum]:
        """Saklanan ölçümler; olmayan `FileNotFoundError`."""
        return [isler.oku_olcum(self._olcum_yolu(pencere, i)) for i in liste]

    def atamalar(self) -> dict[str, dict]:
        """Maliyet atamalı kolların KAL'da kurulan atamaları (`isler.atama_isi`)."""
        adlar = {ad: self._yol("atama", "olcum", f"{ad}.json") for ad, t in KOLLAR.items() if t.atama == MALIYET}
        self.kos("atama", "olcum", ISCI["ag"], [(y, isler.atama_isi, (self.oku, self.pencereler["kal"], KOLLAR[ad])) for ad, y in adlar.items()])
        return {ad: oku_json(y) for ad, y in adlar.items()}

    # --- satış ---

    def _satis_yolu(self, pencere: str, v: Vektor, yol: int) -> Path:
        return self._yol("satis", "satis", self.pencereler[pencere][1], f"{v.kimlik}_y{yol}.json")

    def satis(self, blok: str, pencere: str, istek: Mapping[str, tuple[Vektor, Sequence[int]]]) -> dict[str, dict[int, dict]]:
        """Ad -> (vektör, yollar) isteklerini yol sırasıyla koşar; aynı vektör ve yol bir kez."""
        son = self.pencereler[pencere][1]
        liste = sorted(((yol, v) for v, yollar in istek.values() for yol in yollar), key=lambda x: x[0])
        isci = satis_iscisi(bos := altyapi.bos_bellek_gb())
        self.gunluk(f"[{blok}] boş bellek {bos:.1f} GB, {isci} satış işçisi")
        self.kos(blok, "satis", isci, [(self._satis_yolu(pencere, v, yol), satis_isi.satis_isi, (self.satis_kos, v, son, yol)) for yol, v in liste])
        return self.oku_satis(pencere, istek)

    def oku_satis(self, pencere: str, istek: Mapping[str, tuple[Vektor, Sequence[int]]]) -> dict[str, dict[int, dict]]:
        kayit = {ad: {yol: oku_json(self._satis_yolu(pencere, v, yol)) for yol in yollar} for ad, (v, yollar) in istek.items()}
        esle = {(v.kimlik, k["imza"]) for ad, (v, _) in istek.items() for k in kayit[ad].values()}
        if not len(esle) == len({a for a, _ in esle}) == len({b for _, b in esle}):
            raise RuntimeError("satış kaydının imzası istenen vektörle bire bir değil")
        return kayit

    # --- blokların dosyaları ---

    def yaz(self, ad: str, d: dict, anahtar: str | None = None) -> None:
        """`anahtar` verilmezse dosyanın adıdır."""
        self.tazelik(anahtar or ad)
        yaz_json({"anahtar": self.anahtarlar[anahtar or ad], **d}, self.dizin / f"{ad}.json")

    def oku_blok(self, ad: str, blok: str, anahtar: str | None = None) -> dict:
        """`cikti/<ad>.json`; yoksa `FileNotFoundError`, başka kodla ya da veriyle yazılmışsa `ValueError`."""
        y = self.dizin / f"{ad}.json"
        if not y.exists():
            raise FileNotFoundError(f"{y} yok: önce `{blok}` bloğu")
        if (d := oku_json(y))["anahtar"] != self.anahtarlar[anahtar or ad]:
            raise ValueError(f"{y} başka kodla ya da veriyle yazılmış: `{blok}` yeniden koşulmalı")
        return d

    def kalibrasyon(self) -> dict:
        return self.oku_blok("kalibrasyon", "kalibre")


# ---------------------------------------------------------------------------
# kalibre
# ---------------------------------------------------------------------------


def ag_isi(ad: str, yol: int, secilen: Mapping, **ek) -> AgIsi:
    """Kolun işi, kalibrasyonun seçtiği sınır ve atamayla. `secilen`: `sinir`, `atama` (kol -> mağaza -> tesis)."""
    t = KOLLAR[ad]
    return AgIsi(t, yol, secilen["sinir"] if t.kural == "sinir" else None,
                 tuple(sorted(secilen["atama"][ad].items())) if t.atama == MALIYET else None, **ek)


def _vektor(o: Olcum, gecikme: Mapping[str, int] | None = None) -> Vektor:
    return Vektor.kur(dict(zip(o.magaza.magaza_id, o.magaza.hedef_gun)), gecikme)


def blok_kalibre(k: Kosucu) -> None:
    izgara = k.olc("kalibre sınır", "kal", [AgIsi(KOLLAR["A1"], 0, sinir=km) for km in s.SINIR_IZGARA])
    sinir_tl = {km: o.ozet["yillik_tl"] for km, o in zip(s.SINIR_IZGARA, izgara)}
    atamalar = k.atamalar()
    secilen = {"sinir": secim.sinir_sec(sinir_tl), "atama": {ad: a["atama"] for ad, a in atamalar.items()}}
    o = dict(zip(KOLLAR, k.olc("kalibre ağ", "kal", [ag_isi(ad, 0, secilen) for ad in KOLLAR])))
    kayit = k.satis("kalibre satış", "kal", {ad: (_vektor(o[ad]), (0,)) for ad in ("A0", *ADAYLAR)})
    satislar = {ad: topla.satis_tablosu(kayit[ad], kayit["A0"], k.pencereler["kal"]) for ad in ADAYLAR}
    net = {ad: topla.netler({0: o[ad]}, satislar[ad]) for ad in ADAYLAR}
    adaylar = topla.aday_tablosu(o, net, satislar)
    secilen |= {"geciken": secim.geciken(o["A0"].magaza, o["A2"].magaza), "ag": secim.ag_sec({ad: x["net"] for ad, x in adaylar.items()})}
    k.yaz("kalibrasyon", {"pencere": k.pencereler["kal"], "secilen": secilen, "sinir_tl": sinir_tl, "adaylar": adaylar,
                          "atamalar": {ad: {x: y for x, y in a.items() if x != "atama"} for ad, a in atamalar.items()},
                          "kollar": {ad: {"ozet": x.ozet, "tesis": x.tesis.to_dict("records")} for ad, x in o.items()}})
    k.gunluk(f"[kalibre] sınır {secilen['sinir']} km; geciken {len(secilen['geciken'])} mağaza; ağ {secilen['ag']}; net, milyon TL: "
             + ", ".join(f"{ad} {x['net'] / 1e6:.2f}" for ad, x in adaylar.items()))


# ---------------------------------------------------------------------------
# manset
# ---------------------------------------------------------------------------


def capa(k: Kosucu, a0: Olcum) -> dict | None:
    """A0'ın yol 0'daki son ayağı yayımlanan kayıttır; değilse ölçüm hiçbir kolda güvenilmezdir."""
    if k.yayim is None:
        return None
    x = {"olculen": {"kamyon": a0.ozet["donem_kamyon_tl"], "parsiyel": a0.ozet["donem_parsiyel_tl"]},
         "yayimlanan": k.yayim(k.pencereler["manset"])}
    for ad, tl in x["yayimlanan"].items():
        if abs(x["olculen"][ad] - tl) > 1e-9 * tl:
            raise RuntimeError(f"A0'ın {ad} gideri {x['olculen'][ad]}, yayımlanan {tl}")
    return x


def _manset_isleri(secilen: Mapping) -> list[tuple[str, int, AgIsi]]:
    return [(ad, yol, ag_isi(ad, yol, secilen)) for ad in KOLLAR for yol in s.YOLLAR]


def _grupla(liste: Sequence[tuple[str, int, AgIsi]], olcumler: Sequence[Olcum]) -> dict[str, dict[int, Olcum]]:
    sonuc: dict[str, dict[int, Olcum]] = {}
    for (ad, yol, _), o in zip(liste, olcumler, strict=True):
        sonuc.setdefault(ad, {})[yol] = o
    return sonuc


def gun_vektorleri(k: Kosucu, secilen: Mapping) -> dict[str, Vektor]:
    """Her kolun mağazalarına verdiği günler, ölçmeden: gün taşıma kuralına bakmaz."""
    veri = isler.pencere_verisi(k.oku, k.pencereler["manset"])
    sonuc = {}
    for ad, t in KOLLAR.items():
        v = veri_hazirla(t, veri)
        a = secilen["atama"][ad] if t.atama == MALIYET else atama.hiz(t.tesis, v) if t.atama == HIZ else None
        sonuc[ad] = Vektor.kur(dict(gun_vektoru(Kol(ad, t.tesis, tasima.lumoda, a), v)))
    return sonuc


def satis_istekleri(kollar_: Mapping[str, Vektor], geciken: Sequence[str]) -> dict[str, tuple[Vektor, Sequence[int]]]:
    """Merdiven ve iki ana sınır koşusu bütün yollarda, ötekiler yol 0'da. Vektörü bütün yollarda koşulan kol da onlarda okunur."""
    bugun = kollar_["A0"]
    magaza = [m for m, _ in bugun.gun]
    vektor = dict(kollar_) | {
        "bir_gun": Vektor.kur(dict.fromkeys(magaza, 1)), "geciken": Vektor.kur(dict(bugun.gun), dict.fromkeys(geciken, 1)),
        "uc_gun": Vektor.kur(dict.fromkeys(magaza, 3)), "hepsi_gec": Vektor.kur(dict(bugun.gun), dict.fromkeys(magaza, 1))}
    ana = {vektor[ad] for ad in (*MERDIVEN, "bir_gun", "geciken")}
    return {ad: (v, s.YOLLAR if v in ana else (0,)) for ad, v in vektor.items()}


def blok_manset(k: Kosucu) -> None:
    secilen = k.kalibrasyon()["secilen"]
    gunler = gun_vektorleri(k, secilen)
    istek = satis_istekleri(gunler, secilen["geciken"])  # koşulamayan senaryo burada hata verir
    k.gunluk(f"[manşet] {len(istek)} satış senaryosu geçerli, {len({v for v, _ in istek.values()})} ayrı vektör, "
             f"{len({(v, y) for v, yollar in istek.values() for y in yollar})} koşu; en uzun teslim "
             f"{max(g for v, _ in istek.values() for _, g in v.gun)} gün")
    capa(k, k.olc("manşet çapa", "manset", [ag_isi("A0", 0, secilen)])[0])
    liste = _manset_isleri(secilen)
    o = _grupla(liste, k.olc("manşet ağ", "manset", [i for *_, i in liste]))
    if farkli := [ad for ad, x in o.items() if _vektor(x[0]) != gunler[ad]]:
        raise RuntimeError(f"ölçülen kolun günleri senaryosununkiyle aynı değil: {farkli}")
    k.satis("manşet satış", "manset", istek)


# ---------------------------------------------------------------------------
# pazartesi
# ---------------------------------------------------------------------------


def _pazartesi_olc(k: Kosucu, pencere: str, istek: Sequence[tuple[str, int]], yollar: Sequence[int]) -> dict[tuple[str, int], dict]:
    """(yöntem, sınır) -> ölçüm; önce eksik günlük planlar."""
    p, gunler = k.pencereler[pencere], isler.pazartesiler(k.pencereler[pencere])
    malli = gunler[gunler.isin(isler.pencere_verisi(k.oku, p).tablolar["teslimat"].tarih)]

    def planlar(kol: str, sinir: int) -> list[Path]:
        return [k._yol("plan", "rota", f"{kol}_s{sinir}", f"{g:%Y-%m-%d}.parquet") for g in malli]

    gerekli = dict.fromkeys((kol.removesuffix("_yuk"), sinir) for kol, sinir in istek if kol.removesuffix("_yuk") in ROTA_KOLLARI)
    k.kos(f"pazartesi plan {pencere}", "rota", ISCI["pazartesi"],
          [(y, isler.plan_isi, (k.oku, p, kol, g, sinir)) for kol, sinir in gerekli for g, y in zip(malli, planlar(kol, sinir))])
    dosya = {x: k._yol("pazartesi", "pazartesi", "_".join(p), f"{x[0]}_s{x[1]}_y{len(yollar)}.json") for x in istek}
    k.kos(f"pazartesi ölçüm {pencere}", "pazartesi", ISCI["ag"], [
        (y, isler.pazartesi_isi, (k.oku, p, kol, sinir, planlar(kol.removesuffix("_yuk"), sinir) if kol not in ("A0", "A2") else (), tuple(yollar)))
        for (kol, sinir), y in dosya.items()])
    return {x: oku_json(y) for x, y in dosya.items()}


def blok_pazartesi(k: Kosucu) -> None:
    yontemler = (*ROTA_KOLLARI, "K5_yuk")
    esik = PARSIYEL_ESIK_KM
    kal = _pazartesi_olc(k, "kal", [("A0", esik), ("A2", esik), *((kol, km) for kol in yontemler for km in s.PAZARTESI_IZGARA)], (0,))
    tl = {kol: {km: kal[kol, km]["yollar"]["0"]["donem_tl"] for km in s.PAZARTESI_IZGARA} for kol in yontemler}
    sinir = {kol: secim.pazartesi_siniri(t) for kol, t in tl.items()}
    manset = _pazartesi_olc(k, "manset", [("A0", esik), ("A2", esik), *sinir.items()], s.YOLLAR)
    k.yaz("pazartesi", {"esik": esik, "sinir": sinir, "sinir_tl": tl, "kal": {f"{kol}_{km}": x for (kol, km), x in kal.items()},
                        "manset": {kol: x for (kol, _), x in manset.items()}}, "pazartesi_blok")
    k.gunluk(f"[pazartesi] sınırlar {sinir}")


# ---------------------------------------------------------------------------
# duyarlilik ve olc
# ---------------------------------------------------------------------------

HACIM_KOLLARI = ("A0", "A2", *(ad for ad, t in (MERDIVEN | KONTROL).items() if t.atama == HIZ and len(t.tesis) == 2))


def _duyarlilik_isleri(secilen: Mapping) -> dict[tuple[str, float, str], AgIsi]:
    return {("tarife", c, ad): ag_isi(ad, 0, secilen, tarife=c) for c in s.TARIFE_CARPAN for ad in MERDIVEN} | {
        ("hacim", c, ad): ag_isi(ad, 0, secilen, hacim=c) for c in s.HACIM_CARPAN for ad in HACIM_KOLLARI}


def blok_duyarlilik(k: Kosucu) -> None:
    k.olc("duyarlılık", "manset", list(_duyarlilik_isleri(k.kalibrasyon()["secilen"]).values()))


def blok_olc(k: Kosucu) -> None:
    kal = k.kalibrasyon()
    pazartesi, secilen, pencere = k.oku_blok("pazartesi", "pazartesi", "pazartesi_blok"), kal["secilen"], k.pencereler["manset"]
    liste = _manset_isleri(secilen)
    o = _grupla(liste, k.oku_olcum("manset", [i for *_, i in liste]))
    istek = satis_istekleri({ad: _vektor(x[0]) for ad, x in o.items()}, secilen["geciken"])
    kayit = k.oku_satis("manset", istek)
    duyarlilik = _duyarlilik_isleri(secilen)
    duyar: dict = {"tarife": {}, "hacim": {}}
    for (tur, carpan, ad), x in zip(duyarlilik, k.oku_olcum("manset", list(duyarlilik.values()))):
        duyar[tur].setdefault(f"{carpan:g}", {})[ad] = topla.duyarlilik_satiri(x)
    y = k._yol("ayrinti", "ayrinti", "ayrinti.json")
    k.kos("ayrıntı", "ayrinti", 1, [(y, ayrinti.ayrinti_isi, (k.oku, pencere))])
    ayrintilar = oku_json(y)

    satislar = {ad: topla.satis_tablosu(x, kayit["A0"], pencere) for ad, x in kayit.items()}
    net = {ad: topla.netler(x, satislar[ad]) for ad, x in o.items()}
    a2 = topla.dagilim({yol: x.ozet["yillik_tl"] for yol, x in o["A2"].items()})["medyan"]
    teslimat = isler.pencere_verisi(k.oku, pencere).tablolar["teslimat"]
    yil_gun = {ad: topla.yil_gunleri(x[0], teslimat, pencere) for ad, x in o.items()}
    ilk_yil = pd.Timestamp(pencere[0]).year
    k.yaz("kosu", {
        "anahtarlar": k.anahtarlar, "parametreler": {ad: getattr(s, ad) for ad in PARAMETRELER} | {"PARSIYEL_ESIK_KM": PARSIYEL_ESIK_KM},
        "pencere": {"bas": pencere[0], "bit": pencere[1], "gun": len(pd.date_range(*pencere)), "yillar": topla.yillar(pencere)},
        "capa": capa(k, o["A0"][0]), "kalibrasyon": kal,
        "kollar": {ad: {"tesis": KOLLAR[ad].tesis, "kural": KOLLAR[ad].kural, "atama": KOLLAR[ad].atama, "aktarma": KOLLAR[ad].aktarma,
                        "maliyet": topla.maliyet_tablosu(x, pencere)} for ad, x in o.items()},
        "satis": {ad: {"kimlik": istek[ad][0].kimlik, **x} for ad, x in satislar.items()},
        "net": net,
        "karsilastirma": {ad: topla.karsilastir(ad, topla.karsi(ad), o, net, satislar, yil_gun, pencere) for ad in KOLLAR if ad != "A0"},
        "gun_degeri": {ad: topla.gun_degeri(satislar[ad], o["A0"][0].ozet["repl_gun"] - g, [x - g for x in yil_gun["A0"]])
                       for ad, g in (("bir_gun", 1), ("uc_gun", 3))},
        "aday_ciftleri": topla.ciftler(ADAYLAR, net, a2),
        "parsiyel": topla.parsiyel_kazanci(o, satislar["geciken"], ayrintilar),
        "duyarlilik": duyar, "pazartesi": {ad: x for ad, x in pazartesi.items() if ad != "anahtar"}, "ayrinti": ayrintilar,
        "demo": topla.demo(o, net, satislar),
        "magaza_brut_kar_farki": {ad: topla.magaza_brut_kar(x[0], kayit["A0"][0], ilk_yil) for ad, x in kayit.items()},
    })
    k.gunluk("[olc] kosu.json yazıldı")


BLOKLAR = {"kalibre": blok_kalibre, "manset": blok_manset, "pazartesi": blok_pazartesi, "duyarlilik": blok_duyarlilik, "olc": blok_olc}


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="python -m ag_opt.kosucu", description=__doc__.split("\n")[0])
    a.add_argument("bloklar", nargs="+", choices=list(BLOKLAR))
    a.add_argument("--dizin", type=Path, default=CIKTI)
    a = a.parse_args(argv)
    gunluk = altyapi.Gunluk(a.dizin / "kosu.log")
    k = Kosucu(a.dizin, gunluk=gunluk)
    gunluk(f"koşu: {' '.join(a.bloklar)}; pid {os.getpid()}; ölçüm {k.anahtarlar['olcum']}, satış {k.anahtarlar['satis']}")
    for ad in a.bloklar:
        bas = time.time()
        try:
            BLOKLAR[ad](k)
        except Exception as e:
            gunluk(f"[{ad}] HATA: {type(e).__name__}: {e}\n{traceback.format_exc()}koşu durdu")
            return 1
        gunluk(f"[{ad}] bitti: {(time.time() - bas) / 60:.1f} dk")
    return 0


if __name__ == "__main__":
    sys.exit(main())

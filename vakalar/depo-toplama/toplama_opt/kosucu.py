"""Koşucu: parçaları süreç havuzunda planlayıp ölçer, sonuçları saklar ve `kosu.json`'u kurar.

    cd vakalar/depo-toplama
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m toplama_opt.kosucu kalibre manset duyarlilik sinir ucyil tam sonradan ayristir olc

Bloklar, bu sırayla:

- `kalibre`: 2023, yalnız yol 0; K0, K1 ve ızgaraların bütün ayarları → `cikti/kalibrasyon.json`. K5 aranmaz:
  K4'ün seçilen ayarı, yerel aramayla.
- `manset`: 2024–2025, altı kol kalibrasyonun ayarıyla, yollar 0–4.
- `duyarlilik`: manşet kolu, K5 ve K2'nin aynı planları, ayırma süresinin öbür değerleriyle.
- `sinir`: manşet kolu (yoksa ya da gruplamayan K1 ise K5) bir turda en çok 5, 10, 15 siparişle. Manşet seçmez.
- `ucyil`: aynı ayarlar 2023'te, yollar 1–4. Üç yıl, 2023'ün ve manşetin toplamıdır; ayrı bir koşu değildir.
  İki pencere ayrı planlanır: 2023'ün son günü ertelenmez, K2'nin o gün açık kalan grubu o gün kapanır.
- `tam`: küçük örneklerde tam çözüme uzaklık → `cikti/tam.json`.
- `sonradan`: manşet görüldükten sonra denenen öncelik kuralları (`sonradan`) → `cikti/sonradan.json`. K5'in saklanan
  gruplarını kullanır, öbür blokların dosyalarına dokunmaz.
- `ayristir`: kazancın dolu arabadan ve yakınlıktan gelen payları, son vardiyadan sonra çalışılan saat (`ayristir`) →
  `cikti/ayristir.json`; ardından aynı dolu araba turları yalın kesim önceliğiyle (`birlesim`) → `cikti/birlesim.json`.
  Ayar ve manşet seçmez.
- `olc`: kol ızgarası koşmaz; saklanan ölçümleri toplar, sahneyi, demoyu ve geç siparişlerin günlerini kurar →
  `cikti/kosu.json`, `cikti/demo.json`. Günler için Lumoda ve manşet kolu saklanan gruplardan yeniden planlanıp
  ölçülür (yaklaşık dört dakika); turların doluluğu da aynı gruplardan, ölçmeden sayılır.

**İş** bir parçadır (`parca`): işçi parçanın tablolarını okur, istenen kolları ve ayarları sırayla planlar,
hemen ölçer. Plan saklanmaz; saklanan, havuzların gruplaması ve ölçümlerin kırılımıdır. Bir parçayı aynı anda
tek işçi işler. Aynı ayar sonradan yeniden planlanırsa plan özeti ilkiyle aynı olmalıdır.

**Saklama.** `cikti/olcum/<anahtar>/<pencere>/<parça>/<kol>_<ayar>.json`, `cikti/gruplar/<anahtar>/<pencere>/
<parça>.npz` ve `cikti/defter/<anahtar>/<pencere>.json`. Anahtar kodun ve katmanın özetidir (`anahtarlar`): kol
kodu her şeyi, ölçüm kodu ölçümleri eskitir. Dosyalar geçici adla yazılıp yerine konur; öldürülen koşu aynı
komutla kaldığı yerden sürer. Hata koşuyu durdurur: günlüğe yazılır, çıkış kodu 1.
"""

from __future__ import annotations

import argparse
import ctypes
import dataclasses
import hashlib
import importlib
import inspect
import json
import multiprocessing
import os
import sys
import threading
import time
import traceback
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI

from . import ayristir, birlesim, girdi, hikaye, kalibrasyon, kollar, olcu, parca, sonradan, tam
from . import sabitler as s
from .ayar import Ayar
from .parca import KolIsi

CIKTI = Path(__file__).resolve().parents[1] / "cikti"
ISCI = 6
PENCERELER = {"kal": s.KAL, "manset": s.MANSET}
SN = s.AYIRMA_SN
_MOTOR = ("olc", "toplama", "gizli", "depo", "sabitler")


# ---------------------------------------------------------------------------
# Anahtarlar
# ---------------------------------------------------------------------------


def _kaynak(modul) -> bytes:
    return Path(inspect.getsourcefile(modul)).read_bytes().replace(b"\r\n", b"\n")


def _ozet(paket: str, adlar: Sequence[str]) -> str:
    return hashlib.sha256(b"\0".join(_kaynak(importlib.import_module(f"{paket}.{ad}")) for ad in adlar)).hexdigest()[:16]


def _birlesik(*parcalar: str) -> str:
    return hashlib.sha256("\0".join(parcalar).encode()).hexdigest()[:12]


def anahtarlar(veri_kimligi: str | None = None) -> dict[str, str]:
    """Tazelik anahtarları: kol kodu (`tam` hariç: o plan kurmaz), ölçüm kodu, koşu kodu, sonradan denenen kurallar,
    ayrıştırma, önerilen birleşim ve katman."""
    motor = "perakende_veri.lojistik"
    return {"kol": _birlesik(_ozet("toplama_opt", [m for m in s.KOL_MODULLERI if m != "tam"]), _ozet(motor, ["sabitler"])),
            "olcum": _birlesik(_ozet("toplama_opt", ["olcu", "parca"]), _ozet(motor, _MOTOR)),
            "kosu": _ozet("toplama_opt", ["kosucu", "hikaye", "kalibrasyon", "tam"]),
            "sonradan": _ozet("toplama_opt", ["oncelik", "sonradan"]),
            "ayristir": _ozet("toplama_opt", ["gelis", "ayristir"]),
            "birlesim": _ozet("toplama_opt", ["birlesim"]),
            "veri": veri_kimligi or hashlib.sha256((CIKTI_DIZINI / "meta.json").read_bytes()).hexdigest()[:16]}


# ---------------------------------------------------------------------------
# Günlük ve bellek
# ---------------------------------------------------------------------------


class _Bellek(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("sayfa_hatasi", ctypes.c_ulong),
                *((ad, ctypes.c_size_t) for ad in ("tepe", "simdi", "a", "b", "c", "d", "e", "f"))]


def tepe_bellek_mb() -> float:
    """Sürecin tepe çalışma kümesi (MB)."""
    if os.name != "nt":
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    k32, psapi, b = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi"), _Bellek()
    b.cb, k32.GetCurrentProcess.restype = ctypes.sizeof(b), ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Bellek), ctypes.c_ulong]
    return b.tepe / 2**20 if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(b), b.cb) else float("nan")


class Gunluk:
    def __init__(self, dosya: Path):
        self.dosya = dosya
        dosya.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, metin: str) -> None:
        satir = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {metin}"
        print(satir, flush=True)
        with open(self.dosya, "a", encoding="utf-8") as f:
            f.write(satir + "\n")


def _ana_ile_kapan() -> None:
    """İşçinin açılışı: ana süreç ölürse (öldürülürse) işçi de o an kapanır, bellek tutup beklemez."""
    def bekle():
        multiprocessing.parent_process().join()
        os._exit(1)
    threading.Thread(target=bekle, daemon=True).start()


def _isci(fonksiyon: Callable, *girdiler):
    """Havuzdaki iş: (sonuç, süre sn, işçinin tepe belleği MB)."""
    bas = time.perf_counter()
    sonuc = fonksiyon(*girdiler)
    return sonuc, time.perf_counter() - bas, tepe_bellek_mb()


# ---------------------------------------------------------------------------
# Koşucu
# ---------------------------------------------------------------------------


class Kosucu:
    """`isci` 0 ise işler bu süreçte koşar (testler). `yayim` yayımlanan katmanın dizini; `None` ise yayımlanan
    ölçümle karşılaştırma yapılmaz."""

    def __init__(self, dizin: Path = CIKTI, isci: int = ISCI, oku: parca.Oku = olcu.pencere_oku,
                 yayim: Path | None = CIKTI_DIZINI, veri_kimligi: str | None = None, pencereler: dict | None = None,
                 gunluk: Callable[[str], None] = lambda metin: None):
        self.dizin, self.isci, self.oku, self.yayim, self.gunluk = Path(dizin), isci, oku, yayim, gunluk
        self.pencereler = pencereler or PENCERELER
        self.parcalar = {ad: parca.parcalar(p) for ad, p in self.pencereler.items()}
        self.anahtarlar = anahtarlar(veri_kimligi)
        self.grup_anahtari = _birlesik(self.anahtarlar["kol"], self.anahtarlar["veri"])
        self.olcum_anahtari = _birlesik(self.grup_anahtari, self.anahtarlar["olcum"])
        self.sonradan_anahtari = _birlesik(self.olcum_anahtari, self.anahtarlar["sonradan"])
        self.ayristir_anahtari = _birlesik(self.sonradan_anahtari, self.anahtarlar["ayristir"])
        self.birlesim_anahtari = _birlesik(self.ayristir_anahtari, self.anahtarlar["birlesim"])
        self._okunan: dict[Path, dict] = {}

    # --- havuz ---

    def _kos(self, blok: str, isler: list[tuple[str, float, tuple]]) -> dict:
        """(ad, ağırlık, (fonksiyon, girdiler…)) işlerini ağır olandan başlayarak koşar; ad -> sonuç."""
        isler = sorted(isler, key=lambda x: -x[1])
        toplam, biten, bas, tepe, sonuc = sum(a for _, a, _ in isler), 0.0, time.time(), 0.0, {}

        def bitti(ad, agirlik, cikan):
            nonlocal biten, tepe
            sonuc[ad], sn, mb = cikan
            biten, tepe = biten + agirlik, max(tepe, mb)
            gecen = time.time() - bas
            self.gunluk(f"[{blok}] {len(sonuc)}/{len(isler)} {ad}: {sn:.0f} sn; geçen {gecen / 60:.1f} dk, kalan "
                        f"~{gecen * (toplam / biten - 1) / 60:.0f} dk; işçi tepe bellek {tepe:.0f} MB")

        if self.isci < 1:
            for ad, agirlik, is_ in isler:
                bitti(ad, agirlik, _isci(*is_))
            return sonuc
        h = ProcessPoolExecutor(max_workers=min(self.isci, len(isler)), initializer=_ana_ile_kapan)
        try:
            gelecek = {h.submit(_isci, *is_): (ad, agirlik) for ad, agirlik, is_ in isler}
            for f in as_completed(gelecek):
                bitti(*gelecek[f], f.result())
        except BaseException:
            for p in list((h._processes or {}).values()):  # yalnız bu havuzun işçileri; süren parça beklenmez
                p.terminate()
            h.shutdown(wait=False, cancel_futures=True)
            raise
        h.shutdown()
        return sonuc

    # --- defter ve ölçümler ---

    def defter(self, pencere: str) -> dict:
        y = self.dizin / "defter" / self.olcum_anahtari / f"{pencere}.json"
        if y not in self._okunan:
            if not y.exists():
                p = self.parcalar[pencere]
                n = (*s.N_IZGARA, *s.SINIR_IZGARA)
                d = self._kos("defter", [(pencere, 1.0, (parca.defter, p, self.oku, n, self.yayim))])[pencere]
                parca.yaz_json(d, y)
            self._okunan[y] = json.loads(y.read_text(encoding="utf-8"))
        return self._okunan[y]

    def _dizin(self, pencere: str, p: parca.Parca) -> Path:
        return self.dizin / "olcum" / self.olcum_anahtari / pencere / p.ad

    def _olcum(self, y: Path) -> dict | None:
        if y not in self._okunan and y.exists():
            self._okunan[y] = json.loads(y.read_text(encoding="utf-8"))
        return self._okunan.get(y)

    def hazirla(self, blok: str, pencere: str, isler: Sequence[KolIsi]) -> None:
        """Eksik ölçümleri yapar, sonra her (kol, ayar) planının pencereyi tam örttüğünü sınar."""
        d = self.defter(pencere)
        kuyruk = []
        for p in self.parcalar[pencere]:
            eksik = [i for i in isler
                     if any(parca.olcum_adi(*o) not in ((self._olcum(self._dizin(pencere, p) / i.dosya) or {}).get("olcum", ()))
                            for o in i.olcumler)]
            if eksik:
                grup = self.dizin / "gruplar" / self.grup_anahtari / pencere / f"{p.ad}.npz"
                x = {"parcalar": {p.ad: d["parcalar"][p.ad]}}
                kuyruk.append((p.ad, d["parcalar"][p.ad]["online"], (parca.parca_isi, p, eksik, x, self._dizin(pencere, p), grup, self.oku)))
        self.gunluk(f"[{blok}] {pencere}: {len(isler)} kol ayarı, {len(self.parcalar[pencere])} parça; "
                    + (f"{len(kuyruk)} parçada eksik ölçüm" if kuyruk else "hepsi önbellekte"))
        if kuyruk:
            self._kos(blok, kuyruk)
            self._okunan = {y: x for y, x in self._okunan.items() if "olcum" not in y.parts}
        for i in isler:
            self._butunluk(pencere, i)

    def _butunluk(self, pencere: str, i: KolIsi) -> None:
        """Penceredeki her emir satırı kolun planlarında tam bir kez."""
        d = self.defter(pencere)["parcalar"]
        x = [self._olcum(self._dizin(pencere, p) / i.dosya) for p in self.parcalar[pencere]]
        for ad, mod in (("satir", 2**64), ("satir_ozeti", 2**64)):
            if (sum(o[ad] for o in x) - sum(p[ad] for p in d.values())) % mod:
                raise RuntimeError(f"{pencere} {i.kol} {i.ayar}: pencerenin emir satırları planda tam bir kez değil ({ad})")

    def ozet(self, pencere: str, kol: str, ayar: Ayar, yol: int, ayirma_sn: float = SN, yil: int | None = None) -> dict:
        """Penceredeki (`yil` verilirse o yılki) kırılımların toplamı; ölçüm yoksa `FileNotFoundError`."""
        x = []
        for p in self.parcalar[pencere]:
            if yil is None or p.bas.year == yil:
                o = self._olcum(self._dizin(pencere, p) / KolIsi(kol, ayar, ()).dosya)
                if not o or parca.olcum_adi(yol, ayirma_sn) not in o["olcum"]:
                    raise FileNotFoundError(f"ölçüm yok: {pencere} {p.ad} {kol} {ayar} yol {yol}, {ayirma_sn} sn")
                x.append(o["olcum"][parca.olcum_adi(yol, ayirma_sn)])
        return olcu.topla(x)

    def yollarda(self, pencere: str, kol: str, ayar: Ayar, ayirma_sn: float = SN, yil: int | None = None) -> dict[int, dict]:
        return {y: self.ozet(pencere, kol, ayar, y, ayirma_sn, yil) for y in s.YOLLAR}

    # --- blokların okuduğu sonuçlar ---

    def _json(self, ad: str) -> dict:
        """`cikti/<ad>.json`; yoksa ya da başka kodla yazılmışsa hata, yeniden koşulacak bloğu söyler."""
        y, blok = self.dizin / f"{ad}.json", {"kalibrasyon": "kalibre", "birlesim": "ayristir"}.get(ad, ad)
        if not y.exists():
            raise FileNotFoundError(f"{y} yok: önce `{blok}` bloğu")
        d = json.loads(y.read_text(encoding="utf-8"))
        if d["anahtar"] != self._json_anahtari(ad):
            raise ValueError(f"{y} başka kodla ya da veriyle yazılmış: `{blok}` yeniden koşulmalı")
        return d

    def _json_anahtari(self, ad: str) -> str:
        moduller = {"sonradan": ["oncelik", "sonradan", "kalibrasyon"],
                    "ayristir": ["gelis", "ayristir", "oncelik", "sonradan", "kalibrasyon"],
                    "birlesim": ["birlesim", "gelis", "ayristir", "oncelik", "sonradan", "kalibrasyon"]}.get(ad, [ad])
        return _birlesik(self.olcum_anahtari, _ozet("toplama_opt", moduller))

    def kalibrasyon(self) -> dict:
        return self._json("kalibrasyon")

    def ayarlar(self) -> dict[str, Ayar]:
        """Kol -> manşet ayarı, `kalibrasyon.json`'dan."""
        kal, alanlar = self.kalibrasyon()["kollar"], [f.name for f in dataclasses.fields(Ayar)]
        return {ad: Ayar(**{a: kal[ad]["ayar"][a] for a in alanlar}) if ad in kal else Ayar() for ad in s.KOL_SIRASI}

    def manset(self, yil: int | None = None) -> dict[str, dict[int, dict]]:
        return {ad: self.yollarda("manset", ad, a, yil=yil) for ad, a in self.ayarlar().items()}

    def ikibinuc(self) -> dict[str, dict[int, dict]]:
        return {ad: self.yollarda("kal", ad, a) for ad, a in self.ayarlar().items()}

    def _duyarlilik_kollari(self) -> list[str]:
        return list(dict.fromkeys(ad for ad in (olcu.manset_kolu(self.manset())[0], "K5", "K2") if ad))

    def duyarlilik(self) -> dict[str, dict[float, dict[int, dict]]]:
        a = self.ayarlar()
        return {ad: {float(x): self.yollarda("manset", ad, a[ad], float(x)) for x in s.AYIRMA_IZGARA}
                for ad in self._duyarlilik_kollari()}

    def _sinir_ayarlari(self) -> tuple[str, dict[int, Ayar]]:
        kol = olcu.manset_kolu(self.manset())[0]
        kol = "K5" if kol in (None, "K1") else kol  # K1 gruplamaz: sipariş sınırı ona bir şey yapmaz
        return kol, {n: dataclasses.replace(self.ayarlar()[kol], en_cok=n) for n in s.SINIR_IZGARA}

    def sinir(self) -> tuple[str, dict[int, dict[int, dict]]]:
        kol, ayarlar = self._sinir_ayarlari()
        return kol, {n: self.yollarda("manset", kol, a) for n, a in ayarlar.items()}


# ---------------------------------------------------------------------------
# Bloklar
# ---------------------------------------------------------------------------


def _yollar(ayirma_sn: float = SN) -> tuple[tuple[int, float], ...]:
    return tuple((y, float(ayirma_sn)) for y in s.YOLLAR)


def blok_kalibre(k: Kosucu) -> None:
    yol0 = ((0, SN),)
    aranan = {ad: kollar.KOLLAR[ad].izgara() for ad in ("K2", "K3", "K4")}
    k.hazirla("kalibre", "kal", [KolIsi("K0", Ayar(), yol0), KolIsi("K1", Ayar(), yol0),
                                 *(KolIsi(ad, a, yol0) for ad, ayarlar in aranan.items() for a in ayarlar)])
    lumoda = k.ozet("kal", "K0", Ayar(), 0)
    sonuc = {}

    def sec(ad, ayarlar):
        t = kalibrasyon.tablo([(a, k.ozet("kal", ad, a, 0)) for a in ayarlar], lumoda)
        i, tuttu = kalibrasyon.secim(t)
        a = ayarlar[i]
        sonuc[ad] = {"ayar": {**dataclasses.asdict(a), "kimlik": a.kimlik}, "konum": i, "pay_tuttu": tuttu,
                     "tablo": t.replace(np.inf, None).to_dict("records")}
        k.gunluk(f"[kalibre] {ad}: {a}; pay {'tuttu' if tuttu else 'TUTMADI'}; "
                 f"mesai dışı {t.mesai_saat[i]:.0f} / {lumoda['mesai_sonrasi_saat']:.0f} saat; {t.saat[i]:.0f} saat (Lumoda "
                 f"{lumoda['toplayici_saat']:.0f}), geç mağaza {t.gec_magaza[i]} / {lumoda['kesimi_kacan_magaza']}, "
                 f"geç online {t.gec_online[i]} / {lumoda['kesimi_kacan_online']}")
        return a

    for ad, ayarlar in aranan.items():
        a = sec(ad, ayarlar)
    k5 = dataclasses.replace(a, yerel_tur=s.YEREL_TUR)  # a: K4'ünki
    k.hazirla("kalibre", "kal", [KolIsi("K5", k5, yol0)])
    sec("K5", [k5])
    parca.yaz_json({"anahtar": k._json_anahtari("kalibrasyon"), "lumoda": lumoda, "kollar": sonuc}, k.dizin / "kalibrasyon.json")


def blok_manset(k: Kosucu) -> None:
    k.hazirla("manset", "manset", [KolIsi(ad, a, _yollar()) for ad, a in k.ayarlar().items()])
    kol, gecen = olcu.manset_kolu(k.manset())
    k.gunluk(f"[manset] manşet kolu: {kol or 'yok (koşulu geçen kol yok)'}; geçenler: {', '.join(gecen) or '—'}")


def blok_duyarlilik(k: Kosucu) -> None:
    olcumler = tuple(o for x in s.AYIRMA_IZGARA for o in _yollar(x))
    a = k.ayarlar()
    k.hazirla("duyarlilik", "manset", [KolIsi(ad, a[ad], olcumler) for ad in k._duyarlilik_kollari()])


def blok_sinir(k: Kosucu) -> None:
    kol, ayarlar = k._sinir_ayarlari()
    k.hazirla("sinir", "manset", [KolIsi(kol, a, _yollar()) for a in ayarlar.values()])


def blok_ucyil(k: Kosucu) -> None:
    k.hazirla("ucyil", "kal", [KolIsi(ad, a, _yollar()) for ad, a in k.ayarlar().items()])


def tam_isi(pencere: tuple, ayar: Ayar, oku: parca.Oku) -> dict:
    g = girdi.kol_girdisi(oku(*map(pd.Timestamp, pencere)), *pencere)
    u = tam.uzaklik(tam.ornekler(g, s.TAM_ORNEK, s.TAM_TOHUM), ayar)
    return {"ornek": u.ornek.to_dict("records"), "ortalama": u.ortalama.to_dict(), "en_kotu": u.en_kotu.to_dict()}


def blok_tam(k: Kosucu) -> None:
    d = k._kos("tam", [("tam", 1.0, (tam_isi, k.pencereler["manset"], k.ayarlar()["K5"], k.oku))])["tam"]
    parca.yaz_json({"anahtar": k._json_anahtari("tam"), **d}, k.dizin / "tam.json")


PARAMETRELER = ("KAL", "MANSET", "YOLLAR", "N_IZGARA", "DALGA_IZGARA_K3", "DALGA_IZGARA_K4", "SON_IZGARA", "AKSAM_IZGARA",
                "ERTELE_IZGARA", "YEREL_TUR", "GEC_PAYI", "MESAI_KATI", "AYIRMA_SN", "AYIRMA_IZGARA", "EN_COK_SIPARIS", "SINIR_IZGARA",
                "PLAN_HIZI_M_SN", "PLAN_SATIR_SN", "HAVUZ_UST", "TAM_ORNEK", "TAM_TOHUM")


def blok_olc(k: Kosucu) -> None:
    man, (sinir_kolu, sinir), tam_d, sonradan_d = k.manset(), k.sinir(), k._json("tam"), k._json("sonradan")
    kol, gecen = olcu.manset_kolu(man)
    for ad, a in k.ayarlar().items():
        for p in k.pencereler:
            k._butunluk(p, KolIsi(ad, a, ()))
    defter = {ad: k.defter(ad)["parcalar"].values() for ad in k.pencereler}
    demo_d, demo_ozeti = hikaye.demo(k, kol)
    for ad, x in demo_d["kollar"].items():
        x |= {"manset_gec": {"magaza": man[ad][0]["kesimi_kacan_magaza"], "online": man[ad][0]["kesimi_kacan_online"]},
              "gecti": ad == "K0" or ad in gecen}
    parca.yaz_json(demo_d, k.dizin / "demo.json", girinti=None)
    parca.yaz_json({
        "anahtarlar": k.anahtarlar,
        "parametreler": {ad: getattr(s, ad) for ad in PARAMETRELER},
        "pencere": {ad: {"gun": sum(len(p["gun"]) for p in d), **{x: sum(p[x] for p in d) for x in ("emir", "online", "satir")}}
                    for ad, d in defter.items()},
        "kalibrasyon": k.kalibrasyon(),
        "dalgalar": [{"dalga_dk": a.dalga_dk, "olcum": k.ozet("kal", "K3", a, 0)} for a in kollar.KOLLAR["K3"].izgara()],
        "ayarlar": {ad: dataclasses.asdict(a) for ad, a in k.ayarlar().items()},
        "manset_kolu": kol, "gecen": gecen,
        "manset": man,
        "yillar": {yil: k.manset(yil) for yil in sorted({p.bas.year for p in k.parcalar["manset"]})},
        "duyarlilik": k.duyarlilik(),
        "sinir": {"kol": sinir_kolu, "olcum": sinir},
        "ikibinuc": k.ikibinuc(),
        "tam": tam_d,
        "sonradan": sonradan_d,
        "ayristir": k._json("ayristir"),
        "birlesim": k._json("birlesim"),
        "sahne": hikaye.sahne(k, kol),
        "gecler": hikaye.gecler(k, kol),
        "doluluk": hikaye.doluluk(k, kol),
        "demo": demo_ozeti,
        "yayimlanan": {ad: olcu.topla([p["yayimlanan"] for p in d]) if k.yayim else None for ad, d in defter.items()},
    }, k.dizin / "kosu.json")
    k.gunluk(f"[olc] kosu.json ve demo.json ({(k.dizin / 'demo.json').stat().st_size / 1024:.0f} KB) yazıldı; manşet kolu {kol}")


BLOKLAR = {"kalibre": blok_kalibre, "manset": blok_manset, "duyarlilik": blok_duyarlilik, "sinir": blok_sinir,
           "ucyil": blok_ucyil, "tam": blok_tam, "sonradan": sonradan.blok, "ayristir": birlesim.blok, "olc": blok_olc}


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="python -m toplama_opt.kosucu", description=__doc__.split("\n")[0])
    a.add_argument("bloklar", nargs="+", choices=list(BLOKLAR))
    a.add_argument("--isci", type=int, default=ISCI)
    a.add_argument("--dizin", type=Path, default=CIKTI)
    a = a.parse_args(argv)
    gunluk = Gunluk(a.dizin / "kosu.log")
    k = Kosucu(a.dizin, a.isci, gunluk=gunluk)
    gunluk(f"koşu: {' '.join(a.bloklar)}; {a.isci} işçi; pid {os.getpid()}; anahtar {k.olcum_anahtari} (gruplar {k.grup_anahtari})")
    for ad in a.bloklar:
        bas = time.time()
        try:
            BLOKLAR[ad](k)
        except Exception as e:
            gunluk(f"[{ad}] HATA: {type(e).__name__}: {e}\n{traceback.format_exc()}koşu durdu")
            return 1
        gunluk(f"[{ad}] bitti: {(time.time() - bas) / 60:.1f} dk; ana süreç tepe bellek {tepe_bellek_mb():.0f} MB")
    gunluk("koşu bitti")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

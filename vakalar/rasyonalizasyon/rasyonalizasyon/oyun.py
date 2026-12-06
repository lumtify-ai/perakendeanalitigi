"""Oyun: kolları yollarda kurar, koşar (`izgara`) ve önbellekteki koşuları ölçer (`olc`) (spec §4, §5; Ruling R13,
R15, R19).

    .venv/Scripts/python -m rasyonalizasyon.oyun izgara --blok yol0               # yol 0: lumoda + 4 kol × 2 sezon
    .venv/Scripts/python -m rasyonalizasyon.oyun izgara --blok yollar --blok derinlik --olc
    .venv/Scripts/python -m rasyonalizasyon.oyun olc --yol 0                      # yalnız önbellekten; koşmaz
    ... --olcek KUCUK                                                              # cikti/kucuk/

Bu modül ölçüm tarafındadır (`simulasyon.KOSU_DISI`; `tests/test_sizinti.py` `OLCUM_MODULLERI`): kararları karar
modüllerinden (`kaynak`, `gecis`, `kural`, `model`) kurar, kâhin girdisini `hakem`'den **argüman** olarak verir,
koşuyu `simulasyon.kos`'la yapar, `olcutler`'le ölçer.

**Koşum** (`Kosum`, `izgara`). Bir koşu tek oyun sezonudur (Lumoda koşusu sezonsuz, bütün option'lar). Adlar:
Lumoda `lumoda` / `y<p>_lumoda`; kol `<kol>_<sezon>` / `y<p>_<kol>_<sezon>`; derinlik taraması `kural_d05_<sezon>`,
`kural_d20_<sezon>` (yol öneki aynı). Bloklar: `yol0` (yol 0: lumoda + `kural`, `model`, `kahin_talep`, `kahin_pay`
× 2 sezon; 9), `yollar` (yol 1–4 aynısı; 36), `derinlik` (`kural` %5 ve %20, 5 yol × 2 sezon; 20). Toplam 65.

**Yol** (`Yol`). Yolun Lumoda koşusu `simulasyon.kos("lumoda" | "y<p>_lumoda", carpan=None)`. Kararın girdileri
(adaylar, geçmiş, marj, geçiş payı) bir DuckDB bağlantısından, `kaynak` kapısıyla: TAM yol 0'da yayımlanan v4
(`perakende_analitik.kaynak.baglan()`, `PERAKENDE_V4_DB`), başka her yolda (ve KÜÇÜK dünyada yol 0'da da) yolun
Lumoda koşusunun yayımlanan biçimi (`simulasyon.yayimlanan`; `cikti/yayimlanan/`'da kalır, yeniden kullanılır).
`kaynak_kimligi` bu kaynağı adlandırır: `v4:<dosya parmak izi>` ya da `kosu:<Lumoda anahtarı>`.

- **Geçiş payı** (`Yol.pay`): `gecis.gecis_payi(kaynak.grup_durumlari(con, t), kaynak.gunluk_satis(con, t))`,
  `t = kaynak.karar_ani`. İki okuma TAM'da sezon başına 1–3 dk; girdiler ve pay (kaynak kimliği, sezon, kod özeti)
  başına `cikti/girdiler/`'de Parquet (yeniden başlatılan ızgara okumaz).
- **Kollar** (`Yol.girdi`, `Yol.karar`; spec §4):

      lumoda        çarpan None
      kural         kural.kes(adaylar, KURAL_DERINLIK)          (derinlik bloğu: 0,05 ve 0,20)
      model         Girdi(pay = yolun gecis_payi, talep = None)  → model.carpan(g, model.degerle(g))
      kahin_talep   Girdi(pay = yolun gecis_payi, talep = hakem.gercek_talep(yolun Lumoda koşusu, sezon))
      kahin_pay     Girdi(pay = hakem.gercek_pay(), talep = None)

  `Girdi` sezon başına bir kez `model.girdi_kur(con, sezon, pay=yolun payı)` ile kurulur; kâhinler onun `pay` ya da
  `talep` alanı değiştirilmiş kopyasıdır (`dataclasses.replace`; adaylar, geçmiş ve marj pay ve talepten bağımsız).
  Gizli girdi yalnız `hakem`'den gelir; `model`'in `Girdi.talep`'i None'dır (test).
- **Karar kaydı** (`cikti/kararlar/<ad>.json`, `<ad>_degerle.parquet`): çarpan haritası, kesilenler, `degerle`
  özeti, modelin payı, kaynak kimliği, yolun Lumoda anahtarı ve karar kodu özeti (`karar_kodu`: karar modüllerinin
  ve `hakem`'in dosyaları, bu modülün karar yöntemlerinin kaynağı). Üçü de tutarsa karar yeniden hesaplanmaz.
  Lumoda anahtarı ayrıca gerekir: TAM yol 0'da kaynak kimliği yayımlanan v4'ün parmak izidir, ama `kahin_talep`'in
  talebi yolun Lumoda koşusundan gelir; simülasyon kodu değişip Lumoda yeni anahtar alırsa eski kâhin kararı bayat
  sayılmalı (yoksa eski çarpan yeni Lumoda'ya karşı koşulup ölçülürdü). Anahtar `simulasyon.hazirla`'dan, koşmadan.

**Hiç kesmeyen kol** (Ruling R13, R19, R20). Çarpanı boş kol (`model`, `kahin_pay`, `kahin_talep`; gerçek veride
beklenen bulgu) Lumoda'nın
kendisidir: koşusu yolun Lumoda koşusu (aynı anahtar, önbellekten), kaydı `kesilen_sayi: 0`, `lumoda_ile_ayni: True`,
katkı farkı 0.

**Durma** (Ruling R19, R20 daraltır; `kos_izgara(dur=True)`). `kural` hiç option kesmezse ızgara durur
(`Durdur`). Boş disk `DISK_PAYI_GB`'ın altına inerse yeni koşu başlamaz (`Durdur`). `olc` sonunda `durdurmalar`
(sıfır kesen `kural`, düşen korunum) `oyun.json` `durdur`'a yazılır; CLI çıkış kodu 3.

**Bellek** (Görev 2 notu: iki TAM dünya aynı anda bellekte kalabilir). Yeni koşulan her koşudan sonra
`simulasyon.dunya.cache_clear()`: ızgara bir anda tek dünya tutar (çarpanlı dünyalar zaten koşuya özgü).

**İlerleme.** Her koşum `cikti/ilerleme.jsonl`'a bir satır (İlk Sevkiyat `oyun._ilerleme`): süre, önbellekten mi,
kesilen, anahtar, motor süresi, koşunun ve sürecin tepe belleği, önbellek dizininin boyu, boş disk. Izgara yeniden
başlatılınca önbellekteki koşuları koşmaz (`simulasyon.kos`).

**Ölçüm** (`olc`; koşmaz). Ölçülecek her koşu önce doğrulanır: yolun Lumoda koşusu önbellekte, kolun karar kaydı
var ve güncel, çarpanından kurulan anahtar önbellekte; biri eksikse `LookupError` ve hiçbir şey koşulmaz. Sonra
`oyun.json`:

    kosular[ad]   Lumoda: sezon başına katki, teshis (kesilensiz), korunum. Kol: kesilen liste ve sayı, çarpan özeti,
                  degerle özeti (model ve kâhinler), katki, katki_fark (= kol − aynı yolun Lumoda'sı, aynı sezon),
                  teshis, korunum, gecerli, artis (istenen ↔ verilen ek ilk alım; Ruling R3, R15), koşu süresi ve
                  belleği, ölçüm kodu
    yollar[yol]   kaynak kimliği, Lumoda anahtarı, sezon başına gecis_hatasi (modelin payı ↔ hakem.gercek_pay)
    bedel[etiket][sezon | "toplam"]   olcutler.bedel (yol başına katkı farkı; medyan, önde yol) + farklar
    durdur        Ruling R19 ihlalleri

Kayıt koşu anahtarı, Lumoda anahtarı, karar kodu ve ölçüm kodu (`olcum_kodu`) tutarsa yeniden ölçülmez (`zorla`).
Ölçümde dünya (`motor.dunya(olcek)`, teşhisin MOQ fazlası ve markdown TL'si için) bir kez kurulur.
"""

import argparse
import dataclasses
import functools
import gc
import hashlib
import inspect
import json
import shutil
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from allocation import motor
from allocation import oyun as al_oyun
from markdown import olcutler as md_olcutler
from perakende_analitik import kaynak as ortak_kaynak
from perakende_analitik import stok as ortak_stok

from rasyonalizasyon import gecis, hakem, kaynak, kural, model, olcutler, sabitler, simulasyon

CIKTI = simulasyon.PAKET_KOKU.parent / "cikti"
LUMODA = "lumoda"
KARAR_KOLLARI = tuple(k for k in sabitler.KOLLAR if k != LUMODA)
DURAN_KOLLAR = ("kural",)          # Ruling R19/R20: sıfır keserse ızgara durur (kahin_talep'in sıfırı bulgudur)
BLOKLAR = ("yol0", "yollar", "derinlik")
EK_DERINLIKLER = tuple(d for d in sabitler.DERINLIK_TARAMASI if d != sabitler.KURAL_DERINLIK)
DISK_PAYI_GB = 15.0
# OLCUM_SURUMU: ölçümü değiştiren ama olcum_kodu()'nun kapsamı dışında kalan her düzeltmede bir artırılır
OLCUM_SURUMU = 1


class Durdur(RuntimeError):
    """Ruling R19/R20: ızgara durur (sıfır kesen `kural`, disk)."""


# ---------------------------------------------------------------------------
# Koşum ve ızgara
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Kosum:
    """Izgaranın bir koşusu (modül notu). `derinlik` yalnız `kural`'ın tarama değerleri (`EK_DERINLIKLER`);
    varsayılan derinlik (`KURAL_DERINLIK`) None'dır."""

    yol: int
    sezon: str | None
    kol: str
    derinlik: float | None = None

    def __post_init__(self):
        if self.yol not in sabitler.YOLLAR or isinstance(self.yol, bool):
            raise ValueError(f"yol {sabitler.YOLLAR}'den biri olmalı: {self.yol!r}")
        if self.kol not in sabitler.KOLLAR:
            raise ValueError(f"kol {sabitler.KOLLAR}'den biri olmalı: {self.kol!r}")
        if self.kol == LUMODA:
            if self.sezon is not None or self.derinlik is not None:
                raise ValueError("Lumoda koşusu sezonsuz ve derinliksizdir")
        elif self.sezon not in sabitler.OYUN_SEZONLARI:
            raise ValueError(f"kol tek bir oyun sezonunda koşar {sabitler.OYUN_SEZONLARI}: {self.sezon!r}")
        if self.derinlik is not None and (self.kol != "kural" or self.derinlik not in EK_DERINLIKLER):
            raise ValueError(f"derinlik yalnız kural'ın tarama değerleri {EK_DERINLIKLER} (varsayılan None): "
                             f"{self.kol!r}, {self.derinlik!r}")

    @property
    def etiket(self) -> str:
        """Kol ve derinlik (`kural`, `kural_d05`, …): bedel tablosunun satırı."""
        return self.kol if self.derinlik is None else f"{self.kol}_d{round(100 * self.derinlik):02d}"

    @property
    def ad(self) -> str:
        on = "" if self.yol == 0 else f"y{self.yol}_"
        return f"{on}{LUMODA}" if self.kol == LUMODA else f"{on}{self.etiket}_{self.sezon}"


def _yol_kosumlari(yol: int) -> list[Kosum]:
    return [Kosum(yol, None, LUMODA)] + [Kosum(yol, s, kol) for s in sabitler.OYUN_SEZONLARI for kol in KARAR_KOLLARI]


def izgara(blok: str) -> list[Kosum]:
    """Bloğun koşumları, koşu sırasıyla (modül notu)."""
    if blok == "yol0":
        return _yol_kosumlari(0)
    if blok == "yollar":
        return [k for p in sabitler.YOLLAR if p != 0 for k in _yol_kosumlari(p)]
    if blok == "derinlik":
        return [Kosum(p, s, "kural", d) for p in sabitler.YOLLAR for s in sabitler.OYUN_SEZONLARI
                for d in EK_DERINLIKLER]
    raise ValueError(f"blok {BLOKLAR}'den biri olmalı: {blok!r}")


# ---------------------------------------------------------------------------
# Ortam
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Ortam:
    """Koşuların nerede ve hangi ölçekte yapıldığı (TAM varsayılan; testler KÜÇÜK, geçici dizinlerde)."""

    olcek: str = "tam"
    onbellek: Path = simulasyon.KOSU_DIZINI
    cikti: Path = CIKTI

    def __post_init__(self):
        olcek = str(self.olcek).lower()
        if olcek not in motor.OLCEKLER:
            raise ValueError(f"ölçek {sorted(motor.OLCEKLER)}'den biri olmalı: {self.olcek!r}")
        object.__setattr__(self, "olcek", olcek)
        object.__setattr__(self, "onbellek", Path(self.onbellek))
        object.__setattr__(self, "cikti", Path(self.cikti))

    oyun_yolu = property(lambda self: self.cikti / "oyun.json")
    ilerleme_yolu = property(lambda self: self.cikti / "ilerleme.jsonl")
    kararlar = property(lambda self: self.cikti / "kararlar")
    girdiler = property(lambda self: self.cikti / "girdiler")
    yayimlanan = property(lambda self: self.cikti / "yayimlanan")

    def yayimlanan_v4_mu(self, yol: int) -> bool:
        """TAM yol 0 yayımlanan v4'ten öğrenir; başka her yol (ve KÜÇÜK yol 0) Lumoda koşusunun yayımlanan
        biçiminden."""
        return int(yol) == 0 and self.olcek == "tam"


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------


def _sha(x) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def _metin(yol) -> str:
    return Path(yol).read_bytes().replace(b"\r\n", b"\n").decode("utf-8")


def _kaynak_metni(nesne) -> str:
    return inspect.getsource(nesne).replace("\r\n", "\n")


def _saf(x):
    """JSON'a yazılan biçim (numpy türleri Python'a, anahtarlar str): bellekteki kayıt diskteki kayıtla aynı olsun."""
    if isinstance(x, dict):
        return {str(a): _saf(v) for a, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_saf(v) for v in x]
    if isinstance(x, np.generic):
        return x.item()
    if isinstance(x, pd.Timestamp):
        return x.date().isoformat()
    return x


def _parquet_yaz(df: pd.DataFrame, yol: Path) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(yol.name + ".yaziliyor")
    df.to_parquet(gecici, index=False)
    gecici.replace(yol)


def _dizin_mb(dizin: Path) -> float:
    return round(sum(p.stat().st_size for p in Path(dizin).rglob("*") if p.is_file()) / 1e6, 1)


def _bos_disk_gb(yol: Path) -> float:
    yol = Path(yol)
    while not yol.exists():
        yol = yol.parent
    return round(shutil.disk_usage(yol).free / 1e9, 1)


def _birak() -> None:
    """Süreç içi dünyaları bırakır (modül notu, "Bellek")."""
    simulasyon.dunya.cache_clear()
    gc.collect()


# ---------------------------------------------------------------------------
# Yol: kaynak, geçiş payı, girdiler, kararlar
# ---------------------------------------------------------------------------


class Yol:
    """Bir yolun Lumoda koşusu, karar kaynağı, geçiş payı ve kolların kararları (modül notu), tembel."""

    def __init__(self, yol: int, ortam: Ortam):
        self.yol, self.ortam = int(yol), ortam
        self._pay: dict[str, pd.DataFrame] = {}
        self._taban: dict[str, model.Girdi] = {}
        self._adaylar: dict[str, pd.DataFrame] = {}

    # --- Lumoda ve kaynak ---------------------------------------------------

    @property
    def lumoda_adi(self) -> str:
        return Kosum(self.yol, None, LUMODA).ad

    def lumoda_hazirligi(self) -> simulasyon.Hazirlik:
        return simulasyon.hazirla(self.lumoda_adi, yol=self.yol, carpan=None, parametreler={}, olcek=self.ortam.olcek)

    @functools.cached_property
    def lumoda_anahtari(self) -> str:
        """Yolun Lumoda koşusunun anahtarı (koşmadan; karar kaydının kimliğinde)."""
        return self.lumoda_hazirligi().anahtar

    @functools.cached_property
    def lumoda(self):
        """Yolun Lumoda koşusu (önbellekten ya da koşulur; tembel kayıt)."""
        k = simulasyon.kos(self.lumoda_adi, yol=self.yol, carpan=None, parametreler={}, onbellek=self.ortam.onbellek,
                           olcek=self.ortam.olcek, tembel=True)
        if not k.onbellekten:
            _birak()
        return k

    @functools.cached_property
    def kaynak_kimligi(self) -> str:
        if self.ortam.yayimlanan_v4_mu(self.yol):
            return "v4:" + json.dumps(motor.veri_parmak_izi(), ensure_ascii=False)
        return f"kosu:{self.lumoda.meta['anahtar']}"

    def _veritabani(self) -> Path:
        """Yolun Lumoda koşusunun yayımlanan biçimi (`cikti/yayimlanan/`; yoksa kurulur)."""
        a = self.lumoda.meta["anahtar"]
        hedef = self.ortam.yayimlanan / f"{self.lumoda.meta['ad']}_{a[:20]}_yayimlanan.duckdb"
        if not hedef.exists():
            gecici = self.ortam.yayimlanan / f".yaziliyor_{self.lumoda_adi}"
            shutil.rmtree(gecici, ignore_errors=True)
            yol = simulasyon.yayimlanan(self.lumoda, gecici)
            yol.replace(hedef)
            shutil.rmtree(gecici, ignore_errors=True)
            gc.collect()
        return hedef

    @contextmanager
    def baglanti(self):
        """Kararın girdilerinin DuckDB bağlantısı (modül notu), salt okunur."""
        if self.ortam.yayimlanan_v4_mu(self.yol):
            con = ortak_kaynak.baglan()
        else:
            con = duckdb.connect(str(self._veritabani()), read_only=True)
        try:
            yield con
        finally:
            con.close()

    # --- Geçiş payı ---------------------------------------------------------

    def _girdi_yolu(self, sezon: str, tur: str, ozet: str) -> Path:
        return self.ortam.girdiler / f"{self.lumoda_adi}_{sezon}_{tur}_{ozet[:16]}.parquet"

    def pay(self, sezon: str) -> pd.DataFrame:
        """Yolun geçiş payı, `gecis.gecis_payi` şeması (modül notu; diskte önbellekli)."""
        if sezon not in self._pay:
            okuma = _sha([self.kaynak_kimligi, sezon, okuma_kodu()])
            p_yolu = self._girdi_yolu(sezon, "pay", _sha([okuma, _metin(gecis.__file__)]))
            if p_yolu.exists():
                pay = pd.read_parquet(p_yolu)
            else:
                o_yolu, s_yolu = (self._girdi_yolu(sezon, t, okuma) for t in ("olaylar", "satis"))
                if o_yolu.exists() and s_yolu.exists():
                    olaylar, satis = pd.read_parquet(o_yolu), pd.read_parquet(s_yolu)
                else:
                    with self.baglanti() as con:
                        t = kaynak.karar_ani(con, sezon)
                        olaylar = kaynak.grup_durumlari(con, t)
                        satis = kaynak.gunluk_satis(con, t)
                    _parquet_yaz(olaylar, o_yolu)
                    _parquet_yaz(satis, s_yolu)
                pay = gecis.gecis_payi(olaylar, satis)
                del olaylar, satis
                gc.collect()
                _parquet_yaz(pay, p_yolu)
            self._pay[sezon] = pay
        return self._pay[sezon].copy()

    # --- Girdiler ve kararlar -------------------------------------------------

    def adaylar(self, sezon: str) -> pd.DataFrame:
        if sezon in self._taban:
            return self._taban[sezon].adaylar
        if sezon not in self._adaylar:
            with self.baglanti() as con:
                self._adaylar[sezon] = kaynak.adaylar(con, sezon)
        return self._adaylar[sezon]

    def girdi(self, ks: Kosum) -> model.Girdi:
        """`model` ve kâhinlerin `Girdi`'si (modül notu, "Kollar")."""
        if ks.yol != self.yol or ks.kol not in ("model", "kahin_talep", "kahin_pay"):
            raise ValueError(f"{ks.ad}: Girdi yalnız bu yolun model ve kâhin kollarına (yol {self.yol})")
        if ks.sezon not in self._taban:
            pay = self.pay(ks.sezon)
            with self.baglanti() as con:
                self._taban[ks.sezon] = model.girdi_kur(con, ks.sezon, pay=pay)
        g = self._taban[ks.sezon]
        if ks.kol == "kahin_talep":
            return dataclasses.replace(g, talep=hakem.gercek_talep(self.lumoda, ks.sezon))
        if ks.kol == "kahin_pay":
            return dataclasses.replace(g, pay=hakem.gercek_pay())
        return g

    def karar_yolu(self, ks: Kosum) -> Path:
        return self.ortam.kararlar / f"{ks.ad}.json"

    def kayitli_karar(self, ks: Kosum) -> dict | None:
        """Güncel karar kaydı (karar kodu, kaynak kimliği ve yolun Lumoda anahtarı tutuyorsa; modül notu) ya da None.
        Lumoda anahtarı olmayan eski kayıt bayattır."""
        k = al_oyun.json_oku(self.karar_yolu(ks))
        if (k.get("karar_kodu") == karar_kodu() and k.get("kaynak_kimligi") == self.kaynak_kimligi
                and k.get("lumoda_anahtar") == self.lumoda_anahtari):
            return k
        return None

    def karar(self, ks: Kosum) -> dict:
        """Kolun kararı ve kaydı (modül notu): çarpan haritası (boş: hiç kesmeyen kol), kesilenler, özetler."""
        if ks.kol == LUMODA or ks.yol != self.yol:
            raise ValueError(f"{ks.ad}: karar yalnız bu yolun (yol {self.yol}) karar kollarına")
        eski = self.kayitli_karar(ks)
        if eski is not None:
            return eski
        t0 = time.perf_counter()
        d = pay = None
        if ks.kol == "kural":
            c = kural.kes(self.adaylar(ks.sezon), sabitler.KURAL_DERINLIK if ks.derinlik is None else ks.derinlik)
        else:
            g = self.girdi(ks)
            d = model.degerle(g)
            c = model.carpan(g, d)
            pay = g.pay
        c = dict(sorted(c.items()))
        h = simulasyon.hazirla(ks.ad, yol=self.yol, carpan=c, parametreler={"sezon": ks.sezon},
                               olcek=self.ortam.olcek) if c else self.lumoda_hazirligi()
        kayit = {
            "ad": ks.ad, "yol": ks.yol, "kol": ks.kol, "sezon": ks.sezon, "derinlik": ks.derinlik,
            "etiket": ks.etiket, "kaynak_kimligi": self.kaynak_kimligi, "lumoda_anahtar": self.lumoda_anahtari,
            "karar_kodu": karar_kodu(),
            "karar_sn": round(time.perf_counter() - t0, 1),
            "carpan": c, "kesilen": sorted(o for o, v in c.items() if v == 0.0),
            "lumoda_ile_ayni": not c, "anahtar": h.anahtar,
            "degerle_ozeti": None if d is None else degerle_ozeti(d),
            "pay_kaynagi": None if pay is None else ("hakem" if ks.kol == "kahin_pay" else "gecis"),
            "pay": None if pay is None else pay.to_dict("records"),
        }
        kayit.update(carpan_ozeti(c))
        if d is not None:
            _parquet_yaz(d, self.ortam.kararlar / f"{ks.ad}_degerle.parquet")
            kayit["degerle_tablosu"] = f"kararlar/{ks.ad}_degerle.parquet"
        kayit = _saf(kayit)
        al_oyun.json_yaz(self.karar_yolu(ks), kayit)
        return kayit

    def kosu(self, ks: Kosum, karar: dict | None):
        """Koşumun tembel kaydı (önbellekten ya da koşulur); hiç kesmeyen kolda yolun Lumoda koşusu."""
        if ks.kol == LUMODA or not karar["carpan"]:
            return self.lumoda
        return simulasyon.kos(ks.ad, yol=self.yol, carpan=karar["carpan"], parametreler={"sezon": ks.sezon},
                              onbellek=self.ortam.onbellek, olcek=self.ortam.olcek, tembel=True)

    def hazirlik(self, ks: Kosum, karar: dict | None) -> simulasyon.Hazirlik:
        if ks.kol == LUMODA or not karar["carpan"]:
            return self.lumoda_hazirligi()
        return simulasyon.hazirla(ks.ad, yol=self.yol, carpan=karar["carpan"], parametreler={"sezon": ks.sezon},
                                  olcek=self.ortam.olcek)


def carpan_kur(ks: Kosum, Y: Yol | None = None, ortam: Ortam | None = None) -> dict[str, float] | None:
    """Kolun ilk alım çarpanı haritası: `lumoda` → None; `kural` → `kural.kes`; `model` ve kâhinler →
    `model.carpan(g, model.degerle(g))` (boş harita: hiç kesmeyen kol). Yol p > 0'da girdiler o yolun Lumoda
    koşusunun yayımlanan biçiminden (`Yol`)."""
    if ks.kol == LUMODA:
        return None
    Y = Yol(ks.yol, ortam or Ortam()) if Y is None else Y
    return dict(Y.karar(ks)["carpan"])


def degerle_ozeti(d: pd.DataFrame) -> dict:
    net = d["net"].astype(float)
    en_dusuk = d.assign(net=net).nsmallest(5, "net")[["option_id", "net"]]
    return {"n": len(d), "kes": int(d["kes"].sum()), "net_negatif": int((net < 0).sum()),
            "beklenen_tasi": float(d["beklenen_tasi"].sum()), "beklenen_kes": float(d["beklenen_kes"].sum()),
            "net_toplam": float(net.sum()), "net_min": float(net.min()), "net_medyan": float(net.median()),
            "net_max": float(net.max()), "en_dusuk_net": en_dusuk.to_dict("records")}


def carpan_ozeti(c: dict) -> dict:
    v = np.array(list(c.values()), dtype=float)
    return {"kesilen_sayi": int((v == 0).sum()), "artan_sayi": int((v > 1).sum()),
            "carpan_en_buyuk": float(v.max()) if (v > 1).any() else None}


# ---------------------------------------------------------------------------
# Izgara koşusu
# ---------------------------------------------------------------------------


def _ilerleme(ortam: Ortam, ad: str, sn: float, onbellekten: bool, **ek) -> None:
    al_oyun._ilerleme(ad, sn, onbellekten, ortam.ilerleme_yolu, **ek)


def kos_kosum(ks: Kosum, Y: Yol, *, dur: bool = True):
    """Koşumun kararı ve koşusu (modül notu; R19 durması, disk denetimi, dünya bırakma). Tembel kaydı döndürür."""
    t0 = time.perf_counter()
    karar = None if ks.kol == LUMODA else Y.karar(ks)
    if karar is not None and dur and ks.kol in DURAN_KOLLAR and karar["kesilen_sayi"] == 0:
        _ilerleme(Y.ortam, ks.ad, time.perf_counter() - t0, False, durdu="R19: hiç option kesmedi")
        raise Durdur(f"{ks.ad}: hiç option kesmedi (Ruling R19; ızgara durdu)")
    h = Y.hazirlik(ks, karar)
    onceden = simulasyon.onbellekte_mi(h, Y.ortam.onbellek)
    if not onceden:
        bos = _bos_disk_gb(Y.ortam.onbellek)
        if bos < DISK_PAYI_GB:
            raise Durdur(f"{ks.ad}: boş disk {bos} GB < {DISK_PAYI_GB} GB (ızgara durdu)")
    k = Y.kosu(ks, karar)
    if not onceden:
        _birak()
    ek = {} if karar is None else {"kesilen_sayi": karar["kesilen_sayi"], "artan_sayi": karar["artan_sayi"],
                                   "lumoda_ile_ayni": karar["lumoda_ile_ayni"], "karar_sn": karar["karar_sn"]}
    _ilerleme(Y.ortam, ks.ad, time.perf_counter() - t0, onceden, anahtar=k.meta["anahtar"][:20], **ek,
              motor_sn=k.meta.get("motor_sn"), kosu_sn=k.meta.get("sure_sn"), tepe_gb=k.meta.get("tepe_bellek_gb"),
              surec_tepe_gb=motor._tepe_bellek_gb(), kosu_mb=_dizin_mb(k.dizin),
              bos_disk_gb=_bos_disk_gb(Y.ortam.onbellek))
    return k


def _liste(bloklar, yol: int | None) -> list[Kosum]:
    bloklar = (bloklar,) if isinstance(bloklar, str) else tuple(bloklar)
    liste = list(dict.fromkeys(k for b in bloklar for k in izgara(b)))
    if yol is not None:
        liste = [k for k in liste if k.yol == int(yol)]
    return liste


def kos_izgara(bloklar, ortam: Ortam | None = None, *, yol: int | None = None, dur: bool = True) -> None:
    """Blokların koşumlarını sırayla koşar (önbellekteki koşulmaz; modül notu)."""
    ortam = Ortam() if ortam is None else ortam
    Y = None
    for ks in _liste(bloklar, yol):
        if Y is None or Y.yol != ks.yol:
            Y = None
            gc.collect()
            Y = Yol(ks.yol, ortam)
        kos_kosum(ks, Y, dur=dur)


# ---------------------------------------------------------------------------
# Ölçüm
# ---------------------------------------------------------------------------


def lumoda_olcumu(lum, sezon: str, w) -> dict:
    """Lumoda koşusunun bir sezonu: katki, teshis (kesilensiz), korunum."""
    k = olcutler.katki(lum, sezon)
    return {"katki": k, "teshis": olcutler.teshis(lum, lum, [], sezon, w=w, katki_k=k),
            "korunum": olcutler.korunum(lum, lum, [], sezon, katki_k=k)}


def kol_olcumu(k, lum, karar: dict, sezon: str, w, lum_sezon: dict) -> dict:
    """Kol koşusunun ölçümü (modül notu); hiç kesmeyen kolda Lumoda'nınki."""
    if karar["lumoda_ile_ayni"]:
        o = {a: lum_sezon[a] for a in ("katki", "teshis", "korunum")}
        o["artis"] = olcutler.artis(lum, lum, {}, sezon)
    else:
        kt = olcutler.katki(k, sezon)
        o = {"katki": kt, "teshis": olcutler.teshis(k, lum, karar["kesilen"], sezon, w=w, katki_k=kt),
             "korunum": olcutler.korunum(k, lum, karar["kesilen"], sezon, katki_k=kt),
             "artis": olcutler.artis(k, lum, karar["carpan"], sezon)}
    o["katki_fark"] = float(o["katki"]["katki"] - lum_sezon["katki"]["katki"])
    o["gecerli"] = all(bool(v) for v in o["korunum"].values())
    return o


def bedel_tablosu(kosular: dict) -> dict:
    """`bedel[etiket][sezon | "toplam"]`: yol başına katkı farkından `olcutler.bedel` ve farklar. Toplam iki
    sezonu da ölçülmüş yollarda."""
    farklar: dict = {}
    for r in kosular.values():
        if r.get("kol") in (None, LUMODA) or "katki_fark" not in r:
            continue
        farklar.setdefault(r["etiket"], {}).setdefault(r["sezon"], {})[int(r["yol"])] = float(r["katki_fark"])
    sonuc = {}
    for etiket, sz in sorted(farklar.items()):
        b = {s: {**olcutler.bedel(f), "farklar": {str(y): v for y, v in sorted(f.items())}} for s, f in sorted(sz.items())}
        ortak = set.intersection(*(set(sz.get(s, {})) for s in sabitler.OYUN_SEZONLARI))
        if ortak:
            t = {y: sum(sz[s][y] for s in sabitler.OYUN_SEZONLARI) for y in sorted(ortak)}
            b["toplam"] = {**olcutler.bedel(t), "farklar": {str(y): v for y, v in t.items()}}
        sonuc[etiket] = b
    return sonuc


def durdurmalar(kayit: dict) -> list[str]:
    """Ruling R19/R20 ihlalleri: sıfır kesen `kural` (`DURAN_KOLLAR`), düşen korunum."""
    sonuc = []
    for ad, r in sorted(kayit.get("kosular", {}).items()):
        if r.get("kol") in DURAN_KOLLAR and r.get("kesilen_sayi") == 0:
            sonuc.append(f"{ad}: hiç option kesmedi")
        korunumlar = {s: v.get("korunum", {}) for s, v in r.get("sezonlar", {}).items()} if "sezonlar" in r \
            else {r.get("sezon"): r.get("korunum", {})}
        for s, kor in korunumlar.items():
            dusen = sorted(a for a, v in kor.items() if not v)
            if dusen:
                sonuc.append(f"{ad} ({s}): korunum düştü {dusen}")
    return sonuc


def _guncel(onceki: dict | None, **alanlar) -> bool:
    return bool(onceki) and all(onceki.get(a) == v for a, v in alanlar.items())


def olc(ortam: Ortam | None = None, *, yol: int | None = None, bloklar=BLOKLAR, zorla: bool = False) -> dict:
    """Önbellekteki koşuları ölçer, `oyun.json`'u yazar (modül notu). Koşmaz: eksik koşu `LookupError`."""
    ortam = Ortam() if ortam is None else ortam
    istenen = _liste(bloklar, yol)
    yollar_sirasi = list(dict.fromkeys(k.yol for k in istenen))
    liste = [k for p in yollar_sirasi for k in [Kosum(p, None, LUMODA)] + [x for x in istenen
                                                                         if x.yol == p and x.kol != LUMODA]]
    # 1. Doğrulama: hepsi önbellekte mi (hiçbir şey koşulmaz)
    Ylar = {p: Yol(p, ortam) for p in yollar_sirasi}
    kararlar = {}
    for ks in liste:
        Y = Ylar[ks.yol]
        if not simulasyon.onbellekte_mi(Y.lumoda_hazirligi(), ortam.onbellek):
            raise LookupError(f"{Y.lumoda_adi}: Lumoda koşusu önbellekte yok (olc koşmaz)")
        if ks.kol == LUMODA:
            continue
        karar = Y.kayitli_karar(ks)
        if karar is None:
            raise LookupError(f"{ks.ad}: güncel karar kaydı yok ({Y.karar_yolu(ks)}; önce izgara)")
        if not simulasyon.onbellekte_mi(Y.hazirlik(ks, karar), ortam.onbellek):
            raise LookupError(f"{ks.ad}: koşu önbellekte yok (olc koşmaz; önce izgara)")
        kararlar[ks.ad] = karar

    # 2. Ölçüm
    kayit = al_oyun.json_oku(ortam.oyun_yolu)
    if kayit.get("olcek", ortam.olcek) != ortam.olcek:
        raise ValueError(f"{ortam.oyun_yolu} {kayit['olcek']} ölçeğinde; bu ölçüm {ortam.olcek}")
    kayit["olcek"] = ortam.olcek
    kosular, yollar = kayit.setdefault("kosular", {}), kayit.setdefault("yollar", {})
    kod = olcum_kodu()
    w = None
    for ks in liste:
        t0 = time.perf_counter()
        Y = Ylar[ks.yol]
        lum = Y.lumoda
        la = lum.meta["anahtar"]
        onceki = None if zorla else kosular.get(ks.ad)
        if ks.kol == LUMODA:
            if _guncel(onceki, anahtar=la, olcum_kodu=kod):
                continue
            w = motor.dunya(ortam.olcek) if w is None else w
            kosular[ks.ad] = _saf({
                "ad": ks.ad, "yol": ks.yol, "kol": LUMODA, "anahtar": la, "olcum_kodu": kod,
                "kaynak_kimligi": Y.kaynak_kimligi, "talep_tohumu": lum.meta.get("talep_tohumu"),
                "motor_sn": lum.meta.get("motor_sn"), "kosu_sn": lum.meta.get("sure_sn"),
                "tepe_bellek_gb": lum.meta.get("tepe_bellek_gb"), "kosu_mb": _dizin_mb(lum.dizin),
                "sezonlar": {s: lumoda_olcumu(lum, s, w) for s in sabitler.OYUN_SEZONLARI},
                "olcum_sn": round(time.perf_counter() - t0, 1)})
        else:
            karar = kararlar[ks.ad]
            k = Y.kosu(ks, karar)
            if _guncel(onceki, anahtar=k.meta["anahtar"], lumoda_anahtar=la, olcum_kodu=kod,
                       karar_kodu=karar["karar_kodu"]):
                continue
            w = motor.dunya(ortam.olcek) if w is None else w
            lum_sezon = kosular[Y.lumoda_adi]["sezonlar"][ks.sezon]
            o = kol_olcumu(k, lum, karar, ks.sezon, w, lum_sezon)
            kosular[ks.ad] = _saf({
                "ad": ks.ad, "yol": ks.yol, "kol": ks.kol, "sezon": ks.sezon, "derinlik": ks.derinlik,
                "etiket": ks.etiket, "anahtar": k.meta["anahtar"], "lumoda_anahtar": la,
                "lumoda_ile_ayni": bool(karar["lumoda_ile_ayni"] and k.meta["anahtar"] == la),
                "karar_kodu": karar["karar_kodu"], "olcum_kodu": kod, "kaynak_kimligi": karar["kaynak_kimligi"],
                "kesilen_sayi": karar["kesilen_sayi"], "kesilen": karar["kesilen"], "artan_sayi": karar["artan_sayi"],
                "carpan_en_buyuk": karar["carpan_en_buyuk"], "degerle_ozeti": karar["degerle_ozeti"],
                "degerle_tablosu": karar.get("degerle_tablosu"), **o,
                "motor_sn": k.meta.get("motor_sn"), "kosu_sn": k.meta.get("sure_sn"),
                "tepe_bellek_gb": k.meta.get("tepe_bellek_gb"), "kosu_mb": _dizin_mb(k.dizin),
                "olcum_sn": round(time.perf_counter() - t0, 1)})
            del k
        r = kosular[ks.ad]
        _ilerleme(ortam, f"olc_{ks.ad}", time.perf_counter() - t0, True, olcum=True,
                  katki_fark=r.get("katki_fark"), gecerli=r.get("gecerli"), surec_tepe_gb=motor._tepe_bellek_gb())
        yollar[str(ks.yol)] = yol_kaydi(Ylar[ks.yol])
        kayit["bedel"] = bedel_tablosu(kosular)
        kayit["durdur"] = durdurmalar(kayit)
        al_oyun.json_yaz(ortam.oyun_yolu, kayit)
    for p in yollar_sirasi:
        yollar[str(p)] = yol_kaydi(Ylar[p])
    kayit["bedel"] = bedel_tablosu(kosular)
    kayit["durdur"] = durdurmalar(kayit)
    al_oyun.json_yaz(ortam.oyun_yolu, kayit)
    del w
    gc.collect()
    return kayit


def yol_kaydi(Y: Yol) -> dict:
    """`oyun.json` `yollar[yol]`: kaynak, Lumoda koşusu, sezon başına geçiş hatası (modelin payı ↔ gerçek)."""
    b = {"yol": Y.yol, "kaynak_kimligi": Y.kaynak_kimligi, "lumoda": Y.lumoda.dizin.name,
         "lumoda_anahtar": Y.lumoda.meta["anahtar"], "talep_tohumu": Y.lumoda.meta.get("talep_tohumu"),
         "gecis_hatasi": {}}
    for s in sabitler.OYUN_SEZONLARI:
        k = Y.kayitli_karar(Kosum(Y.yol, s, "model"))
        if k is not None and k.get("pay"):
            h = olcutler.gecis_hatasi(pd.DataFrame(k["pay"]), hakem.gercek_pay())
            b["gecis_hatasi"][s] = _saf(h.to_dict("records"))
    return b


# ---------------------------------------------------------------------------
# Kod özetleri
# ---------------------------------------------------------------------------


@functools.cache
def okuma_kodu() -> str:
    """Geçiş girdilerinin (`grup_durumlari`, `gunluk_satis`) okuma kodu: `kaynak`, `sabitler` ve ortak paketin
    okuduğu modüller."""
    return _sha({Path(m.__file__).name: _metin(m.__file__) for m in (kaynak, sabitler, ortak_kaynak, ortak_stok)})


@functools.cache
def karar_kodu() -> str:
    """Kararın kodu: karar modülleri, `hakem` (kâhin girdileri), ortak okuma ve bu modülün karar yöntemleri."""
    m = {Path(x.__file__).name: _metin(x.__file__) for x in (sabitler, kaynak, gecis, kural, model, hakem,
                                                             ortak_kaynak, ortak_stok)}
    for ad in ("girdi", "karar", "pay", "adaylar", "baglanti", "_veritabani"):
        m[f"Yol.{ad}"] = _kaynak_metni(getattr(Yol, ad))
    return _sha(m)


@functools.cache
def olcum_kodu() -> str:
    """Ölçümün kodu: `olcutler`, `hakem`, İndirim Takvimi'nin markdown TL ölçüsü, bu modülün ölçüm işlevleri,
    `OLCUM_SURUMU`."""
    m = {f"{Path(x.__file__).parent.name}/{Path(x.__file__).name}": _metin(x.__file__)
         for x in (olcutler, hakem, md_olcutler)}
    for f in (lumoda_olcumu, kol_olcumu):
        m[f.__name__] = _kaynak_metni(f)
    m["surum"] = OLCUM_SURUMU
    return _sha(m)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _ortam(olcek: str) -> Ortam:
    olcek = olcek.lower()
    return Ortam(olcek=olcek, cikti=CIKTI if olcek == "tam" else CIKTI / "kucuk")


def arguman_cozucu() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m rasyonalizasyon.oyun")
    alt = ap.add_subparsers(dest="komut", required=True)
    iz = alt.add_parser("izgara", help="blokları koş (cikti/ilerleme.jsonl); önbellekteki koşulmaz")
    iz.add_argument("--blok", action="append", required=True, choices=BLOKLAR, help="tekrarlanabilir")
    iz.add_argument("--yol", type=int, default=None, help="yalnız bu yol")
    iz.add_argument("--olc", action="store_true", help="bitince olc (aynı bloklar ve yol)")
    iz.add_argument("--durmadan", action="store_true", help="Ruling R19 durmasını kapat (yalnız deneme)")
    ol = alt.add_parser("olc", help="önbellekteki koşuları ölç (koşmaz); cikti/oyun.json")
    ol.add_argument("--yol", type=int, default=None, help="yalnız bu yol")
    ol.add_argument("--blok", action="append", choices=BLOKLAR, help="yalnız bu blok(lar)")
    ol.add_argument("--zorla", action="store_true", help="kayıt güncel olsa da yeniden ölç")
    for p in (iz, ol):
        p.add_argument("--olcek", default="TAM", type=str.upper, choices=["TAM", "KUCUK"])
    return ap


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = arguman_cozucu().parse_args(argv)
    al_oyun.uyanik_tut()
    t0 = time.perf_counter()
    ortam = _ortam(a.olcek)
    try:
        if a.komut == "izgara":
            kos_izgara(a.blok, ortam, yol=a.yol, dur=not a.durmadan)
        if a.komut == "olc" or a.olc:
            kayit = olc(ortam, yol=a.yol, bloklar=a.blok or BLOKLAR, zorla=getattr(a, "zorla", False))
            if kayit["durdur"]:
                print("DUR (Ruling R19):\n  " + "\n  ".join(kayit["durdur"]), flush=True)
                return 3
    except Durdur as e:
        print(f"DUR: {e}", flush=True)
        return 3
    print(f"{a.komut} bitti: {time.perf_counter() - t0:.0f} sn", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

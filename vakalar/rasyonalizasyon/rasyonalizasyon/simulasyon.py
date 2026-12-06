"""Vakanın simülasyon kapısı (spec §2, §5 "ortak rastgele sayılar", §6): çarpanlı v4 dünyası, kesme
sarmalayıcısı, koşu önbelleği.

    lum = kos("lumoda", yol=p, carpan=None, parametreler={})                        # yolun Lumoda'sı
    k   = kos("kural_AW24", yol=p, carpan={"O123": 0.0, …}, parametreler={"sezon": "AW24", …})
    db  = yayimlanan(lum)                         # yolun öğrenme girdisi (geçici DuckDB dosyası)

Bu modül ölçüm tarafındadır: `perakende_veri`'yi ve İlk Sevkiyat'ın motorunu içe aktarır, gizli gerçeğe
dokunur (`gercek` tablosu). Karar modülleri bunu içe aktarmaz; kollar yalnız bir çarpan haritası
(`option_id` → değer ≥ 0) üretir, koşuyu bu modül kurar.

**Dünya** (`dunya`). `dunya_kur(OLCEK, ilk_alim_carpani=carpan)`: çarpanı 0 olan option ilk alım
almaz (sipariş yok), > 1 olanın ilk alımı artar (Görev 1; tedarikçi seçimi ve plan tabloları
Lumoda'nınki). Çarpansız (None ya da boş) dünya İlk Sevkiyat'ın `motor.dunya`'sıdır (yayımlanan).
Süreç içi önbellek kimliğe (`ilk_alim_carpani_kimligi`) göredir ve TAM bellek yüzünden tek bir çarpanlı
dünya tutar; `dunya.cache_clear()` ikisini de bırakır.

**Koşu** (`kos`). İlk Sevkiyat'ın `motor.kos`'unun adımları:

    w = dunya(olcek, carpan); kesilen = çarpanı 0 olan option'ların indisleri
    kesilen boş değilse KESME_YUVALARI'nın her biri Kesme(Lumoda, kesilen) ile sarılır
    ilk_dagitim, rpt, markdown motor.Kaydedici ile kaydedilir (sarılmış karar kaydedilir)
    simule_et(w, Politikalar(...), kayit_talep=True, talep_tohumu=talep_tohumu(yol),
              operasyon_tohumu=motor.TOHUM, gecmis_kaydi=False)
    gercek = motor.gercek_tablosu(w, ham); tablolar = hareket_tablolari(w, ham)

Lumoda RPT'si canlı kalır (kesmeye tepki verebilir), ama hiçbir yuva kesilen option'a mal göndermez.
`markdown` da sarılır (Ruling R16): kesilen option'ın oranı her hatta 0, fiyatı listede kalır (taşınmayan
option indirilmez; indirim onun talebini ve ikameyle komşulara geçen satışı şişirirdi). `paket_secimi`
sarılmaz: mal hareket ettirmez (paket sayısı `ilk_dagitim`'dan gelir).
Kesilen option'ın depo stoğu hiç olmadığı için online satışı, iadesi, başka mağazadan transferi de
olamaz; sarmalayıcı yine de her mal hareketi yuvasında süzer (test: hiçbir hücresinde sevkiyat, stok,
satış yok).

**Kapsam** (koşarken, dünya kurulunca): çarpan haritası tek bir oyun sezonunun (`OYUN_SEZONLARI`)
Collection option'larını taşır (koşu başına tek oyun sezonu); `parametreler["sezon"]` verilmişse o sezon.
Aksi `ValueError`.

**Önbellek** `onbellek` (varsayılan `cikti/kosular/`) altında `<ad>_<anahtar[:20]>`, İlk Sevkiyat
motorunun yazıcısı ve okuyucusuyla. İlk Sevkiyat'ın ve İndirim Takvimi'nin çıktı dizinlerine
(`vakalar/allocation/cikti/`, `vakalar/markdown/cikti/`) işaret eden `onbellek` reddedilir.

**Anahtar** (`hazirla`, dünya kurulmadan). `motor.anahtar_icerigi`: ad, `parametreler` (çağıranınki +
`yol`), sarılan yuvaların türü ve kimliği (kesilen `option_id`'ler ve sarılan Lumoda politikasının türü),
tohumlar, ölçek, İlk Sevkiyat kod özeti (v4 kodu dahil), v4 parmak izi, kütüphane sürümleri; ek olarak
`ilk_alim_carpani` (`perakende_veri.v4.dunya.ilk_alim_carpani_kimligi`: sıradan bağımsız içerik özeti;
None ve boş harita None), `kesilen` (sıralı `option_id`) ve `vaka` = `vaka_kod_ozeti()` (bu paketin
simülasyonu etkileyen kodu, `SIMULASYON_MODULLERI`, ve onların ortak paket kapanışı; satır sonları LF).
Kolların karar kodu (`KOSU_DISI`) anahtara girmez: kararın içeriği çarpan kimliğindedir. `meta["carpan"]`
çarpan haritasının kendisidir (anahtara özetiyle girer).

**Yollar.** Talep tohumu İlk Sevkiyat'ın `oyun.talep_tohumu(yol)`'u (yol 0 yayımlanan dünya, `None`);
`yol` `YOLLAR`'dan biri.
"""

import gc
import hashlib
import json
import math
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from allocation import motor
from allocation import oyun as al_oyun
from perakende_veri.v4 import tablolar as v4_tablolar
from perakende_veri.v4.dunya import dunya_kur, ilk_alim_carpani_kimligi
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.politika import Politikalar

from rasyonalizasyon import sabitler
from rasyonalizasyon.sarmalayici import Kesme

PAKET_KOKU = Path(__file__).resolve().parent
KOSU_DIZINI = PAKET_KOKU.parent / "cikti" / "kosular"
# Anahtarın vaka kodu: simüle edilen tabloları değiştiren modüller (bu modülün paket içi içe aktarma
# kapanışı; test). Paketteki her modül iki listeden tam birindedir (test).
SIMULASYON_MODULLERI = ("__init__", "sabitler", "sarmalayici", "simulasyon")
KOSU_DISI = ("kaynak", "gecis", "kural", "model", "hakem", "olcutler", "oyun", "hikaye", "rapor")
# Mal hareket ettiren yuvalar ve markdown (R16; `Politikalar` alan adları): kesmede sarılır
KESME_YUVALARI = ("ilk_dagitim", "replenishment", "rpt", "acilis", "kapanis", "elle_transfer",
                  "outlet_akisi", "markdown")
KESME_TURU = f"{Kesme.__module__}.{Kesme.__qualname__}"
# Yazılmayan çıktı dizinleri (öbür vakaların önbelleği)
YASAK_DIZINLER = (motor.KOSU_DIZINI.parent, motor.PAKET_KOKU.parents[1] / "markdown" / "cikti")


# ---------------------------------------------------------------------------
# Kod özeti
# ---------------------------------------------------------------------------


def vaka_kod_dosyalari(kok: Path | None = None) -> dict[str, Path]:
    """`rasyonalizasyon/<m>.py` (SIMULASYON_MODULLERI) ve onların içe aktardığı ortak modüllerin
    kapanışı (`ortak/<m>.py`; `motor.ortak_kapanisi`, tohumsuz)."""
    kok = PAKET_KOKU if kok is None else Path(kok)
    vaka = {f"rasyonalizasyon/{m}.py": kok / f"{m}.py" for m in sorted(SIMULASYON_MODULLERI)}
    ortak_koku = Path(motor.KOD_KOKLERI["ortak"])
    ortak = {f"ortak/{m}.py": ortak_koku / f"{m}.py"
             for m in motor.ortak_kapanisi(list(vaka.values()), ortak_koku, tohum=())}
    return dict(sorted({**vaka, **ortak}.items()))


def vaka_kod_ozeti(kok: Path | None = None) -> str:
    """`vaka_kod_dosyalari`'nın göreli yol + içerik sha256'sı (satır sonları LF). `kok`: paket dizini
    (testler için)."""
    ozet = hashlib.sha256()
    for ad, yol in vaka_kod_dosyalari(kok).items():
        ozet.update(ad.encode("utf-8") + b"\0")
        ozet.update(yol.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return ozet.hexdigest()


# ---------------------------------------------------------------------------
# Dünya
# ---------------------------------------------------------------------------


_CARPANLI: dict = {}   # (olcek, kimlik) → Dunya; en çok bir kayıt


def dunya(olcek: str = "tam", carpan: Mapping[str, float] | None = None):
    """Çarpanlı v4 dünyası (modül notu). Çarpansız: `motor.dunya(olcek)` (yayımlanan)."""
    if olcek not in motor.OLCEKLER:
        raise ValueError(f"ölçek {sorted(motor.OLCEKLER)}'den biri olmalı: {olcek!r}")
    kimlik = ilk_alim_carpani_kimligi(carpan)
    if kimlik is None:
        return motor.dunya(olcek)
    anahtar = (olcek, kimlik)
    w = _CARPANLI.get(anahtar)
    if w is None:
        _CARPANLI.clear()
        gc.collect()
        w = dunya_kur(motor.OLCEKLER[olcek], ilk_alim_carpani=dict(carpan))
        _CARPANLI[anahtar] = w
    return w


def _cache_clear() -> None:
    _CARPANLI.clear()
    motor.dunya.cache_clear()


dunya.cache_clear = _cache_clear


# ---------------------------------------------------------------------------
# Hazırlık ve anahtar
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class Hazirlik:
    """Bir koşunun belirlenmiş girdileri ve anahtarı (koşmadan; `hazirla`)."""

    ad: str
    olcek: str
    yol: int
    talep_tohumu: int | None
    carpan: dict | None        # option_id → çarpan (None: Lumoda dünyası)
    kesilen: tuple             # çarpanı 0 olan option_id'ler (sıralı)
    icerik: dict
    anahtar: str


def _carpan(carpan: Mapping[str, float] | None) -> dict | None:
    """Doğrulanmış kopya (`option_id` str → sonlu float ≥ 0); None ve boş → None."""
    if not carpan:
        return None
    sonuc = {}
    for k, v in carpan.items():
        if not isinstance(k, str):
            raise ValueError(f"çarpan anahtarı option_id (str) olmalı: {k!r}")
        v = float(v)
        if not (math.isfinite(v) and v >= 0):
            raise ValueError(f"çarpan sonlu ve ≥ 0 olmalı: {k}={v!r}")
        sonuc[k] = v
    return dict(sorted(sonuc.items()))


def hazirla(ad: str, *, yol: int, carpan: Mapping[str, float] | None, parametreler: dict,
            olcek: str = "tam") -> Hazirlik:
    """Politikalar ve anahtar içeriği, dünya kurmadan ve koşmadan (modül notu)."""
    if not motor._AD_DESENI.match(ad):
        raise ValueError(f"koşu adı dosya adına uygun olmalı: {ad!r}")
    olcek = str(olcek).lower()
    if olcek not in motor.OLCEKLER:
        raise ValueError(f"ölçek {sorted(motor.OLCEKLER)}'den biri olmalı: {olcek!r}")
    yol = int(yol)
    if yol not in sabitler.YOLLAR:
        raise ValueError(f"yol {sabitler.YOLLAR}'den biri olmalı: {yol}")
    if "yol" in parametreler and int(parametreler["yol"]) != yol:
        raise ValueError(f"parametreler['yol'] ({parametreler['yol']}) yol={yol} ile çelişiyor")
    c = _carpan(carpan)
    kesilen = tuple(k for k, v in (c or {}).items() if v == 0.0)
    turler, kimlikler = {}, {}
    if kesilen:
        for a in KESME_YUVALARI:
            temel = motor.lumoda(a)
            turler[a] = KESME_TURU
            kimlikler[a] = {"parametreler": {"kesilen": list(kesilen)},
                            "temel": {"tur": motor._tur_adi(temel), **motor.politika_kimligi(temel)}}
    tt = al_oyun.talep_tohumu(yol)
    icerik = motor.anahtar_icerigi(ad=ad, parametreler={**parametreler, "yol": yol}, talep_tohumu=tt,
                                   operasyon_tohumu=motor.TOHUM, olcek=olcek, gun_sayisi=None,
                                   turler=turler, politikalar=kimlikler)
    icerik["ilk_alim_carpani"] = ilk_alim_carpani_kimligi(c)
    icerik["kesilen"] = list(kesilen)
    icerik["vaka"] = vaka_kod_ozeti()
    return Hazirlik(ad=ad, olcek=olcek, yol=yol, talep_tohumu=tt, carpan=c, kesilen=kesilen,
                    icerik=icerik, anahtar=motor._ozet(icerik))


# ---------------------------------------------------------------------------
# Koşu
# ---------------------------------------------------------------------------


def _yazilabilir(onbellek: Path) -> Path:
    onbellek = Path(onbellek)
    for yasak in YASAK_DIZINLER:
        if onbellek.resolve().is_relative_to(Path(yasak).resolve()):
            raise ValueError(f"başka vakanın önbelleği salt okunur: {onbellek}")
    return onbellek


def _kesilen_indisler(w, h: Hazirlik, parametreler: dict) -> frozenset[int]:
    """Kapsam denetimi (modül notu) ve kesilen option'ların dünya indisleri."""
    opt = w.optionlar
    ids = pd.Index(opt["option_id"].astype(str))
    konum = ids.get_indexer(list(h.carpan))
    if (konum < 0).any():
        raise ValueError(f"bilinmeyen option_id: {[k for k, i in zip(h.carpan, konum) if i < 0][:5]}")
    sec = opt.iloc[konum]
    sezonlar = sorted(set(sec["sezon_kodu"].astype(str)))
    if not (sec["line"].astype(str) == "Collection").all():
        raise ValueError("çarpan yalnız Collection option'larını taşır (kapsam, spec §3)")
    if len(sezonlar) != 1 or sezonlar[0] not in sabitler.OYUN_SEZONLARI:
        raise ValueError(f"çarpan tek bir oyun sezonunun ({sabitler.OYUN_SEZONLARI}) option'larını "
                         f"taşır: {sezonlar}")
    if "sezon" in parametreler and parametreler["sezon"] != sezonlar[0]:
        raise ValueError(f"parametreler['sezon'] ({parametreler['sezon']}) çarpanın sezonu "
                         f"({sezonlar[0]}) değil")
    kes = set(h.kesilen)
    return frozenset(int(i) for k, i in zip(h.carpan, konum) if k in kes)


def politikalar(kesilen: frozenset[int]) -> dict:
    """Yuva → politika: kesilen boş değilse `KESME_YUVALARI` `Kesme(Lumoda, kesilen)`; `ilk_dagitim`,
    `rpt`, `markdown` `motor.Kaydedici` ile (sarılmışsa sarılmış kararı) kaydedilir; verilmeyen yuva
    Lumoda (`Politikalar` varsayılanı)."""
    sonuc = {a: Kesme(motor.lumoda(a), kesilen) for a in KESME_YUVALARI} if kesilen else {}
    for a in motor.KAYDEDILENLER:
        sonuc[a] = motor.Kaydedici(sonuc.get(a, motor.lumoda(a)))
    return sonuc


def kos(ad: str, *, yol: int, carpan: Mapping[str, float] | None, parametreler: dict,
        onbellek: Path | None = KOSU_DIZINI, olcek: str = "tam", tembel: bool = False):
    """Koşu (modül notu); önbellekte varsa koşmadan okur. Dönüş `motor.KosuKaydi` (`tembel`) ya da
    `motor.Kosu`. `carpan` None (ya da boş): Lumoda koşusu. `onbellek=None` önbelleği kapatır (tembel
    olamaz)."""
    if onbellek is not None:
        onbellek = _yazilabilir(onbellek)
    if tembel and onbellek is None:
        raise ValueError("tembel koşu kaydı önbellek ister (onbellek=None verildi)")
    h = hazirla(ad, yol=yol, carpan=carpan, parametreler=parametreler, olcek=olcek)
    if onbellek is not None:
        motor._artiklari_sil(onbellek)
        k = (motor._oku_tembel if tembel else motor._oku)(motor._dizin(onbellek, ad, h.anahtar), h.anahtar)
        if k is not None:
            return k

    t0 = time.perf_counter()
    w = dunya(h.olcek, h.carpan)
    if w.ilk_alim_carpani_kimligi != h.icerik["ilk_alim_carpani"]:
        raise RuntimeError("dünyanın çarpan kimliği anahtardakiyle aynı değil")
    kesilen = _kesilen_indisler(w, h, parametreler) if h.carpan else frozenset()
    if len(kesilen) != len(h.kesilen) or (kesilen and np.asarray(w.ilk_alim)[sorted(kesilen)].any()):
        raise RuntimeError("kesilen option'ın ilk alımı 0 değil")
    pol = politikalar(kesilen)
    ham = simule_et(w, Politikalar(**pol), gun_sayisi=None, operasyon_tohumu=motor.TOHUM,
                    kayit_talep=True, talep_tohumu=h.talep_tohumu, gecmis_kaydi=False)
    t1 = time.perf_counter()
    gercek = motor.gercek_tablosu(w, ham)
    del ham["talep"]
    tablolar = v4_tablolar.hareket_tablolari(w, ham)
    del ham
    kayitlar = {a: pd.DataFrame(pol[a].kayit_tablosu()).reset_index(drop=True)
                for a in motor.YUVALAR if callable(getattr(pol.get(a), "kayit_tablosu", None))}
    meta = {
        "anahtar": h.anahtar,
        **h.icerik,
        "carpan": h.carpan,
        "motor_sn": round(t1 - t0, 1),
        "sure_sn": round(time.perf_counter() - t0, 1),
        "tepe_bellek_gb": motor._tepe_bellek_gb(),
        "tablolar": sorted(tablolar),
        "kayitlar": sorted(kayitlar),
        "satir_sayilari": {a: len(d) for a, d in sorted(tablolar.items())} | {"gercek": len(gercek)},
        "gercek_toplamlari": {s: int(gercek[s].to_numpy().sum(dtype=np.int64)) for s in motor.GERCEK_SUTUNLARI},
    }
    kosu = motor.Kosu(tablolar=tablolar, gercek=gercek, meta=meta, kayitlar=kayitlar)
    if onbellek is None:
        return motor._gidis_donus(kosu)
    dizin = motor._dizin(onbellek, ad, h.anahtar)
    motor._yaz(dizin, kosu)
    del kosu, tablolar, gercek
    if tembel:
        k = motor._oku_tembel(dizin, h.anahtar)
        if k is None:
            raise RuntimeError(f"koşu yazıldı ama okunamadı: {dizin}")
        k.onbellekten = False
        return k
    return motor._oku_zorunlu(dizin, h.anahtar)


def onbellekte_mi(h: Hazirlik, onbellek: Path = KOSU_DIZINI) -> bool:
    """Koşu `onbellek`'te tam ve anahtarı tutarak var mı (okumadan, silmeden)."""
    meta = motor._dizin(Path(onbellek), h.ad, h.anahtar) / "meta.json"
    try:
        return json.loads(meta.read_text(encoding="utf-8")).get("anahtar") == h.anahtar
    except (FileNotFoundError, ValueError):
        return False


# ---------------------------------------------------------------------------
# Yayımlanan biçim
# ---------------------------------------------------------------------------


def yayimlanan(kosu, dizin: Path | None = None) -> Path:
    """Lumoda koşusunun (çarpansız, sarılmamış) yayımlanan biçimini (`motor.yayimlanan_bicim`: temiz
    tablolar + yayımlamanın kirli kayıtları; 18 tablo) bir DuckDB dosyasına tablo tablo yazar ve yolunu
    döndürür: yol p > 0'da öğrenmenin girdisi (İndirim Takvimi `oyun._baglanti` emsali; her tablo
    yazılınca bellekten bırakılır). `dizin` None ise yeni bir geçici dizin açılır; dosyayı ve dizini
    çağıran siler. Kesen koşunun yayımlanan biçimi istenmez (`ValueError`): öğrenme girdisi yolun
    Lumoda dünyasıdır."""
    if kosu.meta.get("ilk_alim_carpani") is not None or kosu.meta.get("turler") != {}:
        raise ValueError("yayımlanan biçim yalnız Lumoda koşusundan (carpan=None) kurulur")
    dizin = Path(tempfile.mkdtemp(prefix="rasyonalizasyon_yayimlanan_")) if dizin is None else Path(dizin)
    dizin.mkdir(parents=True, exist_ok=True)
    yol = dizin / f"{kosu.meta['ad']}_{kosu.meta['anahtar'][:20]}_yayimlanan.duckdb"
    yol.unlink(missing_ok=True)
    t = motor.yayimlanan_bicim({a: kosu.tablo(a) for a in kosu.meta["tablolar"]}, kosu.meta["olcek"])
    con = duckdb.connect(str(yol))
    try:
        for ad in sorted(t):
            con.register("_tablo", t.pop(ad))
            con.execute(f"create table {ad} as select * from _tablo")
            con.unregister("_tablo")
            gc.collect()
    finally:
        con.close()
    return yol

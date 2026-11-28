"""Oyun: eğriyi İndirim Takvimi'nin `opt` koluna enjekte eder, doğruluk ve para ızgaralarını koşar
(spec K5, K6, §4; Ruling R5).

    .venv/Scripts/python -m yasam_egrisi.oyun dogruluk     # simülasyonsuz: eğri + hakem + ölçüt
    .venv/Scripts/python -m yasam_egrisi.oyun para         # TAM: 55 koşu (~4–5 sa), arka planda
    .venv/Scripts/python -m yasam_egrisi.oyun hepsi        # doğruluk, sonra para
    ... --yol P --sezon S --kol E1 --kol E3 --olcek KUCUK

Ölçüm tarafındadır (`tests/test_sizinti.py` `OLCUM_MODULLERI`): `hakem`i okur, karar modülleri bunu
içe aktaramaz.

**Enjeksiyon.** `EgriYol` markdown'ın `oyun.Yol`unu sarar ve yalnız `ogrenilen(sezon)`ü değiştirir:
`dataclasses.replace(og, yasam=egriler[sezon])`. Başka hiçbir davranış değişmez (`test_oyun.py`).
Koşu anahtarı bunu **kendiliğinden** ayrıştırır: `simulasyon.hazirla` anahtara `politikalar=kimlikler`
koyar, markdown'ın `politika.Optimizasyon.parametreler()`i `ogrenilen: Ogrenilen.kimlik()` taşır ve
`kimlik()` bütün alanların (`yasam` dahil, CSV olarak) içerik özetidir. Doğrulandı, varsayılmadı:
`test_enjekte_egri_anahtari_degistirir` iki yönde de (ayrışır / aynı eğride aynı kalır) sınar.
`politika.Kural.parametreler()` `ogrenilen` taşımaz, bu yüzden `kural` kontrol kolunun anahtarı eğri
değişince **değişmez** (K5/F5; `test_kural_kontrol_egriyi_gormez`).

**Para ızgarası** (`izgara_listesi`, `para_izgarasi`; R5). Yol başına: yolun Lumoda koşusu, sonra sezon
başına `PARA_KOLLARI`nın (E1, E2a, E2b, E3) eğrisiyle birer `opt` koşusu ve bir `kural` kontrolü. Toplam
5 × (1 + 2 × 5) = 55 TAM koşu. Adlar: Lumoda `lumoda` / `y<p>_lumoda`, eğri kolu `<E>_opt_<sezon>` /
`y<p>_<E>_opt_<sezon>`, kontrol `kural_<sezon>` / `y<p>_kural_<sezon>` (markdown'ın adı: aynı α aynı
koşudur, anahtar da aynıdır). Koşu ve ölçüm markdown'ın `kos_bir`'iyle; kayıt `cikti/oyun.json`,
ilerleme `cikti/ilerleme.jsonl`.

**Eğri girdileri yol başına bir kez** (`yol_girdisi`). Yol p > 0'ın (ve KÜÇÜK yol 0'ın) kayıt tablosu,
maruziyeti ve temel öğrenmesi, o yolun Lumoda koşusunun yayımlanan biçiminden okunur; o biçimi kurmak
dakikalar sürer (TAM'da süreç tepesi ~13 GB). Bu yüzden bağlantı yol başına **bir kez** açılır: iki
sezonun kayıt tablosu, maruziyeti ve `Ogrenilen`i birlikte alınır (`EgriYol(..., temel_ogrenilenler=)`)
ve bir yolun dört eğri kolu **tek** `EgriYol` örneğiyle koşar (`kol_sec`). Eğriye bağlı tek şey
`ogrenilen`dir; `lumoda`, `takvim`, `kahin_girdisi`, `test_idx` kolu değiştirince dokunulmaz (testli).

**Eğri önbelleği** `cikti/egriler/<kol>_<sezon>_y<yol>_<anahtar>.parquet`. Enjekte edilen eğri
diske yazılır ve ikinci koşum **aynı baytları** enjekte eder: `maruziyet` DuckDB'nin paralel float
toplamından geldiği için 1 ULP oynar ve E2b'nin eğrisi bu yüzden koşu anahtarını değiştirirdi (ayrıntı
ve ölçüm aşağıdaki bölüm notunda). Anahtar: eğri tarafının kod özeti, yolun Lumoda anahtarı (v4 parmak
izi + kütüphane sürümleri + markdown'ın simülasyon kodu), ölçek, yol, sezon, kol ve E2a seçenekleri.

**Doğruluk ızgarası** (`dogruluk_izgarasi`; simülasyon gerektirmez). 2 sezon × 5 yol × `DOGRULUK_KOLLARI`:
beş kol (E0, E1, E2a, E2b, E3), iki ablasyon (R2: `E2b_fark`, `E2b_duzey`) ve E2a'nın `{2,4} × {200,50}`
sweep'i (R3) yan yana; **varsayılanlar değişmez**, sweep yalnız raporlanır. Gerçek eğri (yol, sezon)
başına bir kez hesaplanıp bütün kollara `gercek=` ile verilir (ağırdır). `ayristir` gerçeğin bileşimidir
ve kola bağlı değildir (G6 testli), bu yüzden (yol, sezon) başına bir kez koşar. Çıktı: düz tablo
(`pd.DataFrame`, ayrıca `cikti/oyun.json`'un `dogruluk.satirlar`ı) ve kırılımlar (`dogruluk.ayrinti`).

**Kalibrasyon.** markdown'ın koşu önbelleği bu makinede yok (R11), devralınacak `kalibrasyon.json` da:
`kalibrasyonu_kur` ızgaradan önce `markdown.oyun.kalibrasyon`u **bu vakanın** `cikti`'sına koşar (18 koşu,
~45 dk). markdown'ın `cikti/`'sına hiçbir şey yazılmaz.

**Aynı önbelleğe iki süreç yazmaz** (markdown README'nin uyarısı): `oyun`un her koşusu önbellekteki
`.yaziliyor-*` artıklarını siler. Doğruluk ızgarası simülasyon koşmaz ama yol p > 0'da yolun Lumoda
koşusunu ister; para ızgarası koşarken ikinci bir `oyun` sürecini aynı `cikti` ile başlatmayın.
"""

import argparse
import dataclasses
import gc
import hashlib
import json
import logging
import math
import os
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from allocation import oyun as al_oyun
from markdown import ogrenme
from markdown import olcutler as md_olcutler
from markdown import oyun as md_oyun
from markdown import simulasyon

from yasam_egrisi import egri, hakem, kayit as kayit_modulu, maruziyet, olcutler, tipler
from yasam_egrisi import ortam as ortam_modulu
from yasam_egrisi import sabitler

GUNLUK = logging.getLogger(__name__)

# E2a'nın katmanlama parametreleri ablasyondur, ayar değil (R3): varsayılan hücre (4, 200)
E2A_SWEEP = ((2, 200), (4, 200), (2, 50), (4, 50))


def sweep_etiketi(dilim_sayisi: int, esik: int) -> str:
    """E2a sweep hücresinin kol etiketi: `E2a_d4_e200`."""
    return f"E2a_d{int(dilim_sayisi)}_e{int(esik)}"


# Doğruluk ızgarasının kolları: beş kol, iki ablasyon (R2), E2a sweep'i (R3)
DOGRULUK_KOLLARI = (sabitler.KOLLAR + egri.ABLASYONLAR
                    + tuple(sweep_etiketi(d, e) for d, e in E2A_SWEEP))


def kol_coz(ad: str) -> tuple[str, dict]:
    """Doğruluk kolunun etiketini (`egri.uret` adı, seçenekler) ikilisine çözer; `E3` kendi adıyla
    döner (`hakem.e3_kahin`'de üretilir)."""
    if ad in sabitler.KOLLAR or ad in egri.ABLASYONLAR:
        return ad, {}
    for d, e in E2A_SWEEP:
        if ad == sweep_etiketi(d, e):
            return "E2a", {"dilim_sayisi": d, "esik": e}
    raise ValueError(f"bilinmeyen doğruluk kolu {ad!r}; kollar: {DOGRULUK_KOLLARI}")


# ---------------------------------------------------------------------------
# Adlar ve ızgara
# ---------------------------------------------------------------------------


def kosu_adi(yol: int, kol: str, sezon: str | None = None, egri_adi: str | None = None) -> str:
    """Koşunun adı (modül notu). Eğri görmeyen koşu markdown'ın adını taşır (`lumoda`, `kural_AW24`):
    aynı α aynı koşudur, anahtarı da aynıdır. Eğri kolu adı taşır: `E1_opt_AW24`."""
    if egri_adi is None:
        return md_oyun.kosu_adi(yol, kol, sezon)
    if kol != sabitler.TUKETICI:
        raise ValueError(f"eğriyi yalnız {sabitler.TUKETICI!r} kolu tüketir (K5): {kol!r}")
    if egri_adi not in sabitler.KOLLAR:
        raise ValueError(f"eğri kolu {sabitler.KOLLAR}'dan biri olmalı: {egri_adi!r}")
    ad = md_oyun.kosu_adi(yol, kol, sezon)
    return f"{egri_adi}_{ad}" if int(yol) == 0 else f"y{int(yol)}_{egri_adi}_{ad.split('_', 1)[1]}"


@dataclass(frozen=True)
class ParaKosumu:
    """Para ızgarasının bir koşusu: markdown'ın koşumu ve (varsa) enjekte edilen eğri kolu.
    `egri is None`: koşu eğriyi hiç tüketmez (Lumoda, `kural` kontrolü)."""

    kosum: md_oyun.Kosum
    egri: str | None = None


def izgara_listesi(yollar=sabitler.YOLLAR, sezonlar=sabitler.TEST_SEZONLARI,
                   kollar=sabitler.PARA_KOLLARI, kontrol: bool = True) -> list[ParaKosumu]:
    """Para ızgarasının koşuları, yola göre öbeklenmiş sırada (modül notu): yol başına Lumoda, sonra
    sezon × (eğri kolları + `kural` kontrolü)."""
    yollar, sezonlar, kollar = tuple(yollar), tuple(sezonlar), tuple(kollar)
    for y in yollar:
        if int(y) not in sabitler.YOLLAR:
            raise ValueError(f"yol {sabitler.YOLLAR}'den biri olmalı: {y!r}")
    for s in sezonlar:
        if s not in sabitler.TEST_SEZONLARI:
            raise ValueError(f"sezon {sabitler.TEST_SEZONLARI}'den biri olmalı: {s!r}")
    for k in kollar:
        if k not in sabitler.PARA_KOLLARI:
            raise ValueError(f"kol {sabitler.PARA_KOLLARI}'dan biri olmalı (E0 para kolu değil): {k!r}")
    liste = []
    for yol in yollar:
        yol = int(yol)
        liste.append(ParaKosumu(md_oyun.Kosum(kosu_adi(yol, md_oyun.LUMODA), yol, md_oyun.LUMODA, None)))
        for sezon in sezonlar:
            for kol in kollar:
                ad = kosu_adi(yol, sabitler.TUKETICI, sezon, kol)
                liste.append(ParaKosumu(md_oyun.Kosum(ad, yol, sabitler.TUKETICI, sezon), kol))
            if kontrol:
                ad = kosu_adi(yol, sabitler.KONTROL, sezon)
                liste.append(ParaKosumu(md_oyun.Kosum(ad, yol, sabitler.KONTROL, sezon)))
    return liste


# ---------------------------------------------------------------------------
# Enjeksiyon
# ---------------------------------------------------------------------------


class EgriYol(md_oyun.Yol):
    """markdown'ın `Yol`u, `Ogrenilen.yasam`ı enjekte edilmiş hâliyle (modül notu).

    `egri_adi` kolun etiketi (koşu adında ve kayıtta), `egriler` sezon → eğri tablosu
    (`Ogrenilen.yasam` şeması). `temel_ogrenilenler` verilirse üst sınıfın öğrenme adımı hiç çalışmaz
    (`yol_girdisi` o öğrenmeyi zaten yaptı; değer özdeştir, `Ogrenilen.kimlik()` içerik özetidir).

    Bir örnek bir yolun bütün eğri kollarını koşar (`kol_sec`): eğriden bağımsız pahalı iş (Lumoda
    koşusu, RPT takvimi, kahin girdisi, dünya) yol başına bir kez yapılır. Eğriye bağlı tek şey
    `ogrenilen`dir, bu yüzden kolu değiştirmek güvenlidir (`test_kol_sec_yalnizca_ogrenileni_degistirir`).
    """

    def __init__(self, yol: int, ortam: md_oyun.Ortam, egri_adi: str,
                 egriler: dict[str, pd.DataFrame], kahin_onbellegi: dict | None = None,
                 temel_ogrenilenler: dict[str, ogrenme.Ogrenilen] | None = None):
        super().__init__(yol, ortam, kahin_onbellegi)
        self._temel = dict(temel_ogrenilenler or {})
        self.kol_sec(egri_adi, egriler)

    def kol_sec(self, egri_adi: str, egriler: dict[str, pd.DataFrame]) -> "EgriYol":
        """Enjekte edilen kolu değiştirir ve kendini döner (zincirleme için)."""
        self.egri_adi = str(egri_adi)
        self.egriler = dict(egriler)
        return self

    def ogrenme_ver(self, ogrenilenler: dict[str, ogrenme.Ogrenilen]) -> "EgriYol":
        """Temel öğrenmeyi dışarıdan verir (`yol_girdisi`); boş sözlük üst sınıfa bırakır."""
        self._temel = dict(ogrenilenler)
        return self

    def egri_kimligi(self, sezon: str) -> str:
        """Enjekte edilen eğrinin içerik kimliği (koşu anahtarındaki `ogrenilen` kimliğinin kaynağı)."""
        return self.ogrenilen(sezon).kimlik()

    def ogrenilen(self, sezon: str) -> ogrenme.Ogrenilen:
        # Eğri denetimi öğrenmeden önce: eksikse pahalı öğrenme adımına hiç girilmez
        if sezon not in self.egriler:
            raise KeyError(f"{self.egri_adi!r} kolunun {sezon} eğrisi verilmedi: enjeksiyon yarım kalır "
                           f"ve koşu sessizce temel eğriyle koşardı")
        og = self._temel.get(sezon)
        if og is None:
            og = super().ogrenilen(sezon)
        return dataclasses.replace(og, yasam=self.egriler[sezon])


def kosu_anahtari(Y: md_oyun.Yol, ks: md_oyun.Kosum, kal: dict | None) -> str:
    """Koşunun anahtarı, **koşmadan** (`simulasyon.hazirla`); `Yol` ve `EgriYol` için aynı yol.

    Vakanın güvenlik aletidir: para ölçümünün tamamı "iki farklı eğri = iki farklı koşu" varsayımına
    dayanır ve o varsayımı koşmadan sınayabilmenin tek yolu budur (`test_oyun.py`'nin anahtar testleri).
    Anahtarda koşunun **adı** da vardır, bu yüzden iki kolun anahtarının farklı olması tek başına
    enjeksiyonun çalıştığını göstermez: aynı ad + farklı eğri karşılaştırılmalıdır."""
    return simulasyon.hazirla(**Y._kos_argumanlari(ks, kal)).anahtar


# ---------------------------------------------------------------------------
# Eğri girdileri (yol başına tek bağlantı)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class YolGirdisi:
    """Bir yolun eğri girdileri: sezon → kayıt tablosu (`Kayit`, içinde `Ogrenilen`) ve maruziyet.
    Yayımlanan bağlantı yol başına **bir kez** açılır (modül notu)."""

    yol: int
    kayitlar: dict
    maruziyetler: dict

    @property
    def ogrenilenler(self) -> dict:
        return {s: k.ogrenilen for s, k in self.kayitlar.items()}

    def bilgi(self) -> dict:
        return {s: {"kayit_satiri": int(len(k.kayit)), "ham_satiri": int(len(k.ham)),
                    "hucre": int(k.kayit["hucre"].nunique()), "ogrenilen": k.ogrenilen.kimlik(),
                    "maruziyet_nan_payi": float(self.maruziyetler[s]["maruziyet"].isna().mean()),
                    "maruziyet_ortalama": float(self.maruziyetler[s]["maruziyet"].mean())}
                for s, k in self.kayitlar.items()}


def yol_girdisi(yol: int, sezonlar=sabitler.TEST_SEZONLARI, ortam: md_oyun.Ortam | None = None,
                Y: md_oyun.Yol | None = None) -> YolGirdisi:
    """Yolun kayıt tabloları, `Ogrenilen`leri ve maruziyetleri, **tek** yayımlanan bağlantıda.

    `Y` verilirse onun Lumoda koşusu kullanılır (yol başına bir kez okunsun)."""
    ortam = ortam or ortam_modulu.kur()
    Y = Y if Y is not None else md_oyun.Yol(int(yol), ortam)
    kayitlar, maruziyetler = {}, {}
    with tempfile.TemporaryDirectory(prefix="yasam_egrisi_oyun_") as gecici:
        t0 = time.perf_counter()
        con, kimlik = Y._baglanti(Path(gecici))
        try:
            if kimlik is None:
                kimlik = ogrenme.kaynak_kimligi_bul(con)
            for sezon in sezonlar:
                k = kayit_modulu.kayit_uret(con, int(yol), sezon, ortam.ogrenme, kimlik)
                kayitlar[sezon] = k
                maruziyetler[sezon] = maruziyet.maruziyet_tablosu(con, k.kayit, k.bitis)
                gc.collect()
        finally:
            con.close()
            gc.collect()
    al_oyun._ilerleme(f"y{int(yol)}_girdi", time.perf_counter() - t0, False, ortam.ilerleme_yolu,
                      kaynak=Y.kaynak_adi, sezonlar=list(sezonlar))
    return YolGirdisi(int(yol), kayitlar, maruziyetler)


# ---------------------------------------------------------------------------
# Eğri önbelleği
# ---------------------------------------------------------------------------
#
# **Neden eğri önbelleği var** (ölçülen sorun). `maruziyet` DuckDB'nin **paralel** float toplamından
# gelir ve toplama sırası koşudan koşuya değişir: aynı veriden iki kez hesaplandığında satırların
# küçük bir bölümü 1 ULP (ölçüldü: 3,33e-16; KÜÇÜK yol 0 AW24'te 11.652 satırın 218'i) farklı çıkar.
# E1 bundan bağışıktır (pandas toplamı), E2a de bağışıktır (maruziyeti dilimler), ama **E2b**
# maruziyeti sürekli bir değişken olarak kullanır ve eğrisi 4,44e-16 oynar. `Ogrenilen.kimlik()` bit
# düzeyinde içerik özeti olduğu için bu oynama **koşu anahtarını** değiştirir: ölçüldü, KÜÇÜK para
# ızgarasının ikinci koşumunda 10 E2b koşusunun 7'si önbellekten sürmedi, yeniden simüle edildi
# (katkılar birebir aynı çıktı — oynayan sonuç değil, yalnız anahtar).
#
# Çözüm vakanın her yerindeki kalıp: eğri, kod özeti + kaynak anahtarlı bir önbelleğe yazılır ve
# ikinci koşum **aynı baytları** enjekte eder. Yarıda kalan ızgara böylece bütün kollarda sürer ve
# yol başına ~8 dk süren girdi (kayıt tablosu + maruziyet) hiç kurulmaz. Eğriyi yuvarlamak da
# düşünüldü ve bırakıldı: 1 ULP gürültünün yuvarlama kenarına denk gelme olasılığı ızgara boyunca
# ihmal edilebilir değil (yüz binlerce değerde onlarca), üstelik ölçümü hiç değiştirmeden anahtarı
# sabitlemek önbellekle tam olarak mümkün.


# Eğriyi belirleyen vaka modülleri (özet listesi testle tam tutulur)
EGRI_MODULLERI = (sabitler, tipler, kayit_modulu, maruziyet, egri, hakem)


def egri_kod_ozeti(modulleri=EGRI_MODULLERI) -> str:
    """Eğriyi üreten kodun özeti: vakanın eğri tarafı (`EGRI_MODULLERI`) ve markdown'ın öğrenme kodu
    (`ogrenme._kod_ozeti`; E1 onun ürünü)."""
    h = hashlib.sha256()
    for m in modulleri:
        h.update(Path(m.__file__).read_bytes().replace(b"\r\n", b"\n") + b"\0")
    h.update(ogrenme._kod_ozeti().encode("utf-8") + b"\0")
    return h.hexdigest()[:16]


def _kaynak_anahtari(yol: int, ortam: md_oyun.Ortam) -> str:
    """Yolun Lumoda koşusunun anahtarı, **koşmadan**: v4 parmak izini, kütüphane sürümlerini,
    markdown'ın simülasyon kodunu ve yolu taşır. Eğri önbelleğinin kaynak tarafı budur (yol 0 TAM'da
    öğrenme yayımlanan dosyadan gelse de bu anahtar aynı parmak izini taşır: fazladan geçersiz
    kılabilir, eksik asla)."""
    h = simulasyon.hazirla(simulasyon.lumoda_adi(int(yol)), None, int(yol), ortam.olcek,
                           parametreler={}, rpt_takvimi=None, gun_sayisi=ortam.gun_sayisi)
    return h.anahtar[:16]


def _onbellek_secenegi(secenek: dict) -> dict:
    """Varsayılanıyla aynı olan seçenek önbellek anahtarının **özetine** girmez: sweep'in (4, 200)
    hücresi varsayılan E2a'nın kendisidir, aynı eğridir, aynı özeti almalı.

    Dikkat: dosya **adı** `ad`ı da taşır (`egri_yolu`), bu yüzden `E2a` ile `E2a_d4_e200` aynı özeti
    alsa da iki ayrı dosyadır ve taze bir (yol, sezon) için E2a iki kez hesaplanır. Bilerek böyle
    bırakıldı: dosya adı şemasını değiştirmek önbellekteki 40 eğriyi geçersiz kılar (~2 sa). Özetin
    eşitliği yine de anlamlı — ikisinin aynı eğri olduğunu kodun kendisinde sabitler ve
    `egri.e2a_katmanli`'nın varsayılanları `sabitler`inkinden ayrışırsa testte kopar."""
    varsayilan = {"dilim_sayisi": sabitler.MARUZIYET_DILIM, "esik": sabitler.MARUZIYET_ESIGI}
    return {a: v for a, v in secenek.items() if varsayilan.get(a) != v}


def egri_yolu(yol: int, sezon: str, ad: str, ortam: md_oyun.Ortam, kaynak: str) -> Path:
    """Eğrinin önbellek dosyası: `cikti/egriler/<kol>_<sezon>_y<yol>_<anahtar>.parquet`."""
    uret_adi, secenek = kol_coz(ad)
    icerik = json.dumps({"kod": egri_kod_ozeti(), "kaynak": kaynak, "olcek": ortam.olcek,
                         "yol": int(yol), "sezon": sezon, "kol": uret_adi,
                         "secenek": _onbellek_secenegi(secenek)},
                        sort_keys=True)
    ozet = hashlib.sha256(icerik.encode("utf-8")).hexdigest()[:16]
    return Path(ortam.cikti) / "egriler" / f"{ad}_{sezon}_y{int(yol)}_{ozet}.parquet"


def egri_bilgisi(t: pd.DataFrame) -> dict:
    """Eğri tablosunun raporlanabilir sayıları: `DataFrame.attrs`in JSON'a (ve parquet'in `PANDAS_ATTRS`
    alanına) yazılabilir hâli. Sözlük anahtarları metne çevrilir, çünkü `egri`nin
    `maruziyet_katsayisi`'nın anahtarı hafta ya da (grup, hafta) ikilisi olabilir ve parquet tuple
    anahtarlı `attrs` yazamaz (ölçüldü: `TypeError: keys must be str, int, float, bool or None`).
    Taze hesaplanan eğri de bu hâle indirilir (`_sade`) ki önbellekten okunan birebir aynısı olsun."""
    def duz(v):
        if isinstance(v, dict):
            return {str(a): duz(x) for a, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [duz(x) for x in v]
        if isinstance(v, np.generic):
            return v.item()
        return v

    return {str(a): duz(v) for a, v in t.attrs.items()}


def _sade(t: pd.DataFrame) -> pd.DataFrame:
    """Eğri tablosu, `attrs` JSON'a yazılabilir hâliyle (modül notu)."""
    u = t.copy()
    u.attrs = egri_bilgisi(t)
    return u


def _egri_yaz(t: pd.DataFrame, y: Path) -> None:
    """Önce geçici dosyaya, sonra yer değiştirerek (yarım dosya önbellekte kalmaz)."""
    y.parent.mkdir(parents=True, exist_ok=True)
    gecici = y.with_name(f".{y.name}.{os.getpid()}.yaziliyor")
    t.to_parquet(gecici, index=False)
    os.replace(gecici, y)


def _egri_oku(y: Path) -> pd.DataFrame | None:
    if not y.exists():
        return None
    try:
        return pd.read_parquet(y)
    except (OSError, ValueError):
        return None                     # bozuk ya da yarım dosya: yeniden hesaplanır


def egriler_onbellekte(yol: int, sezonlar, kollar, ortam: md_oyun.Ortam) -> bool:
    """Bu yolun bütün (sezon, kol) eğrileri önbellekte mi. Yalnız **doğruluk** ızgarası bununla girdiyi
    atlayabilir; para ızgarası atlayamaz, çünkü `opt` kolu `Ogrenilen`in `yasam` dışındaki alanlarını
    (ε̂, hafta günü, beden payı, kalıntı, iade) da ister ve onlar öğrenmeden gelir."""
    kaynak = _kaynak_anahtari(yol, ortam)
    return all(egri_yolu(yol, s, ad, ortam, kaynak).exists() for s in sezonlar for ad in kollar)


def egriler_al(yol: int, sezon: str, kollar, ortam: md_oyun.Ortam | None = None,
               girdi: YolGirdisi | None = None) -> dict[str, pd.DataFrame]:
    """`kollar` etiketlerinin eğrileri; **önbellekli** (modül notu). `E3` hakemden (gizli gerçeğin
    eğilimi), ötekiler yayımlanan veriden. Önbellekte olmayan bir kol varsa `girdi` kurulur
    (verilmediyse; bağlantı açar, dakikalar); hepsi önbellekteyse bağlantı **hiç** açılmaz."""
    kollar = tuple(kollar)
    ortam = ortam or ortam_modulu.kur()
    kaynak = _kaynak_anahtari(yol, ortam)
    yollar = {ad: egri_yolu(yol, sezon, ad, ortam, kaynak) for ad in kollar}
    sonuc = {ad: t for ad, y in yollar.items() if (t := _egri_oku(y)) is not None}
    eksik = [ad for ad in kollar if ad not in sonuc]
    if girdi is None and any(ad != "E3" for ad in eksik):
        girdi = yol_girdisi(yol, (sezon,), ortam)
    for ad in eksik:
        if ad == "E3":
            sonuc[ad] = hakem.e3_kahin(int(yol), sezon, ortam)
        else:
            uret_adi, secenek = kol_coz(ad)
            sonuc[ad] = egri.uret(uret_adi, girdi.kayitlar[sezon], girdi.maruziyetler[sezon], **secenek)
        sonuc[ad] = _sade(sonuc[ad])          # taze eğri de önbellekten okunanla birebir aynı olsun
        _egri_yaz(sonuc[ad], yollar[ad])
    return {ad: sonuc[ad] for ad in kollar}


def egilim_al(yol: int, sezon: str, ortam: md_oyun.Ortam | None = None) -> hakem.Egilim:
    """Gerçeğin eğilimi (`hakem.egilim`); testlerin sahteleyebildiği tek kapı."""
    return hakem.egilim(int(yol), sezon, ortam)


# ---------------------------------------------------------------------------
# Doğruluk ızgarası
# ---------------------------------------------------------------------------


def _egri_boyu(t: pd.DataFrame) -> dict:
    """Eğrinin alt kategori × dalga gruplarında son hafta dağılımı (taşınan bulgu: `hakem.gercek_egri`
    eğriyi ilk eksik bağda keser, markdown ise `boy`a kadar 1,0 ile doldurur; kısa eğrinin kuyruğunu
    `ogrenme.yasam_orani` son değere kelepçeler)."""
    alt = t[t["duzey"] == "alt_kategori"]
    if alt.empty:
        return {"son_hafta_min": None, "son_hafta_medyan": None, "son_hafta_maks": None,
                "egri_grup_sayisi": 0}
    son = alt.groupby(["grup", "dalga"])["hafta"].max()
    return {"son_hafta_min": int(son.min()), "son_hafta_medyan": float(son.median()),
            "son_hafta_maks": int(son.max()), "egri_grup_sayisi": int(len(son))}


def _pencere_agirligi(e: hakem.Egilim, evreler: dict) -> dict:
    """Evre/pencere kuralının gerçek veride ne kadar λ0 gördüğü. Taşınan bulgu: kural tanı notunun AW24
    karar gününden türetildi ve SS25'e **ölçülmeden** uygulandı; buradaki paylar onu ölçer. `bos_pencere`
    pencerede hiç talebi olmayan grup sayısıdır (o grup havuz oranına girmez, `olcutler._havuz_orani`)."""
    agirliklar = olcutler._agirliklar(e)
    toplam = sum(float(w.sum()) for w in agirliklar.values())
    sonuc = {"grup_sayisi": len(agirliklar), "lam0": toplam, "bos_pencere": 0, "son_hafta_maks": 0}
    for alan in ("pencere", "evre1", "evre2"):
        pay = 0.0
        for (_alt, _ust, dalga), w in agirliklar.items():
            a, b = getattr(evreler[dalga], alan)
            pay += float(w[max(a, 0):b].sum())
        sonuc[f"{alan}_payi"] = pay / toplam if toplam > 0 else None
    for (_alt, _ust, dalga), w in agirliklar.items():
        a, b = evreler[dalga].pencere
        sonuc["bos_pencere"] += int(float(w[max(a, 0):b].sum()) <= 0)
        sonuc["son_hafta_maks"] = max(sonuc["son_hafta_maks"], len(w) - 1)
    return sonuc


def _dogruluk_satiri(yol: int, sezon: str, ad: str, d: dict, t: pd.DataFrame) -> dict:
    """Bir kolun düz tablo satırı (`dogruluk`un kırılımları `ayrinti`ya gider)."""
    uret_adi, secenek = kol_coz(ad)
    return {"yol": int(yol), "sezon": sezon, "kol": ad, "uret": uret_adi,
            "dilim_sayisi": secenek.get("dilim_sayisi"), "esik": secenek.get("esik"),
            "wape": d["wape"], "simetrik_wape": d["simetrik_wape"],
            "evre1_tahmin": d["evre1_pencere"]["tahmin"], "evre1_gercek": d["evre1_pencere"]["gercek"],
            "evre2_tahmin": d["evre2_pencere"]["tahmin"], "evre2_gercek": d["evre2_pencere"]["gercek"],
            "yanlilik_evre1": d["egilim_yanliligi"]["evre1"], "yanlilik_evre2": d["egilim_yanliligi"]["evre2"],
            "kuyruk_n": d["kuyruk"]["n"], "kuyruk_medyan": d["kuyruk"].get("medyan"),
            "kuyruk_ort_mutlak": d["kuyruk"].get("ort_mutlak"),
            "kapsam": d["kapsam"]["olculen_agirlik_payi"], "lam0": d["lam0"], **_egri_boyu(t)}


def dogruluk_izgarasi(yollar=sabitler.YOLLAR, sezonlar=sabitler.TEST_SEZONLARI,
                      kollar=DOGRULUK_KOLLARI, ortam: md_oyun.Ortam | None = None) -> pd.DataFrame:
    """Doğruluk ızgarası (modül notu): simülasyon koşmaz. Düz tabloyu döner ve `cikti/oyun.json`'un
    `dogruluk` anahtarına (satırlar + kırılımlar) yazar."""
    ortam = ortam or ortam_modulu.kur()
    kollar = tuple(kollar)
    bilinmeyen = [a for a in kollar if a not in DOGRULUK_KOLLARI]
    if bilinmeyen:
        raise ValueError(f"bilinmeyen doğruluk kolu {bilinmeyen}; kollar: {DOGRULUK_KOLLARI}")
    satirlar, ayrinti = [], {}
    for yol in yollar:
        yol = int(yol)
        girdi = None
        if [a for a in kollar if a != "E3"] and not egriler_onbellekte(yol, sezonlar, kollar, ortam):
            girdi = yol_girdisi(yol, sezonlar, ortam)
        for sezon in sezonlar:
            t0 = time.perf_counter()
            e = egilim_al(yol, sezon, ortam)
            gercek = hakem.gercek_egri(e, sezon[:2])       # (yol, sezon) başına bir kez, bütün kollara
            egriler = egriler_al(yol, sezon, kollar, ortam, girdi=girdi)
            kol_kayitlari = {}
            for ad in kollar:
                d = olcutler.dogruluk(egriler[ad], e, gercek=gercek)
                kol_kayitlari[ad] = d
                satirlar.append(_dogruluk_satiri(yol, sezon, ad, d, egriler[ad]))
            # `ayristir` gerçeğin bileşimidir, kola bağlı değildir (G6 testli): bir kez
            ayr_kol = "E1" if "E1" in kollar else kollar[0]
            ayrinti[f"{yol}_{sezon}"] = {
                "kollar": kol_kayitlari, "ayristirma": olcutler.ayristir(egriler[ayr_kol], e),
                "ayristirma_kol": ayr_kol,
                "hakem_bilgi": e.bilgi, "evreler": {int(d): list(v) for d, v in olcutler.EVRELER[sezon].items()},
                "pencere_agirligi": _pencere_agirligi(e, olcutler.EVRELER[sezon]),
                "girdi": (girdi.bilgi().get(sezon) if girdi is not None else None),
                "egri_boyu": {ad: _egri_boyu(egriler[ad]) for ad in kollar},
                "egri_bilgi": {ad: egri_bilgisi(egriler[ad]) for ad in kollar}}
            al_oyun._ilerleme(f"dogruluk_y{yol}_{sezon}", time.perf_counter() - t0, False,
                              ortam.ilerleme_yolu, kol_sayisi=len(kollar))
        del girdi
        gc.collect()
    tablo = pd.DataFrame(satirlar)
    kayit = al_oyun.json_oku(ortam.oyun_yolu)
    if kayit.get("olcek", ortam.olcek) != ortam.olcek:
        raise ValueError(f"{ortam.oyun_yolu} {kayit['olcek']} ölçeğinde; bu ızgara {ortam.olcek}")
    kayit["olcek"] = ortam.olcek
    kayit["dogruluk"] = md_oyun._saf({"olcek": ortam.olcek, "kollar": list(kollar),
                                      "yollar": [int(y) for y in yollar], "sezonlar": list(sezonlar),
                                      "satirlar": satirlar, "ayrinti": ayrinti})
    al_oyun.json_yaz(ortam.oyun_yolu, kayit)
    return tablo


# ---------------------------------------------------------------------------
# Para ızgarası
# ---------------------------------------------------------------------------


def kalibrasyonu_kur(ortam: md_oyun.Ortam) -> dict:
    """`kural` kontrol kolunun α'sı: `cikti/kalibrasyon.json` yoksa markdown'ın kalibrasyonunu **bu
    vakanın** `cikti`'sına koşar (R11: devralınacak dosya yok; 18 TAM koşu, ~45 dk)."""
    try:
        return md_oyun.kalibrasyon_oku(ortam)
    except FileNotFoundError:
        GUNLUK.warning("kalibrasyon.json yok: markdown kalibrasyonu bu vakanın çıktısına koşuluyor "
                       "(18 koşu, %s)", ortam.olcek)
        md_oyun.kalibrasyon(ortam)
        return md_oyun.kalibrasyon_oku(ortam)


def toplam_kaydi(kosular: dict, ortam: md_oyun.Ortam, yollar, sezonlar, kollar) -> dict:
    """`toplamlar[yol][kol]`: iki test sezonunun option tablolarının birleşiminden markdown'ın
    `ozetle`si (iki koşunun toplamı). Kaydı ya da tablosu eksik olan (yol, kol) girmez."""
    sonuc: dict = {}
    etiketler = [(md_oyun.LUMODA, None), (sabitler.KONTROL, None)] + [(sabitler.TUKETICI, k) for k in kollar]
    for yol in yollar:
        yol = int(yol)
        for kol, egri_adi in etiketler:
            etiket = egri_adi or kol
            if kol == md_oyun.LUMODA:
                r = kosular.get(kosu_adi(yol, md_oyun.LUMODA))
                if not r or not md_oyun._tablolar_var(ortam, r):
                    continue
                dosyalar = [r["option_tablosu"].get(s) for s in sezonlar]
                kayitlar, yan = [r], None
            else:
                kayitlar = [kosular.get(kosu_adi(yol, kol, s, egri_adi)) for s in sezonlar]
                if not all(kayitlar) or not all(md_oyun._tablolar_var(ortam, r) for r in kayitlar):
                    continue
                dosyalar = [r["option_tablosu"] for r in kayitlar]
                yan = {a: sum(float(r["yan_etki"][a]) for r in kayitlar) for a in kayitlar[0]["yan_etki"]}
            if None in dosyalar or len({r["olcum_kodu"] for r in kayitlar}) != 1:
                continue
            t = pd.concat([pd.read_parquet(Path(ortam.cikti) / d) for d in dosyalar], ignore_index=True)
            sonuc.setdefault(str(yol), {})[etiket] = {
                "olcutler": md_olcutler.ozetle(t), **({"yan_etki": yan} if yan is not None else {}),
                "gecerli": all(bool(r["gecerli"]) for r in kayitlar),
                "kosular": [r["ad"] for r in kayitlar]}
    return md_oyun._saf(sonuc)


def _katki_tablosu(kaynak: dict, kollar, yollar, alan: str, ic_alan: str) -> dict | None:
    """`{kol: {yol: değer}}`; bir kol-yol eksikse None (bedel hesaplanamaz)."""
    cikti: dict = {}
    for kol in kollar:
        cikti[kol] = {}
        for yol in yollar:
            r = kaynak.get(str(int(yol)), {}).get(kol)
            if r is None or alan not in r:
                return None
            cikti[kol][int(yol)] = float(r[alan][ic_alan])
    return cikti


def bedel_kaydi(kosular: dict, toplamlar: dict, yollar, sezonlar, kollar) -> dict:
    """Parasal bedel (`olcutler.bedel`): sezon başına ve iki sezonun toplamı. Eksik kol-yol varsa o
    kayıt `None` kalır (yarım ızgara sessizce yanlış manşet basmasın)."""
    if tuple(kollar) != sabitler.PARA_KOLLARI:
        return {"not": f"bedel bütün para kollarını ister: {sabitler.PARA_KOLLARI}, koşulan {tuple(kollar)}"}
    sonuc: dict = {}
    for sezon in sezonlar:
        katki, yan = {}, {}
        tam = True
        for kol in kollar:
            katki[kol], yan[kol] = {}, {}
            for yol in yollar:
                r = kosular.get(kosu_adi(int(yol), sabitler.TUKETICI, sezon, kol))
                if not r or "olcutler" not in r:
                    tam = False
                    break
                katki[kol][int(yol)] = float(r["olcutler"]["katki"])
                yan[kol][int(yol)] = float(r["yan_etki"]["ciro_farki_test_disi"])
            if not tam:
                break
        sonuc[sezon] = olcutler.bedel(katki, yan) if tam else None
    k = _katki_tablosu(toplamlar, kollar, yollar, "olcutler", "katki")
    y = _katki_tablosu(toplamlar, kollar, yollar, "yan_etki", "ciro_farki_test_disi")
    sonuc["toplam"] = olcutler.bedel(k, y) if k is not None and y is not None else None
    return md_oyun._saf(sonuc)


def _egri_cakismasi(kimlikler: dict) -> list:
    """Aynı (yol, sezon) içinde **aynı eğriyi** taşıyan kol çiftleri: iki kol birebir aynı eğriyi
    kullanıyorsa aralarındaki fark tanım gereği 0 çıkar. Hata değil (düzeltme hiç düzeltmemiş olabilir)
    ama sessiz kalmamalı.

    Çakışma koşu **anahtarından** okunamaz: `motor.anahtar_icerigi` koşunun **adını** da anahtara koyar,
    bu yüzden `E1_opt_AW24` ile `E2a_opt_AW24`nin anahtarı eğriler birebir aynı olsa da farklıdır (ölçülen
    davranış; `test_enjekte_egri_anahtari_degistirir`). Anahtarların farklı olması enjeksiyonun çalıştığını
    **göstermez**; ölçüt eğrinin içerik kimliğidir (`Ogrenilen.kimlik()`)."""
    cakisma = []
    for (yol, sezon), kol_kimlik in sorted(kimlikler.items()):
        ters: dict = {}
        for kol, a in kol_kimlik.items():
            ters.setdefault(a, []).append(kol)
        for kollar in ters.values():
            if len(kollar) > 1:
                cakisma.append({"yol": int(yol), "sezon": sezon, "kollar": sorted(kollar)})
    return cakisma


def _ozetle(kayit: dict, kosular: dict, egri_kimlikleri: dict, ortam: md_oyun.Ortam,
            yollar, sezonlar, kollar) -> None:
    """`toplamlar`, `bedel` ve `egri_cakismasi`'nı `kayit`e yazar; her birinin hatası **yutulur** ve
    `ozet_hatasi`'na kaydedilir.

    Neden yutuluyor: bunlar raporlama özetleridir, koşunun kendisi değil. Biri patlarsa (ör. eksik bir
    anahtar adı) 55 koşuluk, 5 saatlik ızgara durmamalı — hele `bedel_kaydi`'nın gövdesi bir sezonun
    **beş yolu** bittikten sonra, yani ızgaranın sonlarında ilk kez çalıştığı için: orada bir hata
    bütün simülasyonlar bittikten sonra ızgarayı düşürürdü. Koşu kayıtları bu çağrıdan önce diske
    yazılmış olur; özet bir sonraki koşuda ya da `--sadece-onbellek --zorla` ile yeniden kurulur."""
    hatalar = {}
    for ad, islev in (("toplamlar", lambda: toplam_kaydi(kosular, ortam, yollar, sezonlar, kollar)),
                      ("bedel", lambda: bedel_kaydi(kosular, kayit.get("toplamlar") or {}, yollar,
                                                    sezonlar, kollar)),
                      ("egri_cakismasi", lambda: _egri_cakismasi(egri_kimlikleri))):
        try:
            kayit[ad] = islev()
        except Exception as e:                            # noqa: BLE001 — raporlama ızgarayı durdurmaz
            hatalar[ad] = f"{type(e).__name__}: {e}"
            GUNLUK.exception("%s özeti kurulamadı; ızgara sürüyor, koşu kayıtları diskte", ad)
    if hatalar:
        kayit["ozet_hatasi"] = hatalar
    else:
        kayit.pop("ozet_hatasi", None)


def para_izgarasi(yollar=sabitler.YOLLAR, sezonlar=sabitler.TEST_SEZONLARI,
                  kollar=sabitler.PARA_KOLLARI, ortam: md_oyun.Ortam | None = None,
                  kontrol: bool = True, sadece_onbellek: bool = False, zorla: bool = False) -> dict:
    """Para ızgarasını sırayla koşar ve ölçer (modül notu); her koşudan sonra `cikti/oyun.json`.
    Yarıda kalan ızgara önbellekten sürer (`ilerleme.jsonl`'ın `onbellekten` alanı bunu söyler).

    `sadece_onbellek`: önbellekte olmayan koşu koşulmaz, atlanır; `zorla`: kayıt tutsa da yeniden ölçer.

    Kayıttaki `egri_cakismasi` yalnız **bu koşumun** kollarını kapsar: `--kol` ile daraltılmış bir koşum
    önceki tam koşumun bulgusunu siler. Rapor onu tam bir koşumdan okumalı.
    """
    ortam = ortam or ortam_modulu.kur()
    liste = izgara_listesi(yollar, sezonlar, kollar, kontrol)
    kayit = al_oyun.json_oku(ortam.oyun_yolu)
    if kayit.get("olcek", ortam.olcek) != ortam.olcek:
        raise ValueError(f"{ortam.oyun_yolu} {kayit['olcek']} ölçeğinde; bu ızgara {ortam.olcek}")
    kayit["olcek"] = ortam.olcek
    kosular = kayit.setdefault("kosular", {})
    yol_kayitlari = kayit.setdefault("yollar", {})
    kal = kalibrasyonu_kur(ortam) if any(k.kosum.kol == sabitler.KONTROL for k in liste) else None
    kahin: dict = {}
    egri_kimlikleri: dict = {}
    Y, girdi, egriler = None, None, {}
    for pk in liste:
        ks = pk.kosum
        if Y is None or Y.yol != ks.yol:
            Y, girdi, egriler = None, None, {}
            gc.collect()                                   # önceki yolun tabloları bırakılır
            # Eğrisiz başlar: Lumoda ve `kural` koşuları `ogrenilen`i hiç çağırmaz
            Y = EgriYol(ks.yol, ortam, "", {}, kahin)
            if any(k.egri is not None for k in liste if k.kosum.yol == ks.yol):
                # Yayımlanan bağlantı yol başına bir kez: kayıt, maruziyet ve temel öğrenme birlikte.
                # Eğriler önbellekte olsa da kurulur: `opt` kolu `Ogrenilen`in `yasam` dışındaki bütün
                # alanlarını da ister (ε̂, hafta günü, beden payı, kalıntı, iade) ve onlar öğrenmeden
                # gelir. Önbellek simülasyonu kurtarır (saatler), girdiyi (dakikalar) kurtarmaz.
                girdi = yol_girdisi(ks.yol, sezonlar, ortam, Y=Y)
                Y.ogrenme_ver(girdi.ogrenilenler)
        if pk.egri is not None:
            if ks.sezon not in egriler:
                egriler[ks.sezon] = egriler_al(ks.yol, ks.sezon, kollar, ortam, girdi=girdi)
            Y.kol_sec(pk.egri, {ks.sezon: egriler[ks.sezon][pk.egri]})
            egri_kimlik = Y.egri_kimligi(ks.sezon)
            egri_kimlikleri.setdefault((ks.yol, ks.sezon), {})[pk.egri] = egri_kimlik
        else:
            egri_kimlik = None
            Y.kol_sec("", {})
        if sadece_onbellek and not Y.onbellekte(ks, kal):
            al_oyun._ilerleme(ks.ad, 0.0, False, ortam.ilerleme_yolu, atlandi="önbellekte yok")
            continue
        r = md_oyun.kos_bir(ks, Y, kal, kosular.get(ks.ad), zorla=zorla)
        if pk.egri is not None:
            r = {**r, "egri": pk.egri, "egri_kimlik": egri_kimlik}
        kosular[ks.ad] = r
        yol_kayitlari[str(ks.yol)] = {**yol_kayitlari.get(str(ks.yol), {}), **Y.bilgi(),
                                      **({"egri_girdisi": girdi.bilgi()} if girdi is not None else {})}
        # Bitmiş koşu ÖNCE diske: özetleyicilerden biri patlarsa bu koşunun kaydı kaybolmasın
        al_oyun.json_yaz(ortam.oyun_yolu, kayit)
        _ozetle(kayit, kosular, egri_kimlikleri, ortam, yollar, sezonlar, kollar)
        al_oyun.json_yaz(ortam.oyun_yolu, kayit)
    for c in _egri_cakismasi(egri_kimlikleri):
        GUNLUK.warning("yol %s %s: %s kolları aynı eğriyi (aynı içerik kimliğini) taşıyor; aralarındaki "
                       "fark tanım gereği 0 çıkar", c["yol"], c["sezon"], ", ".join(c["kollar"]))
    return kayit


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _ortam(olcek: str) -> md_oyun.Ortam:
    olcek = olcek.lower()
    kok = ortam_modulu.CIKTI if olcek == "tam" else ortam_modulu.CIKTI / "kucuk"
    return md_oyun.Ortam(olcek=olcek, onbellek=kok / "kosular", cikti=kok, ogrenme=kok / "ogrenme")


def main(argv=None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="python -m yasam_egrisi.oyun")
    alt = ap.add_subparsers(dest="komut", required=True)
    dg = alt.add_parser("dogruluk", help="doğruluk ızgarası (simülasyonsuz; cikti/oyun.json)")
    pr = alt.add_parser("para", help="para ızgarası (TAM 55 koşu, ~4–5 sa; cikti/oyun.json)")
    hp = alt.add_parser("hepsi", help="doğruluk, sonra para")
    for p in (dg, pr, hp):
        p.add_argument("--yol", type=int, action="append", help="yalnız bu yol(lar)")
        p.add_argument("--sezon", action="append", choices=list(sabitler.TEST_SEZONLARI))
        p.add_argument("--kol", action="append", help="yalnız bu kol(lar)")
        p.add_argument("--olcek", default="TAM", type=str.upper, choices=["TAM", "KUCUK"])
    for p in (pr, hp):
        p.add_argument("--kontrolsuz", action="store_true",
                       help="`kural` kontrol kolunu koşma (spec §7: ızgarayı daraltma)")
        p.add_argument("--sadece-onbellek", action="store_true", help="önbellekte olmayanı koşmaz")
        p.add_argument("--zorla", action="store_true", help="kayıt tutsa da yeniden ölç")
    a = ap.parse_args(argv)
    ortam = _ortam(a.olcek)
    yollar = sabitler.YOLLAR if a.yol is None else tuple(a.yol)
    sezonlar = sabitler.TEST_SEZONLARI if a.sezon is None else tuple(a.sezon)
    al_oyun.uyanik_tut()
    t0 = time.perf_counter()
    if a.komut in ("dogruluk", "hepsi"):
        kollar = DOGRULUK_KOLLARI if a.kol is None else tuple(a.kol)
        bilinmeyen = [k for k in kollar if k not in DOGRULUK_KOLLARI]
        if bilinmeyen:
            ap.error(f"bilinmeyen doğruluk kolu {bilinmeyen}; kollar: {DOGRULUK_KOLLARI}")
        t = dogruluk_izgarasi(yollar=yollar, sezonlar=sezonlar, kollar=kollar, ortam=ortam)
        goster = [s for s in ("yol", "sezon", "kol", "wape", "simetrik_wape", "yanlilik_evre1",
                              "yanlilik_evre2", "kuyruk_medyan", "kuyruk_ort_mutlak", "kapsam",
                              "son_hafta_min") if s in t.columns]
        with pd.option_context("display.width", 220, "display.max_rows", 600):
            print(t[goster].round(4).to_string(index=False) if len(t) else "(boş ızgara)", flush=True)
        print(f"(tam tablo ve kırılımlar: {ortam.oyun_yolu} -> dogruluk)", flush=True)
    if a.komut in ("para", "hepsi"):
        kollar = sabitler.PARA_KOLLARI if a.kol is None else tuple(a.kol)
        bilinmeyen = [k for k in kollar if k not in sabitler.PARA_KOLLARI]
        if bilinmeyen:
            ap.error(f"bilinmeyen para kolu {bilinmeyen} (E0 para kolu değil); "
                     f"kollar: {sabitler.PARA_KOLLARI}")
        if not a.kontrolsuz:
            kalibrasyonu_kur(ortam)            # ızgaradan önce: 18 koşu, ~45 dk (R11)
        k = para_izgarasi(yollar=yollar, sezonlar=sezonlar, kollar=kollar, ortam=ortam,
                          kontrol=not a.kontrolsuz, sadece_onbellek=a.sadece_onbellek, zorla=a.zorla)
        b = (k.get("bedel") or {}).get("toplam")
        if b:
            print(f"bedel (iki sezon toplamı): e3−e1 medyan {b['e3_eksi_e1']['medyan']:,.0f}, "
                  f"e2a−e1 {b['e2a_eksi_e1']['medyan']:,.0f}, e2b−e1 {b['e2b_eksi_e1']['medyan']:,.0f}",
                  flush=True)
    print(f"{a.komut} bitti: {time.perf_counter() - t0:.0f} sn", flush=True)


if __name__ == "__main__":
    main()

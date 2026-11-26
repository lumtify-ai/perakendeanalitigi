"""Kayıt tablosu kapısı: bir (yol, sezon) için dört eğri kolunun ortak öğrenme kayıtları (spec §3, K8).

Tek öğrenme geçişi: `markdown.ogrenme.ogren` günlük tabloyu (`gunluk.parquet`) ve ortak çarpanları
(`carpanlar.pkl`) `ortam.ogrenme` altında önbelleğe yazar; `Kayit.kayit` ve `Kayit.ham` o **aynı**
günlük tablodan okunur, böylece E0–E3 aynı veriden öğrenir ve karşılaştırılabilir kalır.

    kayit_al(yol, sezon, ortam=None) -> Kayit

Bu modül karar modülü değil, tesisattır: markdown'ın `oyun.Yol`'u gibi motora uzanabilir (yolun
Lumoda koşusunu açar). Ama `Kayit` yalnız aşağıda yayımlanan alanları taşır; gizli gerçeğe ait hiçbir
nesne eğri kollarına (`egri`, `maruziyet`) bu kapıdan geçemez (`test_kayit_alanlari_yayimlanan`).

Önbellek: ikinci çağrı günlük tabloyu yeniden kurmaz. Önbellek girdisinin anahtarı tutmuyorsa (kod ya da
kaynak değişti) ya da dosyaları okunamıyorsa girdi yeniden kurulur ve sessizce yeniden öğrenilir; sonuç
aynıdır.

Yalnız yol 0 (yayımlanan v4 DuckDB) bu görevde sınandı; yol 1–4 yolun Lumoda koşusunun yayımlanan
biçiminden öğrenir (`oyun.Yol._baglanti`); o koşular üretilince sınanır.
"""

import gc
import hashlib
import json
import pickle
import shutil
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow
from markdown import ogrenme, oyun
from markdown import sabitler as markdown_sabitler
from perakende_analitik import ozellikler

from yasam_egrisi import ortam as ortam_modulu
from yasam_egrisi import sabitler

# Önbellek dosyası okunamayınca yeniden öğrenmeyi tetikleyen hatalar (bozuk ya da yarım dosya)
_OKUNAMAZ = (pickle.UnpicklingError, EOFError, OSError, json.JSONDecodeError, pyarrow.ArrowException)

HAM_SUTUNLARI = ["hucre", "magaza_id", "urun_id", "hafta", "A", "N", "dalga", "alt_kategori",
                 "ust_kategori"]


@dataclass(frozen=True, eq=False)
class Kayit:
    """Bir (yol, test sezonu) için eğri kollarının ortak girdisi. Değişmez kabul edilir.

    `kayit`: `ogrenme.yasam_kayitlari` çıktısı (hücre × lansmandan hafta; yalnız stoklu gün, karakter
    bölünmüş: `A` düzeltilmiş satış, `N` stoklu gün) ve `hucre` anahtarının açılmış hâli `magaza_id`,
    `urun_id`. `ham`: E0 için aynı hücre × hafta; stoklu/stoksuz ayrımı ve karakter bölmesi yok: `A` ham
    brüt satış adedi, `N` o haftada hücrenin (stoksuz dahil) gün sayısı."""

    yol: int
    sezon: str
    bitis: date
    sezonlar: tuple
    ogrenilen: ogrenme.Ogrenilen
    kayit: pd.DataFrame
    ham: pd.DataFrame


def _sezon_denetle(sezon: str) -> None:
    if sezon not in sabitler.TEST_SEZONLARI:
        raise ValueError(f"sezon {sezon!r} ölçülen test sezonlarından değil: {sabitler.TEST_SEZONLARI}")


def _anahtar_dizini(onbellek: Path, sezon: str, bitis: date, kaynak_kimligi: str) -> Path:
    """`ogrenme.ogren`in bu girdi için kullandığı önbellek dizini (aynı anahtar, aynı özet)."""
    anahtar = {"kaynak": str(kaynak_kimligi), "test_sezonu": sezon, "bitis": bitis.isoformat(),
               "kod": ogrenme._kod_ozeti()}
    ozet = hashlib.sha256(json.dumps(anahtar, sort_keys=True).encode()).hexdigest()[:16]
    return Path(onbellek) / f"{ozet}_{sezon}"


def _ogren(con, sezon: str, bitis: date, onbellek: Path, kimlik: str) -> ogrenme.Ogrenilen:
    """`ogren`; önbellek okunamazsa girdiyi silip bir kez yeniden dener."""
    try:
        return ogrenme.ogren(con, sezon, bitis, onbellek=onbellek, kaynak_kimligi=kimlik)
    except _OKUNAMAZ:
        shutil.rmtree(_anahtar_dizini(onbellek, sezon, bitis, kimlik), ignore_errors=True)
        return ogrenme.ogren(con, sezon, bitis, onbellek=onbellek, kaynak_kimligi=kimlik)


def _hucre_haritalari(con, sezonlar) -> tuple[pd.DataFrame, pd.DataFrame]:
    """`yasam_kayitlari`nın `hucre` anahtarının çözümü: (ürünler, mağazalar), aynı sırayla."""
    urun = ogrenme._urunler(con, sezonlar)
    magaza = con.execute("select magaza_id::varchar as m, tip::varchar = 'Outlet' as outlet "
                         "from magaza order by 1").df()
    return urun, magaza


def _kimlik_sutunlari(t: pd.DataFrame, urun: pd.DataFrame, magaza: pd.DataFrame) -> pd.DataFrame:
    """`hucre = mağaza_sırası × ürün_sayısı + ürün_sırası` anahtarını `magaza_id`, `urun_id`'ye açar."""
    nu = len(urun)
    h = t["hucre"].to_numpy(np.int64)
    t = t.copy()
    t.insert(1, "magaza_id", magaza["m"].to_numpy()[h // nu])
    t.insert(2, "urun_id", urun["urun_id"].to_numpy()[h % nu])
    return t


def _ham_tablo(con, gunluk: Path, sezonlar, urun: pd.DataFrame, magaza: pd.DataFrame) -> pd.DataFrame:
    """E0'ın ham tablosu: `yasam_kayitlari` ile aynı hücreler, haftalar, outlet ve çıkış kuralı, ama
    durum süzgeci ve karakter bölmesi yok (stoksuz günler de sayılır)."""
    nu = len(urun)
    u_cikis = urun["cikis"].to_numpy(dtype="datetime64[ns]")
    parcalar = []
    for sezon in sezonlar:
        u = urun[urun["sezon"] == sezon]
        if u.empty:
            continue
        df = pd.read_parquet(gunluk, columns=["tarih", "magaza_id", "urun_id", "option_id", "brut_satis"],
                             filters=[("option_id", "in", sorted(u["option_id"].unique()))])
        uk = pd.Index(urun["urun_id"]).get_indexer(df["urun_id"].cat.categories.astype(str))[
            df["urun_id"].cat.codes.to_numpy()]
        mk = pd.Index(magaza["m"]).get_indexer(df["magaza_id"].cat.categories.astype(str))[
            df["magaza_id"].cat.codes.to_numpy()]
        tut = (uk >= 0) & (mk >= 0)
        tut[tut] &= (df["tarih"].to_numpy()[tut] < u_cikis[uk[tut]]) \
            & ~magaza["outlet"].to_numpy(bool)[mk[tut]]
        df, uk, mk = df[tut].reset_index(drop=True), uk[tut], mk[tut]
        if df.empty:
            continue
        df = ozellikler.ekle(con, df, ["yas_gun"])
        g = pd.DataFrame({"hucre": mk.astype(np.int64) * nu + uk,
                          "hafta": df["yas_gun"].to_numpy().astype(np.int64) // 7,
                          "A": df["brut_satis"].to_numpy(np.float64), "N": 1.0})
        del df
        g = g[g["hafta"] >= 0].groupby(["hucre", "hafta"], sort=True)[["A", "N"]].sum().reset_index()
        ui = (g["hucre"].to_numpy() % nu).astype(np.int64)
        for s in ("dalga", "alt_kategori", "ust_kategori"):
            g[s] = urun[s].to_numpy()[ui]
        parcalar.append(g)
        gc.collect()
    if not parcalar:
        return pd.DataFrame(columns=HAM_SUTUNLARI)
    return _kimlik_sutunlari(pd.concat(parcalar, ignore_index=True), urun, magaza)[HAM_SUTUNLARI]


def kayit_uret(con, yol: int, sezon: str, onbellek: Path, kaynak_kimligi: str) -> Kayit:
    """`con` yayımlanan v4 tablolarını gösterir (`ogrenme.ogren` ile aynı sözleşme); `onbellek`
    `ortam.ogrenme`'dir. Günlük tablo önbellekte bir kez kurulur; `ogren` ve kayıt tabloları ondan okur."""
    _sezon_denetle(sezon)
    bitis = pd.Timestamp(markdown_sabitler.OGRENME_BITIS[sezon]).date()
    onbellek = Path(onbellek)
    og = _ogren(con, sezon, bitis, onbellek, kaynak_kimligi)
    dizin = _anahtar_dizini(onbellek, sezon, bitis, kaynak_kimligi)
    gunluk, carp = dizin / "gunluk.parquet", dizin / "carpanlar.pkl"
    if not (gunluk.exists() and carp.exists()):
        raise RuntimeError(f"öğrenme önbelleği beklenen yerde değil: {dizin}")
    with open(carp, "rb") as f:
        c = pickle.load(f)
    urun, magaza = _hucre_haritalari(con, og.sezonlar)
    kayit = _kimlik_sutunlari(ogrenme.yasam_kayitlari(con, gunluk, c, og.sezonlar), urun, magaza)
    ham = _ham_tablo(con, gunluk, og.sezonlar, urun, magaza)
    return Kayit(yol=int(yol), sezon=sezon, bitis=og.bitis, sezonlar=tuple(og.sezonlar), ogrenilen=og,
                 kayit=kayit, ham=ham)


def kayit_al(yol: int, sezon: str, ortam: oyun.Ortam | None = None) -> Kayit:
    """Yolun (yol 0: yayımlanan v4; öteki: yolun Lumoda koşusu) `sezon` için kayıt tablosu."""
    _sezon_denetle(sezon)                    # bağlantı açmadan önce
    ortam = ortam or ortam_modulu.kur()
    with tempfile.TemporaryDirectory(prefix="yasam_egrisi_kayit_") as gecici:
        con, kimlik = oyun.Yol(yol, ortam)._baglanti(Path(gecici))
        try:
            if kimlik is None:
                kimlik = ogrenme.kaynak_kimligi_bul(con)
            return kayit_uret(con, yol, sezon, ortam.ogrenme, kimlik)
        finally:
            con.close()
            gc.collect()

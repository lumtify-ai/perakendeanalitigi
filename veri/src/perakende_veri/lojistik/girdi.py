"""Yayimlanan v4 + CRM'i salt okunur okur; KUCUK olcekte sehir suzgecini uygular.

Her baglanti `read_only=True` ile acilir; dosyalara yazilmaz. Buyuk tablolar
(CRM `fis_satir`) SQL'de suzulur, pandas'a yalniz sonuc gelir. DuckDB ENUM
sutunlari `::VARCHAR` ile duz `str` olur; tarihler `datetime64[ns]`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd

from .sabitler import (
    GIRDI_CRM,
    GIRDI_V4,
    KUCUK_SEHIRLER,
    PENCERE,
    YAYIMLANAN_DOSYALAR,
    Olcek,
)


@dataclass(frozen=True)
class Girdi:
    olcek: str
    magaza: pd.DataFrame
    magaza_olay: pd.DataFrame
    urun: pd.DataFrame
    sezon: pd.DataFrame
    sevkiyat: pd.DataFrame  # pencere ici; kategoriler str
    satis_ciro: float  # pencerede ONL disi satis.tutar toplami (KUCUK: secili magazalar)
    online_satis: pd.DataFrame  # fis_id, tarih, saat_dk, urun_id, adet
    online_iade: pd.DataFrame  # fis_satir_id, tarih, saat_dk, urun_id, adet (> 0)


def yayimlanan_parmak_izi() -> dict[str, tuple[int, int]]:
    """`YAYIMLANAN_DOSYALAR` basina (st_size, st_mtime_ns)."""
    sonuc = {}
    for p in YAYIMLANAN_DOSYALAR:
        s = p.stat()
        sonuc[str(p)] = (s.st_size, s.st_mtime_ns)
    return sonuc


def _tarihler(df: pd.DataFrame, *sutunlar: str) -> pd.DataFrame:
    for s in sutunlar:
        df[s] = pd.to_datetime(df[s]).astype("datetime64[ns]")
    return df


def _v4_oku(yol: Path, secili: list[str] | None) -> dict:
    """secili None ise TAM; aksi halde fiziksel magaza kimlikleri (ONL otomatik eklenir)."""
    bas, son = (d.strftime("%Y-%m-%d") for d in PENCERE)
    con = duckdb.connect(str(yol), read_only=True)
    try:
        if secili is None:
            mag_sart = ""
            ids = None
        else:
            ids = sorted(set(secili) | {"ONL"})
            mag_sart = "WHERE magaza_id IN (SELECT unnest($ids))"
        arg = {"ids": ids} if ids is not None else {}

        magaza = con.execute(f"SELECT * FROM magaza {mag_sart} ORDER BY magaza_id", arg).df()
        olay = con.execute(f"SELECT * FROM magaza_olay {mag_sart} ORDER BY magaza_id, olay_tarihi", arg).df()
        urun = con.execute("SELECT * FROM urun ORDER BY urun_id").df()
        sezon = con.execute("SELECT * FROM sezon ORDER BY sezon_kodu, dalga").df()

        if ids is None:
            sev_sart, sat_sart = "", ""
            sev_arg = sat_arg = {}
        else:
            dugum = sorted(set(ids) | {"DEPO"})
            sev_sart = "AND kaynak::VARCHAR IN (SELECT unnest($d)) AND hedef::VARCHAR IN (SELECT unnest($d))"
            sev_arg = {"d": dugum}
            sat_sart = "AND magaza_id::VARCHAR IN (SELECT unnest($m))"
            sat_arg = {"m": [i for i in ids if i != "ONL"]}
        sevkiyat = con.execute(
            "SELECT tarih, varis_tarihi, kaynak::VARCHAR AS kaynak, hedef::VARCHAR AS hedef, "
            "urun_id::VARCHAR AS urun_id, adet, tip::VARCHAR AS tip, paket_id::VARCHAR AS paket_id "
            f"FROM sevkiyat WHERE tarih BETWEEN '{bas}' AND '{son}' {sev_sart}",
            sev_arg,
        ).df()
        ciro = con.execute(
            f"SELECT coalesce(sum(tutar), 0) FROM satis WHERE tarih BETWEEN '{bas}' AND '{son}' "
            f"AND magaza_id::VARCHAR <> 'ONL' {sat_sart}",
            sat_arg,
        ).fetchone()[0]
    finally:
        con.close()
    _tarihler(magaza, "acilis_tarihi", "kapanis_tarihi")
    _tarihler(olay, "karar_tarihi", "olay_tarihi", "bitis_tarihi")
    _tarihler(sevkiyat, "tarih", "varis_tarihi")
    return dict(magaza=magaza, magaza_olay=olay, urun=urun, sezon=sezon, sevkiyat=sevkiyat, ciro=float(ciro))


_SAAT_DK = "(CAST(substr(f.saat, 1, 2) AS INTEGER) * 60 + CAST(substr(f.saat, 4, 2) AS INTEGER))"


def _crm_oku(yol: Path, iller: tuple[str, ...] | None) -> tuple[pd.DataFrame, pd.DataFrame]:
    bas, son = (d.strftime("%Y-%m-%d") for d in PENCERE)
    if iller is None:
        il_ek, arg = "", {}
    else:
        il_ek = "AND f.musteri_id IN (SELECT musteri_id FROM musteri WHERE il IN (SELECT unnest($iller)))"
        arg = {"iller": list(iller)}
    con = duckdb.connect(str(yol), read_only=True)
    try:
        sat = con.execute(
            f"SELECT f.fis_id, f.tarih, {_SAAT_DK} AS saat_dk, s.urun_id, s.adet "
            "FROM fis f JOIN fis_satir s USING (fis_id) "
            f"WHERE f.kanal = 'online' AND f.fis_tipi = 'satis' AND f.tarih BETWEEN '{bas}' AND '{son}' {il_ek} "
            "ORDER BY f.tarih, f.fis_id, s.satir_no",
            arg,
        ).df()
        iade = con.execute(
            f"SELECT s.fis_satir_id, f.tarih, {_SAAT_DK} AS saat_dk, s.urun_id, -s.adet AS adet "
            "FROM fis f JOIN fis_satir s USING (fis_id) "
            f"WHERE f.kanal = 'online' AND f.fis_tipi = 'iade' AND f.tarih BETWEEN '{bas}' AND '{son}' {il_ek} "
            "ORDER BY f.tarih, f.fis_id, s.satir_no",
            arg,
        ).df()
    finally:
        con.close()
    for df in (sat, iade):
        _tarihler(df, "tarih")
        df["saat_dk"] = df["saat_dk"].astype("int64")
        df["adet"] = df["adet"].astype("int64")
    return sat, iade


def girdi_oku(olcek: Olcek = "tam", v4_yolu: Path = GIRDI_V4, crm_yolu: Path = GIRDI_CRM) -> Girdi:
    """Yayimlanan girdileri salt okunur okur. KUCUK: Istanbul, Ankara, Erzurum magazalari."""
    if olcek not in ("tam", "kucuk"):
        raise ValueError(f"olcek 'tam' ya da 'kucuk' olmali: {olcek!r}")
    secili = None
    if olcek == "kucuk":
        con = duckdb.connect(str(v4_yolu), read_only=True)
        try:
            secili = [r[0] for r in con.execute(
                "SELECT magaza_id FROM magaza WHERE sehir IN (SELECT unnest($s)) AND magaza_id <> 'ONL'",
                {"s": list(KUCUK_SEHIRLER)},
            ).fetchall()]
        finally:
            con.close()
    v = _v4_oku(v4_yolu, secili)
    sat, iade = _crm_oku(crm_yolu, KUCUK_SEHIRLER if olcek == "kucuk" else None)
    return Girdi(
        olcek=olcek, magaza=v["magaza"], magaza_olay=v["magaza_olay"], urun=v["urun"],
        sezon=v["sezon"], sevkiyat=v["sevkiyat"], satis_ciro=v["ciro"],
        online_satis=sat, online_iade=iade,
    )

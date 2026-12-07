"""Katmani yazar: `python -m perakende_veri.lojistik.uret [--kucuk] [--tohum N] [--hedef D]`.

Cikti (`hedef`, varsayilan `cikti/v4_lojistik/`; `--kucuk` ile `cikti/v4_lojistik_kucuk/`):
- `parquet/<tablo>.parquet`: butun tablolar (zstd; satir sirasi sabit, zaman damgasi yok:
  ayni tohum ayni baytlari verir).
- `lumoda-v4-lojistik.duckdb`: butun tablolar, parquet'ten; saat bileseni olmayan tarihler
  DATE.
- `csv/<tablo>.csv`: `YALNIZ_PARQUET` disindakiler (DuckDB `COPY`).
- `meta.json`: tohum, olcek, katman surumu ve girdilerin parmak izi (dosya adi, boyut,
  mtime_ns). `LojistikVeri.oku` tohumu buradan alir. `yaz` once eski `meta.json`'u siler,
  en son yazar: yarida kalan bir yazma eski bir meta'yla okunamaz.

Yazma CRM'in `yaz` kalibini izler (ona dokunmaz). Hedef yayimlanan bir dosyanin dizini ya da
`cikti/v4/`, `cikti/v4_crm/` altindaysa reddedilir (`yasak_hedef`).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import duckdb
import pandas as pd

from .sabitler import CIKTI_DIZINI, DUCKDB_ADI, LOJ_TOHUM, YAYIMLANAN_DOSYALAR
from .tablolar import KATMAN_SURUMU, SUTUNLAR, TABLOLAR

META_ADI = "meta.json"
YALNIZ_PARQUET = ("toplama_satiri", "toplama_gerceklesen")  # buyuk: csv yazilmaz
PARQUET_SIKISTIRMA = "zstd"
KUCUK_DIZINI = CIKTI_DIZINI.with_name(CIKTI_DIZINI.name + "_kucuk")
# Yayimlanan paket dizinleri: katman buralara da yazmaz (Kaggle ve HF'ye ekleme yok).
PAKET_DIZINLERI = (CIKTI_DIZINI.parent / "kaggle", CIKTI_DIZINI.parent / "hf")


def yasak_hedef(hedef: Path) -> str | None:
    """Hedef yazilamazsa nedeni, yazilabilirse None.

    Yasak: yayimlanan bir dosyanin kendisi ya da altinda; yayimlanan bir dosyanin dizini;
    o dizinin altinda (yalniz `CIKTI_DIZINI`'nin ust dizini olan ortak `cikti/` haric: onun
    altindaki ayri dizinler, `v4_lojistik/` gibi, serbesttir; `cikti/v4/` ve `cikti/v4_crm/`
    girdilerin dizinidir, yasaktir); yayimlanan paket dizinleri (`kaggle/`, `hf/`)."""
    h = Path(hedef).resolve()
    ortak = {d.resolve() for d in CIKTI_DIZINI.parents}
    for p in YAYIMLANAN_DOSYALAR:
        p = p.resolve()
        d = p.parent
        if h == p or p in h.parents:
            return f"yayimlanan dosya: {p}"
        if h == d:
            return f"yayimlanan dosyanin dizini: {d}"
        if d in h.parents and d not in ortak:
            return f"yayimlanan dosyanin dizini altinda: {d}"
    for d in PAKET_DIZINLERI:
        d = d.resolve()
        if h == d or d in h.parents:
            return f"yayimlanan paket dizini: {d}"
    return None


def _tarih_sutunlari(df: pd.DataFrame) -> list[str]:
    """Saat bileseni olmayan datetime sutunlari (DuckDB'de DATE)."""
    out = []
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            s = df[c].dropna()
            if not len(s) or (s == s.dt.normalize()).all():
                out.append(c)
    return out


def _sql_metin(yol: Path) -> str:
    """Yolu SQL metin sabiti yapar (tek tirnak kacisli)."""
    return "'" + yol.as_posix().replace("'", "''") + "'"


def meta(tohum: int, olcek: str | None) -> dict:
    """`meta.json` icerigi. Kosunun saati yazilmaz; girdilerin parmak izi dosyalarin
    `mtime_ns`'ini tasir, bu yuzden ayni girdi dosyalari ve ayni tohum ayni metni verir."""
    from .girdi import yayimlanan_parmak_izi

    iz = yayimlanan_parmak_izi()
    return {
        "katman_surumu": KATMAN_SURUMU,
        "olcek": olcek,
        "tohum": int(tohum),
        "girdi_parmak_izi": {Path(p).name: {"boyut": b, "mtime_ns": m}
                             for p, (b, m) in sorted(iz.items())},
    }


def yaz(tablolar: dict[str, pd.DataFrame], hedef: Path = CIKTI_DIZINI,
        tohum: int | None = None) -> dict[str, float]:
    """Parquet (hepsi), DuckDB (hepsi, parquet'ten), csv (`YALNIZ_PARQUET` haric) ve
    `meta.json`. Adim sureleri (sn). Tablolar tam olarak `TABLOLAR` ve sutunlari tam olarak
    `SUTUNLAR` olmali (beyaz liste yazmada da sinanir). `tohum` verilmezse `katmani_kur`'un
    dondurdugu `Katman`'in tohumu; ikisi verilip celisirse hata."""
    neden = yasak_hedef(hedef)
    if neden:
        raise ValueError(f"hedef reddedildi ({neden})")
    k_tohum = getattr(tablolar, "tohum", None)
    if tohum is not None and k_tohum is not None and int(tohum) != k_tohum:
        raise ValueError(f"tohum {tohum} katmanin tohumu {k_tohum} ile celisiyor")
    tohum = int(tohum if tohum is not None else (k_tohum if k_tohum is not None else LOJ_TOHUM))
    if tuple(tablolar) != TABLOLAR:
        raise ValueError(f"tablolar TABLOLAR sirasinda ve eksiksiz olmali: {list(tablolar)}")
    for ad, df in tablolar.items():
        if tuple(df.columns) != SUTUNLAR[ad]:
            raise ValueError(f"{ad}: sutunlar beyaz listeyle ayni degil: {list(df.columns)}")
    hedef = Path(hedef)
    (hedef / META_ADI).unlink(missing_ok=True)  # yarida kalan yazma eski meta'yla okunmasin
    (hedef / "parquet").mkdir(parents=True, exist_ok=True)
    (hedef / "csv").mkdir(parents=True, exist_ok=True)
    sure = {}
    t = time.perf_counter()
    tarihler = {}
    for ad, df in tablolar.items():
        df.to_parquet(hedef / "parquet" / f"{ad}.parquet", index=False, engine="pyarrow",
                      compression=PARQUET_SIKISTIRMA)
        tarihler[ad] = _tarih_sutunlari(df)
    sure["parquet"] = time.perf_counter() - t

    t = time.perf_counter()
    db = hedef / DUCKDB_ADI
    db.unlink(missing_ok=True)
    con = duckdb.connect(str(db))
    try:
        for ad in tablolar:
            yol = _sql_metin(hedef / "parquet" / f"{ad}.parquet")
            degis = ", ".join(f"CAST({c} AS DATE) AS {c}" for c in tarihler[ad])
            secim = f"* REPLACE ({degis})" if degis else "*"
            con.execute(f"CREATE TABLE {ad} AS SELECT {secim} FROM read_parquet({yol})")
        sure["duckdb"] = time.perf_counter() - t
        t = time.perf_counter()
        for ad in tablolar:
            yol = hedef / "csv" / f"{ad}.csv"
            if ad in YALNIZ_PARQUET:
                yol.unlink(missing_ok=True)  # eski bir kosudan kalmasin
                continue
            con.execute(f"COPY {ad} TO {_sql_metin(yol)} (HEADER, DELIMITER ',')")
        sure["csv"] = time.perf_counter() - t
    finally:
        con.close()
    (hedef / META_ADI).write_text(
        json.dumps(meta(tohum, getattr(tablolar, "olcek", None)), ensure_ascii=False, indent=2)
        + "\n", encoding="utf-8")
    return sure


def _boyut_mb(yol: Path) -> float:
    return yol.stat().st_size / 2**20 if yol.exists() else float("nan")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m perakende_veri.lojistik.uret",
                                 description="Lojistik katmanini kurar ve yazar.")
    ap.add_argument("--kucuk", action="store_true", help="KUCUK olcek (Istanbul, Ankara, Erzurum)")
    ap.add_argument("--tohum", type=int, default=LOJ_TOHUM, help=f"varsayilan {LOJ_TOHUM}")
    ap.add_argument("--hedef", type=Path, default=None,
                    help=f"cikti dizini (varsayilan {CIKTI_DIZINI}; --kucuk ile {KUCUK_DIZINI})")
    a = ap.parse_args(argv)
    hedef = a.hedef if a.hedef is not None else (KUCUK_DIZINI if a.kucuk else CIKTI_DIZINI)
    neden = yasak_hedef(hedef)
    if neden:
        raise SystemExit(f"hedef reddedildi ({neden}): {hedef}")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    from .tablolar import katmani_kur

    t0 = time.perf_counter()
    tablolar = katmani_kur("kucuk" if a.kucuk else "tam", tohum=a.tohum)
    t1 = time.perf_counter()
    yazma = yaz(tablolar, hedef)
    t2 = time.perf_counter()

    print(f"{'tablo':26s} {'satir':>12s} {'parquet MB':>11s} {'csv MB':>9s}")
    for ad in TABLOLAR:
        pq = _boyut_mb(hedef / "parquet" / f"{ad}.parquet")
        cs = _boyut_mb(hedef / "csv" / f"{ad}.csv")
        print(f"{ad:26s} {len(tablolar[ad]):>12,} {pq:>11.1f} {cs:>9.1f}")
    print(f"duckdb {_boyut_mb(hedef / DUCKDB_ADI):.1f} MB")
    print(f"kurulum {t1 - t0:.1f} sn")
    for ad, v in yazma.items():
        print(f"  yazma {ad:10s} {v:7.1f} sn")
    print(f"toplam {t2 - t0:.1f} sn = {(t2 - t0) / 60:.1f} dk")
    print(f"Cikti: {hedef}")


if __name__ == "__main__":
    main()

"""Katman yayimlanan hicbir seye dokunmaz (spec: salt okunur girdi)."""

import shutil
import subprocess
from pathlib import Path

import pytest

import perakende_veri
from perakende_veri.lojistik.girdi import girdi_oku, yayimlanan_parmak_izi
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI, DUCKDB_ADI, YAYIMLANAN_DOSYALAR

DEPO_KOKU = Path(perakende_veri.__file__).resolve().parents[3]


def _git(*arg: str) -> str:
    if shutil.which("git") is None:
        pytest.skip("git yok")
    s = subprocess.run(["git", *arg], cwd=DEPO_KOKU, capture_output=True, text=True, encoding="utf-8")
    if s.returncode != 0:
        pytest.skip(f"git calismadi: {s.stderr.strip()}")
    return s.stdout.strip()


def test_kod_v4_disinda():
    import perakende_veri.lojistik as l

    yol = Path(l.__file__).resolve()
    assert "v4" not in yol.relative_to(Path(perakende_veri.__file__).resolve().parent).parts


def test_v4_koduna_dokunulmadi():
    taban = _git("merge-base", "HEAD", "main")
    assert _git("diff", "--name-only", taban, "--", "veri/src/perakende_veri/v4") == ""
    assert _git("status", "--porcelain", "--", "veri/src/perakende_veri/v4") == ""


def test_cikti_dizini_ayri():
    assert CIKTI_DIZINI.name == "v4_lojistik"
    assert DUCKDB_ADI == "lumoda-v4-lojistik.duckdb"
    for p in YAYIMLANAN_DOSYALAR:
        assert CIKTI_DIZINI not in p.parents


@pytest.mark.veri
def test_okumak_yayimlanani_degistirmez():
    once = yayimlanan_parmak_izi()
    girdi_oku("kucuk")
    assert yayimlanan_parmak_izi() == once

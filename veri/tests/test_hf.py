"""Hugging Face paketi: veri kartı ve depo düzeni."""

import re

import pytest

from perakende_veri.hf import hazirla as h
from perakende_veri.kaggle.sutunlar import TABLOLAR

SAHTE = {
    "satis": ("retail", "Sales.", {"tarih": "Date.", "adet": "Units | signed."}),
    "musteri": ("crm", "Customers.", {"musteri_id": "Customer id."}),
}
ACIKLAMA = "Intro [site](https://perakendeanalitigi.com/?k=kaggle). " + h._KAGGLE_CUMLESI


def test_tanitim_kaggle_izini_tasimaz():
    metin = h.tanitim(ACIKLAMA)
    assert "?k=kaggle" not in metin
    assert "?k=huggingface" in metin
    assert h._HF_CUMLESI in metin


def test_tanitim_kaggle_cumlesi_degisince_durur():
    with pytest.raises(ValueError, match="Kaggle cümlesi"):
        h.tanitim("bambaşka bir metin")


def test_kart_yaml_yapilandirma_ve_sutun_tablolarini_kurar():
    kart = h.kart("lumtify/lumoda", {"musteri": 5, "satis": 2_000_000}, ACIKLAMA, SAHTE)
    ust = kart.split("---")[1]
    assert "license: cc-by-4.0" in ust
    assert "- 1M<n<10M" in ust
    # Perakende önce, her tablo kendi klasöründe ayrı yapılandırma; görüntüleyici satis ile açılır.
    assert "config_name: satis\n  data_files: retail/satis.parquet\n  default: true" in ust
    assert re.findall(r"config_name: (\w+)\n  data_files: (\S+)", ust) == [
        ("satis", "retail/satis.parquet"),
        ("musteri", "crm/musteri.parquet"),
    ]
    assert "#### `satis` (2,000,000 rows)" in kart
    assert "| `adet` | Units / signed. |" in kart  # tablo ayıracı kaçırılır
    assert 'hf://datasets/lumtify/lumoda' in kart


def test_boyut_sinifi():
    assert h._boyut_sinifi(999) == "n<1K"
    assert h._boyut_sinifi(112_000_000) == "100M<n<1B"


def test_gercek_aciklama_uyarlanabilir():
    h.tanitim(h.ACIKLAMA.read_text(encoding="utf-8"))


@pytest.mark.veri
def test_yayimlanan_veriyle_depo_yazilir(tmp_path):
    assert h.hazirla(tmp_path, "lumtify/lumoda-synthetic-fashion-retail") == []
    assert len(list((tmp_path / "retail").glob("*.parquet"))) == 18
    assert len(list((tmp_path / "crm").glob("*.parquet"))) == 6
    kart = (tmp_path / "README.md").read_text(encoding="utf-8")
    for ad, (_, _, sutunlar) in TABLOLAR.items():
        assert f"config_name: {ad}" in kart
        for sutun in sutunlar:
            assert f"| `{sutun}` |" in kart, f"{ad}.{sutun}"

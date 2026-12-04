"""Kaggle paketi: tür eşlemesi, açıklama denetimi ve tanım dosyaları."""

import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from perakende_veri.kaggle import hazirla as h
from perakende_veri.kaggle.sutunlar import TABLOLAR

SAHTE = {
    "satis": ("retail", "Sales.", {"tarih": "Date.", "adet": "Units."}),
    "musteri": ("crm", "Customers.", {"musteri_id": "Customer id."}),
}


def sema(**alanlar):
    return pa.schema(list(alanlar.items()))


def test_kaggle_turu_arrow_turlerini_esler():
    assert h.kaggle_turu("tarih", pa.timestamp("ns")) == "datetime"
    assert h.kaggle_turu("adet", pa.int32()) == "integer"
    assert h.kaggle_turu("tutar", pa.float64()) == "decimal"
    assert h.kaggle_turu("tatil_mi", pa.bool_()) == "boolean"
    assert h.kaggle_turu("ad", pa.string()) == "string"
    assert h.kaggle_turu("magaza_id", pa.dictionary(pa.int8(), pa.string())) == "string"
    assert h.kaggle_turu("enlem", pa.float64()) == "latitude"
    assert h.kaggle_turu("boylam", pa.float64()) == "longitude"


def test_dogrula_eksik_ve_fazla_aciklamayi_soyler():
    semalar = {
        "satis": sema(tarih=pa.timestamp("ns"), tutar=pa.float64()),
        "yeni": sema(x=pa.int32()),
    }
    hatalar = "\n".join(h.dogrula(semalar, SAHTE))
    assert "'musteri' açıklanmış ama dosyası yok" in hatalar
    assert "'yeni' tablosunun açıklaması yok" in hatalar
    assert "'satis.tutar' sütununun açıklaması yok" in hatalar
    assert "'satis.adet' açıklanmış ama tabloda yok" in hatalar


def test_dogrula_birebir_ortusmede_bos_doner():
    semalar = {
        "satis": sema(tarih=pa.timestamp("ns"), adet=pa.int32()),
        "musteri": sema(musteri_id=pa.string()),
    }
    assert h.dogrula(semalar, SAHTE) == []


def test_veri_tanimi_kaggle_alanlarini_ve_sirayi_kurar():
    semalar = {
        "musteri": sema(musteri_id=pa.string()),
        "satis": sema(tarih=pa.timestamp("ns"), adet=pa.int32()),
    }
    tanim = h.veri_tanimi("ornek", semalar, "Açıklama", SAHTE)
    assert tanim["id"] == "ornek/lumoda-synthetic-fashion-retail"
    assert tanim["licenses"] == [{"name": "CC-BY-4.0"}]
    # Usability puanının üç alanı: etiket, kaynak, güncelleme sıklığı.
    assert tanim["keywords"] and all(isinstance(k, str) for k in tanim["keywords"])
    assert "github.com/lumtify-ai/perakendeanalitigi" in tanim["userSpecifiedSources"]
    assert tanim["expectedUpdateFrequency"] == "never"
    assert 6 <= len(tanim["title"]) <= 50
    assert 20 <= len(tanim["subtitle"]) <= 80
    # Perakende katmanı önce gelir.
    assert [r["path"] for r in tanim["resources"]] == ["satis.parquet", "musteri.parquet"]
    alanlar = tanim["resources"][0]["schema"]["fields"]
    assert alanlar == [
        {"name": "tarih", "description": "Date.", "type": "datetime"},
        {"name": "adet", "description": "Units.", "type": "integer"},
    ]
    assert tanim["resources"][0]["description"].startswith("[retail] ")


def test_defter_tanimi_veri_setine_bagli_ve_gizli_baslar():
    tanim = h.defter_tanimi("ornek")
    assert tanim["dataset_sources"] == ["ornek/lumoda-synthetic-fashion-retail"]
    assert tanim["code_file"] == h.DEFTER_DOSYASI
    assert tanim["is_private"] is True


def test_iki_kaynakta_ayni_tablo_adi_hata_verir(tmp_path):
    for klasor in ("a", "b"):
        (tmp_path / klasor).mkdir()
        pq.write_table(pa.table({"x": [1]}), tmp_path / klasor / "satis.parquet")
    with pytest.raises(ValueError, match="iki kaynakta"):
        h.tablolari_bul([tmp_path / "a", tmp_path / "b"])


def test_aciklamalar_bos_degil_ve_katman_gecerli():
    for ad, (katman, aciklama, sutunlar) in TABLOLAR.items():
        assert katman in {"retail", "crm"}, ad
        assert aciklama.strip(), ad
        for sutun, metin in sutunlar.items():
            assert metin.strip(), f"{ad}.{sutun}"


@pytest.mark.veri
def test_yayimlanan_veri_tam_aciklanmis_ve_paket_yazilir(tmp_path):
    hatalar = h.hazirla(tmp_path, "ornek")
    assert hatalar == []
    dosyalar = sorted(p.name for p in (tmp_path / "veri").glob("*.parquet"))
    assert len(dosyalar) == len(TABLOLAR) == 24
    tanim = json.loads((tmp_path / "veri" / "dataset-metadata.json").read_text(encoding="utf-8"))
    assert len(tanim["resources"]) == 24
    assert (tmp_path / "defter" / h.DEFTER_DOSYASI).exists()
    assert json.loads((tmp_path / "defter" / "kernel-metadata.json").read_text(encoding="utf-8"))["id"] == (
        "ornek/lumoda-starter-censored-demand"
    )

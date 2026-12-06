"""`allocation.tasinabilir`: mevcut koşuların makineden bağımsız kimliği."""

import json

import pytest

from allocation import motor, oyun, tasinabilir


def _meta(mtime: int) -> dict:
    icerik = motor.anahtar_icerigi(ad="lumoda", parametreler={}, talep_tohumu=None, operasyon_tohumu=7,
                                   olcek="tam", gun_sayisi=None, turler={}, politikalar={})
    icerik["veri"] = ["perakende.duckdb", 219164672, mtime]
    return {**icerik, "anahtar": motor._ozet(icerik), "motor_sn": 1.0}


def _yaz(kok, meta):
    d = kok / f"{meta['ad']}_{meta['anahtar'][:20]}"
    d.mkdir(parents=True)
    (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")


def test_kimlik_mtime_disinda_ayni(tmp_path):
    a, b = _meta(1), _meta(2)
    assert a["anahtar"] != b["anahtar"]                       # anahtar mtime'a bağlı
    assert tasinabilir.kimlik(a) == tasinabilir.kimlik(b)     # kimlik değil
    c = _meta(1)
    c["kod"] = "baska"
    assert tasinabilir.kimlik(c) != tasinabilir.kimlik(a)     # kod değişirse kimlik de değişir
    d = _meta(1)
    d["veri"] = ["perakende.duckdb", 1, 1]
    assert tasinabilir.kimlik(d) != tasinabilir.kimlik(a)     # dosyanın boyutu kimlikte


def test_meta_anahtari_vermezse_reddedilir(tmp_path):
    m = _meta(1)
    _yaz(tmp_path, m)
    assert tasinabilir.kosu_metasi("lumoda", m["anahtar"], tmp_path)["anahtar"] == m["anahtar"]
    bozuk = {**_meta(3), "operasyon_tohumu": 8}               # alanlar anahtarı vermiyor
    _yaz(tmp_path, bozuk)
    with pytest.raises(ValueError):
        tasinabilir.kosu_metasi("lumoda", bozuk["anahtar"], tmp_path)
    assert not tasinabilir.mevcut_mu("lumoda", bozuk["anahtar"], tmp_path)
    assert not tasinabilir.mevcut_mu("lumoda", "0" * 64, tmp_path)      # dizin yok


def test_mevcut_kimlikler_ayni_kosular():
    assert set(tasinabilir.MEVCUT_KIMLIKLER) == set(oyun.MEVCUT_ANAHTARLAR)
    assert all(len(v) == 64 for v in tasinabilir.MEVCUT_KIMLIKLER.values())

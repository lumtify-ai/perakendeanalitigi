"""Kayıt tablosu kapısı (`kayit.py`).

Oyuncak testler markdown'ın öğrenme oyuncağını (`markdown/tests/test_ogrenme.py`: altı mağaza + outlet +
ONL, beş Collection sezonu; SS25 SS23 ve SS24'ten öğrenir) kullanır; `veri` testi yol 0'ın gerçek
v4 verisini okur (dakikalar sürer; yol 1–4 Lumoda koşuları sonraki görevde üretilir, burada sınanmaz).
"""

import dataclasses
import importlib.util
import json
import pickle
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from markdown import ogrenme, oyun

from yasam_egrisi import kayit as kayit_modulu
from yasam_egrisi.kayit import kayit_al, kayit_uret
from yasam_egrisi.tipler import Kayit


def _oyuncak_modulu():
    """markdown'ın öğrenme oyuncağı (test dosyası olduğu gibi yüklenir; markdown'a dokunulmaz)."""
    yol = Path(oyun.__file__).resolve().parents[1] / "tests" / "test_ogrenme.py"
    if not yol.is_file():
        pytest.skip(f"markdown öğrenme oyuncağı yok: {yol}")
    spec = importlib.util.spec_from_file_location("markdown_test_ogrenme_oyuncagi", yol)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


@pytest.fixture(scope="module")
def oyuncak():
    return _oyuncak_modulu()


@pytest.fixture(scope="module")
def tablolar(oyuncak):
    return oyuncak.oyuncak()


def _stoksuz(t: dict, oyuncak) -> dict:
    """SS24-a option'ının S1 mağazasında lansmandan 4 hafta sonra raf boşalır (stok 0, satış yok)."""
    t = {ad: d.copy() for ad, d in t.items()}
    baslangic = oyuncak._lansman("SS24", 1) + pd.Timedelta(days=28)
    secim = lambda d: (d["magaza_id"] == "S1") & d["urun_id"].str.startswith("SS24-a-")
    s, k = t["satis"], t["stok"]
    t["satis"] = s[~(secim(s) & (s["tarih"] >= baslangic))].reset_index(drop=True)
    k.loc[secim(k) & (k["tarih"] >= baslangic), "adet"] = 0
    t["stok"] = k
    return t


@pytest.fixture
def con(tablolar, oyuncak):
    c = oyuncak.baglan(tablolar)
    yield c
    c.close()


@pytest.fixture
def stoksuz_con(tablolar, oyuncak):
    c = oyuncak.baglan(_stoksuz(tablolar, oyuncak))
    yield c
    c.close()


def test_baska_sezon_reddedilir():
    with pytest.raises(ValueError, match="AW25"):
        kayit_al(0, "AW25")


def test_tek_gecis_ayni_gunluk(con, tmp_path, monkeypatch):
    """Günlük tablo ve çarpanlar bir kez kurulur; `Kayit` ve `Ogrenilen` aynı sezonları ve bitişi taşır."""
    cagri = []
    gercek = ogrenme.hazirlik.gunluk_yaz
    monkeypatch.setattr(ogrenme.hazirlik, "gunluk_yaz",
                        lambda *a, **k: cagri.append(1) or gercek(*a, **k))
    k = kayit_uret(con, 0, "SS25", tmp_path, "oyuncak")
    assert len(cagri) == 1
    assert k.sezonlar == k.ogrenilen.sezonlar == ("SS23", "SS24")
    assert k.bitis == k.ogrenilen.bitis == date(2025, 5, 5)
    assert (k.yol, k.sezon) == (0, "SS25")
    urun = con.execute("select urun_id::varchar as u, sezon_kodu::varchar as s from urun").df()
    sezon_of = dict(zip(urun["u"], urun["s"]))
    assert set(k.kayit["urun_id"].map(sezon_of)) == {"SS23", "SS24"}
    assert set(k.ham["urun_id"].map(sezon_of)) == {"SS23", "SS24"}
    dizinler = [p for p in tmp_path.iterdir() if p.name.endswith("_SS25")]
    assert dizinler == [kayit_modulu._anahtar_dizini(tmp_path, "SS25", k.bitis, "oyuncak")]


def test_ham_tablo_stok_ayirmaz(stoksuz_con, tmp_path):
    k = kayit_uret(stoksuz_con, 0, "SS25", tmp_path, "oyuncak")
    a = k.kayit.set_index(["magaza_id", "urun_id", "hafta"]).sort_index()
    h = k.ham.set_index(["magaza_id", "urun_id", "hafta"]).sort_index()
    s1 = [("S1", f"SS24-a-{b}") for b in "SML"]
    for m, u in s1:
        kay, ham = a.loc[(m, u)], h.loc[(m, u)]
        assert kay.index.max() == 3                       # 4. haftadan sonra stoklu gün yok
        assert ham.index.max() > 3 and (ham.loc[4:, "N"] == 7).all()   # stoksuz günler ham'da sayılır
        assert (ham.loc[4:, "A"] == 0).all()
        assert (kay["N"] <= 7).all() and (ham.loc[:3, "N"] == kay["N"]).all()
    # öteki hücrelerde stok hiç bitmez: iki tablo aynı gün sayısını taşır
    digerleri = a.index.droplevel("hafta").difference(pd.MultiIndex.from_tuples(s1))
    diger = [i for i in a.index if i[:2] in set(digerleri)]
    assert (a.loc[diger, "N"] == h.loc[diger, "N"]).all()
    # ham tablo karakter bölmez: satış adedi olduğu gibi (tam sayı)
    assert np.allclose(h["A"], np.round(h["A"]))


def test_kayit_magaza_urun_sutunlari(con, tmp_path):
    k = kayit_uret(con, 0, "SS25", tmp_path, "oyuncak")
    magazalar = sorted(con.execute("select magaza_id::varchar from magaza").df().iloc[:, 0])
    urunler = sorted(con.execute("select urun_id::varchar from urun where line::varchar = 'Collection' "
                                 "and sezon_kodu::varchar in ('SS23', 'SS24')").df().iloc[:, 0])
    for t in (k.kayit, k.ham):
        assert {"magaza_id", "urun_id", "hucre"} <= set(t.columns)
        beklenen = (t["magaza_id"].map({m: i for i, m in enumerate(magazalar)}) * len(urunler)
                    + t["urun_id"].map({u: i for i, u in enumerate(urunler)}))
        assert (beklenen == t["hucre"]).all()
    assert "OUT1" not in set(k.kayit["magaza_id"])         # outlet kayda girmez


def test_kayit_alanlari_yayimlanan():
    """Eğri kollarına yalnız yayımlanan alanlar geçer; gizli gerçeğe ait nesne eklenirse bu düşer."""
    assert {f.name for f in dataclasses.fields(Kayit)} == {
        "yol", "sezon", "bitis", "sezonlar", "ogrenilen", "kayit", "ham"}
    assert Kayit.__dataclass_params__.frozen


def test_onbellek_okunamazsa_yeniden_ogrenir(con, tmp_path):
    ilk = kayit_uret(con, 0, "SS25", tmp_path, "oyuncak")
    dizin = kayit_modulu._anahtar_dizini(tmp_path, "SS25", ilk.bitis, "oyuncak")

    def ayni(k):
        assert k.ogrenilen.kimlik() == ilk.ogrenilen.kimlik()
        pd.testing.assert_frame_equal(k.kayit, ilk.kayit)
        pd.testing.assert_frame_equal(k.ham, ilk.ham)

    # anahtar tutmuyor
    (dizin / "kimlik.json").write_text(json.dumps({"kaynak": "baska"}), encoding="utf-8")
    ayni(kayit_uret(con, 0, "SS25", tmp_path, "oyuncak"))
    assert json.loads((dizin / "kimlik.json").read_text(encoding="utf-8"))["kaynak"] == "oyuncak"
    # çarpan dosyası bozuk
    (dizin / "carpanlar.pkl").write_bytes(b"bozuk")
    ayni(kayit_uret(con, 0, "SS25", tmp_path, "oyuncak"))
    with open(dizin / "carpanlar.pkl", "rb") as f:
        pickle.load(f)                                      # yeniden yazıldı, okunur
    # günlük tablo bozuk
    (dizin / "gunluk.parquet").write_bytes(b"bozuk")
    ayni(kayit_uret(con, 0, "SS25", tmp_path, "oyuncak"))


def test_ikinci_cagri_gunluk_kurmaz(con, tmp_path, monkeypatch):
    ilk = kayit_uret(con, 0, "SS25", tmp_path, "oyuncak")

    def yasak(*a, **k):
        raise AssertionError("önbellek varken günlük tablo yeniden kurulmamalı")

    monkeypatch.setattr(ogrenme.hazirlik, "gunluk_yaz", yasak)
    monkeypatch.setattr(ogrenme.hazirlik, "carpanlar_yaz", yasak)
    ikinci = kayit_uret(con, 0, "SS25", tmp_path, "oyuncak")
    assert ikinci.ogrenilen.kimlik() == ilk.ogrenilen.kimlik()


@pytest.fixture(scope="module")
def aw24_yol0():
    """Gerçek v4 verisinde yol 0, AW24 (dakikalar sürer; bu vakanın kendi `cikti/ogrenme` önbelleği)."""
    return kayit_al(0, "AW24")


@pytest.mark.veri
@pytest.mark.yavas
def test_kayit_sayilari_aw24(aw24_yol0):
    """Keşifte ölçülen sayılar (yol 0, AW24; AW23'ten öğrenir, ~5 dk)."""
    k = aw24_yol0
    assert k.sezonlar == ("AW23",) and k.bitis == date(2024, 11, 11)
    assert k.ogrenilen.sezonlar == k.sezonlar and k.ogrenilen.bitis == k.bitis
    assert (k.kayit["hucre"].nunique(), k.kayit["hafta"].nunique(), len(k.kayit)) == (24680, 27, 358957)
    assert (k.ham["hucre"].nunique(), k.ham["hafta"].nunique(), len(k.ham)) == (24777, 27, 522845)
    assert set(k.kayit["hucre"]) <= set(k.ham["hucre"])     # hiç stoklu günü olmayan hücre yalnız ham'da
    assert k.ham["N"].sum() > k.kayit["N"].sum()            # ham, stoksuz günleri de sayar


@pytest.mark.veri
@pytest.mark.yavas
def test_kayit_magaza_urun_gercek_veride(aw24_yol0):
    """`hucre` açılımı gerçek veride de tutar: aynı hücre hep aynı (mağaza, ürün) çifti."""
    for t in (aw24_yol0.kayit, aw24_yol0.ham):
        assert t.groupby("hucre")[["magaza_id", "urun_id"]].nunique().max().max() == 1
        assert t["magaza_id"].notna().all() and t["urun_id"].notna().all()

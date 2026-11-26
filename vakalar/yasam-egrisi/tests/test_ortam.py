"""Ortam kurulumu ve markdown önbelleğinin devri."""

import logging

import pytest
from markdown import oyun, simulasyon

from yasam_egrisi import olcutler, ortam, sabitler


def test_ortam_kendi_onbellegi():
    o = ortam.kur()
    assert not o.onbellek.resolve().is_relative_to(simulasyon.KOSU_DIZINI.resolve())
    assert o.onbellek == ortam.CIKTI / "kosular" and o.cikti == ortam.CIKTI
    assert o.ogrenme == ortam.CIKTI / "ogrenme"


def test_markdown_onbellegine_yazilmaz():
    kaynak = (ortam.markdown_ciktisi() / "kosular").resolve()
    o = ortam.kur()
    for yol in (o.onbellek, o.ogrenme, o.cikti):
        yol = yol.resolve()
        assert not yol.is_relative_to(kaynak) and not kaynak.is_relative_to(yol)


def test_kur_parametreleri():
    o = ortam.kur("kucuk", 30)
    assert (o.olcek, o.gun_sayisi) == ("kucuk", 30)


def test_sabitler():
    """Sabitlerin **tam** değerleri (plan Görev 1 arayüzü, spec §8 R5): iç tutarlılık yetmez, değerin
    kendisi pinlenir — bir sabit sessizce kayarsa bütün ızgara başka bir şey ölçer."""
    assert sabitler.TEST_SEZONLARI == ("AW24", "SS25")
    assert sabitler.KOLLAR == ("E0", "E1", "E2a", "E2b", "E3")
    assert sabitler.PARA_KOLLARI == ("E1", "E2a", "E2b", "E3")          # R5: iki E2 birlikte
    assert (sabitler.TUKETICI, sabitler.KONTROL) == ("opt", "kural")
    assert sabitler.YOLLAR == (0, 1, 2, 3, 4)
    assert (sabitler.MARUZIYET_DILIM, sabitler.MARUZIYET_ESIGI) == (4, 200)
    # Para kolları doğruluk kollarının alt kümesi (aynı eğriler ölçülür ve koşulur), E0 dışarıda
    assert set(sabitler.PARA_KOLLARI) < set(sabitler.KOLLAR) and "E0" not in sabitler.PARA_KOLLARI


def test_para_kollari_tek_kaynak():
    """`olcutler.KOLLAR` ayrı bir liste değil, `sabitler.PARA_KOLLARI`nın kendisidir: iki yerde
    yazılsaydı biri değişip öteki kalır ve `bedel` koşulmayan bir kolu isterdi."""
    assert olcutler.KOLLAR is sabitler.PARA_KOLLARI


def test_devralinacak_yok_rapor_edilir(tmp_path, monkeypatch, caplog):
    """Kaynak dizin yoksa hata yok: her yol False ve uyarı günlükte."""
    monkeypatch.setattr(ortam, "CIKTI", tmp_path / "cikti")
    monkeypatch.setattr(ortam, "markdown_ciktisi", lambda: tmp_path / "yok")
    with caplog.at_level(logging.WARNING, logger=ortam.GUNLUK.name):
        sonuc = ortam.onbellek_devral()
    assert sonuc == {yol: False for yol in sabitler.YOLLAR}
    assert any("devralınacak önbellek yok" in m for m in caplog.messages)
    assert not (tmp_path / "cikti").exists()    # hiçbir şey yazılmadı


def test_devir_yalniz_yol_lumoda_kopyalar(tmp_path, monkeypatch):
    """Yalnız istenen yolların Lumoda dizinleri, öğrenme ve kalibrasyon kopyalanır; kol koşuları değil."""
    kaynak = tmp_path / "md"
    for ad in ("lumoda_aaa", "y1_lumoda_bbb", "y2_lumoda_ccc", "y1_opt_AW24_ddd"):
        (kaynak / "kosular" / ad).mkdir(parents=True)
        (kaynak / "kosular" / ad / "meta.json").write_text("{}", encoding="utf-8")
    (kaynak / "ogrenme").mkdir()
    (kaynak / "ogrenme" / "x.json").write_text("{}", encoding="utf-8")
    (kaynak / "kalibrasyon.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ortam, "CIKTI", tmp_path / "cikti")
    monkeypatch.setattr(ortam, "markdown_ciktisi", lambda: kaynak)
    sorulan = []

    class SahteYol:     # anahtar hesabı v4 dünyasını kurar (veri); burada yalnız hangi yolların sorulduğu önemli
        def __init__(self, yol, o):
            self.yol = yol

        def onbellekte(self, k, kal):
            sorulan.append((self.yol, k.kol))
            return self.yol == 1

    monkeypatch.setattr(ortam.oyun, "Yol", SahteYol)
    sonuc = ortam.onbellek_devral(yollar=(0, 1))
    assert sonuc == {0: False, 1: True}
    assert sorulan == [(0, oyun.LUMODA), (1, oyun.LUMODA)]
    kosular = sorted(p.name for p in (tmp_path / "cikti" / "kosular").iterdir())
    assert kosular == ["lumoda_aaa", "y1_lumoda_bbb"]
    assert (tmp_path / "cikti" / "ogrenme" / "x.json").exists()
    assert (tmp_path / "cikti" / "kalibrasyon.json").exists()


def test_ikinci_devir_hedefi_ezmez(tmp_path, monkeypatch):
    """Devir iki kez koşar; arada hedefte değiştirilen dosyalar (kalibrasyon, öğrenme, koşu) korunur."""
    kaynak = tmp_path / "md"
    (kaynak / "kosular" / "lumoda_aaa").mkdir(parents=True)
    (kaynak / "kosular" / "lumoda_aaa" / "meta.json").write_text("kaynak", encoding="utf-8")
    (kaynak / "ogrenme").mkdir()
    (kaynak / "ogrenme" / "x.json").write_text("kaynak", encoding="utf-8")
    (kaynak / "kalibrasyon.json").write_text("kaynak", encoding="utf-8")
    monkeypatch.setattr(ortam, "CIKTI", tmp_path / "cikti")
    monkeypatch.setattr(ortam, "markdown_ciktisi", lambda: kaynak)

    class SahteYol:
        def __init__(self, yol, o):
            pass

        def onbellekte(self, k, kal):
            return True

    monkeypatch.setattr(ortam.oyun, "Yol", SahteYol)
    ortam.onbellek_devral(yollar=(0,))
    hedef = tmp_path / "cikti"
    dosyalar = (hedef / "kosular" / "lumoda_aaa" / "meta.json", hedef / "ogrenme" / "x.json",
                hedef / "kalibrasyon.json")
    assert [d.read_text(encoding="utf-8") for d in dosyalar] == ["kaynak"] * 3
    for d in dosyalar:
        d.write_text("kendi", encoding="utf-8")
    (kaynak / "ogrenme" / "yeni.json").write_text("kaynak", encoding="utf-8")
    ortam.onbellek_devral(yollar=(0,))
    assert [d.read_text(encoding="utf-8") for d in dosyalar] == ["kendi"] * 3
    assert (hedef / "ogrenme" / "yeni.json").exists()     # olmayan eklenir


@pytest.mark.veri
def test_kopyalanan_lumoda_onbellekte(markdown_onbellegi):
    sonuc = ortam.onbellek_devral()
    assert sonuc == {yol: True for yol in sabitler.YOLLAR}


@pytest.mark.veri
def test_kalibrasyon_kopyalandi(markdown_onbellegi):
    ortam.onbellek_devral()
    kendi = oyun.kalibrasyon_oku(ortam.kur())
    markdown = oyun.kalibrasyon_oku(oyun.Ortam(cikti=markdown_onbellegi))
    assert kendi["kural"] == markdown["kural"]

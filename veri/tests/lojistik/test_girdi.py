import duckdb
import pytest

from perakende_veri.lojistik.girdi import girdi_oku
from perakende_veri.lojistik.rastgele import gizli_uretici, lojistik_uretici
from perakende_veri.lojistik.sabitler import GIRDI_V4, PENCERE

pytestmark = pytest.mark.veri


def test_kucuk_sehirler(girdi_kucuk):
    g = girdi_kucuk
    fiz = g.magaza[g.magaza.magaza_id != "ONL"]
    assert set(fiz.sehir) == {"İstanbul", "Ankara", "Erzurum"}
    assert len(fiz) == 18 + 7 + 3


def test_pencere_ve_kanallar(girdi_kucuk):
    g = girdi_kucuk
    for df in (g.sevkiyat, g.online_satis, g.online_iade):
        assert df.tarih.min() >= PENCERE[0] and df.tarih.max() <= PENCERE[1]
    assert (g.online_iade.adet > 0).all() and (g.online_satis.adet > 0).all()
    assert (g.online_satis.saat_dk.between(0, 1439)).all()


def test_kucuk_sevkiyat_suzgeci(girdi_kucuk):
    g = girdi_kucuk
    izinli = set(g.magaza.magaza_id) | {"DEPO", "ONL"}
    assert set(g.sevkiyat.kaynak) <= izinli and set(g.sevkiyat.hedef) <= izinli
    assert g.sevkiyat.kaynak.map(type).eq(str).all()
    assert g.satis_ciro > 0


def test_tam_sevkiyat_toplami(girdi_tam):
    g = girdi_tam
    con = duckdb.connect(str(GIRDI_V4), read_only=True)
    beklenen = con.execute(
        "SELECT sum(adet) FROM sevkiyat WHERE kaynak::VARCHAR = 'DEPO' "
        "AND tarih BETWEEN '2023-01-02' AND '2025-12-29'"
    ).fetchone()[0]
    con.close()
    assert g.sevkiyat.loc[g.sevkiyat.kaynak == "DEPO", "adet"].sum() == beklenen
    assert len(g.sevkiyat) == 3_735_796


def test_uretici_bagimsiz():
    a = lojistik_uretici("fizik", 5).random(3)
    b = lojistik_uretici("fizik", 5).random(3)
    assert (a == b).all()
    assert not (gizli_uretici("trafik", 0, 5).random(3) == gizli_uretici("trafik", 1, 5).random(3)).all()

"""Elle hesaplanmış üç müşterilik fiş kaydı: ilk sepet, n. gün, kalan değer, sızıntı."""

import duckdb
import pandas as pd
import pytest

from ltv import veri


def kaynak(ek=()):
    con = duckdb.connect()
    fis = [("F01", "2024-07-01", "K1", "magaza", "satis"), ("F02", "2024-07-01", "K1", "online", "satis"), ("F03", "2024-07-11", "K1", "magaza", "iade"),
           ("F04", "2024-08-10", "K1", "magaza", "satis"), ("F05", "2024-07-09", "K2", "online", "satis"), ("F06", "2024-07-02", "K3", "magaza", "satis"), *[e[0] for e in ek]]
    satir = [("F01", "P1", 1, 500, 0), ("F01", "G1", 2, 200, 100), ("F02", "O1", 1, 300, 0), ("F03", "P1", -1, -500, 0), ("F04", "O1", 2, 600, 0),
             ("F05", "G1", 1, 100, 50), ("F06", "O1", 1, 300, 0), *[e[1] for e in ek]]
    fis = pd.DataFrame(fis, columns=["fis_id", "tarih", "musteri_id", "kanal", "fis_tipi"]).assign(magaza_id="M1")
    satir = pd.DataFrame(satir, columns=["fis_id", "urun_id", "adet", "tutar", "indirim_tutari"])
    # K3 eski üye: kayıt tarihi ilk fişinden önce → yeni müşteri değil
    musteri = pd.DataFrame([("K1", "2024-07-01"), ("K2", "2024-07-09"), ("K3", "2019-01-01")], columns=["musteri_id", "kayit_tarihi"]).assign(yas_grubu="25-34", cinsiyet="Kadın")
    urun = pd.DataFrame([("P1", "premium", 200), ("O1", "orta", 120), ("G1", "giris", 40)], columns=["urun_id", "fiyat_segmenti", "alis_fiyati"]).assign(ust_kategori="Giyim", line="Basic")
    for ad, d in (("fis", fis), ("fis_satir", satir), ("musteri", musteri), ("urun", urun)):
        con.register(ad, d)
    veri.kur(con)
    return con


PENCERE = ("2024-07-01", "2024-07-31")


def test_ilk_sepet_ve_kalan():
    d = veri.tablo(kaynak(), PENCERE).set_index("mno")
    assert list(d.index) == [1, 2]
    k = d.loc[1]
    # iki fiş, tek ilk gün: 500 + 200 + 300; katkı 300 + 120 + 180
    assert (k.tutar, k.katki, k.parca, k.cesit, k.pahali, k.segment, k.online) == (1000, 600, 4, 3, 500, "premium", 1)
    assert k.indirim_payi == pytest.approx(100 / 1100) and k.indirimli
    # kalan: iade −300, ikinci alışveriş 600 − 240
    assert (k.kalan, k.kalan_ciro, k.kalan_ziyaret, k.gelmedi) == (60, 100, 1, 0)
    assert (d.loc[2].kalan, d.loc[2].gelmedi, d.loc[2].segment) == (0, 1, "giris")


def test_n_gun_ayrimi():
    k = veri.tablo(kaynak(), PENCERE, n=30).set_index("mno").loc[1]
    assert (k.ziyaret_n, k.satis_n, k.katki_n, k.son_n, k.kalan) == (0, 500, 300, 0, 360)
    k = veri.tablo(kaynak(), PENCERE, n=40).set_index("mno").loc[1]
    assert (k.ziyaret_n, k.satis_n, k.katki_n, k.son_n, k.kalan) == (1, 1100, 660, 40, 0)


def test_gelecek_ozelligi_degistirmez():
    ek = [(("F09", "2024-09-20", "K1", "magaza", "satis"), ("F09", "P1", 3, 1500, 0))]
    a, b = (veri.tablo(c, PENCERE, n=30) for c in (kaynak(), kaynak(ek)))
    pd.testing.assert_frame_equal(a[[*veri.SEPET, *veri.DAVRANIS]], b[[*veri.SEPET, *veri.DAVRANIS]])
    assert (a.kalan != b.kalan).any()


def test_ufuktan_sonrasi_sayilmaz():
    ek = [(("F09", "2025-07-01", "K1", "magaza", "satis"), ("F09", "P1", 1, 500, 0))]       # 365. gün
    assert veri.tablo(kaynak(ek), PENCERE).kalan.tolist() == veri.tablo(kaynak(), PENCERE).kalan.tolist()
    ek = [(("F09", "2025-06-30", "K1", "magaza", "satis"), ("F09", "P1", 1, 500, 0))]       # 364. gün
    assert veri.tablo(kaynak(ek), PENCERE).kalan.tolist() == [360, 0]

"""Müşteri tablosu: elle hesaplanmış örnek ve gelecekten sızıntı."""

import duckdb
import pandas as pd
import pytest

from musteri_terk import veri

FIS = [  # musteri, tarih, kanal, tip, tutar, adet
    ("K0000001", "2024-01-10", "magaza", "satis", 100, 1), ("K0000001", "2024-01-10", "online", "satis", 50, 1),
    ("K0000001", "2024-03-10", "magaza", "satis", 200, 2), ("K0000001", "2024-03-17", "magaza", "iade", -80, -1),
    ("K0000001", "2025-02-01", "magaza", "satis", 300, 1), ("K0000001", "2025-02-08", "magaza", "iade", -100, -1),
    ("K0000002", "2024-12-01", "online", "satis", 70, 1), ("K0000003", "2023-06-01", "magaza", "satis", 90, 1),
    (None, "2024-12-01", "magaza", "satis", 999, 1), ("K0000002", "2026-02-01", "online", "satis", 70, 1)]


def baglan(fis):
    con = duckdb.connect()
    f = pd.DataFrame(fis, columns=["musteri_id", "tarih", "kanal", "fis_tipi", "tutar", "adet"])
    m = pd.DataFrame({"musteri_id": ["K0000001", "K0000002", "K0000003"], "kayit_tarihi": ["2022-12-31", "2024-12-01", "2023-06-01"]})
    con.register("f_", f), con.register("m_", m)
    con.execute("CREATE TABLE fis AS SELECT * FROM f_; CREATE TABLE musteri AS SELECT * FROM m_")
    veri.kur(con)
    return con


def test_elle_ornek():
    d = veri.tablo(baglan(FIS), "2024-12-31", 365).set_index("no")
    assert list(d.index) == [1, 2]                      # 3 geçmişte gelmemiş, anonim fiş sayılmaz
    a = d.loc[1]
    assert (a.ziyaret, a.sessizlik, a.satis, a.iade, a.net, a.iade_sayisi) == (2, 296, 350, 80, 270, 1)
    assert (a.ilk_son, a.ilk, a.online, a.ziyaret90, a.kidem) == (60, 356, 0.5, 0, 731)
    assert (a.sonra_ziyaret, a.sonra_net, a.gelmedi) == (1, 200, 0)
    assert (d.loc[2].gelmedi, d.loc[2].sonra_net) == (1, 0)      # ufuk dışındaki geliş sayılmaz


def test_gelecek_ozellikleri_degistirmez():
    a = veri.tablo(baglan(FIS), "2024-12-31", 365)
    b = veri.tablo(baglan([*FIS, ("K0000002", "2025-01-01", "magaza", "satis", 1e6, 9), ("K0000002", "2025-01-05", "magaza", "iade", -5, -1)]),
                   "2024-12-31", 365)
    pd.testing.assert_frame_equal(a[["no", *veri.OZELLIK, "net"]], b[["no", *veri.OZELLIK, "net"]])
    assert list(a.gelmedi) == [0, 1] and list(b.gelmedi) == [0, 0]


def test_medyan_aralik():
    assert veri.medyan_aralik(baglan(FIS), "2024-12-31") == pytest.approx(60)

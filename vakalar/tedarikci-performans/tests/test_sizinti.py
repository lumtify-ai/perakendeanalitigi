"""Karne ve seçim gizli profili görmez; karardan sonraki kayıt değişince bilgi değişmez."""

import subprocess
import sys

import duckdb
import pandas as pd
import pytest


def test_secim_hakemi_gormez():
    kod = ("import sys, tedarikci_performans.veri, tedarikci_performans.karne, tedarikci_performans.secim;"
           "print([m for m in sys.modules if 'hakem' in m or m.startswith('perakende_veri')])")
    assert subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True, check=True).stdout.strip() == "[]"


@pytest.mark.veri
def test_karardan_sonrasi_bilgiyi_degistirmez():
    from tedarikci_performans import sabitler as sb
    from tedarikci_performans import secim, veri

    ana = veri.baglan()
    yol = ana.execute("SELECT path FROM duckdb_databases() WHERE path IS NOT NULL LIMIT 1").fetchone()[0]
    con = duckdb.connect()
    con.execute(f"ATTACH '{yol}' AS v (READ_ONLY)")
    for t in ("tedarikci", "urun", "sezon", "satis", "siparis", "kalite_kontrol"):
        con.execute(f"CREATE TABLE {t} AS SELECT * FROM v.{t}")
    a = secim.ogren(con)
    T = sb.KARAR_TARIHI
    con.execute(f"UPDATE satis SET adet = adet * 3, tutar = tutar * 2 WHERE tarih >= DATE '{T}'")
    con.execute(f"UPDATE kalite_kontrol SET hatali = hatali + 100 WHERE teslim_tarihi >= DATE '{T}'")
    con.execute(f"""UPDATE siparis SET gerceklesen_teslim = gerceklesen_teslim + INTERVAL 5 DAY, adet = adet * 2
                    WHERE siparis_tarihi >= DATE '{T}'""")
    con.execute(f"""UPDATE urun SET alis_fiyati = alis_fiyati * 2 WHERE option_id NOT IN
                    (SELECT option_id FROM v.siparis WHERE siparis_tarihi < DATE '{T}')""")
    b = secim.ogren(con)
    pd.testing.assert_frame_equal(a.karne, b.karne)
    pd.testing.assert_frame_equal(a.modeller, b.modeller)
    pd.testing.assert_frame_equal(a.hiz, b.hiz)
    assert a.gec == pytest.approx(b.gec, rel=1e-12) and (a.fiyat.endeks == b.fiyat.endeks).all()

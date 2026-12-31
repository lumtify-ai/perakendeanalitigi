"""Yayımlanan v4 tablolarından okuma. Bu modül ve onu kullanan karar modülleri gizli alan görmez."""

import os
from pathlib import Path

import duckdb
import pandas as pd

VARSAYILAN = Path(__file__).resolve().parents[3] / "veri" / "cikti" / "lumoda-v4.duckdb"
YIL = pd.DateOffset(years=1)


def baglan() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(os.environ.get("PERAKENDE_V4_DB", str(VARSAYILAN)), read_only=True)


def kampanyalar(con) -> pd.DataFrame:
    k = con.execute("SELECT kampanya_id::VARCHAR kampanya_id, tip, baslangic, bitis, kapsam_ust_kategori, kapsam_line, kapsam_bolge, oran "
                    "FROM kampanya ORDER BY baslangic, kampanya_id").df()
    for s in ("kapsam_ust_kategori", "kapsam_line", "kapsam_bolge"):
        k[s] = k[s].fillna("")
    return k


def magazalar(con) -> pd.DataFrame:
    return con.execute("SELECT magaza_id::VARCHAR magaza_id, bolge, tip, acilis_tarihi, kapanis_tarihi FROM magaza ORDER BY magaza_id").df()


def marj(con, son) -> pd.Series:
    """Üst kategori → alış ÷ liste fiyatı; `son`'a kadarki 365 günün satış adediyle ağırlıklı."""
    son = pd.Timestamp(son)
    d = con.execute(
        "SELECT u.ust_kategori k, SUM(s.adet * u.alis_fiyati) / SUM(s.adet * u.liste_fiyati) m FROM satis s JOIN urun u ON s.urun_id = u.urun_id "
        "WHERE s.adet > 0 AND s.tarih > ? AND s.tarih <= ? GROUP BY 1 ORDER BY 1", [son - pd.Timedelta(days=365), son]).df()
    return d.set_index("k")["m"]


def _line_kosulu(line: str) -> str:
    if not line:
        return ""
    return " AND u.line IN (" + ", ".join("'" + x.replace("'", "''") + "'" for x in line.split(",")) + ")"


def taban_liste_cirosu(con, bas, bit, line: str = "", pencere: int = 14) -> pd.DataFrame:
    """Mağaza × üst kategori: kampanya süresince beklenen kampanyasız, indirimsiz satış, liste fiyatıyla.

    Bir yıl önceki aynı takvim günlerine iki yandan `pencere` gün eklenir. O mağaza × kategoride kampanyalı satış olan günler atılır
    (geçen yıl aynı günlerde kampanya yapılmış mağaza sıfır görünmesin); kalan günlerin indirimsiz satışının günlük ortalaması
    kampanyanın gün sayısıyla çarpılır.
    """
    bas, bit = pd.Timestamp(bas), pd.Timestamp(bit)
    b0, b1 = bas - YIL - pd.Timedelta(days=pencere), bit - YIL + pd.Timedelta(days=pencere)
    gun, sure = (b1 - b0).days + 1, (bit - bas).days + 1
    return con.execute(
        "WITH g AS (SELECT s.magaza_id::VARCHAR magaza_id, u.ust_kategori, s.tarih, "
        "SUM(CASE WHEN s.kampanya_id IS NULL AND s.indirim_tutari = 0 THEN s.adet * u.liste_fiyati ELSE 0 END) temiz, "
        "MAX(CASE WHEN s.kampanya_id IS NOT NULL THEN 1 ELSE 0 END) kampanyali "
        "FROM satis s JOIN urun u ON s.urun_id = u.urun_id WHERE s.adet > 0 AND s.tarih >= ? AND s.tarih <= ?" + _line_kosulu(line) + " GROUP BY 1, 2, 3) "
        "SELECT magaza_id, ust_kategori, SUM(CASE WHEN kampanyali = 0 THEN temiz ELSE 0 END) / (? - SUM(kampanyali)) * ? liste_ciro "
        "FROM g GROUP BY 1, 2 HAVING SUM(kampanyali) < ? ORDER BY 1, 2", [b0, b1, gun, sure, gun]).df()


def cover(con, tarih) -> pd.Series:
    """Üst kategori → zincir stoğu kaç haftalık; `tarih`ten bir yıl önceki pazartesinin mağaza + depo stoğu ÷ ondan önceki 28 günün haftalık satışı."""
    t = pd.Timestamp(tarih) - YIL
    pzt = t - pd.Timedelta(days=t.dayofweek)
    stok = con.execute(
        "SELECT k, SUM(a) a FROM (SELECT u.ust_kategori k, SUM(s.adet) a FROM stok s JOIN urun u ON s.urun_id = u.urun_id WHERE s.tarih = ? GROUP BY 1 "
        "UNION ALL SELECT u.ust_kategori k, SUM(s.adet) a FROM depo_stok s JOIN urun u ON s.urun_id = u.urun_id WHERE s.tarih = ? GROUP BY 1) GROUP BY 1",
        [pzt, pzt]).df().set_index("k")["a"]
    satis = con.execute(
        "SELECT u.ust_kategori k, SUM(s.adet) / 4.0 a FROM satis s JOIN urun u ON s.urun_id = u.urun_id WHERE s.tarih >= ? AND s.tarih < ? GROUP BY 1",
        [pzt - pd.Timedelta(days=28), pzt]).df().set_index("k")["a"]
    return (stok / satis.reindex(stok.index).clip(lower=1.0)).sort_index().rename("hafta")

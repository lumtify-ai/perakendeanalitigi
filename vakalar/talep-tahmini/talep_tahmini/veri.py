"""Yayımlanan tablolardan okumalar. Her sorgu karar gününü `T` ile keser: `T` ve sonrası görünmez."""

import numpy as np
import pandas as pd
from perakende_analitik.kaynak import baglan, temiz_satis

__all__ = ["baglan", "pencere_hucreleri", "ilk_alim", "gunluk_satis", "kampanyalar", "magazalar", "option_bilgisi", "mfp"]

_OPT = """SELECT x.urun_id::VARCHAR urun_id, x.option_id::VARCHAR option_id, x.sezon_kodu::VARCHAR sezon, x.alt_kategori::VARCHAR alt,
                 x.ust_kategori::VARCHAR ust, x.beden::VARCHAR beden, x.lansman_tarihi::DATE lansman, z.indirim_baslangic::DATE indirim
          FROM urun x JOIN sezon z ON z.sezon_kodu::VARCHAR = x.sezon_kodu::VARCHAR AND z.dalga = x.dalga"""


def kapanan_sezonlar(con, T: str) -> list[str]:
    """Tam fiyat dönemi bütünüyle veride görünen ve `T`den önce kapanan sezonlar, eskiden yeniye."""
    return [r[0] for r in con.execute(f"""
        SELECT sezon_kodu::VARCHAR FROM sezon GROUP BY 1
        HAVING MAX(indirim_baslangic) < DATE '{T}' AND MIN(lansman_tarihi) >= (SELECT MIN(tarih) FROM satis)
        ORDER BY MIN(lansman_tarihi)""").fetchall()]


def pencere_hucreleri(con, sezonlar, T: str) -> pd.DataFrame:
    """Option × mağaza × beden × hafta: tam fiyat döneminde (lansmandan indirime) rafta olduğu gün, brüt satış, iade.

    `gun` haftanın satışa açılırken mal bulunan gün sayısıdır; online için depoda mal bulunan gün. Haftası indirimle bölünen
    satır, indirimden önceki gün payıyla küçültülür."""
    temiz_satis(con)
    s = ",".join(f"'{x}'" for x in sezonlar)
    return con.execute(f"""
        WITH u AS ({_OPT} WHERE x.sezon_kodu::VARCHAR IN ({s})),
        g AS (SELECT s.magaza_id::VARCHAR magaza, s.urun_id::VARCHAR urun_id, s.tarih::DATE - 7 hafta, s.stoklu_gun::DOUBLE gun
              FROM stok s WHERE s.stoklu_gun > 0 AND s.tarih < DATE '{T}'
              UNION ALL
              SELECT 'ONL', urun_id::VARCHAR, date_trunc('week', tarih)::DATE, COUNT(*)::DOUBLE
              FROM depo_stok WHERE adet > 0 AND tarih < DATE '{T}' GROUP BY ALL),
        a AS (SELECT t.magaza_id::VARCHAR magaza, t.urun_id::VARCHAR urun_id, date_trunc('week', t.tarih)::DATE hafta,
                     SUM(CASE WHEN t.adet > 0 THEN t.adet ELSE 0 END)::DOUBLE satis, -SUM(CASE WHEN t.adet < 0 THEN t.adet ELSE 0 END)::DOUBLE iade
              FROM temiz_satis t JOIN u ON u.urun_id = t.urun_id::VARCHAR
              WHERE t.tarih < DATE '{T}' AND t.tarih >= u.lansman AND t.tarih < u.indirim GROUP BY ALL),
        b AS (SELECT COALESCE(g.magaza, a.magaza) magaza, COALESCE(g.urun_id, a.urun_id) urun_id, COALESCE(g.hafta, a.hafta) hafta,
                     COALESCE(gun, 0) gun, COALESCE(satis, 0) satis, COALESCE(iade, 0) iade
              FROM g FULL JOIN a ON a.magaza = g.magaza AND a.urun_id = g.urun_id AND a.hafta = g.hafta)
        SELECT u.*, magaza, hafta, gun * LEAST(7, date_diff('day', hafta, indirim)) / 7 gun, satis, iade,
               date_diff('day', lansman, hafta) // 7 yas
        FROM b JOIN u USING (urun_id) WHERE hafta >= lansman AND hafta < indirim
        ORDER BY option_id, urun_id, magaza, hafta""").df()


def ilk_alim(con, sezonlar) -> pd.DataFrame:
    """Option başına Lumoda'nın ilk alımı. Tahmin edilen sezonun alımı karar gününde Lumoda'nın önündeki öneridir."""
    s = ",".join(f"'{x}'" for x in sezonlar)
    return con.execute(f"""
        SELECT u.option_id, any_value(sezon) sezon, any_value(alt) alt, SUM(p.adet)::DOUBLE ilk
        FROM ({_OPT} WHERE x.sezon_kodu::VARCHAR IN ({s})) u JOIN siparis p ON p.urun_id::VARCHAR = u.urun_id AND p.tip::VARCHAR = 'ilk'
        GROUP BY 1 ORDER BY 1""").df()


def option_bilgisi(con, sezonlar) -> pd.DataFrame:
    s = ",".join(f"'{x}'" for x in sezonlar)
    return con.execute(f"""
        SELECT x.option_id::VARCHAR option_id, any_value(x.sezon_kodu)::VARCHAR sezon, any_value(alt_kategori)::VARCHAR alt, any_value(line)::VARCHAR line,
               any_value(fiyat_segmenti)::VARCHAR segment, any_value(renk)::VARCHAR renk, any_value(kumas)::VARCHAR kumas, any_value(kalip)::VARCHAR kalip,
               any_value(desen)::VARCHAR desen, any_value(cinsiyet)::VARCHAR cinsiyet, any_value(x.dalga)::INTEGER dalga, any_value(liste_fiyati)::DOUBLE fiyat,
               any_value(date_diff('day', x.lansman_tarihi, z.indirim_baslangic))::INTEGER pencere
        FROM urun x JOIN sezon z ON z.sezon_kodu::VARCHAR = x.sezon_kodu::VARCHAR AND z.dalga = x.dalga
        WHERE x.sezon_kodu::VARCHAR IN ({s}) GROUP BY 1 ORDER BY 1""").df()


def gunluk_satis(con, T: str, brut: bool = False) -> pd.DataFrame:
    """Gün × mağaza × üst kategori × (devamlı mı) net satış adedi; `brut`: iade düşülmeden."""
    temiz_satis(con)
    return con.execute(f"""
        SELECT t.tarih::DATE tarih, t.magaza_id::VARCHAR magaza, u.ust_kategori::VARCHAR ust, u.sezon_kodu::VARCHAR = 'DEVAMLI' devamli, SUM({'GREATEST(t.adet, 0)' if brut else 't.adet'})::DOUBLE adet
        FROM temiz_satis t JOIN urun u ON u.urun_id::VARCHAR = t.urun_id::VARCHAR WHERE t.tarih < DATE '{T}' GROUP BY ALL ORDER BY ALL""").df()


def magazalar(con, T: str) -> pd.DataFrame:
    """Mağaza ve `T` gününde kararı verilmiş açılış, kapanış, tadilat tarihleri; sonraki kararlar görünmez."""
    m = con.execute("SELECT magaza_id::VARCHAR magaza, tip::VARCHAR tip, bolge::VARCHAR bolge, metrekare::DOUBLE m2, acilis_tarihi::DATE acilis FROM magaza ORDER BY 1").df()
    o = con.execute(f"SELECT magaza_id::VARCHAR magaza, olay::VARCHAR olay, olay_tarihi::DATE t, bitis_tarihi::DATE b FROM magaza_olay WHERE karar_tarihi < DATE '{T}'").df()
    m["acilis"] = pd.to_datetime(m["acilis"])
    sonra = (m["acilis"] >= pd.Timestamp(T)) & ~m["magaza"].isin(o.loc[o["olay"] == "acilis", "magaza"])
    m = m[~sonra].reset_index(drop=True)
    k, t = o[o["olay"] == "kapanis"].set_index("magaza")["t"], o[o["olay"] == "tadilat"].set_index("magaza")
    m["kapanis"] = pd.to_datetime(m["magaza"].map(k))
    m["tadilat_bas"], m["tadilat_son"] = pd.to_datetime(m["magaza"].map(t["t"])), pd.to_datetime(m["magaza"].map(t["b"]))
    return m


def kampanyalar(con) -> pd.DataFrame:
    """Kampanya takvimi. Gelecek sezonun takvimi karar gününde planlanmış sayılır (yazı söyler)."""
    k = con.execute("SELECT * FROM kampanya ORDER BY baslangic, kampanya_id").df()
    k["baslangic"], k["bitis"] = pd.to_datetime(k["baslangic"]), pd.to_datetime(k["bitis"])
    return k


def mfp(con) -> pd.DataFrame:
    return con.execute("""SELECT ay::VARCHAR ay, CASE WHEN kanal::VARCHAR = 'Online' THEN 1 ELSE 0 END kanal, ust_kategori::VARCHAR ust, SUM(adet)::DOUBLE adet
                          FROM mfp_plan GROUP BY ALL ORDER BY ALL""").df()


def acik_mi(m: pd.DataFrame, gunler: pd.DatetimeIndex) -> np.ndarray:
    """[gün, mağaza] bool: o gün satışa açık mı."""
    g = gunler.to_numpy()[:, None]
    a, k, b, s = (m[c].to_numpy()[None, :] for c in ("acilis", "kapanis", "tadilat_bas", "tadilat_son"))
    return (g >= a) & (np.isnat(k) | (g < k)) & ~((g >= b) & (g < s))

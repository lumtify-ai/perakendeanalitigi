"""Karar gününden önceki kayıtlar (yalnız yayımlanan tablolar). Her sorgu karar gününü `T` ile keser."""

import pandas as pd
from perakende_analitik.kaynak import baglan, temiz_satis

from tedarikci_performans import sabitler as sb

__all__ = ["baglan", "teslimler", "modeller", "tedarikciler", "rpt_gecmisi", "indirimin_bedeli"]


def tedarikciler(con) -> pd.DataFrame:
    return con.execute("SELECT * FROM tedarikci ORDER BY tedarikci_id").df()


def teslimler(con, T: str = sb.KARAR_TARIHI) -> pd.DataFrame:
    """Sipariş başına bir satır: planı T'den `EN_UZUN_SAPMA` gün ve daha önce olan teslimler. `hatali` teslimatın
    tamamındaki hatalı adettir, numunedeki değil: payda sipariş adedidir."""
    return con.execute(f"""
        WITH p AS (SELECT siparis_id::VARCHAR siparis_id, any_value(tip)::VARCHAR tip, any_value(option_id)::VARCHAR option_id,
                          any_value(tedarikci_id)::VARCHAR tedarikci_id, SUM(adet)::BIGINT adet,
                          any_value(planlanan_teslim)::DATE plan, any_value(gerceklesen_teslim)::DATE gercek
                   FROM siparis GROUP BY 1),
        u AS (SELECT option_id::VARCHAR option_id, any_value(alt_kategori)::VARCHAR alt FROM urun GROUP BY 1)
        SELECT p.*, u.alt, date_diff('day', plan, gercek)::INTEGER sapma, k.numune, k.hatali
        FROM p JOIN u USING (option_id) JOIN (SELECT siparis_id::VARCHAR siparis_id, numune, hatali FROM kalite_kontrol) k USING (siparis_id)
        WHERE plan <= DATE '{T}' - {sb.EN_UZUN_SAPMA} ORDER BY gercek, siparis_id""").df()


def modeller(con, T: str = sb.KARAR_TARIHI) -> pd.DataFrame:
    """Alış fiyatı bilgisi: siparişi T'den önce verilmiş her (model, tedarikçi) bir satır. Bir modelin renkleri aynı
    alış fiyatını taşır, ayrı bilgi sayılmaz."""
    d = con.execute(f"""
        WITH s AS (SELECT option_id::VARCHAR option_id, SUM(adet)::BIGINT adet FROM siparis WHERE siparis_tarihi < DATE '{T}' GROUP BY 1)
        SELECT model_kodu::VARCHAR model, tedarikci_id::VARCHAR tedarikci_id, any_value(alt_kategori)::VARCHAR alt,
               any_value(kumas)::VARCHAR kumas, any_value(fiyat_segmenti)::VARCHAR segment, any_value(alis_fiyati)::DOUBLE alis,
               COUNT(DISTINCT alis_fiyati) fiyat_sayisi, COUNT(DISTINCT s.option_id) option_sayisi, SUM(s.adet / beden_sayisi)::BIGINT adet
        FROM (SELECT *, COUNT(*) OVER (PARTITION BY option_id) beden_sayisi FROM urun) u JOIN s ON s.option_id = u.option_id::VARCHAR
        GROUP BY 1, 2 ORDER BY 1, 2""").df()
    if (d["fiyat_sayisi"] != 1).any():
        raise RuntimeError("aynı modelin renkleri farklı alış taşıyor")
    return d.drop(columns="fiyat_sayisi")


def _kapanan_sezonlar(T: str) -> str:
    """Bütün ömrü veride görünen ve T'den önce kapanan sezonlar."""
    return f"""SELECT sezon_kodu::VARCHAR FROM sezon GROUP BY 1
               HAVING MAX(cikis_tarihi) < DATE '{T}' AND MIN(lansman_tarihi) >= (SELECT MIN(tarih) FROM satis)"""


def rpt_gecmisi(con, T: str = sb.KARAR_TARIHI) -> pd.DataFrame:
    """Kapanmış sezonların Collection option'ları: ilk alım, tekrar sipariş ve onun getirdiği satış.

    `ek_adet`: net satışın ilk alımın sağlam adedini aşan kısmı (tekrar siparişin sağlam adediyle sınırlı). `ek_fiyat`:
    tekrar sipariş geldikten sonraki ortalama net birim fiyat."""
    temiz_satis(con)
    return con.execute(f"""
        WITH o AS (SELECT option_id::VARCHAR option_id, any_value(sezon_kodu)::VARCHAR sezon, any_value(dalga) dalga,
                          any_value(tedarikci_id)::VARCHAR tedarikci_id, any_value(alis_fiyati)::DOUBLE alis,
                          any_value(lansman_tarihi)::DATE lansman FROM urun
                   WHERE line::VARCHAR = 'Collection' AND sezon_kodu::VARCHAR IN ({_kapanan_sezonlar(T)}) GROUP BY 1),
        p AS (SELECT siparis_id::VARCHAR siparis_id, any_value(tip)::VARCHAR tip, any_value(option_id)::VARCHAR option_id,
                     SUM(adet) adet, any_value(gerceklesen_teslim)::DATE gercek FROM siparis GROUP BY 1),
        k AS (SELECT p.*, adet - hatali saglam FROM p JOIN (SELECT siparis_id::VARCHAR siparis_id, hatali FROM kalite_kontrol) USING (siparis_id)),
        a AS (SELECT option_id, SUM(CASE WHEN tip = 'ilk' THEN adet ELSE 0 END) ilk, SUM(CASE WHEN tip = 'ilk' THEN saglam ELSE 0 END) ilk_saglam,
                     SUM(CASE WHEN tip = 'rpt' THEN adet ELSE 0 END) rpt, SUM(CASE WHEN tip = 'rpt' THEN saglam ELSE 0 END) rpt_saglam,
                     MIN(CASE WHEN tip = 'rpt' THEN gercek END) rpt_gun FROM k GROUP BY 1),
        s AS (SELECT u.option_id::VARCHAR option_id, SUM(t.adet) satilan,
                     SUM(CASE WHEN t.tarih >= a.rpt_gun THEN t.tutar END) / NULLIF(SUM(CASE WHEN t.tarih >= a.rpt_gun THEN t.adet END), 0) ek_fiyat
              FROM temiz_satis t JOIN urun u ON u.urun_id = t.urun_id JOIN a ON a.option_id = u.option_id::VARCHAR
              WHERE t.tarih < DATE '{T}' GROUP BY 1)
        SELECT o.*, t.mense::VARCHAR mense, a.ilk, a.rpt, s.satilan,
               GREATEST(0, LEAST(s.satilan - a.ilk_saglam, a.rpt_saglam)) ek_adet, COALESCE(s.ek_fiyat, 0) ek_fiyat
        FROM o JOIN a USING (option_id) JOIN s USING (option_id)
        JOIN tedarikci t ON t.tedarikci_id::VARCHAR = o.tedarikci_id ORDER BY o.option_id""").df()


def indirimin_bedeli(con, T: str = sb.KARAR_TARIHI) -> dict:
    """Bir gün geç gelmenin üst sınırı: o günün satışı bütünüyle sezon sonu indirimine kayar.

    gün başına kayıp = ilk 28 günde satılan pay ÷ 28 × (indirim öncesi − sonrası ortalama birim net fiyat) ÷ alış."""
    temiz_satis(con)
    pay, once, sonra, alis = con.execute(f"""
        WITH u AS (SELECT urun_id, alis_fiyati, urun.lansman_tarihi::DATE lansman, z.indirim_baslangic::DATE indirim
                   FROM urun JOIN sezon z ON z.sezon_kodu::VARCHAR = urun.sezon_kodu::VARCHAR AND z.dalga = urun.dalga
                   WHERE line::VARCHAR = 'Collection' AND urun.sezon_kodu::VARCHAR IN ({_kapanan_sezonlar(T)}))
        SELECT SUM(CASE WHEN t.tarih < lansman + 28 THEN t.adet ELSE 0 END) / SUM(t.adet),
               SUM(CASE WHEN t.tarih < indirim THEN t.tutar END) / SUM(CASE WHEN t.tarih < indirim THEN t.adet END),
               SUM(CASE WHEN t.tarih >= indirim THEN t.tutar END) / SUM(CASE WHEN t.tarih >= indirim THEN t.adet END),
               SUM(t.adet * u.alis_fiyati) / SUM(t.adet)
        FROM temiz_satis t JOIN u USING (urun_id) WHERE t.tarih < DATE '{T}'""").fetchone()
    return {"ilk28_payi": pay, "fiyat_once": once, "fiyat_sonra": sonra, "alis": alis, "gun_basina": pay / 28 * (once - sonra) / alis}

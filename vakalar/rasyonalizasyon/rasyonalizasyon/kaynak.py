"""Karar anı veri kapısı (spec §3, §4): kollar yalnız bu modülden, `t`'den önceki veriyi okur.

    t   = karar_ani(con, "AW24")             # sezonun ilk ilk-siparişinin verildiği gün
    adaylar(con, "AW24")                     # sezonun Collection option'ları + plan adedi
    gecmis(con, t)                           # t'den önce lansmanı olan Collection option'ları (+ fiyatlar)
    stoksuzluk_olaylari(con, t)              # Collection option × mağaza × gün gün durumu
    grup_durumlari(con, t)                   # aynısı bütün line'lar için (geçiş kestiriminin eş kümesi)
    gunluk_satis(con, t)                     # option × mağaza × gün brüt satış (geçiş kestirimi girdisi)

**Karar anı kuralı.** `gecmis`, `stoksuzluk_olaylari`, `grup_durumlari` ve `gunluk_satis` `t`'de ve
sonrasındaki hiçbir satışı, stok fotoğrafını ya da sevkiyat varışını görmez: ne değerini ne varlığını
(`tests/test_karar_ani.py` bunları bozar, çıktı birebir aynı kalır). Kapı bunu bir imleç (`con.cursor()`)
üstünde `satis`, `stok`, `sevkiyat` ve `siparis` için `t`'den önceki satırları gösteren geçici görünümler
kurarak sağlar; ortak paketin `temiz_satis` ve `stok.gunluk_magaza` işlevleri aynı adlarla bu görünümleri
okur (kendi kuralları değişmez). Çağıranın bağlantısına geçici nesne yazılmaz. Açık sezonlar `t`'ye kadarki
hâliyle görünür. `t` bir pazartesi ise `t` sabahı fotoğrafı da dışarıdadır: `gunluk_magaza` bir hafta için ertesi
pazartesi fotoğrafını ister, bu yüzden `t`'den önceki son hafta (t−7 .. t−1) günlük durumda yoktur.
`t`'den sonra varan sevkiyat "henüz varmadı" (varış boş) görünür.

**Tek istisna: `adaylar`.** Oynanan sezonun option'larının `plan_adet`i (Lumoda'nın ilk sipariş adedi,
`siparis` tip `ilk`) kayıt tarihine bakılmaksızın okunur: kayıt günü `t`'den sonra olsa da adet planın
kendisidir ve karar anında bilinir (spec §4). `adaylar` satış ve stok tablolarına hiç dokunmaz. `karar_ani`
de aynı nedenle `siparis`'e bakar (günün tanımı odur).

**Kapanmış sezon.** `kapandi`, option'ın çıkış tarihinin `t`'den kesin önce olmasıdır (çıkışı tam `t`
olan sezon temkinle açık sayılır; `hazirlik.kapanmis_sezonlar`'la aynı). Çıkıştan sonra outlet akışı
satış getirmeye sürer; `gecmis` `t`'den önceki bütün satışı sayar, `gun_t` ise lansmandan
`min(t, çıkış)`'a gün sayısıdır (Collection satış penceresi).

**Option düzeyinde gün durumu** (`stoksuzluk_olaylari`): ortak paketin SKU hücre-gün durumu option ×
mağaza × güne indirgenir: herhangi bir beden `stoklu` ise `stoklu`, değilse herhangi biri `tukenen` ise
`tukenen`, değilse `bos` (option'ın o mağazada raflarda olup olmadığı). Yalnız Collection option'ları
(`grup_durumlari`: bütün line'lar, `line` sütunuyla; SKU hesabı aynı, süre de aynı: ~1–2 dk) ve yalnız
mağazalar (`ONL` yok; online'ın stoğu depodan ayrı bir iştir). Pencere `t`'den önceki `GECMIS_GUN` gündür
(bir yıl: bir sezon dönüşü); `gun=` ile değiştirilir.

Karar modülüdür: `perakende_veri`'yi ve ölçüm modüllerini içe aktarmaz, gizli gerçeğe (`lam`, `gercek`,
`gizli_*`, `IKAME_PAYI`) dokunmaz.
"""

from datetime import date

import duckdb
import pandas as pd

from perakende_analitik import kaynak as ortak_kaynak
from perakende_analitik import stok

from rasyonalizasyon import sabitler

GECMIS_GUN = 365
_SIRA = {"stoklu": 0, "tukenen": 1, "bos": 2}
_ADI = {v: k for k, v in _SIRA.items()}


def _sezon(sezon: str) -> str:
    if sezon not in sabitler.OYUN_SEZONLARI:
        raise ValueError(f"sezon {sabitler.OYUN_SEZONLARI}'den biri olmalı: {sezon!r}")
    return sezon


def _gun(t) -> date:
    return pd.Timestamp(t).date()


def _kapi(con: duckdb.DuckDBPyConnection, t: date) -> duckdb.DuckDBPyConnection:
    """`t`'den önceki satırları gösteren imleç: `satis`, `stok`, `sevkiyat` ve `siparis` adlı geçici
    görünümler (geçici katalog önce aranır); varışı `t`'de ya da sonrasında olan sevkiyatın varışı boş."""
    c = con.cursor()
    ana = f'"{c.execute("select current_database()").fetchone()[0]}".main'   # geçici görünüm kendini görmesin
    c.execute(f"create or replace temp view satis as select * from {ana}.satis where tarih < date '{t}'")
    c.execute(f"create or replace temp view stok as select * from {ana}.stok where tarih < date '{t}'")
    c.execute(f"""create or replace temp view sevkiyat as
                  select * replace (case when varis_tarihi < date '{t}' then varis_tarihi end as varis_tarihi)
                  from {ana}.sevkiyat where tarih < date '{t}'""")
    c.execute(f"create or replace temp view siparis as select * from {ana}.siparis "
              f"where siparis_tarihi < date '{t}'")
    return c


# ---------------------------------------------------------------------------
# Karar anı ve adaylar
# ---------------------------------------------------------------------------


def karar_ani(con: duckdb.DuckDBPyConnection, sezon: str) -> date:
    """Sezonun Collection option'larının en erken ilk sipariş günü (AW24 2024-01-15, SS25 2024-07-08)."""
    _sezon(sezon)
    g = con.execute("""
        select min(s.siparis_tarihi)::date
        from siparis s join urun u on u.urun_id = s.urun_id
        where s.tip = 'ilk' and u.line = 'Collection' and u.sezon_kodu = ?""", [sezon]).fetchone()[0]
    if g is None:
        raise ValueError(f"{sezon}: Collection ilk siparişi yok")
    return g


def adaylar(con: duckdb.DuckDBPyConnection, sezon: str) -> pd.DataFrame:
    """Sezonun Collection option'ları: `option_id, alt_kategori, fiyat_segmenti, ust_kategori,
    alis_fiyati, liste_fiyati, plan_adet` (sıralı `option_id`). `plan_adet` = option'ın SKU'larının ilk
    sipariş adedi toplamı; kayıt günü karar anından sonra olabilir (modül notu: tek istisna)."""
    _sezon(sezon)
    return con.execute("""
        with o as (
            select option_id::varchar as option_id, any_value(alt_kategori) as alt_kategori,
                   any_value(fiyat_segmenti) as fiyat_segmenti, any_value(ust_kategori) as ust_kategori,
                   any_value(alis_fiyati) as alis_fiyati, any_value(liste_fiyati) as liste_fiyati
            from urun where line = 'Collection' and sezon_kodu = ? group by 1),
        p as (
            select option_id::varchar as option_id, sum(adet)::bigint as plan_adet
            from siparis where tip = 'ilk' group by 1)
        select o.*, coalesce(p.plan_adet, 0)::bigint as plan_adet
        from o left join p using (option_id) order by option_id""", [sezon]).df()


# ---------------------------------------------------------------------------
# Geçmiş
# ---------------------------------------------------------------------------


def gecmis(con: duckdb.DuckDBPyConnection, t) -> pd.DataFrame:
    """`t`'den önce lansmanı olan Collection option'ları: `option_id, sezon_kodu, alt_kategori,
    fiyat_segmenti, alis_fiyati, liste_fiyati, plan_adet, satis_adet_t, ciro_t, gun_t, kapandi`. Satış
    `temiz_satis`, yalnız `tarih < t` (net adet, iadeler dahil; ciro `tutar` toplamı; ONL dahil). `plan_adet`
    `t`'den önce verilmiş ilk siparişlerden (boşsa NA: AW22 gibi pencere öncesi siparişli sezonlar; onların
    satışının yalnız kuyruğu görünür, tüketiciler süzer). Fiyat ve sınıf sütunları ürün kartından (`model`'in
    marjı ve talep oranı). Sıra: lansman, `option_id`."""
    t = _gun(t)
    c = _kapi(con, t)
    try:
        sat = ortak_kaynak.temiz_satis(c)
        return c.execute(f"""
            with o as (
                select option_id::varchar as option_id, any_value(sezon_kodu) as sezon_kodu,
                       any_value(alt_kategori) as alt_kategori, any_value(fiyat_segmenti) as fiyat_segmenti,
                       any_value(alis_fiyati) as alis_fiyati, any_value(liste_fiyati) as liste_fiyati,
                       min(lansman_tarihi)::date as lansman, max(cikis_tarihi)::date as cikis
                from urun where line = 'Collection' group by 1
                having min(lansman_tarihi)::date < date '{t}'),
            p as (select option_id::varchar as option_id, sum(adet)::bigint as plan_adet
                  from siparis where tip = 'ilk' group by 1),
            s as (select u.option_id::varchar as option_id, sum(a.adet)::bigint as satis_adet_t,
                         sum(a.tutar) as ciro_t
                  from {sat} a join urun u on u.urun_id::varchar = a.urun_id::varchar group by 1)
            select o.option_id, o.sezon_kodu, o.alt_kategori, o.fiyat_segmenti, o.alis_fiyati,
                   o.liste_fiyati, p.plan_adet::bigint as plan_adet,
                   coalesce(s.satis_adet_t, 0)::bigint as satis_adet_t,
                   coalesce(s.ciro_t, 0.0) as ciro_t,
                   date_diff('day', o.lansman, least(date '{t}', o.cikis))::int as gun_t,
                   (o.cikis < date '{t}') as kapandi
            from o left join p using (option_id) left join s using (option_id)
            order by o.lansman, o.option_id""").df().astype({"plan_adet": "Int64"})
    finally:
        c.close()


# ---------------------------------------------------------------------------
# Stoksuzluk olayları
# ---------------------------------------------------------------------------


def stoksuzluk_olaylari(con: duckdb.DuckDBPyConnection, t, gun: int = GECMIS_GUN) -> pd.DataFrame:
    """`t`'den önceki `gun` günde (modül notu) Collection option × mağaza × gün durumu:
    `magaza_id, option_id, alt_kategori, fiyat_segmenti, gun, durum`. Uygun hücre-günler `stok.gunluk_magaza`
    kuralıyla; sıra `gun, magaza_id, option_id`."""
    d = _gun_durumu(con, t, gun, yalniz_collection=True)
    return d[["magaza_id", "option_id", "alt_kategori", "fiyat_segmenti", "gun", "durum"]]


def grup_durumlari(con: duckdb.DuckDBPyConnection, t, gun: int = GECMIS_GUN) -> pd.DataFrame:
    """`stoksuzluk_olaylari`'nın bütün line'lar için hâli (Collection her sezon, Basic, NOS, Outlet):
    `magaza_id, option_id, line, alt_kategori, fiyat_segmenti, gun, durum`. Geçiş kestiriminin eş kümesi
    budur: aynı (mağaza, alt kategori, fiyat segmenti) grubundaki her option ikameyle satış alabilir (spec §3),
    hangisinin o gün stoklu olduğu bilinmeden eşlerin satış değişimi A'nınkinden ayrılamaz. Aynı kapı (kesin
    `< t`), aynı uygun hücre-gün kuralı; sıra `gun, magaza_id, option_id`."""
    return _gun_durumu(con, t, gun, yalniz_collection=False)


def _gun_durumu(con: duckdb.DuckDBPyConnection, t, gun: int, yalniz_collection: bool) -> pd.DataFrame:
    t = _gun(t)
    bas = t - pd.Timedelta(days=gun)
    c = _kapi(con, t)
    try:
        g = stok.gunluk_magaza(c, bas, t - pd.Timedelta(days=1))
        kosul = "where line = 'Collection'" if yalniz_collection else ""
        opt = c.execute(f"""
            select option_id::varchar as option_id, any_value(line) as line,
                   any_value(alt_kategori) as alt_kategori, any_value(fiyat_segmenti) as fiyat_segmenti
            from urun {kosul} group by 1""").df().set_index("option_id")
    finally:
        c.close()
    g = g[g["option_id"].astype(str).isin(opt.index)]
    kod = g["durum"].astype(str).map(_SIRA).astype("int8")
    ek = pd.DataFrame({"magaza_id": g["magaza_id"].astype(str).to_numpy(),
                       "option_id": g["option_id"].astype(str).to_numpy(),
                       "gun": g["tarih"].to_numpy(), "kod": kod.to_numpy()})
    d = ek.groupby(["gun", "magaza_id", "option_id"], sort=True, as_index=False)["kod"].min()
    d["durum"] = d["kod"].map(_ADI)
    d = d.join(opt[["line", "alt_kategori", "fiyat_segmenti"]], on="option_id")
    sutun = ["magaza_id", "option_id", "line", "alt_kategori", "fiyat_segmenti", "gun", "durum"]
    return d[sutun].reset_index(drop=True)


# ---------------------------------------------------------------------------
# Günlük satış (geçiş kestirimi girdisi)
# ---------------------------------------------------------------------------


def gunluk_satis(con: duckdb.DuckDBPyConnection, t, gun: int = GECMIS_GUN) -> pd.DataFrame:
    """`t`'den önceki `gun` günde mağaza × option × gün brüt satış adedi: `magaza_id, option_id,
    alt_kategori, fiyat_segmenti, gun, adet`. Bütün line'lar (Basic, NOS ve Outlet de ikameyle satış
    alır; spec §3), yalnız mağazalar (`ONL` yok), `temiz_satis` (mükerrer satır tek), yalnız pozitif
    satırlar (iade gecikmeli gelir ve satıldığı günün talebini değil, iade gününü gösterir). Sıra
    `gun, magaza_id, option_id`."""
    t = _gun(t)
    bas = t - pd.Timedelta(days=gun)
    c = _kapi(con, t)
    try:
        sat = ortak_kaynak.temiz_satis(c)
        d = c.execute(f"""
            select a.magaza_id::varchar as magaza_id, u.option_id::varchar as option_id,
                   any_value(u.alt_kategori) as alt_kategori, any_value(u.fiyat_segmenti) as fiyat_segmenti,
                   a.tarih::date as gun, sum(a.adet)::bigint as adet
            from {sat} a join urun u on u.urun_id::varchar = a.urun_id::varchar
            where a.adet > 0 and a.magaza_id::varchar <> 'ONL' and a.tarih >= date '{bas}'
            group by a.magaza_id::varchar, u.option_id::varchar, a.tarih::date
            order by gun, magaza_id, option_id""").df()
    finally:
        c.close()
    d["gun"] = pd.to_datetime(d["gun"])
    return d.astype({"adet": "int64"})

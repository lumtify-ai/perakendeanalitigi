"""Kardeş stoksuzluğu maruziyeti (spec §3.2): ikame akışının görünmeyen nedeninin yayımlanan izi.

İkame yayımlanan satışta görünmez ama nedeni görünür: kardeş option'lar tükenince karşılanmayan
talep stoktaki option'lara akar ve onların gözlenen hızını şişirir. Bu modül o nedeni ölçer; eğriyi
düzeltmek `egri`nin işidir.

    kardes_kumesi(urun)                      -> option başına (alt_kategori, fiyat_segmenti, devamli)
    maruziyet_tablosu(con, kayit, bitis)     -> kayıt satırlarına maruziyet, kardes_sayisi, devamli_kardes
    dilim(maruziyet, n)                      -> 0 = en düşük maruziyet

Karar modülüdür: `markdown.oyun`, `perakende_veri` ve motoru içe aktarmaz; `con` yayımlanan tabloları
(`stok`, `satis`, `urun`) gösteren açık bir DuckDB bağlantısıdır. Motorun ikame grubunu okumak için
`perakende_veri/v4/motor/satis.py:_ikame_yapisi` incelendi (içe aktarılmadı): grup = (mağaza, alt
kategori, fiyat segmenti) **option** düzeyinde, line ve sezon ayırmadan; kategori ikamesi alıcıyı
"başka option'lar"dan seçer (kaynağın kendisi ve kendi bedenleri dışarıda).

**Kardeş kümesi.** Aynı (`magaza_id`, `alt_kategori`, `fiyat_segmenti`), bütün line'lar ve sezonlar,
option'ın kendisi hariç. DEVAMLI (`sezon_kodu = 'DEVAMLI'`: Basic ve NOS; motorun devamlı kuralı)
kardeşler kümededir ama `devamli_kardes` olarak ayrıca sayılır: nadiren tükendikleri için maruziyeti
seyreltirler.

**Takvim hizası.** `Kayit.kayit`'ın `hafta`sı option'ın lansmanından sayılır; `stok` satırı pazartesi
yazılır ve **önceki** haftanın stoklu gün sayısını taşır (`motor/dongu.py`: `stoklu_gun` = d−7…d−1).
Option'ın lansmandan w. haftası (gün [lansman+7w, lansman+7w+7)) bu yüzden `tarih = lansman + 7(w+1)`
satırına karşılık gelir; kardeşler aynı `tarih`te okunur (başka sezonun option'ı da olsa).

**Etkin kardeş-haftası.** Kardeşin o hafta penceresi [lansman, çıkış) ile kesişiyorsa sayılır:
lansmandan önceki ve çıkıştan sonraki stoksuz günler talep doğurmaz (motorda λ = 0), stoksuzluk
değildir. Mağazanın taşımadığı option'ın `stok` satırı hiç olmaz; kardeş yalnız mağazanın taşıdıklarıdır.

**Ağırlık.** Kardeşin taban penceresindeki stoklu gün hızı: kardeşin (mağaza, option) için ilk stoklu
haftasından başlayan `TABAN_HAFTA` haftada Σ brüt satış adedi ÷ Σ stoklu hücre-gün. Bir **boy**
vekilidir (hızlı satan option'ın tükenmesi ikame akışını daha çok besler); talep vekili değildir, talep
gözlenemez. Taban penceresi kardeşin kendi lansmanına bağlıdır, çünkü yaşam eğrisinin kendisi satış
hızını düşürür: tüm geçmişin ortalaması eskiyen option'ı hep küçük gösterirdi. Maruziyet hücre-günü
düzeyinde ağırlıklıdır: Σ w·stoksuz hücre-gün ÷ Σ w·hücre-gün (w = hız).

**Sınır.** Option'ın **kendi** bedenlerinin stoksuzluğu maruziyete girmez: o hücrenin kendi
sansürüdür ve E1 yalnız stoklu hücre-günleri kullanarak onu zaten ele alır; ama bu, kendi bedeninin
tükenmesiyle komşu bedene akan talebi (motorda %5 beden ikamesi) maruziyetin dışında bırakır.

Bitiş kesimi: her sorgu `< bitis` süzer (`stok` satırı `tarih < bitis`; taban penceresinin satışı en
fazla son kullanılan stok satırının haftasına kadar). Hafta satırı `bitis` ya da sonrasına düşen kayıt
satırının maruziyeti **ölçülemez**: `NaN` (0 değil; en güvenilir dilime sessizce sokmamak için) ve
`dilim` onu −1 yapar.

**Pazartesi kesimi (ölçüldü).** Gerçekte `bitis` pazartesidir (`OGRENME_BITIS`) ve o tarihli `stok`
satırının `stoklu_gun`'ü [bitis−7, bitis) gününü anlatır; ama aynı satırın stok **düzeyi** bitiş
sabahının fotoğrafıdır (`ogrenme`: görünmez). Satırı bu yüzden bütünüyle okumuyoruz (`<`, `<=` değil).
Bunun bir kaybı yok: yol 0, AW24 `Kayit.kayit`'ında (358.957 satır, öğrenilen sezon AW23) en geç
kayıt haftası `tarih = 2024-02-26`'ya karşılık gelir; `bitis` (2024-11-11) satırına düşen ya da
sonrası hiçbir satır yoktur, NaN ve `dilim == −1` sayısı 0. Öğrenilen sezonlar kapanmıştır
(çıkış + 84 gün < bitiş), bu yüzden yapısaldır. Gerekirse (`<=`) düzey okunmadan yalnız
`stoklu_gun` kullanılabilir; şimdilik gerekmediği için açılmadı.
"""

from datetime import date

import numpy as np
import pandas as pd

from yasam_egrisi import sabitler

# Ağırlığın hızını ölçtüğümüz pencere: kardeşin ilk stoklu haftasından itibaren hafta sayısı
TABAN_HAFTA = 4

_DEVAMLI_SEZON = "DEVAMLI"


def kardes_kumesi(urun: pd.DataFrame) -> pd.DataFrame:
    """Option başına kardeş kümesi anahtarı: `option_id, alt_kategori, fiyat_segmenti, devamli`.

    Aynı (`alt_kategori`, `fiyat_segmenti`) anahtarını taşıyan option'lar (mağaza eşleşmesi sorguda
    yapılır) bir kümedir; line ve sezon anahtara girmez. `urun` SKU düzeyindeki `urun` tablosudur
    (`option_id`, `alt_kategori`, `fiyat_segmenti`, `sezon_kodu`)."""
    k = urun[["option_id", "alt_kategori", "fiyat_segmenti"]].astype(str).copy()
    k["devamli"] = (urun["sezon_kodu"].astype(str) == _DEVAMLI_SEZON).to_numpy()
    k = k.drop_duplicates("option_id").reset_index(drop=True)
    return k


def _urun_tablosu(con) -> pd.DataFrame:
    return con.execute("""
        select urun_id::varchar as urun_id, option_id::varchar as option_id,
               alt_kategori::varchar as alt_kategori, fiyat_segmenti::varchar as fiyat_segmenti,
               sezon_kodu::varchar as sezon_kodu,
               lansman_tarihi::date as lansman, coalesce(cikis_tarihi::date, date '9999-12-31') as cikis
        from urun""").df()


# Sorgu iskeleti. `ur` (SKU: option, anahtar, devamli, lansman, çıkış) ve `k` (kayıt satırı:
# sira, magaza_id, urun_id, hafta) kayıtlı Python tablolarıdır. Tarih karşılaştırmaları sütun tipine
# göre; `$bitis` ve `$taban` parametredir.
_SORGU = """
with
mg as (select distinct magaza_id from k),
-- etkin kardeş-haftası: stok satırı (önceki haftanın stoklu günü) + option penceresiyle kesişim
sk as (
    select s.magaza_id::varchar as m, u.option_id, u.alt_kategori as alt, u.fiyat_segmenti as seg,
           u.devamli, s.tarih::date as t, s.stoklu_gun::int as g
    from stok s
    join ur u on s.urun_id::varchar = u.urun_id
    where s.tarih < $bitis
      and s.magaza_id::varchar in (select magaza_id from mg)
      and s.tarih::date > u.lansman
      and s.tarih::date - 7 < u.cikis
),
-- taban penceresi: (mağaza, option) için ilk stoklu haftadan TABAN_HAFTA satır
ilk as (select m, option_id, min(t) as fw from sk where g > 0 group by 1, 2),
pen as (
    select sk.m, sk.option_id, ilk.fw, max(sk.t) as son, sum(sk.g) as gun
    from sk join ilk using (m, option_id)
    where sk.t >= ilk.fw and sk.t < ilk.fw + to_days(7 * $taban)
    group by 1, 2, 3
),
sat as (
    select s.magaza_id::varchar as m, u.option_id, sum(s.adet) as a
    from satis s
    join ur u on s.urun_id::varchar = u.urun_id
    join pen p on p.m = s.magaza_id::varchar and p.option_id = u.option_id
    where s.adet > 0 and s.tarih < $bitis
      and s.tarih::date >= p.fw - 7 and s.tarih::date < p.son
      and s.magaza_id::varchar in (select magaza_id from mg)
    group by 1, 2
),
agirlik as (
    select p.m, p.option_id, case when p.gun > 0 then coalesce(a.a, 0) / p.gun else 0 end as w
    from pen p left join sat a using (m, option_id)
),
-- option × hafta: stoksuz hücre-gün ve hücre-gün (ağırlıksız)
oh as (
    select m, option_id, alt, seg, devamli, t,
           sum(7 - g) as stoksuz, 7 * count(*) as gun
    from sk group by 1, 2, 3, 4, 5, 6
),
ohw as (
    select oh.*, coalesce(a.w, 0) as w
    from oh left join agirlik a using (m, option_id)
),
-- (mağaza, alt kategori, fiyat segmenti) × hafta toplamları
gr as (
    select m, alt, seg, t, sum(w * stoksuz) as ws, sum(w * gun) as wg,
           count(*) as n, sum(devamli::int) as nd
    from ohw group by 1, 2, 3, 4
)
select ko.sira,
       case when ko.t >= $bitis then null
            when g.wg is null then 0.0
            when g.wg - coalesce(o.w * o.gun, 0) > 1e-9 * g.wg
                 then least(greatest((g.ws - coalesce(o.w * o.stoksuz, 0))
                                     / (g.wg - coalesce(o.w * o.gun, 0)), 0.0), 1.0)
            else 0.0 end as maruziyet,
       case when ko.t >= $bitis or g.n is null then 0
            else g.n - (o.option_id is not null)::int end as kardes_sayisi,
       case when ko.t >= $bitis or g.n is null then 0
            else g.nd - coalesce(o.devamli::int, 0) end as devamli_kardes
from (select k.sira, k.magaza_id, u.option_id, u.alt_kategori as alt, u.fiyat_segmenti as seg,
             u.lansman + to_days(7 * (k.hafta + 1)::int) as t
      from k join ur u on u.urun_id = k.urun_id) ko
left join gr g on g.m = ko.magaza_id and g.alt = ko.alt and g.seg = ko.seg and g.t = ko.t
left join ohw o on o.m = ko.magaza_id and o.option_id = ko.option_id and o.t = ko.t
order by ko.sira
"""


def maruziyet_tablosu(con, kayit: pd.DataFrame, bitis: date) -> pd.DataFrame:
    """`kayit`'ın her (hücre, hafta) satırına `maruziyet` (0–1; ölçülemezse NaN), `kardes_sayisi` ve
    `devamli_kardes` ekler. `kayit` `magaza_id`, `urun_id`, `hafta` sütunlarını taşır (`Kayit.kayit`);
    satır sırası ve öbür sütunlar korunur. Tanım için modül docstring'i."""
    # kardeş kümesi anahtarı tek yerde (kardes_kumesi) üretilir; sorgu onu kullanır
    urun = _urun_tablosu(con)
    ur = urun.merge(kardes_kumesi(urun), on=["option_id", "alt_kategori", "fiyat_segmenti"], how="left")
    k = pd.DataFrame({"sira": np.arange(len(kayit), dtype=np.int64),
                      "magaza_id": kayit["magaza_id"].astype(str).to_numpy(),
                      "urun_id": kayit["urun_id"].astype(str).to_numpy(),
                      "hafta": kayit["hafta"].to_numpy(np.int64)})
    con.register("ur", ur)
    con.register("k", k)
    try:
        r = con.execute(_SORGU, {"bitis": pd.Timestamp(bitis), "taban": TABAN_HAFTA}).df()
    finally:
        con.unregister("ur")
        con.unregister("k")
    out = kayit.copy()
    out["maruziyet"] = r["maruziyet"].to_numpy(np.float64)
    out["kardes_sayisi"] = r["kardes_sayisi"].to_numpy(np.int64)
    out["devamli_kardes"] = r["devamli_kardes"].to_numpy(np.int64)
    return out


def dilim(maruziyet: pd.Series, n: int = sabitler.MARUZIYET_DILIM) -> pd.Series:
    """Maruziyeti `n` eşit kütleli dilime böler; 0 = en düşük. Eşit değerler aynı dilimdedir (hepsi
    sıfırsa hepsi dilim 0). Dilim kenarı değere eşitse değer alt dilimde kalır; bu yüzden bazı
    dilimler boş kalabilir. NaN (ölçülemeyen) −1."""
    if n < 1:
        raise ValueError(f"dilim sayısı en az 1 olmalı: {n}")
    v = maruziyet.to_numpy(np.float64)
    bilinen = ~np.isnan(v)
    d = np.full(len(v), -1, dtype=np.int64)
    if bilinen.any():
        kenar = np.quantile(v[bilinen], np.arange(1, n) / n)
        d[bilinen] = np.searchsorted(kenar, v[bilinen], side="left")
    return pd.Series(d, index=maruziyet.index, name="dilim")

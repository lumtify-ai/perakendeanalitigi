"""`model` kolu (spec §4): her option için iki dünyayı karşılaştırır, beklenen net değeri negatifse keser.

    pay = gecis.gecis_payi(kaynak.grup_durumlari(con, t), kaynak.gunluk_satis(con, t))
    g   = girdi_kur(con, "AW24", pay=pay)          # karar anı verisi; talep=None → kendi kestirimi
    d   = degerle(g)                               # option_id, beklenen_tasi, beklenen_kes, net, kes
    c   = carpan(g, d)                             # {option_id: çarpan} → simulasyon.kos(carpan=c)

Kâhin kolları ayrı modül değildir: `kahin_talep` `girdi_kur(..., talep=<hakemden>)`, `kahin_pay`
`girdi_kur(pay=<hakemden>)`; ikisi de `degerle`'yi çağırır (Görev 7). Gizli girdi buraya yalnız argüman
olarak gelir.

**İki dünya.** Option `i`: plan adedi `q` (Lumoda'nın ilk sipariş adedi), alış `a`, grubunun (alt kategori,
fiyat segmenti) birim brüt kârı `m`, alt kategorisinin geçiş payı `p`, sezon talebi `D` (adet; karşılanan +
karşılanmayan, Lumoda'nın fiyat yolunda; Ruling R-PF2), beklenen satışı `S = E[min(D, q)]`.

    taşırsam = S × (a + m) − a × q          # satılan her adet grubun birim brüt kârını bırakır;
                                            # satılmayan adet alışıyla düşülür (sezon sonu kalanı)
    kesersem = p × S × m                    # option'ın kendi karşılayacağı talebin p'si gruptaki öbür
                                            # option'lara geçer, onların marjıyla
    net      = taşırsam − kesersem = m × S − a × (q − S) − p × m × S;   kes = net < 0

İki dünya tutarlı sayılır (Ruling R14): option'ın karşılayamadığı talep (`D − S`, plan bitince) iki dünyada da
aynı `p` ile geçer, farkta sadeleşir; iki dünyayı ayıran yalnız option'ın kendi planından karşılayacağı `S`
adettir. Taşımanın kazancı o adedin geçişle zaten kazanılmayacak kısmının marjı, bedeli satılmayan adedin
alışıdır. Birim gelir `a + m` seçildi (option'ın kendi liste fiyatı × gerçekleşme oranı yerine): iki
dünyada satılan adet aynı marjla tartılır, karar yalnız adetlere bakar. Satılmayan mal outlet akışında da
satılmaz sayılır (kalanın değeri 0; spec §5'in katkı tanımıyla aynı).

**Talep belirsizliği** (`talep=None`; `oran_tablosu`). Plan × geçmişin gerçekleşen ÷ plan oranı: `D = q × R`,
`R` alt kategorinin karar anından önce **kapanmış** ve planı bilinen (lansmanından beri görülen; AW22 gibi
pencere öncesi sezonun `plan_adet`'i NA, süzülür) Collection option'larının `satis_adet_t ÷ plan_adet`
oranlarının görgül dağılımı (Ruling R12). Alt kategoride `TALEP_ORANI_EN_AZ`'dan az satır varsa zincirin
bütün satırları. Böylece `E[D] = q × ort(R)`, `S = q × ort(min(R, 1))`: geçmişte planın üstünde satan option'lar
(RPT'nin ek alımıyla) plan kadar satış sayılır, altında kalanlar planın o kesrini. Açık sezon sayılmaz (oranı
sezon toplamı değil). `talep` verilirse (kâhin) dağılım tek noktadır: `S = min(D, q)`.

**Bilinen eğilimler.**

- Gerçekleşen satış talebin alt sınırıdır (stoksuzluğun kaybı görünmez): `R` ve `S` aşağı.
- Dağılım plan büyüklüğünden bağımsız olduğundan net `q` ile orantılıdır; kesme kararı plan adedine değil
  option'ın grubuna ve fiyatlarına bağlıdır (kâhin talep kolu bunu ayırır).
- Plan üstü satış (RPT'nin ek alımı) taşırsam tarafında sayılmaz: yalnız taşımayı küçük gösterir.
- Kesersem tarafında kalanlara verilen ek adetin kalan riski yok sayılır (ek adet hep satılır): kesmeye
  doğru eğilir.

**Marj** (`marj_tablosu`; `girdi_kur` kurar). (alt kategori, fiyat segmenti) başına geçmiş option'ların karar
anına kadarki birim brüt kârı: `Σ(ciro − satış × alış) ÷ Σ satış`, planı bilinen (lansmanından beri görülen)
satırlardan; açık sezon o güne kadarki hâliyle sayılır (indirimin bir kısmı henüz yok, marj biraz yukarı).
Grupta `MARJ_EN_AZ`'dan az satır varsa (yeni ya da seyrek grup): zincirin fiyat gerçekleşme oranı
(`Σ ciro ÷ Σ satış × liste`) × grubun adaylarının ortalama liste fiyatı − ortalama alışı.

**Pay** (Ruling R11). `gecis_payi` çıktısı olduğu gibi, `alt_kategori`'ye göre: ≥200 olayda alt kategori
payı, altında zincir payı (`kaynak` sütunu hangisi olduğunu söyler). Pay [0, 1]'de olmalı (NaN hata).

**Plan adedi 0** olan aday hata verir (`ValueError`): onu kesmek hiçbir şeyi değiştirmez, taşımak da;
gerçek veride yok (en küçük plan AW24 630, SS25 400).

**Çarpan.** Kesilene 0 (çeşitte kalır, mal almaz; spec §2). Kesilen bir grupta (alt kategori, fiyat
segmenti) kalan option'lara `1 + Σ kesilen (p × S) ÷ Σ kalan plan`: kesilenin geçmesi beklenen talebi
kalanlara plan paylarıyla dağıtılır (`Σ (çarpan − 1) × q = Σ p × S`; R14). Kesmeyen grup haritaya girmez; bütünü
kesilen grupta talebin gideceği yer yoktur (yalnız 0'lar). Artış tedarikçi kapasitesinde kırpılabilir
(Ruling R1, çekirdekte); istenen ↔ verilen Görev 7'de raporlanır.

Karar modülüdür: `perakende_veri`'yi ve ölçüm modüllerini içe aktarmaz, gizli gerçeğin adlarını okumaz.
Bağlantıya yalnız `girdi_kur` dokunur (`kaynak` kapısından); öbürleri tablolar üstünde saftır.
"""

from dataclasses import dataclass

import duckdb
import numpy as np
import pandas as pd

from rasyonalizasyon import kaynak
from rasyonalizasyon.sabitler import MARJ_EN_AZ, TALEP_ORANI_EN_AZ

GRUP = ["alt_kategori", "fiyat_segmenti"]
DEGER_SUTUNLARI = ["option_id", "beklenen_tasi", "beklenen_kes", "net", "kes"]


@dataclass(frozen=True, eq=False, kw_only=True)
class Girdi:
    """Bir kol koşusunun karar girdileri (bir oyun sezonu).

    adaylar  `kaynak.adaylar` (sezonun Collection option'ları, plan adedi)
    gecmis   `kaynak.gecmis(con, t)` (fiyat sütunlarıyla)
    pay      `gecis.gecis_payi` şeması: `alt_kategori, pay, olay_sayisi, kaynak`
    talep    option_id → sezon talebi adedi (R-PF2); None → plan × geçmişin oran dağılımı
    marj     (alt_kategori, fiyat_segmenti) → birim brüt kâr (TL)
    """

    adaylar: pd.DataFrame
    gecmis: pd.DataFrame
    pay: pd.DataFrame
    talep: pd.Series | None = None
    marj: pd.Series


# ---------------------------------------------------------------------------
# Geçmişten okunanlar
# ---------------------------------------------------------------------------


def oran_tablosu(gecmis: pd.DataFrame, alt_kategoriler) -> pd.DataFrame:
    """Alt kategori başına gerçekleşen ÷ plan dağılımının iki ortalaması: `alt_kategori, satis_orani`
    (ort. min(R, 1)), `talep_orani` (ort. R), `n` (satır), `kaynak` (`alt_kategori` | `zincir`). Yalnız
    kapanmış, planı bilinen ve planı > 0 satırlar (modül notu)."""
    k = gecmis[gecmis["kapandi"].astype(bool) & gecmis["plan_adet"].notna()]
    k = k[k["plan_adet"].astype("float64") > 0]
    r = (k["satis_adet_t"].astype("float64").clip(lower=0) / k["plan_adet"].astype("float64")).to_numpy()
    ak_ = k["alt_kategori"].astype(str).to_numpy()
    satirlar = []
    for ak in dict.fromkeys(str(x) for x in alt_kategoriler):
        oz = r[ak_ == ak]
        x, kay = (oz, "alt_kategori") if len(oz) >= TALEP_ORANI_EN_AZ else (r, "zincir")
        bos = len(x) == 0
        satirlar.append((ak, np.nan if bos else float(np.minimum(x, 1.0).mean()),
                         np.nan if bos else float(x.mean()), len(x), kay))
    return pd.DataFrame(satirlar, columns=["alt_kategori", "satis_orani", "talep_orani", "n", "kaynak"])


def marj_tablosu(gecmis: pd.DataFrame, adaylar: pd.DataFrame) -> pd.DataFrame:
    """Adayların her (alt kategori, fiyat segmenti) grubu için birim brüt kâr: `alt_kategori,
    fiyat_segmenti, marj, n, kaynak` (`gecmis` | `zincir`; modül notu)."""
    h = gecmis[gecmis["plan_adet"].notna() & (gecmis["satis_adet_t"] > 0)]
    s = h["satis_adet_t"].astype("float64")
    h = h.assign(_s=s, _kar=h["ciro_t"] - s * h["alis_fiyati"], _liste=s * h["liste_fiyati"])
    say = h.groupby(GRUP)[["_s", "_kar"]].sum().join(h.groupby(GRUP).size().rename("n"))
    rho = float(h["ciro_t"].sum() / h["_liste"].sum()) if len(h) else np.nan
    gr = adaylar.groupby(GRUP, sort=True).agg(liste=("liste_fiyati", "mean"), alis=("alis_fiyati", "mean"))
    satirlar = []
    for (ak, fs), r in gr.iterrows():
        n = int(say.loc[(ak, fs), "n"]) if (ak, fs) in say.index else 0
        if n >= MARJ_EN_AZ:
            satirlar.append((ak, fs, float(say.loc[(ak, fs), "_kar"] / say.loc[(ak, fs), "_s"]), n, "gecmis"))
        else:
            if not np.isfinite(rho):
                raise ValueError(f"marj: {ak}/{fs} için geçmiş yetmiyor ve zincirin fiyat gerçekleşmesi yok")
            satirlar.append((ak, fs, rho * float(r["liste"]) - float(r["alis"]), n, "zincir"))
    return pd.DataFrame(satirlar, columns=GRUP + ["marj", "n", "kaynak"])


def girdi_kur(con: duckdb.DuckDBPyConnection, sezon: str, *, pay: pd.DataFrame,
              talep: pd.Series | None = None) -> Girdi:
    """Karar anı (`kaynak.karar_ani`) verisinden `Girdi`: adaylar, kapıdan geçmiş, marj. `pay` ve `talep`
    çağırandan (model: `gecis_payi`, talep None; kâhinler hakemden)."""
    t = kaynak.karar_ani(con, sezon)
    adaylar = kaynak.adaylar(con, sezon)
    gecmis = kaynak.gecmis(con, t)
    marj = marj_tablosu(gecmis, adaylar).set_index(GRUP)["marj"]
    return Girdi(adaylar=adaylar, gecmis=gecmis, pay=pay, talep=talep, marj=marj)


# ---------------------------------------------------------------------------
# Değerleme ve çarpan
# ---------------------------------------------------------------------------


def beklenen(g: Girdi) -> pd.DataFrame:
    """Option başına karar nicelikleri: `option_id, alt_kategori, fiyat_segmenti, plan_adet, alis_fiyati,
    beklenen_talep, beklenen_satis, pay, marj` (adayların sırasıyla)."""
    a = g.adaylar[["option_id"] + GRUP + ["plan_adet", "alis_fiyati"]].copy()
    a["option_id"] = a["option_id"].astype(str)
    if not a["option_id"].is_unique:
        raise ValueError("adaylarda yinelenen option_id")
    p = g.pay.assign(alt_kategori=g.pay["alt_kategori"].astype(str)).set_index("alt_kategori")["pay"]
    if not p.index.is_unique:
        raise ValueError("pay tablosunda yinelenen alt kategori")
    eksik = sorted(set(a["alt_kategori"].astype(str)) - set(p.index))
    if eksik:
        raise ValueError(f"pay tablosunda alt kategori yok: {eksik}")
    pa = a["alt_kategori"].astype(str).map(p).astype("float64")
    kotu = sorted(set(a.loc[~pa.between(0.0, 1.0), "alt_kategori"].astype(str)))   # NaN da düşer
    if kotu:
        raise ValueError(f"pay [0, 1] içinde olmalı (NaN olamaz): {kotu}")
    m = g.marj.reindex(pd.MultiIndex.from_frame(a[GRUP]))
    if m.isna().any():
        raise ValueError(f"marj yok: {sorted(set(m.index[m.isna().to_numpy()]))}")
    q = a["plan_adet"].astype("float64").to_numpy()
    if not (q > 0).all():
        raise ValueError(f"plan adedi 0 olan aday (kesmek bir şey değiştirmez): "
                         f"{list(a.loc[~(q > 0), 'option_id'])[:5]}")
    if g.talep is None:
        o = oran_tablosu(g.gecmis, a["alt_kategori"]).set_index("alt_kategori")
        if o[["satis_orani", "talep_orani"]].isna().any().any():
            raise ValueError("talep oranı: geçmişte kapanmış, planı bilinen option yok")
        talep = q * a["alt_kategori"].astype(str).map(o["talep_orani"]).to_numpy()
        satis = q * a["alt_kategori"].astype(str).map(o["satis_orani"]).to_numpy()
    else:
        d = pd.Series(g.talep, dtype="float64")
        d.index = d.index.astype(str)
        d = d.reindex(a["option_id"])
        if d.isna().any():
            raise ValueError(f"talep eksik: {list(d.index[d.isna().to_numpy()])[:5]}")
        talep = d.to_numpy()
        if (talep < 0).any():
            raise ValueError("talep negatif olamaz")
        satis = np.minimum(talep, q)
    a["beklenen_talep"] = talep
    a["beklenen_satis"] = satis
    a["pay"] = pa.to_numpy()
    a["marj"] = m.to_numpy(dtype="float64")
    return a.reset_index(drop=True)


def degerle(g: Girdi) -> pd.DataFrame:
    """`option_id, beklenen_tasi, beklenen_kes, net, kes` (modül notu: iki dünya)."""
    b = beklenen(g)
    alis = b["alis_fiyati"].astype("float64")
    tasi = b["beklenen_satis"] * (alis + b["marj"]) - alis * b["plan_adet"].astype("float64")
    kes = b["pay"] * b["beklenen_satis"] * b["marj"]         # R14: D − S iki dünyada da geçer
    net = tasi - kes
    return pd.DataFrame({"option_id": b["option_id"], "beklenen_tasi": tasi, "beklenen_kes": kes,
                         "net": net, "kes": (net < 0).astype(bool)})[DEGER_SUTUNLARI]


def carpan(g: Girdi, d: pd.DataFrame) -> dict[str, float]:
    """`degerle` çıktısından ilk alım çarpanı haritası (modül notu: çarpan). Hiç kesmeyen kol → `{}`
    (Lumoda dünyası)."""
    b = beklenen(g)
    k = d.assign(option_id=d["option_id"].astype(str)).set_index("option_id")["kes"]
    if not k.index.is_unique or set(k.index) != set(b["option_id"]):
        raise ValueError("degerle çıktısı Girdi'nin adaylarıyla eşleşmiyor")
    b["kes"] = b["option_id"].map(k).astype(bool).to_numpy()
    b["giden"] = b["pay"] * b["beklenen_satis"]              # R14
    sonuc: dict[str, float] = {}
    for _, grp in b.groupby(GRUP, sort=True):
        if not grp["kes"].any():
            continue
        sonuc.update({o: 0.0 for o in grp.loc[grp["kes"], "option_id"]})
        kalan = grp[~grp["kes"] & (grp["plan_adet"] > 0)]
        giden = float(grp.loc[grp["kes"], "giden"].sum())
        toplam = float(kalan["plan_adet"].sum())
        if toplam > 0 and giden > 0:
            sonuc.update({o: 1.0 + giden / toplam for o in kalan["option_id"]})
    return dict(sorted(sonuc.items()))

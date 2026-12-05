"""Geçiş payı kestirimi (spec §2, §4): bir option rafta yokken talebinin ne kadarı gruptaki öbür option'lara geçer.

    olaylar = kaynak.stoksuzluk_olaylari(con, t)      # Collection option × mağaza × gün durumu, t'den önce
    satis   = kaynak.gunluk_satis(con, t)             # bütün option'lar × mağaza × gün brüt satış, t'den önce
    pay     = gecis_payi(olaylar, satis)              # alt_kategori, pay, olay_sayisi, kaynak

**Ne ölçülür.** Bir option (A) bir mağazada tükenince karşılanmayan talebinin bir payı aynı (mağaza, alt
kategori, fiyat segmenti) grubunda stoğu olan option'lara geçer. Gözlenen iz: A rafta yokken grubun öbür
option'larının (eşlerin) satışı A'nın talebinin `pay` katı kadar artar. Pay A'nın kendi talebiyle orantılı
bir orandır; kesilen option'ın talebi de aynı yolla geçer (spec §2), o yüzden kesme kararının girdisi budur.

**Olay.** A'nın mağazada `tukenen` olduğu ve bir önceki gün `stoklu` olduğu gün `d0` (stoğun satışla
bittiği gün; transferle boşalan raf olay sayılmaz, çünkü o zaman talep de çoğu kez bitmiştir). `d0`'ın
kendisi yarım gündür, iki pencereye de girmez.

- *Önce*: `d0 − ONCE_GUN .. d0 − 1` içinde A'nın `stoklu` olduğu günler (en az `ONCE_EN_AZ`).
- *Sonra*: `d0 + 1`'den başlayıp A `bos` kaldıkça ve grupta en az bir eş stokluyken süren kesintisiz
  günler, en çok `SONRA_GUN` (en az `SONRA_EN_AZ`). Eş stoklu: grubun bir Collection option'ı o gün
  `stoklu`, ya da grupta durumu yayımlanmayan bir option (Basic, NOS, Outlet: `olaylar`'da yok) önce
  penceresinde satmış. Geçecek yer yoksa artış da beklenmez; o günler ölçüme girmez.

**Fark içinde fark** (olay başına, günlük ortalamalar; `Y` eşlerin toplam satışı = grubun satışı − A'nın
satışı, `r` A'nın önce penceresindeki stoklu gün hızı):

    oran     = kontrolün sonra ÷ önce oranı             # ortak şok: mevsim, takvim, indirim, kampanya
    artis    = n_sonra × (Y_sonra − Y_önce × oran)      # eşlerin beklenenin üstündeki satışı (adet)
    beklenen = n_sonra × r × oran                       # A'nın o günlerdeki talebi (adet; düzeltmesiz)

**Kontrol** (`kontrol=True`): aynı alt kategori ve fiyat segmentinin *öbür* mağazalardaki satışı, o gün açık
mağaza başına (`(segment toplamı − bu grup) ÷ (açık mağaza − 1)`), çarpı mağazanın kendi trafiği: mağazanın
bu grup dışındaki satışının sonra ÷ önce oranı, öbür mağazaların (açık mağaza başına) aynı oranına bölünür
(üçlü fark). Segment mevsimi, indirimi, kampanyayı taşır; mağaza çarpanı yerel şokları (hava, yerel
kampanya, açılış/kapanış). İkisi de grup dışıdır: A'nın ikamesini taşımaz. Seçim gerçek veride plasebo
olaylarıyla yapıldı (A'nın 29 gün stoklu kaldığı pencereler; gerçek etki 0): yalnız segment kontrolü zincirde
+0,13 / +0,17, segment × mağaza −0,02 / −0,03 plasebo payı verdi (AW24 / SS25; Görev 4 raporu). Mağaza
çarpanının paydası küçük olursa (tek alt kategorili oyuncak dünya) oran Jensen eğilimiyle yukarı kayar; gerçek
mağazanın grup dışı satışı büyüktür. `kontrol=False` kontrolsüz önce/sonra farkıdır (yalnız testte).

**Öbür boşlukların payı** (`tahmin(duzelt=True)`). A önce penceresinde gruptaki *öbür* boş option'ların
geçen talebinden kendi payını alır; A boşalınca o pay da eşlere gider. Bu yüzden ham `artis ÷ beklenen`
gerçek payı yukarı iter (oyuncakta boşluk oranı %50'yken 0,30 → 0,34–0,38). Motorun kuralıyla (geçen talep
stoklu option'lara talepleri oranında dağılır) önce penceresinde `U` = öbür boş Collection option'larının
karşılanmayan talebi, `S` = grubun satışı ise `q = U ÷ (S − pay × U)` ve

    E[artis] = pay × λ_A × (1 + q) × n × oran,   E[r] = λ_A × (1 + pay × q)

olur; kestirim `Σ artis = pay × Σ beklenen × (1 + q) ÷ (1 + pay × q)` denklemini [0, 1]'de çözer. Boş
option'ın talebi `λ̂`: son `LAMBDA_GUN` günde stoklu günlerindeki satış hızı (en az `LAMBDA_EN_AZ` stoklu gün;
yoksa 0: uzun süredir boş option'ın talebi bilinmez, yok sayılır); tükendiği gün `max(λ̂ − satış, 0)`. Durumu
yayımlanmayan option'ların boşlukları görünmez.

**Havuz.** Alt kategori payı oranların oranı: olaylar A'nın karşılanmayan talebiyle (`beklenen`: hız × gün)
tartılır, küçük option'ların gürültüsü payı sürüklemez. Olayın kendi pencerelerinden kurulan ağırlıklar
(ör. Poisson varyansı) olayın gürültüsüyle ilişkilenir ve payı kaydırır (oyuncakta iki yönde de görüldü);
grubun yıllık satış düzeyiyle tartmak plasebo payını zincirde bozdu. `olay_sayisi < en_az_olay` olan (olayı
hiç olmayan dahil) alt kategori zincirin bütün olaylarından aynı yolla havuzlanan payı alır
(`kaynak="zincir"`). Pay [0, 1]'dedir.

**Bilinen eğilimler ve sınır** (Görev 4 raporu; gerçek paya göre hata Görev 6'da):

- A'nın önce penceresi bedenleri kırılırken geçer (`stoklu` = herhangi bir beden stoklu): `r` A'nın tam
  talebinin altındadır, pay yukarı kayar.
- A tükendiği sırada aynı mağazada eşleri de tükeniyor ya da yeni mal alıyorsa (aynı dağıtım, aynı ikmal)
  eşlerin satışı A'dan bağımsız değişir; plasebo bunu göremez. Gerçek veride alt kategori kestirimleri
  plasebo gürültüsünün (alt kategori başına SD ≈ 0,1–0,2) dışına düşer ve iki karar anında aynı yöne
  sapar (Kazak, Sweatshirt 0'da; Tişört 0,72–0,82: grubun satışının %90'ı durumu yayımlanmayan Basic ve
  NOS'tan). Zincir payı 0,12–0,13. Eşlerin yalnız iki pencerede de stoklu olanlarıyla ve "doz" (geçen talep
  ÷ stoklu talep) değişimiyle ölçmek denendi; oyuncakta eğilimli, gerçekte kararsız çıktı (Görev 4 raporu).

Karar modülüdür: `perakende_veri`'yi ve ölçüm modüllerini içe aktarmaz, gizli gerçeğe dokunmaz.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from rasyonalizasyon.sabitler import GECIS_EN_AZ_OLAY

ONCE_GUN = 14
SONRA_GUN = 14
ONCE_EN_AZ = 7
SONRA_EN_AZ = 3
LAMBDA_GUN = 28
LAMBDA_EN_AZ = 3
TABAN_PAYI = 0.05          # S − pay × U en az S'nin bu kadarı (çok boşluklu grupta q patlamasın)

SUTUNLAR = ["alt_kategori", "pay", "olay_sayisi", "kaynak"]
_KOD = {"stoklu": 0, "tukenen": 1, "bos": 2}
_YOK = -1


def gecis_payi(olaylar: pd.DataFrame, satis: pd.DataFrame, en_az_olay: int = GECIS_EN_AZ_OLAY,
               *, kontrol: bool = True) -> pd.DataFrame:
    """Alt kategori başına geçiş payı: `alt_kategori, pay, olay_sayisi, kaynak` (`kaynak` "alt_kategori" ya
    da "zincir"; sıra `alt_kategori`). Satırlar `olaylar` ve `satis`'te görünen her alt kategori için.
    Hiç ölçülebilir olay yoksa `ValueError`."""
    e = olay_tablosu(olaylar, satis, kontrol=kontrol)
    alt = sorted(set(olaylar["alt_kategori"].astype(str)) | set(satis["alt_kategori"].astype(str)))
    return havuzla(e, alt, en_az_olay)


# ---------------------------------------------------------------------------
# Havuz
# ---------------------------------------------------------------------------


def tahmin(e: pd.DataFrame, *, duzelt: bool = True) -> float:
    """Bir olay kümesinden pay (modül notu, "Öbür boşlukların payı" ve "Havuz"), [0, 1]'de; olay ya da
    beklenen yoksa NaN. `Σ artis = pay × Σ b(pay)` denkleminin [0, 1]'deki ilk kökü (ızgara + ikiye bölme;
    sabit nokta yinelemesi çok boşluklu grupta salınır); artış yoksa 0, kök yoksa 1. `duzelt=False`:
    `Σ artis ÷ Σ beklenen` (yalnız tanı)."""
    if len(e) == 0:
        return float("nan")
    a = float(e["artis"].sum())
    b0 = e["beklenen"].to_numpy(float)
    u, s = e["kayip_once"].to_numpy(float), e["grup_once"].to_numpy(float)
    if b0.sum() <= 0:
        return float("nan")
    if not duzelt:
        return min(max(a / b0.sum(), 0.0), 1.0)

    def f(p):
        payda = np.maximum(s - p * u, TABAN_PAYI * s)
        q = np.divide(u, payda, out=np.zeros_like(u), where=payda > 0)      # satışsız grup: q = 0
        return a - p * float((b0 * (1 + q) / (1 + p * q)).sum())

    if a <= 0:
        return 0.0
    izgara = np.linspace(0.0, 1.0, 101)
    k = np.flatnonzero(np.array([f(p) for p in izgara]) <= 0)
    if len(k) == 0:
        return 1.0
    lo, hi = izgara[k[0] - 1], izgara[k[0]]
    for _ in range(50):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if f(m) > 0 else (lo, m)
    return (lo + hi) / 2


def havuzla(e: pd.DataFrame, alt_kategoriler, en_az_olay: int = GECIS_EN_AZ_OLAY, *,
            duzelt: bool = True) -> pd.DataFrame:
    """`olay_tablosu`'ndan alt kategori payı (modül notu, "Havuz")."""
    zincir = tahmin(e, duzelt=duzelt)
    if not np.isfinite(zincir):
        raise ValueError("geçiş kestirimi için ölçülebilir stoksuzluk olayı yok")
    satir = []
    for ak in sorted(alt_kategoriler):
        ek = e[e["alt_kategori"] == ak]
        kendi = tahmin(ek, duzelt=duzelt) if len(ek) >= en_az_olay and len(ek) > 0 else float("nan")
        pay = kendi if np.isfinite(kendi) else zincir
        satir.append((ak, pay, len(ek), "alt_kategori" if np.isfinite(kendi) else "zincir"))
    return pd.DataFrame(satir, columns=SUTUNLAR).astype({"olay_sayisi": "int64"})


# ---------------------------------------------------------------------------
# Panel ve olaylar
# ---------------------------------------------------------------------------


@dataclass
class Panel:
    """Yoğun gün dizileri (gün ekseni `g0`'dan `D` gün). `cift`: Collection option × mağaza çiftleri
    (`m, o, ak, fs, g, p`); `gruplar`: (mağaza, alt kategori, segment) grupları (`m, ak, fs, g`)."""
    g0: pd.Timestamp
    D: int
    cift: pd.DataFrame
    gruplar: pd.DataFrame
    durum: np.ndarray          # (çift, gün) int8: 0 stoklu, 1 tükenen, 2 boş, -1 satır yok
    satis_p: np.ndarray        # (çift, gün) çiftin satışı
    satis_g: np.ndarray        # (grup, gün) grubun bütün option'larının satışı
    stoklu_g: np.ndarray       # (grup, gün) stoklu Collection option sayısı
    bilinmeyen_g: np.ndarray   # (grup, gün) durumu yayımlanmayan option'ların satışı
    kayip_g: np.ndarray        # (grup, gün) boş Collection option'larının tahmini karşılanmayan talebi (U)
    kontrol_g: np.ndarray      # (grup, gün) segmentin öbür mağazalarda açık mağaza başına satışı
    magaza_g: np.ndarray       # (grup, gün) mağazanın bu grup dışındaki satışı
    zincir_g: np.ndarray       # (grup, gün) öbür mağazaların açık mağaza başına satışı


def panel(olaylar: pd.DataFrame, satis: pd.DataFrame) -> Panel:
    """`olaylar` ve `satis`'ten yoğun gün dizileri (girdi sırasından bağımsız: evrenler sıralı)."""
    if len(olaylar) == 0:
        raise ValueError("geçiş kestirimi için stoksuzluk olayı yok (olaylar boş)")
    o = pd.DataFrame({"m": olaylar["magaza_id"].astype(str).to_numpy(),
                      "o": olaylar["option_id"].astype(str).to_numpy(),
                      "ak": olaylar["alt_kategori"].astype(str).to_numpy(),
                      "fs": olaylar["fiyat_segmenti"].astype(str).to_numpy(),
                      "gun": pd.to_datetime(olaylar["gun"]).to_numpy(),
                      "k": olaylar["durum"].astype(str).map(_KOD).to_numpy()})
    if o["k"].isna().any():
        raise ValueError(f"bilinmeyen durum: {sorted(set(olaylar['durum'].astype(str)) - set(_KOD))}")
    s = pd.DataFrame({"m": satis["magaza_id"].astype(str).to_numpy(),
                      "o": satis["option_id"].astype(str).to_numpy(),
                      "ak": satis["alt_kategori"].astype(str).to_numpy(),
                      "fs": satis["fiyat_segmenti"].astype(str).to_numpy(),
                      "gun": pd.to_datetime(satis["gun"]).to_numpy(),
                      "adet": satis["adet"].to_numpy(dtype=float)})
    s = s[s["adet"] > 0]

    g0 = min(o["gun"].min(), s["gun"].min()) if len(s) else o["gun"].min()
    g1 = max(o["gun"].max(), s["gun"].max()) if len(s) else o["gun"].max()
    D = int((g1 - g0).days) + 1
    o["d"] = (o["gun"] - g0).dt.days.astype(np.int64)
    s["d"] = (s["gun"] - g0).dt.days.astype(np.int64)
    magazalar = np.array(sorted(set(o["m"]) | set(s["m"])))
    gruplar = (pd.concat([o[["m", "ak", "fs"]], s[["m", "ak", "fs"]]]).drop_duplicates()
               .sort_values(["m", "ak", "fs"]).reset_index(drop=True))
    gruplar["g"] = np.arange(len(gruplar))
    segmentler = gruplar[["ak", "fs"]].drop_duplicates().sort_values(["ak", "fs"]).reset_index(drop=True)
    segmentler["sg"] = np.arange(len(segmentler))
    gruplar = gruplar.merge(segmentler, on=["ak", "fs"]).sort_values("g").reset_index(drop=True)
    gruplar["mk"] = np.searchsorted(magazalar, gruplar["m"].to_numpy())
    o = o.merge(gruplar[["m", "ak", "fs", "g"]], on=["m", "ak", "fs"])
    s = s.merge(gruplar[["m", "ak", "fs", "g"]], on=["m", "ak", "fs"])
    G, M = len(gruplar), len(magazalar)
    sg, mk = gruplar["sg"].to_numpy(), gruplar["mk"].to_numpy()

    satis_g = np.zeros((G, D))
    np.add.at(satis_g, (s["g"].to_numpy(), s["d"].to_numpy()), s["adet"].to_numpy())
    stoklu_g = np.zeros((G, D), dtype=np.int32)
    st = o[o["k"] == _KOD["stoklu"]]
    np.add.at(stoklu_g, (st["g"].to_numpy(), st["d"].to_numpy()), 1)
    bil = s[~s["o"].isin(set(o["o"]))]
    bilinmeyen_g = np.zeros((G, D))
    np.add.at(bilinmeyen_g, (bil["g"].to_numpy(), bil["d"].to_numpy()), bil["adet"].to_numpy())

    # Kontroller: açık mağaza başına (o gün `olaylar`'da ya da `satis`'te görünen mağaza açıktır)
    acik = np.zeros((M, D), dtype=bool)
    acik[np.searchsorted(magazalar, o["m"].to_numpy()), o["d"].to_numpy()] = True
    acik[np.searchsorted(magazalar, s["m"].to_numpy()), s["d"].to_numpy()] = True
    oburleri = acik.sum(axis=0)[None, :] - acik[mk].astype(int)                      # (G, D)
    segment = np.zeros((len(segmentler), D))
    np.add.at(segment, sg, satis_g)
    magaza = np.zeros((M, D))
    np.add.at(magaza, mk, satis_g)
    zincir = magaza.sum(axis=0)

    def bol(a):
        return np.divide(a, oburleri, out=np.zeros((G, D)), where=oburleri > 0)

    kontrol_g = bol(segment[sg] - satis_g)
    magaza_g = magaza[mk] - satis_g
    zincir_g = bol(zincir[None, :] - magaza[mk])

    # Çiftler: durum, satış, tahmini karşılanmayan talep
    cift = o[["m", "o", "ak", "fs", "g"]].drop_duplicates(["m", "o"]).sort_values(["m", "o"]).reset_index(drop=True)
    cift["p"] = np.arange(len(cift))
    o = o.merge(cift[["m", "o", "p"]], on=["m", "o"])
    durum = np.full((len(cift), D), _YOK, dtype=np.int8)
    durum[o["p"].to_numpy(), o["d"].to_numpy()] = o["k"].to_numpy(dtype=np.int8)
    sp = s.merge(cift[["m", "o", "p"]], on=["m", "o"])
    satis_p = np.zeros((len(cift), D))
    np.add.at(satis_p, (sp["p"].to_numpy(), sp["d"].to_numpy()), sp["adet"].to_numpy())

    stoklu = durum == _KOD["stoklu"]
    cs = np.concatenate([np.zeros((len(cift), 1)), np.cumsum(satis_p * stoklu, axis=1)], axis=1)
    cn = np.concatenate([np.zeros((len(cift), 1)), np.cumsum(stoklu, axis=1)], axis=1)
    son, bas = np.arange(D), np.maximum(np.arange(D) - LAMBDA_GUN, 0)               # [d − W, d − 1]
    n_l = cn[:, son] - cn[:, bas]
    lam_hat = np.divide(cs[:, son] - cs[:, bas], n_l, out=np.zeros_like(n_l), where=n_l >= LAMBDA_EN_AZ)
    kayip_p = np.where(durum == _KOD["bos"], lam_hat,
                       np.where(durum == _KOD["tukenen"], np.maximum(lam_hat - satis_p, 0.0), 0.0))
    kayip_g = np.zeros((G, D))
    np.add.at(kayip_g, cift["g"].to_numpy(), kayip_p)

    return Panel(g0, D, cift, gruplar, durum, satis_p, satis_g, stoklu_g, bilinmeyen_g, kayip_g,
                 kontrol_g, magaza_g, zincir_g)


def olay_tablosu(olaylar: pd.DataFrame, satis: pd.DataFrame, *, kontrol: bool = True) -> pd.DataFrame:
    """Olay başına ölçüler (tanı için de): `magaza_id, option_id, alt_kategori, fiyat_segmenti, gun` (d0),
    `n_once, n_sonra, hiz` (r), `es_once, es_sonra` (Y), `grup_once` (S), `kayip_once` (U), `oran`,
    `artis, beklenen`. Yalnız ölçülebilir olaylar (modül notu, "Olay"); sıra
    `gun, magaza_id, option_id`."""
    pn = panel(olaylar, satis)
    p_, d0 = np.nonzero((pn.durum[:, 1:] == _KOD["tukenen"]) & (pn.durum[:, :-1] == _KOD["stoklu"]))
    d0 = d0 + 1
    on_gun, on_ic = _pencere(d0, np.arange(-ONCE_GUN, 0), pn.D)
    on = on_ic & (pn.durum[p_[:, None], on_gun] == _KOD["stoklu"])
    son_gun, son_ic = _pencere(d0, np.arange(1, SONRA_GUN + 1), pn.D)
    g_ = pn.cift["g"].to_numpy()[p_]
    bilinmeyen_var = (pn.bilinmeyen_g[g_[:, None], on_gun] * on_ic).sum(axis=1) > 0
    es_stoklu = (pn.stoklu_g[g_[:, None], son_gun] > 0) | bilinmeyen_var[:, None]
    son = son_ic & (pn.durum[p_[:, None], son_gun] == _KOD["bos"]) & es_stoklu
    son = np.cumprod(son, axis=1).astype(bool)                     # d0+1'den kesintisiz
    return olcu(pn, p_, d0, on, on_gun, son, son_gun, kontrol=kontrol)


def _pencere(d0: np.ndarray, ofset: np.ndarray, D: int) -> tuple[np.ndarray, np.ndarray]:
    gun = d0[:, None] + ofset[None, :]
    return np.clip(gun, 0, D - 1), (gun >= 0) & (gun < D)


def olcu(pn: Panel, p_: np.ndarray, d0: np.ndarray, on: np.ndarray, on_gun: np.ndarray, son: np.ndarray,
         son_gun: np.ndarray, *, kontrol: bool = True) -> pd.DataFrame:
    """Seçilmiş olaylar ve pencere maskeleri için olay ölçüleri (`olay_tablosu`; plasebo tanısı da bunu
    çağırır). `son` günlerinde A'nın satışı eşlerden düşülür (plasebo: A stoklu kalır)."""
    g_ = pn.cift["g"].to_numpy()[p_]
    n_on, n_son = on.sum(axis=1), son.sum(axis=1)

    def ort(a, satir, gun, m, n):
        with np.errstate(invalid="ignore", divide="ignore"):
            return (a[satir[:, None], gun] * m).sum(axis=1) / n

    def once(a, satir):
        return ort(a, satir, on_gun, on, n_on)

    def sonra(a, satir):
        return ort(a, satir, son_gun, son, n_son)

    hiz = once(pn.satis_p, p_)
    grup_once = once(pn.satis_g, g_)
    es_once = grup_once - hiz
    es_sonra = sonra(pn.satis_g, g_) - sonra(pn.satis_p, p_)
    kayip_once = once(pn.kayip_g, g_)
    tut = (n_on >= ONCE_EN_AZ) & (n_son >= SONRA_EN_AZ)
    with np.errstate(invalid="ignore", divide="ignore"):
        if kontrol:
            k_on, k_son = once(pn.kontrol_g, g_), sonra(pn.kontrol_g, g_)
            m_on, m_son = once(pn.magaza_g, g_), sonra(pn.magaza_g, g_)
            z_on, z_son = once(pn.zincir_g, g_), sonra(pn.zincir_g, g_)
            oran = (k_son / k_on) * (m_son / m_on) / (z_son / z_on)
            tut &= (k_on > 0) & (k_son > 0) & (m_on > 0) & (m_son > 0) & (z_on > 0) & (z_son > 0)
        else:
            oran = np.ones(len(p_))
    c = pn.cift.iloc[p_[tut]]
    e = pd.DataFrame({
        "magaza_id": c["m"].to_numpy(), "option_id": c["o"].to_numpy(),
        "alt_kategori": c["ak"].to_numpy(), "fiyat_segmenti": c["fs"].to_numpy(),
        "gun": pn.g0 + pd.to_timedelta(d0[tut], unit="D"),
        "n_once": n_on[tut].astype(np.int64), "n_sonra": n_son[tut].astype(np.int64),
        "hiz": hiz[tut], "es_once": es_once[tut], "es_sonra": es_sonra[tut],
        "grup_once": grup_once[tut], "kayip_once": kayip_once[tut], "oran": oran[tut]})
    e["artis"] = e["n_sonra"] * (e["es_sonra"] - e["es_once"] * e["oran"])
    e["beklenen"] = e["n_sonra"] * e["hiz"] * e["oran"]
    return e.sort_values(["gun", "magaza_id", "option_id"]).reset_index(drop=True)

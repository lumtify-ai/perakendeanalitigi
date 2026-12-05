"""Geçiş payı kestirimi (spec §2, §4): bir option rafta yokken talebinin ne kadarı gruptaki öbür option'lara geçer.

    olaylar = kaynak.grup_durumlari(con, t)           # bütün line'lar: option × mağaza × gün durumu, t'den önce
    satis   = kaynak.gunluk_satis(con, t)             # bütün option'lar × mağaza × gün brüt satış, t'den önce
    pay     = gecis_payi(olaylar, satis)              # alt_kategori, pay, olay_sayisi, kaynak

**Ne ölçülür.** Bir option (A) bir mağazada tükenince karşılanmayan talebinin `pay`'ı aynı (mağaza, alt
kategori, fiyat segmenti) grubunda stoklu option'lara, onların talebi oranında geçer (tek tur); kalanı
kaybolur. Kesilen option'ın talebi de aynı yolla geçer (spec §2), o yüzden kesme kararının girdisi budur.

**Eş kümesi** (Ruling R8). Grubun A dışındaki *her* option'ı (her sezonun Collection'ı, Basic, NOS, Outlet
line'ı) kendi gün durumuyla (`kaynak.grup_durumlari`). Yalnız Collection durumu bilinirken Basic ve NOS'un
kendi tükenip yeniden stoklanması A'nın olayıyla birlikte eşlerin satışını değiştiriyor ve paya yazılıyordu
(ilk sürüm: Kazak ve Sweatshirt iki karar anında 0, Tişört 0,72–0,82; oyuncakta olayın ertesi günü ikmal
alan Basic payı 0,30'dan 0,6'ya, pay 0'ı 0,4'e itiyordu; `tests/test_gecis.py`).

**Olay.** Option'ın mağazada `tukenen` olduğu ve bir önceki gün `stoklu` olduğu gün `d0` (stoğun satışla
bittiği gün). `d0` yarım gündür, iki pencereye de girmez. Olay her line'dan olabilir (mekanizma aynı).

- *Önce*: `d0 − ONCE_GUN .. d0 − 1` içinde A'nın `stoklu` olduğu günler (en az `ONCE_EN_AZ`).
- *Sonra*: `d0 + 1`'den A `bos` kaldıkça süren kesintisiz günler, en çok `SONRA_GUN` (en az `SONRA_EN_AZ`).
- *Kararlı eşler* (B): iki pencerenin ölçülen günlerinin hepsinde `stoklu` eşler (`KARARLI_TOLERANS` = 0;
  gerçek veride pencereleri yeten olayların %74–76'sında en az bir kararlı eş var, ortalama 5,6–5,9; %10 gün
  hoşgörüsü olayı %3–4 artırıp zincir payını 0,01'den az oynatıyor). Kararlı eşi olmayan olay
  düşer. Satış farkı yalnız B'den okunur: stoğu değişen eşin satışı A'dan bağımsız değişir.

**Fark ve doz.** B'nin her option'ı motorun kuralıyla `λ_j × (1 + pay × x)` satar; `x = U ÷ Λ_stoklu` grubun
karşılanmayan talebinin (geçen kısmın tabanı) stoklu talebe oranı, `Λ_stoklu = S − pay × U` (S grubun
satışı). A boşalınca `U`'ya A'nın talebi eklenir (`r × oran`, `r` A'nın önce penceresindeki stoklu gün hızı);
öbür eşlerin boşalıp dolması da `U`'yu ve `Λ_stoklu`'yu değiştirir, ikisi birlikte hesaba girer:

    artis = n_sonra × (B_sonra − B_önce × oran)
    b     = n_sonra × B_önce × oran × (x_sonra − x_önce) ÷ (1 + pay × x_önce)       # B_önce ÷ (1+pay·x_önce) = Λ_B

ve `Σ artis = pay × Σ b(pay)` [0, 1]'de çözülür. Boş option'ın talebi `λ̂`: son 28 günün stoklu gün hızı
(en az `LAMBDA_EN_AZ` gün), yetmezse son 90 günün; o da yoksa 0 (uzun süredir boş option'ın talebi bilinmez).
Tükendiği gün `max(λ̂ − satış, 0)`. İlk sürümün "öbür boşlukların payı" düzeltmesi (`q`) bu dozun özel hâlidir
(bileşim değişmezken); ayrı düzeltme gerekmez.

**Kontrol** (`kontrol=True`): `oran` = aynı alt kategori ve fiyat segmentinin *öbür* mağazalardaki açık mağaza
başına satış oranı × mağaza trafik çarpanı (mağazanın bu grup dışı satışının sonra ÷ önce oranı, öbür
mağazaların aynı oranına bölünür; üçlü fark). Seçim gerçek veride plasebo olaylarıyla yapıldı (Görev 4 raporu).
Mağaza çarpanının paydası küçük olursa (tek alt kategorili oyuncak) oran Jensen eğilimiyle yukarı kayar; gerçek
mağazanın grup dışı satışı büyüktür. `oran` [1/`ORAN_SINIRI`, `ORAN_SINIRI`] dışındaki olay düşer: iki
haftada üç kattan büyük değişim kontrolün sıfıra yakın önce düzeyinden gelir (gerçek veride olayların ~%1'i;
SS25'te `oran` 61 olan tek olay zincir payını 0,23'ten 0,04'e çekiyordu). `kontrol=False` kontrolsüz
önce/sonra farkıdır (yalnız testte).

**Havuz.** Alt kategori payı olayların toplamından (oranların oranı; olaylar B'nin tabanı ve doz değişimiyle
tartılır, küçük eşli olaylar payı sürüklemez). `olay_sayisi < en_az_olay` olan (olayı hiç olmayan dahil) alt
kategori zincirin bütün olaylarından aynı yolla havuzlanan payı alır (`kaynak="zincir"`). Pay [0, 1]'dedir.

**Bilinen eğilimler** (gerçek paya göre hata Görev 6'da): A'nın önce penceresi bedenleri kırılırken geçer
(`stoklu` = herhangi bir beden stoklu), `r` A'nın tam talebinin altındadır (pay yukarı); `λ̂` stoklu günlerin
satışından gelir, ikameyle aldığı talebi de taşır (U biraz büyük, pay biraz aşağı: oyuncakta 0,30 → 0,27–0,29).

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
LAMBDA_GUN = (28, 90)       # boş option'ın talebi: son 28 günün stoklu hızı, yetmezse son 90 günün
LAMBDA_EN_AZ = 3
KARARLI_TOLERANS = 0.0      # kararlı eşin stoklu olmadığı gün payı (ölçülen günlerin; 0: hiç)
ORAN_SINIRI = 3.0           # kontrol oranı bu kat dışındaysa olay düşer (modül notu, "Kontrol")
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
    """Bir olay kümesinden pay (modül notu, "Kararlı eşler"), [0, 1]'de; ölçülebilir olay yoksa NaN.
    `Σ artis = pay × Σ b(pay)` denkleminin [0, 1]'deki ilk kökü (ızgara + ikiye bölme; sabit nokta
    yinelemesi çok boşluklu grupta salınır); artış yoksa 0, kök yoksa 1. `duzelt=False`: `x = U ÷ S` ve
    `1 + pay × x_önce = 1` (geçen talebin stoklu satışa kattığı pay yok sayılır; yalnız tanı)."""
    if len(e) == 0:
        return float("nan")
    a = float(e["artis"].sum())
    taban = (e["n_sonra"] * e["kararli_once"] * e["oran"]).to_numpy(float)
    u0, s0 = e["kayip_once"].to_numpy(float), e["grup_once"].to_numpy(float)
    u1 = (e["kayip_sonra"] + e["hiz"] * e["oran"]).to_numpy(float)        # A'nın talebi artık geçiyor
    s1 = e["es_sonra"].to_numpy(float)

    def oranla(u, s, p):
        payda = np.maximum(s - p * u, TABAN_PAYI * s)
        return np.divide(u, payda, out=np.zeros_like(u), where=payda > 0)

    def b(p):
        q = p if duzelt else 0.0
        x0, x1 = oranla(u0, s0, q), oranla(u1, s1, q)
        return float((taban * (x1 - x0) / (1 + q * x0)).sum())

    if b(0.0) <= 0:
        return float("nan")
    if a <= 0:
        return 0.0

    def f(p):
        return a - p * b(p)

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
    kayip_p: np.ndarray        # (çift, gün) çiftin tahmini karşılanmayan talebi (boşken λ̂)
    kayip_g: np.ndarray        # (grup, gün) grubun boş option'larının tahmini karşılanmayan talebi (U)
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
    lam_hat = np.zeros((len(cift), D))
    for w in sorted(LAMBDA_GUN, reverse=True):                     # kısa pencere yeterse o yazılır
        son, bas = np.arange(D), np.maximum(np.arange(D) - w, 0)                 # [d − w, d − 1]
        n_l = cn[:, son] - cn[:, bas]
        lam_w = np.divide(cs[:, son] - cs[:, bas], n_l, out=np.zeros_like(n_l), where=n_l >= LAMBDA_EN_AZ)
        lam_hat = np.where(n_l >= LAMBDA_EN_AZ, lam_w, lam_hat)
    kayip_p = np.where(durum == _KOD["bos"], lam_hat,
                       np.where(durum == _KOD["tukenen"], np.maximum(lam_hat - satis_p, 0.0), 0.0))
    kayip_g = np.zeros((G, D))
    np.add.at(kayip_g, cift["g"].to_numpy(), kayip_p)

    return Panel(g0, D, cift, gruplar, durum, satis_p, satis_g, kayip_p, kayip_g, kontrol_g, magaza_g,
                 zincir_g)


def olay_tablosu(olaylar: pd.DataFrame, satis: pd.DataFrame, *, kontrol: bool = True) -> pd.DataFrame:
    """Olay başına ölçüler (tanı için de): `magaza_id, option_id, alt_kategori, fiyat_segmenti, gun` (d0),
    `n_once, n_sonra, hiz` (r), `es_once, es_sonra` (bütün eşler), `kararli_say, kararli_once, kararli_sonra`
    (kararlı eşler), `grup_once` (S), `kayip_once, kayip_sonra` (A dışı U), `oran`, `artis, beklenen`.
    Yalnız ölçülebilir olaylar (modül notu, "Olay"); sıra `gun, magaza_id, option_id`."""
    pn = panel(olaylar, satis)
    p_, d0 = np.nonzero((pn.durum[:, 1:] == _KOD["tukenen"]) & (pn.durum[:, :-1] == _KOD["stoklu"]))
    d0 = d0 + 1
    on_gun, on_ic = _pencere(d0, np.arange(-ONCE_GUN, 0), pn.D)
    on = on_ic & (pn.durum[p_[:, None], on_gun] == _KOD["stoklu"])
    son_gun, son_ic = _pencere(d0, np.arange(1, SONRA_GUN + 1), pn.D)
    son = son_ic & (pn.durum[p_[:, None], son_gun] == _KOD["bos"])
    son = np.cumprod(son, axis=1).astype(bool)                     # d0+1'den kesintisiz
    return olcu(pn, p_, d0, on, on_gun, son, son_gun, kontrol=kontrol)


def _kararli_esler(pn: Panel, p_: np.ndarray, g_: np.ndarray, on: np.ndarray, on_gun: np.ndarray,
                   son: np.ndarray, son_gun: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Olay başına kararlı eşlerin (grubun A dışındaki, iki pencerenin ölçülen günlerinin hepsinde `stoklu`
    option'ları; `KARARLI_TOLERANS` kadar gün eksiği hoş görülür) sayısı ve önce/sonra satış toplamı."""
    sira = np.argsort(pn.cift["g"].to_numpy(), kind="stable")
    gs = pn.cift["g"].to_numpy()[sira]
    bas = np.searchsorted(gs, g_, side="left")
    say = np.searchsorted(gs, g_, side="right") - bas
    olay = np.repeat(np.arange(len(p_)), say)
    es = sira[np.repeat(bas, say) + np.arange(say.sum()) - np.repeat(np.cumsum(say) - say, say)]
    k = es != p_[olay]
    olay, es = olay[k], es[k]
    eksik_on = ((pn.durum[es[:, None], on_gun[olay]] != _KOD["stoklu"]) & on[olay]).sum(axis=1)
    eksik_son = ((pn.durum[es[:, None], son_gun[olay]] != _KOD["stoklu"]) & son[olay]).sum(axis=1)
    olcu_gun = on[olay].sum(axis=1) + son[olay].sum(axis=1)
    kararli = (eksik_on + eksik_son) <= np.floor(KARARLI_TOLERANS * olcu_gun)
    s_on = (pn.satis_p[es[:, None], on_gun[olay]] * on[olay]).sum(axis=1) * kararli
    s_son = (pn.satis_p[es[:, None], son_gun[olay]] * son[olay]).sum(axis=1) * kararli
    n = len(p_)
    return (np.bincount(olay, weights=kararli, minlength=n).astype(np.int64),
            np.bincount(olay, weights=s_on, minlength=n), np.bincount(olay, weights=s_son, minlength=n))


def _pencere(d0: np.ndarray, ofset: np.ndarray, D: int) -> tuple[np.ndarray, np.ndarray]:
    gun = d0[:, None] + ofset[None, :]
    return np.clip(gun, 0, D - 1), (gun >= 0) & (gun < D)


def olcu(pn: Panel, p_: np.ndarray, d0: np.ndarray, on: np.ndarray, on_gun: np.ndarray, son: np.ndarray,
         son_gun: np.ndarray, *, kontrol: bool = True) -> pd.DataFrame:
    """Seçilmiş olaylar ve pencere maskeleri için olay ölçüleri (`olay_tablosu`; plasebo tanısı da bunu
    çağırır). `son` günlerinde A'nın satışı ve karşılanmayan talebi eşlerden düşülür (plasebo: A stoklu
    kalır)."""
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
    kayip_once = once(pn.kayip_g, g_) - once(pn.kayip_p, p_)
    kayip_sonra = sonra(pn.kayip_g, g_) - sonra(pn.kayip_p, p_)
    k_say, k_on, k_son = _kararli_esler(pn, p_, g_, on, on_gun, son, son_gun)
    tut = (n_on >= ONCE_EN_AZ) & (n_son >= SONRA_EN_AZ) & (k_say > 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        k_on, k_son = k_on / n_on, k_son / n_son
        tut &= (k_on > 0) & (es_sonra > 0)
        if kontrol:
            c_on, c_son = once(pn.kontrol_g, g_), sonra(pn.kontrol_g, g_)
            m_on, m_son = once(pn.magaza_g, g_), sonra(pn.magaza_g, g_)
            z_on, z_son = once(pn.zincir_g, g_), sonra(pn.zincir_g, g_)
            oran = (c_son / c_on) * (m_son / m_on) / (z_son / z_on)
            tut &= (c_on > 0) & (c_son > 0) & (m_on > 0) & (m_son > 0) & (z_on > 0) & (z_son > 0)
            tut &= (oran >= 1 / ORAN_SINIRI) & (oran <= ORAN_SINIRI)
        else:
            oran = np.ones(len(p_))
    c = pn.cift.iloc[p_[tut]]
    e = pd.DataFrame({
        "magaza_id": c["m"].to_numpy(), "option_id": c["o"].to_numpy(),
        "alt_kategori": c["ak"].to_numpy(), "fiyat_segmenti": c["fs"].to_numpy(),
        "gun": pn.g0 + pd.to_timedelta(d0[tut], unit="D"),
        "n_once": n_on[tut].astype(np.int64), "n_sonra": n_son[tut].astype(np.int64),
        "hiz": hiz[tut], "es_once": es_once[tut], "es_sonra": es_sonra[tut],
        "kararli_say": k_say[tut], "kararli_once": k_on[tut], "kararli_sonra": k_son[tut],
        "grup_once": grup_once[tut], "kayip_once": kayip_once[tut], "kayip_sonra": kayip_sonra[tut],
        "oran": oran[tut]})
    n = e["n_sonra"]
    e["artis"] = n * (e["kararli_sonra"] - e["kararli_once"] * e["oran"])
    e["beklenen"] = n * e["hiz"] * e["oran"]                       # A'nın o günlerdeki talebi (tanı)
    return e.sort_values(["gun", "magaza_id", "option_id"]).reset_index(drop=True)

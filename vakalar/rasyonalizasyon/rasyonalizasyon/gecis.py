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
bittiği gün). `d0` yarım gündür, iki pencereye de girmez. Olay her line'dan olabilir (mekanizma aynı; gerçek
veride olayların ~%28'i Basic, ~%14'ü NOS, ~%2–3'ü Outlet).

- *Önce*: `d0 − ONCE_GUN .. d0 − 1` içinde A'nın `stoklu` olduğu günler (en az `ONCE_EN_AZ`).
- *Sonra*: `d0 + 1`'den A `bos` kaldıkça süren kesintisiz günler, en çok `SONRA_GUN` (en az `SONRA_EN_AZ`).
- *Kararlı eşler* (B): iki pencerenin ölçülen günlerinin hepsinde `stoklu` eşler (`KARARLI_TOLERANS` = 0;
  gerçek veride pencereleri yeten olayların %74–76'sında en az bir kararlı eş var, ortalama 5,6–5,9; %10 gün
  hoşgörüsü olayı %3–4 artırıp zincir payını 0,01'den az oynatıyordu). Dengeli kontrolde öbür mağazada kararlı
  kopyası olmayan eş de düşer; kararlı eşi kalmayan olay düşer. Satış farkı yalnız B'den okunur.

**Fark ve doz.** B'nin her option'ı motorun kuralıyla `λ_j × (1 + pay × x)` satar; `x = U ÷ Λ_stoklu` grubun
karşılanmayan talebinin stoklu talebe oranı. Stoklu satışlar, `λ̂` (boş option'ın talebi: son 28 günün stoklu
gün hızı, en az `LAMBDA_EN_AZ` gün, yetmezse son 90 günün, o da yoksa 0) ve `r` (A'nın önce penceresindeki
stoklu gün hızı) aynı `(1 + pay × x)` ile şişmiş ölçülür. Önce penceresinde bu şişmeler sadeleşir:
`x_önce = U_önce ÷ S_önce` (S grubun satışı). Sonra penceresinde `λ̂` ve `r` önce ölçüldüğünden `÷ (1 + pay ×
x_önce)` ile arındırılır, A'nın talebi `U`'ya eklenir (`r × g`), stoklu talep `S − pay × U`:

    sis   = 1 + pay × x_önce;   g = λ eğilimi (Kontrol)
    x_son = Ũ ÷ (S_sonra − pay × Ũ),   Ũ = (U_sonra + r × g) ÷ sis
    artis = n_sonra × (B_sonra − B_önce × g)
    b     = n_sonra × B_önce × g × (x_son − x_önce) ÷ sis                       # B_önce ÷ sis = Λ_B

ve `Σ artis(pay) = pay × Σ b(pay)` (Ruling R10) [0, 1]'de çözülür. Öbür eşlerin boşalıp dolması `U`'yu ve
stoklu talebi değiştirir; ikisi de dozdadır (ilk sürümün `q` düzeltmesi bunun özel hâli).

**Kontrol** (`kontrol=True`, "dengeli"; fix round 1). Her kararlı eş j için j'nin *öbür* mağazalarda, olayın
iki penceresinin ölçülen her gününde `stoklu` olduğu kopyalarının satış oranı `r_j = C_sonra ÷ C_önce`
(aynı option, aynı günler: giren ve çıkan yok); `oran = Σ_j B_önce,j × r_j ÷ Σ_j B_önce,j × mağaza çarpanı`.
Eş eş tartmak gerekir: kopyaları toplamak, kararlı kopyası çok olan (genç, yükselen) option'ları ağır basar.
Mağaza çarpanı = mağazanın bu grup dışı satış oranı ÷ öbür mağazaların *segment dışı* satış oranı (benzer
benzerle). Sayım oranlarının paydası küçükse oran yukarı kayar, `E[X1 ÷ X0] ≈ (μ1 ÷ μ0)(1 + 1 ÷ μ0)`
(Poisson, ikinci derece) ile düzeltilir. `g(pay) = oran × (1 + pay × x_kopya,önce) ÷ (1 + pay × x_kopya,sonra)`:
kopyaların satışı kendi mağazalarındaki geçişi de taşır; A zincir genelinde birlikte tükendiğinde (gerçek
veride A'nın öbür mağaza kopyalarının stoklu payı olay boyunca 0,70'ten 0,54'e iner) kontrol de A'nın
talebini alır, bu çarpan onu arındırır. `oran` [1/`ORAN_SINIRI`, `ORAN_SINIRI`] dışındaki olay düşer (sıfıra
yakın payda; SS25'te `oran` 61 olan tek olay zincir payını 0,23'ten 0,04'e çekiyordu). "toplam" ilk sürümün
segment toplamı kontrolüdür (giren yeni option'ları ve çıkanları içerir; gerçek veride plasebosu −0,15–−0,16;
yalnız tanı); `kontrol=False` kontrolsüz önce/sonra farkı (yalnız testte). `oran_toplam` tanı sütunudur.

**Plasebo** (`plasebo_tablosu`, `plasebo_orani`, `plasebo_artigi`). A'nın `d0 − ONCE_GUN .. d0 + SONRA_GUN`
her gününde `stoklu` olduğu pencereler (`d0` `PLASEBO_ADIM` günde bir, en çok `PLASEBO_EN_COK` tohumlu
örneklem), olaylarla aynı `olcu` yolundan. `plasebo_orani = Σ artis ÷ Σ n r oran`: kararlı sepetin kontrole
göre kayması, A'nın talebi biriminde; gerçek değeri 0. `plasebo_artigi(e, pay)`: öbür option'ların boşalıp
dolmasının beklenen etkisini de düşen model artığı.

**Havuz.** Alt kategori payı olayların toplamından (oranların oranı; olaylar B'nin tabanı ve doz değişimiyle
tartılır). `olay_sayisi < en_az_olay` olan (olayı hiç olmayan dahil) alt kategori zincirin bütün olaylarından
aynı yolla havuzlanan payı alır (`kaynak="zincir"`). Pay [0, 1]'dedir.

**Bilinen eğilimler** (gerçek paya göre hata Görev 6'da). Oyuncakta (pay 0,30): yaşam eğrisi olmadan havuzlanmış
kestirim 0,28–0,32; option'ların zincirde girip yaşla tepe çizdiği akışta 0,23–0,32 (`λ̂` son 28 günün hızı,
eğride talebi geriden izler); zincir çapında tükenme dalgalarında 0,26–0,29. A'nın önce penceresi bedenleri
kırılırken geçer (`stoklu` = herhangi bir beden stoklu), `r` A'nın tam talebinin altındadır (pay yukarı).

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
DENGELI_BLOK = 2_000_000    # dengeli kontrolde bir seferde işlenen (olay, eş, kopya) sayısı (bellek)
PLASEBO_ADIM = 7            # plasebo pencerelerinin `d0` adımı (gün)
PLASEBO_EN_COK = 20_000     # plasebo pencere sayısı üst sınırı (tohumlu örneklem; dengeli kontrol pahalı)
TABAN_PAYI = 0.05          # S − pay × U en az S'nin bu kadarı (çok boşluklu grupta q patlamasın)

SUTUNLAR = ["alt_kategori", "pay", "olay_sayisi", "kaynak"]
_KOD = {"stoklu": 0, "tukenen": 1, "bos": 2}
_YOK = -1


def gecis_payi(olaylar: pd.DataFrame, satis: pd.DataFrame, en_az_olay: int = GECIS_EN_AZ_OLAY,
               *, kontrol: bool | str = True) -> pd.DataFrame:
    """Alt kategori başına geçiş payı: `alt_kategori, pay, olay_sayisi, kaynak` (`kaynak` "alt_kategori" ya
    da "zincir"; sıra `alt_kategori`). Satırlar `olaylar` ve `satis`'te görünen her alt kategori için.
    Hiç ölçülebilir olay yoksa `ValueError`."""
    e = olay_tablosu(olaylar, satis, kontrol=kontrol)
    alt = sorted(set(olaylar["alt_kategori"].astype(str)) | set(satis["alt_kategori"].astype(str)))
    return havuzla(e, alt, en_az_olay)


# ---------------------------------------------------------------------------
# Havuz
# ---------------------------------------------------------------------------


def _girdiler(e: pd.DataFrame) -> dict[str, np.ndarray]:
    a = {k: e[k].to_numpy(float) for k in ("n_sonra", "kararli_once", "kararli_sonra", "oran", "kayip_once",
                                         "grup_once", "kayip_sonra", "hiz", "es_sonra", "grup_sonra")}
    for k in ("x_kontrol_once", "x_kontrol_sonra"):
        a[k] = e[k].to_numpy(float) if k in e else np.zeros(len(e))
    a["x0"] = np.divide(a["kayip_once"], a["grup_once"], out=np.zeros(len(e)), where=a["grup_once"] > 0)
    return a


def _oranla(u: np.ndarray, s: np.ndarray, p: float) -> np.ndarray:
    payda = np.maximum(s - p * u, TABAN_PAYI * s)
    return np.divide(u, payda, out=np.zeros_like(u), where=payda > 0)


def _egilim(a: dict[str, np.ndarray], q: float) -> np.ndarray:
    """λ eğilimi `g(pay)`: kontrol oranı, kopyaların kendi gruplarından aldığı geçişten arındırılmış."""
    return a["oran"] * (1 + q * a["x_kontrol_once"]) / (1 + q * a["x_kontrol_sonra"])


def tahmin(e: pd.DataFrame, *, duzelt: bool = True) -> float:
    """Bir olay kümesinden pay (modül notu, "Fark ve doz"), [0, 1]'de; ölçülebilir olay yoksa NaN.
    `Σ artis(pay) = pay × Σ b(pay)` denkleminin [0, 1]'deki ilk kökü (ızgara + ikiye bölme; sabit nokta
    yinelemesi çok boşluklu grupta salınır); `artis(0) ≤ 0` ise 0, kök yoksa 1. `duzelt=False`: bütün
    `1 + pay × x` çarpanları 1 (geçen talebin stoklu satışa, `λ̂`'ya, `r`'ye ve kontrole kattığı pay yok
    sayılır; yalnız tanı)."""
    if len(e) == 0:
        return float("nan")
    a = _girdiler(e)
    n, b0, b1, x0 = a["n_sonra"], a["kararli_once"], a["kararli_sonra"], a["x0"]

    def f(p):
        q = p if duzelt else 0.0
        sis = 1 + q * x0                                   # önce penceresinde stoklu satışın şişmesi
        g = _egilim(a, q)
        u1 = (a["kayip_sonra"] + a["hiz"] * g) / sis        # λ̂ ve r önce ölçüldü: gerçek talep = ölçülen ÷ sis
        x1 = _oranla(u1, a["es_sonra"], q)
        artis = float((n * (b1 - b0 * g)).sum())
        return artis, float((n * b0 * g * (x1 - x0) / sis).sum())

    a0, b_0 = f(0.0)
    if b_0 <= 0:
        return float("nan")
    if a0 <= 0:
        return 0.0

    def h(p):
        art, b = f(p)
        return art - p * b

    izgara = np.linspace(0.0, 1.0, 101)
    k = np.flatnonzero(np.array([h(p) for p in izgara]) <= 0)
    if len(k) == 0:
        return 1.0
    lo, hi = izgara[k[0] - 1], izgara[k[0]]
    for _ in range(50):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if h(m) > 0 else (lo, m)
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
    """Yoğun gün dizileri (gün ekseni `g0`'dan `D` gün). `cift`: option × mağaza çiftleri (bütün line'lar)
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
    zincir_g: np.ndarray       # (grup, gün) öbür mağazaların segment dışı açık mağaza başına satışı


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
    zincir_g = bol(zincir[None, :] - segment[sg] - (magaza[mk] - satis_g))     # öbür mağazalar, segment dışı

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


def olay_tablosu(olaylar: pd.DataFrame, satis: pd.DataFrame, *, kontrol: bool | str = True) -> pd.DataFrame:
    """Olay başına ölçüler (tanı için de): `magaza_id, option_id, alt_kategori, fiyat_segmenti, gun` (d0),
    `n_once, n_sonra, hiz` (r), `es_once, es_sonra` (bütün eşler), `kararli_say, kararli_once, kararli_sonra`
    (kararlı eşler), `grup_once` (S), `kayip_once, kayip_sonra` (A dışı U), `oran` (kontrol), `oran_toplam`
    (segment toplamıyla kontrol; tanı), `artis, beklenen`.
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
                   son: np.ndarray, son_gun: np.ndarray) -> tuple[np.ndarray, ...]:
    """Kararlı (olay, eş çifti) listesi: grubun A dışındaki, iki pencerenin ölçülen günlerinin hepsinde
    `stoklu` option'ları (`KARARLI_TOLERANS` kadar gün eksiği hoş görülür); eşin önce ve sonra satış toplamı."""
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
    olay, es = olay[kararli], es[kararli]
    s_on = (pn.satis_p[es[:, None], on_gun[olay]] * on[olay]).sum(axis=1)
    s_son = (pn.satis_p[es[:, None], son_gun[olay]] * son[olay]).sum(axis=1)
    return olay, es, s_on, s_son


def _dengeli_kontrol(pn: Panel, olay: np.ndarray, es: np.ndarray, on: np.ndarray, on_gun: np.ndarray,
                     son: np.ndarray, son_gun: np.ndarray) -> tuple[np.ndarray, ...]:
    """Her kararlı (olay, eş) için eşin (option'ın) *öbür* mağazalarda, olayın iki penceresinin ölçülen her
    gününde `stoklu` olduğu kopyalarının önce ve sonra satış toplamı (aynı option, aynı günler; giren ve
    çıkan yok) ve kopyaların kendi gruplarındaki dozun (`U ÷ S`, pencere toplamlarından) kopya satışıyla
    tartılı ortalaması, önce ve sonra."""
    kod = pd.factorize(pn.cift["o"], sort=True)[0]
    sira = np.argsort(kod, kind="stable")
    ks = kod[sira]
    bas = np.searchsorted(ks, kod, side="left")
    say = np.searchsorted(ks, kod, side="right") - bas
    grup = pn.cift["g"].to_numpy()
    n = len(es)
    c0, c1, xc0, xc1 = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    kume = np.cumsum(say[es])
    sinir = np.searchsorted(kume, np.arange(DENGELI_BLOK, kume[-1] if n else 0, DENGELI_BLOK))
    for i, j in zip(np.r_[0, sinir], np.r_[sinir, n]):
        s_b = say[es[i:j]]
        if s_b.sum() == 0:
            continue
        t_i = np.repeat(np.arange(i, j), s_b)                     # (olay, eş) sırası
        q = sira[np.repeat(bas[es[i:j]], s_b) + np.arange(s_b.sum()) - np.repeat(np.cumsum(s_b) - s_b, s_b)]
        k = q != es[t_i]
        t_i, q = t_i[k], q[k]
        t_o = olay[t_i]
        m_on, m_son = on[t_o], son[t_o]
        g_on, g_son = on_gun[t_o], son_gun[t_o]
        tamam = (((pn.durum[q[:, None], g_on] == _KOD["stoklu"]) | ~m_on).all(axis=1)
                 & ((pn.durum[q[:, None], g_son] == _KOD["stoklu"]) | ~m_son).all(axis=1))
        t_i, q, m_on, m_son, g_on, g_son = (a[tamam] for a in (t_i, q, m_on, m_son, g_on, g_son))
        gq = grup[q]
        for c, xc, m_, g_ in ((c0, xc0, m_on, g_on), (c1, xc1, m_son, g_son)):
            sq = (pn.satis_p[q[:, None], g_] * m_).sum(axis=1)
            u_ = (pn.kayip_g[gq[:, None], g_] * m_).sum(axis=1)
            s_ = (pn.satis_g[gq[:, None], g_] * m_).sum(axis=1)
            xq = np.divide(u_, s_, out=np.zeros_like(u_), where=s_ > 0)
            c += np.bincount(t_i, weights=sq, minlength=n)
            xc += np.bincount(t_i, weights=sq * xq, minlength=n)
    with np.errstate(invalid="ignore", divide="ignore"):
        return c0, c1, np.where(c0 > 0, xc0 / c0, 0.0), np.where(c1 > 0, xc1 / c1, 0.0)


def _pencere(d0: np.ndarray, ofset: np.ndarray, D: int) -> tuple[np.ndarray, np.ndarray]:
    gun = d0[:, None] + ofset[None, :]
    return np.clip(gun, 0, D - 1), (gun >= 0) & (gun < D)


def olcu(pn: Panel, p_: np.ndarray, d0: np.ndarray, on: np.ndarray, on_gun: np.ndarray, son: np.ndarray,
         son_gun: np.ndarray, *, kontrol: bool | str = True) -> pd.DataFrame:
    """Seçilmiş olaylar ve pencere maskeleri için olay ölçüleri (`olay_tablosu` ve `plasebo_tablosu` bunu
    çağırır). `son` günlerinde A'nın satışı ve karşılanmayan talebi eşlerden düşülür (plasebo: A stoklu
    kalır). `kontrol`: True / "dengeli" (her kararlı eşin öbür mağazalardaki kopyaları, eş eş), "toplam"
    (ilk sürümün segment toplamı; yalnız tanı) ya da False (kontrolsüz). `oran_toplam` her durumda tanı
    sütunu."""
    if kontrol is True:
        kontrol = "dengeli"
    if kontrol not in ("dengeli", "toplam", False):
        raise ValueError(f"bilinmeyen kontrol: {kontrol!r}")
    N = len(p_)
    g_ = pn.cift["g"].to_numpy()[p_]
    n_on, n_son = on.sum(axis=1), son.sum(axis=1)

    def ort(a, satir, gun, m, n):
        with np.errstate(invalid="ignore", divide="ignore"):
            return (a[satir[:, None], gun] * m).sum(axis=1) / n

    def once(a, satir):
        return ort(a, satir, on_gun, on, n_on)

    def sonra(a, satir):
        return ort(a, satir, son_gun, son, n_son)

    def topla(olay, w):
        return np.bincount(olay, weights=w, minlength=N)

    hiz = once(pn.satis_p, p_)
    grup_once = once(pn.satis_g, g_)
    es_once = grup_once - hiz
    grup_sonra = sonra(pn.satis_g, g_)
    es_sonra = grup_sonra - sonra(pn.satis_p, p_)
    kayip_once = once(pn.kayip_g, g_) - once(pn.kayip_p, p_)
    kayip_sonra = sonra(pn.kayip_g, g_) - sonra(pn.kayip_p, p_)
    k_olay, k_es, k_s0, k_s1 = _kararli_esler(pn, p_, g_, on, on_gun, son, son_gun)
    with np.errstate(invalid="ignore", divide="ignore"):
        m_on, m_son = once(pn.magaza_g, g_), sonra(pn.magaza_g, g_)
        z_on, z_son = once(pn.zincir_g, g_), sonra(pn.zincir_g, g_)
        # Sayım oranı X1 ÷ X0'ın beklentisi ≈ (μ1 ÷ μ0)(1 + 1 ÷ μ0) (Poisson, ikinci derece): paydası küçük
        # sayımda oran yukarı kayar; mağaza ve kopya oranları bölünerek düzeltilir (modül notu, "Kontrol").
        magaza_carpani = (m_son / m_on) / (1 + 1 / (m_on * n_on)) / (z_son / z_on)
        t_on, t_son = once(pn.kontrol_g, g_), sonra(pn.kontrol_g, g_)
        oran_toplam = (t_son / t_on) * magaza_carpani
        x_k0, x_k1 = np.zeros(N), np.zeros(N)
        if kontrol == "dengeli":
            c0, c1, xc0, xc1 = _dengeli_kontrol(pn, k_olay, k_es, on, on_gun, son, son_gun)
            var = c0 > 0                                            # öbür mağazada kararlı kopyası olan eş
            k_olay, k_s0, k_s1, c0, c1, xc0, xc1 = (a[var] for a in (k_olay, k_s0, k_s1, c0, c1, xc0, xc1))
            r = (c1 / n_son[k_olay]) / (c0 / n_on[k_olay]) / (1 + 1 / c0)      # eşin kendi eğilimi
            w = topla(k_olay, k_s0)
            oran = topla(k_olay, k_s0 * r) / w * magaza_carpani
            x_k0, x_k1 = topla(k_olay, k_s0 * xc0) / w, topla(k_olay, k_s0 * xc1) / w
        elif kontrol == "toplam":
            oran = oran_toplam
        else:
            oran = np.ones(N)
        k_say = np.bincount(k_olay, minlength=N).astype(np.int64)
        k_on, k_son = topla(k_olay, k_s0) / n_on, topla(k_olay, k_s1) / n_son
        tut = (n_on >= ONCE_EN_AZ) & (n_son >= SONRA_EN_AZ) & (k_say > 0) & (k_on > 0) & (es_sonra > 0)
        if kontrol:
            tut &= (m_on > 0) & (m_son > 0) & (z_on > 0) & (z_son > 0) & np.isfinite(oran) & (oran > 0)
            tut &= (oran >= 1 / ORAN_SINIRI) & (oran <= ORAN_SINIRI)
    c = pn.cift.iloc[p_[tut]]
    e = pd.DataFrame({
        "magaza_id": c["m"].to_numpy(), "option_id": c["o"].to_numpy(),
        "alt_kategori": c["ak"].to_numpy(), "fiyat_segmenti": c["fs"].to_numpy(),
        "gun": pn.g0 + pd.to_timedelta(d0[tut], unit="D"),
        "n_once": n_on[tut].astype(np.int64), "n_sonra": n_son[tut].astype(np.int64),
        "hiz": hiz[tut], "es_once": es_once[tut], "es_sonra": es_sonra[tut],
        "kararli_say": k_say[tut], "kararli_once": k_on[tut], "kararli_sonra": k_son[tut],
        "grup_once": grup_once[tut], "kayip_once": kayip_once[tut], "kayip_sonra": kayip_sonra[tut],
        "grup_sonra": grup_sonra[tut], "oran": oran[tut], "oran_toplam": oran_toplam[tut],
        "x_kontrol_once": x_k0[tut], "x_kontrol_sonra": x_k1[tut]})
    n = e["n_sonra"]
    e["artis"] = n * (e["kararli_sonra"] - e["kararli_once"] * e["oran"])      # pay = 0'daki artış (tanı)
    e["beklenen"] = n * e["hiz"] * e["oran"]                       # A'nın o günlerdeki talebi (tanı)
    return e.sort_values(["gun", "magaza_id", "option_id"]).reset_index(drop=True)


def plasebo_tablosu(olaylar: pd.DataFrame, satis: pd.DataFrame, *, adim: int = PLASEBO_ADIM,
                    en_cok: int | None = PLASEBO_EN_COK, tohum: int = 0, kontrol: bool | str = True) -> pd.DataFrame:
    """Gerçek etkisi sıfır pencereler (modül notu, "Plasebo"): A'nın `d0 − ONCE_GUN .. d0 + SONRA_GUN`
    günlerinin hepsinde `stoklu` olduğu (çift, d0); `d0` `ONCE_GUN`'den başlayıp `adim` günde bir. Pencere
    sayısı `en_cok`'u aşarsa tohumlu örneklem. Ölçüler `olay_tablosu`'yla aynı yoldan (`olcu`): önce penceresi
    `d0`'dan önceki `ONCE_GUN` gün, sonra penceresi `d0 + 1 .. d0 + SONRA_GUN` (A stoklu kalır)."""
    pn = panel(olaylar, satis)
    W, V = ONCE_GUN, SONRA_GUN
    st = pn.durum == _KOD["stoklu"]
    cs = np.concatenate([np.zeros((st.shape[0], 1)), np.cumsum(st, axis=1)], axis=1)
    d = np.arange(W, pn.D - V, adim)
    p_, i = np.nonzero((cs[:, d + V + 1] - cs[:, d - W]) == W + V + 1)
    d0 = d[i]
    if en_cok is not None and len(p_) > en_cok:
        sec = np.sort(np.random.default_rng(tohum).choice(len(p_), en_cok, replace=False))
        p_, d0 = p_[sec], d0[sec]
    on_gun, on = _pencere(d0, np.arange(-W, 0), pn.D)
    son_gun, son = _pencere(d0, np.arange(1, V + 1), pn.D)
    return olcu(pn, p_, d0, on, on_gun, son, son_gun, kontrol=kontrol)


def plasebo_orani(e: pd.DataFrame) -> float:
    """Kararlı eş sepetinin kontrole göre kayması, A'nın talebi biriminde: `Σ artis ÷ Σ beklenen`
    (işaretli; plasebo penceresinde gerçek değer 0)."""
    return float(e["artis"].sum() / e["beklenen"].sum())


def plasebo_artigi(e: pd.DataFrame, pay: float) -> float:
    """Plasebo pencerelerinde modelin artığı, A'nın talebi biriminde: `Σ n (B_sonra − B_önce × g × (1 + pay ×
    x_sonra) ÷ (1 + pay × x_önce)) ÷ Σ n r g` (A stoklu: `U`'ya A'nın talebi eklenmez, `S` A'nın satışını
    içerir). Verilen `pay`'da model ve kontrol doğruysa ~0; `plasebo_orani`'ndan farkı, öbür option'ların
    boşalıp dolmasının beklenen etkisini de düşmesidir."""
    a = _girdiler(e)
    sis = 1 + pay * a["x0"]
    g = _egilim(a, pay)
    x1 = _oranla(a["kayip_sonra"] / sis, a["grup_sonra"], pay)
    n = a["n_sonra"]
    beklenen = a["kararli_once"] * g * (1 + pay * x1) / sis
    return float((n * (a["kararli_sonra"] - beklenen)).sum() / (n * a["hiz"] * g).sum())

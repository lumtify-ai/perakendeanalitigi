"""Ölçütler: eğri ne kadar yanlış, gerçeğin bileşimi, parasal bedel ne (spec K4, K6, §8 R5/R6).

    dogruluk(egri, e, ...)   dict   birincil: λ0 ağırlıklı WAPE + evre ÷ pencere oranı + haftalık/kuyruk dökümü
    ayristir(egri, e, ...)   dict   ikincil: GERÇEK eğilimin bileşimi (yaşam / mevsim / mağaza-gün / ...), artık yok
    bedel(katki, yan_etki)   dict   para: E3−E1 (manşet), E2a−E1, E2b−E1; yol medyanı ve yön sayısı
    evre_haftalari(...)      Evre   yayımlanan sezon tarihlerinden evre ve pencere haftaları (`EVRELER`)

Ölçüm tarafıdır: `hakem`i (gizli gerçeğin eğilimi) bilerek okur; karar modülleri bunu içe aktaramaz
(`tests/test_sizinti.py`). Saf pandas/numpy; dünyayı ve motoru yüklemez, `Egilim` hazır gelir.

**Ruling B4.** `egri` ve `e` (bir `hakem.Egilim`) alınır; gerçek eğri `hakem.gercek_egri(e, sezon_tipi)`,
ağırlık `e.tablo["lam0"]`dır (karakter dahil; talebin gerçek büyüklüğü). Ayrı ağırlık parametresi yoktur.
`gercek` yalnız aynı `e` için önceden hesaplanmış gerçek eğriyi yeniden kullanmak içindir (ağır).

**Birim ve toplama.** Ölçüm birimi (alt kategori × dalga) grubudur, öğrenmeyle aynı. Gizli gerçeğin τ'su alt
kategori başına bir kez çekilir, dalga boyutu yoktur (F3): dalgalar λ0 ağırlıklı toplanır, `alt` kırılımı
dalgasızdır. Tahmin eğrisi tüketicinin okuma kuralıyla okunur (`markdown.ogrenme`: alt kategori eğrisi, yoksa
üst kategori, yoksa line, yoksa düz 1; son haftanın ötesi son değer).

**WAPE (haftalık oran).** Eğri `carpan(h)` lansmanın 0. haftasına göredir; gerçek eğriyle oranı `c(h) ÷ t(h)`
grubun o haftadaki **talebini** o kadar çarpar. Grup-hafta talebi `w` (λ0) olduğundan
`WAPE = Σ w·|c ÷ t − 1| ÷ Σ w` (= Σ|tahmin − gerçek| ÷ Σ gerçek). **Asimetriktir:** fazla tahmin sınırsız,
eksik tahmin en çok 1 (c = 0) cezalanır; fazla tahmin eden kollara (E1, E2b) karşı kısmen eksik tahmin eden E0'ı
(evre 1 yanlılığı 0,558) hafifçe kayırır. Bu yüzden yanında `simetrik_wape = Σ w·|log(c ÷ t)| ÷ Σ w` verilir
(k kat fazla ve k kat eksik eşit); E0 ile öbür kolların her karşılaştırması ikisini birlikte okumalıdır. Ölçülen hafta: gerçek eğrinin tanımlı olduğu
ve `w > 0` olan hafta; gerçek eğrinin bittiği yerin ötesi ölçülmez (`kapsam`).

**Evre ÷ pencere** (tanı notu §4): evre ve pencerede eğrinin hafta ortalaması, evre ÷ pencere (yarı açık
`[bas, son)` haftalar; `Evre`). Alt kategoriler/dalgalar **pencere λ0'ıyla** toplanır (grubun evre talebi =
pencere talebi × oran): havuz oranı `Σ w_pencere · oran ÷ Σ w_pencere`. `egilim_yanliligi` = tahmin ÷ gerçek.

**Haftalık döküm ve kuyruk (R6).** λ0 ağırlığı geç haftaları hafifletir; bu yüzden `haftalik` her hafta için
**ağırlıksız** sayıları da verir (`n` grup, `medyan` = c÷t medyanı, `ort_mutlak` = ortalama |c÷t − 1|;
yanında ağırlıklı karşılığı ve haftanın ağırlık payı) ve `kuyruk` `kuyruk_hafta` ve sonrasını (grup-hafta
çiftleri üstünde, ağırlıksız) ayrı satır yapar. E2b'nin geç haftalarda E1'in üstüne çıkması bu satırda
görünür, birleşik ölçüde değil.

**Ayrıştırma (ikincil).** `hakem` tablosunda `s_k = gun × Π_(j≤k) bileşen_j` kısmi çarpımları (`s_0 = gun`)
her biri bir "eğri"dir (`gercek_egri(sutun=s_k)`): bileşen `k`'nın **koşullu** eğrisi `eğri_k ÷ eğri_(k-1)`.
Basamaklı oran `R_k` = `s_k` eğrisinin evre ÷ pencere oranı, bileşenin oranı `r_k = R_k ÷ R_(k-1)`, `R_0 = 1`.
Teleskop: `Π r_k = R_6` = gerçek oran, **artık terim yok**; havuzlama `R_k` üstündedir (λ0 ağırlıklı
ortalama), böylece havuz için de tamdır. Sıra `hakem.EGILIM_BILESENLERI`'dir (statik, yaşam, sürüklenme,
mevsim, mağaza-gün, kanibalizasyon); `takvim_gunu` eğilimin dışındadır. `statik` hücre ölçeği ve hücre
bileşimi kaymasıdır (hafta başına sabit hücre kümesinde 1'e yakındır). Her bileşen kendinden öncekilere
koşulludur: ayrık bileşenlerde basamaklar sıradan bağımsızdır, hücreye özgü bileşenlerde sıraya bağlıdır.

**Bu çıktı neyi söyler, neyi söylemez.** Kollar tek bir eğri üretir; yaşam, mevsim ve takvimi birlikte
taşımak zorundadır (vakanın önermesi) ve eğrinin bileşeni yoktur. Bu yüzden bir kolun hatasını bileşenlere
**paylaştırmanın dürüst yolu yok**: bileşenleri kolun kendi eğrisinden türetmek imkânsız, gerçeğin
bileşenlerinden türetmek ise her kola aynı sayıyı verir ve "hata yaşamdadır" sonucunu tanım gereği doğurur.
`ayristir` bu yüzden **gerçeğin eğiliminin neyden oluştuğunu** söyler: `bilesenler` (r_k, çarpımı `gercek`),
`log_pay` (`log r_k ÷ log gerçek`, toplamı 1: düşüşün ne kadarı ürünün kendi eğrisi, ne kadarı mevsim, mağaza-gün
...) ve `yasam_disi` (yaşam ve statik dışındaki bileşenlerin çarpımı: salt yaşam eğrisinin kaçıracağı çarpan).
`bilesenler`, `log_pay`, `yasam_disi` **kola bağlı değildir** (testle sabit); kola bağlı olan yalnız `tahmin` ve
`yanlilik = tahmin ÷ gerçek` sayılarıdır. "Hata yaşam bileşenindedir" türü cümle bu çıktıdan çıkarılamaz.

**WAPE (haftalık oran).** Eğri `carpan(h)` lansmanın 0. haftasına göredir; gerçek eğriyle oranı `c(h) ÷ t(h)`
grubun o haftadaki **talebini** o kadar çarpar. Grup-hafta talebi `w` (λ0) olduğundan
`WAPE = Σ w·|c ÷ t − 1| ÷ Σ w` (= Σ|tahmin − gerçek| ÷ Σ gerçek). Ölçülen hafta: gerçek eğrinin tanımlı olduğu
ve `w > 0` olan hafta; gerçek eğrinin bittiği yerin ötesi ölçülmez (`kapsam`).

**Evre ÷ pencere** (tanı notu §4): evre ve pencerede eğrinin hafta ortalaması, evre ÷ pencere (yarı açık
`[bas, son)` haftalar; `Evre`). Alt kategoriler/dalgalar **pencere λ0'ıyla** toplanır (grubun evre talebi =
pencere talebi × oran): havuz oranı `Σ w_pencere · oran ÷ Σ w_pencere`. `egilim_yanliligi` = tahmin ÷ gerçek.

**Haftalık döküm ve kuyruk (R6).** λ0 ağırlığı geç haftaları hafifletir; bu yüzden `haftalik` her hafta için
**ağırlıksız** sayıları da verir (`n` grup, `medyan` = c÷t medyanı, `ort_mutlak` = ortalama |c÷t − 1|;
yanında ağırlıklı karşılığı ve haftanın ağırlık payı) ve `kuyruk` `kuyruk_hafta` ve sonrasını (grup-hafta
çiftleri üstünde, ağırlıksız) ayrı satır yapar. E2b'nin geç haftalarda E1'in üstüne çıkması bu satırda
görünür, birleşik ölçüde değil.

**Ayrıştırma (ikincil).** `hakem` tablosunda `s_k = gun × Π_(j≤k) bileşen_j` kısmi çarpımları (`s_0 = gun`)
her biri bir "eğri"dir (`gercek_egri(sutun=s_k)`): bileşen `k`'nın **koşullu** eğrisi `eğri_k ÷ eğri_(k-1)`.
Basamaklı oran `R_k` = `s_k` eğrisinin evre ÷ pencere oranı, bileşenin oranı `r_k = R_k ÷ R_(k-1)`, `R_0 = 1`.
Teleskop: `Π r_k = R_6` = gerçek oran, **artık terim yok**; havuzlama `R_k` üstündedir (λ0 ağırlıklı
ortalama), böylece havuz için de tamdır. Sıra `hakem.EGILIM_BILESENLERI`'dir (statik, yaşam, sürüklenme,
mevsim, mağaza-gün, kanibalizasyon); `takvim_gunu` eğilimin dışındadır. `statik` hücre ölçeği ve hücre
bileşimi kaymasıdır (hafta başına sabit hücre kümesinde 1'e yakındır). Her bileşen kendinden öncekilere
koşulludur: ayrık bileşenlerde basamaklar sıradan bağımsızdır, hücreye özgü bileşenlerde sıraya bağlıdır.

Hata: `yanlilik = tahmin ÷ gerçek = tahmin ÷ Π r_k`. Hata bileşenleri `hata`: yaşam kalemi **tahmini yaşam
bileşenine böler** (`tahmin ÷ r_yasam`: eğri bir yaşam eğrisi gibi okunursa ne kadar yanlış), öteki kalemler
`1 ÷ r_k`'dır (hedefte olup eğrinin taşıması gereken ama bu kalemin tek başına taşımadığı pay; mevsim hedefi
yükseltiyorsa hatayı o kadar azaltır). Çarpımları yanlılığa **tam** eşittir. Tanı notunun "hatanın tamamı yaşam
bileşeninde" okuması buradan çıkar: öteki kalemler 1'e yakınsa hata yaşam kaleminde toplanmıştır.

**Bedel.** Para ızgarası `KOLLAR = (E1, E2a, E2b, E3)` koşar (R5). Girdi `{kol: {yol: opt'un sezon katkısı}}`
(bir sezon için). Manşet `e3_eksi_e1` ("eğriyi yanlış okumanın bedeli"), düzeltmenin getirisi `e2a_eksi_e1` ve
`e2b_eksi_e1`; her biri yol farklarının medyanı ve kaç yolun medyanla aynı işaretli olduğu. Test dışı option'lara
akan ciro (YAN ETKİ, K6/markdown R31) **aynı yapıda ama ayrı anahtarda** döner, manşetin hiçbir yerine girmez.
"""

import math
from dataclasses import dataclass, replace
from typing import NamedTuple

import numpy as np
import pandas as pd
from markdown import sabitler as markdown_sabitler

from yasam_egrisi import hakem

KOLLAR = ("E1", "E2a", "E2b", "E3")
# Spec R6: E2b'nin E1'in üstüne çıktığı geç sezon bölgesi (hafta 20: 1,124)
KUYRUK_HAFTASI = 20
# Ölçülen iki test sezonunda dalga başına yayımlanan tarihler (`sezon` tablosu: lansman, indirim, çıkış)
SEZON_TARIHLERI = {
    "AW24": {1: ("2024-08-19", "2025-01-02", "2025-02-24"), 2: ("2024-09-23", "2025-01-02", "2025-02-24"),
             3: ("2024-10-28", "2025-01-02", "2025-02-24")},
    "SS25": {1: ("2025-02-10", "2025-06-30", "2025-08-25"), 2: ("2025-03-17", "2025-06-30", "2025-08-25"),
             3: ("2025-04-21", "2025-06-30", "2025-08-25")},
}
KARAR_HAFTA_ONCE = 3        # karar: indirimin pazartesisinden 3 hafta önce (AW24: 9 Aralık 2024, tanı notu)
PENCERE_HAFTA = 4           # pencere: karardan önceki 28 gün
BILESEN_SIRASI = hakem.EGILIM_BILESENLERI
UYUM_RTOL = 1e-9            # bileşenlerin çarpımı ile `lam0_egilim` arasındaki izinli göreli fark
_YASAM = "yasam"


class Evre(NamedTuple):
    """Lansmandan hafta cinsinden yarı açık `[bas, son)` aralıklar: karar öncesi hız penceresi, evre 1
    (tam fiyat), evre 2 (indirim)."""

    pencere: tuple[int, int]
    evre1: tuple[int, int]
    evre2: tuple[int, int]


def evre_haftalari(lansman, indirim, cikis, karar=None) -> Evre:
    """Yayımlanan tarihlerden evre ve pencere haftaları (tanı notu §4; AW24 dalga 1 için `karar` 9 Aralık).

    `a = (karar − lansman) ÷ 7` (tam hafta): pencere `[a−4, a)`, evre 1 `[a+1, ⌊indirim ÷ 7⌋)`, evre 2
    `[⌈indirim ÷ 7⌉, ⌈çıkış ÷ 7⌉)`; indirimin başladığı kısmi hafta (hem tam fiyat hem indirim) hiçbir evreye
    girmez. `karar` verilmezse indirimin pazartesisinden 3 hafta önce."""
    lansman, indirim, cikis = (pd.Timestamp(x) for x in (lansman, indirim, cikis))
    karar = pd.Timestamp(karar) if karar is not None else (
        indirim - pd.Timedelta(days=int(indirim.weekday()) + 7 * KARAR_HAFTA_ONCE))
    a = (karar - lansman).days // 7
    ind, cik = (indirim - lansman).days, (cikis - lansman).days
    return Evre(pencere=(a - PENCERE_HAFTA, a), evre1=(a + 1, ind // 7), evre2=(-(-ind // 7), -(-cik // 7)))


EVRELER = {sezon: {dalga: evre_haftalari(*tarih) for dalga, tarih in dalgalar.items()}
           for sezon, dalgalar in SEZON_TARIHLERI.items()}


# ---------------------------------------------------------------------------
# Ortak: gruplar, eğri okuma, havuzlama
# ---------------------------------------------------------------------------


def _zincirler(egri: pd.DataFrame) -> dict[tuple[str, str, int], np.ndarray]:
    """`(düzey, grup, dalga) → hafta sırasıyla eğri dizisi`."""
    if egri.empty:
        return {}
    s = egri.sort_values("hafta")
    return {(d, str(g), int(dl)): x["carpan"].to_numpy(dtype=float)
            for (d, g, dl), x in s.groupby(["duzey", "grup", "dalga"], sort=False)}


def _oku(zincir: dict, alt: str, ust: str, dalga: int) -> np.ndarray:
    """Tüketicinin yedek zinciri (`Ogrenilen.yasam_egrisi`): alt kategori, üst kategori, line, düz 1."""
    for duzey, grup in (("alt_kategori", alt), ("ust_kategori", ust), ("line", markdown_sabitler.LINE)):
        d = zincir.get((duzey, str(grup), int(dalga)))
        if d is not None:
            return d
    return np.ones(1)


def _hafta_ort(seri: np.ndarray, aralik: tuple[int, int]) -> float:
    """`[bas, son)` haftalarında eğri ortalaması; son haftanın ötesi son değer (`yasam_orani`)."""
    bas, son = aralik
    if son <= bas:
        raise ValueError(f"boş evre aralığı {aralik}")
    return float(np.mean(seri[np.clip(np.arange(bas, son), 0, len(seri) - 1)]))


def _orani(seri: np.ndarray, evre: Evre) -> tuple[float, float]:
    pencere = _hafta_ort(seri, evre.pencere)
    return _hafta_ort(seri, evre.evre1) / pencere, _hafta_ort(seri, evre.evre2) / pencere


@dataclass(frozen=True)
class _Grup:
    alt: str
    ust: str
    dalga: int
    w: np.ndarray          # grup-hafta λ0 (hafta 0..T-1; yoksa 0)
    evre: Evre
    t: np.ndarray          # gerçek eğri
    c: np.ndarray          # tahmin eğrisi (tüketicinin okuduğu)

    @property
    def pencere_agirligi(self) -> float:
        return float(self.w[self.evre.pencere[0]:self.evre.pencere[1]].sum())


def _evreler(e: hakem.Egilim, evreler: dict | None) -> dict:
    if evreler is not None:
        return evreler
    sezon = e.bilgi.get("sezon")
    if sezon not in EVRELER:
        raise ValueError(f"evre haftaları tanımsız: sezon {sezon!r}; `evreler` verin ({sorted(EVRELER)} yerleşik)")
    return EVRELER[sezon]


def _agirliklar(e: hakem.Egilim) -> dict[tuple[str, str, int], np.ndarray]:
    t = e.tablo
    y = (t.assign(alt_kategori=t["alt_kategori"].astype(str), ust_kategori=t["ust_kategori"].astype(str))
         .groupby(["alt_kategori", "ust_kategori", "dalga", "hafta"], observed=True)["lam0"].sum())
    cikti = {}
    for (alt, ust, dalga), s in y.groupby(level=[0, 1, 2], observed=True):
        w = np.zeros(int(s.index.get_level_values(3).max()) + 1)
        w[s.index.get_level_values(3).to_numpy()] = s.to_numpy()
        cikti[(alt, ust, int(dalga))] = w
    return cikti


def _gruplar(egri: pd.DataFrame, e: hakem.Egilim, evreler: dict | None, gercek: pd.DataFrame | None) -> list[_Grup]:
    sezon = e.bilgi.get("sezon", "")
    evre_tablosu = _evreler(e, evreler)
    gercek = gercek if gercek is not None else hakem.gercek_egri(e, sezon[:2])
    t_zincir, c_zincir = _zincirler(gercek), _zincirler(egri)
    gruplar = []
    for (alt, ust, dalga), w in sorted(_agirliklar(e).items()):
        if dalga not in evre_tablosu:
            raise ValueError(f"evre tanımsız: dalga {dalga} (tanımlı: {sorted(evre_tablosu)})")
        gruplar.append(_Grup(alt, ust, dalga, w, evre_tablosu[dalga],
                             _oku(t_zincir, alt, ust, dalga), _oku(c_zincir, alt, ust, dalga)))
    return gruplar


def _havuz_orani(gruplar: list[_Grup], seriler: list[np.ndarray]) -> tuple[float, float] | None:
    """Pencere λ0 ağırlıklı havuz oranı (evre 1, evre 2); pencerede talebi olmayan grup oransızdır."""
    pay, payda = np.zeros(2), 0.0
    for g, s in zip(gruplar, seriler):
        if g.pencere_agirligi > 0:
            pay += g.pencere_agirligi * np.array(_orani(s, g.evre))
            payda += g.pencere_agirligi
    return None if payda == 0 else (float(pay[0] / payda), float(pay[1] / payda))


# ---------------------------------------------------------------------------
# Doğruluk
# ---------------------------------------------------------------------------


def _ayri_ve_havuz(gruplar: list[_Grup]) -> dict:
    """Bir grup kümesi için WAPE ve evre sayıları (dalgalar bu kümede toplanır)."""
    pay = log_pay = olculen = toplam = 0.0
    for g in gruplar:
        n = min(len(g.t), len(g.w))
        w = g.w[:n]
        h = np.arange(n)
        oran = g.c[np.clip(h, 0, len(g.c) - 1)] / g.t[:n]
        pay += float((w * np.abs(oran - 1)).sum())
        log_pay += float((w * np.abs(np.log(oran))).sum())
        olculen += float(w.sum())
        toplam += float(g.w.sum())
    sonuc = {"wape": pay / olculen if olculen > 0 else None,
              "simetrik_wape": log_pay / olculen if olculen > 0 else None, "lam0": toplam}
    t = _havuz_orani(gruplar, [g.t for g in gruplar])
    c = _havuz_orani(gruplar, [g.c for g in gruplar])
    for i, ad in enumerate(("evre1_pencere", "evre2_pencere")):
        sonuc[ad] = {"tahmin": None if c is None else c[i], "gercek": None if t is None else t[i]}
    sonuc["egilim_yanliligi"] = {ad: None if c is None else c[i] / t[i]
                                 for i, ad in enumerate(("evre1", "evre2"))}
    return sonuc


def _haftalik(gruplar: list[_Grup], kuyruk_hafta: int) -> tuple[dict, dict, float, float]:
    """Hafta başına ağırlıksız döküm, kuyruk satırı, ölçülen ve toplam ağırlık."""
    kayit = []                                # (hafta, c÷t, w)
    toplam = 0.0
    for g in gruplar:
        toplam += float(g.w.sum())
        for h in range(min(len(g.t), len(g.w))):
            if g.w[h] > 0:
                kayit.append((h, float(g.c[min(h, len(g.c) - 1)] / g.t[h]), float(g.w[h])))
    if not kayit:
        return {}, {"baslangic": kuyruk_hafta, "n": 0}, 0.0, toplam
    k = pd.DataFrame(kayit, columns=["hafta", "oran", "w"])
    k["mutlak"] = (k["oran"] - 1).abs()
    olculen = float(k["w"].sum())

    def ozet(x: pd.DataFrame) -> dict:
        return {"n": int(len(x)), "medyan": float(x["oran"].median()), "ort_mutlak": float(x["mutlak"].mean()),
                "agirlikli_mutlak": float((x["w"] * x["mutlak"]).sum() / x["w"].sum()),
                "agirlik_payi": float(x["w"].sum() / toplam)}

    haftalik = {int(h): ozet(x) for h, x in k.groupby("hafta")}
    kuyruk = k[k["hafta"] >= kuyruk_hafta]
    kuyruk_ozeti = {"baslangic": int(kuyruk_hafta), **(ozet(kuyruk) if len(kuyruk) else {"n": 0})}
    return haftalik, kuyruk_ozeti, olculen, toplam


def dogruluk(egri: pd.DataFrame, e: hakem.Egilim, evreler: dict | None = None,
             kuyruk_hafta: int = KUYRUK_HAFTASI, gercek: pd.DataFrame | None = None) -> dict:
    """Bir eğri kolunun doğruluğu (modül notu). `egri`: `Ogrenilen.yasam` şemasında tablo; `e`: `hakem.egilim`.

    Anahtarlar (hepsi düz Python sayısı/sözlüğü): `wape`, `evre1_pencere` / `evre2_pencere`
    (`{tahmin, gercek}`), `egilim_yanliligi` (`{evre1, evre2}` tahmin ÷ gerçek), `lam0` (kümenin toplam λ0'ı), `agirlik` (`alt` satırlarında λ0 payı),
    `alt` (alt kategori → aynı anahtarlar, dalgalar toplanmış), `haftalik` (hafta → ağırlıksız döküm),
    `kuyruk` (`kuyruk_hafta` ve sonrası, ağırlıksız) ve `kapsam` (`olculen_agirlik_payi`)."""
    gruplar = _gruplar(egri, e, evreler, gercek)
    toplu = _ayri_ve_havuz(gruplar)
    alt = {}
    toplam_w = toplu["lam0"]
    for ad in sorted({g.alt for g in gruplar}):
        o = _ayri_ve_havuz([g for g in gruplar if g.alt == ad])
        o["agirlik"] = o["lam0"] / toplam_w
        alt[ad] = o
    haftalik, kuyruk, olculen, toplam = _haftalik(gruplar, kuyruk_hafta)
    return {**toplu, "alt": alt, "haftalik": haftalik, "kuyruk": kuyruk,
            "kapsam": {"olculen_agirlik_payi": olculen / toplam if toplam > 0 else None}}


# ---------------------------------------------------------------------------
# Ayrıştırma
# ---------------------------------------------------------------------------


def _basamak_egrileri(e: hakem.Egilim) -> list[pd.DataFrame]:
    """`s_1 … s_6` kısmi çarpımlarının eğrileri (modül notu); `s_6`'nın `lam0_egilim`i tutması denetlenir."""
    t = e.tablo
    carpim = np.ones(len(t))
    sutunlar = {}
    for k, ad in enumerate(BILESEN_SIRASI, start=1):
        carpim = carpim * t[ad].to_numpy(dtype=float)
        sutunlar[f"s{k}"] = t["gun"].to_numpy(dtype=float) * carpim
    s6, hedef = sutunlar[f"s{len(BILESEN_SIRASI)}"], t["lam0_egilim"].to_numpy(dtype=float)
    if not np.allclose(s6, hedef, rtol=UYUM_RTOL, atol=1e-12):
        i = int(np.argmax(np.abs(s6 - hedef)))
        raise ValueError(f"bileşenlerin çarpımı lam0_egilim'i tutmuyor: satır {i}, çarpım {s6[i]!r}, "
                         f"lam0_egilim {hedef[i]!r}")
    sezon_tipi = e.bilgi["sezon"][:2]
    ek = replace(e, tablo=t.assign(**sutunlar))
    return [hakem.gercek_egri(ek, sezon_tipi, sutun=ad) for ad in sutunlar]


def _evre_ayristir(gruplar: list[_Grup], ladder: list[list[np.ndarray]], i: int) -> dict:
    """Bir evre için (`i` = 0, 1) havuz basamak oranları, bileşen oranları ve log payları.
    `ladder[k][g]`: `s_(k+1)` eğrisinin `g`. grup için dizisi."""
    def havuz(seriler):
        o = _havuz_orani(gruplar, seriler)
        return None if o is None else o[i]

    basamak = [1.0] + [havuz(s) for s in ladder]
    tahmin = havuz([g.c for g in gruplar])
    if tahmin is None or any(b is None for b in basamak):
        return {"gercek": None, "tahmin": None, "yanlilik": None, "bilesenler": None,
                "log_pay": None, "yasam_disi": None}
    r = {ad: basamak[k + 1] / basamak[k] for k, ad in enumerate(BILESEN_SIRASI)}
    gercek = basamak[-1]
    # düşüşün log payları; gerçek oran 1 ise (düşüş yok) pay tanımsızdır
    log_pay = None if gercek == 1.0 else {ad: math.log(v) / math.log(gercek) for ad, v in r.items()}
    yasam_disi = gercek / (r[_YASAM] * r["statik"])
    return {"gercek": gercek, "tahmin": tahmin, "yanlilik": tahmin / gercek, "bilesenler": r,
            "log_pay": log_pay, "yasam_disi": yasam_disi}


def ayristir(egri: pd.DataFrame, e: hakem.Egilim, evreler: dict | None = None) -> dict:
    """Hatanın bileşenleri (modül notu): `evre1` / `evre2` (toplu) ve `alt[alt_kategori][evre]`; her biri
    `gercek`, `tahmin`, `yanlilik`, `bilesenler` (altı basamaklı oran; çarpımı `gercek`), `log_pay` (toplamı 1)
    ve `yasam_disi`; son üçü gerçeğin bileşimidir, kola bağlı değildir (modül notu). Çarpımlar **tam**dır (artık terim yok); bozuk tabloda `ValueError`."""
    egriler = _basamak_egrileri(e)
    gruplar = _gruplar(egri, e, evreler, egriler[-1])          # s_6 eğrisi = `lam0_egilim` zinciri = gerçek eğri
    basamaklar = [_zincirler(c) for c in egriler]
    ladder = [[_oku(z, g.alt, g.ust, g.dalga) for g in gruplar] for z in basamaklar]

    def kume(secim: list[int]) -> dict:
        gs = [gruplar[j] for j in secim]
        return {ev: _evre_ayristir(gs, [[s[j] for j in secim] for s in ladder], i)
                for i, ev in enumerate(("evre1", "evre2"))}

    sonuc = kume(list(range(len(gruplar))))
    sonuc["alt"] = {ad: kume([j for j, g in enumerate(gruplar) if g.alt == ad])
                    for ad in sorted({g.alt for g in gruplar})}
    return sonuc


# ---------------------------------------------------------------------------
# Bedel
# ---------------------------------------------------------------------------

_FARKLAR = {"e3_eksi_e1": "E3", "e2a_eksi_e1": "E2a", "e2b_eksi_e1": "E2b"}


def _isaret(x: float) -> str:
    return "+" if x > 0 else "-" if x < 0 else "0"


def _farklar(girdi: dict, ad: str) -> dict:
    """`{kol: {yol: değer}}` → kol − E1 farkları (yol medyanı, yön sayısı, yol farkları)."""
    eksik = [k for k in KOLLAR if k not in girdi]
    if eksik:
        raise ValueError(f"{ad}: {eksik} kolu yok (para ızgarası {KOLLAR})")
    fazla = [k for k in girdi if k not in KOLLAR]
    if fazla:
        raise ValueError(f"{ad}: bilinmeyen kol {fazla} (para ızgarası {KOLLAR})")
    yollar = set(girdi["E1"])
    for k in KOLLAR:
        if set(girdi[k]) != yollar:
            raise ValueError(f"{ad}: {k} kolunun yolları E1'inkiyle aynı değil: {sorted(girdi[k])} ≠ {sorted(yollar)}")
        if not all(math.isfinite(v) for v in girdi[k].values()):
            raise ValueError(f"{ad}: {k} kolunda sonlu olmayan değer")
    sonuc = {}
    for anahtar, kol in _FARKLAR.items():
        fark = {int(y): float(girdi[kol][y] - girdi["E1"][y]) for y in sorted(yollar)}
        medyan = float(np.median(list(fark.values())))
        yon = _isaret(medyan)
        sonuc[anahtar] = {"medyan": medyan, "yol_farklari": fark, "yon": yon,
                          "yon_sayisi": sum(_isaret(v) == yon for v in fark.values()), "yol_sayisi": len(fark)}
    return sonuc


def bedel(katki: dict[str, dict[int, float]], yan_etki: dict[str, dict[int, float]] | None = None) -> dict:
    """Bir sezonun parasal bedeli (modül notu). `katki`: `{kol: {yol: opt'un sezon katkısı}}`, kollar `KOLLAR`;
    `yan_etki` (isteğe bağlı): aynı biçimde test dışı option'lara akan ciro. `e3_eksi_e1` manşettir;
    `yan_etki` ayrı anahtardır (verilmediyse `None`) ve manşet sayılara hiçbir biçimde karışmaz."""
    sonuc = _farklar(katki, "katki")
    sonuc["yan_etki"] = None if yan_etki is None else _farklar(yan_etki, "yan_etki")
    return sonuc

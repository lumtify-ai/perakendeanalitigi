"""Dört eğri kolu: aynı kayıt tablosundan, yalnız yayımlanan veriden (spec §0.2 K3, §3.2).

    e0_ham(k)                 -> naif yol: ham haftalık satış
    e1_bugunku(k)             -> sitenin bugünkü yöntemi (`markdown.ogrenme.yasam_egrileri`)
    e2a_katmanli(k, mar)      -> E1'in bağları, yalnız en alt maruziyet diliminden
    e2b_regresyon(k, mar)     -> log hız ~ hafta sabit etkisi + maruziyet; eğri hafta etkilerinden
    uret(ad, k, mar=None)     -> kol adından dağıtım (`E3` burada değil: `hakem`)

Dördü de `Ogrenilen.yasam` ile **aynı şemayı** döner (`SUTUNLAR`) ki öğrenilene doğrudan enjekte
edilebilsin; E1 referans şemadır (markdown'ı çağırır, yeniden türetmez).

**Neden dört kol.** E0 sansürü (stoksuz gün) ve karakteri (hafta günü × özel gün × fiyat) hiç
görmez: taban çizgisidir, bozulması beklenir. E1 ikisini de doğru ele alır ve yine yanlıdır:
ikame akışı (kardeşler tükenince talebin stoklu option'a kayması) alıcı hücrenin normal satışı
gibi yayımlanır, zincirin her bağı onu taşır ve yanlılık **birikir** (spec F4). E2a ve E2b o
akışı yayımlanan izinden (`maruziyet`) arındırmanın iki adayıdır; hangisinin işe yaradığı
ölçümün sorusudur, bu modülün cevabı değil.

**E2a (katmanlı bağ).** Bağ yalnız iki haftasında da maruziyeti **en alt dilimde** olan eşleşmiş
hücre-haftalardan kurulur (`maruziyet.dilim == 0`): akışın en az olduğu kesitte zincir temizdir.
Örneklem `sabitler.MARUZIYET_ESIGI`'nin altına düşerse E1'in yedek düzeylerine (üst kategori →
line) inilir; orada da yetmezse **E1'in kısıtsız bağına** düşülür. `kaynak` sütunu hangisini
söyler: `alt_kategori`/`ust_kategori`/`line` katmanlı bağ, `e1_*` E1 yedeği, `yok` bağsız (1).

**E2b (regresyonla arındırma).** Hücre-haftanın düzeltilmiş günlük hızı r için
`log r = β(hafta) + γ · maruziyet`, ağırlık stoklu gün sayısı; bağ `exp(β(w+1) − β(w))`, yani
maruziyet 0'a sabitlenmiş eğri. γ hafta içinde demeanlanmış ağırlıklı regresyondan gelir
(Frisch–Waugh); hafta içinde maruziyet oynamıyorsa γ = 0. Haftanın stoklu hücre-günü eşiğin
altındaysa o hafta regresyona girmez ve bağ E1 yedeğinden gelir. **Sınır:** bu düzey
regresyonunda hücre sabit etkisi yoktur, yani E1'in eşleşmiş zincirinin bileşim kaymasına karşı
koruması burada yok; hızlı satanın erken tükendiği veride eğri **aşağı** da kayabilir. Ayrıca
`log r` satışı sıfır olan hücre-haftaları dışarıda bırakır (sayısı `attrs`'te).

**Ölçülemeyen maruziyet.** `dilim == −1` (maruziyet NaN: hafta satırı bitişe ya da sonrasına
düşüyor) satırlar iki E2 kolundan da **düşer**; sayısı `attrs["dislanan_olculemeyen"]`'dedir
(yol 0 / AW24'te 0 ölçüldü, ama yol kapalı değil).

**Raporlanan sayılar** (`DataFrame.attrs`): `kendi_bagi` (kolun kendi kestiriminden gelen bağ
sayısı), `e1_yedegi`, `bagsiz`, E2'de `dislanan_olculemeyen`, E2b'de `dislanan_sifir_satis` ve
`maruziyet_katsayisi` ((düzey, grup, dalga) → γ).

Karar modülüdür: `markdown.oyun`, `perakende_veri` ve ölçüm tarafı (`hakem`, `olcutler`, `oyun`)
içe aktarılmaz; gizli gerçeğe ait hiçbir şey okunmaz (`tests/test_sizinti.py` hem AST'yi hem taze
bir yorumlayıcıda içe aktarma grafiğini sınar).
"""

import logging

import numpy as np
import pandas as pd
from markdown import ogrenme
from markdown import sabitler as markdown_sabitler

from yasam_egrisi import maruziyet as maruziyet_modulu
from yasam_egrisi import sabitler
from yasam_egrisi.tipler import Kayit

GUNLUK = logging.getLogger(__name__)

# `Ogrenilen.yasam`ın şeması (markdown `ogrenme.yasam_egrileri` ile birebir)
SUTUNLAR = ["sezon_tipi", "duzey", "grup", "dalga", "hafta", "carpan", "kaynak"]
DUZEYLER = ogrenme.YASAM_DUZEYLERI          # alt_kategori -> ust_kategori -> line
LINE = markdown_sabitler.LINE
E1_ONEK = "e1_"                             # `kaynak`ta E1 yedeğinin öneki

# Maruziyet tablosunun (E2'nin girdisi) taşıması gereken sütunlar
_MARUZIYET_SUTUNLARI = ("hucre", "hafta", "A", "N", "dalga", "alt_kategori", "ust_kategori",
                        "maruziyet")


# ---------------------------------------------------------------------------
# Eğriyi bağlardan kurmak (markdown'ın zinciriyle aynı yedek mantığı)
# ---------------------------------------------------------------------------


def _egri_kur(kayit: pd.DataFrame, sezon_tipi: str, katmanlar) -> pd.DataFrame:
    """Bağ sözlüklerinden `Ogrenilen.yasam` şemasında eğri tablosu.

    `katmanlar`: `((etiket, baglar), ...)`; sırayla denenir, her katmanın içinde düzey zinciri
    (alt kategori → üst kategori → line) yürür. `baglar[duzey][(grup, dalga, hafta)] = bağ`.
    Kurulum `ogrenme.yasam_egrileri`'nin (satır ~380) aynası: tek fark bağların dışarıdan
    gelmesi ve birden çok katman denenmesi; I(0) = 1, I(w+1) = I(w) · bağ(w), öğrenilen son
    haftadan sonrası `yasam_orani`'nın işi. Eğri boyu bütün katmanların line bağlarının en son
    haftasından gelir, böylece kollar aynı ızgarayı döner."""
    if kayit.empty:
        return pd.DataFrame(columns=SUTUNLAR)
    ust_of = (kayit.groupby("alt_kategori")["ust_kategori"].agg(lambda s: s.value_counts().index[0])
              .to_dict())
    boy = {}
    for _etiket, baglar in katmanlar:
        for (_grup, dl, w) in baglar.get("line", {}):
            boy[int(dl)] = max(boy.get(int(dl), 0), int(w) + 1)
    gruplar = {duzey: sorted(kayit[[duzey, "dalga"]].drop_duplicates().itertuples(index=False,
                                                                                 name=None))
               for duzey in ("alt_kategori", "ust_kategori")}
    gruplar["line"] = sorted({(LINE, int(dl)) for dl in kayit["dalga"].unique()})
    satirlar = []
    for duzey in DUZEYLER:
        for grup, dl in gruplar[duzey]:
            dl = int(dl)
            zincir = [(duzey, grup)]
            if duzey == "alt_kategori":
                zincir += [("ust_kategori", ust_of.get(grup)), ("line", LINE)]
            elif duzey == "ust_kategori":
                zincir += [("line", LINE)]
            deger, I = 1.0, [(0, 1.0, duzey)]
            for w in range(boy.get(dl, 0)):
                bag_w, kaynak_w = _bag_bul(katmanlar, zincir, dl, w)
                deger *= bag_w
                I.append((w + 1, deger, kaynak_w))
            satirlar += [(sezon_tipi, duzey, str(grup), dl, h, v, kz) for h, v, kz in I]
    y = pd.DataFrame(satirlar, columns=SUTUNLAR)
    y["dalga"] = y["dalga"].astype(np.int64)
    y["hafta"] = y["hafta"].astype(np.int64)
    return y


def _bag_bul(katmanlar, zincir, dalga: int, hafta: int) -> tuple[float, str]:
    """İlk katmanın ilk dolu düzeyinden bağ; hiçbiri yoksa (1, "yok")."""
    for etiket, baglar in katmanlar:
        for duzey, grup in zincir:
            v = baglar.get(duzey, {}).get((grup, dalga, hafta))
            if v is not None:
                return float(v), etiket + duzey
    return 1.0, "yok"


def _bag_sayilari(y: pd.DataFrame, kol: str = "") -> dict:
    """Raporlanacak bağ sayıları: kolun kendi kestirimi, E1 yedeği, bağsız hafta.

    Kolun kendi kestiriminden **hiç** bağ çıkmadıysa (ve yedek kullanıldıysa) uyarır: o koşuda
    E2 eğrisi E1'inkiyle aynıdır ve sessiz kalırsa sonuç "düzeltme fark etmedi" gibi okunur."""
    k = y.loc[y["hafta"] > 0, "kaynak"]
    s = {"kendi_bagi": int(k.isin(DUZEYLER).sum()),
         "e1_yedegi": int(k.str.startswith(E1_ONEK).sum()),
         "bagsiz": int((k == "yok").sum())}
    if kol and s["e1_yedegi"] and not s["kendi_bagi"]:
        GUNLUK.warning("%s hiç bağ kuramadı (%d hafta E1 yedeğinden): eğri E1'in eğrisiyle aynı",
                       kol, s["e1_yedegi"])
    return s


# ---------------------------------------------------------------------------
# Bağ kestirimleri
# ---------------------------------------------------------------------------


def _eslesmis_baglar(kayit: pd.DataFrame, secim=None, esik: int = ogrenme.YASAM_ESIGI) -> dict:
    """Eşleşmiş hücre zincirinin bağları: `duzey -> {(grup, dalga, hafta): bağ}`.

    `ogrenme.yasam_egrileri`'nin (satır ~350) bağ hesabının aynası — orada bağlar eğriyle birlikte
    kurulduğu için ayrıca alınamıyor; `tests/test_egri.py::test_eslesmis_bag_aynasi_e1i_yeniden_uretir`
    kısıtsız hâlin E1'in çıktısını birebir yeniden ürettiğini sınar. `secim` verilirse (kayıt
    satırlarıyla aynı sıradaki boole dizisi) yalnız **iki haftası da** seçili bağlar sayılır."""
    k = kayit[["hucre", "hafta", "A", "N", "dalga", "alt_kategori", "ust_kategori"]].copy()
    k["_secili"] = True if secim is None else np.asarray(secim, dtype=bool)
    k = k.sort_values(["hucre", "hafta"]).reset_index(drop=True)
    hucre, hafta = k["hucre"].to_numpy(), k["hafta"].to_numpy()
    ayni = (hucre[1:] == hucre[:-1]) & (hafta[1:] == hafta[:-1] + 1)
    if secim is not None:
        s = k["_secili"].to_numpy(bool)
        ayni = ayni & s[1:] & s[:-1]
    i = np.flatnonzero(ayni)
    N, A = k["N"].to_numpy(float), k["A"].to_numpy(float)
    m = np.minimum(N[i], N[i + 1])
    bag = pd.DataFrame({
        "hafta": hafta[i], "dalga": k["dalga"].to_numpy()[i],
        "alt_kategori": k["alt_kategori"].to_numpy()[i],
        "ust_kategori": k["ust_kategori"].to_numpy()[i], "line": LINE, "M": m,
        "pay": m * A[i + 1] / N[i + 1], "payda": m * A[i] / N[i],
    })
    baglar = {}
    for duzey in DUZEYLER:
        t = bag.groupby([duzey, "dalga", "hafta"])[["M", "pay", "payda"]].sum()
        ok = (t["M"] >= esik) & (t["pay"] > 0) & (t["payda"] > 0)
        baglar[duzey] = (t["pay"] / t["payda"])[ok].to_dict()
    return baglar


def _havuz_baglar(ham: pd.DataFrame, esik: int = ogrenme.YASAM_ESIGI) -> dict:
    """E0'ın bağları: havuzlanmış günlük hızın oranı, eşleşme yok.

    Grup-haftanın bütün hücreleri toplanır (`Σ A ÷ Σ N`) ve bağ ardışık iki haftanın oranıdır.
    Hücre bileşimi haftalar arasında değiştiğinde (hızlı satan tükenip tablodan düşünce ya da ham
    tabloda satışı sıfıra inince) bağ kayar: E0'ın bozulması buradan gelir."""
    t = ham[["dalga", "alt_kategori", "ust_kategori", "hafta", "A", "N"]].copy()
    t["line"] = LINE
    baglar = {}
    for duzey in DUZEYLER:
        g = t.groupby([duzey, "dalga", "hafta"], sort=True)[["A", "N"]].sum().reset_index()
        g = g.sort_values([duzey, "dalga", "hafta"]).reset_index(drop=True)
        g["r"] = g["A"] / g["N"].where(g["N"] > 0)
        ileri = g.shift(-1)
        ok = ((g[duzey] == ileri[duzey]) & (g["dalga"] == ileri["dalga"])
              & (ileri["hafta"] == g["hafta"] + 1)
              & (g["N"] >= esik) & (ileri["N"] >= esik) & (g["r"] > 0) & (ileri["r"] > 0))
        s = g[ok]
        baglar[duzey] = {(gr, int(dl), int(w)): float(v) for gr, dl, w, v
                         in zip(s[duzey], s["dalga"], s["hafta"],
                                ileri["r"][ok].to_numpy() / s["r"].to_numpy())}
    return baglar


def _hafta_etkileri(p: pd.DataFrame, esik: int) -> tuple[dict, float]:
    """Ağırlıklı `log r = β(hafta) + γ · maruziyet` çözümü: (β sözlüğü, γ).

    Tasarım hafta kuklaları + tek sürekli sütun olduğu için normal denklemler kapalı biçimde
    çözülür (Frisch–Waugh): γ hafta içinde demeanlanmış ağırlıklı kovaryans ÷ varyans,
    β(w) = (Σ_w N·log r − γ · Σ_w N·maruziyet) ÷ Σ_w N. Haftanın ağırlığı (stoklu hücre-günü)
    `esik`in altındaysa o hafta hiç kullanılmaz. Hafta içinde maruziyet oynamıyorsa (varyans ~0)
    γ = 0: kuklalarla eşdoğrusaldır, ayrıştırılamaz."""
    n = p["N"].to_numpy(float)
    g = pd.DataFrame({"hafta": p["hafta"].to_numpy(), "nw": n, "nlog": n * p["_logr"].to_numpy(),
                      "nm": n * p["maruziyet"].to_numpy(float)})
    g["nm2"] = g["nm"] * p["maruziyet"].to_numpy(float)
    g["nmlog"] = g["nm"] * p["_logr"].to_numpy()
    h = g.groupby("hafta")[["nw", "nlog", "nm", "nm2", "nmlog"]].sum()
    h = h[h["nw"] >= esik]
    if h.empty:
        return {}, 0.0
    kov = float(h["nmlog"].sum() - (h["nm"] * h["nlog"] / h["nw"]).sum())
    var = float(h["nm2"].sum() - (h["nm"] ** 2 / h["nw"]).sum())
    gama = kov / var if var > 1e-9 * max(float(h["nm2"].sum()), 1.0) else 0.0
    beta = (h["nlog"] - gama * h["nm"]) / h["nw"]
    return {int(w): float(v) for w, v in beta.items()}, float(gama)


def _regresyon_baglar(mar: pd.DataFrame, esik: int = ogrenme.YASAM_ESIGI) -> tuple[dict, dict]:
    """E2b'nin bağları (`exp(β(w+1) − β(w))`) ve (düzey, grup, dalga) başına γ."""
    t = mar[["dalga", "alt_kategori", "ust_kategori", "hafta", "A", "N", "maruziyet"]].copy()
    t["line"] = LINE
    t["_logr"] = np.log(t["A"].where(t["A"] > 0) / t["N"].where(t["N"] > 0))
    t = t[t["_logr"].notna() & t["maruziyet"].notna()]
    baglar, katsayi = {duzey: {} for duzey in DUZEYLER}, {}
    if t.empty:
        return baglar, katsayi
    for duzey in DUZEYLER:
        for (grup, dalga), p in t.groupby([duzey, "dalga"], sort=True):
            beta, gama = _hafta_etkileri(p, esik)
            katsayi[(duzey, str(grup), int(dalga))] = gama
            for w, b in beta.items():
                if w + 1 in beta:
                    baglar[duzey][(grup, int(dalga), w)] = float(np.exp(beta[w + 1] - b))
    return baglar, katsayi


# ---------------------------------------------------------------------------
# Kollar
# ---------------------------------------------------------------------------


def e0_ham(k: Kayit) -> pd.DataFrame:
    """E0 — naif yol: ham haftalık satış (stoklu/stoksuz ayrımı yok, karakter bölmesi yok)."""
    y = _egri_kur(k.ham, k.sezon[:2], (("", _havuz_baglar(k.ham)),))
    y.attrs.update(_bag_sayilari(y))
    return y


def e1_bugunku(k: Kayit) -> pd.DataFrame:
    """E1 — sitenin bugünkü yöntemi: `markdown.ogrenme.yasam_egrileri` olduğu gibi.

    Yeniden türetilmez; kol "sitenin bugünkü hâli"ni temsil ettiği için markdown'ın kendi kodu
    çağrılır (yeniden yazım karşılaştırmayı anlamsız kılardı)."""
    y = ogrenme.yasam_egrileri(k.kayit, k.sezon[:2])
    y.attrs.update(_bag_sayilari(y))
    return y


def e2a_katmanli(k: Kayit, mar: pd.DataFrame) -> pd.DataFrame:
    """E2a — bağlar yalnız en alt maruziyet diliminden; eşik altında E1'in yedeklerine iner."""
    _maruziyet_denetle(k, mar)
    d = maruziyet_modulu.dilim(mar["maruziyet"])
    katmanlar = (("", _eslesmis_baglar(mar, d.to_numpy() == 0, sabitler.MARUZIYET_ESIGI)),
                 (E1_ONEK, _eslesmis_baglar(k.kayit)))
    y = _egri_kur(k.kayit, k.sezon[:2], katmanlar)
    y.attrs.update(_bag_sayilari(y, "E2a"), dislanan_olculemeyen=int((d < 0).sum()))
    return y


def e2b_regresyon(k: Kayit, mar: pd.DataFrame) -> pd.DataFrame:
    """E2b — `log r` ~ hafta sabit etkisi + maruziyet; eğri hafta etkilerinden, maruziyet 0'da."""
    _maruziyet_denetle(k, mar)
    d = maruziyet_modulu.dilim(mar["maruziyet"])
    olculen = mar[d.to_numpy() >= 0]
    baglar, katsayi = _regresyon_baglar(olculen)
    katmanlar = (("", baglar), (E1_ONEK, _eslesmis_baglar(k.kayit)))
    y = _egri_kur(k.kayit, k.sezon[:2], katmanlar)
    y.attrs.update(_bag_sayilari(y, "E2b"), dislanan_olculemeyen=int((d < 0).sum()),
                   dislanan_sifir_satis=int((olculen["A"] <= 0).sum()),
                   maruziyet_katsayisi=katsayi)
    return y


def uret(ad: str, k: Kayit, mar: pd.DataFrame | None = None) -> pd.DataFrame:
    """Kol adından eğri tablosu (`sabitler.KOLLAR`; `E3` kahin eğrisi `hakem`'dedir)."""
    if ad == "E0":
        return e0_ham(k)
    if ad == "E1":
        return e1_bugunku(k)
    if ad in ("E2a", "E2b"):
        if mar is None:
            raise ValueError(f"{ad} maruziyet tablosunu ister (`maruziyet.maruziyet_tablosu`)")
        return e2a_katmanli(k, mar) if ad == "E2a" else e2b_regresyon(k, mar)
    if ad == "E3":
        raise ValueError("E3 kahin eğrisi `hakem.e3_kahin`'de üretilir; `egri` yalnız yayımlanan "
                         "veriden eğri kurar")
    raise ValueError(f"bilinmeyen kol {ad!r}; `egri`nin kolları: E0, E1, E2a, E2b")


def _maruziyet_denetle(k: Kayit, mar: pd.DataFrame) -> None:
    """E2 kolları maruziyet tablosunun kayıt satırlarıyla **birebir** olmasına dayanır."""
    eksik = [s for s in _MARUZIYET_SUTUNLARI if s not in mar.columns]
    if eksik:
        raise ValueError(f"maruziyet tablosunda eksik sütun: {eksik}")
    if len(mar) != len(k.kayit):
        raise ValueError(f"maruziyet tablosu kayıtla aynı satırlarda değil: "
                         f"{len(mar)} ≠ {len(k.kayit)}")
    # E2a'nın dilim süzgeci konum üstünden çalışır: sıra kaymışsa sessizce yanlış bağ kurulur
    for s in ("hucre", "hafta"):
        if not np.array_equal(mar[s].to_numpy(), k.kayit[s].to_numpy()):
            raise ValueError(f"maruziyet tablosunun {s} sırası kayıtla aynı değil")

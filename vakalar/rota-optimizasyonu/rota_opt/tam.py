"""Optimuma uzaklık: küçük örneklerde küme bölme modeli (PuLP/CBC).

Sezgisel merdivenin optimumdan ne kadar uzak olduğunu küçük örneklerde ölçer: tek günlük, tek
bölgelik, en çok `PULP_EN_COK_TESLIMAT` teslimatlık girdiler. TAM katmanda tam model koşmaz.

**Parçalar** (`parcalar`). Bölünecek birimler K3'ün başlangıcınınkilerdir (`birlestirme.baslangic`):
Lumoda'nın rotalı teslimatı en büyük izinli tipine sığıyorsa tek parça, sığmıyorsa dolu parçalar ve
kalan; K5 de yalnız bu parçaları taşır. Lumoda'nın parsiyel teslimatı (uzak) pay 1'le tek parçadır ve
parsiyel seçeneği vardır; TL'si K4/K5'inki: Lumoda'nın parsiyel satırının `zaman.parsiyel_tl`'si.
Lumoda'nın rotalı teslimatı parsiyele itilmez. Aynı (teslimat, pay) birden çok kez geçebilir (eşit
dolu parçalar): parçanın çokluğu.

**Rotalar** (`rotalari_say`). Parça dizileri derinlik öncelikli aranır; bir rotada bir teslimatın tek
parçası olur. Önek, yükü hiçbir `zaman.uygun_tipler` tipine sığmazsa ya da hiçbir uygun tipte
`ayar.guvenlik_dk` payıyla ihlalsiz kalkışı yoksa (`zaman.en_gec_kalkis`) budanır. Budama kayıpsızdır:
ekleme yükü büyütür ve izinli tipleri yalnız daraltır; uzantıda önekin durakları aynı kalkışla aynı
çizelgeyi görür, bu yüzden önekin ihlalli olduğu kalkış uzantıda da ihlallidir. Aynı nedenle uzantının
en geç ihlalsiz kalkışı ızgarada önekininkinden sonra aranır, sonuç `en_gec_kalkis`'in aynısıdır.
Planlanan sürüşü × (1 + `ayar.surus_payi`) haftalık sınırı aşan rota sütun olmaz (R16); bu budama
değildir, uzantı yine aranır. (Küme, tip) başına değer en ucuz sıranın en geç ihlalsiz kalkışla
öz araç TL'sidir (`zaman.rota_tl`); eşitlikte aramada önce bulunan. Tip başına bir satır vardır: öz
filo dolunca kümenin pahalı tipi kiralık primiyle ucuz tipten iyi olabilir.

**Model** (`tam_coz`). Sütun başına x_r tamsayı (0 ile rotanın parçalarının en küçük çokluğu
arası), uzak parçaya parsiyel y_p ikili. Her parça çokluğu kadar kapsanır. Tip başına
`Σ x_r − oz_t ≤ k_t`, k_t ≥ 0 tamsayı kiralık rota sayısı. Amaç `Σ tl_r x_r + Σ k_t × sefer_tl_t ×
(KIRALIK_PRIM − 1) + Σ parsiyel TL × y_p`: günün planının `zaman.plan_tl`'si. CBC her parçanın tek
başına rotasıyla (ya da parsiyeliyle) sıcak başlar; `sure_sn` dolarsa en iyi plan ve CBC'nin alt sınırı
döner. Planın bütün rotaları `ayar.guvenlik_dk` payıyla ihlalsizdir. Güvenlik payı 0'da K5'in her
rotası bir sütundur (R24, R25): K2'nin kalkışı pay 0'da en geç ihlalsiz kalkıştır, K5'in tip ve filo
seçenekleri sütunlarda ve kiralık değişkeninde vardır; bu yüzden tam ≤ K5.

**Örnekler ve uzaklık** (`ornekler`, `uzaklik`; Ruling R26). Manşet pazartesilerinin (gün, bölge)
kümeleri; bölge teslimatın hedef düğümünün bölgesidir. Küme, K5'in tam gün planında (`Ayar()`,
güvenlik payı 0) kendi araçla giden teslimatlarıdır ve sayısı `PULP_EN_AZ_TESLIMAT` ile
`PULP_EN_COK_TESLIMAT` arasındadır. Tam modelin kurulabilmesi için kümenin Lumoda'da rotalı her
parçası tek başına ihlalsiz bir rotaya sahip olmalıdır. Uyan kümeler (tarih, bölge) sırasıyla
dizilir, `PULP_TOHUM`'la karıştırılır, ilk `PULP_ORNEK_SAYISI` alınır. Uzaklıkta K5 ve tam model
aynı alt girdide (`g.alt(ids)`) koşar, ikisinin TL'si de planın `zaman.plan_tl`'sidir (çarpanlar 1).
"""

from __future__ import annotations

import os
import re
import tempfile
import time
import warnings
from collections import Counter
from dataclasses import dataclass

import numpy as np
import pandas as pd
import pulp
from perakende_veri.lojistik.sabitler import KIRALIK_PRIM

from . import birlestirme, girdi, sira, yerel, zaman
from .ayar import Ayar
from .girdi import KolGirdisi
from .sabitler import (DEPO, EPS, PARSIYEL, PULP_EN_AZ_TESLIMAT, PULP_EN_COK_TESLIMAT, PULP_ORNEK_SAYISI,
                       PULP_SURE_SN, PULP_TOHUM)

Parca = tuple[str, float]  # (teslimat_id, pay)

ROTA_SUTUNLARI = ("uyeler", "sira", "paylar", "arac_tipi", "cikis_dk", "tl")
UZAKLIK_SUTUNLARI = ("ornek", "n", "k5_tl", "tam_tl", "alt_sinir", "optimal", "fark_yuzde", "sure_sn")


def _tek_gun(g: KolGirdisi) -> pd.Timestamp:
    if len(g.gunler) != 1:
        raise ValueError(f"tam model tek gün ister; girdide {len(g.gunler)} gün var")
    return pd.Timestamp(g.gunler[0])


def _lumoda_parsiyel(g: KolGirdisi, tarih) -> pd.DataFrame:
    _, lp = sira.lumoda(g)
    return lp[pd.to_datetime(lp.tarih).dt.normalize() == pd.Timestamp(tarih).normalize()]


def parcalar(g: KolGirdisi, ayar: Ayar) -> tuple[Counter, dict[str, float]]:
    """Tek günün parçaları (çokluklarıyla) ve uzak teslimatların parsiyel TL'si (modül belgesi)."""
    tarih = _tek_gun(g)
    sabit, aday = birlestirme.baslangic(tarih, g, ayar)
    cok: Counter = Counter((r.duraklar[0], float(r.paylar[0])) for r in [*sabit, *aday])
    p = _lumoda_parsiyel(g, tarih)
    ptl = {t: float(x) for t, x in zip(p.teslimat_id, zaman.parsiyel_tl(p, g))}
    for t in ptl:
        cok[(t, 1.0)] += 1
    return cok, ptl


def rotalari_say(g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
    """Geçerli bütün rotalar, (küme, tip) başına en ucuz sırayla (modül belgesi). Sütunlar
    `ROTA_SUTUNLARI`: `uyeler` sıralı (teslimat_id, pay) parçaları, `sira` ve `paylar` ziyaret
    sırasıyla; satırlar (`uyeler`, `arac_tipi`) sırasıyla."""
    _tek_gun(g)
    b = zaman.baglam(g)
    cok, _ = parcalar(g, ayar)
    tur = sorted(cok)
    yukler = {p: birlestirme.yuk((p[0],), (p[1],), b) for p in tur}
    haftalik = b.kural[4]
    izgaralar: dict[tuple[str, str], list[float]] = {}
    en_iyi: dict[tuple, tuple] = {}

    def izgara(ilk: str, tip: str) -> list[float]:
        if (ilk, tip) not in izgaralar:
            izgaralar[(ilk, tip)] = zaman.kalkis_izgarasi([ilk], tip, g, ayar)
        return izgaralar[(ilk, tip)]

    def ara(dizi: tuple[str, ...], paylar: tuple[float, ...], yuk: np.ndarray, tipler: dict[str, int] | None):
        for p in tur:
            if p[0] in dizi:
                continue
            d2, p2, y2 = dizi + (p[0],), paylar + (p[1],), yuk + yukler[p]
            yeni, cizelgeler = {}, {}
            for tip in zaman.uygun_tipler(y2, d2, g):
                if tipler is not None and tip not in tipler:
                    continue
                iz = izgara(d2[0], tip)
                i = 0 if tipler is None else tipler[tip]
                while i < len(iz):
                    c = zaman.cizelge(d2, p2, tip, iz[i], g, guvenlik_dk=ayar.guvenlik_dk)
                    if c.ihlal == 0:
                        yeni[tip], cizelgeler[tip] = i, c
                        break
                    i += 1
            if not yeni:
                continue
            uyeler = tuple(sorted(zip(d2, p2)))
            for tip, c in cizelgeler.items():
                if c.surus_dk * (1.0 + ayar.surus_payi) > haftalik + EPS:
                    continue
                tl = zaman.rota_tl(c, tip, g)
                eski = en_iyi.get((uyeler, tip))
                if eski is None or tl < eski[0] - EPS:
                    en_iyi[(uyeler, tip)] = (tl, d2, p2, c.cikis_dk)
            ara(d2, p2, y2, yeni)

    ara((), (), np.zeros(3), None)
    satir = [(u, d, p, tip, k, tl) for (u, tip), (tl, d, p, k) in sorted(en_iyi.items())]
    return pd.DataFrame(satir, columns=list(ROTA_SUTUNLARI))


@dataclass(frozen=True, eq=False)
class TamSonuc:
    tl: float          # planın planlanan TL'si (`zaman.plan_tl` toplamı)
    alt_sinir: float   # CBC'nin alt sınırı; optimalse amaç değeri
    optimal: bool
    plan: pd.DataFrame


_SAYI = r"(-?[0-9.]+(?:e[+-]?[0-9]+)?)"


def _cbc_ozeti(log: str) -> tuple[str | None, float | None, float | None]:
    """CBC günlüğünün özet bölümünden (sonuç satırı, amaç değeri, alt sınır)."""
    sonuc = re.search(r"^Result - (.+)$", log, re.M)
    amac = re.search(r"^Objective value:\s+" + _SAYI, log, re.M)
    alt = re.search(r"^Lower bound:\s+" + _SAYI, log, re.M)
    return (sonuc.group(1).strip() if sonuc else None, float(amac.group(1)) if amac else None,
            float(alt.group(1)) if alt else None)


def tam_coz(g: KolGirdisi, ayar: Ayar, sure_sn: int = PULP_SURE_SN) -> TamSonuc:
    """Küme bölme modeli (modül belgesi). Bir parçanın sütunu yoksa `ValueError`; CBC süre içinde
    plan bulamazsa `RuntimeError`. Optimal değilse ve CBC günlüğünde alt sınır yoksa `alt_sinir` NaN."""
    tarih = _tek_gun(g)
    b = zaman.baglam(g)
    cok, ptl = parcalar(g, ayar)
    rot = rotalari_say(g, ayar)
    parcalari = [tuple(zip(d, p)) for d, p in zip(rot.sira, rot.paylar)]
    kapsanan = {x for r in parcalari for x in r} | {(t, 1.0) for t in ptl}
    eksik = sorted(set(cok) - kapsanan)
    if eksik:
        raise ValueError(f"hiçbir geçerli rotada olmayan parça: {eksik[:5]}")

    m = pulp.LpProblem("tam", pulp.LpMinimize)
    x = [m.add_variable(f"x{i}", 0, min(cok[q] for q in r), cat="Integer") for i, r in enumerate(parcalari)]
    y = {t: m.add_variable(f"y{j}", 0, 1, cat="Integer") for j, t in enumerate(sorted(ptl))}
    tipler = sorted(set(rot.arac_tipi), key=lambda t: b.arac[t].sira)
    k = {t: m.add_variable(f"k_{t}", 0, cat="Integer") for t in tipler}
    ek = {t: b.arac[t].sefer_tl * (KIRALIK_PRIM - 1) for t in tipler}
    m += (pulp.lpSum(float(tl) * v for tl, v in zip(rot.tl, x)) + pulp.lpSum(ek[t] * k[t] for t in tipler)
          + pulp.lpSum(ptl[t] * v for t, v in y.items()))
    icinde: dict[Parca, list] = {q: [] for q in cok}
    for v, r in zip(x, parcalari):
        for q in r:
            icinde[q].append(v)
    for j, q in enumerate(sorted(cok)):
        m += pulp.lpSum(icinde[q]) + (y[q[0]] if q[0] in y and q[1] == 1.0 else 0) == cok[q], f"kapsa{j}"
    for t in tipler:
        m += pulp.lpSum(v for v, tip in zip(x, rot.arac_tipi) if tip == t) - b.arac[t].oz <= k[t], f"filo_{t}"

    # sıcak başlangıç: her parça tek başına en ucuz rotasıyla ya da parsiyelle (her parçanın böyle
    # bir seçeneği varsa; yoksa CBC başlangıçsız çözer)
    tek: dict[Parca, int] = {}
    for i, r in enumerate(parcalari):
        if len(r) == 1 and (r[0] not in tek or rot.tl.iloc[i] < rot.tl.iloc[tek[r[0]]]):
            tek[r[0]] = i
    sicak = all(q in tek or q[0] in y for q in cok)
    if sicak:
        sayac: Counter = Counter()
        for v in (*x, *y.values()):
            v.setInitialValue(0)
        for q in sorted(cok):
            if q[0] in y and (q not in tek or ptl[q[0]] <= rot.tl.iloc[tek[q]]):
                y[q[0]].setInitialValue(1)
                continue
            x[tek[q]].setInitialValue(cok[q])
            sayac[rot.arac_tipi.iloc[tek[q]]] += cok[q]
        for t in tipler:
            k[t].setInitialValue(max(0, sayac[t] - b.arac[t].oz))

    with tempfile.TemporaryDirectory() as dizin:
        # Windows'ta CBC sıcak başlangıç dosyasını çalışma dizinine göreli açar: dosyalar
        # (`keepFiles`, problemin adıyla) geçici dizinde, çözüm süresince çalışma dizini orası.
        log_yolu = os.path.join(dizin, "cbc.log")
        with warnings.catch_warnings():  # PuLP 4'ün PULP_CBC_CMD kaldırma duyurusu
            warnings.simplefilter("ignore", DeprecationWarning)
            cozucu = pulp.PULP_CBC_CMD(msg=False, timeLimit=sure_sn, warmStart=sicak, keepFiles=True,
                                       logPath=log_yolu)
        eski = os.getcwd()
        os.chdir(dizin)
        try:
            m.solve(cozucu)
        finally:
            os.chdir(eski)
        with open(log_yolu, encoding="utf-8", errors="replace") as f:
            sonuc, _, alt = _cbc_ozeti(f.read())
    if m.sol_status not in (pulp.LpSolutionOptimal, pulp.LpSolutionIntegerFeasible):
        raise RuntimeError(f"CBC plan bulamadı: {pulp.LpStatus[m.status]} ({sonuc})")
    optimal = m.sol_status == pulp.LpSolutionOptimal and sonuc is not None and sonuc.startswith("Optimal")

    rotalar = []
    for v, d, p, tip, cikis in zip(x, rot.sira, rot.paylar, rot.arac_tipi, rot.cikis_dk):
        rotalar += [(d, p, tip, float(cikis))] * int(round(v.varValue or 0))
    rotalar.sort(key=lambda r: (r[0][0], r[0], r[1], b.arac[r[2]].sira))
    parsiyel = [t for t, v in y.items() if round(v.varValue or 0) == 1]
    lp = _lumoda_parsiyel(g, tarih)
    plan = sira.plan_kur([(tarih, no, DEPO, tip, cikis, list(d), list(p))
                          for no, (d, p, tip, cikis) in enumerate(rotalar)],
                         lp[lp.teslimat_id.isin(parsiyel)])
    tl = zaman.plan_tl(plan, g)["toplam"]
    if optimal:
        alt_sinir = float(pulp.value(m.objective))
    else:  # CBC alt sınır yazmadan durduysa NaN: koşu kesilmez, uzaklık "bilinmiyor" basılır
        alt_sinir = alt if alt is not None else float("nan")
    return TamSonuc(tl=float(tl), alt_sinir=alt_sinir, optimal=optimal, plan=plan)


# ---------------------------------------------------------------------------
# Örnekler ve uzaklık
# ---------------------------------------------------------------------------


def _bolge(g: KolGirdisi) -> pd.Series:
    """teslimat_id → hedef düğümün bölgesi."""
    bolge = g.dugum.set_index("dugum_id").bolge
    return pd.Series(g.teslimat.hedef.map(bolge).to_numpy(), index=g.teslimat.teslimat_id.to_numpy())


def _kurulur(g: KolGirdisi, ayar: Ayar) -> bool:
    """Lumoda'da rotalı her parçanın tek başına ihlalsiz bir rotası var mı (tam model kurulur mu)."""
    tarih = _tek_gun(g)
    b = zaman.baglam(g)
    sabit, aday = birlestirme.baslangic(tarih, g, ayar)
    for r in [*sabit, *aday]:
        d, p = r.duraklar, r.paylar
        if not any(zaman.en_gec_kalkis(d, p, tip, g, ayar) is not None
                   for tip in zaman.uygun_tipler(birlestirme.yuk(d, p, b), d, g)):
            return False
    return True


def ornekler(veri, gunler, *, k5_plani: pd.DataFrame | None = None, en_az: int = PULP_EN_AZ_TESLIMAT,
             en_cok: int = PULP_EN_COK_TESLIMAT, sayi: int = PULP_ORNEK_SAYISI) -> list[frozenset[str]]:
    """Ruling R26'nın örnekleri (modül belgesi), (tarih, bölge) sırasıyla. `gunler`'in yalnız manşet
    pazartesileri kullanılır. `k5_plani` o günlerin K5 planı (`Ayar()`) önceden hesaplandıysa verilir;
    verilmezse burada kurulur (gün başına dakikalar)."""
    _, manset = girdi.gun_bol(gunler)
    if not len(manset):
        return []
    a = Ayar()
    g = girdi.kol_girdisi(veri, manset)
    if k5_plani is None:
        k5_plani = yerel.k5_birlesik(g, a)
    kendi = k5_plani[k5_plani.arac_tipi != PARSIYEL]
    kendi = kendi[pd.to_datetime(kendi.tarih).dt.normalize().isin(manset)]
    bolge = _bolge(g)
    tarih = pd.Series(pd.to_datetime(g.teslimat.tarih).dt.normalize().to_numpy(),
                      index=g.teslimat.teslimat_id.to_numpy())
    ids = pd.Index(sorted(set(kendi.teslimat_id)))
    kume = pd.DataFrame({"teslimat_id": ids, "tarih": tarih.loc[ids].to_numpy(), "bolge": bolge.loc[ids].to_numpy()})
    uyan = []
    for (t, bl), d in kume.groupby(["tarih", "bolge"], sort=True):
        s = frozenset(d.teslimat_id)
        if en_az <= len(s) <= en_cok and _kurulur(girdi.kol_girdisi(veri, [t]).alt(s), a):
            uyan.append((t, bl, s))
    secilen = sorted(np.random.default_rng(PULP_TOHUM).permutation(len(uyan))[:sayi])
    return [uyan[i][2] for i in secilen]


def uzaklik(veri, ornekler: list[frozenset[str]], ayar_k5: Ayar, sure_sn: int = PULP_SURE_SN) -> pd.DataFrame:
    """Örnek başına K5 ve tam modelin planlanan TL'si aynı alt girdide; `fark_yuzde` = (K5 − tam) /
    tam × 100, tam optimal değilse `alt_sinir`'a göre (farkın üst sınırı: "en çok"). `sure_sn` sütunu
    tam modelin duvar saati süresidir. `attrs["guvenlik_dk"]` ayarın güvenlik payıdır. Uzaklık yalnız
    güvenlik payı 0'da ölçülür (R24; tam ≤ K5 yalnız orada kurgu gereğidir): başka pay `ValueError`.
    Alt sınırı bilinmeyen örnekte (`alt_sinir` NaN) `fark_yuzde` NaN'dır."""
    if ayar_k5.guvenlik_dk != 0:
        raise ValueError(f"uzaklık güvenlik payı 0'da ölçülür (R24); verilen {ayar_k5.guvenlik_dk}")
    t = veri.tablolar["teslimat"]
    tarih = pd.Series(pd.to_datetime(t.tarih).dt.normalize().to_numpy(), index=t.teslimat_id.to_numpy())
    satir = []
    for ids in ornekler:
        gun = tarih.loc[sorted(ids)].unique()
        if len(gun) != 1:
            raise ValueError("örnek tek günün teslimatları olmalı")
        g = girdi.kol_girdisi(veri, [gun[0]]).alt(ids)
        bolge = sorted(set(_bolge(g)))
        k5_tl = zaman.plan_tl(yerel.k5_birlesik(g, ayar_k5), g)["toplam"]
        bas = time.perf_counter()
        s = tam_coz(g, ayar_k5, sure_sn)
        sure = time.perf_counter() - bas
        taban = s.tl if s.optimal else s.alt_sinir
        satir.append((f"{pd.Timestamp(gun[0]).date()} {'/'.join(bolge)}", len(ids), k5_tl, s.tl, s.alt_sinir,
                      s.optimal, (k5_tl - taban) / taban * 100, sure))
    u = pd.DataFrame(satir, columns=list(UZAKLIK_SUTUNLARI))
    u.attrs["guvenlik_dk"] = ayar_k5.guvenlik_dk
    return u

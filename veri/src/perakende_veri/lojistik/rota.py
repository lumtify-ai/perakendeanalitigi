"""Rota: Lumoda'nin bugunku rota kurali ve rota olcum cekirdegi.

`RotaPlani` bir `pd.DataFrame`'dir: `tarih, rota_no, kaynak, arac_tipi, cikis_dk, sira,
teslimat_id` ve istege bagli `pay`.

- `(tarih, rota_no)` bir rotadir; `sira` 1'den baslar. `cikis_dk` rotanin ilk
  satirinda doludur, `tarih` gunune goredir (1440'i asabilir).
- `arac_tipi == "parsiyel"` satirlari rotalanmaz: `rota_no -1, sira 0, cikis_dk` bos.
- `pay` (varsayilan 1): bir teslimat birden cok araca bolunurse her satir teslimatin
  bu payini tasir (palet, hacim, agirlik orantili). Bir teslimatin paylari toplami 1'dir.

Olcum motoru (`rota_olc_cekirdek`) sabittir, plan degisir. Gizli gercegi yalniz
`gizli` argumanindan okur; yayimlanan tablolari `tablolar` sozlugunden (gelecekteki
yayim adlariyla) alir. Cekilisler plan sirasina degil kararli anahtarlara baglidir:
trafik (bacagin kalkis gunu, saati, iki ucun dugum_no'su, hedef bolgesi), bosaltma
(teslim gunu, magaza dugum_no'su). Iki farkli plan ayni bacagi ayni saatte surerse ya
da ayni magazada ayni gun bosaltirsa ayni carpani gorur (Review Focus 3).

Zaman cizelgesi (rota basina, dakika, plan `tarih`'ine gore):
  1. `cikis_dk`'da kaynaktan cikar. Her bacak: surus = `plan_dk / hiz_carpani x trafik`.
     Motor zorunlu molalari kendisi ekler: 270 dk kesintisiz surusten sonra 45 dk mola,
     gorevde 540 dk surusten sonra 660 dk dinlenme (yalniz surus surecekse).
  2. Varis hedef gunden onceyse hedef gunun pencere basina, ayni gunde pencereden
     onceyse pencere basina kadar bekler (bekleme ihlal degildir; 45 dk'yi asan bekleme
     mola, 660 dk'yi asan bekleme dinlenme yerine gecer).
  3. Teslim (bosaltma baslangici) pencere bitisinden sonraysa `pencere_ihlali`; teslim
     gunu hedef gunden sonraysa `gun_kaymasi`. Ikisi de ihlal sayilir, hicbir sey bozulmaz.
  4. Bosaltma = `(sabit + palet x palet_dk) x bosaltma carpani`. Son duraktan sonra
     kaynaga donus bacagi km, sure ve TL'ye girer.
Filo: yayimlanan `filo` Gebze'nin (`DEPO`) oz filosudur. Oz arac sirasi (tarih, kaynak,
arac_tipi) icinde `rota_no` sirasiyla verilir; tipin oz arac sayisini asan rota kiraliktir.
Baska kaynaktan (ag olcumunde aday tesis) cikan rotanin oz araci yoktur: hepsi kiraliktir
(`KIRALIK_PRIM`; temkinli varsayim: yeni tesis filosunu kiralayarak kurar). Boylece aday
tesisin rotalari Gebze'nin rotalarini kiraliga itemez.
Planlanan cizelge ayni algoritmadir, butun carpanlar 1.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import sabitler as s
from .gizli import GizliGercek
from .tasima import arac_tipi_tablosu, parsiyel_tl, surucu_kurali_tablosu

PARSIYEL = "parsiyel"
DEPO = "DEPO"  # Gebze dugumu; yayimlanan oz filo onundur
PLAN_SUTUNLARI = ("tarih", "rota_no", "kaynak", "arac_tipi", "cikis_dk", "sira", "teslimat_id")
TABLO_ADLARI = ("teslimat", "dugum", "mesafe", "magaza_teslim", "arac_tipi", "filo",
                "surucu_kurali", "parsiyel_tarife")
EPS = 1e-6  # dakika ve pay karsilastirmalari


@dataclass
class RotaOlcumu:
    sefer: pd.DataFrame  # rota basina
    durak: pd.DataFrame  # rotali plan satiri (teslimat ya da payi) basina
    parsiyel: pd.DataFrame  # parsiyel plan satiri basina
    ozet: dict


# ---------------------------------------------------------------------------
# Surucu kurali: surus + zorunlu mola (vektorel)
# ---------------------------------------------------------------------------


def _kural(kural: Mapping | pd.DataFrame) -> tuple[float, float, float, float, float]:
    if isinstance(kural, pd.DataFrame):
        kural = kural.iloc[0].to_dict()
    return (float(kural["kesintisiz_surus_dk"]), float(kural["mola_dk"]),
            float(kural["gunluk_surus_dk"]), float(kural["gunluk_dinlenme_dk"]),
            float(kural["haftalik_surus_dk"]))


def _sur(t, kes, gor, surus, kural):
    """`surus` dk surer; gereken mola ve dinlenmeleri ekler. Dondurur:
    `(t, kes, gor, mola, dinlenme)`. `kes` son moladan beri, `gor` son dinlenmeden
    beri surus dakikasidir."""
    lim, mola_dk, gun_lim, dinlenme_dk, _ = kural
    t, kes, gor = t.astype(float), kes.astype(float), gor.astype(float)
    mola = np.zeros_like(t)
    din = np.zeros_like(t)
    kalan = np.asarray(surus, dtype=float).copy()
    while True:
        aktif = kalan > EPS
        if not aktif.any():
            break
        dinlen = aktif & (gor >= gun_lim - EPS)
        t[dinlen] += dinlenme_dk
        din[dinlen] += dinlenme_dk
        gor[dinlen] = 0.0
        kes[dinlen] = 0.0
        mol = aktif & ~dinlen & (kes >= lim - EPS)
        t[mol] += mola_dk
        mola[mol] += mola_dk
        kes[mol] = 0.0
        adim = np.where(aktif, np.minimum(kalan, np.minimum(lim - kes, gun_lim - gor)), 0.0)
        adim = np.maximum(adim, 0.0)
        t += adim
        kes += adim
        gor += adim
        kalan -= adim
    return t, kes, gor, mola, din


def surus_suresi(surus_dk, kural: Mapping | pd.DataFrame) -> np.ndarray:
    """Dinlenmis surucunun `surus_dk` surusu icin gecen sure (zorunlu molalar dahil)."""
    d = np.atleast_1d(np.asarray(surus_dk, dtype=float))
    z = np.zeros_like(d)
    return _sur(z, z, z, d, _kural(kural))[0]


# ---------------------------------------------------------------------------
# Olcum baglami: yayimlanan tablolardan diziler
# ---------------------------------------------------------------------------


@dataclass
class _Baglam:
    teslimat: pd.DataFrame  # teslimat_id indeksli
    dugum_no: pd.Series  # dugum_id -> no
    bolge: np.ndarray  # no -> bolge
    km: np.ndarray  # [n, n]
    plan_dk: np.ndarray  # [n, n]
    pencere_bas: np.ndarray  # no -> dk (magaza olmayan NaN)
    pencere_bit: np.ndarray
    bos_sabit: np.ndarray
    bos_palet: np.ndarray
    max_tip: np.ndarray  # no -> tip sirasi (magaza olmayan -1)
    arac: pd.DataFrame  # arac_tipi indeksli
    tip_sira: dict
    oz_filo: dict
    kural: tuple
    tarife: pd.DataFrame


def _baglam(tablolar: Mapping[str, pd.DataFrame]) -> _Baglam:
    eksik = [a for a in TABLO_ADLARI if a not in tablolar]
    if eksik:
        raise ValueError(f"tablolar eksik: {eksik}")
    dugum = tablolar["dugum"].sort_values("dugum_no")
    n = len(dugum)
    if not (dugum.dugum_no.to_numpy() == np.arange(n)).all():
        raise ValueError("dugum_no 0..n-1 olmali")
    no = pd.Series(dugum.dugum_no.to_numpy(), index=dugum.dugum_id.to_numpy())
    mes = tablolar["mesafe"]
    k, h = mes.kaynak.map(no), mes.hedef.map(no)
    if k.isna().any() or h.isna().any():
        raise ValueError("mesafede dugumde olmayan kimlik")
    km = np.full((n, n), np.nan)
    pdk = np.full((n, n), np.nan)
    km[k.to_numpy(int), h.to_numpy(int)] = mes.km.to_numpy(float)
    pdk[k.to_numpy(int), h.to_numpy(int)] = mes.plan_dk.to_numpy(float)

    arac = tablolar["arac_tipi"].copy()
    arac = arac.sort_values("palet", kind="stable").set_index("arac_tipi")
    tip_sira = {t: i for i, t in enumerate(arac.index)}
    mt = tablolar["magaza_teslim"].set_index("magaza_id")
    mno = mt.index.map(no)
    if mno.isna().any():
        raise ValueError("magaza_teslim'de dugumde olmayan magaza")
    mno = np.asarray(mno, dtype=int)

    def dizi(deger, bos=np.nan):
        x = np.full(n, bos, dtype=float)
        x[mno] = np.asarray(deger, dtype=float)
        return x

    if mt.max_arac_tipi.map(tip_sira).isna().any():
        raise ValueError("magaza_teslim'de bilinmeyen max_arac_tipi")
    max_tip = dizi(mt.max_arac_tipi.map(tip_sira), -1).astype(int)
    filo = tablolar["filo"]
    oz = filo[filo.sahiplik == "oz"].arac_tipi.value_counts().to_dict()
    return _Baglam(
        teslimat=tablolar["teslimat"].set_index("teslimat_id"),
        dugum_no=no, bolge=dugum.bolge.to_numpy(object), km=km, plan_dk=pdk,
        pencere_bas=dizi(mt.pencere_bas_dk), pencere_bit=dizi(mt.pencere_bit_dk),
        bos_sabit=dizi(mt.bosaltma_sabit_dk), bos_palet=dizi(mt.bosaltma_palet_dk),
        max_tip=max_tip, arac=arac, tip_sira=tip_sira,
        oz_filo={t: int(oz.get(t, 0)) for t in arac.index},
        kural=_kural(tablolar["surucu_kurali"]), tarife=tablolar["parsiyel_tarife"],
    )


# ---------------------------------------------------------------------------
# Plan dogrulama (Review Focus 4)
# ---------------------------------------------------------------------------


def _ornek(x) -> str:
    x = sorted(set(map(str, x)))
    return f"{len(x)} adet: {x[:10]}{' ...' if len(x) > 10 else ''}"


def _dogrula(plan: pd.DataFrame, b: _Baglam, kaynaklar: Collection[str]) -> pd.DataFrame:
    if plan is None or len(plan) == 0:
        raise ValueError("bos plan: olculecek teslimat yok")
    eksik_sutun = [c for c in PLAN_SUTUNLARI if c not in plan.columns]
    if eksik_sutun:
        raise ValueError(f"planda eksik sutun: {eksik_sutun}")
    p = plan.reset_index(drop=True).copy()
    # cikis_dk rotanin ilk satiri disinda ve parsiyelde bos olur; oteki sutunlar dolu
    bos = p[[c for c in PLAN_SUTUNLARI if c != "cikis_dk"]].isna().any()
    if bos.any():
        raise ValueError(f"planda bos deger: {list(bos.index[bos])}")
    for c in ("rota_no", "sira"):
        x = p[c].to_numpy()
        if not np.issubdtype(x.dtype, np.integer):
            xf = x.astype(float)
            if (xf != np.round(xf)).any():
                raise ValueError(f"{c} tamsayi olmali")
            p[c] = xf.astype(np.int64)
    p["tarih"] = pd.to_datetime(p.tarih).dt.normalize()
    p["pay"] = p["pay"].astype(float) if "pay" in p else 1.0
    if ((p.pay <= 0) | (p.pay > 1 + EPS) | p.pay.isna()).any():
        raise ValueError("pay (0, 1] araliginda olmali")
    bilinmeyen = set(p.arac_tipi) - set(b.arac.index) - {PARSIYEL}
    if bilinmeyen:
        raise ValueError(f"bilinmeyen arac_tipi: {sorted(map(str, bilinmeyen))}")
    yok = ~p.teslimat_id.isin(b.teslimat.index)
    if yok.any():
        raise ValueError(f"bilinmeyen teslimat_id {_ornek(p.teslimat_id[yok])}")
    t_tarih = p.teslimat_id.map(b.teslimat.tarih)
    farkli = t_tarih.to_numpy() != p.tarih.to_numpy()
    if farkli.any():
        raise ValueError(f"satir tarih'i teslimatin tarih'inden farkli: {_ornek(p.teslimat_id[farkli])}")

    # kapsama: olculen gunlerin her teslimati tam bir kez (paylar toplami 1)
    gunler = p.tarih.unique()
    gerekli = b.teslimat.index[b.teslimat.tarih.isin(gunler)]
    toplam = p.groupby("teslimat_id").pay.sum().reindex(gerekli, fill_value=0.0)
    eksik = toplam.index[toplam < 1 - EPS]
    if len(eksik):
        raise ValueError(f"planda eksik teslimat_id {_ornek(eksik)}")
    rotali = p.arac_tipi != PARSIYEL
    tekrar = set(toplam.index[toplam > 1 + EPS])
    tekrar |= set(p.teslimat_id[p.duplicated(["tarih", "rota_no", "teslimat_id"]) & rotali])
    if tekrar:
        raise ValueError(f"planda tekrar eden teslimat_id {_ornek(tekrar)}")

    par = p[~rotali]
    if len(par) and ((par.rota_no != -1).any() or (par.sira != 0).any() or par.cikis_dk.notna().any()):
        raise ValueError("parsiyel satir: rota_no -1, sira 0, cikis_dk bos olmali")
    r = p[rotali]
    if (r.rota_no < 0).any():
        raise ValueError("rotali satirda rota_no >= 0 olmali")
    hedef_no = r.teslimat_id.map(b.teslimat.hedef).map(b.dugum_no)
    if hedef_no.isna().any() or (b.max_tip[hedef_no.to_numpy(int)] < 0).any():
        raise ValueError("rotali teslimatin hedefi magaza_teslim'de yok")
    if (~p.kaynak.isin(b.dugum_no.index)).any():
        raise ValueError(f"bilinmeyen kaynak: {_ornek(p.kaynak[~p.kaynak.isin(b.dugum_no.index)])}")
    # kaynak serbest olsaydi rota aday tesisten (ana hat maliyetsiz) ya da parsiyel magazanin
    # kendisinden (km 0) cikabilirdi (R28)
    izinsiz = ~p.kaynak.isin(list(kaynaklar))
    if izinsiz.any():
        raise ValueError(f"izin verilmeyen kaynak (izinli: {sorted(map(str, kaynaklar))}): "
                         f"{_ornek(p.kaynak[izinsiz])}")
    g = r.groupby(["tarih", "rota_no"])
    if (g.arac_tipi.nunique() > 1).any() or (g.kaynak.nunique() > 1).any():
        raise ValueError("bir rotada tek arac_tipi ve tek kaynak olmali")
    if r.duplicated(["tarih", "rota_no", "sira"]).any():
        raise ValueError("rota icinde sira tekrar ediyor")
    r = r.sort_values(["tarih", "rota_no", "sira"])
    ilk = r.groupby(["tarih", "rota_no"]).cikis_dk.first()  # ilk dolu deger
    bas = r.groupby(["tarih", "rota_no"]).cikis_dk.nth(0)
    if bas.isna().any():
        raise ValueError("cikis_dk rotanin ilk satirinda dolu olmali")
    cik = r.groupby(["tarih", "rota_no"]).cikis_dk
    if ((cik.max() - cik.min()) > EPS).any():
        raise ValueError("bir rotada farkli cikis_dk degerleri")
    if (ilk < s.DEPO_HAZIR_DK - EPS).any():
        erken = ilk[ilk < s.DEPO_HAZIR_DK - EPS]
        raise ValueError(f"DEPO hazir saatinden ({s.DEPO_HAZIR_DK} dk) once kalkis: "
                         f"{len(erken)} rota, ilk {list(erken.index[:5])}")
    return p


# ---------------------------------------------------------------------------
# Zaman cizelgesi (rotalar birlikte, durak adim adim)
# ---------------------------------------------------------------------------


def _cizelge(r: pd.DataFrame, rota: pd.DataFrame, b: _Baglam, gizli: GizliGercek | None) -> dict:
    """`r`: rotali satirlar (tarih, rota_no, sira sirasiyla) + `ri` (rota indeksi), `k`
    (rota icindeki sira 0..), `hedef_no`, `hedef_rel`, `palet`. `rota`: rota basina
    `kaynak_no, cikis_dk, hiz, gun0`. `gizli` None ise butun carpanlar 1 (plan)."""
    R = len(rota)
    t = rota.cikis_dk.to_numpy(float).copy()
    kes = np.zeros(R)
    gor = np.zeros(R)
    konum = rota.kaynak_no.to_numpy(int).copy()
    hiz = rota.hiz.to_numpy(float)
    gun0 = rota.gun0.to_numpy(np.int64)
    lim, mola_dk, _, dinlenme_dk, _ = b.kural
    top = {a: np.zeros(R) for a in ("km", "surus", "mola", "dinlenme", "bekleme", "bosaltma")}
    n = len(r)
    varis, teslim = np.zeros(n), np.zeros(n)
    bekleme, bosaltma = np.zeros(n), np.zeros(n)

    def bacak(ri, hedef):
        surus = b.plan_dk[konum[ri], hedef] / hiz[ri]
        if gizli is not None:
            gun = gun0[ri] + np.floor_divide(t[ri], 1440).astype(np.int64)
            dk = np.mod(t[ri], 1440).astype(np.int64)
            surus = surus * gizli.trafik_carpani(gun, dk, konum[ri], hedef, b.bolge[hedef])
        yt, yk, yg, m, d = _sur(t[ri], kes[ri], gor[ri], surus, b.kural)
        t[ri], kes[ri], gor[ri] = yt, yk, yg
        top["km"][ri] += b.km[konum[ri], hedef]
        top["surus"][ri] += surus
        top["mola"][ri] += m
        top["dinlenme"][ri] += d
        konum[ri] = hedef

    ri_all = r.ri.to_numpy(int)
    k_all = r.k.to_numpy(int)
    hno_all = r.hedef_no.to_numpy(int)
    hrel_all = r.hedef_rel.to_numpy(np.int64)
    palet_all = r.palet.to_numpy(float)
    for k in range(int(k_all.max()) + 1 if n else 0):
        j = np.flatnonzero(k_all == k)
        ri, hedef = ri_all[j], hno_all[j]
        bacak(ri, hedef)
        varis[j] = t[ri]
        # bekleme: hedef gunden once -> hedef gunun pencere basi; ayni gun pencereden once
        gun = np.floor_divide(t[ri], 1440)
        bas = b.pencere_bas[hedef]
        basla = np.where(gun < hrel_all[j], hrel_all[j] * 1440 + bas,
                         np.where(t[ri] - gun * 1440 < bas, gun * 1440 + bas, t[ri]))
        w = basla - t[ri]
        kes[ri] = np.where(w >= mola_dk - EPS, 0.0, kes[ri])
        gor[ri] = np.where(w >= dinlenme_dk - EPS, 0.0, gor[ri])
        teslim[j] = basla
        bekleme[j] = w
        top["bekleme"][ri] += w
        bos = b.bos_sabit[hedef] + palet_all[j] * b.bos_palet[hedef]
        if gizli is not None:
            bgun = gun0[ri] + np.floor_divide(basla, 1440).astype(np.int64)
            bos = bos * gizli.bosaltma_carpani(bgun, hedef)
        bosaltma[j] = bos
        top["bosaltma"][ri] += bos
        t[ri] = basla + bos
    # donus bacagi
    ri = np.arange(R)
    bacak(ri, rota.kaynak_no.to_numpy(int))
    return {"varis": varis, "teslim": teslim, "bekleme_d": bekleme, "bosaltma_d": bosaltma,
            "donus": t.copy(), **top}


# ---------------------------------------------------------------------------
# Olcum cekirdegi
# ---------------------------------------------------------------------------


def rota_olc_cekirdek(
    plan: pd.DataFrame,
    tablolar: Mapping[str, pd.DataFrame],
    gizli: GizliGercek,
    hedef_varis: pd.Series | None = None,
    kaynaklar: Collection[str] = (DEPO,),
) -> RotaOlcumu:
    """Bir rota planini km, sure, TL ve ihlallere cevirir (modul belgesi).
    `hedef_varis`: teslimat_id indeksli hedef gun; verilmezse yayimlanan `varis_tarihi`.
    `kaynaklar`: plan satirlarinin cikabilecegi dugumler (rota ve parsiyel); disindaki
    kaynak `ValueError`. Varsayilan yalniz `DEPO`; ag olcumu acik tesislerin dugumlerini
    verir (aday tesisin ana hat maliyeti yalniz orada sayilir, R28).
    Oz filo yalniz `DEPO` kaynakli rotalara aittir; baska kaynaktan cikan her rota
    kiraliktir (`sefer_tl x KIRALIK_PRIM`)."""
    b = _baglam(tablolar)
    p = _dogrula(plan, b, kaynaklar)
    t = b.teslimat
    p["hedef"] = p.teslimat_id.map(t.hedef)
    p["palet"] = p.pay * p.teslimat_id.map(t.palet).astype(float)
    p["hacim_dm3"] = p.pay * p.teslimat_id.map(t.hacim_dm3).astype(float)
    p["agirlik_kg"] = p.pay * p.teslimat_id.map(t.agirlik_kg).astype(float)
    hedef_gun = t.varis_tarihi if hedef_varis is None else pd.to_datetime(hedef_varis)
    p["hedef_gun"] = p.teslimat_id.map(hedef_gun)
    if p.hedef_gun.isna().any():
        raise ValueError("hedef varis gunu bos olan teslimat")
    p["hedef_gun"] = p.hedef_gun.dt.normalize()

    # --- parsiyel ---
    par = p[p.arac_tipi == PARSIYEL].copy()
    par["km"] = b.km[par.kaynak.map(b.dugum_no).to_numpy(int), par.hedef.map(b.dugum_no).to_numpy(int)]
    par["tl"] = parsiyel_tl(par.palet.to_numpy(), par.km.to_numpy(), b.tarife)
    parsiyel = par[["tarih", "teslimat_id", "hedef", "kaynak", "pay", "palet", "km", "tl"]].reset_index(drop=True)

    # --- rotalar ---
    r = p[p.arac_tipi != PARSIYEL].sort_values(["tarih", "rota_no", "sira"], kind="stable").reset_index(drop=True)
    anahtar = ["tarih", "rota_no"]
    g = r.groupby(anahtar, sort=True)
    rota = g.agg(kaynak=("kaynak", "first"), arac_tipi=("arac_tipi", "first"),
                 cikis_dk=("cikis_dk", "first"), durak=("teslimat_id", "size"),
                 palet=("palet", "sum"), hacim_dm3=("hacim_dm3", "sum"),
                 agirlik_kg=("agirlik_kg", "sum")).reset_index()
    rota["kaynak_no"] = rota.kaynak.map(b.dugum_no).astype(int)
    rota["hiz"] = rota.arac_tipi.map(b.arac.hiz_carpani).astype(float)
    rota["gun0"] = (rota.tarih - s.PENCERE[0]).dt.days.astype(np.int64)
    if (rota.gun0 < 0).any():
        raise ValueError("pencereden once tarih")
    r["ri"] = g.ngroup()
    r["k"] = g.cumcount()
    r["hedef_no"] = r.hedef.map(b.dugum_no).astype(int)
    r["hedef_rel"] = (r.hedef_gun - r.tarih).dt.days.astype(np.int64)

    plan_c = _cizelge(r, rota, b, None)
    ger = _cizelge(r, rota, b, gizli)

    # --- durak ---
    teslim = ger["teslim"]
    tgun = np.floor_divide(teslim, 1440).astype(np.int64)
    hedef_no = r.hedef_no.to_numpy(int)
    gun_kaymasi = tgun > r.hedef_rel.to_numpy()
    pencere_ihlali = (teslim - tgun * 1440) > b.pencere_bit[hedef_no] + EPS
    durak = pd.DataFrame({
        "tarih": r.tarih, "rota_no": r.rota_no, "sira": r.sira, "teslimat_id": r.teslimat_id,
        "hedef": r.hedef, "pay": r.pay, "palet": r.palet, "hedef_gun": r.hedef_gun,
        "planlanan_varis_dk": plan_c["varis"], "gerceklesen_varis_dk": ger["varis"],
        "teslim_dk": teslim, "varis_gunu": r.tarih + pd.to_timedelta(tgun, unit="D"),
        "bekleme_dk": ger["bekleme_d"], "bosaltma_dk": ger["bosaltma_d"],
        "gun_kaymasi": gun_kaymasi, "pencere_ihlali": pencere_ihlali,
        "zamaninda": ~gun_kaymasi & ~pencere_ihlali,
    })

    # --- sefer ---
    a = b.arac
    tip = rota.arac_tipi
    kap = ((rota.palet > tip.map(a.palet) + EPS)
           | (rota.hacim_dm3 > tip.map(a.hacim_m3) * 1000 + EPS)
           | (rota.agirlik_kg > tip.map(a.agirlik_kg) + EPS))
    ust = pd.Series(b.max_tip[hedef_no], index=r.index).groupby(r.ri).min()
    kap = kap | (tip.map(b.tip_sira).to_numpy() > ust.to_numpy())
    sure = ger["donus"] - rota.cikis_dk.to_numpy(float)
    # oz filo kaynak basina; yalniz DEPO'nun oz araci vardir (modul belgesi, Filo)
    sira = (rota.sort_values(["tarih", "kaynak", "arac_tipi", "rota_no"])
            .groupby(["tarih", "kaynak", "arac_tipi"]).cumcount())
    oz_sayi = np.where(rota.kaynak.to_numpy() == DEPO, tip.map(b.oz_filo).to_numpy(), 0)
    kiralik = sira.reindex(rota.index).to_numpy() >= oz_sayi
    tl = (tip.map(a.sefer_tl).to_numpy() * np.where(kiralik, s.KIRALIK_PRIM, 1.0)
          + ger["km"] * tip.map(a.km_tl).to_numpy()
          + sure / 60 * tip.map(a.surucu_saat_tl).to_numpy())
    sefer = rota[["tarih", "rota_no", "kaynak", "arac_tipi", "cikis_dk", "durak",
                  "palet", "hacim_dm3", "agirlik_kg"]].assign(
        km=ger["km"], sure_dk=sure, surus_dk=ger["surus"], mola_dk=ger["mola"],
        dinlenme_dk=ger["dinlenme"], bekleme_dk=ger["bekleme"], bosaltma_dk=ger["bosaltma"],
        donus_dk=ger["donus"], tl=tl, kiralik=kiralik, kapasite_ihlali=kap.to_numpy(),
        surucu_ihlali=ger["surus"] > b.kural[4] + EPS,
        # rotada teslimi pencere bitisinden sonra baslayan durak (plan satiri) sayisi
        pencere_ihlali_durak=np.bincount(r.ri.to_numpy(int), weights=pencere_ihlali,
                                         minlength=len(rota)).astype(np.int64),
    )

    # --- ozet (teslimat duzeyinde: bir payi ihlalliyse teslimat ihlallidir) ---
    tes = durak.groupby("teslimat_id").agg(
        gun=("gun_kaymasi", "any"), pen=("pencere_ihlali", "any"), zam=("zamaninda", "all"))
    kap_hacim = sefer.arac_tipi.map(a.hacim_m3).to_numpy() * 1000
    oz = ~sefer.kiralik.to_numpy()
    tl_rota, tl_par = float(sefer.tl.sum()), float(parsiyel.tl.sum())
    ozet = {
        "km": float(sefer.km.sum()),
        "sure_saat": float(sefer.sure_dk.sum() / 60),
        "tl": tl_rota + tl_par,
        "tl_rota": tl_rota,
        "tl_parsiyel": tl_par,
        "rota": int(len(sefer)),
        "kiralik_rota": int(sefer.kiralik.sum()),
        "teslimat": int(len(tes)),
        "parsiyel_teslimat": int(parsiyel.teslimat_id.nunique()),
        "pencere_ihlali": int(tes.pen.sum()),
        "kapasite_ihlali": int(sefer.kapasite_ihlali.sum()),
        "surucu_ihlali": int(sefer.surucu_ihlali.sum()),
        "gun_kayan": int(tes.gun.sum()),
        "zamaninda_pay": float(tes.zam.mean()) if len(tes) else float("nan"),
        "hacim_dolulugu": float(sefer.hacim_dm3.sum() / kap_hacim.sum()) if len(sefer) else float("nan"),
        "hacim_dolulugu_oz": (float(sefer.hacim_dm3[oz].sum() / kap_hacim[oz].sum())
                              if oz.any() else float("nan")),
    }
    return RotaOlcumu(sefer=sefer, durak=durak, parsiyel=parsiyel, ozet=ozet)


# ---------------------------------------------------------------------------
# Lumoda'nin bugunku kurali (spec §5)
# ---------------------------------------------------------------------------


def lumoda_rota_plani(
    teslimat: pd.DataFrame,
    magaza: pd.DataFrame,
    mesafe: pd.DataFrame,
    magaza_teslim: pd.DataFrame,
    gunler: Sequence[pd.Timestamp] | None = None,
    kaynak: str = "DEPO",
) -> pd.DataFrame:
    """Lumoda'nin rota plani.

    - Gun ve sehir basina, magazalar `magaza_id` sirasiyla. Sehirler birlesmez, pencere
      gozetilmez. Kaynaktan yol km'si `PARSIYEL_ESIK_KM`'yi asan magaza parsiyel.
    - `kaynak` rotalarin ciktigi dugumdur (varsayilan Gebze, `DEPO`). Ag olcumu ayni
      kurali aday tesisten (kaynak = tesis dugumu) uygular; `teslimat.varis_tarihi`
      o zaman tesisin hesapladigi hedef gundur.
    - Arac tir kapasitesiyle acilir; ust tip, duraklarinin `max_arac_tipi`'lerinin en
      kucugudur. Siradaki teslimat (ust tip sinirinda) sigmazsa arac kapanir ve yuku
      tasiyan en kucuk tipe indirilir; teslimat yeni aracla baslar.
    - Tek basina ust tipe sigmayan teslimat (buyuk acilis/ilk dagitim): tam palet
      parcalariyla ust tipte dolu araclara bolunur, kalan parca yeni acik aracta kalir.
    - Kalkis: ilk duraga planlanan varis, teslimatin `varis_tarihi` gunu
      `LUMODA_ILK_VARIS_DK` olacak bicimde, planlanan sure (zorunlu molalar dahil) kadar
      geriden (asagi yuvarli dakika); `DEPO_HAZIR_DK`'dan erken olamaz.
    """
    arac = arac_tipi_tablosu().sort_values("palet", kind="stable").reset_index(drop=True)
    tipler = list(arac.arac_tipi)
    cap = arac[["palet", "hacim_m3", "agirlik_kg"]].to_numpy(float)
    cap[:, 1] *= 1000  # dm3
    hiz = arac.hiz_carpani.to_numpy(float)
    kural = surucu_kurali_tablosu()
    tip_sira = {x: i for i, x in enumerate(tipler)}

    t = teslimat
    if gunler is not None:
        t = t[t.tarih.isin(pd.to_datetime(list(gunler)).normalize())]
    depo = mesafe[mesafe.kaynak == kaynak].set_index("hedef")
    sehir = magaza.set_index("magaza_id").sehir
    ust = magaza_teslim.set_index("magaza_id").max_arac_tipi.map(tip_sira)
    t = t.assign(sehir=t.hedef.map(sehir), km=t.hedef.map(depo.km),
                 ilk_dk=t.hedef.map(depo.plan_dk), ust=t.hedef.map(ust))
    if t[["sehir", "km"]].isna().any().any():
        raise ValueError("teslimat hedefi magazada ya da mesafede yok")
    par = t.km > s.PARSIYEL_ESIK_KM
    if t.ust[~par].isna().any():
        raise ValueError("rotali teslimatin hedefi magaza_teslim'de yok")

    satir: list[tuple] = []
    for r in t[par].itertuples():
        satir.append((r.tarih, -1, kaynak, PARSIYEL, np.nan, 0, r.teslimat_id, 1.0))

    def sigar(yuk, u):
        return bool((yuk <= cap[u] + EPS).all())

    rot = t[~par].sort_values(["tarih", "hedef"], kind="stable")
    for tarih, gun in rot.groupby("tarih", sort=True):
        rota_no = 0
        sehirler = sorted(gun.groupby("sehir", sort=False), key=lambda x: x[1].hedef.min())
        for _, d in sehirler:
            acik: dict | None = None

            def kapat(a):
                nonlocal rota_no
                tip = next(i for i in range(a["ust"] + 1) if sigar(a["yuk"], i))
                ilk = a["satir"][0]
                hedef_rel = (ilk["varis"] - tarih).days
                gec = surus_suresi(ilk["ilk_dk"] / hiz[tip], kural)[0]
                cikis = max(float(np.floor(hedef_rel * 1440 + s.LUMODA_ILK_VARIS_DK - gec)),
                            float(s.DEPO_HAZIR_DK))
                for i, x in enumerate(a["satir"]):
                    satir.append((tarih, rota_no, kaynak, tipler[tip], cikis if i == 0 else np.nan,
                                  i + 1, x["id"], x["pay"]))
                rota_no += 1

            for x in d.itertuples():
                tam = np.array([x.palet, x.hacim_dm3, x.agirlik_kg], dtype=float)
                u = int(x.ust)
                bilgi = {"varis": x.varis_tarihi, "ilk_dk": x.ilk_dk}
                if acik is not None:
                    u2 = min(acik["ust"], u)
                    if sigar(acik["yuk"] + tam, u2):
                        acik["ust"] = u2
                        acik["yuk"] = acik["yuk"] + tam
                        acik["satir"].append({"id": x.teslimat_id, "pay": 1.0, **bilgi})
                        continue
                    kapat(acik)
                    acik = None
                if sigar(tam, u):
                    acik = {"ust": u, "yuk": tam, "satir": [{"id": x.teslimat_id, "pay": 1.0, **bilgi}]}
                    continue
                # bolme: ust tipe sigan tam palet parcalari
                palet = int(x.palet)
                birim = tam / palet
                parca = int(min(cap[u][0], np.floor(cap[u][1] / birim[1] + EPS),
                                np.floor(cap[u][2] / birim[2] + EPS)))
                if parca < 1:
                    raise ValueError(f"tek palet bile {tipler[u]} aracina sigmiyor: {x.teslimat_id}")
                kalan = palet
                while kalan > parca:
                    kapat({"ust": u, "yuk": birim * parca,
                           "satir": [{"id": x.teslimat_id, "pay": parca / palet, **bilgi}]})
                    kalan -= parca
                acik = {"ust": u, "yuk": birim * kalan,
                        "satir": [{"id": x.teslimat_id, "pay": kalan / palet, **bilgi}]}
            if acik is not None:
                kapat(acik)

    plan = pd.DataFrame(satir, columns=[*PLAN_SUTUNLARI, "pay"])
    plan["rota_no"] = plan.rota_no.astype(np.int64)
    plan["sira"] = plan.sira.astype(np.int64)
    plan["cikis_dk"] = plan.cikis_dk.astype(float)
    return plan.sort_values(["tarih", "rota_no", "sira"], kind="stable").reset_index(drop=True)

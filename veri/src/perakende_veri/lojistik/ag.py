"""Ag tasarimi: aday tesisler, ana hat tarifesi ve ag olcumu (spec §4.4, §5, §6).

Lumoda bugun tek depoyla calisir: Gebze (spec §5; `acik = ["GEBZE"]`). Ag dizisi ikinci bir
depo ya da aktarma noktasinin maliyeti ve teslim suresini ne kadar degistirdigini sorar.
`ag_olc_cekirdek` acik tesisleri ve (istege bagli) magaza atamasini alir; yillik maliyeti
ve teslim gununu dondurur.

Tesisler (`aday_tesis`, sabitler `ADAY_TESISLER`):

- **GEBZE** mevcut depodur; dugum tablosunda `DEPO` dugumudur. Her senaryoda aciktir.
  Gebze'den beslenen magazanin hedef gunu yayimlanan `varis_tarihi`'dir ve rotasi
  Lumoda'nin bugunku rotasidir (yalniz Gebze'de kalan magazalarla).
- **depo** turu stok tutar: Gebze'den haftalik tam tirla onceden beslenir (ISO haftasi
  basina `ceil(palet / tir palet)` tir). Magazaya hedef gun `tarih + transit_gun(tesis ->
  magaza)` (buyuk cember km, R1).
- **aktarma** turu stok tutmaz: gunun mali ana hatla tesise gider (gun basina
  `ceil(palet / tir palet)` tir), gece yol alir, sabah aktarilir. Hedef gun
  `tarih + max(transit_gun(DEPO -> tesis) + transit_gun(tesis -> magaza) - 1, 1)`.

Aktarma soyutlamasi: ana hat tirinin tesise varis saati ile son ayak rotasinin kalkisi
arasinda zaman baglantisi kurulmaz; yalniz gun kurali (yukarida) uygulanir.

Palet, rotalarin kullandigi `teslimat.palet`'tir (Lumoda koli kurali). El degistirme her
iki turde tesiste `el_degistirme_tl_palet x palet`'tir.

Varsayilan atama (`atama` verilmeyen magaza): once tesisten hesaplanan hedef gun (yukaridaki
kural; Gebze icin `transit_gun(DEPO -> magaza)`, yayimlanan gunle aynidir), sonra yol km,
esitlikte GEBZE ve `acik` sirasi. Boylece varsayilan atama hicbir magazayi Gebze'ye gore
geciktirmez (en yakin km bir aktarmayi gun kaybettirse de secerdi).

Son ayak: her acik tesis kendi magazalarina Lumoda'nin rota kuraliyla dagitir
(`lumoda_rota_plani`, `kaynak` = tesis dugumu, hedef gun tesisin hesabi; parsiyel esigi
tesisten olculur). Butun tesislerin planlari tek planda birlesir ve tek
`rota_olc_cekirdek` cagrisiyla ayni gizli gercekle olculur. Her tesisin kendi filosu
vardir: yayimlanan oz filo Gebze'nindir; aday tesisin butun rotalari kiraliktir
(`KIRALIK_PRIM`, temkinli varsayim: yeni tesis filosunu kiralar; rota olcumu oz arac
sirasini kaynak basina verir). `rota_no` gun icinde sehir sirasiyla verilir (sehrin o gunku
en kucuk magaza_id'si, sonra tesis sirasi, sonra tesisin kendi rota_no'su); Gebze'nin
rotalarinin kendi aralarindaki sirasi Lumoda'dakidir. Tek tesiste (`["GEBZE"]`) plan
Lumoda planinin kendisidir.

Teslim gunu (`teslim_gun`): gerceklesen gun - `tarih`. Rotali teslimatta en gec payin
teslim (bosaltma baslangici) gunu, parsiyelde hedef gun. Yol 0'da Lumoda'nin gerceklesen
gunu yayimlanan gundur (rota testi), bu yuzden `["GEBZE"]` yayimlanan (varis - tarih)
ortalamasini verir.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import rota
from . import sabitler as s
from .gizli import GizliGercek
from .rota import PARSIYEL, PLAN_SUTUNLARI, RotaOlcumu, lumoda_rota_plani, rota_olc_cekirdek
from .tasima import transit_gun

GEBZE = s.MEVCUT_TESIS
DEPO_DUGUM = "DEPO"  # Gorev 3-9'un Gebze dugum kimligi (degismez)
DEPO_TURU = s.DEPO_TURU
AKTARMA = s.AKTARMA_TURU
ANA_HAT_ARACI = "tir"
ADAY_SUTUNLARI = (
    "tesis_id", "sehir", "bolge", "enlem", "boylam", "tur", "yillik_sabit_tl", "acilis_tl",
    "kapasite_palet_hafta", "el_degistirme_tl_palet",
)
TABLO_ADLARI = (*rota.TABLO_ADLARI, "aday_tesis", "ana_hat_tarifesi")


@dataclass
class AgOlcumu:
    tesis: pd.DataFrame  # acik tesis basina maliyet ve akis
    teslimat: pd.DataFrame  # olculen teslimat basina tesis, hedef ve gerceklesen gun
    ana_hat: pd.DataFrame  # (tesis, gun ya da hafta) basina ana hat tirlari
    rota: RotaOlcumu  # birlesik son ayak planinin olcumu
    ozet: dict


# ---------------------------------------------------------------------------
# Aday tesisler ve ana hat tarifesi
# ---------------------------------------------------------------------------


def aday_tesis_tablosu() -> pd.DataFrame:
    """`ADAY_TESISLER` + bolge (`TESIS_BOLGE`), `ADAY_SUTUNLARI` sirasiyla. GEBZE ilk satir."""
    satir = []
    for tid, (sehir, enlem, boylam, tur, sabit, acilis, kap, el) in s.ADAY_TESISLER.items():
        if sehir not in s.TESIS_BOLGE:
            raise ValueError(f"TESIS_BOLGE'de olmayan tesis sehri: {sehir}")
        if tur not in (DEPO_TURU, AKTARMA):
            raise ValueError(f"bilinmeyen tesis turu: {tid} {tur}")
        satir.append((tid, sehir, s.TESIS_BOLGE[sehir], float(enlem), float(boylam), tur,
                      float(sabit), float(acilis), float(kap), float(el)))
    return pd.DataFrame(satir, columns=list(ADAY_SUTUNLARI))


def tesis_dugumu(tesis_id: str) -> str:
    """Tesisin dugum kimligi: GEBZE -> `DEPO`, aday -> kendi `tesis_id`'si."""
    return DEPO_DUGUM if tesis_id == GEBZE else tesis_id


def ana_hat_tarifesi_uret(mesafe: pd.DataFrame, arac_tipi: pd.DataFrame,
                          aday_tesis: pd.DataFrame | None = None) -> pd.DataFrame:
    """Gebze'den her aday tesise bir tam tir seferinin bedeli: `tesis_id, km, tir_sefer_tl`.

    Tesisler `aday_tesis` tablosundan (GEBZE disindakiler, tablo sirasiyla) okunur;
    verilmezse `aday_tesis_tablosu()` (planin arayuzu iki argumanlidir, varsayilan onun
    icin kalir).

    Lumoda'nin kendi tirinin maliyet modeli (rota olcumuyle ayni kalemler), gidis-donus,
    donus bos: `sefer_tl + 2 x km x km_tl + 2 x surus_suresi(plan_dk / hiz_carpani) / 60 x
    surucu_saat_tl`. Surus suresi zorunlu mola ve dinlenmeyi icerir (rota olcumu de surucuye
    gorevdeki butun sureyi oder). `km` ve `plan_dk` mesafe tablosunun DEPO -> tesis satiridir.
    """
    tir = arac_tipi.set_index("arac_tipi").loc[ANA_HAT_ARACI]
    if aday_tesis is None:
        aday_tesis = aday_tesis_tablosu()
    ids = [t for t in aday_tesis.tesis_id if t != GEBZE]
    m = mesafe[mesafe.kaynak == DEPO_DUGUM].set_index("hedef")
    eksik = [t for t in ids if t not in m.index]
    if eksik:
        raise ValueError(f"mesafede aday tesis dugumu yok: {eksik}")
    km = m.km[ids].to_numpy(float)
    surus = rota.surus_suresi(m.plan_dk[ids].to_numpy(float) / float(tir.hiz_carpani),
                              s.SURUCU_KURALI)
    tl = (float(tir.sefer_tl) + 2 * km * float(tir.km_tl)
          + 2 * surus / 60 * float(tir.surucu_saat_tl))
    return pd.DataFrame({"tesis_id": ids, "km": km, "tir_sefer_tl": tl})


# ---------------------------------------------------------------------------
# Dogrulama ve atama
# ---------------------------------------------------------------------------


def _dogrula(acik: Sequence[str], atama: Mapping[str, str] | None,
             aday: pd.DataFrame, dugum: pd.DataFrame) -> list[str]:
    """Acik tesisleri GEBZE once siralar; hatalarda `ValueError`."""
    acik = [str(x) for x in acik]
    if not acik:
        raise ValueError("acik tesis listesi bos")
    if len(set(acik)) != len(acik):
        raise ValueError(f"acik'ta tekrar eden tesis: {acik}")
    bilinmeyen = sorted(set(acik) - set(aday.index))
    if bilinmeyen:
        raise ValueError(f"bilinmeyen tesis: {bilinmeyen}")
    if GEBZE not in acik:
        raise ValueError(f"{GEBZE} (mevcut depo) her zaman acik olmali")
    if atama:
        magazalar = set(dugum.dugum_id[dugum.tip == "magaza"])
        bil_m = sorted(set(atama) - magazalar)
        if bil_m:
            raise ValueError(f"atamada bilinmeyen magaza: {bil_m[:10]}")
        bil_t = sorted(set(atama.values()) - set(aday.index))
        if bil_t:
            raise ValueError(f"atamada bilinmeyen tesis: {bil_t}")
        kapali = sorted(set(atama.values()) - set(acik))
        if kapali:
            raise ValueError(f"atama acik olmayan tesis gosteriyor: {kapali}")
    yok = [x for x in acik if tesis_dugumu(x) not in set(dugum.dugum_id)]
    if yok:
        raise ValueError(f"dugum tablosunda aday tesis dugumu yok: {yok}")
    return [GEBZE] + [x for x in acik if x != GEBZE]


def _hedef_gun(tesis_id: np.ndarray, hedef: np.ndarray, aday: pd.DataFrame,
               hava: pd.Series) -> np.ndarray:
    """Tesisten hesaplanan hedef gun (tarih'e gore gun): depo `transit(tesis -> magaza)`,
    aktarma `max(transit(DEPO -> tesis) + transit(tesis -> magaza) - 1, 1)`. GEBZE depo
    turudur: `transit(DEPO -> magaza)`. `hava`: (kaynak, hedef) indeksli buyuk cember km."""
    tesis_id = np.asarray(tesis_id, dtype=object)
    kaynak = np.array([tesis_dugumu(x) for x in tesis_id], dtype=object)
    h_tm = hava.reindex(pd.MultiIndex.from_arrays([kaynak, np.asarray(hedef, dtype=object)]))
    h_dt = hava.reindex(pd.MultiIndex.from_arrays([np.full(len(kaynak), DEPO_DUGUM), kaynak]))
    if h_tm.isna().any() or h_dt.isna().any():
        raise ValueError("mesafede tesis-magaza cifti eksik")
    tr_tm = transit_gun(h_tm.to_numpy())
    tr_dt = transit_gun(h_dt.to_numpy())
    tur = aday.tur.reindex(tesis_id).to_numpy()
    return np.where(tur == AKTARMA, np.maximum(tr_dt + tr_tm - 1, 1), tr_tm).astype(np.int64)


def varsayilan_atama(acik: Sequence[str], dugum: pd.DataFrame, mesafe: pd.DataFrame,
                     aday_tesis: pd.DataFrame) -> pd.Series:
    """Magaza -> tesis (sozluksel): once hesaplanan hedef gun (`_hedef_gun`), sonra
    tesisten yol km; esitlikte GEBZE, sonra `acik` sirasi. `acik` GEBZE'yi icermeli."""
    sira = [GEBZE] + [x for x in acik if x != GEBZE]
    aday = aday_tesis.set_index("tesis_id")
    magazalar = dugum.dugum_id[dugum.tip == "magaza"].to_numpy(dtype=object)
    mes = mesafe.set_index(["kaynak", "hedef"])
    gun, km = {}, {}
    for x in sira:
        gun[x] = _hedef_gun(np.full(len(magazalar), x, dtype=object), magazalar, aday, mes.hava_km)
        km[x] = mes.km.reindex(pd.MultiIndex.from_product([[tesis_dugumu(x)], magazalar])).to_numpy()
    gun, km = pd.DataFrame(gun, index=magazalar), pd.DataFrame(km, index=magazalar)
    if km.isna().any().any():
        raise ValueError("mesafede tesis-magaza cifti eksik")
    # en erken gune sahip olmayan tesisi km'de disari it; idxmin esitlikte ilk sutunu (sira) alir
    en_erken = gun.min(axis=1)
    km = km.where(gun.eq(en_erken, axis=0), np.inf)
    return km.idxmin(axis=1).rename("tesis_id")


def _atama(sira: list[str], atama: Mapping[str, str] | None, dugum: pd.DataFrame,
           mesafe: pd.DataFrame, aday_tesis: pd.DataFrame) -> pd.Series:
    """Magaza -> tesis: `varsayilan_atama`, `atama` verdigi magazalarda onu gecersiz kilar."""
    sec = varsayilan_atama(sira, dugum, mesafe, aday_tesis)
    if atama:
        sec.update(pd.Series(dict(atama), dtype=object))
    return sec


def _gun_sayisi(gunler, tum_tarih: pd.Series) -> tuple[pd.DatetimeIndex | None, int]:
    """Olculecek gunler ve yilliklastirma paydasi D = 7 x kapsanan ISO haftasi (R13).

    `gunler` verilirse bitisik (ardisik takvim gunleri) olmali ve pazartesi baslamali;
    verilmezse teslimat tablosunun ilk ve son `tarih`'inin haftalari arasindaki butun
    haftalar sayilir (tam pencere 2023-01-02 .. 2025-12-29: 157 hafta, D = 1099).
    """
    if gunler is None:
        bas, son = tum_tarih.min(), tum_tarih.max()
        gun = None
    else:
        gun = pd.DatetimeIndex(pd.to_datetime(list(gunler))).normalize().unique().sort_values()
        if len(gun) == 0:
            raise ValueError("gunler bos")
        if len(gun) > 1 and (np.diff(gun.asi8) != 86_400 * 10**9).any():
            raise ValueError("gunler bitisik (ardisik takvim gunleri) olmali")
        if gun[0].weekday() != 0:
            raise ValueError("gunler pazartesi baslamali (ISO haftasi)")
        bas, son = gun[0], gun[-1]
    pzt_bas = bas - pd.Timedelta(bas.weekday(), unit="D")
    pzt_son = son - pd.Timedelta(son.weekday(), unit="D")
    return gun, 7 * ((pzt_son - pzt_bas).days // 7 + 1)


def _birlestir(planlar: list[pd.DataFrame], hedef: pd.Series, sehir: pd.Series) -> pd.DataFrame:
    """Tesis planlarini birlestirir; rotali satirlarin `rota_no`'sunu gun icinde
    (sehrin en kucuk magaza_id'si, tesis sirasi, tesisin rota_no'su) sirasiyla yeniden verir."""
    p = pd.concat(planlar, ignore_index=True)
    rot = (p.arac_tipi != PARSIYEL).to_numpy()
    r = p[rot].copy()
    if len(r):
        r["_hedef"] = r.teslimat_id.map(hedef)
        r["_sehir"] = r._hedef.map(sehir)
        r["_smin"] = r.groupby(["tarih", "_tesis", "_sehir"])._hedef.transform("min")
        k = (r.groupby(["tarih", "_tesis", "rota_no"], sort=False)._smin.first()
             .reset_index().sort_values(["tarih", "_smin", "_tesis", "rota_no"], kind="stable"))
        k["yeni"] = k.groupby("tarih").cumcount().astype(np.int64)
        yeni = r[["tarih", "_tesis", "rota_no"]].merge(
            k[["tarih", "_tesis", "rota_no", "yeni"]], on=["tarih", "_tesis", "rota_no"],
            how="left").yeni.to_numpy()
        p.loc[rot, "rota_no"] = yeni
    p["rota_no"] = p.rota_no.astype(np.int64)
    p = p.sort_values(["tarih", "rota_no", "sira"], kind="stable").reset_index(drop=True)
    return p[[*PLAN_SUTUNLARI, "pay"]]


# ---------------------------------------------------------------------------
# Olcum
# ---------------------------------------------------------------------------


def ag_olc_cekirdek(
    acik: Sequence[str],
    tablolar: Mapping[str, pd.DataFrame],
    gizli: GizliGercek,
    atama: Mapping[str, str] | None = None,
    gunler: Sequence[pd.Timestamp] | None = None,
) -> AgOlcumu:
    """Acik tesislerle agin donem maliyetini olcer ve yillik maliyete cevirir.

    - `acik`: tesis_id'ler; GEBZE zorunlu. Lumoda: `["GEBZE"]`.
    - `atama`: magaza_id -> tesis_id (yalniz acik tesis). Verilmeyen magaza
      `varsayilan_atama`'yla (once hesaplanan hedef gun, sonra yol km; esitlikte GEBZE).
    - `gunler`: olculecek cikis gunleri; verilmezse butun teslimatlar.
    - `tablolar`: rota olcumunun tablolari (`dugum` ve `mesafe` aday tesis dugumleriyle) +
      `aday_tesis`, `ana_hat_tarifesi`.

    - `gunler` bitisik olmali ve pazartesi baslamali (yoksa `ValueError`).

    Yillik maliyet (D = 7 x olculen gunlerin kapsadigi ISO haftasi sayisi; `gunler`
    verilmezse teslimat tablosunun ilk ve son `tarih`'inin haftalari arasi, tam pencerede
    157 hafta, D = 1099; yarim kalan son hafta tam hafta sayilir):

        yillik_tl = (son_ayak_tl + ana_hat_tl + el_degistirme_tl) x 365 / D
                    + sum(acik tesislerin yillik_sabit_tl)
                    + sum(acik tesislerin acilis_tl) / TESIS_OMRU_YIL

    Donem kalemleri olculen gunlerin toplamidir: son ayak = birlesik planin rota ve parsiyel
    TL'si; ana hat = tir sayisi x `tir_sefer_tl` (aktarma gun basina, depo ISO haftasi
    basina; `gunler` haftayi bolerse hafta yalniz olculen gunleriyle sayilir); el
    degistirme = tesisin palet x `el_degistirme_tl_palet`'i.

    Kapasite: tesisin ISO haftasi palet toplami `kapasite_palet_hafta`'yi asarsa
    `kapasite_ihlali_hafta` bir artar; plan reddedilmez.
    """
    for ad in ("aday_tesis", "dugum", "mesafe"):
        if ad not in tablolar:
            raise ValueError(f"tablolar eksik: {ad}")
    aday = tablolar["aday_tesis"].set_index("tesis_id")
    dugum = tablolar["dugum"]
    sira = _dogrula(acik, atama, aday, dugum)
    if gunler is not None:
        _gun_sayisi(gunler, pd.Series(dtype="datetime64[ns]"))  # tablolardan once dogrula
    eksik = [a for a in TABLO_ADLARI if a not in tablolar]
    if eksik:
        raise ValueError(f"tablolar eksik: {eksik}")
    turler = set(aday.tur[sira])
    if turler - {DEPO_TURU, AKTARMA}:
        raise ValueError(f"bilinmeyen tesis turu: {sorted(turler - {DEPO_TURU, AKTARMA})}")

    tum = tablolar["teslimat"]
    gun, gun_sayisi = _gun_sayisi(gunler, tum.tarih)
    t = tum if gun is None else tum[tum.tarih.isin(gun)]
    if len(t) == 0:
        raise ValueError("olculecek teslimat yok")
    mesafe = tablolar["mesafe"]
    tesis_of = _atama(sira, atama, dugum, mesafe, tablolar["aday_tesis"])
    if (~t.hedef.isin(tesis_of.index)).any():
        raise ValueError("teslimat hedefi dugumde magaza degil")

    # --- tesis ve hedef gun ---
    tt = t[["teslimat_id", "tarih", "hedef", "adet", "palet", "varis_tarihi"]].copy()
    tt["tesis_id"] = tt.hedef.map(tesis_of)
    tur = tt.tesis_id.map(aday.tur).to_numpy()
    hava = mesafe.set_index(["kaynak", "hedef"]).hava_km
    rel = _hedef_gun(tt.tesis_id.to_numpy(), tt.hedef.to_numpy(), aday, hava)
    hesap = tt.tarih + pd.to_timedelta(rel, unit="D")
    gebze = (tt.tesis_id == GEBZE).to_numpy()
    tt["hedef_gun"] = hesap.where(~gebze, tt.varis_tarihi).dt.normalize()

    # --- son ayak: tesis basina Lumoda plani, birlesik olcum ---
    magaza = dugum.loc[dugum.tip == "magaza", ["dugum_id", "sehir"]].rename(
        columns={"dugum_id": "magaza_id"})
    planlar = []
    for i, x in enumerate(sira):
        sec = (tt.tesis_id == x).to_numpy()
        if not sec.any():
            continue
        alt = t[sec].assign(varis_tarihi=tt.hedef_gun[sec].to_numpy())
        p = lumoda_rota_plani(alt, magaza, mesafe, tablolar["magaza_teslim"],
                              kaynak=tesis_dugumu(x))
        planlar.append(p.assign(_tesis=i))
    plan = _birlestir(planlar, t.set_index("teslimat_id").hedef,
                      magaza.set_index("magaza_id").sehir)
    hedef_varis = pd.Series(tt.hedef_gun.to_numpy(), index=tt.teslimat_id.to_numpy())
    olc = rota_olc_cekirdek(plan, tablolar, gizli, hedef_varis,
                            kaynaklar=[tesis_dugumu(x) for x in sira])

    # --- gerceklesen teslim gunu ---
    ger = olc.durak.groupby("teslimat_id").varis_gunu.max()
    tt["parsiyel"] = tt.teslimat_id.isin(olc.parsiyel.teslimat_id).to_numpy()
    tt["teslim_gunu"] = tt.teslimat_id.map(ger).where(~tt.parsiyel, tt.hedef_gun)
    if tt.teslim_gunu.isna().any():
        raise ValueError("olcumde teslim gunu bulunamayan teslimat")
    tt["hedef_gun_sayisi"] = (tt.hedef_gun - tt.tarih).dt.days.astype(np.int64)
    tt["teslim_gun"] = (tt.teslim_gunu - tt.tarih).dt.days.astype(np.int64)
    tt["hafta"] = tt.tarih - pd.to_timedelta(tt.tarih.dt.weekday, unit="D")

    # --- ana hat ---
    tir_palet = float(tablolar["arac_tipi"].set_index("arac_tipi").palet[ANA_HAT_ARACI])
    tarife = tablolar["ana_hat_tarifesi"].set_index("tesis_id").tir_sefer_tl
    ah = tt[~gebze].assign(tur=tur[~gebze])
    eksik_tarife = sorted(set(ah.tesis_id) - set(tarife.index))
    if eksik_tarife:
        raise ValueError(f"ana hat tarifesinde olmayan tesis: {eksik_tarife}")
    ah = ah.assign(donem=ah.tarih.where(ah.tur == AKTARMA, ah.hafta))
    ana_hat = (ah.groupby(["tesis_id", "tur", "donem"], sort=True)
               .agg(teslimat=("teslimat_id", "size"), palet=("palet", "sum")).reset_index())
    ana_hat["tir"] = np.ceil(ana_hat.palet.to_numpy(float) / tir_palet).astype(np.int64)
    ana_hat["tl"] = ana_hat.tir * ana_hat.tesis_id.map(tarife).astype(float)

    # --- tesis tablosu ---
    son_ayak = pd.concat([olc.sefer[["kaynak", "tl"]], olc.parsiyel[["kaynak", "tl"]]])
    son_ayak = son_ayak.groupby("kaynak").tl.sum()
    haftalik = tt.groupby(["tesis_id", "hafta"]).palet.sum()
    yil = 365.0 / gun_sayisi
    satir = []
    for x in sira:
        a = aday.loc[x]
        b = tt[tt.tesis_id == x]
        h = haftalik[x] if x in haftalik.index.get_level_values(0) else pd.Series(dtype=float)
        ahx = ana_hat[ana_hat.tesis_id == x]
        son = float(son_ayak.get(tesis_dugumu(x), 0.0))
        el = float(a.el_degistirme_tl_palet) * float(b.palet.sum())
        ah_tl = float(ahx.tl.sum())
        sabit = float(a.yillik_sabit_tl)
        acilis = float(a.acilis_tl) / s.TESIS_OMRU_YIL
        satir.append({
            "tesis_id": x, "tur": a.tur, "magaza": int(b.hedef.nunique()),
            "teslimat": int(len(b)), "adet": int(b.adet.sum()), "palet": int(b.palet.sum()),
            "son_ayak_tl": son, "ana_hat_tir": int(ahx.tir.sum()), "ana_hat_tl": ah_tl,
            "el_degistirme_tl": el, "yillik_sabit_tl": sabit, "yillik_acilis_tl": acilis,
            "hafta_palet_max": float(h.max()) if len(h) else 0.0,
            "kapasite_palet_hafta": float(a.kapasite_palet_hafta),
            "kapasite_ihlali_hafta": int((h > float(a.kapasite_palet_hafta)).sum()),
            "yillik_tl": (son + ah_tl + el) * yil + sabit + acilis,
        })
    tesis = pd.DataFrame(satir)

    # --- ozet ---
    donem_son = float(olc.ozet["tl"])
    donem_ah = float(ana_hat.tl.sum())
    donem_el = float(tesis.el_degistirme_tl.sum())
    sabit = float(tesis.yillik_sabit_tl.sum())
    acilis = float(aday.acilis_tl[sira].sum()) / s.TESIS_OMRU_YIL
    w = tt.adet.to_numpy(float)
    ozet = {
        "acik": list(sira),
        "gun_sayisi": int(gun_sayisi),
        "yillik_tl": (donem_son + donem_ah + donem_el) * 365.0 / gun_sayisi + sabit + acilis,
        "yillik_son_ayak_tl": donem_son * yil,
        "yillik_ana_hat_tl": donem_ah * yil,
        "yillik_el_degistirme_tl": donem_el * yil,
        "yillik_sabit_tl": sabit,
        "yillik_acilis_tl": acilis,
        "donem_son_ayak_tl": donem_son,
        "donem_ana_hat_tl": donem_ah,
        "donem_el_degistirme_tl": donem_el,
        "ana_hat_tir": int(ana_hat.tir.sum()),
        "ort_teslim_gun": float((tt.teslim_gun.to_numpy() * w).sum() / w.sum()),
        "en_kotu_teslim_gun": int(tt.teslim_gun[tt.adet > 0].max()),
        "ort_hedef_gun": float((tt.hedef_gun_sayisi.to_numpy() * w).sum() / w.sum()),
        "kapasite_ihlali_hafta": int(tesis.kapasite_ihlali_hafta.sum()),
        "teslimat": int(len(tt)),
        "parsiyel_teslimat": int(tt.parsiyel.sum()),
        "gun_kayan": int(olc.ozet["gun_kayan"]),
        "zamaninda_pay": float(olc.ozet["zamaninda_pay"]),
    }
    teslimat = tt[["teslimat_id", "tarih", "hedef", "tesis_id", "adet", "palet", "parsiyel",
                   "hedef_gun", "hedef_gun_sayisi", "teslim_gunu", "teslim_gun"]].reset_index(drop=True)
    return AgOlcumu(tesis=tesis, teslimat=teslimat, ana_hat=ana_hat, rota=olc, ozet=ozet)

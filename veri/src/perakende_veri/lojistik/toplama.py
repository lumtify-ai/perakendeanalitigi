"""Toplama: emirler, satirlar, kadro, Lumoda'nin toplama plani ve toplama olcum cekirdegi.

Tablolar
--------
- `toplama_emri` (emir_id): `tip` ("magaza" | "online"), `hedef`, `tarih`, `dusme_dk`,
  `kesim_dk`. Magaza emri teslimat basina birdir (`M-<teslimat_id>`), cikis gunu
  `MAGAZA_EMIR_DUSME_DK`'da duser, kesimi `DEPO_HAZIR_DK`. Online emir fis basina
  birdir (`O-<fis_id>`, hedef "ONL"), `dusme_dk = saat_dk`; `ONLINE_KESIM_DK`'dan once
  dusenin kesimi ayni gun `ONLINE_KESIM_DK`, sonra dusenin ertesi gun (`+1440`).
  Dakikalar emrin kendi `tarih`'ine goredir.
- `toplama_satiri` (emir_id, urun_id): `adet`, `lokasyon_id` (Lumoda yerlesiminde
  urunun o tarihteki gozu).
- `toplayici` (`toplayici_id, toplayici_no`) ve `vardiya` (`haftanin_gunu, vardiya,
  bas_dk, bit_dk, kisi`). Kadro kurali (`vardiya_kadrosu`): bir hafta gununde vardiyalar
  `(bas_dk, bit_dk, vardiya)` sirasiyla, kisileri `toplayici_no` sirasiyla 0'dan doldurur.
  Ayni no her hafta ayni vardiyadadir.

ToplamaPlani
------------
`pd.DataFrame`: `tarih, tur_no, sira, emir_id, urun_id, adet, lokasyon_id`.
`tarih` is gunudur; `(tarih, tur_no)` bir turdur (gun icinde tekil), `sira` tur
icindeki yurume sirasidir. Plan satirin gozunu da tasir: yerlesim yontemleri planin
`lokasyon_id`'lerini degistirerek karsilastirilir.

Olcum (`toplama_olc_cekirdek`)
------------------------------
Motor sabittir, plan degisir. Yayimlanan tablolari `tablolar` sozlugunden (gelecekteki
yayim adlariyla: `TABLO_ADLARI`), gizli gercegi yalniz `gizli` argumanindan okur.

Yurutme modeli (gun basina, dakika, is gununun 00:00'ina gore):
  1. Turlar `tur_no` sirasiyla atanir. Tur, o gun vardiyasi olan toplayicilardan ilk
     bosalana gider (bosalma = max(onceki turunun bitisi, vardiya basi)); esitlikte
     kucuk `toplayici_no`. Baslangic = max(bosalma, turdaki emirlerin en gec etkin
     `dusme_dk`'si). Etkin dusme = `dusme_dk - 1440 x (is gunu - emir tarihi)`.
  2. Toplayici vardiya bitisinden sonra yeni tur baslatmaz; vardiyada baslayan tur
     vardiya sonunu asabilir (fazla mesai, toplayici-saate girer). O gun hicbir
     toplayici turu vardiyasinda baslatamiyorsa (birikme), tur ilk bosalan
     toplayiciya mesai disi verilir ve `mesai_disi` sayilir (hata degil; gizli hiz
     planin bilemeyecegi bir sey oldugundan Lumoda'nin plani da birikebilir).
  3. Turun serbest kalisi (en gec etkin dusme) gunun son vardiya bitisinden sonraysa
     plan hatalidir (`ValueError`): o tur baska gune konmalidir.
  4. Tur suresi (sn) = [yurume / (YURUME_HIZI x hiz) + Σ arama + adet x ADET_ALMA_SN / hiz]
     / sikisiklik. `sikisiklik_carpani` bir HIZ carpanidir (<= 1); brief'teki "x
     sikisiklik" sure icin 1 / carpan demektir.
       - yurume: P-SEVK'ten `sira` sirasiyla gozler ve P-SEVK'e donus (`yurume_m`).
       - arama: satir basina `arama_sn(seviye, gun, lokasyon_no)`; anahtar (gun, goz),
         plandan bagimsiz.
       - hiz: `toplayici_hizi(gun, toplayici_no, vardiya_ici_dk)`; vardiya_ici_dk =
         asagi yuvarli (baslangic - vardiya basi). Anahtar (gun, toplayici).
       - sikisiklik: baslangic aninda mesgul toplayici sayisi + 1. Mesgul = daha once
         atanmis son turu baslangici kapsayan toplayici (atama sirasi nedenseldir;
         baslangiclar artan oldugunda gercek eszamanli sayidir).
  5. Kesim: emrin bitisi (son turunun bitisi, emrin kendi tarihine gore dakika)
     `kesim_dk`'yi asarsa `kesimi_kacirdi`. Magaza emrinde kesim DEPO_HAZIR_DK.

Ortak rastgele sayi: bir satirin arama cekilisi (gun, goz) ve bir toplayicinin hizi
(gun, toplayici, dakika) plandaki baska hicbir seye bagli degildir; gunler birbirinden
bagimsiz olculur (her gun kadro sifirdan baslar).

Dogrulama (Review Focus 4): olculen gunler `gunler` (verilmezse planin tarihleri). Bu
gunlerin emirleri ve bu gunlerde toplanan emirler planda tam bir kez olmali: eksik,
tekrar eden, adeti farkli, `toplama_satiri`'nda olmayan satir, bilinmeyen emir_id ya da
lokasyon_id, tur icinde tekrar eden sira -> `ValueError`. Magaza emri yalniz kendi
gununde, online emir kendi gununde ya da sonra toplanir.
"""

from __future__ import annotations

import heapq
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import sabitler as s
from .depo import lokasyon_ata, yurume_m
from .gizli import MAX_TOPLAYICI, GizliGercek

MAGAZA, ONLINE = "magaza", "online"
PLAN_SUTUNLARI = ("tarih", "tur_no", "sira", "emir_id", "urun_id", "adet", "lokasyon_id")
TABLO_ADLARI = ("toplama_emri", "toplama_satiri", "depo_lokasyon", "urun_fizik", "toplayici",
                "vardiya")
BASLANGIC = "P-SEVK"  # turlar sevk hazirliktan cikar ve oraya doner
EPS = 1e-9
PARCA = 4_000_000  # yurume_m cagrisi basina bacak (bellek)
GUN = np.timedelta64(1, "D")


@dataclass
class ToplamaOlcumu:
    tur: pd.DataFrame  # tur basina
    emir: pd.DataFrame  # butun turlari olculen emir basina
    ozet: dict


def _ornek(x) -> str:
    x = sorted(set(map(str, x)))
    return f"{len(x)} adet: {x[:10]}{' ...' if len(x) > 10 else ''}"


# ---------------------------------------------------------------------------
# Emirler ve satirlar
# ---------------------------------------------------------------------------


def toplama_emri_uret(teslimat: pd.DataFrame, online_satis: pd.DataFrame) -> pd.DataFrame:
    """`emir_id, tip, hedef, tarih, dusme_dk, kesim_dk` (emir_id sirasiyla)."""
    m = pd.DataFrame({
        "emir_id": "M-" + teslimat.teslimat_id.astype(str).to_numpy(object),
        "tip": MAGAZA,
        "hedef": teslimat.hedef.astype(str).to_numpy(object),
        "tarih": teslimat.tarih.to_numpy("datetime64[ns]"),
        "dusme_dk": np.int64(s.MAGAZA_EMIR_DUSME_DK),
        "kesim_dk": np.int64(s.DEPO_HAZIR_DK),
    })
    fis = online_satis[["fis_id", "tarih", "saat_dk"]].drop_duplicates()
    if fis.fis_id.duplicated().any():
        raise ValueError(f"fis basina tek tarih ve saat olmali: {_ornek(fis.fis_id[fis.fis_id.duplicated()])}")
    dusme = fis.saat_dk.to_numpy(np.int64)
    if len(dusme) and (dusme.min() < 0 or dusme.max() >= 1440):
        raise ValueError("saat_dk 0..1439 olmali")
    o = pd.DataFrame({
        "emir_id": "O-" + fis.fis_id.astype(str).to_numpy(object),
        "tip": ONLINE,
        "hedef": "ONL",
        "tarih": fis.tarih.to_numpy("datetime64[ns]"),
        "dusme_dk": dusme,
        "kesim_dk": np.where(dusme < s.ONLINE_KESIM_DK, s.ONLINE_KESIM_DK,
                             s.ONLINE_KESIM_DK + 1440).astype(np.int64),
    })
    e = pd.concat([m, o], ignore_index=True)
    if e.emir_id.duplicated().any():
        raise ValueError("emir_id tekrar ediyor")
    return e.sort_values("emir_id", kind="stable").reset_index(drop=True)


def toplama_satiri_uret(emir: pd.DataFrame, teslimat_satiri: pd.DataFrame,
                        online_satis: pd.DataFrame, yerlesim: pd.DataFrame) -> pd.DataFrame:
    """`emir_id, urun_id, adet, lokasyon_id`. Magaza satirlari teslimat_satiri, online
    satirlari fis basina urun toplami (kaynak sirasiyla). Goz, emrin tarihinde gecerli
    Lumoda yerlesimidir; gozu olmayan satir hata verir."""
    ms = pd.DataFrame({
        "emir_id": "M-" + teslimat_satiri.teslimat_id.astype(str).to_numpy(object),
        "urun_id": teslimat_satiri.urun_id.astype(str).to_numpy(object),
        "adet": teslimat_satiri.adet.to_numpy(np.int64),
    })
    os_ = online_satis[["fis_id", "urun_id", "adet"]]
    if os_.duplicated(["fis_id", "urun_id"]).any():
        os_ = os_.groupby(["fis_id", "urun_id"], sort=False, as_index=False).adet.sum()
    os_ = pd.DataFrame({
        "emir_id": "O-" + os_.fis_id.astype(str).to_numpy(object),
        "urun_id": os_.urun_id.astype(str).to_numpy(object),
        "adet": os_.adet.to_numpy(np.int64),
    })
    st = pd.concat([ms, os_], ignore_index=True)
    if (st.adet <= 0).any():
        raise ValueError("toplama satirinda adet pozitif olmali")
    ei = pd.Index(emir.emir_id).get_indexer(st.emir_id)
    if (ei < 0).any():
        raise ValueError(f"toplama_emri'nde olmayan emir: {_ornek(st.emir_id[ei < 0])}")
    tarih = emir.tarih.to_numpy("datetime64[ns]")[ei]
    lok = lokasyon_ata(yerlesim, st.urun_id.to_numpy(), tarih)
    yok = pd.isna(lok)
    if yok.any():
        raise ValueError(f"yerlesimde gozu olmayan satir: {_ornek(st.urun_id[yok])}")
    st["lokasyon_id"] = lok
    return st


# ---------------------------------------------------------------------------
# Kadro
# ---------------------------------------------------------------------------


def vardiya_tablosu() -> pd.DataFrame:
    """`haftanin_gunu, vardiya, bas_dk, bit_dk, kisi` (`sabitler.VARDIYALAR`)."""
    satir = [(g, ad, bas, bit, kisi) for g, vs in sorted(s.VARDIYALAR.items())
             for ad, bas, bit, kisi in vs]
    v = pd.DataFrame(satir, columns=["haftanin_gunu", "vardiya", "bas_dk", "bit_dk", "kisi"])
    for c in ("haftanin_gunu", "bas_dk", "bit_dk", "kisi"):
        v[c] = v[c].astype(np.int64)
    return v


def toplayici_tablosu(vardiya: pd.DataFrame | None = None) -> pd.DataFrame:
    """`toplayici_id, toplayici_no`: en kalabalik gunun kisi sayisi kadar toplayici."""
    v = vardiya_tablosu() if vardiya is None else vardiya
    n = int(v.groupby("haftanin_gunu").kisi.sum().max())
    return pd.DataFrame({"toplayici_id": [f"TP{i:03d}" for i in range(n)],
                         "toplayici_no": np.arange(n, dtype=np.int64)})


def vardiya_kadrosu(vardiya: pd.DataFrame, toplayici: pd.DataFrame) -> pd.DataFrame:
    """`haftanin_gunu, vardiya, toplayici_id, toplayici_no, bas_dk, bit_dk` (modul belgesi)."""
    v = vardiya
    if v.duplicated(["haftanin_gunu", "vardiya"]).any():
        raise ValueError("vardiya tablosunda tekrar eden (haftanin_gunu, vardiya)")
    if not v.haftanin_gunu.isin(range(7)).all():
        raise ValueError("haftanin_gunu 0..6 olmali")
    if ((v.bas_dk < 0) | (v.bit_dk <= v.bas_dk) | (v.bit_dk > 1440) | (v.kisi < 0)).any():
        raise ValueError("vardiya: 0 <= bas_dk < bit_dk <= 1440 ve kisi >= 0 olmali")
    t = toplayici.sort_values("toplayici_no", kind="stable")
    if t.toplayici_no.min() < 0 or t.toplayici_no.max() >= MAX_TOPLAYICI or t.toplayici_no.duplicated().any():
        raise ValueError(f"toplayici_no tekil ve 0..{MAX_TOPLAYICI - 1} olmali")
    ids, nos = t.toplayici_id.to_numpy(object), t.toplayici_no.to_numpy(np.int64)
    satir = []
    for g, d in v.groupby("haftanin_gunu", sort=True):
        d = d.sort_values(["bas_dk", "bit_dk", "vardiya"], kind="stable")
        if d.kisi.sum() > len(t):
            raise ValueError(f"gun {g}: {d.kisi.sum()} kisi gerekiyor, {len(t)} toplayici var")
        i = 0
        for r in d.itertuples():
            for _ in range(int(r.kisi)):
                satir.append((int(g), r.vardiya, ids[i], int(nos[i]), int(r.bas_dk), int(r.bit_dk)))
                i += 1
    return pd.DataFrame(satir, columns=["haftanin_gunu", "vardiya", "toplayici_id", "toplayici_no",
                                        "bas_dk", "bit_dk"])


def _son_bitis(vardiya: pd.DataFrame) -> np.ndarray:
    """Hafta gunu basina kisisi olan son vardiyanin bitisi; vardiyasiz gun -inf."""
    son = np.full(7, -np.inf)
    v = vardiya[vardiya.kisi > 0]
    for g, b in v.groupby("haftanin_gunu").bit_dk.max().items():
        son[int(g)] = float(b)
    return son


# ---------------------------------------------------------------------------
# Lumoda'nin bugunku kurali (spec §5): emir emir
# ---------------------------------------------------------------------------


def lumoda_toplama_plani(emir: pd.DataFrame, satir: pd.DataFrame, lokasyon: pd.DataFrame,
                         fizik: pd.DataFrame, vardiya: pd.DataFrame | None = None) -> pd.DataFrame:
    """Lumoda'nin toplama plani (ToplamaPlani).

    - Emir emir: bir tur tek emrin satirlarini tasir; dalga ve gruplama yok. Online
      siparis tek tek (genelde tek tur).
    - Emir icinde satirlar S-sekli sirasiyla: koridor (x) artan; emrin ilk koridorunda
      onden arkaya (y artan), sonrakilerde yon her koridorda doner; ayni bayda
      lokasyon_no (yonle birlikte).
    - Araba hacmi (`ARABA_HACMI_DM3`) dolunca tur kapanir, emrin yeni turu acilir
      (S sirasinda sonraki satirlarla). Tek basina arabayi asan satir tek basina tur olur.
    - Is gunu: emrin tarihi; online emir o gunun son vardiya bitisinde ya da sonra
      duserse ertesi gun (etkin dusme negatif, vardiya basinda bekler).
    - Gun icinde emirler (etkin dusme_dk, emir_id) sirasiyla, magaza ve online karisik:
      gece ve sabaha karsi dusen online siparisler 06:00 magaza dalgasindan once,
      dalgadan sonra dusenler dalganin arkasinda (FIFO). `tur_no` gun icinde 0'dan.
    """
    v = vardiya_tablosu() if vardiya is None else vardiya
    son = _son_bitis(v)
    e = emir.reset_index(drop=True)
    tarih = e.tarih.to_numpy("datetime64[ns]")
    hg = e.tarih.dt.dayofweek.to_numpy()
    dusme = e.dusme_dk.to_numpy(np.int64)
    tasi = (e.tip.to_numpy() == ONLINE) & (dusme >= son[hg])
    is_gunu = tarih + tasi.astype(np.int64) * GUN
    etkin = dusme - 1440 * tasi.astype(np.int64)
    eid = e.emir_id.to_numpy(object)
    id_sira = np.empty(len(e), np.int64)
    id_sira[np.argsort(eid, kind="stable")] = np.arange(len(e))
    o = np.lexsort((id_sira, etkin, is_gunu.view(np.int64)))
    emir_sira = np.empty(len(e), np.int64)
    emir_sira[o] = np.arange(len(e))

    ei = pd.Index(eid).get_indexer(satir.emir_id)
    if (ei < 0).any():
        raise ValueError(f"emir tablosunda olmayan emir: {_ornek(satir.emir_id[ei < 0])}")
    li = pd.Index(lokasyon.lokasyon_id).get_indexer(satir.lokasyon_id)
    if (li < 0).any():
        raise ValueError(f"bilinmeyen lokasyon_id: {_ornek(satir.lokasyon_id[li < 0])}")
    hacim_u = satir.urun_id.map(fizik.set_index("urun_id").hacim_dm3).to_numpy(float)
    if np.isnan(hacim_u).any():
        raise ValueError("fizigi olmayan urun_id")
    hacim = satir.adet.to_numpy(float) * hacim_u
    x = lokasyon.x.to_numpy(float)[li]
    y = lokasyon.y.to_numpy(float)[li]
    lno = lokasyon.lokasyon_no.to_numpy(np.int64)[li]
    es = emir_sira[ei]

    # S-sekli: once (emir, koridor) sirasi, koridorun emir icindeki sirasi -> yon
    o1 = np.lexsort((lno, y, x, es))
    es1, x1 = es[o1], x[o1]
    n = len(o1)
    yeni_emir = np.ones(n, bool)
    yeni_emir[1:] = es1[1:] != es1[:-1]
    yeni_kor = yeni_emir.copy()
    yeni_kor[1:] |= x1[1:] != x1[:-1]
    kor = np.cumsum(yeni_kor)
    kor_ilk = np.maximum.accumulate(np.where(yeni_emir, kor, 0))
    tek = (kor - kor_ilk) % 2 == 1
    o2 = o1[np.lexsort((np.where(tek, -lno[o1], lno[o1]), np.where(tek, -y[o1], y[o1]), x1, es1))]

    # araba: emir icinde S sirasiyla ardisik doldurma (next-fit)
    es2, v2 = es[o2], hacim[o2]
    yeni_tur = np.ones(n, bool)
    yeni_tur[1:] = es2[1:] != es2[:-1]
    bas = np.flatnonzero(yeni_tur)
    bit = np.append(bas[1:], n)
    kap = float(s.ARABA_HACMI_DM3)
    buyuk = np.flatnonzero(np.add.reduceat(v2, bas) > kap + EPS) if n else np.array([], int)
    vl = v2.tolist()
    acilis = []
    for k in buyuk.tolist():
        dolu = 0.0
        for i in range(int(bas[k]), int(bit[k])):
            vi = vl[i]
            if dolu > 0 and dolu + vi > kap + EPS:
                acilis.append(i)
                dolu = vi
            else:
                dolu += vi
    yeni_tur[np.asarray(acilis, dtype=np.int64)] = True

    tur = np.cumsum(yeni_tur) - 1
    gun = is_gunu[ei[o2]]
    gun_bas = np.ones(n, bool)
    gun_bas[1:] = gun[1:] != gun[:-1]
    tur_no = tur - np.maximum.accumulate(np.where(gun_bas, tur, 0))
    sira = np.arange(n) - np.maximum.accumulate(np.where(yeni_tur, np.arange(n), 0)) + 1
    return pd.DataFrame({
        "tarih": gun,
        "tur_no": tur_no.astype(np.int64),
        "sira": sira.astype(np.int64),
        "emir_id": satir.emir_id.to_numpy(object)[o2],
        "urun_id": satir.urun_id.to_numpy(object)[o2],
        "adet": satir.adet.to_numpy(np.int64)[o2],
        "lokasyon_id": satir.lokasyon_id.to_numpy(object)[o2],
    })


# ---------------------------------------------------------------------------
# Olcum baglami: yayimlanan tablolardan diziler
# ---------------------------------------------------------------------------


@dataclass
class _Baglam:
    emir: pd.DataFrame
    emir_idx: pd.Index
    e_tarih: np.ndarray  # datetime64[ns]
    e_dusme: np.ndarray
    e_kesim: np.ndarray
    e_online: np.ndarray
    urun_idx: pd.Index
    s_anahtar: np.ndarray  # siralı (emir_kodu x U + urun_kodu)
    s_adet: np.ndarray  # s_anahtar sirasinda
    satir_say: np.ndarray  # emir basina satir
    lokasyon: pd.DataFrame
    lok_idx: pd.Index
    l_ids: np.ndarray
    l_seviye: np.ndarray
    l_no: np.ndarray
    hacim: np.ndarray  # urun kodu -> dm3 (bilinmeyen NaN)
    kadro: dict  # hafta gunu -> (toplayici_no, toplayici_id, bas, bit)
    son_bit: np.ndarray  # hafta gunu -> son vardiya bitisi


def _baglam(tablolar: Mapping[str, pd.DataFrame]) -> _Baglam:
    eksik = [a for a in TABLO_ADLARI if a not in tablolar]
    if eksik:
        raise ValueError(f"tablolar eksik: {eksik}")
    e = tablolar["toplama_emri"].reset_index(drop=True)
    if e.emir_id.duplicated().any():
        raise ValueError("toplama_emri'nde tekrar eden emir_id")
    emir_idx = pd.Index(e.emir_id)
    st = tablolar["toplama_satiri"]
    se = emir_idx.get_indexer(st.emir_id)
    if (se < 0).any():
        raise ValueError(f"toplama_satiri'nda emri olmayan satir: {_ornek(st.emir_id[se < 0])}")
    urun_idx = pd.Index(pd.unique(st.urun_id.to_numpy(object)))
    su = urun_idx.get_indexer(st.urun_id)
    anahtar = se.astype(np.int64) * len(urun_idx) + su
    o = np.argsort(anahtar, kind="stable")
    anahtar = anahtar[o]
    if (anahtar[1:] == anahtar[:-1]).any():
        raise ValueError("toplama_satiri'nda tekrar eden (emir_id, urun_id)")
    lok = tablolar["depo_lokasyon"].reset_index(drop=True)
    fizik = tablolar["urun_fizik"].set_index("urun_id").hacim_dm3
    v = tablolar["vardiya"]
    k = vardiya_kadrosu(v, tablolar["toplayici"])
    kadro = {}
    for g in range(7):
        d = k[k.haftanin_gunu == g].sort_values("toplayici_no")
        kadro[g] = (d.toplayici_no.to_numpy(np.int64), d.toplayici_id.to_numpy(object),
                    d.bas_dk.to_numpy(float), d.bit_dk.to_numpy(float))
    return _Baglam(
        emir=e, emir_idx=emir_idx,
        e_tarih=e.tarih.to_numpy("datetime64[ns]"),
        e_dusme=e.dusme_dk.to_numpy(np.int64), e_kesim=e.kesim_dk.to_numpy(float),
        e_online=(e.tip == ONLINE).to_numpy(),
        urun_idx=urun_idx, s_anahtar=anahtar, s_adet=st.adet.to_numpy(np.int64)[o],
        satir_say=np.bincount(se, minlength=len(e)),
        lokasyon=lok, lok_idx=pd.Index(lok.lokasyon_id), l_ids=lok.lokasyon_id.to_numpy(object),
        l_seviye=lok.seviye.to_numpy(np.int64), l_no=lok.lokasyon_no.to_numpy(np.int64),
        hacim=fizik.reindex(urun_idx).to_numpy(float),
        kadro=kadro, son_bit=_son_bitis(v),
    )


# ---------------------------------------------------------------------------
# Plan dogrulama (Review Focus 4)
# ---------------------------------------------------------------------------


@dataclass
class _Olculen:
    tarih: np.ndarray  # satir basina, (tarih, tur_no, sira) sirasinda
    tur_no: np.ndarray
    e: np.ndarray  # emir kodu
    u: np.ndarray  # urun kodu
    l: np.ndarray  # lokasyon kodu
    adet: np.ndarray
    kayma: np.ndarray  # is gunu - emir tarihi (gun)
    emir_tam: np.ndarray  # emir kodlari: butun satirlari olculen gunlerde


def _dogrula(plan: pd.DataFrame, b: _Baglam, gunler) -> _Olculen:
    if plan is None or len(plan) == 0:
        raise ValueError("bos plan: olculecek tur yok")
    eksik_sutun = [c for c in PLAN_SUTUNLARI if c not in plan.columns]
    if eksik_sutun:
        raise ValueError(f"planda eksik sutun: {eksik_sutun}")
    p = plan.loc[:, list(PLAN_SUTUNLARI)].reset_index(drop=True)
    bos = p.isna().any()
    if bos.any():
        raise ValueError(f"planda bos deger: {list(bos.index[bos])}")
    tarih = pd.to_datetime(p.tarih).dt.normalize().to_numpy("datetime64[ns]")
    tam = {}
    for c in ("tur_no", "sira", "adet"):
        x = p[c].to_numpy()
        if not np.issubdtype(x.dtype, np.integer):
            xf = x.astype(float)
            if (xf != np.round(xf)).any():
                raise ValueError(f"{c} tamsayi olmali")
        tam[c] = x.astype(np.int64)

    pe = b.emir_idx.get_indexer(p.emir_id)
    if (pe < 0).any():
        raise ValueError(f"bilinmeyen emir_id {_ornek(p.emir_id[pe < 0])}")
    pl = b.lok_idx.get_indexer(p.lokasyon_id)
    if (pl < 0).any():
        raise ValueError(f"bilinmeyen lokasyon_id {_ornek(p.lokasyon_id[pl < 0])}")
    pu = b.urun_idx.get_indexer(p.urun_id)
    anahtar = pe.astype(np.int64) * len(b.urun_idx) + pu
    yer = np.searchsorted(b.s_anahtar, anahtar)
    yer_k = np.minimum(yer, len(b.s_anahtar) - 1)
    var = (pu >= 0) & (yer < len(b.s_anahtar)) & (b.s_anahtar[yer_k] == anahtar)
    if not var.all():
        yok = p[~var]
        raise ValueError("toplama_satiri'nda olmayan satir (emir_id, urun_id) "
                         f"{_ornek(yok.emir_id + '/' + yok.urun_id)}")
    sirali = np.sort(anahtar)
    cift = sirali[1:][sirali[1:] == sirali[:-1]]
    if len(cift):
        t = p[np.isin(anahtar, cift)]
        raise ValueError(f"planda tekrar eden satir (emir_id, urun_id) {_ornek(t.emir_id + '/' + t.urun_id)}")
    farkli = tam["adet"] != b.s_adet[yer_k]
    if farkli.any():
        raise ValueError(f"adet toplama_satiri'ndan farkli {_ornek(p.emir_id[farkli])}")

    kayma = ((tarih - b.e_tarih[pe]) // GUN).astype(np.int64)
    mag = ~b.e_online[pe]
    if (mag & (kayma != 0)).any():
        raise ValueError(f"magaza emri kendi gunu disinda toplanamaz {_ornek(p.emir_id[mag & (kayma != 0)])}")
    if (kayma < 0).any():
        raise ValueError(f"online emir kendi gununden once toplanamaz {_ornek(p.emir_id[kayma < 0])}")

    if gunler is None:
        olcgun = np.unique(tarih)
    else:
        olcgun = np.unique(pd.to_datetime(pd.Series(list(gunler))).dt.normalize()
                           .to_numpy("datetime64[ns]"))
    olc = np.isin(tarih, olcgun)
    ilgili = np.isin(b.e_tarih, olcgun)
    ilgili[pe[olc]] = True
    kapsanan = np.bincount(pe, minlength=len(b.e_tarih))  # tekrar yok: satir sayisi
    eksik = ilgili & (kapsanan < b.satir_say)
    if eksik.any():
        raise ValueError(f"planda eksik satir: {_ornek(b.emir.emir_id.to_numpy()[eksik])} emirde")
    if not olc.any():
        raise ValueError("olculen gunlerde plan satiri yok")

    i = np.flatnonzero(olc)
    i = i[np.lexsort((tam["sira"][i], tam["tur_no"][i], tarih[i].view(np.int64)))]
    t, tn, sr = tarih[i], tam["tur_no"][i], tam["sira"][i]
    ayni = (t[1:] == t[:-1]) & (tn[1:] == tn[:-1]) & (sr[1:] == sr[:-1])
    if ayni.any():
        raise ValueError(f"tur icinde sira tekrar ediyor: {int(ayni.sum())} satir "
                         f"(ilk tur_no {tn[1:][ayni][:5].tolist()})")
    olculen_say = np.bincount(pe[i], minlength=len(b.e_tarih))
    emir_tam = np.flatnonzero((olculen_say == b.satir_say) & (olculen_say > 0))
    return _Olculen(tarih=t, tur_no=tn, e=pe[i], u=pu[i], l=pl[i], adet=tam["adet"][i],
                    kayma=kayma[i], emir_tam=emir_tam)


# ---------------------------------------------------------------------------
# Olcum cekirdegi
# ---------------------------------------------------------------------------


def _tur_yurume(r: _Olculen, bas: np.ndarray, b: _Baglam) -> np.ndarray:
    """Tur basina P-SEVK -> gozler (sira ile) -> P-SEVK yurume metresi."""
    n, T = len(r.l), len(bas)
    ids = b.l_ids[r.l]
    son = np.append(bas[1:], n) - 1
    onceki = np.empty(n, dtype=object)
    onceki[1:] = ids[:-1]
    onceki[bas] = BASLANGIC
    a = np.concatenate([onceki, ids[son]])
    z = np.concatenate([ids, np.full(T, BASLANGIC, dtype=object)])
    tur = np.concatenate([np.repeat(np.arange(T), np.diff(np.append(bas, n))), np.arange(T)])
    d = np.empty(len(a))
    for k in range(0, len(a), PARCA):
        d[k:k + PARCA] = yurume_m(a[k:k + PARCA], z[k:k + PARCA], b.lokasyon)
    return np.bincount(tur, weights=d, minlength=T)


def _gun_ata(gun: int, rel, yurume, arama, adet, kadro, gizli: GizliGercek, sik: list):
    """Bir gunun turlarini (tur_no sirasiyla) toplayicilara atar ve surelerini hesaplar.
    Dondurur: (bas_dk, bit_dk, kadro indeksi, mesai_disi).

    Hiz, toplayici x vardiya ici dakika izgarasindan okunur (gun basina tek gizli cagri);
    izgara gunun sonuna (ve mesai disi icin 360 dk otesine) kadar uzanir.
    Mesgul sayisi: baslangiclar artan oldukca biten turlar bir yiginda tutulur (her
    toplayicinin son turu disindakiler zaten bitmistir); baslangic geri giderse
    toplayicilarin son turlari tek tek sayilir. Iki yol ayni tanimi verir."""
    nos, _, vbas, vbit = kadro
    P, m = len(nos), len(rel)
    G = int(max(np.max(vbit - vbas), 1440 + 360 - np.min(vbas)))
    hiz = gizli.toplayici_hizi(np.full(P * G, gun), np.repeat(nos, G),
                               np.tile(np.arange(G), P)).reshape(P, G).tolist()
    vb, ve = vbas.tolist(), vbit.tolist()
    serbest = list(vb)
    yigin = [(vb[i], i) for i in range(P)]
    heapq.heapify(yigin)
    son_bas = [-np.inf] * P
    son_bit = [-np.inf] * P
    bitenler: list[float] = []  # atanmis turlarin bitisleri (> en buyuk baslangic olanlar)
    en_gec = -np.inf  # simdiye dek en buyuk baslangic
    n_sik = len(sik)
    R, WY, S, AA = rel.tolist(), (yurume / s.YURUME_HIZI).tolist(), arama.tolist(),         (adet * s.ADET_ALMA_SN).tolist()
    o_bas, o_bit = [0.0] * m, [0.0] * m
    o_top = [0] * m
    o_mesai = np.zeros(m, bool)
    heappop, heappush = heapq.heappop, heapq.heappush
    for k in range(m):
        r = R[k]
        secilen = -1
        bekleyen = None
        while yigin:
            a, i = heappop(yigin)
            if a != serbest[i]:
                continue  # bayat kayit
            if a >= ve[i]:
                continue  # vardiyasi bitti (yalniz mesai disi atamada geri gelir)
            if r >= ve[i]:
                # bu tur icin gec; daha erken serbest kalan bir tura uyabilir
                if bekleyen is None:
                    bekleyen = []
                bekleyen.append((a, i))
                continue
            secilen = i
            break
        if bekleyen:
            for x in bekleyen:
                heappush(yigin, x)
        if secilen < 0:  # birikme: ilk bosalan toplayici mesai disi
            secilen = min(range(P), key=lambda j: (serbest[j], j))
            o_mesai[k] = True
        a = serbest[secilen]
        bas = a if a > r else r
        dk = int(bas - vb[secilen])
        if dk < G:
            h = hiz[secilen][dk]
        else:
            h = float(gizli.toplayici_hizi(np.array([gun]), nos[secilen:secilen + 1],
                                           np.array([dk]))[0])
        if bas >= en_gec:
            en_gec = bas
            while bitenler and bitenler[0] <= bas:
                heappop(bitenler)
            aktif = len(bitenler) + 1
        else:
            aktif = 1 + sum(1 for j in range(P) if son_bas[j] <= bas < son_bit[j])
        c = sik[aktif - 1] if aktif <= n_sik else sik[-1]
        bit = bas + (WY[k] / h + S[k] + AA[k] / h) / c / 60.0
        serbest[secilen] = bit
        son_bas[secilen] = bas
        son_bit[secilen] = bit
        heappush(yigin, (bit, secilen))
        if bit > en_gec:
            heappush(bitenler, bit)
        o_bas[k], o_bit[k], o_top[k] = bas, bit, secilen
    return np.array(o_bas), np.array(o_bit), np.array(o_top, dtype=np.int64), o_mesai


def toplama_olc_cekirdek(
    plan: pd.DataFrame,
    tablolar: Mapping[str, pd.DataFrame],
    gizli: GizliGercek,
    gunler: Sequence[pd.Timestamp] | None = None,
) -> ToplamaOlcumu:
    """Bir toplama planini toplayici-saat, kesim kacirma ve yurumeye cevirir (modul belgesi).
    `gunler`: olculecek is gunleri (verilmezse planin butun tarihleri)."""
    b = _baglam(tablolar)
    r = _dogrula(plan, b, gunler)
    n = len(r.e)
    yeni = np.ones(n, bool)
    yeni[1:] = (r.tarih[1:] != r.tarih[:-1]) | (r.tur_no[1:] != r.tur_no[:-1])
    bas = np.flatnonzero(yeni)
    T = len(bas)
    ti = np.cumsum(yeni) - 1
    t_tarih = r.tarih[bas]
    gun = ((t_tarih - s.PENCERE[0].to_datetime64()) // GUN).astype(np.int64)
    if (gun < 0).any():
        raise ValueError("pencereden once is gunu")
    hg = pd.DatetimeIndex(t_tarih).dayofweek.to_numpy()
    etkin = (b.e_dusme[r.e] - 1440 * r.kayma).astype(float)
    rel = np.maximum.reduceat(etkin, bas)
    gec = rel >= b.son_bit[hg]
    if gec.any():
        raise ValueError(f"vardiya disi tur: {int(gec.sum())} turun emirleri gunun son vardiya "
                         f"bitisinden sonra serbest kaliyor (plan baska gune koymali); ilk "
                         f"{list(zip(pd.DatetimeIndex(t_tarih[gec][:3]).date, r.tur_no[bas][gec][:3]))}")
    t_satir = np.diff(np.append(bas, n))
    t_adet = np.add.reduceat(r.adet, bas)
    t_hacim = np.add.reduceat(r.adet * b.hacim[r.u], bas)
    yurume = _tur_yurume(r, bas, b)
    ara = gizli.arama_sn(b.l_seviye[r.l], gun[ti], b.l_no[r.l])
    t_ara = np.bincount(ti, weights=ara, minlength=T)

    sik = gizli.sikisiklik_carpani(np.arange(1, MAX_TOPLAYICI + 1)).tolist()
    t_bas, t_bit = np.empty(T), np.empty(T)
    t_top = np.empty(T, dtype=object)
    t_mesai = np.zeros(T, bool)
    gun_bas = np.flatnonzero(np.append(True, gun[1:] != gun[:-1]))
    for a, z in zip(gun_bas.tolist(), np.append(gun_bas[1:], T).tolist()):
        kadro = b.kadro[int(hg[a])]
        o_bas, o_bit, o_top, o_mesai = _gun_ata(int(gun[a]), rel[a:z], yurume[a:z], t_ara[a:z],
                                                t_adet[a:z].astype(float), kadro, gizli, sik)
        t_bas[a:z], t_bit[a:z], t_mesai[a:z] = o_bas, o_bit, o_mesai
        t_top[a:z] = kadro[1][o_top]

    tur = pd.DataFrame({
        "tarih": t_tarih, "tur_no": r.tur_no[bas], "toplayici_id": t_top,
        "bas_dk": t_bas, "bit_dk": t_bit, "satir": t_satir, "adet": t_adet,
        "hacim_dm3": t_hacim, "yurume_m": yurume, "mesai_disi": t_mesai,
    })

    # --- emir: butun satirlari olculen emirler ---
    bitis_satir = t_bit[ti] + 1440.0 * r.kayma
    bitis = pd.Series(bitis_satir).groupby(r.e).max()
    k = r.emir_tam
    em = b.emir.iloc[k][["emir_id", "tip", "tarih", "dusme_dk", "kesim_dk"]].reset_index(drop=True)
    em["bitis_dk"] = bitis.reindex(k).to_numpy()
    em["kesimi_kacirdi"] = em.bitis_dk.to_numpy() > b.e_kesim[k] + EPS

    # --- ozet ---
    online_satir = b.e_online[r.e]
    t_on = np.add.reduceat(online_satir.astype(np.int64), bas)
    mag_tur = t_on == 0
    on_tur = t_on == t_satir
    sure = t_bit - t_bas
    saat = float(sure.sum() / 60)
    mag_saat = float(sure[mag_tur].sum() / 60)
    mag = (em.tip == MAGAZA).to_numpy()
    kac = em.kesimi_kacirdi.to_numpy()

    def oran(a, b_):
        return float(a / b_) if b_ else float("nan")

    ozet = {
        "gun": int(len(gun_bas)),
        "tur": int(T),
        "tur_magaza": int(mag_tur.sum()),
        "tur_online": int(on_tur.sum()),
        "tur_karisik": int((~mag_tur & ~on_tur).sum()),
        "satir": int(n),
        "adet": int(r.adet.sum()),
        "toplayici_saat": saat,
        "toplayici_saat_magaza": mag_saat,
        "yurume_m": float(yurume.sum()),
        "satir_saat": oran(float(t_satir[mag_tur].sum()), mag_saat),
        "satir_saat_tum": oran(float(n), saat),
        "emir": int(len(em)),
        "emir_magaza": int(mag.sum()),
        "emir_online": int((~mag).sum()),
        "kesimi_kacan_emir": int(kac.sum()),
        "kesimi_kacan_magaza": int((kac & mag).sum()),
        "kesimi_kacan_online": int((kac & ~mag).sum()),
        "kesim_kacirma_magaza": oran(float((kac & mag).sum()), float(mag.sum())),
        "kesim_kacirma_online": oran(float((kac & ~mag).sum()), float((~mag).sum())),
        "mesai_disi_tur": int(t_mesai.sum()),
        "araba_ihlali": int(((t_hacim > s.ARABA_HACMI_DM3 + EPS) & (t_satir > 1)).sum()),
    }
    return ToplamaOlcumu(tur=tur, emir=em, ozet=ozet)

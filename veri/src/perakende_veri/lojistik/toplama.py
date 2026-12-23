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
`pd.DataFrame`: `tarih, tur_no, sira, emir_id, urun_id, adet, lokasyon_id` ve istege
bagli `zincir`. `tarih` is gunudur; `(tarih, tur_no)` bir turdur (gun icinde tekil),
`sira` tur icindeki yurume sirasidir. Plan satirin gozunu da tasir: yerlesim
yontemleri planin `lokasyon_id`'lerini degistirerek karsilastirilir. Gozler bir yerlesim
olmalidir: goz toplama bolgesindedir; ayni toplama gununde bir urun tek gozde, bir gozde tek
urun vardir (`ValueError`). Istisna: emir tarihi ile toplama gunu Lumoda yerlesiminin farkli
araliklarina dusen kaydirilmis satir emir tarihinin yerlesimiyle sinanir (R31); aralik baslari
sabittir (`sabitler.YERLESIM_ARALIK_BASLARI`, R34).
`gunler` verilirse dogal toplama gunu (emrin tarihi; gec online emirde ertesi gun) olculen
gun olan satir olculmeyen bir gunde toplanamaz (`ValueError`, R29).
`zincir`: ayni zincirin turlari tek bir toplayiciya birlikte gider ve arka arkaya
(`tur_no` sirasiyla) toplanir. Bir zincir tek bir `tarih`tedir; bir turun butun
satirlari ayni zincirdedir. Sutun yoksa her tur kendi zinciridir (gruplama ve dalga
yontemleri zincirlerini kendileri secer). Lumoda'nin planinda zincir = emir_id: "her
magaza emrini bir toplayici bastan sona toplar" (spec §5).

Istege bagli ekler
------------------
Uc ek vardir; verilmeyen ekin hicbir etkisi yoktur (hicbiri verilmezse sonuc bit bit
aynidir). Hicbiri `ozet`'e anahtar, tabloya sutun eklemez.
- `tablolar["toplama_ayar"]` (tek satir, `ayirma_sn` >= 0 ve sonlu; yoksa 0): birden cok
  `emir_id` tasiyan turda satir basina siparise ayirma suresi. Tek emirli tur ayirma
  yapmaz. Bedel planda degil olcumdedir: plan kendi ayirma suresini secemez.
- plan sutunu `serbest_dk` (tur icinde tek deger, sonlu; is gununun 00:00'ina gore dakika):
  tur bundan once baslayamaz. Serbest kalis = max(en gec etkin dusme, `serbest_dk`);
  sutun turu yalniz geciktirebilir. Dalga kapaninca kurulan grup kapanis anini yazar.
- plan sutunu `oncelik` (zincir icinde tek deger, sonlu; kucuk once): kuyruk sabit liste
  olmaktan cikar, bosalan toplayici hazir isler arasindan secer (adim 1).

Olcum (`toplama_olc_cekirdek`)
------------------------------
Motor sabittir, plan degisir. Yayimlanan tablolari `tablolar` sozlugunden (gelecekteki
yayim adlariyla: `TABLO_ADLARI`), gizli gercegi yalniz `gizli` argumanindan okur.

Yurutme modeli (gun basina olay sirali simulasyon, dakika, is gununun 00:00'ina gore):
  1. Zincirler ilk turlarinin `tur_no`'su sirasiyla bir kuyruktadir. Bir toplayici
     bosaldiginda (vardiya basi ya da zincirinin son turu bittiginde) kuyruktaki,
     ilk turunu vardiyasinda baslatabilecegi (ilk turun serbest kalisi < vardiya bitisi)
     ilk zinciri butunuyle alir; ayni anda bosalanlarda kucuk `toplayici_no` once
     secer. Zincirin turlari o toplayicida arka arkaya kosar; her tur kendi emirlerinin
     en gec etkin `dusme_dk`'sini bekler (toplayici o arada bos bekler, mesgul
     sayilmaz). Etkin dusme = `dusme_dk - 1440 x (is gunu - emir tarihi)`; `serbest_dk`
     varsa serbest kalis ikisinin buyugudur. Zincirler bir toplayicida ic ice gecmez.
     `oncelik` varsa: t aninda bosalan toplayici, ilk turu t'ye kadar serbest kalmis
     zincirlerden (`oncelik`, ilk `tur_no`) en kucugunu alir; hazir zincir yoksa ilk turu
     vardiya bitisinden once serbest kalacaklardan en erken serbest kalani (esitlikte
     `oncelik`, `tur_no`) alir ve bekler. Alinan zincir birakilmaz, baslayan bolunmez.
  2. Toplayici vardiya bitisinden sonra yeni zincir baslatmaz. Zincirin ilk turu
     vardiyada baslar; sonraki turlari vardiya sonunu asabilir (fazla mesai,
     toplayici-saate girer). Vardiyasinda kimsenin baslatamadigi zincirleri (birikme)
     yalniz gunun EN GEC BITEN vardiyasinin ekibi alir: vardiya sonrasi bosalan uyesi
     kuyruktaki ilk zinciri, bosaldigi anda baslatir (mesai yedegi; hata degil, cunku
     gizli hiz planin bilemeyecegi bir seydir). Yedek erken vardiyanin bos kisisine
     birikmeyi vermez (R8; monoton olan yalniz bu kuraldir). `oncelik` varsa yedek de
     zincirini adim 1'deki gibi secer. Butun olcum icin "daha agir plan hicbir turu daha
     erken bitiremez" garantisi yoktur: baslangicta fiyatlama (adim 5) yerel olarak
     monoton degildir (biten tur sikisikligi azaltir, atama hizli toplayiciya kayabilir;
     R10).
     Baslangici kendi toplayicisinin vardiya bitisinde ya da sonra olan tur `mesai_disi`
     sayilir.
  3. Turun serbest kalisi (adim 1) gunun son vardiya bitisinde ya da sonraysa plan
     hatalidir (`ValueError`): o tur baska gune konmalidir.
  4. Gunler bagimsizdir: her gun kadro bastan baslar; gece yarisini asan fazla mesai
     ertesi gunun toplayicilarini geciktirmez (olcumun basitlestirmesi).
  5. Tur suresi (sn) = [yurume / (YURUME_HIZI x hiz) + Σ arama + (adet x ADET_ALMA_SN
     + ayirma) / hiz] / sikisiklik. `sikisiklik_carpani` bir HIZ carpanidir (<= 1);
     brief'teki "x sikisiklik" sure icin 1 / carpan demektir.
       - yurume: P-SEVK'ten `sira` sirasiyla gozler ve P-SEVK'e donus (`yurume_m`).
       - arama: satir basina `arama_sn(seviye, gun, lokasyon_no)`; anahtar (gun, goz),
         plandan bagimsiz.
       - ayirma: birden cok emirli turda satir x `ayirma_sn`, tek emirlide 0 (ekler).
       - hiz: `toplayici_hizi(gun, toplayici_no, vardiya_ici_dk)`; vardiya_ici_dk =
         asagi yuvarli (turun baslangici - vardiya basi). Anahtar (gun, toplayici).
       - sikisiklik: `aktif_toplayici` = turun baslangic aninda (t) suren tur sayisi,
         yani baslangici kapsayan (`bas <= t < bit`) butun turlar; kendisi ve ayni anda
         baslayanlar dahil. Turlar baslangic zamani sirasiyla fiyatlanir; ayni anda
         baslayanlar birlikte, ayni sayiyla. Daha erken baslamis her turun bitisi o anda
         bilinir, bu yuzden sayi cikan tur tablosundan yeniden hesaplanan gercek
         eszamanliliktir: zincir etiketi ya da atama sirasi sayimi degistirmez.
  6. Araba: birden cok satirli bir turun hacmi `ARABA_HACMI_DM3`'u asamaz (`ValueError`);
     tek satir arabayi tek basina asabilir. Gruplama arabayi asiri yukleyerek kazanamaz.
  7. Kesim: emrin bitisi (son turunun bitisi, emrin kendi tarihine gore dakika)
     `kesim_dk`'yi asarsa `kesimi_kacirdi`. Magaza emrinde kesim DEPO_HAZIR_DK.

Bekleme ve sikisiklik: toplayicinin bekledigi sure `toplayici_saat`'e girmez (yalniz tur
sureleri toplanir). Turlari geciktirmek eszamanli turu, dolayisiyla sikisikligi azaltip
`toplayici_saat`'i is azalmadan da dusurebilir. Turlari bekleten bir plan karsilastirilirken
bekleme ve sikisiklik ayrica raporlanmalidir.

Ortak rastgele sayi: bir satirin arama cekilisi (gun, goz) ve bir toplayicinin hizi
(gun, toplayici, dakika) plandaki baska hicbir seye bagli degildir; gunler birbirinden
bagimsiz olculur.

Dogrulama (Review Focus 4): olculen gunler `gunler` (verilmezse planin tarihleri). Bu
gunlerin emirleri, bu gunlerde toplanan emirler ve olculen bir gunun onceki gununde son
vardiya bitisinde ya da sonra dusen online emirler (onceki gunde toplanamazlar) planda
tam bir kez olmali: eksik, tekrar eden, adeti farkli, `toplama_satiri`'nda olmayan satir,
bilinmeyen emir_id ya da lokasyon_id, tur icinde tekrar eden sira, iki gune ya da bir
turda iki zincire yayilan zincir -> `ValueError`. Magaza emri yalniz kendi gununde,
online emir kendi gununde ya da sonra toplanir; son vardiya bitisinde ya da sonra dusen
online emir en erken ertesi gun (butun plan icin).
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
EK_SUTUNLAR = ("serbest_dk", "oncelik")  # istege bagli, sayisal (modul belgesi)
TABLO_ADLARI = ("toplama_emri", "toplama_satiri", "depo_lokasyon", "urun_fizik", "toplayici",
                "vardiya")
# kayan satir istisnasinin sinirlari (sabit, yayimlanan; `_goz_dogrula`)
ARALIK_BAS = np.array(s.YERLESIM_ARALIK_BASLARI, dtype="datetime64[ns]")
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


def _sayisal(x: pd.Series, ad: str) -> np.ndarray:
    """Sonlu float dizi; degilse ValueError."""
    try:
        f = x.to_numpy(dtype=float, na_value=np.nan)
    except (TypeError, ValueError):
        f = np.array([np.nan])
    if not np.isfinite(f).all():
        raise ValueError(f"{ad} sonlu sayi olmali")
    return f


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
    - `zincir = emir_id`: emrin butun turlarini ayni toplayici arka arkaya toplar.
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
        "zincir": satir.emir_id.to_numpy(object)[o2],  # emir emir: emrin turlari tek toplayici
    })


# ---------------------------------------------------------------------------
# Olcum baglami: yayimlanan tablolardan diziler
# ---------------------------------------------------------------------------


@dataclass
class _Baglam:
    emir: pd.DataFrame
    emir_idx: pd.Index
    e_tarih: np.ndarray  # datetime64[ns]
    e_hg: np.ndarray  # emir tarihinin hafta gunu (Pzt=0)
    e_dusme: np.ndarray
    e_kesim: np.ndarray
    e_online: np.ndarray
    urun_idx: pd.Index
    s_anahtar: np.ndarray  # sirali (emir_kodu x U + urun_kodu)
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
    ayirma_sn: float  # cok emirli turda satir basina ayirma (yoksa 0)


def _ayirma_sn(tablolar: Mapping[str, pd.DataFrame]) -> float:
    """Istege bagli `toplama_ayar` tablosundan `ayirma_sn`; tablo yoksa 0."""
    if "toplama_ayar" not in tablolar:
        return 0.0
    a = tablolar["toplama_ayar"]
    if "ayirma_sn" not in a.columns or len(a) != 1:
        raise ValueError("toplama_ayar tek satir ve `ayirma_sn` sutunu tasimali")
    sn = _sayisal(a.ayirma_sn, "toplama_ayar.ayirma_sn")[0]
    if sn < 0:
        raise ValueError(f"toplama_ayar.ayirma_sn eksi olamaz: {sn}")
    return float(sn)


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
        e_hg=pd.DatetimeIndex(e.tarih).dayofweek.to_numpy(),
        e_dusme=e.dusme_dk.to_numpy(np.int64), e_kesim=e.kesim_dk.to_numpy(float),
        e_online=(e.tip == ONLINE).to_numpy(),
        urun_idx=urun_idx, s_anahtar=anahtar, s_adet=st.adet.to_numpy(np.int64)[o],
        satir_say=np.bincount(se, minlength=len(e)),
        lokasyon=lok, lok_idx=pd.Index(lok.lokasyon_id), l_ids=lok.lokasyon_id.to_numpy(object),
        l_seviye=lok.seviye.to_numpy(np.int64), l_no=lok.lokasyon_no.to_numpy(np.int64),
        hacim=fizik.reindex(urun_idx).to_numpy(float),
        kadro=kadro, son_bit=_son_bitis(v), ayirma_sn=_ayirma_sn(tablolar),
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
    zincir: np.ndarray  # zincir kodu (zincir yoksa -1: her tur kendi zinciri)
    emir_tam: np.ndarray  # emir kodlari: butun satirlari olculen gunlerde
    ek: dict[str, np.ndarray]  # plandaki EK_SUTUNLAR, satir basina


def _cift(a: pd.Series, b: pd.Series) -> pd.Series:
    """Hata iletisi icin `a/b` (kimlikler str olmasa da)."""
    return a.astype(str) + "/" + b.astype(str)


def _goz_dogrula(p: pd.DataFrame, pe: np.ndarray, pu: np.ndarray, pl: np.ndarray,
                 tarih: np.ndarray, b: _Baglam) -> None:
    """Planin gozleri bir yerlesimdir (butun planda, R31). Goz toplama bolgesindedir; ayni
    yerlesim gununde bir urun tek gozde, bir gozde tek urun vardir. Yerlesim gunu toplama
    gunudur: motor gozu o gun fiyatlar (yurume ve arama). Tek istisna: emir tarihi ile
    toplama gunu Lumoda yerlesiminin farkli araliklarina dusen kaydirilmis satir
    (yerlesim degisen gune kayan emir). `toplama_satiri.lokasyon_id` urunun emir
    tarihindeki gozudur, bu satir emir tarihinin yerlesimiyle sinanir. Aralik baslari
    sabittir (`sabitler.YERLESIM_ARALIK_BASLARI`), tablolardan okunmaz: bir yerlesim
    yontemi kendi `yerlesim` tablosuyla istisnayi genisletemez (R34)."""
    toplama_gozu = b.lokasyon.bolge.to_numpy(object)[pl] == "toplama"
    if not toplama_gozu.all():
        raise ValueError(f"toplama bolgesinde olmayan goz {_ornek(p.lokasyon_id[~toplama_gozu])}")
    et = b.e_tarih[pe]
    ab = ARALIK_BAS
    istisna = ((tarih > et) & (np.searchsorted(ab, et, side="right")
                               != np.searchsorted(ab, tarih, side="right")))
    gun = np.where(istisna, et, tarih)
    eg = ((gun - gun.min()) // GUN).astype(np.int64)
    L, U = len(b.lok_idx), len(b.urun_idx)
    M = max(L, U)
    for anahtar, deger, ileti, ornek in (
        (eg * U + pu, pl, "urun ayni yerlesim gununde birden cok gozde", p.urun_id),
        (eg * L + pl, pu, "gozde ayni yerlesim gununde birden cok urun", p.lokasyon_id),
    ):
        # tekil (anahtar, deger) ciftleri; ayni anahtar iki kez = birden cok deger
        tekil = np.unique(anahtar * M + deger.astype(np.int64)) // M
        cok = np.unique(tekil[1:][tekil[1:] == tekil[:-1]])
        if len(cok):
            raise ValueError(f"bir {ileti}: {_ornek(ornek[np.isin(anahtar, cok)])}")


def _dogrula(plan: pd.DataFrame, b: _Baglam, gunler) -> _Olculen:
    if plan is None or len(plan) == 0:
        raise ValueError("bos plan: olculecek tur yok")
    eksik_sutun = [c for c in PLAN_SUTUNLARI if c not in plan.columns]
    if eksik_sutun:
        raise ValueError(f"planda eksik sutun: {eksik_sutun}")
    zincirli = "zincir" in plan.columns
    ekler = [c for c in EK_SUTUNLAR if c in plan.columns]
    sutunlar = [*PLAN_SUTUNLARI, *(["zincir"] if zincirli else []), *ekler]
    p = plan.loc[:, sutunlar].reset_index(drop=True)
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
    ek = {c: _sayisal(p[c], c) for c in ekler}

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
                         f"{_ornek(_cift(yok.emir_id, yok.urun_id))}")
    sirali = np.sort(anahtar)
    cift = sirali[1:][sirali[1:] == sirali[:-1]]
    if len(cift):
        t = p[np.isin(anahtar, cift)]
        raise ValueError(f"planda tekrar eden satir (emir_id, urun_id) {_ornek(_cift(t.emir_id, t.urun_id))}")
    farkli = tam["adet"] != b.s_adet[yer_k]
    if farkli.any():
        raise ValueError(f"adet toplama_satiri'ndan farkli {_ornek(p.emir_id[farkli])}")
    _goz_dogrula(p, pe, pu, pl, tarih, b)

    kayma = ((tarih - b.e_tarih[pe]) // GUN).astype(np.int64)
    mag = ~b.e_online[pe]
    if (mag & (kayma != 0)).any():
        raise ValueError(f"magaza emri kendi gunu disinda toplanamaz {_ornek(p.emir_id[mag & (kayma != 0)])}")
    if (kayma < 0).any():
        raise ValueError(f"online emir kendi gununden once toplanamaz {_ornek(p.emir_id[kayma < 0])}")
    # son vardiya bitisinde ya da sonra dusen online emir kendi gununde toplanamaz: ertesi
    # gunun isidir (kayma >= 1). Butun plan icin; boylece olculen gunden kacamaz.
    gec = (kayma == 0) & b.e_online[pe] & (b.e_dusme[pe] >= b.son_bit[b.e_hg[pe]])
    if gec.any():
        raise ValueError("son vardiya bitisinde ya da sonra dusen online emir kendi gununde "
                         f"toplanamaz (ertesi gune) {_ornek(p.emir_id[gec])}")

    # zincir: tek gun (butun planda)
    if zincirli:
        zc, zad = pd.factorize(p.zincir)
        gun_no = ((tarih - tarih.min()) // GUN).astype(np.int64)
        zg = np.unique(zc.astype(np.int64) * (int(gun_no.max()) + 1) + gun_no)
        zk = zg // (int(gun_no.max()) + 1)
        iki = np.unique(zk[1:][zk[1:] == zk[:-1]])
        if len(iki):
            raise ValueError(f"zincir birden cok tarihte {_ornek(zad[iki])}")
    else:
        zc = np.full(len(p), -1, np.int64)

    if gunler is None:
        olcgun = np.unique(tarih)
    else:
        olcgun = np.unique(pd.to_datetime(pd.Series(list(gunler))).dt.normalize()
                           .to_numpy("datetime64[ns]"))
    olc = np.isin(tarih, olcgun)
    # dogal toplama gunu olculen gun olan satir olculmeyen gune itilemez: orada hicbir
    # maliyete girmezdi (R29). Dogal gun emrin tarihidir; son vardiya bitisinde ya da sonra
    # dusen online emrinki ertesi gundur (D-1'in gec emirleri D'nin isidir).
    gec_online = b.e_online[pe] & (b.e_dusme[pe] >= b.son_bit[b.e_hg[pe]])
    dogal = b.e_tarih[pe] + gec_online.astype(np.int64) * GUN
    kacan = np.isin(dogal, olcgun) & ~olc
    if kacan.any():
        raise ValueError("olculen gunun emri olculmeyen gunde toplanmis (o gunu de olcun) "
                         f"{_ornek(p.emir_id[kacan])}")
    ilgili = np.isin(b.e_tarih, olcgun)
    ilgili[pe[olc]] = True
    # olculen gunun onceki gunu son vardiya bitisinde ya da sonra dusen online emirler
    # o gun toplanamaz; olculen gunun isidir (planda yoksa eksik)
    ilgili |= (np.isin(b.e_tarih, olcgun - GUN) & b.e_online
               & (b.e_dusme >= b.son_bit[b.e_hg]))
    kapsanan = np.bincount(pe, minlength=len(b.e_tarih))  # tekrar yok: satir sayisi
    eksik = ilgili & (kapsanan < b.satir_say)
    if eksik.any():
        raise ValueError(f"planda eksik satir: {_ornek(b.emir.emir_id.to_numpy()[eksik])} emirde")
    if not olc.any():
        raise ValueError("olculen gunlerde plan satiri yok")

    i = np.flatnonzero(olc)
    i = i[np.lexsort((tam["sira"][i], tam["tur_no"][i], tarih[i].view(np.int64)))]
    t, tn, sr = tarih[i], tam["tur_no"][i], tam["sira"][i]
    ayni_tur = (t[1:] == t[:-1]) & (tn[1:] == tn[:-1])
    ayni = ayni_tur & (sr[1:] == sr[:-1])
    if ayni.any():
        raise ValueError(f"tur icinde sira tekrar ediyor: {int(ayni.sum())} satir "
                         f"(ilk tur_no {tn[1:][ayni][:5].tolist()})")
    z = zc[i]
    karisik = ayni_tur & (z[1:] != z[:-1])
    if karisik.any():
        raise ValueError(f"bir turda birden cok zincir: tur_no {tn[1:][karisik][:5].tolist()}")
    ek = {c: v[i] for c, v in ek.items()}
    for c, v in ek.items():
        farkli = ayni_tur & (v[1:] != v[:-1])
        if farkli.any():
            raise ValueError(f"bir turda birden cok {c}: tur_no {tn[1:][farkli][:5].tolist()}")
    if zincirli and "oncelik" in ek:
        o = np.argsort(z, kind="stable")
        farkli = (z[o][1:] == z[o][:-1]) & (ek["oncelik"][o][1:] != ek["oncelik"][o][:-1])
        if farkli.any():
            raise ValueError(f"bir zincirde birden cok oncelik {_ornek(zad[z[o][1:][farkli]])}")
    olculen_say = np.bincount(pe[i], minlength=len(b.e_tarih))
    emir_tam = np.flatnonzero((olculen_say == b.satir_say) & (olculen_say > 0))
    return _Olculen(tarih=t, tur_no=tn, e=pe[i], u=pu[i], l=pl[i], adet=tam["adet"][i],
                    kayma=kayma[i], zincir=z.astype(np.int64), emir_tam=emir_tam, ek=ek)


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


def _oncelikli_kuyruk(R0: list, O0: list):
    """`oncelik` varken zincir secimi (modul belgesi, adim 1). `R0`: zincirin ilk turunun
    serbest kalisi, `O0`: onceligi; zincirler ilk `tur_no` sirasinda. Dondurur
    `sec(t, E)`: t aninda bosalan, bitisi E olan toplayicinin aldigi zincir; yoksa len(R0).

    `sec` artan t ile cagrilir. Bekleyenler serbest kalis sirasinda bir imlecle, hazirlar
    yiginda durur: gun basina O(C log C). Hazir zincir (R0 <= t < E) vardiya sinirini
    kendiliginden saglar; mesai yedeginde E = inf."""
    C = len(R0)
    bekleyen = sorted(range(C), key=lambda c: (R0[c], O0[c], c))
    hazir: list[tuple[float, int]] = []
    p = 0

    def sec(t, E):
        nonlocal p
        while p < C and R0[bekleyen[p]] <= t:
            c = bekleyen[p]
            heapq.heappush(hazir, (O0[c], c))
            p += 1
        if hazir:
            return heapq.heappop(hazir)[1]
        if p < C and R0[bekleyen[p]] < E:
            p += 1
            return bekleyen[p - 1]
        return C

    return sec


def _gun_simule(gun: int, rel, yurume, arama, elle, zbas, kadro, gizli: GizliGercek, sik: list,
                oncelik=None):
    """Bir gunu olay sirali simule eder (modul belgesi, adim 1-5).

    Girdiler kuyruk sirasinda (zincir ilk tur_no'su, zincir icinde tur_no): tur basina
    `rel` (serbest kalis), `yurume` (m), `arama` (sn), `elle` (adet alma + ayirma, hiz 1'de
    sn) ve varsa `oncelik` (yoksa kuyruk sabittir); `zbas` zincir baslangic indeksleri.
    Dondurur (ayni sirada): bas_dk, bit_dk, kadro indeksi, mesai_disi
    (baslangic >= toplayicinin vardiya bitisi), yedek (zincir mesai yedegiyle alindi),
    aktif_toplayici.

    Olaylar zaman sirasiyla islenir: (zaman, 0, toplayici) = toplayici bosaldi, (zaman, 1,
    toplayici) = toplayicinin siradaki turu basliyor. Ayni zamanda once bosalmalar
    (kucuk `toplayici_no` once; yeni zincir alir), sonra o anda baslayan butun turlar
    BIRLIKTE fiyatlanir: aktif = o anda suren turlar + o anda baslayanlar. Bir tur
    fiyatlanirken daha erken baslamis her turun bitisi bilinir, sonraki turlar o ani
    kapsamaz; bu yuzden aktif, cikan tablodaki gercek eszamanliliktir.

    Hiz, toplayici x vardiya ici dakika izgarasindan okunur (gun basina tek gizli cagri;
    gunun sonuna ve 360 dk otesine uzanir, otesi tek tek cagrilir).
    """
    nos, _, vbas, vbit = kadro
    P, m = len(nos), len(rel)
    G = int(max(np.max(vbit - vbas), 1440 + 360 - np.min(vbas)))
    hiz = gizli.toplayici_hizi(np.full(P * G, gun), np.repeat(nos, G),
                               np.tile(np.arange(G), P)).reshape(P, G).tolist()
    vb, ve = vbas.tolist(), vbit.tolist()
    son_ve = max(ve)  # mesai yedegi: bu bitisli vardiyalarin ekibi (adim 2)
    R, WY = rel.tolist(), (yurume / s.YURUME_HIZI).tolist()
    S, AA = arama.tolist(), elle.tolist()
    zsin = list(zbas) + [m]
    C = len(zsin) - 1
    R0 = [R[zsin[c]] for c in range(C)]
    alindi = [False] * C
    # kuyruk imleci, vardiya bitisi basina: o bitisli toplayicinin alabilecegi ilk zincir
    # (alinmamis ve ilk turu bitisten once serbest). Atlanan zincir o bitis icin hep
    # alinamaz kalir (kuyruk sabit), imlec yalniz ilerler. inf: mesai yedegi.
    imlec = dict.fromkeys([*set(ve), np.inf], 0)

    def sonraki(t, E):
        p = imlec[E]
        while p < C and (alindi[p] or R0[p] >= E):
            p += 1
        imlec[E] = p
        return p

    if oncelik is not None:
        sonraki = _oncelikli_kuyruk(R0, oncelik[zbas].tolist())

    n_sik = len(sik)
    o_bas, o_bit = [0.0] * m, [0.0] * m
    o_top = [0] * m
    o_mesai = [False] * m
    o_yedek = [False] * m
    o_aktif = [0] * m
    siradaki = [0] * P  # toplayicinin siradaki turu
    zson = [0] * P  # ve zincirinin son turu + 1
    yedek_mi = [False] * P
    heappop, heappush = heapq.heappop, heapq.heappush
    olay = [(vb[i], 0, i) for i in range(P)]
    heapq.heapify(olay)
    suren: list[float] = []  # suren turlarin bitisleri (yigin)
    kalan = C
    while olay:
        t = olay[0][0]
        baslayan = []
        while olay and olay[0][0] == t:
            _, tip, i = heappop(olay)
            if tip == 1:
                baslayan.append(i)
                continue
            if t < ve[i]:
                yedek = False
                c = sonraki(t, ve[i])
            elif ve[i] == son_ve and kalan:
                yedek = True  # vardiyasinda kimsenin almadigi zincir
                c = sonraki(t, np.inf)
            else:
                continue  # vardiyasi bitti
            if c >= C:
                continue  # vardiyasinda alabilecegi zincir kalmadi (kalanlar bitisten sonra serbest)
            alindi[c] = True
            kalan -= 1
            k = zsin[c]
            siradaki[i], zson[i], yedek_mi[i] = k, zsin[c + 1], yedek
            heappush(olay, (t if t > R[k] else R[k], 1, i))
        if not baslayan:
            continue
        while suren and suren[0] <= t:
            heappop(suren)
        aktif = len(suren) + len(baslayan)
        cc = sik[aktif - 1] if aktif <= n_sik else sik[-1]
        for i in baslayan:
            k = siradaki[i]
            dk = int(t - vb[i])
            if dk < G:
                h = hiz[i][dk]
            else:
                h = float(gizli.toplayici_hizi(np.array([gun]), nos[i:i + 1], np.array([dk]))[0])
            bit = t + (WY[k] / h + S[k] + AA[k] / h) / cc / 60.0
            heappush(suren, bit)
            o_bas[k], o_bit[k], o_top[k], o_aktif[k] = t, bit, i, aktif
            o_mesai[k] = t >= ve[i]
            o_yedek[k] = yedek_mi[i]
            k += 1
            if k < zson[i]:
                siradaki[i] = k
                heappush(olay, (bit if bit > R[k] else R[k], 1, i))
            else:
                heappush(olay, (bit, 0, i))
    if kalan:
        raise AssertionError(f"atanmamis zincir kaldi: {kalan}")
    return (np.array(o_bas), np.array(o_bit), np.array(o_top, dtype=np.int64),
            np.array(o_mesai, dtype=bool), np.array(o_yedek, dtype=bool),
            np.array(o_aktif, dtype=np.int64))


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
    if "serbest_dk" in r.ek:
        rel = np.maximum(rel, r.ek["serbest_dk"][bas])
    t_oncelik = r.ek["oncelik"][bas] if "oncelik" in r.ek else None
    gec = rel >= b.son_bit[hg]
    if gec.any():
        raise ValueError(f"vardiya disi tur: {int(gec.sum())} tur gunun son vardiya "
                         f"bitisinde ya da sonra serbest kaliyor (plan baska gune koymali); ilk "
                         f"{list(zip(pd.DatetimeIndex(t_tarih[gec][:3]).date, r.tur_no[bas][gec][:3]))}")
    t_satir = np.diff(np.append(bas, n))
    t_adet = np.add.reduceat(r.adet, bas)
    hacim_satir = r.adet * b.hacim[r.u]
    if np.isnan(hacim_satir).any():
        raise ValueError("urun_fizik'te hacmi olmayan urun")
    t_hacim = np.add.reduceat(hacim_satir, bas)
    asan = (t_hacim > s.ARABA_HACMI_DM3 + EPS) & (t_satir > 1)
    if asan.any():
        raise ValueError(f"araba hacmi ({s.ARABA_HACMI_DM3} dm3) asiliyor: {int(asan.sum())} tur, "
                         f"ilk tur_no {r.tur_no[bas][asan][:5].tolist()}")
    yurume = _tur_yurume(r, bas, b)
    ara = gizli.arama_sn(b.l_seviye[r.l], gun[ti], b.l_no[r.l])
    t_ara = np.bincount(ti, weights=ara, minlength=T)
    t_elle = t_adet * s.ADET_ALMA_SN
    if b.ayirma_sn > 0:
        cok_emirli = np.minimum.reduceat(r.e, bas) != np.maximum.reduceat(r.e, bas)
        t_elle = t_elle + t_satir * b.ayirma_sn * cok_emirli

    # zincirler: (gun, zincir) ilk gorunus sirasi = ilk tur_no sirasi (turlar sirali)
    tz = r.zincir[bas]
    tz = np.where(tz < 0, np.arange(T), tz)  # zincirsiz plan: her tur kendi zinciri
    zkod, _ = pd.factorize(gun * (int(tz.max()) + 1) + tz)
    sira = np.argsort(zkod, kind="stable")
    zk = zkod[sira]
    zbas_g = np.flatnonzero(np.append(True, zk[1:] != zk[:-1]))

    sik = gizli.sikisiklik_carpani(np.arange(1, MAX_TOPLAYICI + 1)).tolist()
    t_bas, t_bit = np.empty(T), np.empty(T)
    t_top = np.empty(T, dtype=object)
    t_mesai = np.zeros(T, bool)
    t_yedek = np.zeros(T, bool)
    t_aktif = np.zeros(T, np.int64)
    gs = gun[sira]
    gun_bas = np.flatnonzero(np.append(True, gs[1:] != gs[:-1]))
    for a, z in zip(gun_bas.tolist(), np.append(gun_bas[1:], T).tolist()):
        j = sira[a:z]
        kadro = b.kadro[int(hg[j[0]])]
        zb = zbas_g[(zbas_g >= a) & (zbas_g < z)] - a
        o_bas, o_bit, o_top, o_mesai, o_yedek, o_aktif = _gun_simule(
            int(gs[a]), rel[j], yurume[j], t_ara[j], t_elle[j], zb.tolist(),
            kadro, gizli, sik, None if t_oncelik is None else t_oncelik[j])
        t_bas[j], t_bit[j], t_mesai[j], t_yedek[j] = o_bas, o_bit, o_mesai, o_yedek
        t_aktif[j] = o_aktif
        t_top[j] = kadro[1][o_top]

    tur = pd.DataFrame({
        "tarih": t_tarih, "tur_no": r.tur_no[bas], "toplayici_id": t_top,
        "bas_dk": t_bas, "bit_dk": t_bit, "satir": t_satir, "adet": t_adet,
        "hacim_dm3": t_hacim, "yurume_m": yurume, "mesai_disi": t_mesai,
        "aktif_toplayici": t_aktif,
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
        "zincir": int(len(zbas_g)),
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
        "yedek_tur": int(t_yedek.sum()),
    }
    return ToplamaOlcumu(tur=tur, emir=em, ozet=ozet)

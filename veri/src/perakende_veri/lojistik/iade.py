"""Depoda iade isleme: iade gelisi, Lumoda'nin iade plani ve iade olcum cekirdegi.

Tablolar
--------
- `iade_gelis` (iade_id): `tarih, gelis_dk, urun_id, adet, kaynak`. Depoya gelen her
  iade (spec §4.5):
    - `kaynak = "online"`: CRM online iade fis satiri basina bir iade (`O-<fis_satir_id>`).
      Fisin gunu depoya gelis gunudur (yayimlanan dunyada iade o gun depo stoguna girer).
    - `kaynak = "kapali_magaza"`: `sevkiyat`'taki `iade_depoya` satirlari, (varis gunu,
      kaynak magaza, urun) basina bir iade (`K-<magaza>-<YYYYMMDD>-<urun_id>`), varis
      gununde. Varisi bos ya da pencere disi satir `ValueError` (yayimlanan veride yok).
  `gelis_dk`, `IADE_KARGO_SAATLERI` partilerinden biridir (`IADE_KARGO_PAYLARI`
  olasiliklariyla). Cekilis gun basina tek ureteçtendir: online iadeler
  `lojistik_uretici("gelis", gun)`, kapali magaza iadeleri `("gelis", gun, 1)`; gun
  icinde iade_id sirasiyla. Cekilis iade satiri basinadir (girdide fis yok: ayni fisin
  satirlari ayri partilere dusebilir). KUCUK olcekte gunun iade kumesi farkli oldugundan
  ayni iade TAM'dakinden farkli parti cekebilir. Tablo (tarih, gelis_dk, iade_id)
  sirasindadir: gun icindeki gelis sirasi budur.

IadePlani
---------
`pd.DataFrame`: `tarih, koli_no, koli_tipi, iade_id, adet, hedef_lokasyon_id`. Bir satir,
bir iadenin (bir kismi) bir koliye konmasidir. `(tarih, koli_no)` bir kolidir (gun icinde
tekil); kolinin tek `koli_tipi`'i ve tek `hedef_lokasyon_id`'si olur. Bir iade birden cok
koliye bolunebilir; adetleri toplami iadenin adetidir. Iade gelis gununde islenir
(`tarih` = iadenin gelis `tarih`'i). Hedef, `depo_lokasyon`'dan herhangi bir goz olabilir:
birlestiren bir plan koliyi dogrudan urunun toplama gozune koyabilir (`depo.lokasyon_ata`).

Lumoda'nin kurali (spec §5, `lumoda_iade_plani`): gun icinde gelis sirasiyla, urune
bakilmadan `LUMODA_IADE_KOLI` koliye; siradaki satir (hacim ya da agirlikca) sigmazsa koli
kapanir; gun sonunda acik koli kapanir. Kapanan her koli rezervin siradaki gozune gider:
rezerv gozleri `lokasyon_no` sirasiyla sabit bir dongudur, imlec gunler boyunca (tarih
sirasiyla) surer ve basa sarar. Tek basina bos koliye sigmayan satir bolunur: acik koli
kapanir, satir koliye sigan en cok adetlik parcalara ayrilir, son parcanin kolisi acik
kalir. Lumoda'nin kurali gizli gercege bakmaz.

`koridor_iade_plani` Lumoda degildir: ayni next-fit kuralini, gun icinde urunun toplama
gozunun koridoruna gore ayrilmis gruplarda uygular (grup degisince koli kapanir). Gerceklik
bandinin (`bantlar.iade_birlestirme_payi`, R11) karsi planidir: basit bir birlestirmenin
Lumoda'ya kazandirdigi iscilik payi.

Olcum (`iade_olc_cekirdek`)
---------------------------
Motor sabittir, plan degisir. Yayimlanan tablolari `tablolar` sozlugunden (gelecekteki
yayim adlariyla: `TABLO_ADLARI`), gizli gercegi yalniz `gizli` argumanindan okur.

- Koli: icerik hacmi = Σ adet x `urun_fizik.hacim_dm3`; kullanilabilir hacim =
  `koli_tipi.hacim_dm3 x KOLI_KULLANILABILIR_PAY`; `hacim_dolulugu` = icerik /
  kullanilabilir. Icerigi kullanilabilir hacmi ya da `max_kg`'yi asan koli `ValueError`
  (adalet kapisi: birlestiren plan koliyi asiri doldurarak kazanamaz).
- Yerlestirme: koli basina bir gidis-donus, P-IADE -> hedef -> P-IADE (`depo.yurume_m`).
  `hedef_bolge` hedef gozun bolgesidir.
- Rafa dagitim (R11; spec §1 "rafa yerlestirme yuruyusu", §4.5 iade satisa doner): her
  adet o gun urununun toplama gozune (`yerlesim`, `depo.lokasyon_ata`) gitmelidir.
  `dagitim_m` (koli basina): hedeften cikip kolideki urunlerin hedeften FARKLI, tekil
  toplama gozlerini motorun sabit S sirasiyla (`lumoda_toplama_plani`'nin kurali: koridor
  (x) artan; kolinin ilk koridorunda onden arkaya, yon her koridorda doner; ayni bayda
  lokasyon_no yonle) gezip hedefe donen yuruyus. Butun urunlerinin gozune dogrudan konan
  kolinin dagitimi 0'dir. Sira planin degil motorundur: maliyet yalniz kolinin icerigine
  ve hedefine baglidir. Yerlesimde o gun gozu olmayan iade urunu `ValueError`
  (yayimlanan veride yok: aktif urunler online iade gelisini de sayar; kapali magaza
  urunlerinin hepsi baska olaylarla aktiftir, TAM ve KUCUK'te 0 satir).
- `kapasite_ihlali` (koli basina): ayni gun ayni goze konan kolilerin dis hacimleri
  (`koli_tipi.hacim_dm3`) toplami gozun `hacim_dm3`'unu asarsa o gozun butun kolileri.
  Sayilir, reddedilmez (gozun tasmasi seride gosterilebilecek gercek bir sonuctur).
  Gozde onceden duran stok bilinmez; yalniz o gunun kolileri sayilir.
- Iscilik (sn) = Σ adet x (ayiklama + koliye koyma) + koli x `KOLI_KAPAMA_SN` +
  (yerlestirme_m + dagitim_m) / `YURUME_HIZI`. Ayiklama ve koliye koyma hizlari `gizli.iade_hizi(gun,
  isci_no)`'dan. Plan isci tasimaz: motor isciyi GELISTEN atar. Gun icinde iadeler
  (gelis_dk, iade_id) sirasiyla dizilir, `isci_no = sira mod IADE_ISCI_SAYISI`; iadenin
  butun adetleri o iscinin hizlariyla islenir. Boylece ayni iade her planda ayni isleme
  maliyetini tasir (ortak rastgele sayi); planlar yalniz koli kapama ve yerlestirmede
  ayrisir. Kapama ve yuruyusler hizdan bagimsizdir. Koli basina `iscilik_sn`, kolideki
  satirlarin isleme payi (adetleriyle) + kapama + yerlestirme ve dagitim yuruyusu;
  toplamlar ozetle tutar.
- Olcum zaman simulasyonu yapmaz (iade masasinda kuyruk ve vardiya yok); gunler
  birbirinden bagimsizdir.

Dogrulama (Review Focus 4): olculen gunler `gunler` (verilmezse planin tarihleri).
Bu gunlerde gelen her iadenin adeti, planin bu gunlerdeki satirlarinda tam bir kez
bulunmali: eksik ya da eksik adetli iade "eksik", fazla adet ya da ayni (tarih, koli_no,
iade_id) satirinin tekrari "tekrar"; bilinmeyen iade_id / koli_tipi / hedef_lokasyon_id,
gelis gunu disinda islenen iade, iki tipli ya da iki hedefli koli, asiri dolu koli ->
`ValueError`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import sabitler as s
from .depo import lokasyon_ata, yurume_m
from .fizik import koli_tipi_tablosu
from .gizli import MAX_ISCI, GizliGercek
from .girdi import Girdi
from .rastgele import lojistik_uretici

GELIS_SUTUNLARI = ("iade_id", "tarih", "gelis_dk", "urun_id", "adet", "kaynak")
PLAN_SUTUNLARI = ("tarih", "koli_no", "koli_tipi", "iade_id", "adet", "hedef_lokasyon_id")
TABLO_ADLARI = ("iade_gelis", "urun_fizik", "koli_tipi", "depo_lokasyon", "yerlesim")
ONLINE, KAPALI = "online", "kapali_magaza"
IADE_NOKTASI = "P-IADE"  # iade isleme masasi: yerlestirme buradan cikar ve doner
EPS = 1e-6  # dm3 / kg; hacimler 3 basamakli, toplam hatasi bunun cok altinda
GUN = np.timedelta64(1, "D")
PARCA = 4_000_000  # yurume_m cagrisi basina bacak (bellek)

if not 1 <= s.IADE_ISCI_SAYISI <= MAX_ISCI:
    raise ValueError(f"IADE_ISCI_SAYISI 1..{MAX_ISCI} olmali")


@dataclass
class IadeOlcumu:
    koli: pd.DataFrame  # koli basina
    ozet: dict


def _ornek(x) -> str:
    x = sorted(set(map(str, x)))
    return f"{len(x)} adet: {x[:10]}{' ...' if len(x) > 10 else ''}"


# ---------------------------------------------------------------------------
# Gelis
# ---------------------------------------------------------------------------


def _parti_cek(tarih: np.ndarray, anahtar: tuple[int, ...], tohum: int) -> np.ndarray:
    """(tarih, iade_id) sirasindaki satirlar icin parti saati; gun basina tek ureteç."""
    saat = np.asarray(s.IADE_KARGO_SAATLERI, dtype=np.int64)
    pay = np.asarray(s.IADE_KARGO_PAYLARI, dtype=float)
    sonuc = np.empty(len(tarih), np.int64)
    if len(tarih) == 0:
        return sonuc
    gun = ((tarih - s.PENCERE[0].to_datetime64()) // GUN).astype(np.int64)
    sinir = np.flatnonzero(gun[1:] != gun[:-1]) + 1
    for b, e in zip(np.concatenate(([0], sinir)).tolist(), np.append(sinir, len(gun)).tolist()):
        r = lojistik_uretici("gelis", int(gun[b]), *anahtar, tohum=tohum)
        sonuc[b:e] = saat[r.choice(len(saat), size=e - b, p=pay)]
    return sonuc


def iade_gelis_uret(g: Girdi, tohum: int = s.LOJ_TOHUM) -> pd.DataFrame:
    """`iade_id, tarih, gelis_dk, urun_id, adet, kaynak` (modul belgesi)."""
    if len(s.IADE_KARGO_SAATLERI) != len(s.IADE_KARGO_PAYLARI) or not np.isclose(
            sum(s.IADE_KARGO_PAYLARI), 1.0):
        raise ValueError("IADE_KARGO_PAYLARI saatlerle esit uzunlukta ve toplami 1 olmali")
    oi = g.online_iade
    on = pd.DataFrame({
        "iade_id": "O-" + oi.fis_satir_id.astype(str).to_numpy(object),
        "tarih": pd.to_datetime(oi.tarih).dt.normalize().to_numpy("datetime64[ns]"),
        "urun_id": oi.urun_id.astype(str).to_numpy(object),
        "adet": oi.adet.to_numpy(np.int64),
        "kaynak": ONLINE,
    })

    sev = g.sevkiyat[g.sevkiyat.tip == "iade_depoya"]
    if sev.varis_tarihi.isna().any():
        raise ValueError(f"varisi bos iade_depoya satiri: {int(sev.varis_tarihi.isna().sum())}")
    if (sev.hedef != "DEPO").any():
        raise ValueError("iade_depoya satirinin hedefi DEPO olmali")
    varis = pd.to_datetime(sev.varis_tarihi).dt.normalize()
    disari = (varis < s.PENCERE[0]) | (varis > s.PENCERE[1])
    if disari.any():
        raise ValueError(f"pencere disinda varan iade_depoya satiri: {int(disari.sum())}")
    km = (sev.assign(tarih=varis, kaynak=sev.kaynak.astype(str), urun_id=sev.urun_id.astype(str))
          .groupby(["tarih", "kaynak", "urun_id"], as_index=False).adet.sum())
    km = pd.DataFrame({
        "iade_id": ("K-" + km.kaynak + "-" + km.tarih.dt.strftime("%Y%m%d") + "-"
                    + km.urun_id).to_numpy(object),
        "tarih": km.tarih.to_numpy("datetime64[ns]"),
        "urun_id": km.urun_id.to_numpy(object),
        "adet": km.adet.to_numpy(np.int64),
        "kaynak": KAPALI,
    })

    parcalar = []
    for d, anahtar in ((on, ()), (km, (1,))):
        d = d.sort_values(["tarih", "iade_id"], kind="stable").reset_index(drop=True)
        d["gelis_dk"] = _parti_cek(d.tarih.to_numpy("datetime64[ns]"), anahtar, tohum)
        parcalar.append(d)
    gel = pd.concat(parcalar, ignore_index=True)
    if gel.iade_id.duplicated().any():
        raise ValueError(f"iade_id tekrar ediyor: {_ornek(gel.iade_id[gel.iade_id.duplicated()])}")
    if (gel.adet <= 0).any():
        raise ValueError("iade adeti pozitif olmali")
    gel = gel.sort_values(["tarih", "gelis_dk", "iade_id"], kind="stable").reset_index(drop=True)
    return gel[list(GELIS_SUTUNLARI)]


# ---------------------------------------------------------------------------
# Lumoda'nin bugunku kurali (spec §5): gelis sirasiyla tek tip koli, dolan koli rezerve
# ---------------------------------------------------------------------------


def _rezerv_dongusu(lokasyon: pd.DataFrame) -> np.ndarray:
    rez = (lokasyon[lokasyon.bolge == "rezerv"].sort_values("lokasyon_no")
           .lokasyon_id.to_numpy(object))
    if len(rez) == 0:
        raise ValueError("rezerv bolgesinde goz yok")
    return rez


def _sirayla_doldur(g: pd.DataFrame, fizik: pd.DataFrame, rez: np.ndarray, koli_tipi: str,
                    kt: pd.DataFrame, grup: np.ndarray | None = None) -> pd.DataFrame:
    """`g`'nin satir sirasiyla next-fit (Lumoda'nin kurali; modul belgesi). `grup` verilirse
    grup degisince de acik koli kapanir (gun icinde gruplar ardisik olmali). Kapanan her koli
    rezerv dongusunun siradaki gozune, gunler boyunca."""
    if koli_tipi not in kt.index:
        raise ValueError(f"bilinmeyen koli_tipi: {koli_tipi!r}")
    kap = float(kt.hacim_dm3[koli_tipi]) * s.KOLI_KULLANILABILIR_PAY
    kg = float(kt.max_kg[koli_tipi]) if "max_kg" in kt.columns else np.inf
    f = fizik.set_index("urun_id")
    hv = g.urun_id.map(f.hacim_dm3).to_numpy(float)
    aw = g.urun_id.map(f.agirlik_kg).to_numpy(float)
    if np.isnan(hv).any() or np.isnan(aw).any():
        raise ValueError(f"fizigi olmayan urun: {_ornek(g.urun_id[np.isnan(hv) | np.isnan(aw)])}")
    tarih = pd.to_datetime(g.tarih).dt.normalize().to_numpy("datetime64[ns]")
    gun = tarih.astype("datetime64[D]").astype(np.int64).tolist()
    adet = g.adet.to_numpy(np.int64).tolist()
    grp = [0] * len(g) if grup is None else np.asarray(grup).tolist()

    o_satir, o_adet, o_koli = [], [], []
    koli_gun = []  # koli basina gun (koli sirasi = gun sirasi)
    koli, acik, dolu, ag, onceki = -1, False, 0.0, 0.0, None
    for i, (d, gr, a, v, w) in enumerate(zip(gun, grp, adet, hv.tolist(), aw.tolist())):
        if (d, gr) != onceki:
            acik, onceki = False, (d, gr)  # gun sonu (ya da grup sonu): acik koli kapanir
        H, W = a * v, a * w
        if H <= kap + EPS and W <= kg + EPS:
            if acik and (dolu + H > kap + EPS or ag + W > kg + EPS):
                acik = False  # siradaki satir sigmadi: koli kapanir
            if not acik:
                koli += 1
                koli_gun.append(d)
                acik, dolu, ag = True, 0.0, 0.0
            o_satir.append(i), o_adet.append(a), o_koli.append(koli)
            dolu += H
            ag += W
            continue
        # satir tek koliye sigmaz: acik koli kapanir, satir bolunur
        k = int(min(np.floor((kap + EPS) / v), np.floor((kg + EPS) / w)))
        if k < 1:
            raise ValueError(f"tek adedi {koli_tipi} koliye sigmayan urun: {g.urun_id.iloc[i]}")
        kalan = a
        while kalan > 0:
            m = min(k, kalan)
            koli += 1
            koli_gun.append(d)
            o_satir.append(i), o_adet.append(m), o_koli.append(koli)
            dolu, ag = m * v, m * w
            kalan -= m
        acik = True  # son parcanin kolisi acik kalir

    o_satir = np.asarray(o_satir, dtype=np.int64)
    o_koli = np.asarray(o_koli, dtype=np.int64)
    koli_gun = np.asarray(koli_gun, dtype=np.int64)
    ilk = np.ones(len(koli_gun), bool)
    ilk[1:] = koli_gun[1:] != koli_gun[:-1]
    koli_no = np.arange(len(koli_gun)) - np.maximum.accumulate(
        np.where(ilk, np.arange(len(koli_gun)), 0))
    return pd.DataFrame({
        "tarih": tarih[o_satir],
        "koli_no": koli_no[o_koli].astype(np.int64),
        "koli_tipi": koli_tipi,
        "iade_id": g.iade_id.to_numpy(object)[o_satir],
        "adet": np.asarray(o_adet, dtype=np.int64),
        "hedef_lokasyon_id": rez[o_koli % len(rez)],  # rezerv dongusu, gunler boyunca
    })


def lumoda_iade_plani(gelis: pd.DataFrame, fizik: pd.DataFrame, lokasyon: pd.DataFrame,
                      koli_tipi: str = s.LUMODA_IADE_KOLI,
                      koli_tablosu: pd.DataFrame | None = None) -> pd.DataFrame:
    """Lumoda'nin iade plani (IadePlani; modul belgesi). `koli_tipi` yalniz karsilastirma
    icindir (ayni kural baska koliyle); Lumoda'nin kolisi `LUMODA_IADE_KOLI`."""
    kt = (koli_tipi_tablosu() if koli_tablosu is None else koli_tablosu).set_index("koli_tipi")
    rez = _rezerv_dongusu(lokasyon)
    g = gelis.sort_values(["tarih", "gelis_dk", "iade_id"], kind="stable").reset_index(drop=True)
    return _sirayla_doldur(g, fizik, rez, koli_tipi, kt)


def koridor_iade_plani(gelis: pd.DataFrame, fizik: pd.DataFrame, lokasyon: pd.DataFrame,
                       yerlesim: pd.DataFrame, koli_tipi: str = s.LUMODA_IADE_KOLI,
                       koli_tablosu: pd.DataFrame | None = None) -> pd.DataFrame:
    """Koridora gore ayiran iade plani (Gorev 12, `bantlar.iade_birlestirme_payi`; R11).

    Lumoda DEGILDIR: gerceklik bandinin olcegi olan basit bir birlestirme. Gun icinde
    iadeler urununun o gunku toplama gozunun (`depo.lokasyon_ata`) koridoruna gore
    gruplanir (koridor artan); her grupta gelis sirasiyla Lumoda'nin next-fit kurali
    (ayni koli tipi, sigmayan satir bolunur); grup degisince koli kapanir. Koliler rezerv
    dongusune gider (gunler boyunca, 0'dan), Lumoda'daki gibi. Boylece iki plan yalniz
    kolinin icerigiyle, yani raftaki dagitim yuruyusuyle ayrisir. O gun gozu olmayan iade
    urunu `ValueError`."""
    kt = (koli_tipi_tablosu() if koli_tablosu is None else koli_tablosu).set_index("koli_tipi")
    rez = _rezerv_dongusu(lokasyon)
    g = gelis.sort_values(["tarih", "gelis_dk", "iade_id"], kind="stable").reset_index(drop=True)
    goz = lokasyon_ata(yerlesim, g.urun_id.to_numpy(object),
                       pd.to_datetime(g.tarih).to_numpy("datetime64[ns]"))
    yok = pd.isna(goz)
    if yok.any():
        raise ValueError(f"yerlesimde o gun gozu olmayan iade urunu {_ornek(g.urun_id[yok])}")
    kor = pd.Series(goz).map(lokasyon.set_index("lokasyon_id").koridor).to_numpy()
    if pd.isna(kor).any():
        raise ValueError("yerlesimdeki goz depo_lokasyon'da yok")
    g = g.assign(koridor=kor).sort_values(["tarih", "koridor"], kind="stable")  # grup icinde gelis sirasi
    return _sirayla_doldur(g.reset_index(drop=True), fizik, rez, koli_tipi, kt,
                           grup=g.koridor.to_numpy())


# ---------------------------------------------------------------------------
# Olcum baglami: yayimlanan tablolardan diziler
# ---------------------------------------------------------------------------


@dataclass
class _Baglam:
    g_idx: pd.Index
    g_urun: np.ndarray
    g_tarih: np.ndarray  # datetime64[ns]
    g_gun: np.ndarray  # PENCERE[0]'dan gun
    g_adet: np.ndarray
    g_isci: np.ndarray  # gun icindeki gelis sirasi mod IADE_ISCI_SAYISI
    g_hacim: np.ndarray  # adet basina dm3
    g_kg: np.ndarray  # adet basina kg
    k_idx: pd.Index
    k_hacim: np.ndarray  # dis hacim (dm3)
    k_kap: np.ndarray  # kullanilabilir hacim (dm3)
    k_kg: np.ndarray
    k_tl: np.ndarray
    l_idx: pd.Index
    l_ids: np.ndarray
    l_bolge: np.ndarray
    l_hacim: np.ndarray
    l_x: np.ndarray
    l_y: np.ndarray
    l_no: np.ndarray
    lokasyon: pd.DataFrame
    yerlesim: pd.DataFrame


def _baglam(tablolar: Mapping[str, pd.DataFrame]) -> _Baglam:
    eksik = [a for a in TABLO_ADLARI if a not in tablolar]
    if eksik:
        raise ValueError(f"tablolar eksik: {eksik}")
    g = tablolar["iade_gelis"].reset_index(drop=True)
    if g.iade_id.duplicated().any():
        raise ValueError(f"iade_gelis'te tekrar eden iade_id {_ornek(g.iade_id[g.iade_id.duplicated()])}")
    if (g.adet <= 0).any():
        raise ValueError("iade_gelis'te adet pozitif olmali")
    tarih = pd.to_datetime(g.tarih).dt.normalize().to_numpy("datetime64[ns]")
    gun = ((tarih - s.PENCERE[0].to_datetime64()) // GUN).astype(np.int64)
    # isci: gun icinde (gelis_dk, iade_id) sirasi; plandan bagimsiz
    iid = g.iade_id.to_numpy(object)
    id_sira = np.empty(len(g), np.int64)
    id_sira[np.argsort(iid, kind="stable")] = np.arange(len(g))
    o = np.lexsort((id_sira, g.gelis_dk.to_numpy(np.int64), gun))
    yeni = np.ones(len(o), bool)
    yeni[1:] = gun[o][1:] != gun[o][:-1]
    sira = np.arange(len(o)) - np.maximum.accumulate(np.where(yeni, np.arange(len(o)), 0))
    isci = np.empty(len(g), np.int64)
    isci[o] = sira % s.IADE_ISCI_SAYISI
    f = tablolar["urun_fizik"].set_index("urun_id")
    hv = g.urun_id.map(f.hacim_dm3).to_numpy(float)
    aw = g.urun_id.map(f.agirlik_kg).to_numpy(float)
    if np.isnan(hv).any() or np.isnan(aw).any():
        raise ValueError(f"urun_fizik'te olmayan urun {_ornek(g.urun_id[np.isnan(hv) | np.isnan(aw)])}")
    kt = tablolar["koli_tipi"].reset_index(drop=True)
    lok = tablolar["depo_lokasyon"].reset_index(drop=True)
    return _Baglam(
        g_idx=pd.Index(iid), g_urun=g.urun_id.astype(str).to_numpy(object), g_tarih=tarih, g_gun=gun, g_adet=g.adet.to_numpy(np.int64),
        g_isci=isci, g_hacim=hv, g_kg=aw,
        k_idx=pd.Index(kt.koli_tipi), k_hacim=kt.hacim_dm3.to_numpy(float),
        k_kap=kt.hacim_dm3.to_numpy(float) * s.KOLI_KULLANILABILIR_PAY,
        k_kg=kt.max_kg.to_numpy(float) if "max_kg" in kt.columns else np.full(len(kt), np.inf),
        k_tl=kt.birim_tl.to_numpy(float) if "birim_tl" in kt.columns else np.full(len(kt), np.nan),
        l_idx=pd.Index(lok.lokasyon_id), l_ids=lok.lokasyon_id.to_numpy(object),
        l_bolge=lok.bolge.to_numpy(object), l_hacim=lok.hacim_dm3.to_numpy(float),
        l_x=lok.x.to_numpy(float), l_y=lok.y.to_numpy(float),
        l_no=lok.lokasyon_no.to_numpy(np.int64), lokasyon=lok, yerlesim=tablolar["yerlesim"],
    )


# ---------------------------------------------------------------------------
# Plan dogrulama (Review Focus 4)
# ---------------------------------------------------------------------------


@dataclass
class _Olculen:
    gun: np.ndarray  # satir basina, (gun, koli_no, iade) sirasinda
    tarih: np.ndarray
    koli_no: np.ndarray
    i: np.ndarray  # iade kodu
    k: np.ndarray  # koli tipi kodu
    lk: np.ndarray  # hedef lokasyon kodu
    adet: np.ndarray
    ilgili: np.ndarray  # olculen gunlerde gelen iadelerin kodlari


def _tamsayi(p: pd.DataFrame, c: str) -> np.ndarray:
    x = p[c].to_numpy()
    if not np.issubdtype(x.dtype, np.integer):
        xf = x.astype(float)
        if (xf != np.round(xf)).any():
            raise ValueError(f"{c} tamsayi olmali")
    return x.astype(np.int64)


def _dogrula(plan: pd.DataFrame, b: _Baglam, gunler) -> _Olculen:
    if plan is None or len(plan) == 0:
        raise ValueError("bos plan: olculecek koli yok")
    eksik_sutun = [c for c in PLAN_SUTUNLARI if c not in plan.columns]
    if eksik_sutun:
        raise ValueError(f"planda eksik sutun: {eksik_sutun}")
    p = plan.loc[:, list(PLAN_SUTUNLARI)].reset_index(drop=True)
    bos = p.isna().any()
    if bos.any():
        raise ValueError(f"planda bos deger: {list(bos.index[bos])}")
    tarih = pd.to_datetime(p.tarih).dt.normalize().to_numpy("datetime64[ns]")
    koli_no = _tamsayi(p, "koli_no")
    adet = _tamsayi(p, "adet")
    if (adet <= 0).any():
        raise ValueError("plan satirinda adet pozitif olmali")
    if (koli_no < 0).any():
        raise ValueError("koli_no negatif olamaz")

    gi = b.g_idx.get_indexer(p.iade_id)
    if (gi < 0).any():
        raise ValueError(f"bilinmeyen iade_id {_ornek(p.iade_id[gi < 0])}")
    ki = b.k_idx.get_indexer(p.koli_tipi)
    if (ki < 0).any():
        raise ValueError(f"bilinmeyen koli_tipi {_ornek(p.koli_tipi[ki < 0])}")
    li = b.l_idx.get_indexer(p.hedef_lokasyon_id)
    if (li < 0).any():
        raise ValueError(f"bilinmeyen hedef_lokasyon_id {_ornek(p.hedef_lokasyon_id[li < 0])}")
    farkli = tarih != b.g_tarih[gi]
    if farkli.any():
        raise ValueError(f"iade gelis gunu disinda islenemez {_ornek(p.iade_id[farkli])}")

    gun = b.g_gun[gi]
    if (gun < 0).any():
        raise ValueError("pencereden once gelis gunu")
    # kanonik sira (gun, koli_no, iade): toplamlar planin satir sirasindan bagimsiz
    o = np.lexsort((gi, koli_no, gun))
    gun, tarih, koli_no, gi, ki, li, adet = (x[o] for x in (gun, tarih, koli_no, gi, ki, li, adet))
    ayni = (gun[1:] == gun[:-1]) & (koli_no[1:] == koli_no[:-1]) & (gi[1:] == gi[:-1])
    if ayni.any():
        raise ValueError("planda tekrar eden satir (tarih, koli_no, iade_id) "
                         f"{_ornek(b.g_idx[gi[1:][ayni]])}")

    if gunler is None:
        olcgun = np.unique(tarih)
    else:
        olcgun = np.unique(pd.to_datetime(pd.Series(list(gunler))).dt.normalize()
                           .to_numpy("datetime64[ns]"))
    olc = np.isin(tarih, olcgun)
    if not olc.any():
        raise ValueError("olculen gunlerde plan satiri yok")
    toplam = np.bincount(gi[olc], weights=adet[olc], minlength=len(b.g_adet)).astype(np.int64)
    fazla = toplam > b.g_adet
    if fazla.any():
        raise ValueError(f"planda tekrar eden (fazla) adet: {_ornek(b.g_idx[fazla])} iadede")
    ilgili = np.isin(b.g_tarih, olcgun)
    eksik = ilgili & (toplam < b.g_adet)
    if eksik.any():
        raise ValueError(f"planda eksik iade ya da adet: {_ornek(b.g_idx[eksik])} iadede")

    i = np.flatnonzero(olc)
    r = _Olculen(gun=gun[i], tarih=tarih[i], koli_no=koli_no[i], i=gi[i], k=ki[i], lk=li[i],
                 adet=adet[i], ilgili=np.flatnonzero(ilgili))
    # koli icinde tek koli_tipi ve tek hedef
    ayni_koli = (r.gun[1:] == r.gun[:-1]) & (r.koli_no[1:] == r.koli_no[:-1])
    for ad, x, ids in (("koli_tipi", r.k, b.k_idx), ("hedef_lokasyon_id", r.lk, b.l_idx)):
        iki = ayni_koli & (x[1:] != x[:-1])
        if iki.any():
            j = np.flatnonzero(iki)[:5]
            raise ValueError(f"koli icinde birden cok {ad}: "
                             f"{list(zip(pd.DatetimeIndex(r.tarih[j]).date, r.koli_no[j].tolist()))} "
                             f"({list(ids[x[j]])} / {list(ids[x[j + 1]])})")
    return r


# ---------------------------------------------------------------------------
# Olcum cekirdegi
# ---------------------------------------------------------------------------


def _yurume(a: np.ndarray, z: np.ndarray, lokasyon: pd.DataFrame) -> np.ndarray:
    d = np.empty(len(a))
    for k in range(0, len(a), PARCA):
        d[k:k + PARCA] = yurume_m(a[k:k + PARCA], z[k:k + PARCA], lokasyon)
    return d


def _dagitim(ki: np.ndarray, goz: np.ndarray, hedef: np.ndarray, b: _Baglam) -> np.ndarray:
    """Koli basina rafa dagitim yuruyusu (modul belgesi). `ki`: satirin kolisi, `goz`:
    satir urununun toplama gozu kodu, `hedef`: koli basina hedef kodu."""
    B = len(hedef)
    L = len(b.l_ids)
    ziyaret = goz != hedef[ki]
    anahtar = np.unique(ki[ziyaret].astype(np.int64) * L + goz[ziyaret])  # tekil (koli, goz)
    if len(anahtar) == 0:
        return np.zeros(B)
    kb, gz = anahtar // L, anahtar % L
    x, y, no = b.l_x[gz], b.l_y[gz], b.l_no[gz]
    # S sirasi (lumoda_toplama_plani ile ayni kural): koli icinde koridor (x) artan; ilk
    # koridorda y artan, yon her koridorda doner
    o1 = np.lexsort((no, y, x, kb))
    kb1, x1 = kb[o1], x[o1]
    yeni_koli = np.ones(len(o1), bool)
    yeni_koli[1:] = kb1[1:] != kb1[:-1]
    yeni_kor = yeni_koli.copy()
    yeni_kor[1:] |= x1[1:] != x1[:-1]
    kor = np.cumsum(yeni_kor)
    kor_ilk = np.maximum.accumulate(np.where(yeni_koli, kor, 0))
    tek = (kor - kor_ilk) % 2 == 1
    o2 = o1[np.lexsort((np.where(tek, -no[o1], no[o1]), np.where(tek, -y[o1], y[o1]), x1, kb1))]
    kb2, gz2 = kb[o2], gz[o2]
    ilk = np.ones(len(o2), bool)
    ilk[1:] = kb2[1:] != kb2[:-1]
    son = np.append(ilk[1:], True)
    onceki = np.empty(len(o2), np.int64)
    onceki[1:] = gz2[:-1]
    onceki[ilk] = hedef[kb2[ilk]]
    a = b.l_ids[np.concatenate([onceki, gz2[son]])]
    z = b.l_ids[np.concatenate([gz2, hedef[kb2[son]]])]
    koli = np.concatenate([kb2, kb2[son]])
    return np.bincount(koli, weights=_yurume(a, z, b.lokasyon), minlength=B)


def iade_olc_cekirdek(
    plan: pd.DataFrame,
    tablolar: Mapping[str, pd.DataFrame],
    gizli: GizliGercek,
    gunler: Sequence[pd.Timestamp] | None = None,
) -> IadeOlcumu:
    """Bir iade planini koli sayisi, doluluk, iscilik, yerlestirme yuruyusu ve rafa dagitim
    yuruyusune (`dagitim_m`: urun o gunku toplama gozune, Lumoda yerlesimiyle) cevirir
    (modul belgesi). `gunler`: olculecek gunler (verilmezse planin butun tarihleri)."""
    b = _baglam(tablolar)
    r = _dogrula(plan, b, gunler)
    n = len(r.i)
    yeni = np.ones(n, bool)
    yeni[1:] = (r.gun[1:] != r.gun[:-1]) | (r.koli_no[1:] != r.koli_no[:-1])
    bas = np.flatnonzero(yeni)
    B = len(bas)
    ki = np.cumsum(yeni) - 1  # satirin kolisi

    hacim = np.bincount(ki, weights=r.adet * b.g_hacim[r.i], minlength=B)
    kg = np.bincount(ki, weights=r.adet * b.g_kg[r.i], minlength=B)
    tip = r.k[bas]
    kap = b.k_kap[tip]
    asan = hacim > kap + EPS
    if asan.any():
        j = np.flatnonzero(asan)[:5]
        raise ValueError(f"koli kullanilabilir hacim siniri asiliyor: {int(asan.sum())} koli, ilk "
                         f"{list(zip(pd.DatetimeIndex(r.tarih[bas][j]).date, r.koli_no[bas][j].tolist()))}")
    agir = kg > b.k_kg[tip] + EPS
    if agir.any():
        j = np.flatnonzero(agir)[:5]
        raise ValueError(f"koli agirlik siniri asiliyor: {int(agir.sum())} koli, ilk "
                         f"{list(zip(pd.DatetimeIndex(r.tarih[bas][j]).date, r.koli_no[bas][j].tolist()))}")

    # yerlestirme: P-IADE -> hedef -> P-IADE, koli basina
    hedef = r.lk[bas]
    h_ids = b.l_ids[hedef]
    nokta = np.full(B, IADE_NOKTASI, dtype=object)
    yerlestirme = yurume_m(nokta, h_ids, b.lokasyon) + yurume_m(h_ids, nokta, b.lokasyon)

    # rafa dagitim: her urun o gunku toplama gozune
    ig = r.ilgili
    goz_id = lokasyon_ata(b.yerlesim, b.g_urun[ig], b.g_tarih[ig])
    yok = pd.isna(goz_id)
    if yok.any():
        raise ValueError(f"yerlesimde o gun gozu olmayan iade urunu {_ornek(b.g_urun[ig][yok])}")
    goz_kod = np.full(len(b.g_adet), -1, np.int64)
    goz_kod[ig] = b.l_idx.get_indexer(goz_id)
    if (goz_kod[ig] < 0).any():
        raise ValueError("yerlesimdeki goz depo_lokasyon'da yok")
    dagitim = _dagitim(ki, goz_kod[r.i], hedef, b)

    # kapasite: ayni gun ayni goze konan kolilerin dis hacmi
    k_gun = r.gun[bas]
    anahtar = k_gun * len(b.l_ids) + hedef
    _, ters = np.unique(anahtar, return_inverse=True)
    goz_hacim = np.bincount(ters, weights=b.k_hacim[tip])
    ihlal = goz_hacim[ters] > b.l_hacim[hedef] + EPS

    # isleme: iadenin iscisinin hizlariyla (gelisten, plandan bagimsiz)
    adet_sn = np.full(len(b.g_adet), np.nan)
    ay, ko = gizli.iade_hizi(b.g_gun[ig], b.g_isci[ig])
    adet_sn[ig] = ay + ko
    isleme = np.bincount(ki, weights=r.adet * adet_sn[r.i], minlength=B)
    if np.isnan(isleme).any():
        raise AssertionError("olculen satirin iadesi ilgili kumede degil")
    yur_sn = yerlestirme / s.YURUME_HIZI
    dag_sn = dagitim / s.YURUME_HIZI
    iscilik = isleme + s.KOLI_KAPAMA_SN + yur_sn + dag_sn
    doluluk = hacim / kap

    koli = pd.DataFrame({
        "tarih": r.tarih[bas],
        "koli_no": r.koli_no[bas],
        "koli_tipi": b.k_idx.to_numpy(object)[tip],
        "hedef_lokasyon_id": h_ids,
        "hedef_bolge": b.l_bolge[hedef],
        "satir": np.diff(np.append(bas, n)),
        "adet": np.add.reduceat(r.adet, bas),
        "hacim_dm3": hacim,
        "agirlik": kg,
        "hacim_dolulugu": doluluk,
        "kapasite_ihlali": ihlal,
        "yerlestirme_m": yerlestirme,
        "dagitim_m": dagitim,
        "iscilik_sn": iscilik,
    })
    ozet = {
        "gun": int(len(np.unique(k_gun))),
        "iade": int(len(ig)),
        "adet": int(r.adet.sum()),
        "koli_sayisi": int(B),
        "koli_dolulugu": float(doluluk.mean()),
        "koli_dolulugu_hacim": float(hacim.sum() / kap.sum()),
        "koli_tl": float(b.k_tl[tip].sum()),
        "iscilik_saat": float(iscilik.sum() / 3600),
        "isleme_saat": float(isleme.sum() / 3600),
        "kapama_saat": float(B * s.KOLI_KAPAMA_SN / 3600),
        "yerlestirme_saat": float(yur_sn.sum() / 3600),
        "yerlestirme_m": float(yerlestirme.sum()),
        "dagitim_saat": float(dag_sn.sum() / 3600),
        "dagitim_m": float(dagitim.sum()),
        "kapasite_ihlali": int(ihlal.sum()),
    }
    return IadeOlcumu(koli=koli, ozet=ozet)

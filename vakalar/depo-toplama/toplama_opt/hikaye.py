"""Hikâyenin sahnesi, demo ve geç siparişlerin günleri.

Sahne ve demo manşet penceresinden seçilen iki sıradan gündür, yayımlanan dünyada (yol 0). `gecler` pencerenin
bütün günlerini anlatır: geç online siparişler hangi günlerde birikiyor, o gün kadro ne yapıyordu.

Günler sonuçlara bakmadan seçilir: sahne online sipariş sayısı pencerenin pazartesi medyanına, demo hafta içi
medyanına en yakın gündür (eşitlikte erken olan). Bir günün ölçümü, o günün parçasının planından o günde
toplanan emirlerdir; turlar büyük koşudakilerle aynıdır. Yalnız sayı üretir, cümle kurmaz.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import ONLINE_KESIM_DK

from . import olcu, parca
from . import sabitler as s
from .ayar import Ayar
from .girdi import ONLINE, gun_dizini
from .gruplama import emir_hacmi
from .kollar import KOLLAR
from .plan import ARABA_UST
from .yakinlik import gun_uclari
from .yurume import BOY_DM, KOL_DM, KORIDOR_DM, RAF_DM, SEVK_DM, en_kisa_m

if TYPE_CHECKING:
    from .kosucu import Kosucu

YAKIN_RAF = 3  # örnekteki siparişlerin gözleri aynı koridorda, en çok bu kadar raf arayla
OBEK_KOLLARI = ("K0", "K2", "K3", "K4", "K5")  # örnekteki siparişlerin kaç ayrı tura dağıldığı sayılan kollar
DEMO_SAATLERI = range(7, 15)  # mağaza işinin düştüğü 06:00'dan sonra, kesimden önceki son saatten önce


def medyana_yakin(sayi: pd.Series) -> tuple[pd.Timestamp, float]:
    """Medyana en yakın değerin indeksi (eşitlikte ilki) ve medyan."""
    m = float(sayi.median())
    return (sayi - m).abs().idxmin(), m


def gun_sayilari(k: Kosucu, pencere: str, alan: str) -> pd.Series:
    d = k.defter(pencere)["parcalar"].values()
    return pd.Series([n for p in d for n in p[alan]], index=pd.to_datetime([g for p in d for g in p["gun"]]))


def gun_olcumu(k: Kosucu, pencere: str, gun: pd.Timestamp, kol: str, ayar: Ayar) -> olcu.Ayrinti:
    """Kolun o gün toplanan turları, yol 0'da. `satir` niteliği planın o günkü satırlarıdır (`raf`, `koridor`,
    `hacim`: siparişinin hacmi)."""
    p = next(p for p in k.parcalar[pencere] if p.bas <= gun <= p.bit)
    veri, g = parca.parca_girdisi(p, k.oku)
    grup = parca.GrupDefteri(k.dizin / "gruplar" / k.grup_anahtari / pencere / f"{p.ad}.npz")
    plan = parca.parca_plani(KOLLAR[kol], ayar, p, g, k.defter(pencere), grup.gruplayan(kol))
    plan = plan[plan.tarih == gun].reset_index(drop=True)
    a = olcu.ayrintili(plan, parca.plan_verisi(veri, plan, parca.Parca(gun, gun, p.pencere), s.AYIRMA_SN), 0)
    goz = g.lokasyon.iloc[olcu._yer(g.lokasyon.lokasyon_id, plan.lokasyon_id)]
    a.tur.attrs["satir"] = plan.assign(
        emir_id=plan.emir_id.astype(object), lokasyon_id=plan.lokasyon_id.astype(object), x=goz.x.to_numpy(), y=goz.y.to_numpy(),
        hacim=emir_hacmi(g)[olcu._yer(g.emir.emir_id, plan.emir_id)],
        koridor=np.searchsorted(KORIDOR_DM, np.rint(goz.x.to_numpy() * 10)), raf=np.searchsorted(RAF_DM, np.rint(goz.y.to_numpy() * 10)))
    return a


# ---------------------------------------------------------------------------
# Sahne
# ---------------------------------------------------------------------------


def _ornek(k0: olcu.Ayrinti) -> tuple[dict | None, int]:
    """Lumoda'nın gününde, aynı saat içinde düşmüş, aynı koridorda en çok `YAKIN_RAF` raf arayla duran, ayrı
    turlarda toplanan tek satırlı siparişler: en kalabalık küme (eşitlikte erken saat, soldaki koridor, öndeki raf)
    ve en az üç siparişlik, birbiriyle kesişmeyen kümelerin sayısı. `siparisler` ve tek tur, kümenin düşme sırasıyla bir
    tura (`EN_COK_SIPARIS`) ve arabaya sığan ilk siparişleridir; `kume_boyu` kümenin kendisidir."""
    t, st = k0.tur, k0.tur.attrs["satir"]
    tek = t[~t.magaza & (t.satir == 1)].merge(st[["tur_no", "emir_id", "urun_id", "lokasyon_id", "x", "y", "koridor", "raf", "hacim"]], on="tur_no")
    gun = t.tarih.iloc[0]
    e = k0.emir[k0.emir.tarih == gun]
    tek = tek.merge(e[["emir_id", "dusme_dk"]], on="emir_id")
    tek = tek[tek.dusme_dk >= 360].assign(saat=lambda d: d.dusme_dk // 60).sort_values(["saat", "koridor", "raf", "emir_id"])
    kumeler, ayrik = [], 0
    for _, d in tek.groupby(["saat", "koridor"], sort=True):
        raf, son = d.raf.to_numpy(), -1
        for a in np.unique(np.searchsorted(raf, raf)):
            b = np.searchsorted(raf, raf[a] + YAKIN_RAF, side="right")
            if b - a >= 3:
                kumeler.append(d.iloc[a:b])
                if a >= son:
                    ayrik, son = ayrik + 1, b
    if not kumeler:
        return None, 0
    kume = max(kumeler, key=len).sort_values(["dusme_dk", "emir_id"])  # `max` ilk en büyüğü verir
    d = kume[(kume.hacim.cumsum() <= ARABA_UST) & (np.arange(len(kume)) < s.EN_COK_SIPARIS)]
    birlikte = float(en_kisa_m(np.zeros(len(d), int), d.x.to_numpy(), d.y.to_numpy(), 1)[0])
    return {"kume_boyu": len(kume), "kume": kume.emir_id.tolist(), "saat": int(d.saat.iloc[0]), "koridor": int(d.koridor.iloc[0]) + 1,
            "siparisler": [{"emir": r.emir_id, "urun": r.urun_id, "goz": r.lokasyon_id, "raf": int(r.raf) + 1, "adet": int(r.adet),
                            "toplayici": r.toplayici_id, "dusme_dk": int(r.dusme_dk), "bas_dk": r.bas_dk, "sure_dk": r.bit_dk - r.bas_dk, "metre": r.yurume_m}
                           for r in d.itertuples()],
            "ayri_metre": float(d.yurume_m.sum()), "ayri_dk": float((d.bit_dk - d.bas_dk).sum()),
            "birlikte_hacim": float(d.hacim.sum()), "birlikte_en_erken_dk": int(d.dusme_dk.max()),
            "birlikte_ilk_bekler_dk": int(d.dusme_dk.max() - d.dusme_dk.min()), "birlikte_metre": birlikte, "birlikte_yurume_sn": birlikte / s.PLAN_HIZI_M_SN,
            "birlikte_ayirma_sn": len(d) * s.AYIRMA_SN}, ayrik


def _gun_ozeti(a: olcu.Ayrinti, vardiya_bas: int) -> dict:
    t, gun, k = a.tur, a.tur.tarih.iloc[0], a.kirilim
    magaza, online = t[t.magaza], t[~t.magaza]
    e = a.emir[a.emir.tip == "online"]
    dusme = e.dusme_dk - 1440 * (gun - e.tarih).dt.days
    bas = e.bas_dk - 1440 * (gun - e.tarih).dt.days
    gece, gunduz = dusme < vardiya_bas, dusme >= vardiya_bas

    def ucu(x, f):
        return float(f(x)) if len(x) else None

    return {"tur": k["tur"], "tur_online": k["tur_online"], "tur_magaza": k["tur_magaza"], "saat": k["toplayici_saat"],
            "saat_magaza": k["saat_magaza"], "saat_online": k["saat_online"], "metre": k["yurume_m"],
            "gec_magaza": k["kesimi_kacan_magaza"], "gec_online": k["kesimi_kacan_online"],
            "siparis_tur": k["emir_online"] / max(len(online), 1),
            "acilista_magaza": int((magaza.bas_dk == vardiya_bas).sum()), "acilista_online": int((online.bas_dk == vardiya_bas).sum()),
            "ilk_online_bas": ucu(online.bas_dk, min), "ilk_magaza_bas": ucu(magaza.bas_dk, min), "son_magaza_bit": ucu(magaza.bit_dk, max),
            "gece_son_bas": ucu(bas[gece], max), "gunduz_bekleme_medyan_dk": ucu((bas - dusme)[gunduz], np.median),
            "gunduz_bekleme_en_uzun_dk": ucu((bas - dusme)[gunduz], max)}


def sahne(k: Kosucu, kol: str | None) -> dict:
    """Sıradan bir pazartesi: Lumoda'nın planında ve manşet kolunda (yoksa K5)."""
    sayi = gun_sayilari(k, "manset", "gun_online")
    sayi = sayi[sayi.index.dayofweek == 0]
    gun, medyan = medyana_yakin(sayi)
    kol, ayarlar = kol or "K5", k.ayarlar()
    a = {ad: gun_olcumu(k, "manset", gun, ad, ayarlar[ad]) for ad in ("K0", kol)}
    _, g = parca.parca_girdisi(parca.Parca(gun, gun, tuple(gun_dizini(*k.pencereler["manset"])[[0, -1]])), k.oku)
    bas = gun_uclari(g.vardiya)[0][0]
    v = g.vardiya[(g.vardiya.haftanin_gunu == 0) & (g.vardiya.kisi > 0)].sort_values("bas_dk")
    e = g.emir[g.emir.is_gunu == gun]
    ornek, kume = _ornek(a["K0"])
    if ornek:
        t, st = a[kol].tur, a[kol].tur.attrs["satir"]
        x = st[st.emir_id.isin([r["emir"] for r in ornek["siparisler"]])].groupby("tur_no").emir_id.nunique()
        t = t.set_index("tur_no").loc[x.index]
        ornek["manset"] = [{"bas_dk": r.bas_dk, "sure_dk": r.bit_dk - r.bas_dk, "metre": r.yurume_m, "siparis": int(r.siparis),
                            "satir": int(r.satir), "ornekten": int(n)} for r, n in zip(t.itertuples(), x)]
        ornek["dagilim"] = {}  # kümenin bütün siparişleri: kaç ayrı turda, en çok kaçı bir arada
        for ad in OBEK_KOLLARI:
            st = (a[ad] if ad in a else gun_olcumu(k, "manset", gun, ad, ayarlar[ad])).tur.attrs["satir"]
            st = st[st.emir_id.isin(ornek["kume"])]
            x = st.groupby("tur_no").emir_id.nunique()
            ornek["dagilim"][ad] = {"siparis": int(x.sum()), "tur": len(x), "en_cok": int(x.max()),
                                    "an": int(st.serbest_dk.nunique()) if "serbest_dk" in st else None}  # ayrı serbest kalma anı
    return {"gun": f"{gun:%Y%m%d}", "pazartesi": len(sayi), "online": int(sayi[gun]), "medyan_online": medyan, "kol": kol,
            "vardiya_bas": bas, "kadro_ilk": int(v.kisi[v.bas_dk == bas].sum()),
            "kadro": v[["vardiya", "bas_dk", "bit_dk", "kisi"]].to_dict("records"),
            "magaza_emri": int((~e.online).sum()), "gece_bekleyen": int((e.online & (e.etkin_dk < bas)).sum()),
            "kollar": {ad: _gun_ozeti(x, bas) for ad, x in a.items()}, "ornek": ornek, "ornek_kume": kume}


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------


def demo_toplam(turlar: list[dict]) -> dict:
    """Demo dosyasındaki turların toplamı; raporun DEMO satırları bunlardır."""
    return {"tur": len(turlar), "siparis": sum(t["n"] for t in turlar), "metre": round(sum(t["m"] for t in turlar), 1),
            "dakika": round(sum(t["dk"] for t in turlar), 2)}


def _demo_turlari(a: olcu.Ayrinti, saat: int) -> tuple[list[dict], int]:
    """`saat` içinde serbest kalan online turlar (kuyruk sırasıyla) ve onlardaki geç sipariş sayısı."""
    gun, st = a.tur.tarih.iloc[0], a.tur.attrs["satir"]
    e = a.emir.set_index("emir_id")
    an = st.emir_id.map(e.dusme_dk - 1440 * (gun - e.tarih).dt.days)
    if "serbest_dk" in st:
        an = np.maximum(an, st.serbest_dk)
    serbest = an.groupby(st.tur_no).max()
    t = a.tur[~a.tur.magaza].set_index("tur_no")
    t = t[serbest[t.index].between(60 * saat, 60 * saat + 60, inclusive="left")]
    st = st[st.tur_no.isin(t.index)]
    goz = (st.koridor * len(RAF_DM) + st.raf).groupby(st.tur_no).agg(lambda x: x[x != x.shift()].tolist())
    turlar = [{"g": goz[r.Index], "m": round(r.yurume_m, 1), "dk": round(r.bit_dk - r.bas_dk, 2), "n": int(r.siparis), "b": round(r.bas_dk, 1)}
              for r in t.itertuples()]
    return turlar, int(e.kesimi_kacirdi[st.emir_id.unique()].sum())


def demo(k: Kosucu, kol: str | None) -> tuple[dict, dict]:
    """(demo.json, raporun özeti). Hafta içi sıradan bir günün, düşen online sipariş sayısı `DEMO_SAATLERI`'nin
    medyanına en yakın saati; Lumoda, K2 ve manşet kolu (manşet K2 ise ya da yoksa K5). Tur: `g` gözler
    (koridor × raf sayısı + raf, 0'dan, geziliş sırasıyla), `m` metre, `dk` süre, `n` sipariş, `b` başlangıç dakikası.
    `gec` o turlardaki geç sipariş; dönemin geç sayıları ve koşul koşucuda eklenir."""
    sayi = gun_sayilari(k, "manset", "gun_online")
    sayi = sayi[sayi.index.dayofweek < 5]
    gun, medyan = medyana_yakin(sayi)
    ayarlar = k.ayarlar()
    a = {ad: gun_olcumu(k, "manset", gun, ad, ayarlar[ad]) for ad in ("K0", "K2", "K5" if kol in (None, "K2") else kol)}
    e = a["K0"].emir
    e = e[(e.tip == "online") & (e.tarih == gun)]
    saatlik = pd.Series({h: int((e.dusme_dk // 60 == h).sum()) for h in DEMO_SAATLERI})
    saat, saat_medyan = medyana_yakin(saatlik)
    veri, ozet = {}, {}
    for ad, x in a.items():
        turlar, gec = _demo_turlari(x, saat)
        veri[ad], ozet[ad] = {"turlar": turlar, "gec": gec}, demo_toplam(turlar) | {"gec": gec}
    depo = {"koridor_x": (KORIDOR_DM / 10).tolist(), "raf_y": (RAF_DM / 10).tolist(), "sevk": [SEVK_DM / 10, -KOL_DM / 10], "boy": BOY_DM / 10}
    return ({"saat": int(saat), "depo": depo, "kollar": veri},
            {"gun": f"{gun:%Y%m%d}", "hafta_ici_gun": len(sayi), "online": int(sayi[gun]), "medyan_online": medyan, "saat": int(saat),
             "saatteki_siparis": int(saatlik[saat]), "saat_medyani": saat_medyan, "kollar": ozet})


# ---------------------------------------------------------------------------
# Geç siparişlerin günleri
# ---------------------------------------------------------------------------


def _gun_durumu(gun: pd.Timestamp, tur: pd.DataFrame, emir: pd.DataFrame, vardiya: pd.DataFrame) -> dict:
    """Bir günün turları ve emirleri (`tur_no`: ilk turu); dakikalar o günün 00:00'ına göre. "Gece" siparişi ilk vardiya
    açıldığında bekleyendir; "önce", gece siparişlerinin sonuncusu başlamadan başlamış demektir."""
    v = vardiya[(vardiya.haftanin_gunu == gun.dayofweek) & (vardiya.kisi > 0)]
    kayma = 1440 * (gun - emir.tarih).dt.days
    e = emir.assign(dusme=emir.dusme_dk - kayma, bas=emir.bas_dk - kayma)
    online, magaza = e[e.tip == ONLINE], tur[tur.magaza]
    gece, gunduz = online[online.dusme < v.bas_dk.min()], online[online.dusme >= v.bas_dk.min()]
    gece_tur = tur[tur.tur_no.isin(gece.tur_no)]
    son = gece.bas.max() if len(gece) else -np.inf

    def saat(t):
        return float((t.bit_dk - t.bas_dk).sum() / 60)

    bitis = v.bit_dk.max() if len(v) else 0  # vardiyasız günde bütün turlar mesai dışıdır (`olcu`)
    mesai = tur[tur.bas_dk >= bitis]
    return {
        # son vardiya bittikten sonra başlayan turlar; `son_dalga`: bunların, vardiyanın son dakikasında ya da sonra serbest kalanları
        "mesai_saat": saat(mesai),
        "mesai_son_dalga": saat(mesai[mesai.serbest_dk >= bitis - 1]) if "serbest_dk" in tur else None,
        "saat": saat(tur), "sikisiksiz": float(((tur.bit_dk - tur.bas_dk) * tur.carpan).sum() / 60),
        "tur": len(tur), "aktif": int(tur.aktif_toplayici.sum()), "online": len(online), "gec": int(online.kesimi_kacirdi.sum()),
        # online kesimine kadar vardiyadaki toplayıcı saati
        "kadro_saat": float((v.kisi * (v.bit_dk.clip(upper=ONLINE_KESIM_DK) - v.bas_dk).clip(lower=0)).sum() / 60),
        "magaza_saat": saat(magaza), "magaza_son_bit": float(magaza.bit_dk.max()) if len(magaza) else None,
        "gec_magaza": int(e.kesimi_kacirdi[e.tip != ONLINE].sum()),
        "gece": len(gece), "gece_saat": saat(gece_tur), "gece_gec": int(gece.kesimi_kacirdi.sum()),
        "gece_ilk": float(gece.bas.min()) if len(gece) else None, "gece_son": float(son) if len(gece) else None,
        "once_magaza_saat": saat(magaza[magaza.bas_dk < son]), "once_gunduz": int((gunduz.bas < son).sum()),
        # önceliği gece gruplarının hepsinden önde olan mağaza turlarının payı; öncelik vermeyen kolda yok
        "oncelik_payi": float((magaza.oncelik < gece_tur.oncelik.min()).mean()) if "oncelik" in tur and len(magaza) and len(gece) else None}


def gec_parcasi(p: parca.Parca, ayarlar: Mapping[str, Ayar], d: dict, grup_dosyasi: Path, oku: parca.Oku) -> dict:
    """Parçanın günleri için kol başına: yol -> gün gün geç online sipariş (`gec`) ve kesimden `GEC_DK_SINIRLARI`'nın
    sonuncusundan uzun süre önce düşmüş olanları (`uzun`); yol 0'da günlerin durumu."""
    veri, g = parca.parca_girdisi(p, oku)
    gruplar = parca.GrupDefteri(grup_dosyasi)
    sonuc = {}
    for ad, ayar in ayarlar.items():
        plan = parca.parca_plani(KOLLAR[ad], ayar, p, g, d, gruplar.gruplayan(ad))
        pv = parca.plan_verisi(veri, plan, p, s.AYIRMA_SN)
        ilk = plan.drop_duplicates("emir_id")
        ilk = ilk[["tarih", "tur_no"]].rename(columns={"tarih": "gun"}).set_axis(ilk.emir_id.astype(object), axis=0)
        x = {"gec": {}, "uzun": {}}
        for yol in s.YOLLAR:
            a = olcu.ayrintili(plan, pv, yol)
            e = a.emir.join(ilk, on="emir_id")
            gec = e[(e.tip == ONLINE) & e.kesimi_kacirdi]
            for alan, q in (("gec", gec), ("uzun", gec[gec.kesim_dk - gec.dusme_dk > s.GEC_DK_SINIRLARI[-1]])):
                x[alan][yol] = q.groupby("gun").size().reindex(p.gunler, fill_value=0).tolist()
            if yol == 0:
                tur = a.tur
                if ek := [c for c in ("serbest_dk", "oncelik") if c in plan]:
                    tur = tur.merge(plan.drop_duplicates(["tarih", "tur_no"])[["tarih", "tur_no", *ek]], on=["tarih", "tur_no"])
                x["durum"] = pd.DataFrame([_gun_durumu(gun, tur[tur.tarih == gun], e[e.gun == gun], g.vardiya) for gun in p.gunler],
                                          dtype=object).to_dict("list")
        sonuc[ad] = x
    return sonuc


def doluluk_parcasi(p: parca.Parca, ayarlar: Mapping[str, Ayar], d: dict, grup_dosyasi: Path, oku: parca.Oku) -> dict[str, list[int]]:
    """Parçada kol başına, online turların taşıdığı sipariş sayısına göre dağılımı (indeks sipariş). `dusme`: online
    siparişler, düşme ile kesim arasına göre (`GEC_DK_SINIRLARI` aralıkları). Ölçüm yok."""
    veri, g = parca.parca_girdisi(p, oku)
    gruplar, e = parca.GrupDefteri(grup_dosyasi), veri.tablolar["toplama_emri"]
    online = e.emir_id[e.tip == ONLINE]
    sonuc = {}
    for ad, ayar in ayarlar.items():
        plan = parca.parca_plani(KOLLAR[ad], ayar, p, g, d, gruplar.gruplayan(ad))[["tarih", "tur_no", "emir_id"]].drop_duplicates()
        n = plan[plan.emir_id.isin(online).to_numpy()].groupby(["tarih", "tur_no"]).size()
        sonuc[ad] = np.bincount(n, minlength=s.EN_COK_SIPARIS + 1).tolist()
    o = e[(e.tip == ONLINE) & e.emir_id.isin(plan.emir_id)]
    aralik = np.searchsorted(s.GEC_DK_SINIRLARI, (o.kesim_dk - o.dusme_dk).to_numpy())
    return sonuc | {"dusme": np.bincount(aralik, minlength=len(s.GEC_DK_SINIRLARI) + 1).tolist()}


def doluluk(k: Kosucu, kol: str | None) -> dict[str, list[int]]:
    """K2'nin, dalgayla gruplayan K3'ün ve manşet kolunun (yoksa K5) manşet penceresindeki online turları, sipariş sayısına
    göre; `dusme`: pencerenin online siparişleri, kesime kala düştükleri aralığa göre."""
    ayarlar = {ad: k.ayarlar()[ad] for ad in dict.fromkeys(("K2", "K3", kol or "K5"))}
    d = k.defter("manset")["parcalar"]
    sonuc = k._kos("doluluk", [(p.ad, d[p.ad]["online"], (doluluk_parcasi, p, ayarlar, {"parcalar": {p.ad: d[p.ad]}},
                                                          k.dizin / "gruplar" / k.grup_anahtari / "manset" / f"{p.ad}.npz", k.oku))
                               for p in k.parcalar["manset"]])
    return {ad: np.sum([r[ad] for r in sonuc.values()], axis=0).tolist() for ad in (*ayarlar, "dusme")}


def gecler(k: Kosucu, kol: str | None) -> dict:
    """Lumoda ve manşet kolu (yoksa K5), manşet penceresinin bütün günleri. Saklanan kırılımlar yarım aylık olduğundan
    günler yeniden ölçülür; planlar saklanan gruplardan gelir ve toplamlar saklananlara eşittir (raporun korunumu)."""
    ayarlar = {ad: k.ayarlar()[ad] for ad in ("K0", kol or "K5")}
    d, isler = k.defter("manset")["parcalar"], []
    for p in k.parcalar["manset"]:
        grup = k.dizin / "gruplar" / k.grup_anahtari / "manset" / f"{p.ad}.npz"
        isler.append((p.ad, d[p.ad]["online"], (gec_parcasi, p, ayarlar, {"parcalar": {p.ad: d[p.ad]}}, grup, k.oku)))
    sonuc = k._kos("gecler", isler)
    sirali = [sonuc[p.ad] for p in k.parcalar["manset"]]

    def ekle(ad, alan):
        return {a: [x for r in sirali for x in r[ad][alan][a]] for a in sirali[0][ad][alan]}

    return {"gun": [f"{x:%Y%m%d}" for p in k.parcalar["manset"] for x in p.gunler],
            "kollar": {ad: {alan: ekle(ad, alan) for alan in ("gec", "uzun", "durum")} for ad in ayarlar}}

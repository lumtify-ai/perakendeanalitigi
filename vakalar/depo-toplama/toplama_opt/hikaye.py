"""Hikâyenin sahnesi ve demo: manşet penceresinden seçilen iki sıradan gün, yayımlanan dünyada (yol 0).

Günler sonuçlara bakmadan seçilir: sahne online sipariş sayısı pencerenin pazartesi medyanına, demo hafta içi
medyanına en yakın gündür (eşitlikte erken olan). Bir günün ölçümü, o günün parçasının planından o günde
toplanan emirlerdir; turlar büyük koşudakilerle aynıdır. Yalnız sayı üretir, cümle kurmaz.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from . import olcu, parca
from . import sabitler as s
from .ayar import Ayar
from .girdi import gun_dizini
from .kollar import KOLLAR
from .yakinlik import gun_uclari
from .yurume import BOY_DM, KOL_DM, KORIDOR_DM, RAF_DM, SEVK_DM, en_kisa_m

if TYPE_CHECKING:
    from .kosucu import Kosucu

YAKIN_RAF = 3  # örnekteki siparişlerin gözleri aynı koridorda, en çok bu kadar raf arayla
DEMO_SAATLERI = range(7, 15)  # mağaza işinin düştüğü 06:00'dan sonra, kesimden önceki son saatten önce


def medyana_yakin(sayi: pd.Series) -> tuple[pd.Timestamp, float]:
    """Medyana en yakın değerin indeksi (eşitlikte ilki) ve medyan."""
    m = float(sayi.median())
    return (sayi - m).abs().idxmin(), m


def gun_sayilari(k: Kosucu, pencere: str, alan: str) -> pd.Series:
    d = k.defter(pencere)["parcalar"].values()
    return pd.Series([n for p in d for n in p[alan]], index=pd.to_datetime([g for p in d for g in p["gun"]]))


def gun_olcumu(k: Kosucu, pencere: str, gun: pd.Timestamp, kol: str, ayar: Ayar) -> olcu.Ayrinti:
    """Kolun o gün toplanan turları, yol 0'da. `satir` niteliği planın o günkü satırlarıdır (`raf`, `koridor`)."""
    p = next(p for p in k.parcalar[pencere] if p.bas <= gun <= p.bit)
    veri, g = parca.parca_girdisi(p, k.oku)
    grup = parca.GrupDefteri(k.dizin / "gruplar" / k.grup_anahtari / pencere / f"{p.ad}.npz")
    plan = parca.parca_plani(KOLLAR[kol], ayar, p, g, k.defter(pencere), grup.gruplayan(kol))
    plan = plan[plan.tarih == gun].reset_index(drop=True)
    a = olcu.ayrintili(plan, parca.plan_verisi(veri, plan, parca.Parca(gun, gun, p.pencere), s.AYIRMA_SN), 0)
    goz = g.lokasyon.iloc[olcu._yer(g.lokasyon.lokasyon_id, plan.lokasyon_id)]
    a.tur.attrs["satir"] = plan.assign(
        emir_id=plan.emir_id.astype(object), lokasyon_id=plan.lokasyon_id.astype(object), x=goz.x.to_numpy(), y=goz.y.to_numpy(),
        koridor=np.searchsorted(KORIDOR_DM, np.rint(goz.x.to_numpy() * 10)), raf=np.searchsorted(RAF_DM, np.rint(goz.y.to_numpy() * 10)))
    return a


# ---------------------------------------------------------------------------
# Sahne
# ---------------------------------------------------------------------------


def _ornek(k0: olcu.Ayrinti) -> tuple[dict | None, int]:
    """Lumoda'nın gününde, aynı saat içinde düşmüş, aynı koridorda en çok `YAKIN_RAF` raf arayla duran, ayrı
    turlarda toplanan tek satırlı siparişler: en kalabalık küme (eşitlikte erken saat, soldaki koridor, öndeki raf)
    ve en az üç siparişlik, birbiriyle kesişmeyen kümelerin sayısı."""
    t, st = k0.tur, k0.tur.attrs["satir"]
    tek = t[~t.magaza & (t.satir == 1)].merge(st[["tur_no", "emir_id", "urun_id", "lokasyon_id", "x", "y", "koridor", "raf"]], on="tur_no")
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
    d = max(kumeler, key=len).sort_values(["dusme_dk", "emir_id"]).head(s.EN_COK_SIPARIS)  # `max` ilk en büyüğü verir
    birlikte = float(en_kisa_m(np.zeros(len(d), int), d.x.to_numpy(), d.y.to_numpy(), 1)[0])
    return {"saat": int(d.saat.iloc[0]), "koridor": int(d.koridor.iloc[0]) + 1,
            "siparisler": [{"emir": r.emir_id, "urun": r.urun_id, "goz": r.lokasyon_id, "raf": int(r.raf) + 1, "adet": int(r.adet),
                            "dusme_dk": int(r.dusme_dk), "bas_dk": r.bas_dk, "sure_dk": r.bit_dk - r.bas_dk, "metre": r.yurume_m}
                           for r in d.itertuples()],
            "ayri_metre": float(d.yurume_m.sum()), "ayri_dk": float((d.bit_dk - d.bas_dk).sum()),
            "birlikte_metre": birlikte, "birlikte_yurume_sn": birlikte / s.PLAN_HIZI_M_SN,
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
    (koridor × raf sayısı + raf, 0'dan, geziliş sırasıyla), `m` metre, `dk` süre, `n` sipariş, `b` başlangıç dakikası."""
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
        veri[ad], ozet[ad] = {"turlar": turlar}, demo_toplam(turlar) | {"gec": gec}
    depo = {"koridor_x": (KORIDOR_DM / 10).tolist(), "raf_y": (RAF_DM / 10).tolist(), "sevk": [SEVK_DM / 10, -KOL_DM / 10], "boy": BOY_DM / 10}
    return ({"saat": int(saat), "depo": depo, "kollar": veri},
            {"gun": f"{gun:%Y%m%d}", "hafta_ici_gun": len(sayi), "online": int(sayi[gun]), "medyan_online": medyan, "saat": int(saat),
             "saatteki_siparis": int(saatlik[saat]), "saat_medyani": saat_medyan, "kollar": ozet})

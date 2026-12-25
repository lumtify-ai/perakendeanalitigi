"""Raporun ölçü dışındaki olguları: iadelerin keşfi, koli ve tur başına sayılar, hikâyenin sahnesi. Hiçbiri kol, K ya da
manşet seçmez.

- `kesif`: penceredeki iadeler, geldiği gün toplama gözü olanları (yayımlanan tablolardan ayrıca sayılır) ve yerleşimdeki
  dolu koridorlar.
- `ozet`: bir kolun kolileri (adet, göz, koridor, doluluk, kilo) ve gidişleri (koli, adet, göz, koridor, metre, dakika);
  rezervli kolda yürüyüşün masa–rezerv ve rezerv–raf parçaları; birden çok bölgeye düşen koridorlar.
- `sahne`: **kural** sonuçlara bakmadan yazıldı: doluluğu bütün Lumoda kolilerinin medyanının üstünde olan kolilerden, rafa
  dağıtım yürüyüşü bütün kolilerin medyanına en yakın olanı (eşitlikte ilki). Yanında kolinin kapandığı kargo partisinin
  İ2, İ3, İ4 ve İ2_buyuk'teki turları; `yer` sahnenin gününün, kolisinin ve partisinin dönemdeki yeridir.
- `demo`: sitedeki demonun örnek partisi. **Kural** düzenlerin sonucu karşılaştırılmadan yazıldı: demonun altı düzeninde de (İ2, İ3, İ4; Orta,
  Büyük koli) ilk arabası tam dolu olan partilerden, İ2'nin (Orta) ilk araba turu bu partilerin medyanına en yakın olanı
  (eşitlikte ilki). Yanında altı düzenin ilk araba turu, koli koli yürüyüşüyle.

Kolların planı ve turu yeniden kurulur, ölçünün (`olcu.olc`) kurduğunun aynısıdır; rapor kilometreleri ona karşı sınar.
Yalnız sayı üretir, cümle kurmaz. `ozet_isi` ve `sahne_isi` işçi süreçte koşar (`kosucu.blok_olc`).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import DEPO_KORIDOR_BOYU_M, KOLI_KULLANILABILIR_PAY, YURUME_HIZI
from toplama_opt.parca import yaz_json

from . import girdi, kollar, olcu
from .isler import _girdi
from .kollar import KOLLAR, Kol, TurKaydi
from .yuruyus import MASA, Mesafe, Tur, _uzunluk, tur

OZET_KOLLARI = ("I0", "I1", "I2", "I3", "I4", "I1_buyuk", "I2_buyuk", "I4_buyuk", "yogunluk")
SAHNE_KOLLARI = ("I2", "I3", "I4", "I2_buyuk")
DEMO_KOLLARI = ("I2", "I3", "I4", "I2_buyuk", "I3_buyuk", "I4_buyuk")
Gidis = tuple[TurKaydi, Tur]


# ---------------------------------------------------------------------------
# Plan ve turlar
# ---------------------------------------------------------------------------


def kur(kol: Kol, veri, g: girdi.Girdi, K: int, gunler: pd.DatetimeIndex) -> tuple[pd.DataFrame, list[Gidis]]:
    """Kolun `gunler`'deki plan satırları (iadenin gözü, koridoru, hacmi, kilosu ve geldiği partiyle) ve gidişleri."""
    g = olcu._dilim(kol, veri, g, gunler)
    p = kollar.plan(kol, g, K)
    p = p[p.tarih.isin(gunler)].reset_index(drop=True)
    i = pd.Index(g.iade.iade_id).get_indexer(p.iade_id)
    d = g.iade.iloc[i].reset_index(drop=True)
    p = p.assign(urun_id=d.urun_id, goz=d.goz, koridor=d.koridor, gelis=d.parti, dm3=p.adet * d.hacim, kilo=p.adet * d.kg)
    tt = kollar.turlar(kol, p, g)
    return p, [(t, tur([(k.hedef, k.gozler) for k in t.koliler], rezerv=kol.rezerv, acik=kol.acik)) for t in tt]


def koliler(kol: Kol, p: pd.DataFrame, g: girdi.Girdi) -> pd.DataFrame:
    """Koli başına içerik; indeks (tarih, koli_no)."""
    x = p.groupby(["tarih", "koli_no"])
    k = x.agg(adet=("adet", "sum"), satir=("iade_id", "size"), urun=("urun_id", "nunique"), goz=("goz", "nunique"),
              koridor=("koridor", "nunique"), dm3=("dm3", "sum"), kg=("kilo", "sum"), parti=("parti", "first"))
    return k.assign(doluluk=k.dm3 / (float(g.koli_tipi.set_index("koli_tipi").hacim_dm3[kol.koli]) * KOLI_KULLANILABILIR_PAY))


def masa_rezerv_m(y: Tur) -> float:
    """Rezervli turun ilk yürüyüşü: masadan rezerv gözlerine ve geri."""
    return _uzunluk(y.yol[:y.yol.index(MASA, 1) + 1])


def _tur_tablosu(kol: Kol, gidisler: Sequence[Gidis], koridor: dict[str, int]) -> pd.DataFrame:
    """Gidiş başına; `goz` ürün bırakılan ayrı göz, `durak` ölçünün saydığı duraktır (koli koli boşaltırken aynı göz yeniden)."""
    satir = []
    for t, y in gidisler:
        goz = {z.lokasyon_id for k in t.koliler for z in k.gozler}
        satir.append((len(t.koliler), sum(k.adet for k in t.koliler), len(goz), y.durak, len({koridor[z] for z in goz}), y.m,
                      masa_rezerv_m(y) if kol.rezerv else 0.0))
    d = pd.DataFrame(satir, columns=["koli", "adet", "goz", "durak", "koridor", "m", "rezerv_m"])
    return d.assign(dk=d.m / YURUME_HIZI / 60)


def _dagilim(d: pd.DataFrame, alanlar: Sequence[str]) -> dict[str, dict[str, float]]:
    return {a: {"ortalama": float(d[a].mean()), "medyan": float(d[a].median()), "p95": float(d[a].quantile(0.95))} for a in alanlar}


# ---------------------------------------------------------------------------
# Kolun özeti, keşif
# ---------------------------------------------------------------------------


def ozet(kol: Kol, veri, g: girdi.Girdi, K: int, gunler: pd.DatetimeIndex) -> dict:
    p, gidisler = kur(kol, veri, g, K, gunler)
    k, t = koliler(kol, p, g), _tur_tablosu(kol, gidisler, g.lokasyon.set_index("lokasyon_id").koridor.to_dict())
    bolge = p.groupby(["tarih", "koridor"]).bolge.nunique()  # o gün iadesi olan koridorun iadeleri kaç bölgeye düşüyor
    return {"koli_sayisi": len(k), "tur_sayisi": len(t), "adet": int(k.adet.sum()), "km": float(t.m.sum() / 1000),
            "masa_rezerv_km": float(t.rezerv_m.sum() / 1000),
            "koli": _dagilim(k, ["adet", "urun", "goz", "koridor", "doluluk", "kg"]),
            "tur": _dagilim(t, ["koli", "adet", "goz", "durak", "koridor", "m", "rezerv_m", "dk"]),
            "tek_koridorlu_koli": int((k.koridor == 1).sum()),
            "koridor_gun": len(bolge), "bolunen_koridor_gun": int((bolge > 1).sum())}


def _dolu_koridor(g: girdi.Girdi, gunler: pd.DatetimeIndex) -> dict[str, int]:
    """Dolu toplama koridoru sayısı -> gün. Yerleşim yalnız geçerlilik sınırlarında değişir."""
    y = g.yerlesim
    sinir = pd.DatetimeIndex(np.unique(np.concatenate([y.gecerli_bas.to_numpy(), (y.gecerli_bit + pd.Timedelta(1, "D")).to_numpy()])))
    parca = np.searchsorted(sinir, gunler, side="right")
    n = {i: len(g.dolu_koridor(gunler[parca == i][0])) for i in np.unique(parca)}
    x = pd.Series([n[i] for i in parca]).value_counts().sort_index()
    return {str(k): int(v) for k, v in x.items()}


def _gozlu(veri, gunler: pd.DatetimeIndex) -> dict[str, int]:
    """Gelen iade satırları ve bunlardan, ürününün o gün yerleşimde toplama bölgesinde gözü olanlar. `girdi.hazirla` gözsüz iadede
    durur; bu sayım ona dayanmaz, yayımlanan tabloları kendisi birleştirir."""
    t = veri.tablolar
    d = t["iade_gelis"]
    d = d.loc[d.tarih.isin(gunler), ["iade_id", "tarih", "urun_id", "adet"]]
    lok = t["depo_lokasyon"]
    y = t["yerlesim"]
    y = y.loc[y.lokasyon_id.isin(lok.lokasyon_id[lok.bolge == "toplama"]), ["urun_id", "gecerli_bas", "gecerli_bit"]]
    x = d.merge(y, on="urun_id")
    var = d.iade_id.isin(x.iade_id[(x.gecerli_bas <= x.tarih) & (x.tarih <= x.gecerli_bit)])
    return {"gelen_satir": len(d), "satir": int(var.sum()), "adet": int(d.adet[var].sum())}


def kesif(veri, g: girdi.Girdi, gunler: pd.DatetimeIndex, y2: pd.DataFrame | None = None) -> dict:
    d = g.iade[g.iade.tarih.isin(gunler)]
    kaynak = veri.tablolar["iade_gelis"].set_index("iade_id").kaynak.loc[d.iade_id].to_numpy()
    parti = d.groupby(["tarih", "parti"]).adet.sum()
    gun = d.groupby("tarih").adet.sum()
    return {"satir": len(d), "adet": int(d.adet.sum()), "gozlu": _gozlu(veri, gunler), "gun": len(gunler), "iadeli_gun": len(gun), "parti": len(parti),
            "urun": int(d.urun_id.nunique()), "tek_adet_satir": int((d.adet == 1).sum()), "online_adet": int(d.adet[kaynak == "online"].sum()),
            "gun_adet": {"ortalama": float(gun.mean()), "medyan": float(gun.median()), "en_cok": int(gun.max())},
            "parti_adet": {"medyan": float(parti.median()), "en_cok": int(parti.max())},
            "saat_adet": {str(p): int(n) for p, n in d.groupby("parti").adet.sum().items()},
            "dolu_koridor": _dolu_koridor(g, gunler), "toplama_koridoru": int(g.lokasyon.koridor[g.lokasyon.bolge == "toplama"].nunique()),
            "dolu_koridor_y2": None if y2 is None else _dolu_koridor(dataclasses.replace(g, yerlesim=y2), gunler)}


# ---------------------------------------------------------------------------
# Sahne
# ---------------------------------------------------------------------------


def _yeri(hepsi: pd.Series, deger: float, donem: float | None = None) -> dict[str, float]:
    """Değer, dönemdeki karşılığı (verilmezse medyan) ve dönemde ona eşit ya da ondan küçük olanların payı."""
    return {"deger": float(deger), "donem": float(hepsi.median() if donem is None else donem), "pay": float((hepsi <= deger + 1e-6).mean())}


def _tur_kaydi(gidisler: Sequence[Gidis]) -> dict:
    """Partinin turları ve toplamı. `aranan`: birden çok koli açıkken alınan adet."""
    turlar = [{"koli": len(t.koliler), "adet": sum(k.adet for k in t.koliler), "goz": len({z for k in t.koliler for z in k.gozler}),
               "durak": y.durak, "m": y.m, "dk": y.m / YURUME_HIZI / 60} for t, y in gidisler]
    return {"turlar": turlar, "tur": len(turlar), **{a: sum(x[a] for x in turlar) for a in ("koli", "adet", "durak", "m", "dk")}}


def sahne(veri, g: girdi.Girdi, gunler: pd.DatetimeIndex, K: int, adlar: pd.DataFrame) -> dict:
    """Modül belgesindeki kural. `adlar`: ürünün adı ve kategorisi, `urun_id` indeksli."""
    kol = KOLLAR["I0"]
    p, gidisler = kur(kol, veri, g, K, gunler)
    k = koliler(kol, p, g)
    yol = pd.DataFrame([(t.gun, t.koliler[0].no, t.koliler[0].hedef.lokasyon_id, masa_rezerv_m(y), y.m) for t, y in gidisler],
                       columns=["tarih", "koli_no", "rezerv", "rezerv_m", "m"]).set_index(["tarih", "koli_no"])
    k = k.join(yol).sort_index()
    k["dagitim_m"] = (k.m - k.rezerv_m).round(6)
    medyan = {"doluluk": float(k.doluluk.median()), "dagitim_m": float(k.dagitim_m.median())}
    aday = k[k.doluluk > medyan["doluluk"]]
    gun, no = (aday.dagitim_m - medyan["dagitim_m"]).abs().round(6).idxmin()  # eşitlikte ilk (tarih, koli_no)
    r, ic = k.loc[(gun, no)], p[(p.tarih == gun) & (p.koli_no == no)]
    y = next(y for t, y in gidisler if (t.gun, t.koliler[0].no) == (gun, no))
    koridor = g.lokasyon.set_index("lokasyon_id").koridor
    sira = [int(koridor[z.lokasyon_id]) for z in y.yol[y.yol.index(MASA, 1) + 2:-1]]  # rezervden sonra uğranan gözlerin koridorları
    kategori = ic.adet.groupby(ic.urun_id.map(adlar.alt_kategori).to_numpy()).sum().sort_values(ascending=False, kind="stable")

    # partili kolların planı partinin kendi iadelerinden kurulur: grupları partiyi aşmaz
    gp = dataclasses.replace(g, iade=g.iade[(g.iade.tarih == gun) & (g.iade.parti == r.parti)].reset_index(drop=True))
    m = Mesafe(g.lokasyon)
    kollarda = {}
    for ad in SAHNE_KOLLARI:
        x = KOLLAR[ad]
        tt = kollar.turlar(x, kollar.plan(x, gp, K), gp)
        kollarda[ad] = _tur_kaydi([(t, tur([(q.hedef, q.gozler) for q in t.koliler], rezerv=x.rezerv, acik=x.acik)) for t in tt])
    gunun = k.loc[gun]
    kapanan = gunun[gunun.parti == r.parti]
    d = g.iade[g.iade.tarih.isin(gunler)]
    gun_m = k.groupby("tarih").m.mean()
    yer = {"gun_adet": _yeri(d.groupby("tarih").adet.sum(), gunun.adet.sum()), "gun_koli_m": _yeri(gun_m, gun_m[gun], k.m.mean()),
           "masa_rezerv_m": _yeri(k.rezerv_m, r.rezerv_m), "koli_m": _yeri(k.m, r.m),
           "parti_adet": _yeri(d.groupby(["tarih", "parti"]).adet.sum(), gp.iade.adet.sum())}
    return {
        "tarih": f"{gun:%Y-%m-%d}", "koli_no": int(no), "parti": int(r.parti), "medyan": medyan, "aday": len(aday), "koli": len(k),
        "adet": int(r.adet), "satir": int(r.satir), "urun": int(r.urun), "goz": int(r.goz), "koridor": int(r.koridor), "doluluk": float(r.doluluk),
        "kg": float(r.kg), "rezerv": r.rezerv, "masa_rezerv_m": float(r.rezerv_m), "dagitim_m": float(r.dagitim_m), "m": float(r.m),
        "dk": float(r.m / YURUME_HIZI / 60), "masa_en_uzak_m": max(m.m(MASA.lokasyon_id, z) for z in ic.goz.unique()),
        "koridor_sirasi": [a for i, a in enumerate(sira) if i == 0 or a != sira[i - 1]],
        "kategori": {str(a): int(n) for a, n in kategori.items()},
        "partiler": {str(a): int(n) for a, n in ic.groupby("gelis").adet.sum().items()},
        "gun": {"adet": int(gunun.adet.sum()), "koli": len(gunun), "m": float(gunun.m.sum())},
        "parti_i0": {"koli": len(kapanan), "adet": int(kapanan.adet.sum()), "m": float(kapanan.m.sum())},
        "parti_adet": int(gp.iade.adet.sum()), "parti_satir": len(gp.iade), "kollar": kollarda, "yer": yer,
    }


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------


def _yer(z) -> list[float]:
    return [round(z.x, 6), round(z.y, 6)]


def _ilk_araba(kol: Kol, t: TurKaydi, y: Tur) -> dict:
    """İlk araba: sayıları ve `yuruyus`. O, arabanın birlikte boşaltılan kolileri başına uğranan gözlerin yeridir, sırasıyla:
    açık arabada tek liste, öbürlerinde koli başına bir."""
    gozler = [set(k.gozler) for k in t.koliler]
    boylar = [len(set().union(*gozler))] if kol.acik else [len(x) for x in gozler]
    sinir = np.cumsum([1, *boylar])  # `y.yol` masayla başlar ve biter
    if sinir[-1] != len(y.yol) - 1:
        raise AssertionError(f"{kol.ad}: turun {len(y.yol) - 2} durağı kolilerin {sum(boylar)} gözüne bölünmüyor")
    return {"koli": len(t.koliler), "adet": sum(k.adet for k in t.koliler), "goz": len(set().union(*gozler)), "durak": y.durak, "m": y.m,
            "dk": y.m / YURUME_HIZI / 60, "yuruyus": [[_yer(z) for z in y.yol[a:b]] for a, b in zip(sinir, sinir[1:])]}


def demo(g: girdi.Girdi, gunler: pd.DatetimeIndex, K: int) -> dict:
    """Modül belgesindeki kural. Bütün kollar partilidir: planları yalnız partinin kendi iadelerinden kurulur."""
    g = dataclasses.replace(g, iade=g.iade[g.iade.tarih.isin(gunler)].reset_index(drop=True))
    dolu, taban = [], None
    for ad in DEMO_KOLLARI:
        kol = KOLLAR[ad]
        if kol.acik:  # kolileri koli koli boşaltılan arabanınkilerdir
            continue
        p = kollar.plan(kol, g, K)
        n = p.groupby(["tarih", "parti"]).koli_no.nunique()
        dolu.append(set(n.index[n >= kollar.araba_kapasitesi(kol.koli, g)]))
        if ad == "I2":
            taban = p, len(n)
    adaylar = set.intersection(*dolu)
    if not adaylar:
        raise ValueError("demo: ilk arabası altı düzende de dolu olan parti yok")
    m = {}
    for t in kollar.turlar(KOLLAR["I2"], taban[0], g):
        if (t.gun, t.parti) in adaylar and (t.gun, t.parti) not in m:  # turlar gün ve parti sırasındadır: ilki ilk arabadır
            m[t.gun, t.parti] = tur([(k.hedef, k.gozler) for k in t.koliler], rezerv=False, acik=False).m
    m = pd.Series(m).sort_index()
    medyan = float(m.median())
    gun, parti = (m - medyan).abs().round(6).idxmin()  # eşitlikte ilk (gün, parti)

    gp = dataclasses.replace(g, iade=g.iade[(g.iade.tarih == gun) & (g.iade.parti == parti)].reset_index(drop=True))
    kollarda = {}
    for ad in DEMO_KOLLARI:
        x = KOLLAR[ad]
        gidisler = [(t, tur([(q.hedef, q.gozler) for q in t.koliler], rezerv=False, acik=x.acik)) for t in kollar.turlar(x, kollar.plan(x, gp, K), gp)]
        hepsi = _tur_kaydi(gidisler)
        kollarda[ad] = {"ilk": _ilk_araba(x, *gidisler[0]), "parti": {a: hepsi[a] for a in ("tur", "koli", "adet", "m", "dk")}}
    lok = g.lokasyon[g.lokasyon.bolge == "toplama"]
    return {"tarih": f"{gun:%Y-%m-%d}", "parti": int(parti), "satir": len(gp.iade), "adet": int(gp.iade.adet.sum()), "parti_sayisi": taban[1], "aday": len(m), "medyan_m": medyan,
            "kollar": kollarda, "depo": {"koridor_x": sorted(set(lok.x.tolist())), "raf_y": sorted(set(lok.y.round(6).tolist())), "boy": float(DEPO_KORIDOR_BOYU_M),
                                         "masa": _yer(MASA), "rezerv_x": float(g.lokasyon.x[g.lokasyon.bolge == "rezerv"].min())}}


# ---------------------------------------------------------------------------
# İşler (işçi süreçte)
# ---------------------------------------------------------------------------


def ozet_isi(oku, pencere, kol: str, K: int, hedef: Path) -> None:
    veri, g, gunler = _girdi(oku, pencere, None)
    yaz_json(ozet(KOLLAR[kol], veri, g, K, gunler), hedef)


def sahne_isi(oku, pencere, K: int, y2: Path, adlar, hedef: Path) -> None:
    veri, g, gunler = _girdi(oku, pencere, None)
    yaz_json({"kesif": kesif(veri, g, gunler, pd.read_parquet(y2)), "sahne": sahne(veri, g, gunler, K, adlar()), "demo": demo(g, gunler, K)}, hedef)

"""Saklanan ölçümlerden `kosu.json`'un tabloları: yolların özeti, kolların karşılaştırması, başabaşlar, duyarlılık, demo.

Ölçmez, yalnız toplar. Bir kolun **neti** yıllık maliyeti eksi brüt kârının bugünkü günlerle koşulana (A0) göre farkıdır.
Karşılaştırmalar yol yol eşlenir: maliyette yol trafik ve boşaltma, satışta talep tohumudur, ikisi birbirinden bağımsızdır.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

from . import satis, secim
from .kollar import ADAYLAR, taban
from .olcu import Olcum

Pencere = tuple[str, str]
Olcumler = Mapping[int, Olcum]  # yol -> ölçüm
Satislar = Mapping[int, Mapping]  # yol -> satış kaydı
BUGUN = "A0"
# Demonun ağları; her biri iki kural, tesislilerde iki atama
DEMO = {"Gebze": ("A2", "A0"), **{ad: (f"A{i}", f"A{i}x") for i, ad in ((3, "İzmir"), (4, "Ankara aktarma"), (5, "Ankara depo"), (6, "Adana"))}}


def yillar(pencere: Pencere) -> list[Pencere]:
    """Pencerenin 52 haftalık dilimleri. MANSET iki dilimdir; ikincisi 30 Aralık'ta başlar."""
    bas, son = map(pd.Timestamp, pencere)
    dilim = pd.date_range(bas, son, freq="364D")
    return [(f"{b:%Y-%m-%d}", f"{min(b + pd.Timedelta(363, 'D'), son):%Y-%m-%d}") for b in dilim]


def dagilim(x: Mapping[int, float]) -> dict:
    """Yolların medyanı, en azı, en çoğu ve kaçının artı, kaçının eksi olduğu."""
    d = np.array(list(x.values()), dtype=float)
    return {"yollar": dict(x), "medyan": float(np.median(d)), "en_az": float(d.min()), "en_cok": float(d.max()),
            "arti": int((d > 0).sum()), "eksi": int((d < 0).sum())}


# ---------------------------------------------------------------------------
# Kol başına
# ---------------------------------------------------------------------------


def maliyet_tablosu(o: Olcumler, pencere: Pencere) -> dict:
    """Yolların özetleri ve medyanı; tesis ve hafta tabloları yol 0'dan; yıllık dilimlerin maliyeti yol yol."""
    ozet = {y: x.ozet for y, x in o.items()}
    sayisal = [k for k, v in o[0].ozet.items() if isinstance(v, (int, float))]
    return {"ozet": ozet, "medyan": {k: float(np.median([z[k] for z in ozet.values()])) for k in sayisal},
            "tesis": o[0].tesis.to_dict("records"), "haftalik": o[0].haftalik.to_dict("list"),
            "yillar": [{y: _dilim_tl(x, d) for y, x in o.items()} for d in yillar(pencere)]}


def _dilim_tl(o: Olcum, dilim: Pencere) -> float:
    """52 haftalık dilimin yıla çevrilmiş maliyeti, sabit gider ve açılış payıyla."""
    h = o.haftalik[o.haftalik.hafta.between(*dilim)]
    gun = (pd.Timestamp(dilim[1]) - pd.Timestamp(dilim[0])).days + 1
    degisken = h[["son_ayak_tl", "ana_hat_tl", "el_degistirme_tl"]].to_numpy().sum()
    return float(degisken * 365 / gun + o.ozet["yillik_sabit_tl"] + o.ozet["yillik_acilis_tl"])


def satis_tablosu(kol: Satislar, bugun: Satislar, pencere: Pencere) -> dict:
    """Kolun günleriyle koşulan simülasyonun bugünkünden farkı, yıllık. `sevk_orani`: depodan mağazalara çıkan adetlerin oranı."""
    y = {p: satis.yillik(k, pencere) for p, k in kol.items()}
    b = {p: satis.yillik(bugun[p], pencere) for p in kol}
    dilimler = yillar(pencere)
    return {"imza": kol[0]["imza"], "yillik": y, "brut_kar": {p: satis.brut_kar(k, pencere) for p, k in kol.items()},
            "brut_kar_farki": dagilim({p: satis.brut_kar(k, pencere) - satis.brut_kar(bugun[p], pencere) for p, k in kol.items()}),
            **{f"{ad}_farki": dagilim({p: y[p][ad] - b[p][ad] for p in kol}) for ad in ("tutar", "adet", "kayip_adet")},
            "sevk_orani": {p: y[p]["sevk_adet"] / b[p]["sevk_adet"] for p in kol},
            "yil_brut_kar_farki": [dagilim({p: satis.brut_kar(k, d) - satis.brut_kar(bugun[p], d) for p, k in kol.items()})
                                   for d in dilimler] if len(dilimler) > 1 else []}


def magaza_brut_kar(kol: Mapping, bugun: Mapping, ilk_yil: int) -> dict[str, float]:
    """Mağaza -> yıllık brüt kâr farkı, `ilk_yil`'dan sonraki takvim yıllarının gün ağırlıklı ortalaması (yol 0)."""
    m = pd.DataFrame(kol["magaza"]).merge(pd.DataFrame(bugun["magaza"]), on=["magaza_id", "yil", "gun"], suffixes=("", "_b"))
    m = m[m.yil >= ilk_yil].assign(fark=lambda x: (x.brut_kar - x.brut_kar_b) * x.gun)
    g = m.groupby("magaza_id")[["fark", "gun"]].sum()
    return (g.fark / g.gun).to_dict()


# ---------------------------------------------------------------------------
# Karşılaştırma
# ---------------------------------------------------------------------------


def netler(o: Olcumler, satis_: Mapping) -> dict:
    """Bütün yollarda yıllık maliyet (gerekiyorsa sevk edilen adetle ölçekli; satışı koşulmayan yolda koşulanların medyan
    oranıyla), satışı koşulan yollarda net."""
    oran = satis_["sevk_orani"]
    orta = float(np.median(list(oran.values())))
    tl, olcekli = secim.olcekli_maliyet([x.ozet for x in o.values()], [oran.get(y, orta) for y in o])
    tl = dict(zip(o, tl))
    return {"maliyet": tl, "olcekli": olcekli, "net": {y: tl[y] - f for y, f in satis_["brut_kar_farki"]["yollar"].items()}}


def karsilastir(ad: str, karsi: str, olcum: Mapping[str, Olcumler], net: Mapping[str, dict], satislar: Mapping[str, dict]) -> dict:
    """`ad` eksi `karsi`. Artı maliyet farkı `ad`'ın pahalı olduğudur. Maliyet bütün yollarda, brüt kâr ve net ikisinin de satışı
    koşulan yollarda; net farkı = maliyet farkı − brüt kâr farkı."""
    a, b = net[ad], net[karsi]
    yol = [y for y in a["net"] if y in b["net"]]
    maliyet = dagilim({y: tl - b["maliyet"][y] for y, tl in a["maliyet"].items()})
    kar = dagilim({y: satislar[ad]["brut_kar_farki"]["yollar"][y] - satislar[karsi]["brut_kar_farki"]["yollar"][y] for y in yol})
    net_farki = dagilim({y: a["net"][y] - b["net"][y] for y in yol})
    a2 = float(np.median([x.ozet["yillik_tl"] for x in olcum["A2"].values()]))
    esit, nedenler = secim.berabere([a["net"][y] for y in yol], [b["net"][y] for y in yol], a2)
    gun = olcum[karsi][0].ozet["repl_gun"] - olcum[ad][0].ozet["repl_gun"]
    z = olcum[ad][0].ozet
    gider = z["yillik_sabit_tl"] + z["yillik_acilis_tl"]
    return {"karsi": karsi, "maliyet_farki": maliyet, "brut_kar_farki": kar, "net_farki": net_farki, "berabere": esit,
            "nedenler": nedenler, "kazanilan_gun": gun,
            "gun_fiyati": secim.gun_fiyati(maliyet["medyan"], kar["medyan"], gun),
            "tesis_gideri": gider, "tesis_en_cok": secim.tesis_en_cok(gider, net_farki["medyan"]) if gider else None}


def karsi(ad: str) -> str:
    """A1 ve A2 bugünkü ağla, ötekiler aynı kurallı yalnız Gebze'yle karşılaştırılır."""
    return BUGUN if ad in ("A1", "A2") else taban(ad)


def ciftler(adaylar: Sequence[str], net: Mapping[str, dict], a2: float) -> dict[str, dict]:
    """Bütün aday çiftleri: net farkının medyanı ve berabere mi."""
    sonuc = {}
    for i, a in enumerate(adaylar):
        for b in adaylar[i + 1:]:
            x, y = (list(net[ad]["net"].values()) for ad in (a, b))
            esit, nedenler = secim.berabere(x, y, a2)
            sonuc[f"{a}|{b}"] = {"net_farki": float(np.median(np.subtract(x, y))), "berabere": esit, "nedenler": nedenler}
    return sonuc


def parsiyel_kazanci(olcum: Mapping[str, Olcumler], geciken: Mapping, ayrinti: Mapping) -> dict:
    """A2'nin A0'a göre kazancı; habersiz gecikmenin götürdüğü; ikisinin başabaşları (yol 0'ın kamyon gideri ve malıyla)."""
    kazanc = dagilim({y: x.ozet["yillik_tl"] - olcum["A2"][y].ozet["yillik_tl"] for y, x in olcum["A0"].items()})
    gec = geciken["brut_kar_farki"]
    net = dagilim({y: kazanc["yollar"][y] + f for y, f in gec["yollar"].items()})
    once, sonra = (olcum[ad][0].ozet for ad in ("A0", "A2"))
    yil = 365 / once["gun_sayisi"]
    girdi = (ayrinti["yeni_parsiyel"]["yeni"]["a2_tl"], once["donem_kamyon_tl"] * yil, sonra["donem_kamyon_tl"] * yil)
    a, b = (ayrinti["kamyon"][ad] for ad in ("A0", "A2"))
    return {"kazanc": kazanc, "geciken_brut_kar": gec, "gecikince_kazanc": net, "yeni_parsiyel_tl": girdi[0],
            "kamyon_once_tl": girdi[1], "kamyon_sonra_tl": girdi[2],
            "basabas": secim.basabas(kazanc["yollar"][0], *girdi), "gecikince_basabas": secim.basabas(net["yollar"][0], *girdi),
            "bosalan": {k: a[k] - b[k] for k in ("sefer_hafta", "arac_gun_hafta", "kiralik_sefer_hafta")}}


# ---------------------------------------------------------------------------
# Duyarlılık ve demo
# ---------------------------------------------------------------------------


def duyarlilik_satiri(o: Olcum) -> dict:
    z = o.ozet
    yil = 365 / z["gun_sayisi"]
    return {"yillik_tl": z["yillik_tl"], "kamyon_tl": z["donem_kamyon_tl"] * yil, "parsiyel_tl": z["donem_parsiyel_tl"] * yil,
            "kapasite_ihlali_hafta": z["kapasite_ihlali_hafta"], "hafta": z["gun_sayisi"] // 7,
            "tesis": o.tesis[["tesis_id", "palet", "hafta_palet_max", "kapasite_palet_hafta", "kapasite_ihlali_hafta"]].to_dict("records")}


def demo_kollari() -> list[tuple[str, str, str | None, str]]:
    """(ağ, kural, atama, kol)"""
    return [(ag, kural, a, f"{ad}_{a}" if a else ad) for ag, adlar in DEMO.items()
            for kural, ad in zip(("yuk", "lumoda"), adlar) for a in ((None,) if ag == "Gebze" else ("hiz", "maliyet"))]


def demo(olcum: Mapping[str, Olcumler], net: Mapping[str, dict], satislar: Mapping[str, dict]) -> list[dict]:
    """Demonun her seçimi. TL ve brüt kâr yol 0'dan (her kolda var), on yolda ölçülenlerde medyan da. `parsiyel`: mağazanın
    teslimatlarının yarıdan çoğu parsiyelle; malı olmayan mağazada boş."""
    sonuc = []
    for ag, kural, a, ad in demo_kollari():
        m = olcum[ad][0].magaza
        kar = satislar[ad]["brut_kar_farki"]
        pay = m.parsiyel_pay.astype(float)
        sonuc.append({"ag": ag, "kural": kural, "atama": a, "kol": ad, "yillik_tl": net[ad]["maliyet"][0], "brut_kar_farki": kar["yollar"][0],
                      "medyan": {"yillik_tl": float(np.median(list(net[ad]["maliyet"].values()))), "brut_kar_farki": kar["medyan"],
                                 "yol": len(kar["yollar"])},
                      "ort_gun": olcum[ad][0].ozet["ort_hedef_gun"], "repl_gun": olcum[ad][0].ozet["repl_gun"],
                      "magaza": {"magaza_id": m.magaza_id.tolist(), "tesis_id": m.tesis_id.tolist(), "gun": m.hedef_gun.tolist(),
                                 "parsiyel": [None if np.isnan(x) else bool(x > 0.5) for x in pay]}})
    return sonuc


def aday_tablosu(olcum: Mapping[str, Olcum], net: Mapping[str, dict], satislar: Mapping[str, dict]) -> dict[str, dict]:
    """Kalibrasyonun adayları, yol 0."""
    return {ad: {"maliyet": net[ad]["maliyet"][0], "olcekli": net[ad]["olcekli"], "brut_kar_farki": satislar[ad]["brut_kar_farki"]["medyan"],
                 "net": net[ad]["net"][0], "sevk_orani": satislar[ad]["sevk_orani"][0], "repl_gun": olcum[ad].ozet["repl_gun"],
                 "kazanilan_gun": olcum["A2"].ozet["repl_gun"] - olcum[ad].ozet["repl_gun"]} for ad in ADAYLAR}

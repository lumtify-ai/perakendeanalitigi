"""Yazıların ayrıntıları, yol 0: mesafe dilimi başına palet bedeli, şehirler, boşalan kamyonlar, yeni parsiyele geçen mal.

Üç plan ölçülür, hepsi yalnız Gebze'den: A0, A2 ve bütün malın kamyonla gittiği plan (`hep`). Bir seferin kamyonla ve parsiyelle
kaça gittiği `hep`'ten okunur: A0'da uzak şehirlerin, A2'de pahalı seferlerin kamyonu yoktur. Seferin bedeli mağazalarına
palet payıyla bölünür. TL'ler ve sayılar yıllıktır, adında `_hafta` geçenler haftalık ortalamadır.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from perakende_veri.lojistik import ag
from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.olc import LojistikVeri, ag_olc
from perakende_veri.lojistik.rota import RotaOlcumu
from perakende_veri.lojistik.tasima import parsiyel_tl

from . import kollar, tasima
from .altyapi import yaz_json
from .isler import Oku, Pencere, pencere_verisi


def ayrinti_isi(oku: Oku, pencere: Pencere, hedef: Path) -> None:
    yaz_json(kur(pencere_verisi(oku, pencere), pd.date_range(*pencere)), hedef)


def kur(veri: LojistikVeri, gunler: pd.DatetimeIndex) -> dict:
    kurallar = {"A0": tasima.lumoda, "A2": tasima.yuke_gore(veri.tablolar), "hep": tasima.secilen(frozenset())}
    o = {}
    for ad, kural in kurallar.items():
        with tasima.uygula(kural):
            o[ad] = ag_olc([ag.GEBZE], veri, 0, None, gunler).rota
    m = {ad: _mal(x, veri) for ad, x in o.items()}
    s = seferler(o["hep"], veri)
    yil = 365 / len(gunler)
    return {"dilim": _dilimler(m, veri, yil), "sehir": _sehirler(m, s, veri, yil),
            "kamyon": {ad: _kamyonlar(seferler(o[ad], veri), len(gunler)) for ad in ("A0", "A2")},
            "yeni_parsiyel": _gecen(m, veri, yil)}


def _mal(o: RotaOlcumu, veri: LojistikVeri) -> pd.DataFrame:
    """Teslimat başına: hedef, palet, parsiyel mi, son ayak `tl`'si, Gebze'den km."""
    d = pd.concat([tasima.palete_bol(o.durak, o.sefer).assign(parsiyel=False), o.parsiyel.assign(parsiyel=True)])
    d = d.groupby("teslimat_id").agg(hedef=("hedef", "first"), palet=("palet", "sum"), parsiyel=("parsiyel", "any"), tl=("tl", "sum"))
    return d.assign(km=d.hedef.map(_km(veri))).sort_index()


def _km(veri: LojistikVeri) -> pd.Series:
    return veri.tablolar["mesafe"].query("kaynak == @ag.DEPO_DUGUM").set_index("hedef").km


def _sehir(veri: LojistikVeri) -> pd.Series:
    d = veri.tablolar["dugum"]
    return d[d.tip == "magaza"].set_index("dugum_id").sehir


def seferler(o: RotaOlcumu, veri: LojistikVeri) -> pd.DataFrame:
    """Kamyonlu sefer başına bir satır: şehir, araç, yük, km (gidiş dönüş), ölçülen kamyon ve parsiyel bedeli. `arac_gun`:
    aracın yolda olduğu takvim günü sayısı."""
    sefer = o.sefer.drop(columns="tl").merge(kollar.olculen_bedel(o, veri), on=tasima.SEFER)
    ilk = o.durak.drop_duplicates(tasima.SEFER)[[*tasima.SEFER, "hedef"]]
    arac = veri.tablolar["arac_tipi"].set_index("arac_tipi")
    sefer = sefer.merge(ilk, on=tasima.SEFER)
    return sefer.assign(
        sehir=sefer.hedef.map(_sehir(veri)), palet_yeri=sefer.arac_tipi.map(arac.palet),
        hacim_yeri=sefer.arac_tipi.map(arac.hacim_m3) * 1000, cikis_gunu=sefer.cikis_dk // 1440,
        arac_gun=sefer.donus_dk // 1440 - sefer.cikis_dk // 1440 + 1)


def _oran(pay: float, payda: float) -> float | None:
    return float(pay / payda) if payda else None


def _dilimler(m: dict[str, pd.DataFrame], veri: LojistikVeri, yil: float) -> list[dict]:
    """Tarifenin mesafe dilimleri (Gebze'den yol km). Kamyon bedeli `hep`'ten ölçülür, parsiyel tarifeden."""
    tarife = veri.tablolar["parsiyel_tarife"]
    h = m["hep"].assign(a2_parsiyel=m["A2"].parsiyel, ptl=lambda x: parsiyel_tl(x.palet.to_numpy(), x.km.to_numpy(), tarife))
    dilim = np.searchsorted(tarife.km_ust.to_numpy(float), h.km.to_numpy(float))  # (alt, üst], motorunki gibi
    sonuc = []
    for i, x in enumerate(tarife.itertuples()):
        b = h[dilim == i]
        sonuc.append({"km_alt": x.km_alt, "km_ust": x.km_ust, "magaza": b.hedef.nunique(), "palet": b.palet.sum() * yil,
                      "kamyon_tl_palet": _oran(b.tl.sum(), b.palet.sum()), "parsiyel_tl_palet": _oran(b.ptl.sum(), b.palet.sum()),
                      "a2_parsiyel_palet_pay": _oran(b.palet[b.a2_parsiyel].sum(), b.palet.sum())})
    return sonuc


def _sehirler(m: dict[str, pd.DataFrame], s: pd.DataFrame, veri: LojistikVeri, yil: float) -> list[dict]:
    """Şehir başına yıllık son ayak ve ortanca sefer: şehrin seferleri palet, sonra kamyon bedeli sırasına konunca ortadaki
    (çift sayıda küçüğü), yani gerçek bir sefer."""
    sehir = _sehir(veri)
    g = {ad: x.groupby(x.hedef.map(sehir)) for ad, x in m.items()}
    sonuc = []
    for ad, x in g["hep"]:
        t = s[s.sehir == ad].sort_values(["palet", "kamyon_tl", *tasima.SEFER], kind="stable")
        orta = t.iloc[(len(t) - 1) // 2]
        a0, a2 = (g[k].get_group(ad) for k in ("A0", "A2"))
        sonuc.append({
            "sehir": ad, "magaza": x.hedef.nunique(), "km": x.drop_duplicates("hedef").km.mean(), "palet": x.palet.sum() * yil,
            "a0_tl": a0.tl.sum() * yil, "a2_tl": a2.tl.sum() * yil, "hep_kamyon_tl": x.tl.sum() * yil,
            "a0_parsiyel_palet_pay": _oran(a0.palet[a0.parsiyel].sum(), a0.palet.sum()),
            "a2_parsiyel_palet_pay": _oran(a2.palet[a2.parsiyel].sum(), a2.palet.sum()),
            "sefer": len(t) * yil, "palet_doluluk": _oran(t.palet.sum(), t.palet_yeri.sum()),
            "hacim_doluluk": _oran(t.hacim_dm3.sum(), t.hacim_yeri.sum()),
            "ortanca_sefer": {"tarih": f"{orta.tarih:%Y-%m-%d}", "durak": orta.durak,
                              **{k: orta[k] for k in ("palet", "km", "arac_tipi", "kiralik", "sure_dk", "kamyon_tl", "parsiyel_tl")}}})
    return sonuc


def _kamyonlar(s: pd.DataFrame, gun_sayisi: int) -> dict:
    """Haftalık sefer ve araç günü, araç tipine göre; `en_cok`: aynı gün yolda olan en çok araç. `doluluk` palet yerinedir."""
    hafta = gun_sayisi / 7

    def ozet(x: pd.DataFrame) -> dict:
        n = x.arac_gun.astype(int).to_numpy()
        ilk = x.tarih + pd.to_timedelta(x.cikis_gunu, unit="D")
        gunler = ilk.repeat(n) + pd.to_timedelta(np.concatenate([np.arange(i) for i in n]) if len(n) else [], unit="D")
        return {"sefer_hafta": len(x) / hafta, "arac_gun_hafta": x.arac_gun.sum() / hafta, "kiralik_sefer_hafta": x.kiralik.sum() / hafta,
                "en_cok": int(gunler.value_counts().max()) if len(x) else 0, "tl": x.kamyon_tl.sum() * 365 / gun_sayisi,
                "doluluk": _oran(x.palet.sum(), x.palet_yeri.sum())}

    return {**ozet(s), "tip": {ad: ozet(x) for ad, x in s.groupby("arac_tipi")}}


def _gecen(m: dict[str, pd.DataFrame], veri: LojistikVeri, yil: float) -> dict:
    """`yeni`: Lumoda'nın kamyonla gönderip A2'nin parsiyele verdiği mal, iki bedeliyle. `donen`: Lumoda'nın parsiyele verip
    A2'nin kamyona aldığı."""
    x = m["A0"].join(m["A2"][["tl", "parsiyel"]], rsuffix="_a2")

    def ozet(b: pd.DataFrame) -> dict:
        return {"teslimat": len(b) * yil, "palet": b.palet.sum() * yil, "a0_tl": b.tl.sum() * yil, "a2_tl": b.tl_a2.sum() * yil}

    return {"esik_km": ls.PARSIYEL_ESIK_KM, "yeni": ozet(x[~x.parsiyel & x.parsiyel_a2]), "donen": ozet(x[x.parsiyel & ~x.parsiyel_a2])}

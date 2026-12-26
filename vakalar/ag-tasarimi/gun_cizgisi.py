"""Gün çizgisi: veri setinin gün kuralı ağların kazandırdığı günü ne kadar belirliyor? Rapor (`rapor.py`) kullanır; hiçbir kol koşmaz.

Kural (`lojistik.sabitler.TRANSIT_ESIKLERI_KM`) kuş uçuşu uzaklığı güne çevirir. Aktarmada gün, Gebze–tesis günü ile tesis–mağaza gününün
toplamı eksi 1'dir; depoda stok bölgede durduğundan Gebze–tesis günü hesaba girmez. Burada bir tesisin Gebze'ye kaç gün sayıldığı elle
değiştirilir ve günler motorun kendi işlevleriyle (`atama.hiz`, `olcu.gun_vektoru`) yeniden hesaplanır.

`ag_opt`'un dışındadır: koşucunun tazelik anahtarları bu dosyayı görmez.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from pathlib import Path

import pandas as pd
from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.olc import LojistikVeri

from ag_opt import atama, kollar, olcu, tasima


def oku(bas: str, bit: str, dizin: Path = ls.CIKTI_DIZINI) -> LojistikVeri:
    """Yayımlanan katmandan yalnız uzaklıklar, tesisler ve penceredeki teslimatın günü, mağazası, replenishment adedi."""
    p = Path(dizin) / "parquet"
    t = pd.read_parquet(p / "teslimat.parquet", columns=["tarih", "hedef", "adet_replenishment"])
    return LojistikVeri({**{ad: pd.read_parquet(p / f"{ad}.parquet") for ad in ("dugum", "mesafe", "aday_tesis")}, "teslimat": t[t.tarih.between(bas, bit)]})


def tesisler(veri: LojistikVeri) -> dict[str, dict]:
    """Aday tesis -> Gebze'ye kuş uçuşu ve yol km'si, sayılan gün (`gun`), en yakın çizgi ve çizgiye uzaklık (artı: ötesinde)."""
    m = veri.tablolar["mesafe"].query("kaynak == 'DEPO'").set_index("hedef")
    sonuc = {}
    for t in veri.tablolar["aday_tesis"].tesis_id:
        if t != "GEBZE":
            km = float(m.hava_km[t])
            cizgi = min(ls.TRANSIT_ESIKLERI_KM, key=lambda e: abs(km - e))
            sonuc[t] = {"hava_km": km, "km": float(m.km[t]), "gun": 1 + sum(km > e for e in ls.TRANSIT_ESIKLERI_KM), "cizgi": cizgi, "uzaklik": km - cizgi}
    return sonuc


def _sayilsin(veri: LojistikVeri, tesis: str, gun: int) -> LojistikVeri:
    """`tesis` Gebze'ye `gun` gün sayılır: kuş uçuşu uzaklığı o basamağa çekilir; yolu, tarifesi ve mağazalara uzaklığı aynıdır."""
    m = veri.tablolar["mesafe"].copy()
    m.loc[(m.kaynak == "DEPO") & (m.hedef == tesis), "hava_km"] = (0.0, *(e + 1.0 for e in ls.TRANSIT_ESIKLERI_KM))[gun - 1]
    return dataclasses.replace(veri, tablolar=veri.tablolar | {"mesafe": m})


def gunler(veri: LojistikVeri, kol: str, gun: int | None = None, atamasi: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Kolun günleri, penceredeki malı olan mağazalarda: `tesis_id`, `gun`, `gun_a0`, `repl`. `gun` verilirse ikinci tesis Gebze'ye o
    kadar gün sayılır. `atamasi` verilmezse mağazalar o günlerle en hızlı tesise yeniden bağlanır."""
    t = kollar.KOLLAR[kol]
    v = kollar.veri_hazirla(t, veri if gun is None else _sayilsin(veri, t.tesis[1], gun))
    a = atama.hiz(t.tesis, v) if atamasi is None else dict(atamasi)
    repl = veri.tablolar["teslimat"].groupby("hedef").adet_replenishment.sum()
    x = pd.DataFrame({"gun": olcu.gun_vektoru(olcu.Kol(kol, t.tesis, tasima.lumoda, a), v), "gun_a0": olcu.gun_vektoru(olcu.Kol("A0", ("GEBZE",), tasima.lumoda), veri)})
    return x.assign(tesis_id=pd.Series(a), repl=repl).loc[lambda y: y.repl.notna()].sort_index()


def ozet(x: pd.DataFrame) -> dict:
    """Bağlı, günü kısalan ve uzayan mağaza sayısı; `kazanc`: replenishment adediyle ağırlıklı ortalama kazanılan gün."""
    f = x.gun_a0 - x.gun
    return {"bagli": int((x.tesis_id != "GEBZE").sum()), "erken": int((f > 0).sum()), "gec": int((f < 0).sum()), "kazanc": float((f * x.repl).sum() / x.repl.sum())}

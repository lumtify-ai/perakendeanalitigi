"""Geleceği görmeme koşulu: G gününde geçerli yerleşim, iş günü G ve sonrası olan satırlar değişince aynı kalır.

Dönemin ürün listesi (yayımlanan `yerlesim`) değiştirilmez; spec'in tek istisnası odur.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
from oyuncak import GUNLER

from toplama_opt.girdi import is_gunu
from yerlesim_opt import kollar
from yerlesim_opt.arama import Kestirim

KESTIRIM = Kestirim((3.5, 6.0, 9.5, 13.5), 1.1, 2.7, 1000, 0.95)  # yuvarlak, uydurma katsayılar
W = 2


def oyuncak_baglam(veri, pencere, yontem: str = "T", veri_bas=GUNLER[0]) -> kollar.Baglam:
    return kollar.baglam(veri, pencere, KESTIRIM, W, yontem, veri_bas=veri_bas, turlar=True)


def boz(veri, gun, tohum: int = 5):
    """`veri`'nin, iş günü `gun` ve sonrası olan satırları bozulmuş kopyası: yarısı silinir, kalanların ürünü listenin
    rastgele bir köşesinden yeniden çekilir (çok satanlar değişir), adetleri değişir. Önceki satırlar aynıdır."""
    r = np.random.default_rng(tohum)
    e, st = veri.tablolar["toplama_emri"], veri.tablolar["toplama_satiri"]
    gelecek = st.emir_id.isin(e.emir_id[is_gunu(e, veri.tablolar["vardiya"]) >= pd.Timestamp(gun)]).to_numpy()
    assert gelecek.any() and not gelecek.all()
    urun = r.permutation(veri.tablolar["urun_fizik"].urun_id.to_numpy(object))
    x = st[gelecek]
    x = x[r.random(len(x)) < 0.5]
    x = x.assign(urun_id=urun[(len(urun) * r.random(len(x)) ** 3).astype(int)], adet=r.integers(1, 30, len(x)))
    yeni = pd.concat([st[~gelecek].astype({"urun_id": object}), x], ignore_index=True)
    return dataclasses.replace(veri, tablolar={**veri.tablolar, "toplama_satiri": yeni})


def _gune_kadar(d: pd.DataFrame, gun) -> pd.DataFrame:
    """`gun`'e kadar geçerli yerleşimler. Son dizilişin bitişi `gun`'de kesilir: bir sonraki taşımanın hangi gece olacağı
    sonraki satırlara bağlıdır, `gun`'ün yerleşimi değildir."""
    d = d[d.gecerli_bas <= pd.Timestamp(gun)].sort_values(["gecerli_bas", "urun_id"], ignore_index=True)
    return d.assign(gecerli_bit=d.gecerli_bit.clip(upper=pd.Timestamp(gun)))


def gelecek_testi(kol, veri, pencere, ayar, gunler, yontem: str = "T", veri_bas=GUNLER[0]) -> None:
    """Her `gun` için: o günün satırları ve sonrası bozulunca kolun `gun`'e kadar (dahil) kurduğu yerleşim aynıdır."""
    kur = lambda v: kol.kur(oyuncak_baglam(v, pencere, yontem, veri_bas), ayar)  # noqa: E731
    d = kur(veri)
    for gun in gunler:
        pd.testing.assert_frame_equal(_gune_kadar(d, gun), _gune_kadar(kur(boz(veri, gun)), gun), obj=f"{kol.ad} {gun}")

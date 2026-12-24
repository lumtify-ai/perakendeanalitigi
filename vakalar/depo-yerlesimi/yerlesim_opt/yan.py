"""Saate girmeyen yan ölçüler: satırların koridorlara dağılımı ve gözlere dolum yürüyüşü (spec §7).

Motor sıkışıklığı depo genelinde sayar, koridor başına kalabalığı bilmez; `koridor_payi` bu sınırı görünür kılar.

`dolum`: göz sabah doludur; ürünün o günkü hacmi gözü kaç kez aşıyorsa o kadar kez rezervden doldurulur. Gözler aynı
boyda olduğundan dolum sayısı yerleşimle değişmez, yürüyüşü değişir. Rezervde ürün konumu yayımlanmaz; her dolum rezerv
bölgesinin orta noktasından göze gidip dönmedir, iki göz arası metrikle (`mesafe.goz_arasi_m`). Orta nokta iki koridorun
arasına düşer; metrik ona koridor boyunun yarısı kadar kol verir, yani rezerv koridorunda ortalama yürüyüşü.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import TOPLAMA_GOZ_DM3

from .dizilis import BIR_GUN
from .mesafe import goz_arasi_m


def koridor_payi(satir_sayisi_goz: pd.Series) -> dict:
    """En yoğun koridorun ve en yoğun üç koridorun satır payı. Girdi `lokasyon_id -> satır sayısı`; koridor, göz
    kimliğinin ilk parçasıdır (`T06-13-2-2` → `T06`)."""
    koridor = satir_sayisi_goz.index.astype(str).str.split("-").str[0]
    pay = satir_sayisi_goz.groupby(koridor).sum().sort_values(ascending=False) / satir_sayisi_goz.sum()
    return {"en_yogun": float(pay.iloc[0]), "en_yogun_uc": float(pay.iloc[:3].sum())}


def _gozlu(d: pd.DataFrame, urun_gun: pd.DataFrame) -> pd.DataFrame:
    """`urun_gun` (ürün × iş günü başına tek satır) tarih sırasında, `lokasyon_id`'siyle. Göz o günün gözüdür; o gün
    yerleşimde olmayan ürün bir önceki günün gözünden alınır (çıkış gecesi düşen sipariş). O da yoksa `ValueError`."""
    h = urun_gun.astype({"urun_id": object, "tarih": "datetime64[ns]"}).sort_values("tarih")
    if (yinelenen := h.duplicated(["urun_id", "tarih"])).any():
        raise ValueError(f"birden çok satırı olan ürün-gün: {sorted(set(h.urun_id[yinelenen]))[:5]}")
    y = d.astype({"urun_id": object, "lokasyon_id": object, "gecerli_bas": "datetime64[ns]"}).sort_values("gecerli_bas")
    h = pd.merge_asof(h, y, left_on="tarih", right_on="gecerli_bas", by="urun_id")
    if (yok := ~(h.gecerli_bit >= h.tarih - BIR_GUN)).any():
        raise ValueError(f"yerleşimde gözü olmayan {int(yok.sum())} ürün-gün: {sorted(set(h.urun_id[yok]))[:5]}")
    return h


def goz_satiri(d: pd.DataFrame, gunluk_satir: pd.DataFrame) -> pd.Series:
    """Göz -> toplama satırı (`koridor_payi`'nin girdisi). `gunluk_satir`: ürün × iş günü başına `urun_id, tarih, satir`.
    Sezon sınırının sabahında motor önceki gecenin siparişini eski gözden toplar; burada yalnız çıkan ürününki öyledir."""
    return _gozlu(d, gunluk_satir[["urun_id", "tarih", "satir"]]).groupby("lokasyon_id").satir.sum()


def _orta(lokasyon: pd.DataFrame, bolge: str) -> tuple[float, float]:
    b = lokasyon[lokasyon.bolge == bolge]
    return (b.x.min() + b.x.max()) / 2, (b.y.min() + b.y.max()) / 2


def dolum(d: pd.DataFrame, gunluk_hacim: pd.DataFrame, lokasyon: pd.DataFrame) -> dict:
    """`dolum` (sayı) ve `km`: ürün-gün başına ceil(hacim / 280) − 1 dolum, eksi olmaz.

    `gunluk_hacim`: ürün × iş günü başına `urun_id, tarih, hacim_dm3`; gözler ve hatalar `_gozlu`'nunkilerdir."""
    h = _gozlu(d, gunluk_hacim[["urun_id", "tarih", "hacim_dm3"]])
    # hacim toplamının kayan nokta gürültüsü dolum doğurmasın
    n = np.maximum(np.ceil(np.round(h.hacim_dm3.to_numpy() / TOPLAMA_GOZ_DM3, 9)) - 1, 0)
    goz = lokasyon.set_index("lokasyon_id")[["x", "y"]].loc[h.lokasyon_id]
    m = 2 * goz_arasi_m(*_orta(lokasyon, "rezerv"), goz.x.to_numpy(), goz.y.to_numpy())
    return {"dolum": int(n.sum()), "km": float((n * m).sum() / 1000)}

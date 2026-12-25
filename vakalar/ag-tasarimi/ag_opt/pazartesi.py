"""Rota yöntemiyle kontrol: kamyon birkaç şehre uğrayabilince de malı parsiyele vermek kazandırıyor mu?

Yöntemler Rota Optimizasyonu vakasınındır (`rota_opt`, değiştirilmeden) ve yalnız pazartesileri planlar. O dizinin hiçbir
yöntemi Lumoda'nın kamyonla gönderdiği malı parsiyele vermeyi denemedi. Burada iki yoldan denenir:

- Mesafe sınırı. `rota_opt` parsiyel kümesini uzaklıktan değil Lumoda'nın planından (`KolGirdisi.lumoda_rota`) okur; `girdi`
  bu planı verilen sınırla yeniden kurar. Girdinin öteki tabloları sınıra bağlı değildir.
- Sefer bedeli (`K5_yuk`). Bitmiş K5 planında parsiyelden pahalı seferler çevrilir.
"""

from __future__ import annotations

import dataclasses

import pandas as pd
from perakende_veri.lojistik import ag
from perakende_veri.lojistik.olc import LojistikVeri, rota_olc
from rota_opt import denetim, kollar
from rota_opt import girdi as rota_girdi
from rota_opt.ayar import Ayar

from . import tasima
from .olcu import gecler

KOLLAR = ("yuk", "K3", "K5", "K5_yuk")
# Güvenlik payı (dk): Rota vakasının 2023 kalibrasyonu K3 ve K5'in ikisi için de 60'ı seçti
# (vakalar/rota-optimizasyonu, `cikti/kalibrasyon.json`: kollar.K3.ayar, kollar.K5.ayar). Yeni sınırlarda yeniden aranmaz.
GUVENLIK_DK = 60
AYAR = Ayar(guvenlik_dk=GUVENLIK_DK)


def _planla(kural: tasima.Kural, veri: LojistikVeri, gunler) -> pd.DataFrame:
    t = veri.tablolar
    d = t["dugum"]
    magaza = d.loc[d.tip == "magaza", ["dugum_id", "sehir"]].rename(columns={"dugum_id": "magaza_id"})
    return kural(t["teslimat"], magaza, t["mesafe"], t["magaza_teslim"], gunler, ag.DEPO_DUGUM)


def girdi(veri: LojistikVeri, gunler, sinir_km: float) -> rota_girdi.KolGirdisi:
    """`gunler`'in `rota_opt` girdisi; `lumoda_rota` Lumoda'nın `sinir_km` sınırıyla kurduğu plandır (830: yayımlanan)."""
    lumoda = _planla(tasima.sinir(sinir_km), veri, gunler)
    return rota_girdi.kol_girdisi(dataclasses.replace(veri, tablolar=veri.tablolar | {"lumoda_rota": lumoda}), gunler)


def plan(kol: str, veri: LojistikVeri, gun, sinir_km: float) -> pd.DataFrame:
    """Kolun tek günlük planı, `rota_opt`'un denetiminden geçmiş (geçmezse `denetim.GecersizPlan`).

    - `yuk`: A2'nin kuralı (`tasima.yuke_gore`), her kamyon tek şehre; `sinir_km` kullanılmaz.
    - `K3`: şehirleri birleştirir. Sınırdan uzak mağaza hep parsiyel, yakını hep kamyonla.
    - `K5`: K3 + araç seçimi + yerel arama. Sınırdan uzak mağazayı, daha ucuzsa ve planda geç kalmıyorsa, kamyona alır;
      yakını parsiyele vermez.
    - `K5_yuk`: K5'in planında planlanan bedeli parsiyelden pahalı olan seferler bütünüyle parsiyele geçer
      (`tasima.pahaliyi_cevir`). Seferin tek durağını çıkarmak ya da kalanları yeniden birleştirmek denenmez.
    """
    if kol not in KOLLAR:
        raise ValueError(f"bilinmeyen kol: {kol}, beklenen {KOLLAR}")
    g = girdi(veri, [gun], sinir_km)
    if kol == "yuk":
        p = _planla(tasima.yuke_gore(veri.tablolar), veri, [gun])
    else:
        p = kollar.KOLLAR[kol.removesuffix("_yuk")].planla(g, AYAR)
        if kol == "K5_yuk":
            p = cevir(p, veri)
    denetim.plan_denetle(p, g)
    return p


def cevir(plan: pd.DataFrame, veri: LojistikVeri) -> pd.DataFrame:
    """Hazır bir K5 planından `K5_yuk`; K5 yeniden kurulmaz (pazartesi başına 15–60 sn)."""
    return tasima.pahaliyi_cevir(plan, veri.tablolar["teslimat"], veri.tablolar, ag.DEPO_DUGUM)


def olc(plan: pd.DataFrame, veri: LojistikVeri, yol: int) -> dict:
    """Pazartesi planının (bir ya da çok gün) yoldaki ölçümü.

    `yillik_*` = dönem toplamı × 365 / (7 × hafta); `hafta` ilk pazartesiden sonuncuya, teslimatsız haftalar dahil.
    `donem_tl` plandaki pazartesilerin toplamıdır; Rota dizisinin yazdığı TL budur (yıla çevrilmemiş). Sayılar (sefer,
    teslimat, geç) dönemindir. `gec` ve `gec_rota` `olcu.gecler`'in iki tanımıdır."""
    gunler = pd.DatetimeIndex(plan.tarih.unique())
    if (gunler.dayofweek != 0).any():
        raise ValueError("yalnız pazartesi ölçülür")
    o = rota_olc(plan, veri, yol)
    z = o.ozet
    hafta = (gunler.max() - gunler.min()).days // 7 + 1
    return {
        **{f"yillik_{ad}": z[k] * 365 / (7 * hafta)
           for ad, k in (("tl", "tl"), ("kamyon_tl", "tl_rota"), ("parsiyel_tl", "tl_parsiyel"), ("km", "km"))},
        "donem_tl": z["tl"], "hafta": hafta, "sefer": z["rota"], "kamyonlu_teslimat": z["teslimat"],
        "parsiyel_teslimat": z["parsiyel_teslimat"], **gecler(o, veri),
        "kapasite_ihlali": z["kapasite_ihlali"], "surucu_ihlali": z["surucu_ihlali"],
    }

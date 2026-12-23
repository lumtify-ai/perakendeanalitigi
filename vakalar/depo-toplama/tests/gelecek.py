"""Geleceği görmeme sınavı (spec §4.2), K2–K5'in ortak testi.

t anından sonra düşen bütün online emirler ham tablolardan silinir ve plan yeniden kurulur. Serbest anı
≤ t olan turlar iki planda da aynı olmalıdır: üyeler, satır sırası, serbest an, iş günü, zincir, varsa
öncelik ve turların kendi aralarındaki sırası (`tur_no`'nun kendisi değil). Mağaza emirleri silinmez:
06:00'da topluca düşerler.

Pencerenin sonunda açık kalan iş, sonrası olmadığı için kapanır; o kapanış geleceğe bağlı değil,
pencereye bağlıdır. Bu yüzden her t, son günün son vardiya bitişinden en az `SON_PAY_DK` öncedir."""

import dataclasses

import numpy as np
import pandas as pd

from toplama_opt import girdi

DK = np.timedelta64(1, "m")
SON_PAY_DK = 2  # K2 pencere sonunda son vardiya bitişinden 1 dk önce kapanır
KIMLIK = ["emir_id", "urun_id", "lokasyon_id", "zincir"]
# oyuncak katmanın penceresindeki sınav anları: gece, vardiya uçları, kesim ve gün içi
T_LISTESI = [pd.Timestamp(x) for x in (
    "2023-03-04 05:59", "2023-03-04 13:20", "2023-03-04 21:59", "2023-03-04 22:00", "2023-03-05 03:00",
    "2023-03-05 10:00", "2023-03-05 23:30", "2023-03-06 06:00", "2023-03-06 15:59", "2023-03-07 16:00")]


def _dusme_ani(emir: pd.DataFrame) -> np.ndarray:
    return emir.tarih.to_numpy("datetime64[ns]") + emir.dusme_dk.to_numpy(np.int64) * DK


def _serbest_kalanlar(plan: pd.DataFrame, dusme: pd.Series, t) -> pd.DataFrame:
    """Serbest anı ≤ t olan turların satırları, gün içinde yeniden numaralanmış turlarla."""
    p = plan.astype({c: object for c in KIMLIK}).sort_values(["tarih", "tur_no", "sira"], ignore_index=True)
    an = p.emir_id.map(dusme)
    if "serbest_dk" in p:
        an = np.maximum(an, p.tarih + pd.to_timedelta(p.serbest_dk, unit="min"))
    p["serbest_an"] = an.groupby([p.tarih, p.tur_no]).transform("max")
    p = p[p.serbest_an <= t].reset_index(drop=True)
    p["tur_no"] = p.groupby(["tarih", "tur_no"], sort=True).ngroup()
    return p


def gelecek_testi(kol, g, ayar, t_listesi, veri) -> pd.DataFrame:
    """`kol`: `Kol`; `g`: `veri`'den kurulan girdi (penceresi `g.gunler`); `t_listesi`: anlar
    (`Timestamp`). Karşılaştırılan son t'nin turlarını döndürür: çağıran, sınavın boş olmadığını
    (gruplar gerçekten karşılaştırıldı) onlarla gösterir."""
    emir = veri.tablolar["toplama_emri"]
    an = _dusme_ani(emir)
    dusme = pd.Series(an, index=emir.emir_id)
    bitis = girdi.son_vardiya_bitisi(g.vardiya)[g.gunler[-1].dayofweek]
    son = g.gunler[-1] + int(bitis - SON_PAY_DK) * DK
    tam = kol.planla(g, ayar)
    a = None
    for t in map(pd.Timestamp, t_listesi):
        assert t <= son, f"{t} pencerenin son kapanışına değiyor ({son})"
        sil = (emir.tip == "online").to_numpy() & (an > t.to_datetime64())
        assert sil.any(), f"{t}'den sonra düşen online emir yok"
        satir = veri.tablolar["toplama_satiri"]
        kesik = dataclasses.replace(veri, tablolar={
            **veri.tablolar, "toplama_emri": emir[~sil].reset_index(drop=True),
            "toplama_satiri": satir[~satir.emir_id.isin(emir.emir_id[sil])].reset_index(drop=True)})
        yeni = kol.planla(girdi.kol_girdisi(kesik, g.gunler[0], g.gunler[-1]), ayar)
        a, b = _serbest_kalanlar(tam, dusme, t), _serbest_kalanlar(yeni, dusme, t)
        assert len(a), f"{t}'ye kadar serbest kalan tur yok"
        pd.testing.assert_frame_equal(a, b, check_exact=True, obj=f"{kol.ad}, t = {t}")
    return a

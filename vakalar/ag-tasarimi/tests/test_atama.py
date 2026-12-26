"""Mağaza ataması: motorun varsayılanı ve elle hesaplanan maliyet ataması."""

import dataclasses

import numpy as np
import pandas as pd
import pytest

from ag_opt import atama, tasima
from oyuncak import EL_GUN, GUNLER, MAGAZA, SONRA, el_tablolari
from perakende_veri.lojistik import ag
from perakende_veri.lojistik.olc import LojistikVeri

HEPSI = ("GEBZE", "ANKARA", "IZMIR", "ADANA")


def _el(yuk, **k):
    t = el_tablolari(yuk, **k)
    return LojistikVeri(t), tasima.yuke_gore(t)


def test_hiz_motorun_varsayilani(oyuncak):
    t = oyuncak.tablolar
    for acik in (("GEBZE",), ("GEBZE", "ANKARA"), HEPSI):
        assert atama.hiz(acik, oyuncak) == ag.varsayilan_atama(acik, t["dugum"], t["mesafe"], t["aday_tesis"]).to_dict()


@pytest.mark.parametrize("tir_tl, tesis", [(22_500, "ANKARA"), (22_650, "GEBZE")])
def test_maliyet_elle(tir_tl, tesis):
    """B'nin 10 paleti. Gebze'den parsiyel: 22.000. Ankara'dan kamyon 700 + 340 + 166 dk = 1.870, elden geçirme 4.000, ana
    hat: A'nın 4 paleti de bağlıyken tek tırın 10/14'ü. Başabaş tır bedeli 22.582 TL."""
    veri, kural = _el({"A": 4, "B": 10}, tir_tl=tir_tl)
    assert atama.maliyet(("GEBZE", "ANKARA"), veri, kural, [EL_GUN]) == {"A": "GEBZE", "B": tesis, "C": tesis}


def test_esitlikte_gebze():
    t = el_tablolari({"A": 1, "B": 1}, tir_tl=0.0)
    t["aday_tesis"] = t["aday_tesis"].assign(el_degistirme_tl_palet=0.0)
    t["parsiyel_tarife"] = pd.DataFrame({"km_alt": [0.0], "km_ust": [np.inf], "palet_tl": [100.0]})  # her yerden 100
    assert set(atama.maliyet(("GEBZE", "ANKARA"), LojistikVeri(t), tasima.yuke_gore(t), [EL_GUN]).values()) == {"GEBZE"}


@pytest.mark.parametrize("tir_tl, tur, tesis", [
    (15_000, "depo", "ANKARA"), (15_000, "aktarma", "ANKARA"),  # 26.740 ve 41.740
    (20_000, "depo", "ANKARA"), (20_000, "aktarma", "GEBZE"),   # 31.740 ve 51.740
])
def test_ana_hat_depoda_haftalik_aktarmada_gunluk(tir_tl, tur, tesis):
    """B'ye iki gün 10'ar palet, Gebze'den 44.000. Ankara'dan kamyonlar 3.740, elden geçirme 8.000; depoya haftada bir tır
    (20 palet), aktarmaya her gün bir tır gider."""
    t = el_tablolari({"B": 10}, tir_tl=tir_tl)
    gunler = pd.date_range(EL_GUN, periods=2)
    t["teslimat"] = pd.concat([t["teslimat"].assign(teslimat_id=f"T{i}", tarih=g) for i, g in enumerate(gunler)],
                              ignore_index=True)
    t["aday_tesis"] = t["aday_tesis"].assign(tur=tur)
    assert atama.maliyet(("GEBZE", "ANKARA"), LojistikVeri(t), tasima.yuke_gore(t), gunler)["B"] == tesis


def test_yeni_sehir_gebze(oyuncak):
    """İzmir'in ilk teslimatı `GUNLER`'den sonra, Bursa'nınki hiç yok: ikisi de atamada, Gebze'de."""
    kural = tasima.yuke_gore(oyuncak.tablolar)
    sec = atama.maliyet(HEPSI, oyuncak, kural, GUNLER)
    assert set(sec) == set(MAGAZA.magaza_id)
    assert sec["M009"] == sec["M010"] == "GEBZE"
    # malı görülseydi İzmir'e giderdi: yukarıdaki Gebze gerçekten "teslimatı yok" kuralıdır
    assert atama.maliyet(HEPSI, oyuncak, kural, pd.date_range(SONRA, periods=7))["M009"] == "IZMIR"


def test_sehir_bolunmez(oyuncak):
    sec = pd.Series(atama.maliyet(HEPSI, oyuncak, tasima.yuke_gore(oyuncak.tablolar), GUNLER))
    assert (sec.groupby(MAGAZA.set_index("magaza_id").sehir).nunique() == 1).all()
    assert sec.nunique() > 1  # boş yere geçmesin


def test_atama_yalniz_verilen_gunler(oyuncak):
    """Ölçülen günlerden sonraki yük yüz katına çıkar ya da silinir: atama aynı."""
    kural, t = tasima.yuke_gore(oyuncak.tablolar), oyuncak.tablolar["teslimat"]
    sonra = ~t.tarih.isin(GUNLER)
    assert sonra.any()
    beklenen = atama.maliyet(HEPSI, oyuncak, kural, GUNLER)
    kat = np.where(sonra, 100, 1)
    for degisen in (t.assign(**{c: t[c] * kat for c in ("palet", "hacim_dm3", "agirlik_kg")}), t[~sonra]):
        veri = dataclasses.replace(oyuncak, tablolar=oyuncak.tablolar | {"teslimat": degisen})
        assert atama.maliyet(HEPSI, veri, kural, GUNLER) == beklenen

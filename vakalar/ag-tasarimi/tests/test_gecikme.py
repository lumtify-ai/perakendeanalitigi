"""Motorun kopyası (KÜÇÜK dünya): habersiz gecikme yalnız varışı kaydırır, bilinen ek gün çıkışı da."""

import dataclasses

import numpy as np
import pandas as pd
import pytest

from ag_opt import gecikme
from perakende_veri.v4.dunya import dunya_kur, yolda_gun
from perakende_veri.v4.magaza import Olcek
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.takvim import gun_indisi

GUN = gun_indisi("2023-03-31") + 1
TABLOLAR = ("satis", "gizli_kayip", "ikame_satis", "sevkiyat", "stok", "depo_stok", "kalite", "fiyat")


@pytest.fixture(scope="module")
def dunya():
    return dunya_kur(Olcek.KUCUK)


@pytest.fixture(scope="module")
def asil(dunya):
    return simule_et(dunya, gun_sayisi=GUN)


@pytest.fixture(scope="module")
def ek(dunya):
    """İki mağaza bir, biri iki gün geç; ötekiler zamanında."""
    ek = np.zeros(len(dunya.magazalar), dtype=np.int64)
    ek[[3, 12]], ek[18] = 1, 2
    return ek


@pytest.fixture(scope="module")
def gec(dunya, ek):
    return gecikme.gecikmeli_simule_et()(dunya, ek, gun_sayisi=GUN)


def test_sifir_gecikme_motorla_ayni(dunya, asil):
    kopya = gecikme.gecikmeli_simule_et()(dunya, np.zeros(len(dunya.magazalar), dtype=np.int64), gun_sayisi=GUN)
    for ad in TABLOLAR:
        pd.testing.assert_frame_equal(kopya[ad], asil[ad], obj=ad)


def test_gecikme_cikisi_degistirmez(dunya, asil, gec, ek):
    """Depodan mağazaya giden ilk dağıtım ve replenishment ek gün kadar geç varır; öteki akışların yolu değişmez."""
    yol = yolda_gun(dunya.depo_mesafe_km)
    s = gec["sevkiyat"]
    sure = s.varis_gun - s.gun
    kayan = s.tip.isin(["ilk_dagitim", "replenishment"])
    hedef = s.hedef[kayan].to_numpy()
    assert set(ek[hedef]) == {0, 1, 2}
    np.testing.assert_array_equal(sure[kayan], (yol + ek)[hedef])
    depoya = s.tip == "stok_devri"
    assert depoya.any()
    np.testing.assert_array_equal(sure[depoya], yol[s.kaynak[depoya].to_numpy()])

    # ilk dağıtım aynı gün çıkar
    def cikis(ham):
        i = ham["sevkiyat"].query("tip == 'ilk_dagitim'")
        return i.groupby("hedef_hucre").gun.min()
    a, b = cikis(asil).align(cikis(gec), join="inner")
    assert len(a) > 1000 and (a == b).all()

    # ilk geç mal varana kadar kararlar aynıdır: mal yola çıkarken gecikme bilinmez
    ilk = asil["sevkiyat"].query("tip in ('ilk_dagitim', 'replenishment')")
    ilk = int(ilk.varis_gun[ek[ilk.hedef.to_numpy()] > 0].min())
    sutun = [c for c in s.columns if c != "varis_gun"]
    once = [h["sevkiyat"].query("gun < @ilk")[sutun].reset_index(drop=True) for h in (asil, gec)]
    assert (once[0].tip == "replenishment").any()
    pd.testing.assert_frame_equal(*once)


@pytest.mark.parametrize("ek", [None, 0])
def test_sifir_ek_motorla_ayni(dunya, asil, ek):
    m = len(dunya.magazalar)
    kopya = gecikme.gecikmeli_simule_et()(dunya, np.zeros(m, dtype=np.int64), None if ek is None else np.zeros(m, dtype=np.int64), gun_sayisi=GUN)
    for ad in TABLOLAR:
        pd.testing.assert_frame_equal(kopya[ad], asil[ad], obj=ad)


@pytest.mark.parametrize("km, uzun_km", [(100.0, 500.0), (500.0, 1000.0)], ids=["1+1=2", "2+1=3"])
def test_bilinen_ek_gun_uzun_yoldur(dunya, asil, km, uzun_km):
    """Kısa yol + 1 bilinen gün, motorun bir gün uzun yoluyla satır satır aynıdır: ilk dağıtımın karar ve çıkış günü, açılış
    aktarımı, outlet ve dönüş dahil. Yalnız bazı mağazalar uzar; ötekiler yayımlanan yolundadır."""
    m = len(dunya.magazalar)
    uzak = np.isin(np.arange(m), [0, 3, 7, 12, 18]) | (dunya.magazalar.magaza_id == "M033").to_numpy()  # M033 martta açılır

    def yolu(x):
        return dataclasses.replace(dunya, depo_mesafe_km=np.where(uzak, x, dunya.depo_mesafe_km))
    a = gecikme.gecikmeli_simule_et()(yolu(km), np.zeros(m, dtype=np.int64), uzak.astype(np.int64), gun_sayisi=GUN)
    b = simule_et(yolu(uzun_km), gun_sayisi=GUN)
    for ad in TABLOLAR:
        pd.testing.assert_frame_equal(a[ad], b[ad], obj=ad)
    s = a["sevkiyat"]
    depodan, depoya = ((s.kaynak < 0) & s.hedef.isin(np.flatnonzero(uzak)), (s.hedef < 0) & s.kaynak.isin(np.flatnonzero(uzak)))
    assert {"ilk_dagitim", "replenishment", "acilis_transferi", "outlet_akisi"} <= set(s.tip[depodan]) and "stok_devri" in set(s.tip[depoya])
    assert not simule_et(yolu(km), gun_sayisi=GUN)["sevkiyat"].equals(s)


def test_gecikme_satisi_degistirir(asil, gec):
    assert not asil["satis"].equals(gec["satis"])


@pytest.mark.parametrize("satir", [gecikme.SATIR, gecikme.YOL_SATIRI])
@pytest.mark.parametrize("bozuk", [lambda k, x: k.replace(x, "pass"), lambda k, x: k.replace(x, f"{x}; {x}")], ids=["yok", "iki kez"])
def test_kaynak_degisirse_durur(tmp_path, monkeypatch, bozuk, satir):
    """Aranan satır yoksa ya da birden çoksa yanlış yeri kaydırmaktansa durur."""
    yol = tmp_path / "dongu.py"
    yol.write_text(bozuk(gecikme.KAYNAK.read_text(encoding="utf-8"), satir), encoding="utf-8")
    monkeypatch.setattr(gecikme, "KAYNAK", yol)
    with pytest.raises(RuntimeError, match="tam bir kez"):
        gecikme.gecikmeli_simule_et()


@pytest.mark.parametrize("ek", [[0, 1], [-1] * 21, [0.5] * 21])
def test_bozuk_gecikme_reddedilir(dunya, ek):
    with pytest.raises(ValueError):
        gecikme.gecikmeli_simule_et()(dunya, np.array(ek), gun_sayisi=1)
    with pytest.raises(ValueError):
        gecikme.gecikmeli_simule_et()(dunya, np.zeros(21, dtype=np.int64), np.array(ek), gun_sayisi=1)

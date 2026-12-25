"""Habersiz gecikme: motorun kopyası yalnız varışı kaydırır (KÜÇÜK dünya)."""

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


def test_gecikme_satisi_degistirir(asil, gec):
    assert not asil["satis"].equals(gec["satis"])


@pytest.mark.parametrize("bozuk", [lambda k: k.replace(gecikme.SATIR, "varis = d + yol[m]"),
                                   lambda k: k.replace(gecikme.SATIR, f"{gecikme.SATIR}\n        {gecikme.SATIR}")])
def test_kaynak_degisirse_durur(tmp_path, monkeypatch, bozuk):
    """Aranan satır yoksa ya da birden çoksa yanlış yeri kaydırmaktansa durur."""
    yol = tmp_path / "dongu.py"
    yol.write_text(bozuk(gecikme.KAYNAK.read_text(encoding="utf-8")), encoding="utf-8")
    monkeypatch.setattr(gecikme, "KAYNAK", yol)
    with pytest.raises(RuntimeError, match="tam bir kez"):
        gecikme.gecikmeli_simule_et()


@pytest.mark.parametrize("ek", [[0, 1], [-1] * 21, [0.5] * 21])
def test_bozuk_gecikme_reddedilir(dunya, ek):
    with pytest.raises(ValueError):
        gecikme.gecikmeli_simule_et()(dunya, np.array(ek), gun_sayisi=1)

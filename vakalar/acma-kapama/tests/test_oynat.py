import numpy as np
import pandas as pd
import pytest
from acma_kapama import sabitler as sb
from acma_kapama import simulasyon as sim
from acma_kapama.acilis import Kural
from acma_kapama.oynat import Oynatan
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.politika import lumoda_kapanis


def test_oynatilan_lumoda_lumodanin_kendisi(w, taban):
    ham = simule_et(w, gun_sayisi=sim.veri_sonu())
    for ad, d in sim._incelt(ham).items():
        pd.testing.assert_frame_equal(d.astype({c: object for c in d if c == "tip"}),
                                      taban.tablo[ad].astype({c: object for c in d if c == "tip"}))


def test_lumoda_kolu_tabanin_penceresi(w, taban, kok):
    """Kararı Lumoda'nınki olan kol, tabanın kırpılmış hâliyle satır satır aynı: oynatma da kısa koşu da değiştirmez."""
    olay = sb.OLAYLAR["M077"]
    k = sim.kol(taban, olay, "ayni", {"kapanis": lumoda_kapanis}, kok)
    b = taban.kosu(olay, w)
    assert k.onceki == b.onceki
    for ad in sim.TABLOLAR:
        np.testing.assert_array_equal(k.tablo[ad].drop(columns="tip", errors="ignore").to_numpy(),
                                      b.tablo[ad].drop(columns="tip", errors="ignore").to_numpy())


def test_onbellek_ve_anahtar(w, taban, kok):
    olay = sb.OLAYLAR["M037"]
    a = sim.kol(taban, olay, "kural", {"acilis": Kural()}, kok)
    b = sim.kol(taban, olay, "kural", {"acilis": Kural()}, kok)
    assert a.meta["anahtar"] == b.meta["anahtar"]
    pd.testing.assert_frame_equal(a.tablo["satis"], b.tablo["satis"])
    c = sim.kol(taban, olay, "kural", {"acilis": Kural(rota_esigi=1)}, kok)
    assert c.meta["anahtar"] != a.meta["anahtar"]


def test_kayitsiz_gun_hata():
    class G:
        gun = 3
    with pytest.raises(KeyError):
        Oynatan({})(G())

import dataclasses

import numpy as np
import pandas as pd
import pytest
from acma_kapama import olcutler as ol
from acma_kapama import sabitler as sb
from acma_kapama import simulasyon as sim
from acma_kapama.acilis import BenzerDepo, Kural, Opt, Rezerv
from acma_kapama.kapanis import Dagit, DagitOpt, Replenishment
from perakende_veri.v4.politika import lumoda_kapanis


def test_tasima_elle(w):
    """Depodan 10 adet, M(0)→M(1) aynı gün iki satır (tek rota), ertesi gün M(1)→depo."""
    alis = w.urunler["alis_fiyati"].to_numpy(dtype=float)
    s = pd.DataFrame({"gun": [5, 5, 5, 6], "kaynak": [-1, 0, 0, 1], "hedef": [1, 1, 1, -1],
                      "sku": [0, 1, 2, 3], "adet": [10, 2, 3, 4]})
    r = ol.tasima(s, w, sb.Paket(10.0, 500.0, 0.05))
    assert (r["adet"], r["rota"]) == (19, 2)
    assert r["tl"] == pytest.approx(190 + 1000 + 0.05 * (2 * alis[1] + 3 * alis[2] + 4 * alis[3]))


def test_net_elle(w, taban):
    """Tabana bir sezonluk (200 TL) ve bir devamlı satış (150 TL) eklenirse net = 200 + (150 − alış)."""
    olay = sb.OLAYLAR["M037"]
    b = taban.kosu(olay, w)
    sez = w.optionlar["sezonluk"].to_numpy(dtype=bool)[w.hucre_option]
    c1, c2 = int(np.flatnonzero(sez)[0]), int(np.flatnonzero(~sez)[0])
    ek = pd.DataFrame({"gun": [b.bas] * 2, "hucre": [c1, c2], "adet": [1, 1], "tutar": [200.0, 150.0]})
    k = dataclasses.replace(b, ad="elle", tablo={**b.tablo, "satis": pd.concat([b.tablo["satis"], ek])})
    r = ol.olc(taban, k, w, olay)
    alis = float(w.urunler["alis_fiyati"].iloc[w.hucre_sku[c2]])
    assert r["d_sez_ciro"] == pytest.approx(200) and r["d_dev_kar"] == pytest.approx(150 - alis)
    assert r["net_orta"] == pytest.approx(350 - alis)


def test_karardan_once_ayrilan_kosu_gecersiz(w, taban):
    olay = sb.OLAYLAR["M037"]
    with pytest.raises(RuntimeError, match="karardan önce"):
        ol.korunum(taban, dataclasses.replace(taban.kosu(olay, w), onceki="x"), w, olay)


def _kollar(w, magaza):
    olay = sb.OLAYLAR[magaza]
    m = sim.magaza_indisi(w, magaza)
    if olay.tur == "acilis":
        r = Rezerv(m, sim.karar_gunu(w, olay))
        return {"benzer_depo": {"acilis": BenzerDepo()}, "rezerv": {"acilis": r, "replenishment": r.replenishment},
                "kural": {"acilis": Kural(rota_esigi=5)}, "opt": {"acilis": Opt()}}
    return {"kes": {"replenishment": Replenishment("kes", m), "kapanis": lumoda_kapanis},
            "azalt_dagit": {"replenishment": Replenishment("azalt", m), "kapanis": Dagit(rota_esigi=5)},
            "azalt_opt": {"replenishment": Replenishment("azalt", m), "kapanis": DagitOpt()}}


@pytest.mark.parametrize("magaza", ["M037", "M006"])
def test_kollar_korunumdan_gecer(w, taban, kok, magaza):
    olay = sb.OLAYLAR[magaza]
    r = {ad: ol.olc(taban, sim.kol(taban, olay, ad, y, kok), w, olay) for ad, y in _kollar(w, magaza).items()}
    ref = sim.kol(taban, olay, "lumoda_kendisi", {"kapanis": lumoda_kapanis}, kok)
    varlik = ol.sezonluk_varlik(ref, w)
    assert {x["varlik"] for x in r.values()} == {varlik}           # aynı mal
    assert len({x["talep_sez"] for x in r.values()}) == 1          # aynı müşteri
    assert ol.olc(taban, ref, w, olay)["net_orta"] == 0

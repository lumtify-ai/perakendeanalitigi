"""Yan ölçüler: satırların koridorlara dağılımı ve gözlere dolum yürüyüşü."""

import pandas as pd
import pytest

from yerlesim_opt import yan

GUN = pd.Timedelta(1, "D")
BAS, BIT = pd.Timestamp("2023-09-04"), pd.Timestamp("2023-09-10")


@pytest.fixture(scope="module")
def lok(oyuncak):
    return oyuncak.tablolar["depo_lokasyon"]


def test_koridor_payi_elle():
    satir = pd.Series({"T01-01-1-1": 10, "T01-26-4-2": 30, "T02-01-1-1": 20, "T11-01-1-1": 25, "T16-01-1-1": 15})
    assert yan.koridor_payi(satir) == {"en_yogun": pytest.approx(0.40), "en_yogun_uc": pytest.approx(0.85)}
    assert yan.koridor_payi(satir.rename(index=str).set_axis(pd.CategoricalIndex(satir.index))) == yan.koridor_payi(satir)


def test_koridor_payi_tablonun_koridoru(lok):
    """Gözün kimliğinden okunan koridor, tablonun `koridor` sütunudur."""
    t = lok[lok.bolge == "toplama"]
    satir = pd.Series(range(len(t)), index=t.lokasyon_id.to_numpy())
    k = satir.groupby(t.koridor.to_numpy()).sum().sort_values(ascending=False) / satir.sum()
    assert yan.koridor_payi(satir) == {"en_yogun": pytest.approx(k.iloc[0]), "en_yogun_uc": pytest.approx(k.iloc[:3].sum())}


def _hacim(*satirlar):
    return pd.DataFrame(satirlar, columns=["urun_id", "tarih", "hacim_dm3"])


@pytest.fixture(scope="module")
def d():
    """`p` 6 Eylül'de sondaki göze taşınır; `q` 6 Eylül'de çıkar."""
    ara = BAS + 2 * GUN
    return pd.DataFrame([("p", BAS, ara - GUN, "T01-01-1-1"), ("p", ara, BIT, "T16-26-1-1"), ("q", BAS, ara - GUN, "T16-26-1-1")],
                        columns=["urun_id", "gecerli_bas", "gecerli_bit", "lokasyon_id"])


# rezervin ortası (69; 18,2): (1,5; 0,7)'ye ön geçitten 67,5 + 18,9 m, (46,5; 35,7)'ye arka geçitten 22,5 + 18,9 m
YAKIN_KM, UZAK_KM = 2 * 41.4 / 1000, 2 * 86.4 / 1000


def test_dolum_elle(d, lok):
    """280 dm³'e kadar dolum yok; 841 dm³ üç dolum. Göz o günün gözüdür."""
    h = _hacim(("p", BAS, 280.0), ("p", BAS + GUN, 280.5), ("p", BAS + 2 * GUN, 841.0), ("q", BAS, 0.0))
    assert yan.dolum(d, h, lok) == {"dolum": 4, "km": pytest.approx(UZAK_KM + 3 * YAKIN_KM)}
    assert yan.dolum(d, h.iloc[[2, 0, 3, 1]], lok) == yan.dolum(d, h, lok)


def test_dolum_kayan_nokta_gurultusu(d, lok):
    """Toplamı 280'i yalnız yuvarlama hatası kadar aşan gün dolum istemez."""
    assert yan.dolum(d, _hacim(("p", BAS, 280.0 + 1e-10)), lok) == {"dolum": 0, "km": 0.0}


def test_dolum_cikan_urun(d, lok):
    """Çıkış gecesi düşüp ertesi gün toplanan sipariş eski gözden; daha sonrası hatadır."""
    assert yan.dolum(d, _hacim(("q", BAS + 2 * GUN, 300.0)), lok) == {"dolum": 1, "km": pytest.approx(YAKIN_KM)}
    for urun, gun in (("q", BAS + 3 * GUN), ("p", BAS - GUN), ("yok", BAS)):
        with pytest.raises(ValueError, match="gözü olmayan"):
            yan.dolum(d, _hacim((urun, gun, 300.0)), lok)


def test_dolum_yinelenen_urun_gun(d, lok):
    """Bölünmüş ürün-gün dolumu eksik sayardı: her satır kendi gözünü dolu bulur."""
    h = _hacim(("p", BAS, 200.0), ("p", BAS + GUN, 200.0), ("p", BAS, 200.0))
    with pytest.raises(ValueError, match="birden çok satırı olan ürün-gün.*p"):
        yan.dolum(d, h, lok)

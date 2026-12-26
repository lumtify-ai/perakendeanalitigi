"""Yazıların ayrıntıları: aynı paranın dilimlere, şehirlere ve sefere bölünüşü."""

import json

import numpy as np
import pandas as pd
import pytest

from ag_opt import altyapi, ayrinti, olcu, tasima
from oyuncak import GUNLER
from perakende_veri.lojistik.olc import ag_olc

YIL = 365 / 14


@pytest.fixture(scope="module")
def d(oyuncak):
    return ayrinti.kur(oyuncak, GUNLER)


@pytest.fixture(scope="module")
def olcumler(oyuncak):
    return {ad: olcu.olc(olcu.Kol(ad, ("GEBZE",), k), oyuncak, 0, GUNLER) for ad, k in (
        ("A0", tasima.lumoda), ("A2", tasima.yuke_gore(oyuncak.tablolar)), ("hep", tasima.secilen(frozenset())))}


def test_toplamlar(d, olcumler):
    """Şehirler son ayağın, dilimler malın ve bütün kamyonların parasının tamamıdır."""
    s = pd.DataFrame(d["sehir"])
    for ad in ("A0", "A2"):
        assert s[f"{ad.lower()}_tl"].sum() == pytest.approx(olcumler[ad].ozet["yillik_son_ayak_tl"])
        assert d["kamyon"][ad]["tl"] == pytest.approx(olcumler[ad].ozet["donem_kamyon_tl"] * YIL)
    dilim = pd.DataFrame(d["dilim"]).dropna(subset="kamyon_tl_palet")
    assert dilim.palet.sum() == pytest.approx(s.palet.sum()) == pytest.approx(olcumler["A0"].magaza.palet.sum() * YIL)
    assert (dilim.kamyon_tl_palet * dilim.palet).sum() == pytest.approx(olcumler["hep"].ozet["yillik_son_ayak_tl"])
    # tarifenin kendisi: dilimin palet bedeli tek sayıdır
    assert dilim.parsiyel_tl_palet.tolist() == [900, 1500, 2200, 3000, 3800]


def test_yeni_gecen_mal(d, olcumler, oyuncak):
    """Yeni geçen mal yalnız 830 km'den yakındakidir: uzaktaki zaten parsiyeldi, tarife başabaşına girmez. A0'dan A2'ye bütün
    fark yeni geçen ve kamyona dönen malın bedelidir."""
    y = d["yeni_parsiyel"]
    with tasima.uygula(tasima.yuke_gore(oyuncak.tablolar)):
        p = ag_olc(["GEBZE"], oyuncak, 0, None, GUNLER).rota.parsiyel
    assert (p.km > 830).any()
    yakin = p[p.km <= 830]
    assert (y["yeni"]["palet"], y["yeni"]["a2_tl"]) == (pytest.approx(yakin.palet.sum() * YIL), pytest.approx(yakin.tl.sum() * YIL))
    fark = sum(y[k]["a0_tl"] - y[k]["a2_tl"] for k in ("yeni", "donen"))
    assert fark == pytest.approx(olcumler["A0"].ozet["yillik_son_ayak_tl"] - olcumler["A2"].ozet["yillik_son_ayak_tl"])
    assert y["yeni"]["palet"] > 0 and y["yeni"]["a2_tl"] < y["yeni"]["a0_tl"]


def test_sefer_ve_arac_gunu(d, oyuncak):
    """Araç günü elle: çıkıştan dönüşe dokunulan takvim günleri. Ortanca sefer gerçek bir seferdir."""
    with tasima.uygula(tasima.lumoda):
        o = ag_olc(["GEBZE"], oyuncak, 0, None, GUNLER).rota
    gunler = [{(x.tarih + pd.Timedelta(dk, "min")).normalize() for dk in np.arange(x.cikis_dk, x.donus_dk, 1)} for x in o.sefer.itertuples()]
    k = d["kamyon"]["A0"]
    assert k["sefer_hafta"] == len(o.sefer) / 2 and k["arac_gun_hafta"] == sum(map(len, gunler)) / 2
    assert k["en_cok"] == pd.Series([g for x in gunler for g in x]).value_counts().max()
    assert sum(x["sefer_hafta"] for x in k["tip"].values()) == k["sefer_hafta"]
    ankara = next(x for x in d["sehir"] if x["sehir"] == "Ankara")
    # Ankara'nın yükleri, küçükten: 2, 6 (4 + 2), 7 (bölünenin sonu 4 + 3), 18, 18; ortadaki 7
    assert ankara["ortanca_sefer"]["palet"] == 7 and ankara["sefer"] == pytest.approx(5 * YIL)
    s = o.sefer.merge(o.durak.drop_duplicates(["tarih", "rota_no"])[["tarih", "rota_no", "hedef"]])
    assert ankara["ortanca_sefer"]["kamyon_tl"] in s.tl[s.hedef.isin(["M004", "M005"])].tolist()


def test_json(d):
    json.dumps(altyapi.temiz(d), allow_nan=False)

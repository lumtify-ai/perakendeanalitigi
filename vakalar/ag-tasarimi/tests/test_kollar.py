"""Kolların listesi, işçide kurulması, "geriye bakınca" kontrolü ve kuralın gördüğü tarife."""

import numpy as np
import pandas as pd
import pytest

from ag_opt import atama, girdi, isler, kollar, olcu, tasima
from ag_opt import sabitler as s
from ag_opt.altyapi import oku_json
from ag_opt.isler import AgIsi
from oyuncak import GUNLER
from perakende_veri.lojistik.olc import ag_olc

HEPSI = kollar.MERDIVEN | kollar.KONTROL
PENCERE = (str(GUNLER[0].date()), str(GUNLER[-1].date()))


def _olc(oyuncak, ad, yol=0, **ek):
    t = HEPSI[ad]
    is_ = AgIsi(t, yol, sinir=350 if t.kural == "sinir" else None, **ek)
    v = kollar.veri_hazirla(t, oyuncak, is_.tarife, is_.hacim)
    return olcu.olc(kollar.kur(t, v, yol, GUNLER, is_.sinir, is_.atama), v, yol, GUNLER), v


def test_listeler():
    assert list(kollar.MERDIVEN) == ["A0", "A1", "A2", *(f"A{i}_{a}" for i in (3, 4, 5, 6) for a in ("hiz", "maliyet"))]
    assert list(kollar.KONTROL) == [*(f"A{i}x_{a}" for i in (3, 4, 5, 6) for a in ("hiz", "maliyet")),
                                    "coklu_IA", "coklu_ID", "coklu_AD", "coklu_uc", "geriye"]
    assert kollar.ADAYLAR == ("A2", *list(kollar.MERDIVEN)[3:])
    assert all(t.ad == ad and t.tesis[0] == "GEBZE" for ad, t in HEPSI.items())
    assert {ad for ad, t in HEPSI.items() if t.aktarma} == {"A4_hiz", "A4_maliyet", "A4x_hiz", "A4x_maliyet"}
    assert {t.kural for ad, t in HEPSI.items() if "x_" in ad} == {"lumoda"}
    assert HEPSI["coklu_uc"].tesis == ("GEBZE", "IZMIR", "ANKARA", "ADANA") and HEPSI["coklu_uc"].atama == "hiz"


def test_kur(oyuncak):
    """İsimden kurulan kol, elle kurulanın aynısını ölçer."""
    acik, v = ("GEBZE", "ANKARA"), girdi.aktarma_ankara(oyuncak)
    beklenen = olcu.olc(olcu.Kol("A4_hiz", acik, tasima.yuke_gore(v.tablolar), atama.hiz(acik, v)), v, 0, GUNLER)
    o, _ = _olc(oyuncak, "A4_hiz")
    assert o.ozet == beklenen.ozet and set(o.tesis.tur) == {"depo", "aktarma"}
    o, _ = _olc(oyuncak, "A6x_maliyet", atama=(("M008", "ADANA"),))
    m = o.magaza.set_index("magaza_id").tesis_id
    assert m["M008"] == "ADANA"
    with pytest.raises(ValueError, match="atama"):
        _olc(oyuncak, "A6_maliyet")
    with pytest.raises(ValueError, match="sınır"):
        kollar.kur(HEPSI["A1"], oyuncak, 0, GUNLER)


def test_tarife_kurala_da_gecer(oyuncak):
    """Tarife ve hacim duyarlılığında kural, ölçülen verinin tarifesini görür: pahalı parsiyelde daha az mal parsiyele gider."""
    ucuz, pahali = (_olc(oyuncak, "A2", tarife=k)[0].ozet for k in (1, 3))
    assert pahali["parsiyel_teslimat"] < ucuz["parsiyel_teslimat"]
    v = girdi.tarife(oyuncak, 3)
    dogru = olcu.olc(olcu.Kol("A2", ("GEBZE",), tasima.yuke_gore(v.tablolar)), v, 0, GUNLER).ozet
    eski = olcu.olc(olcu.Kol("A2", ("GEBZE",), tasima.yuke_gore(oyuncak.tablolar)), v, 0, GUNLER).ozet
    assert pahali == dogru and pahali["yillik_tl"] < eski["yillik_tl"]
    buyuk = _olc(oyuncak, "A2", hacim=3)[0]
    v = girdi.hacim(oyuncak, 3)
    assert buyuk.ozet == olcu.olc(olcu.Kol("A2", ("GEBZE",), tasima.yuke_gore(v.tablolar)), v, 0, GUNLER).ozet


@pytest.mark.parametrize("yol", [0, 3, 9])
def test_geriye_a2den_pahali_degil(oyuncak, yol):
    """Ölçülen bedelle seçen kol, planlanan bedelle seçenden pahalı değildir; seçtiği teslimatların hepsi, yalnız onlar
    parsiyele gider."""
    geriye, a2 = (_olc(oyuncak, ad, yol)[0].ozet for ad in ("geriye", "A2"))
    assert geriye["yillik_tl"] <= a2["yillik_tl"] + 1e-6
    secim = kollar.geriye_secimi(oyuncak, yol, GUNLER)
    assert 0 < len(secim) == geriye["parsiyel_teslimat"] < geriye["teslimat"]


def test_geriye_elle(oyuncak):
    """Her sefer için: ölçülen kamyon bedeli ile malın parsiyel bedeli; bölünmüş teslimatın seferleri birlikte."""
    with tasima.uygula(tasima.secilen(frozenset())):
        o = ag_olc(["GEBZE"], oyuncak, 3, None, GUNLER).rota
    km = oyuncak.tablolar["mesafe"].query("kaynak == 'DEPO'").set_index("hedef").km
    tarife = oyuncak.tablolar["parsiyel_tarife"]
    d = o.durak.assign(ptl=lambda x: x.palet * tarife.palet_tl.to_numpy()[
        np.searchsorted(tarife.km_ust.to_numpy(), x.hedef.map(km))])
    bolunen = set(d.teslimat_id[d.duplicated("teslimat_id")])
    assert len(bolunen) == 2  # Ankara'nın 40, Adana'nın 22 paleti; bir seferde ikisi birden yok
    gruplar = {}
    for x in o.sefer.itertuples():
        mal = d[(d.tarih == x.tarih) & (d.rota_no == x.rota_no)]
        ortak = sorted(set(mal.teslimat_id) & bolunen) or [(x.tarih, x.rota_no)]
        gruplar.setdefault(ortak[0], []).append((x.tl, mal.ptl.sum(), set(mal.teslimat_id)))
    beklenen = set().union(*(m for g in gruplar.values() if sum(p for _, p, _ in g) < sum(k for k, _, _ in g) for _, _, m in g))
    assert kollar.geriye_secimi(oyuncak, 3, GUNLER) == beklenen


def test_ag_isi_dosyasi(oyuncak, tmp_path):
    """İşin dosyası geçerli JSON'dur (NaN, sonsuz yok) ve ölçümü geri verir; pencere dışındaki teslimat işe ulaşmaz."""
    is_ = AgIsi(HEPSI["A3_hiz"], 2)
    isler.ag_isi(lambda: oyuncak, PENCERE, is_, tmp_path / "x.json")
    metin = (tmp_path / "x.json").read_text(encoding="utf-8")
    assert "NaN" not in metin and "Infinity" not in metin
    o = isler.oku_olcum(tmp_path / "x.json")
    asil, _ = _olc(oyuncak, "A3_hiz", 2)
    assert o.ozet == asil.ozet
    pd.testing.assert_frame_equal(o.magaza, asil.magaza, check_dtype=False)
    assert isler.pencere_verisi(lambda: oyuncak, PENCERE).tablolar["teslimat"].tarih.max() <= GUNLER[-1]


def test_is_adlari():
    """Dosya adı işin sayıyı değiştiren bütün girdilerini taşır."""
    a, b = (HEPSI[ad] for ad in ("A1", "A6_maliyet"))
    adlar = [x.dosya for x in (AgIsi(a, 0, sinir=350), AgIsi(a, 1, sinir=350), AgIsi(a, 0, sinir=450), AgIsi(b, 0, atama=(("M1", "ADANA"),)),
                               AgIsi(b, 0, atama=(("M1", "GEBZE"),)), AgIsi(b, 0, atama=(("M1", "GEBZE"),), tarife=1.25),
                               AgIsi(b, 0, atama=(("M1", "GEBZE"),), hacim=2))]
    assert len(set(adlar)) == len(adlar)
    assert AgIsi(a, 0, sinir=350, tarife=1.0).dosya == adlar[0]


def test_atama_isi(oyuncak, tmp_path):
    isler.atama_isi(lambda: oyuncak, PENCERE, HEPSI["A6_maliyet"], tmp_path / "a.json")
    d = oku_json(tmp_path / "a.json")
    acik = ("GEBZE", "ADANA")
    assert d["atama"] == atama.maliyet(acik, oyuncak, tasima.yuke_gore(oyuncak.tablolar), GUNLER)
    assert d["acilir"] and d["sehirler"] == {"ADANA": ["Adana"]}
    assert d["teslimatsiz_magaza"] == ["M009", "M010"] and d["gebzeye_dusen_sehir"] == ["Bursa", "İzmir"]
    assert s.YOLLAR == tuple(range(10))

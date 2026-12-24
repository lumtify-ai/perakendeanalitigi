"""Parça ölçümü: iki toplama yöntemi, uygulanan yerleşimle; Y0 yan vakanın saklanan ölçümünün kendisidir."""

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from oyuncak import PENCERE, SINIR

import toplama_opt
from toplama_opt import olcu
from toplama_opt import parca as tparca
from toplama_opt.ayar import Ayar
from yerlesim_opt import dizilis, parca
from yerlesim_opt import sabitler as s

GUN = pd.Timedelta(1, "D")
YAN_CIKTI = Path(toplama_opt.__file__).resolve().parents[1] / "cikti"
SAKLANAN = {"T": "K0", "D": "dolu_yalin"}


def _parca(bas, bit, pencere=PENCERE):
    return tparca.Parca(*map(pd.Timestamp, (bas, bit)), tuple(map(pd.Timestamp, pencere)))


def _karistir(d, gun, tohum=5):
    """`gun`'den başlayarak o günün gözlerinin rastgele yeniden dağıtıldığı yerleşim."""
    ic = ((d.gecerli_bas < gun) & (d.gecerli_bit >= gun)).to_numpy()
    yeni = d[ic].assign(gecerli_bas=gun, lokasyon_id=np.random.default_rng(tohum).permutation(d.lokasyon_id[ic]))
    return pd.concat([d[~ic], d[ic].assign(gecerli_bit=gun - GUN), yeni], ignore_index=True)


def test_yontem_kolu():
    assert [(k.ad, a) for k, a in map(parca.yontem_kolu, s.YONTEMLER)] == [("K0", Ayar()), ("dolu_yalin", s.D_AYAR)]
    with pytest.raises(ValueError, match="yöntem"):
        parca.yontem_kolu("K0")


@pytest.mark.parametrize("yontem", s.YONTEMLER)
def test_y0_yerlesim_uygulanmadan_ayni(oyuncak, yontem):
    """Lumoda'nın yerleşimiyle ölçüm, tabloya hiç dokunmadan ölçmekle birebir aynıdır; satırlar yayımlananlardır."""
    p, oku = _parca(*PENCERE), lambda bas, bit: oyuncak
    o = parca.olc_parca(p, dizilis.lumoda(oyuncak, PENCERE), yontem, (0, 2), oku)
    assert list(o) == ["plan", "satir", "satir_ozeti", "kirilim", "calisma"]
    veri, g = tparca.parca_girdisi(p, oku)
    plan = tparca.parca_plani(*parca.yontem_kolu(yontem), p, g, {})
    pv = tparca.plan_verisi(veri, plan, p, 10.0)
    assert o["plan"] == tparca.plan_ozeti(plan)
    assert o["kirilim"] == {y: olcu.ayrintili(plan, pv, y).kirilim for y in (0, 2)}
    assert list(o["calisma"]) == [0, 2] and o["calisma"][0]["sonra_saat"] >= 0
    assert (o["calisma"][0]["son_dalga"] is None) == (yontem == "T")  # yalnız D'nin turları serbest kalma anı taşır
    assert {a: o[a] for a in ("satir", "satir_ozeti")} == parca.parca_ozeti(p, oku)


@pytest.mark.parametrize("yontem", s.YONTEMLER)
def test_hafta_arasi_degisim_olculur(oyuncak, yontem):
    """Salı gecesi değişen yerleşimi motor kabul eder (yanlış gözden alınan gece siparişi `ValueError` verirdi);
    satırlar aynı kalır, yürüyüş değişir. Değişimden önceki günler etkilenmez."""
    oku = lambda bas, bit: oyuncak  # noqa: E731
    d = dizilis.lumoda(oyuncak, PENCERE)
    yeni = _karistir(d, SINIR + 2 * GUN)
    dizilis.denetle(yeni, oyuncak.tablolar["depo_lokasyon"])
    a, b = (parca.olc_parca(_parca(*PENCERE), x, yontem, (0,), oku) for x in (d, yeni))
    assert (a["satir"], a["satir_ozeti"]) == (b["satir"], b["satir_ozeti"]) and a["plan"] != b["plan"]
    assert a["kirilim"][0]["yurume_m"] != b["kirilim"][0]["yurume_m"]
    once = _parca(PENCERE[0], SINIR + GUN)
    assert parca.olc_parca(once, d, yontem, (0,), oku) == parca.olc_parca(once, yeni, yontem, (0,), oku)


@pytest.mark.parametrize("yontem", s.YONTEMLER)
def test_sezon_sinirinda_baslayan_pencere(oyuncak, yontem):
    """Kalibrasyon sınırda başlar: önceki gecenin siparişi ilk günün işidir, eski dönemin gözünden toplanır."""
    pencere = (SINIR, PENCERE[1])
    p, oku = _parca(*pencere, pencere), lambda bas, bit: oyuncak
    d = dizilis.lumoda(oyuncak, pencere)
    o = parca.olc_parca(p, d, yontem, (0,), oku)
    assert {a: o[a] for a in ("satir", "satir_ozeti")} == parca.parca_ozeti(p, oku)
    with pytest.raises(ValueError, match="yerleşimde gözü olmayan"):
        parca.olc_parca(p, d[d.gecerli_bas == SINIR], yontem, (0,), oku)


def test_yerlesim_pencere_sonunda_bitebilir(oyuncak):
    """Son günün gece siparişi pencerenin işi değildir: yerleşimin ertesi günü kapsaması gerekmez."""
    d = dizilis.lumoda(oyuncak, PENCERE)
    kirpik = d.assign(gecerli_bit=d.gecerli_bit.clip(upper=pd.Timestamp(PENCERE[1])))
    a, b = (parca.olc_parca(_parca(*PENCERE), x, "T", (0,), lambda bas, bit: oyuncak) for x in (d, kirpik))
    assert a == b


def test_cakisan_yerlesim_olculmez(oyuncak):
    """Aynı gün iki gözde görünen ürün ya da iki ürünlü göz ölçülmez; motor ikisini de sessizce ölçerdi."""
    d, lok = dizilis.lumoda(oyuncak, PENCERE), oyuncak.tablolar["depo_lokasyon"]
    bos = lok.lokasyon_id[(lok.bolge == "toplama") & ~lok.lokasyon_id.isin(d.lokasyon_id)].iloc[0]
    for ek, ileti in ((d[:1].assign(lokasyon_id=bos), "birden çok gözde"), (d[:1].assign(urun_id="YOK"), "birden çok ürün")):
        with pytest.raises(ValueError, match=ileti):
            parca.olc_parca(_parca(*PENCERE), pd.concat([d, ek]), "T", (0,), lambda bas, bit: oyuncak)


def test_parca_ozeti_toplanir(oyuncak):
    """Parçaların özetleri pencereninkine toplanır; önceki günün emirleri parçaya girmez."""
    oku = lambda bas, bit: oyuncak  # noqa: E731
    butun = parca.parca_ozeti(_parca(*PENCERE), oku)
    iki = [parca.parca_ozeti(_parca(*x), oku) for x in ((PENCERE[0], SINIR - GUN), (SINIR, PENCERE[1]))]
    assert sum(x["satir"] for x in iki) == butun["satir"] > 0
    assert sum(x["satir_ozeti"] for x in iki) % 2**64 == butun["satir_ozeti"] % 2**64


# --- Yan vakanın sonuçları ------------------------------------------------------------
def test_d_ayari_secilen_k5():
    y = YAN_CIKTI / "kalibrasyon.json"
    if not y.exists():
        pytest.skip(f"{y} yok")
    x = json.loads(y.read_text(encoding="utf-8"))["kollar"]["K5"]["ayar"]
    assert x.pop("kimlik") == s.D_AYAR.kimlik and Ayar(**x) == s.D_AYAR


def test_yayimlanan_saat_saklananin_medyani():
    """`YAYIMLANAN_SAAT`, saklanan manşet parçalarının yol toplamlarının medyanıdır."""
    for yontem, ad in SAKLANAN.items():
        dosyalar = sorted(YAN_CIKTI.glob(f"ayristir/*/manset/*/{ad}.json"))
        if not dosyalar:
            pytest.skip(f"{YAN_CIKTI}/ayristir altında {ad} yok")
        assert len(dosyalar) == 48, (f"{ad}: manşetin 48 parçası beklenirken {len(dosyalar)} dosya var "
                                     f"({YAN_CIKTI}/ayristir; birden çok sürüm klasörü ya da eksik parça)")
        k = [json.loads(y.read_text(encoding="utf-8"))["kirilim"] for y in dosyalar]
        saat = [sum(x[str(yol)]["toplayici_saat"] for x in k) for yol in s.YOLLAR]
        assert round(float(np.median(saat))) == s.YAYIMLANAN_SAAT[yontem]


@pytest.mark.veri
@pytest.mark.parametrize("yontem", s.YONTEMLER)
@pytest.mark.parametrize("ad", ["20240101", "20240801"])
def test_y0_iki_parca_yayimlananla_ayni(yayimlanan_yerlesim, ad, yontem):
    """Y0'ın T ve D ölçümü, yan vakanın saklanan parça ölçümünün kendisidir (beş yol): plan, satırlar, kırılım ve
    vardiya sonrası çalışma, birebir."""
    dosyalar = sorted(YAN_CIKTI.glob(f"ayristir/*/manset/{ad}/{SAKLANAN[yontem]}.json"))
    if not dosyalar:
        pytest.skip(f"{YAN_CIKTI}/ayristir altında {ad}/{SAKLANAN[yontem]} yok")
    p = next(x for x in tparca.parcalar(s.MANSET) if x.ad == ad)
    d = dizilis.lumoda(SimpleNamespace(tablolar={"yerlesim": yayimlanan_yerlesim}), s.MANSET)
    o = parca.olc_parca(p, d, yontem, s.YOLLAR, olcu.pencere_oku)
    assert {a: o[a] for a in ("satir", "satir_ozeti")} == parca.parca_ozeti(p, olcu.pencere_oku)
    json_hali = json.loads(json.dumps(o, default=lambda x: x.item()))
    assert set(json_hali["kirilim"]) == {str(y) for y in s.YOLLAR}
    for y in dosyalar:
        assert json_hali == json.loads(y.read_text(encoding="utf-8")), y
    if yontem == "T":  # aynı ölçüm merdivenin kendi dosyasında da durur; o dosyalar yoksa yalnız bu ek atlanır
        for y in YAN_CIKTI.glob(f"olcum/*/manset/{ad}/K0_{Ayar().kimlik}.json"):
            x = json.loads(y.read_text(encoding="utf-8"))
            assert x["plan"] == json_hali["plan"], y
            assert {yol: x["olcum"][f"{yol}|10.0"] for yol in s.YOLLAR} == {yol: json_hali["kirilim"][str(yol)] for yol in s.YOLLAR}, y

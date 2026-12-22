"""Ölçüm: pencere verisi, bekleme, sıkışıklık ayrıştırması ve geç koşulu."""

import numpy as np
import pandas as pd
import pytest
from conftest import IKI_HAFTA
from oyuncak import PENCERE

from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.gizli import gizli_gercek
from perakende_veri.lojistik.olc import toplama_olc
from perakende_veri.lojistik.toplama import vardiya_kadrosu
from toplama_opt import girdi, kollar, olcu
from toplama_opt.sabitler import AYIRMA_SN


@pytest.fixture(scope="module")
def k0(oyuncak):
    return kollar.k0_lumoda(girdi.kol_girdisi(oyuncak, *PENCERE))


@pytest.fixture(scope="module")
def pveri(oyuncak):
    return olcu.pencere_verisi(oyuncak, *PENCERE, AYIRMA_SN)


# --- Pencere verisi ------------------------------------------------------------------
def test_pencere_verisi(oyuncak, pveri):
    g = girdi.kol_girdisi(oyuncak, *PENCERE)
    t = pveri.tablolar
    assert pveri.tohum == oyuncak.tohum and list(pveri.gunler) == list(g.gunler)
    assert set(t["toplama_emri"].emir_id) == set(g.emir.emir_id)
    assert len(t["toplama_satiri"]) == len(g.satir)
    assert list(t["toplama_emri"].columns) == list(oyuncak.tablolar["toplama_emri"].columns)
    assert list(t["toplama_satiri"].columns) == list(oyuncak.tablolar["toplama_satiri"].columns)
    assert t["toplama_ayar"].ayirma_sn.tolist() == [AYIRMA_SN]
    assert "toplama_ayar" not in oyuncak.tablolar


def test_olc_pencerenin_her_gununu_olcer(oyuncak, k0, pveri):
    """Önceki günün gece siparişi içeride, son günün gecesi dışarıdadır; hiçbir satır ölçüm dışı kalmaz."""
    o = olcu.olc(k0, pveri, 0)
    assert o["gun"] == 4 and o["olculmeyen_satir"] == 0
    assert o["emir"] == len(pveri.tablolar["toplama_emri"]) and o["satir"] == len(k0)


def test_olc_eksik_ya_da_pencereden_kacan_isi_reddeder(k0, pveri):
    with pytest.raises(ValueError, match="eksik satir"):
        olcu.olc(k0[k0.tarih > PENCERE[0]], pveri, 0)
    son = (k0.tarih == PENCERE[1]) & (k0.emir_id.astype(str).str.startswith("O-"))
    kacan = k0.assign(tarih=k0.tarih.where(~son, k0.tarih + np.timedelta64(1, "D")))
    with pytest.raises(ValueError, match="olculmeyen gunde"):
        olcu.olc(kacan, pveri, 0)


def _ikili_plan(k0: pd.DataFrame) -> pd.DataFrame:
    """K0'ın art arda gelen tek turlu online siparişlerini ikişer birleştirir (elle kurulan grup)."""
    p = k0.astype({"emir_id": object, "zincir": object})
    parca = []
    for _, d in p.groupby("tarih"):
        d = d.copy()
        tek = d.groupby("emir_id").tur_no.nunique()
        uygun = d[d.emir_id.str.startswith("O-") & d.emir_id.map(tek).eq(1) & (d.emir_id != "O-F99999999")]
        turlar = uygun.tur_no.drop_duplicates().tolist()
        es = {b: a for a, b in zip(turlar[::2], turlar[1::2])}
        d["tur_no"] = d.tur_no.replace(es)
        d["zincir"] = d.groupby("tur_no").zincir.transform("first")
        d["sira"] = d.groupby("tur_no").cumcount() + 1
        parca.append(d)
    return pd.concat(parca, ignore_index=True)


def test_ayirma_lumodayi_degistirmez(oyuncak, k0):
    """Lumoda'nın turları tek emirlidir: ayırma süresi sonucu değiştirmez. Aynı süre gruplu bir
    planı uzatır (denetim: ayar gerçekten ölçüme ulaşıyor)."""
    sifir, cok = (olcu.pencere_verisi(oyuncak, *PENCERE, sn) for sn in (0.0, 60.0))
    assert olcu.olc(k0, sifir, 0) == olcu.olc(k0, cok, 0)
    ikili = _ikili_plan(k0)
    a, b = olcu.olc(ikili, sifir, 0), olcu.olc(ikili, cok, 0)
    assert a["tur"] < olcu.olc(k0, sifir, 0)["tur"]
    assert b["toplayici_saat"] > a["toplayici_saat"] + 1


# --- Bekleme --------------------------------------------------------------------------
def test_bekleme_saat():
    """Vardiya başı → ilk tur ve tur bitişi → sonraki tur; son turdan sonraki boşluk ve hiç tur
    almayan toplayıcı sayılmaz (R2). Turlar karışık sırada verilir, günler ayrıdır."""
    vardiya = pd.DataFrame({"haftanin_gunu": [0, 0, 1, 1], "vardiya": ["a", "b"] * 2, "bas_dk": [360, 840] * 2,
                            "bit_dk": [840, 1320] * 2, "kisi": [2, 1, 1, 1]})
    toplayici = pd.DataFrame({"toplayici_id": ["TP0", "TP1", "TP2"], "toplayici_no": [0, 1, 2]})
    pzt, sal = pd.Timestamp("2023-03-06"), pd.Timestamp("2023-03-07")
    tur = pd.DataFrame([
        (pzt, "TP0", 430.0, 500.0),   # 400'den sonra 30 dk
        (pzt, "TP2", 850.0, 860.0),   # vardiyası 840: 10 dk
        (pzt, "TP0", 365.0, 400.0),   # vardiya başı 360: 5 dk
        (pzt, "TP0", 500.0, 510.0),   # beklemeden
        (sal, "TP1", 900.0, 905.0),   # salı TP1 akşamcı (840): 60 dk
    ], columns=["tarih", "toplayici_id", "bas_dk", "bit_dk"])
    assert olcu.bekleme_saat(tur, vardiya, toplayici) == pytest.approx((30 + 10 + 5 + 60) / 60)


def test_olc_bekleme_ve_sikisiklik(oyuncak, k0, pveri):
    """`olc`'un üç eki tur tablosundan elle yeniden kurulur. Sıkışıksız saat ayrıca parçalardan
    (yürüme, arama, alma, hız) kurulan süreye eşittir: sıkışıklık çarpanı tam bir kez geri alınır."""
    yol = 2
    o = olcu.olc(k0, pveri, yol)
    ham = toplama_olc(k0, pveri, yol, gunler=pveri.gunler)
    assert {k: o[k] for k in ham.ozet} == ham.ozet
    assert set(o) - set(ham.ozet) == {"bekleme_saat", "ortalama_aktif", "sikisiksiz_saat"}

    tb, t = pveri.tablolar, ham.tur
    kadro = vardiya_kadrosu(tb["vardiya"], tb["toplayici"]).set_index(["haftanin_gunu", "toplayici_id"])
    bekleme = 0.0
    for (gun, p), d in t.groupby(["tarih", "toplayici_id"]):
        an = kadro.bas_dk[gun.dayofweek, p]
        for r in d.sort_values("bas_dk").itertuples():
            bekleme += r.bas_dk - an
            an = r.bit_dk
    assert o["bekleme_saat"] == pytest.approx(bekleme / 60) and bekleme > 0
    assert o["ortalama_aktif"] == pytest.approx(t.aktif_toplayici.mean()) and o["ortalama_aktif"] > 1

    gz = gizli_gercek(yol, pveri.tohum)
    gun_no = (t.tarih - ls.PENCERE[0]).dt.days.to_numpy()
    kisi = kadro.loc[list(zip(t.tarih.dt.dayofweek, t.toplayici_id))]
    hiz = gz.toplayici_hizi(gun_no, kisi.toplayici_no.to_numpy(), np.floor(t.bas_dk.to_numpy() - kisi.bas_dk.to_numpy()))
    s = k0.astype({"lokasyon_id": object}).merge(tb["depo_lokasyon"][["lokasyon_id", "lokasyon_no", "seviye"]])
    s["arama"] = gz.arama_sn(s.seviye, (s.tarih - ls.PENCERE[0]).dt.days, s.lokasyon_no)
    arama = t[["tarih", "tur_no"]].merge(s.groupby(["tarih", "tur_no"], as_index=False).arama.sum()).arama.to_numpy()
    sn = (t.yurume_m / ls.YURUME_HIZI + t.adet * ls.ADET_ALMA_SN) / hiz + arama
    assert o["sikisiksiz_saat"] == pytest.approx(sn.sum() / 3600)
    assert o["sikisiksiz_saat"] < o["toplayici_saat"]


# --- Koşul ----------------------------------------------------------------------------
def _ozet(magaza, online):
    return pd.DataFrame({"kesimi_kacan_magaza": magaza, "kesimi_kacan_online": online},
                        index=pd.RangeIndex(len(magaza), name="yol"))


def test_kosul_iki_tur_ayri():
    """Online fazlası mağaza azıyla kapanmaz (ve tersi); eşitlik geçer; her yol ayrı sınanır."""
    lumoda = _ozet([10, 10, 10], [50, 50, 50])
    yollar = (0, 1, 2)
    k = olcu.kosul(_ozet([10, 0, 9], [50, 50, 49]), lumoda, yollar)
    assert k == olcu.Kosul(gecti=True, tutan_yol=3, asim_magaza={}, asim_online={})
    k = olcu.kosul(_ozet([0, 0, 0], [50, 51, 50]), lumoda, yollar)
    assert not k.gecti and k.tutan_yol == 2 and k.asim_online == {1: 1} and k.asim_magaza == {}
    k = olcu.kosul(_ozet([12, 0, 13], [0, 60, 55]), lumoda, yollar)
    assert not k.gecti and k.tutan_yol == 0
    assert k.asim_magaza == {0: 2, 2: 3} and k.asim_online == {1: 10, 2: 5}


def test_kosul_yollar_ayni_olmali():
    with pytest.raises(ValueError, match="yol"):
        olcu.kosul(_ozet([1], [1]), _ozet([1, 1], [1, 1]), (0, 1))
    with pytest.raises(ValueError, match="yol"):
        olcu.kosul(_ozet([], []), _ozet([], []), ())
    ters = _ozet([10, 20], [5, 5]).iloc[::-1]
    assert olcu.kosul(ters, _ozet([10, 20], [5, 5]), (0, 1)).gecti  # yola göre eşlenir, satır sırasına göre değil


def test_kosul_beklenen_yollar():
    """Varsayılan beş yoldur: iki tarafta da aynı yol eksikse koşul geçmiş sayılmaz."""
    bes, dort = _ozet([1] * 5, [1] * 5), _ozet([1] * 4, [1] * 4)
    assert olcu.kosul(bes, bes).tutan_yol == 5
    for kol, lumoda in ((dort, dort), (dort, bes), (bes, dort), (pd.concat([bes, bes]), bes)):
        with pytest.raises(ValueError, match="yol"):
            olcu.kosul(kol, lumoda)


@pytest.mark.parametrize("taraf", ["kol", "lumoda"])
@pytest.mark.parametrize("sutun", ["kesimi_kacan_magaza", "kesimi_kacan_online"])
def test_kosul_eksik_gec_sayisi(taraf, sutun):
    """Eksik geç sayısı `f > 0`'dan sessizce geçerdi; hata verir."""
    d = {"kol": _ozet([1] * 5, [1] * 5), "lumoda": _ozet([1] * 5, [1] * 5)}
    d[taraf] = d[taraf].astype(float)
    d[taraf].loc[3, sutun] = np.nan
    with pytest.raises(ValueError, match="eksik geç"):
        olcu.kosul(**d)


# --- TAM ------------------------------------------------------------------------------
@pytest.mark.veri
def test_k0_yayimlananla_ayni(iki_hafta):
    """TAM, 6–19 Mayıs 2024, yol 0: Lumoda'nın yayımlanan dünyadaki saati ve geç emirleri."""
    k0 = kollar.k0_lumoda(girdi.kol_girdisi(iki_hafta, *IKI_HAFTA))
    o = olcu.olc(k0, olcu.pencere_verisi(iki_hafta, *IKI_HAFTA, AYIRMA_SN), 0)
    assert o["gun"] == 14 and o["olculmeyen_satir"] == 0
    assert round(o["toplayici_saat"]) == 2462
    assert (o["kesimi_kacan_magaza"], o["kesimi_kacan_online"]) == (3, 47)
    y = pd.read_parquet(ls.CIKTI_DIZINI / "parquet" / "toplama_gerceklesen.parquet",
                        filters=[("tarih", ">=", pd.Timestamp(IKI_HAFTA[0])), ("tarih", "<=", pd.Timestamp(IKI_HAFTA[1]))])
    assert o["tur"] == len(y) and o["toplayici_saat"] == pytest.approx((y.bit_dk - y.bas_dk).sum() / 60)

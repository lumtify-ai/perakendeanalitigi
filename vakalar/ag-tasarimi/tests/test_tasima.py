"""Taşıma kuralları: motorla aynılık, elle hesaplanan bedeller, bölünmüş teslimat, değişen motorun geri konması."""

import numpy as np
import pandas as pd
import pytest

from ag_opt import olcu, tasima
from oyuncak import EL_GUN, GUNLER, PAZARTESI1, el_tablolari, planla
from perakende_veri.lojistik import ag, rota
from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.gizli import gizli_gercek

LUMODA = rota.lumoda_rota_plani
KAYNAKLAR = ("DEPO", "ANKARA", "ADANA")


def _bedel(tablolar, plan=None, kaynak="DEPO"):
    """Bütün teslimatları kamyona koyan planın seferlerinin bedeli."""
    plan = planla(tasima.secilen(frozenset()), tablolar, kaynak=kaynak) if plan is None else plan
    return tasima.sefer_bedeli(plan, tablolar["teslimat"], tablolar, kaynak)


def _parsiyel(plan) -> set:
    return set(plan.teslimat_id[plan.arac_tipi == rota.PARSIYEL])


def _elle_plan(duraklar: list[str], tablolar) -> pd.DataFrame:
    """Verilen durak sırasıyla tek kamyonet seferi."""
    kimlik = tablolar["teslimat"].set_index("hedef").teslimat_id
    return pd.DataFrame({"tarih": EL_GUN, "rota_no": 0, "kaynak": "DEPO", "arac_tipi": "kamyonet",
                         "cikis_dk": [1080.0] + [np.nan] * (len(duraklar) - 1), "sira": range(1, len(duraklar) + 1),
                         "teslimat_id": kimlik[duraklar].to_numpy(), "pay": 1.0})


# --- Lumoda'nın kuralı ve sınır ---------------------------------------------------------

@pytest.mark.parametrize("kaynak", KAYNAKLAR)
def test_lumoda_kurali_motorla_ayni(oyuncak, kaynak):
    pd.testing.assert_frame_equal(planla(tasima.lumoda, oyuncak.tablolar, GUNLER, kaynak),
                                  planla(LUMODA, oyuncak.tablolar, GUNLER, kaynak))


@pytest.mark.parametrize("kaynak", KAYNAKLAR)
def test_sinir_830_lumoda(oyuncak, kaynak):
    assert ls.PARSIYEL_ESIK_KM == 830
    pd.testing.assert_frame_equal(planla(tasima.sinir(830), oyuncak.tablolar, kaynak=kaynak),
                                  planla(LUMODA, oyuncak.tablolar, kaynak=kaynak))


def test_sinirdan_uzagi_parsiyel():
    t = el_tablolari({"A": 1, "B": 1, "C": 1})
    kimlik = t["teslimat"].set_index("hedef").teslimat_id
    assert _parsiyel(planla(tasima.sinir(500), t)) == {kimlik["C"]}  # B tam 500 km: sınırın kendisi kamyonla
    assert _parsiyel(planla(tasima.sinir(150), t)) == {kimlik["B"], kimlik["C"]}


# --- Seferin iki bedeli (elle) ---------------------------------------------------------------

def test_sefer_bedeli_elle():
    """A: 4 palet, kamyonet. 300 + 8,5 × 200 km + (120 + 120 + boşaltma 60) dk × 240 TL/sa = 3.200; parsiyel 4 × 900.
    B: 19 palet iki sefer. 18 palet kamyon: gidiş 460 dk + 45 mola, dönüş aynı, boşaltma 200: 700 + 17.000 + 6.050.
    Kalan 1 palet kamyonet: 445 + 445 + 30 dk: 300 + 8.500 + 3.680."""
    b = _bedel(el_tablolari({"A": 4, "B": 19}))
    assert list(b.columns) == ["tarih", "rota_no", "kamyon_tl", "parsiyel_tl", "grup"]
    np.testing.assert_allclose(b.kamyon_tl, [3_200, 23_750, 12_480])
    np.testing.assert_allclose(b.parsiyel_tl, [3_600, 39_600, 2_200])
    assert b.grup[1] == b.grup[2] != b.grup[0]


@pytest.mark.parametrize("duraklar, kamyon_tl", [
    # km 100 + 420 + 20 + dönüş 510; gidiş 500 dk + 45 mola, dönüş 420 + 45, boşaltma 100
    (["A", "B", "C"], 300 + 8.5 * 1_050 + 1_110 * 4),
    # km 500 + 420 + 430 + 510; gidiş 1.100 dk + 2 mola + 2 gece dinlenmesi, dönüş 420 + 45, boşaltma 100
    (["B", "A", "C"], 300 + 8.5 * 1_860 + 3_075 * 4),
])
def test_sefer_bedeli_cok_durakli(duraklar, kamyon_tl):
    """Birden çok şehre uğrayan sefer: km ve süre planın durak sırasını izler, parsiyel her teslimatın kendi uzaklığından."""
    t = el_tablolari({"A": 2, "B": 1, "C": 1})
    b = _bedel(t, _elle_plan(duraklar, t).iloc[::-1])  # satır sırası değil `sira` geçerlidir
    np.testing.assert_allclose(b.kamyon_tl, [kamyon_tl])
    np.testing.assert_allclose(b.parsiyel_tl, [2 * 900 + 2_200 + 2_200])


def test_sefer_bedeli_parsiyel_satiri_atlar():
    t = el_tablolari({"A": 2, "B": 1})
    p = planla(tasima.sinir(150), t)
    assert len(_bedel(t, p)) == 1 and len(p) == 2
    assert _bedel(t, planla(tasima.sinir(1), t)).empty


def test_teslimat_bedeli_paleti_paylasir():
    """Tek seferde A 2, B 1 palet: sefer bedeli 2'ye 1 bölünür; parsiyel teslimat kendi tarifesini öder."""
    t = el_tablolari({"A": 2, "B": 1, "C": 3})
    kimlik = t["teslimat"].set_index("hedef").teslimat_id
    sefer = _elle_plan(["A", "B"], t)
    par = pd.DataFrame({"tarih": EL_GUN, "rota_no": -1, "kaynak": "DEPO", "arac_tipi": rota.PARSIYEL, "cikis_dk": np.nan,
                        "sira": 0, "teslimat_id": [kimlik["C"]], "pay": 1.0})
    tl = tasima.teslimat_bedeli(pd.concat([sefer, par]), t["teslimat"], t, "DEPO")
    kamyon = _bedel(t, sefer).kamyon_tl[0]
    np.testing.assert_allclose(tl[kimlik[["A", "B", "C"]]], [kamyon * 2 / 3, kamyon / 3, 3 * 2_200])


# --- Yüke göre ----------------------------------------------------------------------------

def test_ucuz_olan_secilir():
    """A'ya kamyon 3.200, parsiyel 3.600: kamyon. B'ye kamyon 12.480, parsiyel 2.200: parsiyel."""
    t = el_tablolari({"A": 4, "B": 1})
    p = planla(tasima.yuke_gore(t), t)
    assert dict(zip(p.teslimat_id.map(t["teslimat"].set_index("teslimat_id").hedef), p.arac_tipi)) == {
        "A": "kamyonet", "B": rota.PARSIYEL}


def test_yuk_degisince_karar_degisir():
    """Aynı mağaza, 4 yerine 3 palet: kamyon 3.160, parsiyel 2.700."""
    for palet, parsiyel in ((4, 0), (3, 1)):
        t = el_tablolari({"A": palet})
        assert len(_parsiyel(planla(tasima.yuke_gore(t), t))) == parsiyel


def test_tesisin_kendi_uzakligi():
    """B Gebze'den 500, Ankara'dan 10 km: aynı 1 palet Gebze'den parsiyel (2.200), Ankara'dan kamyonla (750 < 900)."""
    t = el_tablolari({"B": 1})
    np.testing.assert_allclose(_bedel(t, kaynak="ANKARA").kamyon_tl, [750])
    kural = tasima.yuke_gore(t)
    assert _parsiyel(planla(kural, t)) and not _parsiyel(planla(kural, t, kaynak="ANKARA"))


@pytest.mark.parametrize("fark, parsiyel", [(0, 0), (-1e-6, 1)])
def test_esitlikte_kamyon(fark, parsiyel):
    t = el_tablolari({"B": 1})
    esit = _bedel(t).kamyon_tl[0]
    t["parsiyel_tarife"] = pd.DataFrame({"km_alt": [0.0], "km_ust": [np.inf], "palet_tl": [esit + fark]})
    assert len(_parsiyel(planla(tasima.yuke_gore(t), t))) == parsiyel


@pytest.mark.parametrize("carpan, parsiyel", [(1.0, False), (0.7, True)])
def test_bolunen_teslimat_birlikte(carpan, parsiyel):
    """19 palet iki seferde: 23.750 + 12.480 kamyon. Tarifeyle 41.800: ikinci sefer tek başına parsiyeli seçerdi (2.200),
    grup kamyonda kalır. 0,7 tarifeyle 29.260: ilk sefer tek başına kamyonu seçerdi (27.720), grup parsiyele geçer."""
    t = el_tablolari({"B": 19})
    t["parsiyel_tarife"] = t["parsiyel_tarife"].assign(palet_tl=lambda x: x.palet_tl * carpan)
    p = planla(tasima.yuke_gore(t), t)
    if parsiyel:
        assert p[["arac_tipi", "rota_no", "sira", "pay"]].values.tolist() == [[rota.PARSIYEL, -1, 0, 1.0]]
        assert p.cikis_dk.isna().all()
    else:
        assert (p.arac_tipi != rota.PARSIYEL).all() and p.pay.tolist() == [18 / 19, 1 / 19]


def test_grup_yol_arkadasini_da_tasir():
    """B'nin son parçası C ile aynı araçta: iki sefer bir grup, üç teslimat satırı birlikte karara girer."""
    t = el_tablolari({"B": 19, "C": 2})
    b = _bedel(t)
    assert len(b) == 2 and b.grup.nunique() == 1
    np.testing.assert_allclose(b.kamyon_tl[1], 300 + 8.5 * 1_030 + 1_020 * 4)
    t["parsiyel_tarife"] = t["parsiyel_tarife"].assign(palet_tl=lambda x: x.palet_tl * 0.7)
    p = planla(tasima.yuke_gore(t), t)
    assert (p.arac_tipi == rota.PARSIYEL).all() and len(p) == 2


# --- Bütün kurallar --------------------------------------------------------------------------

def _kurallar(veri):
    return {"lumoda": tasima.lumoda, "sinir": tasima.sinir(350), "yuk": tasima.yuke_gore(veri.tablolar),
            "hep_kamyon": tasima.secilen(frozenset()),
            "hep_parsiyel": tasima.secilen(frozenset(veri.tablolar["teslimat"].teslimat_id))}


@pytest.mark.parametrize("kaynak", KAYNAKLAR)
@pytest.mark.parametrize("ad", ["lumoda", "sinir", "yuk", "hep_kamyon", "hep_parsiyel"])
def test_her_teslimat_bir_kez(oyuncak, ad, kaynak):
    """Her teslimatın payları 1 eder, parsiyel tek satırdır ve motorun plan denetimi geçer."""
    t = oyuncak.tablolar
    p = planla(_kurallar(oyuncak)[ad], t, GUNLER, kaynak)
    assert p.dtypes.equals(planla(LUMODA, t, GUNLER, kaynak).dtypes)
    beklenen = t["teslimat"][t["teslimat"].tarih.isin(GUNLER)]
    pay = p.groupby("teslimat_id").pay.sum()
    assert set(pay.index) == set(beklenen.teslimat_id)
    np.testing.assert_allclose(pay, 1)
    assert not p[p.arac_tipi == rota.PARSIYEL].duplicated("teslimat_id").any()
    o = rota.rota_olc_cekirdek(p, t, gizli_gercek(0), kaynaklar=[kaynak])
    assert o.durak.palet.sum() + o.parsiyel.palet.sum() == pytest.approx(beklenen.palet.sum())


def test_pahaliyi_cevir_parsiyel_satirli_plani_da_alir():
    """Planda zaten parsiyel olan satır yerinde kalır; yalnız pahalı sefer çevrilir."""
    t = el_tablolari({"A": 4, "B": 1, "C": 1})
    kimlik = t["teslimat"].set_index("hedef").teslimat_id
    p = planla(tasima.sinir(500), t)  # C parsiyel, A ve B kamyonla
    assert _parsiyel(tasima.pahaliyi_cevir(p, t["teslimat"], t, "DEPO")) == {kimlik["B"], kimlik["C"]}


def test_oyuncak_iki_yolu_da_kullanir(oyuncak):
    """Oyuncakta yüke göre kural hem kamyon hem parsiyel seçer, bölünen teslimat gerçekten vardır."""
    p = planla(tasima.yuke_gore(oyuncak.tablolar), oyuncak.tablolar, GUNLER)
    assert 0 < len(_parsiyel(p)) < p.teslimat_id.nunique()
    hep = planla(tasima.secilen(frozenset()), oyuncak.tablolar, [PAZARTESI1])
    assert (hep.pay < 1).any() and (hep.arac_tipi != rota.PARSIYEL).all()


def test_secilen_yalniz_verileni_cevirir(oyuncak):
    t = oyuncak.tablolar
    hep = planla(tasima.secilen(frozenset()), t, GUNLER)
    ilk = hep[(hep.tarih == PAZARTESI1) & (hep.rota_no == 0)].teslimat_id
    p = planla(tasima.secilen(frozenset(ilk)), t, GUNLER)
    assert _parsiyel(p) == set(ilk)
    pd.testing.assert_frame_equal(p[p.arac_tipi != rota.PARSIYEL].reset_index(drop=True),
                                  hep[~hep.teslimat_id.isin(ilk)].reset_index(drop=True))


def test_secilen_yarim_seferi_reddeder():
    t = el_tablolari({"B": 1, "C": 1})  # tek sefer
    with pytest.raises(ValueError, match="yarım"):
        planla(tasima.secilen(frozenset(t["teslimat"].teslimat_id[:1])), t)


# --- Motorun geri konması ---------------------------------------------------------------------

def _motor_saglam() -> bool:
    return ag.lumoda_rota_plani is LUMODA and ls.PARSIYEL_ESIK_KM == 830


def test_uygula_degistirir_ve_geri_koyar(oyuncak):
    kural = tasima.sinir(350)
    with tasima.uygula(kural):
        assert ag.lumoda_rota_plani is kural
        planla(kural, oyuncak.tablolar)
        assert ls.PARSIYEL_ESIK_KM == 830  # eşik yalnız plan kurulurken değişir
    assert _motor_saglam()


def test_kural_hatada_geri_konur(oyuncak):
    def bozuk(*a, **k):
        raise RuntimeError("kural")

    with pytest.raises(RuntimeError, match="kural"):
        olcu.olc(olcu.Kol("bozuk", ("GEBZE",), bozuk), oyuncak, 0, GUNLER)
    assert _motor_saglam()
    eksik = oyuncak.tablolar | {"mesafe": oyuncak.tablolar["mesafe"].query("hedef != 'M001'")}
    for kural in (tasima.sinir(350), tasima.yuke_gore(oyuncak.tablolar), tasima.secilen(frozenset())):
        with pytest.raises(ValueError, match="mesafede yok"):
            planla(kural, eksik)
        assert _motor_saglam()

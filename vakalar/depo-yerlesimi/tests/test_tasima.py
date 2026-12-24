"""Taşıma sayımı: taşınan ürün, kapalı zincir, yürüyüş; gecelerin yerleşim tablosundan çıkarılması."""

import duckdb
import pandas as pd
import pytest
from oyuncak import CIKAN, GIREN, KALAN, ORTAK, PENCERE, SINIR

from perakende_veri.lojistik.depo import yurume_m
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI
from toplama_opt.girdi import is_gunu
from yerlesim_opt import dizilis, tasima
from yerlesim_opt import sabitler as s
from yerlesim_opt.tasima import Gece

GUN = pd.Timedelta(1, "D")
A, B, C, D, BOS = "T01-01-1-1", "T02-05-3-2", "T07-20-1-1", "T16-26-4-2", "T03-03-1-1"


@pytest.fixture(scope="module")
def lok(oyuncak):
    return oyuncak.tablolar["depo_lokasyon"]


@pytest.mark.parametrize("eski, yeni, malsiz, urun, zincir", [
    ({"p": A}, {"p": BOS}, (), 1, 0),
    ({"p": A, "q": B}, {"p": B, "q": BOS}, (), 2, 0),
    ({"p": A, "q": B}, {"p": B, "q": A}, (), 2, 1),
    ({"p": A, "q": B, "r": C}, {"p": B, "q": C, "r": A}, (), 3, 1),
    ({"p": A, "q": B, "r": C, "t": D}, {"p": B, "q": A, "r": D, "t": C}, (), 4, 2),
    ({"p": A, "q": B, "r": C, "t": D}, {"p": B, "q": A, "r": BOS, "t": C}, (), 4, 1),
    ({"p": A, "q": B}, {"p": B, "q": A}, ("q",), 1, 0),
    ({"p": A, "q": B, "r": C}, {"p": B, "q": C, "r": A}, ("r",), 2, 0),
    ({"p": A, "q": B}, {"p": A, "q": B}, (), 0, 0),
], ids=["bos_goz", "zincir_bosa", "takas", "uclu_dongu", "iki_takas", "takas_ve_acik_zincir", "malsizla_takas",
        "malsizla_uclu", "degisim_yok"])
def test_tasima_sayimi_zincirler(lok, eski, yeni, malsiz, urun, zincir):
    """Yürüyüş yalnız taşınan ürünlerin eski gözünden yenisinedir; kapalı zincir yürüyüş eklemez."""
    g = tasima.gece(pd.Series(eski), pd.Series(yeni), set(eski) - set(malsiz), lok)
    tasinan = [u for u in eski if eski[u] != yeni[u] and u not in malsiz]
    metre = yurume_m([eski[u] for u in tasinan], [yeni[u] for u in tasinan], lok).sum() if tasinan else 0
    assert (g.urun, g.zincir) == (urun, zincir) and g.yurume_m == pytest.approx(metre)


def test_yeni_ve_cikan_sayilmaz(lok):
    """Yeni ürünün ilk yerleşmesi taşıma değildir; çıkanın gözü boştur, zincir kapatmaz."""
    eski, yeni = pd.Series({"p": A, "cikan": B}), pd.Series({"yeni": A, "p": B})
    g = tasima.gece(eski, yeni, {"p", "cikan", "yeni"}, lok)
    assert (g.urun, g.zincir) == (1, 0)


def test_gece_sira_ve_kategorikten_bagimsiz(lok):
    eski, yeni = pd.Series({"p": A, "q": B, "r": C}), pd.Series({"r": BOS, "q": A, "p": B})
    beklenen = tasima.gece(eski, yeni, {"p", "q", "r"}, lok)
    assert (beklenen.urun, beklenen.zincir) == (3, 1)
    assert tasima.gece(eski[::-1].astype("category"), yeni.astype("category"), pd.Index(["r", "p", "q"]).to_numpy(), lok) == beklenen


def test_gece_bilinmeyen_goz(lok):
    with pytest.raises(ValueError, match="göz"):
        tasima.gece(pd.Series({"p": A}), pd.Series({"p": "T99-01-1-1"}), {"p"}, lok)


def test_malli_uc_gun():
    """Satırı `gun`'den önce görülmüş ya da lansmanı en çok 3 gün sonra olan ürünün malı depodadır."""
    ilk = pd.Series({"dun": SINIR - GUN, "bugun": SINIR, "gorulmus": SINIR - 30 * GUN})
    lansman = pd.Series({"dun": SINIR + 30 * GUN, "bugun": SINIR + 30 * GUN, "gorulmus": pd.NaT, "uc": SINIR + 3 * GUN,
                         "dort": SINIR + 4 * GUN, "eski": SINIR - 400 * GUN, "bilinmeyen": pd.NaT})
    assert set(tasima.malli(SINIR, ilk, lansman)) == {"dun", "gorulmus", "uc", "eski"}
    assert set(tasima.malli("2023-08-22", ilk, lansman)) == {"dun", "gorulmus", "uc", "eski", "bugun", "dort"}


def test_saat_elle():
    assert tasima.saat(Gece(2, 1, 36.0), dk=2) == pytest.approx(0.11)
    iki = pd.DataFrame({"urun": [2, 10], "zincir": [1, 0], "yurume_m": [36.0, 7200.0]})
    assert tasima.saat(iki) == pytest.approx(0.11 + 10 * s.TASIMA_DK / 60 + 2)
    assert tasima.saat(iki, dk=0) == pytest.approx(2.01)
    assert tasima.saat(iki.iloc[:0]) == 0


# --- Geceler -------------------------------------------------------------------------
@pytest.fixture(scope="module")
def mal():
    """Hepsinin malı depoda; `KALAN[3]`'ünki değil."""
    lansman = pd.Series(pd.Timestamp("2022-01-01"), index=KALAN + CIKAN + GIREN)
    lansman[KALAN[3]] = pd.Timestamp("2023-09-15")
    return pd.Series(dtype="datetime64[ns]"), lansman


def test_geceler_sezon_siniri(oyuncak, lok, mal):
    d = dizilis.lumoda(oyuncak, PENCERE)
    g = tasima.geceler(d, PENCERE, *mal, lok)
    eski, yeni = (d[d.gecerli_bas == b].set_index("urun_id").lokasyon_id for b in sorted(d.gecerli_bas.unique()))
    kalan = [u for u in KALAN if u != KALAN[3]]
    assert list(g.columns) == ["tarih", "urun", "zincir", "yurume_m", "gecis"]
    assert g.tarih.tolist() == [SINIR] and g.gecis.tolist() == [False]
    assert g.urun.item() == (eski[kalan] != yeni[kalan]).sum()
    assert g.yurume_m.item() == pytest.approx(yurume_m(eski[kalan], yeni[kalan], lok).sum())


def test_geceler_gecis_pencerenin_ilk_gunu(oyuncak, lok, mal):
    """Sezon sınırında başlayan pencerede sınırın gecesi geçiştir; değişim olmayan ilk gün satır vermez."""
    sinirda = (SINIR, "2023-08-24")
    g = tasima.geceler(dizilis.lumoda(oyuncak, sinirda), sinirda, *mal, lok)
    assert g.tarih.tolist() == [SINIR] and g.gecis.tolist() == [True]
    sonra = (SINIR + GUN, "2023-08-24")
    bos = tasima.geceler(dizilis.lumoda(oyuncak, sonra), sonra, *mal, lok)
    assert len(bos) == 0 and tasima.saat(bos) == 0


def test_geceler_arada_tasima(oyuncak, lok, mal):
    """Hafta arası tek ürünün taşınması bir gecedir; aralığın bölünmesi göz değişmedikçe gece değildir."""
    pencere, gun = (SINIR + GUN, "2023-08-24"), SINIR + 2 * GUN
    d = dizilis.lumoda(oyuncak, pencere)
    bos = lok.lokasyon_id[(lok.bolge == "toplama") & ~lok.lokasyon_id.isin(d.lokasyon_id)].iloc[0]
    bolunmus = pd.concat([d.assign(gecerli_bit=gun - GUN), d.assign(gecerli_bas=gun)], ignore_index=True)
    assert len(tasima.geceler(bolunmus, pencere, *mal, lok)) == 0
    bolunmus.loc[(bolunmus.urun_id == ORTAK) & (bolunmus.gecerli_bas == gun), "lokasyon_id"] = bos
    g = tasima.geceler(bolunmus, pencere, *mal, lok)
    assert g[["tarih", "urun", "zincir", "gecis"]].values.tolist() == [[gun, 1, 0, False]]


def test_geceler_onceki_gun_yoksa_hata(oyuncak, lok, mal):
    """Önceki günü olmayan tablo geçişi sessizce bedava yapardı."""
    d = dizilis.lumoda(oyuncak, PENCERE)
    with pytest.raises(ValueError, match="önceki gün"):
        tasima.geceler(d[d.gecerli_bas == SINIR], (SINIR, "2023-08-24"), *mal, lok)


# --- Yayımlanan katman ---------------------------------------------------------------------
@pytest.mark.veri
def test_lumoda_sezon_sinirlari(yayimlanan_yerlesim):
    """Lumoda altı sınırın her birinde kalan ürünlerin neredeyse hepsini taşır. Dizilişi hep aynı sırayladır
    (kategori, ürün kodu), kalan ürünler birbirini geçmez: kapalı zincir hiç yoktur. Malı gelmemiş kalan ürün de yoktur."""
    dizin = CIKTI_DIZINI / "parquet"
    emir = pd.read_parquet(dizin / "toplama_emri.parquet", columns=["emir_id", "tip", "tarih", "dusme_dk"])
    emir["gun"] = is_gunu(emir, pd.read_parquet(dizin / "vardiya.parquet"))
    with duckdb.connect() as b:
        b.register("emir", emir[["emir_id", "gun"]])
        ilk = b.execute("SELECT urun_id, min(gun) AS gun FROM read_parquet(?) JOIN emir USING (emir_id) GROUP BY urun_id",
                        [str(dizin / "toplama_satiri.parquet")]).df().set_index("urun_id").gun
    lansman = pd.read_parquet(CIKTI_DIZINI.parent / "v4" / "parquet" / "urun.parquet").set_index("urun_id").lansman_tarihi
    lok = pd.read_parquet(dizin / "depo_lokasyon.parquet")
    g = tasima.geceler(yayimlanan_yerlesim, ("2023-01-03", s.MANSET[1]), ilk, lansman, lok)
    assert dict(zip(g.tarih.astype(str), g.urun)) == {
        "2023-02-13": 1278, "2023-08-21": 1352, "2024-02-12": 1271, "2024-08-19": 1311, "2025-02-10": 1292, "2025-08-18": 1287}
    assert not g.zincir.any() and not g.gecis.any()
    assert g.yurume_m.iloc[:2].tolist() == pytest.approx([37361.4, 20911.4])
    hepsi_malli = pd.Series(pd.Timestamp("2022-01-01"), index=lansman.index)
    pd.testing.assert_frame_equal(tasima.geceler(yayimlanan_yerlesim, ("2023-01-03", s.MANSET[1]), ilk, hepsi_malli, lok), g)

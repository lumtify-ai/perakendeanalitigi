"""Gorev 7: Gebze depo modeli, yurume metrigi, Lumoda yerlesimi."""

import numpy as np
import pandas as pd
import pytest

from perakende_veri.lojistik import depo
from perakende_veri.lojistik.gizli import MAX_LOKASYON
from perakende_veri.lojistik.sabitler import PENCERE, TOPLAMA_KAPASITE_CARPANI


def test_bolge_tablosu():
    b = depo.depo_bolge_tablosu()
    assert set(b.bolge) == {"mal_kabul", "rezerv", "toplama", "iade_isleme",
                            "sevk_hazirlik", "rampa"}
    assert (b.x1 > b.x0).all() and (b.y1 > b.y0).all()


def test_lokasyon_yapisi(lokasyon):
    assert not lokasyon.lokasyon_id.duplicated().any()
    assert lokasyon.lokasyon_no.is_unique
    assert lokasyon.lokasyon_no.min() >= 0 and lokasyon.lokasyon_no.max() < MAX_LOKASYON
    assert set(lokasyon.bolge) == {"toplama", "rezerv"}
    assert (lokasyon.hacim_dm3 > 0).all()
    assert (lokasyon.seviye >= 1).all()
    # rezerv gozleri toplama gozlerinden buyuk (palet boyu)
    h = lokasyon.groupby("bolge").hacim_dm3.min()
    assert h["rezerv"] > 3 * h["toplama"]
    # koordinatlar bolge dikdortgeninin icinde
    b = depo.depo_bolge_tablosu().set_index("bolge")
    for ad, g in lokasyon.groupby("bolge"):
        assert g.x.between(b.x0[ad], b.x1[ad]).all()
        assert g.y.between(b.y0[ad], b.y1[ad]).all()


def test_koridor_olculeri(lokasyon):
    t = lokasyon[lokasyon.bolge == "toplama"]
    x = np.sort(t.x.unique())
    assert np.allclose(np.diff(x), 3.0)  # koridor aralığı ~3 m
    assert 20 <= t.y.max() <= 80  # koridor boyu onlarca metre
    assert t.groupby("koridor").x.nunique().eq(1).all()  # koridor = tek x


def test_toplama_kapasitesi_en_az_1_15(girdi_kucuk, lokasyon):
    n = (lokasyon.bolge == "toplama").sum()
    assert n >= TOPLAMA_KAPASITE_CARPANI * depo.TAM_EN_KALABALIK_AKTIF_SKU


@pytest.mark.veri
@pytest.mark.yavas
def test_toplama_kapasitesi_tam(girdi_tam, teslimat_satiri_tam, teslimat_tam, lokasyon):
    ar = depo.yerlesim_araliklari(girdi_tam.sezon)
    ak = depo.aktif_urunler(teslimat_satiri_tam, teslimat_tam, girdi_tam.online_satis,
                            girdi_tam.online_iade, ar)
    en_cok = ak.groupby("aralik_no").urun_id.nunique().max()
    assert en_cok == depo.TAM_EN_KALABALIK_AKTIF_SKU  # sabit eskimemis
    assert (lokasyon.bolge == "toplama").sum() >= TOPLAMA_KAPASITE_CARPANI * en_cok


def test_araliklar(araliklar_kucuk):
    a = araliklar_kucuk
    assert a.gecerli_bas.iloc[0] == PENCERE[0] and a.gecerli_bit.iloc[-1] == PENCERE[1]
    assert (a.gecerli_bit >= a.gecerli_bas).all()
    assert ((a.gecerli_bas.iloc[1:].to_numpy() - a.gecerli_bit.iloc[:-1].to_numpy())
            == np.timedelta64(1, "D")).all()
    assert list(a.aralik_no) == list(range(len(a)))


def test_yurume_metrigi(lokasyon):
    t = lokasyon[lokasyon.bolge == "toplama"]
    r = lokasyon[lokasyon.bolge == "rezerv"]
    rng = np.random.default_rng(1)
    ids = np.concatenate([
        rng.choice(t.lokasyon_id.to_numpy(), 40), rng.choice(r.lokasyon_id.to_numpy(), 15),
        np.array(["P-SEVK", "P-IADE"]),
    ])
    n = len(ids)
    a = np.repeat(ids, n)
    b = np.tile(ids, n)
    d = depo.yurume_m(a, b, lokasyon).reshape(n, n)
    assert np.allclose(d, d.T)
    assert np.allclose(np.diag(d), 0)
    assert (d >= 0).all()
    # ucgen esitsizligi
    for k in range(n):
        assert (d <= d[:, [k]] + d[[k], :] + 1e-9).all()
    # ayni koridorda |dy|
    for _, g in t.groupby("koridor"):
        i, j = g.iloc[0], g.iloc[-1]
        got = depo.yurume_m(np.array([i.lokasyon_id]), np.array([j.lokasyon_id]), lokasyon)[0]
        assert got == pytest.approx(abs(i.y - j.y))
    # farkli koridor: formul
    L = depo.KORIDOR_BOYU_M
    i = t[t.koridor == t.koridor.min()].iloc[3]
    j = t[t.koridor == t.koridor.max()].iloc[-4]
    beklenen = abs(i.x - j.x) + min(i.y + j.y, 2 * L - i.y - j.y)
    assert depo.yurume_m(np.array([i.lokasyon_id]), np.array([j.lokasyon_id]),
                         lokasyon)[0] == pytest.approx(beklenen)


def test_nokta_sabitleri(lokasyon):
    assert set(depo.DEPO_NOKTALARI) == {"P-SEVK", "P-IADE"}
    # P-SEVK toplama bolgesinin onunda
    b = depo.depo_bolge_tablosu().set_index("bolge")
    x, y = depo.DEPO_NOKTALARI["P-SEVK"]
    assert b.x0["sevk_hazirlik"] <= x <= b.x1["sevk_hazirlik"]
    assert b.y0["sevk_hazirlik"] <= y <= b.y1["sevk_hazirlik"]
    assert b.x0["toplama"] <= x <= b.x1["toplama"]


def test_tur_yurume(lokasyon):
    t = lokasyon[lokasyon.bolge == "toplama"]
    a = t.lokasyon_id.iloc[0]
    assert depo.tur_yurume_m([], lokasyon) == 0.0
    tek = depo.tur_yurume_m([a], lokasyon)
    d = depo.yurume_m(np.array(["P-SEVK"]), np.array([a]), lokasyon)[0]
    assert tek == pytest.approx(2 * d)
    b = t.lokasyon_id.iloc[-1]
    iki = depo.tur_yurume_m([a, b], lokasyon)
    assert iki == pytest.approx(
        d + depo.yurume_m(np.array([a]), np.array([b]), lokasyon)[0]
        + depo.yurume_m(np.array([b]), np.array(["P-SEVK"]), lokasyon)[0])


def test_aktif_tanimi(aktif_kucuk, araliklar_kucuk, teslimat_satiri_kucuk, teslimat_kucuk,
                      girdi_kucuk):
    assert not aktif_kucuk.duplicated(["aralik_no", "urun_id"]).any()
    # bir toplama satiri olan urun, o tarihin araliginda aktiftir
    ts = teslimat_satiri_kucuk.merge(teslimat_kucuk[["teslimat_id", "tarih"]], on="teslimat_id")
    r = ts.iloc[len(ts) // 2]
    no = araliklar_kucuk.index[(araliklar_kucuk.gecerli_bas <= r.tarih)
                               & (r.tarih <= araliklar_kucuk.gecerli_bit)][0]
    assert ((aktif_kucuk.aralik_no == no) & (aktif_kucuk.urun_id == r.urun_id)).any()
    # iade gelisi de aktiflik sayilir
    ir = girdi_kucuk.online_iade.iloc[len(girdi_kucuk.online_iade) // 2]
    no = araliklar_kucuk.index[(araliklar_kucuk.gecerli_bas <= ir.tarih)
                               & (ir.tarih <= araliklar_kucuk.gecerli_bit)][0]
    assert ((aktif_kucuk.aralik_no == no) & (aktif_kucuk.urun_id == ir.urun_id)).any()


def test_her_satirin_gozu_var(yerlesim_kucuk, teslimat_satiri_kucuk, teslimat_kucuk,
                              girdi_kucuk, lokasyon):
    ts = teslimat_satiri_kucuk.merge(teslimat_kucuk[["teslimat_id", "tarih"]], on="teslimat_id")
    olaylar = pd.concat([
        ts[["urun_id", "tarih"]],
        girdi_kucuk.online_satis[["urun_id", "tarih"]],
        girdi_kucuk.online_iade[["urun_id", "tarih"]],
    ], ignore_index=True)
    ids = depo.lokasyon_ata(yerlesim_kucuk, olaylar.urun_id.to_numpy(), olaylar.tarih.to_numpy())
    assert pd.notna(ids).all()
    assert set(ids) <= set(lokasyon.lokasyon_id[lokasyon.bolge == "toplama"])


def test_yerlesim_kategori_sirasi(yerlesim_kucuk, lokasyon, girdi_kucuk):
    u = girdi_kucuk.urun.set_index("urun_id").alt_kategori
    no = lokasyon.set_index("lokasyon_id").lokasyon_no
    for (_, _), g in yerlesim_kucuk.groupby(["gecerli_bas", "gecerli_bit"]):
        g = g.assign(kat=g.urun_id.map(u), no=g.lokasyon_id.map(no))
        beklenen = g.sort_values(["kat", "urun_id"], kind="stable").no.to_numpy()
        assert (np.diff(beklenen) > 0).all()  # (kategori, urun_id) sirasi = lokasyon_no sirasi


def test_kapasite_yeter(yerlesim_kucuk, lokasyon):
    assert not yerlesim_kucuk.duplicated(["gecerli_bas", "lokasyon_id"]).any()
    assert not yerlesim_kucuk.duplicated(["gecerli_bas", "urun_id"]).any()
    kap = (lokasyon.bolge == "toplama").sum()
    assert yerlesim_kucuk.groupby("gecerli_bas").size().max() <= kap


def test_kapasite_asimi_hata(girdi_kucuk, lokasyon):
    n = (lokasyon.bolge == "toplama").sum() + 1
    ak = pd.DataFrame({"aralik_no": 0, "urun_id": [f"X{i}" for i in range(n)]})
    urun = pd.DataFrame({"urun_id": ak.urun_id, "alt_kategori": "Bluz"})
    with pytest.raises(ValueError, match="kapasite"):
        depo.lumoda_yerlesim(urun, girdi_kucuk.sezon, ak, lokasyon)


def test_belirlenimci(girdi_kucuk, aktif_kucuk, lokasyon, yerlesim_kucuk):
    b = depo.lumoda_yerlesim(girdi_kucuk.urun, girdi_kucuk.sezon, aktif_kucuk, lokasyon)
    pd.testing.assert_frame_equal(b, yerlesim_kucuk)
    pd.testing.assert_frame_equal(depo.depo_lokasyon_uret(), lokasyon)


def _lokasyon_ata_eski(yerlesim, urun_id, tarih):
    """Eski (merge + suzgec) anlam; denklik testi icin."""
    q = pd.DataFrame({"urun_id": np.asarray(urun_id), "tarih": np.asarray(tarih, "datetime64[ns]")})
    q["_s"] = np.arange(len(q))
    y = yerlesim.rename(columns={"gecerli_bas": "tarih_bas"})
    m = q.merge(y, on="urun_id", how="left")
    ok = (m.tarih >= m.tarih_bas) & (m.tarih <= m.gecerli_bit)
    m = m[ok].drop_duplicates("_s").set_index("_s")
    return m.lokasyon_id.reindex(q._s).to_numpy(object)


def test_lokasyon_ata_eskiyle_ayni(yerlesim_kucuk, girdi_kucuk):
    rng = np.random.default_rng(7)
    ol = pd.concat([girdi_kucuk.online_satis[["urun_id", "tarih"]],
                    girdi_kucuk.online_iade[["urun_id", "tarih"]]], ignore_index=True)
    ol = ol.iloc[rng.choice(len(ol), 4000, replace=False)].reset_index(drop=True)
    # yerlesimde olmayan urun ve aralik disi tarih de karistirilir
    ol.loc[:49, "urun_id"] = "YOK-URUN"
    ol.loc[50:99, "tarih"] = pd.Timestamp("2022-06-01")
    ol.loc[100:149, "tarih"] = pd.Timestamp("2026-03-01")
    yeni = depo.lokasyon_ata(yerlesim_kucuk, ol.urun_id.to_numpy(), ol.tarih.to_numpy())
    eski = _lokasyon_ata_eski(yerlesim_kucuk, ol.urun_id.to_numpy(), ol.tarih.to_numpy())
    assert (pd.isna(yeni) == pd.isna(eski)).all()
    assert (yeni[pd.notna(yeni)] == eski[pd.notna(eski)]).all()
    assert pd.isna(yeni[:150]).all() and pd.notna(yeni[150:]).any()


@pytest.mark.veri
def test_yerlesim_aralik_baslari(girdi_kucuk, yerlesim_kucuk):
    """R34: toplama goz dogrulamasinin sabit aralik baslari Lumoda yerlesiminin araliklaridir
    (v4 sezonundan; eskirse burada duser)."""
    from perakende_veri.lojistik.sabitler import YERLESIM_ARALIK_BASLARI

    ar = depo.yerlesim_araliklari(girdi_kucuk.sezon)
    assert list(ar.gecerli_bas) == list(YERLESIM_ARALIK_BASLARI)
    assert set(yerlesim_kucuk.gecerli_bas) <= set(YERLESIM_ARALIK_BASLARI)

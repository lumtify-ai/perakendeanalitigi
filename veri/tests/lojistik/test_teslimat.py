import pandas as pd
import pytest

from perakende_veri.lojistik.teslimat import (
    magaza_akisi_uret,
    teslimat_uret,
    tutarlilik_raporu,
)

TIPLER = ("replenishment", "ilk_dagitim", "acilis_transferi", "outlet_akisi")


@pytest.mark.veri
def test_adetler_tutar(girdi_kucuk, teslimat_kucuk):
    s = girdi_kucuk.sevkiyat.query("kaynak == 'DEPO'")
    t = teslimat_kucuk
    assert t.adet.sum() == s.adet.sum()
    for tip in TIPLER:
        assert t[f"adet_{tip}"].sum() == s.loc[s.tip == tip, "adet"].sum()
    assert len(t) == s.groupby(["tarih", "hedef"]).ngroups
    assert t.teslimat_id.is_unique
    assert (t.adet == t[[f"adet_{x}" for x in TIPLER]].sum(axis=1)).all()
    assert list(t.teslimat_id) == [f"T{i:06d}" for i in range(len(t))]


@pytest.mark.veri
def test_satir_toplamlari(teslimat_kucuk, teslimat_satiri_kucuk):
    ts = teslimat_satiri_kucuk
    assert not ts.duplicated(["teslimat_id", "urun_id"]).any()
    g = ts.groupby("teslimat_id").agg(adet=("adet", "sum"), satir=("urun_id", "size"))
    t = teslimat_kucuk.set_index("teslimat_id")
    assert (g.adet == t.adet.reindex(g.index)).all()
    assert (g.satir == t.satir.reindex(g.index)).all()
    assert len(g) == len(t)


@pytest.mark.veri
def test_fizik_ve_koli(teslimat_kucuk):
    t = teslimat_kucuk
    assert (t.hacim_dm3 > 0).all() and (t.agirlik_kg > 0).all()
    assert (t.koli >= 1).all() and (t.palet >= 1).all()


@pytest.mark.veri
def test_varis_yayimlananla_ayni(teslimat_kucuk, girdi_kucuk):
    s = girdi_kucuk.sevkiyat.query("kaynak == 'DEPO'")
    v = s.dropna(subset=["varis_tarihi"]).groupby(["tarih", "hedef"]).varis_tarihi.agg(["nunique", "first"])
    assert (v["nunique"] == 1).all()
    t = teslimat_kucuk[teslimat_kucuk.varis_yayimli].set_index(["tarih", "hedef"])
    assert (t.varis_tarihi == v["first"].reindex(t.index)).all()
    assert len(t) == len(v)


@pytest.mark.veri
def test_varisi_bos_teslimat_isaretli(teslimat_kucuk):
    bos = teslimat_kucuk[~teslimat_kucuk.varis_yayimli]
    assert (bos.tarih >= pd.Timestamp("2025-12-22")).all()
    assert bos.varis_tarihi.notna().all()
    assert (bos.varis_tarihi > bos.tarih).all()
    assert teslimat_kucuk.varis_tarihi.notna().all()


@pytest.mark.veri
def test_pazartesi_dalgasi(teslimat_kucuk):
    r = teslimat_kucuk[teslimat_kucuk.adet_replenishment > 0]
    assert (r.tarih.dt.dayofweek == 0).all()


@pytest.mark.veri
def test_magaza_akisi(girdi_kucuk, magaza_akisi_kucuk):
    a = magaza_akisi_kucuk
    s = girdi_kucuk.sevkiyat.query("kaynak != 'DEPO'")
    assert a.adet.sum() == s.adet.sum()
    assert len(a) == s.groupby(["tarih", "kaynak", "hedef", "tip"]).ngroups
    assert list(a.akis_id) == [f"A{i:06d}" for i in range(len(a))]
    assert (a.km > 0).all() and (a.parsiyel_tl > 0).all()
    assert set(a.columns) == {"akis_id", "tarih", "kaynak", "hedef", "tip", "varis_tarihi",
                              "adet", "hacim_dm3", "agirlik_kg", "koli", "palet", "km", "parsiyel_tl"}
    assert (a.hedef == "DEPO").any()


@pytest.mark.veri
def test_kapali_magaza_raporlanir(girdi_kucuk, teslimat_kucuk, magaza_akisi_kucuk):
    r = tutarlilik_raporu(girdi_kucuk, teslimat_kucuk, magaza_akisi_kucuk)
    assert r["varisi_yayimlanmamis"] == int((~teslimat_kucuk.varis_yayimli).sum())
    assert r["kapali_magazaya"]["sayi"] == len(r["kapali_magazaya"]["teslimat_id"])
    assert set(r["kapali_magazaya"]["teslimat_id"]) <= set(teslimat_kucuk.teslimat_id)
    assert all(v == 0 for v in r["adet_farki"].values())
    # sentetik: kapanmis bir magazaya giden teslimat dusmez, sayilir
    o = girdi_kucuk.magaza_olay.query("olay == 'kapanis'").iloc[0]
    t = teslimat_kucuk.copy()
    # pd.Timedelta(days=...) pandas 2.3 + numpy 2.5'te generic birim uyarisi verir
    t.loc[t.index[0], ["hedef", "varis_tarihi"]] = [o.magaza_id, o.olay_tarihi + pd.Timedelta(3, "D")]
    r2 = tutarlilik_raporu(girdi_kucuk, t, magaza_akisi_kucuk)
    assert t.teslimat_id.iloc[0] in r2["kapali_magazaya"]["teslimat_id"]
    assert len(t) == len(teslimat_kucuk)


@pytest.mark.veri
@pytest.mark.yavas
def test_tam_akislar_kapsar(girdi_tam, fizik_tam):
    from perakende_veri.lojistik.tasima import dugum_tablosu, mesafe_uret

    mesafe = mesafe_uret(dugum_tablosu(girdi_tam.magaza))
    t, _ = teslimat_uret(girdi_tam, fizik_tam, mesafe)
    a = magaza_akisi_uret(girdi_tam, fizik_tam, mesafe)
    assert t.adet.sum() + a.adet.sum() == girdi_tam.sevkiyat.adet.sum()
    assert int((~t.varis_yayimli).sum()) == (
        girdi_tam.sevkiyat.query("kaynak == 'DEPO'").groupby(["tarih", "hedef"]).varis_tarihi
        .apply(lambda x: x.isna().all()).sum()
    )
    r = tutarlilik_raporu(girdi_tam, t, a)
    print("TAM_RAPOR", {k: (v if not isinstance(v, dict) else {kk: (vv if not isinstance(vv, list) else len(vv)) for kk, vv in v.items()}) for k, v in r.items()})
    assert all(v == 0 for v in r["adet_farki"].values())

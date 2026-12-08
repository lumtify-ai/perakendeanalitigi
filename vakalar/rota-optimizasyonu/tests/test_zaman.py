"""Plan çizelgesi (`rota_opt.zaman`): motorun planlanan çizelgesiyle aynı algoritma.

Bağ: `rota_olc_cekirdek(plan, g.tablolar(), gizli=None)` bütün çarpanları 1 alır; onun durak ve
sefer sütunları vakanın çizelgesiyle 1e-6 içinde aynıdır (sürüş, zorunlu mola ve dinlenme,
bekleme, boşaltma, dönüş, kiralık primi dahil).
"""

import dataclasses

import numpy as np
import pandas as pd
import pytest

from oyuncak import PAZARTESILER
from perakende_veri.lojistik import rota
from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.rota import rota_olc_cekirdek
from rota_opt import girdi, kollar, sabitler, zaman
from rota_opt.ayar import Ayar

TOL = 1e-6
RS = ["tarih", "rota_no", "sira"]


def test_sabitler_motorla_ayni():
    assert sabitler.DEPO == rota.DEPO
    assert sabitler.PARSIYEL == rota.PARSIYEL
    assert sabitler.EPS == rota.EPS


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------


def _rotalar(plan):
    r = plan[plan.arac_tipi != sabitler.PARSIYEL].sort_values(RS, kind="stable")
    for _, d in r.groupby(["tarih", "rota_no"], sort=True):
        pay = d.pay if "pay" in d else pd.Series(1.0, index=d.index)
        yield list(d.teslimat_id), list(pay.astype(float)), d.arac_tipi.iloc[0], float(d.cikis_dk.dropna().iloc[0])


def _motorla_karsilastir(plan, g) -> dict:
    """Vakanın çizelgesini motorun planlanan çizelgesiyle karşılaştırır; kapsanan olayları döndürür."""
    m = rota_olc_cekirdek(plan, g.tablolar(), gizli=None)
    varis, teslim, ihlal = [], [], []
    for ids, pay, tip, cik in _rotalar(plan):
        c = zaman.cizelge(ids, pay, tip, cik, g)
        assert c.cikis_dk == cik
        varis.extend(c.varis_dk)
        teslim.extend(c.teslim_bas_dk)
        ihlal.append(c.ihlal)
    d = m.durak
    np.testing.assert_allclose(varis, d.planlanan_varis_dk, atol=TOL, rtol=0)
    np.testing.assert_allclose(teslim, d.teslim_dk, atol=TOL, rtol=0)
    gec = (d.pencere_ihlali | d.gun_kaymasi).groupby([d.tarih, d.rota_no]).sum()
    assert ihlal == list(gec)

    s = zaman.plan_seferleri(plan, g)
    e = m.sefer
    assert list(zip(s.tarih, s.rota_no)) == list(zip(e.tarih, e.rota_no))
    for c in ("km", "surus_dk", "donus_dk", "tl"):
        np.testing.assert_allclose(s[c], e[c], atol=TOL, rtol=0, err_msg=c)
    assert list(s.kiralik) == list(e.kiralik)
    tl = zaman.plan_tl(plan, g)
    assert tl["kiralik_rota"] == m.ozet["kiralik_rota"]
    assert tl["rota"] == pytest.approx(m.ozet["tl_rota"], abs=TOL)
    assert tl["parsiyel"] == pytest.approx(m.ozet["tl_parsiyel"], abs=TOL)
    assert tl["toplam"] == pytest.approx(m.ozet["tl"], abs=TOL)
    return {"mola": float(e.mola_dk.sum()), "dinlenme": float(e.dinlenme_dk.sum()),
            "bekleme": float(e.bekleme_dk.sum()), "gun_kayan": int(d.gun_kaymasi.sum()),
            "pencere": int(d.pencere_ihlali.sum()), "kiralik": int(e.kiralik.sum())}


def _degisiklikler(plan, tohum: int, n: int = 50):
    """Tohumlu `n` değişiklik: her biri bir rotanın sırasını karıştırır, kalkışını
    `DEPO_HAZIR_DK` ile iki gün sonrası arasına taşır."""
    rng = np.random.default_rng(tohum)
    r = plan[plan.arac_tipi != sabitler.PARSIYEL]
    anahtar = sorted(r.groupby(["tarih", "rota_no"]).groups)
    for _ in range(n):
        p = plan.copy()
        tarih, no = anahtar[int(rng.integers(len(anahtar)))]
        i = p.index[(p.tarih == tarih) & (p.rota_no == no)]
        p.loc[i, "sira"] = rng.permutation(len(i)) + 1
        p.loc[i, "cikis_dk"] = float(rng.uniform(ls.DEPO_HAZIR_DK, ls.DEPO_HAZIR_DK + 2 * 1440))
        yield p


def _tek_rota(g, gun, magazalar, tip="tir", cikis=float(ls.DEPO_HAZIR_DK)):
    """Günün `magazalar`'ı (bu sırayla) tek rotada, öbür teslimatları parsiyel."""
    t = g.teslimat[g.teslimat.tarih == gun].set_index("hedef")
    rot = t.loc[magazalar]
    par = t.drop(index=magazalar)
    parca = [pd.DataFrame({"tarih": gun, "rota_no": 0, "kaynak": sabitler.DEPO, "arac_tipi": tip,
                           "cikis_dk": cikis, "sira": np.arange(1, len(rot) + 1),
                           "teslimat_id": rot.teslimat_id.to_numpy(), "pay": 1.0})]
    if len(par):
        parca.append(pd.DataFrame({"tarih": gun, "rota_no": -1, "kaynak": sabitler.DEPO,
                                   "arac_tipi": sabitler.PARSIYEL, "cikis_dk": np.nan, "sira": 0,
                                   "teslimat_id": par.teslimat_id.to_numpy(), "pay": 1.0}))
    return pd.concat(parca, ignore_index=True)


def _topla(olaylar):
    return {k: sum(o[k] for o in olaylar) for k in olaylar[0]}


# ---------------------------------------------------------------------------
# Motorun planlanan çizelgesiyle aynı
# ---------------------------------------------------------------------------


def test_cizelge_motor_plani_ile_ayni(oyuncak):
    g = girdi.kol_girdisi(oyuncak, PAZARTESILER)
    k0 = kollar.k0_lumoda(g, Ayar())
    olaylar = [_motorla_karsilastir(k0, g)]
    olaylar += [_motorla_karsilastir(p, g) for p in _degisiklikler(k0, 7)]

    gun = PAZARTESILER[0]
    # uzun rota: günün bütün mağazaları (Erzurum dahil) tek tırda; dinlenme ve gün kayması
    olaylar.append(_motorla_karsilastir(
        _tek_rota(g, gun, ["M006", "M005", "M004", "M003", "M002", "M001"]), g))
    # İstanbul'da uzun bekleme (mola ve dinlenme sayacı sıfırlanır), sonra Ankara'ya uzun bacak:
    # sıfırlanmasaydı bacak bir mola fazla alırdı
    olaylar.append(_motorla_karsilastir(_tek_rota(g, gun, ["M003", "M004"]), g))
    # kısa bekleme (molayı aşar, dinlenmeyi aşmaz)
    olaylar.append(_motorla_karsilastir(_tek_rota(g, gun, ["M003", "M004"], cikis=1440.0), g))

    # bölünmüş teslimat (paylar) ve kısıtlı öz filo: kiralık primi
    az = g.filo[g.filo.sahiplik == "oz"].groupby("arac_tipi").head(1)
    g1 = dataclasses.replace(g, filo=az.reset_index(drop=True))
    p = k0.copy()
    ilk = p.index[p.arac_tipi != sabitler.PARSIYEL][0]
    kopya = p.loc[[ilk]].assign(rota_no=p.rota_no.max() + 1, sira=1, pay=0.4,
                                cikis_dk=float(ls.DEPO_HAZIR_DK) + 30)
    p.loc[ilk, "pay"] = 0.6
    p = pd.concat([p, kopya], ignore_index=True)
    olaylar.append(_motorla_karsilastir(p, g1))

    top = _topla(olaylar)
    assert top["mola"] > 0 and top["dinlenme"] > 0 and top["bekleme"] > 0
    assert top["gun_kayan"] > 0 and top["pencere"] > 0 and top["kiralik"] > 0


@pytest.mark.veri
def test_cizelge_motor_plani_ile_ayni_veride(veri):
    kal, _ = girdi.gun_bol(girdi.pazartesiler(veri))
    g = girdi.kol_girdisi(veri, kal[[0, 25, 51]])
    k0 = kollar.k0_lumoda(g, Ayar())
    olaylar = [_motorla_karsilastir(k0, g)]
    olaylar += [_motorla_karsilastir(p, g) for p in _degisiklikler(k0, 2027)]
    top = _topla(olaylar)
    assert top["mola"] > 0 and top["dinlenme"] > 0 and top["bekleme"] > 0
    assert top["gun_kayan"] > 0 and top["pencere"] > 0 and top["kiralik"] > 0


# ---------------------------------------------------------------------------
# Kalkış
# ---------------------------------------------------------------------------


@pytest.mark.veri
def test_lumoda_kalkisi_yayimlananla_ayni(veri):
    g = girdi.kol_girdisi(veri, girdi.pazartesiler(veri))
    k0 = kollar.k0_lumoda(g, Ayar())
    ilk = k0[(k0.arac_tipi != sabitler.PARSIYEL) & (k0.sira == 1)]
    assert len(ilk) == 3854
    hesap = [zaman.lumoda_kalkisi(t, tip, g) for t, tip in zip(ilk.teslimat_id, ilk.arac_tipi)]
    np.testing.assert_array_equal(hesap, ilk.cikis_dk.to_numpy())


def test_en_gec_kalkis(oyuncak):
    g = girdi.kol_girdisi(oyuncak, PAZARTESILER)
    ayar = Ayar()
    bulunan = 0
    for ids, pay, tip, _ in _rotalar(kollar.k0_lumoda(g, ayar)):
        k = zaman.en_gec_kalkis(ids, pay, tip, g, ayar)
        if k is None:
            continue
        bulunan += 1
        assert k >= ls.DEPO_HAZIR_DK
        assert zaman.cizelge(ids, pay, tip, k, g).ihlal == 0
        assert zaman.cizelge(ids, pay, tip, k + ayar.kalkis_adim_dk, g).ihlal > 0
        # güvenlik payı ilk durağı pencere bitişinden önceye çeker
        a2 = Ayar(guvenlik_dk=60)
        k2 = zaman.en_gec_kalkis(ids, pay, tip, g, a2)
        assert k2 is not None and k2 <= k - 60 + a2.kalkis_adim_dk
        assert zaman.cizelge(ids, pay, tip, k2, g, guvenlik_dk=60).ihlal == 0
        # hiçbir kalkışın tutturamadığı pay: aday yok
        assert zaman.en_gec_kalkis(ids, pay, tip, g, Ayar(guvenlik_dk=10_000)) is None
    assert bulunan >= 5


def test_kalkis_izgarasi(oyuncak):
    """En geç kalkışın aradığı ızgara: üst sınırdan adım adım iner, depo hazır saatinin altına
    inmez; `en_gec_kalkis` onun ihlalsiz ilk adayıdır."""
    g = girdi.kol_girdisi(oyuncak, PAZARTESILER)
    for ayar in (Ayar(), Ayar(guvenlik_dk=60, kalkis_adim_dk=10)):
        for ids, pay, tip, _ in _rotalar(kollar.k0_lumoda(g, ayar)):
            iz = zaman.kalkis_izgarasi(ids, tip, g, ayar)
            assert len(iz) > 0 and min(iz) >= ls.DEPO_HAZIR_DK - TOL
            assert np.allclose(np.diff(iz), -ayar.kalkis_adim_dk)
            assert min(iz) - ayar.kalkis_adim_dk < ls.DEPO_HAZIR_DK - TOL
            ihlalsiz = [k for k in iz if zaman.cizelge(ids, pay, tip, k, g, guvenlik_dk=ayar.guvenlik_dk).ihlal == 0]
            assert zaman.en_gec_kalkis(ids, pay, tip, g, ayar) == (ihlalsiz[0] if ihlalsiz else None)


def test_guvenlik_ve_surucu_siniri(oyuncak):
    g = girdi.kol_girdisi(oyuncak, PAZARTESILER)
    ids, pay, tip, cik = next(_rotalar(kollar.k0_lumoda(g, Ayar())))
    c = zaman.cizelge(ids, pay, tip, cik, g)
    assert zaman.cizelge(ids, pay, tip, cik, g, guvenlik_dk=10_000).ihlal == len(ids)
    assert not c.surucu_asimi
    sinir = float(g.surucu_kurali.haftalik_surus_dk.iloc[0])
    assert zaman.cizelge(ids, pay, tip, cik, g, surus_carpani=sinir / c.surus_dk + 1).surucu_asimi
    # sürüş çarpanı çizelgeyi değiştirmez
    c2 = zaman.cizelge(ids, pay, tip, cik, g, surus_carpani=3.0)
    np.testing.assert_array_equal(c2.teslim_bas_dk, c.teslim_bas_dk)
    assert c2.donus_dk == c.donus_dk


def test_cizelge_hatalari(oyuncak):
    g = girdi.kol_girdisi(oyuncak, PAZARTESILER)
    t = g.teslimat.teslimat_id.iloc[0]
    with pytest.raises(ValueError):
        zaman.cizelge([], [], "tir", 1200.0, g)
    with pytest.raises(ValueError):
        zaman.cizelge([t], [1.0, 1.0], "tir", 1200.0, g)
    with pytest.raises(ValueError):
        zaman.cizelge(["YOK"], [1.0], "tir", 1200.0, g)
    with pytest.raises(ValueError):
        zaman.cizelge([t], [1.0], "ucak", 1200.0, g)


# ---------------------------------------------------------------------------
# Araç tipi
# ---------------------------------------------------------------------------


def test_uygun_tipler(oyuncak):
    g = girdi.kol_girdisi(oyuncak, PAZARTESILER)
    t = g.teslimat
    ilk = {m: t.teslimat_id[t.hedef == m].iloc[0] for m in ("M001", "M002", "M003")}

    def yuk(palet, hacim_m3=None, kg=None):
        return np.array([palet, 1000.0 * (hacim_m3 if hacim_m3 is not None else palet), kg or 100.0 * palet])

    assert zaman.uygun_tipler(yuk(2), [ilk["M002"]], g) == ["kamyonet", "kamyon", "tir"]
    assert zaman.uygun_tipler(yuk(2), [ilk["M001"]], g) == ["kamyonet", "kamyon"]       # üst kamyon
    assert zaman.uygun_tipler(yuk(2), [ilk["M001"], ilk["M003"]], g) == ["kamyonet"]   # en küçük üst
    assert zaman.uygun_tipler(yuk(5), [ilk["M002"]], g) == ["kamyon", "tir"]            # palet
    assert zaman.uygun_tipler(yuk(3, hacim_m3=20), [ilk["M002"]], g) == ["kamyon", "tir"]  # hacim
    assert zaman.uygun_tipler(yuk(3, kg=2000), [ilk["M002"]], g) == ["kamyon", "tir"]      # ağırlık
    assert zaman.uygun_tipler(yuk(5), [ilk["M003"]], g) == []


# ---------------------------------------------------------------------------
# Maliyet
# ---------------------------------------------------------------------------


@pytest.mark.veri
def test_plan_tl_kiralik_motorla_ayni(veri):
    """Kiralık rota motorun kuralıyla: (tarih, kaynak, tip) içinde `rota_no` sırasıyla öz filoyu
    aşan rota. 157 pazartesinin K0 planı; plan denetimi K0'ı geçirir."""
    from perakende_veri.lojistik.olc import rota_olc
    from rota_opt.denetim import plan_denetle
    g = girdi.kol_girdisi(veri, girdi.pazartesiler(veri))
    k0 = kollar.k0_lumoda(g, Ayar())
    assert plan_denetle(k0, g) is None
    tl = zaman.plan_tl(k0, g)
    oz = rota_olc(k0, veri, 0).ozet
    assert tl["kiralik_rota"] == oz["kiralik_rota"] > 0
    assert tl["parsiyel"] == pytest.approx(oz["tl_parsiyel"], abs=TOL)   # parsiyel çarpansız

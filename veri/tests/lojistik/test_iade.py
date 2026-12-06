"""Gorev 9: depoda iade isleme (gelis, Lumoda iade plani, iade olcum cekirdegi)."""

import numpy as np
import pandas as pd
import pytest

from perakende_veri.lojistik import sabitler as s
from perakende_veri.lojistik.depo import lokasyon_ata, yurume_m
from perakende_veri.lojistik.fizik import koli_tipi_tablosu
from perakende_veri.lojistik.gizli import GIZLI_ADLAR, MAX_ISCI, gizli_gercek
from perakende_veri.lojistik.iade import (
    GELIS_SUTUNLARI,
    PLAN_SUTUNLARI,
    iade_olc_cekirdek,
    koridor_iade_plani,
    lumoda_iade_plani,
)


def _olc(plan, tablolar, yol=0, gunler=None):
    return iade_olc_cekirdek(plan, tablolar, gizli_gercek(yol), gunler=gunler)


# --- Gelis ------------------------------------------------------------------
@pytest.mark.veri
def test_gelis_tutar(iade_gelis_kucuk, girdi_kucuk):
    g = iade_gelis_kucuk
    assert list(g.columns) == list(GELIS_SUTUNLARI)
    assert g.iade_id.is_unique and (g.adet > 0).all()
    assert set(g.kaynak) == {"online", "kapali_magaza"}
    on = g[g.kaynak == "online"]
    oi = girdi_kucuk.online_iade
    assert on.adet.sum() == oi.adet.sum() and len(on) == len(oi)
    # online iade fisinin gunu depoya gelis gunudur
    t = on.set_index("iade_id").tarih
    assert (t.reindex("O-" + oi.fis_satir_id.astype(str)).to_numpy() == oi.tarih.to_numpy()).all()
    # kapali magaza satirlari iade_depoya'dan, varis gununde
    sev = girdi_kucuk.sevkiyat
    sev = sev[sev.tip == "iade_depoya"]
    km = g[g.kaynak == "kapali_magaza"]
    assert km.adet.sum() == sev.adet.sum() > 0
    a = km.groupby("tarih").adet.sum()
    b = sev.groupby("varis_tarihi").adet.sum()
    b.index.name = "tarih"
    pd.testing.assert_series_equal(a, b, check_names=False, check_dtype=False)
    # gun icinde gelis sirasiyla
    assert g.equals(g.sort_values(["tarih", "gelis_dk", "iade_id"]).reset_index(drop=True))


@pytest.mark.veri
def test_gelis_saatleri(iade_gelis_kucuk, girdi_kucuk):
    g = iade_gelis_kucuk
    assert g.gelis_dk.isin(s.IADE_KARGO_SAATLERI).all()
    pay = g.groupby("gelis_dk").size() / len(g)
    beklenen = pd.Series(s.IADE_KARGO_PAYLARI, index=list(s.IADE_KARGO_SAATLERI))
    assert np.allclose(pay.reindex(beklenen.index).to_numpy(), beklenen.to_numpy(), atol=0.01)
    # belirlenimci; baska tohum baska saat
    from perakende_veri.lojistik.iade import iade_gelis_uret

    pd.testing.assert_frame_equal(iade_gelis_uret(girdi_kucuk), g)
    d = iade_gelis_uret(girdi_kucuk, tohum=s.LOJ_TOHUM + 1)
    assert (d.set_index("iade_id").gelis_dk.reindex(g.iade_id).to_numpy()
            != g.gelis_dk.to_numpy()).mean() > 0.3


# --- Lumoda plani -------------------------------------------------------------
def _gelis_sirasi(plan, gelis):
    """Planin satirlarinin geliste karsiligi (sira no)."""
    o = gelis.reset_index(drop=True)
    return pd.Index(o.iade_id).get_indexer(plan.iade_id)


@pytest.mark.veri
def test_lumoda_tek_tip_ve_sira(iade_plani_kucuk, iade_gelis_kucuk, lokasyon, fizik_kucuk):
    p = iade_plani_kucuk
    assert list(p.columns) == list(PLAN_SUTUNLARI)
    assert (p.koli_tipi == s.LUMODA_IADE_KOLI).all()
    # plan satirlari (tarih, koli_no) sirasinda ve koli icinde gelis sirasinda
    sira = _gelis_sirasi(p, iade_gelis_kucuk)
    assert (sira >= 0).all()
    assert (np.diff(sira) >= 0).all()  # bolunen satir ardisik kolilerde tekrar eder
    assert p.equals(p.sort_values(["tarih", "koli_no"], kind="stable").reset_index(drop=True))
    # her gunde koli_no 0..n-1
    n = p.groupby("tarih").koli_no.agg(["min", "max", "nunique"])
    assert (n["min"] == 0).all() and (n["max"] + 1 == n["nunique"]).all()
    # dolan koli rezervin siradaki gozune: gunler boyunca dongusel sira
    k = p.drop_duplicates(["tarih", "koli_no"])
    rez = lokasyon[lokasyon.bolge == "rezerv"].sort_values("lokasyon_no").lokasyon_id.tolist()
    beklenen = [rez[i % len(rez)] for i in range(len(k))]
    assert k.hedef_lokasyon_id.tolist() == beklenen
    # koli doldu: siradaki satir sigmadigi icin kapandi (gunun son kolisi haric)
    kt = koli_tipi_tablosu().set_index("koli_tipi")
    kap = kt.hacim_dm3[s.LUMODA_IADE_KOLI] * s.KOLI_KULLANILABILIR_PAY
    h = p.adet * p.iade_id.map(iade_gelis_kucuk.set_index("iade_id").urun_id).map(
        fizik_kucuk.set_index("urun_id").hacim_dm3)
    kh = h.groupby([p.tarih, p.koli_no]).sum()
    assert (kh <= kap + 1e-6).all()


def _bolge_plani(gelis, yerlesim, koli_tipi, fizik, lokasyon):
    """Elle kurulmus bolgeye gore ayirma: gun icinde satirlar urunun toplama gozunun
    koridoruna gore gruplanir, her grupta gelis sirasiyla next-fit (ayni koli tipi), koliler
    rezerv dongusune (gunler boyunca, 0'dan)."""
    kt = koli_tipi_tablosu().set_index("koli_tipi")
    kap = kt.hacim_dm3[koli_tipi] * s.KOLI_KULLANILABILIR_PAY
    kg = kt.max_kg[koli_tipi]
    f = fizik.set_index("urun_id")
    g = gelis.sort_values(["tarih", "gelis_dk", "iade_id"]).reset_index(drop=True)
    goz = lokasyon_ata(yerlesim, g.urun_id.to_numpy(), g.tarih.to_numpy())
    assert not pd.isna(goz).any()
    g["koridor"] = pd.Series(goz).map(lokasyon.set_index("lokasyon_id").koridor).to_numpy()
    g["h"] = g.adet * g.urun_id.map(f.hacim_dm3)
    g["w"] = g.adet * g.urun_id.map(f.agirlik_kg)
    assert (g.h <= kap).all() and (g.w <= kg).all()  # KUCUK haftasinda bolme gerekmiyor
    g = g.sort_values(["tarih", "koridor"], kind="stable")  # grup icinde gelis sirasi
    satir, koli, onceki, dolu, ag = [], -1, None, 0.0, 0.0
    for r in g.itertuples():
        if onceki is None or r.tarih != onceki[0]:
            koli = -1
        if (r.tarih, r.koridor) != onceki or dolu + r.h > kap or ag + r.w > kg:
            koli, dolu, ag = koli + 1, 0.0, 0.0
        onceki = (r.tarih, r.koridor)
        dolu += r.h
        ag += r.w
        satir.append((r.tarih, koli, r.iade_id, r.adet))
    p = pd.DataFrame(satir, columns=["tarih", "koli_no", "iade_id", "adet"])
    rez = lokasyon[lokasyon.bolge == "rezerv"].sort_values("lokasyon_no").lokasyon_id.to_numpy()
    k = p.drop_duplicates(["tarih", "koli_no"])[["tarih", "koli_no"]]
    k["hedef_lokasyon_id"] = rez[np.arange(len(k)) % len(rez)]
    p = p.merge(k, on=["tarih", "koli_no"])
    p["koli_tipi"] = koli_tipi
    return p[list(PLAN_SUTUNLARI)]


@pytest.mark.veri
def test_birlestirme_payi_var(iade_gelis_kucuk, tablolar_iade_kucuk, yerlesim_kucuk,
                              fizik_kucuk, lokasyon):
    """R11: Lumoda'nin karisik kolisi raftaki dagitimda pahalidir. Ayni haftanin iadelerini
    toplama koridoruna gore ayiran plan (ayni koli tipi, ayni rezerv dongusu) Lumoda'dan
    az toplam iscilik ister; isleme iscilikleri aynidir."""
    gunler = pd.date_range("2024-03-04", "2024-03-10")
    gel = iade_gelis_kucuk[iade_gelis_kucuk.tarih.isin(gunler)]
    a = _olc(lumoda_iade_plani(gel, fizik_kucuk, lokasyon), tablolar_iade_kucuk)
    z = _olc(_bolge_plani(gel, yerlesim_kucuk, s.LUMODA_IADE_KOLI, fizik_kucuk, lokasyon),
             tablolar_iade_kucuk)
    assert z.ozet["isleme_saat"] == pytest.approx(a.ozet["isleme_saat"])
    assert z.ozet["koli_sayisi"] > a.ozet["koli_sayisi"]  # bolge basina acik koli
    assert z.ozet["dagitim_m"] < a.ozet["dagitim_m"]
    assert z.ozet["iscilik_saat"] < a.ozet["iscilik_saat"]


@pytest.mark.veri
def test_koridor_plani_elle_kurulanla_ayni(iade_gelis_kucuk, yerlesim_kucuk, fizik_kucuk,
                                           lokasyon):
    """Gorev 12: `koridor_iade_plani` (birlestirme payi bandinin plani) elle kurulan
    `_bolge_plani`'yla ayni; Lumoda'nin kurali ayni kalir (koridor yoksa ayni plan)."""
    gunler = pd.date_range("2024-03-04", "2024-03-10")
    gel = iade_gelis_kucuk[iade_gelis_kucuk.tarih.isin(gunler)]
    a = koridor_iade_plani(gel, fizik_kucuk, lokasyon, yerlesim_kucuk)
    b = _bolge_plani(gel, yerlesim_kucuk, s.LUMODA_IADE_KOLI, fizik_kucuk, lokasyon)
    k = ["tarih", "koli_no", "iade_id"]
    pd.testing.assert_frame_equal(a.sort_values(k).reset_index(drop=True),
                                  b.sort_values(k).reset_index(drop=True), check_dtype=False)
    # bolunmesi gereken satir Lumoda gibi bolunur (tek koliye sigmayan satir)
    f = fizik_kucuk.set_index("urun_id")
    kap = koli_tipi_tablosu().set_index("koli_tipi").hacim_dm3["Küçük"] * s.KOLI_KULLANILABILIR_PAY
    # KUCUK'un haftasinda boyle satir yok: ilk satirin adedi koliyi asacak kadar buyutulur
    g = gel.copy()
    birim = g.urun_id.map(f.hacim_dm3)
    g.loc[g.index[0], "adet"] = int(kap // birim.iloc[0]) + 2
    assert (g.adet * birim > kap).any()  # onkosul: tek "Kucuk" koliye sigmayan satir var
    p = koridor_iade_plani(g, fizik_kucuk, lokasyon, yerlesim_kucuk, koli_tipi="Küçük")
    assert p.groupby("iade_id").adet.sum().reindex(g.iade_id).tolist() == g.adet.tolist()
    assert p.iade_id.duplicated().any()
    assert (p.iade_id == g.iade_id.iloc[0]).sum() >= 2  # buyutulen satir bolundu


@pytest.mark.veri
def test_lumoda_olcumu(iade_olcum_kucuk, iade_plani_kucuk, iade_gelis_kucuk):
    o = iade_olcum_kucuk
    k = o.koli
    for c in ("tarih", "koli_no", "koli_tipi", "hedef_lokasyon_id", "hedef_bolge", "adet",
              "hacim_dolulugu", "agirlik", "kapasite_ihlali", "yerlestirme_m", "dagitim_m",
              "iscilik_sn"):
        assert c in k.columns
    assert not (set(k.columns) & GIZLI_ADLAR)
    assert o.ozet["koli_sayisi"] == len(k) == len(iade_plani_kucuk.drop_duplicates(["tarih", "koli_no"]))
    assert o.ozet["adet"] == k.adet.sum() == iade_gelis_kucuk.adet.sum()
    assert (k.hedef_bolge == "rezerv").all()
    assert ((k.hacim_dolulugu > 0) & (k.hacim_dolulugu <= 1 + 1e-9)).all()
    assert o.ozet["kapasite_ihlali"] == int(k.kapasite_ihlali.sum()) == 0
    assert o.ozet["yerlestirme_m"] == pytest.approx(k.yerlestirme_m.sum())
    assert o.ozet["dagitim_m"] == pytest.approx(k.dagitim_m.sum())
    assert (k.dagitim_m > 0).all()  # karisik koli rezervden raflara dagitilir
    assert o.ozet["dagitim_saat"] == pytest.approx(k.dagitim_m.sum() / s.YURUME_HIZI / 3600)
    assert o.ozet["iscilik_saat"] == pytest.approx(k.iscilik_sn.sum() / 3600)
    assert o.ozet["koli_dolulugu"] == pytest.approx(k.hacim_dolulugu.mean())


@pytest.mark.veri
def test_ayni_plan_ayni_sonuc(iade_plani_kucuk, tablolar_iade_kucuk, iade_olcum_kucuk):
    gunler = sorted(iade_plani_kucuk.tarih.unique())[:20]
    p = iade_plani_kucuk[iade_plani_kucuk.tarih.isin(gunler)]
    a = _olc(p, tablolar_iade_kucuk)
    b = _olc(p.sample(frac=1, random_state=5), tablolar_iade_kucuk)
    pd.testing.assert_frame_equal(a.koli, b.koli)
    assert a.ozet == b.ozet
    # bir gunun olcumu baska gunlerin olculmesinden bagimsiz
    tam = iade_olcum_kucuk.koli
    pd.testing.assert_frame_equal(a.koli, tam[tam.tarih.isin(gunler)].reset_index(drop=True))


def _urun_plani(gelis, yerlesim, koli_tipi, fizik, lokasyon):
    """Elle kurulmus birlestirme: gunde ayni urunun adetleri ayni koliye, koli dogrudan
    urunun toplama gozune (gozu yoksa rezervin ilk gozune)."""
    g = gelis.merge(fizik[["urun_id", "hacim_dm3"]], on="urun_id")
    kap = (koli_tipi_tablosu().set_index("koli_tipi").hacim_dm3[koli_tipi]
           * s.KOLI_KULLANILABILIR_PAY)
    g = g.sort_values(["tarih", "urun_id", "iade_id"]).reset_index(drop=True)
    satir, koli, dolu, onceki = [], -1, 0.0, None
    for r in g.itertuples():
        h = r.adet * r.hacim_dm3
        if (r.tarih, r.urun_id) != onceki or dolu + h > kap:
            koli, dolu = koli + 1, 0.0
        if onceki is None or r.tarih != onceki[0]:
            koli = 0
        onceki = (r.tarih, r.urun_id)
        dolu += h
        satir.append((r.tarih, koli, r.iade_id, r.adet, r.urun_id))
    p = pd.DataFrame(satir, columns=["tarih", "koli_no", "iade_id", "adet", "urun_id"])
    ilk = p.groupby(["tarih", "koli_no"]).urun_id.transform("first")
    goz = lokasyon_ata(yerlesim, ilk.to_numpy(), p.tarih.to_numpy())
    rez0 = lokasyon[lokasyon.bolge == "rezerv"].sort_values("lokasyon_no").lokasyon_id.iloc[0]
    p["hedef_lokasyon_id"] = np.where(pd.isna(goz), rez0, goz)
    p["koli_tipi"] = koli_tipi
    return p[list(PLAN_SUTUNLARI)]


@pytest.mark.veri
def test_motor_yontem_farkini_gorur(iade_plani_kucuk, iade_gelis_kucuk, tablolar_iade_kucuk,
                                   yerlesim_kucuk, fizik_kucuk, lokasyon):
    """Motor yontem farkini gorur. Bir hafta, ayni gunler.

    Elle kurulan urun bazli birlestirme (ayni urun ayni koliye, koli dogrudan urunun
    toplama gozune) Lumoda'dan daha cok koli ve yuruyus uretir: KUCUK'te bir urunun gunde
    ~1 iadesi vardir, koli neredeyse satir basinadir ve toplama gozleri P-IADE'ye
    rezervden uzaktir. Motor bunu oldugu gibi gosterir. Daha az koliyle birlestiren plan
    (Lumoda'nin gelis sirasi, daha buyuk koli) ise koli sayisini ve yerlestirme
    yuruyusunu dusurur; ayiklama ve koliye koyma isciligi iki planda ayni kalir.
    """
    gunler = pd.date_range("2024-03-04", "2024-03-10")
    lum = iade_plani_kucuk[iade_plani_kucuk.tarih.isin(gunler)]
    a = _olc(lum, tablolar_iade_kucuk)
    gel = iade_gelis_kucuk[iade_gelis_kucuk.tarih.isin(gunler)]

    urun = _urun_plani(gel, yerlesim_kucuk, s.LUMODA_IADE_KOLI, fizik_kucuk, lokasyon)
    u = _olc(urun, tablolar_iade_kucuk)
    assert u.ozet["isleme_saat"] == pytest.approx(a.ozet["isleme_saat"])
    assert (u.koli.hedef_bolge == "toplama").all()
    assert u.ozet["dagitim_m"] == 0  # koli dogrudan urununun gozunde
    assert u.ozet["koli_sayisi"] > a.ozet["koli_sayisi"]
    assert u.ozet["yerlestirme_m"] > a.ozet["yerlestirme_m"]

    # rezerv imleci planin ilk gununde basladigi yerden doner: buyuk koli Lumoda'nin ayni
    # haftadan kurulan planiyla (imlec ikisinde de 0'dan) karsilastirilir
    orta = _olc(lumoda_iade_plani(gel, fizik_kucuk, lokasyon), tablolar_iade_kucuk)
    assert orta.ozet["koli_sayisi"] == a.ozet["koli_sayisi"]  # imlec koli sayisini degistirmez
    buyuk = lumoda_iade_plani(gel, fizik_kucuk, lokasyon, koli_tipi="Çok Büyük")
    b = _olc(buyuk, tablolar_iade_kucuk)
    assert b.ozet["isleme_saat"] == pytest.approx(orta.ozet["isleme_saat"])
    assert b.ozet["koli_sayisi"] < orta.ozet["koli_sayisi"]
    assert b.ozet["yerlestirme_m"] < orta.ozet["yerlestirme_m"]
    assert b.ozet["iscilik_saat"] < orta.ozet["iscilik_saat"]


# --- Elle kurulan kucuk dunya (veri gerektirmez) ------------------------------
GUN0 = pd.Timestamp("2024-03-04")
GUN1 = pd.Timestamp("2024-03-05")
GUN5 = pd.Timestamp("2024-03-09")


def _fizik():
    return pd.DataFrame({
        "urun_id": ["U1", "U2", "U3", "U4"],
        "hacim_dm3": [2.0, 4.0, 20.0, 1.0],
        "agirlik_kg": [0.3, 0.5, 2.0, 6.0],
    })


def _gelis():
    # iki gun; G3 tek basina koliye sigmaz (5 x 20 dm3)
    satir = [
        ("O-1", GUN0, 540, "U1", 1, "online"),
        ("O-2", GUN0, 540, "U2", 2, "online"),
        ("O-3", GUN0, 780, "U3", 5, "online"),
        ("O-4", GUN0, 780, "U1", 3, "online"),
        ("K-M001-20240304-U2", GUN0, 960, "U2", 1, "kapali_magaza"),
        ("O-5", GUN1, 540, "U1", 2, "online"),
        ("O-6", GUN1, 960, "U4", 1, "online"),
    ]
    g = pd.DataFrame(satir, columns=list(GELIS_SUTUNLARI))
    g["gelis_dk"] = g.gelis_dk.astype(np.int64)
    g["adet"] = g.adet.astype(np.int64)
    return g


@pytest.fixture(scope="module")
def kucuk_dunya(lokasyon):
    return {"iade_gelis": _gelis(), "urun_fizik": _fizik(), "koli_tipi": koli_tipi_tablosu(),
            "depo_lokasyon": lokasyon, "yerlesim": _yerlesim(["T01-01-1-1", "T01-05-1-1",
                                                               "T03-02-1-1", "T03-10-1-1"])}


def _yerlesim(gozler, urunler=("U1", "U2", "U3", "U4")):
    return pd.DataFrame({"urun_id": list(urunler), "gecerli_bas": s.PENCERE[0],
                         "gecerli_bit": s.PENCERE[1], "lokasyon_id": list(gozler)})


@pytest.fixture(scope="module")
def kucuk_plan(kucuk_dunya, lokasyon):
    return lumoda_iade_plani(kucuk_dunya["iade_gelis"], kucuk_dunya["urun_fizik"], lokasyon)


def test_lumoda_bolme_ve_kapanis(kucuk_plan, lokasyon):
    """Orta koli: 60 x 0,8 = 48 dm3. O-1, O-2 (10 dm3) bir koli; O-3 (100 dm3) tek
    koliye sigmaz: acik koli kapanir, 2+2+1 adede bolunur, son parca acik kalir ve O-4,
    K-... ile dolar. Gun sonu acik koli kapanir; ertesi gun yeni koli."""
    assert s.LUMODA_IADE_KOLI == "Orta"
    p = kucuk_plan
    g0 = p[p.tarih == GUN0]
    kol = g0.groupby("koli_no").iade_id.apply(list).to_dict()
    assert kol == {0: ["O-1", "O-2"], 1: ["O-3"], 2: ["O-3"], 3: ["O-3", "O-4", "K-M001-20240304-U2"]}
    assert g0[g0.iade_id == "O-3"].adet.tolist() == [2, 2, 1]
    g1 = p[p.tarih == GUN1]
    assert g1.koli_no.unique().tolist() == [0]
    # rezerv dongusu gunler boyunca surer: ertesi gunun ilk kolisi 5. goze
    rez = lokasyon[lokasyon.bolge == "rezerv"].sort_values("lokasyon_no").lokasyon_id.tolist()
    assert p.drop_duplicates(["tarih", "koli_no"]).hedef_lokasyon_id.tolist() == rez[:5]


def test_lumoda_agirlik_kapanisi(lokasyon):
    """U4: 1 dm3 ama 6 kg; Orta 15 kg: iki adet sigar, ucuncu adet yeni koli."""
    g = pd.DataFrame([("O-10", GUN0, 540, "U4", 1, "online"),
                      ("O-11", GUN0, 540, "U4", 1, "online"),
                      ("O-12", GUN0, 600, "U4", 1, "online")], columns=list(GELIS_SUTUNLARI))
    p = lumoda_iade_plani(g, _fizik(), lokasyon)
    assert p.groupby("koli_no").adet.sum().tolist() == [2, 1]


def test_iscilik_elle(kucuk_dunya, kucuk_plan, lokasyon):
    """Iscilik = Σ adet x (ayiklama + koliye koyma) + koli x KOLI_KAPAMA_SN + yuruyus / hiz.
    Isci: gun icinde (gelis_dk, iade_id) sirasi mod IADE_ISCI_SAYISI."""
    assert 1 <= s.IADE_ISCI_SAYISI <= MAX_ISCI
    o = _olc(kucuk_plan, kucuk_dunya)
    gz = gizli_gercek(0)
    g = _gelis().sort_values(["tarih", "gelis_dk", "iade_id"])
    rank = g.groupby("tarih").cumcount().to_numpy()
    gun = ((g.tarih - s.PENCERE[0]).dt.days).to_numpy()
    ay, ko = gz.iade_hizi(gun, rank % s.IADE_ISCI_SAYISI)
    isleme = float((g.adet.to_numpy() * (ay + ko)).sum())
    k = kucuk_plan.drop_duplicates(["tarih", "koli_no"])
    hedef = k.hedef_lokasyon_id.to_numpy()
    p = np.full(len(hedef), "P-IADE", dtype=object)
    yur = float((yurume_m(p, hedef, lokasyon) + yurume_m(hedef, p, lokasyon)).sum())
    dag = o.ozet["dagitim_m"]  # degeri test_dagitim_elle sinar
    assert dag > 0
    beklenen = isleme + len(k) * s.KOLI_KAPAMA_SN + (yur + dag) / s.YURUME_HIZI
    assert o.ozet["koli_sayisi"] == len(k) == 5
    assert o.ozet["yerlestirme_m"] == pytest.approx(yur)
    assert o.ozet["iscilik_saat"] == pytest.approx(beklenen / 3600)
    assert o.ozet["isleme_saat"] == pytest.approx(isleme / 3600)
    # koli bazinda dagitim toplamla tutar
    assert o.koli.iscilik_sn.sum() == pytest.approx(beklenen)


def test_ortak_rastgele_sayi(kucuk_dunya, kucuk_plan, lokasyon):
    """Ayni iade her planda ayni isciyle ayni maliyette: farkli kolileme isleme isciligini
    degistirmez; yalniz koli kapama ve yuruyus degisir. Yollar farkli cekilis gorur."""
    tek = kucuk_plan.copy()
    tek["koli_no"] = np.arange(len(tek))  # her satir kendi kolisi
    tek["hedef_lokasyon_id"] = "T01-01-1-1"
    a = _olc(kucuk_plan, kucuk_dunya)
    b = _olc(tek, kucuk_dunya)
    assert a.ozet["isleme_saat"] == pytest.approx(b.ozet["isleme_saat"])
    assert b.ozet["koli_sayisi"] == len(tek) > a.ozet["koli_sayisi"]
    c = _olc(kucuk_plan, kucuk_dunya, yol=1)
    assert c.ozet["isleme_saat"] != pytest.approx(a.ozet["isleme_saat"])
    assert c.ozet["yerlestirme_m"] == pytest.approx(a.ozet["yerlestirme_m"])


def test_kapasite_ihlali_sayilir(kucuk_dunya, kucuk_plan):
    """Toplama gozu 280 dm3: ayni gun ayni goze 5 Orta koli (300 dm3) ihlal; hata degil."""
    p = kucuk_plan.copy()
    g0 = p.tarih == GUN0
    p.loc[g0, "hedef_lokasyon_id"] = "T01-01-1-1"
    o = _olc(p, kucuk_dunya)
    assert o.ozet["kapasite_ihlali"] == 0  # gun 0: 4 koli = 240 dm3
    p.loc[~g0, "hedef_lokasyon_id"] = "T01-01-1-1"  # ertesi gunun kolisi ayni goze: ayri gun
    o = _olc(p, kucuk_dunya)
    assert o.ozet["kapasite_ihlali"] == 0
    # ayni gunde 5. koli: O-4'u ayri koliye al
    p2 = kucuk_plan.copy()
    p2.loc[p2.tarih == GUN0, "hedef_lokasyon_id"] = "T01-01-1-1"
    i = p2.index[(p2.iade_id == "O-4")][0]
    p2.loc[i, "koli_no"] = 9
    o = _olc(p2, kucuk_dunya)
    assert o.ozet["kapasite_ihlali"] == 5 == int(o.koli.kapasite_ihlali.sum())
    assert (o.koli.hedef_bolge[o.koli.tarih == GUN0] == "toplama").all()


def test_eksik_adet_hata(kucuk_dunya, kucuk_plan):
    """Review Focus 4: eksik, tekrar eden, fazla ya da eksik adetli iade -> ValueError."""
    p = kucuk_plan
    with pytest.raises(ValueError, match="eksik"):
        _olc(p[p.iade_id != "O-2"], kucuk_dunya)
    with pytest.raises(ValueError, match="tekrar"):
        _olc(pd.concat([p, p.iloc[[0]]], ignore_index=True), kucuk_dunya)
    q = p.copy()
    q.loc[q.index[0], "adet"] += 1
    with pytest.raises(ValueError, match="tekrar|fazla"):
        _olc(q, kucuk_dunya)
    q = p.copy()
    i = q.index[q.iade_id == "O-4"][0]
    q.loc[i, "adet"] -= 1
    with pytest.raises(ValueError, match="eksik"):
        _olc(q, kucuk_dunya)
    # ayni iade baska kolide de olsa fazla adet tekrardir
    q = pd.concat([p, p[p.iade_id == "O-1"].assign(koli_no=7)], ignore_index=True)
    with pytest.raises(ValueError, match="tekrar|fazla"):
        _olc(q, kucuk_dunya)
    # olculen gunun bir iadesi hic yok (gunler ile)
    with pytest.raises(ValueError, match="eksik"):
        _olc(p[p.tarih == GUN0], kucuk_dunya, gunler=[GUN0, GUN1])
    with pytest.raises(ValueError, match="bos plan"):
        _olc(p.iloc[:0], kucuk_dunya)
    with pytest.raises(ValueError, match="plan satiri yok"):
        _olc(p, kucuk_dunya, gunler=[GUN5])


def test_plan_hatalari(kucuk_dunya, kucuk_plan):
    p = kucuk_plan

    def bozuk(**degis):
        q = p.copy()
        for c, v in degis.items():
            q.loc[q.index[0], c] = v
        return q

    with pytest.raises(ValueError, match="bilinmeyen iade_id"):
        _olc(bozuk(iade_id="O-999"), kucuk_dunya)
    with pytest.raises(ValueError, match="bilinmeyen koli_tipi"):
        _olc(bozuk(koli_tipi="Dev"), kucuk_dunya)
    with pytest.raises(ValueError, match="bilinmeyen hedef_lokasyon_id"):
        _olc(bozuk(hedef_lokasyon_id="P-IADE"), kucuk_dunya)
    with pytest.raises(ValueError, match="gelis gunu"):
        _olc(bozuk(tarih=GUN1), kucuk_dunya)
    with pytest.raises(ValueError, match="eksik sutun"):
        _olc(p.drop(columns="koli_tipi"), kucuk_dunya)
    with pytest.raises(ValueError, match="bos deger"):
        _olc(bozuk(hedef_lokasyon_id=None), kucuk_dunya)
    with pytest.raises(ValueError, match="adet"):
        q = p.copy()
        q["adet"] = q.adet.astype(float)
        q.loc[q.index[0], "adet"] = 0.5
        _olc(q, kucuk_dunya)
    # koli icinde tek koli_tipi ve tek hedef
    q = p.copy()
    k0 = q.index[(q.tarih == GUN0) & (q.koli_no == 0)]
    q.loc[k0[0], "koli_tipi"] = "Büyük"
    with pytest.raises(ValueError, match="koli_tipi"):
        _olc(q, kucuk_dunya)
    q = p.copy()
    q.loc[k0[0], "hedef_lokasyon_id"] = "T01-01-1-1"
    with pytest.raises(ValueError, match="hedef"):
        _olc(q, kucuk_dunya)


def test_koli_kapasitesi_kapisi(kucuk_dunya, kucuk_plan):
    """Asiri dolu koli adalet kapisidir: hacim ya da agirlik asimi ValueError."""
    p = kucuk_plan.copy()
    k1 = (p.tarih == GUN0) & (p.koli_no == 1)
    p.loc[k1, "hedef_lokasyon_id"] = p.hedef_lokasyon_id.iloc[0]
    p.loc[k1, "koli_no"] = 0  # 10 + 40 = 50 dm3 > 48
    with pytest.raises(ValueError, match="hacim"):
        _olc(p, kucuk_dunya)
    # kucuk koli de olsa ayni kural: Küçük 30 x 0,8 = 24 dm3 < O-3'un iki adedi (40)
    q = kucuk_plan.copy()
    q["koli_tipi"] = "Küçük"
    with pytest.raises(ValueError, match="hacim"):
        _olc(q, kucuk_dunya)
    # agirlik: U4 6 kg; Orta 15 kg, uc adet 18 kg
    d = dict(kucuk_dunya)
    g = d["iade_gelis"].copy()
    g.loc[g.iade_id == "O-6", "adet"] = 3
    d["iade_gelis"] = g
    r = kucuk_plan.copy()
    r.loc[r.iade_id == "O-6", "adet"] = 3
    with pytest.raises(ValueError, match="agirlik"):
        _olc(r, d)


# --- R11: rafa dagitim (elle hesaplanir) -------------------------------------
def _mini_lokasyon():
    """Rezerv R (10, 5); toplama A (1,5; 2), B (1,5; 8) bir koridorda, C (4,5; 3),
    D (4,5; 9) yanindaki koridorda. Koridor boyu KORIDOR_BOYU_M (36,4 m)."""
    satir = [("A", 0, "toplama", 1, 1.5, 2.0), ("B", 1, "toplama", 1, 1.5, 8.0),
             ("C", 2, "toplama", 2, 4.5, 3.0), ("D", 3, "toplama", 2, 4.5, 9.0),
             ("R", 4, "rezerv", 1, 10.0, 5.0)]
    d = pd.DataFrame(satir, columns=["lokasyon_id", "lokasyon_no", "bolge", "koridor", "x", "y"])
    d["raf"], d["seviye"], d["goz"], d["hacim_dm3"] = 1, 1, 1, 10_000.0
    return d


def test_dagitim_elle():
    """Dagitim: hedef -> farkli toplama gozleri (motorun S sirasi: koridor artan, yon her
    koridorda doner) -> hedef. Planin satir sirasi rotayi degistirmez.
      Koli 0 (R'de; P1..P4 + ikinci P1): R->A 8,5+7=15,5; A->B 6; B->D 3+17=20; D->C 6;
        C->R 5,5+8=13,5. Toplam 61.
      Koli 1 (A'da; P1 ve P3): A->C->A = 2 x (3+5) = 16.
      Koli 2 (A'da; yalniz P1): 0."""
    lok = _mini_lokasyon()
    urunler = ["P1", "P2", "P3", "P4"]
    fiz = pd.DataFrame({"urun_id": urunler, "hacim_dm3": 1.0, "agirlik_kg": 0.1})
    gel = pd.DataFrame({
        "iade_id": [f"O-{i}" for i in range(8)], "tarih": GUN0,
        "gelis_dk": np.int64(540), "urun_id": ["P4", "P1", "P3", "P2", "P1", "P1", "P3", "P1"],
        "adet": np.int64(1), "kaynak": "online"})[list(GELIS_SUTUNLARI)]
    tab = {"iade_gelis": gel, "urun_fizik": fiz, "koli_tipi": koli_tipi_tablosu(),
           "depo_lokasyon": lok, "yerlesim": _yerlesim(list("ABCD"), urunler)}
    plan = pd.DataFrame({
        "tarih": GUN0, "koli_no": [0, 0, 0, 0, 0, 1, 1, 2], "koli_tipi": "Orta",
        "iade_id": gel.iade_id, "adet": np.int64(1),
        "hedef_lokasyon_id": ["R"] * 5 + ["A"] * 3})
    o = _olc(plan, tab)
    assert o.koli.dagitim_m.tolist() == pytest.approx([61.0, 16.0, 0.0])
    assert o.ozet["dagitim_m"] == pytest.approx(77.0)
    assert o.ozet["dagitim_saat"] == pytest.approx(77.0 / s.YURUME_HIZI / 3600)
    karisik = _olc(plan.sample(frac=1, random_state=1), tab)
    assert karisik.koli.dagitim_m.tolist() == pytest.approx([61.0, 16.0, 0.0])
    # iscilik dagitimi tasir
    bos = o.ozet["isleme_saat"] + o.ozet["kapama_saat"] + o.ozet["yerlestirme_saat"]
    assert o.ozet["iscilik_saat"] == pytest.approx(bos + 77.0 / s.YURUME_HIZI / 3600)


def test_gozsuz_urun_hata(kucuk_dunya, kucuk_plan):
    d = dict(kucuk_dunya)
    d["yerlesim"] = d["yerlesim"][d["yerlesim"].urun_id != "U3"]
    with pytest.raises(ValueError, match="gozu olmayan"):
        _olc(kucuk_plan, d)

"""K4: dalgalar kargo kesimine göre kapanır, son dakikaların siparişi beklemez, kuyruk en geç başlama anıyla."""

import dataclasses

import numpy as np
import pandas as pd
import pytest
from gelecek import DK, T_LISTESI, gelecek_testi
from oyuncak import BUYUK, PENCERE

from perakende_veri.lojistik import sabitler as ls
from toplama_opt import girdi, kesim, kollar, olcu, yurume
from toplama_opt.ayar import Ayar
from toplama_opt.sabitler import AYIRMA_SN, KAL, PLAN_HIZI_M_SN, PLAN_SATIR_SN

KIMLIK = ["emir_id", "urun_id", "lokasyon_id", "zincir"]
GUN = girdi.GUN
AYARLAR = (Ayar(dalga_dk=15, son_dk=15, aksam_dalga_dk=120),
           Ayar(dalga_dk=60, son_dk=30, aksam_dalga_dk=360, aksam_ertele=True),
           Ayar(dalga_dk=30, son_dk=0, aksam_dalga_dk=60))


def _metin(plan):
    return plan.astype({c: object for c in KIMLIK})


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, *PENCERE)


def _planla(g, ayar):
    return _metin(kollar.KOLLAR["K4"].planla(g, ayar))


def _siparisler(g, plan):
    """Online sipariş başına plandaki iş günü, serbest an, öncelik ve turundaki sipariş sayısı."""
    p = plan[plan.emir_id.str.startswith("O-")]
    p = p.assign(boy=p.groupby(["tarih", "tur_no"]).emir_id.transform("nunique")).drop_duplicates("emir_id")
    return p.set_index("emir_id")[["tarih", "serbest_dk", "oncelik", "boy"]].join(
        g.emir[g.emir.online].astype({"emir_id": object}).set_index("emir_id").rename(columns={"tarih": "dusme_gunu"}))


# --- takvim ---------------------------------------------------------------------------
def test_kesim_oncesi_kapanislar():
    """Vardiya başı, her `dalga_dk`, son kapanış kesimden `son_dk` önce; kesimde ya da sonra kapanış yok."""
    def k(*a):
        return kesim.kesim_oncesi(*a).tolist()

    assert k(360, 1320, 960, 120, 60) == [360, 480, 600, 720, 840, 900]
    assert k(360, 1320, 960, 120, 120)[-2:] == [720, 840]  # dalga aralığa denk gelince tekrar etmez
    assert k(360, 1320, 960, 120, 0) == k(360, 1320, 960, 120, 1) == [360, 480, 600, 720, 840, 959]
    assert k(360, 1320, 1400, 480, 15) == [360, 840, 1319]  # kesim vardiyadan sonra
    assert k(360, 1320, 960, 120, 700) == [360]  # vardiya başından önce kapanış olmaz
    with pytest.raises(ValueError):
        k(360, 1320, 960, 0, 15)


def test_kesim_sonrasi_kapanislar():
    """Kesimden sonra her `aksam_dalga_dk`; sonuncusu vardiya bitişinden 1 dk önce."""
    def k(*a):
        return kesim.kesim_sonrasi(*a).tolist()

    assert k(1320, 960, 120) == [1080, 1200, 1319]
    assert k(1320, 960, 360) == k(1320, 960, 5000) == [1319]
    with pytest.raises(ValueError):
        k(1320, 960, 0)


@pytest.mark.parametrize("ayar", AYARLAR)
def test_k4_dalgalar(oyuncak, g, ayar):
    """Her siparişin günü ve serbest anı, kuralın elle yazımıyla aynıdır. Motor planı ölçer."""
    plan = kollar.KOLLAR["K4"].planla(g, ayar)
    s = _siparisler(g, _metin(plan))
    assert set(s.index) == set(g.emir.emir_id[g.emir.online])
    son = 960 - max(ayar.son_dk, 1)
    once = [*range(360, son, ayar.dalga_dk), son]
    sonra = [*range(960 + ayar.aksam_dalga_dk, 1319, ayar.aksam_dalga_dk), 1319]
    tek = 0
    for r in s.itertuples():
        gun, dk, bekler = r.is_gunu, r.etkin_dk, True
        if dk < 960:
            bekler = dk < son
            an = min(k for k in once if k >= dk) if bekler else dk
        elif ayar.aksam_ertele and gun < g.gunler[-1]:
            gun, an, dk = gun + GUN, 360, dk - 1440
        else:
            an = min(k for k in sonra if k >= dk)
        if r.Index == BUYUK:
            an, bekler = dk, False
        assert (r.tarih, r.serbest_dk) == (gun, an), r.Index
        assert bekler or r.boy == 1, r.Index
        tek += not bekler
    assert tek > 4 and (s.boy > 1).sum() > 100
    o = olcu.olc(plan, olcu.pencere_verisi(oyuncak, *PENCERE, AYIRMA_SN), 0)
    assert o["olculmeyen_satir"] == 0 and o["emir"] == len(g.emir)


# --- kesim ----------------------------------------------------------------------------
def test_kesim_oncesi_beklemez(g):
    """15:50'de düşen sipariş tek emirli turda 950'de serbesttir: aralık 15:50'de başlasa da önce başlasa da.
    Aralık kısaysa dalgaya girer."""
    for son_dk, tek in ((10, True), (15, True), (60, True), (5, False)):
        s = _siparisler(g, _planla(g, Ayar(dalga_dk=60, son_dk=son_dk)))
        a = s[s.dusme_dk == 950]
        assert len(a) >= len(g.gunler)
        assert (a.serbest_dk == (950 if tek else 955)).all() and (not tek or (a.boy == 1).all())
        assert (s[s.dusme_dk == 959].serbest_dk == 959).all() and (s[s.dusme_dk == 959].boy == 1).all()


@pytest.mark.parametrize("son_dk", [0, 1, 15, 60])
def test_kesimden_sonra_kapanan_dalgada_erken_siparis_yok(g, son_dk):
    """Kesimi iş gününde olan hiçbir sipariş kesimde ya da sonra kapanan bir dalgayı beklemez."""
    s = _siparisler(g, _planla(g, Ayar(dalga_dk=60, son_dk=son_dk, aksam_dalga_dk=120)))
    bugun = s.etkin_kesim_dk < 1440
    assert (s.serbest_dk[bugun] < s.etkin_kesim_dk[bugun]).all() and bugun.sum() > 100
    assert (s.serbest_dk[~bugun] > 960).all()


# --- akşam ----------------------------------------------------------------------------
def test_aksam_ertele_ve_son_gun(g):
    """Kesimden sonra düşen ertesi günün ilk dalgasına, gece siparişlerinin yanına girer; önceliği o günün
    kesiminedir. Pencerenin son gününde akşam dalgaları kalır."""
    ayar = Ayar(dalga_dk=60, son_dk=15, aksam_dalga_dk=120, aksam_ertele=True)
    plan = _planla(g, ayar)
    s = _siparisler(g, plan).drop(BUYUK)
    a = s[(s.etkin_dk >= 960)]
    son = a.is_gunu == g.gunler[-1]
    assert son.sum() > 5 and (~son).sum() > 20
    assert (a.tarih[~son] == a.is_gunu[~son] + GUN).all() and (a.serbest_dk[~son] == 360).all()
    assert (a.oncelik[~son] < 960).all() and (a.oncelik[~son] > 900).all()
    assert (a.tarih[son] == a.is_gunu[son]).all() and set(a.serbest_dk[son]) <= {1080, 1200, 1319}
    assert (a.oncelik[son] > 2340).all()
    # ertelenen, gece düşen ve sabaha karşı düşen aynı turda
    p = plan[plan.emir_id.str.startswith("O-")]
    tur = p.assign(ertelenen=p.emir_id.isin(a.index[~son])).groupby(["tarih", "tur_no"]).ertelenen.agg(["any", "all"])
    assert (tur["any"] & ~tur["all"]).any()
    b = _siparisler(g, _planla(g, dataclasses.replace(ayar, aksam_ertele=False)))
    assert (b.tarih == b.is_gunu).all()


def test_ertesi_gun_yoksa_ertelenmez(g):
    """Ertesi günü girdide olmayan ya da vardiyasız olan gün ertelenmez."""
    ayar = Ayar(son_dk=15, aksam_ertele=True)
    v = g.vardiya
    for k, kalan in ((girdi.gune_kes(g, ["2023-03-04", "2023-03-06", "2023-03-07"]), "2023-03-04"),
                     (dataclasses.replace(g, vardiya=v[v.haftanin_gunu != 6]), "2023-03-04")):
        a = _siparisler(k, _planla(k, ayar)).query("etkin_dk >= 960")
        d = a[a.is_gunu == kalan]
        assert len(d) > 5 and (d.tarih == d.is_gunu).all()
        d = a[a.is_gunu == "2023-03-06"]
        assert len(d) > 5 and (d.tarih == d.is_gunu + GUN).all()


def test_ertelenen_buyuk_siparis(oyuncak):
    """Akşam düşen, arabaya sığmayan sipariş ertesi güne tek başına kalır: dalga beklemez (serbest anı düşme
    anıdır, ertesi güne göre eksi), önceliği ertesi günün kesiminedir. Motor planı kabul eder."""
    e = oyuncak.tablolar["toplama_emri"].copy()
    e.loc[e.emir_id == BUYUK, ["dusme_dk", "kesim_dk"]] = 1000, 2400
    v = dataclasses.replace(oyuncak, tablolar={**oyuncak.tablolar, "toplama_emri": e})
    k = girdi.kol_girdisi(v, *PENCERE)
    st = k.satir[k.satir.emir_id == BUYUK]
    metre = yurume.en_kisa_m(np.zeros(1, int), st.x.to_numpy(), st.y.to_numpy(), 1)[0]
    for ertele, gun, serbest, kesim_dk in ((True, "2023-03-06", 1000 - 1440, 960), (False, "2023-03-05", 1000, 2400)):
        plan = kollar.KOLLAR["K4"].planla(k, Ayar(son_dk=15, aksam_dalga_dk=120, aksam_ertele=ertele))
        r = _siparisler(k, _metin(plan)).loc[BUYUK]
        assert (r.tarih, r.serbest_dk, r.boy) == (pd.Timestamp(gun), serbest, 1)
        assert r.oncelik == pytest.approx(kesim_dk - (metre / PLAN_HIZI_M_SN + PLAN_SATIR_SN) / 60)
        o = olcu.olc(plan, olcu.pencere_verisi(v, *PENCERE, AYIRMA_SN), 0)
        assert o["olculmeyen_satir"] == 0 and o["emir"] == len(k.emir)


# --- öncelik --------------------------------------------------------------------------
def _elle_veri(oyuncak):
    """Cumartesi ve pazar, elle seçilmiş gözlerde altı emir. P-SEVK (24, −7); koridor k'nin x'i 1,5 + 3k,
    raf r'nin y'si 0,7 + 1,4r."""
    lok = oyuncak.tablolar["depo_lokasyon"]
    lok = lok[lok.bolge == "toplama"]
    goz, urun, fizik, emir, satir = {}, 0, [], [], []

    def ekle(emir_id, gun, dusme, yerler, hacim=1.0):
        nonlocal urun
        magaza = emir_id[0] == "M"
        emir.append((emir_id, *(("magaza", "M001") if magaza else ("online", "ONL")), pd.Timestamp(gun), dusme,
                     1080 if magaza else 960 + 1440 * (dusme >= 960)))
        for yer in yerler:
            i = goz[yer] = goz.get(yer, -1) + 1  # aynı rafın sıradaki gözü
            d = lok[np.isclose(lok.x, 1.5 + 3 * yer[0]) & np.isclose(lok.y, 0.7 + 1.4 * yer[1])]
            fizik.append((f"U{urun:03d}", hacim, 0.3, True, False))
            satir.append((emir_id, f"U{urun:03d}", 1, d.lokasyon_id.iloc[i]))
            urun += 1

    ekle("M-T000001", "2023-03-04", 360, [(7, 0), (8, 10)], hacim=300.0)  # iki araba
    ekle("O-A", "2023-03-04", 955, [(7, 0)])
    ekle("O-B", "2023-03-04", 850, [(0, 25)])
    ekle("O-C", "2023-03-04", 890, [(0, 25), (0, 25)])
    ekle("O-D", "2023-03-04", 1000, [(8, 10)])
    ekle("O-E", "2023-03-04", 1380, [(7, 0)])
    return dataclasses.replace(oyuncak, tablolar={
        **oyuncak.tablolar,
        "toplama_emri": pd.DataFrame(emir, columns=["emir_id", "tip", "hedef", "tarih", "dusme_dk", "kesim_dk"]),
        "toplama_satiri": pd.DataFrame(satir, columns=["emir_id", "urun_id", "adet", "lokasyon_id"]),
        "urun_fizik": pd.DataFrame(fizik, columns=["urun_id", "hacim_dm3", "agirlik_kg", "katlanabilir", "askili"])})


def test_oncelik_kesimden(oyuncak):
    """Öncelik = kesim − zincirin planlanan süresi (dk). Yürüyüşler elle: (7, 0) 2 × (7 + 1,5 + 0,7) = 18,4 m;
    (8, 10) 2 × (7 + 1,5 + 14,7) = 46,4 m; (0, 25) 2 × (7 + 22,5 + 35,7) = 130,4 m. Satır başına 35 sn."""
    assert (PLAN_SATIR_SN, PLAN_HIZI_M_SN) == (35, 1.0)
    k = girdi.kol_girdisi(_elle_veri(oyuncak), "2023-03-04", "2023-03-05")
    sn = {"M-T000001": 18.4 + 46.4 + 2 * 35,          # iki turun toplamı; mağaza ayırma yapmaz
          "O-A": 18.4 + 35, "O-E": 18.4 + 35, "O-D": 46.4 + 35,
          "O-B": 130.4 + 3 * 35 + 3 * 10, "O-C": 130.4 + 3 * 35 + 3 * 10}  # birlikte, ayrılan 3 satır
    for ertele, d_kesim in ((False, 2400), (True, 960)):
        p = _planla(k, Ayar(dalga_dk=60, son_dk=15, aksam_dalga_dk=120, aksam_ertele=ertele))
        assert p[p.emir_id.isin(["O-B", "O-C"])].tur_no.nunique() == 1 and p.zincir.nunique() == 5
        assert p[p.emir_id == "M-T000001"].tur_no.nunique() == 2
        o = p.groupby("emir_id").oncelik.agg(["min", "max"])
        kesim_dk = {"M-T000001": 1080, "O-D": d_kesim}
        for emir_id, s in sn.items():
            assert o.loc[emir_id].tolist() == pytest.approx([kesim_dk.get(emir_id, 960) - s / 60] * 2, abs=1e-9)
    p = _planla(k, Ayar(dalga_dk=60, son_dk=15, ayirma_sn=0))  # planlayanın bildiği ayırma süresi
    assert p[p.emir_id == "O-B"].oncelik.item() == pytest.approx(960 - (130.4 + 105) / 60)


def test_oncelik_zincirde_tek(g):
    p = _planla(g, AYARLAR[0])
    assert (p.groupby("zincir").oncelik.nunique() == 1).all() and p.oncelik.notna().all()
    # mağaza emrinin bütün turları sayılır
    m = p[p.emir_id.str.startswith("M-")].groupby("emir_id").agg(oncelik=("oncelik", "first"), satir=("sira", "size"))
    assert (1080 - m.oncelik > m.satir * PLAN_SATIR_SN / 60).all() and (m.satir >= 60).all()


# --- ortak sınavlar --------------------------------------------------------------------
def test_k4_magaza_ayni(g):
    """Mağaza turları K1'inkidir."""
    a, b = (_metin(kollar.KOLLAR[ad].planla(g, AYARLAR[1])) for ad in ("K1", "K4"))
    a, b = (p[p.emir_id.str.startswith("M-")].reset_index(drop=True) for p in (a, b))
    for p in (a, b):
        p["tur_no"] = p.groupby(["tarih", "tur_no"]).ngroup()
    assert len(a) > 200 and (b.serbest_dk == 360).all()
    pd.testing.assert_frame_equal(a, b[a.columns])


@pytest.mark.parametrize("ayar", AYARLAR)
def test_gelecegi_gormez(ayar, oyuncak, g):
    # ilk an 05:59'dur: o ana kadar hiçbir dalga kapanmamıştır
    a = gelecek_testi(kollar.KOLLAR["K4"], g, ayar, T_LISTESI[1:], oyuncak)
    assert "oncelik" in a and (a.groupby("tur_no").emir_id.nunique() > 1).sum() > 5


@pytest.mark.parametrize("ayar", AYARLAR[:2], ids=["ertelemesiz", "ertelemeli"])
def test_gelecek_testi_onceligi_yakalar(ayar, oyuncak, g):
    """Negatif kontrol: turları doğru, önceliği penceredeki emir sayısından azıcık etkilenen kol."""
    def sizan(k, ayar):
        p = kollar.KOLLAR["K4"].planla(k, ayar)
        return p.assign(oncelik=p.oncelik + 1e-6 * len(k.emir))

    with pytest.raises(AssertionError, match='sizan, t = .*\n*.*"oncelik"'):
        gelecek_testi(kollar.FonksiyonKol("sizan", sizan), g, ayar, T_LISTESI[1:], oyuncak)


def test_belirlenimci(oyuncak, g):
    ayar = AYARLAR[1]
    once = g.emir.copy()
    a = kollar.KOLLAR["K4"].planla(g, ayar)
    pd.testing.assert_frame_equal(a, kollar.KOLLAR["K4"].planla(g, ayar))
    pd.testing.assert_frame_equal(g.emir, once)
    tb = {**oyuncak.tablolar, "toplama_emri": oyuncak.tablolar["toplama_emri"].sample(frac=1, random_state=2)}
    g2 = girdi.kol_girdisi(dataclasses.replace(oyuncak, tablolar=tb), *PENCERE)
    pd.testing.assert_frame_equal(_metin(a), _metin(kollar.KOLLAR["K4"].planla(g2, ayar)), check_exact=True)


# --- TAM ------------------------------------------------------------------------------
@pytest.mark.veri
def test_plan_satir_sn():
    """`PLAN_SATIR_SN`, deponun kendi 2023 kaydından: (Σ tur süresi − Σ yürüme / 1 m/sn) / Σ satır, 5'e yuvarlı."""
    d = pd.read_parquet(ls.CIKTI_DIZINI / "parquet" / "toplama_gerceklesen.parquet",
                        columns=["tarih", "bas_dk", "bit_dk", "satir", "yurume_m"],
                        filters=[("tarih", ">=", pd.Timestamp(KAL[0])), ("tarih", "<=", pd.Timestamp(KAL[1]))])
    assert d.tarih.dt.year.unique().tolist() == [2023] and len(d) > 1_000_000
    sn = (60 * (d.bit_dk - d.bas_dk).sum() - d.yurume_m.sum() / PLAN_HIZI_M_SN) / d.satir.sum()
    assert PLAN_SATIR_SN == 5 * round(sn / 5)


@pytest.mark.veri
@pytest.mark.parametrize("bas, bit", [("2023-08-20", "2023-08-22"), ("2023-10-30", "2023-11-02"),
                                      ("2023-12-30", "2024-01-02")], ids=["yerlesim", "ay", "yil"])
def test_yerlesim_degisim_gunu(bas, bit):
    """Motor ertelemeli planı kabul eder: yerleşimin değiştiği gün (21 Ağustos), ay ve yıl sonu pencerenin
    içindeyken. Yalnız kabul sınanır, sonuç okunmaz."""
    v = olcu.pencere_oku(bas, bit)
    k = girdi.kol_girdisi(v, bas, bit)
    plan = kollar.KOLLAR["K4"].planla(k, Ayar(dalga_dk=60, son_dk=30, aksam_dalga_dk=120, aksam_ertele=True))
    s = _siparisler(k, _metin(plan))
    ertelenen = s[s.tarih > s.is_gunu]
    assert (ertelenen.groupby("is_gunu").size() > 100).tolist() == [True] * (len(k.gunler) - 1)
    o = olcu.olc(plan, olcu.pencere_verisi(v, bas, bit, AYIRMA_SN), 0)
    assert o["olculmeyen_satir"] == 0 and o["emir"] == len(k.emir) and o["gun"] == len(k.gunler)
    if bas == "2023-08-20":
        # eski yerleşimin siparişi, yeni yerleşimin siparişiyle aynı turda
        p = _metin(plan)
        p = p[(p.tarih == "2023-08-21") & p.emir_id.str.startswith("O-")]
        eski = p.emir_id.map(s.dusme_gunu) < "2023-08-21"
        tur = eski.groupby(p.tur_no).agg(["any", "all"])
        assert (tur["any"] & ~tur["all"]).sum() > 5

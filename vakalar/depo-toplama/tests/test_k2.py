"""K2: online siparişler geliş sırasıyla gruplanır. `planla_gruplar`'ın sözleşmesi de buradadır."""

import dataclasses

import numpy as np
import pandas as pd
import pytest
from gelecek import DK, gelecek_testi
from oyuncak import BUYUK, PAZARTESI, PENCERE

from toplama_opt import girdi, gruplama, kollar, olcu
from toplama_opt.ayar import Ayar
from toplama_opt.sabitler import AYIRMA_SN, EN_COK_SIPARIS

KIMLIK = ["emir_id", "urun_id", "lokasyon_id", "zincir"]
ARABA = 480.0


def _metin(plan):
    return plan.astype({c: object for c in KIMLIK})


@pytest.fixture(scope="module")
def hacimli(oyuncak):
    """Aynı katman, ürünler 20 kat hacimli: grubu çoğu kez araba kapatır, sığmayan siparişler de vardır."""
    f = oyuncak.tablolar["urun_fizik"]
    return dataclasses.replace(oyuncak, tablolar={**oyuncak.tablolar, "urun_fizik": f.assign(hacim_dm3=f.hacim_dm3 * 20)})


@pytest.fixture(scope="module")
def g(oyuncak):
    return girdi.kol_girdisi(oyuncak, *PENCERE)


@pytest.fixture(scope="module")
def gh(hacimli):
    return girdi.kol_girdisi(hacimli, *PENCERE)


def _elle_gruplar(veri, n):
    """Kuralın tablolardan, vakadan bağımsız yazımı: (üyeler, kapanış anı) ve tek başına sığmayanlar."""
    e = veri.tablolar["toplama_emri"]
    e = e[e.tip == "online"].assign(an=lambda d: d.tarih + pd.to_timedelta(d.dusme_dk, unit="min"))
    bas, bit = pd.Timestamp(PENCERE[0]), pd.Timestamp(PENCERE[1]) + 1320 * DK
    e = e[(e.an >= bas - 120 * DK) & (e.an < bit)].sort_values(["an", "emir_id"])
    s = veri.tablolar["toplama_satiri"].merge(veri.tablolar["urun_fizik"], on="urun_id")
    hacim = (s.adet * s.hacim_dm3).groupby(s.emir_id).sum()
    gruplar, acik, dolu, buyuk = [], [], 0.0, []
    for r in e.itertuples():
        v = hacim[r.emir_id]
        if v > ARABA:
            buyuk.append(r.emir_id)
            continue
        if acik and dolu + v > ARABA:
            gruplar.append((tuple(acik), r.an))
            acik, dolu = [], 0.0
        acik.append(r.emir_id)
        dolu += v
        if len(acik) == n:
            gruplar.append((tuple(acik), r.an))
            acik, dolu = [], 0.0
    if acik:
        gruplar.append((tuple(acik), bit - 1 * DK))
    return gruplar, buyuk


@pytest.mark.parametrize("katman, n", [("oyuncak", 3), ("oyuncak", 20), ("hacimli", 2), ("hacimli", 20)])
def test_k2_n_ve_hacim(katman, n, request):
    """Gruplar ve kapanış anları kuralın elle yazımıyla aynıdır: n'inci emirde ya da sığmayan emrin
    düşme anında. Hiçbir çok satırlı tur arabayı aşmaz."""
    veri = request.getfixturevalue(katman)
    k = girdi.kol_girdisi(veri, *PENCERE)
    p = _metin(kollar.KOLLAR["K2"].planla(k, Ayar(n=n)))
    gruplar, buyuk = _elle_gruplar(veri, n)
    on = p[p.emir_id.str.startswith("O-") & ~p.emir_id.isin(buyuk)]
    an = on.tarih + pd.to_timedelta(on.serbest_dk, unit="min")
    bizim = {(frozenset(d.emir_id), an[d.index[0]]) for _, d in on.groupby(["tarih", "tur_no"])}
    assert bizim == {(frozenset(u), a) for u, a in gruplar}
    boy = [len(u) for u, _ in gruplar]
    assert max(boy) <= n and (max(boy) == n) == (katman == "oyuncak" or n == 2)
    if katman == "hacimli":
        assert len(buyuk) > 2 and sum(b < n for b in boy) > 5  # araba gerçekten kapatıyor
    # iş günü kapanış anının doğal günüdür
    np.testing.assert_array_equal(on.tarih, (an + 120 * DK).dt.normalize())
    # araba
    hacim = p.merge(veri.tablolar["urun_fizik"], on="urun_id").eval("v = adet * hacim_dm3").groupby(["tarih", "tur_no"]).v
    assert hacim.sum()[hacim.size() > 1].max() <= ARABA + 1e-9


def test_buyuk_siparis_tek_basina(oyuncak, g, hacimli, gh):
    """Tek başına sığmayan sipariş gruplanmaz, düştüğü anda serbesttir ve açık grubu kapatmaz:
    tablodan silinirse öbür turlar değişmez. Çok satırlıysa araba araba bölünür, zinciri tektir."""
    ayar = Ayar(n=5)
    p = _metin(gruplama.k2_gruplama(g, ayar))
    b = p[p.emir_id == BUYUK]
    assert len(b) == 1 and b.zincir.item() == BUYUK
    assert (b.tarih.item(), b.serbest_dk.item()) == (pd.Timestamp("2023-03-05"), 600)
    assert (p.set_index(["tarih", "tur_no"]).index == (b.tarih.item(), b.tur_no.item())).sum() == 1

    tb = oyuncak.tablolar
    siz = dataclasses.replace(oyuncak, tablolar={
        **tb, **{ad: tb[ad][tb[ad].emir_id != BUYUK] for ad in ("toplama_emri", "toplama_satiri")}})
    q = _metin(gruplama.k2_gruplama(girdi.kol_girdisi(siz, *PENCERE), ayar))
    pd.testing.assert_frame_equal(p[p.emir_id != BUYUK].drop(columns="tur_no").reset_index(drop=True),
                                  q.drop(columns="tur_no"))

    p = _metin(gruplama.k2_gruplama(gh, ayar))
    _, buyuk = _elle_gruplar(hacimli, 5)
    d = p[p.emir_id.isin(buyuk)]
    assert (d.zincir == d.emir_id).all()
    tur = d.groupby("emir_id").tur_no.agg(["nunique", "min", "max"])
    assert tur["nunique"].max() > 1 and (tur["max"] - tur["min"] + 1 == tur["nunique"]).all()
    uye = p.groupby(["tarih", "tur_no"]).emir_id.agg(["nunique", "first"])
    assert (uye[uye["first"].isin(buyuk)]["nunique"] == 1).all()


def test_gece_ve_pencere_sonu(oyuncak, g):
    """Grup günler arasında açık kalır; 22:00'den sonra kapanan grup ertesi günün eksi dakikasındadır;
    pencere sonunda açık grup son vardiyanın bitişinden 1 dk önce kapanır. Motor her n'i ölçer."""
    pveri = olcu.pencere_verisi(oyuncak, *PENCERE, AYIRMA_SN)
    gun = g.emir.set_index("emir_id").is_gunu
    gece = devreden = acik = 0
    for n in range(1, EN_COK_SIPARIS + 1):
        plan = kollar.KOLLAR["K2"].planla(g, Ayar(n=n))
        o = olcu.olc(plan, pveri, 0)
        assert o["olculmeyen_satir"] == 0 and o["emir"] == len(g.emir)
        p = _metin(plan)
        assert p.tarih.between(*PENCERE).all()
        cok = p[p.groupby(["tarih", "tur_no"]).emir_id.transform("nunique") > 1]
        gece += (cok.serbest_dk < 0).any()
        devreden += (cok.emir_id.map(gun) < cok.tarih).any()
        son = p[(p.tarih == PENCERE[1]) & (p.serbest_dk == 1319)]
        acik += len(son) > 0 and son.groupby("tur_no").emir_id.nunique().max() not in (0, n)
        assert p.serbest_dk.max() <= 1319
    assert gece > 5 and devreden > 5 and acik > 5


def test_k2_magaza_ayni(g):
    """Mağaza turları K1'inkidir; `serbest_dk` emrin düşme anıdır. n = 1'de bütün plan K1'dir."""
    k1 = _metin(kollar.KOLLAR["K1"].planla(g, Ayar()))
    tek = _metin(kollar.KOLLAR["K2"].planla(g, Ayar(n=1)))
    pd.testing.assert_frame_equal(tek[k1.columns], k1)
    k2 = _metin(kollar.KOLLAR["K2"].planla(g, Ayar(n=7)))
    a, b = (p[p.emir_id.str.startswith("M-")].reset_index(drop=True) for p in (k1, k2))
    assert len(a) > 200 and (b.serbest_dk == 360).all()
    for p in (a, b):
        p["tur_no"] = p.groupby(["tarih", "tur_no"]).ngroup()
    pd.testing.assert_frame_equal(a, b[a.columns])


def test_tur_no_sirasi(g):
    """Kuyruk (serbest an, mağaza önce, ilk emir) sırasındadır; gün içinde boşluksuz."""
    p = _metin(kollar.KOLLAR["K2"].planla(g, Ayar(n=4)))
    no = pd.Series(np.arange(len(g.emir)), index=g.emir.emir_id)
    t = p.assign(online=p.emir_id.str.startswith("O-"), no=p.emir_id.map(no)).groupby(["tarih", "tur_no"]).agg(
        serbest=("serbest_dk", "first"), online=("online", "first"), no=("no", "min")).reset_index()
    pd.testing.assert_frame_equal(t, t.sort_values(["tarih", "serbest", "online", "no", "tur_no"], ignore_index=True))
    np.testing.assert_array_equal(t.tur_no, t.groupby("tarih").cumcount())


T_LISTESI = [pd.Timestamp(x) for x in (
    "2023-03-04 05:59", "2023-03-04 13:20", "2023-03-04 21:59", "2023-03-04 22:00", "2023-03-05 03:00",
    "2023-03-05 10:00", "2023-03-05 23:30", "2023-03-06 06:00", "2023-03-06 15:59", "2023-03-07 16:00")]


@pytest.mark.parametrize("ad", ["K2"])
@pytest.mark.parametrize("katman, n", [("oyuncak", 3), ("oyuncak", 10), ("hacimli", 8)])
def test_gelecegi_gormez(ad, katman, n, request):
    veri = request.getfixturevalue(katman)
    k = girdi.kol_girdisi(veri, *PENCERE)
    a = gelecek_testi(kollar.KOLLAR[ad], k, Ayar(n=n), T_LISTESI, veri)
    assert (a.groupby("tur_no").emir_id.nunique() > 1).sum() > 5


def test_gelecek_testi_hileyi_yakalar(oyuncak, g, hacimli, gh):
    """Negatif kontrol: iki hileli kol sınavdan geçmez. `sayan`, n'i penceredeki emir sayısından seçer.
    `erken`, arabanın kapattığı grubu son üyesi düşer düşmez serbest bırakır: grubun kapandığı ancak
    sığmayan sıradaki sipariş düşünce bilinir. Grubu çoğu kez arabanın kapattığı katmanda koşar."""
    def sayan(k, ayar):
        return gruplama.k2_gruplama(k, dataclasses.replace(ayar, n=2 + len(k.emir) % 7))

    def erken(k, ayar):
        return gruplama.k2_gruplama(k, ayar).assign(serbest_dk=np.int32(-1440))

    with pytest.raises(AssertionError, match="sayan, t = "):
        gelecek_testi(kollar.FonksiyonKol("sayan", sayan), g, Ayar(), T_LISTESI, oyuncak)
    with pytest.raises(AssertionError, match="erken, t = "):
        gelecek_testi(kollar.FonksiyonKol("erken", erken), gh, Ayar(n=8), T_LISTESI, hacimli)


@pytest.mark.parametrize("ad, ayar", [("K1", Ayar()), ("K2", Ayar(n=6))])
def test_belirlenimci(ad, ayar, oyuncak, g):
    """Aynı girdi aynı plan; emir tablosunun satır sırası planı değiştirmez, girdi değişmez."""
    once = g.satir.copy()
    a = kollar.KOLLAR[ad].planla(g, ayar)
    pd.testing.assert_frame_equal(a, kollar.KOLLAR[ad].planla(g, ayar))
    pd.testing.assert_frame_equal(g.satir, once)
    tb = {**oyuncak.tablolar, "toplama_emri": oyuncak.tablolar["toplama_emri"].sample(frac=1, random_state=2)}
    g2 = girdi.kol_girdisi(dataclasses.replace(oyuncak, tablolar=tb), *PENCERE)
    pd.testing.assert_frame_equal(_metin(a), _metin(kollar.KOLLAR[ad].planla(g2, ayar)))


def test_k2_izgara():
    n = [a.n for a in kollar.KOLLAR["K2"].izgara()]
    assert n == [2, 3, 5, 8, 10, 15, 20] and max(n) <= EN_COK_SIPARIS
    for n in (0, EN_COK_SIPARIS + 1):
        with pytest.raises(ValueError, match="n"):
            gruplama.k2_gruplama(None, Ayar(n=n))


# --- planla_gruplar -------------------------------------------------------------------
def _grup(g, *uyeler, gun=PAZARTESI, dk=800, **ek):
    """Pazartesi 800. dakikaya kadar düşmüş online siparişlerden gruplar: `uyeler` sıra numaraları."""
    e = g.emir[g.emir.online & (g.emir.is_gunu == PAZARTESI) & (g.emir.etkin_dk <= 800)].emir_id.to_numpy()
    return pd.DataFrame([(e[i], k, gun, dk) for k, u in enumerate(uyeler) for i in u],
                        columns=["emir_id", "grup", "is_gunu", "serbest_dk"]).assign(**ek)


def _teklerle(g, gruplar):
    """`gruplar`'a, içinde olmayan her online siparişi düştüğü anda serbest tek emirli grup olarak ekler."""
    e = g.emir[g.emir.online & ~g.emir.emir_id.isin(gruplar.emir_id)]
    tek = pd.DataFrame({"emir_id": e.emir_id, "grup": 1000 + np.arange(len(e)), "is_gunu": e.is_gunu,
                        "serbest_dk": e.etkin_dk})
    return pd.concat([gruplar, tek], ignore_index=True)


def test_planla_gruplar_magazayi_ekler(g):
    """Listede olmayan mağaza emirleri ve tek emirli gruplar K1'deki gibi kendi turlarındadır."""
    gr = _grup(g, [4, 0, 2], [7])
    p = _metin(gruplama.planla_gruplar(g, _teklerle(g, gr)))
    k1 = _metin(kollar.KOLLAR["K1"].planla(g, Ayar()))
    assert "oncelik" not in p and len(p) == len(k1) and p.emir_id.str.startswith("M-").any()
    d = p[p.emir_id.isin(gr.emir_id[:3])]
    assert d.tur_no.nunique() == 1 and set(d.emir_id) == set(gr.emir_id[:3])
    assert set(d.zincir) == {gr.emir_id[1]} and set(d.serbest_dk) == {800}  # zincir: ilk düşen emir
    kalan = [q[~q.emir_id.isin(gr.emir_id)].drop(columns=["tur_no", "serbest_dk"], errors="ignore").reset_index(drop=True)
             for q in (p, k1)]
    pd.testing.assert_frame_equal(*kalan)
    tekler = gruplama.planla_gruplar(g, _teklerle(g, gr.iloc[:0]))
    pd.testing.assert_frame_equal(_metin(tekler)[k1.columns], k1)


def test_planla_gruplar_unutulan_online(g):
    """Listede olmayan online sipariş sessizce tek başına toplanmaz: adıyla hata verir."""
    gr = _teklerle(g, _grup(g, [4, 0, 2], [7]))
    for i in (0, len(gr) - 1):  # gruptan ve teklerden biri
        with pytest.raises(ValueError, match=f"olmayan online sipariş.*{gr.emir_id[i]}"):
            gruplama.planla_gruplar(g, gr.drop(index=i))
    with pytest.raises(ValueError, match="olmayan online sipariş"):
        gruplama.planla_gruplar(g, gr.iloc[:0])


def test_planla_gruplar_oncelik(g):
    """Öncelik verilirse her emir için verilmelidir; mağaza emri tek emirli grup olarak listelenir."""
    e = g.emir
    gr = pd.DataFrame({"emir_id": e.emir_id, "grup": np.arange(len(e)), "is_gunu": e.is_gunu,
                       "serbest_dk": e.etkin_dk, "oncelik": e.etkin_kesim_dk + 0.5})
    p = _metin(gruplama.planla_gruplar(g, gr))
    pd.testing.assert_series_equal(p.oncelik, p.emir_id.map(gr.set_index("emir_id").oncelik), check_names=False)
    pd.testing.assert_frame_equal(p.drop(columns=["oncelik", "serbest_dk"]), _metin(kollar.KOLLAR["K1"].planla(g, Ayar())))
    with pytest.raises(ValueError, match="oncelik"):
        gruplama.planla_gruplar(g, gr[gr.emir_id != e.emir_id[~e.online].iloc[0]])


def test_planla_gruplar_hatalari(g, gh):
    a = _grup(g, [0, 1], [2])
    magaza = g.emir.emir_id[~g.emir.online & (g.emir.is_gunu == PAZARTESI)].iloc[0]
    for gr, ileti in (
        (pd.concat([a, a.iloc[:1]]), "iki kez"),
        (a.assign(emir_id=["yok", *a.emir_id[1:]]), "bilinmeyen"),
        (a.assign(emir_id=[magaza, *a.emir_id[1:]]), "mağaza"),
        (a.assign(serbest_dk=[800, 801, 800]), "tek serbest_dk"),
        (a.assign(oncelik=[1.0, 2.0, 1.0]), "tek oncelik"),
        (a.assign(serbest_dk=-1000), "düşmeden"),
        (a.assign(is_gunu=pd.Timestamp("2023-03-05"), serbest_dk=1300), "düşmeden"),
        (a.assign(is_gunu=pd.Timestamp("2023-03-08")), "pencere"),
        (_grup(g, range(EN_COK_SIPARIS + 1)), "en çok"),
    ):
        with pytest.raises(ValueError, match=ileti):
            gruplama.planla_gruplar(g, gr)
    with pytest.raises(ValueError, match="arabaya"):
        gruplama.planla_gruplar(gh, _grup(gh, range(15)))

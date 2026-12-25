"""Keşif, koli ve tur özeti, sahne: seçim kuralı ve sayıların bağımsız yeniden hesabı. Oyuncak veri."""

import dataclasses

import pandas as pd
import pytest

from iade_opt import girdi, hikaye, kollar, olcu
from iade_opt.kollar import KOLLAR
from iade_opt.yuruyus import MASA, Mesafe
from oyuncak import BOS_GUN, GUNLER, URUN
from perakende_veri.lojistik.olc import iade_olc

K = 4


@pytest.fixture(scope="module")
def adlar():
    return pd.DataFrame({"alt_kategori": ["Tişört", "Elbise", "Mont"] * 50}, index=pd.Index(URUN, name="urun_id"))


@pytest.fixture(scope="module")
def d(oyuncak, g, adlar):
    return hikaye.sahne(oyuncak, g, GUNLER, K, adlar)


@pytest.mark.parametrize("ad", hikaye.OZET_KOLLARI)
def test_ozet_olcuyle_ayni(oyuncak, g, ad):
    """Yeniden kurulan plan ve turlar ölçününkidir: koli, gidiş, adet, kilometre, doluluk, kilo."""
    x, o = hikaye.ozet(KOLLAR[ad], oyuncak, g, K, GUNLER), olcu.olc(KOLLAR[ad], oyuncak, g, K, GUNLER)
    assert (x["koli_sayisi"], x["tur_sayisi"], x["adet"]) == (o.koli, o.tur, o.adet)
    assert x["km"] == pytest.approx(o.km, rel=1e-12)
    assert x["tur"]["durak"]["ortalama"] * o.tur == pytest.approx(o.durak)
    assert x["koli"]["kg"]["medyan"] == pytest.approx(o.kg_medyan) and x["koli"]["kg"]["p95"] == pytest.approx(o.kg_p95)
    assert x["koli"]["doluluk"]["ortalama"] == pytest.approx(o.doluluk)
    assert (x["masa_rezerv_km"] > 0) == KOLLAR[ad].rezerv


def test_ozet_i0_motorla_ayni(oyuncak, g):
    """Masa–rezerv parçası motorun yerleştirme yürüyüşüdür."""
    m = iade_olc(kollar.plan(KOLLAR["I0"], g), oyuncak, 0, GUNLER).koli
    x = hikaye.ozet(KOLLAR["I0"], oyuncak, g, K, GUNLER)
    assert x["masa_rezerv_km"] == pytest.approx(m.yerlestirme_m.sum() / 1000)
    assert x["tur"]["m"]["medyan"] == pytest.approx((m.yerlestirme_m + m.dagitim_m).median())


def test_bolunen_koridor(oyuncak, g):
    """Eşit koridorlu bölge dolu koridoru bölmez; bölge koridordan çoksa ya da sınır yoğunluktan çizilirse böler."""
    def bolunen(ad, K):
        x = hikaye.ozet(KOLLAR[ad], oyuncak, g, K, GUNLER)
        return x["bolunen_koridor_gun"], x["koridor_gun"]
    assert bolunen("I4", 4)[0] == bolunen("I4", 12)[0] == bolunen("I2", 4)[0] == 0
    assert 0 < bolunen("I4", 24)[0] <= bolunen("I4", 24)[1]
    assert bolunen("yogunluk", 4)[0] > 0


def test_kesif_gozlu(oyuncak, g):
    """Gözü olan iade satırı yerleşim tablosundan sayılır, `girdi.hazirla`'nın sonucundan değil: ürünün yeri silinince ya da
    toplama dışına taşınınca eksilir."""
    t = oyuncak.tablolar
    x = hikaye.kesif(oyuncak, g, GUNLER)["gozlu"]
    assert x == {"gelen_satir": len(t["iade_gelis"]), "satir": len(t["iade_gelis"]), "adet": int(t["iade_gelis"].adet.sum())}
    urun = t["iade_gelis"].urun_id.iloc[0]
    onun = t["iade_gelis"].urun_id == urun
    disari = t["depo_lokasyon"].lokasyon_id[t["depo_lokasyon"].bolge != "toplama"].iloc[0]
    y = t["yerlesim"]
    for yeni in (y[y.urun_id != urun], y.assign(lokasyon_id=y.lokasyon_id.mask(y.urun_id == urun, disari))):
        x = hikaye.kesif(dataclasses.replace(oyuncak, tablolar=t | {"yerlesim": yeni}), g, GUNLER)["gozlu"]
        assert x == {"gelen_satir": len(onun), "satir": int((~onun).sum()), "adet": int(t["iade_gelis"].adet[~onun].sum())}


def test_kesif(oyuncak, g):
    x, t = hikaye.kesif(oyuncak, g, GUNLER, oyuncak.tablolar["yerlesim"]), oyuncak.tablolar["iade_gelis"]
    assert (x["satir"], x["adet"], x["gun"], x["iadeli_gun"]) == (len(t), t.adet.sum(), 10, 9)
    assert x["parti"] == 9 * 3 - 1 and x["urun"] == t.urun_id.nunique() and x["tek_adet_satir"] == (t.adet == 1).sum()
    assert sum(x["saat_adet"].values()) == x["adet"] == x["online_adet"]
    assert x["dolu_koridor"] == x["dolu_koridor_y2"] == {str(len(g.dolu_koridor(BOS_GUN))): 10} and x["toplama_koridoru"] == 16


def test_sahne_kurali(oyuncak, g, d):
    """Motorun kendi koli tablosundan: doluluğu medyanın üstünde, dağıtımı bütün kolilerin medyanına en yakın ilk koli."""
    m = iade_olc(kollar.plan(KOLLAR["I0"], g), oyuncak, 0, GUNLER).koli.sort_values(["tarih", "koli_no"], ignore_index=True)
    aday = m[m.hacim_dolulugu > m.hacim_dolulugu.median()]
    uzak = (aday.dagitim_m - m.dagitim_m.median()).abs().round(6)
    r = m.loc[uzak[uzak == uzak.min()].index[0]]
    assert (d["tarih"], d["koli_no"]) == (f"{r.tarih:%Y-%m-%d}", r.koli_no)
    assert (d["adet"], d["satir"]) == (r.adet, r.satir)
    assert (d["masa_rezerv_m"], d["dagitim_m"], d["doluluk"]) == pytest.approx((r.yerlestirme_m, r.dagitim_m, r.hacim_dolulugu))
    assert d["m"] == pytest.approx(d["masa_rezerv_m"] + d["dagitim_m"]) and d["dk"] == pytest.approx(d["m"] / 60)
    assert (d["aday"], d["koli"]) == (len(aday), len(m))


def test_sahnenin_icerigi(g, d, adlar):
    p = kollar.plan(KOLLAR["I0"], g)
    ic = p[(p.tarih == d["tarih"]) & (p.koli_no == d["koli_no"])].merge(g.iade, on="iade_id", suffixes=("", "_g"))
    assert (d["goz"], d["koridor"], d["urun"]) == (ic.goz.nunique(), ic.koridor.nunique(), ic.urun_id.nunique())
    assert set(d["koridor_sirasi"]) == set(ic.koridor) and len(d["koridor_sirasi"]) == d["koridor"]
    assert d["kategori"] == ic.groupby(ic.urun_id.map(adlar.alt_kategori)).adet.sum().to_dict()
    assert sum(d["partiler"].values()) == d["adet"] and str(d["parti"]) in d["partiler"]
    m = Mesafe(g.lokasyon)
    assert d["masa_en_uzak_m"] == max(m.m(MASA.lokasyon_id, z) for z in ic.goz)


def test_sahnede_partinin_turlari(oyuncak, g, d):
    """Yalnız o partiden kurulan turlar, bütün pencerenin planındaki o partinin turlarıdır."""
    for ad in hikaye.SAHNE_KOLLARI:
        _, hepsi = hikaye.kur(KOLLAR[ad], oyuncak, g, K, GUNLER)
        parti = [(t, y) for t, y in hepsi if (f"{t.gun:%Y-%m-%d}", t.parti) == (d["tarih"], d["parti"])]
        x = d["kollar"][ad]
        assert x["tur"] == len(parti) and x["adet"] == d["parti_adet"]
        assert [z["m"] for z in x["turlar"]] == pytest.approx([y.m for _, y in parti])
        assert [z["koli"] for z in x["turlar"]] == [len(t.koliler) for t, _ in parti]
    assert d["kollar"]["I3"]["m"] < d["kollar"]["I2"]["m"]


def test_sahnenin_yeri(oyuncak, g, d):
    """Gün, koli ve parti büyüklükleri motorun planından yeniden: değer, dönemin karşılığı, eşit ya da küçük olanların payı."""
    k = iade_olc(kollar.plan(KOLLAR["I0"], g), oyuncak, 0, GUNLER).koli.assign(m=lambda x: x.yerlestirme_m + x.dagitim_m)
    x = g.iade[g.iade.tarih == d["tarih"]]
    gun, parti = g.iade.groupby("tarih").adet.sum(), g.iade.groupby(["tarih", "parti"]).adet.sum()
    gun_m = k.groupby("tarih").m.mean()
    beklenen = {"gun_adet": (x.adet.sum(), gun.median(), gun), "gun_koli_m": (gun_m[d["tarih"]], k.m.mean(), gun_m), "masa_rezerv_m": (d["masa_rezerv_m"], k.yerlestirme_m.median(), k.yerlestirme_m),
                "koli_m": (d["m"], k.m.median(), k.m), "parti_adet": (d["parti_adet"], parti.median(), parti)}
    assert set(d["yer"]) == set(beklenen)
    for ad, (deger, donem, hepsi) in beklenen.items():
        y = d["yer"][ad]
        assert (y["deger"], y["donem"]) == (pytest.approx(deger), pytest.approx(donem)), ad
        assert y["pay"] == pytest.approx((hepsi <= deger + 1e-6).mean()), ad


def test_sahne_esitlikte_ilk(oyuncak, g, adlar):
    """Aynı gün iki kez yaşanırsa ilk günün kolisi seçilir."""
    t = oyuncak.tablolar["iade_gelis"]
    gun = t[t.tarih == GUNLER[0]]
    ikiz = pd.concat([gun, gun.assign(tarih=GUNLER[1], iade_id="X" + gun.iade_id)], ignore_index=True)
    v = dataclasses.replace(oyuncak, tablolar=oyuncak.tablolar | {"iade_gelis": ikiz})
    x = hikaye.sahne(v, girdi.hazirla(v, GUNLER[:2]), GUNLER[:2], K, adlar)
    assert x["tarih"] == f"{GUNLER[0]:%Y-%m-%d}"


# --- demo ---


@pytest.fixture(scope="module")
def dm(g):
    return hikaye.demo(g, GUNLER, K)


def test_demo_kurali_yeniden(oyuncak, g, dm):
    """Kural, kolların bütün pencereye kurulan turlarından yeniden hesaplanır: altı düzende de ilk arabası dolu partiler,
    İ2'nin ilk turunun medyanı ve ona en yakın olan (eşitlikte ilki)."""
    ilk = {}
    for ad in hikaye.DEMO_KOLLARI:
        _, gidisler = hikaye.kur(KOLLAR[ad], oyuncak, g, K, GUNLER)
        ilk[ad] = {}
        for t, y in gidisler:
            ilk[ad].setdefault((f"{t.gun:%Y-%m-%d}", t.parti), (t, y))
    dolu = [p for p in ilk["I2"] if all(len(ilk[ad][p][0].koliler) == (5 if ad.endswith("buyuk") else 8) for ad in ilk)]
    m = pd.Series([ilk["I2"][p][1].m for p in dolu], index=dolu)
    assert (dm["aday"], dm["parti_sayisi"], dm["medyan_m"]) == (len(dolu), len(ilk["I2"]), pytest.approx(m.median()))
    uzak = (m - m.median()).abs().round(6)
    assert (dm["tarih"], dm["parti"]) == next(p for p in dolu if uzak[p] == uzak.min())
    for ad, x in dm["kollar"].items():  # yalnız partiden kurulan tur, bütün pencereninkidir
        t, y = ilk[ad][dm["tarih"], dm["parti"]]
        assert (x["ilk"]["koli"], x["ilk"]["m"], x["ilk"]["durak"]) == (len(t.koliler), pytest.approx(y.m), y.durak)
        assert x["parti"]["adet"] == dm["adet"] and x["parti"]["m"] >= x["ilk"]["m"]


def test_demo_yuruyusu_metreyi_verir(g, dm):
    """Koli koli gözler art arda gezilince ölçülen metre çıkar; açık arabada tek yürüyüş vardır."""
    d = dm["depo"]
    assert (len(d["koridor_x"]), len(d["raf_y"]), d["masa"], d["boy"]) == (16, 26, [57.0, -7.0], 36.4) and max(d["koridor_x"]) < d["rezerv_x"]
    for ad, x in dm["kollar"].items():
        x = x["ilk"]
        assert len(x["yuruyus"]) == (1 if KOLLAR[ad].acik else x["koli"]) and sum(map(len, x["yuruyus"])) == x["durak"]
        yol = [d["masa"], *(z for k in x["yuruyus"] for z in k), d["masa"]]
        m = 0.0
        for (x0, y0), (x1, y1) in zip(yol, yol[1:]):
            m += abs(y0 - y1) if x0 == x1 else abs(x0 - x1) + (abs(y0) + abs(y1) if min(y0, y1) < 0 else min(y0 + y1, 2 * d["boy"] - y0 - y1))
        assert m == pytest.approx(x["m"]) and x["dk"] == pytest.approx(x["m"] / 60)


def test_demo_dolu_parti_yoksa(g):
    with pytest.raises(ValueError, match="dolu olan parti yok"):
        hikaye.demo(dataclasses.replace(g, iade=g.iade.head(5)), GUNLER, K)

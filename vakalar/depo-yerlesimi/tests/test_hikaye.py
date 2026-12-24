"""Hikâyenin sahnesi, geçiş gecesi, dağılım ve demo: seçim kuralları ve sayıların bağımsız yeniden hesabı."""

import dataclasses

import numpy as np
import pandas as pd
import pytest
from oyuncak import SINIR
from sahte_kosu import GECMIS, KISA, kes, uzun_veri  # noqa: F401  (fikstür)

from toplama_opt import hikaye as th
from toplama_opt import parca as tparca
from yerlesim_opt import dizilis, hikaye, kollar, olcu, tasima, yan
from yerlesim_opt.arama import kestir
from yerlesim_opt.kollar import KOLLAR, YerlesimAyari

GUN = pd.Timedelta(1, "D")
PENCERE = ("2023-08-14", "2023-09-17")  # sezon sınırı içinde
AYAR = YerlesimAyari(0.2)


@pytest.fixture(scope="module")
def b(uzun_veri):  # noqa: F811
    return kollar.baglam(uzun_veri, PENCERE, kestir(kes(uzun_veri, *GECMIS), GECMIS), 2, "T", veri_bas=GECMIS[0])


@pytest.fixture(scope="module")
def adlar(uzun_veri):  # noqa: F811
    u = uzun_veri.tablolar["urun"].set_index("urun_id")
    return u.assign(model_adi="Model", renk="Siyah", line="NOS")[hikaye.AD_SUTUNLARI]


@pytest.fixture(scope="module")
def yerlesimler(b):
    x = {ad: KOLLAR[ad].kur(b, AYAR) for ad in hikaye.DEMO_KOLLARI}
    return {"T": x, "D": x}


def _elle(b, uzun):
    """(dönem, ürün) -> satır ve seviye; `Gunluk` kullanmadan, emirlerin toplama gününden."""
    gunluk = olcu.pencere_gunluk(b.gunluk, b.pencere)
    lok = uzun.tablolar["depo_lokasyon"].set_index("lokasyon_id")
    kayit = []
    for i, (bas, son) in enumerate(((b.pencere[0], SINIR - GUN), (SINIR, b.pencere[1]))):
        y = b.lumoda[(b.lumoda.gecerli_bas <= bas) & (b.lumoda.gecerli_bit >= bas)]
        x = gunluk[gunluk.tarih.between(bas, son)].groupby("urun_id").satir.sum()
        kayit += [(i, u, int(x.get(u, 0)), int(lok.seviye[g])) for u, g in zip(y.urun_id, y.lokasyon_id)]
    return pd.DataFrame(kayit, columns=["donem", "urun", "satir", "seviye"])


# --- Sahne --------------------------------------------------------------------------------------
def test_sahne_kurali(b, adlar, yerlesimler, uzun_veri):  # noqa: F811
    """Dönem boyunca en üst seviyede duran tişörtlerden o dönemde en çok satır toplananı; sıra bütün ürünler arasında."""
    d, x = hikaye.sahne(b, adlar, yerlesimler), _elle(b, uzun_veri)
    ust = x[(x.seviye == 4) & x.urun.map(adlar.alt_kategori).eq("Tişört")]
    r = ust.sort_values(["satir", "donem", "urun"], ascending=[False, True, True]).iloc[0]
    assert d["tisort"] and (d["urun"], d["satir"]) == (r.urun, r.satir) and d["ad"]["alt_kategori"] == "Tişört"
    donem = x[x.donem == r.donem]
    assert d["donem"]["urun"] == len(donem) == 48 and d["donem"]["satir"] == donem.satir.sum()
    assert (donem.satir > r.satir).sum() < d["sira"] <= (donem.satir >= r.satir).sum()
    assert d["ust_seviye_sirasi"] == (donem[donem.seviye == 4].satir > r.satir).sum() + 1
    assert d["lumoda"]["seviye"] == 4 and d["yakin"]["seviye"] == 1
    toplam = x.groupby("urun").satir.sum()
    assert d["pencere"] == {"satir": toplam[r.urun], "sira": (toplam > toplam[r.urun]).sum() + 1, "urun": len(toplam),
                            "seviyeler": x[x.urun == r.urun].seviye.tolist()}
    # en çok istenen beşte bir, dönem başına
    for i, pay in enumerate(d["ilk_pay"]["donemler"]):
        s = x[x.donem == i].satir.nlargest(round((x.donem == i).sum() * 0.2))
        assert pay == pytest.approx(s.sum() / x[x.donem == i].satir.sum())
    assert d["ilk_pay"]["satirsiz"] == x[x.satir == 0].groupby("donem").size().reindex([0, 1], fill_value=0).tolist()
    assert sum(d["ilk_pay"]["seviye"]) == pytest.approx(1) and sum(d["gunun_birincisi"]["seviye"]) == d["gunun_birincisi"]["gun"]
    bas = pd.Timestamp(d["donem"]["bas"])
    for y, kollar_ in yerlesimler.items():
        for ad, t in kollar_.items():
            assert d["kollar"][y][ad]["goz"] == tasima._gunun(t, bas)[d["urun"]]
    assert d["kollar"]["T"]["Y0"] == d["lumoda"]


def test_sahnede_gunun_sirasi(b, adlar):
    """Ürünün günlük sırası: o gün ondan çok satırı olan ürün sayısı + 1; satırı olmadığı gün sayılmaz."""
    d = hikaye.sahne(b, adlar)
    g = olcu.pencere_gunluk(b.gunluk, (pd.Timestamp(d["donem"]["bas"]), pd.Timestamp(d["donem"]["bit"])))
    g["sira"] = g.groupby("tarih").satir.rank(method="min", ascending=False)
    k = g[g.urun_id == d["urun"]]
    assert d["gun"]["birinci"] == (k.sira == 1).sum() and d["gun"]["ilk_on"] == (k.sira <= 10).sum() and d["gun"]["en_iyi_sira"] == k.sira.min()
    yogun = k.sort_values(["satir", "tarih"], ascending=[False, True]).iloc[0]
    assert (d["gun"]["yogun_gun"], d["gun"]["yogun_satir"], d["gun"]["yogun_sira"]) == (f"{yogun.tarih:%Y%m%d}", yogun.satir, yogun.sira)


def test_gunun_birincisi_esitlikler(b, adlar):
    """Birinciliği birden çok ürünün paylaştığı gün `esit`tir; `tek` yalnız tek birincisi olan günlerin seviyeleridir."""
    b = dataclasses.replace(b, gunluk=dataclasses.replace(b.gunluk, satir=np.minimum(b.gunluk.satir, 7)))  # eşitlik doğsun
    d, g = hikaye.sahne(b, adlar)["gunun_birincisi"], olcu.pencere_gunluk(b.gunluk, b.pencere)
    seviye = b.lokasyon.set_index("lokasyon_id").seviye
    esit, tek = 0, [0] * 4
    for gun, x in g.groupby("tarih"):
        y = tasima._gunun(b.lumoda, gun)
        x = x[x.urun_id.isin(y.index)]
        ilk = x.urun_id[x.satir == x.satir.max()]
        if len(ilk) > 1:
            esit += 1
        else:
            tek[seviye[y[ilk.iloc[0]]] - 1] += 1
    assert (d["esit"], d["tek"]) == (esit, tek) and esit > 0 < sum(tek) and sum(tek) + esit == d["gun"]


def test_depo_gozleri(b):
    """Göz sayısı koridor × raf × seviye × seviyedeki gözdür."""
    d = hikaye.depo(b)
    assert d["goz"] == d["koridor"] * d["raf"] * d["seviye"] * d["seviyede_goz"] == len(b.lokasyon) and d["seviyede_goz"] == 2


def test_sahnede_tisort_yoksa(b, adlar, uzun_veri):  # noqa: F811
    """En üst seviyede tişört yoksa aynı kural bütün ürünlerdedir ve kayıt bunu söyler."""
    d, x = hikaye.sahne(b, adlar.assign(alt_kategori="Bluz")), _elle(b, uzun_veri)
    assert not d["tisort"] and d["satir"] == x[x.seviye == 4].satir.max() and d["kollar"] == {}


# --- Geçiş gecesi ve dağılım ----------------------------------------------------------------------
def test_gecis(b, yerlesimler):
    """Taşınan, motorun gece tablosundaki sayıdır; Lumoda'da geçiş gecesi yoktur."""
    lansman = b.urun.set_index("urun_id").lansman
    for ad, d in yerlesimler["T"].items():
        x = hikaye.gecis(b, d)
        g = tasima.geceler(d, b.pencere, b.gunluk.satir_ilk_gun, lansman, b.lokasyon)
        assert x["tasinan"] == int(g.urun[g.gecis].sum()) and (x["tasinan"] == 0) == (ad == "Y0")
        assert 0 <= x["tasinan_beklenmeyen"] <= min(x["tasinan"], x["beklenmeyen"]) and x["liste"] == 48


def test_dagilim(b, yerlesimler):
    lok = b.lokasyon.set_index("lokasyon_id")
    for d in yerlesimler["T"].values():
        x, s = hikaye.dagilim(b, d), yan.goz_satiri(d, olcu.pencere_gunluk(b.gunluk, b.pencere))
        assert x["seviye"] == pytest.approx([s[lok.seviye[s.index].to_numpy() == i].sum() / s.sum() for i in range(1, 5)])
        assert sum(x["seviye"]) == pytest.approx(1)
    y1, y2 = (hikaye.dagilim(b, yerlesimler["T"][ad]) for ad in ("Y1", "Y2"))
    assert y1["gidis_donus_m"] < hikaye.dagilim(b, yerlesimler["T"]["Y0"])["gidis_donus_m"] and y2["seviye"][0] > y1["seviye"][0]


# --- Demo -------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def saatler(b, yerlesimler, uzun_veri, tmp_path_factory):  # noqa: F811
    y = tmp_path_factory.mktemp("d") / "Y0.parquet"
    yerlesimler["D"]["Y0"].to_parquet(y, index=False)
    x = {}
    for p in tparca.parcalar(KISA["manset"]):
        x |= dict(zip(p.gunler, hikaye.gun_saatleri(p, y, "D", lambda bas, bit: kes(uzun_veri, bas, bit)), strict=True))
    return pd.Series(x)


def test_demo_gunu_ve_saati(b, yerlesimler, saatler, uzun_veri):  # noqa: F811
    """Gün, Y0'ın dolu arabadaki saati medyana en yakın olan; saat, 10:00–15:00 arasında en çok online sipariş düşen."""
    s = pd.Series([10.0, 30, 20, 22, 99], index=pd.date_range("2023-03-06", periods=5))
    assert hikaye.demo_gunu(s) == (pd.Timestamp("2023-03-09"), 22.0) and hikaye.demo_gunu(s[:4])[0] == pd.Timestamp("2023-03-08")
    d, o = hikaye.demo(b, saatler, yerlesimler, lambda bas, bit: kes(uzun_veri, bas, bit))
    gun = pd.Timestamp(o["gun"])
    assert abs(saatler[gun] - saatler.median()) == (saatler - saatler.median()).abs().min() and o["gun_sayisi"] == 14
    e = uzun_veri.tablolar["toplama_emri"]
    h = (e.dusme_dk[(e.tip == "online") & (e.tarih == gun)] // 60).value_counts().reindex(range(10, 15), fill_value=0)
    # günün bütün siparişleri: vardiyadan sonra düşüp ertesi sabah toplananlar da; toplanan, önceki geceninkilerle
    dusen, gece = (e.tip == "online") & (e.tarih == gun), (e.tip == "online") & (e.dusme_dk >= 1320)
    assert o["online_dusen"] == dusen.sum() > (dusen & ~gece).sum() > 0
    assert o["online_toplanan"] == (dusen & ~gece).sum() + (gece & (e.tarih == gun - GUN)).sum()
    assert o["saatlik"] == {str(i): n for i, n in h.items()} and o["saat"] == h.idxmax() and (d["gun"], d["saat"]) == (o["gun"], o["saat"])


def test_demo_turlari(b, yerlesimler, saatler, uzun_veri):  # noqa: F811
    """Özet, dosyadaki turların toplamıdır; siparişler üç yerleşimde aynıdır; turun gözleri yazılan metreyi verir; günün
    saati gün gün ölçümünkidir."""
    d, o = hikaye.demo(b, saatler, yerlesimler, lambda bas, bit: kes(uzun_veri, bas, bit))
    x, r, sevk, boy = d["depo"]["koridor_x"], d["depo"]["raf_y"], tuple(d["depo"]["sevk"]), d["depo"]["boy"]
    for y, kol in d["kollar"].items():
        assert list(kol) == list(hikaye.DEMO_KOLLARI) and len({o["kollar"][y][ad]["siparis"] for ad in kol}) == 1
        for ad, k in kol.items():
            z = o["kollar"][y][ad]
            assert {a: z[a] for a in ("tur", "siparis", "metre", "dakika")} == th.demo_toplam(k["turlar"])
            assert z["tur"] > 0 or y == "D"  # oyuncak depoda o saatte dolu araba çıkmayabilir
            assert sum(z["seviye"]) == sum(len(s) for t in k["turlar"] for s in t["s"]) and all(len(t["g"]) == len(t["s"]) for t in k["turlar"])
            for t in k["turlar"]:
                yol = [sevk, *((x[g // len(r)], r[g % len(r)]) for g in t["g"]), sevk]
                m = sum(abs(p[1] - q[1]) if p[0] == q[0] else abs(p[0] - q[0]) + min(p[1] + q[1], 2 * boy - p[1] - q[1]) if p[1] >= 0 and q[1] >= 0
                        else abs(p[0] - q[0]) + abs(p[1]) + abs(q[1]) for p, q in zip(yol, yol[1:]))
                assert t["m"] == pytest.approx(m, abs=.051)
    assert o["kollar"]["D"]["Y0"]["gun_saat"] == pytest.approx(saatler[pd.Timestamp(o["gun"])], rel=1e-12) and o["kollar"]["D"]["Y0"]["gun_saat"] == pytest.approx(o["gun_saat"])


def test_goz_satirlari(b, yerlesimler):
    """Gözün sayısı, içindeki ürünün önceki `w` haftadaki satırıdır, gözler dosyanın `goz_duzeni` sırasında."""
    gun, d = pd.Timestamp("2023-09-06"), yerlesimler["T"]["Y2"]
    x = hikaye.goz_satirlari(b, d, gun)
    g = olcu.pencere_gunluk(b.gunluk, (gun - 14 * GUN, gun - GUN)).groupby("urun_id").satir.sum()
    y = tasima._gunun(d, gun)
    lok = b.lokasyon.reset_index(drop=True)
    duzen = [lok[c].nunique() for c in ("koridor", "raf", "seviye", "goz")]
    assert len(x) == np.prod(duzen) and sum(x) == g[g.index.isin(y.index)].sum() > 0
    for urun, goz in y.items():
        r = lok[lok.lokasyon_id == goz].iloc[0]
        assert x[np.ravel_multi_index([r.koridor - 1, r.raf - 1, r.seviye - 1, r.goz - 1], duzen)] == g.get(urun, 0)


def test_turlar_yan_vakaninkiyle_ayni(b, yerlesimler, uzun_veri):  # noqa: F811
    """Tur kayıtları yan vakanın demosununkidir (seviyeler dışında)."""
    gun = pd.Timestamp("2023-09-27")
    p = tparca.Parca(gun, gun, tuple(map(pd.Timestamp, KISA["manset"])))
    for y in ("T", "D"):
        say = 0
        a, plan, g = hikaye._ayrintili(p, yerlesimler[y]["Y1"], y, lambda bas, bit: kes(uzun_veri, bas, bit))
        goz = g.lokasyon.set_index("lokasyon_id").loc[plan.lokasyon_id.astype(object)]
        a.tur.attrs["satir"] = plan.assign(emir_id=plan.emir_id.astype(object), koridor=goz.koridor.to_numpy() - 1, raf=goz.raf.to_numpy() - 1)
        for saat in hikaye.DEMO_SAATLERI:
            (bizim, gec), (onlar, gec_) = hikaye._turlar(a, plan, g, saat), th._demo_turlari(a, saat)
            assert gec == gec_ and [{k: v for k, v in t.items() if k != "s"} for t in bizim] == sorted(onlar, key=lambda t: t["b"])
            say += len(bizim)
        assert say > 0


def test_goz_sirasi_bozuksa(b, saatler, yerlesimler, uzun_veri):  # noqa: F811
    ters = dataclasses.replace(b, lokasyon=b.lokasyon.iloc[::-1].reset_index(drop=True))
    with pytest.raises(ValueError, match="sırasında değil"):
        hikaye.demo(ters, saatler, yerlesimler, lambda bas, bit: kes(uzun_veri, bas, bit))
    assert dizilis.BIR_GUN == hikaye.BIR_GUN

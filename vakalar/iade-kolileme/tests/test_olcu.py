"""Ölçü: bileşenler, ek sürelerin kime yazıldığı, toplam, başabaş, harita, dönemler; ön ölçümün dört toplamı (`-m veri`)."""

import dataclasses
import json

import numpy as np
import pandas as pd
import pytest

from iade_opt import girdi, kollar, olcu
from iade_opt import sabitler as s
from iade_opt.kollar import KOLLAR
from oyuncak import EKSIK_GUN, GUNLER, SINIR
from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.olc import LojistikVeri, iade_olc

K = 4
MERDIVEN = ("I0", "I1", "I2", "I3", "I4")


@pytest.fixture(scope="module")
def olcumler(oyuncak, g):
    return {ad: olcu.olc(k, oyuncak, g, K, GUNLER) for ad, k in KOLLAR.items()}


def _elle(koli=360, **alan):
    """Elle kurulan ölçü: 100 saat ayıklama, verilmeyen her şey 0."""
    sifir = dict(yurume_saat=0.0, adet=0, ayirma_adet=0, arama_adet=0, tur=0, durak=0, km=0.0, rezerv=False)
    return olcu.Bilesen(**(dict(isleme_saat=100.0, kapama_saat=koli * 45 / 3600, koli=koli) | sifir | alan))


# --- Bileşenler ---------------------------------------------------------------------

def test_i0_motorla_ayni(oyuncak, g, olcumler):
    m = iade_olc(kollar.plan(KOLLAR["I0"], g), oyuncak, 0, GUNLER).ozet
    o = olcumler["I0"]
    assert (o.koli, o.adet, o.tur) == (m["koli_sayisi"], m["adet"], m["koli_sayisi"])
    assert o.isleme_saat == pytest.approx(m["isleme_saat"], rel=1e-12)
    assert o.kapama_saat == pytest.approx(m["kapama_saat"], rel=1e-12)
    assert o.yurume_saat == pytest.approx(m["yerlestirme_saat"] + m["dagitim_saat"], rel=1e-12)
    assert o.km == pytest.approx((m["yerlestirme_m"] + m["dagitim_m"]) / 1000, rel=1e-12)
    assert (o.koli_tl, o.doluluk) == (m["koli_tl"], pytest.approx(m["koli_dolulugu"]))
    assert olcu.toplam(o) == pytest.approx(m["iscilik_saat"], rel=1e-12)


def test_calisirken_capa(oyuncak, g, monkeypatch):
    """Tek kolilik rezervli turun yürüyüşü motorunkinden ayrılırsa ölçü verilmez."""
    asil = olcu.tur
    monkeypatch.setattr(olcu, "tur", lambda *a, **k: (t := asil(*a, **k))._replace(m=t.m + 0.01))
    with pytest.raises(AssertionError, match="motorunkinden"):
        olcu.olc(KOLLAR["I0"], oyuncak, g, None, GUNLER)


def test_kapasite_ihlali(oyuncak, g, olcumler):
    """Gözüne sığmayan koliler motorun sayımıdır; masadan doğrudan rafa giden koli rezerve uğramaz, sayım ona uygulanmaz.
    Oyuncakta göz taşmadığından rezerv gözleri küçültülerek de bakılır."""
    lok = oyuncak.tablolar["depo_lokasyon"]
    dar = LojistikVeri({**oyuncak.tablolar, "depo_lokasyon": lok.assign(hacim_dm3=lok.hacim_dm3.where(lok.bolge != "rezerv", 1.0))}, oyuncak.tohum)
    gd = girdi.hazirla(dar, GUNLER)
    for ad, kol in KOLLAR.items():
        if kol.rezerv:
            m = iade_olc(kollar.plan(kol, g), oyuncak, 0, GUNLER).ozet
            assert olcumler[ad].kapasite_ihlali == m["kapasite_ihlali"], ad
            o = olcu.olc(kol, dar, gd, None, GUNLER)
            assert o.kapasite_ihlali == o.koli > 0, ad
        else:
            assert olcumler[ad].kapasite_ihlali is None, ad


def test_dilimde_rezerv_imleci_korunur(oyuncak, g, olcumler):
    """İ0 ve İ1 bütün pencerede planlanıp kesilir: dilimin ölçüsü, bütün ölçümün o haftalarıdır. Öbür kollar da öyle."""
    for ad in (*MERDIVEN, "I4_gun", "sirali", "yogunluk"):
        ikinci = olcu.olc(KOLLAR[ad], oyuncak, g, K, GUNLER[GUNLER >= SINIR])
        haftalar = {h: x for h, x in olcumler[ad].haftalik.items() if pd.Timestamp(h) >= SINIR}
        assert len(haftalar) == 1
        for alan, deger in haftalar[SINIR.strftime("%Y-%m-%d")].items():
            beklenen = deger if deger is None else pytest.approx(deger, rel=1e-12)  # sıralı kolun `ayirma_adet`'i
            assert getattr(ikinci, alan) == beklenen, (ad, alan)


def test_eksik_gecmis_reddedilir(oyuncak):
    """Rezerve giden kol verinin başını, yoğunluk kolu önceki 28 günü ister; öbürleri yalnız ölçülen günleri."""
    kisa = GUNLER[GUNLER >= SINIR]
    g = girdi.hazirla(oyuncak, kisa)
    for ad in ("I0", "I1", "yogunluk"):
        with pytest.raises(ValueError, match="eksik"):
            olcu.olc(KOLLAR[ad], oyuncak, g, K, kisa)
    assert olcu.olc(KOLLAR["I4"], oyuncak, g, K, kisa).adet == g.iade.adet.sum()
    with pytest.raises(ValueError, match="eksik"):
        olcu.olc(KOLLAR["I4"], oyuncak, g, K, GUNLER)


def test_yerlesim_girdiden_gelir(oyuncak, g):
    """Başka dizilişle hazırlanan girdi motora da o dizilişi gösterir: İ0'ın çapası orada da tutar, saat değişir."""
    y = oyuncak.tablolar["yerlesim"]
    r = np.random.default_rng(3)
    baska = y.assign(lokasyon_id=y.groupby("gecerli_bas").lokasyon_id.transform(lambda x: r.permutation(x.to_numpy())))
    o = olcu.olc(KOLLAR["I0"], oyuncak, girdi.hazirla(oyuncak, GUNLER, yerlesim=baska), None, GUNLER)
    ov = LojistikVeri({**oyuncak.tablolar, "yerlesim": baska}, oyuncak.tohum)
    m = iade_olc(kollar.plan(KOLLAR["I0"], g), ov, 0, GUNLER).ozet
    assert o.yurume_saat == pytest.approx(m["yerlestirme_saat"] + m["dagitim_saat"], rel=1e-12)
    assert o.yurume_saat != pytest.approx(olcu.olc(KOLLAR["I0"], oyuncak, g, None, GUNLER).yurume_saat, rel=1e-3)
    assert oyuncak.tablolar["yerlesim"] is y


def test_isleme_plandan_bagimsiz(oyuncak, g, olcumler):
    i0, i4 = (olcu.isleme_yollar(oyuncak, kollar.plan(KOLLAR[ad], g, K), GUNLER) for ad in ("I0", "I4"))
    assert list(i0) == list(s.YOLLAR)
    assert i0 == pytest.approx(i4, rel=1e-12)
    assert len(set(i0.values())) == len(i0)  # yollar gerçekten ayrı hızlar
    for o in olcumler.values():
        assert o.isleme_saat == pytest.approx(i0[0], rel=1e-12)


# --- Ek süreler kime yazılır -----------------------------------------------------------

def test_tek_kolili_turda_arama_yok(oyuncak, g, olcumler):
    """Arama yalnız iki ya da daha çok kolinin birden açık olduğu turun adetlerine yazılır."""
    turlar = kollar.turlar(KOLLAR["I3"], kollar.plan(KOLLAR["I3"], g), g)
    cok = sum(k.adet for t in turlar if len(t.koliler) > 1 for k in t.koliler)
    assert olcumler["I3"].arama_adet == cok and 0 < cok <= g.iade.adet.sum()
    for ad, o in olcumler.items():
        assert (o.arama_adet > 0) == KOLLAR[ad].acik
    # her partide tek iade: her tur tek kolili, arama yok
    az = g.iade.groupby(["tarih", "parti"]).head(1).assign(adet=1)
    gelis = oyuncak.tablolar["iade_gelis"]
    v = LojistikVeri({**oyuncak.tablolar, "iade_gelis": gelis[gelis.iade_id.isin(az.iade_id)].assign(adet=1)}, oyuncak.tohum)
    o = olcu.olc(KOLLAR["I3"], v, girdi.hazirla(v, GUNLER), None, GUNLER)
    assert (o.tur, o.koli, o.adet, o.arama_adet) == (len(az), len(az), len(az), 0)


def test_ayirma_yalniz_iki_ve_fazla_bolgede(oyuncak, g, olcumler):
    adet = g.iade.adet.sum()
    for ad, o in olcumler.items():
        beklenen = {"yok": 0, "koridor": adet, "yogunluk": adet, "sirali": None}[KOLLAR[ad].ayirma]
        assert o.ayirma_adet == beklenen, ad
    tek = olcu.olc(KOLLAR["I4"], oyuncak, g, 1, GUNLER)
    assert tek.ayirma_adet == 0
    assert olcu.toplam(tek) == pytest.approx(olcu.toplam(olcumler["I2"]))  # tek bölge İ2'dir


def test_ikisi_iki_sureyi_de_oder(olcumler):
    o = olcumler["ikisi"]
    assert o.ayirma_adet == o.adet and 0 < o.arama_adet <= o.adet
    fark = olcu.toplam(o) - olcu.toplam(o, ayirma_sn=0, arama_sn=0)
    assert fark == pytest.approx((o.ayirma_adet + o.arama_adet) * 10 / 3600)


def test_siralinin_toplami_fiyatsiz_yazilamaz(olcumler):
    """Sıralı partinin ek süresi bilinmez: hiçbir saniyeyle toplam, başabaş ya da harita vermez; yalnız adı söylenerek."""
    o = olcumler["sirali"]
    for sn in (0, 10):
        with pytest.raises(ValueError, match="ayırma"):
            olcu.toplam(o, ayirma_sn=sn)
    with pytest.raises(ValueError, match="ayırma"):
        olcu.toplam(olcu.Bilesen(**next(iter(o.haftalik.values()))))
    with pytest.raises(ValueError, match="ayırma"):
        olcu.basabas(o, olcumler["I2"], "ayirma_sn")
    assert olcu.toplam_ayirma_haric(o) == pytest.approx(o.isleme_saat + o.kapama_saat + o.yurume_saat)
    assert olcu.toplam_ayirma_haric(olcumler["I4"]) == pytest.approx(olcu.toplam(olcumler["I4"], ayirma_sn=0))


def test_bekleyen_adet(oyuncak, g, olcumler):
    """Geldiği partide masadan çıkmayan adet. Parti kapanışlı kolda yoktur; gün kapanışlıda araba son kolisini bekler."""
    for ad, o in olcumler.items():
        if KOLLAR[ad].kapanis == "parti":
            assert o.bekleyen_adet == 0, ad
    parti = g.iade.set_index("iade_id").parti
    for ad in ("I0", "I1", "I4_gun"):
        p = kollar.plan(KOLLAR[ad], g, K)
        cikis = {(t.gun, k.no): t.parti for t in kollar.turlar(KOLLAR[ad], p, g) for k in t.koliler}
        elle = sum(a for gun, no, i, a in zip(p.tarih, p.koli_no, p.iade_id, p.adet) if parti[i] < cikis[(gun, no)])
        assert olcumler[ad].bekleyen_adet == elle > 0
    assert olcumler["I0"].bekleyen_adet < olcumler["I1"].bekleyen_adet


def test_acik_koli(oyuncak, g, olcumler):
    """Parti biterken masada açık duran koli: bölge başına bir. Gün kapanışında önceki partilerin bölgeleri de açıktır."""
    for ad in ("I0", "I1", "I2", "I3", "sirali"):
        assert (olcumler[ad].acik_koli_ort, olcumler[ad].acik_koli_adet_ort, olcumler[ad].acik_koli_ust) == (1, 1, 1)
    b = kollar.plan(KOLLAR["I4"], g, 16)
    b["gelis"] = b.iade_id.map(g.iade.set_index("iade_id").parti)
    n = b.groupby(["tarih", "gelis"]).bolge.nunique()
    o = olcu.olc(KOLLAR["I4"], oyuncak, g, 16, GUNLER)
    assert (o.acik_koli_ort, o.acik_koli_ust) == (pytest.approx(n.mean()), n.max())
    # adetle ağırlıklı ortalama: her adet kendi partisinin açık kolisini görür
    adet = b.groupby(["tarih", "gelis"]).adet.sum()
    assert o.acik_koli_adet_ort == pytest.approx((n * adet).sum() / adet.sum())
    assert o.acik_koli_adet_ort != pytest.approx(o.acik_koli_ort, rel=1e-3)
    gun = kollar.plan(KOLLAR["I4_gun"], g, 16)
    gun["gelis"] = gun.iade_id.map(g.iade.set_index("iade_id").parti)
    elle = [gun[(gun.tarih == d) & (gun.gelis <= p)].bolge.nunique() for d, p in n.index]
    o = olcu.olc(KOLLAR["I4_gun"], oyuncak, g, 16, GUNLER)
    assert (o.acik_koli_ort, o.acik_koli_ust) == (pytest.approx(np.mean(elle)), max(elle))
    assert np.mean(elle) > n.mean()


# --- Toplam, başabaş, harita ----------------------------------------------------------

def test_toplam_elle():
    """100 + 360 koli × 45 sn (4,5) + 20 yürüyüş + 3.600 adet × 10 sn (10) + 1.800 adet × 10 sn (5) = 139,5."""
    o = _elle(yurume_saat=20.0, adet=3600, ayirma_adet=3600, arama_adet=1800, durak=720)
    assert olcu.toplam(o) == pytest.approx(139.5)
    assert olcu.toplam(o, ayirma_sn=0, arama_sn=0) == pytest.approx(124.5)
    assert olcu.toplam(o, isleme=90.0) == pytest.approx(129.5)
    assert olcu.toplam(o, durak_sn=10) == pytest.approx(141.5)
    assert olcu.toplam(o, kapama_sn=15) == pytest.approx(136.5)
    # rezerve giden koli bant ve etiket ister: kısa kapama ona uygulanmaz
    rez = dataclasses.replace(o, rezerv=True)
    assert olcu.toplam(rez, kapama_sn=15) == olcu.toplam(rez) == pytest.approx(139.5)


def test_basabas_yerine_koy(olcumler):
    """Bulunan saniyede iki toplam eşittir."""
    n = 0
    for a, b, deg in (("I3", "I2", "arama_sn"), ("I4", "I2", "ayirma_sn"), ("I3", "I1", "arama_sn"), ("I4", "I1", "ayirma_sn"),
                      ("I3", "I2", "durak_sn")):
        x = olcu.basabas(olcumler[a], olcumler[b], deg)
        if x is not None:
            assert olcu.toplam(olcumler[a], **{deg: x}) == pytest.approx(olcu.toplam(olcumler[b], **{deg: x}), rel=1e-12)
            n += 1
    assert n >= 3
    # öbür süre başka değerdeyken: 2 sn arama, 3.600 adet; yürüyüş farkı 10 saat → ayırma 12 sn'de başabaş
    i3 = _elle(yurume_saat=20.0, adet=3600, arama_adet=3600)
    i4 = _elle(yurume_saat=10.0, adet=3600, ayirma_adet=3600)
    assert olcu.basabas(i4, i3, "ayirma_sn", arama_sn=2) == pytest.approx(12.0)
    assert olcu.basabas(i3, i4, "ayirma_sn", arama_sn=2) == pytest.approx(12.0)


def test_basabas_yok():
    a, b = _elle(yurume_saat=20.0, adet=9, ayirma_adet=9), _elle(yurume_saat=10.0, adet=9, ayirma_adet=9)
    assert olcu.basabas(a, b, "ayirma_sn") is None  # paralel
    c = _elle(yurume_saat=10.0, adet=9)
    assert olcu.basabas(a, c, "ayirma_sn") is None  # eksi saniyede kesişir: a hiçbir sürede öne geçmez
    with pytest.raises(ValueError, match="yuruyus"):
        olcu.basabas(a, b, "yuruyus")


def test_bulma_basabas():
    """Büyük kolide her adet x saniye uzun aranırsa üstünlük x'te biter: 3.600 adet, 10 saat fark → 10 sn. Zaten geride
    olan kolun başabaşı yoktur. Ek süre öbür kolun ek süreleriyle birlikte sayılır."""
    buyuk, i2 = _elle(yurume_saat=10.0, adet=3600), _elle(yurume_saat=20.0, adet=3600)
    assert olcu.bulma_basabas(buyuk, i2) == pytest.approx(10.0)
    assert olcu.bulma_basabas(i2, buyuk) is None
    i4 = _elle(yurume_saat=2.0, adet=3600, ayirma_adet=3600)
    assert olcu.bulma_basabas(buyuk, i4) == pytest.approx(2.0)
    assert olcu.bulma_basabas(buyuk, i4, ayirma_sn=12) == pytest.approx(4.0)


def test_harita_toplamla_ayni(olcumler):
    h = olcu.harita(olcumler)
    assert list(h.columns) == ["ayirma_sn", "arama_sn", "kazanan", "fark_I0", "fark_I1"]
    assert len(h) == 31 * 31 and not h.duplicated(["ayirma_sn", "arama_sn"]).any()
    assert h.kazanan.nunique() == 3
    for x in h.sample(20, random_state=5).itertuples():
        t = {ad: olcu.toplam(olcumler[ad], ayirma_sn=x.ayirma_sn, arama_sn=x.arama_sn) for ad in MERDIVEN}
        assert t[x.kazanan] == min(t[ad] for ad in ("I2", "I3", "I4"))
        assert (x.fark_I0, x.fark_I1) == (pytest.approx(t[x.kazanan] - t["I0"]), pytest.approx(t[x.kazanan] - t["I1"]))


def test_harita_esitlik_sirasi():
    """Eşitlikte İ2, sonra İ3, sonra İ4. Kayan noktanın son hanesi eşitliği bozmaz."""
    i0 = _elle(yurume_saat=50.0, adet=3600, rezerv=True)
    i2, i3 = _elle(yurume_saat=30.0, adet=3600), _elle(yurume_saat=20.0, adet=3600, arama_adet=3600)
    i4 = _elle(yurume_saat=20.0 - 1e-13, adet=3600, ayirma_adet=3600)
    h = olcu.harita({"I0": i0, "I1": i0, "I2": i2, "I3": i3, "I4": i4}, sn=(5, 10, 15))
    kazanan = {(a, r): k for a, r, k in zip(h.ayirma_sn, h.arama_sn, h.kazanan)}
    assert kazanan == {(5, 5): "I3", (5, 10): "I4", (5, 15): "I4", (10, 5): "I3", (10, 10): "I2", (10, 15): "I2",
                       (15, 5): "I3", (15, 10): "I2", (15, 15): "I2"}


# --- Dönemler ve kayıt -----------------------------------------------------------------

@pytest.mark.parametrize("ad", KOLLAR)
def test_haftalik_toplam(olcumler, ad):
    """Haftalar ve yıllar bütün bileşenlerde toplamı verir; hafta pazartesiyle adlanır."""
    o = olcumler[ad]
    assert list(o.haftalik) == ["2023-08-14", "2023-08-21"] and list(o.yillik) == ["2023"]
    for donem in (o.haftalik, o.yillik):
        parcalar = [olcu.Bilesen(**x) for x in donem.values()]
        for alan in ("isleme_saat", "kapama_saat", "yurume_saat", "km", "adet", "arama_adet", "koli", "tur", "durak"):
            assert sum(getattr(x, alan) for x in parcalar) == pytest.approx(getattr(o, alan), rel=1e-12), alan
        if ad != "sirali":
            assert sum(map(olcu.toplam, parcalar)) == pytest.approx(olcu.toplam(o), rel=1e-12)


def test_json_gidis_donus(olcumler):
    for o in olcumler.values():
        assert olcu.Olcum(**json.loads(json.dumps(dataclasses.asdict(o)))) == o


def test_eksik_parti_ve_tur_sayisi(olcumler, g):
    """İadesiz parti tur eklemez: arabasız kolda tur = koli, arabalıda parti başına en az bir."""
    parti = g.iade.drop_duplicates(["tarih", "parti"])
    assert (parti.tarih == EKSIK_GUN).sum() == 2
    assert olcumler["I2_arabasiz"].tur == olcumler["I2_arabasiz"].koli
    assert len(parti) <= olcumler["I2"].tur < olcumler["I2"].koli
    assert olcumler["I2"].durak == olcumler["I2_arabasiz"].durak > olcumler["I3"].durak


# --- TAM katman ----------------------------------------------------------------------

@pytest.mark.veri
def test_on_olcum(tam):
    """Tasarımın ön ölçümü (spec §0): 21 Ağustos–31 Aralık 2023, K 12, ek süresiz toplamlar, ± 2 saat."""
    g = girdi.hazirla(tam, pd.date_range(ls.PENCERE[0], "2023-12-31"))
    gunler = pd.date_range("2023-08-21", "2023-12-31")
    for ad, beklenen in {"I1": 3800, "I2": 3758, "I3": 3019, "I4": 2966}.items():
        o = olcu.olc(KOLLAR[ad], tam, g, 12, gunler)
        saat = olcu.toplam(o, ayirma_sn=0, arama_sn=0)
        print(f"{ad}: {saat:.1f} saat, {o.koli} koli, {o.tur} tur, açık koli {o.acik_koli_ort:.1f} (en çok {o.acik_koli_ust})")
        assert saat == pytest.approx(beklenen, abs=2)

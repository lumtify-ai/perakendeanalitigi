"""Parça: pencere parça parça planlanır ve ölçülür; sonuç bütün pencereninkiyle birebir aynıdır."""

import dataclasses

import numpy as np
import pandas as pd
import pytest
from oyuncak import PENCERE

from toplama_opt import girdi, kollar, olcu, parca, yakinlik, yerel
from toplama_opt import sabitler as s
from toplama_opt.ayar import Ayar

KIMLIK = ["emir_id", "urun_id", "lokasyon_id", "zincir"]
AYARLAR = [("K0", Ayar()), ("K1", Ayar()), ("K2", Ayar(n=5)), ("K2", Ayar(n=20)), ("K2", Ayar(n=20, en_cok=7)),
           ("K3", Ayar(dalga_dk=30)), ("K4", Ayar(son_dk=30, aksam_dalga_dk=120)),
           ("K4", Ayar(son_dk=30, aksam_dalga_dk=120, aksam_ertele=True)),
           ("K5", Ayar(son_dk=30, aksam_dalga_dk=360, aksam_ertele=True, yerel_tur=3))]
KIMLIKLER = [f"{ad}-{i}" for i, (ad, _) in enumerate(AYARLAR)]


def _bol(pencere, *kesimler):
    """Pencerenin, verilen günlerden önce kesilmiş parçaları."""
    bas, bit = map(pd.Timestamp, pencere)
    k = [bas, *map(pd.Timestamp, kesimler)]
    son = [x - pd.Timedelta(days=1) for x in k[1:]] + [bit]
    return [parca.Parca(a, b, (bas, bit)) for a, b in zip(k, son)]


def _parcali(oku, parcalar, ad, ayar):
    """Parça başına (plan, veri). K2'nin açık grupları defterden gelir."""
    d = parca.defter(parcalar, oku, [min(ayar.n, ayar.en_cok)])
    sonuc = []
    for p in parcalar:
        veri, g = parca.parca_girdisi(p, oku)
        plan = parca.parca_plani(kollar.KOLLAR[ad], ayar, p, g, d)
        sonuc.append((plan, parca.plan_verisi(veri, plan, p, s.AYIRMA_SN)))
    return d, sonuc


def _ayni(oku, pencere, kesimler, ad, ayar, yol=1):
    """Parçaların planı, tur ve emir tablosu ve toplanan kırılımı bütün pencereninkidir."""
    veri = oku(*pencere)
    butun = kollar.KOLLAR[ad].planla(girdi.kol_girdisi(veri, *pencere), ayar)
    pv = olcu.pencere_verisi(veri, *pencere, s.AYIRMA_SN)
    d, parcali = _parcali(oku, _bol(pencere, *kesimler), ad, ayar)
    plan = pd.concat([p.astype({c: object for c in KIMLIK}) for p, _ in parcali], ignore_index=True)
    pd.testing.assert_frame_equal(plan, butun.astype({c: object for c in KIMLIK}), check_exact=True, check_dtype=False)
    a = olcu.ayrintili(butun, pv, yol)
    b = [olcu.ayrintili(p, v, yol) for p, v in parcali]
    pd.testing.assert_frame_equal(pd.concat([x.tur for x in b], ignore_index=True), a.tur, check_exact=True)
    sirala = lambda e: e.sort_values("emir_id", ignore_index=True)  # noqa: E731
    pd.testing.assert_frame_equal(sirala(pd.concat([x.emir for x in b])), sirala(a.emir), check_exact=True)
    t = olcu.topla([x.kirilim for x in b])
    assert t.keys() == a.kirilim.keys()
    for k, x in a.kirilim.items():
        assert np.allclose(t[k], x, rtol=1e-12, atol=0) if np.asarray(x).dtype.kind == "f" else t[k] == x, k
    # her emir satırı bir kez: parçaların satır özetleri defterinkine toplanır
    assert sum(parca.satir_ozeti(p) for p, _ in parcali) % 2**64 == sum(x["satir_ozeti"] for x in d["parcalar"].values()) % 2**64
    assert sum(len(p) for p, _ in parcali) == sum(x["satir"] for x in d["parcalar"].values()) == len(butun)
    return parcali


def test_parcalar():
    """Yarım aylık parçalar pencereyi boşluksuz ve örtüşmesiz böler; hiçbiri ay sınırını aşmaz."""
    for pencere, n in ((s.KAL, 24), (s.MANSET, 48)):
        p = parca.parcalar(pencere)
        gunler = np.concatenate([x.gunler for x in p])
        assert len(p) == n and (gunler == girdi.gun_dizini(*pencere).to_numpy()).all()
        assert all((x.bas.year, x.bas.month) == (x.bit.year, x.bit.month) and len(x.gunler) <= 16 for x in p)
        assert len({x.ad for x in p}) == n


@pytest.mark.parametrize("ad, ayar", AYARLAR, ids=KIMLIKLER)
@pytest.mark.parametrize("kesimler", [("2023-03-06",), ("2023-03-05", "2023-03-06", "2023-03-07")], ids=["iki", "gun_gun"])
def test_parcali_butunle_ayni(oyuncak, ad, ayar, kesimler):
    parcali = _ayni(lambda bas, bit: oyuncak, PENCERE, kesimler, ad, ayar)
    if ad == "K2" or ayar.aksam_ertele:  # sınav boş değil: iş gerçekten parça sınırını aşıyor
        assert any((_an(v) < v.gunler[0] - pd.Timedelta(hours=2)).any() for _, v in parcali[1:])


def _an(v):
    e = v.tablolar["toplama_emri"]
    return e.tarih + pd.to_timedelta(e.dusme_dk, unit="min")


def test_araba_kapatan_acik_grup(oyuncak):
    """Açık grubu sonraki parçanın sığmayan siparişi kapatırsa grup o anda, o günde kapanır."""
    f = oyuncak.tablolar["urun_fizik"]
    v = dataclasses.replace(oyuncak, tablolar={**oyuncak.tablolar, "urun_fizik": f.assign(hacim_dm3=f.hacim_dm3 * 20)})
    _ayni(lambda bas, bit: v, PENCERE, ("2023-03-05", "2023-03-06", "2023-03-07"), "K2", Ayar(n=20))


@pytest.mark.veri
@pytest.mark.parametrize("ad, ayar", [("K0", Ayar()), ("K2", Ayar(n=20)), ("K3", Ayar(dalga_dk=120)),
                                      ("K4", Ayar(son_dk=30, aksam_dalga_dk=120, aksam_ertele=True)), ("K1", Ayar()),
                                      ("K5", Ayar(son_dk=30, aksam_dalga_dk=120, aksam_ertele=True, yerel_tur=10))])
def test_parcali_butunle_ayni_tam(ad, ayar):
    """TAM, 2023: art arda iki parça, birlikte ölçümle birebir aynı."""
    _ayni(olcu.pencere_oku, ("2023-05-13", "2023-05-16"), ("2023-05-15",), ad, ayar, yol=0)


# --- Grup defteri ------------------------------------------------------------------------
def test_grup_defteri(oyuncak, tmp_path, monkeypatch):
    """Önbellekli gruplama plana hiçbir şey katmaz; aynı havuz ikinci kez, yeni süreçte de, hesaplanmaz."""
    g = girdi.kol_girdisi(oyuncak, *PENCERE)
    k3, k4 = Ayar(dalga_dk=30), Ayar(dalga_dk=30, son_dk=30, aksam_dalga_dk=120)
    k5 = dataclasses.replace(k4, yerel_tur=3)
    istek = [("K3", k3), ("K4", k4), ("K5", k5), ("K4", dataclasses.replace(k4, en_cok=5))]
    d = parca.GrupDefteri(tmp_path / "g.npz")
    beklenen = [kollar.KOLLAR[ad].planla(g, a) for ad, a in istek]
    for (ad, a), b in zip(istek, beklenen):
        pd.testing.assert_frame_equal(kollar.KOLLAR[ad].planla(g, a, d.gruplayan(ad)), b)
    d.yaz()
    assert not list(tmp_path.glob("*.tmp"))

    def olmaz(*_, **__):
        raise AssertionError("önbellekteki havuz yeniden gruplandı")

    monkeypatch.setattr(yakinlik, "grupla_hepsi", olmaz)
    monkeypatch.setattr(parca, "grupla_hepsi", olmaz)
    monkeypatch.setattr(parca, "iyilestir_hepsi", olmaz)
    d = parca.GrupDefteri(tmp_path / "g.npz")
    for (ad, a), b in zip(istek, beklenen):
        pd.testing.assert_frame_equal(kollar.KOLLAR[ad].planla(g, a, d.gruplayan(ad)), b)
    with pytest.raises(AssertionError, match="yeniden gruplandı"):
        kollar.KOLLAR["K4"].planla(g, dataclasses.replace(k4, ayirma_sn=20), d.gruplayan("K4"))
    assert d.gruplayan("K2") is None and yerel is not None


def test_ayarlar_dalga_paylasir(oyuncak, tmp_path):
    """Yalnız akşamı farklı iki ayar gündüz havuzlarını paylaşır."""
    g = girdi.kol_girdisi(oyuncak, *PENCERE)
    d = parca.GrupDefteri(tmp_path / "g.npz")
    kollar.KOLLAR["K4"].planla(g, Ayar(son_dk=30, aksam_dalga_dk=120), d.gruplayan("K4"))
    n = len(d)
    kollar.KOLLAR["K4"].planla(g, Ayar(son_dk=30, aksam_dalga_dk=360), d.gruplayan("K4"))
    assert 0 < len(d) - n <= 4 < n  # günde bir akşam havuzu

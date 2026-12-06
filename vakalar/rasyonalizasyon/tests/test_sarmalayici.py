"""`rasyonalizasyon.sarmalayici.Kesme`: her yuva çıktısından kesilen option'ları düşer, kesilmeyeni
değiştirmez (oyuncak dünya: 3 option, option başına 2 hücre ve 1 SKU)."""

from types import SimpleNamespace

import numpy as np
import pytest
from allocation import motor
from perakende_veri.v4.politika import Transferler, lumoda_rpt

from rasyonalizasyon.sarmalayici import Kesme

# hücre → option: c0,c1 → o0; c2,c3 → o1; c4,c5 → o2. SKU s → option s.
W = SimpleNamespace(hucre_option=np.array([0, 0, 1, 1, 2, 2]), sku_option=np.array([0, 1, 2]))
G = SimpleNamespace(dunya=W, gun=7)


def sabit(cikti):
    def f(g, *args):
        return cikti
    return f


def transferler():
    return Transferler(kaynak=np.array([0, 1, 2, -1]), hedef=np.array([1, 2, -1, 0]),
                       sku=np.array([0, 1, 2, 1]), adet=np.array([5, 6, 7, 8]))


def test_ilk_dagitim_kesilene_sifir():
    p = Kesme(sabit(np.array([3, 1, 2])), {1})
    np.testing.assert_array_equal(p(G, 1), [0, 0, 0])
    np.testing.assert_array_equal(p(G, np.int64(1)), [0, 0, 0])
    np.testing.assert_array_equal(p(G, 0), [3, 1, 2])


def test_replenishment_kesilen_hucrelerde_sifir():
    p = Kesme(sabit(np.array([1, 2, 3, 4, 5, 6], dtype=np.int64)), {1})
    r = p(G)
    np.testing.assert_array_equal(r, [1, 2, 0, 0, 5, 6])
    assert r.dtype == np.int64
    with pytest.raises(TypeError):
        Kesme(sabit(np.array([1, 2])), {1})(G)


def test_rpt_kesilen_anahtarlar_duser():
    p = Kesme(sabit({0: 10, 1: np.array([3, 4]), np.int64(2): 7}), {1, 2})
    assert p(G) == {0: 10}


def test_transferler_kesilen_skular_duser():
    """Transfer yuvalarının argümanı (acilis/kapanis `m`) mağazadır: süzgeç argümana değil SKU'ya bakar."""
    p = Kesme(sabit(transferler()), {1})
    for args in ((), (1,), (np.array([1]),)):
        t = p(G, *args)
        assert isinstance(t, Transferler)
        np.testing.assert_array_equal(t.sku, [0, 2])
        np.testing.assert_array_equal(t.kaynak, [0, 2])
        np.testing.assert_array_equal(t.hedef, [1, -1])
        np.testing.assert_array_equal(t.adet, [5, 7])
    bos = Kesme(sabit(Transferler.bos()), {1})(G)
    assert len(bos.sku) == 0


def test_markdown_kesilene_uygulanmaz():
    """Ruling R16: kesilen option'ın oranı her hatta 0 (liste fiyatı); kesilmeyenin satırları bayt bayt aynı,
    girdi dizisi değişmez; kesilenin oranı zaten 0 ise aynı nesne döner."""
    oran = np.array([[0.3, 0.5, 0.3], [0.2, 0.7, 0.4], [0.1, 0.0, 0.1]], dtype=np.float64)
    once = oran.copy()
    r = Kesme(sabit(oran), {1})(G)
    np.testing.assert_array_equal(r[1], [0, 0, 0])
    assert r[[0, 2]].tobytes() == once[[0, 2]].tobytes()
    assert r.dtype == oran.dtype and np.array_equal(oran, once)
    sifir = oran.copy()
    sifir[1] = 0
    assert Kesme(sabit(sifir), {1})(G) is sifir
    with pytest.raises(TypeError):
        Kesme(sabit(np.zeros((2, 3))), {2})(G)


def test_sarmalayici_kesilmeyeni_degistirmez():
    """Kesilmeyen option'ların kararı birebir; boş küme aynı nesneyi döndürür; kesilen option'ı
    taşımayan çıktı da aynı nesnedir."""
    ciktilar = [np.array([3, 1, 2]), np.arange(1, 7), {0: 10, 2: np.array([1, 2])}, transferler(),
                np.full((3, 3), 0.2)]
    argler = [(0,), (), (), (), ()]
    for c, a in zip(ciktilar, argler):
        assert Kesme(sabit(c), frozenset())(G, *a) is c
    # kesilen o1; kesilmeyenlerin değerleri aynı
    np.testing.assert_array_equal(Kesme(sabit(np.array([3, 1, 2])), {1})(G, 2), [3, 1, 2])
    r = Kesme(sabit(np.arange(1, 7)), {1})(G)
    np.testing.assert_array_equal(r[[0, 1, 4, 5]], [1, 2, 5, 6])
    d = Kesme(sabit({0: 10, 1: 4, 2: np.array([1, 2])}), {1})(G)
    assert d[0] == 10 and np.array_equal(d[2], [1, 2]) and 1 not in d
    t0 = transferler()
    t = Kesme(sabit(t0), {1})(G)
    tut = t0.sku != 1
    for ad in ("kaynak", "hedef", "sku", "adet"):
        np.testing.assert_array_equal(getattr(t, ad), getattr(t0, ad)[tut])
    rpt_yok = {0: 3}
    assert Kesme(sabit(rpt_yok), {1})(G) == rpt_yok
    t_yok = Transferler(np.array([0]), np.array([1]), np.array([2]), np.array([4]))
    assert Kesme(sabit(t_yok), {1})(G) is t_yok


def test_kimlik_ve_devretme():
    """`parametreler()` kesilen kümeyi sıralı taşır; `politika_kimligi` `temel`'in türünü okur;
    tanımsız öznitelikler `temel`'e devredilir."""
    p = Kesme(lumoda_rpt, {3, 1})
    assert p.parametreler() == {"kesilen": [1, 3]}
    k = motor.politika_kimligi(p)
    assert k["parametreler"] == {"kesilen": [1, 3]}
    assert k["temel"]["tur"].endswith("LumodaRPT")

    class Temel:
        gecmis_gerekir = True

        def __call__(self, g):
            return {}

        def baglan(self, kaydediciler):
            self.baglandi = kaydediciler

    t = Temel()
    p = Kesme(t, {0})
    assert p.gecmis_gerekir is True
    p.baglan({"rpt": 1})
    assert t.baglandi == {"rpt": 1}
    with pytest.raises(AttributeError):
        p.olmayan
    with pytest.raises(TypeError, match="tanınmayan"):
        Kesme(sabit("x"), {0})(G)


def test_motorda_acgozlu_rpt_durdurulur(kesilen):
    """Motorda (KÜÇÜK, kesilen option'ın çarpanı 0): her pazartesi kesilen option'a RPT veren açgözlü bir
    politika sarılmadan mal getirir (sipariş, depo stoğu, sevkiyat, satış); `simulasyon.politikalar`'ın
    sarmalayıcılarıyla aynı politika hiçbir şey getirmez. Lumoda'nın RPT'si satışı olmayan option'a
    sipariş vermediği için bu yol Lumoda koşusunda kendiliğinden kapalıdır; test sarmalayıcının o yolu
    da kapattığını gösterir."""
    from perakende_veri.v4 import tablolar as v4_tablolar
    from perakende_veri.v4.motor import simule_et
    from perakende_veri.v4.politika import Politikalar

    from rasyonalizasyon import simulasyon

    o, oid = kesilen
    w = simulasyon.dunya("kucuk", {oid: 0.0})
    skular = set(w.urunler.loc[w.urunler["option_id"].astype(str) == oid, "urun_id"].astype(str))

    def acgozlu(g):
        return {**lumoda_rpt(g), o: 50}

    def kos(pol):
        ham = simule_et(w, Politikalar(**pol), operasyon_tohumu=motor.TOHUM)
        t = v4_tablolar.hareket_tablolari(w, ham)
        return [int(t[a]["urun_id"].astype(str).isin(skular).sum()) for a in ("siparis", "sevkiyat", "satis")]

    sarilmamis = kos({"rpt": acgozlu})
    assert all(x > 0 for x in sarilmamis), sarilmamis
    pol = simulasyon.politikalar(frozenset({o}))
    pol["rpt"] = motor.Kaydedici(Kesme(acgozlu, {o}))
    assert kos(pol) == [0, 0, 0]

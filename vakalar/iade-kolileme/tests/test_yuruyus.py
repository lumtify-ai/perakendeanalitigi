"""Yürüyüş: motorun metriği ve S sırası, yakın uçtan başlama, açık tur, tek kolilik turun motora eşitliği."""

import numpy as np
import pytest

from iade_opt import sabitler as s
from iade_opt.doldur import doldur
from iade_opt.yuruyus import Mesafe, s_sirasi, tur
from perakende_veri.lojistik.depo import depo_lokasyon_uret, yurume_m
from perakende_veri.lojistik.olc import iade_olc

M = Mesafe(depo_lokasyon_uret())
MASA = s.IADE_NOKTASI


def _g(*kimlik):
    return [M.goz(k) for k in kimlik]


def _id(gozler):
    return [z.lokasyon_id for z in gozler]


def _bacaklar(yol):
    return sum(M.m(a, b) for a, b in zip(_id(yol), _id(yol)[1:]))


def test_mesafe_motorla_ayni():
    lok = depo_lokasyon_uret()
    r = np.random.default_rng(5)
    ids = np.append(lok.lokasyon_id.to_numpy(object), [MASA] * 200 + ["P-SEVK"] * 20)
    a, b = (r.choice(ids, 2000) for _ in range(2))
    # her dördüncü çift aynı koridordan
    kor = lok.groupby(["bolge", "koridor"]).lokasyon_id.agg(list).to_dict()
    for i in range(0, 2000, 4):
        ikisi = r.choice(kor[list(kor)[r.integers(len(kor))]], 2)
        a[i], b[i] = ikisi
    assert (a == MASA).any() and (b == MASA).any()
    np.testing.assert_allclose([M.m(p, q) for p, q in zip(a, b)], yurume_m(a, b, lok), rtol=0, atol=1e-9)
    assert M.m(MASA, MASA) == 0
    with pytest.raises(KeyError):
        M.m("T99-01-1-1", MASA)


def test_s_sirasi_elle():
    """Koridor artan; ilk koridor önden arkaya, sonraki arkadan öne (boş koridor yönü döndürmez). Aynı rafta seviye sırası
    da yönle döner; tekrar eden göz bir kezdir."""
    girdi = _g("T05-03-1-1", "T02-20-1-1", "T02-04-3-1", "T05-09-1-1", "T02-04-1-2", "T05-09-2-1", "T02-20-1-1", "T07-01-1-1")
    beklenen = ["T02-04-1-2", "T02-04-3-1", "T02-20-1-1", "T05-09-2-1", "T05-09-1-1", "T05-03-1-1", "T07-01-1-1"]
    assert _id(s_sirasi(girdi)) == beklenen
    assert _id(s_sirasi(girdi[::-1])) == beklenen


def test_yakin_uctan_baslar():
    """İkinci koliye, birincinin bittiği yere yakın olan ucundan girilir. Sabit yön depoyu geri yürürdü."""
    k1, k2 = _g("T01-01-1-1", "T06-01-1-1"), _g("T01-02-1-1", "T06-03-1-1")
    t = tur([(M.goz("R01-01-1-1"), k1), (M.goz("R01-01-1-2"), k2)], rezerv=False, acik=False)
    # masa sağdadır: ilk koliye de sağ ucundan girilir
    assert _id(t.yol) == [MASA, "T06-01-1-1", "T01-01-1-1", "T01-02-1-1", "T06-03-1-1", MASA]
    assert t.m == pytest.approx(_bacaklar(t.yol)) and t.durak == 4


def test_yon_belirlenimci():
    """İşçi iki uca eşit uzaksa yön S'dir; girdinin sırası ve tekrarı sonucu değiştirmez."""
    k1 = _g("T03-05-1-1")
    k2 = _g("T03-03-1-1", "T03-07-1-1", "T03-06-1-1")  # uçlar T03-05'in 2,8 m önünde ve arkasında
    h = M.goz("R01-01-1-1")
    assert M.m("T03-05-1-1", "T03-03-1-1") == pytest.approx(M.m("T03-05-1-1", "T03-07-1-1"))
    ilk = tur([(h, k1), (h, k2)], rezerv=False, acik=False)
    assert _id(ilk.yol)[2:-1] == ["T03-03-1-1", "T03-06-1-1", "T03-07-1-1"]
    r = np.random.default_rng(0)
    for _ in range(20):
        karisik = [k2[i] for i in r.permutation([0, 1, 2, 0, 2])]
        assert tur([(h, k1), (h, karisik)], rezerv=False, acik=False) == ilk


def test_acik_turda_goz_bir_kez():
    """Aynı göz iki kolide: açık turda bir durak, koli koli her kolide bir durak. Seviyesi ayrı göz ayrı duraktır."""
    k1, k2 = _g("T01-05-1-1", "T04-05-1-1"), _g("T01-05-1-1", "T01-05-2-1", "T02-05-1-1")
    koliler = [(M.goz("R01-01-1-1"), k1), (M.goz("R01-01-1-2"), k2), (M.goz("R01-01-1-3"), k1)]
    acik, tek_tek = (tur(koliler, rezerv=False, acik=a) for a in (True, False))
    assert _id(acik.yol) == [MASA, "T01-05-1-1", "T01-05-2-1", "T02-05-1-1", "T04-05-1-1", MASA]
    assert (acik.durak, tek_tek.durak) == (4, 7)
    assert acik.m == pytest.approx(_bacaklar(acik.yol)) and acik.m < tek_tek.m


def test_rezervli_tur_elle():
    """Masa → rezerv gözleri → masa; sonra ilk rezerv gözünden öbürleri toplanır, koli koli boşaltılır, ilk göze dönülür."""
    koliler = [(M.goz("R03-02-1-1"), _g("T10-05-1-1")), (M.goz("R01-04-1-1"), _g("T12-05-1-1", "T11-05-1-1"))]
    t = tur(koliler, rezerv=True, acik=False)
    birinci = [MASA, "R01-04-1-1", "R03-02-1-1", MASA]
    ikinci = ["R01-04-1-1", "R03-02-1-1", "T10-05-1-1", "T11-05-1-1", "T12-05-1-1", "R01-04-1-1"]
    assert _id(t.yol) == birinci + ikinci
    assert t.m == pytest.approx(_bacaklar(_g(*birinci)) + _bacaklar(_g(*ikinci)))
    assert t.durak == 3  # rezerv gözleri durak sayılmaz


def test_bos_tur_reddedilir():
    with pytest.raises(ValueError, match="boş"):
        tur([], rezerv=False, acik=False)
    with pytest.raises(ValueError, match="boş"):
        tur([(M.goz("R01-01-1-1"), [])], rezerv=False, acik=False)


def test_tek_kolili_tur_motorla_ayni(oyuncak, g):
    """Lumoda'nın planında her koli: vakanın tek kolilik rezervli turu = motorun yerleştirme + dağıtım yürüyüşü."""
    p = doldur(g.iade, np.arange(len(g.iade)), np.zeros(len(g.iade), int), "Orta", g)
    motor = iade_olc(p, oyuncak, 0).koli.set_index(["tarih", "koli_no"])
    p = p.assign(goz=p.iade_id.map(g.iade.set_index("iade_id").goz))
    m = Mesafe(g.lokasyon)
    durak = 0
    for anahtar, k in p.groupby(["tarih", "koli_no"]):
        t = tur([(m.goz(k.hedef_lokasyon_id.iloc[0]), [m.goz(z) for z in k.goz])], rezerv=True, acik=False)
        beklenen = motor.loc[anahtar]
        assert abs(t.m - beklenen.yerlestirme_m - beklenen.dagitim_m) < 1e-6
        assert t.durak == k.goz.nunique()
        durak += t.durak
    assert len(motor) > 100 and durak > 3 * len(motor)

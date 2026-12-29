import ast
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from urun_siralama import yontemler as y
from urun_siralama.motor import Kayit
from urun_siralama.sira import UZUN, egri

KOK = Path(__file__).resolve().parents[1] / "urun_siralama"


def kunye(n=40):
    r = np.random.default_rng(1)
    d = {c: r.choice(list("abc"), n) for c in y.OZELLIKLER}
    return pd.DataFrame({**d, "fiyat": r.uniform(100, 900, n)})


def kayit(D=60, O=40, tohum=0):
    r = np.random.default_rng(tohum)
    k = Kayit.bos(D, O, np.zeros((D, O)), np.ones(UZUN))
    k.gos[:] = r.integers(100, 1000, (D, O))
    k.etkin[:] = k.gos * r.uniform(0.1, 1, (D, O))
    k.tik[:] = r.poisson(k.etkin * 0.05)
    return k


def gorunum(d, O=40):
    return SimpleNamespace(gun=d, satis7=np.arange(O), lansman_gun=np.where(np.arange(O) < 5, d - 3, 0))


def hepsi(u):
    dolu = np.random.default_rng(3).uniform(0, 1, (60, len(u)))
    return [y.Rastgele(0), y.Tiklama(), y.Oran(), y.Duzeltilmis(u), y.Kesif(u, tohum=0), y.Duzeltilmis(u, y.Agac(u)), y.YerAyir(),
            y.LumodaBedenli(dolu), y.BedenliX(y.Duzeltilmis(u), dolu), y.Fermuar(u), y.Carpim(u), y.FermuarTiklama(), y.FermuarBedenli(u, dolu)]


def test_yontem_yalniz_dunu_gorur():
    """d günü ve sonrasının kaydı d sabahının puanını değiştirmez."""
    u, d = kunye(), 40
    a, b = kayit(), kayit()
    b.tik[d:] *= 9
    b.gos[d:] *= 3
    b.etkin[d:] *= 2
    for p, q in zip(hepsi(u), hepsi(u)):
        np.testing.assert_array_equal(p.puan(d, gorunum(d), a), q.puan(d, gorunum(d), b), err_msg=p.ad)


def test_yontemler_gizli_dunyayi_ice_aktarmaz():
    for ad in ("yontemler.py", "sira.py", "veri.py"):
        agac = ast.parse((KOK / ad).read_text(encoding="utf-8"))
        adlar = {n.module or "" for n in ast.walk(agac) if isinstance(n, ast.ImportFrom)} | {a.name for n in ast.walk(agac) if isinstance(n, ast.Import) for a in n.names}
        assert not any("perakende_veri" in x or "hakem" in x for x in adlar), ad
        metin = (KOK / ad).read_text(encoding="utf-8")
        assert "dunya.pkl" not in metin and "ilgi_gunluk" not in metin, ad


def test_yontemler_motordan_yalniz_kayit_alir():
    agac = ast.parse((KOK / "yontemler.py").read_text(encoding="utf-8"))
    alinan = [a.name for n in ast.walk(agac) if isinstance(n, ast.ImportFrom) and n.module == "motor" for a in n.names]
    assert alinan == ["Kayit"]


def test_yerlestir_urun_dusurmez_ve_yerine_koyar():
    dizi = np.arange(100, 140)
    yeni = np.array([139, 138, 101])
    s = y.yerlestir(dizi, yeni)
    assert sorted(s) == sorted(dizi)
    assert s[4] == 139 and s[9] == 138 and s[1] == 101
    assert (y.yerlestir(dizi, np.array([], dtype=int)) == dizi).all()
    assert sorted(y.yerlestir(dizi[:3], dizi[2:3])) == sorted(dizi[:3])


def test_siranin_payi_geri_bulunur():
    """Bilinen eğri: aynı ürün aynı gün iki listede başka sırada, iyi ürün yukarıda dursa bile."""
    r = np.random.default_rng(5)
    dogru = (2 / (1 + np.arange(1, UZUN + 1))) ** 0.8
    satir = []
    for g in range(60):
        ilgi = r.gamma(3, 0.03, 60)
        for l in range(2):
            sira = np.argsort(-(ilgi * r.lognormal(0, 0.5, 60)))[:UZUN]
            for i, o in enumerate(sira):
                satir.append((g, f"l{l}", i + 1, f"o{o}", 4000, r.poisson(4000 * min(ilgi[o] * dogru[i], 0.9)), True))
    k = pd.DataFrame(satir, columns=["gun", "liste", "sira", "option_id", "gosterim", "tiklama", "listede"])
    e = egri(k)
    assert np.abs(e / dogru - 1).max() < 0.06


def test_duzeltme_kotu_yerdeki_iyi_urunu_gorur():
    """İki ürün, biri 1. sırada biri 40.: ham tıklama yukarıdakini, düzeltilmiş ilgi asıl istenen ürünü seçer."""
    u = kunye(12)
    u[["alt", "cinsiyet"]] = "a"
    k = Kayit.bos(30, 12, np.zeros((30, 12)), np.ones(UZUN))
    k.gos[:] = 1000
    k.etkin[:] = 1000 * 0.3
    k.etkin[:, 0], k.etkin[:, 1] = 1000, 100
    k.tik[:] = k.etkin * 0.05
    k.tik[:, 0], k.tik[:, 1] = 40, 12
    g = gorunum(29, 12)
    assert y.Tiklama().puan(29, g, k)[0] > y.Tiklama().puan(29, g, k)[1]
    p = y.Duzeltilmis(u).puan(29, g, k)
    assert p[1] > p[0]


def test_fermuar_birer_birer_alir_ve_urun_dusurmez():
    a, b = np.array([1, 2, 3, 4, 5]), np.array([5, 1, 4, 3, 2])
    assert y.fermuarla(a, b).tolist() == [1, 5, 2, 4, 3]
    r = np.random.default_rng(0)
    for n in (1, 2, 7, 48):
        x = r.permutation(n)
        assert sorted(y.fermuarla(x, r.permutation(x))) == list(range(n))

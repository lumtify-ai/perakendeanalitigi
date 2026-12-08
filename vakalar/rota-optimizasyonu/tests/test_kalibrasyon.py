"""Kalibrasyon (`rota_opt.kalibrasyon`) ve ortamı (`kosucu.kalibrasyon_ortami`): ayar yalnız 2023
pazartesilerinde, yol 0'da; seçim kuralı; ızgara (Ruling R30)."""

import ast
import importlib
import inspect
from types import SimpleNamespace

import pandas as pd
import pytest

from oyuncak import PAZARTESILER, SALI
from rota_opt import girdi, kalibrasyon, kollar, kosucu, sabitler
from rota_opt.ayar import Ayar

KAL = PAZARTESILER[:1]  # 2023-01-02
MANSET = PAZARTESILER[1:]


@pytest.fixture(scope="module")
def ortam(oyuncak):
    return kosucu.kalibrasyon_ortami(oyuncak, KAL)


def _plan(veri, gun):
    return kollar.k0_lumoda(girdi.kol_girdisi(veri, [gun]))


def _ice_aktarilan(m) -> set[str]:
    agac = ast.parse(inspect.getsource(m))
    adlar = set()
    for d in ast.walk(agac):
        if isinstance(d, ast.Import):
            adlar |= {a.name for a in d.names}
        elif isinstance(d, ast.ImportFrom):
            taban = ("rota_opt" + (f".{d.module}" if d.module else "")) if d.level else d.module
            adlar |= {taban} | {f"{taban}.{a.name}" for a in d.names}
    return adlar


def _yol_alir(f) -> bool:
    try:
        return any(p in ("yol", "yollar") for p in inspect.signature(f).parameters)
    except (TypeError, ValueError):
        return False


def test_kalibrasyon_manseti_goremez(oyuncak, ortam):
    """Review Focus 2: ortamın girdisinde yalnız 2023 satırı var; ölçücü 2023 dışı ve pazartesi dışı
    tarihi reddeder; ortam manşet ya da pazartesi dışı günle kurulmaz; `kalibrasyon` ölçüm motorunu,
    gizli gerçeği, ölçüm tarafını ve yol alan hiçbir fonksiyonu içe aktarmaz (paket içi kapanış dahil)."""
    for tablo in (ortam.girdi.teslimat, ortam.girdi.lumoda_rota):
        assert (pd.to_datetime(tablo.tarih).dt.year == sabitler.KAL_YILI).all()
    assert list(ortam.girdi.gunler) == list(KAL)
    ortam.olc0(_plan(oyuncak, KAL[0]))  # kendi günü ölçülür
    for gun in (*MANSET, SALI):
        with pytest.raises(ValueError, match="kalibrasyon"):
            ortam.olc0(_plan(oyuncak, gun))
        with pytest.raises(ValueError):
            kosucu.kalibrasyon_ortami(oyuncak, [*KAL, gun])

    yasak = ("perakende_veri.lojistik.olc", "perakende_veri.lojistik.gizli", "perakende_veri.lojistik.rota",
             *(f"rota_opt.{m}" for m in sabitler.OLCUM_MODULLERI if m != "kalibrasyon"))
    gorulen, sira = set(), ["kalibrasyon"]
    while sira:
        ad = sira.pop()
        if ad in gorulen:
            continue
        gorulen.add(ad)
        m = importlib.import_module(f"rota_opt.{ad}")
        for i in _ice_aktarilan(m):
            assert not any(i == y or i.startswith(y + ".") for y in yasak), f"{ad} → {i}"
            p = i.split(".")
            if p[0] == "rota_opt" and len(p) > 1 and importlib.util.find_spec(f"rota_opt.{p[1]}"):
                sira.append(p[1])
        for nesne in vars(m).values():
            if inspect.isfunction(nesne) and nesne.__module__ == m.__name__:
                assert not _yol_alir(nesne), f"{ad}.{nesne.__name__} yol alıyor"
    assert "olcu" not in gorulen and "kosucu" not in gorulen


def test_lumoda_gec0_ortamin_olcucusuyle(oyuncak, ortam):
    assert ortam.lumoda_gec0 == ortam.olc0(_plan(oyuncak, KAL[0])).ozet["gec"]


def _sahte(oyuncak, satirlar, lumoda_gec0):
    """Ayar başına sırayla `satirlar`'ın ozet'ini veren ölçücü; planlar K0'ınki (geçerli)."""
    ayarlar = tuple(Ayar(guvenlik_dk=g) for g, *_ in satirlar)
    kol = kollar.FonksiyonKol("KX", True, kollar.k0_lumoda, ayarlar)
    sira = iter(satirlar)

    def olc0(plan):
        g, tl, gec, kap, sur = next(sira)
        return SimpleNamespace(ozet={"tl": tl, "tl_rota": tl, "tl_parsiyel": 0.0, "rota": 1, "kiralik_rota": 0,
                                     "gec": gec, "gec_rotali": gec, "itilen": 0, "kapasite_ihlali": kap,
                                     "surucu_ihlali": sur})

    o = kalibrasyon.KalibrasyonOrtami(girdi=girdi.kol_girdisi(oyuncak, KAL), olc0=olc0, lumoda_gec0=lumoda_gec0)
    return kalibrasyon.kalibre(kol, o)


def test_kalibre_en_ucuz_gecen(oyuncak):
    """Adaylar ihlalsiz ve geçi Lumoda'nınkini aşmayanlar; en ucuz seçilir, TL eşitliğinde büyük pay."""
    r = _sahte(oyuncak, [(0, 80.0, 5, 0, 0),     # geç fazla
                         (30, 85.0, 4, 0, 1),    # sürücü ihlali
                         (60, 95.0, 4, 0, 0),
                         (90, 95.0, 3, 0, 0),    # 60 ile eşit TL: büyük pay
                         (120, 97.0, 2, 0, 0),
                         (180, 70.0, 4, 1, 0)],  # kapasite ihlali
               lumoda_gec0=4)
    assert r.gecti and r.ayar == Ayar(guvenlik_dk=90)
    assert r.tablo.aday.tolist() == [False, False, True, True, True, False]
    assert r.tablo.guvenlik_dk.tolist() == [0, 30, 60, 90, 120, 180]
    assert list(r.tablo.columns) == list(kalibrasyon.TABLO_SUTUNLARI)
    r = _sahte(oyuncak, [(0, 99.0, 4, 0, 0), (30, 98.0, 4, 0, 0), (60, 99.5, 1, 0, 0)], lumoda_gec0=4)
    assert r.gecti and r.ayar == Ayar(guvenlik_dk=30)


def test_kalibre_gecen_yoksa_isaretler(oyuncak):
    """Aday yoksa geçi en az olan (eşitlikte düşük TL, sonra büyük pay), `gecti = False`."""
    r = _sahte(oyuncak, [(0, 80.0, 9, 0, 0), (30, 90.0, 6, 0, 0), (60, 85.0, 6, 0, 0), (90, 85.0, 6, 0, 0),
                         (120, 70.0, 7, 0, 0)], lumoda_gec0=4)
    assert not r.gecti and r.ayar == Ayar(guvenlik_dk=90)
    assert not r.tablo.aday.any()


def test_kalibre_plani_denetler(oyuncak):
    """Kalibrasyon geçersiz planı ölçmeden reddeder (Review Focus 1)."""
    def bozuk(g, a):
        p = kollar.k0_lumoda(g)
        return p[p.teslimat_id != p.teslimat_id.iloc[0]]

    kol = kollar.FonksiyonKol("KX", True, bozuk, (Ayar(),))
    o = kalibrasyon.KalibrasyonOrtami(girdi=girdi.kol_girdisi(oyuncak, KAL),
                                      olc0=lambda p: pytest.fail("geçersiz plan ölçüldü"), lumoda_gec0=0)
    with pytest.raises(ValueError, match="kapsama"):
        kalibrasyon.kalibre(kol, o)


def test_izgara_r30():
    """R30: kalibre edilen her kol yalnız güvenlik payını tarar; sürüş payı ve λ tek, varsayılan değer."""
    assert sabitler.IZGARA_SURUS_PAYI == (sabitler.SURUS_PAYI,)
    assert sabitler.IZGARA_TASARRUF_LAMBDA == (sabitler.TASARRUF_LAMBDA,)
    for kol in kollar.KOLLAR.values():
        if kol.kalibre_edilir:
            assert kol.izgara() == [Ayar(guvenlik_dk=x) for x in sabitler.IZGARA_GUVENLIK_DK]
        else:
            assert kol.izgara() == [Ayar()]


@pytest.mark.veri
def test_lumoda_gec0_yayimlananla_ayni(veri):
    """`lumoda_gec0`, yayımlanan `lumoda_rota_durak`'ın kalibrasyon günlerindeki zamansız teslimat
    sayısıdır (bir payı zamansızsa teslimat zamansız)."""
    kal = girdi.gun_bol(girdi.pazartesiler(veri))[0]
    assert len(kal) == 52
    o = kosucu.kalibrasyon_ortami(veri, kal)
    d = veri.tablolar["lumoda_rota_durak"]
    d = d[pd.to_datetime(d.tarih).dt.normalize().isin(kal)]
    assert o.lumoda_gec0 == int((~d.groupby("teslimat_id").zamaninda.all()).sum())
    assert o.lumoda_gec0 == 318

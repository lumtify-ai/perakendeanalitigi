"""Çapa (spec §4.3) ve tasarımın ön ölçümü. Yalnız 2023: `tam` fikstürü teslimatları orada keser."""

import pandas as pd
import pytest

from ag_opt import atama, girdi, olcu, tasima
from ag_opt import sabitler as s
from perakende_veri.lojistik import ag
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI

pytestmark = pytest.mark.veri
GEBZE = ("GEBZE",)


@pytest.fixture(scope="module")
def gunler():
    return pd.date_range(*s.KAL)


def test_capa_a0(tam, gunler):
    """Lumoda'nın son ayağı yol 0'da yayımlanan sefer kaydının toplamıdır, teslim günü yayımlanan varış − çıkıştır."""
    assert set(tam.tablolar) == set(ag.TABLO_ADLARI)
    kol = olcu.Kol("A0", GEBZE, tasima.lumoda)
    o = olcu.olc(kol, tam, 0, gunler)
    kayit = pd.read_parquet(CIKTI_DIZINI / "parquet" / "lumoda_rota_maliyet.parquet", columns=["tarih", "tl"],
                            filters=[("tarih", ">=", gunler[0]), ("tarih", "<=", gunler[-1])])
    assert kayit.tarih.max() <= gunler[-1]
    assert o.ozet["donem_kamyon_tl"] == pytest.approx(kayit.tl.sum(), rel=1e-12)
    # kayıt yalnız kamyonludur; parsiyelin bedeli yayımlanan tarifeden
    t = tam.tablolar["teslimat"]
    km = t.hedef.map(tam.tablolar["mesafe"].query("kaynak == 'DEPO'").set_index("hedef").km)
    tarife = tam.tablolar["parsiyel_tarife"]
    dilim = pd.cut(km, [*tarife.km_alt, float("inf")], labels=False)
    parsiyel = (t.palet * tarife.palet_tl.to_numpy()[dilim])[km > 830].sum()
    assert o.ozet["donem_son_ayak_tl"] == pytest.approx(kayit.tl.sum() + parsiyel, rel=1e-12)

    gun = (t.varis_tarihi - t.tarih).dt.days
    assert (olcu.gun_vektoru(kol, tam)[t.hedef].to_numpy() == gun.to_numpy()).all()


def test_hacim_bir_kat_yayimlanandir(tam):
    pd.testing.assert_frame_equal(girdi.hacim(tam, 1).tablolar["teslimat"], tam.tablolar["teslimat"])


# Tasarımın ön ölçümü (spec §0, plan Görev 1): 2023, yol 0, yıllık maliyet, milyon TL. Atama None: motorun varsayılanı.
ON_OLCUM = [
    ("Gebze, bugünkü kural", GEBZE, "lumoda", None, 50.94),
    ("Gebze, 350 km", GEBZE, "sinir", None, 36.38),
    ("Gebze, yüke göre", GEBZE, "yuk", None, 34.79),
    ("İzmir, hız", ("GEBZE", "IZMIR"), "yuk", "hiz", 40.34),
    ("Ankara aktarma, hız", ("GEBZE", "ANKARA"), "aktarma", "hiz", 43.29),
    ("Ankara aktarma, maliyet", ("GEBZE", "ANKARA"), "aktarma", "maliyet", 40.00),
    ("Ankara depo, hız", ("GEBZE", "ANKARA"), "yuk", "hiz", 51.71),
    ("Ankara depo, maliyet", ("GEBZE", "ANKARA"), "yuk", "maliyet", 46.09),
    ("Adana, hız", ("GEBZE", "ADANA"), "yuk", "hiz", 57.31),
    ("Adana, maliyet", ("GEBZE", "ADANA"), "yuk", "maliyet", 45.35),
]


@pytest.mark.parametrize("ad, acik, kural, hangi, beklenen", ON_OLCUM, ids=[x[0] for x in ON_OLCUM])
def test_on_olcum(tam, gunler, ad, acik, kural, hangi, beklenen):
    veri = girdi.aktarma_ankara(tam) if kural == "aktarma" else tam
    kural = {"lumoda": tasima.lumoda, "sinir": tasima.sinir(350)}.get(kural) or tasima.yuke_gore(veri.tablolar)
    secim = {None: lambda: None, "hiz": lambda: atama.hiz(acik, veri),
             "maliyet": lambda: atama.maliyet(acik, veri, kural, gunler)}[hangi]()
    o = olcu.olc(olcu.Kol(ad, acik, kural, secim), veri, 0, gunler)
    assert o.ozet["yillik_tl"] / 1e6 == pytest.approx(beklenen, abs=0.02)

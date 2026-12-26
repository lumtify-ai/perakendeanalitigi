"""Rota yöntemiyle kontrol: yeniden kurulan girdi, planların geçerliliği, yıllık ölçü ve Rota vakasıyla aynılık."""

import os
from pathlib import Path

import pandas as pd
import pytest

import rota_opt
from ag_opt import pazartesi, tasima
from ag_opt import sabitler as s
from oyuncak import PAZARTESI1, PAZARTESI2, SALI, SONRA, planla
from perakende_veri.lojistik.olc import rota_olc
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI
from rota_opt import denetim, kosucu, zaman
from rota_opt.olcu import olc_gec

PAZARTESILER = [PAZARTESI1, PAZARTESI2]
SINIRLAR = (350, 830)
# Rota vakasının plan önbelleği (git dışı); başka bir kopyadaysa ROTA_PLANLARI ile gösterilir
PLANLAR = Path(os.environ.get("ROTA_PLANLARI", Path(rota_opt.__file__).parents[1] / "cikti" / "planlar"))


def _parsiyel(plan) -> set:
    return set(plan.teslimat_id[plan.arac_tipi == "parsiyel"])


# --- Girdi -------------------------------------------------------------------------------

def test_830_yayimlanan_girdi(oyuncak):
    g = pazartesi.girdi(oyuncak, PAZARTESILER, 830)
    pd.testing.assert_frame_equal(g.lumoda_rota, planla(tasima.lumoda, oyuncak.tablolar, PAZARTESILER))
    assert list(g.gunler) == PAZARTESILER and set(g.teslimat.tarih) == set(PAZARTESILER)
    assert "lumoda_rota" not in oyuncak.tablolar  # verilen veri değişmez


def test_sinir_parsiyeli_buyutur(oyuncak):
    """Sınır yalnız `lumoda_rota`'yı değiştirir: öteki alanlar aynıdır, sınırdan uzaktakiler parsiyeldir."""
    yakin, uzak = (pazartesi.girdi(oyuncak, PAZARTESILER, km) for km in SINIRLAR)
    assert _parsiyel(yakin.lumoda_rota) > _parsiyel(uzak.lumoda_rota)
    km = oyuncak.tablolar["mesafe"].query("kaynak == 'DEPO'").set_index("hedef").km
    for g, sinir in ((yakin, 350), (uzak, 830)):
        assert _parsiyel(g.lumoda_rota) == set(g.teslimat.teslimat_id[g.teslimat.hedef.map(km) > sinir])
    for ad, tablo in yakin.tablolar().items():
        pd.testing.assert_frame_equal(tablo, getattr(uzak, ad))


# --- Planlar --------------------------------------------------------------------------------

@pytest.mark.parametrize("sinir", SINIRLAR)
@pytest.mark.parametrize("kol", pazartesi.KOLLAR)
def test_rota_opt_planlari_gecerli(oyuncak, kol, sinir):
    for gun in PAZARTESILER:
        p = pazartesi.plan(kol, oyuncak, gun, sinir)
        denetim.plan_denetle(p, pazartesi.girdi(oyuncak, [gun], sinir))
        z = pazartesi.olc(p, oyuncak, 0, [gun])
        assert z["kapasite_ihlali"] == z["surucu_ihlali"] == 0


@pytest.mark.parametrize("sinir", SINIRLAR)
def test_k3_siniri_gecemez_k5_gecebilir(oyuncak, sinir):
    """K3 sınırdan uzağı hep parsiyele verir, yakını hiç vermez; K5 yakını vermez, uzağı ucuzsa kamyona alır."""
    for gun in PAZARTESILER:
        uzak = _parsiyel(pazartesi.girdi(oyuncak, [gun], sinir).lumoda_rota)
        assert _parsiyel(pazartesi.plan("K3", oyuncak, gun, sinir)) == uzak
        assert _parsiyel(pazartesi.plan("K5", oyuncak, gun, sinir)) <= uzak


def test_yuk_a2_kuralidir(oyuncak):
    """Sınır `yuk`'ü değiştirmez."""
    beklenen = planla(tasima.yuke_gore(oyuncak.tablolar), oyuncak.tablolar, [PAZARTESI1])
    for sinir in SINIRLAR:
        pd.testing.assert_frame_equal(pazartesi.plan("yuk", oyuncak, PAZARTESI1, sinir), beklenen)


@pytest.mark.parametrize("sinir", SINIRLAR)
def test_k5_yuk_k5ten_pahali_planlanmaz(oyuncak, sinir):
    """Kuralın karşılaştırdığı bedelle de, rota_opt'un kiralık primli planlanan bedeliyle de."""
    fark = []
    for gun in PAZARTESILER:
        g = pazartesi.girdi(oyuncak, [gun], sinir)
        k5, yuk = (pazartesi.plan(k, oyuncak, gun, sinir) for k in ("K5", "K5_yuk"))
        pd.testing.assert_frame_equal(yuk, pazartesi.cevir(k5, oyuncak))
        assert _parsiyel(yuk) >= _parsiyel(k5)
        b = tasima.sefer_bedeli(yuk, g.teslimat, oyuncak.tablolar, "DEPO").groupby("grup")[["kamyon_tl", "parsiyel_tl"]].sum()
        assert (b.kamyon_tl <= b.parsiyel_tl).all()
        a, c = (tasima.teslimat_bedeli(p, g.teslimat, oyuncak.tablolar, "DEPO").sum() for p in (k5, yuk))
        assert c <= a + 1e-6 and zaman.plan_tl(yuk, g)["toplam"] <= zaman.plan_tl(k5, g)["toplam"] + 1e-6
        fark.append(a - c)
    if sinir == 830:
        assert max(fark) > 1_000  # çevrilen sefer var: karşılaştırma boş değil


def test_bilinmeyen_kol(oyuncak):
    with pytest.raises(ValueError, match="K4"):
        pazartesi.plan("K4", oyuncak, PAZARTESI1, 830)


# --- Ölçü -------------------------------------------------------------------------------------

def _k0(veri, gunler):
    return pazartesi.girdi(veri, gunler, 830).lumoda_rota


def test_yillik_elle(oyuncak):
    """Dönem toplamı × 365 / (7 × hafta); teslimatı olmayan haftalar da sayılır."""
    for gunler, hafta in (([PAZARTESI1], 1), (PAZARTESILER, 2), ([PAZARTESI1, SONRA], 10)):
        p = _k0(oyuncak, gunler)
        o, z = rota_olc(p, oyuncak, 0).ozet, pazartesi.olc(p, oyuncak, 0, gunler)
        assert z["hafta"] == hafta and z["donem_tl"] == o["tl"]
        for ad, kaynak in (("tl", "tl"), ("kamyon_tl", "tl_rota"), ("parsiyel_tl", "tl_parsiyel"), ("km", "km")):
            assert z[f"yillik_{ad}"] == pytest.approx(o[kaynak] * 365 / (7 * hafta)), ad
        assert z["yillik_tl"] == pytest.approx(z["yillik_kamyon_tl"] + z["yillik_parsiyel_tl"])
        assert z["sefer"] == o["rota"]


@pytest.mark.parametrize("yol", [0, 3])
@pytest.mark.parametrize("kol", pazartesi.KOLLAR)
def test_gec_rota_dizisinin_sayisi(oyuncak, kol, yol):
    """`gec_rota` ve `gec`, rota_opt'un `gec` ve `gec_rotali`'sidir; teslimatların hepsi ya kamyonda ya parsiyelde."""
    p = pd.concat([pazartesi.plan(kol, oyuncak, g, 350) for g in PAZARTESILER], ignore_index=True)
    o = olc_gec(p, oyuncak, yol, rota_olc(_k0(oyuncak, PAZARTESILER), oyuncak, yol)).ozet
    z = pazartesi.olc(p, oyuncak, yol, PAZARTESILER)
    assert (z["gec_rota"], z["gec"]) == (o["gec"], o["gec_rotali"])
    assert z["kamyonlu_teslimat"] + z["parsiyel_teslimat"] == p.teslimat_id.nunique()


def test_pazartesi_disi_olculmez(oyuncak):
    with pytest.raises(ValueError, match="pazartesi"):
        pazartesi.olc(_k0(oyuncak, [SALI]), oyuncak, 0, [SALI])


def test_eksik_pazartesi_olculmez(oyuncak):
    """Planı olmayan teslimatlı pazartesi dönemi sessizce ucuzlatırdı. Teslimatı olmayan pazartesi eksik değildir, haftası
    sayılır."""
    ilk = _k0(oyuncak, [PAZARTESI1])
    with pytest.raises(ValueError, match="2023-01-09"):
        pazartesi.olc(ilk, oyuncak, 0, PAZARTESILER)
    with pytest.raises(ValueError, match="2023-01-02"):  # istenmeyen gün
        pazartesi.olc(_k0(oyuncak, PAZARTESILER), oyuncak, 0, [PAZARTESI2])
    assert pazartesi.olc(_k0(oyuncak, PAZARTESILER), oyuncak, 0, pd.date_range(PAZARTESI1, periods=4, freq="W-MON"))["hafta"] == 4


def test_donemeyen_elle(oyuncak):
    """Ankara'nın 40 paletlik teslimatı tek araca sığmaz: 350 km sınırında K5 onu kamyona geri alamaz, 830'da zaten
    kamyondadır."""
    d = pazartesi.donemeyen(oyuncak, PAZARTESILER, 350)
    assert (d["teslimat"], d["palet"], d["pazartesi"]) == (2, 62, 2)  # M004'ün 40, Adana'daki M008'in 22 paleti
    assert pazartesi.donemeyen(oyuncak, PAZARTESILER, 830)["palet"] == 22
    assert pazartesi.donemeyen(oyuncak, [PAZARTESI1], 830) == {
        "teslimat": 0, "palet": 0, "pazartesi": 0, "kamyon_ucuz": 0, "kacan_tl": 0.0}
    k5 = pazartesi.plan("K5", oyuncak, PAZARTESI1, 350)
    t = oyuncak.tablolar["teslimat"]
    buyuk = t.teslimat_id[(t.tarih == PAZARTESI1) & (t.palet == 40)].item()
    assert buyuk in _parsiyel(k5)
    # yalnız o teslimat, kamyonla ve parsiyelle: 18 + 18 + 4 palet
    b = tasima.sefer_bedeli(planla(tasima.secilen(frozenset()), oyuncak.tablolar | {"teslimat": t[t.teslimat_id == buyuk]}),
                            t, oyuncak.tablolar, "DEPO")
    assert len(b) == 3
    ankara = pazartesi.donemeyen(oyuncak, [PAZARTESI1], 350)
    assert ankara["kacan_tl"] == pytest.approx(max(b.parsiyel_tl.sum() - b.kamyon_tl.sum(), 0))
    assert ankara["kamyon_ucuz"] == int(ankara["kacan_tl"] > 0)


# --- Yayımlanan katman, 2023 ------------------------------------------------------------------------

@pytest.mark.veri
def test_yayimlanan_girdi_ve_k0(tam):
    """830'da girdi yayımlanan `lumoda_rota`'dır; ölçümü Rota vakasının 2023 kalibrasyonundaki K0'dır. O sayı 52
    pazartesinin toplamıdır, yıla çevrilmiş hali 365 / 364 katıdır."""
    gunler = pd.date_range(*s.KAL, freq="W-MON")
    g = pazartesi.girdi(tam, gunler, 830)
    kayit = pd.read_parquet(CIKTI_DIZINI / "parquet" / "lumoda_rota.parquet", filters=[("tarih", "<=", gunler[-1])])
    pd.testing.assert_frame_equal(g.lumoda_rota, kayit[kayit.tarih.isin(gunler)].reset_index(drop=True))
    z = pazartesi.olc(g.lumoda_rota, tam, 0, gunler)
    assert z["hafta"] == 52 and z["gec"] == z["gec_rota"] == 318
    assert z["donem_tl"] == pytest.approx(35_729_987.505, abs=0.01)
    assert z["yillik_tl"] == pytest.approx(z["donem_tl"] * 365 / 364)


@pytest.mark.veri
@pytest.mark.parametrize("gun", ["2023-01-09", "2023-06-05", "2023-11-20"])
@pytest.mark.parametrize("kol", ["K3", "K5"])
def test_rota_vakasiyla_ayni(tam, kol, gun):
    """830'da plan, Rota vakasının önbelleğindekiyle aynıdır (aynı kod, veri ve ayarla kurulmuş olan)."""
    gun = pd.Timestamp(gun)
    ad = kosucu.Kosucu(tam).plan_yolu(kol, pazartesi.AYAR, gun)
    yol = PLANLAR / ad.parent.name / ad.name
    if not yol.exists():
        pytest.skip(f"Rota vakasının önbelleği yok: {ad.parent.name}/{ad.name}")
    pd.testing.assert_frame_equal(pazartesi.plan(kol, tam, gun, 830), pd.read_parquet(yol))

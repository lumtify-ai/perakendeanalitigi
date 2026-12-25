"""Ağ ölçümü ve girdinin değiştirilmiş kopyaları."""

import dataclasses
import json

import numpy as np
import pandas as pd
import pytest

from ag_opt import atama, girdi, olcu, tasima
from ag_opt import sabitler as s
from oyuncak import GUNLER, MAGAZA, planla
from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.fizik import lumoda_kolile
from perakende_veri.lojistik.olc import ag_olc, rota_olc
from rota_opt.olcu import gec_sayisi

GEBZE = ("GEBZE",)


@pytest.fixture(scope="module")
def olcumler(oyuncak):
    """Lumoda, yüke göre ve üç tesisli ağ (her mağaza en erken varan tesise)."""
    acik, yuk = ("GEBZE", "ANKARA", "IZMIR", "ADANA"), tasima.yuke_gore(oyuncak.tablolar)
    kollar = [olcu.Kol("A0", GEBZE, tasima.lumoda), olcu.Kol("A2", GEBZE, yuk),
              olcu.Kol("hepsi", acik, yuk, atama.hiz(acik, oyuncak))]
    return {k.ad: olcu.olc(k, oyuncak, 0, GUNLER) for k in kollar}


@pytest.mark.parametrize("ad", ["A0", "A2", "hepsi"])
def test_ozet_kalemleri_toplami(olcumler, ad):
    """Beş kalem yıllığı verir; tesis, mağaza ve hafta tabloları aynı parayı ve malı dağıtır."""
    o = olcumler[ad]
    z = o.ozet
    assert z["yillik_tl"] == pytest.approx(sum(z[f"yillik_{k}_tl"] for k in ("son_ayak", "ana_hat", "el_degistirme", "sabit", "acilis")))
    assert o.tesis.yillik_tl.sum() == pytest.approx(z["yillik_tl"])
    assert o.magaza.son_ayak_tl.sum() == pytest.approx(z["donem_son_ayak_tl"])
    assert o.magaza.palet.sum() == o.tesis.palet.sum() and o.magaza.teslimat.sum() == z["teslimat"]
    for k in ("son_ayak", "ana_hat", "el_degistirme"):
        assert o.haftalik[f"{k}_tl"].sum() == pytest.approx(z[f"donem_{k}_tl"]), k
    assert o.haftalik.hafta.tolist() == ["2023-01-02", "2023-01-09"]
    assert z["kamyonlu_teslimat"] + z["parsiyel_teslimat"] == z["teslimat"]
    assert (z["donem_ana_hat_tl"] > 0) == (ad == "hepsi")


def test_repl_gun_elle(olcumler):
    """Replenishment paleti: 1 günde 11 (İstanbul, Eskişehir), 2 günde 79 (Ankara, Kayseri, Adana), 3 günde 3 (Erzurum).
    Bütün mal: cumartesinin ilk dağıtımı Kayseri'ye 9, Erzurum'a 6 palet daha."""
    z = olcumler["A0"].ozet
    assert z["gun_kayan"] == 0
    assert z["repl_gun"] == pytest.approx((11 + 2 * 79 + 3 * 3) / 93)
    assert z["ort_teslim_gun"] == pytest.approx((11 + 2 * 88 + 3 * 9) / 108)
    assert [z[f"gun{g}_pay"] for g in (1, 2, 3)] == pytest.approx([11 / 108, 88 / 108, 9 / 108])


def test_gun_hedeften_sayilir(oyuncak):
    """Replenishment'ın günü ve gün payları hedef günden: satış koşusu onu görür. Gebze'nin kamyonları yolda kalsa da
    (burada yollar iki buçuk kat uzun sürer) İzmir gün kazandırmış görünmez; gerçekleşen gün ayrıca durur."""
    m = oyuncak.tablolar["mesafe"]
    yavas = dataclasses.replace(oyuncak, tablolar=oyuncak.tablolar | {"mesafe": m.assign(plan_dk=2.5 * m.plan_dk)})
    acik, hep_kamyon = ("GEBZE", "IZMIR"), tasima.secilen(frozenset())
    a, b = (olcu.olc(k, yavas, 3, GUNLER).ozet for k in (
        olcu.Kol("a", GEBZE, hep_kamyon), olcu.Kol("b", acik, tasima.sinir(0), atama.hiz(acik, yavas))))
    assert a["gun_kayan"] > 0 == b["gun_kayan"]
    assert a["repl_gun_gerceklesen"] > a["repl_gun"] and a["ort_teslim_gun"] > a["ort_hedef_gun"]
    assert a["repl_gun"] == b["repl_gun"] == b["repl_gun_gerceklesen"] == pytest.approx((11 + 2 * 79 + 3 * 3) / 93)
    assert sum(g * a[f"gun{g}_pay"] for g in (1, 2, 3)) == pytest.approx(a["ort_hedef_gun"])


def test_magaza_tablosu(olcumler):
    m = olcumler["A2"].magaza.set_index("magaza_id")
    assert m.index.tolist() == MAGAZA.magaza_id.tolist()
    assert m.palet["M004"] == 46 and m.teslimat["M004"] == 3
    # o günlerde teslimatı olmayan mağaza düşmez; parsiyel payı bilinmez
    assert m.loc[["M009", "M010"], ["teslimat", "palet", "son_ayak_tl"]].eq(0).all(axis=None)
    assert m.parsiyel_pay[["M009", "M010"]].isna().all() and m.parsiyel_pay.drop(["M009", "M010"]).between(0, 1).all()
    lumoda = olcumler["A0"].magaza.set_index("magaza_id").parsiyel_pay.dropna()
    assert lumoda.to_dict() == {m: float(m in ("M007", "M008")) for m in lumoda.index}  # 830 km'den uzaktakiler


@pytest.mark.parametrize("yol", [0, 3])
def test_gec_rota_dizisinin_tanimiyla(oyuncak, yol):
    """`gec_rota`: rotalı geçler ile Lumoda'nın kamyonla gönderip kolun parsiyele verdikleri; rota_opt'un sayısı."""

    lumoda = ag_olc(list(GEBZE), oyuncak, yol, gunler=GUNLER).rota
    for kural in (tasima.lumoda, tasima.sinir(350), tasima.yuke_gore(oyuncak.tablolar)):
        with tasima.uygula(kural):
            kol = ag_olc(list(GEBZE), oyuncak, yol, gunler=GUNLER).rota
        z = olcu.olc(olcu.Kol("x", GEBZE, kural), oyuncak, yol, GUNLER).ozet
        assert z["gec_rota"] == gec_sayisi(kol, lumoda)
        assert z["gec"] == round((1 - z["zamaninda_pay"]) * z["kamyonlu_teslimat"])
    assert z["gec_rota"] > z["gec"]


def test_gun_vektoru(oyuncak, olcumler):
    """Hedef gün ölçümden değil kuraldan gelir; ölçülen mağazalarda `magaza` tablosununkiyle aynıdır."""
    acik = ("GEBZE", "ANKARA", "IZMIR", "ADANA")
    kol = olcu.Kol("hepsi", acik, tasima.lumoda, atama.hiz(acik, oyuncak))
    gun = olcu.gun_vektoru(kol, oyuncak)
    assert gun.to_dict() == olcumler["hepsi"].magaza.set_index("magaza_id").hedef_gun.to_dict()
    assert gun.index.tolist() == MAGAZA.magaza_id.tolist()
    lumoda = olcu.gun_vektoru(olcu.Kol("A0", GEBZE, tasima.lumoda), oyuncak)
    assert lumoda.to_dict() == dict(zip(MAGAZA.magaza_id, (1, 1, 1, 2, 2, 2, 3, 2, 2, 1)))
    assert (gun <= lumoda).all() and gun["M004"] == gun["M008"] == 1


def test_kismi_atama_varsayilani_ezer(oyuncak):
    kol = olcu.Kol("x", ("GEBZE", "ANKARA"), tasima.lumoda, {"M004": "GEBZE"})
    m = olcu.olc(kol, oyuncak, 0, GUNLER).magaza.set_index("magaza_id")
    assert m.tesis_id["M004"] == "GEBZE" and m.tesis_id["M005"] == "ANKARA"
    assert m.hedef_gun["M004"] == 2 and m.hedef_gun["M005"] == 1


def test_json_gidis_donus(olcumler):
    for o in olcumler.values():
        metin = json.dumps(o.sozluk())
        d = olcu.Olcum.sozlukten(json.loads(metin))
        assert (d.ad, d.yol, d.ozet) == (o.ad, o.yol, o.ozet)
        for ad in ("tesis", "magaza", "haftalik"):
            pd.testing.assert_frame_equal(getattr(d, ad), getattr(o, ad), check_dtype=False)


# --- Girdinin kopyaları ------------------------------------------------------------------------

def _degismedi(once: dict, veri) -> bool:
    return all(once[ad].equals(veri.tablolar[ad]) for ad in once)


def test_aktarma_ankara_orijinali_degistirmez(oyuncak):
    once = {ad: d.copy() for ad, d in oyuncak.tablolar.items()}
    yeni = girdi.aktarma_ankara(oyuncak)
    assert _degismedi(once, oyuncak)
    a, b = (v.tablolar["aday_tesis"].set_index("tesis_id") for v in (oyuncak, yeni))
    assert b.loc["ANKARA", list(s.ANKARA_AKTARMA)].to_dict() == s.ANKARA_AKTARMA
    assert b.loc["ANKARA", ["sehir", "enlem", "boylam"]].equals(a.loc["ANKARA", ["sehir", "enlem", "boylam"]])
    pd.testing.assert_frame_equal(a.drop(index="ANKARA"), b.drop(index="ANKARA"))
    # kira dışında İzmir aktarması: 1.000 m², Ankara'nın 150 TL'si İzmir'in 170'i yerine
    izmir = a.loc["IZMIR"]
    assert s.ANKARA_AKTARMA == {
        "tur": ls.AKTARMA_TURU, "yillik_sabit_tl": izmir.yillik_sabit_tl - 1_000 * 20 * 12, "acilis_tl": izmir.acilis_tl,
        "kapasite_palet_hafta": izmir.kapasite_palet_hafta, "el_degistirme_tl_palet": izmir.el_degistirme_tl_palet}


def test_tarife(oyuncak):
    once = {ad: d.copy() for ad, d in oyuncak.tablolar.items()}
    yeni = girdi.tarife(oyuncak, 1.5)
    assert _degismedi(once, oyuncak)
    np.testing.assert_allclose(yeni.tablolar["parsiyel_tarife"].palet_tl, once["parsiyel_tarife"].palet_tl * 1.5)


def test_hacim_koliyi_yeniden_sayar(oyuncak):
    """Adet, hacim ve ağırlık katlanır; koli ve palet katlanmaz, yeniden sayılır (yuvarlanmış palet büyütülmez)."""
    once = {ad: d.copy() for ad, d in oyuncak.tablolar.items()}
    t = once["teslimat"]
    y = girdi.hacim(oyuncak, 3).tablolar["teslimat"]
    assert _degismedi(once, oyuncak)
    for c in ("adet", "adet_replenishment", "adet_ilk_dagitim", "hacim_dm3", "agirlik_kg"):
        np.testing.assert_allclose(y[c], 3 * t[c], err_msg=c)
    koli, palet = lumoda_kolile(3 * t.hacim_dm3.to_numpy(), 3 * t.agirlik_kg.to_numpy())
    assert y.koli.tolist() == koli.tolist() and y.palet.tolist() == palet.tolist()
    tek = girdi.hacim(oyuncak, 1).tablolar["teslimat"]
    assert (y.palet < 3 * tek.palet).any()


def test_lumoda_olcumu_rota_olcumuyle_ayni(oyuncak, olcumler):
    """A0'ın son ayağı, motorun rota ölçümünün Lumoda planına verdiği bedeldir."""
    o = rota_olc(planla(tasima.lumoda, oyuncak.tablolar, GUNLER), oyuncak, 0)
    assert olcumler["A0"].ozet["donem_son_ayak_tl"] == o.ozet["tl"]

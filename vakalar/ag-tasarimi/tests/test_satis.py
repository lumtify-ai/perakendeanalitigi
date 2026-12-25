"""Satış koşusu: teslim günü ya da habersiz gecikmesi değişmiş dünyada v4 simülasyonu.

Hızlı testler KÜÇÜK dünyada. `veri` testleri TAM dünyada, koşu başına birkaç dakika ve birkaç GB: bir süreçte sırayla koşar.
"""

import copy
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from ag_opt import gecikme, olcu, satis, tasima
from ag_opt import sabitler as s
from perakende_veri.v4.dunya import dunya_kur, yolda_gun
from perakende_veri.v4.magaza import Olcek
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.sabitler import CIKTI_DIZINI
from perakende_veri.v4.takvim import gun_indisi
from perakende_veri.v4.uret import yayimla

SON = "2023-03-31"
CEYREK = ("2023-01-01", SON)


@pytest.fixture(scope="module")
def dunya():
    return dunya_kur(Olcek.KUCUK)


@pytest.fixture(scope="module")
def bugun(dunya):
    return satis.kos(satis.senaryo("bugün", dunya, None, None), dunya, SON, 0)


# ---------------------------------------------------------------------------
# Senaryo
# ---------------------------------------------------------------------------


def test_senaryo_sirasi(dunya):
    """Vektörler dünyanın mağaza sırasındadır; verilmeyen mağaza yayımlanan gününde ve zamanındadır."""
    yayimlanan = yolda_gun(dunya.depo_mesafe_km).tolist()
    sen = satis.senaryo("x", dunya, {"M077": 1, "M001": 2}, {"M021": 1})
    kimlik = dunya.magazalar.magaza_id.tolist()
    beklenen = dict(zip(kimlik, yayimlanan)) | {"M077": 1, "M001": 2}
    assert dict(zip(kimlik, sen.gun)) == beklenen
    assert [m for m, g in zip(kimlik, sen.gecikme) if g] == ["M021"]
    assert satis.senaryo("bugün", dunya, None, None).gun == tuple(yayimlanan)
    # `olcu.gun_vektoru` Series döner
    assert satis.senaryo("x", dunya, pd.Series({"M077": 1, "M001": 2}), pd.Series({"M021": 1})) == sen


@pytest.mark.parametrize("gun, gec", [({"M001": 6}, None), ({"M001": 0}, None), ({"M001": 1.5}, None), ({"YOK": 1}, None),
                                      (None, {"M001": -1}), (None, {"YOK": 1})])
def test_bozuk_senaryo_reddedilir(dunya, gun, gec):
    with pytest.raises(ValueError):
        satis.senaryo("x", dunya, gun, gec)


def test_online_gunu_degismez(dunya):
    hepsi = dunya.magazalar.magaza_id
    sen = satis.senaryo("hepsi 3", dunya, {m: 3 for m in hepsi}, {m: 1 for m in hepsi})
    online = (dunya.magazalar.tip == "Online").to_numpy()
    assert online.sum() == 1
    assert np.array(sen.gun)[online] == yolda_gun(dunya.depo_mesafe_km)[online] and np.array(sen.gecikme)[online] == 0
    assert set(np.array(sen.gun)[~online]) == {3} and set(np.array(sen.gecikme)[~online]) == {1}


def test_imza(dunya):
    """Koşu bir kez yapılsın diye imza ada değil vektörlere bağlıdır."""
    yayimlanan = dict(zip(dunya.magazalar.magaza_id, yolda_gun(dunya.depo_mesafe_km)))  # numpy tamsayıları
    a = satis.senaryo("A0", dunya, None, None)
    assert a.imza == satis.senaryo("A2", dunya, yayimlanan, {"M001": 0}).imza
    farkli = [a, satis.senaryo("A0", dunya, {"M001": 2}, None), satis.senaryo("A0", dunya, None, {"M001": 1}),
              satis.senaryo("A0", dunya, None, {"M002": 1})]
    assert len({x.imza for x in farkli}) == len(farkli)


# ---------------------------------------------------------------------------
# Koşu
# ---------------------------------------------------------------------------


def test_ayni_gun_ayni_sonuc(dunya):
    """Yayımlanan günlerle koşu değiştirilmemiş dünyanınkidir."""
    a = satis.simule(satis.senaryo("bugün", dunya, None, None), dunya, SON, 0)
    b = simule_et(dunya, gun_sayisi=gun_indisi(SON) + 1)
    for ad in ("satis", "gizli_kayip", "sevkiyat", "stok"):
        pd.testing.assert_frame_equal(a[ad], b[ad], obj=ad)


def test_teslim_gunu_motora_gecer(dunya):
    sen = satis.senaryo("x", dunya, {"M077": 1, "M004": 3}, {"M022": 1})
    sevk = satis.simule(sen, dunya, SON, 0)["sevkiyat"].query("tip == 'replenishment'")
    sure = (sevk.varis_gun - sevk.gun).groupby(sevk.hedef).agg(["min", "max"])
    beklenen = np.array(sen.gun) + np.array(sen.gecikme)
    assert set(np.flatnonzero(dunya.magazalar.magaza_id.isin(["M077", "M004", "M022"]))) <= set(sure.index)
    assert (sure["min"] == beklenen[sure.index]).all() and (sure["max"] == beklenen[sure.index]).all()


def test_dort_gunluk_teslim(dunya):
    """Aktarmadan geçen mağaza 4 günde alır. Motor yolu bilir: mal 4 günde varır, lansmana yetişsin diye 3 günlükten bir gün
    önce çıkar; habersiz gecikme üstüne eklenir ve çıkışı değiştirmez."""
    i = dunya.magazalar.magaza_id.tolist().index("M004")
    def sevk(gun, gec=None):
        s = satis.simule(satis.senaryo("x", dunya, {"M004": gun}, gec), dunya, SON, 0)["sevkiyat"]
        return s[(s.kaynak < 0) & (s.hedef == i) & s.tip.isin(["ilk_dagitim", "replenishment"])]
    uc, dort, gec = sevk(3), sevk(4), sevk(4, {"M004": 1})
    assert [set(x.varis_gun - x.gun) for x in (uc, dort, gec)] == [{3}, {4}, {5}]
    # ilk dağıtım lansmandan 4 gün önce çıkar; malı depoya daha geç giren, girdiği gün
    lansman = dunya.optionlar["lansman_gun"].to_numpy()
    giris = pd.DataFrame(dunya.ilk_siparisler).groupby("option").gerceklesen_gun.last()
    for yol, x in ((3, uc), (4, dort), (4, gec)):
        x = x[x.tip == "ilk_dagitim"].drop_duplicates("hedef_hucre")
        o = dunya.hucre_option[x.hedef_hucre]
        cikis = lansman[o] - yol
        assert len(x) > 20 and (x.gun == cikis).mean() > 0.4
        np.testing.assert_array_equal(x.gun, np.maximum(cikis, giris[o]))


def test_gecikme_yoksa_asil_motor(dunya, bugun, monkeypatch):
    def olmaz():
        raise AssertionError("gecikme yokken motorun kopyası kuruldu")
    monkeypatch.setattr(gecikme, "gecikmeli_simule_et", olmaz)
    assert satis.kos(satis.senaryo("x", dunya, None, {"M001": 0}), dunya, SON, 0) == bugun
    with pytest.raises(AssertionError, match="kopyası"):
        satis.kos(satis.senaryo("x", dunya, None, {"M001": 1}), dunya, SON, 0)
    with pytest.raises(AssertionError, match="kopyası"):
        satis.kos(satis.senaryo("x", dunya, {"M001": 4}, None), dunya, SON, 0)


def test_yol_talep_tohumudur(dunya, monkeypatch):
    tohum = []
    monkeypatch.setattr(satis, "simule_et", lambda w, **k: tohum.append(k["talep_tohumu"]))
    for yol in (0, 1, 4):
        satis.simule(satis.senaryo("x", dunya, None, None), dunya, SON, yol)
    assert tohum == [None, 20261020, 20261023]


@pytest.mark.parametrize("son", ["2022-12-31", "2026-01-01"])
def test_pencere_disi_son_gun(dunya, son):
    with pytest.raises(ValueError):
        satis.simule(satis.senaryo("x", dunya, None, None), dunya, son, 0)


def test_dunya_degismez(dunya, bugun):
    km, magaza = dunya.depo_mesafe_km.copy(), copy.deepcopy(dunya.magazalar)
    satis.kos(satis.senaryo("x", dunya, {"M077": 1}, {"M022": 1}), dunya, SON, 1)
    np.testing.assert_array_equal(dunya.depo_mesafe_km, km)
    pd.testing.assert_frame_equal(dunya.magazalar, magaza)
    assert satis.kos(satis.senaryo("bugün", dunya, None, None), dunya, SON, 0) == bugun


def test_kayit_kosunun_ozetidir(dunya, bugun):
    """Kayıt JSON'dan aynen döner; toplamları motorun satırlarınındır, ısınma dönemi girmez."""
    assert json.loads(json.dumps(bugun, allow_nan=False)) == bugun
    ham = simule_et(dunya, gun_sayisi=gun_indisi(SON) + 1)
    bas = gun_indisi(CEYREK[0])
    g = pd.DataFrame(bugun["gunluk"])
    assert len(g) == 2 * 90 and g.tarih.min() == CEYREK[0] and g.tarih.max() == SON
    sat, kayip, sevk = (ham[ad][ham[ad].gun >= bas] for ad in ("satis", "gizli_kayip", "sevkiyat"))
    assert g.adet.sum() == sat.adet.sum() and g.kayip_adet.sum() == kayip.adet.sum()
    assert g.tutar.sum() == pytest.approx(sat.tutar.sum())
    assert g.sevk_adet.sum() == sevk.adet[(sevk.kaynak == -1) & (sevk.hedef >= 0)].sum() > 0
    online = g[g.kanal == "online"]
    assert online.tutar.sum() == pytest.approx(sat.tutar[dunya.hucre_online[sat.hucre]].sum()) and online.sevk_adet.sum() == 0
    m = pd.DataFrame(bugun["magaza"])
    assert m.magaza_id.tolist() == dunya.magazalar.magaza_id.tolist() and set(m.yil) == {2023} and set(m.gun) == {90}
    assert m.brut_kar.sum() == pytest.approx(satis.brut_kar(bugun, CEYREK))


# ---------------------------------------------------------------------------
# Brüt kâr, elle
# ---------------------------------------------------------------------------


def _satirlar(sutunlar, *satirlar):
    d = pd.DataFrame(satirlar, columns=["tarih", *sutunlar])
    return d.assign(gun=d.pop("tarih").map(gun_indisi))


def test_brut_kar_elle():
    """İki mağaza ve online; alış 40 ve 100. İade satırı hem tutarı hem alışı geri alır, ısınma satırı sayılmaz."""
    d = SimpleNamespace(magazalar=pd.DataFrame({"magaza_id": ["A", "B", "ONL"], "tip": ["AVM", "Cadde", "Online"]}),
                        urunler=pd.DataFrame({"alis_fiyati": [40.0, 100.0]}),
                        hucre_magaza=np.array([0, 0, 1, 2]), hucre_sku=np.array([0, 1, 0, 1]),
                        hucre_online=np.array([False, False, False, True]))
    ham = {
        "satis": _satirlar(["hucre", "adet", "tutar"],
                           ("2022-12-31", 0, 9, 900.0),                                   # ısınma
                           ("2023-01-01", 0, 3, 300.0), ("2023-01-01", 3, 1, 250.0),      # A 300 − 120; online 250 − 100
                           ("2023-01-02", 0, -1, -100.0), ("2023-01-02", 2, 2, 150.0),    # A iade −100 + 40; B 150 − 80
                           ("2024-01-01", 1, 1, 180.0)),                                  # A 180 − 100
        "gizli_kayip": _satirlar(["hucre", "adet"], ("2023-01-02", 1, 4), ("2023-01-02", 3, 2)),
        "sevkiyat": _satirlar(["kaynak", "hedef", "adet"], ("2023-01-02", -1, 0, 5), ("2023-01-02", 0, 1, 7),
                              ("2023-01-02", 1, -1, 8)),                                  # yalnız depodan mağazaya giden
    }
    k = satis.ozetle(ham, d, "2024-01-01")
    g = pd.DataFrame(k["gunluk"]).set_index(["tarih", "kanal"])
    assert len(g) == 2 * 366
    assert g.loc[("2023-01-02", "mağaza")].to_dict() == {"tutar": 50, "adet": 1, "maliyet": 40, "kayip_adet": 4, "sevk_adet": 5}
    assert g.loc[("2023-01-02", "online")].to_dict() == {"tutar": 0, "adet": 0, "maliyet": 0, "kayip_adet": 2, "sevk_adet": 0}

    assert satis.brut_kar(k, ("2023-01-01", "2023-12-31")) == 180 + 150 - 60 + 70
    assert satis.brut_kar(k, ("2023-01-01", "2023-01-02")) == 340 * 365 / 2
    assert satis.brut_kar(k, ("2023-01-01", "2024-01-01")) == pytest.approx(420 * 365 / 366)

    m = pd.DataFrame(k["magaza"]).set_index(["yil", "magaza_id"])
    assert m.brut_kar.loc[2023].to_dict() == {"A": 120, "B": 70, "ONL": 150}
    assert m.brut_kar.loc[2024].to_dict() == {"A": 80 * 365, "B": 0, "ONL": 0} and set(m.gun.loc[2024]) == {1}

    for disari in (("2022-12-31", "2023-01-02"), ("2023-01-01", "2024-01-02"), ("2023-01-02", "2023-01-01")):
        with pytest.raises(ValueError):
            satis.brut_kar(k, disari)


# ---------------------------------------------------------------------------
# TAM dünya
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def tam_dunya():
    return dunya_kur(Olcek.TAM)


@pytest.mark.veri
def test_yayimlanan_satisla_ayni(tam_dunya):
    """Yol 0 ve yayımlanan günlerle koşu yayımlanan `satis` tablosudur. Kirli satırlar ayıklanmaz: yayımlamanın kendi adımı
    (`uret.yayimla`, aynı tohum) onları koşuya da ekler, tablo satır satır karşılaştırılır. Dönem manşeti de kapsar; bu yüzden
    yalnız eşitlik ve farklı sütunun adı basılır."""
    dosya = CIKTI_DIZINI / "parquet" / "satis.parquet"
    if not dosya.exists():
        pytest.skip("yayımlanan v4 yok")
    bitis = tam_dunya.takvim.tarih.iloc[tam_dunya.gun_sayisi - 1]
    ham = satis.simule(satis.senaryo("A0", tam_dunya, None, None), tam_dunya, bitis, 0)
    kosu = yayimla(tam_dunya, ham)["satis"]
    del ham
    assert list(kosu.columns) == pq.read_schema(dosya).names
    # sütun sütun: iki tablo birden belleğe alınmaz
    farkli = [c for c in kosu.columns if not kosu[c].equals(pd.read_parquet(dosya, columns=[c])[c])]
    assert farkli == []


# Tasarımın ön ölçümü (spec §0): 2023, yol 0, yayımlanan günlere göre brüt kâr farkı, milyon TL.
ON_OLCUM = [("Ankara, hız", 1.6), ("Adana, hız", 2.7), ("hepsi 1 gün", 7.0), ("350–830 km habersiz geç", -2.9)]
YIL = ("2023-01-01", s.KAL[1])


@pytest.fixture(scope="module")
def tam_bugun(tam_dunya):
    return satis.kos(satis.senaryo("A0", tam_dunya, None, None), tam_dunya, s.KAL[1], 0)


@pytest.mark.veri
def test_sevk_teslimat_tablosudur(tam, tam_bugun):
    """A0 koşusunun depodan mağazaya sevki, maliyetin ölçüldüğü teslimatların adedidir (gün gün)."""
    g = pd.DataFrame(tam_bugun["gunluk"]).groupby("tarih").sevk_adet.sum()
    t = tam.tablolar["teslimat"]
    t = t[t.tarih >= pd.Timestamp(YIL[0])].groupby(t.tarih.dt.strftime("%Y-%m-%d")).adet.sum()
    pd.testing.assert_series_equal(g[g > 0], t, check_names=False, check_dtype=False)


@pytest.mark.veri
@pytest.mark.parametrize("ad, beklenen", ON_OLCUM, ids=[x[0] for x in ON_OLCUM])
def test_on_olcum_satis(tam, tam_dunya, tam_bugun, ad, beklenen):
    def gunler(*tesis):
        return olcu.gun_vektoru(olcu.Kol(ad, ("GEBZE", *tesis), tasima.lumoda), tam)

    magazalar = tam_dunya.magazalar.magaza_id
    km = tam.tablolar["mesafe"].query("kaynak == 'DEPO'").set_index("hedef").km
    uzak = km.index[km.index.isin(magazalar) & (km > 350) & (km <= 830)]
    assert len(uzak) == 33
    gun, gec = {"Ankara, hız": (gunler("ANKARA"), None), "Adana, hız": (gunler("ADANA"), None),
                "hepsi 1 gün": (dict.fromkeys(magazalar, 1), None),
                "350–830 km habersiz geç": (None, dict.fromkeys(uzak, 1))}[ad]
    k = satis.kos(satis.senaryo(ad, tam_dunya, gun, gec), tam_dunya, s.KAL[1], 0)
    fark = (satis.brut_kar(k, YIL) - satis.brut_kar(tam_bugun, YIL)) / 1e6
    print(f"\n{ad}: {fark:+.3f} M TL")
    assert fark == pytest.approx(beklenen, abs=0.1)

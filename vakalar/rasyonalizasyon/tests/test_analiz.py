"""analiz.py: KEŞİF, KÂHİNLER ve GEÇİŞ'in saf hesapları oyuncak tablolarla; ölçüm koşmaz (eksik koşu `Eksik`)."""

import json

import numpy as np
import pandas as pd
import pytest

import analiz
from rasyonalizasyon import oyun


def test_kahin_mekanizmasi():
    """D > q, D < q, ΣD, Σq; kâhinin kestikleri yalnız D < q option'larda (R14)."""
    D = pd.Series([100, 50, 30, 0], index=["a", "b", "c", "d"])
    q = pd.Series([40, 50, 40, 10], index=["a", "b", "c", "d"])
    d = pd.DataFrame({"option_id": ["a", "b", "c", "d"], "net": [5.0, 1.0, -2.0, 3.0], "kes": [False, False, True, False]})
    k = analiz.kahin_mekanizmasi(D, q, d)
    assert (k["n"], k["d_buyuk_q"], k["d_kucuk_q"], k["toplam_d"], k["toplam_q"]) == (4, 1, 2, 180, 140)
    kt = k["kahin_talep"]
    assert kt["kes"] == 1 and kt["net_negatif"] == 1 and kt["net_min"] == -2.0 and kt["net_min_option"] == "c"
    assert kt["kesilen_d_kucuk_q"] is True and kt["net_min_d_kucuk_q"] == -2.0
    d.loc[0, "kes"] = True                       # D > q option'ı kesmek R14'le çelişir: bayrak düşer
    assert analiz.kahin_mekanizmasi(D, q, d)["kahin_talep"]["kesilen_d_kucuk_q"] is False
    assert "kahin_talep" not in analiz.kahin_mekanizmasi(D, q, None)
    with pytest.raises(ValueError, match="option"):
        analiz.kahin_mekanizmasi(D, q, d.iloc[:3])


def test_kesif_sezonu():
    adaylar = pd.DataFrame({"option_id": ["a", "b", "c"], "plan_adet": [630, 1000, 2000]})
    gecmis = pd.DataFrame({
        "option_id": list("wxyz"), "sezon_kodu": ["SS23", "SS23", "AW23", "AW22"],
        "plan_adet": pd.array([100, 200, 300, pd.NA], dtype="Int64"), "satis_adet_t": [150, 100, 10, 5],
        "kapandi": [True, True, False, True]})
    k = analiz.kesif_sezonu(adaylar, gecmis, "2024-01-15", "2024-08-19")
    assert (k["aday"], k["plan_toplam"], k["plan_min"], k["plan_max"]) == (3, 3630, 630, 2000)
    assert k["karar_lansman_gun"] == 217 and k["karar_ani"] == "2024-01-15"
    assert (k["gecmis_option"], k["gecmis_kapanmis"], k["gecmis_acik"], k["gecmis_planli_kapanmis"]) == (4, 3, 1, 2)
    assert k["gecmis_sezonlar"] == {"AW22": {"option": 1, "kapanmis": 1}, "AW23": {"option": 1, "kapanmis": 0},
                                    "SS23": {"option": 2, "kapanmis": 2}}
    assert k["oran_talep"] == pytest.approx((1.5 + 0.5) / 2) and k["oran_satis"] == pytest.approx((1.0 + 0.5) / 2)


def test_kapasite_teshisi():
    """MOQ'nun bağladığı (10'a yukarı tahmin < MOQ), kapasitenin kırptığı, ≥ %99 dolu tedarikçideki option."""
    opt = pd.DataFrame({"option_id": list("abcde"), "sezon_kodu": ["AW24"] * 4 + ["SS25"],
                        "line": ["Collection", "Collection", "Outlet", "Collection", "Collection"]})
    ted = np.array([0, 0, 0, 1, 1])
    gizli = pd.DataFrame({"kapasite_sezon_adet": [1000, 5000]})
    t = pd.DataFrame({"talep_tahmini": [250.0, 300.0, 445.0, 900.0, 4000.0], "ilk_alim": [300, 300, 400, 900, 4000],
                      "kapasite_kirpildi": [False, False, True, False, False]})
    moq = np.array([300, 300, 300, 600, 600])
    k = analiz.kapasite_teshisi(t, opt, ted, gizli, [300, 300, 400, 900, 4000], "AW24", moq)
    # a: 250 → MOQ 300 bağlar; tedarikçi 0'ın AW24 kullanımı 1000/1000 (Outlet line dahil) → dolu, Collection'ı a, b
    assert k == {"ilk_alim_ayni": True, "moq_option": 1, "kapasite_kirpilan": 0, "tedarikci": 2, "dolu_tedarikci": 1,
                 "dolu_option": 2, "en_dolu": 1.0}
    assert analiz.kapasite_teshisi(t, opt, ted, gizli, [0] * 5, "AW24", moq)["ilk_alim_ayni"] is False


def test_agirlikli_pay():
    hata = [{"alt_kategori": "A", "kestirim": 0.1, "gercek": 0.3}, {"alt_kategori": "B", "kestirim": 0.2, "gercek": 0.2}]
    a = analiz.agirlikli_pay(hata, pd.Series({"A": 3.0, "B": 1.0, "C": 9.0}))
    assert a["gercek"] == pytest.approx(0.275) and a["kestirim"] == pytest.approx(0.125)
    with pytest.raises(ValueError, match="ağırlık"):
        analiz.agirlikli_pay(hata, pd.Series({"C": 1.0}))


class _Kosu:
    def __init__(self, urun, gercek):
        self._u, self.gercek = urun, gercek

    def tablo(self, ad, sutunlar=None, urunler=None):
        assert ad == "urun"
        return self._u[sutunlar]


def test_kayip_agirligi_karar_anindan_onceki_pencere():
    urun = pd.DataFrame({"urun_id": ["1", "2", "3"], "alt_kategori": ["A", "A", "B"]})
    g = pd.DataFrame({"tarih": pd.to_datetime(["2023-01-14", "2023-01-15", "2024-01-14", "2024-01-15"]),
                      "urun_id": ["1", "2", "3", "1"], "karsilanmayan": [100, 5, 7, 1000]})
    w = analiz.kayip_agirligi(_Kosu(urun, g), "2024-01-15")
    assert w.to_dict() == {"A": 5.0, "B": 7.0}            # t − 365 dahil, t hariç


def test_olc_kosmaz(tmp_path):
    """Analiz simülasyon başlatmaz: oyun.json yoksa ya da Lumoda koşusu önbellekte yoksa `Eksik`."""
    ortam = oyun.Ortam(olcek="kucuk", onbellek=tmp_path / "kosular", cikti=tmp_path / "cikti")
    with pytest.raises(analiz.Eksik, match="oyun.json"):
        analiz.olc(ortam, kesif=False, gecis_olc=False)
    ortam.cikti.mkdir(parents=True)
    ortam.oyun_yolu.write_text(json.dumps({"olcek": "kucuk", "kosular": {"lumoda": {"anahtar": "f" * 64}}}),
                               encoding="utf-8")
    with pytest.raises(analiz.Eksik, match="önbellekte yok: lumoda_ffff"):
        analiz.olc(ortam, kesif=False, gecis_olc=False)
    assert not (tmp_path / "kosular").exists()


def test_kod_ozeti_kararli():
    assert analiz.kod_ozeti() == analiz.kod_ozeti() and len(analiz.kod_ozeti()) == 64

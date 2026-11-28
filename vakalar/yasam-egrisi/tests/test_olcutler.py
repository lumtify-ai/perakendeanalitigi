"""Ölçütler (`olcutler.py`): doğruluk, hata ayrıştırması ve parasal bedel.

Oyuncak tablolar **kapalı biçimli**dir: hücre içi zaman profili hücreden bağımsız olduğunda gerçek eğri
`F(h) ÷ F(0)`dır (hücre ölçeği bağdan düşer), bu yüzden beklenen sayılar `olcutler`i çağırmadan elle
(duz numpy) yazılır. Her beklenen değerin **ayırt edici olduğu** (yanlış tanımın başka sayı verdiği)
ayrıca denetlenir: oyuncak yanlış tanımı da geçiriyorsa test bir şey kanıtlamaz.

Gerçek veri (`veri`+`yavas`): yol 0, AW24. Yollar 1–4 simülasyon koşuları gerektirir (Görev 8).
"""

import math
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from yasam_egrisi import hakem, olcutler
from yasam_egrisi.olcutler import Evre

H = 10                                      # oyuncak hafta sayısı (0..9)
EVRE = Evre(pencere=(0, 2), evre1=(2, 4), evre2=(4, 7))
SUTUN = ["sezon_tipi", "duzey", "grup", "dalga", "hafta", "carpan", "kaynak"]


def _bir(h):
    return 1.0


# (alt, üst, dalga, hücre ölçekleri, {bileşen: hafta işlevi}, takvim işlevi)
def _a1():
    return ("A", "U", 1, [1.0, 2.0, 5.0], {"yasam": lambda h: 0.8 ** h}, lambda h: 1.6 if h == 3 else 1.0)


def _b1():
    return ("B", "U", 1, [3.0, 0.5], {"yasam": lambda h: 0.9 ** h, "mevsim": lambda h: 1.0 + 0.05 * h},
            lambda h: 1.6 if h == 3 else 1.0)


def _tablo(gruplar, hafta=H, hucreye_ozel=None) -> hakem.Egilim:
    """Oyuncak `Egilim`. `hucreye_ozel(hucre_no, hafta) -> {bileşen: çarpan}` hücreye özgü ek çarpanlar
    (yaşam, magaza_gun, ... ile çarpılır); verilmezse zaman profili hücreden bağımsızdır."""
    satir = []
    no = 0
    for alt, ust, dalga, olcekler, islevler, takvim in gruplar:
        for olcek in olcekler:
            for h in range(hafta):
                b = {ad: 1.0 for ad in hakem.BILESENLER}
                b["statik"] = olcek
                for ad, f in islevler.items():
                    b[ad] = f(h)
                if hucreye_ozel is not None:
                    for ad, c in hucreye_ozel(no, h).items():
                        b[ad] *= c
                b["takvim_gunu"] = takvim(h)
                egilim = 7 * math.prod(b[ad] for ad in hakem.EGILIM_BILESENLERI)
                satir.append({"hucre": no, "alt_kategori": alt, "ust_kategori": ust, "dalga": dalga,
                              "hafta": h, "gun": 7, "lam0_egilim": egilim, "lam0": egilim * b["takvim_gunu"], **b})
            no += 1
    return hakem.Egilim(pd.DataFrame(satir), {"sezon": "AW24"})


def _egri(seriler: dict, duzey: str = "alt_kategori") -> pd.DataFrame:
    """`Ogrenilen.yasam` şemasında eğri: `{(grup, dalga): dizi}` (hafta 0..len−1)."""
    satir = [("AW", duzey, g, dl, h, float(v), duzey) for (g, dl), d in seriler.items() for h, v in enumerate(d)]
    return pd.DataFrame(satir, columns=SUTUN)


def _f(g):
    """Grubun yaşam×mevsim profili (hafta işlevlerinin çarpımı), 0..H-1."""
    islevler = g[4]
    return np.array([math.prod(f(h) for f in islevler.values()) for h in range(H)])


def _gercek(g):
    f = _f(g)
    return f / f[0]


def _agirlik(g):
    """Kapalı biçimli grup-hafta λ0: Σ ölçek × 7 × F(h) × takvim(h) (`lam0` tablo sütunu değil)."""
    return sum(g[3]) * 7 * _f(g) * np.array([g[5](h) for h in range(H)])


def _oran(carpan, evre):
    pen = np.mean(carpan[evre.pencere[0]:evre.pencere[1]])
    return tuple(np.mean(carpan[a:b]) / pen for a, b in (evre.evre1, evre.evre2))


# ---------------------------------------------------------------------------
# Doğruluk: WAPE
# ---------------------------------------------------------------------------


def test_wape_agirlikli():
    """A'nın eğrisi ilk 5 haftada (0–4) %30 yüksek, B'ninki doğru. WAPE λ0 ağırlıklıdır (büyük ve erken
    hafta ağır basar) ve ağırlık **karakter dahil `lam0`**'dır, `lam0_egilim` değil."""
    a, b = _a1(), _b1()
    e = _tablo([a, b])
    tahmin_a = _gercek(a) * np.where(np.arange(H) < 5, 1.3, 1.0)
    egri = _egri({("A", 1): tahmin_a, ("B", 1): _gercek(b)})
    s = olcutler.dogruluk(egri, e, evreler={1: EVRE})

    w_a, w_b = _agirlik(a), _agirlik(b)
    beklenen = (0.3 * w_a[:5].sum()) / (w_a.sum() + w_b.sum())
    assert s["wape"] == pytest.approx(beklenen, rel=1e-12)

    # ayırt edicilik: ağırlıksız ortalama, `lam0_egilim` ağırlığı ve yalnız-A ayrı sayı verir
    agirliksiz = 0.3 * 5 / (2 * H)
    w_a_egilim = w_a / np.array([a[5](h) for h in range(H)])
    w_b_egilim = w_b / np.array([b[5](h) for h in range(H)])
    egilim_agirlikli = (0.3 * w_a_egilim[:5].sum()) / (w_a_egilim.sum() + w_b_egilim.sum())
    assert abs(beklenen - agirliksiz) > 0.02
    assert abs(beklenen - egilim_agirlikli) > 5e-4
    # kırılım: A kendi ağırlığıyla, B tam doğru
    assert s["alt"]["A"]["wape"] == pytest.approx(0.3 * w_a[:5].sum() / w_a.sum(), rel=1e-12)
    assert s["alt"]["B"]["wape"] == pytest.approx(0.0, abs=1e-12)
    assert s["alt"]["A"]["agirlik"] + s["alt"]["B"]["agirlik"] == pytest.approx(1.0)


def test_dogru_egri_hatasiz():
    """Eğri gerçeğin kendisiyse bütün hata ölçüleri sıfır, yanlılık 1: ölçüt hatasızı hatalı saymaz."""
    a, b = _a1(), _b1()
    e = _tablo([a, b])
    s = olcutler.dogruluk(hakem.gercek_egri(e, "AW"), e, evreler={1: EVRE})
    assert s["wape"] == pytest.approx(0.0, abs=1e-12)
    assert s["egilim_yanliligi"]["evre1"] == pytest.approx(1.0, abs=1e-12)
    assert s["egilim_yanliligi"]["evre2"] == pytest.approx(1.0, abs=1e-12)
    assert all(v["ort_mutlak"] == pytest.approx(0.0, abs=1e-12) for v in s["haftalik"].values())


def test_dalga_agirlikli_toplanir():
    """Aynı alt kategorinin iki dalgası (gerçek eğri dalgaya göre aynı, tahmin farklı) λ0 ağırlıklı
    toplanır: dalga 2 yarı ağırlıkta ve %50 hatalı, dalga 1 doğru → WAPE ağırlık payı × 0,5."""
    d1 = ("A", "U", 1, [4.0], {"yasam": lambda h: 0.8 ** h}, _bir)
    d2 = ("A", "U", 2, [2.0], {"yasam": lambda h: 0.8 ** h}, _bir)
    e = _tablo([d1, d2])
    g = _gercek(d1)
    egri = _egri({("A", 1): g, ("A", 2): g * 1.5})
    s = olcutler.dogruluk(egri, e, evreler={1: EVRE, 2: EVRE})
    pay = _agirlik(d2).sum() / (_agirlik(d1).sum() + _agirlik(d2).sum())
    assert pay == pytest.approx(1 / 3)
    assert s["wape"] == pytest.approx(0.5 * pay, rel=1e-12)
    assert list(s["alt"]) == ["A"]            # dalga ayrı alt kategori satırı olmaz (F3)
    assert s["alt"]["A"]["wape"] == pytest.approx(0.5 * pay, rel=1e-12)      # alt kırılımı da iki dalgayı toplar
    assert s["alt"]["A"]["agirlik"] == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Doğruluk: evre ÷ pencere
# ---------------------------------------------------------------------------


def test_evre_orani_tanimi():
    """Evre ÷ pencere = evredeki haftaların eğri ortalaması ÷ penceredeki haftaların ortalaması
    (yarı açık aralık); alt kategoriler pencere λ0'ıyla toplanır; yanlılık = tahmin ÷ gerçek."""
    a, b = _a1(), _b1()
    e = _tablo([a, b])
    ta, tb = _gercek(a), _gercek(b)
    ca = ta * np.array([1, 1, 1.5, 1.5, 2.0, 2.0, 2.0, 1, 1, 1])      # evre 1 ve 2 şişkin
    egri = _egri({("A", 1): ca, ("B", 1): tb})
    s = olcutler.dogruluk(egri, e, evreler={1: EVRE})

    wp = {n: _agirlik(g)[:2].sum() for n, g in (("A", a), ("B", b))}
    for ad, k in (("evre1_pencere", 0), ("evre2_pencere", 1)):
        gercek_a, gercek_b = _oran(ta, EVRE)[k], _oran(tb, EVRE)[k]
        tahmin_a = _oran(ca, EVRE)[k]
        havuz = lambda x, y: (wp["A"] * x + wp["B"] * y) / (wp["A"] + wp["B"])      # noqa: E731
        assert s[ad]["gercek"] == pytest.approx(havuz(gercek_a, gercek_b), rel=1e-12)
        assert s[ad]["tahmin"] == pytest.approx(havuz(tahmin_a, gercek_b), rel=1e-12)
        assert s["alt"]["A"][ad]["gercek"] == pytest.approx(gercek_a, rel=1e-12)
        assert s["alt"]["A"][ad]["tahmin"] == pytest.approx(tahmin_a, rel=1e-12)
    yan = s["egilim_yanliligi"]
    assert yan["evre1"] == pytest.approx(s["evre1_pencere"]["tahmin"] / s["evre1_pencere"]["gercek"], rel=1e-12)
    assert yan["evre2"] == pytest.approx(s["evre2_pencere"]["tahmin"] / s["evre2_pencere"]["gercek"], rel=1e-12)
    assert s["alt"]["A"]["egilim_yanliligi"]["evre1"] == pytest.approx(
        _oran(ca, EVRE)[0] / _oran(ta, EVRE)[0], rel=1e-12)
    # ayırt edicilik: tanım evre toplamını pencere toplamına bölmek (ya da 0. haftaya bölmek) olsaydı farklı çıkardı
    assert _oran(ta, EVRE)[1] != pytest.approx(np.sum(ta[4:7]) / np.sum(ta[0:2]), rel=1e-3)
    assert _oran(ta, EVRE)[0] != pytest.approx(np.mean(ta[2:4]) / ta[0], rel=1e-3)
    assert yan["evre1"] > 1.1 and yan["evre2"] > 1.1


def test_evre_sinirlari_yari_acik():
    """`bas` dahil, `son` hariç: 3. hafta (evre 1'in son haftası) bozulunca yalnız evre 1, 4. hafta
    (evre 2'nin ilk haftası) bozulunca yalnız evre 2 oynar; pencere dışı hafta hiçbirini oynatmaz."""
    a = _a1()
    e = _tablo([a])
    t = _gercek(a)

    def yan(hafta):
        c = t.copy()
        c[hafta] *= 2.0
        return olcutler.dogruluk(_egri({("A", 1): c}), e, evreler={1: EVRE})["egilim_yanliligi"]

    temel = olcutler.dogruluk(_egri({("A", 1): t}), e, evreler={1: EVRE})["egilim_yanliligi"]
    assert yan(3)["evre1"] > temel["evre1"] * 1.1 and yan(3)["evre2"] == pytest.approx(1.0, abs=1e-12)
    assert yan(4)["evre2"] > temel["evre2"] * 1.1 and yan(4)["evre1"] == pytest.approx(1.0, abs=1e-12)
    assert yan(7)["evre1"] == pytest.approx(1.0, abs=1e-12) and yan(7)["evre2"] == pytest.approx(1.0, abs=1e-12)


def test_kisa_egri_son_degerle_uzar_ve_yedek_zinciri():
    """Tüketicinin okuma kuralı (`yasam_orani`, `yasam_egrisi`): eğri son haftasının ötesinde son
    değerde kalır; alt kategori eğrisi yoksa üst kategori, o da yoksa `line`, hiçbiri yoksa duz 1."""
    a = _a1()
    e = _tablo([a])
    t = _gercek(a)
    kisa = t[:5]                                                     # 0..4; 5..9 son değer
    s = olcutler.dogruluk(_egri({("A", 1): kisa}), e, evreler={1: EVRE})
    uzatilmis = np.concatenate([kisa, np.full(H - 5, kisa[-1])])
    assert s["evre2_pencere"]["tahmin"] == pytest.approx(_oran(uzatilmis, EVRE)[1], rel=1e-12)
    assert s["evre2_pencere"]["tahmin"] != pytest.approx(_oran(t, EVRE)[1], rel=1e-2)

    egim = 1.1 ** np.arange(H)                                       # hafta ilerledikçe şişen tahmin
    ust = _egri({("U", 1): t * egim}, duzey="ust_kategori")         # alt yok → üst
    s = olcutler.dogruluk(ust, e, evreler={1: EVRE})
    assert s["egilim_yanliligi"]["evre1"] == pytest.approx(np.mean(egim[2:4]) / np.mean(egim[0:2]), rel=1e-12)
    w = _agirlik(a)
    assert s["wape"] == pytest.approx((w * (egim - 1)).sum() / w.sum(), rel=1e-12)
    assert s["egilim_yanliligi"]["evre1"] > 1.1                      # duz 1 yedeği 1,0 verirdi

    s = olcutler.dogruluk(_egri({("X", 1): t}), e, evreler={1: EVRE})   # hiçbir duzeyde yok → duz 1
    assert s["evre1_pencere"]["tahmin"] == pytest.approx(1.0, abs=1e-12)
    assert s["evre1_pencere"]["gercek"] < 0.9


def test_hazir_gercek_egri_ayni_sonucu_verir():
    """`gercek=` yalnız hesabı paylaşmak içindir: aynı `e` için hazır eğri sonucu değiştirmez; başka bir
    eğri verilirse sonuç değişir (parametre gerçekten kullanılıyor)."""
    a = _a1()
    e = _tablo([a])
    egri = _egri({("A", 1): _gercek(a) * 1.2 ** np.arange(H)})
    temel = olcutler.dogruluk(egri, e, evreler={1: EVRE})
    assert olcutler.dogruluk(egri, e, evreler={1: EVRE}, gercek=hakem.gercek_egri(e, "AW")) == temel
    baska = _egri({("A", 1): np.ones(H)}, duzey="alt_kategori").assign(sezon_tipi="AW")
    assert olcutler.dogruluk(egri, e, evreler={1: EVRE}, gercek=baska)["wape"] != pytest.approx(temel["wape"], abs=0.01)


def test_evre_haritasi_olmayan_sezon_evresiz_kullanilamaz():
    """Yerleşik `EVRELER`de olmayan bir sezon için `evreler` verilmeden ölçüm sessizce varsayım yapmaz."""
    a = _a1()
    e = _tablo([a])
    e = replace(e, bilgi={"sezon": "AW19"})
    with pytest.raises(ValueError, match="AW19"):
        olcutler.dogruluk(_egri({("A", 1): _gercek(a)}), e)


def test_evre_tanimsiz_dalga_reddedilir():
    e = _tablo([_a1()])
    with pytest.raises(ValueError, match="evre"):
        olcutler.dogruluk(_egri({("A", 1): _gercek(_a1())}), e, evreler={2: EVRE})


# ---------------------------------------------------------------------------
# Doğruluk: ağırlıksız haftalık döküm ve kuyruk
# ---------------------------------------------------------------------------


def test_haftalik_dokum_agirliksiz_kuyrugu_gosterir():
    """Geç hafta ağırlığı küçük olduğundan λ0 ağırlıklı WAPE onu sönümler; haftalık döküm ve kuyruk
    ağırlıksızdır, hatayı saklamaz. Üç grup, yalnız A'nın son haftası (9) %60 yüksek: grup başına c÷t
    (1,6; 1,0; 1,0) → medyan 1,0 ≠ ortalama 1,2 (medyanın ortalamaya dönüşmesini yakalar)."""
    a, b = _a1(), _b1()
    c = ("C", "U", 1, [2.0], {"yasam": lambda h: 0.85 ** h}, _bir)
    e = _tablo([a, b, c])
    ca = _gercek(a)
    ca[9] *= 1.6
    egri = _egri({("A", 1): ca, ("B", 1): _gercek(b), ("C", 1): _gercek(c)})
    s = olcutler.dogruluk(egri, e, evreler={1: EVRE}, kuyruk_hafta=8)

    w_a, w_b, w_c = _agirlik(a), _agirlik(b), _agirlik(c)
    toplam = w_a.sum() + w_b.sum() + w_c.sum()
    assert s["wape"] == pytest.approx(0.6 * w_a[9] / toplam, rel=1e-12)       # … kuyruk burada ~%1
    h = s["haftalik"]
    assert sorted(h) == list(range(H))
    assert h[9]["n"] == 3 and h[9]["ort_mutlak"] == pytest.approx(0.2, rel=1e-12)      # (0,6 + 0 + 0) ÷ 3 grup
    assert h[9]["medyan"] == pytest.approx(1.0, rel=1e-12)                              # medyan(1,6; 1,0; 1,0)
    assert h[9]["agirlikli_mutlak"] == pytest.approx(0.6 * w_a[9] / (w_a[9] + w_b[9] + w_c[9]), rel=1e-12)
    assert h[9]["agirlik_payi"] == pytest.approx((w_a[9] + w_b[9] + w_c[9]) / toplam, rel=1e-12)
    assert h[4]["ort_mutlak"] == pytest.approx(0.0, abs=1e-12)
    k = s["kuyruk"]
    assert k["baslangic"] == 8 and k["n"] == 6                # 3 grup × (hafta 8, 9)
    assert k["ort_mutlak"] == pytest.approx(0.6 / 6, rel=1e-12)
    assert k["medyan"] == pytest.approx(1.0, rel=1e-12)
    assert k["ort_mutlak"] > 5 * s["wape"]                    # kuyruk, birleşik ölçünün 5 katından çok
    assert k["agirlik_payi"] == pytest.approx((w_a[8:].sum() + w_b[8:].sum() + w_c[8:].sum()) / toplam, rel=1e-12)


def test_kuyruk_onceden_belirlenmis_haftada_baslar():
    assert olcutler.KUYRUK_HAFTASI == 20          # spec R6: E2b'nin E1'in üstüne çıktığı ilk hafta


# ---------------------------------------------------------------------------
# Ayrıştırma
# ---------------------------------------------------------------------------

AYRIK = {"yasam": lambda h: 0.85 ** h, "suruklenme": lambda h: 1.0 - 0.01 * h,
         "mevsim": lambda h: 1.0 + 0.03 * (h % 4), "magaza_gun": lambda h: 1.0 + 0.02 * h,
         "kanibalizasyon": lambda h: 1.0 - 0.015 * h}
LADDER = ("statik", "yasam", "suruklenme", "mevsim", "magaza_gun", "kanibalizasyon")


def _ladder_beklenen(fonks: dict, evre: Evre):
    """Hücreden bağımsız bileşenlerde basamaklı oran: R_k = evre÷pencere (ilk k bileşenin çarpımı),
    r_k = R_k ÷ R_(k-1). Düz numpy, `olcutler`siz."""
    carpim = np.ones(H)
    onceki = (1.0, 1.0)
    cikti = {}
    for ad in LADDER:
        if ad in fonks:
            carpim = carpim * np.array([fonks[ad](h) for h in range(H)])
        yeni = _oran(carpim, evre)
        cikti[ad] = (yeni[0] / onceki[0], yeni[1] / onceki[1])
        onceki = yeni
    return cikti, onceki


def test_ayristirma_bilesenleri_kapali_bicimli():
    """Hücreden bağımsız bileşenlerde her bileşenin evre ÷ pencere oranı elle yazılan basamaklı orana
    eşit ve çarpımları gerçek orana eşit (tanı notunun 'yaşam 0,632 × mevsim 1,018 ×…' kalıbı)."""
    g = ("A", "U", 1, [1.0, 2.0, 5.0], AYRIK, _bir)
    e = _tablo([g])
    beklenen, (r1, r2) = _ladder_beklenen(AYRIK, EVRE)
    egri = _egri({("A", 1): _gercek_ayrik()})
    s = olcutler.ayristir(egri, e, evreler={1: EVRE})
    for k, evre in enumerate(("evre1", "evre2")):
        b = s[evre]["bilesenler"]
        assert set(b) == set(LADDER)
        for ad in LADDER:
            assert b[ad] == pytest.approx(beklenen[ad][k], rel=1e-12), (evre, ad)
        assert math.prod(b.values()) == pytest.approx((r1, r2)[k], rel=1e-12)
        assert s[evre]["gercek"] == pytest.approx((r1, r2)[k], rel=1e-12)
    # ayırt edicilik: bileşenler birbirinden ve 1'den farklı; sıra değişse oran değişirdi
    assert all(abs(s["evre1"]["bilesenler"][ad] - 1) > 1e-3 for ad in AYRIK)
    assert s["evre1"]["bilesenler"]["statik"] == pytest.approx(1.0, abs=1e-12)


def _gercek_ayrik():
    f = np.array([math.prod(fn(h) for fn in AYRIK.values()) for h in range(H)])
    return f / f[0]


def _heterojen(hucre, h):
    """Hücreye özgü zaman profilleri: hızlı/yavaş sönen, tadilatlı mağaza-gün, farklı mevsim."""
    hiz = (0.97, 1.0, 1.04)[hucre % 3]
    return {"yasam": hiz ** h, "magaza_gun": 1.0 if hucre % 2 else 1.0 - 0.05 * (h >= 5),
            "mevsim": 1.0 + 0.02 * (hucre % 3) * h}


def test_ayristirma_carpimsal_tam():
    """Hücreye özgü profillerde (bileşim kayması) bile bileşen oranlarının çarpımı **gerçek eğri**nin
    evre ÷ pencere oranına eşittir ve log payları 1'e toplanır: artık terim yok. Gerçek
    oran `dogruluk`un `lam0_egilim` zincirinden gelir (ayrıştırma basamak zincirlerinden): iki yol."""
    g1 = ("A", "U", 1, [1.0, 2.0, 5.0, 1.5, 0.7, 3.0], {"yasam": lambda h: 0.85 ** h,
                                                          "suruklenme": lambda h: 1 - 0.01 * h}, _bir)
    g2 = ("B", "U", 1, [3.0, 0.5, 1.0, 2.0, 2.5, 0.2], {"yasam": lambda h: 0.9 ** h,
                                                          "kanibalizasyon": lambda h: 1 - 0.02 * h}, _bir)
    e = _tablo([g1, g2], hucreye_ozel=_heterojen)
    t = hakem.gercek_egri(e, "AW")
    egri = t.assign(carpan=t["carpan"] * np.where(t["hafta"] >= 2, 1.2, 1.0))      # tahmin: evre/pencerede %20
    d = olcutler.dogruluk(egri, e, evreler={1: EVRE})
    s = olcutler.ayristir(egri, e, evreler={1: EVRE})
    for evre, anahtar in (("evre1", "evre1_pencere"), ("evre2", "evre2_pencere")):
        r = s[evre]
        assert r["gercek"] == pytest.approx(d[anahtar]["gercek"], rel=1e-12)
        assert r["tahmin"] == pytest.approx(d[anahtar]["tahmin"], rel=1e-12)
        assert math.prod(r["bilesenler"].values()) == pytest.approx(d[anahtar]["gercek"], rel=1e-12)
        assert r["yanlilik"] == pytest.approx(d["egilim_yanliligi"][evre], rel=1e-12)
        assert sum(r["log_pay"].values()) == pytest.approx(1.0, rel=1e-12)
        assert set(r["log_pay"]) == set(LADDER) and "hata" not in r
        for alt in ("A", "B"):
            ra = s["alt"][alt][evre]
            assert math.prod(ra["bilesenler"].values()) == pytest.approx(d["alt"][alt][anahtar]["gercek"],
                                                                         rel=1e-12)
            assert sum(ra["log_pay"].values()) == pytest.approx(1.0, rel=1e-12)
    # ayırt edicilik: bu oyuncakta bileşim kayması gerçek (hücrelerin ortalama oranı ≠ havuz oranı)
    # ve bileşenlerden biri düşürülse çarpım tutmazdı
    b = s["evre2"]["bilesenler"]
    assert math.prod(v for k, v in b.items() if k != "magaza_gun") != pytest.approx(s["evre2"]["gercek"], rel=1e-3)
    assert abs(b["magaza_gun"] - 1) > 1e-3 and abs(b["mevsim"] - 1) > 1e-3


def test_bilesenler_gercegin_bilesimidir_kola_bagli_degildir():
    """İkincil çıktı **gerçeğin eğiliminin neden oluştuğunu** söyler, bir kolun hatasının nerede olduğunu değil
    (kollar tek eğri üretir; bileşenleri yoktur). Sınanan üç şey: log payları `log r_k ÷ log gerçek` (elle,
    kapalı biçimli); yaşam dışı çarpım `yasam_disi`; ve bileşenlerin, log payların **kolun eğrisinden bağımsız**
    olması (iki çok farklı eğri aynı bileşimi verir; yalnız `tahmin`/`yanlilik` oynar)."""
    g = ("A", "U", 1, [1.0, 2.0, 5.0], AYRIK, _bir)
    e = _tablo([g])
    beklenen, (r1, r2) = _ladder_beklenen(AYRIK, EVRE)
    iyi = olcutler.ayristir(_egri({("A", 1): _gercek_ayrik()}), e, evreler={1: EVRE})
    kotu = olcutler.ayristir(_egri({("A", 1): np.linspace(1, 3, H)}), e, evreler={1: EVRE})
    for k, (ev, gercek) in enumerate((("evre1", r1), ("evre2", r2))):
        for ad in LADDER:
            assert iyi[ev]["log_pay"][ad] == pytest.approx(math.log(beklenen[ad][k]) / math.log(gercek), rel=1e-12)
        assert iyi[ev]["yasam_disi"] == pytest.approx(gercek / beklenen["yasam"][k] / beklenen["statik"][k], rel=1e-12)
        assert kotu[ev]["bilesenler"] == iyi[ev]["bilesenler"] and kotu[ev]["log_pay"] == iyi[ev]["log_pay"]
        assert kotu[ev]["yanlilik"] != pytest.approx(iyi[ev]["yanlilik"], abs=0.1)     # kola bağlı olan yalnız bu
    assert abs(iyi["evre1"]["log_pay"]["yasam"] - 1) > 0.05           # öteki bileşenler payı 1'den ayırıyor (pay 1'i aşabilir)


def test_simetrik_wape_kisir_tahmin_ve_fazla_tahmini_esit_sayar():
    """WAPE `|c÷t − 1|` asimetriktir (fazla tahmin sınırsız, eksik tahmin ≤ 1); `simetrik_wape` λ0 ağırlıklı
    `|log(c÷t)|`dir. k kat fazla ve k kat eksik tahmin simetrikte eşit, WAPE'de eşit değil."""
    a = _a1()
    e = _tablo([a])
    t = _gercek(a)
    yuksek = olcutler.dogruluk(_egri({("A", 1): t * 3.0}), e, evreler={1: EVRE})
    dusuk = olcutler.dogruluk(_egri({("A", 1): t / 3.0}), e, evreler={1: EVRE})
    assert yuksek["wape"] == pytest.approx(2.0, rel=1e-12) and dusuk["wape"] == pytest.approx(2 / 3, rel=1e-12)
    assert yuksek["simetrik_wape"] == pytest.approx(math.log(3), rel=1e-12)
    assert dusuk["simetrik_wape"] == pytest.approx(math.log(3), rel=1e-12)
    a, b = _a1(), _b1()
    e = _tablo([a, b])
    c = _gercek(a) * np.where(np.arange(H) < 5, 1.3, 1.0)
    s = olcutler.dogruluk(_egri({("A", 1): c, ("B", 1): _gercek(b)}), e, evreler={1: EVRE})
    w_a, w_b = _agirlik(a), _agirlik(b)
    assert s["simetrik_wape"] == pytest.approx(math.log(1.3) * w_a[:5].sum() / (w_a.sum() + w_b.sum()), rel=1e-12)
    assert s["alt"]["A"]["simetrik_wape"] == pytest.approx(math.log(1.3) * w_a[:5].sum() / w_a.sum(), rel=1e-12)
    assert s["alt"]["B"]["simetrik_wape"] == pytest.approx(0.0, abs=1e-12)


def test_log_pay_dusus_yoksa_tanimsiz():
    """Gerçek oran tam 1 ise (zaman değişimi yok) log payı 0 ÷ 0 olurdu: `None` döner, bileşenler 1'dir."""
    duz = ("A", "U", 1, [1.0, 2.0], {}, _bir)
    e = _tablo([duz])
    s = olcutler.ayristir(_egri({("A", 1): np.ones(H)}), e, evreler={1: EVRE})
    for ev in ("evre1", "evre2"):
        assert s[ev]["gercek"] == 1.0 and s[ev]["log_pay"] is None
        assert all(v == pytest.approx(1.0, abs=1e-12) for v in s[ev]["bilesenler"].values())
    # düşüş varsa tanımlı (yukarıdaki testler); bu dal yalnız gercek == 1,0'da çalışır


def test_ayristirma_tutarsiz_tabloyu_reddeder():
    """Bileşenlerin çarpımı `lam0_egilim`i tutmuyorsa (bozuk tablo) ayrıştırma sessizce yanlış sayı vermez."""
    g = ("A", "U", 1, [1.0, 2.0], AYRIK, _bir)
    e = _tablo([g])
    bozuk = e.tablo.copy()
    bozuk.loc[bozuk["hafta"] == 3, "mevsim"] *= 1.01
    with pytest.raises(ValueError, match="lam0_egilim"):
        olcutler.ayristir(_egri({("A", 1): _gercek_ayrik()}), replace(e, tablo=bozuk), evreler={1: EVRE})


# ---------------------------------------------------------------------------
# Bedel
# ---------------------------------------------------------------------------

KATKI = {   # kol -> {yol: opt'un sezon katkısı}
    "E1": {0: 100.0, 1: 100.0, 2: 100.0, 3: 100.0, 4: 100.0},
    "E2a": {0: 104.0, 1: 98.0, 2: 103.0, 3: 99.0, 4: 105.0},
    "E2b": {0: 110.0, 1: 112.0, 2: 109.0, 3: 111.0, 4: 113.0},
    "E3": {0: 130.0, 1: 90.0, 2: 125.0, 3: 140.0, 4: 135.0},
}


def test_bedel_medyan_ve_yon():
    """Üç fark ayrı ayrı: yol medyanı ve medyanla aynı yönde kaç yol. E3−E1 farkları (30, −10, 25, 40,
    35) → medyan 30, 4/5 pozitif; E2a−E1 (4, −2, 3, −1, 5) → medyan 3, 3/5; E2b−E1 hepsi pozitif → 5/5."""
    b = olcutler.bedel(KATKI)
    e3 = b["e3_eksi_e1"]
    assert e3["medyan"] == pytest.approx(30.0)
    assert e3["yol_farklari"] == {0: 30.0, 1: -10.0, 2: 25.0, 3: 40.0, 4: 35.0}
    assert (e3["yon_sayisi"], e3["yol_sayisi"], e3["yon"]) == (4, 5, "+")
    e2a = b["e2a_eksi_e1"]
    assert e2a["medyan"] == pytest.approx(3.0) and (e2a["yon_sayisi"], e2a["yon"]) == (3, "+")
    e2b = b["e2b_eksi_e1"]
    assert e2b["medyan"] == pytest.approx(11.0) and (e2b["yon_sayisi"], e2b["yon"]) == (5, "+")
    # ayırt edicilik: ortalama medyandan ayrı (aykırı yol 1 ortalamayı çeker), yön sayısı işaretten gelir
    assert np.mean(list(e3["yol_farklari"].values())) != pytest.approx(e3["medyan"], abs=1.0)

    ters = {**KATKI, "E3": {y: 100.0 - (v - 100.0) for y, v in KATKI["E3"].items()}}      # işaretler ters
    t = olcutler.bedel(ters)["e3_eksi_e1"]
    assert (t["medyan"], t["yon"], t["yon_sayisi"]) == (pytest.approx(-30.0), "-", 4)


def test_bedel_sifir_fark_yon_saymaz():
    """Medyan 0 ise yön '0' ve sayı sıfır farklı yol sayısıdır; sıfır olmayan yol 'aynı yönde' sayılmaz."""
    katki = {k: {0: 1.0, 1: 1.0, 2: 1.0} for k in ("E1", "E2a", "E2b")}
    katki["E3"] = {0: 1.0, 1: 1.0, 2: 5.0}
    b = olcutler.bedel(katki)["e3_eksi_e1"]
    assert (b["medyan"], b["yon"], b["yon_sayisi"], b["yol_sayisi"]) == (0.0, "0", 2, 3)


def test_bedel_dort_kol_zorunlu_ve_yollar_eslesmeli():
    eksik = {k: v for k, v in KATKI.items() if k != "E2b"}
    with pytest.raises(ValueError, match="E2b"):
        olcutler.bedel(eksik)
    kayik = {**KATKI, "E3": {0: 1.0, 1: 2.0, 2: 3.0, 3: 4.0}}          # yol 4 yok
    with pytest.raises(ValueError, match="yol"):
        olcutler.bedel(kayik)
    with pytest.raises(ValueError, match="sonlu"):
        olcutler.bedel({**KATKI, "E3": {**KATKI["E3"], 2: float("nan")}})
    assert olcutler.KOLLAR == ("E1", "E2a", "E2b", "E3")


def test_yan_etki_mansete_girmez():
    """İkame yoluyla test dışı option'lara akan ciro (YAN ETKİ, K6) ayrı anahtardır: `e3_eksi_e1` ve öteki
    manşet sayılar yan etki verilsin verilmesin, değişse bile **aynıdır**; yan etki kendi fark/medyan/yön
    yapısıyla ayrı döner."""
    yan = {k: {y: 7.0 * (i + 1) * (1 + y) for y in range(5)} for i, k in enumerate(("E1", "E2a", "E2b", "E3"))}
    yok = olcutler.bedel(KATKI)
    var = olcutler.bedel(KATKI, yan_etki=yan)
    for anahtar in ("e3_eksi_e1", "e2a_eksi_e1", "e2b_eksi_e1"):
        assert var[anahtar] == yok[anahtar], anahtar
    assert yok["yan_etki"] is None
    y = var["yan_etki"]
    assert set(y) == {"e3_eksi_e1", "e2a_eksi_e1", "e2b_eksi_e1"}
    assert y["e3_eksi_e1"]["yol_farklari"] == {yol: 7.0 * (4 - 1) * (1 + yol) for yol in range(5)}
    assert y["e3_eksi_e1"]["medyan"] == pytest.approx(21.0 * 3)
    # ayırt edicilik: manşet + yan etki toplamı farklı bir sayıdır; manşet onu içermiyor
    assert var["e3_eksi_e1"]["medyan"] != pytest.approx(var["e3_eksi_e1"]["medyan"] + y["e3_eksi_e1"]["medyan"])
    assert var["e3_eksi_e1"]["medyan"] == pytest.approx(30.0)
    with pytest.raises(ValueError, match="yan_etki"):
        olcutler.bedel(KATKI, yan_etki={k: v for k, v in yan.items() if k != "E1"})


# ---------------------------------------------------------------------------
# Evre tanımı: yayımlanan sezon tarihlerinden
# ---------------------------------------------------------------------------


def test_evre_haftalari_tarihlerden():
    """Tanı notunun pencereleri (AW24 dalga 1: lansman 19 Ağustos 2024, indirim 2 Ocak 2025, çıkış 24 Şubat):
    karar 9 Aralık = lansmandan 16. hafta; pencere = önceki 4 hafta; evre 1 = karar+1 … indirimin tam
    haftasına kadar (19. hafta 3 gün tam fiyat, ikisine de girmez); evre 2 = indirimin ilk tam haftası … çıkış."""
    ev = olcutler.evre_haftalari("2024-08-19", "2025-01-02", "2025-02-24", karar="2024-12-09")
    assert ev == Evre(pencere=(12, 16), evre1=(17, 19), evre2=(20, 27))
    # karar kuralı sezon için: indirimin pazartesisinden 3 hafta önce (AW24: 9 Aralık; tanı notu)
    assert olcutler.EVRELER["AW24"][1] == ev
    # dalga 3 (lansman 28 Ekim): karar 6. hafta
    assert olcutler.EVRELER["AW24"][3] == Evre(pencere=(2, 6), evre1=(7, 9), evre2=(10, 17))
    assert set(olcutler.EVRELER) == {"AW24", "SS25"} and all(set(v) == {1, 2, 3} for v in olcutler.EVRELER.values())


@pytest.mark.veri
def test_evre_sabitleri_yayimlanan_sezon_tablosuyla_ayni():
    """`EVRELER` elle yazılmış tarih sabitlerinden gelir; yayımlanan `sezon` tablosuyla birebir olmalı
    (sabit tarih kaymışsa evreler sessizce yanlış haftayı ölçerdi)."""
    from markdown import kaynak
    con = kaynak.baglan()
    try:
        s = con.execute("select sezon_kodu::varchar k, dalga, lansman_tarihi::varchar l, "
                        "indirim_baslangic::varchar i, cikis_tarihi::varchar c from sezon "
                        "where sezon_kodu in ('AW24','SS25')").df()
    finally:
        con.close()
    assert len(s) == 6
    for r in s.itertuples():
        assert olcutler.EVRELER[r.k][int(r.dalga)] == olcutler.evre_haftalari(r.l[:10], r.i[:10], r.c[:10]), r


# ---------------------------------------------------------------------------
# Gerçek veri (yol 0, AW24)
# ---------------------------------------------------------------------------


# Yol 0, AW24 ölçümü (deterministik; tanımlar değişirse kayar). Kol → (WAPE, yanlılık evre 1, yanlılık evre 2,
# kuyruk medyan c÷t, kuyruk ort. |c÷t − 1|); gerçek evre ÷ pencere oranı 0,612 / 0,2575 (tanı notu 0,616 / 0,271).
GERCEK_AW24 = {"E0": (0.4270, 0.558, 1.206, 1.1753, 1.9000), "E1": (0.2599, 1.202, 1.501, 1.1639, 1.1106),
               "E2a": (0.2339, 1.138, 1.123, 1.1602, 0.5829), "E2b": (0.2342, 1.138, 1.212, 1.5627, 1.6626),
               "E3": (0.0, 1.0, 1.0, 1.0, 0.0)}
GERCEK_ORAN_AW24 = (0.6120, 0.2575)
# Simetrik companion `|log(c÷t)|` λ0 ağırlıklı: sıralama WAPE'ninkinden FARKLI (E2a, E1'den kötü; E2b en iyi)
GERCEK_SIMETRIK_AW24 = {"E0": 0.6298, "E1": 0.1946, "E2a": 0.2022, "E2b": 0.1818, "E3": 0.0}
# Gerçek eğilimin log payları (evre 1, evre 2): düşüşün yaşam bileşenine düşen payı; ürünün kendi eğrisi ≈ %100
GERCEK_LOG_PAY = (1.0123, 0.9994)
TOL_OLCUM = 0.002


@pytest.mark.veri
@pytest.mark.yavas
def test_gercek_veri_yol0_aw24():
    """Yol 0, AW24: önbellekteki gerçek eğilim ve dört kolun eğrisi, ölçülmüş sayılarla sabitlenmiş.

    Okunacak üç şey: (1) E3 kendi hatasızdır (ölçüt hatasızı hatalı saymaz); (2) duzeltilmiş kollar E1'den
    iyidir, E2a ve E2b birleşik WAPE'de ayırt edilemez (0,2339 / 0,2342); (3) **kuyruk ayırır**: 20+ haftada
    E2b'nin hatası E1'inkinden büyük, E2a'nınkinin üç katı, oysa bu haftalar ağırlığın %1,4'ü; birleşik ölçü
    bunu göstermez. Öğrenme önbellekten gelir (yeni geçiş koşulmaz)."""
    from markdown import kaynak

    from yasam_egrisi import egri, maruziyet
    from yasam_egrisi.kayit import kayit_al

    e = hakem.egilim(0, "AW24")
    k = kayit_al(0, "AW24")
    con = kaynak.baglan()
    try:
        mar = maruziyet.maruziyet_tablosu(con, k.kayit, k.bitis)
    finally:
        con.close()
    gercek = hakem.gercek_egri(e, "AW")
    ol = {ad: olcutler.dogruluk(egri.uret(ad, k, mar), e, gercek=gercek) for ad in ("E0", "E1", "E2a", "E2b")}
    ol["E3"] = olcutler.dogruluk(gercek, e, gercek=gercek)
    for ad, (wape, y1, y2, k_medyan, k_mutlak) in GERCEK_AW24.items():
        o = ol[ad]
        assert o["wape"] == pytest.approx(wape, abs=TOL_OLCUM), ad
        assert o["egilim_yanliligi"]["evre1"] == pytest.approx(y1, abs=TOL_OLCUM), ad
        assert o["egilim_yanliligi"]["evre2"] == pytest.approx(y2, abs=TOL_OLCUM), ad
        assert o["kuyruk"]["medyan"] == pytest.approx(k_medyan, abs=TOL_OLCUM), ad
        assert o["kuyruk"]["ort_mutlak"] == pytest.approx(k_mutlak, abs=TOL_OLCUM), ad
        assert o["evre1_pencere"]["gercek"] == pytest.approx(GERCEK_ORAN_AW24[0], abs=TOL_OLCUM), ad
        assert o["evre2_pencere"]["gercek"] == pytest.approx(GERCEK_ORAN_AW24[1], abs=TOL_OLCUM), ad
        assert o["kapsam"]["olculen_agirlik_payi"] == pytest.approx(1.0, abs=1e-9), ad
    # kuyruk, birleşik ölçünün göstermediği şeyi gösterir
    assert ol["E2b"]["kuyruk"]["ort_mutlak"] > ol["E1"]["kuyruk"]["ort_mutlak"] > ol["E2a"]["kuyruk"]["ort_mutlak"]
    assert ol["E2b"]["kuyruk"]["agirlik_payi"] < 0.02 and ol["E2b"]["kuyruk"]["n"] == 121
    assert abs(ol["E2b"]["wape"] - ol["E2a"]["wape"]) < 0.001
    # simetrik ölçü yanında: E0'ı (kısmen eksik tahmin) lehine çekmez
    for ad, v in GERCEK_SIMETRIK_AW24.items():
        assert ol[ad]["simetrik_wape"] == pytest.approx(v, abs=TOL_OLCUM), ad
    assert ol["E0"]["simetrik_wape"] > ol["E1"]["simetrik_wape"]
    # Yayımlanacak okuma: sıralama ölçüye göre DEĞİŞİR. E2b iki ölçüde de E1'den iyi; E2a yalnız WAPE'de iyi,
    # simetrikte E1'den kötü (fark 0,0076: pin bandının dışında, ama okuma doğrudan da sabitlenir)
    sim = {ad: ol[ad]["simetrik_wape"] for ad in ("E1", "E2a", "E2b")}
    wap = {ad: ol[ad]["wape"] for ad in ("E1", "E2a", "E2b")}
    assert wap["E2b"] < wap["E1"] and sim["E2b"] < sim["E1"]
    assert wap["E2a"] < wap["E1"] and sim["E2a"] > sim["E1"]
    # ayrıştırma: GERÇEĞİN bileşimi (kola bağlı değil); çarpımlar tam, log payları 1'e toplanır
    s = olcutler.ayristir(egri.uret("E1", k, mar), e)
    s2 = olcutler.ayristir(egri.uret("E2b", k, mar), e)
    d = ol["E1"]
    for evre, anahtar, yasam, pay in (("evre1", "evre1_pencere", 0.6083, GERCEK_LOG_PAY[0]),
                                      ("evre2", "evre2_pencere", 0.2577, GERCEK_LOG_PAY[1])):
        assert math.prod(s[evre]["bilesenler"].values()) == pytest.approx(d[anahtar]["gercek"], rel=1e-9)
        assert sum(s[evre]["log_pay"].values()) == pytest.approx(1.0, rel=1e-9)
        assert s[evre]["bilesenler"]["yasam"] == pytest.approx(yasam, abs=TOL_OLCUM)
        assert s[evre]["log_pay"]["yasam"] == pytest.approx(pay, abs=TOL_OLCUM)
        # bu, E1'in hatası değil gerçeğin bileşimidir: iki kolda aynı sayı (tanım gereği, bir bulgu sayılmaz)
        assert s2[evre]["bilesenler"] == s[evre]["bilesenler"]
        assert s2[evre]["yanlilik"] != pytest.approx(s[evre]["yanlilik"], abs=0.02)      # kola bağlı olan yalnız bu

"""Testler: `dunya_kur(..., ilk_alim_carpani=...)` ve `plan.ilk_alim_olcekle`
(SKU Rasyonalizasyonu, Görev 1).

Brief: .superpowers/sdd/2026-12-05-sku-rasyonalizasyonu/task-1-brief.md
Spec: docs/superpowers/specs/2026-12-05-sku-rasyonalizasyonu-design.md §2, §5, §6

Çarpan option başına bir talep çarpanıdır: 0 olan option çeşitte kalır ama
hiç mal almaz (ilk alımı 0, ilk siparişi yok); c > 0 olan option'ın adedi
Lumoda'nın adedi × c (10'un katına yukarı). İlk alım ve siparişler önce
Lumoda'nın çekilişleriyle kurulur, sonra ölçeklenir: öbür option'ların
teslim sapması ve hatalı adedi değişmez (ortak rastgele sayılar), ölçeklenen
option'ın hatalısı yeniden çekilmez, Lumoda oranıyla türetilir. Tedarikçi
seçimi, kapasite ve plan tabloları Lumoda'nın alımıyla sabittir.

`None` ve boş sözlük bugünkü davranıştır: yayımlanan v4 bu yolla üretilir.
"""

import numpy as np
import pandas as pd
import pytest

from perakende_veri.v4 import sabitler
from perakende_veri.v4.dunya import dunya_kur
from perakende_veri.v4.magaza import Olcek
from perakende_veri.v4.plan import en_buyuk_kalan, ilk_alim_olcekle

SEZON = "AW24"
KESILEN_SAYISI = 4
ARTAN_CARPANLAR = (1.0, 1.25, 1.37, 2.0)


def _esit(a, b, ad: str = "") -> None:
    """İki değer birebir aynı (DataFrame, dizi, sözlük, liste ya da skaler)."""
    if isinstance(a, pd.DataFrame):
        pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True), obj=ad)
    elif isinstance(a, np.ndarray):
        np.testing.assert_array_equal(a, b, err_msg=ad)
        assert a.dtype == b.dtype, ad
    elif isinstance(a, dict):
        assert a.keys() == b.keys(), ad
        for k in a:
            _esit(a[k], b[k], f"{ad}.{k}")
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), ad
        for i, (x, y) in enumerate(zip(a, b)):
            _esit(x, y, f"{ad}[{i}]")
    else:
        assert a == b, ad


def _adaylar(w) -> np.ndarray:
    """SEZON'un Collection option indisleri (ilk alımı > 0), indis sırasıyla."""
    o = w.optionlar
    maske = ((o["sezon_kodu"] == SEZON) & (o["line"] == "Collection")).to_numpy()
    return np.flatnonzero(maske & (np.asarray(w.ilk_alim) > 0))


def _carpan(w) -> dict[str, float]:
    """İlk KESILEN_SAYISI aday 0 (kesilir), sonraki dördü ARTAN_CARPANLAR."""
    aday = _adaylar(w)
    assert len(aday) >= KESILEN_SAYISI + len(ARTAN_CARPANLAR)
    ids = w.optionlar["option_id"].to_numpy()
    carpan = {str(ids[o]): 0.0 for o in aday[:KESILEN_SAYISI]}
    for o, c in zip(aday[KESILEN_SAYISI:], ARTAN_CARPANLAR):
        carpan[str(ids[o])] = c
    return carpan


def _indis(w, carpan) -> dict[int, float]:
    sira = pd.Series(np.arange(len(w.optionlar)), index=w.optionlar["option_id"])
    return {int(sira[k]): v for k, v in carpan.items()}


def _siparis(w, o: int) -> dict | None:
    bulunan = [s for s in w.ilk_siparisler if s["option"] == o]
    assert len(bulunan) <= 1
    return bulunan[0] if bulunan else None


@pytest.fixture(scope="module")
def carpan(kucuk_dunya):
    return _carpan(kucuk_dunya)


@pytest.fixture(scope="module")
def kesik(carpan):
    return dunya_kur(Olcek.KUCUK, ilk_alim_carpani=carpan)


# ---------------------------------------------------------------------------
# Varsayılan = bugünkü davranış
# ---------------------------------------------------------------------------


def test_varsayilan_bayt_bayt_ayni(kucuk_dunya):
    """Parametresiz, `None` ve boş sözlük dünyası: ilk alım, ilk siparişler
    (sapma, hatalı çekilişleri dahil) ve plan tabloları birebir aynı;
    kimlik `None`."""
    w = kucuk_dunya
    for ad, d in (
        ("None", dunya_kur(Olcek.KUCUK, ilk_alim_carpani=None)),
        ("{}", dunya_kur(Olcek.KUCUK, ilk_alim_carpani={})),
    ):
        _esit(w.ilk_alim, d.ilk_alim, f"{ad}: ilk_alim")
        _esit(w.ilk_siparisler, d.ilk_siparisler, f"{ad}: ilk_siparisler")
        _esit(w.plan_tablolari, d.plan_tablolari, f"{ad}: plan_tablolari")
        assert d.ilk_alim_carpani_kimligi is None, ad
    assert w.ilk_alim_carpani_kimligi is None


# ---------------------------------------------------------------------------
# Kesilen ve ölçeklenen option
# ---------------------------------------------------------------------------


def test_kesilen_option_siparis_vermez(kucuk_dunya, kesik, carpan):
    """Çarpan 0: ilk alım 0 (MOQ'ya yükseltilmez), ilk siparişi yok."""
    kesilen = [o for o, c in _indis(kucuk_dunya, carpan).items() if c == 0]
    assert len(kesilen) == KESILEN_SAYISI
    for o in kesilen:
        assert kucuk_dunya.ilk_alim[o] > 0
        assert kesik.ilk_alim[o] == 0
        assert _siparis(kesik, o) is None
    assert len(kesik.ilk_siparisler) == len(kucuk_dunya.ilk_siparisler) - KESILEN_SAYISI


def test_olceklenen_option_10un_kati(kucuk_dunya, kesik, carpan):
    """Çarpan c > 0: adet = Lumoda adedi × c, YUVARLAMA_ADET'in katına
    yukarı; SKU adetleri zincir beden eğrisinin en büyük kalan bölüşümü;
    tedarikçi, günler ve numune Lumoda'nınki."""
    w = kucuk_dunya
    y = sabitler.YUVARLAMA_ADET
    zincir = np.asarray(sabitler.BEDEN_PAYLARI_ZINCIR)
    sira = w.urunler["beden_sira"].to_numpy()
    artan = {o: c for o, c in _indis(w, carpan).items() if c > 0}
    assert len(artan) == len(ARTAN_CARPANLAR)
    for o, c in artan.items():
        beklenen = int(np.ceil(w.ilk_alim[o] * c / y - 1e-9) * y)
        assert kesik.ilk_alim[o] == beklenen
        assert kesik.ilk_alim[o] % y == 0
        if c == 1.0:
            assert kesik.ilk_alim[o] == w.ilk_alim[o]
        else:
            assert kesik.ilk_alim[o] > w.ilk_alim[o]

        a, b = _siparis(w, o), _siparis(kesik, o)
        assert b["adetler"].sum() == kesik.ilk_alim[o]
        skular = b["skular"]
        pay = zincir[sira[skular] - 1] if len(skular) > 1 else np.ones(1)
        np.testing.assert_array_equal(b["adetler"], en_buyuk_kalan(beklenen, pay))
        np.testing.assert_array_equal(b["skular"], a["skular"])
        for k in ("tip", "option", "tedarikci", "siparis_gun", "planlanan_gun",
                  "gerceklesen_gun", "numune"):
            assert a[k] == b[k], k
        if c == 1.0:
            _esit(a, b, f"c=1 option {o}")


def test_oteki_optionlar_degismez(kucuk_dunya, kesik, carpan):
    """Çarpanı olmayan option'ların ilk alımı ve ilk siparişi (adet, sapma,
    hatalı, numune, günler) Lumoda'nınkiyle aynı: ortak rastgele sayılar."""
    w = kucuk_dunya
    secili = np.zeros(len(w.optionlar), dtype=bool)
    secili[list(_indis(w, carpan))] = True
    np.testing.assert_array_equal(kesik.ilk_alim[~secili], w.ilk_alim[~secili])
    lum = {s["option"]: s for s in w.ilk_siparisler if not secili[s["option"]]}
    kes = {s["option"]: s for s in kesik.ilk_siparisler if not secili[s["option"]]}
    assert lum.keys() == kes.keys() and len(lum) > 0
    for o in lum:
        _esit(lum[o], kes[o], f"siparis option {o}")
    # Sıra korunur: kesilenler çıkınca kalan siparişler Lumoda sırasında.
    assert [s["option"] for s in kesik.ilk_siparisler] == [
        s["option"] for s in w.ilk_siparisler if _indis(w, carpan).get(s["option"], 1) > 0
    ]


def test_hatali_orani_korunur(kucuk_dunya, kesik, carpan):
    """Ölçeklenen option'ın hatalı adedi Lumoda oranıyla (hatalı / adet):
    |hatalı/adet − Lumoda oranı| ≤ bir adetin payı; SKU'lara en büyük
    kalanla bölünür."""
    w = kucuk_dunya
    hatali_var = False
    for o, c in _indis(w, carpan).items():
        if c == 0:
            continue
        a, b = _siparis(w, o), _siparis(kesik, o)
        h_l, n_l = int(a["hatali"].sum()), int(a["adetler"].sum())
        h_k, n_k = int(b["hatali"].sum()), int(b["adetler"].sum())
        hatali_var |= h_l > 0
        assert abs(h_k / n_k - h_l / n_l) <= 1 / n_k + 1e-12
        assert h_k == n_k * h_l // n_l
        np.testing.assert_array_equal(b["hatali"], en_buyuk_kalan(h_k, b["adetler"]))
        assert (b["hatali"] <= b["adetler"]).all()
    # Sınamanın boş geçmediğinden emin ol: hatalısı olan bir option ölçeklensin.
    if not hatali_var:
        pytest.skip("seçilen option'ların hiçbirinde hatalı yok")


def test_tedarikci_ve_plan_tablolari_sabit(kucuk_dunya, kesik):
    """Tedarikçi seçimi, maliyetler, plan tabloları ve RPT/sürekli sapmaları
    Lumoda'nın alımıyla kurulur: çarpandan bağımsız."""
    w = kucuk_dunya
    _esit(w.optionlar, kesik.optionlar, "optionlar")
    _esit(w.urunler, kesik.urunler, "urunler")
    _esit(np.asarray(w.tedarikci_idx), np.asarray(kesik.tedarikci_idx), "tedarikci_idx")
    _esit(w.plan_tablolari, kesik.plan_tablolari, "plan_tablolari")
    _esit(np.asarray(w.sapma_rpt), np.asarray(kesik.sapma_rpt), "sapma_rpt")
    _esit(np.asarray(w.sapma_surekli), np.asarray(kesik.sapma_surekli), "sapma_surekli")
    for d in (0, 200, 400):
        np.testing.assert_array_equal(w.lam.gun(d), kesik.lam.gun(d), err_msg=f"lam gün {d}")


def test_ilk_alim_ilk_siparislerle_tutarli(kesik):
    for s in kesik.ilk_siparisler:
        assert s["adetler"].sum() == kesik.ilk_alim[s["option"]]


# ---------------------------------------------------------------------------
# Doğrulama ve kimlik
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kotu", [-0.5, float("nan"), float("inf")])
def test_negatif_ya_da_nan_reddedilir(kucuk_dunya, kotu):
    oid = str(kucuk_dunya.optionlar["option_id"].iloc[_adaylar(kucuk_dunya)[0]])
    with pytest.raises(ValueError):
        dunya_kur(Olcek.KUCUK, ilk_alim_carpani={oid: kotu})
    with pytest.raises(ValueError):
        ilk_alim_olcekle(
            kucuk_dunya.ilk_alim, kucuk_dunya.ilk_siparisler, kucuk_dunya.optionlar,
            {oid: kotu}, urunler=kucuk_dunya.urunler, gizli_tedarikci=kucuk_dunya.gizli_tedarikci,
        )


def test_bilinmeyen_option_reddedilir(kucuk_dunya):
    with pytest.raises(ValueError, match="YOK-999"):
        ilk_alim_olcekle(
            kucuk_dunya.ilk_alim, kucuk_dunya.ilk_siparisler, kucuk_dunya.optionlar,
            {"YOK-999": 0.0}, urunler=kucuk_dunya.urunler, gizli_tedarikci=kucuk_dunya.gizli_tedarikci,
        )
    with pytest.raises(ValueError, match="YOK-999"):
        dunya_kur(Olcek.KUCUK, ilk_alim_carpani={"YOK-999": 0.0})


def test_kimlik_icerikten(kucuk_dunya, kesik, carpan):
    """Kimlik içerikten: aynı sözlük farklı sırayla → aynı kimlik; değer ya
    da anahtar değişince farklı kimlik; int ile float aynı değer aynı."""
    from perakende_veri.v4.dunya import ilk_alim_carpani_kimligi

    k = kesik.ilk_alim_carpani_kimligi
    assert isinstance(k, str) and len(k) == 64
    ters = dict(reversed(list(carpan.items())))
    assert list(ters) != list(carpan)
    assert ilk_alim_carpani_kimligi(ters) == k
    assert ilk_alim_carpani_kimligi(dict(carpan)) == k
    degisik = dict(carpan)
    degisik[next(iter(degisik))] = 0.5
    assert ilk_alim_carpani_kimligi(degisik) != k
    assert ilk_alim_carpani_kimligi({"A": 1}) == ilk_alim_carpani_kimligi({"A": 1.0})
    assert ilk_alim_carpani_kimligi(None) is None
    assert ilk_alim_carpani_kimligi({}) is None


def test_olcekle_saf_ve_girdiyi_bozmaz(kucuk_dunya, carpan):
    """`ilk_alim_olcekle` girdileri değiştirmez; boş harita girdiyi aynen verir."""
    w = kucuk_dunya
    once = [
        {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in s.items()}
        for s in w.ilk_siparisler
    ]
    alim, sip = ilk_alim_olcekle(
        w.ilk_alim, w.ilk_siparisler, w.optionlar, carpan, urunler=w.urunler,
        gizli_tedarikci=w.gizli_tedarikci,
    )
    _esit(once, w.ilk_siparisler, "girdi siparisler")
    assert alim is not w.ilk_alim
    alim0, sip0 = ilk_alim_olcekle(w.ilk_alim, w.ilk_siparisler, w.optionlar, {}, urunler=w.urunler,
        gizli_tedarikci=w.gizli_tedarikci)
    _esit(np.asarray(w.ilk_alim), alim0, "bos harita alim")
    _esit(w.ilk_siparisler, sip0, "bos harita siparisler")


# ---------------------------------------------------------------------------
# Kapasite sınırı (defter R1)
# ---------------------------------------------------------------------------


def _grup(w):
    """SEZON'da en az üç Collection adayı olan ilk (tedarikçi, sezon) grubu:
    (tedarikçi satırı, grubun bütün sipariş option'ları, gruptaki adaylar)."""
    sezon = w.optionlar["sezon_kodu"].to_numpy()
    gruplar: dict = {}
    for s in w.ilk_siparisler:
        gruplar.setdefault((s["tedarikci"], sezon[s["option"]]), []).append(s["option"])
    aday = set(_adaylar(w).tolist())
    for (t, sz), oo in gruplar.items():
        secilen = [o for o in oo if o in aday]
        if sz == SEZON and len(secilen) >= 3:
            return t, np.asarray(oo), secilen
    pytest.skip("KÜÇÜK dünyada üç adaylı tedarikçi-sezon yok")


def _kapasiteli(w, t: int, kapasite: int) -> pd.DataFrame:
    """`gizli_tedarikci`'nin t satırının sezon kapasitesi değiştirilmiş kopyası."""
    g = w.gizli_tedarikci.copy()
    k = g["kapasite_sezon_adet"].to_numpy().copy()
    k[t] = kapasite
    g["kapasite_sezon_adet"] = k
    return g


def _olcekle(w, carpan_o: dict[int, float], gizli):
    ids = w.optionlar["option_id"].to_numpy()
    return ilk_alim_olcekle(
        w.ilk_alim, w.ilk_siparisler, w.optionlar, {str(ids[o]): c for o, c in carpan_o.items()},
        urunler=w.urunler, gizli_tedarikci=gizli,
    )


def _tutarli(alim, sip) -> None:
    for s in sip:
        assert s["adetler"].sum() == alim[s["option"]]
        assert s["hatali"].sum() <= s["adetler"].sum()


def test_artis_kapasiteyi_asmaz(kucuk_dunya):
    """Kapasitesi dolu tedarikçide artışlar küçülür, toplam sınırı aşmaz;
    adet Lumoda'nınkinin altına inmez, 10'un katıdır."""
    w = kucuk_dunya
    y = sabitler.YUVARLAMA_ADET
    L = np.asarray(w.ilk_alim)
    t, oo, (a, b, c) = _grup(w)
    lum_toplam = int(L[oo].sum())
    digerleri = np.setdiff1d(np.arange(len(L)), [a, b])

    # Tam dolu: boşluk yok, artışlar sıfıra iner.
    alim, sip = _olcekle(w, {a: 2.0, b: 1.5}, _kapasiteli(w, t, lum_toplam))
    assert alim[a] == L[a] and alim[b] == L[b]
    assert alim[oo].sum() == lum_toplam
    np.testing.assert_array_equal(alim[digerleri], L[digerleri])
    _tutarli(alim, sip)

    # 250 adet boşluk: artışlar aynı oranla küçülür, 10'un katına aşağı.
    bosluk = 250
    alim, sip = _olcekle(w, {a: 2.0, b: 1.5}, _kapasiteli(w, t, lum_toplam + bosluk))
    istenen = {a: int(L[a]), b: int(np.ceil(L[b] * 0.5 / y - 1e-9)) * y}
    assert sum(istenen.values()) > bosluk
    for o in (a, b):
        beklenen = istenen[o] * bosluk // sum(istenen.values()) // y * y
        assert alim[o] - L[o] == beklenen
        assert alim[o] >= L[o] and alim[o] % y == 0
    assert lum_toplam < alim[oo].sum() <= lum_toplam + bosluk
    np.testing.assert_array_equal(alim[digerleri], L[digerleri])
    _tutarli(alim, sip)

    # Kapasite Lumoda'nın toplamının altında: sınır Lumoda'nın toplamı (Lumoda
    # kırpılmaz), artış yine sığmaz.
    alim, _ = _olcekle(w, {a: 2.0, c: 1.0}, _kapasiteli(w, t, lum_toplam - 500))
    assert alim[a] == L[a] and alim[c] == L[c]
    assert alim[oo].sum() == lum_toplam


def test_kesilenin_boslugu_artisa_acik(kucuk_dunya):
    """Dolu tedarikçide bir option kesilince aynı tedarikçi-sezondaki başka
    option kesilenin boşalttığı adede kadar büyüyebilir, fazlası değil."""
    w = kucuk_dunya
    y = sabitler.YUVARLAMA_ADET
    L = np.asarray(w.ilk_alim)
    t, oo, (a, b, _) = _grup(w)
    lum_toplam = int(L[oo].sum())
    gizli = _kapasiteli(w, t, lum_toplam)

    # İstenen artış boşluktan büyük: b tam olarak kesilenin adedi kadar büyür.
    buyuk = 1.0 + float(L[a]) / float(L[b]) + 1.0
    alim, sip = _olcekle(w, {a: 0.0, b: buyuk}, gizli)
    assert alim[a] == 0 and all(s["option"] != a for s in sip)
    assert alim[b] == L[b] + L[a]
    assert alim[oo].sum() == lum_toplam
    _tutarli(alim, sip)

    # İstenen artış boşluğa sığıyorsa dokunulmaz.
    kucuk = 1.0 + 0.5 * float(L[a]) / float(L[b])
    alim, _ = _olcekle(w, {a: 0.0, b: kucuk}, gizli)
    assert alim[b] == int(np.ceil(L[b] * kucuk / y - 1e-9)) * y
    assert alim[b] - L[b] <= L[a]
    assert alim[oo].sum() <= lum_toplam

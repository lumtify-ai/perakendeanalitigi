"""`rasyonalizasyon.olcutler`: katkı (spec §5), teşhis, korunum, artış, bedel, geçiş hatası.

Oyuncak koşu kayıtlarıyla (`oyuncak_kosu`; elle hesap orada) ve KÜÇÜK dünyanın tek option kesen koşusuyla.
"""

import math

import pandas as pd
import pytest
from allocation import motor
from oyuncak_kosu import (BEKLENEN, C1_KESIK_GERCEK, DEPO_SATIRLARI, FIYAT_SATIRLARI, GERCEK_SATIRLARI,
                          SATIS_SATIRLARI, SEVK_SATIRLARI, SIPARIS_SATIRLARI, STOK_SATIRLARI, _c1_degil, kes_c1, kosu,
                          lumoda)

from rasyonalizasyon import gecis, hakem, olcutler

KORUNUMLAR = {"kesilen_bos", "kesilen_indirimsiz", "katki_parcalari_toplami", "talep_dengesi", "oteki_sezon_alimi_ayni",
              "kalan_alimi_azalmaz", "kalan_dengesi"}


def _yakin(a: dict, b: dict):
    for k, v in b.items():
        if isinstance(v, dict):
            _yakin(a[k], v)
        else:
            assert a[k] == pytest.approx(v), k


# ---------------------------------------------------------------------------
# Katkı
# ---------------------------------------------------------------------------


def test_katki_formulu():
    """Spec §5: Σ bütün option'lar (satış geliri − satılan adet × alış) − Σ oyun sezonunun Collection'ı
    (pencere sonunda kalan adet × alış); pencere dışı satış, iade, yoldaki mal elle hesaplandığı gibi."""
    k = olcutler.katki(lumoda(), "AW24")
    _yakin(k, BEKLENEN)
    assert k["pencere"] == ["2024-08-19", "2025-05-19"]


def test_katki_tembel_kayitla_ayni(tmp_path):
    """Tembel kayıt (`KosuKaydi`, Parquet'ten yalnız gereken sütunlar) bellekteki koşuyla aynı ölçer."""
    lum = lumoda()
    dizin = tmp_path / "oyuncak"
    motor._yaz(dizin, lum)
    tembel = motor._oku_tembel(dizin, lum.meta["anahtar"])
    assert isinstance(tembel, motor.KosuKaydi)
    _yakin(olcutler.katki(tembel, "AW24"), BEKLENEN)
    assert hakem.gercek_talep(tembel, "AW24").equals(hakem.gercek_talep(lum, "AW24"))
    assert olcutler.korunum(tembel, tembel, set(), "AW24") == olcutler.korunum(lum, lum, set(), "AW24")
    # Kesilensiz teşhis (Lumoda ve hiç kesmeyen kol): tembel kayıtta boş SKU listesiyle Parquet süzgeci kurulmaz
    for x in (tembel, lum):
        t = olcutler.kesilen_tablosu(x, set(), "AW24")
        assert t.empty and list(t.columns) == ["option_id", "talep", "kendi_satis", "ikameye_giden", "kalici_kayip"]


def test_oteki_brut_karla_girer():
    """Pencere sonunda yenilenen Basic stoku (depoda, yolda, mağazada; sürekli sipariş) katkıyı düşürmez; aynı
    stok oyun sezonunun Collection'ında olsaydı alışıyla düşerdi."""
    taban = olcutler.katki(lumoda(), "AW24")
    yenilenen = kosu(
        depo_=DEPO_SATIRLARI + [("2025-05-19", "B1-M", 1000)],
        stok_=STOK_SATIRLARI + [("2025-05-19", "OUT1", "B1-M", 80)],
        sevk_=SEVK_SATIRLARI + [("2025-05-17", "2025-05-22", "DEPO", "M001", "B1-M", 200, "replenishment")],
        siparis_=SIPARIS_SATIRLARI + [("S9", "surekli", "B1", "B1-M", "T01", "2025-04-14", "2025-05-12",
                                       "2025-05-12", 1280)],
    )
    assert olcutler.katki(yenilenen, "AW24")["katki"] == pytest.approx(taban["katki"])
    oyunda = kosu(depo_=DEPO_SATIRLARI + [("2025-05-19", "C2-M", 1000)])
    assert olcutler.katki(oyunda, "AW24")["katki"] == pytest.approx(taban["katki"] - 1000 * 80)


def test_katki_oteki_line_kirilimi():
    o = olcutler.katki(lumoda(), "AW24")["oteki"]["line"]
    assert o == pytest.approx({"Basic": 1000 - 400, "Collection": 400 - 200, "Outlet": 200 - 120})


# ---------------------------------------------------------------------------
# Teşhis
# ---------------------------------------------------------------------------


@pytest.fixture
def dunyasiz(monkeypatch):
    """Teşhisin dünya isteyen iki parçası (MOQ fazlası, markdown TL) oyuncakta sabit."""
    monkeypatch.setattr(hakem, "moq_fazlasi",
                        lambda lum, sezon, w: pd.Series({"C1": 7, "C2": 0, "C3": 0}, name="moq_fazlasi"))
    monkeypatch.setattr(olcutler, "markdown_tl", lambda k, sezon, w: 123.0)


def test_teshis_oyuncak(dunyasiz):
    t = olcutler.teshis(kes_c1(), lumoda(), {"C1"}, "AW24", w=object())
    assert t["kesilen_sayi"] == 1
    assert t["kesilen_plan_adet"] == 100
    assert t["kesilen_gercek_talep"] == 19 and t["kesilen_gercek_talep_lumoda"] == 19
    assert t["ikameyle_gecen"] == 5 and t["kalici_kayip"] == 14
    assert t["moq_fazlasi"] == 7 and t["markdown_tl"] == 123.0
    # Kalan: C2 230 × 80, C3 52 × 50 (C1 kesik: hiç malı yok)
    assert t["kalan_alis"] == pytest.approx(18400 + 2600)
    # Bulunabilirlik: fiziksel mağaza (M001), L ≤ gün < C; kesilen C1'in üç talepli günü bulunmaz
    assert t["bulunabilirlik"] == 0.0 and t["bulunabilirlik_kalan"] == 0.0
    assert olcutler.teshis(lumoda(), lumoda(), set(), "AW24", w=object())["bulunabilirlik"] == \
        pytest.approx(100 * 2 / 3)


def test_tum_grup_kesilince_kayip(dunyasiz):
    """Review Focus: bir (mağaza, alt kategori, fiyat segmenti) grubunun bütün stoklu option'ları kesilince
    (M001 ve OUT1'de Mont/orta: C1 ve C2) ikamenin gideceği yer yoktur, talep bütünüyle kalıcı kayıptır;
    ölçüt korunumu yine tutar."""
    def c12_degil(satirlar, sutun=2):
        return [s for s in _c1_degil(satirlar, sutun) if not str(s[sutun]).startswith("C2")]

    gercek = c12_degil(GERCEK_SATIRLARI) + [(t, m, u, d, 0, 0) for t, m, u, d, _, _ in C1_KESIK_GERCEK] + [
        ("2025-03-10", "OUT1", "C2-M", 7, 0, 0)]
    k = kosu(satis_=c12_degil(SATIS_SATIRLARI), stok_=c12_degil(STOK_SATIRLARI),
             depo_=c12_degil(DEPO_SATIRLARI, 1), sevk_=c12_degil(SEVK_SATIRLARI, 4),
             siparis_=c12_degil(SIPARIS_SATIRLARI), gercek_=gercek,
             meta={"ilk_alim_carpani": "oyuncak", "kesilen": ["C1", "C2"]})
    t = olcutler.teshis(k, lumoda(), {"C1", "C2"}, "AW24", w=object())
    assert t["ikameyle_gecen"] == 0
    assert t["kalici_kayip"] == t["kesilen_gercek_talep"] == 19 + 7
    assert olcutler.korunum(k, lumoda(), {"C1", "C2"}, "AW24") == dict.fromkeys(KORUNUMLAR, True)


def test_kesilen_tablosu():
    t = olcutler.kesilen_tablosu(kes_c1(), {"C1"}, "AW24")
    assert t.to_dict("records") == [{"option_id": "C1", "talep": 19, "kendi_satis": 0, "ikameye_giden": 5,
                                     "kalici_kayip": 14}]


@pytest.mark.parametrize("kesilen", [{"X1"}, {"O1"}, {"B1"}, {"YOK"}])
def test_kesilen_kapsam_disi_hata(kesilen):
    with pytest.raises(ValueError):
        olcutler.korunum(kes_c1(), lumoda(), kesilen, "AW24")
    with pytest.raises(ValueError):
        olcutler.kesilen_tablosu(kes_c1(), kesilen, "AW24")


# ---------------------------------------------------------------------------
# Korunum
# ---------------------------------------------------------------------------


def test_korunum_temiz():
    assert olcutler.korunum(kes_c1(), lumoda(), {"C1"}, "AW24") == dict.fromkeys(KORUNUMLAR, True)
    assert olcutler.korunum(lumoda(), lumoda(), set(), "AW24") == dict.fromkeys(KORUNUMLAR, True)


def _bozuk_katki():
    k = olcutler.katki(kes_c1(), "AW24")
    k["oteki"] = {**k["oteki"], "katki": k["oteki"]["katki"] + 1.0}
    return k


# ad → (False beklenen korunumlar, bozma); öteki korunumlar True kalır
BOZUKLAR = {
    "sevkiyat": ("kesilen_bos", dict(sevk_=_c1_degil(SEVK_SATIRLARI, 4) + [
        ("2024-11-04", "2024-11-06", "M001", "OUT1", "C1-S", 2, "elle_transfer")])),
    "stok": ("kesilen_bos", dict(stok_=_c1_degil(STOK_SATIRLARI) + [("2024-11-04", "M001", "C1-M", 1)])),
    "depo": ("kesilen_bos", dict(depo_=_c1_degil(DEPO_SATIRLARI, 1) + [("2024-11-04", "C1-M", 3)])),
    "satis": ("kesilen_bos kalan_dengesi", dict(satis_=_c1_degil(SATIS_SATIRLARI) + [("2024-11-04", "ONL", "C1-S", 1, 250.0)])),
    "siparis": ("kesilen_bos kalan_dengesi", dict(siparis_=_c1_degil(SIPARIS_SATIRLARI, 2) + [
        ("S8", "rpt", "C1", "C1-S", "T01", "2024-10-07", "2024-11-04", "2024-11-04", 20)])),
    "kendi_satis": ("talep_dengesi", dict(gercek_=_c1_degil(GERCEK_SATIRLARI) + C1_KESIK_GERCEK + [
        ("2024-09-10", "M001", "C1-S", 2, 1, 0)])),
    "denge": ("talep_dengesi", "denge"),
    "oteki_sezon": ("oteki_sezon_alimi_ayni", dict(siparis_=[
        s[:-1] + (71,) if s[2] == "X1" else s for s in _c1_degil(SIPARIS_SATIRLARI, 2)])),
    "oteki_line": ("oteki_sezon_alimi_ayni", dict(siparis_=[
        s for s in _c1_degil(SIPARIS_SATIRLARI, 2) if s[2] != "O1"])),
    "kalan_azalir": ("kalan_alimi_azalmaz kalan_dengesi", dict(siparis_=[
        s[:-1] + (190,) if s[2] == "C2" and s[1] == "ilk" else s for s in _c1_degil(SIPARIS_SATIRLARI, 2)])),
    "katki": ("katki_parcalari_toplami", "katki"),
    # Ruling R16: kesilen option'a markdown uygulanmaz (fiyat satırı durur, oranı 0)
    "indirim": ("kesilen_indirimsiz", dict(fiyat_=FIYAT_SATIRLARI + [("2024-12-02", "C1", "normal", 0.3)])),
    "indirim_online": ("kesilen_indirimsiz", dict(fiyat_=FIYAT_SATIRLARI + [("2025-01-06", "C1", "online", 0.1)])),
    # Pencere sonunda kapanan outlet hücresinin devri okunmazsa kalan eksik kalır (TAM'da kalanın neredeyse hepsi)
    "devir_okunmaz": ("kalan_dengesi", dict(sevk_=[s for s in _c1_degil(SEVK_SATIRLARI, 4) if s[-1] != "stok_devri"])),
}


@pytest.mark.parametrize("ad", list(BOZUKLAR))
def test_korunum_bozulunca_yakalanir(ad):
    beklenen, bozma = BOZUKLAR[ad]
    katki_k = None
    if bozma == "katki":
        k, katki_k = kes_c1(), _bozuk_katki()
    elif bozma == "denge":
        k = kes_c1()
        g = k.gercek.copy()
        i = g.index[g["urun_id"] == "C1-S"][0]
        g.loc[i, "kalici_kayip"] -= 1                  # talep ≠ ikameye giden + kalıcı kayıp
        k.gercek = g
    else:
        k = kes_c1(**bozma)
    sonuc = olcutler.korunum(k, lumoda(), {"C1"}, "AW24", katki_k=katki_k)
    assert sonuc == {a: a not in beklenen.split() for a in KORUNUMLAR}, sonuc


# ---------------------------------------------------------------------------
# Artış (istenen ↔ verilen; Ruling R1, R3)
# ---------------------------------------------------------------------------


def test_artis_istenen_ve_verilen():
    """Lumoda ilk alımı C2 200, C3 55. Çarpan C2 1,5 → 300 (+100), C3 1,3 → 71,5 → 80 (+25; çekirdeğin 10'a yukarı
    yuvarlaması). Kol koşusunda kapasite C2'yi 260'ta kırpmış: verilen 60 + 25."""
    sp = [s[:-1] + (260,) if s[2] == "C2" and s[1] == "ilk" else
          s[:-1] + (80,) if s[2] == "C3" and s[1] == "ilk" else s for s in _c1_degil(SIPARIS_SATIRLARI, 2)]
    a = olcutler.artis(kes_c1(siparis_=sp), lumoda(), {"C1": 0.0, "C2": 1.5, "C3": 1.3}, "AW24")
    assert a == {"artan_option": 2, "istenen_ek_adet": 125, "verilen_ek_adet": 85, "kirpilan_option": 1}


def test_artis_kesmeyen_kol():
    assert olcutler.artis(lumoda(), lumoda(), {}, "AW24") == {
        "artan_option": 0, "istenen_ek_adet": 0, "verilen_ek_adet": 0, "kirpilan_option": 0}


def test_artis_kapsam_disi_hata():
    with pytest.raises(ValueError):
        olcutler.artis(lumoda(), lumoda(), {"X1": 1.2}, "AW24")


# ---------------------------------------------------------------------------
# Bedel ve geçiş hatası
# ---------------------------------------------------------------------------


def test_bedel_medyan_ve_onde_yol():
    b = olcutler.bedel({0: 10.0, 1: -5.0, 2: 3.0, 3: 0.0, 4: 7.5})
    assert b == {"medyan": 3.0, "onde_yol": 3, "yollar": 5}
    assert olcutler.bedel({0: -1.0, 1: -3.0}) == {"medyan": -2.0, "onde_yol": 0, "yollar": 2}
    with pytest.raises(ValueError):
        olcutler.bedel({})
    with pytest.raises(ValueError):
        olcutler.bedel({0: math.nan})


def test_gecis_hatasi():
    kestirim = pd.DataFrame({"alt_kategori": ["Mont", "Kazak"], "pay": [0.10, 0.12],
                             "olay_sayisi": [250, 40], "kaynak": ["alt_kategori", "zincir"]})
    h = olcutler.gecis_hatasi(kestirim, hakem.gercek_pay())
    assert list(h.columns) == ["alt_kategori", "kestirim", "gercek", "fark", "kaynak"]
    assert h["alt_kategori"].tolist() == ["Kazak", "Mont"]
    assert h["gercek"].tolist() == [0.25, 0.20]
    assert h["fark"].tolist() == pytest.approx([0.12 - 0.25, 0.10 - 0.20])
    assert h["kaynak"].tolist() == ["zincir", "alt_kategori"]
    eksik = kestirim.assign(alt_kategori=["Mont", "Yok"])
    with pytest.raises(ValueError):
        olcutler.gecis_hatasi(eksik, hakem.gercek_pay())
    assert set(gecis.SUTUNLAR) <= set(kestirim.columns)


# ---------------------------------------------------------------------------
# KÜÇÜK dünya: tek option kesen koşu
# ---------------------------------------------------------------------------


def test_kucuk_kesme_olcutleri(kes, lumoda, kesilen, w):
    _, oid = kesilen
    kume = {oid}
    assert olcutler.korunum(kes, lumoda, kume, "AW24") == dict.fromkeys(KORUNUMLAR, True)
    t = olcutler.teshis(kes, lumoda, kume, "AW24", w=w)
    assert t["kesilen_sayi"] == 1 and t["kesilen_gercek_talep"] > 0
    assert t["ikameyle_gecen"] + t["kalici_kayip"] == t["kesilen_gercek_talep"]
    assert t["ikameyle_gecen"] > 0
    assert t["kesilen_gercek_talep_lumoda"] == hakem.gercek_talep(lumoda, "AW24")[oid]
    assert t["markdown_tl"] >= 0 and 0 < t["bulunabilirlik"] < t["bulunabilirlik_kalan"] <= 100
    kl, kk = olcutler.katki(lumoda, "AW24"), olcutler.katki(kes, "AW24")
    for x in (kl, kk):
        assert x["katki"] == pytest.approx(x["oyun_sezonu"]["katki"] + x["oteki"]["katki"])
        assert x["kalan_alis"] > 0
    assert olcutler.artis(kes, lumoda, {oid: 0.0}, "AW24")["artan_option"] == 0
    print(f"\nKÜÇÜK AW24 tek kesme: katkı farkı {kk['katki'] - kl['katki']:,.0f} TL; teşhis {t}")

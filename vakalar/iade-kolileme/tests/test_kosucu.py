"""Koşucu: anahtarlar, eski koşunun reddi, sürdürme, kalibrasyonun gördüğü günler, uçtan uca küçük koşu. Oyuncak veri,
süreç havuzsuz."""

import dataclasses
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from iade_opt import isler, kosucu, olcu, secim, yerlesim_y2
from iade_opt import sabitler as s
from iade_opt.kollar import KOLLAR
from oyuncak import GUNLER, SINIR, URUN
from toplama_opt import kosucu as tk

KISA = {"kal": ("2023-08-16", "2023-08-20"), "manset": ("2023-08-21", "2023-08-25")}
MERDIVEN = ("I0", "I1", "I2", "I3", "I4")
BUYUK = ("I0_buyuk", "I1_buyuk", "I2_buyuk", "I3_buyuk", "I4_buyuk")
YAN_CIKTI = Path("C:/Claude/perakendeanalitigi/vakalar/depo-yerlesimi/cikti")


@pytest.fixture
def kur(oyuncak, tmp_path):
    def yeni(veri=oyuncak, dizin=tmp_path, **ek):
        return kosucu.Kosucu(dizin, **dict(isci=0, oku=lambda: veri, y2=_karistir, yayim=None, veri_kimligi="x", adlar=_adlar,
                                           pencereler=KISA) | ek)
    return yeni


def _adlar():
    return pd.DataFrame({"alt_kategori": "Tişört"}, index=URUN)


def _karistir(veri_yok=None):
    """Yan vakanın yerine: pencereden önceki günden başlayan, gözleri karışık diziliş."""
    from oyuncak import oyuncak_veri
    y = oyuncak_veri().tablolar["yerlesim"]
    y2 = y[y.gecerli_bas == SINIR]
    y2 = y2.assign(lokasyon_id=np.random.default_rng(5).permutation(y2.lokasyon_id.to_numpy(object)))
    onceki = y[y.gecerli_bas < SINIR].assign(gecerli_bas=SINIR - pd.Timedelta(1, "D"))
    return pd.concat([onceki, y2], ignore_index=True), {"w": 2}


def _dosyalar(k):
    return {y.relative_to(k.dizin).as_posix(): y.stat().st_mtime_ns for y in k.dizin.rglob("*.json")}


# --- Anahtarlar ----------------------------------------------------------------------------------
def test_anahtar_kodla_degisir(monkeypatch):
    """Kol kodu, ölçü, motor ya da veri değişince ölçüm eskir; koşucu ve seçim yalnız `cikti/*.json`'ları eskitir."""
    a = kosucu.anahtarlar("x")
    assert kosucu.anahtarlar("x") == a and all(kosucu.anahtarlar("y")[ad] != a[ad] for ad in a)
    asil = tk._kaynak

    def degisen(ad):
        monkeypatch.setattr(tk, "_kaynak", lambda m: asil(m) + (b"#" if m.__name__ == ad else b""))
        return {k for k, v in kosucu.anahtarlar("x").items() if v != a[k]}

    for m in (*s.KOL_MODULLERI, "olcu"):
        if m == "sabitler":
            continue
        assert degisen(f"iade_opt.{m}") == {"olcum", "hikaye", "kalibrasyon", "kosu"}, m
    # ölçülecek girdiyi ve Y2'nin dosyasını hazırlayan işler
    assert degisen("iade_opt.isler") == set(a)
    for m in ("iade", "gizli", "depo", "sabitler", "fizik"):
        assert degisen(f"perakende_veri.lojistik.{m}") >= {"olcum", "hikaye", "kalibrasyon", "kosu"}, m
    for m in ("kosucu", "secim"):
        assert degisen(f"iade_opt.{m}") == {"kalibrasyon", "kosu"}, m
    for ad in ("iade_opt.yerlesim_y2", "yerlesim_opt.kollar", "yerlesim_opt.beklenen", "yerlesim_opt.kosucu", "toplama_opt.girdi", "toplama_opt.olcu"):
        assert degisen(ad) == {"y2", "hikaye", "kosu"}, ad
    assert degisen("iade_opt.hikaye") == {"hikaye", "kosu"}
    # Y2 manşet penceresi için kurulur: pencere `sabitler`'dedir
    assert degisen("iade_opt.sabitler") == set(a)


def test_eski_kosu_reddedilir(kur, monkeypatch):
    k = kur()
    with pytest.raises(FileNotFoundError, match="kalibre"):
        kosucu.blok_manset(k)
    kosucu.blok_kalibre(k)
    with pytest.raises(ValueError, match="kalibre.*yeniden"):
        kosucu.blok_manset(kur(veri_kimligi="başka veri"))
    asil = tk._kaynak
    monkeypatch.setattr(tk, "_kaynak", lambda m: asil(m) + (b"#" if m.__name__ == "iade_opt.secim" else b""))
    with pytest.raises(ValueError, match="kalibre.*yeniden"):
        kosucu.blok_manset(kur())


def test_girdi_kodu_degisince_eski_olcum_okunmaz(kur, tmp_path, monkeypatch):
    """Ölçülecek günleri hazırlayan kod değişince (son gün düşer) aynı dizinde koşulan kalibrasyon, temiz dizindekiyle
    aynıdır: saklanan ölçüm yeniden kullanılmaz."""
    def kos(ad):
        kosucu.blok_kalibre(k := kur(dizin=tmp_path / ad))
        return (k.dizin / "kalibrasyon.json").read_bytes()

    ilk, asil_girdi, asil_kaynak = kos("a"), isler._girdi, tk._kaynak

    def yeni(*x):
        veri, g, gunler = asil_girdi(*x)
        return veri, g, gunler[:-1]

    monkeypatch.setattr(isler, "_girdi", yeni)
    monkeypatch.setattr(tk, "_kaynak", lambda m: asil_kaynak(m) + (b"#" if m.__name__ == "iade_opt.isler" else b""))
    assert kos("a") == kos("temiz") != ilk


def test_kosu_surerken_kod_degisirse_durur(kur, monkeypatch):
    k = kur()
    asil = tk._kaynak
    monkeypatch.setattr(tk, "_kaynak", lambda m: asil(m) + (b"#" if m.__name__ == "iade_opt.doldur" else b""))
    with pytest.raises(RuntimeError, match="değişti"):
        kosucu.blok_kalibre(k)
    assert not (k.dizin / "olcum").exists()


# --- Önbellek -------------------------------------------------------------------------------------
def test_yarida_kalan_surer(kur, monkeypatch):
    """Üçüncü ölçümde öldürülen koşu ilk ikisini saklar; aynı komut yalnız eksikleri ölçer, sonuç aynıdır."""
    asil, olculen = olcu.olc, []

    def sayan(kol, veri, g, K, gunler):
        if len(olculen) == 2 and not k.surer:
            raise KeyboardInterrupt
        olculen.append((kol.ad, K))
        return asil(kol, veri, g, K, gunler)

    monkeypatch.setattr(olcu, "olc", sayan)
    k = kur()
    k.surer = False
    with pytest.raises(KeyboardInterrupt):
        kosucu.blok_kalibre(k)
    ilk = _dosyalar(k)
    assert len(ilk) == 2 and not (k.dizin / "kalibrasyon.json").exists()
    (k.dizin / "olcum" / "yarim.json.123.tmp").write_text("{")  # yarım yazılmış geçici dosya okunmaz

    k = kur()
    k.surer = True
    kosucu.blok_kalibre(k)
    assert len(olculen) == len(set(olculen)) == 4 + len(s.K_IZGARA) + len(BUYUK)
    assert {y: z for y, z in _dosyalar(k).items() if y in ilk} == ilk
    olculen.clear()
    onceki = (k.dizin / "kalibrasyon.json").read_bytes()
    kosucu.blok_kalibre(kur())
    assert not olculen and (k.dizin / "kalibrasyon.json").read_bytes() == onceki


# --- Pencereler --------------------------------------------------------------------------------------
def test_kalibrasyon_manseti_goremez(kur, oyuncak, tmp_path, monkeypatch):
    """Manşet döneminin iadeleri değişince ya da hiç olmayınca kalibrasyon aynı kalır; kollara o günler hiç verilmez."""
    gelis = oyuncak.tablolar["iade_gelis"]
    son, gorulen, asil = pd.Timestamp(KISA["kal"][1]), [], olcu.olc

    def bakan(kol, veri, g, K, gunler):
        gorulen.append(max(veri.tablolar["iade_gelis"].tarih.max(), g.iade.tarih.max(), gunler.max()))
        return asil(kol, veri, g, K, gunler)

    monkeypatch.setattr(olcu, "olc", bakan)
    degisik = gelis.assign(adet=np.where(gelis.tarih > son, 1, gelis.adet))
    cikti = []
    for i, t in enumerate((gelis, degisik, gelis[gelis.tarih <= son])):
        k = kur(dataclasses.replace(oyuncak, tablolar=oyuncak.tablolar | {"iade_gelis": t}), tmp_path / str(i))
        kosucu.blok_kalibre(k)
        cikti.append((k.dizin / "kalibrasyon.json").read_bytes())
    assert cikti[0] == cikti[1] == cikti[2]
    assert max(gorulen) == son
    assert {y.parent.parent.name for y in tmp_path.glob("0/olcum/*/*/*/*.json")} == {"kal"}


def test_buyuk_koli_secime_girmez(kur, tmp_path, monkeypatch):
    """Büyük koli kontrolleri kalibrasyonda seçilen K ile ölçülür ve yazılır; saatleri sıfıra inse de K, manşet kol ve
    adayların toplamları aynı kalır."""
    kosucu.blok_kalibre(a := kur(dizin=tmp_path / "a"))
    asil = olcu.olc

    def bedava(kol, *x):
        o = asil(kol, *x)
        return dataclasses.replace(o, isleme_saat=0.0, kapama_saat=0.0, yurume_saat=0.0, koli=0, ayirma_adet=0, arama_adet=0) if kol.ad in BUYUK else o

    monkeypatch.setattr(olcu, "olc", bedava)
    kosucu.blok_kalibre(b := kur(dizin=tmp_path / "b"))
    x, y = a.kalibrasyon(), b.kalibrasyon()
    assert set(x["kontrol"]) == set(x["kontrol_toplam"]) == set(BUYUK) and set(y["kontrol_toplam"].values()) == {0.0}
    assert {ad: d for ad, d in x.items() if not ad.startswith("kontrol")} == {ad: d for ad, d in y.items() if not ad.startswith("kontrol")}
    assert set(x["toplam"]) == set(MERDIVEN)
    K = x["secilen"]["K"]
    assert [d.stem for d in a.dizin.rglob("I4_buyuk*.json")] == [f"I4_buyuk_K{K}"]


def test_tam_haftalar():
    """Yalnız yedi günü de pencerede olan haftalar; manşetin son haftası bir gündür."""
    h = kosucu.tam_haftalar(s.MANSET)
    assert (len(h), h[0], h[-1]) == (104, "2024-01-01", "2025-12-22")
    assert kosucu.tam_haftalar(("2023-08-16", "2023-08-25")) == []
    assert kosucu.tam_haftalar(("2023-08-16", "2023-08-27")) == ["2023-08-21"]


# --- Uçtan uca ------------------------------------------------------------------------------------------
def test_kucuk_kosu(kur, oyuncak):
    k = kur()
    for blok in ("kalibre", "manset", "yerlesim", "olc"):
        kosucu.BLOKLAR[blok](k)
    d = json.loads((k.dizin / "kosu.json").read_text(encoding="utf-8"))
    kal = d["kalibrasyon"]
    K = kal["secilen"]["K"]
    assert K == secim.k_sec({int(x): t for x, t in kal["K_toplam"].items()})
    assert kal["secilen"]["kol"] == secim.kol_sec(kal["toplam"])
    assert set(kal["K_toplam"]) == set(kal["K_artan_toplam"]) == {str(x) for x in s.K_IZGARA}
    assert set(d["kollar"]) == set(KOLLAR) and list(d["K"]) == [str(x) for x in (*s.K_IZGARA, *s.K_DUYARLILIK)]
    assert d["K"][str(K)] == d["kollar"]["I4"]

    # saklanan ölçüm, doğrudan ölçümle aynı
    veri, g, gunler = isler._girdi(k.oku, KISA["manset"], None)
    assert olcu.Olcum(**d["kollar"]["ikisi"]) == olcu.olc(KOLLAR["ikisi"], veri, g, K, gunler)
    o = {ad: olcu.Olcum(**x) for ad, x in d["kollar"].items()}
    assert d["toplam"] == {ad: pytest.approx(olcu.toplam(o[ad])) for ad in KOLLAR if ad != "sirali"}
    assert (d["berabere"]["berabere"], d["berabere"]["nedenler"]) == secim.berabere(o)
    assert d["isleme_yollar"]["0"] == pytest.approx(o["I0"].isleme_saat, rel=1e-12) and len(d["isleme_yollar"]) == 5

    assert set(d["hikaye"]) == {"kesif", "sahne", "demo", "ozet"} and d["hikaye"]["ozet"]["I4"]["koli_sayisi"] == o["I4"].koli

    # başka yerleşim: koliler ve ayıklama aynı iadelerden, yürüyüş başka
    assert set(d["y2"]["kollar"]) == {*MERDIVEN, *BUYUK}
    assert d["bulma_basabas"] == {ad: {b: olcu.bulma_basabas(x["I2_buyuk"], x[b]) for b in ("I1", "I2", "I3", "I4", "I4_gun", "I4_buyuk") if b in x} for ad, x in (
        ("kal", {ad: olcu.Olcum(**x) for ad, x in (kal["kollar"] | {"I4": kal["K"][str(K)]} | kal["kontrol"]).items()}), ("manset", o),
        ("y2", {ad: olcu.Olcum(**x) for ad, x in d["y2"]["kollar"].items()}))}
    y = {ad: olcu.Olcum(**x) for ad, x in d["y2"]["kollar"].items()}
    assert (y["I0"].koli, y["I0"].adet) == (o["I0"].koli, o["I0"].adet) and y["I0"].km != o["I0"].km
    assert set(d["y2"]["K"]) == {str(s.K_Y2)}
    if K != s.K_Y2:
        assert d["y2"]["K"][str(s.K_Y2)] != d["y2"]["kollar"]["I4"]
    assert y["I2"].isleme_saat == pytest.approx(o["I2"].isleme_saat, rel=1e-12)


def test_yayimlanan_tutmazsa_durur(kur):
    k = kur()
    kosucu.blok_kalibre(k)
    with pytest.raises(RuntimeError, match="yayımlanan"):
        kosucu.blok_manset(kur(yayim=lambda pencere: 1.0))
    olculen = {y.stem for y in k.dizin.glob("olcum/*/manset/*/*.json")}
    assert olculen == {"I0"}  # öbür kollar ölçülmez
    dogru = olcu.toplam(olcu.Olcum(**json.loads(next(k.dizin.glob("olcum/*/manset/*/I0.json")).read_text(encoding="utf-8"))))
    kosucu.blok_manset(kur(yayim=lambda pencere: dogru))


# --- Başka yerleşim ------------------------------------------------------------------------------------------
def test_y2_oncesi_lumoda(oyuncak):
    """Pencereden önceki günler Lumoda'nın gözündedir (İ0 ve İ1 verinin başından planlanır); sonrası yeni diziliş. Her gün
    her ürün tam bir gözde."""
    lumoda, (y2, _) = oyuncak.tablolar["yerlesim"], _karistir()
    d = yerlesim_y2.uzat(lumoda, y2)

    def gun(t, g):
        return t[(t.gecerli_bas <= g) & (g <= t.gecerli_bit)].set_index("urun_id").lokasyon_id.sort_index()

    for g in GUNLER:
        assert gun(d, g).index.is_unique
        pd.testing.assert_series_equal(gun(d, g), gun(lumoda if g < SINIR else y2, g))
    assert lumoda.gecerli_bit.min() == pd.Timestamp("2023-08-20")  # girdi değişmez


@pytest.mark.veri
def test_y2_yan_vakayla_ayni():
    """Baştan kurulan diziliş, Depo Yerlesimi'nin koşusundaki tabloyla aynıdır (kopyası varsa)."""
    from yerlesim_opt import dizilis
    kopya = list(YAN_CIKTI.glob("yerlesim/*/manset/Y2_a0.2-p0-h0.parquet"))
    if not kopya:
        pytest.skip("Depo Yerleşimi'nin koşusu yok")
    d, _ = yerlesim_y2.kur(s.MANSET)
    assert dizilis.ozet(d) in {dizilis.ozet(pd.read_parquet(y)) for y in kopya}

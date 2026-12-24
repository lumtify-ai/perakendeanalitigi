"""Ürün × gün satırları, beklenen satır ve hız penceresi; elle hesaplanan örneklerle."""

import numpy as np
import pandas as pd
import pytest
from oyuncak import GUNLER, ORTAK

from perakende_veri.lojistik.olc import LojistikVeri
from perakende_veri.lojistik.sabitler import PENCERE as KATMAN
from toplama_opt import olcu
from toplama_opt.girdi import is_gunu
from yerlesim_opt import beklenen as b
from yerlesim_opt import dizilis, gecmis, tasima, yan
from yerlesim_opt import sabitler as s

GUN = pd.Timedelta(1, "D")
VERI_BAS = pd.Timestamp("2023-01-02")
KARAR = pd.Timestamp("2023-08-21")  # Lumoda'nın dönem sınırı; bir önceki dönem 13 Şubat'ta başlar
SON = pd.Timestamp("2024-02-11")
ONCEKI = pd.Timestamp("2023-03-20")  # bir önceki dönemde bir lansman


def _gunluk(satirlar: dict, son="2024-03-31") -> gecmis.Gunluk:
    """Ürün -> {gün: satır} ya da (baş, son, günde satır)."""
    gunler = pd.date_range(VERI_BAS, son)
    m = np.zeros((len(satirlar), len(gunler)), np.int32)
    for i, x in enumerate(satirlar.values()):
        if isinstance(x, tuple):
            x = {g: x[2] for g in pd.date_range(*x[:2])}
        for g, n in x.items():
            m[i, (pd.Timestamp(g) - VERI_BAS).days] = n
    return gecmis.Gunluk(pd.Index(satirlar, dtype=object), gunler, m, m * 2.0)


def _urun(**x) -> pd.DataFrame:
    """Ürün -> (lansman, çıkış) ya da (lansman, çıkış, alt kategori, beden); lansmanı `None` olan devamlıdır."""
    satir = []
    for ad, (lansman, cikis, *hucre) in x.items():
        alt, beden = hucre or ("Bluz", "M")
        satir.append((ad, alt, "Kadın", beden, pd.Timestamp(lansman or "2022-07-04"), pd.Timestamp(cikis), lansman is None))
    return pd.DataFrame(satir, columns=gecmis.URUN_SUTUNLARI).astype({"lansman": "datetime64[ns]", "cikis": "datetime64[ns]"})


# --- Ürün × gün satırları --------------------------------------------------------------
def test_gunluk_satir_elle(oyuncak):
    """Satır ve hacim doğal toplama gününe yazılır (22:30 siparişi ertesi güne), mağaza ve online birlikte."""
    g = gecmis.gunluk_satir(oyuncak)
    e, st = oyuncak.tablolar["toplama_emri"], oyuncak.tablolar["toplama_satiri"]
    x = st.merge(e.assign(tarih=is_gunu(e, oyuncak.tablolar["vardiya"]))[["emir_id", "tarih"]], on="emir_id")
    x["hacim_dm3"] = x.adet * oyuncak.tablolar["urun_fizik"].set_index("urun_id").hacim_dm3.loc[x.urun_id].to_numpy()
    x = x.groupby(["urun_id", "tarih"], as_index=False).agg(satir=("adet", "size"), hacim_dm3=("hacim_dm3", "sum"))
    assert g.satir.sum() == len(st) and list(g.gunler) == list(pd.date_range(GUNLER[0], GUNLER[-1] + GUN))
    assert (g.satir[g.yer(x.urun_id), g.gunler.get_indexer(x.tarih)] == x.satir).all()
    h = g.gunluk_hacim()
    pd.testing.assert_frame_equal(h.sort_values(["urun_id", "tarih"], ignore_index=True), x[["urun_id", "tarih", "hacim_dm3"]])
    ilk = x.groupby("urun_id").tarih.min()
    pd.testing.assert_series_equal(g.satir_ilk_gun.sort_index(), ilk, check_names=False)


def test_gunluk_kategorik_ayni(oyuncak):
    """`pencere_oku`'nun kategorik sütunları aynı sonucu verir."""
    st = oyuncak.tablolar["toplama_satiri"].astype({"emir_id": "category", "urun_id": "category"})
    a, k = gecmis.gunluk_satir(oyuncak), gecmis.gunluk_satir(LojistikVeri({**oyuncak.tablolar, "toplama_satiri": st}))
    assert a.urun.equals(k.urun) and (a.satir == k.satir).all() and np.allclose(a.hacim, k.hacim)


def test_once_yalniz_onceki_gunler(oyuncak):
    g = gecmis.gunluk_satir(oyuncak)
    o = g.once(GUNLER[3])
    assert o.gunler[-1] == GUNLER[2] and o.satir.shape[1] == o.hacim.shape[1] == len(o.gunler) == 3
    assert (o.satir == g.satir[:, :3]).all() and o.urun.equals(g.urun)
    ilk = g.satir_ilk_gun
    pd.testing.assert_series_equal(o.satir_ilk_gun, ilk[ilk < GUNLER[3]])
    assert o.gunluk_hacim().tarih.max() == GUNLER[2]
    assert not len(g.once(GUNLER[0]).gunler) and g.once(GUNLER[0]).satir_ilk_gun.empty
    assert len(g.once(GUNLER[-1] + 30 * GUN).gunler) == len(g.gunler)


def test_gunluk_komsu_modullere_yeter(oyuncak):
    """`tasima.geceler` ve `yan.dolum`, `Gunluk`'un verdikleriyle çalışır."""
    g, lok = gecmis.gunluk_satir(oyuncak), oyuncak.tablolar["depo_lokasyon"]
    pencere = ("2023-08-18", "2023-08-23")
    d = dizilis.lumoda(oyuncak, pencere)
    lansman = pd.Series(pd.Timestamp("2022-07-04"), index=g.urun)
    assert len(tasima.geceler(d, pencere, g.satir_ilk_gun, lansman, lok)) == 1
    h = g.gunluk_hacim()
    assert yan.dolum(d, h[h.tarih.between(*pencere)], lok)["dolum"] >= 0
    assert ORTAK in g.satir_ilk_gun.index


def test_urunler():
    ham = pd.DataFrame({"urun_id": ["a", "b"], "alt_kategori": "Bluz", "cinsiyet": "Kadın", "beden": "M", "renk": "x",
                        "sezon_kodu": ["DEVAMLI", "SS23"], "lansman_tarihi": pd.to_datetime(["2022-07-04", "2023-02-13"]),
                        "cikis_tarihi": pd.to_datetime([None, "2023-08-28"])})
    u = gecmis.urunler(LojistikVeri({"urun": ham}))
    assert list(u.columns) == gecmis.URUN_SUTUNLARI and u.devamli.tolist() == [True, False]
    assert pd.isna(u.cikis[0]) and u.lansman[1] == pd.Timestamp("2023-02-13")


# --- Geçmişi olan ürün -------------------------------------------------------------------
def test_beklenen_duzgun_urun():
    """Günde 2 satır: 28 günde 56, hangi pencereyle olursa olsun."""
    g, u = _gunluk({"a": (VERI_BAS, "2024-03-31", 2)}), _urun(a=(None, None))
    for w in b.W_IZGARA:
        x = b.beklenen(g, u, ["a"], KARAR, KARAR + 27 * GUN, w)
        assert x.to_dict() == {"a": pytest.approx(56)}


def test_beklenen_hiz_penceresi():
    """Yalnız son `w` hafta sayılır; ürün pencereden yeniyse payda ilk satırından bu yanadır."""
    hizlanan = {**{g: 1 for g in pd.date_range(VERI_BAS, KARAR - 8 * GUN)}, **{g: 3 for g in pd.date_range(KARAR - 7 * GUN, KARAR - GUN)}}
    g = _gunluk({"hizlanan": hizlanan, "yeni": (KARAR - 20 * GUN, SON, 4), "on_dort": (KARAR - 14 * GUN, SON, 4)})
    u = _urun(hizlanan=(None, None), yeni=("2023-08-04", SON), on_dort=("2023-08-10", SON))
    hesap = lambda w: b.beklenen(g, u, g.urun, KARAR, KARAR + 9 * GUN, w).to_dict()  # noqa: E731
    assert hesap(1) == pytest.approx({"hizlanan": 30, "yeni": 40, "on_dort": 40})
    assert hesap(2) == pytest.approx({"hizlanan": 20, "yeni": 40, "on_dort": 40})
    assert hesap(8) == pytest.approx({"hizlanan": 10 * (49 + 21) / 56, "yeni": 40, "on_dort": 40})


# --- Kenarlar ------------------------------------------------------------------------------
def test_beklenen_kenarlar():
    """Hiçbiri NaN ya da eksi değildir; sıra istenen listeninkidir."""
    g = _gunluk({
        "satirsiz": {}, "cikan": (VERI_BAS, KARAR + 9 * GUN, 2), "cikmis": (VERI_BAS, KARAR - 3 * GUN, 2),
        "uzak": {}, "eski_satirsiz": {}, "seyrek": {KARAR - 5 * GUN: 7}, "bos_hucre": {},
        **{f"p{i}": (ONCEKI - 3 * GUN, KARAR, 1) for i in range(5)}})
    u = _urun(satirsiz=(None, None), cikan=("2022-10-31", KARAR + 9 * GUN), cikmis=("2022-10-31", KARAR - 3 * GUN),
              uzak=(SON + 4 * GUN, "2024-08-26"), eski_satirsiz=("2022-10-31", SON), seyrek=(None, None),
              bos_hucre=(KARAR, SON, "Şal", "STD"), **{f"p{i}": (ONCEKI, "2023-08-28") for i in range(5)})
    liste = ["uzak", "satirsiz", "cikan", "cikmis", "eski_satirsiz", "seyrek", "bos_hucre"]
    x = b.beklenen(g, u, liste, KARAR, SON, 4)
    assert list(x.index) == liste and np.isfinite(x).all() and (x >= 0).all()
    assert x[["uzak", "satirsiz", "cikmis", "eski_satirsiz"]].tolist() == [0, 0, 0, 0]
    assert x["cikan"] == pytest.approx(20)  # çıkış günü dahil 10 gün
    assert x["seyrek"] == pytest.approx(7 / 28 * 175)  # ilk satırı 5 gün önce ama ürün yeni değil: pencerenin tamamı
    assert x["bos_hucre"] == pytest.approx(175)  # kendi kategorisinden kimse yok: bütün yeni ürünler
    assert b.beklenen(g, u, [], KARAR, SON, 4).empty


def test_beklenen_gecmissiz_lansman():
    """Önceki dönemde lansman yoksa karardan önceki bütün lansmanlar; o da yoksa yeni ürün 0."""
    ocak = pd.Timestamp("2023-02-13")
    g = _gunluk({**{f"p{i}": ("2023-01-13", "2023-02-20", 2) for i in range(5)}, "y": {}})
    u = _urun(**{f"p{i}": ("2023-01-16", "2023-08-28") for i in range(5)}, y=(ocak, "2023-08-28"))
    assert b.beklenen(g, u, ["y"], ocak, ocak + 6 * GUN, 4)["y"] == pytest.approx(14)
    assert b.beklenen(g, u[u.urun_id == "y"], ["y"], ocak, ocak + 6 * GUN, 4)["y"] == 0
    assert b.beklenen(g, u, ["y"], VERI_BAS, SON, 4)["y"] == 0  # verinin ilk günü: hiç geçmiş yok


def test_beklenen_yanlis_girdi_hata():
    g, u = _gunluk({"a": {}}, son="2023-08-10"), _urun(a=(None, None))
    with pytest.raises(ValueError, match="karar gününden önce bitiyor"):
        b.beklenen(g, u, ["a"], KARAR, SON, 4)
    with pytest.raises(ValueError, match="bilinmeyen ürün"):
        b.beklenen(g, u, ["a", "yok"], "2023-08-01", SON, 4)
    with pytest.raises(ValueError, match="ters ufuk"):
        b.beklenen(g, u, ["a"], "2023-08-01", "2023-07-31", 4)


# --- Yeni ürün profili -----------------------------------------------------------------------
def _lansmanlar(n, gun=ONCEKI, ilk=10, sonra=1):
    """`n` ürün: lansmandan 3 gün önce `ilk` satır, lansmandan başlayarak günde `sonra`."""
    return [{gun - 3 * GUN: ilk, **{g: sonra for g in pd.date_range(gun, KARAR + 7 * GUN)}} for _ in range(n)]


def test_profil_uc_gun_once():
    """Profil −3. günden başlar: lansmanı ufkun hemen ardında olan ürün yalnız ilk dağıtımını, ufkun içinde olan
    ikisini de alır; karardan önce geçen yaşlar sayılmaz."""
    gun = KARAR + 21 * GUN
    g = _gunluk({**{f"p{i}": x for i, x in enumerate(_lansmanlar(5))}, "a": {}, "c": {}, "d": {}, "e": {}})
    u = _urun(**{f"p{i}": (ONCEKI, "2023-08-28") for i in range(5)}, a=(gun + 10 * GUN, SON),
              c=(gun + 4 * GUN, SON), d=(gun - 2 * GUN, SON), e=(gun + 13 * GUN, SON))
    x = b.beklenen(g, u, ["a", "c", "d", "e"], gun, gun + 9 * GUN, 4)
    assert x.to_dict() == pytest.approx({"a": 10, "c": 16, "d": 10, "e": 0})


def test_profil_hucresi():
    """Hücre alt kategori ve bedendir; 5'ten az ürün varsa alt kategori, o da azsa bütün yeni ürünler."""
    kurulum = {"m": (5, 1, "Bluz", "M"), "s": (4, 6, "Bluz", "S"), "j": (4, 20, "Jean", "M")}
    satir, urun = {}, {}
    for ad, (n, hiz, *hucre) in kurulum.items():
        for i in range(n):
            satir[f"{ad}{i}"], urun[f"{ad}{i}"] = (ONCEKI, KARAR, hiz), (ONCEKI, "2023-08-28", *hucre)
    for ad, hucre in {"BM": ("Bluz", "M"), "BS": ("Bluz", "S"), "BX": ("Bluz", "XL"), "JM": ("Jean", "M")}.items():
        satir[ad], urun[ad] = {}, (KARAR, SON, *hucre)
    x = b.beklenen(_gunluk(satir), _urun(**urun), ["BM", "BS", "BX", "JM"], KARAR, KARAR + 9 * GUN, 4)
    bluz, hepsi = (5 * 1 + 4 * 6) / 9, (5 * 1 + 4 * 6 + 4 * 20) / 13
    assert x.to_dict() == pytest.approx({"BM": 10, "BS": 10 * bluz, "BX": 10 * bluz, "JM": 10 * hepsi})


def test_profil_paydasi_gorulebilen_gunler():
    """Bir yaşın ortalaması yalnız o yaşı karardan önce ve çıkışından önce yaşamış ürünler üzerindendir. Hiç
    görülmemiş son yaşlar, görülen son yedi yaşın ortalamasını alır."""
    # erken: yaş 0..19 görülür, günde 1. gec: yaş 0..9 görülür, günde 3. cikan: yaş 0..4, sonra çıkar, günde 5.
    erken, gec = KARAR - 20 * GUN, KARAR - 10 * GUN
    satir = {**{f"e{i}": (erken, SON, 1) for i in range(2)}, **{f"g{i}": (gec, SON, 3) for i in range(2)},
             "k": (erken, erken + 4 * GUN, 5), "y": {}}
    u = _urun(**{f"e{i}": (erken, SON) for i in range(2)}, **{f"g{i}": (gec, SON) for i in range(2)},
              k=(erken, erken + 4 * GUN), y=(KARAR, SON))
    hesap = lambda n: b.beklenen(_gunluk(satir), u, ["y"], KARAR, KARAR + (n - 1) * GUN, 4)["y"]  # noqa: E731
    assert hesap(5) == pytest.approx(5 * 13 / 5)
    assert hesap(10) == pytest.approx(13 + 5 * 8 / 4)
    assert hesap(20) == pytest.approx(23 + 10)
    assert hesap(30) == pytest.approx(33 + 10)


def test_profil_yalniz_onceki_donem():
    """Daha eski dönemin ve kararın içinde olduğu dönemin lansmanları profile girmez."""
    gun = pd.Timestamp("2024-01-01")
    satir = {**{f"o{i}": (ONCEKI, "2023-08-28", 2) for i in range(5)}, **{f"s{i}": ("2023-09-25", SON, 50) for i in range(5)},
             **{f"e{i}": ("2023-01-16", "2023-08-01", 90) for i in range(5)}, "y": {}}
    u = _urun(**{f"o{i}": (ONCEKI, "2023-08-28") for i in range(5)}, **{f"s{i}": ("2023-09-25", "2024-02-26") for i in range(5)},
              **{f"e{i}": ("2023-01-16", "2023-08-01") for i in range(5)}, y=(gun, "2024-02-26"))
    assert b.beklenen(_gunluk(satir), u, ["y"], gun, gun + 9 * GUN, 4)["y"] == pytest.approx(20)


def test_devamli_profile_girmez():
    """Devamlı ürün, lansmanı önceki döneme düşse bile, ne profile girer ne profille kestirilir."""
    satir = {**{f"p{i}": (ONCEKI, KARAR, 1) for i in range(5)}, "dev": (ONCEKI, KARAR, 500), "dev_yeni": {}, "y": {}}
    u = _urun(**{f"p{i}": (ONCEKI, "2023-08-28") for i in range(5)}, dev=(ONCEKI, None), dev_yeni=(KARAR, None), y=(KARAR, SON))
    u["devamli"] = u.urun_id.str.startswith("dev")
    x = b.beklenen(_gunluk(satir), u, ["y", "dev_yeni"], KARAR, KARAR + 9 * GUN, 4)
    assert x.to_dict() == pytest.approx({"y": 10, "dev_yeni": 0})


# --- Geleceği görmeme --------------------------------------------------------------------------
@pytest.mark.parametrize("gun", ["2023-08-21", "2023-10-02", "2024-01-01", "2024-02-12"])
def test_beklenen_gelecegi_gormez(gun):
    """Karar gününün ve sonrasının satırları değişince kestirim aynı kalır; bir önceki gününki değişince değişir."""
    r, gun = np.random.default_rng(8), pd.Timestamp(gun)
    lansman = pd.to_datetime(["2023-02-13", "2023-04-24", "2023-08-21", "2023-09-25", "2024-02-12"])
    u = _urun(**{f"u{i}": (lansman[i % 5], lansman[i % 5] + 190 * GUN, "Bluz", "SML"[i % 3]) for i in range(60)},
              **{f"d{i}": (None, None) for i in range(10)})
    g = _gunluk(dict.fromkeys(u.urun_id, {}))
    m = r.poisson(1.5, g.satir.shape).astype(np.int32)
    m[(g.gunler.to_numpy()[None, :] < (u.lansman - 3 * GUN).to_numpy()[:, None])] = 0
    k = (gun - VERI_BAS).days

    def hesap(m):
        g2 = gecmis.Gunluk(g.urun, g.gunler, m, m * 1.0)
        a, c = (b.beklenen(x, u, u.urun_id, gun, gun + 40 * GUN, 4) for x in (g2, g2.once(gun)))
        pd.testing.assert_series_equal(a, c)
        return a

    gelecek, dun = m.copy(), m.copy()
    gelecek[:, k:] = r.integers(0, 99, gelecek[:, k:].shape)
    dun[:, k - 1] += 9
    pd.testing.assert_series_equal(hesap(m), hesap(gelecek))
    assert (hesap(m) != hesap(dun)).any()


# --- Hız penceresi --------------------------------------------------------------------------------
def test_w_sec_elle():
    """Tek pazartesilik pencere, iki ürün, elle: `a` son haftada 2'ye çıkar ve öyle kalır; `c` son hafta 0, sonra 1."""
    bas = pd.Timestamp("2023-09-04")
    a = {**{g: 1 for g in pd.date_range(VERI_BAS, bas - 8 * GUN)}, **{g: 2 for g in pd.date_range(bas - 7 * GUN, SON)}}
    c = {g: 1 for g in pd.date_range(VERI_BAS, SON) if not bas - 7 * GUN <= g < bas}
    g = _gunluk({"a": a, "c": c, "yeni": (bas - 5 * GUN, SON, 40)})
    u = _urun(a=(None, None), c=(None, None), yeni=(bas - 2 * GUN, SON))
    w, t = b.w_sec(g, u, (bas, bas + 27 * GUN))
    # gerçek 56 + 28 = 84. w = 1: a 56, c 0. w = 2: a 42, c 14. w = 4: a 35, c 21. `yeni`nin geçmişi yoktur
    assert t.w.tolist() == list(b.W_IZGARA) and t.pazartesi.tolist() == [1] * 5 and (t.gercek == 84).all()
    assert t.mutlak[:3].tolist() == pytest.approx([28, 28, 28]) and t.hata.tolist() == pytest.approx((t.mutlak / 84).tolist())
    assert w == 1  # eşitlikte küçük olan


def test_w_sec_pazartesiler_ve_pencere():
    """Sonraki 28 günü pencereye sığan pazartesiler; pencereden sonraki satırlar okunmaz. Salınan ürün uzun pencere ister."""
    r = np.random.default_rng(3)
    gunler = pd.date_range(VERI_BAS, "2024-03-31")
    satir = {f"u{i}": dict(zip(gunler, r.poisson(1, len(gunler)))) for i in range(30)}
    g, u = _gunluk(satir), _urun(**{ad: (None, None) for ad in satir})
    w, t = b.w_sec(g, u, s.KAL)
    assert (t.pazartesi == 16).all() and w == 13 == t.w[t.hata.idxmin()]
    m = g.satir.copy()
    m[:, g.gunler > s.KAL[1]] = 77
    w2, t2 = b.w_sec(gecmis.Gunluk(g.urun, g.gunler, m, m * 1.0), u, s.KAL)
    assert w2 == w
    pd.testing.assert_frame_equal(t, t2)
    with pytest.raises(ValueError, match="pencereyi kapsamıyor"):
        b.w_sec(g.once("2023-12-20"), u, s.KAL)


# --- Yayımlanan katman -----------------------------------------------------------------------------
@pytest.mark.veri
def test_w_kalibrasyon():
    """Kalibrasyon penceresinin seçtiği W ve yayımlanan ürün tablosu."""
    g = gecmis.gunluk_satir(olcu.pencere_oku(KATMAN[0], s.KAL[1]))
    u = gecmis.urunler(LojistikVeri({"urun": gecmis.urun_oku()}))
    assert g.gunler[0] == VERI_BAS and u.devamli.sum() == 568 and u.cikis.isna().equals(u.devamli)
    assert g.urun.isin(u.urun_id).all()
    w, t = b.w_sec(g, u)
    print(t)
    assert w == 2 and t.gercek[0] > 1_000_000 and t.hata.idxmin() == 1

"""Vakanın ölçüsü: toplam saat, yol başına fark, manşet kolu, başabaş, tahmin hatası."""

import numpy as np
import pandas as pd
import pytest
from gelecek import W, oyuncak_baglam
from oyuncak import CIKAN, GIREN, GUNLER, KALAN, PENCERE, SINIR
from sahte_kosu import sonuc, uzun_veri  # noqa: F401  (fikstür)

from toplama_opt import olcu as tolcu
from yerlesim_opt import beklenen as bk
from yerlesim_opt import gecmis, olcu, tasima, yan
from yerlesim_opt import sabitler as s
from yerlesim_opt.beklenen import beklenen

GECELER = olcu.gece_tablosu([{"tarih": "2024-01-01", "urun": 60, "zincir": 3, "yurume_m": 7200.0, "gecis": True},
                             {"tarih": "2025-02-10", "urun": 30, "zincir": 0, "yurume_m": 3600.0, "gecis": False}])


def test_toplam_tasimayi_sayar():
    """Toplam saat = toplama + taşıma: ürün ve kapalı zincir başına `dk`, artı yürüyüş. Toplamalı ölçü yoktur ki taşımayı
    dışarıda bıraksın; dakika sonradan verilir."""
    k = {"toplayici_saat": 100.0}
    assert olcu.toplam(k, GECELER, 2) == pytest.approx(100 + 93 * 2 / 60 + 3)
    assert olcu.toplam(k, GECELER, 0) == pytest.approx(103)
    assert olcu.toplam(k, GECELER) == olcu.toplam(k, GECELER, s.TASIMA_DK)
    assert olcu.toplam(k, olcu.gece_tablosu([])) == 100
    x = sonuc({0: 100, 1: 110}, geceler=GECELER)
    assert olcu.toplamlar(x, 2) == pytest.approx({0: 106.1, 1: 116.1})


def test_gece_tablosu_gidis_donus():
    """JSON'daki geceler `tasima.geceler`'in biçimine döner; gecesi olmayan kol da."""
    assert GECELER.dtypes.astype(str).tolist() == ["datetime64[ns]", "int64", "int64", "float64", "bool"]
    assert olcu.gece_tablosu(olcu.gece_kayitlari(GECELER)).equals(GECELER)
    bos = olcu.gece_tablosu([])
    assert bos.dtypes.equals(GECELER.dtypes) and tasima.saat(bos) == 0


def test_fark_yol_basina_eslesik():
    """Her yolun farkı aynı yolun Y0'ındandır; medyan farkların medyanıdır, medyanların farkı değil."""
    y0, kol = {0: 100.0, 1: 200.0, 2: 300.0}, {2: 290.0, 0: 95.0, 1: 150.0}
    assert olcu.fark(kol, y0) == {0: -5.0, 1: -50.0, 2: -10.0} and olcu.medyan(olcu.fark(kol, y0)) == -10
    with pytest.raises(ValueError, match="yol"):
        olcu.fark({0: 1.0}, y0)


def test_kosul_yan_vakaninki():
    assert olcu.kosul is tolcu.kosul_yollar


def test_manset_kolu():
    """Beş yolda da iki geç sayısı Y0'ı aşmayan Y1–Y5'ten medyan toplam saati en az olan. Taşıma sıralamaya girer,
    karşılaştırma kolları aday değildir, bir yoldaki bir fazla geç kolu düşürür."""
    yol5 = lambda x: dict.fromkeys(s.YOLLAR, x)  # noqa: E731
    kollar = {"Y0": sonuc(yol5(1000)), "Y1": sonuc(yol5(900)), "Y2": sonuc(yol5(850), geceler=GECELER.assign(urun=3000)),
              "Y3": sonuc(yol5(700), gec_online={**yol5(5), 3: 6}), "Y4": sonuc(yol5(600), gec_magaza=yol5(4)),
              "tasimasiz": sonuc(yol5(10)), "bilen": sonuc(yol5(10))}
    assert olcu.manset_kolu(kollar) == ("Y1", ["Y1", "Y2"])
    assert olcu.toplamlar(kollar["Y2"])[0] > 900


def test_manset_kolu_yoksa():
    """Koşulu geçen kol yoksa `None`; karşılaştırma kolunun geçmesi yetmez."""
    yol5 = dict.fromkeys(s.YOLLAR, 900)
    kollar = {"Y0": sonuc(yol5), "Y1": sonuc(yol5, gec_online=dict.fromkeys(s.YOLLAR, 6)), "bilen": sonuc(yol5)}
    assert olcu.manset_kolu(kollar) == (None, [])


def test_basabas_ara_deger():
    """Sıfır geçişi komşu iki nokta arasında doğrusaldır; ızgaranın üstündeki sıfır kendisidir. Yön önemsizdir."""
    assert olcu.basabas({0: -30.0, 1: -20.0, 2: -10.0, 3: 5.0, 5: 40.0}) == pytest.approx(2 + 10 / 15)
    assert olcu.basabas({3: -5.0, 0: 10.0, 1: 5.0}) == pytest.approx(2)  # sırasız verilebilir
    assert olcu.basabas({0: -1.0, 1: 0.0, 2: 1.0}) == 1


def test_basabas_gecis_yok():
    assert olcu.basabas({0: -3.0, 10: -1.0}) is None and olcu.basabas({0: 1.0, 5: 2.0}) is None


def test_tahmin_hatasi(oyuncak):
    """Hata, sınıf sınıf Σ|beklenen − gerçek| ve Σ gerçek'tir; sınıflar listenin tamamıdır."""
    b = oyuncak_baglam(oyuncak, PENCERE)
    gun, son = SINIR, GUNLER[-1]
    t = olcu.tahmin_hatasi(b.gunluk, b.urun, KALAN + GIREN, gun, son, W)
    assert list(t.index) == list(olcu.SINIFLAR) and t.urun.sum() == len(KALAN + GIREN)
    # verinin başı sınırdan 4 gün önce: hiçbir ürünün 14 günlük geçmişi yok; lansmanı 14 günden yakın olanlar yeni
    assert t.urun.to_dict() == {"gecmisli": 0, "yeni": 12 + len(GIREN), "obur": 28}
    x = beklenen(b.gunluk, b.urun, KALAN + GIREN, gun, son, W)
    y = b.gercek(gun, son, KALAN + GIREN)
    assert t.gercek.sum() == y.sum() and t.beklenen.sum() == pytest.approx(x.sum())
    assert t.mutlak.obur == pytest.approx(np.abs(x[KALAN[:28]] - y[KALAN[:28]]).sum())
    with pytest.raises(ValueError, match="kapsamıyor"):
        olcu.tahmin_hatasi(b.gunluk.once(son), b.urun, KALAN, gun, son, W)


def test_tahmin_siniflari_beklenenin_yollari(uzun_veri, monkeypatch):  # noqa: F811
    """`tahmin_hatasi`'nın sınıfı, `beklenen`'in o ürün için gerçekten yürüdüğü yoldur: `yeni` profile bakar; `obur`'un hızı
    lansmana bölünür, `gecmisli`'ninki bölünmez. Kural iki yerde yazılıdır (paylaşmak yerleşim anahtarını değiştirirdi)."""
    gunluk, urun = gecmis.gunluk_satir(uzun_veri), gecmis.urunler(uzun_veri)
    asil, bakilan, gorulen = bk._profil, [], set()
    monkeypatch.setattr(bk, "_profil", lambda *a: bakilan.append(1) or asil(*a))
    for gun in map(pd.Timestamp, ("2023-08-05", "2023-08-10", "2023-08-21", "2023-08-25")):
        son = gun + pd.Timedelta(13, "D")
        satir = gunluk.once(gun).satir[gunluk.yer(urun.urun_id)].sum(axis=1)
        for u, devamli, n in zip(urun.urun_id, urun.devamli, satir):
            t = olcu.tahmin_hatasi(gunluk, urun, [u], gun, son, 8)
            sinif = t.urun.idxmax()
            bakilan.clear()
            x = bk.beklenen(gunluk, urun, [u], gun, son, 8)[u]
            assert bool(bakilan) == (sinif == "yeni"), (gun, u)
            if devamli and n:  # devamlı ürün, lansmanı yakına kaysa da `yeni` olmaz
                yakin = urun.assign(lansman=urun.lansman.where(urun.urun_id != u, gun - pd.Timedelta(5, "D")))
                kaymis = bk.beklenen(gunluk, yakin, [u], gun, son, 8)[u]
                assert (kaymis != x) == (sinif == "obur"), (gun, u)
                gorulen.add(sinif)
            gorulen |= {sinif} & {"yeni"}
    assert gorulen == set(olcu.SINIFLAR)


def test_goz_satiri(oyuncak):
    """Satırlar o günün gözüne yazılır, çıkış gecesinin satırı bir önceki günün gözüne; hiçbiri düşmez."""
    b = oyuncak_baglam(oyuncak, PENCERE)
    satir = olcu.pencere_gunluk(b.gunluk, PENCERE)
    assert (satir.tarih.min(), satir.tarih.max()) == tuple(map(pd.Timestamp, PENCERE))
    g = yan.goz_satiri(b.lumoda, satir)
    assert g.sum() == satir.satir.sum() > 0
    cikan = satir[satir.urun_id.isin(CIKAN) & (satir.tarih == SINIR)]
    assert len(cikan)
    eski = b.lumoda[b.lumoda.urun_id == cikan.urun_id.iloc[0]]
    assert g[eski.lokasyon_id.iloc[0]] >= cikan.satir.iloc[0]
    assert 0 < yan.koridor_payi(g)["en_yogun"] <= yan.koridor_payi(g)["en_yogun_uc"] <= 1

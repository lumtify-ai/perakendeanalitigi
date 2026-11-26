"""Maruziyet: oyuncak yayımlanan tablolarla mantık; gerçek v4 verisinde tek mağaza-hafta dilimi.

Oyuncak dünyada tek mağaza (M1), tek (alt kategori, fiyat segmenti) kümesi (Kazak, orta) ve bir iki
option var. Option lansmanları pazartesidir; `stok` satırı pazartesi yazılır ve ÖNCEKİ haftanın stoklu
gününü taşır, bu yüzden option'ın lansmandan w. haftası `tarih = lansman + 7 (w + 1)` satırındadır."""

import subprocess
import sys
from datetime import date, timedelta

import duckdb
import numpy as np
import pandas as pd
import pytest

from yasam_egrisi import maruziyet, sabitler

L = date(2024, 1, 1)          # pazartesi; hepsinin lansmanı
BITIS = date(2024, 3, 25)     # oyuncak öğrenme kesimi


def _gun(n: int) -> date:
    return L + timedelta(days=n)


def _urun(option: str, sezon: str, line: str, beden: tuple = ("M",), seg: str = "orta",
          alt: str = "Kazak", lansman: date = L) -> list[dict]:
    return [{"urun_id": f"{option}-{b}", "option_id": option, "line": line, "sezon_kodu": sezon,
             "alt_kategori": alt, "fiyat_segmenti": seg, "lansman_tarihi": pd.Timestamp(lansman),
             "cikis_tarihi": pd.NaT if sezon == "DEVAMLI" else pd.Timestamp(lansman + timedelta(days=300))}
            for b in beden]


def _stok(urun_id: str, gunler: list[int], magaza: str = "M1", hafta0: int = 1) -> list[dict]:
    """`gunler[i]` = lansmandan (hafta0 + i). haftanın stoklu günü; satır tarihi lansman + 7 (hafta0 + i)."""
    return [{"tarih": pd.Timestamp(_gun(7 * (hafta0 + i))), "magaza_id": magaza, "urun_id": urun_id,
             "adet": 5, "stoklu_gun": g} for i, g in enumerate(gunler)]


def _satis(urun_id: str, gun_basi: int, gun_sayisi: int, adet: int, magaza: str = "M1") -> list[dict]:
    return [{"tarih": pd.Timestamp(_gun(gun_basi + i)), "magaza_id": magaza, "urun_id": urun_id,
             "adet": adet} for i in range(gun_sayisi)]


def _con(urun, stok, satis):
    c = duckdb.connect(":memory:")
    for ad, satirlar in (("urun", urun), ("stok", stok), ("satis", satis)):
        df = pd.DataFrame(satirlar)
        c.register("_t", df)
        c.execute(f"create table {ad} as select * from _t")
        c.unregister("_t")
    return c


def _kayit(urun_id: str, haftalar, magaza: str = "M1") -> pd.DataFrame:
    return pd.DataFrame({"magaza_id": magaza, "urun_id": urun_id, "hafta": list(haftalar),
                         "A": 1.0, "N": 7.0})


# Taban penceresi (ilk dört stoklu hafta) hep stoklu; ağırlık = o pencerenin günlük satışı.
TAM = [7, 7, 7, 7]


def _dunya(kardesler: dict, kendi_stok=None, kendi_satis=2):
    """Sahip option `O` (Collection, SS24) + `kardesler` {ad: (line, sezon, stoklu gün listesi, günlük satış)}.
    Hepsinin stok satırı 1. haftadan başlar; satış ilk 28 günde (taban penceresi)."""
    urun, stok, satis = _urun("O", "SS24", "Collection"), [], []
    kendi_stok = kendi_stok or TAM + [7]
    stok += _stok("O-M", kendi_stok)
    satis += _satis("O-M", 0, 28, kendi_satis)
    for ad, (line, sezon, gunler, hiz) in kardesler.items():
        urun += _urun(ad, sezon, line)
        stok += _stok(f"{ad}-M", gunler)
        satis += _satis(f"{ad}-M", 0, 28, hiz)
    return _con(urun, stok, satis)


# 5. stok satırı (hafta indisi 4 → tarih lansman + 35): kardeş taban penceresinden sonraki hafta
H = 4


def test_kendi_stoksuzlugu_sayilmaz():
    # sahibin kendisi o hafta hiç stoklu değil, kardeş tam stoklu: maruziyet 0
    con = _dunya({"B": ("Collection", "AW23", TAM + [7], 3)}, kendi_stok=TAM + [0])
    r = maruziyet.maruziyet_tablosu(con, _kayit("O-M", [H]), BITIS)
    assert r["maruziyet"].iloc[0] == 0.0
    assert r["kardes_sayisi"].iloc[0] == 1
    # kontrol: aynı hafta kardeş hiç stoklu değilse maruziyet 1 (kendi stoksuzluğu yine sayılmaz)
    con = _dunya({"B": ("Collection", "AW23", TAM + [0], 3)}, kendi_stok=TAM + [7])
    assert maruziyet.maruziyet_tablosu(con, _kayit("O-M", [H]), BITIS)["maruziyet"].iloc[0] == 1.0


def test_kendi_bedenleri_hesaba_girmez():
    # sahibin iki bedeni var ve ikisi de stoksuz; kardeş yarı stoklu → yalnız kardeş sayılır
    urun = _urun("O", "SS24", "Collection", beden=("M", "L")) + _urun("B", "AW23", "Collection")
    stok = (_stok("O-M", TAM + [0]) + _stok("O-L", TAM + [0]) + _stok("B-M", TAM + [4]))
    satis = _satis("B-M", 0, 28, 2)
    r = maruziyet.maruziyet_tablosu(_con(urun, stok, satis), _kayit("O-L", [H]), BITIS)
    assert r["maruziyet"].iloc[0] == pytest.approx(3 / 7)


def test_kardes_kumesi_line_asar():
    urun = pd.DataFrame(_urun("B", "DEVAMLI", "Basic") + _urun("C", "AW23", "Collection")
                        + _urun("D", "AW23", "Collection", seg="premium")
                        + _urun("E", "AW23", "Collection", alt="Pantolon"))
    k = maruziyet.kardes_kumesi(urun).set_index("option_id")
    assert list(k.loc["B", ["alt_kategori", "fiyat_segmenti"]]) == list(k.loc["C", ["alt_kategori", "fiyat_segmenti"]])
    assert k.loc["D", "fiyat_segmenti"] != k.loc["C", "fiyat_segmenti"]
    assert k.loc["E", "alt_kategori"] != k.loc["C", "alt_kategori"]
    assert k["devamli"].to_dict() == {"B": True, "C": False, "D": False, "E": False}
    assert len(k) == 4                      # option başına bir satır (SKU değil)
    # maruziyet de Basic ve Collection'ı aynı kümede sayar; farklı segment ve alt kategori dışarıda
    con = _con(_urun("O", "SS24", "Collection") + _urun("B", "DEVAMLI", "Basic")
               + _urun("D", "AW23", "Collection", seg="premium") + _urun("E", "AW23", "Collection", alt="Pantolon"),
               _stok("O-M", TAM + [7]) + _stok("B-M", TAM + [0]) + _stok("D-M", TAM + [0]) + _stok("E-M", TAM + [0]),
               _satis("B-M", 0, 28, 1))
    r = maruziyet.maruziyet_tablosu(con, _kayit("O-M", [H]), BITIS)
    assert r["kardes_sayisi"].iloc[0] == 1 and r["devamli_kardes"].iloc[0] == 1
    assert r["maruziyet"].iloc[0] == 1.0    # tek kardeş (Basic) tamamen stoksuz


def test_kardes_baska_magazada_sayilmaz():
    urun = _urun("O", "SS24", "Collection") + _urun("B", "AW23", "Collection")
    stok = _stok("O-M", TAM + [7]) + _stok("B-M", TAM + [0], magaza="M2")
    r = maruziyet.maruziyet_tablosu(_con(urun, stok, _satis("B-M", 0, 28, 1, magaza="M2")),
                                    _kayit("O-M", [H]), BITIS)
    assert r["kardes_sayisi"].iloc[0] == 0 and r["maruziyet"].iloc[0] == 0.0


def test_agirlik_buyuk_kardesi_one_cikarir():
    # büyük kardeş (günde 10) tamamen stoksuz, küçük (günde 1) tam stoklu: ağırlıklı pay 10/11
    con = _dunya({"B": ("Collection", "AW23", TAM + [0], 10), "C": ("Collection", "AW23", TAM + [7], 1)})
    r = maruziyet.maruziyet_tablosu(con, _kayit("O-M", [H]), BITIS)
    assert r["maruziyet"].iloc[0] == pytest.approx(10 / 11)
    # tersi: küçük stoksuz, büyük stoklu → 1/11 (ağırlıksız ortalama iki durumda da 0,5 olurdu)
    con = _dunya({"B": ("Collection", "AW23", TAM + [7], 10), "C": ("Collection", "AW23", TAM + [0], 1)})
    assert maruziyet.maruziyet_tablosu(con, _kayit("O-M", [H]), BITIS)["maruziyet"].iloc[0] == pytest.approx(1 / 11)


def test_agirlik_stoklu_gun_hizidir():
    # kardeş taban penceresinde günün yarısı stoklu: aynı satış toplamı daha yüksek hız demektir
    # B: 4 hafta × 3 stoklu gün, 12 gün stoklu → ama günlük satış 28 gün boyunca 6 → toplam 168 / 12 = 14
    con = _dunya({"B": ("Collection", "AW23", [3, 3, 3, 3, 0], 6), "C": ("Collection", "AW23", TAM + [7], 7)})
    r = maruziyet.maruziyet_tablosu(con, _kayit("O-M", [H]), BITIS)
    assert r["maruziyet"].iloc[0] == pytest.approx(14 * 7 / (14 * 7 + 7 * 7))     # w_B = 14, w_C = 7


def test_devamli_kardes_sayilir_ve_isaretlenir():
    con = _dunya({"B": ("NOS", "DEVAMLI", TAM + [0], 4), "C": ("Collection", "AW23", TAM + [7], 4)})
    r = maruziyet.maruziyet_tablosu(con, _kayit("O-M", [H]), BITIS)
    assert r["kardes_sayisi"].iloc[0] == 2
    assert r["devamli_kardes"].iloc[0] == 1
    assert r["maruziyet"].iloc[0] == pytest.approx(0.5)      # DEVAMLI kardeş kümeye girer


def test_pencere_disi_kardes_stoksuz_sayilmaz():
    # çıkışı geçmiş kardeşin stoksuz günleri talep doğurmaz; lansmanından önceki satır da aynı
    urun = _urun("O", "SS24", "Collection") + _urun("B", "AW23", "Collection")
    urun[-1]["cikis_tarihi"] = pd.Timestamp(_gun(7 * H))          # B, O'nun 4. haftasının başında çıkar
    stok = _stok("O-M", TAM + [7]) + _stok("B-M", TAM + [0])
    r = maruziyet.maruziyet_tablosu(_con(urun, stok, _satis("B-M", 0, 28, 1)), _kayit("O-M", [H]), BITIS)
    assert r["kardes_sayisi"].iloc[0] == 0 and r["maruziyet"].iloc[0] == 0.0


def test_maruziyet_bos_dilim():
    # hiç stoksuz kardeş yok: maruziyet 0, dilim 0 (E2a E1'e düşebilsin)
    con = _dunya({"B": ("Collection", "AW23", TAM + [7], 3), "C": ("NOS", "DEVAMLI", TAM + [7], 3)})
    r = maruziyet.maruziyet_tablosu(con, _kayit("O-M", range(1, 5)), BITIS)
    assert (r["maruziyet"] == 0.0).all()
    assert (maruziyet.dilim(r["maruziyet"]) == 0).all()


def test_dilim_esit_degerler_ayni_dilimde():
    v = pd.Series([0.0, 0.0, 0.1, 0.1, 0.2, 0.9, 0.5, 0.3], index=list("abcdefgh"))
    d = maruziyet.dilim(v, 4)
    assert list(d.index) == list(v.index)
    assert d["a"] == d["b"] == 0 and d["c"] == d["d"]
    assert d["f"] == 3 and d["a"] == 0
    assert all(d[v.index[i]] <= d[v.index[j]] for i in range(len(v)) for j in range(len(v)) if v.iloc[i] <= v.iloc[j])
    assert set(d) <= set(range(4))
    # ölçülemeyen (NaN) dilim −1; öbürleri etkilenmez
    d2 = maruziyet.dilim(pd.Series([0.0, np.nan, 0.5, 1.0]), 2)
    assert list(d2) == [0, -1, 0, 1]
    assert maruziyet.dilim(pd.Series([0.3] * 5)).eq(0).all()
    assert sabitler.MARUZIYET_DILIM == 4


def test_bitisten_sonrasi_okunmaz():
    # B 2. satırda (t = lansman + 14) tamamen stoksuz; taban pencereleri bitişi (gün 24) aşar.
    # Bitişten sonraki stok satırı ve satış sonucu değiştirmemeli.
    bitis = _gun(7 * 3 + 3)
    kardesler = {"B": ("Collection", "AW23", [7, 0, 7, 7, 0], 2), "C": ("Collection", "AW23", TAM + [7], 2)}
    temel, gelecekli = _dunya(kardesler), _dunya(kardesler)
    gelecekli.execute("insert into satis values (?, 'M1', 'C-M', 500)", [pd.Timestamp(_gun(25))])
    gelecekli.execute("insert into satis values (?, 'M1', 'B-M', 500)", [pd.Timestamp(_gun(26))])
    gelecekli.execute("insert into stok values (?, 'M1', 'B-M', 1, 0)", [pd.Timestamp(_gun(7 * 8))])
    k = _kayit("O-M", [1, 2])                                # t = lansman + 14, + 21: bitişten önce
    a = maruziyet.maruziyet_tablosu(temel, k, bitis)
    b = maruziyet.maruziyet_tablosu(gelecekli, k, bitis)
    # pencere gün 21'de biter (son kullanılan satır t = 21): B 42 satış / 14 stoklu gün = 3, C 42 / 21 = 2
    assert a["maruziyet"].iloc[0] == pytest.approx(3 * 7 / (3 * 7 + 2 * 7))
    assert b["maruziyet"].tolist() == a["maruziyet"].tolist()
    assert b["kardes_sayisi"].tolist() == a["kardes_sayisi"].tolist()
    # hafta satırı bitişte ya da sonrasında olan kayıt satırı ölçülemez
    son = maruziyet.maruziyet_tablosu(gelecekli, _kayit("O-M", [3, 4]), bitis)
    assert son["maruziyet"].isna().all() and (son["kardes_sayisi"] == 0).all()


def test_bitis_pazartesisi_ayni_kesimi_kullanir():
    # bitis bir pazartesi (gerçek kesimler gibi): tarihi bitis olan stok satırı (düzeyi bitiş sabahı)
    # okunmaz; ondan önceki hafta satırı okunur. Bitiş satırının değeri sonucu etkilemez.
    bitis = _gun(28)
    kardesler = {"B": ("Collection", "AW23", [7, 0, 7, 7, 0], 2), "C": ("Collection", "AW23", TAM + [7], 2)}
    temel, oynak = _dunya(kardesler), _dunya(kardesler)
    oynak.execute("update stok set adet = 9999, stoklu_gun = 0 where tarih = ?", [pd.Timestamp(bitis)])
    k = _kayit("O-M", [1, 2, 3])                              # t = gün 14, 21, 28 (= bitis)
    a = maruziyet.maruziyet_tablosu(temel, k, bitis)
    b = maruziyet.maruziyet_tablosu(oynak, k, bitis)
    assert a["maruziyet"].iloc[:2].notna().all() and a["maruziyet"].iloc[0] > 0
    assert np.isnan(a["maruziyet"].iloc[2]) and a["kardes_sayisi"].iloc[2] == 0
    assert a["maruziyet"].iloc[:2].tolist() == b["maruziyet"].iloc[:2].tolist()
    assert np.isnan(b["maruziyet"].iloc[2])


def test_ciktisi_kayit_sirasini_ve_sutunlarini_korur():
    con = _dunya({"B": ("Collection", "AW23", TAM + [4], 3)})
    k = _kayit("O-M", [4, 2, 3])
    r = maruziyet.maruziyet_tablosu(con, k, BITIS)
    assert list(r.columns) == list(k.columns) + ["maruziyet", "kardes_sayisi", "devamli_kardes"]
    assert r["hafta"].tolist() == [4, 2, 3]
    assert r["maruziyet"].iloc[0] == pytest.approx(3 / 7) and r["maruziyet"].iloc[1] == 0.0


def test_maruziyet_motoru_cekmez():
    kod = ("import sys, yasam_egrisi.maruziyet; "
           "print(','.join(m for m in sys.modules if m == 'markdown.oyun' or m.split('.')[0] == 'perakende_veri'))")
    r = subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True, check=True)
    assert r.stdout.strip() == ""


@pytest.mark.veri
def test_gercek_veri_tek_magaza_haftasi():
    """Yol 0: bir mağazanın AW23 Collection hücreleri, tek hafta. Değerler 0–1, kardeş sayısı mantıklı."""
    from markdown import kaynak
    con = kaynak.baglan()
    bitis = date(2024, 11, 11)
    u = con.execute("""
        select magaza_id::varchar as magaza_id, urun_id::varchar as urun_id from
        (select distinct s.magaza_id, s.urun_id from stok s join urun u using (urun_id)
         where u.line = 'Collection' and u.sezon_kodu = 'AW23' and s.magaza_id = 'M007')
        order by 2 limit 40""").df()
    assert len(u) > 0
    k = pd.concat([u.assign(hafta=h, A=1.0, N=7.0) for h in (2, 8, 14)], ignore_index=True)
    r = maruziyet.maruziyet_tablosu(con, k, bitis)
    assert r["maruziyet"].between(0, 1).all() and r["maruziyet"].notna().all()
    assert (r["kardes_sayisi"] > 0).any()          # her grupta kardeş olmayabilir (küçük küme)
    assert (r["devamli_kardes"] >= 0).all() and (r["devamli_kardes"] <= r["kardes_sayisi"]).all()
    assert r["maruziyet"].nunique() > 1
    d = maruziyet.dilim(r["maruziyet"])
    assert d.min() == 0 and d.max() <= sabitler.MARUZIYET_DILIM - 1

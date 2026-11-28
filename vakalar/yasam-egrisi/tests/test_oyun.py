"""Enjeksiyon ve oyun (`oyun.py`): eğrinin koşu anahtarına girmesi, ızgara listeleri, doğruluk ızgarası.

**Neden bu dosyanın en önemli testi anahtar testi.** Para ölçümünün tamamı şu varsayıma dayanır: iki
farklı eğriyle koşulan `opt` kolu iki **farklı** koşudur. Anahtar eğriyi taşımazsa ikinci kol birincinin
önbelleğini okur, ölçüm sessizce 0 fark verir ve dört saatlik ızgara boşa gider. Bu yüzden anahtar hem
ayrıştığı hem de (eğri aynıysa) ayrışmadığı yönde sınanır; `kural` kolunda ise **değişmemesi** sınanır
(K5/F5: kural eğriyi hiç tüketmez) ve aynı test aynı eğri çiftinin `opt` anahtarını değiştirdiğini de
gösterir — yoksa "değişmedi" iddiası enjeksiyonun hiç çalışmamasıyla da karşılanırdı.

KÜÇÜK dünya ve geçici dizin; TAM ızgara README'nin komutlarıyla koşar. Öğrenme sentetik `Ogrenilen` ile
verilir (`temel_ogrenilenler`): sınanan şey öğrenme değil, enjeksiyonun anahtara girmesi.
"""

import dataclasses
import datetime
import inspect
import functools
import json
import math
import types
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from markdown import oyun as md_oyun
from markdown import simulasyon
from markdown import ogrenme
from markdown.ogrenme import Ogrenilen

from yasam_egrisi import egri, hakem, olcutler, ortam as ortam_modulu, oyun, sabitler
from yasam_egrisi.tipler import Kayit

SEZON = "SS25"
SUTUN = ["sezon_tipi", "duzey", "grup", "dalga", "hafta", "carpan", "kaynak"]


# ---------------------------------------------------------------------------
# Fikstürler
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def ortam(tmp_path_factory):
    """KÜÇÜK ortam, modüle özel geçici dizinde (markdown'ın ve vakanın önbelleğinden ayrı)."""
    kok = tmp_path_factory.mktemp("yasam_egrisi_oyun")
    return md_oyun.Ortam(olcek="kucuk", onbellek=kok / "kosular", cikti=kok / "cikti",
                         ogrenme=kok / "ogrenme")


def egri_tablosu(taban: float, sezon_tipi: str = SEZON[:2], boy: int = 8) -> pd.DataFrame:
    """`Ogrenilen.yasam` şemasında yapay eğri: her düzeyde `taban ** hafta`."""
    satir = []
    for duzey, gruplar in (("alt_kategori", ("Tişört", "Pantolon")), ("ust_kategori", ("Üst Giyim",)),
                           ("line", ("Collection",))):
        for grup in gruplar:
            for dalga in (1, 2, 3):
                satir += [(sezon_tipi, duzey, grup, dalga, h, taban ** h, duzey) for h in range(boy)]
    t = pd.DataFrame(satir, columns=SUTUN)
    t["dalga"] = t["dalga"].astype(np.int64)
    t["hafta"] = t["hafta"].astype(np.int64)
    return t


def sentetik_ogrenilen(sezon: str = SEZON) -> Ogrenilen:
    """Öğrenmesiz `Ogrenilen` (markdown'ın `tests/test_oyun.py` kalıbı); `yasam` bilerek boştur ki
    enjekte edilen eğri dışında bir yaşam eğrisi hiçbir koşuya girmesin."""
    bos = {c: pd.Series(dtype=t) for c, t in zip(SUTUN, (str, str, str, "int64", "int64", float, str))}
    return Ogrenilen(
        test_sezonu=sezon, bitis=datetime.date(2025, 5, 5), sezonlar=("SS23", "SS24"),
        eps_kampanya={"*": 1.8}, eps_markdown={"*": 1.28}, eps_saf=0.2, yasam=pd.DataFrame(bos),
        hafta_gunu={}, ozel_gun={},
        beden_payi=pd.DataFrame({c: pd.Series(dtype=t) for c, t in
                                 (("magaza_id", str), ("option_id", str), ("urun_id", str), ("pay", float))}),
        kalinti=0.13, iade={"magaza": 0.06, "online": 0.27}, islem=0.02)


def temel(sezonlar=sabitler.TEST_SEZONLARI) -> dict:
    return {s: sentetik_ogrenilen(s) for s in sezonlar}


def egriyol(ortam, egri_adi: str, taban: float, **ek) -> oyun.EgriYol:
    egriler = {s: egri_tablosu(taban, s[:2]) for s in sabitler.TEST_SEZONLARI}
    return oyun.EgriYol(0, ortam, egri_adi, egriler, temel_ogrenilenler=temel(), **ek)


def sahte_yol_girdisi(yol, sezonlar=sabitler.TEST_SEZONLARI, ortam=None, Y=None) -> oyun.YolGirdisi:
    """Yolun eğri girdileri yerine sentetik `YolGirdisi`: gerçeği yayımlanan bağlantıyı açar (yol p'nin
    Lumoda koşusunun yayımlanan biçimi, KÜÇÜK'te ~40 sn, TAM'da dakikalar)."""
    bos = pd.DataFrame({"hucre": pd.Series(dtype="int64")})
    mar = pd.DataFrame({"maruziyet": pd.Series(dtype=float)})
    kayitlar = {s: Kayit(yol=int(yol), sezon=s, bitis=datetime.date(2025, 5, 5),
                         sezonlar=("SS23", "SS24"), ogrenilen=sentetik_ogrenilen(s),
                         kayit=bos, ham=bos) for s in sezonlar}
    return oyun.YolGirdisi(int(yol), kayitlar, {s: mar for s in sezonlar})


def kosum(kol: str, egri_adi: str | None = None, yol: int = 0, sezon: str = SEZON) -> md_oyun.Kosum:
    return md_oyun.Kosum(oyun.kosu_adi(yol, kol, sezon, egri_adi), yol, kol, sezon)


KAL = {"kural": 1.25, "tekduze": 0.30}


# ---------------------------------------------------------------------------
# Anahtar: Review Focus
# ---------------------------------------------------------------------------


def test_enjekte_egri_anahtari_degistirir(ortam):
    """Aynı kol, aynı sezon, aynı yol: iki **farklı** eğri iki farklı anahtar; aynı eğri aynı anahtar
    (anahtar eğrinin içeriğine bağlıdır, kolun etiketine değil — `Ogrenilen.kimlik()` içerik özetidir).
    `simulasyon.hazirla` koşmaz, yalnız anahtarı kurar."""
    ks = kosum("opt", "E1")
    a1 = oyun.kosu_anahtari(egriyol(ortam, "E1", 0.90), ks, None)
    a2 = oyun.kosu_anahtari(egriyol(ortam, "E2a", 0.80), ks, None)
    a3 = oyun.kosu_anahtari(egriyol(ortam, "E1", 0.90), ks, None)
    a4 = oyun.kosu_anahtari(egriyol(ortam, "E2b", 0.90), ks, None)   # başka etiket, aynı eğri
    assert a1 != a2, "eğri değişti, anahtar değişmedi: iki kol aynı önbelleği okur, bedel 0 çıkar"
    assert a1 == a3, "aynı eğri iki ayrı anahtar verdi: önbellek hiç tutmaz, ızgara her koşuyu yeniden koşar"
    assert a1 == a4, "anahtar eğrinin etiketine bağlı: aynı eğri iki kez simüle edilirdi"
    # Koşunun **adı** da anahtardadır (`motor.anahtar_icerigi(ad=...)`, ölçüldü): bu yüzden iki kolun
    # anahtarının farklı olması enjeksiyonun çalıştığını göstermez — kanıt yukarıdaki `a1 != a2`dir
    # (aynı ad, farklı eğri). Çakışma denetimi de bu yüzden eğri kimliğinden okunur.
    assert oyun.kosu_anahtari(egriyol(ortam, "E1", 0.90), kosum("opt", "E2a"), None) != a1
    # Eğri gerçekten enjekte edilmiş olmalı (boş `yasam` değil): yoksa yukarıdaki fark başka yerden gelirdi
    og = egriyol(ortam, "E1", 0.90).ogrenilen(SEZON)
    assert len(og.yasam) > 0 and og.yasam.equals(egri_tablosu(0.90, SEZON[:2]))


def test_kural_kontrol_egriyi_gormez(ortam):
    """K5/F5: `kural` eğriyi hiç tüketmez (`politika.Kural` `Ogrenilen` almıyor), bu yüzden eğri değişince
    anahtarı **değişmez** ve markdown'ın kendi `kural` koşusuyla aynı anahtarı taşır. İddianın boş
    olmaması için aynı eğri çifti `opt` anahtarını değiştiriyor mu diye de bakılır."""
    Y1, Y2 = egriyol(ortam, "E1", 0.90), egriyol(ortam, "E2a", 0.80)
    kural = kosum("kural")
    k1, k2 = oyun.kosu_anahtari(Y1, kural, KAL), oyun.kosu_anahtari(Y2, kural, KAL)
    assert k1 == k2, "kural kolunun anahtarı eğriyle değişti: kontrol kolu eğriye bağımlı olurdu"
    # Aynı çift `opt`ta ayrışıyor: yukarıdaki eşitlik enjeksiyonun çalışmamasından gelmiyor
    opt = kosum("opt", "E1")
    assert oyun.kosu_anahtari(Y1, opt, KAL) != oyun.kosu_anahtari(Y2, opt, KAL)
    # Eğri görmeyen koşu markdown'ın kendi koşusuyla birebir aynı: aynı α aynı koşudur
    duz = md_oyun.Yol(0, ortam)
    assert oyun.kosu_anahtari(duz, kural, KAL) == k1


def test_ogrenilen_disinda_hicbir_sey_degismez(ortam):
    """`EgriYol` yalnız `ogrenilen`i değiştirir: `test_idx`, `takvim`, `kahin_girdisi`, Lumoda koşusu ve
    `kaynak_adi` düz `Yol`unkiyle aynı; döndürdüğü `Ogrenilen`in `yasam` dışındaki bütün alanları ise
    **verilen temel `Ogrenilen`**'inkiyle aynı (`yasam` farklı). Temelin kendisinin düz `Yol`unkiyle aynı
    olduğu ayrı sınanır (`test_devralinan_ogrenme_ust_sinifi_cagirmaz`: temel verilmezse üst sınıf
    öğrenir), çünkü gerçek öğrenme KÜÇÜK'te bile dakikalar sürer."""
    paylasilan = {}
    duz = md_oyun.Yol(0, ortam, paylasilan)
    E = oyun.EgriYol(0, ortam, "E1", {s: egri_tablosu(0.9, s[:2]) for s in sabitler.TEST_SEZONLARI},
                     paylasilan, temel_ogrenilenler=temel())
    for s in sabitler.TEST_SEZONLARI:
        assert np.array_equal(E.test_idx(s), duz.test_idx(s))
        og0, og1 = sentetik_ogrenilen(s), E.ogrenilen(s)
        for f in dataclasses.fields(Ogrenilen):
            a, b = getattr(og0, f.name), getattr(og1, f.name)
            if f.name == "yasam":
                assert not a.equals(b), "yasam değişmemiş: enjeksiyon hiç olmamış olurdu"
            elif isinstance(a, pd.DataFrame):
                assert a.equals(b), f.name
            else:
                assert a == b, f.name
        assert E.kahin_girdisi(s).kimlik() == duz.kahin_girdisi(s).kimlik()
    assert E.lumoda.meta["anahtar"] == duz.lumoda.meta["anahtar"]
    assert E.takvim.kimlik == duz.takvim.kimlik
    assert E.kaynak_adi == duz.kaynak_adi


def test_kol_sec_yalnizca_ogrenileni_degistirir(ortam):
    """Bir `EgriYol` örneği bir yolun bütün kollarını koşar (yayımlanan biçim ve RPT takvimi yol başına
    bir kez kurulsun): `kol_sec` eğriden bağımsız hiçbir şeye dokunmaz."""
    E = egriyol(ortam, "E1", 0.90)
    lumoda, takvim, idx = E.lumoda, E.takvim, E.test_idx(SEZON)
    opt, kural = kosum("opt", "E1"), kosum("kural")
    opt_once, kural_once = oyun.kosu_anahtari(E, opt, KAL), oyun.kosu_anahtari(E, kural, KAL)
    E.kol_sec("E2a", {s: egri_tablosu(0.80, s[:2]) for s in sabitler.TEST_SEZONLARI})
    assert E.lumoda is lumoda and E.takvim is takvim and np.array_equal(E.test_idx(SEZON), idx)
    assert E.egri_adi == "E2a" and E.ogrenilen(SEZON).yasam.equals(egri_tablosu(0.80, SEZON[:2]))
    assert oyun.kosu_anahtari(E, opt, KAL) != opt_once
    assert oyun.kosu_anahtari(E, kural, KAL) == kural_once


def test_eksik_sezon_egrisi_sessiz_gecmez(ortam):
    """Bir sezonun eğrisi verilmemişse koşu kurulmaz: sessizce temel (boş) eğriyle koşmak, ölçülen
    kolu belirsiz yapardı."""
    E = oyun.EgriYol(0, ortam, "E1", {"SS25": egri_tablosu(0.9, "SS")}, temel_ogrenilenler=temel())
    with pytest.raises(KeyError, match="AW24"):
        E.ogrenilen("AW24")


def test_devralinan_ogrenme_ust_sinifi_cagirmaz(ortam, monkeypatch):
    """`temel_ogrenilenler` verildiğinde üst sınıfın (pahalı) öğrenme adımı hiç çalışmaz; verilmediğinde
    çalışır. Yoksa yol başına yayımlanan biçim üç kez kurulurdu (~15 dk × 2)."""
    cagri = []
    monkeypatch.setattr(md_oyun.Yol, "ogrenilen",
                        lambda self, sezon: (cagri.append(sezon), sentetik_ogrenilen(sezon))[1])
    E = egriyol(ortam, "E1", 0.9)
    E.ogrenilen(SEZON)
    assert cagri == []
    oyun.EgriYol(0, ortam, "E1", {SEZON: egri_tablosu(0.9)}).ogrenilen(SEZON)
    assert cagri == [SEZON]


# ---------------------------------------------------------------------------
# Izgara listeleri
# ---------------------------------------------------------------------------


def test_izgara_listesi_kol_sezon_yol():
    """Para ızgarası (spec §8 R5): yol başına Lumoda + sezon × (`PARA_KOLLARI` eğrisiyle `opt` + `kural`
    kontrolü). Adlar tek, eğri yalnız `opt` koşularında, sıra yola göre öbeklenmiş (yol başına öğrenme
    bir kez)."""
    liste = oyun.izgara_listesi()
    assert len(liste) == len(sabitler.YOLLAR) * (1 + len(sabitler.TEST_SEZONLARI)
                                                 * (len(sabitler.PARA_KOLLARI) + 1)) == 55
    assert len({k.kosum.ad for k in liste}) == len(liste)
    assert [k.kosum.yol for k in liste] == sorted(k.kosum.yol for k in liste)
    for k in liste:
        assert (k.egri is not None) == (k.kosum.kol == sabitler.TUKETICI)
        assert k.egri is None or k.egri in sabitler.PARA_KOLLARI
    # Yol başına ilk koşu Lumoda'dır (RPT takvimi ve öğrenme kaynağı ondan gelir)
    for yol in sabitler.YOLLAR:
        onun = [k for k in liste if k.kosum.yol == yol]
        assert onun[0].kosum.kol == md_oyun.LUMODA and onun[0].kosum.sezon is None
        assert sum(k.kosum.kol == sabitler.KONTROL for k in onun) == len(sabitler.TEST_SEZONLARI)
    adlar = {k.kosum.ad for k in liste}
    assert {"lumoda", "E1_opt_AW24", "E2b_opt_SS25", "kural_AW24"} <= adlar
    assert {"y3_lumoda", "y3_E2a_opt_AW24", "y3_kural_SS25"} <= adlar
    for ad in adlar:                                        # dosya adı olabilmeli (motor deseni)
        assert simulasyon.motor._AD_DESENI.match(ad), ad


def test_izgara_listesi_suzgecleri():
    assert {k.kosum.yol for k in oyun.izgara_listesi(yollar=(2,))} == {2}
    assert {k.kosum.sezon for k in oyun.izgara_listesi(sezonlar=("AW24",))} == {None, "AW24"}
    kollar = {k.egri for k in oyun.izgara_listesi(kollar=("E1", "E3"))}
    assert kollar == {None, "E1", "E3"}
    assert not [k for k in oyun.izgara_listesi(kontrol=False) if k.kosum.kol == sabitler.KONTROL]
    assert len(oyun.izgara_listesi(kontrol=False)) == 45
    with pytest.raises(ValueError, match="yol"):
        oyun.izgara_listesi(yollar=(7,))
    with pytest.raises(ValueError, match="sezon"):
        oyun.izgara_listesi(sezonlar=("AW25",))
    with pytest.raises(ValueError, match="kol"):
        oyun.izgara_listesi(kollar=("E0",))                 # E0 para kolu değil


def test_dogruluk_kollari_ablasyon_ve_sweep():
    """Doğruluk ızgarası beş kolun yanında iki ablasyonu (R2) ve E2a'nın `{2,4} × {200,50}` sweep'ini
    (R3) koşar; varsayılan E2a sweep'in (4, 200) hücresidir ve **varsayılanlar değişmez**."""
    assert oyun.DOGRULUK_KOLLARI[:len(sabitler.KOLLAR)] == sabitler.KOLLAR
    assert set(egri.ABLASYONLAR) < set(oyun.DOGRULUK_KOLLARI)
    sweep = {oyun.sweep_etiketi(d, e) for d, e in oyun.E2A_SWEEP}
    assert sweep == {"E2a_d2_e200", "E2a_d4_e200", "E2a_d2_e50", "E2a_d4_e50"} <= set(oyun.DOGRULUK_KOLLARI)
    assert oyun.kol_coz("E2a") == ("E2a", {})
    assert oyun.kol_coz("E2a_d2_e50") == ("E2a", {"dilim_sayisi": 2, "esik": 50})
    assert oyun.kol_coz("E2b_fark") == ("E2b_fark", {})
    # Varsayılan hücre gerçekten varsayılanla aynı parametre (yoksa sweep'in karşılaştırması anlamsız)
    assert oyun.kol_coz(oyun.sweep_etiketi(sabitler.MARUZIYET_DILIM, sabitler.MARUZIYET_ESIGI)) == \
        ("E2a", {"dilim_sayisi": sabitler.MARUZIYET_DILIM, "esik": sabitler.MARUZIYET_ESIGI})
    with pytest.raises(ValueError):
        oyun.kol_coz("E2a_d9_e9")


# ---------------------------------------------------------------------------
# Doğruluk ızgarası
# ---------------------------------------------------------------------------


def oyuncak_egilim(sezon: str = "AW24", hafta: int = 24) -> hakem.Egilim:
    """Kapalı biçimli `Egilim`: hücre ölçeği × 0,85^hafta; gerçek eğri bu yüzden tam `0,85^h`."""
    satir = []
    for no, (alt, ust, dalga, olcek) in enumerate([("Tişört", "Üst Giyim", 1, 1.0),
                                                   ("Tişört", "Üst Giyim", 2, 3.0),
                                                   ("Pantolon", "Alt Giyim", 1, 2.0)]):
        for h in range(hafta):
            b = {ad: 1.0 for ad in hakem.BILESENLER}
            b["statik"], b["yasam"] = olcek, 0.85 ** h
            egilim = 7 * math.prod(b[ad] for ad in hakem.EGILIM_BILESENLERI)
            satir.append({"hucre": no, "alt_kategori": alt, "ust_kategori": ust, "dalga": dalga,
                          "hafta": h, "gun": 7, "lam0_egilim": egilim, "lam0": egilim, **b})
    return hakem.Egilim(pd.DataFrame(satir), {"sezon": sezon, "olculen_hucre_gun": 3 * hafta * 7})


@pytest.fixture
def sahte_dogruluk_girdileri(monkeypatch):
    """Doğruluk ızgarasının girdilerini sahteler (eğri üretimi ve hakem gerçek veri ister): kol başına
    bilinen bir eğri, sezon başına oyuncak eğilim. `gercek_egri` çağrıları sayılır."""
    sayac = {"gercek_egri": 0, "egriler_al": []}
    taban = {ad: 0.85 + 0.01 * (i + 1) for i, ad in enumerate(oyun.DOGRULUK_KOLLARI)}
    taban["E3"] = 0.85                                      # kahin: gerçeğin kendisi

    def sahte_egriler(yol, sezon, kollar, ortam=None, girdi=None):
        sayac["egriler_al"].append((yol, sezon, tuple(kollar)))
        return {ad: egri_tablosu(taban[ad], sezon[:2], boy=24) for ad in kollar}

    gercek = hakem.gercek_egri

    def sayan_gercek(e, sezon_tipi, sutun="lam0_egilim"):
        sayac["gercek_egri"] += 1
        return gercek(e, sezon_tipi, sutun)

    monkeypatch.setattr(oyun, "egriler_al", sahte_egriler)
    monkeypatch.setattr(oyun, "yol_girdisi", sahte_yol_girdisi)
    monkeypatch.setattr(oyun, "egilim_al", lambda yol, sezon, ortam=None: oyuncak_egilim(sezon))
    assert olcutler.hakem is hakem      # tek modul nesnesi: tek yama yeter
    monkeypatch.setattr(hakem, "gercek_egri", sayan_gercek)
    return sayac


def test_dogruluk_izgarasi_satirlari(ortam, sahte_dogruluk_girdileri):
    """Satır kümesi yol × sezon × kol; kahin (E3) hatasız; eğri tabanı büyüdükçe WAPE büyür."""
    t = oyun.dogruluk_izgarasi(yollar=(0, 1), sezonlar=("AW24", "SS25"), ortam=ortam)
    assert len(t) == 2 * 2 * len(oyun.DOGRULUK_KOLLARI)
    assert set(t["kol"]) == set(oyun.DOGRULUK_KOLLARI)
    assert set(zip(t["yol"], t["sezon"])) == {(0, "AW24"), (0, "SS25"), (1, "AW24"), (1, "SS25")}
    e3 = t[t["kol"] == "E3"]
    assert (e3["wape"] < 1e-12).all() and (e3["simetrik_wape"] < 1e-12).all()
    bir = t[(t["yol"] == 0) & (t["sezon"] == "AW24")].set_index("kol")
    # Fikstür tabanı kol sırasına göre gerçeğin (0,85) üstüne çıkar: WAPE de aynı sırada büyür
    assert 0 < bir.loc["E0", "wape"] < bir.loc["E1", "wape"] < bir.loc["E2b_duzey", "wape"]
    for s in ("evre1_tahmin", "evre2_tahmin", "yanlilik_evre2", "kapsam", "lam0", "son_hafta_min"):
        assert s in t.columns and t[s].notna().all()


def test_dogruluk_izgarasi_gercek_egriyi_paylasir(ortam, sahte_dogruluk_girdileri):
    """Taşınan bulgu (G6): `gercek_egri` ağırdır, (yol, sezon) başına **bir kez** hesaplanıp bütün
    kollara `gercek=` ile verilir. 11 kol × 1 hesap, 11 değil."""
    oyun.dogruluk_izgarasi(yollar=(0,), sezonlar=("AW24",), ortam=ortam)
    # 1 ortak gerçek eğri + `ayristir`ın basamak eğrileri (bileşen başına bir, kola bağlı değil)
    assert sahte_dogruluk_girdileri["gercek_egri"] == 1 + len(hakem.EGILIM_BILESENLERI)
    assert sahte_dogruluk_girdileri["egriler_al"] == [(0, "AW24", tuple(oyun.DOGRULUK_KOLLARI))]


def test_dogruluk_izgarasi_e2a_varsayilani_sweep_hucresiyle_ayni(ortam, sahte_dogruluk_girdileri):
    """Sweep'in (4, 200) hücresi varsayılan E2a'nın kendisidir: iki satırın ölçüleri birebir eşit olmalı,
    yoksa sweep karşılaştırması başka bir şeyle karşılaştırıyor demektir."""
    t = oyun.dogruluk_izgarasi(yollar=(0,), sezonlar=("AW24",), ortam=ortam).set_index("kol")
    # (sahte üretici kol adına göre eğri verdiği için burada yalnız parametre çözümü sınanır)
    assert oyun.kol_coz("E2a_d4_e200")[1] == {"dilim_sayisi": sabitler.MARUZIYET_DILIM,
                                              "esik": sabitler.MARUZIYET_ESIGI}
    assert t.loc["E2a", "uret"] == t.loc["E2a_d4_e200", "uret"] == "E2a"
    assert math.isnan(t.loc["E2a", "dilim_sayisi"]) and t.loc["E2a_d4_e200", "dilim_sayisi"] == 4


def test_dogruluk_izgarasi_oyun_jsona_yazilir(ortam, sahte_dogruluk_girdileri):
    """Rapor (Görev 8) `cikti/oyun.json`dan okur: düz tablo `dogruluk.satirlar`, kırılımlar
    `dogruluk.ayrinti`; var olan `kosular` kaydı silinmez."""
    md_oyun.al_oyun.json_yaz(ortam.oyun_yolu, {"olcek": "kucuk", "kosular": {"x": {"ad": "x"}}})
    oyun.dogruluk_izgarasi(yollar=(0,), sezonlar=("AW24",), ortam=ortam)
    d = json.loads(Path(ortam.oyun_yolu).read_text(encoding="utf-8"))
    assert d["kosular"]["x"]["ad"] == "x"
    assert len(d["dogruluk"]["satirlar"]) == len(oyun.DOGRULUK_KOLLARI)
    ayrinti = d["dogruluk"]["ayrinti"]["0_AW24"]
    assert set(ayrinti["kollar"]) == set(oyun.DOGRULUK_KOLLARI)
    assert "Tişört" in ayrinti["kollar"]["E1"]["alt"] and "haftalik" in ayrinti["kollar"]["E1"]
    # `ayristir` kola bağlı değildir (G6 testli): kol başına değil, (yol, sezon) başına bir kez yazılır
    assert "bilesenler" in ayrinti["ayristirma"]["evre1"]
    assert "ayristirma" not in ayrinti["kollar"]["E1"]


# ---------------------------------------------------------------------------
# Para ızgarası: önbellek disiplini
# ---------------------------------------------------------------------------


def dizinler(kok: Path) -> list[str]:
    """Dizinin alt dizin adları (dizin yoksa boş liste): test sırasından bağımsız."""
    kok = Path(kok)
    return sorted(d.name for d in kok.iterdir() if d.is_dir()) if kok.is_dir() else []


def agac(kok: Path) -> dict | None:
    """Dizinin dosya listesi, boyutları ve değişiklik zamanları (yoksa None)."""
    kok = Path(kok)
    if not kok.exists():
        return None
    return {str(y.relative_to(kok)): (y.stat().st_size, y.stat().st_mtime_ns)
            for y in sorted(kok.rglob("*")) if y.is_file()}


@pytest.fixture
def sahte_egriler(monkeypatch):
    """Para ızgarasının eğri girdilerini sahteler: kol başına bilinen bir eğri, sentetik temel öğrenme
    (gerçek öğrenme ve maruziyet yayımlanan bağlantı ister; sınanan şey onlar değil)."""
    def sahte(yol, sezon, kollar, ortam=None, girdi=None):
        return {ad: egri_tablosu(0.95 - 0.05 * sabitler.PARA_KOLLARI.index(ad), sezon[:2])
                for ad in kollar}

    monkeypatch.setattr(oyun, "egriler_al", sahte)
    monkeypatch.setattr(oyun, "yol_girdisi", sahte_yol_girdisi)


def test_markdown_onbellegine_yazilmadi(ortam, sahte_egriler):
    """Vaka markdown'ın `cikti/`sına **yazmaz** (plan Global Constraints): gerçek bir KÜÇÜK koşudan sonra
    markdown'ın ağacı bayt bayt aynı, koşu dizinleri yalnız vakanın önbelleğinde. "Değişmedi" iddiasının
    boş olmaması için koşunun gerçekten bir dizin yazdığı da sınanır."""
    md = ortam_modulu.markdown_ciktisi()
    once = {y: agac(y) for y in (md, simulasyon.KOSU_DIZINI, Path(simulasyon.PAKET_KOKU))}
    bizim_once = dizinler(ortam.onbellek)
    oyun.para_izgarasi(yollar=(0,), sezonlar=(SEZON,), kollar=("E1",), ortam=ortam, kontrol=False)
    bizim = dizinler(ortam.onbellek)
    assert {y: agac(y) for y in once} == once, "markdown'ın ağacı değişti"
    # "Değişmedi" iddiası boş olmasın: koşu gerçekten yazdı, ama vakanın kendi önbelleğine
    assert len(bizim) > len(bizim_once), "koşu hiçbir şey yazmamış: üstteki eşitlik bir şey kanıtlamaz"
    assert set(bizim) >= set(bizim_once) and any(f"E1_opt_{SEZON}" in d for d in bizim)


def test_para_izgarasi_kaydi_ve_onbellekten_surer(ortam, sahte_egriler):
    """Kayıt `cikti/oyun.json`a yazılır (koşu adı, anahtar, enjekte edilen eğrinin kimliği) ve yeniden
    başlatılan ızgara koşmaz: ikinci çağrının bütün koşuları önbellekten (`ilerleme.jsonl`)."""
    k1 = oyun.para_izgarasi(yollar=(0,), sezonlar=(SEZON,), kollar=("E1", "E2a"), ortam=ortam,
                            kontrol=False)
    adlar = {"lumoda", f"E1_opt_{SEZON}", f"E2a_opt_{SEZON}"}
    assert set(k1["kosular"]) >= adlar
    r1, r2 = k1["kosular"][f"E1_opt_{SEZON}"], k1["kosular"][f"E2a_opt_{SEZON}"]
    assert r1["egri"] == "E1" and r2["egri"] == "E2a"
    assert r1["anahtar"] != r2["anahtar"] and r1["egri_kimlik"] != r2["egri_kimlik"]
    # Uçtan uca kanıt: enjekte edilen eğri kararı gerçekten değiştiriyor (anahtarın değişmesi yetmez,
    # çünkü koşu adı da anahtardadır). Aynı eğriyle koşulan iki kol aynı katkıyı verir (öteki test).
    assert r1["olcutler"]["katki"] != r2["olcutler"]["katki"]
    assert r1["kol"] == sabitler.TUKETICI and r1["sezon"] == SEZON
    satir = [json.loads(s) for s in Path(ortam.ilerleme_yolu).read_text(encoding="utf-8").splitlines()]
    oyun.para_izgarasi(yollar=(0,), sezonlar=(SEZON,), kollar=("E1", "E2a"), ortam=ortam, kontrol=False)
    yeni = [json.loads(s) for s in Path(ortam.ilerleme_yolu).read_text(encoding="utf-8").splitlines()]
    sonrakiler = yeni[len(satir):]
    assert sonrakiler and all(s["onbellekten"] for s in sonrakiler if s["ad"] in adlar)
    assert all(not s.get("olculdu", False) for s in sonrakiler if s["ad"] in adlar)


def test_ayni_egri_iki_kolda_uyarilir(ortam, sahte_egriler, monkeypatch, caplog):
    """İki kol aynı eğriyi verirse (ör. düzeltme hiç düzeltmemişse) iki koşu aynı anahtarı taşır ve fark
    tanım gereği 0 olur. Bu bir hata değil ama sessiz kalmamalı: uyarı günlüğe ve kayda girer."""
    monkeypatch.setattr(oyun, "egriler_al",
                        lambda yol, sezon, kollar, ortam=None, girdi=None:
                        {ad: egri_tablosu(0.9, sezon[:2]) for ad in kollar})
    import logging
    with caplog.at_level(logging.WARNING, logger=oyun.GUNLUK.name):
        k = oyun.para_izgarasi(yollar=(0,), sezonlar=(SEZON,), kollar=("E1", "E2a"), ortam=ortam,
                               kontrol=False)
    assert "aynı eğriyi" in caplog.text
    assert k["egri_cakismasi"] == [{"yol": 0, "sezon": SEZON, "kollar": ["E1", "E2a"]}]
    # Aynı eğri aynı kararı verir: katkı birebir eşit (fark tanım gereği 0)
    k1 = k["kosular"][f"E1_opt_{SEZON}"]["olcutler"]["katki"]
    k2 = k["kosular"][f"E2a_opt_{SEZON}"]["olcutler"]["katki"]
    assert k1 == k2


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def test_main_altkomutlari(monkeypatch, tmp_path):
    cagri = []
    sahte_tablo = pd.DataFrame([{"yol": 0, "sezon": "AW24", "kol": "E1", "wape": 0.26,
                                 "simetrik_wape": 0.195, "yanlilik_evre1": 1.2, "yanlilik_evre2": 1.5,
                                 "kuyruk_medyan": 1.1, "kuyruk_ort_mutlak": 1.11, "kapsam": 1.0,
                                 "son_hafta_min": 20}])
    monkeypatch.setattr(oyun, "dogruluk_izgarasi",
                        lambda **a: (cagri.append(("dogruluk", a)), sahte_tablo)[1])
    monkeypatch.setattr(oyun, "para_izgarasi", lambda **a: (cagri.append(("para", a)), {})[1])
    monkeypatch.setattr(oyun, "kalibrasyonu_kur", lambda ortam: cagri.append(("kalibrasyon", {})))
    oyun.main(["dogruluk", "--yol", "2", "--sezon", "AW24", "--kol", "E1", "--kol", "E3"])
    assert cagri[-1][0] == "dogruluk"
    assert cagri[-1][1]["yollar"] == (2,) and cagri[-1][1]["sezonlar"] == ("AW24",)
    assert cagri[-1][1]["kollar"] == ("E1", "E3")
    cagri.clear()
    oyun.main(["para"])
    assert [a for a, _ in cagri] == ["kalibrasyon", "para"]      # kalibrasyon ızgaradan ÖNCE
    assert cagri[-1][1]["yollar"] == sabitler.YOLLAR
    assert cagri[-1][1]["kollar"] == sabitler.PARA_KOLLARI
    cagri.clear()
    oyun.main(["hepsi", "--olcek", "KUCUK"])
    assert [a for a, _ in cagri] == ["dogruluk", "kalibrasyon", "para"]
    assert all(a[1]["ortam"].olcek == "kucuk" for a in cagri if a[1])
    cagri.clear()
    oyun.main(["para", "--kontrolsuz"])          # spec §7: ızgara daraltması
    assert [a for a, _ in cagri] == ["para"] and cagri[-1][1]["kontrol"] is False


def test_main_bilinmeyen_kol_reddedilir(monkeypatch):
    monkeypatch.setattr(oyun, "para_izgarasi", lambda **a: {})
    monkeypatch.setattr(oyun, "kalibrasyonu_kur", lambda ortam: None)
    with pytest.raises(SystemExit):
        oyun.main(["para", "--kol", "E0"])


# ---------------------------------------------------------------------------
# markdown'ın iç adlarına bağımlılık (sessizce kopmasın)
# ---------------------------------------------------------------------------


def test_markdown_kapisi_bekledigimiz_gibi():
    """`EgriYol` markdown'ın `Yol`undan yalnız `ogrenilen`i devralıp değiştirir ve `kos_bir` kaydı
    `OLCUM_ALANLARI`nı taşır. markdown bu adları değiştirirse burada yüksek sesle kopar, para
    ızgarasında sessizce değil."""
    # `ogrenilen` DÜZ BİR İŞLEV olmalı: `cached_property` olsa `super().ogrenilen(sezon)` çağrılamaz
    # ve enjeksiyon sessizce kırılırdı. Beklenen tür bilerek dışarıdan verilir (`types.FunctionType`);
    # `type(md_oyun.Yol.ogrenilen)` yazılsaydı iddia nesnenin kendisinden türeyeceği için hiçbir tanımı
    # reddedemezdi — reddetmesi gereken `cached_property` dahil.
    assert isinstance(vars(md_oyun.Yol).get("ogrenilen"), types.FunctionType)
    for ad in ("lumoda", "takvim", "w", "_ogrenilenler"):
        assert isinstance(vars(md_oyun.Yol).get(ad), functools.cached_property), ad
    assert callable(md_oyun.kos_bir) and callable(md_oyun.kalibrasyon_oku)
    # Bağlı olduğumuz markdown içleri: biri yeniden adlandırılırsa ızgara saatler sonra değil burada kopar
    for ad in ("_kos_argumanlari", "_baglanti"):
        assert callable(getattr(md_oyun.Yol, ad)), ad
    for ad in ("_tablolar_var", "_saf"):
        assert callable(getattr(md_oyun, ad)), ad
    assert callable(olcutler._agirliklar)                     # `_pencere_agirligi`nin girdisi
    assert sabitler.TUKETICI in md_oyun.KOLLAR and sabitler.KONTROL in md_oyun.KOLLAR
    # `opt` eğriyi tüketir, `kural` tüketmez: para ölçütünün kurulduğu yer (K5)
    assert md_oyun.KOLLAR[sabitler.TUKETICI].eps is not None
    assert md_oyun.KOLLAR[sabitler.KONTROL].eps is None


def test_hakem_onbellegi_yoldan_bagimsiz(ortam):
    """Taşınan bulgu (G5): `hakem` önbelleği beş yolda **paylaşılıyor** (anahtarında yol yok), yani λ'nın
    yoldan bağımsız olduğu varsayılıyor (markdown `Yol.kahin_girdisi` de öyle varsayıyor) ama yollar 1–4
    için sınanmamıştı.

    Burada üç yerden sınanır — λ'nın yolu **görebileceği** bütün kapılar: (1) λ dünyadadır ve dünya
    `motor.dunya(olcek)`tir, imzasında yol yok; (2) markdown'ın `Yol.w`'si `self.yol`'u okumaz, bu yüzden
    beş yol aynı dünya nesnesini paylaşır (yol yalnız `simule_et`in `talep_tohumu`na girer); (3)
    `hakem.hesapla(w, sezon)` yalnız bu ikisinin işlevidir. Biri değişirse burada kopar; bu yüzden
    `hakem` önbelleğinin yola göre ayrılmaması bir varsayım değil, kodun okunan yapısıdır. `egilim`in
    önbellek anahtarı da yol taşımaz (dosya adı beş yolda aynı)."""
    assert list(inspect.signature(simulasyon.motor.dunya).parameters) == ["olcek"]
    w_kaynagi = inspect.getsource(vars(md_oyun.Yol)["w"].func)
    assert "yol" not in w_kaynagi, w_kaynagi
    assert list(inspect.signature(hakem.hesapla).parameters) == ["w", "sezon"]
    dunyalar = [md_oyun.Yol(p, ortam).w for p in sabitler.YOLLAR]
    assert all(d is dunyalar[0] for d in dunyalar)
    # `egilim` önbellek anahtarının girdileri de yalnız ortam ve sezon: dosya adı beş yolda aynı
    assert list(inspect.signature(hakem._anahtar).parameters) == ["ortam", "sezon"]


def test_evre_haftalari_ss25de_de_gecerli():
    """Taşınan bulgu (G6): evre/pencere haftaları tanı notunun **AW24** karar gününden türetildi ve aynı
    kural SS25'e uygulandı ama orada ölçülmedi. Yapısal yarısı burada: kural AW24'ün bilinen karar
    gününü (9 Aralık 2024) birebir yeniden üretir ve SS25'te de bozulmaz — pencere ve iki evre boş
    değil, sıralı, negatif hafta yok ve karar günü markdown'ın serbest karar penceresinin içinde.
    Ağırlık yarısı (pencerede gerçekten λ0 var mı) gerçek veride, doğruluk ızgarasında ölçülür."""
    aw = olcutler.SEZON_TARIHLERI["AW24"][1]
    karar = pd.Timestamp(aw[1]) - pd.Timedelta(days=pd.Timestamp(aw[1]).weekday()
                                               + 7 * olcutler.KARAR_HAFTA_ONCE)
    assert karar.date() == datetime.date(2024, 12, 9)            # tanı notunun karar günü
    for sezon, dalgalar in olcutler.SEZON_TARIHLERI.items():
        for dalga, (lansman, indirim, cikis) in dalgalar.items():
            e = olcutler.EVRELER[sezon][dalga]
            karar = pd.Timestamp(indirim) - pd.Timedelta(days=pd.Timestamp(indirim).weekday()
                                                         + 7 * olcutler.KARAR_HAFTA_ONCE)
            assert karar.weekday() == 0, (sezon, dalga)          # karar günü pazartesi
            assert pd.Timestamp(lansman) + pd.Timedelta(days=42) <= karar < pd.Timestamp(indirim), \
                (sezon, dalga)                                   # markdown'ın serbest penceresi içinde
            assert 0 <= e.pencere[0] < e.pencere[1] <= e.evre1[0], (sezon, dalga)
            assert e.evre1[0] < e.evre1[1] <= e.evre2[0] < e.evre2[1], (sezon, dalga)
            assert e.pencere[1] - e.pencere[0] == olcutler.PENCERE_HAFTA, (sezon, dalga)


# ---------------------------------------------------------------------------
# Eğri önbelleği (ölçülen 1 ULP sorunu)
# ---------------------------------------------------------------------------


def test_egri_onbellegi_ayni_baytlari_enjekte_eder(ortam, monkeypatch):
    """Ölçülen sorun: `maruziyet` DuckDB'nin **paralel** float toplamından gelir, toplama sırası
    koşudan koşuya değişir ve satırların bir bölümü 1 ULP farklı çıkar (ölçüldü 3,33e-16; KÜÇÜK yol 0
    AW24'te 11.652 satırın 218'i). E1 ve E2a bağışık (biri pandas toplamı, öteki dilimliyor), **E2b**
    maruziyeti sürekli değişken olarak kullandığı için eğrisi 4,44e-16 oynuyor ve
    `Ogrenilen.kimlik()` bit düzeyinde içerik özeti olduğundan koşu anahtarı değişiyordu: KÜÇÜK para
    ızgarasının ikinci koşumunda 10 E2b koşusunun 7'si önbellekten sürmedi, yeniden simüle edildi
    (katkılar birebir aynı çıktı — oynayan sonuç değil, yalnız anahtar).

    Önbellek bunu kapatır: ikinci çağrı eğriyi yeniden hesaplamaz, diskteki baytları okur, bu yüzden
    enjekte edilen `Ogrenilen`in kimliği (dolayısıyla koşu anahtarı) aynı kalır."""
    sayac = []
    oynak = [0.9]

    def oynayan_uret(ad, k, mar=None, **secenek):
        """Her çağrıda son biti oynayan üretici: E2b'nin ölçülen davranışının taklidi."""
        sayac.append(ad)
        oynak[0] = np.nextafter(oynak[0], np.inf)
        return egri_tablosu(oynak[0])

    monkeypatch.setattr(egri, "uret", oynayan_uret)
    girdi = sahte_yol_girdisi(0, (SEZON,))
    bir = oyun.egriler_al(0, SEZON, ("E2b",), ortam, girdi=girdi)["E2b"]
    iki = oyun.egriler_al(0, SEZON, ("E2b",), ortam, girdi=girdi)["E2b"]
    assert sayac == ["E2b"], "ikinci çağrı yeniden hesapladı: önbellek tutmuyor"
    assert bir.equals(iki)
    og = sentetik_ogrenilen(SEZON)
    assert dataclasses.replace(og, yasam=bir).kimlik() == dataclasses.replace(og, yasam=iki).kimlik()
    # İddia boş değil: üreticinin oynaklığı önbellek olmasa kimliği gerçekten değiştirirdi
    uc = oynayan_uret("E2b", None)
    assert not bir.equals(uc)
    assert dataclasses.replace(og, yasam=bir).kimlik() != dataclasses.replace(og, yasam=uc).kimlik()


def test_egri_onbellek_anahtari_kodu_ve_kaynagi_tasir(ortam, monkeypatch):
    """Önbellek anahtarı eğri kodunun özetini, yolun Lumoda anahtarını (v4 parmak izi + kütüphane
    sürümleri + markdown'ın simülasyon kodu), ölçeği, yolu, sezonu, kolu ve E2a seçeneklerini taşır.
    Biri değişince dosya adı değişir; yoksa bayat bir eğri sessizce enjekte edilirdi."""
    kaynak = oyun._kaynak_anahtari(0, ortam)
    y = oyun.egri_yolu(0, SEZON, "E2b", ortam, kaynak)
    assert y.name.startswith(f"E2b_{SEZON}_y0_") and y.suffix == ".parquet"
    assert y.parent == Path(ortam.cikti) / "egriler"
    baska = [oyun.egri_yolu(1, SEZON, "E2b", ortam, kaynak),           # yol
             oyun.egri_yolu(0, "AW24", "E2b", ortam, kaynak),          # sezon
             oyun.egri_yolu(0, SEZON, "E2a", ortam, kaynak),           # kol
             oyun.egri_yolu(0, SEZON, "E2b", ortam, kaynak + "x"),     # kaynak
             oyun.egri_yolu(0, SEZON, "E2a_d2_e50", ortam, kaynak)]    # E2a seçenekleri
    assert len({str(v) for v in [*baska, y]}) == len(baska) + 1
    # Sweep'in varsayılan hücresi varsayılan E2a'nın kendisidir: aynı özeti (aynı eğriyi) paylaşır.
    # Bu yalnız `egri`nin varsayılanları `sabitler`inkiyle aynı olduğu sürece doğru; o da sınanır.
    imza = inspect.signature(egri.e2a_katmanli).parameters
    assert imza["dilim_sayisi"].default == sabitler.MARUZIYET_DILIM
    assert imza["esik"].default == sabitler.MARUZIYET_ESIGI
    assert oyun.egri_yolu(0, SEZON, "E2a_d4_e200", ortam, kaynak).name.rsplit("_", 1)[1] == \
        oyun.egri_yolu(0, SEZON, "E2a", ortam, kaynak).name.rsplit("_", 1)[1]
    assert oyun.egri_yolu(0, SEZON, "E2a_d2_e200", ortam, kaynak).name.rsplit("_", 1)[1] != \
        oyun.egri_yolu(0, SEZON, "E2a", ortam, kaynak).name.rsplit("_", 1)[1]
    # Kod özeti: liste tam (yeni bir eğri modülü sessizce kapsam dışı kalmasın) ve her modül özete girer
    assert {m.__name__.rsplit(".", 1)[-1] for m in oyun.EGRI_MODULLERI} == \
        {"sabitler", "tipler", "kayit", "maruziyet", "egri", "hakem"}
    once = oyun.egri_kod_ozeti()
    for i in range(len(oyun.EGRI_MODULLERI)):
        eksik = oyun.EGRI_MODULLERI[:i] + oyun.EGRI_MODULLERI[i + 1:]
        assert oyun.egri_kod_ozeti(eksik) != once, oyun.EGRI_MODULLERI[i].__name__
    # markdown'ın öğrenme kodu da özettedir (E1 onun ürünü)
    monkeypatch.setattr(ogrenme, "_kod_ozeti", lambda *a, **k: "SAHTE")
    assert oyun.egri_kod_ozeti() != once


def test_dogruluk_izgarasi_onbellekli_egriyle_baglanti_acmaz(ortam, monkeypatch):
    """Doğruluk ızgarası eğrileri önbellekteyse yayımlanan bağlantıyı **hiç** açmaz (TAM'da yol başına
    ~8 dk). Para ızgarası açmak zorundadır (`Ogrenilen`in öteki alanları öğrenmeden gelir), bu yüzden
    `egriler_onbellekte` kısa devresi yalnız burada kullanılır."""
    monkeypatch.setattr(oyun, "egilim_al", lambda yol, sezon, ortam=None: oyuncak_egilim(sezon))
    monkeypatch.setattr(egri, "uret", lambda ad, k, mar=None, **s: egri_tablosu(0.9, boy=24))
    monkeypatch.setattr(hakem, "e3_kahin", lambda yol, sezon, ortam=None: egri_tablosu(0.85, boy=24))
    girdi_cagrisi = []

    def sayan(yol, sezonlar=sabitler.TEST_SEZONLARI, ortam=None, Y=None):
        girdi_cagrisi.append(int(yol))
        return sahte_yol_girdisi(yol, sezonlar)

    monkeypatch.setattr(oyun, "yol_girdisi", sayan)
    kollar = ("E1", "E2b", "E3")
    assert not oyun.egriler_onbellekte(0, ("AW24",), kollar, ortam)
    oyun.dogruluk_izgarasi(yollar=(0,), sezonlar=("AW24",), kollar=kollar, ortam=ortam)
    assert girdi_cagrisi == [0]
    assert oyun.egriler_onbellekte(0, ("AW24",), kollar, ortam)
    oyun.dogruluk_izgarasi(yollar=(0,), sezonlar=("AW24",), kollar=kollar, ortam=ortam)
    assert girdi_cagrisi == [0], "ikinci koşumda girdi yeniden kuruldu (bağlantı açıldı)"


@pytest.mark.veri
def test_devralinan_temel_ogrenme_markdownunkiyle_ayni(ortam):
    """`ogrenme_ver`in verdiği temel `Ogrenilen`, markdown'ın kendi `Yol.ogrenilen`'inin döndürdüğünün
    **alan alan** aynısı olmalı: para ızgarası üst sınıfın öğrenme adımını atlıyor (yayımlanan biçim yol
    başına bir kez kurulsun) ve bu ancak iki yol `ogrenme.ogren`i aynı argümanlarla çağırdığı sürece
    doğru. Biri (bitiş, kaynak kimliği, önbellek) ayrışırsa enjekte edilen temel markdown'ınkinden
    sessizce ayrılırdı. KÜÇÜK dünyada gerçek öğrenme koşar.

    Ölçüldü (yol 0 ve yol 2, iki sezon): kimlikler aynı, ayrışan alan yok."""
    for p in (0, 2):
        Y = md_oyun.Yol(p, ortam)
        girdi = oyun.yol_girdisi(p, sabitler.TEST_SEZONLARI, ortam)
        for s in sabitler.TEST_SEZONLARI:
            a, b = Y.ogrenilen(s), girdi.ogrenilenler[s]
            assert a is not b
            for f in dataclasses.fields(Ogrenilen):
                x, y = getattr(a, f.name), getattr(b, f.name)
                if isinstance(x, pd.DataFrame):
                    assert x.equals(y), (p, s, f.name)
                else:
                    assert x == y, (p, s, f.name)
            assert a.kimlik() == b.kimlik(), (p, s)


# ---------------------------------------------------------------------------
# Para ızgarası: YAYIN BİLEŞİMİ (dört kol + kural kontrolü)
# ---------------------------------------------------------------------------


def kalibrasyon_yaz(ortam) -> dict:
    """KÜÇÜK ızgara için sahte `kalibrasyon.json` (18 koşuluk gerçek kalibrasyon testte koşulmaz)."""
    md_oyun.al_oyun.json_yaz(ortam.kalibrasyon_yolu,
                             {"olcek": ortam.olcek, "kural": {"alfa": 1.0}, "tekduze": {"oran": 0.40}})
    return md_oyun.kalibrasyon_oku(ortam)


@pytest.fixture
def yayin_ortami(tmp_path, sahte_egriler):
    """Yayın bileşimini koşmak için kendi dizini: koşu önbelleği ve `oyun.json` öteki testlerle
    karışmasın (bu testler `kural` kolunu ve kalibrasyonu da koşar)."""
    o = md_oyun.Ortam(olcek="kucuk", onbellek=tmp_path / "kosular", cikti=tmp_path / "cikti",
                      ogrenme=tmp_path / "ogrenme")
    kalibrasyon_yaz(o)
    return o


def test_para_izgarasi_yayin_bilesimi(yayin_ortami):
    """**Para ızgarasının gerçekten koşacağı bileşim**: dört eğri kolu (`sabitler.PARA_KOLLARI`) ve
    `kural` kontrolü birlikte. Daraltılmış testler (`kontrol=False`, tek kol) `bedel_kaydi`'nın
    gövdesine hiç girmiyordu — `kollar != PARA_KOLLARI` olduğunda `{"not": ...}` notuna kısa devre
    yapıyor — yani manşetin kurulumu (`olcutler`→`katki` ve `yan_etki`→`ciro_farki_test_disi` anahtar
    adları, `_katki_tablosu`'nun `toplam_kaydi` çıktısı üstündeki biçimi) hiçbir iddiayla
    korunmuyordu. Üstelik o kod yolu 5 saatlik ızgarada ancak bir sezonun beş yolu da bittikten sonra
    çalışıyor; orada çıkacak bir `KeyError` bütün simülasyonlar bittikten sonra manşeti düşürürdü.

    Burada bir yol × bir sezon koşulur: `bedel[sezon]` gerçek bir sözlük olmalı (not değil, None
    değil), `kural` koşusu kayda girmeli ve `kural` kolu `ogrenilen`e hiç dokunmamalı
    (`kol_sec("", {})`'den sonra çağrılsa `KeyError` verirdi)."""
    o = yayin_ortami
    k = oyun.para_izgarasi(yollar=(0,), sezonlar=(SEZON,), kollar=sabitler.PARA_KOLLARI, ortam=o,
                           kontrol=True)
    beklenen = {"lumoda", "kural_" + SEZON} | {a + "_opt_" + SEZON for a in sabitler.PARA_KOLLARI}
    assert set(k["kosular"]) == beklenen
    kural = k["kosular"]["kural_" + SEZON]
    assert kural["kol"] == sabitler.KONTROL and kural["parametreler"]["alfa"] == 1.0
    assert "egri" not in kural and "egri_kimlik" not in kural          # kontrol kolu eğri görmez
    assert set(k["toplamlar"]["0"]) == {*sabitler.PARA_KOLLARI, sabitler.KONTROL, md_oyun.LUMODA}
    # `bedel_kaydi`'nın GÖVDESİ: not değil, None değil, manşet ve iki düzeltme ayrı anahtarda
    b = k["bedel"][SEZON]
    assert isinstance(b, dict) and "not" not in b, b
    assert set(b) == {"e3_eksi_e1", "e2a_eksi_e1", "e2b_eksi_e1", "yan_etki"}
    for ad in ("e3_eksi_e1", "e2a_eksi_e1", "e2b_eksi_e1"):
        assert set(b[ad]) == {"medyan", "yol_farklari", "yon", "yon_sayisi", "yol_sayisi"}
        assert b[ad]["yol_sayisi"] == 1 and list(b[ad]["yol_farklari"]) == ["0"]
        assert math.isfinite(b[ad]["medyan"])
    assert b["yan_etki"] is not None and math.isfinite(b["yan_etki"]["e3_eksi_e1"]["medyan"])
    # Manşet gerçekten E3 − E1: kayıttaki katkılardan elle kurulup karşılaştırılır (anahtar adları
    # yanlış olsa `bedel_kaydi` ya patlar ya başka sayı verir)
    katki = {a: k["kosular"][a + "_opt_" + SEZON]["olcutler"]["katki"] for a in sabitler.PARA_KOLLARI}
    assert b["e3_eksi_e1"]["medyan"] == pytest.approx(katki["E3"] - katki["E1"])
    assert b["e2a_eksi_e1"]["medyan"] == pytest.approx(katki["E2a"] - katki["E1"])
    assert b["e2b_eksi_e1"]["medyan"] == pytest.approx(katki["E2b"] - katki["E1"])
    yan = {a: k["kosular"][a + "_opt_" + SEZON]["yan_etki"]["ciro_farki_test_disi"]
           for a in sabitler.PARA_KOLLARI}
    assert b["yan_etki"]["e3_eksi_e1"]["medyan"] == pytest.approx(yan["E3"] - yan["E1"])
    # İki sezonun toplamı tek sezonla istenmez: eksik kol-yol varsa `None` kalır (yarım ızgara
    # sessizce yanlış manşet basmasın)
    assert k["bedel"]["toplam"] is not None


def test_para_izgarasi_kalibrasyonu_markdowna_yazmaz(yayin_ortami, monkeypatch):
    """`kalibrasyonu_kur` → `md_oyun.kalibrasyon(ortam)` markdown'ın **kendi yazıcısına** bir `Ortam`
    veren tek yol ve markdown ağacı testinin dışında kalıyordu. Burada o dal gerçekten çalışır
    (`kalibrasyon.json` silinir ki `FileNotFoundError` dalına girsin), markdown'ın ağacının
    değişmediği sınanır ve ikinci çağrının 18 koşuyu yeniden koşmadığı gösterilir."""
    o = yayin_ortami
    Path(o.kalibrasyon_yolu).unlink()
    cagri = []

    def sahte_kalibrasyon(ortam, *a, **k):
        cagri.append(ortam)
        md_oyun.al_oyun.json_yaz(ortam.kalibrasyon_yolu,
                                 {"olcek": ortam.olcek, "kural": {"alfa": 1.0},
                                  "tekduze": {"oran": 0.40}})
        return {}

    monkeypatch.setattr(md_oyun, "kalibrasyon", sahte_kalibrasyon)
    md = ortam_modulu.markdown_ciktisi()
    once = {y: agac(y) for y in (md, simulasyon.KOSU_DIZINI, Path(simulasyon.PAKET_KOKU))}
    kal = oyun.kalibrasyonu_kur(o)
    assert kal == {"kural": 1.0, "tekduze": 0.40}
    assert [x.cikti for x in cagri] == [o.cikti], "kalibrasyon vakanın çıktısına koşulmadı"
    assert {y: agac(y) for y in once} == once, "markdown'ın ağacı değişti"
    assert oyun.kalibrasyonu_kur(o) == kal and len(cagri) == 1      # ikincisi dosyayı okur


def test_para_izgarasi_ozetleyici_hatasi_izgarayi_durdurmaz(yayin_ortami, monkeypatch, caplog):
    """Koşu kaydı **önce** diske yazılır, özetleyiciler (`toplam_kaydi`, `bedel_kaydi`,
    `_egri_cakismasi`) sonra ve hataları yutulur: bir raporlama hatası 5 saatlik ızgarayı, bitmiş
    koşuların kaydını kaybederek durduramaz. Önceki sıra (`kosular[ad] = r` → üç özetleyici →
    `json_yaz`) bir istisnada hem son koşunun kaydını hem ızgaranın kalanını çöpe atıyordu."""
    import logging

    o = yayin_ortami

    def patlayan(*a, **k):
        raise KeyError("ozetleyici hatasi (sahte)")

    monkeypatch.setattr(oyun, "bedel_kaydi", patlayan)
    with caplog.at_level(logging.ERROR, logger=oyun.GUNLUK.name):
        k = oyun.para_izgarasi(yollar=(0,), sezonlar=(SEZON,), kollar=("E1", "E2a"), ortam=o,
                               kontrol=False)
    adlar = {"lumoda", "E1_opt_" + SEZON, "E2a_opt_" + SEZON}
    assert set(k["kosular"]) >= adlar, "özetleyici hatası ızgarayı durdurdu"
    diskte = json.loads(Path(o.oyun_yolu).read_text(encoding="utf-8"))
    assert set(diskte["kosular"]) >= adlar, "bitmiş koşular diske yazılmadı"
    assert "ozetleyici" in caplog.text and "KeyError" in caplog.text
    assert k.get("ozet_hatasi") and "bedel" in k["ozet_hatasi"]


def test_egri_onbellegi_bozuk_dosyayi_yeniden_hesaplar(ortam, monkeypatch, tmp_path):
    """Yarım ya da bozuk bir önbellek dosyası enjekte edilen eğriyi **bozmamalı**: okunamıyorsa eğri
    yeniden hesaplanır ve dosya düzgün hâliyle üzerine yazılır. Yazım atomiktir (geçici dosya + yer
    değiştirme), bu yüzden sert öldürülen bir ızgara da yarım dosya bırakmaz; bu test ikinci savunma
    hattını (okumanın bozuk dosyaya dayanması) sınar."""
    o = md_oyun.Ortam(olcek="kucuk", onbellek=tmp_path / "kosular", cikti=tmp_path / "cikti",
                      ogrenme=tmp_path / "ogrenme")
    sayac = []

    def sayan_uret(ad, k, mar=None, **secenek):
        sayac.append(ad)
        return egri_tablosu(0.9)

    monkeypatch.setattr(egri, "uret", sayan_uret)
    girdi = sahte_yol_girdisi(0, (SEZON,))
    bir = oyun.egriler_al(0, SEZON, ("E2b",), o, girdi=girdi)["E2b"]
    y = oyun.egri_yolu(0, SEZON, "E2b", o, oyun._kaynak_anahtari(0, o))
    assert y.exists() and sayac == ["E2b"]
    # Atomik yazım: dizinde yarım kalmış geçici dosya yok (ad deseni `_egri_yaz`'ınki)
    assert not list(y.parent.glob(".*yaziliyor*"))
    y.write_bytes(b"bu bir parquet degil")                 # bozuk dosya
    iki = oyun.egriler_al(0, SEZON, ("E2b",), o, girdi=girdi)["E2b"]
    assert sayac == ["E2b", "E2b"], "bozuk dosya yeniden hesaplamayı tetiklemedi"
    assert iki.equals(bir) and pd.read_parquet(y).equals(bir)   # dosya düzeltilmiş
    # Üçüncü çağrı artık önbellekten
    oyun.egriler_al(0, SEZON, ("E2b",), o, girdi=girdi)
    assert sayac == ["E2b", "E2b"]


def test_para_izgarasi_kesilse_de_bitmis_kosu_diskte(yayin_ortami, monkeypatch):
    """Özetleyicilerin hatası yutuluyor (`except Exception`) ama **yutulamayan** bir kesinti
    (`KeyboardInterrupt`, `SystemExit`: `BaseException`) ızgarayı durdurur. O durumda bile bitmiş
    koşunun kaydı diskte olmalı — kaydı özetten **önce** yazmanın savunduğu şey tam olarak bu.
    (`except Exception` tek başına bunu savunmaz: kesinti onu atlar.)"""
    o = yayin_ortami

    def kesen(*a, **k):
        raise KeyboardInterrupt("elle kesildi (sahte)")

    monkeypatch.setattr(oyun, "toplam_kaydi", kesen)
    with pytest.raises(KeyboardInterrupt):
        oyun.para_izgarasi(yollar=(0,), sezonlar=(SEZON,), kollar=("E1",), ortam=o, kontrol=False)
    diskte = json.loads(Path(o.oyun_yolu).read_text(encoding="utf-8"))
    assert "lumoda" in diskte["kosular"], "kesintide bitmiş koşunun kaydı diske yazılmamış"
    assert diskte["kosular"]["lumoda"]["anahtar"]


# ---------------------------------------------------------------------------
# `bedel_kaydi`'nın anahtar adları (sentetik: simülasyonsuz)
# ---------------------------------------------------------------------------


def bedel_girdisi(katki: dict, ciro: dict, yan: dict, sezon: str = SEZON, yol: int = 0) -> tuple:
    """Dört uydurma kol kaydı: `(kosular, toplamlar)`, `bedel_kaydi`'nın istediği en küçük biçimde.
    `katki`, `ciro_toplam` ve `yan_etki` yayılımları **birbirinden farklı** verilir."""
    kosular, toplamlar = {}, {str(yol): {}}
    for kol in sabitler.PARA_KOLLARI:
        ad = oyun.kosu_adi(yol, sabitler.TUKETICI, sezon, kol)
        olcut = {"katki": float(katki[kol]), "ciro_toplam": float(ciro[kol]),
                 "brut_kar": float(ciro[kol]) - 1.0, "arz_alis": 1.0}
        yan_blok = {"ciro_farki_test_disi": float(yan[kol]), "ciro_test_disi_lumoda": 10.0}
        kosular[ad] = {"ad": ad, "yol": yol, "kol": sabitler.TUKETICI, "sezon": sezon,
                       "olcutler": olcut, "yan_etki": yan_blok, "egri": kol}
        toplamlar[str(yol)][kol] = {"olcutler": olcut, "yan_etki": yan_blok, "gecerli": True,
                                    "kosular": [ad]}
    return kosular, toplamlar


def test_bedel_kaydi_katkiyi_okur_ciroyu_degil():
    """**Görev 7'den devralındı (M15).** `bedel_kaydi` manşeti `olcutler["katki"]`den kurar. Uçtan uca
    hiçbir iddia bunu `olcutler["ciro_toplam"]`den ayırt edemiyor: markdown'ın R4'ü gereği arz
    (`arz_alis`) kollar arası **bayt denki**, dolayısıyla katkı farkı = ciro farkı ve iki anahtar
    gerçek koşuda aynı sayıyı verir (ölçüldü: denk mutant). Anahtar adı bu yüzden yalnız o denklik
    sınıfına kadar çiviliydi.

    Burada `bedel_kaydi` düz bir `kosular` sözlüğüyle çağrılır ve dört uydurma kol kaydının `katki`
    ile `ciro_toplam` yayılımları **bilerek farklı** verilir: anahtar adı değişirse manşet başka bir
    sayı olur. Simülasyon yok, 3 dakika yok — bir saniyede ısırır."""
    katki = {"E1": 100.0, "E2a": 110.0, "E2b": 90.0, "E3": 150.0}
    ciro = {"E1": 1000.0, "E2a": 1500.0, "E2b": 1200.0, "E3": 1100.0}
    yan = {"E1": 5.0, "E2a": 9.0, "E2b": 1.0, "E3": 40.0}
    kosular, toplamlar = bedel_girdisi(katki, ciro, yan)
    b = oyun.bedel_kaydi(kosular, toplamlar, (0,), (SEZON,), sabitler.PARA_KOLLARI)
    assert "not" not in b[SEZON], b[SEZON]
    for sezon in (SEZON, "toplam"):
        for anahtar, kol in (("e3_eksi_e1", "E3"), ("e2a_eksi_e1", "E2a"), ("e2b_eksi_e1", "E2b")):
            beklenen = katki[kol] - katki["E1"]
            ciro_farki = ciro[kol] - ciro["E1"]
            assert beklenen != ciro_farki, "fikstür ayırt edici değil"
            assert b[sezon][anahtar]["medyan"] == pytest.approx(beklenen), (sezon, anahtar)
            assert b[sezon][anahtar]["medyan"] != pytest.approx(ciro_farki)
            # YAN ETKİ ayrı anahtarda ve manşetin sayısı değil
            assert b[sezon]["yan_etki"][anahtar]["medyan"] == pytest.approx(yan[kol] - yan["E1"])
            assert b[sezon]["yan_etki"][anahtar]["medyan"] != pytest.approx(beklenen)


def test_bedel_kaydi_eksik_kolu_sessiz_gecmez():
    """Bir kolun kaydı yoksa sezonun bedeli `None` kalır (yarım ızgara yanlış manşet basmasın) ve
    `toplam` da kurulmaz."""
    katki = {"E1": 100.0, "E2a": 110.0, "E2b": 90.0, "E3": 150.0}
    kosular, toplamlar = bedel_girdisi(katki, katki, katki)
    del kosular[oyun.kosu_adi(0, sabitler.TUKETICI, SEZON, "E2b")]
    del toplamlar["0"]["E2b"]
    b = oyun.bedel_kaydi(kosular, toplamlar, (0,), (SEZON,), sabitler.PARA_KOLLARI)
    assert b[SEZON] is None and b["toplam"] is None

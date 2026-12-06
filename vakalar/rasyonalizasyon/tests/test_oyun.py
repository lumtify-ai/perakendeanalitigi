"""`rasyonalizasyon.oyun`: ızgara, kolların girdileri, yolun öğrenmesi, `olc`'un koşmaması, R19 durması.

KÜÇÜK dünya, geçici önbellek (oturumun `onbellek`'i: yol 0 Lumoda koşusu orada) ve geçici çıktı dizini.
KÜÇÜK'te yol 0 da yayımlanan v4'ten değil kendi Lumoda koşusunun yayımlanan biçiminden öğrenir (TAM v4 başka
dünyadır).
"""

import json
import shutil

import duckdb
import pandas as pd
import pytest
from allocation import motor

from rasyonalizasyon import gecis, hakem, kaynak, kural, model, oyun, sabitler, simulasyon


@pytest.fixture(scope="module")
def ortam(onbellek, tmp_path_factory):
    return oyun.Ortam(olcek="kucuk", onbellek=onbellek, cikti=tmp_path_factory.mktemp("oyun_cikti"))


@pytest.fixture(scope="module")
def Y0(ortam):
    return oyun.Yol(0, ortam)


@pytest.fixture(scope="module")
def Y1(ortam):
    return oyun.Yol(1, ortam)


# ---------------------------------------------------------------------------
# Izgara
# ---------------------------------------------------------------------------


def test_izgara_listesi():
    y0, yollar, der = (oyun.izgara(b) for b in ("yol0", "yollar", "derinlik"))
    assert len(y0) == 1 + 4 * 2 and len(yollar) == 4 * (1 + 4 * 2) and len(der) == 2 * 5 * 2
    assert y0[0] == oyun.Kosum(yol=0, sezon=None, kol="lumoda", derinlik=None) and y0[0].ad == "lumoda"
    assert {k.yol for k in y0} == {0} and {k.yol for k in yollar} == {1, 2, 3, 4}
    assert {k.yol for k in der} == set(sabitler.YOLLAR)
    for liste in (y0, yollar):
        assert {k.kol for k in liste} == set(sabitler.KOLLAR)
        assert all(k.derinlik is None for k in liste)
        assert {k.sezon for k in liste if k.kol != "lumoda"} == set(sabitler.OYUN_SEZONLARI)
    assert {k.kol for k in der} == {"kural"} and {k.derinlik for k in der} == {0.05, 0.20}
    adlar = [k.ad for b in oyun.BLOKLAR for k in oyun.izgara(b)]
    assert len(adlar) == len(set(adlar)) == 65
    assert oyun.Kosum(2, "SS25", "kahin_talep").ad == "y2_kahin_talep_SS25"
    assert oyun.Kosum(0, "AW24", "kural", 0.05).ad == "kural_d05_AW24"
    assert oyun.Kosum(3, "AW24", "kural", 0.2).ad == "y3_kural_d20_AW24"
    assert oyun.Kosum(4, None, "lumoda").ad == "y4_lumoda"
    with pytest.raises(ValueError):
        oyun.izgara("hepsi_degil")
    for yanlis in (dict(yol=0, sezon="AW23", kol="kural"), dict(yol=0, sezon="AW24", kol="lumoda"),
                   dict(yol=0, sezon=None, kol="kural"), dict(yol=5, sezon="AW24", kol="kural"),
                   dict(yol=0, sezon="AW24", kol="model", derinlik=0.05),
                   dict(yol=0, sezon="AW24", kol="kural", derinlik=sabitler.KURAL_DERINLIK),
                   dict(yol=0, sezon="AW24", kol="kural", derinlik=0.3), dict(yol=0, sezon="AW24", kol="yok")):
        with pytest.raises(ValueError):
            oyun.Kosum(**yanlis)


# ---------------------------------------------------------------------------
# Kolların girdileri
# ---------------------------------------------------------------------------


def test_kahin_girdisi_hakemden(Y0):
    """`kahin_talep` kolunun `Girdi.talep`'i yolun Lumoda koşusundan `hakem.gercek_talep`; `model` kolununki None
    (kendi kestirimi), payı yolun `gecis_payi`'si; `kahin_pay`'in payı `hakem.gercek_pay()`, talebi None."""
    s = "AW24"
    gm, gt, gp = (Y0.girdi(oyun.Kosum(0, s, kol)) for kol in ("model", "kahin_talep", "kahin_pay"))
    assert gm.talep is None and gp.talep is None
    pd.testing.assert_series_equal(gt.talep, hakem.gercek_talep(Y0.lumoda, s))
    pd.testing.assert_frame_equal(gm.pay, Y0.pay(s))
    pd.testing.assert_frame_equal(gt.pay, Y0.pay(s))
    pd.testing.assert_frame_equal(gp.pay, hakem.gercek_pay())
    assert set(Y0.pay(s)["kaynak"]) <= {"alt_kategori", "zincir"}
    for g in (gt, gp):
        pd.testing.assert_frame_equal(g.adaylar, gm.adaylar)
        pd.testing.assert_series_equal(g.marj, gm.marj)
    # Çarpan: model kolununki modelin kendi çarpanı; kuralınki kural.kes
    assert oyun.carpan_kur(oyun.Kosum(0, s, "model"), Y0) == model.carpan(gm, model.degerle(gm))
    assert oyun.carpan_kur(oyun.Kosum(0, s, "kural"), Y0) == kural.kes(gm.adaylar)
    assert oyun.carpan_kur(oyun.Kosum(0, s, "kural", 0.2), Y0) == kural.kes(gm.adaylar, 0.2)
    assert oyun.carpan_kur(oyun.Kosum(0, None, "lumoda"), Y0) is None


def test_yol_ogrenmesi_kendi_lumodasindan(Y0, Y1, tmp_path):
    """Yol p'de kararın bütün girdileri (adaylar, geçmiş, marj, geçiş payı) o yolun Lumoda koşusunun yayımlanan
    biçiminden: bağımsız kurulan aynı biçimle birebir, yol 0'ınkinden farklı (başka müşteri akışı)."""
    s = "AW24"
    assert Y1.lumoda.meta["talep_tohumu"] is not None and Y1.lumoda.meta["anahtar"] != Y0.lumoda.meta["anahtar"]
    assert Y1.kaynak_kimligi == f"kosu:{Y1.lumoda.meta['anahtar']}"
    assert Y0.kaynak_kimligi == f"kosu:{Y0.lumoda.meta['anahtar']}"       # KÜÇÜK: yayımlanan v4 değil
    con = duckdb.connect(str(simulasyon.yayimlanan(Y1.lumoda, tmp_path)), read_only=True)
    try:
        t = kaynak.karar_ani(con, s)
        pay = gecis.gecis_payi(kaynak.grup_durumlari(con, t), kaynak.gunluk_satis(con, t))
        g = model.girdi_kur(con, s, pay=pay)
    finally:
        con.close()
    g1, g0 = Y1.girdi(oyun.Kosum(1, s, "model")), Y0.girdi(oyun.Kosum(0, s, "model"))
    pd.testing.assert_frame_equal(Y1.pay(s), pay)
    pd.testing.assert_frame_equal(g1.adaylar, g.adaylar)
    pd.testing.assert_frame_equal(g1.gecmis, g.gecmis)
    pd.testing.assert_series_equal(g1.marj, g.marj)
    assert not g1.gecmis["satis_adet_t"].equals(g0.gecmis["satis_adet_t"])
    pd.testing.assert_series_equal(Y1.girdi(oyun.Kosum(1, s, "kahin_talep")).talep, hakem.gercek_talep(Y1.lumoda, s))
    # Geçiş girdileri (yol, sezon) başına diskte: ikinci Yol nesnesi okur, aynı payı verir
    pd.testing.assert_frame_equal(oyun.Yol(1, Y1.ortam).pay(s), pay)


# ---------------------------------------------------------------------------
# Izgara koşusu ve ölçüm
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def yol0_olculdu(ortam):
    oyun.kos_izgara("yol0", ortam, dur=False)
    oyun.olc(ortam, yol=0, bloklar=("yol0",))
    return json.loads(ortam.oyun_yolu.read_text(encoding="utf-8"))


def test_yol0_olcumu(yol0_olculdu, ortam):
    o = yol0_olculdu
    adlar = {k.ad for k in oyun.izgara("yol0")}
    assert adlar <= set(o["kosular"])
    lum = o["kosular"]["lumoda"]
    assert set(lum["sezonlar"]) == set(sabitler.OYUN_SEZONLARI)
    for s in sabitler.OYUN_SEZONLARI:
        assert all(lum["sezonlar"][s]["korunum"].values())
        k = o["kosular"][f"kural_{s}"]
        assert k["kesilen_sayi"] == len(k["kesilen"]) > 0 and not k["lumoda_ile_ayni"]
        assert all(k["korunum"].values()) and set(k["korunum"]) >= {"kesilen_bos", "kesilen_indirimsiz"}
        assert k["artis"]["artan_option"] == 0                  # kural kalanların alımını değiştirmez
        assert k["katki_fark"] == pytest.approx(k["katki"]["katki"] - lum["sezonlar"][s]["katki"]["katki"])
        assert k["teshis"]["kesilen_sayi"] == k["kesilen_sayi"]
        for kol in ("model", "kahin_talep", "kahin_pay"):
            m = o["kosular"][f"{kol}_{s}"]
            assert m["degerle_ozeti"]["n"] > 0 and m["degerle_ozeti"]["kes"] == m["kesilen_sayi"]
            assert m["korunum"] and all(m["korunum"].values())
            if m["kesilen_sayi"] == 0:                         # hiç kesmeyen kol Lumoda'nın kendisidir
                assert m["lumoda_ile_ayni"] and m["anahtar"] == lum["anahtar"] and m["katki_fark"] == 0.0
        b = o["bedel"]["kural"][s]
        assert b["farklar"] == {"0": pytest.approx(k["katki_fark"])} and b["yollar"] == 1
    assert set(o["yollar"]["0"]["gecis_hatasi"]) == set(sabitler.OYUN_SEZONLARI)
    # Ruling R20: KÜÇÜK dünyada kahin_talep hiç kesmiyor; bu bulgudur, durdurma değil (model, kahin_pay gibi kaydedilir)
    assert o["durdur"] == []
    satirlar = [json.loads(x) for x in ortam.ilerleme_yolu.read_text(encoding="utf-8").splitlines()]
    assert {s["ad"] for s in satirlar} >= adlar


def test_olc_kosmaz(yol0_olculdu, ortam, tmp_path):
    """`olc` önbellekte olmayan koşuyu koşmaz: hata verir, önbelleğe dizin eklemez. Oturumun önbelleği ve çıktısı
    bozulmasın diye kopyalarında."""
    ortam = oyun.Ortam(olcek=ortam.olcek, onbellek=shutil.copytree(ortam.onbellek, tmp_path / "kosular"),
                       cikti=shutil.copytree(ortam.cikti, tmp_path / "cikti"))
    oyun.olc(ortam, yol=0, bloklar=("yol0",))                    # kopyada her şey yerinde: ölçer
    dizinler = sorted(p.name for p in ortam.onbellek.iterdir())
    with pytest.raises(LookupError, match="kural_d05_AW24"):
        oyun.olc(ortam, yol=0)                                     # derinlik bloğu koşulmadı: karar kaydı yok
    kural_ss = [p for p in ortam.onbellek.iterdir() if p.name.startswith("kural_SS25_")]
    assert len(kural_ss) == 1
    shutil.rmtree(kural_ss[0])
    with pytest.raises(LookupError, match="kural_SS25"):
        oyun.olc(ortam, yol=0, bloklar=("yol0",), zorla=True)
    assert sorted(p.name for p in ortam.onbellek.iterdir()) == sorted(set(dizinler) - {kural_ss[0].name})


def test_kahin_karari_lumoda_anahtarina_bagli(Y0, ortam):
    """Karar kaydı yolun Lumoda anahtarına bağlıdır: TAM yol 0'da kaynak kimliği v4 dosyasınındır, ama `kahin_talep`'in
    talebi Lumoda koşusundan gelir. Lumoda yeni anahtar alırsa (kaynak kimliği aynı kalsa da) kayıt bayattır; anahtarı
    olmayan eski kayıt da."""
    ks = oyun.Kosum(0, "AW24", "kahin_talep")
    k = Y0.karar(ks)
    assert k["lumoda_anahtar"] == Y0.lumoda_anahtari == Y0.lumoda.meta["anahtar"]
    assert Y0.kayitli_karar(ks) == k
    Y = oyun.Yol(0, ortam)
    Y.__dict__["kaynak_kimligi"] = Y0.kaynak_kimligi            # TAM yol 0 gibi: kaynak Lumoda'dan bağımsız
    assert Y.kayitli_karar(ks) == k
    Y.__dict__["lumoda_anahtari"] = "0" * 64                     # simülasyon kodu değişti: Lumoda'nın yeni anahtarı
    assert Y.kayitli_karar(ks) is None
    eski = {a: v for a, v in k.items() if a != "lumoda_anahtar"}
    yol = Y0.karar_yolu(ks)
    yedek = yol.read_text(encoding="utf-8")
    try:
        yol.write_text(json.dumps(eski, ensure_ascii=False), encoding="utf-8")
        assert Y0.kayitli_karar(ks) is None                      # Lumoda anahtarsız eski kayıt bayat
    finally:
        yol.write_text(yedek, encoding="utf-8")


def test_r19_durur(ortam, monkeypatch):
    """Ruling R19/R20: yalnız `kural` hiç kesmezse ızgara durur; `model`, `kahin_pay` ve `kahin_talep`'in sıfır
    kesmesi bulgudur, durdurmaz (korunum düşerse yine durur)."""
    assert oyun.DURAN_KOLLAR == ("kural",)
    monkeypatch.setattr(kural, "kes", lambda adaylar, derinlik=sabitler.KURAL_DERINLIK: {})
    o = oyun.Ortam(olcek=ortam.olcek, onbellek=ortam.onbellek, cikti=ortam.cikti / "r19")
    with pytest.raises(oyun.Durdur, match="kural_AW24"):
        oyun.kos_izgara("yol0", o)
    assert oyun.durdurmalar({"kosular": {"model_AW24": {"kol": "model", "kesilen_sayi": 0,
                                                       "korunum": {"a": True}}}}) == []
    for kol in ("kahin_talep", "kahin_pay"):
        assert oyun.durdurmalar({"kosular": {f"{kol}_SS25": {"kol": kol, "kesilen_sayi": 0,
                                                             "korunum": {"a": True}}}}) == []
    assert oyun.durdurmalar({"kosular": {"kural_SS25": {"kol": "kural", "kesilen_sayi": 0,
                                                        "korunum": {"a": True}}}}) == ["kural_SS25: hiç option kesmedi"]
    assert oyun.durdurmalar({"kosular": {"x": {"kol": "kahin_pay", "kesilen_sayi": 3,
                                               "korunum": {"kesilen_bos": False}}}}) != []


def test_main_cli_argumanlari():
    a = oyun.arguman_cozucu().parse_args(["izgara", "--blok", "yollar", "--blok", "derinlik", "--olc"])
    assert a.blok == ["yollar", "derinlik"] and a.olc and a.olcek == "TAM"
    a = oyun.arguman_cozucu().parse_args(["olc", "--yol", "0", "--olcek", "kucuk"])
    assert a.yol == 0 and a.olcek == "KUCUK"
    assert motor.OLCEKLER  # ölçek adları motorunkiler

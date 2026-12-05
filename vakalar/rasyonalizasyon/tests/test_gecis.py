"""`rasyonalizasyon.gecis`: geçiş payı kestirimi oyuncak akışta (pay bilinir) ve yayımlanan v4'te (`veri`).

Oyuncak akış motorun ikame adımının gözlenen biçimini taklit eder: her (mağaza, alt kategori, fiyat segmenti)
grubunda birkaç Collection option'ı ve bir Basic option'ı vardır; her option'ın gün durumu `olaylar`'dadır
(`kaynak.grup_durumlari` gibi). Collection option'ları rastgele tükenir (tükendiği gün `tukenen`, sonra `bos`,
bir süre sonra yeniden `stoklu`). Option stoksuzken günlük talebinin `pay`'ı grubun stoklu option'larına,
onların talebi ağırlığıyla geçer (tek tur); kalanı kaybolur. Talep `λ_option × mağaza çarpanı × mevsim(gün)`;
mevsim bütün mağazalarda ortaktır. Basic ya hep stokludur ya da (`basic="ikmal"`) kendisi tükenir ve grubunda
bir Collection option'ı tükendiğinin ertesi günü yeniden stoklanır (aynı ikmal; gerçek veride eşlerin olayla
birlikte değişen stoğunun oyuncağı). Kestirici payı yalnız `olaylar` ve `satis`'ten görür.
"""

import numpy as np
import pandas as pd
import pytest

from rasyonalizasyon import gecis
from rasyonalizasyon.sabitler import GECIS_EN_AZ_OLAY

SUTUNLAR = ["alt_kategori", "pay", "olay_sayisi", "kaynak"]
BAS = pd.Timestamp("2023-01-02")


def akis(paylar: dict[str, float], *, magaza: int = 40, gun: int = 240, option: int = 4,
         mevsim=None, tehlike: float = 0.03, tehlike_mevsimle: bool = False, bosluk: float = 10.0,
         magazalar: dict[str, int] | None = None, basic: str = "hep", basic_carpan: float = 1.0,
         basic_tehlike: float = 0.08, tohum: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(olaylar, satis): `kaynak.grup_durumlari` ve `kaynak.gunluk_satis` biçiminde oyuncak akış.

    `paylar` alt kategori → gerçek geçiş payı; her alt kategoride iki fiyat segmenti, segment başına
    `option` Collection option'ı + bir Basic option'ı. `mevsim(d)` ortak talep çarpanı (varsayılan 1);
    `tehlike` stoklu option'ın günlük tükenme olasılığı (`tehlike_mevsimle`: mevsimle orantılı, yani
    olaylar talebin yükseldiği günlere yığılır); `bosluk` tükenen option'ın ortalama boş kalma süresi
    (gün). `magazalar` alt kategori → o alt kategorinin satıldığı mağaza sayısı (varsayılan hepsi).
    `basic`: "hep" (hep stoklu) ya da "ikmal" (günlük `basic_tehlike` olasılıkla tükenir; grubun bir
    Collection option'ı tükendiğinin ertesi günü ya da 40 gün sonra yeniden stoklanır); `basic_carpan`
    Basic'in talep çarpanı."""
    rng = np.random.default_rng(tohum)
    d = np.arange(gun)
    s = np.ones(gun) if mevsim is None else np.asarray([mevsim(x) for x in d], dtype=float)
    olay_satir, satis_satir = [], []
    gunler = BAS + pd.to_timedelta(d, unit="D")
    for ak, pay in paylar.items():
        n_mag = magaza if magazalar is None else magazalar.get(ak, magaza)
        for fs in ("giris", "orta"):
            ids = [f"{ak}-{fs}-{i}" for i in range(option)] + [f"{ak}-{fs}-B"]
            k = option + 1
            baz = rng.uniform(0.8, 2.5, k)
            baz[-1] *= basic_carpan
            for m in range(n_mag):
                mid = f"M{m + 1:03d}"
                lam_ = baz[:, None] * rng.uniform(0.6, 1.4) * s[None, :]          # (k, gün)
                # durum: 0 stoklu, 1 tükenen, 2 boş; Basic (son satır) hep stoklu
                dur = np.zeros((k, gun), dtype=np.int8)
                for i in range(option):
                    st = 0
                    for g in range(gun):
                        if st == 0:
                            h = tehlike * (s[g] / s.mean() if tehlike_mevsimle else 1.0)
                            if rng.random() < h:
                                dur[i, g], st = 1, int(rng.geometric(1 / bosluk))   # tükenir, sonra boş
                        else:
                            dur[i, g] = 2
                            st -= 1
                if basic == "ikmal":
                    tuk = (dur[:option] == 1).any(axis=0)
                    bos_gun = 0
                    for g in range(gun):
                        if bos_gun == 0:
                            if rng.random() < basic_tehlike:
                                dur[-1, g], bos_gun = 1, 1
                        elif (g > 0 and tuk[g - 1]) or bos_gun > 40:
                            bos_gun = 0                                            # ikmal: stoklu
                        else:
                            dur[-1, g] = 2
                            bos_gun += 1
                stoklu = dur == 0
                # karşılanmayan talep: tükenen gün yarısı, boş gün tamamı
                karsilanmayan = lam_ * np.where(dur == 1, 0.5, np.where(dur == 2, 1.0, 0.0))
                giden = pay * karsilanmayan.sum(axis=0)                               # (gün,)
                agirlik = lam_ * stoklu
                toplam = agirlik.sum(axis=0)
                gelen = np.divide(giden * agirlik, toplam, out=np.zeros_like(agirlik), where=toplam > 0)
                beklenen = np.where(dur == 1, 0.5 * lam_, np.where(stoklu, lam_ + gelen, 0.0))
                adet = rng.poisson(beklenen)
                for i in range(k):
                    for g in np.flatnonzero(adet[i]):
                        satis_satir.append((mid, ids[i], ak, fs, gunler[g], int(adet[i, g])))
                    line = "Collection" if i < option else "Basic"
                    for g in range(gun):
                        olay_satir.append((mid, ids[i], line, ak, fs, gunler[g],
                                           ("stoklu", "tukenen", "bos")[dur[i, g]]))
    olaylar = pd.DataFrame(olay_satir, columns=["magaza_id", "option_id", "line", "alt_kategori",
                                                "fiyat_segmenti", "gun", "durum"])
    satis = pd.DataFrame(satis_satir, columns=["magaza_id", "option_id", "alt_kategori", "fiyat_segmenti",
                                               "gun", "adet"])
    return olaylar, satis


def _satir(p: pd.DataFrame, ak: str) -> pd.Series:
    return p.set_index("alt_kategori").loc[ak]


def test_bilinen_payi_geri_kazanir():
    """Pay 0,30 (ve 0,15) ile üretilen akışta kestirim gerçeğe 0,05'ten yakın; kendi payını alır."""
    olaylar, satis = akis({"Tişört": 0.30, "Mont": 0.15}, tohum=1)
    p = gecis.gecis_payi(olaylar, satis)
    assert list(p.columns) == SUTUNLAR
    assert list(p["alt_kategori"]) == ["Mont", "Tişört"]
    print("\n" + p.to_string())
    for ak, dogru in (("Tişört", 0.30), ("Mont", 0.15)):
        r = _satir(p, ak)
        assert r["kaynak"] == "alt_kategori" and r["olay_sayisi"] >= GECIS_EN_AZ_OLAY
        assert abs(r["pay"] - dogru) < 0.05, (ak, r["pay"])
    assert p["olay_sayisi"].dtype.kind == "i"


def test_ikame_yoksa_sifira_yakin():
    olaylar, satis = akis({"Tişört": 0.0, "Mont": 0.0}, tohum=2)
    p = gecis.gecis_payi(olaylar, satis)
    print("\n" + p.to_string())
    assert (p["kaynak"] == "alt_kategori").all()
    assert (p["pay"].abs() < 0.05).all(), p
    assert ((p["pay"] >= 0) & (p["pay"] <= 1)).all()


def test_az_olayda_zincir_payina_duser():
    """Review Focus: olayı `en_az_olay`'ın altında kalan alt kategori hata vermez, zincirin havuzlanmış
    payını alır ve `kaynak='zincir'` diye işaretlenir; olay sayısı yine raporlanır."""
    olaylar, satis = akis({"Tişört": 0.30, "Mont": 0.30, "Kemer": 0.30},
                          magazalar={"Kemer": 2}, tohum=3)
    p = gecis.gecis_payi(olaylar, satis)
    print("\n" + p.to_string())
    kemer = _satir(p, "Kemer")
    assert 0 < kemer["olay_sayisi"] < GECIS_EN_AZ_OLAY
    assert kemer["kaynak"] == "zincir"
    assert (p.loc[p["alt_kategori"] != "Kemer", "kaynak"] == "alt_kategori").all()
    # zincir payı = bütün olayların havuzu: en_az_olay hiçbir alt kategoriye yetmezse herkes onu alır
    hepsi = gecis.gecis_payi(olaylar, satis, en_az_olay=10**9)
    assert (hepsi["kaynak"] == "zincir").all() and hepsi["pay"].nunique() == 1
    assert kemer["pay"] == hepsi["pay"].iloc[0]
    assert abs(kemer["pay"] - 0.30) < 0.05
    assert list(hepsi["olay_sayisi"]) == list(p["olay_sayisi"])
    # eşik 0: her alt kategori kendi payını alır (Kemer'in gürültülü kendi kestirimi)
    kendi = gecis.gecis_payi(olaylar, satis, en_az_olay=0)
    assert (kendi["kaynak"] == "alt_kategori").all()


def test_olaysiz_alt_kategori_zincire_duser():
    """Hiç olayı olmayan (yalnız satışta görünen) alt kategori de satırda: olay 0, zincir payı."""
    olaylar, satis = akis({"Tişört": 0.30, "Mont": 0.30}, tohum=4)
    ek = satis[satis["alt_kategori"] == "Mont"].assign(alt_kategori="Şal",
                                                        option_id=lambda x: "Ş" + x["option_id"])
    p = gecis.gecis_payi(olaylar, pd.concat([satis, ek], ignore_index=True))
    sal = _satir(p, "Şal")
    assert sal["olay_sayisi"] == 0 and sal["kaynak"] == "zincir"


def mevsim(d):
    """1'den 4'e hızlı yükseliş (gün 120 dolayında)."""
    return 1.0 + 3.0 / (1.0 + np.exp(-(d - 120) / 8.0))


def test_grup_disi_kontrol_mevsimi_dusurur():
    """Bütün grubun aynı anda yükseldiği bir mevsim (olaylar da yükselişe yığılır) pay yazmaz: ikame yokken
    kontrolsüz önce/sonra farkı büyük bir pay gösterir, grup dışı kontrol onu siler."""
    olaylar, satis = akis({"Tişört": 0.0, "Mont": 0.0, "Kazak": 0.0}, mevsim=mevsim, tehlike_mevsimle=True,
                          tohum=5)
    kontrollu = gecis.gecis_payi(olaylar, satis)
    kontrolsuz = gecis.gecis_payi(olaylar, satis, kontrol=False)
    print("\n" + kontrollu.to_string() + "\n" + kontrolsuz.to_string())
    assert (kontrollu["pay"] < 0.05).all(), kontrollu
    assert (kontrolsuz["pay"] - kontrollu["pay"] > 0.08).all(), kontrolsuz          # mevsim pay gibi görünürdü


def test_mevsimde_bilinen_pay():
    """Aynı mevsimde pay 0,30 da geri gelir (kontrol payı silmez, yalnız mevsimi)."""
    olaylar, satis = akis({"Tişört": 0.30, "Mont": 0.30, "Kazak": 0.30}, mevsim=mevsim, tehlike_mevsimle=True,
                          tohum=6)
    p = gecis.gecis_payi(olaylar, satis)
    print("\n" + p.to_string())
    assert (abs(p["pay"] - 0.30) < 0.05).all(), p


def test_cok_bosluklu_grupta_pay():
    """Option'ların yarısı boşken (uzun boşluklar) kestirim gerçeğe yakın kalır: A boşalınca öbür boşlukların
    geçen talebinden A'nın aldığı pay da eşlere gider; doz (U ÷ stoklu talep) bunu taşır."""
    olaylar, satis = akis({"Tişört": 0.30, "Mont": 0.30, "Kazak": 0.30}, bosluk=40, tohum=20)
    assert (olaylar["durum"] != "stoklu").mean() > 0.40
    p = gecis.gecis_payi(olaylar, satis, en_az_olay=10**9)
    print(f"\n{p['pay'].iloc[0]:.3f}")
    assert abs(p["pay"].iloc[0] - 0.30) < 0.05


def _eski(e: pd.DataFrame) -> float:
    """İlk sürümün ham kestirimi: bütün eşlerin (stoğu değişenler dahil) farkı ÷ A'nın hızı."""
    return float((e["n_sonra"] * (e["es_sonra"] - e["es_once"] * e["oran"])).sum()
                 / (e["n_sonra"] * e["hiz"] * e["oran"]).sum())


@pytest.mark.parametrize("pay", [0.30, 0.0])
def test_olayla_ikmal_alan_es_payi_bozmaz(pay):
    """R8 tanısının oyuncağı: grubun çok satan Basic'i kendisi tükenir ve grupta bir Collection option'ı
    tükendiğinin ertesi günü ikmal alır. Bütün eşlerin farkı (ilk sürüm) Basic'in dönüşünü ikame sanar ve payı
    şişirir (pay 0'da bile); kararlı eşler + doz gerçeği bulur."""
    olaylar, satis = akis({"Tişört": pay, "Mont": pay, "Kazak": pay}, basic="ikmal", basic_carpan=4.0,
                          tohum=30)
    e = gecis.olay_tablosu(olaylar, satis)
    yeni, eski = gecis.tahmin(e), _eski(e)
    print(f"\npay {pay}: yeni {yeni:.3f}, eski {eski:.3f}, olay {len(e)}")
    assert eski - pay > 0.20
    assert abs(yeni - pay) < 0.05


def test_tahmin_satissiz_grupta_tanimli():
    """Öncesinde grubun stoklu satışı sıfırsa doz 0 sayılır (NaN değil); öbür olay payı belirler."""
    e = pd.DataFrame({"n_sonra": [5, 5], "kararli_once": [2.0, 2.0], "oran": [1.0, 1.0],
                      "kayip_once": [0.0, 0.0], "grup_once": [0.0, 4.0], "kayip_sonra": [0.0, 0.0],
                      "hiz": [1.0, 1.0], "es_sonra": [3.0, 3.0], "artis": [1.0, 1.0]})
    p = gecis.tahmin(e)
    assert np.isfinite(p) and 0 < p < 1


def test_asiri_kontrol_orani_olayi_dusurur():
    """Bir mağazanın trafiği bir günde on katına çıkınca o mağazadaki olayların `oran`'ı kontrolün değil
    sıçramanın ölçüsüdür; [1/3, 3] dışındakiler düşer, kalanların hepsi sınır içindedir."""
    olaylar, satis = akis({"Tişört": 0.30, "Mont": 0.30, "Kazak": 0.30}, magaza=12, tohum=40)
    sicrama = (satis["magaza_id"] == "M001") & (satis["gun"] >= BAS + pd.Timedelta(days=120))
    satis.loc[sicrama, "adet"] *= 10
    e = gecis.olay_tablosu(olaylar, satis)
    assert e["oran"].between(1 / gecis.ORAN_SINIRI, gecis.ORAN_SINIRI).all()
    eski = gecis.ORAN_SINIRI
    try:
        gecis.ORAN_SINIRI = np.inf
        e_sinirsiz = gecis.olay_tablosu(olaylar, satis)
    finally:
        gecis.ORAN_SINIRI = eski
    assert (e_sinirsiz["oran"] > gecis.ORAN_SINIRI).sum() > 0
    assert len(e) < len(e_sinirsiz)


def test_kararli_es_yoksa_olay_sayilmaz():
    """Grupta iki pencerede de stoklu kalan eş yoksa (burada hiç eş yok) olay kestirime girmez: artış
    okunacak yer yoktur."""
    tek_o, tek_s = akis({"Tişört": 0.30}, magaza=6, option=1, tohum=7)
    tek_s = tek_s[~tek_s["option_id"].str.endswith("-B")]                 # tek option'lı gruplar
    tek_o = tek_o[~tek_o["option_id"].str.endswith("-B")]
    olaylar, satis = akis({"Mont": 0.30}, magaza=6, tohum=7)
    p = gecis.gecis_payi(pd.concat([tek_o, olaylar]), pd.concat([tek_s, satis]), en_az_olay=0)
    assert (tek_o["durum"] == "tukenen").sum() > 0                       # tükenme var, ölçülebilir olay yok
    assert _satir(p, "Tişört")["olay_sayisi"] == 0
    assert _satir(p, "Tişört")["kaynak"] == "zincir"
    assert _satir(p, "Mont")["olay_sayisi"] > 0


def test_girdi_sirasindan_bagimsiz():
    olaylar, satis = akis({"Tişört": 0.30, "Mont": 0.15}, magaza=12, tohum=8)
    a = gecis.gecis_payi(olaylar, satis)
    b = gecis.gecis_payi(olaylar.sample(frac=1, random_state=1), satis.sample(frac=1, random_state=2))
    pd.testing.assert_frame_equal(a, b)


def test_bos_olaylar_hata():
    olaylar, satis = akis({"Tişört": 0.30}, magaza=2, tohum=9)
    with pytest.raises(ValueError, match="olay"):
        gecis.gecis_payi(olaylar.iloc[0:0], satis)


# ------------------------------------------------------------------ yayımlanan v4


@pytest.mark.veri
@pytest.mark.parametrize("sezon", ["AW24", "SS25"])
def test_gercek_veri_paylari(sezon):
    """Karar anında alt kategori başına pay ve olay sayısı (gerçekle karşılaştırma Görev 6'da)."""
    import time

    from perakende_analitik import kaynak as ok

    from rasyonalizasyon import kaynak
    if not ok.VARSAYILAN_YOL.exists():
        pytest.skip("v4 verisi yok")
    con = ok.baglan()
    try:
        t = kaynak.karar_ani(con, sezon)
        t0 = time.perf_counter()
        olaylar = kaynak.grup_durumlari(con, t)
        satis = kaynak.gunluk_satis(con, t)
        t1 = time.perf_counter()
        p = gecis.gecis_payi(olaylar, satis)
        t2 = time.perf_counter()
    finally:
        con.close()
    print(f"\n{sezon} t={t}: okuma {t1 - t0:.0f} sn, kestirim {t2 - t1:.1f} sn; "
          f"{olaylar['magaza_id'].nunique()} mağaza\n" + p.to_string())
    assert list(p.columns) == SUTUNLAR
    assert set(olaylar["alt_kategori"]) <= set(p["alt_kategori"])
    assert ((p["pay"] >= 0) & (p["pay"] <= 1)).all()
    assert p["olay_sayisi"].sum() > 0

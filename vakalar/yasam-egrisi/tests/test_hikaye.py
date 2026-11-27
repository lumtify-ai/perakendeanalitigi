"""Hikâyenin sahnesi (`yasam_egrisi.hikaye`) ve demo senaryoları (`senaryolar.py`).

İki ayrı şey sınanır:

1. **Sahne adayları.** `hikaye.sahne_cizelgesi` saf bir işlev: bir `hakem.Egilim` ve bir eğri tablosu
   alır, option × mağaza hücrelerinin E1 ÷ gerçek oranlarını çıkarır. Bu yüzden oranların ve
   `fazla_beklenen_adet`in tanımı **enjekte edilmiş** küçük tablolarla elle hesaplanıp sınanır (veriye
   ihtiyaç yok); `veri` işaretli testler aynı tanımın gerçek v4 ölçümünde ne verdiğini sınar.
2. **Demo senaryoları.** Her değerin `cikti/rapor.txt`'te **basıldığı gibi** geçtiği sınanır: demo
   dosyası raporu okuyarak üretilir, hesap yapmaz.

Kalıcı kural K-A: `dersi_tasiyanlar` süzgeci (E1 gerçeğin üstünde **ve** fazla beklenen adet ≥ 1)
gerçek veride iş yapıyor — SS25 Kazak çizelgesinde E1'in gerçeğin **altında** kaldığı hücreler var
ve aday listesine girmiyorlar. Süzgeç kodundan kesilince test düşer.
"""

import json
import re
from pathlib import Path

import pandas as pd
import pytest

import senaryolar
from yasam_egrisi import hakem, hikaye, olcutler

KOK = Path(__file__).resolve().parents[1]
GERCEK_RAPOR = KOK / "cikti" / "rapor.txt"


def _rapor_yok(ne: str) -> str:
    """Atlama gerekçesi **neyin denetlenmediğini** söyler (`test_rapor.py`'nin kalıbı).

    `cikti/` .gitignore'da: temiz bir kopyada rapor yok ve kökene bakan testler atlanır. Gerekçe
    yalnız "rapor yok" derse, yayımlanan JSON'un rapordan geldiği **hiç sınanmamışken** koşum yeşil
    geçer — K-A'nın yasakladığı "yapı gereği geçen sınama"nın atlama kılığındaki biçimi (tur 6,
    R34)."""
    return (f"cikti/rapor.txt yok (`cikti/` .gitignore'da): {ne} DENETLENMEDİ — yayımlanan demo "
            "JSON'unun kökeni bu koşumda sınanmamış sayılır; rapor `python rapor.py` ile üretilir")


# Enjekte edilen sahne: pencere hafta 0–1, evre 2 hafta 4–6 (yarı açık aralıklar)
EVRE = olcutler.Evre(pencere=(0, 2), evre1=(3, 4), evre2=(4, 7))
EVRELER = {1: EVRE}
ALT, UST = "Kazak", "Üst Giyim"


def egilim_tablosu(hucreler: dict) -> hakem.Egilim:
    """`{(option, mağaza): {hafta: (gun, lam0, lam0_egilim)}}` → enjekte edilebilir `Egilim`."""
    satir = []
    for (opt, mag), haftalar in hucreler.items():
        for hafta, (gun, lam0, egilim) in haftalar.items():
            satir.append({"option_id": opt, "magaza_id": mag, "dalga": 1, "alt_kategori": ALT,
                          "ust_kategori": UST, "hafta": hafta, "gun": gun, "lam0": lam0,
                          "lam0_egilim": egilim})
    return hakem.Egilim(pd.DataFrame(satir), {"sezon": "AW24"})


def egri_tablosu(carpanlar: list[float]) -> pd.DataFrame:
    return pd.DataFrame([{"sezon_tipi": "AW", "duzey": "alt_kategori", "grup": ALT, "dalga": 1,
                          "hafta": h, "carpan": c, "kaynak": "alt_kategori"}
                         for h, c in enumerate(carpanlar)])


# Pencere (hafta 0–1) günlük eğilim hızı 10 (140 ÷ 14), günlük λ0 hızı 25 (350 ÷ 14): λ0 eğilimin
# sabit katı DEĞİL, çünkü iki sayıyı karıştıran bir uygulama o zaman ayırt edilemezdi. Evre 2
# haftalarının (4–6) günlük eğilimi 5 · 2 · 1 → gerçek oran 0,5 · 0,2 · 0,1. Eğri pencerede 1,0,
# evre 2'de 0,8.
DUSEN = {0: (7, 140.0, 70.0), 1: (7, 210.0, 70.0), 2: (7, 140.0, 70.0), 3: (7, 140.0, 70.0),
         4: (7, 70.0, 35.0), 5: (7, 28.0, 14.0), 6: (7, 14.0, 7.0)}
# Aynı pencere, ama evre 2'nin ilk haftasında gerçek E1'in **üstünde** (günlük eğilim 20 → 2,0)
KESIKLI = dict(DUSEN) | {4: (7, 280.0, 140.0)}
EGRI = egri_tablosu([1.0, 1.0, 1.0, 1.0, 0.8, 0.8, 0.8])


def test_cizelge_oranlari_ve_fazla_adedi_tanimdan():
    """Elle hesap: `e1_oran` = evre 2 eğri ortalaması ÷ pencere ortalaması = 0,8 ÷ 1,0; `gercek_oran`
    = evre 2 günlük eğilimi ÷ pencere günlük eğilimi = (56 ÷ 21) ÷ 10 = 0,267; `hafta` = fazlanın en
    büyük olduğu evre 2 haftası (6: 0,8 − 0,1); `fazla_beklenen_adet` = Σ fazla × pencere günlük λ0 ×
    haftanın günü = (0,3 + 0,6 + 0,7) × 25 × 7 = 280."""
    c = hikaye.sahne_cizelgesi(egilim_tablosu({("OPT1", "M001"): DUSEN}), EGRI, evreler=EVRELER)
    assert list(c.columns) == list(hikaye.CIZELGE_SUTUNLARI)
    assert len(c) == 1
    r = c.iloc[0]
    assert (r["option_id"], r["magaza_id"], int(r["dalga"])) == ("OPT1", "M001", 1)
    assert r["e1_oran"] == 0.8
    assert r["gercek_oran"] == 0.267
    assert r["fazla"] == 0.533
    assert int(r["hafta"]) == 6
    assert int(r["fazla_beklenen_adet"]) == 280
    assert int(r["ustte_hafta"]) == 3 and int(r["evre2_hafta"]) == 3
    assert r["pencere_lam0"] == 350.0 and r["evre2_lam0"] == 112.0


def test_fazla_beklenen_adet_yalniz_ustte_kalan_haftalari_sayar():
    """Fazla adet haftalıktır ve **negatif haftalar sayılmaz**: E1'in gerçeğin altında kaldığı hafta
    öbür haftaların fazlasını eritemez (eritirse "bu kadar adet fazla beklendi" cümlesi yanlış
    olur). Elle hesap: (0,6 + 0,7) × 25 × 7 = 227,5 → 228; kırpma olmasa (−1,2 + 0,6 + 0,7) × 175
    = 17,5 → 18 çıkardı."""
    c = hikaye.sahne_cizelgesi(egilim_tablosu({("OPT4", "M001"): KESIKLI}), EGRI, evreler=EVRELER)
    r = c.iloc[0]
    assert int(r["fazla_beklenen_adet"]) == 228, r
    assert int(r["ustte_hafta"]) == 2 and int(r["evre2_hafta"]) == 3, r
    assert int(r["hafta"]) == 6 and r["gercek_oran"] == 0.767, r


def test_e1_gercegin_altindaysa_ve_adet_yoksa_aday_olmaz():
    """Süzgeç (K-A): dersi taşımayan hücre aday listesine girmez, ama **çizelgede** durur (çizelge
    ölçümün kendisi, süzgeç seçimdir). İki ayrı sebep ayrı ayrı sınanır."""
    yukselen = dict(DUSEN) | {4: (7, 280.0, 140.0), 5: (7, 280.0, 140.0), 6: (7, 280.0, 140.0)}
    kucuk = {h: (g, l / 2000.0, e) for h, (g, l, e) in DUSEN.items()}
    # Havuzda gerçek E1'in **üstünde** (ilk hafta on kat), ama iki haftada altında: adet süzgeci
    # bunu tutar, işaret süzgeci düşürür — iki süzgecin ayrı ayrı gerektiğini gösteren hücre
    karisik = dict(DUSEN) | {4: (7, 1400.0, 700.0)}
    e = egilim_tablosu({("OPT1", "M001"): DUSEN, ("OPT2", "M001"): yukselen,
                        ("OPT3", "M001"): kucuk, ("OPT5", "M001"): karisik})
    c = hikaye.sahne_cizelgesi(e, EGRI, evreler=EVRELER)
    assert len(c) == 4
    kayit = c.set_index("option_id")
    assert kayit.loc["OPT2", "fazla"] < 0, kayit.loc["OPT2"]       # gerçek E1'in üstünde
    assert int(kayit.loc["OPT3", "fazla_beklenen_adet"]) == 0, kayit.loc["OPT3"]
    assert kayit.loc["OPT5", "fazla"] < 0 and int(kayit.loc["OPT5", "fazla_beklenen_adet"]) == 228, \
        kayit.loc["OPT5"]
    uygun = hikaye.dersi_tasiyanlar(c)
    assert list(uygun["option_id"]) == ["OPT1"], uygun


def test_adet_sutununun_adi_olctugu_seyi_soyluyor():
    """**Tur 6, R29.** Sütun `satilmayan_adet` adıyla doğmuştu; ölçtüğü şey bir **bakiye değil**, hiç
    var olmamış talebin adedi. "Satılmayan adet" adı yazıyı "351 adet rafta kaldı" cümlesine
    çağırıyordu ve o cümle yanlış olurdu. Ad geri dönerse bu test düşer."""
    adlar = set(hikaye.SUTUNLAR) | set(hikaye.CIZELGE_SUTUNLARI) | set(hikaye.SIRA)
    assert "fazla_beklenen_adet" in hikaye.SUTUNLAR and "fazla_beklenen_adet" in hikaye.SIRA
    assert not [a for a in adlar if "satilmay" in a or "satılmay" in a], sorted(adlar)
    # Tanım modül notunda durmak zorunda: ad kısa, ölçülen şey kısa adla anlatılamıyor
    assert "stok bakiyesi değil" in hikaye.__doc__
    assert "fazla_beklenen_adet = Σ_evre2" in hikaye.__doc__


def test_sirala_basilan_oranlardan_ve_option_basina_tek():
    """Sıralama **basılan** iki sütundan kurulur (fazla = e1_oran − gercek_oran, üç ondalık) ve eşit
    fazlada fazla beklenen adet büyük olan öne geçer; aday listesi option başına tek hücredir, çünkü
    ölçülen fazla option-dalga düzeyinde aynıdır (mağaza yalnız ölçeği değiştirir)."""
    cz = pd.DataFrame([
        {"option_id": "A", "magaza_id": "M1", "e1_oran": 0.6, "gercek_oran": 0.2, "fazla": 0.4,
         "fazla_beklenen_adet": 10},
        {"option_id": "A", "magaza_id": "M2", "e1_oran": 0.6, "gercek_oran": 0.2, "fazla": 0.4,
         "fazla_beklenen_adet": 90},
        {"option_id": "B", "magaza_id": "M3", "e1_oran": 0.6, "gercek_oran": 0.1, "fazla": 0.5,
         "fazla_beklenen_adet": 5},
    ])
    assert list(hikaye.sirala(cz)["magaza_id"]) == ["M3", "M2"]
    assert list(hikaye.sirala(cz, tek_option=False)["magaza_id"]) == ["M3", "M2", "M1"]


# ---------------------------------------------------------------------------
# Gerçek ölçüm
# ---------------------------------------------------------------------------

veri = pytest.mark.veri


@veri
def test_adaylar_kazak_ve_siralama():
    """Adaylar Kazak alt kategorisindedir (F4), sütunlar brief'in listesi ve sıralama basılan iki
    orandan kurulabilir: her satırın `e1_oran − gercek_oran`ı bir sonrakinden küçük olamaz."""
    d = hikaye.sahne_adaylari(yol=0, sezon="AW24", n=5)
    assert list(d.columns) == list(hikaye.SUTUNLAR)
    assert len(d) == 5
    assert d["option_id"].nunique() == 5, d
    fazlalar = [round(a - b, 3) for a, b in zip(d["e1_oran"], d["gercek_oran"])]
    assert fazlalar == sorted(fazlalar, reverse=True), fazlalar
    assert all(x > 0 for x in fazlalar), fazlalar
    assert all(hikaye.ALT_KATEGORI in ad for ad in d["ad"]), list(d["ad"])
    assert all(d["fazla_beklenen_adet"] >= 1)
    assert all(isinstance(x, str) and x for x in d["magaza_ad"]), list(d["magaza_ad"])


@veri
def test_sahne_dersi_tasir():
    """Seçilen sahne dersi taşımalı: E1 gerçeğin **üstünde** ve fazla beklenen adet > 0. Süzgecin iş
    yaptığı da gösterilir: SS25 Kazak çizelgesinde E1'in gerçeğin altında kaldığı hücreler var
    (fazla ≤ 0), `dersi_tasiyanlar` onları düşürüyor ve hiçbir aday listesine girmiyorlar."""
    d = hikaye.sahne_adaylari(yol=0, sezon="AW24", n=5)
    sahne = d.iloc[0]
    assert sahne["e1_oran"] > sahne["gercek_oran"], sahne
    assert int(sahne["fazla_beklenen_adet"]) > 0, sahne

    cizelge = hikaye.sahne_cizelgesi(hakem.egilim(0, "SS25"), hikaye.e1_egrisi(0, "SS25"))
    assert (cizelge["fazla"] <= 0).any(), "SS25 çizelgesinde süzgecin düşüreceği hücre yok"
    uygun = hikaye.dersi_tasiyanlar(cizelge)
    assert (uygun["fazla"] > 0).all() and (uygun["fazla_beklenen_adet"] >= 1).all()
    assert len(uygun) < len(cizelge)
    for satir in hikaye.sirala(uygun, tek_option=False).itertuples():
        assert satir.e1_oran > satir.gercek_oran and satir.fazla_beklenen_adet >= 1, satir


# ---------------------------------------------------------------------------
# Demo senaryoları
# ---------------------------------------------------------------------------


def test_demo_kombinasyonlari_ve_kartlari_tam():
    """Demo sözleşmesi: anahtar sayısı parametre değerlerinin çarpımı, kart kümesi `KARTLAR`."""
    icerik = json.loads(senaryolar.HEDEF.read_text(encoding="utf-8"))
    beklenen = 1
    for p in icerik["parametreler"]:
        beklenen *= len(p["degerler"])
    assert len(icerik["sonuclar"]) == beklenen
    for anahtar, hucre in icerik["sonuclar"].items():
        assert list(hucre["ozet"]) == list(senaryolar.KARTLAR), anahtar


def test_demo_sezon_kodu_ve_tarih_basmaz():
    """Site yazım kuralı: demo dosyasında sezon kodu, yıl ve takvim tarihi geçmez (dosya sayfanın
    HTML'ine giriyor)."""
    metin = senaryolar.HEDEF.read_text(encoding="utf-8")
    for yasak in ("AW24", "SS25", "AW23", "SS24", "AW", "SS"):
        assert yasak not in metin, yasak
    assert not re.search(r"\b(19|20)\d{2}\b", metin), re.search(r"\b(19|20)\d{2}\b", metin)


@pytest.mark.skipif(not GERCEK_RAPOR.is_file(),
                    reason=_rapor_yok("demo dosyasındaki her değerin raporda BASILDIĞI GİBİ geçtiği"))
def test_demo_degerleri_rapordan():
    """**Her** demo değeri `cikti/rapor.txt`'te basıldığı gibi geçer: demo raporu okur, hesap yapmaz.
    Uydurma ya da başka haneye yuvarlanmış bir sayı buradan düşer."""
    rapor_metni = GERCEK_RAPOR.read_text(encoding="utf-8")
    icerik = json.loads(senaryolar.HEDEF.read_text(encoding="utf-8"))
    for anahtar, hucre in icerik["sonuclar"].items():
        for kart, deger in hucre["ozet"].items():
            basili = senaryolar.turkce(deger, senaryolar.KARTLAR[kart]["ondalik"])
            assert re.search(rf"(?<![\d,.]){re.escape(basili)}(?![\d,.])", rapor_metni), \
                f"{anahtar} {kart}: {basili} raporda yok"


#  kart → (raporun bloğu, satırın sonundaki sayı adedi, o kuyrukta kaçıncı sayı). `senaryolar`
#  sütunu **başlıktan** bulur; buradaki konum sayımı bağımsız ikinci yoldur, böylece "değer raporda
#  geçiyor" testinin kaçıracağı hata (yanlış sütunu okumak — komşu hücre de raporda basılı bir
#  sayıdır) yakalanır. `kol × ölçüt` kuyruğu: WAPE, simetrik WAPE, evre 1 ve evre 2 yanlılığı,
#  kuyruk ort, kuyruk medyan, kuyruk n, kapsam. `opt` katkısı kuyruğu: beş yol + yol medyanı.
KART_KONUMLARI = {"wape": ("kol × ölçüt", 8, 0), "simetrik_wape": ("kol × ölçüt", 8, 1),
                  "evre2_yanlilik": ("kol × ölçüt", 8, 3), "kuyruk_ort": ("kol × ölçüt", 8, 4),
                  "katki_mtl": ("`opt` katkısı (M TL)", 6, 0)}


@pytest.mark.skipif(not GERCEK_RAPOR.is_file(),
                    reason=_rapor_yok("her kartın raporun DOĞRU SÜTUNUNDAN geldiği (komşu sütun da "
                                      "raporda basılı bir sayıdır)"))
def test_demo_kartlari_dogru_sutundan():
    """Değerin raporda geçmesi yetmez, **doğru hücre** olmalı: komşu sütun da raporda basılı bir
    sayıdır. Bu test aynı hücreyi bağımsız bir yolla (satır sonundan sayarak) okur; `senaryolar`
    sütunu başlık adından bulur."""
    rapor_metni = GERCEK_RAPOR.read_text(encoding="utf-8")
    icerik = json.loads(senaryolar.HEDEF.read_text(encoding="utf-8"))
    assert set(KART_KONUMLARI) == set(senaryolar.KARTLAR)
    for anahtar, hucre in icerik["sonuclar"].items():
        kol, sezon = anahtar.split("|")
        for kart, deger in hucre["ozet"].items():
            blok_adi, kuyruk, sira = KART_KONUMLARI[kart]
            blok = senaryolar.blok(rapor_metni, f"{blok_adi} — {senaryolar.SEZONLAR[sezon]}")
            satir = [x for x in blok.splitlines() if x.split()[:1] == [kol]][0]
            sayilar = [p for p in satir.split() if senaryolar.SAYI.match(p)][-kuyruk:]
            assert senaryolar.sayi(sayilar[sira]) == deger, (anahtar, kart, sayilar)


def test_demo_kahin_kolu_hatasiz():
    """Raporun bulgusu demoda da durmak zorunda: kahin (E3) tanım gereği hatasız (WAPE 0, yanlılık
    1) ama katkısı E1'in **altında** — demo bu çelişkiyi tek ekranda gösteriyor.

    Atlama **yok**: bu test yalnız depoya commit'lenmiş JSON'u okuyor, raporu okumuyor; `skipif`
    takmak onu temiz bir kopyada gereksizce atlatırdı (tur 6, R34)."""
    icerik = json.loads(senaryolar.HEDEF.read_text(encoding="utf-8"))
    for sezon in senaryolar.SEZONLAR:
        kahin = icerik["sonuclar"][f"E3|{sezon}"]["ozet"]
        bugun = icerik["sonuclar"][f"E1|{sezon}"]["ozet"]
        assert kahin["wape"] == 0 and kahin["simetrik_wape"] == 0, kahin
        assert kahin["evre2_yanlilik"] == 1 and kahin["kuyruk_ort"] == 0, kahin
        assert bugun["wape"] > 0, bugun
        assert kahin["katki_mtl"] < bugun["katki_mtl"], (sezon, kahin, bugun)


@pytest.mark.skipif(not GERCEK_RAPOR.is_file(),
                    reason=_rapor_yok("depodaki demo dosyasının rapordan BAYT BAYT yeniden "
                                      "üretilebildiği (yani elle düzenlenmediği)"))
def test_demo_yeniden_uretilebilir():
    """Dosya rapordan yeniden üretilince bayt bayt aynı çıkar (sürüm içeriğin özeti)."""
    yeniden = senaryolar.uret(GERCEK_RAPOR.read_text(encoding="utf-8"))
    assert senaryolar.metin(yeniden) + "\n" == senaryolar.HEDEF.read_text(encoding="utf-8")

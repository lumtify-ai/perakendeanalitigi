"""Rapor (`rapor.py`): sahte koşu (`sahte_kosu.py`) üstünde manşet kuralı, eşleşik fark, başabaş, biçim, tazelik."""

import re
import statistics

import pytest
import sahte_kosu
from perakende_analitik.sayi_denetimi import GECERLI, SAYI

import rapor
from toplama_opt import sabitler as s

BOLUMLER = ("KEŞİF", "LUMODA", "SÜRENİN PARÇALARI", "PARAMETRELER", "KALİBRASYON", "ANA TABLO", "YOLLAR", "MANŞET", "YILLAR",
            "GEÇ SİPARİŞLER", "K1", "K2", "K3", "K4", "K5", "DUYARLILIK", "ARABANIN DOLULUĞU", "SINIR", "TAM ÇÖZÜME UZAKLIK", "SAHNE", "DEMO", "ÜÇ YIL",
            "SONRADAN", "KAZANCIN AYRIŞTIRILMASI", "VARDİYA SONRASI ÇALIŞMA", "SINIRLAR", "KORUNUM")


def _kos(tmp_path, capsys, k, demo=None):
    kod = rapor.main(["--kosu", str(sahte_kosu.yaz(tmp_path, k, demo))])
    c = capsys.readouterr()
    return kod, c.out, c.err


def _bolum(metin, ad):
    m = re.search(rf"=== {ad} ===\n(.*?)(?=\n=== |\Z)", metin, re.S)
    assert m, ad
    return m.group(1)


def _gec(k, ad, yol, alan, sayi):
    """Kolun yoldaki geç sayısını iki yılda da değiştirir; histogram ve yapısal pay geçle tutarlı kalır."""
    for y in k["yillar"].values():
        o = y[ad][yol]
        o[alan] = sayi
        if alan == "kesimi_kacan_online":
            o["gec_kalan_dk"], o["yapisal_gec"] = [0] * 3 + [sayi] + [0] * (len(o["gec_kalan_dk"]) - 4), 0


def test_butun_bolumler(tmp_path, capsys):
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    assert re.findall(r"^=== (.*) ===$", out, re.M) == list(BOLUMLER)
    assert not re.search(r"\bnan\b", out) and "None" not in out and "—" not in _bolum(out, "ANA TABLO").split("\n", 2)[2]


def test_manset_en_az_saatli_gecen(tmp_path, capsys):
    """K3 daha az saatli olsa da geç kaldığı için giremez."""
    k = sahte_kosu.kosu()
    for y in k["yillar"].values():
        for o in y["K3"].values():
            for alan in ("toplayici_saat", "sikisiksiz_saat", "yurume_saat"):
                o[alan] -= 20000.0
            o["saat_magaza"] -= 20000.0
            o["hafta_saat"][0] -= 20000.0
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.yeniden(k))
    assert kod == 0, err
    m = _bolum(out, "MANŞET")
    assert "manşet kolu: K5" in m and "koşulu geçen kollar (az saatliden): K5, K4, K1" in m


def test_mesai_satirlari(tmp_path, capsys):
    """Mesai Lumoda'yı aşıyorsa KALİBRASYON'da (2023) ve ANA TABLO'da (manşet dönemi) yazar; MANŞET'te aynı fark bir de
    mesai 1,5 sayılarak basılır, manşeti ve asıl farkı değiştirmez."""
    k = sahte_kosu.kosu()
    kal = k["kalibrasyon"]["kollar"]["K4"]
    kal["tablo"][1] |= {"mesai_saat": 777.0, "bedel": kal["tablo"][1]["saat"] + 388.5}
    k["ikibinuc"]["K4"][0]["mesai_sonrasi_saat"] = 777.0
    for y in k["yillar"].values():
        for ad in ("K3", "K5"):
            for o in y[ad].values():
                o["mesai_sonrasi_saat"] += 1000.0
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.yeniden(k))
    assert kod == 0, err
    k3, k4, k5 = (next(x for x in _bolum(out, "KALİBRASYON").split("\n--- ") if x.startswith(f"{ad} ")) for ad in ("K3", "K4", "K5"))
    assert "pay tuttu; sonra başlayan tur saati Lumoda'yı aşıyor" in k4 and "777,0" in k4
    assert "aşıyor" not in k3 + k5 and "pay tutmadı" in k3
    ana = {x.split()[0]: x for x in _bolum(out, "ANA TABLO").splitlines() if re.match(r"  K\d", x)}
    assert ana["K3"].endswith("2023'te pay tutmadı; sonra başlayan tur saati Lumoda'yı aşıyor") and ana["K5"].endswith("  sonra başlayan tur saati Lumoda'yı aşıyor")
    assert ana["K1"].endswith("5/5") and ana["K4"].endswith("5/5")
    m, lum = k["manset"]["K5"], k["manset"]["K0"]
    fark = statistics.median(m[y]["toplayici_saat"] - lum[y]["toplayici_saat"] for y in s.YOLLAR)
    b = _bolum(out, "MANŞET")
    assert f"  fark {rapor.s(fark)} saat" in b and f"sonra başlayan turların saati 1,5 sayılsa fark {rapor.s(fark + 1000)} saat" in b


def test_gecen_kol_yoksa_rapor(tmp_path, capsys):
    k = sahte_kosu.kosu()
    for ad in s.KOL_SIRASI[1:]:
        _gec(k, ad, 3, "kesimi_kacan_magaza", 21)
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.yeniden(k))
    assert kod == 0, err
    m = _bolum(out, "MANŞET")
    assert "bu koşulla kazanç yok" in m and "manşet kolu" not in m
    assert "K5" in _bolum(out, "SINIR") and "K5" in _bolum(out, "SAHNE")


def test_manset_k2_ise(tmp_path, capsys):
    k = sahte_kosu.kosu()
    for ad in ("K1", "K3", "K4", "K5"):
        _gec(k, ad, 0, "kesimi_kacan_magaza", 99)
    for yol in s.YOLLAR:
        _gec(k, "K2", yol, "kesimi_kacan_online", 90)
    k = sahte_kosu.yeniden(k)
    assert k["manset_kolu"] == "K2"
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    assert "manşet kolu: K2" in out and _bolum(out, "DUYARLILIK").count("--- K2 Gruplama ---") == 1  # duyarlılıkta bir kez


def test_gecemeyen_kol_yol_asimi(tmp_path, capsys):
    """Geçemeyen kol hangi yolda, hangi sayıda, kaç emirle aştığıyla yazılır."""
    k = sahte_kosu.kosu()
    _gec(k, "K5", 1, "kesimi_kacan_magaza", 25)
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.yeniden(k))
    assert kod == 0, err
    m = _bolum(out, "MANŞET")
    lum = sum(y["K0"][1]["kesimi_kacan_magaza"] for y in k["yillar"].values())
    assert f"K5 Birleşik: 4/5 yolda tutuyor; geç mağaza aşımı yol 1'de +{50 - lum}" in m and "manşet kolu: K4" in m


def test_fark_yol_basina_eslesik(tmp_path, capsys):
    """Fark yol başına eşlenir, sonra medyanı alınır: medyanların farkı değildir. İş ve sıkışıklık payı da öyle."""
    k = sahte_kosu.kosu()
    for yol, fark in zip(s.YOLLAR, (9000.0, 0.0, 0.0, 0.0, 0.0)):
        o = k["yillar"]["2024"]["K5"][yol]
        for alan in ("toplayici_saat", "sikisiksiz_saat", "yurume_saat", "saat_magaza"):
            o[alan] += fark
        o["hafta_saat"][0] += fark
    sahte_kosu.yeniden(k)
    m, lum = k["manset"]["K5"], k["manset"]["K0"]
    fark = statistics.median(m[y]["toplayici_saat"] - lum[y]["toplayici_saat"] for y in s.YOLLAR)
    is_ = statistics.median(m[y]["sikisiksiz_saat"] - lum[y]["sikisiksiz_saat"] for y in s.YOLLAR)
    medyanlar = statistics.median(o["toplayici_saat"] for o in m.values()) - statistics.median(o["toplayici_saat"] for o in lum.values())
    assert abs(fark - medyanlar) > 1
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    b = _bolum(out, "MANŞET")
    assert f"{rapor.s(fark)} saat" in b and rapor.s(is_) in b and rapor.s(medyanlar) + " saat" not in b


def test_gec_siparisler(tmp_path, capsys):
    """Yoğunlaşma yol başına hesaplanır, medyanı basılır; yıllar ayrı; en geç günler ve o günün durumu."""
    k = sahte_kosu.kosu()
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    g = _bolum(out, "GEÇ SİPARİŞLER")
    toplam = statistics.median(o["kesimi_kacan_online"] for o in k["manset"]["K5"].values())
    satir = [x for x in g.splitlines() if x.startswith("  K5 Birleşik") and "iki yıl" in x][0]
    # bütün geçler dört günde: ilk 10'un payı %100, 725 gün geçsiz
    assert rapor.s(toplam) in satir and "%100,0" in satir and "725" in satir and "2024-01-01" in satir
    assert len([x for x in g.splitlines() if x.startswith("  K5 Birleşik") and ("2024 " in x or "2025 " in x)]) >= 2
    assert "geceden bekleyen havuz tek başına sığar: 4/4 gün" in g and "mağaza işiyle birlikte sığar: 0/4 gün" in g


def test_dalga_mesai_ve_dusme(tmp_path, capsys):
    """Dalga satırlarının parçaları, mesainin son dalgadan gelen payı ve geç kalanların paydası; biri kayarsa korunum söyler."""
    k = sahte_kosu.kosu()
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    b = _bolum(out, "KALİBRASYON").split("dalga uzayınca")[1]
    assert "yürüme 0 (%0,0), sıkışıksız iş 0, sıkışıklık −5.000, saat −5.000" in b
    y = _bolum(out, "YILLAR")
    assert y.count("(%20,0) vardiya bitiminden") == 2 and "sonra başlayan tur saati Lumoda'ya göre: yol 0 0; " in y
    gec, dusen = statistics.median(x["kesimi_kacan_online"] for x in k["manset"]["K3"].values()), k["doluluk"]["dusme"][3]
    assert f"4–5 dk {rapor.yd(100 * gec / dusen, 1)} ({rapor.s(dusen)} siparişte)" in _bolum(out, "K3")
    k["dalgalar"][0]["olcum"]["toplayici_saat"] += 1
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod != 0 and "dalga satırlarının saati" in out + err


def test_sikisiklik_payi(tmp_path, capsys):
    """Ortalama aktif toplayıcı tur başınadır; sıkışıksız saat başına sıkışıklık ayrıca basılır."""
    k = sahte_kosu.kosu()
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    o = k["manset"]["K5"]
    aktif = statistics.median(x["aktif_toplam"] / x["tur"] for x in o.values())
    oran = statistics.median(x["toplayici_saat"] / x["sikisiksiz_saat"] - 1 for x in o.values())
    ana = [x for x in _bolum(out, "ANA TABLO").splitlines() if x.startswith("  K5")][0]
    assert f"  {rapor.s(aktif, 1)}  " in ana
    p = _bolum(out, "SÜRENİN PARÇALARI").split("Sıkışıklık neden")[1]
    satir = [x for x in p.splitlines() if x.startswith("  K5")][0]
    # zaman ortalaması tur başına değil takvim saatine bölünür: saat azalınca aynı oranda azalır
    zaman = statistics.median(x["toplayici_saat"] / x["gun"] for x in o.values()) / 24
    assert rapor.s(oran, 2) in satir and f"  {rapor.s(aktif, 1)}  " in satir and f"  {rapor.s(zaman, 1)}  " in satir


def test_motor_sabitleri_ve_sahne(tmp_path, capsys):
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    p = _bolum(out, "PARAMETRELER")
    assert "araba 480 dm³" in p and "online sipariş 16:00" in p and "mağaza emri 18:00" in p and "1. seviye 4,0" in p
    b = _bolum(out, "SAHNE")
    assert "en kalabalığı 22 sipariş" in b and "ilk 4 sipariş" in b and "en erken 10:26" in b and "21 dk" in b and "12,5 dm³" in b
    assert "K2 Gruplama 19 (en çok 4 sipariş bir arada; 19 ayrı anda serbest)" in b
    assert "son turundan sonraki" in _bolum(out, "ANA TABLO")


def test_doluluk(tmp_path, capsys):
    """Dolu turların payı turlarda ve siparişlerde ayrı; sipariş toplamı tutmazsa korunum bunu söyler."""
    k = sahte_kosu.kosu()
    b = _bolum(_kos(tmp_path, capsys, k)[1], "ARABANIN DOLULUĞU")
    assert "(turların %5,00 ≈ %5,0, siparişlerin %10,00 ≈ %10,0)" in b and b.count("online tur;") == 3
    k["doluluk"]["K3"][10] -= 1
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod != 0 and "doluluk dağılımı" in out + err


def test_sonradan(tmp_path, capsys, monkeypatch):
    """Üç satırlı seçim, seçilen kural manşet sütunlarıyla ve yıl yıl; seçilmeyen ama ölçülen kural tek satırda söylenir."""
    k = sahte_kosu.kosu()
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    b = _bolum(out, "SONRADAN")
    assert b.splitlines()[0].strip() == "manşet görüldükten sonra denendi; kural yalnız 2023'te seçildi; manşet değildir"
    sec = [x for x in b.splitlines() if x.endswith("seçilen")]
    assert len(sec) == 1 and sec[0].strip().startswith("yalın kesim")
    d = k["sonradan"]["manset"]["yalin_kesim"]
    fark = statistics.median(sum(d[y][yol]["toplayici_saat"] for y in d) - k["manset"]["K5"][yol]["toplayici_saat"] for yol in s.YOLLAR)
    assert f"saat {rapor.isaretli(fark)}" in b
    assert "--- 2024" in b and "--- 2025" in b and "beş yolda da tutuyor" in b
    # bugünkü K5'e göre farkın iş ve sıkışıklık payı üç dönemde de basılır; kesim saatleri sabitlerden okunur
    bol = [x for x in b.splitlines() if x.startswith("  farkın bölünmesi (bugünkü K5'e göre):")]
    is_ = statistics.median(sum(d[y][yol]["sikisiksiz_saat"] for y in d) - k["manset"]["K5"][yol]["sikisiksiz_saat"] for yol in s.YOLLAR)
    assert len(bol) == 3 and f"iş {rapor.isaretli(is_)} saat" in bol[0] and "sıkışıklık" in bol[0]
    assert "online iş (16:00) mağazadan (18:00)" in b
    with monkeypatch.context() as m:
        m.setattr(rapor.ls, "ONLINE_KESIM_DK", 15 * 60)
        assert "online iş (15:00) mağazadan (18:00)" in _bolum(_kos(tmp_path, capsys, k)[1], "SONRADAN")
    satir, = [x for x in b.splitlines() if "gece havuzu önce" in x and "seçilmedi" in x]
    assert "bir kez ölçülmüştü" in satir and "5/5" in satir
    # manşet bölümleri sonradan denenen kuraldan etkilenmez
    k2 = sahte_kosu.kosu()
    for yil, d in k2["sonradan"]["manset"]["yalin_kesim"].items():
        for y, o in d.items():
            o["mesai_sonrasi_saat"] += 1000.0
            for a in ("sonra_saat", "asim_saat"):
                k2["ayristir"]["calisma"]["yalin_kesim"]["yillar"][yil][y][a] += 1000.0
    _, out2, _ = _kos(tmp_path, capsys, k2)
    assert out2 != out and all(_bolum(out, ad) == _bolum(out2, ad) for ad in BOLUMLER if ad not in ("SONRADAN", "VARDİYA SONRASI ÇALIŞMA"))


def test_sonradan_gece_secilirse_ya_da_bugunku(tmp_path, capsys):
    """Seçilen kural ölçülmüş olansa ayrıca itiraf satırı yok; bugünkü seçilirse yeni ölçüm tablosu değil, bunu söyleyen satır."""
    for kural in ("gece_once", "bugunku"):
        kod, out, err = _kos(tmp_path, capsys, sahte_kosu.sonradan_sec(sahte_kosu.kosu(), kural))
        b = _bolum(out, "SONRADAN")
        assert kod == 0, err
        assert ("seçilmedi" in b) == (kural == "bugunku") and ("bugünkü kural kaldı" in b) == (kural == "bugunku")


def test_kazancin_ayristirilmasi(tmp_path, capsys):
    """Pay yol başına hesaplanır: sahte koşuda dolu araba kazancın dörtte üçüdür; kol "manşet değildir" diye etiketlenir."""
    k = sahte_kosu.kosu()
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    b = _bolum(out, "KAZANCIN AYRIŞTIRILMASI")
    assert "ayarı seçilmedi (K5'inki), manşet değildir" in b
    ilk = b.split("--- manşet dönemi ---")[1].split("\n---")[0]
    kazanc = statistics.median(k["manset"]["K5"][y]["toplayici_saat"] - k["manset"]["K0"][y]["toplayici_saat"] for y in s.YOLLAR)
    assert f"K5'in kazancı {rapor.s(kazanc)} saat" in ilk
    assert f"(dolu araba − Lumoda): {rapor.isaretli(.75 * kazanc)} saat, kazancın %75,00" in ilk
    assert f"(K5 − dolu araba): {rapor.isaretli(.25 * kazanc)} saat, kazancın %25,00" in ilk
    assert b.count("dolu araba, yalın kesim: beş yolda da tutuyor") == 3 and "yalın kesimin etkisi: saat −80, geç online 0" in ilk
    assert b.count("dolu araba: beş yolda da tutuyor") == 3 and "--- 2023, yol 0 ---" in b


def test_vardiya_sonrasi(tmp_path, capsys):
    """Vardiyadan sonra çalışılan saat, bitişten önce başlayıp taşan turu da sayar; seçim yeni bedelle değişirse söylenir."""
    k = sahte_kosu.kosu()
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 0, err
    b = _bolum(out, "VARDİYA SONRASI ÇALIŞMA")
    satir = [x for x in b.split("--- manşet dönemi ---")[1].splitlines() if x.startswith("  K5 Birleşik")][0]
    # günde 0,25 sonra başlayan + 0,8 taşan; Lumoda'da 0,25 + 0,1
    assert re.split(r"  +", satir.strip())[1:4] == [rapor.s(729 * .25), rapor.s(729 * 1.05), rapor.isaretli(729 * .7)]
    assert "K2 Gruplama: tek aday var" in b and "öncelik kuralı: 3 aday; seçim iki yeni ölçüyle de aynı" in b
    k["ayristir"]["secim"]["kural"]["asim_saat"]["konum"] = 0
    assert "DEĞİŞİYOR" in _kos(tmp_path, capsys, k)[1]


def test_basabas_ara_deger():
    assert rapor.basabas({0.0: -10.0, 10.0: -5.0, 20.0: 5.0, 30.0: 15.0}) == 15.0
    assert rapor.basabas({0.0: -10.0, 10.0: 0.0, 20.0: 5.0}) == 10.0
    assert rapor.basabas({0.0: 1.0, 10.0: 5.0}) == 0.0


def test_basabas_60_ustu(tmp_path, capsys):
    assert rapor.basabas({0.0: -10.0, 60.0: -1.0}) is None
    kod, out, err = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0, err
    # sahte koşu: kazanç payı p, günde 0,8 saat/sn; K5 %20 × 204 + 8 = 48,8 → 61 sn; K2 %10 → 35,5 sn
    d = _bolum(out, "DUYARLILIK")
    assert "başabaş 60 sn'nin üstünde" in d.split("--- K2")[0]
    assert "başabaş: satır başına 35,5 sn" in d.split("--- K2")[1]


def test_eski_kosu_reddedilir(tmp_path, capsys):
    """Bugünkü koddan ya da veriden farklı, bozuk ya da olmayan girdi: stdout boş, çıkış 1."""
    for ad in ("kol", "olcum", "kosu", "veri", "sonradan", "ayristir", "birlesim"):
        k = sahte_kosu.kosu()
        k["anahtarlar"][ad] = "eski"
        kod, out, err = _kos(tmp_path, capsys, k)
        assert kod == 1 and out == "" and "eski" in err and ad in err
    k = sahte_kosu.kosu()
    del k["ikibinuc"]
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 1 and out == "" and "ikibinuc" in err
    y = sahte_kosu.yaz(tmp_path, sahte_kosu.kosu())
    (tmp_path / "demo.json").unlink()
    assert rapor.main(["--kosu", str(y)]) == 1 and capsys.readouterr().out == ""
    assert rapor.main(["--kosu", str(tmp_path / "yok.json")]) == 1 and capsys.readouterr().out == ""


@pytest.mark.parametrize("boz", [
    lambda k: k["yayimlanan"]["manset"].update(kesimi_kacan_online=1),
    lambda k: k["manset"]["K3"][2].update(emir=5),
    lambda k: k["manset"]["K4"][1].update(ayirma_saat=1.0),
    lambda k: k["yillar"]["2025"]["K0"][4].update(toplayici_saat=1.0),
    lambda k: k["sinir"]["olcum"].update({20: k["manset"]["K1"]}),
    lambda k: k["demo"]["kollar"]["K2"].update(tur=9),
    lambda k: k["gecler"]["kollar"]["K5"]["gec"][3].__setitem__(5, 1),
    lambda k: k["gecler"]["kollar"]["K0"]["durum"]["aktif"].__setitem__(5, 1),
    lambda k: k.update(manset_kolu="K4"),
    lambda k: k["sonradan"]["manset"]["yalin_kesim"]["2025"][3].update(emir=5),
    lambda k: k["sonradan"]["secim"].update(kural="gece_once"),
    lambda k: k["sonradan"]["secim"]["tablo"][0].update(gec_online=1),
    lambda k: k["sonradan"]["planlar"]["manset"]["gece_once"].update(turlar="baska"),
    lambda k: k["sonradan"]["planlar"]["kal"]["yalin_kesim"].update(satir=5),
    lambda k: k["kalibrasyon"]["kollar"]["K4"]["tablo"][1].update(mesai_saat=1.0),
    lambda k: k["ayristir"]["planlar"]["manset"]["dolu_araba"].update(satir_ozeti=5),
    lambda k: k["ayristir"]["dolu_araba"]["yillar"]["2024"][3].update(emir=5),
    lambda k: k["birlesim"]["planlar"]["manset"]["dolu_yalin"].update(satir_ozeti=5),
    lambda k: k["birlesim"]["olcum"]["yillar"]["2025"][2].update(tur=5),
    lambda k: k["ayristir"]["calisma"]["K5"]["yillar"]["2025"][1].update(sonra_saat=1.0),
])
def test_korunum_duserse_bos(tmp_path, capsys, boz):
    k = sahte_kosu.kosu()
    boz(k)
    kod, out, err = _kos(tmp_path, capsys, k)
    assert kod == 1 and out == "" and "korunum bozuldu" in err


def test_turkce_bicim(tmp_path, capsys):
    assert rapor.s(1234567.891, 2) == "1.234.567,89" and rapor.s(-0.004, 2) == "0,00" and rapor.s(-3.25, 1) == "−3,3"
    assert rapor.yd(-3.2) == "−%3,20" and rapor.yd(65.102) == "%65,10" and rapor.isaretli(1500) == "+1.500"
    assert rapor.saat(903.0) == "15:03" and rapor.saat(1445.4) == "ertesi gün 00:05"
    kod, out, _ = _kos(tmp_path, capsys, sahte_kosu.kosu())
    assert kod == 0
    for sayi in SAYI.findall(out):
        assert GECERLI.fullmatch(sayi), sayi

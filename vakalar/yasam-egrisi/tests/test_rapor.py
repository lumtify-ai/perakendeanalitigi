"""Rapor (`rapor.py`), sayı denetimi (`sayi_denetimi.py`) ve koşusuz analiz (`analiz.py`).

**Neden bu dosyanın en önemli testi korunumların ısırması.** Altı yazının yayımlanacak her sayısı
`cikti/rapor.txt`'ten geçer ve sayı denetimi yazıdaki sayıyı yalnız **o dosyada var mı** diye sorar:
rapor yanlış bir sayı basarsa denetim onu onaylar. Raporun tek savunması kendi korunumlarıdır, bu
yüzden her korunum ailesi için kayıtta bilerek bozulmuş bir değerle raporun **düştüğü** sınanır
(`BOZMALAR`, `test_korunum_kumesi_isiriyor`): hiç düşemeyen bir korunum, hiç korunum olmamasından
kötüdür, çünkü yayımlanan sayıya sahte güven verir.

Girdiler sahtedir (`sahte_rapor`): 5 saatlik ızgaranın `cikti/`'sı testte okunmaz ve **yazılmaz**;
her test `tmp_path`e yazar.
"""

import json
import math
import shutil
import re
import sys
from pathlib import Path

import pandas as pd
import pytest
from markdown import oyun as md_oyun

import analiz
import rapor
import sahte_rapor as sr
import sayi_denetimi
from yasam_egrisi import oyun, sabitler

KORUNUM_SATIRI = re.compile(r"([\d.]+) denetim tuttu \(([\d.]+) ayrık korunum türü, ([\d.]+) örnek\)")
# Sınıf tanımlarında yasak olan **nicelik** kalıpları: üyelik sayısı ("biri iki yanlı", "üçü",
# "2 tanesi", "beş tanesi") ve ölçülmemiş oransal niteleme ("çoğu", "bazıları", "büyük kısmı").
# Kod ikisini de hesaplamıyor; elle yazılan her nicelik bir sonraki türle eskiyor. Hem sözlükteki
# metne hem **basılan** bloğun kendisine uygulanır: niteleme basım adımında da eklenebilir.
#
# Niteleme tarafı **kökle** eşleşir (`çoğ\w*`, `bazı\w*`): tam sözcük listesi yasakladığı sözcüğün
# bir harf farklı biçimini geçiriyordu — `\bçoğu\b` "çoğunluğu" içinde eşleşmiyor, `bazıları`
# yasakken kökü `bazı` serbest kalıyordu (tur 6 incelemesi: `çoğunluğu`, `büyük çoğunluğu`, `bazı`,
# `birkaçı`, `kimisi`, `ağırlıkla` hepsi geçiyordu). Sayılı biçimler **tam sözcük** kalır: oradaki
# kökler ("bir", "beş") ayrıca meşru kullanımdır ("bir aralık sınırı").
UYELIK_SAYISI = re.compile(
    r"\b(bir[iı]|ikisi|üçü|dördü|beşi|altısı|yedisi|sekizi|dokuzu|yarısı|hiçbiri|tamamı|hepsi"
    r"|genellikle|yalnız bir[iı]"
    r"|(?:çoğ|bazı|birkaç|kimi|ekseri)\w*"
    r"|ağırlıkla|ağırlıklı olarak|büyük (?:kısmı|çoğunluğu|bölümü|bir kısmı)"
    r"|(?:bir|iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on|\d+)\s*tanesi|\d+'[iı])\b",
    re.IGNORECASE)


def _tam(metin: str) -> int:
    return int(metin.replace(".", ""))


def bicimsiz_sayilar(metin: str) -> list[str]:
    """Raporda Türkçe biçime uymayan sayı dizileri (ortak denetimin "biçim" hatası sayacağı diziler:
    `1,234,567`, `12.34`, `1.234.56`). Rapor bunları basarsa yazıdaki doğru sayı burada bulunamaz."""
    return [m.group(1) for m in sayi_denetimi.ortak.SAYI.finditer(metin)
            if not sayi_denetimi.ortak.gecerli(m.group(1))]


@pytest.fixture
def ortam(tmp_path):
    """Kendi `cikti`sı olan ortam: rapor oraya yazar, vakanın gerçek `cikti`'sına dokunulmaz."""
    return md_oyun.Ortam(olcek="tam", onbellek=tmp_path / "kosular", cikti=tmp_path / "cikti",
                         ogrenme=tmp_path / "ogrenme")


@pytest.fixture
def kurulu(ortam):
    """Sahte girdiler yerinde; `(ortam, kayitlar)`."""
    return ortam, sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti())


def metin_al(ortam) -> str:
    return rapor.yaz(ortam)


# ---------------------------------------------------------------------------
# Biçim
# ---------------------------------------------------------------------------


def test_turkce_bicim(kurulu):
    """Binlik ayracı nokta, ondalık virgül; eksi işareti `−`. Raporun **hiçbir** yerinde İngiliz
    biçimi (1,234,567 ya da 12.34) geçmez — geçse sayı denetimi onu "biçim" hatası sayar ve yazıdaki
    doğru sayı raporda bulunamaz."""
    assert rapor.s(1234567) == "1.234.567"
    assert rapor.s(1234567.891, 2) == "1.234.567,89"
    assert rapor.s(-0.004, 2) == "0,00"                     # yuvarlanınca sıfır: işaretsiz
    assert rapor.s(-3.25, 1) == "−3,3"                      # yarım yukarı, Türkçe eksi
    assert rapor.yd(65.102) == "%65,10"
    assert rapor.yd(-3.2, 1) == "−%3,2"
    assert rapor.y(0.1234) == "%12,34"
    assert rapor.isaretli(2.5, 1) == "+2,5"
    ortam, _ = kurulu
    metin = metin_al(ortam)
    assert not bicimsiz_sayilar(metin), sorted(set(bicimsiz_sayilar(metin)))[:10]
    assert re.search(r"\d\.\d{3}", metin), "binlik ayracı hiç geçmiyor: biçim sınanmamış olur"
    assert re.search(r"\d,\d", metin), "ondalık virgül hiç geçmiyor"
    assert not re.search(r"[\d.,]-\d|-[\d.]+,\d", metin), "sayıda ASCII tire (eksi `−` olmalı)"


def test_bolum_adlari_ve_sirasi(kurulu):
    """Bölümler planın adlandırdığı altısı artı SAHNE, bu sırayla (yazılar bölüm adıyla atıf yapar).

    SAHNE **DOĞRULUK'tan sonra**: sahnenin alt kategorisinin gerekçesi (F4) DOĞRULUK'taki
    `kol × alt kategori` tablosudur ve SAHNE'nin önsözü ona geriye dönük atıf yapar."""
    assert [ad for ad, _ in rapor.BOLUMLER] == ["KEŞİF", "DOĞRULUK", "SAHNE", "AYRIŞTIRMA", "PARA",
                                                "KONTROL", "SINIRLAR"]
    ortam, _ = kurulu
    metin = metin_al(ortam)
    yerler = [metin.index(f"=== {ad} ===") for ad, _ in rapor.BOLUMLER]
    assert yerler == sorted(yerler)


# ---------------------------------------------------------------------------
# Korunumlar
# ---------------------------------------------------------------------------


def test_korunumlar_gecer(kurulu):
    """Sahte ama kendi içinde tutarlı bir ızgara kaydıyla bütün korunumlar tutar; rapor
    `cikti/rapor.txt`'e yazılır ve taban sayıdan çok korunum denetlenir."""
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    dosya = Path(ortam.cikti) / rapor.RAPOR_ADI
    assert dosya.is_file() and dosya.read_text(encoding="utf-8") == metin
    m = KORUNUM_SATIRI.search(metin)
    assert m, "korunum sayımı basılmamış"
    tuttu, tur, ornek = (_tam(x) for x in m.groups())
    assert tuttu == ornek, "basılan iki örnek sayısı aynı olmalı"
    assert ornek >= rapor.KORUNUM_TABANI, f"yalnız {ornek} korunum örneği"
    # **Tam** eşitlik: tür sayısı kodun özelliği, bir korunum ailesi sessizce kaybolmasın. Bu iddia
    # `cikti/` olmadan da koşar (temiz checkout'ta gerçek veri testleri atlanıyor).
    assert tur == rapor.KORUNUM_TUR_SAYISI, (tur, rapor.KORUNUM_TUR_SAYISI)
    assert rapor.KORUNUM_TUR_TABANI < rapor.KORUNUM_TUR_SAYISI


def test_taslak_gercek_raporu_ezmez(kurulu, monkeypatch, capsys):
    """**Bulgu 1.** `cikti/rapor.txt` dizinin tek doğruluk kaynağı: sayı denetimi yazıdaki her sayıyı
    orada arıyor. `--taslak` bölümleri "[eksik: …]" diye geçen, yazılara kaynak **olamayan** bir çıktı
    üretiyor; onu aynı yola yazmak denetimi sessizce yanıltır (taslakta sağ kalan sayı geçer, atlanan
    bölümün sayısı yanlış nedenle düşer). Taslak bu yüzden `rapor-taslak.txt`'e yazar ve temiz raporu
    **ezmez**."""
    ortam, _ = kurulu
    temiz = rapor.yaz(ortam)
    gercek = Path(ortam.cikti) / rapor.RAPOR_ADI
    (Path(ortam.cikti) / "analiz.json").unlink()            # taslak kipine düşsün
    taslak = rapor.yaz(ortam, taslak=True)
    assert "TASLAK" in taslak
    assert gercek.read_text(encoding="utf-8") == temiz, "taslak temiz raporu ezdi"
    assert (Path(ortam.cikti) / rapor.TASLAK_ADI).read_text(encoding="utf-8") == taslak
    # CLI de taslağın yolunu söyler, gerçek raporun yolunu değil
    monkeypatch.setattr(rapor.ortam_modulu, "kur", lambda *a, **k: ortam)
    assert rapor.main(["--taslak"]) == 2
    err = capsys.readouterr().err
    assert rapor.TASLAK_ADI in err and f"{rapor.RAPOR_ADI} yazıldı" not in err


def test_bos_pencere_payi_ne_oldugunu_soyluyor(kurulu, monkeypatch):
    """**Bulgu 5.** Boş pencere sınırı **grup** payıdır; havuz oranından düşen λ0 payı değil (kayıt o
    payı taşımıyor). Hem basılan açıklama hem korunum mesajı bunu söylemeli, yoksa okuyucu %5'i
    ağırlık payı sanır."""
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    blok = _blok(metin, "KEŞİF", "evre ÷ pencere kuralının gördüğü talep")
    assert "grup **sayısı**" in blok and "λ0" in blok
    ek = _korunum_listesi(ortam, monkeypatch)
    mesajlar = [m for t_, m, _o, _s in ek if "boş pencere" in t_]
    assert mesajlar, "boş pencere korunumu koşmamış"
    for m in mesajlar:
        assert "λ0 payı DEĞİL" in m, m


def test_rapor_atomik_yazilir(kurulu, monkeypatch):
    """**Bulgu 3.** Yarım yazılmış bir rapor, sayı denetiminin okuduğu yolda durur ve hayatta kalan
    ön ekindeki **her** sayıyı onaylar. Yazım bu yüzden geçici dosyaya yapılır ve yer değiştirilir
    (`analiz.py`'nin kalıbı): yer değiştirme patlarsa önceki rapor **olduğu gibi** kalır.

    Görev 7'nin M23'ü tam bu yüzden "gözlenmemiş" kalmıştı: kesilen yazımı koşan test yoktu."""
    ortam, _ = kurulu
    once = rapor.yaz(ortam)
    hedef = Path(ortam.cikti) / rapor.RAPOR_ADI
    assert not list(hedef.parent.glob(".*yaziliyor*")), "temiz koşumdan geçici dosya kaldı"

    cagri = []

    def patlayan(kaynak, varis):
        cagri.append((kaynak, varis))
        raise OSError("yer değiştirme kesildi (sahte)")

    monkeypatch.setattr(rapor.os, "replace", patlayan)
    with pytest.raises(OSError):
        rapor.yaz(ortam)
    assert cagri, "yazım yer değiştirmeden geçmiyor (doğrudan son yola yazıyor)"
    assert hedef.read_text(encoding="utf-8") == once, "kesilen yazım önceki raporu bozdu"
    assert not list(hedef.parent.glob(".*yaziliyor*")), "kesilen yazım PID adlı geçicisini bıraktı"


def _en_iyi_tablosu(metin: str, sezon: str) -> dict:
    """Raporun "ölçüt başına en iyi kol" tablosu: ölçüt etiketi → kol (basılan hâliyle)."""
    blok = _blok(metin, "DOĞRULUK", f"ölçüt başına en iyi kol — {sezon}")
    cikti = {}
    for satir in blok.splitlines():
        p = satir.split()
        if len(p) >= 3 and p[-2].split("=")[-1].strip() in rapor.KOLLAR:
            # Hücre eşitlikte "E2a = E2b" olabilir: etiket son sayıdan öncesinin tamamı değil
            kol_parcasi = []
            while p and (p[-1] == "=" or p[-1] in rapor.KOLLAR or
                         re.fullmatch(r"[+−]?[\d.]*,?\d+", p[-1])):
                kol_parcasi.insert(0, p.pop())
            cikti[" ".join(p)] = " ".join(kol_parcasi[:-1])
    return cikti


def _en_iyi_cumlesi(metin: str, sezon: str) -> dict:
    """Aynı bloğun **cümlesindeki** `etiket → kol` çiftleri."""
    blok = _blok(metin, "DOĞRULUK", f"ölçüt başına en iyi kol — {sezon}")
    satir = [x for x in blok.splitlines() if "Ölçüt başına en iyi kol:" in x]
    assert satir, blok
    govde = satir[0].split("Ölçüt başına en iyi kol:", 1)[1].split(".")[0]
    return {p.split(" → ")[0].strip(): p.split(" → ")[1].strip() for p in govde.split(" · ")}


def test_okuma_cumlesi_sayilardan_turetiliyor(ortam):
    """**Bulgu 2 (tur 1) + bulgu 1 (tur 2).** "Sıralama ölçüte göre değişiyor" ve "iki düzeltme
    birbirine baskın değil" cümleleri bugünkü gerçek ölçüm için doğru, ama **sabit metin** olarak
    basılırlarsa veriden gelmiyor demektir — düşemeyen bir korunumla aynı kusur.

    Üç hücre koşulur ve her birinde DOĞRULUK'un hücre cümlesi ile SINIRLAR'ın 3. maddesi **birbiriyle
    uyumlu** olmalı:

    (a) her hücrede dört ölçütün en iyisi aynı kol ve iki sezon **aynı** kolu seçiyor;
    (b) her hücre kendi içinde hemfikir ama iki sezon **farklı** kolu seçiyor (tur 2'nin bulgusu:
        eski kod burada SINIRLAR'a "ölçütler aynı sıraya koymuyor" bastırıyordu, DOĞRULUK ise iki
        hücrede de "dört ölçütün en iyisi de aynı kol" diyordu — tek raporda iki çelişen cümle);
    (c) bir hücrede ölçütler ayrışıyor."""
    beklenen = {
        "ayni": ("ölçülen bütün hücrelerde dört ölçütün de en iyisi aynı kol", True),
        "sezon": ("her hücrede dört ölçüt aynı kolu seçiyor, ama hücreler farklı kolları seçiyor", True),
        "olcut": ("ölçütler onları aynı sıraya koymuyor", False),
    }
    # Dördüncü hücre ayrı sınanır: yalnız BİR sezon ayrışıyor, öbürü hemfikir. SINIRLAR'ın mesajı
    # yalnız ayrışan sezonu adlandırmalı (tur 3'te eklenen, daha önce hiçbir hücrenin koşmadığı dal).
    sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti(), olcut_ayrisir="AW24")
    karisik = rapor.yaz(ortam)
    assert len(set(_en_iyi_tablosu(karisik, "AW24").values())) > 1
    assert len(set(_en_iyi_tablosu(karisik, "SS25").values())) == 1
    madde = [x for x in karisik.split("=== SINIRLAR ===")[1].splitlines() if x.startswith("3.")][0]
    assert "aynı sıraya koymuyor" in madde and "AW24" in madde and "SS25" not in madde, madde
    for hucre, (ek, hucre_ici_tek) in beklenen.items():
        sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti(),
               olcut_ayrisir=(hucre == "olcut"), sezon_ayrisir=(hucre == "sezon"))
        metin = rapor.yaz(ortam)
        secimler = {}
        for sezon in ("AW24", "SS25"):
            tablo = _en_iyi_tablosu(metin, sezon)
            assert len(tablo) == len(rapor.EN_IYI_KRITERLERI), (sezon, tablo)
            # Cümlenin çiftleri tablonun satırlarıyla BİREBİR: etiketler konuma göre değil
            # adlarına göre eşleşmeli (ölçüt sırası değişirse burada kopar)
            assert _en_iyi_cumlesi(metin, sezon) == tablo, (hucre, sezon, tablo)
            secimler[sezon] = tablo
            tek = len(set(tablo.values())) == 1
            assert tek is hucre_ici_tek, (hucre, sezon, tablo)
            cumle = _blok(metin, "DOĞRULUK", f"ölçüt başına en iyi kol — {sezon}")
            assert ("dört ölçütün en iyisi de aynı kol" in cumle) is tek, (hucre, sezon)
            assert ("Sıralama ölçüte göre değişiyor" in cumle) is not tek, (hucre, sezon)
        # Fikstür gerçekten istenen hücreyi kuruyor
        kol_kumesi = {k for x in secimler.values() for k in x.values()}
        assert (len(kol_kumesi) == 1) is (hucre == "ayni"), (hucre, kol_kumesi)
        # SINIRLAR 3. maddesi hücre başına hemfikirliği söylüyor, sezonlar arası farkı değil
        sinirlar = metin.split("=== SINIRLAR ===")[1].lower()
        assert ek in sinirlar, (hucre, sinirlar[:1200])
        for oteki, (metin_, _h) in beklenen.items():
            if oteki != hucre:
                assert metin_ not in sinirlar, (hucre, oteki)


def _korunum_listesi(ortam, monkeypatch) -> list:
    """Raporun topladığı korunum girdileri (ilk `korunum` çağrısındaki hâliyle)."""
    yakalanan: list = []
    asil = rapor.korunum

    def izleyen(ek, **kw):
        if not yakalanan:
            yakalanan.extend(ek)
        return asil(ek, **kw)

    monkeypatch.setattr(rapor, "korunum", izleyen)
    rapor.yaz(ortam)
    return yakalanan


def test_kendisiyle_karsilastirma_yok(kurulu, monkeypatch):
    """**Bulgu 4.** "Kollar arası aynı" korunumları bir tabana karşı koşuyor; döngü tabanı da
    içeriyorsa o örnek kolu **kendisiyle** karşılaştırır ve hiç düşemez. Taban kolun örneği olmamalı."""
    ortam, _ = kurulu
    ek = _korunum_listesi(ortam, monkeypatch)
    arasi = [(tur, metin) for tur, metin, _ok, _sinif in ek if "kollar arası aynı" in tur]
    assert arasi, "kollar arası korunum hiç koşmamış"
    for tur, metin in arasi:
        kol = metin.split(":")[0].split()[-1]
        taban = rapor.PARA_KOLLARI[0] if tur.startswith("PARA/") else rapor.KOLLAR[0]
        assert kol != taban, f"{tur} · {metin}"


def test_korunum_sayimi_siniflari(kurulu, monkeypatch):
    """**Bulgu 4.** Basılan sayım "123 bağımsız denetim" diye okunamamalı: türler sınıflarına
    ayrılarak basılır (kimlik, tripwire, kayıt sağlaması, bulgu) ve sınıf sayıları tür sayısını verir."""
    ortam, _ = kurulu
    ek = _korunum_listesi(ortam, monkeypatch)
    assert {sinif for _t, _m, _o, sinif in ek} <= set(rapor.SINIFLAR), "bilinmeyen korunum sınıfı"
    # Sınıf kümelerinde **hayalet ad** olmamalı: yazım hatası bir denetimi sessizce `kimlik` yapar
    kosan = {t for t, _m, _o, _s in ek}
    for ad, kume in (("TRIPWIRE", rapor.TRIPWIRE), ("KAYIT_SAGLAMASI", rapor.KAYIT_SAGLAMASI),
                     ("BULGU", rapor.BULGU), ("PEKISTIRME", rapor.PEKISTIRME)):
        hayalet = kume - kosan - {"AYRIŞTIRMA/log payı·düşüş yoksa pay yok"}
        assert not hayalet, f"{ad} kümesinde koşmayan tür: {sorted(hayalet)}"
    kumeler = (rapor.TRIPWIRE, rapor.KAYIT_SAGLAMASI, rapor.BULGU, rapor.PEKISTIRME)
    for i, a in enumerate(kumeler):
        for b in kumeler[i + 1:]:
            assert not (a & b), sorted(a & b)
    metin = (Path(ortam.cikti) / rapor.RAPOR_ADI).read_text(encoding="utf-8")
    tur_sayisi = len({t for t, _m, _o, _s in ek})
    sinif_turleri = {}
    for t, _m, _o, sinif in ek:
        sinif_turleri.setdefault(sinif, set()).add(t)
    assert sum(len(x) for x in sinif_turleri.values()) == tur_sayisi
    assert set(sinif_turleri) == set(rapor.SINIFLAR), "her sınıf basılan sayımda olmalı"
    for sinif, turler in sinif_turleri.items():
        assert f"{rapor.s(len(turler))} {rapor.SINIFLAR[sinif]}" in metin, (sinif, len(turler))
    # Sınıf sayıları modüldeki kümelerin **koşan** üyeleriyle birebir: bir dalın sessizce kapanması
    # (ör. tripwire'ların kimlik sayılması) sayımı şişirir ve burada düşer
    assert len(sinif_turleri["tripwire"]) == len(rapor.TRIPWIRE & kosan)
    assert len(sinif_turleri["kayit"]) == len(rapor.KAYIT_SAGLAMASI & kosan)
    assert len(sinif_turleri["bulgu"]) == len(rapor.BULGU & kosan)
    assert len(sinif_turleri["pekistirme"]) == len(rapor.PEKISTIRME & kosan)
    assert len(sinif_turleri["kimlik"]) == tur_sayisi - sum(len(k & kosan) for k in kumeler)
    # "bağımsız kimlik" sayısı türlerin tamamı DEĞİL: rapor bunu açıkça söylemeli
    assert "bağımsız kimlik olarak okunmamalı" in metin
    assert len(sinif_turleri["kimlik"]) < tur_sayisi


def _efsane(metin: str) -> dict:
    """Raporun `Sınıf tanımları:` bloğu: basılan sınıf etiketi → tanım."""
    blok = metin.split("Sınıf tanımları:")[1].split("\n  Taban:")[0]
    cikti = {}
    for satir in blok.splitlines():
        if satir.startswith("    ") and ":" in satir:
            etiket, tanim = satir.strip().split(":", 1)
            cikti[etiket.strip()] = tanim.strip()
    return cikti


def test_korunum_efsanesi_butun_siniflari_tanimliyor(kurulu):
    """**Tur 4 Important.** Sayım satırı sınıf adlarını basıyor; okuyucunun elindeki tek metin bu.
    Her basılan sınıfın **tanımı** da raporda olmalı ve tanımlanan her sınıf sayımda olmalı. Eski
    paragraf dört sınıfı anlatıyordu, satır beşini sayıyordu ve tripwire'ı "tek yanlı" diye
    tanımlıyordu — oysa `KONTROL/kalibrasyon·ızgara ucunda değil` iki yanlı bir sınır."""
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    efsane = _efsane(metin)
    assert set(efsane) == set(rapor.SINIFLAR.values()), (sorted(efsane),
                                                         sorted(rapor.SINIFLAR.values()))
    m = KORUNUM_SATIRI.search(metin)
    sayim = metin[m.end():].split("Sınıf tanımları:")[0]
    sayilan = {et for et in rapor.SINIFLAR.values() if et in sayim}
    assert sayilan, sayim
    assert sayilan <= set(efsane), sayilan - set(efsane)
    # Sınıf tanımı **nicelik** iddia etmemeli: ne üyelik sayısı ne oransal niteleme; kod ikisini de
    # hesaplamıyor ve elle yazılan her nicelik eskiyor. Tur 3 "hepsi tek yanlı" dedi (yanlış), tur 4
    # "biri iki yanlı" dedi (yine yanlış) ve test o yanlış cümleyi **çivilemişti**; tur 5 "çoğu tek
    # yanlı" dedi — bugün doğru, ama hesaplanmamış. Yasak **basılan** bloğa da uygulanır: niteleme
    # sözlükte değil, basım adımında eklenmiş olabilir.
    for ad, tanim in rapor.SINIF_TANIMLARI.items():
        assert not UYELIK_SAYISI.search(tanim), (ad, UYELIK_SAYISI.search(tanim).group(0), tanim)
    for etiket, tanim in efsane.items():
        assert not UYELIK_SAYISI.search(tanim), (etiket, UYELIK_SAYISI.search(tanim).group(0), tanim)
    # Yanlışlanmış iki cümlenin ikisi de yok
    assert "tek yanlı bir aralık" not in metin
    assert "biri iki yanlı" not in metin and "biri **iki yanlı**" not in metin
    # İki yanlılık yine **açıklanmalı** (sayılmadan)
    assert "iki yanlı" in efsane[rapor.SINIFLAR["tripwire"]]
    # `pekistirme` tanımı ima edilen ama daha sıkı olmayı anlatmalı; ölçülen pencere **basılmaz**
    # (iki üyesinin pencereleri dört büyüklük mertebesi ve ayrı birimde)
    assert "ima" in efsane[rapor.SINIFLAR["pekistirme"]]
    assert "2·10" not in efsane[rapor.SINIFLAR["pekistirme"]]


def test_korunum_tabani_zorunlu():
    """**Bulgu 9.** Taban `korunum()`un içinde: tür ya da örnek sayısı düşerse rapor basılmaz.
    Bir testin iddiası değil, raporun kendi kuralı olmalı (yarı yarıya tür kaybeden bir rapor
    sessizce basmasın)."""
    az = [(f"tur{i}", "hücre", True, "kimlik") for i in range(5)]
    with pytest.raises(AssertionError) as hata:
        rapor.korunum(az)
    assert "taban" in str(hata.value).lower()
    assert rapor.KORUNUM_TUR_TABANI >= 120 and rapor.KORUNUM_TABANI >= 120


def test_kalibrasyon_esit_toplamda_kol_secmiyor(ortam):
    """**Tur 4.** Kalibrasyon ızgarasının en iyisi `max` ile seçiliyordu: basılan iki toplam **eşitse**
    sessizce ilk satır alınır, sonra `seçilen en iyi satır` korunumu o seçimi kayıttaki ham α ile
    karşılaştırır — ya doğrulanamayan bir "en iyi (α) ile ikinci (β)" cümlesi ya yanlış alarm.
    Eşitlik basılan hanede ölçülür ve **söylenir**."""
    kal = sr.kalibrasyon_kaydi()
    # 1,25'in toplamını 1,0'ınkiyle **basılan hanede** eşitle (ham değerler ayrı kalsın)
    kal["kural"]["tablo"][3]["toplam"] = kal["kural"]["tablo"][2]["toplam"] + 1_000.0
    sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti(), kalibrasyon=kal)
    metin = rapor.yaz(ortam)
    kontrol = metin.split("=== KONTROL ===")[1]
    assert "basılan hanede **eşit**" in kontrol, kontrol[:2500]
    # Seçilen değer eşitlerin arasında: korunum yanlış alarm vermemeli (rapor basıldı)
    assert "denetim tuttu" in metin


def test_kalibrasyon_ucu_yeniden_hesaplaniyor(ortam):
    """**Bulgu 6.** "Seçilen değer ızgaranın ucunda değil" yayımlanacak bir iddia; kayıttaki boolean'a
    güvenmek yerine basılan ızgaradan yeniden hesaplanır. Kayıttaki boolean de ayrıca uyumlu olmalı."""
    kal = sr.kalibrasyon_kaydi()
    kal["kural"]["tablo"] = kal["kural"]["tablo"][:3]      # 0,6 · 0,8 · 1,0 → seçilen 1,0 artık UÇ
    sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti(), kalibrasyon=kal)
    with pytest.raises(AssertionError) as hata:
        rapor.yaz(ortam)
    assert "ızgara ucunda değil" in str(hata.value), hata.value


def test_bozulan_toplam_yakalanir(kurulu):
    """Brief'in adlandırdığı test: `toplamlar`daki bir katkı elle bozulursa korunum düşer, rapor
    **yazılmaz** (yarım ya da yanlış bir rapor yazılara kaynak olamaz)."""
    ortam, _ = kurulu
    sr.yaz(Path(ortam.cikti), bozuk="para_toplam_katki", analiz_kodu=analiz.kod_ozeti())
    with pytest.raises(AssertionError) as hata:
        rapor.yaz(ortam)
    assert "PARA" in str(hata.value)
    assert not (Path(ortam.cikti) / rapor.RAPOR_ADI).exists()


@pytest.mark.parametrize("bozma", sorted(sr.BOZMALAR))
def test_korunum_kumesi_isiriyor(ortam, bozma):
    """**Korunum kümesinin tamamı dişli** (kalıcı kural K-A): her korunum ailesi için kayıtta bir değer
    bozulur ve raporun o bölümü adlandırarak düştüğü sınanır. Bir aile buradan sessiz geçerse o
    korunum hiç düşemiyor demektir ve silinmesi gerekir."""
    sr.yaz(Path(ortam.cikti), bozuk=bozma, analiz_kodu=analiz.kod_ozeti())
    with pytest.raises((AssertionError, rapor.Eksik)) as hata:
        rapor.yaz(ortam)
    beklenen = sr.BOZMALAR[bozma][1]
    assert beklenen in str(hata.value), f"{bozma}: {beklenen} adlandırılmadı — {hata.value}"
    assert not (Path(ortam.cikti) / rapor.RAPOR_ADI).exists(), "bozuk rapor diske yazıldı"


def test_esitlik_iddialari_bandini_basiyor(kurulu):
    """**Tur 5, okuyucu maddesi 1 ve 3.** Bir satır "A = B" diyor ama basılan iki sayı gözle farklıysa
    (yuvarlama yüzünden), okuyucu raporu kendi içinde çelişkili okur. Eşitlik iddia eden her blok
    bandını **basmak** zorunda:

    * `katkı farkı = ciro farkı` tablosunda basılan çiftler 0,01 M TL ayrışabiliyor (ölçülen kayıtta
      üç çift ayrışıyor) — bandı 0,02 M TL;
    * `düşüşün log payları` başlığı "toplamı 1" diyor, basılan toplam 1,001 olabiliyor — bandı 0,002.
    """
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    blok = _blok(metin, "PARA", "katkı farkı = ciro farkı")
    assert rapor.s(rapor.fark_bandi(2), 3) in blok, blok[:900]
    log_blok = _blok(metin, "AYRIŞTIRMA", "düşüşün log payları")
    assert "0,002" in log_blok, log_blok[:600]


def _son_sayilar(blok: str, onek: str, kac: int) -> list[list[float]]:
    """Bloğun `onek` ile açılan her veri satırının **son `kac`** sayısı (evre adındaki "1"/"2" gibi
    sayı sayılan sözcükler baştadır; tablo sayıları satırın sonundadır)."""
    cikti = []
    for satir in blok.splitlines():
        if satir.startswith("  " + onek):
            sayilar = [_sayi(x) for x in satir.split() if re.fullmatch(r"[+−]?[\d.]*,?\d+", x)]
            assert len(sayilar) >= kac, satir
            cikti.append(sayilar[-kac:])
    assert cikti, f"{onek} ile satır yok:\n{blok}"
    return cikti


def ayristirma_carpimlarini_dogrula(metin: str) -> None:
    """`gerçeğin bileşimi` bloklarının `çarpım` ve `yaşam dışı çarpan` sütunlarını, okuyucunun
    yapacağı aritmetikle **basılan hücrelerden** yeniden kurar. Hem sahte hem GERÇEK kayıtla
    koşulur: sahte kayıtta bileşenler yuvarlama kenarına denk gelmeyebilir ve o zaman bu denetim
    ham değerleri basan bir uygulamadan ayırt etmez (ölçüldü: `yaşam dışı` mutasyonu sahte kayıtta
    sessiz geçiyor, gerçek kayıtta düşüyor)."""
    # Bölüm önsözü kimliği **kapsamlandırmak** zorunda: bandı iki satır sonraki blok veriyor ama
    # okuma sırası önsöz → tablo, yani önsöz bandsız bir kimlik iddia edemez (tur 6, R33)
    onsoz = metin.split("=== AYRIŞTIRMA ===")[1].split("\n---")[0]
    assert "çarpımı **ham değerlerde** gerçek oranın kendisidir" in onsoz, onsoz
    blok = _blok(metin, "AYRIŞTIRMA", "gerçeğin bileşimi — yol")
    assert rapor.s(rapor.BASILAN_CARPIM_BANDI, 3) in blok, blok[:800]
    n = len(rapor.hakem.EGILIM_BILESENLERI)
    bolme = 0.0
    for sezon in ("AW24", "SS25"):
        for satir in _son_sayilar(blok, sezon, n + 3):
            gercek, hucreler, carpim, yasam_disi = satir[0], satir[1:1 + n], satir[-2], satir[-1]
            bekle = dict(zip(rapor.hakem.EGILIM_BILESENLERI, hucreler))
            assert carpim == rapor.yuv(math.prod(hucreler), 3), satir
            assert yasam_disi == rapor.yuv(
                math.prod(v for a, v in bekle.items() if a not in rapor.YASAM_DISI_HARIC), 3), satir
            assert abs(carpim - gercek) <= rapor.BASILAN_CARPIM_BANDI, satir
            # Okuyucunun `gerçek ÷ (yaşam × statik)` bölmesinin bu sütundan ayrışması
            bolen = bekle["yasam"] * bekle["statik"]
            bolme = max(bolme, abs(rapor.yuv(gercek / bolen, 3) - yasam_disi))
    # Blok o ayrışmayı **basıyor** ve basılan sayı satırlardan yeniden kurulabilmeli (tur 6 bulgu 2:
    # cümle bandsızdı ve okuyucunun bölmesi iki satırda 0,002 penceresini aşıyordu)
    assert "ölçülen en büyük ayrışma" in blok, blok[:900]
    assert f"ayrışma {rapor.s(bolme, 3)} " in blok, (rapor.s(bolme, 3), blok[:900])
    assert bolme > rapor.BASILAN_CARPIM_BANDI, (bolme, "bölme penceresi çarpım penceresinden geniş "
                                                       "olmalı, yoksa cümlenin gerekçesi yok")
    # Alt kategori bloğu aynı kuralı izler (orada `yaşam dışı` sütunu yok)
    alt_blok = _blok(metin, "AYRIŞTIRMA", "gerçeğin bileşimi × alt kategori")
    for satir in _son_sayilar(alt_blok, "AW24", n + 2):
        assert satir[-1] == rapor.yuv(math.prod(satir[1:1 + n]), 3), satir
        assert abs(satir[-1] - satir[0]) <= rapor.BASILAN_CARPIM_BANDI, satir


def test_ayristirma_carpimlari_basilan_hucrelerden_kuruluyor(kurulu):
    """**Tur 5 devri (b) ve (c).** `çarpım` ham bileşenlerin çarpımıydı: okuyucu basılan altı hücreyi
    çarpınca dört satırın üçünde başka bir sayı buluyordu. `yaşam dışı çarpan`ın ise raporda hiçbir
    tanımı yoktu ve basılan satırdan türetilemiyordu. İkisi de artık basılan hücrelerden kurulur."""
    ortam, _ = kurulu
    ayristirma_carpimlarini_dogrula(rapor.yaz(ortam))


# ---------------------------------------------------------------------------
# SAHNE
# ---------------------------------------------------------------------------


def _sahne_tablosu(blok: str, basliklar: list[str]) -> list[list[float]]:
    """Bloğun tablosunun veri satırları (başlık satırından sonraki, sayı taşıyan satırlar)."""
    satirlar = blok.splitlines()
    i = [n for n, x in enumerate(satirlar) if x.split() == basliklar][0]
    cikti = []
    for satir in satirlar[i + 1:]:
        p = satir.split()
        if not p or not re.fullmatch(r"[+−]?[\d.]*,?\d+", p[0]):
            break
        cikti.append([_sayi(x) for x in p if re.fullmatch(r"[+−]?[\d.]*,?\d+", x)])
    return cikti


def test_sahne_haftalik_tablosu_kendi_aritmetigini_tasiyor(kurulu):
    """**Bu bölümün en çok ısıran satırı.** Haftalık tablo "fazla = E1 − gerçek" diyor ve `fazla`
    sütununu **kayıttan** basıyor (raporun kendi çıkarmasını basmak sütunu tanım gereği tutarlı
    yapar ve iddiayı boşaltırdı). Basılan iki hücreden kurulan fark o sütunun kendisi olmalı: ham
    değerlerden yuvarlanan bir fark gözle farklı çıkıyor (ölçülen raporda hafta 16: ham 0,6125 →
    0,613, basılan hücrelerle 0,815 − 0,203 = 0,612; fikstürde aynı ayrışma hafta 4'te var).
    Hücre özeti de haftalardan kurulabilmeli."""
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    blok = _blok(metin, "SAHNE", "sahnenin evre 2 haftaları")
    basliklar = ["hafta", "stoklu", "gün", "E1", "oranı", "gerçek", "oran", "fazla", "fazla",
                 "beklenen", "adet"]
    satirlar = _sahne_tablosu(blok, basliklar)
    assert len(satirlar) >= 3, blok
    for hafta, gun, e1, gercek, fazla, adet in satirlar:
        assert fazla == rapor.fark(gercek, e1, 3), (hafta, e1, gercek, fazla)
        assert gun == rapor.yuv(gun, 0), (hafta, gun, "stoklu gün tam sayı basılmalı")
        assert adet >= 0
    # Özet bloğundaki iki oran haftalardan kurulabiliyor (gün ağırlıklı / düz ortalama)
    ozet = _blok(metin, "SAHNE", "sahne: kimlik ve özet")
    e1_ozet = [float(x.split()[-1].replace(".", "").replace(",", "."))
               for x in ozet.splitlines() if x.strip().startswith("E1 oranı")][0]
    gercek_ozet = [float(x.split()[-1].replace(".", "").replace(",", "."))
                   for x in ozet.splitlines() if x.strip().startswith("gerçek oran")][0]
    gunler = [r[1] for r in satirlar]
    agirlikli = sum(g * r[3] for g, r in zip(gunler, satirlar)) / sum(gunler)
    duz = sum(r[2] for r in satirlar) / len(satirlar)
    assert abs(agirlikli - gercek_ozet) <= rapor.ORAN_ORTALAMA_BANDI, (agirlikli, gercek_ozet)
    assert abs(duz - e1_ozet) <= rapor.ORAN_ORTALAMA_BANDI, (duz, e1_ozet)
    # Blok bandı **basıyor** (eşitlik iddia eden her blok bandını basar)
    assert rapor.s(rapor.ORAN_ORTALAMA_BANDI, 3) in blok, blok[:900]


def test_sahne_aday_listesi_basiliyor_ve_siralama_kurulabiliyor(kurulu):
    """Sahnenin "aday listesinin başı" olduğu korunumla çivili; **okuyucu** da görmeli: aday listesi
    basılır ve `fazla` sütunu listenin kendi iki oranından kurulur, yani sıralama elle yeniden
    kurulabilir. Sahne ilk satırdır."""
    ortam, kayit = kurulu
    metin = rapor.yaz(ortam)
    blok = _blok(metin, "SAHNE", "aday listesi")
    sahne = kayit["sahne"]["sahne"]
    satirlar = _sahne_tablosu(blok, ["sıra", "option", "ad", "mağaza", "en", "fazla", "veren",
                                     "hafta", "E1", "oranı", "gerçek", "oran", "fazla", "fazla",
                                     "beklenen", "adet"])
    assert len(satirlar) == len(kayit["sahne"]["adaylar"]), blok
    # Sıralamanın kendisi: `fazla` sütunu kaydın iki oranından kurulduğu için sütunun **azalan**
    # olması kaydın sırasının iddiasıdır (sırası bozuk bir kayıt burada düşer)
    fazlalar = [satir[4] for satir in satirlar]
    assert fazlalar == sorted(fazlalar, reverse=True), fazlalar
    ilk = [x for x in blok.splitlines() if x.strip().startswith("1 ")][0]
    assert sahne["option_id"] in ilk and sahne["magaza_id"] in ilk, ilk
    # İlk adayın hesaplanan fazlası, özet bloğunun **kayıttan** bastığı fazlanın kendisi: iki ayrı
    # blok, iki ayrı köken (aday listesinin oranları ↔ çizelge satırının `fazla` alanı)
    ozet = _blok(metin, "SAHNE", "sahne: kimlik ve özet")
    ozet_fazla = [_sayi(x.split()[-1]) for x in ozet.splitlines()
                  if x.strip().startswith("fazla (E1 − gerçek)")][0]
    assert fazlalar[0] == ozet_fazla, (fazlalar[0], ozet_fazla)


def test_sahne_fazlanin_magazaya_gore_degistigini_soyluyor(kurulu, monkeypatch):
    """**İnceleme C1.** Bölüm "ölçülen fazla option-dalga düzeyinde aynı; mağaza yalnız ölçeği
    değiştiriyor" diyordu, oysa aynı bölümün option bloğu fazlayı bir aralık olarak basıyor:
    `hikaye._olc`'de `e1_oran` eğriden (option-dalga düzeyi), `gercek_oran` hücreden gelir, yani
    `fazla` mağazaya göre değişir. Rapor artık ölçüleni söylüyor: `E1 oranı` option'ın bütün
    mağazalarında aynı (korunum), değişen `gerçek oran`, ve aday satırı option'ın **en büyük**
    hücresi. Sıralamanın ölçeği de basılı: option içi yayılım, 1. ile 2. aday arasındaki farkın kaç
    katı."""
    ortam, kayit = kurulu
    metin = rapor.yaz(ortam)
    bolum = metin.split("=== SAHNE ===")[1].split("\n=== ")[0]
    for yasak in ("fazla option-dalga düzeyinde aynı", "mağaza yalnız ölçeği değiştiriyor",
                  "Mağaza sahneyi değiştirmez",
                  # **Yeniden inceleme 2.** O hücre option'ın hücrelerinden **biri** (en büyük
                  # fazlalı olanı); "bir hücresi değil" olduğu gibi yanlış.
                  "option'ın bir hücresi değil"):
        assert yasak not in bolum, yasak
    opt = kayit["sahne"]["konum"]["option"]
    yayilim = rapor.fark(opt["en_az_fazla"], opt["en_cok_fazla"], 3)
    assert yayilim > 0, "fikstürde option içi yayılım yok: C1 sınanamaz"
    adaylar = kayit["sahne"]["adaylar"]
    aday_farki = rapor.fark(adaylar[1]["e1_oran"] - adaylar[1]["gercek_oran"],
                            adaylar[0]["e1_oran"] - adaylar[0]["gercek_oran"], 3)
    assert rapor.oran3(yayilim) in bolum, (yayilim, bolum[:400])
    assert rapor.oran3(aday_farki) in bolum, (aday_farki, bolum[:400])
    # Oran **büyük olanın küçüğe** bölümü ve sonuç cümlesi dala bağlı: fikstürde fark yayılımı
    # aşıyor (0,018 ↔ 0,009), ölçülen raporda tersi (0,001 ↔ 0,033)
    kat = rapor.bolum(max(yayilim, aday_farki), min(yayilim, aday_farki), 3, 3)
    assert f"{rapor.s(kat, 0)} katı" in bolum, (kat, bolum)
    olcek = [x for x in bolum.splitlines() if "Sıralamanın ölçeği" in x]
    assert len(olcek) == 1, bolum
    if rapor.yuv(aday_farki, 3) > rapor.yuv(yayilim, 3):
        assert "aşıyor" in olcek[0] and "içinde" not in olcek[0], olcek[0]
    else:
        assert "içinde" in olcek[0] and "aşıyor" not in olcek[0], olcek[0]
    # `E1 oranı`nın option içinde sabit olduğu **korunumla** sınanıyor
    ek = _korunum_listesi(ortam, monkeypatch)
    turler = {t for t, _m, _o, _s in ek}
    assert "SAHNE/konum·option'ın E1 oranı mağazalar arası aynı" in turler, sorted(
        t for t in turler if t.startswith("SAHNE/konum"))


def test_olcek_sozu_dort_dali_da_olcuyor():
    """**Yeniden inceleme 1.** "Sıralamanın ölçeği" cümlesi iki kusur taşıyordu: (a) 1. ile 2. aday
    arasındaki fark 0,000'e yuvarlanırsa cümle **hiç basılmıyordu** — yani C1'in düzelttiği açıklama
    sessizce kayboluyordu; (b) sonuç cümlesi (`sıra option seçimidir`) kendi hesapladığı
    karşılaştırmanın iki dalında da basılıyordu, üstüne oran ters bölünüyordu (fikstürde yayılım
    0,009, fark 0,018 iken "yayılım farkın 1 katı" basıyordu). Dört dal da ölçülen şeyi söylüyor."""
    icinde = rapor._olcek_sozu(0.033, 0.001)
    assert "33 katı" in icinde and "içinde" in icinde and "aşıyor" not in icinde
    asan = rapor._olcek_sozu(0.009, 0.018)
    assert "2 katı" in asan and "aşıyor" in asan and "içinde" not in asan
    esit = rapor._olcek_sozu(0.033, 0.0)
    assert "0,000" in esit and "eşitlik bozması" in esit and "katı" not in esit
    tek = rapor._olcek_sozu(0.033, None)
    assert "tek satır" in tek and "katı" not in tek
    # Yayılım basılan hanede sıfırken oran kurulamaz: bölme yapılmaz, ölçülen şey yazılır
    yayilimsiz = rapor._olcek_sozu(0.0, 0.018)
    assert "katı" not in yayilimsiz and "sıfır" in yayilimsiz


def test_sahne_aday_farki_sifirsa_olcek_cumlesi_yine_basiliyor(ortam):
    """**Yeniden inceleme 1.** C1'in açıklaması her sahnede basılmalı: 1. ile 2. aday basılan hanede
    eşitse de yayılım ve fark görünür, cümle yalnız **dalını** değiştirir."""
    kayit = sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti())
    sh = kayit["sahne"]
    sh["adaylar"][1]["e1_oran"] = sh["adaylar"][0]["e1_oran"]
    sh["adaylar"][1]["gercek_oran"] = sh["adaylar"][0]["gercek_oran"]
    (Path(ortam.cikti) / rapor.hikaye.SAHNE_ADI).write_text(
        json.dumps(sh, ensure_ascii=False, indent=1), encoding="utf-8")
    metin = rapor.yaz(ortam)
    blok = _blok(metin, "SAHNE", "aday listesi")
    assert "Sıralamanın ölçeği" in blok, blok
    assert "eşitlik bozması" in blok, blok
    opt = sh["konum"]["option"]
    assert rapor.oran3(rapor.fark(opt["en_az_fazla"], opt["en_cok_fazla"], 3)) in blok


def test_sahne_tur_sayisi_defteri_bugunku_sayiyi_soyluyor():
    """**Yeniden inceleme 3.** `rapor.py`'nin kuralı: tür sayısındaki her artış satırın üstündeki
    defter yorumunda gerekçelenir ("değiştirmek bilinçli bir eylem olur"). Yorum bayatlayınca satırla
    çelişiyordu (`131 → 152` yazarken satır 154 diyordu)."""
    onceki = Path(rapor.__file__).read_text(encoding="utf-8").split("KORUNUM_TUR_SAYISI = ")[0]
    defter = onceki[onceki.rindex("# 131"):]           # tür sayımının defter bloğu
    assert str(rapor.KORUNUM_TUR_SAYISI) in defter, defter


def test_sahne_zorunlu_korunum_ne_yaptigini_dogru_soyluyor(kurulu, monkeypatch):
    """**İnceleme I1.** Bölüm "kayıt sahneyi iki ayrı yoldan üretilmiş iki kopya hâlinde taşır"
    diyordu; `hikaye.kayit`'ta türetme **tek**, iki okuma var (`adaylar[0]` ve onun kimlikleriyle
    bulunan çizelge satırı), yani o korunum yazan tarafa göre yapı gereği doğrudur ve yalnız eski ya
    da elle düzenlenmiş JSON'da düşer. İki sonuç: (a) rapor korunumun ne yaptığını ve ölçüm
    sürüklenmesini neyin yakaladığını (`veri` testi) söylemeli; (b) türün sınıfı `kayıt sağlaması`,
    `kimlik` değil — basılan "bağımsız üretilmiş iki değeri karşılaştırıyor" sayısı yoksa şişer."""
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    bolum = metin.split("=== SAHNE ===")[1].split("\n=== ")[0]
    assert "iki ayrı yoldan üretilmiş" not in bolum
    assert "test_sahne_kaydi_adaylarin_ilkini_tasiyor" in bolum, bolum[:1200]
    assert "elle düzenlenmiş" in bolum, bolum[:1200]
    # **Yeniden inceleme 4.** O test sözlük eşitliği karşılaştırıyor, bayt eşitliği değil; ve `veri`
    # işaretli olduğu için temiz bir kopyada atlanıyor. Sürüklenmeyi yakalayan tek şey olarak
    # gösterilen bir güvencenin ne zaman **koşmadığı** da basılmalı (I1'in kendi mantığı).
    assert "bayt bayt" not in bolum
    assert "PERAKENDE_V4_DB" in bolum, bolum[:1600]
    assert "atlanıyor" in bolum or "atlanır" in bolum, bolum[:1600]
    tur = "SAHNE/sahne·aday listesinin başı"
    assert tur in rapor.KAYIT_SAGLAMASI, "zorunlu korunum kayıt sağlaması olarak sınıflanmalı"
    assert rapor.korunum_sinifi(tur) == "kayit"


def test_sahne_lam0_bolmesini_kendisi_soyluyor(kurulu):
    """**İnceleme I2.** `evre 2 λ0` satırı okuru `(evre 2 λ0 ÷ gün) ÷ (pencere λ0 ÷ gün)` bölmesine
    davet ediyor, ama o bölme basılan `gerçek oran`ı vermiyor: oranlar λ0'ın **eğilim** bileşeni
    üstünden ölçülüyor, λ0 satırları talebin büyüklüğünü veriyor. Rapor bölmenin sonucunu ve ölçülen
    ayrışmayı kendisi basmalı."""
    ortam, kayit = kurulu
    metin = rapor.yaz(ortam)
    bolum = metin.split("=== SAHNE ===")[1].split("\n=== ")[0]
    sahne = kayit["sahne"]["sahne"]
    lam0_orani = rapor.yuv((rapor.yuv(sahne["evre2_lam0"], 1) / rapor.yuv(sahne["evre2_gun"], 0))
                           / (rapor.yuv(sahne["pencere_lam0"], 1)
                              / rapor.yuv(sahne["pencere_gun"], 0)), 3)
    assert rapor.oran3(lam0_orani) in bolum, (lam0_orani, bolum)
    ayrisma = abs(lam0_orani - rapor.yuv(sahne["gercek_oran"], 3))
    assert rapor.s(ayrisma, 4) in bolum, (ayrisma, bolum)
    assert "eğilim" in bolum and "lam0_egilim" in bolum
    # **Yeniden inceleme 6.** Bölme kurulamıyorsa (basılan payda sıfır) `None > bant` karşılaştırması
    # `TypeError` atardı: yazılan koruma kullanılmıyordu. Artık gerçekten koruyor.
    kurulamaz = rapor._lam0_sozu(dict(sahne, evre2_gun=0.0))
    assert "kurulamıyor" in kurulamaz, kurulamaz
    assert rapor._lam0_sozu(sahne) in bolum


def test_sahne_sayim_etiketleri_sayi_diyor(kurulu):
    """**İnceleme I3.** `E1'in gerçeğin üstünde kaldığı hafta  7` bir **sayım**, ama etiket hafta
    numarası gibi okunuyor ve iki satır yukarıda "pencere hafta 7–10" basılı. `sayi_denetimi` bunu
    yakalayamaz (7 ≤ 10). Etiketler sayım olduğunu söylemeli."""
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    ozet = _blok(metin, "SAHNE", "sahne: kimlik ve özet")
    etiketler = [x.strip() for x in ozet.splitlines() if x.startswith("  ") and "hafta" in x]
    sayim = [x for x in etiketler if x.startswith("E1'in gerçeğin üstünde")
             or x.startswith("ölçülen evre 2 haftası")]
    assert len(sayim) == 2, etiketler
    for satir in sayim:
        assert "sayısı" in satir, satir


def test_sahne_kirilgan_korunumlari_ve_yarma_capini_basiyor(kurulu, monkeypatch):
    """**İnceleme I4.** Dört korunum sahnenin bugünkü biçimine bağlıdır (evre 2'de tek bir stoksuz
    hafta ikisini, ham ile basılan argmax/işaret ayrışması öbür ikisini düşürür) ve biri düştüğünde
    `korunum()` patladığı için **bütün** `cikti/rapor.txt` basılmaz. Rapor bunu adıyla söylemeli;
    liste eskimesin diye adlar koddan basılıyor ve her adın gerçekten koştuğu sınanıyor."""
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    bolum = metin.split("=== SAHNE ===")[1].split("\n=== ")[0]
    assert len(rapor.SAHNE_KIRILGAN_TURLERI) == 4, rapor.SAHNE_KIRILGAN
    ek = _korunum_listesi(ortam, monkeypatch)
    kosan = {t for t, _m, _o, _s in ek}
    for tur in rapor.SAHNE_KIRILGAN_TURLERI:
        assert tur in kosan, f"{tur} hiç koşmuyor: kırılgan listesi eskimiş"
        assert tur.split("·")[-1] in bolum, (tur, bolum)
    assert "bütün" in bolum and rapor.RAPOR_ADI in bolum


def test_uc_sozu_beraberligi_olcuyor():
    """**İnceleme m1.** `_uc_sozu` `d >= en_cok` olduğunda "kümenin en büyüğü" basıyordu: beraberlik
    kesin maksimum gibi görünüyordu. Ölçülen gerçek raporda havuzun en büyük fazlasına **eşit yedi
    hücre** var. Söz artık uca eşit hücre sayısını okuyor."""
    tek = {"medyan_fazla": 0.3, "en_cok_fazla": 0.5, "en_az_fazla": 0.1,
           "en_cok_fazla_hucre": 1, "en_az_fazla_hucre": 1}
    coklu = dict(tek, en_cok_fazla_hucre=7)
    assert rapor._uc_sozu(0.5, tek) == "kümenin en büyüğü"
    assert "eşit" in rapor._uc_sozu(0.5, coklu) and "7" in rapor._uc_sozu(0.5, coklu)
    assert rapor._uc_sozu(0.4, tek) == "medyanın üstünde"
    assert rapor._uc_sozu(0.2, tek) == "medyanın altında"
    assert rapor._uc_sozu(0.1, dict(tek, en_az_fazla_hucre=3)) == (
        "kümenin en küçüğüne eşit (3 hücre)")


def test_sahne_havuzu_ve_yuzdelikleri_tanimli(kurulu):
    """Havuz sayıları **tanımıyla** basılır: dalga hücreleri havuzu toplar, medyanın tanımı yazılı ve
    yüzdeliğin tanımı (doğrusal aradeğerleme) ile komşu sıra istatistikleri basılı — yoksa okuyucu
    0,444'ü raporun hiçbir satırından yerine koyamaz."""
    ortam, kayit = kurulu
    metin = rapor.yaz(ortam)
    havuz_blok = _blok(metin, "SAHNE", f"{rapor.hikaye.ALT_KATEGORI} havuzu")
    satirlar = _sahne_tablosu(havuz_blok, ["dalga", "hücre", "option", "mağaza", "en", "az",
                                           "fazla", "medyan", "fazla", "en", "çok", "fazla",
                                           "medyan", "fazla", "beklenen", "adet"])
    assert len(satirlar) == len(kayit["sahne"]["konum"]["dalgalar"]), havuz_blok
    havuz_satiri = [x for x in havuz_blok.splitlines() if x.strip().startswith("havuz ")][0]
    hucre = int(havuz_satiri.split()[1].replace(".", ""))
    assert sum(int(r[1]) for r in satirlar) == hucre, (satirlar, hucre)
    assert "ortadaki iki değerin ortalaması" in havuz_blok
    yer = _blok(metin, "SAHNE", "sahnenin havuzdaki yeri")
    assert "doğrusal aradeğerleme" in yer
    assert "komşu alt" in yer and "ağırlık" in yer and "sıra" in yer
    for q in rapor.hikaye.YUZDELIKLER:
        assert f"\n  {q}  " in yer or f"\n  {q} " in yer, (q, yer)
    # **İnceleme m2.** 630 değerlik dizi raporda basılı DEĞİL; basılı olan hane. Satır komşulardan
    # kurulabiliyor, mesele sözcük: "basılan değerlerinin dizisi" olmayan bir şeye atıf yapıyordu.
    assert "basılan `fazla` değerlerinin sıralı dizisinden" not in yer, yer[:400]
    assert "basıldığı hanede" in yer, yer[:400]


def test_sahne_gun_agirligi_bu_hucrede_ayrim_yapmiyorsa_soyluyor(kurulu):
    """**İnceleme m7.** Bölüm "**gün ağırlıklı**" ile "**düz**" ayrımını kalınla vurguluyor; bu
    ölçümde yedi haftanın stoklu günü de eşitse iki kural aynı aritmetiği koşuyor. Rapor hangisinin
    geçerli olduğunu **ölçüp** söylemeli (fikstürde günler eşit değil: orada ayrım gerçek)."""
    ortam, kayit = kurulu
    metin = rapor.yaz(ortam)
    blok = _blok(metin, "SAHNE", "sahnenin evre 2 haftaları")
    gunler = {rapor.yuv(h["gun"], 0) for h in kayit["sahne"]["haftalar"]}
    if len(gunler) == 1:
        assert "aynı aritmetiği" in blok, blok[:900]
    else:
        assert "stoklu günü eşit değil" in blok, blok[:900]


def test_sahne_prozası_nicelik_iddia_etmiyor(kurulu):
    """SAHNE'nin **basılan** cümlelerinde kodun hesaplamadığı nicelik olmamalı (efsane bloğundaki
    yasak aynı kökle burada da geçerli): "çoğu hücre", "hepsi", "biri" gibi bir niteleme ölçülmemiş
    bir dağılım iddiasıdır. Yerindeki niteleme (`kümenin en büyüğü`, `medyanın üstünde`) **koddan**
    gelir: basılan medyan ve uçlarla karşılaştırılarak hesaplanır."""
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    bolum = metin.split("=== SAHNE ===")[1].split("\n=== ")[0]
    for satir in bolum.splitlines():
        m = UYELIK_SAYISI.search(satir)
        assert not m, (m.group(0), satir)
    # Ölçülen niteleme basılı olmalı, yoksa test yalnız sessizliği ödüllendirir
    assert "Ölçülen yer:" in bolum
    assert ("kümenin en büyüğü" in bolum or "medyanın üstünde" in bolum
            or "medyanın altında" in bolum or "kümenin en küçüğü" in bolum), bolum


def test_sahne_kaydi_tazeligi_denetleniyor(ortam):
    """Eski ya da başka ölçekte yazılmış bir sahne kaydı reddedilir (eski sahne hikâye yazısına
    girmesin); kayıt hiç yoksa rapor **yazılmaz**."""
    sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti())
    (Path(ortam.cikti) / rapor.hikaye.SAHNE_ADI).unlink()
    with pytest.raises(rapor.Eksik) as hata:
        rapor.yaz(ortam)
    assert rapor.hikaye.SAHNE_ADI in str(hata.value)
    assert not (Path(ortam.cikti) / rapor.RAPOR_ADI).exists()


def test_yol_medyani_bes_yolu_basiyor(kurulu):
    """**Tur 5, okuyucu maddesi 2.** Başlık "basılan yol değerlerinden" diyordu ama yalnız yol 0 ile
    medyan basılıyordu: beş girdinin dördü raporda yoktu, yani iddia edilen köken yoktu. Her ölçüt
    için beş yolun değeri de basılmalı."""
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    for _alan, etiket, _uz in rapor.EN_IYI_KRITERLERI:
        blok = _blok(metin, "DOĞRULUK", f"yol medyanı — {etiket}")
        basliklar = [x for x in blok.splitlines() if x.strip().startswith("sezon")][0]
        for yol in sabitler.YOLLAR:
            assert f"yol {yol}" in basliklar, (etiket, basliklar)
        assert "medyan" in basliklar
        # E1 satırının beş yol değeri + medyan: altı sayı
        sayilar = _satir_sayilari(blok, "AW24")
        assert len(sayilar) >= len(sabitler.YOLLAR) + 1, (etiket, sayilar)


def test_farklar_basilan_degerlerden(kurulu):
    """Yürütücünün kuralı: her fark satırı **aynı raporda basılı** iki sayıdan elle yeniden
    hesaplanabilir. Burada manşet (E3 − E1) raporun kendi katkı satırlarından kurulur."""
    ortam, _ = kurulu
    metin = metin_al(ortam)
    katki = _blok(metin, "PARA", "`opt` katkısı (M TL) — iki sezon")
    e1, e3 = _satir_sayilari(katki, "E1"), _satir_sayilari(katki, "E3")
    # E1 ve E3'ün basılan yol katkıları + yol medyanı
    assert len(e1) == len(e3) == len(sabitler.YOLLAR) + 1
    farklar_blok = _blok(metin, "PARA", "E1'e göre fark (M TL) — iki sezon")
    basilan = _satir_sayilari(farklar_blok, "E3")      # "E3 − E1" satırı: E3 ilk sütun
    elle = [rapor.fark(a, b, 2) for a, b in zip(e1[:-1], e3[:-1])]
    assert basilan[:len(elle)] == pytest.approx(elle, abs=1e-9), (e1, e3, basilan)
    # manşet = basılan farkların medyanı (raporun kendi satırından elle kurulabilir)
    assert _manset_farki(metin) == pytest.approx(rapor.medyan(elle, 2), abs=1e-9)


def test_fark_basilan_degerlerden_hesaplaniyor():
    """`fark` iki değeri **önce basıldığı haneye yuvarlar, sonra çıkarır**: bu yüzden her fark satırı
    raporda basılı iki sayıdan elle yeniden kurulabilir. Ham değerleri çıkarıp sonra yuvarlayan bir
    uygulama okuyucunun elde edemeyeceği sayılar basar (fark 0,01 kayar)."""
    assert rapor.fark(1.004, 2.006, 2) == 1.01            # 2,01 − 1,00; ham fark 1,002 → 1,00 olurdu
    assert rapor.fark(0.4, 0.4, 0) == 0.0
    assert rapor.fark(2.5, 1.4, 1) == -1.1
    a, b = 0.0049, 0.0051                                  # ikisi de 0,00 ve 0,01 basılır
    assert rapor.fark(a, b, 2) == 0.01 and rapor.yuv(b - a, 2) == 0.0
    # oran bandı: basılan paydan ve paydadan kurulan oranın yuvarlama penceresi
    assert rapor.oran_tutuyor(1.2023, 0.7357, 0.6120)
    assert not rapor.oran_tutuyor(1.3000, 0.7357, 0.6120)
    assert rapor.oran_bandi(0.7357, 0.6120) < 0.01         # bant gevşek değil


def test_en_iyi_kol_tablodan_okunuyor(kurulu):
    """"Ölçüt başına en iyi kol" satırı, raporun **kendi tablosunun** o sütununun en küçüğünü
    göstermeli (ölçütlerin hepsi "küçük iyi"). Tablo metninden yeniden kurulur."""
    ortam, _ = kurulu
    metin = metin_al(ortam)
    tablo = _blok(metin, "DOĞRULUK", "kol × ölçüt — AW24")
    wape = {kol: _satir_sayilari(tablo, kol)[0] for kol in ("E0", "E1", "E2a", "E2b")}
    iyi = _blok(metin, "DOĞRULUK", "ölçüt başına en iyi kol — AW24")
    satir = [x for x in iyi.splitlines() if x.strip().startswith("WAPE")][0]
    assert satir.split()[-2] == min(wape, key=lambda k: wape[k]), (satir, wape)
    assert _sayi(satir.split()[-1]) == pytest.approx(min(wape.values()), abs=1e-9)
    # yanlılık 1'e yakın olduğu için iyidir: en küçük yanlılık (eksik tahmin eden E0) seçilmemeli
    yanlilik = {kol: _satir_sayilari(tablo, kol)[3] for kol in ("E0", "E1", "E2a", "E2b")}
    yan_satir = [x for x in iyi.splitlines() if x.strip().startswith("evre 2")][0]
    assert yan_satir.split()[-2] == min(yanlilik, key=lambda k: abs(yanlilik[k] - 1)), yan_satir
    assert yan_satir.split()[-2] != min(yanlilik, key=lambda k: yanlilik[k]), "en küçük yanlılık seçilmiş"


def _sayi(metin: str) -> float:
    return float(metin.replace("−", "-").replace(".", "").replace(",", "."))


def _blok(metin: str, bolum: str, alt_baslik: str) -> str:
    """Bölümün `--- alt_baslik … ---` ile açılan bloğu (bir sonraki alt başlığa kadar)."""
    govde = metin.split(f"=== {bolum} ===")[1].split("\n=== ")[0]
    parca = govde.split(f"--- {alt_baslik}")[1]
    return parca.split("\n---")[0]


def _satir_sayilari(blok: str, ilk_sutun: str) -> list[float]:
    for satir in blok.splitlines():
        p = satir.split()
        if p and p[0] == ilk_sutun:
            return [_sayi(x) for x in p[1:] if re.fullmatch(r"[+−]?[\d.]*,?\d+", x)]
    raise AssertionError(f"{ilk_sutun} satırı yok:\n{blok}")


def _manset_farki(metin: str) -> float:
    for satir in metin.splitlines():
        if satir.strip().startswith("MANŞET"):
            return _sayi(re.search(r"[+−][\d.]+,\d+", satir).group(0))
    raise AssertionError("MANŞET satırı yok")


# ---------------------------------------------------------------------------
# Yayımlanacak okumanın kuralları (dağıtımın bağlayıcı kararları)
# ---------------------------------------------------------------------------


def _mini_veri(degerler: dict, alan: str = "wape") -> rapor.Veri:
    """Yalnız `_en_iyi`yi beslemeye yeten en küçük `Veri`: tek (yol, sezon) için kol → değer."""
    satirlar = [{"yol": 0, "sezon": "AW24", "kol": kol, alan: d} for kol, d in degerler.items()]
    return rapor.Veri(oyun={"dogruluk": {"satirlar": satirlar}}, analiz=None, kalibrasyon=None,
                      cikti=Path("."))


def test_en_iyi_esitlikte_kol_secmiyor():
    """**Tur 3'ün ölçüm bulgusu.** AW24 WAPE'inde E2a 0,233908 ve E2b 0,234169: **ikisi de 0,234**
    basılıyor. Ham değere göre sıralamak basılan sayılardan okunamayan bir sıra kurar ("E2a'nın WAPE'i
    en düşük" cümlesi raporun kendi tablosundan doğrulanamaz). Basılan hanede eşit olanlar bu yüzden
    **birlikte** verilir."""
    kollar = ("E0", "E1", "E2a", "E2b")
    v = _mini_veri({"E0": 0.42, "E1": 0.26, "E2a": 0.233908, "E2b": 0.234169})
    esit, deg = rapor._en_iyi(v, 0, "AW24", kollar, "wape")
    assert esit == ["E2a", "E2b"], esit
    assert [rapor.oran3(x) for x in deg] == ["0,234", "0,234"], deg
    # Ayrışan değerlerde tek kol
    v2 = _mini_veri({"E0": 0.42, "E1": 0.26, "E2a": 0.2341, "E2b": 0.2300})
    assert rapor._en_iyi(v2, 0, "AW24", kollar, "wape")[0] == ["E2b"]
    # Eşit kolların değerleri **ham** hâlleriyle değil, basıldıkları hâlleriyle eşit
    assert deg != [0.233908, 0.234169], "ham değerler basılan değer olarak dönmüş"
    # Yanlılıkta ölçü 1'e uzaklık; 1'in iki yanında eşit uzaklık da eşitliktir — ve o durumda iki
    # **farklı** değer eşit iyidir: tek değer basmak ana tabloyla çelişen bir hücre üretir
    v3 = _mini_veri({"E0": 1.4, "E1": 1.3, "E2a": 0.9, "E2b": 1.1}, alan="yanlilik_evre2")
    esit3, deg3 = rapor._en_iyi(v3, 0, "AW24", kollar, "yanlilik_evre2", True)
    assert esit3 == ["E2a", "E2b"], esit3
    assert [rapor.oran3(x) for x in deg3] == ["0,900", "1,100"], deg3


def test_esit_kollar_raporda_birlikte_basiliyor(kurulu, monkeypatch):
    """Eşitlik tabloya ve cümleye `E2a = E2b` olarak girer ve o hücre **hemfikir sayılmaz**: ölçüt
    iki kolu ayırmıyorsa "dört ölçütün en iyisi de aynı kol" denemez."""
    ortam, _ = kurulu
    asil = rapor._en_iyi

    def esitleyen(v, yol, sezon, kollar, alan, birden_uzaklik=False):
        kol, deg = asil(v, yol, sezon, kollar, alan, birden_uzaklik)
        return (["E2a", "E2b"], [deg[0], deg[0]]) if alan == "wape" else (kol, deg)

    monkeypatch.setattr(rapor, "_en_iyi", esitleyen)
    metin = rapor.yaz(ortam)
    assert "WAPE → E2a = E2b" in metin, metin.split("en iyi kol — AW24")[1][:600]
    assert "dört ölçütün en iyisi de aynı kol" not in metin
    # Eşit hücrenin DEĞER sütunu da iki değeri gösterir (tek değer ana tabloyla çelişirdi)
    tablo = _blok(metin, "DOĞRULUK", "ölçüt başına en iyi kol — AW24")
    wape_satiri = [x for x in tablo.splitlines() if x.strip().startswith("WAPE")][0]
    assert wape_satiri.count("=") == 2, wape_satiri


def test_yan_etki_ayri_satir(kurulu):
    """K6: test dışı option'lara akan ciro **ayrı satırdır** ve manşetin hiçbir yerine girmez.
    Sahte kayıtta yan etki ile katkı yayılımları bilerek farklıdır, bu yüzden manşet yan etkiyi
    okursa sayı değişir ve bu test düşer."""
    ortam, kayit = kurulu
    metin = metin_al(ortam)
    assert "YAN ETKİ" in metin
    yan = kayit["oyun"]["bedel"]["toplam"]["yan_etki"]["e3_eksi_e1"]["medyan"]
    manset = kayit["oyun"]["bedel"]["toplam"]["e3_eksi_e1"]["medyan"]
    assert rapor.yuv(rapor.mtl(yan), 2) != rapor.yuv(rapor.mtl(manset), 2)   # fikstür ayırt edici
    for satir in metin.splitlines():
        if satir.strip().startswith("MANŞET"):
            assert rapor.s(rapor.mtl(yan), 2) not in satir, satir
    # yan etki değeri yalnız YAN ETKİ bloğunda
    blok = metin.split("--- YAN ETKİ")[1]
    assert rapor.s(rapor.mtl(yan), 2) in blok


def test_manset_okumasi_sayidan_turetiliyor(ortam):
    """**Tur 3'ün ölçüm bulgusu.** Gerçek kayıtta E3 − E1 medyanı **negatif** (iki sezonda da, beş
    yolun beşinde): gerçeğin eğrisini bilmek bu karar zincirinde para **kaybettiriyor**. "Eğriyi
    yanlış okumanın bedeli" diye sabit basılan bir manşet bu veride yanlış işareti anlatır.

    Manşetin okuması bu yüzden sayıdan türetiliyor; üç durum da sınanır."""
    beklenen = {1: "kazandırıyor", -1: "kaybettiriyor", 0: "ayırt edilemiyor"}
    for isaret, kelime in beklenen.items():
        sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti(), manset_isareti=isaret)
        metin = rapor.yaz(ortam)
        satir = [x for x in metin.splitlines() if x.startswith("MANŞET")]
        assert len(satir) == 1, satir
        assert kelime in satir[0], (isaret, satir[0])
        for oteki, baska in beklenen.items():
            if oteki != isaret:
                assert baska not in satir[0], (isaret, oteki)
        # İşaret basılan medyanla uyumlu
        sayi = float(re.search(r"[+−]?[\d.]+,\d+", satir[0]).group(0)
                     .replace("−", "-").replace(".", "").replace(",", "."))
        assert (sayi > 0) is (isaret > 0) and (sayi < 0) is (isaret < 0), (isaret, sayi)


def test_siralama_esitlikten_ayrisiyorsa_kendi_cumlesi(kurulu, monkeypatch):
    """**Tur 4.** Bir hücre yalnız **eşitlik** yüzünden hemfikir sayılmıyorsa (dört ölçüt aynı eşitlik
    dizgesini veriyor), eski kod `else` dalına düşüp boş bir sezon listesiyle
    "… aynı sıraya koymuyor ( hücresinde …)" basıyordu: hem bozuk bir cümle hem **yanlış** bir iddia —
    ölçütler aynı sıraya koyuyor, yalnız iki kolu ayırmıyor."""
    ortam, _ = kurulu
    asil = rapor._en_iyi

    def hep_esit(v, yol, sezon, kollar, alan, birden_uzaklik=False):
        _kol, deg = asil(v, yol, sezon, kollar, alan, birden_uzaklik)
        return ["E2a", "E2b"], [deg[0], deg[0]]

    monkeypatch.setattr(rapor, "_en_iyi", hep_esit)
    metin = rapor.yaz(ortam)
    madde = [x for x in metin.split("=== SINIRLAR ===")[1].splitlines() if x.startswith("3.")][0]
    assert "ayırmıyor" in madde, madde
    assert "aynı sıraya koymuyor" not in madde, madde
    assert " hücresinde" not in madde, f"boş sezon listesi: {madde}"
    assert "E2a = E2b" in madde, madde
    # Gerçekten ayrışan hücrede (eşitlik + ayrışma birlikte) kol listesi **kollardan** kurulmalı:
    # "en iyi çıkan kollar: E2a, E2a = E2b, E2b" okunamaz bir liste olurdu
    def wape_esit(v, yol, sezon, kollar, alan, birden_uzaklik=False):
        kol, deg = asil(v, yol, sezon, kollar, alan, birden_uzaklik)
        return (["E2a", "E2b"], [deg[0], deg[0]]) if alan == "wape" else (kol, deg)

    monkeypatch.setattr(rapor, "_en_iyi", wape_esit)
    sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti(), olcut_ayrisir=True)
    karisik = rapor.yaz(ortam)
    madde2 = [x for x in karisik.split("=== SINIRLAR ===")[1].splitlines()
              if x.startswith("3.")][0]
    liste = madde2.split("en iyi çıkan kollar: ")[1].split(")")[0]
    assert " = " not in liste, madde2
    assert all(x.strip() in rapor.KOLLAR for x in liste.split(",")), liste
    # İki hücre ayrışıyorsa Türkçe çoğul: "hücrelerinde"
    assert "hücrelerinde" in madde2 and "), SS25 (yaz) hücresinde" not in madde2, madde2


def test_yan_etki_sifir_hucresi_dusurulur(ortam):
    """**İnceleyicinin adlandırdığı kenar.** `PARA/yan etki·manşetten ayrı` bir eşitsizlik iddiası:
    bir sezonun manşet medyanı ile yan etki medyanı **ikisi de tam 0** ise sağlanamaz. Kural, eşiği
    gevşetmek değil o **hücrenin** denetimini düşürmek — ve rapor düşürdüğünü söylemek."""
    sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti(), manset_isareti=0, yan_sifir=True)
    metin = rapor.yaz(ortam)                     # düşmemeli
    assert "ikisi de tam sıfır" in metin, metin.split("=== PARA ===")[1][:3000]
    # Düşürülen hücre dışında korunum hâlâ koşuyor
    assert "denetim tuttu" in metin


def test_tek_olcutle_siralama_yok(kurulu):
    """Dağıtımın bağlayıcı kararı: iki birleşik ölçüt **yan yana** basılır ve "kazanan" satırı yoktur
    (iki düzeltmeyi farklı ölçütler farklı sıraya koyuyor)."""
    ortam, _ = kurulu
    metin = metin_al(ortam)
    tablo = _blok(metin, "DOĞRULUK", "kol × ölçüt — AW24")
    # Giriş paragrafı iki ölçütü de anıyor; sınanan şey **tablonun sütunları** olmalı
    baslik = [x for x in tablo.splitlines() if x.split()[:1] == ["kol"]][0]
    assert "WAPE" in baslik and "simetrik WAPE" in baslik, baslik
    assert baslik.index("WAPE") < baslik.index("simetrik WAPE")       # yan yana, bu sırayla
    for kol in ("E0", "E1", "E2a", "E2b"):
        assert len(_satir_sayilari(tablo, kol)) == len(rapor.OLCUT_BASLIKLARI), kol
    assert "kazanan" not in metin.lower()
    assert "en iyi" in metin.lower()            # ölçüt başına en iyi kol basılır, tek sıra yok


def test_ayristirma_hata_yerini_iddia_etmez(kurulu):
    """Görev 6'nın geri çektiği okuma geri konamaz: `ayristir` **gerçeğin bileşimini** verir, kolun
    hatasının nerede olduğunu değil. Bu cümlenin raporda yeniden belirmesi kusurdur."""
    ortam, _ = kurulu
    metin = metin_al(ortam).lower()
    for yasak in ("hata yaşam", "hatanın tamamı", "hata bileşeni", "hatanın bileşen"):
        assert yasak not in metin, yasak
    assert "gerçeğin eğilimi neyden" in metin or "gerçeğin bileşimi" in metin


def test_kalibrasyon_buldu_demez(kurulu):
    """α tablosu düz (en iyi ile ikincinin farkı ‰ mertebesinde): rapor tabloyu basabilir ama
    kalibrasyonun α'yı "bulduğunu" söyleyemez; farkı **ölçüp** basar."""
    ortam, _ = kurulu
    metin = metin_al(ortam)
    assert "buldu" not in metin
    kontrol = metin.split("=== KONTROL ===")[1].split("===")[0]
    assert "düz" in kontrol and "ikinci" in kontrol


# ---------------------------------------------------------------------------
# Eksik ve eski girdi
# ---------------------------------------------------------------------------


def test_eksik_girdi_rapor_yazmaz(ortam):
    """Girdi eksikse kesin kipte rapor **yazılmaz** (çıkış 1); `--taslak` bölümü atlar ve çıkış 2
    verir (o çıktı yazılara kaynak olamaz)."""
    sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti())
    (Path(ortam.cikti) / "analiz.json").unlink()
    with pytest.raises(rapor.Eksik) as hata:
        rapor.yaz(ortam)
    assert "analiz.json" in str(hata.value)
    assert not (Path(ortam.cikti) / rapor.RAPOR_ADI).exists()
    metin = rapor.yaz(ortam, taslak=True)
    assert "TASLAK" in metin and "[eksik:" in metin
    # Taslak **kendi** dosyasına yazar; sayı denetiminin okuduğu yol boş kalır
    assert not (Path(ortam.cikti) / rapor.RAPOR_ADI).exists(), "taslak rapor.txt'e yazdı"
    taslak_dosya = Path(ortam.cikti) / rapor.TASLAK_ADI
    assert taslak_dosya.is_file() and taslak_dosya.read_text(encoding="utf-8") == metin


def test_main_cikis_kodlari(ortam, monkeypatch, capsys):
    """CLI: temiz rapor 0, taslak 2, eksik girdi 1, bozuk korunum 1. `ortam_modulu.kur` yamalanır:
    gerçek `cikti/` (ızgaranın yazdığı dizin) testte **okunmaz ve yazılmaz**."""
    monkeypatch.setattr(rapor.ortam_modulu, "kur", lambda *a, **k: ortam)
    assert rapor.main([]) == 1                                  # oyun.json yok
    assert "Eksik" in capsys.readouterr().err
    sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti())
    assert rapor.main([]) == 0
    assert rapor.main(["--taslak"]) == 2
    sr.yaz(Path(ortam.cikti), bozuk="para_katki", analiz_kodu=analiz.kod_ozeti())
    capsys.readouterr()
    assert rapor.main([]) == 1
    assert "korunum bozuldu" in capsys.readouterr().err


def test_eski_analiz_reddedilir(ortam):
    """`analiz.json` bugünkü `analiz.py` ile yazılmamışsa rapor onu kabul etmez (eski keşif sayıları
    yazıya girmesin)."""
    sr.yaz(Path(ortam.cikti), analiz_kodu="eskikod")
    with pytest.raises(rapor.Eksik) as hata:
        rapor.yaz(ortam)
    assert "analiz.json" in str(hata.value)


def test_eksik_kosu_reddedilir(ortam):
    """Izgara yarımsa (bir koşu kayıtta yok) rapor düşer: yarım ızgaranın manşeti yayımlanamaz."""
    kayit = sr.yaz(Path(ortam.cikti), analiz_kodu=analiz.kod_ozeti())
    o = kayit["oyun"]
    del o["kosular"]["y3_E2b_opt_SS25"]
    (Path(ortam.cikti) / "oyun.json").write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")
    with pytest.raises((rapor.Eksik, AssertionError)) as hata:
        rapor.yaz(ortam)
    assert "y3_E2b_opt_SS25" in str(hata.value)


# ---------------------------------------------------------------------------
# Sayı denetimi (ortak paketin sarmalayıcısı)
# ---------------------------------------------------------------------------


def _yazi_yaz(dizin: Path, govde: str) -> Path:
    dizin.mkdir(parents=True, exist_ok=True)
    (dizin / "deneme.mdx").write_text(f"---\nbaslik: deneme\nsira: 1\n---\n\n{govde}\n", encoding="utf-8")
    return dizin


def test_sayi_denetimi_raporda_olani_gecirir(kurulu, tmp_path, capsys):
    """Rapordaki bir sayıyı taşıyan yazı geçer (çıkış 0)."""
    ortam, _ = kurulu
    metin = metin_al(ortam)
    sayi = sorted(re.findall(r"\d{1,3}(?:\.\d{3})+", metin))[0]
    yazi = _yazi_yaz(tmp_path / "yazi", f"Ölçülen değer {sayi} oldu.")
    kod = sayi_denetimi.main(["--yazi", str(yazi), "--rapor", str(Path(ortam.cikti) / rapor.RAPOR_ADI)])
    assert kod == 0, capsys.readouterr().out


def test_sayi_denetimi_olmayani_yakalar(kurulu, tmp_path, capsys):
    """Raporda geçmeyen bir sayı yazıda duruyorsa denetim düşer (çıkış 1) ve sayıyı adıyla söyler."""
    ortam, _ = kurulu
    metin_al(ortam)
    yazi = _yazi_yaz(tmp_path / "yazi", "Uydurma değer 123.456,78 oldu.")
    kod = sayi_denetimi.main(["--yazi", str(yazi), "--rapor", str(Path(ortam.cikti) / rapor.RAPOR_ADI)])
    cikti = capsys.readouterr().out
    assert kod == 1 and "123.456,78" in cikti


def test_sayi_denetimi_taslagi_reddeder(tmp_path, capsys):
    """**Bulgu 1.** Elle ya da kazayla taslak bir rapor denetimin yoluna konursa denetim onu
    **kabul etmemeli**: taslakta atlanan bölümlerin sayıları hiç yok, sağ kalanlar ise geçerli
    görünür."""
    rapor_yolu = tmp_path / "rapor.txt"
    rapor_yolu.write_text("bir deger 123.456,78\n\nTASLAK: 2 eksik girdi\n", encoding="utf-8")
    yazi = _yazi_yaz(tmp_path / "yazi", "Ölçülen değer 123.456,78 oldu.")
    kod = sayi_denetimi.main(["--yazi", str(yazi), "--rapor", str(rapor_yolu)])
    assert kod != 0
    assert "TASLAK" in capsys.readouterr().err


def test_sayi_denetimi_yazi_yoksa_gecer(tmp_path, monkeypatch, capsys):
    """Yayın dizini henüz yokken (yazılar 11.–12. görevde) denetim 0 döner ve niye döndüğünü söyler.

    **Bulgu 7:** dizin monkeypatch'lenir. Yoksa test Görev 11 yazıları gelince gerçek yazıları
    var olmayan bir `tmp_path` raporuna karşı denetlemeye başlar ve amacıyla ilgisiz bir nedenle
    düşer."""
    yama = tmp_path / "olmayan-yazi-dizini"
    monkeypatch.setattr(sayi_denetimi, "YAZI_DIZINI", yama)
    kod = sayi_denetimi.main(["--rapor", str(tmp_path / "rapor.txt")])
    assert kod == 0
    err = capsys.readouterr().err
    assert "yazı yok" in err
    assert str(yama) in err, "sarmalayıcı yamalanan dizini kullanmıyor (test depo durumuna bağlı)"


def test_sayi_denetimi_esitli_argv(tmp_path, monkeypatch, capsys):
    """**Bulgu 3 (tur 2).** `--rapor=DOSYA` argparse'ın geçerli biçimi; eski kapı `"--rapor" in argv`
    diye baktığı için bu biçim kapıyı **atlıyordu**: taslak rapor denetlenirdi. Aynı kör nokta
    `--yazi=DIZIN`de de vardı. Yollar artık argparse ile çözülüyor."""
    monkeypatch.setattr(sayi_denetimi, "YAZI_DIZINI", tmp_path / "olmayan")
    taslak = tmp_path / "rapor-taslak.txt"
    taslak.write_text("deger 123.456,78\n\nTASLAK: 1 eksik girdi\n", encoding="utf-8")
    yazi = _yazi_yaz(tmp_path / "yazi", "Ölçülen değer 123.456,78 oldu.")
    # `=` biçimi: taslak reddedilmeli
    kod = sayi_denetimi.main([f"--yazi={yazi}", f"--rapor={taslak}"])
    assert kod == 2, capsys.readouterr()
    assert "TASLAK" in capsys.readouterr().err
    # `=` biçimi: kesin rapor geçmeli ve verilen yazı dizini kullanılmalı (varsayılana düşmemeli)
    temiz = tmp_path / "rapor.txt"
    temiz.write_text("deger 123.456,78\n", encoding="utf-8")
    kod = sayi_denetimi.main([f"--yazi={yazi}", f"--rapor={temiz}"])
    cikti = capsys.readouterr()
    assert kod == 0, cikti
    assert "yazı yok" not in cikti.err, "`--yazi=` biçimi görülmedi, varsayılana düşüldü"


def test_sayi_denetimi_vakanin_yollarini_baglar():
    """Sarmalayıcı bu vakanın yazı dizinini ve raporunu bağlar (ortak paketin eşleşmesi değişmez)."""
    assert sayi_denetimi.YAZI_DIZINI.name == "yasam-egrisi"
    assert sayi_denetimi.YAZI_DIZINI.parent.name == "range-plan"
    assert sayi_denetimi.RAPOR.name == rapor.RAPOR_ADI
    assert sayi_denetimi.ortak.ESIK == 10            # ortak eşleşme zayıflatılmadı


# ---------------------------------------------------------------------------
# Koşusuz analiz
# ---------------------------------------------------------------------------


def toy_kayit() -> pd.DataFrame:
    return pd.DataFrame({
        "hucre": [1, 1, 2, 2, 3], "magaza_id": ["m1", "m1", "m1", "m1", "m2"],
        "urun_id": ["u1", "u1", "u2", "u2", "u1"], "hafta": [0, 1, 0, 1, 0],
        "A": [10.0, 8.0, 4.0, 2.0, 6.0], "N": [7.0, 7.0, 5.0, 7.0, 3.0],
        "dalga": [1, 1, 2, 2, 1], "alt_kategori": ["Kazak", "Kazak", "Etek", "Etek", "Kazak"],
        "ust_kategori": ["Üst", "Üst", "Alt", "Alt", "Üst"]})


def test_analiz_kayit_olculeri():
    """Kayıt sayıları: satır, hücre, alt kategori kırılımı; kırılımın toplamı bütünü verir."""
    o = analiz.olc_kayit(toy_kayit())
    assert o["satir"] == 5 and o["hucre"] == 3 and o["alt_kategori"] == 2
    assert o["stoklu_gun"] == 29.0 and o["duzeltilmis_satis"] == 30.0
    assert sum(a["satir"] for a in o["alt"].values()) == o["satir"]
    assert sum(a["stoklu_gun"] for a in o["alt"].values()) == o["stoklu_gun"]
    assert o["alt"]["Kazak"]["satir"] == 3 and o["hafta_maks"] == 1


def test_analiz_maruziyet_olculeri():
    """Maruziyet sayıları: dilim satırları toplamı bütünü verir, ölçülemeyen ayrı sayılır."""
    m = toy_kayit().assign(maruziyet=[0.0, 0.1, 0.4, float("nan"), 0.2],
                           kardes_sayisi=[3, 3, 0, 5, 4], devamli_kardes=[1, 1, 0, 2, 1])
    o = analiz.olc_maruziyet(m)
    assert o["satir"] == 5 and o["olculemeyen"] == 1
    assert o["olculemeyen_payi"] == pytest.approx(0.2)
    assert sum(o["dilim_satirlari"].values()) == o["satir"]
    assert o["dilim_satirlari"]["-1"] == o["olculemeyen"]
    assert o["kardessiz_satir"] == 1 and o["devamli_ortalama"] <= o["kardes_ortalama"]
    assert o["p10"] <= o["p50"] <= o["p90"]
    assert list(o["dilim_kenarlari"]) == sorted(o["dilim_kenarlari"])


def test_analiz_kaydi_bicimi(tmp_path):
    """`yaz` çıktısı raporun beklediği anahtarları taşır ve `kod` bugünkü kodun özetidir."""
    kayit = {"surum": analiz.SURUM, "olcek": "tam", "kod": analiz.kod_ozeti(), "yol": 0,
             "kaynak": "yayimlanan", "sezonlar": {}}
    assert set(kayit) == set(sr.analiz_kaydi())
    assert len(analiz.kod_ozeti()) == 16 and analiz.kod_ozeti() == analiz.kod_ozeti()
    # özet dört dosyanın **hepsini** taşır: biri düşerse özet değişmeli (rapor eski analizi reddeder)
    assert len(analiz.KOD_DOSYALARI) == 4
    for d in analiz.KOD_DOSYALARI:
        eksik = tuple(x for x in analiz.KOD_DOSYALARI if x != d)
        assert analiz.kod_ozeti(eksik) != analiz.kod_ozeti(), d


@pytest.mark.veri
def test_analiz_yayimlanan_veriden(tmp_path):
    """Gerçek v4 bağlantısıyla keşif sayıları (ızgara koşarken koşulmaz: `-m veri` deseçili)."""
    o = md_oyun.Ortam(olcek="tam", onbellek=tmp_path / "k", cikti=tmp_path / "c", ogrenme=tmp_path / "o")
    kayit = analiz.yaz(ortam=o, sezonlar=("AW24",))
    assert kayit["sezonlar"]["AW24"]["kayit"]["satir"] > 0
    assert (Path(o.cikti) / "analiz.json").is_file()


# ---------------------------------------------------------------------------
# Fikstürün gerçeğe sadakati
# ---------------------------------------------------------------------------

GERCEK_KAYIT = Path(__file__).resolve().parents[1] / "cikti" / "oyun.json"


def _sekil(x, derinlik: int = 2):
    """Bir JSON değerinin **şekli**: sözlükte anahtar kümesi, listede ilk öğenin şekli, yoksa tip."""
    if derinlik == 0:
        return type(x).__name__
    if isinstance(x, dict):
        return {a: _sekil(v, derinlik - 1) for a, v in x.items()}
    if isinstance(x, list):
        return ["liste", _sekil(x[0], derinlik - 1) if x else "bos"]
    return type(x).__name__


def test_lumoda_kaydi_sezon_anahtarli():
    """**Tur 3'ün kök bulgusu.** Gerçek Lumoda koşusunun `olcutler`ı **sezon anahtarlıdır**
    (`{"AW24": {...}, "SS25": {...}}`), kol koşularınınki düzdür; yol 0'ınki iki kalibrasyon sezonunu
    da taşır, çünkü o koşu onları da kapsıyor. `option_tablosu` da sezon → dosya sözlüğü. Lumoda
    sözleşme (`korunum`) ve `yan_etki` **taşımaz**: taban koşusudur.

    Fikstür bunların hepsini düz kurduğu için 272 test, gerçeğin benzemediği bir kayıt üstünde
    geçmişti — ilk incelemenin `sahte_rapor.py` için uyardığı tam kusur."""
    o = sr.oyun_kaydi()
    for yol in sabitler.YOLLAR:
        r = o["kosular"][oyun.kosu_adi(int(yol), "lumoda")]
        beklenen = set(sabitler.TEST_SEZONLARI) | (sr.KALIBRASYON_SEZONLARI if int(yol) == 0 else set())
        assert set(r["olcutler"]) == beklenen, (yol, list(r["olcutler"]))
        for sezon, blok in r["olcutler"].items():
            assert "ciro_toplam" in blok and "katki" in blok, (yol, sezon)
        assert set(r["option_tablosu"]) == beklenen
        assert "korunum" not in r and r.get("korunum") is None
        assert "yan_etki" not in r
        assert r["lumoda_anahtar"] == r["anahtar"]
    # Kol koşuları düz kalmalı
    duz = o["kosular"][oyun.kosu_adi(0, sabitler.TUKETICI, "AW24", "E1")]
    assert "ciro_toplam" in duz["olcutler"] and isinstance(duz["option_tablosu"], str)
    # `toplamlar` her kolda DÜZ (iki sezonun option tabloları birleştirilip yeniden ölçülüyor)
    for kol in ("lumoda", sabitler.KONTROL, *sabitler.PARA_KOLLARI):
        assert "ciro_toplam" in o["toplamlar"]["0"][kol]["olcutler"], kol


def test_katki_mtl_lumodanin_sezonunu_okuyor(kurulu):
    """**Tur 4, canlı tuzak.** `katki_mtl`'nin Lumoda dalı `r["olcutler"]["katki"]` okuyordu; gerçek
    kayıtta o sözlük **sezon anahtarlı**, yani çağrılsa `KeyError` verirdi. Dal ölü değil: Lumoda'nın
    sezon katkısı tablosu onu kullanabilir ve doğru cevabı vermeli."""
    ortam, kayit = kurulu
    v = rapor.hazirla(ortam, analiz_kodu=analiz.kod_ozeti())
    for yol in sabitler.YOLLAR:
        bloklar = kayit["oyun"]["kosular"][oyun.kosu_adi(int(yol), "lumoda")]["olcutler"]
        for sezon in sabitler.TEST_SEZONLARI:
            assert rapor.katki_mtl(v, yol, sezon, "lumoda") == pytest.approx(
                rapor.mtl(bloklar[sezon]["katki"]))
    # Lumoda'nın taşımadığı bir sezon istenirse anlaşılır hata
    with pytest.raises(rapor.Eksik):
        rapor.katki_mtl(v, 1, "AW23", "lumoda")


def test_lumoda_sezon_katkilari_toplami_toplamlarla_ayni():
    """Ölçülen kayıtta Lumoda'nın **test sezonlarının** katkı toplamı `toplamlar`ın katkısına birebir
    eşit (ölçüldü: beş yolda fark 0,0). Kalibrasyon sezonları toplama **girmez**."""
    o = sr.oyun_kaydi()
    for yol in sabitler.YOLLAR:
        r = o["kosular"][oyun.kosu_adi(int(yol), "lumoda")]["olcutler"]
        sezonluk = sum(r[s]["katki"] for s in sabitler.TEST_SEZONLARI)
        assert sezonluk == pytest.approx(o["toplamlar"][str(int(yol))]["lumoda"]["olcutler"]["katki"])


@pytest.mark.skipif(not GERCEK_KAYIT.is_file(),
                    reason="cikti/oyun.json yok (`cikti/` .gitignore'da): fikstürün ÖLÇÜLEN kaydın "
                           "şekliyle aynı olduğu DENETLENMEDİ; yerine şekli kodda sabitleyen "
                           "test_lumoda_kaydi_sezon_anahtarli koşuyor")
def test_sahte_kayit_gercegin_sekliyle_ayni():
    """Fikstür **ölçülen** kaydın şekliyle aynı olmalı: anahtar kümeleri ve tipleri. Bu test gerçek
    `cikti/oyun.json`'u yalnız **şekil** için okur (hiçbir sayıya bakmaz), çünkü fikstürün gerçeğe
    benzemediği yerde 124 korunumun hiçbiri bir şey söylemez."""
    gercek = json.loads(GERCEK_KAYIT.read_text(encoding="utf-8"))
    sahte = sr.oyun_kaydi()
    assert set(sahte) <= set(gercek) | {"ozet_hatasi"}, set(sahte) - set(gercek)
    for ad in ("olcek", "kosular", "yollar", "toplamlar", "dogruluk", "bedel", "egri_cakismasi"):
        assert ad in sahte, ad
    ornekler = [oyun.kosu_adi(0, "lumoda"), oyun.kosu_adi(1, "lumoda"),
                oyun.kosu_adi(0, sabitler.TUKETICI, "AW24", "E1"),
                oyun.kosu_adi(0, sabitler.KONTROL, "AW24")]
    for kosu in ornekler:
        g, s_ = gercek["kosular"][kosu], sahte["kosular"][kosu]
        eksik = {a for a in g if a not in s_} - {"ceyrek", "isabet", "talep_tohumu", "motor_sn",
                                                 "kosu_sn", "tepe_bellek_gb", "olcum_sn",
                                                 "surec_tepe_gb"}
        assert not eksik, (kosu, sorted(eksik))
        assert set(s_["olcutler"]) == set(g["olcutler"]), (kosu, "olcutler şekli")
        assert type(s_["option_tablosu"]) is type(g["option_tablosu"]), (kosu, "option_tablosu")
        for a in ("korunum", "yan_etki", "egri"):
            assert (a in s_ and s_[a] is not None) == (a in g and g[a] is not None), (kosu, a)
    assert set(sahte["toplamlar"]["0"]) == set(gercek["toplamlar"]["0"])
    assert set(sahte["toplamlar"]["0"]["lumoda"]["olcutler"]) == set(
        gercek["toplamlar"]["0"]["lumoda"]["olcutler"])
    assert set(sahte["bedel"]) == set(gercek["bedel"])
    assert set(sahte["bedel"]["toplam"]) == set(gercek["bedel"]["toplam"])
    assert set(sahte["dogruluk"]) == set(gercek["dogruluk"])
    assert set(sahte["dogruluk"]["satirlar"][0]) == set(gercek["dogruluk"]["satirlar"][0])
    assert set(sahte["dogruluk"]["ayrinti"]["0_AW24"]) == set(gercek["dogruluk"]["ayrinti"]["0_AW24"])


GERCEK_RAPOR = Path(__file__).resolve().parents[1] / "cikti" / "rapor.txt"
GERCEK_ANALIZ = Path(__file__).resolve().parents[1] / "cikti" / "analiz.json"
GERCEK_KALIBRASYON = Path(__file__).resolve().parents[1] / "cikti" / "kalibrasyon.json"
GERCEK_SAHNE = Path(__file__).resolve().parents[1] / "cikti" / rapor.hikaye.SAHNE_ADI
# Yayımlanacak manşet sayıları (ölçülen kayıttan; yazılar bunları alıntılayacak). Izgara yeniden
# koşulup bu sayılar değişirse test **yüksek sesle** düşsün: yazıdaki sayı sessizce eskimesin.
# Ölçüm **pinlenmez**: ızgara meşru olarak yeniden koşulduğunda testin kırmızıya dönmesi, en kolay
# yeşile dönüş yolu üç dizgeyi düzeltmek olduğu için tam da engellemek istediği dikkatsizliği
# davet eder. Manşeti koruyan şeyler: `sayi_denetimi` yazıdaki her sayıyı `cikti/rapor.txt`'te arar
# (yoksa sayıyı adıyla söyleyip düşer) ve raporun MANŞET cümlesi işaretten türer (M53).


@pytest.mark.skipif(not (GERCEK_KAYIT.is_file() and GERCEK_ANALIZ.is_file()
                         and GERCEK_KALIBRASYON.is_file() and GERCEK_SAHNE.is_file()),
                    reason="cikti/oyun.json, analiz.json ya da sahne.json yok (`cikti/` "
                           "gitignore'da): GERÇEK kayıtla raporun basılabildiği ve manşet "
                           "medyanlarının basıldığı DENETLENMEDİ; korunum tabanları yalnız sahte "
                           "kayıtla sınanıyor")
def test_gercek_rapor_korunumlari_gecer(tmp_path):
    """**Izgara bitti: ölçülen kayıtla rapor gerçekten basılabiliyor.** Girdiler `tmp_path`e
    kopyalanır (test gerçek `cikti/rapor.txt`'i ezmesin) ve rapor orada üretilir: bütün korunumlar
    tutmalı, taban dolmalı ve yayımlanacak manşet sayıları kayıttakilerle aynı çıkmalı."""
    cikti = tmp_path / "cikti"
    cikti.mkdir()
    for ad in ("oyun.json", "analiz.json", "kalibrasyon.json", rapor.hikaye.SAHNE_ADI):
        shutil.copy2(GERCEK_KAYIT.parent / ad, cikti / ad)
    ortam = md_oyun.Ortam(olcek="tam", onbellek=tmp_path / "k", cikti=cikti,
                          ogrenme=tmp_path / "o")
    metin = rapor.yaz(ortam)
    assert (cikti / rapor.RAPOR_ADI).is_file()
    m = KORUNUM_SATIRI.search(metin)
    assert m, "korunum sayımı basılmamış"
    _tuttu, tur, ornek = (_tam(x) for x in m.groups())
    assert tur >= rapor.KORUNUM_TUR_TABANI and ornek >= rapor.KORUNUM_TABANI, (tur, ornek)
    # Tür sayısı **kodun** bir özelliği: ölçüm değil, bu yüzden tam sayı olarak çivilenir
    assert tur == rapor.KORUNUM_TUR_SAYISI, (tur, rapor.KORUNUM_TUR_SAYISI)
    # Manşetin üç medyanı kayıttan hesaplandığı gibi basılıyor (sayı pinlenmez, **türetme** sınanır)
    kayit = json.loads(GERCEK_KAYIT.read_text(encoding="utf-8"))
    for sezon in ("AW24", "SS25", "toplam"):
        ham = rapor.yuv(rapor.mtl(kayit["bedel"][sezon]["e3_eksi_e1"]["medyan"]), 2)
        assert rapor.isaretli(ham, 2) in metin, (sezon, ham)
    # Ölçülen manşet NEGATİF: okuma cümlesi bunu söylemeli (bulgunun kendisi)
    manset = [x for x in metin.splitlines() if x.startswith("MANŞET")][0]
    assert "kaybettiriyor" in manset, manset
    # Ayrıştırma satırları GERÇEK kayıtta da basılan hücrelerden kurulmalı: sahte kayıtta `yaşam
    # dışı çarpan` ham değerle aynı basılıyor ve oradaki denetim o mutasyonu ayırt etmiyor
    ayristirma_carpimlarini_dogrula(metin)


@pytest.mark.skipif(not GERCEK_RAPOR.is_file(),
                    reason="cikti/rapor.txt yok (`cikti/` .gitignore'da): tür tabanının ÖLÇÜLEN "
                           "rapordan geldiği DENETLENMEDİ; tür sayısı yine de her koşumda "
                           "KORUNUM_TUR_SAYISI ile tam eşitlikte sınanıyor")
def test_korunum_tabani_gercek_sayimdan():
    """Taban **ölçülen** sayıdan gelmeli, tahminden değil: gerçek raporun bastığı tür sayısına en çok
    iki tür payla yakın olmalı. Pay neden küçük: doğru bir kayıtta meşru olarak yok olabilecek tek
    tür `PARA/yan etki·manşetten ayrı` (bütün hücrelerinde iki medyan da tam sıfırsa düşer)."""
    m = KORUNUM_SATIRI.search(GERCEK_RAPOR.read_text(encoding="utf-8"))
    assert m, "gerçek raporda korunum sayımı yok"
    _tuttu, tur, ornek = (_tam(x) for x in m.groups())
    assert tur == rapor.KORUNUM_TUR_SAYISI, (tur, rapor.KORUNUM_TUR_SAYISI)
    assert rapor.KORUNUM_TUR_TABANI == rapor.KORUNUM_TUR_SAYISI - 1
    assert rapor.KORUNUM_TABANI <= ornek, (rapor.KORUNUM_TABANI, ornek)
    assert (ornek - rapor.KORUNUM_TABANI) / ornek <= 0.10, "örnek tabanı ölçülenin çok altında"


def test_yan_etki_farklari_basilan_degerlerden(kurulu):
    """**Tur 5, kendi taramam.** YAN ETKİ bloğu yalnız **farkları** basıyordu; işlenenleri (kolların
    kendi test dışı ciro farkları) raporun hiçbir yerinde yoktu, yani "−0,12" okuyucunun hiçbir iki
    satırdan yeniden kuramadığı bir sayıydı. Katkı tarafında o tablo var (kol × yol); yan etki
    tarafında da olmalı."""
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    ham = _blok(metin, "PARA", "YAN ETKİ · kolların test dışı ciro farkı")
    farklar = _blok(metin, "PARA", "YAN ETKİ · E1'e göre fark")
    e1 = _satir_sayilari(ham, "E1")
    for kol in ("E2a", "E2b", "E3"):
        kolun = _satir_sayilari(ham, kol)
        fark_satiri = _satir_sayilari(farklar, kol)
        elle = [rapor.fark(a, b, 2) for a, b in zip(e1[:len(sabitler.YOLLAR)],
                                                    kolun[:len(sabitler.YOLLAR)])]
        assert fark_satiri[:len(elle)] == pytest.approx(elle, abs=1e-9), (kol, elle, fark_satiri)


def test_sezon_toplami_bandini_basiyor(kurulu):
    """**Tur 5, kendi taramam.** "iki sezonun toplamı basılan sezon katkılarından" tablosu `toplam`
    ile `basılanların toplamı` sütunlarını yan yana basıyor ve ölçülen kayıtta beş satırda 0,01
    ayrışıyorlar — bandı basılmadan okuyucu raporu kendi içinde çelişkili okur."""
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    blok = _blok(metin, "PARA", "iki sezonun toplamı basılan sezon katkılarından")
    assert rapor.s(rapor.bant(len(sabitler.TEST_SEZONLARI)), 3) in blok, blok[:700]


def test_kollar_arasi_esitlik_iddiasi_kaynagini_soyluyor(kurulu):
    """**Tur 5, kendi taramam.** "gerçeğin evre ÷ pencere oranı kollardan bağımsız" başlığı bütün
    kollar hakkında bir iddia, ama tablo yalnız paylaşılan değeri basıyor: kolların kendi gerçek
    oranları raporda yok. İddianın **korunumla** sınandığı söylenmeli, yoksa okuyucu onu raporun
    hiçbir satırından doğrulayamaz."""
    ortam, _ = kurulu
    metin = rapor.yaz(ortam)
    blok = _blok(metin, "DOĞRULUK", "gerçeğin evre ÷ pencere oranı kollardan bağımsız")
    assert "korunum" in blok.lower(), blok[:600]

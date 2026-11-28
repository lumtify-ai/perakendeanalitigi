"""Gorev 8 mutasyon kosucusu: her mutasyonu uygular, hedef testi kosar, geri alir.

    python C:/tmp/mutasyon_g8.py [M1 M4 ...]
"""
import subprocess
import sys
import pathlib

# Vaka kökü: bu dosya `<vaka>/araclar/` içinde durur (eskiden C:/tmp'de sabit yoldaydı).
KOK = pathlib.Path(__file__).resolve().parents[1]
PY = KOK / ".venv/Scripts/python.exe"

# (ad, dosya, eski, yeni, test)
MUT = [
    ("M1 s(): Turkce ayrac donusumu kaldirildi", "rapor.py",
     '    metin = metin.replace(",", "_").replace(".", ",").replace("_", ".")',
     '    metin = metin',
     "test_turkce_bicim"),
    ("M2 s(): ASCII eksi birakildi", "rapor.py",
     '    return metin.replace("-", "\u2212")',
     '    return metin',
     "test_turkce_bicim"),
    ("M3 yuv(): yarim yukari yerine asagi", "rapor.py",
     '    return float(Decimal(repr(float(x))).quantize(q, rounding=ROUND_HALF_UP))',
     '    return float(Decimal(repr(float(x))).quantize(q, rounding="ROUND_DOWN"))',
     "test_turkce_bicim"),
    ("M4 fark(): ham cikarma, sonra yuvarlama", "rapor.py",
     '    return yuv(yuv(b, ondalik) - yuv(a, ondalik), ondalik)',
     '    return yuv(float(b) - float(a), ondalik)',
     "test_fark_basilan_degerlerden_hesaplaniyor"),
    ("M5 oran_bandi(): bant genis (1,0)", "rapor.py",
     '    return adim + adim * (1.0 + abs(yuv(pay, ondalik) / q)) / abs(q)',
     '    return 1.0',
     "test_fark_basilan_degerlerden_hesaplaniyor"),
    ("M6 _en_iyi(): min yerine max", "rapor.py",
     '    kol, deg = min(\u00e7iftler, key=anahtar)',
     '    kol, deg = max(\u00e7iftler, key=anahtar)',
     "test_en_iyi_kol_tablodan_okunuyor"),
    ("M7 _en_iyi(): yanlilikta 1'e uzaklik yerine deger", "rapor.py",
     '    anahtar = (lambda c: (abs(c[1] - 1.0), c[0])) if birden_uzaklik else (lambda c: (c[1], c[0]))',
     '    anahtar = (lambda c: (c[1], c[0]))',
     "test_en_iyi_kol_tablodan_okunuyor"),
    ("M8 korunum(): dusen denetimler yutuluyor", "rapor.py",
     '''    hatalar = [f"{tur} \u00b7 {metin}" for tur, metin, ok in ek if not ok]''',
     '''    hatalar = []''',
     "test_bozulan_toplam_yakalanir"),
    ("M9 yaz(): rapor govdeden ONCE diske", "rapor.py",
     '''    metin = io.StringIO()
    with contextlib.redirect_stdout(metin):
        govde(v)
    icerik = metin.getvalue()
    hedef = Path(ortam.cikti) / RAPOR_ADI
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(icerik, encoding="utf-8")''',
     '''    hedef = Path(ortam.cikti) / RAPOR_ADI
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text("yarim rapor", encoding="utf-8")
    metin = io.StringIO()
    with contextlib.redirect_stdout(metin):
        govde(v)
    icerik = metin.getvalue()
    hedef.write_text(icerik, encoding="utf-8")''',
     "test_bozulan_toplam_yakalanir"),
    ("M10 katki_mtl(): katki yerine ciro_toplam", "rapor.py",
     '''    return mtl(r["olcutler"]["katki"])''',
     '''    return mtl(r["olcutler"]["ciro_toplam"])''',
     "test_korunumlar_gecer"),
    ("M11 YAN ETKI blogu basilmiyor", "rapor.py",
     '''    alt("YAN ETK\u0130 (test d\u0131\u015f\u0131 option'lar\u0131n ciro fark\u0131, M TL) \u2014 ayr\u0131 sat\u0131r, man\u015fete girmez")''',
     '''    alt("ek \u00f6l\u00e7\u00fcm (M TL)")''',
     "test_yan_etki_ayri_satir"),
    ("M12 MANSET yan etkiyi okuyor", "rapor.py",
     '''    med_manset = medyan([fark(katki_mtl(v, p, TOPLAM, "E1"), katki_mtl(v, p, TOPLAM, "E3"), 2)
                         for p in v.yollar], 2)''',
     '''    med_manset = medyan([fark(yan_mtl(v, p, TOPLAM, "E1"), yan_mtl(v, p, TOPLAM, "E3"), 2)
                         for p in v.yollar], 2)''',
     "test_yan_etki_ayri_satir"),
    ("M13 hazirla(): analiz kod ozeti denetlenmiyor", "rapor.py",
     '''        if a.get("kod") != beklenen_kod:''',
     '''        if False:''',
     "test_eski_analiz_reddedilir"),
    ("M14 hazirla(): eksik kosu denetlenmiyor", "rapor.py",
     '''    yok = [ad for ad in izgara_adlari() if ad not in kosular or "olcutler" not in kosular[ad]]''',
     '''    yok = []''',
     "test_eksik_kosu_reddedilir"),
    ("M15 ayristirma: geri cekilen okuma geri konuyor", "rapor.py",
     '"yok (Görev 6 bulgusu). Bileşim kola bağlı değildir; kola bağlı olan tek sayı yanlılıktır.")',
     '"yok. Ölçüm hatanın tamamı yaşam bileşenindedir diyor.")',
     "test_ayristirma_hata_yerini_iddia_etmez"),
    ("M16 kalibrasyon: alfa 'bulundu' deniyor", "rapor.py",
     '''              "Kalibrasyon bir de\u011fer **se\u00e7ti**; o de\u011ferin do\u011fru oldu\u011funu g\u00f6stermedi.")''',
     '''              "Kalibrasyon \u03b1'y\u0131 buldu.")''',
     "test_kalibrasyon_buldu_demez"),
    ("M17 DOGRULUK: simetrik WAPE sutunu dusuruldu", "rapor.py",
     '''OLCUT_BASLIKLARI = ["WAPE", "simetrik WAPE", "evre 1 yanl\u0131l\u0131\u011f\u0131", "evre 2 yanl\u0131l\u0131\u011f\u0131",''',
     '''OLCUT_BASLIKLARI = ["WAPE", "sim. \u00f6l\u00e7\u00fct", "evre 1 yanl\u0131l\u0131\u011f\u0131", "evre 2 yanl\u0131l\u0131\u011f\u0131",''',
     "test_tek_olcutle_siralama_yok"),
    ("M18 BOLUMLER sirasi degisti", "rapor.py",
     '''BOLUMLER = [("KE\u015e\u0130F", kesif_bolumu), ("DO\u011eRULUK", dogruluk_bolumu), ("AYRI\u015eTIRMA", ayristirma_bolumu),''',
     '''BOLUMLER = [("DO\u011eRULUK", dogruluk_bolumu), ("KE\u015e\u0130F", kesif_bolumu), ("AYRI\u015eTIRMA", ayristirma_bolumu),''',
     "test_bolum_adlari_ve_sirasi"),
    ("M19 medyan(): medyan yerine ortalama", "rapor.py",
     '''    return yuv(statistics.median([yuv(x, ondalik) for x in degerler]), ondalik)''',
     '''    return yuv(statistics.mean([yuv(x, ondalik) for x in degerler]), ondalik)''',
     "test_korunumlar_gecer"),
    ("M20 bant(): yuvarlama bandi sifir", "rapor.py",
     '''    return 0.5 * 10.0 ** -ondalik * (parca + 1)''',
     '''    return 0.0''',
     "test_korunumlar_gecer"),
    ("M21 sayi_denetimi: baska vakanin yazi dizini", "sayi_denetimi.py",
     '''YAZI_DIZINI = KOK.parents[1] / "site" / "src" / "content" / "yazi" / "range-plan" / "yasam-egrisi"''',
     '''YAZI_DIZINI = KOK.parents[1] / "site" / "src" / "content" / "yazi" / "indirim" / "indirim-takvimi"''',
     "test_sayi_denetimi_vakanin_yollarini_baglar"),
    ("M22 sayi_denetimi: cikis kodu yutuluyor", "sayi_denetimi.py",
     '''    return ortak.main(["--yazi", str(YAZI_DIZINI), "--rapor", str(RAPOR),
                       "--komut", RAPOR_KOMUTU, *argv])''',
     '''    ortak.main(["--yazi", str(YAZI_DIZINI), "--rapor", str(RAPOR),
                "--komut", RAPOR_KOMUTU, *argv])
    return 0''',
     "test_sayi_denetimi_olmayani_yakalar"),
    ("M23 analiz: hucre sayisi nunique yerine satir", "analiz.py",
     '''    return {"satir": int(len(kayit)), "hucre": int(kayit["hucre"].nunique()),''',
     '''    return {"satir": int(len(kayit)), "hucre": int(len(kayit)),''',
     "test_analiz_kayit_olculeri"),
    ("M24 analiz: olculemeyen (NaN) sifir sayiliyor", "analiz.py",
     '''    olculemeyen = int(len(v) - len(bilinen))''',
     '''    olculemeyen = 0''',
     "test_analiz_maruziyet_olculeri"),
    ("M25 analiz: kod ozeti yalniz bu dosya", "analiz.py",
     '''KOD_DOSYALARI = (Path(__file__), Path(kayit_modulu.__file__), Path(maruziyet_modulu.__file__),
                 Path(sabitler.__file__))''',
     '''KOD_DOSYALARI = (Path(__file__),)''',
     "test_analiz_kaydi_bicimi"),
    ("M26 analiz: alt kategori kirilimi tek grup", "analiz.py",
     '''    for ad, x in kayit.groupby(kayit["alt_kategori"].astype(str), sort=True):''',
     '''    for ad, x in [("hepsi", kayit)]:''',
     "test_analiz_kayit_olculeri"),
    ("M27 bedel_kaydi: kosu kaydinda katki yerine ciro_toplam", "yasam_egrisi/oyun.py",
     '                katki[kol][int(yol)] = float(r["olcutler"]["katki"])',
     '                katki[kol][int(yol)] = float(r["olcutler"]["ciro_toplam"])',
     "test_bedel_kaydi_katkiyi_okur_ciroyu_degil"),
    ("M28 bedel_kaydi: toplam tablosunda katki yerine ciro_toplam", "yasam_egrisi/oyun.py",
     '    k = _katki_tablosu(toplamlar, kollar, yollar, "olcutler", "katki")',
     '    k = _katki_tablosu(toplamlar, kollar, yollar, "olcutler", "ciro_toplam")',
     "test_bedel_kaydi_katkiyi_okur_ciroyu_degil"),
    ("M29 bedel_kaydi: yan etki mansete katiliyor", "yasam_egrisi/oyun.py",
     '                yan[kol][int(yol)] = float(r["yan_etki"]["ciro_farki_test_disi"])',
     '''                katki[kol][int(yol)] += float(r["yan_etki"]["ciro_farki_test_disi"])
                yan[kol][int(yol)] = float(r["yan_etki"]["ciro_farki_test_disi"])''',
     "test_bedel_kaydi_katkiyi_okur_ciroyu_degil"),
]

secim = sys.argv[1:]
for ad, dosya, eski, yeni, test in MUT:
    no = ad.split()[0]
    if secim and no not in secim:
        continue
    p = KOK / dosya
    kaynak = p.read_bytes().decode("utf-8")
    if eski not in kaynak:
        print(f"{no}: ATLANDI (hedef metin bulunamadi: {dosya})")
        continue
    p.write_bytes(kaynak.replace(eski, yeni, 1).encode("utf-8"))
    try:
        r = subprocess.run([str(PY), "-m", "pytest", "tests/test_rapor.py", "tests/test_oyun.py",
                            "-q", "-p", "no:randomly", "-k", test, "-x", "--no-header", "-m",
                            "not veri"],
                           cwd=KOK, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env={"PYTHONIOENCODING": "utf-8", "PATH": "C:/Windows/System32",
                                                  "SystemRoot": "C:/Windows"})
        cikti = (r.stdout or "") + (r.stderr or "")
        son = [x for x in cikti.splitlines() if x.strip()][-1] if cikti.strip() else "(cikti yok)"
        durum = "DUSTU" if r.returncode else "GECTI !!"
        kanit = ""
        for satir in cikti.splitlines():
            if satir.startswith("E  ") and "assert" in satir.lower():
                kanit = satir.strip()[:200]
                break
        print(f"{no}: {durum} | {test} | {son} | {kanit}")
    finally:
        p.write_bytes(kaynak.encode("utf-8"))

"""Fix round 5 mutasyon kosucusu (M65...)."""
import subprocess
import sys
import pathlib

# Vaka kökü: bu dosya `<vaka>/araclar/` içinde durur (eskiden C:/tmp'de sabit yoldaydı).
KOK = pathlib.Path(__file__).resolve().parents[1]
PY = KOK / ".venv/Scripts/python.exe"

TRIPWIRE_ESKI = ('    "tripwire": "bir aralık sınırı: çoğu tek yanlı (x > 0, a ≤ b), bazıları iki yanlı "\n'
                 '                "(ör. 0 ≤ x ≤ 1, min < seçilen < max). Bozuk kayıtta düşer, doğru veride hiç "\n'
                 '                "düşmez: kimlik değil, alarm telidir.",')
TRIPWIRE_SAYILI = ('    "tripwire": "bir aralık sınırı; çoğu tek yanlı (x > 0, a ≤ b), biri iki yanlı "\n'
                   '                "(min < seçilen < max). Bozuk kayıtta düşer, doğru veride hiç "\n'
                   '                "düşmez: kimlik değil, alarm telidir.",')
TRIPWIRE_TEKYANLI = ('    "tripwire": "tek yanlı bir aralık sınırıdır (x > 0, a ≤ b): bozuk kayıtta '
                     'düşer.",')
PEK_ESKI = ('    "pekistirme": "başka iki denetimin **ima ettiği** bir eşitlik, ama onlardan daha sıkı: basılan "\n'
            '                  "değerlerin bıraktığı yuvarlama penceresinin içini de kapatır. Bağımsız bir "\n'
            '                  "kimlik değil; yalıtan bir bozması olmayabilir.",')
PEK_PENCERELI = ('    "pekistirme": "başka iki denetimin **ima ettiği** bir eşitlik, ama onlardan daha sıkı: '
                 'yuvarlama bandının içini de kapatır (ölçülen pencere ≈ 2·10⁻³).",')
KATKI_NOT = ('''    print(f"  İki sütun **ham** değerde birebir eşit (arz kollar arası bayt denki); basılan hâlleri "
          f"{s(fark_bandi(2), 3)} M TL kadar ayrışabilir, çünkü her fark iki işlenenini basıldığı "
          "haneye yuvarlayıp çıkarıyor. Eşitliğin kendisi ham değerler üstünde korunumla sınanıyor.")''')
LOG_NOT = ('''    print("  Basılan toplam, üç ondalığa yuvarlanmış altı payın toplamı olduğu için 1'den en çok "
          "0,002 ayrışabilir (ör. 1,001); eşitliğin kendisi ham paylar üstünde korunumla sınanıyor.")''')
MEDYAN_ESKI = ('''                degerler = [SAT(v, p, sezon, kol)[alan] for p in v.yollar]
                sat.append([sezon, kol] + [oran3(x) for x in degerler]
                           + [oran3(medyan(degerler, 3))])''')
MEDYAN_YENI = ('''                degerler = [SAT(v, p, sezon, kol)[alan] for p in v.yollar]
                sat.append([sezon, kol] + [oran3(degerler[0])]
                           + [oran3(medyan(degerler, 3))])''')

MUT = [
    ("M65 tripwire tanimi yine SAYILI uyelik iddia ediyor ('biri iki yanli')",
     [("rapor.py", TRIPWIRE_ESKI, TRIPWIRE_SAYILI)],
     "test_korunum_efsanesi_butun_siniflari_tanimliyor", "DUSMELI"),
    ("M66 tripwire tanimi tur 3'un 'hepsi tek yanli' hâli",
     [("rapor.py", TRIPWIRE_ESKI, TRIPWIRE_TEKYANLI)],
     "test_korunum_efsanesi_butun_siniflari_tanimliyor", "DUSMELI"),
    ("M67 pekistirme tanimi tek uyenin penceresini basiyor",
     [("rapor.py", PEK_ESKI, PEK_PENCERELI)],
     "test_korunum_efsanesi_butun_siniflari_tanimliyor", "DUSMELI"),
    ("M68 katki=ciro blogu bandini basmiyor",
     [("rapor.py", KATKI_NOT, "    pass")],
     "test_esitlik_iddialari_bandini_basiyor", "DUSMELI"),
    ("M69 log paylari bandini basmiyor",
     [("rapor.py", LOG_NOT, "    pass")],
     "test_esitlik_iddialari_bandini_basiyor", "DUSMELI"),
    ("M70 yol medyani yine yalniz yol 0 ve medyani basiyor",
     [("rapor.py", MEDYAN_ESKI, MEDYAN_YENI)],
     "test_yol_medyani_bes_yolu_basiyor", "DUSMELI"),
    ("M71 Turkce cogul yok (liste icin tekil)",
     [("rapor.py", '        hucre_sozu = "hücresinde" if len(ayri) == 1 else "hücrelerinde"',
       '        hucre_sozu = "hücresinde"')],
     "test_siralama_esitlikten_ayrisiyorsa_kendi_cumlesi", "DUSMELI"),
    ('M73 yan etki islenen tablosu basilmiyor',
     [('rapor.py', '    tablo(bas, sat)\n\n    alt("YAN ETKİ · E1\'e göre fark (M TL) — manşete girmez")\n', '    pass\n\n    alt("YAN ETKİ · E1\'e göre fark (M TL) — manşete girmez")\n')],
     'test_yan_etki_farklari_basilan_degerlerden', 'DUSMELI'),
    ('M74 iki sezonun toplami bandini basmiyor',
     [('rapor.py', '    print(f"  Son iki sütun {s(bant(len(v.sezonlar)), 3)} M TL kadar ayrışabilir: soldaki kayıttaki "\n          "ham toplamın basılmışı, sağdaki basılan iki sezon katkısının toplamı. Eşitlik bu pencere "\n          "içinde korunumla sınanıyor.")\n', '    pass\n\n')],
     'test_sezon_toplami_bandini_basiyor', 'DUSMELI'),
    ('M75 kollar arasi esitlik iddiasinin kaynagi soylenmiyor',
     [('rapor.py', '    print("  Tablo paylaşılan değeri basıyor; kolların kendi gerçek oranları **basılmıyor**, çünkü "\n          f"hepsi aynı. \\"Bütün kollarda aynı\\" iddiası bu yüzden bir korunumla sınanıyor "\n          f"(`DOĞRULUK/gerçek·kollar arası aynı`, {s(len(v.yollar) * len(v.sezonlar) * (len(D(v)[\'kollar\']) - 1))} "\n          "örnek) — okuyucu bunu raporun satırlarından değil o korunumdan alır.")\n', '    pass\n')],
     'test_kollar_arasi_esitlik_iddiasi_kaynagini_soyluyor', 'DUSMELI'),
]

secim = sys.argv[1:]
for ad, duzenlemeler, test, beklenen in MUT:
    no = ad.split()[0]
    if secim and no not in secim:
        continue
    yedek, atla = {}, False
    for dosya, eski, _y in duzenlemeler:
        p = KOK / dosya
        yedek.setdefault(dosya, p.read_bytes().decode("utf-8"))
        if eski not in yedek[dosya]:
            print(f"{no}: ATLANDI (hedef metin bulunamadi: {dosya})")
            atla = True
    if atla:
        continue
    try:
        icerik = dict(yedek)
        for dosya, eski, yeni in duzenlemeler:
            icerik[dosya] = icerik[dosya].replace(eski, yeni, 1)
        for dosya, metin in icerik.items():
            (KOK / dosya).write_bytes(metin.encode("utf-8"))
        r = subprocess.run([str(PY), "-m", "pytest", "tests/test_rapor.py", "-q", "-p",
                            "no:randomly", "-k", test, "--no-header", "-m", "not veri"],
                           cwd=KOK, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env={"PYTHONIOENCODING": "utf-8",
                                                  "PATH": "C:/Windows/System32",
                                                  "SystemRoot": "C:/Windows"})
        cikti = (r.stdout or "") + (r.stderr or "")
        son = [x for x in cikti.splitlines() if x.strip()][-1] if cikti.strip() else "(cikti yok)"
        dustu = bool(r.returncode)
        uyum = "OK" if (dustu == (beklenen == "DUSMELI")) else "!! BEKLENMEDIK"
        kanit = ""
        for satir in cikti.splitlines():
            if satir.startswith("E  ") and ("assert" in satir.lower() or "Error" in satir):
                kanit = satir.strip()[:185]
                break
        print(f"{no}: {'DUSTU' if dustu else 'GECTI'} ({beklenen}) {uyum} | {son} | {kanit}")
    finally:
        for dosya, metin in yedek.items():
            (KOK / dosya).write_bytes(metin.encode("utf-8"))

"""Fix round 3 mutasyon kosucusu (M48...)."""
import subprocess
import sys
import pathlib

# Vaka kökü: bu dosya `<vaka>/araclar/` içinde durur (eskiden C:/tmp'de sabit yoldaydı).
KOK = pathlib.Path(__file__).resolve().parents[1]
PY = KOK / ".venv/Scripts/python.exe"

LUM_KOD_ESKI = '''        if r["kol"] == LUMODA:'''
LUM_KOD_YENI = '''        if False:'''
FIKSTUR_LUM_ESKI = '''        kosular[ad] = _kosu(ad, yol, "lumoda", None, lum_olcut, lumoda_anahtar=lum_anahtar,
                            sezonlar=lum_sezonlari)'''
FIKSTUR_LUM_YENI = '''        kosular[ad] = _kosu(ad, yol, "lumoda", None,
                            lum_olcut[lum_sezonlari[0]], lumoda_anahtar=lum_anahtar,
                            sezonlar=lum_sezonlari)'''

MUT = [
    ("M48 rapor Lumoda'yi duz kayit gibi okuyor (kod)", [("rapor.py", LUM_KOD_ESKI, LUM_KOD_YENI)],
     "test_korunumlar_gecer", "DUSMELI"),
    ("M49 fikstur Lumoda'yi DUZ kuruyor (eski hâli; fikstur)",
     [("tests/sahte_rapor.py", FIKSTUR_LUM_ESKI, FIKSTUR_LUM_YENI)],
     "test_lumoda_kaydi_sezon_anahtarli or test_sahte_kayit_gercegin_sekliyle_ayni", "DUSMELI"),
    ("M50 fikstur duz + rapor eski hâli (cift: eski testler sessiz)",
     [("tests/sahte_rapor.py", FIKSTUR_LUM_ESKI, FIKSTUR_LUM_YENI),
      ("rapor.py", LUM_KOD_ESKI, LUM_KOD_YENI)],
     "test_korunumlar_gecer", "GECMELI"),
    ("M51 Lumoda sezon katkilari toplami denetlenmiyor (kod)",
     [("rapor.py", '''            kor(ek, "PARA/Lumoda\u00b7sezon katk\u0131lar\u0131 toplam\u0131",''',
       '''            kor(ek, "PARA/Lumoda\u00b7sezon katk\u0131lar\u0131 toplam\u0131",''')],
     "test_korunum_kumesi_isiriyor", "DUSMELI"),
    ("M52 fark bandi kayittaki yuvarlamayi saymiyor (eski literal 0,01)",
     [("rapor.py", '''                all(abs(yuv(mtl(kayit["yol_farklari"][str(int(p))]), 2) - x) <= bant(2)
                    for p, x in zip(v.yollar, farklar)))''',
       '''                all(abs(yuv(mtl(kayit["yol_farklari"][str(int(p))]), 2) - x) <= 0.01
                    for p, x in zip(v.yollar, farklar)))''')],
     "test_gercek_rapor_korunumlari_gecer", "DUSMELI"),
    ("M53 manset okumasi sabit 'bedel' metni",
     [("rapor.py", '''          f"{manset_okumasi(med_manset, manset_ayni, len(manset_farklari))}")''',
       '''          "e\u011friyi yanl\u0131\u015f okuman\u0131n bedeli bu.")''')],
     "test_manset_okumasi_sayidan_turetiliyor", "DUSMELI"),
    ("M54 esitlikte ham degere gore tek kol seciliyor",
     [("rapor.py", '''    en = min(olcu(d) for _k, d in \u00e7iftler)
    esit = [(kol, d) for kol, d in \u00e7iftler if olcu(d) == en]
    return [kol for kol, _d in esit], esit[0][1]''',
       '''    ham = [(kol, SAT(v, yol, sezon, alan if False else kol)[alan]) for kol in kollar]
    olcu_ham = (lambda d: abs(d - 1.0)) if birden_uzaklik else (lambda d: d)
    kol = min(ham, key=lambda c: olcu_ham(c[1]))[0]
    return [kol], dict(\u00e7iftler)[kol]''')],
     "test_en_iyi_esitlikte_kol_secmiyor", "DUSMELI"),
    ("M55 sifir-sifir hucresi dusurulmuyor (esik gevsetiliyor)",
     [("rapor.py", '''            if manset_med == 0.0 and yan_med == 0.0:''', '''            if False:''')],
     "test_yan_etki_sifir_hucresi_dusurulur", "DUSMELI"),
    ("M56 tur tabani eski tahmini (120)",
     [("rapor.py", "KORUNUM_TUR_TABANI = 126", "KORUNUM_TUR_TABANI = 120")],
     "test_korunum_tabani_gercek_sayimdan", "DUSMELI"),
]

secim = sys.argv[1:]
for ad, duzenlemeler, test, beklenen in MUT:
    no = ad.split()[0]
    if secim and no not in secim:
        continue
    yedek, atla = {}, False
    for dosya, eski, yeni in duzenlemeler:
        p = KOK / dosya
        yedek.setdefault(dosya, p.read_bytes().decode("utf-8"))
        if eski not in yedek[dosya] or eski == yeni:
            print(f"{no}: ATLANDI (hedef metin bulunamadi ya da mutasyon bos: {dosya})")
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
                kanit = satir.strip()[:190]
                break
        print(f"{no}: {'DUSTU' if dustu else 'GECTI'} ({beklenen}) {uyum} | {son} | {kanit}")
    finally:
        for dosya, metin in yedek.items():
            (KOK / dosya).write_bytes(metin.encode("utf-8"))

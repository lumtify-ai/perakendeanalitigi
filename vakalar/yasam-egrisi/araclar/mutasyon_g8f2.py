"""Fix round 2 mutasyon kosucusu (M42...). Her mutasyon bir ya da iki dosyaya dokunabilir:
ciftler (kod + test) yeni testin YUK TASIYICI oldugunu gosterir."""
import subprocess
import sys
import pathlib

# Vaka kökü: bu dosya `<vaka>/araclar/` içinde durur (eskiden C:/tmp'de sabit yoldaydı).
KOK = pathlib.Path(__file__).resolve().parents[1]
PY = KOK / ".venv/Scripts/python.exe"

KOD_SINIRLAR_ESKI = '''    hucreler = {z: _en_iyi_kollar(v, z) for z in v.sezonlar}
    hepsi_hemfikir = all(len(set(x)) == 1 for x in hucreler.values())'''
KOD_SINIRLAR_YENI = '''    hucreler = {z: _en_iyi_kollar(v, z) for z in v.sezonlar}
    hepsi_hemfikir = len({k for x in hucreler.values() for k in x}) == 1'''

TEST_SEZON_ESKI = '''        "sezon": ("her h\u00fccrede d\u00f6rt \u00f6l\u00e7\u00fct ayn\u0131 kolu se\u00e7iyor, ama h\u00fccreler farkl\u0131 kollar\u0131 se\u00e7iyor", True),
'''
ARGV_KOD_ESKI = '''    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--yazi", type=Path)
    p.add_argument("--rapor", type=Path)
    bilinen, _ = p.parse_known_args(argv)
    return bilinen.yazi, (bilinen.rapor if bilinen.rapor is not None else RAPOR)'''
ARGV_KOD_YENI = '''    yazi = Path(argv[argv.index("--yazi") + 1]) if "--yazi" in argv else None
    rapor = Path(argv[argv.index("--rapor") + 1]) if "--rapor" in argv else RAPOR
    return yazi, rapor'''

# (ad, [(dosya, eski, yeni), ...], test, beklenen)  beklenen: "DUSMELI" ya da "GECMELI"
MUT = [
    ("M42 SINIRLAR 3. madde sezonlarin BIRLESIMINE bakiyor (kod; bulgu 1)",
     [("rapor.py", KOD_SINIRLAR_ESKI, KOD_SINIRLAR_YENI)],
     "test_okuma_cumlesi_sayilardan_turetiliyor", "DUSMELI"),
    ("M43 ayni kod hatasi + testin yeni hucresi KALDIRILMIS (cift; bulgu 1)",
     [("rapor.py", KOD_SINIRLAR_ESKI, KOD_SINIRLAR_YENI),
      ("tests/test_rapor.py", TEST_SEZON_ESKI, "")],
     "test_okuma_cumlesi_sayilardan_turetiliyor", "GECMELI"),
    ("M44 cumlenin etiketleri kollara konumdan baglaniyor (kod; bulgu 2)",
     [("rapor.py",
       '''             + " \u00b7 ".join(f"{etiket} \u2192 {kol}" for etiket, kol in secim) + ". ")''',
       '''             + " \u00b7 ".join(f"{e} \u2192 {k}" for e, k in
                            zip([x[0] for x in secim], reversed([x[1] for x in secim]))) + ". ")''')],
     "test_okuma_cumlesi_sayilardan_turetiliyor", "DUSMELI"),
    ("M45 _en_iyi_kollar kendi olcut listesini tutuyor (kod; bulgu 2)",
     [("rapor.py",
       '''    return [_en_iyi(v, ANA_YOL, sezon, [k for k in KOLLAR if k != "E3"], alan, uzaklik)[0]
            for alan, _etiket, uzaklik in EN_IYI_KRITERLERI]''',
       '''    return [_en_iyi(v, ANA_YOL, sezon, [k for k in KOLLAR if k != "E3"], alan, uzaklik)[0]
            for alan, uzaklik in (("wape", False), ("simetrik_wape", False),
                                  ("yanlilik_evre2", False), ("kuyruk_ort_mutlak", False))]''')],
     "test_okuma_cumlesi_sayilardan_turetiliyor", "DUSMELI"),
    ("M46 yollar dizi taramasiyla cozuluyor (kod; bulgu 3)",
     [("sayi_denetimi.py", ARGV_KOD_ESKI, ARGV_KOD_YENI)],
     "test_sayi_denetimi_esitli_argv", "DUSMELI"),
    ("M47 ayni kod hatasi + test `=` yerine bosluk bicimini kullaniyor (cift; bulgu 3)",
     [("sayi_denetimi.py", ARGV_KOD_ESKI, ARGV_KOD_YENI),
      ("tests/test_rapor.py", '    kod = sayi_denetimi.main([f"--yazi={yazi}", f"--rapor={taslak}"])',
       '    kod = sayi_denetimi.main(["--yazi", str(yazi), "--rapor", str(taslak)])'),
      ("tests/test_rapor.py", '    kod = sayi_denetimi.main([f"--yazi={yazi}", f"--rapor={temiz}"])',
       '    kod = sayi_denetimi.main(["--yazi", str(yazi), "--rapor", str(temiz)])')],
     "test_sayi_denetimi_esitli_argv", "GECMELI"),
]

secim = sys.argv[1:]
for ad, duzenlemeler, test, beklenen in MUT:
    no = ad.split()[0]
    if secim and no not in secim:
        continue
    yedek = {}
    atla = False
    for dosya, eski, _yeni in duzenlemeler:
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
        durum = "DUSTU" if dustu else "GECTI"
        uyum = "OK" if (dustu == (beklenen == "DUSMELI")) else "!! BEKLENMEDIK"
        kanit = ""
        for satir in cikti.splitlines():
            if satir.startswith("E  ") and ("assert" in satir.lower() or "Error" in satir):
                kanit = satir.strip()[:190]
                break
        print(f"{no}: {durum} ({beklenen}) {uyum} | {son} | {kanit}")
    finally:
        for dosya, metin in yedek.items():
            (KOK / dosya).write_bytes(metin.encode("utf-8"))

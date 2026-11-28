"""Gorev 8 duzeltme turu 1 mutasyon kosucusu (M30...): duzeltmelerin isirdigini gosterir."""
import subprocess
import sys
import pathlib

# Vaka kökü: bu dosya `<vaka>/araclar/` içinde durur (eskiden C:/tmp'de sabit yoldaydı).
KOK = pathlib.Path(__file__).resolve().parents[1]
PY = KOK / ".venv/Scripts/python.exe"

MUT = [
    ("M30 taslak gercek raporun yoluna yaziyor (bulgu 1)", "rapor.py",
     '    return Path(ortam.cikti) / (TASLAK_ADI if taslak else RAPOR_ADI)',
     '    return Path(ortam.cikti) / RAPOR_ADI',
     "test_taslak_gercek_raporu_ezmez or test_eksik_girdi_rapor_yazmaz"),
    ("M31 sayi denetimi taslagi kabul ediyor (bulgu 1)", "sayi_denetimi.py",
     '    if yol.is_file() and TASLAK_IMI in yol.read_text(encoding="utf-8"):',
     '    if False:',
     "test_sayi_denetimi_taslagi_reddeder"),
    ("M32 rapor dogrudan son yola yaziliyor (bulgu 3)", "rapor.py",
     # Yeniden capalandi (dal incelemesi duzeltme dalgasi): `yaz` artik gecici dosyayi
     # try/finally icinde siliyor. Yeni metin `finally`yi `if False`a cevirir ki
     # bedeni (gecici.unlink) sozdizimsel olarak yerinde kalsin: mutasyon
     # `os.replace`i hic cagirmaz, test de tam onu bekliyor.
     '''    try:
        gecici.write_text(icerik, encoding="utf-8")
        os.replace(gecici, hedef)
    finally:''',
     '''    hedef.write_text(icerik, encoding="utf-8")
    if False:''',
     "test_rapor_atomik_yazilir"),
    ("M33 okuma cumlesi sabit metin (bulgu 2)", "rapor.py",
     '''    if len(set(kollar)) == 1:
        return govde + (f"Bu h\u00fccrede d\u00f6rt \u00f6l\u00e7\u00fct\u00fcn en iyisi de ayn\u0131 kol ({wape}): \u00f6l\u00e7\u00fctler burada ayn\u0131 "''',
     '''    if False:
        return govde + (f"Bu h\u00fccrede d\u00f6rt \u00f6l\u00e7\u00fct\u00fcn en iyisi de ayn\u0131 kol ({wape}): \u00f6l\u00e7\u00fctler burada ayn\u0131 "''',
     "test_okuma_cumlesi_sayilardan_turetiliyor"),
    ("M34 SINIRLAR 3. madde sabit metin (bulgu 2)", "rapor.py",
     '    if len(kume) == 1:',
     '    if False:',
     "test_okuma_cumlesi_sayilardan_turetiliyor"),
    ("M35 taban kol dongude kaliyor - dogruluk (bulgu 4)", "rapor.py",
     '            for kol in [a for a in d["kollar"] if a != KOLLAR[0]]:',
     '            for kol in d["kollar"]:',
     "test_kendisiyle_karsilastirma_yok"),
    ("M36 taban kol dongude kaliyor - para (bulgu 4)", "rapor.py",
     '            for kol in [a for a in PARA_KOLLARI if a != PARA_KOLLARI[0]]:',
     '            for kol in PARA_KOLLARI:',
     "test_kendisiyle_karsilastirma_yok"),
    ("M37 tripwire dali sessizce kapaniyor (bulgu 4)", "rapor.py",
     '''def korunum_sinifi(tur: str) -> str:
    """Korunum t\u00fcr\u00fcn\u00fcn s\u0131n\u0131f\u0131 (`SINIFLAR`); listelerde olmayan t\u00fcr **kimlik** say\u0131l\u0131r."""
    if tur in TRIPWIRE:''',
     '''def korunum_sinifi(tur: str) -> str:
    """Korunum t\u00fcr\u00fcn\u00fcn s\u0131n\u0131f\u0131 (`SINIFLAR`); listelerde olmayan t\u00fcr **kimlik** say\u0131l\u0131r."""
    if False:''',
     "test_korunum_sayimi_siniflari"),
    ("M37b butun turler kimlik sayiliyor (bulgu 4)", "rapor.py",
     '''    if tur in TRIPWIRE:
        return "tripwire"
    if tur in KAYIT_SAGLAMASI:
        return "kayit"
    if tur in BULGU:
        return "bulgu"
    return "kimlik"''',
     '    return "kimlik"',
     "test_korunum_sayimi_siniflari"),
    ("M38 TRIPWIRE kumesinde hayalet ad (bulgu 4)", "rapor.py",
     '    "KE\u015e\u0130F/kay\u0131t\u00b7h\u00fccre sat\u0131rdan k\u00fc\u00e7\u00fck", "KE\u015e\u0130F/kay\u0131t\u00b7option ve ma\u011faza h\u00fccreden k\u00fc\u00e7\u00fck",',
     '    "KE\u015e\u0130F/kay\u0131t\u00b7h\u00fccre satirdan kucuk", "KE\u015e\u0130F/kay\u0131t\u00b7option ve ma\u011faza h\u00fccreden k\u00fc\u00e7\u00fck",',
     "test_korunum_sayimi_siniflari"),
    ("M39 bos pencere mesaji ne oldugunu soylemiyor (bulgu 5)", "rapor.py",
     '''                f"yol {yol} {sezon}: penceresinde talebi olmayan **grup** pay\u0131 {y(bos_pay)} < %5; "
                "bu bir grup pay\u0131, havuz oran\u0131ndan d\u00fc\u015fen \u03bb0 pay\u0131 DE\u011e\u0130L (kay\u0131t o pay\u0131 ta\u015f\u0131m\u0131yor)",''',
     '''                f"yol {yol} {sezon}: bo\u015f pencere pay\u0131 {y(bos_pay)} < %5",''',
     "test_bos_pencere_payi_ne_oldugunu_soyluyor"),
    ("M40 izgara ucu kayittaki boolean'dan (bulgu 6)", "rapor.py",
     '''        ucta = not (degerler[0] < secilen < degerler[-1])''',
     '''        ucta = bool(blok.get("izgara_ucunda"))''',
     "test_kalibrasyon_ucu_yeniden_hesaplaniyor"),
    ("M41 korunum tabani zorlanmiyor (bulgu 9)", "rapor.py",
     '    if taban and (len(ek) < KORUNUM_TABANI or len(turler) < KORUNUM_TUR_TABANI):',
     '    if False:',
     "test_korunum_tabani_zorunlu"),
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
        r = subprocess.run([str(PY), "-m", "pytest", "tests/test_rapor.py", "-q", "-p",
                            "no:randomly", "-k", test, "--no-header", "-m", "not veri"],
                           cwd=KOK, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env={"PYTHONIOENCODING": "utf-8",
                                                  "PATH": "C:/Windows/System32",
                                                  "SystemRoot": "C:/Windows"})
        cikti = (r.stdout or "") + (r.stderr or "")
        son = [x for x in cikti.splitlines() if x.strip()][-1] if cikti.strip() else "(cikti yok)"
        durum = "DUSTU" if r.returncode else "GECTI !!"
        kanit = ""
        for satir in cikti.splitlines():
            if satir.startswith("E  ") and ("assert" in satir.lower() or "Error" in satir):
                kanit = satir.strip()[:190]
                break
        print(f"{no}: {durum} | {son} | {kanit}")
    finally:
        p.write_bytes(kaynak.encode("utf-8"))

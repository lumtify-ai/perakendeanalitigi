"""Fix round 3: M50 (uc dosyalik sadik cift) ve M51 (Lumoda sezon toplami)."""
import subprocess
import sys
import pathlib

# Vaka kökü: bu dosya `<vaka>/araclar/` içinde durur (eskiden C:/tmp'de sabit yoldaydı).
KOK = pathlib.Path(__file__).resolve().parents[1]
PY = KOK / ".venv/Scripts/python.exe"

LUM_KOD_ESKI = '        if r["kol"] == LUMODA:'
LUM_KOD_YENI = '        if False:'
FIKSTUR_KAYIT_ESKI = '''        kosular[ad] = _kosu(ad, yol, "lumoda", None, lum_olcut, lumoda_anahtar=lum_anahtar,
                            sezonlar=lum_sezonlari)'''
FIKSTUR_KAYIT_YENI = '''        kosular[ad] = _kosu(ad, yol, "lumoda", None,
                            lum_olcut[lum_sezonlari[0]], lumoda_anahtar=lum_anahtar,
                            sezonlar=lum_sezonlari)'''
FIKSTUR_TOP_ESKI = '''            if kol == "lumoda":
                bloklar = [kosular[adlar[0]]["olcutler"][s] for s in sezonlar]
                o = _topla_bloklar(bloklar)
                ilk_blok = bloklar[0]'''
FIKSTUR_TOP_YENI = '''            if kol == "lumoda":
                o = _topla(kosular, adlar, "olcutler")
                ilk_blok = kosular[adlar[0]]["olcutler"]'''
LUM_TOPLAM_ESKI = '''                yakin(sum(float(bloklar[z]["katki"]) for z in v.sezonlar),
                      TOP(v, r["yol"], LUMODA)["olcutler"]["katki"], rtol=1e-9))'''
LUM_TOPLAM_YENI = '''                yakin(sum(float(bloklar[z]["katki"]) for z in v.sezonlar),
                      sum(float(bloklar[z]["katki"]) for z in v.sezonlar), rtol=1e-9))'''

MUT = [
    ("M50 fikstur DUZ Lumoda + rapor eski hâli (sadik cift: tur 3 oncesi dunya)",
     [("tests/sahte_rapor.py", FIKSTUR_KAYIT_ESKI, FIKSTUR_KAYIT_YENI),
      ("tests/sahte_rapor.py", FIKSTUR_TOP_ESKI, FIKSTUR_TOP_YENI),
      ("rapor.py", LUM_KOD_ESKI, LUM_KOD_YENI)],
     "test_korunumlar_gecer", "GECMELI"),
    ("M51 Lumoda sezon toplami kendisiyle karsilastiriliyor",
     [("rapor.py", LUM_TOPLAM_ESKI, LUM_TOPLAM_YENI)],
     "para_lumoda_sezon_toplami", "DUSMELI"),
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
                kanit = satir.strip()[:190]
                break
        print(f"{no}: {'DUSTU' if dustu else 'GECTI'} ({beklenen}) {uyum} | {son} | {kanit}")
    finally:
        for dosya, metin in yedek.items():
            (KOK / dosya).write_bytes(metin.encode("utf-8"))

"""Fix round 4 mutasyon kosucusu (M57...). Ciftler testin yuk tasiyici oldugunu gosterir."""
import subprocess
import sys
import pathlib

# Vaka kökü: bu dosya `<vaka>/araclar/` içinde durur (eskiden C:/tmp'de sabit yoldaydı).
KOK = pathlib.Path(__file__).resolve().parents[1]
PY = KOK / ".venv/Scripts/python.exe"

EFSANE_ESKI = '''    for ad, etiket in SINIFLAR.items():
        print(f"    {etiket}: {SINIF_TANIMLARI[ad]}")'''
EFSANE_YENI = '''    for ad, etiket in SINIFLAR.items():
        if ad == "pekistirme":
            continue
        print(f"    {etiket}: {SINIF_TANIMLARI[ad]}")'''
TEST_EFSANE_ESKI = '''    assert set(efsane) == set(rapor.SINIFLAR.values()), (sorted(efsane),
                                                         sorted(rapor.SINIFLAR.values()))'''
TEST_EFSANE_YENI = '''    assert "sıkı tekrar" in metin'''
TUR_PIN_ESKI = '    assert tur == rapor.KORUNUM_TUR_SAYISI, (tur, rapor.KORUNUM_TUR_SAYISI)'
TUR_PIN_YENI = '    assert tur >= rapor.KORUNUM_TUR_SAYISI - 5'
KORUNUM_SIL_ESKI = '''    kor(ek, "PARA/ızgara·eğri çakışması yok",'''
KORUNUM_SIL_YENI = '''    _ = ("PARA/ızgara·eğri çakışması yok",) and kor(ek, "PARA/ölçüt·pozitif arz",'''

MUT = [
    ("M57 efsane bir sinifin tanimini basmiyor", [("rapor.py", EFSANE_ESKI, EFSANE_YENI)],
     "test_korunum_efsanesi_butun_siniflari_tanimliyor", "DUSMELI"),
    ("M57b ayni kod hatasi + testin eski (dizge arayan) hali (cift)",
     [("rapor.py", EFSANE_ESKI, EFSANE_YENI),
      ("tests/test_rapor.py", TEST_EFSANE_ESKI, TEST_EFSANE_YENI)],
     "test_korunum_efsanesi_butun_siniflari_tanimliyor", "GECMELI"),
    ("M58 tripwire tanimi yine 'tek yanli'",
     [("rapor.py", "biri **iki yanlı** ", "tek yanlı ")],
     "test_korunum_efsanesi_butun_siniflari_tanimliyor", "DUSMELI"),
    ("M59 _en_iyi esitlikte tek deger donuyor",
     [("rapor.py", '    return [kol for kol, _d in esit], [d for _k, d in esit]',
       '    return [kol for kol, _d in esit], [esit[0][1]]')],
     "test_en_iyi_esitlikte_kol_secmiyor", "DUSMELI"),
    ("M60 SINIRLAR'in esitlik dali kaldirildi",
     [("rapor.py", '    elif hepsi_tek:\n        # Hemfikirlik eşitlik yüzünden bozuldu',
       '    elif False:\n        # Hemfikirlik eşitlik yüzünden bozuldu')],
     "test_siralama_esitlikten_ayrisiyorsa_kendi_cumlesi", "DUSMELI"),
    ("M61 kalibrasyonda esitlik ayirt edilmiyor (max)",
     [("rapor.py", '''        en_iyiler = [x for x in tab if yuv(mtl(x["toplam"]), 2) == en_toplam]''',
       '''        en_iyiler = [max(tab, key=lambda x: yuv(mtl(x["toplam"]), 2))]''')],
     "test_kalibrasyon_esit_toplamda_kol_secmiyor", "DUSMELI"),
    ("M62 ham bedel kimligi bosaltildi (ince bozma kacar)",
     [("rapor.py",
       '''                all(yakin(kayit["yol_farklari"][str(int(p))],
                          ham_katki(v, p, sezon, kol) - ham_katki(v, p, sezon, "E1"), rtol=1e-9)
                    for p in v.yollar))''',
       "                True)")],
     "para_bedel_yol_farki_ince", "DUSMELI"),
    ("M63 ham_katki Lumoda dali eski hâli (KeyError tuzagi)",
     [("rapor.py", '''    if kol == LUMODA:
        bloklar = KOSU(v, oyun.kosu_adi(int(yol), LUMODA))["olcutler"]''',
       '''    if kol == LUMODA:
        return float(KOSU(v, oyun.kosu_adi(int(yol), LUMODA))["olcutler"]["katki"])
        bloklar = KOSU(v, oyun.kosu_adi(int(yol), LUMODA))["olcutler"]''')],
     "test_katki_mtl_lumodanin_sezonunu_okuyor", "DUSMELI"),
    ("M64 bir korunum turu sessizce kayboldu (tam pin yakalar)",
     [("rapor.py", KORUNUM_SIL_ESKI, KORUNUM_SIL_YENI)],
     "test_korunumlar_gecer", "DUSMELI"),
    ("M64b ayni kayip + testin pini alt sinir (cift)",
     [("rapor.py", KORUNUM_SIL_ESKI, KORUNUM_SIL_YENI),
      ("tests/test_rapor.py", TUR_PIN_ESKI, TUR_PIN_YENI)],
     "test_korunumlar_gecer", "GECMELI"),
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

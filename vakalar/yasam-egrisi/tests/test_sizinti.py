"""Sızıntı kilidi (spec §5, Ruling B6): karar modülleri yayımlanan veriden fazlasını göremez.

İki ayrı kilit, ikisi de gerekli:

1. **İçe aktarma grafiği** (taze alt süreç): karar modülü yüklendikten sonra `sys.modules`'da motor
   (`perakende_veri`) ve yolun dünyasını açan `markdown.oyun` **yok**. AST'den güçlüdür, çünkü
   `importlib`/`getattr` ile dolanmayı da görür. Ama ancak **negatif kontrol**le anlamlıdır:
   `yasam_egrisi.kayit` (tesisat, motoru bilerek içe aktarır) yüklenince aynı süzgeç motoru
   gerçekten görmek zorunda — görmüyorsa modül adları kaymıştır ve temiz sonuç boşa geçerdi
   (Görev 2'den devredilen bulgu).
2. **AST**: karar modülleri yasak modülleri içe aktarmaz ve gizli gerçeğin adlarını (`lam`,
   `gercek`, `gizli_*`) okumaz. İçe aktarma grafiği çalışma zamanını görür, AST yazılanı: biri
   `if False:` dalındaki bir içe aktarmayı, öteki dolaylı yüklemeyi yakalar.

`test_karar_modulu_listesi_tam` paketteki her modülün ya karar ya tesisat listesinde olmasını
ister: yeni bir modül eklendiğinde kilit sessizce kapsam dışında kalmasın (listeye eklemek bir
karardır, unutulacak bir ayrıntı değil).
"""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

import yasam_egrisi

PAKET = Path(yasam_egrisi.__file__).resolve().parent

# Eğriyi ve maruziyeti üreten modüller: yalnız yayımlanan veri (`tipler` taşıdıkları değer tipi).
KARAR_MODULLERI = ("sabitler", "tipler", "maruziyet", "egri")
# Tesisat: motora uzanabilir (yolun yayımlanan bağlantısını açar), ama karar vermez.
TESISAT_MODULLERI = ("__init__", "kayit", "ortam")
# Ölçüm: gizli gerçeği bilerek okur (hakem, olcutler, oyun, hikaye); karar modülleri bunları içe
# aktaramaz. `hikaye` sahneyi seçerken gizli gerçeğin eğilimini (`hakem.egilim`) okur: cevap
# tarafındadır, karar tarafında değil (Görev 9).
OLCUM_MODULLERI = ("hakem", "hikaye", "olcutler", "oyun")

# Karar modüllerinin içe aktarmadığı modüller (ölçüm tarafı)
YASAK_MODULLER = ("perakende_veri", "markdown.oyun", "yasam_egrisi.hakem", "yasam_egrisi.hikaye",
                  "yasam_egrisi.olcutler", "yasam_egrisi.oyun")
# Gizli gerçeğin adları: motorun hücre yoğunluğu ve gizli tabloları
YASAK_ADLAR = ("lam", "gercek")
YASAK_ONEK = "gizli_"

# Taze yorumlayıcıda modülü yükleyip motoru çeken modül adlarını basar
_KOD = """
import importlib
import sys
importlib.import_module({modul!r})
print(','.join(sorted(m for m in sys.modules
                      if m == 'markdown.oyun' or m.split('.')[0] == 'perakende_veri')))
"""


def _motor_modulleri(modul: str) -> list[str]:
    r = subprocess.run([sys.executable, "-c", _KOD.format(modul=modul)],
                       capture_output=True, text=True, check=True)
    return [m for m in r.stdout.strip().split(",") if m]


@pytest.mark.parametrize("modul", KARAR_MODULLERI)
def test_karar_modulu_motoru_cekmez(modul):
    assert _motor_modulleri(f"yasam_egrisi.{modul}") == []


def test_negatif_kontrol_tesisat_motoru_ceker():
    """Süzgecin gerçekten eşleştiğinin kanıtı: `kayit` motoru çeker ve kilit bunu görür."""
    m = _motor_modulleri("yasam_egrisi.kayit")
    assert "markdown.oyun" in m
    assert any(ad.split(".")[0] == "perakende_veri" for ad in m)


def _ice_aktarmalar(agac: ast.Module) -> list[str]:
    """Modülün yazdığı bütün içe aktarma adları (noktalı, `from x import y` → `x.y` de)."""
    adlar = []
    for d in ast.walk(agac):
        if isinstance(d, ast.Import):
            adlar += [a.name for a in d.names]
        elif isinstance(d, ast.ImportFrom):
            kok = d.module or ""
            adlar.append(kok)
            adlar += [f"{kok}.{a.name}" for a in d.names]
    return adlar


def _okunan_adlar(agac: ast.Module) -> set[str]:
    adlar = set()
    for d in ast.walk(agac):
        if isinstance(d, ast.Name):
            adlar.add(d.id)
        elif isinstance(d, ast.Attribute):
            adlar.add(d.attr)
        elif isinstance(d, ast.arg):
            adlar.add(d.arg)
        elif isinstance(d, ast.keyword) and d.arg:
            adlar.add(d.arg)
    return adlar


@pytest.mark.parametrize("modul", KARAR_MODULLERI)
def test_karar_modulu_yasak_ice_aktarma_yok(modul):
    agac = ast.parse((PAKET / f"{modul}.py").read_text(encoding="utf-8"))
    for ad in _ice_aktarmalar(agac):
        for yasak in YASAK_MODULLER:
            assert not (ad == yasak or ad.startswith(yasak + ".")), f"{modul}: {ad}"


@pytest.mark.parametrize("modul", KARAR_MODULLERI)
def test_karar_modulu_gizli_adlari_okumaz(modul):
    adlar = _okunan_adlar(ast.parse((PAKET / f"{modul}.py").read_text(encoding="utf-8")))
    assert not (adlar & set(YASAK_ADLAR)), f"{modul}: {adlar & set(YASAK_ADLAR)}"
    assert not [a for a in adlar if a.startswith(YASAK_ONEK)], modul


def test_ast_kilidi_yasagi_gercekten_yakalar(tmp_path):
    """Kilidin kendi negatif kontrolü: yasak içe aktarma ve ad yazılı bir modülde ikisi de görünür."""
    kotu = ast.parse("from perakende_veri.v4 import talep\nimport markdown.oyun\n"
                     "def f(d):\n    return talep.lam(d) + d.gizli_talep + d.gercek\n")
    adlar = _ice_aktarmalar(kotu)
    assert any(a == "perakende_veri.v4" or a.startswith("perakende_veri") for a in adlar)
    assert "markdown.oyun" in adlar
    okunan = _okunan_adlar(kotu)
    assert {"lam", "gercek"} <= okunan and "gizli_talep" in okunan


def test_karar_modulu_listesi_tam():
    """Pakete yeni modül eklenince kilit kapsamı kendiliğinden genişlemez: liste tutmak zorunda."""
    diskte = {y.stem for y in PAKET.glob("*.py")}
    listede = set(KARAR_MODULLERI) | set(TESISAT_MODULLERI) | set(OLCUM_MODULLERI)
    assert diskte == listede, (f"kilit listesi eksik ya da fazla: yalnız diskte {diskte - listede}, "
                               f"yalnız listede {listede - diskte}")


def test_olcum_modulu_yasak_listesinde():
    """Bir modülü `OLCUM_MODULLERI`ne yazmak tamlık alarmını susturur ama bir şey savunmaz: ölçüm modülü ayrıca
    `YASAK_MODULLER`de olmalı ki karar modülleri onu içe aktaramasın (listeye yazmak içe aktarmayı yasaklamaz)."""
    yasak = set(YASAK_MODULLER)
    eksik = {f"yasam_egrisi.{m}" for m in OLCUM_MODULLERI} - yasak
    assert not eksik, f"ölçüm modülü karar modüllerine yasaklı değil: {sorted(eksik)}"

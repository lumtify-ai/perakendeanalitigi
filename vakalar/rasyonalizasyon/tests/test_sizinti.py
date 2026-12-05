"""Sızıntı kilidi (spec §1, plan Global Constraints): karar modülleri yayımlanan veriden fazlasını göremez.

Karar modülleri (`KARAR_MODULLERI`: kesme kararını ve onun girdilerini kuranlar) şunları yapmaz:

- motoru (`perakende_veri`), dünyayı açan öbür vakaların modüllerini (`allocation.motor`,
  `allocation.oyun`, `markdown.oyun`) ya da bu paketin ölçüm tarafını (`OLCUM_MODULLERI`: `hakem`,
  `olcutler`, `oyun`, `simulasyon`, `sarmalayici`, `hikaye`, `rapor`) içe aktarmak;
- gizli gerçeğin adlarını okumak: `lam`, `gercek`, `IKAME_PAYI`, `gizli_*` (ad, öznitelik, argüman,
  anahtar sözcük ya da tam o dizge olarak, örneğin `getattr(w, "IKAME_PAYI")`).

Üç kilit, üçü de gerekli:

1. **AST içe aktarma taraması** (göreli içe aktarma ve sabit dizgeli `importlib.import_module` /
   `__import__` dahil); paket içi içe aktarma **geçişlidir**: karar modülü paketteki başka bir modülü
   içe aktarıyorsa o modülün içe aktardıkları da taranır.
2. **AST ad taraması**: yasak adlar.
3. **İçe aktarma grafiği** (taze alt süreç): karar modülü yüklenince `sys.modules`'da motor yok. AST'nin
   göremediği dolaylı yüklemeyi (ortak paket üstünden) yakalar; **negatif kontrol**le anlamlıdır:
   `simulasyon` yüklenince aynı süzgeç motoru görmek zorunda.

`__init__` paketin kendisidir ve her karar modülüyle birlikte yüklenir: karar kurallarıyla taranır,
iki listenin dışında tutulur. Paketteki her öbür modül iki listeden tam birindedir
(`test_karar_modulu_listesi_tam`); listede olup henüz yazılmamış modül hata değildir (Ruling R-PF1:
`kural` ve `model` Görev 5'te gelir), var olan her karar modülü taranır.

Tarayıcının YAKALAMADIKLARI (statik tarama sınırı; kod incelemesine kalır): `vars(x)` /
`x.__dict__[...]`, sabit olmayan dizgeyle `getattr`, `exec` / `eval`, gizli değeri taşıyan nesnenin
kamuya açık bir adla argüman olarak verilmesi (kâhin kolları gizli girdiyi zaten hakemden argüman
olarak alır; o girdinin kaynağı Görev 7'nin işidir).
"""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

import rasyonalizasyon

PAKET = Path(rasyonalizasyon.__file__).resolve().parent
PAKET_ADI = "rasyonalizasyon"

KARAR_MODULLERI = ("sabitler", "kaynak", "gecis", "kural", "model")
# Ölçüm ve simülasyon tarafı: motoru içe aktarır ya da gizli gerçeği bilerek okur
OLCUM_MODULLERI = ("simulasyon", "sarmalayici", "hakem", "olcutler", "oyun", "hikaye", "rapor")

YASAK_MODULLER = ("perakende_veri", "allocation.motor", "allocation.oyun", "markdown.oyun") + tuple(
    f"{PAKET_ADI}.{m}" for m in OLCUM_MODULLERI)
YASAK_ADLAR = ("lam", "gercek", "IKAME_PAYI")
YASAK_ONEK = "gizli_"


def _var(m: str) -> bool:
    return (PAKET / f"{m}.py").is_file()


TARANAN = ("__init__",) + tuple(m for m in KARAR_MODULLERI if _var(m))


# ---------------------------------------------------------------------------
# AST yardımcıları
# ---------------------------------------------------------------------------


def _ice_aktarimlar(agac: ast.Module) -> set[str]:
    """Yazılı bütün içe aktarma adları: `from m import a` hem `m`'yi hem `m.a`'yı verir; göreli adlar
    paket altına çözülür; sabit dizgeli `import_module("x")` / `__import__("x")` de sayılır."""
    adlar: set[str] = set()
    for d in ast.walk(agac):
        if isinstance(d, ast.Import):
            adlar |= {a.name for a in d.names}
        elif isinstance(d, ast.ImportFrom):
            taban = (".".join([PAKET_ADI] + ([d.module] if d.module else [])) if d.level
                     else d.module or "")
            adlar.add(taban)
            adlar |= {f"{taban}.{a.name}" for a in d.names}
        elif isinstance(d, ast.Call):
            f = d.func
            dinamik = (isinstance(f, ast.Attribute) and f.attr == "import_module") or (
                isinstance(f, ast.Name) and f.id in ("__import__", "import_module"))
            if dinamik and d.args and isinstance(d.args[0], ast.Constant) and isinstance(d.args[0].value, str):
                adlar.add(d.args[0].value)
    return adlar


def _okunan_adlar(agac: ast.Module) -> set[str]:
    adlar: set[str] = set()
    for d in ast.walk(agac):
        if isinstance(d, ast.Name):
            adlar.add(d.id)
        elif isinstance(d, ast.Attribute):
            adlar.add(d.attr)
        elif isinstance(d, ast.arg):
            adlar.add(d.arg)
        elif isinstance(d, ast.keyword) and d.arg:
            adlar.add(d.arg)
        elif isinstance(d, ast.alias):
            adlar.add(d.asname or d.name.split(".")[-1])
        elif isinstance(d, ast.Constant) and isinstance(d.value, str) and d.value.isidentifier():
            adlar.add(d.value)                    # getattr(x, "IKAME_PAYI"), df["gercek"]
    return adlar


def _agac(m: str) -> ast.Module:
    return ast.parse((PAKET / f"{m}.py").read_text(encoding="utf-8"), filename=f"{m}.py")


def _kapanis(m: str) -> set[str]:
    """`m` ve içe aktardığı paket içi modüllerin geçişli kapanışı (yalnız diskte var olanlar)."""
    gorulen, sira = set(), [m]
    while sira:
        x = sira.pop()
        if x in gorulen or not _var(x):
            continue
        gorulen.add(x)
        for ad in _ice_aktarimlar(_agac(x)):
            p = ad.split(".")
            if p[0] == PAKET_ADI and len(p) > 1:
                sira.append(p[1])
    return gorulen


def _yasakli(ad: str) -> str | None:
    return next((y for y in YASAK_MODULLER if ad == y or ad.startswith(y + ".")), None)


def _ihlaller(agac: ast.Module) -> list[str]:
    ice = sorted(f"içe aktarma {a}" for a in _ice_aktarimlar(agac) if _yasakli(a))
    okunan = _okunan_adlar(agac)
    ad = sorted(f"ad {a}" for a in okunan if a in YASAK_ADLAR or a.startswith(YASAK_ONEK))
    return ice + ad


# ---------------------------------------------------------------------------
# Kilitler
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("modul", TARANAN)
def test_karar_modulu_yasak_ice_aktarma_ve_ad_yok(modul):
    """Karar modülü ve paket içinden içe aktardığı her modül (geçişli) yasak içe aktarma ve ad içermez."""
    for m in sorted(_kapanis(modul)):
        assert m not in OLCUM_MODULLERI, f"{modul} → {m} (ölçüm modülü)"
        assert _ihlaller(_agac(m)) == [], f"{modul} → {m}"


def test_ast_kilidi_yasagi_gercekten_yakalar():
    """Kilidin kendi negatif kontrolü: her yasak biçim görünür."""
    kotu = ast.parse(
        "from perakende_veri.v4 import talep\n"
        "from . import hakem\n"
        "from .olcutler import katki\n"
        "import importlib\n"
        "o = importlib.import_module('rasyonalizasyon.oyun')\n"
        "from allocation import motor\n"
        "def f(d, lam=1):\n"
        "    x = getattr(d, 'IKAME_PAYI')\n"
        "    return d.gizli_talep + d['gercek'] + x\n")
    ihlal = _ihlaller(kotu)
    for beklenen in ("içe aktarma perakende_veri.v4", "içe aktarma rasyonalizasyon.hakem",
                     "içe aktarma rasyonalizasyon.olcutler", "içe aktarma rasyonalizasyon.oyun",
                     "içe aktarma allocation.motor", "ad lam", "ad IKAME_PAYI", "ad gizli_talep",
                     "ad gercek"):
        assert beklenen in ihlal, (beklenen, ihlal)
    temiz = ast.parse("from rasyonalizasyon import kaynak, sabitler\nimport pandas as pd\n"
                      "def f(lamba, gercekci):\n    return lamba + gercekci\n")
    assert _ihlaller(temiz) == []


def test_kapanis_gecislidir(tmp_path, monkeypatch):
    """Paket içi aracı modül üstünden yasak içe aktarma da görünür (karar → aracı → hakem)."""
    for ad, kod in {"__init__": "", "karar": "from rasyonalizasyon import araci\n",
                    "araci": "from rasyonalizasyon import hakem\n", "hakem": "IKAME_PAYI = 1\n"}.items():
        (tmp_path / f"{ad}.py").write_text(kod, encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "PAKET", tmp_path)
    assert _kapanis("karar") == {"karar", "araci", "hakem"}
    assert _ihlaller(_agac("araci")) == ["içe aktarma rasyonalizasyon.hakem"]


def test_karar_modulu_listesi_tam():
    """Paketteki her modül (`__init__` dışında) `KARAR_MODULLERI` ya da `OLCUM_MODULLERI`'nde tam bir kez;
    listede olup henüz diskte olmayan modül hata değildir (R-PF1), var olan her karar modülü taranır."""
    assert len(set(KARAR_MODULLERI)) == len(KARAR_MODULLERI)
    assert len(set(OLCUM_MODULLERI)) == len(OLCUM_MODULLERI)
    assert not set(KARAR_MODULLERI) & set(OLCUM_MODULLERI)
    diskte = {y.stem for y in PAKET.glob("*.py")} - {"__init__"}
    listede = set(KARAR_MODULLERI) | set(OLCUM_MODULLERI)
    assert diskte <= listede, f"kilit listesinde olmayan modül: {sorted(diskte - listede)}"
    assert set(TARANAN) == {"__init__"} | (set(KARAR_MODULLERI) & diskte)
    assert {"sabitler", "kaynak", "gecis"} <= set(TARANAN)


def test_olcum_modulu_yasak_listesinde():
    """`OLCUM_MODULLERI`'ne yazmak tamlık alarmını susturur; modül ayrıca karar modüllerine yasak olmalı."""
    eksik = {f"{PAKET_ADI}.{m}" for m in OLCUM_MODULLERI} - set(YASAK_MODULLER)
    assert not eksik


def test_simulasyon_kosu_disi_listesiyle_tutarli():
    """Karar modülleri simülasyon anahtarına girmez (`KOSU_DISI`; Ruling R6): kolun kararı anahtara
    çarpan kimliğiyle girer."""
    from rasyonalizasyon import simulasyon
    assert set(KARAR_MODULLERI) - {"sabitler"} <= set(simulasyon.KOSU_DISI)


# ---------------------------------------------------------------------------
# İçe aktarma grafiği (taze alt süreç)
# ---------------------------------------------------------------------------

_KOD = """
import importlib
import sys
importlib.import_module({modul!r})
print(','.join(sorted(m for m in sys.modules
                      if m.split('.')[0] == 'perakende_veri' or m in {yasak!r})))
"""


def _motor_modulleri(modul: str) -> list[str]:
    yasak = sorted(YASAK_MODULLER)
    r = subprocess.run([sys.executable, "-c", _KOD.format(modul=modul, yasak=yasak)],
                       capture_output=True, text=True, check=True, cwd=PAKET.parent)
    return [m for m in r.stdout.strip().split(",") if m]


@pytest.mark.parametrize("modul", [m for m in TARANAN if m != "__init__"])
def test_karar_modulu_motoru_cekmez(modul):
    assert _motor_modulleri(f"{PAKET_ADI}.{modul}") == []


def test_negatif_kontrol_simulasyon_motoru_ceker():
    """Süzgecin gerçekten eşleştiğinin kanıtı: `simulasyon` motoru çeker ve kilit bunu görür."""
    m = _motor_modulleri(f"{PAKET_ADI}.simulasyon")
    assert any(ad.split(".")[0] == "perakende_veri" for ad in m)
    assert f"{PAKET_ADI}.simulasyon" in m and "allocation.motor" in m

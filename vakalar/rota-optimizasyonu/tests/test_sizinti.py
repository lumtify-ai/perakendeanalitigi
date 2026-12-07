"""Sızıntı kilidi (Global Constraints): kollar yalnız `KolGirdisi`'ni görür.

Kol modülleri (`sabitler.KOL_MODULLERI`) şunları yapmaz:

- ölçüm motorunu ve gizli gerçeği içe aktarmak: `perakende_veri.lojistik.{olc, gizli, rota,
  toplama, iade, ag}` (yayımlanan kural sabitleri için `perakende_veri.lojistik.sabitler` serbest)
  ya da bu paketin ölçüm tarafını (`sabitler.OLCUM_MODULLERI`);
- `sabitler.YASAK_ADLAR`'ı ad, öznitelik, argüman, anahtar sözcük ya da metin olarak kullanmak.
  Metin taraması dizgedeki her sözcüğe bakar: `df["pencere_ihlali"]` de, belgedeki tek sözcük de
  yakalanır. Tek istisna `sabitler.py`'deki `YASAK_ADLAR = ...` atamasının kendisidir.

Üç kilit: (1) AST içe aktarma taraması, paket içinde geçişli (kol modülü paketten bir modülü içe
aktarırsa onun içe aktardıkları da taranır); (2) AST ad taraması; (3) taze alt süreçte içe aktarma
grafiği: kol modülü yüklenince yasak motor modülü `sys.modules`'da yoktur (negatif kontrollü).

`__init__` her kol modülüyle yüklenir: kol kurallarıyla taranır, iki listenin dışındadır. Paketteki
her öbür modül iki listeden tam birindedir; listede olup henüz yazılmamış modül hata değildir
(Ruling R1).

Tarayıcının yakalamadıkları (kod incelemesine kalır): sabit olmayan dizgeyle `getattr`, `exec` /
`eval`, birleştirilerek kurulan dizgeler (`"pencere_" + "ihlali"`).
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

import rota_opt
from rota_opt import sabitler

PAKET = Path(rota_opt.__file__).resolve().parent
PAKET_ADI = "rota_opt"
YASAK_MOTOR = tuple(f"perakende_veri.lojistik.{m}" for m in ("olc", "gizli", "rota", "toplama", "iade", "ag"))
YASAK_MODULLER = YASAK_MOTOR + tuple(f"{PAKET_ADI}.{m}" for m in sabitler.OLCUM_MODULLERI)
ISTISNA_ATAMA = ("sabitler", "YASAK_ADLAR")


def _var(m: str) -> bool:
    return (PAKET / f"{m}.py").is_file()


TARANAN = ("__init__",) + tuple(m for m in sabitler.KOL_MODULLERI if _var(m))


# ---------------------------------------------------------------------------
# AST yardımcıları
# ---------------------------------------------------------------------------


def _ice_aktarimlar(agac: ast.Module) -> set[str]:
    """Yazılı bütün içe aktarma adları: `from m import a` hem `m`'yi hem `m.a`'yı verir; göreli
    adlar paket altına çözülür; sabit dizgeli `import_module("x")` / `__import__("x")` de sayılır."""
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


def _istisna_mi(d: ast.AST, modul: str) -> bool:
    """`sabitler.py`'deki `YASAK_ADLAR = ...` ataması (yasak listesinin kendisi)."""
    if modul != ISTISNA_ATAMA[0]:
        return False
    hedefler = d.targets if isinstance(d, ast.Assign) else [d.target] if isinstance(d, ast.AnnAssign) else []
    return any(isinstance(h, ast.Name) and h.id == ISTISNA_ATAMA[1] for h in hedefler)


def _dugumler(agac: ast.AST, modul: str):
    """`ast.walk` gibi, ama istisna atamanın alt ağacına inmez."""
    sira = [agac]
    while sira:
        d = sira.pop()
        if _istisna_mi(d, modul):
            continue
        yield d
        sira.extend(ast.iter_child_nodes(d))


def _okunan_adlar(agac: ast.Module, modul: str = "") -> set[str]:
    adlar: set[str] = set()
    for d in _dugumler(agac, modul):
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
        elif isinstance(d, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            adlar.add(d.name)
        elif isinstance(d, ast.Constant) and isinstance(d.value, str):
            adlar |= set(re.findall(r"\w+", d.value))        # df["teslim_dk"], belgedeki sözcük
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


def _yasakli(ad: str) -> bool:
    return any(ad == y or ad.startswith(y + ".") for y in YASAK_MODULLER)


def _ihlaller(agac: ast.Module, modul: str = "") -> list[str]:
    ice = sorted(f"içe aktarma {a}" for a in _ice_aktarimlar(agac) if _yasakli(a))
    ad = sorted(f"ad {a}" for a in _okunan_adlar(agac, modul) & sabitler.YASAK_ADLAR)
    return ice + ad


# ---------------------------------------------------------------------------
# Kilitler
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("modul", TARANAN)
def test_sizinti_kilidi(modul):
    """Kol modülü ve paket içinden içe aktardığı her modül (geçişli) yasak içe aktarma ve ad içermez."""
    for m in sorted(_kapanis(modul)):
        assert m not in sabitler.OLCUM_MODULLERI, f"{modul} → {m} (ölçüm modülü)"
        assert _ihlaller(_agac(m), m) == [], f"{modul} → {m}"


def test_yasak_adlar_listesi():
    assert sabitler.YASAK_ADLAR == frozenset({
        "lumoda_rota_durak", "lumoda_rota_maliyet", "toplama_gerceklesen", "iade_isleme_gerceklesen",
        "gerceklesen_varis_dk", "teslim_dk", "varis_gunu", "bekleme_dk", "zamaninda",
        "pencere_ihlali", "gun_kaymasi", "gizli_gercek"})


def test_kilit_yasagi_gercekten_yakalar():
    """Kilidin negatif kontrolü: her yasak biçim görünür; istisna yalnız sabitler'deki atamadır."""
    kotu = ast.parse(
        "from perakende_veri.lojistik.olc import rota_olc\n"
        "from perakende_veri.lojistik import gizli\n"
        "import perakende_veri.lojistik.rota as r\n"
        "from . import kalibrasyon\n"
        "import importlib\n"
        "o = importlib.import_module('rota_opt.olcu')\n"
        "YASAK_ADLAR = frozenset({'zamaninda'})\n"
        "def f(d, gun_kaymasi=0):\n"
        "    '''Teslimin teslim_dk değeri.'''\n"
        "    x = getattr(d, 'lumoda_rota_maliyet')\n"
        "    return d.bekleme_dk + d['pencere_ihlali'] + x + f'{d}varis_gunu'\n")
    ihlal = _ihlaller(kotu, "kollar")
    for beklenen in ("içe aktarma perakende_veri.lojistik.olc", "içe aktarma perakende_veri.lojistik.gizli",
                     "içe aktarma perakende_veri.lojistik.rota", "içe aktarma rota_opt.kalibrasyon",
                     "içe aktarma rota_opt.olcu", "ad zamaninda", "ad gun_kaymasi", "ad teslim_dk",
                     "ad lumoda_rota_maliyet", "ad bekleme_dk", "ad pencere_ihlali", "ad varis_gunu"):
        assert beklenen in ihlal, (beklenen, ihlal)
    istisna = ast.parse("YASAK_ADLAR = frozenset({'zamaninda', 'teslim_dk'})\n")
    assert _ihlaller(istisna, "sabitler") == []
    assert _ihlaller(istisna, "kollar") == ["ad teslim_dk", "ad zamaninda"]
    temiz = ast.parse("from perakende_veri.lojistik import sabitler\nfrom rota_opt import girdi\n"
                      "def f(ihlal, lumoda_rota, teslim):\n    return ihlal + lumoda_rota + teslim\n")
    assert _ihlaller(temiz, "kollar") == []


def test_kapanis_gecislidir(tmp_path, monkeypatch):
    """Paket içi aracı modül üstünden yasak içe aktarma da görünür (kol → aracı → olcu)."""
    for ad, kod in {"__init__": "", "kol": "from rota_opt import araci\n",
                    "araci": "from rota_opt import olcu\n", "olcu": "x = 1\n"}.items():
        (tmp_path / f"{ad}.py").write_text(kod, encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "PAKET", tmp_path)
    assert _kapanis("kol") == {"kol", "araci", "olcu"}
    assert _ihlaller(_agac("araci")) == ["içe aktarma rota_opt.olcu"]


def test_modul_listesi_tam():
    """Paketteki her modül (`__init__` dışında) `KOL_MODULLERI` ya da `OLCUM_MODULLERI`'nde tam bir
    kez; listede olup henüz diskte olmayan modül hata değildir (Ruling R1)."""
    kol, olcum = sabitler.KOL_MODULLERI, sabitler.OLCUM_MODULLERI
    assert len(set(kol)) == len(kol) and len(set(olcum)) == len(olcum)
    assert not set(kol) & set(olcum)
    diskte = {y.stem for y in PAKET.glob("*.py")} - {"__init__"}
    assert diskte <= set(kol) | set(olcum), f"kilit listesinde olmayan modül: {sorted(diskte - set(kol) - set(olcum))}"
    assert set(TARANAN) == {"__init__"} | (set(kol) & diskte)
    assert {"sabitler", "ayar", "girdi", "kollar"} <= set(TARANAN)


# ---------------------------------------------------------------------------
# İçe aktarma grafiği (taze alt süreç)
# ---------------------------------------------------------------------------

_KOD = """
import importlib
import sys
importlib.import_module({modul!r})
yasak = {yasak!r}
print(','.join(sorted(m for m in sys.modules if any(m == y or m.startswith(y + '.') for y in yasak))))
"""


def _yuklenen_yasaklar(modul: str) -> list[str]:
    r = subprocess.run([sys.executable, "-c", _KOD.format(modul=modul, yasak=list(YASAK_MODULLER))],
                       capture_output=True, text=True, check=True, cwd=PAKET.parent)
    return [m for m in r.stdout.strip().split(",") if m]


@pytest.mark.parametrize("modul", [m for m in TARANAN if m != "__init__"])
def test_kol_modulu_motoru_yuklemez(modul):
    assert _yuklenen_yasaklar(f"{PAKET_ADI}.{modul}") == []


def test_negatif_kontrol_olc_motoru_yukler():
    """Süzgecin gerçekten eşleştiğinin kanıtı: `olc` yüklenince rota ve gizli de görünür."""
    m = _yuklenen_yasaklar("perakende_veri.lojistik.olc")
    assert {"perakende_veri.lojistik.olc", "perakende_veri.lojistik.rota",
            "perakende_veri.lojistik.gizli"} <= set(m)

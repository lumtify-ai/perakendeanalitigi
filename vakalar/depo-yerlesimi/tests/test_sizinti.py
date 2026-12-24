"""Sızıntı kilidi (Global Constraints): yerleşim kuran modüller ölçümü ve gizli gerçeği görmez.

Yerleşim modülleri (`sabitler.YERLESIM_MODULLERI`):

- içe aktardıkları her şey izin listesindedir: `perakende_veri`'den yalnız `lojistik.sabitler` (yayımlanan kural
  sabitleri), `toplama_opt`'tan yalnız plan kuran taraf (onun kendi kilidiyle taranır), bu paketten yalnız öbür
  yerleşim modülleri. İzinli modül yalnız izinliyi aktarabildiğinden kural kendiliğinden geçişlidir;
- paket adları üstünden nokta zinciriyle de başka modüle uzanmazlar (`toplama_opt.olcu.olc`);
- dinamik içe aktarma (`importlib`, `import_module`, `__import__`) kullanmazlar;
- gizli gerçeğin ve iade tablolarının adını ad, öznitelik, argüman ya da metin olarak anmazlar;
  `toplama_gerceklesen` yalnız `arama`'dadır.

İkinci kilit çalışma anındadır: modül taze süreçte yüklenince motor `sys.modules`'da yoktur. Kilidin yakalamadıkları
(birleştirilerek kurulan dizge, `exec`, `sys.modules`) kod incelemesine kalır.
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

import yerlesim_opt
from toplama_opt import sabitler as ts
from yerlesim_opt import sabitler as s

PAKET = Path(yerlesim_opt.__file__).resolve().parent
PAKET_ADI = "yerlesim_opt"
# `oncelik` ve `gelis` yan vakanın listelerinde değildir ama onun testinde kol modülü olarak taranır
TOPLAMA_PLAN = ts.KOL_MODULLERI + ("oncelik", "gelis")
IZINLI = {"perakende_veri": ("perakende_veri.lojistik.sabitler",),
          "toplama_opt": tuple(f"toplama_opt.{m}" for m in TOPLAMA_PLAN),
          PAKET_ADI: tuple(f"{PAKET_ADI}.{m}" for m in s.YERLESIM_MODULLERI)}
YASAK_MODULLER = (*(f"perakende_veri.lojistik.{m}" for m in ("olc", "gizli", "rota", "toplama", "iade", "ag")),
                  *(f"toplama_opt.{m}" for m in (*ts.OLCUM_MODULLERI, "sonradan", "ayristir", "birlesim")),
                  *(f"{PAKET_ADI}.{m}" for m in s.OLCUM_MODULLERI))
DINAMIK = frozenset({"importlib", "import_module", "__import__"})
YASAK_AD = re.compile(r"gizli_gercek|GizliGercek|iade_\w*")
GERCEKLESEN, GERCEKLESEN_OKUR = "toplama_gerceklesen", "arama"

DISKTE = {y.stem for y in PAKET.glob("*.py")} - {"__init__"}
TARANAN = ("__init__", *(m for m in s.YERLESIM_MODULLERI if m in DISKTE))


def _taban(d: ast.ImportFrom) -> str:
    if d.level > 1:
        return ".."
    return ".".join([PAKET_ADI] * d.level + ([d.module] if d.module else []))


def _aktarilan(agac: ast.Module) -> tuple[set[str], dict[str, str]]:
    """İçe aktarılan tam adlar (`from a import b` için `a.b`) ve bağladıkları ad -> tam ad."""
    adlar, bag = set(), {}
    for d in ast.walk(agac):
        if isinstance(d, ast.Import):
            for a in d.names:
                adlar.add(a.name)
                bag[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(d, ast.ImportFrom):
            for a in d.names:
                tam = _taban(d) if a.name == "*" else f"{_taban(d)}.{a.name}"
                adlar.add(tam)
                bag[a.asname or a.name] = tam
    return adlar, bag


def _zincirler(agac: ast.Module, bag: dict[str, str]) -> set[str]:
    """Her en dış `ad.öz.öz…` zincirinin tam adı; kök ad içe aktarmayla bağlıysa."""
    ic = {id(d.value) for d in ast.walk(agac) if isinstance(d, ast.Attribute)}
    sonuc = set()
    for d in ast.walk(agac):
        if id(d) in ic or not isinstance(d, (ast.Attribute, ast.Name)):
            continue
        parca = []
        while isinstance(d, ast.Attribute):
            parca.append(d.attr)
            d = d.value
        if isinstance(d, ast.Name) and d.id in bag:
            sonuc.add(".".join([bag[d.id], *reversed(parca)]))
    return sonuc


def _sozcukler(agac: ast.Module) -> set[str]:
    """Kodda geçen bütün adlar ve dizgelerdeki (belgeler dahil) bütün sözcükler."""
    sonuc = set()
    for d in ast.walk(agac):
        for alan in ("id", "attr", "arg", "name", "asname", "module"):
            x = getattr(d, alan, None)
            if isinstance(x, str):
                sonuc |= set(re.findall(r"\w+", x))
        if isinstance(d, ast.Constant) and isinstance(d.value, str):
            sonuc |= set(re.findall(r"\w+", d.value))
    return sonuc


def _izinsiz(ad: str) -> bool:
    izin = IZINLI.get(ad.split(".")[0])
    return ad.startswith("..") or (izin is not None and not any(ad == i or ad.startswith(i + ".") for i in izin))


def _ihlaller(kod: str, modul: str) -> list[str]:
    agac = ast.parse(kod)
    adlar, bag = _aktarilan(agac)
    sozcuk = _sozcukler(agac)
    return sorted({f"içe aktarma {a}" for a in adlar if _izinsiz(a)}
                  | {f"zincir {z}" for z in _zincirler(agac, bag) if _izinsiz(z)}
                  | {f"dinamik {a}" for a in sozcuk & DINAMIK}
                  | {f"ad {a}" for a in sozcuk if YASAK_AD.fullmatch(a)}
                  | ({f"ad {GERCEKLESEN}"} & {f"ad {a}" for a in sozcuk if modul != GERCEKLESEN_OKUR}))


@pytest.mark.parametrize("modul", TARANAN)
def test_sizinti_kilidi(modul):
    assert _ihlaller((PAKET / f"{modul}.py").read_text(encoding="utf-8"), modul) == []


@pytest.mark.parametrize("kod, beklenen", [
    ("from perakende_veri.lojistik.olc import toplama_olc\n", "içe aktarma perakende_veri.lojistik.olc.toplama_olc"),
    ("from perakende_veri.lojistik import gizli\n", "içe aktarma perakende_veri.lojistik.gizli"),
    ("from perakende_veri import lojistik as L\nx = L.toplama.f\n", "zincir perakende_veri.lojistik.toplama.f"),
    ("import perakende_veri.lojistik.sabitler\nx = perakende_veri.lojistik.gizli.G\n", "zincir perakende_veri.lojistik.gizli.G"),
    ("from perakende_veri.lojistik.depo import yurume_m\n", "içe aktarma perakende_veri.lojistik.depo.yurume_m"),
    ("from toplama_opt.birlesim import DOLU_YALIN\n", "içe aktarma toplama_opt.birlesim.DOLU_YALIN"),
    ("from toplama_opt import girdi, olcu\n", "içe aktarma toplama_opt.olcu"),
    ("import toplama_opt.girdi\nx = toplama_opt.olcu.olc\n", "zincir toplama_opt.olcu.olc"),
    ("from . import parca\n", "içe aktarma yerlesim_opt.parca"),
    ("from .parca import olc_parca\n", "içe aktarma yerlesim_opt.parca.olc_parca"),
    ("from yerlesim_opt import *\n", "içe aktarma yerlesim_opt"),
    ("from .. import x\n", "içe aktarma ...x"),
    ("from importlib import import_module as im\n", "dinamik importlib"),
    ("m = getattr(b, '__import__')('numpy')\n", "dinamik __import__"),
    ("def f(d):\n    '''gizli_gercek okur.'''\n", "ad gizli_gercek"),
    ("x = veri.tablolar['iade_gelis']\n", "ad iade_gelis"),
    ("x = f'{p}/toplama_gerceklesen.parquet'\n", "ad toplama_gerceklesen"),
])
def test_kilit_yakalar(kod, beklenen):
    assert beklenen in _ihlaller(kod, "kollar")


def test_kilit_izinliyi_gecirir():
    kod = ("import numpy as np\nfrom perakende_veri.lojistik.sabitler import YERLESIM_ARALIK_BASLARI\n"
           "from perakende_veri.lojistik import sabitler as ls\nfrom toplama_opt import girdi, oncelik\n"
           "from toplama_opt.kollar import KOLLAR\nfrom . import dizilis, sabitler as s\nfrom .sabitler import KAL\n"
           "x = (np.ndarray, girdi.is_gunu, dizilis.ozet, s.KAL, ls.PENCERE, KOLLAR['K0'].planla)\n")
    assert _ihlaller(kod, "kollar") == []
    assert _ihlaller("x = 'toplama_gerceklesen'\n", "arama") == []


def test_modul_listesi_tam():
    """Paketteki her modül iki listeden tam birindedir; listede olup henüz yazılmamış modül hata değildir."""
    hepsi = s.YERLESIM_MODULLERI + s.OLCUM_MODULLERI
    assert len(set(hepsi)) == len(hepsi)
    assert DISKTE <= set(hepsi), f"kilit listesinde olmayan modül: {sorted(DISKTE - set(hepsi))}"
    assert {"sabitler", "dizilis"} <= set(TARANAN)


# --- Çalışma anı: taze süreçte yüklenen modüller ---------------------------------------
_KOD = """
import importlib, sys
importlib.import_module({modul!r})
print(','.join(sorted(set(sys.modules) & set({yasak!r}))))
"""


def _yuklenen_yasaklar(modul: str) -> list[str]:
    r = subprocess.run([sys.executable, "-c", _KOD.format(modul=modul, yasak=YASAK_MODULLER)],
                       capture_output=True, text=True, check=True, cwd=PAKET.parent)
    return [m for m in r.stdout.strip().split(",") if m]


@pytest.mark.parametrize("modul", TARANAN[1:])
def test_yerlesim_modulu_motoru_yuklemez(modul):
    assert _yuklenen_yasaklar(f"{PAKET_ADI}.{modul}") == []


def test_negatif_kontrol_parca_motoru_yukler():
    """Süzgecin gerçekten eşleştiğinin kanıtı."""
    m = _yuklenen_yasaklar(f"{PAKET_ADI}.parca")
    assert {"perakende_veri.lojistik.gizli", "perakende_veri.lojistik.toplama", "toplama_opt.olcu", f"{PAKET_ADI}.parca"} <= set(m)

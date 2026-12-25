"""Sızıntı kilidi: karar veren modüller (taşıma kuralı, atama) yalnız o sabah bilineni kullanır.

Ölçümü, gizli gerçeği ve Lumoda'nın gerçekleşen kaydını içe aktaramaz, adlarını ad, öznitelik ya da metin olarak
anamazlar. Taşıma kuralı motorun plan kurucusunu (`rota`) ve onu çağıran modülü (`ag`) içe aktarmak zorundadır; o modüllerden
yalnız `IZINLI_ZINCIR`'dekileri kullanabilir. Paketin kendi modüllerinden de yalnız `IZINLI_PAKET`'tekileri içe aktarabilirler;
yoksa ölçen ya da satışı koşan bir modülü (`olcu`, `satis`, `gecikme`, `pazartesi`) dolaylı olarak okurlardı. Kilidin
yakalamadıkları (birleştirilerek kurulan dizge, `exec`) kod incelemesine kalır.
"""

import ast
import re
from pathlib import Path

import pytest

import ag_opt

PAKET = Path(ag_opt.__file__).resolve().parent
KILITLI = ("tasima", "atama")
YASAK_AD = re.compile(r"\w*gizli\w*|GizliGercek|\w*_olc|\w+_olc_cekirdek|yollarda_olc|\w+_gerceklesen|gerceklesen\w*"
                      r"|lumoda_rota_(durak|maliyet)|olc|olcu|importlib|import_module|__import__", re.IGNORECASE)
IZINLI_ZINCIR = {"rota": {"lumoda_rota_plani", "surus_suresi", "PARSIYEL"},
                 "ag": {"lumoda_rota_plani", "varsayilan_atama", "tesis_dugumu", "GEBZE", "AKTARMA", "ANA_HAT_ARACI"}}
IZINLI_PAKET = {"tasima": set(), "atama": {"tasima"}}


def _ihlaller(kod: str) -> list[str]:
    agac, sonuc, motor = ast.parse(kod), set(), {}
    for d in ast.walk(agac):
        if isinstance(d, ast.ImportFrom):
            for a in d.names:
                if a.name in IZINLI_ZINCIR:
                    motor[a.asname or a.name] = a.name
                kaynak = (d.module or "").split(".")[-1]
                if a.name == "*" or (kaynak in IZINLI_ZINCIR and a.name not in IZINLI_ZINCIR[kaynak]):
                    sonuc.add(f"{kaynak}.{a.name}")
        elif isinstance(d, ast.Import):
            sonuc |= {a.name for a in d.names if a.name.startswith("perakende_veri")}  # yalnız `from … import`
    for d in ast.walk(agac):
        if isinstance(d, ast.Attribute) and isinstance(d.value, ast.Name) and d.value.id in motor:
            ad = motor[d.value.id]
            if d.attr not in IZINLI_ZINCIR[ad]:
                sonuc.add(f"{ad}.{d.attr}")
        metin = [getattr(d, alan, None) for alan in ("id", "attr", "arg", "name", "asname", "module")]
        if isinstance(d, ast.Constant):
            metin.append(d.value)
        for m in metin:
            if isinstance(m, str):
                sonuc |= {w for w in re.findall(r"\w+", m) if YASAK_AD.fullmatch(w)}
    return sorted(sonuc)


def _paket_ici(kod: str) -> set[str]:
    """Kodun içe aktardığı `ag_opt` modülleri, göreli ya da tam adla; paketin kendisi `ag_opt`."""
    sonuc = set()
    for d in ast.walk(ast.parse(kod)):
        if isinstance(d, ast.Import):
            tam = [a.name for a in d.names]
        elif isinstance(d, ast.ImportFrom):
            taban = ".".join(x for x in ("ag_opt" if d.level else "", d.module or "") if x)
            tam = [f"{taban}.{a.name}" for a in d.names] if taban == "ag_opt" else [taban]
        else:
            continue
        sonuc |= {ad.split(".")[1] if "." in ad else ad for ad in tam if ad.split(".")[0] == "ag_opt"}
    return sonuc


@pytest.mark.parametrize("modul", KILITLI)
def test_paket_ici_kilidi(modul):
    assert _paket_ici((PAKET / f"{modul}.py").read_text(encoding="utf-8")) <= IZINLI_PAKET[modul]


@pytest.mark.parametrize("kod, beklenen", [
    ("from . import satis, tasima\n", {"satis", "tasima"}),
    ("from .gecikme import gecikmeli\n", {"gecikme"}),
    ("from ag_opt import satis as x\n", {"satis"}),
    ("from ag_opt.pazartesi import plan\n", {"pazartesi"}),
    ("import ag_opt.satis\n", {"satis"}),
    ("def f():\n    from . import girdi\n", {"girdi"}),
    ("import ag_opt\n", {"ag_opt"}),
    ("import numpy as np\nfrom perakende_veri.lojistik import ag\n", set()),
])
def test_paket_ici_kilidi_yakalar(kod, beklenen):
    assert _paket_ici(kod) == beklenen


@pytest.mark.parametrize("modul", KILITLI)
def test_sizinti_kilidi(modul):
    assert _ihlaller((PAKET / f"{modul}.py").read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("kod, beklenen", [
    ("from perakende_veri.lojistik.olc import ag_olc\n", "ag_olc"),
    ("from perakende_veri.lojistik import gizli\n", "gizli"),
    ("from perakende_veri.lojistik.rota import rota_olc_cekirdek\n", "rota_olc_cekirdek"),
    ("from perakende_veri.lojistik import rota as r\nx = r._cizelge\n", "rota._cizelge"),
    ("from perakende_veri.lojistik.rota import _cizelge\n", "rota._cizelge"),
    ("import perakende_veri.lojistik.sabitler\n", "perakende_veri.lojistik.sabitler"),
    ("from . import olcu\n", "olcu"),
    ("x = veri.tablolar['lumoda_rota_maliyet']\n", "lumoda_rota_maliyet"),
    ("x = d.gerceklesen_varis_dk\n", "gerceklesen_varis_dk"),
    ("def f():\n    '''gizli_gercek okur.'''\n", "gizli_gercek"),
    ("m = __import__('numpy')\n", "__import__"),
])
def test_kilit_yakalar(kod, beklenen):
    assert beklenen in _ihlaller(kod)


def test_kilit_izinliyi_gecirir():
    assert _ihlaller("from perakende_veri.lojistik import ag, rota\nfrom perakende_veri.lojistik.tasima import parsiyel_tl\n"
                     "x = (rota.surus_suresi, ag.GEBZE, veri.tablolar['mesafe'])\n") == []

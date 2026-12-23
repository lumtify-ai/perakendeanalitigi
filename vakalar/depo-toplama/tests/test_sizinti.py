"""Sızıntı kilidi (Global Constraints): kollar yalnız `KolGirdisi`'ni görür.

Kol modülleri (`sabitler.KOL_MODULLERI`) şunları yapmaz:

- ölçüm motorunu ve gizli gerçeği içe aktarmak: `perakende_veri.lojistik.{olc, gizli, rota,
  toplama, iade, ag}` ya da bu paketin ölçüm tarafını (`sabitler.OLCUM_MODULLERI`).
  `perakende_veri`'den yalnız `perakende_veri.lojistik.sabitler` (yayımlanan kural sabitleri)
  içe aktarılır; paketin kendisi (`from perakende_veri import lojistik`) de yasaktır;
- bu modüllere nokta zinciriyle uzanmak: çalışma anında koşucu `olc`, `toplama` ve `gizli`'yi
  yüklemiştir, `perakende_veri.lojistik.gizli.GizliGercek` izinli bir içe aktarmadan da çözülür.
  Her en dış zincir, kök adın içe aktarma takma adı çözülerek tam adıyla sınanır;
- dinamik içe aktarmak: `importlib`, `import_module` ve `__import__` hangi biçimde olursa olsun
  (içe aktarma, takma ad, öznitelik, metin) yasaktır. Hedefin sabit dizge olup olmadığına bakılmaz;
- `sabitler.YASAK_ADLAR`'ı ad, öznitelik, argüman, anahtar sözcük ya da metin olarak kullanmak.
  Metin taraması dizgedeki her sözcüğe bakar: `df["mesai_disi"]` de, belgedeki tek sözcük de
  yakalanır. Tek istisna `sabitler.py`'deki `YASAK_ADLAR = ...` atamasının kendisidir.

Üç kilit: (1) AST içe aktarma taraması, paket içinde geçişli (kol modülü paketten bir modülü içe
aktarırsa onun içe aktardıkları da taranır); (2) AST ad ve nokta zinciri taraması; (3) taze alt süreçte içe aktarma
grafiği: kol modülü yüklenince yasak motor modülü `sys.modules`'da yoktur (negatif kontrollü).

`__init__` her kol modülüyle yüklenir: kol kurallarıyla taranır, iki listenin dışındadır. Paketteki
her öbür modül iki listeden tam birindedir; listede olup henüz yazılmamış modül hata değildir.

Tarayıcının yakalamadıkları (kod incelemesine kalır): sabit olmayan dizgeyle `getattr`, `exec` /
`eval`, birleştirilerek kurulan dizgeler (`"mesai_" + "disi"`),
`sys.modules[...]` üstünden modül almak, içe aktarılmamış bir nesnenin özniteliği olarak motoru
taşımak (örneğin argümanla gelen bir modül nesnesi).
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

import toplama_opt
from toplama_opt import sabitler

PAKET = Path(toplama_opt.__file__).resolve().parent
PAKET_ADI = "toplama_opt"
YASAK_MOTOR = tuple(f"perakende_veri.lojistik.{m}" for m in ("olc", "gizli", "rota", "toplama", "iade", "ag"))
YASAK_MODULLER = YASAK_MOTOR + tuple(f"{PAKET_ADI}.{m}" for m in sabitler.OLCUM_MODULLERI)
# perakende_veri'den kol modülüne açık tek modül: yayımlanan kural sabitleri
SERBEST_MOTOR = "perakende_veri.lojistik.sabitler"
ISTISNA_ATAMA = ("sabitler", "YASAK_ADLAR")
DINAMIK_ADLAR = frozenset({"importlib", "import_module", "__import__"})


def _var(m: str) -> bool:
    return (PAKET / f"{m}.py").is_file()


# Uzun koşudan sonra eklenen modüller. `sabitler`'in listelerine yazılsalar kol anahtarı değişir, saklanan bütün planlar
# eskirdi; kilit onları burada, aynı kurallarla tarar.
EK_KOL, EK_OLCUM = ("oncelik", "gelis"), ("sonradan", "ayristir", "birlesim")
KOL, OLCUM = sabitler.KOL_MODULLERI + EK_KOL, sabitler.OLCUM_MODULLERI + EK_OLCUM
YASAK_MODULLER += tuple(f"{PAKET_ADI}.{m}" for m in EK_OLCUM)
TARANAN = ("__init__",) + tuple(m for m in KOL if _var(m))


# ---------------------------------------------------------------------------
# AST yardımcıları
# ---------------------------------------------------------------------------


def _ice_aktarimlar(agac: ast.Module) -> set[str]:
    """Yazılı bütün içe aktarma adları: `from m import a` hem `m`'yi hem `m.a`'yı verir; göreli
    adlar paket altına çözülür. Dinamik içe aktarma ayrıca, bütünüyle yasaktır (`_dinamik`)."""
    adlar: set[str] = set()
    for d in ast.walk(agac):
        if isinstance(d, ast.Import):
            adlar |= {a.name for a in d.names}
        elif isinstance(d, ast.ImportFrom):
            taban = (".".join([PAKET_ADI] + ([d.module] if d.module else [])) if d.level
                     else d.module or "")
            adlar.add(taban)
            adlar |= {f"{taban}.{a.name}" for a in d.names}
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
            adlar |= set(re.findall(r"\w+", d.value))        # df["bitis_dk"], belgedeki sözcük
    return adlar


def _dinamik(agac: ast.Module, modul: str = "") -> set[str]:
    """Kullanılan dinamik içe aktarma adları: okunan adlar ve içe aktarma yollarının her parçası
    (takma adla alınan `importlib`, `importlib.util` da görünür)."""
    parca = {p for ad in _ice_aktarimlar(agac) for p in ad.split(".")}
    return (_okunan_adlar(agac, modul) | parca) & DINAMIK_ADLAR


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


def _altinda(ad: str, kok: str) -> bool:
    return ad == kok or ad.startswith(kok + ".")


def _yasakli(ad: str) -> bool:
    return any(_altinda(ad, y) for y in YASAK_MODULLER)


def _izinsiz(ad: str) -> bool:
    """Kol modülüne yasak modül ya da zincir adı: yasak listesi, ya da `perakende_veri` altında
    `perakende_veri.lojistik.sabitler` dışındaki her şey (paketin kendisi dahil)."""
    return _yasakli(ad) or (_altinda(ad, "perakende_veri") and not _altinda(ad, SERBEST_MOTOR))


def _baglamalar(agac: ast.Module) -> dict[str, str]:
    """İçe aktarmanın bağladığı ad -> tam ad. `import a.b.c` `a`'yı, `import a.b as x` `x`'i,
    `from a import b as y` `y`'yi (`a.b`) bağlar; göreli adlar paket altına çözülür."""
    b: dict[str, str] = {}
    for d in ast.walk(agac):
        if isinstance(d, ast.Import):
            for a in d.names:
                if a.asname:
                    b[a.asname] = a.name
                else:
                    kok = a.name.split(".")[0]
                    b[kok] = kok
        elif isinstance(d, ast.ImportFrom) and d.level <= 1:
            taban = (".".join([PAKET_ADI] + ([d.module] if d.module else [])) if d.level
                     else d.module or "")
            b |= {a.asname or a.name: f"{taban}.{a.name}" for a in d.names if a.name != "*"}
    return b


def _bagli_moduller(agac: ast.Module) -> set[str]:
    """İçe aktarılan tam adlar: `import a.b.c` için `a.b.c`, `from a import b` için `a.b`
    (kök bağlama `a` modülün kendisi değildir; zinciri `_zincirler` sınar)."""
    adlar: set[str] = set()
    for d in ast.walk(agac):
        if isinstance(d, ast.Import):
            adlar |= {a.name for a in d.names}
        elif isinstance(d, ast.ImportFrom) and d.level <= 1:
            taban = (".".join([PAKET_ADI] + ([d.module] if d.module else [])) if d.level
                     else d.module or "")
            adlar |= {f"{taban}.{a.name}" if a.name != "*" else taban for a in d.names}
    return adlar


def _zincirler(agac: ast.Module) -> set[str]:
    """Her en dış `ad.öz.öz…` zincirinin (ya da tek başına adın) tam adı; kök ad içe aktarmayla
    bağlıysa takma ad çözülür. `perakende_veri.lojistik.gizli.GizliGercek` gibi."""
    baglama = _baglamalar(agac)
    ic = {id(d.value) for d in ast.walk(agac) if isinstance(d, ast.Attribute)}
    sonuc: set[str] = set()
    for d in ast.walk(agac):
        if id(d) in ic or not isinstance(d, (ast.Attribute, ast.Name)):
            continue
        parca, x = [], d
        while isinstance(x, ast.Attribute):
            parca.append(x.attr)
            x = x.value
        if isinstance(x, ast.Name) and x.id in baglama:
            sonuc.add(".".join([baglama[x.id], *reversed(parca)]))
    return sonuc


def _ihlaller(agac: ast.Module, modul: str = "") -> list[str]:
    ice = {f"içe aktarma {a}" for a in _ice_aktarimlar(agac) if _yasakli(a)}
    ice |= {f"içe aktarma {a}" for a in _bagli_moduller(agac) if _izinsiz(a)}
    if any(isinstance(d, ast.ImportFrom) and d.level > 1 for d in ast.walk(agac)):
        ice.add("içe aktarma göreli üst paket (..)")
    zincir = {f"zincir {z}" for z in _zincirler(agac) if _izinsiz(z)}
    dinamik = {f"dinamik {a}" for a in _dinamik(agac, modul)}
    ad = {f"ad {a}" for a in _okunan_adlar(agac, modul) & sabitler.YASAK_ADLAR}
    return sorted(ice) + sorted(zincir) + sorted(dinamik) + sorted(ad)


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
    """Gerçekleşen tablolar, `toplama_gerceklesen`'in ve ölçümün yalnız sonuçta olan sütunları.
    Listedeki her sütun gerçekten plan tablolarının dışındadır."""
    assert sabitler.YASAK_ADLAR == frozenset({
        "toplama_gerceklesen", "iade_gelis", "iade_isleme_gerceklesen", "gizli_gercek",
        "yurume_m", "mesai_disi", "aktif_toplayici", "bitis_dk", "kesimi_kacirdi",
        "toplayici_saat", "kesimi_kacan_magaza", "kesimi_kacan_online"})


def test_kilit_yasagi_gercekten_yakalar():
    """Kilidin negatif kontrolü: her yasak biçim görünür; istisna yalnız sabitler'deki atamadır."""
    kotu = ast.parse(
        "from perakende_veri.lojistik.olc import toplama_olc\n"
        "from perakende_veri.lojistik import gizli\n"
        "import perakende_veri.lojistik.toplama as t\n"
        "from . import kalibrasyon\n"
        "import importlib\n"
        "o = importlib.import_module(ad)\n"
        "YASAK_ADLAR = frozenset({'mesai_disi'})\n"
        "def f(d, kesimi_kacirdi=0):\n"
        "    '''Emrin bitis_dk değeri.'''\n"
        "    x = getattr(d, 'toplama_gerceklesen')\n"
        "    return d.yurume_m + d['aktif_toplayici'] + x + f'{d}toplayici_saat'\n")
    ihlal = _ihlaller(kotu, "kollar")
    for beklenen in ("içe aktarma perakende_veri.lojistik.olc", "içe aktarma perakende_veri.lojistik.gizli",
                     "içe aktarma perakende_veri.lojistik.toplama", "içe aktarma toplama_opt.kalibrasyon",
                     "dinamik import_module", "dinamik importlib", "ad mesai_disi", "ad kesimi_kacirdi", "ad bitis_dk",
                     "ad toplama_gerceklesen", "ad yurume_m", "ad aktif_toplayici", "ad toplayici_saat"):
        assert beklenen in ihlal, (beklenen, ihlal)
    istisna = ast.parse("YASAK_ADLAR = frozenset({'mesai_disi', 'bitis_dk'})\n")
    assert _ihlaller(istisna, "sabitler") == []
    assert _ihlaller(istisna, "kollar") == ["ad bitis_dk", "ad mesai_disi"]
    temiz = ast.parse("from perakende_veri.lojistik import sabitler\nfrom toplama_opt import girdi\n"
                      "def f(toplama, bas_dk, toplayici):\n    return toplama + bas_dk + toplayici\n")
    assert _ihlaller(temiz, "kollar") == []


def test_kilit_nokta_zincirini_yakalar():
    """İzinli bir içe aktarmadan nokta zinciriyle motora uzanmak da görünür.

    Çalışma anında koşucu `olc`, `toplama` ve `gizli`'yi zaten yüklemiştir; paket özniteliği olarak
    erişilebilirler. Bu yüzden zincir içe aktarmadan bağımsız sınanır: her zincir, takma adlar
    tam modül adına çözülerek yeniden kurulur."""
    def ihlal(kod: str) -> list[str]:
        return _ihlaller(ast.parse(kod), "kollar")

    # 1. izinli içe aktarma, kök paket adı üstünden zincir
    i = ihlal("import perakende_veri.lojistik.sabitler\n"
              "g = perakende_veri.lojistik.gizli.GizliGercek(0, 2027)\n")
    assert "zincir perakende_veri.lojistik.gizli.GizliGercek" in i, i
    # 2. paketi adla içe aktarma: içe aktarmanın kendisi ve zincir
    i = ihlal("from perakende_veri import lojistik\nv = lojistik.olc.LojistikVeri.oku()\n")
    assert "içe aktarma perakende_veri.lojistik" in i, i
    assert "zincir perakende_veri.lojistik.olc.LojistikVeri.oku" in i, i
    # takma adla
    i = ihlal("from perakende_veri import lojistik as L\nf = L.toplama.toplama_olc_cekirdek\n")
    assert "zincir perakende_veri.lojistik.toplama.toplama_olc_cekirdek" in i, i
    i = ihlal("import perakende_veri.lojistik as L\nf = L.toplama\n")
    assert "içe aktarma perakende_veri.lojistik" in i and "zincir perakende_veri.lojistik.toplama" in i, i
    # zincirsiz kaçış: paketi değişkene ya da getattr'a vermek
    i = ihlal("import perakende_veri.lojistik.sabitler\nx = getattr(perakende_veri.lojistik, 'ag')\n")
    assert "zincir perakende_veri.lojistik" in i, i
    # paketin ölçüm tarafı da zincirle
    i = ihlal("import toplama_opt\nx = toplama_opt.olcu.olc\n")
    assert "zincir toplama_opt.olcu.olc" in i, i
    # perakende_veri'den yalnız lojistik.sabitler: başka modül (depo) ve göreli üst paket yasak
    assert "içe aktarma perakende_veri.lojistik.depo" in ihlal("from perakende_veri.lojistik import depo\n")
    assert "içe aktarma perakende_veri.v4" in ihlal("import perakende_veri.v4\n")
    assert "içe aktarma göreli üst paket (..)" in ihlal("from .. import x\n")
    # izinli biçimler temiz kalır
    for temiz in ("import perakende_veri.lojistik.sabitler as S\nx = S.LOJ_TOHUM\n",
                  "import perakende_veri.lojistik.sabitler\nx = perakende_veri.lojistik.sabitler.LOJ_TOHUM\n",
                  "from perakende_veri.lojistik import sabitler\nx = sabitler.ARABA_HACMI_DM3\n",
                  "from perakende_veri.lojistik.sabitler import ARABA_HACMI_DM3\n",
                  "from . import girdi\nimport pandas as pd\nx = girdi.KolGirdisi\ny = pd.DataFrame.toplama\n"):
        assert ihlal(temiz) == [], temiz


@pytest.mark.parametrize("kod, beklenen", [
    ("import importlib\nm = importlib.import_module('perakende_veri.lojistik')\n", {"importlib", "import_module"}),
    ("m = import_module('perakende_veri.lojistik.tablolar')\n", {"import_module"}),
    ("from importlib import import_module as im\nm = im('perakende_veri.' + 'lojistik.olc')\n",
     {"importlib", "import_module"}),
    ("import importlib as il\nm = getattr(il, ad)\n", {"importlib"}),
    ("import importlib.util\n", {"importlib"}),
    ("m = __import__('perakende_veri.lojistik.gizli')\n", {"__import__"}),
    ("m = getattr(b, '__import__')('numpy')\n", {"__import__"}),
])
def test_dinamik_ice_aktarma_yasak(kod, beklenen):
    """Dinamik içe aktarma hedefi ne olursa olsun yasaktır; takma ad onu gizlemez."""
    assert {i for i in _ihlaller(ast.parse(kod), "kollar") if i.startswith("dinamik ")} == {
        f"dinamik {a}" for a in beklenen}


def test_kapanis_gecislidir(tmp_path, monkeypatch):
    """Paket içi aracı modül üstünden yasak içe aktarma da görünür (kol → aracı → olcu)."""
    for ad, kod in {"__init__": "", "kol": "from toplama_opt import araci\n",
                    "araci": "from toplama_opt import olcu\n", "olcu": "x = 1\n"}.items():
        (tmp_path / f"{ad}.py").write_text(kod, encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "PAKET", tmp_path)
    assert _kapanis("kol") == {"kol", "araci", "olcu"}
    assert _ihlaller(_agac("araci")) == ["içe aktarma toplama_opt.olcu"]


def test_modul_listesi_tam():
    """Paketteki her modül (`__init__` dışında) `KOL` ya da `OLCUM`'da (sabitlerin listeleri ve ekleri) tam bir
    kez; listede olup henüz diskte olmayan modül hata değildir."""
    kol, olcum = KOL, OLCUM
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
    """Süzgecin gerçekten eşleştiğinin kanıtı: `olc` yüklenince toplama ve gizli de görünür."""
    m = _yuklenen_yasaklar("perakende_veri.lojistik.olc")
    assert {"perakende_veri.lojistik.olc", "perakende_veri.lojistik.toplama",
            "perakende_veri.lojistik.gizli"} <= set(m)

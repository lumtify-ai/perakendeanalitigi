"""Koşular: kol × tıklama akışı, `cikti/kosular/`.

    python -m urun_siralama.kosu            # eksik olan her şey
    python -m urun_siralama.kosu duzeltilmis kesif
"""

from __future__ import annotations

import os
import sys
import time

import numpy as np

from . import veri, yontemler as y
from .hakem import Kahin
from .motor import Kayit, dogrula, dunya
from .oyun import oyna
from .sabitler import AKISLAR, BAS, CIKTI, GECMIS_BAS, KOLLAR, SON
from .sira import egri

KOSULAR = CIKTI / "kosular"


def hazirla(denetle: bool = True) -> dict:
    """Dünya, künye, beden stoğu, geçmiş kayıttan öğrenilen sıra payı ve ortak geçmiş (yayımlanan kayıt)."""
    dn = dunya()
    k = veri.liste_kaydi(GECMIS_BAS, veri.tarih(veri.gun(BAS) - 1))
    h = {"dn": dn, "u": veri.urunler(dn.option_id), "dolu": veri.dolu_beden(dn.option_id, dn.son + 1), "kayit": k, "egri": egri(k)}
    if denetle and not os.environ.get("SIRALAMA_DENEME"):
        h["denetim"] = dogrula(dn, k, int(k.gun.max()))
    return h


def gecmis(h: dict) -> Kayit:
    dn, k = h["dn"], h["kayit"][h["kayit"].listede]
    out = Kayit.bos(dn.son + 1, dn.hz.O, dn.hz.satin, h["egri"])
    i = {x: j for j, x in enumerate(dn.option_id)}
    d, o = k.gun.to_numpy(), k.option_id.map(i).to_numpy()
    np.add.at(out.tik, (d, o), k.tiklama.to_numpy())
    np.add.at(out.gos, (d, o), k.gosterim.to_numpy())
    np.add.at(out.etkin, (d, o), k.gosterim.to_numpy() * h["egri"][k.sira.to_numpy() - 1])
    return out


def yontem(kol: str, h: dict, akis: int):
    u, dolu = h["u"], h["dolu"]
    return {
        "lumoda": lambda: None,
        "rastgele": lambda: y.Rastgele(akis),
        "tiklama": lambda: y.Tiklama(),
        "oran": lambda: y.Oran(),
        "duzeltilmis": lambda: y.Duzeltilmis(u),
        "kesif": lambda: y.Kesif(u, tohum=akis),
        "agac": lambda: y.Duzeltilmis(u, y.Agac(u)),
        "yer_ayir": lambda: y.YerAyir(),
        "lumoda_bedenli": lambda: y.LumodaBedenli(dolu),
        "duzeltilmis_bedenli": lambda: y.BedenliX(y.Duzeltilmis(u), dolu),
        "fermuar": lambda: y.Fermuar(u),
        "fermuar_tiklama": lambda: y.FermuarTiklama(),
        "fermuar_bedenli": lambda: y.FermuarBedenli(u, dolu),
        "carpim": lambda: y.Carpim(u),
        "kahin": lambda: Kahin(h["dn"]),
        "kahin_bedenli": lambda: Kahin(h["dn"], dolu),
    }[kol]()


def kos(kol: str, akis: int, h: dict) -> None:
    dn = h["dn"]
    a, b = veri.gun(BAS), veri.gun(SON)
    s = oyna(dn, yontem(kol, h, akis), a, b, gecmis(h), h["dolu"], dn.tohum + akis, sira_tut=akis == 0)
    KOSULAR.mkdir(parents=True, exist_ok=True)
    cik = {x: getattr(s, x)[a:b + 1] for x in ("beklenen", "bedenli", "agirlik", "tik_option", "gerceklesen", "satis_sira")}
    if s.sira:
        cik["sira"] = np.concatenate([np.stack([np.full(len(v[0]), d), *v]).astype(np.int32) for d, v in s.sira.items()], axis=1)
    gecici = KOSULAR / f"{kol}_{akis}.gecici.npz"
    np.savez_compressed(gecici, **cik)
    os.replace(gecici, KOSULAR / f"{kol}_{akis}.npz")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    kollar = sys.argv[1:] or KOLLAR
    is_ = [(k, a) for a in range(AKISLAR) for k in kollar if not (KOSULAR / f"{k}_{a}.npz").exists()]
    if not is_:
        return
    h = hazirla()
    print("motor yayımlanan kaydı yeniden üretti:", h.get("denetim"), flush=True)
    for k, a in is_:
        t = time.perf_counter()
        kos(k, a, h)
        print(f"{k:22s} akış {a} {time.perf_counter() - t:5.0f} sn", flush=True)


if __name__ == "__main__":
    main()

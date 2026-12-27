"""Izgara: olay × kol × yol koşuları ve ölçüsü.

    python -m acma_kapama.oyun kos --yol 0 --yol 1 [--blok ana|duyarlilik] [--olay M077] [--kol kes]
    python -m acma_kapama.oyun olc                    # önbellekten cikti/sonuc.json (koşmaz)
"""

import argparse
import json
import time
from functools import partial
from pathlib import Path

from perakende_veri.v4.politika import lumoda_kapanis

from acma_kapama import olcutler
from acma_kapama import sabitler as sb
from acma_kapama import simulasyon as sim
from acma_kapama.acilis import BenzerDepo, Kural, Opt, Rezerv
from acma_kapama.doluluk import DoluluklaSinirli
from acma_kapama.kapanis import Dagit, DagitOpt, Replenishment
from acma_kapama.kontrol import DegerliAcilis, DegerliDagit, SezonlukKural
from acma_kapama.teslim import Teslim

CIKTI = Path(__file__).resolve().parents[1] / "cikti"
SONUC = CIKTI / "sonuc.json"
MANSET = {"acilis": "kural", "kapanis": "azalt_dagit"}
ACILIS_KOLLARI = ("benzer_depo", "rezerv", "kural", "sezonluk_kural", "degerli_kural", "sinirli_56", "sinirli_deger", "opt")
SEZON_BASI_KOLLARI = ("rezerv", "kural")
KAPANIS_KOLLARI = ("kes", "azalt", "dagit", "azalt_dagit", "azalt_degerli", "azalt_opt")


def yuvalar(w, olay: sb.Olay, kol: str) -> dict:
    m = sim.magaza_indisi(w, olay.magaza)
    if olay.tur == "acilis":
        if kol == "rezerv":
            r = Rezerv(m, sim.karar_gunu(w, olay))
            return {"acilis": r, "replenishment": r.replenishment}
        if kol.startswith("kural_"):
            _, tur, deger = kol.split("_")
            return {"acilis": Teslim(Kural(**{{"ufuk": "ufuk", "rota": "rota_esigi"}[tur]: int(deger)}))}
        if kol == "benzer_depo":
            return {"acilis": BenzerDepo()}
        return {"acilis": Teslim({"kural": Kural, "opt": Opt, "sezonluk_kural": SezonlukKural,
                           "degerli_kural": DegerliAcilis,
                           "sinirli_56": partial(DoluluklaSinirli, sb.UFUK),
                           "sinirli_deger": partial(DoluluklaSinirli, sb.DEVAMLI_UFUK)}[kol]())}
    azalt = {"replenishment": Replenishment("azalt", m)}
    if kol.startswith("azalt_dagit_"):
        _, _, tur, deger = kol.split("_")
        return {**azalt, "kapanis": Dagit(**{{"ufuk": "ufuk", "rota": "rota_esigi"}[tur]: int(deger)})}
    return {"kes": {"replenishment": Replenishment("kes", m), "kapanis": lumoda_kapanis},
            "azalt": {**azalt, "kapanis": lumoda_kapanis},
            "dagit": {"kapanis": Dagit()},
            "azalt_dagit": {**azalt, "kapanis": Dagit()},
            "azalt_degerli": {**azalt, "kapanis": DegerliDagit()},
            "azalt_opt": {**azalt, "kapanis": DagitOpt()}}[kol]


def kollar(olay: sb.Olay, blok: str) -> list[str]:
    if blok == "ana":
        if olay.tur == "kapanis":
            return list(KAPANIS_KOLLARI)
        return list(ACILIS_KOLLARI if olay.sezon_ortasi else SEZON_BASI_KOLLARI)
    on = MANSET[olay.tur]
    if not olay.sezon_ortasi:
        return []
    return ([f"{on}_ufuk_{u}" for u in sb.UFUKLAR if u != sb.UFUK]
            + [f"{on}_rota_{r}" for r in sb.ROTA_ESIKLERI if r != sb.ROTA_ESIGI])


def izgara(yollar, bloklar, olaylar=None, secili=None) -> list[tuple]:
    return [(y, o, k) for y in yollar for b in bloklar if b == "ana" or y == 0
            for o in sb.OLAYLAR.values() if olaylar is None or o.magaza in olaylar
            for k in kollar(o, b) if secili is None or k in secili]


def kos(isler) -> list[dict]:
    w, t, sonuc = sim.dunya(), None, []
    for y, olay, ad in isler:
        if t is None or t.yol != y:
            t = None
            t = sim.taban(y)
        t0 = time.perf_counter()
        r = olcutler.olc(t, sim.kol(t, olay, ad, yuvalar(w, olay, ad)), w, olay)
        sonuc.append(r)
        print(f"y{y} {olay.magaza} {ad:<20} net {r['net_orta'] / 1e3:9.1f} b TL | sezonluk {r['d_sez_ciro'] / 1e3:9.1f} | "
              f"devamlı kâr {r['d_dev_kar'] / 1e3:9.1f} | taşıma {r['d_tasima_orta'] / 1e3:8.1f} | "
              f"{time.perf_counter() - t0:5.0f} sn", flush=True)
    return sonuc


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("is_", choices=("kos", "olc"))
    p.add_argument("--yol", type=int, action="append")
    p.add_argument("--blok", action="append", choices=("ana", "duyarlilik"))
    p.add_argument("--olay", action="append")
    p.add_argument("--kol", action="append")
    p.add_argument("--var", action="store_true", help="olc: yalnız önbellekte olan koşular (ara bakış)")
    a = p.parse_args()
    if a.is_ == "kos":
        kos(izgara(a.yol or sb.YOLLAR, a.blok or ("ana", "duyarlilik"), a.olay, a.kol))
        return
    isler = izgara(sb.YOLLAR, ("ana", "duyarlilik"))
    if a.var:
        isler = [(y, o, k) for y, o, k in isler if any(sim.KOSULAR.glob(f"{o.magaza}_{k}_y{y}_*"))]
    sonuc = kos(isler)
    (SONUC.with_name("ara.json") if a.var else SONUC).write_text(json.dumps({"kod": sim.kod_ozeti(), "satirlar": sonuc}, ensure_ascii=False, indent=1,
                                default=float), encoding="utf-8")


if __name__ == "__main__":
    main()

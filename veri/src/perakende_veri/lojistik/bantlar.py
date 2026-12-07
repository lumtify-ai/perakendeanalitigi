"""Gerceklik bantlari (spec §7): Lumoda'nin olculen dunyasi sektorden makul araliklarda mi.

- `BANTLAR`: bant adi -> (alt, ust). Her sinirin kaynagi ya da gerekcesi yaninda. Bantlar
  kesin hedef degildir; dunya (pencereler, araclar, kadro, koli) onlara gore ayarlanir,
  Lumoda'nin kurallari (spec §5) ve hicbir kestirici ayarlanmaz.
- `bantlari_olc(veri, satis_ciro)`: yol 0'da Lumoda'nin bant degerleri ve bekci sayilari
  (`gun_kayan`, kesim kacirma; ayar bunlari bozmamali).
- `python -m perakende_veri.lojistik.bantlar --tohumlar 2027 2028 ... [--kucuk] [--hedef K]`:
  her tohum icin katmani bellekte kurar (`katmani_kur`), bantlari olcer ve
  `K.md` / `K.json` yazar (varsayilan `cikti/v4_lojistik_cok_tohum.*`; tohum x bant tablosu,
  bant disi hucre isaretli). Tohumlar sirayla kosar (TAM tohum basina ~7 GB tepe bellek).

Bant tanimlari (spec §7'den sapmalar spec §10'da):

- `tasima_ciro_payi`: Lumoda'nin depo -> magaza tasima TL'si (rotali seferler + parsiyel) /
  pencerede magaza satis cirosu (`Girdi.satis_ciro`; magaza satisi depodan beslenir).
- `oz_arac_dolulugu` (R5): pazartesi dalgasinda Lumoda'nin OZ araclariyla yaptigi seferlerin
  baglayici boyut dolulugu (palet, hacim, agirlik oranlarinin en buyugu), sefer ortalamasi.
  Spec "hacim dolulugu" der; kolili giyimde arac once tabandan (palet) dolar, hacim orani
  ayrica `oz_arac_hacim_orani` olarak raporlanir. Gunluk kucuk ilk dagitim seferleri
  Lumoda kuralinin dogal sonucudur, bant onlara uygulanmaz.
- `zamaninda_pay`: rotali teslimatlarin zamaninda payi (bir payi gec olan teslimat gec).
- `toplama_satir_saat`: magaza emri turlarinin satiri / toplayici-saati, butun pencere
  (spec "emir emir toplamada toplayici basina saatte"; olcumun `satir_saat`'i).
- `iade_birlestirme_payi` (R11): (Lumoda iade isciligi - koridora gore ayiran planin
  isciligi) / Lumoda isciligi, butun pencere. Spec'in "iade koli dolulugu dusuk-orta" bandi
  "birlestirmenin kazanc payi olsun" amacinin vekiliydi; Lumoda'nin next-fit kurali
  koliyi her tipte ~%95 doldurur, bu yuzden vekil yerine amacin kendisi olculur.
"""

from __future__ import annotations

import argparse
import gc
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .sabitler import CIKTI_DIZINI, LOJ_TOHUM, YURUME_HIZI

# --- Bantlar ------------------------------------------------------------------
BANTLAR: dict[str, tuple[float, float]] = {
    # Spec §7 "dusuk tek haneli yuzde". Sektor lojistik maliyet anketlerinde (or. Establish
    # Davis) toplam lojistik maliyeti ciroya yuzde birkac, tasima bunun yaklasik yarisi; depo
    # -> magaza ayagi bunun da bir parcasi. %0,5 alti tasimayi bedava gosterir (rota dizisinin
    # konusu kalmaz), %4 ustu giyim perakendesi icin abartili.
    "tasima_ciro_payi": (0.005, 0.04),
    # Spec §7 aynen: "iyilestirme payi olsun ama abartili olmasin". R5: baglayici boyut,
    # pazartesi dalgasi, oz arac (modul belgesi).
    "oz_arac_dolulugu": (0.50, 0.70),
    # Spec §7 aynen: perakende magaza teslimatinda zamaninda teslim (OTIF) tipik %90-96;
    # %96 ustu pencere iyilestirmesine yer birakmaz, %90 alti sahada kabul gormez.
    "zamaninda_pay": (0.90, 0.96),
    # Spec §7 aynen: arabali emir emir (discrete) toplamada saatte 60-120 satir, depo
    # verimlilik kiyaslamalarinin bilinen araligi. Magaza emirleri, butun pencere (karar:
    # kontrolcu, Gorev 12); pazartesi ve diger gunler ayrica raporlanir.
    "toplama_satir_saat": (60.0, 120.0),
    # R11 (Gorev 12 kontrolcu karari): birlestirmenin kazanc payi. %5 alti iade dizisine
    # kazanilacak bir sey birakmaz; %40 ustu Lumoda'nin taban cizgisini sacma gosterir.
    "iade_birlestirme_payi": (0.05, 0.40),
}

ISARET = "✗"  # raporda bant disi hucre
RAPOR_ADI = "v4_lojistik_cok_tohum"
# Raporda bantlarin yanindaki bekci sayilari (ayar bunlari bozmamali).
BEKCILER = ("gun_kayan", "kesim_kacirma_magaza", "kesim_kacirma_online", "kiralik_pay",
            "oz_arac_hacim_orani", "toplama_satir_saat_pzt", "toplama_satir_saat_diger")


# --- Olcum ----------------------------------------------------------------------


def _oran(a: float, b: float) -> float:
    return float(a / b) if b else float("nan")


def bantlari_olc(veri, satis_ciro: float) -> dict[str, float]:
    """Yol 0'da Lumoda'nin bant degerleri (`BANTLAR` anahtarlari) ve bekci/ara sayilari.

    Rota: yayimlanan `lumoda_rota` plani motorla yol 0'da olculur (parsiyel TL de gelir).
    Toplama: Lumoda'nin plani yayimlanan tablolardan kurulur ve olculur (kesim kacirma ve
    tur basina magaza/online ayrimi icin). Ikisi de yayimlanan gerceklesenlerin aynisidir
    (spec §6, test). Iade: Lumoda'nin isciligi yayimlanan `iade_isleme_gerceklesen`'den;
    karsi plan `iade.koridor_iade_plani` (ayni pencere, ayni koli) yol 0'da olculur."""
    from . import iade
    from .olc import iade_olc, rota_olc, toplama_olc
    from .toplama import lumoda_toplama_plani

    t = veri.tablolar
    o: dict[str, float] = {}

    # --- rota ---
    r = rota_olc(t["lumoda_rota"], veri, 0)
    oz = r.ozet
    o["rota_tl"] = oz["tl_rota"]
    o["parsiyel_tl"] = oz["tl_parsiyel"]
    o["tasima_tl"] = oz["tl"]
    o["satis_ciro"] = float(satis_ciro)
    o["tasima_ciro_payi"] = _oran(oz["tl"], satis_ciro)
    o["zamaninda_pay"] = oz["zamaninda_pay"]
    o["gun_kayan"] = float(oz["gun_kayan"])
    o["kiralik_pay"] = _oran(oz["kiralik_rota"], oz["rota"])
    a = t["arac_tipi"].set_index("arac_tipi")
    s = r.sefer
    s = s[(s.tarih.dt.dayofweek == 0) & ~s.kiralik.to_numpy(bool)]
    palet = (s.palet / s.arac_tipi.map(a.palet)).to_numpy(float)
    hacim = (s.hacim_dm3 / (s.arac_tipi.map(a.hacim_m3) * 1000)).to_numpy(float)
    agir = (s.agirlik_kg / s.arac_tipi.map(a.agirlik_kg)).to_numpy(float)
    o["oz_arac_dolulugu"] = float(np.maximum.reduce([palet, hacim, agir]).mean()) if len(s) else float("nan")
    o["oz_arac_palet_orani"] = float(palet.mean()) if len(s) else float("nan")
    o["oz_arac_hacim_orani"] = float(hacim.mean()) if len(s) else float("nan")
    del r, s

    # --- toplama ---
    plan = lumoda_toplama_plani(t["toplama_emri"], t["toplama_satiri"], t["depo_lokasyon"],
                                t["urun_fizik"], t["vardiya"])
    tp = toplama_olc(plan, veri, 0)
    o["toplama_satir_saat"] = tp.ozet["satir_saat"]
    o["kesim_kacirma_magaza"] = tp.ozet["kesim_kacirma_magaza"]
    o["kesim_kacirma_online"] = tp.ozet["kesim_kacirma_online"]
    # pazartesi / diger gun ayrimi: magaza turu = butun satirlari magaza emri olan tur
    tip = plan.emir_id.map(t["toplama_emri"].set_index("emir_id").tip)
    mag = (tip == "magaza").groupby([plan.tarih, plan.tur_no]).all()
    tur = tp.tur.set_index(["tarih", "tur_no"])
    m = mag.reindex(tur.index, fill_value=False).to_numpy(bool)  # eslesmeyen tur magaza degil
    pzt = tur.index.get_level_values("tarih").dayofweek == 0
    sure = (tur.bit_dk - tur.bas_dk).to_numpy(float) / 60
    st = tur.satir.to_numpy(float)
    o["toplama_satir_saat_pzt"] = _oran(st[m & pzt].sum(), sure[m & pzt].sum())
    o["toplama_satir_saat_diger"] = _oran(st[m & ~pzt].sum(), sure[m & ~pzt].sum())
    del plan, tp, tip, mag, tur
    gc.collect()

    # --- iade ---
    lum = t["iade_isleme_gerceklesen"]
    o["iade_lumoda_saat"] = float(lum.iscilik_sn.sum() / 3600)
    o["iade_dagitim_payi"] = _oran(float(lum.dagitim_m.sum()) / YURUME_HIZI / 3600,
                                   o["iade_lumoda_saat"])
    kp = iade.koridor_iade_plani(t["iade_gelis"], t["urun_fizik"], t["depo_lokasyon"],
                                 t["yerlesim"], koli_tablosu=t["koli_tipi"])
    o["iade_koridor_saat"] = iade_olc(kp, veri, 0).ozet["iscilik_saat"]
    o["iade_birlestirme_payi"] = 1 - _oran(o["iade_koridor_saat"], o["iade_lumoda_saat"])
    return o


def bant_disi(olcumler: dict[int, dict[str, float]]) -> list[tuple[int, str]]:
    """Bant disi (ya da olculemeyen) (tohum, bant) ciftleri, tohum ve `BANTLAR` sirasiyla."""
    out = []
    for tohum, o in olcumler.items():
        for ad, (alt, ust) in BANTLAR.items():
            x = o.get(ad, float("nan"))
            if not (isinstance(x, (int, float)) and math.isfinite(x) and alt <= x <= ust):
                out.append((tohum, ad))
    return out


# --- Rapor ----------------------------------------------------------------------


def _sayi(x: float, ad: str) -> str:
    if x is None or not math.isfinite(x):
        return "—"
    if ad == "gun_kayan":
        return f"{int(x)}"
    if ad.startswith("toplama_satir_saat"):
        return f"{x:.1f}".replace(".", ",")
    if ad == "tasima_ciro_payi":
        return f"%{100 * x:.2f}".replace(".", ",")
    return f"{x:.3f}".replace(".", ",")


def rapor_yaz(olcumler: dict[int, dict[str, float]], kok: Path, olcek: str,
              sure: dict[int, float] | None = None) -> tuple[Path, Path]:
    """`kok.md` (tohum x bant tablosu, bant disi hucre `ISARET`'li) ve `kok.json`."""
    from .uret import yasak_hedef

    kok = Path(kok)
    md, js = kok.with_name(kok.name + ".md"), kok.with_name(kok.name + ".json")
    for p in (md, js):
        neden = yasak_hedef(p)
        if neden:
            raise ValueError(f"hedef reddedildi ({neden}): {p}")
    disi = bant_disi(olcumler)
    disi_k = set(disi)
    sut = [*BANTLAR, *BEKCILER]
    bas = "| tohum | " + " | ".join(sut) + " | sure dk |"
    ayr = "|---|" + "---:|" * (len(sut) + 1)
    satir = [f"# Lojistik katmani: cok tohumda gerceklik bantlari ({olcek.upper()})", "",
             "Yol 0, Lumoda'nin planlari. Bant disi hucre " + ISARET + " ile isaretli. "
             "Bekci sutunlari (bantlarin sagi) bant degildir.", "",
             "| bant | alt | ust |", "|---|---:|---:|"]
    satir += [f"| {ad} | {_sayi(a, ad)} | {_sayi(u, ad)} |" for ad, (a, u) in BANTLAR.items()]
    satir += ["", bas, ayr]
    for tohum, o in olcumler.items():
        h = []
        for ad in sut:
            x = _sayi(o.get(ad, float("nan")), ad)
            h.append(f"**{x}** {ISARET}" if (tohum, ad) in disi_k else x)
        dk = (sure or {}).get(tohum)
        satir.append(f"| {tohum} | " + " | ".join(h) + f" | {'' if dk is None else f'{dk:.1f}'} |")
    satir += ["", f"Bant disi hucre: {len(disi)}" + (
        " — " + ", ".join(f"{t} {a}" for t, a in disi) if disi else ""), ""]
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text("\n".join(satir), encoding="utf-8")
    js.write_text(json.dumps({
        "olcek": olcek,
        "bantlar": {ad: [a, u] for ad, (a, u) in BANTLAR.items()},
        "tohumlar": {str(t): {k: (v if isinstance(v, (int, float)) and math.isfinite(v) else None)
                              for k, v in o.items()} for t, o in olcumler.items()},
        "sure_dk": {str(t): v for t, v in (sure or {}).items()},
        "bant_disi": [[t, a] for t, a in disi],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return md, js


# --- Komut satiri ---------------------------------------------------------------


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m perakende_veri.lojistik.bantlar",
                                 description="Cok tohumda gerceklik bantlari (yol 0, Lumoda).")
    ap.add_argument("--tohumlar", type=int, nargs="+", default=[LOJ_TOHUM])
    ap.add_argument("--kucuk", action="store_true", help="KUCUK olcek")
    ap.add_argument("--hedef", type=Path, default=None,
                    help=f"rapor koku, uzantisiz (varsayilan {CIKTI_DIZINI.parent / RAPOR_ADI})")
    a = ap.parse_args(argv)
    olcek = "kucuk" if a.kucuk else "tam"
    kok = a.hedef if a.hedef is not None else CIKTI_DIZINI.parent / (
        RAPOR_ADI.replace("_cok_tohum", "_kucuk_cok_tohum") if a.kucuk else RAPOR_ADI)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    from .girdi import girdi_oku
    from .olc import LojistikVeri
    from .tablolar import katmani_kur

    ciro = girdi_oku(olcek).satis_ciro
    gc.collect()
    olcumler: dict[int, dict[str, float]] = {}
    sure: dict[int, float] = {}
    for tohum in a.tohumlar:
        t0 = time.perf_counter()
        k = katmani_kur(olcek, tohum=tohum)
        veri = LojistikVeri(dict(k), tohum=tohum)
        del k
        olcumler[tohum] = bantlari_olc(veri, ciro)
        del veri
        gc.collect()
        sure[tohum] = (time.perf_counter() - t0) / 60
        o = olcumler[tohum]
        print(f"tohum {tohum} ({sure[tohum]:.1f} dk): " + ", ".join(
            f"{ad} {_sayi(o[ad], ad)}" for ad in [*BANTLAR, *BEKCILER]), flush=True)
        rapor_yaz(olcumler, kok, olcek, sure)  # her tohumdan sonra: yarim kosu da kalir
    md, _ = rapor_yaz(olcumler, kok, olcek, sure)
    disi = bant_disi(olcumler)
    print(f"bant disi hucre: {len(disi)} {disi}")
    print(f"Rapor: {md}")


if __name__ == "__main__":
    main()

"""Tasima modeli: arac tipleri, filo, parsiyel tarife, surucu kurali, magaza
teslim penceresi, dugumler, mesafe ve transit.

Maliyet ve hiz sabitleri `sabitler.py`'de (kaynaklariyla). Burada yalniz
tablolar ve ceken fonksiyonlar vardir; yayimlanan hicbir sey degismez.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from perakende_veri.v4.magaza import haversine_km
from perakende_veri.v4.sabitler import GEBZE_DEPO

from . import sabitler as s
from .rastgele import lojistik_uretici

ONEK = {"kamyonet": "KTT", "kamyon": "KMY", "tir": "TIR"}  # arac_id oneki

ARAC_SUTUNLARI = (
    "palet", "hacim_m3", "agirlik_kg", "km_tl", "sefer_tl",
    "surucu_saat_tl", "hiz_carpani", "boy_m",
)


def arac_tipi_tablosu() -> pd.DataFrame:
    """`arac_tipi` + `ARAC_SUTUNLARI` (kucukten buyuge: kamyonet, kamyon, tir)."""
    satir = [(ad, *v) for ad, v in s.ARAC_TIPLERI.items()]
    return pd.DataFrame(satir, columns=["arac_tipi", *ARAC_SUTUNLARI])


def filo_tablosu() -> pd.DataFrame:
    """Ozel filo: `arac_id, arac_tipi, sahiplik='oz'`. Kiralik arac satiri yoktur;
    bir gunde tip basina oz filoyu asan seferler `sefer_tl x KIRALIK_PRIM` oder."""
    satir = [
        (f"{ONEK[tip]}{i + 1:02d}", tip, "oz")
        for tip, adet in s.OZ_FILO.items()
        for i in range(adet)
    ]
    return pd.DataFrame(satir, columns=["arac_id", "arac_tipi", "sahiplik"])


def parsiyel_tarife_tablosu() -> pd.DataFrame:
    return pd.DataFrame(s.PARSIYEL_TARIFE, columns=["km_alt", "km_ust", "palet_tl"])


def parsiyel_tl(palet: np.ndarray, km: np.ndarray, tarife: pd.DataFrame | None = None) -> np.ndarray:
    """Parsiyel tasima bedeli: `palet x tarife(km)`. Palet ve km'de azalmaz;
    palet 0 -> 0. `km` yol km'sidir (depodan). `tarife` verilmezse
    `parsiyel_tarife_tablosu()` (olcum motoru yayimlanan tabloyu verir)."""
    tab = parsiyel_tarife_tablosu() if tarife is None else tarife.sort_values("km_alt")
    palet = np.asarray(palet, dtype=float)
    km = np.asarray(km, dtype=float)
    # km_alt'a gore sag-acik dilim: (alt, ust]
    dilim = np.clip(np.searchsorted(tab.km_alt.to_numpy(), km, side="left") - 1, 0, len(tab) - 1)
    return palet * tab.palet_tl.to_numpy()[dilim]


def surucu_kurali_tablosu() -> pd.DataFrame:
    return pd.DataFrame([s.SURUCU_KURALI])


# ---------------------------------------------------------------------------
# Magaza teslim penceresi
# ---------------------------------------------------------------------------


def magaza_teslim_uret(magaza: pd.DataFrame, tohum: int = s.LOJ_TOHUM) -> pd.DataFrame:
    """Magaza basina teslim penceresi ve bosaltma ozellikleri (ONL yok).
    Cekilis magaza numarasina baglidir: ayni magaza her olcekte ayni satiri alir. Pencere
    tipin en gec bitisinde (`PENCERE_EN_GEC_DK`, AVM'de acilis) kapanir."""
    m = magaza[magaza.magaza_id != "ONL"].sort_values("magaza_id")
    satir = []
    for mid, tip in zip(m.magaza_id, m.tip):
        (bas0, gen0, kay, gkay, sabit, palet_dk, rampa_o, arac_sec) = s.TESLIM_TIPI[tip]
        rng = lojistik_uretici("teslim", int(mid[1:]), tohum=tohum)
        # 15 dk adimli kaydirma
        kaydir = 15 * int(rng.integers(-kay // 15, kay // 15 + 1))
        gen = gen0 + 15 * int(rng.integers(-gkay // 15, gkay // 15 + 1))
        bas = bas0 + kaydir
        bit = min(bas + gen, s.PENCERE_EN_GEC_DK.get(tip, 24 * 60))
        rampa = bool(rng.random() < rampa_o)
        ad = [a for a, _ in arac_sec]
        agirlik = np.array([p for _, p in arac_sec], dtype=float)
        arac = str(rng.choice(ad, p=agirlik / agirlik.sum()))
        satir.append((
            mid, bas, bit,
            sabit + int(rng.integers(-3, 4)),
            round(palet_dk * float(rng.uniform(0.9, 1.1)), 1),
            rampa, arac,
        ))
    return pd.DataFrame(satir, columns=[
        "magaza_id", "pencere_bas_dk", "pencere_bit_dk", "bosaltma_sabit_dk",
        "bosaltma_palet_dk", "rampa", "max_arac_tipi",
    ])


# ---------------------------------------------------------------------------
# Dugum, mesafe, transit
# ---------------------------------------------------------------------------


def dugum_tablosu(magaza: pd.DataFrame, aday: pd.DataFrame | None = None) -> pd.DataFrame:
    """Depo (dugum_no 0), magazalar (`magaza_id` sirasi, ONL yok), sonra aday
    tesisler (`tesis_id, sehir, bolge, enlem, boylam` sutunlari, verildigi sirayla).

    Aday tablosundaki mevcut tesis (`MEVCUT_TESIS`, Gebze) ayri dugum olmaz: `DEPO`
    dugumudur. Adaylar magazalardan sonra geldigi icin var olan dugumlerin numarasi (gizli
    cekilis anahtari) degismez. Aday kimligi var olan bir dugumle cakisirsa hata.
    """
    m = magaza[magaza.magaza_id != "ONL"].sort_values("magaza_id")
    parca = [
        pd.DataFrame({
            "dugum_id": ["DEPO"], "tip": ["depo"], "sehir": ["Gebze"],
            "bolge": [s.DEPO_BOLGE], "enlem": [GEBZE_DEPO[0]], "boylam": [GEBZE_DEPO[1]],
        }),
        pd.DataFrame({
            "dugum_id": m.magaza_id.to_numpy(), "tip": "magaza", "sehir": m.sehir.to_numpy(),
            "bolge": m.bolge.to_numpy(), "enlem": m.enlem.to_numpy(), "boylam": m.boylam.to_numpy(),
        }),
    ]
    if aday is not None:
        aday = aday[aday.tesis_id != s.MEVCUT_TESIS]
    if aday is not None and len(aday):
        var = set(parca[0].dugum_id) | set(parca[1].dugum_id)
        cakisan = sorted(set(aday.tesis_id) & var)
        if cakisan or aday.tesis_id.duplicated().any():
            raise ValueError(f"aday tesis kimligi dugumle cakisiyor ya da tekrar ediyor: {cakisan}")
        parca.append(pd.DataFrame({
            "dugum_id": aday.tesis_id.to_numpy(), "tip": "aday", "sehir": aday.sehir.to_numpy(),
            "bolge": aday.bolge.to_numpy(), "enlem": aday.enlem.to_numpy(),
            "boylam": aday.boylam.to_numpy(),
        }))
    d = pd.concat(parca, ignore_index=True)
    d.insert(1, "dugum_no", np.arange(len(d)))
    return d


def mesafe_uret(dugum: pd.DataFrame) -> pd.DataFrame:
    """Butun sirali ciftler: `kaynak, hedef, hava_km, km, plan_dk`.

    `hava_km` buyuk cember; `km = hava_km x ortalama(KIVRIM[bolge_a], KIVRIM[bolge_b])`
    (ayni dugumde 0, farkli dugumde en az 2). `plan_dk` kamyon referans suresi:
    ilk `SEHIR_ICI_KM` HIZ_SEHIR_ICI, kalani HIZ_YOL ile; arac tipi `hiz_carpani`
    ile boler. Bolgesi `KIVRIM`'de olmayan dugum hata verir (sessizce NaN km olmaz).
    """
    d = dugum.sort_values("dugum_no")
    bilinmeyen = sorted(set(d.bolge) - set(s.KIVRIM))
    if bilinmeyen:
        raise ValueError(f"KIVRIM'de olmayan bolge: {bilinmeyen}")
    n = len(d)
    enlem, boylam = d.enlem.to_numpy(float), d.boylam.to_numpy(float)
    hava = haversine_km(enlem[:, None], boylam[:, None], enlem[None, :], boylam[None, :])
    k = d.bolge.map(s.KIVRIM).to_numpy(float)
    km = hava * (k[:, None] + k[None, :]) / 2
    km = np.maximum(km, 2.0)
    ayni = np.eye(n, dtype=bool)
    km = np.where(ayni, 0.0, km)
    hava = np.where(ayni, 0.0, hava)
    plan = 60 * (np.minimum(km, s.SEHIR_ICI_KM) / s.HIZ_SEHIR_ICI
                 + np.maximum(km - s.SEHIR_ICI_KM, 0) / s.HIZ_YOL)
    ids = d.dugum_id.to_numpy()
    return pd.DataFrame({
        "kaynak": np.repeat(ids, n), "hedef": np.tile(ids, n),
        "hava_km": hava.ravel(), "km": km.ravel(), "plan_dk": plan.ravel(),
    })


def transit_gun(hava_km: np.ndarray) -> np.ndarray:
    """Depodan buyuk cember km'ye gore transit gunu (`TRANSIT_ESIKLERI_KM`)."""
    hava_km = np.asarray(hava_km, dtype=float)
    return (1 + sum((hava_km > e).astype(np.int64) for e in s.TRANSIT_ESIKLERI_KM)).astype(np.int64)

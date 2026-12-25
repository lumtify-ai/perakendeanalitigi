"""Seçim kuralları ve "berabere" (spec §3).

Kalibrasyonda K'yı `k_sec`, manşet kolu `kol_sec` seçer; ikisi de toplam saat sözlüğü alır, yani hangi varsayımla
sayıldığına karışmaz. `berabere` manşet döneminde İ2, İ3, İ4'e bakar: en iyi ikisinin farkı iyisinin toplamının
`BERABERE_PAY`'ından azsa ya da bir duyarlılık **üçünün sırasını** değiştiriyorsa kazanan ilan edilmez.
"""

from __future__ import annotations

from collections.abc import Mapping

from . import sabitler as s
from .olcu import ADAYLAR, Olcum, toplam

KOL_ADAYLARI = ("I1", *ADAYLAR)  # merdiven sırasında
PAY_NEDENI = f"fark %{s.BERABERE_PAY * 100:g}'den az"


def _en_az(tablo: Mapping, adaylar):
    """Toplamı en az olan aday, eşitlikte önce gelen. Toplamı olmayan aday `KeyError`."""
    return min(adaylar, key=lambda a: round(tablo[a], 9))


def k_sec(tablo: Mapping[int, float]) -> int:
    """`tablo`: K -> toplam saat. Yalnız ızgaradan; eşitlikte küçük K."""
    return _en_az(tablo, sorted(s.K_IZGARA))


def kol_sec(tablo: Mapping[str, float]) -> str:
    """`tablo`: kol -> toplam saat. İ1–İ4'ten; eşitlikte merdivende önce gelen."""
    return _en_az(tablo, KOL_ADAYLARI)


def artan_ayirma_sn(o: Olcum) -> float:
    """Açık koliyle artan ayırma süresi, bir adedin gördüğü ortalama açık koliyle (açılan bölge, K değil)."""
    sabit, koli_basina = s.ARTAN_AYIRMA
    return sabit + koli_basina * o.acik_koli_adet_ort


def duyarliliklar(olcumler: Mapping[str, Olcum]) -> dict[str, dict[str, float]]:
    """Duyarlılığın adı -> kol -> toplam saat (yol 0). Her satır manşet varsayımından tek şey değiştirir."""
    return {"artan ayırma": {ad: toplam(o, ayirma_sn=artan_ayirma_sn(o)) for ad, o in olcumler.items()},
            f"kapama {s.KAPAMA_DOGRUDAN_SN:g} sn": {ad: toplam(o, kapama_sn=s.KAPAMA_DOGRUDAN_SN) for ad, o in olcumler.items()},
            f"göz durağı {s.DURAK_SN:g} sn": {ad: toplam(o, durak_sn=s.DURAK_SN) for ad, o in olcumler.items()}}


def berabere(olcumler: Mapping[str, Olcum]) -> tuple[bool, list[str]]:
    """(berabere mi, nedenler). Neden `PAY_NEDENI` ya da sırayı bozan duyarlılığın adıdır."""
    def sira(t: Mapping[str, float]) -> list[str]:
        return sorted(ADAYLAR, key=lambda ad: round(t[ad], 9))

    adaylar = {ad: olcumler[ad] for ad in ADAYLAR}
    t = {ad: toplam(o) for ad, o in adaylar.items()}
    bir, iki = (t[ad] for ad in sira(t)[:2])
    nedenler = [PAY_NEDENI] if iki - bir < s.BERABERE_PAY * bir - 1e-9 else []
    nedenler += [ad for ad, d in duyarliliklar(adaylar).items() if sira(d) != sira(t)]
    return bool(nedenler), nedenler

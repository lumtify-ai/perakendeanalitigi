"""Bir kolun ayarı: kalibrasyonun aradığı ve koşu anahtarına giren değerler."""

from __future__ import annotations

import dataclasses
import hashlib
from dataclasses import dataclass

from . import sabitler as s


@dataclass(frozen=True)
class Ayar:
    guvenlik_dk: int = s.GUVENLIK_DK          # planda pencere bitişinden önce bırakılan pay
    surus_payi: float = s.SURUS_PAYI          # planlanan sürüş × (1 + pay) ≤ haftalık sınır
    tam_sayim_esigi: int = s.TAM_SAYIM_ESIGI  # bu kadar durağa kadar bütün sıralar sayılır
    tasarruf_lambda: float = s.TASARRUF_LAMBDA
    yerel_tur: int = s.YEREL_TUR
    kalkis_adim_dk: int = s.KALKIS_ADIM_DK

    @property
    def kimlik(self) -> str:
        """Alan adıyla sıralı `alan=değer` metninin sha256'sının ilk 12 karakteri."""
        metin = ";".join(f"{f.name}={getattr(self, f.name)!r}"
                         for f in sorted(dataclasses.fields(self), key=lambda f: f.name))
        return hashlib.sha256(metin.encode("utf-8")).hexdigest()[:12]

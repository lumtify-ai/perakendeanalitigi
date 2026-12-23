"""Bir kolun ayarı: kalibrasyonun aradığı ve koşu anahtarına giren değerler.

Varsayılanlar "ek karar yok" demektir (gruplama, erteleme ve yerel arama kapalı); K0 ve K1
`Ayar()` ile koşar. Hangi kolun hangi alanı okuduğu kolun kendi modülündedir.
"""

from __future__ import annotations

import dataclasses
import hashlib
from dataclasses import dataclass

from . import sabitler as s


@dataclass(frozen=True)
class Ayar:
    n: int = 1                      # K2: grup bu kadar siparişle kapanır
    dalga_dk: int = 60              # K3–K5: dalga aralığı (K4'ten başlayarak kesimden önceki)
    aksam_dalga_dk: int = 60        # K4, K5: kesimden sonraki dalga aralığı
    son_dk: int = 0                 # K4, K5: kesimden önceki bu son dakikalarda düşen sipariş beklemez
    aksam_ertele: bool = False      # K4, K5: kesimden sonra düşen sipariş ertesi sabaha kalır
    yerel_tur: int = 0              # K5: yerel aramanın en çok tur sayısı
    en_cok: int = s.EN_COK_SIPARIS  # K2–K5: bir turda en çok sipariş
    ayirma_sn: float = s.AYIRMA_SN  # planlayanın bildiği ayırma süresi (sn/satır)

    def __post_init__(self):
        object.__setattr__(self, "ayirma_sn", float(self.ayirma_sn))  # 10 ve 10.0 aynı kimlik
        if not 1 <= self.en_cok <= s.EN_COK_SIPARIS:
            raise ValueError(f"en_cok 1..{s.EN_COK_SIPARIS} olmalı: {self.en_cok}")

    @property
    def kimlik(self) -> str:
        """Alan adıyla sıralı `alan=değer` metninin sha256'sının ilk 12 karakteri."""
        metin = ";".join(f"{f.name}={getattr(self, f.name)!r}"
                         for f in sorted(dataclasses.fields(self), key=lambda f: f.name))
        return hashlib.sha256(metin.encode("utf-8")).hexdigest()[:12]

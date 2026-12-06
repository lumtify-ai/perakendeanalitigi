"""`kural` kolu (spec §4): sahadaki "kuyruğu kes" uygulaması.

    kes(kaynak.adaylar(con, "AW24"))          # {option_id: 0.0} — plan adedinde en alttaki %10

Sezonun Collection option'ları plan adedine (Lumoda'nın ilk sipariş adedi) göre küçükten büyüğe dizilir;
en alttaki ⌊n × derinlik⌋ option kesilir (çarpan 0: çeşitte kalır, hiç mal almaz; spec §2). Eşit plan
adedinde `option_id` sırası belirler (sonuç satır sırasından bağımsız). Plan adedi 0 olan aday hata verir
(kesmek bir şey değiştirmez; gerçek veride yok). Kalanların alımı değişmez:
haritaya girmezler. Varsayılan derinlik `KURAL_DERINLIK` (210 option'da 21); rapor
`DERINLIK_TARAMASI`'nı ayrıca basar.

Karar modülüdür: `perakende_veri`'yi ve ölçüm modüllerini içe aktarmaz, gizli gerçeğe dokunmaz. Saf: yalnız
verilen tabloya bakar.
"""

import math

import pandas as pd

from rasyonalizasyon.sabitler import KURAL_DERINLIK


def kes(adaylar: pd.DataFrame, derinlik: float = KURAL_DERINLIK) -> dict[str, float]:
    """Plan adedinde en alttaki ⌊n × derinlik⌋ option → 0.0 (`n` = aday sayısı); eşitlikte `option_id`."""
    derinlik = float(derinlik)
    if not 0.0 <= derinlik <= 1.0:        # NaN da buradan düşer
        raise ValueError(f"derinlik [0, 1] içinde olmalı: {derinlik!r}")
    if not (adaylar["plan_adet"] > 0).all():
        raise ValueError("plan adedi 0 olan aday (kesmek bir şey değiştirmez)")
    k = math.floor(len(adaylar) * derinlik + 1e-9)      # 210 × 0,10 = 21,000000000000004 gibi kayan noktaya karşı
    sira = adaylar.assign(option_id=adaylar["option_id"].astype(str)).sort_values(
        ["plan_adet", "option_id"], kind="mergesort")
    return {o: 0.0 for o in sira["option_id"].iloc[:k]}

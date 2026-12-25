"""Habersiz gecikme: mal her zamanki gün yola çıkar, mağazaya söylenmeden geç varır.

Teslim gününü uzatmak bunu ölçmez: motor uzun yolu bilir ve lansman malını erken çıkarır. Burada motorun kaynağı
(`v4.motor.dongu`) süreç içinde kopyalanır; depodan mağazaya giden ilk dağıtımın ve replenishment'ın varışına mağazanın
ek günü eklenir. Çıkış günü ve politikalar motorunkidir. Öteki akışlar zamanında kalır: yeni açılan mağazanın ilk malı
(açılış aktarımı), depodan outlete giden mal, mağazalar arası transfer ve mağazadan depoya dönüş.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
from perakende_veri.v4.motor import dongu

KAYNAK = Path(dongu.__file__)
SATIR = "varis = d + y_m[m]"  # `depodan_hucrelere`: çıkış günü + yolda geçen gün


def gecikmeli_simule_et() -> Callable:
    """`f(dunya, gecikme, **ayar)`: `simule_et(dunya, **ayar)`, mağaza başına ek günle (`gecikme`, dünyanın mağaza sırasıyla)."""
    kaynak = KAYNAK.read_text(encoding="utf-8")
    if kaynak.count(SATIR) != 1:
        raise RuntimeError(f"motorda {SATIR!r} tam bir kez beklenir, {kaynak.count(SATIR)} kez var: motor değişmiş")
    kod = compile(kaynak.replace(SATIR, f"{SATIR} + EK_GUN[m]"), f"{KAYNAK.name} (gecikmeli)", "exec")

    def simule_et(dunya, gecikme, **ayar) -> dict:
        ek = np.asarray(gecikme)
        if ek.shape != (len(dunya.magazalar),) or ek.dtype.kind != "i" or (ek < 0).any():
            raise ValueError("gecikme mağaza başına bir tam sayı olmalı, eksi olamaz")
        ad = {"__name__": f"{dongu.__name__}_gecikmeli", "__package__": dongu.__package__, "EK_GUN": ek}
        exec(kod, ad)
        return ad["simule_et"](dunya, **ayar)

    return simule_et

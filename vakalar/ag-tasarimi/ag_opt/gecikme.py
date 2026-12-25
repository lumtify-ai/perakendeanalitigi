"""Motorun ölçemediği iki yol: habersiz gecikme ve üç günden uzun teslim.

Motorun kaynağı (`v4.motor.dongu`) süreç içinde kopyalanır, iki satırına mağaza başına ek gün konur; politikalar motorunkidir.

- **Habersiz gecikme** (`gecikme`): mal her zamanki gün yola çıkar, mağazaya söylenmeden geç varır. Teslim gününü uzatmak bunu
  ölçmez: motor uzun yolu bilir ve lansman malını erken çıkarır. Depodan mağazaya giden ilk dağıtımın ve replenishment'ın
  varışı kayar. Öteki akışlar zamanında kalır: yeni açılan mağazanın ilk malı (açılış aktarımı), depodan outlete giden mal,
  mağazalar arası transfer ve mağazadan depoya dönüş.
- **Bilinen ek gün** (`yol_eki`): depo yolu uzundur ve herkes bilir. Motor yolu uzaklıktan okur, en çok 3 gün verir; aktarmadan
  geçen mağaza 4 gün olabilir. Yolun okunduğu yere eklenir, motorun kendi uzun yolu gibi her akışı kaydırır: lansman malı
  ve açılış aktarımı erken çıkar, dönüş geç varır.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
from perakende_veri.v4.motor import dongu

KAYNAK = Path(dongu.__file__)
SATIR = "varis = d + y_m[m]"  # `depodan_hucrelere`: çıkış günü + yolda geçen gün
YOL_SATIRI = "y_m = yolda_gun(w.depo_mesafe_km, depo=True)"  # mağaza başına depo yolu, bütün akışların okuduğu


def gecikmeli_simule_et() -> Callable:
    """`f(dunya, gecikme, yol_eki=None, **ayar)`: `simule_et(dunya, **ayar)`, mağaza başına ek günlerle (dünyanın mağaza
    sırasıyla)."""
    kaynak = KAYNAK.read_text(encoding="utf-8")
    for satir, ek in ((SATIR, "EK_GUN[m]"), (YOL_SATIRI, "YOL_EKI")):
        if kaynak.count(satir) != 1:
            raise RuntimeError(f"motorda {satir!r} tam bir kez beklenir, {kaynak.count(satir)} kez var: motor değişmiş")
        kaynak = kaynak.replace(satir, f"{satir} + {ek}")
    kod = compile(kaynak, f"{KAYNAK.name} (gecikmeli)", "exec")

    def simule_et(dunya, gecikme, yol_eki=None, **ayar) -> dict:
        n = len(dunya.magazalar)
        ek, yol = np.asarray(gecikme), np.zeros(n, dtype=np.int64) if yol_eki is None else np.asarray(yol_eki)
        if any(x.shape != (n,) or x.dtype.kind != "i" or (x < 0).any() for x in (ek, yol)):
            raise ValueError("gecikme ve ek yol mağaza başına bir tam sayı olmalı, eksi olamaz")
        ad = {"__name__": f"{dongu.__name__}_gecikmeli", "__package__": dongu.__package__, "EK_GUN": ek, "YOL_EKI": yol}
        exec(kod, ad)
        return ad["simule_et"](dunya, **ayar)

    return simule_et

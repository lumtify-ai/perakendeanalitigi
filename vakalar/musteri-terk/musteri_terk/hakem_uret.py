"""Hakem: CRM üretecinin gizli kaydını bir kez çıkarır (`cikti/hakem/`).

    python -m musteri_terk.hakem_uret

Yayımlanan tablolarda kimin gerçekten bıraktığı yazmaz. Üreteç aynı tohumla aynı müşterileri yeniden kurar; burada
yalnız bu vakanın hakeminin baktığı sütunlar saklanır. Online liste, yorum ve kargo adımları koşulmaz (gerekmiyor,
belleği ikiye katlıyorlar). Kimlikler `crm.tablolar.hazirla`'nın kuralıyla verilir: görünür müşteriler, nüfus sırasıyla.
`musteri_terk.hakem.dogrula` çıktının yayımlanan fişlerle satır satır aynı olduğunu denetler.

Yöntemler bu modülü ve çıktısını okumaz (`tests/test_sizinti.py`).
"""

from __future__ import annotations

import gc
import sys
import time

import numpy as np
import pandas as pd

from .sabitler import HAKEM


def main() -> None:
    from perakende_veri.v4.crm.dongu import crm_simule_et
    from perakende_veri.v4.crm.girdi import girdi_kur
    from perakende_veri.v4.crm.sabitler import ARKETIPLER, CRM_TOHUM
    from perakende_veri.v4.magaza import Olcek
    from perakende_veri.v4.tablolar import pencere

    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.perf_counter()
    HAKEM.mkdir(parents=True, exist_ok=True)
    girdi = girdi_kur(Olcek.TAM)
    gc.collect()
    print(f"A hazır {time.perf_counter() - t0:.0f} sn", flush=True)

    def ilerleme(d, nufus, kayit):
        if d % 60 == 0:
            print(f"gün {d}/{girdi.D} müşteri {nufus.K:,} fiş {kayit.fis_sayisi:,} {time.perf_counter() - t0:.0f} sn", flush=True)

    crm = crm_simule_et(girdi, CRM_TOHUM, ilerleme=ilerleme)
    n, t = crm.nufus, crm.tetik
    t.uzat(n.K)
    _, son = pencere()
    gor = n.gorunur_mu & (n.gorunur_gun <= son)
    no = np.where(gor, np.cumsum(gor), 0).astype(np.int32)      # K%07d; 0 = hiç görünmedi
    pd.DataFrame({
        "no": no,
        "arketip": np.array(list(ARKETIPLER))[n.arketip],
        "ev_magaza": np.asarray(girdi.dunya.magazalar["magaza_id"]).astype(str)[n.ev_magaza],
        "kart_olasiligi": n.kart_olasiligi.astype(np.float32),
        "ziyaret_hizi": n.ziyaret_hizi.astype(np.float32),
        "terk_p": n.terk_p.astype(np.float32),
        "terk_gun": n.terk_gun.astype(np.int32),
        "ev_kapandi": t.ev_kapandi.copy(),
        "ev_gecti": t.ev_gecti.copy(),
    }).to_parquet(HAKEM / "musteri.parquet", index=False)
    f = crm.kayit._parca["fis"]
    al = lambda k: np.concatenate([p[k] for p in f])
    mus = al("musteri")
    pd.DataFrame({
        "musteri": mus.astype(np.int32), "no": no[mus], "gun": al("gun"), "magaza": al("magaza"), "kanal": al("kanal"),
        "tip": al("tip"), "kart": crm.kart,
    }).to_parquet(HAKEM / "fis.parquet", index=False)
    b = crm.kayit.tablo("bos_ziyaret")
    pd.DataFrame({"musteri": b["musteri"].astype(np.int32), "gun": b["gun"], "adet": b["adet"]}).to_parquet(
        HAKEM / "bos_ziyaret.parquet", index=False)
    print(f"bitti {time.perf_counter() - t0:.0f} sn; müşteri {n.K:,}, fiş {len(mus):,}", flush=True)


if __name__ == "__main__":
    main()

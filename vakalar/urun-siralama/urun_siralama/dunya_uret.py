"""Online dünyayı bir kez çıkarır (`cikti/dunya.pkl`): üretecin tıklama motorunun gün gün girdileri.

    ../../veri/.venv/Scripts/python -m urun_siralama.dunya_uret

Yayımlanan CRM verisi Lumoda'nın sıralamasıyla üretildi. Başka bir sıralamanın kaç tıklama alacağını görmek için aynı motor
(`perakende_veri.v4.crm.online`, değiştirilmez) aynı satışlarla yeniden koşulur. Burada saklananlar: günlük online satış, fiş
sayısı, stok, indirim ve satış penceresi (yayımlanan verinin bilgisi) ile gizli ilgi bileşenleri ve arketip ağırlıkları.

Sıralama yöntemleri bu dosyayı okumaz (`tests/test_yontemler.py`); yalnız `motor` okur. `motor.dogrula` çıktının yayımlanan
liste tablosunu satır satır yeniden ürettiğini denetler.
"""

from __future__ import annotations

import gc
import os
import pickle
import sys
import time

import numpy as np

from .sabitler import CIKTI

HZ = ("O", "listeler", "kat_liste", "arama_liste", "liste_turu", "satin", "fis_sayisi", "stoklu", "md_oran", "penceresi",
      "z", "tercih", "ind_a")


def main() -> None:
    from perakende_veri.v4.crm import online as o
    from perakende_veri.v4.crm.dongu import crm_simule_et
    from perakende_veri.v4.crm.girdi import girdi_kur
    from perakende_veri.v4.crm.sabitler import CRM_TOHUM
    from perakende_veri.v4.magaza import Olcek
    from perakende_veri.v4.tablolar import pencere

    sys.stdout.reconfigure(encoding="utf-8")
    if os.environ.get("OMP_NUM_THREADS"):       # sınırlı koşu nüfusu son basamakta kaydırdı, yayımlanan tıklamalar tutmadı
        raise SystemExit("OMP_NUM_THREADS tanımlı: gizli kayıt yayımlananla aynı çıkmaz; değişkeni kaldırıp yeniden koşun")
    t0 = time.perf_counter()
    CIKTI.mkdir(parents=True, exist_ok=True)
    girdi = girdi_kur(Olcek.TAM)
    gc.collect()
    print(f"A hazır {time.perf_counter() - t0:.0f} sn", flush=True)

    def ilerleme(d, nufus, kayit):
        if d % 120 == 0:
            print(f"gün {d}/{girdi.D} {time.perf_counter() - t0:.0f} sn", flush=True)

    crm = crm_simule_et(girdi, CRM_TOHUM, ilerleme=ilerleme)
    hz = o._hazirla(girdi, crm, set())
    pb, ps = pencere()
    ps = min(ps, crm.D - 1)
    dunya, nufus = girdi.dunya, crm.nufus
    onl = nufus.magaza.onl
    w_a = {g: o.arketip_agirligi(nufus, g) for g in range(pb, ps + 1, 7)}
    kampanya = np.stack([np.broadcast_to(np.asarray(dunya.kampanya_takvimi(d))[onl], (hz.O,)) for d in range(ps + 1)])
    paket = {
        "hz": {k: getattr(hz, k) for k in HZ},
        "option_id": np.asarray(dunya.optionlar["option_id"]).astype(str),
        "w_a": w_a, "kampanya": kampanya.astype(float), "pencere": (pb, ps), "tohum": CRM_TOHUM,
    }
    with open(CIKTI / "dunya.pkl", "wb") as f:
        pickle.dump(paket, f, protocol=5)
    print(f"yazıldı {time.perf_counter() - t0:.0f} sn", flush=True)
    paket["sabit"] = o.tiklama_sabiti(hz, dunya, nufus, range(pb, ps + 1), lambda d: w_a[pb + ((d - pb) // 7) * 7])
    with open(CIKTI / "dunya.pkl", "wb") as f:
        pickle.dump(paket, f, protocol=5)
    print(f"bitti {time.perf_counter() - t0:.0f} sn; sabit {paket['sabit']:.5f}, option {hz.O}, gün {pb}-{ps}", flush=True)


if __name__ == "__main__":
    main()

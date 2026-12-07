"""Hikâye sahnesi (yazı 1, spec §5.2): Lumoda'nın manşet pazartesilerinde, yol 0'da.

(a) **Sınırdaki şehir.** DEPO'dan mağazasına planlanan sürüşü (`mesafe.plan_dk`, çarpan 1; şehrin
mağazalarının medyanı) günlük sürüş sınırına (`surucu_kurali.gunluk_surus_dk`, 9 saat) en çok
`SAHNE_YAKIN_DK` dakika yakın şehirler arasından Lumoda'nın en çok geç kaldığı şehir: geç teslimat
(bir payı `pencere_ihlali` ya da `gun_kaymasi`) sayısı, rotalı teslimat sayısı; eşitlikte ad sırası.

(b) **Uzak şehrin parsiyeli.** `SAHNE_UZAK_SEHIR`'in (Erzurum) parsiyel TL'si: toplam ve pazartesi
başına (manşet gün sayısına bölünür), parsiyel teslimat sayısı. Parsiyelin zaman modeli yoktur:
uzak şehir için geç kalma söylenmez.
"""

from __future__ import annotations

import pandas as pd

from . import sabitler as s


def sinirdaki_sehirler(veri) -> pd.DataFrame:
    """Şehir başına planlanan sürüş (mağazaların medyanı, dk) ve sınıra uzaklığı; yakın olanlar."""
    t = veri.tablolar
    d = t["dugum"]
    m = t["mesafe"]
    magaza = d[d.tip == "magaza"][["dugum_id", "sehir"]]
    x = m[m.kaynak == s.DEPO].merge(magaza, left_on="hedef", right_on="dugum_id")
    sinir = float(t["surucu_kurali"].gunluk_surus_dk.iloc[0])
    sehir = x.groupby("sehir").plan_dk.median().rename("surus_dk").to_frame()
    sehir["sinir_dk"] = sinir
    sehir["uzaklik_dk"] = sehir.surus_dk - sinir
    sehir["yakin"] = sehir.uzaklik_dk.abs() <= s.SAHNE_YAKIN_DK
    return sehir.sort_values("surus_dk")


def sahne(kosu) -> dict:
    """`kosu` bir `kosucu.Kosucu`: Lumoda'nın manşet, yol 0 ölçümünü ondan alır (modül belgesi)."""
    from .kosucu import gun_kumeleri  # döngüsel içe aktarma: kosucu bu modülü içe aktarır

    v = kosu.veri
    man = gun_kumeleri(v)["manset"]
    o = kosu.lumoda_olcumu(man, 0)
    sehir_of = v.tablolar["dugum"].set_index("dugum_id").sehir
    sehirler = sinirdaki_sehirler(v)
    yakin = sehirler[sehirler.yakin]

    d = o.durak.assign(gec=o.durak.pencere_ihlali | o.durak.gun_kaymasi, sehir=o.durak.hedef.map(sehir_of))
    tes = d.groupby("teslimat_id").agg(gec=("gec", "any"), sehir=("sehir", "first"))
    sayi = tes.groupby("sehir").agg(gec=("gec", "sum"), teslimat=("gec", "size"))
    aday = sayi[sayi.index.isin(yakin.index)].reset_index().sort_values(["gec", "sehir"], ascending=[False, True])
    if aday.empty:
        raise ValueError(f"sürüş sınırına {s.SAHNE_YAKIN_DK} dk yakın rotalı şehir yok")
    en = aday.iloc[0]
    seferler = d[d.sehir == en.sehir].drop_duplicates(["tarih", "rota_no"])

    p = o.parsiyel.assign(sehir=o.parsiyel.hedef.map(sehir_of))
    uzak = p[p.sehir == s.SAHNE_UZAK_SEHIR]
    return {
        "yakin_sehirler": {str(c): {"surus_dk": float(r.surus_dk), "gec": int(sayi.gec.get(c, 0)),
                                    "teslimat": int(sayi.teslimat.get(c, 0))} for c, r in yakin.iterrows()},
        "sinir_dk": float(sehirler.sinir_dk.iloc[0]),
        "sehir": str(en.sehir),
        "surus_dk": float(sehirler.surus_dk[en.sehir]),
        "gec": int(en.gec),
        "teslimat": int(en.teslimat),
        "sefer": int(len(seferler)),
        "gun_sayisi": int(len(man)),
        "uzak_sehir": s.SAHNE_UZAK_SEHIR,
        "uzak_parsiyel_tl": float(uzak.tl.sum()),
        "uzak_parsiyel_tl_pazartesi": float(uzak.tl.sum() / len(man)),
        "uzak_parsiyel_teslimat": int(uzak.teslimat_id.nunique()),
        "uzak_parsiyel_palet": float(uzak.palet.sum()),
        "parsiyel_tl": float(p.tl.sum()),
    }

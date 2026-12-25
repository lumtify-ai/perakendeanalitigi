"""Çapa (spec §4.4): vakanın kodu Lumoda'nın planında motorun ve yayımlanan kaydın sayılarını verir."""

import numpy as np
import pandas as pd
import pytest

from iade_opt import girdi
from iade_opt import sabitler as s
from iade_opt.doldur import doldur
from iade_opt.yuruyus import Mesafe, tur
from perakende_veri.lojistik import iade as motor
from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.olc import iade_olc


@pytest.mark.veri
def test_capa_lumoda(tam):
    t = tam.tablolar
    g = girdi.hazirla(tam, pd.date_range(*ls.PENCERE))
    plan = doldur(g.iade, np.arange(len(g.iade)), np.zeros(len(g.iade), int), ls.LUMODA_IADE_KOLI, g)
    # `olc.lumoda_planlari`'nın iade planı (o, rota ve toplama planlarını da kurar)
    lumoda = motor.lumoda_iade_plani(t["iade_gelis"], t["urun_fizik"], t["depo_lokasyon"], koli_tablosu=t["koli_tipi"])
    pd.testing.assert_frame_equal(plan[list(s.PLAN_SUTUNLARI)], lumoda)

    goz = plan.iade_id.map(g.iade.set_index("iade_id").goz)
    mesafe = Mesafe(g.lokasyon)
    yayimlanan = t["iade_isleme_gerceklesen"]
    for pencere in (s.KAL, s.MANSET):
        gunler = pd.date_range(*pencere)
        ic = plan.tarih.isin(gunler)
        o = iade_olc(plan[ic], tam, 0, gunler)
        k = o.koli.set_index(["tarih", "koli_no"])
        biz = pd.Series({a: tur([(mesafe.goz(h.iloc[0]), [mesafe.goz(z) for z in goz[h.index]])], rezerv=True, acik=False).m
                         for a, h in plan[ic].groupby(["tarih", "koli_no"]).hedef_lokasyon_id})
        fark = (biz - (k.yerlestirme_m + k.dagitim_m)).abs()
        assert len(fark) == len(k) and fark.max() <= 1e-6  # eksik koli NaN verir, sayı tutmaz
        assert not fark.isna().any()
        saat = o.ozet["isleme_saat"] + (len(k) * ls.KOLI_KAPAMA_SN + biz.sum() / ls.YURUME_HIZI) / 3600
        kayit = yayimlanan.iscilik_sn[yayimlanan.tarih.isin(gunler)].sum() / 3600
        assert saat == pytest.approx(kayit, rel=1e-9)
        print(f"{pencere[0]} … {pencere[1]}: {len(k)} koli, en büyük fark {fark.max():.1e} m, {saat:.1f} saat")

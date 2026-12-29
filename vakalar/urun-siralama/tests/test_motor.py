import numpy as np
import pytest

from urun_siralama import veri
from urun_siralama.hakem import Kahin
from urun_siralama.sabitler import CIKTI

pytestmark = [pytest.mark.veri, pytest.mark.skipif(not (CIKTI / "dunya.pkl").exists(), reason="cikti/dunya.pkl yok (dunya_uret)")]


def test_motor_yayimlanan_listeyi_yeniden_uretir():
    from urun_siralama.motor import dogrula, dunya
    k = veri.liste_kaydi("2023-01-01", "2023-03-31")
    r = dogrula(dunya(), k, int(k.gun.max()))
    assert r["satir"] == len(k) and r["fark"] == 0


def test_gizli_ilgi_sirasi_hicbir_gun_hicbir_listede_gecilmez():
    """Tavan gerçekten tavan: rastgele ve Lumoda sıraları, her listede kâhinin beklenen tıklamasını aşamaz."""
    from perakende_veri.v4.crm.online import lumoda_siralama, tiklama_olasiligi
    from urun_siralama.motor import dunya
    dn, r = dunya(), np.random.default_rng(0)

    def toplam(hc):
        m = dn.olculen[hc.h_l]
        return np.bincount(hc.h_l[m], tiklama_olasiligi(hc.h_s[m], hc.ilgi[hc.h_o[m]], dn.sabit), len(dn.listeler))

    for d in range(veri.gun("2024-01-01"), veri.gun("2025-12-31"), 45):
        kahin = Kahin(dn).puan(d, None, None)

        def diz(puan):
            return lambda g: {l: (x[np.argsort(-puan[x], kind="stable")] if dn.olculen[dn.listeler.index(l)] else x) for l, x in lumoda_siralama(g).items()}

        en = toplam(dn.hucreler(d, diz(kahin)))
        for hc in (dn.lumoda(d), dn.hucreler(d, diz(r.random(dn.hz.O)))):
            assert (toplam(hc) <= en + 1e-9).all()

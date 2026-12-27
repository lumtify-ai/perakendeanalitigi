"""Karar anlarının dökümü: ihtiyaç, depo, vericiler, alıcılar (yolun Lumoda dünyasında).

    python -m acma_kapama.analiz            # cikti/analiz.json

Yol başına bir koşu: Lumoda'nın kararları uygulanır, olay anlarında kolların tahminleri yan hesap olarak yazılır.
Gerçek talep (gizli) yalnız tahminin isabetini ölçmek için okunur; hiçbir karara girmez.
"""

import json

import numpy as np
from perakende_veri.v4.motor import simule_et
from perakende_veri.v4.politika import Politikalar, lumoda_acilis, lumoda_kapanis, lumoda_replenishment

from acma_kapama import acilis as ac
from acma_kapama import kapanis as kp
from acma_kapama import olcutler
from acma_kapama.doluluk import doluluk
from acma_kapama import sabitler as sb
from acma_kapama import simulasyon as sim
from acma_kapama import tahmin
from acma_kapama.oynat import Oynatan
from acma_kapama.oyun import CIKTI

DOSYA = CIKTI / "analiz.json"
LUMODA = CIKTI / "lumoda.json"


def _gercek(t, c, bas, bit) -> np.ndarray:
    """[len(c)] [bas, bit) gerçek talep (hakem)."""
    d = t.talep
    d = d[(d["gun"] >= bas) & (d["gun"] < bit)]
    return np.bincount(d["hucre"].to_numpy(), weights=d["adet"].to_numpy(), minlength=int(c.max()) + 1)[c]


def _wape(tahmin_, gercek, grup) -> float:
    n = int(grup.max()) + 1
    x, y = (np.bincount(grup, weights=v, minlength=n) for v in (tahmin_, gercek))
    return float(np.abs(x - y).sum() / y.sum())


def acilis_ani(t, g, m: int) -> dict:
    w, d = g.dunya, g.gun
    mag = w.magazalar
    a = tahmin.acilis_gunu(w, m)
    b = tahmin.benzer(g, m)
    c = tahmin.acilis_hucreleri(w, m)
    c = c[ac.sezonluk_hucre(w, c)]
    sku, opt = w.hucre_sku[c], w.hucre_option[c]
    r = {"benzer": str(mag["magaza_id"].iloc[b]), "benzer_ad": str(mag["ad"].iloc[b]),
         "benzer_km": float(w.mesafe_km[m, b]), "benzer_m2": int(mag["metrekare"].iloc[b]),
         "m2": int(mag["metrekare"].iloc[m]), "gun": d, "acilis": a, "sez_option": int(np.unique(opt).size)}
    dol, ortanca = doluluk(g)
    r |= {"kapasite": int(mag["kapasite"].iloc[m]), "doluluk_ortanca": ortanca,
          "doluluk_en_cok": float(dol[tahmin.aday_magaza(g)].max())}
    if c.size == 0:
        return r
    depo = g.depo[sku]
    bc = np.flatnonzero((w.hucre_magaza == b) & ~w.hucre_outlet_akisi & np.isin(w.hucre_option, opt))
    r["benzer_stok"] = int(g.magaza_stok[bc].sum())
    r["benzer_option"] = int(np.unique(w.hucre_option[bc][g.magaza_stok[bc] > 0]).size)
    for u in (28, 56):
        ih = np.rint(tahmin.ihtiyac(g, m, c, a, a + u))
        pl = np.rint(tahmin.plan_araligi(w, a, a + u)[c])
        ge = _gercek(t, c, a, min(a + u, sim.veri_sonu()))
        r[f"ihtiyac_{u}"], r[f"plan_{u}"], r[f"gercek_{u}"] = int(ih.sum()), int(pl.sum()), int(ge.sum())
        r[f"depodan_{u}"], r[f"plan_depodan_{u}"] = int(np.minimum(ih, depo).sum()), int(np.minimum(pl, depo).sum())
        r[f"wape_ihtiyac_{u}"], r[f"wape_plan_{u}"] = _wape(ih, ge, opt), _wape(pl, ge, opt)
    istek = np.rint(tahmin.ihtiyac(g, m, c, a, a + sb.UFUK)).astype(np.int64)
    eksik = np.maximum(istek - depo, 0)
    vs, stok, fazla = ac.verici_fazlasi(g, m, sku, sb.UFUK)
    verir = np.minimum(fazla, eksik)
    toplam = np.sort(verir.sum(axis=1))[::-1]
    r |= {"eksik": int(eksik.sum()), "eksik_stoklu_baska": int(np.minimum(stok.sum(axis=0), eksik).sum()),
          "eksik_fazla_baska": int(np.minimum(fazla.sum(axis=0), eksik).sum()), "verici_aday": int(vs.size),
          "verebilen_en_cok": [int(x) for x in toplam[:5]], "esigi_gecen": int((toplam >= sb.ROTA_ESIGI).sum()),
          "zincir_magaza_stok": int(stok.sum()), "depo_stok": int(depo.sum())}
    return r


def kapanis_ani(g, m: int) -> dict:
    w = g.dunya
    sku, adet, sez = kp._stok(g, m)
    s, a = sku[sez], adet[sez]
    r = {"gun": g.gun, "stok_sez": int(a.sum()), "stok_dev": int(adet[~sez].sum()), "sez_sku": int(s.size),
         "sez_option": int(np.unique(w.sku_option[s]).size)}
    o = kp.en_yakin_outlet(g, m)
    r["outlet"], r["outlet_km"] = str(w.magazalar["magaza_id"].iloc[o]), float(w.mesafe_km[m, o])
    if s.size == 0:
        return r
    liste = w.urunler["liste_fiyati"].to_numpy(dtype=float)[s]
    kalan = w.optionlar["cikis_gun"].to_numpy()[w.sku_option[s]] - g.gun
    rs, ih = kp.alici_ihtiyaci(g, m, s, sb.UFUK)
    al = np.minimum(ih, a[None, :])
    sira = np.argsort(-al.sum(axis=1), kind="stable")
    r |= {"liste_mtl": float((liste * a).sum() / 1e6), "kalan_gun": sorted({int(x) for x in kalan}),
          "alici_en_cok": [[str(w.magazalar["ad"].iloc[rs[i]]), int(al[i].sum()), float(w.mesafe_km[m, rs[i]])]
                           for i in sira[:3]],
          "esigi_gecen": int((al.sum(axis=1) >= sb.ROTA_ESIGI).sum()),
          "alici_say": int((al.sum(axis=1) > 0).sum()),
          "ihtiyaci_olan_var": int(np.minimum(ih.sum(axis=0), a).sum()),
          "tekleme_outlet": int(a[kp.tekleme_yeri(g, m, s) >= 0].sum()), "depo_ayni_sku": int(g.depo[s].sum())}
    return r


def _sahne(g, m: int, hedef: str) -> dict:
    """Hikâyenin sorusu: kapanan mağazanın sezonluk malı `hedef` mağazaya gitse ne kadarına ihtiyacı var?"""
    w = g.dunya
    h = sim.magaza_indisi(w, hedef)
    sku, adet, sez = kp._stok(g, m)
    s, a = sku[sez], adet[sez]
    rs, ih = kp.alici_ihtiyaci(g, m, s, sb.UFUK)
    i = int(np.flatnonzero(rs == h)[0])
    c = np.flatnonzero((w.hucre_magaza == h) & ~w.hucre_outlet_akisi)
    c = c[ac.sezonluk_hucre(w, c)]
    hepsi = np.maximum(np.floor(tahmin.ileri(g, c, g.gun, g.gun + sb.UFUK)) - g.magaza_stok[c] - g.yolda[c], 0)
    return {"hedef": hedef, "km": float(w.mesafe_km[m, h]), "ihtiyaci_olan": int(np.minimum(ih[i], a).sum()),
            "cesitte_olan": int(a[ac.hucre_tablosu(w, h)[s] >= 0].sum()), "hedefin_toplam_eksigi": int(hepsi.sum())}


def yol_analizi(yol: int) -> dict:
    w, t = sim.dunya(), sim.taban(yol)
    olay = {sim.magaza_indisi(w, o.magaza): o for o in sb.OLAYLAR.values()}
    sonuc = {o.magaza: {} for o in sb.OLAYLAR.values()}
    karar_pzt = {}
    for m, o in olay.items():
        if o.tur == "kapanis":
            k = sim.karar_gunu(w, o)
            karar_pzt[k + (7 - w.takvim["tarih"].iloc[k].dayofweek) % 7] = (m, o)

    def acilis(g, m):
        sonuc[olay[m].magaza]["an"] = acilis_ani(t, g, m)
        return lumoda_acilis(g, m)

    def kapanis(g, m):
        sonuc[olay[m].magaza]["an"] = kapanis_ani(g, m)
        if olay[m].magaza == "M077":
            sonuc["M077"]["sahne"] = _sahne(g, m, "M037")
        return lumoda_kapanis(g, m)

    def replenishment(g):
        if g.gun in karar_pzt:
            m, o = karar_pzt[g.gun]
            c = np.flatnonzero((w.hucre_magaza == m) & ~w.hucre_outlet_akisi)
            sez = ac.sezonluk_hucre(w, c)
            bekle = tahmin.ileri(g, c, g.gun, tahmin.kapanis_gunu(w, m))
            sonuc[o.magaza]["karar"] = {
                "gun": g.gun, "kapanis": tahmin.kapanis_gunu(w, m),
                "stok_sez": int(g.magaza_stok[c][sez].sum()), "stok_dev": int(g.magaza_stok[c][~sez].sum()),
                "bekle_sez": float(bekle[sez].sum()), "bekle_dev": float(bekle[~sez].sum()),
                "yetmeyen": int(np.maximum(np.ceil(bekle) - g.magaza_stok[c] - g.yolda[c], 0).sum())}
        return lumoda_replenishment(g)

    pol = {a: Oynatan(k) for a, k in t.kayit.items()}
    son = max(sim.olay_gunu(w, o) for o in sb.OLAYLAR.values()) + 1
    simule_et(w, Politikalar(**pol, acilis=acilis, kapanis=kapanis, replenishment=replenishment), gun_sayisi=son,
              talep_tohumu=sim.talep_tohumu(yol))
    # Karardan kapanışa Lumoda'nın gönderdiği ve sattığı
    v, s = t.tablo["sevkiyat"], t.tablo["satis"]
    sez_s = w.optionlar["sezonluk"].to_numpy(dtype=bool)[w.sku_option]
    for m, o in olay.items():
        if o.tur != "kapanis":
            continue
        k, bit = sim.karar_gunu(w, o), sim.olay_gunu(w, o)
        x = v[(v["hedef"] == m) & (v["gun"] >= k) & (v["gun"] < bit) & (v["tip"].astype(str) == "replenishment")]
        y = s[(s["gun"] >= k) & (s["gun"] < bit) & (w.hucre_magaza[s["hucre"].to_numpy()] == m) & (s["adet"] > 0)]
        sonuc[o.magaza]["arada"] = {
            "giden_sez": int(x["adet"][sez_s[x["sku"].to_numpy()]].sum()), "giden": int(x["adet"].sum()),
            "satilan": int(y["adet"].sum())}
    return sonuc


def lumoda_seviyeleri() -> dict:
    """Olay başına yol sırasıyla Lumoda'nın kendi karşılanmayan talebi."""
    w, sonuc = sim.dunya(), {o: [] for o in sb.OLAYLAR}
    for y in sb.YOLLAR:
        t = sim.taban(y)
        for o in sb.OLAYLAR.values():
            b = t.kosu(o, w)
            sonuc[o.magaza].append(olcutler.karsilanmayan(t, b, w, o)
                                   | {"transfer_sez": olcutler.seviye(b, w, o)["transfer_sez"]})
    return sonuc


def main() -> None:
    LUMODA.write_text(json.dumps(lumoda_seviyeleri(), indent=1), encoding="utf-8")
    sonuc = {str(y): yol_analizi(y) for y in sb.YOLLAR}
    DOSYA.write_text(json.dumps({"kod": sim.kod_ozeti(), "yollar": sonuc}, ensure_ascii=False, indent=1),
                     encoding="utf-8")


if __name__ == "__main__":
    main()

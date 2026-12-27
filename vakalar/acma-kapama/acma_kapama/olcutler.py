"""Kol − Lumoda (tasarım §4). Bütün zincir, olayın penceresi.

    net = Δ sezonluk net ciro + Δ devamlı (net ciro − alış maliyeti) − Δ taşıma

Sezonluk mal zaten alınmıştır: satılan her adet cirosu kadar getirir. Satılan devamlının yerine yenisi alınır.
"""

import numpy as np

from acma_kapama import sabitler as sb
from acma_kapama import simulasyon as sim
from acma_kapama.teslim import erken_donen

ILK_GUN = 84      # yeni mağazanın ilk 12 haftası


def _ozellik(w, olay: sb.Olay):
    sez_o = w.optionlar["sezonluk"].to_numpy(dtype=bool)
    return sez_o[w.hucre_option], sez_o[w.sku_option], sim.magaza_indisi(w, olay.magaza)


def tasima(sevkiyat, w, paket: sb.Paket) -> dict:
    """Toplama her adette; kargo mağazadan çıkan her (gün, kaynak, hedef) rotasında; yıpranma mağazadan çıkan
    malda. Depodan çıkan mal haftalık kamyonla gider."""
    s = sevkiyat[sevkiyat["kaynak"] != sevkiyat["hedef"]]
    m = s[s["kaynak"] >= 0]
    alis = w.urunler["alis_fiyati"].to_numpy(dtype=float)
    adet = int(s["adet"].sum())
    rota = len(m[["gun", "kaynak", "hedef"]].drop_duplicates())
    yipranma = float((m["adet"].to_numpy() * alis[m["sku"].to_numpy()]).sum()) * paket.yipranma_orani
    return {"adet": adet, "rota": rota,
            "tl": adet * paket.toplama_birim_tl + rota * paket.kargo_rota_tl + yipranma}


def seviye(k: sim.Kosu, w, olay: sb.Olay) -> dict:
    """Bir koşunun penceredeki toplamları."""
    sez_c, sez_s, m = _ozellik(w, olay)
    s = k.tablo["satis"]
    h, adet, tutar = (s[a].to_numpy() for a in ("hucre", "adet", "tutar"))
    alis = w.urunler["alis_fiyati"].to_numpy(dtype=float)[w.hucre_sku[h]]
    sez = sez_c[h]
    mag = w.hucre_magaza[h]
    brut = tutar - adet * alis
    sonuc = {
        "sez_ciro": float(tutar[sez].sum()), "sez_adet": int(adet[sez].sum()),
        "dev_ciro": float(tutar[~sez].sum()), "dev_kar": float(brut[~sez].sum()), "dev_adet": int(adet[~sez].sum()),
        "magaza_ciro": np.bincount(mag, weights=tutar, minlength=len(w.magazalar)),
        "magaza_sez_ciro": np.bincount(mag[sez], weights=tutar[sez], minlength=len(w.magazalar)),
        "magaza_sez_adet": np.bincount(mag[sez], weights=adet[sez], minlength=len(w.magazalar)),
    }
    for ad, p in sb.PAKETLER.items():
        sonuc[f"tasima_{ad}"] = tasima(k.tablo["sevkiyat"], w, p)["tl"]
    v = k.tablo["sevkiyat"]
    sonuc["rota"] = tasima(v, w, sb.PAKETLER["orta"])["rota"]
    sonuc["sevk_adet"] = int(v["adet"].sum())
    tip = {"acilis": "acilis_transferi", "kapanis": "kapanis_transferi"}[olay.tur]
    o = v[(v["tip"].astype(str) == tip) & ((v["hedef"] == m) if olay.tur == "acilis" else (v["kaynak"] == m))]
    sonuc["transfer"] = o
    os_ = sez_s[o["sku"].to_numpy()]
    oa = o["adet"].to_numpy()
    karsi = (o["kaynak"] if olay.tur == "acilis" else o["hedef"]).to_numpy()
    sonuc["transfer_sez"] = int(oa[os_].sum())
    sonuc["transfer_dev"] = int(oa[~os_].sum())
    sonuc["transfer_sez_magaza"] = int(oa[os_ & (karsi >= 0)].sum())
    sonuc["transfer_rota"] = len(np.unique(karsi[karsi >= 0]))
    return sonuc


def karsilanmayan(t: sim.Taban, k: sim.Kosu, w, olay: sb.Olay) -> dict:
    """Olayın mağazasında talep − kendi rafından satış (ikameyle gelen satış hariç). Açılışta ilk 84 gün, kapanışta
    karardan kapanışa. Talep kollar arasında aynıdır (aynı müşteri, aynı indirim)."""
    sez_c, _, m = _ozellik(w, olay)
    bas = sim.olay_gunu(w, olay) if olay.tur == "acilis" else k.bas
    bit = min(bas + ILK_GUN, k.bit) if olay.tur == "acilis" else sim.olay_gunu(w, olay)
    sonuc = {}
    def topla(d, artan=True):
        g, h = d["gun"].to_numpy(), d["hucre"].to_numpy()
        a = d["adet"].to_numpy()
        v = (g >= bas) & (g < bit) & (w.hucre_magaza[h] == m) & (a > 0)
        return np.array([a[v & sez_c[h]].sum(), a[v & ~sez_c[h]].sum()], dtype=np.int64)
    talep = topla(t.talep)
    kendi = topla(k.tablo["satis"]) - topla(k.tablo["ikame_satis"])
    for i, ad in enumerate(("sez", "dev")):
        sonuc[f"talep_{ad}"] = int(talep[i])
        sonuc[f"karsilanmayan_{ad}"] = int(talep[i] - kendi[i])
    return sonuc


def korunum(t: sim.Taban, k: sim.Kosu, w, olay: sb.Olay) -> None:
    """Koşu geçerli mi: karardan önce tabanla aynı; satılan + kalan sezonluk mal tabanla aynı arzdan; kapanan mağaza
    boş."""
    b = t.kosu(olay, w)
    if k.onceki != b.onceki:
        raise RuntimeError(f"{olay.magaza}/{k.ad}/y{k.yol}: karardan önce taban koşudan ayrılıyor")
    if olay.tur == "acilis" and (n := erken_donen(w, sim.magaza_indisi(w, olay.magaza), k.tablo["sevkiyat"])):
        raise RuntimeError(f"{olay.magaza}/{k.ad}/y{k.yol}: {n} adet açılıştan önce varıp depoya döndü")
    if k.son_stok is None:
        return
    if (k.son_stok < 0).any() or (k.son_depo < 0).any():
        raise RuntimeError(f"{olay.magaza}/{k.ad}/y{k.yol}: negatif stok")
    if olay.tur == "kapanis":
        m = sim.magaza_indisi(w, olay.magaza)
        if k.son_stok[w.hucre_magaza == m].sum() != 0:
            raise RuntimeError(f"{olay.magaza}/{k.ad}/y{k.yol}: kapanan mağazada mal kaldı")


def sezonluk_varlik(k: sim.Kosu, w) -> int:
    """Pencerede satılan + pencere sonunda kalan (raf, depo, yolda) sezonluk adet: kollar arasında aynı olmalı."""
    sez_o = w.optionlar["sezonluk"].to_numpy(dtype=bool)
    s = k.tablo["satis"]
    satilan = s["adet"].to_numpy()[sez_o[w.hucre_option[s["hucre"].to_numpy()]]].sum()
    return int(satilan + k.son_stok[sez_o[w.hucre_option]].sum() + k.son_depo[sez_o[w.sku_option]].sum())


FARKLAR = ("sez_ciro", "sez_adet", "dev_ciro", "dev_kar", "dev_adet", "sevk_adet", "rota",
           "tasima_dusuk", "tasima_orta", "tasima_yuksek")


def olc(t: sim.Taban, k: sim.Kosu, w, olay: sb.Olay) -> dict:
    """Tek satırlık sonuç: farklar (kol − Lumoda), net kazanç, karşılanmayan talep, transferin dökümü."""
    korunum(t, k, w, olay)
    b = t.kosu(olay, w)
    x, y = seviye(k, w, olay), seviye(b, w, olay)
    r = {"olay": olay.magaza, "kol": k.ad, "yol": k.yol, "bas": k.bas, "bit": k.bit}
    r |= {f"d_{a}": x[a] - y[a] for a in FARKLAR}
    for p in sb.PAKETLER:
        r[f"net_{p}"] = r["d_sez_ciro"] + r["d_dev_kar"] - r[f"d_tasima_{p}"]
    r["net_sez"] = r["d_sez_ciro"] - r["d_tasima_orta"]
    r |= {a: x[a] for a in ("transfer_sez", "transfer_dev", "transfer_sez_magaza", "transfer_rota")}
    kr = karsilanmayan(t, k, w, olay)
    r |= kr
    # Mağaza rolleri: olayın mağazası, transferin öteki ucundaki mağazalar, online, kalanı
    m = sim.magaza_indisi(w, olay.magaza)
    fark, fark_s = x["magaza_ciro"] - y["magaza_ciro"], x["magaza_sez_ciro"] - y["magaza_sez_ciro"]
    uc = x["transfer"]["kaynak" if olay.tur == "acilis" else "hedef"].to_numpy()
    uc = np.unique(uc[uc >= 0])
    onl = (w.magazalar["tip"] == "Online").to_numpy()
    rol = np.full(len(w.magazalar), 3)
    rol[onl] = 2
    rol[uc] = 1
    rol[m] = 0
    for i, ad in enumerate(("kendi", "uc", "online", "kalan")):
        r[f"d_ciro_{ad}"] = float(fark[rol == i].sum())
        r[f"d_sez_{ad}"] = float(fark_s[rol == i].sum())
    r["varlik"] = sezonluk_varlik(k, w) if k.son_stok is not None else None
    return r

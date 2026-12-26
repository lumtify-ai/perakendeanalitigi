"""Aynı mal ölçümü: depoya giren sürekli mal bütün senaryolarda A0'ınki, yalnız teslim günü değişir.

Lumoda'nın sürekli tedarik kuralı (`v4.motor.durum.surekli_tedarik`) siparişi son 56 günün satışına göre büyütür ya da
küçültür; satış stokla kısıtlıdır, küçük bir fark kendini besler. Senaryonun brüt kâr farkına böylece teslim gününün değil,
sipariş zincirinin farkı girer. Burada A0'ın sürekli siparişleri yolda bir kez kaydedilir (option, günler, SKU'lar, adetler,
tedarikçi), öteki senaryolarda kural çağrılmadan aynen verilir. RPT, ilk alım, ilk dağıtım, replenishment, talep, kalite ve
iadeler motorundur. Ölçüm manşet koşusundan sonra eklendi.

Sınırı: daha hızlı teslim daha çok sattırırsa depoya onun için ek sürekli mal gelmez.

Motorun kopyası `gecikme`'ninki gibi kurulur ve onun iki seçeneğini de taşır: habersiz gecikme ve bilinen ek gün.
"""

from __future__ import annotations

import dataclasses
import gc
import hashlib
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import numpy as np
import pandas as pd
from perakende_veri.v4.dunya import Dunya
from perakende_veri.v4.magaza import Olcek
from perakende_veri.v4.motor import dongu
from perakende_veri.v4.sabitler import BASLANGIC
from perakende_veri.v4.takvim import gun_indisi

from . import gecikme, satis
from . import sabitler as s
from .altyapi import oku_json, yaz_json
from .satis_isi import Vektor, _dunya

SUREKLI_SATIRI = "surekli_tedarik(w, z, d, sezonluk, L_o, moq_o, ted, option_skulari, siparis_ekle)"  # kuralın çağrısı
SIPARIS_ALANLARI = ("option", "siparis_gun", "planlanan_gun", "gerceklesen_gun", "skular", "adetler", "tedarikci")
GRUPLAR = ("devamlı", "sezonluk")
OLCULER = ("tutar", "adet", "maliyet", "kayip_adet", "sevk_adet")


# ---------------------------------------------------------------------------
# Motor
# ---------------------------------------------------------------------------


def surekli_siparisler(ham: Mapping) -> list[dict]:
    """Koşunun sürekli siparişleri, verildikleri sırayla. Teslimde eklenen alanlar (kalite, sıra no) girmez."""
    def duz(x):
        return x.tolist() if isinstance(x, np.ndarray) else int(x)
    return [{"tip": "surekli", **{k: duz(x[k]) for k in SIPARIS_ALANLARI}} for x in ham["siparis"] if x["tip"] == "surekli"]


def oynatan_simule_et() -> Callable:
    """`f(dunya, siparisler, gecikme, yol_eki, **ayar)`: `simule_et(dunya, **ayar)`, sürekli tedarik kuralı yerine `siparisler`;
    öteki ikisi `gecikme.gecikmeli_simule_et`'inkidir."""
    kaynak = gecikme.KAYNAK.read_text(encoding="utf-8")
    for satir, yeni in ((gecikme.SATIR, f"{gecikme.SATIR} + EK_GUN[m]"), (gecikme.YOL_SATIRI, f"{gecikme.YOL_SATIRI} + YOL_EKI"),
                        (SUREKLI_SATIRI, "SUREKLI(z, d, siparis_ekle)")):
        if kaynak.count(satir) != 1:
            raise RuntimeError(f"motorda {satir!r} tam bir kez beklenir, {kaynak.count(satir)} kez var: motor değişmiş")
        kaynak = kaynak.replace(satir, yeni)
    kod = compile(kaynak, f"{gecikme.KAYNAK.name} (aynı mal)", "exec")

    def simule_et(dunya, siparisler: Sequence[Mapping], gecikme_: np.ndarray, yol_eki: np.ndarray, **ayar) -> dict:
        bekleyen: dict[int, list[Mapping]] = {}
        for x in siparisler:
            bekleyen.setdefault(x["siparis_gun"], []).append(x)

        def surekli(z, d, siparis_ekle) -> None:
            for x in bekleyen.pop(d, ()):
                siparis_ekle({"tip": "surekli", **{k: np.array(x[k], dtype=np.int64) if k in ("skular", "adetler") else x[k]
                                                   for k in SIPARIS_ALANLARI}})
                z.surekli_sayisi[x["option"]] += 1

        ad = {"__name__": f"{dongu.__name__}_ayni_mal", "__package__": dongu.__package__, "EK_GUN": gecikme_, "YOL_EKI": yol_eki,
              "SUREKLI": surekli}
        exec(kod, ad)
        ham = ad["simule_et"](dunya, **ayar)
        if bekleyen:
            raise RuntimeError(f"{sum(map(len, bekleyen.values()))} sürekli sipariş oynatılmadı, ilk gün {min(bekleyen)}")
        return ham

    return simule_et


def oynat(senaryo: satis.Senaryo, dunya: Dunya, son_gun, yol: int, siparisler: Sequence[Mapping]) -> dict:
    """`satis.simule`, sürekli siparişler `siparisler` iken. Dünya, tohum ve gün sayısı orada olduğu gibi kurulur."""
    kisa = [min(g, max(satis.GUN_KM)) for g in senaryo.gun]
    w = dataclasses.replace(dunya, depo_mesafe_km=np.array([satis.GUN_KM[g] for g in kisa]))
    return oynatan_simule_et()(w, siparisler, np.array(senaryo.gecikme), np.array(senaryo.gun) - kisa, gun_sayisi=gun_indisi(son_gun) + 1,
                               talep_tohumu=s.TALEP_TOHUM_TABANI + yol if yol else None)


# ---------------------------------------------------------------------------
# Denetimler
# ---------------------------------------------------------------------------


def iz(ham: Mapping) -> dict[str, str]:
    """Tablo -> içeriğinin özeti (satır sırası, sütunlar ve tipler dahil); siparişler ve son durum da."""
    def ozet(parcalar) -> str:
        h = hashlib.sha256()
        for ad, x in parcalar:
            x = np.asarray(x)
            h.update(f"{ad} {x.dtype} {x.shape}".encode())
            h.update("\0".join(map(str, x)).encode() if x.dtype == object else np.ascontiguousarray(x).tobytes())
        return h.hexdigest()[:16]
    izler = {ad: ozet((c, x[c].to_numpy()) for c in x.columns) for ad, x in ham.items() if isinstance(x, pd.DataFrame)}
    return izler | {"siparis": ozet((k, np.asarray(v)) for x in ham["siparis"] for k, v in x.items()), "son_durum": ozet(ham["son_durum"].items())}


def korunum_farki(ham: Mapping, dunya: Dunya) -> np.ndarray:
    """SKU başına: depoya giren sağlam mal − (net satış + mağazada, depoda ve yolda kalan). Her SKU'da sıfır olmalıdır."""
    n = len(dunya.urunler)
    fark = np.zeros(n, dtype=np.int64)
    for x in ham["siparis"]:
        if x["gerceklesen_gun"] < ham["gun_sayisi"]:  # teslim alınmış
            fark[x["skular"]] += x["adetler"] - x["hatali"]
    d, t = ham["son_durum"], ham["satis"]
    np.subtract.at(fark, dunya.hucre_sku[t["hucre"].to_numpy()], t["adet"].to_numpy())
    np.subtract.at(fark, dunya.hucre_sku, d["magaza_stok"] + d["yolda_hucre"])
    return fark - d["depo"] - d["yolda_depo"]


def gunleri_denetle(kayit: Mapping, asil: Mapping) -> None:
    """Kaydın gün gün toplamı, vakanın satış kaydınınkidir (`satis.ozetle`; o daha uzun koşmuş olabilir)."""
    a, b = (pd.DataFrame(x["gunluk"]).groupby("tarih")[list(OLCULER)].sum() for x in (kayit, asil))
    if not np.allclose(a, b.reindex(a.index), rtol=1e-9, atol=1e-6):
        raise RuntimeError("motorun koşusu saklanan satış kaydıyla aynı değil")


# ---------------------------------------------------------------------------
# Özet ve iş
# ---------------------------------------------------------------------------


def ozetle(ham: Mapping, dunya: Dunya, son_gun, dilimler: Sequence[tuple[str, str]]) -> dict:
    """`gunluk`: her gün ve grup (devamlı, sezonluk) için `satis.ozetle`'nin ölçüleri, online dahil. `devamli_option`: devamlı
    option başına `brut_kar_<i>`, `dilimler[i]`'nin toplamı (yıla çevrilmez)."""
    bas = gun_indisi(BASLANGIC)
    tarih = pd.date_range(BASLANGIC, son_gun)
    n, opt = len(tarih), dunya.optionlar
    sezonluk = opt["sezonluk"].to_numpy(dtype=bool)

    def al(ad: str, *sutunlar: str) -> list[np.ndarray]:
        t = ham[ad]
        icinde = t["gun"].to_numpy() >= bas
        return [t["gun"].to_numpy()[icinde] - bas, *(t[c].to_numpy()[icinde] for c in sutunlar)]

    def topla(gun: np.ndarray, option: np.ndarray, deger: np.ndarray) -> np.ndarray:
        return np.bincount(gun * 2 + sezonluk[option], weights=deger, minlength=2 * n)

    gun, hucre, adet, tutar = al("satis", "hucre", "adet", "tutar")
    option = dunya.hucre_option[hucre]
    maliyet = adet * dunya.urunler["alis_fiyati"].to_numpy(dtype=float)[dunya.hucre_sku[hucre]]
    g = {"tutar": topla(gun, option, tutar), "adet": topla(gun, option, adet), "maliyet": topla(gun, option, maliyet)}
    devamli = {"option_id": opt["option_id"].to_numpy()[~sezonluk].tolist()}
    for i, dilim in enumerate(dilimler):
        b, e = (gun_indisi(t) - bas for t in dilim)
        icinde = (gun >= b) & (gun <= e)
        devamli[f"brut_kar_{i}"] = np.bincount(option[icinde], weights=(tutar - maliyet)[icinde], minlength=len(opt))[~sezonluk].tolist()
    gun, hucre, adet = al("gizli_kayip", "hucre", "adet")
    g["kayip_adet"] = topla(gun, dunya.hucre_option[hucre], adet)
    gun, kaynak, hedef, sku, adet = al("sevkiyat", "kaynak", "hedef", "sku", "adet")
    x = (kaynak < 0) & (hedef >= 0)
    g["sevk_adet"] = topla(gun[x], dunya.sku_option[sku[x]], adet[x])
    return {"gunluk": {"tarih": np.repeat(tarih.strftime("%Y-%m-%d"), 2).tolist(), "grup": list(GRUPLAR) * n,
                       **{k: (v.astype(np.int64) if k.endswith("adet") else v).tolist() for k, v in g.items()}},
            "devamli_option": devamli}


def grup(kayit: Mapping, ad: str | None) -> dict:
    """Kaydın bir grubu (`None`: ikisi), `satis.yillik` ve `topla.satis_tablosu`'nun okuduğu biçimde."""
    g = pd.DataFrame(kayit["gunluk"]).rename(columns={"grup": "kanal"})
    return {"imza": kayit["imza"], "gunluk": (g if ad is None else g[g.kanal == ad].reset_index(drop=True)).to_dict("list")}


def is_(v: Vektor, son_gun: str, yol: int, dilimler: Sequence[tuple[str, str]], hedef: Path, a0: Path | None = None, esit: bool = False,
        kayitli: Path | None = None, olcek: Olcek = Olcek.TAM) -> None:
    """Bir koşu, denetimleri ve kaydı; denetim tutmazsa dosya yazılmaz.

    `a0` yoksa motorun kendisi koşar, siparişleri ve `iz`'i kayda girer; varsa o kaydın siparişleri oynatılır. `esit`: sonuç
    A0'ın kendisi olmalıdır, bütün tablolarıyla. `kayitli`: aynı günlerin saklanan satış koşusu, gün gün tutmalıdır."""
    ilk = None if a0 is None else oku_json(a0)
    dunya = _dunya(olcek)
    sen = satis.senaryo(v.kimlik, dunya, dict(v.gun), dict(v.gecikme))
    ham = satis.simule(sen, dunya, son_gun, yol) if ilk is None else oynat(sen, dunya, son_gun, yol, ilk["siparis"])
    if korunum_farki(ham, dunya).any():
        raise RuntimeError("mal korunmuyor: giren mal satılan ve kalana eşit değil")
    kayit = {"imza": sen.imza, "yol": yol, **ozetle(ham, dunya, son_gun, dilimler)}
    siparis = surekli_siparisler(ham)
    if ilk is None:
        kayit |= {"siparis": siparis, "iz": iz(ham)}
    elif siparis != ilk["siparis"]:
        raise RuntimeError("sürekli siparişler A0'ınkiyle aynı değil")
    if esit and iz(ham) != ilk["iz"]:
        raise RuntimeError(f"kendi siparişleriyle koşan A0 motorun kendisi değil: {[t for t, x in iz(ham).items() if x != ilk['iz'][t]]}")
    if kayitli is not None:
        gunleri_denetle(kayit, oku_json(kayitli))
    yaz_json(kayit, hedef)
    del ham
    gc.collect()

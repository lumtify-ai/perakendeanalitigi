"""Gebze depo modeli: bolgeler, lokasyonlar, yurume metrigi, Lumoda yerlesimi.

Geometri (sabitler.py'de olculer, gerekce orada). Koordinatlar metre; y = 0
ve y = KORIDOR_BOYU_M iki ara koridorun eksenidir. Toplama (16) ve rezerv (14)
koridorlari tek bir paralel koridor ailesidir: x ekseninde 3 m arayla, hepsi
y yonunde uzar ve iki ara koridoru paylasir. Bolge disi noktalar (P-SEVK,
P-IADE) on ara koridora (y = 0) bir kol (stub) ile baglidir.

Yurume metrigi, bu yaya agindaki EN KISA YOL uzunlugudur (gercek bir grafik
metrigi, bu yuzden simetri ve ucgen esitsizligi kendiliginden saglanir):
  - ayni koridor (ayni x): |y_a - y_b|;
  - farkli koridor: |x_a - x_b| + min(y_a + y_b, 2L - y_a - y_b);
  - bolge disi nokta (kol uzunlugu s_c = |y_p - c|, c in {0, L}): her iki ara
    koridordan en kisasi, min_c(|y_a - c| + |x_a - x_p| + s_c). Iki nokta
    arasi min_c(s_c + |x_p - x_q| + s'_c) (onlar tek x'te degil, ara koridorda
    bulusur; dogrudan kestirme yok).

Lumoda yerlesimi (spec §5): ana sezon (SS/AW) basinda yeniden kurulur; her
aralikta aktif urunler (alt_kategori, urun_id) sirasiyla toplama gozlerine
lokasyon_no sirasiyla dizilir. lokasyon_no sirasi: koridor, raf (on arkadan),
seviye (zemin -> yukari), goz. Hiz gozetilmez: kategori sirasi tek kuraldir.
Rezerve urun konmaz.
"""

import numpy as np
import pandas as pd

from .sabitler import (
    DEPO_BOLGELERI,
    DEPO_KORIDOR_ARALIGI_M,
    DEPO_KORIDOR_BOYU_M,
    DEPO_NOKTALARI,
    PENCERE,
    REZERV_BAY_M,
    REZERV_GOZ,
    REZERV_GOZ_DM3,
    REZERV_KORIDOR,
    REZERV_RAF,
    REZERV_SEVIYE,
    TAM_EN_KALABALIK_AKTIF_SKU,
    TOPLAMA_BAY_M,
    TOPLAMA_GOZ,
    TOPLAMA_GOZ_DM3,
    TOPLAMA_KORIDOR,
    TOPLAMA_RAF,
    TOPLAMA_SEVIYE,
)

KORIDOR_BOYU_M = DEPO_KORIDOR_BOYU_M
ERTESI_GUN = np.timedelta64(1, "D")

__all__ = [
    "DEPO_NOKTALARI", "KORIDOR_BOYU_M", "TAM_EN_KALABALIK_AKTIF_SKU",
    "depo_bolge_tablosu", "depo_lokasyon_uret", "yurume_m", "tur_yurume_m",
    "yerlesim_araliklari", "aktif_urunler", "lumoda_yerlesim", "lokasyon_ata",
]


def depo_bolge_tablosu() -> pd.DataFrame:
    return pd.DataFrame(
        [(b, *v) for b, v in DEPO_BOLGELERI.items()],
        columns=["bolge", "x0", "y0", "x1", "y1"],
    )


def _bolge_lokasyonlari(bolge: str, kod: str, ilk_koridor: int, n_koridor: int, n_raf: int,
                        bay_m: float, n_seviye: int, n_goz: int, hacim: float,
                        ilk_x: float, ilk_no: int) -> pd.DataFrame:
    kor, raf, sev, goz = np.meshgrid(
        np.arange(1, n_koridor + 1), np.arange(1, n_raf + 1),
        np.arange(1, n_seviye + 1), np.arange(1, n_goz + 1), indexing="ij")
    kor, raf, sev, goz = (a.ravel() for a in (kor, raf, sev, goz))  # C sirasi = fill sirasi
    return pd.DataFrame({
        "lokasyon_id": [f"{kod}{k:02d}-{r:02d}-{s}-{g}" for k, r, s, g in zip(kor, raf, sev, goz)],
        "lokasyon_no": ilk_no + np.arange(kor.size),
        "bolge": bolge,
        "koridor": kor.astype(int),
        "raf": raf.astype(int),
        "seviye": sev.astype(int),
        "goz": goz.astype(int),
        "x": ilk_x + (kor - 1) * DEPO_KORIDOR_ARALIGI_M + DEPO_KORIDOR_ARALIGI_M / 2,
        "y": (raf - 0.5) * bay_m,
        "hacim_dm3": float(hacim),
    })


def depo_lokasyon_uret() -> pd.DataFrame:
    """Toplama (tum raf gozleri) ve rezerv (palet gozleri) lokasyonlari; belirlenimci.

    Sutunlar: lokasyon_id, lokasyon_no, bolge, koridor, raf, seviye, goz, x, y, hacim_dm3.
    `koridor` bolge icinde 1'den baslar; ayni x = ayni koridor.
    """
    top = _bolge_lokasyonlari("toplama", "T", 1, TOPLAMA_KORIDOR, TOPLAMA_RAF, TOPLAMA_BAY_M,
                              TOPLAMA_SEVIYE, TOPLAMA_GOZ, TOPLAMA_GOZ_DM3,
                              DEPO_BOLGELERI["toplama"][0], 0)
    rez = _bolge_lokasyonlari("rezerv", "R", 1, REZERV_KORIDOR, REZERV_RAF, REZERV_BAY_M,
                              REZERV_SEVIYE, REZERV_GOZ, REZERV_GOZ_DM3,
                              DEPO_BOLGELERI["rezerv"][0], len(top))
    return pd.concat([top, rez], ignore_index=True)


# --- Yurume metrigi ----------------------------------------------------------
def _koordinat(ids: np.ndarray, lokasyon: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """`(x, y, nokta_mi)`; lokasyon_id'lerden (koridor gozleri ve DEPO_NOKTALARI)."""
    ids = np.asarray(ids)
    tablo = pd.concat([
        lokasyon[["lokasyon_id", "x", "y"]],
        pd.DataFrame([(k, x, y) for k, (x, y) in DEPO_NOKTALARI.items()],
                     columns=["lokasyon_id", "x", "y"]),
    ], ignore_index=True)
    sira = pd.Index(tablo.lokasyon_id).get_indexer(ids)
    if (sira < 0).any():
        raise ValueError(f"bilinmeyen lokasyon_id: {list(ids[sira < 0][:5])}")
    return tablo.x.to_numpy()[sira], tablo.y.to_numpy()[sira], np.isin(ids, list(DEPO_NOKTALARI))


def yurume_m(lok_a: np.ndarray, lok_b: np.ndarray, lokasyon: pd.DataFrame) -> np.ndarray:
    """Eleman eleman yurume mesafesi (m); girdiler `lokasyon_id` dizileri."""
    L = KORIDOR_BOYU_M
    xa, ya, pa = _koordinat(lok_a, lokasyon)
    xb, yb, pb = _koordinat(lok_b, lokasyon)
    dx = np.abs(xa - xb)
    # koridor ici/arasi (iki nokta da bir koridorda)
    ayni = (dx < 1e-9) & ~pa & ~pb
    arasi = dx + np.minimum(ya + yb, 2 * L - ya - yb)
    d = np.where(ayni, np.abs(ya - yb), arasi)
    # en az biri bolge disi nokta: kol uzunlugu |y| (on) ya da |y - L| (arka); koridor
    # gozunun kendi y'si de ayni bicimde ara koridora olan uzakligidir.
    nokta = pa | pb
    if nokta.any():
        via_on = np.abs(ya) + dx + np.abs(yb)
        via_arka = np.abs(ya - L) + dx + np.abs(yb - L)
        d = np.where(nokta, np.minimum(via_on, via_arka), d)
    # ayni kimlik her zaman 0 (nokta icin de)
    d = np.where(np.asarray(lok_a) == np.asarray(lok_b), 0.0, d)
    return d


def tur_yurume_m(sira: list[str], lokasyon: pd.DataFrame) -> float:
    """P-SEVK'ten baslayip `sira`yi izleyip P-SEVK'e donen toplam yurume (m)."""
    if len(sira) == 0:
        return 0.0
    yol = np.array(["P-SEVK", *sira, "P-SEVK"])
    return float(yurume_m(yol[:-1], yol[1:], lokasyon).sum())


# --- Yerlesim araliklari ve aktif urunler -------------------------------------
def yerlesim_araliklari(sezon: pd.DataFrame) -> pd.DataFrame:
    """Gecerlilik araliklari: `aralik_no, gecerli_bas, gecerli_bit` (iki uc dahil).

    Yerlesim her ana sezonun (SS/AW) ILK dalga lansmaninda (sezon kodu basina en
    erken `lansman_tarihi`) yeniden kurulur; pencere basindan once baslamis
    sezon (AW22) yeni sinir yaratmaz. Ilk aralik PENCERE[0]'da baslar, son aralik
    PENCERE[1]'de biter.
    """
    ilk = sezon.groupby("sezon_kodu").lansman_tarihi.min()
    sinir = sorted({d for d in ilk if PENCERE[0] < d <= PENCERE[1]})  # ayni gun iki lansman tek sinir
    bas = [PENCERE[0], *sinir]
    bit = [*(d - ERTESI_GUN for d in sinir), PENCERE[1]]
    return pd.DataFrame({
        "aralik_no": np.arange(len(bas)),
        "gecerli_bas": pd.to_datetime(bas).astype("datetime64[ns]"),
        "gecerli_bit": pd.to_datetime(bit).astype("datetime64[ns]"),
    })


def _aralik_no(tarih, araliklar: pd.DataFrame) -> np.ndarray:
    """Her tarih icin aralik_no; aralik disi -1."""
    bas = araliklar.gecerli_bas.to_numpy("datetime64[ns]")
    bit = araliklar.gecerli_bit.to_numpy("datetime64[ns]")
    t = np.asarray(tarih, dtype="datetime64[ns]")
    i = np.searchsorted(bas, t, side="right") - 1
    ok = (i >= 0) & (t <= bit[np.clip(i, 0, None)])
    return np.where(ok, araliklar.aralik_no.to_numpy()[np.clip(i, 0, None)], -1)


def aktif_urunler(teslimat_satiri: pd.DataFrame, teslimat: pd.DataFrame,
                  online_satis: pd.DataFrame, online_iade: pd.DataFrame,
                  araliklar: pd.DataFrame) -> pd.DataFrame:
    """`aralik_no, urun_id`: aralikta en az bir magaza toplama satiri (teslimat tarihi),
    online satis satiri ya da online iade gelisi olan urunler. Aralik disi olaylar atilir."""
    ts = teslimat_satiri[["teslimat_id", "urun_id"]].merge(
        teslimat[["teslimat_id", "tarih"]], on="teslimat_id", how="left")
    if ts.tarih.isna().any():
        raise ValueError("teslimat_satiri'nda teslimat'ta olmayan teslimat_id")
    ev = pd.concat([ts[["urun_id", "tarih"]], online_satis[["urun_id", "tarih"]],
                    online_iade[["urun_id", "tarih"]]], ignore_index=True)
    ev["aralik_no"] = _aralik_no(ev.tarih.to_numpy(), araliklar)
    ev = ev[ev.aralik_no >= 0]
    return (ev[["aralik_no", "urun_id"]].drop_duplicates()
            .sort_values(["aralik_no", "urun_id"], kind="stable").reset_index(drop=True))


def lumoda_yerlesim(urun: pd.DataFrame, sezon: pd.DataFrame, aktif: pd.DataFrame,
                    lokasyon: pd.DataFrame) -> pd.DataFrame:
    """`urun_id, gecerli_bas, gecerli_bit, lokasyon_id`: her aralikta aktif urunler
    (alt_kategori, urun_id) sirasiyla toplama gozlerine lokasyon_no sirasiyla."""
    ar = yerlesim_araliklari(sezon).set_index("aralik_no")
    goz = lokasyon[lokasyon.bolge == "toplama"].sort_values("lokasyon_no")
    ids = goz.lokasyon_id.to_numpy()
    kat = urun.set_index("urun_id").alt_kategori
    parcalar = []
    for no, g in aktif.groupby("aralik_no", sort=True):
        if len(g) > len(ids):
            raise ValueError(f"toplama kapasitesi yetmiyor: aralik {no}, {len(g)} aktif urun, "
                             f"{len(ids)} goz")
        g = g.assign(kat=g.urun_id.map(kat))
        if g.kat.isna().any():
            raise ValueError("aktif urun urun tablosunda yok")
        g = g.sort_values(["kat", "urun_id"], kind="stable")
        parcalar.append(pd.DataFrame({
            "urun_id": g.urun_id.to_numpy(),
            "gecerli_bas": ar.gecerli_bas[no], "gecerli_bit": ar.gecerli_bit[no],
            "lokasyon_id": ids[: len(g)],
        }))
    y = pd.concat(parcalar, ignore_index=True)
    y["gecerli_bas"] = y.gecerli_bas.astype("datetime64[ns]")
    y["gecerli_bit"] = y.gecerli_bit.astype("datetime64[ns]")
    return y


def lokasyon_ata(yerlesim: pd.DataFrame, urun_id, tarih) -> np.ndarray:
    """Her (urun_id, tarih) icin gecerli `lokasyon_id`; yerlesimde yoksa NaN (pd.isna ile sinanir).

    Once her tarihin araligi bulunur (`_aralik_no`), sonra (urun_id, aralik_no)
    uzerinde tek anahtarli arama yapilir; satir carpimi yoktur (on milyon
    satirda da bellek satir sayisiyla dogrusaldir).
    """
    ar = (yerlesim[["gecerli_bas", "gecerli_bit"]].drop_duplicates()
          .sort_values("gecerli_bas").reset_index(drop=True))
    ar.insert(0, "aralik_no", np.arange(len(ar)))
    urunler = pd.Index(yerlesim.urun_id.unique())
    k = len(ar)
    y_aralik = _aralik_no(yerlesim.gecerli_bas.to_numpy("datetime64[ns]"), ar)
    y_anahtar = urunler.get_indexer(yerlesim.urun_id).astype(np.int64) * k + y_aralik
    sira = np.argsort(y_anahtar, kind="stable")
    y_anahtar = y_anahtar[sira]
    y_lok = yerlesim.lokasyon_id.to_numpy(object)[sira]

    u = urunler.get_indexer(np.asarray(urun_id)).astype(np.int64)
    a_no = _aralik_no(np.asarray(tarih, dtype="datetime64[ns]"), ar)
    q = u * k + a_no
    yer = np.searchsorted(y_anahtar, q)
    yer_k = np.clip(yer, 0, max(len(y_anahtar) - 1, 0))
    bulundu = (u >= 0) & (a_no >= 0) & (yer < len(y_anahtar)) & (y_anahtar[yer_k] == q)
    sonuc = np.full(len(q), np.nan, dtype=object)
    sonuc[bulundu] = y_lok[yer_k[bulundu]]
    return sonuc

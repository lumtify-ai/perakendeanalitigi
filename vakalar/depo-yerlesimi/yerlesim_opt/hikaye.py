"""Hikâyenin sahnesi, geçiş gecesi, satırların raflara dağılımı ve demo. Hiçbiri kol, ayar ya da manşet seçmez.

- `sahne`: Lumoda en çok istenen ürünleri hangi seviyede tutuyor. **Kural** sonuçlara bakmadan yazıldı: birim ürün × dönemdir
  (Lumoda dönem içinde yer değiştirmez); dönem boyunca en üst seviyede duran tişörtlerden o dönemde en çok satır toplananı
  (eşitlikte erken dönem, sonra ürün kodu). Öyle tişört yoksa aynı kural bütün ürünlerdedir ve `tisort` yanlıştır.
- `gecis`: pencerenin ilk gecesinde kolun taşıdığı ürünler ve bunlardan dönem sonuna kadar satırı beklenmeyenler.
- `dagilim`: satırların seviyelere payı ve satır başına ortalama gidip dönme mesafesi.
- `demo`: tek günün tek saati, iki toplama yöntemi × `DEMO_KOLLARI`, yol 0. Gün, Lumoda yerleşiminde dolu arabanın
  toplama saati medyan güne en yakın olandır; saat, `DEMO_SAATLERI`'nin en çok online sipariş düşenidir (eşitlikte erken
  olan). Turlar o saatte serbest kalan online turlardır (yan vakanın demosu gibi).

Ölçen işlevler `parca.olc_parca`'nın planını kurar. Yalnız sayı üretir, cümle kurmaz; hepsi koşunun sonunda
(`kosucu.blok_olc`) çağrılır.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pandas as pd

from toplama_opt import olcu as tolcu
from toplama_opt import parca as tparca
from toplama_opt.hikaye import demo_toplam, medyana_yakin
from toplama_opt.sabitler import AYIRMA_SN
from toplama_opt.yurume import BOY_DM, KOL_DM, KORIDOR_DM, RAF_DM, SEVK_DM

from . import dizilis, olcu, parca, tasima, yan
from .gecmis import URUN_YOLU
from .kollar import Baglam
from .mesafe import gidis_donus_m

BIR_GUN = dizilis.BIR_GUN
TISORT, UST_SEVIYE = "Tişört", 4
ILK_PAY = 0.2  # "ürünlerin en çok istenen beşte biri"
AD_SUTUNLARI = ["model_adi", "cinsiyet", "alt_kategori", "renk", "beden", "line"]
DEMO_KOLLARI = ("Y0", "Y1", "Y2")
DEMO_SAATLERI = range(10, 15)  # 10:00–15:00 arası


def urun_adlari(yol: Path = URUN_YOLU) -> pd.DataFrame:
    """Ürünün okura söylenen adı: `AD_SUTUNLARI`, `urun_id` indeksli."""
    return pd.read_parquet(yol, columns=["urun_id", *AD_SUTUNLARI]).set_index("urun_id")


def _gun(t) -> str:
    return f"{pd.Timestamp(t):%Y%m%d}"


def _gozler(b: Baglam) -> pd.DataFrame:
    return b.lokasyon.assign(gidis_donus_m=gidis_donus_m(b.lokasyon)).set_index("lokasyon_id")


def donemler(b: Baglam) -> list[tuple[pd.Timestamp, pd.Timestamp, pd.Index]]:
    """Penceredeki dönemler, pencereye kırpılmış: ilk gün, son gün, ürün listesi."""
    return [(bas, min(son, b.pencere[1]), liste) for (bas, son), liste in zip(b.araliklar, b.listeler, strict=True)]


def _satir(b: Baglam, bas, son, liste) -> np.ndarray:
    """Ürün (`liste` sırasında) × gün toplama satırı, iki uç dahil."""
    a, c = b.gunluk.gunler.searchsorted([bas, son + BIR_GUN])
    return b.gunluk.satir[b.gunluk.yer(liste), a:c]


def _ilk_pay(satir: np.ndarray) -> float:
    """En çok satırlı `ILK_PAY` kadar ürünün satır payı."""
    x = np.sort(satir)[::-1]
    return float(x[:round(len(x) * ILK_PAY)].sum() / x.sum())


# ---------------------------------------------------------------------------
# Depo, dağılım, geçiş
# ---------------------------------------------------------------------------


def depo(b: Baglam) -> dict:
    """Toplama gözleri ve sevk alanından gidip dönme mesafeleri; koridor başına ortalama."""
    g = _gozler(b)
    m = g.gidis_donus_m
    return {"goz": len(g), "koridor": int(g.koridor.nunique()), "raf": int(g.raf.nunique()), "seviye": int(g.seviye.nunique()), "seviyede_goz": int(g.goz.nunique()),
            "gidis_donus_m": {"en_az": float(m.min()), "medyan": float(m.median()), "en_cok": float(m.max())},
            "donemler": [{"bas": _gun(bas), "bit": _gun(son), "gun": (son - bas).days + 1, "urun": len(liste)} for bas, son, liste in donemler(b)]}


def dagilim(b: Baglam, d: pd.DataFrame) -> dict:
    """Penceredeki satırların `d` yerleşimindeki seviye payları ve satır başına ortalama gidip dönme mesafesi."""
    x = yan.goz_satiri(d, olcu.pencere_gunluk(b.gunluk, b.pencere))
    g = _gozler(b).loc[x.index]
    pay = x.groupby(g.seviye.to_numpy()).sum().reindex(range(1, UST_SEVIYE + 1), fill_value=0) / x.sum()
    return {"seviye": [float(p) for p in pay], "gidis_donus_m": float((x.to_numpy() * g.gidis_donus_m.to_numpy()).sum() / x.sum())}


def gecis(b: Baglam, d: pd.DataFrame) -> dict:
    """Pencerenin ilk gecesi: listedeki ürün, bunlardan dönem sonuna kadar beklenen satırı 0 olan, taşınan ve taşınanlardan
    beklenen satırı 0 olan."""
    bas, son = b.araliklar[0]
    liste, eski, yeni = b.listeler[0], tasima._gunun(d, bas - BIR_GUN), tasima._gunun(d, bas)
    bos = b.beklenen(bas, son, liste) == 0
    ortak = eski.index.intersection(yeni.index)
    ortak = ortak[ortak.isin(tasima.malli(bas, b.gunluk.once(bas).satir_ilk_gun, b.urun.set_index("urun_id").lansman))]
    tasinan = ortak[(eski[ortak] != yeni[ortak]).to_numpy()]
    return {"liste": len(liste), "beklenmeyen": int(bos.sum()), "tasinan": len(tasinan), "tasinan_beklenmeyen": int(bos[tasinan].sum())}


# ---------------------------------------------------------------------------
# Sahne
# ---------------------------------------------------------------------------


def _goz_kaydi(g: pd.DataFrame, goz: str) -> dict:
    r = g.loc[goz]
    return {"goz": goz, "koridor": int(r.koridor), "raf": int(r.raf), "seviye": int(r.seviye), "gidis_donus_m": float(r.gidis_donus_m)}


def sahne(b: Baglam, adlar: pd.DataFrame, yerlesimler: Mapping[str, Mapping[str, pd.DataFrame]] | None = None) -> dict:
    """Modül belgesindeki kural. `yerlesimler`: yöntem -> kol -> tablo; seçilen ürünün o dönemin ilk günündeki gözü yazılır."""
    g, x, pay, satirsiz, gunler, birinci, tek = _gozler(b), [], [], [], 0, np.zeros(UST_SEVIYE, int), np.zeros(UST_SEVIYE, int)
    ust_satir = np.zeros(UST_SEVIYE)  # her dönemin en çok istenen beşte birinin satırları, seviyeye göre
    for i, (bas, son, liste) in enumerate(donemler(b)):
        gunluk, goz = _satir(b, bas, son, liste), tasima._gunun(b.lumoda, bas).loc[liste]
        satir, seviye = gunluk.sum(axis=1), g.seviye.loc[goz].to_numpy()
        t = pd.DataFrame({"urun": liste, "donem": i, "satir": satir, "goz": goz.to_numpy(), "seviye": seviye})
        t = t.sort_values(["satir", "urun"], ascending=[False, True], ignore_index=True)
        t["sira"] = np.arange(1, len(t) + 1)
        x.append(t)
        ilk = t[:round(len(t) * ILK_PAY)]
        ust_satir += np.bincount(ilk.seviye - 1, weights=ilk.satir, minlength=UST_SEVIYE)
        pay.append(_ilk_pay(satir))
        satirsiz.append(int((satir == 0).sum()))
        dolu = gunluk.sum(axis=0) > 0
        gunler += int(dolu.sum())
        ilk_yer, tek_mi = gunluk[:, dolu].argmax(axis=0), (gunluk[:, dolu] == gunluk[:, dolu].max(axis=0)).sum(axis=0) == 1
        birinci += np.bincount(seviye[ilk_yer] - 1, minlength=UST_SEVIYE)  # eşitlikte ürün kodu küçük olan
        tek += np.bincount(seviye[ilk_yer[tek_mi]] - 1, minlength=UST_SEVIYE)
    x = pd.concat(x, ignore_index=True)
    ust = x[x.seviye == UST_SEVIYE]
    tisort = ust[ust.urun.map(adlar.alt_kategori) == TISORT]
    r = (tisort if len(tisort) else ust).sort_values(["satir", "donem", "urun"], ascending=[False, True, True]).iloc[0]
    bas, son, liste = donemler(b)[r.donem]
    gunluk = _satir(b, bas, son, liste)
    kendi = gunluk[liste.get_loc(r.urun)]
    sira = 1 + (gunluk > kendi).sum(axis=0)  # günün sırası; eşitler aynı sırada
    sira[kendi == 0] = len(liste)
    yogun = int(kendi.argmax())
    butun = x.groupby("urun").satir.sum()
    # bir göze alçak seviyede ve kapıya en yakın: gözlerin karışık sırası önemsiz, uzaklık aynıdır
    yakin = g[g.seviye == 1].gidis_donus_m.idxmin()
    return {
        "tisort": bool(len(tisort)), "urun": r.urun, "ad": {a: str(adlar.at[r.urun, a]) for a in AD_SUTUNLARI},
        "donem": {"bas": _gun(bas), "bit": _gun(son), "gun": len(kendi), "urun": len(liste), "satir": int(gunluk.sum())},
        "satir": int(r.satir), "sira": int(r.sira), "ust_seviye_sirasi": int((ust[ust.donem == r.donem].satir > r.satir).sum()) + 1,
        "lumoda": _goz_kaydi(g, r.goz), "yakin": _goz_kaydi(g, yakin),
        "gun": {"birinci": int((sira == 1).sum()), "ilk_on": int((sira <= 10).sum()), "en_iyi_sira": int(sira.min()),
                "yogun_gun": _gun(bas + yogun * BIR_GUN), "yogun_satir": int(kendi[yogun]), "yogun_sira": int(sira[yogun])},
        "pencere": {"satir": int(butun[r.urun]), "sira": int((butun > butun[r.urun]).sum()) + 1, "urun": len(butun),
                    "seviyeler": x[x.urun == r.urun].seviye.tolist()},
        "kollar": {y: {ad: _goz_kaydi(g, tasima._gunun(d, bas).loc[r.urun]) for ad, d in x.items()} for y, x in (yerlesimler or {}).items()},
        "ilk_pay": {"donemler": pay, "satirsiz": satirsiz, "pencere": _ilk_pay(butun.to_numpy()), "seviye": (ust_satir / ust_satir.sum()).tolist()},
        "gunun_birincisi": {"gun": gunler, "seviye": birinci.tolist(), "esit": gunler - int(tek.sum()), "tek": tek.tolist()},
    }


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------


def _ayrintili(p: tparca.Parca, d: pd.DataFrame, yontem: str, oku: tparca.Oku) -> tuple[tolcu.Ayrinti, pd.DataFrame, object]:
    """`parca.olc_parca`'nın yol 0 ölçümü, tur ve emir tablosuyla; ayrıca plan ve girdi."""
    kol, ayar = parca.yontem_kolu(yontem)
    veri, g = tparca.parca_girdisi(p, lambda bas, bit: dizilis.uygula(tolcu.pencere_verisi(oku(bas, bit), bas, bit, AYIRMA_SN), d))
    plan = tparca.parca_plani(kol, ayar, p, g, {})
    return tolcu.ayrintili(plan, tparca.plan_verisi(veri, plan, p, AYIRMA_SN), 0), plan, g


def gun_saatleri(p: tparca.Parca, dosya: Path, yontem: str, oku: tparca.Oku) -> list[float]:
    """Parçanın günlerinin toplayıcı saati, yol 0."""
    t = _ayrintili(p, pd.read_parquet(dosya), yontem, oku)[0].tur
    return ((t.bit_dk - t.bas_dk) / 60).groupby(t.tarih).sum().reindex(p.gunler, fill_value=0.0).tolist()


def _turlar(a: tolcu.Ayrinti, plan: pd.DataFrame, g, saat: int) -> tuple[list[dict], int]:
    """`saat` içinde serbest kalan online turlar, başlama sırasıyla, ve onlardaki geç sipariş. `g` durak (koridor × raf
    sayısı + raf, 0'dan, geziliş sırasıyla), `s` duraktan alınan satırların seviyeleri, `m` metre, `dk` süre, `n` sipariş,
    `b` başlangıç dakikası."""
    gun, e = a.tur.tarih.iloc[0], a.emir.set_index("emir_id")
    st = plan.assign(emir_id=plan.emir_id.astype(object))
    an = st.emir_id.map(e.dusme_dk - 1440 * (gun - e.tarih).dt.days)
    if "serbest_dk" in st:
        an = np.maximum(an, st.serbest_dk)
    t = a.tur[~a.tur.magaza].set_index("tur_no")
    serbest = an.groupby(st.tur_no).max()[t.index]
    t = t[serbest.between(60 * saat, 60 * saat + 60, inclusive="left")].sort_values("bas_dk", kind="stable")
    st = st[st.tur_no.isin(t.index)]
    goz = g.lokasyon.iloc[tolcu._yer(g.lokasyon.lokasyon_id, st.lokasyon_id)]
    durak = np.searchsorted(KORIDOR_DM, np.rint(goz.x.to_numpy() * 10)) * len(RAF_DM) + np.searchsorted(RAF_DM, np.rint(goz.y.to_numpy() * 10))
    duraklar: dict[int, tuple[list, list]] = {no: ([], []) for no in t.index}
    for no, k, seviye in zip(st.tur_no, durak.tolist(), goz.seviye.tolist()):
        gz, sv = duraklar[no]
        if not gz or gz[-1] != k:
            gz.append(k)
            sv.append([])
        sv[-1].append(int(seviye))
    return ([{"g": duraklar[r.Index][0], "s": duraklar[r.Index][1], "m": round(r.yurume_m, 1), "dk": round(r.bit_dk - r.bas_dk, 2),
              "n": int(r.siparis), "b": round(r.bas_dk, 1)} for r in t.itertuples()], int(e.kesimi_kacirdi[st.emir_id.unique()].sum()))


def goz_satirlari(b: Baglam, d: pd.DataFrame, gun: pd.Timestamp) -> list[int]:
    """Her toplama gözündeki (`lokasyon_no` sırasında) ürünün `gun`'den önceki `w` haftadaki satırı; boş gözde 0."""
    y = tasima._gunun(d, gun)
    satir = pd.Series(_satir(b, gun - 7 * b.w * BIR_GUN, gun - BIR_GUN, y.index).sum(axis=1), index=y.to_numpy(object))
    return satir.reindex(b.lokasyon.lokasyon_id, fill_value=0).astype(int).tolist()


def demo_gunu(saatler: pd.Series) -> tuple[pd.Timestamp, float]:
    """Saati bütün günlerin medyanına en yakın gün (eşitlikte erken olan) ve medyan."""
    return medyana_yakin(saatler)


def demo(b: Baglam, saatler: pd.Series, yerlesimler: Mapping[str, Mapping[str, pd.DataFrame]], oku: tparca.Oku) -> tuple[dict, dict]:
    """(demo.json, raporun özeti). `saatler`: gün -> Y0'ın D'deki toplama saati (yol 0); `yerlesimler`: yöntem -> kol ->
    tablo. Gözler `goz_duzeni` = (koridor, raf, seviye, göz) sırasında tek dizidir, sonuncusu en hızlı döner."""
    gun, medyan = demo_gunu(saatler)
    p = tparca.Parca(gun, gun, b.pencere)
    olculer = {y: {ad: _ayrintili(p, d, y, oku) for ad, d in x.items()} for y, x in yerlesimler.items()}
    toplanan = next(iter(olculer["D"].values()))[0].emir
    # günün siparişleri emir tablosundan: vardiyadan sonra düşen ertesi gün toplanır, o günün planında yoktur
    e = oku(gun, gun).tablolar["toplama_emri"]
    e = e[(e.tip == "online") & (e.tarih == gun)]
    saatlik = {h: int((e.dusme_dk // 60 == h).sum()) for h in DEMO_SAATLERI}
    saat = max(DEMO_SAATLERI, key=lambda h: (saatlik[h], -h))
    veri, ozet = {}, {}
    for y, x in olculer.items():
        veri[y], ozet[y] = {}, {}
        for ad, (a, plan, g) in x.items():
            turlar, gec = _turlar(a, plan, g, saat)
            seviye = np.bincount([s for t in turlar for durak in t["s"] for s in durak], minlength=UST_SEVIYE + 1)[1:]
            veri[y][ad] = {"turlar": turlar, "gec": gec, "satir": goz_satirlari(b, yerlesimler[y][ad], gun)}
            ozet[y][ad] = demo_toplam(turlar) | {"gec": gec, "seviye": seviye.tolist(), "gun_saat": a.kirilim["toplayici_saat"]}
    lok = b.lokasyon
    duzen = [int(lok[c].nunique()) for c in ("koridor", "raf", "seviye", "goz")]
    yer = lok[["koridor", "raf", "seviye", "goz"]].to_numpy() - 1
    if len(lok) != np.prod(duzen) or (np.ravel_multi_index(yer.T, duzen) != np.arange(len(lok))).any():
        raise ValueError(f"gözler (koridor, raf, seviye, göz) sırasında değil: {duzen}")
    plan = {"koridor_x": (KORIDOR_DM / 10).tolist(), "raf_y": (RAF_DM / 10).tolist(), "sevk": [SEVK_DM / 10, -KOL_DM / 10], "boy": BOY_DM / 10,
            "goz_duzeni": duzen}
    return ({"gun": _gun(gun), "saat": saat, "hafta": b.w, "depo": plan, "kollar": veri},
            {"gun": _gun(gun), "saat": saat, "gun_sayisi": len(saatler), "gun_saat": float(saatler[gun]), "medyan_saat": medyan,
             "online_dusen": len(e), "online_toplanan": int((toplanan.tip == "online").sum()), "saatlik": {str(h): n for h, n in saatlik.items()}, "kollar": ozet})

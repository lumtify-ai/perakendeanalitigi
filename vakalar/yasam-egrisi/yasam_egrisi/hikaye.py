"""Hikâyenin sahnesi: E1 eğrisinin gerçeğin en çok üstünde kaldığı option × mağaza hücreleri (K10).

    sahne_cizelgesi(e, egri, alt="Kazak", evreler=None) -> DataFrame   saf: bütün hücrelerin ölçümü
    hucre_haftalari(e, egri, option, magaza, dalga)     -> DataFrame   bir hücrenin evre 2 haftaları
    dersi_tasiyanlar(cizelge)                           -> DataFrame   süzgeç: dersi taşıyan hücreler
    sirala(cizelge, tek_option=True)                    -> DataFrame   basılan iki orandan sıralama
    sahne_adaylari(yol=0, sezon="AW24", n=5)            -> DataFrame   yürütücünün seçeceği aday listesi
    e1_egrisi(yol, sezon, ortam=None)                   -> DataFrame   E1'in önbellekteki eğrisi
    konum(cizelge, sahne)                   -> dict   saf: sahnenin havuz içindeki yeri
    kayit(adaylar, cizelge, haftalar, ...)  -> dict   saf: `cikti/sahne.json`'un içeriği
    sahne_kaydi(yol=0, sezon="AW24", n=5)   -> dict   gerçek ölçümden kayıt (hakem + önbellek eğrisi)
    yaz(ortam=None, ...)                    -> Path   kaydı `cikti/sahne.json`'a yazar (CLI)

    cd vakalar/yasam-egrisi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m yasam_egrisi.hikaye   # cikti/sahne.json

**Raporun SAHNE bölümü** bu kayıttan basılır (`rapor.py`): rapor veriyi okumaz ve simülasyon
koşmaz, bu yüzden sahne de öbür ölçümler gibi (`analiz.json`, `oyun.json`) bir JSON'dan gelir.
Kayıt `kod` alanında bu modülün ve `olcutler`in özetini taşır; rapor eski bir kaydı reddeder.
**Sahnenin aday listesinin başı olduğunu ne çiviliyor** (tur 1 incelemesi I1). Kayıt sahneyi **iki
kez okur** (`adaylar[0]` ve aynı hücrenin çizelge satırı), ama **tek kez türetir** (`sirala`nın
başı): raporun o iki kopyayı karşılaştıran korunumu bu yüzden *yazan tarafa göre* yapı gereği
doğrudur ve yalnız eski ya da elle düzenlenmiş bir `sahne.json`'u yakalar. Ölçümün sürüklenmesini
yakalayan şey `tests/test_hikaye.py`'deki `test_sahne_kaydi_adaylarin_ilkini_tasiyor`: diskteki
kaydı `sahne_kaydi` ile canlı yeniden hesaplar, bayt bayt karşılaştırır ve `sahne_adaylari`nın ilk
satırıyla alan alan eşler. Rapor bu zinciri olduğu gibi anlatmak zorundadır.

**Ölçüm tarafındadır** (`tests/test_sizinti.py` `OLCUM_MODULLERI`): `hakem.egilim` üstünden gizli
gerçeği okur, bu yüzden karar modülleri (`egri`, `maruziyet`) bunu içe aktaramaz. Eğriyi üretmez,
ölçümü değiştirmez: `oyun.EGRI_MODULLERI` ve ölçüm özetleri bu dosyayı **görmez** (önbellekteki
eğriler ve `cikti/oyun.json`'daki ölçümler bu dosya eklenince geçersiz olmaz).

**Neden Kazak (F4).** Raporun `kol × alt kategori` tablosunda AW24'ün en ağır alt kategorisi Kazak
(λ0 ağırlığı %23,75) ve `evre 2 yanlılığı × alt kategori` tablosunda E1'in en yanlı olduğu alt
kategori de Kazak (2,344). Sahne bu yüzden Kazak'tan seçilir; `alt` parametresi başka bir alt
kategoriyi de ölçebilir.

**Hücre nedir.** `hakem.egilim`in satırı (mağaza × SKU × hafta) beden düzeyindedir; sahne option
düzeyindedir, bu yüzden bir option'ın bedenleri **toplanır** (`gun` bedenler arasında aynıdır: aynı
option aynı mağazada aynı günlerde açıktır, `gun` bu yüzden `max` ile alınır, `lam0` ve
`lam0_egilim` toplanır).

**Oranlar.** Raporun `evre ÷ pencere` kuralıyla aynı (`olcutler`): pencere karardan önceki 4 hafta,
evre 2 indirim dönemi (`olcutler.EVRELER[sezon][dalga]`, yarı açık hafta aralıkları).

    pencere_hizi   = Σ_pencere lam0_egilim ÷ Σ_pencere gun          (günlük eğilim)
    gercek_oran    = (Σ_evre2 lam0_egilim ÷ Σ_evre2 gun) ÷ pencere_hizi
    e1_oran        = evre 2 eğri ortalaması ÷ pencere eğri ortalaması
    fazla          = e1_oran − gercek_oran                           (ikisi de basıldığı hanede)

Eğri, tüketicinin okuduğu zincirle okunur (alt kategori → üst kategori → line → düz 1): hücrenin
gördüğü E1 eğrisi grubun eğrisidir, bu yüzden `e1_oran` option-dalga düzeyinde aynıdır ve hücreler
arasındaki farkı **gerçek** yapar. Zincir `olcutler`in kendi yardımcılarıyla okunuyor
(`_zincirler`, `_oku`) — kopyalanmıyor: sahnenin okuduğu eğri, raporun ölçtüğü eğriden ayrışamaz.
`fazla` basılan iki orandan (üç ondalık) hesaplanır: aday listesi kendi sütunlarından yeniden
sıralanabilir.

**`fazla_beklenen_adet` ne demek.** (Sütun `satilmayan_adet` adıyla doğdu; yürütücü R29 ile yeniden
adlandırdı. "Satılmayan adet" bir **bakiye** adıdır ve yazıyı "351 adet rafta kaldı" cümlesine
çağırıyordu; ölçülen ise hiç var olmamış talebin adedi.) E1'in evre 2'de **fazladan beklediği
talep**, adet cinsinden:

    fazla_beklenen_adet = Σ_evre2 max(0, e1(h) − gercek(h)) × pencere_λ0_hizi × gun(h)

`e1(h)` ve `gercek(h)` haftanın pencereye göre oranları, `pencere_λ0_hizi` pencerenin günlük λ0'ı
(karakter dahil: talebin gerçek büyüklüğü). Bu bir **stok bakiyesi değil**: simülasyonun sattığı ya
da elde kalan adedi değil, eğriye güvenen planın beklediği ama gerçekte hiç var olmayan talebin
adedi. Yazı bunu böyle söylemek zorunda ("eğri bu kadar adet daha satacağını söyledi, talep yoktu").

**`hafta`** fazlanın en büyük olduğu evre 2 haftasıdır (lansmandan sayılır); `ustte_hafta` fazlanın
pozitif olduğu hafta sayısı, `evre2_hafta` ölçülen evre 2 haftası — ikisi eşitse E1 evre 2 boyunca
hiç gerçeğin altına inmemiş.

**Süzgeç ve sıralama** ayrı tutulur: `sahne_cizelgesi` ölçümdür (bütün hücreler), `dersi_tasiyanlar`
seçimdir (E1 gerçeğin üstünde **ve** fazla beklenen adet ≥ 1: dersi taşımayan hücre sahne olamaz) ve
`sirala` sunumdur.

**Aday listesi option başına tek hücre taşır ve o hücre option'ın EN BÜYÜĞÜdür** (`sirala`: fazlaya
göre sıralayıp `groupby("option_id").head(1)`). Menüde beş ayrı ürün durması için, "aynı sahnenin
beş ölçeği" olduğu için değil: `e1_oran` option-dalga düzeyinde sabittir (eğri grubun eğrisidir),
ama `gercek_oran` **hücreye özgüdür**, yani `fazla` mağazaya göre değişir — ölçülen sahnede aynı
option'ın 24 mağazası arasında 0,033 (tur 1 incelemesi C1: eski not "mağaza yalnız ölçeği
değiştirir" diyordu ve bu, kendi ölçümüyle çürütülüyordu). Aday sıralaması bu yüzden option
maksimumlarının sıralamasıdır ve ardışık iki aday arasındaki fark (ölçülende 0,001) option içi
yayılımın çok altında kalabilir; raporun SAHNE bölümü ikisini de basar.
"""

import argparse
import hashlib
import json
import math
import os
import statistics
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import numpy as np
import pandas as pd
from markdown import kaynak as markdown_kaynak

from yasam_egrisi import hakem, olcutler, oyun
from yasam_egrisi import ortam as ortam_modulu

ALT_KATEGORI = "Kazak"          # F4: AW24'ün en ağır ve E1'in en yanlı alt kategorisi
EGRI_KOLU = "E1"                # sahne bugünkü yöntemin hatasıdır
ORAN_ONDALIK = 3                # raporun ölçüt oranı basamağı
ADET_ONDALIK = 1                # haftalık fazla beklenen adet (hücre toplamı tam sayı)
LAM0_ONDALIK = 1                # λ0 toplamları
EN_AZ_ADET = 1                  # dersi taşıyan hücre: en az bir adet fazla beklenen talep
YUZDELIKLER = (90, 95)          # havuz yüzdelikleri (sahne hangi uçta)
SAHNE_ADI = "sahne.json"
SURUM = 1

SUTUNLAR = ("option_id", "ad", "magaza_id", "magaza_ad", "hafta", "e1_oran", "gercek_oran",
            "fazla_beklenen_adet")
CIZELGE_SUTUNLARI = ("option_id", "magaza_id", "dalga", "hafta", "e1_oran", "gercek_oran", "fazla",
                     "fazla_beklenen_adet", "ustte_hafta", "evre2_hafta", "pencere_lam0",
                     "evre2_lam0", "pencere_gun", "evre2_gun")
HAFTA_SUTUNLARI = ("hafta", "gun", "lam0", "e1_oran", "gercek_oran", "fazla",
                   "fazla_beklenen_adet")
SIRA = ["fazla", "fazla_beklenen_adet", "option_id", "magaza_id"]
SIRA_YONU = [False, False, True, True]
# Sahne kaydını belirleyen kod (rapor özeti tutmayan `sahne.json`'u reddeder): bu modül ve evre
# haftalarıyla eğri okuma zincirini veren `olcutler`
KOD_DOSYALARI = (Path(__file__), Path(olcutler.__file__))


def kod_ozeti(dosyalar=KOD_DOSYALARI) -> str:
    """Sahneyi belirleyen kodun özeti (satır sonu normalize: Windows ↔ Unix aynı özet)."""
    h = hashlib.sha256()
    for d in dosyalar:
        h.update(Path(d).read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()[:16]


def _yuv(x: float, ondalik: int = ORAN_ONDALIK) -> float:
    """Yarım yukarı, ondalık aritmetikle (`rapor.yuv` ile aynı kural)."""
    q = Decimal(1).scaleb(-ondalik)
    return float(Decimal(repr(float(x))).quantize(q, rounding=ROUND_HALF_UP))


def _haftalik(d: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Bir hücrenin hafta eksenine serilmiş (gun, lam0, lam0_egilim) dizileri (eksik hafta sıfır)."""
    t = d.groupby("hafta").agg(gun=("gun", "max"), lam0=("lam0", "sum"),
                               lam0_egilim=("lam0_egilim", "sum"))
    n = int(t.index.max()) + 1
    gun, lam0, egilim = (np.zeros(n) for _ in range(3))
    h = t.index.to_numpy()
    gun[h], lam0[h], egilim[h] = t["gun"].to_numpy(), t["lam0"].to_numpy(), t["lam0_egilim"].to_numpy()
    return gun, lam0, egilim


def _aralik(aralik: tuple[int, int], n: int) -> np.ndarray:
    bas, son = aralik
    h = np.arange(max(int(bas), 0), min(int(son), n))
    return h


def _olc(d: pd.DataFrame, evre: olcutler.Evre, c: np.ndarray) -> tuple[dict, pd.DataFrame] | None:
    """Bir hücrenin ölçümü: `(özet, haftalar)`. **Tek kod yolu**: çizelge satırını da (`özet`) evre 2
    haftalarını da (`haftalar`) burası üretir, böylece basılan haftalar ile basılan özet ayrışamaz.

    `d` hücrenin satırları (hafta × beden), `evre` sezonun evre haftaları, `c` hücrenin gördüğü eğri
    dizisi. Pencerede ya da evre 2'de ölçülen gün yoksa (ya da pencere hızı pozitif değilse) `None`:
    oran tanımsız."""
    gun, lam0, egilim = _haftalik(d)
    n = len(gun)
    hp, h2 = _aralik(evre.pencere, n), _aralik(evre.evre2, n)
    gp, g2 = gun[hp].sum(), gun[h2].sum()
    if gp <= 0 or g2 <= 0:
        return None                       # pencerede ya da evre 2'de ölçülen gün yok: oran yok
    pencere_hizi = egilim[hp].sum() / gp
    pencere_lam0_hizi = lam0[hp].sum() / gp
    if pencere_hizi <= 0:
        return None
    c_pencere = float(np.mean(c[np.clip(np.arange(*evre.pencere), 0, len(c) - 1)]))
    c_evre2 = float(np.mean(c[np.clip(np.arange(*evre.evre2), 0, len(c) - 1)]))
    e1_oran = _yuv(c_evre2 / c_pencere)
    gercek_oran = _yuv((egilim[h2].sum() / g2) / pencere_hizi)
    acik = h2[gun[h2] > 0]
    e1_hafta = c[np.clip(acik, 0, len(c) - 1)] / c_pencere
    gercek_hafta = (egilim[acik] / gun[acik]) / pencere_hizi
    fazla_hafta = e1_hafta - gercek_hafta
    adet_hafta = np.clip(fazla_hafta, 0.0, None) * pencere_lam0_hizi * gun[acik]
    ozet = {
        "hafta": int(acik[int(np.argmax(fazla_hafta))]),
        "e1_oran": e1_oran, "gercek_oran": gercek_oran,
        "fazla": _yuv(e1_oran - gercek_oran),
        "fazla_beklenen_adet": int(_yuv(float(np.sum(adet_hafta)), 0)),
        "ustte_hafta": int((fazla_hafta > 0).sum()), "evre2_hafta": int(len(acik)),
        "pencere_lam0": _yuv(float(lam0[hp].sum()), LAM0_ONDALIK),
        "evre2_lam0": _yuv(float(lam0[h2].sum()), LAM0_ONDALIK),
        "pencere_gun": float(gp), "evre2_gun": float(g2)}
    haftalar = pd.DataFrame({
        "hafta": [int(x) for x in acik],
        "gun": [float(x) for x in gun[acik]],
        "lam0": [_yuv(float(x), LAM0_ONDALIK) for x in lam0[acik]],
        "e1_oran": [_yuv(float(x)) for x in e1_hafta],
        "gercek_oran": [_yuv(float(x)) for x in gercek_hafta],
        # Haftanın fazlası **basılan** iki oranın farkıdır (hücre özetiyle aynı kural): satır
        # raporda elle yeniden kurulabilsin
        "fazla": [_yuv(_yuv(float(a)) - _yuv(float(b))) for a, b in zip(e1_hafta, gercek_hafta)],
        "fazla_beklenen_adet": [_yuv(float(x), ADET_ONDALIK) for x in adet_hafta],
    }, columns=list(HAFTA_SUTUNLARI))
    return ozet, haftalar


def _hazirla(e: hakem.Egilim, egri: pd.DataFrame, alt: str,
             evreler: dict | None) -> tuple[pd.DataFrame, dict, dict]:
    """`(alt kategorinin satırları, eğri zincirleri, evreler)`."""
    sezon = e.bilgi.get("sezon")
    if evreler is None:
        if sezon not in olcutler.EVRELER:
            raise ValueError(f"evre haftaları tanımsız: sezon {sezon!r}; `evreler` verin")
        evreler = olcutler.EVRELER[sezon]
    k = e.tablo[e.tablo["alt_kategori"].astype(str) == alt].copy()
    for sutun in ("option_id", "magaza_id", "ust_kategori"):
        k[sutun] = k[sutun].astype(str)
    return k, olcutler._zincirler(egri), evreler


def sahne_cizelgesi(e: hakem.Egilim, egri: pd.DataFrame, alt: str = ALT_KATEGORI,
                    evreler: dict | None = None) -> pd.DataFrame:
    """`alt` alt kategorisinin her option × mağaza hücresi için modül notundaki ölçümler.

    `e` bir `hakem.Egilim` (gizli gerçeğin eğilimi), `egri` bir kolun eğri tablosu (`E1`).
    `evreler` `{dalga: olcutler.Evre}`; verilmezse sezonun yerleşik tablosu. Süzgeç uygulanmaz:
    dersi taşımayan hücre de çizelgededir (`dersi_tasiyanlar` seçer)."""
    k, zincir, evreler = _hazirla(e, egri, alt, evreler)
    satirlar = []
    for (option, magaza, dalga, ust), d in k.groupby(["option_id", "magaza_id", "dalga",
                                                      "ust_kategori"], sort=True):
        dalga = int(dalga)
        if dalga not in evreler:
            raise ValueError(f"evre tanımsız: dalga {dalga} (tanımlı: {sorted(evreler)})")
        olculen = _olc(d, evreler[dalga], olcutler._oku(zincir, alt, ust, dalga))
        if olculen is None:
            continue
        satirlar.append({"option_id": option, "magaza_id": magaza, "dalga": dalga, **olculen[0]})
    return pd.DataFrame(satirlar, columns=list(CIZELGE_SUTUNLARI))


def hucre_haftalari(e: hakem.Egilim, egri: pd.DataFrame, option_id: str, magaza_id: str,
                    dalga: int, alt: str = ALT_KATEGORI,
                    evreler: dict | None = None) -> pd.DataFrame:
    """Bir hücrenin evre 2 haftaları (`HAFTA_SUTUNLARI`), çizelgeyi üreten **aynı** hesaptan (`_olc`).

    Haftalık oranlar pencereye görelidir (`e1_oran` = eğrinin haftası ÷ eğrinin pencere ortalaması,
    `gercek_oran` = haftanın günlük eğilimi ÷ pencerenin günlük eğilimi) ve üç ondalığa basılmış
    hâlleriyle verilir; `fazla` basılan iki orandan çıkar. Haftalık `fazla_beklenen_adet` hücrenin
    toplamının o haftaya düşen parçasıdır (negatif hafta sıfır sayılır)."""
    k, zincir, evreler = _hazirla(e, egri, alt, evreler)
    d = k[(k["option_id"] == str(option_id)) & (k["magaza_id"] == str(magaza_id))
          & (k["dalga"].astype(int) == int(dalga))]
    if d.empty:
        raise ValueError(f"hücre yok: {option_id} × {magaza_id} dalga {dalga} ({alt})")
    if int(dalga) not in evreler:
        raise ValueError(f"evre tanımsız: dalga {dalga} (tanımlı: {sorted(evreler)})")
    ust = str(d["ust_kategori"].iloc[0])
    olculen = _olc(d, evreler[int(dalga)], olcutler._oku(zincir, alt, ust, int(dalga)))
    if olculen is None:
        raise ValueError(f"hücrenin oranı tanımsız: {option_id} × {magaza_id} dalga {dalga}")
    return olculen[1]


def dersi_tasiyanlar(cizelge: pd.DataFrame) -> pd.DataFrame:
    """Dersi taşıyan hücreler: E1 gerçeğin **üstünde** (`fazla > 0`) **ve** fazladan beklenen talep
    en az bir adet. İkisi birlikte gerekli: işareti ters olan hücre sahnenin dersini anlatmaz,
    adetsiz hücrede anlatılacak bir şey yoktur."""
    return cizelge[(cizelge["fazla"] > 0) & (cizelge["fazla_beklenen_adet"] >= EN_AZ_ADET)].copy()


def sirala(cizelge: pd.DataFrame, tek_option: bool = True) -> pd.DataFrame:
    """`fazla` büyükten küçüğe, eşitlikte fazla beklenen adet büyük olan önce (sonra kimlikler, sıralama
    belirli olsun diye). `tek_option` ise option başına yalnız ilk hücre kalır (modül notu)."""
    s = cizelge.sort_values(SIRA, ascending=SIRA_YONU, kind="mergesort")
    if tek_option:
        s = s.groupby("option_id", sort=False).head(1)
    return s.reset_index(drop=True)


def e1_egrisi(yol: int = 0, sezon: str = "AW24", ortam=None) -> pd.DataFrame:
    """`EGRI_KOLU` kolunun bu (yol, sezon) için **önbellekteki** eğrisi (ölçümle aynı baytlar)."""
    ortam = ortam or ortam_modulu.kur()
    return oyun.egriler_al(int(yol), sezon, [EGRI_KOLU], ortam)[EGRI_KOLU]


def _adlar(optionlar, magazalar) -> tuple[dict, dict]:
    """Yayımlanan ana verilerden option ve mağaza adları. Option adı `model_adi` + `renk` (option =
    model × renk; `urun.ad` beden düzeyindedir), mağaza adı `magaza.ad`. Ana veri yoldan bağımsız."""
    con = markdown_kaynak.baglan()
    try:
        u = con.execute(
            "select option_id::varchar as o, any_value(model_adi)::varchar || ' ' || "
            "any_value(renk)::varchar as ad from urun where option_id in ? group by 1",
            [list(optionlar)]).df()
        m = con.execute("select magaza_id::varchar as m, ad::varchar as ad from magaza "
                        "where magaza_id in ?", [list(magazalar)]).df()
    finally:
        con.close()
    return dict(zip(u["o"], u["ad"])), dict(zip(m["m"], m["ad"]))


def sahne_adaylari(yol: int = 0, sezon: str = "AW24", n: int = 5, e: hakem.Egilim | None = None,
                   egri: pd.DataFrame | None = None) -> pd.DataFrame:
    """Yürütücünün arasından sahneyi seçeceği aday listesi (K10): `alt` kategorisinde E1 eğrisinin
    gerçeğin en çok üstünde kaldığı option × mağaza hücreleri, option başına tek hücre.

    Sütunlar `SUTUNLAR`; `e1_oran` ve `gercek_oran` üç ondalığa basılmış hâlleriyle verilir, yani
    sıralama (`fazla = e1_oran − gercek_oran`) listenin kendi sütunlarından yeniden kurulabilir.
    `e` ve `egri` verilirse yeniden okunmaz (`sahne_kaydi` ikisini de bir kez okur)."""
    e = hakem.egilim(int(yol), sezon) if e is None else e
    egri = e1_egrisi(yol, sezon) if egri is None else egri
    uygun = dersi_tasiyanlar(sahne_cizelgesi(e, egri))
    d = sirala(uygun).head(int(n)).copy()
    option_adlari, magaza_adlari = _adlar(sorted(set(d["option_id"])), sorted(set(d["magaza_id"])))
    d["ad"] = [option_adlari.get(x, x) for x in d["option_id"]]
    d["magaza_ad"] = [magaza_adlari.get(x, x) for x in d["magaza_id"]]
    return d[list(SUTUNLAR)].reset_index(drop=True)


# ---------------------------------------------------------------------------
# Sahne kaydı (`cikti/sahne.json`): raporun SAHNE bölümünün girdisi
# ---------------------------------------------------------------------------


def _yuzdelik(sirali: list[float], q: float) -> tuple[float, dict]:
    """`numpy.percentile`in **varsayılan** tanımı (sıralı dizide doğrusal aradeğerleme), komşu iki
    sıra istatistiğiyle birlikte: `yer = (n − 1) · q ÷ 100`, `p = alt + ağırlık · (üst − alt)`.

    Tanımı kendi hesaplıyor (`numpy.percentile` ile aynı sonucu verdiği testle sınanıyor) ve
    komşuları kayda yazıyor: yüzdelik raporda ikinci bir yoldan (basılan komşulardan aritmetikle)
    yeniden kurulabiliyor, yani basılan sayı bir korunumla savunulabiliyor."""
    n = len(sirali)
    if n == 0:
        raise ValueError("boş dizi: yüzdelik tanımsız")
    yer = (n - 1) * float(q) / 100.0
    i = int(math.floor(yer))
    agirlik = yer - i
    a, b = sirali[i], sirali[min(i + 1, n - 1)]
    return a + agirlik * (b - a), {"alt": a, "ust": b, "agirlik": agirlik, "sira": i + 1}


def _ozet(d: pd.DataFrame) -> dict:
    """Bir hücre kümesinin sayımları ve `fazla` / `fazla_beklenen_adet` dağılımı. Medyan **çift**
    sayıda hücrede ortadaki iki değerin ortalamasıdır (`statistics.median`).

    `en_az_e1` / `en_cok_e1` ayrıca ölçülüyor: `e1_oran` option-dalga düzeyindedir (eğri grubun
    eğrisidir), yani bir option'ın hücrelerinde **aynı** olmalı — raporun o cümlesi bir korunuma
    dayanıyor. Uçlara **eşit** hücre sayısı da sayılıyor (`en_cok_fazla_hucre` ve kardeşleri):
    beraberliği kesin maksimum gibi basan bir cümle yanlış olur (tur 1 incelemesi, m1)."""
    f = [float(x) for x in d["fazla"]]
    a = [float(x) for x in d["fazla_beklenen_adet"]]
    e1 = [float(x) for x in d["e1_oran"]]
    ozet = {"hucre": int(len(d)), "option": int(d["option_id"].nunique()),
            "magaza": int(d["magaza_id"].nunique()),
            # Süzgecin düşürdüğü hücre sayısı: havuzun gerçekten süzgeçsiz olduğunu raporun
            # basabilmesi için (dersi taşımayan hücre de ölçümde sayılıyor)
            "fazlasi_pozitif_olmayan": int(sum(1 for x in f if x <= 0)),
            "adedi_az": int(sum(1 for x in a if x < EN_AZ_ADET)),
            "en_az_e1": min(e1), "en_cok_e1": max(e1)}
    for alan, deger in (("fazla", f), ("adet", a)):
        ozet[f"en_az_{alan}"], ozet[f"en_cok_{alan}"] = min(deger), max(deger)
        ozet[f"medyan_{alan}"] = float(statistics.median(deger))
        ozet[f"en_az_{alan}_hucre"] = int(sum(1 for x in deger if x == min(deger)))
        ozet[f"en_cok_{alan}_hucre"] = int(sum(1 for x in deger if x == max(deger)))
    return ozet


def konum(cizelge: pd.DataFrame, sahne: dict) -> dict:
    """Sahnenin **havuz** içindeki yeri: alt kategorinin tamamı, dalga kırılımı ve sahnenin
    option'ının mağazaları. Havuz süzgeçsiz çizelgedir (dersi taşımayan hücre de sayılır): "freak
    bir hücre mi seçtiniz" sorusunun cevabı seçimin yapıldığı listeden değil, ölçümün tamamından
    gelir."""
    if cizelge.empty:
        raise ValueError("çizelge boş: konum ölçülemez")
    havuz = _ozet(cizelge)
    sirali = sorted(float(x) for x in cizelge["fazla"])
    havuz["yuzdelik"], havuz["yuzdelik_komsu"], havuz["yuzdelik_ustu"] = {}, {}, {}
    for q in YUZDELIKLER:
        p, komsu = _yuzdelik(sirali, q)
        havuz["yuzdelik"][str(q)] = p
        havuz["yuzdelik_komsu"][str(q)] = komsu
        havuz["yuzdelik_ustu"][str(q)] = int(sum(1 for x in sirali if x >= p))
    secilen = cizelge[cizelge["option_id"].astype(str) == str(sahne["option_id"])]
    return {"havuz": havuz,
            "dalgalar": [{"dalga": int(dalga), **_ozet(x)}
                         for dalga, x in cizelge.groupby("dalga", sort=True)],
            "option": {"option_id": str(sahne["option_id"]), **_ozet(secilen)}}


def _sahne_satiri(cizelge: pd.DataFrame, bas) -> pd.Series:
    """Aday listesinin başının çizelgedeki satırı (option × mağaza tek satır olmalı)."""
    sec = cizelge[(cizelge["option_id"].astype(str) == str(bas["option_id"]))
                  & (cizelge["magaza_id"].astype(str) == str(bas["magaza_id"]))]
    if len(sec) != 1:
        raise ValueError(f"sahne hücresi çizelgede tek değil ({len(sec)} satır): "
                         f"{bas['option_id']} × {bas['magaza_id']}")
    return sec.iloc[0]


def kayit(adaylar: pd.DataFrame, cizelge: pd.DataFrame, haftalar: pd.DataFrame, *, yol: int,
          sezon: str, evre: olcutler.Evre, alt: str = ALT_KATEGORI, olcek: str = "tam") -> dict:
    """`cikti/sahne.json`'un içeriği; saf (verilen üç tablodan kurulur, veri okumaz).

    `adaylar` `sahne_adaylari`nın çıktısı (sahne **ilk** satırdır), `cizelge` süzgeçsiz çizelge,
    `haftalar` sahnenin `hucre_haftalari` tablosu. `sahne` bloğu aynı hücrenin çizelge satırından
    **ikinci bir okuma**dır (türetme değil: hangi hücre olduğu `adaylar[0]`'dan gelir, modül notu);
    rapor iki kopyanın kaydın içinde uyuştuğunu sınar."""
    if adaylar.empty:
        raise ValueError("aday listesi boş: sahne yok")
    bas = adaylar.iloc[0]
    h = _sahne_satiri(cizelge, bas)
    sahne = {"option_id": str(bas["option_id"]), "ad": str(bas["ad"]),
             "magaza_id": str(bas["magaza_id"]), "magaza_ad": str(bas["magaza_ad"]),
             "dalga": int(h["dalga"]),
             "pencere_araligi": [int(evre.pencere[0]), int(evre.pencere[1])],
             "evre2_araligi": [int(evre.evre2[0]), int(evre.evre2[1])]}
    for ad in ("hafta", "ustte_hafta", "evre2_hafta", "fazla_beklenen_adet"):
        sahne[ad] = int(h[ad])
    for ad in ("e1_oran", "gercek_oran", "fazla", "pencere_lam0", "evre2_lam0", "pencere_gun",
               "evre2_gun"):
        sahne[ad] = float(h[ad])
    return {"surum": SURUM, "kod": kod_ozeti(), "olcek": str(olcek), "yol": int(yol),
            "sezon": str(sezon), "alt_kategori": str(alt), "egri_kolu": EGRI_KOLU,
            "sahne": sahne,
            "adaylar": [{"option_id": str(r["option_id"]), "ad": str(r["ad"]),
                         "magaza_id": str(r["magaza_id"]), "magaza_ad": str(r["magaza_ad"]),
                         "hafta": int(r["hafta"]), "e1_oran": float(r["e1_oran"]),
                         "gercek_oran": float(r["gercek_oran"]),
                         "fazla_beklenen_adet": int(r["fazla_beklenen_adet"])}
                        for _i, r in adaylar.iterrows()],
            "haftalar": [{ad: (int(r[ad]) if ad == "hafta" else float(r[ad]))
                          for ad in HAFTA_SUTUNLARI} for _i, r in haftalar.iterrows()],
            "konum": konum(cizelge, sahne)}


def sahne_kaydi(yol: int = 0, sezon: str = "AW24", n: int = 5, ortam=None) -> dict:
    """Gerçek ölçümden sahne kaydı: gizli gerçeğin eğilimi (`hakem.egilim`, önbellekli) ve E1'in
    **önbellekteki** eğrisi okunur, aday listesi ile çizelge aynı iki tablodan kurulur."""
    ortam = ortam or ortam_modulu.kur()
    e = hakem.egilim(int(yol), sezon, ortam)
    egri = e1_egrisi(yol, sezon, ortam)
    cizelge = sahne_cizelgesi(e, egri)
    adaylar = sahne_adaylari(yol, sezon, n, e=e, egri=egri)
    bas = adaylar.iloc[0]
    dalga = int(_sahne_satiri(cizelge, bas)["dalga"])
    haftalar = hucre_haftalari(e, egri, bas["option_id"], bas["magaza_id"], dalga)
    return kayit(adaylar, cizelge, haftalar, yol=yol, sezon=sezon,
                 evre=olcutler.EVRELER[sezon][dalga], olcek=ortam.olcek)


def yaz(ortam=None, yol: int = 0, sezon: str = "AW24", n: int = 5) -> Path:
    """Sahne kaydını `cikti/sahne.json`'a yazar (önce geçici dosya, sonra yer değiştirme: yarım
    dosya raporun okuduğu yolda kalmaz) ve yolunu döner."""
    ortam = ortam or ortam_modulu.kur()
    k = sahne_kaydi(yol=yol, sezon=sezon, n=n, ortam=ortam)
    hedef = Path(ortam.cikti) / SAHNE_ADI
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_name(f".{hedef.name}.{os.getpid()}.yaziliyor")
    gecici.write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(gecici, hedef)
    return hedef


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m yasam_egrisi.hikaye",
                                description="cikti/sahne.json: hikâyenin sahnesi ve havuzdaki yeri")
    p.add_argument("--yol", type=int, default=0)
    p.add_argument("--sezon", default="AW24")
    p.add_argument("--aday", type=int, default=5, help="aday listesinin uzunluğu")
    a = p.parse_args(argv)
    hedef = yaz(yol=a.yol, sezon=a.sezon, n=a.aday)
    k = json.loads(hedef.read_text(encoding="utf-8"))
    sahne = k["sahne"]
    print(f"{hedef} yazıldı: {sahne['option_id']} ({sahne['ad']}) × {sahne['magaza_id']} "
          f"({sahne['magaza_ad']}), dalga {sahne['dalga']}, E1 {sahne['e1_oran']:.3f} ↔ gerçek "
          f"{sahne['gercek_oran']:.3f}, fazla beklenen adet {sahne['fazla_beklenen_adet']}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

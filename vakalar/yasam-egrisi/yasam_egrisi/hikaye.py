"""Hikâyenin sahnesi: E1 eğrisinin gerçeğin en çok üstünde kaldığı option × mağaza hücreleri (K10).

    sahne_cizelgesi(e, egri, alt="Kazak", evreler=None) -> DataFrame   saf: bütün hücrelerin ölçümü
    dersi_tasiyanlar(cizelge)                           -> DataFrame   süzgeç: dersi taşıyan hücreler
    sirala(cizelge, tek_option=True)                    -> DataFrame   basılan iki orandan sıralama
    sahne_adaylari(yol=0, sezon="AW24", n=5)            -> DataFrame   yürütücünün seçeceği aday listesi
    e1_egrisi(yol, sezon, ortam=None)                   -> DataFrame   E1'in önbellekteki eğrisi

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
`sirala` sunumdur. Aday listesi option başına **tek** hücre taşır: `e1_oran` option-dalga düzeyinde
sabit, `gercek_oran` mağazalar arasında binde mertebesinde değişiyor (ölçüldü), yani aynı option'ın
beş mağazası beş ayrı sahne değil, aynı sahnenin beş ölçeğidir; menüde beş ayrı ürün durur.
"""

from decimal import ROUND_HALF_UP, Decimal

import numpy as np
import pandas as pd
from markdown import kaynak as markdown_kaynak

from yasam_egrisi import hakem, olcutler, oyun
from yasam_egrisi import ortam as ortam_modulu

ALT_KATEGORI = "Kazak"          # F4: AW24'ün en ağır ve E1'in en yanlı alt kategorisi
EGRI_KOLU = "E1"                # sahne bugünkü yöntemin hatasıdır
ORAN_ONDALIK = 3                # raporun ölçüt oranı basamağı
EN_AZ_ADET = 1                  # dersi taşıyan hücre: en az bir adet fazla beklenen talep

SUTUNLAR = ("option_id", "ad", "magaza_id", "magaza_ad", "hafta", "e1_oran", "gercek_oran",
            "fazla_beklenen_adet")
CIZELGE_SUTUNLARI = ("option_id", "magaza_id", "dalga", "hafta", "e1_oran", "gercek_oran", "fazla",
                     "fazla_beklenen_adet", "ustte_hafta", "evre2_hafta", "pencere_lam0", "evre2_lam0")
SIRA = ["fazla", "fazla_beklenen_adet", "option_id", "magaza_id"]
SIRA_YONU = [False, False, True, True]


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


def sahne_cizelgesi(e: hakem.Egilim, egri: pd.DataFrame, alt: str = ALT_KATEGORI,
                    evreler: dict | None = None) -> pd.DataFrame:
    """`alt` alt kategorisinin her option × mağaza hücresi için modül notundaki ölçümler.

    `e` bir `hakem.Egilim` (gizli gerçeğin eğilimi), `egri` bir kolun eğri tablosu (`E1`).
    `evreler` `{dalga: olcutler.Evre}`; verilmezse sezonun yerleşik tablosu. Süzgeç uygulanmaz:
    dersi taşımayan hücre de çizelgededir (`dersi_tasiyanlar` seçer)."""
    sezon = e.bilgi.get("sezon")
    if evreler is None:
        if sezon not in olcutler.EVRELER:
            raise ValueError(f"evre haftaları tanımsız: sezon {sezon!r}; `evreler` verin")
        evreler = olcutler.EVRELER[sezon]
    zincir = olcutler._zincirler(egri)
    t = e.tablo
    k = t[t["alt_kategori"].astype(str) == alt].copy()
    for sutun in ("option_id", "magaza_id", "ust_kategori"):
        k[sutun] = k[sutun].astype(str)
    satirlar = []
    for (option, magaza, dalga, ust), d in k.groupby(["option_id", "magaza_id", "dalga",
                                                      "ust_kategori"], sort=True):
        dalga = int(dalga)
        if dalga not in evreler:
            raise ValueError(f"evre tanımsız: dalga {dalga} (tanımlı: {sorted(evreler)})")
        evre = evreler[dalga]
        gun, lam0, egilim = _haftalik(d)
        n = len(gun)
        hp, h2 = _aralik(evre.pencere, n), _aralik(evre.evre2, n)
        gp, g2 = gun[hp].sum(), gun[h2].sum()
        if gp <= 0 or g2 <= 0:
            continue                      # pencerede ya da evre 2'de ölçülen gün yok: oran yok
        pencere_hizi = egilim[hp].sum() / gp
        pencere_lam0_hizi = lam0[hp].sum() / gp
        if pencere_hizi <= 0:
            continue
        c = olcutler._oku(zincir, alt, ust, dalga)
        c_pencere = float(np.mean(c[np.clip(np.arange(*evre.pencere), 0, len(c) - 1)]))
        c_evre2 = float(np.mean(c[np.clip(np.arange(*evre.evre2), 0, len(c) - 1)]))
        e1_oran = _yuv(c_evre2 / c_pencere)
        gercek_oran = _yuv((egilim[h2].sum() / g2) / pencere_hizi)
        acik = h2[gun[h2] > 0]
        e1_hafta = c[np.clip(acik, 0, len(c) - 1)] / c_pencere
        gercek_hafta = (egilim[acik] / gun[acik]) / pencere_hizi
        fazla_hafta = e1_hafta - gercek_hafta
        satirlar.append({
            "option_id": option, "magaza_id": magaza, "dalga": dalga,
            "hafta": int(acik[int(np.argmax(fazla_hafta))]),
            "e1_oran": e1_oran, "gercek_oran": gercek_oran,
            "fazla": _yuv(e1_oran - gercek_oran),
            "fazla_beklenen_adet": int(_yuv(float(np.sum(np.clip(fazla_hafta, 0.0, None)
                                                         * pencere_lam0_hizi * gun[acik])), 0)),
            "ustte_hafta": int((fazla_hafta > 0).sum()), "evre2_hafta": int(len(acik)),
            "pencere_lam0": _yuv(float(lam0[hp].sum()), 1),
            "evre2_lam0": _yuv(float(lam0[h2].sum()), 1)})
    return pd.DataFrame(satirlar, columns=list(CIZELGE_SUTUNLARI))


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


def sahne_adaylari(yol: int = 0, sezon: str = "AW24", n: int = 5) -> pd.DataFrame:
    """Yürütücünün arasından sahneyi seçeceği aday listesi (K10): `alt` kategorisinde E1 eğrisinin
    gerçeğin en çok üstünde kaldığı option × mağaza hücreleri, option başına tek hücre.

    Sütunlar `SUTUNLAR`; `e1_oran` ve `gercek_oran` üç ondalığa basılmış hâlleriyle verilir, yani
    sıralama (`fazla = e1_oran − gercek_oran`) listenin kendi sütunlarından yeniden kurulabilir."""
    e = hakem.egilim(int(yol), sezon)
    uygun = dersi_tasiyanlar(sahne_cizelgesi(e, e1_egrisi(yol, sezon)))
    d = sirala(uygun).head(int(n)).copy()
    option_adlari, magaza_adlari = _adlar(sorted(set(d["option_id"])), sorted(set(d["magaza_id"])))
    d["ad"] = [option_adlari.get(x, x) for x in d["option_id"]]
    d["magaza_ad"] = [magaza_adlari.get(x, x) for x in d["magaza_id"]]
    return d[list(SUTUNLAR)].reset_index(drop=True)

"""Koşu ölçütleri (spec §5): zincir katkısı, teşhis, korunum, istenen ↔ verilen artış, yol bedeli, geçiş hatası.

    katki(k, sezon)                          zincir katkısı ve parçaları (manşet ölçüt)
    teshis(k, lum, kesilen, sezon, w=None)   kesilen option'lar, MOQ fazlası, kalan alış, markdown TL, bulunabilirlik
    kesilen_tablosu(k, kesilen, sezon)       kesilen option başına talep, kendi satış, ikameye giden, kalıcı kayıp
    korunum(k, lum, kesilen, sezon)          kesmenin ve ölçünün sözleşmeleri (dict[str, bool])
    artis(k, lum, carpan, sezon)             çarpanın istediği ↔ kapasitenin verdiği ek ilk alım (Ruling R1, R3)
    bedel(farklar)                           yol başına katkı farkından medyan ve önde yol sayısı
    gecis_hatasi(kestirim, gercek)           geçiş payı kestiriminin gerçek `IKAME_PAYI`'ye göre hatası

`k` bir kol koşusu, `lum` aynı yolun Lumoda koşusu: `allocation.motor.Kosu` ya da tembel `KosuKaydi` (ikisi de
`tablo(ad, sutunlar, urunler)`). Tablolar yalnız gereken sütunlarla okunur; zincir çapındaki satış toplamı tembel
kayıtta Parquet üstünde DuckDB ile toplanır (TAM koşunun `satis`'i ~18 M satır, belleğe gelmez); öbür okumalar oyun
sezonunun Collection SKU'larıyla süzülür.

Bu modül ölçüm tarafındadır (`tests/test_sizinti.py` `OLCUM_MODULLERI`; `simulasyon.KOSU_DISI`): koşunun gizli
gerçek tablosunu (`gercek`) okur. Dünyaya yalnız `teshis` dokunur (MOQ fazlası `hakem`'de, markdown TL İndirim
Takvimi'nin ölçüsüyle). Pencere `hakem.pencere`'dir (sezon + outlet akışı; tek tanım).

**Katkı** (`katki`; spec §5, önceden yazıldı, ayarlanmaz). Pencere `[bas, bit)`:

    katkı = Σ bütün option'lar (satış geliri − satılan adet × alış)
            − Σ oyun sezonunun Collection option'ları (pencere sonunda kalan adet × alış)

Satış geliri `satis.tutar`, satılan adet `satis.adet` (net: iade satırları negatif; bütün mağazalar, ONL ve outlet),
`tarih ∈ [bas, bit)`; alış SKU'nun `alis_fiyati`'dir. **Kalan** adet `bit` sabahının malıdır (motorda fotoğraf
günün ilk adımıdır; varış, devir, sevk çıkışı ve satış sonra işlenir):

    mağaza fotoğrafı   `stok`, `tarih = bit` (pazartesi; yalnız penceresi açık hücreler)
    devir              `sevkiyat` tip `stok_devri`, `tarih = bit`: penceresi `bit`'te kapanan hücrelerin malı. Outlet
                       akışı hücreleri tam `bit`'te (çıkış + 84) kapanır, fotoğrafa girmez; motor o gün malı depoya
                       devreder (TAM AW24 165.694, SS25 174.589 adet: kalanın neredeyse hepsi)
    depo fotoğrafı     `depo_stok`, `tarih = bit` (`bit`'te depodan çıkan mal buradadır)
    yoldaki mal        `sevkiyat`, `tarih < bit`, varışı `bit` ya da sonrası (ya da veri sonrası); `bit`'te devri olan
                       (mağaza, SKU)'ya `bit`'te varan mal devir satırında olduğundan yolda sayılmaz

`korunum.kalan_dengesi` bunu malın korunumuyla sınar. Öbür option'lar (Basic, NOS, Outlet line, öbür sezonlar)
brüt kârla girer: pencerede aldıkları mal satılmadıkça maliyet sayılmaz (pencereden sonra da satılır), yani pencere
sonundaki yenileme katkıyı değiştirmez. Dönüş:

    katki, ciro, satilan_alis, kalan_alis, pencere [bas, bit] (ISO)
    oyun_sezonu   ciro, satilan_alis, kalan_alis, katki, satilan_adet, kalan_adet
    oteki         ciro, satilan_alis, katki, satilan_adet, line {line: katki}

**Teşhis** (`teshis`; manşet değil). `kesilen` kolun kestiği `option_id`'ler (oyun sezonunun Collection'ı; değilse
`ValueError`).

    kesilen_sayi                  |kesilen|
    kesilen_plan_adet             kesilenlerin Lumoda ilk sipariş adedi (plan tahmini, spec §4)
    kesilen_gercek_talep          kol koşusunda kesilenlerin pencere talebi (adet); = ikameyle_gecen + kalici_kayip
    ikameyle_gecen, kalici_kayip  aynı satırların `ikameye_giden`, `kalici_kayip` toplamı
    kesilen_gercek_talep_lumoda   aynı option'ların Lumoda koşusundaki talebi (`hakem.gercek_talep`; fiyat yolu farkı)
    moq_fazlasi                   kesilenlerin Lumoda ilk alımındaki MOQ fazlası (`hakem.moq_fazlasi`)
    kalan_alis                    kol koşusunun oyun sezonu kalan alışı (`katki`)
    markdown_tl                   oyun sezonu Collection'ının markdown TL'si: İndirim Takvimi'nin tanımı
                                  (`markdown.olcutler.option_tablosu`; günlük oran, kampanyasız, normal/online hat)
    bulunabilirlik                100 × |talep > 0 ∧ kendi_satis > 0| ÷ |talep > 0| hücre-gün: oyun sezonu Collection
                                  option'ları, fiziksel mağazalar (Online ve Outlet dışı), option'ın `L ≤ gün < C`'si;
                                  payda 0 ise 0. `bulunabilirlik_kalan` aynısı kesilenler dışında

`w` İlk Sevkiyat'ın Lumoda dünyası (`motor.dunya(olcek)`; verilmezse kurulur): açık alanları ve plan λ özeti kollar
arasında aynıdır.

**Korunum** (`korunum`): hepsi True olmalı.

    kesilen_bos               kesilenlerin SKU'larında hiçbir satış, sevkiyat ya da sipariş satırı ve > 0 mağaza ya
                              da depo stoğu yok (bütün koşu boyunca)
    kesilen_indirimsiz        kesilenlerin hiçbir `fiyat` satırında (hafta × hat) indirim oranı > 0 yok: taşınmayan
                              option indirilmez, fiyatı listede kalır (Ruling R16; sarmalayıcının markdown sözleşmesi)
    katki_parcalari_toplami   katkı = oyun sezonu + öteki = ciro − satılan alış − kalan alış (ve ciro, alış ayrı ayrı)
    talep_dengesi             kesilenlerin `gercek` satırlarında kendi satış 0 ve talep = ikameye giden + kalıcı kayıp
                              (satır satır)
    oteki_sezon_alimi_ayni    oyun sezonunun Collection'ı dışındaki bütün option'ların (öbür sezonlar ve oyun sezonunun
                              Outlet line'ı) ilk siparişleri Lumoda'nınkiyle birebir (option, SKU, tedarikçi, tarihler, adet)
    kalan_alimi_azalmaz       kesilmeyen oyun sezonu option'larının ilk alımı Lumoda'nınkinden az değil (çarpan ≥ 1)
    kalan_dengesi             katkının kalan adedi = `bit`'ten önce teslim edilen sipariş − kalite reddi (`hatali`) −
                              `bit`'ten önceki net satış (oyun sezonu SKU'ları toplamı; fotoğraf ve devir doğru
                              okunmuş mu; TAM Lumoda'da iki sezonda birebir)

Varsayım (Ruling R17): hatalı mal tedarikçiye döner, maliyet sayılmaz. Kalite reddi (`hatali`; TAM AW24 25.736,
SS25 26.104 adet) depoya hiç girmez (v4 README); arz, önceki dizilerdeki gibi teslim alınan maldır.

**Artış** (`artis`; Ruling R1, R3). Çarpanı > 1 olan option'lar: istenen = Lumoda adedi × çarpan, çekirdekteki gibi
`YUVARLAMA_ADET`'in katına yukarı (`plan.ilk_alim_olcekle`), eksi Lumoda adedi; verilen = kol koşusunun ilk sipariş
adedi − Lumoda adedi. `artan_option`, `istenen_ek_adet`, `verilen_ek_adet`, `kirpilan_option` (verilen < istenen).

**Bedel** (`bedel`): `{yol: kol − lumoda katkı farkı}` → `medyan`, `onde_yol` (fark > 0 olan yol sayısı), `yollar`
(yol sayısı).

**Geçiş hatası** (`gecis_hatasi`): `gecis_payi` çıktısı ↔ `hakem.gercek_pay()`, alt kategori başına
`kestirim, gercek, fark = kestirim − gercek, kaynak` (kestirimin `kaynak`'ı: alt kategori ya da zincir). Yalnız
raporlanır; kestirici buna göre ayarlanmaz (Ruling R8).
"""

from collections.abc import Iterable, Mapping

import duckdb
import numpy as np
import pandas as pd
from allocation import motor
from markdown import olcutler as md_olcutler
from perakende_veri.v4.sabitler import YUVARLAMA_ADET

from rasyonalizasyon import hakem

GERCEK = ["tarih", "magaza_id", "urun_id", "talep", "kendi_satis", "karsilanmayan", "ikameye_giden",
          "kalici_kayip"]
SIPARIS_KARSILASTIR = ["option_id", "urun_id", "tedarikci_id", "siparis_tarihi", "planlanan_teslim",
                       "gerceklesen_teslim", "adet"]
FIZIKSEL_DISI = ("Online", "Outlet")
_TOLERANS = 1e-6


def _oran(pay, payda) -> float:
    return 100.0 * float(pay) / float(payda) if payda > 0 else 0.0


# ---------------------------------------------------------------------------
# Okuma
# ---------------------------------------------------------------------------


def _satis_toplami(k, bas: pd.Timestamp, bit: pd.Timestamp) -> pd.DataFrame:
    """`satis`'ten [bas, bit) penceresinde urun_id başına Σ adet, Σ tutar (zincir çapında; tembel kayıtta Parquet'ten)."""
    sorgu = ("select cast(urun_id as varchar) as urun_id, sum(adet)::bigint as adet, sum(tutar) as tutar "
             "from {t} where tarih >= ? and tarih < ? group by 1")
    con = duckdb.connect(":memory:")
    try:
        if isinstance(k, motor.KosuKaydi):
            yol = str(k._yol("satis")).replace("'", "''")
            kaynak = f"read_parquet('{yol}')"
        else:
            con.register("satis_t", k.tablolar["satis"])
            kaynak = "satis_t"
        return con.execute(sorgu.format(t=kaynak), [bas, bit]).df()
    finally:
        con.close()


def _gun(tarih: pd.Series) -> pd.Series:
    return pd.to_datetime(tarih).dt.normalize()


def _kalan_adet(k, skular, bit: pd.Timestamp) -> pd.Series:
    """urun_id → `bit` sabahı mağaza + depo + yoldaki adet (modül notu, "Kalan")."""
    st = k.tablo("stok", ["tarih", "urun_id", "adet"], urunler=skular)
    dp = k.tablo("depo_stok", ["tarih", "urun_id", "adet"], urunler=skular)
    sv = k.tablo("sevkiyat", ["tarih", "varis_tarihi", "kaynak", "hedef", "urun_id", "adet", "tip"],
                 urunler=skular)
    t, varis = _gun(sv["tarih"]), pd.to_datetime(sv["varis_tarihi"])
    devir = ((t == bit) & (sv["tip"].astype(str) == "stok_devri")).to_numpy()
    urun = sv["urun_id"].astype(str)
    devir_hucre = set((sv["kaynak"].astype(str) + "|" + urun)[devir])
    yolda = ((t < bit) & (varis.isna() | (varis >= bit))).to_numpy()
    # bit'te varıp aynı gün devredilen mal devir satırındadır (varış 3., devir 6. adım): yolda sayılmaz
    devirde = ((varis == bit) & (sv["hedef"].astype(str) + "|" + urun).isin(devir_hucre)).to_numpy()
    parca = [st[_gun(st["tarih"]) == bit], dp[_gun(dp["tarih"]) == bit], sv[yolda & ~devirde], sv[devir]]
    a = pd.concat([p[["urun_id", "adet"]] for p in parca], ignore_index=True)
    return a["adet"].astype(np.int64).groupby(a["urun_id"].astype(str)).sum()


def _kalan_dengesi(k, skular, bit: pd.Timestamp) -> int:
    """Malın korunumundan `bit` sabahı kalan: `bit`'ten önce teslim edilen sipariş adedi − onların kalite reddi
    (`kalite_kontrol.hatali`) − `bit`'ten önceki net satış (oyun sezonu SKU'ları toplamı)."""
    sp = k.tablo("siparis", ["siparis_id", "gerceklesen_teslim", "adet"], urunler=skular)
    sp = sp[(pd.to_datetime(sp["gerceklesen_teslim"]) < bit).to_numpy()]
    kk = k.tablo("kalite_kontrol", ["siparis_id", "hatali"])
    hatali = int(kk.loc[kk["siparis_id"].astype(str).isin(set(sp["siparis_id"].astype(str))), "hatali"].sum())
    s = k.tablo("satis", ["tarih", "adet"], urunler=skular)
    satilan = int(s.loc[(_gun(s["tarih"]) < bit).to_numpy(), "adet"].sum())
    return int(sp["adet"].sum()) - hatali - satilan


def _kesilen_kapsam(kesilen: Iterable[str], kap: pd.DataFrame) -> list[str]:
    kes = sorted(map(str, kesilen))
    disari = sorted(set(kes) - set(kap["option_id"]))
    if disari:
        raise ValueError(f"kesilen option'lar oyun sezonunun Collection'ı değil: {disari[:5]}")
    return kes


# ---------------------------------------------------------------------------
# Katkı
# ---------------------------------------------------------------------------


def katki(k, sezon: str) -> dict:
    """Zincir katkısı ve parçaları (modül notu, spec §5)."""
    u = hakem.urun_tablosu(k)
    kap = hakem.kapsam(u, sezon)
    bas, bit = hakem.pencere(k, sezon, u)
    s = _satis_toplami(k, bas, bit).merge(u[["urun_id", "line", "alis_fiyati"]], on="urun_id", how="left")
    if s["alis_fiyati"].isna().any():
        raise ValueError(f"satışta urun tablosunda olmayan SKU: {s.loc[s['alis_fiyati'].isna(), 'urun_id'].tolist()[:5]}")
    s["alis"] = s["adet"].astype(float) * s["alis_fiyati"]
    oyun = s["urun_id"].isin(set(kap["urun_id"])).to_numpy()
    kalan = _kalan_adet(k, kap["urun_id"], bit)
    alis = kap.set_index("urun_id")["alis_fiyati"]
    kalan_alis = float((kalan * alis.reindex(kalan.index)).sum())

    so, st = s[oyun], s[~oyun]
    o = {"ciro": float(so["tutar"].sum()), "satilan_alis": float(so["alis"].sum()), "kalan_alis": kalan_alis,
         "satilan_adet": float(so["adet"].sum()), "kalan_adet": float(kalan.sum())}
    o["katki"] = o["ciro"] - o["satilan_alis"] - o["kalan_alis"]
    line = (st["tutar"] - st["alis"]).groupby(st["line"]).sum()
    t = {"ciro": float(st["tutar"].sum()), "satilan_alis": float(st["alis"].sum()),
         "satilan_adet": float(st["adet"].sum()), "line": {str(a): float(v) for a, v in line.sort_index().items()}}
    t["katki"] = t["ciro"] - t["satilan_alis"]
    ciro, satilan_alis = float(s["tutar"].sum()), float(s["alis"].sum())
    return {"katki": ciro - satilan_alis - kalan_alis, "ciro": ciro, "satilan_alis": satilan_alis,
            "kalan_alis": kalan_alis, "oyun_sezonu": o, "oteki": t,
            "pencere": [bas.date().isoformat(), bit.date().isoformat()]}


# ---------------------------------------------------------------------------
# Teşhis
# ---------------------------------------------------------------------------


def _gercek(k, skular) -> pd.DataFrame:
    skular = [str(x) for x in skular]
    if not skular:                       # tembel kayıtta boş listeyle Parquet süzgeci kurulamaz (kesilensiz teşhis)
        return pd.DataFrame({c: pd.Series(dtype="datetime64[ns]" if c == "tarih" else
                                          object if c in ("magaza_id", "urun_id") else np.int64) for c in GERCEK})
    g = k.tablo("gercek", GERCEK, urunler=skular)
    g["urun_id"] = g["urun_id"].astype(str)
    g["magaza_id"] = g["magaza_id"].astype(str)
    return g


def kesilen_tablosu(k, kesilen: Iterable[str], sezon: str) -> pd.DataFrame:
    """Kesilen option başına pencerede `talep, kendi_satis, ikameye_giden, kalici_kayip` (kol koşusunun gerçeği)."""
    u = hakem.urun_tablosu(k)
    kap = hakem.kapsam(u, sezon)
    kes = _kesilen_kapsam(kesilen, kap)
    bas, bit = hakem.pencere(k, sezon, u)
    sk = kap[kap["option_id"].isin(kes)]
    sutun = ["talep", "kendi_satis", "ikameye_giden", "kalici_kayip"]
    g = _gercek(k, sk["urun_id"])
    g = g[hakem.pencerede(g["tarih"], bas, bit)]
    t = g[sutun].astype(np.int64).groupby(g["urun_id"].map(sk.set_index("urun_id")["option_id"])).sum()
    t = t.reindex(pd.Index(kes, name="option_id"), fill_value=0).astype(np.int64)
    return t.reset_index()[["option_id"] + sutun]


def markdown_tl(k, sezon: str, w) -> float:
    """Oyun sezonu Collection'ının markdown TL'si (İndirim Takvimi `option_tablosu` tanımı)."""
    return float(md_olcutler.option_tablosu(k, w, sezon)["markdown_tl"].sum())


def _bulunabilirlik(k, kap: pd.DataFrame, haric: set[str]) -> tuple[float, float]:
    m = k.tablo("magaza", ["magaza_id", "tip"])
    fiziksel = set(m.loc[~m["tip"].astype(str).isin(FIZIKSEL_DISI), "magaza_id"].astype(str))
    g = _gercek(k, kap["urun_id"])
    sk = kap.set_index("urun_id")
    t = pd.to_datetime(g["tarih"])
    lansman = pd.to_datetime(g["urun_id"].map(sk["lansman_tarihi"]))
    cikis = pd.to_datetime(g["urun_id"].map(sk["cikis_tarihi"]))
    ic = (g["magaza_id"].isin(fiziksel) & (t >= lansman) & (t < cikis) & (g["talep"] > 0)).to_numpy()
    bulunan = (g["kendi_satis"] > 0).to_numpy()
    kalan = ~g["urun_id"].map(sk["option_id"]).isin(haric).to_numpy()
    return (_oran((ic & bulunan).sum(), ic.sum()), _oran((ic & bulunan & kalan).sum(), (ic & kalan).sum()))


def teshis(k, lum, kesilen: Iterable[str], sezon: str, *, w=None, katki_k: dict | None = None) -> dict:
    """Teşhis ölçütleri (modül notu). `katki_k`: koşunun bu sezon için önceden hesaplanmış `katki`'si."""
    u = hakem.urun_tablosu(k)
    kap = hakem.kapsam(u, sezon)
    kes = _kesilen_kapsam(kesilen, kap)
    w = motor.dunya(lum.meta["olcek"]) if w is None else w
    kt = kesilen_tablosu(k, kes, sezon)
    katki_k = katki(k, sezon) if katki_k is None else katki_k
    bul, bul_kalan = _bulunabilirlik(k, kap, set(kes))
    return {
        "kesilen_sayi": len(kes),
        "kesilen_plan_adet": int(hakem.ilk_alim(lum, sezon).reindex(kes).sum()),
        "kesilen_gercek_talep": int(kt["talep"].sum()),
        "ikameyle_gecen": int(kt["ikameye_giden"].sum()),
        "kalici_kayip": int(kt["kalici_kayip"].sum()),
        "kesilen_gercek_talep_lumoda": int(hakem.gercek_talep(lum, sezon).reindex(kes).sum()),
        "moq_fazlasi": int(hakem.moq_fazlasi(lum, sezon, w).reindex(kes).sum()),
        "kalan_alis": float(katki_k["kalan_alis"]),
        "markdown_tl": markdown_tl(k, sezon, w),
        "bulunabilirlik": bul,
        "bulunabilirlik_kalan": bul_kalan,
    }


# ---------------------------------------------------------------------------
# Korunum
# ---------------------------------------------------------------------------


def _yakin(a: float, b: float) -> bool:
    return abs(a - b) <= _TOLERANS * max(1.0, abs(a), abs(b))


def _parcalar_tutar(x: dict) -> bool:
    o, t = x["oyun_sezonu"], x["oteki"]
    return (_yakin(x["katki"], o["katki"] + t["katki"])
            and _yakin(x["katki"], x["ciro"] - x["satilan_alis"] - x["kalan_alis"])
            and _yakin(x["ciro"], o["ciro"] + t["ciro"])
            and _yakin(x["satilan_alis"], o["satilan_alis"] + t["satilan_alis"])
            and _yakin(x["kalan_alis"], o["kalan_alis"])
            and _yakin(o["katki"], o["ciro"] - o["satilan_alis"] - o["kalan_alis"])
            and _yakin(t["katki"], t["ciro"] - t["satilan_alis"])
            and _yakin(t["katki"], sum(t["line"].values())))


def _ilk_siparis(k, haric_opt: set[str]) -> pd.DataFrame:
    sp = k.tablo("siparis", ["tip"] + SIPARIS_KARSILASTIR)
    sp = sp[(sp["tip"].astype(str) == "ilk") & ~sp["option_id"].astype(str).isin(haric_opt)]
    sp = sp[SIPARIS_KARSILASTIR].copy()
    for c in ("option_id", "urun_id", "tedarikci_id"):
        sp[c] = sp[c].astype(str)
    sp["adet"] = sp["adet"].astype(np.int64)
    return sp.sort_values(SIPARIS_KARSILASTIR).reset_index(drop=True)


def korunum(k, lum, kesilen: Iterable[str], sezon: str, *, katki_k: dict | None = None) -> dict[str, bool]:
    """Kesmenin ve ölçünün sözleşmeleri (modül notu). `katki_k`: koşunun bu sezon için önceden hesaplanmış
    `katki`'si."""
    u = hakem.urun_tablosu(k)
    kap = hakem.kapsam(u, sezon)
    kes = _kesilen_kapsam(kesilen, kap)
    sk = kap.loc[kap["option_id"].isin(kes), "urun_id"].tolist()
    sonuc = {}

    if sk:
        bos = all(k.tablo(a, ["urun_id"], urunler=sk).empty for a in ("satis", "sevkiyat", "siparis"))
        bos = bos and all((k.tablo(a, ["adet"], urunler=sk)["adet"] <= 0).all() for a in ("stok", "depo_stok"))
    else:
        bos = True
    sonuc["kesilen_bos"] = bool(bos)

    if kes:
        f = k.tablo("fiyat", ["option_id", "indirim_orani"])
        indirimli = f["option_id"].astype(str).isin(kes).to_numpy() & (f["indirim_orani"].to_numpy(dtype=float) > 0)
        sonuc["kesilen_indirimsiz"] = not bool(indirimli.any())
    else:
        sonuc["kesilen_indirimsiz"] = True

    katki_k = katki(k, sezon) if katki_k is None else katki_k
    sonuc["katki_parcalari_toplami"] = _parcalar_tutar(katki_k)

    g = _gercek(k, sk) if sk else pd.DataFrame(columns=GERCEK)
    talep = g["talep"].to_numpy(dtype=np.int64)
    sonuc["talep_dengesi"] = bool(
        (g["kendi_satis"].to_numpy(dtype=np.int64) == 0).all()
        and (g["karsilanmayan"].to_numpy(dtype=np.int64) == talep).all()
        and (g["ikameye_giden"].to_numpy(dtype=np.int64) + g["kalici_kayip"].to_numpy(dtype=np.int64) == talep).all())

    oyun_opt = set(kap["option_id"])
    sonuc["oteki_sezon_alimi_ayni"] = bool(_ilk_siparis(k, oyun_opt).equals(_ilk_siparis(lum, oyun_opt)))

    ak, al = hakem.ilk_alim(k, sezon), hakem.ilk_alim(lum, sezon)
    kalan = al.index.difference(pd.Index(kes))
    sonuc["kalan_alimi_azalmaz"] = bool((ak.reindex(kalan) >= al.reindex(kalan)).all())

    _, bit = hakem.pencere(k, sezon, u)
    sonuc["kalan_dengesi"] = bool(_kalan_dengesi(k, kap["urun_id"], bit) == katki_k["oyun_sezonu"]["kalan_adet"])
    return sonuc


# ---------------------------------------------------------------------------
# Artış, bedel, geçiş hatası
# ---------------------------------------------------------------------------


def artis(k, lum, carpan: Mapping[str, float], sezon: str) -> dict:
    """Çarpanın istediği ↔ kapasitenin verdiği ek ilk alım (modül notu; Ruling R1, R3)."""
    al, ak = hakem.ilk_alim(lum, sezon), hakem.ilk_alim(k, sezon)
    disari = sorted(set(map(str, carpan)) - set(al.index))
    if disari:
        raise ValueError(f"çarpan oyun sezonunun Collection'ı dışında option taşıyor: {disari[:5]}")
    artan = sorted(str(o) for o, c in carpan.items() if float(c) > 1.0)
    y = YUVARLAMA_ADET
    istenen = {o: int(np.ceil(int(al[o]) * float(carpan[o]) / y - 1e-9)) * y - int(al[o]) for o in artan}
    verilen = {o: int(ak[o]) - int(al[o]) for o in artan}
    return {"artan_option": len(artan), "istenen_ek_adet": int(sum(istenen.values())),
            "verilen_ek_adet": int(sum(verilen.values())),
            "kirpilan_option": sum(verilen[o] < istenen[o] for o in artan)}


def bedel(farklar: Mapping[int, float]) -> dict:
    """Yol başına katkı farkından medyan ve önde yol (modül notu)."""
    if not farklar:
        raise ValueError("bedel: fark yok")
    v = np.array([float(x) for x in farklar.values()])
    if not np.isfinite(v).all():
        raise ValueError(f"bedel: sonlu olmayan fark {dict(farklar)}")
    return {"medyan": float(np.median(v)), "onde_yol": int((v > 0).sum()), "yollar": len(v)}


def gecis_hatasi(kestirim: pd.DataFrame, gercek: pd.DataFrame) -> pd.DataFrame:
    """Kestirim ↔ gerçek pay, alt kategori başına (modül notu)."""
    g = gercek.set_index(gercek["alt_kategori"].astype(str))["pay"]
    ak = kestirim["alt_kategori"].astype(str)
    eksik = sorted(set(ak) - set(g.index))
    if eksik:
        raise ValueError(f"gerçek payı olmayan alt kategori: {eksik}")
    h = pd.DataFrame({"alt_kategori": ak.to_numpy(), "kestirim": kestirim["pay"].to_numpy(dtype=float),
                      "gercek": g.reindex(ak).to_numpy(dtype=float), "kaynak": kestirim["kaynak"].astype(str).to_numpy()})
    h["fark"] = h["kestirim"] - h["gercek"]
    return h.sort_values("alt_kategori").reset_index(drop=True)[["alt_kategori", "kestirim", "gercek", "fark", "kaynak"]]

"""Koşusuz analiz: raporun KEŞİF, KÂHİNLER ve GEÇİŞ bölümlerinin pahalı ölçümleri (`cikti/analiz.json`).

    cd vakalar/rasyonalizasyon
    PYTHONIOENCODING=utf-8 .venv/Scripts/python analiz.py                       # TAM → cikti/analiz.json
    PYTHONIOENCODING=utf-8 .venv/Scripts/python analiz.py --olcek KUCUK         # cikti/kucuk/analiz.json
    PYTHONIOENCODING=utf-8 .venv/Scripts/python analiz.py --hedef DOSYA         # başka bir yere yazar

Ölçüm tarafıdır (paket dışında, vaka kökünde; `rapor.py` gibi). Hiçbir sayı elle konmaz. **Simülasyon
başlatmaz ve önbelleğe yazmaz**: koşular `allocation.motor._oku_tembel` ile doğrudan okunur
(`simulasyon.kos` önbellekteki yarım yazımları siler, koşan bir ızgaranın yazımını da), eksik koşu `Eksik`
(stderr, çıkış 1). Girdi `cikti/oyun.json`'dur (`python -m rasyonalizasyon.oyun olc`): hangi koşuların
ölçüleceğini ve anahtarlarını oradan alır.

**KEŞİF** (`kesif[sezon]`; TAM'da yayımlanan v4 DuckDB'si, `perakende_analitik.kaynak.baglan()`; KÜÇÜK'te yol 0
Lumoda koşusunun yayımlanan biçimi `cikti/kucuk/yayimlanan/`'da varsa):

    aday, plan_toplam, plan_min, plan_max      `kaynak.adaylar` (sezonun Collection option'ları, plan adedi)
    karar_ani, lansman_ilk, karar_lansman_gun   `kaynak.karar_ani` ve sezonun en erken lansmanı; rapor yalnız
                                                aradaki gün sayısını basar (tarih basmaz)
    gecmis_*                                    `kaynak.gecmis(con, t)`: satır (option), kapanmış, planı bilinen
                                                kapanmış (modelin oran dağılımının satırları), sezon başına;
                                                zincirin ort. min(R, 1) ve ort. R'si (R = satış ÷ plan; `model`)
    moq_option, kapasite_kirpilan,              Lumoda dünyasının ilk alımı (`perakende_veri.v4.plan.ilk_alim`,
    dolu_tedarikci, tedarikci, dolu_option      `teshis=True`; dünyanınkiyle aynı olmalı: `ilk_alim_ayni`):
                                                MOQ'nun bağladığı option (10'a yukarı tahmin < MOQ), kapasitenin
                                                kırptığı option, kullanımı ≥ %99 olan tedarikçi (o sezonun bütün
                                                sezonluk ilk alımı ÷ sezon kapasitesi) ve onlardaki Collection
                                                option'ları (spec §6, Ruling R1)

**KÂHİNLER** (`kahinler[yol][sezon]`; Ruling R14, R20). Option başına gerçek pencere talebi `D` =
`hakem.gercek_talep(yolun Lumoda koşusu, sezon)`, plan `q` = `hakem.ilk_alim(aynı koşu, sezon)`:

    n, d_buyuk_q, d_kucuk_q, toplam_d, toplam_q     D > q ve D < q option sayısı, ΣD, Σq
    kahin_talep: kes, net_negatif, net_min, net_min_option, kesilen_d_kucuk_q
                                                    kaydedilmiş kararın `_degerle.parquet`'inden; kesilen her
                                                    option'da D < q mu (R14: S = min(D, q), D ≥ q ise net =
                                                    m·q·(1 − p) > 0)

**GEÇİŞ** (`gecis[sezon]`, yol 0). Önbellekteki geçiş girdilerinden (`cikti/girdiler/`, `oyun.Yol.pay`'ın
yazdığı Parquet'ler; yoksa `Eksik`): `olay_sayisi` ve `zincir` (`gecis.tahmin(gecis.olay_tablosu(...))`: bütün
olayların havuzlanmış payı, alt kategorisi az olaylı olanların aldığı pay), `plasebo` (`gecis.plasebo_orani`,
`plasebo_pencere`). Gerçek payın (`hakem.gercek_pay`) ve modelin payının (`oyun.json`
`yollar["0"].gecis_hatasi`) ağırlıklı ortalamaları: ağırlık alt kategorinin karşılanmayan talebi (`gercek`
`karsilanmayan`), bütün line'lar, karar anından önceki `kaynak.GECMIS_GUN` gün (olay penceresi), yol 0 Lumoda
koşusundan.

`kod`: analizi belirleyen kodun özeti (bu dosya ve okuduğu paket modülleri); `lumoda_anahtar[yol]`,
`karar_anahtar[ad]`: ölçülen koşuların anahtarları. Rapor eski analizi reddeder.
"""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from allocation import motor
from perakende_analitik import kaynak as ortak_kaynak

from rasyonalizasyon import gecis, hakem, kaynak, oyun, sabitler, simulasyon

KOK = Path(__file__).resolve().parent
SURUM = 1
DOLU_ESIGI = 0.99
LUMODA = oyun.LUMODA
KOD_MODULLERI = ("kaynak", "gecis", "hakem", "sabitler", "oyun")


class Eksik(RuntimeError):
    """Analizin dayandığı bir koşu ya da girdi önbellekte yok: analiz simülasyon başlatmaz (stderr, çıkış 1)."""


def cikti_dizini(olcek: str = "tam") -> Path:
    return oyun.CIKTI if olcek == "tam" else oyun.CIKTI / "kucuk"


def hedef(olcek: str = "tam") -> Path:
    return cikti_dizini(olcek) / "analiz.json"


def kod_ozeti() -> str:
    """Analizi belirleyen kodun özeti (LF): bu dosya ve `KOD_MODULLERI`."""
    h = hashlib.sha256()
    for y in (Path(__file__).resolve(), *(simulasyon.PAKET_KOKU / f"{m}.py" for m in KOD_MODULLERI)):
        h.update(y.name.encode() + b"\0" + y.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    h.update(str(SURUM).encode())
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Saf hesaplar (testler sahte tablolarla çağırır)
# ---------------------------------------------------------------------------


def kesif_sezonu(adaylar: pd.DataFrame, gecmis: pd.DataFrame, karar_ani, lansman_ilk) -> dict:
    """Adaylar ve karar anı geçmişinden KEŞİF sayıları (modül notu)."""
    q = adaylar["plan_adet"].astype(np.int64)
    t, l0 = pd.Timestamp(karar_ani), pd.Timestamp(lansman_ilk)
    kap = gecmis["kapandi"].astype(bool)
    planli = kap & gecmis["plan_adet"].notna()
    k = gecmis[planli]
    k = k[k["plan_adet"].astype("float64") > 0]
    r = (k["satis_adet_t"].astype("float64").clip(lower=0) / k["plan_adet"].astype("float64")).to_numpy()
    sezonlar = gecmis.groupby(gecmis["sezon_kodu"].astype(str)).agg(
        option=("option_id", "size"), kapanmis=("kapandi", "sum"))
    return {
        "aday": int(len(adaylar)), "plan_toplam": int(q.sum()), "plan_min": int(q.min()), "plan_max": int(q.max()),
        "karar_ani": t.date().isoformat(), "lansman_ilk": l0.date().isoformat(),
        "karar_lansman_gun": int((l0 - t).days),
        "gecmis_option": int(len(gecmis)), "gecmis_kapanmis": int(kap.sum()), "gecmis_acik": int((~kap).sum()),
        "gecmis_planli_kapanmis": int(len(k)),
        "gecmis_sezonlar": {z: {"option": int(row["option"]), "kapanmis": int(row["kapanmis"])}
                            for z, row in sezonlar.sort_index().iterrows()},
        "oran_satis": float(np.minimum(r, 1.0).mean()) if len(r) else None,
        "oran_talep": float(r.mean()) if len(r) else None,
    }


def kapasite_teshisi(teshis: pd.DataFrame, optionlar: pd.DataFrame, tedarikci_idx, gizli_tedarikci: pd.DataFrame,
                     dunya_ilk_alim, sezon: str, moq) -> dict:
    """Lumoda ilk alımının MOQ ve kapasite teşhisi, bir sezon (modül notu). `teshis`: `plan.ilk_alim(...,
    teshis=True)`'nın tablosu; `moq`: option başına MOQ (menşeden)."""
    from perakende_veri.v4.plan import moq_yuvarla

    opt = optionlar.reset_index(drop=True)
    ted = np.asarray(tedarikci_idx)
    sezon_mu = (opt["sezon_kodu"].astype(str) == sezon).to_numpy()
    koll = sezon_mu & (opt["line"].astype(str) == hakem.LINE).to_numpy()
    tahmin = teshis["talep_tahmini"].to_numpy(dtype=float)
    adet = teshis["ilk_alim"].to_numpy(dtype=np.int64)
    moq_bagli = moq_yuvarla(tahmin, 0) < np.asarray(moq)
    kapasite = gizli_tedarikci["kapasite_sezon_adet"].to_numpy(dtype=np.int64)
    kullanim = pd.Series(adet[sezon_mu]).groupby(ted[sezon_mu]).sum()
    doluluk = kullanim / pd.Series(kapasite[kullanim.index.to_numpy()], index=kullanim.index)
    dolu = set(doluluk.index[doluluk >= DOLU_ESIGI].tolist())
    return {
        "ilk_alim_ayni": bool(np.array_equal(adet, np.asarray(dunya_ilk_alim, dtype=np.int64))),
        "moq_option": int((moq_bagli & koll).sum()),
        "kapasite_kirpilan": int((teshis["kapasite_kirpildi"].to_numpy(dtype=bool) & koll).sum()),
        "tedarikci": int(len(set(ted[koll].tolist()))),
        "dolu_tedarikci": int(len(dolu & set(ted[koll].tolist()))),
        "dolu_option": int(np.isin(ted[koll], sorted(dolu)).sum()),
        "en_dolu": float(doluluk.loc[sorted(set(ted[koll].tolist()))].max()),
    }


def kahin_mekanizmasi(D: pd.Series, q: pd.Series, degerle: pd.DataFrame | None) -> dict:
    """Gerçek talep D ↔ plan q ve kâhinin kaydedilmiş değerlemesi (modül notu)."""
    D = D.astype(np.int64)
    q = q.astype(np.int64).reindex(D.index)
    if q.isna().any() or len(D) == 0:
        raise ValueError("D ve q aynı option'ları taşımalı")
    o = {"n": int(len(D)), "d_buyuk_q": int((D > q).sum()), "d_kucuk_q": int((D < q).sum()),
         "toplam_d": int(D.sum()), "toplam_q": int(q.sum())}
    if degerle is not None:
        d = degerle.assign(option_id=degerle["option_id"].astype(str)).set_index("option_id")
        if set(d.index) != set(D.index.astype(str)):
            raise ValueError("değerleme tablosu D'nin option'larını taşımıyor")
        net = d["net"].astype(float)
        kes = d.index[d["kes"].astype(bool).to_numpy()]
        dk = set(D.index[(D < q).to_numpy()].astype(str))
        o["kahin_talep"] = {"kes": int(len(kes)), "net_negatif": int((net < 0).sum()), "net_min": float(net.min()),
                            "net_min_option": str(net.idxmin()),
                            "net_min_d_kucuk_q": float(net[sorted(dk)].min()) if dk else None,
                            "kesilen_d_kucuk_q": bool(set(kes) <= dk)}
    return o


def agirlikli_pay(hata: list[dict], agirlik: pd.Series) -> dict:
    """`gecis_hatasi` satırlarının (alt kategori, kestirim, gerçek) `agirlik`la ortalaması."""
    h = pd.DataFrame(hata).set_index("alt_kategori")
    w = agirlik.reindex(h.index).fillna(0.0).astype(float)
    if w.sum() <= 0:
        raise ValueError("ağırlık yok")
    return {"gercek": float((h["gercek"] * w).sum() / w.sum()), "kestirim": float((h["kestirim"] * w).sum() / w.sum()),
            "agirlik": {str(a): float(x) for a, x in w.items()}}


# ---------------------------------------------------------------------------
# Okuma (önbellekten; koşmaz)
# ---------------------------------------------------------------------------


def lumoda_adi(yol: int) -> str:
    return oyun.Kosum(int(yol), None, LUMODA).ad


def kosu_oku(onbellek: Path, ad: str, anahtar: str):
    """Önbellekteki koşunun tembel kaydı; yoksa `Eksik`. `simulasyon.kos`'u çağırmaz (modül notu)."""
    k = motor._oku_tembel(motor._dizin(Path(onbellek), ad, anahtar), anahtar)
    if k is None:
        raise Eksik(f"önbellekte yok: {ad}_{anahtar[:20]} (önce python -m rasyonalizasyon.oyun izgara)")
    return k


def kayip_agirligi(lum, karar_ani, gun: int = kaynak.GECMIS_GUN) -> pd.Series:
    """alt_kategori → karar anından önceki `gun` günde Σ karşılanmayan talep (bütün line'lar; `gercek`)."""
    u = lum.tablo("urun", ["urun_id", "alt_kategori"])
    t = pd.Timestamp(karar_ani)
    con = duckdb.connect(":memory:")
    try:
        con.register("u", u.astype(str))
        yol = str(lum._yol("gercek")).replace("'", "''") if isinstance(lum, motor.KosuKaydi) else None
        if yol is None:
            con.register("g", lum.gercek[["tarih", "urun_id", "karsilanmayan"]])
            kaynak_ = "g"
        else:
            kaynak_ = f"read_parquet('{yol}')"
        df = con.execute(
            f"select u.alt_kategori, sum(g.karsilanmayan)::double as u from {kaynak_} g "
            "join u on u.urun_id = cast(g.urun_id as varchar) where g.tarih >= ? and g.tarih < ? group by 1",
            [t - pd.Timedelta(days=gun), t]).df()
    finally:
        con.close()
    return df.set_index("alt_kategori")["u"].sort_index()


def _karar_kaydi(kararlar: Path, ad: str) -> dict:
    y = Path(kararlar) / f"{ad}.json"
    if not y.is_file():
        raise Eksik(f"karar kaydı yok: {y}")
    return json.loads(y.read_text(encoding="utf-8"))


def _baglanti(ortam: oyun.Ortam, lum0_anahtar: str):
    if ortam.yayimlanan_v4_mu(0):
        return ortak_kaynak.baglan()
    yol = ortam.yayimlanan / f"{lumoda_adi(0)}_{lum0_anahtar[:20]}_yayimlanan.duckdb"
    if not yol.is_file():
        raise Eksik(f"yol 0 Lumoda'sının yayımlanan biçimi yok: {yol} (önce izgara)")
    return duckdb.connect(str(yol), read_only=True)


# ---------------------------------------------------------------------------
# Ölçüm
# ---------------------------------------------------------------------------


def _kesif(ortam: oyun.Ortam, lum0_anahtar: str) -> dict:
    from perakende_veri.v4 import plan as v4_plan
    from perakende_veri.v4 import sabitler as v4_sabitler

    sonuc = {}
    con = _baglanti(ortam, lum0_anahtar)
    try:
        for s in sabitler.OYUN_SEZONLARI:
            t = kaynak.karar_ani(con, s)
            l0 = con.execute("select min(lansman_tarihi)::date from urun where line = 'Collection' "
                             "and sezon_kodu = ?", [s]).fetchone()[0]
            sonuc[s] = kesif_sezonu(kaynak.adaylar(con, s), kaynak.gecmis(con, t), t, l0)
    finally:
        con.close()
    w = motor.dunya(ortam.olcek)
    adet, t_df = v4_plan.ilk_alim(w.plan_ozeti, w.optionlar, w.tedarikci_idx, w.gizli_tedarikci, teshis=True)
    mense = w.gizli_tedarikci["mense"].to_numpy()[np.asarray(w.tedarikci_idx)]
    moq = np.array([v4_sabitler.MENSE_V4[m]["moq"] for m in mense], dtype=np.int64)
    for s in sabitler.OYUN_SEZONLARI:
        sonuc[s].update(kapasite_teshisi(t_df, w.optionlar, w.tedarikci_idx, w.gizli_tedarikci, w.ilk_alim, s, moq))
    del w
    simulasyon.dunya.cache_clear()
    return sonuc


def olc(ortam: oyun.Ortam, *, kesif: bool = True, gecis_olc: bool = True) -> dict:
    """analiz.json'un içeriği (modül notu). `oyun.json` gerekir; eksik koşu ya da girdi `Eksik`."""
    o = json.loads(ortam.oyun_yolu.read_text(encoding="utf-8")) if ortam.oyun_yolu.is_file() else None
    if o is None:
        raise Eksik(f"{ortam.oyun_yolu} yok (önce python -m rasyonalizasyon.oyun olc)")
    kosular = o.get("kosular", {})
    lum0 = kosular.get(lumoda_adi(0))
    if lum0 is None:
        raise Eksik("oyun.json'da yol 0 Lumoda kaydı yok")
    t0 = time.perf_counter()
    sonuc = {"kod": kod_ozeti(), "olcek": ortam.olcek, "kaynak": "yayimlanan" if ortam.yayimlanan_v4_mu(0) else
             f"kosu:{lum0['anahtar']}", "lumoda_anahtar": {}, "karar_anahtar": {}, "kahinler": {}, "gecis": {}}
    if kesif:
        sonuc["kesif"] = _kesif(ortam, lum0["anahtar"])
    for p in sabitler.YOLLAR:
        r = kosular.get(lumoda_adi(p))
        if r is None:
            continue
        lum = kosu_oku(ortam.onbellek, lumoda_adi(p), r["anahtar"])
        sonuc["lumoda_anahtar"][str(p)] = r["anahtar"]
        sonuc["kahinler"][str(p)] = {}
        for s in sabitler.OYUN_SEZONLARI:
            ad = oyun.Kosum(p, s, "kahin_talep").ad
            d = None
            if ad in kosular:
                k = _karar_kaydi(ortam.kararlar, ad)
                if k.get("anahtar") != kosular[ad].get("anahtar"):
                    raise Eksik(f"{ad}: karar kaydının anahtarı oyun.json'dakiyle aynı değil (önce olc)")
                d = pd.read_parquet(ortam.cikti / k["degerle_tablosu"])
                sonuc["karar_anahtar"][ad] = k["anahtar"]
            sonuc["kahinler"][str(p)][s] = kahin_mekanizmasi(hakem.gercek_talep(lum, s), hakem.ilk_alim(lum, s), d)
        if p == 0 and gecis_olc:
            sonuc["gecis"] = _gecis(ortam, o, lum, sonuc.get("kesif"))
        del lum
    sonuc["sure_sn"] = round(time.perf_counter() - t0, 1)
    return sonuc


def _gecis(ortam: oyun.Ortam, o: dict, lum, kesif: dict | None) -> dict:
    sonuc = {}
    kimlik = o["kosular"][lumoda_adi(0)]["kaynak_kimligi"]
    if ortam.yayimlanan_v4_mu(0) and kimlik != "v4:" + json.dumps(motor.veri_parmak_izi(), ensure_ascii=False):
        raise Eksik("yol 0'ın kaynak kimliği bugünkü v4 dosyası değil (önce izgara ve olc)")
    for s in sabitler.OYUN_SEZONLARI:
        okuma = oyun._sha([kimlik, s, oyun.okuma_kodu()])
        yollar = [ortam.girdiler / f"{lumoda_adi(0)}_{s}_{tur}_{okuma[:16]}.parquet" for tur in ("olaylar", "satis")]
        if not all(y.is_file() for y in yollar):
            raise Eksik(f"geçiş girdileri önbellekte yok ({yollar[0].name}; önce izgara)")
        olaylar, satis = (pd.read_parquet(y) for y in yollar)
        e = gecis.olay_tablosu(olaylar, satis)
        pl = gecis.plasebo_tablosu(olaylar, satis)
        hata = o.get("yollar", {}).get("0", {}).get("gecis_hatasi", {}).get(s)
        if not hata:
            raise Eksik(f"oyun.json yollar[0].gecis_hatasi[{s}] yok")
        t = kesif[s]["karar_ani"] if kesif else None
        if t is None:
            with _baglanti(ortam, o["kosular"][lumoda_adi(0)]["anahtar"]) as con:
                t = kaynak.karar_ani(con, s).isoformat()
        sonuc[s] = {"olay_sayisi": int(len(e)), "zincir": float(gecis.tahmin(e)),
                    "plasebo": float(gecis.plasebo_orani(pl)), "plasebo_pencere": int(len(pl)),
                    **agirlikli_pay(hata, kayip_agirligi(lum, t))}
        del olaylar, satis, e, pl
    return sonuc


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="analiz.py", description=__doc__.split("\n")[0])
    ap.add_argument("--olcek", default="TAM", type=str.upper, choices=["TAM", "KUCUK"])
    ap.add_argument("--hedef", type=Path, default=None, help="analiz.json'un yazılacağı dosya (varsayılan cikti/)")
    a = ap.parse_args(argv)
    olcek = a.olcek.lower()
    ortam = oyun.Ortam(olcek=olcek, cikti=cikti_dizini(olcek))
    try:
        sonuc = olc(ortam)
    except Eksik as e:
        print(f"Eksik: {e}", file=sys.stderr)
        return 1
    yol = hedef(olcek) if a.hedef is None else a.hedef
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(yol.name + ".yaziliyor")
    gecici.write_text(json.dumps(sonuc, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    gecici.replace(yol)
    print(f"{yol} yazıldı ({sonuc['sure_sn']} sn); KÂHİN yolları: {', '.join(sorted(sonuc['kahinler']))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

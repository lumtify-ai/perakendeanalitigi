"""Koşusuz keşif analizi: raporun KEŞİF bölümünün yayımlanan veriden ölçümleri (`cikti/analiz.json`).

    cd vakalar/yasam-egrisi
    PYTHONIOENCODING=utf-8 .venv/Scripts/python analiz.py              # yol 0, iki test sezonu
    PYTHONIOENCODING=utf-8 .venv/Scripts/python analiz.py --yol 1      # yolun Lumoda koşusundan

Ölçüm tarafıdır (paket dışında, vaka kökünde; `rapor.py` gibi). Hiçbir sayı elle konmaz: hepsi kayıt
tablosundan ve maruziyet tablosundan ölçülür. Simülasyon koşmaz; yol 0'da kaynak yayımlanan v4
DuckDB'si, yol p > 0'da yolun Lumoda koşusunun yayımlanan biçimidir (o koşu önbellekte olmalı).
Gizli gerçek **okunmaz**: bu dosya `hakem`i içe aktarmaz.

**Ne ölçülür.** Üçü de raporun KEŞİF bölümünün satırları:

    kayit       satır, hücre, option, mağaza, alt kategori, en geç hafta, Σ stoklu gün (`N`),
                Σ düzeltilmiş satış (`A`) ve alt kategori kırılımı (kırılımın toplamı bütünü verir)
    ham         aynı hücre × hafta, stoksuz günler dahil ham brüt satış (E0'ın girdisi)
    maruziyet   satır, ölçülemeyen (NaN) sayısı ve payı, ortalama, p10/p50/p90, dilim kenarları,
                dilim başına satır (−1 = ölçülemeyen), kardeş sayısı ve DEVAMLI kardeş ortalaması,
                kardeşsiz satır

`kod`: analizi belirleyen kodun özeti (bu dosya, `kayit.py`, `maruziyet.py`, `sabitler.py`); rapor
eski bir `analiz.json`'u reddeder (eski keşif sayısı yazıya girmesin).

**Neden `oyun.json` yetmiyor.** Izgara kaydı yol başına yalnız beş sayı taşır (`YolGirdisi.bilgi`:
satır, hücre, ham satır, maruziyetin ortalaması ve NaN payı). Yazıların keşif bölümü dilim kenarlarını,
kardeş sayılarını ve alt kategori kırılımını da basacak. Rapor ikisini **çapraz** okur: ortak beş sayı
iki kaynakta aynı değilse korunum düşer.
"""

import argparse
import gc
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from markdown import oyun as md_oyun
from markdown import ogrenme

from yasam_egrisi import kayit as kayit_modulu
from yasam_egrisi import maruziyet as maruziyet_modulu
from yasam_egrisi import ortam as ortam_modulu
from yasam_egrisi import sabitler

KOK = Path(__file__).resolve().parent
SURUM = 1
# Keşif sayılarını belirleyen kod (rapor özeti tutmayan analiz.json'u reddeder)
KOD_DOSYALARI = (Path(__file__), Path(kayit_modulu.__file__), Path(maruziyet_modulu.__file__),
                 Path(sabitler.__file__))


def kod_ozeti(dosyalar=KOD_DOSYALARI) -> str:
    """Analizi belirleyen kodun özeti (satır sonu normalize edilir: Windows ↔ Unix aynı özet)."""
    h = hashlib.sha256()
    for d in dosyalar:
        h.update(Path(d).read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()[:16]


# ---------------------------------------------------------------------------
# Ölçümler (saf: DataFrame alır, sözlük döner — bağlantı istemez)
# ---------------------------------------------------------------------------


def olc_kayit(kayit: pd.DataFrame) -> dict:
    """Kayıt tablosunun sayıları ve alt kategori kırılımı (kırılımın toplamı bütünü verir)."""
    alt = {}
    for ad, x in kayit.groupby(kayit["alt_kategori"].astype(str), sort=True):
        alt[str(ad)] = {"satir": int(len(x)), "stoklu_gun": float(x["N"].sum()),
                        "duzeltilmis_satis": float(x["A"].sum())}
    return {"satir": int(len(kayit)), "hucre": int(kayit["hucre"].nunique()),
            "option": int(kayit["urun_id"].nunique()), "magaza": int(kayit["magaza_id"].nunique()),
            "alt_kategori": len(alt), "hafta_maks": int(kayit["hafta"].max()),
            "stoklu_gun": float(kayit["N"].sum()), "duzeltilmis_satis": float(kayit["A"].sum()),
            "alt": alt}


def olc_ham(ham: pd.DataFrame) -> dict:
    """Ham tablonun sayıları (E0'ın girdisi: stoksuz günler dahil)."""
    return {"satir": int(len(ham)), "hucre": int(ham["hucre"].nunique()),
            "brut_satis": float(ham["A"].sum()), "gun": float(ham["N"].sum())}


def olc_maruziyet(m: pd.DataFrame, dilim_sayisi: int = sabitler.MARUZIYET_DILIM) -> dict:
    """Maruziyet tablosunun dağılımı, dilimleri ve kardeş sayıları.

    Dilim `maruziyet.dilim`in kendisiyle hesaplanır (rapor dilim satırlarını basıyor; ikinci bir
    dilimleme kodu iki tanım yaratırdı). Kenarlar aynı kuralın yüzdelikleridir."""
    v = m["maruziyet"].to_numpy(np.float64)
    bilinen = v[~np.isnan(v)]
    d = maruziyet_modulu.dilim(m["maruziyet"], dilim_sayisi)
    sayim = d.value_counts().to_dict()
    kenar = (np.quantile(bilinen, np.arange(1, dilim_sayisi) / dilim_sayisi).tolist()
             if len(bilinen) else [])
    olculemeyen = int(len(v) - len(bilinen))
    return {"satir": int(len(m)), "olculemeyen": olculemeyen,
            "olculemeyen_payi": (olculemeyen / len(m)) if len(m) else 0.0,
            "ortalama": float(bilinen.mean()) if len(bilinen) else float("nan"),
            "p10": float(np.quantile(bilinen, 0.10)) if len(bilinen) else float("nan"),
            "p50": float(np.quantile(bilinen, 0.50)) if len(bilinen) else float("nan"),
            "p90": float(np.quantile(bilinen, 0.90)) if len(bilinen) else float("nan"),
            "dilim_kenarlari": kenar,
            "dilim_satirlari": {str(int(i)): int(sayim.get(i, 0))
                                for i in (-1, *range(dilim_sayisi))},
            "kardes_ortalama": float(m["kardes_sayisi"].mean()),
            "kardes_min": int(m["kardes_sayisi"].min()), "kardes_maks": int(m["kardes_sayisi"].max()),
            "kardessiz_satir": int((m["kardes_sayisi"] == 0).sum()),
            "devamli_ortalama": float(m["devamli_kardes"].mean()),
            "devamli_maks": int(m["devamli_kardes"].max())}


def olc_sezon(k, m: pd.DataFrame) -> dict:
    """Bir sezonun bloğu: `k` bir `tipler.Kayit`, `m` onun maruziyet tablosu."""
    return {"kayit": olc_kayit(k.kayit), "ham": olc_ham(k.ham), "maruziyet": olc_maruziyet(m),
            "ogrenilen": k.ogrenilen.kimlik(), "bitis": str(k.bitis)}


# ---------------------------------------------------------------------------
# Kaynak (tek bağlantı) ve yazma
# ---------------------------------------------------------------------------


def olc(yol: int = 0, sezonlar=sabitler.TEST_SEZONLARI, ortam=None) -> dict:
    """Yolun kayıt ve maruziyet tablolarını **tek** yayımlanan bağlantıda ölçer (`oyun.yol_girdisi`
    ile aynı kapı, ama ızgara kaydı yazmaz)."""
    ortam = ortam or ortam_modulu.kur()
    Y = md_oyun.Yol(int(yol), ortam)
    sezon_blok = {}
    with tempfile.TemporaryDirectory(prefix="yasam_egrisi_analiz_") as gecici:
        con, kimlik = Y._baglanti(Path(gecici))
        try:
            if kimlik is None:
                kimlik = ogrenme.kaynak_kimligi_bul(con)
            for sezon in sezonlar:
                k = kayit_modulu.kayit_uret(con, int(yol), sezon, ortam.ogrenme, kimlik)
                m = maruziyet_modulu.maruziyet_tablosu(con, k.kayit, k.bitis)
                sezon_blok[sezon] = olc_sezon(k, m)
                del k, m
                gc.collect()
        finally:
            con.close()
            gc.collect()
    return {"surum": SURUM, "olcek": ortam.olcek, "kod": kod_ozeti(), "yol": int(yol),
            "kaynak": Y.kaynak_adi, "sezonlar": sezon_blok}


def yaz(yol: int = 0, sezonlar=sabitler.TEST_SEZONLARI, ortam=None) -> dict:
    """`olc`un çıktısını `cikti/analiz.json`'a yazar (önce geçici dosyaya, sonra yer değiştirerek)."""
    ortam = ortam or ortam_modulu.kur()
    kayit = olc(yol, sezonlar, ortam)
    hedef = Path(ortam.cikti) / "analiz.json"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_suffix(".json.yaziliyor")
    gecici.write_text(json.dumps(kayit, ensure_ascii=False, indent=1), encoding="utf-8")
    gecici.replace(hedef)
    return kayit


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="analiz.py", description=__doc__.split("\n")[0])
    p.add_argument("--yol", type=int, default=0, help="talep yolu (0 = yayımlanan v4)")
    p.add_argument("--olcek", default="tam", help="TAM ya da KUCUK")
    p.add_argument("--sezon", action="append", help="ölçülecek sezon (yinelenebilir)")
    a = p.parse_args(argv)
    ortam = ortam_modulu.kur(a.olcek.lower())
    kayit = yaz(a.yol, tuple(a.sezon) if a.sezon else sabitler.TEST_SEZONLARI, ortam)
    for sezon, blok in kayit["sezonlar"].items():
        print(f"{sezon}: kayıt {blok['kayit']['satir']} satır, {blok['kayit']['hucre']} hücre; "
              f"maruziyet ortalaması {blok['maruziyet']['ortalama']:.4f}, "
              f"ölçülemeyen {blok['maruziyet']['olculemeyen']}")
    print(f"{Path(ortam.cikti) / 'analiz.json'} yazıldı (kod {kayit['kod']})")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

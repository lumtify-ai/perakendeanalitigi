"""Hikâye sahnesi (yazı 1, spec §5.2): Lumoda'nın manşet pazartesilerinde, yol 0'da.

(a) **Sınırdaki şehir.** DEPO'dan mağazasına planlanan sürüşü (`mesafe.plan_dk`, çarpan 1; şehrin
mağazalarının medyanı) günlük sürüş sınırına (`surucu_kurali.gunluk_surus_dk`, 9 saat) en çok
`SAHNE_YAKIN_DK` dakika yakın şehirler arasından Lumoda'nın en çok geç kaldığı şehir: geç teslimat
(bir payı `pencere_ihlali` ya da `gun_kaymasi`) sayısı, rotalı teslimat sayısı; eşitlikte ad sırası.

(b) **Uzak şehrin parsiyeli.** `SAHNE_UZAK_SEHIR`'in (Erzurum) parsiyel TL'si: toplam ve pazartesi
başına (manşet gün sayısına bölünür), parsiyel teslimat sayısı. Parsiyelin zaman modeli yoktur:
uzak şehir için geç kalma söylenmez. Uzak şehrin planlanan sürüşü ve rotalı teslimatı (Lumoda'da 0),
parsiyelin tarifesi (palet başına, km dilimi) ve Lumoda'nın parsiyele ayırdığı mağazaların DEPO'ya en
yakını ile rotalı gönderdiklerinin en uzağı (km).

(c) **Hikâyenin dayandığı Lumoda olguları** (Ruling R42: yazının her iddiası raporda). Sefer sayısı ve
pazartesi başına seferi; kalkışlar (`cikis_dk`, pazartesinin 00.00'ından dakika) ve ertesi gün kalkan
sefer; kalkışın saat dilimi; birden çok şehre uğrayan sefer; kiralık seferin çıktığı her (pazartesi, araç
tipi) kümesinde kendi filonun o tipteki bütün araçlarının seferde olup olmadığı. Sınırdaki her şehir için:
sefer, teslimat alınan, tek seferli ve geç teslimatı olan pazartesi; araç tipleri; en sık kalkış saati;
dinlenmeli sefer (`dinlenme_dk` > 0); en sık varış günü (gerçekleşen varış, pazartesiye göre); mağaza
pencerelerinin açılış ve kapanış aralığı. Hepsi yayımlanan tablolardan ve Lumoda'nın yol 0 ölçümünden.
"""

from __future__ import annotations

import math

import pandas as pd

from . import sabitler as s


def sinirdaki_sehirler(veri) -> pd.DataFrame:
    """Şehir başına planlanan sürüş (mağazaların medyanı, dk) ve sınıra uzaklığı; yakın olanlar."""
    t = veri.tablolar
    d = t["dugum"]
    m = t["mesafe"]
    magaza = d[d.tip == "magaza"][["dugum_id", "sehir"]]
    x = m[m.kaynak == s.DEPO].merge(magaza, left_on="hedef", right_on="dugum_id")
    sinir = float(t["surucu_kurali"].gunluk_surus_dk.iloc[0])
    sehir = x.groupby("sehir").plan_dk.median().rename("surus_dk").to_frame()
    sehir["sinir_dk"] = sinir
    sehir["uzaklik_dk"] = sehir.surus_dk - sinir
    sehir["yakin"] = sehir.uzaklik_dk.abs() <= s.SAHNE_YAKIN_DK
    return sehir.sort_values("surus_dk")


def _sayilar(seri: pd.Series) -> dict:
    """Değer → sayı (değere göre sıralı; JSON için anahtar metin)."""
    return {str(k): int(n) for k, n in seri.value_counts().sort_index().items()}


def _en_sik(seri: pd.Series) -> tuple[int, int]:
    """(en sık değer, kaç kez); eşitlikte küçük değer."""
    n = seri.value_counts()
    en = int(min(n[n == n.max()].index))
    return en, int(n[en])


def _sehir_olgulari(c, d, sf, teslimat, mt, magaza) -> dict:
    """Sınırdaki bir şehrin seferleri ve pencereleri (modül belgesi, (c))."""
    sc = sf[sf.sehir == c]
    dc = d[d.sehir == c]
    tc = teslimat[teslimat.sehir == c]
    saat, saat_n = _en_sik((sc.cikis_dk % 1440 // 60).astype(int))
    vg, vg_n = _en_sik((dc.drop_duplicates("teslimat_id").gerceklesen_varis_dk // 1440).astype(int))
    p = mt[mt.magaza_id.isin(magaza[magaza.sehir == c].dugum_id)]
    gunluk = sc.groupby("tarih").size()
    return {
        "sefer": int(len(sc)),
        "pazartesi": int(tc.tarih.nunique()),
        "tek_seferli_pazartesi": int((gunluk == 1).sum()),
        "gec_pazartesi": int(tc[tc.gec].tarih.nunique()),
        "arac": _sayilar(sc.arac_tipi),
        "kalkis_saat": saat,
        "kalkis_saat_sefer": saat_n,
        "dinlenen_sefer": int((sc.dinlenme_dk > 0).sum()),
        "varis_gunu": vg,
        "varis_gunu_teslimat": vg_n,
        "pencere_bas_dk": [float(p.pencere_bas_dk.min()), float(p.pencere_bas_dk.max())],
        "pencere_bit_dk": [float(p.pencere_bit_dk.min()), float(p.pencere_bit_dk.max())],
    }


def sahne(kosu) -> dict:
    """`kosu` bir `kosucu.Kosucu`: Lumoda'nın manşet, yol 0 ölçümünü ondan alır (modül belgesi)."""
    from .kosucu import gun_kumeleri  # döngüsel içe aktarma: kosucu bu modülü içe aktarır

    v = kosu.veri
    man = gun_kumeleri(v)["manset"]
    o = kosu.lumoda_olcumu(man, 0)
    sehir_of = v.tablolar["dugum"].set_index("dugum_id").sehir
    sehirler = sinirdaki_sehirler(v)
    yakin = sehirler[sehirler.yakin]

    d = o.durak.assign(gec=o.durak.pencere_ihlali | o.durak.gun_kaymasi, sehir=o.durak.hedef.map(sehir_of))
    tes = d.groupby("teslimat_id").agg(gec=("gec", "any"), sehir=("sehir", "first"), tarih=("tarih", "first"))
    sayi = tes.groupby("sehir").agg(gec=("gec", "sum"), teslimat=("gec", "size"))
    aday = sayi[sayi.index.isin(yakin.index)].reset_index().sort_values(["gec", "sehir"], ascending=[False, True])
    if aday.empty:
        raise ValueError(f"sürüş sınırına {s.SAHNE_YAKIN_DK} dk yakın rotalı şehir yok")
    en = aday.iloc[0]
    seferler = d[d.sehir == en.sehir].drop_duplicates(["tarih", "rota_no"])

    p = o.parsiyel.assign(sehir=o.parsiyel.hedef.map(sehir_of))
    uzak = p[p.sehir == s.SAHNE_UZAK_SEHIR]

    t = v.tablolar
    magaza = t["dugum"][t["dugum"].tip == "magaza"][["dugum_id", "sehir"]]
    km = t["mesafe"][t["mesafe"].kaynak == s.DEPO].set_index("hedef")
    sehir_sayisi = d.groupby(["tarih", "rota_no"]).sehir.agg(sehir_sayisi="nunique", sehir="first")
    sf = o.sefer.merge(sehir_sayisi, left_on=["tarih", "rota_no"], right_index=True, how="left")
    sf_gun = sf.tarih.nunique()
    kendi = t["filo"][t["filo"].sahiplik == "oz"].groupby("arac_tipi").size()
    kume = sf.groupby(["tarih", "arac_tipi"]).agg(kiralik=("kiralik", "sum"), kendi=("kiralik", lambda x: int((~x).sum())))
    kume = kume[kume.kiralik > 0].reset_index()
    dolu = kume.kendi >= kume.arac_tipi.map(kendi).fillna(0)
    dilim = (sf.cikis_dk % 1440 // 360).astype(int).map({0: "00–06", 1: "06–12", 2: "12–18", 3: "18–24"})
    uzak_magaza = magaza[magaza.sehir == s.SAHNE_UZAK_SEHIR].dugum_id
    tarife = t["parsiyel_tarife"]
    return {
        "yakin_sehirler": {str(c): {"surus_dk": float(r.surus_dk), "gec": int(sayi.gec.get(c, 0)),
                                    "teslimat": int(sayi.teslimat.get(c, 0)),
                                    **_sehir_olgulari(c, d, sf, tes, t["magaza_teslim"], magaza)}
                           for c, r in yakin.iterrows()},
        "lumoda": {
            "sefer": int(len(sf)),
            "pazartesi": int(sf_gun),
            "sefer_pazartesi": float(len(sf) / len(man)),
            "kalkis_dk_en_erken": float(sf.cikis_dk.min()),
            "kalkis_dk_en_gec": float(sf.cikis_dk.max()),
            "ertesi_gun_kalkan": int(((sf.cikis_dk >= 1440) & (sf.cikis_dk < 2880)).sum()),
            "kalkis_dilim": {k: int(n) for k, n in dilim.value_counts().sort_index().items()},
            "cok_sehirli_sefer": int((sf.sehir_sayisi > 1).sum()),
            "kiralik_sefer": int(sf.kiralik.sum()),
            "kiralik_kume": int(len(kume)),
            "kiralik_kume_filo_dolu": int(dolu.sum()),
            "gunluk_dinlenme_dk": float(t["surucu_kurali"].gunluk_dinlenme_dk.iloc[0]),
        },
        "uzak_surus_dk": float(km.plan_dk.reindex(uzak_magaza).median()),
        "uzak_rotali_teslimat": int((tes.sehir == s.SAHNE_UZAK_SEHIR).sum()),
        "parsiyel_en_yakin_km": float(km.km.reindex(p.hedef.unique()).min()),
        "rotali_en_uzak_km": float(km.km.reindex(d.hedef.unique()).max()),
        "parsiyel_tarife": [[float(r.km_alt), None if math.isinf(r.km_ust) else float(r.km_ust), float(r.palet_tl)]
                            for r in tarife.itertuples()],
        "sinir_dk": float(sehirler.sinir_dk.iloc[0]),
        "sehir": str(en.sehir),
        "surus_dk": float(sehirler.surus_dk[en.sehir]),
        "gec": int(en.gec),
        "teslimat": int(en.teslimat),
        "sefer": int(len(seferler)),
        "gun_sayisi": int(len(man)),
        "uzak_sehir": s.SAHNE_UZAK_SEHIR,
        "uzak_parsiyel_tl": float(uzak.tl.sum()),
        "uzak_parsiyel_tl_pazartesi": float(uzak.tl.sum() / len(man)),
        "uzak_parsiyel_teslimat": int(uzak.teslimat_id.nunique()),
        "uzak_parsiyel_palet": float(uzak.palet.sum()),
        "parsiyel_tl": float(p.tl.sum()),
    }

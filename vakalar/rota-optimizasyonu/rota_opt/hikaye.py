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

`maliyet` (yazı 2) ve `pencere` (yazı 3) aynı kuralla (R42) o yazıların olgularını verir: tarife, sürücü
saatinin kalemleri, Lumoda'nın kuralının ölçülen hâli ve pencereler; K2'nin seferlerinin Lumoda'nınkilerle
karşılaştırması, tutturduğu güvenlik payı ve sınırdaki şehirlerin geçi. Planlar önbellekten okunur, kol
koşmaz; planlanan çizelge ölçüm çekirdeğinin çarpansız (`gizli=None`) çizelgesidir.
"""

from __future__ import annotations

import math

import pandas as pd
from perakende_veri.lojistik import rota as _rota
from perakende_veri.lojistik import sabitler as _ls

from . import girdi, kollar, olcu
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


# ---------------------------------------------------------------------------
# Yazı 2: bir seferin maliyeti
# ---------------------------------------------------------------------------

SURE_KALEMLERI = ("surus", "mola", "dinlenme", "bekleme", "bosaltma")


def _sure_saat(sefer: pd.DataFrame) -> dict:
    """Seferlerin süresi (kalkıştan depoya dönüşe; sürücü saati bununla ödenir) ve kalemleri, saat."""
    d = {k: float(sefer[f"{k}_dk"].sum() / 60) for k in SURE_KALEMLERI}
    d["toplam"] = float(sefer.sure_dk.sum() / 60)
    return d


def _planlanan(plan: pd.DataFrame, tablolar) -> pd.DataFrame:
    """Planlanan çizelgenin durakları (çarpanlar 1) ve her durağın pencere kapanışına kalan payı (dk;
    güne kayan durakta −∞): `hedef_gun`'e göre göreli kapanış eksi teslim."""
    o = _rota.rota_olc_cekirdek(plan, tablolar, None)
    d = o.durak.copy()
    mt = tablolar["magaza_teslim"].set_index("magaza_id")
    rel = (pd.to_datetime(d.hedef_gun) - pd.to_datetime(d.tarih)).dt.days
    d["rel"] = rel
    d["kalan_dk"] = (rel * 1440 + d.hedef.map(mt.pencere_bit_dk) - d.teslim_dk).where(~d.gun_kaymasi, -math.inf)
    return d


def maliyet(kosu, gunler) -> dict:
    """Yazı 2'nin olguları (modül belgesi): `gunler`'de Lumoda'nın planı ve yol 0 ölçümü."""
    v = kosu.veri
    t = v.tablolar
    a = t["arac_tipi"].sort_values("palet", kind="stable")
    filo = t["filo"][t["filo"].sahiplik == "oz"].groupby("arac_tipi").size()
    tarife = {str(r.arac_tipi): {"palet": float(r.palet), "sefer_tl": float(r.sefer_tl), "km_tl": float(r.km_tl),
                                 "surucu_saat_tl": float(r.surucu_saat_tl), "oz_arac": int(filo.get(r.arac_tipi, 0))}
              for r in a.itertuples()}
    o = kosu.lumoda_olcumu(gunler, 0)
    d = _planlanan(kollar.k0_lumoda(girdi.kol_girdisi(v, gunler)), t)
    d = d.sort_values(["tarih", "rota_no", "sira"], kind="stable")
    sefer = d.groupby(["tarih", "rota_no"], sort=True)
    artan = sefer.hedef.agg(lambda x: list(x) == sorted(x))
    ilk = d[d.sira == 1].drop_duplicates(["tarih", "rota_no"])
    ilk_varis = ilk.planlanan_varis_dk - ilk.rel * 1440
    kural_dk = float(_ls.LUMODA_ILK_VARIS_DK)
    gec = d[d.pencere_ihlali | d.gun_kaymasi]
    mt = t["magaza_teslim"]
    uzun = mt.pencere_bit_dk - mt.pencere_bas_dk
    return {
        "tarife": tarife,
        "kiralik_prim": float(_ls.KIRALIK_PRIM),
        "parsiyel_esik_km": float(_ls.PARSIYEL_ESIK_KM),
        "sefer": int(len(o.sefer)),
        "sure_saat": _sure_saat(o.sefer),
        "dinlenmeli_sefer": int((o.sefer.dinlenme_dk > 0).sum()),
        "kural": {
            "sefer": int(sefer.ngroups),
            "sira_artan": int(artan.sum()),
            # kalkış aşağı yuvarlanır (rota.lumoda_rota_plani): planlanan varış kuraldan en çok 1 dk erken
            "ilk_varis_dk": kural_dk,
            "ilk_varis_kural": int(((ilk_varis <= kural_dk + s.EPS) & (ilk_varis > kural_dk - 1 - s.EPS)).sum()),
            "plan_gec_teslimat": int(gec.teslimat_id.nunique()),
            "plan_gec_sefer": int(len(gec.drop_duplicates(["tarih", "rota_no"]))),
        },
        "pencere": {"magaza": int(len(mt)),
                    "acilis_dk": [float(mt.pencere_bas_dk.min()), float(mt.pencere_bas_dk.max())],
                    "kapanis_dk": [float(mt.pencere_bit_dk.min()), float(mt.pencere_bit_dk.max())],
                    "uzunluk_dk": [float(uzun.min()), float(uzun.median()), float(uzun.max())]},
    }


# ---------------------------------------------------------------------------
# Yazı 3: sıra ve pencere (K2)
# ---------------------------------------------------------------------------


def _seferler(plan: pd.DataFrame) -> pd.DataFrame:
    """Plan seferleri, (tarih, teslimat kümesi, aynı kümenin kaçıncı seferi) indeksli: araç tipi, durak sırası,
    kalkış, ilk teslimat."""
    r = plan[plan.arac_tipi != s.PARSIYEL].sort_values(["tarih", "rota_no", "sira"], kind="stable")
    g = r.groupby(["tarih", "rota_no"], sort=True)
    x = pd.DataFrame({"tip": g.arac_tipi.first(), "sira": g.teslimat_id.agg(tuple), "cikis": g.cikis_dk.first()})
    x["kume"] = x.sira.map(lambda z: tuple(sorted(z)))
    x["ilk"] = x.sira.str[0]
    x = x.reset_index()
    # bölünmüş teslimatta aynı (gün, küme) birden çok seferdir: rota_no sırasıyla numaralanır
    x["n"] = x.groupby(["tarih", "kume"], sort=False).cumcount()
    return x.set_index(["tarih", "kume", "n"])


def _en_sik_saat(cikis: pd.Series) -> tuple[int | None, int]:
    """En sık kalkış saati dilimi (saatin başı: 9 → 09:00–09:59) ve sefer sayısı; sefer yoksa (None, 0)."""
    return _en_sik((cikis % 1440 // 60).astype(int)) if len(cikis) else (None, 0)


def _medyan(x: pd.Series) -> float | None:
    """Medyan; boşsa None (JSON'da null)."""
    return float(x.median()) if len(x) else None


def pencere(kosu, gunler, ayarlar) -> dict:
    """Yazı 3'ün olguları (modül belgesi): manşet kolu K2'nin `gunler`'deki önbellekteki planı Lumoda'nınkiyle."""
    v = kosu.veri
    t = v.tablolar
    a2 = ayarlar["K2"]
    p0 = kollar.k0_lumoda(girdi.kol_girdisi(v, gunler))
    p2 = kosu.plan(kollar.KOLLAR["K2"], a2, gunler, kur=False)
    s0, s2 = _seferler(p0), _seferler(p2)
    ortak = s2.index.intersection(s0.index)
    x0, x2 = s0.loc[ortak], s2.loc[ortak]
    fark = x2.cikis - x0.cikis
    l0 = kosu.lumoda_olcumu(gunler, 0)
    o2 = olcu.olc_gec(p2, v, 0, l0)

    paylar = sorted((g for g in s.IZGARA_GUVENLIK_DK if g <= a2.guvenlik_dk), reverse=True)
    kalan = _planlanan(p2, t).groupby(["tarih", "rota_no"]).kalan_dk.min()
    kova = kalan.map(lambda k: next((str(g) for g in paylar if k >= g - s.EPS), "yok"))
    mt = t["magaza_teslim"]

    sehir_of = t["dugum"].set_index("dugum_id").sehir
    hedef = t["teslimat"].set_index("teslimat_id").hedef
    sehirler = sinirdaki_sehirler(v)
    yakin = list(sehirler[sehirler.yakin].index)
    gec = {"lumoda": {}, "k2": {}}
    for y in s.YOLLAR:
        ly = kosu.lumoda_olcumu(gunler, y)
        for ad, o in (("lumoda", ly), ("k2", olcu.olc_gec(p2, v, y, ly))):
            g, itilen = olcu.gec_kumeleri(o, ly)
            gec[ad][str(y)] = pd.Series(sorted(g | itilen), dtype=object).map(hedef).map(sehir_of).value_counts()
    ilk_sehir = {ad: x.ilk.map(hedef).map(sehir_of) for ad, x in (("lumoda", s0), ("k2", s2))}
    # planlanan çizelgede her teslimatın pencere kapanışına kalan payı, teslimatın şehrine göre
    plan_durak = {ad: _planlanan(p, t).assign(sehir=lambda z: z.hedef.map(sehir_of))
                  for ad, p in (("lumoda", p0), ("k2", p2))}
    sehir = {}
    for c in yakin:
        d = {f"{ad}_gec": {y: int(gec[ad][y].get(c, 0)) for y in gec[ad]} for ad in gec}
        for ad, x in (("lumoda", s0), ("k2", s2)):
            cikis = x.cikis[ilk_sehir[ad] == c]
            saat, n = _en_sik_saat(cikis)
            d[f"{ad}_kalkis_saat"], d[f"{ad}_kalkis_saat_sefer"] = saat, n
            d[f"{ad}_kalkis_medyan_dk"] = _medyan(cikis)  # pazartesinin 00.00'ından dakika
            durak = plan_durak[ad][plan_durak[ad].sehir == c]
            d[f"{ad}_plan_pay_medyan_dk"] = _medyan(durak.kalan_dk)
            d[f"{ad}_plan_gec"] = int((durak.pencere_ihlali | durak.gun_kaymasi).sum())
        d["kalkis_kayma_medyan_dk"] = _medyan(fark[x0.ilk.map(hedef).map(sehir_of) == c])  # eşleşik seferler
        sehir[str(c)] = d
    return {
        "sefer": int(len(s2)),
        "lumoda_sefer": int(len(s0)),
        "ayni_kume": int(len(ortak)),
        "ayni_tip": int((x0.tip == x2.tip).sum()),
        "ayni_kiralik": int((_kiralik(l0.sefer, x0) == _kiralik(o2.sefer, x2)).sum()),
        "cok_durakli": int((x0.sira.map(len) >= 2).sum()),
        "sira_degisen": int((x0.sira != x2.sira).sum()),
        "kalkis_gec": int((fark > s.EPS).sum()),
        "kalkis_erken": int((fark < -s.EPS).sum()),
        "kalkis_ayni": int((fark.abs() <= s.EPS).sum()),
        "kalkis_fark_medyan_dk": float(fark.median()) if len(fark) else math.nan,
        "sure_saat": {"lumoda": _sure_saat(l0.sefer), "k2": _sure_saat(o2.sefer)},
        "guvenlik_dk": int(a2.guvenlik_dk),
        "pay_kovasi": {k: int(n) for k, n in kova.value_counts().items()},
        "pencere_paydan_kisa": int(((mt.pencere_bit_dk - mt.pencere_bas_dk) < a2.guvenlik_dk).sum()),
        "magaza": int(len(mt)),
        "sehirler": sehir,
    }


def _kiralik(sefer: pd.DataFrame, x: pd.DataFrame) -> pd.Series:
    """`x`'in (`_seferler` satırları) seferlerinin ölçülen kiralık bayrağı (filo sırası ölçümdendir)."""
    k = sefer.set_index(["tarih", "rota_no"]).kiralik
    return pd.Series(k.reindex(pd.MultiIndex.from_arrays([x.index.get_level_values("tarih"), x.rota_no])).to_numpy(),
                     index=x.index)


# ---------------------------------------------------------------------------
# Yazı 4: şehirleri birleştirmek (K3)
# ---------------------------------------------------------------------------


def _rotali(plan: pd.DataFrame, tablolar) -> pd.DataFrame:
    """Planın rotalı satırları, ziyaret sırasıyla, teslimatın şehriyle."""
    sehir_of = tablolar["dugum"].set_index("dugum_id").sehir
    hedef = tablolar["teslimat"].set_index("teslimat_id").hedef
    r = plan[plan.arac_tipi != s.PARSIYEL].sort_values(["tarih", "rota_no", "sira"], kind="stable")
    return r.assign(sehir=r.teslimat_id.map(hedef).map(sehir_of))


def _gec_kimlikleri(kosu, gunler, plan: pd.DataFrame | None, yol: int) -> set:
    """Planın `yol`'daki geç teslimatları (geç ∪ itilen, `olcu.gec_kumeleri`); `plan` None ise Lumoda'nınkiler."""
    ly = kosu.lumoda_olcumu(gunler, yol)
    o = ly if plan is None else olcu.olc_gec(plan, kosu.veri, yol, ly)
    g, itilen = olcu.gec_kumeleri(o, ly)
    return g | itilen


def _sehre_gore(ids, tablolar) -> pd.Series:
    sehir_of = tablolar["dugum"].set_index("dugum_id").sehir
    hedef = tablolar["teslimat"].set_index("teslimat_id").hedef
    return pd.Series(sorted(ids), dtype=object).map(hedef).map(sehir_of).value_counts()


def _simetrik(m: pd.DataFrame) -> bool:
    """Mesafe tablosunda her (a, b) km'si (b, a)'nınkine eşit mi (karşılığı olmayan çift simetrik sayılmaz)."""
    x = m.merge(m, left_on=["kaynak", "hedef"], right_on=["hedef", "kaynak"], how="left")
    return bool(((x.km_x - x.km_y).abs() <= s.EPS).all())


def _cift(t, gunler, sehirler: dict, lumoda_rotali: set, k3_sefer: pd.Series, r: pd.DataFrame) -> dict | None:
    """Şehir çifti: Lumoda'nın yol 0'da en çok geç kaldığı (eşitlikte ad sırası) rotalı sınır şehri ve ona
    mağazaları arasındaki km medyanıyla en yakın öbür rotalı sınır şehri (komşu)."""
    aday = sorted((c for c in sehirler if c in lumoda_rotali), key=lambda c: (-sehirler[c]["lumoda_gec"]["0"], c))
    if len(aday) < 2:
        return None
    d = t["dugum"]
    mag = {c: set(d[(d.tip == "magaza") & (d.sehir == c)].dugum_id) for c in aday}
    m = t["mesafe"]

    def km(a, b) -> pd.Series:
        return m[m.kaynak.isin(a) & m.hedef.isin(b)].km

    sehir = aday[0]
    yakinlik = {c: float(km(mag[sehir], mag[c]).median()) for c in aday[1:]}
    komsu = min(yakinlik, key=lambda c: (yakinlik[c], c))
    a, b = mag[sehir], mag[komsu]
    depo_a, b_depo = float(km({s.DEPO}, a).median()), float(km(b, {s.DEPO}).median())
    tes = t["teslimat"][pd.to_datetime(t["teslimat"].tarih).dt.normalize().isin(gunler)]
    sehir_of = d.set_index("dugum_id").sehir
    pal = tes.assign(sehir=tes.hedef.map(sehir_of)).groupby(["tarih", "sehir"]).palet.sum().unstack(fill_value=0)
    mt = t["magaza_teslim"].set_index("magaza_id")
    kap = t["arac_tipi"].set_index("arac_tipi").palet
    kapasite = float(min(kap[mt.max_arac_tipi[x]] for x in a | b))
    ikisi = pal[(pal[sehir] > 0) & (pal[komsu] > 0)]
    ortak = k3_sefer[k3_sefer.map(lambda sl: sehir in sl and komsu in sl)]
    ortak_gun = pal.loc[sorted(set(ortak.index.get_level_values("tarih")))]
    sehir_sefer = r[(r.sehir == sehir) & r.tarih.isin(ortak_gun.index)]
    return {
        "sehir": sehir, "komsu": komsu,
        "km_depo_sehir": depo_a, "km_komsu_depo": b_depo, "km_arasi": yakinlik[komsu],
        "mesafe_simetrik": bool(_simetrik(m)),
        "palet_sehir_medyan": float(pal[sehir][pal[sehir] > 0].median()),
        "palet_komsu_medyan": float(pal[komsu][pal[komsu] > 0].median()),
        "kapasite_palet": kapasite,
        "ikisi_pazartesi": int(len(ikisi)),
        "sigan_pazartesi": int(((ikisi[sehir] + ikisi[komsu]) <= kapasite).sum()),
        "ortak_sefer": int(len(ortak)),
        "ortak_pazartesi": int(len(ortak_gun)),
        "ortak_sigan_pazartesi": int(((ortak_gun[sehir] + ortak_gun[komsu]) <= kapasite).sum()),
        "ortak_sehir_asan_pazartesi": int((ortak_gun[sehir] > kapasite).sum()),
        "ortak_sehir_bolunen": int((sehir_sefer.pay < 1 - s.EPS).sum()),
        "ortak_sehir_sefer": sorted(sehir_sefer.groupby("tarih").rota_no.nunique().astype(int).tolist()),
    }


def birlestirme(kosu, gunler, ayarlar) -> dict:
    """Yazı 4'ün olguları (R42): K3'ün `gunler`'deki önbellekteki planı. Seferler ve çok şehirli seferler (bir
    seferin uğradığı şehirler, ziyaret sırasıyla); çok şehirli seferde payı olan teslimat ve yol başına geç
    (`olcu.gec_kumeleri`: geç ∪ itilen); sınırdaki şehirlerin (SAHNE (a)) Lumoda ve K3 geçi, çok şehirli
    seferdeki teslimatı ve ortak şehirleri (aynı çok şehirli seferde; `once`: şehir ortağından önce); şehir
    çifti (`_cift`: aynı seferde buluştukları pazartesilerde yüklerinin bir araca sığıp sığmadığı ve şehrin
    kendi yükünün aracı aşıp aşmadığı dahil; o pazartesilerde şehrin bölünen teslimatı ve şehrin mallarını
    taşıyan sefer sayısı); haftalık sürüş sınırı. Ayrıca: K3'ün planında planda geç teslimat (ölçüm çekirdeği,
    çarpanlar 1); kiralık tutulan pazartesi (planlanan ölçüm), Lumoda ve K3; teslimatın şehrinin seferdeki
    sırası (çok şehirli seferde 1, 2, 3+; tek şehirli seferler `tek`) ve şehir başına turlar (seferin şehirleri
    sırasıyla): teslimat ve yol başına geç. Kol koşmaz, plan kurulmaz."""
    v = kosu.veri
    t = v.tablolar
    a3 = ayarlar["K3"]
    p3 = kosu.plan(kollar.KOLLAR["K3"], a3, gunler, kur=False)
    r = _rotali(p3, t)
    sefer = r.groupby(["tarih", "rota_no"], sort=True)
    sehirleri = sefer.sehir.agg(lambda x: list(dict.fromkeys(x)))
    cok = sehirleri[sehirleri.map(len) > 1]
    cok_tes = set(r.merge(cok.index.to_frame(index=False), on=["tarih", "rota_no"]).teslimat_id)
    tur = sehirleri.map(lambda sl: "→".join(map(str, sl))).rename("tur")
    r = r.join(tur, on=["tarih", "rota_no"])
    ilk = r.drop_duplicates("teslimat_id")  # teslimatın ilk parçasının seferi
    sira_no = ilk.apply(lambda q: q.tur.split("→").index(str(q.sehir)) + 1, axis=1)
    konum_of = pd.Series(["tek" if "→" not in tr else ("3+" if n >= 3 else str(n)) for tr, n in zip(ilk.tur, sira_no)],
                         index=ilk.teslimat_id.to_numpy())
    konum = {k_: {"teslimat": int((konum_of == k_).sum()), "gec": {}} for k_ in ("1", "2", "3+", "tek")}
    sehir_tur = r.drop_duplicates(["teslimat_id", "tur"])[["teslimat_id", "sehir", "tur"]]
    turlar: dict[str, dict] = {}
    for (c, tr), x in sehir_tur.groupby(["sehir", "tur"], sort=True):
        turlar.setdefault(str(c), {})[str(tr)] = {"teslimat": int(len(x)), "gec": {}, "_ids": set(x.teslimat_id)}

    gec, gec_cok = {}, {}
    sehir_gec = {"lumoda": {}, "k3": {}}
    for y in s.YOLLAR:
        lg, kg = _gec_kimlikleri(kosu, gunler, None, y), _gec_kimlikleri(kosu, gunler, p3, y)
        gec[str(y)], gec_cok[str(y)] = len(kg), len(kg & cok_tes)
        sehir_gec["lumoda"][str(y)], sehir_gec["k3"][str(y)] = _sehre_gore(lg, t), _sehre_gore(kg, t)
        kk = konum_of.reindex(sorted(kg)).dropna()
        for k_ in konum:
            konum[k_]["gec"][str(y)] = int((kk == k_).sum())
        for c_tur in turlar.values():
            for z in c_tur.values():
                z["gec"][str(y)] = int(len(z["_ids"] & kg))

    sehirler = {}
    for c in sinirdaki_sehirler(v).query("yakin").index:
        ids = set(r.teslimat_id[r.sehir == c])
        ortak: dict[str, dict] = {}
        for sl in cok:
            if c in sl:
                for z in sl:
                    if z != c:
                        x = ortak.setdefault(str(z), {"sefer": 0, "once": 0})
                        x["sefer"] += 1
                        x["once"] += int(sl.index(c) < sl.index(z))
        sehirler[str(c)] = {
            **{f"{ad}_gec": {y: int(n.get(c, 0)) for y, n in sehir_gec[ad].items()} for ad in sehir_gec},
            "teslimat": int(len(ids)), "cok_sehirli_teslimat": int(len(ids & cok_tes)), "ortak": ortak,
            "turlar": {tr: {"teslimat": z["teslimat"], "gec": z["gec"]} for tr, z in turlar.get(str(c), {}).items()}}

    p0 = kollar.k0_lumoda(girdi.kol_girdisi(v, gunler))
    lumoda_rotali = set(_rotali(p0, t).sehir)
    o3, o0 = _rota.rota_olc_cekirdek(p3, t, None), _rota.rota_olc_cekirdek(p0, t, None)
    plan_gec = o3.durak[o3.durak.pencere_ihlali | o3.durak.gun_kaymasi]
    return {
        "sefer": int(len(sehirleri)),
        "cok_sehirli_sefer": int(len(cok)),
        "teslimat": int(r.teslimat_id.nunique()),
        "cok_sehirli_teslimat": int(len(cok_tes)),
        "gec": gec,
        "gec_cok_sehirli": gec_cok,
        "guvenlik_dk": int(a3.guvenlik_dk),
        "haftalik_surus_dk": float(t["surucu_kurali"].haftalik_surus_dk.iloc[0]),
        "sehirler": sehirler,
        "plan_gec": int(plan_gec.teslimat_id.nunique()),
        "kiralik_pazartesi": {ad: int(o.sefer.groupby("tarih").kiralik.any().sum()) for ad, o in (("K0", o0), ("K3", o3))},
        "pazartesi": int(len(gunler)),
        "konum": konum,
        "cift": _cift(t, pd.DatetimeIndex(gunler), sehirler, lumoda_rotali, sehirleri, r),
    }


# ---------------------------------------------------------------------------
# Yazı 5: araç ve yükleme (K4)
# ---------------------------------------------------------------------------


def arac(kosu, gunler, ayarlar) -> dict:
    """Yazı 5'in olguları (R42). Lumoda'nın parsiyel teslimatlarının tek başına kendi araç seçeneği, K4'ün
    kendi ayarıyla ve kendi kodundan (`arac.uzak_adaylar`: tek duraklı kendi araç seferi; bir araca sığmayan
    ya da sürüş sınırını aşan aday olmaz): aday, kendi araç TL'si ÷ parsiyel TL'nin medyanı, tek başına
    ucuz olan ve ucuzken planda geç kaldığı için (R18) kendi aracına binmeyen. K4'ün önbellekteki planında
    Lumoda'nın parsiyelinden kendi araca geçen teslimatlar (şehir, taşıyan sefer, yalnız böyle teslimat
    taşıyan sefer, yol başına geç); yükü taşıyan en küçük uygun tipten (`zaman.uygun_tipler`) büyük tiple
    giden sefer; K3 ve K4'ün planlanan TL'si (ölçüm çekirdeği, çarpanlar 1). Plan kurulmaz."""
    from . import arac as _arac
    from . import birlestirme as _bir
    from . import sira, zaman

    v = kosu.veri
    t = v.tablolar
    g = girdi.kol_girdisi(v, gunler)
    a4 = ayarlar["K4"]
    _, par = sira.lumoda(g)
    par0 = set(par.teslimat_id)
    oran, ucuz, ucuz_gec = [], 0, 0
    for gun in g.gunler:
        u = _arac.uzak_adaylar(gun, g, a4)
        for r in u.adaylar:
            i = r.duraklar[0]
            oran.append(r.tl / u.parsiyel_tl[i])
            if r.tl < u.parsiyel_tl[i] - s.EPS:
                ucuz += 1
                ucuz_gec += int(i not in u.kendi_araci)

    p4 = kosu.plan(kollar.KOLLAR["K4"], a4, gunler, kur=False)
    r4 = _rotali(p4, t)
    tasinan = set(r4.teslimat_id) & par0
    sefer = r4.groupby(["tarih", "rota_no"], sort=True).teslimat_id.agg(set)
    tasiyan = sefer[sefer.map(lambda x: bool(x & tasinan))]
    b = zaman.baglam(g)
    buyuk = 0
    for _, x in r4.groupby(["tarih", "rota_no"], sort=True):
        yuk = _bir.yuk(list(x.teslimat_id), [float(p) for p in x.pay], b)
        buyuk += int(x.arac_tipi.iloc[0] != zaman.uygun_tipler(yuk, list(x.teslimat_id), g)[0])
    planlanan = {}
    for ad in ("K3", "K4"):
        o = _rota.rota_olc_cekirdek(kosu.plan(kollar.KOLLAR[ad], ayarlar[ad], gunler, kur=False), t, None)
        rotali, parsiyel = float(o.sefer.tl.sum()), float(o.parsiyel.tl.sum())
        planlanan[ad] = {"rotali": rotali, "parsiyel": parsiyel, "toplam": rotali + parsiyel}
    return {
        "lumoda_parsiyel": int(len(par0)),
        "aday": int(len(oran)),
        "oran_medyan": float(pd.Series(oran).median()) if oran else math.nan,
        "tek_ucuz": int(ucuz),
        "tek_ucuz_planda_gec": int(ucuz_gec),
        "kendi_araca": int(len(tasinan)),
        "kendi_araca_sehir": {str(c): int(n) for c, n in _sehre_gore(tasinan, t).items()},
        "kendi_araca_sefer": int(len(tasiyan)),
        "yalniz_uzak_sefer": int(tasiyan.map(lambda x: x <= par0).sum()),
        "kendi_araca_gec": {str(y): int(len(_gec_kimlikleri(kosu, gunler, p4, y) & tasinan)) for y in s.YOLLAR},
        "sefer": int(len(sefer)),
        "tip_buyuk": int(buyuk),
        "planlanan": planlanan,
    }

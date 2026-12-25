"""Taşıma kuralları: bir tesisin o günkü teslimatları kendi kamyonuyla mı gider, parsiyelle mi?

Kural, motorun `rota.lumoda_rota_plani`'sıyla aynı imzada ve aynı çıktıda bir işlevdir; açık her tesis için bir kez çağrılır
(`kaynak`). Hepsi Lumoda'nın seferlerini olduğu gibi kurar (şehir başına, mağaza sırasıyla); yalnız kamyon ile parsiyel
arasındaki sınır değişir. Yalnız o sabah bilinenleri görürler: yük, mesafe, planlanan süre, iki tarife.

Motor kuralı ve sınırı argüman olarak almaz: `uygula` kuralı `ag` modülünde, `_esik` sınırı motorun sabitinde geçici olarak
değiştirir; ikisi de hata olsa bile geri koyar.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager

import numpy as np
import pandas as pd
from perakende_veri.lojistik import ag, rota
from perakende_veri.lojistik import sabitler as ls
from perakende_veri.lojistik.tasima import parsiyel_tl

Kural = Callable[..., pd.DataFrame]
SEFER = ["tarih", "rota_no"]

lumoda: Kural = rota.lumoda_rota_plani


@contextmanager
def uygula(kural: Kural) -> Iterator[None]:
    """Blok boyunca ağ ölçümü planı `kural`'la kurar."""
    onceki = ag.lumoda_rota_plani
    ag.lumoda_rota_plani = kural
    try:
        yield
    finally:
        ag.lumoda_rota_plani = onceki


@contextmanager
def _esik(km: float) -> Iterator[None]:
    onceki = ls.PARSIYEL_ESIK_KM
    ls.PARSIYEL_ESIK_KM = km
    try:
        yield
    finally:
        ls.PARSIYEL_ESIK_KM = onceki


def sinir(km: float) -> Kural:
    """Tesisten yolu `km`'yi aşan mağaza parsiyel, kalanı kamyonla."""
    def kural(teslimat, magaza, mesafe, magaza_teslim, gunler=None, kaynak="DEPO"):
        with _esik(km):
            return lumoda(teslimat, magaza, mesafe, magaza_teslim, gunler, kaynak)
    return kural


_hep_kamyon = sinir(np.inf)


def secilen(parsiyel_id: frozenset) -> Kural:
    """Verilen teslimatlar parsiyel, kalanı uzaklığa bakılmadan kamyonla. Seferler bütün teslimatlarla kurulur, sonra
    seçilenler çıkar; bir seferin yalnız bir kısmı seçilmişse `ValueError`."""
    def kural(teslimat, magaza, mesafe, magaza_teslim, gunler=None, kaynak="DEPO"):
        return _parsiyele(_hep_kamyon(teslimat, magaza, mesafe, magaza_teslim, gunler, kaynak), parsiyel_id)
    return kural


def yuke_gore(tablolar: Mapping[str, pd.DataFrame]) -> Kural:
    """Lumoda'nın uzaklık sınırı olmadan kurduğu her sefer için ucuz olan yol (`pahaliyi_cevir`). Tarifeler `tablolar`'dan."""
    def kural(teslimat, magaza, mesafe, magaza_teslim, gunler=None, kaynak="DEPO"):
        plan = _hep_kamyon(teslimat, magaza, mesafe, magaza_teslim, gunler, kaynak)
        return pahaliyi_cevir(plan, teslimat, {**tablolar, "mesafe": mesafe, "magaza_teslim": magaza_teslim}, kaynak)
    return kural


def pahaliyi_cevir(plan: pd.DataFrame, teslimat: pd.DataFrame, tablolar: Mapping[str, pd.DataFrame], kaynak: str
                   ) -> pd.DataFrame:
    """Planlanan kamyon bedeli parsiyelden pahalı olan seferlerin malı parsiyele geçer, eşitlikte kamyon kalır. Bölünmüş bir
    teslimatla birbirine bağlı seferler (`grup`) birlikte karara girer."""
    return _parsiyele(plan, parsiyeli_ucuz(plan, sefer_bedeli(plan, teslimat, tablolar, kaynak)))


def parsiyeli_ucuz(plan: pd.DataFrame, bedel: pd.DataFrame) -> frozenset:
    """Parsiyeli kamyondan ucuz seferlerin teslimatları; `bedel` `sefer_bedeli`'nin sütunlarıyla, seferler `grup`'ça birlikte."""
    g = bedel.groupby("grup")[["kamyon_tl", "parsiyel_tl"]].transform("sum")
    return frozenset(plan.merge(bedel.loc[g.parsiyel_tl < g.kamyon_tl, SEFER], on=SEFER).teslimat_id)


def _parsiyele(plan: pd.DataFrame, kimlik: frozenset) -> pd.DataFrame:
    """Teslimatların bütün parçaları tek parsiyel satıra iner; öteki seferler olduğu gibi kalır."""
    secili = plan.teslimat_id.isin(kimlik)
    payli = secili.groupby([plan[c] for c in SEFER]).transform("mean")
    if (secili & (payli < 1) & (plan.arac_tipi != rota.PARSIYEL)).any():
        raise ValueError("yarım sefer parsiyele verilemez: seferin bütün teslimatları seçilmeli")
    p = plan[~(secili & plan.duplicated("teslimat_id"))].copy()
    p.loc[secili, ["rota_no", "arac_tipi", "cikis_dk", "sira", "pay"]] = [-1, rota.PARSIYEL, np.nan, 0, 1.0]
    return p.sort_values([*SEFER, "sira"], kind="stable", ignore_index=True)


# ---------------------------------------------------------------------------
# Planlanan bedel
# ---------------------------------------------------------------------------


def _parsiyel_tl(p: pd.DataFrame, tablolar: Mapping[str, pd.DataFrame], kaynak: str) -> np.ndarray:
    km = tablolar["mesafe"].query("kaynak == @kaynak").set_index("hedef").km
    return parsiyel_tl(p.palet.to_numpy(), p.hedef.map(km).to_numpy(), tablolar["parsiyel_tarife"])


def _yukle(plan: pd.DataFrame, teslimat: pd.DataFrame) -> pd.DataFrame:
    """Plan satırları, durak sırasıyla; `hedef` ve satırın payına düşen `palet` ile."""
    t = teslimat.set_index("teslimat_id")
    p = plan.sort_values([*SEFER, "sira"], kind="stable", ignore_index=True)
    return p.assign(hedef=p.teslimat_id.map(t.hedef), palet=p.teslimat_id.map(t.palet) * p.pay)


def sefer_bedeli(plan: pd.DataFrame, teslimat: pd.DataFrame, tablolar: Mapping[str, pd.DataFrame], kaynak: str
                 ) -> pd.DataFrame:
    """Kamyonlu sefer başına `tarih, rota_no, kamyon_tl, parsiyel_tl, grup`; parsiyel satırlar atlanır.

    `kamyon_tl` planlanan bedeldir: sefer + km × (durak sırasıyla tur + son duraktan dönüş) + şoför saati × (gidiş + dönüş,
    zorunlu mola ve dinlenmeyle, + boşaltma). Trafik, mağazanın açılmasını bekleme ve kiralık primi yoktur; son ikisinin
    eksikliği kamyonu olduğundan ucuz gösterir, yani karar kamyondan yana yanılır. `parsiyel_tl` aynı malın, her teslimat
    kendi uzaklığından ödediğindeki bedelidir. `grup`: ortak bölünmüş teslimatla bağlı seferler aynı numarayı taşır."""
    r = _yukle(plan[plan.arac_tipi != rota.PARSIYEL], teslimat)
    yol = tablolar["mesafe"].set_index(["kaynak", "hedef"])[["km", "plan_dk"]]
    mt = tablolar["magaza_teslim"].set_index("magaza_id")
    onceki = r.groupby(SEFER).hedef.shift().fillna(kaynak)
    r[["km", "dk"]] = yol.reindex(pd.MultiIndex.from_arrays([onceki, r.hedef])).to_numpy()
    r["bosaltma"] = r.hedef.map(mt.bosaltma_sabit_dk) + r.palet * r.hedef.map(mt.bosaltma_palet_dk)
    r["parsiyel_tl"] = _parsiyel_tl(r, tablolar, kaynak)
    r["grup"] = _gruplar(r)
    s = r.groupby(SEFER).agg(arac_tipi=("arac_tipi", "first"), son=("hedef", "last"), km=("km", "sum"), dk=("dk", "sum"),
                             bosaltma=("bosaltma", "sum"), parsiyel_tl=("parsiyel_tl", "sum"), grup=("grup", "first")
                             ).reset_index()
    donus = yol.reindex(pd.MultiIndex.from_arrays([s.son, np.full(len(s), kaynak)]))
    a = tablolar["arac_tipi"].set_index("arac_tipi").loc[s.arac_tipi].reset_index()
    gidis_dk, donus_dk = (rota.surus_suresi(dk / a.hiz_carpani.to_numpy(), tablolar["surucu_kurali"])
                          for dk in (s.dk.to_numpy(), donus.plan_dk.to_numpy()))
    s["kamyon_tl"] = (a.sefer_tl + a.km_tl * (s.km + donus.km.to_numpy())
                      + a.surucu_saat_tl * (gidis_dk + donus_dk + s.bosaltma) / 60)
    return s[[*SEFER, "kamyon_tl", "parsiyel_tl", "grup"]]


def _gruplar(r: pd.DataFrame) -> pd.Series:
    """Satır başına grup: seferler ile paylaştıkları teslimatların bağlı bileşeni (en küçük sefer numarası)."""
    grup = r.groupby(SEFER).ngroup()
    while True:
        yeni = grup.groupby(r.teslimat_id).transform("min")
        yeni = yeni.groupby([r[c] for c in SEFER]).transform("min")
        if yeni.equals(grup):
            return grup
        grup = yeni


def teslimat_bedeli(plan: pd.DataFrame, teslimat: pd.DataFrame, tablolar: Mapping[str, pd.DataFrame], kaynak: str) -> pd.Series:
    """`teslimat_id` -> planlanan son ayak TL: kamyon bedeli seferin paletlerine eşit bölünür, parsiyel kendi tarifesini öder."""
    p = _yukle(plan, teslimat)
    par = p.arac_tipi == rota.PARSIYEL
    b = sefer_bedeli(plan, teslimat, tablolar, kaynak).rename(columns={"kamyon_tl": "tl"})
    r = palete_bol(p[~par], b)
    p.loc[par, "tl"] = _parsiyel_tl(p[par], tablolar, kaynak)
    return pd.concat([x[["teslimat_id", "tl"]] for x in (r, p[par])]).groupby("teslimat_id").tl.sum()


def palete_bol(durak: pd.DataFrame, sefer: pd.DataFrame) -> pd.DataFrame:
    """Seferin `tl`'sini duraklarına palet payıyla böler; `durak` + `tl`."""
    d = durak.merge(sefer[[*SEFER, "tl"]], on=SEFER, how="left")
    return d.assign(tl=d.tl * d.palet / d.groupby(SEFER).palet.transform("sum"))

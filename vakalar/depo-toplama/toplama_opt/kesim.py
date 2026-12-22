"""K4 Kesim: K3'ün gruplaması, kargo kesimine göre kurulan dalgalarla ve öncelikli kuyrukla.

Kesim siparişin kendi `etkin_kesim_dk`'sidir, sabit bir saat değildir. İş gününde kesimi olan sipariş o
kesime yetişmelidir; kesimden sonra düşenin kesimi ertesi gündedir.

**Kesimden önce** (`kesim_oncesi`). İlk dalga vardiya başında kapanır (gece birikenler), sonra her
`dalga_dk`'de bir, sonuncusu kesimden `son_dk` önce. Son kapanışın anında ve ondan sonra düşen sipariş
beklemez: düştüğü anda, tek başına serbesttir. Böylece kesimi yaklaşan hiçbir sipariş kesimde ya da
sonra kapanan bir dalgada değildir. `son_dk` 0 iken de öyledir: 0, 1 sayılır; dakikalar tamsayıdır, son
dalga kesimden 1 dk önce kapanır. Vardiya başından önce kapanış olmaz.

**Kesimden sonra** (`kesim_sonrasi`). İlk dalga kesimden `aksam_dalga_dk` sonra kapanır, sonra her
`aksam_dalga_dk`'de bir, sonuncusu son vardiya bitişinden 1 dk önce. `aksam_ertele` ise bu siparişler
akşam toplanmaz: ertesi iş gününün gece siparişleri gibi sayılır, ilk dalgasına girer. Ertesi gün
girdide yoksa (pencerenin son günü) ya da vardiyasızsa ertelenmez.

Arabaya sığmayan sipariş K3'teki gibi dalga beklemez.

**Öncelik** (dk, toplandığı günün 00:00'ına göre; küçük önce) zincirin en geç başlama anıdır: en erken
kesimi − planlanan süresi. Süre bütün turlarının en kısa yürüyüşü / `PLAN_HIZI_M_SN` + satır ×
`PLAN_SATIR_SN` + çok siparişli turda satır × `ayirma_sn`'dir. Mağaza emrinin kesimi saatçe geçtir ama
birçok turu arka arkaya sürer; yalın kesim onu hep sona atardı.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .ayar import Ayar
from .girdi import GUN, KolGirdisi
from .gruplama import emir_hacmi, planla_gruplar
from .plan import ARABA_UST, lumoda_turlari
from .sabitler import PLAN_HIZI_M_SN, PLAN_SATIR_SN
from .yakinlik import Gruplayan, dalga_gruplari, dalga_kapanislari, gun_uclari
from .yurume import en_kisa_m

GUN_DK = 1440


def kesim_oncesi(vardiya_bas: int, vardiya_bit: int, kesim_dk: int, dalga_dk: int, son_dk: int) -> np.ndarray:
    """Kesimden önceki kapanışlar. Sonuncusundan önce düşen bekler, onun anında ya da sonra düşen beklemez."""
    son = max(vardiya_bas, min(kesim_dk - max(son_dk, 1), vardiya_bit - 1))
    return dalga_kapanislari(vardiya_bas, son + 1, dalga_dk)


def kesim_sonrasi(vardiya_bit: int, kesim_dk: int, aksam_dalga_dk: int) -> np.ndarray:
    """Kesimden sonraki kapanışlar. Kesim anında kapanış yoktur: o anda bekleyen yalnız o dakika düşendir."""
    return dalga_kapanislari(min(kesim_dk + aksam_dalga_dk, vardiya_bit - 1), vardiya_bit, aksam_dalga_dk)


@dataclass(frozen=True, eq=False)
class Dalgalar:
    """Emir başına (`emir_no` sırasında) takvim kararı; dakikalar `gun`'ün 00:00'ına göredir."""
    gun: np.ndarray      # planlanan iş günü
    serbest: np.ndarray  # dalganın kapanışı ya da düşme anı
    tek: np.ndarray      # dalgaya girmeyen online sipariş
    kesim: np.ndarray


def kesim_dalgalari(g: KolGirdisi, ayar: Ayar) -> Dalgalar:
    """Modül belgesindeki takvim. Mağaza emri kendi gününde, düştüğü anda serbesttir."""
    e = g.emir
    online, uclar = e.online.to_numpy(), gun_uclari(g.vardiya)
    gun = e.is_gunu.to_numpy(copy=True)
    etkin, kesim = (e[c].to_numpy(np.int64, copy=True) for c in ("etkin_dk", "etkin_kesim_dk"))
    if ayar.aksam_ertele:
        ertesi = pd.DatetimeIndex(gun + GUN)
        i = online & (kesim >= GUN_DK) & ertesi.isin(g.gunler) & ertesi.dayofweek.isin(list(uclar))
        gun[i] += GUN
        etkin[i] -= GUN_DK
        kesim[i] -= GUN_DK

    serbest, bekler = etkin.copy(), np.zeros(len(e), bool)
    anahtar = pd.DataFrame({"hafta_gunu": pd.DatetimeIndex(gun).dayofweek, "kesim": kesim})
    anahtar = anahtar[online & (emir_hacmi(g) <= ARABA_UST)]
    for (hafta_gunu, k), i in anahtar.groupby(["hafta_gunu", "kesim"]).groups.items():
        if hafta_gunu not in uclar:
            continue  # vardiyasız gün: beklenecek kapanış yok
        bas, bit = uclar[hafta_gunu]
        if k < GUN_DK:
            kapanis = kesim_oncesi(bas, bit, k, ayar.dalga_dk, ayar.son_dk)
            i = i[etkin[i] < kapanis[-1]]
        else:
            kapanis = kesim_sonrasi(bit, k - GUN_DK, ayar.aksam_dalga_dk)
            i = i[etkin[i] <= kapanis[-1]]
        serbest[i], bekler[i] = kapanis[np.searchsorted(kapanis, etkin[i])], True
    return Dalgalar(gun, serbest, online & ~bekler, kesim)


def zincir_sn(g: KolGirdisi, grup: np.ndarray, ayar: Ayar) -> np.ndarray:
    """Grup başına planlanan süre (sn), bütün turlarıyla. `grup` emir başına grup numarasıdır (boş
    numaranın süresi 0'dır); turlar `planla_gruplar`'ın kurduklarıdır."""
    st = g.satir
    satir_grup = grup[st.emir_no.to_numpy()]
    dizilis, yeni_tur = lumoda_turlari(g, satir_grup)
    metre = en_kisa_m(np.cumsum(yeni_tur) - 1, st.x.to_numpy()[dizilis], st.y.to_numpy()[dizilis], int(yeni_tur.sum()))
    yurume = np.bincount(satir_grup[dizilis][yeni_tur], weights=metre) / PLAN_HIZI_M_SN
    return yurume + np.bincount(satir_grup) * (PLAN_SATIR_SN + ayar.ayirma_sn * (np.bincount(grup) > 1))


def oncelikli(g: KolGirdisi, gruplar: pd.DataFrame, d: Dalgalar, ayar: Ayar) -> pd.DataFrame:
    """Online grupların listesine mağaza emirlerini (tek emirli grup, düştüğü anda serbest) ve her
    grubun önceliğini ekler."""
    m = np.flatnonzero(~g.emir.online.to_numpy())
    magaza = pd.DataFrame({"emir_id": g.emir.emir_id.to_numpy()[m],
                           "grup": len(gruplar) + np.arange(len(m)),  # online grup sayısı ≤ len(gruplar)
                           "is_gunu": d.gun[m], "serbest_dk": d.serbest[m].astype(np.int32)})
    liste = pd.concat([gruplar, magaza], ignore_index=True)
    no = pd.Index(g.emir.emir_id).get_indexer(liste.emir_id)
    grup = np.empty(len(g.emir), np.int64)
    grup[no] = liste.grup
    kesim = np.full(grup.max() + 1, np.inf)
    np.minimum.at(kesim, grup, d.kesim)
    return liste.assign(oncelik=(kesim - zincir_sn(g, grup, ayar) / 60)[liste.grup])


def k4_kesim(g: KolGirdisi, ayar: Ayar, gruplayan: Gruplayan | None = None) -> pd.DataFrame:
    """K4: `ayar`'ın `dalga_dk`, `son_dk`, `aksam_dalga_dk`, `aksam_ertele` ve `ayirma_sn`'siyle. Dalgaları
    `gruplayan` böler; verilmezse K3'ün `grupla_hepsi`'si."""
    d = kesim_dalgalari(g, ayar)
    return planla_gruplar(g, oncelikli(g, dalga_gruplari(g, d.serbest, d.tek, ayar, d.gun, gruplayan), d, ayar))

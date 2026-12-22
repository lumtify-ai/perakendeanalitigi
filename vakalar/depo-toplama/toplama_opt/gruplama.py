"""Online siparişleri gruplayan planlar: grupları plana çeviren ortak adım ve K2.

`planla_gruplar` K2–K5'in ortak son adımıdır: kol yalnız hangi siparişlerin birlikte toplanacağına ve
grubun ne zaman serbest kalacağına karar verir ve her online siparişi listeler; mağaza emirleri
Lumoda'nın turlarıyla eklenir, bütün turların içi en kısa yürüyüşle dizilir (K1).

K2 geliş sırasıyla gruplar. Online siparişler gerçek düşme anlarıyla (eşitlikte `emir_id`) açık gruba
girer. Grup `n`'inci siparişi düşünce, o anda kapanır. Arabada yer kalmadıysa sıradaki siparişin
düşme anında kapanır; o sipariş yeni grubu açar. Tek başına arabaya sığmayan sipariş, düştüğü anda
serbest tek siparişli gruptur ve açık grubu kapatmaz. Açık grup gece kapanmaz, ertesi günün siparişleriyle dolmaya devam eder; bu
yüzden K2 pencereyi tek seferde planlar. Pencerenin sonunda açık kalan grup, son günün son vardiya
bitişinden 1 dk önce kapanır. K2 ayırma süresini ve kargo kesimini bilmez.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .ayar import Ayar
from .girdi import GUN, KolGirdisi, son_vardiya_bitisi
from .plan import ARABA_UST, lumoda_turlari, plan_kur
from .sabitler import EN_COK_SIPARIS
from .sira import en_kisa_dizilis


def emir_hacmi(g: KolGirdisi) -> np.ndarray:
    """Emir başına toplam hacim (dm³), `emir_no` sırasında."""
    return np.bincount(g.satir.emir_no, weights=g.satir.hacim_dm3, minlength=len(g.emir))


def _dogrula(g: KolGirdisi, no: np.ndarray, grup: np.ndarray, ilk: np.ndarray, gruplar: pd.DataFrame) -> None:
    """`planla_gruplar` sözleşmesi. `no` satırın emri, `grup` grup kodu, `ilk` grubun ilk satırı."""
    if (no < 0).any():
        raise ValueError(f"bilinmeyen emir_id: {gruplar.emir_id[no < 0].astype(str).tolist()[:5]}")
    if len(np.unique(no)) != len(no):
        raise ValueError("bir emir iki kez gruplanmış")
    for c in ("is_gunu", "serbest_dk", "oncelik"):
        if c in gruplar and (gruplar[c].to_numpy() != gruplar[c].to_numpy()[ilk[grup]]).any():
            raise ValueError(f"grupta tek {c} olmalı")
    boy = np.bincount(grup)
    if (boy > EN_COK_SIPARIS).any():
        raise ValueError(f"bir grupta en çok {EN_COK_SIPARIS} sipariş olur: {boy.max()}")
    if (~g.emir.online.to_numpy()[no] & (boy[grup] > 1)).any():
        raise ValueError("mağaza emri gruplanmaz")
    hacim = np.bincount(grup, weights=emir_hacmi(g)[no])
    if ((boy > 1) & (hacim > ARABA_UST)).any():
        raise ValueError(f"grup arabaya sığmıyor: {hacim[boy > 1].max():.1f} dm³")
    if not gruplar.is_gunu.isin(g.gunler).all():
        raise ValueError("grubun iş günü pencerede değil")
    e = g.emir.iloc[no]
    gun_farki = (gruplar.is_gunu.to_numpy() - e.is_gunu.to_numpy()) // GUN
    if ((gun_farki < 0) | (1440 * gun_farki + gruplar.serbest_dk.to_numpy() < e.etkin_dk.to_numpy())).any():
        raise ValueError("grup, siparişlerinden biri düşmeden serbest kalıyor")


def planla_gruplar(g: KolGirdisi, gruplar: pd.DataFrame) -> pd.DataFrame:
    """Gruplardan bütün pencerenin planı (`serbest_dk` sütunuyla).

    `gruplar`: `emir_id, grup, is_gunu, serbest_dk` ve isteğe bağlı `oncelik`; bir satır bir emirdir,
    `grup` dışındakiler grup içinde tektir, `serbest_dk` `is_gunu`'nün 00:00'ına göredir. Her online
    sipariş listede olmalıdır, gruplanmayan tek emirli grup olarak; kolun unuttuğu sipariş sessizce tek
    başına toplanmaz, hata verir. Çok emirli grup yalnız online siparişlerden kurulur, arabaya sığar ve
    tek turdur; zincirinin adı ilk düşen siparişidir. Tek emirli grup Lumoda'nın kuralıyla kendi
    turlarındadır (arabaya sığmayan emir araba araba bölünür, zinciri tektir). Listede olmayan mağaza
    emri de öyledir ve düştüğü anda serbesttir. Kuyruk gün içinde (serbest an, mağaza önce, ilk emir)
    sırasındadır.

    `oncelik` varsa mağaza emirleri de tek emirli grup olarak listelenir (motor boş öncelik kabul
    etmez). Sözleşmeye uymayan liste `ValueError` verir."""
    e = g.emir
    no = pd.Index(e.emir_id).get_indexer(gruplar.emir_id)
    kod, _ = pd.factorize(gruplar.grup)
    _, ilk = np.unique(kod, return_index=True)
    if len(no):
        _dogrula(g, no, kod, ilk, gruplar)
    listede = np.zeros(len(e), bool)
    listede[no] = True
    unutulan = e.emir_id[e.online.to_numpy() & ~listede]
    if len(unutulan):
        raise ValueError(f"gruplarda olmayan online sipariş ({len(unutulan)}): {unutulan.tolist()[:5]}")
    # emir başına: birimi (grubunun en küçük emir numarası), iş günü, serbest anı
    birim, gun = np.arange(len(e), dtype=np.int32), e.is_gunu.to_numpy(copy=True)
    serbest = e.etkin_dk.to_numpy(copy=True)
    grup_ilk = np.full(len(ilk), len(e))
    np.minimum.at(grup_ilk, kod, no)
    birim[no], gun[no] = grup_ilk[kod], gruplar.is_gunu.to_numpy()
    serbest = serbest.astype(np.result_type(serbest, gruplar.serbest_dk.to_numpy())) if len(no) else serbest
    serbest[no] = gruplar.serbest_dk.to_numpy()
    ekler = {"serbest_dk": serbest}
    if "oncelik" in gruplar:
        if not listede.all():
            raise ValueError(f"oncelik her emir için gerekir: {(~listede).sum()} mağaza emri listede yok")
        oncelik = np.empty(len(e))
        oncelik[no] = gruplar.oncelik.to_numpy()
        ekler["oncelik"] = oncelik

    dizilis, yeni_tur = lumoda_turlari(g, birim[g.satir.emir_no.to_numpy()])
    # turlar kuyruk sırasına: anahtarlar tur içinde tektir, kararlı sıralama turları bölmez
    s = g.satir.emir_no.to_numpy()[dizilis]
    k = np.lexsort((e.online.to_numpy()[s], serbest[s], gun[s].view(np.int64)))
    dizilis, yeni_tur = dizilis[k], yeni_tur[k]
    return plan_kur(g, en_kisa_dizilis(g, dizilis, yeni_tur), yeni_tur, gun, birim, **ekler)


def _gelis_gruplari(g: KolGirdisi, ayar: Ayar) -> tuple[np.ndarray, np.ndarray, list[int], np.ndarray]:
    """Arabaya sığan online siparişler (`emir_no`), grupları, grup başına kapanışını getiren emir ve
    sığmayan siparişler. Son grup açık kaldıysa numarası kapatan listesinin uzunluğudur."""
    if not 1 <= ayar.n <= EN_COK_SIPARIS:
        raise ValueError(f"n 1..{EN_COK_SIPARIS} olmalı: {ayar.n}")
    n, hacim = min(ayar.n, ayar.en_cok), emir_hacmi(g)
    # emir_no geliş sırasıdır: iş günü ve o güne göre dakika, düşme anıyla birlikte artar
    online, sigar = g.emir.online.to_numpy(), hacim <= ARABA_UST
    no, buyuk = np.flatnonzero(online & sigar), np.flatnonzero(online & ~sigar)
    grup = np.empty(len(no), np.int64)
    kapatan = []  # grup -> kapanışını getiren emir
    sayi, dolu = 0, 0.0
    for i, (emir, v) in enumerate(zip(no.tolist(), hacim[no].tolist())):
        if sayi and dolu + v > ARABA_UST:
            kapatan.append(emir)
            sayi, dolu = 0, 0.0
        grup[i] = len(kapatan)
        sayi, dolu = sayi + 1, dolu + v
        if sayi == n:
            kapatan.append(emir)
            sayi, dolu = 0, 0.0
    return no, grup, kapatan, buyuk


def k2_acik(g: KolGirdisi, ayar: Ayar) -> np.ndarray:
    """Girdinin sonunda açık kalan grubun siparişleri (`emir_no`, geliş sırasında). Sonraki günlerin
    girdisine bu siparişler eklenirse K2 kaldığı yerden sürer."""
    no, grup, kapatan, _ = _gelis_gruplari(g, ayar)
    return no[grup == len(kapatan)]


def k2_gruplama(g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
    """K2: online siparişler geliş sırasıyla `ayar.n`'li gruplar (modül belgesi)."""
    no, grup, kapatan, buyuk = _gelis_gruplari(g, ayar)
    is_gunu, etkin = g.emir.is_gunu.to_numpy(), g.emir.etkin_dk.to_numpy()
    gun, dk = is_gunu[kapatan], etkin[kapatan]
    if len(grup) and grup[-1] == len(kapatan):  # açık grup
        son = g.gunler[-1]
        gun = np.append(gun, son.to_datetime64())
        dk = np.append(dk, np.int32(son_vardiya_bitisi(g.vardiya)[son.dayofweek] - 1))
    # sığmayanlar tek emirli gruplar olarak, düştükleri anda
    return planla_gruplar(g, pd.DataFrame({
        "emir_id": g.emir.emir_id.to_numpy()[np.append(no, buyuk)],
        "grup": np.append(grup, len(gun) + np.arange(len(buyuk))),
        "is_gunu": np.append(gun[grup], is_gunu[buyuk]),
        "serbest_dk": np.append(dk[grup], etkin[buyuk])}))

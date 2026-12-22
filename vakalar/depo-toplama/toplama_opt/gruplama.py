"""Online siparişleri gruplayan planlar: grupları plana çeviren ortak adım ve K2.

`planla_gruplar` K2–K5'in ortak son adımıdır: kol yalnız hangi siparişlerin birlikte toplanacağına ve
grubun ne zaman serbest kalacağına karar verir; mağaza emirleri ve gruplanmayan siparişler Lumoda'nın
turlarıyla eklenir, bütün turların içi en kısa yürüyüşle dizilir (K1).

K2 geliş sırasıyla gruplar. Online siparişler gerçek düşme anlarıyla (eşitlikte `emir_id`) açık gruba
girer. Grup `n`'inci siparişi düşünce, o anda kapanır. Arabada yer kalmadıysa sıradaki siparişin
düşme anında kapanır; o sipariş yeni grubu açar. Tek başına arabaya sığmayan sipariş gruplanmaz ve
açık grubu kapatmaz. Açık grup gece kapanmaz, ertesi günün siparişleriyle dolmaya devam eder; bu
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

N_IZGARA = (2, 3, 5, 8, 10, 15, 20)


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
    `grup` dışındakiler grup içinde tektir, `serbest_dk` `is_gunu`'nün 00:00'ına göredir. Emirlerin
    herhangi bir alt kümesi verilebilir. Çok emirli grup yalnız online siparişlerden kurulur, arabaya
    sığar ve tek turdur; zincirinin adı ilk düşen siparişidir. Verilmeyen her emir (mağaza emirleri
    dahil) ve tek emirli grup Lumoda'nın kuralıyla kendi turlarındadır; verilmeyen emir düştüğü anda
    serbesttir. Kuyruk gün içinde (serbest an, mağaza önce, ilk emir) sırasındadır.

    `oncelik` varsa her emir için gerekir (motor boş öncelik kabul etmez): gruplanmayan emirler ve
    mağaza emirleri tek emirli grup olarak listelenir. Sözleşmeye uymayan grup `ValueError` verir."""
    e = g.emir
    no = pd.Index(e.emir_id).get_indexer(gruplar.emir_id)
    kod, _ = pd.factorize(gruplar.grup)
    _, ilk = np.unique(kod, return_index=True)
    if len(no):
        _dogrula(g, no, kod, ilk, gruplar)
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
        if len(no) < len(e):
            raise ValueError(f"oncelik her emir için gerekir: {len(e) - len(no)} emir listede yok")
        oncelik = np.empty(len(e))
        oncelik[no] = gruplar.oncelik.to_numpy()
        ekler["oncelik"] = oncelik

    dizilis, yeni_tur = lumoda_turlari(g, birim[g.satir.emir_no.to_numpy()])
    # turlar kuyruk sırasına: anahtarlar tur içinde tektir, kararlı sıralama turları bölmez
    s = g.satir.emir_no.to_numpy()[dizilis]
    k = np.lexsort((e.online.to_numpy()[s], serbest[s], gun[s].view(np.int64)))
    dizilis, yeni_tur = dizilis[k], yeni_tur[k]
    return plan_kur(g, en_kisa_dizilis(g, dizilis, yeni_tur), yeni_tur, gun, birim, **ekler)


def k2_gruplama(g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
    """K2: online siparişler geliş sırasıyla `ayar.n`'li gruplar (modül belgesi)."""
    if not 1 <= ayar.n <= EN_COK_SIPARIS:
        raise ValueError(f"n 1..{EN_COK_SIPARIS} olmalı: {ayar.n}")
    hacim = emir_hacmi(g)
    # emir_no geliş sırasıdır: iş günü ve o güne göre dakika, düşme anıyla birlikte artar
    no = np.flatnonzero(g.emir.online.to_numpy() & (hacim <= ARABA_UST))
    grup = np.empty(len(no), np.int64)
    kapatan = []  # grup -> kapanışını getiren emir
    sayi, dolu = 0, 0.0
    for i, (emir, v) in enumerate(zip(no.tolist(), hacim[no].tolist())):
        if sayi and dolu + v > ARABA_UST:
            kapatan.append(emir)
            sayi, dolu = 0, 0.0
        grup[i] = len(kapatan)
        sayi, dolu = sayi + 1, dolu + v
        if sayi == ayar.n:
            kapatan.append(emir)
            sayi, dolu = 0, 0.0
    gun = g.emir.is_gunu.to_numpy()[kapatan]
    dk = g.emir.etkin_dk.to_numpy()[kapatan]
    if sayi:
        son = g.gunler[-1]
        gun = np.append(gun, son.to_datetime64())
        dk = np.append(dk, np.int32(son_vardiya_bitisi(g.vardiya)[son.dayofweek] - 1))
    return planla_gruplar(g, pd.DataFrame({"emir_id": g.emir.emir_id.to_numpy()[no], "grup": grup,
                                           "is_gunu": gun[grup], "serbest_dk": dk[grup]}))

"""En kısa toplama turu: P-SEVK'ten çıkıp turun gözlerini gezen ve P-SEVK'e dönen en kısa yürüyüş.

Toplama bölgesi iki ara koridorlu paralel koridorlardır: koridorlar ön (y = 0) ve arka (y = L) ara
koridorla bağlanır, P-SEVK ön ara koridora kısa bir kolla bağlıdır. Yürüyüş bu ağdaki en kısa yoldur,
ölçüm motorunun metriğiyle aynı (`tests/test_yurume.py` ikisini eşler). Bu ağda en kısa tur, gözler
arttıkça zorlaşmadan tam çözülür (Ratliff ve Rosenthal, 1983).

Devingen program ağı soldan sağa sütun sütun kurar; sütunlar 16 koridor ve P-SEVK'in ön ara koridora
çıktığı noktadır. O ana kadar seçilen yürüyüşün yalnız iki ucu önemlidir; durum, son sütunun ön ve
arka ucunun derecesi (tek, çift, sıfır) ve seçilen parçanın kaç bağlantısız bölümden oluştuğudur
(`DURUMLAR`). Her koridorda altı seçenek vardır: bir kez boydan boya (S), önden girip dönmek (F),
arkadan girip dönmek (B), iki uçtan girip en büyük boşluğu atlamak (G), boydan boya gidip dönmek (D),
girmemek (N, yalnız gözü olmayan koridorda). İki sütun arasında her ara koridordan 0, 1 ya da 2 kez
geçilir.

Program koridorlar üstünde döner, turlar üstünde dönmez: bütün turlar numpy ile birlikte ilerler.
Uzunluklar desimetre tamsayıdır (depo ölçüleri tam desimetredir), toplam ve karşılaştırma yuvarlanmaz.
Gözleri tek koridorda olan turun programa ihtiyacı yoktur: P-SEVK'e en uzak göze gidip dönmek hem alt
sınırdır hem öbür gözlerin önünden geçer.
"""

from __future__ import annotations

import numpy as np
from perakende_veri.lojistik.sabitler import (
    DEPO_BOLGELERI,
    DEPO_KORIDOR_ARALIGI_M,
    DEPO_KORIDOR_BOYU_M,
    DEPO_NOKTALARI,
    TOPLAMA_BAY_M,
    TOPLAMA_KORIDOR,
    TOPLAMA_RAF,
)

PARCA_TUR = 16_384  # birlikte ilerleyen tur (önbellek ve bellek)
SONSUZ = 10_000_000  # olanaksız durum (dm); 33 adımda birikince de int32'ye sığar


def _dm(metre) -> np.ndarray:
    d = np.rint(np.asarray(metre, float) * 10)
    if np.abs(d / 10 - metre).max() > 1e-9:
        raise ValueError(f"depo ölçüsü tam desimetre değil: {metre}")
    return d.astype(np.int32)


# --- Ağ ------------------------------------------------------------------------------
_X0 = DEPO_BOLGELERI["toplama"][0]
_SEVK_X, _SEVK_Y = DEPO_NOKTALARI["P-SEVK"]
KORIDOR_DM = _dm(_X0 + (np.arange(TOPLAMA_KORIDOR) + 0.5) * DEPO_KORIDOR_ARALIGI_M)
RAF_DM = _dm((np.arange(TOPLAMA_RAF) + 0.5) * TOPLAMA_BAY_M)
SEVK_DM = int(_dm(_SEVK_X))
KOL_DM = int(_dm(abs(_SEVK_Y)))
BOY_DM = int(_dm(DEPO_KORIDOR_BOYU_M))
# Sütunlar: P-SEVK'in ön ara koridora çıktığı nokta koridorların arasına girer.
SEVK_SUTUN = int(np.searchsorted(KORIDOR_DM, SEVK_DM))
SUTUN_DM = np.insert(KORIDOR_DM, SEVK_SUTUN, SEVK_DM)
SUTUN = len(SUTUN_DM)
SUTUN_NO = np.delete(np.arange(SUTUN), SEVK_SUTUN)  # koridor -> sütun
# Sıralanabilir satır anahtarı: tur | koridor | raf
_RAF_BIT = int(TOPLAMA_RAF - 1).bit_length()
_KOR_BIT = int(TOPLAMA_KORIDOR - 1).bit_length()

# --- Durumlar ve geçişler --------------------------------------------------------------
# Sütunun (ön, arka) ucunun derecesi: T tek, C çift, 0 sıfır; C C'de bölüm sayısı. BITTI: tur kapandı.
DURUMLAR = TT, C0, OC, CC1, CC2, BOS, BITTI = range(7)
SECENEKLER = S, F, B, G, D, N = range(6)
# Geçiş tabloları geri izlemenindir; `_ileri` aynı geçişleri ortak alt ifadelerle hesaplar. İkisi
# ayrışırsa geri izleme uzunluğu bulamaz ve hata verir.
# Koridor: yeni durum -> (önceki durum, seçenek). TT ve CC1'e D eklemek hiç kazandırmaz (G ya da N var).
DIKEY = {
    TT: ((TT, F), (TT, B), (TT, G), (TT, N), (C0, S), (OC, S), (CC1, S), (CC2, S), (BOS, S)),
    C0: ((C0, F), (C0, N), (BOS, F)),
    OC: ((OC, B), (OC, N), (BOS, B)),
    CC1: ((CC1, F), (CC1, B), (CC1, G), (CC1, N), (TT, S), (C0, D), (OC, D), (CC2, D), (BOS, D)),
    CC2: ((CC2, F), (CC2, B), (CC2, G), (CC2, N), (C0, B), (C0, G), (OC, F), (OC, G), (BOS, G)),
    BOS: ((BOS, N),),
    BITTI: ((BITTI, N),),
}
# P-SEVK sütunu: ön uç turdadır (kol gidiş dönüş); koridor olmadığından arkaya geçilmez.
SEVK_GECIS = {TT: (TT,), C0: (C0, BOS), OC: (), CC1: (CC1,), CC2: (CC2, OC), BOS: (), BITTI: ()}
# İki sütun arası: yeni durum -> (önceki durum, ön geçiş, arka geçiş)
YATAY = {
    TT: ((TT, 1, 1),),
    C0: ((C0, 2, 0), (CC1, 2, 0)),
    OC: ((OC, 0, 2), (CC1, 0, 2)),
    CC1: ((CC1, 2, 2),),
    CC2: ((CC2, 2, 2),),
    BOS: ((BOS, 0, 0),),
    BITTI: ((BITTI, 0, 0), (C0, 0, 0), (OC, 0, 0), (CC1, 0, 0)),
}
SON_DURUM = (C0, OC, CC1, BITTI)


# ---------------------------------------------------------------------------
# Satırlardan koridor özetleri
# ---------------------------------------------------------------------------


def _anahtar(tur: np.ndarray, x: np.ndarray, y: np.ndarray, n_tur: int) -> np.ndarray:
    """Satırın (tur, koridor, raf) sırasını veren tamsayı."""
    tur = np.asarray(tur)
    if len(tur) and (tur.min() < 0 or tur.max() >= n_tur):
        raise ValueError(f"tur 0..{n_tur - 1} olmalı")
    k = np.rint((np.asarray(x, float) - _X0) / DEPO_KORIDOR_ARALIGI_M - 0.5)
    r = np.rint(np.asarray(y, float) / TOPLAMA_BAY_M - 0.5)
    tamam = ((k >= 0) & (k < TOPLAMA_KORIDOR) & (r >= 0) & (r < TOPLAMA_RAF)
             & (np.abs(_X0 + (k + 0.5) * DEPO_KORIDOR_ARALIGI_M - x) < 1e-6)
             & (np.abs((r + 0.5) * TOPLAMA_BAY_M - y) < 1e-6))
    if not tamam.all():
        i = np.flatnonzero(~tamam)[0]
        raise ValueError(f"toplama gözü olmayan nokta: ({x[i]}, {y[i]})")
    return (((tur.astype(np.int64) << _KOR_BIT) | k.astype(np.int64)) << _RAF_BIT) | r.astype(np.int64)


class _Koridorlar:
    """Sıralı anahtarlardan (tur, koridor) başına ilk raf, son raf ve art arda iki raf arasındaki en
    büyük boşluk (raf sayısı)."""

    def __init__(self, anahtar: np.ndarray):
        self.raf = raf = anahtar & ((1 << _RAF_BIT) - 1)
        kor = anahtar >> _RAF_BIT
        yeni = np.ones(len(kor), bool)
        yeni[1:] = kor[1:] != kor[:-1]
        self.yeni, self.bas = yeni, np.flatnonzero(yeni)
        kor = kor[self.bas]
        self.tur, self.koridor = kor >> _KOR_BIT, kor & ((1 << _KOR_BIT) - 1)
        self.ilk, self.son = raf[self.bas], raf[np.append(self.bas[1:], len(raf)) - 1]
        self.fark = np.zeros(len(raf), np.int64)
        self.fark[1:] = raf[1:] - raf[:-1]
        self.fark[self.bas] = 0
        self.bosluk = np.maximum.reduceat(self.fark, self.bas) if len(raf) else self.fark

    def bosluk_oncesi(self) -> np.ndarray:
        """En büyük (eşitlikte öndeki) boşluğun önündeki raf."""
        g = np.cumsum(self.yeni) - 1
        i = np.flatnonzero(self.fark == self.bosluk[g])
        _, ilk = np.unique(g[i], return_index=True)
        return self.raf[i[ilk]] - self.bosluk


def _maliyet(koridor: np.ndarray, t: np.ndarray, ilk: np.ndarray, son: np.ndarray, bosluk: np.ndarray,
             n: int) -> list:
    """Seçenek -> (koridor, tur) uzunluk tablosu (dm); S ve D sabittir."""
    yer = koridor * n + t

    def tablo(bos: int, deger) -> np.ndarray:
        a = np.full(TOPLAMA_KORIDOR * n, bos, np.int32)
        a[yer] = deger
        return a.reshape(TOPLAMA_KORIDOR, n)

    raf_dm = int(RAF_DM[1] - RAF_DM[0])
    sabit = np.full((TOPLAMA_KORIDOR, n), BOY_DM, np.int32)
    return [sabit, tablo(SONSUZ, 2 * RAF_DM[son]), tablo(SONSUZ, 2 * (BOY_DM - RAF_DM[ilk])),
            tablo(SONSUZ, np.where(bosluk > 0, 2 * (BOY_DM - raf_dm * bosluk), SONSUZ)), 2 * sabit,
            tablo(0, SONSUZ)]


# ---------------------------------------------------------------------------
# Devingen program
# ---------------------------------------------------------------------------


def _ileri(maliyet: list, n: int, sakla: bool) -> tuple[np.ndarray, list]:
    """Son durumların uzunluğu (`DURUMLAR` × tur, dm; P-SEVK kolu hariç) ve `sakla` ise her sütunun
    (giriş, çıkış) durumları."""
    _, f, b, g, _, yok = maliyet
    fn, bn, fg, bg = np.minimum(f, yok), np.minimum(b, yok), np.minimum(f, g), np.minimum(b, g)
    kal = np.minimum(fn, bg)  # iki ucu da turda olan koridorda en ucuzu
    en = np.minimum
    tt, c0, oc, cc1, cc2, bitti = (np.full(n, SONSUZ, np.int32) for _ in range(6))
    bos = np.zeros(n, np.int32)
    izler = []
    for c in range(SUTUN):
        if c:
            w = 2 * int(SUTUN_DM[c] - SUTUN_DM[c - 1])  # gidiş dönüş
            bitti = en(en(bitti, cc1), en(c0, oc))
            tt, c0, oc, cc1, cc2 = tt + w, en(c0, cc1) + w, en(oc, cc1) + w, cc1 + 2 * w, cc2 + 2 * w
        if sakla:
            giris = np.stack([tt, c0, oc, cc1, cc2, bos, bitti])
        if c == SEVK_SUTUN:
            c0, cc2 = en(c0, bos), en(cc2, oc)
            oc, bos, bitti = (np.full(n, SONSUZ, np.int32) for _ in range(3))
        else:
            k = c - (c > SEVK_SUTUN)
            ayri = en(en(c0, oc), en(cc2, bos))
            tt, c0, oc, cc1, cc2, bos, bitti = (
                en(tt + kal[k], en(ayri, cc1) + BOY_DM),
                en(c0 + fn[k], bos + f[k]),
                en(oc + bn[k], bos + b[k]),
                en(en(cc1 + kal[k], tt + BOY_DM), ayri + 2 * BOY_DM),
                en(en(cc2 + kal[k], bos + g[k]), en(c0 + bg[k], oc + fg[k])),
                bos + yok[k],
                bitti + yok[k])
        if sakla:
            izler.append((giris, np.stack([tt, c0, oc, cc1, cc2, bos, bitti])))
    return np.stack([tt, c0, oc, cc1, cc2, bos, bitti]), izler


def _sec(durum: np.ndarray, deger: np.ndarray, gecis: dict, uzunluk) -> tuple[np.ndarray, np.ndarray]:
    """Geri izleme: tur başına `deger`'i veren ilk geçişin önceki durumu ve tablodaki sırası.
    `uzunluk(aday, i)`: `i` turlarında adayın toplam uzunluğu."""
    onceki, secilen = np.full(len(durum), -1), np.full(len(durum), -1)
    for h, adaylar in gecis.items():
        i = np.flatnonzero(durum == h)
        for j, aday in enumerate(adaylar):
            if not len(i):
                break
            uyar = uzunluk(aday, i) == deger[i]
            onceki[i[uyar]], secilen[i[uyar]] = aday[0], j
            i = i[~uyar]
    if (onceki < 0).any():
        raise RuntimeError("en kısa turun geri izlemesi koptu")
    return onceki, secilen


def _geri(son: np.ndarray, izler: list, maliyet: list) -> tuple[np.ndarray, np.ndarray]:
    """En kısa turun parçaları: `dik` (sütun × tur) koridor seçeneği; `yatay` (sütun × 2 × tur)
    sütunun solundaki ön ve arka ara koridordan geçiş sayısı."""
    n = son.shape[1]
    tum = np.arange(n)
    durum = np.array(SON_DURUM)[np.argmin(son[list(SON_DURUM)], axis=0)]
    dik = np.full((SUTUN, n), N, np.int8)
    yatay = np.zeros((SUTUN + 1, 2, n), np.int8)
    dikey_sec = {h: np.array([s for _, s in a]) for h, a in DIKEY.items()}
    for c in range(SUTUN - 1, -1, -1):
        giris, cikis = izler[c]
        deger = cikis[durum, tum]
        if c == SEVK_SUTUN:
            durum, _ = _sec(durum, deger, {h: tuple((o,) for o in a) for h, a in SEVK_GECIS.items()},
                            lambda a, i: giris[a[0], i])
        else:
            k = c - (c > SEVK_SUTUN)
            eski = durum
            durum, j = _sec(eski, deger, DIKEY,
                            lambda a, i: giris[a[0], i] + maliyet[a[1]][k, i])
            for h, s in dikey_sec.items():
                i = eski == h
                dik[c, i] = s[j[i]]
        if c:
            w = int(SUTUN_DM[c] - SUTUN_DM[c - 1])
            onceki_cikis = izler[c - 1][1]
            eski = durum
            durum, _ = _sec(eski, giris[eski, tum], YATAY,
                            lambda a, i: onceki_cikis[a[0], i] + w * (a[1] + a[2]))
            # geçiş sayısı yeni duruma bağlıdır (YATAY'da bir durumun adayları aynı sayıyı taşır)
            for h, adaylar in YATAY.items():
                yatay[c][:, eski == h] = np.array(adaylar[0][1:], np.int8)[:, None]
    return dik, yatay


def _yuru(dik: np.ndarray, yatay: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Seçilen parçaları P-SEVK'ten başlayan tek bir kapalı yürüyüşe dizer.

    Uçta önce hiç geçilmemiş çift geçişe, sonra tek geçişe, en son çift geçişin dönüşüne gidilir:
    dönüş geride kalanı koparabilecek tek adımdır. Döndürür: ucun ilk görüldüğü adım (sütun × 2 × tur),
    koridorun boydan boya ilk geçildiği adım (sütun × tur) ve hangi uçtan geçildiği (0 ön, 1 arka)."""
    n = dik.shape[1]
    # kalan geçiş: 3 çiftin ikisi de duruyor, 2 tek, 1 çiftin dönüşü, 0 yok (öncelik sırası)
    kod = np.array([0, 2, 3], np.int8)
    kalan_y = np.zeros((SUTUN + 1, 2, n), np.int8)
    kalan_y[:] = kod[yatay]
    kalan_d = np.select([dik == S, dik == D], [2, 3], 0).astype(np.int8)
    gecince = np.array([0, 0, 0, 1], np.int8)
    ilk = np.full((SUTUN, 2, n), -1, np.int32)
    gecis, uc_yon = np.full((SUTUN, n), -1, np.int32), np.zeros((SUTUN, n), np.int8)
    a = np.arange(n)
    c, u = np.full(n, SEVK_SUTUN), np.zeros(n, np.int64)
    adim = 0
    while len(a):
        gor = ilk[c, u, a]
        ilk[c, u, a] = np.where(gor < 0, adim, gor)
        sol, sag, dk = kalan_y[c, u, a], kalan_y[c + 1, u, a], kalan_d[c, a]
        en = np.maximum(np.maximum(sol, sag), dk)
        if (en == 0).any():
            sur = en > 0
            if ((c != SEVK_SUTUN) | (u != 0))[~sur].any():
                raise RuntimeError("yürüyüş P-SEVK'te bitmedi")
            a, c, u, sol, sag, dk, en = (z[sur] for z in (a, c, u, sol, sag, dk, en))
        git_sol = sol == en
        git_sag = ~git_sol & (sag == en)
        git_dik = ~git_sol & ~git_sag
        i = np.flatnonzero(git_sol)
        kalan_y[c[i], u[i], a[i]] = gecince[en[i]]
        i = np.flatnonzero(git_sag)
        kalan_y[c[i] + 1, u[i], a[i]] = gecince[en[i]]
        i = np.flatnonzero(git_dik)
        kalan_d[c[i], a[i]] = gecince[en[i]]
        i = i[en[i] > 1]  # dönüş değil: gözler bu geçişte alınır
        gecis[c[i], a[i]], uc_yon[c[i], a[i]] = adim, u[i]
        c = c - git_sol + git_sag
        u = np.where(git_dik, 1 - u, u)
        adim += 1
    if kalan_y.any() or kalan_d.any():
        raise RuntimeError("yürüyüş parçaların hepsini gezmedi")
    return ilk, gecis, uc_yon


# ---------------------------------------------------------------------------
# Genel arayüz
# ---------------------------------------------------------------------------


def _coz(anahtar: np.ndarray, n_tur: int, sirala: bool) -> tuple[np.ndarray, np.ndarray | None]:
    """Sıralı anahtarlardan tur uzunlukları (m) ve `sirala` ise anahtar başına ziyaret anahtarı
    (tur içinde artan; tek koridorlu turda önden arkaya)."""
    k = _Koridorlar(anahtar)
    say = np.bincount(k.tur, minlength=n_tur)
    dm = np.zeros(n_tur, np.int64)
    tek = say[k.tur] == 1
    dm[k.tur[tek]] = 2 * (KOL_DM + np.abs(KORIDOR_DM[k.koridor[tek]] - SEVK_DM) + RAF_DM[k.son[tek]])
    ziyaret = k.raf.copy() if sirala else None

    cok = np.flatnonzero(say > 1)
    if not len(cok):
        return dm / 10, ziyaret
    # çok koridorlu turların koridorları, art arda; `no` turun `cok` içindeki yeri
    i = np.flatnonzero(~tek)
    koridor, ilk, son, bosluk = k.koridor[i], k.ilk[i], k.son[i], k.bosluk[i]
    kes = np.append(np.searchsorted(k.tur[i], cok), len(i))
    no = np.repeat(np.arange(len(cok)), np.diff(kes))
    if sirala:
        oncesi = k.bosluk_oncesi()[i]
        satir_kes = np.append(k.bas, len(anahtar))  # koridorun satırları
    for p in range(0, len(cok), PARCA_TUR):
        q = min(p + PARCA_TUR, len(cok))
        ic, n = slice(kes[p], kes[q]), q - p
        t = no[ic] - p
        maliyet = _maliyet(koridor[ic], t, ilk[ic], son[ic], bosluk[ic], n)
        uzunluk, izler = _ileri(maliyet, n, sirala)
        dm[cok[p:q]] = uzunluk[list(SON_DURUM)].min(axis=0) + 2 * KOL_DM
        if not sirala:
            continue
        dik, yatay = _geri(uzunluk, izler, maliyet)
        gorulme, gecis, yon = _yuru(dik, yatay)
        # koridor başına: ön ve arka parça ne zaman, hangi yönde alınır; ön parçanın son rafı
        c = SUTUN_NO[koridor[ic]]
        s = dik[c, t]
        boydan = (s == S) | (s == D)
        on_an = np.where(boydan, 2 * gecis[c, t] + 1, 2 * gorulme[c, 0, t])
        arka_an = np.where(boydan, on_an, 2 * gorulme[c, 1, t])
        on_ters = boydan & (yon[c, t] == 1)
        sinir = np.select([s == B, s == G], [-1, oncesi[ic]], TOPLAMA_RAF)
        # satırlar
        a, b = satir_kes[i[ic]], satir_kes[i[ic] + 1]
        g = np.repeat(np.arange(len(t)), b - a)
        satir = np.arange(len(g)) + np.repeat(a - np.append(0, np.cumsum(b - a)[:-1]), b - a)
        raf = k.raf[satir]
        on = raf <= sinir[g]
        an, ters = np.where(on, on_an[g], arka_an[g]), np.where(on, on_ters[g], True)
        if (an < 0).any():
            raise RuntimeError("yürüyüş bir gözün önünden geçmedi")
        ziyaret[satir] = (an.astype(np.int64) << _RAF_BIT) | np.where(ters, TOPLAMA_RAF - 1 - raf, raf)
    return dm / 10, ziyaret


def en_kisa_m(tur: np.ndarray, x: np.ndarray, y: np.ndarray, n_tur: int) -> np.ndarray:
    """Tur başına en kısa yürüyüş (m), P-SEVK'ten çıkış ve dönüş dahil; satırı olmayan tur 0.

    `tur` satırın tur numarası (0..`n_tur` − 1, sırasız olabilir), `x`, `y` gözünün koordinatı."""
    a = _anahtar(tur, x, y, n_tur)
    if len(a) == 0:
        return np.zeros(n_tur)
    return _coz(np.sort(a), n_tur, False)[0]


def en_kisa(tur: np.ndarray, x: np.ndarray, y: np.ndarray, n_tur: int) -> tuple[np.ndarray, np.ndarray]:
    """`en_kisa_m` ve o yürüyüşte satırın turu içindeki sırası (1'den). Aynı raftaki satırlar girdi
    sırasındadır."""
    a = _anahtar(tur, x, y, n_tur)
    if len(a) == 0:
        return np.zeros(n_tur), np.zeros(0, np.int64)
    o = np.argsort(a, kind="stable")
    a = a[o]
    m, ziyaret = _coz(a, n_tur, True)
    t = a >> (_KOR_BIT + _RAF_BIT)
    o = o[np.lexsort((ziyaret, t))]
    yeni = np.ones(len(t), bool)
    yeni[1:] = t[1:] != t[:-1]
    i = np.arange(len(t))
    sira = np.empty(len(t), np.int64)
    sira[o] = i - np.maximum.accumulate(np.where(yeni, i, 0)) + 1
    return m, sira

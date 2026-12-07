"""K2 Pencere: seferler K1'inkiler; her seferde sıra ve kalkış teslim penceresine göre seçilir.

Bir payın "öne alma" dizisi K1'in sırasından başlar: adayın o payla kalkışında, o payla planlanan
ilk ihlalli durak (teslimi `pencere_bit − pay`'ı aşan ya da güne kayan) bir öne alınır ve yeni aday
olur; ihlalli durak yoksa, ilk duraksa ya da sıra daha önce görüldüyse dizi biter, en çok n² adım.
g payında aday sıralar `paylar_basamagi(g)`'nin (g ve ızgaranın küçük payları) dizilerinin
birleşimidir, tekrarsız, ilk görülüş sırasıyla (Ruling R11): böylece g'nin adayları her küçük ızgara
payının adaylarını kapsar ve büyük pay, küçük payın bulduğu sırayı kaçırmaz.

Bir sıranın kalkışı basamaklıdır (Ruling R7; büyük pay bir seferi küçük paydan riskli yapmaz):
1. `ayar.guvenlik_dk` payında ihlalsiz kalkış varsa onların en geçi (`zaman.en_gec_kalkis`).
2. Yoksa `IZGARA_GUVENLIK_DK`'nın daha küçük paylarından ihlalsiz kalkışı olan en büyüğünün en geç
   ihlalsiz kalkışı.
3. Hiçbir payda (0 dahil) yoksa `kalkis_adaylari` arasında pay 0'da ihlali en az olan; eşitlikte
   TL'si düşük, sonra erken olan. Aynı sıra ve araçta TL süreyle artar; süre karşılaştırılır.

Sıralar arasında seçim sözlük sırasıyla en küçük (tutturulan pay büyükten küçüğe — 3. basamak
hepsinden sonra —, pay 0'daki ihlal, planlanan TL); TL eşitliği `EPS` içinde, eşitlikte önceki
aday. Pay 0'daki ihlal yalnız 3. basamakta sıfırdan büyüktür. Yalnız planlanan sürüşü
× (1 + `ayar.surus_payi`) haftalık sürüş sınırını aşmayan sıralar seçilebilir (Ruling R16; K3'ün
birleşme koşulu 4 ile aynı sınama); hiçbiri geçmezse girdi sırası kendi kalkışıyla kalır.

Diziler, kalkışlar ve sefer TL'leri girdi (`KolGirdisi` nesnesi) başına bir önbellekte tutulur
(`weakref`; girdi silinince gider). Anahtar sıra, paylar, araç tipi ve `Ayar`'dır; sonuç yalnız
bunlara ve girdinin tablolarına bağlıdır, önbellek yalnız hızdır.
"""

from __future__ import annotations

import dataclasses
import weakref
from collections.abc import Sequence
from typing import NamedTuple

import pandas as pd
from perakende_veri.lojistik.sabitler import DEPO_HAZIR_DK

from . import sira, zaman
from .ayar import Ayar
from .girdi import KolGirdisi
from .sabitler import DEPO, EPS, IZGARA_GUVENLIK_DK


class Kalkis(NamedTuple):
    cikis_dk: float
    pay_dk: int | None  # ihlalsiz tutturulan güvenlik payı; None: hiçbir payda ihlalsiz değil
    ihlal0: int         # pay 0 ile planlanan ihlal (pay tutturulduysa 0)


def kalkis_adaylari(duraklar: Sequence[str], arac_tipi: str, g: KolGirdisi, ayar: Ayar) -> list[float]:
    """3. basamağın kalkışları, geçten erkene, tekrarsız: ızgara, `DEPO_HAZIR_DK` ve sıranın Lumoda
    kuralıyla kalkışı (K1'in kalkışı; böylece K1'in sırası K1'den fazla ihlal vermez)."""
    k = [*zaman.kalkis_izgarasi(duraklar, arac_tipi, g, ayar), float(DEPO_HAZIR_DK),
         zaman.lumoda_kalkisi(duraklar[0], arac_tipi, g)]
    return sorted(set(k), reverse=True)


def paylar_basamagi(guvenlik_dk: int) -> list[int]:
    """1. ve 2. basamağın denediği paylar, büyükten küçüğe: kendi payı ve ızgaranın küçükleri."""
    return [guvenlik_dk, *sorted((x for x in IZGARA_GUVENLIK_DK if x < guvenlik_dk), reverse=True)]


def kalkis(duraklar: Sequence[str], paylar: Sequence[float], arac_tipi: str, g: KolGirdisi,
           ayar: Ayar) -> Kalkis:
    """Sıranın kalkışı, modül belgesindeki üç basamakla. 1. ve 2. basamak her payda
    `zaman.en_gec_kalkis`'in aramasıdır (aynı ızgara, aynı sıra); sonuç onunla birebir aynıdır,
    yalnız daha az çizelge kurulur (Ruling R32, eşitliği testli):
    - bir kalkışın çizelgesi bir kez kurulur, her payın ihlali ondan okunur (`zaman.CizelgeOkuyucu`);
    - ızgaranın i. kalkışı ve son kalkışı ilk durakta mola bandındaysa (`CizelgeOkuyucu.mola_bandinda`)
      aradaki her kalkışın çizelgesi ilk teslimden sonra i.'ninkiyle aynıdır: ihlali her payda aynı,
      süresi `dönüş − kalkış`. Arama i.'de durur; 3. basamak bu kalkışların değerini i.'den okur."""
    cizelgeler: dict[float, zaman.Cizelge] = {}

    def cz(k: float) -> zaman.Cizelge:
        c = cizelgeler.get(k)
        if c is None:
            c = cizelgeler[k] = zaman.cizelge(duraklar, paylar, arac_tipi, k, g)
        return c

    oku = zaman.CizelgeOkuyucu(duraklar, g)
    izgara = zaman.kalkis_izgarasi(duraklar, arac_tipi, g, ayar)
    son, bant = len(izgara), None  # taranan ızgara uzunluğu; bandın ilk kalkışının sırası
    son_bantta = None  # ızgaranın son kalkışı mola bandında mı (gerekince bir kez bakılır)
    for pay in paylar_basamagi(ayar.guvenlik_dk):
        i = 0
        while i < son:
            c = cz(izgara[i])
            if oku.ihlal(c, pay) == 0:
                return Kalkis(izgara[i], pay, 0)
            if bant is None and son_bantta is not False and oku.mola_bandinda(c):
                if son_bantta is None:
                    son_bantta = oku.mola_bandinda(cz(izgara[-1]))
                if son_bantta:
                    bant, son = i, i + 1
            i += 1
    sira_no = {k: i for i, k in enumerate(izgara)}
    en_iyi = None
    for k in kalkis_adaylari(duraklar, arac_tipi, g, ayar):
        if bant is not None and sira_no.get(k, -1) > bant:
            cb = cz(izgara[bant])
            ihlal, sure = cb.ihlal, cb.donus_dk - k
        else:
            c = cz(k)
            ihlal, sure = c.ihlal, c.sure_dk
        if (en_iyi is None or ihlal < en_iyi[0]
                or (ihlal == en_iyi[0] and sure < en_iyi[1] - EPS)
                or (ihlal == en_iyi[0] and abs(sure - en_iyi[1]) <= EPS and k < en_iyi[2])):
            en_iyi = (ihlal, sure, k)
    return Kalkis(en_iyi[2], None, en_iyi[0])


def ilk_ihlal(duraklar: Sequence[str], paylar: Sequence[float], arac_tipi: str, cikis_dk: float,
              g: KolGirdisi, guvenlik_dk: int) -> int | None:
    """Planlanan ilk ihlalli durağın sırası (0'dan); yoksa `None`. Bir durağın çizelgesi
    ondan sonrakilere bağlı olmadığından ön ekin ihlali o durağa kadar olanlarınkidir."""
    if zaman.cizelge(duraklar, paylar, arac_tipi, cikis_dk, g, guvenlik_dk=guvenlik_dk).ihlal == 0:
        return None
    for j in range(len(duraklar)):
        if zaman.cizelge(duraklar[:j + 1], paylar[:j + 1], arac_tipi, cikis_dk, g,
                         guvenlik_dk=guvenlik_dk).ihlal > 0:
            return j
    raise AssertionError("ön eklerde ihlal bulunamadı")  # pragma: no cover


def sefer_tl(tarih, rota_no, kaynak, tip, cikis_dk, duraklar, paylar, g) -> float:
    """Seferin planlanan TL'si, tek seferlik planın `zaman.plan_seferleri`'siyle (kiralık primi sefer
    kümesine bağlı; adaylar arasında sabittir). Seçim `_tl`'yi kullanır: aynı değer, DataFrame'siz."""
    p = sira.plan_kur([(tarih, rota_no, kaynak, tip, cikis_dk, duraklar, paylar)], pd.DataFrame())
    return float(zaman.plan_seferleri(p, g).tl.iloc[0])


def sira_anahtari(k: Kalkis) -> tuple[int, int]:
    """Sıralar arasında seçimin TL'den önceki kısmı: tutturulan pay büyükten küçüğe, sonra
    pay 0'daki ihlal (3. basamak bütün paylardan sonra gelir)."""
    return (-k.pay_dk if k.pay_dk is not None else 1, k.ihlal0)


_BELLEKLER: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def _bellek(g: KolGirdisi) -> dict:
    b = _BELLEKLER.get(g)
    if b is None:
        b = _BELLEKLER[g] = {"kalkis": {}, "dizi": {}, "tl": {}, "surus": {}}
    return b


def _kalkis(r: tuple, p: tuple, tip: str, g: KolGirdisi, ayar: Ayar) -> Kalkis:
    bellek = _bellek(g)["kalkis"]
    anahtar = (r, p, tip, ayar)
    if anahtar not in bellek:
        bellek[anahtar] = kalkis(list(r), list(p), tip, g, ayar)
    return bellek[anahtar]


def _tl(tarih, rota_no, kaynak, tip, cikis_dk, r: tuple, p: tuple, g: KolGirdisi) -> float:
    """`sefer_tl`'nin DataFrame'siz eşi (Ruling R21; eşitliği testli): tek seferlik planda sefer
    tipinin ilk aracıdır, öz aracı yoksa (ya da `DEPO` dışından çıkıyorsa) kiralıktır."""
    bellek = _bellek(g)["tl"]
    anahtar = (tarih, rota_no, kaynak, tip, cikis_dk, r, p)
    if anahtar not in bellek:
        kiralik = kaynak != DEPO or zaman.baglam(g).arac[tip].oz == 0
        bellek[anahtar] = zaman.rota_tl(zaman.cizelge(r, p, tip, cikis_dk, g), tip, g, kiralik)
    return bellek[anahtar]


def _surus(r: tuple, p: tuple, tip: str, g: KolGirdisi) -> float:
    """Sıranın planlanan sürüşü (kalkışa bağlı değildir)."""
    bellek = _bellek(g)["surus"]
    anahtar = (r, p, tip)
    if anahtar not in bellek:
        bellek[anahtar] = zaman.cizelge(r, p, tip, 0.0, g).surus_dk
    return bellek[anahtar]


def surus_siniri_icinde(r: Sequence[str], p: Sequence[float], tip: str, g: KolGirdisi, ayar: Ayar) -> bool:
    """Planlanan sürüş × (1 + `ayar.surus_payi`) haftalık sürüş sınırını aşmıyor mu (R16)."""
    return _surus(tuple(r), tuple(p), tip, g) * (1.0 + ayar.surus_payi) <= zaman.baglam(g).kural[4] + EPS


def one_alma_dizisi(duraklar: Sequence[str], paylar: Sequence[float], tip: str, g: KolGirdisi,
                    ayar: Ayar) -> tuple[tuple[tuple[str, ...], tuple[float, ...]], ...]:
    """`ayar.guvenlik_dk` payının öne alma dizisi: `(sıra, paylar)` adayları, ilki verilen sıra."""
    bellek = _bellek(g)["dizi"]
    anahtar = (tuple(duraklar), tuple(paylar), tip, ayar)
    if anahtar in bellek:
        return bellek[anahtar]
    n = len(duraklar)
    r, p = list(duraklar), list(paylar)
    dizi, gorulen = [], set()
    for _ in range(n * n + 1):
        gorulen.add(tuple(r))
        dizi.append((tuple(r), tuple(p)))
        k = _kalkis(tuple(r), tuple(p), tip, g, ayar)
        j = ilk_ihlal(r, p, tip, k.cikis_dk, g, ayar.guvenlik_dk)
        if j is None or j == 0:
            break
        r[j - 1], r[j] = r[j], r[j - 1]
        p[j - 1], p[j] = p[j], p[j - 1]
        if tuple(r) in gorulen:
            break
    bellek[anahtar] = tuple(dizi)
    return bellek[anahtar]


def aday_siralar(duraklar: Sequence[str], paylar: Sequence[float], tip: str, g: KolGirdisi,
                 ayar: Ayar, paylar_listesi: Sequence[int] | None = None) -> list[tuple[tuple, tuple]]:
    """Aday sıralar: `paylar_listesi`'nin (verilmezse `paylar_basamagi(ayar.guvenlik_dk)`) her
    payının öne alma dizisi, bu sırayla birleşik, tekrarsız, ilk görülüş sırasıyla."""
    if paylar_listesi is None:
        paylar_listesi = paylar_basamagi(ayar.guvenlik_dk)
    adaylar, gorulen = [], set()
    for q in paylar_listesi:
        for r, p in one_alma_dizisi(duraklar, paylar, tip, g, dataclasses.replace(ayar, guvenlik_dk=q)):
            if r not in gorulen:
                gorulen.add(r)
                adaylar.append((r, p))
    return adaylar


def sefer_sec(tarih, rota_no, kaynak, tip, duraklar: list[str], paylar: list[float],
              g: KolGirdisi, ayar: Ayar, paylar_listesi: Sequence[int] | None = None):
    """K1 sırasıyla verilen seferin K2 sırası ve kalkışı: `(duraklar, paylar, cikis_dk)`.
    Sürüş sınırını aşan aday seçilmez; hiçbiri geçmezse girdi sırası (R16).
    `paylar_listesi` yalnız testler içindir (R11 öncesi tek dizi: `[ayar.guvenlik_dk]`)."""
    en_iyi = None
    for r, p in aday_siralar(duraklar, paylar, tip, g, ayar, paylar_listesi):
        if not surus_siniri_icinde(r, p, tip, g, ayar):
            continue
        k = _kalkis(r, p, tip, g, ayar)
        anahtar = sira_anahtari(k)
        tl = _tl(tarih, rota_no, kaynak, tip, k.cikis_dk, r, p, g)
        if (en_iyi is None or anahtar < en_iyi[0]
                or (anahtar == en_iyi[0] and tl < en_iyi[1] - EPS)):
            en_iyi = (anahtar, tl, list(r), list(p), k.cikis_dk)
    if en_iyi is None:
        r, p = tuple(duraklar), tuple(paylar)
        return list(r), list(p), _kalkis(r, p, tip, g, ayar).cikis_dk
    return en_iyi[2], en_iyi[3], en_iyi[4]


def k2_pencere(g: KolGirdisi, ayar: Ayar) -> pd.DataFrame:
    """K2: K1'in seferleri; sıra öne alma dizilerinin birleşiminden (R11), kalkış basamaklı (R7)."""
    k1 = sira.k1_sira(g, ayar)
    rotalar = []
    for tarih, rota_no, kaynak, tip, duraklar, paylar in sira.seferler(k1):
        r, p, k = sefer_sec(tarih, rota_no, kaynak, tip, duraklar, paylar, g, ayar)
        rotalar.append((tarih, rota_no, kaynak, tip, k, r, p))
    _, parsiyel = sira.lumoda(g)
    return sira.plan_kur(rotalar, parsiyel)

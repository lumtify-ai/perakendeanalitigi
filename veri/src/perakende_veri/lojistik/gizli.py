"""Gizli gercek: plani (rota, toplama turu, iade kolisi) gerceklesen sureye ceviren model.

Hicbir yerde yayimlanmaz; yalniz `olc` okur. Dosyaya yazilmaz, `(tohum, yol)`'dan
bellekte kurulur (CRM'in `crm_gizli_gercek` kalibi).

Yapi: her buyukluk = DETERMINISTIK YUZEY (bu dosyadaki sabitler, her yolda ayni)
x GURULTU (yola ozgu, sayac ureteclerinden).

Ortak rastgele sayi (Review Focus 3): gurultu plan sirasina degil kararli
anahtara baglidir. Anahtar basina `Generator` kurmak (~10 M toplama satiri)
cok yavas oldugundan, her (amac, yol, gun) icin SABIT boyutlu tek bir dizi
cekilir ve anahtarla indekslenir. Boyutlar asagidaki MAX_* sabitleridir; bir
cagrida kac anahtar bulundugundan bagimsizdir, yani bir anahtarin cekilisi
cagridaki baska anahtarlara bagli degildir. Aralik disi anahtar `ValueError`.

  - trafik: `[MAX_DUGUM, MAX_DUGUM]`, YONLU: `[kaynak, hedef]` ile, gidis yonunde
    indekslenir (spec §6 "sefer basina gurultu"; R17). Bir kesimin iki yonu ayri cekilistir:
    donus bacagi gidisin gurultusunu paylasmaz, bu yuzden yayimlanan varis ve donus
    sureleri bosaltma carpanini ayirmaya yetmez. Plandan bagimsizdir: ayni gun ayni yonde
    giden her plan ayni cekilisi gorur.
  - bosaltma: `[MAX_DUGUM]`, magaza_no ile.
  - arama: `[MAX_LOKASYON]`, lokasyon_no ile.
  - toplayici / iade iscisi: gunden bagimsiz kalici kisi etkisi + gunluk vektor.
"""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from .rastgele import gizli_uretici
from .sabitler import KIVRIM, LOJ_TOHUM, PENCERE

# --- Sabit dizi boyutlari (cagri iceriginden bagimsiz) ----------------------
MAX_DUGUM = 128
MAX_LOKASYON = 32768
MAX_TOPLAYICI = 256
MAX_ISCI = 64

GIZLI_ADLAR: frozenset[str] = frozenset({
    "trafik_carpani", "bosaltma_carpani", "toplayici_hizi", "arama_sn",
    "sikisiklik_carpani", "ayiklama_sn", "koliye_koyma_sn", "kisi_etkisi",
    "ogrenme", "yorgunluk", "trafik_gurultusu", "iade_isci_etkisi",
})

# --- Deterministik yuzey (her yolda ayni) -----------------------------------
# Hafta gunu (Pzt=0) carpani: cuma ve cumartesi yogun, pazar sakin.
HAFTA_GUNU = np.array([1.00, 1.00, 1.01, 1.02, 1.06, 0.97, 0.90])
# Bolge basina gun ici tepe genligi (sabah 08:00 ve aksam 18:00 tepeleri).
TEPE_GENLIGI: dict[str, float] = {
    "Marmara": 0.55, "İç Anadolu": 0.35, "Ege": 0.35, "Akdeniz": 0.25,
    "Karadeniz": 0.18, "Doğu Anadolu": 0.12, "Güneydoğu Anadolu": 0.18,
}
TABAN_GECE = 0.92  # gece yarisi taban hiz carpani (bos yol)
TEPE_SABAH, TEPE_AKSAM, TEPE_GENISLIK_SAAT = 8.0, 18.0, 1.6
AKSAM_ORANI = 0.9
# Bolge basina (ay -> carpan): yaz tatil trafigi kıyıda, kis yolu dag bolgelerinde.
YAZ_AYLARI = (6, 7, 8)
KIS_AYLARI = (12, 1, 2)
YAZ_CARPANI = {"Ege": 1.12, "Akdeniz": 1.14, "Marmara": 1.04, "Karadeniz": 1.05}
KIS_CARPANI = {"Karadeniz": 1.08, "Doğu Anadolu": 1.12, "Güneydoğu Anadolu": 1.03,
               "İç Anadolu": 1.06}
TRAFIK_SINIR = (0.8, 2.0)
TRAFIK_SIGMA = 0.10  # kesim gurultusu (lognormal)

BOSALTMA_SIGMA = 0.15
BOSALTMA_SINIR = (0.6, 1.8)

KISI_SIGMA = 0.10
KISI_SINIR = (0.75, 1.25)  # kisi yayilimi +-%25
GUNLUK_SIGMA = 0.04
OGRENME_KAYBI = 0.15  # ise ilk gun hiz kaybi
OGRENME_TAU_GUN = 60.0
YORGUNLUK_KAYBI = 0.10  # 480. dakikada kayip (egri ikinci derece)
VARDIYA_DK = 480.0
IS_BASLANGIC_ARALIGI = (-500, 250)  # kisinin ise baslama gunu (pencereye gore)
HIZ_SINIR = (0.5, 1.5)

SIKISIKLIK_KATSAYI = 0.010
SIKISIKLIK_US = 1.3
SIKISIKLIK_TABAN = 0.4

# seviye (1 = zemin) -> taban arama suresi sn
ARAMA_SN = {1: 4.0, 2: 6.5, 3: 10.0, 4: 14.0, 5: 19.0}
ARAMA_SIGMA = 0.12

AYIKLAMA_SN = 30.0
KOLIYE_KOYMA_SN = 7.5
IADE_ISCI_SIGMA = 0.12
IADE_ISCI_SINIR = (0.75, 1.3)
IADE_GUNLUK_SIGMA = 0.05


def _kontrol(ad: str, x: np.ndarray, ust: int) -> np.ndarray:
    x = np.asarray(x)
    if x.size and (x.min() < 0 or x.max() >= ust):
        raise ValueError(f"{ad} aralik disi: [0, {ust}) bekleniyor, "
                         f"{x.min()}..{x.max()} geldi")
    return x.astype(np.int64, copy=False)


# --- Gunluk diziler (onbellekli; her gun icin sabit boyutlu tek cekilis) ----
# Onbellekteki diziler salt okunurdur: bir cagiran yanlislikla yazarsa sonraki
# butun cagrilarin (ve planlarin) cekilisi bozulurdu (ortak rastgele sayi).
def _salt_okunur(x: np.ndarray) -> np.ndarray:
    x.setflags(write=False)
    return x


@lru_cache(maxsize=1200)
def _trafik_z(yol: int, tohum: int, gun: int) -> np.ndarray:
    return _salt_okunur(gizli_uretici("trafik", yol, gun, tohum=tohum).standard_normal(
        (MAX_DUGUM, MAX_DUGUM), dtype=np.float32))


@lru_cache(maxsize=1200)
def _bosaltma_z(yol: int, tohum: int, gun: int) -> np.ndarray:
    return _salt_okunur(gizli_uretici("bosaltma", yol, gun, tohum=tohum).standard_normal(MAX_DUGUM))


@lru_cache(maxsize=64)  # 128 KB/gun (float32); gun gruplamasiyla her gun bir kez istenir
def _arama_z(yol: int, tohum: int, gun: int) -> np.ndarray:
    return _salt_okunur(gizli_uretici("arama", yol, gun, tohum=tohum).standard_normal(
        MAX_LOKASYON, dtype=np.float32))


@lru_cache(maxsize=1200)
def _toplayici_gunluk(yol: int, tohum: int, gun: int) -> np.ndarray:
    return _salt_okunur(
        gizli_uretici("toplama_hizi", yol, gun, tohum=tohum).standard_normal(MAX_TOPLAYICI))


@lru_cache(maxsize=1200)
def _iade_gunluk(yol: int, tohum: int, gun: int) -> np.ndarray:
    return _salt_okunur(
        gizli_uretici("iade_hizi", yol, gun, tohum=tohum).standard_normal((2, MAX_ISCI)))


@lru_cache(maxsize=None)
def _toplayici_kalici(yol: int, tohum: int) -> tuple[np.ndarray, np.ndarray]:
    """Kisi etkisi ve ise baslama gunu; gunden bagimsiz (anahtar 0 = toplayici)."""
    r = gizli_uretici("kisi", yol, 0, tohum=tohum)
    etki = np.clip(np.exp(KISI_SIGMA * r.standard_normal(MAX_TOPLAYICI)), *KISI_SINIR)
    basla = r.integers(*IS_BASLANGIC_ARALIGI, size=MAX_TOPLAYICI)
    return _salt_okunur(etki), _salt_okunur(basla)


@lru_cache(maxsize=None)
def _isci_kalici(yol: int, tohum: int) -> np.ndarray:
    """Iade iscisi kalici etkisi `[2, MAX_ISCI]` (ayiklama, koliye koyma); anahtar 1."""
    r = gizli_uretici("kisi", yol, 1, tohum=tohum)
    return _salt_okunur(np.clip(np.exp(IADE_ISCI_SIGMA * r.standard_normal((2, MAX_ISCI))),
                                *IADE_ISCI_SINIR))


def _gunluk_ara(onbellekli, yol, tohum, gun: np.ndarray, tasiyici) -> None:
    """`gun` icindeki her benzersiz gun icin (artan sirayla) `tasiyici(gun, sec, dizi)`
    cagirir; `sec` o gunun satir indeksleridir (artan).

    Girdi bir kez kararli siralanir ve gunlere bolunur: her satir bir kez gezilir,
    maliyet O(N log N) (gun basina butun girdiyi maskelemek O(N x gun) idi; TAM'da
    ~10 M satir x ~1.090 gun). Cok boyutlu `gun` icin eski maske yolu kalir.
    """
    gun = np.asarray(gun)
    if gun.ndim != 1:
        for g in np.unique(gun):
            tasiyici(int(g), gun == g, onbellekli(yol, tohum, int(g)))
        return
    if gun.size == 0:
        return
    sira = np.argsort(gun, kind="stable")
    gs = gun[sira]
    sinir = np.flatnonzero(gs[1:] != gs[:-1]) + 1
    bas = np.concatenate(([0], sinir))
    bit = np.concatenate((sinir, [gs.size]))
    for b, e in zip(bas.tolist(), bit.tolist()):
        g = int(gs[b])
        tasiyici(g, sira[b:e], onbellekli(yol, tohum, g))


def _yuzey_tablolari() -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    saat = np.arange(24)
    d_s = np.minimum(np.abs(saat - TEPE_SABAH), 24 - np.abs(saat - TEPE_SABAH))
    d_a = np.minimum(np.abs(saat - TEPE_AKSAM), 24 - np.abs(saat - TEPE_AKSAM))
    tepe = (np.exp(-0.5 * (d_s / TEPE_GENISLIK_SAAT) ** 2)
            + AKSAM_ORANI * np.exp(-0.5 * (d_a / TEPE_GENISLIK_SAAT) ** 2))
    saatlik = {b: TABAN_GECE + a * tepe for b, a in TEPE_GENLIGI.items()}
    mevsim = {}
    for b in TEPE_GENLIGI:
        m = np.ones(13)
        for ay in YAZ_AYLARI:
            m[ay] = YAZ_CARPANI.get(b, 1.0)
        for ay in KIS_AYLARI:
            m[ay] = KIS_CARPANI.get(b, 1.0)
        mevsim[b] = m
    return saatlik, mevsim


_SAATLIK, _MEVSIM = _yuzey_tablolari()
_ARAMA_TABLO = np.array([ARAMA_SN[k] for k in sorted(ARAMA_SN)])


@dataclass(frozen=True)
class GizliGercek:
    yol: int
    tohum: int = LOJ_TOHUM

    def yuzey_imzasi(self) -> tuple:
        """Yuzey yola bagli degildir (test icin: iki yolda esit olmali)."""
        return (tuple(HAFTA_GUNU), tuple(sorted(TEPE_GENLIGI.items())), TABAN_GECE)

    # --- rota ---------------------------------------------------------------
    def trafik_carpani(self, gun, kalkis_dk, kaynak_no, hedef_no, bolge) -> np.ndarray:
        """Sure carpani (>1 yavas). `bolge` kesimin (hedef dugum) bolgesi."""
        gun = np.asarray(gun)
        if gun.size and gun.min() < 0:
            raise ValueError("gun negatif olamaz")
        gun = gun.astype(np.int64)
        kalkis = np.asarray(kalkis_dk).astype(np.int64)
        k = _kontrol("kaynak_no", kaynak_no, MAX_DUGUM)
        h = _kontrol("hedef_no", hedef_no, MAX_DUGUM)
        bolge = np.asarray(bolge, dtype=object).astype(str)  # bir kez cevrilir
        bolgeler = np.unique(bolge)
        bilinmeyen = set(bolgeler) - set(_SAATLIK)
        if bilinmeyen:
            raise ValueError(f"bilinmeyen bolge: {sorted(bilinmeyen)}")
        gercek_gun = gun + kalkis // 1440
        saat = (kalkis % 1440) // 60
        hafta = HAFTA_GUNU[gercek_gun % 7]  # pencere baslangici Pazartesi
        ay = (PENCERE[0].to_datetime64() + gercek_gun.astype("timedelta64[D]")
              ).astype("datetime64[M]").astype(int) % 12 + 1
        yuzey = np.empty(gun.shape)
        for b in bolgeler:
            m = bolge == b
            yuzey[m] = _SAATLIK[b][saat[m]] * _MEVSIM[b][ay[m]]
        yuzey = yuzey * hafta
        z = np.empty(gun.shape)
        _gunluk_ara(_trafik_z, self.yol, self.tohum, gun,
                    lambda g, m, dz: z.__setitem__(m, dz[k[m], h[m]]))
        return np.clip(yuzey * np.exp(TRAFIK_SIGMA * z), *TRAFIK_SINIR)

    def bosaltma_carpani(self, gun, magaza_no) -> np.ndarray:
        gun = np.asarray(gun).astype(np.int64)
        if gun.size and gun.min() < 0:
            raise ValueError("gun negatif olamaz")
        mn = _kontrol("magaza_no", magaza_no, MAX_DUGUM)
        z = np.empty(gun.shape)
        _gunluk_ara(_bosaltma_z, self.yol, self.tohum, gun,
                    lambda g, m, dz: z.__setitem__(m, dz[mn[m]]))
        return np.clip(np.exp(BOSALTMA_SIGMA * z), *BOSALTMA_SINIR)

    # --- toplama ------------------------------------------------------------
    def toplayici_hizi(self, gun, toplayici_no, vardiya_ici_dk) -> np.ndarray:
        """Hiz carpani (>1 hizli) = kisi etkisi x gunluk x ogrenme x yorgunluk."""
        gun = np.asarray(gun).astype(np.int64)
        if gun.size and gun.min() < 0:
            raise ValueError("gun negatif olamaz")
        t = _kontrol("toplayici_no", toplayici_no, MAX_TOPLAYICI)
        dk = np.asarray(vardiya_ici_dk, dtype=float)
        etki, basla = _toplayici_kalici(self.yol, self.tohum)
        kidem = np.maximum(gun - basla[t], 0)
        ogrenme = 1.0 - OGRENME_KAYBI * np.exp(-kidem / OGRENME_TAU_GUN)
        yorgun = 1.0 - YORGUNLUK_KAYBI * np.clip(dk / VARDIYA_DK, 0, 1.5) ** 2
        z = np.empty(gun.shape)
        _gunluk_ara(_toplayici_gunluk, self.yol, self.tohum, gun,
                    lambda g, m, dz: z.__setitem__(m, dz[t[m]]))
        return np.clip(etki[t] * np.exp(GUNLUK_SIGMA * z) * ogrenme * yorgun, *HIZ_SINIR)

    def arama_sn(self, seviye, gun, lokasyon_no) -> np.ndarray:
        """Bir satirda urunu aramanin suresi (sn); seviye 1 = zemin, yukari yavas."""
        sv = np.asarray(seviye).astype(np.int64)
        if sv.size and sv.min() < 1:
            raise ValueError("seviye 1 veya buyuk olmali")
        gun = np.asarray(gun).astype(np.int64)
        if gun.size and gun.min() < 0:
            raise ValueError("gun negatif olamaz")
        ln = _kontrol("lokasyon_no", lokasyon_no, MAX_LOKASYON)
        taban = _ARAMA_TABLO[np.minimum(sv, len(_ARAMA_TABLO)) - 1]
        z = np.empty(gun.shape)
        _gunluk_ara(_arama_z, self.yol, self.tohum, gun,
                    lambda g, m, dz: z.__setitem__(m, dz[ln[m]]))
        return taban * np.exp(ARAMA_SIGMA * z)

    def sikisiklik_carpani(self, aktif_toplayici) -> np.ndarray:
        """Ayni anda calisan toplayici sayisina gore hiz carpani (1 kisi = 1,0)."""
        n = np.asarray(aktif_toplayici, dtype=float)
        if n.size and n.min() < 1:
            raise ValueError("aktif_toplayici en az 1 olmali")
        c = 1.0 / (1.0 + SIKISIKLIK_KATSAYI * (n - 1.0) ** SIKISIKLIK_US)
        return np.maximum(c, SIKISIKLIK_TABAN)

    # --- iade ---------------------------------------------------------------
    def iade_hizi(self, gun, isci_no) -> tuple[np.ndarray, np.ndarray]:
        """(ayiklama sn/adet, koliye koyma sn/adet)."""
        gun = np.asarray(gun).astype(np.int64)
        if gun.size and gun.min() < 0:
            raise ValueError("gun negatif olamaz")
        i = _kontrol("isci_no", isci_no, MAX_ISCI)
        kalici = _isci_kalici(self.yol, self.tohum)
        z = np.empty((2,) + gun.shape)
        _gunluk_ara(_iade_gunluk, self.yol, self.tohum, gun,
                    lambda g, m, dz: z.__setitem__((slice(None), m), dz[:, i[m]]))
        carp = kalici[:, i] * np.exp(IADE_GUNLUK_SIGMA * z)
        return AYIKLAMA_SN * carp[0], KOLIYE_KOYMA_SN * carp[1]


@lru_cache(maxsize=None)
def gizli_gercek(yol: int, tohum: int = LOJ_TOHUM) -> GizliGercek:
    return GizliGercek(int(yol), int(tohum))

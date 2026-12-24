"""Sahte ölçümler ve küçük koşu: elle verilen saatlerle `Sonuc`, on bir haftalık oyuncak depoda koşucu.

Küçük koşunun geçmişi 24 Temmuz 2023'te başlar, kalibrasyonu gerçeği gibi sezon sınırında (21 Ağustos), manşeti dönemin
ortasında. Son dönem verinin son gününde biter: `bilen` dönem sonuna kadar okur. Okuyan taraf, `pencere_oku` gibi, istenen
son günden sonrasını gerçekten vermez."""

import dataclasses

import numpy as np
import pandas as pd
import pytest
from oyuncak import oyuncak_veri

from toplama_opt import olcu as tolcu
from toplama_opt.girdi import kol_girdisi
from toplama_opt.kollar import k0_lumoda
from yerlesim_opt import arama, hikaye, kosucu, olcu
from yerlesim_opt import sabitler as s

GUN = pd.Timedelta(1, "D")
KISA = {"kal": ("2023-08-21", "2023-09-24"), "manset": ("2023-09-25", "2023-10-08")}
GECMIS = ("2023-07-24", "2023-08-20")
SAYILAR = {"alfa": (0.1, 1.0), "p": (1, 2), "h": (14, 0)}


def sonuc(saat: dict, gec_magaza: dict | None = None, gec_online: dict | None = None, geceler=None) -> olcu.Sonuc:
    """Yol başına toplama saati ve geçler (varsayılan 3 ve 5); geceler verilmezse taşıma yok."""
    kirilim = {y: {"toplayici_saat": float(x), "kesimi_kacan_magaza": (gec_magaza or {}).get(y, 3),
                   "kesimi_kacan_online": (gec_online or {}).get(y, 5)} for y, x in saat.items()}
    return olcu.Sonuc(kirilim, {}, olcu.gece_tablosu([]) if geceler is None else geceler, (), "ozet")


def kes(veri, bas, bit):
    """`veri`'nin, `[bas − 1 gün, bit]` tarihli emirleri ve satırları (`toplama_opt.olcu.pencere_oku` gibi)."""
    e, st = veri.tablolar["toplama_emri"], veri.tablolar["toplama_satiri"]
    e = e[(e.tarih >= pd.Timestamp(bas) - GUN) & (e.tarih <= pd.Timestamp(bit))].reset_index(drop=True)
    st = st[st.emir_id.isin(e.emir_id)].reset_index(drop=True)
    return dataclasses.replace(veri, tablolar={**veri.tablolar, "toplama_emri": e, "toplama_satiri": st})


@pytest.fixture(scope="session")
def uzun_veri():
    """Oyuncak depo, çok satanı az: satırların çoğu her hafta değişen birkaç üründendir. Geçmişin turları Lumoda'nın yol 0
    ölçümüdür, yayımlanan tabloda olduğu gibi."""
    v = oyuncak_veri(gunler=pd.date_range(GECMIS[0], KISA["manset"][1]))
    tb, r = v.tablolar, np.random.default_rng(23)
    y = tb["yerlesim"].assign(gecerli_bit=tb["yerlesim"].gecerli_bit.clip(upper=pd.Timestamp(KISA["manset"][1])))
    ilk = tb["depo_lokasyon"].lokasyon_id.to_numpy(object)[:400]
    y["lokasyon_id"] = np.concatenate([r.permutation(ilk)[:len(g)] for _, g in y.groupby("gecerli_bas")])
    v = dataclasses.replace(v, tablolar={**tb, "yerlesim": y})
    v = dataclasses.replace(v, tablolar={**v.tablolar, "toplama_satiri": _gozlu(v, r)})
    g = kes(v, *GECMIS)
    tur = tolcu.ayrintili(k0_lumoda(kol_girdisi(g, *GECMIS)), tolcu.pencere_verisi(g, *GECMIS, 0.0), 0).tur
    return dataclasses.replace(v, tablolar={**v.tablolar, arama.TABLO: tur[arama.SUTUNLAR]})


def _gozlu(v, r) -> pd.DataFrame:
    """Satırların ürünü emrin gününün listesinden, haftalık bir sıraya göre çarpık çekilir; gözü o günün gözüdür."""
    e, st, y = (v.tablolar[t] for t in ("toplama_emri", "toplama_satiri", "yerlesim"))
    tarih = e.set_index("emir_id").tarih.loc[st.emir_id].to_numpy()
    urun, goz = st.urun_id.to_numpy(object), np.empty(len(st), object)
    for bas, g in y.groupby("gecerli_bas"):
        ic = np.flatnonzero((tarih >= bas) & (tarih <= g.gecerli_bit.iloc[0]))
        liste = g.urun_id.to_numpy(object)
        hafta = (pd.DatetimeIndex(tarih[ic]) - pd.Timestamp(GECMIS[0])).days.to_numpy() // 21
        sira = np.array([r.permutation(len(liste)) for _ in range(hafta.max() + 1)])
        elle = st.emir_id.iloc[ic].str.match("O-[GH]").to_numpy()  # sınır gecesinin elle yazılmış siparişleri kalır
        urun[ic] = np.where(elle, urun[ic], liste[sira[hafta, (len(liste) * r.random(len(ic)) ** 3).astype(int)]])
        goz[ic] = g.set_index("urun_id").lokasyon_id.loc[urun[ic]].to_numpy()
    return st.assign(urun_id=urun, lokasyon_id=goz).drop_duplicates(["emir_id", "urun_id"], ignore_index=True)


@pytest.fixture
def kisa_izgara(monkeypatch):
    """İkişer değerli ızgaralar: uçtan uca koşu saniyeler sürsün."""
    _kisalt(monkeypatch)


def _kisalt(monkeypatch) -> None:
    for ad, x in SAYILAR.items():
        monkeypatch.setattr(s, f"{ad.upper()}_IZGARA", x)


@pytest.fixture(scope="session")
def kosulmus(uzun_veri, tmp_path_factory):
    """Bütün blokları koşmuş dizin: `kosu.json` ve `demo.json` (yalnız okunur; testler kopyasını değiştirir)."""
    dizin = tmp_path_factory.mktemp("kosulmus")
    with pytest.MonkeyPatch.context() as m:
        _kisalt(m)
        k = kur(uzun_veri, dizin)
        for blok in kosucu.BLOKLAR.values():
            blok(k)
    return dizin


def urun_adlari(veri) -> pd.DataFrame:
    """Oyuncak ürünlerin adları (`hikaye.urun_adlari` gibi)."""
    return veri.tablolar["urun"].set_index("urun_id").assign(model_adi="Örnek Model", renk="Siyah", line="NOS")[hikaye.AD_SUTUNLARI]


def kur(veri, dizin, **ek) -> kosucu.Kosucu:
    """Süreçsiz koşucu; `istenen`: okunan bütün aralıklar, `yazilan`: günlük."""
    istenen, yazilan = [], []

    def oku(bas, bit):
        istenen.append((pd.Timestamp(bas), pd.Timestamp(bit)))
        return kes(veri, bas, bit)

    k = kosucu.Kosucu(dizin, **{"isci": 0, "oku": oku, "butun": oku, "veri_kimligi": "x", "pencereler": KISA, "gecmis": GECMIS,
                                "yayim": None, "gunluk": yazilan.append, "adlar": lambda: urun_adlari(veri)} | ek)
    k.istenen, k.yazilan = istenen, yazilan
    return k

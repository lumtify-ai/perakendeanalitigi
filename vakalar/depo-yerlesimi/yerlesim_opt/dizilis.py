"""Yerleşim tablosu: hangi ürün hangi günler hangi gözde.

Bütün modüllerde aynı biçimdedir: `urun_id, gecerli_bas, gecerli_bit, lokasyon_id`. Günler dahildir, bir ürünün
aralıkları çakışmaz, aynı gün bir gözde tek ürün vardır (`denetle`). Tablo pencereden önceki günü de kapsar: pencere
Lumoda'nın sezon sınırında başlarsa önceki günün gece siparişleri ilk sabah o günün gözlerinden toplanır.

**Hangi günün gözü** (`uygula`). Yerleşim gece değişir, iş günü başlamadan biter; satır, emrin doğal toplama gününün
(`toplama_opt.girdi`) gözünden alınır. Tek istisna motorundur: emrin tarihi ile toplama günü Lumoda'nın sabit
aralıklarının (`YERLESIM_ARALIK_BASLARI`) farklı olanlarına düşüyorsa göz, emrin tarihindekidir. Hafta arası
değişimlerde istisna yoktur. Yanlış günün gözünü taşıyan planı motor reddeder.

`veri` ördek tipidir (`tablolar` sözlüğü olan bir dataclass); ölçüm motoru içe aktarılmaz.
"""

from __future__ import annotations

import dataclasses
import hashlib

import numpy as np
import pandas as pd
from perakende_veri.lojistik.sabitler import YERLESIM_ARALIK_BASLARI

from toplama_opt.girdi import is_gunu

SUTUNLAR = ["urun_id", "gecerli_bas", "gecerli_bit", "lokasyon_id"]
BIR_GUN = pd.Timedelta(1, "D")  # `days=1` NumPy 2.5'te uyarı verir
ARALIK_BASLARI = np.array(YERLESIM_ARALIK_BASLARI, dtype="datetime64[D]")
GUN_TAVANI = 1 << 20  # 1970'ten bu yana gün sayısından büyük: (ürün, gün) tek tamsayıda sıralanır


def lumoda(veri, pencere) -> pd.DataFrame:
    """Yayımlanan `yerlesim`'in, pencereyle ya da ondan önceki günle kesişen satırları (aralıklar kırpılmaz)."""
    y = veri.tablolar["yerlesim"]
    bas, bit = map(pd.Timestamp, pencere)
    return y.loc[(y.gecerli_bit >= bas - BIR_GUN) & (y.gecerli_bas <= bit), SUTUNLAR].reset_index(drop=True)


def ozet(d: pd.DataFrame) -> str:
    """Satır ve sütun sırasından, sütun türlerinden bağımsız 16 haneli özet."""
    d = d[SUTUNLAR].astype({"urun_id": object, "gecerli_bas": "datetime64[ns]", "gecerli_bit": "datetime64[ns]",
                            "lokasyon_id": object}).sort_values(SUTUNLAR)
    return hashlib.sha256(pd.util.hash_pandas_object(d, index=False).to_numpy().tobytes()).hexdigest()[:16]


def _ornek(x) -> str:
    return str(sorted(set(map(str, x)))[:5])


def denetle(d: pd.DataFrame, lokasyon: pd.DataFrame) -> None:
    """Bir ürün bir gün tek gözde, bir gözde bir gün tek ürün, gözler toplama bölgesinde; değilse `ValueError`."""
    if d[SUTUNLAR].isna().any(axis=None):
        raise ValueError("yerleşimde boş değer")
    if (ters := d.gecerli_bit < d.gecerli_bas).any():
        raise ValueError(f"yerleşimde ters aralık: {_ornek(d.urun_id[ters])}")
    if (disi := ~d.lokasyon_id.isin(lokasyon.lokasyon_id[lokasyon.bolge == "toplama"])).any():
        raise ValueError(f"toplama bölgesinde olmayan göz: {_ornek(d.lokasyon_id[disi])}")
    for anahtar, ileti in (("urun_id", "bir ürün aynı gün birden çok gözde"), ("lokasyon_id", "bir gözde aynı gün birden çok ürün")):
        x = d.astype({anahtar: object}).sort_values([anahtar, "gecerli_bas"])
        # çakışan iki aralık varsa başlangıç sırasında komşu olan ikisi de çakışır
        cakisan = (x[anahtar] == x[anahtar].shift()) & (x.gecerli_bas <= x.gecerli_bit.shift())
        if cakisan.any():
            raise ValueError(f"{ileti}: {_ornek(x[anahtar][cakisan])}")


def _yer(anahtar, deger: pd.Series) -> np.ndarray:
    """`deger`'in `anahtar`'daki yerleri (yoksa −1); kategorik sütunda yalnız kategoriler aranır."""
    # `toplama_opt.olcu._yer`'in kopyası: o modül motoru yükler, sızıntı kilidi içe aktarmaya izin vermez
    if isinstance(deger.dtype, pd.CategoricalDtype):
        return pd.Index(anahtar).get_indexer(deger.cat.categories)[deger.cat.codes.to_numpy()]
    return pd.Index(anahtar).get_indexer(deger)


def _gun_no(tarih) -> np.ndarray:
    return np.asarray(tarih, dtype="datetime64[D]").astype(np.int64)


def _goz_gunu(emir: pd.DataFrame, vardiya: pd.DataFrame) -> np.ndarray:
    """Emir başına, gözü belirleyen gün (modül belgesi)."""
    toplama, tarih = is_gunu(emir, vardiya).to_numpy("datetime64[D]"), emir.tarih.to_numpy("datetime64[D]")
    sinir = np.searchsorted(ARALIK_BASLARI, toplama, side="right") != np.searchsorted(ARALIK_BASLARI, tarih, side="right")
    return np.where(sinir, tarih, toplama)


def uygula(veri, d: pd.DataFrame):
    """`veri`'nin, `toplama_satiri.lokasyon_id`'si `d`'den yazılmış kopyası; `veri` değişmez. `d` denetlenmiş bir
    yerleşimdir (`denetle`). Tablodaki her satırın gözü olmalıdır (`ValueError`)."""
    e, st = veri.tablolar["toplama_emri"], veri.tablolar["toplama_satiri"]
    ei = _yer(e.emir_id, st.emir_id)
    if (ei < 0).any():
        raise ValueError(f"toplama_emri'nde olmayan emir: {_ornek(st.emir_id[ei < 0])}")
    gun = _gun_no(_goz_gunu(e, veri.tablolar["vardiya"]))[ei]

    urunler, goz = pd.Index(d.urun_id.unique()), d.lokasyon_id.astype("category")
    du, su = _yer(urunler, d.urun_id), _yer(urunler, st.urun_id)
    # satırın aralığı: ürünün, satırın gününden sonra başlamayan son aralığı
    anahtar = du * GUN_TAVANI + _gun_no(d.gecerli_bas)
    o = np.argsort(anahtar)
    i = np.searchsorted(anahtar[o], su * GUN_TAVANI + gun, side="right") - 1
    satir = o[np.maximum(i, 0)]
    yok = (su < 0) | (i < 0) | (du[satir] != su) | (gun > _gun_no(d.gecerli_bit)[satir])
    if yok.any():
        raise ValueError(f"yerleşimde gözü olmayan {int(yok.sum())} satır: {_ornek(st.urun_id[yok])}")
    yeni = pd.Categorical.from_codes(goz.cat.codes.to_numpy()[satir], categories=goz.cat.categories)
    if not isinstance(st.lokasyon_id.dtype, pd.CategoricalDtype):
        yeni = np.asarray(yeni, dtype=object)
    return dataclasses.replace(veri, tablolar={**veri.tablolar, "toplama_satiri": st.assign(lokasyon_id=yeni)})

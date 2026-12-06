"""Karar anı kuralı: `t`'de ve sonrasındaki hiçbir satış ya da stok satırı (ne değeri, ne varlığı) beş
fonksiyonun ve `model`'in karar anı girdilerinin (marj, talep oranı) çıktısını değiştirmez. Oyuncak
dünyada `t` ve sonrasını her yönden bozup çıktının birebir aynı kaldığı sınanır. Yalnız `adaylar`ın plan adedi (`siparis` ilk sipariş) tarihten bağımsızdır (spec §4);
bozulmayan tek tablo odur."""

import pandas as pd
import pytest
from oyuncak import T, baglan, tablolar

from rasyonalizasyon import kaynak, model

_PAY = pd.DataFrame({"alt_kategori": ["Kazak", "Mont"], "pay": [0.25, 0.20], "olay_sayisi": [0, 0],
                     "kaynak": ["zincir", "zincir"]})


def _ciktilar(con):
    return {"adaylar": kaynak.adaylar(con, "AW24"),
            "gecmis": kaynak.gecmis(con, T),
            "olaylar": kaynak.stoksuzluk_olaylari(con, T),
            "durumlar": kaynak.grup_durumlari(con, T),
            "satis": kaynak.gunluk_satis(con, T),
            # model'in karar anı girdileri (marj, talep oranı): gecmis'ten, aynı kapıdan
            "marj": model.girdi_kur(con, "AW24", pay=_PAY).marj.reset_index(),
            "oran": model.oran_tablosu(kaynak.gecmis(con, T), ["Kazak", "Mont"])}


def _bozuk(t: dict) -> dict:
    b = {k: v.copy() for k, v in t.items()}
    s, k = b["satis"], b["stok"]
    s_son = s["tarih"] >= T
    s.loc[s_son, "adet"] = s.loc[s_son, "adet"] * 7 + 3          # değer
    s.loc[s_son, "tutar"] = s.loc[s_son, "tutar"] * 9
    b["satis"] = pd.concat([s[~(s_son & (s["urun_id"] == "A2-M"))],     # satır silinir
                            s[s_son].iloc[:5].assign(adet=99)],          # satır eklenir (mükerrer olmayan)
                           ignore_index=True)
    k_son = k["tarih"] >= T
    k.loc[k_son, "adet"] = 0                                     # t'deki ve sonraki fotoğraflar
    b["stok"] = pd.concat([k[~(k_son & (k["magaza_id"] == "M002"))],
                           pd.DataFrame({"tarih": [T + pd.Timedelta(days=7)], "magaza_id": ["M001"],
                                         "urun_id": ["B1-S"], "adet": [50], "stoklu_gun": [7]})
                           .astype(k.dtypes.to_dict())], ignore_index=True)
    v = b["sevkiyat"]
    v["varis_tarihi"] = v["varis_tarihi"].where(v["varis_tarihi"] < T, pd.Timestamp("2099-01-01"))
    yeni = v.iloc[[0]].copy()
    yeni["tarih"] = T + pd.Timedelta(days=1)
    yeni["varis_tarihi"] = T + pd.Timedelta(days=2)
    yeni["adet"] = 500
    b["sevkiyat"] = pd.concat([v, yeni], ignore_index=True)
    return b


def test_karar_anindan_sonrasi_degistirmez():
    t = tablolar()
    bozuk = _bozuk(t)
    assert not t["satis"].equals(bozuk["satis"]) and not t["stok"].equals(bozuk["stok"])
    c0, c1 = baglan(t), baglan(bozuk)
    try:
        a, b = _ciktilar(c0), _ciktilar(c1)
    finally:
        c0.close(), c1.close()
    for ad in a:
        assert len(a[ad]) > 0, ad
        pd.testing.assert_frame_equal(a[ad], b[ad], check_exact=True, obj=ad)
        assert a[ad].to_csv(index=False) == b[ad].to_csv(index=False), ad


def test_t_den_onceki_satir_bozulunca_cikti_degisir():
    """Bozma aracının kendisi duyarlı: `t`'den ÖNCEKİ satış bozulursa geçmiş değişir (testin boş geçmemesi)."""
    t = tablolar()
    b = {k: v.copy() for k, v in t.items()}
    onc = b["satis"]["tarih"] < T
    b["satis"].loc[onc, "adet"] = b["satis"].loc[onc, "adet"] + 1
    c0, c1 = baglan(t), baglan(b)
    try:
        assert not kaynak.gecmis(c0, T).equals(kaynak.gecmis(c1, T))
    finally:
        c0.close(), c1.close()


def test_gecmis_t_sonrasi_siparisi_gormez():
    """Geçmiş option'ların planı `t`'den önce verilmiş siparişlerden gelir; `t` sonrası kayıt sayılmaz."""
    t = tablolar()
    b = {k: v.copy() for k, v in t.items()}
    ek = b["siparis"][b["siparis"]["option_id"] == "B1"].iloc[[0]].copy()
    ek["siparis_id"], ek["siparis_tarihi"], ek["adet"] = "SP-X", T + pd.Timedelta(days=3), 999
    b["siparis"] = pd.concat([b["siparis"], ek], ignore_index=True)
    c0, c1 = baglan(t), baglan(b)
    try:
        assert kaynak.gecmis(c0, T).equals(kaynak.gecmis(c1, T))
    finally:
        c0.close(), c1.close()

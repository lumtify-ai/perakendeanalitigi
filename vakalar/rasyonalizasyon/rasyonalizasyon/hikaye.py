"""Hikâyenin sahnesi ve demonun ölçümü (plan Görev 9; spec §7): yol 0'da `kural`'ın kestiği, `model`'in taşıdığı
option'lar; sahne Banu'nun toplantısında iki option'ı yan yana koyar.

    katki_tablosu(k, sezon)                       SKU başına pencere katkısı (spec §5'in SKU'ya bölünmüşü)
    option_tablosu(lum, kol, kesilen, sezon, …)   kesilen option başına plan, talep, ikame, kalıcı kayıp, katkı farkı
    havuz(tablo)                                  saf: kesilenlerin toplamları ve ikame payı
    adaylar(tablo, n=5)                           saf: dersi taşıyan adaylar, iki yönde sıralı
    sahne_sec(aday)                               saf: sahnenin iki option'ı (iki yönün başı)
    collection_tabani(lum, sezon)                 sezonun Collection talep ÷ plan tabanı (toplam, medyan, çiftler)
    sahne_sezonu(adaylar), sahne_kur(...)         saf: iki yönde adayı olan ilk sezon ve sahnesi
    sahne_adaylari(sezon, n=5, kaynak=None)       gerçek koşulardan aday listesi (yol 0)
    demo_olcumu(kaynak, alt_kategori, sezon)      demo alt kategorisinin kol başına ham ölçümü
    hikaye_kaydi(kaynak=None)                     `cikti/hikaye.json`'un içeriği
    yaz(kaynak=None)                              kaydı yazar (CLI)

    cd vakalar/rasyonalizasyon
    PYTHONIOENCODING=utf-8 .venv/Scripts/python -m rasyonalizasyon.hikaye     # cikti/hikaye.json
    PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py                 # hikaye.json + site demo dosyası

**Ölçüm tarafındadır** (`simulasyon.KOSU_DISI`, `tests/test_sizinti.py` `OLCUM_MODULLERI`): koşuların gizli gerçeğini
(`gercek`) okur. Hiçbir şey koşmaz: koşular `cikti/oyun.json`'daki anahtarlarıyla önbellekten açılır (`Kaynak`), yoksa
`LookupError`. Hiçbir kestirici buna göre ayarlanmaz (Ruling R8): bu modül yalnız seçer ve ölçer.

**Neden `kural`'ın kestikleri** (Ruling R13, R20). Yol 0'da `model` ve `kahin_pay` hiçbir option kesmez, `kahin_talep`
kış sezonunda 1, yaz sezonunda 0 keser; `kural` sezon başına 21 keser. "Kural keser, model taşır" çifti bu yüzden
`kural`'ın her kesimidir (model hiçbirini kesmiyor); `model_tasir` sütunu bunu her satırda sınar.

**Katkı tablosu** (`katki_tablosu`). `olcutler.katki` ile aynı okuma (`_satis_toplami`, `_kalan_adet`): SKU başına
pencere `[bas, bit)` içinde `brut = satış geliri − satılan adet × alış`, oyun sezonunun Collection SKU'larında
`kalan_alis = bit sabahı kalan × alış` (öbürlerinde 0), `katki = brut − kalan_alis`. Toplamı koşunun katkısıdır
(test); alt kategori ya da option toplamı spec §5 ölçütünün o parçaya düşenidir.

**Option tablosu** (`option_tablosu`; `SUTUNLAR`). Kol koşusunun kestiği her option için:

    plan_adet         Lumoda'nın ilk sipariş adedi (plan tahmini, spec §4)
    gercek_talep      Lumoda dünyasında pencere talebi (`hakem.gercek_talep`; karşılanan + karşılanmayan)
    kesilince_talep   kol dünyasında aynı option'ın pencere talebi = ikameyle_gecen + kalici_kayip
                      (`olcutler.kesilen_tablosu`; kesilen option'a markdown uygulanmaz, Ruling R16: talebi düşebilir)
    lumoda_katki      option'ın Lumoda dünyasındaki katkısı (`katki_tablosu`, option toplamı): kesince kaybolan
    grup_option       aynı (alt kategori, fiyat segmenti) grubunun öbür option'ları (bütün line'lar ve sezonlar):
                      Lumoda dünyasında pencerede satışı olan ya da kolun da kestiği option sayısı
    ayni_grupta_kesilen  bunlardan kolun da kestiği (kesilen kardeş); `grup_option − ayni_grupta_kesilen` kesimden
                      sonra grupta kalan option'dır. Kardeşi de kesilen option'ın talebi gidecek yer bulamaz: düşük
                      ikame payı option'ın değil, ortak kesimin sonucudur
    komsu_*           kol dünyasında aynı (alt kategori, fiyat segmenti) grubunun kesilmeyen option'ları (bütün
                      line'lar ve sezonlar; ikame bu gruba gider, spec §2): satışı olan option sayısı, net satış adedi,
                      birim brüt kâr (Σ brut ÷ Σ adet, kuruşa yuvarlı; satış yoksa 0)
    ikame_degeri      ikameyle_gecen × komsu_marj: komşuya geçen talebin getirdiği brüt kâr (yaklaşık)
    katki_farki       ikame_degeri − lumoda_katki: kesmenin bu option'a düşen yaklaşık bedeli (negatif: kaybettirir)
    model_tasir       option `model`'in kestikleri arasında değil

`katki_farki` **option başına bir hesaptır, ölçüm değil**: komşunun ortalama marjını varsayar ve kalan option'ların
birbirini etkilemesini görmez. Rapor bunun toplamını yol 0 kural koşusunun ölçülen katkı farkıyla yan yana basar; o fark
yalnız option hesabını sınar. Manşet MANŞET bölümündeki yol medyanıdır (spec §5, §8), ne bu hesap ne yol 0.

**Collection tabanı** (`collection_tabani`). Oyun sezonunun bütün Collection option'larında (TAM'da 210) Lumoda
dünyasında talep ve plan (`hakem.gercek_talep`, `hakem.ilk_alim`: KÂHİNLER'in ΣD ve Σq'su, `analiz.kahin_mekanizmasi`
ile aynı kaynak): toplamlar, option başına talep ÷ plan medyanı ve (talep, plan) çiftleri (rapor medyanı onlardan yeniden
hesaplar). Talep pencerenin bütün talebidir, plan yalnız ilk siparişse; "talep > plan" hemen her option'da doğrudur,
karşılaştırma bu yüzden Collection medyanıyladır.

**Aday merdiveni** (`adaylar`; İlk Sevkiyat ve Yaşam Eğrisi emsali). Havuz: kolun bütün kesimleri; havuzun ikame payı
`Σ ikameyle_gecen ÷ Σ kesilince_talep` (TEŞHİS'in payı). Ders süzgeci: `model_tasir`, talep ÷ plan > sezonun Collection
medyanı (plana göre kuyrukta, talebi Collection'ın ortasının üstünde) ve `katki_farki < 0` (kesmek kaybettirir). Yön:
ikame payı havuzunkinden büyükse `gecen` (talebinin havuzdan büyük kısmı komşuya geçti), küçükse `kaybolan`; `kaybolan`
adayı ayrıca `ayni_grupta_kesilen == 0` ister (kardeşi kesilmediği hâlde talebi geçmeyen option: ders kesimin değil
komşuluğun). `gecen` tarafında bu koşul yok: kesilen kardeş ikameyi yalnız azaltır, geçen option'ın dersini zayıflatmaz.
Sıra: `gecen` ikame payı azalan, `kaybolan` artan; eşitlikte
talep ÷ plan azalan, sonra option_id. Yön başına en çok `n`.

**Sahne** (`sahne_sec`, `sahne_sezonu`; Ruling R24). İki yönde de adayı olan ilk oyun sezonunun (`OYUN_SEZONLARI`
sırası) iki yönünün başı: biri talebinin havuzdan fazlası komşuya geçen, öbürü kardeşi kesilmediği hâlde talebinin
havuzdan azı geçen option. Ders: kuyruk plana göre zayıf görünür, talepte değildir; ikame kaybın bir
kısmını kurtarır, hepsini değil.

**Demo** (`demo_olcumu`, Ruling R25). `DEMO_KOLLARI` × iki sezon, sahnenin `kaybolan` option'ının alt kategorisinde: kolun
o alt kategoride kestiği option'lar, onların plan adedi, kol dünyasındaki talebi, ikameyle geçen ve kalıcı kayıp; alt
kategorinin katkısı (`katki_tablosu`, alt kategori toplamı: bütün line'lar ve sezonlar, ikame alt kategori içinde
kaldığı için komşuya geçen satış da içinde) kolun ve Lumoda'nın dünyasında. Kartlar `rapor.demo_kartlari`'nda basılan
değerlerden kurulur (`senaryolar.py`); bu modül yalnız ham ölçümü yazar.

**Kayıt** (`hikaye_kaydi`): `kod` (bu modülün, `olcutler`'in ve `hakem`'in özeti), `lumoda_anahtar` (Ruling R21),
`kosu_anahtarlari` (okunan her koşunun oyun.json anahtarı); rapor üçünü de denetler, eski kayıt `Eksik`.
"""

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from allocation import motor
from allocation import oyun as al_oyun

from rasyonalizasyon import hakem, olcutler, sabitler, simulasyon

CIKTI = simulasyon.PAKET_KOKU.parent / "cikti"
LUMODA = "lumoda"
KURAL, MODEL = "kural", "model"
DEMO_KOLLARI = (LUMODA, KURAL, MODEL, "kahin_talep", "kahin_pay")
ADAY_SAYISI = 5
SURUM = 1

SUTUNLAR = ["option_id", "ad", "alt_kategori", "fiyat_segmenti", "plan_adet", "gercek_talep", "kesilince_talep",
            "ikameyle_gecen", "kalici_kayip", "lumoda_katki", "grup_option", "ayni_grupta_kesilen", "komsu_option", "komsu_adet", "komsu_marj",
            "ikame_degeri", "katki_farki", "model_tasir"]
# plan Görev 9'un sütunları önce; sonra yön, sıra ve hesabın parçaları
ADAY_SUTUNLARI = ["option_id", "ad", "alt_kategori", "plan_adet", "gercek_talep", "ikameyle_gecen", "kalici_kayip",
                  "katki_farki", "yon", "sira", "fiyat_segmenti", "kesilince_talep", "ikame_payi", "talep_plan",
                  "lumoda_katki", "grup_option", "ayni_grupta_kesilen", "komsu_option", "komsu_adet", "komsu_marj", "ikame_degeri", "model_tasir"]
YONLER = ("gecen", "kaybolan")
_TAM = ("plan_adet", "gercek_talep", "kesilince_talep", "ikameyle_gecen", "kalici_kayip", "grup_option",
        "ayni_grupta_kesilen", "komsu_option", "komsu_adet")


# ---------------------------------------------------------------------------
# Kaynak: oyun.json ve önbellekteki koşular (koşmaz)
# ---------------------------------------------------------------------------


def kosu_ac(dizin: Path, anahtar: str) -> motor.KosuKaydi:
    """Önbellekteki koşunun tembel kaydı; anahtarı tutmuyorsa ya da yoksa `LookupError`. Hiçbir şey koşmaz, silmez."""
    meta_yolu = Path(dizin) / "meta.json"
    try:
        meta = json.loads(meta_yolu.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise LookupError(f"koşu önbellekte yok: {dizin}") from None
    if meta.get("anahtar") != anahtar:
        raise LookupError(f"koşunun anahtarı oyun.json'dakiyle aynı değil: {dizin}")
    return motor.KosuKaydi(dizin=Path(dizin), meta=meta, kayitlar={})


@dataclass
class Kaynak:
    """Yol 0 koşuları, `oyun.json`'daki kayıtlarıyla (anahtar ve kesilenler) önbellekten. Hiç kesmeyen kolun koşusu
    yolun Lumoda koşusudur (`oyun` modül notu)."""

    cikti: Path = CIKTI
    onbellek: Path = simulasyon.KOSU_DIZINI
    oyun: dict = field(default=None)
    _acik: dict = field(default_factory=dict, repr=False)

    def __post_init__(self):
        if self.oyun is None:
            yol = Path(self.cikti) / "oyun.json"
            if not yol.is_file():
                raise LookupError(f"{yol} yok: önce python -m rasyonalizasyon.oyun izgara … --olc")
            self.oyun = json.loads(yol.read_text(encoding="utf-8"))

    def kayit(self, ad: str) -> dict:
        e = (self.oyun.get("kosular") or {}).get(ad)
        if e is None:
            raise LookupError(f"oyun.json'da {ad} yok")
        return e

    def ad(self, kol: str, sezon: str | None) -> str:
        return LUMODA if kol == LUMODA else f"{kol}_{sezon}"

    def kesilen(self, kol: str, sezon: str) -> list[str]:
        return [] if kol == LUMODA else sorted(map(str, self.kayit(self.ad(kol, sezon))["kesilen"]))

    def anahtar(self, kol: str, sezon: str | None) -> str:
        return self.kayit(self.ad(kol, sezon))["anahtar"]

    def kosu(self, kol: str, sezon: str | None = None):
        ad = self.ad(kol, sezon)
        if ad not in self._acik:
            e = self.kayit(ad)
            if kol != LUMODA and (e.get("lumoda_ile_ayni") or e["anahtar"] == self.kayit(LUMODA)["anahtar"]):
                self._acik[ad] = self.kosu(LUMODA)
            else:
                self._acik[ad] = kosu_ac(Path(self.onbellek) / f"{ad}_{e['anahtar'][:20]}", e["anahtar"])
        return self._acik[ad]


# ---------------------------------------------------------------------------
# Ölçüm
# ---------------------------------------------------------------------------


def katki_tablosu(k, sezon: str) -> pd.DataFrame:
    """SKU başına pencere katkısı (modül notu); toplamı `olcutler.katki(k, sezon)["katki"]`."""
    u = hakem.urun_tablosu(k)
    kap = hakem.kapsam(u, sezon)
    bas, bit = hakem.pencere(k, sezon, u)
    s = olcutler._satis_toplami(k, bas, bit)
    disari = sorted(set(s["urun_id"].astype(str)) - set(u["urun_id"]))
    if disari:
        raise ValueError(f"satışta urun tablosunda olmayan SKU: {disari[:5]}")
    t = u[["urun_id", "option_id", "line", "sezon_kodu", "alt_kategori", "fiyat_segmenti", "alis_fiyati"]].copy()
    s = s.assign(urun_id=s["urun_id"].astype(str)).set_index("urun_id")
    t["adet"] = t["urun_id"].map(s["adet"]).fillna(0).astype(np.int64)
    t["tutar"] = t["urun_id"].map(s["tutar"]).fillna(0.0).astype(float)
    t["brut"] = t["tutar"] - t["adet"].astype(float) * t["alis_fiyati"]
    kalan = olcutler._kalan_adet(k, kap["urun_id"], bit)
    t["kalan_adet"] = t["urun_id"].map(kalan).fillna(0).astype(np.int64)
    t["kalan_alis"] = t["kalan_adet"].astype(float) * t["alis_fiyati"]
    t["katki"] = t["brut"] - t["kalan_alis"]
    return t.reset_index(drop=True)


def _adlar(k) -> pd.Series:
    """option_id → okunur ad (`model_adi renk`; tabloda yoksa option_id)."""
    u = k.tablo("urun")
    o = u["option_id"].astype(str)
    if {"model_adi", "renk", "alt_kategori"} <= set(u.columns):
        # üreteç model adına alt kategoriyi ekler ("Geniş Kemer Kemer"): sondaki tekrar atılır
        model = [m[: -len(a)].rstrip() if m.endswith(" " + a) and m[: -len(a)].rstrip().endswith(a) else m
                 for m, a in zip(u["model_adi"].astype(str), u["alt_kategori"].astype(str))]
        ad = pd.Series(model, index=u.index) + " " + u["renk"].astype(str)
    else:
        ad = o
    return pd.Series(ad.to_numpy(), index=o.to_numpy()).groupby(level=0).first()


def option_tablosu(lum, kol, kesilen, sezon: str, *, model_kesilen=(), lum_kt: pd.DataFrame | None = None,
                   kol_kt: pd.DataFrame | None = None) -> pd.DataFrame:
    """Kol koşusunun kestiği option başına ölçüm (modül notu; `SUTUNLAR`). `lum_kt`, `kol_kt`: önceden hesaplanmış
    `katki_tablosu`."""
    u = hakem.urun_tablosu(lum)
    kap = hakem.kapsam(u, sezon)
    kes = olcutler._kesilen_kapsam(kesilen, kap)
    oi = kap.drop_duplicates("option_id").set_index("option_id")
    lum_kt = katki_tablosu(lum, sezon) if lum_kt is None else lum_kt
    kol_kt = katki_tablosu(kol, sezon) if kol_kt is None else kol_kt
    kt = olcutler.kesilen_tablosu(kol, kes, sezon).set_index("option_id")
    plan = hakem.ilk_alim(lum, sezon)
    talep = hakem.gercek_talep(lum, sezon)
    lk = lum_kt.groupby("option_id")["katki"].sum()
    komsu = kol_kt[~kol_kt["option_id"].isin(kes)]
    opt = komsu.groupby(["alt_kategori", "fiyat_segmenti", "option_id"])[["adet", "brut"]].sum().reset_index()
    grup = opt.groupby(["alt_kategori", "fiyat_segmenti"]).agg(
        komsu_option=("adet", lambda x: int((x > 0).sum())), komsu_adet=("adet", "sum"), brut=("brut", "sum"))
    lum_opt = lum_kt.groupby(["alt_kategori", "fiyat_segmenti", "option_id"])["adet"].sum().reset_index()
    satan = lum_opt[lum_opt["adet"] > 0]
    grup_uye = {g: set(x["option_id"]) for g, x in satan.groupby(["alt_kategori", "fiyat_segmenti"])}
    kes_grup = {}
    for o in kes:
        kes_grup.setdefault((str(oi.at[o, "alt_kategori"]), str(oi.at[o, "fiyat_segmenti"])), set()).add(o)
    adlar = _adlar(lum)
    satir = []
    for o in kes:
        ak, seg = str(oi.at[o, "alt_kategori"]), str(oi.at[o, "fiyat_segmenti"])
        g = grup.loc[(ak, seg)] if (ak, seg) in grup.index else None
        komsu_adet = int(g["komsu_adet"]) if g is not None else 0
        marj = round(float(g["brut"]) / komsu_adet, 2) if komsu_adet > 0 else 0.0
        gecen = int(kt.at[o, "ikameye_giden"])
        ikame = gecen * marj
        lkatki = float(lk.get(o, 0.0))
        kardes = kes_grup[(ak, seg)] - {o}
        grup_n = len((grup_uye.get((ak, seg), set()) | kardes) - {o})
        satir.append({
            "option_id": o, "ad": str(adlar.get(o, o)), "alt_kategori": ak, "fiyat_segmenti": seg,
            "plan_adet": int(plan.get(o, 0)), "gercek_talep": int(talep.get(o, 0)),
            "kesilince_talep": int(kt.at[o, "talep"]), "ikameyle_gecen": gecen,
            "kalici_kayip": int(kt.at[o, "kalici_kayip"]), "lumoda_katki": lkatki,
            "grup_option": grup_n, "ayni_grupta_kesilen": len(kardes), "komsu_option": int(g["komsu_option"]) if g is not None else 0, "komsu_adet": komsu_adet,
            "komsu_marj": marj, "ikame_degeri": ikame, "katki_farki": ikame - lkatki,
            "model_tasir": o not in set(map(str, model_kesilen))})
    return pd.DataFrame(satir, columns=SUTUNLAR)


# ---------------------------------------------------------------------------
# Seçim (saf)
# ---------------------------------------------------------------------------


def _pay(gecen, talep) -> float:
    return float(gecen) / float(talep) if talep else 0.0


def havuz(tablo: pd.DataFrame, medyan: float = 1.0) -> dict:
    """Kolun bütün kesimlerinin toplamları (TEŞHİS'le aynı nicelikler) ve ikame payı (modül notu)."""
    ders = _ders_maskesi(tablo, medyan)
    t = {c: int(tablo[c].sum()) for c in ("plan_adet", "gercek_talep", "kesilince_talep", "ikameyle_gecen",
                                          "kalici_kayip")}
    return {"kesilen": len(tablo), "model_tasidi": int(tablo["model_tasir"].sum()), "ders_tasiyan": int(ders.sum()),
            **t, "ikame_payi": _pay(t["ikameyle_gecen"], t["kesilince_talep"]),
            "katki_farki": float(tablo["katki_farki"].sum())}


def _ders_maskesi(tablo: pd.DataFrame, medyan: float = 1.0) -> pd.Series:
    """model taşır ∧ talep ÷ plan > `medyan` (Collection medyanı; 1: talep > plan) ∧ katkı farkı < 0."""
    return (tablo["model_tasir"].astype(bool) & (tablo["plan_adet"] > 0)
            & (tablo["gercek_talep"] > medyan * tablo["plan_adet"]) & (tablo["katki_farki"] < 0))


def adaylar(tablo: pd.DataFrame, n: int = ADAY_SAYISI, medyan: float = 1.0) -> pd.DataFrame:
    """Dersi taşıyan adaylar, iki yönde sıralı, yön başına en çok `n` (modül notu; `ADAY_SUTUNLARI`). `medyan`:
    sezonun Collection talep ÷ plan medyanı (`collection_tabani`)."""
    pay_h = havuz(tablo)["ikame_payi"]
    t = tablo[_ders_maskesi(tablo, medyan)].copy()
    t["ikame_payi"] = [_pay(g, d) for g, d in zip(t["ikameyle_gecen"], t["kesilince_talep"])]
    t["talep_plan"] = t["gercek_talep"] / t["plan_adet"].where(t["plan_adet"] > 0)
    parca = []
    yonler = (("gecen", t["ikame_payi"] > pay_h, False),
              ("kaybolan", (t["ikame_payi"] < pay_h) & (t["ayni_grupta_kesilen"] == 0), True))
    for yon, maske, artan in yonler:
        p = t[maske].sort_values(["ikame_payi", "talep_plan", "option_id"], ascending=[artan, False, True]).head(n)
        parca.append(p.assign(yon=yon, sira=np.arange(1, len(p) + 1)))
    return pd.concat(parca, ignore_index=True)[ADAY_SUTUNLARI]


def sahne_sec(aday: pd.DataFrame) -> tuple[dict, dict]:
    """(gecen, kaybolan): iki yönün başı (Ruling R24). Bir yön boşsa `ValueError`."""
    sonuc = []
    for yon in YONLER:
        p = aday[aday["yon"] == yon]
        if p.empty:
            raise ValueError(f"sahne kurulamıyor: {yon} yönünde aday yok")
        sonuc.append(_satir_dict(p.sort_values("sira").iloc[0]))
    return sonuc[0], sonuc[1]


def sahne_sezonu(adaylar_: dict, sezonlar=sabitler.OYUN_SEZONLARI) -> str:
    """İki yönde de adayı olan ilk sezon (Ruling R24); yoksa `ValueError`."""
    for z in sezonlar:
        a = adaylar_.get(z)
        if a is not None and all((a["yon"] == y).any() for y in YONLER):
            return z
    raise ValueError("sahne kurulamıyor: hiçbir sezonda iki yönde aday yok")


def collection_tabani(lum, sezon: str) -> dict:
    """Sezonun bütün Collection option'larında Lumoda dünyasında talep ve plan (modül notu, "Collection tabanı")."""
    D = hakem.gercek_talep(lum, sezon)
    q = hakem.ilk_alim(lum, sezon).reindex(D.index)
    if q.isna().any() or (q <= 0).any():
        raise ValueError(f"{sezon}: planı olmayan Collection option'ı var")
    return {"n": int(len(D)), "toplam_talep": int(D.sum()), "toplam_plan": int(q.sum()),
            "medyan_oran": float((D / q).median()),
            "ciftler": [[int(d), int(p)] for d, p in zip(D.to_numpy(), q.to_numpy())]}


def _satir_dict(r: pd.Series) -> dict:
    d = {}
    for c, x in r.items():
        if c in _TAM or c == "sira":
            d[c] = int(x)
        elif c == "model_tasir":
            d[c] = bool(x)
        elif isinstance(x, (float, np.floating)):
            d[c] = float(x)
        else:
            d[c] = x.item() if isinstance(x, np.generic) else x
    return d


# ---------------------------------------------------------------------------
# Gerçek koşulardan
# ---------------------------------------------------------------------------


class _Olcum:
    """Bir kaynağın katkı tabloları ve option tabloları (sezon × kol başına bir kez)."""

    def __init__(self, kaynak: Kaynak):
        self.k = kaynak
        self._kt: dict = {}
        self._ot: dict = {}
        self._tb: dict = {}

    def taban(self, sezon: str) -> dict:
        if sezon not in self._tb:
            self._tb[sezon] = collection_tabani(self.k.kosu(LUMODA), sezon)
        return self._tb[sezon]

    def kt(self, kol: str, sezon: str) -> pd.DataFrame:
        a = self.k.anahtar(kol, sezon if kol != LUMODA else None)
        if (a, sezon) not in self._kt:
            self._kt[(a, sezon)] = katki_tablosu(self.k.kosu(kol, sezon), sezon)
        return self._kt[(a, sezon)]

    def ot(self, sezon: str) -> pd.DataFrame:
        if sezon not in self._ot:
            self._ot[sezon] = option_tablosu(
                self.k.kosu(LUMODA), self.k.kosu(KURAL, sezon), self.k.kesilen(KURAL, sezon), sezon,
                model_kesilen=self.k.kesilen(MODEL, sezon), lum_kt=self.kt(LUMODA, sezon),
                kol_kt=self.kt(KURAL, sezon))
        return self._ot[sezon]


def sahne_adaylari(sezon: str, n: int = ADAY_SAYISI, kaynak: Kaynak | None = None) -> pd.DataFrame:
    """Yol 0'da `kural`'ın kestiği, `model`'in taşıdığı option'lardan dersi taşıyan adaylar (modül notu)."""
    o = _Olcum(Kaynak() if kaynak is None else kaynak)
    return adaylar(o.ot(sezon), n, o.taban(sezon)["medyan_oran"])


def demo_olcumu(olcum: _Olcum, alt_kategori: str, sezon: str) -> dict:
    """Demo alt kategorisinin `DEMO_KOLLARI` başına ham ölçümü (modül notu)."""
    k = olcum.k
    lum = k.kosu(LUMODA)
    kap = hakem.kapsam(hakem.urun_tablosu(lum), sezon)
    optionlar = sorted(kap.loc[kap["alt_kategori"] == alt_kategori, "option_id"].unique())
    if not optionlar:
        raise ValueError(f"{sezon}'de {alt_kategori} Collection option'ı yok")
    plan = hakem.ilk_alim(lum, sezon)
    alt_lum = float(olcum.kt(LUMODA, sezon).query("alt_kategori == @alt_kategori")["katki"].sum())
    kollar = {}
    for kol in DEMO_KOLLARI:
        kes = sorted(set(k.kesilen(kol, sezon)) & set(optionlar))
        x = {"kesilen": kes, "kesilen_plan_adet": int(plan.reindex(kes).sum()), "kesilen_talep": 0,
             "ikameyle_gecen": 0, "kalici_kayip": 0}
        if kes:
            kt = olcutler.kesilen_tablosu(k.kosu(kol, sezon), kes, sezon)
            x.update(kesilen_talep=int(kt["talep"].sum()), ikameyle_gecen=int(kt["ikameye_giden"].sum()),
                     kalici_kayip=int(kt["kalici_kayip"].sum()))
        x["alt_katki"] = (alt_lum if kol == LUMODA else
                          float(olcum.kt(kol, sezon).query("alt_kategori == @alt_kategori")["katki"].sum()))
        kollar[kol] = x
    return {"optionlar": optionlar, "alt_katki_lumoda": alt_lum, "kollar": kollar}


def kod_ozeti() -> str:
    """Hikâyeyi belirleyen kodun özeti (LF): bu modül, `olcutler`, `hakem`, `SURUM`."""
    h = hashlib.sha256()
    for m in (sys.modules[__name__], olcutler, hakem):
        y = Path(m.__file__)
        h.update(y.name.encode() + b"\0" + y.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    h.update(str(SURUM).encode())
    return h.hexdigest()


def sahne_kur(tablolar: dict, tabanlar: dict, n: int = ADAY_SAYISI) -> tuple[str, dict, dict]:
    """Saf: (sezon, gecen, kaybolan) (Ruling R24)."""
    a = {z: adaylar(t, n, tabanlar[z]["medyan_oran"]) for z, t in tablolar.items()}
    z = sahne_sezonu(a, [x for x in sabitler.OYUN_SEZONLARI if x in a])
    return (z, *sahne_sec(a[z]))


def kayit(*, kod: str, lumoda_anahtar: str, kosu_anahtarlari: dict, tablolar: dict, tabanlar: dict, olculen: dict,
          demo: dict, n: int = ADAY_SAYISI) -> dict:
    """Saf: `hikaye.json`'un içeriği. `tablolar[sezon]` = `option_tablosu` (kural), `tabanlar[sezon]` =
    `collection_tabani`, `olculen[sezon]` = yol 0 kural koşusunun ölçülen katkı farkı, `demo` = {alt_kategori,
    sezonlar: {sezon: demo_olcumu}}."""
    ad = {}
    for z, t in tablolar.items():
        m = tabanlar[z]["medyan_oran"]
        a = adaylar(t, n, m)
        ad[z] = {"havuz": havuz(t, m), "collection": tabanlar[z], "olculen_katki_farki": float(olculen[z]),
                 "satirlar": [_satir_dict(r) for _, r in a.iterrows()]}
    z, gecen, kaybolan = sahne_kur(tablolar, tabanlar, n)
    return {"kod": kod, "lumoda_anahtar": lumoda_anahtar, "kosu_anahtarlari": dict(sorted(kosu_anahtarlari.items())),
            "sahne": {"sezon": z, "gecen": gecen, "kaybolan": kaybolan}, "adaylar": ad, "demo": demo}


def hikaye_kaydi(kaynak: Kaynak | None = None, sezonlar=sabitler.OYUN_SEZONLARI, n: int = ADAY_SAYISI) -> dict:
    """Gerçek koşulardan `hikaye.json`'un içeriği (yol 0; modül notu)."""
    k = Kaynak() if kaynak is None else kaynak
    olcum = _Olcum(k)
    tablolar = {z: olcum.ot(z) for z in sezonlar}
    tabanlar = {z: olcum.taban(z) for z in sezonlar}
    _, _, kaybolan = sahne_kur(tablolar, tabanlar, n)
    alt = kaybolan["alt_kategori"]
    demo = {"alt_kategori": alt, "kollar": list(DEMO_KOLLARI),
            "sezonlar": {z: demo_olcumu(olcum, alt, z) for z in sezonlar}}
    adlar = {LUMODA} | {k.ad(kol, z) for z in sezonlar for kol in (KURAL, MODEL, *DEMO_KOLLARI) if kol != LUMODA}
    return kayit(kod=kod_ozeti(), lumoda_anahtar=k.anahtar(LUMODA, None),
                 kosu_anahtarlari={a: k.kayit(a)["anahtar"] for a in adlar}, tablolar=tablolar, tabanlar=tabanlar,
                 olculen={z: k.kayit(k.ad(KURAL, z))["katki_fark"] for z in sezonlar}, demo=demo, n=n)


def yaz(kaynak: Kaynak | None = None, yol: Path | None = None) -> Path:
    k = Kaynak() if kaynak is None else kaynak
    yol = Path(k.cikti) / "hikaye.json" if yol is None else Path(yol)
    al_oyun.json_yaz(yol, hikaye_kaydi(k))
    return yol


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    argparse.ArgumentParser(prog="python -m rasyonalizasyon.hikaye", description=__doc__.splitlines()[0]).parse_args(argv)
    print(f"yazıldı: {yaz()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

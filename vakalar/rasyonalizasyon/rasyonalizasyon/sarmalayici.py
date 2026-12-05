"""Kesme sarmalayıcısı (spec §2, §6): kesilen option'a hiçbir yuva mal göndermez.

Kesilen option çeşitte kalır ama hiç mal almaz: ilk alımı 0'dır (`dunya_kur(ilk_alim_carpani=…)`,
çarpan 0) ve bu sarmalayıcı her yuvanın kararından onun SKU'larını düşer. Böylece ilk alımı 0 olan
option'a depodan da, başka mağazadan da, RPT siparişiyle de mal gelmez; talebi karşılanmaz ve motorun
kendi ikame adımı payını grubun stoklu option'larına geçirir.

`Kesme(temel, kesilen)` herhangi bir v4 politikasını sarar: `temel`'i aynen çağırır, çıktısının
türüne göre kesilen option'ları düşer (v4 `perakende_veri.v4.politika` arayüzü):

    [M] dizi, (g, o)           ilk_dagitim: kesilen `o` için sıfır dizisi
    [C] dizi, (g,)             replenishment: kesilen option'ların hücrelerinde 0
    {option: adet | dizi}      rpt: kesilen option'ların anahtarları düşer
    Transferler                acilis, kapanis, elle_transfer, outlet_akisi: kesilen
                               option'ların SKU'larının satırları düşer
    [O, 3] dizi                markdown: değişmez (mal hareket ettirmez)

`paket_secimi(g, o)` de [M] dizi döndürür ama mal hareket ettirmez (paket sayısını `ilk_dagitim`
verir); sarılmaz (`simulasyon.KESME_YUVALARI`). Kesilmeyen option'ların kararı değişmez; boş küme
çıktıyı hiç değiştirmez (aynı nesne döner). Bilinmeyen çıktı türü `TypeError`.

Geri kalanı (`gecmis_gerekir`, `baglan`, `kayit_tablosu`, …) `temel`'e devreder. `parametreler()`
kesilen kümeyi taşır (`allocation.motor.politika_kimligi` onu ve `temel`'in kimliğini okur).

Karar modülü değildir ama `perakende_veri`'yi içe aktarmaz: `Transferler`'i çıktının kendi sınıfıyla
yeniden kurar (dataclass `replace`).
"""

import dataclasses

import numpy as np


class Kesme:
    """Bir v4 politikasını kesilen option'ları düşecek biçimde sarar (modül notu)."""

    def __init__(self, temel, kesilen):
        self.temel = temel
        self.kesilen = frozenset(int(o) for o in kesilen)
        self._dizi = np.array(sorted(self.kesilen), dtype=np.int64)
        self._maskeler: dict[int, tuple[object, np.ndarray, np.ndarray]] = {}

    def __getattr__(self, ad):
        # Yalnız tanımlı olmayan öznitelikler buraya düşer; `temel` henüz yoksa (kopyalama,
        # pickle) özyinelemeye girmez.
        if ad.startswith("__") or ad in ("temel", "kesilen", "_dizi", "_maskeler"):
            raise AttributeError(ad)
        return getattr(self.temel, ad)

    def parametreler(self) -> dict:
        return {"kesilen": self._dizi.tolist()}

    def _maske(self, w) -> tuple[np.ndarray, np.ndarray]:
        """(hücre maskesi [C], SKU maskesi [S]): kesilen option'ınki True (dünya başına bir kez)."""
        k = self._maskeler.get(id(w))
        if k is None or k[0] is not w:
            hucre = np.isin(np.asarray(w.hucre_option), self._dizi)
            sku = np.isin(np.asarray(w.sku_option), self._dizi)
            k = (w, hucre, sku)
            self._maskeler = {id(w): k}
        return k[1], k[2]

    def __call__(self, g, *args):
        cikti = self.temel(g, *args)
        if not self.kesilen:
            return cikti
        if isinstance(cikti, dict):
            return {o: v for o, v in cikti.items() if int(o) not in self.kesilen}
        if dataclasses.is_dataclass(cikti) and not isinstance(cikti, type):
            sku = np.asarray(cikti.sku, dtype=np.int64)
            if sku.size == 0:
                return cikti
            tut = ~self._maske(g.dunya)[1][sku]
            if tut.all():
                return cikti
            return dataclasses.replace(cikti, **{f.name: np.asarray(getattr(cikti, f.name))[tut]
                                                for f in dataclasses.fields(cikti)})
        if isinstance(cikti, np.ndarray) or np.ndim(cikti) > 0:
            a = np.asarray(cikti)
            if a.ndim == 2:                                   # markdown [O, 3]
                return cikti
            if a.ndim == 1 and len(args) == 1 and np.ndim(args[0]) == 0:   # ilk_dagitim (g, o)
                return np.zeros_like(a) if int(args[0]) in self.kesilen else cikti
            if a.ndim == 1 and not args:                      # replenishment [C]
                hucre = self._maske(g.dunya)[0]
                if a.shape != hucre.shape:
                    raise TypeError(f"Kesme: [C] bekleniyordu, {a.shape}")
                if not a[hucre].any():
                    return cikti
                return np.where(hucre, 0, a).astype(a.dtype, copy=False)
        raise TypeError(f"Kesme: tanınmayan politika çıktısı {type(cikti).__name__} "
                        f"(argümanlar {len(args)})")

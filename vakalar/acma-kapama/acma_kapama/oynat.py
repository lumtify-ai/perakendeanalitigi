"""Lumoda'nın kararlarını kaydedip kollarda yeniden oynatmak: "aynı mal, aynı indirim".

Taban koşuda RPT, markdown ve elle transfer `Kaydeden` ile kaydedilir; kol koşularında `Oynatan` aynı günün aynı
kararını verir. Kayıtta olmayan günde (motor yuvayı tabanda da çağırmadıysa olamaz) hata verir.
"""

import copy


class Kaydeden:
    def __init__(self, temel):
        self.temel = temel
        self.kayit: dict[int, object] = {}

    def __call__(self, g):
        cikti = self.temel(g)
        self.kayit[int(g.gun)] = copy.deepcopy(cikti)
        return cikti


class Oynatan:
    def __init__(self, kayit: dict):
        self.kayit = kayit

    def __call__(self, g):
        if int(g.gun) not in self.kayit:
            raise KeyError(f"gün {g.gun}: tabanda kayıtlı karar yok")
        return copy.deepcopy(self.kayit[int(g.gun)])

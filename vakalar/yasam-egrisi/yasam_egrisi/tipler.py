"""Eğri kollarına geçen yayımlanan değer tipleri. Bilerek hafif: yalnız pandas ve `markdown.ogrenme`
(kendi AST kilidi var) içe aktarılır; `markdown.oyun`, motor ve `perakende_veri` bu modülle gelmez
(`tests/test_tipler.py` taze yorumlayıcıda import grafiğini sınar)."""

from dataclasses import dataclass
from datetime import date

import pandas as pd
from markdown import ogrenme


@dataclass(frozen=True, eq=False)
class Kayit:
    """Bir (yol, test sezonu) için eğri kollarının ortak girdisi. Değişmez kabul edilir.

    `kayit`: `ogrenme.yasam_kayitlari` çıktısı (hücre × lansmandan hafta; yalnız stoklu gün, karakter
    bölünmüş: `A` düzeltilmiş satış, `N` stoklu gün) ve `hucre` anahtarının açılmış hâli `magaza_id`,
    `urun_id`. `ham`: E0 için aynı hücre × hafta; stoklu/stoksuz ayrımı ve karakter bölmesi yok: `A` ham
    brüt satış adedi, `N` o haftada hücrenin (stoksuz dahil) gün sayısı."""

    yol: int
    sezon: str
    bitis: date
    sezonlar: tuple
    ogrenilen: ogrenme.Ogrenilen
    kayit: pd.DataFrame
    ham: pd.DataFrame

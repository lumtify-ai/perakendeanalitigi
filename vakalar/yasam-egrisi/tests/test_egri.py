"""Eğri kolları (`egri.py`): oyuncak dünyada bilinen eğriyi geri kazanma, sansür ve ikame.

**Oyuncak dünya.** Gerçek motorun yaşam eğrisi `(h+1)^a · exp(−h/τ)`
(`veri/src/perakende_veri/v4/talep.py: yasam_egrisi`; `a = YASAM_A = 1`, `τ = YASAM_TAU_HAFTA = 4`).
Kayıt tablosu burada o eğriden **tersine** kurulur: hücrenin o haftaki düzeltilmiş günlük hızı
`taban(ürün) × eğri(hafta, dalga)`dır, yani doğru cevabı biliyoruz ve kolların onu geri kazanıp
kazanmadığını ölçebiliyoruz (iki dalganın τ'su ayrı: dalgaları karıştıran bir kol düşer).
`taban` yalnız **ürüne**, maruziyet yalnız **mağazaya** bağlıdır:
tasarım dengeli olduğu için haftanın içinde maruziyetle hız arasında sahte ilişki yoktur
(ikame yokken E2b'nin maruziyet katsayısı tam 0 çıkar).

Eşikler gerçeğindir (`MARUZIYET_ESIGI = YASAM_ESIGI = 200` eşleşmiş stoklu hücre-gün), bu yüzden
oyuncak dünya küçük değil: hücre sayıları eşiği geçecek (ya da kasten geçmeyecek) kadar seçildi;
hesap yorumlarda.
"""

import dataclasses
import logging
from datetime import date

import numpy as np
import pandas as pd
import pytest
from markdown import ogrenme

from yasam_egrisi import egri, maruziyet, sabitler
from yasam_egrisi.tipler import Kayit

A_SEKIL, TAU = 1.0, 4.0        # veri v4 sabitleri: YASAM_A, YASAM_TAU_HAFTA
TAU_DALGA1 = 2.5               # 1. dalganın τ'su ayrıdır: kollar dalgaları karıştırırsa test düşer
HAFTA = 14                     # oyuncak dünyada öğrenilen hafta sayısı
MAGAZA, URUN = 20, 8           # alt kategori başına 160 hücre (dalga başına 80 → 560 hücre-gün)
MARUZ_SIFIR = 8                # ilk bu kadar mağazanın kardeşleri hiç tükenmez (maruziyet 0)
RAMPA = 8.0                    # maruziyet rampası: w / RAMPA, en çok 1
AKIS = 1.2                     # ikame akışının büyüklüğü (günlük adet, maruziyet 1'de)
STOKSUZ_HAFTA = 6              # sansür testinde hızlı satan hücreler bu haftadan sonra tükenir
AKIS_SEKILLERI = ("dogrusal", "kokulu", "sabitli")      # akışın maruziyete bağlı biçimi (`akis_ek`)
SABIT_PAY = 0.5                # "sabitli" akışın maruziyetten bağımsız payı

# Kayıt ve ham tablonun sütunları (`ogrenme.yasam_kayitlari` + `kayit.HAM_SUTUNLARI`).
KAYIT_SUTUNLARI = ["hucre", "magaza_id", "urun_id", "hafta", "A", "N", "dalga", "alt_kategori",
                   "ust_kategori"]

# alt kategori -> üst kategori. "Esarp" bilerek küçüktür (eşiğin altında) ve üst kategorisinde
# yalnızdır: yedek zincir alt kategori -> üst kategori -> line'ın son basamağına kadar iner.
ALT_UST = {"Kazak": "Ust Giyim", "Mont": "Ust Giyim", "Esarp": "Aksesuar"}
KUCUK = "Esarp"
KUCUK_MAGAZA = 3               # 3 hücre × 7 = 21 eşleşmiş hücre-gün: eşiğin (200) çok altında


def dogru_egri(hafta: int = HAFTA, dalga: int = 0, a: float = A_SEKIL) -> np.ndarray:
    """Oyuncak dünyanın gerçek eğrisi, I(0) = 1'e ölçekli (dalgaya göre ayrı τ)."""
    h = np.arange(hafta, dtype=float)
    e = (h + 1.0) ** a * np.exp(-h / (TAU if dalga == 0 else TAU_DALGA1))
    return e / e[0]


def maruz(magaza: int, hafta: int, n_magaza: int = MAGAZA, sifir: int = MARUZ_SIFIR,
          taban: float = 0.0) -> float:
    """Oyuncak maruziyet: ilk `sifir` mağazada `taban`, ötekilerde taban + ölçek, hepsi × rampa.

    `taban > 0` gerçek verinin koşulunu kurar: **hiçbir** hücre temiz değildir, yani E2a'nın en alt
    dilimi de akış taşır. Katmanlı bağ o dünyada yanlı kalır, maruziyet 0'a uzatan bağ kalmaz."""
    olcek = 0.0 if magaza < sifir else 0.4 + 0.6 * (magaza - sifir) / max(n_magaza - sifir - 1, 1)
    return (taban + olcek) * min(1.0, hafta / RAMPA)


def _hucreler(n_magaza: int, n_urun: int) -> pd.DataFrame:
    """Oyuncak hücreler: `taban` yalnız üründen, `magaza` sırası yalnız maruziyetten sorumlu."""
    satirlar = []
    for alt, ust in ALT_UST.items():
        nm, nu = (KUCUK_MAGAZA, 1) if alt == KUCUK else (n_magaza, n_urun)
        for m in range(nm):
            for u in range(nu):
                satirlar.append({"magaza_id": f"M{m:02d}", "urun_id": f"{alt}-{u}",
                                 "alt_kategori": alt, "ust_kategori": ust, "dalga": u % 2,
                                 "taban": 1.0 + 0.5 * (u % 4), "magaza": m})
    h = pd.DataFrame(satirlar)
    h.insert(0, "hucre", np.arange(len(h), dtype=np.int64))
    return h


def akis_ek(akis: float, m: float, sekil: str) -> float:
    """İkame akışının maruziyete bağlı biçimi (`AKIS_SEKILLERI`).

    `dogrusal`: `akis · m` — maruziyette doğrusal ve 0'da sıfır, yani E2b'nin uydurduğu biçimin
    **aynısı**; bu dünyada E2b'nin kestirdiği şey tanım gereği doğru bağdır, o yüzden tek başına
    "yöntem işliyor" kanıtı sayılmaz. `kokulu`: `akis · √m` — içbükey, 0'da gene sıfır: doğru
    uydurup sıfıra uzatmak kavisi görmez, E2b aşırı düzeltir. `sabitli`: akışın yarısı maruziyetten
    bağımsız — o yarı hiçbir maruziyet yöntemiyle görülemez (sınır), yarısı görülebilir."""
    if sekil == "dogrusal":
        return akis * m
    if sekil == "kokulu":
        return akis * np.sqrt(m)
    if sekil == "sabitli":
        return akis * (SABIT_PAY + (1.0 - SABIT_PAY) * m)
    raise ValueError(f"bilinmeyen akış şekli: {sekil!r}")


def _tablolar(hafta: int = HAFTA, n_magaza: int = MAGAZA, n_urun: int = URUN,
              stoksuz_tabandan: float | None = None, akis: float = 0.0,
              akis_maruziyetten: bool = True, maruz_taban: float = 0.0,
              akis_sekli: str = "dogrusal"):
    """Oyuncak (`kayit`, `ham`, maruziyet tablosu) üçlüsü.

    `stoksuz_tabandan`: tabanı bu değerden büyük hücreler `STOKSUZ_HAFTA`dan sonra raf boşaltır
    (hızlı satan erken tükenir): `kayit`tan satırları düşer, `ham`da satış 0 ama gün sayısı 7.
    `akis`: ikame akışı; `akis_maruziyetten` True ise hücrenin **kendi** maruziyetiyle (tam
    ilişkili), False ise yalnız haftanın ortalama maruziyetiyle (bütün hücrelerde aynı, yani
    maruziyetten bağımsız) ölçeklenir. İki hâlde haftalık toplam akış aynıdır."""
    hucre = _hucreler(n_magaza, n_urun)
    dogru = {dl: dogru_egri(hafta, dl) for dl in (0, 1)}
    ort_ek = float(np.mean([akis_ek(akis, maruz(m, RAMPA, n_magaza, taban=maruz_taban), akis_sekli)
                            for m in range(n_magaza)]))
    kayit, ham = [], []
    for sira in hucre.itertuples(index=False):
        for w in range(hafta):
            m = maruz(sira.magaza, w, n_magaza, taban=maruz_taban)
            ek = (akis_ek(akis, m, akis_sekli) if akis_maruziyetten
                  else ort_ek * min(1.0, w / RAMPA))
            hiz = sira.taban * dogru[sira.dalga][w] + ek
            stoklu = not (stoksuz_tabandan is not None and sira.taban > stoksuz_tabandan
                          and w > STOKSUZ_HAFTA)
            ortak = {"hucre": sira.hucre, "magaza_id": sira.magaza_id, "urun_id": sira.urun_id,
                     "hafta": w, "dalga": sira.dalga, "alt_kategori": sira.alt_kategori,
                     "ust_kategori": sira.ust_kategori, "N": 7.0}
            if stoklu:
                kayit.append({**ortak, "A": 7 * hiz, "maruziyet": m})
            ham.append({**ortak, "A": 7 * hiz if stoklu else 0.0})
    k = pd.DataFrame(kayit)
    mar = k[KAYIT_SUTUNLARI + ["maruziyet"]].copy()
    mar["kardes_sayisi"], mar["devamli_kardes"] = 3, 1
    return k[KAYIT_SUTUNLARI].copy(), pd.DataFrame(ham)[KAYIT_SUTUNLARI], mar


def _ogrenilen(yasam: pd.DataFrame) -> ogrenme.Ogrenilen:
    """Enjeksiyon hedefi: `yasam` dışındaki alanlar oyuncak (eğri kolları onlara bakmaz)."""
    return ogrenme.Ogrenilen(
        test_sezonu="SS25", bitis=date(2025, 5, 5), sezonlar=("SS23", "SS24"),
        eps_kampanya={"*": 1.0}, eps_markdown={"*": 1.0}, eps_saf=1.0, yasam=yasam,
        hafta_gunu={}, ozel_gun={}, beden_payi=pd.DataFrame(), kalinti=0.3,
        iade={"magaza": 0.1, "online": 0.2}, islem=0.01)


def oyuncak(**kw) -> tuple[Kayit, pd.DataFrame]:
    """(`Kayit`, maruziyet tablosu); `_tablolar`'ın anahtar sözcükleri geçerlidir."""
    kayit, ham, mar = _tablolar(**kw)
    k = Kayit(yol=0, sezon="SS25", bitis=date(2025, 5, 5), sezonlar=("SS23", "SS24"),
              ogrenilen=_ogrenilen(pd.DataFrame(columns=egri.SUTUNLAR)), kayit=kayit, ham=ham)
    return k, mar


def _carpanlar(y: pd.DataFrame, alt: str = "Kazak", dalga: int = 0) -> np.ndarray:
    s = y[(y["duzey"] == "alt_kategori") & (y["grup"] == alt) & (y["dalga"] == dalga)]
    return s.sort_values("hafta")["carpan"].to_numpy(float)


def _sapma(y: pd.DataFrame, alt: str = "Kazak", dalga: int = 0) -> float:
    """Eğrinin gerçekten en büyük bağıl sapması (max |tahmin ÷ gerçek − 1|)."""
    c = _carpanlar(y, alt, dalga)
    return float(np.max(np.abs(c / dogru_egri(len(c), dalga) - 1.0)))


def _son_oran(y: pd.DataFrame, alt: str = "Kazak", dalga: int = 0) -> float:
    """Son haftada tahmin ÷ gerçek (ikame yanlılığı zincirde oraya birikir)."""
    c = _carpanlar(y, alt, dalga)
    return float(c[-1] / dogru_egri(len(c), dalga)[-1])


# ---------------------------------------------------------------------------
# Sansürsüz dünya: eğri geri kazanılır
# ---------------------------------------------------------------------------


def test_sansursuz_dunyada_e1_egriyi_geri_kazanir():
    k, _ = oyuncak()
    y = egri.e1_bugunku(k)
    assert len(_carpanlar(y)) == HAFTA
    assert _sapma(y) < 0.02
    assert _sapma(y, "Mont", 1) < 0.02
    # E0 da sansür ve ikame yokken doğruyu verir: kolların farkı dünyadan gelir, kodundan değil
    assert _sapma(egri.e0_ham(k)) < 0.02


def test_sansursuz_dunyada_e2_de_geri_kazanir():
    """İkame yokken maruziyet bilgisi eğriyi bozmamalı: E2a, E2b ve ablasyon da doğruyu verir."""
    k, mar = oyuncak()
    for y in (egri.e2a_katmanli(k, mar), egri.e2b_regresyon(k, mar), egri.e2b_fark(k, mar),
              egri.e2b_duzey(k, mar)):
        assert len(_carpanlar(y)) == HAFTA
        assert _sapma(y) < 0.02
        assert _sapma(y, "Mont", 1) < 0.02


def test_eslesmis_bag_aynasi_e1i_yeniden_uretir():
    """E2a'nın yedeği E1'in bağlarıdır; bağ hesabı markdown'ın aynası olmak zorunda.

    Kısıtsız (bütün maruziyet dilimleri) eşleşmiş bağlarla kurulan eğri `yasam_egrileri`nin
    çıktısının **birebir** aynısı olmalı; kayarsa E2a sessizce başka bir tabana düşer."""
    k, _ = oyuncak(stoksuz_tabandan=1.5)       # sansürlü: zincirin eşleşme kuralı da sınanır
    ayna = egri._egri_kur(k.kayit, "SS", (("", egri._eslesmis_baglar(k.kayit)),))
    pd.testing.assert_frame_equal(ayna, egri.e1_bugunku(k))


# ---------------------------------------------------------------------------
# Sansür
# ---------------------------------------------------------------------------


def test_stoksuz_gun_e0u_bozar_e1i_bozmaz():
    """Hızlı satanlar 6. haftadan sonra tükenir: E0 ham satışta çöker, E1 zinciriyle doğruyu tutar."""
    k, _ = oyuncak(stoksuz_tabandan=1.5)
    assert _sapma(egri.e1_bugunku(k)) < 0.02
    e0 = egri.e0_ham(k)
    assert _sapma(e0) > 0.30
    # kırılma stoksuzluğun başladığı haftada: öncesi doğru, sonrası aşağı kayar
    c, d = _carpanlar(e0), dogru_egri(HAFTA)
    assert abs(c[STOKSUZ_HAFTA] / d[STOKSUZ_HAFTA] - 1) < 0.02
    assert c[-1] / d[-1] < 0.7


def test_e2b_duzey_ablasyonu_bilesim_kaymasina_dayanmaz():
    """E2b'nin **düzey** biçiminin (ablasyon) sınırı: hücre sabit etkisi yok, bileşim kayması geçer.

    Spec §3.2'nin ilk yazımı "`log r` üstünde hafta sabit etkisi + maruziyet"di; o tanımda hücre
    boyutu yoktur, yani hızlı satanın erken tükenip tablodan düşmesi hafta etkisini aşağı çeker.
    Aynı dünyada eşleşmiş çift kullanan üç biçim (E1, E2a, E2b ve fark ablasyonu) doğruyu tutuyor;
    yazının "apaçık regresyon neden zincirden kötü" sayısı tam bu farktır."""
    k, mar = oyuncak(stoksuz_tabandan=1.5)
    assert _sapma(egri.e1_bugunku(k)) < 0.02
    assert _sapma(egri.e2a_katmanli(k, mar)) < 0.02
    assert _sapma(egri.e2b_regresyon(k, mar)) < 0.02
    assert _sapma(egri.e2b_fark(k, mar)) < 0.02
    assert _son_oran(egri.e2b_duzey(k, mar)) < 0.8


def test_binli_e2b_sifir_satisli_hucreyi_atmaz():
    """E2b'nin kök tasarımı: hücre başına **log alınmaz**, bu yüzden satışı sıfır olan hücre-hafta
    da bağa girer (toplamların oranı). İki log ablasyonu onları düşürmek zorunda — ve düşenler geç
    haftalarda satışı sıfıra inen yavaş hücreler olduğu için seçim **sonucun kendisine** göre olur.

    Dünyada yavaş ürünler (taban 1,0) 10. haftadan sonra hiç satmıyor; raf dolu, satış sıfır.
    Ölçülen: ablasyonlar 332 satırı atıyor, binli biçim 4.199 çiftin yalnız 24'ünü kaybediyor — ve
    onları hücre süzgeci yüzünden değil, E1'in kendi kuralı (`pay > 0`, `payda > 0`) bir dilimin
    **bütün** çiftleri o hafta hiç satmadığında bağı tanımsız bıraktığı için. O kural dilim
    düzeyinde kaldığı sürece seçim hücre düzeyinde değildir, ama sıfır da değildir: sayısı
    `dislanan_cift`'te durur ve burada ablasyonların onda birinden küçük olması sınanır."""
    k, mar = oyuncak(akis=AKIS)
    sifirli = mar.copy()
    yavas = sifirli["urun_id"].str.endswith(("-0", "-4")) & (sifirli["hafta"] >= 10)
    sifirli.loc[yavas, "A"] = 0.0
    k2 = dataclasses.replace(k, kayit=sifirli[KAYIT_SUTUNLARI].copy())
    binli = egri.e2b_regresyon(k2, sifirli)
    assert "dislanan_sifir_satis" not in binli.attrs          # log almıyor, hücre süzgeci yok
    assert binli.attrs["kendi_bagi"] > 0
    for ablasyon in (egri.e2b_fark(k2, sifirli), egri.e2b_duzey(k2, sifirli)):
        atilan = ablasyon.attrs["dislanan_sifir_satis"]
        assert atilan >= int(yavas.sum())
        assert binli.attrs["dislanan_cift"] < 0.1 * atilan
    # sıfır satışlar bağa gerçekten giriyor: binli eğri sıfırsız dünyadakinden farklı
    assert not np.allclose(_carpanlar(binli), _carpanlar(egri.e2b_regresyon(k, mar)))


def test_binli_e2b_dusen_cift_sayilari_canli():
    """`dislanan_cift` ve `kirilan_cift` ölü sayaç olmamalı: sıfırdan büyük çıkabildikleri
    dünyalarda ölçülüyor.

    `dislanan_cift`: dilimin **bütün** çiftleri o hafta hiç satmamışsa (pay ya da payda 0) dilim
    bağa giremez ve o çiftler düşer. `kirilan_cift`: maruziyeti ölçülemeyen satır düşünce o satırın
    girdiği eşleşmiş çiftler kırılır — satır sayısı değil, bağ tarafındaki bedel."""
    k, mar = oyuncak(akis=AKIS)
    olu = mar.copy()
    olu.loc[olu["hafta"] >= 10, "A"] = 0.0           # 10. haftadan sonra hiçbir hücre satmıyor
    k2 = dataclasses.replace(k, kayit=olu[KAYIT_SUTUNLARI].copy())
    y = egri.e2b_regresyon(k2, olu)
    assert y.attrs["dislanan_cift"] > 0
    assert y.attrs["kirilan_cift"] == 0              # ölçülemeyen satır yok
    # ölçülemeyen maruziyet: satırlar düşer, onlarla kurulan çiftler kırılır
    nan = mar.copy()
    nan.loc[nan["magaza_id"] == "M00", "maruziyet"] = np.nan
    z = egri.e2b_regresyon(k, nan)
    assert z.attrs["dislanan_olculemeyen"] == int((nan["magaza_id"] == "M00").sum())
    assert z.attrs["kirilan_cift"] > 0
    assert z.attrs["kirilan_cift"] < z.attrs["dislanan_olculemeyen"]   # hafta başı/sonu çift kurmaz


def test_binli_e2b_dar_yayilimda_e1e_duser():
    """Uzatma, dilimlerin maruziyeti neredeyse aynıysa tanımsızdır: eğim sınırsız büyür.

    İki dilimin ortalama maruziyeti 0,5 ve 0,5001 olduğu dünyada yayılım uzatma mesafesinin
    binde ikisi kadar; kol bağı kurmamalı, E1 yedeğine düşmeli ve sebebi `yedek_dar_yayilim`'da
    ayrı sayılmalı (üç yedek sebebi tek sayıda toplanmaz)."""
    k, mar = oyuncak(akis=AKIS)
    dar = mar.copy()
    dar["maruziyet"] = np.where(dar["magaza_id"] <= "M09", 0.5, 0.5001)
    y = egri.e2b_regresyon(k, dar)
    assert y.attrs["kendi_bagi"] == 0 and y.attrs["yedek_dar_yayilim"] > 0
    assert y.attrs["yedek_esik"] == 0                 # sebep yayılım, eşik değil
    assert np.allclose(y["carpan"].to_numpy(float),
                       egri.e1_bugunku(k)["carpan"].to_numpy(float))
    # kırpma başka bir koruma: kapatınca da yayılım koruması çalışır
    assert egri.e2b_regresyon(k, dar, kirp=False).attrs["yedek_dar_yayilim"] > 0


def test_binli_e2b_kirpma_bagi_sinirlar():
    """Kesişim gözlenen dilim bağlarının aralığına kırpılır (kontrolcü kararı), düşürülmez.

    Böylece (i) çarpımsal zincire sınırsız bağ girmez, (ii) "aşırı düzeltti" diye bağ atılmaz —
    yani sonucun kendisine göre seçme olmaz. Kırpmanın bedeli ölçülüyor: kırpılmış eğri
    kırpılmamıştan daha **az** düzeltir, ikisi de E1'in altında kalır."""
    k, mar = oyuncak(akis=4.0, akis_sekli="kokulu", maruz_taban=0.3)
    e1 = _son_oran(egri.e1_bugunku(k))
    kirpli, kirpsiz = egri.e2b_regresyon(k, mar), egri.e2b_regresyon(k, mar, kirp=False)
    assert kirpli.attrs["kirpilan_bag"] > 0                   # kırpma canlı, ölü sayaç değil
    assert "yedek_pozitif_degil" not in kirpli.attrs          # pozitiflik yapısal, süzgeç değil
    assert kirpli.attrs["kendi_bagi"] == kirpsiz.attrs["kendi_bagi"]      # bağ sayısı aynı
    assert kirpli["carpan"].gt(0).all()
    assert _son_oran(kirpsiz) < _son_oran(kirpli) < e1        # bedeli: daha az düzeltme


# ---------------------------------------------------------------------------
# İkame: iki ayrı hâl (karışmaz)
# ---------------------------------------------------------------------------


def test_ikame_akisi_e1i_yukari_kaydirir_e2_azaltir():
    """**Akış maruziyetle tam ilişkili**: maruziyeti 0 olan hücreye hiç akış gelmez.

    Tanım gereği düzeltilebilir bir yanlılıktır: bu test düşerse yöntem yanlıştır (düzeltme, kendi
    varsayımının birebir sağlandığı dünyada bile işlemiyor demektir). Maruziyetten bağımsız akış
    ayrı testtedir (`test_maruziyetten_bagimsiz_akis_e2yi_de_bozar`), karıştırılmaz."""
    k, mar = oyuncak(akis=AKIS, akis_maruziyetten=True)
    e1 = _son_oran(egri.e1_bugunku(k))
    assert e1 > 1.35                                   # yanlılık doğdu (F4'ün ölçtüğü büyüklük)
    y2a, y2b = egri.e2a_katmanli(k, mar), egri.e2b_regresyon(k, mar)
    e2a, e2b = _son_oran(y2a), _son_oran(y2b)
    # E2a bağları yalnız maruziyeti sıfır hücrelerden kurar: akış tanım gereği yok, eğri doğru.
    # (Bu fikstürde temiz hücre **var**, yani E2a tanım gereği tam isabet eder ve geçilemez;
    # E2a'nın yanlı kaldığı gerçekçi hâl `test_temiz_hucre_yokken_binli_e2b_e2adan_iyi`'de.)
    assert _sapma(y2a) < 0.02, f"E2a akışı götürmedi: son oran {e2a:.3f} (E1 {e1:.3f})"
    # E2b dilim bağlarından maruziyet 0'a uzatır: temiz dilim varken onu bulmak zorunda
    assert _sapma(y2b) < 0.02, f"E2b akışı götürmedi: son oran {e2b:.3f} (E1 {e1:.3f})"
    # iki ablasyon da akışı azaltıyor (sorunları akış değil: biri sansür, öteki sıfır satış süzgeci)
    for ad, y in (("E2b_fark", egri.e2b_fark(k, mar)), ("E2b_duzey", egri.e2b_duzey(k, mar))):
        oran = _son_oran(y)
        assert abs(oran - 1) < 0.5 * abs(e1 - 1), f"{ad} yanlılığı azaltmadı: {oran:.3f}"


def test_temiz_hucre_yokken_binli_e2b_e2adan_iyi():
    """Gerçek verinin koşulu: **hiçbir** hücre temiz değil (maruziyetin tabanı 0,3), üç akış şekli.

    `dogrusal` şekil tek başına kanıt **değildir**: akış `akis · m` iken E2b'nin uydurduğu biçim
    veriyi üreten yasanın aynısıdır, yani kestirdiği şey tanım gereği doğru bağdır. Bu yüzden
    yöntemin içbükey (`kokulu`: `akis · √m`, uzatma kavisi görmez) ve maruziyetten bağımsız bir
    bileşen taşıyan (`sabitli`: akışın yarısı hiçbir maruziyet yöntemiyle görülemez) akışta ne
    kadar bozulduğu **ölçülüyor**. Ölçülen (son hafta tahmin ÷ gerçek, yanlılığın götürülen payı):

        dogrusal : E1 2,061 → E2a 1,906 (%15) → E2b 1,499 (%52)
        kokulu   : E1 2,203 → E2a 2,128 (%6)  → E2b 1,899 (%25)
        sabitli  : E1 1,620 → E2a 1,563 (%9)  → E2b 1,421 (%32)

    E2b üç şekilde de E2a'dan **yakın** (kalan yanlılık oranı 1'in altında) ve götürdüğü pay
    3,5–4,2 katı; ama kavis arttıkça üstünlük eriyor. `BEKLENEN_KALAN` ölçülen bozulmayı pinler:
    hedef değil, kayıt — değişirse yöntem değişmiş demektir."""
    beklenen_kalan = {"dogrusal": 0.551, "kokulu": 0.797, "sabitli": 0.748}
    for sekil in AKIS_SEKILLERI:
        k, mar = oyuncak(akis=AKIS, akis_sekli=sekil, maruz_taban=0.3)
        e1 = _son_oran(egri.e1_bugunku(k))
        e2a = _son_oran(egri.e2a_katmanli(k, mar))
        e2b = _son_oran(egri.e2b_regresyon(k, mar))
        assert e1 > 1.5 and 1 < e2a < e1, (sekil, e1, e2a)       # yanlılık var, E2a azaltıyor
        kalan = abs(e2b - 1) / abs(e2a - 1)
        assert kalan < 1.0, f"{sekil}: E2b E2a'dan uzak (E1 {e1:.3f} E2a {e2a:.3f} E2b {e2b:.3f})"
        assert abs(kalan - beklenen_kalan[sekil]) < 0.02, f"{sekil}: kalan oran {kalan:.3f}"
    # temiz hücre varken maruziyetten bağımsız bileşen ikisini eşitler (ikisi de götürülebileni
    # götürür): E2b'nin üstünlüğü tabandan gelir, yöntemin sihrinden değil
    k, mar = oyuncak(akis=AKIS, akis_sekli="sabitli")
    e2a, e2b = _son_oran(egri.e2a_katmanli(k, mar)), _son_oran(egri.e2b_regresyon(k, mar))
    assert abs(e2b - e2a) < 0.01 * e2a


def test_maruziyetten_bagimsiz_akis_e2yi_de_bozar():
    """**Akış maruziyetten bağımsız**: aynı büyüklükte akış bütün hücrelere eşit gelir.

    E2'nin sınırını belgeler: maruziyet akışı artık açıklamadığı için ne katmanlı bağ ne regresyon
    onu görebilir; yanlılık E1'dekinin yanında olduğu gibi kalır. Bu testin geçmesi "E2 çalışmıyor"
    demek değil, "E2 yalnız maruziyetle açıklanan akışı götürür" demektir."""
    k, mar = oyuncak(akis=AKIS, akis_maruziyetten=False)
    e1 = _son_oran(egri.e1_bugunku(k))
    assert e1 > 1.35
    for ad, y in (("E2a", egri.e2a_katmanli(k, mar)), ("E2b", egri.e2b_regresyon(k, mar)),
                  ("E2b_fark", egri.e2b_fark(k, mar)), ("E2b_duzey", egri.e2b_duzey(k, mar))):
        oran = _son_oran(y)
        assert oran - 1 > 0.7 * (e1 - 1), f"{ad} açıklanamayan akışı götürdü (olamaz): {oran:.3f}"


# ---------------------------------------------------------------------------
# Yedek zincirler (Review Focus)
# ---------------------------------------------------------------------------


def test_bos_alt_kategori_yedek_zincir():
    """Eşiğin altındaki alt kategori (`Esarp`) üst kategorisinde de yalnız: zincir line'a iner.

    `kaynak` sütunu hangi haftanın hangi düzeyden geldiğini söyler; eğri de line eğrisidir."""
    k, mar = oyuncak()
    for ad, y in (("E0", egri.e0_ham(k)), ("E1", egri.e1_bugunku(k)),
                  ("E2a", egri.e2a_katmanli(k, mar)), ("E2b", egri.e2b_regresyon(k, mar)),
                  ("E2b_duzey", egri.e2b_duzey(k, mar))):
        s = y[(y["duzey"] == "alt_kategori") & (y["grup"] == KUCUK) & (y["dalga"] == 0)]
        s = s.sort_values("hafta")
        assert len(s) == HAFTA, ad
        # ilk satır (I(0) = 1) kendi düzeyini taşır; sonraki bütün haftalar line'dan gelir
        assert s["kaynak"].iloc[0] == "alt_kategori", ad
        assert set(s["kaynak"].iloc[1:]) <= {"line", "e1_line"}, (ad, set(s["kaynak"]))
        line = y[(y["duzey"] == "line") & (y["dalga"] == 0)].sort_values("hafta")
        assert np.allclose(s["carpan"].to_numpy(float), line["carpan"].to_numpy(float)), ad
        # büyük alt kategori kendi düzeyinden gelir (yedek her yere yayılmış değil)
        buyuk = y[(y["duzey"] == "alt_kategori") & (y["grup"] == "Kazak") & (y["dalga"] == 0)]
        assert set(buyuk["kaynak"]) <= {"alt_kategori"}, (ad, set(buyuk["kaynak"]))


def test_e2a_bos_dilimde_e1e_duser():
    """En alt maruziyet dilimi eşiği taşımıyorsa E2a E1'in bağlarına düşer, hata vermez.

    Küçük dünya (8 mağaza × 5 ürün): 0. dalgada line düzeyinde 8 × 3 × 2 + 3 = 51 hücre, yani 357
    eşleşmiş hücre-gün — E1'in bağı eşiği geçer. En alt dilim mağazaların çeyreği (ilk iki mağaza:
    2 × 3 × 2 + 2 = 14 hücre, 98 hücre-gün) ve hiçbir düzeyde eşiği geçmez, bu yüzden E2a
    tamamen E1'in bağlarına düşer. İkinci hâl: hiç kardeş tükenmemişse (maruziyet her yerde 0) en
    alt dilim bütün satırlardır ve E2a zaten E1'in bağlarını kurar."""
    k, mar = oyuncak(n_magaza=8, n_urun=5, akis=AKIS)
    kucuk = mar.copy()
    # mağaza başına ayrı maruziyet: en alt çeyrek = ilk iki mağaza (satırların ~%25'i)
    kucuk["maruziyet"] = 0.1 * kucuk["magaza_id"].str[1:].astype(int)
    d = maruziyet.dilim(kucuk["maruziyet"])
    assert set(d) == {0, 1, 2, 3} and (d == 0).mean() < 0.3      # dilim gerçekten dolu ve küçük
    y, e1 = egri.e2a_katmanli(k, kucuk), egri.e1_bugunku(k)
    assert np.allclose(_carpanlar(y), _carpanlar(e1))
    assert np.allclose(y["carpan"].to_numpy(float), e1["carpan"].to_numpy(float))
    assert set(y["kaynak"]) & {"e1_alt_kategori", "e1_ust_kategori", "e1_line"}
    assert y.attrs["e1_yedegi"] > 0 and y.attrs["kendi_bagi"] == 0

    # hiç stoksuz kardeş yok: en alt dilim her şeydir, E2a E1'in bağlarını kurar (hata vermez)
    k2, mar2 = oyuncak()
    sifir = mar2.copy()
    sifir["maruziyet"] = 0.0
    y2 = egri.e2a_katmanli(k2, sifir)
    assert np.allclose(y2["carpan"].to_numpy(float),
                       egri.e1_bugunku(k2)["carpan"].to_numpy(float))
    assert y2.attrs["e1_yedegi"] == 0 and y2.attrs["kendi_bagi"] > 0


def test_olculemeyen_maruziyet_dislanir_ve_sayilir():
    """Maruziyeti ölçülemeyen (dilim −1) satırlar E2'den **düşer** ve sayısı raporlanır."""
    k, mar = oyuncak(akis=AKIS)
    nan = mar.copy()
    nan.loc[nan["magaza_id"] == "M00", "maruziyet"] = np.nan
    n = int((nan["magaza_id"] == "M00").sum())
    assert n > 0
    for y in (egri.e2a_katmanli(k, nan), egri.e2b_regresyon(k, nan), egri.e2b_fark(k, nan),
              egri.e2b_duzey(k, nan)):
        assert y.attrs["dislanan_olculemeyen"] == n
    # hepsi ölçülemezse iki kol da bütün bağları E1'in yedeğinden alır
    hepsi = mar.copy()
    hepsi["maruziyet"] = np.nan
    e1 = egri.e1_bugunku(k)
    for y in (egri.e2a_katmanli(k, hepsi), egri.e2b_regresyon(k, hepsi),
              egri.e2b_fark(k, hepsi), egri.e2b_duzey(k, hepsi)):
        assert y.attrs["dislanan_olculemeyen"] == len(hepsi)
        assert np.allclose(y["carpan"].to_numpy(float), e1["carpan"].to_numpy(float))


def test_kisa_egri_son_deger_tasinir():
    """Eğri tahmin ufkundan kısaysa `yasam_orani` son değeri taşır; kol hata vermez (Review Focus)."""
    k, mar = oyuncak(hafta=5)
    for ad in ("E0", "E1", "E2a", "E2b", *egri.ABLASYONLAR):
        y = egri.uret(ad, k, mar)
        og = dataclasses.replace(k.ogrenilen, yasam=y)
        e = og.yasam_egrisi("Kazak", "Ust Giyim", 0)
        assert len(e) == 5, ad
        oran = ogrenme.yasam_orani(e, np.array([-3, 0, 4, 5, 40]))
        assert oran[0] == e[0] == 1.0, ad
        assert oran[2] == oran[3] == oran[4] == e[4], ad


# ---------------------------------------------------------------------------
# Şema ve dağıtım
# ---------------------------------------------------------------------------


def test_sema_ogrenilen_ile_ayni():
    """Dört kol da `Ogrenilen.yasam`'ın şemasını döner (sonraki görev doğrudan enjekte eder)."""
    k, mar = oyuncak()
    referans = ogrenme.yasam_egrileri(k.kayit, "SS")      # sitenin bugünkü tablosu = şema tanımı
    assert list(referans.columns) == egri.SUTUNLAR
    for ad in ("E0", "E1", "E2a", "E2b", *egri.ABLASYONLAR):
        y = egri.uret(ad, k, mar)
        assert list(y.columns) == list(referans.columns), ad
        assert y.dtypes.astype(str).tolist() == referans.dtypes.astype(str).tolist(), ad
        assert y["sezon_tipi"].eq("SS").all() and y["hafta"].min() == 0, ad
        assert set(y["duzey"]) == set(ogrenme.YASAM_DUZEYLERI), ad
        assert y["carpan"].gt(0).all() and np.isfinite(y["carpan"].to_numpy(float)).all(), ad
        assert not y.duplicated(["duzey", "grup", "dalga", "hafta"]).any(), ad
        assert len(y) == len(referans), ad                # ızgara E1 ile birebir
        # enjekte edilebilir: `Ogrenilen` tabloyu olduğu gibi okuyor
        og = dataclasses.replace(k.ogrenilen, yasam=y)
        assert og.yasam_egrisi("Kazak", "Ust Giyim", 0)[0] == 1.0, ad
        assert len(og.yasam_egrisi(KUCUK, "Aksesuar", 0)) == HAFTA, ad


def test_uret_kollari_dagitir():
    k, mar = oyuncak(hafta=6)
    assert egri.uret("E1", k).equals(egri.e1_bugunku(k))
    assert egri.uret("E0", k, mar).equals(egri.e0_ham(k))      # maruziyet verilebilir, kullanılmaz
    assert egri.uret("E2b", k, mar).equals(egri.e2b_regresyon(k, mar))
    with pytest.raises(ValueError, match="maruziyet"):
        egri.uret("E2a", k)
    with pytest.raises(ValueError, match="hakem"):
        egri.uret("E3", k, mar)
    with pytest.raises(ValueError, match="E2a"):
        egri.uret("E9", k, mar)
    assert set(sabitler.KOLLAR) == {"E0", "E1", "E2a", "E2b", "E3"}
    # ablasyon ızgaradan çağrılabilir ama ana kol değildir: `KOLLAR`'a girmez
    assert egri.ABLASYONLAR == ("E2b_fark", "E2b_duzey")
    assert not set(egri.ABLASYONLAR) & set(sabitler.KOLLAR)
    assert egri.uret("E2b_duzey", k, mar).equals(egri.e2b_duzey(k, mar))
    assert egri.uret("E2b_fark", k, mar).equals(egri.e2b_fark(k, mar))
    with pytest.raises(ValueError, match="maruziyet"):
        egri.uret("E2b_duzey", k)


def test_e2a_ablasyon_parametreleri():
    """E2a'nın dilim sayısı ve eşiği ızgaranın süpüreceği parametrelerdir; öntanımlı = spec değeri.

    Ruling: ölç, ayarlama — öntanımlı kol spec'in değerleriyle (`4`, `200`) koşar, ızgara
    {2, 4} × {200, 50}'yi yan yana raporlar. Parametre gerçekten etkili olmalı (yoksa ablasyon
    boş bir rapor satırı olurdu) ve kullanılan değer `attrs`'te etiketlenmeli."""
    k, mar = oyuncak(akis=AKIS)
    ontanimli = egri.e2a_katmanli(k, mar)
    assert ontanimli.attrs["dilim_sayisi"] == sabitler.MARUZIYET_DILIM == 4
    assert ontanimli.attrs["katmanli_esik"] == sabitler.MARUZIYET_ESIGI == 200
    assert egri.uret("E2a", k, mar).equals(ontanimli)
    # iki dilim: en alt dilim satırların yarısı (maruziyeti sıfır olmayan hücreler de girer)
    iki = egri.e2a_katmanli(k, mar, dilim_sayisi=2)
    assert iki.attrs["dilim_sayisi"] == 2
    assert egri.uret("E2a", k, mar, dilim_sayisi=2).equals(iki)
    assert _son_oran(iki) > _son_oran(ontanimli)          # akış sızar: düzeltme zayıflar
    # düşük eşik: küçük dünyada E1 yedeğine düşmeyi durdurur
    k2, mar2 = oyuncak(n_magaza=8, n_urun=5, akis=AKIS)
    kucuk = mar2.copy()
    kucuk["maruziyet"] = 0.1 * kucuk["magaza_id"].str[1:].astype(int)
    assert egri.e2a_katmanli(k2, kucuk).attrs["kendi_bagi"] == 0
    gevsek = egri.e2a_katmanli(k2, kucuk, esik=50)
    assert gevsek.attrs["katmanli_esik"] == 50 and gevsek.attrs["kendi_bagi"] > 0
    # E2b aynı iki parametreyi aynı öntanımlılarla taşır (ızgara ikisini birlikte süpürecek)
    b = egri.e2b_regresyon(k, mar)
    assert (b.attrs["dilim_sayisi"], b.attrs["katmanli_esik"]) == (4, 200)
    assert egri.uret("E2b", k, mar, dilim_sayisi=2).attrs["dilim_sayisi"] == 2
    assert not np.allclose(_carpanlar(egri.e2b_regresyon(k, mar, dilim_sayisi=2)), _carpanlar(b))


def test_maruziyet_kayitla_hizalanmali():
    """E2'nin dilim süzgeci konum üstünden çalışır: hizası bozuk tablo sessizce kabul edilmez."""
    k, mar = oyuncak(hafta=6)
    for bozuk in (mar.drop(columns=["maruziyet"]), mar.iloc[:-1], mar.sort_values("hafta")):
        for ad in ("E2a", "E2b", *egri.ABLASYONLAR):
            with pytest.raises(ValueError):
                egri.uret(ad, k, bozuk)


def test_bos_kayit_bos_tablo():
    """Hiç kayıt yoksa (sezonun hücresi yok) kollar boş ama şemalı tablo döner."""
    bos = pd.DataFrame(columns=KAYIT_SUTUNLARI)
    k = Kayit(yol=0, sezon="AW24", bitis=date(2024, 11, 11), sezonlar=("AW23",),
              ogrenilen=_ogrenilen(pd.DataFrame(columns=egri.SUTUNLAR)), kayit=bos, ham=bos)
    mar = bos.assign(maruziyet=pd.Series(dtype=float), kardes_sayisi=pd.Series(dtype=int),
                     devamli_kardes=pd.Series(dtype=int))
    for ad in ("E0", "E1", "E2a", "E2b", *egri.ABLASYONLAR):
        y = egri.uret(ad, k, mar)
        assert y.empty and list(y.columns) == egri.SUTUNLAR, ad


def test_uyari_yukseltmez(caplog):
    """Olağan koşuda kol uyarı (WARNING) yükseltmez; raporlanacak sayılar `attrs`'tedir."""
    k, mar = oyuncak(hafta=6)
    with caplog.at_level(logging.WARNING):
        for ad in ("E0", "E1", "E2a", "E2b", *egri.ABLASYONLAR):
            egri.uret(ad, k, mar)
    assert caplog.records == []


# ---------------------------------------------------------------------------
# Gerçek veri (yol 0, AW24): şema ve kolların birbirinden ayrıldığı
# ---------------------------------------------------------------------------


@pytest.mark.veri
@pytest.mark.yavas
def test_gercek_veri_kollar_ayrisir():
    """Yol 0, AW24: dört kol da şemayı tutar ve E2 E1'den **farklı** bir eğri verir.

    Öğrenme önbellekten gelir (yeni geçiş koşulmaz). Sayı sabitlemez: ölçüm Görev 6–8'in işi."""
    from markdown import kaynak

    from yasam_egrisi.kayit import kayit_al
    k = kayit_al(0, "AW24")
    con = kaynak.baglan()
    try:
        mar = maruziyet.maruziyet_tablosu(con, k.kayit, k.bitis)
    finally:
        con.close()
    assert (maruziyet.dilim(mar["maruziyet"]) >= 0).all()   # ölçülemeyen satır yok (Görev 3 ölçtü)
    e1 = egri.e1_bugunku(k)
    for ad in ("E0", "E2a", "E2b", *egri.ABLASYONLAR):
        y = egri.uret(ad, k, mar)
        assert list(y.columns) == egri.SUTUNLAR and len(y) > 0, ad
        assert y["carpan"].gt(0).all() and np.isfinite(y["carpan"].to_numpy(float)).all(), ad
        assert set(y["duzey"]) == set(ogrenme.YASAM_DUZEYLERI), ad
        if ad != "E0":                                      # E0 ayrı (ham) tablodan: ızgarası ayrı
            ortak = ["duzey", "grup", "dalga", "hafta"]
            b = e1.merge(y, on=ortak, suffixes=("_e1", "_e2"))
            assert len(b) == len(e1), ad                    # ızgara birebir aynı
            assert (b["carpan_e1"] - b["carpan_e2"]).abs().max() > 1e-6, ad

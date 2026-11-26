"""Hakem (`hakem.py`): gerçek eğilim, ayrıştırma ve kahin eğrisi.

Oyuncak dünya motorun kendi `Lambda` sınıfıyla ve kendi yaşam/sürüklenme/sürpriz işlevleriyle kurulur
(`perakende_veri.v4.talep`); bileşenlerin motorun `lam.gun(d)`'ine eşitliği oyuncakta da gerçek veride de
sınanır. Referans hesap (`_referans`) hakemden bağımsız, düz döngüyle yazılmıştır. `veri`+`yavas` testi
gerçek v4 dünyasında AW24'ü koşar (yol 0).
"""

import types
from dataclasses import FrozenInstanceError

import numpy as np
import pandas as pd
import pytest
from markdown import ogrenme, oyun
from markdown import sabitler as markdown_sabitler
from perakende_veri.v4 import sabitler as v4_sabitler
from perakende_veri.v4 import talep

from yasam_egrisi import hakem, ortam

N_GUN = 112
SEZON = "AW24"
MAGAZALAR = [("A1", "AVM"), ("C1", "Cadde"), ("O1", "Outlet"), ("ONL", "Online")]
# (sezon, dalga, alt kategori, üst kategori, lansman, çıkış): 0–3 test sezonu, 4 başka sezon
OPTIONLAR = [("AW24", 1, "Kazak", "Üst Giyim", 7, 70), ("AW24", 2, "Kazak", "Üst Giyim", 21, 84),
             ("AW24", 1, "Mont", "Dış Giyim", 7, 70), ("AW24", 2, "Mont", "Dış Giyim", 21, 84),
             ("AW23", 1, "Kazak", "Üst Giyim", 0, 50)]
TAU_OYNAMA = {"Kazak": 0.9, "Mont": 1.15}
BF_GUNLERI, TATIL_GUNU = (40, 41, 42), 60      # oyuncak takvimin özel günleri
KAPALI = {"A1": range(0, 10), "C1": range(30, 40)}   # açılış öncesi ve tadilat


def _karakter(gun: int, online: bool) -> float:
    """Hafta günü × özel gün çarpanı (motorun `magaza_gun_carpani` kuralı, düz yazılmış)."""
    hg = v4_sabitler.HAFTA_GUNU_CARPANI
    wd = (pd.Timestamp(markdown_sabitler.GUN_SIFIRI) + pd.Timedelta(days=gun)).weekday()
    bf = gun in BF_GUNLERI
    if online:
        return float(np.mean(hg)) * (v4_sabitler.BLACK_FRIDAY_CARPANI if bf else 1.0)
    ozel = v4_sabitler.BLACK_FRIDAY_CARPANI if bf else (v4_sabitler.TATIL_CARPANI if gun == TATIL_GUNU else 1.0)
    return float(hg[wd]) * ozel


def _karakter_bagimsiz(takvim: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Gerçek takvimde karakter çarpanı, hakemden bağımsız yeniden yazılmış (fiziksel, ONL); doğruluğu
    motorun `magaza_gun` çarpanıyla sınanır (`test_aw24_yasam_orani`)."""
    hg = np.asarray(v4_sabitler.HAFTA_GUNU_CARPANI, dtype=float)
    gun = hg[pd.DatetimeIndex(takvim["tarih"]).weekday]
    bf, tatil = takvim["black_friday_mi"].to_numpy(bool), takvim["tatil_mi"].to_numpy(bool)
    fiz = np.array([g * (v4_sabitler.BLACK_FRIDAY_CARPANI if b else v4_sabitler.TATIL_CARPANI if t else 1.0)
                    for g, b, t in zip(gun, bf, tatil)])
    onl = np.array([hg.mean() * (v4_sabitler.BLACK_FRIDAY_CARPANI if b else 1.0) for b in bf])
    return fiz, onl


def oyuncak_dunya(yalniz_yasam: bool = False, dalga2_seviye: float = 1.0, kapali: bool = True,
                  tohum: int = 7) -> types.SimpleNamespace:
    """Dört test option'ı (iki dalga × Kazak/Mont), bir başka sezon option'ı; dört mağaza (biri outlet,
    biri ONL); option başına iki SKU. `yalniz_yasam`: yaşam dışındaki bütün zaman değişimi 1'e sabit
    (sürüklenme, sürpriz, mevsim, büyüme, kanibalizasyon yok; yalnız karakter kalır, o da eğilimden çıkar)."""
    rng = np.random.default_rng(tohum)
    opt = pd.DataFrame(OPTIONLAR, columns=["sezon_kodu", "dalga", "alt_kategori", "ust_kategori",
                                            "lansman_gun", "cikis_gun"])
    opt.insert(0, "option_id", [f"OPT{i}" for i in range(len(opt))])
    opt["line"] = "Collection"
    opt["indirim_gun"] = opt["cikis_gun"] - 28
    opt["sezonluk"] = True
    O = len(opt)
    magaza = pd.DataFrame(MAGAZALAR, columns=["magaza_id", "tip"])
    M = len(magaza)
    urunler = pd.DataFrame({"urun_id": [f"U{o}{k}" for o in range(O) for k in range(2)],
                            "option_id": [f"OPT{o}" for o in range(O) for _ in range(2)]})
    sku_opt = np.repeat(np.arange(O), 2)
    S = len(urunler)
    hm = np.repeat(np.arange(M), S)
    hs = np.tile(np.arange(S), M)
    ho = sku_opt[hs]
    C = len(hm)

    statik = rng.uniform(0.5, 3.0, C) * np.where(opt["dalga"].to_numpy()[ho] == 2, dalga2_seviye, 1.0)
    if yalniz_yasam:
        surukl, surpriz = np.ones((N_GUN, O)), np.ones(O)
        mevsim = np.ones((N_GUN, 5, 3))
        buyume = np.ones((N_GUN, M))
    else:
        surukl, surpriz = talep.suruklenme(rng, O, N_GUN), talep.surpriz(rng, opt)
        d = np.arange(N_GUN, dtype=float)
        mevsim = (1.0 + 0.45 * np.sin(0.09 * d[:, None, None] + 0.7 * np.arange(5)[None, :, None]
                                      + 1.1 * np.arange(3)[None, None, :]))
        buyume = (1.0 + 0.002 * d[:, None]) * np.array([1.0, 0.9, 1.1, 1.2])[None, :]
    yasam = talep.yasam_egrisi(opt, TAU_OYNAMA, n_gun=N_GUN)
    g_option = yasam * surukl * surpriz[None, :]

    magaza_gun = np.empty((N_GUN, M))
    for m, (mid, tip) in enumerate(MAGAZALAR):
        for d in range(N_GUN):
            magaza_gun[d, m] = _karakter(d, tip == "Online") * buyume[d, m]
        if kapali:
            for d in KAPALI.get(mid, ()):
                magaza_gun[d, m] = 0.0
    kanib_taban = np.ones(C) if yalniz_yasam else 0.5 + 0.5 * (np.arange(C) % 7) / 7

    lam = talep.Lambda(
        statik=statik, statik_sezon=np.vstack([statik, statik, statik]), hucre_option=ho, hucre_magaza=hm,
        magaza_iklim=np.array([0, 1, 2, 4]), option_mevsim=np.array([0, 1, 0, 1, 2]), g_option=g_option,
        mevsim_tablosu=mevsim, magaza_gun=magaza_gun, sezon_gun=(np.arange(N_GUN) // 40) % 3,
        kanib=lambda d: kanib_taban * (1.0 if yalniz_yasam else 0.8 + 0.2 * np.cos(0.3 * d)))
    takvim = pd.DataFrame({"tarih": pd.date_range(markdown_sabitler.GUN_SIFIRI, periods=N_GUN),
                           "black_friday_mi": np.isin(np.arange(N_GUN), BF_GUNLERI),
                           "tatil_mi": np.arange(N_GUN) == TATIL_GUNU})
    return types.SimpleNamespace(
        optionlar=opt, urunler=urunler, magazalar=magaza, lam=lam, takvim=takvim,
        hucre_option=ho, hucre_magaza=hm, hucre_sku=hs, hucre_outlet_akisi=(hm == 2),
        gizli_talep={"tau_oynama": TAU_OYNAMA, "suruklenme": surukl, "surpriz": surpriz},
        yasam=yasam, surukl=surukl, surpriz=surpriz)


def _referans(w, sezon=SEZON) -> tuple[pd.DataFrame, dict]:
    """Hakemden bağımsız düz döngü: hücre, gün, çarpan; teleskop bileşenleri ve sayaçlar."""
    opt, lam = w.optionlar, w.lam
    satirlar, kapali, oncesi = {}, 0, 0
    secili = [c for c in range(len(w.hucre_option))
              if opt["sezon_kodu"][w.hucre_option[c]] == sezon and not w.hucre_outlet_akisi[c]]
    d0 = min(int(opt["lansman_gun"][w.hucre_option[c]]) for c in secili)
    d1 = max(int(opt["cikis_gun"][w.hucre_option[c]]) for c in secili)
    for d in range(d0, d1):
        motor_gun = lam.gun(d)
        for c in secili:
            o, m = w.hucre_option[c], w.hucre_magaza[c]
            lans, cik = int(opt["lansman_gun"][o]), int(opt["cikis_gun"][o])
            if d < lans:
                oncesi += 1
                continue
            if d >= cik:
                continue
            if lam.magaza_gun[d][m] == 0:
                kapali += 1
                continue
            kar = _karakter(d, MAGAZALAR[m][1] == "Online")
            p = [lam.statik_sezon[lam.sezon_gun[d]][c]]
            for f in (w.yasam[d][o], w.surukl[d][o] * w.surpriz[o],
                      lam.mevsim_tablosu[d][lam.magaza_iklim[m]][lam.option_mevsim[o]],
                      lam.magaza_gun[d][m] / kar, lam.kanib(d)[c], kar):
                p.append(p[-1] * f)
            hf = (d - lans) // 7
            kayit = satirlar.setdefault((c, hf), {"gun": 0, "motor": 0.0, "s": np.zeros(7)})
            kayit["gun"] += 1
            kayit["motor"] += motor_gun[c]
            kayit["s"] += np.array(p)
    satir = []
    for (c, hf), r in sorted(satirlar.items()):
        s = r["s"]
        satir.append({"hucre": c, "hafta": hf, "gun": r["gun"], "lam0": r["motor"], "lam0_egilim": s[5],
                      "statik": s[0] / r["gun"], **{b: s[j] / s[j - 1] for j, b in enumerate(hakem.BILESENLER) if j}})
    return pd.DataFrame(satir), {"kapali": kapali, "oncesi": oncesi}


@pytest.fixture(scope="module")
def dunya():
    return oyuncak_dunya()


@pytest.fixture(scope="module")
def egilim_oyuncak(dunya):
    return hakem.hesapla(dunya, SEZON)


# ---------------------------------------------------------------------------
# Ayrıştırma
# ---------------------------------------------------------------------------


def test_egilim_bilesenleri_carpimsal(dunya, egilim_oyuncak):
    """Bileşenlerin çarpımı `lam0`'ı (motorun `lam.gun(d)` toplamı) verir; artık terim yoktur. `lam0`
    ayrıca düz döngüyle yeniden toplanır: ayrıştırma kendine karşı değil motora karşı sınanır."""
    t = egilim_oyuncak.tablo
    carpim = t["gun"] * np.prod([t[b] for b in hakem.BILESENLER], axis=0)
    np.testing.assert_allclose(carpim, t["lam0"], rtol=1e-12)
    egilim = t["gun"] * np.prod([t[b] for b in hakem.EGILIM_BILESENLERI], axis=0)
    np.testing.assert_allclose(egilim, t["lam0_egilim"], rtol=1e-12)
    np.testing.assert_allclose(t["lam0_egilim"] * t["takvim_gunu"], t["lam0"], rtol=1e-12)
    ref, _ = _referans(dunya)
    bir = t.sort_values(["hucre", "hafta"]).reset_index(drop=True)
    assert len(bir) == len(ref) > 100
    assert (bir["hucre"].to_numpy() == ref["hucre"].to_numpy()).all()
    assert (bir["hafta"].to_numpy() == ref["hafta"].to_numpy()).all()
    for sutun in ("gun", "lam0", "lam0_egilim", *hakem.BILESENLER):
        np.testing.assert_allclose(bir[sutun], ref[sutun], rtol=1e-10, err_msg=sutun)
    assert t[list(hakem.BILESENLER)].notna().all().all() and (t["lam0"] > 0).all()


def test_ayrisma_motoru_tutmazsa_durur(dunya):
    """Bir bileşen motorun çarpanından saparsa (burada yaşam eğrisi) sessizce yanlış tablo yazılmaz."""
    bozuk = types.SimpleNamespace(**vars(dunya))
    bozuk.gizli_talep = {**dunya.gizli_talep, "tau_oynama": {"Kazak": 1.4, "Mont": 0.6}}
    with pytest.raises(RuntimeError, match="motorun λ'sını tutmuyor"):
        hakem.hesapla(bozuk, SEZON)


def test_karakter_egilimden_cikarilir(dunya, egilim_oyuncak):
    """`takvim_gunu` yalnız hafta günü × özel gün: oyuncakta Black Friday haftasını yükseltir,
    `magaza_gun` (büyüme) bunu taşımaz."""
    t = egilim_oyuncak.tablo
    ay = t[(t["dalga"] == 1) & (t["hafta"].isin([3, 4]))].groupby("hafta")["takvim_gunu"].mean()
    assert ay[4] > ay[3] * 1.2          # BF günleri (40–42) dalga 1'in 4. haftasında (33–39 → 40–46)
    assert t["magaza_gun"].between(0.5, 1.5).all()


def test_hucre_kumesi(dunya, egilim_oyuncak):
    """Hücre kümesi: yalnız test sezonu option'ları ve outlet akışı dışı (3 mağaza × 8 SKU)."""
    t = egilim_oyuncak.tablo
    assert t["hucre"].nunique() == 24 == egilim_oyuncak.bilgi["hucre"]
    assert set(t["option_id"].astype(str)) == {"OPT0", "OPT1", "OPT2", "OPT3"}
    assert set(t["magaza_id"].astype(str)) == {"A1", "C1", "ONL"}
    assert t.groupby("hucre")["hafta"].min().eq(0).all()


def test_tanimsiz_hucre_dusurulur_ve_sayilir(dunya, egilim_oyuncak):
    """Spec §6: kapalı mağaza günü ve lansman öncesi hücre-gün ölçümden düşer; sayıları `bilgi`'dedir."""
    b = egilim_oyuncak.bilgi
    # Elle: dalga 2 hücreleri (3 mağaza × 4 SKU) lansmandan önce 14 gün (7..20); A1 açılış öncesi 3 gün
    # (7, 8, 9) × dalga 1'in 4 SKU'su; C1 tadilat 10 gün (30..39) × 8 SKU
    assert b["lansman_oncesi_hucre_gun"] == 12 * 14
    assert b["kapali_hucre_gun"] == 4 * 3 + 8 * 10
    assert b["dusen_hucre_gun"] == b["kapali_hucre_gun"] + b["lansman_oncesi_hucre_gun"]
    _, sayac = _referans(dunya)
    assert (b["kapali_hucre_gun"], b["lansman_oncesi_hucre_gun"]) == (sayac["kapali"], sayac["oncesi"])
    # düşen gün tabloda yok: ölçülen = etkin pencere − kapalı
    pencere = sum(int((dunya.optionlar["cikis_gun"] - dunya.optionlar["lansman_gun"])[dunya.hucre_option[c]])
                  for c in range(len(dunya.hucre_option))
                  if dunya.optionlar["sezon_kodu"][dunya.hucre_option[c]] == SEZON and not dunya.hucre_outlet_akisi[c])
    assert egilim_oyuncak.tablo["gun"].sum() == b["olculen_hucre_gun"] == pencere - b["kapali_hucre_gun"]
    # kapalılık yoksa kapalı sayaç 0 ve tablo o günleri içerir
    acik = hakem.hesapla(oyuncak_dunya(kapali=False), SEZON)
    assert acik.bilgi["kapali_hucre_gun"] == 0
    assert acik.bilgi["olculen_hucre_gun"] == b["olculen_hucre_gun"] + b["kapali_hucre_gun"]


def test_egilim_degismez_ve_bilgi_sozlugu(egilim_oyuncak):
    with pytest.raises(FrozenInstanceError):
        egilim_oyuncak.tablo = None
    assert list(egilim_oyuncak.tablo.columns) == hakem.SUTUNLAR


# ---------------------------------------------------------------------------
# Kahin eğrisi
# ---------------------------------------------------------------------------


def test_gercek_egri_semasi(egilim_oyuncak):
    y = hakem.gercek_egri(egilim_oyuncak, "AW")
    assert list(y.columns) == ["sezon_tipi", "duzey", "grup", "dalga", "hafta", "carpan", "kaynak"]
    assert y["dalga"].dtype == np.int64 and y["hafta"].dtype == np.int64 and y["carpan"].dtype == np.float64
    assert set(y["sezon_tipi"]) == {"AW"} and set(y["duzey"]) == set(ogrenme.YASAM_DUZEYLERI)
    assert (y["kaynak"] == y["duzey"]).all()
    assert set(y.loc[y["duzey"] == "alt_kategori", "grup"]) == {"Kazak", "Mont"}
    assert set(y.loc[y["duzey"] == "line", "grup"]) == {"Collection"}
    ilk = y[y["hafta"] == 0]
    assert (ilk["carpan"] == 1.0).all() and len(ilk) == y.groupby(["duzey", "grup", "dalga"]).ngroups
    assert (y["carpan"] > 0).all() and not y.duplicated(["duzey", "grup", "dalga", "hafta"]).any()
    # tüketici bu tabloyu `Ogrenilen.yasam` olarak okuyabilir
    og = types.SimpleNamespace(yasam=y)
    egri = ogrenme.Ogrenilen.yasam_egrisi(og, "Kazak", "Üst Giyim", 2)
    assert egri[0] == 1.0 and len(egri) == 9
    hat = y[(y["duzey"] == "line") & (y["dalga"] == 2)].sort_values("hafta")["carpan"].to_numpy()
    np.testing.assert_array_equal(ogrenme.Ogrenilen.yasam_egrisi(og, "Yok", "Yok", 2), hat)   # line yedeği


def test_gercek_egri_yalniz_yasamda_yasam_egrisini_geri_verir():
    """Kapalı biçimli sınama: yaşam dışında zaman değişimi yoksa (karakter dışında) eğri, haftalık
    ortalama `(h+1)^a·exp(−h/τ)`'nın hafta 0'a oranıdır. Hücre ölçeği (`statik`) ve Black Friday/tatil
    eğriyi etkilemez; karakter dahil `lam0` ile ise etkiler."""
    e = hakem.hesapla(oyuncak_dunya(yalniz_yasam=True, kapali=False), SEZON)
    y = hakem.gercek_egri(e, "AW")
    for alt, oyn in TAU_OYNAMA.items():
        tau = v4_sabitler.YASAM_TAU_HAFTA * oyn
        a = v4_sabitler.YASAM_A
        haftalik = np.array([np.mean([(h + k / 7 + 1) ** a * np.exp(-(h + k / 7) / tau) for k in range(7)])
                             for h in range(9)])
        for dalga in (1, 2):
            s = y[(y["duzey"] == "alt_kategori") & (y["grup"] == alt) & (y["dalga"] == dalga)].sort_values("hafta")
            np.testing.assert_allclose(s["carpan"].to_numpy(), haftalik / haftalik[0], rtol=1e-9)
    karakterli = hakem.gercek_egri(e, "AW", sutun="lam0")
    k = karakterli[(karakterli["duzey"] == "line") & (karakterli["dalga"] == 1)].sort_values("hafta")["carpan"]
    d = y[(y["duzey"] == "line") & (y["dalga"] == 1)].sort_values("hafta")["carpan"]
    assert np.max(np.abs(k.to_numpy() / d.to_numpy() - 1)) > 0.1      # BF haftası karakterli eğriyi bozar


def test_dalga_toplanir():
    """F3: aynı alt kategorinin iki dalgası tek eğride birleşir; bağ, dalgaların λ0 ağırlıklı toplamıdır.
    Dalgalar mevsim ve düzey bakımından farklı (dalga 2 üç kat), yani ağırlık sonucu değiştirir."""
    e = hakem.hesapla(oyuncak_dunya(dalga2_seviye=3.0), SEZON)
    y = hakem.gercek_egri(e, "AW")
    kazak = y[(y["duzey"] == "alt_kategori") & (y["grup"] == "Kazak")]
    c1, c2 = (kazak[kazak["dalga"] == d].sort_values("hafta")["carpan"].to_numpy() for d in (1, 2))
    np.testing.assert_array_equal(c1, c2)                      # doğruluk tarafında dalga boyutu yok

    # her dalganın kendi eğrisi (tablo tek dalgaya kısılınca) birbirinden ve havuzdan farklı
    tek = {d: hakem.gercek_egri(hakem.Egilim(e.tablo[e.tablo["dalga"] == d], e.bilgi), "AW") for d in (1, 2)}
    tek = {d: t[(t["duzey"] == "alt_kategori") & (t["grup"] == "Kazak")].sort_values("hafta")["carpan"].to_numpy()
           for d, t in tek.items()}
    assert not np.allclose(tek[1], tek[2], rtol=1e-3)
    assert not np.allclose(c1, tek[1], rtol=1e-3) and not np.allclose(c1, tek[2], rtol=1e-3)

    # havuzlanmış bağ = dalga bağlarının payda (λ0) ağırlıklı ortalaması
    t = e.tablo[e.tablo["alt_kategori"].astype(str) == "Kazak"]
    oran = (t["lam0_egilim"] / t["gun"]).rename("r")
    ara = pd.concat([t[["hucre", "hafta", "dalga", "gun"]], oran], axis=1)
    sonra = ara.assign(hafta=ara["hafta"] - 1).rename(columns={"r": "r1", "gun": "gun1"})
    bag = ara.merge(sonra[["hucre", "hafta", "r1", "gun1"]], on=["hucre", "hafta"])
    bag["m"] = np.minimum(bag["gun"], bag["gun1"])
    payda = {(d, h): (g["m"] * g["r"]).sum() for (d, h), g in bag.groupby(["dalga", "hafta"])}
    for h in range(len(c1) - 1):
        bagi = {d: tek[d][h + 1] / tek[d][h] for d in (1, 2) if h + 1 < len(tek[d])}
        agirlik = {d: payda[(d, h)] for d in bagi}
        beklenen = sum(agirlik[d] * bagi[d] for d in bagi) / sum(agirlik.values())
        assert c1[h + 1] / c1[h] == pytest.approx(beklenen, rel=1e-9)
        if h in (3, 4):                                       # ağırlıksız ortalama farklı olurdu
            assert abs(np.mean(list(bagi.values())) / beklenen - 1) > 1e-4


def test_e3_kahin_egilimden_gelir(monkeypatch, tmp_path):
    """`e3_kahin` = `gercek_egri(egilim(...))`; `egilim` ikinci çağrıda dünyayı yeniden gezmez, önbellekten
    okur (yolun dünyası yalnız bir kez açılır); bozuk önbellek yeniden hesaplanır."""
    dunya = oyuncak_dunya()
    sayac = {"yol": 0, "hesapla": 0}

    class SahteYol:
        def __init__(self, yol, ortam_):
            sayac["yol"] += 1
            self.w = dunya

    gercek_hesapla = hakem.hesapla

    def sayan(w, sezon):
        sayac["hesapla"] += 1
        return gercek_hesapla(w, sezon)

    monkeypatch.setattr(hakem.oyun, "Yol", SahteYol)
    monkeypatch.setattr(hakem, "hesapla", sayan)
    o = oyun.Ortam(olcek="kucuk", onbellek=tmp_path / "k", cikti=tmp_path, ogrenme=tmp_path / "o", ilerleme=False)
    e1 = hakem.egilim(0, SEZON, o)
    e2 = hakem.egilim(3, SEZON, o)                    # yol anahtarda yok: aynı önbellek
    assert sayac == {"yol": 1, "hesapla": 1}
    pd.testing.assert_frame_equal(e1.tablo, e2.tablo)
    assert e1.bilgi == e2.bilgi
    assert len(list((tmp_path / "hakem").glob("egilim_AW24_*.parquet"))) == 1
    ad = next((tmp_path / "hakem").glob("egilim_AW24_*.parquet")).stem      # geçici dosya adı `.egilim_*.<pid>.*`
    assert sorted(p.name for p in (tmp_path / "hakem").iterdir()) == [f"{ad}.json", f"{ad}.parquet"]
    pd.testing.assert_frame_equal(hakem.e3_kahin(0, SEZON, o), hakem.gercek_egri(e1, "AW"))

    (next((tmp_path / "hakem").glob("egilim_AW24_*.parquet"))).write_bytes(b"bozuk")
    hakem.egilim(0, SEZON, o)
    assert sayac["hesapla"] == 2                      # bozuk dosya sessizce yeniden kuruldu


def test_gecersiz_girdi_reddedilir(tmp_path):
    o = oyun.Ortam(olcek="kucuk", onbellek=tmp_path, cikti=tmp_path, ogrenme=tmp_path, ilerleme=False)
    with pytest.raises(ValueError, match="yol"):
        hakem.egilim(7, SEZON, o)
    with pytest.raises(ValueError, match="sezon"):
        hakem.egilim(0, "AW23", o)


# ---------------------------------------------------------------------------
# Gerçek veri
# ---------------------------------------------------------------------------

# Keşifte ölçülen (yol 0, AW24; dünya tohumlu olduğundan tekrarlanır). Tanı notu (`tahmin-tani.md` §4)
# 0,616 / 0,271 bulmuştu: bu vakanın hücre kümesi (ONL dahil, markdown `kahin_hucreleri`) ve tam hafta
# pencereleriyle fark ≤ 0,03; gün düzeyinde 0,012 / 0,009 (kalan fark notun hücre kümesinden).
NOT_ORANI = (0.616, 0.271)
GUN_ORANI = (0.6039, 0.2617)          # not pencereleri, gün düzeyi, motor λ'sı
TABLO_ORANI = (0.5950, 0.2406)        # aynı pencereler tam haftaya yuvarlanmış, hakem tablosundan
EGILIM_ORANI = (0.6114, 0.2476)       # tablo, karakter (hafta günü × özel gün) çıkarılmış
TOLERANS = 0.003                      # ölçüm deterministik; yalnız tanım değişikliklerini yakalar


@pytest.mark.veri
@pytest.mark.yavas
def test_aw24_yasam_orani():
    """Yol 0, AW24: evre ÷ pencere günlük λ0 oranı gerçek dünyada tanı notununkine yakın.

    Pencereler notunki (karar 9 Aralık 2024, pencere = önceki 28 gün, evre 1 = [karar+3, indirim), evre 2 =
    [indirim, çıkış)); tabloda tam haftalara yuvarlanır. Gün düzeyi ölçüm hakemden bağımsızdır (motorun
    `lam.gun(d)`'i doğrudan); tablo ölçümü hakemin çıktısıdır. İkisinin farkı yalnız pencere yuvarlamasıdır."""
    from markdown import hakem as markdown_hakem
    from markdown import kaynak

    o = ortam.kur()
    e = hakem.egilim(0, "AW24", o)
    w = oyun.Yol(0, o).w
    karar = (pd.Timestamp("2024-12-09") - pd.Timestamp(markdown_sabitler.GUN_SIFIRI)).days

    # tablo
    opt = w.optionlar.set_index("option_id")
    t = e.tablo
    oo = t["option_id"].astype(str)
    lans = opt["lansman_gun"].reindex(oo).to_numpy()
    ind = opt["indirim_gun"].reindex(oo).to_numpy()
    h, a = t["hafta"].to_numpy(), (karar - lans) // 7
    pencere = (h >= a - 4) & (h < a)
    evre1 = (h >= a + 1) & (h < (ind - lans) // 7)
    evre2 = h >= -((lans - ind) // 7)

    def oran(sutun):
        hiz = lambda m: t.loc[m, sutun].sum() / t.loc[m, "gun"].sum()       # noqa: E731
        return hiz(evre1) / hiz(pencere), hiz(evre2) / hiz(pencere)

    # gün düzeyi (hakemden bağımsız)
    idx = kaynak.test_optionlari(w.optionlar, "AW24")
    hu = markdown_hakem.kahin_hucreleri(w, idx)
    ho, hm = np.asarray(w.hucre_option)[hu], np.asarray(w.hucre_magaza)[hu]
    ind_h, cik_h = (w.optionlar[c].to_numpy()[ho] for c in ("indirim_gun", "cikis_gun"))
    toplam = {k: [0.0, 0] for k in ("p", "e1", "e2")}
    egilim_toplam = {k: [0.0, 0] for k in toplam}
    # tablonun hafta hizalı pencereleri, gün düzeyinde (aynı hücre-günler, motorun λ'sı): tablo ile fark yalnız
    # kayan nokta olmalı; `toplam`/`egilim_toplam` ise notun gün pencereleridir (yuvarlama farkı ayrı)
    hizali, hizali_egilim = ({k: [0.0, 0] for k in toplam} for _ in range(2))
    lans_h = w.optionlar["lansman_gun"].to_numpy()[ho]
    kar_hafta = (karar - lans_h) // 7
    kar_fiz, kar_onl = _karakter_bagimsiz(w.takvim)
    onl_hucre = w.magazalar["tip"].astype(str).to_numpy()[hm] == "Online"
    for d in range(karar - 35, int(cik_h.max())):
        lam_d, acik = w.lam.gun(d)[hu], np.asarray(w.lam.magaza_gun[d])[hm] > 0
        egilim_d = lam_d / np.where(onl_hucre, kar_onl[d], kar_fiz[d])
        pen = np.full(len(hu), karar - 28 <= d < karar)
        for k, m in (("p", pen), ("e1", (d >= karar + 3) & (d < ind_h)), ("e2", (d >= ind_h) & (d < cik_h))):
            m = m & acik
            toplam[k][0] += lam_d[m].sum()
            toplam[k][1] += int(m.sum())
            egilim_toplam[k][0] += egilim_d[m].sum()
            egilim_toplam[k][1] += int(m.sum())
        hf = (d - lans_h) // 7
        for k, m in (("p", (hf >= kar_hafta - 4) & (hf < kar_hafta)),
                     ("e1", (hf >= kar_hafta + 1) & (hf < (ind_h - lans_h) // 7)),
                     ("e2", (hf >= -((lans_h - ind_h) // 7)) & (d < cik_h))):
            m = m & acik & (d >= lans_h)
            hizali[k][0] += lam_d[m].sum()
            hizali_egilim[k][0] += egilim_d[m].sum()
            hizali[k][1] += int(m.sum())
            hizali_egilim[k][1] += int(m.sum())
    hiz = {k: s / n for k, (s, n) in toplam.items()}
    gun = (hiz["e1"] / hiz["p"], hiz["e2"] / hiz["p"])
    hiz_e = {k: s_ / n for k, (s_, n) in egilim_toplam.items()}
    gun_egilim = (hiz_e["e1"] / hiz_e["p"], hiz_e["e2"] / hiz_e["p"])    # motorun λ'sı ÷ bağımsız karakter

    def hizali_oran(t):
        h = {k: s_ / n for k, (s_, n) in t.items()}
        return h["e1"] / h["p"], h["e2"] / h["p"]
    hizali_gun, hizali_hedef = hizali_oran(hizali), hizali_oran(hizali_egilim)

    assert gun == pytest.approx(GUN_ORANI, abs=TOLERANS)
    assert oran("lam0") == pytest.approx(TABLO_ORANI, abs=TOLERANS)
    assert oran("lam0_egilim") == pytest.approx(EGILIM_ORANI, abs=TOLERANS)
    # Hedefin bağımsız karşılığı: **aynı pencerelerde** (tablonun hafta hizalı pencereleri) tablo ile motor birebir;
    # karakter dahil oran ayrı bir sayıdır. Notun gün pencereleriyle fark (0,012 / 0,019) pencere yuvarlamasıdır,
    # karakter değil: o karşılaştırmanın bandı 0,03'ten aşağı inemez ve karakteri ayıramaz (karakter farkı 0,0075 /
    # 0,014), o yüzden ayıran sınama yukarıdaki hizalı pencerelerdedir.
    assert oran("lam0_egilim") == pytest.approx(hizali_hedef, abs=1e-6)
    assert oran("lam0") == pytest.approx(hizali_gun, abs=1e-6)
    assert max(abs(a - b) for a, b in zip(hizali_hedef, hizali_gun)) > 0.005    # karakter çıkarımı sınırı gözle görülür
    assert oran("lam0_egilim") == pytest.approx(gun_egilim, abs=0.03)    # GEVŞEK SAĞLAMA (asıl koruma yukarıdaki 1e-6): pencere yuvarlaması kadar fark kalır
    assert gun_egilim != pytest.approx(gun, abs=1e-4)                    # karakter çıkarımı bir şey değiştiriyor
    assert gun == pytest.approx(NOT_ORANI, abs=0.02)                  # GEVŞEK SAĞLAMA: notun ölçümüne yakın, birebir değil
    assert oran("lam0") == pytest.approx(gun, abs=0.03)               # GEVŞEK SAĞLAMA: yuvarlamaya kadar aynı şey (karakter farkını ayırmaz)

    # tanımsız hücre-gün sayıları (deterministik) ve ayrıştırmanın motoru tuttuğu (hesapla içinde denetlenir)
    assert e.bilgi["kapali_hucre_gun"] > 0 and e.bilgi["lansman_oncesi_hucre_gun"] > 0
    assert e.bilgi["dusen_hucre_gun"] == e.bilgi["kapali_hucre_gun"] + e.bilgi["lansman_oncesi_hucre_gun"]
    assert t["gun"].sum() == e.bilgi["olculen_hucre_gun"]
    carpim = t["gun"] * np.prod([t[b] for b in hakem.BILESENLER], axis=0)
    np.testing.assert_allclose(carpim, t["lam0"], rtol=1e-12)

    # karakter çıkarımı motorun gerçek mağaza-gün çarpanına uyar (hakemden bağımsız): karakter doğruysa
    # `magaza_gun ÷ karakter` özel günde sıçramaz. ONL ve tatil dahil: ONL'de tatil yoktur, fiziksel mağazada var
    bagimsiz_fiz, bagimsiz_onl = _karakter_bagimsiz(w.takvim)
    karakter_fiz, karakter_onl = hakem._gun_karakteri(w.takvim)
    np.testing.assert_allclose(karakter_fiz, bagimsiz_fiz, rtol=1e-14)
    np.testing.assert_allclose(karakter_onl, bagimsiz_onl, rtol=1e-14)
    tip = w.magazalar["tip"].astype(str).to_numpy()
    mg = np.asarray(w.lam.magaza_gun)
    bf = w.takvim["black_friday_mi"].to_numpy(dtype=bool)
    tatil = w.takvim["tatil_mi"].to_numpy(dtype=bool)
    ay = pd.DatetimeIndex(w.takvim["tarih"]).to_period("M").to_numpy()
    for ad, magazalar, karakter in (("fiziksel", np.flatnonzero(np.isin(tip, ["AVM", "Cadde"])), bagimsiz_fiz),
                                    ("ONL", np.flatnonzero(tip == "Online"), bagimsiz_onl)):
        kalan = mg[:, magazalar] / karakter[:, None]
        for tur, bayrak in (("BF", bf), ("tatil", tatil)):
            # ay sınırı büyüme/turistik basamağı getirir; olay kayması da yalnız kendi günlerini bozar
            gunler = [d for d in np.flatnonzero(bayrak) if d > 0 and ay[d] == ay[d - 1]]
            assert gunler, (ad, tur)
            oranlar = []
            for d in gunler:
                ikisi_acik = (kalan[d] > 0) & (kalan[d - 1] > 0)           # kapalı mağaza 0 ÷ 0 olurdu
                oranlar.append(np.median(kalan[d][ikisi_acik] / kalan[d - 1][ikisi_acik]))
            tol = 1e-9 if ad == "fiziksel" else 1e-4      # ONL: tadilat/kapanış kayması ~1e-6 kalıntı bırakır
            assert np.median(oranlar) == pytest.approx(1.0, abs=tol), (ad, tur, oranlar)
            assert np.max(np.abs(np.array(oranlar) - 1.0)) < 0.02, (ad, tur, oranlar)   # kayma kalıntısı sınırlı; yanlış karakter ≥ %20 sapar

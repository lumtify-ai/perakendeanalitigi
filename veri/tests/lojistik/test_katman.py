"""Gorev 11: katman montaji, yayimlanan tablolar (beyaz liste) ve yazma."""

import duckdb
import numpy as np
import pandas as pd
import pytest

from perakende_veri.lojistik.girdi import yayimlanan_parmak_izi
from perakende_veri.lojistik.gizli import GIZLI_ADLAR
from perakende_veri.lojistik.sabitler import CIKTI_DIZINI, DUCKDB_ADI, GIRDI_CRM, GIRDI_V4
from perakende_veri.lojistik.tablolar import SUTUNLAR, TABLOLAR
from perakende_veri.lojistik.uret import YALNIZ_PARQUET, main, yasak_hedef, yaz

BRIEF_TABLOLAR = (
    "urun_fizik", "koli_tipi", "palet_tipi", "teslimat", "magaza_akisi", "depo_bolge",
    "depo_lokasyon", "yerlesim", "toplama_emri", "toplama_satiri", "toplayici", "vardiya",
    "toplama_gerceklesen", "arac_tipi", "parsiyel_tarife", "filo", "surucu_kurali",
    "magaza_teslim", "dugum", "mesafe", "lumoda_rota", "lumoda_rota_durak",
    "lumoda_rota_maliyet", "aday_tesis", "ana_hat_tarifesi", "iade_gelis",
    "iade_isleme_gerceklesen",
)


# --- Veri gerektirmeyenler ---------------------------------------------------
def test_tablo_listesi():
    assert TABLOLAR == BRIEF_TABLOLAR
    assert tuple(SUTUNLAR) == TABLOLAR
    for ad, sut in SUTUNLAR.items():
        assert len(sut) == len(set(sut)), ad
        assert not (set(sut) & GIZLI_ADLAR), ad


def test_gerceklesen_carpan_yok():
    """Gerceklesen tablolar yalniz sonuc tasir (dakika, metre, TL, sayi); gizli carpan ya da
    carpani yayimlanan sabitlere tek bolmeyle veren alt kalem yok (rapor: R-sizinti)."""
    for ad in ("lumoda_rota_durak", "lumoda_rota_maliyet", "toplama_gerceklesen",
               "iade_isleme_gerceklesen"):
        for c in SUTUNLAR[ad]:
            assert not any(k in c for k in ("carpan", "hiz", "arama", "gurultu", "etki")), (ad, c)
    assert "bosaltma_dk" not in SUTUNLAR["lumoda_rota_durak"]
    for c in ("bosaltma_dk", "surus_dk", "mola_dk", "dinlenme_dk"):
        assert c not in SUTUNLAR["lumoda_rota_maliyet"]


def test_yasak_hedef_reddedilir(tmp_path):
    yasak = [GIRDI_V4.parent, GIRDI_CRM.parent, GIRDI_V4.parent / "alt", GIRDI_CRM.parent / "a" / "b",
             CIKTI_DIZINI.parent, GIRDI_V4]
    for h in yasak:
        assert yasak_hedef(h), h
        with pytest.raises(SystemExit, match="hedef reddedildi"):
            main(["--hedef", str(h)])
        # ret tablo denetiminden once, hedef yuzunden gelir (bos sozluk baska hata verirdi)
        with pytest.raises(ValueError, match="hedef reddedildi"):
            yaz({}, h)
    with pytest.raises(ValueError, match="TABLOLAR sirasinda"):
        yaz({}, tmp_path)  # serbest hedefte ayni cagri tablo denetimine takilir
    assert not (tmp_path / "parquet").exists()
    assert yasak_hedef(CIKTI_DIZINI) is None
    assert yasak_hedef(tmp_path) is None


# --- KUCUK katman -------------------------------------------------------------
@pytest.mark.veri
def test_sizinti_yok(tablolar_kucuk):
    assert tuple(tablolar_kucuk) == TABLOLAR
    for ad, df in tablolar_kucuk.items():
        assert tuple(df.columns) == SUTUNLAR[ad], ad
        assert not (set(df.columns) & GIZLI_ADLAR), ad
        assert len(df) > 0, ad


@pytest.mark.veri
def test_bellek_ve_dosya_ayni(katman_kucuk, tablolar_kucuk):
    """Parquet gidis-donusu tipleri korur: okunan tablo bellekteki tablonun aynisi."""
    for ad in TABLOLAR:
        pd.testing.assert_frame_equal(tablolar_kucuk[ad], katman_kucuk[ad], obj=ad)


@pytest.mark.veri
def test_onceki_gorevlerle_ayni(tablolar_kucuk, teslimat_kucuk, dugum_kucuk, dugum_ag_kucuk,
                                olcum_lumoda_yol0_kucuk, plan_lumoda_kucuk):
    """Yayimlanan `dugum` aday tesisleri de tasir; var olan dugum_no'lar degismez, bu yuzden
    Lumoda'nin rota olcumu aday dugumsuz tablolarla yapilan olcumun aynisidir."""
    t = tablolar_kucuk
    pd.testing.assert_frame_equal(t["teslimat"], teslimat_kucuk)
    pd.testing.assert_frame_equal(t["dugum"], dugum_ag_kucuk)
    n = len(dugum_kucuk)
    pd.testing.assert_frame_equal(t["dugum"].iloc[:n], dugum_kucuk)
    assert (t["dugum"].tip.iloc[n:] == "aday").all() and len(t["dugum"]) > n
    pd.testing.assert_frame_equal(t["lumoda_rota"], plan_lumoda_kucuk)
    o = olcum_lumoda_yol0_kucuk
    pd.testing.assert_frame_equal(t["lumoda_rota_maliyet"],
                                  o.sefer[list(SUTUNLAR["lumoda_rota_maliyet"])])
    pd.testing.assert_frame_equal(t["lumoda_rota_durak"],
                                  o.durak[list(SUTUNLAR["lumoda_rota_durak"])])
    # yol 0: Lumoda'nin her durağı yayimlanan varis gunune duser (spec §6)
    assert not t["lumoda_rota_durak"].gun_kaymasi.any()
    # sefer basina pencere ihlali, duraklarinkinin toplami
    d = t["lumoda_rota_durak"].groupby(["tarih", "rota_no"]).pencere_ihlali.sum()
    m = t["lumoda_rota_maliyet"].set_index(["tarih", "rota_no"]).pencere_ihlali_durak
    assert (d.reindex(m.index).to_numpy() == m.to_numpy()).all() and m.sum() > 0


@pytest.mark.veri
def test_duckdb_tablolari(katman_kucuk_dizin, tablolar_kucuk):
    con = duckdb.connect(str(katman_kucuk_dizin / DUCKDB_ADI), read_only=True)
    try:
        adlar = [r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables ORDER BY table_name").fetchall()]
        assert adlar == sorted(TABLOLAR)
        for ad in TABLOLAR:
            n = con.execute(f"SELECT count(*) FROM {ad}").fetchone()[0]
            assert n == len(tablolar_kucuk[ad]), ad
            tipler = dict(con.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_name = ? ORDER BY ordinal_position", [ad]).fetchall())
            assert tuple(tipler) == SUTUNLAR[ad], ad
            for c in tablolar_kucuk[ad].columns:
                if pd.api.types.is_datetime64_any_dtype(tablolar_kucuk[ad][c]):
                    assert tipler[c] == "DATE", (ad, c)
    finally:
        con.close()
    for ad in TABLOLAR:
        assert (katman_kucuk_dizin / "parquet" / f"{ad}.parquet").exists()
        assert (katman_kucuk_dizin / "csv" / f"{ad}.csv").exists() == (ad not in YALNIZ_PARQUET)


def _parquet_baytlari(dizin):
    return {ad: (dizin / "parquet" / f"{ad}.parquet").read_bytes() for ad in TABLOLAR}


@pytest.mark.veri
def test_yazma_belirlenimci(katman_kucuk, katman_kucuk_dizin, tmp_path):
    """Ayni tablolari ikinci kez yazmak ayni parquet baytlarini ve ayni meta.json'u verir
    (yazma adiminda zaman damgasi ya da sira oynakligi yok)."""
    yaz(katman_kucuk, tmp_path)
    a, b = _parquet_baytlari(katman_kucuk_dizin), _parquet_baytlari(tmp_path)
    for ad in TABLOLAR:
        assert a[ad] == b[ad], ad
    assert (katman_kucuk_dizin / "meta.json").read_bytes() == (tmp_path / "meta.json").read_bytes()


@pytest.mark.veri
def test_meta_ve_tohum(katman_kucuk_dizin, tmp_path):
    import json

    from perakende_veri.lojistik.olc import LojistikVeri
    from perakende_veri.lojistik.sabitler import LOJ_TOHUM, YAYIMLANAN_DOSYALAR
    from perakende_veri.lojistik.tablolar import KATMAN_SURUMU

    m = json.loads((katman_kucuk_dizin / "meta.json").read_text(encoding="utf-8"))
    assert m["tohum"] == LOJ_TOHUM and m["olcek"] == "kucuk"
    assert m["katman_surumu"] == KATMAN_SURUMU
    assert set(m["girdi_parmak_izi"]) == {p.name for p in YAYIMLANAN_DOSYALAR}
    assert LojistikVeri.oku(katman_kucuk_dizin, tohum=LOJ_TOHUM).tohum == LOJ_TOHUM
    with pytest.raises(ValueError, match="tohum"):
        LojistikVeri.oku(katman_kucuk_dizin, tohum=LOJ_TOHUM + 1)
    # meta.json olmadan okunmaz
    (tmp_path / "parquet").mkdir()
    for ad in TABLOLAR:
        (tmp_path / "parquet" / f"{ad}.parquet").write_bytes(
            (katman_kucuk_dizin / "parquet" / f"{ad}.parquet").read_bytes())
    with pytest.raises(FileNotFoundError, match="meta.json"):
        LojistikVeri.oku(tmp_path)


def test_yaz_eski_meta_siler(tmp_path, monkeypatch):
    """Gorev 12: yarida kalan yazma eski bir `meta.json`'la okunabilir bir dizin birakmaz."""
    import perakende_veri.lojistik.uret as U

    bos = {ad: pd.DataFrame(columns=list(SUTUNLAR[ad])) for ad in TABLOLAR}
    (tmp_path / "meta.json").write_text('{"tohum": 1}', encoding="utf-8")

    def patla(*a, **k):
        raise RuntimeError("yazma yarida kaldi")

    monkeypatch.setattr(U.duckdb, "connect", patla)
    with pytest.raises(RuntimeError, match="yarida"):
        yaz(bos, tmp_path)
    assert not (tmp_path / "meta.json").exists()


@pytest.mark.veri
def test_yazma_yayimlanana_dokunmaz(parmak_izi_once, katman_kucuk_dizin):
    """`katmani_kur("kucuk")` + `yaz` oncesi ve sonrasi parmak izi ayni."""
    assert yayimlanan_parmak_izi() == parmak_izi_once


_ALT_SUREC = """
import sys
from pathlib import Path
from perakende_veri.lojistik.girdi import yayimlanan_parmak_izi
from perakende_veri.lojistik.tablolar import katmani_kur
from perakende_veri.lojistik.uret import yaz
once = yayimlanan_parmak_izi()
yaz(katmani_kur("kucuk"), Path(sys.argv[1]))
assert yayimlanan_parmak_izi() == once
"""


@pytest.mark.veri
@pytest.mark.yavas
def test_belirlenimci_bayt(katman_kucuk_dizin, tmp_path):
    """Bagimsiz bir surecte ikinci `katmani_kur("kucuk")` + `yaz`: parquet baytlari ayni
    (surecler arasi belirlenimcilik: hash tohumu, onbellek ya da sira oynakligi yok)."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    import perakende_veri

    env = dict(os.environ, PYTHONIOENCODING="utf-8",
               PYTHONPATH=str(Path(perakende_veri.__file__).resolve().parents[1]))
    s = subprocess.run([sys.executable, "-c", _ALT_SUREC, str(tmp_path)], env=env,
                       capture_output=True, text=True, encoding="utf-8")
    assert s.returncode == 0, s.stderr[-2000:]
    a, b = _parquet_baytlari(katman_kucuk_dizin), _parquet_baytlari(tmp_path)
    for ad in TABLOLAR:
        assert a[ad] == b[ad], ad


def _bosaltma_ters(t):
    """Gozden gecirenin saldirisi (yalniz yayimlanan tablolar + acik yuzey kodu): tek duraklik
    seferde gidis bacaginin trafik gurultusu varistan cozulur; donus bacagi ayni gurultuyu
    paylasiyorsa `donus_dk - teslim_dk`'dan geriye bosaltma carpani kalir. Dondurur:
    (cozulen sefer, gercek carpana goreli hata dizisi)."""
    from perakende_veri.lojistik import gizli as G
    from perakende_veri.lojistik.sabitler import PENCERE

    sef, dur, dug = t["lumoda_rota_maliyet"], t["lumoda_rota_durak"], t["dugum"]
    no = dict(zip(dug.dugum_id, dug.dugum_no))
    bolge = dict(zip(dug.dugum_id, dug.bolge))
    pdk = {(a, b): v for a, b, v in zip(t["mesafe"].kaynak, t["mesafe"].hedef, t["mesafe"].plan_dk)}
    hiz = dict(zip(t["arac_tipi"].arac_tipi, t["arac_tipi"].hiz_carpani))
    mts = t["magaza_teslim"].set_index("magaza_id")
    lim = float(t["surucu_kurali"].kesintisiz_surus_dk.iloc[0])

    def yuzey(b, gun, saat):
        ay = int((PENCERE[0].to_datetime64() + np.timedelta64(int(gun), "D"))
                 .astype("datetime64[M]").astype(np.int64)) % 12 + 1
        return G._SAATLIK[b][saat] * G._MEVSIM[b][ay] * G.HAFTA_GUNU[gun % 7]

    tek = sef[sef.durak == 1].merge(dur, on=["tarih", "rota_no"], suffixes=("", "_d"))
    gz = G.gizli_gercek(0)
    hata = []
    for x in tek.itertuples():
        gun0 = (x.tarih - PENCERE[0]).days
        c, v, te, dn = x.cikis_dk, x.gerceklesen_varis_dk, x.teslim_dk, x.donus_dk
        if c // 1440 != dn // 1440 or v - c >= lim:
            continue  # gun asan ya da ilk bacakta molali sefer (saldiri basit tutulur)
        gun_c = gun0 + int(c // 1440)
        e = (v - c) / (pdk[(x.kaynak, x.hedef)] / hiz[x.arac_tipi]) / yuzey(
            bolge[x.hedef], gun_c, int((c % 1440) // 60))
        geri = pdk[(x.hedef, x.kaynak)] / hiz[x.arac_tipi]
        nom = mts.bosaltma_sabit_dk[x.hedef] + x.palet_d * mts.bosaltma_palet_dk[x.hedef]
        gun_t = gun0 + int(te // 1440)
        for h in range(24):
            bos = dn - te - geri * yuzey(bolge[x.kaynak], gun_t, h) * e
            if bos > 0 and int(((te + bos) % 1440) // 60) == h:
                kt = float(gz.bosaltma_carpani(np.array([gun_t]), np.array([no[x.hedef]]))[0])
                hata.append(abs(bos / nom - kt) / kt)
                break
    return np.array(hata)


@pytest.mark.veri
def test_bosaltma_geri_cozulemez(tablolar_kucuk):
    """R17: trafik gurultusu yonlu kesim basinadir; donus bacagi gidisin cekilisini paylasmaz,
    bu yuzden yayimlanan sure ve varislardan bosaltma carpani birebir cozulemez."""
    hata = _bosaltma_ters(tablolar_kucuk)
    assert len(hata) > 100  # saldiri gercekten kosuldu
    assert (hata < 1e-6).mean() < 0.01

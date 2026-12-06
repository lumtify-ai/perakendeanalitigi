"""`rasyonalizasyon.simulasyon`: kod özeti listeleri, anahtar (çarpan kimliği), önbellek reddi, KÜÇÜK
dünyada Lumoda eşdeğerliği ve kesme (kesilen option'a hiçbir yoldan mal gitmez), yayımlanan biçim.
Yayımlanan v4 ile TAM eşdeğerlik `test_esdegerlik_tam` (`veri`, `yavas`; ~4 dk, ~8 GB)."""

from pathlib import Path

import duckdb
import pandas as pd
import pytest
from allocation import motor
from allocation import oyun as al_oyun

import rasyonalizasyon
from rasyonalizasyon import simulasyon

KUCUK = {"olcek": "kucuk"}

PAKET = Path(rasyonalizasyon.__file__).resolve().parent


# ---------------------------------------------------------------------------
# Kod özeti ve anahtar
# ---------------------------------------------------------------------------


def _paket_ici(yol: Path) -> set[str]:
    return {a.split(".")[1] for a in motor.ice_aktarimlar(yol, "rasyonalizasyon")
            if a.startswith("rasyonalizasyon.") and (PAKET / f"{a.split('.')[1]}.py").is_file()}


def test_kod_ozeti_listeleri(tmp_path):
    """Her modül `SIMULASYON_MODULLERI` ya da `KOSU_DISI`'ndadır, ikisinde birden değil; simülasyonun
    paket içi içe aktarma kapanışı anahtarda; simülasyon dışı modül değişince vaka özeti aynı, simülasyon
    modülü değişince farklı."""
    var = {y.stem for y in PAKET.glob("*.py")}
    ic, dis = set(simulasyon.SIMULASYON_MODULLERI), set(simulasyon.KOSU_DISI)
    assert not ic & dis
    assert var <= ic | dis, sorted(var - ic - dis)
    kapanis, sira = set(), ["simulasyon"]
    while sira:
        m = sira.pop()
        if m not in kapanis:
            kapanis.add(m)
            sira += sorted(_paket_ici(PAKET / f"{m}.py"))
    assert kapanis | {"__init__"} == ic
    assert {f"rasyonalizasyon/{m}.py" for m in ic} <= set(simulasyon.vaka_kod_dosyalari())

    kopya = tmp_path / "rasyonalizasyon"
    kopya.mkdir()
    for y in PAKET.glob("*.py"):
        (kopya / y.name).write_bytes(y.read_bytes())
    once = simulasyon.vaka_kod_ozeti(kopya)
    assert once == simulasyon.vaka_kod_ozeti()
    (kopya / "kosu_disi_deneme.py").write_text("# ölçüm\n", encoding="utf-8")
    assert simulasyon.vaka_kod_ozeti(kopya) == once
    for ad in ic:
        y = kopya / f"{ad}.py"
        eski = y.read_bytes()
        y.write_bytes(eski + b"\n# karar\n")
        assert simulasyon.vaka_kod_ozeti(kopya) != once, ad
        y.write_bytes(eski)


def test_carpan_anahtari_degistirir(monkeypatch):
    """Review Focus: aynı ad, iki farklı çarpan → farklı anahtar (iki kol aynı önbellek dizinini okumaz);
    aynı çarpan farklı sırada → aynı anahtar; None ve boş harita aynı (kesmeyen kol Lumoda'dır). Anahtar
    çarpan kimliğini, kesilen option'ları, yolu ve vaka kod özetini taşır; dünya kurulmadan hesaplanır."""
    def h(carpan, yol=0, ad="kol", parametreler=None):
        return simulasyon.hazirla(ad, yol=yol, carpan=carpan, parametreler=parametreler or {}, **KUCUK)

    a = {"O1": 0.0, "O2": 1.25, "O3": 1.0}
    b = {"O3": 1.0, "O1": 0.0, "O2": 1.25}
    ha, hb = h(a), h(b)
    assert ha.anahtar == hb.anahtar
    assert ha.icerik["ilk_alim_carpani"] is not None and ha.icerik["kesilen"] == ["O1"]
    farkli = [h({"O1": 0.0, "O2": 1.3, "O3": 1.0}), h({"O1": 1.0, "O2": 1.25, "O3": 0.0}),
              h({"O1": 0.0}), h(None), h(a, yol=1), h(a, parametreler={"sezon": "AW24"})]
    anahtarlar = {ha.anahtar} | {x.anahtar for x in farkli}
    assert len(anahtarlar) == 1 + len(farkli)
    assert h(None).anahtar == h({}).anahtar
    assert h(None).icerik["ilk_alim_carpani"] is None and h(None).icerik["turler"] == {}
    assert set(ha.icerik["turler"]) == set(simulasyon.KESME_YUVALARI)
    assert h({"O2": 1.25}).icerik["turler"] == {}                 # kesmeyen çarpan sarmaz
    assert h(a, yol=2).talep_tohumu == al_oyun.talep_tohumu(2) is not None
    assert ha.talep_tohumu is None
    assert ha.icerik["vaka"] == simulasyon.vaka_kod_ozeti()
    monkeypatch.setattr(simulasyon, "vaka_kod_ozeti", lambda kok=None: "baska")
    assert h(a).anahtar != ha.anahtar
    monkeypatch.undo()

    for kotu in ({"O1": -1.0}, {"O1": float("nan")}, {"O1": float("inf")}):
        with pytest.raises(ValueError):
            h(kotu)
    with pytest.raises(ValueError, match="yol"):
        h(a, yol=7)
    with pytest.raises(ValueError, match="yol"):
        h(a, parametreler={"yol": 2})
    with pytest.raises(ValueError):
        h(a, ad="kötü ad/")


def test_allocation_onbellegine_yazilmaz():
    """İlk Sevkiyat'ın ve İndirim Takvimi'nin çıktı dizinine (ve altına) yazılmaz; koşmadan reddedilir."""
    al = motor.KOSU_DIZINI.resolve().parent                        # vakalar/allocation/cikti
    md = motor.PAKET_KOKU.parents[1] / "markdown" / "cikti"         # vakalar/markdown/cikti
    for kok in (al, md):
        once = kok.exists()
        for yer in (kok / "kosular", kok / "rasyonalizasyon_denemesi"):
            with pytest.raises(ValueError, match="salt okunur"):
                simulasyon.kos("lumoda", yol=0, carpan=None, parametreler={}, onbellek=yer, **KUCUK)
            assert not (kok / "rasyonalizasyon_denemesi").exists()
        assert kok.exists() == once
    with pytest.raises(ValueError, match="tembel"):
        simulasyon.kos("lumoda", yol=0, carpan=None, parametreler={}, onbellek=None, tembel=True, **KUCUK)


# ---------------------------------------------------------------------------
# KÜÇÜK koşular
# ---------------------------------------------------------------------------


def _ayni_kosu(a, b):
    assert sorted(a.meta["tablolar"]) == sorted(b.meta["tablolar"])
    for ad in a.meta["tablolar"]:
        pd.testing.assert_frame_equal(a.tablo(ad), b.tablo(ad), obj=ad)
    pd.testing.assert_frame_equal(a.tablo("gercek"), b.tablo("gercek"), obj="gercek")
    assert sorted(a.kayitlar) == sorted(b.kayitlar)
    for ad in a.kayitlar:
        pd.testing.assert_frame_equal(a.kayitlar[ad], b.kayitlar[ad], obj=ad)


def test_esdegerlik_kucuk(lumoda, onbellek):
    """`carpan=None`: İlk Sevkiyat'ın `motor.kos` Lumoda'sıyla tablo tablo, gizli gerçek ve kayıtlar
    birebir; ikinci çağrı önbellekten aynı kaydı okur (tembel de)."""
    assert lumoda.meta["turler"] == {} and lumoda.meta["ilk_alim_carpani"] is None
    print(f"\nKÜÇÜK Lumoda: motor {lumoda.meta['motor_sn']} sn, toplam {lumoda.meta['sure_sn']} sn")
    _ayni_kosu(lumoda, motor.kos(ad="lumoda", parametreler={}, onbellek=None, **KUCUK))
    tekrar = simulasyon.kos("lumoda", yol=0, carpan={}, parametreler={}, onbellek=onbellek, tembel=True,
                            **KUCUK)
    assert tekrar.onbellekten and tekrar.meta["anahtar"] == lumoda.meta["anahtar"]
    assert isinstance(tekrar, motor.KosuKaydi)


def test_kesilen_optiona_mal_gitmez(kes, lumoda, kesilen, w):
    """Review Focus: kesilen option'ın hiçbir hücresinde sipariş, sevkiyat (ilk dağıtım, replenishment,
    RPT, açılış/kapanış/elle transfer, outlet akışı, iade), stok (mağaza ve depo) ve satış (ikameyle
    alınan dahil) yok; talebi var ve tamamı karşılanmadı. Lumoda'da aynı option'ın bunların hepsi vardı."""
    o, oid = kesilen
    skular = w.urunler.loc[w.urunler["option_id"].astype(str) == oid, "urun_id"].astype(str).tolist()
    assert skular
    assert kes.meta["kesilen"] == [oid]
    assert set(kes.meta["turler"]) == set(simulasyon.KESME_YUVALARI)
    for kosu, var in ((lumoda, True), (kes, False)):
        sv = kosu.tablo("sevkiyat", urunler=skular)
        st = kosu.tablo("stok", ["adet"], urunler=skular)
        ds = kosu.tablo("depo_stok", ["adet"], urunler=skular)
        sa = kosu.tablo("satis", ["adet"], urunler=skular)
        sp = kosu.tablo("siparis", urunler=skular)
        olcu = [len(sv), int(st["adet"].sum()), int(ds["adet"].sum()), len(sa), len(sp)]
        if var:
            assert all(x > 0 for x in olcu), olcu
        else:
            assert olcu == [0, 0, 0, 0, 0], olcu
    g = kes.tablo("gercek", urunler=skular)
    assert int(g["talep"].sum()) > 0
    assert int(g["kendi_satis"].sum()) == 0
    assert (g["karsilanmayan"] == g["talep"]).all()
    assert int(g["ikameye_giden"].sum()) > 0                       # payı grubun stoklu option'larına geçti
    # Kayıtlar: kesilen option'a ilk dağıtım ve RPT kararı yok (sarmalanmış karar kaydedilir)
    ik = kes.kayitlar["ilk_dagitim"]
    assert not ((ik["arg0"] == o) & (ik["deger"] > 0)).any()
    assert "indis" not in kes.kayitlar["rpt"] or not (kes.kayitlar["rpt"]["indis"] == o).any()
    print(f"\nKÜÇÜK kesme: {oid} talebi {int(g['talep'].sum())}, ikameye giden {int(g['ikameye_giden'].sum())}, "
          f"motor {kes.meta['motor_sn']} sn")


def test_kesilene_markdown_yok(kes, lumoda, kesilen, w):
    """Ruling R16: kesilen option'ın fiyatı her hatta listede (hiç > 0 oran yok); Lumoda'nın markdown'ı onu
    indiriyordu. Talebi indirimle şişmez: Lumoda'nın ilk indiriminden önceki günlerde iki koşuda birebir aynı
    (ortak müşteri akışı), sonrasında Lumoda'nınkinden az; toplamda da az."""
    o, oid = kesilen
    fl, fk = (k.tablo("fiyat", ["hafta_baslangic", "option_id", "indirim_orani"]) for k in (lumoda, kes))
    fl, fk = (f[f["option_id"].astype(str) == oid] for f in (fl, fk))
    assert (fl["indirim_orani"] > 0).any()
    assert (fk["indirim_orani"] == 0).all()
    ilk_md = pd.to_datetime(fl.loc[fl["indirim_orani"] > 0, "hafta_baslangic"]).min()
    assert kes.kayitlar["markdown"].query("indis == @o and deger > 0").empty
    skular = w.urunler.loc[w.urunler["option_id"].astype(str) == oid, "urun_id"].astype(str).tolist()
    tl, tk = (k.tablo("gercek", ["tarih", "magaza_id", "urun_id", "talep"], urunler=skular) for k in (lumoda, kes))
    once_l, once_k = (t[pd.to_datetime(t["tarih"]) < ilk_md] for t in (tl, tk))
    anahtar = ["tarih", "magaza_id", "urun_id"]
    pd.testing.assert_frame_equal(once_k.sort_values(anahtar).reset_index(drop=True),
                                  once_l.sort_values(anahtar).reset_index(drop=True))
    sonra_l, sonra_k = (int(t.loc[pd.to_datetime(t["tarih"]) >= ilk_md, "talep"].sum()) for t in (tl, tk))
    assert sonra_k < sonra_l
    print(f"\nKÜÇÜK R16: {oid} talebi kesen koşu {int(tk['talep'].sum())}, Lumoda {int(tl['talep'].sum())} "
          f"(Lumoda'nın ilk indiriminden sonra {sonra_k} ↔ {sonra_l})")


def test_kesilmeyenin_ilk_dagitimi_ayni(kes, lumoda, kesilen, w):
    """Kesme yalnız kesileni değiştirir: öteki option'ların ilk dağıtım kararları ve ilk siparişleri
    Lumoda'nınkiyle birebir (ortak rastgele sayılar; RPT ikameye tepki verebilir, sınanmaz)."""
    o, oid = kesilen
    a, b = kes.kayitlar["ilk_dagitim"], lumoda.kayitlar["ilk_dagitim"]
    pd.testing.assert_frame_equal(a.reset_index(drop=True), b[b["arg0"] != o].reset_index(drop=True))
    sku_opt = w.urunler.set_index(w.urunler["urun_id"].astype(str))["option_id"].astype(str)

    def ilk(kosu):
        s = kosu.tablo("siparis")
        s = s[(s["tip"].astype(str) == "ilk") & (s["urun_id"].astype(str).map(sku_opt) != oid)]
        return s.drop(columns=["siparis_id"]).reset_index(drop=True)

    pd.testing.assert_frame_equal(ilk(kes), ilk(lumoda))


def test_kapsam_tek_oyun_sezonu(w, onbellek):
    """Çarpan yalnız tek bir oyun sezonunun Collection option'larını taşır; `parametreler['sezon']`
    verilmişse onunla aynı sezon. Aksi `ValueError` (koşmadan önce, dünya kurulurken)."""
    opt = w.optionlar
    ids = lambda m: opt.loc[m, "option_id"].astype(str).tolist()  # noqa: E731
    aw = ids((opt["sezon_kodu"] == "AW24") & (opt["line"] == "Collection"))
    ss = ids((opt["sezon_kodu"] == "SS25") & (opt["line"] == "Collection"))
    out = ids((opt["sezon_kodu"] == "AW24") & (opt["line"] == "Outlet"))
    aw25 = ids((opt["sezon_kodu"] == "AW25") & (opt["line"] == "Collection"))
    for carpan, p in (({aw[0]: 0.0, ss[0]: 0.0}, {}), ({out[0]: 0.0}, {}), ({aw25[0]: 0.0}, {}),
                      ({aw[0]: 0.0}, {"sezon": "SS25"})):
        with pytest.raises(ValueError, match="sezon|Collection"):
            simulasyon.kos("kapsam", yol=0, carpan=carpan, parametreler=p, onbellek=onbellek, **KUCUK)
    assert not list(Path(onbellek).glob("kapsam_*"))


def test_yayimlanan_kucuk(lumoda, kes, tmp_path):
    """Lumoda koşusunun yayımlanan biçimi geçici DuckDB'ye yazılır: 18 tablo, `motor.yayimlanan_bicim`
    ile aynı satır sayıları. Kesen koşunun yayımlanan biçimi istenmez (öğrenme girdisi Lumoda'dır)."""
    yol = simulasyon.yayimlanan(lumoda, tmp_path)
    assert yol.is_file() and yol.parent == tmp_path
    beklenen = motor.yayimlanan_bicim({a: lumoda.tablo(a) for a in lumoda.meta["tablolar"]}, "kucuk")
    con = duckdb.connect(str(yol), read_only=True)
    try:
        tablolar = {r[0] for r in con.execute("select table_name from information_schema.tables").fetchall()}
        assert tablolar == set(beklenen) and len(tablolar) == 18
        for ad, df in beklenen.items():
            assert con.execute(f"select count(*) from {ad}").fetchone()[0] == len(df), ad
        assert con.execute("select sum(adet) from satis").fetchone()[0] == int(beklenen["satis"]["adet"].sum())
    finally:
        con.close()
    with pytest.raises(ValueError, match="Lumoda"):
        simulasyon.yayimlanan(kes, tmp_path)
    varsayilan = simulasyon.yayimlanan(lumoda)
    try:
        assert varsayilan.is_file()
    finally:
        import shutil
        shutil.rmtree(varsayilan.parent, ignore_errors=True)


# ---------------------------------------------------------------------------
# TAM (denetleyici koşar)
# ---------------------------------------------------------------------------


@pytest.mark.veri
@pytest.mark.yavas
def test_esdegerlik_tam(tmp_path):
    """Yol 0, `carpan=None` → yayımlanan biçimi yayımlanan v4: 18 tablonun satır sayıları ve Σ satış
    adedi DuckDB'deki yayımlanan veriyle birebir (bir TAM koşu, ~4 dk, ~8 GB; önbellekte)."""
    from perakende_analitik import kaynak
    if not Path(kaynak.VARSAYILAN_YOL).exists():
        pytest.skip("yayımlanan v4 yok (PERAKENDE_V4_DB)")
    k = simulasyon.kos("lumoda", yol=0, carpan=None, parametreler={}, tembel=True)
    print(f"\nkoşu: {'önbellekten' if k.onbellekten else 'yeni'}; motor {k.meta.get('motor_sn')} sn, "
          f"toplam {k.meta.get('sure_sn')} sn; tepe bellek {k.meta.get('tepe_bellek_gb')} GB")
    yol = simulasyon.yayimlanan(k, tmp_path)
    a, b = duckdb.connect(str(yol), read_only=True), kaynak.baglan()
    try:
        tablolar = sorted(r[0] for r in a.execute("select table_name from information_schema.tables").fetchall())
        assert len(tablolar) == 18
        for ad in tablolar:
            assert (a.execute(f"select count(*) from {ad}").fetchone()[0]
                    == b.execute(f"select count(*) from {ad}").fetchone()[0]), ad
        assert (int(a.execute("select sum(adet) from satis").fetchone()[0])
                == int(b.execute("select sum(adet) from satis").fetchone()[0]))
    finally:
        a.close()
        b.close()
    assert sorted(k.kayitlar) == ["ilk_dagitim", "markdown", "rpt"]

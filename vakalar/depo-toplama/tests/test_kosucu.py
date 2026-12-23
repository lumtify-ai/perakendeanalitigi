"""Koşucu: önbellek anahtarı, sürdürme, plan bütünlüğü ve hatada durma. Oyuncak veri, süreç havuzsuz."""

import dataclasses
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

import rapor

from toplama_opt import girdi, kollar, kosucu, olcu, parca
from toplama_opt import sabitler as s
from toplama_opt.ayar import Ayar

PENCERELER = {"kal": ("2023-03-04", "2023-03-05"), "manset": ("2023-03-06", "2023-03-07")}
K4 = Ayar(dalga_dk=60, son_dk=30, aksam_dalga_dk=120, aksam_ertele=True)


@pytest.fixture
def kucuk_izgara(monkeypatch):
    """Kalibrasyonun ızgaraları ikişer ayar: uçtan uca koşu saniyeler sürsün."""
    for ad, ayarlar in (("K2", (Ayar(n=3), Ayar(n=10))), ("K3", (Ayar(dalga_dk=30), Ayar())),
                        ("K4", (K4, dataclasses.replace(K4, aksam_ertele=False)))):
        monkeypatch.setitem(kollar.KOLLAR, ad, dataclasses.replace(kollar.KOLLAR[ad], ayarlar=ayarlar))


def kur(oyuncak, dizin, **ek):
    satirlar = []
    k = kosucu.Kosucu(dizin, isci=0, oku=lambda bas, bit: oyuncak, yayim=None, veri_kimligi="x", pencereler=PENCERELER,
                      gunluk=satirlar.append, **ek)
    k.satirlar = satirlar
    return k


def test_ozet_butun_pencere(oyuncak, tmp_path):
    """Koşucunun toplamı, pencereyi tek seferde ölçmekle aynı."""
    k = kur(oyuncak, tmp_path)
    k.hazirla("t", "manset", [parca.KolIsi("K4", K4, ((1, 10.0), (1, 30.0)))])
    plan = kollar.KOLLAR["K4"].planla(girdi.kol_girdisi(oyuncak, *PENCERELER["manset"]), K4)
    for sn in (10.0, 30.0):
        o = olcu.olc(plan, olcu.pencere_verisi(oyuncak, *PENCERELER["manset"], sn), 1)
        assert k.ozet("manset", "K4", K4, 1, sn)["toplayici_saat"] == pytest.approx(o["toplayici_saat"], rel=1e-12)
    with pytest.raises(FileNotFoundError, match="ölçüm yok"):
        k.ozet("manset", "K4", K4, 2)


def test_surdurme(oyuncak, tmp_path, monkeypatch):
    """Var olan ölçüm yeniden yapılmaz; eklenen ölçüm aynı plana eklenir, plan değişmişse koşu durur."""
    kur(oyuncak, tmp_path).hazirla("t", "manset", [parca.KolIsi("K1", Ayar(), ((0, 10.0),))])
    say = []
    asil = olcu.ayrintili
    monkeypatch.setattr(olcu, "ayrintili", lambda p, v, yol: say.append(yol) or asil(p, v, yol))
    k = kur(oyuncak, tmp_path)
    k.hazirla("t", "manset", [parca.KolIsi("K1", Ayar(), ((0, 10.0), (1, 10.0)))])
    assert say == [1]
    k.hazirla("t", "manset", [parca.KolIsi("K1", Ayar(), ((0, 10.0), (1, 10.0)))])
    assert say == [1] and "önbellekte" in k.satirlar[-1]
    y, = tmp_path.glob("olcum/*/manset/*/K1_*.json")
    d = json.loads(y.read_text(encoding="utf-8"))
    y.write_text(json.dumps(d | {"plan": "baska"}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="başka plan"):
        kur(oyuncak, tmp_path).hazirla("t", "manset", [parca.KolIsi("K1", Ayar(), ((2, 10.0),))])


def test_yarim_dosya_kalmaz(oyuncak, tmp_path, monkeypatch):
    """Ölçüm sırasında ölen koşu yarım dosya bırakmaz; sonraki koşu tamamlar."""
    asil = olcu.ayrintili
    monkeypatch.setattr(olcu, "ayrintili", lambda p, v, yol: 1 / 0 if yol == 1 else asil(p, v, yol))
    is_ = [parca.KolIsi("K0", Ayar(), ((0, 10.0),)), parca.KolIsi("K1", Ayar(), ((0, 10.0), (1, 10.0)))]
    with pytest.raises(ZeroDivisionError):
        kur(oyuncak, tmp_path).hazirla("t", "manset", is_)
    assert [y.name[:2] for y in tmp_path.glob("olcum/*/manset/*/*")] == ["K0"]
    monkeypatch.setattr(olcu, "ayrintili", asil)
    k = kur(oyuncak, tmp_path)
    k.hazirla("t", "manset", is_)
    assert k.ozet("manset", "K1", Ayar(), 1)["gun"] == 2


def test_plan_butunlugu(oyuncak, tmp_path, monkeypatch):
    """Bir parçanın planı bir siparişi düşürürse (motor görmez) defterin satır özeti tutmaz, koşu durur."""
    asil = parca.parca_plani

    def eksik(*a, **k):
        p = asil(*a, **k)
        return p[p.emir_id != p.emir_id.iloc[-1]].reset_index(drop=True)

    monkeypatch.setattr(parca, "parca_plani", eksik)
    with pytest.raises(RuntimeError, match="tam bir kez"):
        kur(oyuncak, tmp_path).hazirla("t", "manset", [parca.KolIsi("K1", Ayar(), ((0, 10.0),))])


def test_onbellek_anahtari(monkeypatch):
    """Anahtarlar kod ve veri değişince değişir; ölçüm kodu grup defterini, koşucu kodu ölçümleri eskitmez.
    Kol anahtarı `tam` dışındaki bütün kol modüllerini, ölçüm anahtarı motorun `toplama.py`'sini kapsar."""
    a = kosucu.anahtarlar("x")
    assert kosucu.anahtarlar("x") == a and kosucu.anahtarlar("y")["veri"] != a["veri"]
    asil = kosucu._kaynak

    def degisen(ad):
        monkeypatch.setattr(kosucu, "_kaynak", lambda m: asil(m) + (b"#" if m.__name__ == ad else b""))
        return {k for k, v in kosucu.anahtarlar("x").items() if v != a[k]}

    for m in s.KOL_MODULLERI:
        assert degisen(f"toplama_opt.{m}") == ({"kosu"} if m == "tam" else {"kol"}), m
    for ad in ("toplama_opt.olcu", "toplama_opt.parca", "perakende_veri.lojistik.toplama", "perakende_veri.lojistik.gizli"):
        assert degisen(ad) == {"olcum"}, ad
    for ad in ("toplama_opt.kosucu", "toplama_opt.hikaye", "toplama_opt.kalibrasyon"):
        assert degisen(ad) == {"kosu"}, ad


ANA = """
import os, sys, time
from toplama_opt import kosucu
def is_(dizin):
    for i in range(300):
        open(os.path.join(dizin, "nabiz"), "w").write(str(i))
        time.sleep(0.1)
if __name__ == "__main__":
    open(os.path.join(sys.argv[1], "ana"), "w").write(str(os.getpid()))
    kosucu.Kosucu(sys.argv[1], 1, veri_kimligi="x")._kos("t", [("a", 1.0, (is_, sys.argv[1]))])
"""


def test_ana_surec_oldurulunce_isci_kapanir(tmp_path):
    """İşçi, işinin ortasında bile ana süreçle birlikte kapanır: nabzı durur."""
    (tmp_path / "ana.py").write_text(ANA, encoding="utf-8")
    kok = str(Path(__file__).parents[1])
    ana = subprocess.Popen([sys.executable, str(tmp_path / "ana.py"), str(tmp_path)], env=os.environ | {"PYTHONPATH": kok})
    nabiz, son = tmp_path / "nabiz", time.time() + 30
    while not nabiz.exists() and time.time() < son:
        time.sleep(0.1)
    assert nabiz.exists()
    os.kill(int((tmp_path / "ana").read_text()), signal.SIGTERM)  # Windows'ta sürecin kendisini sonlandırır
    ana.wait(10)
    time.sleep(1)
    once = nabiz.stat().st_mtime_ns
    time.sleep(1)
    assert nabiz.stat().st_mtime_ns == once


def test_eski_kalibrasyon_reddedilir(oyuncak, tmp_path, kucuk_izgara):
    k = kur(oyuncak, tmp_path)
    with pytest.raises(FileNotFoundError, match="kalibre"):
        k.kalibrasyon()
    kosucu.blok_kalibre(k)
    assert k.kalibrasyon()["kollar"]["K4"]["ayar"]["son_dk"] == 30
    y = tmp_path / "kalibrasyon.json"
    d = json.loads(y.read_text(encoding="utf-8"))
    y.write_text(json.dumps(d | {"anahtar": "eski"}), encoding="utf-8")
    with pytest.raises(ValueError, match="kalibre"):
        kur(oyuncak, tmp_path).kalibrasyon()


def test_sinir_kolu(oyuncak, tmp_path, monkeypatch):
    """Sipariş sınırı gruplayan bir kolu ister: manşet yoksa ya da gruplamayan K1 ise K5."""
    k = kur(oyuncak, tmp_path)
    monkeypatch.setattr(k, "manset", dict)
    monkeypatch.setattr(k, "ayarlar", lambda: dict.fromkeys(s.KOL_SIRASI, Ayar()))
    for manset, beklenen in ((None, "K5"), ("K1", "K5"), ("K2", "K2"), ("K5", "K5")):
        monkeypatch.setattr(olcu, "manset_kolu", lambda o, m=manset: (m, []))
        assert k._sinir_ayarlari()[0] == beklenen


def test_main_hatada_durur(tmp_path, monkeypatch, capsys):
    """Motor hatası günlüğe yazılır, sonraki blok koşmaz, çıkış kodu 1."""
    kosan = []

    def patlar(k):
        raise ValueError("planda eksik satir")

    monkeypatch.setattr(kosucu, "BLOKLAR", {"kalibre": patlar, "manset": lambda k: kosan.append(1)})
    assert kosucu.main(["kalibre", "manset", "--dizin", str(tmp_path)]) == 1
    gunluk = (tmp_path / "kosu.log").read_text(encoding="utf-8")
    assert "HATA" in gunluk and "planda eksik satir" in gunluk and not kosan


def test_bloklar_uctan_uca(oyuncak, tmp_path, kucuk_izgara, monkeypatch, capsys):
    """Bütün bloklar oyuncak pencerelerde; `olc` kol koşmadan `kosu.json` yazar ve korunumlar tutar."""
    monkeypatch.setattr(s, "TAM_ORNEK", 3)
    # "yayımlanan" tablo: Lumoda'nın dört gününün yol 0 ölçümü
    pencere = ("2023-03-04", "2023-03-07")
    (tmp_path / "yayim" / "parquet").mkdir(parents=True)
    k0 = kollar.KOLLAR["K0"].planla(girdi.kol_girdisi(oyuncak, *pencere), Ayar())
    olcu.ayrintili(k0, olcu.pencere_verisi(oyuncak, *pencere, 0), 0).tur.to_parquet(tmp_path / "yayim/parquet/toplama_gerceklesen.parquet")
    k = kur(oyuncak, tmp_path)
    k.yayim = tmp_path / "yayim"
    with pytest.raises(FileNotFoundError):
        kosucu.blok_olc(k)
    for ad in ("kalibre", "manset", "duyarlilik", "sinir", "ucyil", "tam", "sonradan", "ayristir"):
        kosucu.BLOKLAR[ad](k)
    man = k.manset()
    assert set(man) == set(s.KOL_SIRASI) and all(sorted(o) == list(s.YOLLAR) for o in man.values())
    assert len({o[y]["emir"] for o in man.values() for y in o}) == 1
    d = k.duyarlilik()
    bas = olcu.manset_kolu(man)[0]
    assert set(d) == {"K2", "K5"} | ({bas} if bas else set())
    assert set(d["K2"]) == {float(x) for x in s.AYIRMA_IZGARA} and d["K2"][10.0] == man["K2"]
    assert d["K2"][60.0][0]["toplayici_saat"] > d["K2"][0.0][0]["toplayici_saat"]
    kol, sinir = k.sinir()
    assert kol == (bas or "K5") and list(sinir) == list(s.SINIR_IZGARA) and sinir[20] == man[kol]
    u = k.ikibinuc()
    assert set(u) == set(s.KOL_SIRASI) and sorted(u["K0"]) == list(s.YOLLAR)
    kosucu.blok_olc(k)
    demo = json.loads((tmp_path / "demo.json").read_text(encoding="utf-8"))
    assert {ad: x["gecti"] for ad, x in demo["kollar"].items()} == {ad: ad == "K0" or ad in olcu.manset_kolu(man)[1] for ad in demo["kollar"]}
    assert all(x["manset_gec"] == {"magaza": man[ad][0]["kesimi_kacan_magaza"], "online": man[ad][0]["kesimi_kacan_online"]}
               for ad, x in demo["kollar"].items())
    monkeypatch.setattr(rapor.kosucu, "anahtarlar", lambda: k.anahtarlar)
    kod = rapor.main(["--kosu", str(tmp_path / "kosu.json")])
    c = capsys.readouterr()
    assert kod == 0, c.err
    assert "=== KORUNUM ===" in c.out and "tuttu: Lumoda'nın yol 0 ölçümü yayımlanan" in c.out

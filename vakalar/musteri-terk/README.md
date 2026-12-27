# Müşteri terk tahmini

Altı aydır gelmeyen müşteri gitmiş midir, elli bin kişilik bir listeye kim girmeli ("Müşteri Terk Tahmini" dizisi)? Vaka v4
CRM tablolarının yayımlanan sürümünü okur; üreteç (`veri/`) değiştirilmez.

**Kurulum.** Karar günü 2024-12-31, geçmiş 365 gün, ufuk 365 gün. Öğrenen yöntemler bir yıl öncesinden öğrenir. Yöntemler yalnız
karar gününe kadarki fişleri okur (`tests/test_sizinti.py`).

| terim | ne |
|---|---|
| gelmedi | ufukta kimlikli satış fişi yok; yayımlanan veriden okunur |
| bıraktı | üretecin gizli kaydındaki terk günü; yalnız hakem okur, yöntemlere ve listelere girmez |

**Yöntemler.** sessizlik · kendi ritmi (sessizlik ÷ ortalama aralık) · klasik model (Pareto/NBD, sonucu görmez) · lojistik regresyon ·
karar ağaçları (HistGradientBoosting) · tavan (`bilgili`: gizli kayıttaki bırakma, ziyaret hızı ve kart olasılığı).

**Listeler.** Taban `kural_harcama` (180+ gündür gelmeyenlerin en çok harcayanları), manşet `sessizlik_x` (sessizlik × geçen 365 günün
net harcaması), `agac_x` makine öğrenmesinin eklediğini gösterir. Manşet ve taban koddan önce spec'e yazıldı; 90 ve 120 günlük eşikler
kazancın kaynağını ayırmak içindir.

**Hakem.** `hakem_uret.py` üreteci aynı tohumla yeniden koşar ve kimlikli fişlerin yayımlananla (müşteri, gün, kanal, tip) birebir tuttuğunu
denetler; tutmazsa analiz durur. Online liste, yorum ve kargo adımları atlanır, onlar ziyareti ve terki etkilemez.

**Sınırlar.** Veride müşteriye özel mesaj ya da kupon yok (herkese açık kampanyalar var): listenin ulaştığı para ölçülür, geri kazanılan para ölçülmez. Kupon tutarı varsayımdır ve geri
kazanılanın, aynı listeden kendiliğinden gelen kadar harcayacağı kabul edilir. 180 gün kuralını biz koyduk, Lumoda'nın verisinde böyle bir
kural yok. Üretecin terk kuralı (ay başında sabit olasılık, tetikleyicilerle çarpılır) Pareto/NBD'nin varsayımına yakındır; klasik modelin
iyi çıkmasında bunun payı olabilir. Bırakma hızının dağılımı (s, beta) bu veriden
belirlenemiyor: olabilirlik o yönde neredeyse düz, beta arama sınırında duruyor. Tahmini etkilemiyor (s = 1'e sabitlenince AUC 0,756), ama
parametreler "müşteriler aynı hızla bırakıyor" diye okunmaz; gizli kayıttaki olasılık müşteriden müşteriye çok değişiyor. `musteri.ev_magaza_id` son durumu taşır (aynı ilde açık mağaza varsa
kapanan mağazanın müşterilerinin bir kısmı taşınmıştır), kullanılmaz; mağaza fişlerden bulunur. Hikâyedeki seyrek gelen müşteri, sonradan geldiği
bilinerek seçildi (rapor SAHNE).

## Kurulum ve koşu

Python 3.12. Windows, vaka dizininden (`vakalar/musteri-terk`):

```
python -m venv .venv
.venv/Scripts/python -m pip install numpy==2.5.4 pandas==2.3.3 duckdb==1.5.6 pyarrow==26.0.0 scipy==1.18.1 scikit-learn==1.7.2
.venv/Scripts/python -m pip install -e ../ortak
.venv/Scripts/python -m pip install -e ".[dev]"

../../veri/.venv/Scripts/python -m musteri_terk.hakem_uret       # gizli kayıt (cikti/hakem; ~26 dk, ~5 GB bellek)
.venv/Scripts/python -m musteri_terk.analiz                      # puan, kararlilik, olcu (~50 dk; adım adı verilirse yalnız o)
PYTHONIOENCODING=utf-8 .venv/Scripts/python rapor.py > cikti/rapor.txt
PYTHONIOENCODING=utf-8 .venv/Scripts/python sayi_denetimi.py     # yazılardaki her sayı raporda mı
PYTHONIOENCODING=utf-8 .venv/Scripts/python senaryolar.py        # sitenin demo dosyası
.venv/Scripts/python -m pytest                                   # küçük örnekler, ~4 dk
```

Veri başka yerdeyse `PERAKENDE_CRM` (v4_crm/parquet) ve `PERAKENDE_V4_PARQUET` (v4/parquet) ortam değişkenleriyle gösterilir.

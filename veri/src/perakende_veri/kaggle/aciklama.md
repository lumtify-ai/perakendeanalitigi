**Lumoda** is a fictional, mid-sized fashion retail chain, simulated end to end: 84 physical stores and an online channel, one central warehouse, 18 suppliers and three years of daily operations (2023-01-01 to 2025-12-31). The data is **fully synthetic**. It contains no real company, customer or personal data.

It is the dataset behind every case study on [perakendeanalitigi.com](https://perakendeanalitigi.com/?k=kaggle), a Turkish site on retail analytics: allocation, replenishment, store transfers, repeat orders, markdowns and lost sales.

## Why this dataset?

Most public retail datasets are one table of sales. Real merchandising decisions need more, and they need the parts that make real data hard:

- **Stock, not just sales.** Monday store stock snapshots, a daily warehouse stock and every shipment (initial allocation, replenishment, transfers, outlet flow, store openings and closures).
- **Censored demand.** When a SKU is off the shelf, demand is simply not recorded. The stock table tells you how many days each SKU was actually in stock, so the true rate of sale can be estimated. The lost sales themselves are not published, as in real life.
- **Endogenous prices.** Markdowns follow Lumoda's own sell-through rule; campaigns are exogenous. A naive price–demand regression gets elasticity wrong.
- **Substitution and cannibalisation.** Part of a stocked-out item's demand moves to a neighbour; stores carrying more options sell less per option.
- **A full product hierarchy.** Model → option (model × colour) → SKU (option × size): 1,870 options, 8,506 SKUs, size sets and standard packs.
- **Supply side.** Suppliers with lead times and MOQs, initial buys, repeat orders (RPT), planned vs actual deliveries and quality control.
- **Plans.** Merchandise financial plan, range plan and store targets. The plans are deliberately naive.
- **Hidden store differences.** Stores differ on climate, income, customer profile and location; only observable attributes are published. Clustering partly recovers the segments.
- **Deliberate dirty records.** 200 duplicated sales rows, 120 zero-revenue sales, 150 ghost-stock rows, 40 one-sided transfers.
- **A CRM layer.** 2.1 million identified customers, 16.8 million receipts (31.9 million lines), online list impressions, clicks and purchases, a 13-week online event log and 78,071 product reviews (Turkish text). Receipt lines reconcile to the clean retail sales.

## Files

All files are Parquet. Column names are Turkish, so that they match the code and articles on the site; **every column has an English description** in the data explorer.

**Retail layer (18 tables)**

| Group | Tables |
|---|---|
| Dimensions | `magaza` (stores), `magaza_olay` (store events), `urun` (SKUs), `paket` (packs), `tedarikci` (suppliers), `sezon` (seasons), `takvim` (calendar), `kampanya` (campaigns) |
| Plans | `mfp_plan`, `range_plan`, `magaza_plan` |
| Supply | `siparis` (orders), `kalite_kontrol` (quality control) |
| Movements | `satis` (daily sales, 18.0M rows), `fiyat` (weekly markdowns), `stok` (store stock, 10.3M), `depo_stok` (warehouse stock, 4.6M), `sevkiyat` (shipments, 3.7M) |

**CRM layer (6 tables)**: `musteri` (customers), `fis` (receipts), `fis_satir` (receipt lines), `online_liste_gunluk` (daily list funnel), `online_olay` (online event log), `yorum` (reviews).

Keys are shared across layers: `urun_id`, `option_id`, `magaza_id`, `kampanya_id`.

## A few words you will need

| Turkish | English |
|---|---|
| satış / adet / tutar | sales / units / revenue |
| mağaza / depo | store / warehouse |
| stok / stoklu gün | stock / in-stock days |
| sevkiyat / sipariş | shipment / purchase order |
| indirim / kampanya | discount, markdown / promotion |
| sezon / dalga | season / delivery wave |
| beden | size |
| müşteri / fiş | customer / receipt |

The full glossary (Turkish) is at [perakendeanalitigi.com/sozluk](https://perakendeanalitigi.com/sozluk/?k=kaggle): for example [STR](https://perakendeanalitigi.com/sozluk/str/?k=kaggle), [rate of sale](https://perakendeanalitigi.com/sozluk/ros/?k=kaggle) and [safety stock](https://perakendeanalitigi.com/sozluk/safety-stock/?k=kaggle).

## Things to watch

- Negative `adet` in `satis` and `fis_satir` are returns.
- `stok` is a Monday-morning snapshot; `stoklu_gun` counts the in-stock days of the previous 7 days. Divide sales by in-stock days, not by calendar days.
- Season AW25's markdown and exit fall after the window; AW22 is warm-up.
- Exited seasonal stock returns to the warehouse and is never sold again.
- An empty `varis_tarihi` in `sevkiyat` is either still in transit at the end of the window or a dirty one-sided transfer (`elle_transfer`).

## Ideas

Forecast demand with censored sales. Allocate a new season's initial buy to stores. Decide a weekly replenishment from a limited warehouse. Find broken size sets and fix them with transfers. Decide which items deserve a repeat order. Build a markdown calendar. Cluster stores. Estimate lost sales. Segment customers, measure retention, or rank products in online lists.

Each of these is a case on [perakendeanalitigi.com](https://perakendeanalitigi.com/?k=kaggle), with open code on [GitHub](https://github.com/lumtify-ai/perakendeanalitigi).

## Source, versions and licence

This is version **v4**. The generator is open source (MIT) on [GitHub](https://github.com/lumtify-ai/perakendeanalitigi); the same data is also published there as CSV and a single DuckDB file. The data is licensed **CC BY 4.0**. Please cite as:

> Lumtify, *Lumoda: Synthetic Fashion Retail Dataset (v4)*, perakendeanalitigi.com, https://perakendeanalitigi.com/veri-seti/

---

**Türkçe.** Lumoda, perakendeanalitigi.com'daki bütün vakaların kullandığı sentetik moda perakende veri setidir: 84 mağaza ve online kanal, 2023–2025, 8.506 SKU, 18 tedarikçi, sonlu bir depo ve bir CRM katmanı. Tablo ve sütun adları sitedeki kodla aynıdır. Ayrıntılı Türkçe tanıtım: [perakendeanalitigi.com/veri-seti](https://perakendeanalitigi.com/veri-seti/?k=kaggle).

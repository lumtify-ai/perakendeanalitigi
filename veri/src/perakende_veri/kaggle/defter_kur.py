"""Builds the Lumoda starter notebook (cells only; execution is a separate step)."""
import sys
import nbformat as nbf

md = nbf.v4.new_markdown_cell
code = nbf.v4.new_code_cell

cells = [
    md("""# Lumoda starter: the demand you cannot see

Lumoda is a synthetic fashion retail chain: 84 stores and an online channel, three years of daily operations, 8,506 SKUs, a warehouse, suppliers, plans and a CRM layer. Everything is simulated, so nothing here is real company or customer data.

This notebook does three things:

1. loads the tables and shows what is there,
2. shows the trap that sits in every retail sales table: **when an item is off the shelf, its demand is not recorded**, and a sales rate computed over calendar days is too low,
3. measures how much of each completed season sold at full price.

Column names are Turkish (they match the code on [perakendeanalitigi.com](https://perakendeanalitigi.com/?k=kaggle)); the dataset page has an English description for every column."""),
    code("""from pathlib import Path
import os

import pandas as pd
import pyarrow.parquet as pq
import matplotlib.pyplot as plt

# On Kaggle the files live under /kaggle/input; elsewhere set LUMODA_DATA.
if os.environ.get("LUMODA_DATA"):
    DATA = Path(os.environ["LUMODA_DATA"])
else:
    DATA = next(Path("/kaggle/input").rglob("satis.parquet")).parent

tables = pd.DataFrame(
    [(p.stem, pq.ParquetFile(p).metadata.num_rows, len(pq.read_schema(p).names))
     for p in sorted(DATA.glob("*.parquet"))],
    columns=["table", "rows", "columns"],
).sort_values("rows", ascending=False)
tables.set_index("table")"""),
    md("""## 1. Sales over three years

`satis` holds daily sales per store and SKU; `ONL` is the online channel. Negative units are returns, so we keep positive units only."""),
    code("""sales = pd.read_parquet(DATA / "satis.parquet",
                        columns=["tarih", "magaza_id", "urun_id", "adet", "indirim_tutari"])
sales["magaza_id"] = sales["magaza_id"].astype(str)
sales["urun_id"] = sales["urun_id"].astype(str)
sold = sales[sales["adet"] > 0]

weekly = (sold.assign(channel=sold["magaza_id"].eq("ONL").map({True: "online", False: "stores"}))
              .groupby([pd.Grouper(key="tarih", freq="W-SUN"), "channel"])["adet"].sum()
              .unstack()
              .iloc[1:-1])  # the first and last weeks are partial
ax = weekly.plot(figsize=(12, 4), title="Units sold per week")
ax.set_xlabel(""); ax.set_ylabel("units")
plt.show()"""),
    md("""## 2. The trap: sales are not demand

`stok` is a Monday-morning snapshot for every store and SKU in range. Its `stoklu_gun` column counts how many of the previous seven days the SKU was actually on the shelf. On the other days the store could not sell it, so the sales table shows zero, not demand.

We attach to each snapshot the sales of the seven days before it."""),
    code("""stock = pd.read_parquet(DATA / "stok.parquet")
stock["magaza_id"] = stock["magaza_id"].astype(str)
stock["urun_id"] = stock["urun_id"].astype(str)

store_sold = sold[sold["magaza_id"] != "ONL"]
# A sale on day d belongs to the snapshot of the following Monday.
monday = store_sold["tarih"] + pd.to_timedelta(7 - store_sold["tarih"].dt.day_of_week, unit="D")
week_sales = (store_sold.assign(tarih=monday)
                         .groupby(["tarih", "magaza_id", "urun_id"])["adet"].sum()
                         .rename("sold").reset_index())

cells = stock.merge(week_sales, on=["tarih", "magaza_id", "urun_id"], how="left")
cells["sold"] = cells["sold"].fillna(0)

share = cells["stoklu_gun"].value_counts(normalize=True).sort_index()
(share * 100).round(1).rename("% of store-SKU-weeks").rename_axis("in-stock days").to_frame()"""),
    md("""Most store-SKU-weeks are fully stocked (7 days). But a large share had the SKU on the shelf **zero** days, and some had it for only part of the week. In those weeks the sales table understates demand.

### Rate of sale: calendar days vs in-stock days

The usual rate of sale (ROS) divides sales by calendar days. The honest one divides by the days the item could actually be bought. In weeks with partial stock the two differ:"""),
    code("""partial = cells[cells["stoklu_gun"].between(1, 6)]
ros_calendar = partial["sold"].sum() / (len(partial) * 7)
ros_in_stock = partial["sold"].sum() / partial["stoklu_gun"].sum()
print(f"Weeks with partial stock: {len(partial):,} ({len(partial) / len(cells):.1%} of all)")
print(f"ROS over calendar days : {ros_calendar:.3f} units/day")
print(f"ROS over in-stock days : {ros_in_stock:.3f} units/day")
print(f"In-stock ROS is {ros_in_stock / ros_calendar:.2f}x the calendar ROS")"""),
    md("""The gap is not the same for every product. Below, options are split into five equal groups by total store sales, and for each option we compare its in-stock ROS with its calendar ROS over the whole window."""),
    code("""sku_option = pd.read_parquet(DATA / "urun.parquet", columns=["urun_id", "option_id", "line", "sezon_kodu"])
by_option = (cells.merge(sku_option[["urun_id", "option_id"]], on="urun_id")
                  .groupby("option_id")
                  .agg(sold=("sold", "sum"), in_stock_days=("stoklu_gun", "sum"), weeks=("stoklu_gun", "size")))
by_option = by_option[by_option["sold"] > 0]
by_option["ratio"] = (by_option["sold"] / by_option["in_stock_days"]) / (by_option["sold"] / (by_option["weeks"] * 7))
by_option["sales group"] = pd.qcut(by_option["sold"].rank(method="first"), 5,
                                   labels=["1 slowest", "2", "3", "4", "5 fastest"])
(by_option.groupby("sales group", observed=True)["ratio"].median()
          .round(2).rename("median in-stock ROS / calendar ROS").to_frame())"""),
    md("""Every group is understated when you divide by calendar days. A replenishment rule, a safety stock or a forecast trained on calendar-day rates will send too little stock exactly where the shelf was empty, which keeps the shelf empty. The fix is cheap: use `stoklu_gun` as the denominator. Estimating the demand of the zero-stock weeks is harder; that is what the [Lost Sales series](https://perakendeanalitigi.com/is-zekasi/satis-kaybi/?k=kaggle) is about. The definition of [rate of sale](https://perakendeanalitigi.com/sozluk/ros/?k=kaggle) on the site walks through the same correction.

## 3. How much sold at full price?

In fashion the question is not only how much sold, but how much sold before the markdown. `indirim_tutari` is the total discount against the list price, so a sale with zero discount was a full-price sale. We look at the seasonal Collection line and at completed seasons only (AW22 is warm-up; AW25's markdown period falls after the window)."""),
    code("""seasonal = sold.merge(sku_option, on="urun_id")
seasonal = seasonal[(seasonal["line"] == "Collection") & seasonal["sezon_kodu"].isin(
    ["SS23", "AW23", "SS24", "AW24", "SS25"])]
seasonal["full_price_units"] = seasonal["adet"].where(seasonal["indirim_tutari"] == 0, 0)
full_price = (seasonal.groupby("sezon_kodu")[["full_price_units", "adet"]].sum()
                      .reindex(["SS23", "AW23", "SS24", "AW24", "SS25"]))
full_price["share sold at full price"] = full_price["full_price_units"] / full_price["adet"]
(full_price[["share sold at full price"]] * 100).round(1).rename(columns=lambda c: c + " (%)")"""),
    md("""Seasons differ a lot. Is it the weather, the buy, the allocation or the markdown calendar? The data has all four: `magaza_plan` and `sevkiyat` for the allocation, `fiyat` for the weekly markdowns, `kampanya` for promotions.

The site's [STR page](https://perakendeanalitigi.com/sozluk/str/?k=kaggle) explains full-price sell-through, and the [Initial Allocation series](https://perakendeanalitigi.com/allocation/ilk-sevkiyat/?k=kaggle) shows how much of it depends only on where the stock goes.

## Where to go next

- **Forecasting with censored demand:** train on in-stock days and compare with a calendar-day model.
- **Replenishment:** `depo_stok` is the limited warehouse; `sevkiyat` with `tip == "replenishment"` is what Lumoda actually did.
- **Broken size sets:** `stok` at SKU level × `paket` (the standard size ratio) shows which options are missing sizes in which store.
- **Store clustering:** stores differ on hidden segments; sales mix recovers them partly.
- **Data cleaning:** 200 duplicated sales rows, 120 zero-revenue sales, 150 ghost-stock rows and 40 one-sided transfers are planted on purpose.
- **CRM:** `fis` and `fis_satir` reconcile to the clean sales; `online_liste_gunluk` gives a full online funnel.

All case studies, with open code: [perakendeanalitigi.com](https://perakendeanalitigi.com/?k=kaggle) · [GitHub](https://github.com/lumtify-ai/perakendeanalitigi)"""),
]

nb = nbf.v4.new_notebook(cells=cells, metadata={
    "kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
    "language_info": {"name": "python"},
})
nbf.write(nb, sys.argv[1])

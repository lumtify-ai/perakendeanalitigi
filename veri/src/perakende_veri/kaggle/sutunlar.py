"""Kaggle'da yayımlanan tabloların İngilizce açıklamaları.

Sütun adları Türkçe kalır: sitedeki bütün kod ve yazılar bu adları kullanır.
Kaggle'ın sütun açıklaması alanı bu sözlüğün İngilizcesini taşır. Kaynak
v4 ve CRM README'leri (`v4/README.md`, `v4/crm/README.md`); bir sütun
eklenir ya da çıkarsa `hazirla.py` eksik ya da fazla açıklamada durur.
"""

# (katman, tablo açıklaması, {sütun: açıklama})
Tablo = tuple[str, str, dict[str, str]]

PERAKENDE = "retail"
CRM = "crm"

TABLOLAR: dict[str, Tablo] = {
    # --- Retail layer: dimensions -------------------------------------------------
    "magaza": (
        PERAKENDE,
        "Store master: 84 physical stores and the online channel (ONL). Hidden store "
        "segments (climate, income, customer profile, location) are not published.",
        {
            "magaza_id": "Store id (M001…M084, ONL for online).",
            "ad": "Store name.",
            "sehir": "City.",
            "bolge": "Region.",
            "enlem": "Latitude.",
            "boylam": "Longitude.",
            "tip": "Store type: AVM (mall), Cadde (high street), Outlet, Online.",
            "metrekare": "Selling area in square metres.",
            "kat_sayisi": "Number of floors.",
            "kapasite": "Stock capacity in units.",
            "acilis_tarihi": "Opening date.",
            "kapanis_tarihi": "Closing date; empty if the store is open at the end of the window.",
        },
    ),
    "magaza_olay": (
        PERAKENDE,
        "Store events: 6 openings, 4 closures and 2 refurbishments.",
        {
            "magaza_id": "Store id.",
            "olay": "Event: acilis (opening), kapanis (closure), tadilat (refurbishment).",
            "karar_tarihi": "Date the decision was made.",
            "olay_tarihi": "Date the event takes effect.",
            "bitis_tarihi": "End of refurbishment; empty for other events.",
        },
    ),
    "urun": (
        PERAKENDE,
        "SKU master with the product hierarchy (model → option = model × colour → SKU = "
        "option × size), season, wave, attributes, prices and supplier.",
        {
            "urun_id": "SKU id: model code – colour code – size (e.g. MDL0012-SYH-M).",
            "option_id": "Option id: model × colour (e.g. MDL0012-SYH). Planning and transfer unit.",
            "model_kodu": "Model code (design).",
            "model_adi": "Model name.",
            "ad": "Product name.",
            "marka": "Brand.",
            "cinsiyet": "Gender: Kadın (women), Erkek (men), Unisex.",
            "ust_kategori": "Top category.",
            "alt_kategori": "Sub-category.",
            "line": "Line: Collection (seasonal), Outlet, Basic, NOS (never out of stock).",
            "sezon_kodu": "Season code (SS = spring/summer, AW = autumn/winter + year); DEVAMLI for continuous items.",
            "dalga": "Delivery wave within the season (1–3); 0 for continuous items.",
            "renk": "Colour name.",
            "renk_kodu": "Colour code.",
            "beden_seti": "Size set the SKU belongs to.",
            "beden": "Size label.",
            "beden_sira": "Position of the size within its size set (1 = smallest).",
            "kumas": "Fabric.",
            "kalip": "Fit.",
            "desen": "Pattern.",
            "detay": "Design detail.",
            "detay_alani": "Where the design detail sits.",
            "fiyat_segmenti": "Price segment.",
            "alis_fiyati": "Unit purchase cost, TRY.",
            "liste_fiyati": "Full (list) retail price, TRY.",
            "lansman_tarihi": "Launch date.",
            "cikis_tarihi": "Exit date (end of the selling window).",
            "tedarikci_id": "Supplier id.",
        },
    ),
    "paket": (
        PERAKENDE,
        "Standard initial-allocation pack per size set: how many units of each size a pack holds (size ratio).",
        {
            "paket_id": "Pack id (PKT01…).",
            "beden_seti": "Size set.",
            "beden_sira": "Position of the size within the size set.",
            "adet": "Units of this size in one pack.",
        },
    ),
    "tedarikci": (
        PERAKENDE,
        "Suppliers: 10 domestic, 8 abroad. Delay, quality, cost and capacity profiles are hidden.",
        {
            "tedarikci_id": "Supplier id.",
            "ad": "Supplier name.",
            "ulke": "Country.",
            "mense": "Sourcing origin: Yerli (domestic), Yakın (nearshore), Uzak Doğu (Far East).",
            "ilk_siparis_hafta": "Lead time of the initial order, in weeks.",
            "rpt_hafta": "Lead time of a repeat order (RPT), in weeks.",
            "moq_option": "Minimum order quantity per option, units.",
            "uzmanlik": "Product specialisation.",
        },
    ),
    "sezon": (
        PERAKENDE,
        "Season and delivery-wave calendar (7 seasons × 3 waves, including warm-up AW22).",
        {
            "sezon_kodu": "Season code.",
            "dalga": "Delivery wave.",
            "lansman_tarihi": "Launch date of the wave.",
            "indirim_baslangic": "Start of the markdown period.",
            "cikis_tarihi": "Exit date of the wave.",
        },
    ),
    "takvim": (
        PERAKENDE,
        "Date dimension for the window 2023-01-01 … 2025-12-31.",
        {
            "tarih": "Date.",
            "hafta": "Week number.",
            "ay": "Month.",
            "yil": "Year.",
            "sezon": "Season: İlkbahar/Yaz (spring/summer) or Sonbahar/Kış (autumn/winter).",
            "sezon_kodu": "Season code.",
            "tatil_mi": "Public holiday flag.",
            "indirim_donemi_mi": "Markdown period flag.",
        },
    ),
    "kampanya": (
        PERAKENDE,
        "Promotions (exogenous): category, second-item and Black Friday campaigns. "
        "An empty scope field means 'all'; lists are comma separated.",
        {
            "kampanya_id": "Campaign id.",
            "tip": "Type: kategori, ikinci_urun (second item), black_friday.",
            "baslangic": "Start date.",
            "bitis": "End date.",
            "kapsam_ust_kategori": "Top categories in scope.",
            "kapsam_line": "Lines in scope.",
            "kapsam_bolge": "Regions in scope; regional campaigns do not cover online.",
            "oran": "Discount rate (0–1).",
        },
    ),
    # --- Retail layer: plans --------------------------------------------------------
    "mfp_plan": (
        PERAKENDE,
        "Merchandise financial plan by season, month, channel and top category. Deliberately "
        "naive: last year's actuals × growth target × management optimism. Units are mixed.",
        {
            "sezon_kodu": "Season code.",
            "ay": "Month (YYYY-MM).",
            "kanal": "Channel: Mağaza (stores) or Online.",
            "ust_kategori": "Top category.",
            "satis_tutari": "Planned sales, TRY.",
            "adet": "Planned sales, units.",
            "brut_marj": "Planned gross margin, TRY.",
            "donem_sonu_stok": "Planned end-of-period stock, units.",
            "otb": "Open-to-buy, units.",
        },
    ),
    "range_plan": (
        PERAKENDE,
        "Range plan: number of options, average price and depth per sub-category, price segment and line.",
        {
            "sezon_kodu": "Season code.",
            "alt_kategori": "Sub-category.",
            "fiyat_segmenti": "Price segment.",
            "line": "Line.",
            "option_sayisi": "Planned number of options.",
            "ortalama_fiyat": "Planned average price, TRY.",
            "derinlik": "Depth: initial buy per option, units.",
        },
    ),
    "magaza_plan": (
        PERAKENDE,
        "Store sales targets by season and top category; the store share of the initial allocation comes from here.",
        {
            "sezon_kodu": "Season code.",
            "magaza_id": "Store id.",
            "ust_kategori": "Top category.",
            "satis_hedefi": "Sales target, units.",
        },
    ),
    # --- Retail layer: supply -------------------------------------------------------
    "siparis": (
        PERAKENDE,
        "Supplier orders at SKU level: initial buy, repeat order (RPT) and continuous replenishment.",
        {
            "siparis_id": "Order id.",
            "tip": "Order type: ilk (initial), rpt (repeat), surekli (continuous).",
            "option_id": "Option id.",
            "urun_id": "SKU id.",
            "tedarikci_id": "Supplier id.",
            "siparis_tarihi": "Order date.",
            "planlanan_teslim": "Planned delivery date.",
            "gerceklesen_teslim": "Actual delivery date; empty if delivered after the window.",
            "adet": "Ordered units.",
        },
    ),
    "kalite_kontrol": (
        PERAKENDE,
        "Quality control, one row per delivery. The defect rate applies to the whole delivery; defective units never enter the warehouse.",
        {
            "siparis_id": "Order id.",
            "teslim_tarihi": "Delivery date.",
            "numune": "Sample size inspected.",
            "hatali": "Defective units in the sample.",
        },
    ),
    # --- Retail layer: movements ----------------------------------------------------
    "satis": (
        PERAKENDE,
        "Daily sales by store and SKU, including online (ONL). Negative units are returns. "
        "Demand lost to stock-outs is NOT recorded (censored demand). Contains deliberate dirty "
        "records: 200 duplicated rows and 120 rows with units but zero revenue.",
        {
            "tarih": "Date.",
            "magaza_id": "Store id (ONL = online).",
            "urun_id": "SKU id.",
            "adet": "Units sold; negative = return.",
            "tutar": "Net revenue, TRY.",
            "indirim_tutari": "Total discount versus list price, TRY (markdown, campaign and transaction discounts).",
            "kampanya_id": "Campaign that set the price; empty if none.",
        },
    ),
    "fiyat": (
        PERAKENDE,
        "Weekly markdown panel: option × Monday × price lane, the markdown rate at the end of the week. "
        "Markdowns follow Lumoda's own sell-through rule (endogenous); campaigns are not in this table.",
        {
            "hafta_baslangic": "Week start (Monday).",
            "option_id": "Option id.",
            "hat": "Price lane: normal, outlet, online.",
            "indirim_orani": "Markdown rate (0–1).",
        },
    ),
    "stok": (
        PERAKENDE,
        "Store stock, Monday-morning snapshot per physical store and SKU. Contains 150 'ghost stock' dirty records.",
        {
            "tarih": "Snapshot date (Monday).",
            "magaza_id": "Store id.",
            "urun_id": "SKU id.",
            "adet": "Units on hand.",
            "stoklu_gun": "In-stock days in the previous 7 days: days the SKU was on the shelf while the store was open. "
            "Use it as the denominator of the rate of sale.",
        },
    ),
    "depo_stok": (
        PERAKENDE,
        "Central warehouse stock, daily snapshot. Exited seasonal stock stays here and is never sold again.",
        {
            "tarih": "Date.",
            "urun_id": "SKU id.",
            "adet": "Units on hand.",
        },
    ),
    "sevkiyat": (
        PERAKENDE,
        "Shipments between the warehouse (DEPO) and stores, and between stores. "
        "Contains 40 one-sided transfers (empty arrival date) as dirty records.",
        {
            "tarih": "Departure date.",
            "varis_tarihi": "Arrival date; empty if still in transit at the end of the window or a dirty one-sided transfer.",
            "kaynak": "Source: store id or DEPO.",
            "hedef": "Destination: store id or DEPO.",
            "urun_id": "SKU id.",
            "adet": "Units.",
            "tip": "Shipment type: ilk_dagitim (initial allocation), replenishment, outlet_akisi, stok_devri, "
            "elle_transfer (manual transfer), acilis_transferi, kapanis_transferi, geri_yonlendirme, iade_depoya.",
            "paket_id": "Pack id; filled only for ilk_dagitim.",
        },
    ),
    # --- CRM layer ------------------------------------------------------------------
    "musteri": (
        CRM,
        "Identified customers (scanned a loyalty card or ordered online). No names, e-mails or phone numbers.",
        {
            "musteri_id": "Customer id. Not chronological; use kayit_tarihi for sign-up order.",
            "kayit_tarihi": "Sign-up date: the day of the first identified receipt.",
            "kayit_kanali": "Sign-up channel: magaza (store) or online.",
            "ev_magaza_id": "Home store after store closures.",
            "il": "Province.",
            "yas_grubu": "Age group.",
            "cinsiyet": "Gender.",
        },
    ),
    "fis": (
        CRM,
        "Sales and return receipts, stores and online. Line totals reconcile to the clean retail sales table.",
        {
            "fis_id": "Receipt id.",
            "tarih": "Date.",
            "saat": "Time, HH:MM.",
            "magaza_id": "Store id (ONL = online).",
            "musteri_id": "Customer id; empty for anonymous store receipts.",
            "kanal": "Channel: magaza (store) or online.",
            "fis_tipi": "Receipt type: satis (sale) or iade (return).",
            "adet": "Signed sum of units on the receipt.",
            "tutar": "Signed receipt total, TRY.",
            "teslim_tarihi": "Delivery date for online orders.",
        },
    ),
    "fis_satir": (
        CRM,
        "Receipt lines. Returns carry negative units, revenue and discount and point to the original sale line.",
        {
            "fis_satir_id": "Receipt line id.",
            "fis_id": "Receipt id.",
            "satir_no": "Line number on the receipt.",
            "urun_id": "SKU id.",
            "adet": "Units; negative for returns.",
            "birim_fiyat": "Net unit price paid, TRY (positive for returns too).",
            "tutar": "Net line revenue, TRY.",
            "indirim_tutari": "Line discount, TRY.",
            "kampanya_id": "Campaign id; empty if none.",
            "orijinal_fis_satir_id": "For returns, the original sale line; empty otherwise.",
        },
    ),
    "online_liste_gunluk": (
        CRM,
        "Daily online list summary: day × list × position × option with impressions, clicks, add-to-carts and purchases.",
        {
            "tarih": "Date.",
            "liste": "List: kategori:<category>:<gender>, yeni_gelenler (new in), indirim (sale) or arama:<sub-category> (search).",
            "sira": "Position in the list (first 48 shown).",
            "option_id": "Option id.",
            "gosterim": "Impressions.",
            "tiklama": "Clicks.",
            "sepete_ekleme": "Add-to-carts.",
            "satin_alma": "Purchased units.",
        },
    ),
    "online_olay": (
        CRM,
        "Event log for 13 weeks of online sessions: list views, clicks, add-to-carts and orders.",
        {
            "oturum_id": "Session id.",
            "musteri_id": "Customer id; empty for anonymous sessions.",
            "zaman": "Event timestamp.",
            "olay_tipi": "Event type: liste_goruntuleme (list view), tiklama (click), sepete_ekleme (add to cart), siparis (order).",
            "liste": "List the event happened in.",
            "sira": "Position in the list.",
            "option_id": "Option id.",
            "fis_id": "Receipt id; filled only for orders.",
        },
    ),
    "yorum": (
        CRM,
        "Product reviews on online sale lines. Ratings 1–5; review text is synthetic Turkish.",
        {
            "yorum_id": "Review id.",
            "fis_satir_id": "Receipt line the review belongs to.",
            "musteri_id": "Customer id.",
            "urun_id": "SKU id.",
            "tarih": "Review date.",
            "puan": "Rating, 1–5.",
            "metin": "Review text (Turkish).",
        },
    ),
}

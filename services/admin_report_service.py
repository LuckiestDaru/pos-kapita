from datetime import datetime, timezone
from database import db

transactions = db["transactions"]
master_stores = db["master_stores"]
master_products = db["master_products"]
master_categories = db["master_categories"]
master_promo = db["master_promo"]
promotions = master_promo
master_voucher = db["master_voucher"]
vouchers = master_voucher


def clean_text(value):
    if isinstance(value, str):
        return value.strip()
    return ""


def get_cross_store_and_promo_analytics(period="all", filter_store_id=None):
    """
    Menghasilkan laporan analitik antar cabang dan efektivitas promosi untuk ADMIN_PRODUK:
    1. Metrik Ringkasan Utama: Total SKU Aktif, Total Kategori, Promo Aktif, Voucher Aktif.
    2. Performa Antar Toko:
       - Omzet Penjualan (Hanya transaksi SUCCESS dari nilai 'grand_total' yang dibayar customer).
       - Total Transaksi (Banyaknya struk belanja).
       - Sales Per Customer / Average Basket Size (Omzet / Total Transaksi).
       - Total Item Terjual & Total Diskon yang dinikmati customer.
    3. Analitik Penggunaan Promosi:
       - Frekuensi penggunaan (times_used) dari array 'applied_promos'.
       - Senjang Harga / Total Diskon yang dinikmati customer (total_discount_amount).
       - Rincian performa per toko cabang.
    """
    clean_period = clean_text(period).lower() or "all"
    clean_filter_store = clean_text(filter_store_id)

    # 1. Hitung Ringkasan Master Data Nasional
    total_sku = master_products.count_documents({"is_active": True})
    total_categories = master_categories.count_documents({"is_active": True})
    active_promos_count = promotions.count_documents({"is_active": True})
    active_vouchers_count = vouchers.count_documents({"is_active": True})

    # 2. Filter Waktu Transaksi
    now_dt = datetime.now()
    today_str = now_dt.strftime("%Y-%m-%d")
    current_month_prefix = now_dt.strftime("%Y-%m")

    query = {"status": "SUCCESS"}
    if clean_filter_store and clean_filter_store != "all":
        query["store_id"] = clean_filter_store

    all_success_trxs = list(transactions.find(query))

    # Filter transaksi berdasarkan periode jika diminta
    filtered_trxs = []
    for trx in all_success_trxs:
        created_val = trx.get("created_at") or ""
        created_str = created_val.isoformat() if hasattr(created_val, "isoformat") else str(created_val)

        if clean_period == "today":
            if not created_str.startswith(today_str):
                continue
        elif clean_period == "month":
            if not created_str.startswith(current_month_prefix):
                continue
        filtered_trxs.append(trx)

    # 3. Laporan Kinerja Antar Toko
    all_stores = list(master_stores.find({"is_active": True}))
    store_map = {}
    for st in all_stores:
        s_id = st.get("_id") or st.get("store_id")
        store_map[s_id] = {
            "store_id": s_id,
            "store_name": st.get("store_name", s_id),
            "city": st.get("city", "-"),
            "total_revenue": 0.0,
            "total_transactions": 0,
            "total_items_sold": 0,
            "total_discount_given": 0.0,
            "sales_per_customer": 0.0
        }

    total_national_revenue = 0.0
    total_national_transactions = 0
    total_national_items = 0

    # 4. Agregasi Penggunaan Promo
    promo_stats = {}
    # Cache produk untuk kalkulasi senjang harga (base_price - average_cost)
    prod_cache = {
        pr["_id"]: (float(pr.get("base_price", 0.0)), float(pr.get("average_cost", 0.0)))
        for pr in master_products.find()
    }

    # Inisialisasi seluruh promo yang ada
    all_promos_list = list(promotions.find({}))
    for p in all_promos_list:
        p_id = p.get("_id") or p.get("promo_id")
        conds = p.get("conditions", [])
        involved_ids = [c.get("product_id") for c in conds if c.get("product_id")]
        if not involved_ids:
            involved_ids = p.get("involved_product_ids", [])

        total_base = 0.0
        total_cost = 0.0
        for pid in involved_ids:
            if pid in prod_cache:
                b_pr, a_cs = prod_cache[pid]
                total_base += b_pr
                total_cost += a_cs
        senjang_harga = round(max(0.0, total_base - total_cost), 2)

        promo_stats[p_id] = {
            "promo_id": p_id,
            "promo_name": p.get("promo_name", p_id),
            "tier": p.get("priority_tier", p.get("tier", 1)),
            "reward_type": p.get("reward_type", "DISCOUNT"),
            "is_active": p.get("is_active", True),
            "valid_from": p.get("valid_from", "-"),
            "valid_until": p.get("valid_until", "-"),
            "times_used": 0,
            "total_discount_amount": 0.0,
            "senjang_harga": senjang_harga,
            "store_breakdown": {}
        }

    for trx in filtered_trxs:
        s_id = trx.get("store_id")
        # Nilai uang riil yang dibayar oleh customer adalah grand_total
        grand_total = float(trx.get("grand_total", 0.0))
        items_count = sum(int(it.get("qty", 1)) for it in trx.get("items", []))
        promo_disc = float(trx.get("total_promo_discount", 0.0))
        vch_disc = float(trx.get("voucher_discount", 0.0))

        total_national_revenue += grand_total
        total_national_transactions += 1
        total_national_items += items_count

        if s_id not in store_map:
            store_map[s_id] = {
                "store_id": s_id,
                "store_name": s_id,
                "city": "-",
                "total_revenue": 0.0,
                "total_transactions": 0,
                "total_items_sold": 0,
                "total_discount_given": 0.0,
                "sales_per_customer": 0.0
            }

        st_obj = store_map[s_id]
        st_obj["total_revenue"] += grand_total
        st_obj["total_transactions"] += 1
        st_obj["total_items_sold"] += items_count
        st_obj["total_discount_given"] += (promo_disc + vch_disc)

        # Proses rincian applied_promos
        for ap in trx.get("applied_promos", []):
            p_id = ap.get("promo_id")
            disc_amt = float(ap.get("discount_amount", 0.0))
            if not p_id:
                continue

            if p_id not in promo_stats:
                promo_stats[p_id] = {
                    "promo_id": p_id,
                    "promo_name": ap.get("promo_name", p_id),
                    "tier": ap.get("tier", 1),
                    "reward_type": ap.get("reward_type", "DISCOUNT"),
                    "is_active": True,
                    "valid_from": "-",
                    "valid_until": "-",
                    "times_used": 0,
                    "total_discount_amount": 0.0,
                    "store_breakdown": {}
                }

            p_entry = promo_stats[p_id]
            p_entry["times_used"] += 1
            p_entry["total_discount_amount"] += disc_amt

            if s_id not in p_entry["store_breakdown"]:
                p_entry["store_breakdown"][s_id] = {
                    "store_id": s_id,
                    "store_name": store_map.get(s_id, {}).get("store_name", s_id),
                    "times_used": 0,
                    "discount_amount": 0.0
                }
            p_entry["store_breakdown"][s_id]["times_used"] += 1
            p_entry["store_breakdown"][s_id]["discount_amount"] += disc_amt

    # Hitung sales_per_customer (average basket size) untuk setiap toko
    stores_list = []
    for s_id, data in store_map.items():
        trx_count = data["total_transactions"]
        rev = data["total_revenue"]
        data["total_revenue"] = round(rev, 2)
        data["total_discount_given"] = round(data["total_discount_given"], 2)
        data["sales_per_customer"] = round(rev / trx_count, 2) if trx_count > 0 else 0.0
        stores_list.append(data)

    stores_list.sort(key=lambda x: x["total_revenue"], reverse=True)

    # Format daftar promo analytics
    promos_analytics_list = []
    for p_id, p_data in promo_stats.items():
        p_data["total_discount_amount"] = round(p_data["total_discount_amount"], 2)
        # Urutkan store breakdown
        p_data["store_breakdown_list"] = list(p_data["store_breakdown"].values())
        promos_analytics_list.append(p_data)

    national_avg_basket = (
        round(total_national_revenue / total_national_transactions, 2)
        if total_national_transactions > 0
        else 0.0
    )

    return {
        "period": clean_period,
        "filter_store_id": clean_filter_store or "all",
        "summary": {
            "total_sku": total_sku,
            "total_categories": total_categories,
            "active_promos_count": active_promos_count,
            "active_vouchers_count": active_vouchers_count,
            "total_national_revenue": round(total_national_revenue, 2),
            "total_national_transactions": total_national_transactions,
            "total_national_items": total_national_items,
            "national_avg_basket": national_avg_basket
        },
        "stores_performance": stores_list,
        "promos_analytics": promos_analytics_list
    }, None


def get_product_sales_analytics(period="all", filter_store_id=None):
    """
    Laporan Penjualan Detail Per-Produk untuk ADMIN_PRODUK:
    - Agregasi seluruh transaksi SUCCESS berdasarkan periode & filter cabang toko.
    - Menghitung Qty Terjual, Nilai Omzet, Total HPP Modal, Margin Rupiah, dan Margin Persentase.
    - Menyediakan breakdown penjualan per toko untuk setiap produk.
    """
    clean_period = clean_text(period).lower() or "all"
    clean_filter_store = clean_text(filter_store_id) or "all"

    all_products = list(master_products.find({}))
    all_categories = {c["_id"]: c.get("category_name", "-") for c in master_categories.find({})}
    all_stores = {s["_id"]: s.get("store_name", s["_id"]) for s in master_stores.find({})}

    query = {"status": "SUCCESS"}
    if clean_filter_store != "all":
        query["store_id"] = clean_filter_store

    now_dt = datetime.now()
    today_str = now_dt.strftime("%Y-%m-%d")
    current_month_prefix = now_dt.strftime("%Y-%m")

    all_trxs = list(transactions.find(query))
    filtered_trxs = []
    for trx in all_trxs:
        created_val = trx.get("created_at") or ""
        created_str = created_val.isoformat() if hasattr(created_val, "isoformat") else str(created_val)

        if clean_period == "today":
            if not created_str.startswith(today_str):
                continue
        elif clean_period == "month":
            if not created_str.startswith(current_month_prefix):
                continue
        filtered_trxs.append(trx)

    product_map = {}
    for p in all_products:
        pid = p["_id"]
        cat_id = p.get("category_id", "")
        base_price = float(p.get("base_price", 0.0))
        average_cost = float(p.get("average_cost", 0.0))
        product_map[pid] = {
            "product_id": pid,
            "_id": pid,
            "product_name": p.get("product_name", pid),
            "category_id": cat_id,
            "category_name": all_categories.get(cat_id, "-"),
            "base_price": base_price,
            "average_cost": average_cost,
            "is_active": p.get("is_active", True),
            "total_qty_sold": 0,
            "total_revenue": 0.0,
            "total_cogs": 0.0,
            "gross_profit": 0.0,
            "margin_pct": 0.0,
            "stores_breakdown": {}
        }

    total_qty_sold_all = 0
    total_revenue_all = 0.0
    total_cogs_all = 0.0

    for trx in filtered_trxs:
        s_id = trx.get("store_id", "HQ")
        s_name = all_stores.get(s_id, s_id)

        for it in trx.get("items", []):
            pid = it.get("product_id")
            if not pid:
                continue

            qty = int(it.get("qty", 1))
            line_gross = float(it.get("line_gross", qty * float(it.get("base_price", 0.0))))
            it_cost = float(it.get("average_cost", 0.0))

            if pid not in product_map:
                product_map[pid] = {
                    "product_id": pid,
                    "_id": pid,
                    "product_name": it.get("product_name", pid),
                    "category_id": "",
                    "category_name": "-",
                    "base_price": float(it.get("base_price", 0.0)),
                    "average_cost": it_cost,
                    "is_active": True,
                    "total_qty_sold": 0,
                    "total_revenue": 0.0,
                    "total_cogs": 0.0,
                    "gross_profit": 0.0,
                    "margin_pct": 0.0,
                    "stores_breakdown": {}
                }

            entry = product_map[pid]
            if entry["average_cost"] == 0 and it_cost > 0:
                entry["average_cost"] = it_cost

            cogs_line = qty * entry["average_cost"]

            entry["total_qty_sold"] += qty
            entry["total_revenue"] += line_gross
            entry["total_cogs"] += cogs_line

            total_qty_sold_all += qty
            total_revenue_all += line_gross
            total_cogs_all += cogs_line

            if s_id not in entry["stores_breakdown"]:
                entry["stores_breakdown"][s_id] = {
                    "store_id": s_id,
                    "store_name": s_name,
                    "qty_sold": 0,
                    "revenue": 0.0
                }
            entry["stores_breakdown"][s_id]["qty_sold"] += qty
            entry["stores_breakdown"][s_id]["revenue"] += line_gross

    product_list = []
    for pid, data in product_map.items():
        rev = data["total_revenue"]
        cogs = data["total_cogs"]
        profit = rev - cogs
        margin_pct = round((profit / rev) * 100, 2) if rev > 0 else 0.0

        data["total_revenue"] = round(rev, 2)
        data["total_cogs"] = round(cogs, 2)
        data["gross_profit"] = round(profit, 2)
        data["margin_pct"] = margin_pct
        data["stores_breakdown_list"] = list(data["stores_breakdown"].values())
        product_list.append(data)

    product_list.sort(key=lambda x: x["total_qty_sold"], reverse=True)

    total_gross_profit_all = total_revenue_all - total_cogs_all
    avg_margin_pct_all = (
        round((total_gross_profit_all / total_revenue_all) * 100, 2)
        if total_revenue_all > 0
        else 0.0
    )

    return {
        "period": clean_period,
        "filter_store_id": clean_filter_store,
        "summary": {
            "total_products_count": len(product_list),
            "total_qty_sold": total_qty_sold_all,
            "total_revenue": round(total_revenue_all, 2),
            "total_cogs": round(total_cogs_all, 2),
            "total_gross_profit": round(total_gross_profit_all, 2),
            "avg_margin_pct": avg_margin_pct_all
        },
        "products": product_list
    }, None

from datetime import datetime
from copy import deepcopy
from bson import ObjectId
from database import db
from services.cart_service import clean_text
from services.midtrans_service import cancel_or_refund_midtrans_transaction

transactions = db["transactions"]
register_sessions = db["register_sessions"]
store_inventory = db["store_inventory"]
master_products = db["master_products"]
master_categories = db["master_categories"]
master_stores = db["master_stores"]


# =========================================================================
# 1. LAPORAN PENJUALAN & PRODUK TERLARIS (AGGREGATION)
# =========================================================================

def get_manager_sales_report(store_id, period="today", start_date=None, end_date=None, date_str=None):
    """
    Mengambil data laporan penjualan cabang (Strict Store Manager Isolation):
    - Hanya menghitung transaksi dengan status 'SUCCESS' (mengabaikan 'VOID').
    - Rincian Metrik:
      1. total_revenue: Total nominal omzet penjualan
      2. total_cash: Total pembayaran tunai (CASH)
      3. total_digital: Total pembayaran non-tunai / digital (MIDTRANS, DIGITAL, E-WALLET, dll)
      4. total_transactions: Total struk penjualan sah
      5. total_items_sold: Total kuantitas item terjual
    - transactions_detail: Rincian transaksi per struk (Cash vs Digital).
    - top_products: Data produk terlaris.
    """
    clean_store = clean_text(store_id)
    if not clean_store:
        return None, "Store ID tidak valid atau akun manajer belum terikat toko."

    match_filter = {
        "store_id": clean_store,
        "status": "SUCCESS"
    }

    now_dt = datetime.now()
    start_str = None
    end_str = None

    import calendar
    from datetime import timedelta

    # Prioritas 1: Jika ada date_str spesifik (misal '2026-11-18' atau 'today')
    if date_str:
        if date_str == "today":
            target = now_dt.strftime("%Y-%m-%d")
            start_str = f"{target}T00:00:00"
            end_str = f"{target}T23:59:59.999999"
        elif date_str != "all":
            start_str = f"{date_str}T00:00:00"
            end_str = f"{date_str}T23:59:59.999999"
    elif period in ["this_week", "week"]:
        start_d = (now_dt - timedelta(days=now_dt.weekday())).date()
        end_d = start_d + timedelta(days=6)
        start_str = f"{start_d.strftime('%Y-%m-%d')}T00:00:00"
        end_str = f"{end_d.strftime('%Y-%m-%d')}T23:59:59.999999"
    elif period in ["this_month", "month"]:
        _, last_day = calendar.monthrange(now_dt.year, now_dt.month)
        start_d = now_dt.date().replace(day=1)
        end_d = now_dt.date().replace(day=last_day)
        start_str = f"{start_d.strftime('%Y-%m-%d')}T00:00:00"
        end_str = f"{end_d.strftime('%Y-%m-%d')}T23:59:59.999999"
    elif period == "today":
        today_str = now_dt.strftime("%Y-%m-%d")
        start_str = f"{today_str}T00:00:00"
        end_str = f"{today_str}T23:59:59.999999"
    # period == "all" -> tidak ada filter tanggal

    if start_date:
        start_str = f"{start_date}T00:00:00" if "T" not in start_date else start_date
    if end_date:
        end_str = f"{end_date}T23:59:59.999999" if "T" not in end_date else end_date

    if start_str and end_str:
        match_filter["created_at"] = {"$gte": start_str, "$lte": end_str}
    elif start_str:
        match_filter["created_at"] = {"$gte": start_str}
    elif end_str:
        match_filter["created_at"] = {"$lte": end_str}

    # Ambil transaksi sesuai filter
    trx_list = list(transactions.find(match_filter))

    total_revenue = 0.0
    total_cash = 0.0
    total_digital = 0.0
    total_transactions = len(trx_list)
    total_items_sold = 0
    product_stats = {}
    transactions_detail = []

    # Inisialisasi peta penjualan harian
    daily_map = {}
    if start_str and end_str:
        try:
            range_start_d = datetime.strptime(start_str[:10], "%Y-%m-%d").date()
            range_end_d = datetime.strptime(end_str[:10], "%Y-%m-%d").date()
            curr_d = range_start_d
            while curr_d <= range_end_d:
                day_key = curr_d.strftime("%Y-%m-%d")
                day_label = curr_d.strftime("%d %b")
                daily_map[day_key] = {
                    "date": day_key,
                    "day_label": day_label,
                    "revenue": 0.0,
                    "transactions": 0,
                    "items_sold": 0
                }
                curr_d += timedelta(days=1)
        except Exception:
            pass

    for trx in trx_list:
        grand_total = float(trx.get("grand_total", 0.0))
        pay_method = (trx.get("payment_method") or "CASH").upper()

        total_revenue += grand_total
        if pay_method == "CASH":
            cash_val = grand_total
            digital_val = 0.0
            total_cash += grand_total
        else:
            cash_val = 0.0
            digital_val = grand_total
            total_digital += grand_total

        trx_id = str(trx.get("transaction_id") or trx.get("_id"))
        created_val = str(trx.get("created_at", ""))
        time_display = created_val.replace("T", " ")[:19] if created_val else "-"

        items = trx.get("items", [])
        trx_items_qty = 0
        for it in items:
            qty = int(it.get("qty", 0))
            total_items_sold += qty
            trx_items_qty += qty

            pid = it.get("product_id") or it.get("product_name")
            pname = it.get("product_name", "Produk")
            price = float(it.get("base_price", 0.0))
            line_gross = float(it.get("line_gross", qty * price))

            if pid not in product_stats:
                product_stats[pid] = {
                    "product_id": pid,
                    "product_name": pname,
                    "total_sold": 0,
                    "total_sales": 0.0
                }
            product_stats[pid]["total_sold"] += qty
            product_stats[pid]["total_sales"] += line_gross

        transactions_detail.append({
            "_id": trx_id,
            "transaction_id": trx_id,
            "cashier_id": trx.get("cashier_id", "-"),
            "time_display": time_display,
            "created_at": created_val,
            "payment_method": pay_method,
            "cash_amount": cash_val,
            "digital_amount": digital_val,
            "total_amount": grand_total,
            "grand_total": grand_total,
            "gross_subtotal": float(trx.get("gross_subtotal", grand_total)),
            "total_promo_discount": float(trx.get("total_promo_discount", 0.0)),
            "voucher_discount": float(trx.get("voucher_discount", 0.0)),
            "voucher_code": trx.get("voucher_code"),
            "items": items,
            "status": trx.get("status", "SUCCESS")
        })

        # Agregasi data penjualan per hari
        d_key = created_val[:10]
        if d_key:
            if d_key not in daily_map:
                try:
                    d_obj = datetime.strptime(d_key, "%Y-%m-%d").date()
                    day_label = d_obj.strftime("%d %b")
                except Exception:
                    day_label = d_key
                daily_map[d_key] = {
                    "date": d_key,
                    "day_label": day_label,
                    "revenue": 0.0,
                    "transactions": 0,
                    "items_sold": 0
                }
            daily_map[d_key]["revenue"] += grand_total
            daily_map[d_key]["transactions"] += 1
            daily_map[d_key]["items_sold"] += trx_items_qty

    # Urutkan rincian transaksi terbaru di atas
    transactions_detail.sort(key=lambda x: x["time_display"], reverse=True)

    # Urutkan produk terlaris berdasarkan total_sold lalu total_sales
    sorted_products = sorted(
        product_stats.values(),
        key=lambda x: (x["total_sold"], x["total_sales"]),
        reverse=True
    )
    top_10_products = sorted_products[:10]

    # Urutkan grafik harian kronologis naik
    daily_sales = []
    for d_key in sorted(daily_map.keys()):
        row = daily_map[d_key]
        row["revenue"] = round(row["revenue"], 2)
        daily_sales.append(row)

    report = {
        "store_id": clean_store,
        "period": period,
        "date": date_str,
        "start_date": start_str[:10] if start_str else None,
        "end_date": end_str[:10] if end_str else None,
        "metrics": {
            "total_revenue": round(total_revenue, 2),
            "total_cash": round(total_cash, 2),
            "total_digital": round(total_digital, 2),
            "total_transactions": total_transactions,
            "total_items_sold": total_items_sold
        },
        "daily_sales": daily_sales,
        "transactions_detail": transactions_detail,
        "top_products": top_10_products
    }

    return report, None


# =========================================================================
# 2. PANTAUAN SESI KASIR (REGISTER SESSIONS)
# =========================================================================

def get_manager_sessions(store_id, date_str=None):
    """
    Mengambil data sesi kasir untuk cabang manajer (Strict Store Manager Isolation):
    - Kolom: Kasir, Waktu Buka, Waktu Tutup, Status (OPEN/CLOSED), Total Tunai (Expected Cash).
    - Filter Tanggal: jika date_str diberikan (selain 'all'), difilter berdasarkan tanggal tersebut.
    """
    clean_store = clean_text(store_id)
    if not clean_store:
        return [], "Store ID tidak valid atau akun manajer belum terikat toko."

    query = {"store_id": clean_store}

    target_date = date_str
    if target_date == "today":
        target_date = datetime.now().strftime("%Y-%m-%d")

    sessions = list(register_sessions.find(query))

    filtered_sessions = []
    for s in sessions:
        # Periksa tanggal start_time
        start_val = s.get("start_time")
        start_iso = start_val.isoformat() if hasattr(start_val, "isoformat") else str(start_val or "")
        
        # Jika filter tanggal berlaku (selain 'all'), cocokkan prefiks tanggal YYYY-MM-DD
        if target_date and target_date != "all" and not start_iso.startswith(target_date):
            continue

        end_val = s.get("end_time")
        end_iso = end_val.isoformat() if hasattr(end_val, "isoformat") else (str(end_val) if end_val else "-")

        status = s.get("status", "OPEN")
        session_id_raw = s.get("session_id", s.get("_id"))
        sess_id_str = str(session_id_raw)

        # Hitung live total tunai dari transaksi berstatus SUCCESS dengan metode bayar CASH
        trx_cash_list = list(transactions.find({
            "session_id": {"$in": [session_id_raw, sess_id_str]},
            "status": "SUCCESS"
        }))
        expected_cash = sum(
            float(t.get("grand_total", 0.0))
            for t in trx_cash_list
            if (t.get("payment_method") or "").upper() == "CASH"
        )

        filtered_sessions.append({
            "_id": str(s.get("_id", sess_id_str)),
            "session_id": sess_id_str,
            "cashier_id": s.get("cashier_id", "-"),
            "start_time": start_iso.replace("T", " ")[:19] if start_iso else "-",
            "end_time": end_iso.replace("T", " ")[:19] if end_iso and end_iso != "-" else "-",
            "status": status,
            "total_cash": round(expected_cash, 2),
            "expected_cash": round(expected_cash, 2)
        })

    # Urutkan sesi terbaru di atas
    filtered_sessions.sort(key=lambda x: x["start_time"], reverse=True)
    return filtered_sessions, None


# =========================================================================
# 3. RIWAYAT TRANSAKSI & VOID TRANSAKSI
# =========================================================================

def get_manager_transactions(store_id, date_str=None):
    """
    Mengambil daftar transaksi cabang manajer:
    - Kolom: ID Transaksi, Kasir, Waktu, Total, Tipe Pembayaran (Cash/Midtrans), Status (SUCCESS/VOID), Aksi.
    - Filter Tanggal: jika date_str diberikan (selain 'all'), difilter berdasarkan tanggal tersebut.
    """
    clean_store = clean_text(store_id)
    if not clean_store:
        return [], "Store ID tidak valid atau akun manajer belum terikat toko."

    query = {"store_id": clean_store}

    target_date = date_str
    if target_date == "today":
        target_date = datetime.now().strftime("%Y-%m-%d")

    if target_date and target_date != "all":
        start_str = f"{target_date}T00:00:00"
        end_str = f"{target_date}T23:59:59.999999"
        query["created_at"] = {"$gte": start_str, "$lte": end_str}

    trx_list = list(transactions.find(query))

    formatted_list = []
    for t in trx_list:
        trx_id = str(t.get("transaction_id") or t.get("_id"))
        created_at_val = str(t.get("created_at", ""))
        time_display = created_at_val.replace("T", " ")[:19] if created_at_val else "-"

        formatted_list.append({
            "_id": trx_id,
            "transaction_id": trx_id,
            "cashier_id": t.get("cashier_id", "-"),
            "created_at": created_at_val,
            "time_display": time_display,
            "grand_total": float(t.get("grand_total", 0.0)),
            "gross_subtotal": float(t.get("gross_subtotal", t.get("grand_total", 0.0))),
            "total_promo_discount": float(t.get("total_promo_discount", 0.0)),
            "voucher_discount": float(t.get("voucher_discount", 0.0)),
            "voucher_code": t.get("voucher_code"),
            "items": t.get("items", []),
            "payment_method": (t.get("payment_method") or "CASH").upper(),
            "status": "VOID" if t.get("status") in ["VOID", "VOIDED"] else t.get("status", "SUCCESS"),
            "items_count": len(t.get("items", [])),
            "voided_by": t.get("voided_by"),
            "voided_at": t.get("voided_at")
        })

    formatted_list.sort(key=lambda x: x["created_at"], reverse=True)
    return formatted_list, None


def void_transaction_by_manager(store_id, transaction_id, manager_username):
    """
    Mengeksekusi pembatalan transaksi (VOID) oleh Manager dengan Logika Fail-Safe Berurutan:
    1. Cari dokumen transaksi di MongoDB. Pastikan statusnya 'SUCCESS'.
    2. Pengecekan Midtrans: Jika payment_type / payment_method = 'midtrans' atau 'online':
       a. Panggil cancel_or_refund_midtrans_transaction ke Midtrans Sandbox API.
       b. FAIL-SAFE: Jika response Midtrans BUKAN 200, kembalikan error ke frontend (Refund/Cancel gagal).
          JANGAN ubah apapun di database.
    3. Restock: Jika bayar cash ATAU refund/cancel Midtrans sukses (200), loop array items dan
       update (increment) stok produk terkait di MongoDB.
    4. Update Transaksi: Ubah status transaksi jadi 'VOID', catat void_by (ID manager) dan void_at.
    """
    clean_store = clean_text(store_id)
    clean_trx_id = clean_text(transaction_id)
    clean_manager = clean_text(manager_username)

    if not clean_store:
        return None, "Store ID manajer tidak valid.", 403

    # 1. Cari dokumen transaksi di MongoDB. Pastikan statusnya 'SUCCESS'.
    trx = transactions.find_one({"_id": clean_trx_id})
    if not trx:
        trx = transactions.find_one({"transaction_id": clean_trx_id})
    if not trx:
        return None, f"Transaksi dengan ID '{clean_trx_id}' tidak ditemukan!", 404

    # Proteksi Isolasi Toko Cabang
    if trx.get("store_id") != clean_store:
        return None, "Akses ditolak: Anda hanya dapat membatalkan transaksi pada cabang toko Anda sendiri.", 403

    current_status = trx.get("status", "").upper()
    if current_status != "SUCCESS":
        return None, f"Hanya transaksi berstatus 'SUCCESS' yang dapat dibatalkan (Status saat ini: {current_status}).", 400

    # 2. Pengecekan Midtrans: Jika payment_type / payment_method = 'midtrans' atau 'online'
    pay_type = (trx.get("payment_type") or trx.get("payment_method") or "").strip().lower()
    if pay_type in ["midtrans", "online"] or "midtrans" in pay_type:
        amount = float(trx.get("grand_total", 0.0))
        success, refund_res, status_code = cancel_or_refund_midtrans_transaction(
            trx["_id"],
            amount=amount,
            reason="Void oleh Manager"
        )
        if not success:
            # FAIL-SAFE: Jika response Midtrans BUKAN 200, kembalikan error ke frontend. JANGAN ubah database.
            return None, f"Refund/Cancel Midtrans gagal: {refund_res}", 400

    # 3. Restock: Jika bayar cash ATAU refund/cancel Midtrans sukses (200), loop array items dan update stok
    for it in trx.get("items", []):
        pid = it.get("product_id")
        qty = int(it.get("qty", 0))
        if pid and qty > 0:
            store_inventory.update_one(
                {"store_id": clean_store, "product_id": pid},
                {"$inc": {"stock_qty": qty}}
            )

    # 4. Update Transaksi: Ubah status transaksi jadi 'VOID', catat void_by (ID manager) dan void_at
    now_str = datetime.now().isoformat()
    transactions.update_one(
        {"_id": trx["_id"]},
        {
            "$set": {
                "status": "VOID",
                "void_by": clean_manager,
                "voided_by": clean_manager,
                "void_at": now_str,
                "voided_at": now_str
            }
        }
    )

    trx["status"] = "VOID"
    trx["void_by"] = clean_manager
    trx["voided_by"] = clean_manager
    trx["void_at"] = now_str
    trx["voided_at"] = now_str

    return trx, None, 200


# =========================================================================
# 4. KATALOG & STOK PRODUK (READ-ONLY)
# =========================================================================

def get_manager_products(store_id):
    """
    Mengambil katalog produk aktif berserta stok fisik cabang manajer (Read-Only):
    - Kolom: Nama Produk, SKU, Harga, Stok Saat Ini.
    - Hanya mengambil produk yang tercatat di store_inventory cabang yang bersangkutan.
    """
    clean_store = clean_text(store_id)
    if not clean_store:
        return [], "Store ID tidak valid atau akun manajer belum terikat toko."

    # Ambil data stok cabang terlebih dahulu
    inv_list = list(store_inventory.find({"store_id": clean_store}))
    stock_map = {inv.get("product_id"): inv.get("stock_qty", 0) for inv in inv_list if inv.get("product_id")}
    if not stock_map:
        return [], None

    # Ambil produk aktif yang terdaftar di inventory toko
    products = list(master_products.find({"_id": {"$in": list(stock_map.keys())}, "is_active": True}))

    # Map nama kategori
    cat_map = {c["_id"]: c.get("category_name", "-") for c in master_categories.find()}

    product_rows = []
    for p in products:
        p_id = p["_id"]
        stock_qty = int(stock_map.get(p_id, 0))
        cat_id = p.get("category_id", "")
        cat_name = cat_map.get(cat_id, "-")

        product_rows.append({
            "_id": p_id,
            "product_id": p_id,
            "product_name": p.get("product_name", ""),
            "category": cat_name,
            "category_name": cat_name,
            "sku": p_id,
            "price": float(p.get("base_price", 0.0)),
            "stock_qty": stock_qty,
            "stock": stock_qty
        })

    # Urutkan berdasarkan nama produk
    product_rows.sort(key=lambda x: x["product_name"].lower())
    return product_rows, None

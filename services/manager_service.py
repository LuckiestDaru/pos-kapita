from datetime import datetime, timedelta
import calendar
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
# 1. LAPORAN PENJUALAN (HANYA METRIK OMZET & GRAFIK TAMPILAN DASHBOARD)
# =========================================================================

import calendar
from datetime import datetime, timedelta


def get_manager_sales_report(store_id, period="today"):
    """
    Mengambil laporan penjualan untuk satu cabang.

    Metrics:
    - total_revenue
    - total_cash
    - total_digital
    - total_transactions
    - total_items_sold

    Daily sales:
    - date
    - day_label
    - revenue
    - transactions
    - items_sold
    """

    clean_store = clean_text(store_id)
    if not clean_store:
        return None, "Store ID tidak valid atau akun manager belum terikat toko."

    period = (period or "today").strip().lower()
    today = datetime.now().date()
    if period == "today":
        start_day = today
        end_day = today
    elif period == "this_week":
        start_day = today - timedelta(days=today.weekday())
        end_day = start_day + timedelta(days=6)
    elif period == "this_month":
        start_day = today.replace(day=1)
        last_day = calendar.monthrange(
            today.year,
            today.month
        )[1]
        end_day = today.replace(day=last_day)

    elif period == "all":
        start_day = None
        end_day = None

    else:
        return None, "Periode laporan tidak valid."

    match_filter = {
        "store_id": clean_store,
        "status": "SUCCESS"
    }

    if start_day and end_day:
        match_filter["created_at"] = {
            "$gte": f"{start_day.isoformat()}T00:00:00",
            "$lte": f"{end_day.isoformat()}T23:59:59.999999"
        }

    projection = {
        "_id": 0,
        "created_at": 1,
        "grand_total": 1,
        "payment_method": 1,
        "items.qty": 1
    }

    transactions_data = list(
        transactions.find(match_filter, projection)
    )

    total_revenue = 0.0
    total_cash = 0.0
    total_digital = 0.0
    total_items_sold = 0

    daily_map = {}

    if start_day and end_day:
        current_day = start_day

        while current_day <= end_day:
            day_key = current_day.isoformat()

            daily_map[day_key] = {
                "date": day_key,
                "day_label": current_day.strftime("%d %b"),
                "revenue": 0.0,
                "transactions": 0,
                "items_sold": 0
            }

            current_day += timedelta(days=1)

    for trx in transactions_data:
        grand_total = float(trx.get("grand_total") or 0)
        payment_method = str(
            trx.get("payment_method") or "CASH"
        ).upper()

        total_revenue += grand_total

        if payment_method == "CASH":
            total_cash += grand_total
        else:
            total_digital += grand_total
        trx_items_qty = 0

        for item in trx.get("items") or []:
            if not isinstance(item, dict):
                continue
            try:
                trx_items_qty += max(
                    int(item.get("qty") or 0),
                    0
                )
            except (ValueError, TypeError):
                continue

        total_items_sold += trx_items_qty
        created_at = str(trx.get("created_at") or "")
        day_key = created_at[:10]

        try:
            day_obj = datetime.strptime(
                day_key,
                "%Y-%m-%d"
            ).date()
        except ValueError:
            continue

        if day_key not in daily_map:
            daily_map[day_key] = {
                "date": day_key,
                "day_label": day_obj.strftime("%d %b"),
                "revenue": 0.0,
                "transactions": 0,
                "items_sold": 0
            }

        # Tambahkan data ke grafik harian
        daily_map[day_key]["revenue"] += grand_total
        daily_map[day_key]["transactions"] += 1
        daily_map[day_key]["items_sold"] += trx_items_qty

    # graph
    daily_sales = []

    for day_key in sorted(daily_map.keys()):
        daily_row = daily_map[day_key]
        daily_row["revenue"] = round(
            daily_row["revenue"],
            2
        )

        daily_sales.append(daily_row)

    report = {
        "store_id": clean_store,
        "period": period,
        "metrics": {
            "total_revenue": round(total_revenue, 2),
            "total_cash": round(total_cash, 2),
            "total_digital": round(total_digital, 2),
            "total_transactions": len(transactions_data),
            "total_items_sold": total_items_sold
        },
        "daily_sales": daily_sales
    }

    return report, None


# =========================================================================
# 2. PANTAUAN SESI KASIR
# =========================================================================

def get_manager_sessions(store_id, date_str=None):
    """
    Mengambil data sesi kasir untuk cabang manajer (Strict Store Manager Isolation):
    HANYA kolom yang ditampilkan pada Datatable Pantauan Sesi Kasir:
    - session_id: ID sesi
    - cashier_id: Nama/ID Kasir
    - start_time: Waktu Buka Kasir
    - end_time: Waktu Tutup Kasir
    - status: OPEN / CLOSED
    - total_cash: Total Tunai (Expected Cash) hasil transaksi tunai yang sah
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
            "total_cash": round(expected_cash, 2)
        })

    filtered_sessions.sort(key=lambda x: x["start_time"], reverse=True)
    return filtered_sessions, None


# =========================================================================
# Transaksi and VOID
# =========================================================================

def get_manager_transactions(store_id, date_str=None):
    """
    Mengambil daftar transaksi cabang manajer:
    HANYA data yang dibutuhkan Datatable Riwayat & Modal Detail Transaksi:
    - ID Transaksi, Kasir, Waktu, Total, Tipe Pembayaran (Cash/Midtrans), Status (SUCCESS/VOID).
    - Rincian item yang dibersihkan dari informasi biaya internal/cogs.
    - Info pembatalan (voided_by, voided_at).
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

        clean_items = []
        for it in t.get("items", []):
            qty = int(it.get("qty", 0))
            price = float(it.get("base_price", it.get("price", 0.0)))
            clean_items.append({
                "product_id": it.get("product_id") or it.get("product_name"),
                "product_name": it.get("product_name", "Produk"),
                "qty": qty,
                "base_price": price,
                "line_gross": float(it.get("line_gross", qty * price))
            })

        formatted_list.append({
            "_id": trx_id,
            "transaction_id": trx_id,
            "cashier_id": t.get("cashier_id", "-"),
            "created_at": created_at_val,
            "time_display": time_display,
            "grand_total": float(t.get("grand_total", 0.0)),
            "payment_method": (t.get("payment_method") or "CASH").upper(),
            "status": "VOID" if t.get("status") in ["VOID", "VOIDED"] else t.get("status", "SUCCESS"),
            "gross_subtotal": float(t.get("gross_subtotal", t.get("grand_total", 0.0))),
            "total_promo_discount": float(t.get("total_promo_discount", 0.0)),
            "voucher_discount": float(t.get("voucher_discount", 0.0)),
            "voucher_code": t.get("voucher_code"),
            "items": clean_items,
            "voided_by": t.get("voided_by") or t.get("void_by"),
            "voided_at": t.get("voided_at") or t.get("void_at")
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

    trx = transactions.find_one({"_id": clean_trx_id})
    if not trx:
        trx = transactions.find_one({"transaction_id": clean_trx_id})
    if not trx:
        return None, f"Transaksi dengan ID '{clean_trx_id}' tidak ditemukan!", 404

    if trx.get("store_id") != clean_store:
        return None, "Akses ditolak: Anda hanya dapat membatalkan transaksi pada cabang toko Anda sendiri.", 403

    current_status = trx.get("status", "").upper()
    if current_status != "SUCCESS":
        return None, f"Hanya transaksi berstatus 'SUCCESS' yang dapat dibatalkan (Status saat ini: {current_status}).", 400

    pay_type = (trx.get("payment_type") or trx.get("payment_method") or "").strip().lower()
    if pay_type in ["midtrans", "online"] or "midtrans" in pay_type:
        amount = float(trx.get("grand_total", 0.0))
        success, refund_res, status_code = cancel_or_refund_midtrans_transaction(
            trx["_id"],
            amount=amount,
            reason="Void oleh Manager"
        )
        if not success:
            return None, f"Refund/Cancel Midtrans gagal: {refund_res}", 400

    for it in trx.get("items", []):
        pid = it.get("product_id")
        qty = int(it.get("qty", 0))
        if pid and qty > 0:
            store_inventory.update_one(
                {"store_id": clean_store, "product_id": pid},
                {"$inc": {"stock_qty": qty}}
            )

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
# Product store manager
# =========================================================================

def get_manager_products(store_id):
    """
    Mengambil katalog produk aktif berserta stok fisik cabang manajer (Read-Only):
    HANYA data yang dibutuhkan Datatable Katalog Produk Manager:
    - product_name: Nama Produk
    - category: Kategori
    - price: Harga Jual
    - stock_qty: Sisa Stok Saat Ini (ditandai oranye jika kritis <= 20)
    - sku & stock: Kompatibilitas pencarian & pengujian
    """
    clean_store = clean_text(store_id)
    if not clean_store:
        return [], "Store ID tidak valid atau akun manajer belum terikat toko."

    inv_list = list(store_inventory.find({"store_id": clean_store}))
    stock_map = {inv.get("product_id"): inv.get("stock_qty", 0) for inv in inv_list if inv.get("product_id")}
    if not stock_map:
        return [], None

    products = list(master_products.find({"_id": {"$in": list(stock_map.keys())}, "is_active": True}))

    # Map nama kategori
    cat_map = {c["_id"]: c.get("category_name", "-") for c in master_categories.find()}

    product_rows = []
    for p in products:
        p_id = p["_id"]
        stock_qty = int(stock_map.get(p_id, 0))
        cat_name = cat_map.get(p.get("category_id", ""), "-")

        product_rows.append({
            "_id": p_id,
            "product_id": p_id,
            "product_name": p.get("product_name", ""),
            "category": cat_name,
            "sku": p_id,
            "price": float(p.get("base_price", 0.0)),
            "stock_qty": stock_qty,
            "stock": stock_qty
        })

    # Urutkan berdasarkan nama produk
    product_rows.sort(key=lambda x: x["product_name"].lower())
    return product_rows, None
